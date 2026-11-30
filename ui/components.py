"""Ortak arayüz bileşenleri: tema CSS'i, KPI kartları, rozetler, grafik stili."""
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import CURRENCY

PRIMARY = "#0E9F6E"
IN_COLOR = "#0E9F6E"
OUT_COLOR = "#F59E0B"
DANGER = "#DC2626"
MUTED = "#6B7280"
CHART_PALETTE = ["#0E9F6E", "#3B82F6", "#F59E0B", "#8B5CF6", "#EC4899", "#14B8A6", "#64748B"]

ICONS = {
    "box": '<path d="M21 8l-9-5-9 5 9 5 9-5z"/><path d="M3 8v8l9 5 9-5V8"/><path d="M12 13v8"/>',
    "alert": '<path d="M12 9v4"/><path d="M12 17h.01"/><path d="M10.3 3.9L1.8 18a2 2 0 001.7 3h17a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z"/>',
    "wallet": '<rect x="2" y="6" width="20" height="14" rx="2"/><path d="M16 13h2"/><path d="M2 10h20"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
}

TONES = {
    "green": ("#ECFDF5", "#0E9F6E"),
    "red": ("#FEF2F2", "#DC2626"),
    "blue": ("#EFF6FF", "#2563EB"),
    "amber": ("#FFFBEB", "#D97706"),
}

STATUS_STYLES = {
    "Normal": ("#ECFDF5", "#047857"),
    "Kritik": ("#FFF7ED", "#C2410C"),
    "Tükendi": ("#FEF2F2", "#B91C1C"),
    "Pasif": ("#F3F4F6", "#6B7280"),
}

CSS = """
<style>
.block-container {padding-top: 3.2rem; padding-bottom: 3rem; max-width: 1280px;}
[data-testid="stSidebar"] {border-right: 1px solid #E5E7EB;}
h1, h2, h3 {letter-spacing: -0.01em;}

.page-header {margin-bottom: 1.25rem;}
.page-header h1 {font-size: 1.75rem; font-weight: 700; margin: 0; padding: 0;}
.page-header p {color: #6B7280; margin: .25rem 0 0 0; font-size: .95rem;}

.kpi-card {
  background: #FFFFFF; border: 1px solid #E5E7EB; border-radius: 14px;
  padding: 1rem 1.1rem; display: flex; gap: .9rem; align-items: center;
  box-shadow: 0 1px 2px rgba(16,24,40,.04); height: 100%;
}
.kpi-icon {width: 44px; height: 44px; border-radius: 12px; display: flex;
  align-items: center; justify-content: center; flex-shrink: 0;}
.kpi-icon svg {width: 22px; height: 22px; fill: none; stroke-width: 2;
  stroke-linecap: round; stroke-linejoin: round;}
.kpi-label {color: #6B7280; font-size: .8rem; font-weight: 500;}
.kpi-value {font-size: 1.35rem; white-space: nowrap; font-weight: 700; color: #111827; line-height: 1.2;
  font-variant-numeric: tabular-nums;}
.kpi-sub {color: #9CA3AF; font-size: .75rem;}

.badge {display: inline-block; padding: .15rem .55rem; border-radius: 999px;
  font-size: .75rem; font-weight: 600;}

.brand {display: flex; align-items: center; gap: .6rem; padding: .25rem 0 1rem 0;}
.brand-logo {width: 36px; height: 36px; border-radius: 10px; background: #0E9F6E;
  color: #fff; display: flex; align-items: center; justify-content: center;
  font-weight: 800; font-size: 1rem;}
.brand-name {font-weight: 700; font-size: 1.05rem; color: #111827; line-height: 1.1;}
.brand-sub {font-size: .72rem; color: #6B7280;}

.ai-pill {display: flex; align-items: center; gap: .45rem; font-size: .8rem;
  padding: .45rem .7rem; border-radius: 10px; border: 1px solid #E5E7EB; background: #FFF;}
.ai-dot {width: 8px; height: 8px; border-radius: 50%;}

[data-testid="stVerticalBlockBorderWrapper"] > div > [data-testid="stVerticalBlock"] {gap: .75rem;}
div[data-testid="stForm"] {background: #FFFFFF; border-radius: 14px; border-color: #E5E7EB;}
.stTabs [data-baseweb="tab-list"] {gap: .25rem;}
.stTabs [data-baseweb="tab"] {padding: .5rem 1rem;}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown(
        f'<div class="page-header"><h1>{escape(title)}</h1><p>{escape(subtitle)}</p></div>',
        unsafe_allow_html=True,
    )


def kpi_card(label: str, value: str, sub: str = "", icon: str = "box", tone: str = "green") -> None:
    bg, fg = TONES[tone]
    st.markdown(
        f"""<div class="kpi-card">
  <div class="kpi-icon" style="background:{bg}"><svg viewBox="0 0 24 24" stroke="{fg}">{ICONS[icon]}</svg></div>
  <div><div class="kpi-label">{escape(label)}</div><div class="kpi-value">{escape(value)}</div>
  <div class="kpi-sub">{escape(sub)}</div></div></div>""",
        unsafe_allow_html=True,
    )


def brand() -> None:
    st.markdown(
        '<div class="brand"><div class="brand-logo"><svg viewBox="0 0 24 24" width="20" height="20" fill="#fff"><path d="M12 2l7 19-7-4-7 4z"/></svg></div><div>'
        '<div class="brand-name">ERPilot AI</div>'
        '<div class="brand-sub">AI destekli stok yönetimi</div></div></div>',
        unsafe_allow_html=True,
    )


def ai_status_pill(status: dict) -> None:
    if status["online"] and status["model_ready"]:
        color, text = PRIMARY, f"AI hazır · {status['model']}"
    elif status["online"]:
        color, text = "#D97706", f"Model yok · ollama pull {status['model']}"
    else:
        color, text = DANGER, "AI çevrimdışı · stok işlemleri çalışır"
    st.markdown(
        f'<div class="ai-pill"><span class="ai-dot" style="background:{color}"></span>{escape(text)}</div>',
        unsafe_allow_html=True,
    )


def money(value: float) -> str:
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} {CURRENCY}"


def money_short(value: float) -> str:
    """KPI kartları için kuruşsuz tutar."""
    return f"{value:,.0f}".replace(",", ".") + f" {CURRENCY}"


def number(value: int | float) -> str:
    return f"{value:,.0f}".replace(",", ".")


def style_status(df: pd.DataFrame, column: str = "Durum"):
    """Durum sütununu renkli rozet gibi gösteren pandas Styler."""
    def css(value):
        bg, fg = STATUS_STYLES.get(value, ("transparent", "inherit"))
        return f"background-color: {bg}; color: {fg}; font-weight: 600;"

    return df.style.map(css, subset=[column]).format(precision=2, thousands=".", decimal=",")


def style_movement(df: pd.DataFrame, column: str = "Tür"):
    def css(value):
        color = IN_COLOR if value == "Giriş" else OUT_COLOR
        return f"color: {color}; font-weight: 700;"

    return df.style.map(css, subset=[column])


def style_figure(fig: go.Figure, height: int = 320) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=8, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color="#374151"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        hoverlabel=dict(bgcolor="#FFFFFF", font_size=12),
    )
    fig.update_xaxes(showgrid=False, linecolor="#E5E7EB", title=None)
    fig.update_yaxes(gridcolor="#F0F2F5", zeroline=False, title=None)
    return fig


def form_key(name: str) -> str:
    """Form anahtarı. Hata olursa girilen değerler korunur; yalnızca reset_form ile temizlenir."""
    return f"{name}_{st.session_state.get(f'_form_ver_{name}', 0)}"


def reset_form(name: str) -> None:
    st.session_state[f"_form_ver_{name}"] = st.session_state.get(f"_form_ver_{name}", 0) + 1


def flash(message: str, kind: str = "success") -> None:
    """Bir sonraki çalıştırmada gösterilecek mesaj (st.rerun sonrası kaybolmaz)."""
    st.session_state["_flash"] = (kind, message)


def show_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if item:
        kind, message = item
        icon = {"success": "✅", "warning": "⚠️", "error": "❌", "info": "ℹ️"}[kind]
        getattr(st, kind)(message, icon=icon)


MOVEMENT_LABELS = {"IN": "Giriş", "OUT": "Çıkış"}


def movements_table(df: pd.DataFrame) -> pd.DataFrame:
    """Hareket DataFrame'ini Türkçe sütunlarla gösterime hazırlar."""
    out = pd.DataFrame(
        {
            "Tarih": pd.to_datetime(df["created_at"]).dt.strftime("%d.%m.%Y %H:%M"),
            "SKU": df["sku"],
            "Ürün": df["product"],
            "Tür": df["movement_type"].map(MOVEMENT_LABELS),
            "Miktar": df["quantity"],
            "Açıklama": df["description"].fillna(""),
        }
    )
    return out
