"""Modulo `features/breakfast/config.py` dedicato a configurazione (del modulo Report Colazioni)."""
from __future__ import annotations

from typing import Any

from api_sdk.client import get_shared_api_client

DEFAULT_BREAKFAST_MIN_ADULT_AGE = 10
DEFAULT_BREAKFAST_MIN_CHILD_AGE = 3
DEFAULT_BREAKFAST_ADULT_PRICE = 12.00
DEFAULT_BREAKFAST_CHILD_PRICE = 6.00
DEFAULT_BREAKFAST_BOX_PRICE = 6.00
DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE = 20.00
DEFAULT_BREAKFAST_DELIVERY_CHANNEL = "email"
VALID_BREAKFAST_DELIVERY_CHANNELS = ("email", "whatsapp", "both")
DEFAULT_BREAKFAST_WEEKLY_SUMMARY_SUBJECT = (
    "Riepilogo Settimanale Colazioni — Settimana conclusa {data_domenica}"
)
DEFAULT_BREAKFAST_DAILY_EMAIL_SUBJECT = "Report Colazioni {hotel_name} - {data_colazione}"
DEFAULT_BREAKFAST_UPDATE_EMAIL_SUBJECT = (
    "Aggiornamento Report Colazioni {hotel_name} - {data_colazione} "
    "({delta_camere} cam. / {delta_pax} pax)"
)
DEFAULT_BREAKFAST_EMAIL_TEMPLATE = (
    "Gentili colleghi,\n\n"
    "rimettiamo in allegato il file colazioni per il giorno {data_colazione}.\n\n"
    "{camere_in_attesa}\n\n"
    "Cordiali saluti,"
)
DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE = (
    "Gentili colleghi,\n\n"
    "si segnala un aggiornamento del Report Colazioni per oggi {data_colazione} "
    "(rilevazione delle {ora_invio}, rispetto all'invio delle {ora_precedente}).\n\n"
    "{riepilogo_variazioni}\n\n"
    "Totale aggiornato: {totale_attuale} (precedente: {totale_precedente}).\n"
    "{note_escluse}\n"
    "In allegato il Report Colazioni aggiornato con le novità evidenziate.\n\n"
    "Cordiali saluti,"
)

BREAKFAST_NAMESPACE = "breakfast"
_SENTINEL = object()


def _read_breakfast_namespace() -> dict[str, Any]:
    """Recupera la configurazione del modulo Colazioni tramite le API REST del Server (`_read_breakfast_namespace`).

    Returns:
        dict[str, Any]: Dizionario delle impostazioni colazioni restituite dal Server.
    """
    try:
        res = get_shared_api_client().core.get_breakfast_config()
        return dict((res or {}).get("settings") or res or {})
    except Exception:
        return {}


def _get_value(key: str, default: Any = None) -> Any:
    """Recupera e restituisce valore (`_get_value`) (del modulo Report Colazioni).

    Args:
        key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
        default (Any): Valore predefinito da restituire qualora la chiave o il dato non sia presente.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    ns = _read_breakfast_namespace()
    return ns.get(key, default)


def save_breakfast_settings_batch(values: dict[str, Any]) -> None:
    """Salva in modo persistente la configurazione del modulo Colazioni via API REST (`save_breakfast_settings_batch`).

    Args:
        values (dict[str, Any]): Dizionario dei parametri colazioni da salvare sul Server.
    """
    get_shared_api_client().core.save_breakfast_config(dict(values or {}))


def load_breakfast_settings() -> dict[str, Any]:
    """Carica e inizializza colazioni impostazioni (`load_breakfast_settings`) (del modulo Report Colazioni).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    ns = _read_breakfast_namespace()

    def _str(k: str) -> str:
        """Esegue l'operazione di stringa (`_str`) (del modulo Report Colazioni).

        Args:
            k (str): Parametro relativo a k (`k`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        v = ns.get(k)
        return v.strip() if isinstance(v, str) else ""

    def _channel(k: str) -> str:
        """Esegue l'operazione di canale (`_channel`) (del modulo Report Colazioni).

        Args:
            k (str): Parametro relativo a k (`k`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        v = str(ns.get(k, DEFAULT_BREAKFAST_DELIVERY_CHANNEL) or "").strip().lower()
        return v if v in VALID_BREAKFAST_DELIVERY_CHANNELS else DEFAULT_BREAKFAST_DELIVERY_CHANNEL

    def _int_clamped(k: str, lo: int, hi: int, default: int) -> int:
        """Esegue l'operazione di intero clamped (`_int_clamped`) (del modulo Report Colazioni).

        Args:
            k (str): Parametro relativo a k (`k`).
            lo (int): Parametro relativo a lo (`lo`).
            hi (int): Parametro relativo a hi (`hi`).
            default (int): Valore predefinito da restituire qualora la chiave o il dato non sia presente.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        try:
            return max(lo, min(int(ns.get(k)), hi))
        except (TypeError, ValueError):
            return default

    def _float_nonneg(k: str, default: float) -> float:
        """Esegue l'operazione di decimale nonneg (`_float_nonneg`) (del modulo Report Colazioni).

        Args:
            k (str): Parametro relativo a k (`k`).
            default (float): Valore predefinito da restituire qualora la chiave o il dato non sia presente.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        try:
            return max(0.0, float(ns.get(k)))
        except (TypeError, ValueError):
            return default

    return {
        "breakfast_excel_path": _str("breakfast_excel_path"),
        "breakfast_email_recipients": _str("breakfast_email_recipients"),
        "breakfast_weekly_summary_recipients": _str("breakfast_weekly_summary_recipients"),
        "breakfast_whatsapp_recipients": _str("breakfast_whatsapp_recipients"),
        "breakfast_delivery_channel": _channel("breakfast_delivery_channel"),
        "breakfast_weekly_whatsapp_recipients": _str("breakfast_weekly_whatsapp_recipients"),
        "breakfast_weekly_delivery_channel": _channel("breakfast_weekly_delivery_channel"),
        "breakfast_weekly_summary_subject": _str("breakfast_weekly_summary_subject") or DEFAULT_BREAKFAST_WEEKLY_SUMMARY_SUBJECT,
        "breakfast_daily_email_subject": _str("breakfast_daily_email_subject") or DEFAULT_BREAKFAST_DAILY_EMAIL_SUBJECT,
        "breakfast_update_email_subject": _str("breakfast_update_email_subject") or DEFAULT_BREAKFAST_UPDATE_EMAIL_SUBJECT,
        "breakfast_whatsapp_template": (
            str(ns.get("breakfast_whatsapp_template"))
            if isinstance(ns.get("breakfast_whatsapp_template"), str)
            else ""
        ),
        "breakfast_weekly_summary_body": (
            str(ns.get("breakfast_weekly_summary_body"))
            if isinstance(ns.get("breakfast_weekly_summary_body"), str)
            else ""
        ),
        "breakfast_email_template": (
            str(ns.get("breakfast_email_template"))
            if isinstance(ns.get("breakfast_email_template"), str) and str(ns.get("breakfast_email_template")).strip()
            else DEFAULT_BREAKFAST_EMAIL_TEMPLATE
        ),
        "breakfast_update_email_template": (
            str(ns.get("breakfast_update_email_template"))
            if isinstance(ns.get("breakfast_update_email_template"), str) and str(ns.get("breakfast_update_email_template")).strip()
            else DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE
        ),
        "breakfast_min_adult_age": _int_clamped("breakfast_min_adult_age", 1, 100, DEFAULT_BREAKFAST_MIN_ADULT_AGE),
        "breakfast_min_child_age": _int_clamped("breakfast_min_child_age", 0, 50, DEFAULT_BREAKFAST_MIN_CHILD_AGE),
        "breakfast_adult_price": _float_nonneg("breakfast_adult_price", DEFAULT_BREAKFAST_ADULT_PRICE),
        "breakfast_child_price": _float_nonneg("breakfast_child_price", DEFAULT_BREAKFAST_CHILD_PRICE),
        "breakfast_box_price": _float_nonneg("breakfast_box_price", DEFAULT_BREAKFAST_BOX_PRICE),
        "breakfast_room_service_price": _float_nonneg("breakfast_room_service_price", DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE),
        "pms_extra_breakfast_product_id": _str("pms_extra_breakfast_product_id"),
        "pms_extra_breakfast_category_id": _str("pms_extra_breakfast_category_id"),
        "pms_extra_breakfast_category_name": _str("pms_extra_breakfast_category_name"),
        "pms_extra_breakfast_vat_id": _str("pms_extra_breakfast_vat_id"),
        "pms_extra_breakfast_description": _str("pms_extra_breakfast_description"),
        "pms_room_service_product_id": _str("pms_room_service_product_id"),
        "pms_room_service_category_id": _str("pms_room_service_category_id"),
        "pms_room_service_category_name": _str("pms_room_service_category_name"),
        "pms_room_service_vat_id": _str("pms_room_service_vat_id"),
        "pms_room_service_description": _str("pms_room_service_description"),
    }


def _set_value(key: str, value: Any) -> None:
    """Imposta e aggiorna valore (`_set_value`) (del modulo Report Colazioni).

    Args:
        key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
        value (Any): Valore da assegnare, convertire o validare.
    """
    save_breakfast_settings_batch({key: value})


def get_breakfast_excel_path() -> str:
    """Recupera e restituisce colazioni Excel percorso (`get_breakfast_excel_path`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_excel_path")
    if val and isinstance(val, str):
        return val.strip()
    return ""


def set_breakfast_excel_path(path: str) -> None:
    """Imposta e aggiorna colazioni Excel percorso (`set_breakfast_excel_path`) (del modulo Report Colazioni).

    Args:
        path (str): Percorso del file o della directory sul filesystem.
    """
    _set_value("breakfast_excel_path", (path or "").strip())


def get_breakfast_email_recipients() -> str:
    """Recupera e restituisce colazioni email destinatari (`get_breakfast_email_recipients`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_email_recipients")
    if val and isinstance(val, str):
        return val.strip()
    return ""


def set_breakfast_email_recipients(recipients: str) -> None:
    """Imposta e aggiorna colazioni email destinatari (`set_breakfast_email_recipients`) (del modulo Report Colazioni).

    Args:
        recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
    """
    _set_value("breakfast_email_recipients", (recipients or "").strip())


def get_breakfast_weekly_summary_recipients() -> str:
    """Recupera e restituisce colazioni settimanale riepilogo destinatari (`get_breakfast_weekly_summary_recipients`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_weekly_summary_recipients")
    if val and isinstance(val, str):
        return val.strip()
    return ""


def set_breakfast_weekly_summary_recipients(recipients: str) -> None:
    """Imposta e aggiorna colazioni settimanale riepilogo destinatari (`set_breakfast_weekly_summary_recipients`) (del modulo Report Colazioni).

    Args:
        recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
    """
    _set_value("breakfast_weekly_summary_recipients", (recipients or "").strip())


def get_breakfast_whatsapp_recipients() -> str:
    """Recupera e restituisce colazioni whatsapp destinatari (`get_breakfast_whatsapp_recipients`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_whatsapp_recipients")
    if val and isinstance(val, str):
        return val.strip()
    return ""


def set_breakfast_whatsapp_recipients(recipients: str) -> None:
    """Imposta e aggiorna colazioni whatsapp destinatari (`set_breakfast_whatsapp_recipients`) (del modulo Report Colazioni).

    Args:
        recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
    """
    _set_value("breakfast_whatsapp_recipients", (recipients or "").strip())


def get_breakfast_delivery_channel() -> str:
    """Recupera e restituisce colazioni recapito canale (`get_breakfast_delivery_channel`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = str(_get_value("breakfast_delivery_channel", DEFAULT_BREAKFAST_DELIVERY_CHANNEL) or "").strip().lower()
    if val in VALID_BREAKFAST_DELIVERY_CHANNELS:
        return val
    return DEFAULT_BREAKFAST_DELIVERY_CHANNEL


def set_breakfast_delivery_channel(channel: str) -> None:
    """Imposta e aggiorna colazioni recapito canale (`set_breakfast_delivery_channel`) (del modulo Report Colazioni).

    Args:
        channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
    """
    clean = str(channel or "").strip().lower()
    if clean not in VALID_BREAKFAST_DELIVERY_CHANNELS:
        clean = DEFAULT_BREAKFAST_DELIVERY_CHANNEL
    _set_value("breakfast_delivery_channel", clean)


def get_breakfast_weekly_whatsapp_recipients() -> str:
    """Recupera e restituisce colazioni settimanale whatsapp destinatari (`get_breakfast_weekly_whatsapp_recipients`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_weekly_whatsapp_recipients")
    if val and isinstance(val, str):
        return val.strip()
    return ""


def set_breakfast_weekly_whatsapp_recipients(recipients: str) -> None:
    """Imposta e aggiorna colazioni settimanale whatsapp destinatari (`set_breakfast_weekly_whatsapp_recipients`) (del modulo Report Colazioni).

    Args:
        recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
    """
    _set_value("breakfast_weekly_whatsapp_recipients", (recipients or "").strip())


def get_breakfast_weekly_delivery_channel() -> str:
    """Recupera e restituisce colazioni settimanale recapito canale (`get_breakfast_weekly_delivery_channel`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = str(
        _get_value("breakfast_weekly_delivery_channel", DEFAULT_BREAKFAST_DELIVERY_CHANNEL) or ""
    ).strip().lower()
    if val in VALID_BREAKFAST_DELIVERY_CHANNELS:
        return val
    return DEFAULT_BREAKFAST_DELIVERY_CHANNEL


def set_breakfast_weekly_delivery_channel(channel: str) -> None:
    """Imposta e aggiorna colazioni settimanale recapito canale (`set_breakfast_weekly_delivery_channel`) (del modulo Report Colazioni).

    Args:
        channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
    """
    clean = str(channel or "").strip().lower()
    if clean not in VALID_BREAKFAST_DELIVERY_CHANNELS:
        clean = DEFAULT_BREAKFAST_DELIVERY_CHANNEL
    _set_value("breakfast_weekly_delivery_channel", clean)


def get_breakfast_weekly_summary_subject() -> str:
    """Recupera e restituisce colazioni settimanale riepilogo oggetto dell'email (`get_breakfast_weekly_summary_subject`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_weekly_summary_subject")
    if val and isinstance(val, str) and val.strip():
        return val.strip()
    return DEFAULT_BREAKFAST_WEEKLY_SUMMARY_SUBJECT


def set_breakfast_weekly_summary_subject(subject: str) -> None:
    """Imposta e aggiorna colazioni settimanale riepilogo oggetto dell'email (`set_breakfast_weekly_summary_subject`) (del modulo Report Colazioni).

    Args:
        subject (str): Parametro relativo a oggetto dell'email (`subject`).
    """
    _set_value("breakfast_weekly_summary_subject", (subject or "").strip())


def get_breakfast_email_template() -> str:
    """Recupera e restituisce colazioni email modello (template) (`get_breakfast_email_template`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_email_template")
    if val and isinstance(val, str) and val.strip():
        return val
    return DEFAULT_BREAKFAST_EMAIL_TEMPLATE


def set_breakfast_email_template(template: str) -> None:
    """Imposta e aggiorna colazioni email modello (template) (`set_breakfast_email_template`) (del modulo Report Colazioni).

    Args:
        template (str): Parametro relativo a modello (template) (`template`).
    """
    _set_value("breakfast_email_template", (template or "").strip())


def get_breakfast_update_email_template() -> str:
    """Recupera e restituisce colazioni aggiornamento email modello (template) (`get_breakfast_update_email_template`) (del modulo Report Colazioni).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = _get_value("breakfast_update_email_template")
    if val and isinstance(val, str) and val.strip():
        return val
    return DEFAULT_BREAKFAST_UPDATE_EMAIL_TEMPLATE


def set_breakfast_update_email_template(template: str) -> None:
    """Imposta e aggiorna colazioni aggiornamento email modello (template) (`set_breakfast_update_email_template`) (del modulo Report Colazioni).

    Args:
        template (str): Parametro relativo a modello (template) (`template`).
    """
    _set_value("breakfast_update_email_template", (template or "").strip())


def get_breakfast_min_adult_age() -> int:
    """Recupera e restituisce colazioni minimo adulto età (`get_breakfast_min_adult_age`) (del modulo Report Colazioni).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    val = _get_value("breakfast_min_adult_age")
    try:
        age = int(val)
        return max(1, min(age, 100))
    except (TypeError, ValueError):
        return DEFAULT_BREAKFAST_MIN_ADULT_AGE


def set_breakfast_min_adult_age(age: int) -> None:
    """Imposta e aggiorna colazioni minimo adulto età (`set_breakfast_min_adult_age`) (del modulo Report Colazioni).

    Args:
        age (int): Parametro relativo a età (`age`).
    """
    try:
        clamped = max(1, min(int(age), 100))
    except (TypeError, ValueError):
        clamped = DEFAULT_BREAKFAST_MIN_ADULT_AGE
    _set_value("breakfast_min_adult_age", clamped)


def get_breakfast_min_child_age() -> int:
    """Recupera e restituisce colazioni minimo bambino età (`get_breakfast_min_child_age`) (del modulo Report Colazioni).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    val = _get_value("breakfast_min_child_age")
    try:
        age = int(val)
        return max(0, min(age, 50))
    except (TypeError, ValueError):
        return DEFAULT_BREAKFAST_MIN_CHILD_AGE


def set_breakfast_min_child_age(age: int) -> None:
    """Imposta e aggiorna colazioni minimo bambino età (`set_breakfast_min_child_age`) (del modulo Report Colazioni).

    Args:
        age (int): Parametro relativo a età (`age`).
    """
    try:
        clamped = max(0, min(int(age), 50))
    except (TypeError, ValueError):
        clamped = DEFAULT_BREAKFAST_MIN_CHILD_AGE
    _set_value("breakfast_min_child_age", clamped)


def get_breakfast_adult_price() -> float:
    """Recupera e restituisce colazioni adulto prezzo (`get_breakfast_adult_price`) (del modulo Report Colazioni).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    val = _get_value("breakfast_adult_price")
    try:
        return max(0.0, float(val))
    except (TypeError, ValueError):
        return DEFAULT_BREAKFAST_ADULT_PRICE


def set_breakfast_adult_price(price: float) -> None:
    """Imposta e aggiorna colazioni adulto prezzo (`set_breakfast_adult_price`) (del modulo Report Colazioni).

    Args:
        price (float): Parametro relativo a prezzo (`price`).
    """
    try:
        val = max(0.0, float(price))
    except (TypeError, ValueError):
        val = DEFAULT_BREAKFAST_ADULT_PRICE
    _set_value("breakfast_adult_price", val)


def get_breakfast_child_price() -> float:
    """Recupera e restituisce colazioni bambino prezzo (`get_breakfast_child_price`) (del modulo Report Colazioni).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    val = _get_value("breakfast_child_price")
    try:
        return max(0.0, float(val))
    except (TypeError, ValueError):
        return DEFAULT_BREAKFAST_CHILD_PRICE


def set_breakfast_child_price(price: float) -> None:
    """Imposta e aggiorna colazioni bambino prezzo (`set_breakfast_child_price`) (del modulo Report Colazioni).

    Args:
        price (float): Parametro relativo a prezzo (`price`).
    """
    try:
        val = max(0.0, float(price))
    except (TypeError, ValueError):
        val = DEFAULT_BREAKFAST_CHILD_PRICE
    _set_value("breakfast_child_price", val)


def get_breakfast_box_price() -> float:
    """Recupera e restituisce colazioni Breakfast Box prezzo (`get_breakfast_box_price`) (del modulo Report Colazioni).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    val = _get_value("breakfast_box_price")
    try:
        return max(0.0, float(val))
    except (TypeError, ValueError):
        return DEFAULT_BREAKFAST_BOX_PRICE


def set_breakfast_box_price(price: float) -> None:
    """Imposta e aggiorna colazioni Breakfast Box prezzo (`set_breakfast_box_price`) (del modulo Report Colazioni).

    Args:
        price (float): Parametro relativo a prezzo (`price`).
    """
    try:
        val = max(0.0, float(price))
    except (TypeError, ValueError):
        val = DEFAULT_BREAKFAST_BOX_PRICE
    _set_value("breakfast_box_price", val)


def get_breakfast_room_service_price() -> float:
    """Recupera e restituisce colazioni camera servizio prezzo (`get_breakfast_room_service_price`) (del modulo Report Colazioni).

    Returns:
        float: Valore numerico o monetario calcolato.
    """
    val = _get_value("breakfast_room_service_price")
    try:
        return max(0.0, float(val))
    except (TypeError, ValueError):
        return DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE


def set_breakfast_room_service_price(price: float) -> None:
    """Imposta e aggiorna colazioni camera servizio prezzo (`set_breakfast_room_service_price`) (del modulo Report Colazioni).

    Args:
        price (float): Parametro relativo a prezzo (`price`).
    """
    try:
        val = max(0.0, float(price))
    except (TypeError, ValueError):
        val = DEFAULT_BREAKFAST_ROOM_SERVICE_PRICE
    _set_value("breakfast_room_service_price", val)


def get_breakfast_daily_email_subject() -> str:
    """Recupera il template oggetto per l'email giornaliera colazioni (`get_breakfast_daily_email_subject`).

    Returns:
        str: Template oggetto configurato oppure valore predefinito.
    """
    val = _get_value("breakfast_daily_email_subject")
    if isinstance(val, str) and val.strip():
        return val.strip()
    return DEFAULT_BREAKFAST_DAILY_EMAIL_SUBJECT


def set_breakfast_daily_email_subject(subject: str) -> None:
    """Salva il template oggetto per l'email giornaliera colazioni (`set_breakfast_daily_email_subject`).

    Args:
        subject (str): Template oggetto email (segnaposto `{hotel_name}`, `{data_colazione}`).
    """
    _set_value("breakfast_daily_email_subject", (subject or "").strip() or DEFAULT_BREAKFAST_DAILY_EMAIL_SUBJECT)


def get_breakfast_update_email_subject() -> str:
    """Recupera il template oggetto per gli aggiornamenti email colazioni (`get_breakfast_update_email_subject`).

    Returns:
        str: Template oggetto configurato oppure valore predefinito.
    """
    val = _get_value("breakfast_update_email_subject")
    if isinstance(val, str) and val.strip():
        return val.strip()
    return DEFAULT_BREAKFAST_UPDATE_EMAIL_SUBJECT


def set_breakfast_update_email_subject(subject: str) -> None:
    """Salva il template oggetto per gli aggiornamenti email colazioni (`set_breakfast_update_email_subject`).

    Args:
        subject (str): Template oggetto aggiornamento colazioni.
    """
    _set_value("breakfast_update_email_subject", (subject or "").strip() or DEFAULT_BREAKFAST_UPDATE_EMAIL_SUBJECT)


def get_breakfast_whatsapp_template() -> str:
    """Recupera il template WhatsApp opzionale per il report colazioni (`get_breakfast_whatsapp_template`).

    Returns:
        str: Template personalizzato configurato oppure stringa vuota (usa formattatore standard).
    """
    val = _get_value("breakfast_whatsapp_template")
    return val if isinstance(val, str) else ""


def set_breakfast_whatsapp_template(template: str) -> None:
    """Salva il template WhatsApp opzionale per il report colazioni (`set_breakfast_whatsapp_template`).

    Args:
        template (str): Testo modello WhatsApp personalizzato (vuoto per ripristinare il formato dinamico).
    """
    _set_value("breakfast_whatsapp_template", (template or "").strip())


def get_breakfast_weekly_summary_body() -> str:
    """Recupera il corpo opzionale dell'email di chiusura settimanale colazioni (`get_breakfast_weekly_summary_body`).

    Returns:
        str: Testo personalizzato configurato oppure stringa vuota (usa layout predefinito).
    """
    val = _get_value("breakfast_weekly_summary_body")
    return val if isinstance(val, str) else ""


def set_breakfast_weekly_summary_body(body: str) -> None:
    """Salva il corpo opzionale dell'email di chiusura settimanale colazioni (`set_breakfast_weekly_summary_body`).

    Args:
        body (str): Corpo personalizzato (vuoto per ripristinare il layout predefinito).
    """
    _set_value("breakfast_weekly_summary_body", (body or "").strip())


BREAKFAST_POS_MAPPING_KEYS: tuple[str, ...] = (
    "pms_extra_breakfast_product_id",
    "pms_extra_breakfast_category_id",
    "pms_extra_breakfast_category_name",
    "pms_extra_breakfast_vat_id",
    "pms_extra_breakfast_description",
    "pms_room_service_product_id",
    "pms_room_service_category_id",
    "pms_room_service_category_name",
    "pms_room_service_vat_id",
    "pms_room_service_description",
)


def _get_str_value(key: str) -> str:
    """Legge un valore testuale opzionale dal namespace `breakfast` (`_get_str_value`).

    Args:
        key (str): Chiave configurazione nel namespace `breakfast`.

    Returns:
        str: Valore stringa ripulito oppure `''`.
    """
    val = _get_value(key)
    return val.strip() if isinstance(val, str) else ""


def get_breakfast_pos_mapping() -> dict[str, str]:
    """Restituisce tutte le chiavi di mappatura POS per Colazione Extra e Room Service (`get_breakfast_pos_mapping`).

    Returns:
        dict[str, str]: Dizionario con le 10 chiavi `pms_extra_breakfast_*` e `pms_room_service_*`.
    """
    ns = _read_breakfast_namespace()
    return {
        k: (ns.get(k).strip() if isinstance(ns.get(k), str) else "")
        for k in BREAKFAST_POS_MAPPING_KEYS
    }


def get_pms_extra_breakfast_product_id() -> str:
    """Restituisce l'ID prodotto POS collegato a Colazione Extra (`get_pms_extra_breakfast_product_id`).

    Returns:
        str: Identificativo articolo POS o stringa vuota.
    """
    return _get_str_value("pms_extra_breakfast_product_id")


def set_pms_extra_breakfast_product_id(value: str) -> None:
    """Salva l'ID prodotto POS collegato a Colazione Extra (`set_pms_extra_breakfast_product_id`).

    Args:
        value (str): Identificativo articolo POS.
    """
    _set_value("pms_extra_breakfast_product_id", (value or "").strip())


def get_pms_extra_breakfast_category_id() -> str:
    """Restituisce l'ID reparto POS collegato a Colazione Extra (`get_pms_extra_breakfast_category_id`).

    Returns:
        str: Identificativo reparto POS o stringa vuota.
    """
    return _get_str_value("pms_extra_breakfast_category_id")


def set_pms_extra_breakfast_category_id(value: str) -> None:
    """Salva l'ID reparto POS collegato a Colazione Extra (`set_pms_extra_breakfast_category_id`).

    Args:
        value (str): Identificativo reparto POS.
    """
    _set_value("pms_extra_breakfast_category_id", (value or "").strip())


def get_pms_extra_breakfast_category_name() -> str:
    """Restituisce il nome reparto POS collegato a Colazione Extra (`get_pms_extra_breakfast_category_name`).

    Returns:
        str: Nome reparto POS o stringa vuota.
    """
    return _get_str_value("pms_extra_breakfast_category_name")


def set_pms_extra_breakfast_category_name(value: str) -> None:
    """Salva il nome reparto POS collegato a Colazione Extra (`set_pms_extra_breakfast_category_name`).

    Args:
        value (str): Nome reparto POS.
    """
    _set_value("pms_extra_breakfast_category_name", (value or "").strip())


def get_pms_extra_breakfast_vat_id() -> str:
    """Restituisce l'ID aliquota IVA POS collegato a Colazione Extra (`get_pms_extra_breakfast_vat_id`).

    Returns:
        str: Identificativo IVA POS o stringa vuota.
    """
    return _get_str_value("pms_extra_breakfast_vat_id")


def set_pms_extra_breakfast_vat_id(value: str) -> None:
    """Salva l'ID aliquota IVA POS collegato a Colazione Extra (`set_pms_extra_breakfast_vat_id`).

    Args:
        value (str): Identificativo IVA POS.
    """
    _set_value("pms_extra_breakfast_vat_id", (value or "").strip())


def get_pms_extra_breakfast_description() -> str:
    """Restituisce la descrizione POS collegata a Colazione Extra (`get_pms_extra_breakfast_description`).

    Returns:
        str: Descrizione articolo POS o stringa vuota.
    """
    return _get_str_value("pms_extra_breakfast_description")


def set_pms_extra_breakfast_description(value: str) -> None:
    """Salva la descrizione POS collegata a Colazione Extra (`set_pms_extra_breakfast_description`).

    Args:
        value (str): Descrizione articolo POS.
    """
    _set_value("pms_extra_breakfast_description", (value or "").strip())


def get_pms_room_service_product_id() -> str:
    """Restituisce l'ID prodotto POS collegato a Room Service (`get_pms_room_service_product_id`).

    Returns:
        str: Identificativo articolo POS o stringa vuota.
    """
    return _get_str_value("pms_room_service_product_id")


def set_pms_room_service_product_id(value: str) -> None:
    """Salva l'ID prodotto POS collegato a Room Service (`set_pms_room_service_product_id`).

    Args:
        value (str): Identificativo articolo POS.
    """
    _set_value("pms_room_service_product_id", (value or "").strip())


def get_pms_room_service_category_id() -> str:
    """Restituisce l'ID reparto POS collegato a Room Service (`get_pms_room_service_category_id`).

    Returns:
        str: Identificativo reparto POS o stringa vuota.
    """
    return _get_str_value("pms_room_service_category_id")


def set_pms_room_service_category_id(value: str) -> None:
    """Salva l'ID reparto POS collegato a Room Service (`set_pms_room_service_category_id`).

    Args:
        value (str): Identificativo reparto POS.
    """
    _set_value("pms_room_service_category_id", (value or "").strip())


def get_pms_room_service_category_name() -> str:
    """Restituisce il nome reparto POS collegato a Room Service (`get_pms_room_service_category_name`).

    Returns:
        str: Nome reparto POS o stringa vuota.
    """
    return _get_str_value("pms_room_service_category_name")


def set_pms_room_service_category_name(value: str) -> None:
    """Salva il nome reparto POS collegato a Room Service (`set_pms_room_service_category_name`).

    Args:
        value (str): Nome reparto POS.
    """
    _set_value("pms_room_service_category_name", (value or "").strip())


def get_pms_room_service_vat_id() -> str:
    """Restituisce l'ID aliquota IVA POS collegato a Room Service (`get_pms_room_service_vat_id`).

    Returns:
        str: Identificativo IVA POS o stringa vuota.
    """
    return _get_str_value("pms_room_service_vat_id")


def set_pms_room_service_vat_id(value: str) -> None:
    """Salva l'ID aliquota IVA POS collegato a Room Service (`set_pms_room_service_vat_id`).

    Args:
        value (str): Identificativo IVA POS.
    """
    _set_value("pms_room_service_vat_id", (value or "").strip())


def get_pms_room_service_description() -> str:
    """Restituisce la descrizione POS collegata a Room Service (`get_pms_room_service_description`).

    Returns:
        str: Descrizione articolo POS o stringa vuota.
    """
    return _get_str_value("pms_room_service_description")


def set_pms_room_service_description(value: str) -> None:
    """Salva la descrizione POS collegata a Room Service (`set_pms_room_service_description`).

    Args:
        value (str): Descrizione articolo POS.
    """
    _set_value("pms_room_service_description", (value or "").strip())
