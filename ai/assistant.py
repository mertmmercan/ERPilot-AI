"""AI stok asistanı.

Akış: soru → anahtar kelimeyle sınıflandırma → güvenli Python fonksiyonları →
veri bağlamı → yerel Qwen modeli. LLM'e SQL yazdırılmaz.
"""
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from difflib import SequenceMatcher

from ai import prompts
from services import analytics_service, product_service

MAX_ROWS = 25


def money(value: float) -> str:
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} ₺"


def _normalize(text: str) -> str:
    return text.replace("I", "ı").replace("İ", "i").lower()


_WORD = re.compile(r"\w+")
FUZZY_THRESHOLD = 0.8
MIN_WORD_LEN = 4


def _tokens(text: str) -> list[str]:
    return _WORD.findall(_normalize(text))


def _word_in_question(word: str, question_tokens: list[str]) -> bool:
    """Yazım hatası ve Türkçe ekleri tolere eder: 'teskstil', 'tekstildeki' → 'tekstil'."""
    for token in question_tokens:
        if abs(len(token[: len(word) + 1]) - len(word)) > 2:
            continue
        if SequenceMatcher(None, word, token[: len(word) + 1]).ratio() >= FUZZY_THRESHOLD:
            return True
    return False


def _match_names(records: list[dict], question: str, key: str = "name") -> list[dict]:
    """Soruda adı geçen kayıtları bulur.

    Eşleşme: tam ad geçiyorsa veya adın *ayırt edici* bir kelimesi (en az 4 harf,
    başka kayıtta geçmeyen) soruda — küçük yazım hatalarıyla birlikte — geçiyorsa.
    Ör. 'Toner stoğum' → 'Toner HP 85A'.
    """
    q_norm = _normalize(question)
    q_tokens = _tokens(question)
    words_per_record = [
        {w for w in _tokens(r[key]) if len(w) >= MIN_WORD_LEN and not w.isdigit()} for r in records
    ]
    counts = Counter(w for words in words_per_record for w in words)
    hits = []
    for record, words in zip(records, words_per_record):
        if _normalize(record[key]) in q_norm:
            hits.append(record)
        elif any(counts[w] == 1 and _word_in_question(w, q_tokens) for w in words):
            hits.append(record)
    return hits


INTENT_KEYWORDS = {
    "critical": ["kritik", "azal", "bitmek", "bitiyor", "tüken", "düşük", "eksik", "minimum"],
    "purchase": ["satın", "sipariş", "öneri", "almalı", "alım", "tedarik", "almam"],
    "top_out": ["en fazla", "en çok", "çıkış", "satıl", "hareketli", "popüler", "tüketil"],
    "value": ["değer", "kaç para", "tutar", "maliyet", "toplam stok"],
    "category": ["kategor", "katagor"],
}


@dataclass
class AssistantContext:
    intents: list[str]
    text: str
    tables: dict = field(default_factory=dict)


def classify(question: str) -> list[str]:
    q = _normalize(question)
    intents = [name for name, words in INTENT_KEYWORDS.items() if any(w in q for w in words)]
    if _find_products(question):
        intents.append("product")
    if _find_categories(question):
        intents.append("category_detail")
    return intents or ["summary"]


def _find_categories(question: str) -> list[dict]:
    return _match_names(product_service.list_categories(), question)


def _ctx_category_detail(question: str, tables: dict) -> str:
    """Soruda adı geçen kategorilerdeki ürünlerin tek tek miktarları."""
    parts = []
    for cat in _find_categories(question):
        df = product_service.list_products(category_id=cat["id"])
        tables[f"{cat['name']} ürünleri"] = df
        if df.empty:
            parts.append(f"## {cat['name']} kategorisi\nBu kategoride aktif ürün yok.")
            continue
        lines = [
            f"- {r['name']} ({r['sku']}): {r['quantity']} adet, minimum {r['min_stock']}, "
            f"durum {r['status']}, stok değeri {money(r['stock_value'])}"
            for r in df.head(MAX_ROWS).to_dict("records")
        ]
        parts.append(
            f"## {cat['name']} kategorisindeki ürünler\n" + "\n".join(lines)
            + f"\n- TOPLAM: {len(df)} ürün, {int(df['quantity'].sum())} adet, "
            f"stok değeri {money(df['stock_value'].sum())}"
        )
    return "\n\n".join(parts)


def _find_products(question: str) -> list[dict]:
    records = product_service.list_products().to_dict("records")
    q_norm = _normalize(question)
    by_sku = [r for r in records if _normalize(r["sku"]) in q_norm]
    by_name = _match_names(records, question)
    hits = by_sku + [r for r in by_name if r not in by_sku]
    return hits[:5]


# --------------------------------------------------------- bağlam üreticiler
def _ctx_summary() -> str:
    k = analytics_service.get_kpis()
    return (
        "## Genel durum\n"
        f"- Aktif ürün sayısı: {k['total_products']}\n"
        f"- Toplam stok adedi: {k['total_units']}\n"
        f"- Toplam stok değeri: {money(k['total_stock_value'])}\n"
        f"- Kritik (minimum altı) ürün sayısı: {k['critical_count']}\n"
        f"- Tükenmiş ürün sayısı: {k['out_of_stock_count']}\n"
        f"- Son 30 günde stok hareketi: {k['movements_30d']}"
    )


def _ctx_critical(tables: dict) -> str:
    df = analytics_service.critical_products()
    tables["Kritik ürünler"] = df
    if df.empty:
        return "## Kritik ürünler\nMinimum stok seviyesinin altında ürün yok."
    lines = [
        f"- {r['name']} ({r['sku']}, {r['category']}): mevcut {r['quantity']}, minimum {r['min_stock']}, eksik {r['shortage']}"
        for r in df.head(MAX_ROWS).to_dict("records")
    ]
    return (f"## Kritik ürünler (toplam {len(df)} ürün, toplam eksik {int(df['shortage'].sum())} adet)\n"
            + "\n".join(lines))


def _ctx_purchase(tables: dict) -> str:
    df = analytics_service.purchase_suggestions()
    tables["Satın alma önerileri"] = df
    if df.empty:
        return "## Satın alma önerileri\nŞu an minimum seviyenin altında ürün yok; satın alma gerekmiyor."
    lines = [
        f"- {r['name']} ({r['sku']}): mevcut {r['quantity']}, minimum {r['min_stock']}, "
        f"önerilen alım {r['suggested_qty']} adet, tahmini maliyet {money(r['estimated_cost'])}"
        for r in df.head(MAX_ROWS).to_dict("records")
    ]
    total = money(df["estimated_cost"].sum())
    return (
        "## Satın alma önerileri (formül: minimum stok − mevcut stok)\n"
        + "\n".join(lines)
        + f"\n- TOPLAM: {len(df)} çeşit ürün, {int(df['suggested_qty'].sum())} adet alım, "
        f"tahmini maliyet {total}"
    )


def _ctx_top_out(tables: dict) -> str:
    df = analytics_service.top_outgoing(days=30, limit=10)
    tables["En çok çıkış yapılan ürünler (30 gün)"] = df
    if df.empty:
        return "## En çok çıkış yapılan ürünler (son 30 gün)\nSon 30 günde stok çıkışı yok."
    lines = [
        f"{i}. {r['product']} ({r['sku']}): {r['total_out']} adet, {r['movement_count']} işlem"
        for i, r in enumerate(df.to_dict("records"), 1)
    ]
    return "## En çok çıkış yapılan ürünler (son 30 gün)\n" + "\n".join(lines)


def _ctx_value(tables: dict) -> str:
    k = analytics_service.get_kpis()
    df = product_service.list_products().sort_values("stock_value", ascending=False).head(5)
    tables["En yüksek stok değerine sahip ürünler"] = df
    lines = [f"- {r['name']}: {r['quantity']} adet × {money(r['unit_price'])} = {money(r['stock_value'])}"
             for r in df.to_dict("records")]
    return (
        f"## Stok değeri\n- Toplam stok değeri: {money(k['total_stock_value'])}\n"
        "En değerli 5 ürün:\n" + "\n".join(lines)
    )


def _ctx_category(tables: dict) -> str:
    df = analytics_service.stock_by_category()
    tables["Kategori bazında stok"] = df
    if df.empty:
        return "## Kategoriler\nKayıtlı ürün yok."
    lines = [
        f"- {r['category']}: {r['product_count']} ürün, {r['total_qty']} adet, değer {money(r['total_value'])}"
        for r in df.to_dict("records")
    ]
    return "## Kategori bazında stok\n" + "\n".join(lines)


def _ctx_products(question: str, tables: dict) -> str:
    from services import stock_service

    parts = []
    for p in _find_products(question):
        moves = stock_service.list_movements(product_id=p["id"], limit=5)
        move_lines = [
            f"  - {m['created_at']:%d.%m.%Y}: {'Giriş' if m['movement_type'] == 'IN' else 'Çıkış'} {m['quantity']}"
            for m in moves.to_dict("records")
        ] or ["  - Hareket yok"]
        parts.append(
            f"## Ürün: {p['name']} ({p['sku']})\n- Kategori: {p['category']}\n"
            f"- Mevcut: {p['quantity']}, minimum: {p['min_stock']}, durum: {p['status']}\n"
            f"- Birim fiyat: {money(p['unit_price'])}, stok değeri: {money(p['stock_value'])}\n"
            "- Son hareketler:\n" + "\n".join(move_lines)
        )
    return "\n\n".join(parts)


def build_context(question: str) -> AssistantContext:
    intents = classify(question)
    tables: dict = {}
    sections = []
    if "summary" in intents:
        sections += [_ctx_summary(), _ctx_critical(tables), _ctx_category(tables), _ctx_top_out(tables)]
    if "critical" in intents:
        sections.append(_ctx_critical(tables))
    if "purchase" in intents:
        sections.append(_ctx_purchase(tables))
    if "top_out" in intents:
        sections.append(_ctx_top_out(tables))
    if "value" in intents:
        sections.append(_ctx_value(tables))
    if "category" in intents:
        sections.append(_ctx_category(tables))
    if "product" in intents:
        sections.append(_ctx_products(question, tables))
    if "category_detail" in intents:
        sections.append(_ctx_category_detail(question, tables))
    return AssistantContext(intents=intents, text="\n\n".join(sections), tables=tables)


def purchase_context() -> AssistantContext:
    tables: dict = {}
    return AssistantContext(intents=["purchase"], text=_ctx_purchase(tables), tables=tables)


def build_messages(question: str, context: AssistantContext, history: list[dict] | None = None) -> list[dict]:
    messages = [{"role": "system", "content": prompts.SYSTEM_PROMPT}]
    for turn in (history or [])[-4:]:
        messages.append({"role": turn["role"], "content": turn["content"]})
    messages.append(
        {
            "role": "user",
            "content": prompts.USER_TEMPLATE.format(
                today=date.today().strftime("%d.%m.%Y"), context=context.text, question=question
            ),
        }
    )
    return messages
