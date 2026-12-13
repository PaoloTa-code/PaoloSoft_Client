"""Modulo `features/quotes/domain/pms_note_builder.py` dedicato a PMS TeamSystem nota costruttore (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Callable, ClassVar, Optional

from features.quotes.domain.document import Document
from features.quotes.domain.enums import DocumentKind


# Preset template constants
PRESET_QUOTE_CLEAN = "{confirmation_code}: {guest_notes}"

PRESET_CLEAN_2_LINES = "{confirmation_code}: {guest_notes}\n{payment_summary}"

PRESET_EXECUTIVE_3_LINES = (
    "{confirmation_code} | {quote_code} | Operatore: {operator}\n"
    "Note: {guest_notes}\n"
    "{payment_summary} (Totale: {grand_total})"
)

PRESET_FINANCIAL_FOCUS = (
    "{confirmation_code} - {guest_notes}\n"
    "Pagamento: {payment_status} | Caparra: {caparra} | Saldo: {balance} | Totale: {grand_total}"
)

PRESET_RECEPTION_FULL = (
    "{confirmation_code} | {party_composition} | Lingua: {guest_language}\n"
    "Richieste Ospite: {guest_notes}\n"
    "{payment_summary}"
)


@dataclass
class PmsNoteContext:
    """Classe `PmsNoteContext` che rappresenta e gestisce PMS TeamSystem nota contesto (del modulo Preventivi e Conferme).

    Attributes:
        hash_id (str): Identificativo univoco relativo a codice hash (`hash_id`).
        source_quote_hash (str): Codice hash del preventivo originario da cui deriva la conferma.
        confirmation_code (str): Stringa o testo per conferma codice (`confirmation_code`).
        quote_code (str): Stringa o testo per preventivo codice (`quote_code`).
        guest_notes (str): Parametro relativo a ospite note (`guest_notes`).
        guest_name (str): Stringa o testo per ospite nome (`guest_name`).
        guest_first_name (str): Stringa o testo per ospite primo nome (`guest_first_name`).
        guest_last_name (str): Stringa o testo per ospite ultimo nome (`guest_last_name`).
        guest_email (str): Parametro relativo a ospite email (`guest_email`).
        guest_phone (str): Parametro relativo a ospite telefono (`guest_phone`).
        guest_language (str): Parametro relativo a ospite lingua (`guest_language`).
        operator (str): Parametro relativo a operatore (`operator`).
    """

    hash_id: str = ""
    source_quote_hash: str = ""
    confirmation_code: str = ""
    quote_code: str = ""
    guest_notes: str = ""
    guest_name: str = ""
    guest_first_name: str = ""
    guest_last_name: str = ""
    guest_email: str = ""
    guest_phone: str = ""
    guest_language: str = "IT"
    operator: str = ""
    gateway_name: str = ""
    card_circuit: str = ""
    payment_status: str = ""
    payment_text: str = ""
    payment_link: str = ""
    payment_verified_at: str = ""
    payment_verified_amount: str = ""
    caparra: str = ""
    balance: str = ""
    grand_total: str = ""
    deposit_info: str = ""
    payment_summary: str = ""
    stay_dates: str = ""
    check_in: str = ""
    check_out: str = ""
    nights: str = "0"
    party_composition: str = ""
    rooms_summary: str = ""
    meetings_summary: str = ""
    rate_plan: str = ""
    board_basis: str = ""
    extra_data: dict[str, Any] = field(default_factory=dict)

    @property
    def teya_status(self) -> str:
        """Esegue l'operazione di Teya Business stato (`teya_status`) di `PmsNoteContext`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.payment_status

    @property
    def gateway_status(self) -> str:
        """Esegue l'operazione di gateway di pagamento stato (`gateway_status`) di `PmsNoteContext`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.payment_status

    @classmethod
    def from_document(
        cls,
        doc: Document,
        payment_status_summary: str = "",
        operator_name: str = "",
        gateway_name: str = "",
        teya_status_summary: str = "",
        payment_status: str = "",
        extra_data: Optional[dict[str, Any]] = None,
    ) -> PmsNoteContext:
        """Esegue l'operazione di da documento (`from_document`) di `PmsNoteContext`.

        Args:
            doc (Document): Istanza del documento o del modello ORM associato.
            payment_status_summary (str): Parametro relativo a pagamento stato riepilogo (`payment_status_summary`).
            operator_name (str): Stringa o testo per operatore nome (`operator_name`).
            gateway_name (str): Stringa o testo per gateway di pagamento nome (`gateway_name`).
            teya_status_summary (str): Parametro relativo a Teya Business stato riepilogo (`teya_status_summary`).
            payment_status (str): Parametro relativo a pagamento stato (`payment_status`).
            extra_data (Optional[dict[str, Any]]): Parametro relativo a aggiuntivo dati (`extra_data`).

        Returns:
            PmsNoteContext: Istanza di `PmsNoteContext` risultante dall'esecuzione.
        """
        hash_id = (doc.hash_id or "").strip()
        quote_hash = (doc.source_quote_hash or "").strip()

        ref_parts: list[str] = []
        if hash_id:
            if doc.kind == DocumentKind.QUOTATION:
                ref_parts.append(f"Rif. Preventivo #{hash_id}")
            else:
                ref_parts.append(f"Rif. Conferma #{hash_id}")
        if quote_hash:
            ref_parts.append(f"da Prev. #{quote_hash}")
        conf_code = " | ".join(ref_parts)
        q_code = f"da Prev. #{quote_hash}" if quote_hash else ""

        # Normalize guest notes to a single clean string without line breaks
        raw_notes = (doc.guest_notes or "").strip()
        clean_notes = " - ".join(
            line.strip() for line in raw_notes.splitlines() if line.strip()
        )

        first_name = (doc.guest_name.first_name or "").strip()
        last_name = (doc.guest_name.last_name or "").strip()
        full_name = f"{last_name} {first_name}".strip()

        caparra_str = f"€ {doc.caparra_amount:.2f}" if (doc.caparra_amount and doc.caparra_amount > 0) else ""
        balance_str = f"€ {doc.balance_due:.2f}" if (doc.balance_due and doc.balance_due > 0) else ""
        grand_total_str = f"€ {doc.grand_total:.2f}"

        deposit_parts: list[str] = []
        if caparra_str:
            deposit_parts.append(f"Caparra Confirmatoria: {caparra_str}")
        if balance_str:
            deposit_parts.append(f"Saldo all'arrivo: {balance_str}")
        deposit_info = " | ".join(deposit_parts)

        # Extract payment instructions from the Confirmation document
        raw_payment_text = ""
        if hasattr(doc, "payment_terms") and doc.payment_terms:
            raw_payment_text = (getattr(doc.payment_terms, "instructions", "") or "").strip()

        # Clean payment text into a single coherent line without hard line breaks
        clean_payment_text = " - ".join(
            line.strip() for line in raw_payment_text.splitlines() if line.strip()
        )

        # Resolve payment verification details from extra_data or persistent store
        ver_rec: Optional[dict[str, Any]] = None
        if extra_data and isinstance(extra_data.get("verification_record"), dict):
            ver_rec = extra_data.get("verification_record")
        if ver_rec is None:
            try:
                from services.contracts.payments import get_payment_verification

                ver_rec = get_payment_verification(
                    document_hash=hash_id or quote_hash,
                    payment_url=doc.payment_link_url,
                )
                if not ver_rec and quote_hash:
                    ver_rec = get_payment_verification(document_hash=quote_hash)
            except Exception:
                ver_rec = None

        ver_status_raw = ver_rec.get("status") if ver_rec else None
        is_verified_paid = bool(
            ver_rec
            and (
                str(ver_status_raw) == "PAID"
                or getattr(ver_status_raw, "value", "") == "PAID"
            )
        )

        # Resolve credit card circuit from extra_data or verification record
        resolved_circuit = ""
        if extra_data and "card_circuit" in extra_data:
            resolved_circuit = str(extra_data["card_circuit"] or "").strip()
        if not resolved_circuit and ver_rec:
            resolved_circuit = str(ver_rec.get("card_circuit") or "").strip()

        gw_label = gateway_name.strip()
        if ver_rec:
            ver_gw = str(ver_rec.get("gateway_name") or "").strip()
            if ver_gw and (not gw_label or gw_label.lower() == "online"):
                gw_label = ver_gw

        verified_at_str = str(ver_rec.get("verified_at_str") or "").strip() if ver_rec else ""
        verified_amt_val = None
        if is_verified_paid and ver_rec:
            verified_amt_val = ver_rec.get("paid_amount") or (
                doc.caparra_amount
                if doc.caparra_amount and doc.caparra_amount > 0
                else doc.payment_link_amount
            )
        verified_amt_str = (
            f"€ {float(verified_amt_val):.2f}"
            if verified_amt_val and float(verified_amt_val) > 0
            else ""
        )

        verified_line = ""
        if is_verified_paid:
            gw_part = f" tramite {gw_label}" if gw_label else ""
            amt_part = f" ({verified_amt_str})" if verified_amt_str else ""
            circuit_part = f" - Circuito: {resolved_circuit}" if resolved_circuit else ""
            ver_dt_part = f" (Verificato il {verified_at_str})" if verified_at_str else ""
            verified_line = (
                f"Pagamento Online Verificato{gw_part}{amt_part}{circuit_part}{ver_dt_part}"
            )

        # Payment summary:
        # Priority 1 (Confirmations): Verified gateway payment line when PAID
        # Priority 2 (Confirmations): Official Confirmation 'Payment Text' (snapshot_payment_instructions)
        # Priority 3: Fallback to live / resolved gateway status or link URL
        clean_status = (payment_status or payment_status_summary or teya_status_summary or "").strip()
        gw_pfx = f" ({gw_label})" if gw_label else ""

        pay_main = ""
        if verified_line:
            pay_main = verified_line
            clean_status = verified_line
        elif doc.kind == DocumentKind.CONFIRMATION and clean_payment_text:
            pay_main = clean_payment_text
        elif clean_status:
            if clean_status.lower().startswith("stato") or clean_status.lower().startswith("link"):
                pay_main = clean_status
            else:
                pay_main = f"Stato Pagamento{gw_pfx}: {clean_status}"
        elif doc.payment_link_url:
            amt_txt = f" (€ {doc.payment_link_amount:.2f})" if doc.payment_link_amount else ""
            pay_main = f"Link Pagamento{gw_pfx} generato{amt_txt}: {doc.payment_link_url}"

        pay_parts: list[str] = []
        if pay_main:
            pay_parts.append(pay_main)
        if deposit_info:
            pay_parts.append(deposit_info)
        payment_summary = " | ".join(pay_parts)

        # Stay dates & party
        cin = doc.stay_period.check_in.strftime("%d/%m/%Y")
        cout = doc.stay_period.check_out.strftime("%d/%m/%Y")
        stay_dates = f"{cin} - {cout}"

        party = doc.effective_party_composition
        party_parts = [f"{party.adults} Adulti" if party.adults != 1 else "1 Adulto"]
        if party.children > 0:
            party_parts.append(f"{party.children} Bambini" if party.children != 1 else "1 Bambino")
        if party.infants > 0:
            party_parts.append(f"{party.infants} Infanti" if party.infants != 1 else "1 Infante")
        party_comp = ", ".join(party_parts)

        # Rooms & rate plan
        room_descs = []
        for r in doc.rooms:
            qty_pfx = f"{r.quantity}x " if r.quantity > 1 else ""
            board_sfx = f" ({r.snapshot_board_name})" if r.snapshot_board_name else ""
            room_descs.append(f"{qty_pfx}{r.snapshot_room_name}{board_sfx}")
        rooms_summary = ", ".join(room_descs)

        meeting_descs = []
        for m in getattr(doc, "meetings", None) or []:
            m_name = (m.snapshot_meeting_room_name or "Sala Meeting").strip()
            s_t, e_t = m.effective_time_range
            date_lbl = ""
            if m.meeting_date:
                end_d = m.effective_end_date or m.meeting_date
                if end_d > m.meeting_date:
                    date_lbl = f" {m.meeting_date.strftime('%d/%m')}-{end_d.strftime('%d/%m')}"
                else:
                    date_lbl = f" {m.meeting_date.strftime('%d/%m/%Y')}"
            lay_lbl = f", {m.layout}" if m.layout else ""
            pax_lbl = f" ({m.max_occupancy} pax)" if m.max_occupancy else ""
            meeting_descs.append(f"{m_name}{date_lbl} {s_t}-{e_t}{lay_lbl}{pax_lbl}")
        meetings_summary = ", ".join(meeting_descs)

        rate_plan = doc.rate_plan.name if doc.rate_plan and doc.rate_plan.name else ""
        board_basis = doc.rooms[0].snapshot_board_name if doc.rooms and doc.rooms[0].snapshot_board_name else ""

        lang_code = (
            doc.language.code
            if hasattr(doc.language, "code")
            else str(doc.language or "IT").strip().upper()
        )

        return cls(
            hash_id=hash_id,
            source_quote_hash=quote_hash,
            confirmation_code=conf_code,
            quote_code=q_code,
            guest_notes=clean_notes,
            guest_name=full_name,
            guest_first_name=first_name,
            guest_last_name=last_name,
            guest_email=(doc.guest_name.email or "").strip(),
            guest_phone=(doc.guest_name.phone or "").strip(),
            guest_language=lang_code,
            operator=operator_name.strip(),
            gateway_name=gw_label,
            card_circuit=resolved_circuit,
            payment_status=clean_status,
            payment_text=clean_payment_text,
            payment_link=doc.payment_link_url or "",
            payment_verified_at=verified_at_str,
            payment_verified_amount=verified_amt_str,
            caparra=caparra_str,
            balance=balance_str,
            grand_total=grand_total_str,
            deposit_info=deposit_info,
            payment_summary=payment_summary,
            stay_dates=stay_dates,
            check_in=cin,
            check_out=cout,
            nights=str(doc.stay_period.nights),
            party_composition=party_comp,
            rooms_summary=rooms_summary,
            meetings_summary=meetings_summary,
            rate_plan=rate_plan,
            board_basis=board_basis,
            extra_data=extra_data or {},
        )

    @classmethod
    def sample_preview(cls, gateway_name: str = "") -> PmsNoteContext:
        """Esegue l'operazione di campione anteprima (`sample_preview`) di `PmsNoteContext`.

        Args:
            gateway_name (str): Stringa o testo per gateway di pagamento nome (`gateway_name`).

        Returns:
            PmsNoteContext: Istanza di `PmsNoteContext` risultante dall'esecuzione.
        """
        gw_label = gateway_name.strip() or "Teya"
        verified_at = "15/12/2026 alle 15:30"
        verified_line = (
            f"Pagamento Online Verificato tramite {gw_label} (€ 150.00)"
            f" - Circuito: Mastercard (Verificato il {verified_at})"
        )
        return cls(
            hash_id="C2026-0042",
            source_quote_hash="Q2026-0042",
            confirmation_code="Rif. Conferma #C2026-0042 | da Prev. #Q2026-0042",
            quote_code="da Prev. #Q2026-0042",
            guest_notes="Camera silenziosa piano alto, arrivo previsto ore 20:30",
            guest_name="Ferretti Giulia",
            guest_first_name="Giulia",
            guest_last_name="Ferretti",
            guest_email="giulia.ferretti@example.com",
            guest_phone="+39 347 5556677",
            guest_language="IT",
            operator="Mario R.",
            gateway_name=gw_label,
            card_circuit="Mastercard",
            payment_status=verified_line,
            payment_text="Il pagamento è stato completato tramite Link Sicuro (Verificato il 15/12/2026 alle 15:30)",
            payment_link="https://pay.gateway.com/sample-link",
            payment_verified_at=verified_at,
            payment_verified_amount="€ 150.00",
            caparra="€ 150.00",
            balance="€ 300.00",
            grand_total="€ 450.00",
            deposit_info="Caparra Confirmatoria: € 150.00 | Saldo all'arrivo: € 300.00",
            payment_summary=f"{verified_line} | Caparra Confirmatoria: € 150.00 | Saldo all'arrivo: € 300.00",
            stay_dates="15/12/2026 - 18/12/2026",
            check_in="15/12/2026",
            check_out="18/12/2026",
            nights="3",
            party_composition="2 Adulti, 1 Bambino",
            rooms_summary="1x Deluxe (Bed and Breakfast)",
            meetings_summary="Sala Julia 16/12/2026 09:00-18:00, a Platea (30 pax)",
            rate_plan="Non Rimborsabile (NRF)",
            board_basis="Bed and Breakfast (B&B)",
        )

    @classmethod
    def sample_quote_preview(cls, gateway_name: str = "") -> PmsNoteContext:
        """Esegue l'operazione di campione preventivo anteprima (`sample_quote_preview`) di `PmsNoteContext`.

        Args:
            gateway_name (str): Stringa o testo per gateway di pagamento nome (`gateway_name`).

        Returns:
            PmsNoteContext: Istanza di `PmsNoteContext` risultante dall'esecuzione.
        """
        gw_label = gateway_name.strip() or "Teya"
        return cls(
            hash_id="Q2026-0042",
            source_quote_hash="",
            confirmation_code="Rif. Preventivo #Q2026-0042",
            quote_code="",
            guest_notes="Camera silenziosa piano alto, culla",
            guest_name="Ferretti Giulia",
            guest_first_name="Giulia",
            guest_last_name="Ferretti",
            guest_email="giulia.ferretti@example.com",
            guest_phone="+39 347 5556677",
            guest_language="IT",
            operator="Mario R.",
            gateway_name=gw_label,
            card_circuit="",
            payment_status="",
            payment_text="",
            payment_link="https://pay.gateway.com/sample-link",
            payment_verified_at="",
            payment_verified_amount="",
            caparra="",
            balance="",
            grand_total="€ 450.00",
            deposit_info="",
            payment_summary="",
            stay_dates="15/12/2026 - 18/12/2026",
            check_in="15/12/2026",
            check_out="18/12/2026",
            nights="3",
            party_composition="2 Adulti, 1 Bambino",
            rooms_summary="1x Deluxe (Bed and Breakfast)",
            meetings_summary="Sala Julia 16/12/2026 09:00-18:00, a Platea (30 pax)",
            rate_plan="Tariffa Flessibile",
            board_basis="Bed and Breakfast (B&B)",
        )


PlaceholderResolver = Callable[[PmsNoteContext], str]


class PmsNoteTemplateEngine:
    """Classe `PmsNoteTemplateEngine` che rappresenta e gestisce PMS TeamSystem nota modello (template) motore (del modulo Preventivi e Conferme).

    Attributes:
        _registry (ClassVar[dict[str, tuple[PlaceholderResolver, str]]]): Parametro relativo a registro (`_registry`).
    """

    _registry: ClassVar[dict[str, tuple[PlaceholderResolver, str]]] = {}

    @classmethod
    def register_placeholder(
        cls,
        tag: str,
        resolver: PlaceholderResolver,
        description: str = "",
    ) -> None:
        """Avvia, configura o prepara placeholder (`register_placeholder`) di `PmsNoteTemplateEngine`.

        Args:
            tag (str): Parametro relativo a etichetta (`tag`).
            resolver (PlaceholderResolver): Parametro relativo a risolutore (`resolver`).
            description (str): Descrizione testuale completa.
        """
        cls._registry[tag.strip().lower()] = (resolver, description)

    @classmethod
    def get_registered_placeholders(cls) -> list[tuple[str, str]]:
        """Recupera e restituisce registrato placeholders (`get_registered_placeholders`) di `PmsNoteTemplateEngine`.

        Returns:
            list[tuple[str, str]]: Collezione degli elementi estratti o elaborati.
        """
        cls._ensure_defaults_registered()
        return [(f"{{{tag}}}", desc) for tag, (_, desc) in sorted(cls._registry.items())]

    @classmethod
    def _ensure_defaults_registered(cls) -> None:
        """Verifica e valida valori predefiniti registrato (`_ensure_defaults_registered`) di `PmsNoteTemplateEngine`.
        """
        if cls._registry:
            return

        cls.register_placeholder("hash_id", lambda c: c.hash_id, "Codice identificativo Conferma (es. C2026-0042)")
        cls.register_placeholder("source_quote_hash", lambda c: c.source_quote_hash, "Codice Preventivo di origine (es. Q2026-0042)")
        cls.register_placeholder("confirmation_code", lambda c: c.confirmation_code, "Etichetta formattata 'Rif. Conferma #...'")
        cls.register_placeholder("quote_code", lambda c: c.quote_code, "Etichetta formattata 'da Prev. #...'")
        cls.register_placeholder("guest_notes", lambda c: c.guest_notes, "Note e richieste speciali inserite dall'ospite")
        cls.register_placeholder("guest_name", lambda c: c.guest_name, "Nome completo dell'ospite (Cognome Nome)")
        cls.register_placeholder("guest_first_name", lambda c: c.guest_first_name, "Nome dell'ospite")
        cls.register_placeholder("guest_last_name", lambda c: c.guest_last_name, "Cognome dell'ospite")
        cls.register_placeholder("guest_email", lambda c: c.guest_email, "Email di contatto dell'ospite")
        cls.register_placeholder("guest_phone", lambda c: c.guest_phone, "Numero di telefono dell'ospite")
        cls.register_placeholder("guest_language", lambda c: c.guest_language, "Lingua del documento (IT, EN, DE, FR, ES)")
        cls.register_placeholder("operator", lambda c: c.operator, "Operatore che ha gestito il documento")
        cls.register_placeholder("gateway_name", lambda c: c.gateway_name, "Nome del gateway di pagamento attivo (es. Teya, Stripe)")
        cls.register_placeholder("card_circuit", lambda c: c.card_circuit, "Circuito carta di credito (es. Mastercard, Visa, American Express)")
        cls.register_placeholder("payment_circuit", lambda c: c.card_circuit, "Circuito carta di credito (alias di card_circuit)")
        cls.register_placeholder("payment_status", lambda c: c.payment_status, "Stato pagamento del gateway (Approvato, In attesa, ecc.)")
        cls.register_placeholder("payment_text", lambda c: c.payment_text, "Testo del pagamento dal generatore di documenti")
        cls.register_placeholder("gateway_status", lambda c: c.gateway_status, "Stato pagamento (alias di payment_status)")
        cls.register_placeholder("teya_status", lambda c: c.teya_status, "Stato pagamento (alias legacy)")
        cls.register_placeholder("payment_link", lambda c: c.payment_link, "URL del link di pagamento online")
        cls.register_placeholder("payment_verified_at", lambda c: c.payment_verified_at, "Data e ora verifica pagamento online")
        cls.register_placeholder("payment_verified_amount", lambda c: c.payment_verified_amount, "Importo pagamento verificato")
        cls.register_placeholder("caparra", lambda c: c.caparra, "Importo caparra confirmatoria (es. € 150.00)")
        cls.register_placeholder("balance", lambda c: c.balance, "Saldo all'arrivo (es. € 300.00)")
        cls.register_placeholder("grand_total", lambda c: c.grand_total, "Totale complessivo della conferma (es. € 450.00)")
        cls.register_placeholder("deposit_info", lambda c: c.deposit_info, "Caparra confirmatoria e saldo all'arrivo")
        cls.register_placeholder("payment_summary", lambda c: c.payment_summary, "Riepilogo pagamento completo (Stato Gateway + Caparra/Saldo)")
        cls.register_placeholder("stay_dates", lambda c: c.stay_dates, "Intervallo date soggiorno (gg/mm/aaaa - gg/mm/aaaa)")
        cls.register_placeholder("check_in", lambda c: c.check_in, "Data arrivo (gg/mm/aaaa)")
        cls.register_placeholder("check_out", lambda c: c.check_out, "Data partenza (gg/mm/aaaa)")
        cls.register_placeholder("nights", lambda c: c.nights, "Numero notti soggiorno")
        cls.register_placeholder("party_composition", lambda c: c.party_composition, "Composizione ospiti (Adulti, Bambini, Infanti)")
        cls.register_placeholder("rooms_summary", lambda c: c.rooms_summary, "Riepilogo tipologia camere e trattamento")
        cls.register_placeholder("meetings_summary", lambda c: c.meetings_summary, "Riepilogo sale meeting, orari e allestimento")
        cls.register_placeholder("rate_plan", lambda c: c.rate_plan, "Piano tariffario")
        cls.register_placeholder("board_basis", lambda c: c.board_basis, "Trattamento (es. Camera e Colazione)")

    @classmethod
    def render(
        cls,
        template: str,
        context: PmsNoteContext,
        max_length: int = 1000,
    ) -> str:
        """Esegue l'operazione di rendering (`render`) di `PmsNoteTemplateEngine`.

        Args:
            template (str): Parametro relativo a modello (template) (`template`).
            context (PmsNoteContext): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            max_length (int): Parametro relativo a massimo length (`max_length`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        cls._ensure_defaults_registered()

        clean_tpl = (template or "").strip()
        if not clean_tpl:
            clean_tpl = PRESET_CLEAN_2_LINES

        lines = clean_tpl.splitlines()
        rendered_lines: list[str] = []

        placeholders_re = re.compile(r"\{([a-zA-Z0-9_]+)\}")

        for line in lines:
            line_str = line

            # Find all {placeholder} patterns and replace in a single pass
            # to prevent cascading injection if a value contains `{tag}`.
            had_any_placeholder = False
            substantive_values_count = 0

            def _replace_tag(match: re.Match[str]) -> str:
                """Esegue l'operazione di sostituzione etichetta (`_replace_tag`) di `PmsNoteTemplateEngine`.

                Args:
                    match (re.Match[str]): Parametro relativo a corrispondenza (`match`).

                Returns:
                    str: Stringa formattata o percorso risultante dall'elaborazione.
                """
                nonlocal had_any_placeholder, substantive_values_count
                had_any_placeholder = True
                key = match.group(1).strip().lower()
                val = ""
                if key in cls._registry:
                    resolver, _ = cls._registry[key]
                    try:
                        val = (resolver(context) or "").strip()
                    except Exception:
                        val = ""
                elif hasattr(context, key):
                    raw = getattr(context, key, "")
                    val = str(raw).strip() if raw is not None else ""
                elif key in context.extra_data:
                    val = str(context.extra_data[key]).strip()

                if val:
                    substantive_values_count += 1
                return val

            line_str = placeholders_re.sub(_replace_tag, line_str)

            # Clean up line formatting and dangling separators
            cleaned = cls._clean_line_separators(line_str)

            # If the template line had placeholders but none had substantive values, drop the line
            if had_any_placeholder and substantive_values_count == 0:
                continue

            if cleaned:
                rendered_lines.append(cleaned)

        result = "\n".join(rendered_lines).strip()
        # Defensive length protection for PMS textareas
        if max_length and len(result) > max_length:
            result = result[: max_length - 3] + "..."
        return result

    @classmethod
    def _clean_line_separators(cls, line: str) -> str:
        """Normalizza e trasforma riga separators (`_clean_line_separators`) di `PmsNoteTemplateEngine`.

        Args:
            line (str): Parametro relativo a riga (`line`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        s = line.strip()
        if not s:
            return ""

        # Normalize redundant inner separators: ' |  | ' -> ' | '
        s = re.sub(r"(\s*\|\s*){2,}", " | ", s)
        s = re.sub(r"(\s*-\s*){2,}", " - ", s)
        s = re.sub(r"(\s*:\s*){2,}", ": ", s)
        # Clean ' : ' where label prefix was empty
        s = re.sub(r"^\s*[:\|\-–—]\s*", "", s)
        # Clean trailing separators: ': ', ' |', ' -'
        s = re.sub(r"\s*[:\|\-–—]\s*$", "", s)
        # Clean empty brackets like '()' or '[]'
        s = re.sub(r"\(\s*\)", "", s)
        s = re.sub(r"\[\s*\]", "", s)
        return s.strip()
