"""Pannello Master-Detail PyQt6 per la gestione delle Serie di Gruppi (`group_series_panel.py`)."""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timedelta
from typing import Any, Callable, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QAbstractSpinBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from features.quotes.domain.enums import DiscountType, DocumentKind, PricingLogic, RateType
from features.quotes.domain.line_items import AbstractSupplement, GroupSeriesItem, RoomLineItem
from features.quotes.domain.modes import WorkflowMode, WorkflowModeFactory
from features.quotes.domain.value_objects import (
    Discount,
    Language,
    PartyComposition,
    StayPeriod,
)
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot
from features.quotes.ui.components.room_row import RoomRowComponent
from features.quotes.ui.components.supplement_row import SupplementRowComponent
from features.quotes.ui.group_series_generator_dialog import (
    GroupSeriesGeneratorDialog,
    apply_seasonal_pricing,
)


def _to_date(val: Any, fallback: Optional[date] = None) -> date:
    """Converte un valore generico (`date`, `datetime`, `QDate`, ISO `str`) in `datetime.date` (`_to_date`).

    Args:
        val (Any): Valore da convertire.
        fallback (Optional[date]): Data di ripiego se la conversione non è possibile.

    Returns:
        date: Data Python valida.
    """
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, QDate) and val.isValid():
        return val.toPyDate()
    if isinstance(val, str) and val.strip():
        try:
            return date.fromisoformat(val.strip()[:10])
        except ValueError:
            pass
    return fallback if fallback is not None else date.today()


def _to_qdate(d: date) -> QDate:
    """Converte una `datetime.date` in `QDate` (`_to_qdate`).

    Args:
        d (date): Data Python.

    Returns:
        QDate: Istanza `QDate` corrispondente.
    """
    return QDate(d.year, d.month, d.day)


def _parse_iso_datetime(raw: Any) -> Optional[datetime]:
    """Converte una stringa ISO timestamp o `datetime` in `datetime` (`_parse_iso_datetime`).

    Args:
        raw (Any): Timestamp ISO opzionale.

    Returns:
        Optional[datetime]: Istanza `datetime` oppure `None`.
    """
    if isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _make_empty_room_draft(cin: date, cout: date, rate_type: str = "PER_NIGHT") -> dict[str, Any]:
    """Crea un dizionario bozza per una nuova riga camera di gruppo (`_make_empty_room_draft`).

    Args:
        cin (date): Check-in della camera.
        cout (date): Check-out della camera.
        rate_type (str): Tipologia tariffa (`'PER_NIGHT'` o `'PER_STAY'`).

    Returns:
        dict[str, Any]: Dizionario camera inizializzato.
    """
    return {
        "room_type_id": None,
        "board_basis_id": None,
        "rate_plan_id": None,
        "quantity": 1,
        "adults": 2,
        "children": 0,
        "infants": 0,
        "unit_price": 0.0,
        "rate_type": rate_type,
        "check_in": cin,
        "check_out": cout,
        "is_complimentary": False,
        "stay_note": "",
        "cleaning_note": "",
        "meal_note": "",
        "loaded_room_snapshot": None,
        "loaded_board_snapshot": None,
        "loaded_rate_plan_snapshot": None,
    }


def _make_default_group_draft(
    index: int,
    cin: date,
    cout: date,
    *,
    rooms: Optional[list[dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Crea un dizionario bozza per un gruppo della serie (`_make_default_group_draft`).

    Args:
        index (int): Indice 0-based del gruppo.
        cin (date): Data di arrivo del gruppo.
        cout (date): Data di partenza del gruppo.
        rooms (Optional[list[dict[str, Any]]]): Eventuali righe camera iniziali.

    Returns:
        dict[str, Any]: Dizionario gruppo completo.
    """
    eff_cout = cout if cout > cin else (cin + timedelta(days=1))
    room_list = deepcopy(rooms) if rooms else [_make_empty_room_draft(cin, eff_cout)]
    for r in room_list:
        r.setdefault("check_in", cin)
        r.setdefault("check_out", eff_cout)
    return {
        "group_id": None,
        "display_order": index,
        "label": f"Gruppo {index + 1}",
        "check_in": cin,
        "check_out": eff_cout,
        "rooms": room_list,
        "supplements": [],
        "discount_type": "NONE",
        "discount_amount": 0.0,
        "discount_reason": "",
        "notes": "",
        "pms_reservation_code": None,
        "pms_inserted_at": None,
        "pms_insertion_notes": None,
    }


class GroupSeriesPanel(QWidget):
    """Pannello compatto Master-Detail per gestire Serie di Gruppi fino a 50+ partenze (`GroupSeriesPanel`).

    Mostra in alto la tabella riepilogativa di tutti i gruppi con sottototale e stato PMS e in basso
    l'editor dettagliato del solo gruppo selezionato, mantenendo l'interfaccia fluida anche su 30+ gruppi.

    Attributes:
        _mode (WorkflowMode): Modalità di lavoro corrente (`GroupSeriesQuoteMode` / `GroupSeriesConfirmationMode`).
        _on_change (Optional[Callable[[], None]]): Callback notificato a ogni modifica dei dati della serie.
        _on_insert_group_pms (Optional[Callable[[int], None]]): Callback per inserire nel PMS il gruppo selezionato.
        _groups (list[dict[str, Any]]): Stato bozza completo di tutti i gruppi della serie.
        _selected_index (int): Indice 0-based del gruppo attualmente aperto nell'editor di dettaglio.
        _active_room_rows (list[RoomRowComponent]): Componenti camera attivi per il solo gruppo selezionato.
        _active_supp_rows (list[SupplementRowComponent]): Componenti supplemento attivi per il solo gruppo selezionato.
        _catalog_snapshot (Optional[CatalogSnapshot]): Ultimo snapshot cataloghi caricato.
        _inherited_rate_plan_name (Optional[str]): Nome del piano tariffario globale del documento.
        _signals_enabled (bool): Flag di soppressione notifiche esterne durante load/clear.
        _internal_updating (bool): Guard anti-rientranza durante il popolamento dell'editor attivo.
    """

    def __init__(
        self,
        *,
        mode: Optional[WorkflowMode] = None,
        on_change: Optional[Callable[[], None]] = None,
        on_insert_group_pms: Optional[Callable[[int], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il pannello Master-Detail della Serie di Gruppi (`__init__`).

        Args:
            mode (Optional[WorkflowMode]): Modalità di lavoro iniziale.
            on_change (Optional[Callable[[], None]]): Callback invocato a ogni modifica dati.
            on_insert_group_pms (Optional[Callable[[int], None]]): Callback per avvio PMS sul gruppo attivo.
            parent (Optional[QWidget]): Widget genitore PyQt6 opzionale.
        """
        super().__init__(parent)
        self._mode: WorkflowMode = mode or WorkflowModeFactory.from_selection(
            DocumentKind.QUOTATION, is_group=True, is_group_series=True
        )
        self._on_change = on_change
        self._on_insert_group_pms = on_insert_group_pms
        self._groups: list[dict[str, Any]] = []
        self._selected_index: int = -1
        self._active_room_rows: list[RoomRowComponent] = []
        self._active_supp_rows: list[SupplementRowComponent] = []
        self._catalog_snapshot: Optional[CatalogSnapshot] = None
        self._inherited_rate_plan_name: Optional[str] = None
        self._signals_enabled: bool = True
        self._internal_updating: bool = False
        self._last_active_cin: date = date.today()
        self._last_active_cout: date = date.today() + timedelta(days=1)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        # 1. Banner riepilogo serie live
        self.summary_banner = QLabel()
        self.summary_banner.setWordWrap(True)
        self.summary_banner.setStyleSheet(
            "background-color: #f0f9ff; border: 1px solid #bae6fd; border-radius: 6px; "
            "padding: 6px 10px; color: #0c4a6e; font-weight: bold; font-size: 11px;"
        )
        root.addWidget(self.summary_banner)

        # 2. Toolbar azioni serie (due righe compatte per adattarsi al pannello sinistro 380-420px)
        tb_row1 = QHBoxLayout()
        tb_row1.setSpacing(4)
        self.add_group_btn = QPushButton(self.tr("➕ Gruppo"))
        self.add_group_btn.setToolTip(self.tr("Aggiunge un nuovo gruppo in coda alla serie"))
        self.add_group_btn.clicked.connect(self.add_group)

        self.dup_group_btn = QPushButton(self.tr("📋 Duplica"))
        self.dup_group_btn.setToolTip(self.tr("Duplica il gruppo selezionato spostando le date di +7 giorni"))
        self.dup_group_btn.clicked.connect(self.duplicate_selected_group)

        self.bulk_gen_btn = QPushButton(self.tr("⚡ Genera / Importa..."))
        self.bulk_gen_btn.setStyleSheet(
            "QPushButton { background-color: #0284c7; color: #ffffff; font-weight: bold; "
            "border-radius: 4px; padding: 4px 8px; font-size: 11px; } "
            "QPushButton:hover { background-color: #0369a1; }"
        )
        self.bulk_gen_btn.setToolTip(
            self.tr("Genera o importa rapidamente più gruppi (es. 30 partenze annuali) con modello camere e stagionalità")
        )
        self.bulk_gen_btn.clicked.connect(self.open_series_generator_dialog)

        tb_row1.addWidget(self.add_group_btn)
        tb_row1.addWidget(self.dup_group_btn)
        tb_row1.addWidget(self.bulk_gen_btn, 1)
        root.addLayout(tb_row1)

        tb_row2 = QHBoxLayout()
        tb_row2.setSpacing(4)
        self.move_up_btn = QPushButton(self.tr("↑ Su"))
        self.move_up_btn.clicked.connect(lambda: self.move_selected_group(-1))
        self.move_down_btn = QPushButton(self.tr("↓ Giù"))
        self.move_down_btn.clicked.connect(lambda: self.move_selected_group(1))
        self.remove_group_btn = QPushButton(self.tr("🗑 Rimuovi"))
        self.remove_group_btn.setStyleSheet(
            "QPushButton { color: #b91c1c; border: 1px solid #fecaca; background-color: #fef2f2; "
            "border-radius: 4px; padding: 3px 8px; font-size: 11px; } "
            "QPushButton:hover { background-color: #fee2e2; }"
        )
        self.remove_group_btn.clicked.connect(self.remove_selected_group)
        tb_row2.addWidget(self.move_up_btn)
        tb_row2.addWidget(self.move_down_btn)
        tb_row2.addStretch()
        tb_row2.addWidget(self.remove_group_btn)
        root.addLayout(tb_row2)

        # 3. Tabella Master compatta dei gruppi
        self.groups_table = QTableWidget(0, 5)
        self.groups_table.setHorizontalHeaderLabels(
            [
                self.tr("# / Gruppo"),
                self.tr("Date"),
                self.tr("Cam./Pax"),
                self.tr("Sottototale"),
                self.tr("PMS"),
            ]
        )
        self.groups_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.groups_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.groups_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.groups_table.verticalHeader().setVisible(False)
        self.groups_table.setAlternatingRowColors(True)
        self.groups_table.setMinimumHeight(130)
        self.groups_table.setMaximumHeight(220)
        hdr = self.groups_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col_i in (1, 2, 3, 4):
            hdr.setSectionResizeMode(col_i, QHeaderView.ResizeMode.ResizeToContents)
        self.groups_table.currentCellChanged.connect(self._on_table_selection_changed)
        root.addWidget(self.groups_table)

        # 4. Editor Dettaglio del singolo gruppo attivo
        self.detail_box = QGroupBox(self.tr("Dettaglio Gruppo Selezionato"))
        detail_layout = QVBoxLayout(self.detail_box)
        detail_layout.setContentsMargins(8, 10, 8, 8)
        detail_layout.setSpacing(6)

        meta_form = QFormLayout()
        meta_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        meta_form.setSpacing(5)

        self.group_label_edit = QLineEdit()
        self.group_label_edit.setPlaceholderText(self.tr("es. Gruppo 1 / Tour Primavera"))
        self.group_label_edit.textChanged.connect(self._on_active_group_meta_changed)

        dates_row = QHBoxLayout()
        dates_row.setSpacing(4)
        self.group_cin_edit = QDateEdit()
        self.group_cin_edit.setCalendarPopup(True)
        self.group_cin_edit.setDisplayFormat("dd/MM/yyyy")
        self.group_cin_edit.dateChanged.connect(self._on_active_group_cin_changed)

        self.group_cout_edit = QDateEdit()
        self.group_cout_edit.setCalendarPopup(True)
        self.group_cout_edit.setDisplayFormat("dd/MM/yyyy")
        self.group_cout_edit.dateChanged.connect(self._on_active_group_cout_changed)

        dates_row.addWidget(self.group_cin_edit)
        dates_row.addWidget(QLabel("→"))
        dates_row.addWidget(self.group_cout_edit)

        meta_form.addRow(self.tr("Nome Gruppo:"), self.group_label_edit)
        meta_form.addRow(self.tr("Date Gruppo:"), dates_row)
        detail_layout.addLayout(meta_form)

        # Stato PMS & pulsante inserimento singolo gruppo nel PMS
        pms_bar = QHBoxLayout()
        self.active_pms_status_lbl = QLabel(self.tr("PMS: Non ancora inserito"))
        self.active_pms_status_lbl.setStyleSheet("font-size: 11px; color: #64748b;")
        self.insert_group_pms_btn = QPushButton(self.tr("🏨 Inserisci Gruppo nel PMS"))
        self.insert_group_pms_btn.setStyleSheet(
            "QPushButton { background-color: #7c3aed; color: #ffffff; font-weight: bold; "
            "border-radius: 4px; padding: 4px 8px; font-size: 11px; } "
            "QPushButton:hover { background-color: #6d28d9; }"
        )
        self.insert_group_pms_btn.clicked.connect(self._on_insert_group_pms_clicked)
        pms_bar.addWidget(self.active_pms_status_lbl, 1)
        pms_bar.addWidget(self.insert_group_pms_btn)
        detail_layout.addLayout(pms_bar)

        # Camere del gruppo attivo
        self.active_rooms_layout = QVBoxLayout()
        self.active_rooms_layout.setSpacing(6)
        detail_layout.addLayout(self.active_rooms_layout)

        self.add_active_room_btn = QPushButton(self.tr("➕ Aggiungi Camera al Gruppo"))
        self.add_active_room_btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.add_active_room_btn.clicked.connect(self._add_room_to_active_group)
        detail_layout.addWidget(self.add_active_room_btn)

        # Sezione collassabile: Extra / Supplementi Gruppo
        self.group_supp_toggle_btn = QPushButton(self.tr("➕ Extra / Supplementi Gruppo ▼"))
        self.group_supp_toggle_btn.setCheckable(True)
        self.group_supp_toggle_btn.setChecked(False)
        self.group_supp_toggle_btn.setStyleSheet(
            "QPushButton { text-align: left; background-color: #f8fafc; border: 1px solid #cbd5e1; "
            "border-radius: 4px; padding: 4px 8px; font-weight: 600; font-size: 11px; color: #334155; } "
            "QPushButton:checked { background-color: #e0f2fe; border-color: #0284c7; color: #0369a1; }"
        )
        self.group_supp_toggle_btn.toggled.connect(self._toggle_group_supps_container)
        detail_layout.addWidget(self.group_supp_toggle_btn)

        self.group_supp_container = QWidget()
        gs_lay = QVBoxLayout(self.group_supp_container)
        gs_lay.setContentsMargins(4, 4, 4, 4)
        gs_lay.setSpacing(5)

        gs_bar = QHBoxLayout()
        self.group_supp_combo = QComboBox()
        self.group_supp_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.group_add_supp_btn = QPushButton(self.tr("➕ Catalogo"))
        self.group_add_supp_btn.clicked.connect(self._add_catalog_supplement_to_active_group)
        self.group_add_custom_supp_btn = QPushButton(self.tr("✏️ Libero"))
        self.group_add_custom_supp_btn.clicked.connect(self._add_custom_supplement_to_active_group)
        gs_bar.addWidget(self.group_supp_combo, 1)
        gs_bar.addWidget(self.group_add_supp_btn)
        gs_bar.addWidget(self.group_add_custom_supp_btn)
        gs_lay.addLayout(gs_bar)

        self.active_supps_layout = QVBoxLayout()
        self.active_supps_layout.setSpacing(5)
        gs_lay.addLayout(self.active_supps_layout)
        self.group_supp_container.setVisible(False)
        detail_layout.addWidget(self.group_supp_container)

        # Sezione collassabile: Sconto & Note Gruppo
        self.group_disc_toggle_btn = QPushButton(self.tr("🏷 Sconto & Note Gruppo ▼"))
        self.group_disc_toggle_btn.setCheckable(True)
        self.group_disc_toggle_btn.setChecked(False)
        self.group_disc_toggle_btn.setStyleSheet(
            "QPushButton { text-align: left; background-color: #f8fafc; border: 1px solid #cbd5e1; "
            "border-radius: 4px; padding: 4px 8px; font-weight: 600; font-size: 11px; color: #334155; } "
            "QPushButton:checked { background-color: #e0f2fe; border-color: #0284c7; color: #0369a1; }"
        )
        self.group_disc_toggle_btn.toggled.connect(self._toggle_group_disc_container)
        detail_layout.addWidget(self.group_disc_toggle_btn)

        self.group_disc_container = QWidget()
        gd_form = QFormLayout(self.group_disc_container)
        gd_form.setContentsMargins(4, 4, 4, 4)
        gd_form.setSpacing(5)
        self.group_disc_type = QComboBox()
        self.group_disc_type.addItems(["NONE", "FIXED", "PERCENTAGE"])
        self.group_disc_type.currentIndexChanged.connect(self._on_active_group_meta_changed)
        self.group_disc_amount = QDoubleSpinBox()
        self.group_disc_amount.setRange(0.0, 1000000.0)
        self.group_disc_amount.setDecimals(2)
        self.group_disc_amount.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.group_disc_amount.valueChanged.connect(self._on_active_group_meta_changed)
        self.group_disc_reason = QLineEdit()
        self.group_disc_reason.setPlaceholderText(self.tr("Motivo sconto gruppo (opzionale)"))
        self.group_disc_reason.textChanged.connect(self._on_active_group_meta_changed)
        self.group_notes_edit = QPlainTextEdit()
        self.group_notes_edit.setPlaceholderText(self.tr("Note specifiche per questo gruppo (opzionale)..."))
        self.group_notes_edit.setMaximumHeight(64)
        self.group_notes_edit.textChanged.connect(self._on_active_group_meta_changed)
        gd_form.addRow(self.tr("Tipo Sconto:"), self.group_disc_type)
        gd_form.addRow(self.tr("Valore Sconto:"), self.group_disc_amount)
        gd_form.addRow(self.tr("Motivo:"), self.group_disc_reason)
        gd_form.addRow(self.tr("Note Gruppo:"), self.group_notes_edit)
        self.group_disc_container.setVisible(False)
        detail_layout.addWidget(self.group_disc_container)

        # Sottototale live del gruppo attivo
        self.active_subtotal_lbl = QLabel(self.tr("Sottototale Gruppo: 0,00 €"))
        self.active_subtotal_lbl.setStyleSheet(
            "background-color: #eff6ff; border: 1px solid #bfdbfe; border-radius: 4px; "
            "padding: 6px 8px; color: #1d4ed8; font-weight: bold; font-size: 12px;"
        )
        detail_layout.addWidget(self.active_subtotal_lbl)

        root.addWidget(self.detail_box)
        self._refresh_group_supp_selector()
        self._update_summary_and_table()

    # ------------------------------------------------------------------
    # Gestione catalogo, modalità e segnali esterni
    # ------------------------------------------------------------------

    def _get_catalog_snapshot(self) -> CatalogSnapshot:
        """Restituisce lo snapshot cataloghi attivo caricandolo pigramente se necessario (`_get_catalog_snapshot`).

        Returns:
            CatalogSnapshot: Snapshot immutabile dei cataloghi remoti.
        """
        if self._catalog_snapshot is None:
            self._catalog_snapshot = CatalogSnapshot.load_remote(get_ui_lang_code())
        return self._catalog_snapshot

    def refresh_catalog(self, catalog_snapshot: Optional[CatalogSnapshot] = None) -> None:
        """Aggiorna i cataloghi su editor attivo e combo supplementi (`refresh_catalog`).

        Args:
            catalog_snapshot (Optional[CatalogSnapshot]): Snapshot cataloghi opzionale già caricato.
        """
        self._catalog_snapshot = catalog_snapshot or CatalogSnapshot.load_remote(get_ui_lang_code())
        settings = CatalogHttpCache.get_system_settings()
        prev_int = self._internal_updating
        self._internal_updating = True
        try:
            for r_comp in self._active_room_rows:
                r_comp.refresh_catalog(None, settings, catalog_snapshot=self._catalog_snapshot)
                r_comp.set_inherited_rate_plan_label(self._inherited_rate_plan_name)
            self._refresh_group_supp_selector()
        finally:
            self._internal_updating = prev_int

    def apply_workflow_mode(self, mode: WorkflowMode) -> None:
        """Applica la modalità operativa corrente ai controlli camera attivi (`apply_workflow_mode`).

        Args:
            mode (WorkflowMode): Modalità attiva (`GroupSeriesQuoteMode` o `GroupSeriesConfirmationMode`).
        """
        self._mode = mode
        for r_comp in self._active_room_rows:
            r_comp.apply_workflow_mode(mode)

    def set_inherited_rate_plan_label(self, plan_name: Optional[str]) -> None:
        """Aggiorna l'etichetta '-- Come da Documento (...) --' sulle camere del gruppo attivo (`set_inherited_rate_plan_label`).

        Args:
            plan_name (Optional[str]): Nome del piano tariffario globale del documento o `None`.
        """
        self._inherited_rate_plan_name = (plan_name or "").strip() or None
        for r_comp in self._active_room_rows:
            r_comp.set_inherited_rate_plan_label(self._inherited_rate_plan_name)

    def disconnect_signals(self) -> None:
        """Disabilita temporaneamente la propagazione delle notifiche esterne (`disconnect_signals`)."""
        self._signals_enabled = False

    def connect_signals(self, on_change: Optional[Callable[[], None]] = None) -> None:
        """Riabilita la propagazione delle notifiche esterne (`connect_signals`).

        Args:
            on_change (Optional[Callable[[], None]]): Eventuale nuovo callback esterno.
        """
        if on_change is not None:
            self._on_change = on_change
        self._signals_enabled = True

    def _emit_change(self) -> None:
        """Notifica il controller genitore se i segnali esterni sono attivi (`_emit_change`)."""
        if self._signals_enabled and not self._internal_updating and self._on_change is not None:
            self._on_change()

    # ------------------------------------------------------------------
    # Visibilità sezioni collassabili
    # ------------------------------------------------------------------

    def _toggle_group_supps_container(self, checked: bool) -> None:
        """Mostra o nasconde il pannello Extra/Supplementi del gruppo attivo (`_toggle_group_supps_container`).

        Args:
            checked (bool): Stato espanso.
        """
        self.group_supp_container.setVisible(checked)
        self._update_collapsible_headers()

    def _toggle_group_disc_container(self, checked: bool) -> None:
        """Mostra o nasconde il pannello Sconto e Note del gruppo attivo (`_toggle_group_disc_container`).

        Args:
            checked (bool): Stato espanso.
        """
        self.group_disc_container.setVisible(checked)
        self._update_collapsible_headers()

    def _update_collapsible_headers(self) -> None:
        """Aggiorna i testi dei pulsanti collassabili con conteggio badge (`_update_collapsible_headers`)."""
        s_cnt = len(self._active_supp_rows)
        s_arrow = "▲" if self.group_supp_container.isVisible() else "▼"
        s_badge = f" ({s_cnt})" if s_cnt else ""
        self.group_supp_toggle_btn.setText(self.tr("➕ Extra / Supplementi Gruppo{badge} {arrow}").format(badge=s_badge, arrow=s_arrow))

        has_dn = bool(
            (self.group_disc_type.currentText() != "NONE" and self.group_disc_amount.value() > 0)
            or self.group_notes_edit.toPlainText().strip()
        )
        d_arrow = "▲" if self.group_disc_container.isVisible() else "▼"
        d_badge = self.tr(" (attivo)") if has_dn else ""
        self.group_disc_toggle_btn.setText(self.tr("🏷 Sconto & Note Gruppo{badge} {arrow}").format(badge=d_badge, arrow=d_arrow))

    def _refresh_group_supp_selector(self) -> None:
        """Popola la combobox dei supplementi di catalogo applicabili al gruppo attivo (`_refresh_group_supp_selector`)."""
        ui_lang = get_ui_lang_code()
        self.group_supp_combo.blockSignals(True)
        self.group_supp_combo.clear()
        self.group_supp_combo.addItem(self.tr("-- Supplemento catalogo --"), None)
        for s in CatalogHttpCache.get_items("supplements"):
            if getattr(s, "id", None) is None:
                continue
            s_name = s.get_localized("name", ui_lang)
            price = float(getattr(s, "default_price", 0.0) or 0.0)
            self.group_supp_combo.addItem(f"{s_name} ({price:.2f} €)", int(s.id))
        self.group_supp_combo.blockSignals(False)

    # ------------------------------------------------------------------
    # Sincronizzazione Editor Attivo <-> Draft
    # ------------------------------------------------------------------

    @staticmethod
    def _room_component_to_draft(comp: RoomRowComponent) -> dict[str, Any]:
        """Serializza una `RoomRowComponent` nel dizionario bozza interno (`_room_component_to_draft`).

        Args:
            comp (RoomRowComponent): Componente riga camera PyQt6.

        Returns:
            dict[str, Any]: Dizionario camera conservabile in memoria.
        """
        is_foc = comp.is_complimentary
        return {
            "room_type_id": comp.room_combo.currentData(),
            "board_basis_id": comp.board_combo.currentData(),
            "rate_plan_id": comp.rate_plan_combo.currentData(),
            "quantity": comp.quantity,
            "adults": comp.adults,
            "children": comp.children,
            "infants": comp.infants,
            "unit_price": 0.0 if is_foc else float(comp.price_spin.value()),
            "rate_type": str(comp.rate_type_combo.currentData() or "PER_NIGHT"),
            "check_in": comp.check_in_date.toPyDate(),
            "check_out": comp.check_out_date.toPyDate(),
            "is_complimentary": is_foc,
            "daily_prices": list(comp.get_daily_prices()),
            "stay_note": comp.stay_note_edit.text().strip(),
            "cleaning_note": comp.cleaning_note_edit.text().strip(),
            "meal_note": comp.meal_note_edit.text().strip(),
            "loaded_room_snapshot": deepcopy(comp.loaded_room_snapshot),
            "loaded_board_snapshot": deepcopy(comp.loaded_board_snapshot),
            "loaded_rate_plan_snapshot": deepcopy(comp.loaded_rate_plan_snapshot),
        }

    @staticmethod
    def _supp_component_to_draft(comp: SupplementRowComponent) -> Optional[dict[str, Any]]:
        """Serializza una `SupplementRowComponent` nel dizionario bozza interno (`_supp_component_to_draft`).

        Args:
            comp (SupplementRowComponent): Componente riga supplemento PyQt6.

        Returns:
            Optional[dict[str, Any]]: Dizionario supplemento oppure `None` se deselezionato.
        """
        if not comp.checkbox.isChecked():
            return None
        meta = comp.get_pos_metadata()
        try:
            qty = max(1, int(comp.qty_combo.currentText().strip()))
        except (ValueError, TypeError):
            qty = 1
        name_val = (
            comp.name_edit.text().strip()
            if comp.name_edit is not None
            else comp.checkbox.text().strip()
        )
        return {
            "supplement_id": comp.supplement_id,
            "name": name_val,
            "description": getattr(comp, "_custom_description", "") or "",
            "quantity": qty,
            "unit_price": float(comp.price_spin.value()),
            "pricing_logic": comp.pricing_logic.value,
            "duration_units": getattr(comp, "duration_units", None),
            "is_name_custom": bool(getattr(comp, "is_name_custom", False)),
            "pms_product_id": meta.get("pms_product_id"),
            "pms_charge_category_id": meta.get("pms_charge_category_id"),
            "pms_charge_category_name": str(meta.get("pms_charge_category_name") or ""),
            "pms_vat_id": meta.get("pms_vat_id"),
            "pms_vat_rate": meta.get("pms_vat_rate"),
            "pms_description": str(meta.get("pms_description") or ""),
            "send_to_pms": bool(meta.get("send_to_pms", False)),
            "target_room_index": meta.get("target_room_index"),
        }

    def _flush_active_group_to_draft(self) -> None:
        """Riversa i valori correnti dell'editor di dettaglio nel dizionario del gruppo attivo (`_flush_active_group_to_draft`)."""
        if self._internal_updating:
            return
        if not (0 <= self._selected_index < len(self._groups)):
            return
        grp = self._groups[self._selected_index]
        grp["label"] = self.group_label_edit.text().strip() or f"Gruppo {self._selected_index + 1}"
        cin = self.group_cin_edit.date().toPyDate()
        cout = self.group_cout_edit.date().toPyDate()
        if cout <= cin:
            cout = cin + timedelta(days=1)
        grp["check_in"] = cin
        grp["check_out"] = cout
        grp["rooms"] = [self._room_component_to_draft(r) for r in self._active_room_rows]
        supps_out: list[dict[str, Any]] = []
        for s_comp in self._active_supp_rows:
            sd = self._supp_component_to_draft(s_comp)
            if sd is not None:
                supps_out.append(sd)
        grp["supplements"] = supps_out
        grp["discount_type"] = self.group_disc_type.currentText() or "NONE"
        grp["discount_amount"] = float(self.group_disc_amount.value())
        grp["discount_reason"] = self.group_disc_reason.text().strip()
        grp["notes"] = self.group_notes_edit.toPlainText().strip()

    def _clear_active_editor_widgets(self) -> None:
        """Rimuove tutti i widget camera e supplemento dell'editor di dettaglio (`_clear_active_editor_widgets`)."""
        for r_comp in list(self._active_room_rows):
            r_comp.disconnect_signals()
            self.active_rooms_layout.removeWidget(r_comp.widget)
            r_comp.widget.deleteLater()
        self._active_room_rows.clear()

        for s_comp in list(self._active_supp_rows):
            s_comp.disconnect_signals()
            self.active_supps_layout.removeWidget(s_comp.widget)
            s_comp.widget.deleteLater()
        self._active_supp_rows.clear()

    def _create_room_row_from_draft(
        self,
        r_draft: dict[str, Any],
        grp_cin: date,
        grp_cout: date,
        catalog_snapshot: CatalogSnapshot,
    ) -> RoomRowComponent:
        """Istanzia e popola una `RoomRowComponent` a partire da un dizionario bozza (`_create_room_row_from_draft`).

        Args:
            r_draft (dict[str, Any]): Dizionario bozza camera.
            grp_cin (date): Data check-in del gruppo.
            grp_cout (date): Data check-out del gruppo.
            catalog_snapshot (CatalogSnapshot): Snapshot cataloghi.

        Returns:
            RoomRowComponent: Riga camera popolata e connessa.
        """
        r_cin = _to_date(r_draft.get("check_in"), grp_cin)
        r_cout = _to_date(r_draft.get("check_out"), grp_cout)
        if r_cout <= r_cin:
            r_cout = r_cin + timedelta(days=1)

        comp = RoomRowComponent(
            default_cin=_to_qdate(r_cin),
            default_cout=_to_qdate(r_cout),
            mode=self._mode,
            on_change=self._on_active_group_data_changed,
            on_remove=self._remove_room_from_active_group,
            on_fetch_web=None,
        )
        comp.populate_catalog(None, catalog_snapshot=catalog_snapshot)
        comp.set_inherited_rate_plan_label(self._inherited_rate_plan_name)

        rt_id = r_draft.get("room_type_id")
        if rt_id is not None:
            rt_idx = comp.room_combo.findData(rt_id)
            if rt_idx >= 0:
                comp.room_combo.setCurrentIndex(rt_idx)

        bb_id = r_draft.get("board_basis_id")
        if bb_id is not None:
            bb_idx = comp.board_combo.findData(bb_id)
            if bb_idx >= 0:
                comp.board_combo.setCurrentIndex(bb_idx)
        elif r_draft.get("loaded_board_snapshot") and (r_draft["loaded_board_snapshot"].get("name") or ""):
            bb_name = str(r_draft["loaded_board_snapshot"]["name"]).strip().lower()
            matched_id = catalog_snapshot.board_name_to_id.get(bb_name)
            if matched_id is not None:
                bb_idx = comp.board_combo.findData(matched_id)
                if bb_idx >= 0:
                    comp.board_combo.setCurrentIndex(bb_idx)

        rp_id = r_draft.get("rate_plan_id")
        if rp_id is not None:
            rp_idx = comp.rate_plan_combo.findData(rp_id)
            if rp_idx >= 0:
                comp.rate_plan_combo.setCurrentIndex(rp_idx)

        qty_str = str(max(1, int(r_draft.get("quantity") or 1)))
        if comp.qty_combo.findText(qty_str) < 0:
            comp.qty_combo.addItem(qty_str)
        comp.qty_combo.setCurrentText(qty_str)

        ad_str = str(max(0, int(r_draft.get("adults", 2))))
        if comp.adults_combo.findText(ad_str) < 0:
            comp.adults_combo.addItem(ad_str)
        comp.adults_combo.setCurrentText(ad_str)

        ch_str = str(max(0, int(r_draft.get("children", 0))))
        if comp.children_combo.findText(ch_str) < 0:
            comp.children_combo.addItem(ch_str)
        comp.children_combo.setCurrentText(ch_str)

        inf_str = str(max(0, int(r_draft.get("infants", 0))))
        if comp.infants_combo.findText(inf_str) < 0:
            comp.infants_combo.addItem(inf_str)
        comp.infants_combo.setCurrentText(inf_str)

        rate_code = str(r_draft.get("rate_type") or self._mode.default_room_rate_code)
        r_idx = comp.rate_type_combo.findData(rate_code)
        if r_idx >= 0:
            comp.rate_type_combo.setCurrentIndex(r_idx)

        is_foc = bool(r_draft.get("is_complimentary", False))
        comp.complimentary_check.setChecked(is_foc)
        if not is_foc and r_draft.get("daily_prices"):
            comp.set_daily_prices(r_draft["daily_prices"], auto_expand=True)
        else:
            comp.price_spin.setValue(0.0 if is_foc else max(0.0, float(r_draft.get("unit_price") or 0.0)))

        comp.stay_note_edit.setText(str(r_draft.get("stay_note") or ""))
        comp.cleaning_note_edit.setText(str(r_draft.get("cleaning_note") or ""))
        comp.meal_note_edit.setText(str(r_draft.get("meal_note") or ""))
        has_notes = bool(comp.stay_note_edit.text().strip() or comp.cleaning_note_edit.text().strip() or comp.meal_note_edit.text().strip())
        comp._set_notes_expanded(has_notes)

        comp.loaded_room_snapshot = deepcopy(r_draft.get("loaded_room_snapshot"))
        comp.loaded_board_snapshot = deepcopy(r_draft.get("loaded_board_snapshot"))
        comp.loaded_rate_plan_snapshot = deepcopy(r_draft.get("loaded_rate_plan_snapshot"))

        comp.connect_signals(self._on_active_group_data_changed)
        return comp

    def _get_active_group_nights_and_guests(self) -> tuple[int, int]:
        """Calcola notti e ospiti correnti del gruppo aperto nell'editor (`_get_active_group_nights_and_guests`).

        Returns:
            tuple[int, int]: Coppia `(stay_nights, total_guests)` entrambi `>= 1`.
        """
        cin = self.group_cin_edit.date().toPyDate()
        cout = self.group_cout_edit.date().toPyDate()
        nights = max(1, (cout - cin).days)
        guests = (
            max(
                1,
                sum((r.adults + r.children + r.infants) * r.quantity for r in self._active_room_rows),
            )
            if self._active_room_rows
            else 2
        )
        return nights, guests

    def _sync_active_group_supplements_context(self) -> None:
        """Aggiorna notti e ospiti correnti su tutte le righe supplemento del gruppo attivo (`_sync_active_group_supplements_context`)."""
        nights, guests = self._get_active_group_nights_and_guests()
        for s_comp in self._active_supp_rows:
            if hasattr(s_comp, "update_stay_context"):
                s_comp.update_stay_context(nights, guests)

    def _create_supp_row_from_draft(self, s_draft: dict[str, Any]) -> SupplementRowComponent:
        """Istanzia una `SupplementRowComponent` attiva per il gruppo corrente (`_create_supp_row_from_draft`).

        Args:
            s_draft (dict[str, Any]): Dizionario bozza supplemento.

        Returns:
            SupplementRowComponent: Componente supplemento pronto nell'editor.
        """
        spec = dict(s_draft)
        spec.setdefault("unit_price", float(spec.get("default_price", 0.0) or 0.0))
        spec.setdefault("quantity", 1)
        spec.setdefault("pricing_logic", "PER_STAY")
        stay_nights, total_guests = self._get_active_group_nights_and_guests()
        comp = SupplementRowComponent(
            spec,
            on_change=self._on_active_group_data_changed,
            max_quantity=50,
            on_remove=self._remove_supp_from_active_group,
            on_duplicate=self._duplicate_supp_in_active_group,
            is_custom_row=bool(spec.get("supplement_id") is None),
            stay_nights=stay_nights,
            total_guests=total_guests,
        )
        comp.checkbox.setChecked(True)
        comp.widget.show()
        return comp

    def _load_active_group_into_editor(self) -> None:
        """Popola l'editor di dettaglio con i dati del gruppo selezionato (`_load_active_group_into_editor`)."""
        prev_int = self._internal_updating
        self._internal_updating = True
        try:
            self._clear_active_editor_widgets()
            if not (0 <= self._selected_index < len(self._groups)):
                self.detail_box.setTitle(self.tr("Nessun gruppo selezionato"))
                self.detail_box.setEnabled(False)
                self.active_subtotal_lbl.setText(self.tr("Sottototale Gruppo: 0,00 €"))
                return

            self.detail_box.setEnabled(True)
            grp = self._groups[self._selected_index]
            grp_cin = _to_date(grp.get("check_in"))
            grp_cout = _to_date(grp.get("check_out"), grp_cin + timedelta(days=1))
            if grp_cout <= grp_cin:
                grp_cout = grp_cin + timedelta(days=1)
            self._last_active_cin = grp_cin
            self._last_active_cout = grp_cout

            lbl = str(grp.get("label") or f"Gruppo {self._selected_index + 1}")
            self.detail_box.setTitle(
                self.tr("Dettaglio Gruppo #{idx} — {label}").format(idx=self._selected_index + 1, label=lbl)
            )
            self.group_label_edit.setText(lbl)
            self.group_cin_edit.setDate(_to_qdate(grp_cin))
            self.group_cout_edit.setDate(_to_qdate(grp_cout))

            # Stato PMS gruppo attivo
            pms_code = str(grp.get("pms_reservation_code") or "").strip()
            pms_at = _parse_iso_datetime(grp.get("pms_inserted_at"))
            if pms_code or pms_at is not None:
                ts = pms_at.strftime("%d/%m/%Y %H:%M") if pms_at else ""
                code_part = f"#{pms_code}" if pms_code else "OK"
                self.active_pms_status_lbl.setText(
                    self.tr("PMS: ✓ Inserito ({code}){ts}").format(code=code_part, ts=f" · {ts}" if ts else "")
                )
                self.active_pms_status_lbl.setStyleSheet("font-size: 11px; color: #166534; font-weight: bold;")
            else:
                self.active_pms_status_lbl.setText(self.tr("PMS: Non ancora inserito"))
                self.active_pms_status_lbl.setStyleSheet("font-size: 11px; color: #64748b;")

            catalog_snapshot = self._get_catalog_snapshot()
            for idx_r, r_draft in enumerate(grp.get("rooms") or [], start=1):
                r_comp = self._create_room_row_from_draft(r_draft, grp_cin, grp_cout, catalog_snapshot)
                r_comp.set_title(self.tr("Camera {idx}").format(idx=idx_r))
                self.active_rooms_layout.addWidget(r_comp.widget)
                self._active_room_rows.append(r_comp)

            for s_draft in grp.get("supplements") or []:
                s_comp = self._create_supp_row_from_draft(s_draft)
                self.active_supps_layout.addWidget(s_comp.widget)
                self._active_supp_rows.append(s_comp)

            has_supps = len(self._active_supp_rows) > 0
            self.group_supp_toggle_btn.setChecked(has_supps)
            self.group_supp_container.setVisible(has_supps)

            disc_t = str(grp.get("discount_type") or "NONE").upper()
            d_idx = self.group_disc_type.findText(disc_t)
            self.group_disc_type.setCurrentIndex(d_idx if d_idx >= 0 else 0)
            self.group_disc_amount.setValue(float(grp.get("discount_amount") or 0.0))
            self.group_disc_reason.setText(str(grp.get("discount_reason") or ""))
            self.group_notes_edit.setPlainText(str(grp.get("notes") or ""))
            has_dn = bool((disc_t != "NONE" and float(grp.get("discount_amount") or 0.0) > 0) or (grp.get("notes") or "").strip())
            self.group_disc_toggle_btn.setChecked(has_dn)
            self.group_disc_container.setVisible(has_dn)

            self._update_collapsible_headers()
            self._update_active_group_subtotal_label()
        finally:
            self._internal_updating = prev_int

    # ------------------------------------------------------------------
    # Calcolo metriche & aggiornamento tabella Master
    # ------------------------------------------------------------------

    @staticmethod
    def _build_lightweight_domain_group(grp: dict[str, Any], index: int) -> GroupSeriesItem:
        """Costruisce un `GroupSeriesItem` leggero per il calcolo esatto Decimal di sottototali e riepilogo (`_build_lightweight_domain_group`).

        Args:
            grp (dict[str, Any]): Dizionario bozza del gruppo.
            index (int): Indice 0-based del gruppo.

        Returns:
            GroupSeriesItem: Entità di dominio leggera per calcolo totali.
        """
        cin = _to_date(grp.get("check_in"))
        cout = _to_date(grp.get("check_out"), cin + timedelta(days=1))
        if cout <= cin:
            cout = cin + timedelta(days=1)

        rooms_dom: list[RoomLineItem] = []
        for r in grp.get("rooms") or []:
            r_cin = _to_date(r.get("check_in"), cin)
            r_cout = _to_date(r.get("check_out"), cout)
            if r_cout <= r_cin:
                r_cout = r_cin + timedelta(days=1)
            is_foc = bool(r.get("is_complimentary", False))
            try:
                rt_enum = RateType(str(r.get("rate_type") or "PER_NIGHT"))
            except ValueError:
                rt_enum = RateType.PER_NIGHT
            rooms_dom.append(
                RoomLineItem(
                    room_type_id=r.get("room_type_id"),
                    board_basis_id=r.get("board_basis_id"),
                    quantity=max(1, int(r.get("quantity") or 1)),
                    unit_price=0.0 if is_foc else max(0.0, float(r.get("unit_price") or 0.0)),
                    rate_type=rt_enum,
                    snapshot_room_name="",
                    snapshot_room_description="",
                    snapshot_board_name="",
                    snapshot_board_description="",
                    occupancy=PartyComposition(
                        adults=max(0, int(r.get("adults", 2))),
                        children=max(0, int(r.get("children", 0))),
                        infants=max(0, int(r.get("infants", 0))),
                    ),
                    custom_stay=StayPeriod(r_cin, r_cout),
                    is_complimentary=is_foc,
                    daily_prices=r.get("daily_prices") or (),
                )
            )

        supps_dom = []
        for s in grp.get("supplements") or []:
            try:
                logic = PricingLogic(str(s.get("pricing_logic") or "PER_STAY"))
            except ValueError:
                logic = PricingLogic.PER_STAY
            raw_dur = s.get("duration_units")
            supps_dom.append(
                AbstractSupplement.create(
                    supplement_id=s.get("supplement_id"),
                    quantity=max(1, int(s.get("quantity") or 1)),
                    default_price=max(0.0, float(s.get("unit_price", s.get("default_price", 0.0)) or 0.0)),
                    pricing_logic=logic,
                    snapshot_supplement_name=str(s.get("name") or ""),
                    duration_units=(int(raw_dur) if raw_dur is not None and int(raw_dur) > 0 else None),
                    is_name_custom=bool(s.get("is_name_custom", False)),
                )
            )

        try:
            d_kind = DiscountType(str(grp.get("discount_type") or "NONE").upper())
        except ValueError:
            d_kind = DiscountType.NONE

        return GroupSeriesItem(
            group_id=grp.get("group_id"),
            display_order=index,
            label=str(grp.get("label") or f"Gruppo {index + 1}"),
            stay_period=StayPeriod(cin, cout),
            rooms=rooms_dom,
            supplements=supps_dom,
            discount=Discount(
                kind=d_kind,
                amount=max(0.0, float(grp.get("discount_amount") or 0.0)),
                reason=str(grp.get("discount_reason") or ""),
            ),
            notes=str(grp.get("notes") or ""),
            pms_reservation_code=grp.get("pms_reservation_code"),
            pms_inserted_at=_parse_iso_datetime(grp.get("pms_inserted_at")),
            pms_insertion_notes=grp.get("pms_insertion_notes"),
        )

    def _update_active_group_subtotal_label(self) -> None:
        """Aggiorna l'etichetta sottototale del gruppo attivo (`_update_active_group_subtotal_label`)."""
        if not (0 <= self._selected_index < len(self._groups)):
            self.active_subtotal_lbl.setText(self.tr("Sottototale Gruppo: 0,00 €"))
            return
        g_dom = self._build_lightweight_domain_group(self._groups[self._selected_index], self._selected_index)
        self.active_subtotal_lbl.setText(
            self.tr("Sottototale Gruppo: {tot:,.2f} €  ({rooms} cam. · {pax} pax · {n} notti)").format(
                tot=g_dom.group_total,
                rooms=g_dom.total_rooms_count,
                pax=g_dom.total_guests,
                n=g_dom.effective_stay.nights,
            )
        )

    def _update_summary_and_table(self) -> None:
        """Rigenera righe della tabella Master e il banner riepilogativo della serie (`_update_summary_and_table`)."""
        prev_block = self.groups_table.blockSignals(True)
        try:
            self.groups_table.setRowCount(len(self._groups))
            total_rooms = 0
            total_guests = 0
            grand_total = 0.0
            pms_done = 0

            for idx, grp in enumerate(self._groups):
                g_dom = self._build_lightweight_domain_group(grp, idx)
                total_rooms += g_dom.total_rooms_count
                total_guests += g_dom.total_guests
                grand_total += g_dom.group_total
                if g_dom.is_pms_inserted:
                    pms_done += 1

                lbl_item = QTableWidgetItem(f"{idx + 1}. {g_dom.label}")
                cin_s = g_dom.effective_stay.check_in.strftime("%d/%m/%y")
                cout_s = g_dom.effective_stay.check_out.strftime("%d/%m/%y")
                dates_item = QTableWidgetItem(f"{cin_s}-{cout_s} ({g_dom.effective_stay.nights}n)")
                rp_item = QTableWidgetItem(f"{g_dom.total_rooms_count}c / {g_dom.total_guests}p")
                rp_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                tot_item = QTableWidgetItem(f"{g_dom.group_total:,.2f} €")
                tot_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

                if g_dom.is_pms_inserted:
                    code_s = (g_dom.pms_reservation_code or "").strip()
                    pms_item = QTableWidgetItem(f"✓ {code_s}" if code_s else "✓")
                    pms_item.setForeground(QColor("#166534"))
                else:
                    pms_item = QTableWidgetItem("—")
                    pms_item.setForeground(QColor("#94a3b8"))
                pms_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                self.groups_table.setItem(idx, 0, lbl_item)
                self.groups_table.setItem(idx, 1, dates_item)
                self.groups_table.setItem(idx, 2, rp_item)
                self.groups_table.setItem(idx, 3, tot_item)
                self.groups_table.setItem(idx, 4, pms_item)

            if 0 <= self._selected_index < len(self._groups):
                self.groups_table.selectRow(self._selected_index)

            pms_part = f"  |  PMS: {pms_done}/{len(self._groups)}" if len(self._groups) > 0 else ""
            self.summary_banner.setText(
                self.tr("📦 {n} gruppi  ·  {r} camere  ·  {p} ospiti  ·  Totale Serie: {tot:,.2f} €{pms}").format(
                    n=len(self._groups),
                    r=total_rooms,
                    p=total_guests,
                    tot=grand_total,
                    pms=pms_part,
                )
            )
            self._update_active_group_subtotal_label()
        finally:
            self.groups_table.blockSignals(prev_block)

    def _refresh_active_row_in_table(self) -> None:
        """Aggiorna rapidamente la sola riga attiva nella tabella Master e il banner (`_refresh_active_row_in_table`)."""
        self._flush_active_group_to_draft()
        self._update_summary_and_table()

    # ------------------------------------------------------------------
    # Eventi interattivi utente
    # ------------------------------------------------------------------

    def _on_table_selection_changed(
        self,
        current_row: int,
        _current_col: int,
        previous_row: int,
        _previous_col: int,
    ) -> None:
        """Cambia il gruppo aperto nell'editor di dettaglio salvando prima la bozza precedente (`_on_table_selection_changed`).

        Args:
            current_row (int): Nuova riga selezionata.
            _current_col (int): Colonna corrente (non usata).
            previous_row (int): Riga precedente.
            _previous_col (int): Colonna precedente (non usata).
        """
        if self._internal_updating:
            return
        if current_row == self._selected_index or current_row < 0 or current_row >= len(self._groups):
            return
        if 0 <= previous_row < len(self._groups):
            self._flush_active_group_to_draft()
        self._selected_index = current_row
        self._load_active_group_into_editor()
        self._update_summary_and_table()

    def _on_active_group_meta_changed(self, *_args) -> None:
        """Gestisce la modifica di nome, sconto o note del gruppo attivo (`_on_active_group_meta_changed`)."""
        if self._internal_updating:
            return
        self._refresh_active_row_in_table()
        self._update_collapsible_headers()
        if 0 <= self._selected_index < len(self._groups):
            lbl = self._groups[self._selected_index].get("label") or f"Gruppo {self._selected_index + 1}"
            self.detail_box.setTitle(
                self.tr("Dettaglio Gruppo #{idx} — {label}").format(idx=self._selected_index + 1, label=lbl)
            )
        self._emit_change()

    def _on_active_group_cin_changed(self, qd: QDate) -> None:
        """Sincronizza check-out e camere del gruppo attivo al cambio check-in (`_on_active_group_cin_changed`).

        Args:
            qd (QDate): Nuova data check-in.
        """
        if self._internal_updating:
            return
        new_cin = qd.toPyDate()
        old_cin = self._last_active_cin
        old_cout = self._last_active_cout
        nights = max(1, (old_cout - old_cin).days)
        new_cout = new_cin + timedelta(days=nights)

        prev_int = self._internal_updating
        self._internal_updating = True
        try:
            self.group_cout_edit.setDate(_to_qdate(new_cout))
            for r_comp in self._active_room_rows:
                if r_comp.check_in_date.toPyDate() == old_cin and r_comp.check_out_date.toPyDate() == old_cout:
                    r_comp.check_in_edit.setDate(_to_qdate(new_cin))
                    r_comp.check_out_edit.setDate(_to_qdate(new_cout))
                    r_comp.update_line_total_display()
            self._last_active_cin = new_cin
            self._last_active_cout = new_cout
        finally:
            self._internal_updating = prev_int

        self._refresh_active_row_in_table()
        self._emit_change()

    def _on_active_group_cout_changed(self, qd: QDate) -> None:
        """Sincronizza le camere del gruppo attivo al cambio check-out (`_on_active_group_cout_changed`).

        Args:
            qd (QDate): Nuova data check-out.
        """
        if self._internal_updating:
            return
        cin = self.group_cin_edit.date().toPyDate()
        new_cout = qd.toPyDate()
        if new_cout <= cin:
            new_cout = cin + timedelta(days=1)
            prev_b = self.group_cout_edit.blockSignals(True)
            self.group_cout_edit.setDate(_to_qdate(new_cout))
            self.group_cout_edit.blockSignals(prev_b)

        old_cout = self._last_active_cout
        prev_int = self._internal_updating
        self._internal_updating = True
        try:
            for r_comp in self._active_room_rows:
                if r_comp.check_out_date.toPyDate() == old_cout:
                    r_comp.check_out_edit.setDate(_to_qdate(new_cout))
                    r_comp.update_line_total_display()
            self._last_active_cout = new_cout
        finally:
            self._internal_updating = prev_int

        self._refresh_active_row_in_table()
        self._emit_change()

    def _on_active_group_data_changed(self, *_args) -> None:
        """Gestisce le modifiche provenienti da righe camera o supplementi del gruppo attivo (`_on_active_group_data_changed`)."""
        if self._internal_updating:
            return
        self._sync_active_group_supplements_context()
        self._refresh_active_row_in_table()
        self._update_collapsible_headers()
        self._emit_change()

    def _add_room_to_active_group(self) -> None:
        """Aggiunge una nuova riga camera al gruppo attivo (`_add_room_to_active_group`)."""
        if not (0 <= self._selected_index < len(self._groups)):
            self.add_group()
            return
        cin = self.group_cin_edit.date().toPyDate()
        cout = self.group_cout_edit.date().toPyDate()
        r_draft = _make_empty_room_draft(cin, cout, rate_type=self._mode.default_room_rate_code)
        comp = self._create_room_row_from_draft(r_draft, cin, cout, self._get_catalog_snapshot())
        self.active_rooms_layout.addWidget(comp.widget)
        self._active_room_rows.append(comp)
        for i, rc in enumerate(self._active_room_rows, start=1):
            rc.set_title(self.tr("Camera {idx}").format(idx=i))
        self._refresh_active_row_in_table()
        self._emit_change()

    def _remove_room_from_active_group(self, comp: RoomRowComponent) -> None:
        """Rimuove una riga camera dal gruppo attivo (`_remove_room_from_active_group`).

        Args:
            comp (RoomRowComponent): Componente camera da rimuovere.
        """
        if comp in self._active_room_rows:
            comp.disconnect_signals()
            self.active_rooms_layout.removeWidget(comp.widget)
            comp.widget.deleteLater()
            self._active_room_rows.remove(comp)
        for i, rc in enumerate(self._active_room_rows, start=1):
            rc.set_title(self.tr("Camera {idx}").format(idx=i))
        self._refresh_active_row_in_table()
        self._emit_change()

    def _add_catalog_supplement_to_active_group(self) -> None:
        """Aggiunge il supplemento selezionato dal catalogo al gruppo attivo (`_add_catalog_supplement_to_active_group`)."""
        supp_id = self.group_supp_combo.currentData()
        if not supp_id:
            return
        supp_obj = next(
            (s for s in CatalogHttpCache.get_items("supplements") if getattr(s, "id", None) == supp_id),
            None,
        )
        if supp_obj is None:
            return
        ui_lang = get_ui_lang_code()
        raw_logic = getattr(getattr(supp_obj, "pricing_logic", None), "value", getattr(supp_obj, "pricing_logic", "PER_STAY"))
        spec = {
            "supplement_id": int(supp_obj.id),
            "name": supp_obj.get_localized("name", ui_lang),
            "description": supp_obj.get_localized("description", ui_lang),
            "quantity": 1,
            "unit_price": float(getattr(supp_obj, "default_price", 0.0) or 0.0),
            "pricing_logic": str(raw_logic or "PER_STAY"),
            "pms_product_id": getattr(supp_obj, "pms_product_id", None),
            "pms_charge_category_id": getattr(supp_obj, "pms_charge_category_id", None),
            "pms_charge_category_name": str(getattr(supp_obj, "pms_charge_category_name", "") or ""),
            "pms_vat_id": getattr(supp_obj, "pms_vat_id", None),
            "pms_vat_rate": getattr(supp_obj, "pms_vat_rate", None),
            "pms_description": str(getattr(supp_obj, "pms_description", "") or ""),
            "send_to_pms": bool(getattr(supp_obj, "send_to_pms", False)),
        }
        comp = self._create_supp_row_from_draft(spec)
        self.active_supps_layout.addWidget(comp.widget)
        self._active_supp_rows.append(comp)
        self._update_collapsible_headers()
        self._refresh_active_row_in_table()
        self._emit_change()

    def _add_custom_supplement_to_active_group(self) -> None:
        """Aggiunge una riga supplemento libera al gruppo attivo (`_add_custom_supplement_to_active_group`)."""
        spec = {
            "supplement_id": None,
            "name": "",
            "description": "",
            "quantity": 1,
            "unit_price": 0.0,
            "pricing_logic": "PER_STAY",
        }
        comp = self._create_supp_row_from_draft(spec)
        self.active_supps_layout.addWidget(comp.widget)
        self._active_supp_rows.append(comp)
        self._update_collapsible_headers()
        self._refresh_active_row_in_table()
        self._emit_change()

    def _duplicate_supp_in_active_group(self, source_comp: SupplementRowComponent) -> None:
        """Duplica una riga supplemento nel gruppo attivo posizionando il clone subito sotto (`_duplicate_supp_in_active_group`).

        Args:
            source_comp (SupplementRowComponent): Riga sorgente da duplicare.
        """
        spec = source_comp.export_spec()
        comp = self._create_supp_row_from_draft(spec)
        try:
            idx = self._active_supp_rows.index(source_comp) + 1
        except ValueError:
            idx = len(self._active_supp_rows)
        self.active_supps_layout.insertWidget(idx, comp.widget)
        self._active_supp_rows.insert(idx, comp)
        self._update_collapsible_headers()
        self._refresh_active_row_in_table()
        self._emit_change()

    def _remove_supp_from_active_group(self, comp: SupplementRowComponent) -> None:
        """Rimuove un supplemento dal gruppo attivo (`_remove_supp_from_active_group`).

        Args:
            comp (SupplementRowComponent): Componente supplemento da rimuovere.
        """
        if comp in self._active_supp_rows:
            comp.disconnect_signals()
            self.active_supps_layout.removeWidget(comp.widget)
            comp.widget.deleteLater()
            self._active_supp_rows.remove(comp)
        self._update_collapsible_headers()
        self._refresh_active_row_in_table()
        self._emit_change()

    def _on_insert_group_pms_clicked(self) -> None:
        """Invoca il callback di inserimento PMS sul gruppo attivo (`_on_insert_group_pms_clicked`)."""
        self._flush_active_group_to_draft()
        if self._on_insert_group_pms is not None and 0 <= self._selected_index < len(self._groups):
            self._on_insert_group_pms(self._selected_index)

    # ------------------------------------------------------------------
    # Operazioni CRUD sui gruppi della Serie
    # ------------------------------------------------------------------

    def add_group(self) -> None:
        """Aggiunge un nuovo gruppo in coda alla serie e lo seleziona (`add_group`)."""
        self._flush_active_group_to_draft()
        if self._groups:
            last = self._groups[-1]
            last_cin = _to_date(last.get("check_in"))
            last_cout = _to_date(last.get("check_out"), last_cin + timedelta(days=2))
            nights = max(1, (last_cout - last_cin).days)
            new_cin = last_cin + timedelta(days=7)
            new_cout = new_cin + timedelta(days=nights)
        else:
            new_cin = date.today()
            new_cout = new_cin + timedelta(days=2)
        grp = _make_default_group_draft(len(self._groups), new_cin, new_cout)
        self._groups.append(grp)
        self._selected_index = len(self._groups) - 1
        self._load_active_group_into_editor()
        self._update_summary_and_table()
        self._emit_change()

    def duplicate_selected_group(self) -> None:
        """Duplica il gruppo selezionato spostando automaticamente le date di +7 giorni (`duplicate_selected_group`)."""
        self._flush_active_group_to_draft()
        if not (0 <= self._selected_index < len(self._groups)):
            self.add_group()
            return
        src = deepcopy(self._groups[self._selected_index])
        old_cin = _to_date(src.get("check_in"))
        old_cout = _to_date(src.get("check_out"), old_cin + timedelta(days=1))
        delta = timedelta(days=7)
        new_cin = old_cin + delta
        new_cout = old_cout + delta

        src["group_id"] = None
        src["display_order"] = len(self._groups)
        src["label"] = f"Gruppo {len(self._groups) + 1}"
        src["check_in"] = new_cin
        src["check_out"] = new_cout
        src["pms_reservation_code"] = None
        src["pms_inserted_at"] = None
        src["pms_insertion_notes"] = None
        for r in src.get("rooms") or []:
            r["check_in"] = _to_date(r.get("check_in"), old_cin) + delta
            r["check_out"] = _to_date(r.get("check_out"), old_cout) + delta

        self._groups.append(src)
        self._selected_index = len(self._groups) - 1
        self._load_active_group_into_editor()
        self._update_summary_and_table()
        self._emit_change()

    def move_selected_group(self, direction: int) -> None:
        """Sposta il gruppo selezionato in su (`-1`) o in giù (`+1`) nell'ordine della serie (`move_selected_group`).

        Args:
            direction (int): Spostamento relativo (`-1` o `+1`).
        """
        self._flush_active_group_to_draft()
        if not (0 <= self._selected_index < len(self._groups)):
            return
        target = self._selected_index + direction
        if not (0 <= target < len(self._groups)):
            return
        self._groups[self._selected_index], self._groups[target] = (
            self._groups[target],
            self._groups[self._selected_index],
        )
        for idx, g in enumerate(self._groups):
            g["display_order"] = idx
        self._selected_index = target
        self._load_active_group_into_editor()
        self._update_summary_and_table()
        self._emit_change()

    def remove_selected_group(self) -> None:
        """Rimuove il gruppo selezionato dalla serie mantenendo almeno un gruppo valido (`remove_selected_group`)."""
        self._flush_active_group_to_draft()
        if not (0 <= self._selected_index < len(self._groups)):
            return
        if len(self._groups) <= 1:
            QMessageBox.information(
                self,
                self.tr("Serie di Gruppi"),
                self.tr("Una Serie di Gruppi deve contenere almeno un gruppo."),
            )
            return
        self._groups.pop(self._selected_index)
        for idx, g in enumerate(self._groups):
            g["display_order"] = idx
        self._selected_index = min(self._selected_index, len(self._groups) - 1)
        self._load_active_group_into_editor()
        self._update_summary_and_table()
        self._emit_change()

    def open_series_generator_dialog(self) -> None:
        """Apre il dialogo `⚡ Genera / Importa Serie` per generare o aggiornare in blocco i gruppi (`open_series_generator_dialog`)."""
        self._flush_active_group_to_draft()
        seed_rooms: list[dict[str, Any]] = []
        if 0 <= self._selected_index < len(self._groups):
            seed_rooms = [
                r for r in (self._groups[self._selected_index].get("rooms") or [])
                if r.get("room_type_id") is not None
            ]
        dlg = GroupSeriesGeneratorDialog(
            catalog_snapshot=self._get_catalog_snapshot(),
            initial_rooms=seed_rooms or None,
            existing_groups_count=len(self._groups),
            parent=self,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        if dlg.apply_mode == "apply_rooms_to_existing":
            for grp in self._groups:
                cin = _to_date(grp.get("check_in"))
                cout = _to_date(grp.get("check_out"), cin + timedelta(days=1))
                priced = apply_seasonal_pricing(dlg.template_rooms, cin, dlg.seasons)
                for pr in priced:
                    pr["check_in"] = cin
                    pr["check_out"] = cout
                grp["rooms"] = priced
        elif dlg.apply_mode == "append":
            base_idx = len(self._groups)
            for offset, new_g in enumerate(dlg.generated_groups):
                new_g["display_order"] = base_idx + offset
                self._groups.append(new_g)
            self._selected_index = base_idx if base_idx < len(self._groups) else 0
        else:
            self._groups = list(dlg.generated_groups)
            self._selected_index = 0 if self._groups else -1

        for idx, g in enumerate(self._groups):
            g["display_order"] = idx
        self._load_active_group_into_editor()
        self._update_summary_and_table()
        self._emit_change()

    # ------------------------------------------------------------------
    # API pubbliche per GeneratorTab, conversione e PMS
    # ------------------------------------------------------------------

    def get_group_count(self) -> int:
        """Restituisce il numero totale di gruppi presenti nella serie (`get_group_count`).

        Returns:
            int: Conteggio gruppi.
        """
        return len(self._groups)

    def get_selected_group_index(self) -> int:
        """Restituisce l'indice 0-based del gruppo attualmente selezionato (`get_selected_group_index`).

        Returns:
            int: Indice selezionato oppure `0` se valido.
        """
        if 0 <= self._selected_index < len(self._groups):
            return self._selected_index
        return 0

    def get_pms_progress(self) -> tuple[int, int]:
        """Restituisce la coppia `(inseriti_in_pms, totale_gruppi)` (`get_pms_progress`).

        Returns:
            tuple[int, int]: Conteggio gruppi con stato PMS inserito e totale gruppi.
        """
        self._flush_active_group_to_draft()
        total = len(self._groups)
        done = sum(
            1
            for g in self._groups
            if bool(g.get("pms_inserted_at") or (g.get("pms_reservation_code") or "").strip())
        )
        return done, total

    def get_date_bounds(self) -> tuple[QDate, QDate]:
        """Restituisce la prima data di arrivo e l'ultima data di partenza dell'intera serie (`get_date_bounds`).

        Returns:
            tuple[QDate, QDate]: Coppia `(min_check_in, max_check_out)`.
        """
        self._flush_active_group_to_draft()
        if not self._groups:
            today = QDate.currentDate()
            return today, today.addDays(1)
        cins = [_to_date(g.get("check_in")) for g in self._groups]
        couts = [_to_date(g.get("check_out")) for g in self._groups]
        min_cin = min(cins)
        max_cout = max(couts)
        if max_cout <= min_cin:
            max_cout = min_cin + timedelta(days=1)
        return _to_qdate(min_cin), _to_qdate(max_cout)

    def get_groups_summary(self) -> list[dict[str, Any]]:
        """Restituisce l'elenco sintetico di tutti i gruppi per dialoghi di conversione/selezione (`get_groups_summary`).

        Returns:
            list[dict[str, Any]]: Dizionari riepilogativi per ciascun gruppo.
        """
        self._flush_active_group_to_draft()
        out: list[dict[str, Any]] = []
        for idx, grp in enumerate(self._groups):
            g_dom = self._build_lightweight_domain_group(grp, idx)
            out.append(
                {
                    "index": idx,
                    "group_id": grp.get("group_id"),
                    "label": g_dom.label,
                    "dates_str": (
                        f"{g_dom.effective_stay.check_in.strftime('%d/%m/%Y')} → "
                        f"{g_dom.effective_stay.check_out.strftime('%d/%m/%Y')} ({g_dom.effective_stay.nights}n)"
                    ),
                    "nights": g_dom.effective_stay.nights,
                    "rooms_count": g_dom.total_rooms_count,
                    "guests_count": g_dom.total_guests,
                    "group_total": g_dom.group_total,
                    "is_pms_inserted": g_dom.is_pms_inserted,
                    "pms_reservation_code": g_dom.pms_reservation_code,
                }
            )
        return out

    def keep_only_group_indices(self, indices: list[int]) -> None:
        """Filtra la serie mantenendo solo i gruppi agli indici indicati (es. dopo conversione Q → C) (`keep_only_group_indices`).

        Args:
            indices (list[int]): Indici 0-based dei gruppi confermati da conservare.
        """
        self._flush_active_group_to_draft()
        keep_set = {int(i) for i in indices if 0 <= int(i) < len(self._groups)}
        if not keep_set:
            return
        self._groups = [g for i, g in enumerate(self._groups) if i in keep_set]
        for idx, g in enumerate(self._groups):
            g["display_order"] = idx
        self._selected_index = 0 if self._groups else -1
        self._load_active_group_into_editor()
        self._update_summary_and_table()

    def seed_default_group(
        self,
        default_cin: QDate,
        default_cout: QDate,
        seed_rooms: Optional[list[dict[str, Any]]] = None,
    ) -> None:
        """Inizializza la serie con un gruppo predefinito se attualmente vuota (`seed_default_group`).

        Args:
            default_cin (QDate): Data di arrivo iniziale.
            default_cout (QDate): Data di partenza iniziale.
            seed_rooms (Optional[list[dict[str, Any]]]): Eventuali camere da migrare nel primo gruppo.
        """
        if self._groups:
            return
        cin = _to_date(default_cin)
        cout = _to_date(default_cout, cin + timedelta(days=1))
        self._groups = [_make_default_group_draft(0, cin, cout, rooms=seed_rooms)]
        self._selected_index = 0
        self._load_active_group_into_editor()
        self._update_summary_and_table()

    def clear_series(
        self,
        default_cin: Optional[QDate] = None,
        default_cout: Optional[QDate] = None,
    ) -> None:
        """Ripristina la serie allo stato iniziale vuoto con un gruppo bozza (`clear_series`).

        Args:
            default_cin (Optional[QDate]): Check-in iniziale opzionale.
            default_cout (Optional[QDate]): Check-out iniziale opzionale.
        """
        cin = _to_date(default_cin) if default_cin is not None else date.today()
        cout = _to_date(default_cout, cin + timedelta(days=1)) if default_cout is not None else (cin + timedelta(days=1))
        prev_int = self._internal_updating
        self._internal_updating = True
        try:
            self._groups = [_make_default_group_draft(0, cin, cout)]
            self._selected_index = 0
        finally:
            self._internal_updating = prev_int
        self._load_active_group_into_editor()
        self._update_summary_and_table()

    def load_from_groups(
        self,
        raw_groups: list[dict[str, Any]],
        doc_lang: str,
        catalog_snapshot: Optional[CatalogSnapshot] = None,
    ) -> None:
        """Carica una Serie di Gruppi dal payload JSON restituito dal Server (`load_from_groups`).

        Args:
            raw_groups (list[dict[str, Any]]): Elenco gruppi JSON (`doc.group_series`).
            doc_lang (str): Codice lingua del documento caricato (es. `'IT'`, `'EN'`).
            catalog_snapshot (Optional[CatalogSnapshot]): Snapshot cataloghi opzionale.
        """
        if catalog_snapshot is not None:
            self._catalog_snapshot = catalog_snapshot
        drafts: list[dict[str, Any]] = []
        for idx, gr in enumerate(raw_groups or []):
            if not isinstance(gr, dict):
                continue
            sp = gr.get("stay_period") or {}
            cin = _to_date(sp.get("check_in") or gr.get("check_in"))
            cout = _to_date(sp.get("check_out") or gr.get("check_out"), cin + timedelta(days=1))
            if cout <= cin:
                cout = cin + timedelta(days=1)

            rooms_list: list[dict[str, Any]] = []
            for rr in gr.get("rooms") or []:
                occ = rr.get("occupancy") or {}
                cstay = rr.get("custom_stay") or {}
                r_cin = _to_date(cstay.get("check_in") if isinstance(cstay, dict) else None, cin)
                r_cout = _to_date(cstay.get("check_out") if isinstance(cstay, dict) else None, cout)
                is_comp = bool(rr.get("is_complimentary", False))
                rooms_list.append(
                    {
                        "room_type_id": rr.get("room_type_id"),
                        "board_basis_id": rr.get("board_basis_id"),
                        "rate_plan_id": rr.get("rate_plan_id"),
                        "quantity": max(1, int(rr.get("quantity") or 1)),
                        "adults": int(occ.get("adults", 2)),
                        "children": int(occ.get("children", 0)),
                        "infants": int(occ.get("infants", 0)),
                        "unit_price": 0.0 if is_comp else float(rr.get("unit_price") or 0.0),
                        "rate_type": str(rr.get("rate_type") or "PER_NIGHT"),
                        "check_in": r_cin,
                        "check_out": r_cout,
                        "is_complimentary": is_comp,
                        "daily_prices": list(rr.get("daily_prices") or []),
                        "stay_note": str(rr.get("stay_note") or ""),
                        "cleaning_note": str(rr.get("cleaning_note") or ""),
                        "meal_note": str(rr.get("meal_note") or ""),
                        "loaded_room_snapshot": {
                            "room_type_id": rr.get("room_type_id"),
                            "lang": doc_lang,
                            "name": rr.get("snapshot_room_name") or "",
                            "description": rr.get("snapshot_room_description") or "",
                        },
                        "loaded_board_snapshot": {
                            "board_basis_id": rr.get("board_basis_id"),
                            "lang": doc_lang,
                            "name": rr.get("snapshot_board_name") or "",
                            "description": rr.get("snapshot_board_description") or "",
                        },
                        "loaded_rate_plan_snapshot": (
                            {
                                "rate_plan_id": rr.get("rate_plan_id"),
                                "lang": doc_lang,
                                "name": rr.get("snapshot_rate_plan_name") or "",
                                "conditions": rr.get("snapshot_rate_plan_conditions") or "",
                            }
                            if (rr.get("snapshot_rate_plan_name") or rr.get("snapshot_rate_plan_conditions"))
                            else None
                        ),
                    }
                )

            supps_list: list[dict[str, Any]] = []
            for sr in gr.get("supplements") or []:
                supps_list.append(
                    {
                        "supplement_id": sr.get("supplement_id"),
                        "name": str(sr.get("snapshot_supplement_name") or sr.get("name") or ""),
                        "description": str(sr.get("snapshot_supplement_description") or sr.get("description") or ""),
                        "quantity": max(1, int(sr.get("quantity") or 1)),
                        "unit_price": float(sr.get("default_price", sr.get("unit_price", 0.0)) or 0.0),
                        "pricing_logic": str(sr.get("pricing_logic") or "PER_STAY"),
                        "duration_units": (
                            int(sr["duration_units"])
                            if sr.get("duration_units") is not None and int(sr["duration_units"]) > 0
                            else None
                        ),
                        "is_name_custom": bool(sr.get("is_name_custom", False)),
                        "pms_product_id": sr.get("pms_product_id"),
                        "pms_charge_category_id": sr.get("pms_charge_category_id"),
                        "pms_charge_category_name": str(sr.get("pms_charge_category_name") or ""),
                        "pms_vat_id": sr.get("pms_vat_id"),
                        "pms_vat_rate": sr.get("pms_vat_rate"),
                        "pms_description": str(sr.get("pms_description") or ""),
                        "send_to_pms": bool(sr.get("send_to_pms", False)),
                        "target_room_index": sr.get("target_room_index"),
                    }
                )

            disc = gr.get("discount") or {}
            drafts.append(
                {
                    "group_id": gr.get("group_id"),
                    "display_order": int(gr.get("display_order", idx)),
                    "label": str(gr.get("label") or f"Gruppo {idx + 1}"),
                    "check_in": cin,
                    "check_out": cout,
                    "rooms": rooms_list or [_make_empty_room_draft(cin, cout)],
                    "supplements": supps_list,
                    "discount_type": str(disc.get("kind") or "NONE").upper(),
                    "discount_amount": float(disc.get("amount") or 0.0),
                    "discount_reason": str(disc.get("reason") or ""),
                    "notes": str(gr.get("notes") or ""),
                    "pms_reservation_code": gr.get("pms_reservation_code"),
                    "pms_inserted_at": gr.get("pms_inserted_at"),
                    "pms_insertion_notes": gr.get("pms_insertion_notes"),
                }
            )

        prev_int = self._internal_updating
        self._internal_updating = True
        try:
            self._groups = drafts or [_make_default_group_draft(0, date.today(), date.today() + timedelta(days=1))]
            self._selected_index = 0
        finally:
            self._internal_updating = prev_int
        self._load_active_group_into_editor()
        self._update_summary_and_table()

    def sync_pms_metadata_from_api_groups(self, api_groups: list[dict[str, Any]]) -> None:
        """Aggiorna gli ID gruppo e i metadati PMS locali dai dati freschi del Server senza perdere selezioni (`sync_pms_metadata_from_api_groups`).

        Args:
            api_groups (list[dict[str, Any]]): Lista gruppi dal payload `GET /api/v1/quotes/{id}`.
        """
        self._flush_active_group_to_draft()
        for idx, api_g in enumerate(api_groups or []):
            if idx >= len(self._groups) or not isinstance(api_g, dict):
                continue
            self._groups[idx]["group_id"] = api_g.get("group_id")
            self._groups[idx]["pms_reservation_code"] = api_g.get("pms_reservation_code")
            self._groups[idx]["pms_inserted_at"] = api_g.get("pms_inserted_at")
            self._groups[idx]["pms_insertion_notes"] = api_g.get("pms_insertion_notes")
        self._load_active_group_into_editor()
        self._update_summary_and_table()

    def get_validation_report(self) -> dict[str, Any]:
        """Ispeziona tutti i gruppi e le relative camere per la validazione pre-salvataggio (`get_validation_report`).

        Returns:
            dict[str, Any]: Dizionario con eventuali errori bloccanti (`error`), presenza di camere non-FOC
            a prezzo zero (`has_zero_price`), elenco `explicit_room_rps` e `all_rooms_have_rp`.
        """
        self._flush_active_group_to_draft()
        if not self._groups:
            return {
                "error": self.tr("Aggiungi almeno un gruppo alla Serie di Gruppi."),
                "has_zero_price": False,
                "explicit_room_rps": set(),
                "all_rooms_have_rp": False,
            }

        has_zero_price = False
        explicit_room_rps: set[int] = set()
        selected_rooms_count = 0
        rooms_with_rp_count = 0

        for g_idx, grp in enumerate(self._groups, start=1):
            g_label = str(grp.get("label") or f"Gruppo {g_idx}")
            cin = _to_date(grp.get("check_in"))
            cout = _to_date(grp.get("check_out"))
            if cout <= cin:
                return {
                    "error": self.tr("Il gruppo '{label}' ha data di check-out non successiva al check-in.").format(label=g_label),
                    "has_zero_price": False,
                    "explicit_room_rps": set(),
                    "all_rooms_have_rp": False,
                }
            rooms = grp.get("rooms") or []
            if not rooms:
                return {
                    "error": self.tr("Il gruppo '{label}' non contiene alcuna camera.").format(label=g_label),
                    "has_zero_price": False,
                    "explicit_room_rps": set(),
                    "all_rooms_have_rp": False,
                }
            for r_idx, rr in enumerate(rooms, start=1):
                r_cin = _to_date(rr.get("check_in"), cin)
                r_cout = _to_date(rr.get("check_out"), cout)
                if r_cout <= r_cin:
                    return {
                        "error": self.tr("Gruppo '{label}', Camera {r_idx}: check-out deve essere successivo al check-in.").format(
                            label=g_label, r_idx=r_idx
                        ),
                        "has_zero_price": False,
                        "explicit_room_rps": set(),
                        "all_rooms_have_rp": False,
                    }
                guests = int(rr.get("adults", 0)) + int(rr.get("children", 0)) + int(rr.get("infants", 0))
                if guests < 1:
                    return {
                        "error": self.tr("Gruppo '{label}', Camera {r_idx}: deve avere almeno un ospite.").format(
                            label=g_label, r_idx=r_idx
                        ),
                        "has_zero_price": False,
                        "explicit_room_rps": set(),
                        "all_rooms_have_rp": False,
                    }
                if rr.get("room_type_id") is None:
                    return {
                        "error": self.tr("Gruppo '{label}', Camera {r_idx}: seleziona la tipologia di alloggio.").format(
                            label=g_label, r_idx=r_idx
                        ),
                        "has_zero_price": False,
                        "explicit_room_rps": set(),
                        "all_rooms_have_rp": False,
                    }
                selected_rooms_count += 1
                is_foc = bool(rr.get("is_complimentary", False))
                if not is_foc and float(rr.get("unit_price") or 0.0) <= 0.0:
                    has_zero_price = True
                rp_id = rr.get("rate_plan_id")
                if rp_id is not None:
                    explicit_room_rps.add(int(rp_id))
                    rooms_with_rp_count += 1

        return {
            "error": None,
            "has_zero_price": has_zero_price,
            "explicit_room_rps": explicit_room_rps,
            "all_rooms_have_rp": selected_rooms_count > 0 and rooms_with_rp_count == selected_rooms_count,
        }

    def get_first_explicit_rate_plan_id(self) -> Optional[int]:
        """Restituisce il primo `rate_plan_id` esplicito trovato tra tutte le camere della serie (`get_first_explicit_rate_plan_id`).

        Returns:
            Optional[int]: Identificativo del primo piano tariffario trovato oppure `None`.
        """
        self._flush_active_group_to_draft()
        for grp in self._groups:
            for rr in grp.get("rooms") or []:
                rp_id = rr.get("rate_plan_id")
                if rp_id is not None:
                    return int(rp_id)
        return None

    def to_domain_groups(self, session: Any, lang: Language) -> list[GroupSeriesItem]:
        """Converte tutti i gruppi della serie in entità di dominio `GroupSeriesItem` localizzate (`to_domain_groups`).

        Args:
            session (Any): Parametro ignorato nel Thin Client HTTP.
            lang (Language): Lingua del documento da applicare ai testi di catalogo.

        Returns:
            list[GroupSeriesItem]: Lista ordinata di gruppi pronti per `Document.group_series`.
        """
        _ = session
        self._flush_active_group_to_draft()

        rt_by_id = {int(i.id): i for i in CatalogHttpCache.get_items("room_types") if getattr(i, "id", None) is not None}
        bb_by_id = {int(i.id): i for i in CatalogHttpCache.get_items("board_bases") if getattr(i, "id", None) is not None}
        rp_by_id = {int(i.id): i for i in CatalogHttpCache.get_items("rate_plans") if getattr(i, "id", None) is not None}
        supp_by_id = {int(i.id): i for i in CatalogHttpCache.get_items("supplements") if getattr(i, "id", None) is not None}

        result: list[GroupSeriesItem] = []
        for idx, grp in enumerate(self._groups):
            cin = _to_date(grp.get("check_in"))
            cout = _to_date(grp.get("check_out"), cin + timedelta(days=1))
            if cout <= cin:
                cout = cin + timedelta(days=1)

            domain_rooms: list[RoomLineItem] = []
            for rr in grp.get("rooms") or []:
                rt_id = rr.get("room_type_id")
                if rt_id is None:
                    continue
                rt_obj = rt_by_id.get(int(rt_id))
                r_snap = rr.get("loaded_room_snapshot") or {}
                if r_snap and r_snap.get("room_type_id") == rt_id and r_snap.get("lang") == lang.code and r_snap.get("name"):
                    room_name = str(r_snap["name"])
                    room_desc = str(r_snap.get("description") or "")
                elif rt_obj is not None:
                    room_name = rt_obj.get_localized("name", lang)
                    room_desc = rt_obj.get_localized("description", lang)
                else:
                    room_name = str(r_snap.get("name") or f"Camera #{rt_id}")
                    room_desc = str(r_snap.get("description") or "")

                bb_id = rr.get("board_basis_id")
                bb_obj = bb_by_id.get(int(bb_id)) if bb_id is not None else None
                b_snap = rr.get("loaded_board_snapshot") or {}
                if b_snap and b_snap.get("board_basis_id") == bb_id and b_snap.get("lang") == lang.code and b_snap.get("name"):
                    board_name = str(b_snap["name"])
                    board_desc = str(b_snap.get("description") or "")
                elif bb_obj is not None:
                    board_name = bb_obj.get_localized("name", lang)
                    board_desc = bb_obj.get_localized("description", lang)
                else:
                    board_name = str(b_snap.get("name") or "")
                    board_desc = str(b_snap.get("description") or "")

                rp_id = rr.get("rate_plan_id")
                rp_obj = rp_by_id.get(int(rp_id)) if rp_id is not None else None
                rp_snap = rr.get("loaded_rate_plan_snapshot") or {}
                if rp_id is not None and rp_snap and rp_snap.get("rate_plan_id") == rp_id and rp_snap.get("lang") == lang.code and rp_snap.get("name"):
                    rp_name = str(rp_snap["name"])
                    rp_cond = str(rp_snap.get("conditions") or "")
                elif rp_obj is not None:
                    rp_name = rp_obj.get_localized("name", lang)
                    rp_cond = rp_obj.get_localized("conditions_text", lang)
                else:
                    rp_name = ""
                    rp_cond = ""

                r_cin = _to_date(rr.get("check_in"), cin)
                r_cout = _to_date(rr.get("check_out"), cout)
                if r_cout <= r_cin:
                    r_cout = r_cin + timedelta(days=1)

                try:
                    rt_enum = RateType(str(rr.get("rate_type") or "PER_NIGHT"))
                except ValueError:
                    rt_enum = RateType.PER_NIGHT

                is_foc = bool(rr.get("is_complimentary", False))
                domain_rooms.append(
                    RoomLineItem(
                        room_type_id=int(rt_id),
                        board_basis_id=int(bb_id) if bb_id is not None else None,
                        quantity=max(1, int(rr.get("quantity") or 1)),
                        unit_price=0.0 if is_foc else max(0.0, float(rr.get("unit_price") or 0.0)),
                        rate_type=rt_enum,
                        snapshot_room_name=room_name,
                        snapshot_room_description=room_desc,
                        snapshot_board_name=board_name,
                        snapshot_board_description=board_desc,
                        occupancy=PartyComposition(
                            adults=max(0, int(rr.get("adults", 2))),
                            children=max(0, int(rr.get("children", 0))),
                            infants=max(0, int(rr.get("infants", 0))),
                        ),
                        custom_stay=StayPeriod(r_cin, r_cout),
                        rate_plan_id=int(rp_id) if rp_id is not None else None,
                        snapshot_rate_plan_name=rp_name,
                        snapshot_rate_plan_conditions=rp_cond,
                        stay_note=str(rr.get("stay_note") or ""),
                        cleaning_note=str(rr.get("cleaning_note") or ""),
                        meal_note=str(rr.get("meal_note") or ""),
                        is_complimentary=is_foc,
                        daily_prices=rr.get("daily_prices") or (),
                    )
                )

            domain_supps = []
            for sr in grp.get("supplements") or []:
                sid = sr.get("supplement_id")
                s_obj = supp_by_id.get(int(sid)) if sid is not None else None
                try:
                    logic = PricingLogic(str(sr.get("pricing_logic") or "PER_STAY"))
                except ValueError:
                    logic = PricingLogic.PER_STAY
                is_custom_nm = bool(sr.get("is_name_custom", False))
                s_name = str(sr.get("name") or "").strip()
                s_desc = str(sr.get("description") or "").strip()
                if s_obj is not None:
                    if not is_custom_nm:
                        s_name = s_obj.get_localized("name", lang) or s_name
                    if not s_desc:
                        s_desc = s_obj.get_localized("description", lang)
                if not s_name:
                    s_name = "Supplemento"
                raw_dur = sr.get("duration_units")
                domain_supps.append(
                    AbstractSupplement.create(
                        supplement_id=int(sid) if sid is not None else None,
                        quantity=max(1, int(sr.get("quantity") or 1)),
                        default_price=max(0.0, float(sr.get("unit_price", sr.get("default_price", 0.0)) or 0.0)),
                        pricing_logic=logic,
                        snapshot_supplement_name=s_name,
                        snapshot_supplement_description=s_desc,
                        pms_product_id=(str(sr["pms_product_id"]).strip() if sr.get("pms_product_id") else None),
                        pms_charge_category_id=(
                            str(sr["pms_charge_category_id"]).strip() if sr.get("pms_charge_category_id") else None
                        ),
                        pms_charge_category_name=str(sr.get("pms_charge_category_name") or "").strip(),
                        pms_vat_id=(str(sr["pms_vat_id"]).strip() if sr.get("pms_vat_id") else None),
                        pms_vat_rate=(float(sr["pms_vat_rate"]) if sr.get("pms_vat_rate") is not None else None),
                        pms_description=(s_name if is_custom_nm else (str(sr.get("pms_description") or "").strip() or s_name)),
                        send_to_pms=bool(sr.get("send_to_pms", False)),
                        target_room_index=sr.get("target_room_index"),
                        duration_units=(int(raw_dur) if raw_dur is not None and int(raw_dur) > 0 else None),
                        is_name_custom=is_custom_nm,
                    )
                )

            try:
                d_kind = DiscountType(str(grp.get("discount_type") or "NONE").upper())
            except ValueError:
                d_kind = DiscountType.NONE

            result.append(
                GroupSeriesItem(
                    group_id=grp.get("group_id"),
                    display_order=idx,
                    label=str(grp.get("label") or f"Gruppo {idx + 1}"),
                    stay_period=StayPeriod(cin, cout),
                    rooms=domain_rooms,
                    supplements=domain_supps,
                    discount=Discount(
                        kind=d_kind,
                        amount=max(0.0, float(grp.get("discount_amount") or 0.0)),
                        reason=str(grp.get("discount_reason") or ""),
                    ),
                    notes=str(grp.get("notes") or ""),
                    pms_reservation_code=grp.get("pms_reservation_code"),
                    pms_inserted_at=_parse_iso_datetime(grp.get("pms_inserted_at")),
                    pms_insertion_notes=grp.get("pms_insertion_notes"),
                )
            )
        return result
