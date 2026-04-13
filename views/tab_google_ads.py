"""Vista: Google Ads — Campañas, Grupos, Keywords, Términos de búsqueda.

Cómo obtener las credenciales:
  1. Developer Token → ads.google.com → Herramientas → API Center (Basic/Standard access)
  2. OAuth2 Client ID/Secret → console.cloud.google.com → APIs & Services → OAuth 2.0 Client IDs
     (tipo Desktop o Web Application, habilitar Google Ads API en la biblioteca)
  3. Refresh Token → OAuth Playground (oauth2.googleapis.com/token) o script de consentimiento
     Scope necesario: https://www.googleapis.com/auth/adwords
  4. Customer ID → esquina superior derecha de Google Ads (sin guiones: 1234567890)
  5. Login Customer ID → solo si usas MCC (cuenta administradora)
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from scrapers.google_ads_api import (
    GoogleAdsError,
    build_client,
    get_account_info,
    get_adgroup_performance,
    get_campaign_performance,
    get_daily_performance,
    get_keyword_performance,
    get_search_terms,
    list_accessible_customers,
)

_SS = "gads_"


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

def _render_sidebar() -> tuple[dict | None, str, str, date, date]:
    """Renderiza los inputs de credenciales y devuelve (client, customer_id, login_cid, since, until)."""
    with st.sidebar:
        st.markdown("---")
        st.markdown('<p class="fd-nav-label">Google Ads API</p>', unsafe_allow_html=True)

        developer_token = st.text_input(
            "Developer Token",
            value=_ss("developer_token") or "",
            type="password",
            placeholder="ABC123xyz...",
            help="Google Ads → Herramientas → API Center. Requiere acceso Basic o Standard.",
            key="gads_dev_token",
        )
        client_id = st.text_input(
            "OAuth Client ID",
            value=_ss("client_id") or "",
            placeholder="xxxxxxxx.apps.googleusercontent.com",
            help="Google Cloud Console → APIs & Services → Credenciales → OAuth 2.0 Client ID.",
            key="gads_client_id",
        )
        client_secret = st.text_input(
            "Client Secret",
            value=_ss("client_secret") or "",
            type="password",
            key="gads_client_secret",
        )
        refresh_token = st.text_input(
            "Refresh Token",
            value=_ss("refresh_token") or "",
            type="password",
            help="Scope requerido: https://www.googleapis.com/auth/adwords",
            key="gads_refresh_token",
        )
        customer_id = st.text_input(
            "Customer ID",
            value=_ss("customer_id") or "",
            placeholder="1234567890",
            help="ID de la cuenta Google Ads (solo dígitos, sin guiones).",
            key="gads_customer_id",
        )
        login_cid = st.text_input(
            "Login Customer ID (MCC)",
            value=_ss("login_cid") or "",
            placeholder="Solo si usas cuenta administradora",
            key="gads_login_cid",
        )

        st.markdown('<p class="fd-nav-label" style="margin-top:1rem">Período</p>', unsafe_allow_html=True)
        hoy = date.today()
        preset = st.selectbox(
            "Rango rápido",
            ["Últimos 7 días", "Últimos 28 días", "Últimos 90 días", "Personalizado"],
            index=1,
            key="gads_date_preset",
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
            since = col_a.date_input("Desde", value=hoy - timedelta(days=28), key="gads_since")
            until = col_b.date_input("Hasta", value=hoy - timedelta(days=1), key="gads_until")

    # Persistir valores en session_state
    for key, val in [
        ("developer_token", developer_token),
        ("client_id", client_id),
        ("client_secret", client_secret),
        ("refresh_token", refresh_token),
        ("customer_id", customer_id),
        ("login_cid", login_cid),
    ]:
        if val:
            _set(key, val)

    # Construir client solo si todas las credenciales están disponibles
    client: dict | None = None
    if developer_token and client_id and client_secret and refresh_token:
        client = {
            "_dev_token": developer_token,
            "_client_id": client_id,
            "_client_secret": client_secret,
            "_refresh_token": refresh_token,
        }

    return client, customer_id, login_cid or None, since, until


# ─── Helper para obtener/cachear access token ─────────────────────────────────

def _get_client(creds: dict) -> dict:
    """Llama a build_client y cachea el resultado en session_state."""
    cached = _ss("built_client")
    if cached:
        return cached
    built = build_client(
        client_id=creds["_client_id"],
        client_secret=creds["_client_secret"],
        refresh_token=creds["_refresh_token"],
        developer_token=creds["_dev_token"],
    )
    _set("built_client", built)
    return built


# ─── Sub-tab: Resumen de cuenta + Evolución diaria ────────────────────────────

def _tab_resumen(creds: dict, customer_id: str, login_cid: str | None, since: date, until: date) -> None:
    if st.button("Cargar resumen de cuenta", key="btn_gads_resumen", type="primary"):
        with st.spinner("Conectando con Google Ads API…"):
            try:
                client = _get_client(creds)
                info = get_account_info(customer_id, client["developer_token"], client["access_token"], login_cid)
                df_daily = get_daily_performance(customer_id, client["developer_token"], client["access_token"], since, until, login_cid)
                _set("account_info", info)
                _set("daily_df", df_daily)
            except GoogleAdsError as e:
                st.error(f"Error de API: {e}")
                _set("built_client", None)   # forzar re-auth en siguiente intento
                return

    info: dict = _ss("account_info") or {}
    df_daily: pd.DataFrame = _ss("daily_df")

    if info:
        _section(
            info.get("name", f"Cuenta {customer_id}"),
            f'Moneda: {info.get("currency", "—")}  ·  Zona horaria: {info.get("timezone", "—")}',
        )

    if df_daily is not None and not df_daily.empty:
        total_cost = df_daily["costo"].sum()
        total_imp = int(df_daily["impresiones"].sum())
        total_clicks = int(df_daily["clics"].sum())
        total_conv = df_daily["conversiones"].sum()
        avg_ctr = (total_clicks / total_imp * 100) if total_imp > 0 else 0
        avg_cpc = (total_cost / total_clicks) if total_clicks > 0 else 0
        total_val = df_daily["valor_conv"].sum()
        roas = round(total_val / total_cost, 2) if total_cost > 0 else 0

        cols = st.columns(4)
        for col, (lbl, val) in zip(cols, [
            ("Gasto total", f"${total_cost:,.2f}"),
            ("Impresiones", _fmt(total_imp)),
            ("Clics", _fmt(total_clicks)),
            ("CTR promedio", f"{avg_ctr:.2f}%"),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        cols2 = st.columns(4)
        for col, (lbl, val) in zip(cols2, [
            ("CPC promedio", f"${avg_cpc:.2f}"),
            ("Conversiones", _fmt(total_conv)),
            ("Valor de conv.", f"${total_val:,.2f}"),
            ("ROAS", f"{roas}x"),
        ]):
            col.markdown(_kpi(lbl, val), unsafe_allow_html=True)

        st.markdown("---")
        _section("Evolución diaria")

        chart_tab_cost, chart_tab_clicks, chart_tab_conv = st.tabs(["Gasto", "Clics & CTR", "Conversiones"])

        with chart_tab_cost:
            st.line_chart(df_daily.set_index("fecha")[["costo"]], use_container_width=True)

        with chart_tab_clicks:
            st.line_chart(df_daily.set_index("fecha")[["clics", "ctr_%"]], use_container_width=True)

        with chart_tab_conv:
            if df_daily["conversiones"].sum() > 0:
                st.line_chart(df_daily.set_index("fecha")[["conversiones", "roas"]], use_container_width=True)
            else:
                st.info("No se registraron conversiones en este período. Verifica que tienes el tracking de conversiones configurado.")

        with st.expander("Ver datos diarios completos"):
            st.dataframe(df_daily, use_container_width=True, hide_index=True)

    elif not info:
        st.info("Presiona **Cargar resumen de cuenta** para ver las métricas.", icon="ℹ️")


# ─── Sub-tab: Campañas ────────────────────────────────────────────────────────

def _tab_campanas(creds: dict, customer_id: str, login_cid: str | None, since: date, until: date) -> None:
    if st.button("Cargar campañas", key="btn_gads_campaigns", type="primary"):
        with st.spinner("Cargando rendimiento de campañas…"):
            try:
                client = _get_client(creds)
                df = get_campaign_performance(customer_id, client["developer_token"], client["access_token"], since, until, login_cid)
                _set("campaigns_df", df)
            except GoogleAdsError as e:
                st.error(f"Error de API: {e}")
                _set("built_client", None)
                return

    df: pd.DataFrame = _ss("campaigns_df")

    if df is None or df.empty:
        st.info("Presiona **Cargar campañas** para ver el desglose.", icon="ℹ️")
        return

    _section("Rendimiento por Campaña")

    # KPIs totales
    total_cost = df["costo"].sum()
    total_conv = df["conversiones"].sum()
    roas = round(df["valor_conv"].sum() / total_cost, 2) if total_cost > 0 else 0

    cols = st.columns(3)
    cols[0].markdown(_kpi("Gasto total", f"${total_cost:,.2f}"), unsafe_allow_html=True)
    cols[1].markdown(_kpi("Conversiones", _fmt(total_conv)), unsafe_allow_html=True)
    cols[2].markdown(_kpi("ROAS global", f"{roas}x"), unsafe_allow_html=True)

    st.markdown("---")

    # Tabla completa
    st.dataframe(df, use_container_width=True, hide_index=True)

    # Gráfica gasto por campaña
    if len(df) > 0:
        _section("Gasto por campaña")
        df_bar = df[["campaña", "costo"]].set_index("campaña").sort_values("costo", ascending=False).head(15)
        st.bar_chart(df_bar, use_container_width=True)

    # Filtro para ver grupos del campaña
    if len(df) > 1:
        st.markdown("---")
        _section("Ver grupos de anuncios de una campaña")
        campaign_sel = st.selectbox(
            "Selecciona campaña",
            df["campaña"].tolist(),
            key="gads_campaign_sel",
        )
        if st.button("Cargar grupos", key="btn_gads_adgroups"):
            with st.spinner("Cargando grupos de anuncios…"):
                try:
                    client = _get_client(creds)
                    df_ag = get_adgroup_performance(customer_id, client["developer_token"], client["access_token"], since, until, campaign_name_filter=campaign_sel, login_cid=login_cid)
                    _set("adgroups_df", df_ag)
                    _set("adgroups_campaign", campaign_sel)
                except GoogleAdsError as e:
                    st.error(f"Error de API: {e}")

        df_ag: pd.DataFrame = _ss("adgroups_df")
        if df_ag is not None and not df_ag.empty:
            sel_camp = _ss("adgroups_campaign") or ""
            _section(f"Grupos de anuncios — {sel_camp}")
            st.dataframe(df_ag, use_container_width=True, hide_index=True)


# ─── Sub-tab: Keywords ────────────────────────────────────────────────────────

def _tab_keywords(creds: dict, customer_id: str, login_cid: str | None, since: date, until: date) -> None:
    if st.button("Cargar keywords", key="btn_gads_kw", type="primary"):
        with st.spinner("Cargando rendimiento de keywords…"):
            try:
                client = _get_client(creds)
                df = get_keyword_performance(customer_id, client["developer_token"], client["access_token"], since, until, login_cid)
                _set("kw_df", df)
            except GoogleAdsError as e:
                st.error(f"Error de API: {e}")
                _set("built_client", None)
                return

    df: pd.DataFrame = _ss("kw_df")

    if df is None or df.empty:
        st.info("Presiona **Cargar keywords** para ver el rendimiento. Solo disponible para campañas de Search.", icon="ℹ️")
        return

    _section("Keywords activas", f"{len(df)} keywords en el período")

    # Filtros rápidos
    col_f1, col_f2 = st.columns(2)
    min_clics = col_f1.number_input("Clics mínimos", min_value=0, value=0, step=1, key="gads_kw_min_clics")
    match_filter = col_f2.multiselect(
        "Tipo de coincidencia",
        options=df["match"].unique().tolist() if "match" in df.columns else [],
        default=df["match"].unique().tolist() if "match" in df.columns else [],
        key="gads_kw_match_filter",
    )

    df_f = df.copy()
    if min_clics > 0:
        df_f = df_f[df_f["clics"] >= min_clics]
    if match_filter and "match" in df_f.columns:
        df_f = df_f[df_f["match"].isin(match_filter)]

    st.dataframe(df_f, use_container_width=True, hide_index=True)

    # Top 15 por costo
    if len(df_f) > 0:
        _section("Top 15 keywords por gasto")
        df_top = df_f.nlargest(15, "costo")[["keyword", "costo", "clics", "conversiones"]].set_index("keyword")
        st.bar_chart(df_top[["costo"]], use_container_width=True)


# ─── Sub-tab: Términos de búsqueda ────────────────────────────────────────────

def _tab_search_terms(creds: dict, customer_id: str, login_cid: str | None, since: date, until: date) -> None:
    st.markdown(
        '<p style="color:var(--fd-muted);font-size:.85rem;margin-bottom:1rem">'
        'Términos de búsqueda reales que activaron tus anuncios. Útil para descubrir '
        'negatives y oportunidades de nuevas keywords.</p>',
        unsafe_allow_html=True,
    )

    if st.button("Cargar términos de búsqueda", key="btn_gads_st", type="primary"):
        with st.spinner("Cargando search terms…"):
            try:
                client = _get_client(creds)
                df = get_search_terms(customer_id, client["developer_token"], client["access_token"], since, until, login_cid)
                _set("st_df", df)
            except GoogleAdsError as e:
                st.error(f"Error de API: {e}")
                _set("built_client", None)
                return

    df: pd.DataFrame = _ss("st_df")

    if df is None or df.empty:
        st.info("Presiona **Cargar términos de búsqueda** para ver los resultados.", icon="ℹ️")
        return

    _section("Términos de búsqueda", f"{len(df)} términos en el período")

    # Filtro de texto rápido
    search_filter = st.text_input("Buscar término", placeholder="perfume, colonia…", key="gads_st_filter")
    df_f = df[df["término"].str.contains(search_filter, case=False, na=False)] if search_filter else df

    # Métricas agregadas
    total_imp = int(df_f["impresiones"].sum())
    total_clicks = int(df_f["clics"].sum())
    total_cost = df_f["costo"].sum()

    cols = st.columns(3)
    cols[0].markdown(_kpi("Impresiones", _fmt(total_imp)), unsafe_allow_html=True)
    cols[1].markdown(_kpi("Clics", _fmt(total_clicks)), unsafe_allow_html=True)
    cols[2].markdown(_kpi("Gasto", f"${total_cost:,.2f}"), unsafe_allow_html=True)

    st.markdown("---")
    st.dataframe(df_f, use_container_width=True, hide_index=True)

    # Exportar CSV
    csv = df_f.to_csv(index=False).encode()
    st.download_button(
        "Descargar CSV",
        data=csv,
        file_name=f"search_terms_{since}_{until}.csv",
        mime="text/csv",
        key="gads_st_download",
    )


# ─── Render principal ─────────────────────────────────────────────────────────

def render() -> None:
    creds, customer_id, login_cid, since, until = _render_sidebar()

    st.markdown(
        '<h2 style="color:var(--fd-text);margin-bottom:.25rem;font-size:1.4rem;font-weight:800">'
        'Google Ads Analytics</h2>'
        '<p style="color:var(--fd-muted);margin-bottom:1.5rem;font-size:.9rem">'
        'Campañas · Keywords · Términos de búsqueda</p>',
        unsafe_allow_html=True,
    )

    # ── Sin credenciales: mostrar guía ────────────────────────────────────────
    if not creds:
        st.warning("Configura las credenciales de la **Google Ads API** en el panel lateral.", icon="⚠️")
        with st.expander("¿Cómo obtener las credenciales?", expanded=True):
            st.markdown("""
### 1 · Developer Token
1. Ve a **[ads.google.com](https://ads.google.com)** → Herramientas → API Center.
2. Solicita acceso (Basic es suficiente para pruebas).
3. El token es una cadena de 22 caracteres.

---

### 2 · OAuth2 Client ID y Secret
1. Ve a **[console.cloud.google.com](https://console.cloud.google.com)**.
2. Crea un proyecto → Biblioteca → habilita **Google Ads API**.
3. Credenciales → Crear credenciales → **ID de cliente OAuth 2.0** (tipo: Desktop o Web).
4. Descarga el JSON con `client_id` y `client_secret`.

---

### 3 · Refresh Token (una sola vez)
Ejecuta este script en tu máquina local:
```bash
pip install google-auth-oauthlib
python3 -c "
from google_auth_oauthlib.flow import InstalledAppFlow
flow = InstalledAppFlow.from_client_secrets_file('client_secrets.json',
    scopes=['https://www.googleapis.com/auth/adwords'])
creds = flow.run_local_server(port=0)
print('REFRESH TOKEN:', creds.refresh_token)
"
```
O usa **[OAuth 2.0 Playground](https://developers.google.com/oauthplayground)**:
- Scope: `https://www.googleapis.com/auth/adwords`
- Paso 2 → Exchange authorization code for tokens → copia `refresh_token`.

---

### 4 · Customer ID
- Esquina superior derecha de Google Ads: `123-456-7890` → introduce solo los dígitos: `1234567890`.
- Si usas MCC, introduce también el **Login Customer ID** (ID de la cuenta administradora).
""")
        return

    if not customer_id:
        st.info("Introduce el **Customer ID** en el panel lateral para continuar.", icon="ℹ️")
        # Ofrecer descubrimiento de cuentas
        if st.button("Descubrir cuentas accesibles", key="btn_gads_discover"):
            with st.spinner("Buscando cuentas…"):
                try:
                    client = _get_client(creds)
                    accounts = list_accessible_customers(client["developer_token"], client["access_token"])
                    if accounts:
                        st.markdown("**Cuentas accesibles:**")
                        for acc in accounts:
                            cid = acc.replace("customers/", "")
                            st.code(cid)
                        st.info("Copia el ID deseado en el campo **Customer ID** del panel lateral.")
                    else:
                        st.warning("No se encontraron cuentas accesibles con estas credenciales.")
                except GoogleAdsError as e:
                    st.error(f"Error: {e}")
        return

    # ── Navegación principal ──────────────────────────────────────────────────
    tab_r, tab_c, tab_k, tab_st = st.tabs([
        "Resumen & Evolución",
        "Campañas",
        "Keywords",
        "Términos de búsqueda",
    ])

    with tab_r:
        _tab_resumen(creds, customer_id, login_cid, since, until)

    with tab_c:
        _tab_campanas(creds, customer_id, login_cid, since, until)

    with tab_k:
        _tab_keywords(creds, customer_id, login_cid, since, until)

    with tab_st:
        _tab_search_terms(creds, customer_id, login_cid, since, until)
