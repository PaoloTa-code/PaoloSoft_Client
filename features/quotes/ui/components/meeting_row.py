"""Modulo `features/quotes/ui/components/meeting_row.py` dedicato a sala meeting riga (del modulo Preventivi e Conferme)."""
import re
from typing import Any, Callable, Optional
from PyQt6.QtCore import Qt, QDate
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QPushButton,
    QSpinBox,
)

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from core.paths import resource_path
from features.quotes.domain.line_items import MeetingRoomLineItem
from features.quotes.domain.value_objects import Language
from features.quotes.ui.components.base import GeneratorRowComponent
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot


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
        row_widget = QGroupBox("Meeting Room / Sala")
        super().__init__(row_widget)
        self._get_lang = get_lang_callable
        self._on_change = on_change
        self._on_remove = on_remove
        self._catalog_snapshot: Optional[CatalogSnapshot] = catalog_snapshot
        self.loaded_meeting_snapshot: Optional[dict[str, Any]] = None

        row_layout = QFormLayout()
        row_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        row_layout.setFormAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )

        self.meeting_combo = QComboBox()
        if catalog_snapshot is None and is_http_thin_client():
            catalog_snapshot = CatalogSnapshot.load_remote(get_ui_lang_code())
            self._catalog_snapshot = catalog_snapshot
        if catalog_snapshot is not None:
            for mr_id, mr_label in catalog_snapshot.meeting_rooms:
                self.meeting_combo.addItem(mr_label, mr_id)
        else:
            from core.db.engine import get_session
            from features.quotes.persistence.models import MeetingRoom

            session = get_session()
            try:
                for mr in (
                    session.query(MeetingRoom)
                    .order_by(MeetingRoom.sort_order.asc(), MeetingRoom.id.asc())
                    .all()
                ):
                    self.meeting_combo.addItem(mr.get_localized("name", get_ui_lang_code()), mr.id)
            finally:
                session.close()

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_edit.setDate(default_date)
        self.date_edit.setMaximumWidth(130)

        self.duration_combo = QComboBox()
        self.duration_combo.setEditable(True)
        self.duration_combo.addItems(
            [
                "Half Day Pomeridiano (4 ore)",
                "Half Day Mattina (4 ore)",
                "Full Day (8 ore)",
            ]
        )

        self.layout_combo = QComboBox()

        self.pax_spin = QSpinBox()
        self.pax_spin.setMaximum(1000)
        self.pax_spin.setValue(30)

        self.net_rate_spin = QDoubleSpinBox()
        self.net_rate_spin.setMaximum(100000.0)
        self.net_rate_spin.setDecimals(2)
        self.net_rate_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.net_rate_spin.setValue(400.0)

        self.vat_spin = QDoubleSpinBox()
        self.vat_spin.setMaximum(100.0)
        self.vat_spin.setDecimals(1)
        self.vat_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.vat_spin.setValue(22.0)

        self.qty_combo = QComboBox()
        self.qty_combo.setEditable(True)
        self.qty_combo.addItems([str(i) for i in range(1, 21)])
        self.qty_combo.setCurrentText("1")

        self.remove_btn = QPushButton(self.tr("Remove Meeting Room"))
        self.remove_btn.setIcon(QIcon(resource_path("assets/icons/trash.svg")))
        self.remove_btn.clicked.connect(lambda: self._on_remove(self))

        row_layout.addRow(self.tr("Sala:"), self.meeting_combo)
        row_layout.addRow(self.tr("Data:"), self.date_edit)
        row_layout.addRow(self.tr("Durata:"), self.duration_combo)
        row_layout.addRow(self.tr("Disposizione / Layout:"), self.layout_combo)
        row_layout.addRow(self.tr("Max Pax / Occupazione:"), self.pax_spin)
        row_layout.addRow(self.tr("Tariffa Netta (€):"), self.net_rate_spin)
        row_layout.addRow(self.tr("IVA (%):"), self.vat_spin)
        row_layout.addRow(self.tr("Qt.:"), self.qty_combo)
        row_layout.addRow("", self.remove_btn)
        row_widget.setLayout(row_layout)

    def on_meeting_selection_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a sala meeting selezione modificato (`on_meeting_selection_changed`) di `MeetingRowComponent`.
        """
        mr_id = self.meeting_combo.currentData()
        if mr_id:
            if is_http_thin_client():
                mr_obj = next(
                    (m for m in CatalogHttpCache.get_items("meeting_rooms") if m.id == mr_id),
                    None,
                )
                if mr_obj and mr_obj.default_net_rate is not None:
                    self.net_rate_spin.setValue(mr_obj.default_net_rate)
            else:
                from core.db.engine import get_session
                from features.quotes.persistence.models import MeetingRoom

                s = get_session()
                try:
                    mr_obj = s.get(MeetingRoom, mr_id)
                    if mr_obj and mr_obj.default_net_rate is not None:
                        self.net_rate_spin.setValue(mr_obj.default_net_rate)
                finally:
                    s.close()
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
        if eff_snap is None and is_http_thin_client():
            eff_snap = CatalogSnapshot.load_remote(lang)

        if mr_id:
            if eff_snap is not None:
                layouts, default_layout_name = eff_snap.get_meeting_layouts(mr_id, lang)
            else:
                from core.db.engine import get_session
                from features.quotes.persistence.models import MeetingRoomLayout

                s = get_session()
                try:
                    db_layouts = (
                        s.query(MeetingRoomLayout)
                        .filter_by(meeting_room_id=mr_id)
                        .order_by(
                            MeetingRoomLayout.sort_order.asc(),
                            MeetingRoomLayout.id.asc(),
                        )
                        .all()
                    )
                    for lay in db_layouts:
                        display_name = lay.get_localized("name", lang)
                        name_it = lay.get_raw_localized("name", "IT") or display_name
                        name_en = lay.get_raw_localized("name", "EN") or display_name
                        l_dict = {
                            "id": lay.id,
                            "name": display_name,
                            "name_it": name_it,
                            "name_en": name_en,
                            "max_occupancy": lay.max_occupancy or 30,
                            "is_default": lay.is_default,
                        }
                        layouts.append(l_dict)
                        if lay.is_default:
                            default_layout_name = display_name
                finally:
                    s.close()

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
        if catalog_snapshot is None and (session is None or is_http_thin_client()):
            catalog_snapshot = CatalogSnapshot.load_remote(get_ui_lang_code())
        if catalog_snapshot is not None:
            self._catalog_snapshot = catalog_snapshot
        curr_mr_id = self.meeting_combo.currentData()
        prev_b = self.meeting_combo.blockSignals(True)
        try:
            self.meeting_combo.clear()
            if catalog_snapshot is not None:
                mr_items = catalog_snapshot.meeting_rooms
            else:
                from features.quotes.persistence.models import MeetingRoom

                mr_items = [
                    (mr.id, mr.get_localized("name", get_ui_lang_code()))
                    for mr in session.query(MeetingRoom)
                    .order_by(MeetingRoom.sort_order.asc(), MeetingRoom.id.asc())
                    .all()
                ]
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
        self.date_edit.dateChanged.connect(cb)
        self.duration_combo.currentTextChanged.connect(cb)
        self.layout_combo.currentIndexChanged.connect(self.on_layout_selection_changed)
        self.pax_spin.valueChanged.connect(cb)
        self.net_rate_spin.valueChanged.connect(cb)
        self.vat_spin.valueChanged.connect(cb)
        self.qty_combo.currentTextChanged.connect(cb)

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `MeetingRowComponent`."""
        for sig in (
            self.meeting_combo.currentIndexChanged,
            self.date_edit.dateChanged,
            self.duration_combo.currentTextChanged,
            self.layout_combo.currentIndexChanged,
            self.layout_combo.currentTextChanged,
            self.pax_spin.valueChanged,
            self.net_rate_spin.valueChanged,
            self.vat_spin.valueChanged,
            self.qty_combo.currentTextChanged,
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
            self.date_edit.setDate(
                QDate(
                    dm.meeting_date.year,
                    dm.meeting_date.month,
                    dm.meeting_date.day,
                )
            )
        if dm.duration_slot:
            self.duration_combo.setCurrentText(dm.duration_slot)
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
        elif mr_id:
            if session is None or is_http_thin_client():
                mr_obj = next(
                    (m for m in CatalogHttpCache.get_items("meeting_rooms") if m.id == mr_id),
                    None,
                )
            else:
                from features.quotes.persistence.models import MeetingRoom

                mr_obj = session.get(MeetingRoom, mr_id)
            if mr_obj:
                mr_name = mr_obj.get_localized("name", lang) or mr_name
                mr_desc = mr_obj.get_localized("description", lang)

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

        return MeetingRoomLineItem(
            meeting_room_id=mr_id,
            quantity=max(1, m_qty),
            net_rate=self.net_rate_spin.value(),
            vat_percentage=self.vat_spin.value(),
            snapshot_meeting_room_name=mr_name,
            duration_slot=self.duration_combo.currentText().strip(),
            layout=layout_val,
            occupancy_details=occupancy_txt,
            meeting_date=self.date_edit.date().toPyDate(),
            snapshot_meeting_room_description=mr_desc,
            max_occupancy=pax_val,
        )
