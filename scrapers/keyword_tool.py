"""
keyword_tool.py — Volúmenes de keywords via DataForSEO Labs API + Keyword Gap.

DataForSEO: https://dataforseo.com/apis/keywords-data-api
- Endpoint volúmenes: /v3/keywords_data/google_ads/search_volume/live
- Endpoint ideas:     /v3/dataforseo_labs/google/keyword_ideas/live
- Credenciales: login (email) + password (API password)
- Costo orientativo: ~$0.002 por keyword

Sin credenciales DataForSEO el módulo sigue funcionando para Keyword Gap
extrayendo keywords de los títulos/headings de páginas de competidores
(no requiere ninguna API).
"""
from __future__ import annotations

import base64
import logging
import re
import time
from urllib.parse import urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

DATAFORSEO_BASE = "https://api.dataforseo.com"
TIMEOUT = 25

_HEADERS_SCRAPER = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-CL,es;q=0.9",
}

_STOP_ES = {
    "de", "la", "el", "en", "y", "a", "los", "las", "del", "con",
    "por", "para", "su", "un", "una", "que", "es", "al", "se", "más",
    "como", "sus", "te", "lo", "le", "si", "no", "mi", "me", "tu",
    "nos", "os", "son", "fue", "ser", "hay", "ver", "sin",
}


# ─── DataForSEO helpers ───────────────────────────────────────────────────────

def _dfs_headers(login: str, password: str) -> dict:
    token = base64.b64encode(f"{login}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}


def dfs_keyword_volumes(
    keywords: list[str],
    login: str,
    password: str,
    location_code: int = 2152,   # 2152=Chile, 2032=Argentina, 2484=México
    language_code: str = "es",
) -> pd.DataFrame:
    """
    Devuelve DataFrame con volumen mensual, dificultad y CPC para cada keyword.
    DataForSEO acepta hasta 1 000 keywords por request.
    """
    if not keywords or not login or not password:
        return pd.DataFrame()

    kws = list(dict.fromkeys(k.strip().lower() for k in keywords if k.strip()))[:1000]

    payload = [
        {
            "keywords":       kws,
            "location_code":  location_code,
            "language_code":  language_code,
            "search_partners": False,
        }
    ]

    resp = requests.post(
        f"{DATAFORSEO_BASE}/v3/keywords_data/google_ads/search_volume/live",
        headers=_dfs_headers(login, password),
        json=payload,
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()

    tasks = data.get("tasks", [])
    if not tasks:
        return pd.DataFrame()

    status_code = tasks[0].get("status_code")
    if status_code and status_code != 20000:
        msg = tasks[0].get("status_message", "Error DataForSEO")
        raise ValueError(f"DataForSEO error {status_code}: {msg}")

    result = tasks[0].get("result") or []
    rows = []
    for item in result:
        rows.append({
            "Keyword":         item.get("keyword", ""),
            "Volumen Mensual": item.get("search_volume", 0) or 0,
            "CPC (USD)":       round(item.get("cpc", 0) or 0, 2),
            "Competencia":     item.get("competition_level", item.get("competition", "")),
            "Dificultad":      item.get("keyword_difficulty", 0) or 0,
        })

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("Volumen Mensual", ascending=False).reset_index(drop=True)
    return df


def dfs_keyword_ideas(
    seed_keywords: list[str],
    login: str,
    password: str,
    location_code: int = 2152,
    language_code: str = "es",
    limit: int = 200,
) -> pd.DataFrame:
    """
    Genera ideas de keywords a partir de seeds usando DataForSEO Labs.
    """
    if not seed_keywords or not login or not password:
        return pd.DataFrame()

    payload = [
        {
            "keywords":      seed_keywords[:20],
            "location_code": location_code,
            "language_code": language_code,
            "limit":         limit,
            "filters":       [["keyword_info.search_volume", ">", 0]],
            "order_by":      ["keyword_info.search_volume,desc"],
        }
    ]

    resp = requests.post(
        f"{DATAFORSEO_BASE}/v3/dataforseo_labs/google/keyword_ideas/live",
        headers=_dfs_headers(login, password),
        json=payload,
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    data = resp.json()

    tasks = data.get("tasks", [])
    if not tasks:
        return pd.DataFrame()

    status_code = tasks[0].get("status_code")
    if status_code and status_code != 20000:
        msg = tasks[0].get("status_message", "Error DataForSEO")
        raise ValueError(f"DataForSEO error {status_code}: {msg}")

    rows = []
    for task_result in (tasks[0].get("result") or []):
        for item in (task_result.get("items") or []):
            ki = item.get("keyword_info", {})
            rows.append({
                "Keyword":         item.get("keyword", ""),
                "Volumen Mensual": ki.get("search_volume", 0) or 0,
                "CPC (USD)":       round(ki.get("cpc", 0) or 0, 2),
                "Competencia":     ki.get("competition_level", ""),
                "Dificultad":      item.get("keyword_difficulty", 0) or 0,
            })

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.drop_duplicates("Keyword").sort_values(
            "Volumen Mensual", ascending=False
        ).reset_index(drop=True)
    return df


# ─── Keyword Gap (sin API externa) ───────────────────────────────────────────

def _extraer_keywords_pagina(url: str, session: requests.Session) -> set[str]:
    """
    Extrae términos clave de una URL de competidor:
    título, meta description, keywords meta, H1–H3.
    Devuelve un set de frases limpias (1-4 palabras).
    """
    try:
        resp = session.get(url, timeout=15, allow_redirects=True)
        if resp.status_code != 200:
            return set()
        soup = BeautifulSoup(resp.text, "lxml")
    except Exception as exc:
        logger.warning("_extraer_keywords_pagina %s: %s", url, exc)
        return set()

    textos: list[str] = []

    tag_title = soup.find("title")
    if tag_title:
        textos.append(tag_title.get_text(strip=True))

    meta_kw = soup.find("meta", attrs={"name": re.compile(r"^keywords$", re.I)})
    if meta_kw:
        content = meta_kw.get("content", "")
        textos.extend([k.strip() for k in content.split(",") if k.strip()])

    meta_desc = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if meta_desc:
        textos.append(meta_desc.get("content", "").strip())

    for tag in ["h1", "h2", "h3"]:
        for h in soup.find_all(tag):
            textos.append(h.get_text(strip=True))

    keywords: set[str] = set()
    for texto in textos:
        texto_clean = texto.lower().strip()
        if not texto_clean:
            continue

        # Frase completa si es corta (2-6 palabras)
        palabras_frase = texto_clean.split()
        if 2 <= len(palabras_frase) <= 6:
            keywords.add(texto_clean)

        # Tokens limpios
        tokens = [
            w for w in re.findall(r"[a-záéíóúüñ]+", texto_clean)
            if len(w) >= 3 and w not in _STOP_ES
        ]

        for i, tok in enumerate(tokens):
            keywords.add(tok)
            if i + 1 < len(tokens):
                keywords.add(f"{tok} {tokens[i+1]}")
            if i + 2 < len(tokens):
                keywords.add(f"{tok} {tokens[i+1]} {tokens[i+2]}")

    # Filtrar tokens demasiado cortos
    return {k for k in keywords if len(k) >= 4}


def keyword_gap(
    urls_competidores: dict[str, str],  # nombre → URL
    mis_keywords: set[str],             # keywords propias (de GSC u otras fuentes)
    delay: float = 0.8,
    callback=None,
) -> pd.DataFrame:
    """
    Scrape las URLs de los competidores, extrae sus keywords objetivo
    y devuelve las que no están en tus propias keywords.

    Devuelve DataFrame con columnas: Keyword, N Fuentes, Competidores.
    """
    session = requests.Session()
    session.headers.update(_HEADERS_SCRAPER)

    keywords_por_comp: dict[str, set[str]] = {}
    total = len(urls_competidores)
    for i, (nombre, url) in enumerate(urls_competidores.items()):
        if callback:
            callback(nombre, i + 1, total)
        kws = _extraer_keywords_pagina(url, session)
        keywords_por_comp[nombre] = kws
        logger.info("Gap — %s: %d keywords extraídas", nombre, len(kws))
        if i < total - 1:
            time.sleep(delay)

    mis_kws_lower = {k.lower().strip() for k in mis_keywords}

    conteo: dict[str, list[str]] = {}
    for nombre, kws in keywords_por_comp.items():
        for kw in kws:
            if kw not in mis_kws_lower:
                conteo.setdefault(kw, []).append(nombre)

    if not conteo:
        return pd.DataFrame()

    rows = [
        {
            "Keyword":      kw,
            "N Fuentes":   len(comps),
            "Competidores": ", ".join(comps),
        }
        for kw, comps in conteo.items()
    ]
    df = (
        pd.DataFrame(rows)
        .sort_values(["N Fuentes", "Keyword"], ascending=[False, True])
        .reset_index(drop=True)
    )
    return df
