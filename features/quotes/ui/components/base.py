"""Modulo `features/quotes/ui/components/base.py` dedicato a base (del modulo Preventivi e Conferme)."""
from abc import ABC, abstractmethod
from typing import Any, Callable, Optional
from PyQt6.QtWidgets import QWidget

from features.quotes.domain.line_items import DocumentComponent
from features.quotes.domain.modes import WorkflowMode
from features.quotes.domain.value_objects import Language


class GeneratorRowComponent(ABC):
    """Componente grafico PyQt6 `GeneratorRowComponent` dedicato a generatore riga componente (del modulo Preventivi e Conferme).

    Attributes:
        widget: Parametro relativo a widget grafico (`widget`).
    """

    def __init__(self, widget: QWidget) -> None:
        """Inizializza una nuova istanza di `GeneratorRowComponent` configurando lo stato interno e le dipendenze.

        Args:
            widget (QWidget): Parametro relativo a widget grafico (`widget`).
        """
        self.widget = widget

    def tr(self, text: str) -> str:
        """Esegue l'operazione di traduzione (`tr`) di `GeneratorRowComponent`.

        Args:
            text (str): Stringa di testo da analizzare, formattare o visualizzare.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.widget.tr(text)

    @abstractmethod
    def connect_signals(self, on_change: Callable[[], None]) -> None:
        """Esegue l'operazione di connessione segnali Qt (`connect_signals`) di `GeneratorRowComponent`.

        Args:
            on_change (Callable[[], None]): Parametro relativo a su modifica (`on_change`).
        """

    @abstractmethod
    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `GeneratorRowComponent`."""

    def apply_workflow_mode(self, mode: WorkflowMode) -> None:
        """Esegue la procedura di flusso di lavoro modalità (`apply_workflow_mode`) di `GeneratorRowComponent`.

        Args:
            mode (WorkflowMode): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
        """

    @abstractmethod
    def to_domain(
        self, session: Any, lang: Language, **kwargs: Any
    ) -> Optional[DocumentComponent]:
        """Esegue l'operazione di a dominio (`to_domain`) di `GeneratorRowComponent`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            lang (Language): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Optional[DocumentComponent]: Istanza di `Optional[DocumentComponent]` risultante dall'esecuzione.
        """
