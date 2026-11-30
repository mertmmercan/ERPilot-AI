"""Demo verisi yükler: kategoriler, ürünler ve son 45 güne yayılmış stok hareketleri.

Kullanım:
    python scripts/seed_data.py           # boş veritabanına yükler
    python scripts/seed_data.py --reset   # tüm tabloları silip yeniden yükler
"""
import random
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select  # noqa: E402

from database.connection import engine, ensure_database, get_session  # noqa: E402
from database.models import Base, Category, Product, StockMovement  # noqa: E402

# (kategori, ad, sku, birim fiyat, min stok, açılış, günlük ort. çıkış, bitiş hedefi)
PRODUCTS = [
    ("Kırtasiye", "A4 Fotokopi Kağıdı (500'lü)", "KRT-A4-500", 145.00, 50, 160, 4.0, "critical"),
    ("Kırtasiye", "Tükenmez Kalem Mavi", "KRT-KLM-MV", 12.50, 30, 260, 3.0, "ok"),
    ("Kırtasiye", "Spiralli Defter A5", "KRT-DFT-A5", 38.00, 20, 90, 1.2, "ok"),
    ("Kırtasiye", "Yapışkanlı Not Kağıdı", "KRT-NOT-76", 22.00, 25, 70, 1.6, "critical"),
    ("Kırtasiye", "Zımba Teli No:10", "KRT-ZMB-10", 9.90, 15, 60, 0.6, "ok"),
    ("Bilgisayar Sarf", "Toner HP 85A", "BLG-TNR-85A", 1450.00, 10, 22, 0.5, "critical"),
    ("Bilgisayar Sarf", "Mürekkep Kartuşu Siyah", "BLG-KRT-SY", 520.00, 8, 20, 0.35, "ok"),
    ("Bilgisayar Sarf", "USB Bellek 64GB", "BLG-USB-64", 210.00, 12, 30, 0.45, "out"),
    ("Elektronik", "Kablosuz Mouse", "ELK-MOU-01", 349.00, 10, 35, 0.4, "ok"),
    ("Elektronik", "Klavye Q Türkçe", "ELK-KLV-Q", 499.00, 8, 18, 0.3, "ok"),
    ("Elektronik", "HDMI Kablo 2m", "ELK-HDMI-2", 129.00, 15, 25, 0.5, "critical"),
    ("Elektronik", "Monitör 24\" IPS", "ELK-MON-24", 4250.00, 3, 8, 0.08, "ok"),
    ("Temizlik", "Kağıt Havlu (12'li)", "TMZ-HVL-12", 189.00, 20, 80, 1.5, "ok"),
    ("Temizlik", "Sıvı Sabun 5L", "TMZ-SBN-5L", 165.00, 6, 15, 0.3, "critical"),
    ("Temizlik", "Çöp Poşeti Büyük", "TMZ-POS-BY", 75.00, 20, 60, 0.9, "ok"),
    ("Ofis Mobilyası", "Ergonomik Ofis Sandalyesi", "OFS-SND-01", 3900.00, 2, 6, 0.05, "ok"),
    ("Ofis Mobilyası", "Dosya Dolabı 4 Çekmece", "OFS-DLP-04", 2750.00, 2, 4, 0.03, "ok"),
    ("Kırtasiye", "Klasör Geniş", "KRT-KLS-GN", 29.00, 25, 50, 1.1, "out"),
]

IN_NOTES = ["Tedarikçi teslimatı", "Haftalık sipariş", "Acil alım", "Toplu alım"]
OUT_NOTES = ["Muhasebe birimi talebi", "Satış birimi talebi", "Depo sevkiyatı", "İK birimi talebi",
             "Müşteri siparişi", "Ofis kullanımı"]

DAYS = 45


def simulate(rng, opening, daily_out, target, min_stock):
    """Günlük hareketler üretir; stok asla negatif olmaz. [(gün, tür, miktar)] döner."""
    qty = opening
    events = []
    for day in range(DAYS, 0, -1):
        if rng.random() < 0.55:
            out = max(1, int(rng.gauss(daily_out * 1.8, daily_out * 0.6)))
            out = min(out, qty)
            if out > 0:
                qty -= out
                events.append((day, "OUT", out))
        # Son 10 güne kadar normal ikmal; sonra hedefe göre ikmal kesilir.
        restock_ok = day > 10 or target == "ok"
        if restock_ok and qty < min_stock * 1.2:
            amount = int(min_stock * rng.uniform(1.5, 2.5)) + 1
            qty += amount
            events.append((day, "IN", amount))
    # Hedef duruma ulaşmak için son günlere yayılmış ek hareketler (tek güne yığılmasın).
    final_target = None
    if target == "out" and qty > 0:
        final_target = 0
    elif target == "critical" and qty >= min_stock:
        final_target = max(1, int(min_stock * rng.uniform(0.2, 0.7)))
    if final_target is not None:
        drop = qty - final_target
        chunks = [drop // 4 + (1 if i < drop % 4 else 0) for i in range(4)]
        for day, amount in zip([4, 3, 2, 1], chunks):
            if amount > 0:
                events.append((day, "OUT", amount))
        qty = final_target
    elif target == "ok" and qty < min_stock:
        amount = min_stock * 2 - qty
        events.append((3, "IN", amount))
        qty += amount
    events.sort(key=lambda e: -e[0])
    return qty, events


def seed(reset: bool = False) -> None:
    ensure_database()
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with get_session() as s:
        if s.scalar(select(func.count(Product.id))):
            print("Veritabanında zaten ürün var. Sıfırlamak için --reset kullanın.")
            return

        rng = random.Random(42)
        now = datetime.now().replace(second=0, microsecond=0)
        categories: dict[str, Category] = {}
        for cat_name, name, sku, price, min_stock, opening, daily_out, target in PRODUCTS:
            if cat_name not in categories:
                categories[cat_name] = Category(name=cat_name)
                s.add(categories[cat_name])
                s.flush()

            final_qty, events = simulate(rng, opening, daily_out, target, min_stock)
            product = Product(
                name=name, sku=sku, category_id=categories[cat_name].id, quantity=final_qty,
                min_stock=min_stock, unit_price=Decimal(str(price)),
                created_at=now - timedelta(days=DAYS + 1),
            )
            s.add(product)
            s.flush()

            s.add(StockMovement(product_id=product.id, movement_type="IN", quantity=opening,
                                description="Açılış stoğu", created_at=now - timedelta(days=DAYS + 1)))
            for day, kind, amount in events:
                ts = now - timedelta(days=day - 1, hours=rng.randint(0, 8), minutes=rng.randint(0, 59))
                note = rng.choice(IN_NOTES if kind == "IN" else OUT_NOTES)
                s.add(StockMovement(product_id=product.id, movement_type=kind, quantity=amount,
                                    description=note, created_at=ts))

    with get_session() as s:
        n_products = s.scalar(select(func.count(Product.id)))
        n_moves = s.scalar(select(func.count(StockMovement.id)))
    print(f"Tamam: {len(categories)} kategori, {n_products} ürün, {n_moves} stok hareketi yüklendi.")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
