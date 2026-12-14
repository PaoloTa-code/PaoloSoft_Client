"""Modulo `features/quotes/ui/components/room_row.py` dedicato a camera riga (del modulo Preventivi e Conferme)."""
from datetime import date, timedelta
from typing import Any, Callable, Optional
from PyQt6.QtCore import Qt, QDate
from PyQt6.QtGui import QIcon, QIntValidator
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from core.paths import resource_path
from features.quotes.domain.enums import RateType
from features.quotes.domain.line_items import RoomLineItem
from features.quotes.domain.modes import WorkflowMode
from features.quotes.domain.value_objects import Language, PartyComposition, StayPeriod
from features.quotes.ui.components.base import GeneratorRowComponent
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot


class RoomRowComponent(GeneratorRowComponent):
    """Componente grafico PyQt6 `RoomRowComponent` dedicato a camera riga componente (del modulo Preventivi e Conferme).

    Attributes:
        _mode: Parametro relativo a modalità (`_mode`).
        _on_change: Parametro relativo a su modifica (`_on_change`).
        _on_remove: Parametro relativo a su rimozione (`_on_remove`).
        _on_fetch_web: Parametro relativo a su recupero web (`_on_fetch_web`).
        loaded_room_snapshot (Optional[dict[str, Any]]): Parametro relativo a caricato camera snapshot (`loaded_room_snapshot`).
        loaded_board_snapshot (Optional[dict[str, Any]]): Parametro relativo a caricato trattamento snapshot (`loaded_board_snapshot`).
        loaded_rate_plan_snapshot (Optional[dict[str, Any]]): Parametro relativo a caricato tariffa piano tariffario snapshot (`loaded_rate_plan_snapshot`).
        room_combo: Parametro relativo a camera menu a tendina (`room_combo`).
        qty_combo: Parametro relativo a quantità menu a tendina (`qty_combo`).
        adults_combo: Parametro relativo a adulti menu a tendina (`adults_combo`).
        children_combo: Parametro relativo a bambini menu a tendina (`children_combo`).
        infants_combo: Parametro relativo a neonati menu a tendina (`infants_combo`).
    """

    def __init__(
        self,
        default_cin: QDate,
        default_cout: QDate,
        mode: WorkflowMode,
        on_change: Callable[[], None],
        on_remove: Callable[["RoomRowComponent"], None],
        on_fetch_web: Optional[Callable[["RoomRowComponent"], None]] = None,
    ) -> None:
        """Inizializza una nuova istanza di `RoomRowComponent` configurando lo stato interno e le dipendenze.

        Args:
            default_cin (QDate): Parametro relativo a predefinito cin (`default_cin`).
            default_cout (QDate): Parametro relativo a predefinito cout (`default_cout`).
            mode (WorkflowMode): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
            on_change (Callable[[], None]): Parametro relativo a su modifica (`on_change`).
            on_remove (Callable[['RoomRowComponent'], None]): Parametro relativo a su rimozione (`on_remove`).
            on_fetch_web (Optional[Callable[['RoomRowComponent'], None]]): Parametro relativo a su recupero web (`on_fetch_web`).
        """
        row_widget = QGroupBox("Room")
        super().__init__(row_widget)
        self._mode = mode
        self._on_change = on_change
        self._on_remove = on_remove
        self._on_fetch_web = on_fetch_web
        self.loaded_room_snapshot: Optional[dict[str, Any]] = None
        self.loaded_board_snapshot: Optional[dict[str, Any]] = None
        self.loaded_rate_plan_snapshot: Optional[dict[str, Any]] = None
        self._inherited_rate_plan_name: Optional[str] = None
        self._daily_prices_enabled: bool = False
        self._daily_prices_map: dict[str, float] = {}
        self._daily_spinboxes: dict[str, QDoubleSpinBox] = {}
        self._connected_change_cb: Optional[Callable[[], None]] = on_change

        row_layout = QFormLayout()
        row_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        row_layout.setFormAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        )

        self.room_combo = QComboBox()
        self.qty_combo = QComboBox()
        self.qty_combo.setEditable(True)
        self.qty_combo.addItems([str(i) for i in range(1, 51)])
        if self.qty_combo.lineEdit() is not None:
            self.qty_combo.lineEdit().setValidator(QIntValidator(1, 999, self.qty_combo))
        self.qty_combo.setCurrentText("1")

        self.adults_combo = QComboBox()
        self.adults_combo.addItems([str(i) for i in range(0, 21)])
        self.adults_combo.setCurrentText("2")

        self.children_combo = QComboBox()
        self.children_combo.addItems([str(i) for i in range(0, 11)])
        self.children_combo.setCurrentText("0")

        self.infants_combo = QComboBox()
        self.infants_combo.addItems([str(i) for i in range(0, 11)])
        self.infants_combo.setCurrentText("0")

        self.rate_plan_combo = QComboBox()
        self.board_combo = QComboBox()
        self.price_spin = QDoubleSpinBox()
        self.price_spin.setMaximum(100000)
        self.price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.price_spin.setValue(0.0)

        self.complimentary_check = QCheckBox(self.tr("Gratuità / Omaggio (FOC)"))
        self.complimentary_check.setToolTip(
            self.tr("Camera omaggio (es. autista/accompagnatore): prezzo 0,00 € senza avviso di prezzo a zero.")
        )
        self.complimentary_check.toggled.connect(self._on_complimentary_toggled)

        self.rate_type_combo = QComboBox()
        self.rate_type_combo.addItem(self.tr("Per Stay"), "PER_STAY")
        self.rate_type_combo.addItem(self.tr("Per Night"), "PER_NIGHT")
        target_idx = self.rate_type_combo.findData(mode.default_room_rate_code)
        if target_idx >= 0:
            self.rate_type_combo.setCurrentIndex(target_idx)

        # Room Stay Dates & Online Web Retrieval
        self.custom_dates_check = QCheckBox(self.tr("Date personalizzate camera"))
        self.custom_dates_check.setVisible(False)
        self.custom_dates_check.setChecked(True)

        self.check_in_edit = QDateEdit()
        self.check_in_edit.setCalendarPopup(True)
        self.check_in_edit.setDisplayFormat("dd/MM/yyyy")
        self.check_in_edit.setDate(default_cin)
        self.check_in_edit.setMinimumHeight(28)
        self.check_in_edit.setMaximumWidth(130)
        self.check_in_edit.setToolTip(self.tr("Check-in camera"))

        self.check_out_edit = QDateEdit()
        self.check_out_edit.setCalendarPopup(True)
        self.check_out_edit.setDisplayFormat("dd/MM/yyyy")
        self.check_out_edit.setDate(default_cout)
        self.check_out_edit.setMinimumHeight(28)
        self.check_out_edit.setMaximumWidth(130)
        self.check_out_edit.setToolTip(self.tr("Check-out camera"))

        self.check_in_edit.dateChanged.connect(self._on_room_cin_changed)
        self.check_out_edit.dateChanged.connect(self._on_room_cout_changed)

        self.daily_rates_toggle_btn = QPushButton(self.tr("📅 Tariffe per notte ▼"))
        self.daily_rates_toggle_btn.setCheckable(True)
        self.daily_rates_toggle_btn.setChecked(False)
        self.daily_rates_toggle_btn.setStyleSheet(
            "QPushButton { text-align: left; background-color: #f8fafc; border: 1px solid #cbd5e1; "
            "border-radius: 4px; padding: 4px 8px; font-weight: 500; font-size: 11px; color: #334155; } "
            "QPushButton:checked { background-color: #e0f2fe; border-color: #0284c7; color: #0369a1; font-weight: bold; }"
        )
        self.daily_rates_toggle_btn.setToolTip(
            self.tr("Imposta o visualizza tariffe diverse giorno per giorno per ciascuna notte del soggiorno")
        )
        self.daily_rates_toggle_btn.clicked.connect(self._toggle_daily_rates_panel)

        self.daily_rates_container = QWidget()
        self.daily_rates_container.setStyleSheet(
            "QWidget { background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 5px; }"
        )
        daily_outer = QVBoxLayout(self.daily_rates_container)
        daily_outer.setContentsMargins(8, 6, 8, 6)
        daily_outer.setSpacing(6)

        self._daily_form_host = QWidget()
        self._daily_form_host.setStyleSheet("QWidget { border: none; background: transparent; }")
        self._daily_form_layout = QFormLayout(self._daily_form_host)
        self._daily_form_layout.setContentsMargins(0, 0, 0, 0)
        self._daily_form_layout.setSpacing(4)
        daily_outer.addWidget(self._daily_form_host)

        daily_footer = QHBoxLayout()
        daily_footer.setContentsMargins(0, 2, 0, 0)
        daily_footer.setSpacing(6)
        self.daily_rates_sum_lbl = QLabel("")
        self.daily_rates_sum_lbl.setStyleSheet(
            "border: none; background: transparent; font-size: 11px; font-weight: 600; color: #0369a1;"
        )
        daily_footer.addWidget(self.daily_rates_sum_lbl, 1)

        self.daily_rates_uniform_btn = QPushButton(self.tr("Rendi uniforme"))
        self.daily_rates_uniform_btn.setToolTip(
            self.tr("Torna a una singola tariffa uniforme per tutte le notti")
        )
        self.daily_rates_uniform_btn.setStyleSheet(
            "QPushButton { background-color: #ffffff; border: 1px solid #cbd5e1; border-radius: 4px; "
            "padding: 2px 8px; font-size: 11px; color: #475569; } "
            "QPushButton:hover { background-color: #e2e8f0; color: #0f172a; }"
        )
        self.daily_rates_uniform_btn.clicked.connect(lambda: self.clear_daily_prices(emit_change=True))
        daily_footer.addWidget(self.daily_rates_uniform_btn)
        daily_outer.addLayout(daily_footer)
        self.daily_rates_container.setVisible(False)

        self.line_total_lbl = QLabel("0.00 €")
        self.line_total_lbl.setStyleSheet("font-weight: bold; color: #0056b3; font-size: 11pt;")

        self.fetch_web_btn = QPushButton(self.tr("Recupera dal Web"))
        self.fetch_web_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
        self.fetch_web_btn.setToolTip(
            self.tr("Recupera tariffe live e disponibilità dal booking engine online per questa camera")
        )
        self.fetch_web_btn.clicked.connect(lambda: self._on_fetch_web(self) if self._on_fetch_web else None)
        self.fetch_web_btn.setVisible(mode.supports_web_retrieval)
        self.fetch_web_btn.setMinimumHeight(32)
        self.fetch_web_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self.custom_dates_widget = self.widget

        self.remove_btn = QPushButton(self.tr("Remove Room"))
        self.remove_btn.setIcon(QIcon(resource_path("assets/icons/trash.svg")))
        self.remove_btn.clicked.connect(lambda: self._on_remove(self))
        self.remove_btn.setMinimumHeight(28)
        self.remove_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        row_layout.addRow(self.tr("Type:"), self.room_combo)
        row_layout.addRow(self.tr("Rate Plan:"), self.rate_plan_combo)
        row_layout.addRow(self.tr("Qty:"), self.qty_combo)
        row_layout.addRow(self.tr("Adults (10+):"), self.adults_combo)
        row_layout.addRow(self.tr("Children (4-9):"), self.children_combo)
        row_layout.addRow(self.tr("Infants (0-3):"), self.infants_combo)
        row_layout.addRow(self.tr("Board:"), self.board_combo)
        row_layout.addRow(self.tr("Price:"), self.price_spin)
        row_layout.addRow("", self.complimentary_check)
        row_layout.addRow(self.tr("Rate:"), self.rate_type_combo)
        row_layout.addRow(self.tr("Check-in:"), self.check_in_edit)
        row_layout.addRow(self.tr("Check-out:"), self.check_out_edit)
        row_layout.addRow(self.daily_rates_toggle_btn)
        row_layout.addRow(self.daily_rates_container)
        row_layout.addRow(self.tr("Total:"), self.line_total_lbl)
        self.notes_toggle_btn = QPushButton(self.tr("📝 Note PMS Camera ▼"))
        self.notes_toggle_btn.setCheckable(True)
        self.notes_toggle_btn.setChecked(False)
        self.notes_toggle_btn.setStyleSheet(
            "QPushButton { text-align: left; background-color: #f8fafc; border: 1px solid #cbd5e1; "
            "border-radius: 4px; padding: 4px 8px; font-weight: 500; font-size: 11px; color: #334155; } "
            "QPushButton:checked { background-color: #e0f2fe; border-color: #0284c7; color: #0369a1; font-weight: bold; }"
        )
        self.notes_toggle_btn.clicked.connect(self._toggle_notes_visibility)

        self.notes_container = QWidget()
        notes_form = QFormLayout(self.notes_container)
        notes_form.setContentsMargins(4, 4, 4, 4)
        notes_form.setSpacing(6)
        self.stay_note_edit = QLineEdit()
        self.stay_note_edit.setPlaceholderText(self.tr("Nota Soggiorno (es. Letto matrimoniale, culla, late check-in)"))
        self.cleaning_note_edit = QLineEdit()
        self.cleaning_note_edit.setPlaceholderText(self.tr("Nota pulizia (es. Biancheria anallergica, cambio extra)"))
        self.meal_note_edit = QLineEdit()
        self.meal_note_edit.setPlaceholderText(self.tr("Nota pasti (es. Celiachia, colazione anticipata)"))
        for _note_ed in (self.stay_note_edit, self.cleaning_note_edit, self.meal_note_edit):
            _note_ed.setMinimumHeight(28)
            _note_ed.setStyleSheet(
                "QLineEdit { font-size: 12px; padding: 3px 6px; border: 1px solid #cbd5e1; "
                "border-radius: 4px; background: #ffffff; } "
                "QLineEdit:focus { border-color: #0284c7; }"
            )
        notes_form.addRow(self.tr("Soggiorno:"), self.stay_note_edit)
        notes_form.addRow(self.tr("Pulizia:"), self.cleaning_note_edit)
        notes_form.addRow(self.tr("Pasti:"), self.meal_note_edit)
        self.notes_container.setVisible(False)

        row_layout.addRow(self.notes_toggle_btn)
        row_layout.addRow(self.notes_container)
        row_layout.addRow(self.fetch_web_btn)
        row_layout.addRow(self.remove_btn)
        row_widget.setLayout(row_layout)

    def _toggle_notes_visibility(self, checked: bool) -> None:
        """Esegue l'operazione di commutazione note visibility (`_toggle_notes_visibility`) di `RoomRowComponent`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        self.notes_container.setVisible(checked)
        self._update_notes_button_text()

    def _update_notes_button_text(self) -> None:
        """Aggiorna e sincronizza note pulsante testo (`_update_notes_button_text`) di `RoomRowComponent`."""
        has_content = bool(
            self.stay_note_edit.text().strip()
            or self.cleaning_note_edit.text().strip()
            or self.meal_note_edit.text().strip()
        )
        arrow = "▲" if self.notes_container.isVisible() else "▼"
        status = f" ({self.tr('compilate')})" if has_content else ""
        self.notes_toggle_btn.setText(f"📝 {self.tr('Note PMS Camera')}{status} {arrow}")

    def _set_notes_expanded(self, expanded: bool) -> None:
        """Imposta e aggiorna note expanded (`_set_notes_expanded`) di `RoomRowComponent`.

        Args:
            expanded (bool): Parametro relativo a expanded (`expanded`).
        """
        self.notes_toggle_btn.setChecked(expanded)
        self.notes_container.setVisible(expanded)
        self._update_notes_button_text()

    def set_title(self, title: str) -> None:
        """Imposta e aggiorna titolo (`set_title`) di `RoomRowComponent`.

        Args:
            title (str): Parametro relativo a titolo (`title`).
        """
        if isinstance(self.widget, QGroupBox):
            self.widget.setTitle(title)

    def _on_complimentary_toggled(self, checked: bool) -> None:
        """Gestisce attivazione/disattivazione della modalità Gratuità (FOC) sulla camera (`_on_complimentary_toggled`).

        Args:
            checked (bool): `True` se la camera è gratuita (FOC).
        """
        self.price_spin.setEnabled((not checked) and (not self._daily_prices_enabled))
        self.rate_type_combo.setEnabled((not checked) and (not self._daily_prices_enabled))
        self.daily_rates_toggle_btn.setEnabled(not checked)
        self.daily_rates_container.setEnabled(not checked)
        if checked:
            prev_b = self.price_spin.blockSignals(True)
            try:
                self.price_spin.setValue(0.0)
            finally:
                self.price_spin.blockSignals(prev_b)
        elif self._daily_prices_enabled:
            self._sync_price_spin_from_daily()
        self.update_line_total_display()

    @property
    def has_daily_prices_enabled(self) -> bool:
        """Indica se la modalità tariffe per notte è attiva sulla riga camera (`has_daily_prices_enabled`).

        Returns:
            bool: `True` se il pannello tariffe giornaliere è attivo.
        """
        return bool(self._daily_prices_enabled)

    @property
    def has_variable_daily_prices(self) -> bool:
        """Indica se le tariffe giornaliere attive variano tra una notte e l'altra (`has_variable_daily_prices`).

        Returns:
            bool: `True` se non è omaggio e contiene almeno due tariffe distinte al centesimo.
        """
        if self.is_complimentary or not self._daily_prices_enabled:
            return False
        pairs = self.get_daily_prices()
        if len(pairs) < 2:
            return False
        return len({int(round(p * 100)) for _, p in pairs}) > 1

    def _expected_night_dates(self) -> list[date]:
        """Restituisce l'elenco ordinato delle notti `[check_in, check_out)` della camera (`_expected_night_dates`).

        Returns:
            list[date]: Elenco di almeno 1 data corrispondente alle notti del soggiorno.
        """
        cin = self.check_in_edit.date().toPyDate()
        cout = self.check_out_edit.date().toPyDate()
        nights = max(1, (cout - cin).days)
        return [cin + timedelta(days=offset) for offset in range(nights)]

    def _default_seed_night_price(self) -> float:
        """Calcola il prezzo iniziale per notte quando si attiva manualmente il pannello giornaliero (`_default_seed_night_price`).

        Returns:
            float: Tariffa unitaria per singola notte in Euro.
        """
        if self.is_complimentary:
            return 0.0
        nights = max(1, len(self._expected_night_dates()))
        rate_code = self.rate_type_combo.currentData() or "PER_STAY"
        val = float(self.price_spin.value())
        if rate_code == "PER_NIGHT":
            return round(val, 2)
        return round(val / nights, 2)

    def _rebuild_daily_spinboxes(self) -> None:
        """Ricostruisce i campi numerici per ogni notte nell'intervallo corrente preservando i prezzi noti (`_rebuild_daily_spinboxes`)."""
        while self._daily_form_layout.rowCount() > 0:
            self._daily_form_layout.removeRow(0)
        self._daily_spinboxes.clear()

        expected = self._expected_night_dates()
        fallback_val = 0.0
        if self._daily_prices_map:
            last_known_key = sorted(self._daily_prices_map.keys())[-1]
            fallback_val = float(self._daily_prices_map[last_known_key])
        else:
            fallback_val = self._default_seed_night_price()

        new_map: dict[str, float] = {}
        day_names = ("Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom")
        for d in expected:
            d_iso = d.isoformat()
            price_val = round(float(self._daily_prices_map.get(d_iso, fallback_val)), 2)
            new_map[d_iso] = price_val
            spin = QDoubleSpinBox()
            spin.setRange(0.0, 100000.0)
            spin.setDecimals(2)
            spin.setSuffix(" €")
            spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
            spin.setAlignment(Qt.AlignmentFlag.AlignRight)
            spin.setFixedWidth(105)
            spin.setStyleSheet(
                "QDoubleSpinBox { background-color: #ffffff; border: 1px solid #cbd5e1; "
                "border-radius: 4px; padding: 2px 6px; font-size: 12px; }"
            )
            spin.setValue(price_val)
            spin.valueChanged.connect(lambda val, key=d_iso: self._on_daily_spin_changed(key, val))
            self._daily_spinboxes[d_iso] = spin
            lbl = QLabel(f"{d.strftime('%d/%m/%Y')} ({day_names[d.weekday()]})")
            lbl.setStyleSheet("border: none; background: transparent; font-size: 11px; color: #334155;")
            self._daily_form_layout.addRow(lbl, spin)

        self._daily_prices_map = new_map
        self._sync_price_spin_from_daily()
        self._update_daily_rates_button_text()

    def _on_daily_spin_changed(self, day_iso: str, value: float) -> None:
        """Aggiorna il prezzo della singola notte modificata e ricalcola totale e anteprima (`_on_daily_spin_changed`).

        Args:
            day_iso (str): Data ISO `'YYYY-MM-DD'` della notte modificata.
            value (float): Nuovo importo in Euro.
        """
        self._daily_prices_map[day_iso] = round(max(0.0, float(value)), 2)
        self._sync_price_spin_from_daily()
        self._update_daily_rates_button_text()
        self.update_line_total_display()
        if self._connected_change_cb is not None:
            self._connected_change_cb()

    def _sync_price_spin_from_daily(self) -> None:
        """Sincronizza `price_spin`, `rate_type_combo` e l'etichetta somma del pannello giornaliero (`_sync_price_spin_from_daily`)."""
        per_room_sum = round(sum(self._daily_prices_map.values()), 2)
        prev_p = self.price_spin.blockSignals(True)
        prev_r = self.rate_type_combo.blockSignals(True)
        try:
            self.price_spin.setValue(0.0 if self.is_complimentary else per_room_sum)
            stay_idx = self.rate_type_combo.findData("PER_STAY")
            if stay_idx >= 0:
                self.rate_type_combo.setCurrentIndex(stay_idx)
        finally:
            self.price_spin.blockSignals(prev_p)
            self.rate_type_combo.blockSignals(prev_r)
        self.price_spin.setEnabled(False)
        self.price_spin.setToolTip(
            self.tr("Totale soggiorno calcolato dalle tariffe per notte. Modifica i singoli giorni sotto o clicca 'Rendi uniforme'.")
        )
        self.rate_type_combo.setEnabled(False)
        nights_cnt = len(self._daily_prices_map)
        self.daily_rates_sum_lbl.setText(
            self.tr("Somma ({n} notti): {tot:,.2f} € / camera").format(n=nights_cnt, tot=per_room_sum)
        )

    def _update_daily_rates_button_text(self) -> None:
        """Aggiorna etichetta e badge del pulsante espandibile 'Tariffe per notte' (`_update_daily_rates_button_text`)."""
        arrow = "▲" if self.daily_rates_container.isVisible() else "▼"
        if self._daily_prices_enabled and self._daily_prices_map:
            n = len(self._daily_prices_map)
            status = (
                self.tr("variabili · {n} notti").format(n=n)
                if self.has_variable_daily_prices
                else self.tr("{n} notti").format(n=n)
            )
            self.daily_rates_toggle_btn.setText(f"📅 {self.tr('Tariffe per notte')} ({status}) {arrow}")
        else:
            self.daily_rates_toggle_btn.setText(f"📅 {self.tr('Tariffe per notte')} {arrow}")

    def _toggle_daily_rates_panel(self, checked: bool) -> None:
        """Mostra o nasconde il pannello 'Tariffe per notte', attivandolo alla prima apertura (`_toggle_daily_rates_panel`).

        Args:
            checked (bool): Stato espanso del pannello.
        """
        if checked and not self._daily_prices_enabled:
            self._daily_prices_enabled = True
            self._daily_prices_map = {}
            self._rebuild_daily_spinboxes()
            self.update_line_total_display()
            if self._connected_change_cb is not None:
                self._connected_change_cb()
        self.daily_rates_container.setVisible(checked)
        self._update_daily_rates_button_text()

    def set_daily_prices(
        self,
        daily_prices: Any,
        *,
        auto_expand: bool = True,
    ) -> None:
        """Attiva la modalità tariffe giornaliere popolando i prezzi notte per notte (`set_daily_prices`).

        Args:
            daily_prices (Any): Sequenza di coppie `(iso_day, eur)` o dizionari `{"day": ..., "price": ...}`.
            auto_expand (bool): Se `True`, espande visivamente il pannello nella scheda camera.
        """
        parsed: dict[str, float] = {}
        items = daily_prices.items() if isinstance(daily_prices, dict) else (daily_prices or ())
        for item in items:
            d_raw: Any = None
            p_raw: Any = None
            if isinstance(item, dict):
                d_raw = item.get("day") or item.get("date")
                p_raw = item.get("price") if "price" in item else item.get("price_eur")
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                d_raw, p_raw = item[0], item[1]
            if d_raw is None or p_raw is None:
                continue
            d_iso = d_raw.isoformat() if isinstance(d_raw, date) else str(d_raw).strip()[:10]
            try:
                date.fromisoformat(d_iso)
                parsed[d_iso] = round(max(0.0, float(p_raw)), 2)
            except (TypeError, ValueError):
                continue

        if not parsed:
            self.clear_daily_prices(emit_change=False)
            return

        self._daily_prices_enabled = True
        self._daily_prices_map = parsed
        self._rebuild_daily_spinboxes()
        self.daily_rates_toggle_btn.setChecked(auto_expand)
        self.daily_rates_container.setVisible(auto_expand)
        self._update_daily_rates_button_text()
        self.update_line_total_display()

    def clear_daily_prices(
        self,
        *,
        uniform_price: Optional[float] = None,
        emit_change: bool = False,
    ) -> None:
        """Disattiva la modalità tariffe giornaliere ripristinando il campo tariffa singola (`clear_daily_prices`).

        Args:
            uniform_price (Optional[float]): Eventuale prezzo uniforme da impostare in `price_spin`.
            emit_change (bool): Se `True`, notifica la modifica al generatore padre.
        """
        was_enabled = self._daily_prices_enabled
        prev_total = round(sum(self._daily_prices_map.values()), 2) if self._daily_prices_map else self.price_spin.value()
        self._daily_prices_enabled = False
        self._daily_prices_map.clear()
        while self._daily_form_layout.rowCount() > 0:
            self._daily_form_layout.removeRow(0)
        self._daily_spinboxes.clear()

        self.price_spin.setEnabled(not self.is_complimentary)
        self.price_spin.setToolTip("")
        self.rate_type_combo.setEnabled(not self.is_complimentary)
        if not self.is_complimentary:
            target_val = round(float(uniform_price), 2) if uniform_price is not None else prev_total
            prev_p = self.price_spin.blockSignals(True)
            try:
                self.price_spin.setValue(target_val)
            finally:
                self.price_spin.blockSignals(prev_p)

        self.daily_rates_toggle_btn.setChecked(False)
        self.daily_rates_container.setVisible(False)
        self._update_daily_rates_button_text()
        self.update_line_total_display()
        if emit_change and was_enabled and self._connected_change_cb is not None:
            self._connected_change_cb()

    def get_daily_prices(self) -> tuple[tuple[str, float], ...]:
        """Restituisce le tariffe giornaliere attive come coppie ordinate `(YYYY-MM-DD, eur)` (`get_daily_prices`).

        Returns:
            tuple[tuple[str, float], ...]: Tupla vuota se modalità uniforme o camera omaggio.
        """
        if self.is_complimentary or not self._daily_prices_enabled:
            return ()
        expected = self._expected_night_dates()
        return tuple(
            (d.isoformat(), round(float(self._daily_prices_map.get(d.isoformat(), 0.0)), 2))
            for d in expected
        )

    @property
    def is_complimentary(self) -> bool:
        """Indica se la riga camera è marcata come Gratuità / Omaggio (FOC) (`is_complimentary`).

        Returns:
            bool: `True` se la checkbox FOC è attiva.
        """
        return bool(self.complimentary_check.isChecked())

    def calculate_line_total(self) -> float:
        """Calcola riga totale (`calculate_line_total`) di `RoomRowComponent`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if self.is_complimentary:
            return 0.0
        qty = self.quantity
        if self._daily_prices_enabled:
            daily_pairs = self.get_daily_prices()
            if daily_pairs:
                return round(sum(p for _, p in daily_pairs) * qty, 2)
        cin = self.check_in_edit.date().toPyDate()
        cout = self.check_out_edit.date().toPyDate()
        nights = max(1, (cout - cin).days)
        unit_p = self.price_spin.value()
        rate_code = self.rate_type_combo.currentData() or "PER_STAY"
        if rate_code == "PER_NIGHT":
            tot = unit_p * qty * nights
        else:
            tot = unit_p * qty
        return round(tot, 2)

    def update_line_total_display(self) -> None:
        """Aggiorna e sincronizza riga totale visualizzazione (`update_line_total_display`) di `RoomRowComponent`.
        """
        if self.is_complimentary:
            self.line_total_lbl.setText(self.tr("Omaggio (FOC)"))
            self.line_total_lbl.setStyleSheet("font-weight: bold; color: #166534; font-size: 11pt;")
            return
        tot = self.calculate_line_total()
        self.line_total_lbl.setText(f"{tot:,.2f} €")
        self.line_total_lbl.setStyleSheet("font-weight: bold; color: #0056b3; font-size: 11pt;")

    def _on_room_cin_changed(self, d: QDate) -> None:
        """Gestisce l'evento o il callback relativo a camera cin modificato (`_on_room_cin_changed`) di `RoomRowComponent`.

        Args:
            d (QDate): Parametro relativo a d (`d`).
        """
        if self.check_out_edit.date() <= d:
            self.check_out_edit.setDate(d.addDays(1))
        if self._daily_prices_enabled:
            self._rebuild_daily_spinboxes()
        self.update_line_total_display()

    def _on_room_cout_changed(self, _d: QDate) -> None:
        """Aggiorna la griglia delle tariffe giornaliere quando varia la data di check-out (`_on_room_cout_changed`).

        Args:
            _d (QDate): Nuova data di check-out.
        """
        if self._daily_prices_enabled:
            self._rebuild_daily_spinboxes()
        self.update_line_total_display()

    @property
    def quantity(self) -> int:
        """Esegue l'operazione di quantità (`quantity`) di `RoomRowComponent`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        try:
            return max(1, int(self.qty_combo.currentText().strip() or "1"))
        except (ValueError, TypeError):
            return 1

    @property
    def adults(self) -> int:
        """Esegue l'operazione di adulti (`adults`) di `RoomRowComponent`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        try:
            return max(0, int(self.adults_combo.currentText().strip() or "0"))
        except (ValueError, TypeError):
            return 0

    @property
    def children(self) -> int:
        """Esegue l'operazione di bambini (`children`) di `RoomRowComponent`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        try:
            return max(0, int(self.children_combo.currentText().strip() or "0"))
        except (ValueError, TypeError):
            return 0

    @property
    def infants(self) -> int:
        """Esegue l'operazione di neonati (`infants`) di `RoomRowComponent`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        try:
            return max(0, int(self.infants_combo.currentText().strip() or "0"))
        except (ValueError, TypeError):
            return 0

    @property
    def check_in_date(self) -> QDate:
        """Verifica e valida in data (`check_in_date`) di `RoomRowComponent`.

        Returns:
            QDate: Istanza di `QDate` risultante dall'esecuzione.
        """
        return self.check_in_edit.date()

    @property
    def check_out_date(self) -> QDate:
        """Verifica e valida output data (`check_out_date`) di `RoomRowComponent`.

        Returns:
            QDate: Istanza di `QDate` risultante dall'esecuzione.
        """
        return self.check_out_edit.date()

    def _format_inherited_rate_plan_label(self) -> str:
        """Restituisce l'etichetta descrittiva per l'opzione ereditata dal documento (`_format_inherited_rate_plan_label`).

        Returns:
            str: Etichetta con nome del piano tariffario del documento oppure indicazione di assenza.
        """
        clean_name = (self._inherited_rate_plan_name or "").strip()
        if clean_name:
            return QApplication.translate(
                "RoomRowComponent", "-- Come da Documento ({name}) --"
            ).format(name=clean_name)
        return QApplication.translate(
            "RoomRowComponent", "-- Come da Documento (nessuno selezionato) --"
        )

    def set_inherited_rate_plan_label(self, plan_name: Optional[str]) -> None:
        """Aggiorna il testo dell'opzione 'Come da Documento' mostrando il piano tariffario ereditato (`set_inherited_rate_plan_label`).

        Args:
            plan_name (Optional[str]): Nome del piano tariffario selezionato a livello documento, o `None`.
        """
        self._inherited_rate_plan_name = (plan_name or "").strip() or None
        if self.rate_plan_combo.count() > 0 and self.rate_plan_combo.itemData(0) is None:
            prev_b = self.rate_plan_combo.blockSignals(True)
            try:
                self.rate_plan_combo.setItemText(0, self._format_inherited_rate_plan_label())
            finally:
                self.rate_plan_combo.blockSignals(prev_b)

    def populate_catalog(
        self,
        session: Any,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Compila e popola catalogo (`populate_catalog`) di `RoomRowComponent`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            catalog_snapshot (Optional[CatalogSnapshot]): Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        ui_lang = catalog_snapshot.ui_lang if catalog_snapshot is not None else get_ui_lang_code()
        if catalog_snapshot is None:
            catalog_snapshot = CatalogSnapshot.load_remote(ui_lang=ui_lang)
        self.room_combo.clear()
        self.room_combo.setPlaceholderText(QApplication.translate("RoomRowComponent", "-- Seleziona Camera --"))
        for rt_id, rt_label in catalog_snapshot.room_types:
            self.room_combo.addItem(rt_label, rt_id)
        self.room_combo.setCurrentIndex(-1)

        self.rate_plan_combo.clear()
        self.rate_plan_combo.setPlaceholderText(QApplication.translate("RoomRowComponent", "-- Piano Tariffario (Predefinito) --"))
        self.rate_plan_combo.addItem(self._format_inherited_rate_plan_label(), None)
        for rp_id, rp_label in catalog_snapshot.rate_plans:
            self.rate_plan_combo.addItem(rp_label, rp_id)
        self.rate_plan_combo.setCurrentIndex(0)

        self.board_combo.clear()
        self.board_combo.setPlaceholderText(QApplication.translate("RoomRowComponent", "-- Seleziona Trattamento --"))
        for bb_id, bb_label in catalog_snapshot.board_bases:
            self.board_combo.addItem(bb_label, bb_id)
        self.board_combo.setCurrentIndex(-1)

    def refresh_catalog(
        self,
        session: Any,
        settings: Any,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Aggiorna e sincronizza catalogo (`refresh_catalog`) di `RoomRowComponent`.

        Args:
            session (Any): Parametro ignorato nel Thin Client HTTP.
            settings (Any): Oggetto contenente le impostazioni di sistema (`SystemSettings`).
            catalog_snapshot (Optional[CatalogSnapshot]): Snapshot cataloghi opzionale già caricato.
        """
        _ = session
        ui_lang = catalog_snapshot.ui_lang if catalog_snapshot is not None else get_ui_lang_code()
        if catalog_snapshot is None:
            catalog_snapshot = CatalogSnapshot.load_remote(ui_lang=ui_lang)
        curr_rt_id = self.room_combo.currentData()
        prev_b = self.room_combo.blockSignals(True)
        try:
            self.room_combo.clear()
            self.room_combo.setPlaceholderText(QApplication.translate("RoomRowComponent", "-- Seleziona Camera --"))
            for rt_id, rt_label in catalog_snapshot.room_types:
                self.room_combo.addItem(rt_label, rt_id)
            if curr_rt_id is not None:
                rt_idx = self.room_combo.findData(curr_rt_id)
                if rt_idx >= 0:
                    self.room_combo.setCurrentIndex(rt_idx)
                else:
                    self.room_combo.setCurrentIndex(-1)
            else:
                self.room_combo.setCurrentIndex(-1)
        finally:
            self.room_combo.blockSignals(prev_b)

        curr_rp_id = self.rate_plan_combo.currentData()
        prev_rp = self.rate_plan_combo.blockSignals(True)
        try:
            self.rate_plan_combo.clear()
            self.rate_plan_combo.setPlaceholderText(QApplication.translate("RoomRowComponent", "-- Piano Tariffario (Predefinito) --"))
            self.rate_plan_combo.addItem(self._format_inherited_rate_plan_label(), None)
            for rp_id, rp_label in catalog_snapshot.rate_plans:
                self.rate_plan_combo.addItem(rp_label, rp_id)
            if curr_rp_id is not None:
                rp_idx = self.rate_plan_combo.findData(curr_rp_id)
                if rp_idx >= 0:
                    self.rate_plan_combo.setCurrentIndex(rp_idx)
                else:
                    self.rate_plan_combo.setCurrentIndex(0)
            else:
                self.rate_plan_combo.setCurrentIndex(0)
        finally:
            self.rate_plan_combo.blockSignals(prev_rp)

        curr_bb_id = self.board_combo.currentData()
        prev_b = self.board_combo.blockSignals(True)
        try:
            self.board_combo.clear()
            self.board_combo.setPlaceholderText(QApplication.translate("RoomRowComponent", "-- Seleziona Trattamento --"))
            for bb_id, bb_label in catalog_snapshot.board_bases:
                self.board_combo.addItem(bb_label, bb_id)
            if curr_bb_id is not None:
                bb_idx = self.board_combo.findData(curr_bb_id)
                if bb_idx >= 0:
                    self.board_combo.setCurrentIndex(bb_idx)
                else:
                    self.board_combo.setCurrentIndex(-1)
            else:
                self.board_combo.setCurrentIndex(-1)
        finally:
            self.board_combo.blockSignals(prev_b)

    def apply_workflow_mode(self, mode: WorkflowMode) -> None:
        """Esegue la procedura di flusso di lavoro modalità (`apply_workflow_mode`) di `RoomRowComponent`.

        Args:
            mode (WorkflowMode): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
        """
        self._mode = mode
        idx = self.rate_type_combo.findData(mode.default_room_rate_code)
        if idx >= 0:
            prev_b = self.rate_type_combo.blockSignals(True)
            self.rate_type_combo.setCurrentIndex(idx)
            self.rate_type_combo.blockSignals(prev_b)
        self.fetch_web_btn.setVisible(mode.supports_web_retrieval)

    def connect_signals(self, on_change: Optional[Callable[[], None]] = None) -> None:
        """Esegue l'operazione di connessione segnali Qt (`connect_signals`) di `RoomRowComponent`.

        Args:
            on_change (Optional[Callable[[], None]]): Parametro relativo a su modifica (`on_change`).
        """
        cb = on_change or self._on_change
        self._connected_change_cb = cb
        self.room_combo.currentIndexChanged.connect(cb)
        self.qty_combo.currentTextChanged.connect(cb)
        self.adults_combo.currentTextChanged.connect(cb)
        self.children_combo.currentTextChanged.connect(cb)
        self.infants_combo.currentTextChanged.connect(cb)
        self.rate_plan_combo.currentIndexChanged.connect(cb)
        self.board_combo.currentIndexChanged.connect(cb)
        self.stay_note_edit.textChanged.connect(cb)
        self.stay_note_edit.textChanged.connect(self._update_notes_button_text)
        self.cleaning_note_edit.textChanged.connect(cb)
        self.cleaning_note_edit.textChanged.connect(self._update_notes_button_text)
        self.meal_note_edit.textChanged.connect(cb)
        self.meal_note_edit.textChanged.connect(self._update_notes_button_text)
        self.price_spin.valueChanged.connect(cb)
        self.price_spin.valueChanged.connect(self.update_line_total_display)
        self.complimentary_check.toggled.connect(cb)
        self.qty_combo.currentTextChanged.connect(self.update_line_total_display)
        self.rate_type_combo.currentIndexChanged.connect(cb)
        self.rate_type_combo.currentIndexChanged.connect(self.update_line_total_display)
        self.check_in_edit.dateChanged.connect(cb)
        self.check_in_edit.dateChanged.connect(self.update_line_total_display)
        self.check_out_edit.dateChanged.connect(cb)
        self.check_out_edit.dateChanged.connect(self.update_line_total_display)
        self.update_line_total_display()

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `RoomRowComponent`."""
        for sig in (
            self.room_combo.currentIndexChanged,
            self.rate_plan_combo.currentIndexChanged,
            self.qty_combo.currentTextChanged,
            self.adults_combo.currentTextChanged,
            self.children_combo.currentTextChanged,
            self.infants_combo.currentTextChanged,
            self.board_combo.currentIndexChanged,
            self.stay_note_edit.textChanged,
            self.cleaning_note_edit.textChanged,
            self.meal_note_edit.textChanged,
            self.price_spin.valueChanged,
            self.complimentary_check.toggled,
            self.rate_type_combo.currentIndexChanged,
            self.check_in_edit.dateChanged,
            self.check_out_edit.dateChanged,
        ):
            try:
                sig.disconnect()
            except TypeError:
                pass

        # Always keep internal room check-in -> check-out constraint and FOC state handler active
        self._connected_change_cb = None
        try:
            self.check_in_edit.dateChanged.connect(self._on_room_cin_changed)
            self.check_out_edit.dateChanged.connect(self._on_room_cout_changed)
            self.complimentary_check.toggled.connect(self._on_complimentary_toggled)
        except TypeError:
            pass

    def load_from_model(
        self,
        dr: Any,
        doc_lang: str,
        req: Any,
        session: Any,
        default_cin: QDate,
        default_cout: QDate,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Carica e inizializza da modello (`load_from_model`) di `RoomRowComponent`.

        Args:
            dr (Any): Parametro relativo a dr (`dr`).
            doc_lang (str): Parametro relativo a documento lingua (`doc_lang`).
            req (Any): Oggetto schema Pydantic o DTO contenente i parametri della richiesta.
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            default_cin (QDate): Parametro relativo a predefinito cin (`default_cin`).
            default_cout (QDate): Parametro relativo a predefinito cout (`default_cout`).
            catalog_snapshot (Optional[CatalogSnapshot]): Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        self.disconnect_signals()
        rt_idx = self.room_combo.findData(dr.room_type_id)
        if rt_idx >= 0:
            self.room_combo.setCurrentIndex(rt_idx)
        else:
            self.room_combo.setCurrentIndex(-1)

        bb_idx = -1
        if getattr(dr, "board_basis_id", None):
            bb_idx = self.board_combo.findData(dr.board_basis_id)
        if bb_idx < 0 and dr.board_basis:
            bb_idx = self.board_combo.findText(dr.board_basis)
            if bb_idx < 0:
                target_name = dr.board_basis.strip().lower()
                if catalog_snapshot is not None:
                    matched_bb_id = catalog_snapshot.board_name_to_id.get(target_name)
                    if matched_bb_id is not None:
                        bb_idx = self.board_combo.findData(matched_bb_id)
                else:
                    for bb in CatalogHttpCache.get_items("board_bases"):
                        if any(
                            v.strip().lower() == target_name
                            for v in bb.get_translations_map("name").values()
                            if v
                        ):
                            bb_idx = self.board_combo.findData(bb.id)
                            break
        if bb_idx >= 0:
            self.board_combo.setCurrentIndex(bb_idx)
        else:
            self.board_combo.setCurrentIndex(-1)

        self.loaded_room_snapshot = {
            "room_type_id": dr.room_type_id,
            "lang": doc_lang,
            "name": dr.snapshot_room_name,
            "description": dr.snapshot_room_description,
        }
        self.loaded_board_snapshot = {
            "board_basis_id": self.board_combo.currentData(),
            "lang": doc_lang,
            "name": dr.board_basis,
            "description": dr.snapshot_board_description,
        }

        qty_str = str(max(1, int(dr.rooms_count or 1)))
        if self.qty_combo.findText(qty_str) < 0:
            self.qty_combo.addItem(qty_str)
        self.qty_combo.setCurrentText(qty_str)

        raw_adults = getattr(dr, "adults_count", None)
        adults_str = str(2 if raw_adults is None else max(0, int(raw_adults)))
        if self.adults_combo.findText(adults_str) < 0:
            self.adults_combo.addItem(adults_str)
        self.adults_combo.setCurrentText(adults_str)

        raw_children = getattr(dr, "children_count", None)
        children_str = str(0 if raw_children is None else max(0, int(raw_children)))
        if self.children_combo.findText(children_str) < 0:
            self.children_combo.addItem(children_str)
        self.children_combo.setCurrentText(children_str)

        raw_infants = getattr(dr, "infants_count", None)
        infants_str = str(0 if raw_infants is None else max(0, int(raw_infants)))
        if self.infants_combo.findText(infants_str) < 0:
            self.infants_combo.addItem(infants_str)
        self.infants_combo.setCurrentText(infants_str)

        rp_idx = -1
        if getattr(dr, "rate_plan_id", None):
            rp_idx = self.rate_plan_combo.findData(dr.rate_plan_id)
        if rp_idx < 0 and getattr(dr, "snapshot_rate_plan_name", None):
            rp_idx = self.rate_plan_combo.findText(dr.snapshot_rate_plan_name)
        self.rate_plan_combo.setCurrentIndex(rp_idx if rp_idx >= 0 else 0)

        if getattr(dr, "snapshot_rate_plan_name", None) or getattr(dr, "snapshot_rate_plan_conditions", None):
            self.loaded_rate_plan_snapshot = {
                "rate_plan_id": getattr(dr, "rate_plan_id", None),
                "name": getattr(dr, "snapshot_rate_plan_name", "") or "",
                "conditions": getattr(dr, "snapshot_rate_plan_conditions", "") or "",
                "lang": doc_lang,
            }

        s_note = getattr(dr, "stay_note", "") or ""
        c_note = getattr(dr, "cleaning_note", "") or ""
        m_note = getattr(dr, "meal_note", "") or ""
        self.stay_note_edit.setText(s_note)
        self.cleaning_note_edit.setText(c_note)
        self.meal_note_edit.setText(m_note)
        if s_note or c_note or m_note:
            self._set_notes_expanded(True)
        else:
            self._set_notes_expanded(False)

        if dr.rate_type:
            rate_idx = self.rate_type_combo.findData(dr.rate_type)
            if rate_idx >= 0:
                self.rate_type_combo.setCurrentIndex(rate_idx)

        if dr.check_in_date and dr.check_out_date:
            self.custom_dates_check.setChecked(True)
            self.check_in_edit.setDate(
                QDate(
                    dr.check_in_date.year,
                    dr.check_in_date.month,
                    dr.check_in_date.day,
                )
            )
            self.check_out_edit.setDate(
                QDate(
                    dr.check_out_date.year,
                    dr.check_out_date.month,
                    dr.check_out_date.day,
                )
            )
        else:
            self.custom_dates_check.setChecked(False)
            self.check_in_edit.setDate(default_cin)
            self.check_out_edit.setDate(default_cout)

        is_comp = bool(getattr(dr, "is_complimentary", False))
        self.complimentary_check.setChecked(is_comp)
        raw_daily = getattr(dr, "daily_prices", None)
        if is_comp:
            self.clear_daily_prices(emit_change=False)
            self.price_spin.setValue(0.0)
        elif raw_daily:
            self.set_daily_prices(raw_daily, auto_expand=True)
        else:
            self.clear_daily_prices(emit_change=False)
            if dr.unit_price and dr.unit_price > 0:
                self.price_spin.setValue(dr.unit_price)
            else:
                nights = max(1, (req.check_out_date - req.check_in_date).days)
                if dr.rooms_count > 0:
                    unit_price = dr.total_line_price / (dr.rooms_count * nights)
                    self.price_spin.setValue(unit_price)
        self.update_line_total_display()

    def to_domain(
        self, session: Any, lang: Language, **kwargs: Any
    ) -> Optional[RoomLineItem]:
        """Esegue l'operazione di a dominio (`to_domain`) di `RoomRowComponent`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            lang (Language): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Optional[RoomLineItem]: Istanza di `Optional[RoomLineItem]` risultante dall'esecuzione.
        """
        room_id = self.room_combo.currentData()
        if not room_id:
            return None
        rt = next(
            (i for i in CatalogHttpCache.get_items("room_types") if i.id == room_id),
            None,
        )
        if not rt:
            return None

        room_snap = self.loaded_room_snapshot
        if (
            room_snap
            and room_snap.get("room_type_id") == rt.id
            and room_snap.get("lang") == lang.code
            and room_snap.get("name")
        ):
            room_name = room_snap["name"]
            room_desc = room_snap.get("description") or ""
        else:
            room_name = rt.get_localized("name", lang)
            room_desc = rt.get_localized("description", lang)

        board_id = self.board_combo.currentData()
        board_desc = ""
        board_name = ""
        board_snap = self.loaded_board_snapshot
        if (
            board_snap
            and board_snap.get("board_basis_id") == board_id
            and board_snap.get("lang") == lang.code
            and board_snap.get("name")
        ):
            board_name = board_snap["name"]
            board_desc = board_snap.get("description") or ""
        elif board_id:
            bb = next(
                (i for i in CatalogHttpCache.get_items("board_bases") if i.id == board_id),
                None,
            )
            if bb:
                board_name = bb.get_localized("name", lang)
                board_desc = bb.get_localized("description", lang)

        rate_type = RateType(self.rate_type_combo.currentData())
        custom_cin = self.check_in_edit.date().toPyDate()
        custom_cout = self.check_out_edit.date().toPyDate()
        custom_stay: Optional[StayPeriod] = None
        if custom_cout > custom_cin:
            custom_stay = StayPeriod(custom_cin, custom_cout)

        rate_plan_id = self.rate_plan_combo.currentData()
        rate_plan_name = ""
        rate_plan_conditions = ""
        if rate_plan_id:
            rp = next(
                (i for i in CatalogHttpCache.get_items("rate_plans") if i.id == rate_plan_id),
                None,
            )
            if rp:
                rp_snap = self.loaded_rate_plan_snapshot
                if (
                    rp_snap
                    and rp_snap.get("rate_plan_id") == rp.id
                    and rp_snap.get("lang") == lang.code
                    and rp_snap.get("name")
                ):
                    rate_plan_name = rp_snap["name"]
                    rate_plan_conditions = rp_snap.get("conditions") or ""
                else:
                    rate_plan_name = rp.get_localized("name", lang)
                    rate_plan_conditions = rp.get_localized("conditions_text", lang) or ""

        daily_pairs = self.get_daily_prices()
        eff_rate_type = RateType.PER_STAY if daily_pairs else rate_type
        eff_unit_price = (
            0.0
            if self.is_complimentary
            else (round(sum(p for _, p in daily_pairs), 2) if daily_pairs else self.price_spin.value())
        )
        return RoomLineItem(
            room_type_id=rt.id,
            board_basis_id=board_id,
            quantity=self.quantity,
            unit_price=eff_unit_price,
            rate_type=eff_rate_type,
            snapshot_room_name=room_name,
            snapshot_room_description=room_desc,
            snapshot_board_name=board_name,
            snapshot_board_description=board_desc,
            occupancy=PartyComposition(
                adults=self.adults,
                children=self.children,
                infants=self.infants,
            ),
            custom_stay=custom_stay,
            rate_plan_id=rate_plan_id,
            snapshot_rate_plan_name=rate_plan_name,
            snapshot_rate_plan_conditions=rate_plan_conditions,
            stay_note=self.stay_note_edit.text().strip(),
            cleaning_note=self.cleaning_note_edit.text().strip(),
            meal_note=self.meal_note_edit.text().strip(),
            is_complimentary=self.is_complimentary,
            daily_prices=daily_pairs,
        )
