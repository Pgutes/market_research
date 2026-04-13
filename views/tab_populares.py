"""Vista: Tab 2 — Más Vendidos."""
import io
import re
import time

import pandas as pd
import streamlit as st

from scrapers.market_scraper import MI_TIENDA
from scrapers.popular_scraper import ScraperPopulares, TIENDAS_SHOPIFY, TOP_N
from views.cache import guardar_cache, _CACHE_POPULARES, guardar_historial


def render() -> None:
    st.header("Top Más Vendidos por Tienda")
    st.caption(
        f"Extrae el top {TOP_N} de las tiendas configuradas "
        "y genera un ranking maestro de popularidad."
    )

    # ── Configurar tiendas ────────────────────────────────────────────────────
    with st.expander("Configurar tiendas a analizar", expanded=False):
        st.markdown(
            "Edita las tiendas y sus colecciones. "
            "Formato: `Nombre | URL_colección1 | URL_colección2 | ...`"
        )
        _tiendas_default = "\n".join(
            f"{n} | {' | '.join(urls)}"
            for n, urls in TIENDAS_SHOPIFY.items()
        )
        if "pop_tiendas_input" not in st.session_state:
            st.session_state["pop_tiendas_input"] = _tiendas_default
        tiendas_texto = st.text_area(
            "Tiendas (una por línea)",
            key="pop_tiendas_input",
            height=180,
        )

    if st.button("Actualizar ranking de populares", key="btn_populares"):
        _tiendas_custom: dict[str, list[str]] = {}
        for _linea in tiendas_texto.strip().splitlines():
            _partes = [p.strip() for p in _linea.split("|")]
            if len(_partes) >= 2 and _partes[0] and _partes[1]:
                _tiendas_custom[_partes[0]] = [u for u in _partes[1:] if u]

        scraper_pop = ScraperPopulares()

        with st.status("Obteniendo datos...", expanded=True) as status:
            tiendas_list = (
                list(_tiendas_custom.items())
                if _tiendas_custom
                else list(TIENDAS_SHOPIFY.items())
            )
            progress = st.progress(0)

            for i, (nombre, urls) in enumerate(tiendas_list):
                st.write(f"Procesando **{nombre}** ({len(urls)} colección/es)...")
                scraper_pop.scraping_tienda(nombre, urls)
                if i < len(tiendas_list) - 1:
                    time.sleep(2)
                progress.progress((i + 1) / len(tiendas_list))

            df_pop     = pd.DataFrame(scraper_pop.resultados)
            df_maestra = scraper_pop.tabla_maestra(df_pop)

            st.session_state["df_populares"] = df_pop
            st.session_state["df_maestra"]   = df_maestra
            guardar_cache(_CACHE_POPULARES, {
                "df_populares": df_pop.to_dict(orient="records"),
                "df_maestra":   df_maestra.to_dict(orient="records"),
            })

            # ── Guardar snapshot en historial ─────────────────────────────────
            _top_marcas_h = []
            if not df_pop.empty and "Marca" in df_pop.columns:
                _top_marcas_h = df_pop[df_pop["Marca"] != ""]["Marca"].value_counts().head(5).index.tolist()
            _pct_desc_h = 0.0
            if "Descuento_%" in df_pop.columns and not df_pop.empty:
                _pct_desc_h = round(
                    (pd.to_numeric(df_pop["Descuento_%"], errors="coerce").fillna(0) > 0).mean() * 100, 1
                )
            guardar_historial({
                "tipo": "populares",
                "metricas": {
                    "total_registros":   len(df_pop),
                    "total_ranking":     len(df_maestra),
                    "top_marcas":        _top_marcas_h,
                    "pct_con_descuento": _pct_desc_h,
                },
            })

            status.update(label="Proceso finalizado", state="complete")

        st.success(
            f"{len(df_pop)} registros extraídos · {len(df_maestra)} productos en ranking maestro"
        )

    # ── Mostrar resultados ────────────────────────────────────────────────────
    if "df_populares" in st.session_state:
        df_pop     = st.session_state["df_populares"]
        df_maestra = st.session_state["df_maestra"]

        st.subheader("Ranking Maestro de Popularidad")
        st.caption("Score = (TOP_N + 1 − posición) por tienda, acumulado entre tiendas.")
        if not df_maestra.empty:
            st.dataframe(df_maestra, use_container_width=True, height=400)
        else:
            st.info("Sin datos para el ranking maestro.")

        st.divider()

        st.subheader("Top por Tienda")
        tienda_sel = st.selectbox("Selecciona tienda", df_pop["Tienda"].unique().tolist())
        sub = (
            df_pop[df_pop["Tienda"] == tienda_sel]
            .nsmallest(TOP_N, "Posicion")
            .drop(columns=["Clave"], errors="ignore")
        )
        st.dataframe(sub, use_container_width=True)

        st.divider()
        st.subheader("Marcas con más presencia en los top 10")
        marcas_count = (
            df_pop[df_pop["Marca"] != ""]["Marca"]
            .value_counts()
            .head(10)
            .rename_axis("Marca")
            .reset_index(name="Apariciones")
        )
        st.bar_chart(marcas_count.set_index("Marca"))

        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            if not df_maestra.empty:
                df_maestra.to_excel(writer, sheet_name="Ranking_Maestro", index=False)
            for tienda in df_pop["Tienda"].unique():
                sub2 = (
                    df_pop[df_pop["Tienda"] == tienda]
                    .nsmallest(TOP_N, "Posicion")
                    .drop(columns=["Clave"], errors="ignore")
                )
                if sub2.empty:
                    continue
                nombre_hoja = re.sub(r'[\\/?*:\[\]]', '', tienda)[:31]
                sub2.to_excel(writer, sheet_name=nombre_hoja, index=False)

        st.download_button(
            "Exportar Excel",
            buf.getvalue(),
            "populares.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

        st.divider()

        # ── Métricas por Marca ────────────────────────────────────────────────
        st.subheader("Métricas por Marca en Bestsellers")
        st.caption("Top 20 marcas con más presencia en rankings de más vendidos de la competencia.")
        if not df_pop.empty and "Marca" in df_pop.columns:
            _marca_pop_metrics = (
                df_pop[df_pop["Marca"] != ""]
                .groupby("Marca")
                .agg(
                    Apariciones=("Posicion", "count"),
                    Pos_Promedio=("Posicion", "mean"),
                    Precio_Promedio=("Precio", "mean"),
                    Con_Descuento=("Descuento_%", lambda x: int((x > 0).sum())),
                )
                .round({"Pos_Promedio": 1, "Precio_Promedio": 0})
                .reset_index()
                .sort_values("Apariciones", ascending=False)
                .head(20)
            )
            _marca_pop_metrics.columns = [
                "Marca", "Apariciones", "Posición Promedio",
                "Precio Promedio (CLP)", "Con Descuento",
            ]
            st.dataframe(_marca_pop_metrics, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Correlación: Descuento vs Posición en Ranking")
        st.caption(
            "¿Los productos con descuento aparecen en mejores posiciones? "
            "Menor número = mejor posición en el ranking."
        )
        if not df_pop.empty and "Descuento_%" in df_pop.columns:
            _df_dc = df_pop.copy()
            _df_dc["Descuento_%"] = pd.to_numeric(_df_dc["Descuento_%"], errors="coerce").fillna(0)
            _dc1, _dc2 = st.columns(2)
            with _dc1:
                _pos_con = _df_dc[_df_dc["Descuento_%"] > 0]["Posicion"].mean()
                _pos_sin = _df_dc[_df_dc["Descuento_%"] == 0]["Posicion"].mean()
                st.metric(
                    "Posición promedio CON descuento",
                    f"{_pos_con:.1f}" if pd.notna(_pos_con) else "—",
                    help="Menor número = mejor posición",
                )
                st.metric(
                    "Posición promedio SIN descuento",
                    f"{_pos_sin:.1f}" if pd.notna(_pos_sin) else "—",
                    help="Menor número = mejor posición",
                )
            with _dc2:
                _pct_bs_desc = (_df_dc["Descuento_%"] > 0).mean() * 100
                st.metric("% de bestsellers con descuento", f"{_pct_bs_desc:.1f}%")
                _desc_prom_bs = _df_dc.loc[_df_dc["Descuento_%"] > 0, "Descuento_%"].mean()
                st.metric(
                    "Descuento promedio en bestsellers",
                    f"{_desc_prom_bs:.1f}%" if pd.notna(_desc_prom_bs) else "—",
                )
            _corr_tienda = (
                _df_dc.groupby("Tienda")
                .agg(
                    Pct_Con_Descuento=("Descuento_%", lambda x: round((x > 0).mean() * 100, 1)),
                    Desc_Promedio=("Descuento_%", lambda x: round(x[x > 0].mean(), 1) if (x > 0).any() else 0.0),
                )
                .reset_index()
            )
            _corr_tienda.columns = ["Tienda", "% con descuento", "Desc. promedio (%)"]
            st.dataframe(_corr_tienda, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Gaps de Catálogo — Marcas Populares no en Maison Maleb")
        st.caption(
            "Marcas presentes en los rankings de más vendidos de la competencia "
            "que no se encontraron en el catálogo de Maison Maleb."
        )
        if "df_all" in st.session_state and not st.session_state["df_all"].empty:
            _df_mia_t2    = st.session_state["df_all"]
            _marcas_mia_t2 = set(
                _df_mia_t2[_df_mia_t2["Es_Mi_Tienda"] == True]["Marca"]
                .dropna().str.strip().str.lower().unique()
            )
            _pop_marca_lower = df_pop[df_pop["Marca"] != ""]["Marca"].str.strip().str.lower()
            _gaps_t2 = (
                _pop_marca_lower[~_pop_marca_lower.isin(_marcas_mia_t2)]
                .value_counts()
                .rename_axis("Marca")
                .reset_index(name="Apariciones en Bestsellers")
            )
            if not _gaps_t2.empty:
                _brand_avg = (
                    df_pop[df_pop["Marca"] != ""]
                    .assign(_ml=lambda d: d["Marca"].str.strip().str.lower())
                    .groupby("_ml")["Precio"]
                    .mean().round(0).astype(int)
                    .to_dict()
                )
                _gaps_t2["Precio Promedio (CLP)"] = (
                    _gaps_t2["Marca"].map(_brand_avg).fillna(0).astype(int)
                )
                st.dataframe(_gaps_t2, use_container_width=True, hide_index=True, height=320)
                st.caption(f"{len(_gaps_t2)} marcas con oportunidad de incorporación al catálogo.")
            else:
                st.success("¡Maison Maleb cubre todas las marcas que aparecen en bestsellers!")
        else:
            st.info(
                "Ejecuta primero la **Comparativa de Precios** (Tab 1) para detectar gaps.",
                icon="ℹ️",
            )
