"""Modulo `services/whatsapp/phone.py` dedicato a telefono (del servizio di messaggistica WhatsApp/Telegram)."""
from __future__ import annotations

import re
import urllib.parse
from typing import Optional

COMMON_COUNTRY_PREFIXES = {
    "39",  # Italy
    "41",  # Switzerland
    "49",  # Germany
    "43",  # Austria
    "33",  # France
    "44",  # UK
    "34",  # Spain
    "31",  # Netherlands
    "32",  # Belgium
    "1",   # USA / Canada
}


def clean_phone_input(raw_phone: str) -> str:
    """Normalizza e trasforma telefono input (`clean_phone_input`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        raw_phone (str): Parametro relativo a grezzo telefono (`raw_phone`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not raw_phone:
        return ""
    cleaned = re.sub(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]", "", str(raw_phone)).strip()
    if cleaned.startswith("\uff0b"):
        cleaned = "+" + cleaned[1:]
    cleaned = re.sub(r"\(\s*0\s*\)", "", cleaned)
    has_plus = cleaned.startswith("+")
    digits_only = re.sub(r"\D", "", cleaned)
    return ("+" + digits_only) if has_plus else digits_only


def normalize_phone_for_whatsapp(
    raw_phone: str, default_prefix: str = "39"
) -> tuple[Optional[str], Optional[str]]:
    """Normalizza e trasforma telefono per whatsapp (`normalize_phone_for_whatsapp`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        raw_phone (str): Parametro relativo a grezzo telefono (`raw_phone`).
        default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).

    Returns:
        tuple[Optional[str], Optional[str]]: Collezione degli elementi estratti o elaborati.
    """
    if not raw_phone or not str(raw_phone).strip():
        return None, "Numero di telefono non specificato."

    raw_clean = clean_phone_input(raw_phone)
    if not raw_clean:
        return None, "Numero di telefono vuoto o non valido."

    raw_digits_only = raw_clean.lstrip("+")
    if len(raw_digits_only) < 6:
        return None, f"Numero di telefono troppo corto ({len(raw_digits_only)} cifre). Verificare il numero."

    def_prefix = re.sub(r"\D", "", str(default_prefix or "39")) or "39"

    if raw_clean.startswith("+"):
        digits = raw_clean[1:]
    elif raw_clean.startswith("00"):
        digits = raw_clean[2:]
    else:
        digits = raw_clean
        if def_prefix == "39":
            if digits.startswith("0") and 6 <= len(digits) <= 11:
                digits = "39" + digits
            elif (
                digits.startswith("39")
                and 11 <= len(digits) <= 13
                and len(digits) > 2
                and digits[2] in ("0", "3")
            ):
                pass
            elif digits.startswith("3") and 8 <= len(digits) <= 10:
                digits = "39" + digits
            else:
                return (
                    None,
                    "Prefisso internazionale mancante o numero non italiano senza '+' (es. +44, +49, +1).",
                )
        else:
            if not digits.startswith(def_prefix) and 6 <= len(digits) <= 11:
                digits = def_prefix + digits

    if len(digits) < 7:
        return None, f"Numero di telefono troppo corto ({len(digits)} cifre). Verificare il numero."
    if len(digits) > 15:
        return None, f"Numero di telefono troppo lungo ({len(digits)} cifre). Verificare il numero."
    if not digits.isdigit():
        return None, "Il numero di telefono deve contenere solo cifre."

    return digits, None


def parse_and_validate_whatsapp_recipients(
    raw_value: str,
    default_prefix: str = "39",
) -> tuple[bool, list[str], Optional[str]]:
    """Analizza ed estrae e validazione whatsapp destinatari (`parse_and_validate_whatsapp_recipients`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        raw_value (str): Parametro relativo a grezzo valore (`raw_value`).
        default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).

    Returns:
        tuple[bool, list[str], Optional[str]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    parts = [p.strip() for p in re.split(r"[,;\n]+", raw_value or "") if p.strip()]
    if not parts:
        return False, [], "Inserire almeno un numero di telefono WhatsApp destinatario."
    seen: set[str] = set()
    normalized_list: list[str] = []
    for raw in parts:
        norm, err = normalize_phone_for_whatsapp(raw, default_prefix=default_prefix)
        if err or not norm:
            return False, [], err or f"Numero WhatsApp non valido: '{raw}'."
        if norm not in seen:
            seen.add(norm)
            normalized_list.append(norm)
    return True, normalized_list, None


def format_phone_display(phone_digits: str) -> str:
    """Formatta e genera l'output per telefono visualizzazione (`format_phone_display`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not phone_digits:
        return ""
    digits = re.sub(r"\D", "", str(phone_digits))
    if digits.startswith("39") and len(digits) == 12 and digits[2] == "3":
        return f"+39 {digits[2:5]} {digits[5:8]} {digits[8:]}"
    if digits.startswith("39") and digits[2:3] == "0":
        return f"+39 {digits[2:]}"
    if len(digits) >= 10:
        return f"+{digits[:2]} {digits[2:5]} {digits[5:]}"
    return f"+{digits}"


def build_whatsapp_web_url(phone_digits: str, message_text: str) -> str:
    """Costruisce e restituisce whatsapp web URL (`build_whatsapp_web_url`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean_digits = re.sub(r"\D", "", str(phone_digits))
    encoded_text = urllib.parse.quote(message_text or "", safe="")
    return f"https://web.whatsapp.com/send?phone={clean_digits}&text={encoded_text}"


def build_whatsapp_desktop_url(phone_digits: str, message_text: str) -> str:
    """Costruisce e restituisce whatsapp desktop URL (`build_whatsapp_desktop_url`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean_digits = re.sub(r"\D", "", str(phone_digits))
    encoded_text = urllib.parse.quote(message_text or "", safe="")
    return f"whatsapp://send?phone={clean_digits}&text={encoded_text}"


def build_whatsapp_universal_url(phone_digits: str, message_text: str) -> str:
    """Costruisce e restituisce whatsapp universale URL (`build_whatsapp_universal_url`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        phone_digits (str): Numero di telefono normalizzato composto da sole cifre con prefisso internazionale.
        message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean_digits = re.sub(r"\D", "", str(phone_digits))
    encoded_text = urllib.parse.quote(message_text or "", safe="")
    return f"https://api.whatsapp.com/send?phone={clean_digits}&text={encoded_text}"


def clean_urls_for_whatsapp(text: str) -> str:
    """Normalizza e trasforma URL per whatsapp (`clean_urls_for_whatsapp`) (del servizio di messaggistica WhatsApp/Telegram).

    Args:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not text:
        return ""
    return re.sub(r"(?i)\bhttps?://", "", text)
