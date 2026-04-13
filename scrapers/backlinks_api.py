"""DataForSEO Backlinks API v3.

Endpoints utilizados:
  POST /v3/backlinks/summary/live          → Resumen del dominio (rank, totales)
  POST /v3/backlinks/backlinks/live        → Lista de backlinks
  POST /v3/backlinks/referring_domains/live → Dominios referentes
  POST /v3/backlinks/anchors/live          → Textos ancla

Credenciales: las mismas de DataForSEO (login/password) que usa keyword_tool.py.
Coste orientativo: ~$0.002 por consulta.
"""

from __future__ import annotations

import base64
from typing import Any

import pandas as pd
import requests

_BASE = "https://api.dataforseo.com"
_TIMEOUT = 30


class BacklinksError(Exception):
    """Error devuelto por la API de backlinks."""


def _headers(login: str, password: str) -> dict:
    token = base64.b64encode(f"{login}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


def _post(endpoint: str, payload: list[dict], login: str, password: str) -> dict:
    url = f"{_BASE}{endpoint}"
    try:
        resp = requests.post(url, json=payload, headers=_headers(login, password), timeout=_TIMEOUT)
        resp.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        try:
            body = exc.response.json()
            msg = body.get("status_message", str(exc))
            raise BacklinksError(f"HTTP {exc.response.status_code} — {msg}") from exc
        except (ValueError, AttributeError):
            raise BacklinksError(str(exc)) from exc
    except requests.exceptions.RequestException as exc:
        raise BacklinksError(f"Error de red: {exc}") from exc

    data = resp.json()
    if data.get("status_code") not in (20000, None):
        raise BacklinksError(f"[{data.get('status_code')}] {data.get('status_message')}")

    tasks = data.get("tasks", [])
    if not tasks:
        return {}
    task = tasks[0]
    task_code = task.get("status_code")
    if task_code not in (20000, None):
        raise BacklinksError(f"[{task_code}] {task.get('status_message')}")
    results = task.get("result", [])
    return results[0] if results else {}


# ─── Resumen del dominio ──────────────────────────────────────────────────────

def get_domain_summary(
    target: str,
    login: str,
    password: str,
    include_subdomains: bool = True,
) -> dict:
    """Devuelve un resumen del perfil de backlinks del dominio/URL.

    Claves relevantes del resultado:
      rank, backlinks, referring_domains, referring_ips,
      broken_backlinks, broken_pages,
      referring_domains_nofollow, dofollow_backlinks,
      referring_main_domains, spam_score.
    """
    payload = [{
        "target": target,
        "include_subdomains": include_subdomains,
    }]
    return _post("/v3/backlinks/summary/live", payload, login, password)


# ─── Lista de backlinks ───────────────────────────────────────────────────────

def get_backlinks(
    target: str,
    login: str,
    password: str,
    limit: int = 100,
    include_subdomains: bool = True,
    mode: str = "as_is",        # as_is | one_per_domain | one_per_anchor
    dofollow_only: bool = False,
) -> pd.DataFrame:
    """Lista de backlinks hacia el dominio.

    Columnas: url_from, domain_from, domain_from_rank, anchor,
              dofollow, url_to, first_seen, last_seen, is_broken, item_type.
    """
    filters: list[Any] = []
    if dofollow_only:
        filters = [["dofollow", "=", True]]

    payload: list[dict[str, Any]] = [{
        "target": target,
        "limit": min(limit, 1000),
        "include_subdomains": include_subdomains,
        "mode": mode,
        "order_by": ["domain_from_rank,desc"],
    }]
    if filters:
        payload[0]["filters"] = filters

    result = _post("/v3/backlinks/backlinks/live", payload, login, password)
    items = result.get("items", [])
    if not items:
        return pd.DataFrame()

    records = []
    for item in items:
        records.append({
            "url_from": item.get("url_from", ""),
            "domain_from": item.get("domain_from", ""),
            "domain_rank": item.get("domain_from_rank", 0),
            "anchor": item.get("anchor", ""),
            "dofollow": item.get("dofollow", False),
            "url_to": item.get("url_to", ""),
            "tipo": item.get("item_type", ""),
            "first_seen": (item.get("first_seen") or "")[:10],
            "last_seen": (item.get("last_seen") or "")[:10],
            "roto": item.get("is_broken", False),
        })
    return pd.DataFrame(records)


# ─── Dominios referentes ──────────────────────────────────────────────────────

def get_referring_domains(
    target: str,
    login: str,
    password: str,
    limit: int = 100,
    include_subdomains: bool = True,
) -> pd.DataFrame:
    """Dominios que enlazan al target.

    Columnas: domain, rank, backlinks, dofollow, country, first_seen, last_seen.
    """
    payload = [{
        "target": target,
        "limit": min(limit, 1000),
        "include_subdomains": include_subdomains,
        "order_by": ["rank,desc"],
    }]
    result = _post("/v3/backlinks/referring_domains/live", payload, login, password)
    items = result.get("items", [])
    if not items:
        return pd.DataFrame()

    records = []
    for item in items:
        records.append({
            "dominio": item.get("domain", ""),
            "rank": item.get("rank", 0),
            "backlinks": item.get("backlinks", 0),
            "dofollow": item.get("dofollow", 0),
            "país": item.get("country", ""),
            "first_seen": (item.get("first_seen") or "")[:10],
            "last_seen": (item.get("last_seen") or "")[:10],
        })
    return pd.DataFrame(records)


# ─── Textos ancla ─────────────────────────────────────────────────────────────

def get_anchors(
    target: str,
    login: str,
    password: str,
    limit: int = 50,
    include_subdomains: bool = True,
) -> pd.DataFrame:
    """Textos ancla más usados al enlazar al target.

    Columnas: anchor, backlinks, dofollow, referring_domains, first_seen, last_seen.
    """
    payload = [{
        "target": target,
        "limit": min(limit, 1000),
        "include_subdomains": include_subdomains,
        "order_by": ["backlinks,desc"],
    }]
    result = _post("/v3/backlinks/anchors/live", payload, login, password)
    items = result.get("items", [])
    if not items:
        return pd.DataFrame()

    records = []
    for item in items:
        records.append({
            "anchor": item.get("anchor", "(sin texto)"),
            "backlinks": item.get("backlinks", 0),
            "dofollow": item.get("dofollow", 0),
            "dominios_ref": item.get("referring_domains", 0),
            "first_seen": (item.get("first_seen") or "")[:10],
            "last_seen": (item.get("last_seen") or "")[:10],
        })
    return pd.DataFrame(records)
