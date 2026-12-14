"""Modulo `features/quotes/domain/pms.py` dedicato a PMS TeamSystem (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Optional

from features.quotes.domain.document import Document
from features.quotes.domain.enums import DiscountType, DocumentKind
from features.quotes.domain.value_objects import round_currency

# Callback signature: (current_step: int, total_steps: int, status_message: str)
from services.contracts.pms import (
    BasePmsClient,
    DEFAULT_PMS_PAYMENT_METHODS,
    PMS_RESERVATION_STATUSES,
    PmsBillChargeItem,
    PmsBillingInfo,
    PmsCustomerSearchItem,
    PmsInsertionResult,
    PmsMeetingRoomReservationItem,
    PmsOptionExpirationBatchResult,
    PmsOptionExpirationItemResult,
    PmsPaymentMethod,
    PmsProgressCallback,
    PmsReservationRequest,
    PmsRoomReservationItem,
    PmsTagItem,
    apply_option_release_statement_to_note,
    format_option_release_statement,
    map_circuit_to_teamsystem,
)

DEFAULT_OPTION_EXPIRED_TEMPLATES: dict[str, dict[str, str]] = {
    "IT": {
        "email_subject": "Rilascio opzione di prenotazione - {{hotel_name}} (Rif. {{quote_ref}})",
        "email_body": (
            "Gentile {{guest_name}},\n\n"
            "La informiamo che l'opzione di prenotazione per il Suo soggiorno dal {{check_in}} al {{check_out}} "
            "(Riferimento {{quote_ref}}) è scaduta in data {{expiration_date}} alle ore {{expiration_time}}.\n\n"
            "Non avendo ricevuto conferma, la disponibilità della camera è stata rilasciata e la prenotazione risulta ora cancellata.\n\n"
            "Restiamo a Sua completa disposizione per verificare nuove disponibilità o proporle un nuovo preventivo.\n\n"
            "Cordiali saluti,\n"
            "{{hotel_name}}"
        ),
        "whatsapp_text": (
            "Gentile {{guest_name}}, Le comunichiamo che l'opzione per il Suo soggiorno dal {{check_in}} al {{check_out}} "
            "(Rif. {{quote_ref}}) è scaduta ed è stata rilasciata. Restiamo a Sua completa disposizione per qualsiasi nuova richiesta. "
            "Cordiali saluti, {{hotel_name}}"
        ),
    },
    "EN": {
        "email_subject": "Booking option released - {{hotel_name}} (Ref. {{quote_ref}})",
        "email_body": (
            "Dear {{guest_name}},\n\n"
            "Please be informed that the booking option for your stay from {{check_in}} to {{check_out}} "
            "(Reference {{quote_ref}}) expired on {{expiration_date}} at {{expiration_time}}.\n\n"
            "As no confirmation was received, the room availability has been released and the reservation has been cancelled.\n\n"
            "We remain at your disposal should you wish to check new availability or request a new quote.\n\n"
            "Best regards,\n"
            "{{hotel_name}}"
        ),
        "whatsapp_text": (
            "Dear {{guest_name}}, please note that the booking option for your stay from {{check_in}} to {{check_out}} "
            "(Ref. {{quote_ref}}) has expired and has been released. We remain at your disposal for new requests. "
            "Best regards, {{hotel_name}}"
        ),
    },
    "DE": {
        "email_subject": "Freigabe der Buchungsoption - {{hotel_name}} (Ref. {{quote_ref}})",
        "email_body": (
            "Sehr geehrte(r) {{guest_name}},\n\n"
            "wir möchten Sie darüber informieren, dass Ihre Reservierungsoption für den Aufenthalt vom {{check_in}} bis {{check_out}} "
            "(Referenz {{quote_ref}}) am {{expiration_date}} um {{expiration_time}} Uhr abgelaufen ist.\n\n"
            "Da keine Bestätigung eingegangen ist, wurde das Zimmer freigegeben und die Reservierung storniert.\n\n"
            "Für weitere Fragen oder ein neues Angebot stehen wir Ihnen gerne zur Verfügung.\n\n"
            "Mit freundlichen Grüßen,\n"
            "{{hotel_name}}"
        ),
        "whatsapp_text": (
            "Sehr geehrte(r) {{guest_name}}, Ihre Buchungsoption vom {{check_in}} bis {{check_out}} (Ref. {{quote_ref}}) "
            "ist abgelaufen und wurde freigegeben. Bei Fragen stehen wir Ihnen gerne zur Verfügung. "
            "Herzliche Grüße, {{hotel_name}}"
        ),
    },
    "FR": {
        "email_subject": "Libération de l'option de réservation - {{hotel_name}} (Réf. {{quote_ref}})",
        "email_body": (
            "Cher/Chère {{guest_name}},\n\n"
            "Nous vous informons que l'option de réservation pour votre séjour du {{check_in}} au {{check_out}} "
            "(Référence {{quote_ref}}) a expiré le {{expiration_date}} à {{expiration_time}}.\n\n"
            "N'ayant pas reçu de confirmation, la chambre a été libérée et la réservation a été annulée.\n\n"
            "Nous restons à votre entière disposition pour toute nouvelle demande ou nouveau devis.\n\n"
            "Cordialement,\n"
            "{{hotel_name}}"
        ),
        "whatsapp_text": (
            "Cher/Chère {{guest_name}}, votre option pour le séjour du {{check_in}} au {{check_out}} (Réf. {{quote_ref}}) "
            "a expiré et a été libérée. Nous restons à votre disposition pour toute nouvelle demande. "
            "Cordialement, {{hotel_name}}"
        ),
    },
}


_OPTION_RELEASE_PLACEHOLDER_RE = re.compile(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}|\{\s*([a-zA-Z0-9_]+)\s*\}")


def render_option_release_template(template: str, context: dict[str, Any]) -> str:
    """Formatta e genera l'output per opzione rilascio modello (template) (`render_option_release_template`) (del modulo Preventivi e Conferme).

    Args:
        template (str): Parametro relativo a modello (template) (`template`).
        context (dict[str, Any]): Contesto browser Playwright (comprensivo di cookie SSO e storage state).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not template:
        return ""
    norm_ctx: dict[str, str] = {
        str(k).strip().lower(): str(v if v is not None else "").strip()
        for k, v in (context or {}).items()
    }

    def _replace(match: re.Match[str]) -> str:
        """Esegue l'operazione di sostituzione (`_replace`) (del modulo Preventivi e Conferme).

        Args:
            match (re.Match[str]): Parametro relativo a corrispondenza (`match`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        raw_key = match.group(1) or match.group(2) or ""
        key = raw_key.strip().lower()
        if key in norm_ctx:
            return norm_ctx[key]
        return match.group(0)

    return _OPTION_RELEASE_PLACEHOLDER_RE.sub(_replace, str(template))


def build_pms_bill_charges_from_document(
    doc: Document,
    *,
    include_meetings: bool = True,
) -> tuple[PmsBillChargeItem, ...]:
    """Costruisce gli addebiti POS (`PmsBillChargeItem`) associati a supplementi ed eventualmente sale meeting (`build_pms_bill_charges_from_document`).

    Esclude le righe con `send_to_pms=False` e gli omaggi a `0,00 €` (`default_price <= 0`).
    Quando le sale meeting vengono inserite come risorse orarie native TeamSystem (`ReservedResource`),
    impostare `include_meetings=False` per evitare doppia fatturazione sul conto prenotazione.

    Args:
        doc (Document): Entità di dominio preventivo o conferma.
        include_meetings (bool): Se `True` (default compatibile), include le sale con `send_to_pms=True` come POS extra;
            se `False`, esclude le sale meeting perché gestite come risorse orarie native sul PMS.

    Returns:
        tuple[PmsBillChargeItem, ...]: Tupla ordinata degli addebiti pronti per l'invio su conto PMS.
    """
    eff_stay = doc.effective_supplement_stay
    eff_party = doc.effective_party_composition
    booker_name = f"{doc.guest_name.last_name} {doc.guest_name.first_name}".strip()
    charges: list[PmsBillChargeItem] = []

    for supp in doc.supplements:
        if not bool(getattr(supp, "send_to_pms", False)):
            continue
        unit_price = round_currency(float(supp.default_price or 0.0))
        if unit_price <= 0.0:
            continue
        qty = supp.calculate_effective_pms_quantity(eff_stay, eff_party)
        if bool(getattr(supp, "is_name_custom", False)) and str(supp.snapshot_supplement_name or "").strip():
            desc = str(supp.snapshot_supplement_name).strip()
        else:
            desc = str(getattr(supp, "pms_description", "") or supp.snapshot_supplement_name or "").strip()
        cat_name = str(getattr(supp, "pms_charge_category_name", "") or "").strip() or "Servizi"
        charges.append(
            PmsBillChargeItem(
                charge_category_name=cat_name,
                description=desc or "Addebito POS",
                unit_price_eur=unit_price,
                quantity=max(1, int(qty)),
                competence_date=doc.stay_period.check_in,
                reservation_code=str(doc.hash_id or ""),
                booker_name=booker_name,
                charge_category_id=str(getattr(supp, "pms_charge_category_id", "") or "").strip(),
                vat_id=str(getattr(supp, "pms_vat_id", "") or "").strip(),
                pms_product_id=str(getattr(supp, "pms_product_id", "") or "").strip(),
                target_room_index=getattr(supp, "target_room_index", None),
                dedupe_scope="exact",
            )
        )

    if include_meetings:
        for meeting in doc.meetings:
            if not bool(getattr(meeting, "send_to_pms", False)):
                continue
            unit_gross = round_currency(float(meeting.unit_gross_rate or 0.0))
            if unit_gross <= 0.0:
                continue
            qty = max(1, int(meeting.quantity or 1))
            desc = str(getattr(meeting, "pms_description", "") or meeting.snapshot_meeting_room_name or "").strip()
            cat_name = str(getattr(meeting, "pms_charge_category_name", "") or "").strip() or "Servizi"
            charges.append(
                PmsBillChargeItem(
                    charge_category_name=cat_name,
                    description=desc or "Sala Meeting",
                    unit_price_eur=unit_gross,
                    quantity=qty,
                    competence_date=meeting.meeting_date or doc.stay_period.check_in,
                    reservation_code=str(doc.hash_id or ""),
                    booker_name=booker_name,
                    charge_category_id=str(getattr(meeting, "pms_charge_category_id", "") or "").strip(),
                    vat_id=str(getattr(meeting, "pms_vat_id", "") or "").strip(),
                    pms_product_id=str(getattr(meeting, "pms_product_id", "") or "").strip(),
                    target_room_index=None,
                    dedupe_scope="exact",
                )
            )

    return tuple(charges)


def compute_net_resource_prices(
    doc: Document,
    *,
    has_pms_bill_charges: Optional[bool] = None,
    include_meetings_as_resources: bool = True,
) -> tuple[list[float], list[float]]:
    """Calcola i prezzi netti scontati per camere e sale meeting native sul PMS (`compute_net_resource_prices`).

    Ripartisce in centesimi esatti l'eventuale sconto globale del documento sulle risorse native
    (camere e, se `include_meetings_as_resources=True`, sale meeting) garantendo la quadratura
    `Camere + Sale Meeting + Addebiti POS == grand_total`.

    Args:
        doc (Document): Entità di dominio preventivo o conferma.
        has_pms_bill_charges (Optional[bool]): Flag esplicito presenza addebiti POS a prezzo pieno; se `None`, dedotto.
        include_meetings_as_resources (bool): Se `True`, include `doc.meetings` nel pool risorse native PMS.

    Returns:
        tuple[list[float], list[float]]: Coppia `(net_room_prices, net_meeting_prices)`.
    """
    from features.quotes.domain.money import (
        allocate_proportional_cents,
        from_cents,
        to_cents,
    )

    raw_rooms = [round_currency(r.calculate_total(doc.stay_period)) for r in doc.rooms]
    raw_meetings = [round_currency(m.calculate_total()) for m in doc.meetings]

    if not raw_rooms and not (include_meetings_as_resources and raw_meetings):
        return raw_rooms, raw_meetings

    subtotal_cents = to_cents(doc.subtotal)
    if subtotal_cents <= 0:
        return raw_rooms, raw_meetings

    discount_savings_cents = to_cents(doc.discount.calculate_savings(doc.subtotal))
    if doc.discount.kind == DiscountType.NONE or discount_savings_cents <= 0:
        return raw_rooms, raw_meetings

    pool_raw = list(raw_rooms) + (list(raw_meetings) if include_meetings_as_resources else [])
    pool_cents = [to_cents(v) for v in pool_raw]
    pool_sum_cents = sum(pool_cents)
    if pool_sum_cents <= 0:
        return raw_rooms, raw_meetings

    if has_pms_bill_charges is None:
        has_pms_bill_charges = bool(
            build_pms_bill_charges_from_document(doc, include_meetings=not include_meetings_as_resources)
        )

    if has_pms_bill_charges:
        target_discount_cents = min(pool_sum_cents, discount_savings_cents)
    else:
        non_pool_cents = max(0, subtotal_cents - pool_sum_cents)
        target_discount_cents = allocate_proportional_cents(
            discount_savings_cents, [pool_sum_cents, non_pool_cents]
        )[0]

    per_item_discounts = allocate_proportional_cents(
        min(pool_sum_cents, target_discount_cents), pool_cents
    )
    discounted_pool = [
        from_cents(max(0, raw_c - disc_c))
        for raw_c, disc_c in zip(pool_cents, per_item_discounts)
    ]

    room_count = len(raw_rooms)
    net_rooms = discounted_pool[:room_count]
    net_meetings = (
        discounted_pool[room_count:]
        if include_meetings_as_resources
        else raw_meetings
    )
    return net_rooms, net_meetings


def compute_net_room_prices(
    doc: Document,
    *,
    has_pms_bill_charges: Optional[bool] = None,
) -> list[float]:
    """Calcola netto camera prezzi (`compute_net_room_prices`) (del modulo Preventivi e Conferme).

    Quando esistono addebiti POS inviati a prezzo pieno (`has_pms_bill_charges=True`), le camere
    assorbono l'intero sconto globale così da far quadrare `Camere PMS + Addebiti POS == grand_total`.

    Args:
        doc (Document): Istanza del documento o del modello ORM associato.
        has_pms_bill_charges (Optional[bool]): Flag esplicito opzionale; se `None`, viene dedotto dagli addebiti POS attivi.

    Returns:
        list[float]: Collezione degli elementi estratti o elaborati.
    """
    net_rooms, _ = compute_net_resource_prices(
        doc,
        has_pms_bill_charges=has_pms_bill_charges,
        include_meetings_as_resources=False,
    )
    return net_rooms


def compute_net_meeting_prices(
    doc: Document,
    *,
    has_pms_bill_charges: Optional[bool] = None,
) -> list[float]:
    """Calcola i prezzi netti scontati (IVA inclusa) delle sale meeting inserite come risorse native PMS (`compute_net_meeting_prices`).

    Args:
        doc (Document): Entità di dominio preventivo o conferma.
        has_pms_bill_charges (Optional[bool]): Flag opzionale presenza addebiti POS a prezzo pieno.

    Returns:
        list[float]: Elenco dei totali lordi concordati per ciascuna riga `doc.meetings`.
    """
    _, net_meetings = compute_net_resource_prices(
        doc,
        has_pms_bill_charges=has_pms_bill_charges,
        include_meetings_as_resources=True,
    )
    return net_meetings


from features.quotes.domain.pms_note_builder import (
    PRESET_CLEAN_2_LINES,
    PRESET_QUOTE_CLEAN,
    PmsNoteContext,
    PmsNoteTemplateEngine,
)


def build_pms_reservation_note(
    doc: Document,
    payment_status_summary: str = "",
    template: str = "",
    operator_name: str = "",
    gateway_name: str = "",
    teya_status_summary: str = "",
    extra_data: Optional[dict[str, Any]] = None,
) -> str:
    """Costruisce e restituisce PMS TeamSystem prenotazione nota (`build_pms_reservation_note`) (del modulo Preventivi e Conferme).

    Args:
        doc (Document): Istanza del documento o del modello ORM associato.
        payment_status_summary (str): Parametro relativo a pagamento stato riepilogo (`payment_status_summary`).
        template (str): Parametro relativo a modello (template) (`template`).
        operator_name (str): Stringa o testo per operatore nome (`operator_name`).
        gateway_name (str): Stringa o testo per gateway di pagamento nome (`gateway_name`).
        teya_status_summary (str): Parametro relativo a Teya Business stato riepilogo (`teya_status_summary`).
        extra_data (Optional[dict[str, Any]]): Parametro relativo a aggiuntivo dati (`extra_data`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    ctx = PmsNoteContext.from_document(
        doc=doc,
        payment_status_summary=payment_status_summary,
        operator_name=operator_name,
        gateway_name=gateway_name,
        teya_status_summary=teya_status_summary,
        extra_data=extra_data,
    )
    return PmsNoteTemplateEngine.render(template=template, context=ctx)


def validate_document_for_pms(doc: Document, is_group: bool = False) -> Optional[str]:
    """Verifica e valida documento per PMS TeamSystem (`validate_document_for_pms`) (del modulo Preventivi e Conferme).

    Supporta sia prenotazioni Individuali sia prenotazioni di Gruppo (`is_group=True`).

    Args:
        doc (Document): Istanza del documento o del modello ORM associato.
        is_group (bool): Flag booleano di controllo per verifica gruppo (`is_group`).

    Returns:
        Optional[str]: Eventuale messaggio di errore di validazione, oppure `None` se valido.
    """
    _ = is_group
    if doc.kind not in (DocumentKind.CONFIRMATION, DocumentKind.QUOTATION):
        return "L'inserimento nel PMS è disponibile esclusivamente per Preventivi e Conferme."
    if not doc.hash_id:
        doc_type_str = "Il Preventivo" if doc.kind == DocumentKind.QUOTATION else "La Conferma"
        return f"{doc_type_str} deve essere prima salvato con un codice identificativo ufficiale."
    if not doc.guest_name.first_name.strip() or not doc.guest_name.last_name.strip():
        return "Nome e Cognome dell'ospite sono obbligatori."
    if not doc.rooms and not doc.meetings:
        return "Il documento non contiene alcuna camera né sala meeting da inserire nel PMS."
    return None


def _default_meeting_housekeeping_note(meeting: Any) -> str:
    """Genera la nota predefinita `HOUSEKEEPING` con pax e allestimento per una sala meeting (`_default_meeting_housekeeping_note`).

    Args:
        meeting (Any): Riga `MeetingRoomLineItem`.

    Returns:
        str: Testo operativo sintetico (es. `'30 pax a Platea'`) oppure stringa vuota.
    """
    occ = str(getattr(meeting, "occupancy_details", "") or "").strip()
    layout = str(getattr(meeting, "layout", "") or "").strip()
    if occ:
        if layout and layout.casefold() not in occ.casefold():
            return f"{occ} — {layout}"
        return occ
    pax = int(getattr(meeting, "max_occupancy", 0) or 0)
    parts: list[str] = []
    if pax > 0:
        parts.append(f"{pax} pax")
    if layout:
        parts.append(layout)
    return " ".join(parts).strip()


def build_pms_meeting_items_from_domain(
    doc: Document,
    meeting_rooms_map: Optional[dict[int, Any]] = None,
    agreed_meeting_prices: Optional[list[float]] = None,
) -> list[PmsMeetingRoomReservationItem]:
    """Converte le righe `doc.meetings` in `PmsMeetingRoomReservationItem` pronti per TeamSystem (`build_pms_meeting_items_from_domain`).

    Args:
        doc (Document): Entità di dominio preventivo o conferma.
        meeting_rooms_map (Optional[dict[int, Any]]): Mappa opzionale `{meeting_room_id: MeetingRoom|RemoteCatalogItemDto}`.
        agreed_meeting_prices (Optional[list[float]]): Eventuali prezzi lordi scontati calcolati da `compute_net_resource_prices`.

    Returns:
        list[PmsMeetingRoomReservationItem]: Lista ordinata di risorse orarie meeting pronte per il PMS.
    """
    from features.quotes.domain.line_items import infer_meeting_time_range

    mr_map = meeting_rooms_map or {}
    prices = (
        agreed_meeting_prices
        if agreed_meeting_prices is not None and len(agreed_meeting_prices) == len(doc.meetings)
        else [round_currency(m.calculate_total()) for m in doc.meetings]
    )
    items: list[PmsMeetingRoomReservationItem] = []
    for meeting, agreed_price in zip(doc.meetings, prices):
        raw_list_price = round_currency(meeting.calculate_total())
        mr_obj = mr_map.get(meeting.meeting_room_id) if meeting.meeting_room_id else None
        mr_it = ""
        mr_en = ""
        cat_rt_id = ""
        cat_res_id = ""
        cat_res_code = ""
        cat_def_start = ""
        cat_def_end = ""
        cat_layout_id = ""
        if mr_obj is not None:
            if hasattr(mr_obj, "get_localized"):
                mr_it = mr_obj.get_localized("name", "IT")
                mr_en = mr_obj.get_localized("name", "EN")
            cat_rt_id = str(getattr(mr_obj, "pms_resource_type_id", "") or "").strip()
            cat_res_id = str(getattr(mr_obj, "pms_resource_id", "") or "").strip()
            cat_res_code = str(getattr(mr_obj, "pms_resource_code", "") or "").strip()
            cat_def_start = str(getattr(mr_obj, "default_start_time", "") or "").strip()
            cat_def_end = str(getattr(mr_obj, "default_end_time", "") or "").strip()
            target_lay = str(meeting.layout or "").strip().lower()
            if target_lay and getattr(mr_obj, "layouts", None):
                for lay in mr_obj.layouts:
                    lay_pms = str(getattr(lay, "pms_layout_id", "") or "").strip()
                    if not lay_pms:
                        continue
                    names = []
                    if hasattr(lay, "get_translations_map"):
                        names.extend(str(v).strip().lower() for v in lay.get_translations_map("name").values() if v)
                    elif hasattr(lay, "get_localized"):
                        names.extend([
                            str(lay.get_localized("name", "IT") or "").strip().lower(),
                            str(lay.get_localized("name", "EN") or "").strip().lower(),
                        ])
                    if target_lay in names:
                        cat_layout_id = lay_pms
                        break

        start_d = meeting.meeting_date or doc.stay_period.check_in
        end_d = getattr(meeting, "effective_end_date", None) or start_d
        if end_d < start_d:
            end_d = start_d

        raw_st = str(getattr(meeting, "start_time", "") or "").strip() or cat_def_start
        raw_et = str(getattr(meeting, "end_time", "") or "").strip() or cat_def_end
        eff_start_t, eff_end_t = infer_meeting_time_range(meeting.duration_slot, raw_st, raw_et)

        cleaning_n = str(getattr(meeting, "cleaning_note", "") or "").strip()
        if not cleaning_n:
            cleaning_n = _default_meeting_housekeeping_note(meeting)

        items.append(
            PmsMeetingRoomReservationItem(
                meeting_room_name=meeting.snapshot_meeting_room_name or mr_it or "Sala Meeting",
                meeting_room_id=meeting.meeting_room_id,
                meeting_room_name_it=mr_it,
                meeting_room_name_en=mr_en,
                start_date=start_d,
                end_date=end_d,
                start_time=eff_start_t,
                end_time=eff_end_t,
                quantity=max(1, int(meeting.quantity or 1)),
                list_total_price=raw_list_price,
                agreed_total_price=agreed_price,
                duration_slot=meeting.duration_slot or "",
                layout_name=meeting.layout or "",
                max_occupancy=int(meeting.max_occupancy or 0),
                occupancy_details=meeting.occupancy_details or "",
                pms_resource_type_id=(str(getattr(meeting, "pms_resource_type_id", "") or "").strip() or cat_rt_id),
                pms_resource_id=(str(getattr(meeting, "pms_resource_id", "") or "").strip() or cat_res_id),
                pms_resource_code=(str(getattr(meeting, "pms_resource_code", "") or "").strip() or cat_res_code),
                pms_layout_id=(str(getattr(meeting, "pms_layout_id", "") or "").strip() or cat_layout_id),
                charge_category_id="",
                rate_id="",
                master_room_index=None,
                master_reserved_resource_id="",
                stay_note=str(getattr(meeting, "stay_note", "") or "").strip(),
                cleaning_note=cleaning_n,
                meal_note=str(getattr(meeting, "meal_note", "") or "").strip(),
            )
        )
    return items


def build_pms_reservation_request_from_domain(
    doc: Document,
    *,
    catalog_items_by_type: Optional[dict[str, dict[int, Any]]] = None,
    reservation_note_template: str = "",
    quote_note_template: str = "",
    option_release_note_template: str = "",
    stay_note_template: str = "",
    cleaning_note_template: str = "",
    meal_note_template: str = "",
    payment_gateway_name: str = "Online",
    verification_record: Optional[dict[str, Any]] = None,
    payment_status_summary: Optional[str] = None,
    is_group: bool = False,
    existing_pms_code: Optional[str] = None,
    convert_existing_option: bool = False,
    manual_deposit_amount: Optional[float] = None,
    bill_charges: Optional[tuple[PmsBillChargeItem, ...]] = None,
    company_name: Optional[str] = None,
    market_segment_id: Optional[str] = None,
    allow_meeting_overbooking: bool = False,
    attach_to_existing_reservation: bool = False,
) -> PmsReservationRequest:
    """Costruisce `PmsReservationRequest` da `Document` puro e cataloghi in memoria senza ORM (`build_pms_reservation_request_from_domain`).

    Args:
        doc (Document): Entità di dominio preventivo o conferma.
        catalog_items_by_type (Optional[dict[str, dict[int, Any]]]): Mappa opzionale cataloghi indicizzati per ID.
        reservation_note_template (str): Modello note per conferme.
        quote_note_template (str): Modello note per opzioni/preventivi.
        stay_note_template (str): Fallback nota soggiorno per camera.
        cleaning_note_template (str): Fallback nota pulizie per camera.
        meal_note_template (str): Fallback nota ristorazione per camera.
        payment_gateway_name (str): Nome gateway pagamento attivo.
        verification_record (Optional[dict[str, Any]]): Eventuale verifica pagamento dal Server.
        payment_status_summary (Optional[str]): Etichetta riepilogativa stato incasso.
        is_group (bool): Indica se documento gruppi.
        existing_pms_code (Optional[str]): Eventuale codice prenotazione PMS dell'opzione da convertire.
        convert_existing_option (bool): Se `True`, converte l'opzione PMS esistente anziché crearne una duplicata.
        manual_deposit_amount (Optional[float]): Importo caparra confirmatoria inserito manualmente dall'operatore.

    Returns:
        PmsReservationRequest: Richiesta pronta per invio HTTP a `/api/v1/pms/reservations`.

    Raises:
        PmsReservationValidationError: Se mancano requisiti minimi di validazione PMS.
    """
    from core.exceptions import PmsReservationValidationError

    err = validate_document_for_pms(doc, is_group=is_group)
    if err:
        raise PmsReservationValidationError(err)

    cat = catalog_items_by_type or {}
    rt_map = cat.get("room_types") or {}
    bb_map = cat.get("board_bases") or {}
    rp_map = cat.get("rate_plans") or {}
    mr_map = cat.get("meeting_rooms") or {}

    rp_name = doc.rate_plan.name if doc.rate_plan and doc.rate_plan.name else ""
    if doc.rate_plan and doc.rate_plan.rate_plan_id and doc.rate_plan.rate_plan_id in rp_map:
        rp_obj = rp_map[doc.rate_plan.rate_plan_id]
        rp_it = rp_obj.get_localized("name", "IT") if hasattr(rp_obj, "get_localized") else ""
        if rp_it:
            rp_name = rp_it

    has_native_meetings = bool(doc.meetings)
    eff_bill_charges = (
        tuple(bill_charges)
        if bill_charges is not None
        else build_pms_bill_charges_from_document(doc, include_meetings=not has_native_meetings)
    )
    net_prices, net_meeting_prices = compute_net_resource_prices(
        doc,
        has_pms_bill_charges=bool(eff_bill_charges),
        include_meetings_as_resources=has_native_meetings,
    )
    room_items: list[PmsRoomReservationItem] = []
    for room, agreed_price in zip(doc.rooms, net_prices):
        eff_stay = room.get_effective_stay(doc.stay_period)
        raw_list_price = round_currency(room.calculate_total(doc.stay_period))
        room_it = ""
        room_en = ""
        room_pms_code = ""
        if room.room_type_id and room.room_type_id in rt_map:
            rt_obj = rt_map[room.room_type_id]
            if hasattr(rt_obj, "get_localized"):
                room_it = rt_obj.get_localized("name", "IT")
                room_en = rt_obj.get_localized("name", "EN")
            room_pms_code = str(getattr(rt_obj, "pms_room_code", "") or "").strip().upper()
        board_name = room.snapshot_board_name or ""
        if room.board_basis_id and room.board_basis_id in bb_map:
            bb_obj = bb_map[room.board_basis_id]
            bb_it = bb_obj.get_localized("name", "IT") if hasattr(bb_obj, "get_localized") else ""
            if bb_it:
                board_name = bb_it
        room_rp_name = room.snapshot_rate_plan_name
        if not room_rp_name and room.rate_plan_id and room.rate_plan_id in rp_map:
            rp_obj = rp_map[room.rate_plan_id]
            room_rp_name = rp_obj.get_localized("name", "IT") if hasattr(rp_obj, "get_localized") else ""
        room_rp_name = room_rp_name or rp_name or "Tariffa Flessibile"
        room_items.append(
            PmsRoomReservationItem(
                room_name=room.snapshot_room_name or room_it or "Standard",
                room_type_id=room.room_type_id,
                room_name_it=room_it,
                room_name_en=room_en,
                rate_plan_name=room_rp_name,
                board_basis_name=board_name or "Camera e Colazione",
                check_in=eff_stay.check_in,
                check_out=eff_stay.check_out,
                adults=room.occupancy.adults,
                children=room.occupancy.children,
                infants=room.occupancy.infants,
                quantity=max(1, room.quantity),
                list_total_price=raw_list_price,
                agreed_total_price=agreed_price,
                stay_note=room.stay_note or stay_note_template or "",
                cleaning_note=room.cleaning_note or cleaning_note_template or "",
                meal_note=room.meal_note or meal_note_template or "",
                pms_room_code=room_pms_code,
                daily_prices=tuple(getattr(room, "daily_prices", ()) or ()),
            )
        )

    meeting_items = build_pms_meeting_items_from_domain(
        doc,
        meeting_rooms_map=mr_map,
        agreed_meeting_prices=net_meeting_prices,
    )

    eff_check_in = doc.stay_period.check_in
    eff_check_out = doc.stay_period.check_out
    if not room_items and meeting_items:
        eff_check_in = min(m.start_date for m in meeting_items)
        eff_check_out = max(m.end_date for m in meeting_items)

    is_quote = doc.kind == DocumentKind.QUOTATION
    manual_deposit = round_currency(float(manual_deposit_amount or 0.0))
    if manual_deposit < 0:
        manual_deposit = 0.0
    doc_caparra = round_currency(float(doc.caparra_amount or 0.0)) if (not is_quote and doc.caparra_amount) else 0.0
    if doc_caparra < 0:
        doc_caparra = 0.0
    v_rec = verification_record
    card_circuit = None
    verified_amount = None
    payment_url = doc.payment_link_url or None
    verified_at = None
    verified_gw = payment_gateway_name or "Online"
    is_paid = False
    if isinstance(v_rec, dict) and str(v_rec.get("status") or "").upper().endswith("PAID"):
        is_paid = True
        card_circuit = v_rec.get("card_circuit") or None
        verified_amount = (
            v_rec.get("paid_amount")
            or (doc.caparra_amount if doc.caparra_amount and doc.caparra_amount > 0 else None)
            or (doc.payment_link_amount if doc.payment_link_amount and doc.payment_link_amount > 0 else None)
        )
        payment_url = v_rec.get("payment_url") or payment_url
        verified_at = v_rec.get("verified_at_str") or None
        if str(v_rec.get("gateway_name") or "").strip():
            verified_gw = str(v_rec.get("gateway_name")).strip()

    eff_summary = (payment_status_summary or "").strip()
    if not eff_summary:
        eff_summary = (
            f"Pagamento {verified_gw} VERIFICATO/PAGATO"
            if is_paid
            else ("Link di pagamento inviato (non ancora pagato)" if payment_url else "Nessun link di pagamento generato")
        )
    tpl = (quote_note_template if is_quote else reservation_note_template).strip()
    if not tpl:
        tpl = PRESET_QUOTE_CLEAN if is_quote else PRESET_CLEAN_2_LINES

    note_text = build_pms_reservation_note(
        doc,
        payment_status_summary=eff_summary,
        template=tpl,
        gateway_name=verified_gw,
        extra_data={"verification_record": v_rec, "card_circuit": card_circuit} if v_rec else None,
    )
    opt_exp_date: Optional[date] = None
    opt_exp_time: Optional[str] = None
    if is_quote and doc.validity and doc.validity.expiration_date:
        opt_exp_date = doc.validity.expiration_date
        if hasattr(doc.validity.expiration_time, "strftime"):
            opt_exp_time = doc.validity.expiration_time.strftime("%H:%M")
        elif doc.validity.expiration_time:
            opt_exp_time = str(doc.validity.expiration_time).strip() or None
        prefix = format_option_release_statement(
            opt_exp_date,
            opt_exp_time,
            template=option_release_note_template,
        )
        note_text = f"{prefix}\n{note_text}".strip()

    has_verified_dep = bool(verified_amount and verified_amount > 0)
    resolved_deposit_amount: Optional[float] = None
    if not is_quote:
        if manual_deposit > 0:
            resolved_deposit_amount = manual_deposit
        elif not has_verified_dep and doc_caparra > 0:
            resolved_deposit_amount = doc_caparra

    return PmsReservationRequest(
        document_id=doc.id,
        document_hash=doc.hash_id,
        source_quote_hash=doc.source_quote_hash,
        first_name=doc.guest_name.first_name.strip(),
        last_name=doc.guest_name.last_name.strip(),
        email=(doc.guest_name.email or "").strip(),
        phone=(doc.guest_name.phone or "").strip(),
        check_in=eff_check_in,
        check_out=eff_check_out,
        rooms=tuple(room_items),
        rate_plan_name=rp_name or "Tariffa Flessibile",
        reservation_note=note_text,
        disable_auto_messages=True,
        is_optioned=is_quote,
        option_expiration_date=opt_exp_date,
        option_expiration_time=opt_exp_time,
        register_deposit=(not is_quote) and bool(manual_deposit > 0 or has_verified_dep),
        deposit_amount=resolved_deposit_amount,
        existing_pms_code=existing_pms_code,
        convert_existing_option=bool(convert_existing_option and existing_pms_code),
        payment_card_circuit=card_circuit,
        payment_verified_amount=verified_amount,
        payment_link_url=payment_url,
        payment_verified_at=verified_at,
        payment_gateway_name=verified_gw,
        is_group=bool(is_group),
        group_name=(
            f"{doc.guest_name.last_name.strip()} {doc.guest_name.first_name.strip()}".strip()
            if is_group
            else None
        ),
        bill_charges=eff_bill_charges,
        meetings=tuple(meeting_items),
        company_name=(str(company_name).strip() if company_name else None),
        market_segment_id=(str(market_segment_id).strip() if market_segment_id else None),
        allow_meeting_overbooking=bool(allow_meeting_overbooking),
        attach_to_existing_reservation=bool(attach_to_existing_reservation and existing_pms_code),
    )


def extract_pms_numeric_code(notes: Optional[str]) -> Optional[str]:
    """Estrae il codice numerico prenotazione TeamSystem PMS dalle note salvate (`extract_pms_numeric_code`).

    Args:
        notes (Optional[str]): Testo `pms_insertion_notes` salvato sul documento.

    Returns:
        Optional[str]: Codice numerico prenotazione (es. `'123456'`) oppure `None`.
    """
    raw = str(notes or "").strip()
    if not raw:
        return None
    for pat in (
        r"codice\s*(?:prenotazione|pms)?\s*[:#]?\s*(\d{4,12})",
        r"pms\s*[:#]\s*(\d{4,12})",
        r"#(\d{4,12})\b",
        r"\b(\d{5,12})\b",
    ):
        m = re.search(pat, raw, flags=re.IGNORECASE)
        if m:
            return m.group(1)
    return None

