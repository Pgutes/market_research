"""Vista: Keywords — Volúmenes, Ideas y Keyword Gap."""
import io

import pandas as pd
import streamlit as st

from scrapers.keyword_tool import (
    dfs_keyword_ideas,
    dfs_keyword_volumes,
    keyword_gap,
)


# ─── Países disponibles para DataForSEO ──────────────────────────────────────
_PAISES = {
    "Chile":     2152,
    "Argentina": 2032,
    "México":    2484,
    "España":    2724,
    "USA":       2840,
    "Colombia":  2170,
    "Perú":      2604,
}


def render() -> None:
    st.header("Keywords — Volúmenes & Gap")
    st.caption(
        "Analiza el volumen real de búsquedas de tus keywords via DataForSEO, "
        "genera ideas de keywords relacionadas y detecta oportunidades que "
        "la competencia explota pero tú no tienes."
    )

    # ── Credenciales en sidebar ───────────────────────────────────────────────
    with st.sidebar:
        st.markdown(
            '<p class="fd-nav-label" style="margin-top:1rem;">DataForSEO</p>',
            unsafe_allow_html=True,
        )
        dfs_login    = st.text_input("Login (email)", key="dfs_login",    placeholder="tu@email.com")
        dfs_password = st.text_input("API Password",  key="dfs_password", type="password")
        pais_sel     = st.selectbox("País", list(_PAISES.keys()), key="dfs_pais")
        location_code = _PAISES[pais_sel]

    tiene_creds = bool(dfs_login and dfs_password)
    if not tiene_creds:
        st.info(
            "Configura tus credenciales de **DataForSEO** en el sidebar para usar "
            "Volúmenes e Ideas. El **Keyword Gap** funciona sin credenciales.",
            icon="ℹ️",
        )

    subtab_vol, subtab_ideas, subtab_gap = st.tabs([
        "Volúmenes de Keywords",
        "Ideas de Keywords",
        "Keyword Gap vs Competidores",
    ])

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 1 — Volúmenes
    # ══════════════════════════════════════════════════════════════════════════
    with subtab_vol:
        st.subheader("Volúmenes de búsqueda mensuales")
        st.caption(
            "Consulta el volumen mensual, dificultad y CPC de hasta 1 000 keywords "
            "directamente desde Google Ads via DataForSEO."
        )

        kw_input = st.text_area(
            "Keywords (una por línea)",
            height=200,
            placeholder="perfume mujer\nperfume árabe chile\ncolonia barata hombre",
            key="vol_kw_input",
        )

        df_gsc = st.session_state.get("gsc_df")
        if df_gsc is not None and not df_gsc.empty and "query" in df_gsc.columns:
            if st.checkbox("Cargar top 200 queries desde GSC", key="vol_from_gsc"):
                top_gsc = (
                    df_gsc.sort_values("impressions", ascending=False)["query"]
                    .drop_duplicates().head(200).tolist()
                )
                kw_input = "\n".join(top_gsc)
                st.caption(f"{len(top_gsc)} queries cargadas desde GSC.")

        if st.button("Consultar volúmenes", key="btn_vol", disabled=not tiene_creds):
            kws = [k.strip() for k in kw_input.splitlines() if k.strip()]
            if not kws:
                st.warning("Ingresa al menos una keyword.")
            else:
                with st.spinner(f"Consultando {len(kws)} keywords en DataForSEO…"):
                    try:
                        df_vol = dfs_keyword_volumes(
                            kws, dfs_login, dfs_password, location_code
                        )
                        st.session_state["df_vol"] = df_vol
                        st.success(f"{len(df_vol)} keywords procesadas.")
                    except Exception as exc:
                        st.error(f"Error DataForSEO: {exc}")

        if "df_vol" in st.session_state and not st.session_state["df_vol"].empty:
            df_v = st.session_state["df_vol"]

            c1, c2, c3 = st.columns(3)
            c1.metric("Total keywords", f"{len(df_v):,}")
            c2.metric("Volumen total / mes", f"{df_v['Volumen Mensual'].sum():,}")
            c3.metric("CPC promedio (USD)", f"${df_v['CPC (USD)'].mean():.2f}")

            st.divider()

            # Filtros
            fc1, fc2 = st.columns(2)
            min_vol = fc1.number_input("Volumen mínimo", 0, 1_000_000, 0, 100, key="vol_min")
            max_dif = fc2.slider("Dificultad máxima", 0, 100, 100, key="vol_max_dif")
            df_show = df_v[
                (df_v["Volumen Mensual"] >= min_vol) &
                (df_v["Dificultad"] <= max_dif)
            ]
            st.caption(f"Mostrando {len(df_show)} de {len(df_v)} keywords")
            st.dataframe(df_show, use_container_width=True, hide_index=True, height=480)

            buf = io.BytesIO()
            df_show.to_excel(buf, index=False, engine="openpyxl")
            st.download_button(
                "Exportar Excel",
                buf.getvalue(),
                "keyword_volumes.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 2 — Ideas
    # ══════════════════════════════════════════════════════════════════════════
    with subtab_ideas:
        st.subheader("Ideas de Keywords")
        st.caption(
            "A partir de keywords semilla, DataForSEO sugiere cientos de keywords "
            "relacionadas con volumen mensual y dificultad."
        )

        seeds_input = st.text_area(
            "Keywords semilla (una por línea, máx 20)",
            height=150,
            placeholder="perfume\nfragancia mujer\nperfume árabe",
            key="ideas_seeds",
        )
        ideas_limit = st.slider("Máximo de ideas a solicitar", 50, 500, 200, 50, key="ideas_limit")

        if st.button("Generar ideas", key="btn_ideas", disabled=not tiene_creds):
            seeds = [k.strip() for k in seeds_input.splitlines() if k.strip()][:20]
            if not seeds:
                st.warning("Ingresa al menos una keyword semilla.")
            else:
                with st.spinner("Generando ideas de keywords…"):
                    try:
                        df_ideas = dfs_keyword_ideas(
                            seeds, dfs_login, dfs_password,
                            location_code, limit=ideas_limit,
                        )
                        st.session_state["df_ideas"] = df_ideas
                        st.success(f"{len(df_ideas)} ideas encontradas.")
                    except Exception as exc:
                        st.error(f"Error DataForSEO: {exc}")

        if "df_ideas" in st.session_state and not st.session_state["df_ideas"].empty:
            df_id = st.session_state["df_ideas"]

            fi1, fi2 = st.columns(2)
            min_vol_i = fi1.number_input("Volumen mínimo", 0, 500_000, 0, 100, key="ideas_min_vol")
            max_dif_i = fi2.slider("Dificultad máxima", 0, 100, 100, key="ideas_max_dif")
            df_show_i = df_id[
                (df_id["Volumen Mensual"] >= min_vol_i) &
                (df_id["Dificultad"] <= max_dif_i)
            ]
            st.caption(f"Mostrando {len(df_show_i)} de {len(df_id)} ideas")
            st.dataframe(df_show_i, use_container_width=True, hide_index=True, height=480)

            buf2 = io.BytesIO()
            df_show_i.to_excel(buf2, index=False, engine="openpyxl")
            st.download_button(
                "Exportar Ideas Excel",
                buf2.getvalue(),
                "keyword_ideas.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 3 — Keyword Gap
    # ══════════════════════════════════════════════════════════════════════════
    with subtab_gap:
        st.subheader("Keyword Gap — ¿Qué usan los competidores que tú no tienes?")
        st.caption(
            "Extrae keywords de las URLs de la competencia (título, meta description, "
            "H1-H3) y las cruza contra tus queries para encontrar oportunidades perdidas. "
            "No requiere API — funciona con scraping directo."
        )

        # Cargar URLs por defecto desde shared_config si está disponible
        _urls_default = ""
        try:
            from scrapers.market_scraper import TIENDAS, MI_TIENDA
            _urls_default = "\n".join(
                f"{n} | {url}"
                for n, (url, _plat, _sp) in TIENDAS.items()
                if n != MI_TIENDA
            )
        except Exception:
            pass

        comp_texto = st.text_area(
            "URLs a analizar — formato: `Nombre | URL` (una por línea)",
            value=_urls_default,
            height=180,
            key="gap_urls",
        )

        mis_kws_texto = st.text_area(
            "Mis keywords actuales (una por línea)",
            height=140,
            placeholder="perfume mujer\nperfume hombre\nfragancia árabe…",
            key="gap_mis_kws",
        )

        df_gsc2 = st.session_state.get("gsc_df")
        if df_gsc2 is not None and not df_gsc2.empty and "query" in df_gsc2.columns:
            if st.checkbox("Cargar mis keywords desde GSC", key="gap_from_gsc"):
                mis_kws_texto = "\n".join(df_gsc2["query"].drop_duplicates().tolist())
                st.caption(f"{df_gsc2['query'].nunique()} queries cargadas desde GSC.")

        if st.button("Analizar Keyword Gap", key="btn_gap"):
            urls_comp: dict[str, str] = {}
            for linea in comp_texto.splitlines():
                if "|" in linea:
                    parts = [p.strip() for p in linea.split("|", 1)]
                    if len(parts) == 2 and parts[1].startswith("http"):
                        urls_comp[parts[0]] = parts[1]

            mis_kws = {k.strip().lower() for k in mis_kws_texto.splitlines() if k.strip()}

            if not urls_comp:
                st.warning("Agrega al menos una URL de competidor (formato `Nombre | URL`).")
            else:
                progress_gap = st.progress(0, text="Iniciando…")

                def cb_gap(nombre: str, n: int, total: int) -> None:
                    progress_gap.progress(n / total, text=f"[{n}/{total}] {nombre}")

                try:
                    df_gap = keyword_gap(urls_comp, mis_kws, callback=cb_gap)
                    progress_gap.empty()
                    st.session_state["df_gap"] = df_gap
                    if df_gap.empty:
                        st.success("No se detectaron brechas significativas.")
                    else:
                        st.success(
                            f"{len(df_gap)} keywords detectadas que la competencia usa y tú no apareces."
                        )
                except Exception as exc:
                    progress_gap.empty()
                    st.error(f"Error al analizar gap: {exc}")

        if "df_gap" in st.session_state and not st.session_state["df_gap"].empty:
            df_g = st.session_state["df_gap"]

            g1, g2 = st.columns(2)
            g1.metric("Oportunidades detectadas", len(df_g))
            g2.metric("En ≥ 2 competidores", len(df_g[df_g["N Fuentes"] >= 2]))

            max_fuentes = int(df_g["N Fuentes"].max())
            min_fuentes = st.slider(
                "Mostrar solo keywords presentes en al menos N competidores",
                1, max(max_fuentes, 1), 1, key="gap_min_fuentes",
            )
            df_show_g = df_g[df_g["N Fuentes"] >= min_fuentes]
            st.caption(f"Mostrando {len(df_show_g)} keywords")
            st.dataframe(df_show_g, use_container_width=True, hide_index=True, height=480)

            # Enriquecer con volúmenes si hay creds
            if tiene_creds:
                if st.button("Enriquecer con volúmenes DataForSEO", key="btn_gap_enrich"):
                    top_kws = df_g["Keyword"].head(500).tolist()
                    with st.spinner("Consultando volúmenes para keywords del gap…"):
                        try:
                            df_vols = dfs_keyword_volumes(
                                top_kws, dfs_login, dfs_password, location_code
                            )
                            if not df_vols.empty:
                                df_enr = df_g.merge(
                                    df_vols[["Keyword", "Volumen Mensual", "Dificultad", "CPC (USD)"]],
                                    on="Keyword",
                                    how="left",
                                ).sort_values(
                                    ["N Fuentes", "Volumen Mensual"],
                                    ascending=[False, False],
                                )
                                st.session_state["df_gap"] = df_enr
                                st.rerun()
                        except Exception as exc:
                            st.error(f"Error DataForSEO: {exc}")

            buf3 = io.BytesIO()
            df_g.to_excel(buf3, index=False, engine="openpyxl")
            st.download_button(
                "Exportar Gap Excel",
                buf3.getvalue(),
                "keyword_gap.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
