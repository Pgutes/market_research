"""Vista: TikTok — Contenido orgánico (Content API v2) + Anuncios (Marketing API v1.3).

Cómo obtener las credenciales:
──────────────────────────────────────────────────────────────────────────────
ANUNCIOS (Marketing API):
  1. Ir a ads.tiktok.com → Activos → Aplicaciones Business → Crear app
  2. Copiar App ID (advertiser_id) y Access Token generado
  3. El Advertiser ID está en la esquina superior derecha de Ads Manager

CONTENIDO ORGÁNICO (Content API v2):
  1. Ir a developers.tiktok.com → Crear app → habilitar "Login Kit" + "Content Posting API"
  2. Scopes necesarios: user.info.basic, video.list
  3. Generar Access Token via OAuth flow (Login Kit)
     Ver: https://developers.tiktok.com/doc/login-kit-web
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from scrapers.tiktok_api import (
    TikTokError,
    get_advertiser_info,
    get_campaign_performance,
    get_adgroup_performance,
    get_daily_performance,
    get_user_info,
    get_user_videos,
)

_SS = "tt_"


def _ss(key: str):
    return st.session_state.get(f"{_SS}{key}")


def _set(key: str, val):
    st.session_state[f"{_SS}{key}"] = val


# ─── Helpers de formato ───────────────────────────────────────────────────────

def _fmt(n, prefix: str = "", suffix: str = "") -> str:
    try:
        n = float(n)
        if n >= 1_000_000:
            return f"{prefix}{n/1_000_000:.1f}M{suffix}"
        if n >= 1_000:
            return f"{prefix}{n/1_000:.1f}K{suffix}"
        return f"{prefix}{n:,.2f}{suffix}" if (n % 1 != 0) else f"{prefix}{n:,.0f}{suffix}"
    except (TypeError, ValueError):
        return "—"


def _kpi(label: str, value: str) -> str:
    return f"""
    <div class="fd-kpi-card">
      <div class="fd-kpi-label">{label}</div>
      <div class="fd-kpi-value">{value}</div>
    </div>"""


def _section(title: str, sub: str = "") -> None:
    sub_html = f'<p style="color:var(--fd-muted);margin:0 0 1rem;font-size:.875rem">{sub}</p>' if sub else ""
    st.markdown(
        f'<h3 style="color:var(--fd-text);margin:1.5rem 0 .25rem;font-size:1.1rem;font-weight:700">'
        f'{title}</h3>{sub_html}',
        unsafe_allow_html=True,
    )


# ─── Sidebar de credenciales ──────────────────────────────────────────────────

def _render_sidebar() -> tuple[str, str, str, date, date]:
    """Renderiza inputs de credenciales en el sidebar. Devuelve (mkt_token, adv_id, content_token, since, until)."""
    with st.sidebar:
        st.markdown("---")
        st.markdown('<p class="fd-nav-label">TikTok API</p>', unsafe_allow_html=True)

        st.markdown(
            '<span style="color:var(--fd-muted);font-size:.75rem">Anuncios (Marketing API)</span>',
            unsafe_allow_html=True,
        )
        mkt_token = st.text_input(
            "Access Token (Ads)",
            value=_ss("mkt_token") or "",
            type="password",
            placeholder="ads.tiktok.com → Apps → Access Token",
            key="tt_mkt_token",
        )
        advertiser_id = st.text_input(
            "Advertiser ID",
            value=_ss("advertiser_id") or "",
            placeholder="1234567890123456789",
            help="Esquina superior derecha de TikTok Ads Manager.",
            key="tt_advertiser_id",
        )

        st.markdown(
            '<span style="color:var(--fd-muted);font-size:.75rem;margin-top:.75rem;display:block">Contenido orgánico (Content API)</span>',
            unsafe_allow_html=True,
        )
        content_token = st.text_input(
            "Access Token (Orgánico)",
            value=_ss("content_token") or "",
            type="password",
            placeholder="developers.tiktok.com → OAuth Token",
            help="Token generado via Login Kit con scopes: user.info.basic, video.list",
            key="tt_content_token",
        )

        st.markdown('<p class="fd-nav-label" style="margin-top:1rem">Período</p>', unsafe_allow_html=True)
        hoy = date.today()
        preset = st.selectbox(
            "Rango rápido",
            ["Últimos 7 días", "Últimos 28 días", "Últimos 90 días", "Personalizado"],
            index=1,
            key="tt_date_preset",
            label_visibility="collapsed",
        )
        if preset == "Últimos 7 días":
            since, until = hoy - timedelta(days=7), hoy - timedelta(days=1)
        elif preset == "Últimos 28 días":
            since, until = hoy - timedelta(days=28), hoy - timedelta(days=1)
        elif preset == "Últimos 90 días":
            since, until = hoy - timedelta(days=90), hoy - timedelta(days=1)
        else:
            col_a, col_b = st.columns(2)
            since = col_a.date_input("Desde", value=hoy - timedelta(days=28), key="tt_since")
            until = col_b.date_input("Hasta", value=hoy - timedelta(days=1), key="tt_until")

    for key, val in [("mkt_token", mkt_token), ("advertiser_id", advertiser_id), ("content_token", content_token)]:
        if val:
            _set(key, val)

    since_val: date = st.session_state.get("tt_since") or (hoy - timedelta(days=28))
    until_val: date = st.session_state.get("tt_until") or (hoy - timedelta(days=1))

    return (
        _ss("mkt_token") or "",
        _ss("advertiser_id") or "",
        _ss("content_token") or "",
        since_val,
        until_val,
    )


# ─── Sub-tab: Contenido orgánico ──────────────────────────────────────────────

def _tab_organico(content_token: str) -> None:
    if not content_token:
        st.info("Introduce el **Access Token (Orgánico)** en el panel lateral para ver métricas de contenido.", icon="ℹ️")
        with st.expander("¿Cómo obtener el token de contenido?"):
            st.markdown("""
1. Ve a **[developers.tiktok.com](https://developers.tiktok.com)** y crea una App.
2. En la App activa los productos: **Login Kit** + **Content Posting API**.
3. Añade los scopes: `user.info.basic`, `video.list`.
4. Usa el flujo OAuth para obtener el Access Token:
   - Autorización: `https://www.tiktok.com/v2/auth/authorize/`
   - Intercambio de código: `https://open.tiktokapis.com/v2/oauth/token/`
5. O bien usa el **Sandbox** de developers.tiktok.com para obtener un token de prueba.
""")
        return

    if st.button("Cargar perfil y videos", key="btn_tt_content", type="primary"):
        with st.spinner("Conectando con TikTok Content API…"):
            try:
                profile = get_user_info(content_token)
                df_videos = get_user_videos(content_token, max_videos=50)
                _set("profile", profile)
                _set("videos_df", df_videos)
            except TikTokError as e:
                st.error(f"Error de API: {e}")
                return

    profile: dict = _ss("profile") or {}
    df_videos: pd.DataFrame = _ss("videos_df")

    if profile:
        handle = profile.get("display_name", "—")
        _section(f'@{handle}', profile.get("bio_description", ""))

        followers = profile.get("follower_count", 0)
        following = profile.get("following_count", 0)
        likes = profile.get("likes_count", 0)
        videos_count = profile.get("video_count", 0)
        verified = "✓ Verificado" if profile.get("is_verified") else ""

        cols = st.columns(4)
        for col, (lbl, val) in zip(cols, [
            ("Seguidores", _fmt(followers)),
            ("Siguiendo", _fmt(following)),
            ("Me gusta totales", _fmt(likes)),
            ("Videos publicados", _fmt(videos_count)),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        if verified:
            st.markdown(
                f'<span style="color:var(--fd-primary);font-size:.8rem;font-weight:600">{verified}</span>',
                unsafe_allow_html=True,
            )

    if df_videos is not None and not df_videos.empty:
        st.markdown("---")
        _section("Top videos por vistas", f"{len(df_videos)} videos más recientes")

        # KPIs agregados
        total_views = int(df_videos["vistas"].sum())
        total_likes = int(df_videos["likes"].sum())
        total_comments = int(df_videos["comentarios"].sum())
        total_shares = int(df_videos["compartidos"].sum())
        followers = (profile or {}).get("follower_count", 0)

        cols = st.columns(4)
        for col, (lbl, val) in zip(cols, [
            ("Vistas totales", _fmt(total_views)),
            ("Likes totales", _fmt(total_likes)),
            ("Comentarios", _fmt(total_comments)),
            ("Compartidos", _fmt(total_shares)),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        # Engagement rate por video
        if followers > 0:
            df_videos["eng_rate_%"] = (
                (df_videos["likes"] + df_videos["comentarios"] + df_videos["compartidos"])
                / followers * 100
            ).round(2)

        # Tabla
        show_cols = ["fecha", "título", "duración_s", "vistas", "likes", "comentarios", "compartidos"] + (
            ["eng_rate_%"] if "eng_rate_%" in df_videos.columns else []
        )
        st.dataframe(df_videos[show_cols], use_container_width=True, hide_index=True)

        # Gráfica vistas top 10
        _section("Vistas por video (top 10)")
        df_chart = df_videos.head(10)[["título", "vistas"]].set_index("título")
        st.bar_chart(df_chart, use_container_width=True)


# ─── Sub-tab: Anuncios ────────────────────────────────────────────────────────

def _tab_ads_resumen(mkt_token: str, advertiser_id: str, since: date, until: date) -> None:
    if not mkt_token or not advertiser_id:
        st.info("Introduce el **Access Token (Ads)** y el **Advertiser ID** en el panel lateral.", icon="ℹ️")
        with st.expander("¿Cómo obtener las credenciales de TikTok Ads?"):
            st.markdown("""
1. Ve a **[ads.tiktok.com](https://ads.tiktok.com)** e inicia sesión.
2. Ve a **Activos → Aplicaciones Business → Crear aplicación**.
3. Selecciona el tipo **Marketing API**.
4. Genera el Access Token dentro de la app.
5. El **Advertiser ID** está en la esquina superior derecha de Ads Manager (número de 19 dígitos).
""")
        return

    if st.button("Cargar resumen de anuncios", key="btn_tt_ads", type="primary"):
        with st.spinner("Conectando con TikTok Marketing API…"):
            try:
                info = get_advertiser_info(advertiser_id, mkt_token)
                df_daily = get_daily_performance(advertiser_id, mkt_token, since, until)
                _set("adv_info", info)
                _set("daily_df", df_daily)
            except TikTokError as e:
                st.error(f"Error de API: {e}")
                return

    info: dict = _ss("adv_info") or {}
    df_daily: pd.DataFrame = _ss("daily_df")

    if info:
        name = info.get("advertiser_name", f"Cuenta {advertiser_id}")
        currency = info.get("currency", "")
        _section(name, f"Moneda: {currency}" if currency else "")

    if df_daily is not None and not df_daily.empty:
        total_spend = df_daily["gasto"].sum()
        total_imp = int(df_daily["impresiones"].sum())
        total_clicks = int(df_daily["clics"].sum())
        total_conv = df_daily["conversiones"].sum()
        avg_ctr = (total_clicks / total_imp * 100) if total_imp > 0 else 0
        avg_cpc = (total_spend / total_clicks) if total_clicks > 0 else 0
        total_plays = int(df_daily["video_plays"].sum())
        total_watch6 = int(df_daily["watch_6s"].sum())
        vtr_6s = (total_watch6 / total_plays * 100) if total_plays > 0 else 0

        # KPIs de performance
        cols = st.columns(4)
        for col, (lbl, val) in zip(cols, [
            ("Gasto total", f"${total_spend:,.2f}"),
            ("Impresiones", _fmt(total_imp)),
            ("Clics", _fmt(total_clicks)),
            ("CTR promedio", f"{avg_ctr:.2f}%"),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        # KPIs de video
        cols2 = st.columns(4)
        for col, (lbl, val) in zip(cols2, [
            ("CPC promedio", f"${avg_cpc:.2f}"),
            ("Conversiones", _fmt(total_conv)),
            ("Video plays", _fmt(total_plays)),
            ("VTR 6s", f"{vtr_6s:.1f}%"),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        st.markdown("---")
        _section("Evolución diaria")

        chart_spend, chart_video, chart_clicks = st.tabs(["Gasto", "Métricas de video", "Clics & CTR"])

        with chart_spend:
            st.line_chart(df_daily.set_index("fecha")[["gasto"]], use_container_width=True)

        with chart_video:
            video_cols = [c for c in ["video_plays", "watch_2s", "watch_6s", "view_100%"] if c in df_daily.columns]
            if video_cols:
                st.line_chart(df_daily.set_index("fecha")[video_cols], use_container_width=True)

        with chart_clicks:
            st.line_chart(df_daily.set_index("fecha")[["clics", "ctr_%"]], use_container_width=True)

        with st.expander("Ver datos diarios completos"):
            st.dataframe(df_daily, use_container_width=True, hide_index=True)

    elif not info:
        st.info("Presiona **Cargar resumen de anuncios** para ver las métricas.", icon="ℹ️")


def _tab_ads_campanas(mkt_token: str, advertiser_id: str, since: date, until: date) -> None:
    if not mkt_token or not advertiser_id:
        st.info("Configura las credenciales en el panel lateral.", icon="ℹ️")
        return

    col1, col2 = st.columns(2)
    nivel = col1.radio(
        "Nivel",
        ["Campañas", "Grupos de anuncios"],
        horizontal=True,
        key="tt_ads_nivel",
    )

    if st.button("Cargar datos", key="btn_tt_campanas", type="primary"):
        with st.spinner(f"Cargando {nivel.lower()}…"):
            try:
                if nivel == "Campañas":
                    df = get_campaign_performance(advertiser_id, mkt_token, since, until)
                else:
                    df = get_adgroup_performance(advertiser_id, mkt_token, since, until)
                _set("campanas_df", df)
                _set("campanas_nivel", nivel)
            except TikTokError as e:
                st.error(f"Error de API: {e}")
                return

    df: pd.DataFrame = _ss("campanas_df")
    nivel_actual = _ss("campanas_nivel") or nivel

    if df is None or df.empty:
        st.info(f"Presiona **Cargar datos** para ver las {nivel.lower()}.", icon="ℹ️")
        return

    _section(f"Rendimiento por {nivel_actual.lower()[:-1]}", f"{len(df)} registros")

    # KPIs resumen
    total_spend = df["gasto"].sum()
    total_imp = int(df["impresiones"].sum())
    total_plays = int(df["video_plays"].sum())

    cols = st.columns(3)
    cols[0].markdown(_kpi("Gasto total", f"${total_spend:,.2f}"), unsafe_allow_html=True)
    cols[1].markdown(_kpi("Impresiones", _fmt(total_imp)), unsafe_allow_html=True)
    cols[2].markdown(_kpi("Video plays", _fmt(total_plays)), unsafe_allow_html=True)

    st.markdown("---")
    st.dataframe(df, use_container_width=True, hide_index=True)

    # Gráfica top 15 por gasto
    if len(df) > 0:
        _section(f"Gasto por {nivel_actual.lower()[:-1]} (top 15)")
        df_bar = df.nlargest(15, "gasto")[["nombre", "gasto"]].set_index("nombre")
        st.bar_chart(df_bar, use_container_width=True)

    # VTR chart (video engagement)
    vtr_cols = [c for c in ["watch_2s", "watch_6s", "view_100%"] if c in df.columns]
    if vtr_cols and df["video_plays"].sum() > 0:
        _section("Video completion por campaña (top 10)")
        df_vtr = df.nlargest(10, "video_plays")[["nombre"] + vtr_cols].set_index("nombre")
        st.bar_chart(df_vtr, use_container_width=True)


# ─── Render principal ─────────────────────────────────────────────────────────

def render() -> None:
    mkt_token, advertiser_id, content_token, since, until = _render_sidebar()

    st.markdown(
        '<h2 style="color:var(--fd-text);margin-bottom:.25rem;font-size:1.4rem;font-weight:800">'
        'TikTok Analytics</h2>'
        '<p style="color:var(--fd-muted);margin-bottom:1.5rem;font-size:.9rem">'
        'Contenido orgánico · Anuncios · Métricas de video</p>',
        unsafe_allow_html=True,
    )

    tab_org, tab_res, tab_camp = st.tabs([
        "Contenido Orgánico",
        "Anuncios — Resumen",
        "Anuncios — Campañas",
    ])

    with tab_org:
        _tab_organico(content_token)

    with tab_res:
        _tab_ads_resumen(mkt_token, advertiser_id, since, until)

    with tab_camp:
        _tab_ads_campanas(mkt_token, advertiser_id, since, until)
