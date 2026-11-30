"""Dashboard, raporlar ve AI asistanı için hesaplamalar.

Tüm sayısal sonuçlar burada Python ile kesin olarak hesaplanır; LLM yalnızca yorumlar.
"""
from datetime import date, timedelta

import pandas as pd

from database.models import MovementType
from services import product_service, stock_service


def get_kpis() -> dict:
    products = product_service.list_products()
    movements = stock_service.list_movements(days=30)
    critical = products[products["quantity"] < products["min_stock"]]
    return {
        "total_products": int(len(products)),
        "total_units": int(products["quantity"].sum()) if not products.empty else 0,
        "critical_count": int(len(critical)),
        "out_of_stock_count": int((products["quantity"] == 0).sum()) if not products.empty else 0,
        "total_stock_value": float(products["stock_value"].sum()) if not products.empty else 0.0,
        "movements_30d": int(len(movements)),
    }


def critical_products() -> pd.DataFrame:
    """Mevcut stoğu minimum seviyenin altında olan aktif ürünler."""
    df = product_service.list_products()
    df = df[df["quantity"] < df["min_stock"]].copy()
    df["shortage"] = df["min_stock"] - df["quantity"]
    return df.sort_values(["quantity", "shortage"], ascending=[True, False])


def purchase_suggestions() -> pd.DataFrame:
    """Önerilen miktar = Minimum stok − Mevcut stok (yalnızca minimumun altındakiler)."""
    df = critical_products()
    df["suggested_qty"] = (df["min_stock"] - df["quantity"]).astype(int)
    df["estimated_cost"] = df["suggested_qty"] * df["unit_price"]
    return df[
        ["id", "sku", "name", "category", "quantity", "min_stock",
         "suggested_qty", "unit_price", "estimated_cost"]
    ].sort_values("estimated_cost", ascending=False)


def stock_by_category() -> pd.DataFrame:
    df = product_service.list_products()
    if df.empty:
        return pd.DataFrame(columns=["category", "product_count", "total_qty", "total_value"])
    return (
        df.groupby("category", as_index=False)
        .agg(
            product_count=("id", "count"),
            total_qty=("quantity", "sum"),
            total_value=("stock_value", "sum"),
        )
        .sort_values("total_value", ascending=False)
    )


def daily_movements(days: int = 30) -> pd.DataFrame:
    """Son N gün için günlük giriş/çıkış adetleri (boş günler 0)."""
    start = date.today() - timedelta(days=days - 1)
    index = pd.date_range(start, date.today(), freq="D")
    df = stock_service.list_movements(days=days)
    result = pd.DataFrame(index=index, data={"IN": 0, "OUT": 0})
    if not df.empty:
        df["day"] = pd.to_datetime(df["created_at"]).dt.normalize()
        pivot = df.pivot_table(
            index="day", columns="movement_type", values="quantity", aggfunc="sum", fill_value=0
        )
        result = result.add(pivot.reindex(index, fill_value=0), fill_value=0)
    result = result[["IN", "OUT"]].astype(int)
    result.index.name = "day"
    return result.reset_index()


def top_outgoing(days: int = 30, limit: int = 5) -> pd.DataFrame:
    df = stock_service.list_movements(movement_type=MovementType.OUT, days=days)
    if df.empty:
        return pd.DataFrame(columns=["product", "sku", "total_out", "movement_count"])
    return (
        df.groupby(["product", "sku"], as_index=False)
        .agg(total_out=("quantity", "sum"), movement_count=("id", "count"))
        .sort_values("total_out", ascending=False)
        .head(limit)
    )


def product_turnover(days: int = 30) -> pd.DataFrame:
    """Ürün bazlı analiz: son N günde çıkış ve mevcut stokla kaç gün yeteceği."""
    products = product_service.list_products()
    outs = stock_service.list_movements(movement_type=MovementType.OUT, days=days)
    out_sum = outs.groupby("product_id")["quantity"].sum() if not outs.empty else pd.Series(dtype=int)
    products["out_qty"] = products["id"].map(out_sum).fillna(0).astype(int)
    products["daily_avg_out"] = products["out_qty"] / days
    products["days_of_cover"] = products.apply(
        lambda r: round(r["quantity"] / r["daily_avg_out"], 1) if r["daily_avg_out"] > 0 else None,
        axis=1,
    )
    return products
