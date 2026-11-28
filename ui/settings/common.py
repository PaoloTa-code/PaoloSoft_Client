"""Modulo `ui/settings/common.py` dedicato a comune (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Any
from PyQt6.QtWidgets import QApplication


def _get_supported_languages(session: Any = None) -> list[tuple[str, str]]:
    """Recupera le lingue supportate via API HTTP Server (o sessione passata esplicitamente) (`_get_supported_languages`).

    Args:
        session (Any): Eventuale sessione ORM legacy opzionale; se `None` interroga il Server HTTP.

    Returns:
        list[tuple[str, str]]: Elenco coppie `(codice, descrizione)` delle lingue configurate.
    """
    from api_sdk.client_config import is_http_thin_client

    if session is None:
        try:
            from api_sdk.client import PaoloSoftApiClient

            sdk = PaoloSoftApiClient.from_active_config()
            try:
                rows = sdk.core.list_languages()
            finally:
                sdk.close()
            result = [
                (str(r.get("code") or "").strip().upper(), str(r.get("name") or r.get("code") or "").strip())
                for r in rows
                if isinstance(r, dict) and r.get("code")
            ]
            if result:
                return result
        except Exception:
            if is_http_thin_client():
                return [("IT", "Italiano"), ("EN", "English")]

    if is_http_thin_client() and session is None:
        return [("IT", "Italiano"), ("EN", "English")]

    from core.db.engine import get_session
    from core.db.models import SupportedLanguage

    own_session = session is None
    if own_session:
        session = get_session()
    try:
        rows = (
            session.query(SupportedLanguage)
            .order_by(SupportedLanguage.sort_order.asc(), SupportedLanguage.id.asc())
            .all()
        )
        result = [
            (r.code.strip().upper(), r.name or r.code.strip().upper())
            for r in rows
            if r.code
        ]
        return result if result else [("IT", "Italiano"), ("EN", "English")]
    finally:
        if own_session:
            session.close()


def _notify_generator_refresh() -> None:
    """Invia o notifica generatore aggiornamento (`_notify_generator_refresh`) (del pannello Impostazioni dell'interfaccia PyQt6).
    """
    try:
        from api_sdk.remote_catalogs import CatalogHttpCache

        CatalogHttpCache.invalidate()
    except Exception:
        pass
    candidates = [QApplication.activeWindow(), *QApplication.topLevelWidgets()]
    for win in candidates:
        if win and hasattr(win, "generator_tab"):
            if hasattr(win.generator_tab, "reload_settings_data"):
                win.generator_tab.reload_settings_data()
            else:
                win.generator_tab.update_preview()
            break
