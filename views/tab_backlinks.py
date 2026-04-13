"""Vista: Backlinks — Perfil de enlaces entrantes via DataForSEO.

Usa las mismas credenciales DataForSEO que el módulo de Keywords.
Coste: ~$0.002 por consulta.
"""

from __future__ import annotations

import streamlit as st

from scrapers.backlinks_api import (
    BacklinksError,
    get_anchors,
    get_backlinks,
    get_domain_summary,
    get_referring_domains,
)

_SS = "bl_"


def _ss(key: str):
    return st.session_state.get(f"{_SS}{key}")


def _set(key: str, val):
    st.session_state[f"{_SS}{key}"] = val


def _kpi(label: str, value: str) -> str:
    return (
        f'<div class="fd-kpi-card">'
        f'<div class="fd-kpi-label">{label}</div>'
        f'<div class="fd-kpi-value">{value}</div>'
        f'</div>'
    )


def _fmt(n) -> str:
    try:
        n = float(n)
        if n >= 1_000_000:
            return f"{n/1_000_000:.1f}M"
        if n >= 1_000:
            return f"{n/1_000:.1f}K"
        return f"{n:,.0f}"
    except (TypeError, ValueError):
        return "—"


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
        'Backlinks</h2>'
        '<p style="color:var(--fd-muted);margin-bottom:1.5rem;font-size:.9rem">'
        'Perfil de enlaces entrantes · Dominios referentes · Textos ancla</p>',
        unsafe_allow_html=True,
    )

    # ── Inputs ────────────────────────────────────────────────────────────────
    col_domain, col_login, col_pass = st.columns([2, 1.5, 1.5])
    target = col_domain.text_input(
        "Dominio o URL a analizar",
        value=_ss("target") or "",
        placeholder="maisonmaleb.cl  ó  https://competidor.cl",
        key="bl_target_input",
    )
    login = col_login.text_input(
        "DataForSEO login",
        value=_ss("login") or st.session_state.get("dfs_login", ""),
        placeholder="email@ejemplo.com",
        key="bl_login_input",
    )
    password = col_pass.text_input(
        "DataForSEO password",
        value=_ss("password") or st.session_state.get("dfs_password", ""),
        type="password",
        key="bl_pass_input",
    )

    col_opt1, col_opt2, col_opt3 = st.columns(3)
    include_sub = col_opt1.checkbox("Incluir subdominios", value=True, key="bl_subdomains")
    dofollow_only = col_opt2.checkbox("Solo dofollow", value=False, key="bl_dofollow")
    limit = col_opt3.number_input("Máx. resultados por tabla", min_value=10, max_value=500, value=100, step=10, key="bl_limit")

    if target:
        _set("target", target)
    if login:
        _set("login", login)
    if password:
        _set("password", password)

    if not target or not login or not password:
        st.info("Introduce el dominio y tus credenciales de DataForSEO para analizar el perfil de backlinks.", icon="ℹ️")
        return

    if st.button("Analizar backlinks", key="btn_bl_load", type="primary"):
        with st.spinner("Consultando DataForSEO Backlinks API…"):
            try:
                summary = get_domain_summary(target, login, password, include_sub)
                df_bl = get_backlinks(target, login, password, limit=int(limit), include_subdomains=include_sub, dofollow_only=dofollow_only)
                df_rd = get_referring_domains(target, login, password, limit=int(limit), include_subdomains=include_sub)
                df_anc = get_anchors(target, login, password, limit=50, include_subdomains=include_sub)
                _set("summary", summary)
                _set("df_bl", df_bl)
                _set("df_rd", df_rd)
                _set("df_anc", df_anc)
            except BacklinksError as e:
                st.error(f"Error de API: {e}")
                return

    summary: dict = _ss("summary") or {}
    df_bl = _ss("df_bl")
    df_rd = _ss("df_rd")
    df_anc = _ss("df_anc")

    if not summary:
        return

    # ── Resumen ───────────────────────────────────────────────────────────────
    _section("Resumen del dominio", _ss("target") or target)

    rank = summary.get("rank", 0)
    total_bl = summary.get("backlinks", 0)
    ref_domains = summary.get("referring_domains", 0)
    ref_ips = summary.get("referring_ips", 0)
    broken_bl = summary.get("broken_backlinks", 0)
    dofollow_bl = summary.get("dofollow_backlinks", 0)
    nofollow_bl = total_bl - dofollow_bl if total_bl else 0
    spam_score = summary.get("spam_score", 0)

    cols = st.columns(4)
    for col, (lbl, val) in zip(cols, [
        ("DataForSEO Rank", _fmt(rank)),
        ("Backlinks totales", _fmt(total_bl)),
        ("Dominios referentes", _fmt(ref_domains)),
        ("IPs referentes", _fmt(ref_ips)),
    ]):
        col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

    cols2 = st.columns(4)
    for col, (lbl, val) in zip(cols2, [
        ("Dofollow", _fmt(dofollow_bl)),
        ("Nofollow", _fmt(nofollow_bl)),
        ("Backlinks rotos", _fmt(broken_bl)),
        ("Spam score", f"{spam_score}%"),
    ]):
        col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

    # ── Alerta si spam score alto ─────────────────────────────────────────────
    if spam_score and spam_score > 30:
        st.warning(f"Spam score elevado ({spam_score}%) — revisa backlinks de baja calidad.", icon="⚠️")

    # ── Tabs de detalle ───────────────────────────────────────────────────────
    st.markdown("---")
    tab_bl, tab_rd, tab_anc = st.tabs(["Backlinks", "Dominios referentes", "Textos ancla"])

    with tab_bl:
        if df_bl is not None and not df_bl.empty:
            _section("Lista de backlinks", f"{len(df_bl)} backlinks mostrados")

            # Filtros rápidos
            col_f1, col_f2 = st.columns(2)
            text_filter = col_f1.text_input("Filtrar por dominio o URL", placeholder="ejemplo.com", key="bl_filter_text")
            roto_filter = col_f2.checkbox("Solo rotos", key="bl_filter_broken")

            df_f = df_bl.copy()
            if text_filter:
                mask = (
                    df_f["domain_from"].str.contains(text_filter, case=False, na=False) |
                    df_f["url_from"].str.contains(text_filter, case=False, na=False)
                )
                df_f = df_f[mask]
            if roto_filter:
                df_f = df_f[df_f["roto"] == True]

            st.dataframe(df_f, use_container_width=True, hide_index=True)

            csv = df_f.to_csv(index=False).encode()
            st.download_button("Descargar CSV", csv, f"backlinks_{target}.csv", "text/csv", key="bl_dl_bl")
        else:
            st.info("No se encontraron backlinks para este dominio.")

    with tab_rd:
        if df_rd is not None and not df_rd.empty:
            _section("Dominios referentes", f"{len(df_rd)} dominios")

            # Distribución por país
            if "país" in df_rd.columns:
                paises = df_rd["país"].value_counts().head(10)
                if not paises.empty:
                    col_t, col_c = st.columns([2, 1])
                    col_t.dataframe(df_rd, use_container_width=True, hide_index=True)
                    col_c.markdown("**Top países**")
                    col_c.dataframe(paises.rename("backlinks"), use_container_width=True)
                else:
                    st.dataframe(df_rd, use_container_width=True, hide_index=True)
            else:
                st.dataframe(df_rd, use_container_width=True, hide_index=True)

            csv = df_rd.to_csv(index=False).encode()
            st.download_button("Descargar CSV", csv, f"referring_domains_{target}.csv", "text/csv", key="bl_dl_rd")

            # Rank distribution chart
            if "rank" in df_rd.columns and df_rd["rank"].sum() > 0:
                _section("Distribución de rank de dominios referentes")
                buckets = [0, 10, 50, 100, 200, 500, float("inf")]
                labels = ["<10", "10-50", "50-100", "100-200", "200-500", "500+"]
                import pandas as pd
                df_rd["rank_bucket"] = pd.cut(df_rd["rank"], bins=buckets, labels=labels, right=False)
                chart = df_rd["rank_bucket"].value_counts().sort_index()
                st.bar_chart(chart, use_container_width=True)
        else:
            st.info("No se encontraron dominios referentes.")

    with tab_anc:
        if df_anc is not None and not df_anc.empty:
            _section("Textos ancla", f"{len(df_anc)} anchors")
            st.dataframe(df_anc, use_container_width=True, hide_index=True)

            # Bar chart top anchors
            _section("Top 15 anchors por backlinks")
            df_chart = df_anc.head(15).set_index("anchor")[["backlinks"]]
            st.bar_chart(df_chart, use_container_width=True)

            csv = df_anc.to_csv(index=False).encode()
            st.download_button("Descargar CSV", csv, f"anchors_{target}.csv", "text/csv", key="bl_dl_anc")
        else:
            st.info("No se encontraron datos de anchors.")
