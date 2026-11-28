"""Modulo `features/housekeeping/config.py` dedicato a configurazione (del modulo Situazione Governante)."""
from __future__ import annotations

from typing import Any, TYPE_CHECKING

from core.config import load_config, save_config

if TYPE_CHECKING:
    from core.db.feature_settings import FeatureConfigBridge

HOUSEKEEPING_CONFIG_SECTION = "housekeeping"
_SENTINEL = object()

DEFAULT_HOUSEKEEPING_DELIVERY_CHANNEL = "email"
VALID_HOUSEKEEPING_DELIVERY_CHANNELS = ("email", "whatsapp", "both")

DEFAULT_HOUSEKEEPING_EMAIL_SUBJECT = "Situazione Governante {hotel_name} - {date}"
DEFAULT_HOUSEKEEPING_EMAIL_TEMPLATE = (
    "Buongiorno,\n\n"
    "in allegato la Situazione Governante di {hotel_name} per il giorno {date}.\n\n"
    "Riepilogo camere ({total_rooms}):\n"
    "- Partenza: {partenze_count}\n"
    "- Arrivo: {arrivi_count}\n"
    "- Partenza/Arrivo: {partenza_arrivo_count}\n"
    "- Fermata: {fermate_count}\n\n"
    "Cordiali saluti,\nReception {hotel_name}"
)
DEFAULT_HOUSEKEEPING_WHATSAPP_TEMPLATE = (
    "Buongiorno, ecco la Situazione Governante {hotel_name} per {date} "
    "({total_rooms} camere: {partenze_count} Partenza, {arrivi_count} Arrivo, "
    "{partenza_arrivo_count} Partenza/Arrivo, {fermate_count} Fermata). PDF in allegato."
)


def _get_bridge() -> "FeatureConfigBridge":
    """Recupera e restituisce ponte di sincronizzazione (`_get_bridge`) (del modulo Situazione Governante).

    Returns:
        FeatureConfigBridge: Istanza di `FeatureConfigBridge` risultante dall'esecuzione.
    """
    from core.db.feature_settings import FeatureConfigBridge

    return FeatureConfigBridge(
        HOUSEKEEPING_CONFIG_SECTION,
        nested_in_config_json=True,
        load_cfg_fn=lambda: load_config(),
        save_cfg_fn=lambda data: save_config(data),
    )


def _is_remote_client_mode() -> bool:
    """Verifica in sicurezza se l'app è in modalità Thin Client HTTP (`_is_remote_client_mode`).

    Returns:
        bool: `True` se `api_sdk` indica Thin Client HTTP, `False` sul Server headless.
    """
    try:
        from api_sdk.client_config import is_http_thin_client

        return bool(is_http_thin_client())
    except ImportError:
        return False


def _read_section() -> dict[str, Any]:
    """Recupera e restituisce sezione documento (`_read_section`) (del modulo Situazione Governante).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    if _is_remote_client_mode():
        try:
            from api_sdk.client import PaoloSoftApiClient

            sdk = PaoloSoftApiClient.from_active_config()
            try:
                res = sdk.core.get_housekeeping_settings()
                return dict((res or {}).get("settings") or res or {})
            finally:
                sdk.close()
        except Exception:
            return {}
    return _get_bridge().read_namespace()


def _write_section_batch(values: dict[str, Any]) -> None:
    """Salva in modo persistente sezione documento lotto (`_write_section_batch`) (del modulo Situazione Governante).

    Args:
        values (dict[str, Any]): Parametro relativo a valori (`values`).
    """
    if _is_remote_client_mode():
        from api_sdk.client import PaoloSoftApiClient

        sdk = PaoloSoftApiClient.from_active_config()
        try:
            sdk.core.update_housekeeping_settings(dict(values or {}))
        finally:
            sdk.close()
        return
    _get_bridge().write_batch(values)


def load_housekeeping_settings() -> dict[str, Any]:
    """Carica e inizializza Situazione Governante impostazioni (`load_housekeeping_settings`) (del modulo Situazione Governante).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    sec = _read_section()
    inc = sec.get("include_maintenance")
    ch = str(sec.get("default_delivery_channel") or "").strip().lower()
    return {
        "include_maintenance": True if inc is None else bool(inc),
        "default_export_dir": str(sec.get("default_export_dir") or "").strip(),
        "default_delivery_channel": ch if ch in VALID_HOUSEKEEPING_DELIVERY_CHANNELS else DEFAULT_HOUSEKEEPING_DELIVERY_CHANNEL,
        "email_recipients": normalize_recipients(sec.get("email_recipients")),
        "email_subject": str(sec.get("email_subject") or "").strip() or DEFAULT_HOUSEKEEPING_EMAIL_SUBJECT,
        "email_template": str(sec.get("email_template") or "").strip() or DEFAULT_HOUSEKEEPING_EMAIL_TEMPLATE,
        "whatsapp_recipient": str(sec.get("whatsapp_recipient") or "").strip(),
        "whatsapp_template": str(sec.get("whatsapp_template") or "").strip() or DEFAULT_HOUSEKEEPING_WHATSAPP_TEMPLATE,
    }


def save_housekeeping_settings_batch(values: dict[str, Any]) -> None:
    """Salva in modo persistente Situazione Governante impostazioni lotto (`save_housekeeping_settings_batch`) (del modulo Situazione Governante).

    Args:
        values (dict[str, Any]): Parametro relativo a valori (`values`).
    """
    clean: dict[str, Any] = {}
    if "include_maintenance" in values:
        clean["include_maintenance"] = bool(values["include_maintenance"])
    if "default_export_dir" in values:
        clean["default_export_dir"] = str(values["default_export_dir"] or "").strip()
    if "default_delivery_channel" in values:
        ch = str(values["default_delivery_channel"] or "").strip().lower()
        clean["default_delivery_channel"] = ch if ch in VALID_HOUSEKEEPING_DELIVERY_CHANNELS else DEFAULT_HOUSEKEEPING_DELIVERY_CHANNEL
    if "email_recipients" in values:
        clean["email_recipients"] = normalize_recipients(values["email_recipients"])
    if "email_subject" in values:
        clean["email_subject"] = str(values["email_subject"] or "").strip() or DEFAULT_HOUSEKEEPING_EMAIL_SUBJECT
    if "email_template" in values:
        clean["email_template"] = str(values["email_template"] or "").strip() or DEFAULT_HOUSEKEEPING_EMAIL_TEMPLATE
    if "whatsapp_recipient" in values:
        clean["whatsapp_recipient"] = str(values["whatsapp_recipient"] or "").strip()
    if "whatsapp_template" in values:
        clean["whatsapp_template"] = str(values["whatsapp_template"] or "").strip() or DEFAULT_HOUSEKEEPING_WHATSAPP_TEMPLATE
    _write_section_batch(clean)


def _write_section_key(key: str, value: Any) -> None:
    """Salva in modo persistente sezione documento chiave (`_write_section_key`) (del modulo Situazione Governante).

    Args:
        key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
        value (Any): Valore da assegnare, convertire o validare.
    """
    _write_section_batch({key: value})


def normalize_recipients(raw: list[str] | tuple[str, ...] | str | None) -> list[str]:
    """Normalizza e trasforma destinatari (`normalize_recipients`) (del modulo Situazione Governante).

    Args:
        raw (list[str] | tuple[str, ...] | str | None): Dato grezzo non ancora parsato o normalizzato.

    Returns:
        list[str]: Collezione degli elementi estratti o elaborati.
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = [p.strip() for chunk in raw.replace(";", ",").split(",") for p in chunk.splitlines()]
    else:
        parts = [str(p).strip() for p in raw]
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in parts:
        if not item:
            continue
        low = item.lower()
        if low in seen:
            continue
        seen.add(low)
        cleaned.append(item)
    return cleaned


def get_housekeeping_email_recipients() -> list[str]:
    """Recupera e restituisce Situazione Governante email destinatari (`get_housekeeping_email_recipients`) (del modulo Situazione Governante).

    Returns:
        list[str]: Collezione degli elementi estratti o elaborati.
    """
    return normalize_recipients(_read_section().get("email_recipients"))


def set_housekeeping_email_recipients(recipients: list[str] | tuple[str, ...] | str) -> None:
    """Imposta e aggiorna Situazione Governante email destinatari (`set_housekeeping_email_recipients`) (del modulo Situazione Governante).

    Args:
        recipients (list[str] | tuple[str, ...] | str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
    """
    _write_section_key("email_recipients", normalize_recipients(recipients))


def get_housekeeping_email_subject() -> str:
    """Recupera e restituisce Situazione Governante email oggetto dell'email (`get_housekeeping_email_subject`) (del modulo Situazione Governante).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = str(_read_section().get("email_subject") or "").strip()
    return val or DEFAULT_HOUSEKEEPING_EMAIL_SUBJECT


def set_housekeeping_email_subject(subject: str) -> None:
    """Imposta e aggiorna Situazione Governante email oggetto dell'email (`set_housekeeping_email_subject`) (del modulo Situazione Governante).

    Args:
        subject (str): Parametro relativo a oggetto dell'email (`subject`).
    """
    cleaned = str(subject or "").strip() or DEFAULT_HOUSEKEEPING_EMAIL_SUBJECT
    _write_section_key("email_subject", cleaned)


def get_housekeeping_email_template() -> str:
    """Recupera e restituisce Situazione Governante email modello (template) (`get_housekeeping_email_template`) (del modulo Situazione Governante).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = str(_read_section().get("email_template") or "").strip()
    return val or DEFAULT_HOUSEKEEPING_EMAIL_TEMPLATE


def set_housekeeping_email_template(template: str) -> None:
    """Imposta e aggiorna Situazione Governante email modello (template) (`set_housekeeping_email_template`) (del modulo Situazione Governante).

    Args:
        template (str): Parametro relativo a modello (template) (`template`).
    """
    cleaned = str(template or "").strip() or DEFAULT_HOUSEKEEPING_EMAIL_TEMPLATE
    _write_section_key("email_template", cleaned)


def get_housekeeping_include_maintenance() -> bool:
    """Recupera e restituisce Situazione Governante inclusione manutenzione / fuori servizio (`get_housekeeping_include_maintenance`) (del modulo Situazione Governante).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    val = _read_section().get("include_maintenance")
    return True if val is None else bool(val)


def set_housekeeping_include_maintenance(enabled: bool) -> None:
    """Imposta e aggiorna Situazione Governante inclusione manutenzione / fuori servizio (`set_housekeeping_include_maintenance`) (del modulo Situazione Governante).

    Args:
        enabled (bool): Parametro relativo a abilitato (`enabled`).
    """
    _write_section_key("include_maintenance", bool(enabled))


def get_housekeeping_default_export_dir() -> str:
    """Recupera e restituisce Situazione Governante predefinito esportazione directory (`get_housekeeping_default_export_dir`) (del modulo Situazione Governante).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return str(_read_section().get("default_export_dir") or "").strip()


def set_housekeeping_default_export_dir(path: str) -> None:
    """Imposta e aggiorna Situazione Governante predefinito esportazione directory (`set_housekeeping_default_export_dir`) (del modulo Situazione Governante).

    Args:
        path (str): Percorso del file o della directory sul filesystem.
    """
    _write_section_key("default_export_dir", str(path or "").strip())


def get_housekeeping_whatsapp_recipient() -> str:
    """Recupera e restituisce Situazione Governante whatsapp destinatario (`get_housekeeping_whatsapp_recipient`) (del modulo Situazione Governante).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return str(_read_section().get("whatsapp_recipient") or "").strip()


def set_housekeeping_whatsapp_recipient(phone: str) -> None:
    """Imposta e aggiorna Situazione Governante whatsapp destinatario (`set_housekeeping_whatsapp_recipient`) (del modulo Situazione Governante).

    Args:
        phone (str): Parametro relativo a telefono (`phone`).
    """
    _write_section_key("whatsapp_recipient", str(phone or "").strip())


def get_housekeeping_whatsapp_template() -> str:
    """Recupera e restituisce Situazione Governante whatsapp modello (template) (`get_housekeeping_whatsapp_template`) (del modulo Situazione Governante).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = str(_read_section().get("whatsapp_template") or "").strip()
    return val or DEFAULT_HOUSEKEEPING_WHATSAPP_TEMPLATE


def set_housekeeping_whatsapp_template(template: str) -> None:
    """Imposta e aggiorna Situazione Governante whatsapp modello (template) (`set_housekeeping_whatsapp_template`) (del modulo Situazione Governante).

    Args:
        template (str): Parametro relativo a modello (template) (`template`).
    """
    cleaned = str(template or "").strip() or DEFAULT_HOUSEKEEPING_WHATSAPP_TEMPLATE
    _write_section_key("whatsapp_template", cleaned)


def get_housekeeping_delivery_channel() -> str:
    """Recupera e restituisce Situazione Governante recapito canale (`get_housekeeping_delivery_channel`) (del modulo Situazione Governante).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    val = str(_read_section().get("default_delivery_channel") or "").strip().lower()
    if val in VALID_HOUSEKEEPING_DELIVERY_CHANNELS:
        return val
    return DEFAULT_HOUSEKEEPING_DELIVERY_CHANNEL


def set_housekeeping_delivery_channel(channel: str) -> None:
    """Imposta e aggiorna Situazione Governante recapito canale (`set_housekeeping_delivery_channel`) (del modulo Situazione Governante).

    Args:
        channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
    """
    clean = str(channel or "").strip().lower()
    if clean not in VALID_HOUSEKEEPING_DELIVERY_CHANNELS:
        clean = DEFAULT_HOUSEKEEPING_DELIVERY_CHANNEL
    _write_section_key("default_delivery_channel", clean)
