"""Modulo `features/quotes/ui/components/section_row.py` dedicato a sezione documento riga (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Optional
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QWidget,
)
from PyQt6.QtCore import Qt, QPoint, QMimeData
from PyQt6.QtGui import (
    QDrag,
    QMouseEvent,
    QDragEnterEvent,
    QDragMoveEvent,
    QDragLeaveEvent,
    QDropEvent,
)

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from features.quotes.domain.line_items import SectionLineItem
from features.quotes.domain.value_objects import Language
from features.quotes.ui.components.base import GeneratorRowComponent

if TYPE_CHECKING:
    from features.quotes.persistence.models import TemplateSection


class _DragHandleLabel(QLabel):
    """Classe `_DragHandleLabel` che rappresenta e gestisce drag gestione etichetta (del modulo Preventivi e Conferme).

    Attributes:
        _drag_start_pos (Optional[QPoint]): Parametro relativo a drag avvio posizione (`_drag_start_pos`).
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Inizializza una nuova istanza di `_DragHandleLabel` configurando lo stato interno e le dipendenze.

        Args:
            parent (Optional[QWidget]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__("⠿", parent)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Trascina per spostare su o giù / Drag to reorder")
        self.setStyleSheet(
            "QLabel {"
            "  color: #94A3B8;"
            "  font-size: 16px;"
            "  font-weight: bold;"
            "  padding: 0 4px;"
            "  min-width: 18px;"
            "}"
            "QLabel:hover {"
            "  color: #2563EB;"
            "  background-color: #EFF6FF;"
            "  border-radius: 3px;"
            "}"
        )
        self._drag_start_pos: Optional[QPoint] = None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse pressione tasto evento (`mousePressEvent`) di `_DragHandleLabel`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse rilascio evento (`mouseReleaseEvent`) di `_DragHandleLabel`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._drag_start_pos = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse spostamento evento (`mouseMoveEvent`) di `_DragHandleLabel`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._drag_start_pos is not None:
            if (event.pos() - self._drag_start_pos).manhattanLength() >= QApplication.startDragDistance():
                parent = self.parentWidget()
                if isinstance(parent, _DraggableSectionRowWidget):
                    parent.start_drag(event.pos())
                    self.setCursor(Qt.CursorShape.OpenHandCursor)
                    self._drag_start_pos = None
                    return
        super().mouseMoveEvent(event)


class _DraggableSectionRowWidget(QWidget):
    """Componente grafico PyQt6 `_DraggableSectionRowWidget` dedicato a draggable sezione documento riga widget grafico (del modulo Preventivi e Conferme).

    Attributes:
        owner: Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        _drag_start_pos (Optional[QPoint]): Parametro relativo a drag avvio posizione (`_drag_start_pos`).
    """

    def __init__(self, owner: "SectionRowComponent") -> None:
        """Inizializza una nuova istanza di `_DraggableSectionRowWidget` configurando lo stato interno e le dipendenze.

        Args:
            owner ('SectionRowComponent'): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        """
        super().__init__()
        self.owner = owner
        self._drag_start_pos: Optional[QPoint] = None
        self.setAcceptDrops(True)
        self._set_normal_style()

    def _set_normal_style(self) -> None:
        """Imposta e aggiorna ordinario stile grafico (`_set_normal_style`) di `_DraggableSectionRowWidget`.
        """
        self.setStyleSheet(
            "QWidget {"
            "  background-color: #FFFFFF;"
            "  border: 1px solid #E2E8F0;"
            "  border-radius: 4px;"
            "}"
            "QWidget:hover {"
            "  background-color: #F8FAFC;"
            "  border-color: #CBD5E1;"
            "}"
        )

    def _set_drop_indicator(self, drop_above: bool) -> None:
        """Imposta e aggiorna drop indicator (`_set_drop_indicator`) di `_DraggableSectionRowWidget`.

        Args:
            drop_above (bool): Parametro relativo a drop above (`drop_above`).
        """
        if drop_above:
            self.setStyleSheet(
                "QWidget {"
                "  background-color: #EFF6FF;"
                "  border-top: 2px solid #2563EB;"
                "  border-bottom: 1px solid #E2E8F0;"
                "  border-left: 1px solid #2563EB;"
                "  border-right: 1px solid #2563EB;"
                "  border-radius: 2px;"
                "}"
            )
        else:
            self.setStyleSheet(
                "QWidget {"
                "  background-color: #EFF6FF;"
                "  border-bottom: 2px solid #2563EB;"
                "  border-top: 1px solid #E2E8F0;"
                "  border-left: 1px solid #2563EB;"
                "  border-right: 1px solid #2563EB;"
                "  border-radius: 2px;"
                "}"
            )

    def start_drag(self, pos: QPoint) -> None:
        """Avvia, configura o prepara drag (`start_drag`) di `_DraggableSectionRowWidget`.

        Args:
            pos (QPoint): Parametro relativo a posizione (`pos`).
        """
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(
            "application/x-paolosoft-section-id",
            str(self.owner.sec_id).encode("utf-8"),
        )
        drag.setMimeData(mime)

        pixmap = self.grab()
        drag.setPixmap(pixmap)
        drag.setHotSpot(QPoint(min(pos.x(), 40), min(pos.y(), self.height() // 2)))
        self._drag_start_pos = None
        drag.exec(Qt.DropAction.MoveAction)
        self._set_normal_style()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse pressione tasto evento (`mousePressEvent`) di `_DraggableSectionRowWidget`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse rilascio evento (`mouseReleaseEvent`) di `_DraggableSectionRowWidget`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._drag_start_pos = None
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse spostamento evento (`mouseMoveEvent`) di `_DraggableSectionRowWidget`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._drag_start_pos is not None:
            if (event.pos() - self._drag_start_pos).manhattanLength() >= QApplication.startDragDistance():
                self.start_drag(event.pos())
                return
        super().mouseMoveEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Esegue l'operazione di drag tasto Invio evento (`dragEnterEvent`) di `_DraggableSectionRowWidget`.

        Args:
            event (QDragEnterEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.mimeData().hasFormat("application/x-paolosoft-section-id"):
            event.acceptProposedAction()
            drop_above = event.position().toPoint().y() < (self.height() / 2)
            self._set_drop_indicator(drop_above)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        """Esegue l'operazione di drag spostamento evento (`dragMoveEvent`) di `_DraggableSectionRowWidget`.

        Args:
            event (QDragMoveEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.mimeData().hasFormat("application/x-paolosoft-section-id"):
            event.acceptProposedAction()
            drop_above = event.position().toPoint().y() < (self.height() / 2)
            self._set_drop_indicator(drop_above)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        """Esegue l'operazione di drag leave evento (`dragLeaveEvent`) di `_DraggableSectionRowWidget`.

        Args:
            event (QDragLeaveEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._set_normal_style()

    def dropEvent(self, event: QDropEvent) -> None:
        """Esegue l'operazione di drop evento (`dropEvent`) di `_DraggableSectionRowWidget`.

        Args:
            event (QDropEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._set_normal_style()
        if event.mimeData().hasFormat("application/x-paolosoft-section-id"):
            dragged_sec_id = int(
                event.mimeData().data("application/x-paolosoft-section-id").data().decode("utf-8")
            )
            drop_above = event.position().toPoint().y() < (self.height() / 2)
            if self.owner._on_reorder is not None:
                self.owner._on_reorder(dragged_sec_id, self.owner.sec_id, drop_above)
            event.acceptProposedAction()


class SectionRowComponent(GeneratorRowComponent):
    """Componente grafico PyQt6 `SectionRowComponent` dedicato a sezione documento riga componente (del modulo Preventivi e Conferme).

    Attributes:
        _on_change: Parametro relativo a su modifica (`_on_change`).
        _on_move: Parametro relativo a su spostamento (`_on_move`).
        _on_reorder: Parametro relativo a su reorder (`_on_reorder`).
        sec_id: Identificativo univoco relativo a secondi / sezione (`sec_id`).
        internal_name (str): Nome interno della sezione nel catalogo.
        drag_handle: Parametro relativo a drag gestione (`drag_handle`).
        checkbox: Parametro relativo a casella di spunta (`checkbox`).
        modified_badge (QLabel): Indicatore visivo mostrato quando la sezione è stata modificata manualmente.
        up_btn: Parametro relativo a su pulsante (`up_btn`).
        down_btn: Parametro relativo a giù pulsante (`down_btn`).
    """

    def __init__(
        self,
        sec: TemplateSection,
        is_checked: bool,
        on_change: Optional[Callable[..., None]],
        on_move: Callable[["SectionRowComponent", int], None],
        on_reorder: Optional[Callable[[int, int, bool], None]] = None,
    ) -> None:
        """Inizializza una nuova istanza di `SectionRowComponent` configurando lo stato interno e le dipendenze.

        Args:
            sec (TemplateSection): Parametro relativo a secondi / sezione (`sec`).
            is_checked (bool): Flag booleano di controllo per verifica checked (`is_checked`).
            on_change (Optional[Callable[..., None]]): Callback invocato al cambio di stato della spunta.
            on_move (Callable[['SectionRowComponent', int], None]): Parametro relativo a su spostamento (`on_move`).
            on_reorder (Optional[Callable[[int, int, bool], None]]): Parametro relativo a su reorder (`on_reorder`).
        """
        row_w = _DraggableSectionRowWidget(self)
        super().__init__(row_w)
        self._on_change = on_change
        self._on_move = on_move
        self._on_reorder = on_reorder
        self.sec_id = sec.id
        self.internal_name: str = getattr(sec, "internal_name", "") or ""
        self._is_modified: bool = False

        row_lay = QHBoxLayout(row_w)
        row_lay.setContentsMargins(4, 3, 6, 3)
        row_lay.setSpacing(6)

        # Drag grip handle
        self.drag_handle = _DragHandleLabel(row_w)
        row_lay.addWidget(self.drag_handle)

        self.checkbox = QCheckBox(sec.internal_name)
        self.checkbox.setProperty("sec_id", sec.id)
        self.checkbox.setChecked(is_checked)
        self.checkbox.setStyleSheet("QCheckBox { font-size: 12px; color: #1E293B; }")
        row_lay.addWidget(self.checkbox, 1)

        self.modified_badge = QLabel("✏️")
        self.modified_badge.setStyleSheet(
            "QLabel { font-size: 11px; color: #d97706; background: transparent; border: none; padding: 0 2px; }"
        )
        self.modified_badge.setToolTip(
            "Sezione modificata manualmente — togli e rimetti la spunta per ripristinare il testo originale."
        )
        self.modified_badge.setVisible(False)
        row_lay.addWidget(self.modified_badge)

        btn_style = (
            "QPushButton {"
            "  background-color: #FFFFFF;"
            "  color: #2C3E50;"
            "  border: 1px solid #CED4DA;"
            "  border-radius: 3px;"
            "  padding: 0px;"
            "  font-size: 11px;"
            "  font-weight: bold;"
            "}"
            "QPushButton:hover {"
            "  background-color: #E9ECEF;"
            "}"
            "QPushButton:pressed {"
            "  background-color: #DEE2E6;"
            "}"
        )

        self.up_btn = QPushButton("▲")
        self.up_btn.setFixedSize(26, 24)
        self.up_btn.setProperty("class", "orderBtn")
        self.up_btn.setStyleSheet(btn_style)
        self.up_btn.setToolTip("Move Up / Sposta Su")

        self.down_btn = QPushButton("▼")
        self.down_btn.setFixedSize(26, 24)
        self.down_btn.setProperty("class", "orderBtn")
        self.down_btn.setStyleSheet(btn_style)
        self.down_btn.setToolTip("Move Down / Sposta Giù")

        row_lay.addWidget(self.up_btn)
        row_lay.addWidget(self.down_btn)

        self.up_btn.clicked.connect(lambda _: self._on_move(self, -1))
        self.down_btn.clicked.connect(lambda _: self._on_move(self, 1))

        # Hide the up/down buttons since drag-and-drop replaces them visually,
        # keeping them accessible for unit test styling & attribute assertions.
        self.up_btn.hide()
        self.down_btn.hide()

        if on_change is not None:
            self.connect_signals(on_change)

    @property
    def is_modified(self) -> bool:
        """Indica se la sezione corrente ha modifiche manuali rispetto al modello originale (`is_modified`).

        Returns:
            bool: `True` se la sezione è modificata manualmente, `False` altrimenti.
        """
        return self._is_modified

    def set_modified(self, modified: bool) -> None:
        """Aggiorna l'indicatore visivo e il tooltip di sezione modificata manualmente (`set_modified`).

        Args:
            modified (bool): `True` per evidenziare la sezione come modificata manualmente.
        """
        self._is_modified = bool(modified)
        self.modified_badge.setVisible(self._is_modified)
        if self._is_modified:
            self.checkbox.setToolTip(
                "Sezione modificata manualmente — togli e rimetti la spunta per ripristinare il testo originale."
            )
        else:
            self.checkbox.setToolTip("")

    def connect_signals(self, on_change: Optional[Callable[..., None]] = None) -> None:
        """Esegue l'operazione di connessione segnali Qt (`connect_signals`) di `SectionRowComponent`.

        Args:
            on_change (Optional[Callable[..., None]]): Callback invocato al cambio di stato della casella di spunta.
        """
        cb = on_change or self._on_change
        if cb is not None:
            self._on_change = cb
            self.checkbox.stateChanged.connect(
                lambda state, comp=self, fn=cb: self._dispatch_checkbox_changed(fn, comp, state)
            )

    @staticmethod
    def _dispatch_checkbox_changed(
        fn: Callable[..., None],
        comp: "SectionRowComponent",
        state: int,
    ) -> None:
        """Inoltra l'evento di cambio spunta supportando sia callback `(comp, checked)` sia callback legacy (`_dispatch_checkbox_changed`).

        Args:
            fn (Callable[..., None]): Callback registrato sul componente.
            comp (SectionRowComponent): Componente riga sezione interessato.
            state (int): Stato intero Qt della `QCheckBox`.
        """
        is_checked = bool(comp.checkbox.isChecked())
        if getattr(fn, "_accepts_section_component", False):
            fn(comp, is_checked)
        else:
            fn(state)

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `SectionRowComponent`."""
        try:
            self.checkbox.stateChanged.disconnect()
        except TypeError:
            pass

    def to_domain(
        self,
        session: Any,
        lang: Language,
        **kwargs: Any,
    ) -> Optional[SectionLineItem]:
        """Esegue l'operazione di a dominio (`to_domain`) di `SectionRowComponent`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            lang (Language): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Optional[SectionLineItem]: Istanza di `Optional[SectionLineItem]` risultante dall'esecuzione.
        """
        if not self.checkbox.isChecked():
            return None
        if session is None or is_http_thin_client():
            sec = next(
                (s for s in CatalogHttpCache.get_items("template_sections") if s.id == self.sec_id),
                None,
            )
        else:
            from features.quotes.persistence.models import TemplateSection

            sec = session.get(TemplateSection, self.sec_id)
        if not sec:
            return None

        display_order: int = int(kwargs.get("display_order", 0))
        loaded_snapshots: dict[int, dict] = kwargs.get("loaded_snapshots") or {}
        sec_snap = loaded_snapshots.get(sec.id)
        if sec_snap and sec_snap.get("lang") == lang.code and sec_snap.get("title"):
            sec_title = sec_snap["title"]
            sec_content = sec_snap.get("content") or ""
            sec_internal = sec_snap.get("internal_name") or sec.internal_name
            sec_is_modified = bool(sec_snap.get("is_modified", False))
        else:
            sec_title = sec.get_localized("title", lang)
            sec_content = sec.get_localized("content_text", lang)
            sec_internal = sec.internal_name
            sec_is_modified = False

        return SectionLineItem(
            section_id=sec.id,
            display_order=display_order,
            snapshot_title=sec_title,
            snapshot_content=sec_content,
            internal_name=sec_internal,
            is_modified=sec_is_modified,
        )
