"""
site_crawler.py — Crawler profundo de sitio + Google PageSpeed Insights.

Crawl BFS hasta max_pages URLs del mismo dominio.
Por cada URL analiza:
  - Status HTTP, cadena de redirecciones
  - Title, meta description (detección de duplicados cross-site)
  - Canonical URL (y si está rota)
  - Hreflang (y si falta x-default)
  - Meta robots / noindex
  - H1 (count + texto)
  - Structured data JSON-LD (tipos)
  - Imágenes sin alt
  - Links internos (grafo)
  - Profundidad de rastreo

Google PageSpeed Insights (gratuito, no requiere clave):
  - Performance score 0-100
  - LCP, FCP, TTFB, TBT (ms) y CLS
  - Top oportunidades de mejora
"""
from __future__ import annotations

import json
import logging
import re
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

TIMEOUT     = 15
PSI_BASE    = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-CL,es;q=0.9",
}


# ─── Dataclasses ─────────────────────────────────────────────────────────────

@dataclass
class PaginaCrawl:
    url: str
    status_code: int = 0
    url_final: str = ""
    redirect_count: int = 0
    title: str = ""
    meta_desc: str = ""
    canonical: str = ""
    hreflang: list[tuple[str, str]] = field(default_factory=list)   # [(lang, url)]
    meta_robots: str = ""
    noindex: bool = False
    h1_count: int = 0
    h1_first: str = ""
    img_sin_alt: int = 0
    schema_tipos: list[str] = field(default_factory=list)
    links_internos: list[str] = field(default_factory=list)
    tiempo_ms: int = 0
    nivel_profundidad: int = 0
    error: Optional[str] = None


@dataclass
class ResultadoCrawl:
    paginas: list[PaginaCrawl] = field(default_factory=list)
    titulos_duplicados: dict[str, list[str]] = field(default_factory=dict)  # title → [urls]
    metas_duplicadas:   dict[str, list[str]] = field(default_factory=dict)
    canonicals_rotos:   list[str] = field(default_factory=list)
    hreflang_issues:    list[str] = field(default_factory=list)


@dataclass
class PSIResultado:
    url: str
    strategy: str                    # "mobile" | "desktop"
    score_performance: int = 0
    fcp_ms: int = 0                  # First Contentful Paint
    lcp_ms: int = 0                  # Largest Contentful Paint
    cls: float = 0.0                 # Cumulative Layout Shift
    ttfb_ms: int = 0                 # Time to First Byte (server response)
    tbt_ms: int = 0                  # Total Blocking Time
    oportunidades: list[str] = field(default_factory=list)
    error: Optional[str] = None


# ─── SiteCrawler ─────────────────────────────────────────────────────────────

class SiteCrawler:
    def __init__(
        self,
        sitio_base: str,
        max_pages: int = 150,
        delay: float = 0.4,
    ):
        self.sitio_base = sitio_base.rstrip("/")
        parsed = urlparse(sitio_base)
        raw_host = parsed.netloc.lower()
        # Normalizar: guardar versión sin-www y con-www para comparar
        self._dominio_base = raw_host.lstrip("www.")
        self.max_pages = max_pages
        self.delay = delay
        self._session = requests.Session()
        self._session.headers.update(_HEADERS)

    def _es_interno(self, url: str) -> bool:
        host = urlparse(url).netloc.lower().lstrip("www.")
        return host == self._dominio_base

    def _normalizar(self, href: str, base: str) -> str | None:
        try:
            full = urljoin(base, href)
            p = urlparse(full)
            # Saltar recursos no-HTML comunes
            ext = p.path.lower().rsplit(".", 1)[-1]
            if ext in {
                "jpg", "jpeg", "png", "gif", "webp", "svg", "ico",
                "css", "js", "woff", "woff2", "ttf", "pdf", "zip",
                "mp4", "mp3", "xml",
            }:
                return None
            return p._replace(fragment="", query="").geturl()
        except Exception:
            return None

    # ── Crawl principal ───────────────────────────────────────────────────────

    def crawl(self, callback=None) -> ResultadoCrawl:
        """
        BFS crawl del sitio.
        callback(url, n_visitadas, n_encoladas) — para mostrar progreso.
        """
        visitadas: set[str] = set()
        cola: deque[tuple[str, int]] = deque([(self.sitio_base + "/", 0)])
        resultado = ResultadoCrawl()

        while cola and len(visitadas) < self.max_pages:
            url_actual, profundidad = cola.popleft()

            if url_actual in visitadas:
                continue
            visitadas.add(url_actual)

            n_encoladas = len(visitadas) + len(cola)
            if callback:
                callback(url_actual, len(visitadas), min(n_encoladas, self.max_pages))

            pagina = self._analizar_url(url_actual, profundidad)
            resultado.paginas.append(pagina)

            for link in pagina.links_internos:
                if link not in visitadas:
                    cola.append((link, profundidad + 1))

            time.sleep(self.delay)

        self._detectar_duplicados(resultado)
        self._detectar_canonicals_rotos(resultado)
        self._detectar_hreflang_issues(resultado)
        return resultado

    # ── Análisis de una URL ───────────────────────────────────────────────────

    def _analizar_url(self, url: str, profundidad: int) -> PaginaCrawl:
        pagina = PaginaCrawl(url=url, nivel_profundidad=profundidad)
        t0 = time.time()

        try:
            resp = self._session.get(url, timeout=TIMEOUT, allow_redirects=True)
            pagina.tiempo_ms    = int((time.time() - t0) * 1000)
            pagina.status_code  = resp.status_code
            pagina.url_final    = resp.url
            pagina.redirect_count = len(resp.history)

            if resp.status_code != 200:
                return pagina

            content_type = resp.headers.get("Content-Type", "")
            if "text/html" not in content_type:
                return pagina

            soup = BeautifulSoup(resp.text, "lxml")

            # Title
            tag_t = soup.find("title")
            pagina.title = tag_t.get_text(strip=True) if tag_t else ""

            # Meta description
            tag_md = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
            pagina.meta_desc = tag_md.get("content", "").strip() if tag_md else ""

            # Canonical
            tag_can = soup.find("link", rel=lambda r: r and "canonical" in r)
            pagina.canonical = tag_can.get("href", "").strip() if tag_can else ""

            # Hreflang
            for tag in soup.find_all("link", rel=lambda r: r and "alternate" in r):
                hl   = tag.get("hreflang", "").strip()
                href = tag.get("href", "").strip()
                if hl and href:
                    pagina.hreflang.append((hl, href))

            # Meta robots
            tag_rob = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
            if tag_rob:
                pagina.meta_robots = tag_rob.get("content", "").strip()
                pagina.noindex = "noindex" in pagina.meta_robots.lower()

            # H1
            h1s = soup.find_all("h1")
            pagina.h1_count = len(h1s)
            pagina.h1_first = h1s[0].get_text(strip=True) if h1s else ""

            # Imágenes sin alt
            imgs = soup.find_all("img")
            pagina.img_sin_alt = sum(
                1 for i in imgs
                if "alt" not in i.attrs or i.get("alt", "").strip() == ""
            )

            # Schema JSON-LD
            tipos: list[str] = []
            for script in soup.find_all("script", type="application/ld+json"):
                try:
                    datos = json.loads(script.string or "{}")
                    if isinstance(datos, list):
                        tipos.extend(d.get("@type", "") for d in datos if "@type" in d)
                    else:
                        if "@type" in datos:
                            tipos.append(datos["@type"])
                        for nodo in datos.get("@graph", []):
                            if "@type" in nodo:
                                tipos.append(nodo["@type"])
                except Exception:
                    pass
            pagina.schema_tipos = [t for t in tipos if t]

            # Links internos
            internos: list[str] = []
            for a in soup.find_all("a", href=True):
                href = a["href"].strip()
                if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                    continue
                norm = self._normalizar(href, resp.url)
                if norm and self._es_interno(norm):
                    internos.append(norm)
            pagina.links_internos = list(dict.fromkeys(internos))

        except Exception as exc:
            pagina.error = str(exc)
            logger.warning("Crawl error %s: %s", url, exc)

        return pagina

    # ── Análisis global ───────────────────────────────────────────────────────

    def _detectar_duplicados(self, r: ResultadoCrawl) -> None:
        titulos: dict[str, list[str]] = {}
        metas:   dict[str, list[str]] = {}
        for p in r.paginas:
            if p.title:
                titulos.setdefault(p.title, []).append(p.url)
            if p.meta_desc:
                metas.setdefault(p.meta_desc, []).append(p.url)
        r.titulos_duplicados = {t: us for t, us in titulos.items() if len(us) > 1}
        r.metas_duplicadas   = {m: us for m, us in metas.items() if len(us) > 1}

    def _detectar_canonicals_rotos(self, r: ResultadoCrawl) -> None:
        urls_rastreadas = {p.url_final or p.url for p in r.paginas}
        for p in r.paginas:
            if p.canonical and p.canonical not in urls_rastreadas:
                r.canonicals_rotos.append(p.url)

    def _detectar_hreflang_issues(self, r: ResultadoCrawl) -> None:
        for p in r.paginas:
            if p.hreflang:
                langs = [h[0] for h in p.hreflang]
                if "x-default" not in langs:
                    r.hreflang_issues.append(
                        f"{p.url} — hreflang presente pero falta x-default"
                    )


# ─── PageSpeed Insights ───────────────────────────────────────────────────────

_PSI_RATE_LIMIT_MSG = (
    "Cuota de PageSpeed Insights agotada (429). "
    "Sin API key: límite de ~25 req/día. "
    "Obtén una clave gratuita en https://console.cloud.google.com/ → APIs → "
    "PageSpeed Insights API → Credenciales, y pégala en el campo 'API Key PSI'."
)


def pagespeed_insights(
    url: str,
    strategy: str = "mobile",   # "mobile" | "desktop"
    api_key: str = "",
    max_retries: int = 3,
) -> PSIResultado:
    """
    Consulta la API gratuita de PageSpeed Insights de Google.
    Sin clave: ~25 consultas/día con rate-limit estricto.
    Con clave PSI gratuita: 25 000 req/día.
    strategy: "mobile" | "desktop"
    Reintentos con backoff exponencial ante 429 o 500.
    """
    resultado = PSIResultado(url=url, strategy=strategy)

    params: dict[str, str] = {"url": url, "strategy": strategy}
    if api_key:
        params["key"] = api_key

    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            resp = requests.get(PSI_BASE, params=params, timeout=60)
            if resp.status_code == 429:
                wait = 2 ** (attempt + 2)   # 4s, 8s, 16s
                logger.warning("PSI 429 para %s — esperando %ds (intento %d/%d)", url, wait, attempt + 1, max_retries)
                time.sleep(wait)
                last_exc = requests.HTTPError(response=resp)
                continue
            resp.raise_for_status()
            data = resp.json()
            break
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 429:
                wait = 2 ** (attempt + 2)
                logger.warning("PSI 429 para %s — esperando %ds", url, wait)
                time.sleep(wait)
                last_exc = exc
                continue
            resultado.error = str(exc)
            return resultado
        except Exception as exc:
            resultado.error = str(exc)
            return resultado
    else:
        # Todos los reintentos agotados
        resultado.error = _PSI_RATE_LIMIT_MSG
        return resultado

    cats  = data.get("lighthouseResult", {}).get("categories", {})
    perf  = cats.get("performance", {})
    resultado.score_performance = int((perf.get("score") or 0) * 100)

    audits = data.get("lighthouseResult", {}).get("audits", {})

    def _ms(audit_id: str) -> int:
        v = audits.get(audit_id, {}).get("numericValue", 0) or 0
        return int(v)

    def _flt(audit_id: str) -> float:
        v = audits.get(audit_id, {}).get("numericValue", 0.0) or 0.0
        return round(float(v), 3)

    resultado.fcp_ms  = _ms("first-contentful-paint")
    resultado.lcp_ms  = _ms("largest-contentful-paint")
    resultado.cls     = _flt("cumulative-layout-shift")
    resultado.ttfb_ms = _ms("server-response-time")
    resultado.tbt_ms  = _ms("total-blocking-time")

    # Top oportunidades ordenadas por ahorro potencial (ms)
    opps: list[tuple[float, str]] = []
    for audit_id, audit in audits.items():
        if audit.get("details", {}).get("type") == "opportunity":
            score_a = audit.get("score") or 1.0
            if score_a < 0.9:
                savings = audit.get("details", {}).get("overallSavingsMs", 0) or 0
                title   = audit.get("title", audit_id)
                opps.append((savings, title))
    opps.sort(reverse=True)
    resultado.oportunidades = [t for _, t in opps[:8]]

    return resultado


def pagespeed_batch(
    urls: list[str],
    strategy: str = "mobile",
    api_key: str = "",
    delay: float = 2.5,
    callback=None,
) -> list[PSIResultado]:
    """Corre pagespeed_insights en lote con delay entre llamadas."""
    resultados = []
    for i, url in enumerate(urls):
        if callback:
            callback(url, i + 1, len(urls))
        r = pagespeed_insights(url, strategy=strategy, api_key=api_key)
        resultados.append(r)
        # Si hubo rate-limit, detener el lote para no desperdiciar reintentos
        if r.error and "429" in r.error or (r.error == _PSI_RATE_LIMIT_MSG):
            # Rellenar el resto con el mismo error sin hacer más llamadas
            for remaining_url in urls[i + 1:]:
                resultados.append(PSIResultado(url=remaining_url, strategy=strategy, error=_PSI_RATE_LIMIT_MSG))
            break
        if i < len(urls) - 1:
            time.sleep(delay)
    return resultados
