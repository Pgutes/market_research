"""Vista: Tab 6 — Tendencias & Google Search Console."""
import io
import json
import datetime as _dt

import pandas as pd
import streamlit as st

from scrapers.trends_gsc import (
    trends_comparar_lotes,
    trends_interes_por_region,
    trends_queries_relacionadas,
    gsc_consulta,
    gsc_resumen_periodo,
)


def render() -> None:
    st.header("Tendencias & Google Search Console")

    subtab_trends, subtab_gsc = st.tabs(["Google Trends", "Search Console"])

    # ══════════════════════════════════════════════════════════════════════════
    # SUB-TAB: Google Trends
    # ══════════════════════════════════════════════════════════════════════════
    with subtab_trends:
        st.subheader("Interés de búsqueda en Google Trends")
        st.caption(
            "Datos relativos (0-100) de Google Trends para Chile. "
            "100 = máximo interés en el período. Sin API key requerida."
        )

        with st.expander("Configurar keywords y período", expanded=True):
            _col_kw1, _col_kw2 = st.columns(2)
            with _col_kw1:
                _trends_kws_input = st.text_area(
                    "Keywords (una por línea, máx. 20)",
                    value="perfume\neau de parfum\nfragancia\nperfumes hombre\nperfumes mujer",
                    height=140,
                    key="trends_kws_input",
                )
            with _col_kw2:
                _trends_geo = st.selectbox(
                    "País",
                    ["CL", "AR", "MX", "CO", "PE", "US", "ES"],
                    key="trends_geo",
                )
                _trends_tf = st.selectbox(
                    "Período",
                    {
                        "Últimos 7 días":   "now 7-d",
                        "Último mes":       "today 1-m",
                        "Últimos 3 meses":  "today 3-m",
                        "Últimos 12 meses": "today 12-m",
                        "Últimos 5 años":   "today 5-y",
                    }.keys(),
                    index=3,
                    key="trends_tf",
                )
                _tf_map = {
                    "Últimos 7 días":   "now 7-d",
                    "Último mes":       "today 1-m",
                    "Últimos 3 meses":  "today 3-m",
                    "Últimos 12 meses": "today 12-m",
                    "Últimos 5 años":   "today 5-y",
                }
                _trends_kw_related = st.text_input(
                    "Keyword para consultas relacionadas (opcional)",
                    placeholder="ej. perfume mujer",
                    key="trends_kw_related",
                )

        if st.button("Obtener datos de Trends", key="btn_trends"):
            _kws_list = [k.strip() for k in _trends_kws_input.strip().splitlines() if k.strip()]
            if not _kws_list:
                st.warning("Ingresa al menos una keyword.")
            else:
                _tf_val = _tf_map[_trends_tf]
                with st.spinner("Consultando Google Trends..."):
                    _df_trends = trends_comparar_lotes(_kws_list, geo=_trends_geo, timeframe=_tf_val)
                    _df_region = trends_interes_por_region(_kws_list[:5], geo=_trends_geo, timeframe=_tf_val)

                    _top_rel, _rising_rel = pd.DataFrame(), pd.DataFrame()
                    if _trends_kw_related.strip():
                        _top_rel, _rising_rel = trends_queries_relacionadas(
                            _trends_kw_related.strip(), geo=_trends_geo, timeframe=_tf_val
                        )

                st.session_state["trends_df"]       = _df_trends
                st.session_state["trends_region"]   = _df_region
                st.session_state["trends_top_rel"]  = _top_rel
                st.session_state["trends_rising"]   = _rising_rel
                st.session_state["trends_kws_used"] = _kws_list

        # ── Resultados Trends ─────────────────────────────────────────────────
        if "trends_df" in st.session_state and not st.session_state["trends_df"].empty:
            _tdf      = st.session_state["trends_df"]
            _kws_used = st.session_state.get("trends_kws_used", [])

            st.markdown("#### Interés en el tiempo (0–100)")
            _cols_kw = [c for c in _tdf.columns if c != "Fecha"]
            st.line_chart(_tdf.set_index("Fecha")[_cols_kw], height=320)

            if _cols_kw:
                _met_cols = st.columns(min(len(_cols_kw), 5))
                for _i, _kw in enumerate(_cols_kw[:5]):
                    _serie = _tdf[_kw]
                    _last  = int(_serie.iloc[-1]) if len(_serie) else 0
                    _max   = int(_serie.max())
                    _trend = int(_serie.iloc[-1]) - int(_serie.iloc[-4]) if len(_serie) >= 4 else 0
                    with _met_cols[_i]:
                        st.metric(
                            _kw,
                            f"{_last}/100",
                            delta=f"{_trend:+d} vs hace 3 períodos",
                            delta_color="normal",
                        )

            st.divider()

            _rdf = st.session_state.get("trends_region")
            if _rdf is not None and not _rdf.empty:
                st.markdown("#### Interés por región")
                _reg_cols = [c for c in _rdf.columns if c not in ("geoName", "geoCode")]
                if "geoName" in _rdf.columns and _reg_cols:
                    st.dataframe(
                        _rdf.rename(columns={"geoName": "Región"}).sort_values(
                            _reg_cols[0], ascending=False
                        ),
                        use_container_width=True, hide_index=True, height=280,
                    )

            st.divider()

            _top_rel = st.session_state.get("trends_top_rel")
            _rising  = st.session_state.get("trends_rising")
            if (_top_rel is not None and not _top_rel.empty) or \
               (_rising  is not None and not _rising.empty):
                st.markdown("#### Consultas relacionadas")
                _rel1, _rel2 = st.columns(2)
                with _rel1:
                    st.markdown("**Top queries**")
                    if _top_rel is not None and not _top_rel.empty:
                        st.dataframe(_top_rel, use_container_width=True, hide_index=True, height=280)
                    else:
                        st.info("Sin datos.")
                with _rel2:
                    st.markdown("**En ascenso (rising)**")
                    if _rising is not None and not _rising.empty:
                        st.dataframe(_rising, use_container_width=True, hide_index=True, height=280)
                    else:
                        st.info("Sin datos.")

            st.divider()

            _buf_tr = io.BytesIO()
            with pd.ExcelWriter(_buf_tr, engine="openpyxl") as _w:
                _tdf.to_excel(_w, sheet_name="Tendencia_Tiempo", index=False)
                if _rdf is not None and not _rdf.empty:
                    _rdf.to_excel(_w, sheet_name="Por_Region", index=False)
                if _top_rel is not None and not _top_rel.empty:
                    _top_rel.to_excel(_w, sheet_name="Top_Queries", index=False)
                if _rising is not None and not _rising.empty:
                    _rising.to_excel(_w, sheet_name="Rising_Queries", index=False)
            st.download_button(
                "Exportar Trends Excel",
                _buf_tr.getvalue(),
                "google_trends.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        elif "trends_df" in st.session_state:
            st.warning(
                "Google Trends no devolvió datos. Puede deberse a un límite de tasa temporal. "
                "Espera un minuto e intenta de nuevo, o prueba con menos keywords."
            )

    # ══════════════════════════════════════════════════════════════════════════
    # SUB-TAB: Google Search Console
    # ══════════════════════════════════════════════════════════════════════════
    with subtab_gsc:
        st.subheader("Google Search Console")
        st.caption(
            "Conecta tu propiedad de Search Console para ver clicks, impresiones, CTR y posición real. "
            "Requiere un archivo JSON de **Service Account** con permisos de lectura sobre la propiedad."
        )

        with st.expander("¿Cómo obtener las credenciales?", expanded=False):
            st.markdown("""
1. Ve a [Google Cloud Console](https://console.cloud.google.com/) → **APIs & Services** → **Credentials**
2. Crea una **Service Account** → descarga el JSON de clave
3. En [Search Console](https://search.google.com/search-console) → Configuración → Usuarios y permisos → agrega el email de la Service Account con rol **Propietario restringido**
4. Sube ese archivo JSON aquí abajo
""")

        _gsc_json_file = st.file_uploader(
            "Sube el JSON de Service Account",
            type=["json"],
            key="gsc_json_uploader",
        )
        _gsc_site_url = st.text_input(
            "URL de la propiedad (exactamente como en Search Console)",
            placeholder="https://www.maisonmaleb.cl/",
            key="gsc_site_url",
        )

        _gsc_col1, _gsc_col2 = st.columns(2)
        with _gsc_col1:
            _gsc_start = st.date_input(
                "Desde",
                value=_dt.date.today() - _dt.timedelta(days=90),
                key="gsc_start",
            )
        with _gsc_col2:
            _gsc_end = st.date_input(
                "Hasta",
                value=_dt.date.today() - _dt.timedelta(days=1),
                key="gsc_end",
            )

        _gsc_dims = st.multiselect(
            "Dimensiones",
            ["query", "page", "country", "device", "date"],
            default=["query", "page"],
            key="gsc_dims",
        )

        if st.button("Conectar y obtener datos", key="btn_gsc"):
            if not _gsc_json_file:
                st.error("Sube el archivo JSON de credenciales.")
            elif not _gsc_site_url.strip():
                st.error("Ingresa la URL de la propiedad.")
            else:
                try:
                    _creds_info = json.loads(_gsc_json_file.read().decode("utf-8"))
                    with st.spinner("Consultando Search Console..."):
                        _gsc_resumen = gsc_resumen_periodo(
                            _creds_info,
                            _gsc_site_url.strip(),
                            str(_gsc_start),
                            str(_gsc_end),
                        )
                        _gsc_df = gsc_consulta(
                            _creds_info,
                            _gsc_site_url.strip(),
                            str(_gsc_start),
                            str(_gsc_end),
                            dimensions=_gsc_dims,
                            row_limit=1000,
                        )
                    st.session_state["gsc_resumen"] = _gsc_resumen
                    st.session_state["gsc_df"]      = _gsc_df
                    st.success("Datos obtenidos correctamente.")
                except Exception as _e:
                    st.error(f"Error al conectar con Search Console: {_e}")

        # ── Resultados GSC ─────────────────────────────────────────────────────
        if "gsc_resumen" in st.session_state and st.session_state["gsc_resumen"]:
            _res    = st.session_state["gsc_resumen"]
            _df_gsc = st.session_state.get("gsc_df", pd.DataFrame())

            st.markdown("#### Resumen del período")
            _gm1, _gm2, _gm3, _gm4 = st.columns(4)
            _gm1.metric("Clicks totales",      f"{_res['clicks_total']:,}")
            _gm2.metric("Impresiones totales", f"{_res['impresiones_total']:,}")
            _gm3.metric("CTR promedio",         f"{_res['ctr_promedio']}%")
            _gm4.metric("Posición media",       _res["posicion_media"])

            _df_dia = _res.get("df_por_dia")
            if _df_dia is not None and not _df_dia.empty:
                st.divider()
                st.markdown("#### Evolución diaria")
                _gd1, _gd2 = st.columns(2)
                with _gd1:
                    st.markdown("**Clicks e impresiones**")
                    st.line_chart(_df_dia.set_index("fecha")[["clicks", "impressions"]], height=260)
                with _gd2:
                    st.markdown("**CTR (%) y posición media**")
                    st.line_chart(_df_dia.set_index("fecha")[["ctr", "position"]], height=260)

            if not _df_gsc.empty:
                st.divider()
                st.markdown("#### Datos por dimensión")

                _gsc_filt_col = st.columns(3)
                _gsc_q_min_clicks = _gsc_filt_col[0].number_input(
                    "Clicks mínimos", min_value=0, value=0, step=1, key="gsc_min_clicks"
                )
                _gsc_q_max_pos = _gsc_filt_col[1].number_input(
                    "Posición máxima", min_value=1.0, value=100.0, step=1.0, key="gsc_max_pos"
                )
                _gsc_sort_by = _gsc_filt_col[2].selectbox(
                    "Ordenar por",
                    ["clicks", "impressions", "ctr", "position"],
                    key="gsc_sort",
                )

                _df_show_gsc = _df_gsc[
                    (_df_gsc["clicks"] >= _gsc_q_min_clicks) &
                    (_df_gsc["position"] <= _gsc_q_max_pos)
                ].sort_values(_gsc_sort_by, ascending=(_gsc_sort_by == "position"))

                st.dataframe(_df_show_gsc, use_container_width=True, hide_index=True, height=450)

                st.divider()
                st.markdown("#### Oportunidades — alta impresión, CTR bajo")
                st.caption(
                    "Queries con ≥ 100 impresiones y CTR < 3%. "
                    "Optimizar title/meta description puede mejorar el tráfico sin cambiar posición."
                )
                _opp_gsc = _df_gsc[
                    (_df_gsc["impressions"] >= 100) &
                    (_df_gsc["ctr"] < 3.0)
                ].sort_values("impressions", ascending=False).head(30)
                if not _opp_gsc.empty:
                    st.dataframe(_opp_gsc, use_container_width=True, hide_index=True)
                else:
                    st.success("Sin oportunidades críticas de CTR detectadas.")

                _buf_gsc = io.BytesIO()
                with pd.ExcelWriter(_buf_gsc, engine="openpyxl") as _w:
                    if _df_dia is not None and not _df_dia.empty:
                        _df_dia.to_excel(_w, sheet_name="Diario", index=False)
                    _df_gsc.to_excel(_w, sheet_name="Por_Dimension", index=False)
                    if not _opp_gsc.empty:
                        _opp_gsc.to_excel(_w, sheet_name="Oportunidades_CTR", index=False)
                st.download_button(
                    "Exportar Search Console Excel",
                    _buf_gsc.getvalue(),
                    "search_console.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
