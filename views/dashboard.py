import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from services import analytics_service, stock_service
from ui import components as ui

ui.page_header("Dashboard", "Stok durumunuza genel bakış")

kpis = analytics_service.get_kpis()

if kpis["total_products"] == 0:
    st.info(
        "Henüz ürün yok. **Ürün Yönetimi** sayfasından ürün ekleyebilir veya "
        "`python scripts/seed_data.py` komutuyla örnek veri yükleyebilirsiniz.",
        icon="👋",
    )
    st.stop()

c1, c2, c3, c4 = st.columns(4)
with c1:
    ui.kpi_card("Toplam Ürün", ui.number(kpis["total_products"]),
                f"{ui.number(kpis['total_units'])} adet stokta", "box", "green")
with c2:
    ui.kpi_card("Kritik Stok", f"{kpis['critical_count']} ürün",
                f"{kpis['out_of_stock_count']} ürün tükendi", "alert",
                "red" if kpis["critical_count"] else "green")
with c3:
    ui.kpi_card("Toplam Stok Değeri", ui.money_short(kpis["total_stock_value"]),
                "Miktar × birim fiyat", "wallet", "blue")
with c4:
    ui.kpi_card("Stok Hareketi", ui.number(kpis["movements_30d"]),
                "Son 30 gün", "activity", "amber")

st.write("")

left, right = st.columns([2, 1])
with left, st.container(border=True):
    st.markdown("**Stok hareketleri** · son 30 gün")
    daily = analytics_service.daily_movements(30)
    fig = go.Figure()
    fig.add_bar(x=daily["day"], y=daily["IN"], name="Giriş", marker_color=ui.IN_COLOR)
    fig.add_bar(x=daily["day"], y=daily["OUT"], name="Çıkış", marker_color=ui.OUT_COLOR)
    fig.update_layout(barmode="group", bargap=0.35)
    fig.update_xaxes(tickformat="%d.%m")
    st.plotly_chart(ui.style_figure(fig), use_container_width=True)

with right, st.container(border=True):
    st.markdown("**Kategori bazında stok değeri**")
    cats = analytics_service.stock_by_category()
    fig = px.pie(cats, names="category", values="total_value", hole=0.62,
                 color_discrete_sequence=ui.CHART_PALETTE)
    fig.update_traces(textinfo="percent", hovertemplate="%{label}<br>%{value:,.2f} ₺<extra></extra>")
    fig = ui.style_figure(fig)
    fig.update_layout(legend=dict(orientation="v", y=0.5, x=1.0, yanchor="middle", xanchor="left"))
    st.plotly_chart(fig, use_container_width=True)

left, right = st.columns([1, 1])
with left, st.container(border=True):
    st.markdown("**⚠️ Kritik stok listesi**")
    critical = analytics_service.critical_products()
    if critical.empty:
        st.success("Tüm ürünler minimum stok seviyesinin üzerinde.", icon="✅")
    else:
        table = critical.rename(columns={
            "sku": "SKU", "name": "Ürün", "quantity": "Mevcut", "min_stock": "Minimum",
            "shortage": "Eksik", "status": "Durum"})[["Ürün", "Mevcut", "Minimum", "Eksik", "Durum"]]
        st.dataframe(ui.style_status(table), hide_index=True, use_container_width=True, height=300)

with right, st.container(border=True):
    st.markdown("**En çok çıkış yapılan ürünler** · son 30 gün")
    top = analytics_service.top_outgoing(30, 7)
    if top.empty:
        st.caption("Son 30 günde stok çıkışı yok.")
    else:
        fig = px.bar(top.sort_values("total_out"), x="total_out", y="product", orientation="h",
                     color_discrete_sequence=[ui.OUT_COLOR], text="total_out")
        fig.update_traces(hovertemplate="%{y}: %{x} adet<extra></extra>", textposition="outside", cliponaxis=False)
        st.plotly_chart(ui.style_figure(fig, height=300), use_container_width=True)

with st.container(border=True):
    st.markdown("**Son stok hareketleri**")
    recent = stock_service.list_movements(limit=8)
    if recent.empty:
        st.caption("Henüz hareket yok.")
    else:
        st.dataframe(
            ui.style_movement(ui.movements_table(recent)),
            hide_index=True,
            use_container_width=True,
        )
