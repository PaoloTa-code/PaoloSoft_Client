"""Modulo `services/contracts/pms.py` dedicato a PMS TeamSystem (dell'applicazione PaoloSoft)."""
from __future__ import annotations
from core.exceptions import (
    PmsDepositExecutionError,
    PmsDepositUnsupportedError,
    PmsHousekeepingUnsupportedError,
    PmsProviderNotConfiguredError,
    PmsReservationValidationError,
)

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Callable, Optional, Protocol

_TWO_PLACES = Decimal("0.01")


def round_currency(value: float | Decimal | int) -> float:
    """Esegue l'operazione di arrotondamento valuta (`round_currency`) (dell'applicazione PaoloSoft).

    Args:
        value (float | Decimal | int): Valore da assegnare, convertire o validare.

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        return float(dec.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError, TypeError):
        return round(float(value or 0.0), 2)


PmsProgressCallback = Callable[[int, int, str], None]

PMS_RESERVATION_STATUSES: tuple[str, ...] = (
    "Cancellata",
    "Opzionata",
    "No Show",
    "Confermata",
)


DEFAULT_OPTION_RELEASE_NOTE_TEMPLATE: str = (
    "Opzionata fino alle {expiration_time} del {expiration_date} "
    "(rilascio il {expiration_date} alle {expiration_time})."
)
_OPTION_RELEASE_NOTE_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*(expiration_date|expiration_time)\s*\}\}|\{\s*(expiration_date|expiration_time)\s*\}"
)


def format_option_release_statement(
    expiration_date: Optional[date],
    expiration_time: Optional[str] = None,
    template: Optional[str] = None,
) -> str:
    """Formatta e genera l'output per opzione rilascio dicitura / istruzione (`format_option_release_statement`) (dell'applicazione PaoloSoft).

    Args:
        expiration_date (Optional[date]): Data di scadenza dell'opzione o dell'offerta.
        expiration_time (Optional[str]): Orario di scadenza dell'opzione nel formato `HH:MM`.
        template (Optional[str]): Modello testuale personalizzato configurato nelle impostazioni PMS
            con segnaposto `{expiration_date}` e `{expiration_time}`.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if expiration_date is None:
        return ""
    date_str = expiration_date.strftime("%d/%m/%Y")
    clean_time = (expiration_time or "").strip()
    if clean_time:
        m = re.match(r"^(\d{1,2}):(\d{1,2})(?::\d{1,2})?$", clean_time)
        if m:
            hh, mm = int(m.group(1)), int(m.group(2))
            if 0 <= hh <= 23 and 0 <= mm <= 59:
                clean_time = f"{hh:02d}:{mm:02d}"
    custom_tpl = (template or "").strip()
    if custom_tpl:
        values = {
            "expiration_date": date_str,
            "expiration_time": clean_time or "23:59",
        }
        return _OPTION_RELEASE_NOTE_PLACEHOLDER_RE.sub(
            lambda match: values.get(match.group(1) or match.group(2) or "", match.group(0)),
            custom_tpl,
        ).strip()
    if clean_time:
        return f"Opzionata fino alle {clean_time} del {date_str} (rilascio il {date_str} alle {clean_time})."
    return f"Opzionata fino al {date_str} (rilascio il {date_str} alle 23:59)."


def apply_option_release_statement_to_note(
    note_text: str,
    is_optioned: bool,
    expiration_date: Optional[date],
    expiration_time: Optional[str] = None,
    template: Optional[str] = None,
) -> str:
    """Esegue la procedura di opzione rilascio dicitura / istruzione a nota (`apply_option_release_statement_to_note`) (dell'applicazione PaoloSoft).

    Args:
        note_text (str): Stringa o testo per nota testo (`note_text`).
        is_optioned (bool): Flag booleano di controllo per verifica opzionata (`is_optioned`).
        expiration_date (Optional[date]): Data di scadenza dell'opzione o dell'offerta.
        expiration_time (Optional[str]): Orario di scadenza dell'opzione nel formato `HH:MM`.
        template (Optional[str]): Modello testuale personalizzato opzionale per la riga di rilascio opzione.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    custom_prefix_re = None
    custom_tpl = (template or "").strip()
    if custom_tpl:
        first_tpl_line = custom_tpl.splitlines()[0].strip()
        static_prefix = _OPTION_RELEASE_NOTE_PLACEHOLDER_RE.split(first_tpl_line)[0].strip()
        if len(static_prefix) >= 4:
            custom_prefix_re = re.compile(rf"^\s*{re.escape(static_prefix)}", re.IGNORECASE)

    lines = [line for line in (note_text or "").splitlines()]
    filtered_lines = [
        line
        for line in lines
        if not re.match(
            r"^\s*(?:Opzionata fino\b|Rilascio opzione\b|Release on\b)",
            line.strip(),
            re.IGNORECASE,
        )
        and not (custom_prefix_re is not None and custom_prefix_re.match(line.strip()))
    ]
    clean_body = "\n".join(filtered_lines).strip()
    if not is_optioned or expiration_date is None:
        return clean_body
    statement = format_option_release_statement(expiration_date, expiration_time, template=template)
    if not statement:
        return clean_body
    return f"{statement}\n{clean_body}".strip()


@dataclass(frozen=True)
class PmsRoomReservationItem:
    """Classe `PmsRoomReservationItem` che rappresenta e gestisce PMS TeamSystem camera prenotazione elemento (dell'applicazione PaoloSoft).

    Attributes:
        room_name (str): Stringa o testo per camera nome (`room_name`).
        rate_plan_name (str): Stringa o testo per tariffa piano tariffario nome (`rate_plan_name`).
        board_basis_name (str): Stringa o testo per trattamento nome (`board_basis_name`).
        check_in (date): Data di arrivo (check-in) prevista per il soggiorno.
        check_out (date): Data di partenza (check-out) prevista per il soggiorno.
        adults (int): Parametro relativo a adulti (`adults`).
        children (int): Parametro relativo a bambini (`children`).
        infants (int): Parametro relativo a neonati (`infants`).
        quantity (int): Parametro relativo a quantità (`quantity`).
        list_total_price (float): Importo o valore economico per elenco totale prezzo (`list_total_price`).
        agreed_total_price (float): Importo o valore economico per agreed totale prezzo (`agreed_total_price`).
        room_type_id (Optional[int]): Identificativo univoco relativo a camera tipo (`room_type_id`).
    """

    room_name: str
    rate_plan_name: str
    board_basis_name: str
    check_in: date
    check_out: date
    adults: int
    children: int
    infants: int
    quantity: int
    list_total_price: float
    agreed_total_price: float
    room_type_id: Optional[int] = None
    room_name_it: str = ""
    room_name_en: str = ""
    stay_note: str = ""
    cleaning_note: str = ""
    meal_note: str = ""

    @property
    def per_unit_agreed_price(self) -> float:
        """Esegue l'operazione di per unitario agreed prezzo (`per_unit_agreed_price`) di `PmsRoomReservationItem`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        qty = max(1, self.quantity)
        return round_currency(self.agreed_total_price / qty)


@dataclass(frozen=True)
class PmsReservationRequest:
    """Schema Pydantic `PmsReservationRequest` per la validazione e serializzazione di PMS TeamSystem prenotazione richiesta (dell'applicazione PaoloSoft).

    Attributes:
        document_id (Optional[int]): Identificativo numerico univoco (PK) del documento nel database.
        document_hash (str): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
        source_quote_hash (Optional[str]): Codice hash del preventivo originario da cui deriva la conferma.
        first_name (str): Stringa o testo per primo nome (`first_name`).
        last_name (str): Stringa o testo per ultimo nome (`last_name`).
        email (str): Parametro relativo a email (`email`).
        phone (str): Parametro relativo a telefono (`phone`).
        check_in (date): Data di arrivo (check-in) prevista per il soggiorno.
        check_out (date): Data di partenza (check-out) prevista per il soggiorno.
        rooms (tuple[PmsRoomReservationItem, ...]): Parametro relativo a camere (`rooms`).
        rate_plan_name (str): Stringa o testo per tariffa piano tariffario nome (`rate_plan_name`).
        reservation_note (str): Stringa o testo per prenotazione nota (`reservation_note`).
        caparra_amount (Optional[float]): Importo caparra valorizzato sulla Conferma in Euro (anche senza verifica online Teya).
    """

    document_id: Optional[int]
    document_hash: str
    source_quote_hash: Optional[str]
    first_name: str
    last_name: str
    email: str
    phone: str
    check_in: date
    check_out: date
    rooms: tuple[PmsRoomReservationItem, ...]
    rate_plan_name: str
    reservation_note: str
    disable_auto_messages: bool = True
    is_optioned: bool = False
    option_expiration_date: Optional[date] = None
    option_expiration_time: Optional[str] = None
    register_deposit: bool = True
    existing_pms_code: Optional[str] = None
    convert_existing_option: bool = False
    payment_card_circuit: Optional[str] = None
    payment_verified_amount: Optional[float] = None
    payment_link_url: Optional[str] = None
    payment_verified_at: Optional[str] = None
    payment_gateway_name: Optional[str] = None
    auto_confirm_deposit: bool = False
    operator_confirmed_fiscal_emission: bool = False
    caparra_amount: Optional[float] = None

    @property
    def effective_deposit_amount(self) -> Optional[float]:
        """Restituisce l'importo caparra effettivo da registrare sul PMS (`effective_deposit_amount`).

        Preferisce l'importo del pagamento online verificato (`payment_verified_amount`) se valorizzato,
        altrimenti utilizza la caparra esplicita indicata sul documento (`caparra_amount`).

        Returns:
            Optional[float]: Importo positivo arrotondato in Euro oppure `None` se assente.
        """
        if self.payment_verified_amount is not None and float(self.payment_verified_amount) > 0:
            return round_currency(self.payment_verified_amount)
        if self.caparra_amount is not None and float(self.caparra_amount) > 0:
            return round_currency(self.caparra_amount)
        return None

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `PmsReservationRequest`.

        Raises:
            PmsReservationValidationError: Se si verifica una condizione di errore gestita da `PmsReservationValidationError`.
        """
        if not self.first_name.strip() or not self.last_name.strip():
            raise PmsReservationValidationError("Nome e Cognome dell'ospite sono obbligatori per l'inserimento nel PMS.")
        if not self.rooms:
            raise PmsReservationValidationError("Almeno una camera è richiesta per l'inserimento nel PMS.")
        if self.check_out <= self.check_in:
            raise PmsReservationValidationError("La data di partenza deve essere successiva alla data di arrivo.")

    @property
    def pms_customer_full_name(self) -> str:
        """Esegue l'operazione di PMS TeamSystem cliente completo nome (`pms_customer_full_name`) di `PmsReservationRequest`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return f"{self.last_name.strip()} {self.first_name.strip()}".strip()

    @property
    def total_agreed_rooms_amount(self) -> float:
        """Esegue l'operazione di totale agreed camere importo (`total_agreed_rooms_amount`) di `PmsReservationRequest`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round_currency(sum(r.agreed_total_price for r in self.rooms))


@dataclass(frozen=True)
class PmsInsertionResult:
    """Classe `PmsInsertionResult` che rappresenta e gestisce PMS TeamSystem inserimento risultato (dell'applicazione PaoloSoft).

    Attributes:
        success (bool): Parametro relativo a success (`success`).
        message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        pms_reference (Optional[str]): Parametro relativo a PMS TeamSystem riferimento (`pms_reference`).
        warnings (tuple[str, ...]): Parametro relativo a avvisi (`warnings`).
        steps_completed (tuple[str, ...]): Parametro relativo a passi completata (`steps_completed`).
        execution_time_sec (float): Parametro relativo a esecuzione orario secondi / sezione (`execution_time_sec`).
    """

    success: bool
    message: str
    pms_reference: Optional[str] = None
    warnings: tuple[str, ...] = ()
    steps_completed: tuple[str, ...] = ()
    execution_time_sec: float = 0.0


@dataclass(frozen=True)
class PmsOptionExpirationItemResult:
    """Classe `PmsOptionExpirationItemResult` che rappresenta e gestisce PMS TeamSystem opzione scadenza elemento risultato (dell'applicazione PaoloSoft).

    Attributes:
        pms_code (str): Codice identificativo della prenotazione assegnato da TeamSystem PMS.
        document_hash (str): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
        previous_status (str): Parametro relativo a precedente stato (`previous_status`).
        new_status (str): Parametro relativo a nuovo stato (`new_status`).
        success (bool): Parametro relativo a success (`success`).
        message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        document_id (Optional[int]): Identificativo numerico univoco (PK) del documento nel database.
        pms_reservation_id (Optional[str]): Identificativo univoco relativo a PMS TeamSystem prenotazione (`pms_reservation_id`).
        check_in (Optional[date | str]): Data di arrivo (check-in) prevista per il soggiorno.
        check_out (Optional[date | str]): Data di partenza (check-out) prevista per il soggiorno.
        expiration_date (Optional[date | str]): Data di scadenza dell'opzione o dell'offerta.
        expiration_time (Optional[str]): Orario di scadenza dell'opzione nel formato `HH:MM`.
    """

    pms_code: str = ""
    document_hash: str = ""
    previous_status: str = "Opzionata"
    new_status: str = "Cancellata"
    success: bool = True
    message: str = ""
    document_id: Optional[int] = None
    pms_reservation_id: Optional[str] = None
    check_in: Optional[date | str] = None
    check_out: Optional[date | str] = None
    expiration_date: Optional[date | str] = None
    expiration_time: Optional[str] = None


@dataclass(frozen=True)
class PmsOptionExpirationBatchResult:
    """Classe `PmsOptionExpirationBatchResult` che rappresenta e gestisce PMS TeamSystem opzione scadenza lotto risultato (dell'applicazione PaoloSoft).

    Attributes:
        success (bool): Parametro relativo a success (`success`).
        message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        checked_count (int): Valore numerico o indice per checked conteggio (`checked_count`).
        canceled_count (int): Valore numerico o indice per cancellato conteggio (`canceled_count`).
        skipped_count (int): Valore numerico o indice per omesso conteggio (`skipped_count`).
        failed_count (int): Valore numerico o indice per falliti conteggio (`failed_count`).
        items (tuple[PmsOptionExpirationItemResult, ...]): Parametro relativo a elementi (`items`).
        execution_time_sec (float): Parametro relativo a esecuzione orario secondi / sezione (`execution_time_sec`).
    """

    success: bool = True
    message: str = ""
    checked_count: int = 0
    canceled_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    items: tuple[PmsOptionExpirationItemResult, ...] = ()
    execution_time_sec: float = 0.0


@dataclass(frozen=True)
class RawHousekeepingSnapshot:
    """Classe `RawHousekeepingSnapshot` che rappresenta e gestisce grezzo Situazione Governante snapshot (dell'applicazione PaoloSoft).

    Attributes:
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
        hotel_name (str): Denominazione della struttura alberghiera.
        active_hotel_date (Optional[date]): Data o timestamp di riferimento per attivo hotel data (`active_hotel_date`).
        raw_reserved_resources (tuple[dict[str, Any], ...]): Parametro relativo a grezzo riservate risorse / camere (`raw_reserved_resources`).
        raw_cleaning_resources (tuple[dict[str, Any], ...]): Parametro relativo a grezzo pulizia risorse / camere (`raw_cleaning_resources`).
        raw_resource_types (tuple[dict[str, Any], ...]): Parametro relativo a grezzo risorsa / camera tipi (`raw_resource_types`).
        raw_planning_resources (tuple[dict[str, Any], ...]): Parametro relativo a grezzo Planning PMS risorse / camere (`raw_planning_resources`).
        source (str): Parametro relativo a sorgente (`source`).
        execution_time_sec (float): Parametro relativo a esecuzione orario secondi / sezione (`execution_time_sec`).
        error_message (Optional[str]): Parametro relativo a errore messaggio (`error_message`).
    """

    query_date: date
    hotel_name: str = ""
    active_hotel_date: Optional[date] = None
    raw_reserved_resources: tuple[dict[str, Any], ...] = ()
    raw_cleaning_resources: tuple[dict[str, Any], ...] = ()
    raw_resource_types: tuple[dict[str, Any], ...] = ()
    raw_planning_resources: tuple[dict[str, Any], ...] = ()
    source: str = "unknown"
    execution_time_sec: float = 0.0
    error_message: Optional[str] = None

    @property
    def is_success(self) -> bool:
        """Verifica la condizione relativa a success (`is_success`) di `RawHousekeepingSnapshot`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self.error_message is None


class PmsCredentialsConfigProtocol(Protocol):
    """Protocollo strutturale `PmsCredentialsConfigProtocol` che definisce il contratto per PMS TeamSystem credenziali configurazione protocollo (dell'applicazione PaoloSoft).

    Attributes:
        provider (str): Parametro relativo a provider (`provider`).
        login_url (str): Indirizzo URL/URI per autenticazione / login URL (`login_url`).
        username (str): Parametro relativo a nome utente (`username`).
        password (str): Parametro relativo a password (`password`).
        headless (bool): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
        reservation_note_template (str): Parametro relativo a prenotazione nota modello (template) (`reservation_note_template`).
        quote_note_template (str): Parametro relativo a preventivo nota modello (template) (`quote_note_template`).
    """

    provider: str
    login_url: str
    username: str
    password: str
    headless: bool
    reservation_note_template: str
    quote_note_template: str

    @property
    def is_configured(self) -> bool:
        """Verifica la condizione relativa a configurato (`is_configured`) di `PmsCredentialsConfigProtocol`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        ...


@dataclass(frozen=True)
class PmsCapabilities:
    """Descrittore `PmsCapabilities` delle capacità esposte dall'adattatore PMS attivo (dell'applicazione PaoloSoft).

    Attributes:
        provider (str): Codice identificativo del provider PMS (es. `'teamsystem'`).
        display_name (str): Denominazione leggibile del provider PMS.
        supports_reservation_insert (bool): Indica se il provider supporta l'inserimento di prenotazioni/opzioni.
        supports_option_expiration (bool): Indica se il provider supporta la gestione delle scadenze opzioni.
        supports_cruscotto (bool): Indica se il provider supporta l'estrazione occupazione colazioni.
        supports_housekeeping (bool): Indica se il provider supporta l'estrazione Situazione Governante.
        supports_availability_scrape (bool): Indica se il provider supporta la verifica disponibilità web.
        supports_direct_deposit_prepare (bool): Indica se il provider supporta il preflight diretto caparre via API.
        supports_direct_deposit_emit (bool): Indica se il provider supporta l'emissione diretta caparre/documenti fiscali via API.
        supported_fiscal_types (tuple[str, ...]): Elenco dei tipi documento fiscale supportati (es. `'NON_FISCAL'`, `'RECEIPT'`, `'INVOICE'`).
        requires_cash_desk (bool): Indica se l'emissione richiede la selezione di una cassa aperta.
        requires_payment_method (bool): Indica se l'emissione richiede la selezione di un metodo di pagamento attivo.
        metadata (tuple[tuple[str, str], ...]): Coppie chiave/valore opzionali con metadati del provider.
    """

    provider: str
    display_name: str
    supports_reservation_insert: bool = True
    supports_option_expiration: bool = False
    supports_cruscotto: bool = False
    supports_housekeeping: bool = False
    supports_availability_scrape: bool = False
    supports_direct_deposit_prepare: bool = False
    supports_direct_deposit_emit: bool = False
    supported_fiscal_types: tuple[str, ...] = ("NON_FISCAL",)
    requires_cash_desk: bool = True
    requires_payment_method: bool = True
    metadata: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class PmsDepositCashDeskOption:
    """Opzione cassa PMS `PmsDepositCashDeskOption` per preparazione/emissione caparra (dell'applicazione PaoloSoft).

    Attributes:
        cash_desk_id (str): Identificativo univoco della cassa sul PMS.
        code (str): Codice breve della cassa (es. `'FRONT'`).
        name (str): Nome descrittivo della cassa.
        hotel_date (Optional[str]): Data gestionale corrente della cassa, se disponibile.
        supported_fiscal_types (tuple[str, ...]): Tipi documento abilitati su questa cassa.
    """

    cash_desk_id: str
    code: str = ""
    name: str = ""
    hotel_date: Optional[str] = None
    supported_fiscal_types: tuple[str, ...] = ()


@dataclass(frozen=True)
class PmsDepositPaymentOption:
    """Opzione metodo di pagamento PMS `PmsDepositPaymentOption` per emissione caparra (dell'applicazione PaoloSoft).

    Attributes:
        payment_id (str): Identificativo univoco del metodo di pagamento attivo sul PMS.
        name (str): Etichetta leggibile del metodo di pagamento.
        code (str): Codice tecnico del tipo pagamento (es. `'CC'`).
        sign (Optional[int]): Segno contabile associato al metodo di pagamento.
        is_recommended (bool): Indica se il metodo corrisponde al circuito pagamento richiesto.
    """

    payment_id: str
    name: str
    code: str = ""
    sign: Optional[int] = None
    is_recommended: bool = False


@dataclass(frozen=True)
class PmsDepositPrepareRequest:
    """Richiesta `PmsDepositPrepareRequest` di preparazione e controllo idempotenza caparra/documento fiscale (dell'applicazione PaoloSoft).

    Attributes:
        reservation_id (Optional[str]): Identificativo interno PMS della prenotazione.
        reservation_code (Optional[str]): Codice prenotazione PMS leggibile.
        expected_amount (Optional[float]): Importo previsto in Euro da verificare contro duplicati esistenti.
        payment_card_circuit (Optional[str]): Circuito carta o etichetta incasso per pre-selezionare il metodo PMS.
        currency (str): Codice valuta ISO a 3 lettere (default `'EUR'`).
    """

    reservation_id: Optional[str] = None
    reservation_code: Optional[str] = None
    expected_amount: Optional[float] = None
    payment_card_circuit: Optional[str] = None
    currency: str = "EUR"


@dataclass(frozen=True)
class PmsDepositPrepareResult:
    """Risultato `PmsDepositPrepareResult` della fase di preparazione caparra/documento fiscale sul PMS (dell'applicazione PaoloSoft).

    Attributes:
        ok (bool): Esito positivo del caricamento contesto prenotazione/cassa.
        provider (str): Provider PMS che ha preparato il contesto.
        reservation_id (str): Identificativo interno PMS risolto della prenotazione.
        reservation_code (str): Codice prenotazione risolto.
        main_guest_name (str): Nominativo ospite principale della prenotazione.
        customer_id (str): Identificativo cliente associato alla prenotazione.
        customer_name (str): Ragione sociale o nominativo cliente associato.
        amount (Optional[float]): Importo verificato in Euro.
        amount_cents (Optional[int]): Importo verificato in centesimi interi.
        currency (str): Valuta dell'operazione.
        equivalent_exists (bool): Flag booleano che segnala la presenza di una caparra con lo stesso importo.
        existing_deposits (tuple[dict[str, Any], ...]): Documenti di deposito già registrati sulla prenotazione.
        cash_desks (tuple[PmsDepositCashDeskOption, ...]): Casse aperte disponibili per l'emissione.
        recommended_cash_desk_id (Optional[str]): Identificativo della cassa consigliata.
        payment_methods (tuple[PmsDepositPaymentOption, ...]): Metodi di pagamento attivi sul PMS.
        recommended_payment_method_id (Optional[str]): Identificativo del metodo di pagamento consigliato.
        supported_fiscal_types (tuple[str, ...]): Tipi documento fiscale consentiti.
        idempotency_key (str): Chiave univoca di idempotenza da ripresentare alla chiamata `/emit`.
        warnings (tuple[str, ...]): Eventuali avvisi non bloccanti rilevati durante la preparazione.
        message (str): Messaggio riepilogativo leggibile dall'operatore.
        error_code (Optional[str]): Eventuale codice errore strutturato in caso di fallimento.
    """

    ok: bool
    provider: str = "teamsystem"
    reservation_id: str = ""
    reservation_code: str = ""
    main_guest_name: str = ""
    customer_id: str = ""
    customer_name: str = ""
    amount: Optional[float] = None
    amount_cents: Optional[int] = None
    currency: str = "EUR"
    equivalent_exists: bool = False
    existing_deposits: tuple[dict[str, Any], ...] = ()
    cash_desks: tuple[PmsDepositCashDeskOption, ...] = ()
    recommended_cash_desk_id: Optional[str] = None
    payment_methods: tuple[PmsDepositPaymentOption, ...] = ()
    recommended_payment_method_id: Optional[str] = None
    supported_fiscal_types: tuple[str, ...] = ("NON_FISCAL", "RECEIPT", "INVOICE")
    idempotency_key: str = ""
    warnings: tuple[str, ...] = ()
    message: str = ""
    error_code: Optional[str] = None


@dataclass(frozen=True)
class PmsDepositEmitRequest:
    """Richiesta `PmsDepositEmitRequest` di registrazione o emissione fiscale caparra su PMS senza aprire l'UI esterna (dell'applicazione PaoloSoft).

    Attributes:
        amount (float): Importo in Euro del deposito o documento fiscale.
        reservation_id (Optional[str]): Identificativo interno PMS della prenotazione.
        reservation_code (Optional[str]): Codice prenotazione PMS leggibile.
        currency (str): Valuta ISO a 3 lettere (default `'EUR'`).
        fiscal_type (str): Tipo documento (`'NON_FISCAL'`, `'RECEIPT'`, `'INVOICE'`).
        draft (bool): Se `True`, salva come bozza modificabile; se `False`, emette il documento definitivo.
        operator_confirmed_fiscal_emission (bool): Conferma esplicita dell'operatore obbligatoria quando `draft=False`.
        idempotency_key (Optional[str]): Chiave univoca ricevuta in fase di preparazione per prevenire duplicati.
        cash_desk_id (Optional[str]): Identificativo della cassa selezionata.
        customer_id (Optional[str]): Identificativo del cliente destinatario del documento.
        payment_active_id (Optional[str]): Identificativo del metodo di pagamento selezionato.
        payment_card_circuit (Optional[str]): Circuito pagamento fallback se `payment_active_id` non è specificato.
        note (str): Note contabili o riferimento link/transazione.
        vat_id (Optional[str]): Eventuale identificativo aliquota IVA richiesto per documenti fiscali.
        scel_note (Optional[str]): Eventuale nota stampante fiscale / SceL.
        send_receipt_by_mail (Optional[bool]): Indica se inviare la ricevuta per email tramite PMS.
        allow_duplicate_override (bool): Consente l'emissione esplicita anche in presenza di importo equivalente.
    """

    amount: float
    reservation_id: Optional[str] = None
    reservation_code: Optional[str] = None
    currency: str = "EUR"
    fiscal_type: str = "NON_FISCAL"
    draft: bool = True
    operator_confirmed_fiscal_emission: bool = False
    idempotency_key: Optional[str] = None
    cash_desk_id: Optional[str] = None
    customer_id: Optional[str] = None
    payment_active_id: Optional[str] = None
    payment_card_circuit: Optional[str] = None
    note: str = ""
    vat_id: Optional[str] = None
    scel_note: Optional[str] = None
    send_receipt_by_mail: Optional[bool] = None
    allow_duplicate_override: bool = False


@dataclass(frozen=True)
class PmsDepositEmitResult:
    """Risultato `PmsDepositEmitResult` dell'emissione caparra/documento fiscale tramite API PMS (dell'applicazione PaoloSoft).

    Attributes:
        ok (bool): Esito dell'emissione sul PMS.
        provider (str): Provider PMS che ha emesso il documento.
        reservation_id (str): Identificativo interno PMS della prenotazione.
        reservation_code (str): Codice prenotazione PMS.
        deposit_document_id (Optional[str]): ID documento generato dal PMS.
        document_number (Optional[str]): Numero progressivo/esteso del documento rilasciato dal PMS.
        fiscal_type (str): Tipo documento applicato (`'NON_FISCAL'`, `'RECEIPT'`, `'INVOICE'`).
        draft (bool): Indica se il documento è stato salvato in bozza (`True`) o emesso definitivamente (`False`).
        amount (float): Importo emesso in Euro.
        currency (str): Valuta dell'importo.
        idempotency_key (str): Chiave di idempotenza associata all'operazione.
        idempotent_replay (bool): Indica se la risposta proviene da replay idempotente senza reinvio al PMS.
        duplicate_blocked (bool): Indica se l'emissione è stata fermata dal controllo duplicati.
        message (str): Messaggio riepilogativo leggibile dall'operatore.
        error_code (Optional[str]): Eventuale codice errore strutturato.
        warnings (tuple[str, ...]): Eventuali avvisi restituiti dal flusso.
    """

    ok: bool
    provider: str = "teamsystem"
    reservation_id: str = ""
    reservation_code: str = ""
    deposit_document_id: Optional[str] = None
    document_number: Optional[str] = None
    fiscal_type: str = "NON_FISCAL"
    draft: bool = True
    amount: float = 0.0
    currency: str = "EUR"
    idempotency_key: str = ""
    idempotent_replay: bool = False
    duplicate_blocked: bool = False
    message: str = ""
    error_code: Optional[str] = None
    warnings: tuple[str, ...] = ()


_ROOM_MEAL_NOTE_TYPES = frozenset({"RESTAURANT", "MEAL"})


def extract_room_meal_notes(rr: dict[str, Any]) -> tuple[str, ...]:
    """Analizza ed estrae le note pasto/ristorante di una risorsa PMS (`extract_room_meal_notes`).

    Args:
        rr (dict[str, Any]): Payload dizionario della risorsa riservata PMS.

    Returns:
        tuple[str, ...]: Tupla deduplicata di note pasto/ristorante estratte.
    """
    seen: set[str] = set()
    meal_notes: list[str] = []
    for note_obj in (rr.get("notes") or []):
        if not isinstance(note_obj, dict):
            continue
        note_type = str(note_obj.get("type") or "").strip().upper()
        if note_type not in _ROOM_MEAL_NOTE_TYPES:
            continue
        desc = " ".join(str(note_obj.get("description") or "").split()).strip()
        if not desc:
            continue
        key = desc.casefold()
        if key not in seen:
            seen.add(key)
            meal_notes.append(desc)
    return tuple(meal_notes)


@dataclass(frozen=True)
class RawCruscottoGuest:
    """DTO condiviso per i dati anagrafici grezzi di un ospite estratto dal Cruscotto PMS.

    Attributes:
        full_name (str): Nominativo completo dell'ospite.
        birth_date (Optional[str]): Data di nascita in formato testuale ISO se presente.
        guest_type (str): Classificazione dell'ospite (es. adulto/bambino).
        raw_guest (dict[str, Any]): Dizionario grezzo restituito dal provider PMS.
    """

    full_name: str
    birth_date: Optional[str] = None
    guest_type: str = ""
    raw_guest: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RawCruscottoResource:
    """DTO condiviso per una singola camera/risorsa estratta dal Cruscotto PMS.

    Attributes:
        room_number (str): Codice o numero identificativo della camera.
        reservation_id (str): ID interno della prenotazione nel PMS.
        reservation_code (str): Codice prenotazione esposto agli operatori.
        check_in_date (Optional[date]): Data di check-in della camera.
        check_out_date (Optional[date]): Data di check-out della camera.
        phase (str): Fase corrente nel flusso PMS (`CHECKIN`, `RESERVATION`, `CHECKOUT`).
        is_canceled (bool): Indica se la prenotazione risulta cancellata.
        is_in_house (bool): Indica se la camera risulta effettivamente in-house.
        board_name (str): Nome del trattamento registrato sul PMS.
        breakfast_included (Optional[bool]): Indica esplicitamente se la colazione è inclusa.
        booker_name (str): Nome del capofamiglia o referente prenotazione.
        raw_adults (int): Conteggio adulti registrato sul PMS.
        raw_children (int): Conteggio bambini registrato sul PMS.
        notes (tuple[str, ...]): Note ristorante/colazione associate.
        guests (tuple[RawCruscottoGuest, ...]): Elenco ospiti associati alla risorsa.
        dom_fallback (bool): Indica se il dato proviene dal fallback DOM Layer 2.
        raw_text (str): Eventuale testo grezzo di diagnostica.
        raw_resource (dict[str, Any]): Payload grezzo completo della risorsa PMS.
    """

    room_number: str
    reservation_id: str = ""
    reservation_code: str = ""
    check_in_date: Optional[date] = None
    check_out_date: Optional[date] = None
    phase: str = ""
    is_canceled: bool = False
    is_in_house: bool = True
    board_name: str = ""
    breakfast_included: Optional[bool] = None
    booker_name: str = ""
    raw_adults: int = 0
    raw_children: int = 0
    notes: tuple[str, ...] = ()
    guests: tuple[RawCruscottoGuest, ...] = ()
    dom_fallback: bool = False
    raw_text: str = ""
    raw_resource: dict[str, Any] = field(default_factory=dict)


@dataclass
class RawCruscottoOccupancyResult:
    """DTO condiviso contenente l'occupazione giornaliera estratta dal Cruscotto PMS.

    Attributes:
        query_date (date): Data di interrogazione del Cruscotto.
        service_date (Optional[date]): Data di fruizione del servizio (es. mattina colazioni).
        resources (list[RawCruscottoResource]): Elenco normalizzato delle risorse occupate.
        raw_reserved_resources (list[dict[str, Any]]): Risorse grezze primarie.
        next_day_raw_reserved_resources (Optional[list[dict[str, Any]]]): Risorse grezze del giorno successivo.
        source_mode (str): Canale utilizzato per l'estrazione (`graphql` o `dom`).
    """

    query_date: date
    service_date: Optional[date] = None
    resources: list[RawCruscottoResource] = field(default_factory=list)
    raw_reserved_resources: list[dict[str, Any]] = field(default_factory=list)
    next_day_raw_reserved_resources: Optional[list[dict[str, Any]]] = None
    source_mode: str = "graphql"


@dataclass(frozen=True)
class ScrapingParty:
    """DTO condiviso per la composizione ospiti di una ricerca sul booking engine web.

    Attributes:
        adults (int): Numero di ospiti adulti.
        children (int): Numero di bambini.
        infants (int): Numero di neonati/infant.
    """

    adults: int
    children: int = 0
    infants: int = 0


@dataclass(frozen=True)
class RawBookingSearchQuery:
    """DTO condiviso per i parametri di ricerca disponibilità sul booking engine online.

    Attributes:
        check_in (date): Data di check-in richiesta.
        check_out (date): Data di check-out richiesta.
        occupancy (tuple[ScrapingParty, ...]): Elenco delle camere richieste con composizione ospiti.
        language_code (str): Codice lingua (es. `IT`, `EN`).
        property_url (str): URL base opzionale del booking engine struttura.
    """

    check_in: date
    check_out: date
    occupancy: tuple[ScrapingParty, ...]
    language_code: str = "IT"
    property_url: str = ""

    @property
    def nights(self) -> int:
        """Restituisce il numero minimo di notti del soggiorno (`nights`).

        Returns:
            int: Numero di notti (>= 1).
        """
        return max(1, (self.check_out - self.check_in).days)

    @property
    def total_rooms(self) -> int:
        """Restituisce il numero totale di camere richieste (`total_rooms`).

        Returns:
            int: Quantità camere nella richiesta.
        """
        return len(self.occupancy)

    @property
    def total_adults(self) -> int:
        """Restituisce il numero complessivo di adulti (`total_adults`).

        Returns:
            int: Somma degli adulti nelle camere.
        """
        return sum(p.adults for p in self.occupancy)

    @property
    def total_children(self) -> int:
        """Restituisce il numero complessivo di bambini (`total_children`).

        Returns:
            int: Somma dei bambini nelle camere.
        """
        return sum(p.children for p in self.occupancy)

    @property
    def total_infants(self) -> int:
        """Restituisce il numero complessivo di neonati (`total_infants`).

        Returns:
            int: Somma degli infant nelle camere.
        """
        return sum(p.infants for p in self.occupancy)


@dataclass(frozen=True)
class RawScrapedRoomOffer:
    """DTO condiviso per una tariffa/camera rilevata dal booking engine pubblico.

    Attributes:
        raw_room_name (str): Nome tipologia camera esposto online.
        raw_rate_plan_name (str): Nome piano tariffario esposto online.
        raw_board_name (str): Nome trattamento esposto online.
        price (float): Tariffa rilevata.
        rate_mode (str): Modalità tariffaria (`PER_STAY` o `PER_NIGHT`).
        nights (int): Numero di notti considerate.
        currency (str): Codice valuta.
        raw_availability_label (Optional[str]): Etichetta residua disponibilità.
        cancellation_summary (Optional[str]): Riepilogo condizioni di cancellazione.
        image_url (Optional[str]): URL dell'immagine della sistemazione.
        metadata (dict[str, Any]): Metadati addizionali raccolti dallo scraper.
    """

    raw_room_name: str
    raw_rate_plan_name: str
    raw_board_name: str
    price: float
    rate_mode: str = "PER_STAY"
    nights: int = 1
    currency: str = "EUR"
    raw_availability_label: Optional[str] = None
    cancellation_summary: Optional[str] = None
    image_url: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RawScrapedAvailabilityResult:
    """DTO condiviso per il risultato complessivo di una ricerca disponibilità online.

    Attributes:
        query (Any): Oggetto richiesta originale (`RawBookingSearchQuery` o dict).
        offers (tuple[RawScrapedRoomOffer, ...]): Offerte rilevate.
        source_provider (str): Nome del provider di booking engine.
        search_url (str): URL interrogato.
        raw_response_info (str): Informazioni diagnostiche sulla risposta.
        error_message (Optional[str]): Eventuale errore riscontrato durante lo scraping.
    """

    query: Any
    offers: tuple[RawScrapedRoomOffer, ...] = field(default_factory=tuple)
    source_provider: str = "TeamSystem Hospitality"
    search_url: str = ""
    raw_response_info: str = ""
    error_message: Optional[str] = None

    @property
    def is_success(self) -> bool:
        """Indica se la ricerca online ha restituito almeno un'offerta valida (`is_success`).

        Returns:
            bool: `True` se priva di errori e con offerte presenti.
        """
        return self.error_message is None and len(self.offers) > 0


class BasePmsClient(ABC):
    """Adattatore e client di integrazione `BasePmsClient` per base PMS TeamSystem client (dell'applicazione PaoloSoft).
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Esegue l'operazione di provider nome (`provider_name`) di `BasePmsClient`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    @abstractmethod
    def verify_credentials(
        self,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> tuple[bool, str]:
        """Verifica e valida credenziali (`verify_credentials`) di `BasePmsClient`.

        Args:
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...

    @abstractmethod
    def insert_reservation(
        self,
        request: PmsReservationRequest,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsInsertionResult:
        """Esegue l'operazione di inserimento prenotazione (`insert_reservation`) di `BasePmsClient`.

        Args:
            request (PmsReservationRequest): Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PmsInsertionResult: Istanza di `PmsInsertionResult` risultante dall'esecuzione.
        """
        ...

    def cancel_expired_options(
        self,
        expired_options: list[dict[str, Any]],
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsOptionExpirationBatchResult:
        """Chiude, arresta o rilascia scadute opzioni (`cancel_expired_options`) di `BasePmsClient`.

        Args:
            expired_options (list[dict[str, Any]]): Parametro relativo a scadute opzioni (`expired_options`).
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PmsOptionExpirationBatchResult: Istanza di `PmsOptionExpirationBatchResult` risultante dall'esecuzione.
        """
        return PmsOptionExpirationBatchResult(
            success=True,
            message="Nessuna operazione eseguita.",
            checked_count=len(expired_options),
        )

    def fetch_housekeeping_snapshot(
        self,
        query_date: date,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> RawHousekeepingSnapshot:
        """Recupera e restituisce Situazione Governante snapshot (`fetch_housekeeping_snapshot`) di `BasePmsClient`.

        Args:
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            RawHousekeepingSnapshot: Istanza di `RawHousekeepingSnapshot` risultante dall'esecuzione.

        Raises:
            PmsHousekeepingUnsupportedError: Se si verifica una condizione di errore gestita da `PmsHousekeepingUnsupportedError`.
        """
        raise PmsHousekeepingUnsupportedError(f"{self.provider_name} non supporta l'estrazione Situazione Governante.")

    def get_capabilities(self) -> PmsCapabilities:
        """Restituisce il descrittore delle capacità supportate dal provider PMS (`get_capabilities`) di `BasePmsClient`.

        Returns:
            PmsCapabilities: Istanza di `PmsCapabilities` con le funzionalità abilitate per questo adattatore.
        """
        return PmsCapabilities(
            provider=self.provider_name.lower(),
            display_name=self.provider_name,
        )

    def prepare_deposit(
        self,
        request: PmsDepositPrepareRequest,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsDepositPrepareResult:
        """Prepara il contesto caparra/fiscale verificando duplicati, cassa e metodi di pagamento (`prepare_deposit`) di `BasePmsClient`.

        Args:
            request (PmsDepositPrepareRequest): Richiesta contenente identificativo prenotazione, importo atteso e circuito pagamento.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PmsDepositPrepareResult: Dati completi per mostrare il riepilogo all'operatore e consentire la conferma.

        Raises:
            PmsDepositUnsupportedError: Se il provider PMS non implementa la preparazione diretta via API.
        """
        raise PmsDepositUnsupportedError(
            f"{self.provider_name} non supporta la preparazione diretta caparre via API."
        )

    def emit_deposit(
        self,
        request: PmsDepositEmitRequest,
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsDepositEmitResult:
        """Registra o emette una caparra o un documento fiscale sul PMS tramite API (`emit_deposit`) di `BasePmsClient`.

        Args:
            request (PmsDepositEmitRequest): Dati completi dell'emissione inclusa la conferma fiscale esplicita dell'operatore.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            PmsDepositEmitResult: Risultato della registrazione/emissione con eventuale numero documento PMS.

        Raises:
            PmsDepositUnsupportedError: Se il provider PMS non implementa l'emissione diretta via API.
        """
        raise PmsDepositUnsupportedError(
            f"{self.provider_name} non supporta l'emissione diretta caparre o documenti fiscali via API."
        )


class PmsClientFactoryProtocol(Protocol):
    """Protocollo strutturale `PmsClientFactoryProtocol` che definisce il contratto per PMS TeamSystem client factory protocollo (dell'applicazione PaoloSoft).
    """

    def get_client(
        self,
        settings: Optional[Any] = None,
        config: Optional[PmsCredentialsConfigProtocol] = None,
        headless_override: Optional[bool] = None,
    ) -> BasePmsClient:
        """Recupera e restituisce client (`get_client`) di `PmsClientFactoryProtocol`.

        Args:
            settings (Optional[Any]): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
            config (Optional[PmsCredentialsConfigProtocol]): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            headless_override (Optional[bool]): Sovrascrittura opzionale della modalità headless configurata.

        Returns:
            BasePmsClient: Istanza di `BasePmsClient` risultante dall'esecuzione.
        """
        ...


_default_client_factory_builder: Optional[Callable[[], PmsClientFactoryProtocol]] = None
_default_credentials_resolver: Optional[Callable[..., PmsCredentialsConfigProtocol]] = None


def register_pms_provider_adapters(
    *,
    client_factory_builder: Optional[Callable[[], PmsClientFactoryProtocol]] = None,
    credentials_resolver: Optional[Callable[..., PmsCredentialsConfigProtocol]] = None,
) -> None:
    """Avvia, configura o prepara PMS TeamSystem provider adattatori (`register_pms_provider_adapters`) (dell'applicazione PaoloSoft).

    Args:
        client_factory_builder (Optional[Callable[[], PmsClientFactoryProtocol]]): Parametro relativo a client factory costruttore (`client_factory_builder`).
        credentials_resolver (Optional[Callable[..., PmsCredentialsConfigProtocol]]): Funzione callable o callback per credenziali risolutore (`credentials_resolver`).
    """
    global _default_client_factory_builder, _default_credentials_resolver
    if client_factory_builder is not None:
        _default_client_factory_builder = client_factory_builder
    if credentials_resolver is not None:
        _default_credentials_resolver = credentials_resolver


def get_default_pms_client_factory() -> PmsClientFactoryProtocol:
    """Recupera e restituisce predefinito PMS TeamSystem client factory (`get_default_pms_client_factory`) (dell'applicazione PaoloSoft).

    Returns:
        PmsClientFactoryProtocol: Istanza di `PmsClientFactoryProtocol` risultante dall'esecuzione.

    Raises:
        PmsProviderNotConfiguredError: Se si verifica una condizione di errore gestita da `PmsProviderNotConfiguredError`.
    """
    if _default_client_factory_builder is None:
        raise PmsProviderNotConfiguredError("No PMS client factory registered in services.contracts.pms.")
    return _default_client_factory_builder()


def resolve_default_pms_config(
    *,
    settings: Optional[Any] = None,
    headless_override: Optional[bool] = None,
) -> PmsCredentialsConfigProtocol:
    """Individua e risolve predefinito PMS TeamSystem configurazione (`resolve_default_pms_config`) (dell'applicazione PaoloSoft).

    Args:
        settings (Optional[Any]): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
        headless_override (Optional[bool]): Sovrascrittura opzionale della modalità headless configurata.

    Returns:
        PmsCredentialsConfigProtocol: Istanza di `PmsCredentialsConfigProtocol` risultante dall'esecuzione.

    Raises:
        PmsProviderNotConfiguredError: Se si verifica una condizione di errore gestita da `PmsProviderNotConfiguredError`.
    """
    if _default_credentials_resolver is None:
        raise PmsProviderNotConfiguredError("No PMS credentials resolver registered in services.contracts.pms.")
    return _default_credentials_resolver(
        settings=settings,
        headless_override=headless_override,
    )
