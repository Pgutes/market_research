"""Vista: Rank Tracker — Seguimiento de posiciones en Google.

Usa DataForSEO SERP API. Coste ~$0.002 por keyword por chequeo.
Historial guardado en data/rank_tracker.json (sin expiry, acumulativo).
"""

from __future__ import annotations

import streamlit as st
import pandas as pd

from scrapers.position_tracker import (
    RankTrackerError,
    batch_check,
    get_latest_positions,
    get_tracked_keywords,
    load_history,
    save_snapshot,
    set_tracked_keywords,
)

_LOCATION_OPTIONS = {
    "Chile": 2152,
    "Argentina": 2032,
    "México": 2484,
    "España": 2724,
    "Colombia": 2170,
    "Perú": 2604,
    "Estados Unidos": 2840,
}

_SS = "rt_"


def _ss(key: str):
    return st.session_state.get(f"{_SS}{key}")


def _set(key: str, val):
    st.session_state[f"{_SS}{key}"] = val


def _kpi(label: str, value: str, delta: str = "") -> str:
    delta_html = f'<div class="fd-kpi-delta">{delta}</div>' if delta else ""
    return (
        f'<div class="fd-kpi-card">'
        f'<div class="fd-kpi-label">{label}</div>'
        f'<div class="fd-kpi-value">{value}</div>'
        f'{delta_html}</div>'
    )


def _section(title: str, sub: str = "") -> None:
    sub_html = f'<p style="color:var(--fd-muted);margin:0 0 1rem;font-size:.875rem">{sub}</p>' if sub else ""
    st.markdown(
        f'<h3 style="color:var(--fd-text);margin:1.5rem 0 .25rem;font-size:1.1rem;font-weight:700">'
        f'{title}</h3>{sub_html}',
        unsafe_allow_html=True,
    )


# ─── Render ───────────────────────────────────────────────────────────────────

def render() -> None:
    st.markdown(
        '<h2 style="color:var(--fd-text);margin-bottom:.25rem;font-size:1.4rem;font-weight:800">'
        'Rank Tracker</h2>'
        '<p style="color:var(--fd-muted);margin-bottom:1.5rem;font-size:.9rem">'
        'Seguimiento de posiciones en Google · Historial de evolución</p>',
        unsafe_allow_html=True,
    )

    # ── Configuración ─────────────────────────────────────────────────────────
    col_dom, col_loc, col_lang = st.columns([2, 1, 1])
    domain = col_dom.text_input(
        "Tu dominio",
        value=_ss("domain") or "",
        placeholder="maisonmaleb.cl",
        key="rt_domain_input",
    )
    location_name = col_loc.selectbox(
        "País",
        list(_LOCATION_OPTIONS.keys()),
        index=0,
        key="rt_location",
    )
    language = col_lang.selectbox(
        "Idioma",
        ["es", "en", "pt"],
        index=0,
        key="rt_language",
    )

    col_login, col_pass = st.columns(2)
    login = col_login.text_input(
        "DataForSEO login",
        value=_ss("login") or st.session_state.get("dfs_login", ""),
        placeholder="email@ejemplo.com",
        key="rt_login_input",
    )
    password = col_pass.text_input(
        "DataForSEO password",
        value=_ss("password") or st.session_state.get("dfs_password", ""),
        type="password",
        key="rt_pass_input",
    )

    if domain:
        _set("domain", domain)
    if login:
        _set("login", login)
    if password:
        _set("password", password)

    location_code = _LOCATION_OPTIONS[location_name]

    if not domain:
        st.info("Introduce tu dominio para comenzar a rastrear posiciones.", icon="ℹ️")
        return

    st.markdown("---")

    # ── Gestión de keywords ───────────────────────────────────────────────────
    _section("Keywords rastreadas")

    saved_kws = get_tracked_keywords(domain)
    kw_text = st.text_area(
        "Keywords (una por línea)",
        value="\n".join(saved_kws),
        height=150,
        placeholder="perfume hombre\ncolonia mujer\nbest seller perfume\n...",
        help="Añade las keywords que quieres rastrear. Se guardan automáticamente.",
        key="rt_kw_area",
    )

    col_save, col_clear = st.columns([1, 1])
    if col_save.button("Guardar keywords", key="btn_rt_save_kw"):
        kws = [k.strip() for k in kw_text.splitlines() if k.strip()]
        set_tracked_keywords(domain, kws, location_code, language)
        st.success(f"{len(kws)} keywords guardadas para {domain}.")
        st.rerun()

    if col_clear.button("Borrar todas", key="btn_rt_clear_kw"):
        set_tracked_keywords(domain, [], location_code, language)
        st.success("Keywords eliminadas.")
        st.rerun()

    tracked_kws = get_tracked_keywords(domain)
    if not tracked_kws:
        st.info("Guarda al menos una keyword para poder lanzar el chequeo.", icon="ℹ️")
        return

    st.markdown(f"**{len(tracked_kws)} keywords rastreadas** · Coste estimado por chequeo: ~${len(tracked_kws) * 0.002:.3f}")

    st.markdown("---")

    # ── Chequeo de posiciones ─────────────────────────────────────────────────
    _section("Lanzar chequeo")

    if not login or not password:
        st.warning("Introduce las credenciales de DataForSEO para lanzar el chequeo.", icon="⚠️")
    else:
        if st.button("Chequear posiciones ahora", key="btn_rt_check", type="primary"):
            progress_bar = st.progress(0, text="Iniciando…")
            results_placeholder = st.empty()

            def _progress_cb(kw: str, idx: int, total: int) -> None:
                pct = idx / total
                progress_bar.progress(pct, text=f"Chequeando {idx}/{total}: *{kw}*")

            try:
                df_check = batch_check(
                    tracked_kws,
                    domain,
                    login,
                    password,
                    location_code=location_code,
                    language_code=language,
                    delay=1.2,
                    callback=_progress_cb,
                )
                save_snapshot(domain, df_check)
                _set("last_check", df_check)
                progress_bar.progress(1.0, text="¡Completado!")
                st.success(f"Chequeo completado — {len(df_check)} keywords analizadas.")
            except RankTrackerError as e:
                progress_bar.empty()
                st.error(f"Error: {e}")
                return

    # ── Últimas posiciones ────────────────────────────────────────────────────
    df_latest = get_latest_positions(domain)
    if df_latest is not None and not df_latest.empty:
        st.markdown("---")
        _section(
            "Posiciones actuales",
            f"Último chequeo: {df_latest['fecha'].iloc[0] if 'fecha' in df_latest.columns else '—'}"
        )

        # KPIs rápidos
        in_top3 = int((df_latest["posición"] <= 3).sum())
        in_top10 = int((df_latest["posición"] <= 10).sum())
        in_top100 = int(df_latest["posición"].notna().sum())
        not_found = int(df_latest["posición"].isna().sum())

        cols = st.columns(4)
        for col, (lbl, val) in zip(cols, [
            ("Top 3", str(in_top3)),
            ("Top 10", str(in_top10)),
            ("Top 100", str(in_top100)),
            ("No encontradas", str(not_found)),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        st.markdown("---")

        # Color condicional por posición
        def _pos_color(val):
            try:
                p = float(val)
                if p <= 3:
                    return "color: var(--fd-success); font-weight: 700"
                if p <= 10:
                    return "color: var(--fd-primary); font-weight: 600"
                if p <= 30:
                    return "color: var(--fd-warning)"
                return "color: var(--fd-danger)"
            except (TypeError, ValueError):
                return "color: var(--fd-muted)"

        styled = df_latest.style.map(_pos_color, subset=["posición"])
        st.dataframe(styled, use_container_width=True, hide_index=True)

        csv = df_latest.to_csv(index=False).encode()
        st.download_button(
            "Descargar CSV",
            csv,
            f"rankings_{domain}.csv",
            "text/csv",
            key="rt_dl_latest",
        )

    # ── Historial ─────────────────────────────────────────────────────────────
    df_hist = load_history(domain)
    if df_hist is not None and not df_hist.empty and len(df_hist["date"].unique()) > 1:
        st.markdown("---")
        _section("Evolución histórica de posiciones")

        all_kws = df_hist["keyword"].unique().tolist()
        selected_kws = st.multiselect(
            "Keywords a visualizar",
            all_kws,
            default=all_kws[:min(5, len(all_kws))],
            key="rt_hist_kw_sel",
        )

        if selected_kws:
            df_f = df_hist[df_hist["keyword"].isin(selected_kws)].copy()
            # Pivot: filas=fecha, columnas=keyword, valores=posición
            df_pivot = df_f.pivot_table(index="date", columns="keyword", values="position", aggfunc="min")
            df_pivot = df_pivot.sort_index()

            # Invertir eje Y: posición 1 = mejor → mostrar como valor alto
            # Streamlit line_chart no soporta invert, así que mostramos el nº directo
            # con nota al usuario
            st.caption("Nota: posición más baja = mejor ranking.")
            st.line_chart(df_pivot, use_container_width=True)

        with st.expander("Ver historial completo"):
            st.dataframe(df_hist.sort_values(["keyword", "date"]), use_container_width=True, hide_index=True)
