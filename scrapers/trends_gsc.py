"""
Módulo para Google Trends (pytrends) y Google Search Console API.

Google Trends:  Sin autenticación, datos de tendencia relativa 0-100.
Google Search Console: requiere un JSON de credenciales de Service Account
    con permiso de lectura sobre la propiedad. El usuario sube el archivo
    desde la interfaz o coloca su path en GOOGLE_SA_JSON.
"""
from __future__ import annotations

import os
import json
import time
import logging
from pathlib import Path
from typing import Any

import pandas as pd

logger = logging.getLogger(__name__)

# ─── Google Trends ────────────────────────────────────────────────────────────

def _trends_client():
    from pytrends.request import TrendReq
    return TrendReq(hl="es-CL", tz=-180, timeout=(10, 25), retries=2, backoff_factor=0.5)


def trends_interes_tiempo(
    keywords: list[str],
    geo: str = "CL",
    timeframe: str = "today 12-m",
) -> pd.DataFrame:
    """
    Devuelve DataFrame con el interés relativo (0-100) de cada keyword
    a lo largo del tiempo.  Máximo 5 keywords por llamada (límite de Google).
    """
    if not keywords:
        return pd.DataFrame()
    kws = keywords[:5]
    try:
        pt = _trends_client()
        pt.build_payload(kws, cat=0, timeframe=timeframe, geo=geo, gprop="")
        df = pt.interest_over_time()
        if df.empty:
            return pd.DataFrame()
        df = df.drop(columns=["isPartial"], errors="ignore")
        df.index.name = "Fecha"
        df = df.reset_index()
        df["Fecha"] = pd.to_datetime(df["Fecha"]).dt.strftime("%Y-%m-%d")
        return df
    except Exception as exc:
        logger.warning("Google Trends error: %s", exc)
        return pd.DataFrame()


def trends_interes_por_region(
    keywords: list[str],
    geo: str = "CL",
    timeframe: str = "today 12-m",
    resolution: str = "REGION",
) -> pd.DataFrame:
    """Interés por región/ciudad dentro del país."""
    if not keywords:
        return pd.DataFrame()
    kws = keywords[:5]
    try:
        pt = _trends_client()
        pt.build_payload(kws, cat=0, timeframe=timeframe, geo=geo, gprop="")
        df = pt.interest_by_region(resolution=resolution, inc_low_vol=True, inc_geo_code=False)
        df = df.reset_index()
        return df
    except Exception as exc:
        logger.warning("Google Trends región error: %s", exc)
        return pd.DataFrame()


def trends_queries_relacionadas(
    keyword: str,
    geo: str = "CL",
    timeframe: str = "today 12-m",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Devuelve (top_queries, rising_queries) para una keyword.
    """
    try:
        pt = _trends_client()
        pt.build_payload([keyword], cat=0, timeframe=timeframe, geo=geo, gprop="")
        related = pt.related_queries()
        top    = related.get(keyword, {}).get("top",   pd.DataFrame())
        rising = related.get(keyword, {}).get("rising", pd.DataFrame())
        return top, rising
    except Exception as exc:
        logger.warning("Google Trends related error: %s", exc)
        return pd.DataFrame(), pd.DataFrame()


def trends_comparar_lotes(
    keywords: list[str],
    geo: str = "CL",
    timeframe: str = "today 12-m",
    delay: float = 1.5,
) -> pd.DataFrame:
    """
    Compara más de 5 keywords haciendo múltiples llamadas y normalizando
    con una keyword ancla común al primer keyword de la lista.
    Devuelve DataFrame con todas las keywords indexadas por fecha.
    """
    if not keywords:
        return pd.DataFrame()
    if len(keywords) <= 5:
        return trends_interes_tiempo(keywords, geo, timeframe)

    anchor = keywords[0]
    lotes  = [keywords[i : i + 4] for i in range(0, len(keywords), 4)]
    frames = []

    for lote in lotes:
        batch = [anchor] + [k for k in lote if k != anchor]
        df_b  = trends_interes_tiempo(batch, geo, timeframe)
        if df_b.empty:
            continue
        frames.append(df_b)
        time.sleep(delay)

    if not frames:
        return pd.DataFrame()

    base = frames[0].set_index("Fecha")
    for df_b in frames[1:]:
        df_b = df_b.set_index("Fecha")
        # Normalizar lote respecto al ancla
        if anchor in df_b.columns and anchor in base.columns:
            ratio = base[anchor].mean() / max(df_b[anchor].mean(), 1)
            for col in df_b.columns:
                if col != anchor:
                    base[col] = (df_b[col] * ratio).round(1)
        else:
            for col in df_b.columns:
                if col not in base.columns:
                    base[col] = df_b[col]

    return base.reset_index()


# ─── Google Search Console ────────────────────────────────────────────────────

def _gsc_service(credentials_info: dict):
    """Construye el servicio GSC a partir de un dict de Service Account JSON."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]
    creds  = service_account.Credentials.from_service_account_info(
        credentials_info, scopes=SCOPES
    )
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def gsc_consulta(
    credentials_info: dict,
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: list[str] | None = None,
    row_limit: int = 1000,
) -> pd.DataFrame:
    """
    Ejecuta una consulta a la Search Console API y devuelve un DataFrame.
    dimensions: lista de dimensiones, ej. ["query", "page", "country", "device"]
    """
    if dimensions is None:
        dimensions = ["query", "page"]
    try:
        service = _gsc_service(credentials_info)
        body = {
            "startDate":  start_date,
            "endDate":    end_date,
            "dimensions": dimensions,
            "rowLimit":   row_limit,
            "dataState":  "final",
        }
        resp = (
            service.searchanalytics()
            .query(siteUrl=site_url, body=body)
            .execute()
        )
        rows = resp.get("rows", [])
        if not rows:
            return pd.DataFrame()

        records = []
        for row in rows:
            keys   = row.get("keys", [])
            record = {dim: keys[i] if i < len(keys) else "" for i, dim in enumerate(dimensions)}
            record.update({
                "clicks":      row.get("clicks", 0),
                "impressions": row.get("impressions", 0),
                "ctr":         round(row.get("ctr", 0) * 100, 2),
                "position":    round(row.get("position", 0), 1),
            })
            records.append(record)
        return pd.DataFrame(records)
    except Exception as exc:
        logger.warning("GSC error: %s", exc)
        raise


def gsc_resumen_periodo(
    credentials_info: dict,
    site_url: str,
    start_date: str,
    end_date: str,
) -> dict[str, Any]:
    """Métricas globales del período: clicks totales, impresiones, CTR, posición media."""
    try:
        service = _gsc_service(credentials_info)
        body = {
            "startDate": start_date,
            "endDate":   end_date,
            "dimensions": ["date"],
            "rowLimit":   500,
        }
        resp  = service.searchanalytics().query(siteUrl=site_url, body=body).execute()
        rows  = resp.get("rows", [])
        if not rows:
            return {}
        df = pd.DataFrame([{
            "fecha":       r["keys"][0],
            "clicks":      r.get("clicks", 0),
            "impressions": r.get("impressions", 0),
            "ctr":         round(r.get("ctr", 0) * 100, 2),
            "position":    round(r.get("position", 0), 1),
        } for r in rows])
        return {
            "clicks_total":      int(df["clicks"].sum()),
            "impresiones_total": int(df["impressions"].sum()),
            "ctr_promedio":      round(df["ctr"].mean(), 2),
            "posicion_media":    round(df["position"].mean(), 1),
            "df_por_dia":        df,
        }
    except Exception as exc:
        logger.warning("GSC resumen error: %s", exc)
        raise
