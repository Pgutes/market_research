"""Vista: Tab 3 — Análisis SEO."""
import io
from urllib.parse import urlparse

import pandas as pd
import streamlit as st
from bs4 import BeautifulSoup

from scrapers.market_scraper import TIENDAS, MI_TIENDA
from scrapers.seo_analyzer import (
    SEOAnalyzer, PAGINAS_DEFAULT, SITIO_BASE,
    densidad_keywords, nivel_color, generar_recomendaciones_seo,
)
from views.cache import guardar_historial


def render() -> None:
    st.header("Análisis SEO — Maison Maleb")
    st.caption(
        f"Analiza {len(PAGINAS_DEFAULT)} páginas de **{SITIO_BASE}**: "
        "title, meta description, headings, imágenes, Open Graph, Schema, velocidad y más."
    )

    # ── Configuración antes de ejecutar ──────────────────────────────────────
    with st.expander("Configurar páginas a analizar", expanded=False):
        st.markdown("Edita las URLs que se analizarán. Formato: `Nombre | https://url`")
        _seo_paginas_default = "\n".join(f"{n} | {u}" for n, u in PAGINAS_DEFAULT.items())
        if "seo_paginas_input" not in st.session_state:
            st.session_state["seo_paginas_input"] = _seo_paginas_default
        paginas_texto = st.text_area(
            "Páginas (una por línea)",
            key="seo_paginas_input",
            height=160,
        )
        st.markdown("**Keywords a analizar** (separadas por coma)")
        if "seo_keywords" not in st.session_state:
            st.session_state["seo_keywords"] = "perfume, eau de parfum, fragancia, perfumes hombre, perfumes mujer"
        keywords_input = st.text_input(
            "Keywords",
            key="seo_keywords",
        )

    with st.expander("Configurar páginas de la competencia", expanded=False):
        st.markdown(
            "Agrega páginas de la competencia para comparar sus métricas SEO con las tuyas. "
            "Formato: `Nombre | https://url`"
        )
        _seo_comp_default = "\n".join(
            f"{n} | {url}"
            for n, (url, _, _) in TIENDAS.items()
            if n != MI_TIENDA
        )
        if "seo_competidores_input" not in st.session_state:
            st.session_state["seo_competidores_input"] = _seo_comp_default
        competidores_seo_texto = st.text_area(
            "Páginas de competidores (una por línea)",
            key="seo_competidores_input",
            height=180,
        )

    if st.button("Ejecutar análisis SEO", key="btn_seo"):
        paginas_custom: dict[str, str] = {}
        for linea in paginas_texto.strip().splitlines():
            if "|" in linea:
                partes = linea.split("|", 1)
                nombre_p = partes[0].strip()
                url_p    = partes[1].strip()
                if nombre_p and url_p:
                    paginas_custom[nombre_p] = url_p

        competidores_seo: dict[str, str] = {}
        for linea in competidores_seo_texto.strip().splitlines():
            if "|" in linea:
                partes  = linea.split("|", 1)
                nombre_c = partes[0].strip()
                url_c    = partes[1].strip()
                if nombre_c and url_c:
                    competidores_seo[nombre_c] = url_c

        if not paginas_custom:
            st.warning("No hay páginas configuradas para analizar.")
        else:
            analyzer = SEOAnalyzer(SITIO_BASE)
            resultados_seo: list = []
            global_seo = None

            with st.status("Ejecutando análisis SEO...", expanded=True) as status:
                st.write("Verificando robots.txt y sitemap.xml...")
                global_seo = analyzer.analizar_global()

                total_p      = len(paginas_custom)
                progress_seo = st.progress(0)

                for idx_p, (nom_p, url_p) in enumerate(paginas_custom.items()):
                    st.write(f"Analizando **{nom_p}** — {url_p}")
                    pagina_res = analyzer.analizar_pagina(nom_p, url_p)
                    resultados_seo.append(pagina_res)
                    progress_seo.progress((idx_p + 1) / total_p)

                resultados_comp: list = []
                if competidores_seo:
                    st.write("---")
                    st.write(f"Analizando {len(competidores_seo)} páginas de competidores...")
                    progress_comp = st.progress(0)
                    for idx_c, (nom_c, url_c) in enumerate(competidores_seo.items()):
                        st.write(f"Analizando competidor **{nom_c}** — {url_c}")
                        parsed = urlparse(url_c)
                        base_c = f"{parsed.scheme}://{parsed.netloc}"
                        comp_analyzer = SEOAnalyzer(base_c)
                        resultados_comp.append(comp_analyzer.analizar_pagina(nom_c, url_c))
                        progress_comp.progress((idx_c + 1) / len(competidores_seo))

                status.update(label="Análisis completado", state="complete")

            st.session_state["seo_resultados"]      = resultados_seo
            st.session_state["seo_global"]           = global_seo
            st.session_state["seo_resultados_comp"]  = resultados_comp
            st.session_state["seo_keywords_list"]    = [
                k.strip() for k in keywords_input.split(",") if k.strip()
            ]

            if resultados_seo:
                _scores_seo_h = [p.score for p in resultados_seo if not p.error]
                guardar_historial({
                    "tipo": "seo",
                    "metricas": {
                        "paginas_analizadas":    len(resultados_seo),
                        "score_promedio":        round(sum(_scores_seo_h) / max(1, len(_scores_seo_h))),
                        "paginas_con_criticos":  sum(1 for p in resultados_seo if any(i["nivel"] == "Crítico" for i in p.issues)),
                        "velocidad_promedio_ms": int(sum(p.tiempo_ms for p in resultados_seo if not p.error) / max(1, len(_scores_seo_h))),
                        "paginas_ok":            sum(1 for p in resultados_seo if not p.error and p.score >= 80),
                    },
                })

    # ── Resultados ────────────────────────────────────────────────────────────
    if "seo_resultados" in st.session_state:
        resultados_seo = st.session_state["seo_resultados"]
        global_seo     = st.session_state["seo_global"]
        kws            = st.session_state.get("seo_keywords_list", [])

        st.divider()

        # ── Bloque global ─────────────────────────────────────────────────────
        st.subheader("Estado técnico global")
        cg1, cg2, cg3, cg4 = st.columns(4)
        with cg1:
            st.metric(
                "robots.txt",
                "Activo" if global_seo.robots_txt_ok else "No encontrado",
                help="Google usa robots.txt para saber qué rastrear",
            )
        with cg2:
            st.metric(
                "sitemap.xml",
                f"{global_seo.sitemap_urls_count} URLs" if global_seo.sitemap_ok else "No encontrado",
                help="Sitemap indexado por Google Search Console",
            )
        with cg3:
            st.metric(
                "Redirección www",
                "Correcta" if global_seo.redirige_www else ("Revisar" if global_seo.redirige_www is False else "—"),
                help="www debe redirigir a la versión principal del dominio",
            )
        with cg4:
            bloquea = global_seo.robots_txt_bloquea_bot
            st.metric(
                "Googlebot bloqueado",
                "Sí" if bloquea else "No",
                help="Un Disallow: / en robots.txt bloquearía la indexación completa",
            )

        if global_seo.robots_txt_ok:
            with st.expander("robots.txt — contenido"):
                st.code(global_seo.robots_txt_contenido, language="text")

        st.divider()

        # ── Puntuaciones ─────────────────────────────────────────────────────
        st.subheader("Puntuación SEO por página")
        score_cols = st.columns(len(resultados_seo))
        for i, pag in enumerate(resultados_seo):
            criticos     = sum(1 for iss in pag.issues if iss["nivel"] == "Crítico")
            advertencias = sum(1 for iss in pag.issues if iss["nivel"] == "Advertencia")
            if pag.score >= 80:
                cls_val, cls_badge, badge_txt = "sc-green",  "badge-green",  "Bueno"
            elif pag.score >= 50:
                cls_val, cls_badge, badge_txt = "sc-orange", "badge-orange", "Mejorable"
            else:
                cls_val, cls_badge, badge_txt = "sc-red",    "badge-red",    "Crítico"
            with score_cols[i]:
                st.markdown(f"""
                <div class="seo-score-card">
                  <div class="sc-nombre">{pag.nombre}</div>
                  <div class="sc-valor {cls_val}">{pag.score}</div>
                  <div class="sc-label">/ 100 puntos</div>
                  <div class="sc-badge {cls_badge}">{badge_txt}</div>
                  <div class="sc-issues">{criticos} críticos &nbsp;·&nbsp; {advertencias} advertencias</div>
                </div>
                """, unsafe_allow_html=True)

        st.divider()

        # ── Resumen Consolidado SEO ───────────────────────────────────────────
        st.subheader("Resumen Consolidado")
        _n_seo        = len(resultados_seo)
        _ok_title     = sum(1 for p in resultados_seo if not p.error and 50 <= p.title_len <= 60)
        _ok_meta      = sum(1 for p in resultados_seo if not p.error and 120 <= p.meta_desc_len <= 160)
        _slow_pages   = sum(1 for p in resultados_seo if not p.error and p.tiempo_ms > 2000)
        _avg_speed_ms = int(
            sum(p.tiempo_ms for p in resultados_seo if not p.error)
            / max(1, sum(1 for p in resultados_seo if not p.error))
        )
        _total_imgs   = sum(p.img_total   for p in resultados_seo if not p.error)
        _imgs_sin_alt = sum(p.img_sin_alt for p in resultados_seo if not p.error)
        _pages_og     = sum(1 for p in resultados_seo if not p.error and p.og_image)
        _pages_schema = sum(1 for p in resultados_seo if not p.error and p.schema_tipos)
        _pages_crit   = sum(1 for p in resultados_seo if any(i["nivel"] == "Crítico" for i in p.issues))
        _score_avg    = round(sum(p.score for p in resultados_seo) / max(1, _n_seo))

        _rs1, _rs2, _rs3, _rs4 = st.columns(4)
        _rs1.metric("Title en rango óptimo",     f"{_ok_title}/{_n_seo}",   help="50–60 chars")
        _rs2.metric("Meta desc en rango óptimo", f"{_ok_meta}/{_n_seo}",    help="120–160 chars")
        _rs3.metric(
            "Velocidad promedio",
            f"{_avg_speed_ms} ms",
            delta=f"{_slow_pages} págs. lentas (>2s)" if _slow_pages else "Todas < 2s",
            delta_color="inverse",
        )
        _rs4.metric("Score promedio", f"{_score_avg}/100")

        _rs5, _rs6, _rs7, _rs8 = st.columns(4)
        _rs5.metric(
            "Imágenes sin alt",
            f"{_imgs_sin_alt}/{_total_imgs}" if _total_imgs else "—",
            delta=f"{round(_imgs_sin_alt / _total_imgs * 100, 1)}%" if _total_imgs else None,
            delta_color="inverse",
        )
        _rs6.metric("Cobertura OG Image", f"{_pages_og}/{_n_seo}",     help="Páginas con og:image")
        _rs7.metric("Cobertura Schema",   f"{_pages_schema}/{_n_seo}", help="Páginas con JSON-LD")
        _rs8.metric(
            "Páginas con issues críticos",
            _pages_crit,
            delta_color="inverse",
        )

        st.divider()

        # ── Detalle por página ────────────────────────────────────────────────
        st.subheader("Detalle por página")
        pagina_sel = st.selectbox(
            "Selecciona una página",
            [p.nombre for p in resultados_seo],
            key="seo_pagina_sel",
        )
        pag_data = next(p for p in resultados_seo if p.nombre == pagina_sel)

        if pag_data.error:
            st.error(f"Error al analizar esta página: {pag_data.error}")
        else:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Score", f"{pag_data.score}/100")
            c2.metric("HTTP", pag_data.status_code)
            c3.metric("Tiempo respuesta", f"{pag_data.tiempo_ms} ms")
            c4.metric("Palabras", pag_data.word_count)

            col_a, col_b = st.columns(2)

            with col_a:
                st.markdown("#### Metadatos")
                st.markdown(f"**Title** ({pag_data.title_len} chars)")
                if pag_data.title:
                    st.info(pag_data.title)
                else:
                    st.error("Sin title")

                st.markdown(f"**Meta description** ({pag_data.meta_desc_len} chars)")
                if pag_data.meta_desc:
                    st.info(pag_data.meta_desc)
                else:
                    st.error("Sin meta description")

                st.markdown(f"**Canonical:** `{pag_data.canonical or '—'}`")
                st.markdown(f"**Meta robots:** `{pag_data.meta_robots or 'no declarado (index, follow por defecto)'}`")
                st.markdown(f"**Viewport:** {'Sí' if pag_data.tiene_viewport else 'No'}")
                st.markdown(f"**HTTPS:** {'Sí' if pag_data.es_https else 'No'}")

            with col_b:
                st.markdown("#### Headings")
                if pag_data.h1_lista:
                    for h in pag_data.h1_lista:
                        st.markdown(f"- **H1:** {h}")
                else:
                    st.error("Sin H1")
                st.markdown(f"- H2: **{pag_data.h2_count}** · H3: **{pag_data.h3_count}**")

                st.markdown("#### Imágenes")
                st.markdown(
                    f"Total: **{pag_data.img_total}** · Sin alt: **{pag_data.img_sin_alt}** · Alt vacío: **{pag_data.img_alt_vacio}**"
                )

                st.markdown("#### Links")
                st.markdown(
                    f"Internos: **{pag_data.links_internos}** · Externos: **{pag_data.links_externos}**"
                )

                st.markdown("#### Schema markup")
                if pag_data.schema_tipos:
                    st.success(", ".join(pag_data.schema_tipos))
                else:
                    st.warning("No se detectó Schema markup")

            st.markdown("#### Open Graph")
            og_cols = st.columns(3)
            og_cols[0].markdown(f"**og:title**  \n{pag_data.og_title or 'No declarado'}")
            og_cols[1].markdown(f"**og:description**  \n{pag_data.og_description or 'No declarado'}")
            og_cols[2].markdown(f"**og:image**  \n{pag_data.og_image or 'No declarado'}")

            if kws:
                st.markdown("#### Densidad de keywords")
                try:
                    import requests as _req
                    resp_kw = _req.get(pag_data.url_final or pag_data.url, timeout=15, headers={
                        "User-Agent": "Mozilla/5.0"
                    })
                    soup_kw = BeautifulSoup(resp_kw.text, "lxml")
                    for tag_rm in soup_kw(["script", "style", "meta", "head"]):
                        tag_rm.decompose()
                    texto_kw   = soup_kw.get_text(" ", strip=True)
                    densidades = densidad_keywords(texto_kw, kws)
                    df_kw = pd.DataFrame(
                        [{"Keyword": k, "Densidad (%)": v} for k, v in densidades.items()]
                    ).sort_values("Densidad (%)", ascending=False)
                    st.dataframe(df_kw, use_container_width=True, hide_index=True)
                except Exception:
                    st.warning("No se pudo calcular la densidad de keywords.")

        st.divider()

        # ── Tabla de issues consolidada ───────────────────────────────────────
        st.subheader("Issues detectados")
        filas_issues = []
        for pag in resultados_seo:
            for iss in pag.issues:
                filas_issues.append({
                    "Página":      pag.nombre,
                    "Nivel":       iss["nivel"],
                    "Categoría":   iss["categoria"],
                    "Descripción": iss["mensaje"],
                })

        if filas_issues:
            df_issues = pd.DataFrame(filas_issues)
            df_issues["_orden"] = df_issues["Nivel"].apply(
                lambda x: 0 if x == "Crítico" else (1 if x == "Advertencia" else 2)
            )
            df_issues = df_issues.sort_values(["_orden", "Página"]).drop(columns=["_orden"])
            st.dataframe(df_issues, use_container_width=True, hide_index=True, height=400)

            csv_seo = df_issues.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")
            st.download_button(
                "Exportar issues CSV",
                csv_seo,
                "seo_issues.csv",
                "text/csv",
            )
        else:
            st.success("¡Sin issues detectados!")

    # ── Comparativa vs Competidores ───────────────────────────────────────────
    if (
        "seo_resultados_comp" in st.session_state
        and st.session_state["seo_resultados_comp"]
        and "seo_resultados" in st.session_state
    ):
        resultados_comp    = st.session_state["seo_resultados_comp"]
        resultados_propios = st.session_state["seo_resultados"]

        st.divider()
        st.subheader("Comparativa SEO vs Competidores")
        st.caption(
            "Métricas clave de tus páginas vs las de la competencia. "
            "Cuanto mayor el score, mejor posicionamiento potencial."
        )

        st.markdown("##### Score por página analizada")
        todos_resultados = (
            [(pag, "own")  for pag in resultados_propios]
            + [(pag, "comp") for pag in resultados_comp]
        )
        n_cols    = min(len(todos_resultados), 5)
        card_cols = st.columns(n_cols) if n_cols > 0 else []
        for i, (pag, tipo) in enumerate(todos_resultados):
            criticos     = sum(1 for iss in pag.issues if iss["nivel"] == "Crítico")
            advertencias = sum(1 for iss in pag.issues if iss["nivel"] == "Advertencia")
            if pag.score >= 80:
                cls_val, cls_badge, badge_txt = "sc-green",  "badge-green",  "Bueno"
            elif pag.score >= 50:
                cls_val, cls_badge, badge_txt = "sc-orange", "badge-orange", "Mejorable"
            else:
                cls_val, cls_badge, badge_txt = "sc-red",    "badge-red",    "Crítico"
            etiqueta_sitio = (
                f'<div style="font-size:0.65rem;color:#c9a84c;letter-spacing:0.08em;'
                f'text-transform:uppercase;margin-bottom:0.3rem;">✦ Maison Maleb</div>'
                if tipo == "own"
                else f'<div style="font-size:0.65rem;color:#9a9ab0;letter-spacing:0.08em;'
                f'text-transform:uppercase;margin-bottom:0.3rem;">Competidor</div>'
            )
            col_idx = i % n_cols
            with card_cols[col_idx]:
                st.markdown(f"""
                <div class="seo-score-card">
                  {etiqueta_sitio}
                  <div class="sc-nombre">{pag.nombre}</div>
                  <div class="sc-valor {cls_val}">{pag.score}</div>
                  <div class="sc-label">/ 100 puntos</div>
                  <div class="sc-badge {cls_badge}">{badge_txt}</div>
                  <div class="sc-issues">{criticos} críticos &nbsp;·&nbsp; {advertencias} advertencias</div>
                </div>
                """, unsafe_allow_html=True)

        st.markdown("##### Métricas detalladas")

        def _fila_metrica(pag, sitio: str) -> dict:
            return {
                "Sitio":            sitio,
                "Página":           pag.nombre,
                "Score":            pag.score,
                "HTTP":             pag.status_code if not pag.error else "Error",
                "Velocidad (ms)":   pag.tiempo_ms,
                "Palabras":         pag.word_count,
                "Title (chars)":    pag.title_len,
                "MetaDesc (chars)": pag.meta_desc_len,
                "H1":               len(pag.h1_lista),
                "Imgs s/alt":       pag.img_sin_alt,
                "Schema":           "Sí" if pag.schema_tipos else "No",
                "HTTPS":            "Sí" if pag.es_https else "No",
                "OG Image":         "Sí" if pag.og_image else "No",
            }

        filas_comp = (
            [_fila_metrica(p, MI_TIENDA) for p in resultados_propios]
            + [_fila_metrica(p, p.nombre) for p in resultados_comp]
        )
        df_comp_seo = pd.DataFrame(filas_comp)
        st.dataframe(df_comp_seo, use_container_width=True, hide_index=True)

        st.markdown("##### Issues detectados en competidores")
        filas_issues_comp = []
        for pag in resultados_comp:
            for iss in pag.issues:
                filas_issues_comp.append({
                    "Competidor":  pag.nombre,
                    "Nivel":       iss["nivel"],
                    "Categoría":   iss["categoria"],
                    "Descripción": iss["mensaje"],
                })
        if filas_issues_comp:
            df_issues_comp = pd.DataFrame(filas_issues_comp)
            df_issues_comp["_orden"] = df_issues_comp["Nivel"].apply(
                lambda x: 0 if x == "Crítico" else (1 if x == "Advertencia" else 2)
            )
            df_issues_comp = df_issues_comp.sort_values(["_orden", "Competidor"]).drop(columns=["_orden"])
            st.dataframe(df_issues_comp, use_container_width=True, hide_index=True, height=350)
        else:
            st.info("Sin issues detectados en la competencia.")

        buf_comp = io.BytesIO()
        with pd.ExcelWriter(buf_comp, engine="openpyxl") as writer:
            df_comp_seo.to_excel(writer, sheet_name="Comparativa_SEO", index=False)
            if filas_issues_comp:
                df_issues_comp.to_excel(writer, sheet_name="Issues_Competidores", index=False)
        st.download_button(
            "Exportar comparativa Excel",
            buf_comp.getvalue(),
            "seo_comparativa.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
