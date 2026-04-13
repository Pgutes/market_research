import logging
from pathlib import Path

import streamlit as st

# ─── Setup de logging ─────────────────────────────────────────────────────────
Path("logs").mkdir(exist_ok=True)
Path("data").mkdir(exist_ok=True)

logging.basicConfig(
    filename="logs/app.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

# ─── Estilos y vistas ─────────────────────────────────────────────────────────
from styles.global_css import GLOBAL_CSS
from views.cache import init_session_cache
from views import (
    tab_precios, tab_populares, tab_seo,
    tab_mercado, tab_evolucion, tab_tendencias,
    tab_resumen, tab_keywords, tab_audit, tab_social, tab_google_ads, tab_tiktok,
    tab_backlinks, tab_rank_tracker, tab_exports,
)

# ─── Inicializar session_state con caché persistida ──────────────────────────
init_session_cache(st)

# ─── Configuración de página ──────────────────────────────────────────────────
st.set_page_config(
    page_title="FullDash — Market Intelligence",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── CSS global ──────────────────────────────────────────────────────────────
st.markdown(GLOBAL_CSS, unsafe_allow_html=True)

# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
    <div class="fd-sidebar-brand">
      <div class="fd-sidebar-logo">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none"
             stroke="#050810" stroke-width="2.5" stroke-linecap="round"
             stroke-linejoin="round" aria-hidden="true">
          <polyline points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>
        </svg>
      </div>
      <div>
        <div class="fd-sidebar-title">FullDash</div>
        <div class="fd-sidebar-sub">Market Intelligence</div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    st.markdown(
        '<p class="fd-nav-label">Secciones</p>',
        unsafe_allow_html=True,
    )
    pagina = st.radio(
        "Navegación",
        ["Resumen", "Competencia", "SEO", "Tendencias", "Ads & Social", "Reportes"],
        label_visibility="collapsed",
        key="nav_pagina",
    )

# ─── Contenido principal ─────────────────────────────────────────────────────
if pagina == "Resumen":
    tab_resumen.render()

elif pagina == "Competencia":
    subtab_p, subtab_pop, subtab_mkt = st.tabs([
        "Comparativa de Precios",
        "Más Vendidos",
        "Inteligencia de Mercado",
    ])
    with subtab_p:
        tab_precios.render()
    with subtab_pop:
        tab_populares.render()
    with subtab_mkt:
        tab_mercado.render()

elif pagina == "SEO":
    subtab_kw, subtab_seo, subtab_bl, subtab_rt, subtab_audit = st.tabs([
        "Keywords",
        "Análisis On-Page",
        "Backlinks",
        "Rank Tracker",
        "Auditoría & Core Web Vitals",
    ])
    with subtab_kw:
        tab_keywords.render()
    with subtab_seo:
        tab_seo.render()
    with subtab_bl:
        tab_backlinks.render()
    with subtab_rt:
        tab_rank_tracker.render()
    with subtab_audit:
        tab_audit.render()

elif pagina == "Tendencias":
    subtab_t, subtab_e = st.tabs(["Google Trends & GSC", "Evolución"])
    with subtab_t:
        tab_tendencias.render()
    with subtab_e:
        tab_evolucion.render()

elif pagina == "Ads & Social":
    subtab_meta, subtab_gads, subtab_tt = st.tabs([
        "Meta (Facebook · Instagram)",
        "Google Ads",
        "TikTok",
    ])
    with subtab_meta:
        tab_social.render()
    with subtab_gads:
        tab_google_ads.render()
    with subtab_tt:
        tab_tiktok.render()

elif pagina == "Reportes":
    tab_exports.render()
