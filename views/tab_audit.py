"""Vista: Auditoría Completa del Sitio — Crawl + Core Web Vitals."""
import io

import pandas as pd
import streamlit as st

from scrapers.seo_analyzer import SITIO_BASE
from scrapers.site_crawler import (
    PSIResultado,
    ResultadoCrawl,
    SiteCrawler,
    pagespeed_batch,
)


# ─── Helpers de color ─────────────────────────────────────────────────────────

def _score_color(score: int) -> str:
    if score >= 90:
        return "#34d399"
    if score >= 50:
        return "#fbbf24"
    return "#f87171"


def _ms_badge(ms: int, good: int, bad: int) -> str:
    color = "#34d399" if ms <= good else "#fbbf24" if ms <= bad else "#f87171"
    return (
        f'<span style="background:rgba(255,255,255,0.04);border:1px solid {color}20;'
        f'border-radius:6px;padding:2px 8px;color:{color};font-size:0.8rem;">{ms:,} ms</span>'
    )


def render() -> None:
    st.header("Auditoría Completa del Sitio")
    st.caption(
        "Crawl profundo de todas las páginas del sitio + Core Web Vitals "
        "via Google PageSpeed Insights."
    )

    subtab_crawl, subtab_psi = st.tabs(["Crawl Completo", "Core Web Vitals (PageSpeed)"])

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 1 — Crawl
    # ══════════════════════════════════════════════════════════════════════════
    with subtab_crawl:
        st.subheader("Rastreo completo del sitio")
        st.caption(
            "Recorre todas las páginas del sitio por BFS, analizando title, "
            "canonical, hreflang, H1, imágenes sin alt, structured data y más."
        )

        col_url, col_max, col_delay = st.columns([3, 1, 1])
        with col_url:
            sitio_url = st.text_input("URL base del sitio", value=SITIO_BASE, key="crawl_url")
        with col_max:
            max_pages = st.number_input(
                "Máx. páginas", min_value=10, max_value=500, value=150, step=10,
                key="crawl_max_pages",
            )
        with col_delay:
            delay_s = st.number_input(
                "Delay (s)", min_value=0.1, max_value=3.0, value=0.4, step=0.1,
                key="crawl_delay",
            )

        if st.button("Iniciar Crawl", key="btn_crawl"):
            progress_bar = st.progress(0, text="Iniciando rastreo…")

            def cb(url: str, n: int, total: int) -> None:
                pct  = min(n / max(total, 1), 1.0)
                slug = url.replace(sitio_url.rstrip("/"), "") or "/"
                progress_bar.progress(pct, text=f"[{n}/{total}] {slug[:70]}")

            try:
                crawler  = SiteCrawler(sitio_url, max_pages=int(max_pages), delay=float(delay_s))
                resultado = crawler.crawl(callback=cb)
                progress_bar.empty()
                st.session_state["crawl_resultado"] = resultado
                st.success(f"Crawl completado: {len(resultado.paginas)} páginas analizadas.")
            except Exception as exc:
                progress_bar.empty()
                st.error(f"Error durante el crawl: {exc}")

        if "crawl_resultado" not in st.session_state:
            return

        r: ResultadoCrawl = st.session_state["crawl_resultado"]
        paginas = r.paginas

        # ── KPIs ─────────────────────────────────────────────────────────────
        st.divider()
        total       = len(paginas)
        ok_cnt      = sum(1 for p in paginas if p.status_code == 200 and not p.error)
        rotas_cnt   = sum(1 for p in paginas if p.status_code >= 400)
        noindex_cnt = sum(1 for p in paginas if p.noindex)
        sin_h1      = sum(1 for p in paginas if p.h1_count == 0 and p.status_code == 200)
        sin_title   = sum(1 for p in paginas if not p.title and p.status_code == 200)
        dup_titles  = len(r.titulos_duplicados)
        dup_metas   = len(r.metas_duplicadas)

        k = st.columns(8)
        k[0].metric("Páginas rastreadas", total)
        k[1].metric("OK (200)", ok_cnt)
        k[2].metric("Rotas (4xx/5xx)", rotas_cnt,
                    delta=f"-{rotas_cnt}" if rotas_cnt else None, delta_color="inverse")
        k[3].metric("Noindex", noindex_cnt,
                    delta=f"-{noindex_cnt}" if noindex_cnt else None, delta_color="inverse")
        k[4].metric("Sin H1", sin_h1,
                    delta=f"-{sin_h1}" if sin_h1 else None, delta_color="inverse")
        k[5].metric("Sin título", sin_title,
                    delta=f"-{sin_title}" if sin_title else None, delta_color="inverse")
        k[6].metric("Títulos dup.", dup_titles,
                    delta=f"-{dup_titles}" if dup_titles else None, delta_color="inverse")
        k[7].metric("Metas dup.", dup_metas,
                    delta=f"-{dup_metas}" if dup_metas else None, delta_color="inverse")

        st.divider()

        # ── Sub-tabs de resultados ────────────────────────────────────────────
        ti, td, tdup, thr = st.tabs([
            "Issues", "Inventario de páginas", "Duplicados", "Hreflang & Canonicals",
        ])

        with ti:
            st.subheader("Issues detectados")
            rows_issues = []
            for p in paginas:
                def add_i(nivel: str, problema: str) -> None:
                    rows_issues.append({"URL": p.url, "Nivel": nivel, "Problema": problema})

                if p.error:
                    add_i("Crítico", f"Error de conexión: {p.error}")
                elif p.status_code >= 400:
                    add_i("Crítico", f"HTTP {p.status_code}")
                elif p.status_code == 200:
                    if p.noindex:
                        add_i("Crítico", "Noindex activo — Google no indexará esta página")
                    if not p.title:
                        add_i("Crítico", "Sin tag <title>")
                    if p.h1_count == 0:
                        add_i("Crítico", "Sin H1")
                    if p.h1_count > 1:
                        add_i("Advertencia", f"{p.h1_count} etiquetas H1 (debe ser exactamente 1)")
                    if not p.canonical:
                        add_i("Advertencia", "Sin URL canónica")
                    if p.img_sin_alt > 0:
                        add_i("Advertencia", f"{p.img_sin_alt} imagen(es) sin atributo alt")
                    if p.redirect_count > 1:
                        add_i("Advertencia", f"Cadena de {p.redirect_count} redirecciones")
                    if not p.schema_tipos:
                        add_i("Info", "Sin structured data (JSON-LD)")

            if rows_issues:
                df_issues = pd.DataFrame(rows_issues)
                niveles_sel = st.multiselect(
                    "Filtrar por nivel",
                    ["Crítico", "Advertencia", "Info"],
                    default=["Crítico", "Advertencia"],
                    key="crawl_nivel_filter",
                )
                df_show_i = df_issues[df_issues["Nivel"].isin(niveles_sel)]
                st.caption(f"{len(df_show_i)} issues mostrados")
                st.dataframe(df_show_i, use_container_width=True, hide_index=True, height=500)

                buf_i = io.BytesIO()
                df_issues.to_excel(buf_i, index=False, engine="openpyxl")
                st.download_button(
                    "Exportar Issues Excel",
                    buf_i.getvalue(),
                    "crawl_issues.xlsx",
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            else:
                st.success("Sin issues detectados.")

        with td:
            st.subheader("Inventario completo de páginas")
            rows_all = []
            for p in paginas:
                rows_all.append({
                    "URL":          p.url,
                    "Status":       p.status_code,
                    "Título":       p.title,
                    "Meta Desc":    (p.meta_desc[:80] + "…") if len(p.meta_desc) > 80 else p.meta_desc,
                    "H1":           p.h1_first,
                    "Canonical":    p.canonical,
                    "Schema":       ", ".join(p.schema_tipos) if p.schema_tipos else "",
                    "Noindex":      "Sí" if p.noindex else "",
                    "Img sin alt":  p.img_sin_alt,
                    "Tiempo (ms)":  p.tiempo_ms,
                    "Profundidad":  p.nivel_profundidad,
                })
            df_all = pd.DataFrame(rows_all)
            st.dataframe(df_all, use_container_width=True, hide_index=True, height=520)

            buf_a = io.BytesIO()
            df_all.to_excel(buf_a, index=False, engine="openpyxl")
            st.download_button(
                "Exportar inventario Excel",
                buf_a.getvalue(),
                "inventario_sitio.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        with tdup:
            st.subheader("Títulos y meta descriptions duplicadas")

            if r.titulos_duplicados:
                st.warning(f"{len(r.titulos_duplicados)} títulos duplicados")
                rows_dt = [
                    {"Título": t, "URLs": " | ".join(urls)}
                    for t, urls in r.titulos_duplicados.items()
                ]
                st.dataframe(pd.DataFrame(rows_dt), use_container_width=True, hide_index=True)
            else:
                st.success("Sin títulos duplicados.")

            st.divider()

            if r.metas_duplicadas:
                st.warning(f"{len(r.metas_duplicadas)} meta descriptions duplicadas")
                rows_dm = [
                    {"Meta description": (m[:100] + "…") if len(m) > 100 else m, "URLs": " | ".join(urls)}
                    for m, urls in r.metas_duplicadas.items()
                ]
                st.dataframe(pd.DataFrame(rows_dm), use_container_width=True, hide_index=True)
            else:
                st.success("Sin meta descriptions duplicadas.")

        with thr:
            st.subheader("Hreflang & Canonicals")

            if r.hreflang_issues:
                st.warning(f"{len(r.hreflang_issues)} issues de hreflang")
                for msg in r.hreflang_issues[:50]:
                    st.markdown(f"- {msg}")
            else:
                st.success("Sin issues de hreflang detectados.")

            st.divider()

            if r.canonicals_rotos:
                st.warning(f"{len(r.canonicals_rotos)} canonicals apuntan a URLs no rastreadas")
                for url in r.canonicals_rotos[:50]:
                    st.markdown(f"- `{url}`")
            else:
                st.success("Sin canonicals rotos detectados.")

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 2 — PageSpeed / Core Web Vitals
    # ══════════════════════════════════════════════════════════════════════════
    with subtab_psi:
        st.subheader("Core Web Vitals — Google PageSpeed Insights")
        st.caption(
            "Obtiene LCP, FCP, CLS, TTFB y TBT reales desde la API de Google. "
            "Sin clave API: ~25 consultas/día gratis. Con clave: cuota mayor."
        )

        psi_col1, psi_col2 = st.columns([3, 1])
        with psi_col1:
            # Pre-cargar URLs si hay crawl previo
            _urls_default_psi = SITIO_BASE + "/"
            if "crawl_resultado" in st.session_state:
                _crawl_r: ResultadoCrawl = st.session_state["crawl_resultado"]
                _top_urls = [
                    p.url for p in _crawl_r.paginas
                    if p.status_code == 200
                ][:8]
                if _top_urls:
                    _urls_default_psi = "\n".join(_top_urls)

            psi_urls_input = st.text_area(
                "URLs a analizar (una por línea, máx 10)",
                value=_urls_default_psi,
                height=160,
                key="psi_urls",
            )
        with psi_col2:
            psi_strategy = st.radio("Dispositivo", ["mobile", "desktop"], index=0, key="psi_strategy")
            psi_api_key  = st.text_input("API Key PSI (opcional)", key="psi_api_key", type="password")

        with st.expander("¿Por qué obtengo error 429? ¿Cómo obtener una API key gratuita?", expanded=False):
            st.markdown("""
**Sin API key** la API de PageSpeed Insights tiene un límite de ~25 consultas/día compartido por IP.
Si ves error `429 Too Many Requests`, ya agotaste esa cuota.

**Solución: obtener una API key gratuita** (25 000 consultas/día):
1. Ve a [Google Cloud Console](https://console.cloud.google.com/) → **APIs y servicios** → **Biblioteca**
2. Busca **"PageSpeed Insights API"** y actívala
3. Ve a **APIs y servicios** → **Credenciales** → **Crear credencial** → **Clave de API**
4. Copia la clave y pégala en el campo **API Key PSI** de arriba
5. *(Recomendado)* Restringe la clave a la PageSpeed Insights API para seguridad
""")

        if st.button("Analizar Core Web Vitals", key="btn_psi"):
            psi_urls = [u.strip() for u in psi_urls_input.splitlines() if u.strip()][:10]
            if not psi_urls:
                st.warning("Ingresa al menos una URL.")
            else:
                psi_prog = st.progress(0, text="Analizando…")

                def psi_cb(url: str, n: int, total: int) -> None:
                    psi_prog.progress(n / total, text=f"[{n}/{total}] {url[:70]}")

                try:
                    resultados_psi = pagespeed_batch(
                        psi_urls,
                        strategy=psi_strategy,
                        api_key=psi_api_key,
                        callback=psi_cb,
                    )
                    psi_prog.empty()
                    st.session_state["psi_resultados"] = resultados_psi
                    ok_count      = sum(1 for r in resultados_psi if not r.error)
                    rate_limited  = sum(1 for r in resultados_psi if r.error and "429" in (r.error or ""))
                    if rate_limited:
                        st.warning(
                            f"Cuota agotada (429) — {ok_count} URL(s) analizadas, "
                            f"{rate_limited} bloqueadas. Usa una API key gratuita "
                            f"(ver instrucciones en el desplegable de arriba)."
                        )
                    else:
                        st.success(f"Análisis completado para {ok_count} URL(s).")
                except Exception as exc:
                    psi_prog.empty()
                    st.error(f"Error PageSpeed: {exc}")

        if "psi_resultados" not in st.session_state:
            return

        psi_res: list[PSIResultado] = st.session_state["psi_resultados"]

        # ── Tarjetas individuales ─────────────────────────────────────────────
        for r_psi in psi_res:
            slug = r_psi.url.replace(SITIO_BASE, "") or "/"
            with st.expander(slug, expanded=True):
                if r_psi.error:
                    if "429" in r_psi.error or "Cuota" in r_psi.error:
                        st.warning("Cuota agotada (429) — esta URL no pudo analizarse. Agrega una API key.")
                    else:
                        st.error(f"Error: {r_psi.error}")
                    continue

                sc_color = _score_color(r_psi.score_performance)
                st.markdown(
                    f'<div style="margin-bottom:1rem;">'
                    f'<span style="font-size:2.4rem;font-weight:800;color:{sc_color};'
                    f'font-family:Sora,sans-serif;">{r_psi.score_performance}</span>'
                    f'<span style="color:#94a3b8;font-size:0.8rem;margin-left:8px;">'
                    f'/ 100 — Performance ({r_psi.strategy})</span></div>',
                    unsafe_allow_html=True,
                )

                m1, m2, m3, m4, m5 = st.columns(5)
                m1.metric("LCP",  f"{r_psi.lcp_ms:,} ms",  help="Largest Contentful Paint — bueno: ≤2 500 ms")
                m2.metric("FCP",  f"{r_psi.fcp_ms:,} ms",  help="First Contentful Paint — bueno: ≤1 800 ms")
                m3.metric("TTFB", f"{r_psi.ttfb_ms:,} ms", help="Time to First Byte — bueno: ≤800 ms")
                m4.metric("TBT",  f"{r_psi.tbt_ms:,} ms",  help="Total Blocking Time — bueno: ≤200 ms")
                m5.metric("CLS",  f"{r_psi.cls:.3f}",       help="Cumulative Layout Shift — bueno: ≤0.1")

                if r_psi.oportunidades:
                    st.markdown("**Oportunidades de mejora:**")
                    for opp in r_psi.oportunidades:
                        st.markdown(f"- {opp}")

        # ── Tabla comparativa ─────────────────────────────────────────────────
        ok_psi = [r for r in psi_res if not r.error]
        if len(ok_psi) > 1:
            st.divider()
            st.subheader("Comparativa entre URLs")
            rows_psi = [
                {
                    "URL":        (r.url.replace(SITIO_BASE, "") or "/"),
                    "Score":      r.score_performance,
                    "LCP (ms)":   r.lcp_ms,
                    "FCP (ms)":   r.fcp_ms,
                    "TTFB (ms)":  r.ttfb_ms,
                    "TBT (ms)":   r.tbt_ms,
                    "CLS":        r.cls,
                }
                for r in ok_psi
            ]
            df_psi_comp = pd.DataFrame(rows_psi)
            st.dataframe(df_psi_comp, use_container_width=True, hide_index=True)

            buf_psi = io.BytesIO()
            df_psi_comp.to_excel(buf_psi, index=False, engine="openpyxl")
            st.download_button(
                "Exportar Core Web Vitals Excel",
                buf_psi.getvalue(),
                "core_web_vitals.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
