"""Ürün ve kategori işlemleri."""
from decimal import Decimal, InvalidOperation

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from database import connection
from database.models import Category, MovementType, Product, StockMovement
from services import ValidationError

STATUS_OUT = "Tükendi"
STATUS_CRITICAL = "Kritik"
STATUS_OK = "Normal"
STATUS_PASSIVE = "Pasif"


def stock_status(quantity: int, min_stock: int, is_active: bool = True) -> str:
    if not is_active:
        return STATUS_PASSIVE
    if quantity == 0:
        return STATUS_OUT
    if quantity < min_stock:
        return STATUS_CRITICAL
    return STATUS_OK


# ---------------------------------------------------------------- kategoriler
def list_categories() -> list[dict]:
    with connection.get_session() as s:
        rows = s.execute(
            select(Category.id, Category.name, func.count(Product.id))
            .outerjoin(Product, (Product.category_id == Category.id) & Product.is_active)
            .group_by(Category.id)
            .order_by(Category.name)
        ).all()
    return [{"id": r[0], "name": r[1], "product_count": r[2]} for r in rows]


def create_category(name: str) -> int:
    name = (name or "").strip()
    if not name:
        raise ValidationError("Kategori adı boş olamaz.")
    with connection.get_session() as s:
        if s.scalar(select(Category.id).where(func.lower(Category.name) == name.lower())):
            raise ValidationError(f"'{name}' kategorisi zaten var.")
        category = Category(name=name)
        s.add(category)
        s.flush()
        return category.id


def delete_category(category_id: int) -> None:
    with connection.get_session() as s:
        used = s.scalar(select(func.count(Product.id)).where(Product.category_id == category_id))
        if used:
            raise ValidationError("Bu kategoride ürün bulunduğu için silinemez.")
        category = s.get(Category, category_id)
        if category:
            s.delete(category)


# --------------------------------------------------------------------- ürünler
def _clean_product_fields(name, sku, min_stock, unit_price):
    name = (name or "").strip()
    sku = (sku or "").strip().upper()
    if not name:
        raise ValidationError("Ürün adı boş olamaz.")
    if not sku:
        raise ValidationError("SKU boş olamaz.")
    if min_stock is None or int(min_stock) < 0:
        raise ValidationError("Minimum stok negatif olamaz.")
    try:
        price = Decimal(str(unit_price))
    except (InvalidOperation, TypeError):
        raise ValidationError("Birim fiyat geçersiz.")
    if price < 0:
        raise ValidationError("Birim fiyat negatif olamaz.")
    return name, sku, int(min_stock), price


def _ensure_unique_sku(session, sku: str, exclude_id: int | None = None) -> None:
    query = select(Product.id).where(Product.sku == sku)
    if exclude_id is not None:
        query = query.where(Product.id != exclude_id)
    if session.scalar(query):
        raise ValidationError(f"'{sku}' SKU'su başka bir üründe kullanılıyor.")


def create_product(
    name: str,
    sku: str,
    category_id: int | None,
    min_stock: int,
    unit_price,
    initial_quantity: int = 0,
) -> int:
    name, sku, min_stock, price = _clean_product_fields(name, sku, min_stock, unit_price)
    initial_quantity = int(initial_quantity or 0)
    if initial_quantity < 0:
        raise ValidationError("Açılış stoğu negatif olamaz.")
    try:
        with connection.get_session() as s:
            _ensure_unique_sku(s, sku)
            product = Product(
                name=name,
                sku=sku,
                category_id=category_id,
                min_stock=min_stock,
                unit_price=price,
                quantity=initial_quantity,
            )
            s.add(product)
            s.flush()
            # Açılış stoğu da denetlenebilir olsun diye hareket olarak kaydedilir.
            if initial_quantity > 0:
                s.add(
                    StockMovement(
                        product_id=product.id,
                        movement_type=MovementType.IN,
                        quantity=initial_quantity,
                        description="Açılış stoğu",
                    )
                )
            return product.id
    except IntegrityError:
        raise ValidationError(f"'{sku}' SKU'su başka bir üründe kullanılıyor.")


def update_product(
    product_id: int, name: str, sku: str, category_id: int | None, min_stock: int, unit_price
) -> None:
    """Miktar burada değiştirilemez; miktar yalnızca stok hareketleriyle değişir."""
    name, sku, min_stock, price = _clean_product_fields(name, sku, min_stock, unit_price)
    try:
        with connection.get_session() as s:
            product = s.get(Product, product_id)
            if not product:
                raise ValidationError("Ürün bulunamadı.")
            _ensure_unique_sku(s, sku, exclude_id=product_id)
            product.name = name
            product.sku = sku
            product.category_id = category_id
            product.min_stock = min_stock
            product.unit_price = price
    except IntegrityError:
        raise ValidationError(f"'{sku}' SKU'su başka bir üründe kullanılıyor.")


def delete_product(product_id: int) -> str:
    """Hareketi olan ürün pasife alınır, olmayan tamamen silinir.

    Dönüş: "deleted" veya "deactivated".
    """
    with connection.get_session() as s:
        product = s.get(Product, product_id)
        if not product:
            raise ValidationError("Ürün bulunamadı.")
        has_movements = s.scalar(
            select(func.count(StockMovement.id)).where(StockMovement.product_id == product_id)
        )
        if has_movements:
            product.is_active = False
            return "deactivated"
        s.delete(product)
        return "deleted"


def set_product_active(product_id: int, active: bool) -> None:
    with connection.get_session() as s:
        product = s.get(Product, product_id)
        if not product:
            raise ValidationError("Ürün bulunamadı.")
        product.is_active = active


def get_product(product_id: int) -> dict | None:
    df = list_products(include_inactive=True)
    match = df[df["id"] == product_id]
    return None if match.empty else match.iloc[0].to_dict()


PRODUCT_COLUMNS = [
    "id", "sku", "name", "category_id", "category", "quantity", "min_stock",
    "unit_price", "stock_value", "status", "is_active", "created_at",
]


def list_products(
    include_inactive: bool = False,
    category_id: int | None = None,
    search: str | None = None,
) -> pd.DataFrame:
    query = select(
        Product.id,
        Product.sku,
        Product.name,
        Product.category_id,
        Category.name.label("category"),
        Product.quantity,
        Product.min_stock,
        Product.unit_price,
        Product.is_active,
        Product.created_at,
    ).outerjoin(Category, Category.id == Product.category_id)
    if not include_inactive:
        query = query.where(Product.is_active.is_(True))
    if category_id:
        query = query.where(Product.category_id == category_id)
    if search:
        pattern = f"%{search.strip().lower()}%"
        query = query.where(
            func.lower(Product.name).like(pattern) | func.lower(Product.sku).like(pattern)
        )
    query = query.order_by(Product.name)

    with connection.get_session() as s:
        rows = s.execute(query).mappings().all()

    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=PRODUCT_COLUMNS)
    df["category"] = df["category"].fillna("Kategorisiz")
    df["unit_price"] = df["unit_price"].astype(float)
    df["stock_value"] = df["quantity"] * df["unit_price"]
    df["status"] = [
        stock_status(q, m, a) for q, m, a in zip(df["quantity"], df["min_stock"], df["is_active"])
    ]
    return df[PRODUCT_COLUMNS]
