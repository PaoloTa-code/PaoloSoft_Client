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
    PmsInsertionResult,
    PmsOptionExpirationBatchResult,
    PmsOptionExpirationItemResult,
    PmsPaymentMethod,
    PmsProgressCallback,
    PmsReservationRequest,
    PmsRoomReservationItem,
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


def build_pms_bill_charges_from_document(doc: Document) -> tuple[PmsBillChargeItem, ...]:
    """Costruisce gli addebiti POS (`PmsBillChargeItem`) associati a supplementi e sale meeting del documento (`build_pms_bill_charges_from_document`).

    Esclude le righe con `send_to_pms=False` e gli omaggi a `0,00 €` (`default_price <= 0`).
    Ogni addebito viene aggregato in una singola riga alla data di check-in (o data meeting per le sale)
    con quantità effettiva totale (`calculate_effective_pms_quantity`).

    Args:
        doc (Document): Entità di dominio preventivo o conferma.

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
    from features.quotes.domain.money import (
        allocate_proportional_cents,
        from_cents,
        to_cents,
    )

    raw_totals = [round_currency(r.calculate_total(doc.stay_period)) for r in doc.rooms]
    if not raw_totals:
        return []

    subtotal_cents = to_cents(doc.subtotal)
    if subtotal_cents <= 0:
        return raw_totals

    discount_savings_cents = to_cents(doc.discount.calculate_savings(doc.subtotal))
    if doc.discount.kind == DiscountType.NONE or discount_savings_cents <= 0:
        return raw_totals

    raw_cents = [to_cents(v) for v in raw_totals]
    rooms_sum_cents = sum(raw_cents)
    if rooms_sum_cents <= 0:
        return raw_totals

    if has_pms_bill_charges is None:
        has_pms_bill_charges = bool(build_pms_bill_charges_from_document(doc))

    if has_pms_bill_charges:
        target_discount_cents = min(rooms_sum_cents, discount_savings_cents)
    else:
        extras_cents = max(0, subtotal_cents - rooms_sum_cents)
        target_discount_cents = allocate_proportional_cents(
            discount_savings_cents, [rooms_sum_cents, extras_cents]
        )[0]

    per_room_discounts = allocate_proportional_cents(
        min(rooms_sum_cents, target_discount_cents), raw_cents
    )
    return [
        from_cents(max(0, raw_c - disc_c))
        for raw_c, disc_c in zip(raw_cents, per_room_discounts)
    ]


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
    if not doc.rooms:
        return "Il documento non contiene alcuna camera da inserire nel PMS."
    return None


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

    rp_name = doc.rate_plan.name if doc.rate_plan and doc.rate_plan.name else ""
    if doc.rate_plan and doc.rate_plan.rate_plan_id and doc.rate_plan.rate_plan_id in rp_map:
        rp_obj = rp_map[doc.rate_plan.rate_plan_id]
        rp_it = rp_obj.get_localized("name", "IT") if hasattr(rp_obj, "get_localized") else ""
        if rp_it:
            rp_name = rp_it

    eff_bill_charges = (
        tuple(bill_charges)
        if bill_charges is not None
        else build_pms_bill_charges_from_document(doc)
    )
    net_prices = compute_net_room_prices(
        doc,
        has_pms_bill_charges=bool(eff_bill_charges),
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
            )
        )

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
        check_in=doc.stay_period.check_in,
        check_out=doc.stay_period.check_out,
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

