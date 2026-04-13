"""Meta Graph API — Page Insights, Instagram Business Insights, Ads Insights.

Permisos mínimos del token:
  - pages_read_engagement        → métricas de página Facebook
  - instagram_basic              → perfil IG
  - instagram_manage_insights    → métricas IG
  - ads_read                     → rendimiento de anuncios

Token recomendado: Page Access Token de larga duración (60 días) o
System User Token (no expira) generado desde Meta Business Manager.
"""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pandas as pd
import requests

_API_VERSION = "v20.0"
_BASE = f"https://graph.facebook.com/{_API_VERSION}"

# ─────────────────────────────────────────────────────────────────────────────


class MetaAPIError(Exception):
    """Error devuelto por la Graph API."""


def _get(path: str, params: dict[str, Any]) -> dict:
    """GET autenticado a la Graph API con manejo de errores uniforme."""
    url = f"{_BASE}/{path}"
    try:
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        # Intentar extraer mensaje de la API
        try:
            body = exc.response.json()
            err = body.get("error", {})
            raise MetaAPIError(
                f"HTTP {exc.response.status_code} — "
                f"[{err.get('code')}] {err.get('message', str(exc))}"
            ) from exc
        except (ValueError, AttributeError):
            raise MetaAPIError(str(exc)) from exc
    except requests.exceptions.RequestException as exc:
        raise MetaAPIError(f"Error de red: {exc}") from exc

    data = resp.json()
    if "error" in data:
        err = data["error"]
        raise MetaAPIError(f"[{err.get('code')}] {err.get('message')}")
    return data


# ─── Validación de token ──────────────────────────────────────────────────────


def validate_token(access_token: str) -> dict:
    """Devuelve info del token (app_id, expires_at, scopes, is_valid)."""
    data = _get("debug_token", {
        "input_token": access_token,
        "access_token": access_token,
    })
    return data.get("data", {})


# ─── Facebook Page ────────────────────────────────────────────────────────────

_PAGE_METRICS = [
    "page_fans",
    "page_fans_adds",
    "page_fans_removes",
    "page_impressions",
    "page_impressions_unique",
    "page_engaged_users",
    "page_views_total",
    "page_posts_impressions",
    "page_posts_impressions_unique",
]


def get_page_info(page_id: str, access_token: str) -> dict:
    """Información básica de la página (nombre, fans, categoría, web)."""
    return _get(page_id, {
        "fields": "name,fan_count,followers_count,category,website,about",
        "access_token": access_token,
    })


def get_page_insights(
    page_id: str,
    access_token: str,
    since: date,
    until: date,
    period: str = "day",
) -> pd.DataFrame:
    """Retorna un DataFrame con métricas diarias de la página de Facebook.

    Columnas: fecha, page_fans, page_fans_adds, page_impressions,
              page_impressions_unique, page_engaged_users, page_views_total,
              page_posts_impressions, page_posts_impressions_unique.
    """
    params = {
        "metric": ",".join(_PAGE_METRICS),
        "period": period,
        "since": since.isoformat(),
        "until": until.isoformat(),
        "access_token": access_token,
    }
    data = _get(f"{page_id}/insights", params)

    rows: dict[str, dict] = {}
    for metric_data in data.get("data", []):
        name = metric_data["name"]
        for point in metric_data.get("values", []):
            day = point["end_time"][:10]
            rows.setdefault(day, {"fecha": day})[name] = point["value"]

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(list(rows.values()))
    df["fecha"] = pd.to_datetime(df["fecha"])
    return df.sort_values("fecha").reset_index(drop=True)


# ─── Instagram Business ───────────────────────────────────────────────────────

_IG_METRICS_DAY = ["reach", "impressions", "profile_views"]
_IG_METRICS_WEEK = ["reach", "impressions"]
_IG_LIFETIME = [
    "follower_count",
    "email_contacts",
    "phone_call_clicks",
    "website_clicks",
    "get_directions_clicks",
]


def get_ig_account_id(page_id: str, access_token: str) -> str | None:
    """Devuelve el IG Business Account ID vinculado a la página."""
    data = _get(page_id, {
        "fields": "instagram_business_account",
        "access_token": access_token,
    })
    ig = data.get("instagram_business_account")
    return ig["id"] if ig else None


def get_ig_profile(ig_id: str, access_token: str) -> dict:
    """Perfil de Instagram Business (username, seguidores, posts, bio, web)."""
    return _get(ig_id, {
        "fields": "username,name,followers_count,media_count,biography,website",
        "access_token": access_token,
    })


def get_ig_insights(
    ig_id: str,
    access_token: str,
    since: date,
    until: date,
) -> pd.DataFrame:
    """Métricas diarias de Instagram Business (reach, impressions, profile_views)."""
    params = {
        "metric": ",".join(_IG_METRICS_DAY),
        "period": "day",
        "since": since.isoformat(),
        "until": until.isoformat(),
        "access_token": access_token,
    }
    data = _get(f"{ig_id}/insights", params)

    rows: dict[str, dict] = {}
    for metric_data in data.get("data", []):
        name = metric_data["name"]
        for point in metric_data.get("values", []):
            day = point["end_time"][:10]
            rows.setdefault(day, {"fecha": day})[name] = point["value"]

    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(list(rows.values()))
    df["fecha"] = pd.to_datetime(df["fecha"])
    return df.sort_values("fecha").reset_index(drop=True)


def get_ig_lifetime_metrics(ig_id: str, access_token: str) -> dict[str, Any]:
    """Métricas lifetime de Instagram (seguidores, contactos, clics web, etc.)."""
    params = {
        "metric": ",".join(_IG_LIFETIME),
        "period": "lifetime",
        "access_token": access_token,
    }
    data = _get(f"{ig_id}/insights", params)
    result: dict[str, Any] = {}
    for m in data.get("data", []):
        vals = m.get("values", [])
        if vals:
            result[m["name"]] = vals[-1]["value"]
    return result


def get_ig_top_media(
    ig_id: str,
    access_token: str,
    limit: int = 20,
) -> pd.DataFrame:
    """Top publicaciones recientes con métricas (likes, comments, reach)."""
    data = _get(f"{ig_id}/media", {
        "fields": (
            "id,caption,media_type,timestamp,like_count,comments_count,"
            "insights.metric(reach,impressions,saved){values}"
        ),
        "limit": limit,
        "access_token": access_token,
    })
    posts = data.get("data", [])
    if not posts:
        return pd.DataFrame()

    rows = []
    for p in posts:
        insights = p.get("insights", {}).get("data", [])
        insight_map = {i["name"]: i["values"][0]["value"] for i in insights if i.get("values")}
        rows.append({
            "fecha": p.get("timestamp", "")[:10],
            "tipo": p.get("media_type", ""),
            "likes": p.get("like_count", 0),
            "comentarios": p.get("comments_count", 0),
            "alcance": insight_map.get("reach", 0),
            "impresiones": insight_map.get("impressions", 0),
            "guardados": insight_map.get("saved", 0),
            "caption": (p.get("caption") or "")[:120],
        })

    df = pd.DataFrame(rows)
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    return df.sort_values("fecha", ascending=False).reset_index(drop=True)


# ─── Ads (Meta Ads Manager) ───────────────────────────────────────────────────

_ADS_FIELDS = [
    "campaign_name",
    "adset_name",
    "impressions",
    "reach",
    "frequency",
    "clicks",
    "ctr",
    "cpc",
    "cpm",
    "cpp",
    "spend",
    "actions",
    "date_start",
    "date_stop",
]


def get_ad_accounts(access_token: str) -> list[dict]:
    """Lista las cuentas publicitarias accesibles con el token."""
    data = _get("me/adaccounts", {
        "fields": "id,name,account_status,currency",
        "access_token": access_token,
    })
    return data.get("data", [])


def get_ads_insights(
    ad_account_id: str,
    access_token: str,
    since: date,
    until: date,
    level: str = "campaign",     # campaign | adset | ad
    time_increment: int = 1,     # 1 = diario, 0 = acumulado
) -> pd.DataFrame:
    """Performance de anuncios. Devuelve DataFrame con KPIs de conversión y gasto.

    Args:
        ad_account_id: ID numérico de la cuenta (sin el prefijo 'act_').
        level: Nivel de agrupación: 'campaign', 'adset' o 'ad'.
        time_increment: 1 para series diarias, 0 para acumulado del período.
    """
    params: dict[str, Any] = {
        "fields": ",".join(_ADS_FIELDS),
        "time_range": json.dumps({
            "since": since.isoformat(),
            "until": until.isoformat(),
        }),
        "level": level,
        "time_increment": time_increment,
        "limit": 500,
        "access_token": access_token,
    }
    data = _get(f"act_{ad_account_id}/insights", params)
    rows = data.get("data", [])
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows)

    # Extraer conversiones (compras pixel) desde el campo 'actions'
    if "actions" in df.columns:
        def _conv(actions: Any) -> int:
            if not isinstance(actions, list):
                return 0
            for a in actions:
                if a.get("action_type") in (
                    "offsite_conversion.fb_pixel_purchase",
                    "purchase",
                ):
                    return int(float(a.get("value", 0)))
            return 0

        def _link_clicks(actions: Any) -> int:
            if not isinstance(actions, list):
                return 0
            for a in actions:
                if a.get("action_type") == "link_click":
                    return int(float(a.get("value", 0)))
            return 0

        df["conversiones"] = df["actions"].apply(_conv)
        df["link_clicks"] = df["actions"].apply(_link_clicks)
        df = df.drop(columns=["actions"])

    # Normalizar numéricos
    for col in ["impressions", "reach", "clicks", "spend", "ctr", "cpc", "cpm", "cpp", "frequency"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    # ROAS simple = conversiones / spend (si conversiones disponibles)
    if "conversiones" in df.columns and "spend" in df.columns:
        df["roas_aprox"] = df.apply(
            lambda r: round(r["conversiones"] / r["spend"], 2) if r["spend"] > 0 else 0,
            axis=1,
        )

    if "date_start" in df.columns:
        df["date_start"] = pd.to_datetime(df["date_start"], errors="coerce")

    return df.reset_index(drop=True)


def get_campaign_summary(
    ad_account_id: str,
    access_token: str,
    since: date,
    until: date,
) -> pd.DataFrame:
    """Resumen acumulado por campaña para el período dado."""
    return get_ads_insights(
        ad_account_id, access_token, since, until,
        level="campaign", time_increment=0,
    )
