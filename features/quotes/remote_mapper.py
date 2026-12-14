"""Adattatori pure-Python tra dominio Preventivi/Conferme e DTO HTTP Server (`features.quotes.remote_mapper`)."""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Any, Optional

from api_sdk.remote_catalogs import CatalogHttpCache, RemoteSystemSettingsDto
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DiscountType, DocumentKind, PricingLogic, RateType
from features.quotes.domain.interfaces import ConfigurationRepository
from features.quotes.domain.line_items import (
    AbstractSupplement,
    GroupSeriesItem,
    MeetingRoomLineItem,
    RoomLineItem,
    SectionLineItem,
)
from features.quotes.domain.value_objects import (
    CityTaxPolicy,
    Discount,
    EndingSnapshot,
    GuestName,
    Language,
    OfferValidity,
    PartyComposition,
    PaymentTermsSnapshot,
    RatePlanSnapshot,
    StayPeriod,
)


class RemoteConfigurationRepository(ConfigurationRepository):
    """Adattatore `ConfigurationRepository` pure-Python basato su `/api/v1/settings/system` (`RemoteConfigurationRepository`).

    Attributes:
        _settings_dto (Optional[RemoteSystemSettingsDto]): Cache locale per l'istanza corrente.
    """

    def __init__(self, settings_dto: Optional[RemoteSystemSettingsDto] = None) -> None:
        """Inizializza il repository configurazione remoto (`__init__`).

        Args:
            settings_dto (Optional[RemoteSystemSettingsDto]): DTO impostazioni precaricato opzionale.
        """
        self._settings_dto = settings_dto

    def _get_settings(self) -> RemoteSystemSettingsDto:
        """Restituisce il DTO impostazioni aggiornato dalla cache HTTP (`_get_settings`).

        Returns:
            RemoteSystemSettingsDto: Impostazioni globali dal Server.
        """
        if self._settings_dto is None:
            self._settings_dto = CatalogHttpCache.get_system_settings()
        return self._settings_dto

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        """Recupera un'impostazione di configurazione scalare o localizzata (`get_setting`).

        Args:
            key (str): Chiave impostazione (es. `'hotel_name'` o `'intro_text:IT'`).
            default (Optional[str]): Valore predefinito se assente.

        Returns:
            Optional[str]: Valore risolto o `default`.
        """
        settings = self._get_settings()
        if ":" in key:
            field_name, lang_code = key.split(":", 1)
            val = settings.get_localized(field_name, lang_code)
            return val if val else default
        if key in settings.raw or hasattr(settings, key):
            val = getattr(settings, key)
            return val if val is not None else default
        return default


def _parse_iso_date(raw: Any) -> Optional[date]:
    """Converte stringa ISO `'YYYY-MM-DD'` in `date` (`_parse_iso_date`).

    Args:
        raw (Any): Valore da convertire.

    Returns:
        Optional[date]: Istanza `date` oppure `None`.
    """
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, str) and raw.strip():
        try:
            return date.fromisoformat(raw.strip()[:10])
        except ValueError:
            return None
    return None


def _parse_iso_time(raw: Any) -> Optional[time]:
    """Converte stringa `'HH:MM[:SS]'` in `time` (`_parse_iso_time`).

    Args:
        raw (Any): Valore da convertire.

    Returns:
        Optional[time]: Istanza `time` oppure `None`.
    """
    if isinstance(raw, time):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return time.fromisoformat(raw.strip())
        except ValueError:
            return None
    return None


def _parse_iso_datetime(raw: Any) -> Optional[datetime]:
    """Converte stringa ISO timestamp in `datetime` (`_parse_iso_datetime`).

    Args:
        raw (Any): Timestamp testuale ISO o oggetto `datetime`.

    Returns:
        Optional[datetime]: Istanza `datetime` oppure `None`.
    """
    if isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _serialize_room_payload(r: RoomLineItem) -> dict[str, Any]:
    """Serializza una `RoomLineItem` in payload JSON per il Server (`_serialize_room_payload`).

    Args:
        r (RoomLineItem): Riga camera di dominio.

    Returns:
        dict[str, Any]: Dizionario JSON serializzabile.
    """
    return {
        "room_type_id": r.room_type_id,
        "board_basis_id": r.board_basis_id,
        "quantity": int(r.quantity),
        "unit_price": 0.0 if getattr(r, "is_complimentary", False) else float(r.unit_price),
        "rate_type": r.rate_type.value,
        "snapshot_room_name": r.snapshot_room_name,
        "snapshot_room_description": r.snapshot_room_description,
        "snapshot_board_name": r.snapshot_board_name,
        "snapshot_board_description": r.snapshot_board_description,
        "occupancy": {
            "adults": r.occupancy.adults,
            "children": r.occupancy.children,
            "infants": r.occupancy.infants,
        },
        "custom_stay": (
            {
                "check_in": r.custom_stay.check_in.isoformat(),
                "check_out": r.custom_stay.check_out.isoformat(),
            }
            if r.custom_stay is not None
            else None
        ),
        "rate_plan_id": r.rate_plan_id,
        "snapshot_rate_plan_name": r.snapshot_rate_plan_name,
        "snapshot_rate_plan_conditions": r.snapshot_rate_plan_conditions,
        "stay_note": r.stay_note,
        "cleaning_note": r.cleaning_note,
        "meal_note": r.meal_note,
        "is_complimentary": bool(getattr(r, "is_complimentary", False)),
        "daily_prices": [
            {"day": d, "price": p} for d, p in (getattr(r, "daily_prices", ()) or ())
        ],
    }


def _serialize_supplement_payload(s: Any) -> dict[str, Any]:
    """Serializza una `SupplementLineItem` in payload JSON per il Server (`_serialize_supplement_payload`).

    Args:
        s (Any): Riga supplemento di dominio.

    Returns:
        dict[str, Any]: Dizionario JSON serializzabile.
    """
    return {
        "supplement_id": s.supplement_id,
        "quantity": int(s.quantity),
        "default_price": float(s.default_price),
        "pricing_logic": s.pricing_logic.value,
        "snapshot_supplement_name": s.snapshot_supplement_name,
        "snapshot_supplement_description": s.snapshot_supplement_description,
        "pms_product_id": s.pms_product_id,
        "pms_charge_category_id": s.pms_charge_category_id,
        "pms_charge_category_name": s.pms_charge_category_name,
        "pms_vat_id": s.pms_vat_id,
        "pms_vat_rate": s.pms_vat_rate,
        "pms_description": s.pms_description,
        "send_to_pms": bool(s.send_to_pms),
        "target_room_index": s.target_room_index,
        "duration_units": getattr(s, "duration_units", None),
        "is_name_custom": bool(getattr(s, "is_name_custom", False)),
    }


def _deserialize_room_payload(rr: dict[str, Any]) -> RoomLineItem:
    """Deserializza una riga camera JSON in `RoomLineItem` (`_deserialize_room_payload`).

    Args:
        rr (dict[str, Any]): Payload JSON della camera.

    Returns:
        RoomLineItem: Entità di dominio ricostruita.
    """
    occ = rr.get("occupancy") or {}
    cs_raw = rr.get("custom_stay")
    cs_period = None
    if isinstance(cs_raw, dict):
        r_ci = _parse_iso_date(cs_raw.get("check_in"))
        r_co = _parse_iso_date(cs_raw.get("check_out"))
        if r_ci and r_co and r_co > r_ci:
            cs_period = StayPeriod(r_ci, r_co)
    is_comp = bool(rr.get("is_complimentary", False))
    return RoomLineItem(
        room_type_id=rr.get("room_type_id"),
        board_basis_id=rr.get("board_basis_id"),
        quantity=max(1, int(rr.get("quantity") or 1)),
        unit_price=0.0 if is_comp else max(0.0, float(rr.get("unit_price") or 0.0)),
        rate_type=RateType(str(rr.get("rate_type") or "PER_STAY")),
        snapshot_room_name=str(rr.get("snapshot_room_name") or ""),
        snapshot_room_description=str(rr.get("snapshot_room_description") or ""),
        snapshot_board_name=str(rr.get("snapshot_board_name") or ""),
        snapshot_board_description=str(rr.get("snapshot_board_description") or ""),
        occupancy=PartyComposition(
            adults=int(occ.get("adults", 2)),
            children=int(occ.get("children", 0)),
            infants=int(occ.get("infants", 0)),
        ),
        custom_stay=cs_period,
        rate_plan_id=rr.get("rate_plan_id"),
        snapshot_rate_plan_name=str(rr.get("snapshot_rate_plan_name") or ""),
        snapshot_rate_plan_conditions=str(rr.get("snapshot_rate_plan_conditions") or ""),
        stay_note=str(rr.get("stay_note") or ""),
        cleaning_note=str(rr.get("cleaning_note") or ""),
        meal_note=str(rr.get("meal_note") or ""),
        is_complimentary=is_comp,
        daily_prices=rr.get("daily_prices") or (),
    )


def _deserialize_supplement_payload(sr: dict[str, Any]):
    """Deserializza una riga supplemento JSON in `SupplementLineItem` (`_deserialize_supplement_payload`).

    Args:
        sr (dict[str, Any]): Payload JSON del supplemento.

    Returns:
        SupplementLineItem: Entità di dominio ricostruita.
    """
    return AbstractSupplement.create(
        supplement_id=sr.get("supplement_id"),
        quantity=max(1, int(sr.get("quantity") or 1)),
        default_price=max(0.0, float(sr.get("default_price") or 0.0)),
        pricing_logic=PricingLogic(str(sr.get("pricing_logic") or "PER_STAY")),
        snapshot_supplement_name=str(sr.get("snapshot_supplement_name") or ""),
        snapshot_supplement_description=str(sr.get("snapshot_supplement_description") or ""),
        pms_product_id=(str(sr["pms_product_id"]).strip() if sr.get("pms_product_id") else None),
        pms_charge_category_id=(
            str(sr["pms_charge_category_id"]).strip() if sr.get("pms_charge_category_id") else None
        ),
        pms_charge_category_name=str(sr.get("pms_charge_category_name") or "").strip(),
        pms_vat_id=(str(sr["pms_vat_id"]).strip() if sr.get("pms_vat_id") else None),
        pms_vat_rate=(float(sr["pms_vat_rate"]) if sr.get("pms_vat_rate") is not None else None),
        pms_description=str(sr.get("pms_description") or "").strip(),
        send_to_pms=bool(sr.get("send_to_pms", False)),
        target_room_index=(
            int(sr["target_room_index"])
            if sr.get("target_room_index") is not None
            else None
        ),
        duration_units=(
            int(sr["duration_units"])
            if sr.get("duration_units") is not None and int(sr["duration_units"]) > 0
            else None
        ),
        is_name_custom=bool(sr.get("is_name_custom", False)),
    )


def document_to_api_payload(doc: Document) -> dict[str, Any]:
    """Serializza un `Document` di dominio nel payload JSON atteso da Server `/api/v1/quotes` (`document_to_api_payload`).

    Args:
        doc (Document): Entità di dominio preventivo o conferma.

    Returns:
        dict[str, Any]: Dizionario completo JSON-serializzabile.
    """
    return {
        "id": doc.id,
        "kind": doc.kind.value,
        "hash_id": doc.hash_id or "",
        "progressive_number": int(doc.progressive_number or 0),
        "status_id": doc.status_id,
        "language": doc.language.code if isinstance(doc.language, Language) else str(doc.language or "IT"),
        "guest_name": {
            "first_name": doc.guest_name.first_name,
            "last_name": doc.guest_name.last_name,
            "phone": doc.guest_name.phone,
            "email": doc.guest_name.email,
        },
        "stay_period": {
            "check_in": doc.stay_period.check_in.isoformat(),
            "check_out": doc.stay_period.check_out.isoformat(),
            "nights": doc.stay_period.nights,
        },
        "party_composition": {
            "adults": doc.party_composition.adults,
            "children": doc.party_composition.children,
            "infants": doc.party_composition.infants,
        },
        "discount": {
            "kind": doc.discount.kind.value,
            "amount": float(doc.discount.amount or 0.0),
            "reason": doc.discount.reason or "",
        },
        "rate_plan": {
            "rate_plan_id": doc.rate_plan.rate_plan_id,
            "name": doc.rate_plan.name,
            "conditions": doc.rate_plan.conditions,
        },
        "payment_terms": {
            "payment_method_id": doc.payment_terms.payment_method_id,
            "instructions": doc.payment_terms.instructions,
        },
        "ending": {
            "ending_id": doc.ending.ending_id,
            "text": doc.ending.text,
        },
        "validity": (
            {
                "expiration_date": doc.validity.expiration_date.isoformat() if doc.validity.expiration_date else None,
                "expiration_time": doc.validity.expiration_time.isoformat() if doc.validity.expiration_time else None,
            }
            if doc.validity is not None
            else None
        ),
        "is_group": bool(doc.is_group),
        "is_group_series": bool(getattr(doc, "is_group_series", False)),
        "is_multi_option": bool(doc.is_multi_option),
        "source_quote_hash": doc.source_quote_hash,
        "caparra_amount": float(doc.caparra_amount or 0.0),
        "guest_notes": doc.guest_notes or "",
        "payment_link_url": doc.payment_link_url,
        "payment_link_amount": doc.payment_link_amount,
        "payment_link_reference": doc.payment_link_reference,
        "dispatch_channel": doc.dispatch_channel,
        "custom_preview_html": doc.custom_preview_html,
        "include_city_tax_in_total": bool(getattr(doc, "include_city_tax_in_total", False)),
        "city_tax_policy": doc.city_tax_policy.to_dict(),
        **(
            {"pms_metadata": dict(doc.pms_metadata)}
            if isinstance(getattr(doc, "pms_metadata", None), dict)
            else {}
        ),
        "group_series": [
            {
                "group_id": grp.group_id,
                "display_order": int(grp.display_order),
                "label": grp.label,
                "stay_period": {
                    "check_in": grp.stay_period.check_in.isoformat(),
                    "check_out": grp.stay_period.check_out.isoformat(),
                    "nights": grp.stay_period.nights,
                },
                "rooms": [_serialize_room_payload(r) for r in grp.rooms],
                "supplements": [_serialize_supplement_payload(s) for s in grp.supplements],
                "discount": {
                    "kind": grp.discount.kind.value,
                    "amount": float(grp.discount.amount or 0.0),
                    "reason": grp.discount.reason or "",
                },
                "notes": grp.notes or "",
                "group_total": float(grp.group_total),
                "pms_reservation_code": grp.pms_reservation_code,
                "pms_inserted_at": grp.pms_inserted_at.isoformat() if grp.pms_inserted_at else None,
                "pms_insertion_notes": grp.pms_insertion_notes,
            }
            for grp in (getattr(doc, "group_series", None) or [])
        ],
        "rooms": [_serialize_room_payload(r) for r in doc.rooms],
        "meetings": [
            {
                "meeting_room_id": m.meeting_room_id,
                "quantity": int(m.quantity),
                "net_rate": float(m.net_rate),
                "vat_percentage": float(m.vat_percentage),
                "snapshot_meeting_room_name": m.snapshot_meeting_room_name,
                "duration_slot": m.duration_slot,
                "layout": m.layout,
                "occupancy_details": m.occupancy_details,
                "meeting_date": m.meeting_date.isoformat() if m.meeting_date else None,
                "snapshot_meeting_room_description": m.snapshot_meeting_room_description,
                "max_occupancy": int(m.max_occupancy or 0),
                "pms_product_id": m.pms_product_id,
                "pms_charge_category_id": m.pms_charge_category_id,
                "pms_charge_category_name": m.pms_charge_category_name,
                "pms_vat_id": m.pms_vat_id,
                "pms_description": m.pms_description,
                "send_to_pms": bool(m.send_to_pms),
                "meeting_end_date": m.meeting_end_date.isoformat() if getattr(m, "meeting_end_date", None) else None,
                "start_time": getattr(m, "start_time", "") or "",
                "end_time": getattr(m, "end_time", "") or "",
                "stay_note": getattr(m, "stay_note", "") or "",
                "cleaning_note": getattr(m, "cleaning_note", "") or "",
                "meal_note": getattr(m, "meal_note", "") or "",
                "pms_resource_type_id": getattr(m, "pms_resource_type_id", None),
                "pms_resource_id": getattr(m, "pms_resource_id", None),
                "pms_resource_code": getattr(m, "pms_resource_code", "") or "",
                "pms_layout_id": getattr(m, "pms_layout_id", None),
            }
            for m in doc.meetings
        ],
        "supplements": [_serialize_supplement_payload(s) for s in doc.supplements],
        "sections": [
            {
                "section_id": sec.section_id,
                "display_order": int(sec.display_order),
                "snapshot_title": sec.snapshot_title,
                "snapshot_content": sec.snapshot_content,
                "internal_name": sec.internal_name,
                "is_modified": bool(getattr(sec, "is_modified", False)),
            }
            for sec in doc.sections
        ],
    }


def api_payload_to_document(payload: dict[str, Any]) -> Document:
    """Ricostruisce l'entità di dominio `Document` dal JSON restituito da `GET /api/v1/quotes/{id}` (`api_payload_to_document`).

    Args:
        payload (dict[str, Any]): Dizionario documento JSON dal Server.

    Returns:
        Document: Istanza di dominio completa.
    """
    kind = DocumentKind(str(payload.get("kind") or "Q").strip().upper())
    g_raw = payload.get("guest_name") or {}
    stay_raw = payload.get("stay_period") or {}
    has_rooms_payload = bool(payload.get("rooms")) or bool(payload.get("group_series"))
    has_meetings_payload = bool(payload.get("meetings"))
    ci = _parse_iso_date(stay_raw.get("check_in")) or date.today()
    co = _parse_iso_date(stay_raw.get("check_out")) or (
        ci if (has_meetings_payload and not has_rooms_payload) else date.fromordinal(ci.toordinal() + 1)
    )
    if co < ci or (co == ci and not (has_meetings_payload and not has_rooms_payload)):
        co = date.fromordinal(ci.toordinal() + 1)
    party_raw = payload.get("party_composition") or {}
    disc_raw = payload.get("discount") or {}
    rp_raw = payload.get("rate_plan") or {}
    pt_raw = payload.get("payment_terms") or {}
    end_raw = payload.get("ending") or {}
    val_raw = payload.get("validity")
    validity = None
    if isinstance(val_raw, dict) and (val_raw.get("expiration_date") or val_raw.get("expiration_time")):
        validity = OfferValidity(
            expiration_date=_parse_iso_date(val_raw.get("expiration_date")),
            expiration_time=_parse_iso_time(val_raw.get("expiration_time")),
        )

    rooms: list[RoomLineItem] = [_deserialize_room_payload(rr) for rr in (payload.get("rooms") or [])]

    group_series: list[GroupSeriesItem] = []
    for idx_g, gr in enumerate(payload.get("group_series") or []):
        g_stay_raw = gr.get("stay_period") or {}
        g_ci = _parse_iso_date(g_stay_raw.get("check_in")) or ci
        g_co = _parse_iso_date(g_stay_raw.get("check_out")) or date.fromordinal(g_ci.toordinal() + 1)
        if g_co <= g_ci:
            g_co = date.fromordinal(g_ci.toordinal() + 1)
        g_disc_raw = gr.get("discount") or {}
        group_series.append(
            GroupSeriesItem(
                group_id=gr.get("group_id"),
                display_order=int(gr["display_order"]) if gr.get("display_order") is not None else idx_g,
                label=str(gr.get("label") or f"Gruppo {idx_g + 1}").strip() or f"Gruppo {idx_g + 1}",
                stay_period=StayPeriod(g_ci, g_co),
                rooms=[_deserialize_room_payload(rr) for rr in (gr.get("rooms") or [])],
                supplements=[_deserialize_supplement_payload(sr) for sr in (gr.get("supplements") or [])],
                discount=Discount(
                    kind=DiscountType(str(g_disc_raw.get("kind") or DiscountType.NONE.value)),
                    amount=float(g_disc_raw.get("amount") or 0.0),
                    reason=str(g_disc_raw.get("reason") or ""),
                ),
                notes=str(gr.get("notes") or ""),
                pms_reservation_code=(
                    str(gr["pms_reservation_code"]).strip() if gr.get("pms_reservation_code") else None
                ),
                pms_inserted_at=_parse_iso_datetime(gr.get("pms_inserted_at")),
                pms_insertion_notes=(
                    str(gr["pms_insertion_notes"]).strip() if gr.get("pms_insertion_notes") else None
                ),
            )
        )

    meetings: list[MeetingRoomLineItem] = [
        MeetingRoomLineItem(
            meeting_room_id=mr.get("meeting_room_id"),
            quantity=max(1, int(mr.get("quantity") or 1)),
            net_rate=max(0.0, float(mr.get("net_rate") or 0.0)),
            vat_percentage=max(0.0, float(mr.get("vat_percentage", 22.0))),
            snapshot_meeting_room_name=str(mr.get("snapshot_meeting_room_name") or ""),
            duration_slot=str(mr.get("duration_slot") or ""),
            layout=str(mr.get("layout") or ""),
            occupancy_details=str(mr.get("occupancy_details") or ""),
            meeting_date=_parse_iso_date(mr.get("meeting_date")),
            snapshot_meeting_room_description=str(mr.get("snapshot_meeting_room_description") or ""),
            max_occupancy=max(0, int(mr.get("max_occupancy") or 0)),
            pms_product_id=(str(mr["pms_product_id"]).strip() if mr.get("pms_product_id") else None),
            pms_charge_category_id=(
                str(mr["pms_charge_category_id"]).strip() if mr.get("pms_charge_category_id") else None
            ),
            pms_charge_category_name=str(mr.get("pms_charge_category_name") or "").strip(),
            pms_vat_id=(str(mr["pms_vat_id"]).strip() if mr.get("pms_vat_id") else None),
            pms_description=str(mr.get("pms_description") or "").strip(),
            send_to_pms=bool(mr.get("send_to_pms", False)),
            meeting_end_date=_parse_iso_date(mr.get("meeting_end_date")),
            start_time=str(mr.get("start_time") or "").strip(),
            end_time=str(mr.get("end_time") or "").strip(),
            stay_note=str(mr.get("stay_note") or ""),
            cleaning_note=str(mr.get("cleaning_note") or ""),
            meal_note=str(mr.get("meal_note") or ""),
            pms_resource_type_id=(
                str(mr["pms_resource_type_id"]).strip() if mr.get("pms_resource_type_id") else None
            ),
            pms_resource_id=(
                str(mr["pms_resource_id"]).strip() if mr.get("pms_resource_id") else None
            ),
            pms_resource_code=str(mr.get("pms_resource_code") or "").strip(),
            pms_layout_id=(
                str(mr["pms_layout_id"]).strip() if mr.get("pms_layout_id") else None
            ),
        )
        for mr in payload.get("meetings") or []
    ]

    supplements = [_deserialize_supplement_payload(sr) for sr in (payload.get("supplements") or [])]

    sections = [
        SectionLineItem(
            section_id=int(sec.get("section_id") or 0),
            display_order=int(sec["display_order"]) if sec.get("display_order") is not None else idx,
            snapshot_title=str(sec.get("snapshot_title") or ""),
            snapshot_content=str(sec.get("snapshot_content") or ""),
            internal_name=str(sec.get("internal_name") or ""),
            is_modified=bool(sec.get("is_modified", False)),
        )
        for idx, sec in enumerate(payload.get("sections") or [])
    ]

    return Document(
        id=payload.get("id"),
        kind=kind,
        hash_id=str(payload.get("hash_id") or ""),
        progressive_number=int(payload.get("progressive_number") or 0),
        status_id=payload.get("status_id"),
        language=Language(str(payload.get("language") or "IT").strip().upper()),
        guest_name=GuestName(
            first_name=str(g_raw.get("first_name") or "Ospite"),
            last_name=str(g_raw.get("last_name") or "-"),
            phone=str(g_raw.get("phone") or ""),
            email=str(g_raw.get("email") or ""),
        ),
        stay_period=StayPeriod(ci, co),
        party_composition=PartyComposition(
            adults=int(party_raw.get("adults", 2)),
            children=int(party_raw.get("children", 0)),
            infants=int(party_raw.get("infants", 0)),
        ),
        rooms=rooms,
        meetings=meetings,
        supplements=supplements,
        sections=sections,
        discount=Discount(
            kind=DiscountType(str(disc_raw.get("kind") or DiscountType.NONE.value)),
            amount=float(disc_raw.get("amount") or 0.0),
            reason=str(disc_raw.get("reason") or ""),
        ),
        rate_plan=RatePlanSnapshot(
            rate_plan_id=rp_raw.get("rate_plan_id"),
            name=str(rp_raw.get("name") or ""),
            conditions=str(rp_raw.get("conditions") or ""),
        ),
        payment_terms=PaymentTermsSnapshot(
            payment_method_id=pt_raw.get("payment_method_id"),
            instructions=str(pt_raw.get("instructions") or ""),
        ),
        ending=EndingSnapshot(
            ending_id=end_raw.get("ending_id"),
            text=str(end_raw.get("text") or ""),
        ),
        validity=validity,
        is_group=bool(payload.get("is_group", False)) or bool(payload.get("is_group_series", False)),
        is_group_series=bool(payload.get("is_group_series", False)),
        is_multi_option=bool(payload.get("is_multi_option", False)),
        group_series=group_series,
        source_quote_hash=payload.get("source_quote_hash"),
        caparra_amount=max(0.0, float(payload.get("caparra_amount") or 0.0)),
        guest_notes=str(payload.get("guest_notes") or ""),
        payment_link_url=payload.get("payment_link_url"),
        payment_link_amount=payload.get("payment_link_amount"),
        payment_link_reference=payload.get("payment_link_reference"),
        dispatch_channel=payload.get("dispatch_channel"),
        custom_preview_html=payload.get("custom_preview_html"),
        pms_metadata=(
            dict(payload["pms_metadata"])
            if "pms_metadata" in payload and isinstance(payload.get("pms_metadata"), dict)
            else None
        ),
        include_city_tax_in_total=bool(payload.get("include_city_tax_in_total", False)),
        city_tax_policy=CityTaxPolicy.from_dict(payload.get("city_tax_policy")),
    )


def _apply_persisted_pms_metadata_to_request(req: Any, persisted_meta: dict[str, Any]) -> Any:
    """Applica i metadati PMS/fatturazione persistiti sul documento a una `PmsReservationRequest` (`_apply_persisted_pms_metadata_to_request`).

    Args:
        req (Any): Istanza `PmsReservationRequest` iniziale costruita dal documento.
        persisted_meta (dict[str, Any]): Dizionario `pms_metadata` salvato dal Document Generator o da un precedente inserimento PMS.

    Returns:
        Any: Istanza `PmsReservationRequest` arricchita con azienda, agenzia, ospite separato, fatturazione e codici PA.
    """
    if not persisted_meta:
        return req
    from dataclasses import replace as dataclass_replace
    from services.contracts.pms import PmsBillingInfo

    try:
        billing_obj = PmsBillingInfo.from_dict(persisted_meta.get("billing_info"))
    except Exception:
        billing_obj = None
    raw_tags = persisted_meta.get("tags_ids") or ()
    tags_tuple = tuple(str(t).strip() for t in raw_tags if str(t or "").strip())
    booker_diff = bool(persisted_meta.get("booker_differs_from_guest", False))
    mg_id = str(persisted_meta.get("main_guest_id") or "").strip() or None
    mg_fn = str(persisted_meta.get("main_guest_first_name") or "").strip() or None
    mg_ln = str(persisted_meta.get("main_guest_last_name") or "").strip() or None
    if booker_diff and not (mg_id or (mg_fn and mg_ln)):
        booker_diff = False
    if billing_obj is not None and str(billing_obj.default_fiscal_type or "").strip().upper() in ("INVOICE", "RECEIPT"):
        billing_obj = dataclass_replace(billing_obj, default_fiscal_type=None)

    raw_fta = str(persisted_meta.get("fiscal_type_for_advances") or "").strip().upper()
    has_party_or_billing = bool(
        billing_obj is not None
        or str(persisted_meta.get("company_id") or "").strip()
        or str(persisted_meta.get("company_name") or "").strip()
        or str(persisted_meta.get("agency_id") or "").strip()
        or str(persisted_meta.get("agency_name") or "").strip()
    )
    # Tutela fiscale inderogabile: gli acconti/caparre automatici sono sempre e solo NON_FISCAL.
    safe_fta = "NON_FISCAL" if (raw_fta or has_party_or_billing) else None

    return dataclass_replace(
        req,
        company_id=str(persisted_meta.get("company_id") or "").strip() or req.company_id,
        company_name=str(persisted_meta.get("company_name") or "").strip() or req.company_name,
        agency_id=str(persisted_meta.get("agency_id") or "").strip() or req.agency_id,
        agency_name=str(persisted_meta.get("agency_name") or "").strip() or req.agency_name,
        agency_iata_code=str(persisted_meta.get("agency_iata_code") or "").strip() or req.agency_iata_code,
        booker_differs_from_guest=booker_diff,
        main_guest_id=mg_id if booker_diff else None,
        main_guest_first_name=mg_fn if booker_diff else None,
        main_guest_last_name=mg_ln if booker_diff else None,
        main_guest_email=(str(persisted_meta.get("main_guest_email") or "").strip() or None) if booker_diff else None,
        main_guest_phone=(str(persisted_meta.get("main_guest_phone") or "").strip() or None) if booker_diff else None,
        billing_info=billing_obj,
        fiscal_type_for_advances=safe_fta,
        market_segment_id=str(persisted_meta.get("market_segment_id") or "").strip() or req.market_segment_id,
        tags_ids=tags_tuple,
        voucher=str(persisted_meta.get("voucher") or "").strip() or None,
        pa_cig=str(persisted_meta.get("pa_cig") or "").strip() or None,
        pa_cup=str(persisted_meta.get("pa_cup") or "").strip() or None,
        pa_order=str(persisted_meta.get("pa_order") or "").strip() or None,
        pa_id_documento=str(persisted_meta.get("pa_id_documento") or "").strip() or None,
    )


def build_thin_client_pms_reservation_request(
    doc_payload: dict[str, Any],
    *,
    settings: Optional[Any] = None,
    payment_status_summary: Optional[str] = None,
    sdk: Optional[Any] = None,
) -> Any:
    """Costruisce `PmsReservationRequest` completo sul Thin Client includendo cataloghi, verifica Teya e conversione opzione (`build_thin_client_pms_reservation_request`).

    Args:
        doc_payload (dict[str, Any]): Payload JSON del documento restituito da `GET /api/v1/quotes/{id}`.
        settings (Optional[Any]): Eventuale `RemoteSystemSettingsDto` già caricato.
        payment_status_summary (Optional[str]): Eventuale riepilogo testuale stato incasso dalla UI.
        sdk (Optional[Any]): Eventuale istanza `PaoloSoftApiClient` aperta da riutilizzare.

    Returns:
        Any: Istanza `PmsReservationRequest` pronta per `PmsInsertDialog` e `/api/v1/pms/reservations`.
    """
    from api_sdk.client import PaoloSoftApiClient
    from features.quotes.domain.pms import (
        build_pms_reservation_request_from_domain,
        extract_pms_numeric_code,
    )
    from services.contracts.payments import get_payment_gateway_display_name, get_payment_verification

    saved_doc = api_payload_to_document(doc_payload)
    sys_settings = settings if settings is not None else CatalogHttpCache.get_system_settings()
    catalog_items_by_type: dict[str, dict[int, Any]] = {}
    for cat_key in ("room_types", "board_bases", "rate_plans", "meeting_rooms"):
        items = CatalogHttpCache.get_items(cat_key)
        catalog_items_by_type[cat_key] = {int(i.id): i for i in items if getattr(i, "id", None) is not None}

    verification_record = get_payment_verification(
        document_hash=saved_doc.hash_id or None,
        payment_url=saved_doc.payment_link_url or None,
    )

    existing_pms_code: Optional[str] = None
    convert_existing = False
    persisted_meta: dict[str, Any] = (
        dict(doc_payload.get("pms_metadata") or {})
        if isinstance(doc_payload.get("pms_metadata"), dict)
        else {}
    )
    if doc_payload.get("pms_inserted_at"):
        own_code = extract_pms_numeric_code(doc_payload.get("pms_insertion_notes"))
        if own_code:
            existing_pms_code = own_code
            convert_existing = True
    if not existing_pms_code and saved_doc.kind == DocumentKind.CONFIRMATION and saved_doc.source_quote_hash:
        own_sdk = sdk is None
        client = sdk if sdk is not None else PaoloSoftApiClient.from_active_config()
        try:
            try:
                src_quote = client.core.get_quote_by_hash(saved_doc.source_quote_hash)
                if isinstance(src_quote, dict):
                    if not persisted_meta and isinstance(src_quote.get("pms_metadata"), dict):
                        persisted_meta = dict(src_quote["pms_metadata"])
                    if src_quote.get("pms_inserted_at"):
                        matched = extract_pms_numeric_code(src_quote.get("pms_insertion_notes"))
                        if matched:
                            existing_pms_code = matched
                            convert_existing = True
            except Exception:
                pass
            if not existing_pms_code:
                try:
                    opts = client.core.list_option_expirations(only_expired=False)
                    for opt in opts:
                        if isinstance(opt, dict) and opt.get("document_hash") == saved_doc.source_quote_hash:
                            code = str(opt.get("pms_code") or "").strip()
                            if code:
                                existing_pms_code = code
                                convert_existing = True
                                break
                except Exception:
                    pass
        finally:
            if own_sdk:
                client.close()

    gw_provider = getattr(sys_settings, "payment_gateway_provider", None) or "teya"
    gw_name = get_payment_gateway_display_name(gw_provider)
    req = build_pms_reservation_request_from_domain(
        saved_doc,
        catalog_items_by_type=catalog_items_by_type,
        reservation_note_template=getattr(sys_settings, "pms_reservation_note_template", None) or "",
        quote_note_template=getattr(sys_settings, "pms_quote_note_template", None) or "",
        option_release_note_template=getattr(sys_settings, "pms_option_release_note_template", None) or "",
        stay_note_template=getattr(sys_settings, "pms_stay_note_template", None) or "",
        cleaning_note_template=getattr(sys_settings, "pms_cleaning_note_template", None) or "",
        meal_note_template=getattr(sys_settings, "pms_meal_note_template", None) or "",
        payment_gateway_name=gw_name,
        verification_record=verification_record,
        payment_status_summary=payment_status_summary,
        is_group=bool(saved_doc.is_group),
        existing_pms_code=existing_pms_code,
        convert_existing_option=convert_existing,
    )
    if persisted_meta:
        req = _apply_persisted_pms_metadata_to_request(req, persisted_meta)
    return req


def build_thin_client_pms_reservation_request_for_series_group(
    doc_payload: dict[str, Any],
    group_index: int,
    *,
    settings: Optional[Any] = None,
    payment_status_summary: Optional[str] = None,
) -> tuple[Any, Document, Any]:
    """Costruisce una `PmsReservationRequest` dedicata a un singolo gruppo di una Serie di Gruppi (`build_thin_client_pms_reservation_request_for_series_group`).

    Mantiene la Modalità Assistita (`auto_confirm_deposit=False`) e valorizza `series_group_id`
    e `group_name` (Tour Operator + etichetta gruppo) per tracciare l'esito PMS su ciascun gruppo.

    Args:
        doc_payload (dict[str, Any]): Payload JSON completo del documento Serie dal Server.
        group_index (int): Indice 0-based del gruppo nella lista `group_series`.
        settings (Optional[Any]): Eventuale `RemoteSystemSettingsDto` già caricato.
        payment_status_summary (Optional[str]): Eventuale riepilogo stato incasso.

    Returns:
        tuple[Any, Document, Any]: Tupla `(pms_request, single_group_doc, group_item)`.

    Raises:
        PmsReservationValidationError: Se l'indice gruppo non è valido o mancano camere.
    """
    from dataclasses import replace as dataclass_replace
    from core.exceptions import PmsReservationValidationError
    from features.quotes.domain.pms import (
        build_pms_reservation_request_from_domain,
        extract_pms_numeric_code,
    )
    from services.contracts.payments import get_payment_gateway_display_name

    saved_doc = api_payload_to_document(doc_payload)
    if not saved_doc.is_group_series or not saved_doc.group_series:
        raise PmsReservationValidationError("Il documento non contiene gruppi nella Serie.")
    if group_index < 0 or group_index >= len(saved_doc.group_series):
        raise PmsReservationValidationError(f"Indice gruppo non valido: {group_index}.")

    grp = saved_doc.group_series[group_index]
    if not grp.rooms:
        raise PmsReservationValidationError(f"Il gruppo '{grp.label}' non contiene alcuna camera da inserire nel PMS.")

    notes_parts = [p for p in (saved_doc.guest_notes.strip(), grp.notes.strip()) if p]
    single_group_doc = Document(
        id=saved_doc.id,
        kind=saved_doc.kind,
        hash_id=saved_doc.hash_id,
        progressive_number=saved_doc.progressive_number,
        status_id=saved_doc.status_id,
        language=saved_doc.language,
        guest_name=saved_doc.guest_name,
        stay_period=grp.effective_stay,
        party_composition=grp.effective_party_composition,
        rooms=list(grp.rooms),
        meetings=[],
        supplements=list(grp.supplements),
        sections=list(saved_doc.sections),
        discount=grp.discount,
        rate_plan=saved_doc.rate_plan,
        payment_terms=saved_doc.payment_terms,
        ending=saved_doc.ending,
        validity=saved_doc.validity,
        is_group=True,
        is_group_series=False,
        is_multi_option=False,
        source_quote_hash=saved_doc.source_quote_hash,
        caparra_amount=0.0,
        guest_notes="\n".join(notes_parts),
        include_city_tax_in_total=bool(saved_doc.include_city_tax_in_total),
        city_tax_policy=saved_doc.city_tax_policy,
    )

    sys_settings = settings if settings is not None else CatalogHttpCache.get_system_settings()
    catalog_items_by_type: dict[str, dict[int, Any]] = {}
    for cat_key in ("room_types", "board_bases", "rate_plans", "meeting_rooms"):
        items = CatalogHttpCache.get_items(cat_key)
        catalog_items_by_type[cat_key] = {int(i.id): i for i in items if getattr(i, "id", None) is not None}

    existing_pms_code: Optional[str] = None
    if grp.pms_reservation_code:
        existing_pms_code = extract_pms_numeric_code(grp.pms_reservation_code) or grp.pms_reservation_code.strip()
    elif grp.pms_insertion_notes:
        existing_pms_code = extract_pms_numeric_code(grp.pms_insertion_notes)

    gw_provider = getattr(sys_settings, "payment_gateway_provider", None) or "teya"
    gw_name = get_payment_gateway_display_name(gw_provider)

    req = build_pms_reservation_request_from_domain(
        single_group_doc,
        catalog_items_by_type=catalog_items_by_type,
        reservation_note_template=getattr(sys_settings, "pms_reservation_note_template", None) or "",
        quote_note_template=getattr(sys_settings, "pms_quote_note_template", None) or "",
        option_release_note_template=getattr(sys_settings, "pms_option_release_note_template", None) or "",
        stay_note_template=getattr(sys_settings, "pms_stay_note_template", None) or "",
        cleaning_note_template=getattr(sys_settings, "pms_cleaning_note_template", None) or "",
        meal_note_template=getattr(sys_settings, "pms_meal_note_template", None) or "",
        payment_gateway_name=gw_name,
        verification_record=None,
        payment_status_summary=payment_status_summary,
        is_group=True,
        existing_pms_code=existing_pms_code,
        convert_existing_option=bool(existing_pms_code),
    )
    to_label = f"{saved_doc.guest_name.last_name or saved_doc.guest_name.full_name} - {grp.label}".strip(" -")
    persisted_meta = (
        dict(doc_payload.get("pms_metadata") or {})
        if isinstance(doc_payload.get("pms_metadata"), dict)
        else {}
    )
    if persisted_meta:
        req = _apply_persisted_pms_metadata_to_request(req, persisted_meta)
    scoped_req = dataclass_replace(
        req,
        is_group=True,
        group_name=to_label[:120],
        series_group_id=grp.group_id,
        auto_confirm_deposit=False,
    )
    return scoped_req, single_group_doc, grp


__all__ = [
    "RemoteConfigurationRepository",
    "api_payload_to_document",
    "build_thin_client_pms_reservation_request",
    "build_thin_client_pms_reservation_request_for_series_group",
    "document_to_api_payload",
]
