"""Finestra modale `PmsInsertDialog` per l'inserimento guidato di prenotazioni in TeamSystem PMS (`features/quotes/ui/pms_insert_dialog.py`).

Progettata secondo i principi di UI/UX design di un moderno gestionale alberghiero (scheda Check-in /
Prenotazione) in coerenza con la Home e il modulo Check-in di PaoloSoft:
- Intestazione Hospitality Navy con stato prenotazione, riferimenti e periodo soggiorno/evento.
- Workspace responsivo a 2 colonne (`QSplitter`): scheda operativa a sinistra e folio riepilogo live,
  caparra confirmatoria (con tutela fiscale inderogabile) e controllo avanzamento a destra.
- Dati di fatturazione direttamente visibili e compilabili nella schermata principale (preview), con
  attivazione automatica su digitazione, validazione inline immediata (SDI/ospite/caparra/date) e
  divulgazione progressiva per i campi opzionali PA, note per camera, opzioni tecniche e registro live.
- Rimozione dei campi non richiesti Voucher e Segmento di Mercato dall'interfaccia operatore.
"""
from __future__ import annotations

import html
import re
from dataclasses import replace
from datetime import date, datetime
from typing import Any, Optional

from PyQt6.QtCore import QDate, QTime, Qt, QTimer
from PyQt6.QtGui import QCloseEvent, QGuiApplication, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from core.progress_utils import compute_clamped_step_progress
from core.property_profile import get_property_profile
from core.service_ports import get_pms_service_client
from core.ui_ports import create_background_task, stop_background_task
from features.quotes.domain.pms import (
    DEFAULT_PMS_PAYMENT_METHODS,
    PMS_RESERVATION_STATUSES,
    PmsBillChargeItem,
    PmsBillingInfo,
    PmsInsertionResult,
    PmsMeetingRoomReservationItem,
    PmsReservationRequest,
    apply_option_release_statement_to_note,
    compute_net_resource_prices,
    map_circuit_to_teamsystem,
)
from features.quotes.ui.pms_insert_theme import (
    WheelGuardFilter,
    apply_field_validation_state,
    apply_status_pill_style,
    build_pms_dialog_stylesheet,
    install_wheel_guard,
    make_field_block,
    make_section_card,
)
from services.contracts.pms import (
    compute_manual_daily_prices_payload,
    normalize_pms_time_range,
)

TOTAL_PMS_STEPS = 10
_SDI_REGEX = re.compile(r"^[A-Za-z0-9]{6,7}$")


def _configure_non_default_button(btn: QPushButton) -> QPushButton:
    """Disattiva `autoDefault` e `default` su un `QPushButton` in dialogo per prevenire invii accidentali con Invio (`_configure_non_default_button`).

    Args:
        btn (QPushButton): Pulsante da configurare.

    Returns:
        QPushButton: Lo stesso pulsante con cursore mano e flag `autoDefault=False`.
    """
    btn.setAutoDefault(False)
    btn.setDefault(False)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    return btn


class PmsInsertDialog(QDialog):
    """Finestra modale gestionale PyQt6 per verifica, completamento e invio della prenotazione in TeamSystem PMS (`PmsInsertDialog`).

    Attributes:
        _run_async (bool): Se `True`, esegue chiamate di rete e inserimento PMS su thread worker in background.
        request (PmsReservationRequest): Richiesta iniziale preparata dal Document Generator o dalla Dashboard.
        pms_service (Any): Servizio PMS HTTP (`PmsServiceClient`) o stub di test.
        initial_headless (bool): Stato iniziale della modalità headless per l'eventuale fallback browser.
        already_inserted_at (Optional[datetime]): Eventuale timestamp di un inserimento PMS precedente.
        already_inserted_notes (Optional[str]): Eventuali note del precedente inserimento PMS.
        source_doc (Optional[Any]): Entità di dominio `Document` opzionale per quadratura contabile e omaggi.
        doc_grand_total (Optional[float]): Totale complessivo del documento sorgente per confronto quadratura.
        last_result (Optional[PmsInsertionResult]): Ultimo esito restituito dall'inserimento PMS.
    """

    _run_async: bool = True

    def __init__(
        self,
        request: PmsReservationRequest,
        pms_service: Optional[Any] = None,
        initial_headless: bool = True,
        already_inserted_at: Optional[datetime] = None,
        already_inserted_notes: Optional[str] = None,
        source_doc: Optional[Any] = None,
        doc_grand_total: Optional[float] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la finestra gestionale di inserimento PMS configurando stato, tema WCAG e layout responsivo (`__init__`).

        Args:
            request (PmsReservationRequest): Richiesta prenotazione TeamSystem PMS.
            pms_service (Optional[Any]): Client HTTP PMS o servizio iniettato nei test.
            initial_headless (bool): Se `True`, avvia il fallback browser in modalità headless.
            already_inserted_at (Optional[datetime]): Timestamp eventuale inserimento precedente.
            already_inserted_notes (Optional[str]): Note eventuale inserimento precedente.
            source_doc (Optional[Any]): Documento sorgente di dominio opzionale.
            doc_grand_total (Optional[float]): Totale del documento da confrontare nella quadratura folio.
            parent (Optional[QWidget]): Widget genitore PyQt6.
        """
        super().__init__(parent)
        self.request = request
        self.pms_service = pms_service if pms_service is not None else get_pms_service_client()
        self.initial_headless = initial_headless
        self.already_inserted_at = already_inserted_at
        self.already_inserted_notes = already_inserted_notes
        self.source_doc = source_doc
        self.doc_grand_total = (
            float(doc_grand_total)
            if doc_grand_total is not None
            else (float(getattr(source_doc, "grand_total", 0.0)) if source_doc is not None else None)
        )
        self.last_result: Optional[PmsInsertionResult] = None
        self._worker: Optional[Any] = None
        self._payment_methods_worker: Optional[Any] = None
        self._time_resources_worker: Optional[Any] = None
        self._meeting_avail_worker: Optional[Any] = None
        self._metadata_worker: Optional[Any] = None
        self._customer_search_worker: Optional[Any] = None
        self._user_edited_payment_method: bool = False
        self._pms_payment_methods_loaded_live: bool = False
        self._elapsed_seconds: int = 0
        self._room_note_edits: list[dict[str, QLineEdit]] = []
        self._room_pms_code_combos: list[QComboBox] = []
        self._meeting_row_widgets: list[dict[str, Any]] = []
        self._pms_time_rooms: list[dict[str, Any]] = []
        self._pms_layouts: list[dict[str, Any]] = []
        self._pms_tags: list[dict[str, Any]] = []
        self._selected_company_id: str = str(getattr(request, "company_id", None) or "").strip()
        self._selected_agency_id: str = str(getattr(request, "agency_id", None) or "").strip()
        self._selected_main_guest_id: str = str(getattr(request, "main_guest_id", None) or "").strip()
        self._pos_charge_rows: list[dict[str, Any]] = []
        self._option_release_note_template: str = self._load_option_release_note_template()
        self._wheel_guard = WheelGuardFilter(self)
        self._ui_ready: bool = False

        self.setObjectName("PmsInsertDialog")
        self.setModal(True)
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )

        doc_type_label = self._resolve_doc_type_label()
        self.setWindowTitle(
            self.tr("Scheda Inserimento PMS ({doc_type}) — #{ref}").format(
                doc_type=doc_type_label,
                ref=self.request.document_hash,
            )
        )
        self.setStyleSheet(build_pms_dialog_stylesheet())

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._on_tick_elapsed)

        self._build_ui()
        self._apply_responsive_window_geometry(parent)
        self._ui_ready = True

        self._submit_shortcut = QShortcut(QKeySequence("Ctrl+Return"), self)
        self._submit_shortcut.activated.connect(self._on_submit_shortcut)
        self._submit_shortcut_enter = QShortcut(QKeySequence("Ctrl+Enter"), self)
        self._submit_shortcut_enter.activated.connect(self._on_submit_shortcut)

        self._refresh_live_summary()
        self._run_live_validation()

    def _resolve_doc_type_label(self) -> str:
        """Restituisce l'etichetta sintetica del tipo operazione per titolo e badge header (`_resolve_doc_type_label`).

        Returns:
            str: Etichetta localizzata (es. `'Conferma'`, `'Opzione'`, `'Conversione Opzione'`).
        """
        label = (
            self.tr("Opzione")
            if self.request.is_optioned
            else (
                self.tr("Conversione Opzione")
                if self.request.convert_existing_option
                else self.tr("Conferma")
            )
        )
        if getattr(self.request, "is_group", False):
            label = f"{label} · {self.tr('Gruppo')}"
        elif getattr(self.request, "is_meeting_only", False):
            label = f"{label} · {self.tr('Sale Meeting')}"
        return label

    def _apply_responsive_window_geometry(self, parent: Optional[QWidget] = None) -> None:
        """Dimensiona e centra la finestra in base allo schermo attivo con proporzioni 63% / 37% (`_apply_responsive_window_geometry`).

        Args:
            parent (Optional[QWidget]): Eventuale finestra genitore da cui rilevare il monitor.
        """
        screen = None
        if parent is not None:
            try:
                screen = parent.screen()
            except Exception:
                screen = None
        if screen is None:
            screen = QGuiApplication.primaryScreen()

        if screen is not None:
            avail = screen.availableGeometry()
            max_w = max(860, avail.width() - 36)
            max_h = max(560, avail.height() - 48)
            target_w = min(1360, max(int(avail.width() * 0.86), min(1180, max_w)), max_w)
            target_h = min(880, max(int(avail.height() * 0.88), min(760, max_h)), max_h)
            self.setMinimumSize(min(920, max_w), min(580, max_h))
            self.resize(target_w, target_h)
            x = avail.x() + max(0, (avail.width() - target_w) // 2)
            y = avail.y() + max(0, (avail.height() - target_h) // 2)
            self.move(x, y)
        else:
            target_w = 1280
            self.setMinimumSize(920, 580)
            self.resize(target_w, 840)

        if hasattr(self, "main_splitter"):
            left_w = max(560, int(target_w * 0.63))
            right_w = max(340, target_w - left_w - 28)
            self.main_splitter.setSizes([left_w, right_w])

    @staticmethod
    def _load_option_release_note_template() -> str:
        """Legge il template opzionale per la riga di rilascio opzione dalle impostazioni PMS (`_load_option_release_note_template`).

        Returns:
            str: Template personalizzato configurato oppure stringa vuota.
        """
        try:
            from api_sdk.remote_catalogs import CatalogHttpCache

            settings = CatalogHttpCache.get_system_settings()
            return str(getattr(settings, "pms_option_release_note_template", None) or "").strip()
        except Exception:
            return ""

    def _on_submit_shortcut(self) -> None:
        """Gestisce la scorciatoia `Ctrl+Invio` per avviare l'inserimento quando consentito (`_on_submit_shortcut`)."""
        if hasattr(self, "start_btn") and self.start_btn.isVisible() and self.start_btn.isEnabled() and not self.is_running():
            self.start_insertion()

    def _build_ui(self) -> None:
        """Costruisce l'intera gerarchia visiva gestionale a 2 colonne di `PmsInsertDialog` (`_build_ui`)."""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._build_header_bar(root)
        self._build_status_banners(root)

        # Workspace centrale a 2 colonne (Scheda Operativa | Folio Riepilogo & Controllo)
        workspace_host = QWidget()
        workspace_host.setObjectName("pmsTransparentBox")
        workspace_lay = QVBoxLayout(workspace_host)
        workspace_lay.setContentsMargins(14, 10, 14, 10)
        workspace_lay.setSpacing(0)

        self.main_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter.setObjectName("pmsWorkspaceSplitter")
        self.main_splitter.setChildrenCollapsible(False)

        # Colonna sinistra: Scheda operativa (Anagrafiche, Fatturazione, Alloggi/Sale, POS, Note)
        self.left_scroll = QScrollArea()
        self.left_scroll.setObjectName("pmsColumnScroll")
        self.left_scroll.setWidgetResizable(True)
        self.left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        left_content = QWidget()
        left_content.setObjectName("pmsColumnContent")
        left_vbox = QVBoxLayout(left_content)
        left_vbox.setContentsMargins(0, 0, 8, 8)
        left_vbox.setSpacing(10)

        self._build_parties_card(left_vbox)
        self._build_billing_card(left_vbox)
        self._build_rooms_card(left_vbox)
        self._build_meetings_card(left_vbox)
        self._build_pos_charges_card(left_vbox)
        self._build_notes_and_tags_card(left_vbox)
        left_vbox.addStretch(1)

        self.left_scroll.setWidget(left_content)
        self.main_splitter.addWidget(self.left_scroll)

        # Colonna destra: Anteprima Folio Live, Caparra & Tutela Fiscale, Opzioni, Avanzamento
        self.right_scroll = QScrollArea()
        self.right_scroll.setObjectName("pmsColumnScroll")
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        right_content = QWidget()
        right_content.setObjectName("pmsColumnContent")
        right_vbox = QVBoxLayout(right_content)
        right_vbox.setContentsMargins(8, 0, 2, 8)
        right_vbox.setSpacing(10)

        self._build_summary_folio_card(right_vbox)
        self._build_deposit_card(right_vbox)
        self._build_options_card(right_vbox)
        self._build_progress_card(right_vbox)
        right_vbox.addStretch(1)

        self.right_scroll.setWidget(right_content)
        self.main_splitter.addWidget(self.right_scroll)

        self.main_splitter.setStretchFactor(0, 3)
        self.main_splitter.setStretchFactor(1, 2)
        workspace_lay.addWidget(self.main_splitter, 1)
        root.addWidget(workspace_host, 1)

        self._build_footer_bar(root)

        if self.request.is_optioned:
            self._on_option_settings_changed()
        elif self._run_async:
            self._load_pms_payment_methods_async(force_refresh=False)
        if self._run_async:
            self._load_pms_reservation_metadata_async(force_refresh=False)
        if self._run_async and getattr(self.request, "meetings", ()):
            self._load_pms_time_resources_async(force_refresh=False)

    # ------------------------------------------------------------------
    # Header Bar & Contextual Banners
    # ------------------------------------------------------------------

    def _build_header_bar(self, root: QVBoxLayout) -> None:
        """Costruisce la barra superiore Hospitality Navy con identità ospite, soggiorno e stato (`_build_header_bar`).

        Args:
            root (QVBoxLayout): Layout radice del dialogo.
        """
        header = QFrame()
        header.setObjectName("pmsHeaderBar")
        h_lay = QHBoxLayout(header)
        h_lay.setContentsMargins(18, 12, 18, 12)
        h_lay.setSpacing(14)

        left_col = QVBoxLayout()
        left_col.setContentsMargins(0, 0, 0, 0)
        left_col.setSpacing(4)

        row_top = QHBoxLayout()
        row_top.setContentsMargins(0, 0, 0, 0)
        row_top.setSpacing(10)

        self.header_type_badge = QLabel(self._resolve_doc_type_label().upper())
        badge_tone = (
            "warning"
            if self.request.is_optioned
            else ("purple" if getattr(self.request, "is_group", False) else "info")
        )
        apply_status_pill_style(self.header_type_badge, badge_tone, compact=True)
        row_top.addWidget(self.header_type_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        guest_title = QLabel(
            f"{self.request.pms_customer_full_name}"
        )
        guest_title.setStyleSheet("color: #FFFFFF; font-size: 16px; font-weight: 700;")
        row_top.addWidget(guest_title, 0, Qt.AlignmentFlag.AlignVCenter)

        ref_pill = QLabel(f"#{self.request.document_hash}")
        ref_pill.setStyleSheet(
            "background-color: #1E3A5F; color: #E2E8F0; border: 1px solid #335C85; "
            "border-radius: 8px; padding: 2px 9px; font-size: 11.5px; font-weight: 700;"
        )
        row_top.addWidget(ref_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        row_top.addStretch()
        left_col.addLayout(row_top)

        meta_parts: list[str] = []
        if getattr(self.request, "is_meeting_only", False):
            total_days = max(1, (self.request.check_out - self.request.check_in).days + 1)
            if self.request.check_in == self.request.check_out:
                meta_parts.append(
                    self.tr("Evento: {d} (1 giorno)").format(d=self.request.check_in.strftime("%d/%m/%Y"))
                )
            else:
                meta_parts.append(
                    self.tr("Evento: {d1} → {d2} ({days} giorni)").format(
                        d1=self.request.check_in.strftime("%d/%m/%Y"),
                        d2=self.request.check_out.strftime("%d/%m/%Y"),
                        days=total_days,
                    )
                )
        else:
            nights = max(1, (self.request.check_out - self.request.check_in).days)
            meta_parts.append(
                self.tr("Soggiorno: {d1} → {d2} ({n} notti)").format(
                    d1=self.request.check_in.strftime("%d/%m/%Y"),
                    d2=self.request.check_out.strftime("%d/%m/%Y"),
                    n=nights,
                )
            )
            total_rooms = sum(max(1, r.quantity) for r in self.request.rooms)
            total_adults = sum(r.adults * max(1, r.quantity) for r in self.request.rooms)
            total_children = sum(r.children * max(1, r.quantity) for r in self.request.rooms)
            occ_str = f"{total_rooms} cam. · {total_adults} Ad."
            if total_children > 0:
                occ_str += f" · {total_children} Bamb."
            meta_parts.append(occ_str)

        if self.request.email:
            meta_parts.append(self.request.email)
        if self.request.phone:
            meta_parts.append(self.request.phone)

        meta_lbl = QLabel("  ·  ".join(meta_parts))
        meta_lbl.setWordWrap(True)
        meta_lbl.setStyleSheet("color: #CBD5E1; font-size: 12px; font-weight: 500;")
        left_col.addWidget(meta_lbl)
        h_lay.addLayout(left_col, 1)

        # Stato prenotazione a destra
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(3)
        right_col.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.status_caption_lbl = QLabel(self.tr("Stato Prenotazione PMS"))
        self.status_caption_lbl.setStyleSheet("color: #CBD5E1; font-size: 11px; font-weight: 600;")
        self.status_caption_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)

        self.status_indicator_combo = QComboBox()
        self.status_indicator_combo.setMinimumWidth(148)
        self.status_indicator_combo.setAccessibleName(self.tr("Stato Prenotazione PMS"))
        install_wheel_guard(self.status_indicator_combo, self._wheel_guard)
        for st_val in PMS_RESERVATION_STATUSES:
            self.status_indicator_combo.addItem(st_val, st_val)
        initial_status = "Opzionata" if self.request.is_optioned else "Confermata"
        if self.already_inserted_notes and "cancellata" in self.already_inserted_notes.lower():
            initial_status = "Cancellata"
        idx_st = self.status_indicator_combo.findData(initial_status)
        if idx_st >= 0:
            self.status_indicator_combo.setCurrentIndex(idx_st)
        self.status_indicator_combo.currentTextChanged.connect(self._on_status_indicator_changed)
        self._apply_status_indicator_style(initial_status)
        self.status_caption_lbl.setBuddy(self.status_indicator_combo)

        right_col.addWidget(self.status_caption_lbl)
        right_col.addWidget(self.status_indicator_combo)
        if self.request.is_optioned:
            self.status_caption_lbl.setVisible(False)
            self.status_indicator_combo.setVisible(False)
        h_lay.addLayout(right_col)

        root.addWidget(header)

    def _build_status_banners(self, root: QVBoxLayout) -> None:
        """Costruisce i banner contestuali per aggiornamento/conversione opzione o duplicato (`_build_status_banners`).

        Args:
            root (QVBoxLayout): Layout radice del dialogo.
        """
        has_existing_pms = bool(self.request.convert_existing_option and self.request.existing_pms_code)
        if not has_existing_pms and self.already_inserted_at is None:
            return

        banners_wrap = QWidget()
        banners_wrap.setObjectName("pmsTransparentBox")
        b_lay = QVBoxLayout(banners_wrap)
        b_lay.setContentsMargins(14, 10, 14, 0)
        b_lay.setSpacing(8)

        if has_existing_pms:
            conv_frame = QFrame()
            conv_frame.setObjectName("pmsConvBanner")
            conv_layout = QVBoxLayout(conv_frame)
            conv_layout.setContentsMargins(12, 8, 12, 8)
            conv_layout.setSpacing(3)
            if self.already_inserted_at is not None:
                cb_text = self.tr(
                    "Aggiorna prenotazione PMS esistente (#{code}) — tariffe camere, stato, note e addebiti POS"
                ).format(code=self.request.existing_pms_code)
                sub_text = self.tr(
                    "Rilevato inserimento PMS precedente su questo documento: tariffe camere, stato e addebiti "
                    "verranno applicati alla prenotazione #{code}. Deseleziona solo per creare una nuova prenotazione."
                ).format(code=self.request.existing_pms_code)
            else:
                cb_text = self.tr(
                    "Converti e aggiorna opzione PMS esistente (#{code}) in 'Confermata'"
                ).format(code=self.request.existing_pms_code)
                sub_text = self.tr(
                    "Rilevata prenotazione opzionata creata dal preventivo di origine: aggiornerà stato, "
                    "tariffe camere, note e rimuoverà la scadenza opzione."
                )
            self.convert_option_cb = QCheckBox(cb_text)
            self.convert_option_cb.setChecked(True)
            self.convert_option_cb.setStyleSheet("color: #166534; font-weight: 700; font-size: 13px;")
            conv_layout.addWidget(self.convert_option_cb)

            conv_sub_lbl = QLabel(sub_text)
            conv_sub_lbl.setWordWrap(True)
            conv_sub_lbl.setStyleSheet("color: #166534; font-size: 12px;")
            conv_layout.addWidget(conv_sub_lbl)
            b_lay.addWidget(conv_frame)

        if self.already_inserted_at is not None:
            warn_frame = QFrame()
            warn_frame.setObjectName("pmsWarnBanner")
            warn_layout = QVBoxLayout(warn_frame)
            warn_layout.setContentsMargins(12, 8, 12, 8)
            ts_str = self.already_inserted_at.strftime("%d/%m/%Y %H:%M")
            extra_note = f" ({self.already_inserted_notes})" if self.already_inserted_notes else ""
            if has_existing_pms:
                warn_msg = self.tr(
                    "Attenzione: documento già inserito nel PMS il {timestamp}{notes}. "
                    "Lascia attiva la spunta sopra per aggiornare #{code}, oppure deselezionala per crearne una nuova."
                ).format(timestamp=ts_str, notes=extra_note, code=self.request.existing_pms_code)
            else:
                warn_msg = self.tr(
                    "Attenzione: questa Conferma risulta già inserita nel PMS il {timestamp}{notes}. "
                    "Avviando nuovamente la procedura verrà creata una nuova prenotazione su TeamSystem."
                ).format(timestamp=ts_str, notes=extra_note)
            self.duplicate_warn_lbl = QLabel(warn_msg)
            self.duplicate_warn_lbl.setWordWrap(True)
            self.duplicate_warn_lbl.setStyleSheet("color: #92400E; font-weight: 600; font-size: 12px;")
            warn_layout.addWidget(self.duplicate_warn_lbl)
            b_lay.addWidget(warn_frame)

        root.addWidget(banners_wrap)

    # ------------------------------------------------------------------
    # Left Column — Card 1: Anagrafiche & Intestatario
    # ------------------------------------------------------------------

    def _build_parties_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Anagrafiche (Prenotante, Ospite separato, Azienda e Agenzia/TO) (`_build_parties_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna operativa sinistra.
        """
        card, body = make_section_card(
            self.tr("Anagrafiche e Soggetti Prenotazione"),
            accent_color="#0F2942",
            subtitle=self.tr("Prenotante, eventuale ospite effettivo distinto, Azienda o Agenzia / Tour Operator collegata."),
        )

        # Riga Prenotante (contesto chiaro) + Switch Ospite diverso
        booker_strip = QFrame()
        booker_strip.setObjectName("pmsSubCard")
        bs_lay = QVBoxLayout(booker_strip)
        bs_lay.setContentsMargins(12, 9, 12, 9)
        bs_lay.setSpacing(6)

        booker_row = QHBoxLayout()
        booker_row.setSpacing(10)
        contact_bits = [x for x in (self.request.email, self.request.phone) if x]
        contact_suffix = f"  ·  {'  ·  '.join(contact_bits)}" if contact_bits else ""
        booker_info = QLabel(
            f"<b>{self.tr('Prenotante')}:</b> {html.escape(self.request.pms_customer_full_name)}"
            f"<span style='color:#475569;'>{html.escape(contact_suffix)}</span>"
        )
        booker_info.setTextFormat(Qt.TextFormat.RichText)
        booker_info.setWordWrap(True)
        booker_info.setStyleSheet("color: #0F172A; font-size: 13px;")
        booker_row.addWidget(booker_info, 1)
        bs_lay.addLayout(booker_row)

        init_diff_guest = bool(getattr(self.request, "booker_differs_from_guest", False))
        self.booker_differs_cb = QCheckBox(
            self.tr("Ospite principale diverso dal Prenotante ({booker})").format(
                booker=self.request.pms_customer_full_name
            )
        )
        self.booker_differs_cb.setChecked(init_diff_guest)
        self.booker_differs_cb.setStyleSheet("font-weight: 600; color: #0F2942;")
        self.booker_differs_cb.setToolTip(
            self.tr(
                "Su TeamSystem separa Prenotante (customerPersonId) e Ospite effettivo (mainGuestId), "
                "utile quando prenota un'azienda, una segreteria o un familiare."
            )
        )
        bs_lay.addWidget(self.booker_differs_cb)

        # Pannello progressivo Ospite Principale
        self.main_guest_row_widget = QWidget()
        self.main_guest_row_widget.setObjectName("pmsTransparentBox")
        mg_vbox = QVBoxLayout(self.main_guest_row_widget)
        mg_vbox.setContentsMargins(0, 6, 0, 2)
        mg_vbox.setSpacing(6)

        mg_grid = QGridLayout()
        mg_grid.setContentsMargins(0, 0, 0, 0)
        mg_grid.setHorizontalSpacing(10)
        mg_grid.setVerticalSpacing(6)

        self.main_guest_first_name_edit = QLineEdit(str(getattr(self.request, "main_guest_first_name", None) or ""))
        self.main_guest_first_name_edit.setPlaceholderText(self.tr("Es. Luca"))
        self.main_guest_last_name_edit = QLineEdit(str(getattr(self.request, "main_guest_last_name", None) or ""))
        self.main_guest_last_name_edit.setPlaceholderText(self.tr("Es. Bianchi"))
        self.main_guest_email_edit = QLineEdit(str(getattr(self.request, "main_guest_email", None) or ""))
        self.main_guest_email_edit.setPlaceholderText(self.tr("opzionale"))
        self.main_guest_phone_edit = QLineEdit(str(getattr(self.request, "main_guest_phone", None) or ""))
        self.main_guest_phone_edit.setPlaceholderText(self.tr("opzionale"))

        self.search_main_guest_btn = _configure_non_default_button(QPushButton(self.tr("Cerca PMS")))
        self.search_main_guest_btn.setObjectName("secondaryAction")
        self.search_main_guest_btn.setToolTip(self.tr("Cerca persona fisica già registrata su TeamSystem PMS"))
        self.search_main_guest_btn.clicked.connect(lambda _c=False: self.search_pms_customer_for_role("PERSON"))

        self.main_guest_id_badge_lbl = QLabel()
        apply_status_pill_style(self.main_guest_id_badge_lbl, "success", compact=True)

        mg_grid.addWidget(
            make_field_block(self.tr("Nome Ospite *"), self.main_guest_first_name_edit),
            0,
            0,
        )
        mg_grid.addWidget(
            make_field_block(
                self.tr("Cognome Ospite *"),
                self.main_guest_last_name_edit,
                trailing_widgets=[self.search_main_guest_btn, self.main_guest_id_badge_lbl],
            ),
            0,
            1,
        )
        mg_grid.addWidget(
            make_field_block(self.tr("Email Ospite"), self.main_guest_email_edit),
            1,
            0,
        )
        mg_grid.addWidget(
            make_field_block(self.tr("Telefono Ospite"), self.main_guest_phone_edit),
            1,
            1,
        )
        mg_grid.setColumnStretch(0, 1)
        mg_grid.setColumnStretch(1, 1)
        mg_vbox.addLayout(mg_grid)

        self.main_guest_validation_lbl = QLabel()
        self.main_guest_validation_lbl.setWordWrap(True)
        self.main_guest_validation_lbl.setStyleSheet("color: #991B1B; font-size: 11.5px; font-weight: 600;")
        self.main_guest_validation_lbl.setVisible(False)
        mg_vbox.addWidget(self.main_guest_validation_lbl)

        def _clear_mg_id(_txt: str) -> None:
            self._selected_main_guest_id = ""
            self._update_party_link_badges()
            self._refresh_live_summary()
            self._run_live_validation()

        self.main_guest_first_name_edit.textEdited.connect(_clear_mg_id)
        self.main_guest_last_name_edit.textEdited.connect(_clear_mg_id)
        self.main_guest_first_name_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())
        self.main_guest_last_name_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())
        self.main_guest_email_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())
        self.main_guest_phone_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())

        self.main_guest_row_widget.setVisible(init_diff_guest)
        self.booker_differs_cb.toggled.connect(self._on_booker_differs_toggled)
        bs_lay.addWidget(self.main_guest_row_widget)
        body.addWidget(booker_strip)

        # Griglia Azienda / Società e Agenzia / Tour Operator
        parties_grid = QGridLayout()
        parties_grid.setContentsMargins(0, 0, 0, 0)
        parties_grid.setHorizontalSpacing(10)
        parties_grid.setVerticalSpacing(10)

        self.company_name_edit = QLineEdit(str(getattr(self.request, "company_name", None) or ""))
        self.company_name_edit.setPlaceholderText(self.tr("Ragione sociale Azienda (es. Acme S.r.l.)"))
        self.company_name_edit.returnPressed.connect(lambda: self.search_pms_customer_for_role("COMPANY"))

        self.search_company_btn = _configure_non_default_button(QPushButton(self.tr("Cerca PMS")))
        self.search_company_btn.setObjectName("secondaryAction")
        self.search_company_btn.setToolTip(
            self.tr("Cerca un'azienda su TeamSystem e precompila automaticamente i dati di fatturazione")
        )
        self.search_company_btn.clicked.connect(lambda _c=False: self.search_pms_customer_for_role("COMPANY"))

        self.clear_company_btn = _configure_non_default_button(QPushButton("×"))
        self.clear_company_btn.setObjectName("clearIconBtn")
        self.clear_company_btn.setToolTip(self.tr("Scollega e svuota Azienda"))
        self.clear_company_btn.setAccessibleName(self.tr("Scollega Azienda"))
        self.clear_company_btn.clicked.connect(self._clear_company_selection)

        self.company_id_badge_lbl = QLabel()
        apply_status_pill_style(self.company_id_badge_lbl, "success", compact=True)

        def _on_company_text_edited(_txt: str) -> None:
            self._selected_company_id = ""
            self._update_party_link_badges()
            self._on_party_or_billing_changed()

        self.company_name_edit.textEdited.connect(_on_company_text_edited)
        self.company_name_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())

        parties_grid.addWidget(
            make_field_block(
                self.tr("Azienda / Società"),
                self.company_name_edit,
                trailing_widgets=[self.search_company_btn, self.clear_company_btn, self.company_id_badge_lbl],
            ),
            0,
            0,
            1,
            3,
        )

        self.agency_name_edit = QLineEdit(str(getattr(self.request, "agency_name", None) or ""))
        self.agency_name_edit.setPlaceholderText(self.tr("Nome Agenzia o Tour Operator"))
        self.agency_name_edit.returnPressed.connect(lambda: self.search_pms_customer_for_role("AGENCY"))

        self.agency_iata_edit = QLineEdit(str(getattr(self.request, "agency_iata_code", None) or ""))
        self.agency_iata_edit.setPlaceholderText("IATA")
        self.agency_iata_edit.setMaximumWidth(110)

        self.search_agency_btn = _configure_non_default_button(QPushButton(self.tr("Cerca PMS")))
        self.search_agency_btn.setObjectName("secondaryAction")
        self.search_agency_btn.setToolTip(self.tr("Cerca un'agenzia/TO già presente su TeamSystem"))
        self.search_agency_btn.clicked.connect(lambda _c=False: self.search_pms_customer_for_role("AGENCY"))

        self.clear_agency_btn = _configure_non_default_button(QPushButton("×"))
        self.clear_agency_btn.setObjectName("clearIconBtn")
        self.clear_agency_btn.setToolTip(self.tr("Scollega e svuota Agenzia / TO"))
        self.clear_agency_btn.setAccessibleName(self.tr("Scollega Agenzia"))
        self.clear_agency_btn.clicked.connect(self._clear_agency_selection)

        self.agency_id_badge_lbl = QLabel()
        apply_status_pill_style(self.agency_id_badge_lbl, "success", compact=True)

        def _on_agency_text_edited(_txt: str) -> None:
            self._selected_agency_id = ""
            self._update_party_link_badges()
            self._on_party_or_billing_changed()

        self.agency_name_edit.textEdited.connect(_on_agency_text_edited)
        self.agency_name_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())
        self.agency_iata_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())

        parties_grid.addWidget(
            make_field_block(
                self.tr("Agenzia / Tour Operator"),
                self.agency_name_edit,
                trailing_widgets=[self.search_agency_btn, self.clear_agency_btn, self.agency_id_badge_lbl],
            ),
            1,
            0,
            1,
            2,
        )
        parties_grid.addWidget(
            make_field_block(self.tr("Codice IATA"), self.agency_iata_edit),
            1,
            2,
        )
        parties_grid.setColumnStretch(0, 3)
        parties_grid.setColumnStretch(1, 2)
        parties_grid.setColumnStretch(2, 1)
        body.addLayout(parties_grid)

        self.party_search_status_lbl = QLabel()
        self.party_search_status_lbl.setWordWrap(True)
        self.party_search_status_lbl.setVisible(False)
        body.addWidget(self.party_search_status_lbl)

        self._update_party_link_badges()
        parent_layout.addWidget(card)

    def _on_booker_differs_toggled(self, checked: bool) -> None:
        """Rivela o nasconde i campi dell'ospite principale separato e aggiorna validazione e riepilogo (`_on_booker_differs_toggled`).

        Args:
            checked (bool): `True` quando l'ospite effettivo differisce dal prenotante.
        """
        self.main_guest_row_widget.setVisible(bool(checked))
        if checked and not self.main_guest_first_name_edit.text().strip():
            self.main_guest_first_name_edit.setFocus()
        self._on_party_or_billing_changed()

    def _update_party_link_badges(self) -> None:
        """Aggiorna i badge grafici di collegamento diretto ID PMS per Azienda, Agenzia e Ospite (`_update_party_link_badges`)."""
        if hasattr(self, "company_id_badge_lbl"):
            linked = bool(self._selected_company_id)
            self.company_id_badge_lbl.setVisible(linked)
            self.company_id_badge_lbl.setText(self.tr("PMS OK"))
            self.company_id_badge_lbl.setToolTip(f"ID Azienda TeamSystem: {self._selected_company_id}")
        if hasattr(self, "agency_id_badge_lbl"):
            linked_a = bool(self._selected_agency_id)
            self.agency_id_badge_lbl.setVisible(linked_a)
            self.agency_id_badge_lbl.setText(self.tr("PMS OK"))
            self.agency_id_badge_lbl.setToolTip(f"ID Agenzia TeamSystem: {self._selected_agency_id}")
        if hasattr(self, "main_guest_id_badge_lbl"):
            linked_g = bool(self._selected_main_guest_id)
            self.main_guest_id_badge_lbl.setVisible(linked_g)
            self.main_guest_id_badge_lbl.setText(self.tr("PMS OK"))
            self.main_guest_id_badge_lbl.setToolTip(f"ID Ospite TeamSystem: {self._selected_main_guest_id}")

    # ------------------------------------------------------------------
    # Left Column — Card 2: Dati di Fatturazione (direttamente in preview!)
    # ------------------------------------------------------------------

    def _build_billing_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Dati di Fatturazione sempre visibile direttamente nella schermata principale (`_build_billing_card`).

        I campi fiscali principali (Intestatario, Ragione Sociale, P.IVA, CF, SDI, PEC, Indirizzo,
        Acconti) sono immediatamente accessibili senza menu nascosti; le opzioni rare PA e regime
        speciale (Split Payment, Ditta individuale, CIG/CUP/Ordine/ID Doc) usano divulgazione
        progressiva inline.

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna operativa sinistra.
        """
        init_billing = getattr(self.request, "billing_info", None)
        has_init_billing = bool(
            init_billing is not None
            and (getattr(init_billing, "name", "") or getattr(init_billing, "has_any_fiscal_data", False))
        )

        self.billing_status_pill = QLabel()
        self.clear_billing_btn = _configure_non_default_button(QPushButton(self.tr("Pulisci")))
        self.clear_billing_btn.setObjectName("ghostAction")
        self.clear_billing_btn.setToolTip(self.tr("Svuota tutti i campi di fatturazione e disattiva l'invio fiscale"))
        self.clear_billing_btn.clicked.connect(self._clear_billing_fields)

        card, body = make_section_card(
            self.tr("Dati di Fatturazione"),
            accent_color="#1D4ED8",
            subtitle=self.tr(
                "Salva solo l'anagrafica fiscale cliente su TeamSystem — nessun documento fiscale "
                "viene emesso in autonomia (solo Caparre Confirmatorie non fiscali)."
            ),
            badge_widget=self.billing_status_pill,
            header_actions=[self.clear_billing_btn],
        )
        self.billing_card = card

        # Controllo esplicito di attivazione invio fatturazione
        act_row = QHBoxLayout()
        act_row.setContentsMargins(0, 0, 0, 0)
        act_row.setSpacing(10)

        self.enable_billing_cb = QCheckBox(
            self.tr("Invia / Aggiorna Dati di Fatturazione sul PMS")
        )
        self.enable_billing_cb.setChecked(has_init_billing)
        self.enable_billing_cb.setStyleSheet("font-weight: 700; color: #1E40AF;")
        self.enable_billing_cb.toggled.connect(self._on_billing_toggled)
        act_row.addWidget(self.enable_billing_cb)
        act_row.addStretch()
        body.addLayout(act_row)

        # Contenitore campi sempre visibile direttamente nella preview
        self.billing_fields_container = QWidget()
        self.billing_fields_container.setObjectName("pmsTransparentBox")
        bf_vbox = QVBoxLayout(self.billing_fields_container)
        bf_vbox.setContentsMargins(0, 0, 0, 0)
        bf_vbox.setSpacing(8)

        # Riga 0: Intestatario + Tipo documento acconti
        row0 = QGridLayout()
        row0.setContentsMargins(0, 0, 0, 0)
        row0.setHorizontalSpacing(10)

        self.billing_target_combo = QComboBox()
        install_wheel_guard(self.billing_target_combo, self._wheel_guard)
        self.billing_target_combo.addItem(self.tr("Azienda / Società"), "COMPANY")
        self.billing_target_combo.addItem(self.tr("Agenzia / Tour Operator"), "AGENCY")
        self.billing_target_combo.addItem(self.tr("Persona Fisica (Prenotante)"), "PERSON")
        if init_billing is not None:
            idx_bt = self.billing_target_combo.findData(str(init_billing.target or "COMPANY").upper())
            if idx_bt >= 0:
                self.billing_target_combo.setCurrentIndex(idx_bt)
        self.billing_target_combo.currentIndexChanged.connect(self._on_billing_target_changed)

        self.fiscal_advances_combo = QComboBox()
        install_wheel_guard(self.fiscal_advances_combo, self._wheel_guard)
        self.fiscal_advances_combo.addItem(
            self.tr("Solo Caparra Confirmatoria (Non Fiscale)"),
            "NON_FISCAL",
        )
        self.fiscal_advances_combo.setCurrentIndex(0)
        self.fiscal_advances_combo.setEnabled(False)
        self.fiscal_advances_combo.setToolTip(
            self.tr(
                "Tutela fiscale attiva: inserire i dati di fatturazione aggiorna solo l'anagrafica "
                "sul PMS. Non vengono mai emesse fatture o ricevute fiscali in autonomia."
            )
        )
        self.fiscal_advances_combo.currentIndexChanged.connect(lambda _i: self._on_party_or_billing_changed())

        row0.addWidget(make_field_block(self.tr("Intestatario Fattura"), self.billing_target_combo), 0, 0)
        row0.addWidget(make_field_block(self.tr("Regime Acconti / Caparre"), self.fiscal_advances_combo), 0, 1)
        row0.setColumnStretch(0, 1)
        row0.setColumnStretch(1, 1)
        bf_vbox.addLayout(row0)

        # Griglia 12 colonne perfettamente allineata per tutti i dati fiscali
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)

        self.billing_name_edit = QLineEdit(str(getattr(init_billing, "name", "") or ""))
        self.billing_name_edit.setPlaceholderText(self.tr("Ragione sociale o nominativo"))

        self.billing_vat_edit = QLineEdit(str(getattr(init_billing, "vat_number", "") or ""))
        self.billing_vat_edit.setPlaceholderText(self.tr("Es. IT01234567890"))

        self.billing_cf_edit = QLineEdit(str(getattr(init_billing, "fiscal_code", "") or ""))
        self.billing_cf_edit.setPlaceholderText(self.tr("11 o 16 caratteri"))

        grid.addWidget(make_field_block(self.tr("Ragione Sociale / Intestatario"), self.billing_name_edit), 0, 0, 1, 6)
        grid.addWidget(make_field_block(self.tr("Partita IVA"), self.billing_vat_edit), 0, 6, 1, 3)
        grid.addWidget(make_field_block(self.tr("Codice Fiscale"), self.billing_cf_edit), 0, 9, 1, 3)

        self.billing_sdi_edit = QLineEdit(str(getattr(init_billing, "sdi_code", "") or ""))
        self.billing_sdi_edit.setPlaceholderText(self.tr("6-7 car."))
        self.billing_sdi_edit.setMaxLength(7)

        self.billing_pec_edit = QLineEdit(str(getattr(init_billing, "pec_email", "") or ""))
        self.billing_pec_edit.setPlaceholderText(self.tr("azienda@pec.it"))

        self.billing_email_edit = QLineEdit(str(getattr(init_billing, "email", "") or ""))
        self.billing_email_edit.setPlaceholderText(self.tr("fatture@azienda.it"))

        self.billing_phone_edit = QLineEdit(str(getattr(init_billing, "phone", "") or ""))
        self.billing_phone_edit.setPlaceholderText(self.tr("+39 ..."))

        grid.addWidget(make_field_block(self.tr("Codice SDI"), self.billing_sdi_edit), 1, 0, 1, 3)
        grid.addWidget(make_field_block(self.tr("PEC Fatturazione"), self.billing_pec_edit), 1, 3, 1, 3)
        grid.addWidget(make_field_block(self.tr("Email Fatturazione"), self.billing_email_edit), 1, 6, 1, 3)
        grid.addWidget(make_field_block(self.tr("Telefono"), self.billing_phone_edit), 1, 9, 1, 3)

        self.billing_address_edit = QLineEdit(str(getattr(init_billing, "address", "") or ""))
        self.billing_address_edit.setPlaceholderText(self.tr("Via / Piazza e numero civico"))

        self.billing_postal_edit = QLineEdit(str(getattr(init_billing, "postal_code", "") or ""))
        self.billing_postal_edit.setPlaceholderText("20121")

        self.billing_city_edit = QLineEdit(str(getattr(init_billing, "city", "") or ""))
        self.billing_city_edit.setPlaceholderText(self.tr("Comune / Città"))

        self.billing_province_edit = QLineEdit(str(getattr(init_billing, "province", "") or ""))
        self.billing_province_edit.setPlaceholderText("MI")
        self.billing_province_edit.setMaxLength(2)

        self.billing_country_edit = QLineEdit(str(getattr(init_billing, "country_iso", "") or "IT"))
        self.billing_country_edit.setPlaceholderText("IT")
        self.billing_country_edit.setMaxLength(2)

        grid.addWidget(make_field_block(self.tr("Indirizzo"), self.billing_address_edit), 2, 0, 1, 5)
        grid.addWidget(make_field_block(self.tr("CAP"), self.billing_postal_edit), 2, 5, 1, 2)
        grid.addWidget(make_field_block(self.tr("Comune / Città"), self.billing_city_edit), 2, 7, 1, 3)
        grid.addWidget(make_field_block(self.tr("Prov."), self.billing_province_edit), 2, 10, 1, 1)
        grid.addWidget(make_field_block(self.tr("Stato"), self.billing_country_edit), 2, 11, 1, 1)

        for col_i in range(12):
            grid.setColumnStretch(col_i, 1)
        bf_vbox.addLayout(grid)

        self.billing_validation_lbl = QLabel()
        self.billing_validation_lbl.setWordWrap(True)
        self.billing_validation_lbl.setStyleSheet("color: #991B1B; font-size: 12px; font-weight: 600;")
        self.billing_validation_lbl.setVisible(False)
        bf_vbox.addWidget(self.billing_validation_lbl)

        # Auto-attivazione su digitazione manuale + aggiornamento live preview/validazione
        for ed in (
            self.billing_name_edit,
            self.billing_vat_edit,
            self.billing_cf_edit,
            self.billing_sdi_edit,
            self.billing_pec_edit,
            self.billing_email_edit,
            self.billing_phone_edit,
            self.billing_address_edit,
            self.billing_postal_edit,
            self.billing_city_edit,
            self.billing_province_edit,
        ):
            ed.textEdited.connect(self._on_billing_user_typed)
            ed.textChanged.connect(lambda _t: self._on_party_or_billing_changed())
        self.billing_country_edit.textChanged.connect(lambda _t: self._on_party_or_billing_changed())

        # Divulgazione progressiva: Regime speciale & Pubblica Amministrazione (Split Payment, Ditta ind., CIG/CUP)
        has_init_pa = bool(
            any(
                str(getattr(self.request, k, None) or "").strip()
                for k in ("pa_cig", "pa_cup", "pa_order", "pa_id_documento")
            )
        )
        has_init_extras = bool(
            has_init_pa
            or bool(getattr(init_billing, "split_payment", False))
            or bool(getattr(init_billing, "physical_person", False))
        )

        self.fiscal_extras_toggle_btn = _configure_non_default_button(QPushButton())
        self.fiscal_extras_toggle_btn.setObjectName("disclosureToggle")
        self.fiscal_extras_toggle_btn.setCheckable(True)
        self.fiscal_extras_toggle_btn.setChecked(has_init_extras)
        self.fiscal_extras_toggle_btn.toggled.connect(self._on_toggle_fiscal_extras)
        bf_vbox.addWidget(self.fiscal_extras_toggle_btn)

        self.fiscal_extras_container = QFrame()
        self.fiscal_extras_container.setObjectName("pmsSubCard")
        fe_vbox = QVBoxLayout(self.fiscal_extras_container)
        fe_vbox.setContentsMargins(12, 10, 12, 10)
        fe_vbox.setSpacing(8)

        flags_row = QHBoxLayout()
        flags_row.setSpacing(16)
        self.billing_split_payment_cb = QCheckBox(self.tr("Split Payment (PA)"))
        self.billing_split_payment_cb.setChecked(bool(getattr(init_billing, "split_payment", False)))
        self.billing_split_payment_cb.toggled.connect(self._on_billing_flag_toggled)

        self.billing_physical_person_cb = QCheckBox(self.tr("Ditta individuale / Persona fisica con P.IVA"))
        self.billing_physical_person_cb.setChecked(bool(getattr(init_billing, "physical_person", False)))
        self.billing_physical_person_cb.toggled.connect(self._on_billing_flag_toggled)

        flags_row.addWidget(self.billing_split_payment_cb)
        flags_row.addWidget(self.billing_physical_person_cb)
        flags_row.addStretch()
        fe_vbox.addLayout(flags_row)

        self.pa_fields_cb = QCheckBox(
            self.tr("Includi Codici Pubblica Amministrazione (CIG, CUP, N. Ordine, ID Documento)")
        )
        self.pa_fields_cb.setChecked(has_init_pa)
        self.pa_fields_cb.setStyleSheet("font-weight: 600; color: #334155;")
        self.pa_fields_cb.toggled.connect(self._on_pa_fields_toggled)
        fe_vbox.addWidget(self.pa_fields_cb)

        self.pa_fields_container = QWidget()
        self.pa_fields_container.setObjectName("pmsTransparentBox")
        pa_grid = QGridLayout(self.pa_fields_container)
        pa_grid.setContentsMargins(0, 2, 0, 0)
        pa_grid.setHorizontalSpacing(10)

        self.pa_cig_edit = QLineEdit(str(getattr(self.request, "pa_cig", None) or ""))
        self.pa_cig_edit.setPlaceholderText("CIG")
        self.pa_cup_edit = QLineEdit(str(getattr(self.request, "pa_cup", None) or ""))
        self.pa_cup_edit.setPlaceholderText("CUP")
        self.pa_order_edit = QLineEdit(str(getattr(self.request, "pa_order", None) or ""))
        self.pa_order_edit.setPlaceholderText(self.tr("N. Ordine"))
        self.pa_id_doc_edit = QLineEdit(str(getattr(self.request, "pa_id_documento", None) or ""))
        self.pa_id_doc_edit.setPlaceholderText(self.tr("ID Documento"))

        for col_idx, (lbl_txt, ed) in enumerate(
            (
                ("CIG", self.pa_cig_edit),
                ("CUP", self.pa_cup_edit),
                (self.tr("N. Ordine PA"), self.pa_order_edit),
                (self.tr("ID Documento PA"), self.pa_id_doc_edit),
            )
        ):
            ed.textChanged.connect(lambda _t: self._on_party_or_billing_changed())
            pa_grid.addWidget(make_field_block(lbl_txt, ed), 0, col_idx)
            pa_grid.setColumnStretch(col_idx, 1)

        self.pa_fields_container.setVisible(has_init_pa)
        fe_vbox.addWidget(self.pa_fields_container)

        self.fiscal_extras_container.setVisible(has_init_extras)
        bf_vbox.addWidget(self.fiscal_extras_container)

        body.addWidget(self.billing_fields_container)
        self._update_billing_status_ui()
        self._update_fiscal_extras_toggle_text()
        parent_layout.addWidget(card)

    def _on_billing_user_typed(self, text: str) -> None:
        """Attiva automaticamente la fatturazione non appena l'operatore digita in un campo fiscale (`_on_billing_user_typed`).

        Args:
            text (str): Testo digitato dall'operatore.
        """
        if text.strip() and hasattr(self, "enable_billing_cb") and not self.enable_billing_cb.isChecked():
            self.enable_billing_cb.setChecked(True)

    def _on_billing_flag_toggled(self, checked: bool) -> None:
        """Gestisce le spunte Split Payment / Ditta individuale attivando la fatturazione se selezionate (`_on_billing_flag_toggled`).

        Args:
            checked (bool): Stato della spunta.
        """
        if checked and hasattr(self, "enable_billing_cb") and not self.enable_billing_cb.isChecked():
            self.enable_billing_cb.setChecked(True)
        self._update_fiscal_extras_toggle_text()
        self._on_party_or_billing_changed()

    def _on_pa_fields_toggled(self, checked: bool) -> None:
        """Mostra o nasconde la griglia codici PA (CIG, CUP, Ordine, ID Documento) (`_on_pa_fields_toggled`).

        Args:
            checked (bool): `True` per mostrare i campi PA.
        """
        if hasattr(self, "pa_fields_container"):
            self.pa_fields_container.setVisible(bool(checked))
        if checked and hasattr(self, "fiscal_extras_toggle_btn") and not self.fiscal_extras_toggle_btn.isChecked():
            self.fiscal_extras_toggle_btn.setChecked(True)
        self._update_fiscal_extras_toggle_text()
        self._on_party_or_billing_changed()

    def _on_toggle_fiscal_extras(self, checked: bool) -> None:
        """Mostra o nasconde la sezione progressiva delle opzioni fiscali PA e regime speciale (`_on_toggle_fiscal_extras`).

        Args:
            checked (bool): `True` per espandere il riquadro.
        """
        if hasattr(self, "fiscal_extras_container"):
            self.fiscal_extras_container.setVisible(bool(checked))
        self._update_fiscal_extras_toggle_text()

    def _update_fiscal_extras_toggle_text(self) -> None:
        """Aggiorna il titolo del pulsante di divulgazione progressiva per opzioni PA e regime speciale (`_update_fiscal_extras_toggle_text`)."""
        btn = getattr(self, "fiscal_extras_toggle_btn", None)
        if btn is None:
            return
        arrow = "▾" if btn.isChecked() else "▸"
        active_tags: list[str] = []
        if hasattr(self, "billing_split_payment_cb") and self.billing_split_payment_cb.isChecked():
            active_tags.append("Split Payment")
        if hasattr(self, "billing_physical_person_cb") and self.billing_physical_person_cb.isChecked():
            active_tags.append(self.tr("Ditta ind."))
        if hasattr(self, "pa_fields_cb") and self.pa_fields_cb.isChecked():
            active_tags.append("Codici PA")
        suffix = f" ({', '.join(active_tags)})" if active_tags else f" ({self.tr('opzionali')})"
        btn.setText(
            f"{arrow} {self.tr('Opzioni fiscali PA e regime speciale — Split Payment, Ditta individuale, CIG / CUP')}{suffix}"
        )

    def _on_billing_target_changed(self, _index: int) -> None:
        """Precompila l'intestatario fattura quando l'operatore cambia il soggetto di fatturazione (`_on_billing_target_changed`).

        Args:
            _index (int): Indice selezionato nella `QComboBox`.
        """
        if hasattr(self, "enable_billing_cb") and self.enable_billing_cb.isChecked():
            if not self.billing_name_edit.text().strip():
                self._prefill_billing_name_from_target()
        self._on_party_or_billing_changed()

    def _prefill_billing_name_from_target(self) -> None:
        """Compila la ragione sociale di fatturazione dal soggetto selezionato se il campo è vuoto (`_prefill_billing_name_from_target`)."""
        tgt = str(self.billing_target_combo.currentData() or "COMPANY")
        if tgt == "COMPANY" and self.company_name_edit.text().strip():
            self.billing_name_edit.setText(self.company_name_edit.text().strip())
        elif tgt == "AGENCY" and self.agency_name_edit.text().strip():
            self.billing_name_edit.setText(self.agency_name_edit.text().strip())
        elif tgt == "PERSON":
            self.billing_name_edit.setText(self.request.pms_customer_full_name)

    def _on_billing_toggled(self, checked: bool) -> None:
        """Aggiorna pillola di stato e precompilazione ragione sociale al cambio della spunta fatturazione (`_on_billing_toggled`).

        Args:
            checked (bool): `True` se l'invio dati di fatturazione è attivo.
        """
        if checked and not self.billing_name_edit.text().strip():
            self._prefill_billing_name_from_target()
        self._update_billing_status_ui()
        self._on_party_or_billing_changed()

    def _update_billing_status_ui(self) -> None:
        """Sincronizza la pillola di stato della card Dati di Fatturazione (`_update_billing_status_ui`)."""
        pill = getattr(self, "billing_status_pill", None)
        if pill is None or not hasattr(self, "enable_billing_cb"):
            return
        if self.enable_billing_cb.isChecked():
            pill.setText(self.tr("Fatturazione attiva"))
            apply_status_pill_style(pill, "info", compact=True)
        else:
            pill.setText(self.tr("Opzionale"))
            apply_status_pill_style(pill, "neutral", compact=True)

    def _clear_billing_fields(self) -> None:
        """Svuota tutti i campi di fatturazione e disattiva l'invio fiscale (`_clear_billing_fields`)."""
        for ed in (
            self.billing_name_edit,
            self.billing_vat_edit,
            self.billing_cf_edit,
            self.billing_sdi_edit,
            self.billing_pec_edit,
            self.billing_email_edit,
            self.billing_phone_edit,
            self.billing_address_edit,
            self.billing_postal_edit,
            self.billing_city_edit,
            self.billing_province_edit,
            self.pa_cig_edit,
            self.pa_cup_edit,
            self.pa_order_edit,
            self.pa_id_doc_edit,
        ):
            ed.clear()
        self.billing_country_edit.setText("IT")
        self.billing_split_payment_cb.setChecked(False)
        self.billing_physical_person_cb.setChecked(False)
        self.pa_fields_cb.setChecked(False)
        self.fiscal_advances_combo.setCurrentIndex(0)
        self.enable_billing_cb.setChecked(False)
        self._update_billing_status_ui()
        self._update_fiscal_extras_toggle_text()
        self._on_party_or_billing_changed()

    # ------------------------------------------------------------------
    # Left Column — Card 3: Alloggi / Camere & Note Alloggi
    # ------------------------------------------------------------------

    @staticmethod
    def _build_pms_code_combo(initial_code: str = "") -> QComboBox:
        """Crea il selettore di mappatura tipologia camera PMS per una singola riga camera (`_build_pms_code_combo`).

        Args:
            initial_code (str): Codice tipologia PMS preimpostato dal catalogo (o vuoto per automatico).

        Returns:
            QComboBox: Combobox editabile con l'elenco delle tipologie PMS note.
        """
        combo = QComboBox()
        combo.setEditable(True)
        combo.setMinimumWidth(170)
        combo.addItem("Auto", "")
        profile = get_property_profile()
        known_codes: set[str] = set()
        for code, label in getattr(profile, "pms_room_code_labels", ()) or ():
            c_up = str(code).strip().upper()
            if c_up and c_up not in known_codes:
                known_codes.add(c_up)
                combo.addItem(f"{c_up} — {label}", c_up)
        clean_init = str(initial_code or "").strip().upper()
        if clean_init:
            idx = combo.findData(clean_init)
            if idx < 0:
                combo.addItem(clean_init, clean_init)
                idx = combo.findData(clean_init)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        else:
            combo.setCurrentIndex(0)
        return combo

    @staticmethod
    def _extract_pms_code_from_combo(combo: QComboBox) -> str:
        """Estrae il codice PMS normalizzato dal combobox di mappatura camera (`_extract_pms_code_from_combo`).

        Args:
            combo (QComboBox): Selettore tipologia PMS della riga camera.

        Returns:
            str: Codice tipologia PMS maiuscolo oppure stringa vuota per modalità automatica.
        """
        cur_txt = (combo.currentText() or "").strip()
        idx_match = combo.findText(cur_txt)
        if idx_match >= 0:
            return str(combo.itemData(idx_match) or "").strip().upper()
        if not cur_txt or cur_txt.lower().startswith("auto"):
            return ""
        return cur_txt.split("—", 1)[0].split(" ", 1)[0].strip().upper()

    def _build_rooms_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Alloggi/Camere con mappatura Tipologia PMS, tariffe giornaliere e note camera (`_build_rooms_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna operativa sinistra.
        """
        self._room_note_edits = []
        self._room_pms_code_combos = []

        has_rooms = bool(self.request.rooms)
        has_initial_rn = any(
            bool(r.stay_note.strip() or r.cleaning_note.strip() or r.meal_note.strip())
            for r in self.request.rooms
        )
        expand_notes_initially = bool(has_initial_rn)

        self.room_notes_toggle_btn = _configure_non_default_button(QPushButton())
        self.room_notes_toggle_btn.setObjectName("disclosureToggle")
        self.room_notes_toggle_btn.setCheckable(True)
        self.room_notes_toggle_btn.setChecked(expand_notes_initially)
        self.room_notes_toggle_btn.toggled.connect(self._on_toggle_room_notes)

        self.room_notes_container = QWidget()
        self.room_notes_container.setObjectName("pmsTransparentBox")

        if not has_rooms:
            self.room_notes_toggle_btn.setVisible(False)
            self.room_notes_container.setVisible(False)
            return

        total_units = sum(max(1, r.quantity) for r in self.request.rooms)
        rooms_badge = QLabel(
            self.tr("{n} camera").format(n=total_units)
            if total_units == 1
            else self.tr("{n} camere").format(n=total_units)
        )
        apply_status_pill_style(rooms_badge, "info", compact=True)

        card, body = make_section_card(
            self.tr("Alloggi e Mappatura Tipologia PMS"),
            accent_color="#0284C7",
            subtitle=self.tr("Verifica la tipologia camera TeamSystem e compila eventuali note operative per reparto."),
            badge_widget=rooms_badge,
        )

        # Sub-card pulita per ogni riga camera con Tipologia PMS inline
        for idx, r in enumerate(self.request.rooms, start=1):
            rcard = QFrame()
            rcard.setObjectName("pmsSubCard")
            rv = QVBoxLayout(rcard)
            rv.setContentsMargins(12, 10, 12, 10)
            rv.setSpacing(6)

            top_row = QHBoxLayout()
            top_row.setSpacing(10)

            qty_txt = f"{r.quantity}x " if r.quantity > 1 else ""
            pax_parts = [f"{r.adults} Ad."]
            if r.children > 0:
                pax_parts.append(f"{r.children} Bamb.")
            if r.infants > 0:
                pax_parts.append(f"{r.infants} Inf.")

            title_col = QVBoxLayout()
            title_col.setContentsMargins(0, 0, 0, 0)
            title_col.setSpacing(2)

            r_title = QLabel(
                f"<b>{self.tr('Camera')} {idx}:</b> {qty_txt}{html.escape(r.room_name)}"
            )
            r_title.setTextFormat(Qt.TextFormat.RichText)
            r_title.setStyleSheet("color: #0F172A; font-size: 13px;")

            r_sub = QLabel(
                f"{r.rate_plan_name}  ·  {r.board_basis_name}  ·  {', '.join(pax_parts)}  ·  "
                f"{r.check_in.strftime('%d/%m/%Y')} → {r.check_out.strftime('%d/%m/%Y')}"
            )
            r_sub.setWordWrap(True)
            r_sub.setStyleSheet("color: #475569; font-size: 12px;")

            title_col.addWidget(r_title)
            title_col.addWidget(r_sub)
            top_row.addLayout(title_col, 1)

            price_lbl = QLabel(f"€ {r.agreed_total_price:.2f}")
            price_lbl.setStyleSheet("color: #0F2942; font-size: 14px; font-weight: 700;")
            top_row.addWidget(price_lbl, 0, Qt.AlignmentFlag.AlignTop)
            rv.addLayout(top_row)

            # Riga mappatura PMS inline
            map_row = QHBoxLayout()
            map_row.setSpacing(8)
            pms_lbl = QLabel(self.tr("Tipologia PMS:"))
            pms_lbl.setStyleSheet("color: #334155; font-size: 12px; font-weight: 600;")
            pms_combo = self._build_pms_code_combo(str(getattr(r, "pms_room_code", "") or ""))
            install_wheel_guard(pms_combo, self._wheel_guard)
            pms_combo.setAccessibleName(self.tr("Tipologia PMS Camera {idx}").format(idx=idx))
            pms_combo.setToolTip(
                self.tr(
                    "Tipologia camera su TeamSystem PMS per '{room}'. Lascia 'Auto' per riconoscimento automatico."
                ).format(room=r.room_name)
            )
            pms_lbl.setBuddy(pms_combo)
            pms_combo.currentTextChanged.connect(lambda _t: self._refresh_live_summary())
            self._room_pms_code_combos.append(pms_combo)

            map_row.addWidget(pms_lbl)
            map_row.addWidget(pms_combo, 1)
            rv.addLayout(map_row)

            # Dettaglio tariffe per notte (solo se variabili)
            if getattr(r, "has_variable_daily_prices", False):
                eff_daily = compute_manual_daily_prices_payload(
                    r.check_in,
                    r.check_out,
                    r.per_unit_agreed_price,
                    daily_prices=r.daily_prices,
                )
                chips = [
                    f"{d['day'][8:10]}/{d['day'][5:7]}: € {int(d['price']) / 100.0:.2f}"
                    for d in eff_daily
                    if len(str(d.get("day") or "")) >= 10
                ]
                if chips:
                    daily_lbl = QLabel(
                        f"<b>{self.tr('Tariffe per notte (PMS)')}:</b> {'  ·  '.join(chips)}"
                    )
                    daily_lbl.setTextFormat(Qt.TextFormat.RichText)
                    daily_lbl.setWordWrap(True)
                    daily_lbl.setStyleSheet(
                        "background-color: #EFF6FF; color: #1E40AF; border: 1px solid #BFDBFE; "
                        "border-radius: 6px; padding: 5px 9px; font-size: 11.5px;"
                    )
                    rv.addWidget(daily_lbl)

            body.addWidget(rcard)

        # Divulgazione progressiva Note per Camera (Soggiorno / Pulizia / Pasti)
        body.addWidget(self.room_notes_toggle_btn)

        rn_vbox = QVBoxLayout(self.room_notes_container)
        rn_vbox.setContentsMargins(0, 2, 0, 0)
        rn_vbox.setSpacing(8)

        for idx, r in enumerate(self.request.rooms, start=1):
            note_card = QFrame()
            note_card.setObjectName("pmsSubCard")
            nc_lay = QVBoxLayout(note_card)
            nc_lay.setContentsMargins(12, 9, 12, 9)
            nc_lay.setSpacing(6)

            qty_txt = f"{r.quantity}x " if r.quantity > 1 else ""
            nc_hdr = QLabel(f"<b>{self.tr('Camera')} {idx}</b> — {qty_txt}{html.escape(r.room_name)}")
            nc_hdr.setTextFormat(Qt.TextFormat.RichText)
            nc_hdr.setStyleSheet("color: #0F172A; font-size: 12px;")
            nc_lay.addWidget(nc_hdr)

            n_grid = QGridLayout()
            n_grid.setContentsMargins(0, 0, 0, 0)
            n_grid.setHorizontalSpacing(10)

            s_edit = QLineEdit(r.stay_note)
            s_edit.setPlaceholderText(self.tr("Es. matrimoniale, culla, piano alto"))
            s_edit.setToolTip(
                self.tr("Nota Soggiorno (CHECKIN) applicata alle {qty} camere di questa riga").format(
                    qty=max(1, r.quantity)
                )
            )
            c_edit = QLineEdit(r.cleaning_note)
            c_edit.setPlaceholderText(self.tr("Es. 2 kit cortesia, cuscini extra"))
            c_edit.setToolTip(
                self.tr("Nota Pulizia (HOUSEKEEPING) applicata alle {qty} camere di questa riga").format(
                    qty=max(1, r.quantity)
                )
            )
            m_edit = QLineEdit(r.meal_note)
            m_edit.setPlaceholderText(self.tr("Es. celiachia, colazione anticipata"))
            m_edit.setToolTip(
                self.tr("Nota Pasti (RESTAURANT) applicata alle {qty} camere di questa riga").format(
                    qty=max(1, r.quantity)
                )
            )
            for col_i, (lbl_txt, ed) in enumerate(
                (
                    (self.tr("Nota Soggiorno (CHECKIN)"), s_edit),
                    (self.tr("Nota Pulizia (HOUSEKEEPING)"), c_edit),
                    (self.tr("Nota Pasti (RESTAURANT)"), m_edit),
                )
            ):
                ed.textChanged.connect(lambda _t: self._on_room_notes_edited())
                n_grid.addWidget(make_field_block(lbl_txt, ed), 0, col_i)
                n_grid.setColumnStretch(col_i, 1)

            nc_lay.addLayout(n_grid)
            rn_vbox.addWidget(note_card)
            self._room_note_edits.append({"stay": s_edit, "cleaning": c_edit, "meal": m_edit})

        self.room_notes_container.setVisible(expand_notes_initially)
        self._update_room_notes_toggle_text()
        body.addWidget(self.room_notes_container)
        parent_layout.addWidget(card)

    def _on_toggle_room_notes(self, checked: bool) -> None:
        """Mostra o nasconde le note operative per singola camera (`_on_toggle_room_notes`).

        Args:
            checked (bool): `True` per espandere il pannello note alloggi.
        """
        if hasattr(self, "room_notes_container"):
            self.room_notes_container.setVisible(bool(checked))
        self._update_room_notes_toggle_text()

    def _on_room_notes_edited(self) -> None:
        """Aggiorna etichetta toggle note camere e stima fasi al variare delle note alloggi (`_on_room_notes_edited`)."""
        self._update_room_notes_toggle_text()
        self._update_estimated_steps()

    def _has_active_room_notes(self) -> bool:
        """Indica se almeno una camera ha note operative compilate (`_has_active_room_notes`).

        Returns:
            bool: `True` se presente almeno una nota Soggiorno, Pulizia o Pasti.
        """
        if getattr(self, "_room_note_edits", None):
            return any(
                bool(ed["stay"].text().strip() or ed["cleaning"].text().strip() or ed["meal"].text().strip())
                for ed in self._room_note_edits
            )
        return any(
            bool(r.stay_note.strip() or r.cleaning_note.strip() or r.meal_note.strip())
            for r in self.request.rooms
        )

    def _update_room_notes_toggle_text(self) -> None:
        """Aggiorna il testo del pulsante collassabile per le note camera (`_update_room_notes_toggle_text`)."""
        if not hasattr(self, "room_notes_toggle_btn"):
            return
        arrow = "▾" if self.room_notes_toggle_btn.isChecked() else "▸"
        status = f" ({self.tr('compilate')})" if self._has_active_room_notes() else f" ({self.tr('opzionali')})"
        self.room_notes_toggle_btn.setText(
            f"{arrow} {self.tr('Note Operative per Camera — Soggiorno, Pulizia, Pasti')}{status}"
        )

    # ------------------------------------------------------------------
    # Left Column — Card 4: Sale Meeting PMS (solo se presenti)
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_hhmm_to_qtime(raw_hhmm: str, fallback: str = "09:00") -> QTime:
        """Converte una stringa `HH:MM` in `QTime` valido per i selettori orari sale meeting (`_parse_hhmm_to_qtime`).

        Args:
            raw_hhmm (str): Orario sorgente in formato `HH:MM`.
            fallback (str): Orario di ripiego in caso di formato non valido.

        Returns:
            QTime: Istanza `QTime` valida.
        """
        for candidate in (str(raw_hhmm or "").strip(), fallback):
            parts = candidate.split(":")
            if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                hh, mm = int(parts[0]), int(parts[1])
                if 0 <= hh <= 23 and 0 <= mm <= 59:
                    return QTime(hh, mm)
        return QTime(9, 0)

    def _build_meetings_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Sale Meeting PMS (Risorse Orarie) con verifica disponibilità e opzioni collegamento (`_build_meetings_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna operativa sinistra.
        """
        self._meeting_row_widgets = []
        meetings = list(getattr(self.request, "meetings", ()) or ())
        if not meetings:
            return

        self.refresh_time_resources_btn = _configure_non_default_button(
            QPushButton(self.tr("↻ Aggiorna Sale PMS"))
        )
        self.refresh_time_resources_btn.setObjectName("ghostAction")
        self.refresh_time_resources_btn.setToolTip(
            self.tr("Carica in tempo reale dal PMS TeamSystem le sale meeting fisiche e gli allestimenti")
        )
        self.refresh_time_resources_btn.clicked.connect(lambda _c=False: self.refresh_pms_time_resources())

        self.check_meeting_avail_btn = _configure_non_default_button(
            QPushButton(self.tr("Verifica Disponibilità"))
        )
        self.check_meeting_avail_btn.setObjectName("secondaryAction")
        self.check_meeting_avail_btn.setToolTip(
            self.tr("Verifica su TeamSystem PMS se le sale sono libere nelle date e fasce orarie selezionate")
        )
        self.check_meeting_avail_btn.clicked.connect(lambda _c=False: self.check_meetings_availability())

        card, body = make_section_card(
            self.tr("Sale Meeting PMS (Risorse Orarie)"),
            accent_color="#7C3AED",
            subtitle=self.tr("Associa la sala fisica TeamSystem, date, fascia oraria, layout e note di servizio."),
            header_actions=[self.refresh_time_resources_btn, self.check_meeting_avail_btn],
        )
        self.meetings_group = card

        self.meetings_pms_status_lbl = QLabel(
            self.tr("Pronto per verifica disponibilità live su TeamSystem PMS.")
        )
        self.meetings_pms_status_lbl.setWordWrap(True)
        self.meetings_pms_status_lbl.setStyleSheet("color: #475569; font-size: 12px;")
        body.addWidget(self.meetings_pms_status_lbl)

        lodging_targets: list[tuple[Optional[int], str]] = [
            (None, self.tr("Nessuna camera collegata"))
        ]
        lodging_idx = 0
        for r in self.request.rooms:
            for u in range(max(1, r.quantity)):
                unit_lbl = f" #{u + 1}" if r.quantity > 1 else ""
                lodging_targets.append((lodging_idx, f"Camera {lodging_idx + 1} — {r.room_name}{unit_lbl}"))
                lodging_idx += 1

        for idx, m in enumerate(meetings, start=1):
            mcard = QFrame()
            mcard.setObjectName("pmsSubCard")
            mv = QVBoxLayout(mcard)
            mv.setContentsMargins(12, 10, 12, 10)
            mv.setSpacing(8)

            # Riga 1: Titolo sala + Sala PMS + Badge Disponibilità
            row1 = QHBoxLayout()
            row1.setSpacing(10)

            title_lbl = QLabel(
                f"<b>{self.tr('Sala')} {idx}:</b> {html.escape(m.meeting_room_name)} "
                f"<span style='color:#475569;'>(€ {m.agreed_total_price:.2f})</span>"
            )
            title_lbl.setTextFormat(Qt.TextFormat.RichText)
            title_lbl.setStyleSheet("color: #0F172A; font-size: 13px;")
            row1.addWidget(title_lbl)
            row1.addStretch()

            avail_lbl = QLabel(self.tr("Non verificata"))
            avail_lbl.setMinimumWidth(104)
            avail_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            apply_status_pill_style(avail_lbl, "neutral", compact=True)
            row1.addWidget(avail_lbl)
            mv.addLayout(row1)

            # Griglia configurazione risorsa, date, orari e layout
            cfg_grid = QGridLayout()
            cfg_grid.setContentsMargins(0, 0, 0, 0)
            cfg_grid.setHorizontalSpacing(10)
            cfg_grid.setVerticalSpacing(8)

            res_combo = QComboBox()
            install_wheel_guard(res_combo, self._wheel_guard)
            res_combo.addItem(self.tr("Auto (riconoscimento automatico)"), None)
            if m.pms_resource_id or m.pms_resource_code:
                init_label = m.pms_resource_code or m.pms_resource_id
                res_combo.addItem(
                    init_label,
                    {
                        "id": str(m.pms_resource_id or "").strip(),
                        "code": str(m.pms_resource_code or "").strip(),
                        "resource_type_id": str(m.pms_resource_type_id or "").strip(),
                    },
                )
                res_combo.setCurrentIndex(1)

            layout_combo = QComboBox()
            install_wheel_guard(layout_combo, self._wheel_guard)
            layout_combo.addItem(self.tr("Auto / Note Pulizie"), "")
            if m.pms_layout_id:
                layout_combo.addItem(m.layout_name or m.pms_layout_id, str(m.pms_layout_id).strip())
                layout_combo.setCurrentIndex(1)

            s_date_edit = QDateEdit()
            install_wheel_guard(s_date_edit, self._wheel_guard)
            s_date_edit.setCalendarPopup(True)
            s_date_edit.setDisplayFormat("dd/MM/yyyy")
            s_date_edit.setDate(QDate(m.start_date.year, m.start_date.month, m.start_date.day))

            e_date_edit = QDateEdit()
            install_wheel_guard(e_date_edit, self._wheel_guard)
            e_date_edit.setCalendarPopup(True)
            e_date_edit.setDisplayFormat("dd/MM/yyyy")
            e_date_edit.setDate(QDate(m.end_date.year, m.end_date.month, m.end_date.day))

            s_time_edit = QTimeEdit()
            install_wheel_guard(s_time_edit, self._wheel_guard)
            s_time_edit.setDisplayFormat("HH:mm")
            s_time_edit.setTime(self._parse_hhmm_to_qtime(m.start_time, "09:00"))

            e_time_edit = QTimeEdit()
            install_wheel_guard(e_time_edit, self._wheel_guard)
            e_time_edit.setDisplayFormat("HH:mm")
            e_time_edit.setTime(self._parse_hhmm_to_qtime(m.end_time, "18:00"))

            for w_dt in (s_date_edit, e_date_edit):
                w_dt.dateChanged.connect(lambda _d: self._run_live_validation())
            for w_tm in (s_time_edit, e_time_edit):
                w_tm.timeChanged.connect(lambda _t: self._run_live_validation())

            cfg_grid.addWidget(make_field_block(self.tr("Sala Fisica PMS"), res_combo), 0, 0, 1, 2)
            cfg_grid.addWidget(make_field_block(self.tr("Layout / Allestimento PMS"), layout_combo), 0, 2, 1, 2)

            cfg_grid.addWidget(make_field_block(self.tr("Dal"), s_date_edit), 1, 0)
            cfg_grid.addWidget(make_field_block(self.tr("Al"), e_date_edit), 1, 1)
            cfg_grid.addWidget(make_field_block(self.tr("Dalle"), s_time_edit), 1, 2)
            cfg_grid.addWidget(make_field_block(self.tr("Alle"), e_time_edit), 1, 3)

            master_room_combo: Optional[QComboBox] = None
            if self.request.rooms:
                master_room_combo = QComboBox()
                install_wheel_guard(master_room_combo, self._wheel_guard)
                for r_val, r_lbl in lodging_targets:
                    master_room_combo.addItem(r_lbl, r_val)
                if m.master_room_index is not None:
                    f_idx = master_room_combo.findData(int(m.master_room_index))
                    if f_idx >= 0:
                        master_room_combo.setCurrentIndex(f_idx)
                cfg_grid.addWidget(make_field_block(self.tr("Collega a Camera"), master_room_combo), 2, 0, 1, 4)

            for ci in range(4):
                cfg_grid.setColumnStretch(ci, 1)
            mv.addLayout(cfg_grid)

            # Note sala su 3 colonne ordinate
            notes_grid = QGridLayout()
            notes_grid.setContentsMargins(0, 0, 0, 0)
            notes_grid.setHorizontalSpacing(10)
            stay_ed = QLineEdit(str(m.stay_note or ""))
            stay_ed.setPlaceholderText(self.tr("Accoglienza / Soggiorno"))
            clean_ed = QLineEdit(str(m.cleaning_note or ""))
            clean_ed.setPlaceholderText(self.tr("Allestimento / Pulizia"))
            meal_ed = QLineEdit(str(m.meal_note or ""))
            meal_ed.setPlaceholderText(self.tr("Catering / Coffee Break"))
            for ci, (lbl_txt, ed) in enumerate(
                (
                    (self.tr("Nota Accoglienza (CHECKIN)"), stay_ed),
                    (self.tr("Nota Allestimento (HOUSEKEEPING)"), clean_ed),
                    (self.tr("Nota Catering (RESTAURANT)"), meal_ed),
                )
            ):
                ed.textChanged.connect(lambda _t: self._update_estimated_steps())
                notes_grid.addWidget(make_field_block(lbl_txt, ed), 0, ci)
                notes_grid.setColumnStretch(ci, 1)
            mv.addLayout(notes_grid)

            body.addWidget(mcard)
            self._meeting_row_widgets.append(
                {
                    "meeting": m,
                    "resource_combo": res_combo,
                    "avail_lbl": avail_lbl,
                    "start_date_edit": s_date_edit,
                    "end_date_edit": e_date_edit,
                    "start_time_edit": s_time_edit,
                    "end_time_edit": e_time_edit,
                    "layout_combo": layout_combo,
                    "master_room_combo": master_room_combo,
                    "stay": stay_ed,
                    "cleaning": clean_ed,
                    "meal": meal_ed,
                }
            )

        # Opzioni specifiche sale meeting (collega prenotazione esistente + overbooking)
        self.meeting_options_container = QFrame()
        self.meeting_options_container.setObjectName("pmsSubCard")
        mo_vbox = QVBoxLayout(self.meeting_options_container)
        mo_vbox.setContentsMargins(12, 10, 12, 10)
        mo_vbox.setSpacing(8)

        attach_row = QHBoxLayout()
        attach_row.setSpacing(10)
        init_attach = bool(getattr(self.request, "attach_to_existing_reservation", False))
        self.attach_existing_cb = QCheckBox(self.tr("Collega sale a prenotazione PMS esistente:"))
        self.attach_existing_cb.setChecked(init_attach)
        self.attach_existing_cb.setStyleSheet("font-weight: 600; color: #0369A1;")
        self.attach_existing_cb.setToolTip(
            self.tr("Aggiunge le sale meeting a una prenotazione già esistente su TeamSystem invece di crearne una nuova.")
        )
        self.attach_pms_code_edit = QLineEdit(str(self.request.existing_pms_code or "") if init_attach else "")
        self.attach_pms_code_edit.setPlaceholderText(self.tr("Codice PMS (es. 2026/123)"))
        self.attach_pms_code_edit.setMaximumWidth(200)
        self.attach_pms_code_edit.setEnabled(init_attach)
        self.attach_pms_code_edit.textChanged.connect(lambda _t: self._run_live_validation())
        self.attach_existing_cb.toggled.connect(self._on_attach_existing_toggled)

        conv_cb_existing = getattr(self, "convert_option_cb", None)
        if conv_cb_existing is not None and conv_cb_existing.isChecked():
            self.attach_existing_cb.setChecked(False)
            self.attach_existing_cb.setEnabled(False)
            self.attach_pms_code_edit.setEnabled(False)

        attach_row.addWidget(self.attach_existing_cb)
        attach_row.addWidget(self.attach_pms_code_edit)
        attach_row.addStretch()
        mo_vbox.addLayout(attach_row)

        self.allow_meeting_overbooking_cb = QCheckBox(
            self.tr("Consenti overbooking sale meeting (forza sovrapposizione oraria)")
        )
        self.allow_meeting_overbooking_cb.setChecked(
            bool(getattr(self.request, "allow_meeting_overbooking", False))
        )
        self.allow_meeting_overbooking_cb.setStyleSheet("color: #92400E; font-weight: 600;")
        self.allow_meeting_overbooking_cb.setToolTip(
            self.tr("Disattivato di default per prevenire sovrapposizioni. Attiva solo se desideri forzare l'inserimento.")
        )
        mo_vbox.addWidget(self.allow_meeting_overbooking_cb)

        body.addWidget(self.meeting_options_container)
        parent_layout.addWidget(card)

    def _has_active_meeting_notes(self) -> bool:
        """Verifica se almeno una sala meeting contiene note operative compilate (`_has_active_meeting_notes`).

        Returns:
            bool: `True` se presente almeno una nota su una sala meeting.
        """
        if getattr(self, "_meeting_row_widgets", None):
            return any(
                bool(entry["stay"].text().strip() or entry["cleaning"].text().strip() or entry["meal"].text().strip())
                for entry in self._meeting_row_widgets
            )
        return any(
            bool(m.stay_note.strip() or m.cleaning_note.strip() or m.meal_note.strip())
            for m in (getattr(self.request, "meetings", ()) or ())
        )

    def _on_attach_existing_toggled(self, checked: bool) -> None:
        """Abilita il campo codice PMS esistente e aggiorna la CTA primaria (`_on_attach_existing_toggled`).

        Args:
            checked (bool): Stato della checkbox `attach_existing_cb`.
        """
        if hasattr(self, "attach_pms_code_edit"):
            self.attach_pms_code_edit.setEnabled(bool(checked))
            if checked and not self.attach_pms_code_edit.text().strip():
                self.attach_pms_code_edit.setFocus()
        if hasattr(self, "start_btn") and getattr(self, "convert_option_cb", None) is None:
            if checked:
                self.start_btn.setText(self.tr("Aggiungi Sale a Prenotazione PMS"))
            elif hasattr(self, "is_optioned_cb") and self.is_optioned_cb.isChecked():
                self.start_btn.setText(self.tr("Inserisci in PMS come Opzione"))
            else:
                self.start_btn.setText(self.tr("Avvia Inserimento in PMS"))
        self._run_live_validation()

    # ------------------------------------------------------------------
    # Left Column — Card 5: Addebiti POS sul Conto (solo se presenti)
    # ------------------------------------------------------------------

    def _collect_complimentary_pos_items(self) -> list[dict[str, Any]]:
        """Individua eventuali addebiti POS a importo nullo (`0,00 €`) sul documento sorgente (`_collect_complimentary_pos_items`).

        Returns:
            list[dict[str, Any]]: Elenco righe omaggio escluse dal PMS ma visibili in anteprima.
        """
        out: list[dict[str, Any]] = []
        if self.source_doc is None:
            return out
        eff_stay = getattr(self.source_doc, "effective_supplement_stay", None) or self.source_doc.stay_period
        eff_party = getattr(self.source_doc, "effective_party_composition", None) or self.source_doc.party_composition
        for supp in getattr(self.source_doc, "supplements", ()) or ():
            if bool(getattr(supp, "send_to_pms", False)) and float(getattr(supp, "default_price", 0.0) or 0.0) <= 0.0:
                qty = (
                    supp.calculate_effective_pms_quantity(eff_stay, eff_party)
                    if hasattr(supp, "calculate_effective_pms_quantity")
                    else int(getattr(supp, "quantity", 1) or 1)
                )
                out.append(
                    {
                        "description": str(getattr(supp, "pms_description", "") or supp.snapshot_supplement_name or ""),
                        "category": str(getattr(supp, "pms_charge_category_name", "") or "Omaggio"),
                        "quantity": qty,
                    }
                )
        if not getattr(self.request, "meetings", ()):
            for m in getattr(self.source_doc, "meetings", ()) or ():
                if bool(getattr(m, "send_to_pms", False)) and float(getattr(m, "unit_gross_rate", 0.0) or 0.0) <= 0.0:
                    out.append(
                        {
                            "description": str(getattr(m, "pms_description", "") or m.snapshot_meeting_room_name or ""),
                            "category": str(getattr(m, "pms_charge_category_name", "") or "Omaggio"),
                            "quantity": int(getattr(m, "quantity", 1) or 1),
                        }
                    )
        return out

    def _build_pos_charges_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Addebiti POS con tabella spaziosa a 7 colonne e quadratura contabile (`_build_pos_charges_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna operativa sinistra.
        """
        self._pos_charge_rows = []
        raw_charges = list(getattr(self.request, "bill_charges", ()) or ())
        complimentary_items = self._collect_complimentary_pos_items()
        if not raw_charges and not complimentary_items:
            return

        total_items = len(raw_charges) + len(complimentary_items)
        count_badge = QLabel(
            self.tr("1 voce") if total_items == 1 else self.tr("{n} voci").format(n=total_items)
        )
        apply_status_pill_style(count_badge, "info", compact=True)

        card, body = make_section_card(
            self.tr("Addebiti POS sul Conto TeamSystem"),
            accent_color="#0F766E",
            subtitle=self.tr("Seleziona gli addebiti da inviare, il conto camera destinatario e la data contabile di competenza."),
            badge_widget=count_badge,
        )
        self.pos_charges_group = card

        total_rows = len(raw_charges) + len(complimentary_items)
        self.pos_charges_table = QTableWidget(total_rows, 7)
        self.pos_charges_table.setAlternatingRowColors(True)
        self.pos_charges_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.pos_charges_table.setHorizontalHeaderLabels(
            [
                self.tr("Invia"),
                self.tr("Descrizione"),
                self.tr("Reparto"),
                self.tr("Qtà × Prezzo"),
                self.tr("Totale"),
                self.tr("Destinazione Conto"),
                self.tr("Competenza"),
            ]
        )
        self.pos_charges_table.verticalHeader().setVisible(False)
        self.pos_charges_table.verticalHeader().setDefaultSectionSize(38)

        hdr = self.pos_charges_table.horizontalHeader()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.pos_charges_table.setColumnWidth(0, 48)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Interactive)
        self.pos_charges_table.setColumnWidth(5, 182)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.pos_charges_table.setColumnWidth(6, 136)

        min_comp_d = self.request.check_in
        max_comp_d = max(self.request.check_in, self.request.check_out)
        q_min_comp = QDate(min_comp_d.year, min_comp_d.month, min_comp_d.day)
        q_max_comp = QDate(max_comp_d.year, max_comp_d.month, max_comp_d.day)

        room_targets: list[tuple[Optional[int], str]] = [
            (None, self.tr("Conto Principale (MAIN)"))
        ]
        lodging_idx = 0
        for r in self.request.rooms:
            for u in range(max(1, r.quantity)):
                unit_lbl = f" #{u + 1}" if r.quantity > 1 else ""
                room_targets.append((lodging_idx, f"Camera {lodging_idx + 1} — {r.room_name}{unit_lbl}"))
                lodging_idx += 1

        row_idx = 0
        for chg in raw_charges:
            cb = QCheckBox()
            cb.setChecked(True)
            cb.setAccessibleName(self.tr("Invia addebito {desc}").format(desc=chg.description))
            cb.toggled.connect(self._on_pos_charge_selection_changed)
            cb_holder = QWidget()
            cb_holder.setStyleSheet("background: transparent;")
            cb_lay = QHBoxLayout(cb_holder)
            cb_lay.setContentsMargins(0, 0, 0, 0)
            cb_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_lay.addWidget(cb)
            self.pos_charges_table.setCellWidget(row_idx, 0, cb_holder)

            desc_item = QTableWidgetItem(str(chg.description or ""))
            desc_item.setFlags(desc_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.pos_charges_table.setItem(row_idx, 1, desc_item)

            cat_item = QTableWidgetItem(str(chg.charge_category_name or "-"))
            cat_item.setFlags(cat_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.pos_charges_table.setItem(row_idx, 2, cat_item)

            qty_price_item = QTableWidgetItem(f"{chg.quantity} × € {chg.unit_price_eur:.2f}")
            qty_price_item.setFlags(qty_price_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.pos_charges_table.setItem(row_idx, 3, qty_price_item)

            tot_item = QTableWidgetItem(f"€ {chg.total_eur:.2f}")
            tot_item.setFlags(tot_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            tot_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.pos_charges_table.setItem(row_idx, 4, tot_item)

            target_combo = QComboBox()
            install_wheel_guard(target_combo, self._wheel_guard)
            for r_val, r_lbl in room_targets:
                target_combo.addItem(r_lbl, r_val)
            init_ridx = getattr(chg, "target_room_index", None)
            if init_ridx is not None:
                found_idx = target_combo.findData(int(init_ridx))
                if found_idx >= 0:
                    target_combo.setCurrentIndex(found_idx)
            target_combo.setEnabled(len(room_targets) > 2)
            self.pos_charges_table.setCellWidget(row_idx, 5, target_combo)

            init_comp_d = chg.competence_date or min_comp_d
            if init_comp_d < min_comp_d:
                init_comp_d = min_comp_d
            elif init_comp_d > max_comp_d:
                init_comp_d = max_comp_d
            comp_date_edit = QDateEdit()
            install_wheel_guard(comp_date_edit, self._wheel_guard)
            comp_date_edit.setCalendarPopup(True)
            comp_date_edit.setDisplayFormat("dd/MM/yyyy")
            comp_date_edit.setDateRange(q_min_comp, q_max_comp)
            comp_date_edit.setDate(QDate(init_comp_d.year, init_comp_d.month, init_comp_d.day))
            comp_date_edit.setToolTip(
                self.tr("Data contabile di competenza dell'addebito sul conto PMS (tra check-in e check-out)")
            )
            self.pos_charges_table.setCellWidget(row_idx, 6, comp_date_edit)

            self._pos_charge_rows.append(
                {
                    "is_complimentary": False,
                    "charge": chg,
                    "checkbox": cb,
                    "target_combo": target_combo,
                    "competence_date_edit": comp_date_edit,
                }
            )
            row_idx += 1

        for comp_it in complimentary_items:
            cb_comp = QCheckBox()
            cb_comp.setChecked(False)
            cb_comp.setEnabled(False)
            cb_holder = QWidget()
            cb_holder.setStyleSheet("background: transparent;")
            cb_lay = QHBoxLayout(cb_holder)
            cb_lay.setContentsMargins(0, 0, 0, 0)
            cb_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_lay.addWidget(cb_comp)
            self.pos_charges_table.setCellWidget(row_idx, 0, cb_holder)

            for col_i, txt in (
                (1, comp_it["description"]),
                (2, comp_it["category"]),
                (3, f"{comp_it['quantity']} × € 0.00"),
                (4, self.tr("Incluso (0,00 €)")),
                (5, self.tr("Omaggio — solo documento")),
                (6, "—"),
            ):
                it = QTableWidgetItem(txt)
                it.setFlags(Qt.ItemFlag.NoItemFlags)
                self.pos_charges_table.setItem(row_idx, col_i, it)
            self._pos_charge_rows.append({"is_complimentary": True})
            row_idx += 1

        # Altezza calcolata così tutte le righe (fino a 6) sono interamente visibili senza spazio vuoto superfluo
        visible_rows = min(max(1, total_rows), 6)
        table_h = 34 + visible_rows * 40 + 4
        self.pos_charges_table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.pos_charges_table.setFixedHeight(table_h)
        body.addWidget(self.pos_charges_table)

        self.pos_reconcile_lbl = QLabel()
        self.pos_reconcile_lbl.setWordWrap(True)
        self.pos_reconcile_lbl.setTextFormat(Qt.TextFormat.PlainText)
        self.pos_reconcile_lbl.setStyleSheet(
            "background-color: #EFF6FF; border: 1px solid #BFDBFE; color: #1E3A8A; "
            "border-radius: 7px; padding: 8px 12px; font-size: 12px; font-weight: 700;"
        )
        body.addWidget(self.pos_reconcile_lbl)
        self._update_pos_reconciliation_banner()

        parent_layout.addWidget(card)

    def get_selected_bill_charges(self) -> tuple[PmsBillChargeItem, ...]:
        """Restituisce gli addebiti POS selezionati completi di conto destinazione e data competenza (`get_selected_bill_charges`).

        Returns:
            tuple[PmsBillChargeItem, ...]: Tupla ordinata degli addebiti da inviare a TeamSystem.
        """
        if not getattr(self, "_pos_charge_rows", None):
            return tuple(getattr(self.request, "bill_charges", ()) or ())
        out: list[PmsBillChargeItem] = []
        for entry in self._pos_charge_rows:
            if entry.get("is_complimentary"):
                continue
            cb: QCheckBox = entry["checkbox"]
            if not cb.isChecked():
                continue
            chg: PmsBillChargeItem = entry["charge"]
            target_combo: QComboBox = entry["target_combo"]
            chosen_idx = target_combo.currentData()
            comp_edit: Optional[QDateEdit] = entry.get("competence_date_edit")
            chosen_comp_date = (
                comp_edit.date().toPyDate() if comp_edit is not None else chg.competence_date
            )
            out.append(
                replace(
                    chg,
                    target_room_index=chosen_idx,
                    competence_date=chosen_comp_date,
                )
            )
        return tuple(out)

    def _compute_effective_resource_totals(self, has_pos_charges: bool) -> tuple[list[float], list[float]]:
        """Calcola i totali netti di camere e sale meeting coerenti con la presenza di addebiti POS (`_compute_effective_resource_totals`).

        Args:
            has_pos_charges (bool): `True` se almeno un addebito POS è selezionato per l'invio.

        Returns:
            tuple[list[float], list[float]]: Coppia `(room_totals, meeting_totals)`.
        """
        has_native_meetings = bool(getattr(self.request, "meetings", ()))
        if self.source_doc is not None:
            return compute_net_resource_prices(
                self.source_doc,
                has_pms_bill_charges=has_pos_charges,
                include_meetings_as_resources=has_native_meetings,
            )
        return (
            [float(r.agreed_total_price or 0.0) for r in self.request.rooms],
            [float(m.agreed_total_price or 0.0) for m in (getattr(self.request, "meetings", ()) or ())],
        )

    def _compute_effective_room_totals(self, has_pos_charges: bool) -> list[float]:
        """Calcola i totali netti camere coerenti con la presenza di addebiti POS (`_compute_effective_room_totals`).

        Args:
            has_pos_charges (bool): `True` se almeno un addebito POS è selezionato per l'invio.

        Returns:
            list[float]: Totali camere netti.
        """
        room_totals, _meeting_totals = self._compute_effective_resource_totals(has_pos_charges)
        return room_totals

    def _compute_expected_pms_doc_total_and_city_tax(self) -> tuple[Optional[float], float]:
        """Calcola il totale atteso sul conto PMS al netto dell'eventuale Tassa di Soggiorno inclusa nel documento (`_compute_expected_pms_doc_total_and_city_tax`).

        Su TeamSystem Hospitality la Tassa di Soggiorno è calcolata automaticamente dal PMS in base
        ai soggiorni e alle anagrafiche: le tariffe camera inviate restano sempre al netto della tassa.

        Returns:
            tuple[Optional[float], float]: Coppia `(expected_pms_doc_total, included_city_tax_amount)`.
        """
        city_tax = 0.0
        if self.source_doc is not None and bool(getattr(self.source_doc, "include_city_tax_in_total", False)):
            city_tax = round(float(getattr(self.source_doc, "included_city_tax_amount", 0.0) or 0.0), 2)
        if self.doc_grand_total is None:
            return None, city_tax
        expected_pms = (
            round(float(self.doc_grand_total) - city_tax, 2)
            if city_tax > 0.0
            else round(float(self.doc_grand_total), 2)
        )
        return expected_pms, city_tax

    def _update_pos_reconciliation_banner(self) -> None:
        """Aggiorna il banner contabile `Camere + Sale Meeting + Addebiti POS = Totale Conto PMS` (`_update_pos_reconciliation_banner`)."""
        selected = self.get_selected_bill_charges()
        room_totals, meeting_totals = self._compute_effective_resource_totals(bool(selected))
        rooms_sum = sum(room_totals)
        meetings_sum = sum(meeting_totals)
        pos_sum = sum(c.total_eur for c in selected)
        pms_total = rooms_sum + meetings_sum + pos_sum
        expected_pms_doc_total, included_city_tax = self._compute_expected_pms_doc_total_and_city_tax()

        if hasattr(self, "pos_reconcile_lbl"):
            if self.doc_grand_total is not None and included_city_tax > 0.0:
                doc_part = (
                    f"  |  {self.tr('Totale Documento')}: € {self.doc_grand_total:.2f} "
                    f"({self.tr('Netto PMS atteso al netto di € {ct:.2f} Tassa di Soggiorno').format(ct=included_city_tax)}: "
                    f"€ {expected_pms_doc_total:.2f})"
                )
            elif self.doc_grand_total is not None:
                doc_part = f"  |  {self.tr('Totale Documento')}: € {self.doc_grand_total:.2f}"
            else:
                doc_part = ""
            if getattr(self.request, "meetings", ()):
                parts: list[str] = []
                if self.request.rooms or rooms_sum > 0:
                    parts.append(f"{self.tr('Camere')} € {rooms_sum:.2f}")
                parts.append(f"{self.tr('Sale Meeting')} € {meetings_sum:.2f}")
                parts.append(f"{self.tr('Addebiti POS')} € {pos_sum:.2f}")
                self.pos_reconcile_lbl.setText(
                    f"{self.tr('Quadratura PMS')}: {' + '.join(parts)} = "
                    f"{self.tr('Totale Conto PMS')} € {pms_total:.2f}{doc_part}"
                )
            else:
                self.pos_reconcile_lbl.setText(
                    f"{self.tr('Quadratura PMS')}: "
                    f"{self.tr('Camere')} € {rooms_sum:.2f} + "
                    f"{self.tr('Addebiti POS')} € {pos_sum:.2f} = "
                    f"{self.tr('Totale Conto PMS')} € {pms_total:.2f}{doc_part}"
                )

        if self._ui_ready:
            self._refresh_live_summary()

    def _on_pos_charge_selection_changed(self, *_args: Any) -> None:
        """Aggiorna quadratura folio e stima fasi al cambio spunta sugli addebiti POS (`_on_pos_charge_selection_changed`).

        Args:
            *_args (Any): Argomenti del segnale Qt.
        """
        self._update_pos_reconciliation_banner()
        self._update_estimated_steps()

    # ------------------------------------------------------------------
    # Left Column — Card 6: Note Prenotazione & Tag PMS
    # ------------------------------------------------------------------

    def _build_notes_and_tags_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Note Prenotazione e Tag PMS (senza Voucher né Segmento Mercato) (`_build_notes_and_tags_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna operativa sinistra.
        """
        self.refresh_metadata_btn = _configure_non_default_button(QPushButton(self.tr("↻ Tag PMS")))
        self.refresh_metadata_btn.setObjectName("ghostAction")
        self.refresh_metadata_btn.setToolTip(self.tr("Ricarica l'elenco dei Tag prenotazione da TeamSystem PMS"))
        self.refresh_metadata_btn.clicked.connect(lambda _c=False: self.refresh_pms_reservation_metadata())

        card, body = make_section_card(
            self.tr("Note Prenotazione e Tag PMS"),
            accent_color="#475569",
            subtitle=self.tr("Note principali trasferite sulla prenotazione TeamSystem ed eventuali Tag."),
            header_actions=[self.refresh_metadata_btn],
        )

        self.note_edit = QTextEdit()
        self.note_edit.setAcceptRichText(False)
        self.note_edit.setPlainText(self.request.reservation_note)
        self.note_edit.setPlaceholderText(self.tr("Inserisci eventuali note generali per il ricevimento o il PMS..."))
        self.note_edit.setMinimumHeight(88)
        self.note_edit.setMaximumHeight(140)
        body.addWidget(make_field_block(self.tr("Nota Principale Prenotazione"), self.note_edit))

        # Tag PMS (multi-selezione, mostrato solo se presenti o caricati)
        self.tags_row_widget = QWidget()
        self.tags_row_widget.setObjectName("pmsTransparentBox")
        tags_vbox = QVBoxLayout(self.tags_row_widget)
        tags_vbox.setContentsMargins(0, 2, 0, 0)
        tags_vbox.setSpacing(4)

        self.tags_list_widget = QListWidget()
        self.tags_list_widget.setObjectName("pmsTagsList")
        self.tags_list_widget.setFlow(QListWidget.Flow.LeftToRight)
        self.tags_list_widget.setWrapping(True)
        self.tags_list_widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.tags_list_widget.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.tags_list_widget.setFixedHeight(48)

        init_tags = [str(t).strip() for t in (getattr(self.request, "tags_ids", ()) or ()) if str(t or "").strip()]
        for tid in init_tags:
            it = QListWidgetItem(tid)
            it.setData(Qt.ItemDataRole.UserRole, tid)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked)
            self.tags_list_widget.addItem(it)
        self.tags_list_widget.itemChanged.connect(lambda _it: self._refresh_live_summary())

        tags_vbox.addWidget(make_field_block(self.tr("Tag Prenotazione PMS"), self.tags_list_widget))
        self.tags_row_widget.setVisible(bool(init_tags))
        body.addWidget(self.tags_row_widget)

        parent_layout.addWidget(card)

    # ------------------------------------------------------------------
    # Right Column — Card A: Riepilogo Folio Live
    # ------------------------------------------------------------------

    def _build_summary_folio_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card destra di Riepilogo Live Prenotazione, Fatturazione e Quadratura Folio (`_build_summary_folio_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna destra.
        """
        self.folio_balance_badge = QLabel()
        card, body = make_section_card(
            self.tr("Riepilogo Prenotazione e Folio"),
            accent_color="#0F2942",
            subtitle=self.tr("Anteprima in tempo reale dei dati che verranno trasmessi a TeamSystem PMS."),
            badge_widget=self.folio_balance_badge,
        )

        self.summary_lbl = QLabel()
        self.summary_lbl.setWordWrap(True)
        self.summary_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.summary_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.summary_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.summary_lbl.setStyleSheet("color: #0F172A; font-size: 12.5px; line-height: 1.45;")
        body.addWidget(self.summary_lbl)

        # Box totali contabili stile Folio Gestionale
        folio_box = QFrame()
        folio_box.setObjectName("pmsSubCard")
        fb_lay = QVBoxLayout(folio_box)
        fb_lay.setContentsMargins(12, 10, 12, 10)
        fb_lay.setSpacing(4)

        self.folio_breakdown_lbl = QLabel()
        self.folio_breakdown_lbl.setWordWrap(True)
        self.folio_breakdown_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.folio_breakdown_lbl.setStyleSheet("color: #0F172A; font-size: 12.5px;")
        fb_lay.addWidget(self.folio_breakdown_lbl)
        body.addWidget(folio_box)

        parent_layout.addWidget(card)

    def _refresh_live_summary(self) -> None:
        """Rigenera in tempo reale l'anteprima folio (anagrafiche, fatturazione, risorse e totali) (`_refresh_live_summary`)."""
        if not hasattr(self, "summary_lbl"):
            return

        r = self.request
        nights = max(1, (r.check_out - r.check_in).days)
        lines: list[str] = []

        is_grp = (
            self.is_group_cb.isChecked()
            if hasattr(self, "is_group_cb")
            else bool(getattr(r, "is_group", False))
        )
        if is_grp:
            grp_lbl = (
                (self.group_name_edit.text().strip() if hasattr(self, "group_name_edit") else "")
                or getattr(r, "group_name", None)
                or r.pms_customer_full_name
                or ""
            ).strip()
            total_units = sum(max(1, rm.quantity) for rm in r.rooms)
            lines.append(
                f"<div style='margin-bottom:6px;'><span style='background-color:#F3E8FF; color:#6B21A8; "
                f"padding:2px 8px; border-radius:4px; font-weight:700;'>"
                f"GRUPPO: {html.escape(grp_lbl)} ({total_units} camere)</span></div>"
            )

        if getattr(r, "is_meeting_only", False):
            total_days = max(1, (r.check_out - r.check_in).days + 1)
            if r.check_in == r.check_out:
                period_html = f"<b>Evento:</b> {r.check_in.strftime('%d/%m/%Y')} (1 giorno)"
            else:
                period_html = (
                    f"<b>Evento:</b> {r.check_in.strftime('%d/%m/%Y')} → "
                    f"{r.check_out.strftime('%d/%m/%Y')} ({total_days} giorni)"
                )
        else:
            period_html = (
                f"<b>Soggiorno:</b> {r.check_in.strftime('%d/%m/%Y')} → "
                f"{r.check_out.strftime('%d/%m/%Y')} ({nights} notti)"
            )

        lines.append(f"<b>{html.escape(self.tr('Prenotante'))}:</b> {html.escape(r.pms_customer_full_name)}")
        lines.append(period_html)

        # Ospite principale separato (live)
        if hasattr(self, "booker_differs_cb") and self.booker_differs_cb.isChecked():
            mg_last = self.main_guest_last_name_edit.text().strip()
            mg_first = self.main_guest_first_name_edit.text().strip()
            mg_disp = f"{mg_last} {mg_first}".strip() or self.tr("Da completare")
            lines.append(
                f"<b>{html.escape(self.tr('Ospite effettivo'))}:</b> "
                f"<span style='color:#0369A1; font-weight:600;'>{html.escape(mg_disp)}</span>"
            )

        # Azienda / Agenzia (live)
        comp_txt = self.company_name_edit.text().strip() if hasattr(self, "company_name_edit") else ""
        if comp_txt:
            pms_tag = " <span style='color:#166534; font-weight:700;'>[PMS OK]</span>" if self._selected_company_id else ""
            lines.append(f"<b>{html.escape(self.tr('Azienda'))}:</b> {html.escape(comp_txt)}{pms_tag}")

        ag_txt = self.agency_name_edit.text().strip() if hasattr(self, "agency_name_edit") else ""
        if ag_txt:
            iata = self.agency_iata_edit.text().strip().upper() if hasattr(self, "agency_iata_edit") else ""
            iata_part = f" (IATA {html.escape(iata)})" if iata else ""
            pms_tag = " <span style='color:#166534; font-weight:700;'>[PMS OK]</span>" if self._selected_agency_id else ""
            lines.append(f"<b>{html.escape(self.tr('Agenzia / TO'))}:</b> {html.escape(ag_txt)}{iata_part}{pms_tag}")

        # Riepilogo Fatturazione live
        if hasattr(self, "enable_billing_cb") and self.enable_billing_cb.isChecked():
            b_name = self.billing_name_edit.text().strip() or comp_txt or ag_txt or r.pms_customer_full_name
            b_bits: list[str] = []
            if self.billing_vat_edit.text().strip():
                b_bits.append(f"P.IVA {html.escape(self.billing_vat_edit.text().strip().upper())}")
            if self.billing_cf_edit.text().strip():
                b_bits.append(f"CF {html.escape(self.billing_cf_edit.text().strip().upper())}")
            if self.billing_sdi_edit.text().strip():
                b_bits.append(f"SDI {html.escape(self.billing_sdi_edit.text().strip().upper())}")
            if self.billing_pec_edit.text().strip():
                b_bits.append(f"PEC {html.escape(self.billing_pec_edit.text().strip())}")
            loc_parts = [
                p
                for p in (
                    self.billing_city_edit.text().strip(),
                    f"({self.billing_province_edit.text().strip().upper()})"
                    if self.billing_province_edit.text().strip()
                    else "",
                )
                if p
            ]
            if loc_parts:
                b_bits.append(html.escape(" ".join(loc_parts)))
            details_str = f"<br><span style='color:#334155; font-size:11.5px;'>{' · '.join(b_bits)}</span>" if b_bits else ""
            lines.append(
                f"<div style='margin:6px 0; padding:6px 9px; background-color:#EFF6FF; "
                f"border-left:3px solid #1D4ED8; border-radius:4px;'>"
                f"<b style='color:#1E40AF;'>{html.escape(self.tr('Fatturazione'))}:</b> "
                f"{html.escape(b_name)}{details_str}</div>"
            )

        # Pagamento online verificato
        if r.payment_card_circuit or r.payment_verified_amount:
            gw_name = (getattr(r, "payment_gateway_name", None) or "").strip()
            gw_part = f" ({html.escape(gw_name)})" if gw_name else ""
            amt_txt = f" € {r.payment_verified_amount:.2f}" if r.payment_verified_amount else ""
            circ_txt = f" · {html.escape(r.payment_card_circuit)}" if r.payment_card_circuit else ""
            ver_dt = f" · {html.escape(r.payment_verified_at)}" if r.payment_verified_at else ""
            lines.append(
                f"<div style='margin:6px 0; padding:6px 9px; background-color:#DCFCE7; "
                f"border-left:3px solid #15803D; border-radius:4px; color:#166534;'>"
                f"<b>{html.escape(self.tr('Pagamento Verificato'))}{gw_part}:</b>"
                f"{amt_txt}{circ_txt}{ver_dt}</div>"
            )

        # Elenco sintetico camere e sale con badge PMS live
        selected_charges = self.get_selected_bill_charges()
        room_totals, meeting_totals = self._compute_effective_resource_totals(bool(selected_charges))

        res_lines: list[str] = []
        combos = getattr(self, "_room_pms_code_combos", [])
        for idx, rm in enumerate(r.rooms):
            qty_txt = f"{rm.quantity}x " if rm.quantity > 1 else ""
            code_val = (
                self._extract_pms_code_from_combo(combos[idx])
                if idx < len(combos)
                else str(getattr(rm, "pms_room_code", "") or "").strip().upper()
            )
            badge = (
                f" <span style='background-color:#EDE9FE; color:#5B21B6; padding:1px 5px; "
                f"border-radius:3px; font-weight:700; font-size:11px;'>PMS: {html.escape(code_val)}</span>"
                if code_val
                else ""
            )
            eff_price = room_totals[idx] if idx < len(room_totals) else rm.agreed_total_price
            res_lines.append(
                f"• <b>{qty_txt}{html.escape(rm.room_name)}</b>{badge} — "
                f"{html.escape(rm.board_basis_name)} — <b>€ {eff_price:.2f}</b>"
            )

        for idx, mtg in enumerate(getattr(r, "meetings", ()) or ()):
            eff_m = meeting_totals[idx] if idx < len(meeting_totals) else mtg.agreed_total_price
            res_lines.append(
                f"• <b>{html.escape(mtg.meeting_room_name)}</b> "
                f"({mtg.start_time}–{mtg.end_time}) — <b>€ {eff_m:.2f}</b>"
            )

        if res_lines:
            lines.append("<div style='margin-top:6px;'>" + "<br>".join(res_lines) + "</div>")

        self.summary_lbl.setText("<br>".join(lines))

        # Box quadratura folio
        rooms_sum = sum(room_totals)
        meetings_sum = sum(meeting_totals)
        pos_sum = sum(c.total_eur for c in selected_charges)
        pms_total = rooms_sum + meetings_sum + pos_sum

        rows_html: list[str] = []
        if r.rooms or rooms_sum > 0:
            rows_html.append(
                f"<tr><td style='color:#475569; padding:2px 0;'>{html.escape(self.tr('Alloggi / Camere'))}</td>"
                f"<td align='right' style='font-weight:600; padding:2px 0;'>€ {rooms_sum:.2f}</td></tr>"
            )
        if getattr(r, "meetings", ()) or meetings_sum > 0:
            rows_html.append(
                f"<tr><td style='color:#475569; padding:2px 0;'>{html.escape(self.tr('Sale Meeting'))}</td>"
                f"<td align='right' style='font-weight:600; padding:2px 0;'>€ {meetings_sum:.2f}</td></tr>"
            )
        if getattr(r, "bill_charges", ()) or pos_sum > 0:
            rows_html.append(
                f"<tr><td style='color:#475569; padding:2px 0;'>{html.escape(self.tr('Addebiti POS selezionati'))}</td>"
                f"<td align='right' style='font-weight:600; padding:2px 0;'>€ {pos_sum:.2f}</td></tr>"
            )
        rows_html.append(
            f"<tr><td colspan='2' style='border-top:1px solid #CBD5E1; padding-top:4px;'></td></tr>"
            f"<tr><td style='color:#0F2942; font-weight:700; font-size:13.5px;'>{html.escape(self.tr('Totale Conto PMS'))}</td>"
            f"<td align='right' style='color:#0F2942; font-weight:700; font-size:14px;'>€ {pms_total:.2f}</td></tr>"
        )
        expected_pms_doc_total, included_city_tax = self._compute_expected_pms_doc_total_and_city_tax()
        if self.doc_grand_total is not None:
            if included_city_tax > 0.0:
                rows_html.append(
                    f"<tr><td style='color:#475569; font-size:11.5px; padding-top:4px;'>"
                    f"{html.escape(self.tr('Totale Documento (incl. Tassa Soggiorno)'))}</td>"
                    f"<td align='right' style='color:#475569; font-size:11.5px; padding-top:4px;'>€ {self.doc_grand_total:.2f}</td></tr>"
                )
                rows_html.append(
                    f"<tr><td style='color:#0F766E; font-size:11.5px; font-style:italic; padding-top:2px;'>"
                    f"{html.escape(self.tr('di cui Tassa di Soggiorno (calcolata dal PMS)'))}</td>"
                    f"<td align='right' style='color:#0F766E; font-size:11.5px; font-style:italic; padding-top:2px;'>-€ {included_city_tax:.2f}</td></tr>"
                )
                rows_html.append(
                    f"<tr><td style='color:#1E293B; font-size:11.5px; font-weight:600; padding-top:2px;'>"
                    f"{html.escape(self.tr('Netto Soggiorno atteso sul PMS'))}</td>"
                    f"<td align='right' style='color:#1E293B; font-size:11.5px; font-weight:600; padding-top:2px;'>€ {expected_pms_doc_total:.2f}</td></tr>"
                )
            else:
                rows_html.append(
                    f"<tr><td style='color:#475569; font-size:11.5px; padding-top:2px;'>{html.escape(self.tr('Totale Documento sorgente'))}</td>"
                    f"<td align='right' style='color:#475569; font-size:11.5px; padding-top:2px;'>€ {self.doc_grand_total:.2f}</td></tr>"
                )

        self.folio_breakdown_lbl.setText(
            "<table width='100%' cellspacing='0' cellpadding='0'>" + "".join(rows_html) + "</table>"
        )

        if hasattr(self, "folio_balance_badge"):
            if expected_pms_doc_total is None:
                self.folio_balance_badge.setText(f"€ {pms_total:.2f}")
                apply_status_pill_style(self.folio_balance_badge, "info", compact=True)
            elif abs(pms_total - expected_pms_doc_total) <= 0.02:
                self.folio_balance_badge.setText(self.tr("Quadratura OK"))
                apply_status_pill_style(self.folio_balance_badge, "success", compact=True)
            else:
                diff = pms_total - expected_pms_doc_total
                self.folio_balance_badge.setText(self.tr("Delta {d:+.2f} €").format(d=diff))
                apply_status_pill_style(self.folio_balance_badge, "warning", compact=True)

    # ------------------------------------------------------------------
    # Right Column — Card B: Caparra Confirmatoria & Tutela Fiscale
    # ------------------------------------------------------------------

    def _build_deposit_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Caparra Confirmatoria preservando integralmente la Modalità Assistita (`_build_deposit_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna destra.
        """
        verified_amount = float(self.request.payment_verified_amount or 0.0)
        manual_amount = float(getattr(self.request, "deposit_amount", 0.0) or 0.0)
        initial_amount = manual_amount if manual_amount > 0 else verified_amount
        initial_checked = bool(
            (not self.request.is_optioned)
            and self.request.register_deposit
            and initial_amount > 0
        )

        self.deposit_status_badge = QLabel()
        card, body = make_section_card(
            self.tr("Caparra Confirmatoria"),
            accent_color="#15803D",
            subtitle=self.tr("Modalità Assistita attiva di default: nessun documento fiscale viene emesso in automatico."),
            badge_widget=self.deposit_status_badge,
        )
        self.deposit_row_container = card

        self.register_deposit_cb = _configure_non_default_button(
            QPushButton(self.tr("Inserisci Caparra Confirmatoria"))
        )
        self.register_deposit_cb.setObjectName("depositToggle")
        self.register_deposit_cb.setCheckable(True)
        self.register_deposit_cb.setChecked(initial_checked)
        self.register_deposit_cb.setEnabled(not bool(self.request.is_optioned))
        self.register_deposit_cb.setToolTip(
            self.tr(
                "Attiva la registrazione della caparra confirmatoria sul conto della prenotazione PMS.\n"
                "Modalità Assistita (predefinita): compila e verifica la maschera 'Nuovo deposito' "
                "senza premere 'Emetti documento' per evitare emissioni fiscali involontarie."
            )
        )
        self.register_deposit_btn = self.register_deposit_cb
        body.addWidget(self.register_deposit_cb)

        dep_grid = QGridLayout()
        dep_grid.setContentsMargins(0, 0, 0, 0)
        dep_grid.setHorizontalSpacing(10)

        self.deposit_amount_lbl = QLabel(self.tr("Importo:"))
        self.deposit_amount_spin = QDoubleSpinBox()
        install_wheel_guard(self.deposit_amount_spin, self._wheel_guard)
        self.deposit_amount_spin.setDecimals(2)
        self.deposit_amount_spin.setRange(0.0, 999999.99)
        self.deposit_amount_spin.setSingleStep(10.0)
        self.deposit_amount_spin.setSuffix(" €")
        self.deposit_amount_spin.setValue(initial_amount)
        self.deposit_amount_spin.setEnabled(initial_checked)
        self.deposit_amount_spin.setToolTip(
            self.tr("Importo della caparra confirmatoria da registrare sul conto della prenotazione.")
        )
        self.deposit_amount_spin.valueChanged.connect(self._on_deposit_amount_changed)

        self.deposit_payment_method_lbl = QLabel(self.tr("Modalità:"))
        self.deposit_payment_method_combo = QComboBox()
        install_wheel_guard(self.deposit_payment_method_combo, self._wheel_guard)
        self.deposit_payment_method_combo.setEnabled(initial_checked)
        self.deposit_payment_method_combo.setToolTip(
            self.tr(
                "Modalità di pagamento PMS da applicare alla caparra confirmatoria "
                "(es. Mastercard, Visa, Bonifico, Contanti, Bancomat)."
            )
        )
        self.deposit_payment_method_combo.currentIndexChanged.connect(self._on_deposit_payment_method_changed)

        self.refresh_payment_methods_btn = _configure_non_default_button(QPushButton("↻"))
        self.refresh_payment_methods_btn.setObjectName("compactIconBtn")
        self.refresh_payment_methods_btn.setEnabled(initial_checked)
        self.refresh_payment_methods_btn.setAccessibleName(self.tr("Aggiorna modalità di pagamento PMS"))
        self.refresh_payment_methods_btn.setToolTip(
            self.tr("Aggiorna le modalità di pagamento attive dal PMS tramite Layer 1 API")
        )
        self.refresh_payment_methods_btn.clicked.connect(lambda _c=False: self.refresh_pms_payment_methods())

        dep_grid.addWidget(make_field_block(self.tr("Importo Caparra"), self.deposit_amount_spin), 0, 0)
        dep_grid.addWidget(
            make_field_block(
                self.tr("Modalità Pagamento PMS"),
                self.deposit_payment_method_combo,
                trailing_widgets=[self.refresh_payment_methods_btn],
            ),
            0,
            1,
        )
        dep_grid.setColumnStretch(0, 2)
        dep_grid.setColumnStretch(1, 3)
        body.addLayout(dep_grid)

        self.deposit_validation_lbl = QLabel()
        self.deposit_validation_lbl.setWordWrap(True)
        self.deposit_validation_lbl.setStyleSheet("color: #92400E; font-size: 11.5px; font-weight: 600;")
        self.deposit_validation_lbl.setVisible(False)
        body.addWidget(self.deposit_validation_lbl)

        self.deposit_payment_source_lbl = QLabel()
        self.deposit_payment_source_lbl.setWordWrap(True)
        body.addWidget(self.deposit_payment_source_lbl)

        # Callout tutela fiscale + checkbox emissione automatica (SEMPRE spenta di default!)
        self.fiscal_guard_frame = QFrame()
        self.fiscal_guard_frame.setObjectName("pmsFiscalGuardSafe")
        fg_lay = QVBoxLayout(self.fiscal_guard_frame)
        fg_lay.setContentsMargins(10, 8, 10, 8)
        fg_lay.setSpacing(6)

        self.fiscal_mode_info_lbl = QLabel()
        self.fiscal_mode_info_lbl.setWordWrap(True)
        fg_lay.addWidget(self.fiscal_mode_info_lbl)

        self.auto_emit_deposit_cb = QCheckBox(
            self.tr("Emetti automaticamente Caparra Confirmatoria (Non Fiscale)")
        )
        self.auto_emit_deposit_cb.setToolTip(
            self.tr(
                "Disattivato di default (Modalità Assistita): attiva solo se vuoi registrare "
                "direttamente una Caparra Confirmatoria (Non Fiscale). Nessun documento fiscale "
                "(fattura o ricevuta) viene mai emesso in autonomia."
            )
        )
        self.auto_emit_deposit_cb.setChecked(
            bool(
                initial_checked
                and self.request.auto_confirm_deposit
                and getattr(self.request, "operator_confirmed_fiscal_emission", False)
            )
        )
        self.auto_emit_deposit_cb.setEnabled(initial_checked)
        self.auto_emit_deposit_cb.setStyleSheet("color: #9A3412; font-weight: 600; font-size: 12px;")
        self.auto_emit_deposit_cb.toggled.connect(lambda _c: self._sync_deposit_visual_state())
        fg_lay.addWidget(self.auto_emit_deposit_cb)

        body.addWidget(self.fiscal_guard_frame)

        self._populate_payment_methods_combo([], is_live=False)
        self.register_deposit_cb.toggled.connect(self._on_register_deposit_toggled)
        self._sync_deposit_visual_state()

        self.deposit_row_container.setVisible(not bool(self.request.is_optioned))
        parent_layout.addWidget(self.deposit_row_container)

    def _on_register_deposit_toggled(self, checked: bool) -> None:
        """Sincronizza abilitazione e reset fiscale quando cambia il toggle Caparra Confirmatoria (`_on_register_deposit_toggled`).

        Args:
            checked (bool): Stato attivo del pulsante `register_deposit_cb`.
        """
        if self.auto_emit_deposit_cb is not None:
            self.auto_emit_deposit_cb.setEnabled(checked)
            if not checked:
                self.auto_emit_deposit_cb.setChecked(False)
        if self.deposit_amount_spin is not None:
            self.deposit_amount_spin.setEnabled(checked)
            if checked and self.deposit_amount_spin.value() <= 0.0:
                self.deposit_amount_spin.setFocus()
                self.deposit_amount_spin.selectAll()
        if hasattr(self, "deposit_payment_method_combo"):
            self.deposit_payment_method_combo.setEnabled(checked)
        if hasattr(self, "refresh_payment_methods_btn"):
            self.refresh_payment_methods_btn.setEnabled(checked)
        self._sync_deposit_visual_state()
        self._update_estimated_steps()
        self._run_live_validation()

    def _on_deposit_amount_changed(self, _value: float) -> None:
        """Aggiorna stima step e validazione inline al variare dell'importo caparra (`_on_deposit_amount_changed`).

        Args:
            _value (float): Nuovo importo in Euro.
        """
        self._update_estimated_steps()
        self._run_live_validation()

    def _sync_deposit_visual_state(self) -> None:
        """Aggiorna badge di stato e avviso tutela fiscale nella card Caparra Confirmatoria (`_sync_deposit_visual_state`)."""
        is_active = bool(hasattr(self, "register_deposit_cb") and self.register_deposit_cb.isChecked())
        is_auto = bool(is_active and hasattr(self, "auto_emit_deposit_cb") and self.auto_emit_deposit_cb.isChecked())

        if hasattr(self, "register_deposit_cb"):
            if is_active:
                self.register_deposit_cb.setIcon(QIcon(resource_path("assets/icons/check.svg")))
                self.register_deposit_cb.setText(self.tr("Caparra Confirmatoria Attiva"))
            else:
                self.register_deposit_cb.setIcon(QIcon())
                self.register_deposit_cb.setText(self.tr("Inserisci Caparra Confirmatoria"))

        if hasattr(self, "deposit_status_badge"):
            if not is_active:
                self.deposit_status_badge.setText(self.tr("Disattivata"))
                apply_status_pill_style(self.deposit_status_badge, "neutral", compact=True)
            elif is_auto:
                self.deposit_status_badge.setText(self.tr("Emissione Automatica"))
                apply_status_pill_style(self.deposit_status_badge, "warning", compact=True)
            else:
                self.deposit_status_badge.setText(self.tr("Modalità Assistita"))
                apply_status_pill_style(self.deposit_status_badge, "success", compact=True)

        if hasattr(self, "fiscal_guard_frame") and hasattr(self, "fiscal_mode_info_lbl"):
            target_obj_name = "pmsFiscalGuardWarn" if is_auto else "pmsFiscalGuardSafe"
            if self.fiscal_guard_frame.objectName() != target_obj_name:
                self.fiscal_guard_frame.setObjectName(target_obj_name)
                st = self.fiscal_guard_frame.style()
                if st is not None:
                    st.unpolish(self.fiscal_guard_frame)
                    st.polish(self.fiscal_guard_frame)
            if is_auto:
                self.fiscal_mode_info_lbl.setText(
                    self.tr(
                        "Emissione diretta attiva: verrà registrata esclusivamente una Caparra Confirmatoria "
                        "(Non Fiscale — mai fatture o ricevute fiscali) previa conferma esplicita."
                    )
                )
                self.fiscal_mode_info_lbl.setStyleSheet("color: #92400E; font-size: 11.5px; font-weight: 600;")
            else:
                self.fiscal_mode_info_lbl.setText(
                    self.tr(
                        "Tutela fiscale attiva: prepara la Caparra Confirmatoria (Non Fiscale) in modalità "
                        "assistita senza emettere fatture o ricevute."
                    )
                )
                self.fiscal_mode_info_lbl.setStyleSheet("color: #475569; font-size: 11.5px;")

    # ------------------------------------------------------------------
    # Right Column — Card C: Modalità Prenotazione & Opzioni
    # ------------------------------------------------------------------

    def _build_options_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card Modalità Prenotazione (Opzione, Gruppo e Opzioni Tecniche) (`_build_options_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna destra.
        """
        card, body = make_section_card(
            self.tr("Modalità Prenotazione e Opzioni"),
            accent_color="#0369A1",
        )

        self.is_optioned_cb = QCheckBox(self.tr("Inserisci come Prenotazione Opzionata"))
        self.is_optioned_cb.setChecked(bool(self.request.is_optioned))
        self.is_optioned_cb.setStyleSheet("color: #0369A1; font-weight: 700;")
        body.addWidget(self.is_optioned_cb)

        self.opt_dt_container = QFrame()
        self.opt_dt_container.setObjectName("pmsSubCard")
        opt_grid = QGridLayout(self.opt_dt_container)
        opt_grid.setContentsMargins(10, 8, 10, 8)
        opt_grid.setHorizontalSpacing(10)

        self.opt_date_edit = QDateEdit()
        install_wheel_guard(self.opt_date_edit, self._wheel_guard)
        self.opt_date_edit.setCalendarPopup(True)
        self.opt_date_edit.setDisplayFormat("dd/MM/yyyy")
        if self.request.option_expiration_date:
            d = self.request.option_expiration_date
            self.opt_date_edit.setDate(QDate(d.year, d.month, d.day))
        else:
            self.opt_date_edit.setDate(QDate.currentDate().addDays(3))
        self.opt_date_edit.setEnabled(bool(self.request.is_optioned))

        self.opt_time_edit = QLineEdit(self.request.option_expiration_time or "18:00")
        self.opt_time_edit.setPlaceholderText("HH:MM")
        self.opt_time_edit.setEnabled(bool(self.request.is_optioned))

        opt_grid.addWidget(make_field_block(self.tr("Scadenza Opzione"), self.opt_date_edit), 0, 0)
        opt_grid.addWidget(make_field_block(self.tr("Ora Rilascio (24h)"), self.opt_time_edit), 0, 1)
        opt_grid.setColumnStretch(0, 3)
        opt_grid.setColumnStretch(1, 2)
        self.opt_dt_container.setVisible(bool(self.request.is_optioned))
        body.addWidget(self.opt_dt_container)

        # Opzione Gruppo (visibile solo se prenotazione di gruppo)
        self.group_row_container = QFrame()
        self.group_row_container.setObjectName("pmsSubCard")
        grp_vbox = QVBoxLayout(self.group_row_container)
        grp_vbox.setContentsMargins(10, 8, 10, 8)
        grp_vbox.setSpacing(6)

        self.is_group_cb = QCheckBox(self.tr("Prenotazione di Gruppo (isGroup su TeamSystem)"))
        self.is_group_cb.setChecked(bool(getattr(self.request, "is_group", False)))
        self.is_group_cb.setStyleSheet("color: #6B21A8; font-weight: 700;")
        grp_vbox.addWidget(self.is_group_cb)

        self.group_name_edit = QLineEdit(
            str(getattr(self.request, "group_name", None) or self.request.pms_customer_full_name or "")
        )
        self.group_name_edit.setPlaceholderText(self.tr("Denominazione gruppo su TeamSystem PMS"))
        self.group_name_edit.setEnabled(self.is_group_cb.isChecked())
        self.is_group_cb.toggled.connect(self._on_group_toggled)
        self.group_name_edit.textChanged.connect(lambda _t: self._refresh_live_summary())
        grp_vbox.addWidget(make_field_block(self.tr("Nome Gruppo"), self.group_name_edit))

        self.group_row_container.setVisible(bool(getattr(self.request, "is_group", False)))
        body.addWidget(self.group_row_container)

        # Divulgazione progressiva: Opzioni tecniche (Mostra browser Chromium)
        show_browser_init = not self.initial_headless
        self.tech_options_toggle_btn = _configure_non_default_button(QPushButton())
        self.tech_options_toggle_btn.setObjectName("disclosureToggle")
        self.tech_options_toggle_btn.setCheckable(True)
        self.tech_options_toggle_btn.setChecked(show_browser_init)
        self.tech_options_toggle_btn.toggled.connect(self._on_toggle_tech_options)
        body.addWidget(self.tech_options_toggle_btn)

        self.tech_options_container = QWidget()
        self.tech_options_container.setObjectName("pmsTransparentBox")
        tech_lay = QVBoxLayout(self.tech_options_container)
        tech_lay.setContentsMargins(6, 2, 0, 0)

        self.show_browser_cb = QCheckBox(self.tr("Mostra finestra del browser durante l'inserimento"))
        self.show_browser_cb.setToolTip(
            self.tr("Mostra la finestra di Chromium durante l'eventuale fallback visivo o per debug")
        )
        self.show_browser_cb.setChecked(show_browser_init)
        tech_lay.addWidget(self.show_browser_cb)
        self.tech_options_container.setVisible(show_browser_init)
        self._update_tech_options_toggle_text()
        body.addWidget(self.tech_options_container)

        self.is_optioned_cb.toggled.connect(self._on_option_settings_changed)
        self.opt_date_edit.dateChanged.connect(lambda _d: self._on_option_settings_changed())
        self.opt_time_edit.textChanged.connect(lambda _t: self._on_option_settings_changed())

        parent_layout.addWidget(card)

    def _on_group_toggled(self, checked: bool) -> None:
        """Abilita o disabilita il campo nome gruppo e aggiorna l'anteprima (`_on_group_toggled`).

        Args:
            checked (bool): Stato della checkbox `is_group_cb`.
        """
        if hasattr(self, "group_name_edit"):
            self.group_name_edit.setEnabled(bool(checked))
        self._refresh_live_summary()

    def _on_toggle_tech_options(self, checked: bool) -> None:
        """Mostra o nasconde le opzioni tecniche di automazione (`_on_toggle_tech_options`).

        Args:
            checked (bool): `True` per mostrare le opzioni tecniche.
        """
        if hasattr(self, "tech_options_container"):
            self.tech_options_container.setVisible(bool(checked))
        self._update_tech_options_toggle_text()

    def _update_tech_options_toggle_text(self) -> None:
        """Aggiorna il testo del pulsante di divulgazione opzioni tecniche (`_update_tech_options_toggle_text`)."""
        btn = getattr(self, "tech_options_toggle_btn", None)
        if btn is None:
            return
        arrow = "▾" if btn.isChecked() else "▸"
        btn.setText(f"{arrow} {self.tr('Opzioni tecniche automazione')}")

    # ------------------------------------------------------------------
    # Right Column — Card D: Avanzamento Automazione PMS
    # ------------------------------------------------------------------

    def _build_progress_card(self, parent_layout: QVBoxLayout) -> None:
        """Costruisce la card compatta Avanzamento Automazione con registro dettagliato a divulgazione progressiva (`_build_progress_card`).

        Args:
            parent_layout (QVBoxLayout): Layout verticale della colonna destra.
        """
        self.elapsed_lbl = QLabel("00:00")
        self.elapsed_lbl.setStyleSheet(
            "color: #334155; background-color: #F1F5F9; border: 1px solid #CBD5E1; "
            "border-radius: 6px; padding: 2px 8px; font-family: Consolas, monospace; "
            "font-weight: 700; font-size: 12px;"
        )

        card, body = make_section_card(
            self.tr("Avanzamento Automazione PMS"),
            accent_color="#0284C7",
            header_actions=[self.elapsed_lbl],
        )

        self.current_step_lbl = QLabel(
            self.tr("Pronto per l'inserimento. Verifica i dati e premi il pulsante verde in basso.")
        )
        self.current_step_lbl.setWordWrap(True)
        self.current_step_lbl.setStyleSheet("color: #334155; font-weight: 600; font-size: 12.5px;")
        body.addWidget(self.current_step_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, self._compute_estimated_steps())
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%v / %m fasi (%p%)")
        self._set_progress_bar_color("#0284C7")
        body.addWidget(self.progress_bar)

        self.log_toggle_btn = _configure_non_default_button(QPushButton())
        self.log_toggle_btn.setObjectName("disclosureToggle")
        self.log_toggle_btn.setCheckable(True)
        self.log_toggle_btn.setChecked(False)
        self.log_toggle_btn.toggled.connect(self._on_toggle_step_log)
        body.addWidget(self.log_toggle_btn)

        self.step_log = QPlainTextEdit()
        self.step_log.setObjectName("pmsStepLog")
        self.step_log.setReadOnly(True)
        self.step_log.setMinimumHeight(130)
        self.step_log.setMaximumHeight(220)
        self.step_log.setPlaceholderText(
            self.tr("Il registro dettagliato delle operazioni sul PMS apparirà qui in tempo reale...")
        )
        self.step_log.setVisible(False)
        self._update_log_toggle_text()
        body.addWidget(self.step_log)

        parent_layout.addWidget(card)

    def _on_toggle_step_log(self, checked: bool) -> None:
        """Mostra o nasconde il registro testuale live delle operazioni PMS (`_on_toggle_step_log`).

        Args:
            checked (bool): `True` per rendere visibile `step_log`.
        """
        if hasattr(self, "step_log"):
            self.step_log.setVisible(bool(checked))
        self._update_log_toggle_text()

    def _update_log_toggle_text(self) -> None:
        """Aggiorna il testo del pulsante di espansione del registro operativo (`_update_log_toggle_text`)."""
        btn = getattr(self, "log_toggle_btn", None)
        if btn is None:
            return
        arrow = "▾" if btn.isChecked() else "▸"
        btn.setText(
            f"{arrow} {self.tr('Nascondi registro dettagliato')}"
            if btn.isChecked()
            else f"{arrow} {self.tr('Mostra registro dettagliato')}"
        )

    # ------------------------------------------------------------------
    # Fixed Footer Bar
    # ------------------------------------------------------------------

    def _build_footer_bar(self, root: QVBoxLayout) -> None:
        """Costruisce la barra azioni fissa inferiore con stato pre-invio e pulsanti primari (`_build_footer_bar`).

        Args:
            root (QVBoxLayout): Layout radice del dialogo.
        """
        footer = QFrame()
        footer.setObjectName("pmsFooterBar")
        f_lay = QHBoxLayout(footer)
        f_lay.setContentsMargins(18, 10, 18, 10)
        f_lay.setSpacing(12)

        self.preflight_status_lbl = QLabel()
        self.preflight_status_lbl.setWordWrap(False)
        apply_status_pill_style(self.preflight_status_lbl, "success")
        f_lay.addWidget(self.preflight_status_lbl, 0, Qt.AlignmentFlag.AlignVCenter)
        f_lay.addStretch(1)

        self.close_btn = _configure_non_default_button(QPushButton(self.tr("Annulla")))
        self.close_btn.setObjectName("ghostAction")
        self.close_btn.setMinimumWidth(104)
        self.close_btn.clicked.connect(self.reject)
        f_lay.addWidget(self.close_btn)

        if self.request.is_optioned:
            init_btn_txt = self.tr("Inserisci in PMS come Opzione")
        elif self.request.convert_existing_option:
            init_btn_txt = self.tr("Converti Opzione in Confermata nel PMS")
        else:
            init_btn_txt = self.tr("Avvia Inserimento in PMS")

        self.start_btn = _configure_non_default_button(QPushButton(init_btn_txt))
        self.start_btn.setObjectName("primaryCta")
        self.start_btn.setIcon(QIcon(resource_path("assets/icons/check.svg")))
        self.start_btn.setToolTip(self.tr("Avvia l'invio controllato verso TeamSystem PMS (Ctrl+Invio)"))
        self.start_btn.clicked.connect(self.start_insertion)

        conv_cb = getattr(self, "convert_option_cb", None)
        if conv_cb is not None:
            def _on_conv_toggled(checked: bool) -> None:
                if checked:
                    self.start_btn.setText(self.tr("Converti Opzione in Confermata nel PMS"))
                    if hasattr(self, "attach_existing_cb"):
                        self.attach_existing_cb.setChecked(False)
                        self.attach_existing_cb.setEnabled(False)
                    if hasattr(self, "attach_pms_code_edit"):
                        self.attach_pms_code_edit.setEnabled(False)
                else:
                    self.start_btn.setText(self.tr("Inserisci Nuova Prenotazione in PMS"))
                    if hasattr(self, "attach_existing_cb"):
                        self.attach_existing_cb.setEnabled(True)
                self._run_live_validation()

            conv_cb.toggled.connect(_on_conv_toggled)

        f_lay.addWidget(self.start_btn)
        root.addWidget(footer)

    # ------------------------------------------------------------------
    # Live Validation & Pre-flight Feedback
    # ------------------------------------------------------------------

    def _on_party_or_billing_changed(self) -> None:
        """Sincronizza anteprima folio live e validazione inline al variare di anagrafiche o fatturazione (`_on_party_or_billing_changed`)."""
        if not self._ui_ready:
            return
        self._refresh_live_summary()
        self._run_live_validation()

    def _run_live_validation(self) -> list[str]:
        """Valida in tempo reale i campi principali applicando stati visivi inline e aggiornando la barra pre-invio (`_run_live_validation`).

        Returns:
            list[str]: Elenco dei messaggi di anomalia attualmente rilevati (vuoto se tutto valido).
        """
        issues: list[str] = []

        # 1. Ospite principale separato
        if hasattr(self, "booker_differs_cb"):
            mg_missing = False
            if self.booker_differs_cb.isChecked():
                has_id = bool(self._selected_main_guest_id.strip())
                fn_ok = bool(self.main_guest_first_name_edit.text().strip())
                ln_ok = bool(self.main_guest_last_name_edit.text().strip())
                if not has_id and not (fn_ok and ln_ok):
                    mg_missing = True
                    apply_field_validation_state(self.main_guest_first_name_edit, "normal" if fn_ok else "warning")
                    apply_field_validation_state(self.main_guest_last_name_edit, "normal" if ln_ok else "warning")
                    issues.append(self.tr("Inserisci Nome e Cognome dell'ospite principale"))
                else:
                    apply_field_validation_state(self.main_guest_first_name_edit, "normal")
                    apply_field_validation_state(self.main_guest_last_name_edit, "normal")
            else:
                apply_field_validation_state(self.main_guest_first_name_edit, "normal")
                apply_field_validation_state(self.main_guest_last_name_edit, "normal")
            if hasattr(self, "main_guest_validation_lbl"):
                self.main_guest_validation_lbl.setVisible(mg_missing)
                if mg_missing:
                    self.main_guest_validation_lbl.setText(
                        self.tr("Inserisci sia Nome che Cognome dell'ospite effettivo oppure disattiva la spunta.")
                    )

        # 2. Codice SDI fatturazione
        if hasattr(self, "billing_sdi_edit"):
            raw_sdi = self.billing_sdi_edit.text().strip().upper()
            billing_on = bool(hasattr(self, "enable_billing_cb") and self.enable_billing_cb.isChecked())
            if billing_on and raw_sdi:
                if _SDI_REGEX.match(raw_sdi):
                    apply_field_validation_state(self.billing_sdi_edit, "valid")
                    self.billing_validation_lbl.setVisible(False)
                else:
                    apply_field_validation_state(self.billing_sdi_edit, "error")
                    msg_sdi = self.tr("Codice SDI non valido: sono richiesti 6 (PA) o 7 (privati) caratteri alfanumerici.")
                    self.billing_validation_lbl.setText(msg_sdi)
                    self.billing_validation_lbl.setVisible(True)
                    issues.append(self.tr("Codice SDI non valido (6-7 caratteri)"))
            else:
                apply_field_validation_state(self.billing_sdi_edit, "normal")
                if hasattr(self, "billing_validation_lbl"):
                    self.billing_validation_lbl.setVisible(False)

        # 3. Caparra confirmatoria attiva ma importo zero
        if hasattr(self, "register_deposit_cb") and hasattr(self, "deposit_amount_spin"):
            is_opt = bool(hasattr(self, "is_optioned_cb") and self.is_optioned_cb.isChecked())
            dep_zero = bool((not is_opt) and self.register_deposit_cb.isChecked() and self.deposit_amount_spin.value() <= 0.0)
            apply_field_validation_state(self.deposit_amount_spin, "warning" if dep_zero else "normal")
            if hasattr(self, "deposit_validation_lbl"):
                self.deposit_validation_lbl.setVisible(dep_zero)
                if dep_zero:
                    self.deposit_validation_lbl.setText(
                        self.tr("Indica un importo maggiore di 0,00 € oppure disattiva la caparra.")
                    )
            if dep_zero:
                issues.append(self.tr("Importo caparra pari a 0,00 €"))

        # 4. Sale meeting: date/orari e codice PMS esistente
        for entry in getattr(self, "_meeting_row_widgets", ()):
            sd_q = entry["start_date_edit"].date()
            ed_q = entry["end_date_edit"].date()
            s_d = date(sd_q.year(), sd_q.month(), sd_q.day())
            e_d = date(ed_q.year(), ed_q.month(), ed_q.day())
            bad_dates = e_d < s_d
            apply_field_validation_state(entry["end_date_edit"], "error" if bad_dates else "normal")
            if bad_dates:
                issues.append(self.tr("Data fine sala precedente alla data inizio"))
            st_str = entry["start_time_edit"].time().toString("HH:mm")
            et_str = entry["end_time_edit"].time().toString("HH:mm")
            bad_times = False
            try:
                normalize_pms_time_range(st_str, et_str)
            except ValueError:
                bad_times = True
            apply_field_validation_state(entry["end_time_edit"], "error" if bad_times else "normal")
            if bad_times:
                issues.append(self.tr("Orario fine sala non valido"))

        if hasattr(self, "attach_existing_cb") and hasattr(self, "attach_pms_code_edit"):
            need_code = bool(self.attach_existing_cb.isChecked() and not self.attach_pms_code_edit.text().strip())
            apply_field_validation_state(self.attach_pms_code_edit, "warning" if need_code else "normal")
            if need_code:
                issues.append(self.tr("Inserisci il codice PMS esistente per collegare le sale"))

        # Aggiorna pillola footer
        if hasattr(self, "preflight_status_lbl"):
            if not issues:
                self.preflight_status_lbl.setText(
                    self.tr("Dati verificati · Pronto per l'inserimento in TeamSystem PMS")
                )
                apply_status_pill_style(self.preflight_status_lbl, "success")
            elif len(issues) == 1:
                self.preflight_status_lbl.setText(f"! {issues[0]}")
                apply_status_pill_style(self.preflight_status_lbl, "warning")
            else:
                self.preflight_status_lbl.setText(
                    self.tr("! {n} campi da verificare: {first}").format(n=len(issues), first=issues[0])
                )
                apply_status_pill_style(self.preflight_status_lbl, "warning")

        return issues

    # ------------------------------------------------------------------
    # Status Indicator, Option Settings & Progress Estimation
    # ------------------------------------------------------------------

    def _compute_estimated_steps(self) -> int:
        """Calcola il numero stimato di fasi per l'automazione PMS (`_compute_estimated_steps`).

        Returns:
            int: Numero totale di fasi stimate.
        """
        has_rn = self._has_active_room_notes() or self._has_active_meeting_notes()
        is_opt = (
            self.is_optioned_cb.isChecked()
            if hasattr(self, "is_optioned_cb")
            else bool(self.request.is_optioned)
        )
        reg_dep_cb = getattr(self, "register_deposit_cb", None)
        reg_dep = (
            reg_dep_cb.isChecked()
            if reg_dep_cb is not None
            else bool(self.request.register_deposit)
        )
        dep_spin = getattr(self, "deposit_amount_spin", None)
        if dep_spin is not None:
            dep_amount = float(dep_spin.value())
        else:
            dep_amount = float(getattr(self.request, "effective_deposit_amount", 0.0) or 0.0)
        has_dep = bool(not is_opt and reg_dep and dep_amount > 0)
        has_charges = bool(self.get_selected_bill_charges())
        return TOTAL_PMS_STEPS + (1 if has_rn else 0) + (1 if has_dep else 0) + (1 if has_charges else 0)

    def _update_estimated_steps(self) -> None:
        """Aggiorna il massimo della progress bar quando non è in corso un inserimento (`_update_estimated_steps`)."""
        if hasattr(self, "progress_bar") and not self.is_running():
            self.progress_bar.setMaximum(self._compute_estimated_steps())

    def _apply_status_indicator_style(self, status_text: str) -> None:
        """Applica lo stile semantico WCAG alla combobox Stato Prenotazione (`_apply_status_indicator_style`).

        Args:
            status_text (str): Nome dello stato PMS selezionato.
        """
        if not hasattr(self, "status_indicator_combo"):
            return
        palette = {
            "Confermata": ("#DCFCE7", "#166534", "#16A34A"),
            "Opzionata": ("#FEF3C7", "#92400E", "#D97706"),
            "Cancellata": ("#FEE2E2", "#991B1B", "#DC2626"),
            "No Show": ("#F1F5F9", "#334155", "#64748B"),
        }
        bg, fg, border = palette.get(status_text, ("#F8FAFC", "#334155", "#CBD5E1"))
        self.status_indicator_combo.setStyleSheet(
            f"QComboBox {{ background-color: {bg}; color: {fg}; border: 1.5px solid {border}; "
            f"border-radius: 7px; padding: 4px 12px; font-weight: 700; font-size: 12.5px; }}"
        )

    def _on_status_indicator_changed(self, status_text: str) -> None:
        """Sincronizza la spunta Opzione quando l'operatore cambia lo stato prenotazione dall'header (`_on_status_indicator_changed`).

        Args:
            status_text (str): Stato selezionato dall'operatore.
        """
        self._apply_status_indicator_style(status_text)
        if hasattr(self, "is_optioned_cb"):
            if status_text == "Opzionata" and not self.is_optioned_cb.isChecked():
                self.is_optioned_cb.setChecked(True)
            elif status_text == "Confermata" and self.is_optioned_cb.isChecked():
                self.is_optioned_cb.setChecked(False)

    def _on_option_settings_changed(self, *_args: Any) -> None:
        """Aggiorna scadenza opzione, tutela fiscale caparra, note rilascio e pulsante invio (`_on_option_settings_changed`).

        Args:
            *_args (Any): Argomenti del segnale Qt.
        """
        is_opt = self.is_optioned_cb.isChecked() if hasattr(self, "is_optioned_cb") else False
        if hasattr(self, "opt_dt_container"):
            self.opt_dt_container.setVisible(is_opt)
        if hasattr(self, "opt_date_edit"):
            self.opt_date_edit.setEnabled(is_opt)
        if hasattr(self, "opt_time_edit"):
            self.opt_time_edit.setEnabled(is_opt)
        if hasattr(self, "deposit_row_container"):
            self.deposit_row_container.setVisible(not is_opt)
        reg_dep_cb = getattr(self, "register_deposit_cb", None)
        if reg_dep_cb is not None:
            reg_dep_cb.setEnabled(not is_opt)
            if is_opt:
                reg_dep_cb.setChecked(False)
        dep_active = bool((not is_opt) and reg_dep_cb is not None and reg_dep_cb.isChecked())
        for attr_name in (
            "deposit_amount_spin",
            "deposit_payment_method_combo",
            "refresh_payment_methods_btn",
            "auto_emit_deposit_cb",
        ):
            w = getattr(self, attr_name, None)
            if w is not None:
                w.setEnabled(dep_active)

        if hasattr(self, "status_indicator_combo"):
            target_status = "Opzionata" if is_opt else "Confermata"
            if self.status_indicator_combo.currentText() in ("Opzionata", "Confermata"):
                self.status_indicator_combo.blockSignals(True)
                idx_st = self.status_indicator_combo.findData(target_status)
                if idx_st >= 0:
                    self.status_indicator_combo.setCurrentIndex(idx_st)
                self._apply_status_indicator_style(target_status)
                self.status_indicator_combo.blockSignals(False)

        if hasattr(self, "start_btn") and getattr(self, "convert_option_cb", None) is None:
            if is_opt:
                self.start_btn.setText(self.tr("Inserisci in PMS come Opzione"))
            else:
                self.start_btn.setText(self.tr("Avvia Inserimento in PMS"))

        if hasattr(self, "note_edit") and hasattr(self, "opt_date_edit"):
            qd = self.opt_date_edit.date()
            exp_date = date(qd.year(), qd.month(), qd.day())
            exp_time = self.opt_time_edit.text().strip() if hasattr(self, "opt_time_edit") else "18:00"
            current_note = self.note_edit.toPlainText()
            updated_note = apply_option_release_statement_to_note(
                current_note,
                is_optioned=is_opt,
                expiration_date=exp_date,
                expiration_time=exp_time or "18:00",
                template=self._option_release_note_template,
            )
            if updated_note != current_note:
                self.note_edit.setPlainText(updated_note)

        self._update_estimated_steps()
        if self._ui_ready:
            self._run_live_validation()

    # ------------------------------------------------------------------
    # Layer 1 Async Helpers — Payment Methods, Tags, Customers, Meetings
    # ------------------------------------------------------------------

    @staticmethod
    def _infer_payment_method_hint_from_note(note_text: str) -> Optional[str]:
        """Deduce un eventuale suggerimento di modalità di pagamento PMS dalle note prenotazione (`_infer_payment_method_hint_from_note`).

        Args:
            note_text (str): Testo delle note prenotazione.

        Returns:
            Optional[str]: Nome modalità suggerita oppure `None`.
        """
        low = (note_text or "").lower()
        if not low:
            return None
        if any(kw in low for kw in ("bonifico", "bank transfer", "iban", "sepa")):
            return "Bonifico Bancario"
        if any(kw in low for kw in ("contanti", "cash")):
            return "Contanti"
        if any(kw in low for kw in ("assegno", "cheque")):
            return "Assegno"
        if "american express" in low or "amex" in low:
            return "Amexo"
        if "visa" in low:
            return "Visa"
        if any(kw in low for kw in ("bancomat", "maestro", "v-pay", "vpay")):
            return "Bancomat"
        if "mastercard" in low:
            return "Mastercard"
        return None

    def _on_deposit_payment_method_changed(self, _index: int) -> None:
        """Registra la scelta manuale della modalità di pagamento caparra (`_on_deposit_payment_method_changed`).

        Args:
            _index (int): Indice selezionato nella `QComboBox`.
        """
        self._user_edited_payment_method = True
        self._update_payment_source_hint()

    def _update_payment_source_hint(self) -> None:
        """Aggiorna la dicitura di provenienza della modalità di pagamento caparra (`_update_payment_source_hint`)."""
        lbl = getattr(self, "deposit_payment_source_lbl", None)
        if lbl is None:
            return
        live_tag = self.tr(" (elenco PMS live)") if self._pms_payment_methods_loaded_live else ""
        if self.request.payment_card_circuit:
            if self._user_edited_payment_method:
                sel_name, _sel_id = self.selected_deposit_payment_method()
                lbl.setText(
                    self.tr("Modalità manuale selezionata: {method}{live}").format(
                        method=sel_name or "-",
                        live=live_tag,
                    )
                )
                lbl.setStyleSheet("color: #0369A1; font-size: 11.5px; font-weight: 600;")
            else:
                lbl.setText(
                    self.tr("Circuito rilevato da gateway: {circuit}{live}").format(
                        circuit=self.request.payment_card_circuit,
                        live=live_tag,
                    )
                )
                lbl.setStyleSheet("color: #166534; font-size: 11.5px; font-weight: 600;")
        else:
            lbl.setText(
                self.tr("Seleziona la modalità PMS utilizzata dall'ospite{live}").format(live=live_tag)
            )
            lbl.setStyleSheet("color: #92400E; font-size: 11.5px; font-weight: 600;")

    def _select_combo_method(self, target_id: Optional[str], target_name: Optional[str]) -> bool:
        """Seleziona nella combo la modalità corrispondente per ID, nome esatto o famiglia (`_select_combo_method`).

        Args:
            target_id (Optional[str]): Eventuale `paymentActiveId` PMS.
            target_name (Optional[str]): Eventuale nome modalità PMS.

        Returns:
            bool: `True` se è stata trovata una voce compatibile.
        """
        combo = getattr(self, "deposit_payment_method_combo", None)
        if combo is None or combo.count() == 0:
            return False
        clean_id = str(target_id or "").strip()
        clean_name = str(target_name or "").strip()
        if clean_id:
            for idx in range(combo.count()):
                data = combo.itemData(idx) or {}
                if isinstance(data, dict) and str(data.get("id") or "").strip() == clean_id:
                    combo.setCurrentIndex(idx)
                    return True
        if clean_name:
            low = clean_name.lower()
            for idx in range(combo.count()):
                data = combo.itemData(idx) or {}
                item_name = str(data.get("name") or combo.itemText(idx) or "").strip().lower()
                if item_name == low:
                    combo.setCurrentIndex(idx)
                    return True
            if len(low) >= 4:
                for idx in range(combo.count()):
                    data = combo.itemData(idx) or {}
                    item_name = str(data.get("name") or combo.itemText(idx) or "").strip().lower()
                    if low in item_name or (len(item_name) >= 4 and item_name in low):
                        combo.setCurrentIndex(idx)
                        return True
            family_stems = (
                ("bonifico", "BANK_TRANSFER"),
                ("contant", "CASH"),
                ("assegn", "CHECK"),
                ("amex", "AMEX"),
                ("master", "MASTERCARD"),
                ("visa", "VISA"),
                ("bancomat", "DEBIT_CARD"),
                ("carta di credito", "CREDIT_CARD"),
            )
            for stem, pt_code in family_stems:
                if stem in low:
                    for idx in range(combo.count()):
                        data = combo.itemData(idx) or {}
                        item_name = str(data.get("name") or combo.itemText(idx) or "").strip().lower()
                        item_code = str(data.get("payment_type_code") or "").strip().upper()
                        if item_code == pt_code or stem in item_name:
                            combo.setCurrentIndex(idx)
                            return True
        return False

    def _populate_payment_methods_combo(
        self,
        methods: list[dict[str, Any]],
        *,
        is_live: bool = False,
    ) -> None:
        """Popola la combobox delle modalità di pagamento PMS preservando la scelta utente (`_populate_payment_methods_combo`).

        Args:
            methods (list[dict[str, Any]]): Elenco di dizionari `{id, name, payment_type_code}`.
            is_live (bool): `True` se caricato in tempo reale dal PMS.
        """
        combo = getattr(self, "deposit_payment_method_combo", None)
        if combo is None:
            return
        prev_name, prev_id = self.selected_deposit_payment_method() if combo.count() > 0 else (None, None)

        normalized_items: list[dict[str, str]] = []
        seen_names: set[str] = set()
        for raw in (methods or []):
            if not isinstance(raw, dict):
                continue
            name = str(raw.get("name") or "").strip()
            if not name:
                continue
            key = name.casefold()
            if key in seen_names:
                continue
            seen_names.add(key)
            normalized_items.append(
                {
                    "id": str(raw.get("id") or "").strip(),
                    "name": name,
                    "payment_type_code": str(raw.get("payment_type_code") or "").strip().upper(),
                }
            )
        if not normalized_items:
            normalized_items = [
                {"id": "", "name": name, "payment_type_code": ""}
                for name in DEFAULT_PMS_PAYMENT_METHODS
            ]
            is_live = False

        req_method = str(getattr(self.request, "deposit_payment_method", None) or "").strip()
        req_method_id = str(getattr(self.request, "deposit_payment_method_id", None) or "").strip()
        if req_method and req_method.casefold() not in {it["name"].casefold() for it in normalized_items}:
            normalized_items.append({"id": req_method_id, "name": req_method, "payment_type_code": ""})

        combo.blockSignals(True)
        try:
            combo.clear()
            for item in normalized_items:
                combo.addItem(item["name"], item)

            selected = False
            if self._user_edited_payment_method and (prev_id or prev_name):
                selected = self._select_combo_method(prev_id, prev_name)
            if not selected and (req_method_id or req_method):
                selected = self._select_combo_method(req_method_id, req_method)
            if not selected and self.request.payment_card_circuit:
                mapped = map_circuit_to_teamsystem(self.request.payment_card_circuit)
                selected = self._select_combo_method(None, mapped)
            if not selected:
                note_hint = self._infer_payment_method_hint_from_note(self.request.reservation_note)
                if note_hint:
                    selected = self._select_combo_method(None, note_hint)
            if not selected:
                selected = (
                    self._select_combo_method(None, "Mastercard")
                    or self._select_combo_method(None, "Carta di Credito")
                )
            if not selected and combo.count() > 0:
                combo.setCurrentIndex(0)
        finally:
            combo.blockSignals(False)

        self._pms_payment_methods_loaded_live = bool(is_live)
        self._update_payment_source_hint()

    def selected_deposit_payment_method(self) -> tuple[Optional[str], Optional[str]]:
        """Restituisce nome e ID della modalità di pagamento PMS selezionata (`selected_deposit_payment_method`).

        Returns:
            tuple[Optional[str], Optional[str]]: Coppia `(deposit_payment_method, deposit_payment_method_id)`.
        """
        combo = getattr(self, "deposit_payment_method_combo", None)
        if combo is None or combo.count() == 0:
            return (
                getattr(self.request, "deposit_payment_method", None),
                getattr(self.request, "deposit_payment_method_id", None),
            )
        idx = combo.currentIndex()
        data = combo.itemData(idx) if idx >= 0 else None
        if isinstance(data, dict):
            name = str(data.get("name") or combo.currentText() or "").strip() or None
            pa_id = str(data.get("id") or "").strip() or None
            return name, pa_id
        text = str(combo.currentText() or "").strip() or None
        return text, None

    def _fetch_payment_methods_sync(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        """Interroga il servizio PMS in modalità Layer 1 per leggere le modalità di pagamento attive (`_fetch_payment_methods_sync`).

        Args:
            force_refresh (bool): Se `True`, ignora eventuali cache lato Server.

        Returns:
            list[dict[str, Any]]: Elenco modalità di pagamento PMS oppure lista vuota.
        """
        try:
            if hasattr(self.pms_service, "get_payment_methods"):
                return list(
                    self.pms_service.get_payment_methods(
                        force_refresh=force_refresh,
                        unattended=True,
                        layer1_only=True,
                    )
                    or []
                )
            if hasattr(self.pms_service, "get_active_payment_methods"):
                return list(
                    self.pms_service.get_active_payment_methods(
                        force_refresh=force_refresh,
                        allow_browser_refresh=False,
                    )
                    or []
                )
            if hasattr(self.pms_service, "as_pms_client"):
                client = self.pms_service.as_pms_client(headless_override=True)
                fetch_fn = getattr(client, "fetch_active_payment_methods", None)
                if callable(fetch_fn):
                    return list(
                        fetch_fn(
                            force_refresh=force_refresh,
                            unattended=True,
                            allow_browser_refresh=False,
                        )
                        or []
                    )
        except Exception:
            return []
        return []

    def _on_payment_methods_loaded(self, methods: Any) -> None:
        """Applica nella combobox le modalità di pagamento PMS caricate in background (`_on_payment_methods_loaded`).

        Args:
            methods (Any): Lista di modalità restituita dal worker.
        """
        self._payment_methods_worker = None
        btn = getattr(self, "refresh_payment_methods_btn", None)
        if btn is not None:
            is_opt = self.is_optioned_cb.isChecked() if hasattr(self, "is_optioned_cb") else False
            reg_dep_cb = getattr(self, "register_deposit_cb", None)
            btn.setEnabled(
                bool((not self.is_running()) and (not is_opt) and reg_dep_cb is not None and reg_dep_cb.isChecked())
            )
            btn.setText("↻")
        if isinstance(methods, list) and methods:
            self._populate_payment_methods_combo(methods, is_live=True)

    def _load_pms_payment_methods_async(self, *, force_refresh: bool = False) -> None:
        """Avvia il caricamento asincrono Layer 1 delle modalità di pagamento PMS (`_load_pms_payment_methods_async`).

        Args:
            force_refresh (bool): Se `True`, richiede l'aggiornamento live.
        """
        if self._payment_methods_worker is not None and self._payment_methods_worker.isRunning():
            return
        btn = getattr(self, "refresh_payment_methods_btn", None)
        if btn is not None:
            btn.setEnabled(False)
            btn.setText("…")
        worker = create_background_task(
            lambda: self._fetch_payment_methods_sync(force_refresh=force_refresh),
            error_fallback=lambda _exc: [],
            parent=self,
        )
        worker.result_ready.connect(self._on_payment_methods_loaded)
        worker.finished.connect(worker.deleteLater)
        self._payment_methods_worker = worker
        worker.start()

    def refresh_pms_payment_methods(self) -> None:
        """Ricarica esplicitamente le modalità di pagamento attive dal PMS via Layer 1 (`refresh_pms_payment_methods`)."""
        if not self._run_async:
            methods = self._fetch_payment_methods_sync(force_refresh=True)
            self._on_payment_methods_loaded(methods)
            return
        self._load_pms_payment_methods_async(force_refresh=True)

    def _get_selected_tag_ids(self) -> list[str]:
        """Restituisce gli ID dei Tag PMS spuntati nella lista multi-selezione (`_get_selected_tag_ids`).

        Returns:
            list[str]: Elenco ordinato di `Tag.id` selezionati.
        """
        lw = getattr(self, "tags_list_widget", None)
        if lw is None:
            return [str(t).strip() for t in (getattr(self.request, "tags_ids", ()) or ()) if str(t or "").strip()]
        out: list[str] = []
        for idx in range(lw.count()):
            item = lw.item(idx)
            if item is not None and item.checkState() == Qt.CheckState.Checked:
                tid = str(item.data(Qt.ItemDataRole.UserRole) or "").strip()
                if tid:
                    out.append(tid)
        return out

    def _clear_company_selection(self) -> None:
        """Scollega e svuota l'azienda selezionata (`_clear_company_selection`)."""
        self._selected_company_id = ""
        if hasattr(self, "company_name_edit"):
            self.company_name_edit.clear()
        self._update_party_link_badges()
        self._on_party_or_billing_changed()

    def _clear_agency_selection(self) -> None:
        """Scollega e svuota l'agenzia/TO selezionata (`_clear_agency_selection`)."""
        self._selected_agency_id = ""
        if hasattr(self, "agency_name_edit"):
            self.agency_name_edit.clear()
        if hasattr(self, "agency_iata_edit"):
            self.agency_iata_edit.clear()
        self._update_party_link_badges()
        self._on_party_or_billing_changed()

    def _fetch_reservation_metadata_sync(self, *, force_refresh: bool = False) -> dict[str, Any]:
        """Interroga il Server HTTP via Layer 1 per leggere i Tag prenotazione PMS (`_fetch_reservation_metadata_sync`).

        Args:
            force_refresh (bool): Se `True`, forza il ricaricamento live bypassando la cache.

        Returns:
            dict[str, Any]: Dizionario con elenco `tags`.
        """
        try:
            if hasattr(self.pms_service, "get_reservation_metadata"):
                res = self.pms_service.get_reservation_metadata(
                    force_refresh=force_refresh,
                    unattended=True,
                    layer1_only=True,
                )
                if isinstance(res, dict):
                    return res
            if hasattr(self.pms_service, "as_pms_client"):
                client = self.pms_service.as_pms_client(headless_override=True)
                fn = getattr(client, "fetch_pms_reservation_metadata", None)
                if callable(fn):
                    res = fn(force_refresh=force_refresh, unattended=True, allow_browser_refresh=False)
                    if isinstance(res, dict):
                        return res
        except Exception:
            return {"ok": False, "tags": []}
        return {"ok": False, "tags": []}

    def _populate_reservation_metadata_controls(self, payload: dict[str, Any]) -> None:
        """Popola la lista dei Tag PMS preservando le selezioni correnti (`_populate_reservation_metadata_controls`).

        Args:
            payload (dict[str, Any]): Dizionario contenente la lista `tags`.
        """
        tags_raw = [tg for tg in (payload.get("tags") or []) if isinstance(tg, dict)]
        if tags_raw:
            self._pms_tags = tags_raw

        if hasattr(self, "tags_list_widget"):
            lw: QListWidget = self.tags_list_widget
            checked_ids = set(self._get_selected_tag_ids())
            lw.blockSignals(True)
            try:
                lw.clear()
                seen_ids: set[str] = set()
                for tg in tags_raw:
                    t_id = str(tg.get("id") or "").strip()
                    t_lbl = str(tg.get("label") or t_id).strip()
                    if not t_id or t_id in seen_ids:
                        continue
                    seen_ids.add(t_id)
                    item = QListWidgetItem(t_lbl)
                    item.setData(Qt.ItemDataRole.UserRole, t_id)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(
                        Qt.CheckState.Checked if t_id in checked_ids else Qt.CheckState.Unchecked
                    )
                    lw.addItem(item)
                for orphan_id in sorted(checked_ids - seen_ids):
                    item = QListWidgetItem(orphan_id)
                    item.setData(Qt.ItemDataRole.UserRole, orphan_id)
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                    item.setCheckState(Qt.CheckState.Checked)
                    lw.addItem(item)
            finally:
                lw.blockSignals(False)
            if hasattr(self, "tags_row_widget"):
                self.tags_row_widget.setVisible(lw.count() > 0)

    def _on_reservation_metadata_loaded(self, payload: Any) -> None:
        """Applica i Tag PMS caricati in background (`_on_reservation_metadata_loaded`).

        Args:
            payload (Any): Dizionario restituito dal worker Layer 1.
        """
        self._metadata_worker = None
        btn = getattr(self, "refresh_metadata_btn", None)
        if btn is not None:
            btn.setEnabled(not self.is_running())
            btn.setText(self.tr("↻ Tag PMS"))
        if isinstance(payload, dict):
            self._populate_reservation_metadata_controls(payload)

    def _load_pms_reservation_metadata_async(self, *, force_refresh: bool = False) -> None:
        """Avvia il caricamento asincrono Layer 1 dei Tag PMS (`_load_pms_reservation_metadata_async`).

        Args:
            force_refresh (bool): Se `True`, forza il ricaricamento live.
        """
        if self._metadata_worker is not None and self._metadata_worker.isRunning():
            return
        btn = getattr(self, "refresh_metadata_btn", None)
        if btn is not None:
            btn.setEnabled(False)
            btn.setText(self.tr("… Tag"))
        worker = create_background_task(
            lambda: self._fetch_reservation_metadata_sync(force_refresh=force_refresh),
            error_fallback=lambda _exc: {"ok": False, "tags": []},
            parent=self,
        )
        worker.result_ready.connect(self._on_reservation_metadata_loaded)
        worker.finished.connect(worker.deleteLater)
        self._metadata_worker = worker
        worker.start()

    def refresh_pms_reservation_metadata(self) -> None:
        """Ricarica esplicitamente i Tag prenotazione dal PMS via Layer 1 (`refresh_pms_reservation_metadata`)."""
        if not self._run_async:
            payload = self._fetch_reservation_metadata_sync(force_refresh=True)
            self._on_reservation_metadata_loaded(payload)
            return
        self._load_pms_reservation_metadata_async(force_refresh=True)

    def _search_pms_customers_sync(self, query_text: str, customer_type: str) -> dict[str, Any]:
        """Esegue la ricerca sincrona di anagrafiche clienti/aziende/agenzie sul PMS (`_search_pms_customers_sync`).

        Args:
            query_text (str): Testo di ricerca.
            customer_type (str): `'COMPANY'` oppure `'PERSON'`.

        Returns:
            dict[str, Any]: Risposta con elenco `customers`.
        """
        try:
            if hasattr(self.pms_service, "search_customers"):
                res = self.pms_service.search_customers(
                    query_text,
                    customer_type=customer_type,
                    limit=15,
                    unattended=True,
                    layer1_only=True,
                )
                if isinstance(res, dict):
                    return res
            if hasattr(self.pms_service, "as_pms_client"):
                client = self.pms_service.as_pms_client(headless_override=True)
                fn = getattr(client, "search_pms_customers", None)
                if callable(fn):
                    res = fn(
                        query_text,
                        customer_type=customer_type,
                        limit=15,
                        unattended=True,
                        allow_browser_refresh=False,
                    )
                    if isinstance(res, dict):
                        return res
        except Exception as exc:
            return {"ok": False, "customers": [], "warning": str(exc)}
        return {"ok": False, "customers": [], "warning": self.tr("Servizio ricerca anagrafiche non disponibile.")}

    def _apply_selected_pms_customer(self, role: str, rec: dict[str, Any]) -> None:
        """Applica un'anagrafica trovata su TeamSystem al ruolo scelto e precompila i dati di fatturazione (`_apply_selected_pms_customer`).

        Args:
            role (str): `'COMPANY'`, `'AGENCY'` oppure `'PERSON'`.
            rec (dict[str, Any]): Record anagrafico normalizzato da `search_customers`.
        """
        cid = str(rec.get("id") or "").strip()
        cname = str(rec.get("name") or "").strip()
        if role == "PERSON":
            self._selected_main_guest_id = cid
            fn = str(rec.get("first_name") or "").strip()
            ln = str(rec.get("last_name") or "").strip()
            if not (fn or ln) and cname:
                parts = cname.split(None, 1)
                ln = parts[0]
                fn = parts[1] if len(parts) > 1 else ""
            self.main_guest_first_name_edit.setText(fn)
            self.main_guest_last_name_edit.setText(ln)
            if rec.get("email"):
                self.main_guest_email_edit.setText(str(rec["email"]))
            if rec.get("phone"):
                self.main_guest_phone_edit.setText(str(rec["phone"]))
        elif role == "AGENCY":
            self._selected_agency_id = cid
            self.agency_name_edit.setText(cname)
            if rec.get("iata_code"):
                self.agency_iata_edit.setText(str(rec["iata_code"]))
        else:
            self._selected_company_id = cid
            self.company_name_edit.setText(cname)

        billing_prefilled = False
        if role in ("COMPANY", "AGENCY"):
            has_fiscal = any(
                str(rec.get(k) or "").strip()
                for k in ("vat_number", "fiscal_code", "sdi_code", "pec_email", "address", "city")
            )
            if has_fiscal and hasattr(self, "enable_billing_cb"):
                billing_prefilled = True
                self.enable_billing_cb.setChecked(True)
                idx_t = self.billing_target_combo.findData(role)
                if idx_t >= 0:
                    self.billing_target_combo.setCurrentIndex(idx_t)
                self.billing_name_edit.setText(cname)
                self.billing_vat_edit.setText(str(rec.get("vat_number") or ""))
                self.billing_cf_edit.setText(str(rec.get("fiscal_code") or ""))
                self.billing_sdi_edit.setText(str(rec.get("sdi_code") or ""))
                self.billing_pec_edit.setText(str(rec.get("pec_email") or ""))
                self.billing_email_edit.setText(str(rec.get("email") or ""))
                self.billing_phone_edit.setText(str(rec.get("phone") or ""))
                self.billing_address_edit.setText(str(rec.get("address") or ""))
                self.billing_postal_edit.setText(str(rec.get("postal_code") or ""))
                self.billing_city_edit.setText(str(rec.get("city") or ""))
                self.billing_province_edit.setText(str(rec.get("province") or ""))
                if rec.get("country_iso"):
                    self.billing_country_edit.setText(str(rec["country_iso"]))
                split_val = bool(rec.get("split_payment", False))
                phys_val = bool(rec.get("physical_person", False))
                self.billing_split_payment_cb.setChecked(split_val)
                self.billing_physical_person_cb.setChecked(phys_val)
                if split_val or phys_val:
                    self.fiscal_extras_toggle_btn.setChecked(True)

        if hasattr(self, "party_search_status_lbl"):
            extra_msg = (
                self.tr(" — dati di fatturazione precompilati automaticamente")
                if billing_prefilled
                else ""
            )
            self.party_search_status_lbl.setText(
                self.tr("Anagrafica PMS collegata: {name}{extra}").format(name=cname or cid, extra=extra_msg)
            )
            self.party_search_status_lbl.setStyleSheet("color: #166534; font-size: 12px; font-weight: 600;")
            self.party_search_status_lbl.setVisible(True)

        self._update_party_link_badges()
        self._update_billing_status_ui()
        self._on_party_or_billing_changed()

    def _on_pms_customer_search_done(self, role: str, payload: Any) -> None:
        """Presenta i risultati della ricerca anagrafiche PMS e applica la selezione (`_on_pms_customer_search_done`).

        Args:
            role (str): `'COMPANY'`, `'AGENCY'` oppure `'PERSON'`.
            payload (Any): Risposta dizionario con `customers` e `warning`.
        """
        self._customer_search_worker = None
        for btn_attr in ("search_company_btn", "search_agency_btn", "search_main_guest_btn"):
            b = getattr(self, btn_attr, None)
            if b is not None:
                b.setEnabled(not self.is_running())
        customers = list(payload.get("customers") or []) if isinstance(payload, dict) else []
        if not customers:
            warn = (payload.get("warning") if isinstance(payload, dict) else None) or self.tr(
                "Nessuna anagrafica trovata su TeamSystem PMS per la ricerca inserita."
            )
            if hasattr(self, "party_search_status_lbl"):
                self.party_search_status_lbl.setText(str(warn))
                self.party_search_status_lbl.setStyleSheet("color: #92400E; font-size: 12px; font-weight: 600;")
                self.party_search_status_lbl.setVisible(True)
            QMessageBox.information(self, self.tr("Ricerca Anagrafiche PMS"), str(warn))
            return
        if len(customers) == 1:
            self._apply_selected_pms_customer(role, customers[0])
            return

        labels: list[str] = []
        for rec in customers:
            parts = [str(rec.get("name") or rec.get("id") or "")]
            if rec.get("vat_number"):
                parts.append(f"P.IVA {rec['vat_number']}")
            elif rec.get("fiscal_code"):
                parts.append(f"CF {rec['fiscal_code']}")
            if rec.get("city"):
                prov = f" ({rec['province']})" if rec.get("province") else ""
                parts.append(f"{rec['city']}{prov}")
            if rec.get("sdi_code"):
                parts.append(f"SDI {rec['sdi_code']}")
            labels.append(" — ".join(parts))

        chosen_label, ok = QInputDialog.getItem(
            self,
            self.tr("Seleziona Anagrafica TeamSystem PMS"),
            self.tr("Trovate {count} anagrafiche su TeamSystem — seleziona quella da collegare:").format(
                count=len(customers)
            ),
            labels,
            0,
            False,
        )
        if ok and chosen_label in labels:
            self._apply_selected_pms_customer(role, customers[labels.index(chosen_label)])
        elif hasattr(self, "party_search_status_lbl"):
            self.party_search_status_lbl.setVisible(False)

    def search_pms_customer_for_role(self, role: str) -> None:
        """Avvia la ricerca live su TeamSystem di un'anagrafica Azienda, Agenzia o Ospite (`search_pms_customer_for_role`).

        Args:
            role (str): `'COMPANY'`, `'AGENCY'` oppure `'PERSON'`.
        """
        if self._customer_search_worker is not None and self._customer_search_worker.isRunning():
            return
        if role == "PERSON":
            raw_q = f"{self.main_guest_last_name_edit.text().strip()} {self.main_guest_first_name_edit.text().strip()}".strip()
            api_type = "PERSON"
        elif role == "AGENCY":
            raw_q = self.agency_name_edit.text().strip()
            api_type = "COMPANY"
        else:
            raw_q = (
                self.company_name_edit.text().strip()
                or (self.billing_vat_edit.text().strip() if hasattr(self, "billing_vat_edit") else "")
            )
            api_type = "COMPANY"

        if len(raw_q) < 2:
            QMessageBox.information(
                self,
                self.tr("Testo di Ricerca Breve"),
                self.tr("Digita almeno 2 caratteri (ragione sociale, cognome o Partita IVA) prima di cercare sul PMS."),
            )
            return

        if hasattr(self, "party_search_status_lbl"):
            self.party_search_status_lbl.setText(
                self.tr("Ricerca '{q}' su TeamSystem PMS in corso...").format(q=raw_q)
            )
            self.party_search_status_lbl.setStyleSheet("color: #0369A1; font-size: 12px; font-weight: 600;")
            self.party_search_status_lbl.setVisible(True)

        if not self._run_async:
            payload = self._search_pms_customers_sync(raw_q, api_type)
            self._on_pms_customer_search_done(role, payload)
            return

        for btn_attr in ("search_company_btn", "search_agency_btn", "search_main_guest_btn"):
            b = getattr(self, btn_attr, None)
            if b is not None:
                b.setEnabled(False)
        worker = create_background_task(
            lambda: self._search_pms_customers_sync(raw_q, api_type),
            error_fallback=lambda exc: {"ok": False, "customers": [], "warning": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(lambda res, r=role: self._on_pms_customer_search_done(r, res))
        worker.finished.connect(worker.deleteLater)
        self._customer_search_worker = worker
        worker.start()

    def _fetch_time_resources_sync(self, *, force_refresh: bool = False) -> dict[str, Any]:
        """Interroga il Server HTTP via Layer 1 per leggere sale meeting fisiche e layout PMS (`_fetch_time_resources_sync`).

        Args:
            force_refresh (bool): Se `True`, ignora eventuali cache lato Server.

        Returns:
            dict[str, Any]: Dizionario con `meeting_rooms`, `layouts` e `warning`.
        """
        try:
            if hasattr(self.pms_service, "get_time_resources"):
                res = self.pms_service.get_time_resources(
                    force_refresh=force_refresh,
                    unattended=True,
                    layer1_only=True,
                )
                if isinstance(res, dict):
                    return res
            if hasattr(self.pms_service, "as_pms_client"):
                client = self.pms_service.as_pms_client(headless_override=True)
                fn = getattr(client, "fetch_pms_time_resources", None)
                if callable(fn):
                    res = fn(
                        force_refresh=force_refresh,
                        unattended=True,
                        allow_browser_refresh=False,
                    )
                    if isinstance(res, dict):
                        return res
        except Exception:
            return {"ok": False, "meeting_rooms": [], "layouts": []}
        return {"ok": False, "meeting_rooms": [], "layouts": []}

    def _populate_time_resources_controls(self, payload: dict[str, Any]) -> None:
        """Popola i selettori di sale meeting fisiche e layout PMS preservando le scelte correnti (`_populate_time_resources_controls`).

        Args:
            payload (dict[str, Any]): Risposta normalizzata di `get_time_resources`.
        """
        rooms_raw = [r for r in (payload.get("meeting_rooms") or []) if isinstance(r, dict)]
        layouts_raw = [lay for lay in (payload.get("layouts") or []) if isinstance(lay, dict)]
        self._pms_time_rooms = rooms_raw
        self._pms_layouts = layouts_raw

        for entry in getattr(self, "_meeting_row_widgets", ()):
            res_combo: QComboBox = entry["resource_combo"]
            cur_data = res_combo.currentData()
            cur_id = str(cur_data.get("id") or "").strip() if isinstance(cur_data, dict) else ""
            cur_code = str(cur_data.get("code") or "").strip().casefold() if isinstance(cur_data, dict) else ""
            orig_m: PmsMeetingRoomReservationItem = entry["meeting"]

            res_combo.blockSignals(True)
            try:
                res_combo.clear()
                res_combo.addItem(self.tr("Auto (riconoscimento automatico)"), None)
                matched_idx = 0
                for room_item in rooms_raw:
                    r_id = str(room_item.get("id") or "").strip()
                    r_code = str(room_item.get("code") or "").strip()
                    rt_id = str(room_item.get("resource_type_id") or "").strip()
                    rt_name = str(room_item.get("resource_type_name") or "").strip()
                    act_from = str(room_item.get("activity_from") or "").strip()
                    act_to = str(room_item.get("activity_to") or "").strip()
                    label = r_code or r_id
                    if rt_name and rt_name.casefold() not in label.casefold():
                        label = f"{label} ({rt_name})"
                    if act_from and act_to and (act_from, act_to) != ("00:00", "23:59"):
                        label = f"{label} [{act_from}-{act_to}]"
                    data_obj = {
                        "id": r_id,
                        "code": r_code,
                        "resource_type_id": rt_id,
                    }
                    res_combo.addItem(label, data_obj)
                    idx_now = res_combo.count() - 1
                    if cur_id and r_id == cur_id:
                        matched_idx = idx_now
                    elif not matched_idx and cur_code and r_code.casefold() == cur_code:
                        matched_idx = idx_now
                if not matched_idx and (orig_m.pms_resource_id or orig_m.pms_resource_code):
                    o_id = str(orig_m.pms_resource_id or "").strip()
                    o_code = str(orig_m.pms_resource_code or "").strip().casefold()
                    for i in range(1, res_combo.count()):
                        d_it = res_combo.itemData(i) or {}
                        if o_id and str(d_it.get("id") or "").strip() == o_id:
                            matched_idx = i
                            break
                        if o_code and str(d_it.get("code") or "").strip().casefold() == o_code:
                            matched_idx = i
                            break
                    if not matched_idx:
                        res_combo.addItem(
                            orig_m.pms_resource_code or orig_m.pms_resource_id,
                            {
                                "id": orig_m.pms_resource_id,
                                "code": orig_m.pms_resource_code,
                                "resource_type_id": orig_m.pms_resource_type_id,
                            },
                        )
                        matched_idx = res_combo.count() - 1
                res_combo.setCurrentIndex(matched_idx)
            finally:
                res_combo.blockSignals(False)

            layout_combo: QComboBox = entry["layout_combo"]
            cur_lay_id = str(layout_combo.currentData() or orig_m.pms_layout_id or "").strip()
            layout_combo.blockSignals(True)
            try:
                layout_combo.clear()
                layout_combo.addItem(self.tr("Auto / Note Pulizie"), "")
                sel_lay_idx = 0
                for lay in layouts_raw:
                    l_id = str(lay.get("id") or "").strip()
                    l_code = str(lay.get("code") or "").strip()
                    l_occ = int(lay.get("occupation") or 0)
                    if not l_id:
                        continue
                    l_lbl = f"{l_code} (max {l_occ} pax)" if l_occ > 0 else (l_code or l_id)
                    layout_combo.addItem(l_lbl, l_id)
                    if cur_lay_id and l_id == cur_lay_id:
                        sel_lay_idx = layout_combo.count() - 1
                if cur_lay_id and sel_lay_idx == 0:
                    layout_combo.addItem(orig_m.layout_name or cur_lay_id, cur_lay_id)
                    sel_lay_idx = layout_combo.count() - 1
                layout_combo.setCurrentIndex(sel_lay_idx)
            finally:
                layout_combo.blockSignals(False)

        status_lbl = getattr(self, "meetings_pms_status_lbl", None)
        if status_lbl is not None:
            if rooms_raw:
                status_lbl.setText(
                    self.tr("{count} sale meeting fisiche caricate da TeamSystem PMS.").format(
                        count=len(rooms_raw)
                    )
                )
                status_lbl.setStyleSheet("color: #166534; font-size: 12px; font-weight: 600;")
            elif payload.get("warning"):
                status_lbl.setText(f"! {payload.get('warning')}")
                status_lbl.setStyleSheet("color: #92400E; font-size: 12px; font-weight: 600;")

    def _on_time_resources_loaded(self, payload: Any) -> None:
        """Applica il catalogo risorse orarie caricato in background (`_on_time_resources_loaded`).

        Args:
            payload (Any): Risposta restituita dal worker Layer 1.
        """
        self._time_resources_worker = None
        btn = getattr(self, "refresh_time_resources_btn", None)
        if btn is not None:
            btn.setEnabled(not self.is_running())
            btn.setText(self.tr("↻ Aggiorna Sale PMS"))
        if isinstance(payload, dict):
            self._populate_time_resources_controls(payload)

    def _load_pms_time_resources_async(self, *, force_refresh: bool = False) -> None:
        """Avvia il caricamento asincrono Layer 1 delle sale meeting e dei layout PMS (`_load_pms_time_resources_async`).

        Args:
            force_refresh (bool): Se `True`, forza il ricaricamento live.
        """
        if self._time_resources_worker is not None and self._time_resources_worker.isRunning():
            return
        btn = getattr(self, "refresh_time_resources_btn", None)
        if btn is not None:
            btn.setEnabled(False)
            btn.setText(self.tr("… Caricamento"))
        worker = create_background_task(
            lambda: self._fetch_time_resources_sync(force_refresh=force_refresh),
            error_fallback=lambda _exc: {"ok": False, "meeting_rooms": [], "layouts": []},
            parent=self,
        )
        worker.result_ready.connect(self._on_time_resources_loaded)
        worker.finished.connect(worker.deleteLater)
        self._time_resources_worker = worker
        worker.start()

    def refresh_pms_time_resources(self) -> None:
        """Ricarica esplicitamente le sale meeting fisiche e i layout dal PMS via Layer 1 (`refresh_pms_time_resources`)."""
        if not self._run_async:
            payload = self._fetch_time_resources_sync(force_refresh=True)
            self._on_time_resources_loaded(payload)
            return
        self._load_pms_time_resources_async(force_refresh=True)

    def _check_meetings_availability_sync(self, specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Esegue la verifica sincrona di disponibilità su TeamSystem per ogni sala meeting (`_check_meetings_availability_sync`).

        Args:
            specs (list[dict[str, Any]]): Parametri per ciascuna sala meeting.

        Returns:
            list[dict[str, Any]]: Esiti di disponibilità ordinati per riga.
        """
        results: list[dict[str, Any]] = []
        for sp in specs:
            try:
                if hasattr(self.pms_service, "check_time_resource_availability"):
                    res = self.pms_service.check_time_resource_availability(
                        start_date=sp["start_date"],
                        end_date=sp["end_date"],
                        start_time=sp["start_time"],
                        end_time=sp["end_time"],
                        resource_type_id=sp.get("resource_type_id", ""),
                        resource_id=sp.get("resource_id", ""),
                        unattended=True,
                        layer1_only=True,
                    )
                else:
                    res = {"ok": False, "checked": False, "available": None, "warning": "Metodo non disponibile"}
            except Exception as exc:
                res = {"ok": False, "checked": False, "available": None, "warning": str(exc)}
            results.append(res if isinstance(res, dict) else {"ok": False, "checked": False, "available": None})
        return results

    def _on_meetings_availability_checked(self, results: Any) -> None:
        """Aggiorna i badge di disponibilità per ciascuna sala meeting (`_on_meetings_availability_checked`).

        Args:
            results (Any): Elenco esiti dal PMS.
        """
        self._meeting_avail_worker = None
        btn = getattr(self, "check_meeting_avail_btn", None)
        if btn is not None:
            btn.setEnabled(not self.is_running())
            btn.setText(self.tr("Verifica Disponibilità"))
        if not isinstance(results, list):
            return
        for entry, res in zip(getattr(self, "_meeting_row_widgets", ()), results):
            lbl: QLabel = entry["avail_lbl"]
            avail = res.get("available") if isinstance(res, dict) else None
            checked = bool(res.get("checked")) if isinstance(res, dict) else False
            free_list = [
                str(r.get("code") or r.get("id") or "").strip()
                for r in (res.get("available_resources") or [])
                if isinstance(r, dict)
            ] if isinstance(res, dict) else []
            if checked and avail is True:
                lbl.setText(self.tr("Libera"))
                apply_status_pill_style(lbl, "success", compact=True)
                lbl.setToolTip(
                    self.tr("Sale libere nella fascia: {rooms}").format(rooms=", ".join(free_list))
                    if free_list
                    else self.tr("Sala disponibile nella fascia richiesta")
                )
            elif checked and avail is False:
                lbl.setText(self.tr("! Occupata"))
                apply_status_pill_style(lbl, "danger", compact=True)
                tip = (
                    self.tr("Sala già occupata! Alternative libere: {rooms}").format(rooms=", ".join(free_list))
                    if free_list
                    else self.tr("Nessuna sala libera nella fascia oraria selezionata.")
                )
                lbl.setToolTip(tip)
            else:
                lbl.setText(self.tr("? N/D"))
                apply_status_pill_style(lbl, "warning", compact=True)
                lbl.setToolTip(str((res or {}).get("warning") or self.tr("Verifica live non disponibile.")))

    def check_meetings_availability(self) -> None:
        """Verifica su TeamSystem PMS la disponibilità di tutte le sale meeting configurate (`check_meetings_availability`)."""
        rows = getattr(self, "_meeting_row_widgets", ())
        if not rows:
            return
        if self._meeting_avail_worker is not None and self._meeting_avail_worker.isRunning():
            return
        specs: list[dict[str, Any]] = []
        for entry in rows:
            sd_q = entry["start_date_edit"].date()
            ed_q = entry["end_date_edit"].date()
            s_d = date(sd_q.year(), sd_q.month(), sd_q.day())
            e_d = date(ed_q.year(), ed_q.month(), ed_q.day())
            s_t = entry["start_time_edit"].time().toString("HH:mm")
            e_t = entry["end_time_edit"].time().toString("HH:mm")
            if e_d < s_d:
                QMessageBox.warning(
                    self,
                    self.tr("Date Sala Meeting Non Valide"),
                    self.tr("La data di fine sala meeting non può essere precedente alla data di inizio."),
                )
                return
            try:
                s_t_norm, e_t_norm = normalize_pms_time_range(s_t, e_t)
            except ValueError as exc:
                QMessageBox.warning(self, self.tr("Orario Sala Meeting Non Valido"), str(exc))
                return
            res_data = entry["resource_combo"].currentData()
            orig_m: PmsMeetingRoomReservationItem = entry["meeting"]
            res_id = str(res_data.get("id") or "").strip() if isinstance(res_data, dict) else ""
            rt_id = (
                str(res_data.get("resource_type_id") or "").strip()
                if isinstance(res_data, dict)
                else str(orig_m.pms_resource_type_id or "").strip()
            )
            specs.append(
                {
                    "start_date": s_d,
                    "end_date": e_d,
                    "start_time": s_t_norm,
                    "end_time": e_t_norm,
                    "resource_type_id": rt_id,
                    "resource_id": res_id,
                }
            )
        if not self._run_async:
            res_list = self._check_meetings_availability_sync(specs)
            self._on_meetings_availability_checked(res_list)
            return
        btn = getattr(self, "check_meeting_avail_btn", None)
        if btn is not None:
            btn.setEnabled(False)
            btn.setText(self.tr("… Verifica"))
        worker = create_background_task(
            lambda: self._check_meetings_availability_sync(specs),
            error_fallback=lambda _exc: [{"ok": False, "checked": False, "available": None} for _ in specs],
            parent=self,
        )
        worker.result_ready.connect(self._on_meetings_availability_checked)
        worker.finished.connect(worker.deleteLater)
        self._meeting_avail_worker = worker
        worker.start()

    # ------------------------------------------------------------------
    # Progress, Logging & Insertion Workflow
    # ------------------------------------------------------------------

    def _set_progress_bar_color(self, hex_color: str) -> None:
        """Aggiorna il colore di riempimento della progress bar (`_set_progress_bar_color`).

        Args:
            hex_color (str): Colore esadecimale (es. `'#0284C7'`, `'#15803D'`, `'#DC2626'`).
        """
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ border: 1px solid #CBD5E1; border-radius: 6px; "
            f"text-align: center; background-color: #F1F5F9; font-weight: 700; color: #0F172A; min-height: 22px; }} "
            f"QProgressBar::chunk {{ background-color: {hex_color}; border-radius: 5px; }}"
        )

    def _append_log(self, line: str) -> None:
        """Accoda una riga con timestamp nel registro operativo live (`_append_log`).

        Args:
            line (str): Testo dell'evento registrato.
        """
        ts = datetime.now().strftime("%H:%M:%S")
        self.step_log.appendPlainText(f"[{ts}] {line}")
        sb = self.step_log.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

    def _on_tick_elapsed(self) -> None:
        """Aggiorna il cronometro secondi trascorsi durante l'invio PMS (`_on_tick_elapsed`)."""
        self._elapsed_seconds += 1
        mins, secs = divmod(self._elapsed_seconds, 60)
        self.elapsed_lbl.setText(f"{mins:02d}:{secs:02d}")

    def is_running(self) -> bool:
        """Indica se è attualmente in corso un inserimento PMS asincrono (`is_running`).

        Returns:
            bool: `True` se il worker principale è attivo.
        """
        return self._worker is not None and self._worker.isRunning()

    def _set_inputs_locked(self, locked: bool) -> None:
        """Blocca o sblocca in modo coerente tutti i controlli editabili durante l'esecuzione PMS (`_set_inputs_locked`).

        Args:
            locked (bool): `True` durante l'esecuzione, `False` al termine.
        """
        enabled = not locked
        self.start_btn.setEnabled(enabled)
        self.close_btn.setEnabled(enabled)
        self.note_edit.setReadOnly(locked)

        for edits in getattr(self, "_room_note_edits", ()):
            edits["stay"].setReadOnly(locked)
            edits["cleaning"].setReadOnly(locked)
            edits["meal"].setReadOnly(locked)
        for pms_cb in getattr(self, "_room_pms_code_combos", ()):
            pms_cb.setEnabled(enabled)
        for m_entry in getattr(self, "_meeting_row_widgets", ()):
            m_entry["resource_combo"].setEnabled(enabled)
            m_entry["start_date_edit"].setEnabled(enabled)
            m_entry["end_date_edit"].setEnabled(enabled)
            m_entry["start_time_edit"].setEnabled(enabled)
            m_entry["end_time_edit"].setEnabled(enabled)
            m_entry["layout_combo"].setEnabled(enabled)
            if m_entry.get("master_room_combo") is not None:
                m_entry["master_room_combo"].setEnabled(enabled)
            m_entry["stay"].setReadOnly(locked)
            m_entry["cleaning"].setReadOnly(locked)
            m_entry["meal"].setReadOnly(locked)

        for attr_name in (
            "booker_differs_cb",
            "main_guest_row_widget",
            "company_name_edit",
            "search_company_btn",
            "clear_company_btn",
            "agency_name_edit",
            "agency_iata_edit",
            "search_agency_btn",
            "clear_agency_btn",
            "enable_billing_cb",
            "billing_fields_container",
            "clear_billing_btn",
            "tags_list_widget",
            "refresh_metadata_btn",
            "refresh_time_resources_btn",
            "check_meeting_avail_btn",
            "allow_meeting_overbooking_cb",
            "show_browser_cb",
            "convert_option_cb",
            "is_optioned_cb",
            "status_indicator_combo",
        ):
            w = getattr(self, attr_name, None)
            if w is not None:
                w.setEnabled(enabled)

        if hasattr(self, "pos_charges_table"):
            self.pos_charges_table.setEnabled(enabled)

        if locked:
            for attr_name in (
                "attach_existing_cb",
                "attach_pms_code_edit",
                "is_group_cb",
                "group_name_edit",
                "register_deposit_cb",
                "auto_emit_deposit_cb",
                "deposit_amount_spin",
                "deposit_payment_method_combo",
                "refresh_payment_methods_btn",
                "opt_date_edit",
                "opt_time_edit",
            ):
                w = getattr(self, attr_name, None)
                if w is not None:
                    w.setEnabled(False)
            return

        # Ripristino stato condizionale al termine
        conv_cb_now = getattr(self, "convert_option_cb", None)
        conv_checked = bool(conv_cb_now is not None and conv_cb_now.isChecked())
        if hasattr(self, "attach_existing_cb"):
            self.attach_existing_cb.setEnabled(not conv_checked)
            if hasattr(self, "attach_pms_code_edit"):
                self.attach_pms_code_edit.setEnabled(
                    bool((not conv_checked) and self.attach_existing_cb.isChecked())
                )
        if hasattr(self, "is_group_cb"):
            self.is_group_cb.setEnabled(True)
            if hasattr(self, "group_name_edit"):
                self.group_name_edit.setEnabled(self.is_group_cb.isChecked())

        is_opt_now = self.is_optioned_cb.isChecked() if hasattr(self, "is_optioned_cb") else False
        reg_dep_cb = getattr(self, "register_deposit_cb", None)
        if reg_dep_cb is not None:
            reg_dep_cb.setEnabled(not is_opt_now)
        dep_enabled = bool((not is_opt_now) and reg_dep_cb is not None and reg_dep_cb.isChecked())
        for attr_name in (
            "deposit_amount_spin",
            "deposit_payment_method_combo",
            "refresh_payment_methods_btn",
            "auto_emit_deposit_cb",
        ):
            w = getattr(self, attr_name, None)
            if w is not None:
                w.setEnabled(dep_enabled)
        if hasattr(self, "opt_date_edit"):
            self.opt_date_edit.setEnabled(is_opt_now)
        if hasattr(self, "opt_time_edit"):
            self.opt_time_edit.setEnabled(is_opt_now)

    def start_insertion(self) -> None:
        """Valida i campi, applica le tutele fiscali e avvia l'inserimento in TeamSystem PMS (`start_insertion`)."""
        if self.is_running():
            return

        edited_note = self.note_edit.toPlainText().strip()
        is_opt = (
            self.is_optioned_cb.isChecked()
            if hasattr(self, "is_optioned_cb")
            else self.request.is_optioned
        )
        reg_dep_cb = getattr(self, "register_deposit_cb", None)
        raw_insert_dep = (
            reg_dep_cb.isChecked()
            if reg_dep_cb is not None
            else bool(self.request.register_deposit)
        )
        reg_dep = bool(raw_insert_dep and not is_opt)
        dep_spin = getattr(self, "deposit_amount_spin", None)
        manual_deposit_amount: Optional[float] = None
        if reg_dep and dep_spin is not None:
            spin_amount = round(float(dep_spin.value()), 2)
            if spin_amount > 0:
                manual_deposit_amount = spin_amount
        if reg_dep and dep_spin is not None and manual_deposit_amount is None:
            self._run_live_validation()
            dep_spin.setFocus()
            QMessageBox.warning(
                self,
                self.tr("Importo Caparra Mancante"),
                self.tr(
                    "Indica un importo maggiore di zero per la caparra confirmatoria "
                    "oppure disattiva 'Inserisci Caparra Confirmatoria'."
                ),
            )
            return

        selected_dep_method: Optional[str] = None
        selected_dep_method_id: Optional[str] = None
        if reg_dep:
            selected_dep_method, selected_dep_method_id = self.selected_deposit_payment_method()

        auto_emit_cb = getattr(self, "auto_emit_deposit_cb", None)
        raw_auto_emit = (
            auto_emit_cb.isChecked()
            if auto_emit_cb is not None
            else bool(
                self.request.auto_confirm_deposit
                and getattr(self.request, "operator_confirmed_fiscal_emission", False)
            )
        )
        auto_emit = bool(reg_dep and raw_auto_emit)
        if auto_emit:
            eff_amount = float(manual_deposit_amount or self.request.payment_verified_amount or 0.0)
            method_part = f", {selected_dep_method}" if selected_dep_method else ""
            confirm_fiscal = QMessageBox.question(
                self,
                self.tr("Conferma Emissione Fiscale Caparra"),
                self.tr(
                    "Hai attivato l'emissione automatica immediata del documento di caparra "
                    "(€ {amount:.2f}{method}) sul PMS.\n\n"
                    "Confermi di voler emettere automaticamente il documento fiscale/contabile "
                    "senza revisione manuale in modalità assistita?"
                ).format(amount=eff_amount, method=method_part),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if confirm_fiscal != QMessageBox.StandardButton.Yes:
                return

        conv_opt_cb = getattr(self, "convert_option_cb", None)
        conv_opt = (
            conv_opt_cb.isChecked()
            if conv_opt_cb is not None
            else self.request.convert_existing_option
        )
        opt_date = None
        opt_time = None
        if is_opt:
            if hasattr(self, "opt_date_edit"):
                qd = self.opt_date_edit.date()
                opt_date = date(qd.year(), qd.month(), qd.day())
            else:
                opt_date = self.request.option_expiration_date
            if hasattr(self, "opt_time_edit"):
                opt_time = self.opt_time_edit.text().strip() or None
            else:
                opt_time = self.request.option_expiration_time

        if is_opt and opt_date is not None:
            edited_note = apply_option_release_statement_to_note(
                edited_note,
                is_optioned=True,
                expiration_date=opt_date,
                expiration_time=opt_time or "18:00",
                template=self._option_release_note_template,
            )

        selected_bill_charges = self.get_selected_bill_charges()
        effective_room_totals, effective_meeting_totals = self._compute_effective_resource_totals(
            bool(selected_bill_charges)
        )
        updated_rooms = []
        combos = getattr(self, "_room_pms_code_combos", [])
        for idx, (r, edits) in enumerate(zip(self.request.rooms, self._room_note_edits)):
            selected_pms_code = (
                self._extract_pms_code_from_combo(combos[idx])
                if idx < len(combos)
                else str(getattr(r, "pms_room_code", "") or "").strip().upper()
            )
            eff_agreed = (
                effective_room_totals[idx]
                if idx < len(effective_room_totals)
                else r.agreed_total_price
            )
            updated_rooms.append(
                replace(
                    r,
                    agreed_total_price=eff_agreed,
                    stay_note=edits["stay"].text().strip(),
                    cleaning_note=edits["cleaning"].text().strip(),
                    meal_note=edits["meal"].text().strip(),
                    pms_room_code=selected_pms_code,
                )
            )

        updated_meetings: list[PmsMeetingRoomReservationItem] = []
        meeting_rows = getattr(self, "_meeting_row_widgets", [])
        if meeting_rows:
            for idx, entry in enumerate(meeting_rows):
                orig_m: PmsMeetingRoomReservationItem = entry["meeting"]
                sd_q = entry["start_date_edit"].date()
                ed_q = entry["end_date_edit"].date()
                s_date = date(sd_q.year(), sd_q.month(), sd_q.day())
                e_date = date(ed_q.year(), ed_q.month(), ed_q.day())
                if e_date < s_date:
                    self._run_live_validation()
                    entry["end_date_edit"].setFocus()
                    QMessageBox.warning(
                        self,
                        self.tr("Date Sala Meeting Non Valide"),
                        self.tr(
                            "La data di fine della sala '{name}' ({end}) non può essere precedente alla data di inizio ({start})."
                        ).format(
                            name=orig_m.meeting_room_name,
                            start=s_date.strftime("%d/%m/%Y"),
                            end=e_date.strftime("%d/%m/%Y"),
                        ),
                    )
                    return
                raw_st = entry["start_time_edit"].time().toString("HH:mm")
                raw_et = entry["end_time_edit"].time().toString("HH:mm")
                try:
                    norm_st, norm_et = normalize_pms_time_range(raw_st, raw_et)
                except ValueError as exc:
                    self._run_live_validation()
                    entry["end_time_edit"].setFocus()
                    QMessageBox.warning(
                        self,
                        self.tr("Orario Sala Meeting Non Valido"),
                        f"{orig_m.meeting_room_name}: {exc}",
                    )
                    return
                res_data = entry["resource_combo"].currentData()
                if isinstance(res_data, dict):
                    sel_res_id = str(res_data.get("id") or "").strip()
                    sel_res_code = str(res_data.get("code") or "").strip()
                    sel_rt_id = str(res_data.get("resource_type_id") or orig_m.pms_resource_type_id or "").strip()
                else:
                    sel_res_id = ""
                    sel_res_code = ""
                    sel_rt_id = str(orig_m.pms_resource_type_id or "").strip()
                sel_layout_id = str(entry["layout_combo"].currentData() or "").strip()
                master_cb = entry.get("master_room_combo")
                sel_master_idx = master_cb.currentData() if master_cb is not None else orig_m.master_room_index
                eff_m_agreed = (
                    effective_meeting_totals[idx]
                    if idx < len(effective_meeting_totals)
                    else orig_m.agreed_total_price
                )
                updated_meetings.append(
                    replace(
                        orig_m,
                        start_date=s_date,
                        end_date=e_date,
                        start_time=norm_st,
                        end_time=norm_et,
                        agreed_total_price=eff_m_agreed,
                        stay_note=entry["stay"].text().strip(),
                        cleaning_note=entry["cleaning"].text().strip(),
                        meal_note=entry["meal"].text().strip(),
                        pms_resource_type_id=sel_rt_id,
                        pms_resource_id=sel_res_id,
                        pms_resource_code=sel_res_code,
                        pms_layout_id=sel_layout_id,
                        master_room_index=sel_master_idx,
                    )
                )
        else:
            for idx, orig_m in enumerate(getattr(self.request, "meetings", ()) or ()):
                eff_m_agreed = (
                    effective_meeting_totals[idx]
                    if idx < len(effective_meeting_totals)
                    else orig_m.agreed_total_price
                )
                updated_meetings.append(replace(orig_m, agreed_total_price=eff_m_agreed))

        attach_cb = getattr(self, "attach_existing_cb", None)
        attach_existing = bool(
            (not conv_opt)
            and (
                attach_cb.isChecked()
                if attach_cb is not None
                else bool(getattr(self.request, "attach_to_existing_reservation", False))
            )
        )
        eff_existing_code = self.request.existing_pms_code
        if attach_existing:
            code_edit = getattr(self, "attach_pms_code_edit", None)
            attach_code = (
                code_edit.text().strip()
                if code_edit is not None
                else str(self.request.existing_pms_code or "").strip()
            )
            if not attach_code:
                self._run_live_validation()
                if code_edit is not None:
                    code_edit.setFocus()
                QMessageBox.warning(
                    self,
                    self.tr("Codice Prenotazione PMS Mancante"),
                    self.tr(
                        "Inserisci il codice della prenotazione TeamSystem esistente a cui collegare le sale meeting "
                        "oppure disattiva l'opzione 'Collega sale a prenotazione PMS esistente'."
                    ),
                )
                return
            eff_existing_code = attach_code

        company_name_val = self.company_name_edit.text().strip() or None
        company_id_val = self._selected_company_id.strip() or None
        agency_name_val = self.agency_name_edit.text().strip() or None
        agency_id_val = self._selected_agency_id.strip() or None
        agency_iata_val = self.agency_iata_edit.text().strip().upper() or None

        booker_differs = self.booker_differs_cb.isChecked()
        mg_id_val: Optional[str] = None
        mg_first_val: Optional[str] = None
        mg_last_val: Optional[str] = None
        mg_email_val: Optional[str] = None
        mg_phone_val: Optional[str] = None
        if booker_differs:
            mg_id_val = self._selected_main_guest_id.strip() or None
            mg_first_val = self.main_guest_first_name_edit.text().strip() or None
            mg_last_val = self.main_guest_last_name_edit.text().strip() or None
            mg_email_val = self.main_guest_email_edit.text().strip() or None
            mg_phone_val = self.main_guest_phone_edit.text().strip() or None
            if not (mg_id_val or (mg_first_val and mg_last_val)):
                self._run_live_validation()
                self.main_guest_first_name_edit.setFocus()
                QMessageBox.warning(
                    self,
                    self.tr("Ospite Principale Mancante"),
                    self.tr(
                        "Hai selezionato 'Ospite principale diverso dal Prenotante': "
                        "inserisci Nome e Cognome dell'ospite effettivo oppure disattiva la spunta."
                    ),
                )
                return

        billing_obj: Optional[PmsBillingInfo] = None
        if self.enable_billing_cb.isChecked():
            b_target = str(self.billing_target_combo.currentData() or "COMPANY").strip().upper()
            b_name = self.billing_name_edit.text().strip()
            if not b_name:
                if b_target == "COMPANY":
                    b_name = company_name_val or ""
                elif b_target == "AGENCY":
                    b_name = agency_name_val or ""
                else:
                    b_name = self.request.pms_customer_full_name
            try:
                candidate_billing = PmsBillingInfo(
                    target=b_target,
                    name=b_name,
                    vat_number=self.billing_vat_edit.text().strip().upper().replace(" ", ""),
                    fiscal_code=self.billing_cf_edit.text().strip().upper().replace(" ", ""),
                    sdi_code=self.billing_sdi_edit.text().strip().upper(),
                    pec_email=self.billing_pec_edit.text().strip(),
                    email=self.billing_email_edit.text().strip(),
                    phone=self.billing_phone_edit.text().strip(),
                    address=self.billing_address_edit.text().strip(),
                    postal_code=self.billing_postal_edit.text().strip(),
                    city=self.billing_city_edit.text().strip(),
                    province=self.billing_province_edit.text().strip().upper()[:2],
                    country_iso=(self.billing_country_edit.text().strip().upper()[:2] or "IT"),
                    split_payment=self.billing_split_payment_cb.isChecked(),
                    physical_person=self.billing_physical_person_cb.isChecked(),
                    default_fiscal_type=None,
                    iata_code=agency_iata_val or "" if b_target == "AGENCY" else "",
                )
            except ValueError as bill_exc:
                self._run_live_validation()
                self.billing_sdi_edit.setFocus()
                QMessageBox.warning(self, self.tr("Dati di Fatturazione Non Validi"), str(bill_exc))
                return
            if candidate_billing.name or candidate_billing.has_any_fiscal_data:
                billing_obj = candidate_billing
                if b_target == "COMPANY" and not company_name_val and candidate_billing.name:
                    company_name_val = candidate_billing.name
                elif b_target == "AGENCY" and not agency_name_val and candidate_billing.name:
                    agency_name_val = candidate_billing.name

        # Tutela fiscale inderogabile: gli acconti/caparre automatici sono sempre e solo NON_FISCAL.
        fiscal_adv_val = "NON_FISCAL"
        tags_ids_val = tuple(self._get_selected_tag_ids())
        pa_enabled = self.pa_fields_cb.isChecked()
        pa_cig_val = (self.pa_cig_edit.text().strip() or None) if pa_enabled else None
        pa_cup_val = (self.pa_cup_edit.text().strip() or None) if pa_enabled else None
        pa_order_val = (self.pa_order_edit.text().strip() or None) if pa_enabled else None
        pa_id_doc_val = (self.pa_id_doc_edit.text().strip() or None) if pa_enabled else None

        allow_meeting_overbooking_val = (
            self.allow_meeting_overbooking_cb.isChecked()
            if hasattr(self, "allow_meeting_overbooking_cb")
            else bool(getattr(self.request, "allow_meeting_overbooking", False))
        )

        eff_check_in = self.request.check_in
        eff_check_out = self.request.check_out
        if not updated_rooms and updated_meetings:
            eff_check_in = min(m.start_date for m in updated_meetings)
            eff_check_out = max(m.end_date for m in updated_meetings)

        is_grp = (
            self.is_group_cb.isChecked()
            if hasattr(self, "is_group_cb")
            else bool(getattr(self.request, "is_group", False))
        )
        grp_name = (
            (self.group_name_edit.text().strip() or self.request.pms_customer_full_name)
            if (is_grp and hasattr(self, "group_name_edit"))
            else (getattr(self.request, "group_name", None) if is_grp else None)
        )

        active_request = replace(
            self.request,
            check_in=eff_check_in,
            check_out=eff_check_out,
            reservation_note=edited_note,
            auto_confirm_deposit=auto_emit,
            operator_confirmed_fiscal_emission=auto_emit,
            rooms=tuple(updated_rooms),
            meetings=tuple(updated_meetings),
            is_optioned=is_opt,
            option_expiration_date=opt_date,
            option_expiration_time=opt_time,
            register_deposit=reg_dep,
            deposit_amount=manual_deposit_amount,
            deposit_payment_method=selected_dep_method,
            deposit_payment_method_id=selected_dep_method_id,
            convert_existing_option=conv_opt,
            existing_pms_code=eff_existing_code,
            is_group=is_grp,
            group_name=grp_name,
            bill_charges=selected_bill_charges,
            company_name=company_name_val,
            company_id=company_id_val,
            agency_id=agency_id_val,
            agency_name=agency_name_val,
            agency_iata_code=agency_iata_val,
            booker_differs_from_guest=booker_differs,
            main_guest_id=mg_id_val,
            main_guest_first_name=mg_first_val,
            main_guest_last_name=mg_last_val,
            main_guest_email=mg_email_val,
            main_guest_phone=mg_phone_val,
            billing_info=billing_obj,
            fiscal_type_for_advances=fiscal_adv_val,
            tags_ids=tags_ids_val,
            pa_cig=pa_cig_val,
            pa_cup=pa_cup_val,
            pa_order=pa_order_val,
            pa_id_documento=pa_id_doc_val,
            allow_meeting_overbooking=allow_meeting_overbooking_val,
            attach_to_existing_reservation=attach_existing,
        )
        self._active_request = active_request
        headless_mode = not self.show_browser_cb.isChecked()

        # Blocca input ed espande automaticamente il log operativo
        self._set_inputs_locked(True)
        if hasattr(self, "log_toggle_btn") and not self.log_toggle_btn.isChecked():
            self.log_toggle_btn.setChecked(True)

        has_room_notes = any(
            bool(r.stay_note.strip() or r.cleaning_note.strip() or r.meal_note.strip())
            for r in active_request.rooms
        ) or any(
            bool(m.stay_note.strip() or m.cleaning_note.strip() or m.meal_note.strip())
            for m in active_request.meetings
        )
        has_deposit = bool(
            active_request.register_deposit
            and not active_request.is_optioned
            and active_request.effective_deposit_amount > 0
        )
        has_bill_charges = bool(getattr(active_request, "bill_charges", ()) or ())
        total_steps = (
            TOTAL_PMS_STEPS
            + (1 if has_room_notes else 0)
            + (1 if has_deposit else 0)
            + (1 if has_bill_charges else 0)
        )
        self.step_log.clear()
        self.progress_bar.setRange(0, total_steps)
        self.progress_bar.setValue(0)
        self._set_progress_bar_color("#0284C7")

        self._elapsed_seconds = 0
        self.elapsed_lbl.setText("00:00")
        self._elapsed_timer.start()

        mode_desc = (
            self.tr("in background (headless)")
            if headless_mode
            else self.tr("con finestra browser visibile")
        )
        self._append_log(
            self.tr("Avvio inserimento #{ref} per {guest} ({mode})...").format(
                ref=active_request.document_hash,
                guest=active_request.pms_customer_full_name,
                mode=mode_desc,
            )
        )
        self.current_step_lbl.setText(
            self.tr("Inizializzazione automazione TeamSystem PMS in corso...")
        )
        self.current_step_lbl.setStyleSheet("color: #0369A1; font-weight: 700; font-size: 12.5px;")
        if hasattr(self, "preflight_status_lbl"):
            self.preflight_status_lbl.setText(self.tr("Invio verso TeamSystem PMS in corso..."))
            apply_status_pill_style(self.preflight_status_lbl, "info")

        if hasattr(self.pms_service, "as_pms_client"):
            client = self.pms_service.as_pms_client(headless_override=headless_mode)
        else:
            client = self.pms_service.get_client(
                session=None,
                headless_override=headless_mode,
            )

        if not self._run_async:
            res = client.insert_reservation(
                active_request,
                progress_cb=self._on_step_progress,
            )
            self._on_insertion_finished(res)
            return

        worker = create_background_task(
            lambda progress_cb=None: client.insert_reservation(
                active_request,
                progress_cb=progress_cb,
            ),
            pass_progress_cb=True,
            initial_step=(
                0,
                total_steps,
                f"Inizializzazione connessione a {client.provider_name}...",
            ),
            error_fallback=lambda exc: PmsInsertionResult(
                success=False,
                message=f"Errore imprevisto durante l'inserimento nel PMS:\n{exc}",
            ),
            parent=self,
        )

        worker.step_progress.connect(self._on_step_progress)
        worker.result_ready.connect(self._on_insertion_finished)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_step_progress(self, step: int, total: int, message: str) -> None:
        """Aggiorna barra avanzamento, stato corrente e registro operativo per ogni fase PMS (`_on_step_progress`).

        Args:
            step (int): Indice numerico della fase corrente.
            total (int): Numero totale di fasi stimate.
            message (str): Descrizione della fase in corso.
        """
        effective_max, display_val = compute_clamped_step_progress(
            step, total, self.progress_bar.maximum()
        )
        if self.progress_bar.maximum() != effective_max:
            self.progress_bar.setMaximum(effective_max)
        self.progress_bar.setValue(display_val)
        self.current_step_lbl.setText(
            self.tr("Fase {step}/{total}: {msg}").format(step=step, total=total, msg=message)
        )
        self._append_log(f"[Fase {step}/{total}] {message}")

    def _on_insertion_finished(self, result: PmsInsertionResult) -> None:
        """Gestisce il completamento o l'interruzione dell'inserimento PMS aggiornando UI e stato (`_on_insertion_finished`).

        Args:
            result (PmsInsertionResult): Risultato finale dell'operazione sul PMS.
        """
        self._elapsed_timer.stop()
        self._worker = None
        self.last_result = result
        self._set_inputs_locked(False)

        if result.success:
            self.progress_bar.setValue(self.progress_bar.maximum())
            self._set_progress_bar_color("#15803D")
            self.current_step_lbl.setText(
                self.tr("Prenotazione inserita e salvata con successo in TeamSystem PMS.")
            )
            self.current_step_lbl.setStyleSheet("color: #166534; font-weight: 700; font-size: 12.5px;")
            if hasattr(self, "preflight_status_lbl"):
                self.preflight_status_lbl.setText(self.tr("Inserimento completato con successo"))
                apply_status_pill_style(self.preflight_status_lbl, "success")
            self._append_log(f"COMPLETATO ({result.execution_time_sec:.1f}s): {result.message}")
            c_ins = int(getattr(result, "charges_inserted_count", 0) or 0)
            c_skip = int(getattr(result, "charges_skipped_count", 0) or 0)
            c_err = int(getattr(result, "charges_error_count", 0) or 0)
            if c_ins or c_skip or c_err:
                self._append_log(
                    f"Addebiti POS PMS: {c_ins} inseriti, {c_skip} già presenti/saltati, {c_err} errori."
                )
            for w in result.warnings:
                self._append_log(f"AVVISO: {w}")

            self.close_btn.setText(self.tr("Chiudi"))
            self.start_btn.setVisible(False)

            warn_block = ""
            if result.warnings:
                warn_block = "\n\nAvvisi:\n- " + "\n- ".join(result.warnings)
            QMessageBox.information(
                self,
                self.tr("Prenotazione Inserita nel PMS"),
                f"{result.message}{warn_block}",
            )
            self.accept()
        else:
            self._set_progress_bar_color("#DC2626")
            if hasattr(self, "log_toggle_btn") and not self.log_toggle_btn.isChecked():
                self.log_toggle_btn.setChecked(True)
            self.current_step_lbl.setText(
                self.tr("! Inserimento interrotto — consulta il registro qui sotto e riprova.")
            )
            self.current_step_lbl.setStyleSheet("color: #991B1B; font-weight: 700; font-size: 12.5px;")
            if hasattr(self, "preflight_status_lbl"):
                self.preflight_status_lbl.setText(self.tr("! Errore durante l'inserimento — verifica il registro"))
                apply_status_pill_style(self.preflight_status_lbl, "danger")
            self._append_log(f"ERRORE: {result.message}")
            for w in result.warnings:
                self._append_log(f"AVVISO: {w}")

            self.start_btn.setEnabled(True)
            self.start_btn.setText(self.tr("Riprova Inserimento in PMS"))
            self.close_btn.setText(self.tr("Chiudi"))
            QMessageBox.warning(
                self,
                self.tr("Errore Inserimento PMS"),
                result.message,
            )

    def _stop_payment_methods_worker(self) -> None:
        """Arresta in modo pulito un eventuale worker di caricamento modalità di pagamento (`_stop_payment_methods_worker`)."""
        worker = getattr(self, "_payment_methods_worker", None)
        if worker is not None:
            stop_background_task(worker)
            self._payment_methods_worker = None

    def _stop_meeting_workers(self) -> None:
        """Arresta in modo pulito i worker background ausiliari (sale, disponibilità, tag, ricerca anagrafiche) (`_stop_meeting_workers`)."""
        for attr in ("_time_resources_worker", "_meeting_avail_worker", "_metadata_worker", "_customer_search_worker"):
            worker = getattr(self, attr, None)
            if worker is not None:
                stop_background_task(worker)
                setattr(self, attr, None)

    def reject(self) -> None:
        """Impedisce la chiusura durante un inserimento attivo o arresta i worker ausiliari prima di chiudere (`reject`)."""
        if self.is_running():
            QMessageBox.information(
                self,
                self.tr("Operazione in Corso"),
                self.tr(
                    "L'inserimento della prenotazione in TeamSystem PMS è attualmente in corso.\n"
                    "Attendi il completamento dell'operazione prima di chiudere la finestra."
                ),
            )
            return
        self._stop_payment_methods_worker()
        self._stop_meeting_workers()
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Intercetta la chiusura finestra arrestando eventuali worker ausiliari o bloccandola se in corso (`closeEvent`).

        Args:
            event (QCloseEvent): Evento PyQt6 ricevuto dalla finestra.
        """
        if self.is_running():
            event.ignore()
            self.reject()
            return
        self._stop_payment_methods_worker()
        self._stop_meeting_workers()
        super().closeEvent(event)
