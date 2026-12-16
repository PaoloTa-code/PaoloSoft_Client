"""Modulo `ui/settings/basic_crud_widget.py` dedicato alla lista catalogo Hospitality moderna (`BasicCrudWidget`).

Sostituisce la classica griglia stile client di database (senza numeri riga, senza colonne ID/Ordine
numeriche e senza linee verticali) con righe ricche a due livelli tipografici, badge semantici,
maniglia discreta di trascinamento (`⋮⋮`) e azioni rapide inline.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from PyQt6.QtCore import QMimeData, QPoint, Qt, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDrag,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client import get_shared_api_client
from api_sdk.remote_catalogs import (
    CatalogHttpCache,
    catalog_entity_key,
    is_supported_language_model,
    is_translatable_item,
)
from core.i18n import get_ui_lang_code
from core.paths import resource_path
from .common import _notify_generator_refresh
from .crud_dialog import CrudDialog
from .registry import SettingsPageRegistry
from .theme import (
    SETTINGS_SECTION_META,
    apply_status_pill_style,
    build_settings_page_shell,
    tinted_svg_icon,
)

_ROLE_ITEM_ID = Qt.ItemDataRole.UserRole
_ROLE_SEARCH_TEXT = Qt.ItemDataRole.UserRole + 1
_ROLE_DISPLAY_TITLE = Qt.ItemDataRole.UserRole + 2

_CATALOG_PRESENTATION: dict[str, tuple[str, str]] = {
    "room_types": ("rooms", "Tipologie Camera"),
    "meeting_rooms": ("meeting_rooms", "Sale Meeting"),
    "board_bases": ("board_bases", "Trattamenti"),
    "rate_plans": ("rate_plans", "Piani Tariffari"),
    "supplements": ("supplements", "Supplementi e Servizi Extra"),
    "payment_methods": ("payments", "Metodi di Pagamento"),
    "template_sections": ("sections", "Sezioni e Clausole Documento"),
    "document_endings": ("endings", "Testi di Chiusura"),
    "doc_statuses": ("statuses", "Stati Documento"),
    "languages": ("languages", "Lingue Supportate"),
}

_PRICING_LOGIC_LABELS_IT: dict[str, str] = {
    "PER_DAY": "Per Giorno",
    "PER_NIGHT": "Per Notte",
    "PER_STAY": "Per Soggiorno",
    "PER_PERSON": "A Persona",
    "PER_PERSON_PER_NIGHT": "A Persona / Notte",
    "PER_PERSON_PER_DAY": "A Persona / Giorno",
    "PER_UNIT": "Per Unità",
}


def _json_safe_crud_payload(data: dict) -> dict:
    """Converte eventuali valori Enum nel payload CRUD in stringhe JSON-compatibili (`_json_safe_crud_payload`).

    Args:
        data (dict): Dizionario estratto dal dialog CRUD.

    Returns:
        dict: Dizionario pronto per chiamata HTTP verso `/api/v1/catalogs/*`.
    """
    return {k: (v.value if isinstance(v, Enum) else v) for k, v in data.items()}


def _format_eur(val: Any) -> str:
    """Formatta un importo numerico in valuta euro leggibile in italiano (`_format_eur`).

    Args:
        val (Any): Valore numerico da formattare.

    Returns:
        str: Stringa formattata (es. `'€ 15,00'`).
    """
    try:
        return f"€ {float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return str(val or "€ 0,00")


def _make_pill(text: str, tone: str = "neutral") -> QLabel:
    """Crea una pillola di stato compatta e trasparente agli eventi mouse per le righe lista (`_make_pill`).

    Args:
        text (str): Etichetta breve della pillola.
        tone (str): Tono semantico (`'info'`, `'success'`, `'warning'`, `'teal'`, `'purple'`, `'navy'`, `'neutral'`).

    Returns:
        QLabel: Etichetta pillola configurata.
    """
    lbl = QLabel(text)
    apply_status_pill_style(lbl, tone, compact=True)
    lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
    return lbl


class ReorderableTableWidget(QTableWidget):
    """Lista tabellare PyQt6 con trascinamento fluido delle righe per il riordinamento visivo (`ReorderableTableWidget`).

    Attributes:
        row_dropped: Segnale emesso al rilascio con `(src_row, dest_row)`.
        _reorder_enabled (bool): Abilita o disabilita il trascinamento manuale.
        _drag_start_pos: Posizione iniziale del puntatore all'inizio del trascinamento.
        _drag_start_row (int): Indice riga di partenza del trascinamento.
        _target_indicator_row (int): Indice riga target durante il drag-over.
        _drop_above (bool): Indica se l'inserimento avverrà sopra o sotto la riga target.
    """

    row_dropped = pyqtSignal(int, int)

    def __init__(self, parent=None):
        """Inizializza una nuova istanza di `ReorderableTableWidget` configurando il drag-and-drop (`__init__`).

        Args:
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self._reorder_enabled: bool = False
        self._drag_start_pos = None
        self._drag_start_row: int = -1
        self._target_indicator_row: int = -1
        self._drop_above: bool = True
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

    def set_reorder_enabled(self, enabled: bool) -> None:
        """Abilita o disabilita il riordinamento tramite trascinamento (`set_reorder_enabled`).

        Args:
            enabled (bool): `True` per attivare il drag-and-drop tra righe.
        """
        self._reorder_enabled = enabled

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Registra riga e posizione iniziale per eventuale trascinamento (`mousePressEvent`).

        Args:
            event (QMouseEvent): Evento pressione mouse Qt.
        """
        if self._reorder_enabled and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
            self._drag_start_row = self.rowAt(event.pos().y())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Reimposta lo stato interno al rilascio del pulsante mouse (`mouseReleaseEvent`).

        Args:
            event (QMouseEvent): Evento rilascio mouse Qt.
        """
        self._drag_start_pos = None
        self._drag_start_row = -1
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Avvia il trascinamento con anteprima pulita del titolo riga (`mouseMoveEvent`).

        Args:
            event (QMouseEvent): Evento movimento mouse Qt.
        """
        if (
            self._reorder_enabled
            and (event.buttons() & Qt.MouseButton.LeftButton)
            and self._drag_start_pos is not None
            and self._drag_start_row >= 0
        ):
            if (event.pos() - self._drag_start_pos).manhattanLength() >= QApplication.startDragDistance():
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData(
                    "application/x-paolosoft-table-row",
                    str(self._drag_start_row).encode("utf-8"),
                )
                drag.setMimeData(mime)

                row_h = max(36, min(52, self.rowHeight(self._drag_start_row)))
                table_w = max(180, min(520, self.viewport().width()))
                pixmap = QPixmap(table_w, row_h)
                pixmap.fill(QColor(239, 246, 255))
                painter = QPainter(pixmap)
                painter.setPen(QPen(QColor(2, 132, 199), 2))
                painter.drawRoundedRect(1, 1, table_w - 2, row_h - 2, 6, 6)

                it0 = self.item(self._drag_start_row, 0)
                txt = str(it0.data(_ROLE_DISPLAY_TITLE) or "") if it0 is not None else ""
                if not txt:
                    for c in range(self.columnCount()):
                        it = self.item(self._drag_start_row, c)
                        if it and it.text() and not it.text().isdigit():
                            txt = it.text()
                            break
                if not txt:
                    txt = f"Elemento {self._drag_start_row + 1}"

                painter.setPen(QColor(15, 41, 66))
                painter.drawText(16, row_h // 2 + 5, f"⋮⋮  {txt[:48]}")
                painter.end()

                drag.setPixmap(pixmap)
                drag.setHotSpot(QPoint(min(40, table_w // 4), row_h // 2))

                self._drag_start_pos = None
                drag.exec(Qt.DropAction.MoveAction)
                self._target_indicator_row = -1
                self.viewport().update()
                return
        super().mouseMoveEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        """Accetta il trascinamento se il formato MIME è una riga PaoloSoft (`dragEnterEvent`).

        Args:
            event (QDragEnterEvent): Evento Qt drag enter.
        """
        if self._reorder_enabled and event.mimeData().hasFormat("application/x-paolosoft-table-row"):
            event.acceptProposedAction()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        """Aggiorna la riga di destinazione e ridisegna l'indicatore blu di inserimento (`dragMoveEvent`).

        Args:
            event (QDragMoveEvent): Evento Qt drag move.
        """
        if self._reorder_enabled and event.mimeData().hasFormat("application/x-paolosoft-table-row"):
            pos = event.position().toPoint()
            row = self.rowAt(pos.y())
            if row >= 0:
                row_y = self.rowViewportPosition(row)
                row_h = self.rowHeight(row)
                self._drop_above = (pos.y() - row_y) < (row_h / 2)
                self._target_indicator_row = row
            else:
                self._target_indicator_row = self.rowCount() - 1
                self._drop_above = False
            self.viewport().update()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        """Nasconde l'indicatore di inserimento all'uscita del puntatore (`dragLeaveEvent`).

        Args:
            event (QDragLeaveEvent): Evento Qt drag leave.
        """
        self._target_indicator_row = -1
        self.viewport().update()

    def dropEvent(self, event: QDropEvent) -> None:
        """Calcola l'indice finale ed emette `row_dropped` al rilascio della riga (`dropEvent`).

        Args:
            event (QDropEvent): Evento Qt drop.
        """
        if self._reorder_enabled and event.mimeData().hasFormat("application/x-paolosoft-table-row"):
            src_row = int(
                event.mimeData().data("application/x-paolosoft-table-row").data().decode("utf-8")
            )
            target_row = self._target_indicator_row
            drop_above = self._drop_above
            self._target_indicator_row = -1
            self.viewport().update()

            if target_row < 0:
                target_row = self.rowCount() - 1
                drop_above = False

            dest_row = target_row if drop_above else target_row + 1
            if src_row < dest_row:
                dest_row -= 1

            if 0 <= dest_row < self.rowCount() and dest_row != src_row:
                self.row_dropped.emit(src_row, dest_row)
            event.acceptProposedAction()

    def paintEvent(self, event: QPaintEvent) -> None:
        """Disegna la linea blu di posizionamento durante il drag-and-drop (`paintEvent`).

        Args:
            event (QPaintEvent): Evento Qt paint.
        """
        super().paintEvent(event)
        if self._reorder_enabled and self._target_indicator_row >= 0 and self.rowCount() > 0:
            painter = QPainter(self.viewport())
            painter.setPen(QPen(QColor(2, 132, 199), 3))
            row_y = self.rowViewportPosition(self._target_indicator_row)
            row_h = self.rowHeight(self._target_indicator_row)
            indicator_y = row_y if self._drop_above else row_y + row_h
            table_w = self.viewport().width()
            painter.drawLine(0, indicator_y, table_w, indicator_y)
            painter.setBrush(QColor(2, 132, 199))
            painter.drawPolygon([
                QPoint(0, indicator_y - 4),
                QPoint(6, indicator_y),
                QPoint(0, indicator_y + 4),
            ])
            painter.drawPolygon([
                QPoint(table_w, indicator_y - 4),
                QPoint(table_w - 6, indicator_y),
                QPoint(table_w, indicator_y + 4),
            ])
            painter.end()


class BasicCrudWidget(QWidget):
    """Componente catalogo moderno stile gestionale Hospitality per tutte le liste di configurazione (`BasicCrudWidget`).

    Attributes:
        model_class: Classe modello catalogo gestita dal widget.
        headers: Intestazioni logiche ricevute dal chiamante.
        columns: Chiavi attributo/traduzione del catalogo.
        editable_columns: Colonne esposte nel dialogo CRUD.
        order_by_col: Colonna di ordinamento per il riordinamento visivo drag-and-drop.
        is_default_setter: Chiave impostazione per il predefinito individuale.
        is_group_default_setter: Chiave impostazione per il predefinito gruppi.
        custom_dialog_class: Eventuale dialogo personalizzato (es. `MeetingRoomDialog`).
        table (ReorderableTableWidget): Lista visuale moderna senza griglia DB né numeri riga.
        count_badge (QLabel): Pillola contatore elementi nella barra superiore.
        filter_input (QLineEdit): Campo di ricerca istantanea sugli elementi del catalogo.
        filter_status_lbl (QLabel): Contatore corrispondenze durante la ricerca.
        refresh_btn (QPushButton): Pulsante aggiornamento dati dal Server.
        add_btn (QPushButton): Pulsante primario creazione nuovo elemento.
        edit_btn (QPushButton): Pulsante modifica elemento selezionato.
        delete_btn (QPushButton): Pulsante eliminazione elemento selezionato.
    """

    def __init__(
        self,
        model_class,
        headers,
        columns,
        editable_columns=None,
        order_by_col=None,
        is_default_setter=None,
        is_group_default_setter=None,
        custom_dialog_class=None,
        title: str | None = None,
        subtitle: str | None = None,
        accent_color: str | None = None,
    ):
        """Inizializza il catalogo moderno senza griglia DB, con righe ricche, badge semantici e azioni inline (`__init__`).

        Args:
            model_class: Classe modello catalogo.
            headers: Intestazioni logiche (mantenute per compatibilità).
            columns: Chiavi attributo/traduzione.
            editable_columns: Campi esposti nel dialogo CRUD.
            order_by_col: Eventuale colonna di ordinamento manuale drag-and-drop.
            is_default_setter: Chiave impostazione per predefinito individuale.
            is_group_default_setter: Chiave impostazione per predefinito gruppi.
            custom_dialog_class: Eventuale classe dialogo personalizzata.
            title (str | None): Titolo opzionale della sezione.
            subtitle (str | None): Sottotitolo opzionale della sezione.
            accent_color (str | None): Colore barra d'accento sinistra.
        """
        super().__init__()
        self.model_class = model_class
        self.headers = headers
        self.columns = columns
        self.editable_columns = editable_columns or columns
        self.order_by_col = order_by_col
        self.is_default_setter = is_default_setter
        self.is_group_default_setter = is_group_default_setter
        self.custom_dialog_class = custom_dialog_class
        self._entity_key = catalog_entity_key(model_class)

        meta_key, default_title = _CATALOG_PRESENTATION.get(
            self._entity_key,
            ("", getattr(model_class, "__name__", "Catalogo")),
        )
        meta = SETTINGS_SECTION_META.get(meta_key)
        resolved_title = title or self.tr(default_title)
        resolved_subtitle = subtitle or (meta.subtitle if meta else "")
        resolved_accent = accent_color or (meta.accent_color if meta else "#0F766E")

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.count_badge = QLabel(self.tr("0 elementi"))
        apply_status_pill_style(self.count_badge, "info", compact=True)

        self.refresh_btn = QPushButton(self.tr("Aggiorna"))
        self.refresh_btn.setObjectName("settingsGhostBtn")
        self.refresh_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 14))
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(self.load_data)

        self.add_btn = QPushButton(self.tr("Aggiungi"))
        self.add_btn.setObjectName("settingsBlueBtn")
        self.add_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#FFFFFF", 14))
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.add_data)

        page_shell, body_layout, _title_lbl = build_settings_page_shell(
            resolved_title,
            resolved_subtitle,
            accent_color=resolved_accent,
            badge_widget=self.count_badge,
            actions=[self.refresh_btn, self.add_btn],
            scrollable=False,
        )
        root_layout.addWidget(page_shell)

        card = QFrame()
        card.setObjectName("settingsCard")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(10)

        # Barra superiore card: ricerca live + indicatore drag-and-drop discreto
        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(10)

        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText(self.tr("Cerca per nome, traduzione o codice..."))
        self.filter_input.setClearButtonEnabled(True)
        self.filter_input.setMinimumWidth(260)
        self.filter_input.setMaximumWidth(380)
        self.filter_input.setAccessibleName(self.tr("Cerca elementi del catalogo"))
        self.filter_input.textChanged.connect(self._apply_table_filter)
        filter_row.addWidget(self.filter_input)

        self.filter_status_lbl = QLabel("")
        self.filter_status_lbl.setStyleSheet("color: #0369A1; font-size: 11.5px; font-weight: 600;")
        self.filter_status_lbl.setVisible(False)
        filter_row.addWidget(self.filter_status_lbl)

        filter_row.addStretch(1)

        if self.order_by_col:
            self.drag_hint_lbl = QLabel(self.tr("⋮⋮ Trascina una riga per cambiare ordine"))
            apply_status_pill_style(self.drag_hint_lbl, "neutral", compact=True)
            filter_row.addWidget(self.drag_hint_lbl)

        card_layout.addLayout(filter_row)

        # Lista moderna senza griglia DB, senza header grigio e senza numeri riga
        self.table = ReorderableTableWidget()
        self.table.setObjectName("settingsCatalogList")
        self.table.setColumnCount(1)
        self.table.horizontalHeader().setVisible(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setDefaultSectionSize(58)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.doubleClicked.connect(self.edit_data)
        self.table.itemSelectionChanged.connect(self._update_selection_buttons)

        if self.order_by_col:
            self.table.set_reorder_enabled(True)
            self.table.row_dropped.connect(self.handle_row_dropped)

        card_layout.addWidget(self.table, 1)

        # Stato vuoto elegante (mostrato se il catalogo o il filtro non ha elementi)
        self.empty_state_lbl = QLabel(self.tr("Nessun elemento trovato."))
        self.empty_state_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state_lbl.setStyleSheet(
            "color: #64748B; font-size: 13px; padding: 36px 16px; "
            "background-color: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 8px;"
        )
        self.empty_state_lbl.setVisible(False)
        card_layout.addWidget(self.empty_state_lbl, 1)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("background-color: #E2E8F0; max-height: 1px; border: none;")
        card_layout.addWidget(divider)

        # Barra azioni contestuali per tastiera/selezione (affianca le azioni rapide inline)
        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(0, 2, 0, 0)
        btn_layout.setSpacing(8)

        self.edit_btn = QPushButton(self.tr("Modifica"))
        self.edit_btn.setObjectName("settingsSecondaryBtn")
        self.edit_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/edit.svg"), "#1E40AF", 14))
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.clicked.connect(self.edit_data)
        btn_layout.addWidget(self.edit_btn)

        self.set_default_btn = None
        if self.is_default_setter:
            label_ind = (
                self.tr("★ Predefinito (FIT)")
                if self.is_group_default_setter
                else self.tr("★ Imposta Predefinito")
            )
            self.set_default_btn = QPushButton(label_ind)
            self.set_default_btn.setObjectName("settingsGhostBtn")
            self.set_default_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.set_default_btn.clicked.connect(self.set_selected_as_default)
            btn_layout.addWidget(self.set_default_btn)

        self.set_group_default_btn = None
        if self.is_group_default_setter:
            self.set_group_default_btn = QPushButton(self.tr("Predefinito Gruppi"))
            self.set_group_default_btn.setObjectName("settingsGhostBtn")
            self.set_group_default_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.set_group_default_btn.clicked.connect(self.set_selected_as_group_default)
            btn_layout.addWidget(self.set_group_default_btn)

        self.move_up_btn = None
        self.move_down_btn = None
        if self.order_by_col:
            self.move_up_btn = QPushButton(self.tr("▲ Su"))
            self.move_up_btn.setObjectName("settingsGhostBtn")
            self.move_up_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.move_up_btn.setToolTip(self.tr("Sposta l'elemento selezionato più in alto"))
            self.move_up_btn.clicked.connect(self.move_up)

            self.move_down_btn = QPushButton(self.tr("▼ Giù"))
            self.move_down_btn.setObjectName("settingsGhostBtn")
            self.move_down_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.move_down_btn.setToolTip(self.tr("Sposta l'elemento selezionato più in basso"))
            self.move_down_btn.clicked.connect(self.move_down)

            btn_layout.addWidget(self.move_up_btn)
            btn_layout.addWidget(self.move_down_btn)

        btn_layout.addStretch(1)

        self.delete_btn = QPushButton(self.tr("Elimina"))
        self.delete_btn.setObjectName("settingsDangerBtn")
        self.delete_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#B91C1C", 14))
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self.delete_data)
        btn_layout.addWidget(self.delete_btn)

        card_layout.addLayout(btn_layout)
        body_layout.addWidget(card, 1)

        self.load_data()

    def _resolve_item_presentation(
        self,
        item: Any,
        settings: Any,
        ui_lang: str,
        current_default_id: Any,
        current_group_default_id: Any,
    ) -> tuple[str, str, Optional[str], list[tuple[str, str]], list[tuple[str, str]], str]:
        """Estrae titolo primario, sottotitolo, eventuale badge sinistro, pillole inline/destra e testo ricercabile (`_resolve_item_presentation`).

        Args:
            item (Any): Record catalogo da rappresentare.
            settings (Any): Impostazioni correnti per evidenziare i predefiniti.
            ui_lang (str): Codice lingua interfaccia attiva.
            current_default_id (Any): ID elemento predefinito individuale.
            current_group_default_id (Any): ID elemento predefinito gruppi.

        Returns:
            tuple[str, str, Optional[str], list[tuple[str, str]], list[tuple[str, str]], str]:
                `(title, subtitle, left_badge_text, inline_badges, right_pills, searchable_text)`.
        """
        ek = self._entity_key
        left_badge: Optional[str] = None
        inline_badges: list[tuple[str, str]] = []
        right_pills: list[tuple[str, str]] = []
        search_tokens: list[str] = []

        # Calcolo flag predefiniti FIT / Gruppi
        if self.is_default_setter == "document_endings":
            if getattr(item, "document_type", None) == "C":
                is_ind_def = bool(settings and item.id == settings.default_confirmation_ending_id)
                is_grp_def = bool(settings and item.id == settings.default_confirmation_ending_group_id)
            else:
                is_ind_def = bool(settings and item.id == settings.default_quote_ending_id)
                is_grp_def = bool(settings and item.id == settings.default_quote_ending_group_id)
        else:
            is_ind_def = bool(current_default_id and item.id == current_default_id)
            is_grp_def = bool(current_group_default_id and item.id == current_group_default_id)

        if is_ind_def and is_grp_def:
            inline_badges.append((self.tr("★ Predefinito FIT e Gruppi"), "teal"))
        elif is_ind_def:
            tag = self.tr("★ Predefinito FIT") if self.is_group_default_setter else self.tr("★ Predefinito")
            inline_badges.append((tag, "teal"))
        elif is_grp_def:
            inline_badges.append((self.tr("★ Predefinito Gruppi"), "info"))

        if ek == "languages":
            code = str(getattr(item, "code", "") or "").strip().upper()
            title = str(getattr(item, "name", "") or code)
            left_badge = code or "—"
            subtitle = self.tr("Codice ISO: {code}").format(code=code) if code else ""
            if bool(getattr(item, "is_default", False)):
                inline_badges.append((self.tr("★ Predefinita"), "teal"))
            if code == "IT":
                right_pills.append((self.tr("Lingua di sistema"), "neutral"))
            search_tokens.extend([code, title])
            return title, subtitle, left_badge, inline_badges, right_pills, " ".join(search_tokens)

        if ek == "template_sections":
            title_it = item.get_raw_localized("title", "IT") if is_translatable_item(item) else ""
            title_en = item.get_raw_localized("title", "EN") if is_translatable_item(item) else ""
            internal = str(getattr(item, "internal_name", "") or "")
            title = title_it or internal or self.tr("Sezione senza titolo")
            sub_parts: list[str] = []
            if internal and internal != title:
                sub_parts.append(self.tr("Chiave: {k}").format(k=internal))
            if title_en:
                sub_parts.append(f"EN · {title_en}")
            subtitle = "  ·  ".join(sub_parts)
            for flag_col, pill_txt, tone in (
                ("is_default_on", self.tr("Prev. FIT"), "info"),
                ("is_default_group", self.tr("Prev. Gruppi"), "purple"),
                ("is_default_confirmation", self.tr("Conf. FIT"), "success"),
                ("is_default_group_confirmation", self.tr("Conf. Gruppi"), "teal"),
            ):
                if bool(getattr(item, flag_col, False)):
                    right_pills.append((pill_txt, tone))
            if not right_pills:
                right_pills.append((self.tr("Opzionale"), "neutral"))
            search_tokens.extend([title, internal, title_en])
            return title, subtitle, left_badge, inline_badges, right_pills, " ".join(search_tokens)

        # Cataloghi traducibili standard (camere, sale meeting, trattamenti, tariffe, supplementi, pagamenti, chiusure, stati)
        name_it = item.get_raw_localized("name", "IT") if is_translatable_item(item) else str(getattr(item, "name", "") or "")
        name_en = item.get_raw_localized("name", "EN") if is_translatable_item(item) else ""
        title = name_it or (item.get_localized("name", ui_lang) if is_translatable_item(item) else "") or self.tr("Elemento")
        subtitle = f"EN · {name_en}" if name_en else ""
        search_tokens.extend([title, name_en])

        if ek == "room_types":
            clean_code = str(getattr(item, "pms_room_code", "") or "").strip().upper()
            if clean_code:
                right_pills.append((f"PMS · {clean_code}", "info"))
                search_tokens.append(clean_code)
            else:
                right_pills.append((self.tr("Abbinamento automatico"), "neutral"))
        elif ek == "meeting_rooms":
            pax = getattr(item, "max_occupancy", None)
            rate = getattr(item, "default_net_rate", None)
            if pax:
                right_pills.append((self.tr("Max {n} pax").format(n=int(pax)), "neutral"))
            if rate is not None:
                right_pills.append((_format_eur(rate), "teal"))
            search_tokens.extend([str(pax or ""), str(rate or "")])
        elif ek == "supplements":
            price = getattr(item, "default_price", 0.0)
            logic_raw = getattr(item, "pricing_logic", "")
            logic_key = logic_raw.name if hasattr(logic_raw, "name") else str(logic_raw or "")
            logic_lbl = _PRICING_LOGIC_LABELS_IT.get(logic_key, logic_key)
            send_pms = bool(getattr(item, "send_to_pms", False))
            right_pills.append((_format_eur(price), "navy"))
            if logic_lbl:
                right_pills.append((logic_lbl, "info"))
            right_pills.append(
                (self.tr("Invia al PMS"), "success") if send_pms else (self.tr("Solo documento"), "neutral")
            )
            search_tokens.extend([logic_key, logic_lbl, "pms" if send_pms else ""])
        elif ek == "document_endings":
            doc_t = str(getattr(item, "document_type", "Q") or "Q").strip().upper()
            if doc_t == "C":
                right_pills.append((self.tr("Conferma"), "success"))
                search_tokens.append("conferma")
            else:
                right_pills.append((self.tr("Preventivo"), "info"))
                search_tokens.append("preventivo")
        elif ek == "doc_statuses":
            if bool(getattr(item, "is_default_quote", False)):
                right_pills.append((self.tr("Default Preventivo"), "info"))
                search_tokens.append("default preventivo")
            if bool(getattr(item, "is_default_confirmation", False)):
                right_pills.append((self.tr("Default Conferma"), "success"))
                search_tokens.append("default conferma")
        else:
            # Anteprima breve descrizione / condizioni se presente per trattamenti, tariffe, pagamenti
            if is_translatable_item(item):
                for snippet_field in ("description", "conditions_text", "instructions_text"):
                    if snippet_field in item.TRANSLATABLE_FIELDS:
                        raw_snip = " ".join((item.get_localized(snippet_field, ui_lang) or "").split())
                        if raw_snip:
                            short = raw_snip[:76] + ("…" if len(raw_snip) > 76 else "")
                            subtitle = f"{subtitle}  ·  {short}" if subtitle else short
                            search_tokens.append(raw_snip[:120])
                            break

        return title, subtitle, left_badge, inline_badges, right_pills, " ".join(search_tokens)

    def _build_row_widget(
        self,
        item_id: Any,
        *,
        title: str,
        subtitle: str,
        left_badge: Optional[str],
        inline_badges: list[tuple[str, str]],
        right_pills: list[tuple[str, str]],
    ) -> QWidget:
        """Costruisce la riga grafica moderna Hospitality con gerarchia tipografica, pillole e azioni inline (`_build_row_widget`).

        Args:
            item_id (Any): ID dell'elemento per collegare i pulsanti inline.
            title (str): Titolo principale in grassetto.
            subtitle (str): Eventuale sottotitolo secondario (traduzione EN o breve descrizione).
            left_badge (Optional[str]): Eventuale badge codice sinistro (es. `'IT'`, `'EN'`).
            inline_badges (list[tuple[str, str]]): Pillole predefinito accanto al titolo.
            right_pills (list[tuple[str, str]]): Pillole metadati allineate a destra.

        Returns:
            QWidget: Widget riga pronto per `QTableWidget.setCellWidget`.
        """
        row_w = QWidget()
        row_w.setObjectName("settingsTransparentBox")
        row_lay = QHBoxLayout(row_w)
        row_lay.setContentsMargins(12, 8, 12, 8)
        row_lay.setSpacing(10)

        if self.order_by_col:
            grip = QLabel("⋮⋮")
            grip.setFixedWidth(18)
            grip.setAlignment(Qt.AlignmentFlag.AlignCenter)
            grip.setStyleSheet("color: #94A3B8; font-size: 14px; font-weight: 700; background-color: transparent;")
            grip.setToolTip(self.tr("Trascina per riordinare"))
            grip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            row_lay.addWidget(grip, 0, Qt.AlignmentFlag.AlignVCenter)

        if left_badge:
            code_lbl = QLabel(left_badge)
            code_lbl.setFixedSize(36, 30)
            code_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            code_lbl.setStyleSheet(
                "background-color: #0F2942; color: #FFFFFF; border-radius: 6px; "
                "font-size: 12px; font-weight: 700;"
            )
            code_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            row_lay.addWidget(code_lbl, 0, Qt.AlignmentFlag.AlignVCenter)

        # Blocco testo a 2 livelli (trasparente al mouse così clic/doppio-clic/drag vanno alla lista)
        text_box = QWidget()
        text_box.setObjectName("settingsTransparentBox")
        text_box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_lay = QVBoxLayout(text_box)
        text_lay.setContentsMargins(0, 0, 0, 0)
        text_lay.setSpacing(2)

        top_line = QHBoxLayout()
        top_line.setContentsMargins(0, 0, 0, 0)
        top_line.setSpacing(8)

        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(
            "color: #0F172A; font-size: 13px; font-weight: 700; background-color: transparent;"
        )
        title_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        top_line.addWidget(title_lbl)

        for b_txt, b_tone in inline_badges:
            top_line.addWidget(_make_pill(b_txt, b_tone), 0, Qt.AlignmentFlag.AlignVCenter)
        top_line.addStretch(1)
        text_lay.addLayout(top_line)

        if subtitle:
            sub_lbl = QLabel(subtitle)
            sub_lbl.setStyleSheet(
                "color: #64748B; font-size: 11.5px; font-weight: normal; background-color: transparent;"
            )
            sub_lbl.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            text_lay.addWidget(sub_lbl)

        row_lay.addWidget(text_box, 1, Qt.AlignmentFlag.AlignVCenter)

        # Pillole metadati a destra
        if right_pills:
            pills_box = QWidget()
            pills_box.setObjectName("settingsTransparentBox")
            pills_box.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
            pills_lay = QHBoxLayout(pills_box)
            pills_lay.setContentsMargins(0, 0, 4, 0)
            pills_lay.setSpacing(6)
            for p_txt, p_tone in right_pills:
                pills_lay.addWidget(_make_pill(p_txt, p_tone), 0, Qt.AlignmentFlag.AlignVCenter)
            row_lay.addWidget(pills_box, 0, Qt.AlignmentFlag.AlignVCenter)

        # Azioni rapide inline (1 clic senza cercare pulsanti in basso)
        act_edit = QPushButton(self.tr("Modifica"))
        act_edit.setObjectName("settingsRowActionBtn")
        act_edit.setIcon(tinted_svg_icon(resource_path("assets/icons/edit.svg"), "#1E40AF", 13))
        act_edit.setCursor(Qt.CursorShape.PointingHandCursor)
        act_edit.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        act_edit.clicked.connect(lambda _chk=False, iid=item_id: self._edit_by_item_id(iid))
        row_lay.addWidget(act_edit, 0, Qt.AlignmentFlag.AlignVCenter)

        act_del = QPushButton()
        act_del.setObjectName("settingsRowDangerBtn")
        act_del.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#B91C1C", 13))
        act_del.setToolTip(self.tr("Elimina elemento"))
        act_del.setAccessibleName(self.tr("Elimina {name}").format(name=title))
        act_del.setCursor(Qt.CursorShape.PointingHandCursor)
        act_del.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        act_del.clicked.connect(lambda _chk=False, iid=item_id: self._delete_by_item_id(iid))
        row_lay.addWidget(act_del, 0, Qt.AlignmentFlag.AlignVCenter)

        return row_w

    def _select_row_for_item_id(self, item_id: Any) -> int:
        """Seleziona nella lista la riga corrispondente a `item_id` (`_select_row_for_item_id`).

        Args:
            item_id (Any): Identificativo univoco dell'elemento da selezionare.

        Returns:
            int: Indice riga trovato, oppure `-1`.
        """
        for r in range(self.table.rowCount()):
            cell = self.table.item(r, 0)
            if cell is not None and cell.data(_ROLE_ITEM_ID) == item_id:
                self.table.selectRow(r)
                return r
        return -1

    def _edit_by_item_id(self, item_id: Any) -> None:
        """Seleziona la riga indicata e apre immediatamente il dialogo di modifica (`_edit_by_item_id`).

        Args:
            item_id (Any): Identificativo dell'elemento cliccato.
        """
        if self._select_row_for_item_id(item_id) >= 0:
            self.edit_data()

    def _delete_by_item_id(self, item_id: Any) -> None:
        """Seleziona la riga indicata e avvia la conferma eliminazione (`_delete_by_item_id`).

        Args:
            item_id (Any): Identificativo dell'elemento cliccato.
        """
        if self._select_row_for_item_id(item_id) >= 0:
            self.delete_data()

    def _apply_table_filter(self, query: str) -> None:
        """Filtra istantaneamente le righe della lista per nome, traduzione o metadati (`_apply_table_filter`).

        Args:
            query (str): Testo digitato nella barra di ricerca rapida.
        """
        q = (query or "").strip().lower()
        total = self.table.rowCount()
        visible = 0
        for row in range(total):
            cell = self.table.item(row, 0)
            haystack = ""
            if cell is not None:
                haystack = str(cell.data(_ROLE_SEARCH_TEXT) or cell.text() or "").lower()
            matched = (not q) or (q in haystack)
            self.table.setRowHidden(row, not matched)
            if matched:
                visible += 1

        if q:
            self.filter_status_lbl.setText(self.tr("{v} di {t} visibili").format(v=visible, t=total))
            self.filter_status_lbl.setVisible(True)
        else:
            self.filter_status_lbl.setVisible(False)

        show_empty = visible == 0
        self.table.setVisible(not show_empty)
        self.empty_state_lbl.setVisible(show_empty)
        if show_empty:
            self.empty_state_lbl.setText(
                self.tr("Nessun elemento corrisponde a \"{q}\".").format(q=query.strip())
                if q
                else self.tr("Nessun elemento configurato. Clicca '+ Aggiungi' in alto a destra per iniziare.")
            )

        if self.order_by_col:
            self.table.set_reorder_enabled(not bool(q))
        self._update_selection_buttons()

    def _update_selection_buttons(self) -> None:
        """Abilita/disabilita i pulsanti contestuali in base alla riga selezionata (`_update_selection_buttons`)."""
        selected = self.table.selectedItems()
        has_sel = bool(selected)
        sel_row = selected[0].row() if has_sel else -1
        if has_sel and self.table.isRowHidden(sel_row):
            has_sel = False
            sel_row = -1
        filtering = bool(self.filter_input.text().strip()) if hasattr(self, "filter_input") else False

        self.edit_btn.setEnabled(has_sel)
        self.delete_btn.setEnabled(has_sel)
        if self.set_default_btn is not None:
            self.set_default_btn.setEnabled(has_sel)
        if self.set_group_default_btn is not None:
            self.set_group_default_btn.setEnabled(has_sel)
        if self.move_up_btn is not None:
            self.move_up_btn.setEnabled(has_sel and not filtering and sel_row > 0)
        if self.move_down_btn is not None:
            self.move_down_btn.setEnabled(has_sel and not filtering and 0 <= sel_row < self.table.rowCount() - 1)

    def set_selected_as_default(self):
        """Imposta l'elemento selezionato come predefinito individuale sul Server (`set_selected_as_default`)."""
        selected = self.table.selectedItems()
        if not selected or not self.is_default_setter:
            return
        row = selected[0].row()
        item_id = self.table.item(row, 0).data(_ROLE_ITEM_ID)
        entity_key = catalog_entity_key(self.model_class)
        patch: dict = {}
        if self.is_default_setter == "document_endings":
            item = next((i for i in CatalogHttpCache.get_items(entity_key) if i.id == item_id), None)
            if item:
                field = (
                    "default_confirmation_ending_id"
                    if getattr(item, "document_type", "Q") == "C"
                    else "default_quote_ending_id"
                )
                patch[field] = item_id
        else:
            patch[self.is_default_setter] = item_id
        if patch:
            try:
                get_shared_api_client().core.update_system_settings(patch)
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile aggiornare il predefinito sul Server:\n{error}").format(error=str(exc)),
                )
                return
            CatalogHttpCache.invalidate()
        self.load_data()
        QMessageBox.information(
            self,
            self.tr("Predefinito Impostato"),
            self.tr("Elemento impostato come predefinito con successo."),
        )
        _notify_generator_refresh()

    def set_selected_as_group_default(self):
        """Imposta l'elemento selezionato come predefinito per i Gruppi sul Server (`set_selected_as_group_default`)."""
        selected = self.table.selectedItems()
        if not selected or not self.is_group_default_setter:
            return
        row = selected[0].row()
        item_id = self.table.item(row, 0).data(_ROLE_ITEM_ID)
        entity_key = catalog_entity_key(self.model_class)
        patch: dict = {}
        if self.is_group_default_setter == "document_endings":
            item = next((i for i in CatalogHttpCache.get_items(entity_key) if i.id == item_id), None)
            if item:
                field = (
                    "default_confirmation_ending_group_id"
                    if getattr(item, "document_type", "Q") == "C"
                    else "default_quote_ending_group_id"
                )
                patch[field] = item_id
        else:
            patch[self.is_group_default_setter] = item_id
        if patch:
            try:
                get_shared_api_client().core.update_system_settings(patch)
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile aggiornare il predefinito sul Server:\n{error}").format(error=str(exc)),
                )
                return
            CatalogHttpCache.invalidate()
        self.load_data()
        QMessageBox.information(
            self,
            self.tr("Predefinito Gruppi Impostato"),
            self.tr("Elemento impostato come predefinito per Gruppi con successo."),
        )
        _notify_generator_refresh()

    def load_data(self):
        """Carica gli elementi del catalogo dal Server tramite la cache HTTP (`load_data`)."""
        ui_lang = get_ui_lang_code()
        CatalogHttpCache.load_all(force_refresh=True)
        settings = CatalogHttpCache.get_system_settings()
        entity_key = catalog_entity_key(self.model_class)
        items = CatalogHttpCache.get_items(entity_key)
        if self.order_by_col:
            items = sorted(
                items,
                key=lambda x: ((getattr(x, self.order_by_col, 0) or 0), int(x.id or 0)),
            )
        current_default_id = (
            getattr(settings, self.is_default_setter, None)
            if (settings and self.is_default_setter and self.is_default_setter != "document_endings")
            else None
        )
        current_group_default_id = (
            getattr(settings, self.is_group_default_setter, None)
            if (settings and self.is_group_default_setter and self.is_group_default_setter != "document_endings")
            else None
        )
        self._populate_crud_table_rows(items, settings, ui_lang, current_default_id, current_group_default_id)

    def _populate_crud_table_rows(
        self,
        items: list,
        settings,
        ui_lang: str,
        current_default_id,
        current_group_default_id,
    ) -> None:
        """Popola la lista Hospitality con righe grafiche pulite e prive di ID numerici (`_populate_crud_table_rows`).

        Args:
            items (list): Record DTO da visualizzare nella lista.
            settings: Oggetto impostazioni per evidenziare i valori predefiniti.
            ui_lang (str): Codice lingua interfaccia attiva.
            current_default_id: ID elemento predefinito individuale.
            current_group_default_id: ID elemento predefinito gruppi.
        """
        self.table.clearContents()
        self.table.setRowCount(len(items))
        count = len(items)
        self.count_badge.setText(
            self.tr("1 elemento") if count == 1 else self.tr("{n} elementi").format(n=count)
        )
        apply_status_pill_style(self.count_badge, "info" if count else "neutral", compact=True)

        for row, item in enumerate(items):
            title, subtitle, left_badge, inline_badges, right_pills, search_txt = (
                self._resolve_item_presentation(
                    item, settings, ui_lang, current_default_id, current_group_default_id
                )
            )
            cell = QTableWidgetItem("")
            cell.setData(_ROLE_ITEM_ID, item.id)
            cell.setData(_ROLE_SEARCH_TEXT, search_txt)
            cell.setData(_ROLE_DISPLAY_TITLE, title)
            self.table.setItem(row, 0, cell)

            row_widget = self._build_row_widget(
                item.id,
                title=title,
                subtitle=subtitle,
                left_badge=left_badge,
                inline_badges=inline_badges,
                right_pills=right_pills,
            )
            self.table.setCellWidget(row, 0, row_widget)
            self.table.setRowHeight(row, 60 if subtitle else 50)

        self._apply_table_filter(self.filter_input.text() if hasattr(self, "filter_input") else "")

    def handle_row_dropped(self, src_row: int, dest_row: int) -> None:
        """Salva sul Server il nuovo ordine dopo un drag-and-drop tra righe (`handle_row_dropped`).

        Args:
            src_row (int): Indice riga di partenza.
            dest_row (int): Indice riga di destinazione.
        """
        if not self.order_by_col or src_row == dest_row:
            return
        total_rows = self.table.rowCount()
        if src_row < 0 or src_row >= total_rows or dest_row < 0 or dest_row >= total_rows:
            return

        ids = []
        for r in range(total_rows):
            cell = self.table.item(r, 0)
            if not cell:
                return
            ids.append(cell.data(_ROLE_ITEM_ID))

        if None in ids:
            return

        moved_id = ids.pop(src_row)
        ids.insert(dest_row, moved_id)

        try:
            get_shared_api_client().core.reorder_catalog_items(
                catalog_entity_key(self.model_class), [int(i) for i in ids]
            )
            CatalogHttpCache.invalidate()
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile riordinare gli elementi sul Server:\n{error}").format(error=str(exc)),
            )
            return

        self.load_data()
        self.table.selectRow(dest_row)
        _notify_generator_refresh()

    def move_up(self):
        """Sposta l'elemento selezionato di una posizione verso l'alto (`move_up`)."""
        selected = self.table.selectedItems()
        if not selected or not self.order_by_col:
            return
        row = selected[0].row()
        if row <= 0:
            return

        ids = [int(self.table.item(r, 0).data(_ROLE_ITEM_ID)) for r in range(self.table.rowCount())]
        ids[row - 1], ids[row] = ids[row], ids[row - 1]
        try:
            get_shared_api_client().core.reorder_catalog_items(catalog_entity_key(self.model_class), ids)
            CatalogHttpCache.invalidate()
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile aggiornare l'ordinamento sul Server:\n{error}").format(error=str(exc)),
            )
            return

        self.load_data()
        self.table.selectRow(row - 1)
        _notify_generator_refresh()

    def move_down(self):
        """Sposta l'elemento selezionato di una posizione verso il basso (`move_down`)."""
        selected = self.table.selectedItems()
        if not selected or not self.order_by_col:
            return
        row = selected[0].row()
        if row >= self.table.rowCount() - 1:
            return

        ids = [int(self.table.item(r, 0).data(_ROLE_ITEM_ID)) for r in range(self.table.rowCount())]
        ids[row], ids[row + 1] = ids[row + 1], ids[row]
        try:
            get_shared_api_client().core.reorder_catalog_items(catalog_entity_key(self.model_class), ids)
            CatalogHttpCache.invalidate()
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile aggiornare l'ordinamento sul Server:\n{error}").format(error=str(exc)),
            )
            return

        self.load_data()
        self.table.selectRow(row + 1)
        _notify_generator_refresh()

    def add_data(self):
        """Apre il dialogo di creazione per aggiungere un nuovo elemento al catalogo (`add_data`)."""
        if self.custom_dialog_class:
            dlg = self.custom_dialog_class(self.model_class, self.editable_columns, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.load_data()
                _notify_generator_refresh()
            return

        dlg = CrudDialog(self.model_class, self.editable_columns, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            entity_key = catalog_entity_key(self.model_class)
            sdk = get_shared_api_client()
            try:
                if is_supported_language_model(self.model_class):
                    existing = CatalogHttpCache.get_languages()
                    sort_val = int(data.get("sort_order") or len(existing))
                    sdk.core.upsert_language(
                        code=(data.get("code") or "").strip().upper(),
                        name=str(data.get("name") or "").strip(),
                        sort_order=sort_val,
                        is_default=bool(data.get("is_default") or not existing),
                    )
                else:
                    if self.order_by_col and (
                        self.order_by_col not in data or data[self.order_by_col] == 0
                    ):
                        data[self.order_by_col] = len(CatalogHttpCache.get_items(entity_key))
                    sdk.core.create_catalog_item(entity_key, _json_safe_crud_payload(data))
                CatalogHttpCache.invalidate()
                self.load_data()
                _notify_generator_refresh()
            except Exception as e:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile salvare l'elemento sul Server:\n{error}").format(error=str(e)),
                )

    def edit_data(self):
        """Apre il dialogo di modifica per l'elemento attualmente selezionato (`edit_data`)."""
        selected = self.table.selectedItems()
        if not selected:
            return

        row = selected[0].row()
        item_id = self.table.item(row, 0).data(_ROLE_ITEM_ID)

        if self.custom_dialog_class:
            dlg = self.custom_dialog_class(self.model_class, self.editable_columns, item_id=item_id, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.load_data()
                _notify_generator_refresh()
            return

        entity_key = catalog_entity_key(self.model_class)
        obj = next((i for i in CatalogHttpCache.get_items(entity_key) if i.id == item_id), None)
        if not obj:
            return
        dlg = CrudDialog(self.model_class, self.editable_columns, item=obj, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            if self.order_by_col and self.order_by_col not in data:
                data[self.order_by_col] = getattr(obj, self.order_by_col, 0) or 0
            sdk = get_shared_api_client()
            try:
                if is_supported_language_model(self.model_class):
                    sdk.core.upsert_language(
                        code=(data.get("code") or obj.code or "").strip().upper(),
                        name=str(data.get("name") or obj.name or "").strip(),
                        sort_order=int(data.get("sort_order", obj.sort_order or 0)),
                        is_default=bool(data.get("is_default", obj.is_default)),
                        previous_code=(obj.code or "").strip().upper() or None,
                    )
                else:
                    sdk.core.update_catalog_item(
                        entity_key,
                        int(item_id),
                        _json_safe_crud_payload(data),
                    )
                CatalogHttpCache.invalidate()
                self.load_data()
                _notify_generator_refresh()
            except Exception as e:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile aggiornare l'elemento sul Server:\n{error}").format(error=str(e)),
                )

    def delete_data(self):
        """Elimina previa conferma l'elemento selezionato dal catalogo (`delete_data`)."""
        selected = self.table.selectedItems()
        if not selected:
            return

        row = selected[0].row()
        item_id = self.table.item(row, 0).data(_ROLE_ITEM_ID)

        reply = QMessageBox.question(
            self,
            self.tr("Conferma Eliminazione"),
            self.tr("Sei sicuro di voler eliminare definitivamente l'elemento selezionato?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            entity_key = catalog_entity_key(self.model_class)
            all_items = CatalogHttpCache.get_items(entity_key)
            obj = next((i for i in all_items if i.id == item_id), None)
            if not obj:
                return
            if is_supported_language_model(self.model_class):
                if len(all_items) <= 1:
                    QMessageBox.warning(
                        self,
                        self.tr("Operazione non consentita"),
                        self.tr("Impossibile eliminare l'ultima lingua configurata nel sistema."),
                    )
                    return
                if (obj.code or "").strip().upper() == "IT":
                    QMessageBox.warning(
                        self,
                        self.tr("Operazione non consentita"),
                        self.tr(
                            "La lingua di sistema 'IT' (Italiano) è la lingua base di riferimento e non può essere eliminata."
                        ),
                    )
                    return
                if obj.is_default:
                    QMessageBox.warning(
                        self,
                        self.tr("Operazione non consentita"),
                        self.tr(
                            "Impossibile eliminare la lingua predefinita.\n"
                            "Imposta prima un'altra lingua come predefinita."
                        ),
                    )
                    return
            elif entity_key == "template_sections" and obj.internal_name in ("Scadenza Offerta", "Tassa Soggiorno"):
                QMessageBox.warning(
                    self,
                    self.tr("Sezione di sistema protetta"),
                    self.tr(
                        "'{name}' è una sezione di sistema protetta e non può essere eliminata."
                    ).format(name=obj.internal_name),
                )
                return

            sdk = get_shared_api_client()
            try:
                if is_supported_language_model(self.model_class):
                    sdk.core.delete_language(obj.code)
                else:
                    sdk.core.delete_catalog_item(entity_key, int(item_id))
                CatalogHttpCache.invalidate()
                self.load_data()
                _notify_generator_refresh()
            except Exception as e:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile eliminare l'elemento dal Server:\n{error}").format(error=str(e)),
                )
