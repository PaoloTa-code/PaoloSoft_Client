"""Modulo `features/night_audit/ui/night_audit_dialog.py` con la finestra operativa Controllo Addebiti Bar & Ristorante."""
from __future__ import annotations

from datetime import date, datetime
import logging
import os
import webbrowser
from typing import Any, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import get_core_service_client, get_document_service_client
from core.ui_ports import (
    create_background_task,
    create_email_send_dialog,
    create_messaging_send_dialog,
    stop_background_task,
)
from features.night_audit.domain import (
    DEPT_BAR,
    DEPT_EXTRA_BREAKFAST,
    DEPT_LABELS_IT,
    DEPT_POOL_BAR,
    DEPT_RESTAURANT,
    SCOPE_OTHER_DEPARTMENT,
    SCOPE_SUSPECT_OTHER_DEPARTMENT,
    SCOPE_TARGET_DEPARTMENT,
    STATUS_CLOSED,
    STATUS_OPEN,
    TARGET_DEPT_KEYS,
    format_bill_account_label,
    format_eur_it,
    format_post_it_summary,
    format_selected_departments_label,
    item_in_selected_departments,
    normalize_selected_departments,
    resolve_default_audit_date,
)
from features.night_audit.message_formatter import (
    DEFAULT_NIGHT_AUDIT_EMAIL_SUBJECT,
    DEFAULT_NIGHT_AUDIT_EMAIL_TEMPLATE,
    DEFAULT_NIGHT_AUDIT_WHATSAPP_TEMPLATE,
    build_night_audit_message_context,
    render_night_audit_template,
)
from features.night_audit.ui.night_audit_history_widget import NightAuditHistoryWidget

logger = logging.getLogger(__name__)

_DEPT_ICONS: dict[str, str] = {
    DEPT_BAR: "☕",
    DEPT_RESTAURANT: "🍽️",
    DEPT_POOL_BAR: "🏖️",
    DEPT_EXTRA_BREAKFAST: "🥐",
}

_TS_RESERVATION_URL_PREFIX = "https://hospitality-pms.teamsystem.cloud/booking/reservations/LIST/"


def _resolve_hotel_name(default: str = "") -> str:
    """Legge il nome struttura dalla cache HTTP del Thin Client (`_resolve_hotel_name`).

    Args:
        default (str): Valore di fallback.

    Returns:
        str: Nome struttura configurato.
    """
    try:
        from api_sdk.remote_catalogs import CatalogHttpCache

        name = (CatalogHttpCache.get_system_settings().hotel_name or "").strip()
        return name or default
    except Exception:
        return default


class NightAuditDialog(QDialog):
    """Finestra operativa PyQt6 per il Controllo Addebiti Bar, Ristorante, Bar Piscina e Colazioni Extra (`NightAuditDialog`).

    Offre due schede principali:
    1. **Verifica Giornaliera**: box Post-it pronto per il mazzo fisico (`dd/MM/yyyy Totale: € X,XX`),
       barra quadratura, 4 mini-card subtotali reparto cliccabili, filtri rapidi, tabella a 2 stati semplici
       (`☑ Spuntato` / `☐ Da verificare`) con avvisi informativi di reparto sospetto e badge `Conto chiuso`,
       pannello biglietti cartacei non presenti sul PMS, note turno, export PDF/Excel e invio Email/WhatsApp.
    2. **Storico Verifiche**: consultazione multi-giorno salvata su Firebird 5.0.

    Attributes:
        _session_data (Optional[dict[str, Any]]): Sessione attualmente visualizzata.
        _displayed_items (list[dict[str, Any]]): Elenco righe correntemente filtrate nella tabella.
        _is_populating_table (bool): Guardia contro segnali `itemChanged` durante il popolamento tabella.
        _active_worker (Any): Eventuale worker asincrono di sincronizzazione PMS.
        _dept_card_buttons (dict[str, QPushButton]): Mini-card cliccabili dei 4 reparti target.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        initial_date: Optional[date] = None,
        auto_load_saved: bool = True,
    ) -> None:
        """Inizializza la finestra Controllo Addebiti Bar & Ristorante (`__init__`).

        Args:
            parent (Optional[QWidget]): Finestra genitore PyQt6.
            initial_date (Optional[date]): Data iniziale da aprire; se omessa usa `resolve_default_audit_date()`.
            auto_load_saved (bool): Se `True`, carica l'eventuale sessione già salvata su Firebird per la data iniziale.
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Controllo Addebiti Bar & Ristorante (Night Audit)"))
        self.resize(1340, 860)

        self._session_data: Optional[dict[str, Any]] = None
        self._displayed_items: list[dict[str, Any]] = []
        self._is_populating_table: bool = False
        self._active_worker: Any = None
        self._dept_card_buttons: dict[str, QPushButton] = {}
        self._selected_departments: list[str] = list(TARGET_DEPT_KEYS)

        self._setup_ui(initial_date or resolve_default_audit_date())
        if auto_load_saved:
            self._load_last_selected_departments_best_effort()
            self._load_saved_session_for_current_date(silent_errors=True)

    # ------------------------------------------------------------------
    # Costruzione UI
    # ------------------------------------------------------------------

    def _setup_ui(self, init_date: date) -> None:
        """Costruisce il layout completo della finestra a 2 tab (`_setup_ui`).

        Args:
            init_date (date): Data iniziale da impostare sul selettore.
        """
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        self.verify_tab = QWidget()
        self._build_verify_tab(self.verify_tab, init_date)
        self.history_widget = NightAuditHistoryWidget(
            on_open_date=self._open_date_from_history,
            parent=self,
        )

        self.tabs.addTab(self.verify_tab, self.tr("🌙 Verifica Giornaliera"))
        self.tabs.addTab(self.history_widget, self.tr("📊 Riepilogo & Storico Periodo"))
        self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

    def _build_verify_tab(self, container: QWidget, init_date: date) -> None:
        """Costruisce la scheda operativa principale Verifica Giornaliera (`_build_verify_tab`).

        Args:
            container (QWidget): Widget contenitore del Tab 1.
            init_date (date): Data iniziale da visualizzare.
        """
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)

        # 1. Toolbar Data + Sync PMS + Stato Chiusura
        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)

        self.btn_prev_day = QPushButton("◀")
        self.btn_prev_day.setFixedWidth(30)
        self.btn_prev_day.clicked.connect(lambda: self._shift_date(-1))

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_edit.setDate(QDate(init_date.year, init_date.month, init_date.day))
        self.date_edit.dateChanged.connect(self._on_date_changed)

        self.btn_next_day = QPushButton("▶")
        self.btn_next_day.setFixedWidth(30)
        self.btn_next_day.clicked.connect(lambda: self._shift_date(1))

        self.btn_yesterday = QPushButton(self.tr("Ieri"))
        self.btn_yesterday.clicked.connect(self._set_yesterday)

        self.btn_today = QPushButton(self.tr("Oggi"))
        self.btn_today.clicked.connect(self._set_today)

        self.hotel_date_lbl = QLabel("")
        self.hotel_date_lbl.setStyleSheet(
            "background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; "
            "border-radius: 4px; padding: 3px 8px; font-size: 11px; font-weight: 600;"
        )
        self.hotel_date_lbl.setVisible(False)

        self.btn_sync_pms = QPushButton(self.tr("🔄 Sincronizza da TeamSystem PMS"))
        self.btn_sync_pms.setStyleSheet(
            "QPushButton { background-color: #0284C7; color: white; font-weight: 700; "
            "padding: 6px 14px; border-radius: 6px; border: none; }"
            "QPushButton:hover { background-color: #0369A1; }"
            "QPushButton:disabled { background-color: #94A3B8; }"
        )
        self.btn_sync_pms.clicked.connect(self.sync_from_pms)

        self.status_badge = QLabel(self.tr("Non sincronizzata"))
        self.status_badge.setStyleSheet(
            "background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; "
            "border-radius: 10px; padding: 3px 10px; font-weight: 700; font-size: 11px;"
        )

        self.btn_toggle_close = QPushButton(self.tr("✓ Segna Giornata Chiusa"))
        self.btn_toggle_close.clicked.connect(self._toggle_session_closed)

        top_bar.addWidget(QLabel(self.tr("Data addebiti:")))
        top_bar.addWidget(self.btn_prev_day)
        top_bar.addWidget(self.date_edit)
        top_bar.addWidget(self.btn_next_day)
        top_bar.addWidget(self.btn_yesterday)
        top_bar.addWidget(self.btn_today)
        top_bar.addWidget(self.hotel_date_lbl)
        top_bar.addSpacing(8)
        top_bar.addWidget(self.btn_sync_pms)
        top_bar.addStretch()
        top_bar.addWidget(self.status_badge)
        top_bar.addWidget(self.btn_toggle_close)
        layout.addLayout(top_bar)

        # Progress bar sincronizzazione live
        prog_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumHeight(14)
        self.progress_bar.setVisible(False)
        self.progress_lbl = QLabel("")
        self.progress_lbl.setStyleSheet("color: #475569; font-size: 11px;")
        self.progress_lbl.setVisible(False)
        prog_row.addWidget(self.progress_bar, 1)
        prog_row.addWidget(self.progress_lbl)
        layout.addLayout(prog_row)

        # 2. Fascia Riepilogo: Box Post-it + Card Quadratura
        summary_row = QHBoxLayout()
        summary_row.setSpacing(10)

        postit_frame = QFrame()
        postit_frame.setStyleSheet(
            "QFrame { background-color: #FEF9C3; border: 2px solid #EAB308; border-radius: 8px; }"
        )
        postit_lay = QHBoxLayout(postit_frame)
        postit_lay.setContentsMargins(14, 10, 12, 10)
        postit_text_col = QVBoxLayout()
        postit_text_col.setSpacing(2)
        self.post_it_kicker = QLabel(self.tr("📌 POST-IT MAZZO BIGLIETTI (SPUNTATI)"))
        self.post_it_kicker.setStyleSheet("color: #854D0E; font-size: 10px; font-weight: 700; border: none;")
        self.post_it_label = QLabel(format_post_it_summary(init_date, 0))
        post_it_font = QFont()
        post_it_font.setPointSize(15)
        post_it_font.setBold(True)
        self.post_it_label.setFont(post_it_font)
        self.post_it_label.setStyleSheet("color: #713F12; border: none;")
        self.post_it_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        postit_text_col.addWidget(self.post_it_kicker)
        postit_text_col.addWidget(self.post_it_label)
        postit_lay.addLayout(postit_text_col, 1)

        self.btn_copy_postit = QPushButton(self.tr("📋 Copia Post-it"))
        self.btn_copy_postit.setStyleSheet(
            "QPushButton { background-color: #FDE047; color: #713F12; font-weight: 700; "
            "border: 1px solid #CA8A04; border-radius: 6px; padding: 6px 10px; }"
            "QPushButton:hover { background-color: #FACC15; }"
        )
        self.btn_copy_postit.clicked.connect(self._copy_post_it)
        postit_lay.addWidget(self.btn_copy_postit)
        summary_row.addWidget(postit_frame, 5)

        quad_frame = QFrame()
        quad_frame.setStyleSheet(
            "QFrame { background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 8px; }"
        )
        quad_lay = QVBoxLayout(quad_frame)
        quad_lay.setContentsMargins(12, 8, 12, 8)
        quad_lay.setSpacing(4)

        self.quad_main_lbl = QLabel(self.tr("Totale PMS: € 0,00   |   Spuntato: € 0,00   |   Differenza: € 0,00"))
        self.quad_main_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #0F172A; border: none;")
        self.quad_sub_lbl = QLabel(self.tr("Spuntati: 0/0   •   Avvisi reparto: 0   •   Conti chiusi: 0   •   Biglietti mancanti: 0"))
        self.quad_sub_lbl.setStyleSheet("font-size: 11px; color: #475569; border: none;")
        quad_lay.addWidget(self.quad_main_lbl)
        quad_lay.addWidget(self.quad_sub_lbl)
        summary_row.addWidget(quad_frame, 6)
        layout.addLayout(summary_row)

        # 3. Quattro Mini-Card Subtotali Reparto (cliccabili come filtro rapido)
        dept_row = QHBoxLayout()
        dept_row.setSpacing(8)
        for dept_key in TARGET_DEPT_KEYS:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(46)
            btn.clicked.connect(lambda checked=False, dk=dept_key: self._on_dept_card_clicked(dk, checked))
            self._dept_card_buttons[dept_key] = btn
            dept_row.addWidget(btn, 1)
        self._refresh_dept_cards({})
        layout.addLayout(dept_row)

        # 4. Barra Filtri Rapidi
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(self.tr("🔍 Cerca camera, documento (SC/FT), importo, descrizione, ospite..."))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _t: self._apply_filters())

        self.btn_select_all_depts = QPushButton(self.tr("Tutti i reparti"))
        self.btn_select_all_depts.setToolTip(self.tr("Riattiva tutti e 4 i reparti nella verifica e nei report"))
        self.btn_select_all_depts.clicked.connect(self._select_all_departments)

        self.chk_only_suspect_other = QCheckBox(self.tr("🚨 Solo sospetti altri reparti"))
        self.chk_only_suspect_other.toggled.connect(lambda _c: self._apply_filters())

        self.chk_only_unchecked = QCheckBox(self.tr("Solo da spuntare"))
        self.chk_only_unchecked.toggled.connect(lambda _c: self._apply_filters())

        self.chk_only_mismatch = QCheckBox(self.tr("Solo avvisi reparto"))
        self.chk_only_mismatch.toggled.connect(lambda _c: self._apply_filters())

        self.chk_only_closed_bills = QCheckBox(self.tr("Solo conti chiusi"))
        self.chk_only_closed_bills.toggled.connect(lambda _c: self._apply_filters())

        self.chk_show_other_depts = QCheckBox(self.tr("Mostra anche altri reparti extra"))
        self.chk_show_other_depts.toggled.connect(lambda _c: self._apply_filters())

        self.btn_check_visible = QPushButton(self.tr("☑ Spunta visibili"))
        self.btn_check_visible.clicked.connect(lambda: self._batch_toggle_visible(True))

        self.btn_uncheck_visible = QPushButton(self.tr("☐ Deseleziona visibili"))
        self.btn_uncheck_visible.clicked.connect(lambda: self._batch_toggle_visible(False))

        filter_row.addWidget(self.search_edit, 2)
        filter_row.addWidget(self.btn_select_all_depts)
        filter_row.addWidget(self.chk_only_suspect_other)
        filter_row.addWidget(self.chk_only_unchecked)
        filter_row.addWidget(self.chk_only_mismatch)
        filter_row.addWidget(self.chk_only_closed_bills)
        filter_row.addWidget(self.chk_show_other_depts)
        filter_row.addWidget(self.btn_check_visible)
        filter_row.addWidget(self.btn_uncheck_visible)
        layout.addLayout(filter_row)

        # 5. Tabella Principale Addebiti (2 stati semplici + avvisi informativi)
        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            [
                "☑",
                self.tr("Camera"),
                self.tr("Ospite / Pren."),
                self.tr("Conto"),
                self.tr("Reparto PMS"),
                self.tr("Descrizione"),
                self.tr("Qtà"),
                self.tr("Importo €"),
                self.tr("Controllo Reparto"),
                self.tr("Note"),
            ]
        )
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(False)
        self.table.verticalHeader().setVisible(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._open_row_context_menu)
        self.table.itemChanged.connect(self._on_table_item_changed)

        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(0, 36)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self.table.setColumnWidth(3, 175)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 3)

        # 6. Sezione Inferiore: Biglietti Cartacei Non Presenti sul PMS + Note di turno
        bottom_split = QHBoxLayout()
        bottom_split.setSpacing(10)

        unm_grp = QGroupBox(self.tr("🧾 Biglietti Cartacei Non Presenti sul PMS (Anomalie)"))
        unm_lay = QVBoxLayout(unm_grp)
        unm_lay.setSpacing(6)

        form_row = QHBoxLayout()
        self.unm_room_edit = QLineEdit()
        self.unm_room_edit.setPlaceholderText(self.tr("Camera"))
        self.unm_room_edit.setMaximumWidth(80)

        self.unm_dept_combo = QComboBox()
        for dk in TARGET_DEPT_KEYS:
            self.unm_dept_combo.addItem(DEPT_LABELS_IT[dk], dk)

        self.unm_amount_spin = QDoubleSpinBox()
        self.unm_amount_spin.setRange(0.01, 99999.99)
        self.unm_amount_spin.setDecimals(2)
        self.unm_amount_spin.setPrefix("€ ")
        self.unm_amount_spin.setValue(10.0)
        self.unm_amount_spin.setMaximumWidth(105)

        self.unm_desc_edit = QLineEdit()
        self.unm_desc_edit.setPlaceholderText(self.tr("Descrizione biglietto..."))

        self.unm_note_edit = QLineEdit()
        self.unm_note_edit.setPlaceholderText(self.tr("Nota consegne..."))

        self.btn_add_unmatched = QPushButton(self.tr("+ Aggiungi"))
        self.btn_add_unmatched.clicked.connect(self._on_add_unmatched_ticket)

        form_row.addWidget(self.unm_room_edit)
        form_row.addWidget(self.unm_dept_combo)
        form_row.addWidget(self.unm_amount_spin)
        form_row.addWidget(self.unm_desc_edit, 1)
        form_row.addWidget(self.unm_note_edit, 1)
        form_row.addWidget(self.btn_add_unmatched)
        unm_lay.addLayout(form_row)

        self.unmatched_table = QTableWidget(0, 6)
        self.unmatched_table.setHorizontalHeaderLabels(
            [
                self.tr("Camera"),
                self.tr("Reparto"),
                self.tr("Importo"),
                self.tr("Descrizione"),
                self.tr("Note"),
                "",
            ]
        )
        self.unmatched_table.setMaximumHeight(110)
        self.unmatched_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.unmatched_table.verticalHeader().setVisible(False)
        uhdr = self.unmatched_table.horizontalHeader()
        uhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        uhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        uhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        uhdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        uhdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        uhdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        self.unmatched_table.setColumnWidth(5, 76)
        unm_lay.addWidget(self.unmatched_table)
        bottom_split.addWidget(unm_grp, 7)

        notes_grp = QGroupBox(self.tr("📝 Note di Turno / Consegne Mattino"))
        notes_lay = QVBoxLayout(notes_grp)
        notes_lay.setSpacing(6)
        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText(self.tr("Annotazioni per la reception del mattino o la direzione..."))
        self.btn_save_notes = QPushButton(self.tr("💾 Salva note"))
        self.btn_save_notes.clicked.connect(self._save_session_notes)
        notes_lay.addWidget(self.notes_edit)
        notes_lay.addWidget(self.btn_save_notes)
        notes_lay.addStretch()
        bottom_split.addWidget(notes_grp, 3)

        layout.addLayout(bottom_split)

        # 7. Barra Azioni Inferiore (Export PDF/Excel + Email/WhatsApp + Chiudi)
        footer_bar = QHBoxLayout()
        footer_bar.setSpacing(8)

        self.btn_export_pdf = QPushButton(self.tr("📄 Esporta PDF..."))
        self.btn_export_pdf.clicked.connect(self.export_pdf)

        self.btn_export_excel = QPushButton(self.tr("📊 Esporta Excel..."))
        self.btn_export_excel.clicked.connect(self.export_excel)

        self.btn_send_email = QPushButton(self.tr("✉️ Invia Email..."))
        self.btn_send_email.clicked.connect(self.open_email_dialog)

        self.btn_send_whatsapp = QPushButton(self.tr("💬 Invia WhatsApp..."))
        self.btn_send_whatsapp.clicked.connect(self.open_whatsapp_dialog)

        self.btn_close_dlg = QPushButton(self.tr("Chiudi"))
        self.btn_close_dlg.clicked.connect(self.accept)

        footer_bar.addWidget(self.btn_export_pdf)
        footer_bar.addWidget(self.btn_export_excel)
        footer_bar.addSpacing(8)
        footer_bar.addWidget(self.btn_send_email)
        footer_bar.addWidget(self.btn_send_whatsapp)
        footer_bar.addStretch()
        footer_bar.addWidget(self.btn_close_dlg)
        layout.addLayout(footer_bar)

    # ------------------------------------------------------------------
    # Gestione date & caricamento DB / Sync PMS
    # ------------------------------------------------------------------

    def current_audit_date(self) -> date:
        """Restituisce la data attualmente selezionata nel controllo (`current_audit_date`).

        Returns:
            date: Data operativa corrente.
        """
        qd = self.date_edit.date()
        return date(qd.year(), qd.month(), qd.day())

    def _shift_date(self, delta_days: int) -> None:
        """Sposta il selettore data avanti o indietro di `delta_days` giorni (`_shift_date`).

        Args:
            delta_days (int): Giorni da sommare (negativo per giorno precedente).
        """
        self.date_edit.setDate(self.date_edit.date().addDays(delta_days))

    def _set_today(self) -> None:
        """Imposta il selettore alla data solare odierna (`_set_today`)."""
        t = date.today()
        self.date_edit.setDate(QDate(t.year, t.month, t.day))

    def _set_yesterday(self) -> None:
        """Imposta il selettore alla data di ieri (`_set_yesterday`)."""
        t = date.today()
        self.date_edit.setDate(QDate(t.year, t.month, t.day).addDays(-1))

    def _on_date_changed(self, _qd: QDate) -> None:
        """Carica l'eventuale sessione salvata su Firebird al cambio data (`_on_date_changed`).

        Args:
            _qd (QDate): Nuova data selezionata nel controllo calendario.
        """
        self._load_saved_session_for_current_date(silent_errors=True)

    def _on_tab_changed(self, idx: int) -> None:
        """Aggiorna automaticamente lo Storico quando l'operatore seleziona il Tab 2 (`_on_tab_changed`).

        Args:
            idx (int): Indice della scheda selezionata.
        """
        if idx == 1:
            self.history_widget.refresh()

    def _open_date_from_history(self, target: date) -> None:
        """Riapre nel Tab 1 una giornata cliccata nello Storico (`_open_date_from_history`).

        Args:
            target (date): Data selezionata nello storico.
        """
        self.tabs.setCurrentIndex(0)
        self.date_edit.setDate(QDate(target.year, target.month, target.day))

    def _load_last_selected_departments_best_effort(self) -> None:
        """Carica l'ultima multiselezione reparti salvata nella configurazione Server (`_load_last_selected_departments_best_effort`)."""
        try:
            cfg = get_core_service_client().get_night_audit_config() or {}
            raw = cfg.get("last_selected_departments")
            if raw:
                self._selected_departments = list(normalize_selected_departments(raw))
                self._refresh_dept_cards({})
        except Exception as exc:
            logger.debug("Unable to preload last_selected_departments: %s", exc)

    def _load_saved_session_for_current_date(self, *, silent_errors: bool = False) -> None:
        """Carica la sessione salvata su Firebird per la data corrente senza interrogare il PMS (`_load_saved_session_for_current_date`).

        Args:
            silent_errors (bool): Se `True`, non mostra popup in caso di server non raggiungibile all'apertura.
        """
        target = self.current_audit_date()
        try:
            sess = get_core_service_client().get_night_audit_session(target)
            if sess is not None:
                self._apply_session_data(sess)
            else:
                self._clear_session_view(target)
        except Exception as exc:
            logger.debug("Could not load saved night audit session for %s: %s", target, exc)
            self._clear_session_view(target)
            if not silent_errors:
                QMessageBox.warning(
                    self,
                    self.tr("Errore caricamento"),
                    self.tr("Impossibile caricare la verifica salvata:\n{err}").format(err=str(exc)),
                )

    def _clear_session_view(self, target: date) -> None:
        """Pulisce la vista quando per la data scelta non esiste ancora alcuna sincronizzazione (`_clear_session_view`).

        Args:
            target (date): Data corrente senza dati salvati.
        """
        self._session_data = None
        self._displayed_items = []
        self._is_populating_table = True
        try:
            self.table.setRowCount(0)
            self.unmatched_table.setRowCount(0)
            self.notes_edit.setText("")
        finally:
            self._is_populating_table = False

        self.post_it_label.setText(format_post_it_summary(target, 0))
        self.quad_main_lbl.setText(self.tr("Totale PMS: € 0,00   |   Spuntato: € 0,00   |   Differenza: € 0,00"))
        self.quad_sub_lbl.setText(
            self.tr("Premi 'Sincronizza da TeamSystem PMS' per scaricare gli addebiti del giorno.")
        )
        self.status_badge.setText(self.tr("Non sincronizzata"))
        self.status_badge.setStyleSheet(
            "background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; "
            "border-radius: 10px; padding: 3px 10px; font-weight: 700; font-size: 11px;"
        )
        self.btn_toggle_close.setText(self.tr("✓ Segna Giornata Chiusa"))
        self.hotel_date_lbl.setVisible(False)
        self._refresh_dept_cards({})

    def sync_from_pms(self) -> None:
        """Avvia in background la sincronizzazione read-only da TeamSystem PMS con progress bar live (`sync_from_pms`)."""
        if self._active_worker is not None:
            stop_background_task(self._active_worker, timeout_ms=500, block=False)
            self._active_worker = None

        target = self.current_audit_date()
        self.btn_sync_pms.setEnabled(False)
        self.progress_bar.setRange(0, 5)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.progress_lbl.setText(self.tr("Connessione a TeamSystem PMS..."))
        self.progress_lbl.setVisible(True)

        def _task(progress_cb=None) -> dict[str, Any]:
            """Esegue in background la chiamata HTTP di sincronizzazione PMS (`_task`).

            Args:
                progress_cb: Callback opzionale `(step, total, message)` iniettata da `BackgroundTask`.

            Returns:
                dict[str, Any]: Payload sessione sincronizzata.
            """
            return get_core_service_client().sync_night_audit_session(
                target,
                headless=True,
                unattended=False,
                progress_cb=progress_cb,
            )

        worker = create_background_task(
            _task,
            pass_progress_cb=True,
            parent=self,
        )
        worker.step_progress.connect(self._on_sync_progress)
        worker.result_ready.connect(self._on_sync_finished)
        worker.error.connect(self._on_sync_error)
        worker.finished.connect(worker.deleteLater)
        self._active_worker = worker
        worker.start()

    def _on_sync_progress(self, step: int, total: int, message: str) -> None:
        """Aggiorna barra di avanzamento durante la lettura Layer 1 dal PMS (`_on_sync_progress`).

        Args:
            step (int): Passo corrente.
            total (int): Passi totali stimati.
            message (str): Stato descrittivo ricevuto dal Server.
        """
        self.progress_bar.setRange(0, max(1, int(total or 5)))
        self.progress_bar.setValue(min(int(step or 0), max(1, int(total or 5))))
        if message:
            self.progress_lbl.setText(str(message))

    def _on_sync_finished(self, session_data: dict[str, Any]) -> None:
        """Applica alla UI la sessione sincronizzata e riconciliata dal Server (`_on_sync_finished`).

        Args:
            session_data (dict[str, Any]): Payload sessione completo restituito dal Server.
        """
        self.btn_sync_pms.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_lbl.setVisible(False)
        self._active_worker = None
        self._apply_session_data(session_data)

        warnings = [w for w in (session_data.get("warnings") or []) if str(w).strip()]
        if warnings:
            QMessageBox.information(
                self,
                self.tr("Avvisi Sincronizzazione PMS"),
                "\n".join(f"• {w}" for w in warnings),
            )

    def _on_sync_error(self, err: Any) -> None:
        """Mostra un messaggio diagnostico se la sincronizzazione PMS fallisce (`_on_sync_error`).

        Args:
            err (Any): Eccezione o testo errore dal worker.
        """
        self.btn_sync_pms.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_lbl.setVisible(False)
        self._active_worker = None
        QMessageBox.warning(
            self,
            self.tr("Errore Sincronizzazione PMS"),
            self.tr("Impossibile scaricare gli addebiti da TeamSystem PMS:\n{err}").format(err=str(err)),
        )

    # ------------------------------------------------------------------
    # Rendering stato, totali, card reparto e tabella filtrata
    # ------------------------------------------------------------------

    def _apply_session_data(self, session_data: dict[str, Any]) -> None:
        """Aggiorna tutti i pannelli UI (Post-it, Quadratura, 4 Reparti, Tabella, Mancanti, Note) (`_apply_session_data`).

        Args:
            session_data (dict[str, Any]): Payload completo di sessione.
        """
        self._session_data = dict(session_data or {})
        totals = self._session_data.get("totals") or {}

        # Multiselezione reparti della sessione (se presente nel payload Server)
        sess_depts = self._session_data.get("selected_departments") or totals.get("selected_departments")
        if sess_depts:
            self._selected_departments = list(normalize_selected_departments(sess_depts))

        eff_depts = list(normalize_selected_departments(self._selected_departments))
        is_partial = len(eff_depts) < len(TARGET_DEPT_KEYS)
        dept_short_lbl = format_selected_departments_label(eff_depts, short=True)

        # Badge data alberghiera PMS
        hotel_iso = str(self._session_data.get("pms_hotel_date") or "").strip()
        if hotel_iso:
            try:
                hd_it = datetime.strptime(hotel_iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
            except ValueError:
                hd_it = hotel_iso
            self.hotel_date_lbl.setText(self.tr("Data PMS: {d}").format(d=hd_it))
            self.hotel_date_lbl.setVisible(True)
        else:
            self.hotel_date_lbl.setVisible(False)

        # Stato chiusura (mostra anche l'eventuale perimetro parziale dei reparti verificati)
        status = str(self._session_data.get("status") or STATUS_OPEN).upper()
        if status == STATUS_CLOSED:
            badge_txt = (
                self.tr("Chiuso ✅ ({depts})").format(depts=dept_short_lbl)
                if is_partial
                else self.tr("Chiuso ✅")
            )
            self.status_badge.setText(badge_txt)
            self.status_badge.setStyleSheet(
                "background: #DCFCE7; color: #166534; border: 1px solid #86EFAC; "
                "border-radius: 10px; padding: 3px 10px; font-weight: 700; font-size: 11px;"
            )
            self.btn_toggle_close.setText(self.tr("↩ Riapri Giornata"))
        else:
            badge_txt = (
                self.tr("In corso ({depts})").format(depts=dept_short_lbl)
                if is_partial
                else self.tr("In corso")
            )
            self.status_badge.setText(badge_txt)
            self.status_badge.setStyleSheet(
                "background: #FEF3C7; color: #92400E; border: 1px solid #FCD34D; "
                "border-radius: 10px; padding: 3px 10px; font-weight: 700; font-size: 11px;"
            )
            self.btn_toggle_close.setText(self.tr("✓ Segna Giornata Chiusa"))

        # Box Post-it
        if is_partial:
            self.post_it_kicker.setText(
                self.tr("📌 POST-IT MAZZO BIGLIETTI ({depts})").format(
                    depts=format_selected_departments_label(eff_depts)
                )
            )
        else:
            self.post_it_kicker.setText(self.tr("📌 POST-IT MAZZO BIGLIETTI (SPUNTATI)"))

        post_it_txt = str(totals.get("post_it_text") or "").strip()
        if not post_it_txt:
            post_it_txt = format_post_it_summary(
                self.current_audit_date(),
                int(totals.get("checked_target_cents") or 0),
            )
        self.post_it_label.setText(post_it_txt)

        # Card Quadratura
        pms_c = int(totals.get("pms_target_cents") or 0)
        chk_c = int(totals.get("checked_target_cents") or 0)
        delta_c = int(totals.get("delta_cents") or (chk_c - pms_c))
        chk_cnt = int(totals.get("checked_count") or 0)
        tot_cnt = int(totals.get("total_target_count") or 0)
        mis_cnt = int(totals.get("mismatch_count") or 0)
        closed_cnt = int(totals.get("closed_bill_count") or 0)
        unm_cnt = int(totals.get("unmatched_tickets_count") or 0)
        is_bal = bool(totals.get("is_balanced", False))

        if is_bal and tot_cnt > 0:
            quad_tag = self.tr("Quadra ✅")
            self.quad_main_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #15803D; border: none;")
        elif delta_c != 0 or unm_cnt > 0:
            quad_tag = format_eur_it(delta_c)
            self.quad_main_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #B45309; border: none;")
        else:
            quad_tag = format_eur_it(delta_c)
            self.quad_main_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #0F172A; border: none;")

        self.quad_main_lbl.setText(
            self.tr("Totale PMS: {pms}   |   Spuntato: {chk}   |   Differenza: {diff}").format(
                pms=format_eur_it(pms_c),
                chk=format_eur_it(chk_c),
                diff=quad_tag,
            )
        )
        self.quad_sub_lbl.setText(
            self.tr("Spuntati: {c}/{t}   •   Avvisi reparto: {m}   •   Conti chiusi: {cl}   •   Biglietti mancanti: {u}").format(
                c=chk_cnt,
                t=tot_cnt,
                m=mis_cnt,
                cl=closed_cnt,
                u=unm_cnt,
            )
        )

        # Aggiorna testo checkbox avvisi con conteggio
        self.chk_only_mismatch.setText(self.tr("Solo avvisi reparto ({n})").format(n=mis_cnt))

        # 4 Mini-Card Reparto
        self._refresh_dept_cards(totals.get("by_department") or {})

        # Note turno (senza interrompere se l'utente non ha modificato)
        if not self.notes_edit.hasFocus():
            self.notes_edit.setText(str(self._session_data.get("notes") or ""))

        self._apply_filters()
        self._populate_unmatched_table()

    def _refresh_dept_cards(self, by_dept: dict[str, Any]) -> None:
        """Aggiorna le 4 mini-card multi-toggle dei reparti con totali live e stato selezione (`_refresh_dept_cards`).

        Args:
            by_dept (dict[str, Any]): Mappa `dept_key -> DepartmentSubtotal dict`.
        """
        selected_set = set(normalize_selected_departments(self._selected_departments))
        for dk in TARGET_DEPT_KEYS:
            btn = self._dept_card_buttons[dk]
            d = by_dept.get(dk) or {}
            chk_c = int(d.get("checked_cents") or 0)
            pms_c = int(d.get("pms_cents") or 0)
            c_chk = int(d.get("checked_count") or 0)
            c_tot = int(d.get("total_count") or 0)
            mis = int(d.get("mismatch_count") or 0)
            is_selected = dk in selected_set
            prefix = "✓ " if is_selected else "○ "
            warn_suffix = f"  ⚠️{mis}" if (mis > 0 and is_selected) else ""
            excl_suffix = self.tr(" (escluso)") if not is_selected else ""
            btn.setText(
                f"{prefix}{_DEPT_ICONS[dk]} {DEPT_LABELS_IT[dk]}{warn_suffix}{excl_suffix}\n"
                f"{format_eur_it(chk_c)} / {format_eur_it(pms_c)}  ({c_chk}/{c_tot})"
            )
            btn.blockSignals(True)
            btn.setChecked(is_selected)
            btn.blockSignals(False)
            if is_selected and mis > 0:
                btn.setStyleSheet(
                    "QPushButton { background: #FFFBEB; border: 2px solid #F59E0B; border-radius: 6px; "
                    "color: #92400E; font-weight: 700; text-align: left; padding: 5px 10px; font-size: 11px; }"
                    "QPushButton:hover { background: #FEF3C7; }"
                )
            elif is_selected:
                btn.setStyleSheet(
                    "QPushButton { background: #E0F2FE; border: 2px solid #0284C7; border-radius: 6px; "
                    "color: #0369A1; font-weight: 700; text-align: left; padding: 5px 10px; font-size: 11px; }"
                    "QPushButton:hover { background: #BAE6FD; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 6px; "
                    "color: #94A3B8; font-weight: 500; text-align: left; padding: 5px 10px; font-size: 11px; }"
                    "QPushButton:hover { background: #F1F5F9; color: #64748B; }"
                )

    def _on_dept_card_clicked(self, dept_key: str, checked: bool) -> None:
        """Attiva o disattiva un singolo reparto nella multiselezione, garantendo almeno 1 reparto attivo (`_on_dept_card_clicked`).

        Args:
            dept_key (str): Chiave del reparto cliccato.
            checked (bool): Nuovo stato toggle della card.
        """
        cur = list(normalize_selected_departments(self._selected_departments))
        if checked:
            if dept_key not in cur:
                cur.append(dept_key)
        else:
            if len(cur) <= 1 and dept_key in cur:
                btn = self._dept_card_buttons.get(dept_key)
                if btn is not None:
                    btn.blockSignals(True)
                    btn.setChecked(True)
                    btn.blockSignals(False)
                return
            cur = [k for k in cur if k != dept_key]

        new_depts = list(normalize_selected_departments(cur))
        self._commit_selected_departments(new_depts)

    def _select_all_departments(self) -> None:
        """Riattiva tutti e 4 i reparti target nella verifica corrente (`_select_all_departments`)."""
        self._commit_selected_departments(list(TARGET_DEPT_KEYS))

    def _commit_selected_departments(self, new_depts: list[str]) -> None:
        """Applica e persiste sul Server la multiselezione reparti, aggiornando Post-it, quadratura e tabella (`_commit_selected_departments`).

        Args:
            new_depts (list[str]): Nuovo elenco canonico di reparti selezionati.
        """
        normalized = list(normalize_selected_departments(new_depts))
        self._selected_departments = normalized

        if self._session_data is not None:
            try:
                updated = get_core_service_client().update_night_audit_session_status(
                    self.current_audit_date(),
                    selected_departments=normalized,
                )
                if isinstance(updated, dict) and updated:
                    self._apply_session_data(updated)
                    return
            except Exception as exc:
                logger.debug("Fallback local department selection update: %s", exc)
            # Fallback locale se il client mock o la rete non supporta la patch
            self._session_data["selected_departments"] = normalized
            totals = self._session_data.get("totals") or {}
            self._refresh_dept_cards(totals.get("by_department") or {})
            self._apply_filters()
            self._populate_unmatched_table()
        else:
            self._refresh_dept_cards({})
            try:
                get_core_service_client().save_night_audit_config({"last_selected_departments": normalized})
            except Exception as exc:
                logger.debug("Unable to persist last_selected_departments while unsynced: %s", exc)

    def _apply_filters(self) -> None:
        """Filtra le righe PMS della sessione sui reparti selezionati e criteri rapidi, ripopolando la tabella (`_apply_filters`)."""
        items = list((self._session_data or {}).get("items") or [])
        q = self.search_edit.text().strip().lower()
        selected_depts = list(normalize_selected_departments(self._selected_departments))
        only_suspect_other = self.chk_only_suspect_other.isChecked()
        only_uncheck = self.chk_only_unchecked.isChecked()
        only_mis = self.chk_only_mismatch.isChecked()
        only_closed = self.chk_only_closed_bills.isChecked()
        show_other = self.chk_show_other_depts.isChecked()

        filtered: list[dict[str, Any]] = []
        for it in items:
            if not item_in_selected_departments(it, selected_depts, include_other_departments=show_other):
                continue
            scope = str(it.get("scope_kind") or SCOPE_TARGET_DEPARTMENT)
            if only_suspect_other and scope != SCOPE_SUSPECT_OTHER_DEPARTMENT:
                continue
            if only_uncheck and it.get("checked"):
                continue
            if only_mis and not it.get("has_mismatch"):
                continue
            if only_closed and it.get("is_bill_open", True):
                continue
            if q:
                amt_it = format_eur_it(int(it.get("total_cents") or 0)).lower()
                amt_dot = f"{int(it.get('total_cents') or 0) / 100.0:.2f}"
                is_open = bool(it.get("is_bill_open", True))
                acct_lbl = str(it.get("bill_account_label") or "").strip() or format_bill_account_label(
                    is_open, str(it.get("bill_document_label") or "")
                )
                haystack = " ".join(
                    [
                        str(it.get("room_number") or ""),
                        str(it.get("guest_name") or ""),
                        str(it.get("reservation_code") or ""),
                        str(it.get("charge_category_name") or ""),
                        str(it.get("description") or ""),
                        str(it.get("mismatch_message") or ""),
                        str(it.get("operator_note") or ""),
                        acct_lbl,
                        str(it.get("bill_document_label") or ""),
                        str(it.get("bill_document_number") or ""),
                        amt_it,
                        amt_dot,
                    ]
                ).lower()
                if q not in haystack:
                    continue
            filtered.append(it)

        self._displayed_items = filtered
        self._populate_items_table()

    def _populate_items_table(self) -> None:
        """Renderizza `_displayed_items` nella `QTableWidget` principale (`_populate_items_table`)."""
        self._is_populating_table = True
        try:
            self.table.setRowCount(0)
            for row_idx, it in enumerate(self._displayed_items):
                self.table.insertRow(row_idx)
                item_id = int(it.get("id") or 0)
                checked = bool(it.get("checked"))
                has_mis = bool(it.get("has_mismatch"))
                is_open = bool(it.get("is_bill_open", True))
                scope = str(it.get("scope_kind") or "")

                bg_color: Optional[QColor] = None
                if scope == SCOPE_SUSPECT_OTHER_DEPARTMENT:
                    bg_color = QColor("#FEF2F2")
                elif has_mis:
                    bg_color = QColor("#FFFBEB")
                elif checked:
                    bg_color = QColor("#F0FDF4")

                # Col 0: Checkbox semplice (Spuntato / Da verificare)
                chk_cell = QTableWidgetItem("")
                chk_cell.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsUserCheckable
                )
                chk_cell.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
                chk_cell.setData(Qt.ItemDataRole.UserRole, item_id)
                chk_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                # Col 1: Camera
                room_cell = QTableWidgetItem(str(it.get("room_number") or "—"))
                room_font = QFont()
                room_font.setBold(True)
                room_cell.setFont(room_font)
                room_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                room_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

                # Col 2: Ospite / Prenotazione
                guest = str(it.get("guest_name") or "").strip()
                res_code = str(it.get("reservation_code") or "").strip()
                guest_lbl = f"{guest} (#{res_code})" if (guest and res_code) else (guest or (f"#{res_code}" if res_code else "—"))
                guest_cell = QTableWidgetItem(guest_lbl)
                guest_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

                # Col 3: Stato Conto con eventuale tipo e numero documento (es. Conto Chiuso - SC5159/2026)
                bill_lbl = str(it.get("bill_account_label") or "").strip() or format_bill_account_label(
                    is_open, str(it.get("bill_document_label") or "")
                )
                bill_cell = QTableWidgetItem(bill_lbl)
                bill_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                bill_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                if not is_open:
                    bill_cell.setForeground(QColor("#1E293B"))
                    bf = QFont()
                    bf.setBold(True)
                    bill_cell.setFont(bf)
                    raw_doc_num = str(it.get("bill_document_number") or "").strip()
                    raw_doc_ft = str(it.get("bill_document_fiscal_type") or "").strip()
                    if raw_doc_num:
                        tip = (
                            self.tr("Documento PMS: {num} ({ft})").format(num=raw_doc_num, ft=raw_doc_ft)
                            if raw_doc_ft
                            else self.tr("Documento PMS: {num}").format(num=raw_doc_num)
                        )
                        bill_cell.setToolTip(tip)
                    else:
                        bill_cell.setToolTip(bill_lbl)

                # Col 4: Reparto PMS
                cat_cell = QTableWidgetItem(str(it.get("charge_category_name") or "—"))
                cat_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

                # Col 5: Descrizione
                desc_cell = QTableWidgetItem(str(it.get("description") or "—"))
                desc_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

                # Col 6: Quantità
                qty_cell = QTableWidgetItem(str(int(it.get("quantity") or 1)))
                qty_cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                qty_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

                # Col 7: Importo €
                amt_cell = QTableWidgetItem(format_eur_it(int(it.get("total_cents") or 0)))
                amt_cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                af = QFont()
                af.setBold(True)
                amt_cell.setFont(af)
                amt_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

                # Col 8: Controllo Reparto (puramente informativo)
                if has_mis:
                    prefix = "🚨 " if scope == SCOPE_SUSPECT_OTHER_DEPARTMENT else "⚠️ "
                    mis_txt = f"{prefix}{it.get('mismatch_message') or self.tr('Reparto sospetto')}"
                    mis_cell = QTableWidgetItem(mis_txt)
                    mis_cell.setForeground(
                        QColor("#B91C1C") if scope == SCOPE_SUSPECT_OTHER_DEPARTMENT else QColor("#92400E")
                    )
                    mf = QFont()
                    mf.setBold(True)
                    mis_cell.setFont(mf)
                    mis_cell.setToolTip(mis_txt)
                else:
                    mis_cell = QTableWidgetItem(self.tr("✓ OK"))
                    mis_cell.setForeground(QColor("#15803D"))
                mis_cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)

                # Col 9: Note (modificabile inline)
                note_cell = QTableWidgetItem(str(it.get("operator_note") or ""))
                note_cell.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsEditable
                )

                cells = (
                    chk_cell,
                    room_cell,
                    guest_cell,
                    bill_cell,
                    cat_cell,
                    desc_cell,
                    qty_cell,
                    amt_cell,
                    mis_cell,
                    note_cell,
                )
                for col_idx, cell in enumerate(cells):
                    if bg_color is not None:
                        cell.setBackground(bg_color)
                    self.table.setItem(row_idx, col_idx, cell)
        finally:
            self._is_populating_table = False
        self._adjust_bill_column_width()

    def _adjust_bill_column_width(self) -> None:
        """Calcola e imposta la larghezza esatta della colonna Conto per garantire zero troncamenti (`_adjust_bill_column_width`)."""
        bold_font = QFont(self.table.font())
        bold_font.setBold(True)
        fm_bold = QFontMetrics(bold_font)
        hdr_fm = self.table.horizontalHeader().fontMetrics()
        needed = hdr_fm.horizontalAdvance(self.tr("Conto")) + 28
        has_closed_doc = False
        for row_idx in range(self.table.rowCount()):
            cell = self.table.item(row_idx, 3)
            if cell is None:
                continue
            txt = cell.text()
            if "-" in txt:
                has_closed_doc = True
            needed = max(needed, fm_bold.horizontalAdvance(txt) + 32)
        min_w = 185 if has_closed_doc else 100
        self.table.setColumnWidth(3, max(min_w, needed))

    def _populate_unmatched_table(self) -> None:
        """Popola la tabella inferiore dei biglietti cartacei non presenti sul PMS per i reparti attivi (`_populate_unmatched_table`)."""
        selected_set = set(normalize_selected_departments(self._selected_departments))
        tickets = [
            tk
            for tk in ((self._session_data or {}).get("unmatched_tickets") or [])
            if str(tk.get("dept_key") or "").strip().lower() in selected_set
        ]
        self.unmatched_table.setRowCount(0)
        for row_idx, tk in enumerate(tickets):
            self.unmatched_table.insertRow(row_idx)
            tid = int(tk.get("id") or 0)
            dept_lbl = DEPT_LABELS_IT.get(str(tk.get("dept_key") or ""), str(tk.get("dept_key") or ""))
            self.unmatched_table.setItem(row_idx, 0, QTableWidgetItem(str(tk.get("room_number") or "—")))
            self.unmatched_table.setItem(row_idx, 1, QTableWidgetItem(dept_lbl))
            amt_it = QTableWidgetItem(format_eur_it(int(tk.get("amount_cents") or 0)))
            amt_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.unmatched_table.setItem(row_idx, 2, amt_it)
            self.unmatched_table.setItem(row_idx, 3, QTableWidgetItem(str(tk.get("description") or "")))
            self.unmatched_table.setItem(row_idx, 4, QTableWidgetItem(str(tk.get("note") or "")))

            btn_del = QPushButton(self.tr("Rimuovi"))
            btn_del.clicked.connect(lambda _c=False, ticket_id=tid: self._on_delete_unmatched_ticket(ticket_id))
            self.unmatched_table.setCellWidget(row_idx, 5, btn_del)

    # ------------------------------------------------------------------
    # Interazioni operatore (spunte, note, biglietti mancanti, chiusura)
    # ------------------------------------------------------------------

    def _on_table_item_changed(self, item: QTableWidgetItem) -> None:
        """Persiste immediatamente su Server la spunta o la nota modificata in tabella (`_on_table_item_changed`).

        Args:
            item (QTableWidgetItem): Cella modificata dall'operatore.
        """
        if self._is_populating_table or self._session_data is None:
            return
        row = item.row()
        col = item.column()
        if col not in (0, 9):
            return
        chk_item = self.table.item(row, 0)
        if chk_item is None:
            return
        item_id = int(chk_item.data(Qt.ItemDataRole.UserRole) or 0)
        if item_id <= 0:
            return

        kwargs: dict[str, Any] = {}
        if col == 0:
            kwargs["checked"] = chk_item.checkState() == Qt.CheckState.Checked
        elif col == 9:
            kwargs["operator_note"] = item.text().strip()

        try:
            updated = get_core_service_client().update_night_audit_item(
                self.current_audit_date(),
                item_id,
                **kwargs,
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore salvataggio"),
                self.tr("Impossibile salvare la modifica:\n{err}").format(err=str(exc)),
            )
            self._apply_session_data(self._session_data)

    def _batch_toggle_visible(self, checked: bool) -> None:
        """Spunta o deseleziona in blocco tutte le righe correntemente visibili in tabella (`_batch_toggle_visible`).

        Args:
            checked (bool): Stato desiderato (`True` = spuntato, `False` = non spuntato).
        """
        if self._session_data is None or not self._displayed_items:
            return
        updates = [
            {"item_id": int(it["id"]), "checked": bool(checked)}
            for it in self._displayed_items
            if it.get("id")
        ]
        if not updates:
            return
        try:
            updated = get_core_service_client().batch_update_night_audit_items(
                self.current_audit_date(),
                updates,
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore aggiornamento"),
                self.tr("Impossibile aggiornare le spunte:\n{err}").format(err=str(exc)),
            )

    def _on_add_unmatched_ticket(self) -> None:
        """Salva un nuovo biglietto cartaceo firmato non presente sul PMS (`_on_add_unmatched_ticket`)."""
        room = self.unm_room_edit.text().strip()
        dept_key = str(self.unm_dept_combo.currentData() or DEPT_BAR)
        amount_cents = int(round(float(self.unm_amount_spin.value()) * 100))
        desc = self.unm_desc_edit.text().strip()
        note = self.unm_note_edit.text().strip()

        if amount_cents <= 0:
            QMessageBox.warning(self, self.tr("Importo non valido"), self.tr("Inserisci un importo maggiore di zero."))
            return
        try:
            updated = get_core_service_client().add_night_audit_unmatched_ticket(
                self.current_audit_date(),
                room_number=room,
                dept_key=dept_key,
                amount_cents=amount_cents,
                description=desc,
                note=note,
            )
            self.unm_room_edit.clear()
            self.unm_desc_edit.clear()
            self.unm_note_edit.clear()
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore inserimento"),
                self.tr("Impossibile aggiungere il biglietto:\n{err}").format(err=str(exc)),
            )

    def _on_delete_unmatched_ticket(self, ticket_id: int) -> None:
        """Elimina un biglietto cartaceo anomalo dalla sessione (`_on_delete_unmatched_ticket`).

        Args:
            ticket_id (int): ID del biglietto anomalo da eliminare.
        """
        try:
            updated = get_core_service_client().delete_night_audit_unmatched_ticket(
                self.current_audit_date(),
                ticket_id,
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore rimozione"),
                self.tr("Impossibile rimuovere il biglietto:\n{err}").format(err=str(exc)),
            )

    def _save_session_notes(self) -> None:
        """Salva sul Server le note generali di turno / consegne mattino (`_save_session_notes`)."""
        try:
            updated = get_core_service_client().update_night_audit_session_status(
                self.current_audit_date(),
                notes=self.notes_edit.text().strip(),
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore salvataggio note"),
                self.tr("Impossibile salvare le note di turno:\n{err}").format(err=str(exc)),
            )

    def _toggle_session_closed(self) -> None:
        """Alterna lo stato della giornata tra `OPEN` e `CLOSED` su Firebird 5.0 senza blocchi sui reparti esclusi (`_toggle_session_closed`)."""
        cur_status = str((self._session_data or {}).get("status") or STATUS_OPEN).upper()
        new_status = STATUS_OPEN if cur_status == STATUS_CLOSED else STATUS_CLOSED
        try:
            updated = get_core_service_client().update_night_audit_session_status(
                self.current_audit_date(),
                status=new_status,
                notes=self.notes_edit.text().strip(),
                selected_departments=list(normalize_selected_departments(self._selected_departments)),
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore stato giornata"),
                self.tr("Impossibile aggiornare lo stato della giornata:\n{err}").format(err=str(exc)),
            )

    def _copy_post_it(self) -> None:
        """Copia negli Appunti Windows il testo esatto del Post-it (`dd/MM/yyyy Totale: € ...`) (`_copy_post_it`)."""
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(self.post_it_label.text())
        self.btn_copy_postit.setText(self.tr("✓ Copiato!"))

    def _open_row_context_menu(self, pos: Any) -> None:
        """Apre il menu contestuale di riga con link rapido alla prenotazione TeamSystem (`_open_row_context_menu`).

        Args:
            pos (Any): Coordinate del clic nella viewport della tabella.
        """
        idx = self.table.indexAt(pos)
        if not idx.isValid() or not (0 <= idx.row() < len(self._displayed_items)):
            return
        it = self._displayed_items[idx.row()]
        res_id = str(it.get("reservation_id") or "").strip()
        res_code = str(it.get("reservation_code") or "").strip()

        menu = QMenu(self)
        if res_id:
            act_open = menu.addAction(self.tr("🌐 Apri prenotazione su TeamSystem PMS"))
            act_open.triggered.connect(lambda: webbrowser.open(f"{_TS_RESERVATION_URL_PREFIX}{res_id}"))
        if res_code:
            act_copy = menu.addAction(self.tr("📋 Copia codice prenotazione (#{c})").format(c=res_code))
            act_copy.triggered.connect(lambda: QApplication.clipboard().setText(res_code))
        if menu.actions():
            menu.exec(self.table.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------
    # Export PDF / Excel & Invio manuale Email / WhatsApp
    # ------------------------------------------------------------------

    def _require_session_for_export(self) -> Optional[dict[str, Any]]:
        """Verifica che esista una sessione caricata prima di esportare o inviare (`_require_session_for_export`).

        Returns:
            Optional[dict[str, Any]]: Sessione corrente oppure `None` con avviso all'utente.
        """
        if self._session_data is None:
            QMessageBox.information(
                self,
                self.tr("Nessun dato"),
                self.tr("Sincronizza prima gli addebiti da TeamSystem PMS per questa giornata."),
            )
            return None
        return self._session_data

    def export_pdf(self) -> None:
        """Esporta la sessione corrente in PDF A4 tramite `DocumentServiceClient` (`export_pdf`)."""
        sess = self._require_session_for_export()
        if sess is None:
            return
        compact = self.current_audit_date().strftime("%Y%m%d")
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva PDF Controllo Addebiti"),
            f"Controllo_Addebiti_{compact}.pdf",
            "PDF (*.pdf)",
        )
        if not out_path:
            return
        ok, res_path, _raw = get_document_service_client().generate_night_audit_pdf(
            sess,
            include_other_departments=self.chk_show_other_depts.isChecked(),
            selected_departments=list(normalize_selected_departments(self._selected_departments)),
            hotel_name=_resolve_hotel_name(),
            output_path=out_path,
        )
        if ok:
            QMessageBox.information(
                self,
                self.tr("PDF Esportato"),
                self.tr("PDF salvato correttamente in:\n{p}").format(p=res_path),
            )
        else:
            QMessageBox.warning(
                self,
                self.tr("Errore Export PDF"),
                self.tr("Impossibile generare il PDF:\n{err}").format(err=res_path),
            )

    def export_excel(self) -> None:
        """Esporta la sessione corrente in `.xlsx` tramite `DocumentServiceClient` (`export_excel`)."""
        sess = self._require_session_for_export()
        if sess is None:
            return
        compact = self.current_audit_date().strftime("%Y%m%d")
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva Excel Controllo Addebiti"),
            f"Controllo_Addebiti_{compact}.xlsx",
            "Excel (*.xlsx)",
        )
        if not out_path:
            return
        ok, res_path, _raw = get_document_service_client().generate_night_audit_excel(
            sess,
            include_other_departments=self.chk_show_other_depts.isChecked(),
            selected_departments=list(normalize_selected_departments(self._selected_departments)),
            hotel_name=_resolve_hotel_name(),
            output_path=out_path,
        )
        if ok:
            QMessageBox.information(
                self,
                self.tr("Excel Esportato"),
                self.tr("File Excel salvato correttamente in:\n{p}").format(p=res_path),
            )
        else:
            QMessageBox.warning(
                self,
                self.tr("Errore Export Excel"),
                self.tr("Impossibile generare il file Excel:\n{err}").format(err=res_path),
            )

    def _load_msg_config_best_effort(self) -> dict[str, Any]:
        """Recupera destinatari e template configurati per l'invio manuale (`_load_msg_config_best_effort`).

        Returns:
            dict[str, Any]: Configurazione Night Audit (o dizionario vuoto se non raggiungibile).
        """
        try:
            return get_core_service_client().get_night_audit_config() or {}
        except Exception:
            return {}

    def open_email_dialog(self) -> None:
        """Apre il dialogo condiviso di invio Email precompilato col riepilogo notturno e PDF allegato (`open_email_dialog`)."""
        sess = self._require_session_for_export()
        if sess is None:
            return
        hotel_name = _resolve_hotel_name("Hotel")
        cfg = self._load_msg_config_best_effort()
        eff_depts = list(normalize_selected_departments(self._selected_departments))
        ctx = build_night_audit_message_context(sess, hotel_name=hotel_name, selected_departments=eff_depts)
        subject = render_night_audit_template(
            str(cfg.get("email_subject") or DEFAULT_NIGHT_AUDIT_EMAIL_SUBJECT),
            ctx,
        )
        body_plain = render_night_audit_template(
            str(cfg.get("email_template") or DEFAULT_NIGHT_AUDIT_EMAIL_TEMPLATE),
            ctx,
        )
        body_html = "<p>" + body_plain.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>") + "</p>"
        recipients = str(cfg.get("email_recipients") or "").strip()

        attachments: list[str] = []
        ok_pdf, pdf_path, _ = get_document_service_client().generate_night_audit_pdf(
            sess,
            include_other_departments=self.chk_show_other_depts.isChecked(),
            selected_departments=eff_depts,
            hotel_name=hotel_name,
        )
        if ok_pdf and pdf_path and os.path.isfile(pdf_path):
            attachments.append(pdf_path)

        dlg = create_email_send_dialog(
            recipients=recipients,
            subject=subject,
            body_html=body_html,
            attachments=attachments,
            parent=self,
        )
        dlg.exec()

    def open_whatsapp_dialog(self) -> None:
        """Apre il dialogo condiviso di invio WhatsApp precompilato col riepilogo notturno e PDF (`open_whatsapp_dialog`)."""
        sess = self._require_session_for_export()
        if sess is None:
            return
        hotel_name = _resolve_hotel_name("Hotel")
        cfg = self._load_msg_config_best_effort()
        eff_depts = list(normalize_selected_departments(self._selected_departments))
        ctx = build_night_audit_message_context(sess, hotel_name=hotel_name, selected_departments=eff_depts)
        wa_text = render_night_audit_template(
            str(cfg.get("whatsapp_template") or DEFAULT_NIGHT_AUDIT_WHATSAPP_TEMPLATE),
            ctx,
        )
        recipients = str(cfg.get("whatsapp_recipients") or "").strip()

        attachment_path: Optional[str] = None
        ok_pdf, pdf_path, _ = get_document_service_client().generate_night_audit_pdf(
            sess,
            include_other_departments=self.chk_show_other_depts.isChecked(),
            selected_departments=eff_depts,
            hotel_name=hotel_name,
        )
        if ok_pdf and pdf_path and os.path.isfile(pdf_path):
            attachment_path = pdf_path

        dlg = create_messaging_send_dialog(
            recipient=recipients,
            message_text=wa_text,
            attachment_path=attachment_path,
            parent=self,
        )
        dlg.exec()

    def closeEvent(self, event: Any) -> None:
        """Arresta in sicurezza eventuali worker asincroni alla chiusura della finestra (`closeEvent`).

        Args:
            event (Any): Evento di chiusura Qt.
        """
        if self._active_worker is not None:
            stop_background_task(self._active_worker, timeout_ms=500, block=False)
            self._active_worker = None
        self.history_widget.cleanup()
        super().closeEvent(event)
