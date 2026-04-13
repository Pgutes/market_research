"""Vista: Reportes — Exportar datos a CSV o Google Sheets.

CSV: Descarga directa desde session_state (sin configuración extra).
Google Sheets: Requiere Service Account JSON de Google Cloud.
  Scopes necesarios: https://www.googleapis.com/auth/spreadsheets

Cómo crear el Service Account:
  1. Google Cloud Console → IAM → Cuentas de servicio → Crear
  2. Descargar la clave JSON
  3. Compartir el Google Sheet con el email del service account (como Editor)
  4. Subir el JSON aquí
"""

from __future__ import annotations

import io
import json
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _section(title: str, sub: str = "") -> None:
    sub_html = f'<p style="color:var(--fd-muted);margin:0 0 1rem;font-size:.875rem">{sub}</p>' if sub else ""
    st.markdown(
        f'<h3 style="color:var(--fd-text);margin:1.5rem 0 .25rem;font-size:1.1rem;font-weight:700">'
        f'{title}</h3>{sub_html}',
        unsafe_allow_html=True,
    )


def _df_to_csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")  # utf-8-sig para compatibilidad Excel


def _df_to_xlsx(datasets: dict[str, pd.DataFrame]) -> bytes:
    """Crea un archivo Excel con múltiples hojas."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for sheet_name, df in datasets.items():
            safe_name = sheet_name[:31]  # Excel max 31 chars
            df.to_excel(writer, sheet_name=safe_name, index=False)
    return buf.getvalue()


# ─── Fuentes de datos disponibles ────────────────────────────────────────────

def _collect_available_data() -> dict[str, pd.DataFrame | None]:
    """Recopila todos los DataFrames disponibles en session_state."""
    ss = st.session_state

    def _safe(key: str) -> pd.DataFrame | None:
        val = ss.get(key)
        if isinstance(val, pd.DataFrame) and not val.empty:
            return val
        return None

    return {
        "Comparativa de precios": _safe("df_all"),
        "Más vendidos": _safe("df_populares"),
        "Keywords — Volúmenes": _safe("kw_volumes_df"),
        "Keywords — Ideas": _safe("kw_ideas_df"),
        "Keyword Gap": _safe("kw_gap_df"),
        "Backlinks": _safe("bl_df_bl"),
        "Dominios referentes": _safe("bl_df_rd"),
        "Textos ancla": _safe("bl_df_anc"),
        "Rank Tracker — Últimas posiciones": (
            _load_latest_rankings()
        ),
        "Meta Ads": _safe("social_ads_df"),
        "Instagram métricas": _safe("social_ig_df"),
        "Google Ads — Campañas": _safe("gads_campaigns_df"),
        "Google Ads — Keywords": _safe("gads_kw_df"),
        "Google Ads — Diario": _safe("gads_daily_df"),
        "TikTok — Videos": _safe("tt_videos_df"),
        "TikTok — Campañas": _safe("tt_campanas_df"),
    }


def _load_latest_rankings() -> pd.DataFrame | None:
    """Intenta cargar el último snapshot del rank tracker."""
    try:
        from scrapers.position_tracker import get_latest_positions, _load_store
        store = _load_store()
        if not store:
            return None
        # Tomar el primer dominio disponible
        domain = next(iter(store))
        df = get_latest_positions(domain)
        return df if not df.empty else None
    except Exception:
        return None


# ─── Exportar a Google Sheets ─────────────────────────────────────────────────

def _sheets_export(
    service_account_info: dict,
    spreadsheet_id: str,
    sheet_name: str,
    df: pd.DataFrame,
) -> None:
    """Exporta un DataFrame a una hoja de Google Sheets.

    Crea/sobreescribe la hoja con nombre sheet_name.
    """
    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Faltan dependencias: google-auth, google-api-python-client. "
            "Ya deberían estar instaladas — verifica requirements.txt."
        ) from exc

    creds = Credentials.from_service_account_info(
        service_account_info,
        scopes=["https://www.googleapis.com/auth/spreadsheets"],
    )
    service = build("sheets", "v4", credentials=creds)
    sheets = service.spreadsheets()

    # Obtener hojas existentes
    meta = sheets.get(spreadsheetId=spreadsheet_id).execute()
    existing_sheets = [s["properties"]["title"] for s in meta.get("sheets", [])]

    if sheet_name not in existing_sheets:
        # Crear hoja nueva
        sheets.batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": sheet_name}}}]},
        ).execute()

    # Preparar datos: encabezados + filas
    df_clean = df.copy()
    df_clean = df_clean.fillna("")
    # Convertir datetime a string para serialización JSON
    for col in df_clean.select_dtypes(include=["datetime64[ns]", "datetimetz"]).columns:
        df_clean[col] = df_clean[col].astype(str)

    values = [df_clean.columns.tolist()] + df_clean.values.tolist()

    # Limpiar hoja y escribir
    sheets.values().clear(
        spreadsheetId=spreadsheet_id,
        range=f"'{sheet_name}'!A1:ZZ",
    ).execute()

    sheets.values().update(
        spreadsheetId=spreadsheet_id,
        range=f"'{sheet_name}'!A1",
        valueInputOption="RAW",
        body={"values": values},
    ).execute()


# ─── Render ───────────────────────────────────────────────────────────────────

def render() -> None:
    st.markdown(
        '<h2 style="color:var(--fd-text);margin-bottom:.25rem;font-size:1.4rem;font-weight:800">'
        'Reportes & Exportación</h2>'
        '<p style="color:var(--fd-muted);margin-bottom:1.5rem;font-size:.9rem">'
        'Descarga CSV · Excel multi-hoja · Exportar a Google Sheets</p>',
        unsafe_allow_html=True,
    )

    available = _collect_available_data()
    loaded = {k: v for k, v in available.items() if v is not None}
    missing = [k for k, v in available.items() if v is None]

    # ── Estado de datos disponibles ───────────────────────────────────────────
    _section("Datos disponibles en esta sesión")

    if loaded:
        col_a, col_b = st.columns(2)
        items = list(loaded.items())
        mid = len(items) // 2
        for col, chunk in [(col_a, items[:mid]), (col_b, items[mid:])]:
            for name, df in chunk:
                col.markdown(
                    f'<div style="padding:.3rem .5rem;margin:.2rem 0;border-radius:6px;'
                    f'background:var(--fd-surface);font-size:.85rem">'
                    f'<span style="color:var(--fd-success)">●</span> '
                    f'<strong>{name}</strong> — {len(df):,} filas × {len(df.columns)} columnas'
                    f'</div>',
                    unsafe_allow_html=True,
                )
    else:
        st.info("No hay datos cargados en esta sesión. Ve a las secciones del dashboard y carga datos primero.", icon="ℹ️")

    if missing:
        with st.expander(f"Ver {len(missing)} fuentes sin datos"):
            for name in missing:
                st.markdown(
                    f'<span style="color:var(--fd-muted);font-size:.82rem">○ {name}</span>',
                    unsafe_allow_html=True,
                )

    if not loaded:
        return

    st.markdown("---")

    # ── Exportar CSV / Excel ───────────────────────────────────────────────────
    tab_csv, tab_xlsx, tab_gsheets = st.tabs([
        "Descargar CSV",
        "Excel multi-hoja",
        "Google Sheets",
    ])

    with tab_csv:
        _section("Descarga por fuente")
        timestamp = datetime.now().strftime("%Y%m%d")

        for name, df in loaded.items():
            safe_name = name.lower().replace(" ", "_").replace("—", "").replace(" ", "_")
            cols = st.columns([3, 1])
            cols[0].markdown(
                f'<div style="padding:.5rem;font-size:.9rem;color:var(--fd-text)">'
                f'{name} <span style="color:var(--fd-muted)">({len(df):,} filas)</span></div>',
                unsafe_allow_html=True,
            )
            csv_bytes = _df_to_csv(df)
            cols[1].download_button(
                "CSV",
                data=csv_bytes,
                file_name=f"{safe_name}_{timestamp}.csv",
                mime="text/csv",
                key=f"dl_csv_{safe_name}",
            )

    with tab_xlsx:
        _section(
            "Excel con todas las fuentes",
            "Genera un archivo .xlsx con cada fuente en una hoja separada."
        )

        selected_sheets = st.multiselect(
            "Seleccionar fuentes a incluir",
            list(loaded.keys()),
            default=list(loaded.keys()),
            key="export_xlsx_sel",
        )

        if selected_sheets:
            if st.button("Generar Excel", key="btn_gen_xlsx", type="primary"):
                with st.spinner("Generando archivo Excel…"):
                    datasets = {k: loaded[k] for k in selected_sheets}
                    xlsx_bytes = _df_to_xlsx(datasets)
                    st.session_state["_xlsx_bytes"] = xlsx_bytes
                    st.success(f"Excel generado con {len(datasets)} hojas.")

            if st.session_state.get("_xlsx_bytes"):
                st.download_button(
                    "Descargar Excel",
                    data=st.session_state["_xlsx_bytes"],
                    file_name=f"fulldash_export_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="dl_xlsx_final",
                )

    with tab_gsheets:
        _section(
            "Exportar a Google Sheets",
            "Envía datos directamente a un Google Sheet existente."
        )

        with st.expander("Cómo obtener el Service Account JSON"):
            st.markdown("""
1. Ve a **[Google Cloud Console](https://console.cloud.google.com)** → IAM → **Cuentas de servicio**.
2. Crea una cuenta de servicio nueva → asigna rol **Editor**.
3. Pestaña **Claves** → Agregar clave → JSON → descarga el archivo.
4. Habilita la **Google Sheets API** en la biblioteca de APIs.
5. Abre tu Google Sheet → Compartir → añade el email del service account como **Editor**.
""")

        svc_file = st.file_uploader(
            "Service Account JSON",
            type=["json"],
            key="gsheets_svc_file",
            help="Archivo JSON de la cuenta de servicio de Google Cloud.",
        )

        spreadsheet_id = st.text_input(
            "ID del Google Sheet",
            placeholder="1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms",
            help="El ID está en la URL del sheet: docs.google.com/spreadsheets/d/**ID**/edit",
            key="gsheets_sheet_id",
        )

        if svc_file and spreadsheet_id:
            try:
                svc_info = json.loads(svc_file.read().decode("utf-8"))
            except json.JSONDecodeError:
                st.error("El archivo no es un JSON válido.")
                return

            st.markdown("---")
            _section("Seleccionar datos a exportar")

            for name, df in loaded.items():
                col_check, col_sheet, col_btn = st.columns([2, 2, 1])
                do_export = col_check.checkbox(name, key=f"gs_chk_{name}")
                if do_export:
                    sheet_tab_name = col_sheet.text_input(
                        "Nombre de hoja",
                        value=name[:31],
                        key=f"gs_tabname_{name}",
                        label_visibility="collapsed",
                    )
                    if col_btn.button("Exportar", key=f"gs_btn_{name}"):
                        with st.spinner(f"Exportando '{name}'…"):
                            try:
                                _sheets_export(svc_info, spreadsheet_id, sheet_tab_name, df)
                                st.success(f"'{name}' exportado a hoja '{sheet_tab_name}' correctamente.")
                            except Exception as e:
                                st.error(f"Error al exportar '{name}': {e}")

            st.markdown("---")
            if st.button("Exportar TODO de una vez", key="btn_gs_export_all", type="primary"):
                errors = []
                with st.spinner("Exportando todos los datos…"):
                    for name, df in loaded.items():
                        try:
                            _sheets_export(svc_info, spreadsheet_id, name[:31], df)
                        except Exception as e:
                            errors.append(f"{name}: {e}")
                if errors:
                    st.error("Errores en: " + "; ".join(errors))
                else:
                    st.success(f"{len(loaded)} fuentes exportadas a Google Sheets.")

        elif not svc_file:
            st.info("Sube el Service Account JSON para habilitar la exportación.", icon="ℹ️")
        elif not spreadsheet_id:
            st.info("Introduce el ID del Google Sheet de destino.", icon="ℹ️")
