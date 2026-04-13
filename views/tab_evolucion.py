"""Vista: Tab 5 — Evolución en el Tiempo."""
import io

import pandas as pd
import streamlit as st

from views.cache import cargar_historial, _HISTORIAL_PATH


def render() -> None:
    st.header("Evolución en el Tiempo")
    st.caption(
        "Seguimiento automático de métricas clave en cada análisis ejecutado. "
        "Cada vez que corres Comparativa de Precios, Más Vendidos o Análisis SEO, "
        "se guarda un snapshot con la fecha y hora."
    )

    _historial = cargar_historial()

    if not _historial:
        st.info(
            "Aún no hay análisis registrados. Ejecuta Comparativa de Precios, "
            "Más Vendidos o Análisis SEO para comenzar a registrar la evolución.",
            icon="ℹ️",
        )
        return

    _h_precios   = [e for e in _historial if e["tipo"] == "precios"]
    _h_populares = [e for e in _historial if e["tipo"] == "populares"]
    _h_seo       = [e for e in _historial if e["tipo"] == "seo"]

    _hc1, _hc2, _hc3 = st.columns(3)
    _hc1.metric("Análisis de precios guardados",   len(_h_precios))
    _hc2.metric("Análisis de populares guardados", len(_h_populares))
    _hc3.metric("Análisis SEO guardados",          len(_h_seo))

    st.divider()

    # ── Evolución Comparativa de Precios ──────────────────────────────────────
    if _h_precios:
        st.subheader("Evolución — Comparativa de Precios")
        _df_ev_p = pd.DataFrame([
            {
                "Fecha":          e["fecha"][:16].replace("T", " "),
                "% Más barato":   e["metricas"].get("pct_mas_barato", 0),
                "% Más caro":     e["metricas"].get("pct_mas_caro", 0),
                "% Mismo precio": e["metricas"].get("pct_igual", 0),
                "Productos":      e["metricas"].get("total_productos", 0),
            }
            for e in _h_precios
        ])

        _ep1, _ep2 = st.columns(2)
        with _ep1:
            st.markdown("**Posicionamiento de precio vs competencia (%)**")
            st.line_chart(
                _df_ev_p.set_index("Fecha")[["% Más barato", "% Más caro", "% Mismo precio"]],
                height=280,
            )
        with _ep2:
            st.markdown("**Total de productos scrapeados**")
            st.bar_chart(_df_ev_p.set_index("Fecha")[["Productos"]], height=280)

        _comp_names_h = set()
        for _eh in _h_precios:
            _comp_names_h |= set(_eh["metricas"].get("diff_promedio_por_competidor", {}).keys())
        if _comp_names_h:
            st.markdown("**Diferencia de precio promedio por competidor (%) en el tiempo**")
            st.caption("Negativo = Maison Maleb más barato. Positivo = Maison Maleb más caro.")
            _diff_ev_rows = []
            for _eh in _h_precios:
                _row_d = {"Fecha": _eh["fecha"][:16].replace("T", " ")}
                for _cn in _comp_names_h:
                    _row_d[_cn] = _eh["metricas"].get("diff_promedio_por_competidor", {}).get(_cn)
                _diff_ev_rows.append(_row_d)
            _df_diff_ev = pd.DataFrame(_diff_ev_rows).set_index("Fecha")
            st.line_chart(_df_diff_ev, height=280)

        with st.expander("Tabla de datos — Precios", expanded=False):
            st.dataframe(_df_ev_p, use_container_width=True, hide_index=True)

        st.divider()

    # ── Evolución Más Vendidos ─────────────────────────────────────────────────
    if _h_populares:
        st.subheader("Evolución — Más Vendidos")
        _df_ev_pop = pd.DataFrame([
            {
                "Fecha":            e["fecha"][:16].replace("T", " "),
                "Total en ranking": e["metricas"].get("total_ranking", 0),
                "% con descuento":  e["metricas"].get("pct_con_descuento", 0),
            }
            for e in _h_populares
        ])

        _pop1, _pop2 = st.columns(2)
        with _pop1:
            st.markdown("**Productos en ranking maestro**")
            st.bar_chart(_df_ev_pop.set_index("Fecha")[["Total en ranking"]], height=260)
        with _pop2:
            st.markdown("**% bestsellers con descuento activo**")
            st.line_chart(_df_ev_pop.set_index("Fecha")[["% con descuento"]], height=260)

        _marcas_hist_count: dict = {}
        for _eh in _h_populares:
            for _m in _eh["metricas"].get("top_marcas", []):
                _marcas_hist_count[_m] = _marcas_hist_count.get(_m, 0) + 1
        if _marcas_hist_count:
            st.markdown("**Marcas más recurrentes en top 5 histórico**")
            _df_mh = pd.DataFrame(
                sorted(_marcas_hist_count.items(), key=lambda x: -x[1]),
                columns=["Marca", "Veces en top 5"],
            )
            st.dataframe(_df_mh, use_container_width=True, hide_index=True)

        with st.expander("Tabla de datos — Populares", expanded=False):
            st.dataframe(_df_ev_pop, use_container_width=True, hide_index=True)

        st.divider()

    # ── Evolución SEO ─────────────────────────────────────────────────────────
    if _h_seo:
        st.subheader("Evolución — Análisis SEO")
        _df_ev_seo = pd.DataFrame([
            {
                "Fecha":                e["fecha"][:16].replace("T", " "),
                "Score promedio":       e["metricas"].get("score_promedio", 0),
                "Páginas con críticos": e["metricas"].get("paginas_con_criticos", 0),
                "Velocidad prom. (ms)": e["metricas"].get("velocidad_promedio_ms", 0),
                "Páginas OK (≥80)":    e["metricas"].get("paginas_ok", 0),
            }
            for e in _h_seo
        ])

        _seo1, _seo2 = st.columns(2)
        with _seo1:
            st.markdown("**Score SEO promedio**")
            st.line_chart(_df_ev_seo.set_index("Fecha")[["Score promedio"]], height=260)
        with _seo2:
            st.markdown("**Velocidad de respuesta promedio (ms)**")
            st.line_chart(_df_ev_seo.set_index("Fecha")[["Velocidad prom. (ms)"]], height=260)

        _seo3, _seo4 = st.columns(2)
        with _seo3:
            st.markdown("**Páginas con issues críticos**")
            st.bar_chart(_df_ev_seo.set_index("Fecha")[["Páginas con críticos"]], height=260)
        with _seo4:
            st.markdown("**Páginas con score ≥ 80 (Bueno)**")
            st.bar_chart(_df_ev_seo.set_index("Fecha")[["Páginas OK (≥80)"]], height=260)

        with st.expander("Tabla de datos — SEO", expanded=False):
            st.dataframe(_df_ev_seo, use_container_width=True, hide_index=True)

        st.divider()

    # ── Gestión del historial ─────────────────────────────────────────────────
    st.subheader("Gestión del Historial")
    _gh1, _gh2 = st.columns(2)
    with _gh1:
        _hist_export = pd.DataFrame([
            {
                "Fecha": e["fecha"][:16].replace("T", " "),
                "Tipo":  e["tipo"],
                **{k: str(v) for k, v in e["metricas"].items()},
            }
            for e in _historial
        ])
        _buf_hist = io.BytesIO()
        _hist_export.to_excel(_buf_hist, index=False, engine="openpyxl")
        st.download_button(
            "Exportar historial Excel",
            _buf_hist.getvalue(),
            "historial_analisis.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    with _gh2:
        if st.button("Limpiar historial completo", key="btn_limpiar_hist", type="secondary"):
            _HISTORIAL_PATH.write_text("[]", encoding="utf-8")
            st.success("Historial eliminado. Recarga la página para actualizar.")
            st.rerun()
