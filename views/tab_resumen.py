"""Vista: Resumen general del dashboard."""
import datetime

import pandas as pd
import streamlit as st

from views.cache import cargar_historial


def _ultima_entrada(historial: list, tipo: str) -> dict | None:
    for entrada in reversed(historial):
        if entrada.get("tipo") == tipo:
            return entrada
    return None


def _fmt_fecha(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        dt = datetime.datetime.fromisoformat(iso)
        return dt.strftime("%-d %b %Y, %H:%M")
    except Exception:
        return iso


def render() -> None:
    historial = cargar_historial()

    h_precios   = _ultima_entrada(historial, "precios")
    h_seo       = _ultima_entrada(historial, "seo")
    h_populares = _ultima_entrada(historial, "populares")

    # ── Header de marca ───────────────────────────────────────────────────────
    st.markdown("""
    <div style="
        background: linear-gradient(145deg, rgba(86,171,248,0.06) 0%, rgba(139,127,255,0.04) 100%);
        border: 1px solid rgba(86,171,248,0.14);
        border-radius: 20px;
        padding: 1.4rem 1.8rem 1.2rem;
        margin-bottom: 1.8rem;
        box-shadow: 0 4px 24px rgba(0,0,0,0.3), 0 0 40px rgba(86,171,248,0.06);">
      <h2 style="margin:0 0 0.3rem;font-family:'Sora',sans-serif;font-size:1.35rem;font-weight:800;
                 background:linear-gradient(135deg,#56abf8,#8b7fff);
                 -webkit-background-clip:text;-webkit-text-fill-color:transparent;
                 background-clip:text;letter-spacing:-0.025em;">
        Resumen General
      </h2>
      <p style="margin:0;font-size:0.82rem;color:#64748b;">
        Estado actual del mercado basado en los últimos análisis ejecutados.
      </p>
    </div>
    """, unsafe_allow_html=True)

    # ── Tarjetas de estado ────────────────────────────────────────────────────
    col_p, col_s, col_pop = st.columns(3)

    with col_p:
        m = h_precios.get("metricas", {}) if h_precios else {}
        st.metric("Productos monitoreados", m.get("total_productos", "—"))
        st.caption(f"Última actualización: {_fmt_fecha(h_precios.get('fecha') if h_precios else None)}")

    with col_s:
        m = h_seo.get("metricas", {}) if h_seo else {}
        score = m.get("score_promedio")
        st.metric(
            "Score SEO promedio",
            f"{score}/100" if score is not None else "—",
            delta=None,
        )
        st.caption(f"Última actualización: {_fmt_fecha(h_seo.get('fecha') if h_seo else None)}")

    with col_pop:
        m = h_populares.get("metricas", {}) if h_populares else {}
        st.metric("Productos en ranking maestro", m.get("total_ranking", "—"))
        st.caption(f"Última actualización: {_fmt_fecha(h_populares.get('fecha') if h_populares else None)}")

    st.divider()

    # ── Fila: Precios + Populares ─────────────────────────────────────────────
    col_izq, col_der = st.columns(2, gap="large")

    with col_izq:
        st.subheader("Posicionamiento de Precios")
        if h_precios:
            m = h_precios.get("metricas", {})
            _b  = m.get("pct_mas_barato", 0)
            _c  = m.get("pct_mas_caro", 0)
            _ig = m.get("pct_igual", 0)
            _ci, _cii, _ciii = st.columns(3)
            with _ci:
                st.metric("Más baratos", f"{_b:.1f}%", delta=None)
            with _cii:
                st.metric("Más caros", f"{_c:.1f}%", delta=None)
            with _ciii:
                st.metric("En línea", f"{_ig:.1f}%", delta=None)

            diffs = m.get("diff_promedio_por_competidor", {})
            if diffs:
                st.caption("Diferencia % promedio vs competidor")
                df_diffs = (
                    pd.DataFrame(
                        [{"Competidor": k, "Diferencia %": v} for k, v in diffs.items()]
                    )
                    .sort_values("Diferencia %", ascending=False)
                )
                st.dataframe(
                    df_diffs,
                    use_container_width=True,
                    hide_index=True,
                    height=min(250, 36 * len(df_diffs) + 38),
                )
        else:
            st.info("Ejecuta **Competencia → Comparativa de Precios** para ver datos.", icon="ℹ️")

    with col_der:
        st.subheader("Más Vendidos — Top Marcas")
        if h_populares:
            m = h_populares.get("metricas", {})
            top_marcas = m.get("top_marcas", [])
            pct_desc   = m.get("pct_con_descuento", None)

            if top_marcas:
                for i, marca in enumerate(top_marcas[:5], start=1):
                    st.markdown(
                        f'<div style="padding:0.45rem 0.9rem;margin:4px 0;border-radius:8px;'
                        f'background:rgba(86,171,248,0.05);border:1px solid rgba(86,171,248,0.1);'
                        f'display:flex;align-items:center;gap:0.7rem;">'
                        f'<span style="font-weight:800;color:#56abf8;font-size:0.8rem;'
                        f'font-family:Sora,sans-serif;width:18px;">#{i}</span>'
                        f'<span style="color:#eef2ff;font-size:0.875rem;">{marca}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
            if pct_desc is not None:
                st.caption(f"{pct_desc:.0f}% de bestsellers tienen descuento activo")
        else:
            st.info("Ejecuta **Competencia → Más Vendidos** para ver el ranking.", icon="ℹ️")

    st.divider()

    # ── SEO snapshot ─────────────────────────────────────────────────────────
    st.subheader("Estado SEO")
    if h_seo:
        m = h_seo.get("metricas", {})
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("Páginas analizadas", m.get("paginas_analizadas", "—"))
        with c2:
            st.metric("Score promedio", f"{m.get('score_promedio', '—')}/100")
        with c3:
            criticos = m.get("paginas_con_criticos", 0)
            st.metric(
                "Con issues críticos",
                criticos,
                delta=f"-{criticos}" if criticos > 0 else None,
                delta_color="inverse",
            )
        with c4:
            vel = m.get("velocidad_promedio_ms")
            st.metric(
                "Velocidad promedio",
                f"{vel} ms" if vel is not None else "—",
            )
    else:
        st.info("Ejecuta **SEO** para ver el estado técnico del sitio.", icon="ℹ️")

    st.divider()

    # ── Top comparativas en vivo (si hay caché cargada) ───────────────────────
    df_comp = st.session_state.get("df_comp")
    if df_comp is not None and not df_comp.empty:
        st.subheader("Comparativas con mayor brecha de precio")
        vent_cols  = [c for c in df_comp.columns if c.startswith("Ventaja_")]
        diff_cols  = [c for c in df_comp.columns if c.startswith("Diferencia_%_")]
        if diff_cols and "Producto" in df_comp.columns:
            df_top = (
                df_comp[["Producto", "Marca"] + diff_cols]
                .copy()
                .assign(_max_diff=lambda d: d[diff_cols].apply(pd.to_numeric, errors="coerce").abs().max(axis=1))
                .sort_values("_max_diff", ascending=False)
                .drop(columns=["_max_diff"])
                .head(8)
            )
            st.dataframe(df_top, use_container_width=True, hide_index=True, height=320)
    elif df_comp is None:
        pass  # ya se informa arriba

    # ── Ranking maestro en vivo ───────────────────────────────────────────────
    df_maestra = st.session_state.get("df_maestra")
    if df_maestra is not None and not df_maestra.empty:
        st.subheader("Top 10 — Ranking Maestro de Populares")
        st.dataframe(
            df_maestra.head(10),
            use_container_width=True,
            hide_index=True,
            height=380,
        )

    st.divider()

    # ── Backlinks & Rank Tracker ──────────────────────────────────────────────
    st.subheader("Backlinks & Rank Tracker")
    col_bl, col_rt = st.columns(2, gap="large")

    with col_bl:
        bl_summary = st.session_state.get("bl_summary")
        bl_target  = st.session_state.get("bl_target", "")
        if bl_summary:
            st.caption(f"Dominio analizado: **{bl_target}**")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Rank", bl_summary.get("rank", "—"))
            m2.metric("Backlinks", f"{bl_summary.get('backlinks', 0):,}")
            m3.metric("Ref. Domains", f"{bl_summary.get('referring_domains', 0):,}")
            spam = bl_summary.get("backlinks_spam_score") or bl_summary.get("spam_score")
            spam_str = f"{spam:.0f}%" if spam is not None else "—"
            m4.metric("Spam Score", spam_str)
            dofollow = bl_summary.get("dofollow_backlinks", 0)
            broken   = bl_summary.get("broken_backlinks", 0)
            st.caption(f"DoFollow: **{dofollow:,}** · Rotos: **{broken:,}**")
        else:
            st.info("Ejecuta **SEO → Backlinks** para ver el perfil de enlaces.", icon="ℹ️")

    with col_rt:
        # Intentar leer historial de rank tracker
        try:
            from scrapers.position_tracker import get_latest_positions, _load_store
            rt_store = _load_store()
        except Exception:
            rt_store = {}

        rt_domain = st.session_state.get("rt_domain", "")
        if not rt_domain and rt_store:
            rt_domain = next(iter(rt_store))

        df_rt = None
        if rt_domain:
            try:
                df_rt = get_latest_positions(rt_domain)
            except Exception:
                df_rt = None

        if df_rt is not None and not df_rt.empty:
            st.caption(f"Dominio rastreado: **{rt_domain}**")
            total_kws = len(df_rt)
            top3  = int((df_rt["posición"] <= 3).sum())
            top10 = int((df_rt["posición"] <= 10).sum())
            nf    = int(df_rt["posición"].isna().sum())
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Keywords", total_kws)
            r2.metric("Top 3", top3)
            r3.metric("Top 10", top10)
            r4.metric("Sin ranking", nf)
            if "fecha" in df_rt.columns and not df_rt["fecha"].isna().all():
                st.caption(f"Último chequeo: **{df_rt['fecha'].iloc[0]}**")
        else:
            st.info("Ejecuta **SEO → Rank Tracker** para ver posiciones.", icon="ℹ️")

    st.divider()

    # ── Ads & Social ──────────────────────────────────────────────────────────
    st.subheader("Ads & Social")
    col_meta, col_gads, col_tt = st.columns(3, gap="large")

    with col_meta:
        st.markdown("**Meta (Facebook · Instagram)**")
        fb_info    = st.session_state.get("social_fb_info")
        ig_profile = st.session_state.get("social_ig_profile")
        ads_df     = st.session_state.get("social_ads_df")

        if fb_info:
            fans = fb_info.get("fan_count") or fb_info.get("followers_count")
            st.metric("Seguidores FB", f"{fans:,}" if fans else "—")
        if ig_profile:
            followers = ig_profile.get("followers_count")
            media_cnt = ig_profile.get("media_count")
            st.metric("Seguidores IG", f"{followers:,}" if followers else "—")
            if media_cnt:
                st.caption(f"{media_cnt} publicaciones")
        if ads_df is not None and not ads_df.empty:
            spend_col = next((c for c in ads_df.columns if "spend" in c.lower()), None)
            click_col = next((c for c in ads_df.columns if "click" in c.lower()), None)
            if spend_col:
                st.metric("Inversión total", f"${pd.to_numeric(ads_df[spend_col], errors='coerce').sum():,.2f}")
            if click_col:
                st.metric("Clics totales", f"{int(pd.to_numeric(ads_df[click_col], errors='coerce').sum()):,}")
        if not fb_info and not ig_profile and (ads_df is None or ads_df.empty):
            st.info("Ejecuta **Ads & Social → Meta** para ver datos.", icon="ℹ️")

    with col_gads:
        st.markdown("**Google Ads**")
        gads_info     = st.session_state.get("gads_account_info")
        gads_daily    = st.session_state.get("gads_daily_df")
        gads_campaigns = st.session_state.get("gads_campaigns_df")

        if gads_info:
            st.caption(f"Cuenta: **{gads_info.get('descriptive_name', gads_info.get('id','—'))}**")
        if gads_daily is not None and not gads_daily.empty:
            spend_col = next((c for c in gads_daily.columns if "cost" in c.lower() or "spend" in c.lower()), None)
            click_col = next((c for c in gads_daily.columns if "click" in c.lower()), None)
            imp_col   = next((c for c in gads_daily.columns if "impres" in c.lower()), None)
            if spend_col:
                st.metric("Coste acumulado", f"${pd.to_numeric(gads_daily[spend_col], errors='coerce').sum():,.2f}")
            if click_col:
                st.metric("Clics", f"{int(pd.to_numeric(gads_daily[click_col], errors='coerce').sum()):,}")
            if imp_col:
                st.metric("Impresiones", f"{int(pd.to_numeric(gads_daily[imp_col], errors='coerce').sum()):,}")
        elif gads_campaigns is not None and not gads_campaigns.empty:
            st.metric("Campañas activas", len(gads_campaigns))
        else:
            st.info("Ejecuta **Ads & Social → Google Ads** para ver datos.", icon="ℹ️")

    with col_tt:
        st.markdown("**TikTok**")
        tt_profile = st.session_state.get("tt_profile")
        tt_daily   = st.session_state.get("tt_daily_df")
        tt_camp    = st.session_state.get("tt_campanas_df")
        tt_videos  = st.session_state.get("tt_videos_df")

        if tt_profile:
            followers = tt_profile.get("follower_count")
            likes     = tt_profile.get("likes_count") or tt_profile.get("total_favorited")
            st.metric("Seguidores", f"{followers:,}" if followers else "—")
            if likes:
                st.metric("Likes totales", f"{likes:,}")
        if tt_videos is not None and not tt_videos.empty:
            view_col = next((c for c in tt_videos.columns if "view" in c.lower()), None)
            if view_col:
                total_views = pd.to_numeric(tt_videos[view_col], errors="coerce").sum()
                st.metric("Views totales (orgánico)", f"{int(total_views):,}")
        if tt_daily is not None and not tt_daily.empty:
            spend_col = next((c for c in tt_daily.columns if "spend" in c.lower() or "cost" in c.lower()), None)
            if spend_col:
                st.metric("Inversión TikTok Ads", f"${pd.to_numeric(tt_daily[spend_col], errors='coerce').sum():,.2f}")
        elif tt_camp is not None and not tt_camp.empty:
            st.metric("Campañas TikTok", len(tt_camp))

        if not tt_profile and (tt_daily is None or tt_daily.empty) and (tt_videos is None or tt_videos.empty):
            st.info("Ejecuta **Ads & Social → TikTok** para ver datos.", icon="ℹ️")
