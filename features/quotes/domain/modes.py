"""Modulo `features/quotes/domain/modes.py` dedicato a modalità operative (del modulo Preventivi e Conferme)."""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Optional
from features.quotes.domain.enums import DocumentKind, RateType
from features.quotes.domain.value_objects import Language



@dataclass(frozen=True, slots=True)
class ActionButtonState:
    """Classe `ActionButtonState` che rappresenta e gestisce action pulsante stato (del modulo Preventivi e Conferme).

    Attributes:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.
        enabled (bool): Parametro relativo a abilitato (`enabled`).
        tooltip (str): Parametro relativo a suggerimento (tooltip) (`tooltip`).
    """

    text: str
    enabled: bool
    tooltip: str = ""


class WorkflowMode(ABC):
    """Classe `WorkflowMode` che rappresenta e gestisce flusso di lavoro modalità (del modulo Preventivi e Conferme).
    """

    @property
    @abstractmethod
    def kind(self) -> DocumentKind:
        """Esegue l'operazione di tipologia (`kind`) di `WorkflowMode`.

        Returns:
            DocumentKind: Istanza di `DocumentKind` risultante dall'esecuzione.
        """

    @property
    @abstractmethod
    def is_group(self) -> bool:
        """Verifica la condizione relativa a gruppo (`is_group`) di `WorkflowMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """

    @property
    def is_group_series(self) -> bool:
        """Indica se la modalità rappresenta una Serie di Gruppi (`is_group_series`).

        Returns:
            bool: `True` solo per le modalità Serie di Gruppi, `False` altrimenti.
        """
        return False

    @property
    def is_confirmation(self) -> bool:
        """Verifica la condizione relativa a conferma (`is_confirmation`) di `WorkflowMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self.kind == DocumentKind.CONFIRMATION

    @property
    def is_quote(self) -> bool:
        """Verifica la condizione relativa a preventivo (`is_quote`) di `WorkflowMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self.kind == DocumentKind.QUOTATION

    @property
    @abstractmethod
    def default_room_rate_type(self) -> RateType:
        """Esegue l'operazione di predefinito camera tariffa tipo (`default_room_rate_type`) di `WorkflowMode`.

        Returns:
            RateType: Istanza di `RateType` risultante dall'esecuzione.
        """

    @property
    def default_room_rate_code(self) -> str:
        """Esegue l'operazione di predefinito camera tariffa codice (`default_room_rate_code`) di `WorkflowMode`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.default_room_rate_type.value

    @property
    @abstractmethod
    def show_caparra(self) -> bool:
        """Avvia, configura o prepara caparra (`show_caparra`) di `WorkflowMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """

    @property
    def supports_web_retrieval(self) -> bool:
        """Verifica la condizione relativa a web retrieval (`supports_web_retrieval`) di `WorkflowMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return False

    @abstractmethod
    def get_default_rate_plan_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito tariffa piano tariffario ID (`get_default_rate_plan_id`) di `WorkflowMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """

    @abstractmethod
    def get_default_payment_method_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito pagamento metodo ID (`get_default_payment_method_id`) di `WorkflowMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """

    @abstractmethod
    def get_default_ending_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito chiusura documento ID (`get_default_ending_id`) di `WorkflowMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """

    @abstractmethod
    def is_section_default_enabled(self, section: Any) -> bool:
        """Verifica la condizione relativa a sezione documento predefinito abilitato (`is_section_default_enabled`) di `WorkflowMode`.

        Args:
            section (Any): Parametro relativo a sezione documento (`section`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """

    @abstractmethod
    def get_payment_instructions(self, payment_method: Any, lang: Language | str) -> str:
        """Recupera e restituisce pagamento instructions (`get_payment_instructions`) di `WorkflowMode`.

        Args:
            payment_method (Any): Parametro relativo a pagamento metodo (`payment_method`).
            lang (Language | str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """

    @abstractmethod
    def get_intro_text(self, settings: Any, lang: Language | str) -> str:
        """Recupera e restituisce testo introduttivo testo (`get_intro_text`) di `WorkflowMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
            lang (Language | str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """

    @abstractmethod
    def get_action_button_state(
        self,
        loaded_id: Optional[int],
        loaded_type: Optional[str],
        is_dirty: bool,
    ) -> ActionButtonState:
        """Recupera e restituisce action pulsante stato (`get_action_button_state`) di `WorkflowMode`.

        Args:
            loaded_id (Optional[int]): Identificativo univoco relativo a caricato (`loaded_id`).
            loaded_type (Optional[str]): Parametro relativo a caricato tipo (`loaded_type`).
            is_dirty (bool): Flag booleano di controllo per verifica modificato (`is_dirty`).

        Returns:
            ActionButtonState: Istanza di `ActionButtonState` risultante dall'esecuzione.
        """


class IndividualMode(WorkflowMode, ABC):
    """Classe `IndividualMode` che rappresenta e gestisce individuale modalità (del modulo Preventivi e Conferme).
    """

    @property
    def is_group(self) -> bool:
        """Verifica la condizione relativa a gruppo (`is_group`) di `IndividualMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return False

    @property
    def default_room_rate_type(self) -> RateType:
        """Esegue l'operazione di predefinito camera tariffa tipo (`default_room_rate_type`) di `IndividualMode`.

        Returns:
            RateType: Istanza di `RateType` risultante dall'esecuzione.
        """
        return RateType.PER_STAY

    def get_default_rate_plan_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito tariffa piano tariffario ID (`get_default_rate_plan_id`) di `IndividualMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return settings.default_rate_plan_id

    def get_default_payment_method_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito pagamento metodo ID (`get_default_payment_method_id`) di `IndividualMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return settings.default_payment_method_id


class GroupMode(WorkflowMode, ABC):
    """Classe `GroupMode` che rappresenta e gestisce gruppo modalità (del modulo Preventivi e Conferme).
    """

    @property
    def is_group(self) -> bool:
        """Verifica la condizione relativa a gruppo (`is_group`) di `GroupMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return True

    @property
    def default_room_rate_type(self) -> RateType:
        """Esegue l'operazione di predefinito camera tariffa tipo (`default_room_rate_type`) di `GroupMode`.

        Returns:
            RateType: Istanza di `RateType` risultante dall'esecuzione.
        """
        return RateType.PER_NIGHT

    def get_default_rate_plan_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito tariffa piano tariffario ID (`get_default_rate_plan_id`) di `GroupMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return settings.default_rate_plan_group_id or settings.default_rate_plan_id

    def get_default_payment_method_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito pagamento metodo ID (`get_default_payment_method_id`) di `GroupMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return settings.default_payment_method_group_id or settings.default_payment_method_id


class _QuoteBehaviorMixin:
    """Mixin funzionale `_QuoteBehaviorMixin` per la gestione di preventivo behavior mixin (del modulo Preventivi e Conferme).
    """

    @property
    def kind(self) -> DocumentKind:
        """Esegue l'operazione di tipologia (`kind`) di `_QuoteBehaviorMixin`.

        Returns:
            DocumentKind: Istanza di `DocumentKind` risultante dall'esecuzione.
        """
        return DocumentKind.QUOTATION

    @property
    def show_caparra(self) -> bool:
        """Avvia, configura o prepara caparra (`show_caparra`) di `_QuoteBehaviorMixin`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return False

    def get_payment_instructions(self, payment_method: Any, lang: Language | str) -> str:
        """Recupera e restituisce pagamento instructions (`get_payment_instructions`) di `_QuoteBehaviorMixin`.

        Args:
            payment_method (Any): Parametro relativo a pagamento metodo (`payment_method`).
            lang (Language | str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not payment_method:
            return ""
        if hasattr(payment_method, "get_localized"):
            return payment_method.get_localized("instructions_text", lang)
        code = str(lang.value if hasattr(lang, "value") else lang).upper()
        if code == "EN":
            return (payment_method.instructions_text_en or payment_method.instructions_text_it) or ""
        return payment_method.instructions_text_it or ""

    def get_intro_text(self, settings: Any, lang: Language | str) -> str:
        """Recupera e restituisce testo introduttivo testo (`get_intro_text`) di `_QuoteBehaviorMixin`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
            lang (Language | str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not settings:
            return ""
        if hasattr(settings, "get_localized"):
            return settings.get_localized("intro_text", lang)
        code = str(lang.value if hasattr(lang, "value") else lang).upper()
        if code == "EN":
            return (settings.intro_text_en or settings.intro_text_it) or ""
        return settings.intro_text_it or ""

    def get_action_button_state(
        self,
        loaded_id: Optional[int],
        loaded_type: Optional[str],
        is_dirty: bool,
    ) -> ActionButtonState:
        """Recupera e restituisce action pulsante stato (`get_action_button_state`) di `_QuoteBehaviorMixin`.

        Args:
            loaded_id (Optional[int]): Identificativo univoco relativo a caricato (`loaded_id`).
            loaded_type (Optional[str]): Parametro relativo a caricato tipo (`loaded_type`).
            is_dirty (bool): Flag booleano di controllo per verifica modificato (`is_dirty`).

        Returns:
            ActionButtonState: Istanza di `ActionButtonState` risultante dall'esecuzione.
        """
        if loaded_id is None:
            return ActionButtonState(
                text="Save & Generate Quote",
                enabled=True,
                tooltip="",
            )
        if is_dirty:
            return ActionButtonState(
                text="Update Quote",
                enabled=True,
                tooltip="Salva le modifiche apportate sul documento esistente",
            )
        return ActionButtonState(
            text="No Changes to Save",
            enabled=False,
            tooltip="Nessuna modifica rilevata. Modifica un campo o converti in conferma per salvare.",
        )


class _ConfirmationBehaviorMixin:
    """Mixin funzionale `_ConfirmationBehaviorMixin` per la gestione di conferma behavior mixin (del modulo Preventivi e Conferme).
    """

    @property
    def kind(self) -> DocumentKind:
        """Esegue l'operazione di tipologia (`kind`) di `_ConfirmationBehaviorMixin`.

        Returns:
            DocumentKind: Istanza di `DocumentKind` risultante dall'esecuzione.
        """
        return DocumentKind.CONFIRMATION

    @property
    def show_caparra(self) -> bool:
        """Avvia, configura o prepara caparra (`show_caparra`) di `_ConfirmationBehaviorMixin`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return True

    def get_payment_instructions(self, payment_method: Any, lang: Language | str) -> str:
        """Recupera e restituisce pagamento instructions (`get_payment_instructions`) di `_ConfirmationBehaviorMixin`.

        Args:
            payment_method (Any): Parametro relativo a pagamento metodo (`payment_method`).
            lang (Language | str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not payment_method:
            return ""
        if hasattr(payment_method, "get_localized"):
            conf_text = payment_method.get_localized("confirmation_text", lang)
            if conf_text:
                return conf_text
            return payment_method.get_localized("instructions_text", lang)
        code = str(lang.value if hasattr(lang, "value") else lang).upper()
        if code == "EN":
            return (
                payment_method.confirmation_text_en
                or payment_method.instructions_text_en
                or payment_method.confirmation_text_it
                or payment_method.instructions_text_it
                or ""
            )
        return (payment_method.confirmation_text_it or payment_method.instructions_text_it) or ""

    def get_intro_text(self, settings: Any, lang: Language | str) -> str:
        """Recupera e restituisce testo introduttivo testo (`get_intro_text`) di `_ConfirmationBehaviorMixin`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
            lang (Language | str): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not settings:
            return ""
        if hasattr(settings, "get_localized"):
            conf_intro = settings.get_localized("confirmation_intro_text", lang)
            if conf_intro:
                return conf_intro
            return settings.get_localized("intro_text", lang)
        code = str(lang.value if hasattr(lang, "value") else lang).upper()
        if code == "EN":
            return (settings.confirmation_intro_text_en or settings.confirmation_intro_text_it) or ""
        return settings.confirmation_intro_text_it or ""

    def get_action_button_state(
        self,
        loaded_id: Optional[int],
        loaded_type: Optional[str],
        is_dirty: bool,
    ) -> ActionButtonState:
        """Recupera e restituisce action pulsante stato (`get_action_button_state`) di `_ConfirmationBehaviorMixin`.

        Args:
            loaded_id (Optional[int]): Identificativo univoco relativo a caricato (`loaded_id`).
            loaded_type (Optional[str]): Parametro relativo a caricato tipo (`loaded_type`).
            is_dirty (bool): Flag booleano di controllo per verifica modificato (`is_dirty`).

        Returns:
            ActionButtonState: Istanza di `ActionButtonState` risultante dall'esecuzione.
        """
        if loaded_id is None:
            return ActionButtonState(
                text="Save & Generate Confirmation",
                enabled=True,
                tooltip="",
            )
        if loaded_type == DocumentKind.QUOTATION.value:
            return ActionButtonState(
                text="Convert to Confirmation",
                enabled=True,
                tooltip="Genera una nuova conferma collegata a questo preventivo",
            )
        if is_dirty:
            return ActionButtonState(
                text="Update Confirmation",
                enabled=True,
                tooltip="Salva le modifiche apportate sul documento esistente",
            )
        return ActionButtonState(
            text="No Changes to Save",
            enabled=False,
            tooltip="Nessuna modifica rilevata. Modifica un campo o converti in conferma per salvare.",
        )


class IndividualQuoteMode(_QuoteBehaviorMixin, IndividualMode):
    """Classe `IndividualQuoteMode` che rappresenta e gestisce individuale preventivo modalità (del modulo Preventivi e Conferme).
    """

    @property
    def supports_web_retrieval(self) -> bool:
        """Verifica la condizione relativa a web retrieval (`supports_web_retrieval`) di `IndividualQuoteMode`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return True

    def get_default_ending_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito chiusura documento ID (`get_default_ending_id`) di `IndividualQuoteMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return settings.default_quote_ending_id

    def is_section_default_enabled(self, section: Any) -> bool:
        """Verifica la condizione relativa a sezione documento predefinito abilitato (`is_section_default_enabled`) di `IndividualQuoteMode`.

        Args:
            section (Any): Parametro relativo a sezione documento (`section`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool(getattr(section, "is_default_on", False))


class IndividualConfirmationMode(_ConfirmationBehaviorMixin, IndividualMode):
    """Classe `IndividualConfirmationMode` che rappresenta e gestisce individuale conferma modalità (del modulo Preventivi e Conferme).
    """

    def get_default_ending_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito chiusura documento ID (`get_default_ending_id`) di `IndividualConfirmationMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return settings.default_confirmation_ending_id

    def is_section_default_enabled(self, section: Any) -> bool:
        """Verifica la condizione relativa a sezione documento predefinito abilitato (`is_section_default_enabled`) di `IndividualConfirmationMode`.

        Args:
            section (Any): Parametro relativo a sezione documento (`section`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool(getattr(section, "is_default_confirmation", False))


class GroupQuoteMode(_QuoteBehaviorMixin, GroupMode):
    """Classe `GroupQuoteMode` che rappresenta e gestisce gruppo preventivo modalità (del modulo Preventivi e Conferme).
    """

    def get_default_ending_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito chiusura documento ID (`get_default_ending_id`) di `GroupQuoteMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return settings.default_quote_ending_group_id or settings.default_quote_ending_id

    def is_section_default_enabled(self, section: Any) -> bool:
        """Verifica la condizione relativa a sezione documento predefinito abilitato (`is_section_default_enabled`) di `GroupQuoteMode`.

        Args:
            section (Any): Parametro relativo a sezione documento (`section`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool(getattr(section, "is_default_group", False))


class GroupConfirmationMode(_ConfirmationBehaviorMixin, GroupMode):
    """Classe `GroupConfirmationMode` che rappresenta e gestisce gruppo conferma modalità (del modulo Preventivi e Conferme).
    """

    def get_default_ending_id(self, settings: Any) -> Optional[int]:
        """Recupera e restituisce predefinito chiusura documento ID (`get_default_ending_id`) di `GroupConfirmationMode`.

        Args:
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not settings:
            return None
        return (
            settings.default_confirmation_ending_group_id
            or settings.default_confirmation_ending_id
        )

    def is_section_default_enabled(self, section: Any) -> bool:
        """Verifica la condizione relativa a sezione documento predefinito abilitato (`is_section_default_enabled`) di `GroupConfirmationMode`.

        Args:
            section (Any): Parametro relativo a sezione documento (`section`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool(getattr(section, "is_default_group_confirmation", False))


class GroupSeriesMode(GroupMode, ABC):
    """Classe base astratta `GroupSeriesMode` per i documenti di Serie di Gruppi (Tour Operator)."""

    @property
    def is_group_series(self) -> bool:
        """Restituisce `True` per le modalità Serie di Gruppi (`is_group_series`).

        Returns:
            bool: Sempre `True`.
        """
        return True


class GroupSeriesQuoteMode(GroupSeriesMode, GroupQuoteMode):
    """Modalità operativa `GroupSeriesQuoteMode` per Preventivi di Serie di Gruppi."""


class GroupSeriesConfirmationMode(GroupSeriesMode, GroupConfirmationMode):
    """Modalità operativa `GroupSeriesConfirmationMode` per Conferme di Serie di Gruppi."""


class WorkflowModeFactory:
    """Factory `WorkflowModeFactory` per l'istanziazione e risoluzione di flusso di lavoro modalità factory (del modulo Preventivi e Conferme).

    Attributes:
        _INSTANCES (dict[tuple[DocumentKind, bool, bool], WorkflowMode]): Registro singleton delle modalità supportate.
    """

    _INSTANCES: dict[tuple[DocumentKind, bool, bool], WorkflowMode] = {
        (DocumentKind.QUOTATION, False, False): IndividualQuoteMode(),
        (DocumentKind.CONFIRMATION, False, False): IndividualConfirmationMode(),
        (DocumentKind.QUOTATION, True, False): GroupQuoteMode(),
        (DocumentKind.CONFIRMATION, True, False): GroupConfirmationMode(),
        (DocumentKind.QUOTATION, True, True): GroupSeriesQuoteMode(),
        (DocumentKind.CONFIRMATION, True, True): GroupSeriesConfirmationMode(),
    }

    @classmethod
    def from_selection(
        cls,
        kind: DocumentKind | str,
        is_group: bool = False,
        is_group_series: bool = False,
    ) -> WorkflowMode:
        """Risolve la modalità operativa a partire da tipo documento e target (`from_selection`).

        Args:
            kind (DocumentKind | str): Tipologia documento (`'Q'` o `'C'`).
            is_group (bool): `True` se documento di gruppo singolo o serie.
            is_group_series (bool): `True` se documento di Serie di Gruppi.

        Returns:
            WorkflowMode: Istanza singleton di `WorkflowMode` corrispondente.
        """
        resolved_kind = (
            kind if isinstance(kind, DocumentKind) else DocumentKind(str(kind))
        )
        eff_series = bool(is_group_series)
        eff_group = True if eff_series else bool(is_group)
        return cls._INSTANCES[(resolved_kind, eff_group, eff_series)]
