"""Modulo `features/housekeeping/__init__.py` dedicato a inizializzazione (del modulo Situazione Governante)."""
from __future__ import annotations

from datetime import date
from typing import Optional

from services.contracts.pms import (
    PmsProgressCallback,
    RawHousekeepingSnapshot,
)


def _resolve_hotel_name_fallback() -> str:
    """Risolve il nome hotel dal Server HTTP o dal bridge locale (`_resolve_hotel_name_fallback`).

    Returns:
        str: Nome configurato della struttura.
    """
    try:
        from api_sdk.client_config import is_http_thin_client

        use_http = is_http_thin_client()
    except ImportError:
        use_http = False

    if use_http:
        try:
            from api_sdk.remote_catalogs import CatalogHttpCache

            return str(getattr(CatalogHttpCache.get_system_settings(), "hotel_name", "") or "").strip()
        except Exception:
            return ""
    from core.db.settings_bridge import get_hotel_name

    return str(get_hotel_name(default="") or "").strip()

from features.housekeeping.domain import (
    STATE_ARRIVO,
    STATE_FERMATA,
    STATE_PARTENZA,
    STATE_PARTENZA_ARRIVO,
    UNASSIGNED_ROOM,
    VALID_HOUSEKEEPING_STATES,
    HousekeepingMaintenanceRow,
    HousekeepingReport,
    HousekeepingRoomRow,
    format_guests_compact,
    room_sort_key,
)
from features.housekeeping.pms_mapper import (
    map_snapshot_to_housekeeping_report,
    resolve_planning_room_tetris,
)


def fetch_housekeeping_report(
    query_date: date,
    *,
    hotel_name: Optional[str] = None,
    headless_override: Optional[bool] = None,
    progress_cb: Optional[PmsProgressCallback] = None,
    pms_client=None,
) -> tuple[bool, Optional[HousekeepingReport], str]:
    """Recupera e restituisce Situazione Governante report (`fetch_housekeeping_report`) (del modulo Situazione Governante).

    Args:
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
        hotel_name (Optional[str]): Denominazione della struttura alberghiera.
        headless_override (Optional[bool]): Sovrascrittura opzionale della modalità headless configurata.
        progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.
        pms_client: Parametro relativo a PMS TeamSystem client (`pms_client`).

    Returns:
        tuple[bool, Optional[HousekeepingReport], str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    from core.service_ports import get_pms_service_client

    client = pms_client or get_pms_service_client()
    snapshot = client.fetch_housekeeping_snapshot(
        query_date=query_date,
        headless=headless_override,
        progress_cb=progress_cb,
    )
    if not snapshot.is_success:
        return False, None, snapshot.error_message or "Errore sconosciuto durante il recupero dati PMS."

    resolved_hotel = (hotel_name or snapshot.hotel_name or _resolve_hotel_name_fallback() or "").strip()
    report = map_snapshot_to_housekeeping_report(snapshot, hotel_name=resolved_hotel)
    return True, report, ""


__all__ = [
    "STATE_ARRIVO",
    "STATE_FERMATA",
    "STATE_PARTENZA",
    "STATE_PARTENZA_ARRIVO",
    "UNASSIGNED_ROOM",
    "VALID_HOUSEKEEPING_STATES",
    "HousekeepingMaintenanceRow",
    "HousekeepingReport",
    "HousekeepingRoomRow",
    "fetch_housekeeping_report",
    "format_guests_compact",
    "map_snapshot_to_housekeeping_report",
    "resolve_planning_room_tetris",
    "room_sort_key",
]
