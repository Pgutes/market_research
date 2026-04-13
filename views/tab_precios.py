"""Vista: Tab 1 — Comparativa de Precios."""
import io
import re

import pandas as pd
import streamlit as st

from scrapers.market_scraper import ScraperPerfumeria, TIENDAS, MI_TIENDA
from views.cache import guardar_cache, _CACHE_PRECIOS, guardar_historial


def render() -> None:
    st.header("Comparativa de Precios vs Competencia")
    st.caption(
        f"Scrapea **{MI_TIENDA}** y los competidores configurados. "
        "El proceso puede tardar varios minutos."
    )

    # ── Configurar competidores ───────────────────────────────────────────────
    with st.expander("Configurar competidores", expanded=False):
        st.markdown(
            "Edita la lista de competidores. "
            "Formato: `Nombre | URL | plataforma | search_path`"
        )
        st.caption(
            "Plataformas soportadas: `shopify`, `jumpseller`. "
            "Deja `search_path` vacío para Shopify."
        )
        _comp_default = "\n".join(
            f"{n} | {url} | {plat} | {spath}"
            for n, (url, plat, spath) in TIENDAS.items()
            if n != MI_TIENDA
        )
        if "comp_tiendas_input" not in st.session_state:
            st.session_state["comp_tiendas_input"] = _comp_default
        competidores_texto = st.text_area(
            "Competidores (uno por línea)",
            key="comp_tiendas_input",
            height=200,
        )

    if st.button("Actualizar datos de precios", key="btn_comparativa"):
        _competidores_custom: dict[str, tuple] = {}
        for _linea in competidores_texto.strip().splitlines():
            _partes = [p.strip() for p in _linea.split("|")]
            if len(_partes) >= 3 and _partes[0] and _partes[1] and _partes[2]:
                _competidores_custom[_partes[0]] = (
                    _partes[1],
                    _partes[2],
                    _partes[3] if len(_partes) > 3 else "",
                )

        scraper = ScraperPerfumeria()
        mi_url, mi_plataforma, _ = TIENDAS[MI_TIENDA]

        with st.status("Obteniendo datos...", expanded=True) as status:
            st.write(f"Cargando catálogo de **{MI_TIENDA}**...")
            scraper.scraping_tienda(mi_url, MI_TIENDA, mi_plataforma)

            marcas_propias = sorted({
                p["Marca"] for p in scraper.productos
                if p["Es_Mi_Tienda"] and p["Marca"]
            })
            st.write(f"{len([p for p in scraper.productos if p['Es_Mi_Tienda']])} productos · {len(marcas_propias)} marcas detectadas")

            competidores = (
                list(_competidores_custom.items())
                if _competidores_custom
                else [(n, d) for n, d in TIENDAS.items() if n != MI_TIENDA]
            )
            progress = st.progress(0)

            for i, (nombre, (url_base, plataforma, search_path)) in enumerate(competidores):
                st.write(f"Procesando **{nombre}**...")
                scraper.scraping_tienda(
                    url_base, nombre, plataforma,
                    marcas=marcas_propias, search_path=search_path
                )
                progress.progress((i + 1) / len(competidores))

            st.write("Generando comparativa...")
            df = pd.DataFrame(scraper.productos)
            df_comp = scraper.comparar_precios(df)

            st.session_state["df_comp"] = df_comp
            st.session_state["df_all"]  = df
            guardar_cache(_CACHE_PRECIOS, {
                "df_comp": df_comp.to_dict(orient="records"),
                "df_all":  df.to_dict(orient="records"),
            })

            # ── Guardar snapshot en historial ─────────────────────────────────
            _vc_h   = [c for c in df_comp.columns if c.startswith("Ventaja_")]
            _vlist  = [v for vc in _vc_h for v in df_comp[vc][df_comp[vc] != "—"].tolist()]
            _vtotal = max(1, len(_vlist))
            _dc_h   = [c for c in df_comp.columns if c.startswith("Diferencia_%_")]
            _diff_h = {}
            for _dch in _dc_h:
                _vals = pd.to_numeric(df_comp[_dch], errors="coerce").dropna()
                if len(_vals):
                    _diff_h[_dch.replace("Diferencia_%_", "")] = round(float(_vals.mean()), 1)

            guardar_historial({
                "tipo": "precios",
                "metricas": {
                    "total_productos":    len(df),
                    "total_comparativas": len(df_comp),
                    "pct_mas_barato":  round(sum(1 for v in _vlist if "Más barato" in v) / _vtotal * 100, 1),
                    "pct_mas_caro":    round(sum(1 for v in _vlist if "Más caro"   in v) / _vtotal * 100, 1),
                    "pct_igual":       round(sum(1 for v in _vlist if "Mismo"      in v) / _vtotal * 100, 1),
                    "diff_promedio_por_competidor": _diff_h,
                },
            })

            status.update(label="Proceso finalizado", state="complete")

        st.success(
            f"{len(df)} productos scrapeados · {len(df_comp)} comparativas generadas"
        )

    # ── Mostrar resultados ────────────────────────────────────────────────────
    if "df_comp" in st.session_state:
        df_comp = st.session_state["df_comp"]

        if df_comp.empty:
            st.warning("No se encontraron productos en común con la competencia.")
        else:
            col_f1, col_f2 = st.columns([1, 3])
            with col_f1:
                marcas_disp = sorted(df_comp["Marca"].dropna().unique())
                sel_marcas  = st.multiselect("Filtrar por marca", marcas_disp)

            df_show = df_comp[df_comp["Marca"].isin(sel_marcas)] if sel_marcas else df_comp

            competidores_cols = [c.replace("Ventaja_", "") for c in df_show.columns if c.startswith("Ventaja_")]
            totales           = len(df_show)

            if competidores_cols:
                cols_met = st.columns(len(competidores_cols))
                for idx, comp in enumerate(competidores_cols):
                    col_v   = f"Ventaja_{comp}"
                    baratos = (df_show[col_v] == "✅ Más barato").sum() if col_v in df_show.columns else 0
                    caros   = (df_show[col_v] == "⚠️  Más caro").sum()  if col_v in df_show.columns else 0
                    with cols_met[idx]:
                        st.metric(
                            label=comp,
                            value=f"+{baratos} / -{caros}",
                            help="Productos más baratos / más caros en Maison Maleb",
                        )

            st.dataframe(df_show, use_container_width=True, height=500)

            col_d1, col_d2 = st.columns(2)
            with col_d1:
                csv_bytes = df_show.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
                st.download_button(
                    "Exportar CSV",
                    csv_bytes,
                    "comparativa_precios.csv",
                    "text/csv",
                )
            with col_d2:
                buf = io.BytesIO()
                with pd.ExcelWriter(buf, engine="openpyxl") as writer:
                    for marca, grupo in df_show.groupby("Marca", sort=True):
                        nombre_hoja = re.sub(r'[\\/?*:\[\]]', '', str(marca))[:31]
                        cols_sin    = [c for c in grupo.columns if c != "Marca"]
                        grupo[cols_sin].to_excel(writer, sheet_name=nombre_hoja, index=False)
                st.download_button(
                    "Exportar Excel",
                    buf.getvalue(),
                    "comparativa_precios.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )

            st.divider()

            # ── Posicionamiento Competitivo Global ───────────────────────────
            st.subheader("Posicionamiento Competitivo Global")
            st.caption(
                "Distribución de precios de Maison Maleb frente al mercado. "
                "Cada comparación producto-competidor cuenta como una instancia."
            )
            _ventaja_cols = [c for c in df_show.columns if c.startswith("Ventaja_")]
            if _ventaja_cols:
                _all_ventajas = []
                for _vc in _ventaja_cols:
                    _all_ventajas.extend(df_show[_vc][df_show[_vc] != "—"].tolist())
                _total_inst = len(_all_ventajas)
                if _total_inst > 0:
                    _n_barato = sum(1 for v in _all_ventajas if "Más barato" in v)
                    _n_caro   = sum(1 for v in _all_ventajas if "Más caro" in v)
                    _n_igual  = sum(1 for v in _all_ventajas if "Mismo" in v)
                    _pg1, _pg2, _pg3 = st.columns(3)
                    _pg1.metric(
                        "Más barato que la competencia",
                        f"{_n_barato / _total_inst * 100:.1f}%",
                        f"{_n_barato} comparaciones",
                    )
                    _pg2.metric(
                        "Mismo precio",
                        f"{_n_igual / _total_inst * 100:.1f}%",
                        f"{_n_igual} comparaciones",
                    )
                    _pg3.metric(
                        "Más caro que la competencia",
                        f"{_n_caro / _total_inst * 100:.1f}%",
                        f"{_n_caro} comparaciones",
                    )

            _dif_cols = [c for c in df_show.columns if c.startswith("Diferencia_%_")]
            if _dif_cols:
                st.markdown("**Índice de precio relativo por competidor**")
                st.caption(
                    "Diferencia porcentual promedio. "
                    "Negativo = Maison Maleb más barato. Positivo = Maison Maleb más caro."
                )
                _idx_rel = {}
                for _dc in _dif_cols:
                    _cname = _dc.replace("Diferencia_%_", "")
                    _valid = pd.to_numeric(df_show[_dc], errors="coerce").dropna()
                    if len(_valid) > 0:
                        _idx_rel[_cname] = round(float(_valid.mean()), 1)
                if _idx_rel:
                    _df_idx = pd.DataFrame({
                        "Competidor": list(_idx_rel.keys()),
                        "Diferencia promedio (%)": list(_idx_rel.values()),
                    }).sort_values("Diferencia promedio (%)")
                    st.bar_chart(_df_idx.set_index("Competidor"), height=260)

            st.divider()

            # ── Análisis de Descuentos ────────────────────────────────────────
            st.subheader("Análisis de Descuentos")
            st.caption("Qué tiendas usan descuentos activos y con qué profundidad.")
            if "df_all" in st.session_state and not st.session_state["df_all"].empty:
                _dfall = st.session_state["df_all"].copy()
                for _col_n in ["Precio", "Precio_Normal"]:
                    _dfall[_col_n] = pd.to_numeric(_dfall[_col_n], errors="coerce")
                _dfall = _dfall[_dfall["Precio"].notna() & (_dfall["Precio"] > 0)]
                _dfall["Tiene_Descuento"] = _dfall["Precio_Normal"] > _dfall["Precio"]
                _dfall["Prof_Descuento_%"] = (
                    (_dfall["Precio_Normal"] - _dfall["Precio"])
                    / _dfall["Precio_Normal"] * 100
                ).where(_dfall["Tiene_Descuento"]).round(1)
                _dd1, _dd2 = st.columns(2)
                with _dd1:
                    st.markdown("**% de productos con descuento activo por tienda**")
                    _desc_pct = (
                        _dfall.groupby("Tienda")["Tiene_Descuento"]
                        .mean().mul(100).round(1)
                        .sort_values(ascending=False)
                        .rename("% en descuento")
                    )
                    st.bar_chart(_desc_pct, height=280)
                with _dd2:
                    st.markdown("**Profundidad promedio del descuento (%)**")
                    _prof_pct = (
                        _dfall[_dfall["Tiene_Descuento"]]
                        .groupby("Tienda")["Prof_Descuento_%"]
                        .mean().round(1)
                        .sort_values(ascending=False)
                        .rename("Desc. promedio (%)")
                    )
                    if not _prof_pct.empty:
                        st.bar_chart(_prof_pct, height=280)
                    else:
                        st.info("Sin descuentos detectados.")
                _desc_tabla = (
                    _dfall.groupby("Tienda")
                    .agg(
                        Productos=("Precio", "count"),
                        En_Descuento=("Tiene_Descuento", "sum"),
                        Pct_Descuento=("Tiene_Descuento", lambda x: round(x.mean() * 100, 1)),
                        Prof_Promedio=("Prof_Descuento_%", "mean"),
                    )
                    .assign(Prof_Promedio=lambda d: d["Prof_Promedio"].round(1))
                    .reset_index()
                )
                _desc_tabla.columns = ["Tienda", "Productos", "En Descuento", "% con Descuento", "Prof. Promedio (%)"]
                st.dataframe(_desc_tabla, use_container_width=True, hide_index=True)
