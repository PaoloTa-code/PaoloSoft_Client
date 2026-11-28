"""Modulo `ui/settings/registry.py` dedicato a registro (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Protocol


@dataclass(frozen=True)
class CrudModelHook:
    """Classe `CrudModelHook` che rappresenta e gestisce catalogo CRUD modello hook (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        protected_readonly_fields (dict[str, tuple[tuple[str, ...], str]]): Parametro relativo a protected readonly campi (`protected_readonly_fields`).
        label_overrides (dict[str, str]): Parametro relativo a etichetta sovrascritture (`label_overrides`).
        enum_fields (dict[str, Any]): Parametro relativo a enumerazione campi (`enum_fields`).
        before_add (Optional[Callable[[Any, dict[str, Any]], None]]): Parametro relativo a prima di aggiunta (`before_add`).
        before_edit (Optional[Callable[[Any, Any, dict[str, Any]], None]]): Parametro relativo a prima di campo di modifica (`before_edit`).
        check_can_delete (Optional[Callable[[Any, Any, Any], Optional[tuple[str, str]]]]): Parametro relativo a verifica possibilità di eliminazione (`check_can_delete`).
        cleanup_before_delete (Optional[Callable[[Any, Any, Any], None]]): Parametro relativo a pulizia risorse prima di eliminazione (`cleanup_before_delete`).
    """

    protected_readonly_fields: dict[str, tuple[tuple[str, ...], str]] = field(default_factory=dict)
    label_overrides: dict[str, str] = field(default_factory=dict)
    enum_fields: dict[str, Any] = field(default_factory=dict)
    before_add: Optional[Callable[[Any, dict[str, Any]], None]] = None
    before_edit: Optional[Callable[[Any, Any, dict[str, Any]], None]] = None
    check_can_delete: Optional[Callable[[Any, Any, Any], Optional[tuple[str, str]]]] = None
    cleanup_before_delete: Optional[Callable[[Any, Any, Any], None]] = None


class GeneralDefaultsPort(Protocol):
    """Protocollo strutturale `GeneralDefaultsPort` che definisce il contratto per generale valori predefiniti porta (del pannello Impostazioni dell'interfaccia PyQt6).
    """

    def load_defaults(self, host: Any, session: Any, settings: Any) -> None:
        """Carica e inizializza valori predefiniti (`load_defaults`) di `GeneralDefaultsPort`.

        Args:
            host (Any): Parametro relativo a host (`host`).
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
        """
        ...

    def save_defaults(self, host: Any, session: Any, settings: Any) -> None:
        """Salva in modo persistente valori predefiniti (`save_defaults`) di `GeneralDefaultsPort`.

        Args:
            host (Any): Parametro relativo a host (`host`).
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
        """
        ...


@dataclass(frozen=True)
class PmsSettingsPort:
    """Classe `PmsSettingsPort` che rappresenta e gestisce PMS TeamSystem impostazioni porta (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        pms_service_cls: Parametro relativo a PMS TeamSystem servizio cls (`pms_service_cls`).
        option_expiration_service_cls: Parametro relativo a opzione scadenza servizio cls (`option_expiration_service_cls`).
        option_expiration_store: Parametro relativo a opzione scadenza archivio / store (`option_expiration_store`).
        default_option_expired_templates (dict[str, Any]): Parametro relativo a predefinito opzione scadute modelli (template) (`default_option_expired_templates`).
        note_engine: Parametro relativo a nota motore (`note_engine`).
        note_context_cls: Parametro relativo a nota contesto cls (`note_context_cls`).
        preset_clean_2_lines (str): Parametro relativo a preset pulizia 2 righe (`preset_clean_2_lines`).
        preset_executive_3_lines (str): Parametro relativo a preset executive 3 righe (`preset_executive_3_lines`).
        preset_financial_focus (str): Parametro relativo a preset finanziario focus finestra (`preset_financial_focus`).
        preset_quote_clean (str): Parametro relativo a preset preventivo pulizia (`preset_quote_clean`).
        preset_reception_full (str): Parametro relativo a preset ricevimento completo (`preset_reception_full`).
    """

    pms_service_cls: Any
    option_expiration_service_cls: Any
    option_expiration_store: Any
    default_option_expired_templates: dict[str, Any]
    note_engine: Any
    note_context_cls: Any
    preset_clean_2_lines: str
    preset_executive_3_lines: str
    preset_financial_focus: str
    preset_quote_clean: str
    preset_reception_full: str


SectionRegistrarFn = Callable[..., None]


class SettingsPageRegistry:
    """Classe `SettingsPageRegistry` che rappresenta e gestisce impostazioni pagina registro (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _models (dict[str, Any]): Parametro relativo a modelli (`_models`).
        _crud_hooks (dict[Any, CrudModelHook]): Parametro relativo a catalogo CRUD hooks (`_crud_hooks`).
        _section_registrars (dict[str, SectionRegistrarFn]): Parametro relativo a sezione documento registrars (`_section_registrars`).
        _general_defaults_port (Optional[GeneralDefaultsPort]): Parametro relativo a generale valori predefiniti porta (`_general_defaults_port`).
        _pms_port (Optional[PmsSettingsPort]): Parametro relativo a PMS TeamSystem porta (`_pms_port`).
    """

    _lock = threading.RLock()
    _models: dict[str, Any] = {}
    _crud_hooks: dict[Any, CrudModelHook] = {}
    _section_registrars: dict[str, SectionRegistrarFn] = {}
    _general_defaults_port: Optional[GeneralDefaultsPort] = None
    _pms_port: Optional[PmsSettingsPort] = None

    @classmethod
    def register_model(cls, key: str, model_cls: Any) -> None:
        """Avvia, configura o prepara modello (`register_model`) di `SettingsPageRegistry`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            model_cls (Any): Parametro relativo a modello cls (`model_cls`).
        """
        with cls._lock:
            cls._models[key] = model_cls

    @classmethod
    def get_model(cls, key: str) -> Any:
        """Recupera e restituisce modello (`get_model`) di `SettingsPageRegistry`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        with cls._lock:
            return cls._models.get(key)

    @classmethod
    def register_crud_hook(cls, model_cls: Any, hook: CrudModelHook) -> None:
        """Avvia, configura o prepara catalogo CRUD hook (`register_crud_hook`) di `SettingsPageRegistry`.

        Args:
            model_cls (Any): Parametro relativo a modello cls (`model_cls`).
            hook (CrudModelHook): Parametro relativo a hook (`hook`).
        """
        with cls._lock:
            cls._crud_hooks[model_cls] = hook

    @classmethod
    def get_crud_hook(cls, model_cls: Any) -> Optional[CrudModelHook]:
        """Recupera e restituisce catalogo CRUD hook (`get_crud_hook`) di `SettingsPageRegistry`.

        Args:
            model_cls (Any): Parametro relativo a modello cls (`model_cls`).

        Returns:
            Optional[CrudModelHook]: Istanza di `Optional[CrudModelHook]` risultante dall'esecuzione.
        """
        with cls._lock:
            return cls._crud_hooks.get(model_cls)

    @classmethod
    def register_general_defaults_port(cls, port: GeneralDefaultsPort) -> None:
        """Avvia, configura o prepara generale valori predefiniti porta (`register_general_defaults_port`) di `SettingsPageRegistry`.

        Args:
            port (GeneralDefaultsPort): Porta TCP di ascolto o connessione del servizio.
        """
        with cls._lock:
            cls._general_defaults_port = port

    @classmethod
    def get_general_defaults_port(cls) -> Optional[GeneralDefaultsPort]:
        """Recupera e restituisce generale valori predefiniti porta (`get_general_defaults_port`) di `SettingsPageRegistry`.

        Returns:
            Optional[GeneralDefaultsPort]: Istanza di `Optional[GeneralDefaultsPort]` risultante dall'esecuzione.
        """
        with cls._lock:
            return cls._general_defaults_port

    @classmethod
    def register_pms_port(cls, port: PmsSettingsPort) -> None:
        """Avvia, configura o prepara PMS TeamSystem porta (`register_pms_port`) di `SettingsPageRegistry`.

        Args:
            port (PmsSettingsPort): Porta TCP di ascolto o connessione del servizio.
        """
        with cls._lock:
            cls._pms_port = port

    @classmethod
    def get_pms_port(cls) -> Optional[PmsSettingsPort]:
        """Recupera e restituisce PMS TeamSystem porta (`get_pms_port`) di `SettingsPageRegistry`.

        Returns:
            Optional[PmsSettingsPort]: Istanza di `Optional[PmsSettingsPort]` risultante dall'esecuzione.
        """
        with cls._lock:
            return cls._pms_port

    @classmethod
    def register_section_registrar(cls, key: str, registrar: SectionRegistrarFn) -> None:
        """Avvia, configura o prepara sezione documento registratore (`register_section_registrar`) di `SettingsPageRegistry`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            registrar (SectionRegistrarFn): Parametro relativo a registratore (`registrar`).
        """
        with cls._lock:
            cls._section_registrars[key] = registrar

    @classmethod
    def populate_feature_sections(
        cls,
        settings_host: Any,
        *,
        crud_widget_cls: Any,
        meeting_dialog_cls: Any,
    ) -> None:
        """Compila e popola funzionalità sezioni documento (`populate_feature_sections`) di `SettingsPageRegistry`.

        Args:
            settings_host (Any): Parametro relativo a impostazioni host (`settings_host`).
            crud_widget_cls (Any): Parametro relativo a catalogo CRUD widget grafico cls (`crud_widget_cls`).
            meeting_dialog_cls (Any): Parametro relativo a sala meeting finestra di dialogo cls (`meeting_dialog_cls`).
        """
        with cls._lock:
            registrars = list(cls._section_registrars.items())
        for _key, registrar in registrars:
            registrar(
                settings_host,
                crud_widget_cls=crud_widget_cls,
                meeting_dialog_cls=meeting_dialog_cls,
            )
