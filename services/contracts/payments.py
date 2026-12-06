"""Modulo `services/contracts/payments.py` dedicato a pagamenti (dell'applicazione PaoloSoft)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
import re
from typing import Any, Callable, Optional
import unicodedata

from core.exceptions import PaymentLinkValidationError

TEYA_MERCHANT_REFERENCE_MAX_LEN: int = 60

ITALIAN_MONTH_NAMES: tuple[str, ...] = (
    "",
    "Gennaio",
    "Febbraio",
    "Marzo",
    "Aprile",
    "Maggio",
    "Giugno",
    "Luglio",
    "Agosto",
    "Settembre",
    "Ottobre",
    "Novembre",
    "Dicembre",
)

ITALIAN_MONTH_SHORT_NAMES: tuple[str, ...] = (
    "",
    "Gen",
    "Feb",
    "Mar",
    "Apr",
    "Mag",
    "Giu",
    "Lug",
    "Ago",
    "Set",
    "Ott",
    "Nov",
    "Dic",
)

DEFAULT_LEGACY_PAYMENT_DESCRIPTION_TEMPLATE: str = (
    "Soggiorno in {room_name} dal {check_in} al {check_out}, {guest_name}"
)
DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE: str = (
    "{room_code} {stay_range} {last_name}"
)

PAYMENT_DESCRIPTION_PRESETS: tuple[tuple[str, str], ...] = (
    (
        "Compatto Teya consigliato (es. DLX dal 6 al 12 Dicembre Rossi)",
        "{room_code} {stay_range} {last_name}",
    ),
    (
        "Giorno e Mese espliciti (es. DLX dal 6 al 12 Dicembre Rossi)",
        "{room_code} dal {check_in_day} al {check_out_day} {check_out_month} {last_name}",
    ),
    (
        "Compatto con Mese abbreviato e Ospite (es. DLX dal 6 al 12 Dic Mario Rossi)",
        "{room_code} {stay_range_short} {guest_name}",
    ),
    (
        "Nome camera esteso senza simboli (es. Deluxe dal 6 al 12 Dicembre Rossi)",
        "{room_name} {stay_range} {last_name}",
    ),
    (
        "Con Riferimento Preventivo (es. Q2026-0001 DLX dal 6 al 12 Dic Rossi)",
        "{quote_ref} {room_code} {stay_range_short} {last_name}",
    ),
    (
        "Classico legacy con date numeriche (contiene / e ,)",
        DEFAULT_LEGACY_PAYMENT_DESCRIPTION_TEMPLATE,
    ),
)

PAYMENT_DESCRIPTION_PLACEHOLDERS: tuple[tuple[str, str], ...] = (
    ("{room_code}", "Codice breve camera senza simboli (es. DLX, STD, JSUIT)"),
    ("{room_name}", "Nome camera completo (es. Deluxe)"),
    ("{stay_range}", "Intervallo date testuale senza / (es. dal 6 al 12 Dicembre)"),
    ("{stay_range_short}", "Intervallo date breve (es. dal 6 al 12 Dic)"),
    ("{check_in_day}", "Giorno arrivo senza zero (es. 6)"),
    ("{check_out_day}", "Giorno partenza senza zero (es. 12)"),
    ("{check_in_month}", "Mese arrivo in italiano (es. Dicembre)"),
    ("{check_out_month}", "Mese partenza in italiano (es. Dicembre)"),
    ("{check_in_month_short}", "Mese arrivo abbreviato (es. Dic)"),
    ("{check_out_month_short}", "Mese partenza abbreviato (es. Dic)"),
    ("{check_in_year}", "Anno arrivo 4 cifre (es. 2026)"),
    ("{check_out_year}", "Anno partenza 4 cifre (es. 2026)"),
    ("{check_in_text}", "Data arrivo testuale senza / (es. 6 Dicembre)"),
    ("{check_out_text}", "Data partenza testuale senza / (es. 12 Dicembre)"),
    ("{check_in_dash}", "Data arrivo con trattini (es. 06-12-2026)"),
    ("{check_out_dash}", "Data partenza con trattini (es. 12-12-2026)"),
    ("{last_name}", "Solo cognome ospite (es. Rossi)"),
    ("{first_name}", "Solo nome ospite (es. Mario)"),
    ("{guest_name}", "Nome e cognome ospite (es. Mario Rossi)"),
    ("{quote_ref}", "Codice preventivo/documento (es. Q2026-0001)"),
    ("{check_in}", "Data arrivo classica con / (es. 06/12/2026)"),
    ("{check_out}", "Data partenza classica con / (es. 12/12/2026)"),
)

_TEYA_DISALLOWED_CHARS_RE = re.compile(r"[^A-Za-z0-9 \-]")
_DIGIT_SLASH_RE = re.compile(r"(?<=\d)/(?=\d)")
_MULTI_SPACE_RE = re.compile(r"\s+")
_MULTI_HYPHEN_RE = re.compile(r"\s*-\s*-+\s*")
_NON_ALNUM_RE = re.compile(r"[^A-Za-z0-9]+")


class _SafeFormatDict(dict):
    """Dizionario di formattazione tollerante che lascia invariati eventuali segnaposto sconosciuti (`_SafeFormatDict`)."""

    def __missing__(self, key: str) -> str:
        """Restituisce il segnaposto originale tra parentesi graffe se la chiave non esiste (`__missing__`).

        Args:
            key (str): Nome della chiave mancante nel modello testuale.

        Returns:
            str: Stringa `'{key}'` invariata per evitare `KeyError`.
        """
        return "{" + str(key) + "}"


def _strip_accents_ascii(text: str) -> str:
    """Converte lettere accentate e diacritici Unicode nei corrispondenti caratteri ASCII (`_strip_accents_ascii`).

    Args:
        text (str): Stringa testuale sorgente.

    Returns:
        str: Stringa normalizzata senza segni diacritici.
    """
    normalized = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def _compact_pms_code_for_reference(raw_code: str) -> str:
    """Normalizza un codice PMS camera in una sigla compatta alfanumerica senza simboli (`_compact_pms_code_for_reference`).

    Args:
        raw_code (str): Codice PMS grezzo (es. `'DLX_MAT'`, `'STD_MAT'`, `'JSUIT'`).

    Returns:
        str: Sigla breve alfanumerica maiuscola (es. `'DLX'`, `'STD'`, `'JSUIT'`).
    """
    clean = _strip_accents_ascii(raw_code).strip().upper()
    if not clean:
        return ""
    for suffix in ("_MAT", "_TWN", "_DBL", "_SGL"):
        if clean.endswith(suffix) and len(clean) > len(suffix) + 1:
            clean = clean[: -len(suffix)]
            break
    return _NON_ALNUM_RE.sub("", clean)


def resolve_room_short_code(
    room_name: str,
    pms_room_code: Optional[str] = None,
) -> str:
    """Risolve la sigla breve alfanumerica della camera (es. `'DLX'`, `'STD'`, `'JSUIT'`) per causali compatte (`resolve_room_short_code`).

    Utilizza nell'ordine il `pms_room_code` configurato sulla tipologia camera, le regole
    del profilo struttura (`PropertyProfile.pms_room_rules`) e infine un'abbreviazione
    pulita del nome camera priva di caratteri speciali.

    Args:
        room_name (str): Nome visualizzato della camera (es. `'Deluxe'`, `'Standard'`).
        pms_room_code (Optional[str]): Eventuale codice PMS associato al record `RoomType`.

    Returns:
        str: Sigla breve alfanumerica senza simboli (es. `'DLX'`), oppure `'CAM'` se vuota.
    """
    if pms_room_code and str(pms_room_code).strip():
        compacted = _compact_pms_code_for_reference(str(pms_room_code))
        if compacted:
            return compacted

    norm_name = _strip_accents_ascii(room_name).strip().lower()
    if norm_name:
        try:
            from core.property_profile import get_property_profile

            profile = get_property_profile()
            matched_codes: list[str] = []
            for rule in getattr(profile, "pms_room_rules", ()):
                if any(ex in norm_name for ex in getattr(rule, "exclude_keywords", ())):
                    continue
                if any(kw in norm_name for kw in getattr(rule, "keywords", ())):
                    if any(
                        ex_code in matched_codes
                        for ex_code in getattr(rule, "exclude_if_candidate_present", ())
                    ):
                        continue
                    matched_codes.append(rule.code)
            if matched_codes:
                compacted = _compact_pms_code_for_reference(matched_codes[0])
                if compacted:
                    return compacted
        except Exception:
            pass

        tokens = [
            tok
            for tok in re.findall(r"[A-Za-z0-9]+", _strip_accents_ascii(room_name))
            if tok.lower() not in ("camera", "room", "stanza", "di", "con", "per", "the")
        ]
        if tokens:
            first = tokens[0].upper()
            return first[:6] if len(first) <= 6 else first[:4]

    return "CAM"


def sanitize_payment_reference(
    text: str,
    *,
    max_len: int = TEYA_MERCHANT_REFERENCE_MAX_LEN,
) -> str:
    """Sanitizza e tronca una causale di pagamento rendendola pienamente conforme ai vincoli API Teya (`sanitize_payment_reference`).

    Converte gli slash tra cifre (`25/12/2026` -> `25-12-2026`), rimuove diacritici e
    caratteri speciali non alfanumerici (come `/`, `,`, `:`, `;`, `&`, apostrofi, simboli),
    comprime gli spazi multipli e limita la lunghezza al tetto massimo (`60` caratteri per Teya).

    Args:
        text (str): Causale o riferimento pagamento da ripulire.
        max_len (int): Lunghezza massima consentita (default `60`).

    Returns:
        str: Causale pulita, priva di caratteri speciali e lunga al massimo `max_len` caratteri.
    """
    raw = _strip_accents_ascii(text).strip()
    if not raw:
        return ""
    # Converte le date con slash (`25/12/2026`) in formato con trattino (`25-12-2026`)
    cleaned = _DIGIT_SLASH_RE.sub("-", raw)
    # Sostituisce ogni altro carattere speciale non sicuro con uno spazio
    cleaned = _TEYA_DISALLOWED_CHARS_RE.sub(" ", cleaned)
    cleaned = _MULTI_HYPHEN_RE.sub("-", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned).strip(" -")
    limit = max(1, int(max_len))
    if len(cleaned) <= limit:
        return cleaned
    truncated = cleaned[:limit].rstrip(" -")
    # Se possibile tronca al confine parola senza perdere troppo testo
    last_space = truncated.rfind(" ")
    if last_space >= max(12, limit - 15):
        truncated = truncated[:last_space].rstrip(" -")
    return truncated


def validate_payment_reference_for_teya(
    text: str,
    *,
    max_len: int = TEYA_MERCHANT_REFERENCE_MAX_LEN,
) -> tuple[bool, list[str]]:
    """Verifica se una causale rispetta i vincoli Teya Pay-by-Link (<= 60 caratteri e zero caratteri speciali) (`validate_payment_reference_for_teya`).

    Args:
        text (str): Causale da validare.
        max_len (int): Soglia massima caratteri ammessa da Teya (default `60`).

    Returns:
        tuple[bool, list[str]]: Coppia `(is_valid, warnings)` con eventuali motivi di non conformità.
    """
    raw = str(text or "").strip()
    issues: list[str] = []
    if not raw:
        issues.append("causale vuota")
        return False, issues
    if len(raw) > max_len:
        issues.append(f"supera il limite di {max_len} caratteri ({len(raw)}/{max_len})")
    bad_chars: list[str] = []
    for ch in raw:
        if _TEYA_DISALLOWED_CHARS_RE.match(ch):
            if ch not in bad_chars:
                bad_chars.append(ch)
    if bad_chars:
        preview_chars = " ".join(bad_chars[:6])
        issues.append(f"contiene caratteri speciali ({preview_chars})")
    return len(issues) == 0, issues


def _coerce_date_value(value: Any) -> Optional[date]:
    """Converte un oggetto `date`, `datetime`, `QDate` o stringa `dd/MM/yyyy`/`YYYY-MM-DD` in `datetime.date` (`_coerce_date_value`).

    Args:
        value (Any): Valore data sorgente.

    Returns:
        Optional[date]: Istanza `datetime.date` oppure `None` se non interpretabile.
    """
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    to_py = getattr(value, "toPyDate", None)
    if callable(to_py):
        try:
            py_d = to_py()
            if isinstance(py_d, date):
                return py_d
        except Exception:
            pass
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    return None


def _split_guest_name(
    guest_name: str,
    first_name: str = "",
    last_name: str = "",
) -> tuple[str, str, str]:
    """Estrae nome, cognome e nominativo completo dell'ospite (`_split_guest_name`).

    Args:
        guest_name (str): Nominativo completo eventuale.
        first_name (str): Nome esplicito opzionale.
        last_name (str): Cognome esplicito opzionale.

    Returns:
        tuple[str, str, str]: Tripla `(first_name, last_name, full_guest_name)`.
    """
    fn = str(first_name or "").strip()
    ln = str(last_name or "").strip()
    full = str(guest_name or "").strip()
    if not full:
        full = f"{fn} {ln}".strip()
    if not fn and not ln and full:
        parts = full.split()
        if len(parts) == 1:
            ln = parts[0]
            fn = parts[0]
        else:
            fn = parts[0]
            ln = " ".join(parts[1:])
    elif not ln and fn:
        ln = fn
    elif not fn and ln:
        fn = ln
    if not full:
        full = "Ospite"
        fn = "Ospite"
        ln = "Ospite"
    return fn, ln, full


def format_payment_reference_template(
    template: Optional[str],
    *,
    room_name: str = "Camera",
    room_code: Optional[str] = None,
    pms_room_code: Optional[str] = None,
    check_in: Any = None,
    check_out: Any = None,
    guest_name: str = "",
    first_name: str = "",
    last_name: str = "",
    quote_ref: str = "",
    sanitize_for_gateway: bool = False,
    max_len: int = TEYA_MERCHANT_REFERENCE_MAX_LEN,
) -> str:
    """Compila un modello di causale pagamento supportando segnaposto puliti senza caratteri speciali (`format_payment_reference_template`).

    Args:
        template (Optional[str]): Modello testuale configurato in Impostazioni (es. `'{room_code} {stay_range} {last_name}'`).
        room_name (str): Nome esteso della tipologia camera.
        room_code (Optional[str]): Eventuale codice breve esplicito camera (es. `'DLX'`).
        pms_room_code (Optional[str]): Eventuale codice PMS configurato sul `RoomType` (es. `'DLX_MAT'`).
        check_in (Any): Data di check-in (`date`, `datetime`, `QDate` o stringa).
        check_out (Any): Data di check-out (`date`, `datetime`, `QDate` o stringa).
        guest_name (str): Nominativo completo ospite.
        first_name (str): Nome ospite.
        last_name (str): Cognome ospite.
        quote_ref (str): Riferimento preventivo/documento (es. `'Q2026-0001'`).
        sanitize_for_gateway (bool): Se `True`, applica anche `sanitize_payment_reference` con taglio a `max_len`.
        max_len (int): Lunghezza massima per la sanitizzazione opzionale (default `60`).

    Returns:
        str: Causale finale pronta per la UI o il gateway di pagamento.
    """
    eff_template = str(template or "").strip() or DEFAULT_LEGACY_PAYMENT_DESCRIPTION_TEMPLATE
    eff_room_name = str(room_name or "").strip() or "Camera"
    eff_room_code = (
        _compact_pms_code_for_reference(str(room_code))
        if room_code and str(room_code).strip()
        else resolve_room_short_code(eff_room_name, pms_room_code=pms_room_code)
    )
    fn, ln, full_guest = _split_guest_name(guest_name, first_name=first_name, last_name=last_name)

    cin_d = _coerce_date_value(check_in)
    cout_d = _coerce_date_value(check_out)

    if cin_d is not None:
        cin_day = str(cin_d.day)
        cin_day_2 = f"{cin_d.day:02d}"
        cin_month = ITALIAN_MONTH_NAMES[cin_d.month]
        cin_month_short = ITALIAN_MONTH_SHORT_NAMES[cin_d.month]
        cin_year = str(cin_d.year)
        cin_slash = cin_d.strftime("%d/%m/%Y")
        cin_dash = cin_d.strftime("%d-%m-%Y")
        cin_text = f"{cin_day} {cin_month}"
    else:
        cin_slash = str(check_in or "").strip()
        cin_dash = cin_slash.replace("/", "-")
        cin_day = cin_day_2 = cin_month = cin_month_short = cin_year = ""
        cin_text = cin_dash

    if cout_d is not None:
        cout_day = str(cout_d.day)
        cout_day_2 = f"{cout_d.day:02d}"
        cout_month = ITALIAN_MONTH_NAMES[cout_d.month]
        cout_month_short = ITALIAN_MONTH_SHORT_NAMES[cout_d.month]
        cout_year = str(cout_d.year)
        cout_slash = cout_d.strftime("%d/%m/%Y")
        cout_dash = cout_d.strftime("%d-%m-%Y")
        cout_text = f"{cout_day} {cout_month}"
    else:
        cout_slash = str(check_out or "").strip()
        cout_dash = cout_slash.replace("/", "-")
        cout_day = cout_day_2 = cout_month = cout_month_short = cout_year = ""
        cout_text = cout_dash

    if cin_d is not None and cout_d is not None:
        if cin_d.month == cout_d.month and cin_d.year == cout_d.year:
            stay_range = f"dal {cin_day} al {cout_day} {cout_month}"
            stay_range_short = f"dal {cin_day} al {cout_day} {cout_month_short}"
        else:
            stay_range = f"dal {cin_day} {cin_month} al {cout_day} {cout_month}"
            stay_range_short = f"dal {cin_day} {cin_month_short} al {cout_day} {cout_month_short}"
    elif cin_text and cout_text:
        stay_range = f"dal {cin_text} al {cout_text}"
        stay_range_short = stay_range
    else:
        stay_range = cin_text or cout_text
        stay_range_short = stay_range

    values = _SafeFormatDict(
        room_code=eff_room_code,
        room_pms_code=eff_room_code,
        room_name=eff_room_name,
        stay_range=stay_range,
        stay_range_short=stay_range_short,
        check_in=cin_slash,
        check_out=cout_slash,
        check_in_dash=cin_dash,
        check_out_dash=cout_dash,
        check_in_text=cin_text,
        check_out_text=cout_text,
        check_in_day=cin_day,
        check_out_day=cout_day,
        check_in_day_2=cin_day_2,
        check_out_day_2=cout_day_2,
        check_in_month=cin_month,
        check_out_month=cout_month,
        check_in_month_short=cin_month_short,
        check_out_month_short=cout_month_short,
        check_in_year=cin_year,
        check_out_year=cout_year,
        first_name=fn,
        last_name=ln,
        guest_name=full_guest,
        quote_ref=str(quote_ref or "").strip(),
    )

    try:
        rendered = eff_template.format_map(values)
    except Exception:
        rendered = f"{eff_room_code} {stay_range} {ln}".strip()

    rendered = _MULTI_SPACE_RE.sub(" ", rendered).strip()
    if sanitize_for_gateway:
        rendered = sanitize_payment_reference(rendered, max_len=max_len) or "Pagamento Soggiorno"
    return rendered


class PaymentStatus(Enum):
    """Enumerazione `PaymentStatus` dei valori ammessi per stato pagamento gateway (`PaymentStatus`).

    Attributes:
        PAID: Parametro relativo a pagato (`PAID`).
        PENDING: Parametro relativo a in attesa (`PENDING`).
        EXPIRED: Parametro relativo a scaduto (`EXPIRED`).
        FAILED: Parametro relativo a fallito (`FAILED`).
        UNKNOWN: Parametro relativo a sconosciuto (`UNKNOWN`).
    """

    PAID = "PAID"
    PENDING = "PENDING"
    EXPIRED = "EXPIRED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


@dataclass
class PaymentLinkQuery:
    """DTO puro `PaymentLinkQuery` per la richiesta di generazione link di pagamento (`PaymentLinkQuery`).

    Attributes:
        amount (float): Importo monetario espresso in Euro.
        reference_text (str): Testo causale o riferimento associato al pagamento.
        expires_at (Optional[datetime]): Data/ora opzionale di scadenza del link.
        quote_ref (str): Riferimento preventivo o documento collegato.
        guest_name (str): Nominativo ospite intestatario.
        customer_email (Optional[str]): Indirizzo email opzionale dell'ospite.
        customer_phone (Optional[str]): Recapito telefonico opzionale dell'ospite.
        currency (str): Codice valuta ISO (default `'EUR'`).
    """

    amount: float
    reference_text: str
    expires_at: Optional[datetime] = None
    quote_ref: str = ""
    guest_name: str = ""
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None
    currency: str = "EUR"

    def __post_init__(self) -> None:
        """Valida gli invarianti di dominio e normalizza i campi di `PaymentLinkQuery`.

        Raises:
            PaymentLinkValidationError: Se l'importo non è positivo o la causale è vuota.
        """
        if self.amount <= 0.0:
            raise PaymentLinkValidationError("Payment link amount must be greater than zero.")
        if not self.reference_text.strip():
            raise PaymentLinkValidationError("Payment link reference text cannot be empty.")


@dataclass
class PaymentLinkResult:
    """DTO puro `PaymentLinkResult` per l'esito della generazione link di pagamento (`PaymentLinkResult`).

    Attributes:
        success (bool): `True` se il link è stato creato con successo.
        payment_url (Optional[str]): URL completo del link di pagamento generato.
        qr_code_url (Optional[str]): URL opzionale del codice QR associato.
        error_message (Optional[str]): Eventuale messaggio diagnostico di errore.
        execution_time_sec (float): Durata dell'operazione in secondi.
    """

    success: bool
    payment_url: Optional[str] = None
    qr_code_url: Optional[str] = None
    error_message: Optional[str] = None
    execution_time_sec: float = 0.0


@dataclass
class PaymentStatusQuery:
    """DTO puro `PaymentStatusQuery` per la verifica dello stato di un link di pagamento (`PaymentStatusQuery`).

    Attributes:
        payment_url (str): URL completo del link di pagamento da verificare.
        reference_text (str): Testo riferimento o causale attesa.
        amount (Optional[float]): Importo atteso espresso in Euro.
        guest_name (str): Nominativo ospite associato.
        quote_ref (str): Riferimento preventivo o documento collegato.
    """

    payment_url: str
    reference_text: str = ""
    amount: Optional[float] = None
    guest_name: str = ""
    quote_ref: str = ""


@dataclass
class PaymentStatusResult:
    """DTO puro `PaymentStatusResult` per l'esito della verifica stato pagamento (`PaymentStatusResult`).

    Attributes:
        status (PaymentStatus): Stato rilevato dal gateway.
        is_paid (bool): `True` se il pagamento risulta approvato/saldato.
        status_label (str): Etichetta testuale descrittiva dello stato.
        transaction_id (Optional[str]): ID univoco transazione restituito dal gateway.
        paid_at (Optional[str]): Timestamp testuale della transazione pagata.
        paid_amount (Optional[float]): Importo effettivamente incassato.
        card_circuit (Optional[str]): Circuito carta rilevato (es. Visa, Mastercard).
        card_last4 (Optional[str]): Ultime 4 cifre della carta utilizzata.
        error_message (Optional[str]): Eventuale messaggio diagnostico di errore.
        execution_time_sec (float): Durata dell'operazione in secondi.
    """

    status: PaymentStatus
    is_paid: bool
    status_label: str
    transaction_id: Optional[str] = None
    paid_at: Optional[str] = None
    paid_amount: Optional[float] = None
    card_circuit: Optional[str] = None
    card_last4: Optional[str] = None
    error_message: Optional[str] = None
    execution_time_sec: float = 0.0


_display_name_resolver: Optional[Callable[[Optional[str]], str]] = None
_verification_lookup: Optional[
    Callable[[Optional[str], Optional[str]], Optional[dict[str, Any]]]
] = None


def register_payment_provider_adapters(
    *,
    display_name_resolver: Optional[Callable[[Optional[str]], str]] = None,
    verification_lookup: Optional[
        Callable[[Optional[str], Optional[str]], Optional[dict[str, Any]]]
    ] = None,
) -> None:
    """Avvia, configura o prepara pagamento provider adattatori (`register_payment_provider_adapters`) (dell'applicazione PaoloSoft).

    Args:
        display_name_resolver (Optional[Callable[[Optional[str]], str]]): Funzione callable o callback per visualizzazione nome risolutore (`display_name_resolver`).
        verification_lookup (Optional[Callable[[Optional[str], Optional[str]], Optional[dict[str, Any]]]]): Parametro relativo a verifica pagamento ricerca (`verification_lookup`).
    """
    global _display_name_resolver, _verification_lookup
    if display_name_resolver is not None:
        _display_name_resolver = display_name_resolver
    if verification_lookup is not None:
        _verification_lookup = verification_lookup


def get_payment_gateway_display_name(provider_id: Optional[str]) -> str:
    """Recupera e restituisce pagamento gateway di pagamento visualizzazione nome (`get_payment_gateway_display_name`) (dell'applicazione PaoloSoft).

    Args:
        provider_id (Optional[str]): Identificativo univoco relativo a provider (`provider_id`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if _display_name_resolver is not None:
        return _display_name_resolver(provider_id)
    pid = (provider_id or "").strip()
    return pid.capitalize() if pid else "Online"


def get_payment_verification(
    document_hash: Optional[str] = None,
    payment_url: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Recupera e restituisce pagamento verifica pagamento (`get_payment_verification`) (dell'applicazione PaoloSoft).

    Args:
        document_hash (Optional[str]): Codice hash univoco del documento (es. `'Q2026-0001'` o `'C2026-0001'`).
        payment_url (Optional[str]): URL completo del link di pagamento generato dal gateway.

    Returns:
        Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    if _verification_lookup is None:
        return None
    return _verification_lookup(document_hash, payment_url)
