"""Modulo `core/property_profile.py` dedicato a struttura / proprietà profilo struttura (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from functools import lru_cache
import json
import os
from typing import Any, Optional

from core.paths import app_dir

PROPERTY_PROFILE_FILENAME = "property_profile.json"


@dataclass(frozen=True)
class PmsRoomCodeRule:
    """Classe `PmsRoomCodeRule` che rappresenta e gestisce PMS TeamSystem camera codice regola (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        keywords (tuple[str, ...]): Parametro relativo a keywords (`keywords`).
        twin_code (Optional[str]): Stringa o testo per twin codice (`twin_code`).
        exclude_keywords (tuple[str, ...]): Parametro relativo a exclude keywords (`exclude_keywords`).
        exclude_if_candidate_present (tuple[str, ...]): Parametro relativo a exclude se candidato presente (`exclude_if_candidate_present`).
    """

    code: str
    keywords: tuple[str, ...]
    twin_code: Optional[str] = None
    exclude_keywords: tuple[str, ...] = ()
    exclude_if_candidate_present: tuple[str, ...] = ()


@dataclass(frozen=True)
class PropertyProfile:
    """Classe `PropertyProfile` che rappresenta e gestisce struttura / proprietà profilo struttura (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        hotel_name (str): Denominazione della struttura alberghiera.
        short_hotel_name (str): Stringa o testo per short hotel nome (`short_hotel_name`).
        brand_alt_text (str): Stringa o testo per circuito carta alt testo (`brand_alt_text`).
        banner_alt_text (str): Stringa o testo per banner alt testo (`banner_alt_text`).
        website_url (str): Indirizzo URL/URI per website URL (`website_url`).
        website_display (str): Parametro relativo a website visualizzazione (`website_display`).
        info_email (str): Parametro relativo a informazioni email (`info_email`).
        phone_display (str): Parametro relativo a telefono visualizzazione (`phone_display`).
        mobile_display (str): Parametro relativo a mobile visualizzazione (`mobile_display`).
        address_line1 (str): Parametro relativo a indirizzo line1 (`address_line1`).
        address_line2 (str): Parametro relativo a indirizzo line2 (`address_line2`).
        whatsapp_url (str): Indirizzo URL/URI per whatsapp URL (`whatsapp_url`).
    """

    hotel_name: str = "Hotel & Resort Tre Fontane Luxury ****"
    short_hotel_name: str = "Hotel & Resort Tre Fontane"
    brand_alt_text: str = "Resort Tre Fontane Luxury"
    banner_alt_text: str = "Resort Tre Fontane Banner"

    # Contact & web presence
    website_url: str = "https://www.resorttrefontane.it/"
    website_display: str = "www.resorttrefontane.it"
    info_email: str = "info@resorttrefontane.com"
    phone_display: str = "+39 081 18676231"
    mobile_display: str = "+39 351 0119819"
    address_line1: str = "Corso Garibaldi, 235"
    address_line2: str = "80055 Portici, Napoli (NA)"
    whatsapp_url: str = "https://wa.me/393510119819"
    facebook_url: str = "https://www.facebook.com/resorttrefontaneluxury"
    linkedin_url: str = "https://www.linkedin.com/company/resort-tre-fontane-luxury"
    instagram_url: str = "https://www.instagram.com/resorttrefontaneluxury"
    tiktok_url: str = "https://www.tiktok.com/@resorttrefontane"

    # Signature image assets
    signature_logo_url: str = (
        "https://mailfile.it/newuismart/download?uid=@1."
        "eTZXejlIMXhINWxqNkJwbnRVUjJjRHcrVTFkOXN3OGx1RWtOVkFFSkl6RkMyVVl5ODFhT1FlbG5ZTG1KUysxTw=="
    )
    signature_banner_url: str = (
        "https://mailfile.it/newuismart/download?uid=@1."
        "eTZXejlIMXhINWxqNkJwbnRVUjJjQnBvcE9iSEZyNTZYTlVrZlRTVzR6MkhJQzRyRHd5eFBDOFNaeWRYRVBURQ=="
    )
    signature_facebook_icon_url: str = (
        "https://mailfile.it/newuismart/download?uid=@1."
        "eTZXejlIMXhINWxqNkJwbnRVUjJjSjEybzByMXozTWRDZ0Fkc3BJTXpIekMwTEM5RWRrdUt6eEhZd2R3akw2Nw=="
    )
    signature_linkedin_icon_url: str = (
        "https://mailfile.it/newuismart/download?uid=@1."
        "eTZXejlIMXhINWxqNkJwbnRVUjJjR0Q1OHlsNnd0WEtxZGxEVUl2dkZrMEwvbEJmbStDckFuMXE0ZzVKc3pvRA=="
    )
    signature_instagram_icon_url: str = (
        "https://mailfile.it/newuismart/download?uid=@1."
        "eTZXejlIMXhINWxqNkJwbnRVUjJjQUdBYzhWa1pLb0w5bENzdk80a2NqQ25OMTB6SmkyaXFML1BRZHc4am9yZQ=="
    )
    signature_whatsapp_icon_url: str = (
        "https://mailfile.it/newuismart/download?uid=@1."
        "eTZXejlIMXhINWxqNkJwbnRVUjJjQkthM3orOEd0d1dxTllDWks5Y3VuSHZ2M2NZZ0VJQ0dzc0VqbHZnQVpoeg=="
    )
    signature_tiktok_icon_url: str = (
        "https://mailfile.it/newuismart/download?uid=@1."
        "eTZXejlIMXhINWxqNkJwbnRVUjJjRk50QlFrWGljaTF2b0hhbkFSY2dnRXY3T09VWkhYRm1Kd1hMbFgvaXpQdQ=="
    )

    # UI example placeholders
    restaurant_email_placeholder: str = "es. ristorante@resorttrefontane.it, direzione@resorttrefontane.it"
    admin_email_placeholder: str = "es. direzione@resorttrefontane.it, amministrazione@resorttrefontane.it"

    # External PMS / Booking Engine defaults
    check_in_time: str = "15:00"
    check_out_time: str = "11:00"
    default_pms_url: str = "https://hospitality-pms.teamsystem.cloud/login"
    default_booking_engine_url: str = "https://hospitality-guest.teamsystem.cloud/booking-engine/resort-tre-fontane"
    default_teya_url: str = "https://business.teya.com"
    default_teya_description_template: str = "Soggiorno in {room_name} dal {check_in} al {check_out}, {guest_name}"

    # PMS Room Code Mapping Configuration
    pms_unambiguous_token_codes: tuple[str, ...] = (
        "MATDIS",
        "STD_MAT",
        "DLX_MAT",
        "DLX_TWN",
        "JSUIT",
        "LUX_TR",
        "LUX_QDR",
        "SUI_CINE",
        "SUI_TWN",
        "SUI_VASC",
        "EXL",
    )
    pms_exact_token_codes: tuple[str, ...] = ("SUITE", "RES")
    pms_room_rules: tuple[PmsRoomCodeRule, ...] = field(
        default_factory=lambda: (
            PmsRoomCodeRule(
                code="MATDIS",
                keywords=(
                    "disabil",
                    "accessibil",
                    "wheelchair",
                    "handicap",
                    "behindert",
                    "mobilite reduite",
                    "movilidad reducida",
                    "matdis",
                ),
            ),
            PmsRoomCodeRule(
                code="SUI_VASC",
                keywords=("jacuzzi", "vasca", "idromassaggio", "whirlpool"),
            ),
            PmsRoomCodeRule(code="SUI_CINE", keywords=("cinema",)),
            PmsRoomCodeRule(code="EXL", keywords=("exclusive", "esclusiv")),
            PmsRoomCodeRule(code="JSUIT", keywords=("junior",)),
            PmsRoomCodeRule(
                code="SUITE",
                twin_code="SUI_TWN",
                keywords=(
                    "suite king",
                    "king sea view",
                    "king vista mare",
                    "king meerblick",
                    "king vue mer",
                ),
            ),
            PmsRoomCodeRule(
                code="SUITE",
                twin_code="SUI_TWN",
                keywords=("suite",),
                exclude_keywords=("junior", "cinema", "jacuzzi", "vasca", "exclusive", "esclusiv"),
            ),
            PmsRoomCodeRule(code="RES", keywords=("residence", "appartament", "apartment")),
            PmsRoomCodeRule(code="LUX_QDR", keywords=("quadrupl", "vierbett", "cuadrupl", "4 pax")),
            PmsRoomCodeRule(code="LUX_TR", keywords=("tripl", "dreibett")),
            PmsRoomCodeRule(
                code="DLX_MAT",
                twin_code="DLX_TWN",
                keywords=("deluxe", "de luxe"),
            ),
            PmsRoomCodeRule(
                code="STD_MAT",
                keywords=(
                    "standard",
                    "uso singolo",
                    "single use",
                    "singola",
                    "single room",
                    "einzelzimmer",
                    "chambre individuelle",
                    "habitacion individual",
                    "dus",
                    "matrimoniale",
                    "doppia",
                    "double room",
                    "doppelzimmer",
                    "chambre double",
                    "habitacion doble",
                ),
                exclude_if_candidate_present=("MATDIS",),
            ),
        )
    )

    pms_room_code_labels: tuple[tuple[str, str], ...] = (
        ("STD_MAT", "Camera Standard Matrimoniale / DUS"),
        ("MATDIS", "Camera Standard Accessibile / Disabili"),
        ("DLX_MAT", "Camera Deluxe Matrimoniale"),
        ("DLX_TWN", "Camera Deluxe Twin"),
        ("LUX_TR", "Camera Tripla / Luxury Tripla"),
        ("LUX_QDR", "Camera Quadrupla / Luxury Quadrupla"),
        ("JSUIT", "Junior Suite"),
        ("SUITE", "Suite"),
        ("SUI_TWN", "Suite Twin"),
        ("SUI_CINE", "Suite Cinema"),
        ("SUI_VASC", "Suite con Vasca / Jacuzzi"),
        ("EXL", "Exclusive Suite"),
        ("RES", "Residence / Appartamento"),
    )

    # Initial seed operator signatures and meeting space defaults
    default_operators: tuple[tuple[str, str, bool], ...] = (
        ("Paolo Taranto", "Booking Department", True),
        ("Valerio Esposito", "Booking Department", False),
        ("Gennaro Raucci", "Booking Department", False),
        ("Sara Barrella", "Booking Department", False),
        ("Martina Amato", "Booking Department", False),
        ("Luigi Esposito", "Front Office Manager", False),
        ("Miryam Fontana", "General Manager", False),
        ("Giulio Paternesi", "Booking Department", False),
        ("Alessio Vito", "Booking Department", False),
    )
    default_meeting_room_name: str = "Julia"


DEFAULT_PROPERTY_PROFILE = PropertyProfile()


def get_property_profile_path() -> str:
    """Recupera e restituisce struttura / proprietà profilo struttura percorso (`get_property_profile_path`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    return os.path.join(app_dir(), PROPERTY_PROFILE_FILENAME)


def _coerce_profile_overrides(raw: dict[str, Any]) -> dict[str, Any]:
    """Esegue l'operazione di coerce profilo struttura sovrascritture (`_coerce_profile_overrides`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        raw (dict[str, Any]): Dato grezzo non ancora parsato o normalizzato.

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    valid_names = {f.name for f in fields(PropertyProfile)}
    cleaned: dict[str, Any] = {}
    for key, val in raw.items():
        if key not in valid_names:
            continue
        if key == "default_operators" and isinstance(val, list):
            ops: list[tuple[str, str, bool]] = []
            for entry in val:
                if isinstance(entry, (list, tuple)) and len(entry) >= 2:
                    ops.append((str(entry[0]), str(entry[1]), bool(entry[2]) if len(entry) > 2 else False))
            cleaned[key] = tuple(ops)
        elif key in ("pms_unambiguous_token_codes", "pms_exact_token_codes") and isinstance(val, list):
            cleaned[key] = tuple(str(x) for x in val)
        elif key == "pms_room_rules" and isinstance(val, list):
            rules: list[PmsRoomCodeRule] = []
            for item in val:
                if isinstance(item, dict) and item.get("code"):
                    rules.append(
                        PmsRoomCodeRule(
                            code=str(item["code"]),
                            keywords=tuple(str(k) for k in item.get("keywords") or ()),
                            twin_code=str(item["twin_code"]) if item.get("twin_code") else None,
                            exclude_keywords=tuple(str(k) for k in item.get("exclude_keywords") or ()),
                            exclude_if_candidate_present=tuple(
                                str(k) for k in item.get("exclude_if_candidate_present") or ()
                            ),
                        )
                    )
            cleaned[key] = tuple(rules)
        elif isinstance(val, str):
            cleaned[key] = val
    return cleaned


@lru_cache(maxsize=1)
def get_property_profile() -> PropertyProfile:
    """Recupera e restituisce struttura / proprietà profilo struttura (`get_property_profile`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        PropertyProfile: Istanza di `PropertyProfile` risultante dall'esecuzione.
    """
    path = get_property_profile_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                overrides = _coerce_profile_overrides(raw)
                return PropertyProfile(**overrides)
        except Exception:
            pass
    return DEFAULT_PROPERTY_PROFILE


def reload_property_profile() -> PropertyProfile:
    """Aggiorna e sincronizza struttura / proprietà profilo struttura (`reload_property_profile`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        PropertyProfile: Istanza di `PropertyProfile` risultante dall'esecuzione.
    """
    get_property_profile.cache_clear()
    return get_property_profile()
