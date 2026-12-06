"""Modulo `ui/settings/meeting_dialog.py` dedicato a sala meeting finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations
from core.exceptions import SettingsPortNotRegisteredError

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QTabWidget,
    QWidget,
    QFormLayout,
    QSpinBox,
    QDoubleSpinBox,
    QLineEdit,
    QTextEdit,
    QLabel,
    QTableWidget,
    QHeaderView,
    QAbstractItemView,
    QHBoxLayout,
    QPushButton,
    QDialogButtonBox,
    QMessageBox,
    QTableWidgetItem,
)
from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache, extract_item_translations
from .common import _get_supported_languages
from .layout_dialog import LayoutEditDialog
from .registry import SettingsPageRegistry


def _resolve_meeting_models():
    """Individua e risolve sala meeting modelli (`_resolve_meeting_models`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.

    Raises:
        SettingsPortNotRegisteredError: Se si verifica una condizione di errore gestita da `SettingsPortNotRegisteredError`.
    """
    room_model = SettingsPageRegistry.get_model("meeting_room")
    layout_model = SettingsPageRegistry.get_model("meeting_room_layout")
    if room_model is None or layout_model is None:
        raise SettingsPortNotRegisteredError(
            "MeetingRoom models are not registered in SettingsPageRegistry."
        )
    return room_model, layout_model


class MeetingRoomDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `MeetingRoomDialog` per la gestione di sala meeting camera finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        model_class: Parametro relativo a modello classe (`model_class`).
        item_id: Identificativo univoco relativo a elemento (`item_id`).
        tabs: Parametro relativo a schede UI (`tabs`).
        tab_info: Parametro relativo a scheda UI informazioni (`tab_info`).
        order_input: Parametro relativo a ordine input (`order_input`).
        net_rate_input: Parametro relativo a netto tariffa input (`net_rate_input`).
        max_pax_input: Parametro relativo a massimo ospiti (pax) input (`max_pax_input`).
        name_inputs (dict[str, QLineEdit]): Parametro relativo a nome campi di input (`name_inputs`).
        desc_inputs (dict[str, QTextEdit]): Parametro relativo a descrizione campi di input (`desc_inputs`).
        tab_layouts: Parametro relativo a scheda UI allestimenti (`tab_layouts`).
        layout_table: Parametro relativo a allestimento / layout tabella (`layout_table`).
        add_lay_btn: Parametro relativo a aggiunta lay pulsante (`add_lay_btn`).
    """
    def __init__(self, model_class=None, columns=None, item=None, item_id=None, parent=None):
        """Inizializza una nuova istanza di `MeetingRoomDialog` configurando lo stato interno e le dipendenze.

        Args:
            model_class: Parametro relativo a modello classe (`model_class`).
            columns: Parametro relativo a colonne (`columns`).
            item: Elemento singolo della collezione in elaborazione.
            item_id: Identificativo univoco relativo a elemento (`item_id`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        room_model, _layout_model = _resolve_meeting_models()
        self.model_class = model_class or room_model
        self.item_id = item_id or (item.id if item is not None else None)
        self.setWindowTitle(
            self.tr("Modifica Sala Meeting") if self.item_id else self.tr("Aggiungi Sala Meeting")
        )
        self.setMinimumWidth(680)
        self.setMinimumHeight(520)

        main_layout = QVBoxLayout()
        self.tabs = QTabWidget()

        # Tab 1: Dati Sala
        self.tab_info = QWidget()
        tab_info_layout = QVBoxLayout()

        common_form = QFormLayout()
        common_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        common_form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)

        self.order_input = QSpinBox()
        self.order_input.setRange(0, 9999)

        self.net_rate_input = QDoubleSpinBox()
        self.net_rate_input.setRange(0.0, 100000.0)
        self.net_rate_input.setDecimals(2)
        self.net_rate_input.setValue(400.0)

        self.max_pax_input = QSpinBox()
        self.max_pax_input.setRange(1, 9999)
        self.max_pax_input.setValue(30)

        common_form.addRow(self.tr("Numero Ordine:"), self.order_input)
        common_form.addRow(self.tr("Tariffa Netta Predefinita (€):"), self.net_rate_input)
        common_form.addRow(self.tr("Capienza Massima Generale (Pax):"), self.max_pax_input)
        tab_info_layout.addLayout(common_form)

        # Dynamic Sub-tabs for all SupportedLanguages
        lang_tabs = QTabWidget()
        self.name_inputs: dict[str, QLineEdit] = {}
        self.desc_inputs: dict[str, QTextEdit] = {}

        for lang_code, lang_name in _get_supported_languages():
            l_widget = QWidget()
            l_form = QFormLayout()
            l_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
            l_form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            name_inp = QLineEdit()
            desc_inp = QTextEdit()
            desc_inp.setAcceptRichText(False)
            desc_inp.setMinimumHeight(100)
            self.name_inputs[lang_code] = name_inp
            self.desc_inputs[lang_code] = desc_inp
            req_mark = "*" if lang_code == "IT" else ""
            l_form.addRow(self.tr("Nome Sala ({code}){req}:").format(code=lang_code, req=req_mark), name_inp)
            l_form.addRow(self.tr("Descrizione / Dotazioni ({code}):").format(code=lang_code), desc_inp)
            l_widget.setLayout(l_form)
            lang_tabs.addTab(l_widget, f"{lang_name} ({lang_code})")

        tab_info_layout.addWidget(lang_tabs)
        self.tab_info.setLayout(tab_info_layout)
        self.tabs.addTab(self.tab_info, self.tr("Dati Sala"))

        # Tab 2: Disposizioni / Layouts
        self.tab_layouts = QWidget()
        tab_layouts_layout = QVBoxLayout()

        help_label = QLabel(
            self.tr("Configura le disposizioni supportate per questa sala con le relative capienze massime:")
        )
        help_label.setStyleSheet("color: #6C757D; font-style: italic; margin-bottom: 4px;")
        tab_layouts_layout.addWidget(help_label)

        self.layout_table = QTableWidget()
        self.layout_table.setColumnCount(4)
        self.layout_table.setHorizontalHeaderLabels([
            self.tr("Predefinita"),
            self.tr("Disposizione (IT)"),
            self.tr("Layout (EN)"),
            self.tr("Capienza Max (Pax)"),
        ])
        self.layout_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.layout_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.layout_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.layout_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.layout_table.doubleClicked.connect(self.edit_layout)
        tab_layouts_layout.addWidget(self.layout_table)

        lay_btn_layout = QHBoxLayout()
        self.add_lay_btn = QPushButton(self.tr("➕ Aggiungi"))
        self.edit_lay_btn = QPushButton(self.tr("✏️ Modifica"))
        self.del_lay_btn = QPushButton(self.tr("🗑️ Elimina"))
        self.def_lay_btn = QPushButton(self.tr("⭐ Imposta Predefinita"))
        self.up_lay_btn = QPushButton(self.tr("▲ Sposta Su"))
        self.down_lay_btn = QPushButton(self.tr("▼ Sposta Giù"))

        self.add_lay_btn.clicked.connect(self.add_layout)
        self.edit_lay_btn.clicked.connect(self.edit_layout)
        self.del_lay_btn.clicked.connect(self.delete_layout)
        self.def_lay_btn.clicked.connect(self.set_default_layout)
        self.up_lay_btn.clicked.connect(self.move_up_layout)
        self.down_lay_btn.clicked.connect(self.move_down_layout)

        lay_btn_layout.addWidget(self.add_lay_btn)
        lay_btn_layout.addWidget(self.edit_lay_btn)
        lay_btn_layout.addWidget(self.del_lay_btn)
        lay_btn_layout.addWidget(self.def_lay_btn)
        lay_btn_layout.addWidget(self.up_lay_btn)
        lay_btn_layout.addWidget(self.down_lay_btn)
        tab_layouts_layout.addLayout(lay_btn_layout)

        self.tab_layouts.setLayout(tab_layouts_layout)
        self.tabs.addTab(self.tab_layouts, self.tr("Disposizioni (Layouts)"))

        main_layout.addWidget(self.tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save_and_accept)
        buttons.rejected.connect(self.reject)
        main_layout.addWidget(buttons)

        self.setLayout(main_layout)

        self.layouts_data = []
        self.load_data()

    def load_data(self):
        """Carica e inizializza dati (`load_data`) di `MeetingRoomDialog`."""
        default_seeds = [
            ("a Platea", "Theater", 30, True),
            ("a Ferro di Cavallo", "U-Shape", 18, False),
            ("Banchi di Scuola", "Classroom", 20, False),
            ("Tavolo Unico", "Boardroom", 14, False),
        ]
        if is_http_thin_client():
            rooms = CatalogHttpCache.get_items("meeting_rooms", force_refresh=True)
            if self.item_id:
                room = next((r for r in rooms if r.id == self.item_id), None)
                if room:
                    self.order_input.setValue(room.sort_order or 0)
                    self.net_rate_input.setValue(room.default_net_rate or 400.0)
                    self.max_pax_input.setValue(room.max_occupancy or 30)
                    for code, inp in self.name_inputs.items():
                        inp.setText(room.get_raw_localized("name", code))
                    for code, inp in self.desc_inputs.items():
                        inp.setPlainText(room.get_raw_localized("description", code))
                    for lay in sorted(room.layouts, key=lambda l: (l.sort_order, l.id or 0)):
                        self.layouts_data.append({
                            "id": lay.id,
                            "translations": extract_item_translations(lay),
                            "max_occupancy": lay.max_occupancy or 30,
                            "is_default": bool(lay.is_default),
                            "sort_order": lay.sort_order,
                        })
            else:
                self.order_input.setValue(len(rooms))
                for i, (it, en, pax, is_def) in enumerate(default_seeds):
                    self.layouts_data.append({
                        "id": None,
                        "translations": {"name": {"IT": it, "EN": en}},
                        "max_occupancy": pax,
                        "is_default": is_def,
                        "sort_order": i,
                    })
            self.refresh_layouts_table()
            return

        from core.db.engine import get_session

        room_model, layout_model = _resolve_meeting_models()
        session = get_session()
        try:
            if self.item_id:
                room = session.get(self.model_class or room_model, self.item_id)
                if room:
                    self.order_input.setValue(room.sort_order or 0)
                    self.net_rate_input.setValue(room.default_net_rate or 400.0)
                    self.max_pax_input.setValue(room.max_occupancy or 30)
                    for code, inp in self.name_inputs.items():
                        inp.setText(room.get_raw_localized("name", code))
                    for code, inp in self.desc_inputs.items():
                        inp.setPlainText(room.get_raw_localized("description", code))

                    db_layouts = (
                        session.query(layout_model)
                        .filter_by(meeting_room_id=room.id)
                        .order_by(layout_model.sort_order.asc(), layout_model.id.asc())
                        .all()
                    )
                    for l in db_layouts:
                        self.layouts_data.append({
                            "id": l.id,
                            "translations": l._load_translations(),
                            "max_occupancy": l.max_occupancy or 30,
                            "is_default": bool(l.is_default),
                            "sort_order": l.sort_order,
                        })
            else:
                max_order = session.query(self.model_class or room_model).count()
                self.order_input.setValue(max_order)
                for i, (it, en, pax, is_def) in enumerate(default_seeds):
                    self.layouts_data.append({
                        "id": None,
                        "translations": {"name": {"IT": it, "EN": en}},
                        "max_occupancy": pax,
                        "is_default": is_def,
                        "sort_order": i,
                    })
        finally:
            session.close()

        self.refresh_layouts_table()

    def refresh_layouts_table(self):
        """Aggiorna e sincronizza allestimenti tabella (`refresh_layouts_table`) di `MeetingRoomDialog`."""
        self.layout_table.setRowCount(len(self.layouts_data))
        for row, item in enumerate(self.layouts_data):
            star_text = "⭐ Predefinita" if item.get("is_default") else ""
            star_widget = QTableWidgetItem(star_text)
            star_widget.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layout_table.setItem(row, 0, star_widget)

            names = (item.get("translations") or {}).get("name", {})
            it_item = QTableWidgetItem(names.get("IT", ""))
            self.layout_table.setItem(row, 1, it_item)

            en_item = QTableWidgetItem(names.get("EN", ""))
            self.layout_table.setItem(row, 2, en_item)

            pax_item = QTableWidgetItem(str(item.get("max_occupancy", "")))
            pax_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layout_table.setItem(row, 3, pax_item)

    def add_layout(self):
        """Esegue l'operazione di aggiunta allestimento / layout (`add_layout`) di `MeetingRoomDialog`."""
        dlg = LayoutEditDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data = dlg.get_data()
            if data["is_default"] or not self.layouts_data:
                for l in self.layouts_data:
                    l["is_default"] = False
                data["is_default"] = True
            data["id"] = None
            data["sort_order"] = len(self.layouts_data)
            self.layouts_data.append(data)
            self.refresh_layouts_table()
            self.layout_table.selectRow(len(self.layouts_data) - 1)

    def edit_layout(self):
        """Esegue l'operazione di campo di modifica allestimento / layout (`edit_layout`) di `MeetingRoomDialog`.
        """
        selected = self.layout_table.selectedItems()
        if not selected:
            return
        row = selected[0].row()
        item_data = self.layouts_data[row]
        dlg = LayoutEditDialog(layout_data=item_data, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_data = dlg.get_data()
            if new_data["is_default"]:
                for l in self.layouts_data:
                    l["is_default"] = False
            item_data.update(new_data)
            if not any(l.get("is_default") for l in self.layouts_data):
                item_data["is_default"] = True
            self.refresh_layouts_table()
            self.layout_table.selectRow(row)

    def delete_layout(self):
        """Rimuove o azzera allestimento / layout (`delete_layout`) di `MeetingRoomDialog`."""
        selected = self.layout_table.selectedItems()
        if not selected:
            return
        row = selected[0].row()
        item_data = self.layouts_data[row]
        name_it = (item_data.get("translations") or {}).get("name", {}).get("IT", "")
        reply = QMessageBox.question(
            self,
            self.tr("Conferma Eliminazione"),
            self.tr("Sei sicuro di voler eliminare la disposizione '{name}'?").format(name=name_it),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            was_default = item_data.get("is_default")
            del self.layouts_data[row]
            if was_default and self.layouts_data:
                self.layouts_data[0]["is_default"] = True
            self.refresh_layouts_table()

    def set_default_layout(self):
        """Imposta e aggiorna predefinito allestimento / layout (`set_default_layout`) di `MeetingRoomDialog`.
        """
        selected = self.layout_table.selectedItems()
        if not selected:
            return
        row = selected[0].row()
        for i, l in enumerate(self.layouts_data):
            l["is_default"] = (i == row)
        self.refresh_layouts_table()
        self.layout_table.selectRow(row)

    def move_up_layout(self):
        """Esegue l'operazione di spostamento su allestimento / layout (`move_up_layout`) di `MeetingRoomDialog`.
        """
        selected = self.layout_table.selectedItems()
        if not selected:
            return
        row = selected[0].row()
        if row <= 0:
            return
        self.layouts_data[row], self.layouts_data[row - 1] = self.layouts_data[row - 1], self.layouts_data[row]
        self.refresh_layouts_table()
        self.layout_table.selectRow(row - 1)

    def move_down_layout(self):
        """Esegue l'operazione di spostamento giù allestimento / layout (`move_down_layout`) di `MeetingRoomDialog`.
        """
        selected = self.layout_table.selectedItems()
        if not selected:
            return
        row = selected[0].row()
        if row >= len(self.layouts_data) - 1:
            return
        self.layouts_data[row], self.layouts_data[row + 1] = self.layouts_data[row + 1], self.layouts_data[row]
        self.refresh_layouts_table()
        self.layout_table.selectRow(row + 1)

    def save_and_accept(self):
        """Salva in modo persistente e accept (`save_and_accept`) di `MeetingRoomDialog`."""
        it_inp = self.name_inputs.get("IT") or next(iter(self.name_inputs.values()), None)
        if not it_inp or not it_inp.text().strip():
            QMessageBox.warning(
                self,
                self.tr("Campo Obbligatorio"),
                self.tr("Inserisci il nome della sala (IT)."),
            )
            self.tabs.setCurrentIndex(0)
            if it_inp:
                it_inp.setFocus()
            return

        def_l = next((l for l in self.layouts_data if l.get("is_default")), None)
        if not def_l and self.layouts_data:
            self.layouts_data[0]["is_default"] = True

        if is_http_thin_client():
            translations = {
                "name": {code: inp.text().strip() for code, inp in self.name_inputs.items()},
                "description": {code: inp.toPlainText() for code, inp in self.desc_inputs.items()},
            }
            payload = {
                "sort_order": self.order_input.value(),
                "default_net_rate": self.net_rate_input.value(),
                "max_occupancy": self.max_pax_input.value(),
                "translations": translations,
                "layouts": [
                    {
                        "translations": l_item.get("translations") or {},
                        "max_occupancy": l_item.get("max_occupancy", 30),
                        "sort_order": idx,
                        "is_default": bool(l_item.get("is_default", False)),
                    }
                    for idx, l_item in enumerate(self.layouts_data)
                ],
            }
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                if self.item_id:
                    sdk.core.update_catalog_item("meeting_rooms", int(self.item_id), payload)
                else:
                    sdk.core.create_catalog_item("meeting_rooms", payload)
                CatalogHttpCache.invalidate()
                super().accept()
            except Exception as e:
                QMessageBox.critical(
                    self,
                    self.tr("Errore"),
                    self.tr("Impossibile salvare la sala meeting: {error}").format(error=str(e)),
                )
            finally:
                sdk.close()
            return

        from core.db.engine import get_session

        room_model, layout_model = _resolve_meeting_models()
        target_model = self.model_class or room_model
        session = get_session()
        try:
            if self.item_id:
                room = session.get(target_model, self.item_id)
            else:
                room = target_model()
                session.add(room)

            for code, inp in self.name_inputs.items():
                room.set_localized("name", code, inp.text().strip())
            for code, inp in self.desc_inputs.items():
                room.set_localized("description", code, inp.toPlainText())

            room.sort_order = self.order_input.value()
            room.default_net_rate = self.net_rate_input.value()
            room.max_occupancy = self.max_pax_input.value()

            session.flush()

            session.query(layout_model).filter_by(meeting_room_id=room.id).delete()
            for idx, l_item in enumerate(self.layouts_data):
                layout_obj = layout_model(
                    meeting_room_id=room.id,
                    translations=l_item.get("translations") or {},
                    max_occupancy=l_item.get("max_occupancy", 30),
                    sort_order=idx,
                    is_default=bool(l_item.get("is_default", False)),
                )
                session.add(layout_obj)

            session.commit()
            super().accept()
        except Exception as e:
            session.rollback()
            QMessageBox.critical(
                self,
                self.tr("Errore"),
                self.tr("Impossibile salvare la sala meeting: {error}").format(error=str(e)),
            )
        finally:
            session.close()
