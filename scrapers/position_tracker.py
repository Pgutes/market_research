"""Position Tracker — DataForSEO SERP API + almacenamiento local en JSON.

Endpoint: POST /v3/serp/google/organic/live/regular
Coste: ~$0.002 por keyword (DataForSEO).

Almacenamiento: data/rank_tracker.json
Formato:
{
  "<domain>": {
    "keywords": ["keyword 1", "keyword 2"],
    "location_code": 2152,
    "language_code": "es",
    "history": [
      {
        "date": "2026-04-15T10:30:00",
        "results": [
          {"keyword": "keyword 1", "position": 3, "url": "...", "title": "..."},
          {"keyword": "keyword 2", "position": null}
        ]
      }
    ]
  }
}
"""

from __future__ import annotations

import base64
import json
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import requests

_BASE = "https://api.dataforseo.com"
_TIMEOUT = 30
_RANK_FILE = Path("data/rank_tracker.json")

logger = logging.getLogger(__name__)


class RankTrackerError(Exception):
    """Error del position tracker."""


# ─── Auth ─────────────────────────────────────────────────────────────────────

def _headers(login: str, password: str) -> dict:
    token = base64.b64encode(f"{login}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


# ─── SERP check ───────────────────────────────────────────────────────────────

def check_position(
    keyword: str,
    target_domain: str,
    login: str,
    password: str,
    location_code: int = 2152,
    language_code: str = "es",
    depth: int = 100,
) -> dict:
    """Chequea la posición de target_domain para una keyword.

    Devuelve dict con: keyword, position (None si no aparece en top depth),
    url, title, total_results.
    """
    payload = [{
        "keyword": keyword,
        "location_code": location_code,
        "language_code": language_code,
        "device": "desktop",
        "os": "windows",
        "depth": depth,
    }]

    url = f"{_BASE}/v3/serp/google/organic/live/regular"
    try:
        resp = requests.post(
            url,
            json=payload,
            headers=_headers(login, password),
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
    except requests.exceptions.HTTPError as exc:
        try:
            body = exc.response.json()
            msg = body.get("status_message", str(exc))
            raise RankTrackerError(f"HTTP {exc.response.status_code} — {msg}") from exc
        except (ValueError, AttributeError):
            raise RankTrackerError(str(exc)) from exc
    except requests.exceptions.RequestException as exc:
        raise RankTrackerError(f"Error de red: {exc}") from exc

    data = resp.json()
    tasks = data.get("tasks", [])
    if not tasks:
        return {"keyword": keyword, "position": None, "url": None, "title": None, "total_results": 0}

    task = tasks[0]
    if task.get("status_code") not in (20000, None):
        raise RankTrackerError(f"[{task.get('status_code')}] {task.get('status_message')}")

    results = task.get("result", [])
    items = results[0].get("items", []) if results else []
    total_results = results[0].get("se_results_count", 0) if results else 0

    target_clean = target_domain.replace("https://", "").replace("http://", "").replace("www.", "").rstrip("/")

    for item in items:
        if item.get("type") != "organic":
            continue
        item_domain = (item.get("domain") or "").replace("www.", "")
        if target_clean in item_domain or item_domain in target_clean:
            return {
                "keyword": keyword,
                "position": item.get("rank_group"),
                "url": item.get("url", ""),
                "title": item.get("title", ""),
                "total_results": total_results,
            }

    return {"keyword": keyword, "position": None, "url": None, "title": None, "total_results": total_results}


def batch_check(
    keywords: list[str],
    target_domain: str,
    login: str,
    password: str,
    location_code: int = 2152,
    language_code: str = "es",
    delay: float = 1.0,
    callback=None,
) -> pd.DataFrame:
    """Chequea posición para una lista de keywords.

    Args:
        delay: Segundos entre llamadas para no saturar la API.
        callback: Función opcional (keyword, idx, total) para reportar progreso.

    Returns:
        DataFrame con columnas: keyword, position, url, title, total_results.
    """
    results = []
    for i, kw in enumerate(keywords):
        if callback:
            callback(kw, i + 1, len(keywords))
        try:
            result = check_position(kw, target_domain, login, password, location_code, language_code)
            results.append(result)
        except RankTrackerError as e:
            logger.warning("Error chequeando '%s': %s", kw, e)
            results.append({"keyword": kw, "position": None, "url": None, "title": None, "total_results": 0})
        if i < len(keywords) - 1:
            time.sleep(delay)

    df = pd.DataFrame(results)
    if "position" in df.columns:
        df["position"] = pd.to_numeric(df["position"], errors="coerce")
    return df


# ─── Almacenamiento local ─────────────────────────────────────────────────────

def _load_store() -> dict:
    if _RANK_FILE.exists():
        try:
            return json.loads(_RANK_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_store(store: dict) -> None:
    _RANK_FILE.parent.mkdir(exist_ok=True)
    _RANK_FILE.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")


def get_tracked_keywords(domain: str) -> list[str]:
    """Devuelve la lista de keywords guardadas para el dominio."""
    store = _load_store()
    return store.get(domain, {}).get("keywords", [])


def set_tracked_keywords(domain: str, keywords: list[str], location_code: int = 2152, language_code: str = "es") -> None:
    """Guarda la lista de keywords rastreadas para el dominio."""
    store = _load_store()
    entry = store.setdefault(domain, {"keywords": [], "location_code": location_code, "language_code": language_code, "history": []})
    entry["keywords"] = sorted(set(k.strip() for k in keywords if k.strip()))
    entry["location_code"] = location_code
    entry["language_code"] = language_code
    _save_store(store)


def save_snapshot(domain: str, df: pd.DataFrame) -> None:
    """Guarda un snapshot de posiciones en el historial local."""
    store = _load_store()
    entry = store.setdefault(domain, {"keywords": [], "location_code": 2152, "language_code": "es", "history": []})

    snapshot: dict[str, Any] = {
        "date": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "results": [],
    }
    for _, row in df.iterrows():
        pos = row.get("position")
        snapshot["results"].append({
            "keyword": row.get("keyword", ""),
            "position": None if pd.isna(pos) else int(pos),
            "url": row.get("url") or None,
            "title": row.get("title") or None,
        })
    entry["history"].append(snapshot)
    _save_store(store)


def load_history(domain: str) -> pd.DataFrame:
    """Carga el historial de posiciones como DataFrame.

    Columnas: date, keyword, position (NaN = no aparece en top 100).
    """
    store = _load_store()
    entry = store.get(domain, {})
    history = entry.get("history", [])
    if not history:
        return pd.DataFrame(columns=["date", "keyword", "position"])

    rows = []
    for snapshot in history:
        dt = snapshot.get("date", "")
        for r in snapshot.get("results", []):
            rows.append({
                "date": pd.to_datetime(dt, errors="coerce"),
                "keyword": r.get("keyword", ""),
                "position": r.get("position"),  # None → NaN en pandas
            })

    df = pd.DataFrame(rows)
    df["position"] = pd.to_numeric(df["position"], errors="coerce")
    return df


def get_latest_positions(domain: str) -> pd.DataFrame:
    """Posiciones del último snapshot para el dominio."""
    store = _load_store()
    entry = store.get(domain, {})
    history = entry.get("history", [])
    if not history:
        return pd.DataFrame()

    last = history[-1]
    rows = []
    for r in last.get("results", []):
        rows.append({
            "keyword": r.get("keyword", ""),
            "posición": r.get("position"),
            "url": r.get("url") or "—",
            "title": (r.get("title") or "")[:80],
            "fecha": last.get("date", "")[:10],
        })
    df = pd.DataFrame(rows)
    df["posición"] = pd.to_numeric(df["posición"], errors="coerce")
    return df.sort_values("posición", na_position="last").reset_index(drop=True)
