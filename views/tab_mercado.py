"""Vista: Tab 4 — Inteligencia de Mercado."""
import io

import pandas as pd
import streamlit as st

from scrapers.market_scraper import MI_TIENDA
from scrapers.seo_analyzer import generar_recomendaciones_seo


def render() -> None:
    st.header("Inteligencia de Mercado")
    st.caption(
        "Análisis profundo basado en los datos scrapeados: precio real por ml, "
        "segmentos de mercado, novedades de la competencia y calidad de catálogo."
    )

    if "df_all" not in st.session_state or st.session_state["df_all"].empty:
        st.info(
            "Ejecuta primero la **Comparativa de Precios** (Tab 1) para cargar los datos del mercado.",
            icon="ℹ️",
        )
        return

    _df = st.session_state["df_all"].copy()

    for _col in ["Precio_ML", "N_Variantes", "N_Imagenes", "Desc_Largo"]:
        if _col in _df.columns:
            _df[_col] = pd.to_numeric(_df[_col], errors="coerce")
    if "Publicado_En" not in _df.columns:
        _df["Publicado_En"] = ""
    if "Tags" not in _df.columns:
        _df["Tags"] = ""
    if "Precio_ML" not in _df.columns:
        _df["Precio_ML"] = None

    # ── SECCIÓN 1: Precio por ML ──────────────────────────────────────────────
    st.subheader("Precio por ML (CLP / ml)")
    st.caption(
        "Normaliza el precio real independiente del tamaño del frasco. "
        "Permite detectar si un competidor vende más barato en pesos por ml aunque el precio de lista sea mayor."
    )

    _df_ml = _df[_df["Precio_ML"].notna() & (_df["Precio_ML"] > 0)].copy()
    if _df_ml.empty:
        st.info("No hay productos con ML detectado en el nombre.")
    else:
        _c1, _c2 = st.columns([1, 2])
        with _c1:
            _avg_ml = (
                _df_ml.groupby("Tienda")["Precio_ML"]
                .mean()
                .round(0)
                .sort_values()
                .rename("CLP / ml promedio")
            )
            st.markdown("**Precio/ml promedio por tienda**")
            st.bar_chart(_avg_ml, height=300)

        with _c2:
            st.markdown("**Comparativa por producto (mín. precio/ml por marca y tienda)**")
            _best = (
                _df_ml
                .loc[_df_ml.groupby(["Marca", "Tienda"])["Precio_ML"].idxmin()]
                .sort_values(["Marca", "Precio_ML"])
                [["Tienda", "Marca", "Nombre", "ML", "Precio", "Precio_ML"]]
            )
            st.dataframe(_best, use_container_width=True, hide_index=True, height=310)

    st.divider()

    # ── SECCIÓN 2: Mapa de Segmentos (Tags) ───────────────────────────────────
    st.subheader("Mapa de Segmentos (Tags Shopify)")
    st.caption(
        "Muestra en qué categorías invierte cada tienda según sus propias etiquetas. "
        "Útil para encontrar segmentos saturados o sin cubrir."
    )

    _df_tags = _df[_df["Tags"].notna() & (_df["Tags"] != "")].copy()
    if _df_tags.empty:
        st.info("No hay datos de tags disponibles. Solo tiendas Shopify exponen tags.")
    else:
        _tags_exp = (
            _df_tags
            .assign(Tag=_df_tags["Tags"].str.split(","))
            .explode("Tag")
            .assign(Tag=lambda d: d["Tag"].str.strip().str.lower())
        )
        _tags_exp = _tags_exp[_tags_exp["Tag"] != ""]

        _top_tags = _tags_exp["Tag"].value_counts().head(40).index.tolist()
        _pivot_tags = (
            _tags_exp[_tags_exp["Tag"].isin(_top_tags)]
            .groupby(["Tienda", "Tag"])
            .size()
            .reset_index(name="Productos")
            .pivot(index="Tag", columns="Tienda", values="Productos")
            .fillna(0)
            .astype(int)
            .sort_index()
        )
        _pivot_tags.columns.name = None

        _col_propia = MI_TIENDA if MI_TIENDA in _pivot_tags.columns else None
        st.dataframe(
            _pivot_tags,
            use_container_width=True,
            height=500,
            column_config={
                _col_propia: st.column_config.NumberColumn(
                    MI_TIENDA, help="Tu tienda", format="%d ⭐"
                )
            } if _col_propia else None,
        )

        _t1, _t2 = st.columns(2)
        with _t1:
            st.markdown("**Top 10 tags — todas las tiendas**")
            _top10 = (
                _tags_exp["Tag"].value_counts().head(10)
                .rename_axis("Tag").reset_index(name="Productos")
            )
            st.dataframe(_top10, use_container_width=True, hide_index=True)

        with _t2:
            if _col_propia:
                st.markdown(f"**Tags exclusivos de {MI_TIENDA}** (no usados por competidores)")
                _tags_mia   = set(_tags_exp[_tags_exp["Tienda"] == MI_TIENDA]["Tag"].unique())
                _tags_comp  = set(_tags_exp[_tags_exp["Tienda"] != MI_TIENDA]["Tag"].unique())
                _exclusivos = sorted(_tags_mia - _tags_comp)
                if _exclusivos:
                    st.dataframe(
                        pd.DataFrame({"Tag exclusivo": _exclusivos}),
                        use_container_width=True, hide_index=True
                    )
                else:
                    st.info("Sin tags exclusivos detectados.")

    st.divider()

    # ── SECCIÓN 3: Novedades de la Competencia ────────────────────────────────
    st.subheader("Novedades de la Competencia")
    st.caption(
        "Productos publicados recientemente en las tiendas rivales. "
        "Detecta si un competidor está incorporando nuevas fragancias al catálogo."
    )

    _df_pub = _df[_df["Publicado_En"].notna() & (_df["Publicado_En"] != "")].copy()
    _novedades     = pd.DataFrame()
    _novedades_mia = pd.DataFrame()
    _cols_nov: list = []

    if _df_pub.empty:
        st.info("No hay datos de fecha de publicación (solo tiendas Shopify).")
    else:
        _dias = st.slider(
            "Publicados en los últimos N días",
            7, 365, 60, step=7,
            key="novedades_dias",
        )
        _fecha_lim = (pd.Timestamp.today() - pd.Timedelta(days=_dias)).strftime("%Y-%m-%d")
        _novedades = (
            _df_pub[
                (~_df_pub["Es_Mi_Tienda"]) &
                (_df_pub["Publicado_En"] >= _fecha_lim)
            ]
            .sort_values("Publicado_En", ascending=False)
        )
        _novedades_mia = (
            _df_pub[
                _df_pub["Es_Mi_Tienda"] &
                (_df_pub["Publicado_En"] >= _fecha_lim)
            ]
        )

        _mn1, _mn2 = st.columns(2)
        _mn1.metric("Novedades competidores", len(_novedades))
        _mn2.metric(f"Novedades {MI_TIENDA}", len(_novedades_mia))

        if not _novedades.empty:
            _cols_nov = [c for c in ["Tienda", "Marca", "Nombre", "Precio", "ML", "Precio_ML", "Publicado_En", "URL"] if c in _novedades.columns]
            st.dataframe(_novedades[_cols_nov], use_container_width=True, hide_index=True, height=380)

            _nov_por_tienda = _novedades["Tienda"].value_counts().rename_axis("Tienda").reset_index(name="Novedades")
            st.bar_chart(_nov_por_tienda.set_index("Tienda"), height=220)
        else:
            st.info(f"Sin novedades de competidores en los últimos {_dias} días.")

    st.divider()

    # ── SECCIÓN 4: Calidad de Catálogo ────────────────────────────────────────
    st.subheader("Calidad de Catálogo")

    _cc1, _cc2 = st.columns(2)

    with _cc1:
        st.markdown("##### Imágenes promedio por producto")
        if "N_Imagenes" in _df.columns:
            _avg_imgs = (
                _df[_df["N_Imagenes"] > 0]
                .groupby("Tienda")["N_Imagenes"]
                .mean()
                .round(1)
                .sort_values(ascending=False)
                .rename("Imgs promedio")
            )
            if not _avg_imgs.empty:
                st.bar_chart(_avg_imgs, height=260)
                st.caption("Más imágenes = mejor experiencia de compra y mayor señal de calidad para Google.")
            else:
                st.info("Sin datos de imágenes.")
        else:
            st.info("Sin datos (re-ejecuta la comparativa).")

    with _cc2:
        st.markdown("##### Largo de descripción promedio (chars)")
        if "Desc_Largo" in _df.columns:
            _avg_desc = (
                _df[_df["Desc_Largo"] > 0]
                .groupby("Tienda")["Desc_Largo"]
                .mean()
                .round(0)
                .sort_values(ascending=False)
                .rename("Chars promedio")
            )
            if not _avg_desc.empty:
                st.bar_chart(_avg_desc, height=260)
                st.caption("Descripciones más largas = más contenido indexable por Google.")
            else:
                st.info("Sin datos de descripción.")
        else:
            st.info("Sin datos (re-ejecuta la comparativa).")

    st.markdown("##### Profundidad de catálogo — variantes por marca y tienda")
    st.caption(
        "Suma de variantes (tamaños) que cada tienda ofrece por marca. "
        "Una mayor profundidad indica más opciones para el cliente."
    )
    if "N_Variantes" in _df.columns:
        _prof = (
            _df[_df["N_Variantes"].notna()]
            .groupby(["Marca", "Tienda"])["N_Variantes"]
            .sum()
            .reset_index()
            .pivot(index="Marca", columns="Tienda", values="N_Variantes")
            .fillna(0)
            .astype(int)
            .sort_index()
        )
        _prof.columns.name = None
        if not _prof.empty:
            _prof.insert(0, "Total", _prof.sum(axis=1))
            _prof = _prof.sort_values("Total", ascending=False)
            st.dataframe(_prof, use_container_width=True, height=450)

            _buf_intel = io.BytesIO()
            with pd.ExcelWriter(_buf_intel, engine="openpyxl") as _w:
                if not _df_ml.empty:
                    _best.to_excel(_w, sheet_name="Precio_por_ML", index=False)
                if not _prof.empty:
                    _prof.to_excel(_w, sheet_name="Profundidad_Catalogo")
                if not _novedades.empty and _cols_nov:
                    _novedades[_cols_nov].to_excel(_w, sheet_name="Novedades", index=False)
            st.download_button(
                "Exportar Inteligencia de Mercado Excel",
                _buf_intel.getvalue(),
                "inteligencia_mercado.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        else:
            st.info("Sin datos de variantes.")
    else:
        st.info("Sin datos de variantes (re-ejecuta la comparativa).")

    st.divider()

    # ── SECCIÓN 5: Recomendaciones SEO 2025-2026 ──────────────────────────────
    st.subheader("Recomendaciones SEO — Mejores Prácticas 2025-2026")
    st.caption(
        "Plan de acción priorizado basado en las últimas actualizaciones de Google: "
        "Core Web Vitals (INP 2024), E-E-A-T, AI Overviews / SGE, Helpful Content System, "
        "Schema Markup y Mobile-First Indexing. "
        "Cuando ejecutas el **Análisis SEO** (Tab 3) se incorporan hallazgos reales de tu sitio."
    )

    _seo_res  = st.session_state.get("seo_resultados")
    _seo_glob = st.session_state.get("seo_global")

    _recomendaciones = generar_recomendaciones_seo(
        resultados=_seo_res,
        global_seo=_seo_glob,
        df_catalogo=_df,
        tienda_propia=MI_TIENDA,
    )

    _ORDEN_PRIORIDAD = ["Urgente", "Alta", "Media", "Baja"]
    _conteo = {p: sum(1 for r in _recomendaciones if r["prioridad"] == p) for p in _ORDEN_PRIORIDAD}
    _col_u, _col_a, _col_m, _col_b = st.columns(4)
    _col_u.metric("🔴 Urgente", _conteo["Urgente"])
    _col_a.metric("🟠 Alta",    _conteo["Alta"])
    _col_m.metric("🟡 Media",   _conteo["Media"])
    _col_b.metric("🟢 Baja",    _conteo["Baja"])

    if _seo_res:
        st.success(
            f"✅ Análisis SEO disponible — se incorporaron hallazgos reales de "
            f"{len(_seo_res)} página(s) analizada(s).",
            icon="🔍",
        )
    else:
        st.info(
            "Ejecuta el **Análisis SEO** (Tab 3) para incorporar hallazgos específicos de tu sitio.",
            icon="💡",
        )

    _filtro_prior = st.multiselect(
        "Filtrar por prioridad",
        options=_ORDEN_PRIORIDAD,
        default=["Urgente", "Alta"],
        key="seo_rec_filtro",
    )
    _filtro_fuente = st.multiselect(
        "Filtrar por fuente",
        options=sorted({r.get("fuente", "") for r in _recomendaciones}),
        default=[],
        key="seo_rec_fuente",
        placeholder="Todas las fuentes",
    )

    _rec_filtradas = [
        r for r in _recomendaciones
        if r["prioridad"] in _filtro_prior
        and (not _filtro_fuente or r.get("fuente", "") in _filtro_fuente)
    ]

    _ORDEN_MAP = {p: i for i, p in enumerate(_ORDEN_PRIORIDAD)}
    _rec_filtradas.sort(key=lambda r: (_ORDEN_MAP.get(r["prioridad"], 99), r["categoria"]))

    st.caption(f"Mostrando {len(_rec_filtradas)} de {len(_recomendaciones)} recomendaciones.")

    _BADGE_CSS = {
        "Urgente": "background:#c0392b;color:#fff;padding:2px 10px;border-radius:6px;font-size:0.78rem;font-weight:600;",
        "Alta":    "background:#e67e22;color:#fff;padding:2px 10px;border-radius:6px;font-size:0.78rem;font-weight:600;",
        "Media":   "background:#f1c40f;color:#1a1a1a;padding:2px 10px;border-radius:6px;font-size:0.78rem;font-weight:600;",
        "Baja":    "background:#27ae60;color:#fff;padding:2px 10px;border-radius:6px;font-size:0.78rem;font-weight:600;",
    }

    _cats_orden: list = []
    _rec_por_cat: dict[str, list] = {}
    for _rec in _rec_filtradas:
        _cat = _rec["categoria"]
        if _cat not in _rec_por_cat:
            _rec_por_cat[_cat] = []
            _cats_orden.append(_cat)
        _rec_por_cat[_cat].append(_rec)

    if not _rec_filtradas:
        st.info("No hay recomendaciones para los filtros seleccionados.")
    else:
        for _cat in _cats_orden:
            st.markdown(f"##### {_cat}")
            for _rec in _rec_por_cat[_cat]:
                _badge     = _BADGE_CSS.get(_rec["prioridad"], "")
                _fuente_txt = _rec.get("fuente", "")
                with st.expander(_rec["titulo"], expanded=False):
                    st.markdown(
                        f"<span style='{_badge}'>{_rec['prioridad']}</span>"
                        f"&nbsp; <span style='color:#9a9ab0;font-size:0.8rem;'>{_fuente_txt}</span>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"**¿Por qué importa?** {_rec['descripcion']}")
                    st.markdown("**Cómo resolverlo:**")
                    _lineas = [l.strip() for l in _rec["accion"].split("\n") if l.strip()]
                    for _linea in _lineas:
                        st.markdown(f"- {_linea}")

    if _recomendaciones:
        _df_rec_export = pd.DataFrame([
            {
                "Prioridad":       r["prioridad"],
                "Categoría":       r["categoria"],
                "Título":          r["titulo"],
                "Por qué importa": r["descripcion"],
                "Acción":          r["accion"],
                "Fuente":          r.get("fuente", ""),
            }
            for r in sorted(
                _recomendaciones,
                key=lambda r: (_ORDEN_MAP.get(r["prioridad"], 99), r["categoria"]),
            )
        ])
        _buf_rec = io.BytesIO()
        _df_rec_export.to_excel(_buf_rec, index=False, engine="openpyxl")
        st.download_button(
            "Exportar Recomendaciones SEO Excel",
            _buf_rec.getvalue(),
            "recomendaciones_seo_2025.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )

    st.divider()

    # ── SECCIÓN 6: Métricas Cruzadas ──────────────────────────────────────────
    st.subheader("Métricas Cruzadas — Inteligencia Integrada")
    st.caption(
        "Análisis que combina precios, bestsellers y SEO "
        "para identificar oportunidades prioritarias de negocio."
    )
    _cross_pop  = st.session_state.get("df_populares")
    _cross_comp = st.session_state.get("df_comp")

    if _cross_pop is None or (hasattr(_cross_pop, "empty") and _cross_pop.empty):
        st.info(
            "Ejecuta el **Ranking de Populares** (Tab 2) para activar las métricas cruzadas.",
            icon="ℹ️",
        )
        return

    _pop_marcas_lower = set(
        _cross_pop[_cross_pop["Marca"] != ""]["Marca"]
        .str.strip().str.lower().unique()
    )

    # ── Oportunidades de precio ───────────────────────────────────────────────
    st.markdown("#### Oportunidades de Precio")
    st.caption(
        "Productos donde Maison Maleb es ≥15% más caro que el promedio de competidores "
        "Y cuya marca aparece en los bestsellers de la competencia."
    )
    if _cross_comp is not None and not _cross_comp.empty:
        _dif_cross_cols = [c for c in _cross_comp.columns if c.startswith("Diferencia_%_")]
        if _dif_cross_cols:
            _opp = _cross_comp.copy()
            for _cc in _dif_cross_cols:
                _opp[_cc] = pd.to_numeric(_opp[_cc], errors="coerce")
            _opp["_diff_avg"]  = _opp[_dif_cross_cols].mean(axis=1, skipna=True)
            _opp_filtradas     = _opp[_opp["_diff_avg"] >= 15].copy()
            _mm_nombre_col     = f"Nombre_{MI_TIENDA}"
            _mm_precio_col     = f"Precio_{MI_TIENDA}"
            _opp_filtradas["En_Bestsellers"] = (
                _opp_filtradas["Marca"].str.strip().str.lower().isin(_pop_marcas_lower)
            )
            _opp_pop = _opp_filtradas[_opp_filtradas["En_Bestsellers"]].copy()
            if not _opp_pop.empty:
                _cols_show = [
                    c for c in [_mm_nombre_col, "Marca", _mm_precio_col, "_diff_avg"]
                    if c in _opp_pop.columns
                ]
                _opp_show = _opp_pop[_cols_show].rename(columns={
                    _mm_nombre_col: "Producto",
                    _mm_precio_col: "Precio MM (CLP)",
                    "_diff_avg":    "% más caro que promedio",
                }).sort_values("% más caro que promedio", ascending=False)
                _opp_show["% más caro que promedio"] = _opp_show["% más caro que promedio"].round(1)
                st.dataframe(_opp_show, use_container_width=True, hide_index=True)
                st.caption(f"{len(_opp_show)} productos con oportunidad de ajuste de precio.")
            else:
                st.success("Sin productos con precio crítico en categorías populares.")
        else:
            st.info("Re-ejecuta la Comparativa de Precios para obtener diferenciales.", icon="ℹ️")
    else:
        st.info("Ejecuta la **Comparativa de Precios** (Tab 1) para ver oportunidades.", icon="ℹ️")

    # ── Mercado no cubierto ───────────────────────────────────────────────────
    st.markdown("#### Mercado No Cubierto")
    st.caption(
        "Marcas con alta presencia en bestsellers de competidores "
        "que no están en el catálogo de Maison Maleb."
    )
    _score_marcas_cross = (
        _cross_pop[_cross_pop["Marca"] != ""]
        .assign(_ml=lambda d: d["Marca"].str.strip().str.lower())
        .groupby(["Marca", "_ml"])
        .agg(
            Apariciones=("Posicion", "count"),
            Precio_Promedio=("Precio", "mean"),
            Desc_Promedio=("Descuento_%", "mean"),
        )
        .round({"Precio_Promedio": 0, "Desc_Promedio": 1})
        .reset_index()
    )
    _marcas_mia_cross = set(
        _df[_df["Es_Mi_Tienda"] == True]["Marca"]
        .dropna().str.strip().str.lower().unique()
    )
    _no_cubiertas = (
        _score_marcas_cross[~_score_marcas_cross["_ml"].isin(_marcas_mia_cross)]
        .drop(columns=["_ml"])
        .sort_values("Apariciones", ascending=False)
    )
    if not _no_cubiertas.empty:
        _no_cubiertas.columns = [
            "Marca", "Apariciones en Bestsellers",
            "Precio Promedio (CLP)", "Desc. Promedio (%)",
        ]
        st.dataframe(_no_cubiertas, use_container_width=True, hide_index=True, height=300)
    else:
        st.success("Catálogo completo — todas las marcas populares están presentes.")

    # ── Correlación SEO ↔ Demanda ─────────────────────────────────────────────
    _seo_cross = st.session_state.get("seo_resultados")
    if _seo_cross:
        st.markdown("#### Correlación SEO ↔ Demanda")
        st.caption(
            "Páginas con bajo score SEO (< 65) que corresponden a categorías "
            "con marcas activas en los bestsellers de la competencia."
        )
        _seo_bajo = [p for p in _seo_cross if not p.error and p.score < 65]
        if _seo_bajo:
            _df_seo_cross = pd.DataFrame([{
                "Página":          p.nombre,
                "URL":             p.url,
                "Score SEO":       p.score,
                "Velocidad (ms)":  p.tiempo_ms,
                "Issues Críticos": sum(1 for i in p.issues if i["nivel"] == "Crítico"),
                "Acción":          "Optimizar SEO — potencial de demanda alto",
            } for p in _seo_bajo])
            st.dataframe(_df_seo_cross, use_container_width=True, hide_index=True)
        else:
            st.success("Todas las páginas tienen score SEO ≥ 65. Sin oportunidades críticas.")
    else:
        st.info(
            "Ejecuta el **Análisis SEO** (Tab 3) para ver correlaciones SEO ↔ demanda.",
            icon="ℹ️",
        )
