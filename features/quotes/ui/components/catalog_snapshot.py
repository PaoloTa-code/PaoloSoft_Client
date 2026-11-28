"""Modulo `features/quotes/ui/components/catalog_snapshot.py` dedicato a catalogo snapshot (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code


@dataclass(frozen=True)
class CatalogSnapshot:
    """Classe `CatalogSnapshot` che rappresenta e gestisce catalogo snapshot (del modulo Preventivi e Conferme).

    Attributes:
        ui_lang (str): Parametro relativo a interfaccia utente (UI) lingua (`ui_lang`).
        room_types (tuple[tuple[int, str], ...]): Parametro relativo a camera tipi (`room_types`).
        rate_plans (tuple[tuple[int, str], ...]): Parametro relativo a tariffa piani tariffari (`rate_plans`).
        board_bases (tuple[tuple[int, str], ...]): Parametro relativo a trattamento bases (`board_bases`).
        board_name_to_id (dict[str, int]): Identificativo univoco relativo a trattamento nome a (`board_name_to_id`).
        meeting_rooms (tuple[tuple[int, str], ...]): Parametro relativo a sala meeting camere (`meeting_rooms`).
        layouts_by_meeting_room (dict[int, list[dict[str, Any]]]): Parametro relativo a allestimenti per sala meeting camera (`layouts_by_meeting_room`).
    """

    ui_lang: str
    room_types: tuple[tuple[int, str], ...] = ()
    rate_plans: tuple[tuple[int, str], ...] = ()
    board_bases: tuple[tuple[int, str], ...] = ()
    board_name_to_id: dict[str, int] = field(default_factory=dict)
    meeting_rooms: tuple[tuple[int, str], ...] = ()
    layouts_by_meeting_room: dict[int, list[dict[str, Any]]] = field(default_factory=dict)

    @classmethod
    def load_remote(cls, ui_lang: Optional[str] = None, *, force_refresh: bool = False) -> "CatalogSnapshot":
        """Carica uno snapshot catalogo readonly dalle API HTTP del Server (`load_remote`).

        Args:
            ui_lang (Optional[str]): Lingua interfaccia utente opzionale.
            force_refresh (bool): Se `True`, forza aggiornamento della cache HTTP.

        Returns:
            CatalogSnapshot: Snapshot immutabile pronto per i widget Preventivi/Conferme.
        """
        eff_ui_lang = ui_lang or get_ui_lang_code()
        CatalogHttpCache.load_all(force_refresh=force_refresh)

        rts = tuple(
            (int(rt.id), rt.get_localized("name", eff_ui_lang))
            for rt in sorted(
                CatalogHttpCache.get_items("room_types"),
                key=lambda x: (int(x.sort_order or 0), int(x.id or 0)),
            )
            if rt.id is not None
        )
        rps = tuple(
            (int(rp.id), rp.get_localized("name", eff_ui_lang))
            for rp in sorted(CatalogHttpCache.get_items("rate_plans"), key=lambda x: int(x.id or 0))
            if rp.id is not None
        )

        bbs_list: list[tuple[int, str]] = []
        bb_name_map: dict[str, int] = {}
        for bb in CatalogHttpCache.get_items("board_bases"):
            if bb.id is None:
                continue
            bbs_list.append((int(bb.id), bb.get_localized("name", eff_ui_lang)))
            for val in bb.get_translations_map("name").values():
                if val:
                    k = val.strip().lower()
                    if k:
                        bb_name_map.setdefault(k, int(bb.id))

        mrs: list[tuple[int, str]] = []
        layouts_map: dict[int, list[dict[str, Any]]] = {}
        for mr in sorted(
            CatalogHttpCache.get_items("meeting_rooms"),
            key=lambda x: (int(x.sort_order or 0), int(x.id or 0)),
        ):
            if mr.id is None:
                continue
            mr_id = int(mr.id)
            mrs.append((mr_id, mr.get_localized("name", eff_ui_lang)))
            for lay in sorted(mr.layouts, key=lambda l: (int(l.sort_order or 0), int(l.id or 0))):
                name_map = lay.get_translations_map("name")
                layouts_map.setdefault(mr_id, []).append(
                    {
                        "id": lay.id,
                        "translations_name": name_map,
                        "name_it": name_map.get("IT") or "",
                        "name_en": name_map.get("EN") or "",
                        "max_occupancy": lay.max_occupancy or 30,
                        "is_default": bool(lay.is_default),
                    }
                )

        return cls(
            ui_lang=eff_ui_lang,
            room_types=rts,
            rate_plans=rps,
            board_bases=tuple(bbs_list),
            board_name_to_id=bb_name_map,
            meeting_rooms=tuple(mrs),
            layouts_by_meeting_room=layouts_map,
        )

    @classmethod
    def load(cls, session: Any, ui_lang: str | None = None) -> "CatalogSnapshot":
        """Esegue l'operazione di caricamento (`load`) di `CatalogSnapshot`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            ui_lang (str | None): Parametro relativo a interfaccia utente (UI) lingua (`ui_lang`).

        Returns:
            'CatalogSnapshot': Istanza di `'CatalogSnapshot'` risultante dall'esecuzione.
        """
        if session is None or is_http_thin_client():
            return cls.load_remote(ui_lang=ui_lang)

        from features.quotes.persistence.models import (
            BoardBasis,
            MeetingRoom,
            MeetingRoomLayout,
            RatePlan,
            RoomType,
        )

        eff_ui_lang = ui_lang or get_ui_lang_code()

        rts = tuple(
            (rt.id, rt.get_localized("name", eff_ui_lang))
            for rt in session.query(RoomType)
            .order_by(RoomType.sort_order.asc(), RoomType.id.asc())
            .all()
        )
        rps = tuple(
            (rp.id, rp.get_localized("name", eff_ui_lang))
            for rp in session.query(RatePlan).order_by(RatePlan.id.asc()).all()
        )

        bbs_list: list[tuple[int, str]] = []
        bb_name_map: dict[str, int] = {}
        for bb in session.query(BoardBasis).all():
            bbs_list.append((bb.id, bb.get_localized("name", eff_ui_lang)))
            for val in bb.get_translations_map("name").values():
                if val:
                    k = val.strip().lower()
                    if k:
                        bb_name_map.setdefault(k, bb.id)

        mrs = tuple(
            (mr.id, mr.get_localized("name", eff_ui_lang))
            for mr in session.query(MeetingRoom)
            .order_by(MeetingRoom.sort_order.asc(), MeetingRoom.id.asc())
            .all()
        )

        layouts_map: dict[int, list[dict[str, Any]]] = {}
        for lay in (
            session.query(MeetingRoomLayout)
            .order_by(
                MeetingRoomLayout.meeting_room_id.asc(),
                MeetingRoomLayout.sort_order.asc(),
                MeetingRoomLayout.id.asc(),
            )
            .all()
        ):
            name_map = lay.get_translations_map("name")
            layouts_map.setdefault(lay.meeting_room_id, []).append(
                {
                    "id": lay.id,
                    "translations_name": name_map,
                    "name_it": name_map.get("IT") or "",
                    "name_en": name_map.get("EN") or "",
                    "max_occupancy": lay.max_occupancy or 30,
                    "is_default": bool(lay.is_default),
                }
            )

        return cls(
            ui_lang=eff_ui_lang,
            room_types=rts,
            rate_plans=rps,
            board_bases=tuple(bbs_list),
            board_name_to_id=bb_name_map,
            meeting_rooms=mrs,
            layouts_by_meeting_room=layouts_map,
        )

    def get_meeting_layouts(self, mr_id: int, doc_lang: str) -> tuple[list[dict[str, Any]], str]:
        """Recupera e restituisce sala meeting allestimenti (`get_meeting_layouts`) di `CatalogSnapshot`.

        Args:
            mr_id (int): Identificativo univoco relativo a mr (`mr_id`).
            doc_lang (str): Parametro relativo a documento lingua (`doc_lang`).

        Returns:
            tuple[list[dict[str, Any]], str]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        lang_key = (doc_lang or "IT").strip().upper()
        projected: list[dict[str, Any]] = []
        default_name = ""
        for entry in self.layouts_by_meeting_room.get(mr_id, ()):
            tmap = entry.get("translations_name") or {}
            display_name = (
                tmap.get(lang_key)
                or tmap.get("EN")
                or tmap.get("IT")
                or next((v for v in tmap.values() if v), "")
            )
            name_it = entry.get("name_it") or display_name
            name_en = entry.get("name_en") or display_name
            projected.append(
                {
                    "id": entry["id"],
                    "name": display_name,
                    "name_it": name_it,
                    "name_en": name_en,
                    "max_occupancy": entry["max_occupancy"],
                    "is_default": entry["is_default"],
                }
            )
            if entry["is_default"] and not default_name:
                default_name = display_name
        return projected, default_name
