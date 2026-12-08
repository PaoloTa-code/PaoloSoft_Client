"""Modulo `ui/settings/common.py` dedicato a comune (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Any
from PyQt6.QtWidgets import QApplication


def _get_supported_languages(session: Any = None) -> list[tuple[str, str]]:
    """Recupera le lingue supportate dal Server tramite API HTTP (`_get_supported_languages`).

    Args:
        session (Any): Parametro ignorato nel Thin Client HTTP (mantenuto per firma compatibile).

    Returns:
        list[tuple[str, str]]: Elenco coppie `(codice, descrizione)` delle lingue configurate.
    """
    _ = session
    try:
        from api_sdk.client import get_shared_api_client

        rows = get_shared_api_client().core.list_languages()
        result = [
            (str(r.get("code") or "").strip().upper(), str(r.get("name") or r.get("code") or "").strip())
            for r in rows
            if isinstance(r, dict) and r.get("code")
        ]
        if result:
            return result
    except Exception:
        pass
    return [("IT", "Italiano"), ("EN", "English")]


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
