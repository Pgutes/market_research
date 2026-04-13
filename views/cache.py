"""Utilidades de caché y historial compartidas entre todas las vistas."""
import json
import logging
import datetime
from pathlib import Path

import pandas as pd

_CACHE_PRECIOS   = Path("data/cache_precios.json")
_CACHE_POPULARES = Path("data/cache_populares.json")
_HISTORIAL_PATH  = Path("data/historial.json")


def guardar_cache(path: Path, data: dict) -> None:
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, default=str), encoding="utf-8")
    except Exception as exc:
        logging.warning("No se pudo guardar caché %s: %s", path, exc)


def cargar_cache(path: Path) -> dict | None:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        logging.warning("No se pudo leer caché %s: %s", path, exc)
    return None


def guardar_historial(entrada: dict) -> None:
    """Agrega una entrada al historial de análisis con timestamp."""
    try:
        historial = []
        if _HISTORIAL_PATH.exists():
            historial = json.loads(_HISTORIAL_PATH.read_text(encoding="utf-8"))
        entrada["fecha"] = datetime.datetime.now().isoformat(timespec="seconds")
        historial.append(entrada)
        _HISTORIAL_PATH.write_text(
            json.dumps(historial, ensure_ascii=False, default=str), encoding="utf-8"
        )
    except Exception as exc:
        logging.warning("No se pudo guardar historial: %s", exc)


def cargar_historial() -> list:
    try:
        if _HISTORIAL_PATH.exists():
            return json.loads(_HISTORIAL_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        logging.warning("No se pudo leer historial: %s", exc)
    return []


def init_session_cache(st) -> None:
    """Carga la caché persistida en st.session_state en el primer arranque."""
    if "cache_cargada" not in st.session_state:
        st.session_state["cache_cargada"] = True

        cache_p = cargar_cache(_CACHE_PRECIOS)
        if cache_p:
            st.session_state["df_comp"] = pd.DataFrame(cache_p.get("df_comp", []))
            st.session_state["df_all"]  = pd.DataFrame(cache_p.get("df_all", []))

        cache_pop = cargar_cache(_CACHE_POPULARES)
        if cache_pop:
            st.session_state["df_populares"] = pd.DataFrame(cache_pop.get("df_populares", []))
            st.session_state["df_maestra"]   = pd.DataFrame(cache_pop.get("df_maestra", []))
