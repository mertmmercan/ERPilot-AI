import plotly.graph_objects as go
import streamlit as st

from ai import assistant, ollama_client, prompts
from services import analytics_service
from ui import components as ui

ui.page_header("AI Asistanı", "Stok verileriniz hakkında soru sorun · yerel Qwen modeli ile")

status = ollama_client.status()
ai_ready = status["online"] and status["model_ready"]
if not status["online"]:
    st.warning("Ollama çalışmıyor. Asistan, AI yorumu yerine ham sistem verilerini gösterecek. "
               "Başlatmak için: `ollama serve`", icon="🔌")
elif not status["model_ready"]:
    st.warning(f"`{status['model']}` modeli bulunamadı. İndirmek için: `ollama pull {status['model']}`", icon="📥")


def answer(question: str, history: list[dict]) -> tuple[str, str]:
    """Soruyu yanıtlar; (yanıt, kullanılan veri bağlamı) döner."""
    ctx = assistant.build_context(question)
    if ai_ready:
        try:
            text = st.write_stream(ollama_client.chat_stream(assistant.build_messages(question, ctx, history)))
            return text, ctx.text
        except ollama_client.AIUnavailableError as e:
            st.error(str(e), icon="🔌")
    fallback = "**AI şu an kullanılamıyor — sistemdeki ilgili veriler:**\n\n" + ctx.text
    st.markdown(fallback)
    return fallback, ctx.text


tab_chat, tab_buy, tab_crit = st.tabs(["💬 Sohbet", "🛒 Satın alma önerileri", "⚠️ Kritik stok analizi"])

# ------------------------------------------------------------------ sohbet
with tab_chat:
    if "chat" not in st.session_state:
        st.session_state.chat = []

    top = st.columns([6, 1])
    top[0].caption("Önerilen sorular")
    if top[1].button("Temizle", use_container_width=True, disabled=not st.session_state.chat):
        st.session_state.chat = []
        st.rerun()

    pending = None
    cols = st.columns(3)
    for i, q in enumerate(prompts.SUGGESTED_QUESTIONS):
        if cols[i % 3].button(q, key=f"sq_{i}", use_container_width=True):
            pending = q

    chat_box = st.container(height=480, border=True)
    with chat_box:
        placeholder = st.empty()
        if not st.session_state.chat:
            placeholder.markdown(
                "<div style='text-align:center;color:#9CA3AF;padding-top:150px'>"
                "Merhaba! Stoklarınız hakkında bir soru sorun.<br>"
                "Yanıtlar yalnızca sistemdeki gerçek verilere dayanır.</div>",
                unsafe_allow_html=True,
            )
        for msg in st.session_state.chat:
            with st.chat_message(msg["role"], avatar="🧑‍💼" if msg["role"] == "user" else "✨"):
                st.markdown(msg["content"])
                if msg.get("context"):
                    with st.expander("Yanıtın dayandığı sistem verisi"):
                        st.markdown(msg["context"].replace("## ", "##### "))

    typed = st.chat_input("Örn: Toner stoğum ne durumda?")
    question = typed or pending
    if question:
        history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat]
        placeholder.empty()
        with chat_box:
            with st.chat_message("user", avatar="🧑‍💼"):
                st.markdown(question)
            with st.chat_message("assistant", avatar="✨"):
                reply, context = answer(question, history)
                with st.expander("Yanıtın dayandığı sistem verisi"):
                    st.markdown(context.replace("## ", "##### "))
        st.session_state.chat += [
            {"role": "user", "content": question},
            {"role": "assistant", "content": reply, "context": context},
        ]

# --------------------------------------------------------- satın alma önerisi
with tab_buy:
    st.caption("Önerilen miktar = **Minimum stok − Mevcut stok**. Hesaplama Python ile yapılır; "
               "AI yalnızca yorumlar, miktarları değiştiremez.")
    sugg = analytics_service.purchase_suggestions()
    if sugg.empty:
        st.success("Minimum seviyenin altında ürün yok, satın alma gerekmiyor.", icon="✅")
    else:
        m1, m2, m3 = st.columns(3)
        with m1:
            ui.kpi_card("Alınacak ürün", f"{len(sugg)} çeşit", "Minimum altı ürünler", "box", "amber")
        with m2:
            ui.kpi_card("Toplam alım adedi", ui.number(sugg["suggested_qty"].sum()), "Önerilen", "activity", "blue")
        with m3:
            ui.kpi_card("Tahmini maliyet", ui.money_short(sugg["estimated_cost"].sum()), "Birim fiyat üzerinden", "wallet", "green")
        st.write("")
        st.dataframe(
            sugg.rename(columns={
                "sku": "SKU", "name": "Ürün", "category": "Kategori", "quantity": "Mevcut",
                "min_stock": "Minimum", "suggested_qty": "Önerilen alım", "unit_price": "Birim fiyat",
                "estimated_cost": "Tahmini maliyet"}).drop(columns=["id"]),
            hide_index=True,
            use_container_width=True,
            column_config={
                "Birim fiyat": st.column_config.NumberColumn(format="%.2f ₺"),
                "Tahmini maliyet": st.column_config.NumberColumn(format="%.2f ₺"),
                "Önerilen alım": st.column_config.ProgressColumn(
                    format="%d", min_value=0, max_value=int(sugg["suggested_qty"].max())),
            },
        )
        if st.button("✨ AI yorumu al", type="primary", disabled=not ai_ready):
            with st.container(border=True):
                question = prompts.PURCHASE_COMMENTARY_QUESTION
                ctx = assistant.purchase_context()
                try:
                    st.write_stream(ollama_client.chat_stream(assistant.build_messages(question, ctx)))
                except ollama_client.AIUnavailableError as e:
                    st.error(str(e))

# ------------------------------------------------------- kritik stok analizi
with tab_crit:
    turnover = analytics_service.product_turnover(30)
    crit = turnover[turnover["quantity"] < turnover["min_stock"]].sort_values("quantity")
    if crit.empty:
        st.success("Kritik seviyede ürün yok.", icon="✅")
    else:
        with st.container(border=True):
            st.markdown("**Mevcut stok vs. minimum seviye**")
            fig = go.Figure()
            fig.add_bar(x=crit["name"], y=crit["quantity"], name="Mevcut", marker_color=ui.DANGER)
            fig.add_bar(x=crit["name"], y=crit["min_stock"], name="Minimum", marker_color="#E5E7EB")
            fig.update_layout(barmode="group")
            st.plotly_chart(ui.style_figure(fig), use_container_width=True)

        table = crit.rename(columns={
            "sku": "SKU", "name": "Ürün", "quantity": "Mevcut", "min_stock": "Minimum",
            "out_qty": "Son 30 gün çıkış", "days_of_cover": "Kaç gün yeter", "status": "Durum"})[
            ["SKU", "Ürün", "Mevcut", "Minimum", "Son 30 gün çıkış", "Kaç gün yeter", "Durum"]]
        st.dataframe(ui.style_status(table), hide_index=True, use_container_width=True,
                     column_config={"Kaç gün yeter": st.column_config.NumberColumn(
                         format="%.1f gün", help="Mevcut stok / son 30 günün günlük ortalama çıkışı")})
