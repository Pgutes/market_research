import re
import time
import logging
import requests
import pandas as pd
from datetime import datetime
from statistics import mean, stdev

from scrapers.shared_config import STOP_WORDS as _STOP_WORDS, DEFAULT_HEADERS, get_with_retry

logger = logging.getLogger(__name__)

# ─── Configuración ────────────────────────────────────────────────────────────
MI_TIENDA = "Maison Maleb"

# Formato: "Nombre": ("url_base", "plataforma", "search_path")
# Plataformas soportadas: "shopify", "jumpseller"
TIENDAS = {
    "Maison Maleb":    ("https://maisonmaleb.cl",          "shopify",     ""),
    "Elite Perfumes":  ("https://www.eliteperfumes.cl",    "shopify",     ""),
    "Silk Perfumes":   ("https://silkperfumes.cl",         "shopify",     ""),
    "Sairam":          ("https://sairam.cl",               "jumpseller",  "/search"),
    "La Perfumeria":   ("https://laperfumeriaonline.cl",   "jumpseller",  "/search"),
    "Lo Doro":         ("https://www.lodoro.cl",           "shopify",     ""),
    "Al Arab":         ("https://www.alarab.cl",           "jumpseller",  "/search"),
    "Multimarcas":     ("https://multimarcasperfumes.cl",  "shopify",     ""),
}

# _STOP_WORDS importadas desde shared_config

MIN_KEYWORDS_MATCH = 2


# ─── Scraper ──────────────────────────────────────────────────────────────────
class ScraperPerfumeria:
    def __init__(self):
        self.headers = DEFAULT_HEADERS.copy()
        self.productos = []
        self.fecha_scrape = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def scraping_tienda(self, url_base: str, tienda_nombre: str, plataforma: str,
                        marcas: list[str] | None = None,
                        search_path: str = "/buscar") -> int:
        """Despacha al scraper correcto según la plataforma."""
        if plataforma == "shopify":
            return self.scraping_shopify(url_base, tienda_nombre)
        elif plataforma == "jumpseller":
            return self.scraping_jumpseller(url_base, tienda_nombre, marcas=marcas, search_path=search_path)
        else:
            print(f"  [ERROR] Plataforma desconocida: {plataforma}")
            return 0

    def scraping_shopify(self, url_base: str, tienda_nombre: str) -> int:
        pagina = 1
        total = 0

        while True:
            url = f"{url_base}/products.json?limit=250&page={pagina}"
            try:
                resp = get_with_retry(url, headers=self.headers, timeout=20)
                if resp is None:
                    break
                resp.raise_for_status()
                productos_json = resp.json().get("products", [])

                if not productos_json:
                    break

                for p in productos_json:
                    nombre            = p.get("title", "").strip()
                    variant           = p.get("variants", [{}])[0]

                    precio_venta      = float(variant.get("price") or 0)
                    precio_normal_raw = variant.get("compare_at_price")
                    precio_normal     = float(precio_normal_raw) if precio_normal_raw else precio_venta
                    ml                = self._extraer_ml(nombre)
                    precio_ml         = round(precio_venta / ml, 1) if ml and ml > 0 else None
                    tags_raw  = p.get("tags", "") or ""
                    if isinstance(tags_raw, list):
                        tags = ", ".join(t.strip().lower() for t in tags_raw if t.strip())
                    else:
                        tags = ", ".join(t.strip().lower() for t in tags_raw.split(",") if t.strip())
                    publicado_en      = (p.get("published_at") or "")[:10]
                    n_variantes       = len(p.get("variants", []))
                    n_imagenes        = len(p.get("images", []))
                    desc_largo        = len((p.get("body_html") or "").strip())

                    self.productos.append({
                        "Tienda":          tienda_nombre,
                        "Es_Mi_Tienda":    tienda_nombre == MI_TIENDA,
                        "Nombre":          nombre,
                        "Marca":           p.get("vendor", "").strip(),
                        "ML":              ml,
                        "Precio_ML":       precio_ml,
                        "Clave_Matching":  self._normalizar_nombre(nombre),
                        "Precio":          precio_venta,
                        "Precio_Normal":   precio_normal,
                        "Tags":            tags,
                        "Publicado_En":    publicado_en,
                        "N_Variantes":     n_variantes,
                        "N_Imagenes":      n_imagenes,
                        "Desc_Largo":      desc_largo,
                        "URL":             f"{url_base}/products/{p.get('handle', '')}",
                        "Fecha_Scrape":    self.fecha_scrape,
                    })
                    total += 1

                logger.info(f"{tienda_nombre} pág.{pagina}: {len(productos_json)} productos")

                if len(productos_json) < 250:
                    break
                pagina += 1
                time.sleep(1)

            except requests.exceptions.RequestException as e:
                logger.error(f"Error en {tienda_nombre} pág.{pagina}: {e}")
                print(f"  [ERROR] Error en {tienda_nombre}: {e}")
                break

        logger.info(f"[OK] {tienda_nombre}: {total} productos totales")
        print(f"  [OK] {tienda_nombre}: {total} productos extraídos")
        return total

    def scraping_jumpseller(self, url_base: str, tienda_nombre: str,
                            marcas: list[str] | None = None,
                            search_path: str = "/buscar") -> int:
        from bs4 import BeautifulSoup
        from urllib.parse import quote_plus

        headers_html = {**self.headers, "Accept": "text/html,application/xhtml+xml"}
        total  = 0
        vistos = set()

        def _parsear_pagina(soup):
            prods = []
            for bloque in soup.select("h2.product-block__title"):
                a_tag = bloque.select_one("a.product-block__name")
                if not a_tag:
                    continue
                nombre   = a_tag.get_text(strip=True)
                href     = a_tag.get("href", "")
                url_prod = href if href.startswith("http") else f"{url_base}{href}"
                contenedor = bloque.find_parent(class_="product-block__content") or bloque.parent
                marca_tag  = contenedor.select_one("span.product-block__brand") if contenedor else None
                marca      = marca_tag.get_text(strip=True) if marca_tag else ""
                precio_tag = (
                    contenedor.select_one("div.product-block__price--new") or
                    contenedor.select_one("div.product-block__price")
                ) if contenedor else None
                precio_txt    = precio_tag.get_text(strip=True) if precio_tag else "0"
                precio        = self._limpiar_precio(precio_txt)
                normal_tag    = contenedor.select_one("div.product-block__price--old") if contenedor else None
                normal_txt    = normal_tag.get_text(strip=True) if normal_tag else precio_txt
                precio_normal = self._limpiar_precio(normal_txt)
                _ml_jumps     = self._extraer_ml(nombre)
                prods.append({
                    "Tienda":         tienda_nombre,
                    "Es_Mi_Tienda":   tienda_nombre == MI_TIENDA,
                    "Nombre":         nombre,
                    "Marca":          marca,
                    "ML":             _ml_jumps,
                    "Precio_ML":      round(precio / _ml_jumps, 1) if _ml_jumps and _ml_jumps > 0 else None,
                    "Clave_Matching": self._normalizar_nombre(nombre),
                    "Precio":         precio,
                    "Precio_Normal":  precio_normal,
                    "Tags":           "",
                    "Publicado_En":   "",
                    "N_Variantes":    None,
                    "N_Imagenes":     None,
                    "Desc_Largo":     None,
                    "URL":            url_prod,
                    "Fecha_Scrape":   self.fecha_scrape,
                })
            return prods

        def _recorrer_paginas(url_base_query: str) -> int:
            nonlocal total
            pagina   = 1
            subtotal = 0
            sep      = "&" if "?" in url_base_query else "?"
            while True:
                url = f"{url_base_query}{sep}page={pagina}"
                try:
                    resp = get_with_retry(url, headers=headers_html, timeout=20)
                    if resp is None:
                        break
                    if resp.status_code == 404:
                        break
                    resp.raise_for_status()
                    soup  = BeautifulSoup(resp.text, "html.parser")
                    prods = _parsear_pagina(soup)
                    if not prods:
                        break
                    for p in prods:
                        clave = (p["Nombre"], p["Precio"])
                        if clave not in vistos:
                            vistos.add(clave)
                            self.productos.append(p)
                            total    += 1
                            subtotal += 1
                    logger.info(f"{tienda_nombre} pág.{pagina}: {len(prods)} productos")
                    pagina += 1
                    time.sleep(2)
                except requests.exceptions.RequestException as e:
                    logger.error(f"Error en {tienda_nombre} {url}: {e}")
                    print(f"  [ERROR] {tienda_nombre}: {e}")
                    break
            return subtotal

        if marcas:
            print(f"  [INFO] Filtrando por {len(marcas)} marcas en {tienda_nombre} ({search_path})...")
            for i, marca in enumerate(marcas):
                if i > 0:
                    time.sleep(3)
                n = _recorrer_paginas(f"{url_base}{search_path}?q={quote_plus(marca)}")
                if n > 0:
                    print(f"    -> {marca}: {n} productos")
        elif search_path:
            # Si hay search_path pero no marcas, recorrer todas las páginas
            _recorrer_paginas(f"{url_base}{search_path}")
        else:
            # Intentar rutas comunes de catálogo para tiendas sin search_path explícito
            for ruta in ["/collections/all", "/products", "/perfume", "/"]:
                n = _recorrer_paginas(f"{url_base}{ruta}")
                if n > 0:
                    break

        logger.info(f"[OK] {tienda_nombre}: {total} productos totales")
        print(f"  [OK] {tienda_nombre}: {total} productos extraídos")
        return total

    @staticmethod
    def _limpiar_precio(texto: str) -> float:
        limpio = re.sub(r'[^\d]', '', texto)
        return float(limpio) if limpio else 0.0

    @staticmethod
    def _extraer_ml(nombre: str) -> int | None:
        match = re.search(r'(\d+(?:[.,]\d+)?)\s*ml', nombre, re.IGNORECASE)
        if match:
            return int(float(match.group(1).replace(',', '.')))
        return None

    @staticmethod
    def _normalizar_nombre(nombre: str) -> str:
        s = nombre.lower()
        s = re.sub(r'[^\w\s]', ' ', s)
        s = re.sub(r'\b\d+\s*ml\b', '', s)
        s = re.sub(r'\b\d+\b', '', s)
        tokens = [t for t in s.split() if t and t not in _STOP_WORDS]
        return ' '.join(tokens)

    @staticmethod
    def _keywords_match(nombre_mio: str, nombre_comp: str) -> bool:
        palabras = nombre_mio.split()
        if len(palabras) < MIN_KEYWORDS_MATCH:
            return False
        return all(p in nombre_comp.split() for p in palabras)

    # ── Comparativa de precios ─────────────────────────────────────────────

    def comparar_precios(self, df: pd.DataFrame) -> pd.DataFrame:
        mi_df        = df[df["Es_Mi_Tienda"]].copy()
        comp_df      = df[~df["Es_Mi_Tienda"]].copy()
        competidores = comp_df["Tienda"].unique().tolist()

        # Índice por (tienda, ml) para búsqueda rápida con ML
        indice_ml: dict[tuple, list] = {}
        # Índice por tienda para fallback sin ML
        indice_tienda: dict[str, list] = {}
        for _, row in comp_df.iterrows():
            clave_ml = (row["Tienda"], row["ML"])
            indice_ml.setdefault(clave_ml, []).append(row)
            indice_tienda.setdefault(row["Tienda"], []).append(row)

        filas = []

        for _, mi_prod in mi_df.iterrows():
            mi_ml = mi_prod["ML"]
            fila = {
                "Marca":               mi_prod["Marca"],
                f"Nombre_{MI_TIENDA}": mi_prod["Nombre"],
                f"Precio_{MI_TIENDA}": mi_prod["Precio"],
            }

            tiene_algun_match = False

            for competidor in competidores:
                # Con ML: buscar en candidatos del mismo volumen
                # Sin ML: buscar en todos los productos del competidor
                if mi_ml is not None:
                    candidatos = indice_ml.get((competidor, mi_ml), [])
                else:
                    candidatos = indice_tienda.get(competidor, [])

                mejor_match = None
                mejor_score = 0

                for comp_prod in candidatos:
                    clave_mia  = mi_prod["Clave_Matching"]
                    clave_comp = comp_prod["Clave_Matching"]
                    if self._keywords_match(clave_mia, clave_comp):
                        score = sum(1 for p in clave_mia.split() if p in clave_comp.split())
                        if score > mejor_score:
                            mejor_score = score
                            mejor_match = comp_prod

                if mejor_match is not None:
                    tiene_algun_match = True
                    diff     = mi_prod["Precio"] - mejor_match["Precio"]
                    diff_pct = (diff / mejor_match["Precio"] * 100) if mejor_match["Precio"] else None

                    if diff < 0:
                        ventaja = "✅ Más barato"
                    elif diff > 0:
                        ventaja = "⚠️  Más caro"
                    else:
                        ventaja = "〒 Mismo precio"

                    fila[f"Precio_{competidor}"]         = mejor_match["Precio"]
                    fila[f"Diferencia_CLP_{competidor}"] = round(diff)
                    fila[f"Diferencia_%_{competidor}"]   = round(diff_pct, 1) if diff_pct is not None else None
                    fila[f"Ventaja_{competidor}"]        = ventaja
                else:
                    fila[f"Precio_{competidor}"]         = None
                    fila[f"Diferencia_CLP_{competidor}"] = None
                    fila[f"Diferencia_%_{competidor}"]   = None
                    fila[f"Ventaja_{competidor}"]        = "—"

            if tiene_algun_match:
                filas.append(fila)

        df_comp = pd.DataFrame(filas)
        if not df_comp.empty:
            df_comp = df_comp.sort_values(f"Nombre_{MI_TIENDA}", ascending=True)
        return df_comp
