"""Stok giriş/çıkış işlemleri.

İş kuralları:
- Miktar pozitif tam sayı olmalı.
- Çıkış mevcut stoğu aşamaz; stok asla negatif olmaz.
- Stok güncellemesi ve hareket kaydı aynı transaction içinde yapılır.
"""
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import select

from database import connection
from database.models import Category, MovementType, Product, StockMovement
from services import ValidationError


def _validate_quantity(quantity) -> int:
    try:
        value = int(quantity)
    except (TypeError, ValueError):
        raise ValidationError("Miktar bir tam sayı olmalı.")
    if value != quantity and not isinstance(quantity, str):
        raise ValidationError("Miktar bir tam sayı olmalı.")
    if value <= 0:
        raise ValidationError("Miktar sıfırdan büyük olmalı.")
    return value


def _apply_movement(product_id: int, movement_type: str, quantity, description: str | None) -> dict:
    quantity = _validate_quantity(quantity)
    with connection.get_session() as s:
        # Eşzamanlı işlemlerde tutarlılık için satır kilitlenir (PostgreSQL).
        product = s.execute(
            select(Product).where(Product.id == product_id).with_for_update()
        ).scalar_one_or_none()
        if product is None:
            raise ValidationError("Ürün bulunamadı.")
        if not product.is_active:
            raise ValidationError("Pasif ürün için stok hareketi yapılamaz.")

        if movement_type == MovementType.OUT:
            if quantity > product.quantity:
                raise ValidationError(
                    f"Yetersiz stok: mevcut {product.quantity}, istenen {quantity}."
                )
            product.quantity -= quantity
        else:
            product.quantity += quantity

        s.add(
            StockMovement(
                product_id=product.id,
                movement_type=movement_type,
                quantity=quantity,
                description=(description or "").strip() or None,
            )
        )
        return {
            "product_id": product.id,
            "name": product.name,
            "quantity": product.quantity,
            "min_stock": product.min_stock,
            "is_critical": product.quantity < product.min_stock,
        }


def stock_in(product_id: int, quantity, description: str | None = None) -> dict:
    return _apply_movement(product_id, MovementType.IN, quantity, description)


def stock_out(product_id: int, quantity, description: str | None = None) -> dict:
    return _apply_movement(product_id, MovementType.OUT, quantity, description)


MOVEMENT_COLUMNS = [
    "id", "created_at", "product_id", "sku", "product", "category",
    "movement_type", "quantity", "description",
]


def list_movements(
    product_id: int | None = None,
    movement_type: str | None = None,
    days: int | None = None,
    limit: int | None = None,
) -> pd.DataFrame:
    query = (
        select(
            StockMovement.id,
            StockMovement.created_at,
            StockMovement.product_id,
            Product.sku,
            Product.name.label("product"),
            Category.name.label("category"),
            StockMovement.movement_type,
            StockMovement.quantity,
            StockMovement.description,
        )
        .join(Product, Product.id == StockMovement.product_id)
        .outerjoin(Category, Category.id == Product.category_id)
        .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
    )
    if product_id:
        query = query.where(StockMovement.product_id == product_id)
    if movement_type:
        query = query.where(StockMovement.movement_type == movement_type)
    if days:
        query = query.where(StockMovement.created_at >= datetime.now() - timedelta(days=days))
    if limit:
        query = query.limit(limit)

    with connection.get_session() as s:
        rows = s.execute(query).mappings().all()
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=MOVEMENT_COLUMNS)
    df["category"] = df["category"].fillna("Kategorisiz")
    return df[MOVEMENT_COLUMNS]
