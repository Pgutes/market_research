import re
import time
import logging
import requests
import pandas as pd
from datetime import datetime

from scrapers.shared_config import STOP_WORDS as _STOP_WORDS, DEFAULT_HEADERS, get_with_retry

logger = logging.getLogger(__name__)

# ─── Configuración ────────────────────────────────────────────────────────────
TIENDAS_SHOPIFY: dict[str, list[str]] = {
    "Elite Perfumes": [
        "https://www.eliteperfumes.cl/collections/mas-vendidos?sort_by=best-selling",
    ],
    "Silk Perfumes": [
        "https://silkperfumes.cl/collections/8-perfumes-de-hombres-mas-vendidos?sort_by=best-selling",
        "https://silkperfumes.cl/collections/perfumes-de-mujer-mas-vendidos?sort_by=best-selling",
    ],
    "Lo Doro": [
        "https://www.lodoro.cl/collections/los-mas-vendidos?sort_by=best-selling",
    ],
    "Multimarcas": [
        "https://multimarcasperfumes.cl/collections/productos-destacados/?sort_by=best-selling",
    ],
    "Deluxe Perfumes": [
            "https://deluxeperfumes.cl/collections/lo-mas-vendido?sort_by=best-selling&grid=default",
        ],
        
}

LIMITE_POR_COLECCION = 50
TOP_N = 10

# _STOP_WORDS importadas desde shared_config


# ─── Scraper ──────────────────────────────────────────────────────────────────
class ScraperPopulares:

    def __init__(self):
        self.headers = DEFAULT_HEADERS.copy()
        self.resultados: list[dict] = []
        self.fecha_scrape = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    def _get_coleccion_url(self, coleccion_url: str) -> list[dict]:
        base     = coleccion_url.split("?")[0].rstrip("/")
        productos = []
        pagina   = 1

        while len(productos) < LIMITE_POR_COLECCION:
            lote = min(LIMITE_POR_COLECCION - len(productos), 250)
            url  = f"{base}/products.json?limit={lote}&page={pagina}"
            try:
                resp = get_with_retry(url, headers=self.headers, timeout=15)
                if resp is None:
                    break
                if resp.status_code == 404:
                    logger.warning(f"404 para coleccion: {base}")
                    break
                resp.raise_for_status()
                lote_json = resp.json().get("products", [])
                if not lote_json:
                    break
                productos.extend(lote_json)
                if len(lote_json) < lote:
                    break
                pagina += 1
                time.sleep(1)
            except requests.exceptions.RequestException as e:
                logger.error(f"Error GET {url}: {e}")
                break

        return productos

    def scraping_tienda(self, tienda_nombre: str, coleccion_urls: list[str]) -> int:
        vistos_handles: set[str] = set()
        combinados: list[dict]   = []

        for col_url in coleccion_urls:
            datos = self._get_coleccion_url(col_url)
            logger.info(f"{tienda_nombre} | {col_url}: {len(datos)} productos")
            for p in datos:
                handle = p.get("handle", "")
                if handle and handle not in vistos_handles:
                    vistos_handles.add(handle)
                    combinados.append(p)

        if not combinados:
            print(f"  [WARN] {tienda_nombre}: sin productos.")
            return 0

        top      = combinados[:TOP_N]
        url_base = "/".join(coleccion_urls[0].split("/")[:3])

        for posicion, p in enumerate(top, start=1):
            nombre            = p.get("title", "").strip()
            variant           = p.get("variants", [{}])[0]
            precio_venta      = float(variant.get("price") or 0)
            precio_normal_raw = variant.get("compare_at_price")
            precio_normal     = float(precio_normal_raw) if precio_normal_raw else precio_venta
            tiene_descuento   = precio_normal > precio_venta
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

            self.resultados.append({
                "Tienda":        tienda_nombre,
                "Posicion":      posicion,
                "Nombre":        nombre,
                "Marca":         p.get("vendor", "").strip(),
                "ML":            ml,
                "Precio_ML":     precio_ml,
                "Precio":        precio_venta,
                "Precio_Normal": precio_normal,
                "Descuento_%":   round((precio_normal - precio_venta) / precio_normal * 100, 1)
                                 if tiene_descuento and precio_normal else 0.0,
                "Disponible":    variant.get("available", True),
                "Tags":          tags,
                "Publicado_En":  publicado_en,
                "N_Variantes":   n_variantes,
                "N_Imagenes":    n_imagenes,
                "Desc_Largo":    desc_largo,
                "URL":           f"{url_base}/products/{p.get('handle', '')}",
                "Clave":         self._normalizar(nombre),
                "Fecha_Scrape":  self.fecha_scrape,
            })

        print(f"  [OK] {tienda_nombre}: top {len(top)} de {len(combinados)} productos únicos")
        return len(top)

    def tabla_maestra(self, df: pd.DataFrame) -> pd.DataFrame:
        # Usar las tiendas presentes en los datos, no el dict global
        tiendas = list(df["Tienda"].unique()) if not df.empty else []
        grupos: dict[str, dict] = {}

        for _, row in df.iterrows():
            clave  = row["Clave"]
            tienda = row["Tienda"]
            if not clave:
                continue
            if clave not in grupos:
                grupos[clave] = {}
            if tienda not in grupos[clave] or row["Posicion"] < grupos[clave][tienda]["Posicion"]:
                grupos[clave][tienda] = row

        filas = []
        for clave, por_tienda in grupos.items():
            nombre_repr = min((r["Nombre"] for r in por_tienda.values()), key=len)
            marca       = next((r["Marca"] for r in por_tienda.values() if r["Marca"]), "")
            score_total = sum(
                max(TOP_N + 1 - int(r["Posicion"]), 0)
                for r in por_tienda.values()
            )
            fila: dict = {
                "Score_Total":           score_total,
                "N_Tiendas":             len(por_tienda),
                "Nombre_Representativo": nombre_repr,
                "Marca":                 marca,
            }
            for tienda in tiendas:
                if tienda in por_tienda:
                    fila[f"Pos_{tienda}"]    = int(por_tienda[tienda]["Posicion"])
                    fila[f"Precio_{tienda}"] = por_tienda[tienda]["Precio"]
                else:
                    fila[f"Pos_{tienda}"]    = None
                    fila[f"Precio_{tienda}"] = None
            filas.append(fila)

        if not filas:
            return pd.DataFrame()

        df_m = pd.DataFrame(filas)
        df_m = df_m.sort_values("Score_Total", ascending=False).reset_index(drop=True)
        df_m.insert(0, "Rank", df_m.index + 1)
        return df_m

    @staticmethod
    def _extraer_ml(nombre: str) -> int | None:
        match = re.search(r'(\d+(?:[.,]\d+)?)\s*ml', nombre, re.IGNORECASE)
        if match:
            return int(float(match.group(1).replace(',', '.')))
        return None

    @staticmethod
    def _normalizar(nombre: str) -> str:
        s = nombre.lower()
        s = re.sub(r'[^\w\s]', ' ', s)
        s = re.sub(r'\b\d+\s*ml\b', '', s)
        s = re.sub(r'\b\d+\b', '', s)
        tokens = [t for t in s.split() if t and t not in _STOP_WORDS]
        return ' '.join(tokens)
