"""Modulo `features/quotes/ui/pms_insert_dialog.py` dedicato a PMS TeamSystem inserimento finestra di dialogo (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import html
from dataclasses import replace
from datetime import date, datetime
from typing import Any, Optional

from PyQt6.QtCore import QDate, Qt, QTimer
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client_config import is_http_thin_client
from core.paths import resource_path
from core.ui_ports import create_background_task
from features.quotes.domain.pms import (
    PMS_RESERVATION_STATUSES,
    PmsInsertionResult,
    PmsReservationRequest,
    apply_option_release_statement_to_note,
)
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
        parent=None,
    ) -> None:
        """Inizializza una nuova istanza di `PmsInsertDialog` configurando lo stato interno e le dipendenze.

        Args:
            request (PmsReservationRequest): Oggetto richiesta (DTO di dominio o `fastapi.Request` HTTP).
            pms_service (Optional[Any]): Servizio PMS locale o `PmsServiceClient` HTTP.
            initial_headless (bool): Parametro relativo a iniziale headless (`initial_headless`).
            already_inserted_at (Optional[datetime]): Data o timestamp di riferimento per already inserito at (`already_inserted_at`).
            already_inserted_notes (Optional[str]): Parametro relativo a already inserito note (`already_inserted_notes`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.request = request
        if pms_service is not None:
            self.pms_service = pms_service
        elif is_http_thin_client():
            self.pms_service = get_pms_service_client()
        else:
            from features.quotes.pms_service import PmsApplicationService

            self.pms_service = PmsApplicationService()
        self.initial_headless = initial_headless
        self.already_inserted_at = already_inserted_at
        self.already_inserted_notes = already_inserted_notes
        self.last_result: Optional[PmsInsertionResult] = None
        self._worker: Optional[Any] = None
        self._elapsed_seconds: int = 0
        self._room_note_edits: list[dict[str, QLineEdit]] = []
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
        self.setWindowTitle(
            self.tr("Inserimento {doc_type} in TeamSystem PMS - #{ref}").format(
                doc_type=doc_type_label,
                ref=self.request.document_hash,
            )
        )
        self.setMinimumSize(640, 480)
        self.resize(680, 540)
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
            if is_http_thin_client():
                from api_sdk.remote_catalogs import CatalogHttpCache

                settings = CatalogHttpCache.get_system_settings()
                return str(getattr(settings, "pms_option_release_note_template", None) or "").strip()
            from core.db.engine import get_session
            from core.db.models import SystemSettings

            session = get_session()
            try:
                settings = session.query(SystemSettings).first()
                return str(getattr(settings, "pms_option_release_note_template", None) or "").strip()
            finally:
                session.close()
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
        self._build_notes_group(root)
        self._build_options_group(root)
        self._build_progress_and_actions(root)
        if self.request.is_optioned:
            self._on_option_settings_changed()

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
        if self.request.convert_existing_option and self.request.existing_pms_code:
            conv_frame = QFrame()
            conv_frame.setStyleSheet(
                "QFrame { background-color: #f0fdf4; border: 1px solid #16a34a; border-radius: 6px; padding: 6px; }"
            )
            conv_layout = QVBoxLayout(conv_frame)
            conv_layout.setContentsMargins(8, 4, 8, 4)
            conv_layout.setSpacing(2)
            self.convert_option_cb = QCheckBox(
                self.tr("Converti opzione PMS esistente (#{code}) in 'Confermata'").format(
                    code=self.request.existing_pms_code
                )
            )
            self.convert_option_cb.setChecked(True)
            self.convert_option_cb.setStyleSheet(
                "color: #15803d; font-weight: bold; font-size: 12px; border: none; background: transparent;"
            )
            conv_layout.addWidget(self.convert_option_cb)

            conv_sub_lbl = QLabel(
                self.tr(
                    "Rilevata prenotazione opzionata creata dal preventivo di origine. "
                    "L'operazione aggiornerà lo stato in 'Confermata' e azzererà la scadenza opzione in ~200ms."
                )
            )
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
            self.duplicate_warn_lbl = QLabel(
                self.tr(
                    "⚠️ Attenzione: questa Conferma risulta già inserita nel PMS in data {timestamp}{notes}.\n"
                    "Avviando nuovamente la procedura verrà creata una nuova prenotazione su TeamSystem."
                ).format(timestamp=ts_str, notes=extra_note)
            )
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
            rooms_html_lines.append(
                f"• <b>Camera {idx}:</b> {qty_txt}{html.escape(r.room_name)} — "
                f"<i>{html.escape(r.rate_plan_name)}</i> — "
                f"{html.escape(r.board_basis_name)} ({', '.join(pax_parts)}, "
                f"{r.check_in.strftime('%d/%m/%Y')} → {r.check_out.strftime('%d/%m/%Y')}) "
                f"— <b>€ {r.agreed_total_price:.2f}</b>"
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
            f"<b>Persona fisica (Prenotante):</b> {html.escape(self.request.pms_customer_full_name)} "
            f"&nbsp;&nbsp;|&nbsp;&nbsp; <b>Rif.:</b> #{html.escape(self.request.document_hash)} "
            f"&nbsp;&nbsp;|&nbsp;&nbsp; <b>Soggiorno:</b> {self.request.check_in.strftime('%d/%m/%Y')} → "
            f"{self.request.check_out.strftime('%d/%m/%Y')} ({nights} notti)<br>"
            f"<b>Contatti:</b> {contacts_str}<br>"
            f"{payment_badge_line}"
            f"{'<br>'.join(rooms_html_lines)}"
            f"</div>"
        )
        self.summary_lbl = QLabel(summary_html)
        self.summary_lbl.setWordWrap(True)
        self.summary_lbl.setTextFormat(Qt.TextFormat.RichText)
        sum_layout.addWidget(self.summary_lbl)
        root.addWidget(summary_group)

    def _build_notes_group(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce note gruppo (`_build_notes_group`) di `PmsInsertDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        note_group = QGroupBox(self.tr("Note Prenotazione e Alloggi (modificabili)"))
        note_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        note_layout = QVBoxLayout(note_group)
        note_layout.setContentsMargins(10, 6, 10, 6)
        note_layout.setSpacing(5)

        self.note_edit = QTextEdit()
        self.note_edit.setPlainText(self.request.reservation_note)
        self.note_edit.setMinimumHeight(62)
        self.note_edit.setMaximumHeight(86)
        self.note_edit.setStyleSheet("font-weight: normal; font-size: 12px;")
        note_layout.addWidget(self.note_edit)

        has_initial_rn = any(
            bool(r.stay_note.strip() or r.cleaning_note.strip() or r.meal_note.strip())
            for r in self.request.rooms
        )
        self.room_notes_toggle_btn = QPushButton()
        self.room_notes_toggle_btn.setCheckable(True)
        self.room_notes_toggle_btn.setChecked(has_initial_rn)
        self.room_notes_toggle_btn.setStyleSheet(
            "QPushButton { text-align: left; background-color: #f8fafc; border: 1px solid #cbd5e1; "
            "border-radius: 4px; padding: 4px 8px; font-weight: 500; font-size: 11px; color: #334155; } "
            "QPushButton:checked { background-color: #e0f2fe; border-color: #0284c7; color: #0369a1; font-weight: bold; }"
        )

        self.room_notes_container = QFrame()
        rn_vbox = QVBoxLayout(self.room_notes_container)
        rn_vbox.setContentsMargins(2, 4, 2, 2)
        rn_vbox.setSpacing(4)

        self._room_note_edits = []
        for idx, r in enumerate(self.request.rooms, start=1):
            r_row = QHBoxLayout()
            r_row.setSpacing(6)
            r_lbl = QLabel(f"<b>Cam. {idx}</b> ({html.escape(r.room_name)}):")
            r_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #334155;")
            r_row.addWidget(r_lbl)

            s_edit = QLineEdit(r.stay_note)
            s_edit.setPlaceholderText(self.tr("Soggiorno (es. matrimoniale, culla)"))
            c_edit = QLineEdit(r.cleaning_note)
            c_edit.setPlaceholderText(self.tr("Pulizia (es. anallergica)"))
            m_edit = QLineEdit(r.meal_note)
            m_edit.setPlaceholderText(self.tr("Pasti (es. celiachia)"))
            for ed in (s_edit, c_edit, m_edit):
                ed.setStyleSheet("font-weight: normal; font-size: 11px;")
                ed.textChanged.connect(lambda _t: self._on_room_notes_edited())
                r_row.addWidget(ed, 1)
            rn_vbox.addLayout(r_row)
            self._room_note_edits.append({"stay": s_edit, "cleaning": c_edit, "meal": m_edit})

        self.room_notes_container.setVisible(has_initial_rn)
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
        deposit_row = QHBoxLayout(self.deposit_row_container)
        deposit_row.setContentsMargins(0, 0, 0, 0)
        deposit_row.setSpacing(10)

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
        self.deposit_amount_spin.setMaximumWidth(125)
        self.deposit_amount_spin.setEnabled(initial_checked)
        self.deposit_amount_spin.setToolTip(
            self.tr("Importo della caparra confirmatoria da registrare sul conto della prenotazione.")
        )
        self.deposit_amount_spin.valueChanged.connect(lambda _v: self._update_estimated_steps())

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
            self._update_estimated_steps()

        self.register_deposit_cb.toggled.connect(_on_register_deposit_toggled)
        deposit_row.addWidget(self.register_deposit_cb)
        deposit_row.addWidget(self.deposit_amount_lbl)
        deposit_row.addWidget(self.deposit_amount_spin)
        deposit_row.addWidget(self.auto_emit_deposit_cb)
        deposit_row.addStretch()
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
                else:
                    self.start_btn.setText(self.tr("Inserisci Nuova Prenotazione in PMS"))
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

    def _compute_estimated_steps(self) -> int:
        """Calcola estimated passi (`_compute_estimated_steps`) di `PmsInsertDialog`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        has_rn = self._has_active_room_notes()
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
        return TOTAL_PMS_STEPS + (1 if has_rn else 0) + (1 if has_dep else 0)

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
            confirm_fiscal = QMessageBox.question(
                self,
                self.tr("Conferma Emissione Fiscale Caparra"),
                self.tr(
                    "Hai attivato l'emissione automatica immediata del documento di caparra "
                    "(€ {amount:.2f}) sul PMS.\n\n"
                    "Confermi di voler emettere automaticamente il documento fiscale/contabile "
                    "senza revisione manuale in modalità assistita?"
                ).format(amount=eff_amount),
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

        updated_rooms = []
        for r, edits in zip(self.request.rooms, self._room_note_edits):
            updated_rooms.append(
                replace(
                    r,
                    stay_note=edits["stay"].text().strip(),
                    cleaning_note=edits["cleaning"].text().strip(),
                    meal_note=edits["meal"].text().strip(),
                )
            )

        active_request = replace(
            self.request,
            reservation_note=edited_note,
            auto_confirm_deposit=auto_emit,
            operator_confirmed_fiscal_emission=auto_emit,
            rooms=tuple(updated_rooms),
            is_optioned=is_opt,
            option_expiration_date=opt_date,
            option_expiration_time=opt_time,
            register_deposit=reg_dep,
            deposit_amount=manual_deposit_amount,
            convert_existing_option=conv_opt,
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
        self.show_browser_cb.setEnabled(False)
        for attr_name in ("auto_emit_deposit_cb", "register_deposit_cb", "convert_option_cb", "deposit_amount_spin"):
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
        )
        has_deposit = bool(
            active_request.register_deposit
            and not active_request.is_optioned
            and active_request.effective_deposit_amount > 0
        )
        total_steps = TOTAL_PMS_STEPS + (1 if has_room_notes else 0) + (1 if has_deposit else 0)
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
            from core.db.engine import get_session

            session = get_session()
            try:
                client = self.pms_service.get_client(
                    session=session,
                    headless_override=headless_mode,
                )
            finally:
                session.close()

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
        if total > 0 and self.progress_bar.maximum() != total:
            self.progress_bar.setMaximum(total)
        clamped_step = max(0, min(step, self.progress_bar.maximum()))
        # Keep progress bar at max-1 until final completion finishes so 100% truly means saved!
        display_val = (
            min(clamped_step, max(1, self.progress_bar.maximum() - 1))
            if clamped_step >= self.progress_bar.maximum()
            else clamped_step
        )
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
        self.show_browser_cb.setEnabled(True)
        is_opt_now = self.is_optioned_cb.isChecked() if hasattr(self, "is_optioned_cb") else False
        reg_dep_cb = getattr(self, "register_deposit_cb", None)
        if reg_dep_cb is not None:
            reg_dep_cb.setEnabled(not is_opt_now)
        dep_spin = getattr(self, "deposit_amount_spin", None)
        if dep_spin is not None:
            dep_spin.setEnabled(bool((not is_opt_now) and reg_dep_cb is not None and reg_dep_cb.isChecked()))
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
            for w in result.warnings:
                self._append_log(f"⚠️ Avviso: {w}")

            if self.request.document_id is not None and not is_http_thin_client() and not hasattr(self.pms_service, "as_pms_client"):
                from core.db.engine import get_session

                session = get_session()
                try:
                    self.pms_service.record_pms_insertion(
                        session=session,
                        document_id=self.request.document_id,
                        result=result,
                        request=getattr(self, "_active_request", self.request),
                    )
                except Exception as db_exc:
                    session.rollback()
                    self._append_log(f"⚠️ Impossibile registrare timestamp PMS locale: {db_exc}")
                finally:
                    session.close()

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
        super().closeEvent(event)
