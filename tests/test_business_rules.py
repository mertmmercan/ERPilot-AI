"""İş analizi dokümanındaki test senaryoları (TC-01 … TC-08) ve ek iş kuralları."""
import pytest

from ai import assistant, ollama_client
from services import ValidationError, analytics_service, product_service, stock_service


def make_product(category_id, sku="KRT-A4", qty=0, min_stock=50, price=100):
    return product_service.create_product("A4 Kağıt", sku, category_id, min_stock, price, qty)


# TC-01
def test_create_product(category_id):
    pid = make_product(category_id)
    df = product_service.list_products()
    assert len(df) == 1
    assert df.iloc[0]["id"] == pid
    assert df.iloc[0]["sku"] == "KRT-A4"


# TC-02
def test_duplicate_sku_rejected(category_id):
    make_product(category_id, sku="KRT-A4")
    with pytest.raises(ValidationError, match="SKU"):
        make_product(category_id, sku="krt-a4 ")  # normalize edilip aynı kabul edilmeli


# TC-03
def test_stock_in_increases_quantity(category_id):
    pid = make_product(category_id, qty=10)
    result = stock_service.stock_in(pid, 15, "Tedarikçi")
    assert result["quantity"] == 25
    moves = stock_service.list_movements(product_id=pid)
    assert len(moves) == 2  # açılış + giriş


# TC-04
def test_stock_out_more_than_available_is_blocked(category_id):
    pid = make_product(category_id, qty=5)
    with pytest.raises(ValidationError, match="Yetersiz stok"):
        stock_service.stock_out(pid, 6)
    assert product_service.get_product(pid)["quantity"] == 5
    # Reddedilen işlem için hareket kaydı oluşmamalı (transaction bütünlüğü)
    assert len(stock_service.list_movements(product_id=pid)) == 1


# TC-05
def test_falling_below_min_stock_flags_critical(category_id):
    pid = make_product(category_id, qty=60, min_stock=50)
    result = stock_service.stock_out(pid, 20)
    assert result["is_critical"] is True
    critical = analytics_service.critical_products()
    assert pid in critical["id"].tolist()


# TC-06
def test_ai_context_is_built_from_database(category_id):
    make_product(category_id, qty=10, min_stock=50, price=145)
    ctx = assistant.build_context("Hangi ürünlerimin stoğu kritik?")
    assert "critical" in ctx.intents
    assert "A4 Kağıt" in ctx.text and "mevcut 10" in ctx.text


# TC-07
def test_stock_operations_work_when_ollama_is_down(category_id, monkeypatch):
    monkeypatch.setattr(ollama_client, "OLLAMA_HOST", "http://127.0.0.1:9")
    assert ollama_client.status()["online"] is False
    pid = make_product(category_id, qty=10)
    assert stock_service.stock_out(pid, 3)["quantity"] == 7


# TC-08
@pytest.mark.parametrize("qty", [0, -5, 2.5, "abc"])
def test_invalid_quantity_rejected(category_id, qty):
    pid = make_product(category_id, qty=10)
    with pytest.raises(ValidationError):
        stock_service.stock_in(pid, qty)
    with pytest.raises(ValidationError):
        stock_service.stock_out(pid, qty)


# --- Ek iş kuralları -------------------------------------------------------
def test_purchase_suggestion_formula(category_id):
    """Dokümandaki örnek: A4 10/50→40, Toner 3/10→7, Kalem 100/30→0."""
    product_service.create_product("A4 Kağıt", "A4", category_id, 50, 145, 10)
    product_service.create_product("Toner", "TNR", category_id, 10, 1450, 3)
    product_service.create_product("Kalem", "KLM", category_id, 30, 12.5, 100)
    sugg = analytics_service.purchase_suggestions().set_index("sku")
    assert sugg.loc["A4", "suggested_qty"] == 40
    assert sugg.loc["TNR", "suggested_qty"] == 7
    assert "KLM" not in sugg.index


def test_product_with_movements_is_deactivated_not_deleted(category_id):
    pid = make_product(category_id, qty=5)
    assert product_service.delete_product(pid) == "deactivated"
    assert product_service.list_products().empty
    assert len(stock_service.list_movements(product_id=pid)) == 1
    with pytest.raises(ValidationError, match="Pasif"):
        stock_service.stock_in(pid, 1)


def test_product_without_movements_is_deleted(category_id):
    pid = make_product(category_id, qty=0)
    assert product_service.delete_product(pid) == "deleted"
    assert product_service.get_product(pid) is None


def test_quantity_never_negative_at_db_level(category_id):
    pid = make_product(category_id, qty=1)
    stock_service.stock_out(pid, 1)
    assert product_service.get_product(pid)["quantity"] == 0
    with pytest.raises(ValidationError):
        stock_service.stock_out(pid, 1)


def test_intent_classification():
    assert "top_out" in assistant.classify("En fazla stok çıkışı yapılan ürün hangisi?")
    assert "value" in assistant.classify("Toplam stok değerim ne kadar?")
    assert "category" in assistant.classify("Hangi kategoride daha fazla stok bulunuyor?")
    assert "purchase" in assistant.classify("Satın alma önerisi verir misin?")
    assert assistant.classify("Merhaba") == ["summary"]


def test_purchase_context_contains_precomputed_totals(category_id):
    """LLM toplama yapmasın diye toplamlar bağlamda hazır verilmeli."""
    product_service.create_product("A4 Kağıt", "A4", category_id, 50, 145, 10)
    product_service.create_product("Toner", "TNR", category_id, 10, 1450, 3)
    ctx = assistant.purchase_context()
    assert "2 çeşit ürün, 47 adet alım" in ctx.text


def test_category_question_includes_each_product_quantity(category_id):
    """'Kırtasiye kategorimde hangi ürün kaç tane?' → ürün bazında miktarlar verilmeli."""
    product_service.create_product("A4 Kağıt", "A4", category_id, 50, 145, 10)
    product_service.create_product("Kalem", "KLM", category_id, 30, 12.5, 100)
    ctx = assistant.build_context("Kırtasiye kategorimde kaç ürün ve her ürünün miktarından kaç tane var?")
    assert "category_detail" in ctx.intents
    assert "A4 Kağıt (A4): 10 adet" in ctx.text
    assert "Kalem (KLM): 100 adet" in ctx.text
    assert "TOPLAM: 2 ürün, 110 adet" in ctx.text


def test_category_match_tolerates_typos():
    """Kullanıcı 'Teskstil kategorsinde' yazsa da 'Tekstil' bulunmalı."""
    cid = product_service.create_category("Tekstil")
    product_service.create_product("Pamuklu Tişört", "TKS-01", cid, 5, 200, 12)
    ctx = assistant.build_context("Teskstil kategorsinde olan ürünleri ve bilgilerinin getir.")
    assert "category_detail" in ctx.intents
    assert "Pamuklu Tişört (TKS-01): 12 adet" in ctx.text


def test_product_matched_by_single_distinctive_word(category_id):
    product_service.create_product("Toner HP 85A", "TNR-85A", category_id, 10, 1450, 4)
    product_service.create_product("Tükenmez Kalem Mavi", "KLM", category_id, 30, 12.5, 100)
    ctx = assistant.build_context("Toner stoğum ne durumda?")
    assert "product" in ctx.intents
    assert "Ürün: Toner HP 85A" in ctx.text
    assert "Tükenmez" not in ctx.text
