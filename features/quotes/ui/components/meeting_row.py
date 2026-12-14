"""Modulo `features/quotes/ui/components/meeting_row.py` dedicato a sala meeting riga (del modulo Preventivi e Conferme)."""
import re
from typing import Any, Callable, Optional
from PyQt6.QtCore import Qt, QDate, QTime
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from core.paths import resource_path
from features.quotes.domain.line_items import MeetingRoomLineItem, infer_meeting_time_range
from features.quotes.domain.value_objects import Language
from features.quotes.ui.components.base import GeneratorRowComponent
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot
from features.quotes.ui.pms_insert_theme import make_field_block, tinted_svg_icon


class MeetingRowComponent(GeneratorRowComponent):
    """Componente grafico PyQt6 `MeetingRowComponent` dedicato a sala meeting riga componente (del modulo Preventivi e Conferme).

    Attributes:
        _get_lang: Parametro relativo a recupero lingua (`_get_lang`).
        _on_change: Parametro relativo a su modifica (`_on_change`).
        _on_remove: Parametro relativo a su rimozione (`_on_remove`).
        _catalog_snapshot (Optional[CatalogSnapshot]): Parametro relativo a catalogo snapshot (`_catalog_snapshot`).
        loaded_meeting_snapshot (Optional[dict[str, Any]]): Parametro relativo a caricato sala meeting snapshot (`loaded_meeting_snapshot`).
        meeting_combo: Parametro relativo a sala meeting menu a tendina (`meeting_combo`).
        date_edit: Parametro relativo a data campo di modifica (`date_edit`).
        duration_combo: Parametro relativo a duration menu a tendina (`duration_combo`).
        layout_combo: Parametro relativo a allestimento / layout menu a tendina (`layout_combo`).
        pax_spin: Parametro relativo a ospiti (pax) controllo numerico (`pax_spin`).
        net_rate_spin: Parametro relativo a netto tariffa controllo numerico (`net_rate_spin`).
        vat_spin: Parametro relativo a aliquota IVA controllo numerico (`vat_spin`).
    """

    def __init__(
        self,
        default_date: QDate,
        get_lang_callable: Callable[[], str],
        on_change: Callable[[], None],
        on_remove: Callable[["MeetingRowComponent"], None],
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Inizializza una nuova istanza di `MeetingRowComponent` configurando lo stato interno e le dipendenze.

        Args:
            default_date (QDate): Data o timestamp di riferimento per predefinito data (`default_date`).
            get_lang_callable (Callable[[], str]): Parametro relativo a recupero lingua callable (`get_lang_callable`).
            on_change (Callable[[], None]): Parametro relativo a su modifica (`on_change`).
            on_remove (Callable[['MeetingRowComponent'], None]): Parametro relativo a su rimozione (`on_remove`).
            catalog_snapshot (Optional[CatalogSnapshot]): Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        row_widget = QGroupBox("Sala Meeting")
        row_widget.setObjectName("genRoomCard")
        super().__init__(row_widget)
        self._get_lang = get_lang_callable
        self._on_change = on_change
        self._on_remove = on_remove
        self._catalog_snapshot: Optional[CatalogSnapshot] = catalog_snapshot
        self.loaded_meeting_snapshot: Optional[dict[str, Any]] = None

        card_vbox = QVBoxLayout(row_widget)
        card_vbox.setContentsMargins(10, 12, 10, 10)
        card_vbox.setSpacing(8)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(7)

        self.meeting_combo = QComboBox()
        self.meeting_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.meeting_combo.setMinimumContentsLength(6)
        self.meeting_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        if catalog_snapshot is None:
            catalog_snapshot = CatalogSnapshot.load_remote(get_ui_lang_code())
            self._catalog_snapshot = catalog_snapshot
        for mr_id, mr_label in catalog_snapshot.meeting_rooms:
            self.meeting_combo.addItem(mr_label, mr_id)

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_edit.setDate(default_date)

        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.end_date_edit.setDate(default_date)
        self._last_start_qdate: QDate = QDate(default_date)

        self.duration_combo = QComboBox()
        self.duration_combo.setEditable(True)
        self.duration_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.duration_combo.setMinimumContentsLength(6)
        self.duration_combo.addItems(
            [
                "Half Day Pomeridiano (4 ore)",
                "Half Day Mattina (4 ore)",
                "Full Day (8 ore)",
            ]
        )

        self.start_time_edit = QTimeEdit()
        self.start_time_edit.setDisplayFormat("HH:mm")
        self.start_time_edit.setTime(QTime(14, 0))

        self.end_time_edit = QTimeEdit()
        self.end_time_edit.setDisplayFormat("HH:mm")
        self.end_time_edit.setTime(QTime(18, 0))

        self.layout_combo = QComboBox()
        self.layout_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.layout_combo.setMinimumContentsLength(6)

        self.pax_spin = QSpinBox()
        self.pax_spin.setMaximum(1000)
        self.pax_spin.setValue(30)

        self.net_rate_spin = QDoubleSpinBox()
        self.net_rate_spin.setMaximum(100000.0)
        self.net_rate_spin.setDecimals(2)
        self.net_rate_spin.setSuffix(" €")
        self.net_rate_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.net_rate_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.net_rate_spin.setValue(400.0)

        self.vat_spin = QDoubleSpinBox()
        self.vat_spin.setMaximum(100.0)
        self.vat_spin.setDecimals(1)
        self.vat_spin.setSuffix(" %")
        self.vat_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.vat_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.vat_spin.setValue(22.0)

        self.qty_combo = QComboBox()
        self.qty_combo.setEditable(True)
        self.qty_combo.addItems([str(i) for i in range(1, 21)])
        self.qty_combo.setCurrentText("1")

        grid.addWidget(make_field_block(self.tr("Sala Meeting"), self.meeting_combo), 0, 0, 1, 4)
        grid.addWidget(make_field_block(self.tr("Quantità"), self.qty_combo), 0, 4, 1, 2)
        grid.addWidget(make_field_block(self.tr("Data Inizio"), self.date_edit), 1, 0, 1, 3)
        grid.addWidget(make_field_block(self.tr("Data Fine"), self.end_date_edit), 1, 3, 1, 3)
        grid.addWidget(make_field_block(self.tr("Fascia / Durata"), self.duration_combo), 2, 0, 1, 6)
        grid.addWidget(make_field_block(self.tr("Dalle (PMS)"), self.start_time_edit), 3, 0, 1, 2)
        grid.addWidget(make_field_block(self.tr("Alle (PMS)"), self.end_time_edit), 3, 2, 1, 2)
        grid.addWidget(make_field_block(self.tr("Max Pax"), self.pax_spin), 3, 4, 1, 2)
        grid.addWidget(make_field_block(self.tr("Disposizione / Layout"), self.layout_combo), 4, 0, 1, 6)
        grid.addWidget(make_field_block(self.tr("Tariffa Netta (€)"), self.net_rate_spin), 5, 0, 1, 3)
        grid.addWidget(make_field_block(self.tr("IVA (%)"), self.vat_spin), 5, 3, 1, 3)
        for col_i in range(6):
            grid.setColumnStretch(col_i, 1)
        card_vbox.addLayout(grid)

        self.notes_toggle_btn = QPushButton(self.tr("▸ Note PMS Sala (opzionali)"))
        self.notes_toggle_btn.setObjectName("disclosureToggle")
        self.notes_toggle_btn.setCheckable(True)
        self.notes_toggle_btn.setChecked(False)
        self.notes_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.notes_container = QFrame()
        self.notes_container.setObjectName("pmsSubCard")
        notes_form = QFormLayout(self.notes_container)
        notes_form.setContentsMargins(10, 8, 10, 8)
        notes_form.setSpacing(6)
        self.stay_note_edit = QLineEdit()
        self.stay_note_edit.setPlaceholderText(self.tr("Nota Check-in / Accoglienza sala (opzionale)"))
        self.cleaning_note_edit = QLineEdit()
        self.cleaning_note_edit.setPlaceholderText(self.tr("Nota Pulizie / Allestimento (se vuota: pax + layout)"))
        self.meal_note_edit = QLineEdit()
        self.meal_note_edit.setPlaceholderText(self.tr("Nota Ristorazione / Coffee Break / Light Lunch (opzionale)"))
        notes_form.addRow(self.tr("Soggiorno:"), self.stay_note_edit)
        notes_form.addRow(self.tr("Allestimento:"), self.cleaning_note_edit)
        notes_form.addRow(self.tr("Ristorazione:"), self.meal_note_edit)
        self.notes_container.setVisible(False)
        self.notes_toggle_btn.toggled.connect(self._on_toggle_notes)

        card_vbox.addWidget(self.notes_toggle_btn)
        card_vbox.addWidget(self.notes_container)

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 2, 0, 0)
        footer_row.addStretch()
        self.remove_btn = QPushButton(self.tr("Rimuovi Sala"))
        self.remove_btn.setObjectName("dangerGhostAction")
        self.remove_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/trash.svg"), "#991B1B", 14))
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.clicked.connect(lambda: self._on_remove(self))
        footer_row.addWidget(self.remove_btn)
        card_vbox.addLayout(footer_row)

    def _on_toggle_notes(self, checked: bool) -> None:
        """Mostra o nasconde le note PMS opzionali della sala meeting (`_on_toggle_notes`).

        Args:
            checked (bool): Stato espanso del riquadro note.
        """
        self.notes_container.setVisible(checked)
        self.notes_toggle_btn.setText(
            self.tr("▾ Note PMS Sala (opzionali)") if checked else self.tr("▸ Note PMS Sala (opzionali)")
        )

    def _on_start_date_changed(self, new_date: QDate) -> None:
        """Sincronizza la data fine quando l'utente modifica la data inizio su evento giornaliero (`_on_start_date_changed`).

        Args:
            new_date (QDate): Nuova data di inizio selezionata.
        """
        if self.end_date_edit.date() == self._last_start_qdate or self.end_date_edit.date() < new_date:
            self.end_date_edit.blockSignals(True)
            self.end_date_edit.setDate(new_date)
            self.end_date_edit.blockSignals(False)
        self._last_start_qdate = QDate(new_date)
        self._on_change()

    def _on_duration_changed(self, slot_text: str) -> None:
        """Aggiorna automaticamente gli orari PMS suggeriti al cambio della fascia durata (`_on_duration_changed`).

        Args:
            slot_text (str): Testo della fascia durata selezionata.
        """
        st_s, et_s = infer_meeting_time_range(slot_text)
        sh, sm = (int(p) for p in st_s.split(":"))
        eh, em = (int(p) for p in et_s.split(":"))
        self.start_time_edit.blockSignals(True)
        self.end_time_edit.blockSignals(True)
        self.start_time_edit.setTime(QTime(sh, sm))
        self.end_time_edit.setTime(QTime(eh, em))
        self.start_time_edit.blockSignals(False)
        self.end_time_edit.blockSignals(False)
        self._on_change()

    def on_meeting_selection_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a sala meeting selezione modificato (`on_meeting_selection_changed`) di `MeetingRowComponent`.
        """
        mr_id = self.meeting_combo.currentData()
        if mr_id:
            mr_obj = next(
                (m for m in CatalogHttpCache.get_items("meeting_rooms") if m.id == mr_id),
                None,
            )
            if mr_obj and mr_obj.default_net_rate is not None:
                self.net_rate_spin.setValue(mr_obj.default_net_rate)
        self.populate_layouts(preserve_custom=False)
        item_data = self.layout_combo.currentData()
        if isinstance(item_data, dict) and item_data.get("max_occupancy"):
            self.pax_spin.setValue(item_data["max_occupancy"])
        self._on_change()

    def on_layout_selection_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a allestimento / layout selezione modificato (`on_layout_selection_changed`) di `MeetingRowComponent`.
        """
        item_data = self.layout_combo.currentData()
        if isinstance(item_data, dict) and item_data.get("max_occupancy"):
            self.pax_spin.setValue(item_data["max_occupancy"])
        self._on_change()

    def populate_layouts(
        self,
        preserve_custom: bool = True,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Compila e popola allestimenti (`populate_layouts`) di `MeetingRowComponent`.

        Args:
            preserve_custom (bool): Parametro relativo a conservazione personalizzato (`preserve_custom`).
            catalog_snapshot (Optional[CatalogSnapshot]): Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        mr_id = self.meeting_combo.currentData()
        lang = self._get_lang()
        is_it = str(lang).upper() == "IT"

        prev_data = self.layout_combo.currentData()
        prev_layout_id = prev_data.get("id") if isinstance(prev_data, dict) else None
        prev_text = self.layout_combo.currentText().strip()

        layouts = []
        default_layout_name = ""
        eff_snap = catalog_snapshot or self._catalog_snapshot
        if eff_snap is None:
            eff_snap = CatalogSnapshot.load_remote(lang)

        if mr_id and eff_snap is not None:
            layouts, default_layout_name = eff_snap.get_meeting_layouts(mr_id, lang)

        if not layouts:
            fallback_names = [
                ("a Platea", "Theater", 30),
                ("a Ferro di Cavallo", "U-Shape", 18),
                ("Banchi di Scuola", "Classroom", 20),
                ("Tavolo Unico", "Boardroom", 14),
            ]
            for fn_it, fn_en, pax in fallback_names:
                disp = fn_it if is_it else fn_en
                layouts.append(
                    {
                        "id": None,
                        "name": disp,
                        "name_it": fn_it,
                        "name_en": fn_en,
                        "max_occupancy": pax,
                        "is_default": (fn_it == "a Platea" or fn_en == "Theater"),
                    }
                )
            default_layout_name = layouts[0]["name"]

        prev_b = self.layout_combo.blockSignals(True)
        try:
            self.layout_combo.clear()
            selected_index = -1
            for idx, lay in enumerate(layouts):
                self.layout_combo.addItem(lay["name"], lay)
                if prev_layout_id is not None and lay.get("id") == prev_layout_id:
                    selected_index = idx
                elif selected_index < 0 and preserve_custom and prev_text:
                    if (
                        lay["name"].lower() == prev_text.lower()
                        or lay["name_it"].lower() == prev_text.lower()
                        or lay["name_en"].lower() == prev_text.lower()
                    ):
                        selected_index = idx

            if selected_index >= 0:
                self.layout_combo.setCurrentIndex(selected_index)
            elif preserve_custom and prev_text:
                self.layout_combo.addItem(
                    prev_text,
                    {
                        "id": None,
                        "name": prev_text,
                        "name_it": prev_text,
                        "name_en": prev_text,
                        "max_occupancy": None,
                        "is_default": False,
                    },
                )
                self.layout_combo.setCurrentIndex(self.layout_combo.count() - 1)
            elif default_layout_name:
                idx = self.layout_combo.findText(default_layout_name)
                if idx >= 0:
                    self.layout_combo.setCurrentIndex(idx)
                else:
                    self.layout_combo.setCurrentIndex(0)
            else:
                self.layout_combo.setCurrentIndex(0)
        finally:
            self.layout_combo.blockSignals(prev_b)

    def refresh_catalog(
        self,
        session: Any,
        preserve_custom: bool = True,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Aggiorna e sincronizza catalogo (`refresh_catalog`) di `MeetingRowComponent`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            preserve_custom (bool): Parametro relativo a conservazione personalizzato (`preserve_custom`).
            catalog_snapshot (Optional[CatalogSnapshot]): Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        if catalog_snapshot is None:
            catalog_snapshot = CatalogSnapshot.load_remote(get_ui_lang_code())
        self._catalog_snapshot = catalog_snapshot
        curr_mr_id = self.meeting_combo.currentData()
        prev_b = self.meeting_combo.blockSignals(True)
        try:
            self.meeting_combo.clear()
            mr_items = catalog_snapshot.meeting_rooms
            for mr_id, mr_label in mr_items:
                self.meeting_combo.addItem(mr_label, mr_id)
            if curr_mr_id is not None:
                mr_idx = self.meeting_combo.findData(curr_mr_id)
                if mr_idx >= 0:
                    self.meeting_combo.setCurrentIndex(mr_idx)
        finally:
            self.meeting_combo.blockSignals(prev_b)
        self.populate_layouts(preserve_custom=preserve_custom, catalog_snapshot=catalog_snapshot)

    def connect_signals(self, on_change: Optional[Callable[[], None]] = None) -> None:
        """Esegue l'operazione di connessione segnali Qt (`connect_signals`) di `MeetingRowComponent`.

        Args:
            on_change (Optional[Callable[[], None]]): Parametro relativo a su modifica (`on_change`).
        """
        cb = on_change or self._on_change
        self.meeting_combo.currentIndexChanged.connect(self.on_meeting_selection_changed)
        self.date_edit.dateChanged.connect(self._on_start_date_changed)
        self.end_date_edit.dateChanged.connect(cb)
        self.duration_combo.currentTextChanged.connect(self._on_duration_changed)
        self.start_time_edit.timeChanged.connect(cb)
        self.end_time_edit.timeChanged.connect(cb)
        self.layout_combo.currentIndexChanged.connect(self.on_layout_selection_changed)
        self.pax_spin.valueChanged.connect(cb)
        self.net_rate_spin.valueChanged.connect(cb)
        self.vat_spin.valueChanged.connect(cb)
        self.qty_combo.currentTextChanged.connect(cb)
        self.stay_note_edit.textChanged.connect(cb)
        self.cleaning_note_edit.textChanged.connect(cb)
        self.meal_note_edit.textChanged.connect(cb)

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `MeetingRowComponent`."""
        for sig in (
            self.meeting_combo.currentIndexChanged,
            self.date_edit.dateChanged,
            self.end_date_edit.dateChanged,
            self.duration_combo.currentTextChanged,
            self.start_time_edit.timeChanged,
            self.end_time_edit.timeChanged,
            self.layout_combo.currentIndexChanged,
            self.layout_combo.currentTextChanged,
            self.pax_spin.valueChanged,
            self.net_rate_spin.valueChanged,
            self.vat_spin.valueChanged,
            self.qty_combo.currentTextChanged,
            self.stay_note_edit.textChanged,
            self.cleaning_note_edit.textChanged,
            self.meal_note_edit.textChanged,
        ):
            try:
                sig.disconnect()
            except TypeError:
                pass

    def load_from_model(
        self,
        dm: Any,
        doc_lang: str,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Carica e inizializza da modello (`load_from_model`) di `MeetingRowComponent`.

        Args:
            dm (Any): Parametro relativo a dm (`dm`).
            doc_lang (str): Parametro relativo a documento lingua (`doc_lang`).
            catalog_snapshot (Optional[CatalogSnapshot]): Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        if catalog_snapshot is not None:
            self._catalog_snapshot = catalog_snapshot
        self.disconnect_signals()
        if dm.meeting_room_id:
            idx = self.meeting_combo.findData(dm.meeting_room_id)
            if idx >= 0:
                self.meeting_combo.setCurrentIndex(idx)
        self.populate_layouts(preserve_custom=True, catalog_snapshot=catalog_snapshot)

        if dm.meeting_date:
            start_q = QDate(
                dm.meeting_date.year,
                dm.meeting_date.month,
                dm.meeting_date.day,
            )
            self.date_edit.setDate(start_q)
            self._last_start_qdate = QDate(start_q)
            end_d = getattr(dm, "meeting_end_date", None) or dm.meeting_date
            self.end_date_edit.setDate(QDate(end_d.year, end_d.month, end_d.day))
        if dm.duration_slot:
            self.duration_combo.setCurrentText(dm.duration_slot)
        eff_st, eff_et = infer_meeting_time_range(
            dm.duration_slot or "",
            str(getattr(dm, "start_time", "") or ""),
            str(getattr(dm, "end_time", "") or ""),
        )
        sh, sm = (int(p) for p in eff_st.split(":"))
        eh, em = (int(p) for p in eff_et.split(":"))
        self.start_time_edit.setTime(QTime(sh, sm))
        self.end_time_edit.setTime(QTime(eh, em))

        s_note = str(getattr(dm, "stay_note", "") or "")
        c_note = str(getattr(dm, "cleaning_note", "") or "")
        m_note = str(getattr(dm, "meal_note", "") or "")
        self.stay_note_edit.setText(s_note)
        self.cleaning_note_edit.setText(c_note)
        self.meal_note_edit.setText(m_note)
        if s_note or c_note or m_note:
            self.notes_toggle_btn.setChecked(True)
        if dm.layout:
            lay_idx = self.layout_combo.findText(dm.layout)
            if lay_idx >= 0:
                self.layout_combo.setCurrentIndex(lay_idx)
            else:
                self.layout_combo.addItem(
                    dm.layout,
                    {
                        "id": None,
                        "name": dm.layout,
                        "name_it": dm.layout,
                        "name_en": dm.layout,
                        "max_occupancy": None,
                        "is_default": False,
                    },
                )
                self.layout_combo.setCurrentIndex(self.layout_combo.count() - 1)
        if getattr(dm, "max_occupancy", None) and dm.max_occupancy > 0:
            self.pax_spin.setValue(int(dm.max_occupancy))
        elif dm.occupancy_details and "pax" in dm.occupancy_details:
            pax_match = re.search(r"(\d+)\s*pax", dm.occupancy_details)
            if pax_match:
                self.pax_spin.setValue(int(pax_match.group(1)))
        self.net_rate_spin.setValue(dm.net_rate)
        self.vat_spin.setValue(dm.vat_percentage)
        self.qty_combo.setCurrentText(str(dm.quantity))
        self.loaded_meeting_snapshot = {
            "meeting_room_id": dm.meeting_room_id,
            "lang": doc_lang,
            "name": dm.snapshot_meeting_room_name,
            "description": dm.snapshot_meeting_room_description,
            "pms_product_id": getattr(dm, "pms_product_id", None),
            "pms_charge_category_id": getattr(dm, "pms_charge_category_id", None),
            "pms_charge_category_name": getattr(dm, "pms_charge_category_name", ""),
            "pms_vat_id": getattr(dm, "pms_vat_id", None),
            "pms_description": getattr(dm, "pms_description", ""),
            "send_to_pms": bool(getattr(dm, "send_to_pms", False)),
            "pms_resource_type_id": getattr(dm, "pms_resource_type_id", None),
            "pms_resource_id": getattr(dm, "pms_resource_id", None),
            "pms_resource_code": getattr(dm, "pms_resource_code", ""),
            "pms_layout_id": getattr(dm, "pms_layout_id", None),
        }

    def to_domain(
        self, session: Any, lang: Language, **kwargs: Any
    ) -> MeetingRoomLineItem:
        """Esegue l'operazione di a dominio (`to_domain`) di `MeetingRowComponent`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            lang (Language): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            MeetingRoomLineItem: Istanza di `MeetingRoomLineItem` risultante dall'esecuzione.
        """
        mr_id = self.meeting_combo.currentData()
        mr_name = self.meeting_combo.currentText()
        mr_desc = ""
        meeting_snap = self.loaded_meeting_snapshot
        if (
            meeting_snap
            and meeting_snap.get("meeting_room_id") == mr_id
            and meeting_snap.get("lang") == lang.code
            and meeting_snap.get("name")
        ):
            mr_name = meeting_snap["name"]
            mr_desc = meeting_snap.get("description") or ""
        pms_product_id: Optional[str] = None
        pms_charge_category_id: Optional[str] = None
        pms_charge_category_name = ""
        pms_vat_id: Optional[str] = None
        pms_description = ""
        send_to_pms = False
        pms_resource_type_id: Optional[str] = None
        pms_resource_id: Optional[str] = None
        pms_resource_code = ""
        pms_layout_id: Optional[str] = None
        if mr_id:
            mr_obj = next(
                (m for m in CatalogHttpCache.get_items("meeting_rooms") if m.id == mr_id),
                None,
            )
            if mr_obj:
                if not (
                    meeting_snap
                    and meeting_snap.get("meeting_room_id") == mr_id
                    and meeting_snap.get("lang") == lang.code
                    and meeting_snap.get("name")
                ):
                    mr_name = mr_obj.get_localized("name", lang) or mr_name
                    mr_desc = mr_obj.get_localized("description", lang)
                pms_product_id = getattr(mr_obj, "pms_product_id", None)
                pms_charge_category_id = getattr(mr_obj, "pms_charge_category_id", None)
                pms_charge_category_name = str(getattr(mr_obj, "pms_charge_category_name", "") or "")
                pms_vat_id = getattr(mr_obj, "pms_vat_id", None)
                pms_description = str(getattr(mr_obj, "pms_description", "") or "")
                send_to_pms = bool(getattr(mr_obj, "send_to_pms", False))
                pms_resource_type_id = getattr(mr_obj, "pms_resource_type_id", None)
                pms_resource_id = getattr(mr_obj, "pms_resource_id", None)
                pms_resource_code = str(getattr(mr_obj, "pms_resource_code", "") or "")
        lay_data = self.layout_combo.currentData()
        if isinstance(lay_data, dict) and lay_data.get("pms_layout_id"):
            pms_layout_id = str(lay_data["pms_layout_id"]).strip()
        if meeting_snap and meeting_snap.get("meeting_room_id") == mr_id:
            if meeting_snap.get("pms_charge_category_id") or meeting_snap.get("pms_product_id") or meeting_snap.get("send_to_pms"):
                pms_product_id = meeting_snap.get("pms_product_id")
                pms_charge_category_id = meeting_snap.get("pms_charge_category_id")
                pms_charge_category_name = str(meeting_snap.get("pms_charge_category_name") or "")
                pms_vat_id = meeting_snap.get("pms_vat_id")
                pms_description = str(meeting_snap.get("pms_description") or "")
                send_to_pms = bool(meeting_snap.get("send_to_pms", False))
            if not pms_resource_id and meeting_snap.get("pms_resource_id"):
                pms_resource_type_id = meeting_snap.get("pms_resource_type_id")
                pms_resource_id = meeting_snap.get("pms_resource_id")
                pms_resource_code = str(meeting_snap.get("pms_resource_code") or "")
            if not pms_layout_id and meeting_snap.get("pms_layout_id"):
                pms_layout_id = meeting_snap.get("pms_layout_id")

        try:
            m_qty = int(self.qty_combo.currentText().strip())
        except (ValueError, TypeError):
            m_qty = 1

        pax_val = self.pax_spin.value()
        layout_val = self.layout_combo.currentText().strip()
        if not layout_val:
            occupancy_txt = f"{pax_val} pax"
        else:
            low = layout_val.lower()
            if "pax" in low:
                occupancy_txt = layout_val
            elif (
                low.startswith("dispost")
                or low.startswith("con disposizione")
                or low.startswith("in ")
            ):
                occupancy_txt = f"{pax_val} pax {layout_val}"
            elif low.startswith("disposizione "):
                sub = layout_val[len("disposizione ") :].strip()
                occupancy_txt = f"{pax_val} pax disposti {sub}"
            elif low.startswith("a ") or low.startswith("ad "):
                occupancy_txt = f"{pax_val} pax disposti {layout_val}"
            else:
                if lang.code != "IT":
                    occupancy_txt = f"{pax_val} pax ({layout_val} style)"
                else:
                    occupancy_txt = f"{pax_val} pax disposti a {layout_val}"

        start_py = self.date_edit.date().toPyDate()
        end_py = self.end_date_edit.date().toPyDate()
        if end_py < start_py:
            end_py = start_py

        return MeetingRoomLineItem(
            meeting_room_id=mr_id,
            quantity=max(1, m_qty),
            net_rate=self.net_rate_spin.value(),
            vat_percentage=self.vat_spin.value(),
            snapshot_meeting_room_name=mr_name,
            duration_slot=self.duration_combo.currentText().strip(),
            layout=layout_val,
            occupancy_details=occupancy_txt,
            meeting_date=start_py,
            snapshot_meeting_room_description=mr_desc,
            max_occupancy=pax_val,
            pms_product_id=pms_product_id,
            pms_charge_category_id=pms_charge_category_id,
            pms_charge_category_name=pms_charge_category_name,
            pms_vat_id=pms_vat_id,
            pms_description=pms_description or mr_name,
            send_to_pms=send_to_pms,
            meeting_end_date=end_py if end_py != start_py else None,
            start_time=self.start_time_edit.time().toString("HH:mm"),
            end_time=self.end_time_edit.time().toString("HH:mm"),
            stay_note=self.stay_note_edit.text().strip(),
            cleaning_note=self.cleaning_note_edit.text().strip(),
            meal_note=self.meal_note_edit.text().strip(),
            pms_resource_type_id=pms_resource_type_id,
            pms_resource_id=pms_resource_id,
            pms_resource_code=pms_resource_code,
            pms_layout_id=pms_layout_id,
        )
