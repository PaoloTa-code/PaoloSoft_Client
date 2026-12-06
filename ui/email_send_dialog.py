"""Modulo `ui/email_send_dialog.py` dedicato a email invio finestra di dialogo (dell'interfaccia grafica PyQt6)."""
from __future__ import annotations

import html
import logging
import os
from typing import Callable, List, Optional

from PyQt6.QtCore import QMimeData, Qt
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
)

from core.paths import resource_path
from microservices.clients.email_client import EmailServiceClient
from services.email import (
    EmailConfig,
    EmailDraft,
    IncomingEmailMessage,
    OperatorSignature,
    build_email_subject,
    build_reply_subject,
    compose_email_html_body,
    compose_html_with_signature,
    compose_plain_text_override,
    format_reply_snippet_html,
    html_to_plain_text,
    parse_and_validate_recipients,
    strip_signature_from_html,
)
from ui.email_preview_dialog import EmailPreviewDialog
from ui.inbox_browser_dialog import InboxBrowserDialog
from ui.shell.async_runner import BackgroundTask

logger = logging.getLogger(__name__)

__all__ = ["InboxBrowserDialog", "EmailPreviewDialog", "EmailSendDialog"]


class EmailSendDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `EmailSendDialog` per la gestione di email invio finestra di dialogo (dell'interfaccia grafica PyQt6).

    Attributes:
        _default_async_send (bool): Parametro relativo a predefinito asincrono invio (`_default_async_send`).
        _auto_fetch_inbox_on_open (bool): Parametro relativo a automatico recupero casella Posta in Arrivo su apertura (`_auto_fetch_inbox_on_open`).
        _last_signature_id (Optional[int]): Identificativo univoco relativo a ultimo firma email (`_last_signature_id`).
        raw_email: Parametro relativo a grezzo email (`raw_email`).
        base_html: Stringa o testo per base HTML (`base_html`).
        current_html: Stringa o testo per corrente HTML (`current_html`).
        signatures_map (dict[Optional[int], str]): Parametro relativo a firme email mappatura (`signatures_map`).
        signatures_meta (dict[int, OperatorSignature]): Parametro relativo a firme email metadati (`signatures_meta`).
        _injected_signatures: Parametro relativo a injected firme email (`_injected_signatures`).
        _config_provider: Parametro relativo a configurazione provider (`_config_provider`).
        _explicit_config: Parametro relativo a esplicito configurazione (`_explicit_config`).
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
    """

    _default_async_send: bool = True
    _auto_fetch_inbox_on_open: bool = True
    _last_signature_id: Optional[int] = None

    def __init__(
        self,
        raw_email: str,
        html_content: str = "",
        config: Optional[EmailConfig] = None,
        doc_reference: str = "",
        is_confirmation: bool = False,
        initial_reply_email: Optional[IncomingEmailMessage] = None,
        parent=None,
        *,
        language: str = "IT",
        initial_subject: Optional[str] = None,
        attachments: Optional[List[str]] = None,
        enable_inbox_reply: bool = True,
        editable_plain_mode: bool = False,
        plain_body: Optional[str] = None,
        allow_multiple_recipients: bool = False,
        remember_last_signature: bool = False,
        signatures: Optional[List[OperatorSignature]] = None,
        window_title: Optional[str] = None,
        subtitle_text: Optional[str] = None,
        recipient_label: Optional[str] = None,
        recipient_placeholder: Optional[str] = None,
        config_provider: Optional[Callable[[], EmailConfig]] = None,
    ) -> None:
        """Inizializza una nuova istanza di `EmailSendDialog` configurando lo stato interno e le dipendenze.

        Args:
            raw_email (str): Parametro relativo a grezzo email (`raw_email`).
            html_content (str): Contenuto del messaggio o del documento formattato in HTML.
            config (Optional[EmailConfig]): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            doc_reference (str): Parametro relativo a documento riferimento (`doc_reference`).
            is_confirmation (bool): Flag booleano di controllo per verifica conferma (`is_confirmation`).
            initial_reply_email (Optional[IncomingEmailMessage]): Parametro relativo a iniziale risposta email (`initial_reply_email`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
            initial_subject (Optional[str]): Stringa o testo per iniziale oggetto dell'email (`initial_subject`).
            attachments (Optional[List[str]]): Parametro relativo a allegati (`attachments`).
            enable_inbox_reply (bool): Flag booleano di controllo per abilitazione casella Posta in Arrivo risposta (`enable_inbox_reply`).
            editable_plain_mode (bool): Parametro relativo a modificabile testo semplice modalità (`editable_plain_mode`).
            plain_body (Optional[str]): Stringa o testo per testo semplice corpo (`plain_body`).
            allow_multiple_recipients (bool): Flag booleano di controllo per abilitazione multiple destinatari (`allow_multiple_recipients`).
            remember_last_signature (bool): Parametro relativo a remember ultimo firma email (`remember_last_signature`).
            signatures (Optional[List[OperatorSignature]]): Parametro relativo a firme email (`signatures`).
            window_title (Optional[str]): Stringa o testo per finestra titolo (`window_title`).
            subtitle_text (Optional[str]): Stringa o testo per subtitle testo (`subtitle_text`).
            recipient_label (Optional[str]): Stringa o testo per destinatario etichetta (`recipient_label`).
            recipient_placeholder (Optional[str]): Parametro relativo a destinatario placeholder (`recipient_placeholder`).
            config_provider (Optional[Callable[[], EmailConfig]]): Parametro relativo a configurazione provider (`config_provider`).
        """
        super().__init__(parent)
        self.raw_email = (raw_email or "").strip()
        self.base_html = html_content or ""
        self.current_html = self.base_html
        self.signatures_map: dict[Optional[int], str] = {}
        self.signatures_meta: dict[int, OperatorSignature] = {}
        self._injected_signatures = signatures
        self._config_provider = config_provider
        self._explicit_config = config
        self.config: EmailConfig = (
            config
            if config is not None
            else (config_provider() if config_provider else EmailServiceClient().load_email_config())
        )
        self.doc_reference = (doc_reference or "").strip()
        self.is_confirmation = is_confirmation
        self.language = str(language or "IT").strip().upper() or "IT"
        self.initial_subject = initial_subject
        self.attachments: list[str] = [str(p) for p in (attachments or []) if p]
        self.enable_inbox_reply = enable_inbox_reply
        self.editable_plain_mode = editable_plain_mode
        self.initial_plain_body = plain_body if plain_body is not None else ""
        self.allow_multiple_recipients = allow_multiple_recipients
        self.remember_last_signature = remember_last_signature
        self._window_title = window_title
        self._subtitle_text = subtitle_text
        self._recipient_label = recipient_label
        self._recipient_placeholder = recipient_placeholder
        self._manual_preview_override: bool = False

        self.selected_reply_email: Optional[IncomingEmailMessage] = initial_reply_email if enable_inbox_reply else None
        self._reply_messages_by_uid: dict[str, IncomingEmailMessage] = {}
        self.worker: Optional[BackgroundTask] = None
        self._inbox_worker: Optional[BackgroundTask] = None

        self.setWindowTitle(self._window_title or self.tr("Send by Email"))
        self.resize(660, 600 if (editable_plain_mode or self.attachments) else 560)
        self.setMinimumWidth(540)
        self.setWindowIcon(QIcon(resource_path("assets/icons/email.svg")))

        self._build_ui()
        self._init_signature_and_preview()
        if self.enable_inbox_reply:
            if initial_reply_email is not None:
                self.add_or_select_reply_email(initial_reply_email, select=True)
            elif self._auto_fetch_inbox_on_open and self.raw_email:
                self.fetch_matching_inbox_emails(self.raw_email, auto_select_latest=True)
        self._validate_email_live()

    @classmethod
    def from_draft(
        cls,
        draft: EmailDraft,
        config: Optional[EmailConfig] = None,
        signatures: Optional[List[OperatorSignature]] = None,
        parent=None,
    ) -> "EmailSendDialog":
        """Esegue l'operazione di da bozza (`from_draft`) di `EmailSendDialog`.

        Args:
            draft (EmailDraft): Parametro relativo a bozza (`draft`).
            config (Optional[EmailConfig]): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            signatures (Optional[List[OperatorSignature]]): Parametro relativo a firme email (`signatures`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.

        Returns:
            'EmailSendDialog': Istanza di `'EmailSendDialog'` risultante dall'esecuzione.
        """
        return cls(
            raw_email=draft.to,
            html_content=draft.html_body,
            config=config,
            doc_reference=draft.doc_reference,
            is_confirmation=draft.is_confirmation,
            parent=parent,
            initial_subject=draft.subject or None,
            attachments=list(draft.attachments),
            enable_inbox_reply=draft.enable_inbox_reply,
            editable_plain_mode=draft.editable_plain_mode,
            plain_body=draft.plain_body,
            signatures=signatures,
            subtitle_text=draft.subtitle_text or None,
            recipient_label=draft.recipient_label or None,
        )

    def _build_ui(self) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `EmailSendDialog`."""
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 20, 20, 20)

        # 1. Header
        header_layout = QHBoxLayout()
        icon_lbl = QLabel()
        icon_lbl.setPixmap(QIcon(resource_path("assets/icons/email.svg")).pixmap(32, 32))

        header_texts = QVBoxLayout()
        header_title = QLabel(self.tr("<b>Invia Messaggio via Email</b>"))
        header_title.setStyleSheet("font-size: 16px; color: #0284c7;")

        subtitle_text = self._subtitle_text or self.tr(
            "Invia il messaggio formattato in HTML al destinatario e ne archivia una copia nella Posta Inviata (IMAP)."
        )
        if self.doc_reference and not self._subtitle_text:
            subtitle_text += f" (Rif: {self.doc_reference})"
        header_sub = QLabel(subtitle_text)
        header_sub.setStyleSheet("color: #475569; font-size: 11px;")
        header_sub.setWordWrap(True)
        header_texts.addWidget(header_title)
        header_texts.addWidget(header_sub)

        header_layout.addWidget(icon_lbl)
        header_layout.addLayout(header_texts)
        header_layout.addStretch()
        layout.addLayout(header_layout)

        # 2. Fields Box
        fields_box = QFrame()
        fields_box.setStyleSheet(
            "background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px;"
        )
        fields_layout = QVBoxLayout(fields_box)
        fields_layout.setSpacing(8)

        rec_lbl_text = self._recipient_label or self.tr("<b>Destinatario Email:</b>")
        fields_layout.addWidget(QLabel(rec_lbl_text))
        self.email_input = QLineEdit(self.raw_email)
        self.email_input.setPlaceholderText(
            self._recipient_placeholder or self.tr("ospite@email.com")
        )
        self.email_input.setStyleSheet(
            "padding: 8px; font-size: 13px; font-weight: bold; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        self.email_input.textChanged.connect(self._validate_email_live)
        fields_layout.addWidget(self.email_input)

        self.email_status_lbl = QLabel()
        self.email_status_lbl.setStyleSheet("font-size: 11px;")
        fields_layout.addWidget(self.email_status_lbl)

        # Optional Inbox Threading UI
        if self.enable_inbox_reply:
            fields_layout.addWidget(
                QLabel(self.tr("<b>Rispondi a Email Ricevuta (Conversazione):</b>"))
            )
            reply_row = QHBoxLayout()
            reply_row.setSpacing(6)
            self.reply_thread_combo = QComboBox()
            self.reply_thread_combo.setStyleSheet(
                "padding: 6px; font-size: 12px; border: 1px solid #cbd5e1; border-radius: 6px;"
            )
            self.reply_thread_combo.addItem(
                self.tr("-- Nuova conversazione (Non rispondere a un messaggio specifico) --"),
                None,
            )
            self.reply_thread_combo.currentIndexChanged.connect(self._on_reply_thread_changed)
            reply_row.addWidget(self.reply_thread_combo, 1)

            self.browse_inbox_btn = QPushButton(self.tr("📬 Sfoglia Posta in Arrivo..."))
            self.browse_inbox_btn.setStyleSheet(
                "padding: 6px 12px; font-size: 12px; font-weight: bold; color: #0284c7; "
                "background-color: #f0f9ff; border: 1px solid #bae6fd; border-radius: 6px;"
            )
            self.browse_inbox_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.browse_inbox_btn.clicked.connect(self._on_browse_inbox_clicked)
            reply_row.addWidget(self.browse_inbox_btn)
            fields_layout.addLayout(reply_row)

            self.reply_snippet_lbl = QLabel()
            self.reply_snippet_lbl.setWordWrap(True)
            self.reply_snippet_lbl.setStyleSheet(
                "background-color: #e0f2fe; border-left: 3px solid #0284c7; border-radius: 4px; "
                "padding: 6px 10px; font-size: 11px; color: #0c4a6e;"
            )
            self.reply_snippet_lbl.setVisible(False)
            fields_layout.addWidget(self.reply_snippet_lbl)

            self.include_quoted_history_cb = QCheckBox(
                self.tr("Includi storico della conversazione originale in calce all'email")
            )
            self.include_quoted_history_cb.setChecked(True)
            self.include_quoted_history_cb.setEnabled(False)
            self.include_quoted_history_cb.setStyleSheet(
                "color: #334155; font-size: 11px; border: none; padding: 0;"
            )
            self.include_quoted_history_cb.toggled.connect(self._on_include_quoted_toggled)
            fields_layout.addWidget(self.include_quoted_history_cb)

        # Subject
        fields_layout.addWidget(QLabel(self.tr("<b>Oggetto Email:</b>")))
        default_subj = (
            self.initial_subject
            if self.initial_subject is not None
            else build_email_subject(
                self.doc_reference,
                is_confirmation=self.is_confirmation,
                language=self.language,
            )
        )
        self.subject_input = QLineEdit(default_subj)
        self.subject_input.setStyleSheet(
            "padding: 8px; font-size: 13px; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        fields_layout.addWidget(self.subject_input)

        # Signature selector
        fields_layout.addWidget(QLabel(self.tr("<b>Firma Operatore:</b>")))
        self.signature_combo = QComboBox()
        self.signature_combo.setStyleSheet(
            "padding: 6px; font-size: 12px; border: 1px solid #cbd5e1; border-radius: 6px;"
        )
        fields_layout.addWidget(self.signature_combo)

        layout.addWidget(fields_box)

        # Optional Attachments Summary Bar
        if self.attachments:
            att_frame = QFrame()
            att_frame.setStyleSheet("background-color: #f1f5f9; border-radius: 6px; padding: 6px;")
            att_layout = QHBoxLayout(att_frame)
            att_layout.setContentsMargins(8, 4, 8, 4)
            att_desc_parts = []
            for att_path in self.attachments:
                fname = os.path.basename(att_path)
                size_str = f" ({os.path.getsize(att_path) // 1024} KB)" if os.path.isfile(att_path) else ""
                att_desc_parts.append(f"<strong>{html.escape(fname)}</strong>{size_str}")
            att_label = QLabel(self.tr("📎 Allegati: ") + ", ".join(att_desc_parts))
            att_label.setWordWrap(True)
            att_layout.addWidget(att_label)
            layout.addWidget(att_frame)

        # Optional Plain Text Body Editor
        if self.editable_plain_mode:
            body_lbl = QLabel(self.tr("<b>Testo Email:</b>"))
            layout.addWidget(body_lbl)
            self.body_edit = QTextEdit()
            self.body_edit.setAcceptRichText(False)
            self.body_edit.setPlainText(self.initial_plain_body)
            self.body_edit.setStyleSheet(
                "border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff; padding: 6px; font-size: 12px;"
            )
            self.body_edit.textChanged.connect(self._on_body_text_changed)
            layout.addWidget(self.body_edit, 1)

        # 3. Options & Progress
        opts_layout = QVBoxLayout()
        opts_layout.setSpacing(6)

        self.copy_cb = QCheckBox(
            self.tr("Copia anche il contenuto negli Appunti (Ctrl + V di riserva con formattazione HTML)")
        )
        self.copy_cb.setChecked(not self.editable_plain_mode)
        self.copy_cb.setStyleSheet("color: #334155; font-size: 11px;")
        opts_layout.addWidget(self.copy_cb)

        self.progress_lbl = QLabel()
        self.progress_lbl.setStyleSheet("font-size: 11px; color: #0284c7; font-weight: bold;")
        opts_layout.addWidget(self.progress_lbl)

        layout.addLayout(opts_layout)

        # 4. Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        self.preview_email_btn = QPushButton(self.tr("Anteprima / Modifica HTML..."))
        self.preview_email_btn.setStyleSheet(
            "padding: 8px 14px; border-radius: 6px; color: #0284c7; border: 1px solid #bae6fd; background-color: #f0f9ff;"
        )
        self.preview_email_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.preview_email_btn.clicked.connect(self._open_dedicated_preview)

        self.cancel_btn = QPushButton(self.tr("Annulla"))
        self.cancel_btn.setStyleSheet("padding: 8px 16px; border-radius: 6px; color: #475569;")
        self.cancel_btn.clicked.connect(self.reject)

        self.send_btn = QPushButton(self.tr("Invia Email"))
        self.send_btn.setIcon(QIcon(resource_path("assets/icons/email.svg")))
        self.send_btn.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; font-size: 13px; "
            "padding: 10px 22px; border-radius: 6px; border: none;"
        )
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._on_send_clicked)

        btn_layout.addWidget(self.preview_email_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.send_btn)
        layout.addLayout(btn_layout)

    @staticmethod
    def _format_combo_label(msg: IncomingEmailMessage) -> str:
        """Formatta e genera l'output per menu a tendina etichetta (`_format_combo_label`) di `EmailSendDialog`.

        Args:
            msg (IncomingEmailMessage): Messaggio descrittivo o payload da inviare/registrare.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        date_str = msg.formatted_date or msg.date_str or ""
        subj = (msg.subject or "(Nessun oggetto)").strip()
        if len(subj) > 38:
            subj = subj[:37].rstrip() + "…"
        first_line = ""
        if msg.snippet:
            first_line = msg.snippet.splitlines()[0].strip()
            if len(first_line) > 45:
                first_line = first_line[:44].rstrip() + "…"
        snippet_part = f' — "{first_line}"' if first_line else ""
        return f"📅 {date_str} | {subj}{snippet_part}"

    def add_or_select_reply_email(self, msg: IncomingEmailMessage, select: bool = True) -> int:
        """Esegue l'operazione di aggiunta oppure selezione risposta email (`add_or_select_reply_email`) di `EmailSendDialog`.

        Args:
            msg (IncomingEmailMessage): Messaggio descrittivo o payload da inviare/registrare.
            select (bool): Parametro relativo a selezione (`select`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        if not self.enable_inbox_reply:
            return -1
        key = f"{msg.folder}:{msg.uid}" if msg.uid else (msg.message_id or id(msg))
        key_str = str(key)
        self._reply_messages_by_uid[key_str] = msg

        existing_idx = self.reply_thread_combo.findData(key_str)
        if existing_idx < 0:
            label = self._format_combo_label(msg)
            self.reply_thread_combo.blockSignals(True)
            self.reply_thread_combo.addItem(label, key_str)
            existing_idx = self.reply_thread_combo.count() - 1
            tooltip_lines = [
                f"Da: {msg.display_sender}",
                f"Data: {msg.formatted_date or msg.date_str}",
                f"Oggetto: {msg.subject}",
            ]
            if msg.snippet:
                tooltip_lines.append(f"\nPrime righe:\n{msg.snippet}")
            self.reply_thread_combo.setItemData(
                existing_idx, "\n".join(tooltip_lines), Qt.ItemDataRole.ToolTipRole
            )
            self.reply_thread_combo.blockSignals(False)

        if select:
            self.reply_thread_combo.setCurrentIndex(existing_idx)
            self._on_reply_thread_changed(existing_idx)
        return existing_idx

    def fetch_matching_inbox_emails(self, query_email: str, auto_select_latest: bool = True) -> None:
        """Recupera e restituisce matching casella Posta in Arrivo email (`fetch_matching_inbox_emails`) di `EmailSendDialog`.

        Args:
            query_email (str): Parametro relativo a query email (`query_email`).
            auto_select_latest (bool): Flag booleano di controllo per automatico selezione latest (`auto_select_latest`).
        """
        client = EmailServiceClient()
        if not self.enable_inbox_reply:
            return
        if not self._default_async_send:
            ok, _msg, items = client.fetch_inbox(
                search_query=query_email,
                folder="INBOX",
                limit=15,
                config_override=self.config,
            )
            self._on_inbox_fetch_completed(ok, items, auto_select_latest)
            return

        cfg = self.config
        worker = BackgroundTask(
            lambda: client.fetch_inbox(
                search_query=query_email,
                folder="INBOX",
                limit=15,
                config_override=cfg,
            ),
            error_fallback=lambda exc: (False, str(exc), []),
            parent=None,
        )
        worker.result_ready.connect(
            lambda res: self._on_inbox_fetch_completed(
                bool(res[0]), list(res[2] or []), auto_select_latest
            )
        )
        worker.finished.connect(worker.deleteLater)
        self._inbox_worker = worker
        worker.start()

    def _on_inbox_fetch_completed(
        self, ok: bool, items: List[IncomingEmailMessage], auto_select_latest: bool
    ) -> None:
        """Gestisce l'evento o il callback relativo a casella Posta in Arrivo recupero completata (`_on_inbox_fetch_completed`) di `EmailSendDialog`.

        Args:
            ok (bool): Parametro relativo a esito positivo (`ok`).
            items (List[IncomingEmailMessage]): Parametro relativo a elementi (`items`).
            auto_select_latest (bool): Flag booleano di controllo per automatico selezione latest (`auto_select_latest`).
        """
        self._inbox_worker = None
        if not ok or not items:
            return
        for idx, item in enumerate(items):
            should_select = auto_select_latest and idx == 0 and self.selected_reply_email is None
            self.add_or_select_reply_email(item, select=should_select)

    def _on_browse_inbox_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a browse casella Posta in Arrivo cliccato (`_on_browse_inbox_clicked`) di `EmailSendDialog`.
        """
        dlg = InboxBrowserDialog(
            config=self.config,
            initial_query=self.email_input.text().strip(),
            folder="INBOX",
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_message is not None:
            chosen = dlg.selected_message
            self.add_or_select_reply_email(chosen, select=True)
            if not self.email_input.text().strip() and chosen.effective_reply_email:
                self.email_input.setText(chosen.effective_reply_email)

    def _on_reply_thread_changed(self, _idx: int) -> None:
        """Gestisce l'evento o il callback relativo a risposta thread modificato (`_on_reply_thread_changed`) di `EmailSendDialog`.

        Args:
            _idx (int): Valore numerico o indice per idx (`_idx`).
        """
        if not self.enable_inbox_reply:
            return
        key = self.reply_thread_combo.currentData()
        msg = self._reply_messages_by_uid.get(str(key)) if key is not None else None
        self.selected_reply_email = msg

        if msg is not None:
            self.include_quoted_history_cb.setEnabled(True)
            self.reply_snippet_lbl.setText(format_reply_snippet_html(msg))
            self.reply_snippet_lbl.setVisible(True)
            self.subject_input.setText(
                build_reply_subject(
                    msg.subject,
                    reference_code=self.doc_reference,
                    is_confirmation=self.is_confirmation,
                )
            )
        else:
            self.include_quoted_history_cb.setEnabled(False)
            self.reply_snippet_lbl.clear()
            self.reply_snippet_lbl.setVisible(False)
            self.subject_input.setText(
                self.initial_subject
                if self.initial_subject is not None
                else build_email_subject(
                    self.doc_reference,
                    is_confirmation=self.is_confirmation,
                    language=self.language,
                )
            )

        self._apply_selected_signature()

    def _on_include_quoted_toggled(self, _checked: bool) -> None:
        """Gestisce l'evento o il callback relativo a inclusione citato toggled (`_on_include_quoted_toggled`) di `EmailSendDialog`.

        Args:
            _checked (bool): Parametro relativo a checked (`_checked`).
        """
        self._apply_selected_signature()

    def _on_body_text_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a corpo testo modificato (`_on_body_text_changed`) di `EmailSendDialog`.
        """
        self._manual_preview_override = False
        self._apply_selected_signature()

    def _is_sending(self) -> bool:
        """Verifica la condizione relativa a invio (`_is_sending`) di `EmailSendDialog`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self.worker is not None and self.worker.isRunning()

    def _cleanup_inbox_worker(self) -> None:
        """Rimuove o azzera casella Posta in Arrivo thread worker (`_cleanup_inbox_worker`) di `EmailSendDialog`.
        """
        if self._inbox_worker is not None:
            try:
                self._inbox_worker.result_ready.disconnect()
            except Exception:
                pass
            if self._inbox_worker.isRunning():
                self._inbox_worker.wait(1500)
            self._inbox_worker = None

    def done(self, r: int) -> None:
        """Esegue l'operazione di done (`done`) di `EmailSendDialog`.

        Args:
            r (int): Parametro relativo a r (`r`).
        """
        self._cleanup_inbox_worker()
        if self.worker is not None:
            try:
                self.worker.result_ready.disconnect()
            except Exception:
                pass
            if self.worker.isRunning():
                self.worker.wait(1500)
            self.worker = None
        super().done(r)

    def reject(self) -> None:
        """Esegue l'operazione di rifiuto (`reject`) di `EmailSendDialog`."""
        if self._is_sending():
            return
        self._cleanup_inbox_worker()
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `EmailSendDialog` arrestando eventuali task attivi.

        Args:
            event (QCloseEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if self._is_sending():
            event.ignore()
            return
        self._cleanup_inbox_worker()
        super().closeEvent(event)

    def _open_dedicated_preview(self) -> None:
        """Avvia, configura o prepara dedicated anteprima (`_open_dedicated_preview`) di `EmailSendDialog`.
        """
        html_to_show = self.current_html
        if self.editable_plain_mode and not self._manual_preview_override:
            html_to_show = self._build_html_body()
        dlg = EmailPreviewDialog(html_to_show, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.current_html = dlg.html_content
            self._manual_preview_override = True
            self.progress_lbl.setText(self.tr("HTML personalizzato manualmente"))

    def _init_signature_and_preview(self) -> None:
        """Avvia, configura o prepara firma email e anteprima (`_init_signature_and_preview`) di `EmailSendDialog`.
        """
        self.signature_combo.blockSignals(True)
        self.signature_combo.clear()
        self.signature_combo.addItem(self.tr("-- Nessuna Firma --"), None)
        self.signatures_map = {None: ""}
        self.signatures_meta = {}

        default_index = 0
        try:
            sigs = (
                self._injected_signatures
                if self._injected_signatures is not None
                else EmailServiceClient().list_signatures()
            )
            last_id = type(self)._last_signature_id if self.remember_last_signature else None
            for idx, sig in enumerate(sigs, start=1):
                self.signature_combo.addItem(f"{sig.operator_name} ({sig.department})", sig.id)
                self.signatures_map[sig.id] = sig.html_content
                self.signatures_meta[sig.id] = sig
                if last_id is not None:
                    if sig.id == last_id:
                        default_index = idx
                elif sig.is_default and default_index == 0:
                    default_index = idx
        except Exception as e:
            logger.warning("Failed to load email signatures: %s", e)

        self.signature_combo.setCurrentIndex(default_index if default_index > 0 else 0)
        self.signature_combo.blockSignals(False)
        self._apply_selected_signature()
        self.signature_combo.currentIndexChanged.connect(self._on_signature_changed)

    @staticmethod
    def _strip_signature_from_html(html_str: str, strip_quoted: bool = True) -> str:
        """Esegue l'operazione di rimozione firma email da HTML (`_strip_signature_from_html`) di `EmailSendDialog`.

        Args:
            html_str (str): Stringa o testo per HTML stringa (`html_str`).
            strip_quoted (bool): Parametro relativo a rimozione citato (`strip_quoted`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return strip_signature_from_html(html_str, strip_quoted=strip_quoted)

    @classmethod
    def _compose_html_with_signature(
        cls,
        html_str: str,
        signature_html: Optional[str],
        quoted_reply_html: Optional[str] = None,
    ) -> str:
        """Formatta e genera l'output per HTML con firma email (`_compose_html_with_signature`) di `EmailSendDialog`.

        Args:
            html_str (str): Stringa o testo per HTML stringa (`html_str`).
            signature_html (Optional[str]): Stringa o testo per firma email HTML (`signature_html`).
            quoted_reply_html (Optional[str]): Stringa o testo per citato risposta HTML (`quoted_reply_html`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return compose_html_with_signature(
            html_str,
            signature_html,
            quoted_reply_html=quoted_reply_html,
        )

    def _build_html_body(self) -> str:
        """Costruisce e restituisce HTML corpo (`_build_html_body`) di `EmailSendDialog`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        sig_id = self.signature_combo.currentData()
        sig_html = self.signatures_map.get(sig_id, "")
        include_quoted = bool(
            self.enable_inbox_reply
            and self.selected_reply_email is not None
            and hasattr(self, "include_quoted_history_cb")
            and self.include_quoted_history_cb.isChecked()
        )
        return compose_email_html_body(
            base_html=self.base_html,
            current_html=self.current_html,
            signature_html=sig_html,
            editable_plain_mode=self.editable_plain_mode,
            plain_text_body=self.body_edit.toPlainText() if self.editable_plain_mode else "",
            manual_preview_override=self._manual_preview_override,
            quoted_reply_email=self.selected_reply_email,
            include_quoted=include_quoted,
        )

    def _apply_selected_signature(self) -> None:
        """Esegue la procedura di selezionato firma email (`_apply_selected_signature`) di `EmailSendDialog`.
        """
        self.current_html = self._build_html_body()

    def _on_signature_changed(self, _idx: int) -> None:
        """Gestisce l'evento o il callback relativo a firma email modificato (`_on_signature_changed`) di `EmailSendDialog`.

        Args:
            _idx (int): Valore numerico o indice per idx (`_idx`).
        """
        if self.remember_last_signature:
            sig_id = self.signature_combo.currentData()
            type(self)._last_signature_id = sig_id
        self._manual_preview_override = False
        self._apply_selected_signature()

    def _parse_and_validate_recipients(self, raw_value: str) -> tuple[bool, Optional[str]]:
        """Analizza ed estrae e validazione destinatari (`_parse_and_validate_recipients`) di `EmailSendDialog`.

        Args:
            raw_value (str): Parametro relativo a grezzo valore (`raw_value`).

        Returns:
            tuple[bool, Optional[str]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        return parse_and_validate_recipients(
            raw_value,
            allow_multiple=self.allow_multiple_recipients,
        )

    def _validate_email_live(self) -> None:
        """Verifica e valida email in tempo reale (`_validate_email_live`) di `EmailSendDialog`."""
        raw = self.email_input.text()
        valid, err = self._parse_and_validate_recipients(raw)
        if not valid:
            self.email_status_lbl.setText(f"⚠️ {err or self.tr('Email non valida')}")
            self.email_status_lbl.setStyleSheet("color: #dc2626; font-size: 11px;")
            self.send_btn.setEnabled(False)
            self.send_btn.setStyleSheet(
                "background-color: #94a3b8; color: #ffffff; font-weight: bold; font-size: 13px; "
                "padding: 10px 22px; border-radius: 6px; border: none;"
            )
        else:
            self.email_status_lbl.setText(self.tr("✅ Indirizzo email valido"))
            self.email_status_lbl.setStyleSheet("color: #16a34a; font-size: 11px;")
            self.send_btn.setEnabled(True)
            self.send_btn.setStyleSheet(
                "background-color: #0284c7; color: #ffffff; font-weight: bold; font-size: 13px; "
                "padding: 10px 22px; border-radius: 6px; border: none;"
            )

    def _resolve_active_config(self) -> EmailConfig:
        """Individua e risolve attivo configurazione (`_resolve_active_config`) di `EmailSendDialog`.

        Returns:
            EmailConfig: Istanza di `EmailConfig` risultante dall'esecuzione.
        """
        if self._explicit_config is not None:
            return self._explicit_config
        if self._config_provider is not None:
            return self._config_provider()
        return EmailServiceClient().load_email_config()

    def _on_send_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a invio cliccato (`_on_send_clicked`) di `EmailSendDialog`.
        """
        if self._is_sending():
            return

        recipient = self.email_input.text().strip()
        valid, err = self._parse_and_validate_recipients(recipient)
        if not valid:
            QMessageBox.warning(
                self,
                self.tr("Destinatario Non Valido"),
                self.tr("Inserisci un indirizzo email valido:\n{error}").format(error=err),
            )
            return

        subject = self.subject_input.text().strip()
        if not subject:
            QMessageBox.warning(
                self,
                self.tr("Oggetto Mancante"),
                self.tr("L'oggetto dell'email non può essere vuoto."),
            )
            return

        self.config = self._resolve_active_config()
        if not (self.config.smtp_host or "").strip():
            QMessageBox.critical(
                self,
                self.tr("SMTP non configurato"),
                self.tr("Configurare i parametri SMTP nelle impostazioni di PaoloSoft prima di inviare."),
            )
            return

        if not self._manual_preview_override:
            self._apply_selected_signature()

        if not self.current_html.strip():
            QMessageBox.warning(
                self,
                self.tr("Corpo Vuoto"),
                self.tr("Il corpo dell'email non può essere vuoto."),
            )
            return

        sig_id = self.signature_combo.currentData()
        custom_plain_text = compose_plain_text_override(
            editable_plain_mode=self.editable_plain_mode,
            manual_preview_override=self._manual_preview_override,
            plain_text_body=self.body_edit.toPlainText() if self.editable_plain_mode else "",
            signature_meta=self.signatures_meta.get(sig_id),
        )

        if self.copy_cb.isChecked():
            clipboard = QApplication.clipboard()
            mime = QMimeData()
            mime.setHtml(self.current_html)
            mime.setText(custom_plain_text or html_to_plain_text(self.current_html))
            clipboard.setMimeData(mime)

        in_reply_to = self.selected_reply_email.message_id if self.selected_reply_email else None
        references = self.selected_reply_email.references if self.selected_reply_email else None
        reply_to_uid = self.selected_reply_email.uid if self.selected_reply_email else None
        reply_to_folder = (
            (self.selected_reply_email.folder or "INBOX")
            if self.selected_reply_email
            else "INBOX"
        )

        email_client = EmailServiceClient()
        if not self._default_async_send:
            success, msg = email_client.send_email(
                recipient=recipient,
                subject=subject,
                html_content=self.current_html,
                custom_plain_text=custom_plain_text,
                in_reply_to=in_reply_to,
                references=references,
                reply_to_uid=reply_to_uid,
                reply_to_folder=reply_to_folder,
                signature_id=None,
                append_default_signature=False,
                attachments=self.attachments or None,
                config_override=self.config,
            )
            if success:
                self.accept()
            else:
                QMessageBox.warning(self, self.tr("Errore Invio Email"), msg)
            return

        self.send_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.preview_email_btn.setEnabled(False)
        if self.config.imap_append_sent:
            self.progress_lbl.setText(self.tr("Connessione e verifica Posta Inviata IMAP in corso..."))
        else:
            self.progress_lbl.setText(self.tr("Invio messaggio via SMTP in corso..."))

        cfg = self.config
        html_payload = self.current_html
        atts = list(self.attachments or [])
        init_prog = (
            "Verifica preliminare cartella Posta Inviata (IMAP)..."
            if cfg.imap_append_sent
            else "Invio messaggio via SMTP in corso..."
        )
        self.worker = BackgroundTask(
            lambda: email_client.send_email(
                recipient=recipient,
                subject=subject,
                html_content=html_payload,
                custom_plain_text=custom_plain_text,
                in_reply_to=in_reply_to,
                references=references,
                reply_to_uid=reply_to_uid,
                reply_to_folder=reply_to_folder,
                signature_id=None,
                append_default_signature=False,
                attachments=atts or None,
                config_override=cfg,
            ),
            initial_progress=init_prog,
            error_fallback=lambda exc: (False, str(exc)),
            parent=self,
        )
        self.worker.progress.connect(self._on_worker_progress)
        self.worker.result_ready.connect(lambda res: self._on_worker_finished(*res))
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker.start()

    def _on_worker_progress(self, message: str) -> None:
        """Gestisce l'evento o il callback relativo a thread worker avanzamento (`_on_worker_progress`) di `EmailSendDialog`.

        Args:
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        """
        self.progress_lbl.setText(message)

    def _on_worker_finished(self, success: bool, message: str) -> None:
        """Gestisce l'evento o il callback relativo a thread worker completato (`_on_worker_finished`) di `EmailSendDialog`.

        Args:
            success (bool): Parametro relativo a success (`success`).
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        """
        self.worker = None
        self.send_btn.setEnabled(True)
        self.cancel_btn.setEnabled(True)
        self.preview_email_btn.setEnabled(True)

        if success:
            if self.config.imap_append_sent:
                self.progress_lbl.setText(self.tr("Email inviata e salvata nella Posta Inviata!"))
                QMessageBox.information(
                    self,
                    self.tr("Email Inviata"),
                    self.tr(
                        "L'email è stata inviata con successo e una copia conforme "
                        "è stata salvata nella cartella Posta Inviata (IMAP)."
                    ),
                )
            else:
                self.progress_lbl.setText(self.tr("Email inviata con successo via SMTP!"))
                QMessageBox.information(
                    self,
                    self.tr("Email Inviata"),
                    self.tr("L'email è stata inviata con successo via SMTP."),
                )
            self.accept()
        else:
            self.progress_lbl.setText("")
            QMessageBox.critical(
                self,
                self.tr("Errore Invio / Posta Inviata"),
                message,
            )
