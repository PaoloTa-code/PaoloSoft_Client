"""Modelli DTO pure-Python e cache cataloghi HTTP per il Thin Client PaoloSoft (`api_sdk.remote_catalogs`)."""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import RLock
from typing import Any, ClassVar, Optional

from api_sdk.client import get_shared_api_client

CATALOG_ENTITY_BY_MODEL_NAME: dict[str, str] = {
    "DocStatus": "doc_statuses",
    "RoomType": "room_types",
    "MeetingRoom": "meeting_rooms",
    "RatePlan": "rate_plans",
    "Supplement": "supplements",
    "PaymentMethod": "payment_methods",
    "BoardBasis": "board_bases",
    "TemplateSection": "template_sections",
    "DocumentEnding": "document_endings",
    "SupportedLanguage": "languages",
}

CATALOG_TRANSLATABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "doc_statuses": ("name",),
    "room_types": ("name", "description"),
    "meeting_rooms": ("name", "description"),
    "meeting_room_layout": ("name",),
    "rate_plans": ("name", "conditions_text"),
    "supplements": ("name", "description"),
    "payment_methods": ("name", "instructions_text", "confirmation_text"),
    "board_bases": ("name", "description"),
    "template_sections": ("title", "content_text"),
    "document_endings": ("name", "text"),
}


def catalog_entity_key(model_or_key: Any) -> str:
    """Risolve la chiave REST `/api/v1/catalogs/{key}` a partire da classe ORM o stringa (`catalog_entity_key`).

    Args:
        model_or_key (Any): Classe ORM, DTO remoto o chiave testuale catalogo.

    Returns:
        str: Chiave normalizzata del catalogo (es. `'room_types'` oppure `'languages'`).
    """
    if isinstance(model_or_key, str):
        clean = model_or_key.strip()
        if clean in CATALOG_ENTITY_BY_MODEL_NAME:
            return CATALOG_ENTITY_BY_MODEL_NAME[clean]
        return clean.lower()
    explicit = getattr(model_or_key, "entity_type", None) or getattr(model_or_key, "__entity_type__", None)
    if explicit:
        return str(explicit).strip().lower()
    name = getattr(model_or_key, "__name__", "") or type(model_or_key).__name__
    return CATALOG_ENTITY_BY_MODEL_NAME.get(name, name.lower())


class TranslatableDtoMixin:
    """Mixin pure-Python con la stessa interfaccia di `TranslatableMixin` per i record catalogo HTTP (`TranslatableDtoMixin`).

    Attributes:
        translations (dict[str, dict[str, str]]): Mappa `{field: {lang_code: text}}`.
        TRANSLATABLE_FIELDS (tuple[str, ...]): Campi multilingua supportati dall'oggetto.
    """

    TRANSLATABLE_FIELDS: ClassVar[tuple[str, ...]] = ()
    translations: dict[str, dict[str, str]]

    def get_translations_map(self, field_name: str) -> dict[str, str]:
        """Restituisce la mappa `{lang: testo}` di un campo multilingua (`get_translations_map`).

        Args:
            field_name (str): Nome del campo traducibile.

        Returns:
            dict[str, str]: Dizionario lingua -> testo normalizzato.
        """
        raw = getattr(self, "translations", None) or {}
        if not isinstance(raw, dict):
            return {}
        block = raw.get(field_name)
        if not isinstance(block, dict):
            return {}
        return {str(k).strip().upper(): str(v) for k, v in block.items() if v is not None}

    def get_raw_localized(self, field_name: str, lang_code: Any) -> str:
        """Restituisce il valore grezzo nella sola lingua richiesta senza fallback (`get_raw_localized`).

        Args:
            field_name (str): Nome del campo traducibile.
            lang_code (Any): Codice lingua o Value Object `Language` (es. `'IT'`, `'EN'`).

        Returns:
            str: Testo configurato oppure stringa vuota.
        """
        raw_code = getattr(lang_code, "code", lang_code)
        lang = str(raw_code or "IT").strip().upper()
        return self.get_translations_map(field_name).get(lang, "")

    def get_localized(self, field_name: str, lang_code: Any = "IT", fallback: str = "") -> str:
        """Restituisce il testo localizzato con catena di fallback `lang -> IT -> EN -> primo` (`get_localized`).

        Args:
            field_name (str): Nome del campo traducibile.
            lang_code (Any): Codice lingua o Value Object `Language`.
            fallback (str): Valore predefinito se nessuna traduzione è presente.

        Returns:
            str: Testo localizzato risultante.
        """
        mapping = self.get_translations_map(field_name)
        raw_code = getattr(lang_code, "code", lang_code)
        lang = str(raw_code or "IT").strip().upper()
        for candidate in (lang, "IT", "EN"):
            val = mapping.get(candidate)
            if val is not None and str(val).strip():
                return str(val)
        for val in mapping.values():
            if val is not None and str(val).strip():
                return str(val)
        direct = getattr(self, field_name, None)
        if direct is not None and str(direct).strip():
            return str(direct)
        return fallback

    def set_translations(self, payload: dict[str, dict[str, str]]) -> None:
        """Aggiorna la mappa traduzioni interna (`set_translations`).

        Args:
            payload (dict[str, dict[str, str]]): Nuova mappa `{field: {lang: text}}`.
        """
        self.translations = {
            str(f): {str(k).strip().upper(): str(v) for k, v in (vals or {}).items() if v is not None}
            for f, vals in (payload or {}).items()
            if isinstance(vals, dict)
        }

    def set_localized(self, field_name: str, lang_code: Any, value: str) -> None:
        """Imposta una singola traduzione per campo e codice lingua (`set_localized`).

        Args:
            field_name (str): Nome del campo multilingua.
            lang_code (Any): Codice lingua ISO o Value Object `Language`.
            value (str): Valore testuale da salvare.
        """
        raw = dict(getattr(self, "translations", None) or {})
        bucket = dict(raw.get(field_name) or {})
        raw_code = getattr(lang_code, "code", lang_code)
        bucket[str(raw_code or "IT").strip().upper()] = "" if value is None else str(value)
        raw[field_name] = bucket
        self.translations = raw


def is_supported_language_model(model_or_key: Any) -> bool:
    """Verifica se il modello o la chiave rappresenta `SupportedLanguage` (`is_supported_language_model`).

    Args:
        model_or_key (Any): Classe ORM, proxy remoto DTO o chiave catalogo.

    Returns:
        bool: `True` se identifica il catalogo lingue.
    """
    return catalog_entity_key(model_or_key) == "languages"


def is_translatable_model(model_class: Any) -> bool:
    """Verifica se una classe modello espone campi multilingua (`is_translatable_model`).

    Args:
        model_class (Any): Classe ORM o proxy DTO da ispezionare.

    Returns:
        bool: `True` se supporta `TRANSLATABLE_FIELDS` o deriva da `TranslatableDtoMixin`.
    """
    if not isinstance(model_class, type):
        return False
    if issubclass(model_class, TranslatableDtoMixin):
        return True
    if bool(getattr(model_class, "TRANSLATABLE_FIELDS", ())):
        return True
    return any(base.__name__ == "TranslatableMixin" for base in getattr(model_class, "__mro__", ()))


def is_translatable_item(item: Any) -> bool:
    """Verifica se un'istanza record espone interfaccia multilingua (`is_translatable_item`).

    Args:
        item (Any): Istanza ORM o DTO catalogo.

    Returns:
        bool: `True` se l'oggetto espone `get_raw_localized` e `TRANSLATABLE_FIELDS`.
    """
    if item is None:
        return False
    if isinstance(item, TranslatableDtoMixin):
        return True
    return hasattr(item, "get_raw_localized") and hasattr(item, "TRANSLATABLE_FIELDS")


def extract_item_translations(item: Any) -> dict[str, dict[str, str]]:
    """Estrae una copia profonda delle traduzioni `{field: {lang: val}}` (`extract_item_translations`).

    Args:
        item (Any): Istanza ORM `TranslatableMixin` o DTO `TranslatableDtoMixin`.

    Returns:
        dict[str, dict[str, str]]: Dizionario traduzioni copiato e normalizzato.
    """
    if item is None:
        return {}
    loader = getattr(item, "_load_translations", None)
    raw = loader() if callable(loader) else getattr(item, "translations", None)
    if not isinstance(raw, dict):
        return {}
    return {
        str(field_name): {
            str(lang_code).strip().upper(): "" if val is None else str(val)
            for lang_code, val in langs.items()
        }
        for field_name, langs in raw.items()
        if isinstance(langs, dict)
    }


def make_remote_catalog_model(
    class_name: str,
    entity_type: str,
    translatable_fields: tuple[str, ...] = (),
) -> type:
    """Costruisce dinamicamente una classe proxy leggera compatibile con i widget Impostazioni (`make_remote_catalog_model`).

    Args:
        class_name (str): Nome classe equivalente al modello ORM (es. `'RoomType'`).
        entity_type (str): Chiave endpoint catalogo (`/api/v1/catalogs/{entity_type}`).
        translatable_fields (tuple[str, ...]): Campi multilingua esposti dal modello.

    Returns:
        type: Classe proxy che eredita da `TranslatableDtoMixin`.
    """
    attrs = {
        "__module__": __name__,
        "__entity_type__": entity_type,
        "entity_type": entity_type,
        "TRANSLATABLE_FIELDS": tuple(translatable_fields),
        "__doc__": f"Proxy pure-Python del catalogo remoto `{class_name}`.",
    }
    bases = (TranslatableDtoMixin,) if translatable_fields else (object,)
    return type(class_name, bases, attrs)


RemoteRoomType = make_remote_catalog_model("RoomType", "room_types", ("name", "description"))
RemoteMeetingRoom = make_remote_catalog_model("MeetingRoom", "meeting_rooms", ("name", "description"))
RemoteMeetingRoomLayout = make_remote_catalog_model("MeetingRoomLayout", "meeting_room_layout", ("name",))
RemoteBoardBasis = make_remote_catalog_model("BoardBasis", "board_bases", ("name", "description"))
RemoteRatePlan = make_remote_catalog_model("RatePlan", "rate_plans", ("name", "conditions_text"))
RemoteSupplement = make_remote_catalog_model("Supplement", "supplements", ("name", "description"))
RemotePaymentMethod = make_remote_catalog_model(
    "PaymentMethod",
    "payment_methods",
    ("name", "instructions_text", "confirmation_text"),
)
RemoteTemplateSection = make_remote_catalog_model("TemplateSection", "template_sections", ("title", "content_text"))
RemoteDocumentEnding = make_remote_catalog_model("DocumentEnding", "document_endings", ("name", "text"))
RemoteDocStatus = make_remote_catalog_model("DocStatus", "doc_statuses", ("name",))
RemoteSupportedLanguage = make_remote_catalog_model("SupportedLanguage", "languages", ())


@dataclass
class RemoteMeetingLayoutDto(TranslatableDtoMixin):
    """Rappresentazione pure-Python di un allestimento sala meeting (`RemoteMeetingLayoutDto`).

    Attributes:
        id (Optional[int]): ID record su Server.
        meeting_room_id (Optional[int]): ID sala meeting padre.
        max_occupancy (int): Capienza massima configurata.
        sort_order (int): Ordine di visualizzazione.
        is_default (bool): Indica se è il layout predefinito.
        translations (dict[str, dict[str, str]]): Traduzioni multilingua.
    """

    TRANSLATABLE_FIELDS: ClassVar[tuple[str, ...]] = ("name",)
    id: Optional[int] = None
    meeting_room_id: Optional[int] = None
    max_occupancy: int = 0
    sort_order: int = 0
    is_default: bool = False
    pms_layout_id: Optional[str] = None
    translations: dict[str, dict[str, str]] = field(default_factory=dict)


@dataclass
class RemoteCatalogItemDto(TranslatableDtoMixin):
    """Record catalogo generico compatibile con tutti i widget UI senza SQLAlchemy (`RemoteCatalogItemDto`).

    Attributes:
        id (Optional[int]): Chiave primaria record.
        entity_type (str): Tipo catalogo REST (es. `'room_types'`, `'supplements'`).
        sort_order (int): Ordine visualizzazione.
        pms_room_code (str): Codice tipologia camera esistente sul PMS associato a `RoomType` (es. `'STD_MAT'`).
        is_default_quote (bool): Flag stato default preventivo.
        is_default_confirmation (bool): Flag stato default conferma.
        default_price (float): Prezzo unitario default supplemento.
        pricing_logic (PricingLogic): Logica calcolo supplemento.
        max_occupancy (Optional[int]): Capienza max sala meeting.
        default_net_rate (float): Tariffa netta default sala meeting.
        internal_name (str): Nome tecnico interno sezione template.
        is_default_on (bool): Flag sezione attiva preventivo individuale.
        is_default_group (bool): Flag sezione attiva preventivo gruppi.
        is_default_confirmation_group (bool): Compatibilità aggiuntiva sezioni.
        is_default_group_confirmation (bool): Flag sezione attiva conferma gruppi.
        document_type (str): Tipologia chiusura (`'Q'` o `'C'`).
        code (str): Codice lingua per record `SupportedLanguage`.
        name (str): Nome esteso per record `SupportedLanguage`.
        is_default (bool): Flag lingua predefinita.
        layouts (list[RemoteMeetingLayoutDto]): Eventuali allestimenti sala meeting.
        translations (dict[str, dict[str, str]]): Traduzioni multilingua.
    """

    id: Optional[int] = None
    entity_type: str = ""
    sort_order: int = 0
    pms_room_code: str = ""
    is_default_quote: bool = False
    is_default_confirmation: bool = False
    default_price: float = 0.0
    pricing_logic: str = "PER_STAY"
    max_occupancy: Optional[int] = None
    default_net_rate: float = 0.0
    internal_name: str = ""
    is_default_on: bool = False
    is_default_group: bool = False
    is_default_group_confirmation: bool = False
    document_type: str = "Q"
    code: str = ""
    name: str = ""
    is_default: bool = False
    pms_product_id: Optional[str] = None
    pms_charge_category_id: Optional[str] = None
    pms_charge_category_name: str = ""
    pms_vat_id: Optional[str] = None
    pms_vat_rate: Optional[float] = None
    pms_description: str = ""
    send_to_pms: bool = False
    pms_resource_type_id: Optional[str] = None
    pms_resource_id: Optional[str] = None
    pms_resource_code: str = ""
    default_start_time: str = ""
    default_end_time: str = ""
    layouts: list[RemoteMeetingLayoutDto] = field(default_factory=list)
    translations: dict[str, dict[str, str]] = field(default_factory=dict)

    @property
    def TRANSLATABLE_FIELDS(self) -> tuple[str, ...]:
        """Restituisce i campi traducibili attesi per questo catalogo (`TRANSLATABLE_FIELDS`).

        Returns:
            tuple[str, ...]: Tupla campi multilingua del catalogo.
        """
        return CATALOG_TRANSLATABLE_FIELDS.get(self.entity_type, ("name",))

    @classmethod
    def from_api_dict(cls, entity_type: str, data: dict[str, Any]) -> "RemoteCatalogItemDto":
        """Costruisce `RemoteCatalogItemDto` da payload JSON Server (`from_api_dict`).

        Args:
            entity_type (str): Tipo catalogo REST.
            data (dict[str, Any]): Dizionario ricevuto dall'endpoint `/api/v1/catalogs/*`.

        Returns:
            RemoteCatalogItemDto: Oggetto attributo-compatibile con i modelli ORM.
        """
        raw_logic = data.get("pricing_logic")
        logic_val = str(getattr(raw_logic, "value", raw_logic) or "PER_STAY").strip().upper() or "PER_STAY"
        item_id = data.get("id")
        layouts = [
            RemoteMeetingLayoutDto(
                id=lay.get("id"),
                meeting_room_id=item_id,
                max_occupancy=int(lay.get("max_occupancy") or 0),
                sort_order=int(lay.get("sort_order") or 0),
                is_default=bool(lay.get("is_default", False)),
                pms_layout_id=(str(lay["pms_layout_id"]).strip() if lay.get("pms_layout_id") else None),
                translations=dict(lay.get("translations") or {}),
            )
            for lay in (data.get("layouts") or [])
            if isinstance(lay, dict)
        ]
        obj = cls(
            id=item_id,
            entity_type=entity_type,
            sort_order=int(data.get("sort_order") or 0),
            pms_room_code=str(data.get("pms_room_code") or "").strip().upper(),
            is_default_quote=bool(data.get("is_default_quote", False)),
            is_default_confirmation=bool(data.get("is_default_confirmation", False)),
            default_price=float(data.get("default_price") or 0.0),
            pricing_logic=logic_val,
            max_occupancy=data.get("max_occupancy"),
            default_net_rate=float(data.get("default_net_rate") or 0.0),
            internal_name=str(data.get("internal_name") or ""),
            is_default_on=bool(data.get("is_default_on", False)),
            is_default_group=bool(data.get("is_default_group", False)),
            is_default_group_confirmation=bool(data.get("is_default_group_confirmation", False)),
            document_type=str(data.get("document_type") or "Q"),
            code=str(data.get("code") or ""),
            name=str(data.get("name") or ""),
            is_default=bool(data.get("is_default", False)),
            pms_product_id=(str(data["pms_product_id"]).strip() if data.get("pms_product_id") else None),
            pms_resource_type_id=(
                str(data["pms_resource_type_id"]).strip() if data.get("pms_resource_type_id") else None
            ),
            pms_resource_id=(
                str(data["pms_resource_id"]).strip() if data.get("pms_resource_id") else None
            ),
            pms_resource_code=str(data.get("pms_resource_code") or "").strip(),
            default_start_time=str(data.get("default_start_time") or "").strip(),
            default_end_time=str(data.get("default_end_time") or "").strip(),
            pms_charge_category_id=(
                str(data["pms_charge_category_id"]).strip() if data.get("pms_charge_category_id") else None
            ),
            pms_charge_category_name=str(data.get("pms_charge_category_name") or "").strip(),
            pms_vat_id=(str(data["pms_vat_id"]).strip() if data.get("pms_vat_id") else None),
            pms_vat_rate=(float(data["pms_vat_rate"]) if data.get("pms_vat_rate") is not None else None),
            pms_description=str(data.get("pms_description") or "").strip(),
            send_to_pms=bool(data.get("send_to_pms", False)),
            layouts=layouts,
        )
        obj.set_translations(dict(data.get("translations") or {}))
        return obj


@dataclass
class RemoteSystemSettingsDto(TranslatableDtoMixin):
    """Rappresentazione attributo-compatibile di `SystemSettings` via HTTP (`RemoteSystemSettingsDto`).

    Attributes:
        id (Optional[int]): Chiave record su Server.
        translations (dict[str, dict[str, str]]): Testi multilingua intro/header/footer documento.
        raw (dict[str, Any]): Payload JSON originale completo per qualsiasi campo dinamico.
    """

    TRANSLATABLE_FIELDS: ClassVar[tuple[str, ...]] = (
        "intro_text",
        "confirmation_intro_text",
        "header_title",
        "footer_text",
        "option_expired_email_subject",
        "option_expired_email_body",
        "option_expired_whatsapp_text",
    )
    id: Optional[int] = None
    translations: dict[str, dict[str, str]] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)

    def __getattr__(self, item: str) -> Any:
        """Espone dinamicamente qualsiasi chiave di `SystemSettings` come attributo Python (`__getattr__`).

        Args:
            item (str): Nome campo richiesto.

        Returns:
            Any: Valore associato nel payload JSON o `None`.
        """
        if item.startswith("__") and item.endswith("__"):
            raise AttributeError(item)
        state = object.__getattribute__(self, "__dict__")
        raw = state.get("raw")
        if not isinstance(raw, dict):
            return None
        return raw.get(item)

    def __setattr__(self, key: str, value: Any) -> None:
        """Consente assegnazione uniforme sia dei campi dataclass che del dizionario `raw` (`__setattr__`).

        Args:
            key (str): Nome attributo.
            value (Any): Valore da memorizzare.
        """
        state = object.__getattribute__(self, "__dict__")
        if key in ("id", "translations", "raw") or "raw" not in state:
            object.__setattr__(self, key, value)
        else:
            state["raw"][key] = value

    @classmethod
    def from_api_dict(cls, payload: dict[str, Any]) -> "RemoteSystemSettingsDto":
        """Crea `RemoteSystemSettingsDto` a partire dalla risposta `/api/v1/settings/system` (`from_api_dict`).

        Args:
            payload (dict[str, Any]): Payload settings ricevuto dal Server.

        Returns:
            RemoteSystemSettingsDto: Oggetto settings compatibile con l'UI esistente.
        """
        data = dict(payload or {})
        obj = cls(id=data.get("id"), raw=data)
        obj.set_translations(dict(data.get("translations") or {}))
        return obj


class _CachedCatalogStore:
    """Cache client in memoria di cataloghi, lingue e impostazioni di sistema (`_CachedCatalogStore`).

    Attributes:
        _lock (RLock): Lock rientrante per accessi thread-safe.
        _bootstrap (Optional[dict[str, Any]]): Ultimo snapshot `/api/v1/catalogs/bootstrap`.
        _settings (Optional[dict[str, Any]]): Ultimo snapshot `/api/v1/settings/system`.
    """

    def __init__(self) -> None:
        """Inizializza la cache vuota (`_CachedCatalogStore`)."""
        self._lock = RLock()
        self._bootstrap: Optional[dict[str, Any]] = None
        self._settings: Optional[dict[str, Any]] = None
        self._pos_catalog: Any = None

    def invalidate(self, entity_type: Optional[str] = None) -> None:
        """Svuota la cache costringendo al ricaricamento HTTP alla prossima lettura (`invalidate`).

        Args:
            entity_type (Optional[str]): Nome catalogo opzionale; se `'pos_catalog'` invalida solo la cache POS.
        """
        with self._lock:
            if entity_type == "pos_catalog":
                self._pos_catalog = None
                return
            self._bootstrap = None
            self._settings = None
            self._pos_catalog = None

    def get_pos_catalog(
        self,
        *,
        force_refresh: bool = False,
        allow_browser_refresh: bool = False,
    ) -> Any:
        """Restituisce il catalogo POS PMS (`PmsPosCatalog`) dalla cache HTTP o sincronizzandolo dal Server (`get_pos_catalog`).

        Args:
            force_refresh (bool): Se `True`, esegue la sincronizzazione live tramite `POST /api/v1/pms/pos-catalog/sync`.
            allow_browser_refresh (bool): Se `True` durante `force_refresh`, consente al Server eventuale rinnovo browser SSO.

        Returns:
            PmsPosCatalog: Catalogo POS con reparti e articoli attivi.
        """
        from microservices.clients.pms_client import PmsServiceClient

        with self._lock:
            if not force_refresh and self._pos_catalog is not None:
                return self._pos_catalog

        pms_client = PmsServiceClient()
        if force_refresh:
            catalog = pms_client.sync_pos_catalog(
                unattended=not bool(allow_browser_refresh),
                allow_browser_refresh=bool(allow_browser_refresh),
            )
        else:
            catalog = pms_client.get_pos_catalog(auto_sync_if_empty=True, layer1_only=True)

        with self._lock:
            if catalog is not None and (getattr(catalog, "departments", ()) or getattr(catalog, "products", ())):
                self._pos_catalog = catalog
            elif self._pos_catalog is None:
                self._pos_catalog = catalog
            return self._pos_catalog

    def sync_pos_catalog(self, *, allow_browser_refresh: bool = True) -> Any:
        """Forza la sincronizzazione live del catalogo POS da TeamSystem e aggiorna la cache (`sync_pos_catalog`).

        Args:
            allow_browser_refresh (bool): Se `True`, consente eventuale rinnovo sessione SSO su TeamSystem.

        Returns:
            PmsPosCatalog: Catalogo POS appena sincronizzato.
        """
        return self.get_pos_catalog(force_refresh=True, allow_browser_refresh=allow_browser_refresh)

    def load_all(self, *, force_refresh: bool = False) -> tuple[dict[str, Any], RemoteSystemSettingsDto]:
        """Carica snapshot completo cataloghi e impostazioni globali dal Server (`load_all`).

        Args:
            force_refresh (bool): Se `True`, ignora la cache e interroga nuovamente il Server.

        Returns:
            tuple[dict[str, Any], RemoteSystemSettingsDto]: Dizionario bootstrap e settings DTO.
        """
        with self._lock:
            if force_refresh or self._bootstrap is None or self._settings is None:
                sdk = get_shared_api_client()
                boot = sdk.core.get_catalogs_bootstrap()
                sys_res = sdk.core.get_system_settings()
                self._bootstrap = dict(boot or {})
                if isinstance(sys_res, dict) and isinstance(sys_res.get("settings"), dict):
                    self._settings = dict(sys_res["settings"])
                else:
                    self._settings = dict(sys_res or {}) if isinstance(sys_res, dict) else {}
            return dict(self._bootstrap), RemoteSystemSettingsDto.from_api_dict(self._settings)

    def get_system_settings(self, *, force_refresh: bool = False) -> RemoteSystemSettingsDto:
        """Restituisce le impostazioni globali `SystemSettings` dal Server (`get_system_settings`).

        Args:
            force_refresh (bool): Se `True`, forza una chiamata HTTP fresca.

        Returns:
            RemoteSystemSettingsDto: Impostazioni di sistema aggiornate.
        """
        _, settings = self.load_all(force_refresh=force_refresh)
        return settings

    def get_languages(self, *, force_refresh: bool = False) -> list[RemoteCatalogItemDto]:
        """Restituisce l'elenco ordinato delle lingue supportate (`get_languages`).

        Args:
            force_refresh (bool): Se `True`, forza ricaricamento dal Server.

        Returns:
            list[RemoteCatalogItemDto]: Elenco lingue compatibile UI.
        """
        boot, _ = self.load_all(force_refresh=force_refresh)
        return [
            RemoteCatalogItemDto.from_api_dict("languages", dict(row))
            for row in (boot.get("languages") or [])
            if isinstance(row, dict)
        ]

    def get_items(self, entity_type: str, *, force_refresh: bool = False) -> list[RemoteCatalogItemDto]:
        """Restituisce le voci ordinate di un catalogo specifico (`get_items`).

        Args:
            entity_type (str): Chiave del catalogo (es. `'rate_plans'`).
            force_refresh (bool): Se `True`, ricarica dal Server.

        Returns:
            list[RemoteCatalogItemDto]: Elenco record DTO ordinati.
        """
        key = catalog_entity_key(entity_type)
        if key == "languages":
            return self.get_languages(force_refresh=force_refresh)
        boot, _ = self.load_all(force_refresh=force_refresh)
        return [
            RemoteCatalogItemDto.from_api_dict(key, dict(row))
            for row in (boot.get(key) or [])
            if isinstance(row, dict)
        ]


CatalogHttpCache = _CachedCatalogStore()


__all__ = [
    "CATALOG_ENTITY_BY_MODEL_NAME",
    "CATALOG_TRANSLATABLE_FIELDS",
    "CatalogHttpCache",
    "RemoteBoardBasis",
    "RemoteCatalogItemDto",
    "RemoteDocStatus",
    "RemoteDocumentEnding",
    "RemoteMeetingLayoutDto",
    "RemoteMeetingRoom",
    "RemoteMeetingRoomLayout",
    "RemotePaymentMethod",
    "RemoteRatePlan",
    "RemoteRoomType",
    "RemoteSupplement",
    "RemoteSupportedLanguage",
    "RemoteSystemSettingsDto",
    "RemoteTemplateSection",
    "TranslatableDtoMixin",
    "catalog_entity_key",
    "extract_item_translations",
    "is_supported_language_model",
    "is_translatable_item",
    "is_translatable_model",
    "make_remote_catalog_model",
]
