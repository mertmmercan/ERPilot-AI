import streamlit as st

from services import ValidationError, product_service, stock_service
from ui import components as ui

ui.page_header("Stok Hareketleri", "Stok girişi ve çıkışı yapın, işlem geçmişini inceleyin")
ui.show_flash()

products = product_service.list_products()

left, right = st.columns([1, 1.6])

with left:
    with st.container(border=True):
        st.markdown("**Yeni stok hareketi**")
        if products.empty:
            st.info("Önce Ürün Yönetimi sayfasından ürün ekleyin.")
        else:
            kind = st.radio("İşlem türü", ["Stok girişi", "Stok çıkışı"], horizontal=True,
                            label_visibility="collapsed")
            labels = {r["id"]: f"{r['sku']} · {r['name']}" for r in products.to_dict("records")}
            pid = st.selectbox("Ürün", list(labels), format_func=labels.get)
            p = products[products["id"] == pid].iloc[0]

            s1, s2 = st.columns(2)
            s1.metric("Mevcut stok", int(p["quantity"]))
            s2.metric("Minimum stok", int(p["min_stock"]))

            with st.form(ui.form_key("movement")):
                qty = st.number_input("Miktar", min_value=1, step=1, value=1)
                desc = st.text_input("Açıklama", placeholder="ör. Tedarikçi teslimatı, Satış #1024")
                submitted = st.form_submit_button(
                    "Girişi kaydet" if kind == "Stok girişi" else "Çıkışı kaydet", type="primary",
                    use_container_width=True)
            if submitted:
                try:
                    if kind == "Stok girişi":
                        r = stock_service.stock_in(int(pid), qty, desc)
                        ui.flash(f"{qty} adet giriş yapıldı. Yeni stok: {r['quantity']}.")
                    else:
                        r = stock_service.stock_out(int(pid), qty, desc)
                        if r["is_critical"]:
                            ui.flash(
                                f"{qty} adet çıkış yapıldı. ⚠️ '{r['name']}' kritik seviyede: "
                                f"stok {r['quantity']}, minimum {r['min_stock']}.", "warning")
                        else:
                            ui.flash(f"{qty} adet çıkış yapıldı. Yeni stok: {r['quantity']}.")
                    ui.reset_form("movement")
                    st.rerun()
                except ValidationError as e:
                    st.error(str(e), icon="❌")

with right:
    with st.container(border=True):
        st.markdown("**İşlem geçmişi**")
        f1, f2, f3 = st.columns([2, 1.2, 1.2])
        all_products = product_service.list_products(include_inactive=True)
        hist_labels = {0: "Tüm ürünler"} | {r["id"]: f"{r['sku']} · {r['name']}"
                                             for r in all_products.to_dict("records")}
        hp = f1.selectbox("Ürün filtresi", list(hist_labels), format_func=hist_labels.get,
                          label_visibility="collapsed")
        ht = f2.selectbox("Tür", ["Tümü", "Giriş", "Çıkış"], label_visibility="collapsed")
        period = f3.selectbox("Dönem", ["Son 7 gün", "Son 30 gün", "Son 90 gün", "Tümü"], index=1,
                              label_visibility="collapsed")
        days = {"Son 7 gün": 7, "Son 30 gün": 30, "Son 90 gün": 90, "Tümü": None}[period]
        mtype = {"Tümü": None, "Giriş": "IN", "Çıkış": "OUT"}[ht]

        history = stock_service.list_movements(product_id=hp or None, movement_type=mtype, days=days)
        if history.empty:
            st.caption("Seçilen filtrelerde hareket yok.")
        else:
            total_in = int(history.loc[history["movement_type"] == "IN", "quantity"].sum())
            total_out = int(history.loc[history["movement_type"] == "OUT", "quantity"].sum())
            m1, m2, m3 = st.columns(3)
            m1.metric("İşlem sayısı", len(history))
            m2.metric("Toplam giriş", ui.number(total_in))
            m3.metric("Toplam çıkış", ui.number(total_out))
            st.dataframe(
                ui.style_movement(ui.movements_table(history)),
                hide_index=True,
                use_container_width=True,
                height=430,
            )
