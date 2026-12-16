"""Contratti condivisi e DTO agnostici per il Check-in da Smartphone e la pipeline OCR locale (`services/contracts/checkin.py`).

Questo modulo è condiviso tra `PaoloSoft_Server` e `PaoloSoft_Client`: non importa mai `PyQt6`,
SQLAlchemy o dipendenze server-only.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional, Protocol, runtime_checkable

# Enum GuestType verificati da TeamSystem Hospitality (`TEAMSYSTEM_API.MD` §3.14)
GUEST_TYPE_SINGLE = "SINGLE_GUEST"
GUEST_TYPE_HEAD_OF_FAMILY = "HEAD_OF_FAMILY"
GUEST_TYPE_FAMILY = "FAMILY"
GUEST_TYPE_GROUP_HEAD = "GROUP_HEAD"
GUEST_TYPE_GROUP_MEMBER = "GROUP_MEMBER"

VALID_GUEST_TYPES: tuple[str, ...] = (
    GUEST_TYPE_SINGLE,
    GUEST_TYPE_HEAD_OF_FAMILY,
    GUEST_TYPE_FAMILY,
    GUEST_TYPE_GROUP_HEAD,
    GUEST_TYPE_GROUP_MEMBER,
)

GUARANTOR_GUEST_TYPES: frozenset[str] = frozenset({
    GUEST_TYPE_SINGLE,
    GUEST_TYPE_HEAD_OF_FAMILY,
    GUEST_TYPE_GROUP_HEAD,
})

GUEST_TYPE_LABELS_IT: dict[str, str] = {
    GUEST_TYPE_SINGLE: "Ospite singolo",
    GUEST_TYPE_HEAD_OF_FAMILY: "Capo famiglia",
    GUEST_TYPE_FAMILY: "Membro famiglia",
    GUEST_TYPE_GROUP_HEAD: "Capo gruppo",
    GUEST_TYPE_GROUP_MEMBER: "Membro gruppo",
}

# Mappatura ufficiale codici Polizia di Stato `tipo_alloggiato` (Alloggiati Web Tabella 1)
ALLOGGIATI_GUEST_TYPE_CODES: dict[str, str] = {
    GUEST_TYPE_SINGLE: "16",
    GUEST_TYPE_HEAD_OF_FAMILY: "17",
    GUEST_TYPE_GROUP_HEAD: "18",
    GUEST_TYPE_FAMILY: "19",
    GUEST_TYPE_GROUP_MEMBER: "20",
}

# Limiti ufficiali del tracciato record Alloggiati Web (`WS_ALLOGGIATI Rev. 01`, Tabella 1)
ALLOGGIATI_MAX_LAST_NAME_LEN = 50
ALLOGGIATI_MAX_FIRST_NAME_LEN = 30
ALLOGGIATI_MAX_DOC_NUMBER_LEN = 20
ALLOGGIATI_MAX_STAY_DAYS = 30

# Enum GenderType verificati da TeamSystem Hospitality
GENDER_MALE = "MALE"
GENDER_FEMALE = "FEMALE"
VALID_GENDERS: tuple[str, ...] = (GENDER_MALE, GENDER_FEMALE)

# Codici Polizia di Stato `codeItalianPs` (`DocumentCheckin` / tabella `documenti.csv`)
DOC_CODE_CIE = "IDELE"
DOC_CODE_CI = "IDENT"
DOC_CODE_PASSPORT = "PASOR"
DOC_CODE_DRIVING_LICENSE = "PATEN"
DOC_CODE_PASSPORT_DIPLOMATIC = "PASDI"
DOC_CODE_PASSPORT_SERVICE = "PASSE"
DOC_CODE_ID_DIPLOMATIC = "CIDIP"
DOC_CODE_ID_CERT = "CERID"
DOC_CODE_REFUGEE = "RIFUG"
DOC_CODE_NAUTICAL_LICENSE = "PATNA"

VALID_DOCUMENT_PS_CODES: tuple[str, ...] = (
    DOC_CODE_CIE,
    DOC_CODE_CI,
    DOC_CODE_PASSPORT,
    DOC_CODE_DRIVING_LICENSE,
)

PRIMARY_DOCUMENT_PS_CODES: tuple[str, ...] = (
    DOC_CODE_CIE,
    DOC_CODE_CI,
    DOC_CODE_PASSPORT,
    DOC_CODE_DRIVING_LICENSE,
)

SECONDARY_DOCUMENT_PS_CODES: tuple[str, ...] = (
    DOC_CODE_PASSPORT_DIPLOMATIC,
    DOC_CODE_PASSPORT_SERVICE,
    DOC_CODE_ID_DIPLOMATIC,
    DOC_CODE_ID_CERT,
    DOC_CODE_REFUGEE,
    DOC_CODE_NAUTICAL_LICENSE,
)

DOCUMENT_PS_LABELS_IT: dict[str, str] = {
    DOC_CODE_CIE: "Carta d'Identità Elettronica (CIE)",
    DOC_CODE_CI: "Carta d'Identità",
    DOC_CODE_PASSPORT: "Passaporto Ordinario",
    DOC_CODE_DRIVING_LICENSE: "Patente di Guida",
    DOC_CODE_PASSPORT_DIPLOMATIC: "Passaporto Diplomatico",
    DOC_CODE_PASSPORT_SERVICE: "Passaporto di Servizio",
    DOC_CODE_ID_DIPLOMATIC: "Carta d'Identità Diplomatica",
    DOC_CODE_ID_CERT: "Certificato d'Identità",
    DOC_CODE_REFUGEE: "Titolo di Viaggio Rifugiato Politico",
    DOC_CODE_NAUTICAL_LICENSE: "Patente Nautica",
}

# Livelli di confidenza campo OCR
CONFIDENCE_HIGH = "HIGH"
CONFIDENCE_MEDIUM = "MEDIUM"
CONFIDENCE_LOW = "LOW"

# Stati ciclo di vita sessione, OCR e media
SESSION_STATUS_DRAFT = "DRAFT"
SESSION_STATUS_QUEUED_FOR_PC = "QUEUED_FOR_PC"
SESSION_STATUS_SYNCING = "SYNCING"
SESSION_STATUS_SYNCED_TO_PMS = "SYNCED_TO_PMS"
SESSION_STATUS_ERROR = "ERROR"

VALID_SESSION_STATUSES: tuple[str, ...] = (
    SESSION_STATUS_DRAFT,
    SESSION_STATUS_QUEUED_FOR_PC,
    SESSION_STATUS_SYNCING,
    SESSION_STATUS_SYNCED_TO_PMS,
    SESSION_STATUS_ERROR,
)

OCR_STATUS_PENDING = "PENDING"
OCR_STATUS_PROCESSING = "PROCESSING"
OCR_STATUS_READY = "READY"
OCR_STATUS_NEEDS_REVIEW = "NEEDS_REVIEW"
OCR_STATUS_FAILED = "FAILED"

VALID_OCR_STATUSES: tuple[str, ...] = (
    OCR_STATUS_PENDING,
    OCR_STATUS_PROCESSING,
    OCR_STATUS_READY,
    OCR_STATUS_NEEDS_REVIEW,
    OCR_STATUS_FAILED,
)

MEDIA_ROLE_DOC_FRONT = "DOC_FRONT"
MEDIA_ROLE_DOC_BACK = "DOC_BACK"
MEDIA_ROLE_GUARANTEE_FRONT = "GUARANTEE_FRONT"
MEDIA_ROLE_GUARANTEE_BACK = "GUARANTEE_BACK"
MEDIA_ROLE_AUTH_FORM_SIGNED = "AUTH_FORM_SIGNED"

VALID_MEDIA_ROLES: tuple[str, ...] = (
    MEDIA_ROLE_DOC_FRONT,
    MEDIA_ROLE_DOC_BACK,
    MEDIA_ROLE_GUARANTEE_FRONT,
    MEDIA_ROLE_GUARANTEE_BACK,
    MEDIA_ROLE_AUTH_FORM_SIGNED,
)

# Modalità garanzia operative del Modulo Autorizzazione
GUARANTEE_MODE_CREDIT_CARD = "CREDIT_CARD"
GUARANTEE_MODE_CASH_DEPOSIT = "CASH_DEPOSIT"
GUARANTEE_MODE_NONE = "NONE"

VALID_GUARANTEE_MODES: tuple[str, ...] = (
    GUARANTEE_MODE_CREDIT_CARD,
    GUARANTEE_MODE_CASH_DEPOSIT,
    GUARANTEE_MODE_NONE,
)

AUTH_FORM_LANGUAGES: tuple[str, ...] = ("it", "en", "fr", "es", "de", "ru", "ar")

AUTH_FORM_CAR_OPTIONS: tuple[str, ...] = (
    "",
    "No Auto",
    "1 Auto",
    "2 Auto",
    "3 Auto",
    "1 Van",
    "1 Bus",
    "1 Moto",
)

AUTH_FORM_HOTEL_ROOMS: tuple[str, ...] = (
    "003", "005", "006", "007", "008", "009", "010",
    "101", "102", "103", "104", "105", "106", "107", "108", "109", "110", "111", "112", "114", "115", "116", "118",
    "201", "202", "203", "204", "205", "206", "207", "208", "209", "210", "211", "212", "214", "215", "216", "218",
    "300", "301", "302", "303", "304", "305", "306", "307", "308", "309", "310", "311", "312", "314", "315", "316", "318", "319",
    "Tutto il Gruppo",
)

GUARANTEE_TYPE_CREDIT_CARD_PHOTOS = "CREDIT_CARD_PHOTOS"
GUARANTEE_TYPE_SIGNED_FORM_PDF = "SIGNED_FORM_PDF"
GUARANTEE_TYPE_DEBIT_PREAUTH = "DEBIT_PREAUTH"
GUARANTEE_TYPE_CASH_DEPOSIT = "CASH_DEPOSIT"

VALID_GUARANTEE_TYPES: tuple[str, ...] = (
    GUARANTEE_TYPE_CREDIT_CARD_PHOTOS,
    GUARANTEE_TYPE_SIGNED_FORM_PDF,
    GUARANTEE_TYPE_DEBIT_PREAUTH,
    GUARANTEE_TYPE_CASH_DEPOSIT,
)


@dataclass(frozen=True)
class CatalogCountry:
    """Voce del catalogo Stati/Cittadinanze TeamSystem (`CatalogCountry`).

    Attributes:
        id (str): Identificativo univoco dello Stato su TeamSystem.
        iso_code (str): Codice ISO 3166-1 alpha-2 maiuscolo (es. `'IT'`, `'DE'`).
        iso_code3 (str): Codice ISO 3166-1 alpha-3 maiuscolo (es. `'ITA'`, `'DEU'`).
        name_it (str): Denominazione in lingua italiana (es. `'Italia'`, `'Germania'`).
        name_en (str): Denominazione in lingua inglese (es. `'Italy'`, `'Germany'`).
        language (str): Codice lingua ISO-639-1 minuscolo di default (es. `'it'`, `'de'`).
        code_italian_ps (str): Codice Stato Polizia di Stato / Alloggiati Web.
        istat (str): Codice ISTAT dello Stato.
    """

    id: str
    iso_code: str
    iso_code3: str = ""
    name_it: str = ""
    name_en: str = ""
    language: str = "en"
    code_italian_ps: str = ""
    istat: str = ""


@dataclass(frozen=True)
class CatalogMunicipality:
    """Voce del catalogo Comuni Italiani TeamSystem (`CatalogMunicipality`).

    Attributes:
        id (str): Identificativo univoco del comune su TeamSystem.
        name (str): Nome ufficiale del comune (es. `'ROMA'`, `'MILANO'`).
        province (str): Sigla provincia a 2 lettere maiuscole (es. `'RM'`, `'MI'`).
        postal_code (str): CAP principale del comune.
        istat (str): Codice ISTAT del comune (6 cifre).
        cadastral_code (str): Codice catastale Belfiore (4 caratteri, es. `'H501'`).
        code_italian_ps (str): Codice comune Polizia di Stato / Alloggiati Web.
    """

    id: str
    name: str
    province: str
    postal_code: str = ""
    istat: str = ""
    cadastral_code: str = ""
    code_italian_ps: str = ""


@dataclass(frozen=True)
class CatalogDocumentType:
    """Voce del catalogo Tipi Documento d'Identità TeamSystem (`CatalogDocumentType`).

    Attributes:
        id (str): Identificativo univoco del tipo documento su TeamSystem.
        code_italian_ps (str): Codice Alloggiati Web (es. `'IDELE'`, `'IDENT'`, `'PASOR'`, `'PATEN'`).
        name_it (str): Etichetta italiana visualizzata nella combobox TeamSystem.
        name_en (str): Etichetta inglese opzionale.
    """

    id: str
    code_italian_ps: str
    name_it: str
    name_en: str = ""


@dataclass
class CheckinLookupCatalog:
    """Contenitore in memoria dei cataloghi TeamSystem per la normalizzazione anagrafica (`CheckinLookupCatalog`).

    Attributes:
        countries (list[CatalogCountry]): Elenco completo degli Stati/Cittadinanze.
        municipalities (list[CatalogMunicipality]): Elenco dei Comuni italiani.
        document_types (list[CatalogDocumentType]): Elenco dei tipi documento di identità.
    """

    countries: list[CatalogCountry] = field(default_factory=list)
    municipalities: list[CatalogMunicipality] = field(default_factory=list)
    document_types: list[CatalogDocumentType] = field(default_factory=list)

    def find_italy(self) -> Optional[CatalogCountry]:
        """Restituisce la voce del catalogo corrispondente all'Italia (`iso_code == 'IT'`) (`find_italy`).

        Returns:
            Optional[CatalogCountry]: Voce Italia se presente nel catalogo, altrimenti `None`.
        """
        for country in self.countries:
            if (country.iso_code or "").strip().upper() == "IT":
                return country
        return None


@dataclass
class FieldConfidence:
    """Metadati di affidabilità, provenienza e auto-compilazione di un singolo campo estratto (`FieldConfidence`).

    Attributes:
        level (str): Livello di confidenza (`'HIGH'`, `'MEDIUM'`, `'LOW'`).
        source (str): Origine del valore (es. `'MRZ+VLM'`, `'MRZ'`, `'CF'`, `'VLM'`, `'AUTO_RESIDENCE'`, `'MANUAL'`).
        auto_filled (bool): `True` se il campo è stato stimato/precompilato automaticamente (es. residenza da cittadinanza).
        note (str): Nota breve esplicativa mostrata all'operatore in fase di revisione.
    """

    level: str = CONFIDENCE_LOW
    source: str = "UNKNOWN"
    auto_filled: bool = False
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serializza i metadati di confidenza in dizionario JSON-safe (`to_dict`).

        Returns:
            dict[str, Any]: Dizionario pronto per persistenza o risposta HTTP.
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> FieldConfidence:
        """Ricostruisce un'istanza di `FieldConfidence` da dizionario (`from_dict`).

        Args:
            data (Optional[dict[str, Any]]): Dizionario sorgente.

        Returns:
            FieldConfidence: Istanza normalizzata.
        """
        if not isinstance(data, dict):
            return cls()
        return cls(
            level=str(data.get("level") or CONFIDENCE_LOW).upper(),
            source=str(data.get("source") or "UNKNOWN"),
            auto_filled=bool(data.get("auto_filled", False)),
            note=str(data.get("note") or ""),
        )


@dataclass
class GuestAddressData:
    """Indirizzo o luogo geografico normalizzato secondo il modello TeamSystem `AddressInput` (`GuestAddressData`).

    Attributes:
        country_id (Optional[str]): ID TeamSystem dello Stato (`Country.id`).
        country_iso (Optional[str]): Codice ISO-2 dello Stato (es. `'IT'`, `'DE'`).
        country_name (Optional[str]): Nome leggibile dello Stato.
        municipality_id (Optional[str]): ID TeamSystem del comune italiano (`Municipality.id`).
        province (Optional[str]): Sigla provincia italiana a 2 caratteri (es. `'RM'`).
        city (Optional[str]): Nome comune italiano o città estera.
        address (Optional[str]): Via/piazza e numero civico (usato per la residenza).
        postal_code (Optional[str]): CAP opzionale.
    """

    country_id: Optional[str] = None
    country_iso: Optional[str] = None
    country_name: Optional[str] = None
    municipality_id: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    postal_code: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Serializza l'indirizzo in dizionario JSON-safe (`to_dict`).

        Returns:
            dict[str, Any]: Dizionario dei campi geografici.
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> GuestAddressData:
        """Ricostruisce un `GuestAddressData` da dizionario (`from_dict`).

        Args:
            data (Optional[dict[str, Any]]): Dizionario sorgente.

        Returns:
            GuestAddressData: Istanza normalizzata.
        """
        if not isinstance(data, dict):
            return cls()
        return cls(
            country_id=data.get("country_id"),
            country_iso=data.get("country_iso"),
            country_name=data.get("country_name"),
            municipality_id=data.get("municipality_id"),
            province=data.get("province"),
            city=data.get("city"),
            address=data.get("address"),
            postal_code=data.get("postal_code"),
        )


@dataclass
class GuestDocumentData:
    """Dati del documento d'identità normalizzati per `PersonIdentificationDocumentInput` (`GuestDocumentData`).

    Attributes:
        document_id (Optional[str]): ID TeamSystem del tipo documento (`IdentificationDocument.id`).
        document_ps_code (Optional[str]): Codice Polizia di Stato (`'IDELE'`, `'IDENT'`, `'PASOR'`, `'PATEN'`).
        document_label (Optional[str]): Etichetta leggibile del tipo documento.
        number (Optional[str]): Numero documento in maiuscolo senza spazi superflui.
        expiration_date (Optional[str]): Data di scadenza ISO `'YYYY-MM-DD'`.
        issue_date (Optional[str]): Data di rilascio ISO `'YYYY-MM-DD'` opzionale.
        issue_country_id (Optional[str]): ID TeamSystem dello Stato di emissione (`countryId`).
        issue_country_iso (Optional[str]): Codice ISO-2 dello Stato di emissione.
        issue_country_name (Optional[str]): Nome leggibile dello Stato di emissione.
        issue_city (Optional[str]): Nome del comune italiano di emissione (`city`), oppure `None` per documenti esteri.
        release_by (Optional[str]): Ente emittente opzionale (es. `'COMUNE DI ROMA'`, `'MINISTERO INTERNO'`).
    """

    document_id: Optional[str] = None
    document_ps_code: Optional[str] = None
    document_label: Optional[str] = None
    number: Optional[str] = None
    expiration_date: Optional[str] = None
    issue_date: Optional[str] = None
    issue_country_id: Optional[str] = None
    issue_country_iso: Optional[str] = None
    issue_country_name: Optional[str] = None
    issue_city: Optional[str] = None
    release_by: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Serializza i dati del documento in dizionario JSON-safe (`to_dict`).

        Returns:
            dict[str, Any]: Dizionario strutturato del documento.
        """
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> GuestDocumentData:
        """Ricostruisce un `GuestDocumentData` da dizionario (`from_dict`).

        Args:
            data (Optional[dict[str, Any]]): Dizionario sorgente.

        Returns:
            GuestDocumentData: Istanza normalizzata.
        """
        if not isinstance(data, dict):
            return cls()
        return cls(
            document_id=data.get("document_id"),
            document_ps_code=data.get("document_ps_code"),
            document_label=data.get("document_label"),
            number=data.get("number"),
            expiration_date=data.get("expiration_date"),
            issue_date=data.get("issue_date"),
            issue_country_id=data.get("issue_country_id"),
            issue_country_iso=data.get("issue_country_iso"),
            issue_country_name=data.get("issue_country_name"),
            issue_city=data.get("issue_city"),
            release_by=data.get("release_by"),
        )


@dataclass
class ExtractedGuestData:
    """Anagrafica ospite completa pronta per revisione operatore e invio a TeamSystem (`ExtractedGuestData`).

    Attributes:
        guest_type (str): Ruolo Alloggiati/TeamSystem (`'SINGLE_GUEST'` di default).
        last_name (str): Cognome dell'ospite.
        first_name (str): Nome dell'ospite.
        gender (Optional[str]): Genere TeamSystem (`'MALE'` o `'FEMALE'`).
        birth_date (Optional[str]): Data di nascita ISO `'YYYY-MM-DD'`.
        birth_address (GuestAddressData): Luogo di nascita normalizzato.
        residence_address (GuestAddressData): Residenza normalizzata (eventualmente auto-compilata).
        citizenship_country_id (Optional[str]): ID TeamSystem della cittadinanza (`nationalityId`).
        citizenship_iso (Optional[str]): Codice ISO-2 della cittadinanza (es. `'IT'`).
        citizenship_name (Optional[str]): Nome leggibile della cittadinanza.
        language (str): Codice lingua ISO-639-1 minuscolo (es. `'it'`, `'en'`).
        fiscal_code (Optional[str]): Codice Fiscale italiano (16 caratteri) se presente/valido.
        document (Optional[GuestDocumentData]): Dati del documento d'identità (obbligatori per `SINGLE_GUEST`, `HEAD_OF_FAMILY`, `GROUP_HEAD`).
    """

    guest_type: str = GUEST_TYPE_SINGLE
    last_name: str = ""
    first_name: str = ""
    gender: Optional[str] = None
    birth_date: Optional[str] = None
    birth_address: GuestAddressData = field(default_factory=GuestAddressData)
    residence_address: GuestAddressData = field(default_factory=GuestAddressData)
    citizenship_country_id: Optional[str] = None
    citizenship_iso: Optional[str] = None
    citizenship_name: Optional[str] = None
    language: str = "it"
    fiscal_code: Optional[str] = None
    document: Optional[GuestDocumentData] = field(default_factory=GuestDocumentData)

    def to_dict(self) -> dict[str, Any]:
        """Serializza l'intera anagrafica ospite in dizionario JSON-safe (`to_dict`).

        Returns:
            dict[str, Any]: Dizionario completo serializzabile in JSON.
        """
        return {
            "guest_type": self.guest_type,
            "last_name": self.last_name,
            "first_name": self.first_name,
            "gender": self.gender,
            "birth_date": self.birth_date,
            "birth_address": self.birth_address.to_dict(),
            "residence_address": self.residence_address.to_dict(),
            "citizenship_country_id": self.citizenship_country_id,
            "citizenship_iso": self.citizenship_iso,
            "citizenship_name": self.citizenship_name,
            "language": self.language,
            "fiscal_code": self.fiscal_code,
            "document": self.document.to_dict() if self.document is not None else None,
        }

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> ExtractedGuestData:
        """Ricostruisce un'istanza di `ExtractedGuestData` da dizionario (`from_dict`).

        Args:
            data (Optional[dict[str, Any]]): Dizionario sorgente.

        Returns:
            ExtractedGuestData: Istanza popolata con sottostrutture normalizzate.
        """
        if not isinstance(data, dict):
            return cls()
        raw_doc = data.get("document")
        return cls(
            guest_type=str(data.get("guest_type") or GUEST_TYPE_SINGLE),
            last_name=str(data.get("last_name") or ""),
            first_name=str(data.get("first_name") or ""),
            gender=data.get("gender"),
            birth_date=data.get("birth_date"),
            birth_address=GuestAddressData.from_dict(data.get("birth_address")),
            residence_address=GuestAddressData.from_dict(data.get("residence_address")),
            citizenship_country_id=data.get("citizenship_country_id"),
            citizenship_iso=data.get("citizenship_iso"),
            citizenship_name=data.get("citizenship_name"),
            language=str(data.get("language") or "it").strip().lower() or "it",
            fiscal_code=data.get("fiscal_code"),
            document=GuestDocumentData.from_dict(raw_doc) if isinstance(raw_doc, dict) else None,
        )


@dataclass
class OcrExtractionResult:
    """Risultato completo della pipeline OCR locale (MRZ + VLM + CF + riconciliazione) (`OcrExtractionResult`).

    Attributes:
        ocr_status (str): Esito complessivo (`'READY'`, `'NEEDS_REVIEW'`, `'FAILED'`).
        guest (ExtractedGuestData): Anagrafica ospite normalizzata e riconciliata.
        field_confidence (dict[str, FieldConfidence]): Mappa campo -> confidenza/sorgente/auto-fill.
        warnings (list[str]): Avvisi leggibili in italiano per l'operatore (es. scadenza, auto-compilazione, conflitti).
        warning_codes (list[str]): Codici macchina degli avvisi (es. `'EXPIRED_DOCUMENT'`, `'RESIDENCE_AUTO_FILLED'`).
        mrz_valid (bool): `True` se è stata rilevata una MRZ ICAO con check-digit validi.
        fiscal_code_valid (bool): `True` se è stato verificato un Codice Fiscale italiano valido.
        raw_vlm_payload (dict[str, Any]): Payload grezzo restituito dal VLM (utile per debug/audit).
        elapsed_ms (int): Durata totale dell'estrazione in millisecondi.
    """

    ocr_status: str
    guest: ExtractedGuestData
    field_confidence: dict[str, FieldConfidence] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    warning_codes: list[str] = field(default_factory=list)
    mrz_valid: bool = False
    fiscal_code_valid: bool = False
    raw_vlm_payload: dict[str, Any] = field(default_factory=dict)
    elapsed_ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        """Serializza il risultato OCR in dizionario JSON-safe (`to_dict`).

        Returns:
            dict[str, Any]: Dizionario pronto per salvataggio DB o risposta REST.
        """
        return {
            "ocr_status": self.ocr_status,
            "guest": self.guest.to_dict(),
            "field_confidence": {k: v.to_dict() for k, v in self.field_confidence.items()},
            "warnings": list(self.warnings),
            "warning_codes": list(self.warning_codes),
            "mrz_valid": self.mrz_valid,
            "fiscal_code_valid": self.fiscal_code_valid,
            "elapsed_ms": self.elapsed_ms,
        }


@dataclass(frozen=True)
class VisionOcrHealth:
    """Stato di salute del runtime VLM/OCR locale (`VisionOcrHealth`).

    Attributes:
        reachable (bool): `True` se il servizio HTTP Ollama risponde correttamente.
        model_available (bool): `True` se il modello VLM configurato risulta scaricato sul server.
        base_url (str): URL base interrogato.
        configured_model (str): Modello VLM configurato in `config.json`.
        available_models (tuple[str, ...]): Elenco dei tag modello disponibili su Ollama.
        error (Optional[str]): Eventuale messaggio diagnostico in caso di anomalia.
    """

    reachable: bool
    model_available: bool
    base_url: str
    configured_model: str
    available_models: tuple[str, ...] = ()
    error: Optional[str] = None


@runtime_checkable
class VisionOcrProvider(Protocol):
    """Interfaccia astratta del provider VLM per l'estrazione strutturata da immagini documento (`VisionOcrProvider`)."""

    def health_check(self) -> VisionOcrHealth:
        """Verifica la disponibilità del runtime AI e la presenza del modello VLM configurato (`health_check`).

        Returns:
            VisionOcrHealth: Stato di salute del runtime VLM.
        """
        ...

    def extract_document(
        self,
        images_jpeg_bytes: list[bytes],
        *,
        hint_document_type: Optional[str] = None,
    ) -> dict[str, Any]:
        """Estrae i campi anagrafici grezzi da una o più immagini del documento (fronte/retro) (`extract_document`).

        Args:
            images_jpeg_bytes (list[bytes]): Lista di immagini JPEG/PNG normalizzate (tipicamente `[fronte]` o `[fronte, retro]`).
            hint_document_type (Optional[str]): Suggerimento opzionale sul tipo documento (`'IDELE'`, `'PASOR'`, ecc.).

        Returns:
            dict[str, Any]: Dizionario JSON grezzo con i campi anagrafici e le eventuali righe `mrz_lines`.
        """
        ...


@dataclass
class CreditCardExtractedData:
    """Dati estratti da OCR locale per la carta di credito a garanzia (mantenuti esclusivamente in RAM) (`CreditCardExtractedData`).

    Attributes:
        card_number (Optional[str]): Numero carta formattato (es. `'4532 1234 5678 9010'`). Mai persistito su DB.
        card_holder (Optional[str]): Nome intestatario stampato sulla carta. Mai persistito su DB.
        card_expiry (Optional[str]): Scadenza normalizzata `MM/YY`. Mai persistita su DB.
        card_cvv (Optional[str]): Codice CVV/CVC (3-4 cifre). Mai persistito su DB.
        card_brand (Optional[str]): Circuito rilevato (`VISA`, `MASTERCARD`, `AMEX`, `DINERS`, `DISCOVER`, `JCB`, `UNIONPAY`, `RUPAY`, `ELO`, `MAESTRO`, `VPAY`, `PAGOBANCOMAT`, `UNKNOWN`).
        card_last4 (Optional[str]): Ultime 4 cifre della carta per visualizzazione sicura.
        luhn_valid (bool): `True` se il numero carta supera il controllo Luhn.
        ocr_engine (str): Motore utilizzato (`'classic'`, `'ai'`, `'classic+ai'`, `'manual'`).
        warnings (list[str]): Avvisi operativi leggibili in italiano.
        cvv_candidates (list[str]): Eventuali codici di sicurezza candidati su carte multifunzione (solo RAM).
        is_bancomat_only (bool): `True` se la carta risulta solo Bancomat/PagoBANCOMAT senza circuito di credito/debito internazionale.
        holder_auto_filled (bool): `True` se l'intestatario è stato precompilato automaticamente dal firmatario/Ospite 1.
        holder_source (str): Origine dell'intestatario (`'card_ocr'`, `'card_ai'`, `'guest_fallback'`, `'manual'`, `'none'`).
    """

    card_number: Optional[str] = None
    card_holder: Optional[str] = None
    card_expiry: Optional[str] = None
    card_cvv: Optional[str] = None
    card_brand: Optional[str] = None
    card_last4: Optional[str] = None
    luhn_valid: bool = False
    ocr_engine: str = "classic"
    warnings: list[str] = field(default_factory=list)
    cvv_candidates: list[str] = field(default_factory=list)
    is_bancomat_only: bool = False
    holder_auto_filled: bool = False
    holder_source: str = "none"

    def to_dict(self) -> dict[str, Any]:
        """Serializza tutti i campi estratti della carta per uso esclusivo in RAM (`to_dict`).

        Returns:
            dict[str, Any]: Dizionario completo dei campi carta.
        """
        return asdict(self)

    def to_safe_summary_dict(self) -> dict[str, Any]:
        """Restituisce il riepilogo non-PCI sicuro per persistenza DB e log (privo di PAN/CVV/Scadenza/Intestatario) (`to_safe_summary_dict`).

        Returns:
            dict[str, Any]: Dizionario sicuro con sole informazioni non sensibili.
        """
        return {
            "card_brand": self.card_brand,
            "card_last4": self.card_last4,
            "luhn_valid": bool(self.luhn_valid),
            "ocr_engine": self.ocr_engine,
            "has_pan": bool(self.card_number),
            "has_cvv": bool(self.card_cvv),
            "has_expiry": bool(self.card_expiry),
            "has_holder": bool(self.card_holder),
            "cvv_candidates_count": len(self.cvv_candidates),
            "is_bancomat_only": bool(self.is_bancomat_only),
            "holder_auto_filled": bool(self.holder_auto_filled),
            "holder_source": str(self.holder_source or ("guest_fallback" if self.holder_auto_filled else ("card_ocr" if self.card_holder else "none"))),
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> CreditCardExtractedData:
        """Ricostruisce un'istanza di `CreditCardExtractedData` da dizionario (`from_dict`).

        Args:
            data (Optional[dict[str, Any]]): Dizionario sorgente.

        Returns:
            CreditCardExtractedData: Istanza normalizzata.
        """
        if not isinstance(data, dict):
            return cls()
        raw_warnings = data.get("warnings")
        raw_cvv_cands = data.get("cvv_candidates")
        holder_val = data.get("card_holder")
        auto_val = bool(data.get("holder_auto_filled", False))
        src_val = str(data.get("holder_source") or "").strip().lower()
        if src_val not in ("card_ocr", "card_ai", "guest_fallback", "manual", "none"):
            if auto_val and holder_val:
                src_val = "guest_fallback"
            elif holder_val:
                eng = str(data.get("ocr_engine") or "classic").strip().lower()
                src_val = "manual" if eng == "manual" else ("card_ai" if eng == "ai" else "card_ocr")
            else:
                src_val = "none"
        return cls(
            card_number=data.get("card_number"),
            card_holder=holder_val,
            card_expiry=data.get("card_expiry"),
            card_cvv=data.get("card_cvv"),
            card_brand=data.get("card_brand"),
            card_last4=data.get("card_last4"),
            luhn_valid=bool(data.get("luhn_valid", False)),
            ocr_engine=str(data.get("ocr_engine") or "classic"),
            warnings=[str(w) for w in raw_warnings] if isinstance(raw_warnings, list) else [],
            cvv_candidates=[str(c) for c in raw_cvv_cands if str(c).strip()] if isinstance(raw_cvv_cands, list) else [],
            is_bancomat_only=bool(data.get("is_bancomat_only", False)),
            holder_auto_filled=auto_val,
            holder_source=src_val,
        )
