"""Modulo `ui/settings/basic_crud_widget.py` dedicato a basic catalogo CRUD widget grafico (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from PyQt6.QtCore import Qt, QPoint, QMimeData, pyqtSignal
from PyQt6.QtGui import (
    QIcon,
    QDrag,
    QPixmap,
    QPainter,
    QColor,
    QPen,
    QMouseEvent,
    QPaintEvent,
    QDragEnterEvent,
    QDragMoveEvent,
    QDragLeaveEvent,
    QDropEvent,
)
from PyQt6.QtWidgets import (
    QApplication,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QHeaderView,
    QMessageBox,
    QDialog,
    QAbstractItemView,
)
from enum import Enum

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import is_http_thin_client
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


def _json_safe_crud_payload(data: dict) -> dict:
    """Converte eventuali valori Enum nel payload CRUD in stringhe JSON-compatibili (`_json_safe_crud_payload`).

    Args:
        data (dict): Dizionario estratto dal dialog CRUD.

    Returns:
        dict: Dizionario pronto per chiamata HTTP verso `/api/v1/catalogs/*`.
    """
    return {k: (v.value if isinstance(v, Enum) else v) for k, v in data.items()}


def get_session():
    """Restituisce una sessione SQLAlchemy locale per la modalità stand-alone/Server (`get_session`).

    Returns:
        Any: Sessione database SQLAlchemy aperta tramite `core.db.engine.get_session`.
    """
    from core.db.engine import get_session as _real_get_session

    return _real_get_session()


class ReorderableTableWidget(QTableWidget):
    """Componente grafico PyQt6 `ReorderableTableWidget` dedicato a reorderable tabella widget grafico (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        row_dropped: Parametro relativo a riga dropped (`row_dropped`).
        _reorder_enabled (bool): Parametro relativo a reorder abilitato (`_reorder_enabled`).
        _drag_start_pos: Parametro relativo a drag avvio posizione (`_drag_start_pos`).
        _drag_start_row (int): Parametro relativo a drag avvio riga (`_drag_start_row`).
        _target_indicator_row (int): Parametro relativo a destinazione / target indicator riga (`_target_indicator_row`).
        _drop_above (bool): Parametro relativo a drop above (`_drop_above`).
    """

    row_dropped = pyqtSignal(int, int)  # (src_row, dest_row)

    def __init__(self, parent=None):
        """Inizializza una nuova istanza di `ReorderableTableWidget` configurando lo stato interno e le dipendenze.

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
        """Imposta e aggiorna reorder abilitato (`set_reorder_enabled`) di `ReorderableTableWidget`.

        Args:
            enabled (bool): Parametro relativo a abilitato (`enabled`).
        """
        self._reorder_enabled = enabled
        if enabled:
            self.verticalHeader().setCursor(Qt.CursorShape.OpenHandCursor)
        else:
            self.verticalHeader().setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse pressione tasto evento (`mousePressEvent`) di `ReorderableTableWidget`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if self._reorder_enabled and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start_pos = event.pos()
            self._drag_start_row = self.rowAt(event.pos().y())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse rilascio evento (`mouseReleaseEvent`) di `ReorderableTableWidget`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._drag_start_pos = None
        self._drag_start_row = -1
        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Esegue l'operazione di mouse spostamento evento (`mouseMoveEvent`) di `ReorderableTableWidget`.

        Args:
            event (QMouseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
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

                row_h = max(24, self.rowHeight(self._drag_start_row))
                table_w = max(100, self.viewport().width())
                pixmap = QPixmap(table_w, row_h)
                pixmap.fill(QColor(241, 245, 249))
                painter = QPainter(pixmap)
                painter.setPen(QPen(QColor(59, 130, 246), 1))
                painter.drawRect(0, 0, table_w - 1, row_h - 1)

                txt = ""
                for c in range(self.columnCount()):
                    it = self.item(self._drag_start_row, c)
                    if it and it.text() and not it.text().isdigit():
                        txt = it.text()
                        break
                if not txt:
                    it0 = self.item(self._drag_start_row, 0)
                    txt = it0.text() if it0 else f"Riga {self._drag_start_row + 1}"

                painter.setPen(QColor(15, 23, 42))
                painter.drawText(16, row_h // 2 + 5, f"⠿ {txt[:40]}")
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
        """Esegue l'operazione di drag tasto Invio evento (`dragEnterEvent`) di `ReorderableTableWidget`.

        Args:
            event (QDragEnterEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if self._reorder_enabled and event.mimeData().hasFormat("application/x-paolosoft-table-row"):
            event.acceptProposedAction()

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        """Esegue l'operazione di drag spostamento evento (`dragMoveEvent`) di `ReorderableTableWidget`.

        Args:
            event (QDragMoveEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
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
        """Esegue l'operazione di drag leave evento (`dragLeaveEvent`) di `ReorderableTableWidget`.

        Args:
            event (QDragLeaveEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._target_indicator_row = -1
        self.viewport().update()

    def dropEvent(self, event: QDropEvent) -> None:
        """Esegue l'operazione di drop evento (`dropEvent`) di `ReorderableTableWidget`.

        Args:
            event (QDropEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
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
        """Esegue l'operazione di paint evento (`paintEvent`) di `ReorderableTableWidget`.

        Args:
            event (QPaintEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        super().paintEvent(event)
        if self._reorder_enabled and self._target_indicator_row >= 0 and self.rowCount() > 0:
            painter = QPainter(self.viewport())
            painter.setPen(QPen(QColor(37, 99, 235), 3))
            row_y = self.rowViewportPosition(self._target_indicator_row)
            row_h = self.rowHeight(self._target_indicator_row)
            indicator_y = row_y if self._drop_above else row_y + row_h
            table_w = self.viewport().width()
            painter.drawLine(0, indicator_y, table_w, indicator_y)
            painter.setBrush(QColor(37, 99, 235))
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
    """Componente grafico PyQt6 `BasicCrudWidget` dedicato a basic catalogo CRUD widget grafico (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        model_class: Parametro relativo a modello classe (`model_class`).
        headers: Parametro relativo a intestazioni (`headers`).
        columns: Parametro relativo a colonne (`columns`).
        editable_columns: Parametro relativo a modificabile colonne (`editable_columns`).
        order_by_col: Parametro relativo a ordine per colonna (`order_by_col`).
        is_default_setter: Flag booleano di controllo per verifica predefinito setter (`is_default_setter`).
        is_group_default_setter: Flag booleano di controllo per verifica gruppo predefinito setter (`is_group_default_setter`).
        custom_dialog_class: Parametro relativo a personalizzato finestra di dialogo classe (`custom_dialog_class`).
        table: Parametro relativo a tabella (`table`).
        refresh_btn: Parametro relativo a aggiornamento pulsante (`refresh_btn`).
        add_btn: Parametro relativo a aggiunta pulsante (`add_btn`).
        edit_btn: Parametro relativo a campo di modifica pulsante (`edit_btn`).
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
    ):
        """Inizializza una nuova istanza di `BasicCrudWidget` configurando lo stato interno e le dipendenze.

        Args:
            model_class: Parametro relativo a modello classe (`model_class`).
            headers: Parametro relativo a intestazioni (`headers`).
            columns: Parametro relativo a colonne (`columns`).
            editable_columns: Parametro relativo a modificabile colonne (`editable_columns`).
            order_by_col: Parametro relativo a ordine per colonna (`order_by_col`).
            is_default_setter: Flag booleano di controllo per verifica predefinito setter (`is_default_setter`).
            is_group_default_setter: Flag booleano di controllo per verifica gruppo predefinito setter (`is_group_default_setter`).
            custom_dialog_class: Parametro relativo a personalizzato finestra di dialogo classe (`custom_dialog_class`).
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

        layout = QVBoxLayout()

        self.table = ReorderableTableWidget()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.doubleClicked.connect(self.edit_data)

        if self.order_by_col:
            self.table.set_reorder_enabled(True)
            self.table.row_dropped.connect(self.handle_row_dropped)
            self.drag_hint_lbl = QLabel(self.tr("💡 Trascina le righe con il mouse (Drag & Drop) per riordinare la priorità."))
            self.drag_hint_lbl.setStyleSheet("font-size: 11px; color: #64748B; font-style: italic; margin-bottom: 2px;")
            layout.addWidget(self.drag_hint_lbl)

        layout.addWidget(self.table)

        btn_layout = QHBoxLayout()
        self.refresh_btn = QPushButton(self.tr("Refresh"))
        self.refresh_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
        self.add_btn = QPushButton(self.tr("Add New"))
        self.add_btn.setIcon(QIcon(resource_path("assets/icons/add.svg")))
        self.edit_btn = QPushButton(self.tr("Edit Selected"))
        self.edit_btn.setIcon(QIcon(resource_path("assets/icons/edit.svg")))
        self.delete_btn = QPushButton(self.tr("Delete Selected"))
        self.delete_btn.setIcon(QIcon(resource_path("assets/icons/trash.svg")))

        self.refresh_btn.clicked.connect(self.load_data)
        self.add_btn.clicked.connect(self.add_data)
        self.edit_btn.clicked.connect(self.edit_data)
        self.delete_btn.clicked.connect(self.delete_data)

        btn_layout.addWidget(self.refresh_btn)
        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.edit_btn)
        btn_layout.addWidget(self.delete_btn)

        if self.is_default_setter:
            label_ind = (
                self.tr("⭐ Predefinito (Individuale)")
                if self.is_group_default_setter
                else self.tr("⭐ Imposta come Predefinito")
            )
            self.set_default_btn = QPushButton(label_ind)
            self.set_default_btn.clicked.connect(self.set_selected_as_default)
            btn_layout.addWidget(self.set_default_btn)

        if self.is_group_default_setter:
            self.set_group_default_btn = QPushButton(self.tr("👥 Predefinito (Gruppi)"))
            self.set_group_default_btn.clicked.connect(self.set_selected_as_group_default)
            btn_layout.addWidget(self.set_group_default_btn)

        if self.order_by_col:
            self.move_up_btn = QPushButton(self.tr("▲ Sposta Su"))
            self.move_down_btn = QPushButton(self.tr("▼ Sposta Giù"))
            self.move_up_btn.clicked.connect(self.move_up)
            self.move_down_btn.clicked.connect(self.move_down)
            btn_layout.addWidget(self.move_up_btn)
            btn_layout.addWidget(self.move_down_btn)

        layout.addLayout(btn_layout)

        self.setLayout(layout)
        self.load_data()

    def set_selected_as_default(self):
        """Imposta e aggiorna selezionato as predefinito (`set_selected_as_default`) di `BasicCrudWidget`."""
        selected = self.table.selectedItems()
        if not selected or not self.is_default_setter:
            return
        row = selected[0].row()
        item_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if is_http_thin_client():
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
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sdk.core.update_system_settings(patch)
                except Exception as exc:
                    QMessageBox.critical(
                        self,
                        self.tr("Errore Server"),
                        self.tr("Impossibile aggiornare il predefinito sul Server:\n{error}").format(error=str(exc)),
                    )
                    return
                finally:
                    sdk.close()
                CatalogHttpCache.invalidate()
        else:
            from core.db.models import SystemSettings

            session = get_session()
            try:
                settings = session.query(SystemSettings).first()
                if not settings:
                    settings = SystemSettings()
                    session.add(settings)
                if self.is_default_setter == "document_endings":
                    item = session.get(self.model_class, item_id)
                    if item:
                        if getattr(item, "document_type", "Q") == "C":
                            settings.default_confirmation_ending_id = item_id
                        else:
                            settings.default_quote_ending_id = item_id
                else:
                    setattr(settings, self.is_default_setter, item_id)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()
        self.load_data()
        QMessageBox.information(
            self,
            self.tr("Predefinito Impostato"),
            self.tr("Elemento impostato come predefinito con successo."),
        )
        _notify_generator_refresh()

    def set_selected_as_group_default(self):
        """Imposta e aggiorna selezionato as gruppo predefinito (`set_selected_as_group_default`) di `BasicCrudWidget`.
        """
        selected = self.table.selectedItems()
        if not selected or not self.is_group_default_setter:
            return
        row = selected[0].row()
        item_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if is_http_thin_client():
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
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sdk.core.update_system_settings(patch)
                except Exception as exc:
                    QMessageBox.critical(
                        self,
                        self.tr("Errore Server"),
                        self.tr("Impossibile aggiornare il predefinito sul Server:\n{error}").format(error=str(exc)),
                    )
                    return
                finally:
                    sdk.close()
                CatalogHttpCache.invalidate()
        else:
            from core.db.models import SystemSettings

            session = get_session()
            try:
                settings = session.query(SystemSettings).first()
                if not settings:
                    settings = SystemSettings()
                    session.add(settings)
                if self.is_group_default_setter == "document_endings":
                    item = session.get(self.model_class, item_id)
                    if item:
                        if getattr(item, "document_type", "Q") == "C":
                            settings.default_confirmation_ending_group_id = item_id
                        else:
                            settings.default_quote_ending_group_id = item_id
                else:
                    setattr(settings, self.is_group_default_setter, item_id)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()
        self.load_data()
        QMessageBox.information(
            self,
            self.tr("Predefinito Gruppi Impostato"),
            self.tr("Elemento impostato come predefinito per Gruppi con successo."),
        )
        _notify_generator_refresh()

    def load_data(self):
        """Carica e inizializza dati (`load_data`) di `BasicCrudWidget`."""
        ui_lang = get_ui_lang_code()
        if is_http_thin_client():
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
            return

        from core.db.models import SystemSettings

        session = get_session()
        try:
            settings = session.query(SystemSettings).first()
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

            query = session.query(self.model_class)
            if self.order_by_col:
                query = query.order_by(
                    getattr(self.model_class, self.order_by_col).asc(),
                    self.model_class.id.asc(),
                )
            items = query.all()
            self._populate_crud_table_rows(items, settings, ui_lang, current_default_id, current_group_default_id)
        finally:
            session.close()

    def _populate_crud_table_rows(
        self,
        items: list,
        settings,
        ui_lang: str,
        current_default_id,
        current_group_default_id,
    ) -> None:
        """Popola la tabella CRUD con le righe caricate (`_populate_crud_table_rows`).

        Args:
            items (list): Record ORM o DTO da mostrare nella tabella.
            settings: Oggetto impostazioni per evidenziare i valori predefiniti.
            ui_lang (str): Codice lingua interfaccia utente attiva.
            current_default_id: ID elemento predefinito individuale.
            current_group_default_id: ID elemento predefinito gruppi.
        """
        self.table.setRowCount(len(items))

        for row, item in enumerate(items):
            for col_idx, col_name in enumerate(self.columns):
                if ":" in col_name and is_translatable_item(item):
                    field_name, lang_code = col_name.split(":", 1)
                    val = item.get_raw_localized(field_name, lang_code)
                elif is_translatable_item(item) and col_name in item.TRANSLATABLE_FIELDS:
                    val = item.get_localized(col_name, ui_lang)
                else:
                    val = getattr(item, col_name)

                if hasattr(val, "name"):
                    display_val = val.name
                elif isinstance(val, bool):
                    display_val = "Yes" if val else "No"
                elif col_name == "pms_room_code":
                    clean_code = str(val or "").strip().upper()
                    display_val = clean_code if clean_code else self.tr("Automatico")
                else:
                    display_val = str(val) if val is not None else ""

                if col_name in ("name", "name:IT"):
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
                        display_val = f"⭐👥 {display_val} (Predefinito Ind. & Gruppi)"
                    elif is_ind_def:
                        tag = " (Predefinito Individuale)" if self.is_group_default_setter else " (Predefinito)"
                        display_val = f"⭐ {display_val}{tag}"
                    elif is_grp_def:
                        display_val = f"👥 {display_val} (Predefinito Gruppi)"

                cell = QTableWidgetItem(display_val)
                if col_idx == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, item.id)
                self.table.setItem(row, col_idx, cell)

    def handle_row_dropped(self, src_row: int, dest_row: int) -> None:
        """Gestisce l'evento o il callback relativo a riga dropped (`handle_row_dropped`) di `BasicCrudWidget`.

        Args:
            src_row (int): Parametro relativo a sorgente riga (`src_row`).
            dest_row (int): Parametro relativo a dest riga (`dest_row`).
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
            ids.append(cell.data(Qt.ItemDataRole.UserRole))

        if None in ids:
            return

        moved_id = ids.pop(src_row)
        ids.insert(dest_row, moved_id)

        if is_http_thin_client():
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.reorder_catalog_items(catalog_entity_key(self.model_class), [int(i) for i in ids])
                CatalogHttpCache.invalidate()
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile riordinare gli elementi sul Server:\n{error}").format(error=str(exc)),
                )
                return
            finally:
                sdk.close()
        else:
            session = get_session()
            try:
                for new_order, item_id in enumerate(ids):
                    obj = session.get(self.model_class, item_id)
                    if obj:
                        setattr(obj, self.order_by_col, new_order)
                session.commit()
            except Exception:
                session.rollback()
            finally:
                session.close()

        self.load_data()
        self.table.selectRow(dest_row)
        _notify_generator_refresh()

    def move_up(self):
        """Esegue l'operazione di spostamento su (`move_up`) di `BasicCrudWidget`."""
        selected = self.table.selectedItems()
        if not selected or not self.order_by_col:
            return
        row = selected[0].row()
        if row <= 0:
            return

        current_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        above_id = self.table.item(row - 1, 0).data(Qt.ItemDataRole.UserRole)

        if is_http_thin_client():
            ids = [
                int(self.table.item(r, 0).data(Qt.ItemDataRole.UserRole))
                for r in range(self.table.rowCount())
            ]
            ids[row - 1], ids[row] = ids[row], ids[row - 1]
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.reorder_catalog_items(catalog_entity_key(self.model_class), ids)
                CatalogHttpCache.invalidate()
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile aggiornare l'ordinamento sul Server:\n{error}").format(error=str(exc)),
                )
                return
            finally:
                sdk.close()
        else:
            session = get_session()
            try:
                item_curr = session.get(self.model_class, current_id)
                item_above = session.get(self.model_class, above_id)
                if item_curr and item_above:
                    curr_order = getattr(item_curr, self.order_by_col, 0) or 0
                    above_order = getattr(item_above, self.order_by_col, 0) or 0
                    if curr_order == above_order:
                        curr_order = row
                        above_order = row - 1
                    setattr(item_curr, self.order_by_col, above_order)
                    setattr(item_above, self.order_by_col, curr_order)
                    session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

        self.load_data()
        self.table.selectRow(row - 1)
        _notify_generator_refresh()

    def move_down(self):
        """Esegue l'operazione di spostamento giù (`move_down`) di `BasicCrudWidget`."""
        selected = self.table.selectedItems()
        if not selected or not self.order_by_col:
            return
        row = selected[0].row()
        if row >= self.table.rowCount() - 1:
            return

        current_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        below_id = self.table.item(row + 1, 0).data(Qt.ItemDataRole.UserRole)

        if is_http_thin_client():
            ids = [
                int(self.table.item(r, 0).data(Qt.ItemDataRole.UserRole))
                for r in range(self.table.rowCount())
            ]
            ids[row], ids[row + 1] = ids[row + 1], ids[row]
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.reorder_catalog_items(catalog_entity_key(self.model_class), ids)
                CatalogHttpCache.invalidate()
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile aggiornare l'ordinamento sul Server:\n{error}").format(error=str(exc)),
                )
                return
            finally:
                sdk.close()
        else:
            session = get_session()
            try:
                item_curr = session.get(self.model_class, current_id)
                item_below = session.get(self.model_class, below_id)
                if item_curr and item_below:
                    curr_order = getattr(item_curr, self.order_by_col, 0) or 0
                    below_order = getattr(item_below, self.order_by_col, 0) or 0
                    if curr_order == below_order:
                        curr_order = row
                        below_order = row + 1
                    setattr(item_curr, self.order_by_col, below_order)
                    setattr(item_below, self.order_by_col, curr_order)
                    session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

        self.load_data()
        self.table.selectRow(row + 1)
        _notify_generator_refresh()

    def add_data(self):
        """Esegue l'operazione di aggiunta dati (`add_data`) di `BasicCrudWidget`."""
        if self.custom_dialog_class:
            dlg = self.custom_dialog_class(self.model_class, self.editable_columns, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.load_data()
                _notify_generator_refresh()
            return

        dlg = CrudDialog(self.model_class, self.editable_columns, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            if is_http_thin_client():
                entity_key = catalog_entity_key(self.model_class)
                sdk = PaoloSoftApiClient.from_active_config()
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
                finally:
                    sdk.close()
                return

            from core.db.models import SupportedLanguage

            session = get_session()
            try:
                if self.order_by_col and (self.order_by_col not in data or data[self.order_by_col] == 0):
                    max_order = session.query(self.model_class).count()
                    data[self.order_by_col] = max_order
                hook = SettingsPageRegistry.get_crud_hook(self.model_class)
                if is_supported_language_model(self.model_class):
                    data["code"] = (data.get("code") or "").strip().upper()
                    existing_count = session.query(SupportedLanguage).count()
                    if data.get("is_default") or existing_count == 0:
                        session.query(SupportedLanguage).update({SupportedLanguage.is_default: False})
                        data["is_default"] = True
                elif hook and hook.before_add is not None:
                    hook.before_add(session, data)
                new_item = self.model_class(**data)
                session.add(new_item)
                session.commit()
                self.load_data()
                _notify_generator_refresh()
            except Exception as e:
                session.rollback()
                QMessageBox.critical(
                    self,
                    self.tr("Database Error"),
                    self.tr("Failed to save item:\n{error}").format(error=str(e)),
                )
            finally:
                session.close()

    def edit_data(self):
        """Esegue l'operazione di campo di modifica dati (`edit_data`) di `BasicCrudWidget`."""
        selected = self.table.selectedItems()
        if not selected:
            return

        row = selected[0].row()
        item_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)

        if self.custom_dialog_class:
            dlg = self.custom_dialog_class(self.model_class, self.editable_columns, item_id=item_id, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                self.load_data()
                _notify_generator_refresh()
            return

        if is_http_thin_client():
            entity_key = catalog_entity_key(self.model_class)
            obj = next((i for i in CatalogHttpCache.get_items(entity_key) if i.id == item_id), None)
            if not obj:
                return
            dlg = CrudDialog(self.model_class, self.editable_columns, item=obj, parent=self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                data = dlg.get_data()
                sdk = PaoloSoftApiClient.from_active_config()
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
                finally:
                    sdk.close()
            return

        from core.db.base import TranslatableMixin
        from core.db.models import SupportedLanguage

        session = get_session()
        try:
            obj = session.get(self.model_class, item_id)
            if not obj:
                return
            session.expunge(obj)
        finally:
            session.close()

        dlg = CrudDialog(self.model_class, self.editable_columns, item=obj, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            write_session = get_session()
            try:
                target_obj = write_session.get(self.model_class, item_id)
                if not target_obj:
                    return
                hook = SettingsPageRegistry.get_crud_hook(self.model_class)
                if is_supported_language_model(self.model_class):
                    if "code" in data:
                        data["code"] = (data["code"] or "").strip().upper()
                    if data.get("is_default"):
                        write_session.query(SupportedLanguage).filter(
                            SupportedLanguage.id != target_obj.id
                        ).update({SupportedLanguage.is_default: False})
                elif hook and hook.before_edit is not None:
                    hook.before_edit(write_session, target_obj, data)
                if "translations" in data and isinstance(target_obj, TranslatableMixin):
                    target_obj.set_translations(data.pop("translations"))
                for k, v in data.items():
                    setattr(target_obj, k, v)
                write_session.commit()
                self.load_data()
                _notify_generator_refresh()
            except Exception as e:
                write_session.rollback()
                QMessageBox.critical(
                    self,
                    self.tr("Database Error"),
                    self.tr("Failed to update item:\n{error}").format(error=str(e)),
                )
            finally:
                write_session.close()

    def delete_data(self):
        """Rimuove o azzera dati (`delete_data`) di `BasicCrudWidget`."""
        selected = self.table.selectedItems()
        if not selected:
            return

        row = selected[0].row()
        item_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)

        reply = QMessageBox.question(
            self,
            self.tr("Confirm Delete"),
            self.tr("Are you sure you want to delete this item?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )

        if reply == QMessageBox.StandardButton.Yes:
            if is_http_thin_client():
                entity_key = catalog_entity_key(self.model_class)
                all_items = CatalogHttpCache.get_items(entity_key)
                obj = next((i for i in all_items if i.id == item_id), None)
                if not obj:
                    return
                if is_supported_language_model(self.model_class):
                    if len(all_items) <= 1:
                        QMessageBox.warning(
                            self,
                            self.tr("Cannot Delete"),
                            self.tr("Impossibile eliminare l'ultima lingua configurata nel sistema."),
                        )
                        return
                    if (obj.code or "").strip().upper() == "IT":
                        QMessageBox.warning(
                            self,
                            self.tr("Cannot Delete"),
                            self.tr(
                                "La lingua di sistema 'IT' (Italiano) è la lingua base di riferimento e non può essere eliminata."
                            ),
                        )
                        return
                    if obj.is_default:
                        QMessageBox.warning(
                            self,
                            self.tr("Cannot Delete"),
                            self.tr(
                                "Impossibile eliminare la lingua predefinita.\n"
                                "Imposta prima un'altra lingua come predefinita."
                            ),
                        )
                        return
                elif entity_key == "template_sections" and obj.internal_name in ("Scadenza Offerta", "Tassa Soggiorno"):
                    QMessageBox.warning(
                        self,
                        self.tr("Cannot Delete System Section"),
                        self.tr(
                            "'{name}' è una sezione di sistema protetta e non può essere eliminata."
                        ).format(name=obj.internal_name),
                    )
                    return

                sdk = PaoloSoftApiClient.from_active_config()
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
                finally:
                    sdk.close()
                return

            from core.db.models import SupportedLanguage, SystemSettings

            session = get_session()
            try:
                obj = session.get(self.model_class, item_id)
                if obj:
                    sys_settings = session.query(SystemSettings).first()
                    hook = SettingsPageRegistry.get_crud_hook(self.model_class)
                    if is_supported_language_model(self.model_class):
                        total_langs = session.query(SupportedLanguage).count()
                        if total_langs <= 1:
                            QMessageBox.warning(
                                self,
                                self.tr("Cannot Delete"),
                                self.tr("Impossibile eliminare l'ultima lingua configurata nel sistema."),
                            )
                            return
                        if (obj.code or "").strip().upper() == "IT":
                            QMessageBox.warning(
                                self,
                                self.tr("Cannot Delete"),
                                self.tr(
                                    "La lingua di sistema 'IT' (Italiano) è la lingua base di riferimento e non può essere eliminata."
                                ),
                            )
                            return
                        if obj.is_default:
                            QMessageBox.warning(
                                self,
                                self.tr("Cannot Delete"),
                                self.tr(
                                    "Impossibile eliminare la lingua predefinita.\n"
                                    "Imposta prima un'altra lingua come predefinita."
                                ),
                            )
                            return
                    elif hook and hook.check_can_delete is not None:
                        blocked = hook.check_can_delete(session, obj, sys_settings)
                        if blocked is not None:
                            QMessageBox.warning(self, self.tr(blocked[0]), self.tr(blocked[1]))
                            return

                    if hook and hook.cleanup_before_delete is not None:
                        hook.cleanup_before_delete(session, obj, sys_settings)

                    session.delete(obj)
                    session.commit()
                    self.load_data()
                    _notify_generator_refresh()
            except Exception as e:
                session.rollback()
                QMessageBox.critical(
                    self,
                    self.tr("Database Error"),
                    self.tr("Failed to delete item:\n{error}").format(error=str(e)),
                )
            finally:
                session.close()
