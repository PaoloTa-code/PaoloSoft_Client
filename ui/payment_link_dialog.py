"""Modulo `ui/payment_link_dialog.py` dedicato a pagamento link finestra di dialogo (dell'interfaccia grafica PyQt6)."""
from __future__ import annotations

import html
import webbrowser
from dataclasses import replace
from datetime import datetime
from typing import TYPE_CHECKING, Optional
from urllib.parse import urlparse

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from api_sdk.client_config import is_http_thin_client
from microservices.clients.payments_client import PaymentsServiceClient
from core.paths import resource_path
from ui.shell.async_runner import BackgroundTask, stop_background_task
from services.contracts.payments import (
    PaymentLinkQuery,
    PaymentLinkResult,
    PaymentStatus,
    PaymentStatusQuery,
    PaymentStatusResult,
    TEYA_MERCHANT_REFERENCE_MAX_LEN,
    sanitize_payment_reference,
    validate_payment_reference_for_teya,
)

if TYPE_CHECKING:
    from services.teya.service import PaymentGatewayApplicationService

TOTAL_GENERATE_STEPS = 6
TOTAL_VERIFY_STEPS = 4


def get_session():
    """Restituisce una sessione SQLAlchemy locale per la modalità stand-alone/Server (`get_session`).

    Returns:
        Any: Sessione database SQLAlchemy aperta tramite `core.db.engine.get_session`.
    """
    from core.db.engine import get_session as _real_get_session

    return _real_get_session()


class PaymentLinkDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `PaymentLinkDialog` per la gestione di pagamento link finestra di dialogo (dell'interfaccia grafica PyQt6).

    Attributes:
        _run_async (bool): Parametro relativo a esecuzione asincrono (`_run_async`).
        mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
        query: Oggetto query contenente i criteri di ricerca, importo o stato pagamento.
        status_query: Parametro relativo a stato query (`status_query`).
        _custom_gateway_service: Parametro relativo a personalizzato gateway di pagamento servizio (`_custom_gateway_service`).
        gateway_service: Parametro relativo a gateway di pagamento servizio (`gateway_service`).
        _payments_client: Parametro relativo a pagamenti client (`_payments_client`).
        gateway_name: Stringa o testo per gateway di pagamento nome (`gateway_name`).
        initial_headless: Parametro relativo a iniziale headless (`initial_headless`).
        generated_result (Optional[PaymentLinkResult]): Parametro relativo a generato risultato (`generated_result`).
        status_result (Optional[PaymentStatusResult]): Parametro relativo a stato risultato (`status_result`).
        _link_worker (Optional[BackgroundTask]): Parametro relativo a link thread worker (`_link_worker`).
    """

    _run_async: bool = True

    def __init__(
        self,
        mode: str = "generate",  # "generate" or "verify"
        query: Optional[PaymentLinkQuery] = None,
        status_query: Optional[PaymentStatusQuery] = None,
        gateway_service: Optional[PaymentGatewayApplicationService] = None,
        gateway_name: str = "Teya",
        initial_headless: bool = True,
        parent=None,
    ) -> None:
        """Inizializza una nuova istanza di `PaymentLinkDialog` configurando lo stato interno e le dipendenze.

        Args:
            mode (str): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
            query (Optional[PaymentLinkQuery]): Oggetto query contenente i criteri di ricerca, importo o stato pagamento.
            status_query (Optional[PaymentStatusQuery]): Parametro relativo a stato query (`status_query`).
            gateway_service (Optional[PaymentGatewayApplicationService]): Parametro relativo a gateway di pagamento servizio (`gateway_service`).
            gateway_name (str): Stringa o testo per gateway di pagamento nome (`gateway_name`).
            initial_headless (bool): Parametro relativo a iniziale headless (`initial_headless`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.mode = mode.lower().strip()
        self.query = query
        self.status_query = status_query
        self._custom_gateway_service = gateway_service is not None
        self.gateway_service = gateway_service
        if self.gateway_service is None and not is_http_thin_client():
            try:
                from services.teya.service import PaymentGatewayApplicationService

                self.gateway_service = PaymentGatewayApplicationService()
            except Exception:
                self.gateway_service = None
        self._payments_client = PaymentsServiceClient()
        self.gateway_name = gateway_name
        self.initial_headless = initial_headless

        self.generated_result: Optional[PaymentLinkResult] = None
        self.status_result: Optional[PaymentStatusResult] = None

        self._link_worker: Optional[BackgroundTask] = None
        self._status_worker: Optional[BackgroundTask] = None
        self._elapsed_seconds: int = 0

        if self.mode == "generate":
            title = self.tr("Generazione Link di Pagamento - {gw}").format(gw=self.gateway_name)
        else:
            title = self.tr("Verifica Stato Pagamento - {gw}").format(gw=self.gateway_name)
        self.setWindowTitle(title)
        self.setMinimumSize(660, 620)
        self.setModal(True)

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._on_tick_elapsed)

        self._build_ui()

    def _build_ui(self) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `PaymentLinkDialog`."""
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(16, 14, 16, 14)

        # 1. Summary Card
        summary_title = (
            self.tr("Riepilogo Link da Generare ({gw})").format(gw=self.gateway_name)
            if self.mode == "generate"
            else self.tr("Riepilogo Pagamento da Verificare ({gw})").format(gw=self.gateway_name)
        )
        summary_group = QGroupBox(summary_title)
        summary_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        sum_layout = QVBoxLayout(summary_group)
        sum_layout.setSpacing(4)

        if self.mode == "generate" and self.query:
            q = self.query
            guest_str = html.escape(q.guest_name or self.tr("Ospite non specificato"))
            quote_ref_str = html.escape(q.quote_ref or self.tr("Non specificato"))
            contact_parts = []
            if q.customer_email:
                contact_parts.append(f"✉️ {html.escape(q.customer_email)}")
            if q.customer_phone:
                contact_parts.append(f"📞 {html.escape(q.customer_phone)}")
            contacts_str = (
                " &nbsp;&nbsp;|&nbsp;&nbsp; ".join(contact_parts)
                if contact_parts
                else html.escape(self.tr("Nessun contatto specificato"))
            )
            exp_str = (
                q.expires_at.strftime("%d/%m/%Y %H:%M")
                if q.expires_at
                else self.tr("Nessuna (non scade mai)")
            )

            summary_html = (
                f"<div style='font-weight: normal; font-size: 12px; line-height: 1.45;'>"
                f"<b>Ospite:</b> {guest_str} &nbsp;&nbsp;|&nbsp;&nbsp; <b>Rif. Documento:</b> #{quote_ref_str}<br>"
                f"<b>Contatti:</b> {contacts_str}<br>"
                f"<b>Importo Link:</b> <span style='color: #0284c7; font-size: 13px; font-weight: bold;'>€ {q.amount:.2f}</span> "
                f"&nbsp;&nbsp;|&nbsp;&nbsp; <b>Scadenza:</b> {exp_str}<br>"
                f"<span style='color: #475569;'><b>Gateway attivo:</b> {html.escape(self.gateway_name)}</span>"
                f"</div>"
            )
        elif self.status_query:
            sq = self.status_query
            guest_str = html.escape(sq.guest_name or self.tr("Ospite"))
            ref_str = html.escape(sq.quote_ref or self.tr("N/D"))
            amt_str = f"€ {sq.amount:.2f}" if sq.amount is not None else self.tr("Non specificato")
            url_str = html.escape(sq.payment_url)

            summary_html = (
                f"<div style='font-weight: normal; font-size: 12px; line-height: 1.45;'>"
                f"<b>Ospite:</b> {guest_str} &nbsp;&nbsp;|&nbsp;&nbsp; <b>Rif.:</b> #{ref_str}<br>"
                f"<b>Importo atteso:</b> <span style='color: #0284c7; font-weight: bold;'>{amt_str}</span><br>"
                f"<b>Link da verificare:</b> <span style='font-family: Consolas, monospace; color: #1e293b;'>{url_str}</span><br>"
                f"<span style='color: #475569;'><b>Gateway attivo:</b> {html.escape(self.gateway_name)}</span>"
                f"</div>"
            )
        else:
            summary_html = f"<div style='font-size: 12px;'>{self.tr('Nessun dato query')}</div>"

        self.summary_lbl = QLabel(summary_html)
        self.summary_lbl.setWordWrap(True)
        self.summary_lbl.setTextFormat(Qt.TextFormat.RichText)
        sum_layout.addWidget(self.summary_lbl)
        root.addWidget(summary_group)

        # 2. Editable 'Riferimento / Causale' (for generate mode)
        if self.mode == "generate" and self.query:
            ref_group = QGroupBox(self.tr("Causale / Riferimento Pagamento (modificabile)"))
            ref_group.setStyleSheet("QGroupBox { font-weight: bold; }")
            ref_layout = QVBoxLayout(ref_group)
            ref_row = QHBoxLayout()
            ref_row.setContentsMargins(0, 0, 0, 0)
            ref_row.setSpacing(6)
            self.ref_edit = QLineEdit(self.query.reference_text)
            self.ref_edit.setStyleSheet("font-weight: normal; font-size: 12px; padding: 4px;")
            self.ref_edit.textChanged.connect(self._update_reference_validation_hint)
            ref_row.addWidget(self.ref_edit, stretch=1)

            self.sanitize_ref_btn = QPushButton(self.tr("✨ Pulisci per Teya"))
            self.sanitize_ref_btn.setToolTip(
                self.tr("Rimuove caratteri speciali (come / e ,) e accorcia entro 60 caratteri per Teya API")
            )
            self.sanitize_ref_btn.setStyleSheet(
                "QPushButton { background-color: #fef3c7; color: #92400e; border: 1px solid #f59e0b; "
                "border-radius: 4px; padding: 4px 10px; font-weight: bold; font-size: 11px; }"
            )
            self.sanitize_ref_btn.clicked.connect(self._on_sanitize_ref_clicked)
            ref_row.addWidget(self.sanitize_ref_btn)
            ref_layout.addLayout(ref_row)

            self.ref_validation_lbl = QLabel("")
            self.ref_validation_lbl.setWordWrap(True)
            self.ref_validation_lbl.setStyleSheet("font-weight: normal; font-size: 11px;")
            ref_layout.addWidget(self.ref_validation_lbl)
            self._update_reference_validation_hint()
            root.addWidget(ref_group)

        # 3. Browser Visibility Toggle (Visual Debug)
        self.show_browser_cb = QCheckBox(
            self.tr("Mostra finestra del browser durante l'operazione (controllo visivo / debug)")
        )
        self.show_browser_cb.setChecked(not self.initial_headless)
        root.addWidget(self.show_browser_cb)

        # 4. Live Step-by-Step Progress Indicator Group
        prog_title = (
            self.tr("Stato Avanzamento Generazione Link")
            if self.mode == "generate"
            else self.tr("Stato Avanzamento Verifica Pagamento")
        )
        prog_group = QGroupBox(prog_title)
        prog_group.setStyleSheet("QGroupBox { font-weight: bold; }")
        prog_layout = QVBoxLayout(prog_group)
        prog_layout.setSpacing(6)

        status_header_row = QHBoxLayout()
        initial_step_msg = (
            self.tr("Pronto per la generazione. Premi 'Avvia Generazione Link' per iniziare.")
            if self.mode == "generate"
            else self.tr("Pronto per la verifica. Premi 'Avvia Verifica Pagamento' per iniziare.")
        )
        self.current_step_lbl = QLabel(initial_step_msg)
        self.current_step_lbl.setWordWrap(True)
        self.current_step_lbl.setStyleSheet("color: #334155; font-weight: bold; font-size: 12px;")
        status_header_row.addWidget(self.current_step_lbl, stretch=1)

        self.elapsed_lbl = QLabel("⏱ 00:00")
        self.elapsed_lbl.setStyleSheet(
            "color: #475569; font-family: Consolas, monospace; font-weight: bold; font-size: 12px;"
        )
        status_header_row.addWidget(self.elapsed_lbl)
        prog_layout.addLayout(status_header_row)

        total_steps = TOTAL_GENERATE_STEPS if self.mode == "generate" else TOTAL_VERIFY_STEPS
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, total_steps)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("%v / %m fasi (%p%)")
        self.progress_bar.setMinimumHeight(22)
        self._set_progress_bar_color("#0284c7")
        prog_layout.addWidget(self.progress_bar)

        self.step_log = QPlainTextEdit()
        self.step_log.setReadOnly(True)
        self.step_log.setMinimumHeight(130)
        self.step_log.setPlaceholderText(
            self.tr("Il registro dettagliato delle operazioni sul gateway apparirà qui in tempo reale...")
        )
        self.step_log.setStyleSheet(
            "QPlainTextEdit { background-color: #0f172a; color: #e2e8f0; "
            "font-family: Consolas, 'Courier New', monospace; font-size: 11px; "
            "border-radius: 6px; padding: 6px; font-weight: normal; }"
        )
        prog_layout.addWidget(self.step_log)
        root.addWidget(prog_group, stretch=1)

        # 5. Result Display Frame (Hidden until completed)
        self.result_frame = QFrame()
        self.result_frame.setStyleSheet(
            "QFrame { background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px; }"
        )
        self.result_layout = QVBoxLayout(self.result_frame)
        self.result_layout.setContentsMargins(8, 6, 8, 6)
        self.result_layout.setSpacing(6)

        self.result_msg_lbl = QLabel("")
        self.result_msg_lbl.setWordWrap(True)
        self.result_msg_lbl.setStyleSheet("font-weight: bold; font-size: 12px;")
        self.result_layout.addWidget(self.result_msg_lbl)

        # Link URL row with Copy button (for generate mode)
        self.url_row_widget = QFrame()
        self.url_row_widget.setStyleSheet("border: none; background: transparent;")
        url_row = QHBoxLayout(self.url_row_widget)
        url_row.setContentsMargins(0, 0, 0, 0)
        url_row.setSpacing(6)

        self.generated_url_edit = QLineEdit()
        self.generated_url_edit.setReadOnly(True)
        self.generated_url_edit.setStyleSheet(
            "font-family: Consolas, monospace; font-size: 11px; padding: 5px; "
            "background-color: #ffffff; border: 1px solid #94a3b8; border-radius: 4px;"
        )
        url_row.addWidget(self.generated_url_edit, stretch=1)

        self.copy_btn = QPushButton(self.tr("📋 Copia Link"))
        self.copy_btn.setStyleSheet("padding: 5px 12px; font-weight: bold; border-radius: 4px;")
        self.copy_btn.clicked.connect(self._on_copy_link_clicked)
        url_row.addWidget(self.copy_btn)

        self.result_layout.addWidget(self.url_row_widget)
        self.result_frame.setVisible(False)
        root.addWidget(self.result_frame)

        # 5b. Manual System Browser Fallback (generate mode only — guarantees operators are never blocked by CAPTCHA)
        if self.mode == "generate":
            self.manual_fallback_frame = QFrame()
            self.manual_fallback_frame.setStyleSheet(
                "QFrame { background-color: #fffbeb; border: 1px solid #f59e0b; border-radius: 6px; padding: 8px; }"
            )
            mf_layout = QVBoxLayout(self.manual_fallback_frame)
            mf_layout.setContentsMargins(8, 6, 8, 6)
            mf_layout.setSpacing(6)

            mf_title = QLabel(
                self.tr(
                    "🌐 <b>Fallback Manuale (Browser di Sistema):</b> "
                    "Se il portale richiede una verifica anti-bot, apri Teya in Chrome/Edge, "
                    "crea il link e incollalo qui sotto per allegarlo al preventivo."
                )
            )
            mf_title.setWordWrap(True)
            mf_title.setStyleSheet("color: #92400e; font-size: 11px; border: none; background: transparent;")
            mf_layout.addWidget(mf_title)

            mf_row = QHBoxLayout()
            mf_row.setSpacing(6)
            self.open_portal_browser_btn = QPushButton(self.tr("🌐 Apri Teya nel Browser"))
            self.open_portal_browser_btn.setStyleSheet(
                "background-color: #ffffff; color: #b45309; font-weight: bold; "
                "border: 1px solid #f59e0b; border-radius: 4px; padding: 5px 10px;"
            )
            self.open_portal_browser_btn.clicked.connect(self._on_open_portal_in_system_browser)
            mf_row.addWidget(self.open_portal_browser_btn)

            self.manual_url_edit = QLineEdit()
            self.manual_url_edit.setPlaceholderText(self.tr("Incolla qui l'URL https://checkout.teya.com/..."))
            self.manual_url_edit.setStyleSheet(
                "font-family: Consolas, monospace; font-size: 11px; padding: 5px; "
                "background-color: #ffffff; border: 1px solid #d97706; border-radius: 4px;"
            )
            mf_row.addWidget(self.manual_url_edit, stretch=1)

            self.apply_manual_url_btn = QPushButton(self.tr("✅ Usa Link Incollato"))
            self.apply_manual_url_btn.setStyleSheet(
                "background-color: #16a34a; color: #ffffff; font-weight: bold; padding: 5px 12px; border-radius: 4px;"
            )
            self.apply_manual_url_btn.clicked.connect(self._on_apply_manual_url_clicked)
            mf_row.addWidget(self.apply_manual_url_btn)

            mf_layout.addLayout(mf_row)
            self.manual_fallback_frame.setVisible(False)
            root.addWidget(self.manual_fallback_frame)

        # 6. Action Buttons
        btn_row = QHBoxLayout()
        if self.mode == "generate":
            self.toggle_manual_fallback_btn = QPushButton(self.tr("🌐 Inserisci Link Manualmente"))
            self.toggle_manual_fallback_btn.setStyleSheet(
                "background-color: #f8fafc; color: #475569; font-weight: bold; "
                "border: 1px solid #cbd5e1; border-radius: 6px; padding: 7px 12px;"
            )
            self.toggle_manual_fallback_btn.clicked.connect(self._on_toggle_manual_fallback)
            btn_row.addWidget(self.toggle_manual_fallback_btn)
        btn_row.addStretch()

        self.close_btn = QPushButton(self.tr("Annulla"))
        self.close_btn.setStyleSheet("padding: 8px 18px; font-weight: bold; border-radius: 6px;")
        self.close_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.close_btn)

        start_lbl = (
            self.tr("Avvia Generazione Link")
            if self.mode == "generate"
            else self.tr("Avvia Verifica Pagamento")
        )
        self.start_btn = QPushButton(start_lbl)
        self.start_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
        self.start_btn.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; "
            "padding: 8px 20px; border-radius: 6px;"
        )
        self.start_btn.clicked.connect(self.start_operation)
        btn_row.addWidget(self.start_btn)

        self.apply_btn = QPushButton(self.tr("✅ Inserisci nel Documento"))
        self.apply_btn.setStyleSheet(
            "background-color: #16a34a; color: #ffffff; font-weight: bold; "
            "padding: 8px 20px; border-radius: 6px;"
        )
        self.apply_btn.setVisible(False)
        self.apply_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.apply_btn)

        self.solve_captcha_btn = QPushButton(self.tr("🔐 Risolvi CAPTCHA Teya & Riprova"))
        self.solve_captcha_btn.setStyleSheet(
            "background-color: #d97706; color: #ffffff; font-weight: bold; "
            "padding: 8px 16px; border-radius: 6px;"
        )
        self.solve_captcha_btn.setVisible(False)
        self.solve_captcha_btn.clicked.connect(self._on_solve_captcha_clicked)
        btn_row.addWidget(self.solve_captcha_btn)

        root.addLayout(btn_row)

    def _set_progress_bar_color(self, hex_color: str) -> None:
        """Imposta e aggiorna avanzamento barra colore (`_set_progress_bar_color`) di `PaymentLinkDialog`.

        Args:
            hex_color (str): Parametro relativo a hex colore (`hex_color`).
        """
        self.progress_bar.setStyleSheet(
            f"QProgressBar {{ border: 1px solid #cbd5e1; border-radius: 5px; "
            f"text-align: center; background-color: #f1f5f9; font-weight: bold; color: #0f172a; }} "
            f"QProgressBar::chunk {{ background-color: {hex_color}; border-radius: 4px; }}"
        )

    def _append_log(self, line: str) -> None:
        """Esegue l'operazione di accodamento log (`_append_log`) di `PaymentLinkDialog`.

        Args:
            line (str): Parametro relativo a riga (`line`).
        """
        ts = datetime.now().strftime("%H:%M:%S")
        self.step_log.appendPlainText(f"[{ts}] {line}")
        sb = self.step_log.verticalScrollBar()
        if sb is not None:
            sb.setValue(sb.maximum())

    def _on_tick_elapsed(self) -> None:
        """Gestisce l'evento o il callback relativo a ciclo di controllo (tick) elapsed (`_on_tick_elapsed`) di `PaymentLinkDialog`.
        """
        self._elapsed_seconds += 1
        mins, secs = divmod(self._elapsed_seconds, 60)
        self.elapsed_lbl.setText(f"⏱ {mins:02d}:{secs:02d}")

    def is_running(self) -> bool:
        """Verifica la condizione relativa a in esecuzione (`is_running`) di `PaymentLinkDialog`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return (
            (self._link_worker is not None and self._link_worker.isRunning())
            or (self._status_worker is not None and self._status_worker.isRunning())
        )

    def start_operation(self) -> None:
        """Avvia, configura o prepara operazione (`start_operation`) di `PaymentLinkDialog`.

        Returns:
            None: Istanza di `None` risultante dall'esecuzione.
        """
        if self.is_running():
            return

        if self.mode == "generate" and self.query and self.query.expires_at is not None:
            try:
                now_dt = (
                    datetime.now(self.query.expires_at.tzinfo)
                    if getattr(self.query.expires_at, "tzinfo", None) is not None
                    else datetime.now()
                )
                if self.query.expires_at <= now_dt:
                    exp_str = self.query.expires_at.strftime("%d/%m/%Y %H:%M")
                    QMessageBox.warning(
                        self,
                        self.tr("Data di Scadenza nel Passato"),
                        self.tr(
                            "La data e l'ora di scadenza impostate ({exp}) sono nel passato.\n\n"
                            "Imposta una data di validità futura nella sezione 'Validità Offerta' oppure deseleziona la scadenza."
                        ).format(exp=exp_str),
                    )
                    return
            except Exception:
                pass

        if self.mode == "generate":
            if not self.query:
                return
        else:
            if not self.status_query:
                return

        headless_mode = not self.show_browser_cb.isChecked()

        # Lock inputs
        self.start_btn.setEnabled(False)
        self.close_btn.setEnabled(False)
        if hasattr(self, "ref_edit"):
            self.ref_edit.setReadOnly(True)
        self.show_browser_cb.setEnabled(False)
        self.result_frame.setVisible(False)
        self.apply_btn.setVisible(False)

        total_steps = TOTAL_GENERATE_STEPS if self.mode == "generate" else TOTAL_VERIFY_STEPS
        self.progress_bar.setRange(0, total_steps)
        self.progress_bar.setValue(0)
        self._set_progress_bar_color("#0284c7")

        self.step_log.clear()
        self._elapsed_seconds = 0
        self.elapsed_lbl.setText("⏱ 00:00")
        self._elapsed_timer.start()

        mode_desc = (
            self.tr("in background (headless)")
            if headless_mode
            else self.tr("con finestra browser visibile (debug visivo)")
        )

        if self.mode == "generate":
            if not self.query:
                return
            edited_ref = (
                self.ref_edit.text().strip()
                if hasattr(self, "ref_edit")
                else self.query.reference_text
            )
            active_query = replace(self.query, reference_text=edited_ref)

            self._append_log(
                self.tr("Avvio generazione link {gw} ({amt:.2f} €) - {mode}...").format(
                    gw=self.gateway_name, amt=active_query.amount, mode=mode_desc
                )
            )
            self.current_step_lbl.setText(
                self.tr("⏳ Avvio automazione gateway {gw}...").format(gw=self.gateway_name)
            )
            self.current_step_lbl.setStyleSheet("color: #0284c7; font-weight: bold; font-size: 12px;")

            if not self._custom_gateway_service:
                use_unattended = is_http_thin_client()
                if not self._run_async:
                    res = self._payments_client.create_payment_link(
                        amount=active_query.amount,
                        reference_text=active_query.reference_text,
                        expires_at=active_query.expires_at,
                        quote_ref=active_query.quote_ref,
                        guest_name=active_query.guest_name,
                        customer_email=active_query.customer_email,
                        customer_phone=active_query.customer_phone,
                        headless=headless_mode,
                        unattended=use_unattended,
                        progress_cb=self._on_step_progress,
                    )
                    self._on_generation_finished(res)
                    return

                worker = BackgroundTask(
                    lambda progress_cb=None: self._payments_client.create_payment_link(
                        amount=active_query.amount,
                        reference_text=active_query.reference_text,
                        expires_at=active_query.expires_at,
                        quote_ref=active_query.quote_ref,
                        guest_name=active_query.guest_name,
                        customer_email=active_query.customer_email,
                        customer_phone=active_query.customer_phone,
                        headless=headless_mode,
                        unattended=use_unattended,
                        progress_cb=progress_cb,
                    ),
                    pass_progress_cb=True,
                    error_fallback=lambda exc: PaymentLinkResult(
                        success=False,
                        error_message=str(exc),
                    ),
                    parent=self,
                )
                worker.step_progress.connect(self._on_step_progress)
                worker.result_ready.connect(self._on_generation_finished)
                worker.finished.connect(worker.deleteLater)
                self._link_worker = worker
                worker.start()
                return

            session = get_session()
            try:
                if not self._run_async:
                    res = self.gateway_service.generate_link_sync(
                        session=session,
                        amount=active_query.amount,
                        reference_text=active_query.reference_text,
                        expires_at=active_query.expires_at,
                        quote_ref=active_query.quote_ref,
                        guest_name=active_query.guest_name,
                        customer_email=active_query.customer_email,
                        customer_phone=active_query.customer_phone,
                        headless=headless_mode,
                        progress_cb=self._on_step_progress,
                    )
                    self._on_generation_finished(res)
                    return

                gw = self.gateway_service.get_gateway(session=session, headless=headless_mode)
                provider_name = gw.provider_name
            finally:
                session.close()

            def _run_generate(progress_cb=None):
                """Esegue la procedura di generazione (`_run_generate`) di `PaymentLinkDialog`.

                Args:
                    progress_cb: Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

                Returns:
                    Istanza di `Any` risultante dall'esecuzione.
                """
                worker_session = get_session()
                try:
                    return self.gateway_service.generate_link_sync(
                        session=worker_session,
                        amount=active_query.amount,
                        reference_text=active_query.reference_text,
                        expires_at=active_query.expires_at,
                        quote_ref=active_query.quote_ref,
                        guest_name=active_query.guest_name,
                        customer_email=active_query.customer_email,
                        customer_phone=active_query.customer_phone,
                        headless=headless_mode,
                        progress_cb=progress_cb,
                    )
                finally:
                    worker_session.close()

            worker = BackgroundTask(
                _run_generate,
                pass_progress_cb=True,
                initial_progress=f"Connessione al gateway {provider_name} in corso...",
                error_fallback=lambda exc: PaymentLinkResult(
                    success=False,
                    error_message=str(exc),
                ),
                parent=self,
            )

            worker.step_progress.connect(self._on_step_progress)
            worker.result_ready.connect(self._on_generation_finished)
            worker.finished.connect(worker.deleteLater)
            self._link_worker = worker
            worker.start()

        else:
            if not self.status_query:
                return

            self._append_log(
                self.tr("Avvio verifica stato link {gw} ({mode})...").format(
                    gw=self.gateway_name, mode=mode_desc
                )
            )
            self.current_step_lbl.setText(
                self.tr("⏳ Avvio verifica su gateway {gw}...").format(gw=self.gateway_name)
            )
            self.current_step_lbl.setStyleSheet("color: #0284c7; font-weight: bold; font-size: 12px;")

            if not self._custom_gateway_service:
                sq = self.status_query
                use_unattended = is_http_thin_client()
                if not self._run_async:
                    res = self._payments_client.check_payment_status(
                        payment_url=sq.payment_url,
                        reference_text=sq.reference_text,
                        amount=sq.amount,
                        guest_name=sq.guest_name,
                        quote_ref=sq.quote_ref,
                        headless=headless_mode,
                        unattended=use_unattended,
                        progress_cb=self._on_step_progress,
                    )
                    self._on_verification_finished(res)
                    return

                worker = BackgroundTask(
                    lambda progress_cb=None: self._payments_client.check_payment_status(
                        payment_url=sq.payment_url,
                        reference_text=sq.reference_text,
                        amount=sq.amount,
                        guest_name=sq.guest_name,
                        quote_ref=sq.quote_ref,
                        headless=headless_mode,
                        unattended=use_unattended,
                        progress_cb=progress_cb,
                    ),
                    pass_progress_cb=True,
                    error_fallback=lambda exc: PaymentStatusResult(
                        status=PaymentStatus.UNKNOWN,
                        is_paid=False,
                        status_label="Errore verifica",
                        error_message=str(exc),
                    ),
                    parent=self,
                )
                worker.step_progress.connect(self._on_step_progress)
                worker.result_ready.connect(self._on_verification_finished)
                worker.finished.connect(worker.deleteLater)
                self._status_worker = worker
                worker.start()
                return

            session = get_session()
            try:
                if not self._run_async:
                    res = self.gateway_service.check_payment_status_sync(
                        session=session,
                        payment_url=self.status_query.payment_url,
                        reference_text=self.status_query.reference_text,
                        amount=self.status_query.amount,
                        guest_name=self.status_query.guest_name,
                        quote_ref=self.status_query.quote_ref,
                        headless=headless_mode,
                        progress_cb=self._on_step_progress,
                    )
                    self._on_verification_finished(res)
                    return

                gw = self.gateway_service.get_gateway(session=session, headless=headless_mode)
                provider_name = gw.provider_name
                sq = self.status_query
            finally:
                session.close()

            def _run_verify(progress_cb=None):
                """Esegue la procedura di verifica (`_run_verify`) di `PaymentLinkDialog`.

                Args:
                    progress_cb: Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

                Returns:
                    Istanza di `Any` risultante dall'esecuzione.
                """
                worker_session = get_session()
                try:
                    return self.gateway_service.check_payment_status_sync(
                        session=worker_session,
                        payment_url=sq.payment_url,
                        reference_text=sq.reference_text,
                        amount=sq.amount,
                        guest_name=sq.guest_name,
                        quote_ref=sq.quote_ref,
                        headless=headless_mode,
                        progress_cb=progress_cb,
                    )
                finally:
                    worker_session.close()

            worker = BackgroundTask(
                _run_verify,
                pass_progress_cb=True,
                initial_progress=f"Verifica stato transazione su {provider_name}...",
                error_fallback=lambda exc: PaymentStatusResult(
                    status=PaymentStatus.UNKNOWN,
                    is_paid=False,
                    status_label="Errore verifica",
                    error_message=str(exc),
                ),
                parent=self,
            )

            worker.step_progress.connect(self._on_step_progress)
            worker.result_ready.connect(self._on_verification_finished)
            worker.finished.connect(worker.deleteLater)
            self._status_worker = worker
            worker.start()

    def _on_step_progress(self, step: int, total: int, message: str) -> None:
        """Gestisce l'evento o il callback relativo a passo avanzamento (`_on_step_progress`) di `PaymentLinkDialog`.

        Args:
            step (int): Indice numerico del passo corrente nell'operazione multi-step.
            total (int): Numero totale di passi previsti per l'operazione.
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        """
        if total > 0 and self.progress_bar.maximum() != total:
            self.progress_bar.setMaximum(total)
        clamped_step = max(0, min(step, self.progress_bar.maximum()))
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

    def _on_generation_finished(self, result: PaymentLinkResult) -> None:
        """Gestisce l'evento o il callback relativo a generation completato (`_on_generation_finished`) di `PaymentLinkDialog`.

        Args:
            result (PaymentLinkResult): Parametro relativo a risultato (`result`).
        """
        self._elapsed_timer.stop()
        self._link_worker = None
        self.generated_result = result
        self.close_btn.setEnabled(True)
        if hasattr(self, "ref_edit"):
            self.ref_edit.setReadOnly(False)
        self.show_browser_cb.setEnabled(True)

        if result.success and result.payment_url:
            self.progress_bar.setValue(self.progress_bar.maximum())
            self._set_progress_bar_color("#16a34a")
            self.current_step_lbl.setText(
                self.tr("✅ Link di pagamento generato con successo su {gw}!").format(gw=self.gateway_name)
            )
            self.current_step_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 12px;")
            self._append_log(f"✅ COMPLETATO ({result.execution_time_sec:.1f}s): {result.payment_url}")

            self.result_frame.setVisible(True)
            self.result_msg_lbl.setText(self.tr("Link di pagamento pronto per l'invio all'ospite:"))
            self.result_msg_lbl.setStyleSheet("color: #15803d; font-weight: bold;")
            self.generated_url_edit.setText(result.payment_url)
            self.url_row_widget.setVisible(True)

            self.close_btn.setText(self.tr("Chiudi"))
            self.start_btn.setVisible(False)
            self.apply_btn.setVisible(True)
        else:
            self._set_progress_bar_color("#dc2626")
            self.current_step_lbl.setText(
                self.tr("❌ Generazione interrotta - consulta il registro qui sotto e riprova.")
            )
            self.current_step_lbl.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 12px;")
            err_msg = result.error_message or self.tr("Errore sconosciuto durante la generazione.")
            self._append_log(f"❌ ERRORE: {err_msg}")

            self.result_frame.setVisible(True)
            self.result_msg_lbl.setText(f"❌ {err_msg}")
            self.result_msg_lbl.setStyleSheet("color: #b91c1c; font-weight: bold;")
            self.url_row_widget.setVisible(False)

            self.start_btn.setEnabled(True)
            self.start_btn.setText(self.tr("Riprova Generazione"))
            self.close_btn.setText(self.tr("Chiudi"))
            if hasattr(self, "solve_captcha_btn"):
                is_captcha = self._looks_like_captcha_error(err_msg)
                self.solve_captcha_btn.setVisible(is_captcha)
                if is_captcha and hasattr(self, "manual_fallback_frame"):
                    self.manual_fallback_frame.setVisible(True)

    def _on_verification_finished(self, result: PaymentStatusResult) -> None:
        """Gestisce l'evento o il callback relativo a verifica pagamento completato (`_on_verification_finished`) di `PaymentLinkDialog`.

        Args:
            result (PaymentStatusResult): Parametro relativo a risultato (`result`).
        """
        self._elapsed_timer.stop()
        self._status_worker = None
        self.status_result = result
        self.close_btn.setEnabled(True)
        self.show_browser_cb.setEnabled(True)

        self.progress_bar.setValue(self.progress_bar.maximum())
        self.result_frame.setVisible(True)
        self.url_row_widget.setVisible(False)
        self.close_btn.setText(self.tr("Chiudi"))
        self.start_btn.setEnabled(True)
        self.start_btn.setText(self.tr("Verifica di Nuovo"))

        if result.is_paid:
            self._set_progress_bar_color("#16a34a")
            exp_amt = self.status_query.amount if self.status_query else None
            paid_amt = result.paid_amount
            is_diff = (exp_amt is not None and paid_amt is not None and abs(paid_amt - exp_amt) > 0.01)

            circuit_txt = f" • Circuito: {result.card_circuit}" if result.card_circuit else ""

            if is_diff:
                diff = paid_amt - exp_amt
                diff_sign = f"+{diff:.2f}" if diff > 0 else f"{diff:.2f}"
                self.current_step_lbl.setText(
                    self.tr("⚠️ Pagamento completato con IMPORTO DIFFERENTE (€ {paid:.2f} vs atteso € {exp:.2f})").format(
                        paid=paid_amt, exp=exp_amt
                    )
                )
                self.current_step_lbl.setStyleSheet("color: #d97706; font-weight: bold; font-size: 12px;")
                msg = self.tr(
                    "⚠️ Pagamento completato con importo differente sul gateway!\n"
                    "• Pagato sul gateway: € {paid:.2f}\n"
                    "• Atteso nel documento: € {exp:.2f} (Differenza: € {diff}){circuit}"
                ).format(paid=paid_amt, exp=exp_amt, diff=diff_sign, circuit=circuit_txt)
                self.result_msg_lbl.setText(msg)
                self.result_msg_lbl.setStyleSheet("color: #b45309; font-weight: bold;")
                self._append_log(
                    f"⚠️ ATTENZIONE: Ricevuto pagamento di € {paid_amt:.2f} diverso da quello atteso € {exp_amt:.2f} (diff {diff_sign} €){circuit_txt}"
                )
                self.apply_btn.setVisible(True)
                self.apply_btn.setText(self.tr("✅ Applica Verifica ed Aggiorna a € {paid:.2f}").format(paid=paid_amt))
            else:
                self.current_step_lbl.setText(self.tr("✅ Pagamento completato e verificato con successo!"))
                self.current_step_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 12px;")
                paid_amt_txt = f"€ {result.paid_amount:.2f}" if result.paid_amount is not None else ""
                msg = self.tr("✅ Pagamento completato ({status}){circuit} {amt}").format(
                    status=result.status_label, circuit=circuit_txt, amt=paid_amt_txt
                ).strip()
                self.result_msg_lbl.setText(msg)
                self.result_msg_lbl.setStyleSheet("color: #15803d; font-weight: bold;")
                self._append_log(f"✅ VERIFICATO: {result.status_label}{circuit_txt} ({result.execution_time_sec:.1f}s)")
                self.apply_btn.setVisible(True)
                self.apply_btn.setText(self.tr("✅ Applica Verifica al Documento"))
        elif result.status == PaymentStatus.EXPIRED:
            self._set_progress_bar_color("#eab308")
            self.current_step_lbl.setText(self.tr("⚠️ Il link di pagamento è risultato scaduto."))
            self.current_step_lbl.setStyleSheet("color: #b45309; font-weight: bold; font-size: 12px;")
            self.result_msg_lbl.setText(self.tr("⚠️ Il link di pagamento è scaduto senza ricezione del versamento."))
            self.result_msg_lbl.setStyleSheet("color: #b45309; font-weight: bold;")
            self._append_log(f"⚠️ STATO: {result.status_label}")
        elif result.status == PaymentStatus.PENDING:
            self._set_progress_bar_color("#0284c7")
            self.current_step_lbl.setText(self.tr("⏳ Link attivo in attesa di versamento."))
            self.current_step_lbl.setStyleSheet("color: #0284c7; font-weight: bold; font-size: 12px;")
            self.result_msg_lbl.setText(self.tr("⏳ Nessun pagamento ancora registrato sul portale (link in attesa)."))
            self.result_msg_lbl.setStyleSheet("color: #0369a1; font-weight: bold;")
            self._append_log(f"ℹ️ STATO: {result.status_label}")
        else:
            self._set_progress_bar_color("#dc2626")
            self.current_step_lbl.setText(self.tr("❌ Errore durante la verifica sul portale."))
            self.current_step_lbl.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 12px;")
            err = result.error_message or self.tr("Impossibile verificare lo stato del pagamento.")
            self.result_msg_lbl.setText(f"❌ {err}")
            self.result_msg_lbl.setStyleSheet("color: #b91c1c; font-weight: bold;")
            self._append_log(f"❌ ERRORE: {err}")
            if hasattr(self, "solve_captcha_btn"):
                self.solve_captcha_btn.setVisible(self._looks_like_captcha_error(err))

    @staticmethod
    def _looks_like_captcha_error(error_message: str) -> bool:
        """Verifica se il messaggio di errore indica una sfida CAPTCHA o sessione Teya scaduta (`_looks_like_captcha_error`).

        Args:
            error_message (str): Messaggio di errore ricevuto dal microservizio pagamenti.

        Returns:
            bool: `True` se conviene proporre il rinnovo sessione interattivo via WebView.
        """
        low = str(error_message or "").lower()
        return any(
            marker in low
            for marker in ("captcha", "teya_interactive_login_required", "login", "sessione scaduta", "409")
        )

    def _on_solve_captcha_clicked(self) -> None:
        """Apre `TeyaAuthDialog` sul Client e rilancia automaticamente l'operazione dopo l'upload (`_on_solve_captcha_clicked`)."""
        from ui.payments.teya_auth_dialog import TeyaAuthDialog

        dlg = TeyaAuthDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.solve_captcha_btn.setVisible(False)
            self._append_log("🔐 Sessione Teya sincronizzata con il Server: nuovo tentativo in corso...")
            self.start_operation()

    def _on_toggle_manual_fallback(self) -> None:
        """Mostra o nasconde il pannello di inserimento manuale del link dal browser di sistema (`_on_toggle_manual_fallback`)."""
        if hasattr(self, "manual_fallback_frame"):
            self.manual_fallback_frame.setVisible(not self.manual_fallback_frame.isVisible())
            if self.manual_fallback_frame.isVisible() and hasattr(self, "manual_url_edit"):
                self.manual_url_edit.setFocus()

    def _on_open_portal_in_system_browser(self) -> None:
        """Apre il portale Pay-By-Link Teya nel browser di sistema e copia la causale negli appunti (`_on_open_portal_in_system_browser`)."""
        ref_txt = self.ref_edit.text().strip() if hasattr(self, "ref_edit") else ""
        if ref_txt:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(ref_txt)
        portal_url = "https://business.teya.com/sales/pay-by-link"
        webbrowser.open(portal_url)
        amt_txt = f"€ {self.query.amount:.2f}" if self.query else ""
        self._append_log(
            f"🌐 Portale aperto nel browser di sistema ({portal_url}). "
            f"Importo: {amt_txt} | Causale copiata negli appunti: {ref_txt}"
        )

    def _on_apply_manual_url_clicked(self) -> None:
        """Valida l'URL incollato manualmente dal browser di sistema e lo prepara per l'inserimento nel documento (`_on_apply_manual_url_clicked`)."""
        raw_url = self.manual_url_edit.text().strip() if hasattr(self, "manual_url_edit") else ""
        parsed = urlparse(raw_url)
        if parsed.scheme not in ("https", "http") or not parsed.netloc:
            QMessageBox.warning(
                self,
                self.tr("URL Link Non Valido"),
                self.tr(
                    "Incolla un indirizzo web completo valido (es. https://checkout.teya.com/pbl/...)."
                ),
            )
            return
        self.generated_result = PaymentLinkResult(
            success=True,
            payment_url=raw_url,
            execution_time_sec=0.0,
        )
        self.progress_bar.setValue(self.progress_bar.maximum())
        self._set_progress_bar_color("#16a34a")
        self.current_step_lbl.setText(
            self.tr("✅ Link di pagamento acquisito manualmente!")
        )
        self.current_step_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 12px;")
        self._append_log(f"✅ LINK MANUALE ACQUISITO: {raw_url}")
        self.result_frame.setVisible(True)
        self.result_msg_lbl.setText(self.tr("Link di pagamento pronto per l'invio all'ospite:"))
        self.result_msg_lbl.setStyleSheet("color: #15803d; font-weight: bold;")
        self.generated_url_edit.setText(raw_url)
        self.url_row_widget.setVisible(True)
        self.start_btn.setVisible(False)
        self.apply_btn.setVisible(True)
        if hasattr(self, "solve_captcha_btn"):
            self.solve_captcha_btn.setVisible(False)

    def _update_reference_validation_hint(self) -> None:
        """Aggiorna il contatore caratteri (max 60) e l'avviso caratteri speciali sulla causale (`_update_reference_validation_hint`)."""
        if not hasattr(self, "ref_edit") or not hasattr(self, "ref_validation_lbl"):
            return
        text = self.ref_edit.text().strip()
        ok, issues = validate_payment_reference_for_teya(text)
        n = len(text)
        if ok:
            self.ref_validation_lbl.setText(
                self.tr("✅ {n}/{max_len} caratteri — compatibile Teya (nessun carattere speciale)").format(
                    n=n,
                    max_len=TEYA_MERCHANT_REFERENCE_MAX_LEN,
                )
            )
            self.ref_validation_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #15803d;")
            if hasattr(self, "sanitize_ref_btn"):
                self.sanitize_ref_btn.setVisible(False)
        else:
            self.ref_validation_lbl.setText(
                self.tr(
                    "⚠️ {n}/{max_len} caratteri ({issues}) — Teya API pulirà automaticamente la causale all'invio."
                ).format(
                    n=n,
                    max_len=TEYA_MERCHANT_REFERENCE_MAX_LEN,
                    issues="; ".join(issues),
                )
            )
            self.ref_validation_lbl.setStyleSheet("font-weight: bold; font-size: 11px; color: #b45309;")
            if hasattr(self, "sanitize_ref_btn"):
                self.sanitize_ref_btn.setVisible(bool(text))

    def _on_sanitize_ref_clicked(self) -> None:
        """Applica la sanitizzazione Teya-safe alla causale corrente in `ref_edit` (`_on_sanitize_ref_clicked`)."""
        if not hasattr(self, "ref_edit"):
            return
        cleaned = sanitize_payment_reference(self.ref_edit.text(), max_len=TEYA_MERCHANT_REFERENCE_MAX_LEN)
        if cleaned:
            self.ref_edit.setText(cleaned)

    def _reset_copy_button_label(self) -> None:
        """Rimuove o azzera copia pulsante etichetta (`_reset_copy_button_label`) di `PaymentLinkDialog`."""
        try:
            if hasattr(self, "copy_btn") and self.copy_btn is not None:
                self.copy_btn.setText(self.tr("📋 Copia Link"))
        except RuntimeError:
            pass

    def _on_copy_link_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a copia link cliccato (`_on_copy_link_clicked`) di `PaymentLinkDialog`.
        """
        url = self.generated_url_edit.text().strip()
        if url:
            clipboard = QApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(url)
            self.copy_btn.setText(self.tr("Copiato! ✓"))
            if not hasattr(self, "_copy_reset_timer") or self._copy_reset_timer is None:
                self._copy_reset_timer = QTimer(self)
                self._copy_reset_timer.setSingleShot(True)
                self._copy_reset_timer.timeout.connect(self._reset_copy_button_label)
            self._copy_reset_timer.start(2000)

    def _cleanup_workers(self) -> None:
        """Rimuove o azzera thread worker (`_cleanup_workers`) di `PaymentLinkDialog`."""
        self._link_worker = stop_background_task(self._link_worker)
        self._status_worker = stop_background_task(self._status_worker)

    def done(self, r: int) -> None:
        """Esegue l'operazione di done (`done`) di `PaymentLinkDialog`.

        Args:
            r (int): Parametro relativo a r (`r`).
        """
        self._cleanup_workers()
        super().done(r)

    def reject(self) -> None:
        """Esegue l'operazione di rifiuto (`reject`) di `PaymentLinkDialog`."""
        if self.is_running():
            QMessageBox.information(
                self,
                self.tr("Operazione in Corso"),
                self.tr(
                    "L'operazione sul gateway di pagamento è attualmente in corso.\n"
                    "Attendi il completamento prima di chiudere la finestra."
                ),
            )
            return
        self._cleanup_workers()
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `PaymentLinkDialog` arrestando eventuali task attivi.

        Args:
            event (QCloseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if self.is_running():
            event.ignore()
            self.reject()
            return
        self._cleanup_workers()
        super().closeEvent(event)
