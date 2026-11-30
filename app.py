"""ERPilot AI – giriş noktası.  Çalıştırma: streamlit run app.py"""
import streamlit as st

from ai import ollama_client
from config import DATABASE_URL
from ui import components as ui

st.set_page_config(page_title="ERPilot AI", page_icon="🧭", layout="wide")
ui.inject_css()


@st.cache_resource(show_spinner="Veritabanı hazırlanıyor...")
def _init_database() -> None:
    from database.connection import init_db

    init_db()


@st.cache_data(ttl=30, show_spinner=False)
def _ai_status() -> dict:
    return ollama_client.status()


try:
    _init_database()
except Exception as exc:
    st.error("PostgreSQL bağlantısı kurulamadı.", icon="🛑")
    safe_url = DATABASE_URL.split("@")[-1]
    st.markdown(
        f"""
Bağlanılmaya çalışılan adres: `{safe_url}`

1. PostgreSQL servisinin çalıştığından emin olun.
2. Proje klasöründeki `.env` dosyasında `DATABASE_URL` değerini kontrol edin
   (örnek: `postgresql+psycopg2://postgres:SIFRENIZ@localhost:5432/erpilot`).
3. Sayfayı yenileyin.
"""
    )
    with st.expander("Teknik detay"):
        st.code(str(exc))
    st.stop()

pages = [
    st.Page("views/dashboard.py", title="Dashboard", icon=":material/dashboard:", default=True),
    st.Page("views/products.py", title="Ürün Yönetimi", icon=":material/inventory_2:"),
    st.Page("views/stock.py", title="Stok Hareketleri", icon=":material/swap_vert:"),
    st.Page("views/assistant.py", title="AI Asistanı", icon=":material/auto_awesome:"),
]

nav = st.navigation(pages, position="hidden")

with st.sidebar:
    ui.brand()
    for page in pages:
        st.page_link(page, label=page.title, icon=page.icon)
    st.divider()
    ui.ai_status_pill(_ai_status())
    st.caption("Veriler yerel PostgreSQL'de, AI yerel Ollama'da çalışır. Hiçbir veri internete gönderilmez.")

nav.run()
