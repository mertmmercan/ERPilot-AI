import streamlit as st

from services import ValidationError, product_service
from ui import components as ui

ui.page_header("Ürün Yönetimi", "Ürünleri ve kategorileri ekleyin, düzenleyin, pasife alın")
ui.show_flash()

categories = product_service.list_categories()
cat_names = {c["id"]: c["name"] for c in categories}
cat_options = [None] + list(cat_names)


def cat_label(cid):
    return "Kategorisiz" if cid is None else cat_names[cid]


tab_list, tab_new, tab_edit, tab_cat = st.tabs(
    ["📋 Ürün listesi", "➕ Yeni ürün", "✏️ Düzenle / Sil", "🏷️ Kategoriler"]
)

# ------------------------------------------------------------------ liste
with tab_list:
    f1, f2, f3, f4 = st.columns([3, 2, 2, 1.4])
    search = f1.text_input("Ara", placeholder="Ürün adı veya SKU", label_visibility="collapsed")
    category_filter = f2.selectbox("Kategori", [0] + list(cat_names), label_visibility="collapsed",
                                   format_func=lambda c: "Tüm kategoriler" if c == 0 else cat_names[c])
    status_filter = f3.selectbox("Durum", ["Tüm durumlar", "Normal", "Kritik", "Tükendi"],
                                 label_visibility="collapsed")
    show_passive = f4.toggle("Pasifler")

    df = product_service.list_products(include_inactive=show_passive,
                                       category_id=category_filter or None, search=search)
    if status_filter != "Tüm durumlar":
        df = df[df["status"] == status_filter]

    table = df.rename(columns={
        "sku": "SKU", "name": "Ürün", "category": "Kategori", "quantity": "Stok",
        "min_stock": "Min. stok", "unit_price": "Birim fiyat (₺)", "stock_value": "Stok değeri (₺)",
        "status": "Durum"})[["SKU", "Ürün", "Kategori", "Stok", "Min. stok", "Birim fiyat (₺)", "Stok değeri (₺)", "Durum"]]

    st.caption(f"{len(table)} ürün listeleniyor")
    st.dataframe(
        ui.style_status(table),
        hide_index=True,
        use_container_width=True,
        height=min(38 + 35 * max(len(table), 1), 560),
    )

# -------------------------------------------------------------- yeni ürün
with tab_new:
    with st.form(ui.form_key("new_product")):
        c1, c2 = st.columns([2, 1])
        name = c1.text_input("Ürün adı *")
        sku = c2.text_input("SKU *", placeholder="ör. KRT-A4-500")
        c1, c2, c3, c4 = st.columns(4)
        category_id = c1.selectbox("Kategori", cat_options, format_func=cat_label)
        unit_price = c2.number_input("Birim fiyat (₺)", min_value=0.0, step=1.0, format="%.2f")
        min_stock = c3.number_input("Minimum stok", min_value=0, step=1, value=10)
        initial_qty = c4.number_input("Açılış stoğu", min_value=0, step=1,
                                      help="Girilirse 'Açılış stoğu' açıklamalı bir giriş hareketi oluşturulur.")
        if st.form_submit_button("Ürünü kaydet", type="primary"):
            try:
                product_service.create_product(name, sku, category_id, min_stock, unit_price, initial_qty)
                ui.flash(f"'{name.strip()}' ürünü eklendi.")
                ui.reset_form("new_product")
                st.rerun()
            except ValidationError as e:
                st.error(str(e), icon="❌")

# ---------------------------------------------------------- düzenle / sil
with tab_edit:
    all_products = product_service.list_products(include_inactive=True)
    if all_products.empty:
        st.info("Düzenlenecek ürün yok.")
    else:
        labels = {
            r["id"]: f"{r['sku']} · {r['name']}" + ("  (pasif)" if not r["is_active"] else "")
            for r in all_products.to_dict("records")
        }
        pid = st.selectbox("Ürün seçin", list(labels), format_func=labels.get)
        p = all_products[all_products["id"] == pid].iloc[0]

        m1, m2, m3 = st.columns(3)
        m1.metric("Mevcut stok", int(p["quantity"]))
        m2.metric("Stok değeri", ui.money(p["stock_value"]))
        m3.metric("Durum", p["status"])

        with st.form(f"edit_{pid}"):
            c1, c2 = st.columns([2, 1])
            name = c1.text_input("Ürün adı", p["name"])
            sku = c2.text_input("SKU", p["sku"])
            c1, c2, c3 = st.columns(3)
            current_cat = None if p["category_id"] != p["category_id"] else p["category_id"]  # NaN kontrolü
            current_cat = int(current_cat) if current_cat is not None else None
            category_id = c1.selectbox("Kategori", cat_options, format_func=cat_label,
                                       index=cat_options.index(current_cat) if current_cat in cat_options else 0)
            unit_price = c2.number_input("Birim fiyat (₺)", min_value=0.0, step=1.0, format="%.2f",
                                         value=float(p["unit_price"]))
            min_stock = c3.number_input("Minimum stok", min_value=0, step=1, value=int(p["min_stock"]))
            st.caption("Stok miktarı buradan değiştirilemez; **Stok Hareketleri** sayfasından giriş/çıkış yapın.")
            if st.form_submit_button("Değişiklikleri kaydet", type="primary"):
                try:
                    product_service.update_product(int(pid), name, sku, category_id, min_stock, unit_price)
                    ui.flash("Ürün güncellendi.")
                    st.rerun()
                except ValidationError as e:
                    st.error(str(e), icon="❌")

        with st.container(border=True):
            if p["is_active"]:
                st.markdown("**Ürünü sil**")
                st.caption("Stok hareketi olan ürünler geçmişi korumak için silinmez, **pasife alınır**.")
                confirm = st.checkbox("Bu işlemi onaylıyorum", key=f"confirm_{pid}")
                if st.button("Sil / pasife al", disabled=not confirm, key=f"del_{pid}"):
                    result = product_service.delete_product(int(pid))
                    ui.flash("Ürün silindi." if result == "deleted"
                             else "Ürünün geçmiş hareketleri olduğu için pasife alındı.",
                             "success" if result == "deleted" else "info")
                    st.rerun()
            else:
                st.markdown("**Ürün pasif durumda**")
                if st.button("Tekrar aktifleştir", key=f"act_{pid}"):
                    product_service.set_product_active(int(pid), True)
                    ui.flash("Ürün tekrar aktif.")
                    st.rerun()

# ------------------------------------------------------------ kategoriler
with tab_cat:
    left, right = st.columns([1, 1.4])
    with left:
        with st.form(ui.form_key("new_category")):
            cname = st.text_input("Yeni kategori adı")
            if st.form_submit_button("Kategori ekle", type="primary"):
                try:
                    product_service.create_category(cname)
                    ui.flash(f"'{cname.strip()}' kategorisi eklendi.")
                    ui.reset_form("new_category")
                    st.rerun()
                except ValidationError as e:
                    st.error(str(e), icon="❌")
    with right:
        if not categories:
            st.caption("Henüz kategori yok.")
        for c in categories:
            row = st.columns([3, 1.2, 0.8])
            row[0].markdown(f"**{c['name']}**")
            row[1].caption(f"{c['product_count']} aktif ürün")
            if row[2].button("Sil", key=f"delcat_{c['id']}"):
                try:
                    product_service.delete_category(c["id"])
                    ui.flash(f"'{c['name']}' kategorisi silindi.")
                    st.rerun()
                except ValidationError as e:
                    st.error(str(e), icon="❌")
