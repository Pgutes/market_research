"""
shared_config.py — Constantes y utilidades compartidas entre scrapers
"""
import time
import logging
import requests

logger = logging.getLogger(__name__)

STOP_WORDS = {
    'eau', 'de', 'parfum', 'toilette', 'extrait', 'cologne', 'intense',
    'edp', 'edt', 'edc', 'spray', 'tester',
    'hombre', 'mujer', 'man', 'men', 'woman', 'women', 'pour',
    'homme', 'femme', 'for', 'him', 'her', 'unisex',
    'h', 'm', 'u',
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


def get_with_retry(
    url: str,
    headers: dict,
    timeout: int = 20,
    max_retries: int = 3,
    backoff_base: float = 2.0,
) -> requests.Response | None:
    """GET con reintentos exponenciales ante errores de red o 5xx/429."""
    for attempt in range(max_retries):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            if resp.status_code == 429:
                wait = backoff_base ** (attempt + 1)
                logger.warning("Rate limited en %s, esperando %.1fs", url, wait)
                time.sleep(wait)
                continue
            if resp.status_code >= 500:
                wait = backoff_base ** attempt
                logger.warning("HTTP %s en %s, reintento %d en %.1fs", resp.status_code, url, attempt + 1, wait)
                time.sleep(wait)
                continue
            return resp
        except requests.exceptions.Timeout:
            wait = backoff_base ** attempt
            logger.warning("Timeout en %s, reintento %d en %.1fs", url, attempt + 1, wait)
            time.sleep(wait)
        except requests.exceptions.RequestException as exc:
            logger.error("Error en %s: %s", url, exc)
            return None
    logger.error("Máximo de reintentos alcanzado para %s", url)
    return None
