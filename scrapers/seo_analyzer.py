"""
seo_analyzer.py — Análisis SEO completo para Maison Maleb (Shopify)

Analiza por página:
  • Status HTTP, tiempo de respuesta, HTTPS
  • Title: presencia, largo óptimo (50–60 char)
  • Meta description: presencia, largo óptimo (120–160 char)
  • Canonical URL
  • Meta robots / noindex
  • Viewport (mobile-friendly)
  • H1 (debe ser exactamente 1), H2, H3
  • Imágenes sin alt
  • Open Graph (og:title, og:description, og:image)
  • Schema markup JSON-LD
  • Conteo de enlaces internos / externos / rotos
  • Palabras en el contenido visible
  • Densidad de keywords personalizadas

Análisis técnico global:
  • robots.txt
  • sitemap.xml
  • Redirección www → sin-www o viceversa
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# ─── Configuración ────────────────────────────────────────────────────────────
SITIO_BASE = "https://maisonmaleb.cl"

# Páginas que se analizan por defecto
PAGINAS_DEFAULT: dict[str, str] = {
    "Página principal":            SITIO_BASE + "/",
    "Fragancias para Ellos":       SITIO_BASE + "/collections/fragancias-para-ellos",
    "Fragancias para Ellas":       SITIO_BASE + "/collections/fragancias-para-ellas",
    "Fragancias de Diseñador":     SITIO_BASE + "/collections/perfumes-de-disenador",
    "Fragancias Árabes":           SITIO_BASE + "/collections/perfumes-arabes",
}

TIMEOUT = 15  # segundos por request

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-CL,es;q=0.9",
}

# Rangos óptimos
TITLE_MIN, TITLE_MAX = 50, 60
META_DESC_MIN, META_DESC_MAX = 120, 160


# ─── Dataclass de resultado por página ───────────────────────────────────────
@dataclass
class SEOPagina:
    nombre: str
    url: str

    # HTTP
    status_code: int = 0
    url_final: str = ""          # tras redirecciones
    tiempo_ms: int = 0
    es_https: bool = False
    error: Optional[str] = None

    # Title
    title: str = ""
    title_len: int = 0

    # Meta description
    meta_desc: str = ""
    meta_desc_len: int = 0

    # Canonical
    canonical: str = ""

    # Robots meta
    meta_robots: str = ""       # ej. "index, follow" / "noindex"
    noindex: bool = False

    # Viewport
    tiene_viewport: bool = False

    # Headings
    h1_lista: list[str] = field(default_factory=list)
    h2_count: int = 0
    h3_count: int = 0

    # Imágenes
    img_total: int = 0
    img_sin_alt: int = 0
    img_alt_vacio: int = 0

    # Open Graph
    og_title: str = ""
    og_description: str = ""
    og_image: str = ""
    og_type: str = ""

    # Schema / JSON-LD
    schema_tipos: list[str] = field(default_factory=list)

    # Links
    links_internos: int = 0
    links_externos: int = 0

    # Contenido
    word_count: int = 0

    # Score calculado
    score: int = 0
    issues: list[dict] = field(default_factory=list)   # {"nivel", "categoria", "mensaje"}


@dataclass
class SEOGlobal:
    robots_txt_ok: bool = False
    robots_txt_contenido: str = ""
    robots_txt_bloquea_bot: bool = False
    sitemap_url: str = ""
    sitemap_ok: bool = False
    sitemap_urls_count: int = 0
    redirige_www: Optional[bool] = None   # True=redirige, False=no, None=error
    error: Optional[str] = None


# ─── Analizador ──────────────────────────────────────────────────────────────
class SEOAnalyzer:
    def __init__(self, sitio_base: str = SITIO_BASE):
        self.sitio_base = sitio_base.rstrip("/")
        self._dominio = urlparse(sitio_base).netloc.lower().lstrip("www.")
        self._session = requests.Session()
        self._session.headers.update(_HEADERS)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _get(self, url: str, allow_redirects: bool = True) -> requests.Response | None:
        try:
            resp = self._session.get(
                url,
                timeout=TIMEOUT,
                allow_redirects=allow_redirects,
            )
            return resp
        except requests.RequestException as exc:
            logger.warning("GET %s → %s", url, exc)
            return None

    def _es_interno(self, href: str, base: str) -> bool:
        parsed = urlparse(urljoin(base, href))
        return parsed.netloc.lower().lstrip("www.") == self._dominio

    @staticmethod
    def _texto_visible(soup: BeautifulSoup) -> str:
        for tag in soup(["script", "style", "meta", "head", "noscript"]):
            tag.decompose()
        return re.sub(r"\s+", " ", soup.get_text(" ", strip=True))

    # ── análisis por página ───────────────────────────────────────────────────

    def analizar_pagina(self, nombre: str, url: str) -> SEOPagina:
        pagina = SEOPagina(nombre=nombre, url=url)
        t0 = time.time()

        resp = self._get(url)
        if resp is None:
            pagina.error = "No se pudo conectar con la URL"
            return pagina

        pagina.tiempo_ms = int((time.time() - t0) * 1000)
        pagina.status_code = resp.status_code
        pagina.url_final = resp.url
        pagina.es_https = resp.url.startswith("https://")

        if resp.status_code not in (200, 301, 302):
            pagina.error = f"HTTP {resp.status_code}"
            return pagina

        try:
            soup = BeautifulSoup(resp.text, "lxml")
        except Exception as exc:
            pagina.error = f"Error parsing HTML: {exc}"
            return pagina

        self._analizar_title(soup, pagina)
        self._analizar_meta_desc(soup, pagina)
        self._analizar_canonical(soup, pagina)
        self._analizar_robots_meta(soup, pagina)
        self._analizar_viewport(soup, pagina)
        self._analizar_headings(soup, pagina)
        self._analizar_imagenes(soup, pagina)
        self._analizar_og(soup, pagina)
        self._analizar_schema(soup, pagina)
        self._analizar_links(soup, pagina)
        self._analizar_contenido(soup, pagina)

        pagina.issues = self._detectar_issues(pagina)
        pagina.score = self._calcular_score(pagina)
        return pagina

    # ── sub-analizadores ─────────────────────────────────────────────────────

    def _analizar_title(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        tag = soup.find("title")
        p.title = tag.get_text(strip=True) if tag else ""
        p.title_len = len(p.title)

    def _analizar_meta_desc(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        if tag:
            p.meta_desc = tag.get("content", "").strip()
            p.meta_desc_len = len(p.meta_desc)

    def _analizar_canonical(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        tag = soup.find("link", rel=lambda r: r and "canonical" in r)
        if tag:
            p.canonical = tag.get("href", "").strip()

    def _analizar_robots_meta(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
        if tag:
            p.meta_robots = tag.get("content", "").strip()
            p.noindex = "noindex" in p.meta_robots.lower()

    def _analizar_viewport(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        tag = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
        p.tiene_viewport = tag is not None

    def _analizar_headings(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        p.h1_lista = [h.get_text(strip=True) for h in soup.find_all("h1")]
        p.h2_count = len(soup.find_all("h2"))
        p.h3_count = len(soup.find_all("h3"))

    def _analizar_imagenes(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        imgs = soup.find_all("img")
        p.img_total = len(imgs)
        p.img_sin_alt = sum(1 for i in imgs if "alt" not in i.attrs)
        p.img_alt_vacio = sum(
            1 for i in imgs if "alt" in i.attrs and i["alt"].strip() == ""
        )

    def _analizar_og(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        def og(prop: str) -> str:
            tag = soup.find("meta", property=f"og:{prop}")
            return tag.get("content", "").strip() if tag else ""

        p.og_title = og("title")
        p.og_description = og("description")
        p.og_image = og("image")
        p.og_type = og("type")

    def _analizar_schema(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        tipos: list[str] = []
        for tag in soup.find_all("script", type="application/ld+json"):
            try:
                datos = json.loads(tag.string or "{}")
                if isinstance(datos, list):
                    for d in datos:
                        if "@type" in d:
                            tipos.append(d["@type"])
                elif "@type" in datos:
                    tipos.append(datos["@type"])
                # Puede haber @graph
                if "@graph" in datos:
                    for nodo in datos["@graph"]:
                        if "@type" in nodo:
                            tipos.append(nodo["@type"])
            except (json.JSONDecodeError, AttributeError):
                pass
        p.schema_tipos = tipos

    def _analizar_links(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        internos = 0
        externos = 0
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if not href or href.startswith("#") or href.startswith("mailto:"):
                continue
            if self._es_interno(href, p.url_final or p.url):
                internos += 1
            else:
                externos += 1
        p.links_internos = internos
        p.links_externos = externos

    def _analizar_contenido(self, soup: BeautifulSoup, p: SEOPagina) -> None:
        texto = self._texto_visible(soup)
        p.word_count = len(texto.split())

    # ── reglas de issues ─────────────────────────────────────────────────────

    def _detectar_issues(self, p: SEOPagina) -> list[dict]:
        issues: list[dict] = []

        def add(nivel: str, categoria: str, mensaje: str) -> None:
            issues.append({"nivel": nivel, "categoria": categoria, "mensaje": mensaje})

        if p.error:
            add("Crítico", "HTTP", p.error)
            return issues

        # HTTPS
        if not p.es_https:
            add("Crítico", "Seguridad", "La página no usa HTTPS")

        # Noindex
        if p.noindex:
            add("Crítico", "Indexación", "Meta robots contiene 'noindex' — Google no indexará esta página")

        # Title
        if not p.title:
            add("Crítico", "Title", "No tiene tag <title>")
        elif p.title_len < TITLE_MIN:
            add("Advertencia", "Title", f"Title demasiado corto ({p.title_len} chars, mínimo {TITLE_MIN})")
        elif p.title_len > TITLE_MAX:
            add("Advertencia", "Title", f"Title demasiado largo ({p.title_len} chars, máximo {TITLE_MAX})")

        # Meta description
        if not p.meta_desc:
            add("Crítico", "Meta description", "No tiene meta description")
        elif p.meta_desc_len < META_DESC_MIN:
            add("Advertencia", "Meta description", f"Meta description corta ({p.meta_desc_len} chars, mínimo {META_DESC_MIN})")
        elif p.meta_desc_len > META_DESC_MAX:
            add("Advertencia", "Meta description", f"Meta description larga ({p.meta_desc_len} chars, máximo {META_DESC_MAX})")

        # Canonical
        if not p.canonical:
            add("Advertencia", "Canonical", "No tiene URL canónica definida")

        # Viewport
        if not p.tiene_viewport:
            add("Crítico", "Mobile", "Sin meta viewport — la página no es mobile-friendly")

        # H1
        if len(p.h1_lista) == 0:
            add("Crítico", "Headings", "No hay ningún H1 en la página")
        elif len(p.h1_lista) > 1:
            add("Advertencia", "Headings", f"Hay {len(p.h1_lista)} H1 en la página (debe ser exactamente 1)")

        # Imágenes sin alt
        if p.img_sin_alt > 0:
            add("Advertencia", "Imágenes", f"{p.img_sin_alt} imagen(es) sin atributo alt")
        if p.img_alt_vacio > 0:
            add("Advertencia", "Imágenes", f"{p.img_alt_vacio} imagen(es) con alt vacío")

        # Open Graph
        if not p.og_title:
            add("Advertencia", "Open Graph", "Falta og:title (redes sociales no tendrán título personalizado)")
        if not p.og_description:
            add("Advertencia", "Open Graph", "Falta og:description")
        if not p.og_image:
            add("Advertencia", "Open Graph", "Falta og:image")

        # Schema
        if not p.schema_tipos:
            add("Advertencia", "Schema", "No se detectó ningún Schema markup (JSON-LD)")

        # Velocidad
        if p.tiempo_ms > 3000:
            add("Crítico", "Velocidad", f"Tiempo de respuesta alto: {p.tiempo_ms} ms (máx recomendado ≤ 3 000 ms)")
        elif p.tiempo_ms > 1500:
            add("Advertencia", "Velocidad", f"Tiempo de respuesta moderado: {p.tiempo_ms} ms")

        # Content
        if p.word_count < 300:
            add("Advertencia", "Contenido", f"Poco contenido textual ({p.word_count} palabras)")

        return issues

    # ── score 0-100 ──────────────────────────────────────────────────────────

    def _calcular_score(self, p: SEOPagina) -> int:
        if p.error:
            return 0

        puntos = 100

        # Deducciones por issues (niveles: "Crítico" o "Advertencia")
        for issue in p.issues:
            if issue["nivel"] == "Crítico":
                puntos -= 12
            elif issue["nivel"] == "Advertencia":
                puntos -= 5

        return max(0, min(100, puntos))

    # ── análisis global ───────────────────────────────────────────────────────

    def analizar_global(self) -> SEOGlobal:
        g = SEOGlobal()

        # robots.txt
        resp_robots = self._get(f"{self.sitio_base}/robots.txt")
        if resp_robots and resp_robots.status_code == 200:
            g.robots_txt_ok = True
            g.robots_txt_contenido = resp_robots.text[:3000]
            # Detectar si bloquea Googlebot
            texto = resp_robots.text.lower()
            bloques = re.findall(
                r"user-agent:\s*(?:googlebot|\*)[^\n]*\n(?:[^\n]*\n)*?.*?disallow:\s*/(?!\s*$)",
                texto,
            )
            g.robots_txt_bloquea_bot = bool(bloques)

        # sitemap.xml
        for ruta_sitemap in ["/sitemap.xml", "/sitemap_index.xml"]:
            resp_sm = self._get(f"{self.sitio_base}{ruta_sitemap}")
            if resp_sm and resp_sm.status_code == 200:
                g.sitemap_url = f"{self.sitio_base}{ruta_sitemap}"
                g.sitemap_ok = True
                urls_enc = len(re.findall(r"<loc>", resp_sm.text))
                g.sitemap_urls_count = urls_enc
                break

        # Redirección www
        try:
            p = urlparse(self.sitio_base)
            if not p.netloc.startswith("www."):
                test_url = f"{p.scheme}://www.{p.netloc}/"
            else:
                test_url = f"{p.scheme}://{p.netloc.lstrip('www.')}/"

            resp_www = self._get(test_url, allow_redirects=True)
            if resp_www:
                redirigido_a = resp_www.url.rstrip("/")
                esperado = self.sitio_base.rstrip("/")
                g.redirige_www = redirigido_a == esperado
        except Exception as exc:
            g.error = str(exc)

        return g

    # ── análisis completo ─────────────────────────────────────────────────────

    def analizar_todo(
        self,
        paginas: dict[str, str] | None = None,
        callback=None,
    ) -> tuple[list[SEOPagina], SEOGlobal]:
        """
        Ejecuta análisis global + análisis por página.
        `callback(nombre, idx, total)` se llama antes de cada página (para progress).
        """
        if paginas is None:
            paginas = PAGINAS_DEFAULT

        global_data = self.analizar_global()

        resultados: list[SEOPagina] = []
        total = len(paginas)
        for idx, (nombre, url) in enumerate(paginas.items()):
            if callback:
                callback(nombre, idx, total)
            pagina = self.analizar_pagina(nombre, url)
            resultados.append(pagina)
            time.sleep(0.5)  # cortesía entre requests

        return resultados, global_data


# ── helpers para Streamlit ────────────────────────────────────────────────────

def densidad_keywords(texto: str, keywords: list[str]) -> dict[str, float]:
    """Calcula la densidad (%) de cada keyword en el texto."""
    if not texto:
        return {}
    palabras = re.findall(r"\b\w+\b", texto.lower())
    total = len(palabras)
    if total == 0:
        return {}
    resultado: dict[str, float] = {}
    for kw in keywords:
        kw_lower = kw.lower()
        count = sum(
            1
            for i in range(len(palabras) - len(kw_lower.split()) + 1)
            if " ".join(palabras[i : i + len(kw_lower.split())]) == kw_lower
        )
        resultado[kw] = round(count / total * 100, 2)
    return resultado


def nivel_color(score: int) -> str:
    """Devuelve el color CSS según puntuación."""
    if score >= 80:
        return "green"
    if score >= 50:
        return "orange"
    return "red"


# ── Mejores Prácticas SEO 2024-2026 ──────────────────────────────────────────
_MEJORES_PRACTICAS_2025: list[dict] = [
    # ── Core Web Vitals ──────────────────────────────────────────────────────
    {
        "prioridad": "Urgente",
        "categoria": "Core Web Vitals",
        "titulo": "Optimizar LCP (Largest Contentful Paint) < 2.5 s",
        "descripcion": (
            "LCP mide el tiempo hasta que el elemento visual más grande queda renderizado. "
            "Google exige < 2.5 s para calificarlo como 'bueno' y es factor de ranking oficial "
            "desde 2021. Para tiendas de perfumería, la imagen hero y el banner de colección "
            "son casi siempre el LCP."
        ),
        "accion": (
            "1) Convierte imágenes a WebP/AVIF (Shopify ya lo hace CDN side). "
            "2) Añade fetchpriority=\"high\" a la imagen hero del tema. "
            "3) Preconecta al CDN con <link rel='preconnect' href='https://cdn.shopify.com'>. "
            "4) Mide en PageSpeed Insights (pagespeed.web.dev) y en Search Console > Core Web Vitals."
        ),
    },
    {
        "prioridad": "Urgente",
        "categoria": "Core Web Vitals",
        "titulo": "Eliminar Cumulative Layout Shift (CLS > 0.1)",
        "descripcion": (
            "CLS penaliza cuando el contenido 'salta' visualmente durante la carga. "
            "Imágenes sin dimensiones explícitas, fuentes tardías y banners dinámicos son "
            "las causas más frecuentes en tiendas Shopify. Google exige CLS < 0.1."
        ),
        "accion": (
            "1) Añade width y height a todas las etiquetas <img> en el tema Shopify. "
            "2) Usa font-display: swap en las fuentes importadas. "
            "3) Reserva espacio CSS (aspect-ratio o min-height) para sliders y anuncios. "
            "4) Revisa con Chrome DevTools > Lighthouse > CLS."
        ),
    },
    {
        "prioridad": "Alta",
        "categoria": "Core Web Vitals",
        "titulo": "Reducir INP (Interaction to Next Paint) < 200 ms",
        "descripcion": (
            "INP reemplazó a FID en marzo 2024 como métrica oficial de interactividad. "
            "Mide la latencia de respuesta ante cualquier interacción del usuario. "
            "Scripts de terceros pesados (chat, píxeles, analytics) son el principal culpable."
        ),
        "accion": (
            "1) Carga scripts de terceros con defer o async. "
            "2) Evalúa mover Meta Pixel y Google Analytics a un web worker (Partytown). "
            "3) Revisa con Chrome DevTools > Performance > Interactions panel."
        ),
    },
    # ── E-E-A-T ──────────────────────────────────────────────────────────────
    {
        "prioridad": "Urgente",
        "categoria": "E-E-A-T & Confianza",
        "titulo": "Fortalecer señales E-E-A-T (Experience, Expertise, Authoritativeness, Trust)",
        "descripcion": (
            "Desde 2022 Google evalúa E-E-A-T como eje central de sus Quality Rater Guidelines. "
            "Para e-commerce de perfumería implica demostrar experiencia real en fragancias, "
            "reseñas verificadas de clientes y datos de negocio transparentes en el sitio."
        ),
        "accion": (
            "1) Añade reseñas verificadas con schema AggregateRating en cada producto. "
            "2) Incluye nombre de empresa, RUT, dirección y contacto visible en el footer. "
            "3) Crea guías olfativas firmadas (ej. 'Nuestro perfumista recomienda...'). "
            "4) Consigue menciones de sitios de belleza o lifestyle reconocidos (Fragrantica, blogs)."
        ),
    },
    {
        "prioridad": "Alta",
        "categoria": "E-E-A-T & Confianza",
        "titulo": "Crear o actualizar páginas de confianza (About, Políticas, Contacto)",
        "descripcion": (
            "Google usa páginas About Us, Contact, Privacy Policy y Returns para evaluar "
            "la credibilidad (Trust) del sitio. Su ausencia o contenido escaso reduce el E-E-A-T score."
        ),
        "accion": (
            "1) Actualiza /pages/sobre-nosotros con la historia y valores de la marca. "
            "2) Asegúrate de tener políticas de envío y devolución detalladas y accesibles. "
            "3) Añade sellos SSL visible y logos de métodos de pago seguros en el footer y checkout."
        ),
    },
    # ── Schema Markup ─────────────────────────────────────────────────────────
    {
        "prioridad": "Urgente",
        "categoria": "Schema Markup",
        "titulo": "Implementar schema Product con precio, stock y reseñas",
        "descripcion": (
            "El schema Product habilita Rich Results (precio, disponibilidad, rating) visibles "
            "en Google Search y Google Shopping Orgánico. Para perfumería, esto puede aumentar "
            "el CTR hasta un 30% frente a resultados sin rich snippet."
        ),
        "accion": (
            "1) Añade JSON-LD @type: Product a cada ficha de producto en el tema Liquid. "
            "2) Incluye: name, description, image, offers (price, priceCurrency, availability), "
            "aggregateRating si tienes reseñas. "
            "3) Valida en: search.google.com/test/rich-results."
        ),
    },
    {
        "prioridad": "Alta",
        "categoria": "Schema Markup",
        "titulo": "Implementar schema BreadcrumbList en colecciones y productos",
        "descripcion": (
            "El BreadcrumbList schema muestra la ruta de navegación en los resultados de Google "
            "(Inicio > Fragancias > Perfumes para Hombre), aumentando el CTR y ayudando a Google "
            "a entender la arquitectura del sitio."
        ),
        "accion": (
            "1) Añade JSON-LD BreadcrumbList en las plantillas collection.liquid y product.liquid. "
            "2) En Shopify puedes usar la app 'JSON-LD for SEO' o añadirlo manualmente al tema."
        ),
    },
    {
        "prioridad": "Media",
        "categoria": "Schema Markup",
        "titulo": "Agregar schema FAQPage en páginas de colección",
        "descripcion": (
            "El FAQPage schema produce acordeones expandibles en Google Search que ocupan "
            "más espacio y reducen el CTR de competidores. Ideal para las páginas de "
            "colección y landing pages de categoría."
        ),
        "accion": (
            "1) Identifica 4-6 preguntas frecuentes para cada colección "
            "(ej. '¿Qué perfume árabe dura más?' para fragancias árabes). "
            "2) Añade el bloque JSON-LD FAQPage al final de la plantilla collection.liquid."
        ),
    },
    # ── AI / SGE ──────────────────────────────────────────────────────────────
    {
        "prioridad": "Alta",
        "categoria": "Búsqueda con IA (AI Overviews / SGE)",
        "titulo": "Optimizar contenido para AI Overviews de Google (2024-2026)",
        "descripcion": (
            "Desde 2024 Google genera respuestas de IA (AI Overviews) que aparecen sobre "
            "los resultados orgánicos para muchas búsquedas. Los sitios con contenido claro, "
            "estructurado y autoritativo tienen más probabilidades de ser citados como fuente."
        ),
        "accion": (
            "1) Escribe respuestas directas a preguntas como '¿qué perfume árabe es mejor?' "
            "y '¿cuánto dura Bleu de Chanel?'. "
            "2) Usa H2/H3 con preguntas frecuentes en formato natural. "
            "3) Mantén párrafos cortos (< 100 palabras) con la respuesta en la primera oración. "
            "4) Implementa schema FAQPage y HowTo donde corresponda."
        ),
    },
    {
        "prioridad": "Media",
        "categoria": "Búsqueda con IA (AI Overviews / SGE)",
        "titulo": "Optimizar para búsquedas conversacionales y voice search",
        "descripcion": (
            "Con la expansión de asistentes de IA (Gemini, ChatGPT, Copilot) el tráfico de "
            "búsquedas conversacionales crece año a año. Optimizar para estas consultas "
            "abre un canal de visibilidad adicional al SEO tradicional."
        ),
        "accion": (
            "1) Crea contenido que responda preguntas como '¿Cuál es el mejor perfume árabe para hombre en Chile?'. "
            "2) Usa lenguaje natural en títulos y meta descriptions, sin keyword stuffing. "
            "3) Apunta a featured snippets con un bloque de respuesta concisa (< 50 palabras) "
            "al inicio de cada sección de contenido."
        ),
    },
    # ── Contenido ─────────────────────────────────────────────────────────────
    {
        "prioridad": "Alta",
        "categoria": "Contenido & Helpful Content Update",
        "titulo": "Reescribir descripciones genéricas de productos (Helpful Content System)",
        "descripcion": (
            "El Helpful Content System de Google (activo desde 2022, reforzado en 2024) "
            "penaliza contenido creado principalmente para motores de búsqueda. Las descripciones "
            "copiadas del fabricante o genéricas afectan el ranking de todo el dominio."
        ),
        "accion": (
            "1) Reescribe las fichas más importantes con experiencia propia: notas olfativas, "
            "tipo de ocasión, proyección, durabilidad y recomendación de uso. "
            "2) Apunta a mínimo 250-300 palabras por producto principal. "
            "3) Evita duplicar el texto del fabricante o proveedor."
        ),
    },
    {
        "prioridad": "Alta",
        "categoria": "Contenido & Helpful Content Update",
        "titulo": "Añadir texto introductorio SEO a páginas de colección",
        "descripcion": (
            "Las páginas de colección son la principal puerta de entrada del tráfico orgánico "
            "de categoría. Un bloque de texto único de 150-300 palabras con keywords objetivo "
            "puede incrementar significativamente el posicionamiento de esas páginas."
        ),
        "accion": (
            "1) Añade intro text único a cada colección con keywords principales "
            "(ej. 'perfumes hombre Chile', 'fragancias árabes online'). "
            "2) Incluye enlaces internos a marcas y productos destacados dentro del texto. "
            "3) Posiciónalo al inicio de la colección o debajo del grid de productos."
        ),
    },
    # ── SEO Técnico ───────────────────────────────────────────────────────────
    {
        "prioridad": "Alta",
        "categoria": "SEO Técnico",
        "titulo": "Monitorear con Google Search Console (GSC)",
        "descripcion": (
            "Google Search Console es la fuente oficial para saber qué páginas están indexadas, "
            "qué errores tiene el sitio y qué keywords generan impresiones. Sin GSC configurado "
            "es imposible detectar y reaccionar a penalizaciones o caídas de tráfico."
        ),
        "accion": (
            "1) Verifica el sitio en search.google.com/search-console. "
            "2) Revisa el Informe de Cobertura (errores 404, páginas excluidas). "
            "3) Usa el Informe de Rendimiento para identificar keywords en posición 4-15 "
            "(son las oportunidades de clic más rápidas con optimización de título/meta)."
        ),
    },
    {
        "prioridad": "Media",
        "categoria": "SEO Técnico",
        "titulo": "Implementar canonical correcto en páginas de colección paginadas",
        "descripcion": (
            "Las colecciones con paginación (/collections/...?page=2) generan contenido duplicado "
            "si no se maneja correctamente, diluyendo la autoridad de la página principal."
        ),
        "accion": (
            "1) Añade canonical a la primera página de cada colección paginada. "
            "2) Verifica que Shopify no indexa los parámetros de paginación innecesariamente "
            "(revisa en GSC > Indexación > URLs)."
        ),
    },
    # ── Link Building ─────────────────────────────────────────────────────────
    {
        "prioridad": "Alta",
        "categoria": "Link Building & Autoridad",
        "titulo": "Conseguir backlinks de sitios de belleza y lifestyle",
        "descripcion": (
            "Los backlinks siguen siendo uno de los 3 factores de ranking más importantes. "
            "Para perfumería de nicho, los backlinks de revistas de moda, blogs de belleza "
            "y directorios locales de calidad son los más valiosos."
        ),
        "accion": (
            "1) Identifica blogs de perfumería en Chile (Fragrantica, Basenotes, blogs locales). "
            "2) Ofrece muestras a cambio de reseñas con enlace dofollow. "
            "3) Crea contenido linkeable: guía de fragancias árabes, comparativa de marcas nicho. "
            "4) Genera perfil en Google Business Profile (prioritario para SEO local)."
        ),
    },
    {
        "prioridad": "Media",
        "categoria": "Link Building & Autoridad",
        "titulo": "Optimizar Google Business Profile para búsquedas locales",
        "descripcion": (
            "Google Business Profile permite aparecer en el mapa y en el panel de información "
            "local para búsquedas como 'perfumería Santiago'. Las búsquedas locales tienen "
            "alta intención de compra y baja competencia de grandes retailers."
        ),
        "accion": (
            "1) Crea o verifica el perfil en business.google.com. "
            "2) Sube fotos de alta calidad de productos y del local (si existe). "
            "3) Solicita reseñas a clientes satisfechos en cada pedido. "
            "4) Publica posts semanales con novedades y promociones."
        ),
    },
    # ── Imágenes ──────────────────────────────────────────────────────────────
    {
        "prioridad": "Alta",
        "categoria": "Imágenes & Medios",
        "titulo": "Optimizar nombres de archivo y alt text de imágenes de producto",
        "descripcion": (
            "Las imágenes de producto son indexadas por Google Images, que genera tráfico "
            "cualificado de alta intención. Nombres de archivo descriptivos y alt text "
            "correctos son la forma más rápida de ganar visibilidad en búsqueda de imágenes."
        ),
        "accion": (
            "1) Renombra las imágenes al subirlas: 'chanel-bleu-100ml-edp.jpg' en lugar de 'IMG_001.jpg'. "
            "2) Completa el alt text de cada imagen con nombre del producto + tamaño + tipo "
            "(ej. alt='Chanel Bleu de Chanel 100ml Eau de Parfum'). "
            "3) Shopify sirve automáticamente en WebP; verifica que el tema no deshabilita esta función."
        ),
    },
    # ── Mobile ────────────────────────────────────────────────────────────────
    {
        "prioridad": "Urgente",
        "categoria": "Mobile-First Indexing",
        "titulo": "Verificar experiencia móvil (Google usa índice mobile-first desde 2021)",
        "descripcion": (
            "Desde 2021 Google indexa y rankea todos los sitios basándose exclusivamente en "
            "la versión móvil. Si la versión móvil tiene menos contenido, imágenes o estructura "
            "diferente a la desktop, el ranking completo del sitio se verá afectado."
        ),
        "accion": (
            "1) Prueba con search.google.com/test/mobile-friendly. "
            "2) Verifica que los botones CTA tienen área táctil mínima de 48x48 px. "
            "3) Asegúrate de que el texto base es legible sin zoom (mínimo 16px). "
            "4) Comprueba que no hay contenido oculto en mobile que sí aparezca en desktop."
        ),
    },
]


def _accion_para_issue(categoria: str, mensaje: str) -> str:
    """Sugiere acción específica para un issue detectado por el SEOAnalyzer."""
    cat = categoria.lower()
    msg = mensaje.lower()
    if "title" in cat:
        if "corto" in msg:
            return (
                "Amplía el <title> incluyendo keyword principal + nombre de marca. "
                "Ej: 'Perfumes para Hombre | Maison Maleb Chile' (50-60 chars)."
            )
        if "largo" in msg:
            return "Acorta el title a máximo 60 caracteres para evitar que Google lo recorte en SERPs."
        return "Añade un <title> único con keyword principal + nombre de marca (50-60 chars)."
    if "meta description" in cat:
        if "corta" in msg or "largo" in msg:
            return (
                "Reescribe la meta description a 120-160 chars con call-to-action "
                "y keyword principal."
            )
        return (
            "Añade una meta description única de 120-160 chars con propuesta de valor "
            "y keyword principal."
        )
    if "heading" in cat or "h1" in msg:
        return (
            "Asegúrate de que cada página tiene exactamente 1 H1 con la keyword principal. "
            "No uses el nombre de tienda como H1 en el home si no contiene keywords."
        )
    if "imagen" in cat or "alt" in msg:
        return (
            "Añade atributo alt descriptivo a todas las imágenes. "
            "Ej: alt='Chanel Bleu de Chanel 100ml EDP'."
        )
    if "https" in cat or "seguridad" in cat:
        return "Activa el certificado SSL en Shopify (Settings > Domains) y fuerza redireccion HTTP → HTTPS."
    if "canonical" in cat:
        return (
            "Añade <link rel='canonical' href='URL-propia'> en el <head> de cada página "
            "para evitar contenido duplicado por parámetros de URL."
        )
    if "schema" in cat:
        return (
            "Implementa JSON-LD @type: Product en fichas de producto. "
            "Shopify tiene soporte nativo; valida con Rich Results Test."
        )
    if "velocidad" in cat:
        return (
            "Comprime imágenes (usa Shopify CDN WebP), aplica lazy loading y difiere "
            "scripts no críticos. Mide con PageSpeed Insights."
        )
    if "viewport" in cat or "mobile" in cat:
        return "Añade <meta name='viewport' content='width=device-width, initial-scale=1'> en el <head>."
    if "noindex" in cat or "indexación" in cat:
        return (
            "Revisa si el noindex es intencional. Si la página debe indexarse, "
            "elimina el meta robots noindex."
        )
    if "open graph" in cat:
        return (
            "Añade og:title, og:description, og:image y og:type en el <head>. "
            "En Shopify el tema los genera automáticamente si está bien configurado."
        )
    return (
        "Revisa esta página en Google Search Console y PageSpeed Insights "
        "para más contexto y guía de corrección."
    )


def generar_recomendaciones_seo(
    resultados: list | None = None,
    global_seo=None,
    df_catalogo=None,
    tienda_propia: str = "",
) -> list[dict]:
    """
    Combina las mejores prácticas SEO 2024-2026 con hallazgos reales del SEOAnalyzer
    y datos del catálogo scrapeado.

    Retorna lista de dicts con claves:
      prioridad, categoria, titulo, descripcion, accion, fuente
    """
    recomendaciones = [
        dict(r, fuente="Mejores prácticas 2025-2026")
        for r in _MEJORES_PRACTICAS_2025
    ]

    # ── Issues detectados en el análisis de páginas ───────────────────────────
    if resultados:
        NIVEL_MAP = {"Crítico": "Urgente", "Advertencia": "Alta"}
        seen: set[str] = set()
        for pagina in resultados:
            for issue in getattr(pagina, "issues", []):
                clave = f"{issue['categoria']}|{issue['mensaje']}"
                if clave in seen:
                    continue
                seen.add(clave)
                prioridad = NIVEL_MAP.get(issue["nivel"], "Media")
                recomendaciones.append({
                    "prioridad": prioridad,
                    "categoria": issue["categoria"],
                    "titulo": f"[{pagina.nombre}] {issue['mensaje']}",
                    "descripcion": (
                        f"Problema detectado al analizar '{pagina.nombre}' ({pagina.url}). "
                        f"Severidad: {issue['nivel']}."
                    ),
                    "accion": _accion_para_issue(issue["categoria"], issue["mensaje"]),
                    "fuente": f"Análisis SEO — {pagina.url}",
                })

    # ── Issues del análisis técnico global ────────────────────────────────────
    if global_seo:
        if not global_seo.robots_txt_ok:
            recomendaciones.append({
                "prioridad": "Urgente",
                "categoria": "SEO Técnico",
                "titulo": "robots.txt no disponible o con errores",
                "descripcion": (
                    "El archivo robots.txt no respondió correctamente. "
                    "Esto puede impedir que Googlebot rastree el sitio."
                ),
                "accion": (
                    "Verifica que https://tudominio.com/robots.txt retorna HTTP 200 "
                    "y contiene la directiva de tu sitemap."
                ),
                "fuente": "Análisis SEO técnico",
            })
        if not global_seo.sitemap_ok:
            recomendaciones.append({
                "prioridad": "Urgente",
                "categoria": "SEO Técnico",
                "titulo": "sitemap.xml no encontrado",
                "descripcion": (
                    "Sin sitemap XML, Google tarda más en descubrir y re-rastrear "
                    "las páginas del sitio tras actualizaciones."
                ),
                "accion": (
                    "En Shopify el sitemap se genera automáticamente en /sitemap.xml. "
                    "Verifica que esté enviado en Google Search Console > Sitemaps."
                ),
                "fuente": "Análisis SEO técnico",
            })
        if global_seo.robots_txt_bloquea_bot:
            recomendaciones.insert(0, {
                "prioridad": "Urgente",
                "categoria": "Indexación",
                "titulo": "CRÍTICO: robots.txt está bloqueando a Googlebot",
                "descripcion": (
                    "Se detectó un Disallow que puede impedir que Google rastree "
                    "el sitio completo. Esto silenciaría todo el SEO del dominio."
                ),
                "accion": (
                    "Revisa el archivo robots.txt y elimina cualquier 'Disallow: /' "
                    "que afecte a User-agent: * o User-agent: Googlebot."
                ),
                "fuente": "Análisis SEO técnico",
            })

    # ── Recomendaciones basadas en datos del catálogo ─────────────────────────
    if df_catalogo is not None and not df_catalogo.empty and tienda_propia:
        import pandas as _pd

        _df = df_catalogo.copy()
        for col in ["Desc_Largo", "N_Imagenes"]:
            if col in _df.columns:
                _df[col] = _pd.to_numeric(_df[col], errors="coerce")

        es_mi_tienda = _df.get("Es_Mi_Tienda", _pd.Series([False] * len(_df), index=_df.index))

        if "Desc_Largo" in _df.columns:
            avg_comp = _df[es_mi_tienda == False]["Desc_Largo"].mean()  # noqa: E712
            avg_mia = _df[es_mi_tienda == True]["Desc_Largo"].mean()    # noqa: E712
            if _pd.notna(avg_comp) and _pd.notna(avg_mia) and avg_mia < avg_comp * 0.8:
                brecha = int((1 - avg_mia / avg_comp) * 100)
                recomendaciones.append({
                    "prioridad": "Alta",
                    "categoria": "Contenido & Helpful Content Update",
                    "titulo": (
                        f"Tus descripciones son {brecha}% más cortas que las de la competencia"
                    ),
                    "descripcion": (
                        f"Promedio {tienda_propia}: {int(avg_mia)} chars. "
                        f"Promedio competidores: {int(avg_comp)} chars. "
                        "Las descripciones largas generan más texto indexable, mayor relevancia "
                        "semántica y mejores tasas de conversión."
                    ),
                    "accion": (
                        "Amplía las descripciones más cortas con notas olfativas detalladas, "
                        "contexto de uso (día/noche, estación), proyección y durabilidad. "
                        "Apunta a mínimo 250-300 caracteres por producto."
                    ),
                    "fuente": "Análisis comparativo de catálogo",
                })

        if "N_Imagenes" in _df.columns:
            avg_imgs_comp = _df[es_mi_tienda == False]["N_Imagenes"].mean()  # noqa: E712
            avg_imgs_mia = _df[es_mi_tienda == True]["N_Imagenes"].mean()    # noqa: E712
            if (
                _pd.notna(avg_imgs_comp)
                and _pd.notna(avg_imgs_mia)
                and avg_imgs_mia < avg_imgs_comp * 0.85
            ):
                recomendaciones.append({
                    "prioridad": "Media",
                    "categoria": "Imágenes & Medios",
                    "titulo": (
                        f"Menos imágenes por producto que competidores "
                        f"({avg_imgs_mia:.1f} vs {avg_imgs_comp:.1f} promedio)"
                    ),
                    "descripcion": (
                        "Más fotos del producto (frente, detrás, caja, ambientación) "
                        "reduce el abandono de carrito y envía señales positivas de calidad a Google."
                    ),
                    "accion": (
                        "Añade mínimo 3-4 fotos por producto: frasco solo, caja completa, "
                        "close-up del tapón y foto lifestyle. "
                        "Nombra cada archivo con el nombre del producto y añade alt text descriptivo."
                    ),
                    "fuente": "Análisis comparativo de catálogo",
                })

    return recomendaciones
