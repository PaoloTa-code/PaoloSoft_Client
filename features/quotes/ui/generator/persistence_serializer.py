"""Modulo `features/quotes/ui/generator/persistence_serializer.py` dedicato a persistenza serializzatore (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, time
from types import SimpleNamespace
from typing import Any, Optional

from api_sdk.remote_catalogs import CatalogHttpCache
from features.quotes.domain.enums import PricingLogic


@dataclass
class LoadedDocumentSnapshots:
    """Classe `LoadedDocumentSnapshots` che rappresenta e gestisce caricato documento snapshot (del modulo Preventivi e Conferme).

    Attributes:
        supp_snapshots (dict[int, dict[str, Any]]): Parametro relativo a supplemento snapshot (`supp_snapshots`).
        doc_supp_data (dict[int, tuple[int, Optional[float]]]): Parametro relativo a documento supplemento dati (`doc_supp_data`).
        sec_snapshots (dict[int, dict[str, Any]]): Parametro relativo a secondi / sezione snapshot (`sec_snapshots`).
        custom_sections (list[dict[str, Any]]): Parametro relativo a personalizzato sezioni documento (`custom_sections`).
        sec_order_map (dict[int, int]): Parametro relativo a secondi / sezione ordine mappatura (`sec_order_map`).
        doc_sec_ids (list[Optional[int]]): Parametro relativo a documento secondi / sezione ID (`doc_sec_ids`).
        rate_plan_snapshot (Optional[dict[str, Any]]): Parametro relativo a tariffa piano tariffario snapshot (`rate_plan_snapshot`).
        has_validity_section (bool): Flag booleano di controllo per presenza di validità offerta sezione documento (`has_validity_section`).
    """

    supp_snapshots: dict[int, dict[str, Any]] = field(default_factory=dict)
    doc_supp_data: dict[int, tuple[int, Optional[float]]] = field(default_factory=dict)
    custom_supplements: list[dict[str, Any]] = field(default_factory=list)
    loaded_supplements: list[dict[str, Any]] = field(default_factory=list)
    sec_snapshots: dict[int, dict[str, Any]] = field(default_factory=dict)
    custom_sections: list[dict[str, Any]] = field(default_factory=list)
    sec_order_map: dict[int, int] = field(default_factory=dict)
    doc_sec_ids: list[Optional[int]] = field(default_factory=list)
    rate_plan_snapshot: Optional[dict[str, Any]] = None
    has_validity_section: bool = False


def extract_language_options(session: Any = None) -> tuple[list[str], str]:
    """Analizza ed estrae lingua opzioni dalla cache HTTP (`extract_language_options`).

    Args:
        session (Any): Parametro ignorato nel Thin Client HTTP (mantenuto per firma compatibile).

    Returns:
        tuple[list[str], str]: Lista codici lingua e codice lingua predefinito.
    """
    _ = session
    langs = CatalogHttpCache.get_languages()
    codes = [lang.code.strip().upper() for lang in langs if lang.code] if langs else ["IT", "EN"]
    default_code = next(
        (lang.code.strip().upper() for lang in langs if lang.is_default and lang.code),
        codes[0] if codes else "IT",
    )
    return codes, default_code


def extract_loaded_document_snapshots(
    session: Any,
    doc: Any,
) -> LoadedDocumentSnapshots:
    """Analizza ed estrae caricato documento snapshot (`extract_loaded_document_snapshots`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva oppure `None` su Thin Client HTTP.
        doc (Any): Istanza ORM `DocumentModel` oppure dizionario/Document JSON dal Server.

    Returns:
        LoadedDocumentSnapshots: Istanza di `LoadedDocumentSnapshots` risultante dall'esecuzione.
    """
    if isinstance(doc, dict):
        doc_lang = str(doc.get("language") or "IT").strip().upper()
        supp_snapshots: dict[int, dict[str, Any]] = {}
        doc_supp_data: dict[int, tuple[int, Optional[float]]] = {}
        custom_supplements: list[dict[str, Any]] = []
        loaded_supplements: list[dict[str, Any]] = []
        catalog_supp_ids = {s.id for s in CatalogHttpCache.get_items("supplements") if s.id is not None}
        for ds in doc.get("supplements") or []:
            sid = ds.get("supplement_id")
            raw_logic = ds.get("pricing_logic")
            try:
                snap_logic = PricingLogic(raw_logic) if raw_logic is not None else None
            except ValueError:
                snap_logic = None
            raw_dur = ds.get("duration_units")
            dur_units = int(raw_dur) if raw_dur is not None and int(raw_dur) > 0 else None
            row_spec = {
                "supplement_id": int(sid) if sid is not None else None,
                "name": ds.get("snapshot_supplement_name") or "",
                "description": ds.get("snapshot_supplement_description") or "",
                "quantity": max(1, int(ds.get("quantity") or 1)),
                "unit_price": float(ds.get("default_price") if ds.get("default_price") is not None else 0.0),
                "pricing_logic": snap_logic.value if snap_logic else PricingLogic.PER_STAY.value,
                "duration_units": dur_units,
                "is_name_custom": bool(ds.get("is_name_custom", False)),
                "pms_product_id": ds.get("pms_product_id"),
                "pms_charge_category_id": ds.get("pms_charge_category_id"),
                "pms_charge_category_name": ds.get("pms_charge_category_name") or "",
                "pms_vat_id": ds.get("pms_vat_id"),
                "pms_vat_rate": ds.get("pms_vat_rate"),
                "pms_description": ds.get("pms_description") or "",
                "send_to_pms": bool(ds.get("send_to_pms", False)),
                "target_room_index": ds.get("target_room_index"),
            }
            loaded_supplements.append(row_spec)
            if sid is not None and int(sid) in catalog_supp_ids and int(sid) not in doc_supp_data:
                supp_snapshots[int(sid)] = {
                    "lang": doc_lang,
                    "pricing_logic": snap_logic,
                    "name": ds.get("snapshot_supplement_name") or "",
                    "description": ds.get("snapshot_supplement_description") or "",
                    "duration_units": dur_units,
                    "is_name_custom": bool(ds.get("is_name_custom", False)),
                    "pms_product_id": ds.get("pms_product_id"),
                    "pms_charge_category_id": ds.get("pms_charge_category_id"),
                    "pms_charge_category_name": ds.get("pms_charge_category_name") or "",
                    "pms_vat_id": ds.get("pms_vat_id"),
                    "pms_vat_rate": ds.get("pms_vat_rate"),
                    "pms_description": ds.get("pms_description") or "",
                    "send_to_pms": bool(ds.get("send_to_pms", False)),
                    "target_room_index": ds.get("target_room_index"),
                }
                doc_supp_data[int(sid)] = (
                    int(ds.get("quantity") or 1),
                    ds.get("default_price"),
                )
            else:
                custom_supplements.append(row_spec)

        sections_raw = list(doc.get("sections") or [])
        sec_snapshots = {
            int(s["section_id"]): {
                "lang": doc_lang,
                "title": s.get("snapshot_title") or "",
                "content": s.get("snapshot_content") or "",
                "internal_name": s.get("internal_name"),
                "is_modified": bool(s.get("is_modified", False)),
            }
            for s in sections_raw
            if s.get("section_id")
        }
        custom_sections = [
            {
                "display_order": int(s.get("display_order") or idx),
                "title": s.get("snapshot_title") or "",
                "content": s.get("snapshot_content") or "",
                "internal_name": s.get("internal_name") or "Custom",
            }
            for idx, s in enumerate(sorted(sections_raw, key=lambda x: int(x.get("display_order") or 0)))
            if not s.get("section_id")
        ]
        sec_order_map = {
            int(s["section_id"]): int(s.get("display_order") or 0)
            for s in sections_raw
            if s.get("section_id")
        }
        doc_sec_ids = [s.get("section_id") for s in sections_raw]
        rp_raw = doc.get("rate_plan") or {}
        rate_plan_snapshot = {
            "rate_plan_id": rp_raw.get("rate_plan_id"),
            "lang": doc_lang,
            "name": rp_raw.get("name") or "",
            "conditions": rp_raw.get("conditions") or "",
        }
        exp_sec = next(
            (s for s in CatalogHttpCache.get_items("template_sections") if s.internal_name == "Scadenza Offerta"),
            None,
        )
        has_validity_section = bool(doc.get("validity")) or any(
            (exp_sec and s.get("section_id") == exp_sec.id) or s.get("internal_name") == "Scadenza Offerta"
            for s in sections_raw
        )
        return LoadedDocumentSnapshots(
            supp_snapshots=supp_snapshots,
            doc_supp_data=doc_supp_data,
            custom_supplements=custom_supplements,
            loaded_supplements=loaded_supplements,
            sec_snapshots=sec_snapshots,
            custom_sections=custom_sections,
            sec_order_map=sec_order_map,
            doc_sec_ids=doc_sec_ids,
            rate_plan_snapshot=rate_plan_snapshot,
            has_validity_section=has_validity_section,
        )

    supp_snapshots = {}
    doc_supp_data = {}
    custom_supplements = []
    loaded_supplements = []
    for ds in doc.supplements:
        raw_logic = getattr(ds, "pricing_logic", None)
        snap_logic = None
        if raw_logic is not None:
            try:
                snap_logic = (
                    raw_logic
                    if isinstance(raw_logic, PricingLogic)
                    else PricingLogic(raw_logic)
                )
            except ValueError:
                snap_logic = None
        raw_dur = getattr(ds, "duration_units", None)
        dur_units = int(raw_dur) if raw_dur is not None and int(raw_dur) > 0 else None
        row_spec = {
            "supplement_id": ds.supplement_id,
            "name": ds.snapshot_supplement_name or "",
            "description": ds.snapshot_supplement_description or "",
            "quantity": max(1, int(ds.quantity or 1)),
            "unit_price": float(ds.unit_price if ds.unit_price is not None else 0.0),
            "pricing_logic": snap_logic.value if snap_logic else PricingLogic.PER_STAY.value,
            "duration_units": dur_units,
            "is_name_custom": bool(getattr(ds, "is_name_custom", False)),
            "pms_product_id": getattr(ds, "pms_product_id", None),
            "pms_charge_category_id": getattr(ds, "pms_charge_category_id", None),
            "pms_charge_category_name": getattr(ds, "pms_charge_category_name", "") or "",
            "pms_vat_id": getattr(ds, "pms_vat_id", None),
            "pms_vat_rate": getattr(ds, "pms_vat_rate", None),
            "pms_description": getattr(ds, "pms_description", "") or "",
            "send_to_pms": bool(getattr(ds, "send_to_pms", False)),
            "target_room_index": getattr(ds, "target_room_index", None),
        }
        loaded_supplements.append(row_spec)
        if ds.supplement_id is not None and ds.supplement_id not in doc_supp_data:
            supp_snapshots[ds.supplement_id] = {
                "lang": doc.language,
                "pricing_logic": snap_logic,
                "name": ds.snapshot_supplement_name,
                "description": ds.snapshot_supplement_description,
                "duration_units": dur_units,
                "is_name_custom": bool(getattr(ds, "is_name_custom", False)),
                "pms_product_id": getattr(ds, "pms_product_id", None),
                "pms_charge_category_id": getattr(ds, "pms_charge_category_id", None),
                "pms_charge_category_name": getattr(ds, "pms_charge_category_name", "") or "",
                "pms_vat_id": getattr(ds, "pms_vat_id", None),
                "pms_vat_rate": getattr(ds, "pms_vat_rate", None),
                "pms_description": getattr(ds, "pms_description", "") or "",
                "send_to_pms": bool(getattr(ds, "send_to_pms", False)),
                "target_room_index": getattr(ds, "target_room_index", None),
            }
            doc_supp_data[ds.supplement_id] = (ds.quantity, ds.unit_price)
        else:
            custom_supplements.append(row_spec)

    sec_snapshots = {
        ds.section_id: {
            "lang": doc.language,
            "title": ds.snapshot_title,
            "content": ds.snapshot_content,
            "internal_name": getattr(ds, "snapshot_internal_name", None),
            "is_modified": bool(getattr(ds, "is_modified", False)),
        }
        for ds in doc.sections
        if ds.section_id is not None
    }
    custom_sections = [
        {
            "display_order": ds.display_order,
            "title": ds.snapshot_title or "",
            "content": ds.snapshot_content or "",
            "internal_name": getattr(ds, "snapshot_internal_name", None) or "Custom",
        }
        for ds in sorted(doc.sections, key=lambda s: s.display_order)
        if ds.section_id is None
    ]
    sec_order_map = (
        {ds.section_id: ds.display_order for ds in doc.sections}
        if doc.sections
        else {}
    )
    doc_sec_ids = [ds.section_id for ds in doc.sections]

    rate_plan_snapshot = {
        "rate_plan_id": doc.rate_plan_id,
        "lang": doc.language,
        "name": doc.snapshot_rate_plan_name,
        "conditions": doc.snapshot_rate_plan_conditions,
    }

    has_validity_section = any(
        getattr(ds, "snapshot_internal_name", None) == "Scadenza Offerta"
        for ds in doc.sections
    )

    return LoadedDocumentSnapshots(
        supp_snapshots=supp_snapshots,
        doc_supp_data=doc_supp_data,
        custom_supplements=custom_supplements,
        loaded_supplements=loaded_supplements,
        sec_snapshots=sec_snapshots,
        custom_sections=custom_sections,
        sec_order_map=sec_order_map,
        doc_sec_ids=doc_sec_ids,
        rate_plan_snapshot=rate_plan_snapshot,
        has_validity_section=has_validity_section,
    )


def fetch_catalog_bundle(session: Any, mode: Any) -> dict[str, Any]:
    """Recupera e restituisce il pacchetto cataloghi tramite la cache HTTP (`fetch_catalog_bundle`).

    Args:
        session (Any): Parametro ignorato nel Thin Client HTTP (mantenuto per compatibilità).
        mode (Any): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).

    Returns:
        dict[str, Any]: Dizionario strutturato con i cataloghi remoti.
    """
    _ = session
    CatalogHttpCache.load_all(force_refresh=True)
    settings = CatalogHttpCache.get_system_settings()
    sections = sorted(
        CatalogHttpCache.get_items("template_sections"),
        key=lambda x: (int(x.sort_order or 0), int(x.id or 0)),
    )
    return {
        "rate_plans": CatalogHttpCache.get_items("rate_plans"),
        "payment_methods": CatalogHttpCache.get_items("payment_methods"),
        "settings": settings,
        "default_payment_method_id": mode.get_default_payment_method_id(settings),
        "max_supplement_quantity": getattr(settings, "max_supplement_quantity", None) or 20,
        "supplements": CatalogHttpCache.get_items("supplements"),
        "sections": sections,
    }


def _parse_iso_date(raw: Any) -> Optional[date]:
    """Converte in `date` una stringa ISO o oggetto data/datetime (`_parse_iso_date`).

    Args:
        raw (Any): Valore grezzo proveniente dal payload JSON.

    Returns:
        Optional[date]: Data convertita oppure `None`.
    """
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return date.fromisoformat(raw.strip()[:10])
        except ValueError:
            return None
    return None


def _parse_iso_time(raw: Any) -> Optional[time]:
    """Converte in `time` una stringa oraria ISO o oggetto `time` (`_parse_iso_time`).

    Args:
        raw (Any): Valore grezzo proveniente dal payload JSON.

    Returns:
        Optional[time]: Orario convertito oppure `None`.
    """
    if isinstance(raw, time):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return time.fromisoformat(raw.strip())
        except ValueError:
            return None
    return None


def build_loaded_model_shim_from_api_dict(doc_dict: dict[str, Any]) -> tuple[SimpleNamespace, SimpleNamespace]:
    """Converte il payload JSON di `/api/v1/quotes/{id}` in shim compatibili con la UI (`build_loaded_model_shim_from_api_dict`).

    Args:
        doc_dict (dict[str, Any]): Dizionario JSON completo del preventivo o conferma restituito dal Server.

    Returns:
        tuple[SimpleNamespace, SimpleNamespace]: Tupla `(doc_shim, req_shim)` compatibile con `load_from_model` e gli helper UI.
    """
    guest_raw = doc_dict.get("guest_name") or {}
    guest_shim = SimpleNamespace(
        first_name=str(guest_raw.get("first_name") or ""),
        last_name=str(guest_raw.get("last_name") or ""),
        phone=str(guest_raw.get("phone") or ""),
        email=str(guest_raw.get("email") or ""),
    )

    stay_raw = doc_dict.get("stay_period") or {}
    ci_date = _parse_iso_date(stay_raw.get("check_in")) or date.today()
    co_date = _parse_iso_date(stay_raw.get("check_out")) or date.fromordinal(ci_date.toordinal() + 1)
    req_shim = SimpleNamespace(
        check_in_date=ci_date,
        check_out_date=co_date,
        guest=guest_shim,
    )

    rooms_shim: list[SimpleNamespace] = []
    for r in doc_dict.get("rooms") or []:
        occ = r.get("occupancy") or {}
        cstay = r.get("custom_stay") or {}
        rooms_shim.append(
            SimpleNamespace(
                room_type_id=r.get("room_type_id"),
                board_basis_id=r.get("board_basis_id"),
                board_basis=r.get("snapshot_board_name") or "",
                snapshot_room_name=r.get("snapshot_room_name") or "",
                snapshot_room_description=r.get("snapshot_room_description") or "",
                snapshot_board_description=r.get("snapshot_board_description") or "",
                rooms_count=int(r.get("quantity") or 1),
                adults_count=int(occ.get("adults") if occ.get("adults") is not None else 2),
                children_count=int(occ.get("children") or 0),
                infants_count=int(occ.get("infants") or 0),
                rate_plan_id=r.get("rate_plan_id"),
                snapshot_rate_plan_name=r.get("snapshot_rate_plan_name") or "",
                snapshot_rate_plan_conditions=r.get("snapshot_rate_plan_conditions") or "",
                stay_note=r.get("stay_note") or "",
                cleaning_note=r.get("cleaning_note") or "",
                meal_note=r.get("meal_note") or "",
                rate_type=str(r.get("rate_type") or "PER_STAY"),
                check_in_date=_parse_iso_date(cstay.get("check_in")),
                check_out_date=_parse_iso_date(cstay.get("check_out")),
                unit_price=float(r.get("unit_price") or 0.0),
                total_line_price=float(r.get("total_line_price") or 0.0),
                is_complimentary=bool(r.get("is_complimentary", False)),
                daily_prices=list(r.get("daily_prices") or []),
            )
        )

    group_series_shim: list[dict[str, Any]] = []
    for idx_g, gr in enumerate(doc_dict.get("group_series") or []):
        if isinstance(gr, dict):
            group_series_shim.append(dict(gr))

    meetings_shim: list[SimpleNamespace] = []
    for m in doc_dict.get("meetings") or []:
        meetings_shim.append(
            SimpleNamespace(
                meeting_room_id=m.get("meeting_room_id"),
                meeting_date=_parse_iso_date(m.get("meeting_date")),
                duration_slot=m.get("duration_slot") or "",
                layout=m.get("layout") or "",
                max_occupancy=int(m.get("max_occupancy") or 0),
                occupancy_details=m.get("occupancy_details") or "",
                net_rate=float(m.get("net_rate") or 0.0),
                vat_percentage=float(m.get("vat_percentage") or 0.0),
                quantity=int(m.get("quantity") or 1),
                snapshot_meeting_room_name=m.get("snapshot_meeting_room_name") or "",
                snapshot_meeting_room_description=m.get("snapshot_meeting_room_description") or "",
            )
        )

    rp_raw = doc_dict.get("rate_plan") or {}
    pm_raw = doc_dict.get("payment_terms") or {}
    end_raw = doc_dict.get("ending") or {}
    disc_raw = doc_dict.get("discount") or {}
    val_raw = doc_dict.get("validity") or {}

    doc_shim = SimpleNamespace(
        id=doc_dict.get("id"),
        document_hash_id=doc_dict.get("hash_id"),
        document_type=str(doc_dict.get("kind") or "Q").strip().upper(),
        language=str(doc_dict.get("language") or "IT").strip().upper(),
        source_quote_hash=doc_dict.get("source_quote_hash"),
        guest_notes=doc_dict.get("guest_notes") or "",
        is_group=bool(doc_dict.get("is_group", False)),
        is_group_series=bool(doc_dict.get("is_group_series", False)),
        group_series=group_series_shim,
        is_multi_option=bool(doc_dict.get("is_multi_option", False)),
        custom_preview_html=doc_dict.get("custom_preview_html"),
        include_city_tax_in_total=bool(doc_dict.get("include_city_tax_in_total", False)),
        city_tax_policy=(
            dict(doc_dict.get("city_tax_policy") or {})
            if isinstance(doc_dict.get("city_tax_policy"), dict)
            else None
        ),
        pms_metadata=(
            dict(doc_dict.get("pms_metadata") or {})
            if isinstance(doc_dict.get("pms_metadata"), dict)
            else {}
        ),
        caparra_amount=float(doc_dict.get("caparra_amount") or 0.0),
        payment_link_url=doc_dict.get("payment_link_url"),
        payment_link_amount=doc_dict.get("payment_link_amount"),
        payment_link_reference=doc_dict.get("payment_link_reference"),
        rate_plan_id=rp_raw.get("rate_plan_id"),
        payment_method_id=pm_raw.get("payment_method_id"),
        snapshot_payment_instructions=pm_raw.get("instructions"),
        ending_id=end_raw.get("ending_id"),
        snapshot_ending_text=end_raw.get("text"),
        discount_type=str(disc_raw.get("kind") or "NONE"),
        discount_amount=float(disc_raw.get("amount") or 0.0),
        discount_reason=disc_raw.get("reason") or "",
        validity_date=_parse_iso_date(val_raw.get("expiration_date")),
        validity_time=_parse_iso_time(val_raw.get("expiration_time")),
        rooms=rooms_shim,
        meetings=meetings_shim,
        request=req_shim,
    )
    return doc_shim, req_shim
