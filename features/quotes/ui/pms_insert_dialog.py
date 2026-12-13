"""Modulo `features/quotes/ui/pms_insert_dialog.py` dedicato a PMS TeamSystem inserimento finestra di dialogo (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import html
from dataclasses import replace
from datetime import date, datetime
from typing import Any, Optional

from PyQt6.QtCore import QDate, QTime, Qt, QTimer
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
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
from core.ui_ports import create_background_task, stop_background_task
from features.quotes.domain.pms import (
    DEFAULT_PMS_PAYMENT_METHODS,
    PMS_RESERVATION_STATUSES,
    PmsBillChargeItem,
    PmsInsertionResult,
    PmsMeetingRoomReservationItem,
    PmsReservationRequest,
    apply_option_release_statement_to_note,
    compute_net_resource_prices,
    compute_net_room_prices,
    map_circuit_to_teamsystem,
)
from services.contracts.pms import normalize_pms_time_range
from core.service_ports import get_pms_service_client

TOTAL_PMS_STEPS = 10


class PmsInsertDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `PmsInsertDialog` per la gestione di PMS TeamSystem inserimento finestra di dialogo (del modulo Preventivi e Conferme).

    Attributes:
        _run_async (bool): Parametro relativo a esecuzione asincrono (`_run_async`).
        request: Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).
        pms_service: Parametro relativo a PMS TeamSystem servizio (`pms_service`).
        initial_headless: Parametro relativo a iniziale headless (`initial_headless`).
        already_inserted_at: Data o timestamp di riferimento per already inserito at (`already_inserted_at`).
        already_inserted_notes: Parametro relativo a already inserito note (`already_inserted_notes`).
        last_result (Optional[PmsInsertionResult]): Parametro relativo a ultimo risultato (`last_result`).
        _worker (Optional[Any]): Parametro relativo a thread worker (`_worker`).
        _elapsed_seconds (int): Parametro relativo a elapsed secondi (`_elapsed_seconds`).
        _room_note_edits (list[dict[str, QLineEdit]]): Parametro relativo a camera nota edits (`_room_note_edits`).
        _elapsed_timer: Parametro relativo a elapsed timer (`_elapsed_timer`).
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
        parent=None,
    ) -> None:
        """Inizializza una nuova istanza di `PmsInsertDialog` configurando lo stato interno e le dipendenze.

        Args:
            request (PmsReservationRequest): Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).
            pms_service (Optional[Any]): Servizio PMS locale o `PmsServiceClient` HTTP.
            initial_headless (bool): Parametro relativo a iniziale headless (`initial_headless`).
            already_inserted_at (Optional[datetime]): Data o timestamp di riferimento per already inserito at (`already_inserted_at`).
            already_inserted_notes (Optional[str]): Parametro relativo a already inserito note (`already_inserted_notes`).
            source_doc (Optional[Any]): Entità di dominio `Document` sorgente opzionale per ricalcolo quadratura e omaggi.
            doc_grand_total (Optional[float]): Totale complessivo del documento da confrontare nel banner di quadratura.
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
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
        self._user_edited_payment_method: bool = False
        self._pms_payment_methods_loaded_live: bool = False
        self._elapsed_seconds: int = 0
        self._room_note_edits: list[dict[str, QLineEdit]] = []
        self._room_pms_code_combos: list[QComboBox] = []
        self._meeting_row_widgets: list[dict[str, Any]] = []
        self._pms_time_rooms: list[dict[str, Any]] = []
        self._pms_layouts: list[dict[str, Any]] = []
        self._pms_market_segments: list[dict[str, Any]] = []
        self._pos_charge_rows: list[dict[str, Any]] = []
        self._option_release_note_template: str = self._load_option_release_note_template()

        doc_type_label = (
            self.tr("Opzione")
            if self.request.is_optioned
            else (
                self.tr("Conversione Opzione in Conferma")
                if self.request.convert_existing_option
                else self.tr("Conferma")
            )
        )
        if getattr(self.request, "is_group", False):
            doc_type_label = f"{doc_type_label} ({self.tr('Gruppo')})"
        elif getattr(self.request, "is_meeting_only", False):
            doc_type_label = f"{doc_type_label} ({self.tr('Sale Meeting')})"
        self.setWindowTitle(
            self.tr("Inserimento {doc_type} in TeamSystem PMS - #{ref}").format(
                doc_type=doc_type_label,
                ref=self.request.document_hash,
            )
        )
        self.setMinimumSize(680, 480)
        target_w, target_h = 920, 740
        screen = QApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            target_w = min(target_w, max(680, avail.width() - 60))
            target_h = min(target_h, max(480, avail.height() - 60))
        self.resize(target_w, target_h)
        self.setModal(True)

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._on_tick_elapsed)

        self._build_ui()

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

    def _build_ui(self) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `PmsInsertDialog`."""
        root = QVBoxLayout(self)
        root.setSpacing(6)
        root.setContentsMargins(14, 10, 14, 10)
        self._build_header_row(root)
        self._build_status_banners(root)
        self._build_summary_group(root)
        self._build_meetings_group(root)
        self._build_pos_charges_group(root)
        self._build_notes_group(root)
        self._build_options_group(root)
        self._build_progress_and_actions(root)
        if self.request.is_optioned:
            self._on_option_settings_changed()
        elif self._run_async:
            self._load_pms_payment_methods_async(force_refresh=False)
        if self._run_async and getattr(self.request, "meetings", ()):
            self._load_pms_time_resources_async(force_refresh=False)

    def _build_header_row(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce intestazione riga (`_build_header_row`) di `PmsInsertDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        top_header_row = QHBoxLayout()
        header_title_lbl = QLabel(
            f"<b>TeamSystem PMS</b> — #{html.escape(self.request.document_hash)} "
            f"({html.escape(self.request.pms_customer_full_name)})"
        )
        header_title_lbl.setStyleSheet("font-size: 13px; color: #1e293b;")
        top_header_row.addWidget(header_title_lbl)
        top_header_row.addStretch()

        status_caption_lbl = QLabel(self.tr("Stato Prenotazione:"))
        status_caption_lbl.setStyleSheet("font-weight: bold; font-size: 12px; color: #475569;")
        top_header_row.addWidget(status_caption_lbl)

        self.status_indicator_combo = QComboBox()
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
        self.status_caption_lbl = status_caption_lbl
        top_header_row.addWidget(self.status_indicator_combo)
        if self.request.is_optioned:
            self.status_caption_lbl.setVisible(False)
            self.status_indicator_combo.setVisible(False)
        root.addLayout(top_header_row)

    def _build_status_banners(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce stato banners (`_build_status_banners`) di `PmsInsertDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        has_existing_pms = bool(self.request.convert_existing_option and self.request.existing_pms_code)
        if has_existing_pms:
            conv_frame = QFrame()
            conv_frame.setStyleSheet(
                "QFrame { background-color: #f0fdf4; border: 1px solid #16a34a; border-radius: 6px; padding: 6px; }"
            )
            conv_layout = QVBoxLayout(conv_frame)
            conv_layout.setContentsMargins(8, 4, 8, 4)
            conv_layout.setSpacing(2)
            if self.already_inserted_at is not None:
                cb_text = self.tr(
                    "Aggiorna prenotazione PMS esistente (#{code}) — tariffe camere, stato, note e addebiti POS"
                ).format(code=self.request.existing_pms_code)
                sub_text = self.tr(
                    "Rilevato inserimento PMS precedente su questo documento: le tariffe aggiornate delle camere, "
                    "lo stato e gli addebiti verranno applicati alla prenotazione #{code}. "
                    "Deseleziona solo se vuoi creare una prenotazione duplicata ex-novo."
                ).format(code=self.request.existing_pms_code)
            else:
                cb_text = self.tr(
                    "Converti e aggiorna opzione PMS esistente (#{code}) in 'Confermata'"
                ).format(code=self.request.existing_pms_code)
                sub_text = self.tr(
                    "Rilevata prenotazione opzionata creata dal preventivo di origine. "
                    "L'operazione aggiornerà stato, tariffe camere, note e azzererà la scadenza opzione."
                )
            self.convert_option_cb = QCheckBox(cb_text)
            self.convert_option_cb.setChecked(True)
            self.convert_option_cb.setStyleSheet(
                "color: #15803d; font-weight: bold; font-size: 12px; border: none; background: transparent;"
            )
            conv_layout.addWidget(self.convert_option_cb)

            conv_sub_lbl = QLabel(sub_text)
            conv_sub_lbl.setWordWrap(True)
            conv_sub_lbl.setStyleSheet("color: #166534; font-size: 11px; border: none; background: transparent;")
            conv_layout.addWidget(conv_sub_lbl)
            root.addWidget(conv_frame)

        if self.already_inserted_at is not None:
            warn_frame = QFrame()
            warn_frame.setStyleSheet(
                "QFrame { background-color: #fffbeb; border: 1px solid #f59e0b; border-radius: 6px; padding: 6px; }"
            )
            warn_layout = QVBoxLayout(warn_frame)
            warn_layout.setContentsMargins(8, 4, 8, 4)
            ts_str = self.already_inserted_at.strftime("%d/%m/%Y %H:%M")
            extra_note = f" ({self.already_inserted_notes})" if self.already_inserted_notes else ""
            if has_existing_pms:
                warn_msg = self.tr(
                    "⚠️ Questo documento risulta già inserito nel PMS in data {timestamp}{notes}.\n"
                    "Puoi aggiornare la prenotazione esistente (#{code}) lasciando attiva la spunta sopra, "
                    "oppure deselezionarla per crearne una nuova."
                ).format(timestamp=ts_str, notes=extra_note, code=self.request.existing_pms_code)
            else:
                warn_msg = self.tr(
                    "⚠️ Attenzione: questa Conferma risulta già inserita nel PMS in data {timestamp}{notes}.\n"
                    "Avviando nuovamente la procedura verrà creata una nuova prenotazione su TeamSystem."
                ).format(timestamp=ts_str, notes=extra_note)
            self.duplicate_warn_lbl = QLabel(warn_msg)
            self.duplicate_warn_lbl.setWordWrap(True)
            self.duplicate_warn_lbl.setStyleSheet(
                "color: #b45309; font-weight: bold; font-size: 11px; border: none; background: transparent;"
            )
            warn_layout.addWidget(self.duplicate_warn_lbl)
            root.addWidget(warn_frame)

    def _build_summary_group(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce riepilogo gruppo (`_build_summary_group`) di `PmsInsertDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        summary_group = QGroupBox(self.tr("Riepilogo Dati da Inserire nel PMS"))
        summary_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        sum_layout = QVBoxLayout(summary_group)
        sum_layout.setContentsMargins(10, 6, 10, 6)
        sum_layout.setSpacing(2)

        nights = (self.request.check_out - self.request.check_in).days
        contact_parts = []
        if self.request.email:
            contact_parts.append(f"✉️ {html.escape(self.request.email)}")
        if self.request.phone:
            contact_parts.append(f"📞 {html.escape(self.request.phone)}")
        contacts_str = (
            " &nbsp;&nbsp;|&nbsp;&nbsp; ".join(contact_parts)
            if contact_parts
            else html.escape(self.tr("Nessun contatto specificato"))
        )

        rooms_html_lines = []
        for idx, r in enumerate(self.request.rooms, start=1):
            qty_txt = f"{r.quantity}x " if r.quantity > 1 else ""
            pax_parts = [f"{r.adults} Ad."]
            if r.children > 0:
                pax_parts.append(f"{r.children} Bamb.")
            if r.infants > 0:
                pax_parts.append(f"{r.infants} Inf.")
            pms_code_val = str(getattr(r, "pms_room_code", "") or "").strip().upper()
            pms_map_badge = (
                f" <span style='background-color: #ede9fe; color: #5b21b6; padding: 1px 5px; "
                f"border-radius: 3px; font-weight: bold;'>→ PMS: {html.escape(pms_code_val)}</span>"
                if pms_code_val
                else ""
            )
            rooms_html_lines.append(
                f"• <b>Camera {idx}:</b> {qty_txt}{html.escape(r.room_name)}{pms_map_badge} — "
                f"<i>{html.escape(r.rate_plan_name)}</i> — "
                f"{html.escape(r.board_basis_name)} ({', '.join(pax_parts)}, "
                f"{r.check_in.strftime('%d/%m/%Y')} → {r.check_out.strftime('%d/%m/%Y')}) "
                f"— <b>€ {r.agreed_total_price:.2f}</b>"
            )

        meetings_html_lines = []
        for idx, m in enumerate(getattr(self.request, "meetings", ()) or (), start=1):
            date_span = (
                m.start_date.strftime("%d/%m/%Y")
                if m.end_date == m.start_date
                else f"{m.start_date.strftime('%d/%m/%Y')} → {m.end_date.strftime('%d/%m/%Y')}"
            )
            pms_res_lbl = str(getattr(m, "pms_resource_code", "") or "").strip()
            pms_res_badge = (
                f" <span style='background-color: #dcfce7; color: #166534; padding: 1px 5px; "
                f"border-radius: 3px; font-weight: bold;'>→ PMS: {html.escape(pms_res_lbl)}</span>"
                if pms_res_lbl
                else ""
            )
            details_parts = [f"{date_span} ({m.start_time} → {m.end_time})"]
            if m.layout_name:
                details_parts.append(html.escape(m.layout_name))
            if int(getattr(m, "attendees", 0) or 0) > 0:
                details_parts.append(f"{int(m.attendees)} pax")
            meetings_html_lines.append(
                f"• <b>Sala Meeting {idx}:</b> {html.escape(m.meeting_room_name)}{pms_res_badge} — "
                f"{', '.join(details_parts)} — <b>€ {m.agreed_total_price:.2f}</b>"
            )

        resource_html_lines = rooms_html_lines + meetings_html_lines

        if getattr(self.request, "is_meeting_only", False):
            total_days = max(1, (self.request.check_out - self.request.check_in).days + 1)
            if self.request.check_in == self.request.check_out:
                period_html = f"<b>Evento:</b> {self.request.check_in.strftime('%d/%m/%Y')} (1 giorno)"
            else:
                period_html = (
                    f"<b>Evento:</b> {self.request.check_in.strftime('%d/%m/%Y')} → "
                    f"{self.request.check_out.strftime('%d/%m/%Y')} ({total_days} giorni)"
                )
        else:
            period_html = (
                f"<b>Soggiorno:</b> {self.request.check_in.strftime('%d/%m/%Y')} → "
                f"{self.request.check_out.strftime('%d/%m/%Y')} ({nights} notti)"
            )

        group_badge_line = ""
        if getattr(self.request, "is_group", False):
            grp_lbl = (getattr(self.request, "group_name", None) or self.request.pms_customer_full_name or "").strip()
            total_units = sum(max(1, r.quantity) for r in self.request.rooms)
            group_badge_line = (
                f"<span style='background-color: #f3e8ff; color: #6b21a8; padding: 1px 6px; "
                f"border-radius: 4px; font-weight: bold;'>👥 PRENOTAZIONE DI GRUPPO: {html.escape(grp_lbl)} "
                f"({total_units} camere)</span><br>"
            )

        payment_badge_line = ""
        if self.request.payment_card_circuit or self.request.payment_verified_amount:
            gw_name = (getattr(self.request, "payment_gateway_name", None) or "").strip()
            gw_part = f" tramite {html.escape(gw_name)}" if gw_name else ""
            amt_txt = f" (€ {self.request.payment_verified_amount:.2f})" if self.request.payment_verified_amount else ""
            circuit_txt = (
                f"<span style='background-color: #dbeafe; color: #1e40af; "
                f"padding: 1px 6px; border-radius: 4px; font-weight: bold;'>💳 Circuito: "
                f"{html.escape(self.request.payment_card_circuit)}</span>"
                if self.request.payment_card_circuit
                else ""
            )
            ver_dt_txt = (
                f" — Verificato il {html.escape(self.request.payment_verified_at)}"
                if self.request.payment_verified_at
                else ""
            )
            payment_badge_line = (
                f"<b>Pagamento Online Verificato{gw_part}:</b> "
                f"{circuit_txt}{amt_txt}{ver_dt_txt}<br>"
            )

        summary_html = (
            f"<div style='font-weight: normal; font-size: 12px; line-height: 1.38;'>"
            f"{group_badge_line}"
            f"<b>Persona fisica (Prenotante):</b> {html.escape(self.request.pms_customer_full_name)} "
            f"&nbsp;&nbsp;|&nbsp;&nbsp; <b>Rif.:</b> #{html.escape(self.request.document_hash)} "
            f"&nbsp;&nbsp;|&nbsp;&nbsp; {period_html}<br>"
            f"<b>Contatti:</b> {contacts_str}<br>"
            f"{payment_badge_line}"
            f"{'<br>'.join(resource_html_lines)}"
            f"</div>"
        )
        self.summary_lbl = QLabel(summary_html)
        self.summary_lbl.setWordWrap(True)
        self.summary_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.summary_lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        self.summary_scroll = QScrollArea()
        self.summary_scroll.setWidgetResizable(True)
        self.summary_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.summary_scroll.setStyleSheet("QScrollArea { background: transparent; }")
        self.summary_scroll.setWidget(self.summary_lbl)
        summary_max_h = min(155, max(82, 54 + len(resource_html_lines) * 22))
        self.summary_scroll.setMaximumHeight(summary_max_h)
        self.summary_scroll.setMinimumHeight(min(summary_max_h, 76))
        sum_layout.addWidget(self.summary_scroll)
        root.addWidget(summary_group)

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

    def _build_meetings_group(self, root: QVBoxLayout) -> None:
        """Costruisce la sezione dedicata alle Sale Meeting PMS (Risorse Orarie TeamSystem) (`_build_meetings_group`).

        Args:
            root (QVBoxLayout): Layout principale del dialogo.
        """
        self._meeting_row_widgets = []
        meetings = list(getattr(self.request, "meetings", ()) or ())
        if not meetings:
            return

        self.meetings_group = QGroupBox(
            self.tr("Sale Meeting PMS (Risorse Orarie TeamSystem)")
        )
        self.meetings_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        outer_vbox = QVBoxLayout(self.meetings_group)
        outer_vbox.setContentsMargins(10, 6, 10, 8)
        outer_vbox.setSpacing(6)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.meetings_pms_status_lbl = QLabel(
            self.tr("Configura sala fisica PMS, fascia oraria, eventuale layout/camera collegata e note sala.")
        )
        self.meetings_pms_status_lbl.setStyleSheet(
            "font-weight: normal; font-size: 11px; color: #475569;"
        )
        toolbar.addWidget(self.meetings_pms_status_lbl, 1)

        self.refresh_time_resources_btn = QPushButton(self.tr("↻ Aggiorna Sale PMS"))
        self.refresh_time_resources_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_time_resources_btn.setToolTip(
            self.tr("Carica in tempo reale dal PMS TeamSystem le sale meeting fisiche, gli allestimenti e i segmenti mercato")
        )
        self.refresh_time_resources_btn.setStyleSheet(
            "QPushButton { padding: 3px 9px; font-weight: bold; font-size: 11px; "
            "border: 1px solid #cbd5e1; border-radius: 4px; background-color: #f8fafc; color: #334155; } "
            "QPushButton:hover { background-color: #e2e8f0; }"
        )
        self.refresh_time_resources_btn.clicked.connect(
            lambda _checked=False: self.refresh_pms_time_resources()
        )
        toolbar.addWidget(self.refresh_time_resources_btn)

        self.check_meeting_avail_btn = QPushButton(self.tr("🔍 Verifica Disponibilità"))
        self.check_meeting_avail_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_meeting_avail_btn.setToolTip(
            self.tr("Interroga TeamSystem PMS per verificare che le sale siano libere nelle date e fasce orarie selezionate")
        )
        self.check_meeting_avail_btn.setStyleSheet(
            "QPushButton { padding: 3px 9px; font-weight: bold; font-size: 11px; "
            "border: 1px solid #0ea5e9; border-radius: 4px; background-color: #e0f2fe; color: #0369a1; } "
            "QPushButton:hover { background-color: #bae6fd; }"
        )
        self.check_meeting_avail_btn.clicked.connect(
            lambda _checked=False: self.check_meetings_availability()
        )
        toolbar.addWidget(self.check_meeting_avail_btn)
        outer_vbox.addLayout(toolbar)

        lodging_targets: list[tuple[Optional[int], str]] = [
            (None, self.tr("Nessuna camera collegata"))
        ]
        lodging_idx = 0
        for r in self.request.rooms:
            for u in range(max(1, r.quantity)):
                unit_lbl = f" #{u + 1}" if r.quantity > 1 else ""
                lodging_targets.append((lodging_idx, f"Camera {lodging_idx + 1} — {r.room_name}{unit_lbl}"))
                lodging_idx += 1

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        holder = QWidget()
        holder.setStyleSheet("background: transparent;")
        rows_vbox = QVBoxLayout(holder)
        rows_vbox.setContentsMargins(0, 2, 4, 2)
        rows_vbox.setSpacing(6)

        field_style = (
            "QLineEdit, QComboBox, QDateEdit, QTimeEdit { font-weight: normal; font-size: 11px; "
            "padding: 3px 6px; border: 1px solid #cbd5e1; border-radius: 4px; background-color: #ffffff; color: #0f172a; }"
        )

        for idx, m in enumerate(meetings, start=1):
            card = QFrame()
            card.setStyleSheet(
                "QFrame { background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; }"
            )
            card_vbox = QVBoxLayout(card)
            card_vbox.setContentsMargins(8, 6, 8, 6)
            card_vbox.setSpacing(5)

            # Riga 1: nome sala, selettore risorsa fisica PMS, badge disponibilità
            row1 = QHBoxLayout()
            row1.setSpacing(8)
            title_lbl = QLabel(
                f"<b>Sala {idx}:</b> {html.escape(m.meeting_room_name)} "
                f"<span style='color:#475569;'>(€ {m.agreed_total_price:.2f})</span>"
            )
            title_lbl.setStyleSheet("font-weight: normal; font-size: 12px; color: #0f172a; border: none; background: transparent;")
            row1.addWidget(title_lbl)

            pms_lbl = QLabel(self.tr("Sala PMS:"))
            pms_lbl.setStyleSheet("font-weight: bold; font-size: 11px; color: #475569; border: none; background: transparent;")
            row1.addWidget(pms_lbl)

            res_combo = QComboBox()
            res_combo.setMinimumWidth(190)
            res_combo.setStyleSheet(field_style)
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
            row1.addWidget(res_combo, 1)

            avail_lbl = QLabel("—")
            avail_lbl.setMinimumWidth(92)
            avail_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            avail_lbl.setStyleSheet(
                "font-weight: bold; font-size: 11px; color: #64748b; "
                "background-color: #f1f5f9; border: 1px solid #cbd5e1; border-radius: 4px; padding: 2px 6px;"
            )
            row1.addWidget(avail_lbl)
            card_vbox.addLayout(row1)

            # Riga 2: Dal / Al / Ora Da / Ora A / Layout PMS / Collega a Camera
            row2 = QHBoxLayout()
            row2.setSpacing(6)

            lbl_dal = QLabel(self.tr("Dal:"))
            lbl_dal.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569; border: none; background: transparent;")
            s_date_edit = QDateEdit()
            s_date_edit.setCalendarPopup(True)
            s_date_edit.setDisplayFormat("dd/MM/yyyy")
            s_date_edit.setDate(QDate(m.start_date.year, m.start_date.month, m.start_date.day))
            s_date_edit.setStyleSheet(field_style)
            s_date_edit.setMaximumWidth(105)

            lbl_al = QLabel(self.tr("Al:"))
            lbl_al.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569; border: none; background: transparent;")
            e_date_edit = QDateEdit()
            e_date_edit.setCalendarPopup(True)
            e_date_edit.setDisplayFormat("dd/MM/yyyy")
            e_date_edit.setDate(QDate(m.end_date.year, m.end_date.month, m.end_date.day))
            e_date_edit.setStyleSheet(field_style)
            e_date_edit.setMaximumWidth(105)

            lbl_ora = QLabel(self.tr("Orario:"))
            lbl_ora.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569; border: none; background: transparent;")
            s_time_edit = QTimeEdit()
            s_time_edit.setDisplayFormat("HH:mm")
            s_time_edit.setTime(self._parse_hhmm_to_qtime(m.start_time, "09:00"))
            s_time_edit.setStyleSheet(field_style)
            s_time_edit.setMaximumWidth(68)

            lbl_dash = QLabel("→")
            lbl_dash.setStyleSheet("font-weight: normal; font-size: 11px; color: #64748b; border: none; background: transparent;")
            e_time_edit = QTimeEdit()
            e_time_edit.setDisplayFormat("HH:mm")
            e_time_edit.setTime(self._parse_hhmm_to_qtime(m.end_time, "18:00"))
            e_time_edit.setStyleSheet(field_style)
            e_time_edit.setMaximumWidth(68)

            lbl_lay = QLabel(self.tr("Layout PMS:"))
            lbl_lay.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569; border: none; background: transparent;")
            layout_combo = QComboBox()
            layout_combo.setStyleSheet(field_style)
            layout_combo.setMinimumWidth(120)
            layout_combo.addItem(self.tr("Auto / Note Pulizie"), "")
            if m.pms_layout_id:
                layout_combo.addItem(m.layout_name or m.pms_layout_id, str(m.pms_layout_id).strip())
                layout_combo.setCurrentIndex(1)

            row2.addWidget(lbl_dal)
            row2.addWidget(s_date_edit)
            row2.addWidget(lbl_al)
            row2.addWidget(e_date_edit)
            row2.addWidget(lbl_ora)
            row2.addWidget(s_time_edit)
            row2.addWidget(lbl_dash)
            row2.addWidget(e_time_edit)
            row2.addWidget(lbl_lay)
            row2.addWidget(layout_combo, 1)

            master_room_combo: Optional[QComboBox] = None
            if self.request.rooms:
                lbl_master = QLabel(self.tr("Collega Camera:"))
                lbl_master.setStyleSheet("font-weight: normal; font-size: 11px; color: #475569; border: none; background: transparent;")
                master_room_combo = QComboBox()
                master_room_combo.setStyleSheet(field_style)
                master_room_combo.setMinimumWidth(145)
                for r_val, r_lbl in lodging_targets:
                    master_room_combo.addItem(r_lbl, r_val)
                if m.master_room_index is not None:
                    f_idx = master_room_combo.findData(int(m.master_room_index))
                    if f_idx >= 0:
                        master_room_combo.setCurrentIndex(f_idx)
                row2.addWidget(lbl_master)
                row2.addWidget(master_room_combo, 1)
            card_vbox.addLayout(row2)

            # Riga 3: Note sala (CHECKIN / HOUSEKEEPING / RESTAURANT)
            row3 = QHBoxLayout()
            row3.setSpacing(6)
            stay_ed = QLineEdit(str(m.stay_note or ""))
            stay_ed.setPlaceholderText(self.tr("Nota Accoglienza / Soggiorno (CHECKIN)"))
            clean_ed = QLineEdit(str(m.cleaning_note or ""))
            clean_ed.setPlaceholderText(self.tr("Nota Allestimento / Pulizia (HOUSEKEEPING)"))
            meal_ed = QLineEdit(str(m.meal_note or ""))
            meal_ed.setPlaceholderText(self.tr("Nota Catering / Coffee Break (RESTAURANT)"))
            for ed in (stay_ed, clean_ed, meal_ed):
                ed.setStyleSheet(field_style)
                ed.textChanged.connect(lambda _t: self._update_estimated_steps())
                row3.addWidget(ed, 1)
            card_vbox.addLayout(row3)

            rows_vbox.addWidget(card)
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

        rows_vbox.addStretch()
        scroll.setWidget(holder)
        scroll_h = min(225, max(108, 12 + len(meetings) * 106))
        scroll.setMinimumHeight(min(scroll_h, 112))
        scroll.setMaximumHeight(235)
        outer_vbox.addWidget(scroll)
        root.addWidget(self.meetings_group)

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

    def _build_pos_charges_group(self, root: QVBoxLayout) -> None:
        """Costruisce il riquadro riepilogativo degli addebiti POS e della quadratura contabile (`_build_pos_charges_group`).

        Args:
            root (QVBoxLayout): Layout principale del dialogo.
        """
        self._pos_charge_rows = []
        raw_charges = list(getattr(self.request, "bill_charges", ()) or ())
        complimentary_items = self._collect_complimentary_pos_items()
        if not raw_charges and not complimentary_items:
            return

        self.pos_charges_group = QGroupBox(
            self.tr("Addebiti POS sul Conto TeamSystem (Opzioni, Conferme & Conversioni)")
        )
        self.pos_charges_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        vbox = QVBoxLayout(self.pos_charges_group)
        vbox.setContentsMargins(10, 6, 10, 8)
        vbox.setSpacing(6)

        total_rows = len(raw_charges) + len(complimentary_items)
        self.pos_charges_table = QTableWidget(total_rows, 6)
        self.pos_charges_table.setHorizontalHeaderLabels(
            [
                self.tr("Invia"),
                self.tr("Descrizione"),
                self.tr("Reparto (IVA)"),
                self.tr("Qtà × Prezzo"),
                self.tr("Totale"),
                self.tr("Destinazione Conto"),
            ]
        )
        self.pos_charges_table.verticalHeader().setVisible(False)
        hdr = self.pos_charges_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.pos_charges_table.setMaximumHeight(min(170, max(78, 34 + total_rows * 30)))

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
            cb.toggled.connect(self._on_pos_charge_selection_changed)
            cb_holder = QWidget()
            cb_lay = QHBoxLayout(cb_holder)
            cb_lay.setContentsMargins(6, 0, 6, 0)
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
            for r_val, r_lbl in room_targets:
                target_combo.addItem(r_lbl, r_val)
            init_ridx = getattr(chg, "target_room_index", None)
            if init_ridx is not None:
                found_idx = target_combo.findData(int(init_ridx))
                if found_idx >= 0:
                    target_combo.setCurrentIndex(found_idx)
            target_combo.setEnabled(len(room_targets) > 2)
            self.pos_charges_table.setCellWidget(row_idx, 5, target_combo)

            self._pos_charge_rows.append(
                {
                    "is_complimentary": False,
                    "charge": chg,
                    "checkbox": cb,
                    "target_combo": target_combo,
                }
            )
            row_idx += 1

        for comp_it in complimentary_items:
            cb_comp = QCheckBox()
            cb_comp.setChecked(False)
            cb_comp.setEnabled(False)
            cb_holder = QWidget()
            cb_lay = QHBoxLayout(cb_holder)
            cb_lay.setContentsMargins(6, 0, 6, 0)
            cb_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_lay.addWidget(cb_comp)
            self.pos_charges_table.setCellWidget(row_idx, 0, cb_holder)

            for col_i, txt in (
                (1, comp_it["description"]),
                (2, comp_it["category"]),
                (3, f"{comp_it['quantity']} × € 0.00"),
                (4, self.tr("Incluso (0,00 €)")),
                (5, self.tr("Omaggio — solo documento")),
            ):
                it = QTableWidgetItem(txt)
                it.setFlags(Qt.ItemFlag.NoItemFlags)
                self.pos_charges_table.setItem(row_idx, col_i, it)
            self._pos_charge_rows.append({"is_complimentary": True})
            row_idx += 1

        vbox.addWidget(self.pos_charges_table)

        self.pos_reconcile_lbl = QLabel()
        self.pos_reconcile_lbl.setWordWrap(True)
        self.pos_reconcile_lbl.setStyleSheet(
            "background-color: #EEF2FF; border: 1px solid #C7D2FE; color: #312E81; "
            "border-radius: 5px; padding: 5px 8px; font-size: 11px; font-weight: bold;"
        )
        vbox.addWidget(self.pos_reconcile_lbl)
        self._update_pos_reconciliation_banner()

        root.addWidget(self.pos_charges_group)

    def get_selected_bill_charges(self) -> tuple[PmsBillChargeItem, ...]:
        """Restituisce gli addebiti POS selezionati dall'operatore completi di conto destinazione (`get_selected_bill_charges`).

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
            out.append(replace(chg, target_room_index=chosen_idx))
        return tuple(out)

    def _compute_effective_resource_totals(self, has_pos_charges: bool) -> tuple[list[float], list[float]]:
        """Calcola i totali netti di camere e sale meeting coerenti con la presenza di addebiti POS (`_compute_effective_resource_totals`).

        Args:
            has_pos_charges (bool): `True` se almeno un addebito POS è selezionato per l'invio.

        Returns:
            tuple[list[float], list[float]]: Coppia `(room_totals, meeting_totals)` allineata allo sconto globale.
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
            list[float]: Elenco dei totali camere allineati all'eventuale sconto globale.
        """
        room_totals, _meeting_totals = self._compute_effective_resource_totals(has_pos_charges)
        return room_totals

    def _update_pos_reconciliation_banner(self) -> None:
        """Aggiorna il banner contabile `Camere + Sale Meeting + Addebiti POS = Totale PMS` (`_update_pos_reconciliation_banner`)."""
        if not hasattr(self, "pos_reconcile_lbl"):
            return
        selected = self.get_selected_bill_charges()
        room_totals, meeting_totals = self._compute_effective_resource_totals(bool(selected))
        rooms_sum = sum(room_totals)
        meetings_sum = sum(meeting_totals)
        pos_sum = sum(c.total_eur for c in selected)
        pms_total = rooms_sum + meetings_sum + pos_sum
        doc_part = (
            f" &nbsp;|&nbsp; {self.tr('Totale Documento')}: € {self.doc_grand_total:.2f}"
            if self.doc_grand_total is not None
            else ""
        )
        if getattr(self.request, "meetings", ()):
            parts: list[str] = []
            if self.request.rooms or rooms_sum > 0:
                parts.append(f"{self.tr('Camere')} € {rooms_sum:.2f}")
            parts.append(f"{self.tr('Sale Meeting')} € {meetings_sum:.2f}")
            parts.append(f"{self.tr('Addebiti POS')} € {pos_sum:.2f}")
            self.pos_reconcile_lbl.setText(
                f"🧮 {self.tr('Quadratura PMS')}: {' + '.join(parts)} = "
                f"{self.tr('Totale Conto PMS')} € {pms_total:.2f}{doc_part}"
            )
            return
        self.pos_reconcile_lbl.setText(
            f"🧮 {self.tr('Quadratura PMS')}: "
            f"{self.tr('Camere')} € {rooms_sum:.2f} + "
            f"{self.tr('Addebiti POS')} € {pos_sum:.2f} = "
            f"{self.tr('Totale Conto PMS')} € {pms_total:.2f}{doc_part}"
        )

    def _on_pos_charge_selection_changed(self, *_args: Any) -> None:
        """Aggiorna banner di quadratura e stima step al cambio spunta addebiti (`_on_pos_charge_selection_changed`).

        Args:
            *_args (Any): Argomenti del segnale Qt.
        """
        self._update_pos_reconciliation_banner()
        self._update_estimated_steps()

    @staticmethod
    def _build_pms_code_combo(initial_code: str = "") -> QComboBox:
        """Crea il selettore di mappatura tipologia camera PMS per una singola riga camera (`_build_pms_code_combo`).

        Args:
            initial_code (str): Codice tipologia PMS preimpostato dal catalogo (o vuoto per riconoscimento automatico).

        Returns:
            QComboBox: Combobox editabile con l'elenco delle tipologie PMS note.
        """
        combo = QComboBox()
        combo.setEditable(True)
        combo.setMinimumHeight(30)
        combo.setMinimumWidth(145)
        combo.setMaximumWidth(205)
        combo.setStyleSheet(
            "QComboBox { font-weight: normal; font-size: 11px; padding: 3px 6px; "
            "border: 1px solid #cbd5e1; border-radius: 4px; background: #ffffff; }"
        )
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
            str: Codice tipologia PMS maiuscolo (es. `'STD_MAT'`) oppure stringa vuota per modalità automatica.
        """
        cur_txt = (combo.currentText() or "").strip()
        idx_match = combo.findText(cur_txt)
        if idx_match >= 0:
            return str(combo.itemData(idx_match) or "").strip().upper()
        if not cur_txt or cur_txt.lower().startswith("auto"):
            return ""
        return cur_txt.split("—", 1)[0].split(" ", 1)[0].strip().upper()

    def _build_notes_group(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce note gruppo (`_build_notes_group`) di `PmsInsertDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        note_group = QGroupBox(self.tr("Note Prenotazione, Mappatura PMS e Note Alloggi (modificabili)"))
        note_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        note_layout = QVBoxLayout(note_group)
        note_layout.setContentsMargins(10, 6, 10, 8)
        note_layout.setSpacing(6)

        self.note_edit = QTextEdit()
        self.note_edit.setAcceptRichText(False)
        self.note_edit.setPlainText(self.request.reservation_note)
        self.note_edit.setMinimumHeight(60)
        self.note_edit.setMaximumHeight(82)
        self.note_edit.setStyleSheet("font-weight: normal; font-size: 12px;")
        note_layout.addWidget(self.note_edit)

        has_initial_rn = any(
            bool(r.stay_note.strip() or r.cleaning_note.strip() or r.meal_note.strip())
            for r in self.request.rooms
        )
        has_multi_or_group = bool(
            len(self.request.rooms) > 1
            or sum(max(1, r.quantity) for r in self.request.rooms) > 1
            or getattr(self.request, "is_group", False)
            or any(str(getattr(r, "pms_room_code", "") or "").strip() for r in self.request.rooms)
        )
        expand_initially = bool(has_initial_rn or has_multi_or_group)

        self.room_notes_toggle_btn = QPushButton()
        self.room_notes_toggle_btn.setCheckable(True)
        self.room_notes_toggle_btn.setChecked(expand_initially)
        self.room_notes_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.room_notes_toggle_btn.setStyleSheet(
            "QPushButton { text-align: left; background-color: #f8fafc; border: 1px solid #cbd5e1; "
            "border-radius: 4px; padding: 6px 10px; font-weight: 500; font-size: 12px; color: #334155; } "
            "QPushButton:checked { background-color: #e0f2fe; border-color: #0284c7; color: #0369a1; font-weight: bold; }"
        )

        self.room_notes_container = QFrame()
        self.room_notes_container.setStyleSheet(
            "QFrame { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 6px; }"
        )
        rn_outer_vbox = QVBoxLayout(self.room_notes_container)
        rn_outer_vbox.setContentsMargins(8, 6, 8, 6)
        rn_outer_vbox.setSpacing(6)

        hdr_row = QHBoxLayout()
        hdr_row.setSpacing(8)
        lbl_cam_h = QLabel(self.tr("Camera / Q.tà"))
        lbl_cam_h.setMinimumWidth(175)
        lbl_cam_h.setMaximumWidth(210)
        lbl_pms_h = QLabel(self.tr("Tipologia PMS"))
        lbl_pms_h.setMinimumWidth(145)
        lbl_pms_h.setMaximumWidth(205)
        lbl_stay_h = QLabel(self.tr("Nota Soggiorno"))
        lbl_clean_h = QLabel(self.tr("Nota Pulizia"))
        lbl_meal_h = QLabel(self.tr("Nota Pasti"))
        for h_lbl in (lbl_cam_h, lbl_pms_h, lbl_stay_h, lbl_clean_h, lbl_meal_h):
            h_lbl.setStyleSheet(
                "font-weight: bold; font-size: 11px; color: #475569; border: none; background: transparent;"
            )
        hdr_row.addWidget(lbl_cam_h)
        hdr_row.addWidget(lbl_pms_h)
        hdr_row.addWidget(lbl_stay_h, 1)
        hdr_row.addWidget(lbl_clean_h, 1)
        hdr_row.addWidget(lbl_meal_h, 1)
        rn_outer_vbox.addLayout(hdr_row)

        self.room_notes_scroll = QScrollArea()
        self.room_notes_scroll.setWidgetResizable(True)
        self.room_notes_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.room_notes_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        rows_holder = QWidget()
        rows_holder.setStyleSheet("background: transparent;")
        rn_vbox = QVBoxLayout(rows_holder)
        rn_vbox.setContentsMargins(0, 2, 4, 2)
        rn_vbox.setSpacing(6)

        self._room_note_edits = []
        self._room_pms_code_combos = []
        note_input_style = (
            "QLineEdit { font-weight: normal; font-size: 12px; padding: 4px 8px; "
            "border: 1px solid #cbd5e1; border-radius: 4px; background-color: #ffffff; color: #0f172a; } "
            "QLineEdit:focus { border-color: #0284c7; background-color: #ffffff; }"
        )

        for idx, r in enumerate(self.request.rooms, start=1):
            r_row = QHBoxLayout()
            r_row.setSpacing(8)
            qty_badge = f"<b>{r.quantity}x</b> " if r.quantity > 1 else ""
            occ_txt = f"{r.adults} Ad."
            if r.children > 0:
                occ_txt += f", {r.children} B."
            if r.infants > 0:
                occ_txt += f", {r.infants} I."
            r_lbl = QLabel(
                f"<b>Cam. {idx}</b> — {qty_badge}{html.escape(r.room_name)} "
                f"<span style='color:#64748b;'>({occ_txt})</span>"
            )
            r_lbl.setWordWrap(True)
            r_lbl.setMinimumWidth(175)
            r_lbl.setMaximumWidth(210)
            r_lbl.setMinimumHeight(30)
            r_lbl.setToolTip(f"{r.quantity}x {r.room_name} ({occ_txt})")
            r_lbl.setStyleSheet(
                "font-weight: normal; font-size: 11px; color: #1e293b; border: none; background: transparent;"
            )
            r_row.addWidget(r_lbl)

            pms_combo = self._build_pms_code_combo(str(getattr(r, "pms_room_code", "") or ""))
            pms_combo.setToolTip(
                self.tr(
                    "Tipologia camera esistente su TeamSystem PMS da usare per '{room}'. "
                    "Lascia 'Auto' per il riconoscimento automatico."
                ).format(room=r.room_name)
            )
            r_row.addWidget(pms_combo)
            self._room_pms_code_combos.append(pms_combo)

            s_edit = QLineEdit(r.stay_note)
            s_edit.setPlaceholderText(self.tr("Soggiorno (es. matrimoniale, culla)"))
            s_edit.setToolTip(self.tr("Nota Soggiorno (CHECKIN) applicata a tutte le {qty} camere di questa riga").format(qty=max(1, r.quantity)))
            c_edit = QLineEdit(r.cleaning_note)
            c_edit.setPlaceholderText(self.tr("Pulizia (es. 2 kit di cortesia)"))
            c_edit.setToolTip(self.tr("Nota Pulizia (HOUSEKEEPING) applicata a tutte le {qty} camere di questa riga").format(qty=max(1, r.quantity)))
            m_edit = QLineEdit(r.meal_note)
            m_edit.setPlaceholderText(self.tr("Pasti (es. celiachia)"))
            m_edit.setToolTip(self.tr("Nota Pasti (RESTAURANT) applicata a tutte le {qty} camere di questa riga").format(qty=max(1, r.quantity)))
            for ed in (s_edit, c_edit, m_edit):
                ed.setMinimumHeight(30)
                ed.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                ed.setStyleSheet(note_input_style)
                ed.textChanged.connect(lambda _t: self._on_room_notes_edited())
                r_row.addWidget(ed, 1)
            rn_vbox.addLayout(r_row)
            self._room_note_edits.append({"stay": s_edit, "cleaning": c_edit, "meal": m_edit})

        rn_vbox.addStretch()
        self.room_notes_scroll.setWidget(rows_holder)
        scroll_h = min(240, max(88, 16 + len(self.request.rooms) * 42))
        self.room_notes_scroll.setMinimumHeight(scroll_h)
        self.room_notes_scroll.setMaximumHeight(260)
        rn_outer_vbox.addWidget(self.room_notes_scroll)

        self.room_notes_container.setVisible(bool(expand_initially and self.request.rooms))
        self.room_notes_toggle_btn.setVisible(bool(self.request.rooms))
        self.room_notes_toggle_btn.toggled.connect(self._on_toggle_room_notes)
        self._update_room_notes_toggle_text()
        note_layout.addWidget(self.room_notes_toggle_btn)
        note_layout.addWidget(self.room_notes_container)
        root.addWidget(note_group)

    def _build_options_group(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce opzioni gruppo (`_build_options_group`) di `PmsInsertDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        options_group = QGroupBox(self.tr("Opzioni Inserimento PMS"))
        options_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        options_vbox = QVBoxLayout(options_group)
        options_vbox.setContentsMargins(10, 6, 10, 6)
        options_vbox.setSpacing(6)

        self.deposit_row_container = QWidget()
        deposit_vbox = QVBoxLayout(self.deposit_row_container)
        deposit_vbox.setContentsMargins(0, 0, 0, 0)
        deposit_vbox.setSpacing(4)

        deposit_row = QHBoxLayout()
        deposit_row.setContentsMargins(0, 0, 0, 0)
        deposit_row.setSpacing(8)

        verified_amount = float(self.request.payment_verified_amount or 0.0)
        manual_amount = float(getattr(self.request, "deposit_amount", 0.0) or 0.0)
        initial_amount = manual_amount if manual_amount > 0 else verified_amount
        initial_checked = bool(
            (not self.request.is_optioned)
            and self.request.register_deposit
            and initial_amount > 0
        )

        self.register_deposit_cb = QPushButton(self.tr("Inserisci Caparra Confirmatoria"))
        self.register_deposit_cb.setCheckable(True)
        self.register_deposit_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.register_deposit_cb.setToolTip(
            self.tr(
                "Attiva la registrazione della caparra confirmatoria sul conto della prenotazione PMS.\n"
                "Modalità Assistita (predefinita): compila e verifica la maschera 'Nuovo deposito' "
                "senza premere 'Emetti documento' per evitare emissioni fiscali involontarie."
            )
        )
        self.register_deposit_cb.setChecked(initial_checked)
        self.register_deposit_cb.setEnabled(not bool(self.request.is_optioned))
        self.register_deposit_cb.setStyleSheet(
            "QPushButton { color: #166534; font-weight: bold; background-color: #f0fdf4; "
            "border: 1px solid #86efac; border-radius: 5px; padding: 4px 10px; } "
            "QPushButton:hover { background-color: #dcfce7; border-color: #4ade80; } "
            "QPushButton:checked { color: #ffffff; background-color: #15803d; border: 1px solid #166534; } "
            "QPushButton:checked:hover { background-color: #166534; } "
            "QPushButton:disabled { color: #94a3b8; background-color: #f1f5f9; border-color: #cbd5e1; }"
        )
        self.register_deposit_btn = self.register_deposit_cb

        self.deposit_amount_lbl = QLabel(self.tr("Importo:"))
        self.deposit_amount_lbl.setStyleSheet("color: #334155; font-weight: normal;")
        self.deposit_amount_spin = QDoubleSpinBox()
        self.deposit_amount_spin.setDecimals(2)
        self.deposit_amount_spin.setRange(0.0, 999999.99)
        self.deposit_amount_spin.setSingleStep(10.0)
        self.deposit_amount_spin.setSuffix(" €")
        self.deposit_amount_spin.setValue(initial_amount)
        self.deposit_amount_spin.setMaximumWidth(115)
        self.deposit_amount_spin.setEnabled(initial_checked)
        self.deposit_amount_spin.setToolTip(
            self.tr("Importo della caparra confirmatoria da registrare sul conto della prenotazione.")
        )
        self.deposit_amount_spin.valueChanged.connect(lambda _v: self._update_estimated_steps())

        self.deposit_payment_method_lbl = QLabel(self.tr("Modalità:"))
        self.deposit_payment_method_lbl.setStyleSheet("color: #334155; font-weight: normal;")
        self.deposit_payment_method_combo = QComboBox()
        self.deposit_payment_method_combo.setMinimumWidth(145)
        self.deposit_payment_method_combo.setMaximumWidth(215)
        self.deposit_payment_method_combo.setEnabled(initial_checked)
        self.deposit_payment_method_combo.setStyleSheet("font-weight: normal; font-size: 12px;")
        self.deposit_payment_method_combo.setToolTip(
            self.tr(
                "Modalità di pagamento PMS da applicare alla caparra confirmatoria.\n"
                "Se la verifica Teya è assente o fallita, seleziona manualmente il metodo utilizzato dall'ospite "
                "(es. Mastercard, Visa, Bonifico, Contanti, Bancomat)."
            )
        )
        self.deposit_payment_method_combo.currentIndexChanged.connect(
            self._on_deposit_payment_method_changed
        )

        self.refresh_payment_methods_btn = QPushButton("↻")
        self.refresh_payment_methods_btn.setFixedWidth(28)
        self.refresh_payment_methods_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_payment_methods_btn.setEnabled(initial_checked)
        self.refresh_payment_methods_btn.setToolTip(
            self.tr("Aggiorna le modalità di pagamento attive dal PMS tramite Layer 1 API")
        )
        self.refresh_payment_methods_btn.setStyleSheet(
            "QPushButton { padding: 3px; font-weight: bold; border: 1px solid #cbd5e1; "
            "border-radius: 4px; background-color: #f8fafc; color: #334155; } "
            "QPushButton:hover { background-color: #e2e8f0; } "
            "QPushButton:disabled { color: #94a3b8; background-color: #f1f5f9; }"
        )
        self.refresh_payment_methods_btn.clicked.connect(
            lambda _checked=False: self.refresh_pms_payment_methods()
        )

        self.auto_emit_deposit_cb = QCheckBox(
            self.tr("Emetti documento automaticamente (conferma fiscale)")
        )
        self.auto_emit_deposit_cb.setToolTip(
            self.tr(
                "Disattivato di default per tutela fiscale: attiva solo se confermi "
                "l'emissione automatica immediata del documento di caparra sul PMS."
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
        self.auto_emit_deposit_cb.setStyleSheet("color: #9a3412; font-weight: normal;")

        self.deposit_payment_source_lbl = QLabel()
        self.deposit_payment_source_lbl.setStyleSheet("color: #64748b; font-size: 11px; font-weight: normal;")

        self._populate_payment_methods_combo([], is_live=False)

        def _on_register_deposit_toggled(checked: bool) -> None:
            """Gestisce l'evento o il callback relativo a registrazione caparra toggled (`_on_register_deposit_toggled`) di `PmsInsertDialog`.

            Args:
                checked (bool): Parametro relativo a checked (`checked`).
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
            self._update_estimated_steps()

        self.register_deposit_cb.toggled.connect(_on_register_deposit_toggled)
        deposit_row.addWidget(self.register_deposit_cb)
        deposit_row.addWidget(self.deposit_amount_lbl)
        deposit_row.addWidget(self.deposit_amount_spin)
        deposit_row.addWidget(self.deposit_payment_method_lbl)
        deposit_row.addWidget(self.deposit_payment_method_combo)
        deposit_row.addWidget(self.refresh_payment_methods_btn)
        deposit_row.addStretch()

        deposit_meta_row = QHBoxLayout()
        deposit_meta_row.setContentsMargins(0, 0, 0, 0)
        deposit_meta_row.setSpacing(10)
        deposit_meta_row.addWidget(self.auto_emit_deposit_cb)
        deposit_meta_row.addWidget(self.deposit_payment_source_lbl)
        deposit_meta_row.addStretch()

        deposit_vbox.addLayout(deposit_row)
        deposit_vbox.addLayout(deposit_meta_row)
        self.deposit_row_container.setVisible(not bool(self.request.is_optioned))
        options_vbox.addWidget(self.deposit_row_container)

        flags_row = QHBoxLayout()
        flags_row.setSpacing(14)

        self.is_optioned_cb = QCheckBox(self.tr("Inserisci come Prenotazione Opzionata"))
        self.is_optioned_cb.setChecked(bool(self.request.is_optioned))
        self.is_optioned_cb.setStyleSheet("color: #0369a1; font-weight: bold;")
        flags_row.addWidget(self.is_optioned_cb)

        self.show_browser_cb = QCheckBox(
            self.tr("Mostra finestra del browser durante l'inserimento")
        )
        self.show_browser_cb.setToolTip(
            self.tr("Mostra la finestra di Chromium durante l'automazione sul PMS per controllo visivo o debug")
        )
        self.show_browser_cb.setChecked(not self.initial_headless)
        self.show_browser_cb.setStyleSheet("font-weight: normal; color: #334155;")
        flags_row.addWidget(self.show_browser_cb)
        flags_row.addStretch()
        options_vbox.addLayout(flags_row)

        self.group_row_container = QWidget()
        grp_row = QHBoxLayout(self.group_row_container)
        grp_row.setContentsMargins(0, 0, 0, 0)
        grp_row.setSpacing(8)
        self.is_group_cb = QCheckBox(self.tr("Prenotazione di Gruppo (isGroup su TeamSystem)"))
        self.is_group_cb.setChecked(bool(getattr(self.request, "is_group", False)))
        self.is_group_cb.setStyleSheet("color: #6b21a8; font-weight: bold;")
        grp_row.addWidget(self.is_group_cb)
        grp_name_lbl = QLabel(self.tr("Nome Gruppo:"))
        grp_name_lbl.setStyleSheet("font-weight: normal; color: #334155;")
        grp_row.addWidget(grp_name_lbl)
        self.group_name_edit = QLineEdit(
            str(getattr(self.request, "group_name", None) or self.request.pms_customer_full_name or "")
        )
        self.group_name_edit.setPlaceholderText(self.tr("Denominazione gruppo su TeamSystem PMS"))
        self.group_name_edit.setMinimumHeight(26)
        self.group_name_edit.setEnabled(self.is_group_cb.isChecked())
        self.is_group_cb.toggled.connect(self.group_name_edit.setEnabled)
        grp_row.addWidget(self.group_name_edit, 1)
        self.group_row_container.setVisible(bool(getattr(self.request, "is_group", False)))
        options_vbox.addWidget(self.group_row_container)

        self.opt_dt_container = QWidget()
        dt_row = QHBoxLayout(self.opt_dt_container)
        dt_row.setContentsMargins(0, 0, 0, 0)
        dt_row.setSpacing(8)
        dt_row.addWidget(QLabel(self.tr("Scadenza Opzione:")))
        self.opt_date_edit = QDateEdit()
        self.opt_date_edit.setCalendarPopup(True)
        self.opt_date_edit.setDisplayFormat("dd/MM/yyyy")
        if self.request.option_expiration_date:
            d = self.request.option_expiration_date
            self.opt_date_edit.setDate(QDate(d.year, d.month, d.day))
        else:
            self.opt_date_edit.setDate(QDate.currentDate().addDays(3))
        self.opt_date_edit.setEnabled(bool(self.request.is_optioned))
        dt_row.addWidget(self.opt_date_edit)

        dt_row.addWidget(QLabel(self.tr("Ore (24h):")))
        self.opt_time_edit = QLineEdit(self.request.option_expiration_time or "18:00")
        self.opt_time_edit.setPlaceholderText("HH:MM")
        self.opt_time_edit.setMaximumWidth(70)
        self.opt_time_edit.setEnabled(bool(self.request.is_optioned))
        dt_row.addWidget(self.opt_time_edit)
        dt_row.addStretch()
        self.opt_dt_container.setVisible(bool(self.request.is_optioned))
        options_vbox.addWidget(self.opt_dt_container)

        if getattr(self.request, "meetings", ()):
            self.meeting_options_container = QWidget()
            mo_vbox = QVBoxLayout(self.meeting_options_container)
            mo_vbox.setContentsMargins(0, 2, 0, 0)
            mo_vbox.setSpacing(5)

            mo_row1 = QHBoxLayout()
            mo_row1.setContentsMargins(0, 0, 0, 0)
            mo_row1.setSpacing(8)

            comp_lbl = QLabel(self.tr("Azienda / Società PMS:"))
            comp_lbl.setStyleSheet("font-weight: normal; color: #334155;")
            self.company_name_edit = QLineEdit(str(getattr(self.request, "company_name", None) or ""))
            self.company_name_edit.setPlaceholderText(
                self.tr("Opzionale — crea/collega anagrafica azienda (COMPANY) su TeamSystem")
            )
            self.company_name_edit.setMinimumHeight(26)
            self.company_name_edit.setStyleSheet("font-weight: normal; font-size: 12px;")
            mo_row1.addWidget(comp_lbl)
            mo_row1.addWidget(self.company_name_edit, 1)

            self.market_segment_lbl = QLabel(self.tr("Segmento Mercato:"))
            self.market_segment_lbl.setStyleSheet("font-weight: normal; color: #334155;")
            self.market_segment_combo = QComboBox()
            self.market_segment_combo.setMinimumWidth(145)
            self.market_segment_combo.setStyleSheet("font-weight: normal; font-size: 12px;")
            self.market_segment_combo.addItem(self.tr("Nessuno"), "")
            req_seg = str(getattr(self.request, "market_segment_id", None) or "").strip()
            if req_seg:
                self.market_segment_combo.addItem(req_seg, req_seg)
                self.market_segment_combo.setCurrentIndex(1)
            self.market_segment_lbl.setVisible(bool(req_seg))
            self.market_segment_combo.setVisible(bool(req_seg))
            mo_row1.addWidget(self.market_segment_lbl)
            mo_row1.addWidget(self.market_segment_combo)
            mo_vbox.addLayout(mo_row1)

            mo_row2 = QHBoxLayout()
            mo_row2.setContentsMargins(0, 0, 0, 0)
            mo_row2.setSpacing(10)

            init_attach = bool(getattr(self.request, "attach_to_existing_reservation", False))
            self.attach_existing_cb = QCheckBox(
                self.tr("Collega sale a prenotazione PMS esistente:")
            )
            self.attach_existing_cb.setChecked(init_attach)
            self.attach_existing_cb.setStyleSheet("font-weight: normal; color: #0369a1;")
            self.attach_existing_cb.setToolTip(
                self.tr(
                    "Se attivo, aggiunge le sale meeting via createReservedResource a una prenotazione "
                    "già presente su TeamSystem invece di crearne una nuova."
                )
            )
            self.attach_pms_code_edit = QLineEdit(
                str(self.request.existing_pms_code or "") if init_attach else ""
            )
            self.attach_pms_code_edit.setPlaceholderText(self.tr("Codice PMS (es. 2026/123)"))
            self.attach_pms_code_edit.setMaximumWidth(155)
            self.attach_pms_code_edit.setMinimumHeight(25)
            self.attach_pms_code_edit.setStyleSheet("font-weight: normal; font-size: 12px;")
            self.attach_pms_code_edit.setEnabled(init_attach)
            self.attach_existing_cb.toggled.connect(self._on_attach_existing_toggled)

            self.allow_meeting_overbooking_cb = QCheckBox(
                self.tr("Consenti overbooking sale meeting")
            )
            self.allow_meeting_overbooking_cb.setChecked(
                bool(getattr(self.request, "allow_meeting_overbooking", False))
            )
            self.allow_meeting_overbooking_cb.setStyleSheet("font-weight: normal; color: #9a3412;")
            self.allow_meeting_overbooking_cb.setToolTip(
                self.tr(
                    "Disattivato di default (overbooking=ERROR): blocca l'inserimento se la sala è già occupata. "
                    "Attiva solo se desideri forzare la prenotazione in sovrapposizione (overbooking=ALLOW)."
                )
            )

            conv_cb_existing = getattr(self, "convert_option_cb", None)
            if conv_cb_existing is not None and conv_cb_existing.isChecked():
                self.attach_existing_cb.setChecked(False)
                self.attach_existing_cb.setEnabled(False)
                self.attach_pms_code_edit.setEnabled(False)

            mo_row2.addWidget(self.attach_existing_cb)
            mo_row2.addWidget(self.attach_pms_code_edit)
            mo_row2.addWidget(self.allow_meeting_overbooking_cb)
            mo_row2.addStretch()
            mo_vbox.addLayout(mo_row2)

            options_vbox.addWidget(self.meeting_options_container)

        root.addWidget(options_group)

        self.is_optioned_cb.toggled.connect(self._on_option_settings_changed)
        self.opt_date_edit.dateChanged.connect(lambda _d: self._on_option_settings_changed())
        self.opt_time_edit.textChanged.connect(lambda _t: self._on_option_settings_changed())

    def _build_progress_and_actions(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce avanzamento e actions (`_build_progress_and_actions`) di `PmsInsertDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        prog_group = QGroupBox(self.tr("Stato Avanzamento Automazione PMS"))
        prog_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        prog_layout = QVBoxLayout(prog_group)
        prog_layout.setContentsMargins(10, 6, 10, 6)
        prog_layout.setSpacing(4)

        status_header_row = QHBoxLayout()
        self.current_step_lbl = QLabel(
            self.tr("Pronto per l'inserimento. Premi 'Avvia Inserimento in PMS' per iniziare.")
        )
        self.current_step_lbl.setWordWrap(True)
        self.current_step_lbl.setStyleSheet("color: #334155; font-weight: bold; font-size: 12px;")
        status_header_row.addWidget(self.current_step_lbl, stretch=1)

        self.elapsed_lbl = QLabel("⏱ 00:00")
        self.elapsed_lbl.setStyleSheet(
            "color: #475569; font-family: Consolas, monospace; font-weight: bold; font-size: 12px;"
        )
        status_header_row.addWidget(self.elapsed_lbl)
        prog_layout.addLayout(status_header_row)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, self._compute_estimated_steps())
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%v / %m fasi (%p%)")
        self.progress_bar.setMinimumHeight(20)
        self._set_progress_bar_color("#0284c7")
        prog_layout.addWidget(self.progress_bar)

        self.step_log = QPlainTextEdit()
        self.step_log.setReadOnly(True)
        self.step_log.setMinimumHeight(80)
        self.step_log.setPlaceholderText(
            self.tr("Il registro dettagliato delle operazioni sul PMS apparirà qui in tempo reale...")
        )
        self.step_log.setStyleSheet(
            "QPlainTextEdit { background-color: #0f172a; color: #e2e8f0; "
            "font-family: Consolas, 'Courier New', monospace; font-size: 11px; "
            "border-radius: 6px; padding: 6px; font-weight: normal; }"
        )
        prog_layout.addWidget(self.step_log)
        root.addWidget(prog_group, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.close_btn = QPushButton(self.tr("Annulla"))
        self.close_btn.setStyleSheet("padding: 8px 18px; font-weight: bold; border-radius: 6px;")
        self.close_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.close_btn)

        if self.request.is_optioned:
            init_btn_txt = self.tr("Inserisci in PMS come Opzione")
        elif self.request.convert_existing_option:
            init_btn_txt = self.tr("Converti Opzione in Confermata nel PMS")
        else:
            init_btn_txt = self.tr("Avvia Inserimento in PMS")

        self.start_btn = QPushButton(init_btn_txt)
        self.start_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
        conv_cb = getattr(self, "convert_option_cb", None)
        if conv_cb is not None:
            def _on_conv_toggled(checked: bool) -> None:
                """Gestisce l'evento o il callback relativo a conv toggled (`_on_conv_toggled`) di `PmsInsertDialog`.

                Args:
                    checked (bool): Parametro relativo a checked (`checked`).
                """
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
            conv_cb.toggled.connect(_on_conv_toggled)
        self.start_btn.setStyleSheet(
            "background-color: #7c3aed; color: #ffffff; font-weight: bold; padding: 8px 20px; border-radius: 6px;"
        )
        self.start_btn.clicked.connect(self.start_insertion)
        btn_row.addWidget(self.start_btn)
        root.addLayout(btn_row)

    def _on_toggle_room_notes(self, checked: bool) -> None:
        """Gestisce l'evento o il callback relativo a commutazione camera note (`_on_toggle_room_notes`) di `PmsInsertDialog`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        if hasattr(self, "room_notes_container"):
            self.room_notes_container.setVisible(checked)
            if checked:
                screen = QApplication.primaryScreen()
                max_h = (screen.availableGeometry().height() - 60) if screen is not None else 820
                desired_h = min(max_h, max(self.height(), 740))
                if desired_h > self.height():
                    self.resize(self.width(), desired_h)
        self._update_room_notes_toggle_text()

    def _on_room_notes_edited(self) -> None:
        """Gestisce l'evento o il callback relativo a camera note edited (`_on_room_notes_edited`) di `PmsInsertDialog`.
        """
        self._update_room_notes_toggle_text()
        self._update_estimated_steps()

    def _has_active_room_notes(self) -> bool:
        """Verifica la condizione relativa a attivo camera note (`_has_active_room_notes`) di `PmsInsertDialog`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if hasattr(self, "_room_note_edits") and self._room_note_edits:
            return any(
                bool(
                    ed["stay"].text().strip()
                    or ed["cleaning"].text().strip()
                    or ed["meal"].text().strip()
                )
                for ed in self._room_note_edits
            )
        return any(
            bool(r.stay_note.strip() or r.cleaning_note.strip() or r.meal_note.strip())
            for r in self.request.rooms
        )

    def _update_room_notes_toggle_text(self) -> None:
        """Aggiorna e sincronizza camera note commutazione testo (`_update_room_notes_toggle_text`) di `PmsInsertDialog`.
        """
        if not hasattr(self, "room_notes_toggle_btn"):
            return
        has_content = self._has_active_room_notes()
        expanded = self.room_notes_toggle_btn.isChecked()
        arrow = "▲" if expanded else "▼"
        status = f" ({self.tr('compilate')})" if has_content else f" ({self.tr('opzionali')})"
        self.room_notes_toggle_btn.setText(
            f"📝 {self.tr('Note Alloggi per Camera (Soggiorno, Pulizia, Pasti)')}{status} {arrow}"
        )

    def _has_active_meeting_notes(self) -> bool:
        """Verifica se almeno una riga sala meeting contiene note PMS compilate (`_has_active_meeting_notes`).

        Returns:
            bool: `True` se presente almeno una nota su una sala meeting, `False` altrimenti.
        """
        if getattr(self, "_meeting_row_widgets", None):
            return any(
                bool(
                    entry["stay"].text().strip()
                    or entry["cleaning"].text().strip()
                    or entry["meal"].text().strip()
                )
                for entry in self._meeting_row_widgets
            )
        return any(
            bool(m.stay_note.strip() or m.cleaning_note.strip() or m.meal_note.strip())
            for m in (getattr(self.request, "meetings", ()) or ())
        )

    def _on_attach_existing_toggled(self, checked: bool) -> None:
        """Abilita il campo codice PMS esistente e aggiorna il pulsante avvio quando si collegano sale a prenotazione esistente (`_on_attach_existing_toggled`).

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

    def _compute_estimated_steps(self) -> int:
        """Calcola estimated passi (`_compute_estimated_steps`) di `PmsInsertDialog`.

        Returns:
            int: Valore numerico o monetario calcolato.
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
        """Aggiorna e sincronizza estimated passi (`_update_estimated_steps`) di `PmsInsertDialog`."""
        if hasattr(self, "progress_bar") and not self.is_running():
            self.progress_bar.setMaximum(self._compute_estimated_steps())

    def _apply_status_indicator_style(self, status_text: str) -> None:
        """Esegue la procedura di stato indicator stile grafico (`_apply_status_indicator_style`) di `PmsInsertDialog`.

        Args:
            status_text (str): Stringa o testo per stato testo (`status_text`).
        """
        if not hasattr(self, "status_indicator_combo"):
            return
        palette = {
            "Confermata": ("#dcfce7", "#166534", "#16a34a"),
            "Opzionata": ("#fef9c3", "#854d0e", "#eab308"),
            "Cancellata": ("#fee2e2", "#991b1b", "#dc2626"),
            "No Show": ("#f1f5f9", "#334155", "#64748b"),
        }
        bg, fg, border = palette.get(status_text, ("#f8fafc", "#334155", "#cbd5e1"))
        self.status_indicator_combo.setStyleSheet(
            f"QComboBox {{ background-color: {bg}; color: {fg}; border: 1px solid {border}; "
            f"border-radius: 6px; padding: 3px 10px; font-weight: bold; font-size: 12px; }}"
        )

    def _on_status_indicator_changed(self, status_text: str) -> None:
        """Gestisce l'evento o il callback relativo a stato indicator modificato (`_on_status_indicator_changed`) di `PmsInsertDialog`.

        Args:
            status_text (str): Stringa o testo per stato testo (`status_text`).
        """
        self._apply_status_indicator_style(status_text)
        if not hasattr(self, "is_optioned_cb"):
            return
        if status_text == "Opzionata" and not self.is_optioned_cb.isChecked():
            self.is_optioned_cb.setChecked(True)
        elif status_text == "Confermata" and self.is_optioned_cb.isChecked():
            self.is_optioned_cb.setChecked(False)

    def _on_option_settings_changed(self, *_args) -> None:
        """Gestisce l'evento o il callback relativo a opzione impostazioni modificato (`_on_option_settings_changed`) di `PmsInsertDialog`.

        Args:
            *_args: Parametro relativo a argomenti (`_args`).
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
        dep_spin = getattr(self, "deposit_amount_spin", None)
        if dep_spin is not None:
            dep_spin.setEnabled(bool((not is_opt) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
        dep_pm_combo = getattr(self, "deposit_payment_method_combo", None)
        if dep_pm_combo is not None:
            dep_pm_combo.setEnabled(bool((not is_opt) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
        dep_pm_refresh = getattr(self, "refresh_payment_methods_btn", None)
        if dep_pm_refresh is not None:
            dep_pm_refresh.setEnabled(bool((not is_opt) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
        auto_emit_cb = getattr(self, "auto_emit_deposit_cb", None)
        if auto_emit_cb is not None:
            auto_emit_cb.setEnabled(bool((not is_opt) and reg_dep_cb is not None and reg_dep_cb.isChecked()))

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

    @staticmethod
    def _infer_payment_method_hint_from_note(note_text: str) -> Optional[str]:
        """Deduce un eventuale suggerimento di modalità di pagamento PMS dalle note prenotazione (`_infer_payment_method_hint_from_note`).

        Args:
            note_text (str): Testo delle note prenotazione.

        Returns:
            Optional[str]: Nome modalità suggerita oppure `None` se nessun indizio chiaro è presente.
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
        """Registra la scelta manuale della modalità di pagamento da parte dell'operatore (`_on_deposit_payment_method_changed`).

        Args:
            _index (int): Indice selezionato nella `QComboBox`.
        """
        self._user_edited_payment_method = True
        self._update_payment_source_hint()

    def _update_payment_source_hint(self) -> None:
        """Aggiorna l'etichetta informativa sulla provenienza della modalità di pagamento caparra (`_update_payment_source_hint`)."""
        lbl = getattr(self, "deposit_payment_source_lbl", None)
        if lbl is None:
            return
        live_tag = self.tr(" (elenco PMS live)") if self._pms_payment_methods_loaded_live else ""
        if self.request.payment_card_circuit:
            if self._user_edited_payment_method:
                sel_name, _sel_id = self.selected_deposit_payment_method()
                lbl.setText(
                    self.tr("Modalità manuale: {method}{live}").format(
                        method=sel_name or "-",
                        live=live_tag,
                    )
                )
                lbl.setStyleSheet("color: #0369a1; font-size: 11px; font-weight: normal;")
            else:
                lbl.setText(
                    self.tr("✓ Circuito da verifica gateway: {circuit}{live}").format(
                        circuit=self.request.payment_card_circuit,
                        live=live_tag,
                    )
                )
                lbl.setStyleSheet("color: #15803d; font-size: 11px; font-weight: normal;")
        else:
            lbl.setText(
                self.tr("Seleziona la modalità PMS utilizzata dall'ospite{live}").format(live=live_tag)
            )
            lbl.setStyleSheet("color: #b45309; font-size: 11px; font-weight: normal;")

    def _select_combo_method(self, target_id: Optional[str], target_name: Optional[str]) -> bool:
        """Seleziona nella combo la modalità corrispondente per ID, nome esatto o famiglia (`_select_combo_method`).

        Args:
            target_id (Optional[str]): Eventuale `paymentActiveId` PMS.
            target_name (Optional[str]): Eventuale nome modalità PMS.

        Returns:
            bool: `True` se è stata trovata e selezionata una voce compatibile, `False` altrimenti.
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
        """Popola la `QComboBox` delle modalità di pagamento PMS preservando la scelta utente (`_populate_payment_methods_combo`).

        Args:
            methods (list[dict[str, Any]]): Elenco di dizionari `{id, name, payment_type_code}` dal PMS.
            is_live (bool): `True` se l'elenco proviene dalla query Layer 1 `PaymentActives`.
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
            normalized_items.append(
                {"id": req_method_id, "name": req_method, "payment_type_code": ""}
            )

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
        """Restituisce nome e ID della modalità di pagamento PMS attualmente selezionata (`selected_deposit_payment_method`).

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
        """Interroga il servizio PMS in modalità Layer 1 pura per ottenere le modalità di pagamento attive (`_fetch_payment_methods_sync`).

        Args:
            force_refresh (bool): Se `True`, ignora eventuali cache lato Server/client.

        Returns:
            list[dict[str, Any]]: Elenco modalità di pagamento PMS oppure lista vuota in caso di fallback.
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
        """Applica le modalità di pagamento PMS caricate in background nella `QComboBox` (`_on_payment_methods_loaded`).

        Args:
            methods (Any): Lista di modalità restituita dal worker di caricamento Layer 1.
        """
        self._payment_methods_worker = None
        btn = getattr(self, "refresh_payment_methods_btn", None)
        if btn is not None:
            is_opt = self.is_optioned_cb.isChecked() if hasattr(self, "is_optioned_cb") else False
            reg_dep_cb = getattr(self, "register_deposit_cb", None)
            btn.setEnabled(bool((not self.is_running()) and (not is_opt) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
            btn.setText("↻")
        if isinstance(methods, list) and methods:
            self._populate_payment_methods_combo(methods, is_live=True)

    def _load_pms_payment_methods_async(self, *, force_refresh: bool = False) -> None:
        """Avvia il caricamento asincrono Layer 1 delle modalità di pagamento PMS (`_load_pms_payment_methods_async`).

        Args:
            force_refresh (bool): Se `True`, richiede l'aggiornamento live bypassando la cache.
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
        """Ricarica esplicitamente l'elenco delle modalità di pagamento attive dal PMS via Layer 1 (`refresh_pms_payment_methods`)."""
        if not self._run_async:
            methods = self._fetch_payment_methods_sync(force_refresh=True)
            self._on_payment_methods_loaded(methods)
            return
        self._load_pms_payment_methods_async(force_refresh=True)

    def _fetch_time_resources_sync(self, *, force_refresh: bool = False) -> dict[str, Any]:
        """Interroga il Server HTTP via Layer 1 per ottenere sale meeting fisiche, layout e segmenti mercato PMS (`_fetch_time_resources_sync`).

        Args:
            force_refresh (bool): Se `True`, ignora eventuali cache lato Server.

        Returns:
            dict[str, Any]: Dizionario con `meeting_rooms`, `layouts`, `market_segments` e `warning`.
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
            return {"ok": False, "meeting_rooms": [], "layouts": [], "market_segments": []}
        return {"ok": False, "meeting_rooms": [], "layouts": [], "market_segments": []}

    def _populate_time_resources_controls(self, payload: dict[str, Any]) -> None:
        """Popola i combobox di sale fisiche PMS, layout e segmenti mercato preservando le selezioni correnti (`_populate_time_resources_controls`).

        Args:
            payload (dict[str, Any]): Risposta normalizzata di `get_time_resources`.
        """
        rooms_raw = [r for r in (payload.get("meeting_rooms") or []) if isinstance(r, dict)]
        layouts_raw = [lay for lay in (payload.get("layouts") or []) if isinstance(lay, dict)]
        segments_raw = [seg for seg in (payload.get("market_segments") or []) if isinstance(seg, dict)]
        self._pms_time_rooms = rooms_raw
        self._pms_layouts = layouts_raw
        self._pms_market_segments = segments_raw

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

        if hasattr(self, "market_segment_combo") and hasattr(self, "market_segment_lbl"):
            seg_combo: QComboBox = self.market_segment_combo
            cur_seg = str(seg_combo.currentData() or getattr(self.request, "market_segment_id", None) or "").strip()
            seg_combo.blockSignals(True)
            try:
                seg_combo.clear()
                seg_combo.addItem(self.tr("Nessuno"), "")
                sel_seg_idx = 0
                for seg in segments_raw:
                    s_id = str(seg.get("id") or "").strip()
                    s_name = str(seg.get("name") or "").strip()
                    if not s_id:
                        continue
                    seg_combo.addItem(s_name or s_id, s_id)
                    if cur_seg and s_id == cur_seg:
                        sel_seg_idx = seg_combo.count() - 1
                if cur_seg and sel_seg_idx == 0:
                    seg_combo.addItem(cur_seg, cur_seg)
                    sel_seg_idx = seg_combo.count() - 1
                seg_combo.setCurrentIndex(sel_seg_idx)
            finally:
                seg_combo.blockSignals(False)
            show_seg = bool(segments_raw or cur_seg)
            self.market_segment_lbl.setVisible(show_seg)
            self.market_segment_combo.setVisible(show_seg)

        status_lbl = getattr(self, "meetings_pms_status_lbl", None)
        if status_lbl is not None:
            if rooms_raw:
                status_lbl.setText(
                    self.tr("✓ {count} sale meeting fisiche caricate da TeamSystem PMS.").format(
                        count=len(rooms_raw)
                    )
                )
                status_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #15803d;")
            elif payload.get("warning"):
                status_lbl.setText(f"⚠️ {payload.get('warning')}")
                status_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #b45309;")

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
            force_refresh (bool): Se `True`, forza l'aggiornamento live bypassando la cache.
        """
        if self._time_resources_worker is not None and self._time_resources_worker.isRunning():
            return
        btn = getattr(self, "refresh_time_resources_btn", None)
        if btn is not None:
            btn.setEnabled(False)
            btn.setText(self.tr("… Caricamento"))
        worker = create_background_task(
            lambda: self._fetch_time_resources_sync(force_refresh=force_refresh),
            error_fallback=lambda _exc: {"ok": False, "meeting_rooms": [], "layouts": [], "market_segments": []},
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
        """Esegue la verifica sincrona di disponibilità su TeamSystem per ogni riga sala meeting (`_check_meetings_availability_sync`).

        Args:
            specs (list[dict[str, Any]]): Parametri per ciascuna riga (`start_date`, `end_date`, `start_time`, `end_time`, `resource_type_id`, `resource_id`).

        Returns:
            list[dict[str, Any]]: Risultati ordinati per indice riga.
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
        """Aggiorna i badge di disponibilità per ogni riga sala meeting (`_on_meetings_availability_checked`).

        Args:
            results (Any): Elenco dizionari esito controllo disponibilità dal PMS.
        """
        self._meeting_avail_worker = None
        btn = getattr(self, "check_meeting_avail_btn", None)
        if btn is not None:
            btn.setEnabled(not self.is_running())
            btn.setText(self.tr("🔍 Verifica Disponibilità"))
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
                lbl.setText(self.tr("✓ Libera"))
                lbl.setStyleSheet(
                    "font-weight: bold; font-size: 11px; color: #166534; "
                    "background-color: #dcfce7; border: 1px solid #86efac; border-radius: 4px; padding: 2px 6px;"
                )
                lbl.setToolTip(
                    self.tr("Sale libere nella fascia: {rooms}").format(rooms=", ".join(free_list))
                    if free_list
                    else self.tr("Sala disponibile nella fascia richiesta")
                )
            elif checked and avail is False:
                lbl.setText(self.tr("⚠️ Occupata"))
                lbl.setStyleSheet(
                    "font-weight: bold; font-size: 11px; color: #991b1b; "
                    "background-color: #fee2e2; border: 1px solid #fca5a5; border-radius: 4px; padding: 2px 6px;"
                )
                tip = (
                    self.tr("Sala già occupata! Alternative libere: {rooms}").format(rooms=", ".join(free_list))
                    if free_list
                    else self.tr("Nessuna sala libera nella fascia oraria selezionata.")
                )
                lbl.setToolTip(tip)
            else:
                lbl.setText(self.tr("? N/D"))
                lbl.setStyleSheet(
                    "font-weight: bold; font-size: 11px; color: #92400e; "
                    "background-color: #fef3c7; border: 1px solid #fcd34d; border-radius: 4px; padding: 2px 6px;"
                )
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

    def _set_progress_bar_color(self, hex_color: str) -> None:
        """Imposta e aggiorna avanzamento barra colore (`_set_progress_bar_color`) di `PmsInsertDialog`.

        Args:
            hex_color (str): Parametro relativo a hex colore (`hex_color`).
        """
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ border: 1px solid #cbd5e1; border-radius: 5px; "
            f"text-align: center; background-color: #f1f5f9; font-weight: bold; color: #0f172a; }} "
            f"QProgressBar::chunk {{ background-color: {hex_color}; border-radius: 4px; }}"
        )

    def _append_log(self, line: str) -> None:
        """Esegue l'operazione di accodamento log (`_append_log`) di `PmsInsertDialog`.

        Args:
            line (str): Parametro relativo a riga (`line`).
        """
        ts = datetime.now().strftime("%H:%M:%S")
        self.step_log.appendPlainText(f"[{ts}] {line}")
        sb = self.step_log.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

    def _on_tick_elapsed(self) -> None:
        """Gestisce l'evento o il callback relativo a ciclo di controllo (tick) elapsed (`_on_tick_elapsed`) di `PmsInsertDialog`.
        """
        self._elapsed_seconds += 1
        mins, secs = divmod(self._elapsed_seconds, 60)
        self.elapsed_lbl.setText(f"⏱ {mins:02d}:{secs:02d}")

    def is_running(self) -> bool:
        """Verifica la condizione relativa a in esecuzione (`is_running`) di `PmsInsertDialog`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self._worker is not None and self._worker.isRunning()

    def start_insertion(self) -> None:
        """Avvia, configura o prepara inserimento (`start_insertion`) di `PmsInsertDialog`."""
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

        company_name_val = (
            (self.company_name_edit.text().strip() or None)
            if hasattr(self, "company_name_edit")
            else getattr(self.request, "company_name", None)
        )
        market_segment_val = (
            (str(self.market_segment_combo.currentData() or "").strip() or None)
            if hasattr(self, "market_segment_combo")
            else getattr(self.request, "market_segment_id", None)
        )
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
            market_segment_id=market_segment_val,
            allow_meeting_overbooking=allow_meeting_overbooking_val,
            attach_to_existing_reservation=attach_existing,
        )
        self._active_request = active_request
        headless_mode = not self.show_browser_cb.isChecked()

        # Lock inputs during execution
        self.start_btn.setEnabled(False)
        self.close_btn.setEnabled(False)
        self.note_edit.setReadOnly(True)
        for edits in self._room_note_edits:
            edits["stay"].setReadOnly(True)
            edits["cleaning"].setReadOnly(True)
            edits["meal"].setReadOnly(True)
        for pms_cb in getattr(self, "_room_pms_code_combos", ()):
            pms_cb.setEnabled(False)
        for m_entry in getattr(self, "_meeting_row_widgets", ()):
            m_entry["resource_combo"].setEnabled(False)
            m_entry["start_date_edit"].setEnabled(False)
            m_entry["end_date_edit"].setEnabled(False)
            m_entry["start_time_edit"].setEnabled(False)
            m_entry["end_time_edit"].setEnabled(False)
            m_entry["layout_combo"].setEnabled(False)
            if m_entry.get("master_room_combo") is not None:
                m_entry["master_room_combo"].setEnabled(False)
            m_entry["stay"].setReadOnly(True)
            m_entry["cleaning"].setReadOnly(True)
            m_entry["meal"].setReadOnly(True)
        for m_attr in (
            "refresh_time_resources_btn",
            "check_meeting_avail_btn",
            "company_name_edit",
            "market_segment_combo",
            "attach_existing_cb",
            "attach_pms_code_edit",
            "allow_meeting_overbooking_cb",
        ):
            mw = getattr(self, m_attr, None)
            if mw is not None:
                mw.setEnabled(False)
        if hasattr(self, "is_group_cb"):
            self.is_group_cb.setEnabled(False)
        if hasattr(self, "group_name_edit"):
            self.group_name_edit.setEnabled(False)
        self.show_browser_cb.setEnabled(False)
        for attr_name in (
            "auto_emit_deposit_cb",
            "register_deposit_cb",
            "convert_option_cb",
            "deposit_amount_spin",
            "deposit_payment_method_combo",
            "refresh_payment_methods_btn",
        ):
            w = getattr(self, attr_name, None)
            if w is not None:
                w.setEnabled(False)
        if hasattr(self, "is_optioned_cb"):
            self.is_optioned_cb.setEnabled(False)
        if hasattr(self, "opt_date_edit"):
            self.opt_date_edit.setEnabled(False)
        if hasattr(self, "opt_time_edit"):
            self.opt_time_edit.setEnabled(False)
        if hasattr(self, "status_indicator_combo"):
            self.status_indicator_combo.setEnabled(False)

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
        self._set_progress_bar_color("#0284c7")

        self._elapsed_seconds = 0
        self.elapsed_lbl.setText("⏱ 00:00")
        self._elapsed_timer.start()

        mode_desc = (
            self.tr("in background (headless)")
            if headless_mode
            else self.tr("con finestra browser visibile")
        )
        self._append_log(
            self.tr(
                "Avvio inserimento Conferma #{ref} per {guest} ({mode})..."
            ).format(
                ref=active_request.document_hash,
                guest=active_request.pms_customer_full_name,
                mode=mode_desc,
            )
        )
        self.current_step_lbl.setText(
            self.tr("⏳ Inizializzazione automazione TeamSystem PMS (il PMS potrebbe richiedere 20-45 secondi)...")
        )
        self.current_step_lbl.setStyleSheet("color: #0284c7; font-weight: bold; font-size: 12px;")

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
        """Gestisce l'evento o il callback relativo a passo avanzamento (`_on_step_progress`) di `PmsInsertDialog`.

        Args:
            step (int): Indice numerico del passo corrente nell'operazione multi-step.
            total (int): Numero totale di passi previsti per l'operazione.
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        """
        effective_max, display_val = compute_clamped_step_progress(
            step, total, self.progress_bar.maximum()
        )
        if self.progress_bar.maximum() != effective_max:
            self.progress_bar.setMaximum(effective_max)
        self.progress_bar.setValue(display_val)
        self.current_step_lbl.setText(
            self.tr("⏳ Fase {step}/{total}: {msg}").format(
                step=step, total=total, msg=message
            )
        )
        self._append_log(f"[Fase {step}/{total}] {message}")

    def _on_insertion_finished(self, result: PmsInsertionResult) -> None:
        """Gestisce l'evento o il callback relativo a inserimento completato (`_on_insertion_finished`) di `PmsInsertDialog`.

        Args:
            result (PmsInsertionResult): Parametro relativo a risultato (`result`).
        """
        self._elapsed_timer.stop()
        self._worker = None
        self.last_result = result
        self.close_btn.setEnabled(True)
        self.note_edit.setReadOnly(False)
        for edits in getattr(self, "_room_note_edits", ()):
            edits["stay"].setReadOnly(False)
            edits["cleaning"].setReadOnly(False)
            edits["meal"].setReadOnly(False)
        for pms_cb in getattr(self, "_room_pms_code_combos", ()):
            pms_cb.setEnabled(True)
        for m_entry in getattr(self, "_meeting_row_widgets", ()):
            m_entry["resource_combo"].setEnabled(True)
            m_entry["start_date_edit"].setEnabled(True)
            m_entry["end_date_edit"].setEnabled(True)
            m_entry["start_time_edit"].setEnabled(True)
            m_entry["end_time_edit"].setEnabled(True)
            m_entry["layout_combo"].setEnabled(True)
            if m_entry.get("master_room_combo") is not None:
                m_entry["master_room_combo"].setEnabled(True)
            m_entry["stay"].setReadOnly(False)
            m_entry["cleaning"].setReadOnly(False)
            m_entry["meal"].setReadOnly(False)
        for m_attr in (
            "refresh_time_resources_btn",
            "check_meeting_avail_btn",
            "company_name_edit",
            "market_segment_combo",
            "allow_meeting_overbooking_cb",
        ):
            mw = getattr(self, m_attr, None)
            if mw is not None:
                mw.setEnabled(True)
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
        self.show_browser_cb.setEnabled(True)
        is_opt_now = self.is_optioned_cb.isChecked() if hasattr(self, "is_optioned_cb") else False
        reg_dep_cb = getattr(self, "register_deposit_cb", None)
        if reg_dep_cb is not None:
            reg_dep_cb.setEnabled(not is_opt_now)
        dep_spin = getattr(self, "deposit_amount_spin", None)
        if dep_spin is not None:
            dep_spin.setEnabled(bool((not is_opt_now) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
        dep_pm_combo = getattr(self, "deposit_payment_method_combo", None)
        if dep_pm_combo is not None:
            dep_pm_combo.setEnabled(bool((not is_opt_now) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
        dep_pm_refresh = getattr(self, "refresh_payment_methods_btn", None)
        if dep_pm_refresh is not None:
            dep_pm_refresh.setEnabled(bool((not is_opt_now) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
        auto_emit_cb = getattr(self, "auto_emit_deposit_cb", None)
        if auto_emit_cb is not None:
            auto_emit_cb.setEnabled(bool((not is_opt_now) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
        conv_cb = getattr(self, "convert_option_cb", None)
        if conv_cb is not None:
            conv_cb.setEnabled(True)
        if hasattr(self, "is_optioned_cb"):
            self.is_optioned_cb.setEnabled(True)
        if hasattr(self, "opt_date_edit") and hasattr(self, "is_optioned_cb"):
            self.opt_date_edit.setEnabled(is_opt_now)
        if hasattr(self, "opt_time_edit") and hasattr(self, "is_optioned_cb"):
            self.opt_time_edit.setEnabled(is_opt_now)
        if hasattr(self, "status_indicator_combo"):
            self.status_indicator_combo.setEnabled(True)

        if result.success:
            self.progress_bar.setValue(self.progress_bar.maximum())
            self._set_progress_bar_color("#16a34a")
            self.current_step_lbl.setText(
                self.tr("✅ Prenotazione inserita e salvata con successo in TeamSystem PMS!")
            )
            self.current_step_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 12px;")
            self._append_log(f"✅ COMPLETATO ({result.execution_time_sec:.1f}s): {result.message}")
            c_ins = int(getattr(result, "charges_inserted_count", 0) or 0)
            c_skip = int(getattr(result, "charges_skipped_count", 0) or 0)
            c_err = int(getattr(result, "charges_error_count", 0) or 0)
            if c_ins or c_skip or c_err:
                self._append_log(
                    f"🧾 Addebiti POS PMS: {c_ins} inseriti, {c_skip} già presenti/saltati, {c_err} errori."
                )
            for w in result.warnings:
                self._append_log(f"⚠️ Avviso: {w}")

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
            self._set_progress_bar_color("#dc2626")
            self.current_step_lbl.setText(
                self.tr("❌ Inserimento interrotto - consulta il registro qui sotto e riprova.")
            )
            self.current_step_lbl.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 12px;")
            self._append_log(f"❌ ERRORE: {result.message}")
            for w in result.warnings:
                self._append_log(f"⚠️ Avviso: {w}")

            self.start_btn.setEnabled(True)
            self.start_btn.setText(self.tr("Riprova Inserimento in PMS"))
            self.close_btn.setText(self.tr("Chiudi"))
            QMessageBox.warning(
                self,
                self.tr("Errore Inserimento PMS"),
                result.message,
            )

    def _stop_payment_methods_worker(self) -> None:
        """Arresto pulito e non bloccante di un eventuale caricamento in background delle modalità di pagamento (`_stop_payment_methods_worker`)."""
        worker = getattr(self, "_payment_methods_worker", None)
        if worker is not None:
            stop_background_task(worker)
            self._payment_methods_worker = None

    def _stop_meeting_workers(self) -> None:
        """Arresto pulito dei worker background di caricamento sale meeting e verifica disponibilità (`_stop_meeting_workers`)."""
        for attr in ("_time_resources_worker", "_meeting_avail_worker"):
            worker = getattr(self, attr, None)
            if worker is not None:
                stop_background_task(worker)
                setattr(self, attr, None)

    def reject(self) -> None:
        """Esegue l'operazione di rifiuto (`reject`) di `PmsInsertDialog`."""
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
        """Gestisce l'evento di chiusura della finestra PyQt6 di `PmsInsertDialog` arrestando eventuali task attivi.

        Args:
            event (QCloseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if self.is_running():
            event.ignore()
            self.reject()
            return
        self._stop_payment_methods_worker()
        self._stop_meeting_workers()
        super().closeEvent(event)
