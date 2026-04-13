"""Google Ads API v18 — REST + GAQL (Google Ads Query Language).

Usa google-auth (ya en requirements.txt) para refrescar el token OAuth2.
Sin dependencias extra — no requiere el paquete 'google-ads'.

Credenciales necesarias (todas desde Google Ads):
  - developer_token   → cuenta de administrador de Google Ads → API Center
  - client_id         → Google Cloud Console → OAuth 2.0 Client ID
  - client_secret     → ídem
  - refresh_token     → generado via OAuth playground o script de auth
  - customer_id       → ID de la cuenta Google Ads (10 dígitos, sin guiones)
  - login_customer_id → (opcional) ID de la cuenta administradora (MCC)

Permisos OAuth2 necesarios (scope):
  https://www.googleapis.com/auth/adwords
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

_API_VERSION = "v18"
_BASE = f"https://googleads.googleapis.com/{_API_VERSION}"
_SCOPE = "https://www.googleapis.com/auth/adwords"

# ─────────────────────────────────────────────────────────────────────────────


class GoogleAdsError(Exception):
    """Error devuelto por la Google Ads API."""


def _get_access_token(
    client_id: str,
    client_secret: str,
    refresh_token: str,
) -> str:
    """Refresca el access token OAuth2 y lo devuelve."""
    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=[_SCOPE],
    )
    creds.refresh(Request())
    return creds.token


def _query(
    customer_id: str,
    gaql: str,
    developer_token: str,
    access_token: str,
    login_customer_id: str | None = None,
) -> list[dict]:
    """Ejecuta una query GAQL y devuelve la lista de resultados."""
    cid = customer_id.replace("-", "")
    url = f"{_BASE}/customers/{cid}/googleAds:search"

    headers = {
        "Authorization": f"Bearer {access_token}",
        "developer-token": developer_token,
        "Content-Type": "application/json",
    }
    if login_customer_id:
        headers["login-customer-id"] = login_customer_id.replace("-", "")

    payload = {"query": gaql, "pageSize": 1000}
    all_results: list[dict] = []
    next_page_token: str | None = None

    while True:
        if next_page_token:
            payload["pageToken"] = next_page_token

        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=30)
            resp.raise_for_status()
        except requests.exceptions.HTTPError as exc:
            try:
                body = exc.response.json()
                errors = body.get("error", {})
                details = errors.get("details", [{}])
                msg = errors.get("message", str(exc))
                if details:
                    inner = details[0].get("errors", [{}])
                    if inner:
                        msg = inner[0].get("message", msg)
                raise GoogleAdsError(
                    f"HTTP {exc.response.status_code} — {msg}"
                ) from exc
            except (ValueError, AttributeError):
                raise GoogleAdsError(str(exc)) from exc
        except requests.exceptions.RequestException as exc:
            raise GoogleAdsError(f"Error de red: {exc}") from exc

        data = resp.json()
        all_results.extend(data.get("results", []))

        next_page_token = data.get("nextPageToken")
        if not next_page_token:
            break

    return all_results


# ─── Auth helper ──────────────────────────────────────────────────────────────

def build_client(
    client_id: str,
    client_secret: str,
    refresh_token: str,
    developer_token: str,
) -> dict[str, str]:
    """Devuelve un dict 'client' con access_token + developer_token listo para usar."""
    access_token = _get_access_token(client_id, client_secret, refresh_token)
    return {
        "access_token": access_token,
        "developer_token": developer_token,
    }


# ─── Account info ──────────────────────────────────────────────────────────────

def list_accessible_customers(
    developer_token: str,
    access_token: str,
) -> list[dict]:
    """Lista las cuentas de Google Ads accesibles con el token."""
    url = f"{_BASE}/customers:listAccessibleCustomers"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "developer-token": developer_token,
    }
    try:
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        try:
            body = exc.response.json()
            msg = body.get("error", {}).get("message", str(exc))
            raise GoogleAdsError(f"HTTP {exc.response.status_code} — {msg}") from exc
        except (ValueError, AttributeError):
            raise GoogleAdsError(str(exc)) from exc

    return resp.json().get("resourceNames", [])


def get_account_info(
    customer_id: str,
    developer_token: str,
    access_token: str,
    login_customer_id: str | None = None,
) -> dict:
    """Información básica de la cuenta (nombre, moneda, zona horaria)."""
    gaql = """
        SELECT
          customer.id,
          customer.descriptive_name,
          customer.currency_code,
          customer.time_zone,
          customer.status
        FROM customer
        LIMIT 1
    """
    rows = _query(customer_id, gaql, developer_token, access_token, login_customer_id)
    if not rows:
        return {}
    c = rows[0].get("customer", {})
    return {
        "id": c.get("id"),
        "name": c.get("descriptiveName"),
        "currency": c.get("currencyCode"),
        "timezone": c.get("timeZone"),
        "status": c.get("status"),
    }


# ─── Campañas ─────────────────────────────────────────────────────────────────

def get_campaign_performance(
    customer_id: str,
    developer_token: str,
    access_token: str,
    since: date,
    until: date,
    login_customer_id: str | None = None,
) -> pd.DataFrame:
    """Rendimiento por campaña en el período dado.

    Columnas: campaign, tipo, estado, impresiones, clics, ctr, cpc_avg,
              costo, conversiones, valor_conv, cpa, roas.
    """
    gaql = f"""
        SELECT
          campaign.name,
          campaign.advertising_channel_type,
          campaign.status,
          metrics.impressions,
          metrics.clicks,
          metrics.ctr,
          metrics.average_cpc,
          metrics.cost_micros,
          metrics.conversions,
          metrics.conversions_value,
          metrics.cost_per_conversion
        FROM campaign
        WHERE segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'
          AND campaign.status != 'REMOVED'
        ORDER BY metrics.cost_micros DESC
    """
    rows = _query(customer_id, gaql, developer_token, access_token, login_customer_id)
    if not rows:
        return pd.DataFrame()

    records = []
    for r in rows:
        c = r.get("campaign", {})
        m = r.get("metrics", {})
        cost = int(m.get("costMicros", 0)) / 1_000_000
        conv = float(m.get("conversions", 0))
        conv_val = float(m.get("conversionsValue", 0))
        roas = round(conv_val / cost, 2) if cost > 0 else 0
        records.append({
            "campaña": c.get("name", "—"),
            "tipo": c.get("advertisingChannelType", "—"),
            "estado": c.get("status", "—"),
            "impresiones": int(m.get("impressions", 0)),
            "clics": int(m.get("clicks", 0)),
            "ctr_%": round(float(m.get("ctr", 0)) * 100, 2),
            "cpc_avg": round(int(m.get("averageCpc", 0)) / 1_000_000, 2),
            "costo": round(cost, 2),
            "conversiones": round(conv, 1),
            "valor_conv": round(conv_val, 2),
            "cpa": round(int(m.get("costPerConversion", 0)) / 1_000_000, 2),
            "roas": roas,
        })
    return pd.DataFrame(records)


# ─── Grupos de anuncios ───────────────────────────────────────────────────────

def get_adgroup_performance(
    customer_id: str,
    developer_token: str,
    access_token: str,
    since: date,
    until: date,
    campaign_name_filter: str | None = None,
    login_customer_id: str | None = None,
) -> pd.DataFrame:
    """Rendimiento por grupo de anuncios."""
    where_extra = ""
    if campaign_name_filter:
        safe = campaign_name_filter.replace("'", "\\'")
        where_extra = f"AND campaign.name = '{safe}'"

    gaql = f"""
        SELECT
          campaign.name,
          ad_group.name,
          ad_group.status,
          metrics.impressions,
          metrics.clicks,
          metrics.ctr,
          metrics.average_cpc,
          metrics.cost_micros,
          metrics.conversions,
          metrics.cost_per_conversion
        FROM ad_group
        WHERE segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'
          AND ad_group.status != 'REMOVED'
          {where_extra}
        ORDER BY metrics.cost_micros DESC
        LIMIT 200
    """
    rows = _query(customer_id, gaql, developer_token, access_token, login_customer_id)
    if not rows:
        return pd.DataFrame()

    records = []
    for r in rows:
        ag = r.get("adGroup", {})
        m = r.get("metrics", {})
        cost = int(m.get("costMicros", 0)) / 1_000_000
        records.append({
            "campaña": r.get("campaign", {}).get("name", "—"),
            "grupo": ag.get("name", "—"),
            "estado": ag.get("status", "—"),
            "impresiones": int(m.get("impressions", 0)),
            "clics": int(m.get("clicks", 0)),
            "ctr_%": round(float(m.get("ctr", 0)) * 100, 2),
            "cpc_avg": round(int(m.get("averageCpc", 0)) / 1_000_000, 2),
            "costo": round(cost, 2),
            "conversiones": round(float(m.get("conversions", 0)), 1),
            "cpa": round(int(m.get("costPerConversion", 0)) / 1_000_000, 2),
        })
    return pd.DataFrame(records)


# ─── Keywords ─────────────────────────────────────────────────────────────────

def get_keyword_performance(
    customer_id: str,
    developer_token: str,
    access_token: str,
    since: date,
    until: date,
    login_customer_id: str | None = None,
) -> pd.DataFrame:
    """Rendimiento de palabras clave (Search)."""
    gaql = f"""
        SELECT
          campaign.name,
          ad_group.name,
          ad_group_criterion.keyword.text,
          ad_group_criterion.keyword.match_type,
          metrics.impressions,
          metrics.clicks,
          metrics.ctr,
          metrics.average_cpc,
          metrics.cost_micros,
          metrics.conversions,
          metrics.average_position
        FROM keyword_view
        WHERE segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'
          AND ad_group_criterion.status != 'REMOVED'
          AND campaign.advertising_channel_type = 'SEARCH'
        ORDER BY metrics.cost_micros DESC
        LIMIT 500
    """
    rows = _query(customer_id, gaql, developer_token, access_token, login_customer_id)
    if not rows:
        return pd.DataFrame()

    records = []
    for r in rows:
        kw = r.get("adGroupCriterion", {}).get("keyword", {})
        m = r.get("metrics", {})
        cost = int(m.get("costMicros", 0)) / 1_000_000
        records.append({
            "keyword": kw.get("text", "—"),
            "match": kw.get("matchType", "—"),
            "campaña": r.get("campaign", {}).get("name", "—"),
            "grupo": r.get("adGroup", {}).get("name", "—"),
            "impresiones": int(m.get("impressions", 0)),
            "clics": int(m.get("clicks", 0)),
            "ctr_%": round(float(m.get("ctr", 0)) * 100, 2),
            "cpc_avg": round(int(m.get("averageCpc", 0)) / 1_000_000, 2),
            "costo": round(cost, 2),
            "conversiones": round(float(m.get("conversions", 0)), 1),
        })
    return pd.DataFrame(records)


# ─── Términos de búsqueda ─────────────────────────────────────────────────────

def get_search_terms(
    customer_id: str,
    developer_token: str,
    access_token: str,
    since: date,
    until: date,
    login_customer_id: str | None = None,
) -> pd.DataFrame:
    """Términos de búsqueda reales que activaron los anuncios."""
    gaql = f"""
        SELECT
          search_term_view.search_term,
          search_term_view.status,
          campaign.name,
          ad_group.name,
          metrics.impressions,
          metrics.clicks,
          metrics.ctr,
          metrics.average_cpc,
          metrics.cost_micros,
          metrics.conversions
        FROM search_term_view
        WHERE segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'
        ORDER BY metrics.impressions DESC
        LIMIT 500
    """
    rows = _query(customer_id, gaql, developer_token, access_token, login_customer_id)
    if not rows:
        return pd.DataFrame()

    records = []
    for r in rows:
        stv = r.get("searchTermView", {})
        m = r.get("metrics", {})
        cost = int(m.get("costMicros", 0)) / 1_000_000
        records.append({
            "término": stv.get("searchTerm", "—"),
            "estado": stv.get("status", "—"),
            "campaña": r.get("campaign", {}).get("name", "—"),
            "grupo": r.get("adGroup", {}).get("name", "—"),
            "impresiones": int(m.get("impressions", 0)),
            "clics": int(m.get("clicks", 0)),
            "ctr_%": round(float(m.get("ctr", 0)) * 100, 2),
            "cpc_avg": round(int(m.get("averageCpc", 0)) / 1_000_000, 2),
            "costo": round(cost, 2),
            "conversiones": round(float(m.get("conversions", 0)), 1),
        })
    return pd.DataFrame(records)


# ─── Serie temporal ───────────────────────────────────────────────────────────

def get_daily_performance(
    customer_id: str,
    developer_token: str,
    access_token: str,
    since: date,
    until: date,
    login_customer_id: str | None = None,
) -> pd.DataFrame:
    """Métricas diarias agregadas de toda la cuenta."""
    gaql = f"""
        SELECT
          segments.date,
          metrics.impressions,
          metrics.clicks,
          metrics.ctr,
          metrics.average_cpc,
          metrics.cost_micros,
          metrics.conversions,
          metrics.conversions_value
        FROM customer
        WHERE segments.date BETWEEN '{since.isoformat()}' AND '{until.isoformat()}'
        ORDER BY segments.date ASC
    """
    rows = _query(customer_id, gaql, developer_token, access_token, login_customer_id)
    if not rows:
        return pd.DataFrame()

    records = []
    for r in rows:
        seg = r.get("segments", {})
        m = r.get("metrics", {})
        cost = int(m.get("costMicros", 0)) / 1_000_000
        conv_val = float(m.get("conversionsValue", 0))
        records.append({
            "fecha": seg.get("date"),
            "impresiones": int(m.get("impressions", 0)),
            "clics": int(m.get("clicks", 0)),
            "ctr_%": round(float(m.get("ctr", 0)) * 100, 2),
            "cpc_avg": round(int(m.get("averageCpc", 0)) / 1_000_000, 2),
            "costo": round(cost, 2),
            "conversiones": round(float(m.get("conversions", 0)), 1),
            "valor_conv": round(conv_val, 2),
            "roas": round(conv_val / cost, 2) if cost > 0 else 0,
        })
    df = pd.DataFrame(records)
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    return df
