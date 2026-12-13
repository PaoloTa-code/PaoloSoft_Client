"""Modulo `features/credits_audit/ui/credits_audit_dialog.py` con la finestra operativa Controllo Accrediti & Incassi."""
from __future__ import annotations

from datetime import date, datetime
import logging
import webbrowser
from typing import Any, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor, QFont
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
    create_teya_auth_dialog,
    stop_background_task,
)
from features.credits_audit.domain import (
    DEFAULT_SELECTED_GROUPS,
    GROUP_BANK_TRANSFER,
    GROUP_CARDS_POS,
    GROUP_CASH,
    GROUP_LABELS_IT,
    GROUP_OTHER,
    STATUS_CLOSED,
    STATUS_OPEN,
    TARGET_GROUP_KEYS,
    TEYA_MATCH_CIRCUIT_MISMATCH,
    TEYA_MATCH_MATCHED,
    TEYA_MATCH_NOT_FOUND,
    compute_credits_audit_totals,
    format_eur_it,
    format_post_it_breakdown,
    format_post_it_summary,
    format_selected_groups_label,
    item_in_selected_groups,
    normalize_selected_groups,
    resolve_default_audit_date,
)
from features.credits_audit.message_formatter import (
    DEFAULT_CREDITS_AUDIT_EMAIL_SUBJECT,
    DEFAULT_CREDITS_AUDIT_EMAIL_TEMPLATE,
    DEFAULT_CREDITS_AUDIT_WHATSAPP_TEMPLATE,
    build_credits_audit_message_context,
    render_credits_audit_template,
)
from features.credits_audit.ui.credits_audit_history_widget import CreditsAuditHistoryWidget

logger = logging.getLogger(__name__)

_GROUP_ICONS: dict[str, str] = {
    GROUP_CARDS_POS: "💳",
    GROUP_BANK_TRANSFER: "🏦",
    GROUP_CASH: "💵",
    GROUP_OTHER: "📄",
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


def _is_teya_interactive_login_error(exc_or_msg: Any) -> bool:
    """Verifica se un errore richiede l'apertura di `TeyaAuthDialog` sul Client (`_is_teya_interactive_login_error`).

    Args:
        exc_or_msg (Any): Eccezione o messaggio stringa restituito dal Server.

    Returns:
        bool: `True` se è presente `TEYA_INTERACTIVE_LOGIN_REQUIRED` o status HTTP 409 equivalente.
    """
    err_code = str(getattr(exc_or_msg, "error_code", "") or "")
    msg = str(exc_or_msg or "")
    return "TEYA_INTERACTIVE_LOGIN_REQUIRED" in err_code or "TEYA_INTERACTIVE_LOGIN_REQUIRED" in msg


class CreditsAuditDialog(QDialog):
    """Finestra operativa PyQt6 per il Controllo Accrediti & Incassi (`CreditsAuditDialog`).

    Offre due schede principali:
    1. **Verifica Giornaliera**: box Post-it con totale + sottoriga circuiti, quadratura, 4 mini-card
       multiselezione (`Carte & POS` e `Altri` attive di default; `Bonifici` e `Contanti` disattivate),
       sync PMS indipendente, verifica on-demand con Teya, riepilogo separato transazioni Teya non abbinate,
       tabella binaria (`☑`/`☐`) con colonna `Verifica Teya` e Note, box manuale anomalie, export e invii.
    2. **Riepilogo & Storico Periodo**: consultazione multi-giorno, sync mancanti e report periodo.

    Attributes:
        _session_data (Optional[dict[str, Any]]): Sessione correntemente visualizzata.
        _displayed_items (list[dict[str, Any]]): Righe correntemente filtrate in tabella.
        _is_populating_table (bool): Guardia contro segnali `itemChanged` durante il popolamento.
        _active_worker (Any): Eventuale worker asincrono PMS/Teya.
        _group_card_buttons (dict[str, QPushButton]): Mini-card cliccabili dei 4 gruppi.
        _selected_groups (list[str]): Gruppi attualmente selezionati.
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        initial_date: Optional[date] = None,
        auto_load_saved: bool = True,
    ) -> None:
        """Inizializza la finestra Controllo Accrediti & Incassi (`__init__`).

        Args:
            parent (Optional[QWidget]): Finestra genitore PyQt6.
            initial_date (Optional[date]): Data iniziale da aprire.
            auto_load_saved (bool): Se `True`, carica l'eventuale sessione salvata sul Server.
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Controllo Accrediti & Incassi"))
        self.resize(1360, 880)

        self._session_data: Optional[dict[str, Any]] = None
        self._displayed_items: list[dict[str, Any]] = []
        self._is_populating_table: bool = False
        self._active_worker: Any = None
        self._group_card_buttons: dict[str, QPushButton] = {}
        self._selected_groups: list[str] = list(DEFAULT_SELECTED_GROUPS)
        self._verification_sources: list[str] = ["WorldLine", "SumUp", "Teya"]

        self._setup_ui(initial_date or resolve_default_audit_date())
        if auto_load_saved:
            self._load_last_selected_groups_best_effort()
            self._load_saved_session_for_current_date(silent_errors=True)

    # ------------------------------------------------------------------
    # Costruzione UI
    # ------------------------------------------------------------------

    def _setup_ui(self, init_date: date) -> None:
        """Costruisce la finestra a 2 tab (`_setup_ui`).

        Args:
            init_date (date): Data iniziale del controllo.
        """
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        self.tabs = QTabWidget()
        self.verify_tab = QWidget()
        self._build_verify_tab(self.verify_tab, init_date)
        self.history_widget = CreditsAuditHistoryWidget(
            on_open_date=self._open_date_from_history,
            parent=self,
        )

        self.tabs.addTab(self.verify_tab, self.tr("💳 Verifica Giornaliera"))
        self.tabs.addTab(self.history_widget, self.tr("📊 Riepilogo & Storico Periodo"))
        self.tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.tabs, 1)

    def _build_verify_tab(self, container: QWidget, init_date: date) -> None:
        """Costruisce la scheda operativa Verifica Giornaliera (`_build_verify_tab`).

        Args:
            container (QWidget): Widget contenitore del Tab 1.
            init_date (date): Data iniziale.
        """
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)

        # 1. Toolbar Data + Sync PMS + Verifica con Teya + Stato Chiusura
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

        top_bar.addWidget(QLabel(self.tr("Data accrediti:")))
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

        # Progress bar sincronizzazione / verifica live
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

        # 2. Fascia Riepilogo: Box Post-it (con sottoriga circuiti) + Card Quadratura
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
        self.post_it_kicker = QLabel(self.tr("📌 POST-IT MAZZO SCONTRINI (SPUNTATI)"))
        self.post_it_kicker.setStyleSheet("color: #854D0E; font-size: 10px; font-weight: 700; border: none;")
        self.post_it_label = QLabel(format_post_it_summary(init_date, 0))
        post_it_font = QFont()
        post_it_font.setPointSize(15)
        post_it_font.setBold(True)
        self.post_it_label.setFont(post_it_font)
        self.post_it_label.setStyleSheet("color: #713F12; border: none;")
        self.post_it_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self.post_it_breakdown_lbl = QLabel("")
        self.post_it_breakdown_lbl.setStyleSheet("color: #854D0E; font-size: 11px; font-weight: 600; border: none;")
        self.post_it_breakdown_lbl.setWordWrap(True)
        self.post_it_breakdown_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        postit_text_col.addWidget(self.post_it_kicker)
        postit_text_col.addWidget(self.post_it_label)
        postit_text_col.addWidget(self.post_it_breakdown_lbl)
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
        self.quad_sub_lbl = QLabel(
            self.tr("Spuntati: 0/0   •   Avvisi Teya: 0   •   Depositi/Bozze: 0   •   Storni: 0   •   Mancanti: 0")
        )
        self.quad_sub_lbl.setStyleSheet("font-size: 11px; color: #475569; border: none;")
        quad_lay.addWidget(self.quad_main_lbl)
        quad_lay.addWidget(self.quad_sub_lbl)
        summary_row.addWidget(quad_frame, 6)
        layout.addLayout(summary_row)

        # 3. Quattro Mini-Card Subtotali Gruppo (cliccabili, Bonifici & Contanti OFF di default)
        grp_row = QHBoxLayout()
        grp_row.setSpacing(8)
        for gk in TARGET_GROUP_KEYS:
            btn = QPushButton()
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setMinimumHeight(46)
            btn.clicked.connect(lambda checked=False, key=gk: self._on_group_card_clicked(key, checked))
            self._group_card_buttons[gk] = btn
            grp_row.addWidget(btn, 1)
        self._refresh_group_cards({})
        layout.addLayout(grp_row)

        # 4. Barra Filtri Rapidi
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(self.tr("🔍 Cerca camera, documento (SC/FT/NC), importo, circuito, ospite..."))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.textChanged.connect(lambda _t: self._apply_filters())

        self.btn_default_groups = QPushButton(self.tr("Default (POS + Altri)"))
        self.btn_default_groups.clicked.connect(self._select_default_groups)

        self.btn_all_groups = QPushButton(self.tr("Tutti i gruppi"))
        self.btn_all_groups.clicked.connect(self._select_all_groups)

        self.chk_only_unchecked = QCheckBox(self.tr("Solo da spuntare"))
        self.chk_only_unchecked.toggled.connect(lambda _c: self._apply_filters())

        self.chk_only_drafts = QCheckBox(self.tr("Solo depositi / bozze"))
        self.chk_only_drafts.toggled.connect(lambda _c: self._apply_filters())

        self.chk_only_refunds = QCheckBox(self.tr("Solo storni / NC"))
        self.chk_only_refunds.toggled.connect(lambda _c: self._apply_filters())

        self.chk_only_teya_alerts = QCheckBox(self.tr("Solo avvisi Teya"))
        self.chk_only_teya_alerts.toggled.connect(lambda _c: self._apply_filters())

        self.btn_check_visible = QPushButton(self.tr("☑ Spunta visibili"))
        self.btn_check_visible.clicked.connect(lambda: self._batch_toggle_visible(True))

        self.btn_uncheck_visible = QPushButton(self.tr("☐ Deseleziona visibili"))
        self.btn_uncheck_visible.clicked.connect(lambda: self._batch_toggle_visible(False))

        filter_row.addWidget(self.search_edit, 2)
        filter_row.addWidget(self.btn_default_groups)
        filter_row.addWidget(self.btn_all_groups)
        filter_row.addWidget(self.chk_only_unchecked)
        filter_row.addWidget(self.chk_only_drafts)
        filter_row.addWidget(self.chk_only_refunds)
        filter_row.addWidget(self.chk_only_teya_alerts)
        filter_row.addWidget(self.btn_check_visible)
        filter_row.addWidget(self.btn_uncheck_visible)
        layout.addLayout(filter_row)

        # 5. Riepilogo Informativo Separato Teya Non Abbinate (visibile solo quando presenti)
        self.teya_unmatched_frame = QFrame()
        self.teya_unmatched_frame.setStyleSheet(
            "QFrame { background-color: #FFFBEB; border: 1px solid #F59E0B; border-radius: 6px; }"
        )
        tu_lay = QVBoxLayout(self.teya_unmatched_frame)
        tu_lay.setContentsMargins(10, 6, 10, 6)
        self.teya_unmatched_lbl = QLabel("")
        self.teya_unmatched_lbl.setWordWrap(True)
        self.teya_unmatched_lbl.setStyleSheet("color: #92400E; font-size: 11px; border: none;")
        tu_lay.addWidget(self.teya_unmatched_lbl)
        self.teya_unmatched_frame.setVisible(False)
        layout.addWidget(self.teya_unmatched_frame)

        # 6. Tabella Principale Accrediti (9 colonne)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            [
                "☑",
                self.tr("Camera"),
                self.tr("Ospite / Pren."),
                self.tr("Documento / Origine"),
                self.tr("Gruppo"),
                self.tr("Metodo / Circuito PMS"),
                self.tr("Importo €"),
                self.tr("Fonte / Verifica"),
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
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(8, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 3)

        # 7. Sezione Inferiore: Box Manuale Scontrini/Transazioni Non Presenti sul PMS + Note Turno
        bottom_split = QHBoxLayout()
        bottom_split.setSpacing(10)

        unm_grp = QGroupBox(self.tr("🧾 Scontrini / Transazioni Non Presenti sul PMS (Anomalie)"))
        unm_lay = QVBoxLayout(unm_grp)
        unm_lay.setSpacing(6)

        form_row = QHBoxLayout()
        self.unm_room_edit = QLineEdit()
        self.unm_room_edit.setPlaceholderText(self.tr("Camera/Rif"))
        self.unm_room_edit.setMaximumWidth(85)

        self.unm_group_combo = QComboBox()
        for gk in TARGET_GROUP_KEYS:
            self.unm_group_combo.addItem(GROUP_LABELS_IT[gk], gk)

        self.unm_method_edit = QLineEdit()
        self.unm_method_edit.setPlaceholderText(self.tr("Metodo (es. Visa)"))
        self.unm_method_edit.setMaximumWidth(120)

        self.unm_amount_spin = QDoubleSpinBox()
        self.unm_amount_spin.setRange(-99999.99, 99999.99)
        self.unm_amount_spin.setDecimals(2)
        self.unm_amount_spin.setPrefix("€ ")
        self.unm_amount_spin.setValue(10.0)
        self.unm_amount_spin.setMaximumWidth(105)

        self.unm_desc_edit = QLineEdit()
        self.unm_desc_edit.setPlaceholderText(self.tr("Descrizione / N. scontrino..."))

        self.unm_note_edit = QLineEdit()
        self.unm_note_edit.setPlaceholderText(self.tr("Nota consegne..."))

        self.btn_add_unmatched = QPushButton(self.tr("+ Aggiungi"))
        self.btn_add_unmatched.clicked.connect(self._on_add_unmatched_entry)

        form_row.addWidget(self.unm_room_edit)
        form_row.addWidget(self.unm_group_combo)
        form_row.addWidget(self.unm_method_edit)
        form_row.addWidget(self.unm_amount_spin)
        form_row.addWidget(self.unm_desc_edit, 1)
        form_row.addWidget(self.unm_note_edit, 1)
        form_row.addWidget(self.btn_add_unmatched)
        unm_lay.addLayout(form_row)

        self.unmatched_table = QTableWidget(0, 7)
        self.unmatched_table.setHorizontalHeaderLabels(
            [
                self.tr("Camera/Rif"),
                self.tr("Gruppo"),
                self.tr("Metodo"),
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
        uhdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        uhdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        uhdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        uhdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.unmatched_table.setColumnWidth(6, 76)
        unm_lay.addWidget(self.unmatched_table)
        bottom_split.addWidget(unm_grp, 7)

        notes_grp = QGroupBox(self.tr("📝 Note di Turno / Consegne"))
        notes_lay = QVBoxLayout(notes_grp)
        notes_lay.setSpacing(6)
        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText(self.tr("Annotazioni per il turno successivo o la direzione..."))
        self.btn_save_notes = QPushButton(self.tr("💾 Salva note"))
        self.btn_save_notes.clicked.connect(self._save_session_notes)
        notes_lay.addWidget(self.notes_edit)
        notes_lay.addWidget(self.btn_save_notes)
        notes_lay.addStretch()
        bottom_split.addWidget(notes_grp, 3)

        layout.addLayout(bottom_split)

        # 8. Footer: Export PDF/Excel + Email/WhatsApp + Chiudi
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
    # Gestione date & caricamento DB / Sync PMS / Verifica Teya
    # ------------------------------------------------------------------

    def current_audit_date(self) -> date:
        """Restituisce la data attualmente selezionata (`current_audit_date`).

        Returns:
            date: Data operativa corrente.
        """
        qd = self.date_edit.date()
        return date(qd.year(), qd.month(), qd.day())

    def _shift_date(self, delta_days: int) -> None:
        """Sposta il selettore data di `delta_days` giorni (`_shift_date`).

        Args:
            delta_days (int): Giorni da sommare.
        """
        self.date_edit.setDate(self.date_edit.date().addDays(delta_days))

    def _set_today(self) -> None:
        """Imposta il selettore alla data odierna (`_set_today`)."""
        t = date.today()
        self.date_edit.setDate(QDate(t.year, t.month, t.day))

    def _set_yesterday(self) -> None:
        """Imposta il selettore alla data di ieri (`_set_yesterday`)."""
        t = date.today()
        self.date_edit.setDate(QDate(t.year, t.month, t.day).addDays(-1))

    def _on_date_changed(self, _qd: QDate) -> None:
        """Carica l'eventuale sessione salvata al cambio data (`_on_date_changed`).

        Args:
            _qd (QDate): Nuova data selezionata.
        """
        self._load_saved_session_for_current_date(silent_errors=True)

    def _on_tab_changed(self, idx: int) -> None:
        """Aggiorna lo Storico quando si passa al Tab 2 (`_on_tab_changed`).

        Args:
            idx (int): Indice scheda selezionata.
        """
        if idx == 1:
            self.history_widget.refresh()

    def _open_date_from_history(self, target: date) -> None:
        """Riapre nel Tab 1 una data selezionata nello Storico (`_open_date_from_history`).

        Args:
            target (date): Data selezionata.
        """
        self.tabs.setCurrentIndex(0)
        self.date_edit.setDate(QDate(target.year, target.month, target.day))

    def _load_last_selected_groups_best_effort(self) -> None:
        """Carica l'ultima multiselezione gruppi salvata sul Server (`_load_last_selected_groups_best_effort`)."""
        try:
            cfg = get_core_service_client().get_credits_audit_config() or {}
            raw = cfg.get("last_selected_groups")
            if raw:
                self._selected_groups = list(normalize_selected_groups(raw, default=DEFAULT_SELECTED_GROUPS))
                self._refresh_group_cards({})
            v_sources = [str(s).strip() for s in (cfg.get("verification_sources") or []) if str(s).strip()]
            if v_sources:
                self._verification_sources = v_sources
        except Exception as exc:
            logger.debug("Unable to preload last_selected_groups: %s", exc)

    def _load_saved_session_for_current_date(self, *, silent_errors: bool = False) -> None:
        """Carica la sessione salvata sul Server per la data corrente (`_load_saved_session_for_current_date`).

        Args:
            silent_errors (bool): Se `True`, non mostra popup in caso di errore.
        """
        target = self.current_audit_date()
        try:
            sess = get_core_service_client().get_credits_audit_session(target)
            if sess is not None:
                self._apply_session_data(sess)
            else:
                self._clear_session_view(target)
        except Exception as exc:
            logger.debug("Could not load saved credits audit session for %s: %s", target, exc)
            self._clear_session_view(target)
            if not silent_errors:
                QMessageBox.warning(
                    self,
                    self.tr("Errore caricamento"),
                    self.tr("Impossibile caricare la verifica salvata:\n{err}").format(err=str(exc)),
                )

    def _clear_session_view(self, target: date) -> None:
        """Pulisce la vista quando per la data non esiste ancora alcuna sessione (`_clear_session_view`).

        Args:
            target (date): Data corrente.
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
        self.post_it_breakdown_lbl.setText("")
        self.quad_main_lbl.setText(self.tr("Totale PMS: € 0,00   |   Spuntato: € 0,00   |   Differenza: € 0,00"))
        self.quad_sub_lbl.setText(
            self.tr("Premi 'Sincronizza da TeamSystem PMS' per scaricare gli accrediti del giorno.")
        )
        self.status_badge.setText(self.tr("Non sincronizzata"))
        self.status_badge.setStyleSheet(
            "background: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; "
            "border-radius: 10px; padding: 3px 10px; font-weight: 700; font-size: 11px;"
        )
        self.btn_toggle_close.setText(self.tr("✓ Segna Giornata Chiusa"))
        self.hotel_date_lbl.setVisible(False)
        self.teya_unmatched_frame.setVisible(False)
        self._refresh_group_cards({})

    def sync_from_pms(self) -> None:
        """Avvia in background la sincronizzazione read-only da TeamSystem PMS (`sync_from_pms`)."""
        if self._active_worker is not None:
            stop_background_task(self._active_worker, timeout_ms=500, block=False)
            self._active_worker = None

        target = self.current_audit_date()
        self.btn_sync_pms.setEnabled(False)
        self.progress_bar.setRange(0, 5)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.progress_lbl.setText(self.tr("Sincronizzazione accrediti da TeamSystem PMS..."))
        self.progress_lbl.setVisible(True)

        def _task(progress_cb=None):
            return get_core_service_client().sync_credits_audit_session(
                target,
                headless=True,
                unattended=False,
                progress_cb=progress_cb,
            )

        def _on_prog(step: int, total: int, msg: str) -> None:
            self.progress_bar.setRange(0, max(1, int(total or 5)))
            self.progress_bar.setValue(min(int(step or 0), max(1, int(total or 5))))
            if msg:
                self.progress_lbl.setText(msg)

        def _on_done(sess: dict[str, Any]) -> None:
            self.btn_sync_pms.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.progress_lbl.setVisible(False)
            self._active_worker = None
            if isinstance(sess, dict):
                self._apply_session_data(sess)

        def _on_err(err: Any) -> None:
            self.btn_sync_pms.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.progress_lbl.setVisible(False)
            self._active_worker = None
            QMessageBox.warning(self, self.tr("Errore sincronizzazione PMS"), str(err))

        worker = create_background_task(
            _task,
            pass_progress_cb=True,
            parent=self,
        )
        worker.step_progress.connect(_on_prog)
        worker.result_ready.connect(_on_done)
        worker.error.connect(_on_err)
        worker.finished.connect(worker.deleteLater)
        self._active_worker = worker
        worker.start()

    def verify_item_with_teya(self, item_id: int) -> None:
        """Verifica su Teya un singolo accredito non ancora spuntato (`verify_item_with_teya`).

        Args:
            item_id (int): Identificativo della riga accredito da verificare.
        """
        if self._session_data is None or not item_id:
            return
        if self._active_worker is not None:
            stop_background_task(self._active_worker, timeout_ms=500, block=False)
            self._active_worker = None

        target = self.current_audit_date()
        self.btn_sync_pms.setEnabled(False)
        self.progress_bar.setRange(0, 3)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.progress_lbl.setText(self.tr("Verifica accredito su Teya Business..."))
        self.progress_lbl.setVisible(True)

        def _task(progress_cb=None):
            return get_core_service_client().verify_credits_audit_item_teya(
                target,
                item_id,
                headless=True,
                unattended=True,
                progress_cb=progress_cb,
            )

        def _on_prog(step: int, total: int, msg: str) -> None:
            self.progress_bar.setRange(0, max(1, int(total or 3)))
            self.progress_bar.setValue(min(int(step or 0), max(1, int(total or 3))))
            if msg:
                self.progress_lbl.setText(msg)

        def _on_done(sess: dict[str, Any]) -> None:
            self.btn_sync_pms.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.progress_lbl.setVisible(False)
            self._active_worker = None
            if isinstance(sess, dict):
                self._apply_session_data(sess)

        def _on_err(err: Any) -> None:
            self.btn_sync_pms.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.progress_lbl.setVisible(False)
            self._active_worker = None
            if _is_teya_interactive_login_error(err):
                dlg = create_teya_auth_dialog(parent=self)
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    self.verify_item_with_teya(item_id)
                return
            QMessageBox.warning(self, self.tr("Errore verifica Teya"), str(err))

        worker = create_background_task(
            _task,
            pass_progress_cb=True,
            parent=self,
        )
        worker.step_progress.connect(_on_prog)
        worker.result_ready.connect(_on_done)
        worker.error.connect(_on_err)
        worker.finished.connect(worker.deleteLater)
        self._active_worker = worker
        worker.start()

    # ------------------------------------------------------------------
    # Applicazione dati & filtri multiselezione
    # ------------------------------------------------------------------

    def _apply_session_data(self, sess: dict[str, Any]) -> None:
        """Applica alla finestra i dati completi della sessione ricevuti dal Server (`_apply_session_data`).

        Args:
            sess (dict[str, Any]): Payload sessione serializzato.
        """
        self._session_data = sess
        self._selected_groups = list(
            normalize_selected_groups(sess.get("selected_groups"), default=DEFAULT_SELECTED_GROUPS)
        )
        hotel_dt = str(sess.get("pms_hotel_date") or "").strip()
        if hotel_dt:
            try:
                it_hd = datetime.strptime(hotel_dt[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
            except ValueError:
                it_hd = hotel_dt
            self.hotel_date_lbl.setText(self.tr("Data PMS: {d}").format(d=it_hd))
            self.hotel_date_lbl.setVisible(True)
        else:
            self.hotel_date_lbl.setVisible(False)

        self.notes_edit.setText(str(sess.get("notes") or ""))
        self._refresh_status_badge()
        self._refresh_totals_and_cards()
        self._refresh_teya_unmatched_banner()
        self._apply_filters()
        self._populate_unmatched_table()

    def _refresh_status_badge(self) -> None:
        """Aggiorna badge stato Aperta/Chiusa e pulsante chiusura (`_refresh_status_badge`)."""
        if not self._session_data:
            return
        st = str(self._session_data.get("status") or STATUS_OPEN).upper()
        if st == STATUS_CLOSED:
            grp_lbl = format_selected_groups_label(self._selected_groups, short=True)
            self.status_badge.setText(self.tr("Chiusa ✅ ({g})").format(g=grp_lbl))
            self.status_badge.setStyleSheet(
                "background: #DCFCE7; color: #166534; border: 1px solid #86EFAC; "
                "border-radius: 10px; padding: 3px 10px; font-weight: 700; font-size: 11px;"
            )
            self.btn_toggle_close.setText(self.tr("🔓 Riapri Giornata"))
        else:
            self.status_badge.setText(self.tr("Aperta"))
            self.status_badge.setStyleSheet(
                "background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; "
                "border-radius: 10px; padding: 3px 10px; font-weight: 700; font-size: 11px;"
            )
            self.btn_toggle_close.setText(self.tr("✓ Segna Giornata Chiusa"))

    def _refresh_totals_and_cards(self) -> None:
        """Ricalcola e aggiorna box Post-it, sottoriga circuiti, quadratura e 4 card gruppo (`_refresh_totals_and_cards`)."""
        target = self.current_audit_date()
        items = (self._session_data or {}).get("items") or []
        unmatched = (self._session_data or {}).get("unmatched_entries") or []
        totals = compute_credits_audit_totals(items, unmatched, selected_groups=self._selected_groups)

        checked_cents = int(totals["total_checked_cents"])
        pms_cents = int(totals["total_pms_cents"])
        delta_cents = int(totals["delta_cents"])

        self.post_it_label.setText(format_post_it_summary(target, checked_cents))
        self.post_it_breakdown_lbl.setText(
            format_post_it_breakdown(items, self._selected_groups, only_checked=True)
        )
        self.quad_main_lbl.setText(
            self.tr("Totale PMS: {pms}   |   Spuntato: {chk}   |   Differenza: {delta}").format(
                pms=format_eur_it(pms_cents),
                chk=format_eur_it(checked_cents),
                delta=format_eur_it(delta_cents),
            )
        )
        gw_totals: dict[str, int] = {}
        selected_set = set(self._selected_groups)
        for it in items:
            if not it.get("checked") or it.get("is_removed_from_pms"):
                continue
            if str(it.get("assigned_group_key") or "other") not in selected_set:
                continue
            v_src = str(it.get("verification_source") or "").strip()
            if v_src:
                lbl = v_src if v_src.lower().startswith("verificato ") else f"Verificato {v_src}"
                gw_totals[lbl] = gw_totals.get(lbl, 0) + int(it.get("amount_cents") or 0)
        gw_part = ""
        if gw_totals:
            gw_part = "   •   Gateway: " + ", ".join(
                f"{k} {format_eur_it(v)}" for k, v in sorted(gw_totals.items(), key=lambda kv: (-abs(kv[1]), kv[0]))
            )

        self.quad_sub_lbl.setText(
            self.tr(
                "Spuntati: {c}/{t}   •   Avvisi Teya: {ta}   •   Depositi/Bozze: {dr}   •   Storni: {rf}   •   Mancanti: {unm}{gw}"
            ).format(
                c=int(totals["checked_count"]),
                t=int(totals["items_count"]),
                ta=int(totals["teya_alert_count"]),
                dr=int(totals["draft_count"]),
                rf=int(totals["refund_count"]),
                unm=int(totals["unmatched_count"]),
                gw=gw_part,
            )
        )
        self._refresh_group_cards(totals.get("by_group") or {})

    def _refresh_group_cards(self, by_group: dict[str, dict[str, Any]]) -> None:
        """Aggiorna aspetto e importi delle 4 card gruppo (`_refresh_group_cards`).

        Args:
            by_group (dict[str, dict[str, Any]]): Subtotali per gruppo.
        """
        active_set = set(self._selected_groups)
        for gk in TARGET_GROUP_KEYS:
            btn = self._group_card_buttons.get(gk)
            if btn is None:
                continue
            slot = by_group.get(gk) or {}
            pms_c = int(slot.get("pms_cents") or 0)
            chk_c = int(slot.get("checked_cents") or 0)
            cnt = int(slot.get("count") or 0)
            chk_cnt = int(slot.get("checked_count") or 0)
            is_on = gk in active_set

            btn.blockSignals(True)
            btn.setChecked(is_on)
            btn.blockSignals(False)

            icon = _GROUP_ICONS.get(gk, "")
            lbl = GROUP_LABELS_IT[gk]
            btn.setText(f"{icon} {lbl}\n{format_eur_it(chk_c)} / {format_eur_it(pms_c)} ({chk_cnt}/{cnt})")
            if is_on:
                btn.setStyleSheet(
                    "QPushButton { background-color: #ECFDF5; color: #065F46; border: 2px solid #059669; "
                    "border-radius: 8px; font-weight: 700; font-size: 11px; padding: 4px 8px; }"
                    "QPushButton:hover { background-color: #D1FAE5; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background-color: #F8FAFC; color: #64748B; border: 1px solid #CBD5E1; "
                    "border-radius: 8px; font-weight: 600; font-size: 11px; padding: 4px 8px; }"
                    "QPushButton:hover { background-color: #F1F5F9; }"
                )

    def _refresh_teya_unmatched_banner(self) -> None:
        """Aggiorna il pannello informativo separato per transazioni Teya non abbinate (`_refresh_teya_unmatched_banner`)."""
        tu_list = (self._session_data or {}).get("teya_unmatched") or []
        if not tu_list:
            self.teya_unmatched_frame.setVisible(False)
            self.teya_unmatched_lbl.setText("")
            return
        parts: list[str] = []
        for tx in tu_list:
            ch = str(tx.get("channel_label") or "Teya")
            card = str(tx.get("card_label") or "")
            amt = format_eur_it(int(tx.get("amount_cents") or 0))
            ref = str(tx.get("merchant_reference") or "").strip()
            tm = str(tx.get("processed_at") or "")[11:16]
            piece = f"{tm + ' ' if tm else ''}{ch} {card} {amt}".strip()
            if ref:
                piece += f" ({ref})"
            parts.append(piece)
        self.teya_unmatched_lbl.setText(
            self.tr("ℹ️ Transazioni Teya non trovate su TeamSystem PMS ({n}): {items}").format(
                n=len(tu_list),
                items="   |   ".join(parts),
            )
        )
        self.teya_unmatched_frame.setVisible(True)

    def _persist_selected_groups(self) -> None:
        """Persiste sul Server la multiselezione gruppi corrente (`_persist_selected_groups`)."""
        if self._session_data is not None:
            try:
                updated = get_core_service_client().update_credits_audit_session_status(
                    self.current_audit_date(),
                    selected_groups=self._selected_groups,
                )
                self._session_data = updated
            except Exception as exc:
                logger.debug("Unable to persist selected_groups on session: %s", exc)
        else:
            try:
                get_core_service_client().save_credits_audit_config({"last_selected_groups": self._selected_groups})
            except Exception:
                pass
        self._refresh_status_badge()
        self._refresh_totals_and_cards()
        self._apply_filters()

    def _on_group_card_clicked(self, group_key: str, checked: bool) -> None:
        """Gestisce il clic su una delle 4 card gruppo mantenendo almeno 1 gruppo attivo (`_on_group_card_clicked`).

        Args:
            group_key (str): Chiave gruppo cliccata.
            checked (bool): Nuovo stato selezione.
        """
        cur = set(self._selected_groups)
        if checked:
            cur.add(group_key)
        else:
            if len(cur) <= 1 and group_key in cur:
                self._refresh_group_cards({})
                return
            cur.discard(group_key)
        self._selected_groups = [k for k in TARGET_GROUP_KEYS if k in cur]
        self._persist_selected_groups()

    def _select_default_groups(self) -> None:
        """Ripristina la selezione predefinita (`Carte & POS` + `Altri`) (`_select_default_groups`)."""
        self._selected_groups = list(DEFAULT_SELECTED_GROUPS)
        self._persist_selected_groups()

    def _select_all_groups(self) -> None:
        """Attiva tutti e 4 i gruppi (`_select_all_groups`)."""
        self._selected_groups = list(TARGET_GROUP_KEYS)
        self._persist_selected_groups()

    def _apply_filters(self) -> None:
        """Filtra le righe della sessione e ripopola la tabella (`_apply_filters`)."""
        items = (self._session_data or {}).get("items") or []
        q = self.search_edit.text().strip().lower()
        only_unchk = self.chk_only_unchecked.isChecked()
        only_drafts = self.chk_only_drafts.isChecked()
        only_refunds = self.chk_only_refunds.isChecked()
        only_teya = self.chk_only_teya_alerts.isChecked()

        filtered: list[dict[str, Any]] = []
        for it in items:
            if not item_in_selected_groups(it, self._selected_groups):
                continue
            if only_unchk and bool(it.get("checked")):
                continue
            if only_drafts and not bool(it.get("is_draft")) and str(it.get("source_kind") or "") != "DEPOSIT":
                continue
            if only_refunds and not bool(it.get("is_refund")):
                continue
            if only_teya and not bool(it.get("has_teya_alert")):
                continue
            if q:
                hay = " ".join(
                    [
                        str(it.get("room_number") or ""),
                        str(it.get("guest_name") or ""),
                        str(it.get("reservation_code") or ""),
                        str(it.get("document_label") or ""),
                        str(it.get("payment_active_name") or ""),
                        str(it.get("teya_message") or ""),
                        str(it.get("operator_note") or ""),
                        format_eur_it(int(it.get("amount_cents") or 0)),
                    ]
                ).lower()
                if q not in hay:
                    continue
            filtered.append(it)

        self._displayed_items = filtered
        self._populate_table()

    def _populate_table(self) -> None:
        """Popola la `QTableWidget` principale dalle righe filtrate (`_populate_table`)."""
        self._is_populating_table = True
        try:
            self.table.setRowCount(len(self._displayed_items))
            for r_idx, it in enumerate(self._displayed_items):
                item_id = int(it.get("id") or 0)
                checked = bool(it.get("checked"))
                is_draft = bool(it.get("is_draft"))
                is_refund = bool(it.get("is_refund"))
                has_teya_alert = bool(it.get("has_teya_alert"))
                teya_status = str(it.get("teya_match_status") or "NONE")

                chk_item = QTableWidgetItem("")
                chk_item.setFlags(
                    Qt.ItemFlag.ItemIsUserCheckable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                chk_item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
                chk_item.setData(Qt.ItemDataRole.UserRole, item_id)

                guest_txt = str(it.get("guest_name") or "")
                res_code = str(it.get("reservation_code") or "")
                if res_code:
                    guest_txt = f"{guest_txt} (#{res_code})" if guest_txt else f"#{res_code}"

                doc_txt = str(it.get("document_label") or "")
                if is_refund and "Storno" not in doc_txt:
                    doc_txt = f"Storno / {doc_txt}".strip()

                amt_cents = int(it.get("amount_cents") or 0)
                amt_item = QTableWidgetItem(format_eur_it(amt_cents))
                amt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if amt_cents < 0:
                    amt_item.setForeground(QColor("#B91C1C"))
                    f = amt_item.font()
                    f.setBold(True)
                    amt_item.setFont(f)

                teya_item = QTableWidgetItem(str(it.get("teya_message") or ""))
                if teya_status == TEYA_MATCH_MATCHED:
                    teya_item.setForeground(QColor("#166534"))
                elif teya_status in (TEYA_MATCH_CIRCUIT_MISMATCH, TEYA_MATCH_NOT_FOUND):
                    teya_item.setForeground(QColor("#B45309"))

                note_item = QTableWidgetItem(str(it.get("operator_note") or ""))
                note_item.setFlags(
                    Qt.ItemFlag.ItemIsEditable
                    | Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                )
                note_item.setData(Qt.ItemDataRole.UserRole, item_id)

                row_cells = [
                    chk_item,
                    QTableWidgetItem(str(it.get("room_number") or "")),
                    QTableWidgetItem(guest_txt),
                    QTableWidgetItem(doc_txt),
                    QTableWidgetItem(str(it.get("assigned_group_label") or "")),
                    QTableWidgetItem(str(it.get("payment_active_name") or "")),
                    amt_item,
                    teya_item,
                    note_item,
                ]

                bg_color: Optional[QColor] = None
                if is_refund:
                    bg_color = QColor("#FEF2F2")
                elif is_draft:
                    bg_color = QColor("#FFFBEB")
                elif has_teya_alert:
                    bg_color = QColor("#FFF7ED")
                elif checked:
                    bg_color = QColor("#F0FDF4")

                for c_idx, cell in enumerate(row_cells):
                    if c_idx not in (0, 8):
                        cell.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                    if bg_color is not None:
                        cell.setBackground(bg_color)
                    self.table.setItem(r_idx, c_idx, cell)

                if item_id:
                    teya_box = QWidget()
                    teya_lay = QHBoxLayout(teya_box)
                    teya_lay.setContentsMargins(4, 2, 4, 2)
                    teya_lay.setSpacing(4)

                    current_src = str(it.get("verification_source") or "").strip()
                    teya_msg = str(it.get("teya_message") or "").strip()

                    sources = list(self._verification_sources or ["WorldLine", "SumUp", "Teya"])
                    if current_src and not any(s.casefold() == current_src.casefold() for s in sources):
                        sources.append(current_src)

                    for src in sources:
                        is_selected = bool(current_src and current_src.casefold() == src.casefold())
                        cb_src = QCheckBox(src)
                        cb_src.setCursor(Qt.CursorShape.PointingHandCursor)
                        cb_src.setToolTip(
                            src if src.lower().startswith("verificato ") else f"Verificato {src}"
                        )
                        cb_src.setProperty("verification_source", src)
                        cb_src.setStyleSheet(
                            "QCheckBox { font-size: 11px; font-weight: 700; color: #065F46; spacing: 3px; }"
                            if is_selected
                            else "QCheckBox { font-size: 11px; color: #334155; spacing: 3px; }"
                        )
                        cb_src.blockSignals(True)
                        cb_src.setChecked(is_selected)
                        cb_src.blockSignals(False)
                        cb_src.toggled.connect(
                            lambda is_on, iid=item_id, s=src: self._on_row_verification_source_changed(
                                iid, s if is_on else ""
                            )
                        )
                        teya_lay.addWidget(cb_src)

                    if not checked:
                        btn_row_teya = QPushButton(self.tr("🔍 Teya"))
                        btn_row_teya.setCursor(Qt.CursorShape.PointingHandCursor)
                        btn_row_teya.setStyleSheet(
                            "QPushButton { background-color: #059669; color: white; font-weight: 700; "
                            "font-size: 11px; padding: 3px 8px; border-radius: 4px; border: none; }"
                            "QPushButton:hover { background-color: #047857; }"
                        )
                        btn_row_teya.setToolTip(
                            teya_msg or self.tr("Verifica su Teya questo accredito non spuntato.")
                        )
                        btn_row_teya.clicked.connect(
                            lambda _=False, iid=item_id: self.verify_item_with_teya(iid)
                        )
                        teya_lay.addWidget(btn_row_teya)

                    if teya_msg:
                        teya_lbl = QLabel(teya_msg)
                        color_hex = "#166534" if teya_status == TEYA_MATCH_MATCHED else "#B45309"
                        teya_lbl.setStyleSheet(f"color: {color_hex}; font-size: 10.5px; border: none;")
                        teya_lay.addWidget(teya_lbl)

                    teya_lay.addStretch()
                    self.table.setCellWidget(r_idx, 7, teya_box)
                else:
                    self.table.removeCellWidget(r_idx, 7)
        finally:
            self._is_populating_table = False

    def _on_row_verification_source_changed(self, item_id: int, source: str) -> None:
        """Aggiorna sul Server la fonte/gateway di verifica con un solo clic (`_on_row_verification_source_changed`).

        Args:
            item_id (int): Identificativo della riga accredito.
            source (str): Nome gateway selezionato (es. `'WorldLine'`, `'SumUp'`, `'Teya'`), oppure `''` se deselezionato.
        """
        if self._is_populating_table or not self._session_data or not item_id:
            return
        try:
            updated = get_core_service_client().update_credits_audit_item(
                self.current_audit_date(),
                item_id,
                checked=bool(source),
                verification_source=source,
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore aggiornamento fonte verifica"), str(exc))

    def _on_table_item_changed(self, cell: QTableWidgetItem) -> None:
        """Salva su Server la spunta `☑` o la nota operatore modificata (`_on_table_item_changed`).

        Args:
            cell (QTableWidgetItem): Cella modificata.
        """
        if self._is_populating_table or not self._session_data:
            return
        col = cell.column()
        if col not in (0, 8):
            return
        item_id = int(cell.data(Qt.ItemDataRole.UserRole) or 0)
        if not item_id:
            return
        try:
            if col == 0:
                new_checked = cell.checkState() == Qt.CheckState.Checked
                updated = get_core_service_client().update_credits_audit_item(
                    self.current_audit_date(),
                    item_id,
                    checked=new_checked,
                )
            else:
                updated = get_core_service_client().update_credits_audit_item(
                    self.current_audit_date(),
                    item_id,
                    operator_note=cell.text().strip(),
                )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore salvataggio"), str(exc))

    def _batch_toggle_visible(self, checked: bool) -> None:
        """Spunta o deseleziona tutte le righe attualmente visibili (`_batch_toggle_visible`).

        Args:
            checked (bool): Nuovo stato da applicare.
        """
        if not self._session_data or not self._displayed_items:
            return
        updates = [
            {"item_id": int(it["id"]), "checked": bool(checked)}
            for it in self._displayed_items
            if it.get("id")
        ]
        if not updates:
            return
        try:
            updated = get_core_service_client().batch_update_credits_audit_items(
                self.current_audit_date(),
                updates,
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore aggiornamento"), str(exc))

    def _open_row_context_menu(self, pos: Any) -> None:
        """Apre il menu contestuale sulla riga selezionata (`_open_row_context_menu`).

        Args:
            pos (Any): Posizione clic.
        """
        row = self.table.rowAt(pos.y())
        if row < 0 or row >= len(self._displayed_items):
            return
        it = self._displayed_items[row]
        menu = QMenu(self)
        res_id = str(it.get("reservation_id") or "").strip()
        if res_id:
            act_open = menu.addAction(self.tr("🌐 Apri prenotazione su TeamSystem PMS"))
            act_open.triggered.connect(lambda: webbrowser.open(f"{_TS_RESERVATION_URL_PREFIX}{res_id}"))
        act_copy = menu.addAction(self.tr("📋 Copia importo"))
        act_copy.triggered.connect(
            lambda: QApplication.clipboard().setText(format_eur_it(int(it.get("amount_cents") or 0)))
        )
        menu.exec(self.table.viewport().mapToGlobal(pos))

    # ------------------------------------------------------------------
    # Box Anomalie Manuale + Note + Chiusura
    # ------------------------------------------------------------------

    def _populate_unmatched_table(self) -> None:
        """Popola la tabella delle anomalie manuali non presenti su PMS (`_populate_unmatched_table`)."""
        entries = (self._session_data or {}).get("unmatched_entries") or []
        self.unmatched_table.setRowCount(len(entries))
        for r_idx, u in enumerate(entries):
            uid = int(u.get("id") or 0)
            self.unmatched_table.setItem(r_idx, 0, QTableWidgetItem(str(u.get("room_number") or "")))
            self.unmatched_table.setItem(r_idx, 1, QTableWidgetItem(str(u.get("group_label") or "")))
            self.unmatched_table.setItem(r_idx, 2, QTableWidgetItem(str(u.get("payment_method_label") or "")))
            self.unmatched_table.setItem(r_idx, 3, QTableWidgetItem(format_eur_it(int(u.get("amount_cents") or 0))))
            self.unmatched_table.setItem(r_idx, 4, QTableWidgetItem(str(u.get("description") or "")))
            self.unmatched_table.setItem(r_idx, 5, QTableWidgetItem(str(u.get("note") or "")))

            btn_del = QPushButton(self.tr("Elimina"))
            btn_del.clicked.connect(lambda _c=False, entry_id=uid: self._delete_unmatched_entry(entry_id))
            self.unmatched_table.setCellWidget(r_idx, 6, btn_del)

    def _on_add_unmatched_entry(self) -> None:
        """Aggiunge manualmente una voce anomala non trovata sul PMS (`_on_add_unmatched_entry`)."""
        if not self._session_data:
            QMessageBox.information(
                self,
                self.tr("Sincronizzazione richiesta"),
                self.tr("Sincronizza prima la giornata dal PMS prima di aggiungere anomalie."),
            )
            return
        amt_cents = int(round(float(self.unm_amount_spin.value()) * 100))
        if amt_cents == 0:
            QMessageBox.warning(self, self.tr("Importo non valido"), self.tr("Inserisci un importo diverso da zero."))
            return
        try:
            updated = get_core_service_client().add_credits_audit_unmatched_entry(
                self.current_audit_date(),
                room_number=self.unm_room_edit.text().strip(),
                group_key=str(self.unm_group_combo.currentData() or GROUP_CARDS_POS),
                payment_method_label=self.unm_method_edit.text().strip(),
                amount_cents=amt_cents,
                description=self.unm_desc_edit.text().strip(),
                note=self.unm_note_edit.text().strip(),
            )
            self.unm_room_edit.clear()
            self.unm_method_edit.clear()
            self.unm_desc_edit.clear()
            self.unm_note_edit.clear()
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore inserimento"), str(exc))

    def _delete_unmatched_entry(self, entry_id: int) -> None:
        """Elimina una voce anomala manuale (`_delete_unmatched_entry`).

        Args:
            entry_id (int): ID voce da rimuovere.
        """
        try:
            updated = get_core_service_client().delete_credits_audit_unmatched_entry(
                self.current_audit_date(),
                entry_id,
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore eliminazione"), str(exc))

    def _save_session_notes(self) -> None:
        """Salva le note di turno sulla sessione corrente (`_save_session_notes`)."""
        if not self._session_data:
            return
        try:
            updated = get_core_service_client().update_credits_audit_session_status(
                self.current_audit_date(),
                notes=self.notes_edit.text().strip(),
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore salvataggio note"), str(exc))

    def _toggle_session_closed(self) -> None:
        """Chiude o riapre la giornata di verifica corrente (`_toggle_session_closed`)."""
        if not self._session_data:
            return
        cur_st = str(self._session_data.get("status") or STATUS_OPEN).upper()
        new_st = STATUS_OPEN if cur_st == STATUS_CLOSED else STATUS_CLOSED
        try:
            updated = get_core_service_client().update_credits_audit_session_status(
                self.current_audit_date(),
                status=new_st,
                notes=self.notes_edit.text().strip(),
                selected_groups=self._selected_groups,
            )
            self._apply_session_data(updated)
        except Exception as exc:
            QMessageBox.warning(self, self.tr("Errore cambio stato"), str(exc))

    def _copy_post_it(self) -> None:
        """Copia negli appunti il testo del Post-it con eventuale sottoriga circuiti (`_copy_post_it`)."""
        main_txt = self.post_it_label.text().strip()
        sub_txt = self.post_it_breakdown_lbl.text().strip()
        full = f"{main_txt}\n{sub_txt}".strip() if sub_txt else main_txt
        QApplication.clipboard().setText(full)

    # ------------------------------------------------------------------
    # Export & Invio Email / WhatsApp
    # ------------------------------------------------------------------

    def export_pdf(self) -> None:
        """Esporta il PDF A4 giornaliero del Controllo Accrediti (`export_pdf`)."""
        if not self._session_data:
            return
        audit_compact = self.current_audit_date().strftime("%Y%m%d")
        path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva PDF Controllo Accrediti"),
            f"Controllo_Accrediti_{audit_compact}.pdf",
            "PDF (*.pdf)",
        )
        if not path:
            return
        ok, res, _raw = get_document_service_client().generate_credits_audit_pdf(
            self._session_data,
            selected_groups=self._selected_groups,
            hotel_name=_resolve_hotel_name(),
            output_path=path,
        )
        if not ok:
            QMessageBox.warning(self, self.tr("Errore export PDF"), str(res))
        else:
            QMessageBox.information(self, self.tr("PDF Esportato"), self.tr("Salvato in:\n{p}").format(p=res))

    def export_excel(self) -> None:
        """Esporta il file `.xlsx` giornaliero del Controllo Accrediti (`export_excel`)."""
        if not self._session_data:
            return
        audit_compact = self.current_audit_date().strftime("%Y%m%d")
        path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva Excel Controllo Accrediti"),
            f"Controllo_Accrediti_{audit_compact}.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        ok, res, _raw = get_document_service_client().generate_credits_audit_excel(
            self._session_data,
            selected_groups=self._selected_groups,
            hotel_name=_resolve_hotel_name(),
            output_path=path,
        )
        if not ok:
            QMessageBox.warning(self, self.tr("Errore export Excel"), str(res))
        else:
            QMessageBox.information(self, self.tr("Excel Esportato"), self.tr("Salvato in:\n{p}").format(p=res))

    def open_email_dialog(self) -> None:
        """Apre il dialogo invio Email con PDF + Excel giornalieri allegati (`open_email_dialog`)."""
        if not self._session_data:
            return
        hotel = _resolve_hotel_name()
        ok_p, pdf_path, _b1 = get_document_service_client().generate_credits_audit_pdf(
            self._session_data,
            selected_groups=self._selected_groups,
            hotel_name=hotel,
        )
        ok_x, xlsx_path, _b2 = get_document_service_client().generate_credits_audit_excel(
            self._session_data,
            selected_groups=self._selected_groups,
            hotel_name=hotel,
        )
        attachments: list[str] = []
        if ok_p and pdf_path:
            attachments.append(pdf_path)
        if ok_x and xlsx_path:
            attachments.append(xlsx_path)

        cfg = {}
        try:
            cfg = get_core_service_client().get_credits_audit_config() or {}
        except Exception:
            pass
        ctx = build_credits_audit_message_context(
            self._session_data,
            hotel_name=hotel,
            selected_groups=self._selected_groups,
        )
        subj = render_credits_audit_template(
            cfg.get("email_subject") or DEFAULT_CREDITS_AUDIT_EMAIL_SUBJECT,
            ctx,
        )
        body = render_credits_audit_template(
            cfg.get("email_template") or DEFAULT_CREDITS_AUDIT_EMAIL_TEMPLATE,
            ctx,
        )
        dlg = create_email_send_dialog(
            parent=self,
            to_email=str(cfg.get("email_recipients") or ""),
            subject=subj,
            body=body,
            attachments=attachments,
        )
        dlg.exec()

    def open_whatsapp_dialog(self) -> None:
        """Apre il dialogo invio WhatsApp con PDF giornaliero allegato (`open_whatsapp_dialog`)."""
        if not self._session_data:
            return
        hotel = _resolve_hotel_name()
        ok_p, pdf_path, _b1 = get_document_service_client().generate_credits_audit_pdf(
            self._session_data,
            selected_groups=self._selected_groups,
            hotel_name=hotel,
        )
        cfg = {}
        try:
            cfg = get_core_service_client().get_credits_audit_config() or {}
        except Exception:
            pass
        ctx = build_credits_audit_message_context(
            self._session_data,
            hotel_name=hotel,
            selected_groups=self._selected_groups,
        )
        text = render_credits_audit_template(
            cfg.get("whatsapp_template") or DEFAULT_CREDITS_AUDIT_WHATSAPP_TEMPLATE,
            ctx,
        )
        dlg = create_messaging_send_dialog(
            parent=self,
            phone=str(cfg.get("whatsapp_recipients") or ""),
            message=text,
            attachments=[pdf_path] if (ok_p and pdf_path) else [],
        )
        dlg.exec()
