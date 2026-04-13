"""TikTok API — Marketing API v1.3 (Ads) + Content API v2 (Orgánico).

──────────────────────────────────────────────────────────────────────────────
MARKETING API (anuncios):
  Credenciales:
    - app_id          → TikTok Ads Manager → Apps → crear app Business
    - app_secret      → ídem
    - access_token    → generado via OAuth o directamente en la app (ver docs)
    - advertiser_id   → TikTok Ads Manager → esquina superior derecha

  Base URL: https://business-api.tiktok.com/open_api/v1.3/

──────────────────────────────────────────────────────────────────────────────
CONTENT API (contenido orgánico):
  Credenciales:
    - client_key      → developers.tiktok.com → tu App → Client Key
    - client_secret   → ídem → Client Secret
    - access_token    → generado via OAuth (Login Kit) con scopes:
                        user.info.basic, video.list, video.publish (si aplica)
                        Ver: https://developers.tiktok.com/doc/login-kit-web

  Base URL: https://open.tiktokapis.com/v2/

──────────────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pandas as pd
import requests

_MKT_BASE = "https://business-api.tiktok.com/open_api/v1.3"
_CONTENT_BASE = "https://open.tiktokapis.com/v2"

# ─────────────────────────────────────────────────────────────────────────────


class TikTokError(Exception):
    """Error devuelto por cualquiera de las APIs de TikTok."""


# ─── Helpers de red ───────────────────────────────────────────────────────────

def _mkt_get(path: str, params: dict[str, Any], access_token: str) -> dict:
    """GET autenticado a la Marketing API."""
    url = f"{_MKT_BASE}/{path.lstrip('/')}"
    headers = {"Access-Token": access_token}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=30)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        try:
            body = exc.response.json()
            msg = body.get("message", str(exc))
            raise TikTokError(f"HTTP {exc.response.status_code} — {msg}") from exc
        except (ValueError, AttributeError):
            raise TikTokError(str(exc)) from exc
    except requests.exceptions.RequestException as exc:
        raise TikTokError(f"Error de red: {exc}") from exc

    data = resp.json()
    code = data.get("code", 0)
    if code != 0:
        raise TikTokError(f"[{code}] {data.get('message', 'Error desconocido')}")
    return data.get("data", {})


def _content_post(path: str, payload: dict, access_token: str, fields: str = "") -> dict:
    """POST autenticado a la Content API v2."""
    url = f"{_CONTENT_BASE}/{path.lstrip('/')}"
    params = {"fields": fields} if fields else {}
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
    }
    try:
        resp = requests.post(url, params=params, json=payload, headers=headers, timeout=30)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        try:
            body = exc.response.json()
            err = body.get("error", {})
            msg = err.get("message", str(exc))
            raise TikTokError(f"HTTP {exc.response.status_code} — {msg}") from exc
        except (ValueError, AttributeError):
            raise TikTokError(str(exc)) from exc
    except requests.exceptions.RequestException as exc:
        raise TikTokError(f"Error de red: {exc}") from exc

    data = resp.json()
    if data.get("error", {}).get("code", "ok") != "ok":
        err = data["error"]
        raise TikTokError(f"[{err.get('code')}] {err.get('message')}")
    return data.get("data", {})


def _content_get(path: str, params: dict, access_token: str) -> dict:
    """GET autenticado a la Content API v2."""
    url = f"{_CONTENT_BASE}/{path.lstrip('/')}"
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=30)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        try:
            body = exc.response.json()
            err = body.get("error", {})
            msg = err.get("message", str(exc))
            raise TikTokError(f"HTTP {exc.response.status_code} — {msg}") from exc
        except (ValueError, AttributeError):
            raise TikTokError(str(exc)) from exc
    except requests.exceptions.RequestException as exc:
        raise TikTokError(f"Error de red: {exc}") from exc

    data = resp.json()
    if data.get("error", {}).get("code", "ok") != "ok":
        err = data["error"]
        raise TikTokError(f"[{err.get('code')}] {err.get('message')}")
    return data.get("data", {})


# ─────────────────────────────────────────────────────────────────────────────
# MARKETING API — Cuenta y Campañas
# ─────────────────────────────────────────────────────────────────────────────

def get_advertiser_info(advertiser_id: str, access_token: str) -> dict:
    """Información básica de la cuenta de anunciante."""
    data = _mkt_get("advertiser/info/", {
        "advertiser_ids": f'["{advertiser_id}"]',
    }, access_token)
    items = data.get("list", [])
    return items[0] if items else {}


def _mkt_report(
    advertiser_id: str,
    access_token: str,
    data_level: str,   # AUCTION_CAMPAIGN | AUCTION_ADGROUP | AUCTION_AD
    since: date,
    until: date,
    dimensions: list[str],
    metrics: list[str],
    page_size: int = 200,
) -> list[dict]:
    """Llamada genérica al endpoint de reportes integrados de Marketing API."""
    import json

    params: dict[str, Any] = {
        "advertiser_id": advertiser_id,
        "report_type": "BASIC",
        "data_level": data_level,
        "dimensions": json.dumps(dimensions),
        "metrics": json.dumps(metrics),
        "start_date": since.isoformat(),
        "end_date": until.isoformat(),
        "page_size": page_size,
        "page": 1,
    }

    all_rows: list[dict] = []
    while True:
        data = _mkt_get("report/integrated/get/", params, access_token)
        rows = data.get("list", [])
        all_rows.extend(rows)
        page_info = data.get("page_info", {})
        total_pages = page_info.get("total_page", 1)
        current_page = params["page"]
        if current_page >= total_pages:
            break
        params["page"] = current_page + 1

    return all_rows


_COMMON_METRICS = [
    "spend", "impressions", "clicks", "ctr", "cpc", "cpm",
    "reach", "frequency",
    "conversion", "cost_per_conversion", "conversion_rate",
    "video_play_actions", "video_watched_2s", "video_watched_6s",
    "video_views_p25", "video_views_p50", "video_views_p75", "video_views_p100",
]


def get_campaign_performance(
    advertiser_id: str,
    access_token: str,
    since: date,
    until: date,
) -> pd.DataFrame:
    """Rendimiento por campaña."""
    rows = _mkt_report(
        advertiser_id, access_token,
        "AUCTION_CAMPAIGN", since, until,
        dimensions=["campaign_id", "campaign_name"],
        metrics=_COMMON_METRICS,
    )
    return _rows_to_df(rows, name_key="campaign_name", extra_keys=["campaign_id"])


def get_adgroup_performance(
    advertiser_id: str,
    access_token: str,
    since: date,
    until: date,
) -> pd.DataFrame:
    """Rendimiento por grupo de anuncios."""
    rows = _mkt_report(
        advertiser_id, access_token,
        "AUCTION_ADGROUP", since, until,
        dimensions=["adgroup_id", "adgroup_name", "campaign_name"],
        metrics=_COMMON_METRICS,
    )
    return _rows_to_df(rows, name_key="adgroup_name", extra_keys=["campaign_name", "adgroup_id"])


def get_daily_performance(
    advertiser_id: str,
    access_token: str,
    since: date,
    until: date,
) -> pd.DataFrame:
    """Métricas diarias agregadas de toda la cuenta."""
    rows = _mkt_report(
        advertiser_id, access_token,
        "AUCTION_CAMPAIGN", since, until,
        dimensions=["stat_time_day"],
        metrics=_COMMON_METRICS,
    )
    if not rows:
        return pd.DataFrame()

    records = []
    for r in rows:
        dims = r.get("dimensions", {})
        m = r.get("metrics", {})
        records.append({
            "fecha": dims.get("stat_time_day", "")[:10],
            **_extract_metrics(m),
        })

    df = pd.DataFrame(records)
    if "fecha" in df.columns:
        df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    return df.sort_values("fecha").reset_index(drop=True)


def _extract_metrics(m: dict) -> dict:
    def _f(v) -> float:
        try:
            return float(v or 0)
        except (TypeError, ValueError):
            return 0.0

    spend = _f(m.get("spend"))
    conv = _f(m.get("conversion"))
    roas = round(_f(m.get("conversion_rate")), 4)  # TikTok llama "conversion_rate" al ROAS
    # Calcular ROAS real si hay spend
    # TikTok no expone directamente el valor de conversión, usamos conversion_rate como proxy

    return {
        "gasto": round(spend, 2),
        "impresiones": int(_f(m.get("impressions"))),
        "clics": int(_f(m.get("clicks"))),
        "ctr_%": round(_f(m.get("ctr")), 2),
        "cpc": round(_f(m.get("cpc")), 2),
        "cpm": round(_f(m.get("cpm")), 2),
        "alcance": int(_f(m.get("reach"))),
        "frecuencia": round(_f(m.get("frequency")), 2),
        "conversiones": round(conv, 1),
        "cpa": round(_f(m.get("cost_per_conversion")), 2),
        "video_plays": int(_f(m.get("video_play_actions"))),
        "watch_2s": int(_f(m.get("video_watched_2s"))),
        "watch_6s": int(_f(m.get("video_watched_6s"))),
        "view_100%": int(_f(m.get("video_views_p100"))),
    }


def _rows_to_df(
    rows: list[dict],
    name_key: str,
    extra_keys: list[str] | None = None,
) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    records = []
    for r in rows:
        dims = r.get("dimensions", {})
        m = r.get("metrics", {})
        record = {"nombre": dims.get(name_key, "—")}
        for k in (extra_keys or []):
            if k != name_key:
                record[k] = dims.get(k, "—")
        record.update(_extract_metrics(m))
        records.append(record)
    df = pd.DataFrame(records)
    return df.sort_values("gasto", ascending=False).reset_index(drop=True)


# ─────────────────────────────────────────────────────────────────────────────
# CONTENT API v2 — Perfil + Videos orgánicos
# ─────────────────────────────────────────────────────────────────────────────

_USER_FIELDS = "open_id,union_id,avatar_url,display_name,bio_description,profile_deep_link,is_verified,follower_count,following_count,likes_count,video_count"
_VIDEO_FIELDS = "id,title,video_description,duration,cover_image_url,share_url,embed_link,like_count,comment_count,share_count,view_count,create_time"


def get_user_info(access_token: str) -> dict:
    """Perfil del usuario autenticado (Content API v2)."""
    data = _content_get("user/info/", {"fields": _USER_FIELDS}, access_token)
    return data.get("user", {})


def get_user_videos(
    access_token: str,
    max_videos: int = 20,
) -> pd.DataFrame:
    """Lista de videos del usuario con métricas (likes, comments, shares, views)."""
    payload: dict[str, Any] = {
        "max_count": min(max_videos, 20),
    }
    all_videos: list[dict] = []
    cursor: int | None = None

    while len(all_videos) < max_videos:
        if cursor is not None:
            payload["cursor"] = cursor

        data = _content_post(
            "video/list/",
            payload,
            access_token,
            fields=_VIDEO_FIELDS,
        )
        videos = data.get("videos", [])
        all_videos.extend(videos)

        if not data.get("has_more", False):
            break
        cursor = data.get("cursor")
        if cursor is None:
            break

    if not all_videos:
        return pd.DataFrame()

    records = []
    for v in all_videos[:max_videos]:
        records.append({
            "fecha": pd.to_datetime(v.get("create_time", 0), unit="s", errors="coerce"),
            "título": v.get("title") or v.get("video_description", "")[:80],
            "duración_s": v.get("duration", 0),
            "vistas": int(v.get("view_count", 0)),
            "likes": int(v.get("like_count", 0)),
            "comentarios": int(v.get("comment_count", 0)),
            "compartidos": int(v.get("share_count", 0)),
            "url": v.get("share_url", ""),
        })

    df = pd.DataFrame(records)
    return df.sort_values("vistas", ascending=False).reset_index(drop=True)
