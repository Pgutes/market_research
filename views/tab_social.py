"""Vista: Social Media — Facebook Page, Instagram Business, Meta Ads.

Requiere un Access Token de Meta con permisos:
  pages_read_engagement · instagram_basic · instagram_manage_insights · ads_read

Cómo obtenerlo:
  1. Ir a developers.facebook.com → tu App → Herramientas → Explorador de la API
  2. Seleccionar permisos arriba mencionados y generar un token de usuario
  3. Para uso prolongado: convertirlo a token de larga duración (60 días)
     GET /oauth/access_token?grant_type=fb_exchange_token&client_id=APP_ID
       &client_secret=APP_SECRET&fb_exchange_token=TOKEN
  4. Para uso permanente: crear un System User token en Meta Business Manager
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from scrapers.meta_api import (
    MetaAPIError,
    get_ad_accounts,
    get_ads_insights,
    get_campaign_summary,
    get_ig_account_id,
    get_ig_insights,
    get_ig_lifetime_metrics,
    get_ig_profile,
    get_ig_top_media,
    get_page_info,
    get_page_insights,
    validate_token,
)

# ─────────────────────────────────────────────────────────────────────────────
_SS = "social_"   # prefijo en session_state


def _ss(key: str):
    return st.session_state.get(f"{_SS}{key}")


def _set(key: str, val):
    st.session_state[f"{_SS}{key}"] = val


# ─── Helpers de formato ───────────────────────────────────────────────────────

def _fmt_num(n, prefix: str = "", suffix: str = "") -> str:
    try:
        n = float(n)
        if n >= 1_000_000:
            return f"{prefix}{n/1_000_000:.1f}M{suffix}"
        if n >= 1_000:
            return f"{prefix}{n/1_000:.1f}K{suffix}"
        return f"{prefix}{n:,.0f}{suffix}"
    except (TypeError, ValueError):
        return "—"


def _kpi(label: str, value: str, delta: str = "") -> str:
    delta_html = f'<div class="fd-kpi-delta">{delta}</div>' if delta else ""
    return f"""
    <div class="fd-kpi-card">
      <div class="fd-kpi-label">{label}</div>
      <div class="fd-kpi-value">{value}</div>
      {delta_html}
    </div>"""


def _section_title(title: str, subtitle: str = "") -> None:
    sub_html = f'<p style="color:var(--fd-muted);margin:0 0 1rem;font-size:.875rem">{subtitle}</p>' if subtitle else ""
    st.markdown(
        f'<h3 style="color:var(--fd-text);margin:1.5rem 0 .25rem;font-size:1.15rem;font-weight:700">'
        f'{title}</h3>{sub_html}',
        unsafe_allow_html=True,
    )


# ─── Sidebar de credenciales ──────────────────────────────────────────────────

def _render_sidebar_credentials() -> tuple[str, str, str, date, date]:
    """Renderiza los inputs de credenciales en el sidebar y devuelve los valores."""
    with st.sidebar:
        st.markdown("---")
        st.markdown(
            '<p class="fd-nav-label">Meta API</p>',
            unsafe_allow_html=True,
        )
        access_token = st.text_input(
            "Access Token",
            value=_ss("access_token") or "",
            type="password",
            placeholder="EAAxxxxxxxx...",
            help=(
                "Token con permisos: pages_read_engagement, instagram_basic, "
                "instagram_manage_insights, ads_read.\n\n"
                "Genéralo en developers.facebook.com → Explorador de la API."
            ),
            key="meta_access_token_input",
        )
        page_id = st.text_input(
            "Page ID / Nombre de página",
            value=_ss("page_id") or "",
            placeholder="123456789 o miempresa",
            help="ID numérico o nombre único de tu página de Facebook.",
            key="meta_page_id_input",
        )
        ad_account_id = st.text_input(
            "Ad Account ID",
            value=_ss("ad_account_id") or "",
            placeholder="123456789",
            help="ID numérico de la cuenta publicitaria (sin 'act_' prefix).",
            key="meta_ad_account_input",
        )

        st.markdown(
            '<p class="fd-nav-label" style="margin-top:1rem">Período</p>',
            unsafe_allow_html=True,
        )
        hoy = date.today()
        preset = st.selectbox(
            "Rango rápido",
            ["Últimos 7 días", "Últimos 28 días", "Últimos 90 días", "Personalizado"],
            index=1,
            key="meta_date_preset",
            label_visibility="collapsed",
        )
        if preset == "Últimos 7 días":
            since, until = hoy - timedelta(days=7), hoy
        elif preset == "Últimos 28 días":
            since, until = hoy - timedelta(days=28), hoy
        elif preset == "Últimos 90 días":
            since, until = hoy - timedelta(days=90), hoy
        else:
            col_a, col_b = st.columns(2)
            since = col_a.date_input("Desde", value=hoy - timedelta(days=28), key="meta_since")
            until = col_b.date_input("Hasta", value=hoy, key="meta_until")

        # Guardar en session_state para persistencia entre rerenders
        if access_token:
            _set("access_token", access_token)
        if page_id:
            _set("page_id", page_id)
        if ad_account_id:
            _set("ad_account_id", ad_account_id)

    return access_token, page_id, ad_account_id, since, until


# ─── Tab Facebook Page ────────────────────────────────────────────────────────

def _tab_facebook(access_token: str, page_id: str, since: date, until: date) -> None:
    if not access_token or not page_id:
        st.info("Introduce el **Access Token** y el **Page ID** en el panel lateral.", icon="ℹ️")
        return

    if st.button("Cargar datos de Página", key="btn_fb_load", type="primary"):
        with st.spinner("Conectando con Meta Graph API…"):
            try:
                info = get_page_info(page_id, access_token)
                df = get_page_insights(page_id, access_token, since, until)
                _set("fb_info", info)
                _set("fb_df", df)
            except MetaAPIError as e:
                st.error(f"Error de API: {e}")
                return

    info: dict = _ss("fb_info") or {}
    df: pd.DataFrame = _ss("fb_df")

    if info:
        # ── Info de página ──
        _section_title(
            info.get("name", "—"),
            info.get("category", ""),
        )
        fans = info.get("fan_count") or info.get("followers_count", 0)
        web = info.get("website", "—")
        cols = st.columns(4)
        for col, (label, val) in zip(cols, [
            ("Fans totales", _fmt_num(fans)),
            ("Seguidores", _fmt_num(info.get("followers_count", 0))),
            ("Sitio web", web[:30] if web != "—" else "—"),
            ("Categoría", info.get("category", "—")),
        ]):
            col.markdown(_kpi(label, val), unsafe_allow_html=True)

    if df is not None and not df.empty:
        st.markdown("---")
        _section_title("Métricas del período")

        # ── KPIs acumulados del período ──
        total_impressions = df.get("page_impressions", pd.Series([0])).sum()
        total_reach = df.get("page_impressions_unique", pd.Series([0])).sum()
        total_engaged = df.get("page_engaged_users", pd.Series([0])).sum()
        total_views = df.get("page_views_total", pd.Series([0])).sum()
        new_fans = df.get("page_fans_adds", pd.Series([0])).sum()
        lost_fans = df.get("page_fans_removes", pd.Series([0])).sum()

        cols = st.columns(3)
        kpis = [
            ("Impresiones totales", _fmt_num(total_impressions)),
            ("Alcance único", _fmt_num(total_reach)),
            ("Usuarios comprometidos", _fmt_num(total_engaged)),
            ("Visitas de página", _fmt_num(total_views)),
            ("Nuevos fans", _fmt_num(new_fans)),
            ("Fans perdidos", _fmt_num(lost_fans)),
        ]
        for i, (lbl, val) in enumerate(kpis):
            cols[i % 3].markdown(_kpi(lbl, val), unsafe_allow_html=True)

        st.markdown("---")
        _section_title("Evolución diaria")

        # ── Gráficas de tendencia ──
        chart_cols = [c for c in ["page_impressions", "page_impressions_unique", "page_engaged_users", "page_views_total"] if c in df.columns]
        rename_map = {
            "page_impressions": "Impresiones",
            "page_impressions_unique": "Alcance único",
            "page_engaged_users": "Comprometidos",
            "page_views_total": "Visitas",
            "page_fans_adds": "Nuevos fans",
        }
        if chart_cols:
            df_chart = df[["fecha"] + chart_cols].set_index("fecha")
            df_chart = df_chart.rename(columns=rename_map)
            st.line_chart(df_chart, use_container_width=True)

        # Fans diarios si hay datos
        if "page_fans_adds" in df.columns:
            _section_title("Nuevos fans por día")
            df_fans = df[["fecha", "page_fans_adds"]].set_index("fecha").rename(columns={"page_fans_adds": "Nuevos fans"})
            st.bar_chart(df_fans, use_container_width=True)

        with st.expander("Ver datos completos"):
            st.dataframe(df.rename(columns=rename_map), use_container_width=True)


# ─── Tab Instagram Business ───────────────────────────────────────────────────

def _tab_instagram(access_token: str, page_id: str, since: date, until: date) -> None:
    if not access_token or not page_id:
        st.info("Introduce el **Access Token** y el **Page ID** en el panel lateral.", icon="ℹ️")
        return

    if st.button("Cargar datos de Instagram", key="btn_ig_load", type="primary"):
        with st.spinner("Obteniendo cuenta de Instagram vinculada…"):
            try:
                ig_id = get_ig_account_id(page_id, access_token)
                if not ig_id:
                    st.error(
                        "No se encontró una cuenta de Instagram Business vinculada a esta página. "
                        "Asegúrate de conectar tu cuenta IG en la configuración de la página de Facebook."
                    )
                    return
                profile = get_ig_profile(ig_id, access_token)
                df_ig = get_ig_insights(ig_id, access_token, since, until)
                lifetime = get_ig_lifetime_metrics(ig_id, access_token)
                df_media = get_ig_top_media(ig_id, access_token, limit=20)
                _set("ig_id", ig_id)
                _set("ig_profile", profile)
                _set("ig_df", df_ig)
                _set("ig_lifetime", lifetime)
                _set("ig_media", df_media)
            except MetaAPIError as e:
                st.error(f"Error de API: {e}")
                return

    profile: dict = _ss("ig_profile") or {}
    df_ig: pd.DataFrame = _ss("ig_df")
    lifetime: dict = _ss("ig_lifetime") or {}
    df_media: pd.DataFrame = _ss("ig_media")

    if profile:
        handle = profile.get("username", "—")
        _section_title(
            f'@{handle}',
            profile.get("biography", ""),
        )

        followers = profile.get("followers_count", 0)
        media_count = profile.get("media_count", 0)

        # KPIs combinados: perfil + lifetime
        cols = st.columns(4)
        kpis = [
            ("Seguidores", _fmt_num(followers)),
            ("Publicaciones", _fmt_num(media_count)),
            ("Clics en web", _fmt_num(lifetime.get("website_clicks", 0))),
            ("Contactos por email", _fmt_num(lifetime.get("email_contacts", 0))),
        ]
        for col, (lbl, val) in zip(cols, kpis):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        # Segunda fila
        cols2 = st.columns(4)
        kpis2 = [
            ("Llamadas", _fmt_num(lifetime.get("phone_call_clicks", 0))),
            ("Cómo llegar", _fmt_num(lifetime.get("get_directions_clicks", 0))),
            ("Perfil web", (profile.get("website") or "—")[:35]),
            ("", ""),
        ]
        for col, (lbl, val) in zip(cols2, kpis2):
            if lbl:
                col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

    if df_ig is not None and not df_ig.empty:
        st.markdown("---")
        _section_title("Evolución diaria")

        total_reach = int(df_ig.get("reach", pd.Series([0])).sum())
        total_imp = int(df_ig.get("impressions", pd.Series([0])).sum())
        total_pv = int(df_ig.get("profile_views", pd.Series([0])).sum())

        cols = st.columns(3)
        for col, (lbl, val) in zip(cols, [
            ("Alcance (período)", _fmt_num(total_reach)),
            ("Impresiones", _fmt_num(total_imp)),
            ("Visitas de perfil", _fmt_num(total_pv)),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        rename_map = {
            "reach": "Alcance",
            "impressions": "Impresiones",
            "profile_views": "Visitas de perfil",
        }
        df_chart = df_ig[[c for c in ["fecha", "reach", "impressions", "profile_views"] if c in df_ig.columns]].set_index("fecha")
        st.line_chart(df_chart.rename(columns=rename_map), use_container_width=True)

    if df_media is not None and not df_media.empty:
        st.markdown("---")
        _section_title("Top publicaciones recientes")

        # Engagement rate aproximado por post
        followers = (profile or {}).get("followers_count", 0)
        if followers > 0:
            df_media["eng_rate"] = ((df_media["likes"] + df_media["comentarios"]) / followers * 100).round(2)

        st.dataframe(
            df_media[["fecha", "tipo", "likes", "comentarios", "alcance", "impresiones", "guardados"] +
                     (["eng_rate"] if "eng_rate" in df_media.columns else []) +
                     ["caption"]],
            use_container_width=True,
            hide_index=True,
        )


# ─── Tab Meta Ads ─────────────────────────────────────────────────────────────

def _tab_ads(access_token: str, ad_account_id: str, since: date, until: date) -> None:
    if not access_token:
        st.info("Introduce el **Access Token** en el panel lateral.", icon="ℹ️")
        return

    if not ad_account_id:
        # Intentar listar cuentas disponibles si hay token
        if st.button("Descubrir cuentas disponibles", key="btn_discover_accounts"):
            with st.spinner("Buscando cuentas publicitarias…"):
                try:
                    accounts = get_ad_accounts(access_token)
                    if accounts:
                        st.markdown("**Cuentas publicitarias encontradas:**")
                        for acc in accounts:
                            status = "✅ Activa" if acc.get("account_status") == 1 else "⚠️"
                            st.code(f'{acc["name"]}  →  ID: {acc["id"].replace("act_", "")}  {status}')
                        st.info("Copia el ID deseado en el campo **Ad Account ID** del panel lateral.")
                    else:
                        st.warning("No se encontraron cuentas con este token.")
                except MetaAPIError as e:
                    st.error(f"Error: {e}")
        return

    level = st.selectbox(
        "Nivel de agrupación",
        ["Campaña", "Conjunto de anuncios", "Anuncio individual"],
        key="ads_level_select",
    )
    level_map = {"Campaña": "campaign", "Conjunto de anuncios": "adset", "Anuncio individual": "ad"}

    if st.button("Cargar datos de Anuncios", key="btn_ads_load", type="primary"):
        with st.spinner("Consultando Meta Ads Manager…"):
            try:
                df_ads = get_ads_insights(
                    ad_account_id, access_token, since, until,
                    level=level_map[level],
                    time_increment=0,
                )
                _set("ads_df", df_ads)
                _set("ads_level", level)
            except MetaAPIError as e:
                st.error(f"Error de API: {e}")
                return

    df_ads: pd.DataFrame = _ss("ads_df")

    if df_ads is None or df_ads.empty:
        st.info("Presiona **Cargar datos de Anuncios** para ver el rendimiento de tus campañas.")
        return

    _section_title(f"Resumen de anuncios — {_ss('ads_level') or level}")

    # ── KPIs totales ──
    total_spend = df_ads["spend"].sum() if "spend" in df_ads.columns else 0
    total_imp = df_ads["impressions"].sum() if "impressions" in df_ads.columns else 0
    total_clicks = df_ads["clicks"].sum() if "clicks" in df_ads.columns else 0
    total_reach = df_ads["reach"].sum() if "reach" in df_ads.columns else 0
    total_conv = df_ads["conversiones"].sum() if "conversiones" in df_ads.columns else None
    avg_ctr = (total_clicks / total_imp * 100) if total_imp > 0 else 0
    avg_cpc = (total_spend / total_clicks) if total_clicks > 0 else 0
    avg_cpm = (total_spend / total_imp * 1000) if total_imp > 0 else 0

    cols = st.columns(4)
    cols[0].markdown(_kpi("Gasto total", f"${total_spend:,.2f}"), unsafe_allow_html=True)
    cols[1].markdown(_kpi("Impresiones", _fmt_num(total_imp)), unsafe_allow_html=True)
    cols[2].markdown(_kpi("Clics", _fmt_num(total_clicks)), unsafe_allow_html=True)
    cols[3].markdown(_kpi("Alcance", _fmt_num(total_reach)), unsafe_allow_html=True)

    cols2 = st.columns(4)
    cols2[0].markdown(_kpi("CTR promedio", f"{avg_ctr:.2f}%"), unsafe_allow_html=True)
    cols2[1].markdown(_kpi("CPC promedio", f"${avg_cpc:.2f}"), unsafe_allow_html=True)
    cols2[2].markdown(_kpi("CPM promedio", f"${avg_cpm:.2f}"), unsafe_allow_html=True)
    if total_conv is not None:
        roas = df_ads["roas_aprox"].mean() if "roas_aprox" in df_ads.columns else 0
        cols2[3].markdown(_kpi("Conversiones", _fmt_num(total_conv)), unsafe_allow_html=True)

    # ── Tabla detallada ──
    st.markdown("---")
    _section_title("Detalle por " + (level or "campaña").lower())

    name_col = "campaign_name" if level_map.get(level) == "campaign" else (
        "adset_name" if level_map.get(level) == "adset" else "ad_name"
    )
    display_cols = [c for c in [name_col, "impressions", "reach", "clicks", "ctr", "cpc", "cpm", "spend", "conversiones", "roas_aprox"] if c in df_ads.columns]
    rename_map = {
        "campaign_name": "Campaña",
        "adset_name": "Conjunto",
        "ad_name": "Anuncio",
        "impressions": "Impresiones",
        "reach": "Alcance",
        "clicks": "Clics",
        "ctr": "CTR (%)",
        "cpc": "CPC ($)",
        "cpm": "CPM ($)",
        "spend": "Gasto ($)",
        "conversiones": "Conversiones",
        "roas_aprox": "ROAS",
    }
    df_display = df_ads[display_cols].rename(columns=rename_map).sort_values("Gasto ($)", ascending=False)
    st.dataframe(df_display, use_container_width=True, hide_index=True)

    # ── Gráfica de gasto por campaña/adset ──
    if name_col in df_ads.columns and "spend" in df_ads.columns:
        _section_title("Gasto por " + (level or "campaña").lower())
        df_bar = df_ads[[name_col, "spend"]].rename(columns={name_col: "Nombre", "spend": "Gasto"}).set_index("Nombre")
        st.bar_chart(df_bar, use_container_width=True)


# ─── Render principal ─────────────────────────────────────────────────────────

def render() -> None:
    _render_sidebar_credentials()

    access_token = _ss("access_token") or ""
    page_id = _ss("page_id") or ""
    ad_account_id = _ss("ad_account_id") or ""
    since: date = st.session_state.get("meta_since") or (date.today() - timedelta(days=28))
    until: date = st.session_state.get("meta_until") or date.today()

    st.markdown(
        '<h2 style="color:var(--fd-text);margin-bottom:.25rem;font-size:1.4rem;font-weight:800">'
        'Social Media Analytics</h2>'
        '<p style="color:var(--fd-muted);margin-bottom:1.5rem;font-size:.9rem">'
        'Facebook · Instagram · Meta Ads</p>',
        unsafe_allow_html=True,
    )

    # Indicador de estado de conexión
    if access_token:
        with st.expander("Estado de conexión Meta API", expanded=False):
            if st.button("Verificar token", key="btn_verify_token"):
                with st.spinner("Verificando…"):
                    try:
                        from scrapers.meta_api import validate_token
                        info = validate_token(access_token)
                        if info.get("is_valid"):
                            expiry = info.get("expires_at", 0)
                            scopes = ", ".join(info.get("scopes", []))
                            exp_txt = (
                                f"expira {date.fromtimestamp(expiry).isoformat()}"
                                if expiry else "sin expiración definida"
                            )
                            st.success(f"Token válido — {exp_txt}")
                            st.markdown(f"**Permisos:** `{scopes or 'no disponibles'}`")
                        else:
                            st.error("Token inválido o expirado.")
                            st.json(info)
                    except MetaAPIError as e:
                        st.error(f"No se pudo validar: {e}")
    else:
        st.warning(
            "Configura tu **Access Token de Meta** en el panel lateral para comenzar.",
            icon="⚠️",
        )
        with st.expander("¿Cómo obtener un Access Token?"):
            st.markdown("""
1. Ve a **[developers.facebook.com](https://developers.facebook.com)** y crea una App (tipo Business).
2. En la App, abre **Herramientas → Explorador de la API (Graph API Explorer)**.
3. Selecciona tu App y haz clic en **Generar token de acceso**.
4. Activa los permisos necesarios:
   - `pages_read_engagement` — métricas de página
   - `instagram_basic` + `instagram_manage_insights` — métricas IG
   - `ads_read` — datos de anuncios
5. Para convertirlo en **token de larga duración (60 días)**:
   ```
   GET https://graph.facebook.com/oauth/access_token
     ?grant_type=fb_exchange_token
     &client_id={APP_ID}
     &client_secret={APP_SECRET}
     &fb_exchange_token={SHORT_TOKEN}
   ```
6. Para acceso **permanente sin expiración**: crea un *System User* en
   Meta Business Manager → Configuración → Usuarios del sistema.
""")
        return

    tab_fb, tab_ig, tab_ads = st.tabs(["Facebook", "Instagram", "Meta Ads"])

    with tab_fb:
        _tab_facebook(access_token, page_id, since, until)

    with tab_ig:
        _tab_instagram(access_token, page_id, since, until)

    with tab_ads:
        _tab_ads(access_token, ad_account_id, since, until)
