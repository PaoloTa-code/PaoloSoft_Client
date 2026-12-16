"""Modulo `ui/settings/meeting_dialog.py` dedicato a sala meeting finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations
from core.exceptions import SettingsPortNotRegisteredError

from typing import Optional
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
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
from api_sdk.client import get_shared_api_client
from api_sdk.remote_catalogs import CatalogHttpCache, extract_item_translations
from core.paths import resource_path
from core.service_ports import get_pms_service_client
from .common import _get_supported_languages
from .layout_dialog import LayoutEditDialog
from .registry import SettingsPageRegistry
from .theme import (
    build_dialog_header,
    build_settings_dialog_stylesheet,
    configure_responsive_combo,
    install_settings_wheel_guard,
    tinted_svg_icon,
)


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
        title_txt = self.tr("Modifica Sala Meeting") if self.item_id else self.tr("Nuova Sala Meeting")
        self.setWindowTitle(title_txt)
        self.setMinimumWidth(720)
        self.setMinimumHeight(580)
        self.setStyleSheet(build_settings_dialog_stylesheet())

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(
            build_dialog_header(
                title_txt,
                self.tr("Gestisci tariffa netta, capienza, risorsa oraria TeamSystem PMS, traduzioni e disposizioni sala."),
            )
        )

        body_host = QWidget()
        main_layout = QVBoxLayout(body_host)
        main_layout.setContentsMargins(16, 14, 16, 16)
        main_layout.setSpacing(12)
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

        # Collegamento Risorsa Oraria TeamSystem PMS (nativo)
        self.pms_time_resource_combo = QComboBox()
        configure_responsive_combo(self.pms_time_resource_combo, min_chars=14)
        self.pms_time_resource_combo.addItem(self.tr("Auto (Abbinamento per nome sala)"), None)
        self.refresh_pms_rooms_btn = QPushButton(self.tr("Carica Sale PMS"))
        self.refresh_pms_rooms_btn.setObjectName("settingsSecondaryBtn")
        self.refresh_pms_rooms_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
        self.refresh_pms_rooms_btn.clicked.connect(lambda: self._load_pms_time_resources(force_refresh=True))
        pms_tr_row = QHBoxLayout()
        pms_tr_row.setContentsMargins(0, 0, 0, 0)
        pms_tr_row.setSpacing(6)
        pms_tr_row.addWidget(self.pms_time_resource_combo, 1)
        pms_tr_row.addWidget(self.refresh_pms_rooms_btn)

        self.default_start_time_input = QLineEdit()
        self.default_start_time_input.setPlaceholderText("09:00")
        self.default_start_time_input.setMaximumWidth(75)
        self.default_end_time_input = QLineEdit()
        self.default_end_time_input.setPlaceholderText("18:00")
        self.default_end_time_input.setMaximumWidth(75)
        def_time_row = QHBoxLayout()
        def_time_row.setContentsMargins(0, 0, 0, 0)
        def_time_row.setSpacing(6)
        def_time_row.addWidget(QLabel(self.tr("Dalle")))
        def_time_row.addWidget(self.default_start_time_input)
        def_time_row.addWidget(QLabel(self.tr("alle")))
        def_time_row.addWidget(self.default_end_time_input)
        def_time_row.addStretch()

        common_form.addRow(self.tr("Sala PMS (Risorsa Oraria):"), pms_tr_row)
        common_form.addRow(self.tr("Orario Default PMS:"), def_time_row)
        self._load_pms_time_resources(force_refresh=False)

        self.pms_send_cb = QCheckBox(
            self.tr("Addebito POS legacy (solo se non inserita come Risorsa Oraria PMS)")
        )
        self.pms_product_combo = QComboBox()
        configure_responsive_combo(self.pms_product_combo, min_chars=14)
        self.pms_product_combo.addItem(self.tr("-- Nessun articolo POS collegato --"), None)
        try:
            pos_cat = CatalogHttpCache.get_pos_catalog(force_refresh=False, allow_browser_refresh=False)
            for prod in getattr(pos_cat, "products", ()) or ():
                if not getattr(prod, "active", True):
                    continue
                self.pms_product_combo.addItem(
                    f"{prod.description} — € {float(prod.unit_price_eur or 0.0):.2f} ({prod.charge_category_name})",
                    prod,
                )
        except Exception:
            pass
        self.pms_desc_input = QLineEdit()
        self.pms_desc_input.setPlaceholderText(self.tr("Descrizione addebito su conto PMS (opzionale)"))
        self._pms_cat_id: Optional[str] = None
        self._pms_cat_name: str = ""
        self._pms_vat_id: Optional[str] = None
        self.pms_product_combo.currentIndexChanged.connect(self._on_meeting_pos_product_changed)

        common_form.addRow("", self.pms_send_cb)
        common_form.addRow(self.tr("Articolo POS PMS:"), self.pms_product_combo)
        common_form.addRow(self.tr("Descrizione PMS:"), self.pms_desc_input)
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
        self.layout_table.verticalHeader().setVisible(False)
        self.layout_table.verticalHeader().setDefaultSectionSize(34)
        self.layout_table.setAlternatingRowColors(True)
        self.layout_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.layout_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.layout_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.layout_table.doubleClicked.connect(self.edit_layout)
        self.layout_table.itemSelectionChanged.connect(self._update_layout_selection_buttons)
        tab_layouts_layout.addWidget(self.layout_table)

        lay_btn_layout = QHBoxLayout()
        lay_btn_layout.setSpacing(6)
        self.add_lay_btn = QPushButton(self.tr("Aggiungi"))
        self.add_lay_btn.setObjectName("settingsBlueBtn")
        self.add_lay_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/add.svg"), "#FFFFFF", 13))
        self.edit_lay_btn = QPushButton(self.tr("Modifica"))
        self.edit_lay_btn.setObjectName("settingsSecondaryBtn")
        self.edit_lay_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/edit.svg"), "#1E40AF", 13))
        self.del_lay_btn = QPushButton(self.tr("Elimina"))
        self.del_lay_btn.setObjectName("settingsDangerBtn")
        self.del_lay_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#B91C1C", 13))
        self.def_lay_btn = QPushButton(self.tr("★ Predefinita"))
        self.def_lay_btn.setObjectName("settingsGhostBtn")
        self.up_lay_btn = QPushButton(self.tr("▲ Su"))
        self.up_lay_btn.setObjectName("settingsGhostBtn")
        self.down_lay_btn = QPushButton(self.tr("▼ Giù"))
        self.down_lay_btn.setObjectName("settingsGhostBtn")

        self.add_lay_btn.clicked.connect(self.add_layout)
        self.edit_lay_btn.clicked.connect(self.edit_layout)
        self.del_lay_btn.clicked.connect(self.delete_layout)
        self.def_lay_btn.clicked.connect(self.set_default_layout)
        self.up_lay_btn.clicked.connect(self.move_up_layout)
        self.down_lay_btn.clicked.connect(self.move_down_layout)

        lay_btn_layout.addWidget(self.add_lay_btn)
        lay_btn_layout.addWidget(self.edit_lay_btn)
        lay_btn_layout.addWidget(self.def_lay_btn)
        lay_btn_layout.addWidget(self.up_lay_btn)
        lay_btn_layout.addWidget(self.down_lay_btn)
        lay_btn_layout.addStretch(1)
        lay_btn_layout.addWidget(self.del_lay_btn)
        tab_layouts_layout.addLayout(lay_btn_layout)

        self.tab_layouts.setLayout(tab_layouts_layout)
        self.tabs.addTab(self.tab_layouts, self.tr("Disposizioni (Layouts)"))

        main_layout.addWidget(self.tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText(self.tr("Salva Sala"))
            ok_btn.setObjectName("settingsPrimaryBtn")
        if cancel_btn:
            cancel_btn.setText(self.tr("Annulla"))
            cancel_btn.setObjectName("settingsGhostBtn")
        buttons.accepted.connect(self.save_and_accept)
        buttons.rejected.connect(self.reject)
        main_layout.addWidget(buttons)

        root_layout.addWidget(body_host, 1)
        install_settings_wheel_guard(self)

        self.layouts_data = []
        self.load_data()

    def _update_layout_selection_buttons(self) -> None:
        """Aggiorna l'abilitazione dei pulsanti della tabella disposizioni in base alla selezione (`_update_layout_selection_buttons`)."""
        selected = self.layout_table.selectedItems()
        has_sel = bool(selected)
        row = selected[0].row() if has_sel else -1
        self.edit_lay_btn.setEnabled(has_sel)
        self.del_lay_btn.setEnabled(has_sel)
        self.def_lay_btn.setEnabled(has_sel)
        self.up_lay_btn.setEnabled(has_sel and row > 0)
        self.down_lay_btn.setEnabled(has_sel and 0 <= row < len(self.layouts_data) - 1)

    def load_data(self):
        """Carica i dati della sala meeting e dei relativi layout dal Server HTTP (`load_data`)."""
        default_seeds = [
            ("a Platea", "Theater", 30, True),
            ("a Ferro di Cavallo", "U-Shape", 18, False),
            ("Banchi di Scuola", "Classroom", 20, False),
            ("Tavolo Unico", "Boardroom", 14, False),
        ]
        rooms = CatalogHttpCache.get_items("meeting_rooms", force_refresh=True)
        if self.item_id:
            room = next((r for r in rooms if r.id == self.item_id), None)
            if room:
                self.order_input.setValue(room.sort_order or 0)
                self.net_rate_input.setValue(room.default_net_rate or 400.0)
                self.max_pax_input.setValue(room.max_occupancy or 30)
                self._pms_cat_id = getattr(room, "pms_charge_category_id", None)
                self._pms_cat_name = str(getattr(room, "pms_charge_category_name", "") or "")
                self._pms_vat_id = getattr(room, "pms_vat_id", None)
                self.pms_desc_input.setText(str(getattr(room, "pms_description", "") or ""))
                self.pms_send_cb.setChecked(bool(getattr(room, "send_to_pms", False)))
                self.default_start_time_input.setText(str(getattr(room, "default_start_time", "") or ""))
                self.default_end_time_input.setText(str(getattr(room, "default_end_time", "") or ""))
                self._select_saved_pms_time_resource(
                    resource_id=str(getattr(room, "pms_resource_id", "") or "").strip(),
                    resource_code=str(getattr(room, "pms_resource_code", "") or "").strip(),
                    resource_type_id=str(getattr(room, "pms_resource_type_id", "") or "").strip(),
                )
                saved_pid = str(getattr(room, "pms_product_id", "") or "").strip()
                if saved_pid:
                    self.pms_product_combo.blockSignals(True)
                    matched_idx = -1
                    for idx_p in range(1, self.pms_product_combo.count()):
                        p_obj = self.pms_product_combo.itemData(idx_p)
                        if p_obj is not None and getattr(p_obj, "id", None) == saved_pid:
                            matched_idx = idx_p
                            break
                    if matched_idx < 0:
                        self.pms_product_combo.addItem(f"ID POS: {saved_pid}", saved_pid)
                        matched_idx = self.pms_product_combo.count() - 1
                    self.pms_product_combo.setCurrentIndex(matched_idx)
                    self.pms_product_combo.blockSignals(False)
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
                        "pms_layout_id": getattr(lay, "pms_layout_id", None),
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
        self._update_layout_selection_buttons()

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

        translations = {
            "name": {code: inp.text().strip() for code, inp in self.name_inputs.items()},
            "description": {code: inp.toPlainText() for code, inp in self.desc_inputs.items()},
        }
        sel_tr = self.pms_time_resource_combo.currentData()
        pms_rt_id = str(sel_tr.get("resource_type_id") or "").strip() if isinstance(sel_tr, dict) else None
        pms_res_id = str(sel_tr.get("id") or "").strip() if isinstance(sel_tr, dict) else None
        pms_res_code = str(sel_tr.get("code") or "").strip() if isinstance(sel_tr, dict) else ""
        payload = {
            "sort_order": self.order_input.value(),
            "default_net_rate": self.net_rate_input.value(),
            "max_occupancy": self.max_pax_input.value(),
            "pms_product_id": self._selected_meeting_pos_product_id(),
            "pms_charge_category_id": self._pms_cat_id,
            "pms_charge_category_name": self._pms_cat_name,
            "pms_vat_id": self._pms_vat_id,
            "pms_description": self.pms_desc_input.text().strip(),
            "send_to_pms": bool(self.pms_send_cb.isChecked()),
            "pms_resource_type_id": pms_rt_id or None,
            "pms_resource_id": pms_res_id or None,
            "pms_resource_code": pms_res_code,
            "default_start_time": self.default_start_time_input.text().strip()[:5],
            "default_end_time": self.default_end_time_input.text().strip()[:5],
            "translations": translations,
            "layouts": [
                {
                    "translations": l_item.get("translations") or {},
                    "max_occupancy": l_item.get("max_occupancy", 30),
                    "sort_order": idx,
                    "is_default": bool(l_item.get("is_default", False)),
                    "pms_layout_id": l_item.get("pms_layout_id"),
                }
                for idx, l_item in enumerate(self.layouts_data)
            ],
        }
        sdk = get_shared_api_client()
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

    def _on_meeting_pos_product_changed(self, _index: int) -> None:
        """Aggiorna reparto/IVA e flag PMS quando viene scelto un articolo POS per la sala (`_on_meeting_pos_product_changed`).

        Args:
            _index (int): Indice selezionato nella combobox articoli POS.
        """
        data = self.pms_product_combo.currentData()
        if data is None or isinstance(data, str):
            return
        self._pms_cat_id = getattr(data, "charge_category_id", None)
        self._pms_cat_name = str(getattr(data, "charge_category_name", "") or "")
        self._pms_vat_id = getattr(data, "vat_id", None)
        if not self.pms_desc_input.text().strip() and getattr(data, "description", ""):
            self.pms_desc_input.setText(str(data.description))
        self.pms_send_cb.setChecked(True)

    def _selected_meeting_pos_product_id(self) -> Optional[str]:
        """Restituisce l'ID dell'articolo POS associato alla sala meeting (`_selected_meeting_pos_product_id`).

        Returns:
            Optional[str]: Identificativo TeamSystem del prodotto POS oppure `None`.
        """
        data = self.pms_product_combo.currentData()
        if isinstance(data, str):
            return data.strip() or None
        if data is not None:
            return str(getattr(data, "id", "") or "").strip() or None
        return None

    def _load_pms_time_resources(self, *, force_refresh: bool = False) -> None:
        """Popola la combobox delle sale meeting (risorse orarie) dal PMS via HTTP (`_load_pms_time_resources`).

        Args:
            force_refresh (bool): Se `True`, richiede al Server il refresh live dal PMS.
        """
        prev_data = self.pms_time_resource_combo.currentData()
        prev_id = str(prev_data.get("id") or "") if isinstance(prev_data, dict) else ""
        prev_code = str(prev_data.get("code") or "") if isinstance(prev_data, dict) else ""
        prev_rt_id = str(prev_data.get("resource_type_id") or "") if isinstance(prev_data, dict) else ""

        rooms_list: list[dict] = []
        try:
            res = get_pms_service_client().get_time_resources(
                force_refresh=force_refresh,
                unattended=True,
                layer1_only=True,
            )
            if isinstance(res, dict):
                rooms_list = [r for r in (res.get("meeting_rooms") or []) if isinstance(r, dict) and r.get("id")]
        except Exception:
            rooms_list = []

        self.pms_time_resource_combo.blockSignals(True)
        self.pms_time_resource_combo.clear()
        self.pms_time_resource_combo.addItem(self.tr("Auto (Abbinamento per nome sala)"), None)
        for rm in rooms_list:
            code = str(rm.get("code") or "").strip()
            rt_name = str(rm.get("resource_type_name") or "").strip()
            label = f"{code} ({rt_name})" if (code and rt_name) else (code or rm["id"])
            self.pms_time_resource_combo.addItem(label, rm)
        self.pms_time_resource_combo.blockSignals(False)
        if prev_id or prev_code:
            self._select_saved_pms_time_resource(
                resource_id=prev_id,
                resource_code=prev_code,
                resource_type_id=prev_rt_id,
            )

    def _select_saved_pms_time_resource(
        self,
        *,
        resource_id: str,
        resource_code: str,
        resource_type_id: str,
    ) -> None:
        """Seleziona nella combobox la risorsa oraria PMS salvata o aggiunge un placeholder coerente (`_select_saved_pms_time_resource`).

        Args:
            resource_id (str): ID `Resource.id` salvato.
            resource_code (str): Codice/nome sala PMS salvato.
            resource_type_id (str): ID `ResourceType.id` salvato.
        """
        if not resource_id and not resource_code:
            self.pms_time_resource_combo.setCurrentIndex(0)
            return
        for idx in range(1, self.pms_time_resource_combo.count()):
            d = self.pms_time_resource_combo.itemData(idx)
            if not isinstance(d, dict):
                continue
            if resource_id and str(d.get("id") or "") == resource_id:
                self.pms_time_resource_combo.setCurrentIndex(idx)
                return
            if resource_code and str(d.get("code") or "").strip().lower() == resource_code.lower():
                self.pms_time_resource_combo.setCurrentIndex(idx)
                return
        placeholder = {
            "id": resource_id,
            "code": resource_code or resource_id,
            "resource_type_id": resource_type_id,
        }
        self.pms_time_resource_combo.addItem(f"{placeholder['code']} (salvata)", placeholder)
        self.pms_time_resource_combo.setCurrentIndex(self.pms_time_resource_combo.count() - 1)
