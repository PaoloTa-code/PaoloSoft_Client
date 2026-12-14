"""Modulo `features/quotes/ui/web_availability_dialog.py` dedicato a web disponibilità finestra di dialogo (del modulo Preventivi e Conferme)."""
import dataclasses
from typing import Optional
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QBrush, QColor
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QFrame,
)
from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from features.quotes.domain.scraping import ScrapedAvailabilityResult, ScrapedRoomOffer


class WebAvailabilityDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `WebAvailabilityDialog` per la gestione di web disponibilità finestra di dialogo (del modulo Preventivi e Conferme).

    Attributes:
        result: Parametro relativo a risultato (`result`).
        selected_offer (Optional[ScrapedRoomOffer]): Parametro relativo a selezionato offerta (`selected_offer`).
        _offers: Parametro relativo a offers (`_offers`).
        summary_label: Stringa o testo per riepilogo etichetta (`summary_label`).
        restriction_banner: Banner informativo mostrato quando le tariffe hanno vincoli booking engine (es. `MINSTAY`).
        room_combo: Parametro relativo a camera menu a tendina (`room_combo`).
        rate_plan_combo: Parametro relativo a tariffa piano tariffario menu a tendina (`rate_plan_combo`).
        board_combo: Parametro relativo a trattamento menu a tendina (`board_combo`).
        search_input: Parametro relativo a ricerca input (`search_input`).
        reset_filters_btn: Parametro relativo a reimpostazione filtri pulsante (`reset_filters_btn`).
        table: Parametro relativo a tabella (`table`).
        mapped_plan_combo: Parametro relativo a mappato piano tariffario menu a tendina (`mapped_plan_combo`).
        _rate_plan_names_map (dict[int, str]): Parametro relativo a tariffa piano tariffario nomi mappatura (`_rate_plan_names_map`).
    """

    def __init__(
        self,
        result: ScrapedAvailabilityResult,
        parent: Optional[QDialog] = None,
        initial_room_type_name: Optional[str] = None,
    ) -> None:
        """Inizializza una nuova istanza di `WebAvailabilityDialog` configurando lo stato interno e le dipendenze.

        Args:
            result (ScrapedAvailabilityResult): Parametro relativo a risultato (`result`).
            parent (Optional[QDialog]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
            initial_room_type_name (Optional[str]): Stringa o testo per iniziale camera tipo nome (`initial_room_type_name`).
        """
        super().__init__(parent)
        self.result = result
        self.selected_offer: Optional[ScrapedRoomOffer] = None
        self._offers = list(result.offers)

        self.setWindowTitle(self.tr("Tariffe Disponibili Online - TeamSystem Booking Engine"))
        self.resize(1100, 680)
        self.setMinimumSize(950, 560)

        # Scoped stylesheet ensuring complete immunity to global clamps
        self.setStyleSheet("""
            QDialog {
                background-color: #f8fafc;
            }
            QFrame#filterCard, QFrame#mappingCard {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
            }
            QLabel.filterLabel {
                font-size: 12px;
                font-weight: 600;
                color: #334155;
                margin-right: 4px;
            }
            QComboBox, QLineEdit {
                /* Must leave headroom below QWIDGETSIZE_MAX (16777215) for QSS padding/border */
                max-width: 10000px !important;
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 6px 10px;
                font-size: 12px;
                color: #0f172a;
            }
            QComboBox:focus, QLineEdit:focus {
                border: 1.5px solid #3b82f6;
            }
            QPushButton#resetFiltersBtn {
                background-color: #f1f5f9;
                color: #334155;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 6px 16px;
                font-size: 12px;
                font-weight: 600;
                min-width: 120px;
                max-width: 140px;
            }
            QPushButton#resetFiltersBtn:hover {
                background-color: #e2e8f0;
                color: #0f172a;
            }
            QTableWidget {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                gridline-color: #f1f5f9;
                font-size: 13px;
            }
            QHeaderView::section {
                background-color: #f8fafc;
                color: #475569;
                font-weight: bold;
                padding: 8px;
                border: none;
                border-bottom: 2px solid #cbd5e1;
            }
            QPushButton#cancelBtn {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 8px 18px;
                font-size: 13px;
                font-weight: 500;
                color: #334155;
                min-width: 90px;
            }
            QPushButton#cancelBtn:hover {
                background-color: #f1f5f9;
            }
            QPushButton#primaryAction {
                background-color: #10b981;
                color: #ffffff;
                border: none;
                border-radius: 5px;
                padding: 8px 22px;
                font-size: 13px;
                font-weight: bold;
                min-width: 170px;
            }
            QPushButton#primaryAction:hover {
                background-color: #059669;
            }
            QPushButton#primaryAction:disabled {
                background-color: #cbd5e1;
                color: #94a3b8;
            }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # Header summary box
        stay = result.query.stay
        header_text = (
            f"<b>Soggiorno:</b> {stay.check_in.strftime('%d/%m/%Y')} &rarr; {stay.check_out.strftime('%d/%m/%Y')} "
            f"({stay.nights} notti) &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Ospiti:</b> {result.query.total_adults} Adulti"
        )
        if result.query.total_children > 0:
            header_text += f", {result.query.total_children} Bambini"
        if result.query.total_infants > 0:
            header_text += f", {result.query.total_infants} Neonati"

        self.summary_label = QLabel(header_text)
        self.summary_label.setStyleSheet(
            "background-color: #f1f5f9; padding: 10px 16px; border-radius: 6px; font-size: 13px; color: #1e293b; border: 1px solid #e2e8f0;"
        )
        main_layout.addWidget(self.summary_label)

        # Restriction notice banner when online booking is gated by soft stay rules (e.g. MINSTAY)
        restricted_labels: list[str] = []
        for offer in self._offers:
            meta = offer.metadata or {}
            if meta.get("bookable") is False:
                label = str(
                    meta.get("restriction_label")
                    or meta.get("rate_restriction")
                    or meta.get("raw_availability_label")
                    or "Vincolo soggiorno"
                ).strip()
                if label and label not in restricted_labels:
                    restricted_labels.append(label)

        self.restriction_banner = QLabel()
        self.restriction_banner.setWordWrap(True)
        self.restriction_banner.setStyleSheet(
            "background-color: #fffbeb; border: 1px solid #f59e0b; border-radius: 6px; "
            "padding: 10px 14px; font-size: 12px; color: #92400e;"
        )
        if restricted_labels:
            joined_labels = ", ".join(restricted_labels)
            self.restriction_banner.setText(
                self.tr(
                    "<b>Attenzione — Vincolo Booking Engine ({restrictions}):</b> "
                    "per le date selezionate la prenotazione online diretta non è abilitata, "
                    "ma le camere risultano disponibili. Di seguito sono riportate le tariffe ufficiali "
                    "TeamSystem utilizzabili per preparare un preventivo diretto."
                ).format(restrictions=joined_labels)
            )
            self.restriction_banner.setVisible(True)
        else:
            self.restriction_banner.setVisible(False)
        main_layout.addWidget(self.restriction_banner)

        # Multi-criteria Filter Card
        filter_card = QFrame()
        filter_card.setObjectName("filterCard")
        filter_layout = QVBoxLayout(filter_card)
        filter_layout.setContentsMargins(14, 12, 14, 12)
        filter_layout.setSpacing(10)

        # Row 1: Dropdown filters
        row1 = QHBoxLayout()
        row1.setSpacing(16)

        # 1. Room Type
        col_room = QHBoxLayout()
        lbl_room = QLabel(self.tr("Tipologia Camera:"))
        lbl_room.setProperty("class", "filterLabel")
        col_room.addWidget(lbl_room)
        self.room_combo = QComboBox()
        self.room_combo.addItem(self.tr("— Tutte le tipologie —"), None)
        unique_rooms = sorted({o.raw_room_name for o in self._offers if o.raw_room_name})
        for r_name in unique_rooms:
            self.room_combo.addItem(r_name, r_name)
        col_room.addWidget(self.room_combo, stretch=1)
        row1.addLayout(col_room, stretch=4)

        # 2. Rate Plan
        col_rate = QHBoxLayout()
        lbl_rate = QLabel(self.tr("Piano Tariffario:"))
        lbl_rate.setProperty("class", "filterLabel")
        col_rate.addWidget(lbl_rate)
        self.rate_plan_combo = QComboBox()
        self.rate_plan_combo.addItem(self.tr("— Tutti i piani —"), None)
        unique_rates = sorted({o.raw_rate_plan_name for o in self._offers if o.raw_rate_plan_name})
        for rp_name in unique_rates:
            self.rate_plan_combo.addItem(rp_name, rp_name)
        col_rate.addWidget(self.rate_plan_combo, stretch=1)
        row1.addLayout(col_rate, stretch=3)

        # 3. Board Basis
        col_board = QHBoxLayout()
        lbl_board = QLabel(self.tr("Trattamento:"))
        lbl_board.setProperty("class", "filterLabel")
        col_board.addWidget(lbl_board)
        self.board_combo = QComboBox()
        self.board_combo.addItem(self.tr("— Tutti i trattamenti —"), None)
        unique_boards = sorted({o.raw_board_name for o in self._offers if o.raw_board_name})
        for b_name in unique_boards:
            self.board_combo.addItem(b_name, b_name)
        col_board.addWidget(self.board_combo, stretch=1)
        row1.addLayout(col_board, stretch=3)

        filter_layout.addLayout(row1)

        # Row 2: Search text + Reset button
        row2 = QHBoxLayout()
        row2.setSpacing(12)

        lbl_search = QLabel(self.tr("Ricerca Rapida:"))
        lbl_search.setProperty("class", "filterLabel")
        row2.addWidget(lbl_search)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self.tr("Filtra per tipologia, piano tariffario o politica di cancellazione..."))
        self.search_input.setClearButtonEnabled(True)
        row2.addWidget(self.search_input, stretch=1)

        self.reset_filters_btn = QPushButton(self.tr("Reimposta Filtri"))
        self.reset_filters_btn.setObjectName("resetFiltersBtn")
        self.reset_filters_btn.clicked.connect(self.reset_filters)
        row2.addWidget(self.reset_filters_btn)

        filter_layout.addLayout(row2)
        main_layout.addWidget(filter_card)

        # Connect Filter Signals
        self.room_combo.currentIndexChanged.connect(self._filter_table)
        self.rate_plan_combo.currentIndexChanged.connect(self._filter_table)
        self.board_combo.currentIndexChanged.connect(self._filter_table)
        self.search_input.textChanged.connect(self._filter_table)

        # Table of offers
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels([
            self.tr("Tipologia Camera"),
            self.tr("Trattamento"),
            self.tr("Piano Tariffario (Web)"),
            self.tr("Prezzo / Notte"),
            self.tr("Totale Soggiorno"),
            self.tr("Condizioni / Policy Web"),
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)

        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemDoubleClicked.connect(self._on_double_click)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)

        main_layout.addWidget(self.table)

        # Daily per-night breakdown strip for variable-rate offers
        self.daily_breakdown_banner = QLabel()
        self.daily_breakdown_banner.setWordWrap(True)
        self.daily_breakdown_banner.setStyleSheet(
            "background-color: #eff6ff; border: 1px solid #93c5fd; border-radius: 6px; "
            "padding: 8px 12px; font-size: 12px; color: #1e3a8a;"
        )
        self.daily_breakdown_banner.setVisible(False)
        main_layout.addWidget(self.daily_breakdown_banner)

        # Rate Plan Mapping Card for Quote Generation
        mapping_card = QFrame()
        mapping_card.setObjectName("mappingCard")
        map_layout = QHBoxLayout(mapping_card)
        map_layout.setContentsMargins(14, 10, 14, 10)
        map_layout.setSpacing(12)

        map_label = QLabel(self.tr("<b>Piano Tariffario Preventivo Collegato:</b>"))
        map_label.setStyleSheet("font-size: 13px; color: #0f172a;")
        map_layout.addWidget(map_label)

        self.mapped_plan_combo = QComboBox()
        self.mapped_plan_combo.setMinimumWidth(280)

        self._rate_plan_names_map: dict[int, str] = {}
        ui_lang = get_ui_lang_code()
        db_rate_plans = sorted(
            CatalogHttpCache.get_items("rate_plans"),
            key=lambda x: int(x.id or 0),
        )
        for rp in db_rate_plans:
            if rp.id is None:
                continue
            rp_title = rp.get_localized("name", ui_lang)
            self._rate_plan_names_map[rp.id] = rp_title
            self.mapped_plan_combo.addItem(rp_title, rp.id)

        map_layout.addWidget(self.mapped_plan_combo)

        self.mapping_hint = QLabel(self.tr("(Determina le condizioni contrattuali e di cancellazione nel documento)"))
        self.mapping_hint.setStyleSheet("color: #64748b; font-size: 11px; font-style: italic;")
        map_layout.addWidget(self.mapping_hint)
        map_layout.addStretch()

        main_layout.addWidget(mapping_card)

        # Bottom buttons
        btn_layout = QHBoxLayout()
        self.status_label = QLabel(f"{len(self._offers)} tariffe trovate.")
        self.status_label.setStyleSheet("color: #475569; font-size: 12px; font-weight: 500;")
        btn_layout.addWidget(self.status_label)
        btn_layout.addStretch()

        self.cancel_btn = QPushButton(self.tr("Annulla"))
        self.cancel_btn.setObjectName("cancelBtn")
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(self.cancel_btn)

        self.apply_btn = QPushButton(self.tr("Applica al Preventivo"))
        self.apply_btn.setObjectName("primaryAction")
        self.apply_btn.setEnabled(False)
        self.apply_btn.clicked.connect(self._on_apply)
        btn_layout.addWidget(self.apply_btn)

        main_layout.addLayout(btn_layout)

        # Pre-select initial room if passed
        if initial_room_type_name:
            idx = self.room_combo.findText(initial_room_type_name, Qt.MatchFlag.MatchContains)
            if idx > 0:
                self.room_combo.setCurrentIndex(idx)

        self._populate_table()

    def reset_filters(self) -> None:
        """Rimuove o azzera filtri (`reset_filters`) di `WebAvailabilityDialog`."""
        for combo in (self.room_combo, self.rate_plan_combo, self.board_combo):
            prev = combo.blockSignals(True)
            combo.setCurrentIndex(0)
            combo.blockSignals(prev)

        prev_text = self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(prev_text)

        self._populate_table()

    def _populate_table(self) -> None:
        """Compila e popola tabella (`_populate_table`) di `WebAvailabilityDialog`."""
        self.table.setRowCount(0)
        selected_room = self.room_combo.currentData()
        selected_rate = self.rate_plan_combo.currentData()
        selected_board = self.board_combo.currentData()
        filter_text = self.search_input.text().strip().lower()

        filtered: list[ScrapedRoomOffer] = []
        for o in self._offers:
            # 1. Filter by Room Type
            if selected_room and o.raw_room_name != selected_room:
                continue

            # 2. Filter by Rate Plan
            if selected_rate and o.raw_rate_plan_name != selected_rate:
                continue

            # 3. Filter by Board Basis
            if selected_board and o.raw_board_name != selected_board:
                continue

            # 4. Text search
            if filter_text:
                meta = o.metadata or {}
                restr_searchable = str(
                    meta.get("restriction_label") or meta.get("rate_restriction") or ""
                )
                full_searchable = (
                    f"{o.raw_room_name} {o.raw_board_name} {o.raw_rate_plan_name} "
                    f"{o.cancellation_summary} {restr_searchable}"
                ).lower()
                if filter_text not in full_searchable:
                    continue

            filtered.append(o)

        # Sort by room name, then price
        filtered.sort(key=lambda x: (x.raw_room_name, x.price))

        self.table.setRowCount(len(filtered))
        restricted_bg = QBrush(QColor("#fffbeb"))
        for row_idx, offer in enumerate(filtered):
            meta = offer.metadata or {}
            is_restricted = meta.get("bookable") is False
            restriction_label = str(
                meta.get("restriction_label")
                or meta.get("rate_restriction")
                or ""
            ).strip()
            availability_qty = meta.get("availability")

            # Column 0: Room name
            item_room = QTableWidgetItem(offer.raw_room_name)
            item_room.setData(Qt.ItemDataRole.UserRole, offer)
            if availability_qty is not None:
                item_room.setToolTip(f"Disponibilità residua rilevata: {availability_qty}")
            self.table.setItem(row_idx, 0, item_room)

            # Column 1: Board
            item_board = QTableWidgetItem(offer.raw_board_name)
            item_board.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row_idx, 1, item_board)

            # Column 2: Rate Plan
            item_rate = QTableWidgetItem(offer.raw_rate_plan_name)
            if offer.matched_rate_plan_id in self._rate_plan_names_map:
                item_rate.setToolTip(f"Mappato a: {self._rate_plan_names_map[offer.matched_rate_plan_id]}")
            self.table.setItem(row_idx, 2, item_rate)

            # Column 3: Per night (or variable range with per-night tooltip)
            if getattr(offer, "has_variable_daily_prices", False):
                min_p = offer.min_daily_price or 0.0
                max_p = offer.max_daily_price or 0.0
                item_night = QTableWidgetItem(
                    self.tr("Variabile ({min_p:,.2f}–{max_p:,.2f} €)").format(
                        min_p=min_p, max_p=max_p
                    )
                )
                item_night.setForeground(QBrush(QColor("#0369a1")))
                tooltip_lines = [self.tr("Tariffe per singola notte:")]
                for d_iso, p_eur in offer.daily_prices:
                    d_fmt = f"{d_iso[8:10]}/{d_iso[5:7]}/{d_iso[0:4]}" if len(d_iso) == 10 else d_iso
                    tooltip_lines.append(f"• {d_fmt}: {p_eur:,.2f} €")
                item_night.setToolTip("\n".join(tooltip_lines))
            else:
                item_night = QTableWidgetItem(f"{offer.per_night_price:,.2f} €")
                if getattr(offer, "has_daily_prices", False):
                    tooltip_lines = [self.tr("Tariffa uniforme per notte:")]
                    for d_iso, p_eur in offer.daily_prices:
                        d_fmt = f"{d_iso[8:10]}/{d_iso[5:7]}/{d_iso[0:4]}" if len(d_iso) == 10 else d_iso
                        tooltip_lines.append(f"• {d_fmt}: {p_eur:,.2f} €")
                    item_night.setToolTip("\n".join(tooltip_lines))
            item_night.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row_idx, 3, item_night)

            # Column 4: Total
            item_total = QTableWidgetItem(f"{offer.total_stay_price:,.2f} €")
            item_total.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.table.setItem(row_idx, 4, item_total)

            # Column 5: Policy (+ soft booking restriction badge if applicable)
            base_policy = offer.cancellation_summary or "Standard"
            if is_restricted:
                badge = f"⚠ Vincolo: {restriction_label}" if restriction_label else "⚠ Vincolo booking engine"
                policy_display = f"{badge} — {base_policy}"
            else:
                policy_display = base_policy
            item_policy = QTableWidgetItem(policy_display)
            tooltip_parts: list[str] = []
            if offer.matched_rate_plan_id in self._rate_plan_names_map:
                tooltip_parts.append(f"Piano preventivo: {self._rate_plan_names_map[offer.matched_rate_plan_id]}")
            if is_restricted:
                tooltip_parts.append(
                    f"Prenotazione online diretta bloccata da: {restriction_label or 'vincolo soggiorno'}"
                )
            if availability_qty is not None:
                tooltip_parts.append(f"Disponibilità residua: {availability_qty}")
            if tooltip_parts:
                item_policy.setToolTip("\n".join(tooltip_parts))
            self.table.setItem(row_idx, 5, item_policy)

            if is_restricted:
                for col_item in (item_room, item_board, item_rate, item_night, item_total, item_policy):
                    col_item.setBackground(restricted_bg)

        self.status_label.setText(f"{len(filtered)} di {len(self._offers)} tariffe visibili.")
        if filtered:
            self.table.selectRow(0)
            self._on_selection_changed()
        else:
            self.selected_offer = None
            self.apply_btn.setEnabled(False)

    def _filter_table(self) -> None:
        """Normalizza e trasforma tabella (`_filter_table`) di `WebAvailabilityDialog`."""
        self._populate_table()

    def _update_daily_breakdown_banner(self, offer: Optional[ScrapedRoomOffer]) -> None:
        """Aggiorna la barra compatta con il dettaglio notte per notte dell'offerta selezionata (`_update_daily_breakdown_banner`).

        Args:
            offer (Optional[ScrapedRoomOffer]): Offerta attualmente selezionata nella tabella, oppure `None`.
        """
        if offer is None or not getattr(offer, "has_daily_prices", False):
            self.daily_breakdown_banner.setVisible(False)
            return
        chips = []
        for d_iso, p_eur in offer.daily_prices:
            d_short = f"{d_iso[8:10]}/{d_iso[5:7]}" if len(d_iso) == 10 else d_iso
            chips.append(f"{d_short}: <b>{p_eur:,.2f} €</b>")
        prefix = (
            self.tr("<b>📅 Tariffe variabili per notte:</b> ")
            if offer.has_variable_daily_prices
            else self.tr("<b>📅 Dettaglio notti:</b> ")
        )
        self.daily_breakdown_banner.setText(
            f"{prefix}{' &nbsp;·&nbsp; '.join(chips)} &nbsp;&nbsp;=&nbsp;&nbsp; <b>{offer.total_stay_price:,.2f} €</b>"
        )
        self.daily_breakdown_banner.setVisible(True)

    def _on_selection_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a selezione modificato (`_on_selection_changed`) di `WebAvailabilityDialog`.
        """
        selected_rows = self.table.selectionModel().selectedRows()
        if selected_rows:
            row = selected_rows[0].row()
            item = self.table.item(row, 0)
            if item:
                self.selected_offer = item.data(Qt.ItemDataRole.UserRole)
                self.apply_btn.setEnabled(True)
                self._update_daily_breakdown_banner(self.selected_offer)
                if self.selected_offer and self.selected_offer.matched_rate_plan_id is not None:
                    idx = self.mapped_plan_combo.findData(self.selected_offer.matched_rate_plan_id)
                    if idx >= 0:
                        prev = self.mapped_plan_combo.blockSignals(True)
                        self.mapped_plan_combo.setCurrentIndex(idx)
                        self.mapped_plan_combo.blockSignals(prev)
                return
        self.selected_offer = None
        self.apply_btn.setEnabled(False)
        self._update_daily_breakdown_banner(None)

    def _on_double_click(self, item: QTableWidgetItem) -> None:
        """Gestisce l'evento o il callback relativo a doppio click (`_on_double_click`) di `WebAvailabilityDialog`.

        Args:
            item (QTableWidgetItem): Elemento singolo della collezione in elaborazione.
        """
        self._on_selection_changed()
        if self.selected_offer:
            self._on_apply()

    def _on_apply(self) -> None:
        """Gestisce l'evento o il callback relativo a applicazione (`_on_apply`) di `WebAvailabilityDialog`.
        """
        if self.selected_offer:
            chosen_rp_id = self.mapped_plan_combo.currentData()
            if chosen_rp_id is not None:
                self.selected_offer = dataclasses.replace(
                    self.selected_offer, matched_rate_plan_id=chosen_rp_id
                )
            self.accept()
