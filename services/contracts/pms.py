"""Modulo `services/contracts/pms.py` dedicato a PMS TeamSystem (dell'applicazione PaoloSoft)."""
from __future__ import annotations
from core.exceptions import (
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


def normalize_vat_rate_percent(raw_value: Any) -> Optional[float]:
    """Normalizza un'aliquota IVA espressa come frazione decimale TeamSystem o percentuale (`normalize_vat_rate_percent`).

    TeamSystem Hospitality restituisce `defaultVat.value` come rapporto decimale
    (es. `0.1` -> `10.0`, `0.22` -> `22.0`, `0.04` -> `4.0`, `0` -> `0.0`).
    Valori superiori a `1.0` sono già percentuali e restano invariati.

    Args:
        raw_value (Any): Valore grezzo dell'aliquota IVA (numero o stringa) oppure `None`.

    Returns:
        Optional[float]: Percentuale IVA normalizzata arrotondata a 2 decimali oppure `None`.
    """
    if raw_value is None:
        return None
    if isinstance(raw_value, str) and not raw_value.strip():
        return None
    try:
        val = float(raw_value)
    except (TypeError, ValueError):
        return None
    if 0.0 < val <= 1.0:
        return round(val * 100.0, 2)
    return round(val, 2)


PmsProgressCallback = Callable[[int, int, str], None]

PMS_RESERVATION_STATUSES: tuple[str, ...] = (
    "Cancellata",
    "Opzionata",
    "No Show",
    "Confermata",
)

DEFAULT_PMS_PAYMENT_METHODS: tuple[str, ...] = (
    "Mastercard",
    "Visa",
    "Amexo",
    "Bancomat",
    "Carta di Credito",
    "Bonifico Bancario",
    "Contanti",
    "Assegno",
)


@dataclass(frozen=True)
class PmsPaymentMethod:
    """Rappresenta una modalità di pagamento attiva configurata nel PMS (`PmsPaymentMethod`).

    Attributes:
        id (str): Identificativo univoco lato PMS (`paymentActiveId`).
        name (str): Denominazione leggibile esposta all'operatore (es. `'Mastercard'`, `'Bonifico Bper'`, `'Contanti'`).
        payment_type_code (str): Codice tipologia contabile esposto dal PMS (es. `'MASTERCARD'`, `'BANK_TRANSFER'`, `'CASH'`).
        sign (int): Segno contabile del metodo di pagamento (`1` per incassi).
    """

    id: str
    name: str
    payment_type_code: str = ""
    sign: int = 1


@dataclass(frozen=True)
class PmsPosDepartment:
    """Rappresenta un reparto POS / categoria di addebito configurato sul PMS (`PmsPosDepartment`).

    Attributes:
        id (str): Identificativo univoco della categoria di addebito su TeamSystem (`chargeCategoryId`).
        name (str): Denominazione del reparto (es. `'CAMERA'`, `'MINIBAR'`, `'PARKING'`, `'Servizi'`).
        code (str): Codice breve opzionale del reparto.
        default_vat_id (str): Identificativo univoco dell'aliquota IVA predefinita (`vatId`).
        default_vat_code (str): Codice/descrizione breve dell'aliquota IVA (es. `'10'`, `'IVA 10%'`).
        default_vat_rate (Optional[float]): Percentuale IVA numerica (es. `10.0`, `22.0`).
        stay_included (bool): Indica se la categoria appartiene ai corrispettivi soggiorno camera.
        city_tax (bool): Indica se la categoria rappresenta la tassa di soggiorno.
    """

    id: str
    name: str
    code: str = ""
    default_vat_id: str = ""
    default_vat_code: str = ""
    default_vat_rate: Optional[float] = None
    stay_included: bool = False
    city_tax: bool = False

    @property
    def display_label(self) -> str:
        """Restituisce l'etichetta tab formattata con reparto e aliquota IVA (`display_label`).

        Returns:
            str: Stringa nel formato `<REPARTO> (IVA: <aliquota>%)` o il nome reparto.
        """
        rate = normalize_vat_rate_percent(self.default_vat_rate)
        if rate is not None:
            rate_str = str(int(rate)) if rate.is_integer() else f"{rate:g}"
            return f"{self.name} (IVA: {rate_str}%)"
        if self.default_vat_code:
            return f"{self.name} (IVA: {self.default_vat_code})"
        return self.name


@dataclass(frozen=True)
class PmsPosProduct:
    """Rappresenta un articolo POS predefinito sincronizzato dal PMS (`PmsPosProduct`).

    Attributes:
        id (str): Identificativo univoco dell'articolo POS su TeamSystem (`productId`).
        description (str): Descrizione dell'articolo POS così come mostrata in TeamSystem.
        unit_price_eur (float): Tariffa unitaria predefinita in Euro (lordo IVA).
        unit_price_cents (int): Tariffa unitaria predefinita espressa in centesimi interi.
        charge_category_id (str): Identificativo del reparto (`ChargeCategory`) associato.
        charge_category_name (str): Nome leggibile del reparto associato.
        vat_id (str): Identificativo IVA effettivo applicato all'articolo.
        vat_code (str): Codice/etichetta IVA associata.
        vat_rate (Optional[float]): Aliquota IVA percentuale associata.
        active (bool): `True` se l'articolo risulta attivo sul PMS (`auditable.state == 'ACTIVE'`).
    """

    id: str
    description: str
    unit_price_eur: float = 0.0
    unit_price_cents: int = 0
    charge_category_id: str = ""
    charge_category_name: str = ""
    vat_id: str = ""
    vat_code: str = ""
    vat_rate: Optional[float] = None
    active: bool = True


@dataclass(frozen=True)
class PmsPosCatalog:
    """Catalogo completo reparti e articoli POS sincronizzato dal PMS (`PmsPosCatalog`).

    Attributes:
        departments (tuple[PmsPosDepartment, ...]): Elenco ordinato dei reparti/categorie POS attivi.
        products (tuple[PmsPosProduct, ...]): Elenco ordinato degli articoli POS disponibili.
        synced_at (Optional[str]): Timestamp ISO-8601 UTC dell'ultima sincronizzazione riuscita.
        source (str): Origine dei dati (`'cache'`, `'graphql_direct'`, `'playwright_graphql'`).
        products_sync_failed (bool): `True` se la query `Products` è fallita in fase di sync.
        sync_warning (str): Eventuale avviso diagnostico non bloccante rilevato durante il sync.
    """

    departments: tuple[PmsPosDepartment, ...] = ()
    products: tuple[PmsPosProduct, ...] = ()
    synced_at: Optional[str] = None
    source: str = "cache"
    products_sync_failed: bool = False
    sync_warning: str = ""


def map_circuit_to_teamsystem(card_circuit: Optional[str]) -> str:
    """Mappa un circuito carta rilevato dal gateway nel nome metodo TeamSystem PMS (`map_circuit_to_teamsystem`).

    Args:
        card_circuit (Optional[str]): Circuito carta rilevato dal gateway di pagamento (es. `'Visa'`, `'American Express'`).

    Returns:
        str: Nome del metodo di pagamento compatibile con TeamSystem Hospitality PMS.
    """
    if not card_circuit:
        return "Mastercard"
    c = card_circuit.strip().lower()
    if "master" in c or c == "mc":
        return "Mastercard"
    if "visa" in c:
        return "Visa"
    if "amex" in c or "american" in c:
        return "Amexo"
    if any(kw in c for kw in ("bancomat", "maestro", "vpay", "v-pay", "v pay", "debit")):
        return "Bancomat"
    return "Mastercard"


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
        pms_room_code (str): Eventuale codice tipologia camera PMS esplicito (es. `'STD_MAT'`, `'DLX_MAT'`).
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
    pms_room_code: str = ""
    daily_prices: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        """Normalizza `daily_prices` in coppie ordinate `(YYYY-MM-DD, eur)`."""
        entries: dict[str, float] = {}
        raw = self.daily_prices or ()
        items = raw.items() if isinstance(raw, dict) else raw
        for item in items:
            day_raw: Any = None
            price_raw: Any = None
            if isinstance(item, dict):
                day_raw = item.get("day") or item.get("date")
                price_raw = item.get("price") if "price" in item else item.get("price_eur")
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                day_raw, price_raw = item[0], item[1]
            if day_raw is None or price_raw is None:
                continue
            day_s = day_raw.isoformat() if isinstance(day_raw, date) else str(day_raw).strip()[:10]
            try:
                date.fromisoformat(day_s)
                entries[day_s] = round_currency(max(0.0, float(price_raw)))
            except (TypeError, ValueError):
                continue
        object.__setattr__(self, "daily_prices", tuple(sorted(entries.items(), key=lambda pair: pair[0])))

    @property
    def has_variable_daily_prices(self) -> bool:
        """Indica se la camera prevede tariffe giornaliere diverse tra le notti (`has_variable_daily_prices`).

        Returns:
            bool: `True` se esistono almeno due prezzi giornalieri distinti al centesimo.
        """
        if len(self.daily_prices) < 2:
            return False
        return len({int(round(p * 100)) for _, p in self.daily_prices}) > 1

    @property
    def per_unit_agreed_price(self) -> float:
        """Esegue l'operazione di per unitario agreed prezzo (`per_unit_agreed_price`) di `PmsRoomReservationItem`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        qty = max(1, self.quantity)
        return round_currency(self.agreed_total_price / qty)


def compute_manual_daily_prices_payload(
    check_in: date,
    check_out: date,
    total_price_eur: float,
    *,
    daily_prices: Optional[Any] = None,
) -> list[dict[str, Any]]:
    """Costruisce l'array `manualDailyPrices` (`[{"day": "YYYY-MM-DD", "price": <cent>}]`) per TeamSystem (`compute_manual_daily_prices_payload`).

    Se `daily_prices` copre tutte le notti nell'intervallo `[check_in, check_out)`, mantiene le tariffe
    giornaliere originali e, qualora `total_price_eur` differisca dalla loro somma (es. sconto PaoloSoft),
    applica la differenza come variazione fissa uguale per ogni notte in centesimi interi, applicando una
    redistribuzione iterativa *zero-floor* (`price >= 0`) così che nessuna notte scenda in negativo e
    `sum(price) == round(total_price_eur * 100)`.
    In assenza di `daily_prices` coerenti con l'intervallo, distribuisce uniformemente `total_price_eur`
    con allocazione degli eventuali centesimi di resto sulle ultime notti.

    Args:
        check_in (date): Data di arrivo dell'alloggio.
        check_out (date): Data di partenza dell'alloggio.
        total_price_eur (float): Prezzo totale unitario concordato in Euro.
        daily_prices (Optional[Any]): Eventuali tariffe giornaliere `(day, price_eur)` o `{"day": ..., "price": ...}`.

    Returns:
        list[dict[str, Any]]: Lista ordinata `[{"day": "YYYY-MM-DD", "price": int_cents}]`.
    """
    from datetime import timedelta

    nights = max(1, (check_out - check_in).days)
    target_cents = max(0, int(round(round_currency(total_price_eur) * 100)))
    expected_days = [(check_in + timedelta(days=offset)).isoformat() for offset in range(nights)]

    parsed_map: dict[str, int] = {}
    if daily_prices:
        items = daily_prices.items() if isinstance(daily_prices, dict) else daily_prices
        for item in items:
            d_raw: Any = None
            p_raw: Any = None
            if isinstance(item, dict):
                d_raw = item.get("day") or item.get("date")
                p_raw = item.get("price") if "price" in item else item.get("price_eur")
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                d_raw, p_raw = item[0], item[1]
            if d_raw is None or p_raw is None:
                continue
            d_iso = d_raw.isoformat() if isinstance(d_raw, date) else str(d_raw).strip()[:10]
            try:
                date.fromisoformat(d_iso)
                p_cents = max(0, int(round(round_currency(float(p_raw)) * 100)))
            except (TypeError, ValueError):
                continue
            parsed_map[d_iso] = p_cents

    if parsed_map and all(d_iso in parsed_map for d_iso in expected_days):
        prices_cents = [parsed_map[d_iso] for d_iso in expected_days]
        diff = target_cents - sum(prices_cents)
        if diff < 0:
            remaining = -diff
            while remaining > 0:
                positive_idx = [idx for idx, val in enumerate(prices_cents) if val > 0]
                if not positive_idx:
                    break
                share = remaining // len(positive_idx)
                rem = remaining % len(positive_idx)
                order = sorted(positive_idx, key=lambda i: (-prices_cents[i], i))
                if share == 0:
                    for i in order[:rem]:
                        prices_cents[i] -= 1
                        remaining -= 1
                    break
                extra_set = set(order[:rem])
                deducted_any = False
                for i in positive_idx:
                    want = share + (1 if i in extra_set else 0)
                    take = min(prices_cents[i], want)
                    if take > 0:
                        prices_cents[i] -= take
                        remaining -= take
                        deducted_any = True
                if not deducted_any:
                    break
        elif diff > 0:
            share = diff // nights
            rem = diff % nights
            for idx in range(nights):
                prices_cents[idx] += share + (1 if idx >= (nights - rem) else 0)
        return [{"day": d_iso, "price": int(c)} for d_iso, c in zip(expected_days, prices_cents)]

    base_cents = target_cents // nights
    remainder = target_cents % nights
    return [
        {
            "day": d_iso,
            "price": base_cents + (1 if i >= (nights - remainder) else 0),
        }
        for i, d_iso in enumerate(expected_days)
    ]


_PMS_TIME_HHMM_RE = re.compile(r"^\s*(\d{1,2})[:.](\d{2})(?::\d{2})?\s*$")


def normalize_pms_time_range(start_time: str, end_time: str) -> tuple[str, str]:
    """Normalizza e valida una fascia oraria `HH:MM` per una risorsa oraria TeamSystem (`normalize_pms_time_range`).

    Replica la regola TeamSystem SPA (`00:00` → `00:00` convertito in `00:00` → `23:59`,
    con vincolo stretto `start_time < end_time`).

    Args:
        start_time (str): Orario di inizio nel formato `'HH:MM'`.
        end_time (str): Orario di fine nel formato `'HH:MM'`.

    Returns:
        tuple[str, str]: Coppia normalizzata `(from_hhmm, to_hhmm)`.

    Raises:
        PmsReservationValidationError: Se il formato orario non è valido o se l'ora di fine non è successiva all'inizio.
    """
    def _parse(val: str, label: str) -> str:
        """Valida e formatta un singolo orario `HH:MM` (`_parse`).

        Args:
            val (str): Valore orario grezzo.
            label (str): Etichetta campo per eventuali errori.

        Returns:
            str: Stringa `'HH:MM'` normalizzata.

        Raises:
            PmsReservationValidationError: Se il formato orario non è valido.
        """
        m = _PMS_TIME_HHMM_RE.match(str(val or ""))
        if not m:
            raise PmsReservationValidationError(
                f"Orario di {label} non valido per la sala meeting ('{val}'): atteso formato HH:MM."
            )
        hh, mm = int(m.group(1)), int(m.group(2))
        if hh == 24 and mm == 0:
            return "23:59"
        if not (0 <= hh <= 23 and 0 <= mm <= 59):
            raise PmsReservationValidationError(
                f"Orario di {label} fuori intervallo per la sala meeting ('{val}')."
            )
        return f"{hh:02d}:{mm:02d}"

    s_norm = _parse(start_time, "inizio")
    e_norm = _parse(end_time, "fine")
    if s_norm == "00:00" and e_norm == "00:00":
        e_norm = "23:59"
    if e_norm <= s_norm:
        raise PmsReservationValidationError(
            f"L'orario di fine ({e_norm}) deve essere successivo all'orario di inizio ({s_norm}) per la sala meeting."
        )
    return s_norm, e_norm


@dataclass(frozen=True)
class PmsResourceLayoutItem:
    """Rappresenta un allestimento (`ResourceLayout`) configurato per le risorse orarie sul PMS (`PmsResourceLayoutItem`).

    Attributes:
        id (str): Identificativo univoco TeamSystem (`ResourceLayout.id`).
        code (str): Codice/nome breve dell'allestimento sul PMS.
        occupation (int): Capienza massima associata all'allestimento.
        description (str): Eventuale descrizione estesa dell'allestimento.
    """

    id: str
    code: str
    occupation: int = 0
    description: str = ""


@dataclass(frozen=True)
class PmsTimeResourceItem:
    """Rappresenta una singola sala fisica (`Resource`) appartenente a una tipologia oraria TeamSystem (`PmsTimeResourceItem`).

    Attributes:
        id (str): Identificativo univoco TeamSystem della sala fisica (`Resource.id`).
        code (str): Denominazione/codice della sala su TeamSystem (es. `'Sala Julia Sala'`, `'Sala Francisca'`).
        description (str): Eventuale descrizione della sala.
        resource_type_id (str): ID della `ResourceType` oraria padre.
        resource_type_name (str): Nome della `ResourceType` oraria padre (es. `'Sala Meeting'`).
        layout_id (str): Eventuale `ResourceLayout.id` predefinito della sala.
        layout_code (str): Eventuale nome dell'allestimento predefinito.
    """

    id: str
    code: str
    description: str = ""
    resource_type_id: str = ""
    resource_type_name: str = ""
    layout_id: str = ""
    layout_code: str = ""


@dataclass(frozen=True)
class PmsTimeResourceType:
    """Rappresenta una tipologia di risorsa oraria (`ResourceType` con `timeConfiguration`) su TeamSystem (`PmsTimeResourceType`).

    Attributes:
        id (str): Identificativo univoco TeamSystem (`ResourceType.id`).
        name (str): Denominazione localizzata (es. `'Sala Meeting'`).
        code (str): Eventuale codice breve (spesso vuoto/null su risorse orarie TeamSystem).
        description (str): Descrizione estesa della tipologia.
        unit_of_measurement (str): Unità di misura oraria (`'DAY'`, `'HALF_DAY'`, `'HOUR'`, `'HALF_HOUR'`, `'QUARTER'`).
        charge_category_id (str): ID categoria di addebito configurata in `timeConfiguration.chargeCategoryId`.
        activity_from (str): Inizio fascia operativa consentita (`'HH:MM'`, es. `'00:00'`).
        activity_to (str): Fine fascia operativa consentita (`'HH:MM'`, es. `'23:59'`).
        rack_rate_cents (int): Tariffa rack predefinita in centesimi interi.
        min_rate_cents (int): Tariffa minima configurata in centesimi interi.
        inventory (int): Numero di sale fisiche appartenenti alla tipologia.
        default_layout_id (str): Eventuale `defaultLayoutId` della tipologia.
        layouts (tuple[PmsResourceLayoutItem, ...]): Allestimenti configurati su TeamSystem (`configurationsLayout`).
        resources (tuple[PmsTimeResourceItem, ...]): Sale fisiche prenotabili (`resources[]`).
    """

    id: str
    name: str
    code: str = ""
    description: str = ""
    unit_of_measurement: str = "DAY"
    charge_category_id: str = ""
    activity_from: str = "00:00"
    activity_to: str = "23:59"
    rack_rate_cents: int = 0
    min_rate_cents: int = 0
    inventory: int = 0
    default_layout_id: str = ""
    layouts: tuple[PmsResourceLayoutItem, ...] = ()
    resources: tuple[PmsTimeResourceItem, ...] = ()


@dataclass(frozen=True)
class PmsMeetingRoomReservationItem:
    """Rappresenta una sala meeting (risorsa oraria `ReservedResource` con `time != null`) da inserire in TeamSystem PMS (`PmsMeetingRoomReservationItem`).

    Attributes:
        meeting_room_name (str): Nome della sala nel documento (es. `'Sala Julia'`).
        start_date (date): Data di inizio occupazione sala (`start`).
        end_date (date): Data di fine occupazione sala (`end`, può coincidere con `start_date` per eventi giornalieri).
        start_time (str): Orario di inizio (`HH:MM`, es. `'09:00'`).
        end_time (str): Orario di fine (`HH:MM`, es. `'18:00'`, strettamente successivo a `start_time`).
        quantity (int): Quantità documentale di riferimento (default `1`).
        list_total_price (float): Prezzo lordo IVA inclusa di listino per la riga sala meeting.
        agreed_total_price (float): Prezzo lordo IVA inclusa concordato/scontato sull'intero periodo `[start_date..end_date]`.
        meeting_room_id (Optional[int]): Eventuale ID catalogo locale `MeetingRoom.id`.
        meeting_room_name_it (str): Nome localizzato italiano dal catalogo locale.
        meeting_room_name_en (str): Nome localizzato inglese dal catalogo locale.
        duration_slot (str): Fascia descrittiva del documento (es. `'Full Day (8 ore)'`).
        layout_name (str): Allestimento richiesto (es. `'a Platea'`, `'a Ferro di Cavallo'`).
        max_occupancy (int): Capienza / numero partecipanti stimati.
        occupancy_details (str): Dettaglio occupazione / allestimento (es. `'30 pax disposti a Platea'`).
        pms_resource_type_id (str): Eventuale `ResourceType.id` esplicito TeamSystem.
        pms_resource_id (str): Eventuale `Resource.id` della sala fisica TeamSystem.
        pms_resource_code (str): Eventuale nome/codice sala fisica TeamSystem (es. `'Sala Julia Sala'`).
        pms_layout_id (str): Eventuale `ResourceLayout.id` TeamSystem (`reservedResourceLayoutId`).
        charge_category_id (str): Eventuale override `chargeCategoryId` (default da `timeConfiguration.chargeCategoryId`).
        rate_id (str): Eventuale override `rateId` (default tariffa `BASE` della struttura).
        master_room_index (Optional[int]): Indice 0-based di una camera della stessa prenotazione da collegare come `masterReservedResourceId`.
        master_reserved_resource_id (str): Eventuale `ReservedResource.id` già esistente da usare come `masterReservedResourceId`.
        stay_note (str): Nota sala `CHECKIN` (Soggiorno / Accoglienza).
        cleaning_note (str): Nota sala `HOUSEKEEPING` (Allestimento / Pulizie).
        meal_note (str): Nota sala `RESTAURANT` (Coffee break / Light lunch / Ristorazione).
    """

    meeting_room_name: str
    start_date: date
    end_date: date
    start_time: str = "09:00"
    end_time: str = "18:00"
    quantity: int = 1
    list_total_price: float = 0.0
    agreed_total_price: float = 0.0
    meeting_room_id: Optional[int] = None
    meeting_room_name_it: str = ""
    meeting_room_name_en: str = ""
    duration_slot: str = ""
    layout_name: str = ""
    max_occupancy: int = 0
    occupancy_details: str = ""
    pms_resource_type_id: str = ""
    pms_resource_id: str = ""
    pms_resource_code: str = ""
    pms_layout_id: str = ""
    charge_category_id: str = ""
    rate_id: str = ""
    master_room_index: Optional[int] = None
    master_reserved_resource_id: str = ""
    stay_note: str = ""
    cleaning_note: str = ""
    meal_note: str = ""

    def __post_init__(self) -> None:
        """Valida i vincoli temporali, orari ed economici della sala meeting (`__post_init__`).

        Raises:
            PmsReservationValidationError: Se le date, gli orari o i prezzi violano i vincoli PMS.
        """
        if self.end_date < self.start_date:
            raise PmsReservationValidationError(
                f"La data di fine ({self.end_date.isoformat()}) della sala '{self.meeting_room_name}' "
                f"non può precedere la data di inizio ({self.start_date.isoformat()})."
            )
        s_norm, e_norm = normalize_pms_time_range(self.start_time, self.end_time)
        object.__setattr__(self, "start_time", s_norm)
        object.__setattr__(self, "end_time", e_norm)
        if float(self.list_total_price) < 0.0 or float(self.agreed_total_price) < 0.0:
            raise PmsReservationValidationError(
                f"Il prezzo della sala '{self.meeting_room_name}' non può essere negativo."
            )
        if self.master_room_index is not None and int(self.master_room_index) < 0:
            raise PmsReservationValidationError(
                "L'indice della camera master collegata alla sala meeting non può essere negativo."
            )

    @property
    def duration_days(self) -> int:
        """Restituisce il numero di giornate inclusive occupate dalla sala (`duration_days`).

        Returns:
            int: Conteggio giornate `(end_date - start_date).days + 1` (`>= 1`).
        """
        return max(1, (self.end_date - self.start_date).days + 1)

    @property
    def agreed_total_price_cents(self) -> int:
        """Restituisce il prezzo totale concordato (lordo IVA) espresso in centesimi interi (`agreed_total_price_cents`).

        Returns:
            int: Importo totale in centesimi (`ROUND_HALF_UP`).
        """
        dec = Decimal(str(max(0.0, float(self.agreed_total_price))))
        return int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @property
    def per_day_agreed_price(self) -> float:
        """Restituisce la tariffa giornaliera lorda concordata della sala (`per_day_agreed_price`).

        Returns:
            float: Importo giornaliero in Euro arrotondato a 2 decimali.
        """
        return round_currency(float(self.agreed_total_price) / self.duration_days)

    @property
    def per_day_agreed_price_cents(self) -> int:
        """Restituisce il `manualPrice` giornaliero lordo TeamSystem in centesimi interi (`per_day_agreed_price_cents`).

        Returns:
            int: Centesimi interi per giornata da inviare in `ReservedResource.manualPrice`.
        """
        dec_cents = Decimal(str(max(0.0, float(self.agreed_total_price)))) * Decimal("100")
        return int((dec_cents / Decimal(self.duration_days)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class PmsTagItem:
    """Rappresenta un tag prenotazione (`Tag`) configurato su TeamSystem PMS (`PmsTagItem`).

    Attributes:
        id (str): Identificativo univoco TeamSystem (`Tag.id`).
        label (str): Etichetta visibile del tag.
        color (str): Colore esadecimale del badge sul PMS.
        order (int): Ordine di visualizzazione.
    """

    id: str
    label: str
    color: str = ""
    order: int = 0


@dataclass(frozen=True)
class PmsCustomerSearchItem:
    """Risultato normalizzato della ricerca anagrafiche clienti/aziende/agenzie su TeamSystem (`PmsCustomerSearchItem`).

    Attributes:
        id (str): ID `Customer.id` su TeamSystem.
        customer_type (str): Tipo anagrafica TeamSystem (`'COMPANY'` o `'PERSON'`).
        name (str): Ragione sociale o nominativo completo.
        first_name (str): Eventuale nome (`PERSON`).
        last_name (str): Eventuale cognome (`PERSON`).
        vat_number (str): Partita IVA.
        fiscal_code (str): Codice Fiscale.
        sdi_code (str): Codice Destinatario SDI.
        pec_email (str): Indirizzo PEC.
        email (str): Indirizzo email principale.
        phone (str): Recapito telefonico principale.
        address (str): Indirizzo sede/residenza.
        postal_code (str): CAP.
        city (str): Comune / Città.
        province (str): Sigla provincia (2 lettere per Italia).
        country_iso (str): Codice ISO-2 nazione (es. `'IT'`).
        split_payment (bool): Flag Scissione Pagamenti PA.
        physical_person (bool): Flag Ditta Individuale / Persona Fisica con P.IVA.
        default_fiscal_type (str): Eventuale documento fiscale predefinito (`'INVOICE'`, `'RECEIPT'`, `'NON_FISCAL'`).
        iata_code (str): Eventuale codice IATA (agenzie / TO).
    """

    id: str
    customer_type: str = "COMPANY"
    name: str = ""
    first_name: str = ""
    last_name: str = ""
    vat_number: str = ""
    fiscal_code: str = ""
    sdi_code: str = ""
    pec_email: str = ""
    email: str = ""
    phone: str = ""
    address: str = ""
    postal_code: str = ""
    city: str = ""
    province: str = ""
    country_iso: str = ""
    split_payment: bool = False
    physical_person: bool = False
    default_fiscal_type: str = ""
    iata_code: str = ""


_VALID_BILLING_TARGETS = frozenset({"COMPANY", "AGENCY", "PERSON"})
_VALID_FISCAL_TYPES = frozenset({"INVOICE", "RECEIPT", "NON_FISCAL"})
_SDI_CODE_RE = re.compile(r"^[A-Za-z0-9]{6,7}$")


@dataclass(frozen=True)
class PmsBillingInfo:
    """Dati di fatturazione strutturati da salvare sull'anagrafica `Customer` TeamSystem (`PmsBillingInfo`).

    Attributes:
        target (str): Soggetto intestatario fatturazione (`'COMPANY'`, `'AGENCY'` o `'PERSON'`).
        name (str): Ragione sociale o denominazione intestatario.
        vat_number (str): Partita IVA (es. `'IT01234567890'` o `'01234567890'`).
        fiscal_code (str): Codice Fiscale (11 cifre o 16 caratteri alfanumerici).
        sdi_code (str): Codice Destinatario SDI (7 caratteri privati, 6 caratteri PA).
        pec_email (str): Indirizzo PEC per fatturazione elettronica (`MailContactType.PEC`).
        email (str): Email ordinaria di fatturazione (`MailContactType.MAIN`).
        phone (str): Recapito telefonico aziendale/fatturazione.
        address (str): Indirizzo completo (via/piazza e civico).
        postal_code (str): CAP.
        city (str): Comune o città.
        province (str): Sigla provincia italiana (2 lettere, es. `'MI'`).
        country_iso (str): Codice ISO-2 nazione (default `'IT'`).
        split_payment (bool): Scissione dei pagamenti PA (art. 17-ter DPR 633/72).
        physical_person (bool): Ditta individuale / persona fisica con Partita IVA.
        default_fiscal_type (Optional[str]): Documento fiscale predefinito (`'INVOICE'`, `'RECEIPT'`, `'NON_FISCAL'`).
        iata_code (str): Eventuale codice IATA (per agenzie/tour operator).
    """

    target: str = "COMPANY"
    name: str = ""
    vat_number: str = ""
    fiscal_code: str = ""
    sdi_code: str = ""
    pec_email: str = ""
    email: str = ""
    phone: str = ""
    address: str = ""
    postal_code: str = ""
    city: str = ""
    province: str = ""
    country_iso: str = "IT"
    split_payment: bool = False
    physical_person: bool = False
    default_fiscal_type: Optional[str] = "INVOICE"
    iata_code: str = ""

    def __post_init__(self) -> None:
        """Valida e normalizza i vincoli di formato essenziali sui dati di fatturazione (`__post_init__`).

        Raises:
            PmsReservationValidationError: Se `target`, `sdi_code` o `default_fiscal_type` non sono validi.
        """
        tgt = str(self.target or "COMPANY").strip().upper()
        if tgt not in _VALID_BILLING_TARGETS:
            raise PmsReservationValidationError(
                f"Intestatario fatturazione non valido ('{self.target}'): atteso COMPANY, AGENCY o PERSON."
            )
        clean_sdi = str(self.sdi_code or "").strip().upper()
        if clean_sdi and not _SDI_CODE_RE.match(clean_sdi):
            raise PmsReservationValidationError(
                f"Codice Destinatario SDI non valido ('{clean_sdi}'): deve contenere 6 o 7 caratteri alfanumerici."
            )
        clean_ft = str(self.default_fiscal_type or "").strip().upper()
        if clean_ft and clean_ft not in _VALID_FISCAL_TYPES:
            raise PmsReservationValidationError(
                f"Tipo documento fiscale predefinito non valido ('{clean_ft}'): atteso INVOICE, RECEIPT o NON_FISCAL."
            )
        object.__setattr__(self, "target", tgt)
        object.__setattr__(self, "name", str(self.name or "").strip())
        object.__setattr__(self, "vat_number", str(self.vat_number or "").strip().upper().replace(" ", ""))
        object.__setattr__(self, "fiscal_code", str(self.fiscal_code or "").strip().upper().replace(" ", ""))
        object.__setattr__(self, "sdi_code", clean_sdi)
        object.__setattr__(self, "pec_email", str(self.pec_email or "").strip())
        object.__setattr__(self, "email", str(self.email or "").strip())
        object.__setattr__(self, "phone", str(self.phone or "").strip())
        object.__setattr__(self, "address", str(self.address or "").strip())
        object.__setattr__(self, "postal_code", str(self.postal_code or "").strip())
        object.__setattr__(self, "city", str(self.city or "").strip())
        object.__setattr__(self, "province", str(self.province or "").strip().upper()[:2])
        object.__setattr__(self, "country_iso", str(self.country_iso or "IT").strip().upper()[:2] or "IT")
        object.__setattr__(self, "split_payment", bool(self.split_payment))
        object.__setattr__(self, "physical_person", bool(self.physical_person))
        object.__setattr__(self, "default_fiscal_type", clean_ft or None)
        object.__setattr__(self, "iata_code", str(self.iata_code or "").strip().upper())

    @property
    def has_any_fiscal_data(self) -> bool:
        """Indica se almeno un dato fiscale o di indirizzo fatturazione è valorizzato (`has_any_fiscal_data`).

        Returns:
            bool: `True` se è presente almeno un dato fiscale/anagrafico utile.
        """
        return bool(
            any(
                str(v or "").strip()
                for v in (
                    self.vat_number,
                    self.fiscal_code,
                    self.sdi_code,
                    self.pec_email,
                    self.email,
                    self.phone,
                    self.address,
                    self.postal_code,
                    self.city,
                    self.province,
                    self.iata_code,
                )
            )
            or self.split_payment
            or self.physical_person
        )

    def to_dict(self) -> dict[str, Any]:
        """Serializza l'oggetto in dizionario JSON-compatibile (`to_dict`).

        Returns:
            dict[str, Any]: Mappa dei campi di fatturazione normalizzati.
        """
        return {
            "target": str(self.target or "COMPANY").strip().upper(),
            "name": str(self.name or "").strip(),
            "vat_number": str(self.vat_number or "").strip().upper().replace(" ", ""),
            "fiscal_code": str(self.fiscal_code or "").strip().upper().replace(" ", ""),
            "sdi_code": str(self.sdi_code or "").strip().upper(),
            "pec_email": str(self.pec_email or "").strip(),
            "email": str(self.email or "").strip(),
            "phone": str(self.phone or "").strip(),
            "address": str(self.address or "").strip(),
            "postal_code": str(self.postal_code or "").strip(),
            "city": str(self.city or "").strip(),
            "province": str(self.province or "").strip().upper()[:2],
            "country_iso": (str(self.country_iso or "IT").strip().upper()[:2] or "IT"),
            "split_payment": bool(self.split_payment),
            "physical_person": bool(self.physical_person),
            "default_fiscal_type": (
                str(self.default_fiscal_type).strip().upper()
                if str(self.default_fiscal_type or "").strip()
                else None
            ),
            "iata_code": str(self.iata_code or "").strip().upper(),
        }

    @classmethod
    def from_dict(cls, raw: Any) -> Optional["PmsBillingInfo"]:
        """Ricostruisce un `PmsBillingInfo` da un dizionario JSON (`from_dict`).

        Args:
            raw (Any): Dizionario sorgente o `None`.

        Returns:
            Optional[PmsBillingInfo]: Istanza validata oppure `None` se vuoto.
        """
        if not isinstance(raw, dict):
            return None
        obj = cls(
            target=str(raw.get("target") or "COMPANY").strip().upper(),
            name=str(raw.get("name") or "").strip(),
            vat_number=str(raw.get("vat_number") or "").strip().upper().replace(" ", ""),
            fiscal_code=str(raw.get("fiscal_code") or "").strip().upper().replace(" ", ""),
            sdi_code=str(raw.get("sdi_code") or "").strip().upper(),
            pec_email=str(raw.get("pec_email") or "").strip(),
            email=str(raw.get("email") or "").strip(),
            phone=str(raw.get("phone") or "").strip(),
            address=str(raw.get("address") or "").strip(),
            postal_code=str(raw.get("postal_code") or "").strip(),
            city=str(raw.get("city") or "").strip(),
            province=str(raw.get("province") or "").strip().upper()[:2],
            country_iso=(str(raw.get("country_iso") or "IT").strip().upper()[:2] or "IT"),
            split_payment=bool(raw.get("split_payment", False)),
            physical_person=bool(raw.get("physical_person", False)),
            default_fiscal_type=(
                str(raw.get("default_fiscal_type")).strip().upper()
                if str(raw.get("default_fiscal_type") or "").strip()
                else None
            ),
            iata_code=str(raw.get("iata_code") or "").strip().upper(),
        )
        return obj if (obj.name or obj.has_any_fiscal_data) else None


@dataclass(frozen=True)
class PmsReservationRequest:
    """Richiesta completa per l'inserimento o aggiornamento di una prenotazione (camere e/o sale meeting) su PMS (`PmsReservationRequest`).

    Attributes:
        document_id (Optional[int]): Identificativo numerico univoco (PK) del documento nel database.
        document_hash (str): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
        source_quote_hash (Optional[str]): Codice hash del preventivo originario da cui deriva la conferma.
        first_name (str): Nome dell'ospite/referente prenotazione.
        last_name (str): Cognome dell'ospite/referente prenotazione.
        email (str): Indirizzo email del referente.
        phone (str): Recapito telefonico del referente.
        check_in (date): Data di arrivo / inizio evento.
        check_out (date): Data di partenza / fine evento (può coincidere con `check_in` per sole sale meeting giornaliere).
        rooms (tuple[PmsRoomReservationItem, ...]): Elenco camere hotel da prenotare (può essere vuoto se `meetings` è popolato).
        rate_plan_name (str): Piano tariffario di riferimento per le camere.
        reservation_note (str): Nota principale prenotazione su TeamSystem.
        deposit_amount (Optional[float]): Importo esplicito della caparra confirmatoria in Euro (opzionale).
        is_group (bool): Indica se la prenotazione da creare su TeamSystem è una prenotazione di Gruppo (`isGroup=true`).
        group_name (Optional[str]): Denominazione del gruppo inviata nel campo `group` di TeamSystem quando `is_group=True`.
        deposit_payment_method (Optional[str]): Modalità di pagamento PMS scelta per la caparra.
        deposit_payment_method_id (Optional[str]): Eventuale `paymentActiveId` univoco TeamSystem per la caparra.
        bill_charges (tuple[PmsBillChargeItem, ...]): Addebiti POS extra da registrare sul conto aperto.
        series_group_id (Optional[int]): ID gruppo opzionale in caso di Serie di Gruppi.
        meetings (tuple[PmsMeetingRoomReservationItem, ...]): Sale meeting (risorse orarie) da inserire sul PMS.
        company_name (Optional[str]): Eventuale ragione sociale Azienda (`Customer` di tipo `COMPANY`) collegata alla prenotazione.
        market_segment_id (Optional[str]): Eventuale `marketSegmentId` TeamSystem associato alla prenotazione.
        allow_meeting_overbooking (bool): Se `True` consente overbooking sulle sale (`overbooking='ALLOW'`); default `False` (`'ERROR'`).
        attach_to_existing_reservation (bool): Se `True` aggancia le sale meeting alla prenotazione PMS esistente `existing_pms_code` via `createReservedResource`.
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
    deposit_amount: Optional[float] = None
    existing_pms_code: Optional[str] = None
    convert_existing_option: bool = False
    payment_card_circuit: Optional[str] = None
    payment_verified_amount: Optional[float] = None
    payment_link_url: Optional[str] = None
    payment_verified_at: Optional[str] = None
    payment_gateway_name: Optional[str] = None
    auto_confirm_deposit: bool = False
    operator_confirmed_fiscal_emission: bool = False
    is_group: bool = False
    group_name: Optional[str] = None
    deposit_payment_method: Optional[str] = None
    deposit_payment_method_id: Optional[str] = None
    bill_charges: tuple["PmsBillChargeItem", ...] = ()
    series_group_id: Optional[int] = None
    meetings: tuple[PmsMeetingRoomReservationItem, ...] = ()
    company_name: Optional[str] = None
    company_id: Optional[str] = None
    agency_id: Optional[str] = None
    agency_name: Optional[str] = None
    agency_iata_code: Optional[str] = None
    booker_differs_from_guest: bool = False
    main_guest_id: Optional[str] = None
    main_guest_first_name: Optional[str] = None
    main_guest_last_name: Optional[str] = None
    main_guest_email: Optional[str] = None
    main_guest_phone: Optional[str] = None
    billing_info: Optional[PmsBillingInfo] = None
    fiscal_type_for_advances: Optional[str] = None
    market_segment_id: Optional[str] = None
    tags_ids: tuple[str, ...] = ()
    voucher: Optional[str] = None
    pa_cig: Optional[str] = None
    pa_cup: Optional[str] = None
    pa_order: Optional[str] = None
    pa_id_documento: Optional[str] = None
    allow_meeting_overbooking: bool = False
    attach_to_existing_reservation: bool = False

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi subito dopo l'inizializzazione di `PmsReservationRequest`.

        Raises:
            PmsReservationValidationError: Se si verifica una condizione di errore gestita da `PmsReservationValidationError`.
        """
        if not self.first_name.strip() or not self.last_name.strip():
            raise PmsReservationValidationError("Nome e Cognome del prenotante/ospite sono obbligatori per l'inserimento nel PMS.")
        if not self.rooms and not self.meetings:
            raise PmsReservationValidationError(
                "Almeno una camera o una sala meeting è richiesta per l'inserimento nel PMS."
            )
        if self.rooms and self.check_out <= self.check_in:
            raise PmsReservationValidationError("La data di partenza deve essere successiva alla data di arrivo.")
        if not self.rooms and self.meetings and self.check_out < self.check_in:
            raise PmsReservationValidationError("La data di fine evento non può precedere la data di inizio.")
        if self.deposit_amount is not None and self.deposit_amount < 0:
            raise PmsReservationValidationError("L'importo della caparra confirmatoria non può essere negativo.")
        if self.attach_to_existing_reservation and not (self.existing_pms_code or "").strip():
            raise PmsReservationValidationError(
                "Per collegare risorse a una prenotazione esistente è necessario indicare il codice prenotazione PMS."
            )
        if self.booker_differs_from_guest:
            has_guest_id = bool(str(self.main_guest_id or "").strip())
            has_guest_name = bool(
                str(self.main_guest_first_name or "").strip()
                and str(self.main_guest_last_name or "").strip()
            )
            if not (has_guest_id or has_guest_name):
                raise PmsReservationValidationError(
                    "Quando l'ospite principale è diverso dal prenotante è necessario indicare Nome e Cognome dell'ospite."
                )
        clean_fta = str(self.fiscal_type_for_advances or "").strip().upper()
        if clean_fta and clean_fta not in _VALID_FISCAL_TYPES:
            raise PmsReservationValidationError(
                f"Tipo documento per acconti non valido ('{clean_fta}'): atteso INVOICE, RECEIPT o NON_FISCAL."
            )

    @property
    def pms_customer_full_name(self) -> str:
        """Restituisce il nominativo completo del referente/prenotante nel formato TeamSystem (`pms_customer_full_name`).

        Returns:
            str: Stringa `COGNOME NOME`.
        """
        return f"{self.last_name.strip()} {self.first_name.strip()}".strip()

    @property
    def pms_main_guest_full_name(self) -> str:
        """Restituisce il nominativo completo dell'ospite principale effettivo (`pms_main_guest_full_name`).

        Quando `booker_differs_from_guest=True` restituisce `main_guest_last_name + main_guest_first_name`;
        altrimenti coincide con `pms_customer_full_name`.

        Returns:
            str: Nominativo completo dell'ospite principale.
        """
        if self.booker_differs_from_guest:
            g_last = str(self.main_guest_last_name or "").strip()
            g_first = str(self.main_guest_first_name or "").strip()
            combined = f"{g_last} {g_first}".strip()
            if combined:
                return combined
        return self.pms_customer_full_name

    def extract_persisted_pms_metadata(self) -> dict[str, Any]:
        """Estrae i metadati PMS avanzati serializzabili sul documento (`extract_persisted_pms_metadata`).

        Consente di preservare azienda, agenzia, ospite diverso dal prenotante, dati di fatturazione,
        segmento mercato, tag, voucher e codici PA tra un'Opzione e la successiva Conferma.

        Returns:
            dict[str, Any]: Dizionario compatto con soli campi valorizzati (vuoto se nessun dato avanzato).
        """
        meta: dict[str, Any] = {}
        for key, val in (
            ("company_id", self.company_id),
            ("company_name", self.company_name),
            ("agency_id", self.agency_id),
            ("agency_name", self.agency_name),
            ("agency_iata_code", self.agency_iata_code),
            ("fiscal_type_for_advances", self.fiscal_type_for_advances),
            ("market_segment_id", self.market_segment_id),
            ("voucher", self.voucher),
            ("pa_cig", self.pa_cig),
            ("pa_cup", self.pa_cup),
            ("pa_order", self.pa_order),
            ("pa_id_documento", self.pa_id_documento),
        ):
            clean = str(val or "").strip()
            if clean:
                meta[key] = clean
        if self.booker_differs_from_guest:
            meta["booker_differs_from_guest"] = True
            for g_key, g_val in (
                ("main_guest_id", self.main_guest_id),
                ("main_guest_first_name", self.main_guest_first_name),
                ("main_guest_last_name", self.main_guest_last_name),
                ("main_guest_email", self.main_guest_email),
                ("main_guest_phone", self.main_guest_phone),
            ):
                clean_g = str(g_val or "").strip()
                if clean_g:
                    meta[g_key] = clean_g
        if self.tags_ids:
            clean_tags = [str(t).strip() for t in self.tags_ids if str(t or "").strip()]
            if clean_tags:
                meta["tags_ids"] = clean_tags
        if self.billing_info is not None and (self.billing_info.name or self.billing_info.has_any_fiscal_data):
            meta["billing_info"] = self.billing_info.to_dict()
        return meta

    @property
    def total_agreed_rooms_amount(self) -> float:
        """Restituisce l'importo totale concordato delle camere hotel (`total_agreed_rooms_amount`).

        Returns:
            float: Somma degli importi camere in Euro.
        """
        return round_currency(sum(r.agreed_total_price for r in self.rooms))

    @property
    def total_agreed_meetings_amount(self) -> float:
        """Restituisce l'importo totale concordato delle sale meeting (`total_agreed_meetings_amount`).

        Returns:
            float: Somma degli importi sale meeting in Euro (IVA inclusa).
        """
        return round_currency(sum(m.agreed_total_price for m in self.meetings))

    @property
    def total_agreed_resources_amount(self) -> float:
        """Restituisce l'importo totale concordato di tutte le risorse native PMS (camere + sale meeting) (`total_agreed_resources_amount`).

        Returns:
            float: Somma di camere e sale meeting in Euro.
        """
        return round_currency(self.total_agreed_rooms_amount + self.total_agreed_meetings_amount)

    @property
    def has_meetings(self) -> bool:
        """Indica se la richiesta include almeno una sala meeting (`has_meetings`).

        Returns:
            bool: `True` se `meetings` contiene almeno un elemento.
        """
        return bool(self.meetings)

    @property
    def is_meeting_only(self) -> bool:
        """Indica se la prenotazione riguarda esclusivamente sale meeting senza camere hotel (`is_meeting_only`).

        Returns:
            bool: `True` se `meetings` è popolato e `rooms` è vuoto.
        """
        return bool(self.meetings and not self.rooms)

    @property
    def effective_deposit_amount(self) -> float:
        """Restituisce l'importo caparra effettivo da registrare sul PMS (`effective_deposit_amount`).

        L'importo esplicito (`deposit_amount`, confermato o inserito dall'operatore tramite il pulsante
        "Inserisci Caparra Confirmatoria") ha priorità sull'importo del pagamento online verificato.

        Returns:
            float: Importo caparra in Euro, `0.0` se nessuna caparra deve essere registrata.
        """
        manual = float(self.deposit_amount or 0.0)
        if manual > 0:
            return round_currency(manual)
        verified = float(self.payment_verified_amount or 0.0)
        if verified > 0:
            return round_currency(verified)
        return 0.0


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
    charges_inserted_count: int = 0
    charges_skipped_count: int = 0
    charges_error_count: int = 0

    def __post_init__(self) -> None:
        """Arricchisce i messaggi di errore di `PmsInsertionResult` con `[file:riga:carattere]` (`__post_init__`)."""
        if not self.success and self.message:
            from core.error_location import ensure_error_message_with_location

            enriched = ensure_error_message_with_location(self.message, skip_files=(__file__,))
            if enriched != self.message:
                object.__setattr__(self, "message", enriched)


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
class PmsBillChargeItem:
    """Singolo addebito manuale/POS da inserire sul conto di una prenotazione PMS (`PmsBillChargeItem`).

    Attributes:
        charge_category_name (str): Nome della categoria di addebito (`ChargeCategory`, es. `'Colazione Extra'`, `'Servizi'`).
        description (str): Descrizione visibile in conto (es. `'Colazione Extra'`, `'Room Service BB'`).
        unit_price_eur (float): Prezzo unitario in Euro (convertito in centesimi interi lato PMS).
        quantity (int): Quantità intera da addebitare (`>= 1`).
        competence_date (Optional[date]): Data di competenza contabile (`YYYY-MM-DD`, clamped a `[check_in, check_out]`).
        currency (str): Codice valuta ISO (default `'EUR'`).
        room_number (str): Numero camera per diagnostica e riepilogo operatore.
        reservation_id (str): ID interno GraphQL della prenotazione padre su TeamSystem (`Reservation.id`).
        reserved_resource_id (str): ID interno GraphQL dell'alloggio prenotato (`ReservedResource.id`).
        reservation_code (str): Eventuale codice prenotazione leggibile (es. `'25151'`) per fallback ricerca.
        booker_name (str): Nominativo prenotante/ospite per diagnostica.
    """

    charge_category_name: str
    description: str
    unit_price_eur: float
    quantity: int = 1
    competence_date: Optional[date] = None
    currency: str = "EUR"
    room_number: str = ""
    reservation_id: str = ""
    reserved_resource_id: str = ""
    reservation_code: str = ""
    booker_name: str = ""
    charge_category_id: str = ""
    vat_id: str = ""
    pms_product_id: str = ""
    target_room_index: Optional[int] = None
    dedupe_scope: str = "exact"

    @property
    def total_eur(self) -> float:
        """Restituisce l'importo totale della riga di addebito in Euro (`total_eur`).

        Returns:
            float: Totale arrotondato a 2 decimali (`unit_price_eur * quantity`).
        """
        return round_currency(float(self.unit_price_eur) * max(1, int(self.quantity)))


@dataclass(frozen=True)
class PmsBillChargeOutcome:
    """Esito puntuale dell'inserimento di un singolo addebito sul conto PMS (`PmsBillChargeOutcome`).

    Attributes:
        room_number (str): Numero camera associato all'addebito.
        description (str): Descrizione dell'addebito elaborato.
        charge_category_name (str): Categoria/reparto di addebito richiesta o risolta.
        quantity (int): Quantità elaborata.
        unit_price_eur (float): Prezzo unitario in Euro.
        total_eur (float): Totale addebito in Euro.
        status (str): Esito (`'INSERTED'`, `'SKIPPED_DUPLICATE'`, `'DELETED'`, `'NOT_FOUND'`, `'ERROR'`).
        production_id (Optional[str]): ID della `Production` creata, rimossa o già esistente sul PMS.
        bill_id (Optional[str]): ID del conto (`Bill`) di destinazione.
        source (str): Canale utilizzato (`'graphql_direct'`, `'graphql_page'`, `'dom_fallback'`, `'skipped'`, `'error'`).
        message (str): Messaggio diagnostico o di conferma in italiano.
    """

    room_number: str
    description: str
    charge_category_name: str
    quantity: int
    unit_price_eur: float
    total_eur: float
    status: str
    production_id: Optional[str] = None
    bill_id: Optional[str] = None
    source: str = "graphql_direct"
    message: str = ""


@dataclass(frozen=True)
class PmsBillChargesBatchResult:
    """Esito aggregato di un lotto di addebiti su conti prenotazione PMS (`PmsBillChargesBatchResult`).

    Attributes:
        success (bool): `True` se nessun addebito ha prodotto errori bloccanti (`error_count == 0`).
        inserted_count (int): Numero di addebiti inseriti effettivamente sul PMS.
        deleted_count (int): Numero di addebiti rimossi effettivamente dal PMS.
        skipped_duplicate_count (int): Numero di addebiti già presenti sul conto PMS e saltati per idempotenza.
        error_count (int): Numero di addebiti non riusciti.
        items (tuple[PmsBillChargeOutcome, ...]): Dettaglio riga per riga degli esiti.
        error_message (Optional[str]): Eventuale errore globale del batch.
        execution_time_sec (float): Tempo totale di esecuzione in secondi.
    """

    success: bool
    inserted_count: int = 0
    deleted_count: int = 0
    skipped_duplicate_count: int = 0
    error_count: int = 0
    items: tuple[PmsBillChargeOutcome, ...] = ()
    error_message: Optional[str] = None
    execution_time_sec: float = 0.0


@dataclass(frozen=True)
class RawPmsDailyCharge:
    """Riga addebito giornaliero estratta in sola lettura dai conti PMS (`RawPmsDailyCharge`).

    Attributes:
        production_id (str): Identificativo univoco della `Production` sul PMS.
        bill_id (str): Identificativo del conto (`Bill`) a cui è allocato l'addebito.
        bill_category (str): Categoria conto (`MAIN`, `EXTRA`, `WALKIN`, `CASHDESK`, ecc.).
        bill_description (str): Etichetta o numero descrittivo del conto.
        is_bill_open (bool): `True` se il conto è ancora aperto (`open=True` e `documentId` vuoto).
        bill_document_id (str): Eventuale ID documento fiscale/chiusura associato al conto.
        bill_document_number (str): Numero/sigla grezza del documento fiscale PMS (es. `'S 5159 2026'`, `'F 2005 2026'`).
        bill_document_fiscal_type (str): Tipo fiscale esposto dal PMS (`'RECEIPT'`, `'INVOICE'`, `'CREDIT_NOTE'`, `'NON_FISCAL'`).
        bill_document_label (str): Sigla compatta formattata in italiano (es. `'SC5159/2026'`, `'FT2005/2026'`).
        bill_owner_name (str): Nominativo dell'intestatario del conto.
        reservation_id (str): ID interno della prenotazione padre (`Reservation.id`), se presente.
        reservation_code (str): Codice prenotazione leggibile dagli operatori.
        reserved_resource_id (str): ID interno dell'alloggio (`ReservedResource.id`), se presente.
        room_number (str): Numero/codice camera risolto (`101`, `205`, ecc. oppure `Passante`).
        guest_name (str): Nominativo ospite/referente della prenotazione o conto.
        stay_phase (str): Fase soggiorno (`CHECKIN`, `CHECKOUT`, `RESERVATION`, `WALKIN`).
        charge_date (str): Data di competenza dell'addebito (`YYYY-MM-DD`).
        hotel_date (str): Data alberghiera PMS di registrazione (`YYYY-MM-DD`).
        description (str): Descrizione dell'addebito inserita sul conto.
        quantity (int): Quantità intera dell'addebito.
        unit_amount_cents (int): Importo unitario in centesimi interi.
        total_cents (int): Importo totale riga in centesimi interi.
        currency (str): Codice valuta ISO (default `'EUR'`).
        manual (bool): `True` se riga inserita manualmente o da POS.
        charge_category_id (str): ID della `ChargeCategory` (reparto) assegnata sul PMS.
        charge_category_name (str): Nome leggibile del reparto assegnato sul PMS.
        stay_included (bool): Flag di categoria pernottamento/camera base.
        city_tax (bool): Flag di categoria tassa di soggiorno.
        vat_id (str): ID aliquota IVA associata.
        vat_code (str): Codice aliquota IVA associata.
        vat_rate (Optional[float]): Aliquota percentuale IVA normalizzata (`10.0`, `22.0`, `0.0`).
        point_of_sale_bill_id (str): Eventuale ID conto POS esterno collegato.
    """

    production_id: str
    bill_id: str = ""
    bill_category: str = ""
    bill_description: str = ""
    is_bill_open: bool = True
    bill_document_id: str = ""
    bill_document_number: str = ""
    bill_document_fiscal_type: str = ""
    bill_document_label: str = ""
    bill_owner_name: str = ""
    reservation_id: str = ""
    reservation_code: str = ""
    reserved_resource_id: str = ""
    room_number: str = ""
    guest_name: str = ""
    stay_phase: str = ""
    charge_date: str = ""
    hotel_date: str = ""
    description: str = ""
    quantity: int = 1
    unit_amount_cents: int = 0
    total_cents: int = 0
    currency: str = "EUR"
    manual: bool = True
    charge_category_id: str = ""
    charge_category_name: str = ""
    stay_included: bool = False
    city_tax: bool = False
    vat_id: str = ""
    vat_code: str = ""
    vat_rate: Optional[float] = None
    point_of_sale_bill_id: str = ""


@dataclass(frozen=True)
class RawPmsDailyChargesSnapshot:
    """Istantanea read-only degli addebiti non-soggiorno estratti dal PMS per una giornata (`RawPmsDailyChargesSnapshot`).

    Attributes:
        target_date (date): Data di competenza filtrata (`production.date == target_date`).
        hotel_date (Optional[date]): Data alberghiera corrente rilevata da `CashDesks`, se disponibile.
        charges (tuple[RawPmsDailyCharge, ...]): Elenco deduplicato degli addebiti non-soggiorno trovati.
        source (str): Canale di estrazione (`'graphql_direct'`, `'playwright_graphql'`).
        reservations_scanned (int): Numero di prenotazioni ispezionate.
        bills_scanned (int): Numero di conti ispezionati (aperti e chiusi).
        warnings (tuple[str, ...]): Eventuali avvisi non bloccanti emessi durante la lettura.
    """

    target_date: date
    hotel_date: Optional[date] = None
    charges: tuple[RawPmsDailyCharge, ...] = ()
    source: str = "graphql_direct"
    reservations_scanned: int = 0
    bills_scanned: int = 0
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class RawPmsDailyChargesRangeSnapshot:
    """Istantanea read-only degli addebiti non-soggiorno estratti dal PMS per un intervallo di date (`RawPmsDailyChargesRangeSnapshot`).

    Attributes:
        start_date (date): Data iniziale inclusa dell'intervallo estratto.
        end_date (date): Data finale inclusa dell'intervallo estratto.
        hotel_date (Optional[date]): Data alberghiera corrente rilevata da `CashDesks`, se disponibile.
        charges_by_date (dict[str, tuple[RawPmsDailyCharge, ...]]): Mappa `YYYY-MM-DD -> tuple[RawPmsDailyCharge, ...]`.
        source (str): Canale di estrazione (`'graphql_direct'`, `'playwright_graphql'`, `'http'`).
        reservations_scanned (int): Numero totale di prenotazioni ispezionate nell'intervallo.
        bills_scanned (int): Numero totale di conti ispezionati nell'intervallo.
        warnings (tuple[str, ...]): Eventuali avvisi non bloccanti emessi durante la lettura.
    """

    start_date: date
    end_date: date
    hotel_date: Optional[date] = None
    charges_by_date: dict[str, tuple[RawPmsDailyCharge, ...]] = field(default_factory=dict)
    source: str = "graphql_direct"
    reservations_scanned: int = 0
    bills_scanned: int = 0
    warnings: tuple[str, ...] = ()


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
        metadata (tuple[tuple[str, str], ...]): Coppie chiave/valore opzionali con metadati del provider.
    """

    provider: str
    display_name: str
    supports_reservation_insert: bool = True
    supports_option_expiration: bool = False
    supports_cruscotto: bool = False
    supports_housekeeping: bool = False
    supports_availability_scrape: bool = False
    metadata: tuple[tuple[str, str], ...] = ()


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
        forecast_raw_reserved_resources (Optional[list[dict[str, Any]]]): Risorse grezze dell'intervallo forecast (7 giorni successivi).
        source_mode (str): Canale utilizzato per l'estrazione (`graphql` o `dom`).
    """

    query_date: date
    service_date: Optional[date] = None
    resources: list[RawCruscottoResource] = field(default_factory=list)
    raw_reserved_resources: list[dict[str, Any]] = field(default_factory=list)
    next_day_raw_reserved_resources: Optional[list[dict[str, Any]]] = None
    forecast_raw_reserved_resources: Optional[list[dict[str, Any]]] = None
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
    daily_prices: tuple[tuple[str, float], ...] = ()

    def __post_init__(self) -> None:
        """Normalizza `daily_prices` in coppie ordinate `(YYYY-MM-DD, eur)`."""
        entries: dict[str, float] = {}
        raw = self.daily_prices or ()
        items = raw.items() if isinstance(raw, dict) else raw
        for item in items:
            day_raw: Any = None
            price_raw: Any = None
            if isinstance(item, dict):
                day_raw = item.get("day") or item.get("date")
                price_raw = item.get("price") if "price" in item else item.get("price_eur")
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                day_raw, price_raw = item[0], item[1]
            if day_raw is None or price_raw is None:
                continue
            day_s = day_raw.isoformat() if isinstance(day_raw, date) else str(day_raw).strip()[:10]
            try:
                date.fromisoformat(day_s)
                entries[day_s] = round_currency(max(0.0, float(price_raw)))
            except (TypeError, ValueError):
                continue
        object.__setattr__(self, "daily_prices", tuple(sorted(entries.items(), key=lambda pair: pair[0])))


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

    def insert_bill_charges(
        self,
        charges: list[PmsBillChargeItem],
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsBillChargesBatchResult:
        """Inserisce un lotto di addebiti manuali/extra sui conti delle prenotazioni PMS (`insert_bill_charges`).

        Args:
            charges (list[PmsBillChargeItem]): Elenco degli addebiti da registrare sui conti aperti.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per l'avanzamento.

        Returns:
            PmsBillChargesBatchResult: Esito dettagliato del batch con conteggi inseriti, duplicati saltati ed errori.
        """
        return PmsBillChargesBatchResult(
            success=False,
            error_count=len(charges),
            error_message=f"{self.provider_name} non supporta l'inserimento addebiti sui conti.",
        )

    def delete_bill_charges(
        self,
        charges: list[PmsBillChargeItem],
        progress_cb: Optional[PmsProgressCallback] = None,
    ) -> PmsBillChargesBatchResult:
        """Rimuove un lotto di addebiti manuali/extra dai conti aperti delle prenotazioni PMS (`delete_bill_charges`).

        Args:
            charges (list[PmsBillChargeItem]): Elenco degli addebiti da rimuovere dai conti aperti.
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per l'avanzamento.

        Returns:
            PmsBillChargesBatchResult: Esito dettagliato del batch con conteggi rimossi ed errori.
        """
        return PmsBillChargesBatchResult(
            success=False,
            error_count=len(charges),
            error_message=f"{self.provider_name} non supporta la rimozione addebiti dai conti.",
        )

    def fetch_active_payment_methods(
        self,
        *,
        force_refresh: bool = False,
        unattended: Optional[bool] = None,
        allow_browser_refresh: bool = True,
    ) -> list[dict[str, Any]]:
        """Recupera le modalità di pagamento attive configurate nel PMS (`fetch_active_payment_methods`).

        Args:
            force_refresh (bool): Se `True`, ignora eventuali cache in memoria.
            unattended (Optional[bool]): Se `True`, opera in modalità non presidiata senza aprire browser interattivo.
            allow_browser_refresh (bool): Se `False`, utilizza esclusivamente Layer 1 HTTP diretto con token in cache.

        Returns:
            list[dict[str, Any]]: Elenco di dizionari normalizzati (`id`, `name`, `payment_type_code`, `sign`).
        """
        return []

    def fetch_pos_catalog(
        self,
        force_refresh: bool = False,
        unattended: Optional[bool] = None,
        allow_browser_refresh: bool = True,
    ) -> PmsPosCatalog:
        """Restituisce il catalogo POS (reparti e articoli predefiniti) configurato sul PMS (`fetch_pos_catalog`) di `BasePmsClient`.

        Args:
            force_refresh (bool): Se `True`, forza la sincronizzazione live dal PMS ignorando la cache.
            unattended (Optional[bool]): Se `True`, esegue senza aprire il browser interattivo.
            allow_browser_refresh (bool): Se `False`, utilizza esclusivamente Layer 1 HTTP diretto con token in cache.

        Returns:
            PmsPosCatalog: Istanza di `PmsPosCatalog` (vuota se il provider non supporta la sincronizzazione POS).
        """
        return PmsPosCatalog()

    def get_capabilities(self) -> PmsCapabilities:
        """Restituisce il descrittore delle capacità supportate dal provider PMS (`get_capabilities`) di `BasePmsClient`.

        Returns:
            PmsCapabilities: Istanza di `PmsCapabilities` con le funzionalità abilitate per questo adattatore.
        """
        return PmsCapabilities(
            provider=self.provider_name.lower(),
            display_name=self.provider_name,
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
