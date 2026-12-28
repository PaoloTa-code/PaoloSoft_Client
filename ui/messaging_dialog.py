"""Modulo `ui/messaging_dialog.py` dedicato a messaggistica istantanea finestra di dialogo (dell'interfaccia grafica PyQt6)."""
import os
import re
from typing import Any, List, Optional
from PyQt6.QtCore import QEventLoop, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QCheckBox,
    QMessageBox,
    QFrame,
    QApplication,
    QComboBox,
)
from core.paths import resource_path
from microservices.clients.email_client import EmailServiceClient
from microservices.clients.messaging_client import MessagingServiceClient
from services.email import (
    OperatorSignature,
    compose_markdown_with_signature,
    format_signature_markdown,
    strip_markdown_signature,
)
from services.whatsapp import (
    DispatchResult,
    IMessagingProvider,
    allow_whatsapp_foreground_transfer,
)
from ui.shell.async_runner import BackgroundTask


class InstantMessagingSendDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `InstantMessagingSendDialog` per la gestione di istantanea messaggistica istantanea invio finestra di dialogo (dell'interfaccia grafica PyQt6).

    Attributes:
        _default_async_send (bool): Parametro relativo a predefinito asincrono invio (`_default_async_send`).
        _last_signature_id (Optional[int]): Identificativo univoco relativo a ultimo firma email (`_last_signature_id`).
        provider: Parametro relativo a provider (`provider`).
        raw_recipient: Stringa grezza del recapito destinatario da validare e normalizzare.
        raw_phone: Parametro relativo a grezzo telefono (`raw_phone`).
        original_message_text: Stringa o testo per originale messaggio testo (`original_message_text`).
        default_prefix: Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).
        doc_reference: Parametro relativo a documento riferimento (`doc_reference`).
        _injected_signatures: Parametro relativo a injected firme email (`_injected_signatures`).
        attachment_path: Percorso sul filesystem per allegato percorso (`attachment_path`).
        allow_multiple_recipients (bool): Se `True`, consente l'inserimento e l'invio sequenziale a più destinatari separati da virgola, punto e virgola o a capo.
        _programmatic_edit (bool): Parametro relativo a programmatic campo di modifica (`_programmatic_edit`).
        _has_manual_message_edits (bool): Parametro relativo a presenza di manuale messaggio edits (`_has_manual_message_edits`).
    """

    _default_async_send: bool = True
    _last_signature_id: Optional[int] = None

    def __init__(
        self,
        provider: IMessagingProvider,
        raw_recipient: str,
        message_text: str,
        default_prefix: str = "39",
        doc_reference: str = "",
        parent=None,
        signatures: Optional[List[OperatorSignature]] = None,
        attachment_path: Optional[str] = None,
        allow_multiple_recipients: bool = False,
    ) -> None:
        """Inizializza una nuova istanza di `InstantMessagingSendDialog` configurando lo stato interno e le dipendenze.

        Args:
            provider (IMessagingProvider): Parametro relativo a provider (`provider`).
            raw_recipient (str): Stringa grezza del recapito destinatario da validare e normalizzare.
            message_text (str): Corpo testuale del messaggio da inviare tramite messaggistica istantanea.
            default_prefix (str): Prefisso telefonico internazionale predefinito (es. `'39'` per l'Italia).
            doc_reference (str): Parametro relativo a documento riferimento (`doc_reference`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
            signatures (Optional[List[OperatorSignature]]): Parametro relativo a firme email (`signatures`).
            attachment_path (Optional[str]): Percorso sul filesystem per allegato percorso (`attachment_path`).
            allow_multiple_recipients (bool): Se `True`, abilita l'invio multiplo sequenziale (2, 3 o più contatti separati da virgola o punto e virgola).
        """
        super().__init__(parent)
        self.provider = provider
        self.raw_recipient = (raw_recipient or "").strip()
        self.raw_phone = self.raw_recipient  # Backward compatibility alias
        self.original_message_text = message_text or ""
        self.default_prefix = default_prefix
        self.doc_reference = doc_reference
        self._injected_signatures = signatures
        self.attachment_path = os.path.abspath(attachment_path) if attachment_path else ""
        self.allow_multiple_recipients = bool(allow_multiple_recipients)
        self._programmatic_edit: bool = False
        self._has_manual_message_edits: bool = False

        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, True)
        self.setWindowTitle(self.tr("Send To {provider}").format(provider=self.provider.display_name))
        self.resize(650, 640 if self.attachment_path else 600)
        self.setWindowIcon(QIcon(resource_path(self.provider.icon_resource)))

        self._build_ui()
        self._init_signature()
        self._validate_phone_live = self._validate_recipient_live  # Alias
        self._validate_recipient_live()

    def exec(self) -> int:
        """Esegue l'operazione di esecuzione (`exec`) di `InstantMessagingSendDialog`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setResult(int(QDialog.DialogCode.Rejected))
        loop = QEventLoop(self)
        self.finished.connect(loop.quit)
        self.destroyed.connect(loop.quit)
        self.show()
        self.raise_()
        self.activateWindow()
        loop.exec()
        try:
            self.finished.disconnect(loop.quit)
        except Exception:
            pass
        return self.result()

    def _build_ui(self) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `InstantMessagingSendDialog`."""
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(18, 16, 18, 16)

        # Header styled according to provider's brand identity
        header_layout = QHBoxLayout()
        header_layout.setSpacing(10)
        icon_lbl = QLabel()
        icon_lbl.setFixedSize(32, 32)
        icon_lbl.setPixmap(QIcon(resource_path(self.provider.icon_resource)).pixmap(32, 32))

        header_texts = QVBoxLayout()
        header_texts.setSpacing(2)
        header_texts.setContentsMargins(0, 0, 0, 0)
        header_title = QLabel(
            self.tr("<b>Invia Documento via {provider}</b>").format(provider=self.provider.display_name)
        )
        header_title.setStyleSheet(f"font-size: 16px; color: {self.provider.primary_color_hex};")

        subtitle_text = self.tr(
            "Apre direttamente {provider} Desktop (o Web) nella chat dell'ospite."
        ).format(provider=self.provider.display_name)
        if self.doc_reference:
            subtitle_text += f" (Rif: {self.doc_reference})"
        header_sub = QLabel(subtitle_text)
        header_sub.setWordWrap(True)
        header_sub.setStyleSheet("color: #475569; font-size: 11px;")
        header_texts.addWidget(header_title)
        header_texts.addWidget(header_sub)

        header_layout.addWidget(icon_lbl)
        header_layout.addLayout(header_texts, 1)
        layout.addLayout(header_layout)

        # Recipient Section (scoped selector prevents border/padding cascading onto child labels)
        recipient_box = QFrame()
        recipient_box.setObjectName("recipientBox")
        recipient_box.setStyleSheet(
            "QFrame#recipientBox { background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; }"
        )
        recipient_box_layout = QVBoxLayout(recipient_box)
        recipient_box_layout.setContentsMargins(14, 12, 14, 12)
        recipient_box_layout.setSpacing(6)

        rec_title = (
            self.tr("<b>{label} (separati da virgola o punto e virgola — 1, 2, 3 o più contatti)</b>").format(
                label=self.provider.recipient_label
            )
            if self.allow_multiple_recipients
            else f"<b>{self.provider.recipient_label}</b>"
        )
        recipient_lbl = QLabel(rec_title)
        recipient_lbl.setStyleSheet("color: #1e293b; font-size: 12px; border: none; background: transparent; padding: 0;")
        recipient_box_layout.addWidget(recipient_lbl)

        self.recipient_input = QLineEdit(self.raw_recipient)
        self.recipient_input.setPlaceholderText(
            "+39 333 1111111, +39 334 2222222, +39 335 3333333"
            if self.allow_multiple_recipients and getattr(self.provider, "provider_id", "") == "whatsapp"
            else self.provider.recipient_placeholder
        )
        self.recipient_input.setStyleSheet(
            "padding: 7px 10px; font-size: 13px; font-weight: bold; "
            "border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff;"
        )
        self.recipient_input.textChanged.connect(self._validate_recipient_live)
        recipient_box_layout.addWidget(self.recipient_input)

        # Backward compatibility property
        self.phone_input = self.recipient_input

        self.recipient_status_lbl = QLabel()
        self.recipient_status_lbl.setStyleSheet("font-size: 11px; border: none; background: transparent; padding: 0;")
        recipient_box_layout.addWidget(self.recipient_status_lbl)
        self.phone_status_lbl = self.recipient_status_lbl

        sig_lbl = QLabel(self.tr("<b>Firma Operatore:</b>"))
        sig_lbl.setStyleSheet(
            "color: #1e293b; font-size: 12px; margin-top: 4px; border: none; background: transparent; padding: 0;"
        )
        recipient_box_layout.addWidget(sig_lbl)

        self.signature_combo = QComboBox()
        self.signature_combo.setStyleSheet(
            "padding: 6px 8px; font-size: 12px; border: 1px solid #cbd5e1; border-radius: 6px; background-color: #ffffff;"
        )
        recipient_box_layout.addWidget(self.signature_combo)

        layout.addWidget(recipient_box)

        # Optional PDF / File Attachment Section
        if self.attachment_path:
            att_box = QFrame()
            att_box.setObjectName("attachmentBox")
            att_box.setStyleSheet(
                "QFrame#attachmentBox { background-color: #ecfdf5; border: 1px solid #86efac; border-radius: 6px; }"
            )
            att_lay = QHBoxLayout(att_box)
            att_lay.setContentsMargins(10, 6, 10, 6)
            att_lay.setSpacing(8)
            att_name = os.path.basename(self.attachment_path)
            self.attachment_lbl = QLabel(
                self.tr("<b>📎 Allegato PDF:</b> {name}").format(name=att_name)
            )
            self.attachment_lbl.setStyleSheet("color: #166534; font-size: 12px; border: none; background: transparent;")
            att_lay.addWidget(self.attachment_lbl, 1)

            btn_open_dir = QPushButton(self.tr("Apri cartella"))
            btn_open_dir.setStyleSheet(
                "padding: 4px 10px; font-size: 11px; border: 1px solid #86efac; "
                "border-radius: 4px; background: white; color: #166534;"
            )
            btn_open_dir.clicked.connect(
                lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.attachment_path)))
            )
            att_lay.addWidget(btn_open_dir)
            layout.addWidget(att_box)

        # Message Preview Section
        msg_lbl = QLabel(self.tr("<b>Anteprima Messaggio (modificabile):</b>"))
        msg_lbl.setStyleSheet("color: #1e293b; font-size: 12px;")
        layout.addWidget(msg_lbl)

        # Apply initial link sanitation if provider supports it
        initial_text = self.provider.sanitize_message(self.original_message_text, strip_link_protocols=True)
        self.message_edit = QPlainTextEdit()
        self.message_edit.setMinimumHeight(200)
        self._set_message_text(initial_text)
        self.message_edit.textChanged.connect(self._on_message_text_changed)
        self.message_edit.setStyleSheet(
            "font-family: 'Segoe UI', 'Segoe UI Emoji', 'Apple Color Emoji', Arial, sans-serif; "
            "font-size: 13px; color: #0f172a; "
            "border: 1px solid #cbd5e1; border-radius: 6px; padding: 10px; background-color: #ffffff;"
        )
        layout.addWidget(self.message_edit, 1)

        # Options Layout
        opts_layout = QVBoxLayout()
        opts_layout.setSpacing(6)

        self.clean_links_cb = QCheckBox(
            self.tr("Pulisci 'https://' dai link (evita riquadri di anteprima invasivi; rimangono cliccabili)")
        )
        self.clean_links_cb.setChecked(self.provider.supports_link_sanitization)
        self.clean_links_cb.setVisible(self.provider.supports_link_sanitization)
        self.clean_links_cb.setStyleSheet("color: #334155; font-size: 11px;")
        self.clean_links_cb.toggled.connect(self._on_clean_links_toggled)
        opts_layout.addWidget(self.clean_links_cb)

        self.copy_cb = QCheckBox(
            self.tr("Copia anche il testo negli Appunti (Ctrl + V di riserva se la chat è lenta a caricare)")
        )
        has_attachment = bool(self.attachment_path and hasattr(self.provider, "dispatch_file"))
        self.copy_cb.setChecked(not has_attachment)
        self.copy_cb.setVisible(not has_attachment)
        self.copy_cb.setStyleSheet("color: #334155; font-size: 11px;")
        opts_layout.addWidget(self.copy_cb)

        auto_send_pref = True
        try:
            auto_send_pref = bool(
                MessagingServiceClient().load_settings().get("whatsapp_auto_send_enter", True)
            )
        except Exception:
            pass

        auto_send_label = (
            self.tr(
                "Invia automaticamente testo + PDF tramite API Win32 (Ctrl+V + Invio su WhatsApp Desktop)"
            )
            if has_attachment
            else self.tr("Invia automaticamente il messaggio (simula Invio su WhatsApp Desktop)")
        )
        self.auto_send_cb = QCheckBox(auto_send_label)
        self.auto_send_cb.setChecked(auto_send_pref)
        self.auto_send_cb.setVisible(getattr(self.provider, "supports_auto_send", False))
        self.auto_send_cb.setStyleSheet("color: #16a34a; font-size: 11px; font-weight: 500;")
        opts_layout.addWidget(self.auto_send_cb)

        layout.addLayout(opts_layout)

        # Action Buttons
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        self.cancel_btn = QPushButton(self.tr("Annulla"))
        self.cancel_btn.setStyleSheet("padding: 8px 16px; border-radius: 6px; color: #475569;")
        self.cancel_btn.clicked.connect(self.reject)

        self.send_btn = QPushButton(self.tr("Invia con {provider}").format(provider=self.provider.display_name))
        self.send_btn.setIcon(QIcon(resource_path(self.provider.icon_resource)))
        self.send_btn.setStyleSheet(
            f"background-color: {self.provider.primary_color_hex}; color: #ffffff; "
            "font-weight: bold; font-size: 13px; padding: 10px 20px; border-radius: 6px; border: none;"
        )
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._on_send_clicked)

        btn_layout.addStretch()
        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.send_btn)
        layout.addLayout(btn_layout)

    def _set_message_text(self, text: str) -> None:
        """Imposta e aggiorna messaggio testo (`_set_message_text`) di `InstantMessagingSendDialog`.

        Args:
            text (str): Stringa di testo da analizzare, formattare o visualizzare.
        """
        prev = self._programmatic_edit
        self._programmatic_edit = True
        try:
            self.message_edit.setPlainText(text)
        finally:
            self._programmatic_edit = prev

    def _on_message_text_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a messaggio testo modificato (`_on_message_text_changed`) di `InstantMessagingSendDialog`.
        """
        if not self._programmatic_edit:
            self._has_manual_message_edits = True

    @staticmethod
    def format_signature_text(operator_name: str, department: str = "Booking Department") -> str:
        """Formatta e genera l'output per firma email testo (`format_signature_text`) di `InstantMessagingSendDialog`.

        Args:
            operator_name (str): Stringa o testo per operatore nome (`operator_name`).
            department (str): Parametro relativo a department (`department`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return format_signature_markdown(operator_name, department)

    @staticmethod
    def _strip_signature(text: str) -> str:
        """Esegue l'operazione di rimozione firma email (`_strip_signature`) di `InstantMessagingSendDialog`.

        Args:
            text (str): Stringa di testo da analizzare, formattare o visualizzare.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return strip_markdown_signature(text)

    def _init_signature(self) -> None:
        """Avvia, configura o prepara firma email (`_init_signature`) di `InstantMessagingSendDialog`."""
        self.signature_combo.blockSignals(True)
        self.signature_combo.clear()
        self.signature_combo.addItem(self.tr("-- Nessuna Firma --"), None)

        default_index = 0
        try:
            sigs = (
                self._injected_signatures
                if self._injected_signatures is not None
                else EmailServiceClient().list_signatures()
            )
            for idx, sig in enumerate(sigs, start=1):
                self.signature_combo.addItem(
                    f"{sig.operator_name} ({sig.department})",
                    {"operator_name": sig.operator_name, "department": sig.department, "id": sig.id}
                )
                if InstantMessagingSendDialog._last_signature_id is not None:
                    if sig.id == InstantMessagingSendDialog._last_signature_id:
                        default_index = idx
                elif sig.is_default:
                    default_index = idx
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning("Failed to load signatures: %s", e)

        if default_index > 0:
            self.signature_combo.setCurrentIndex(default_index)
        else:
            self.signature_combo.setCurrentIndex(0)

        self.signature_combo.blockSignals(False)
        self._apply_selected_signature()
        self.signature_combo.currentIndexChanged.connect(self._on_signature_changed)

    def _on_signature_changed(self, idx: int) -> None:
        """Gestisce l'evento o il callback relativo a firma email modificato (`_on_signature_changed`) di `InstantMessagingSendDialog`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
        """
        sig_data = self.signature_combo.currentData()
        if sig_data and "id" in sig_data:
            InstantMessagingSendDialog._last_signature_id = sig_data["id"]
        else:
            InstantMessagingSendDialog._last_signature_id = None
        self._apply_selected_signature()

    def _apply_selected_signature(self) -> None:
        """Esegue la procedura di selezionato firma email (`_apply_selected_signature`) di `InstantMessagingSendDialog`.
        """
        current_text = self.message_edit.toPlainText()
        base_text = self._strip_signature(current_text)

        sig_data = self.signature_combo.currentData()
        if sig_data:
            full_text = compose_markdown_with_signature(
                base_text,
                sig_data.get("operator_name", ""),
                sig_data.get("department", "Booking Department"),
            )
        else:
            full_text = base_text

        self._set_message_text(full_text)

    def _on_clean_links_toggled(self, checked: bool) -> None:
        """Gestisce l'evento o il callback relativo a pulizia link toggled (`_on_clean_links_toggled`) di `InstantMessagingSendDialog`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        if not self._has_manual_message_edits:
            sanitized = self.provider.sanitize_message(
                self.original_message_text, strip_link_protocols=checked
            )
            self._set_message_text(sanitized)
            self._apply_selected_signature()
            return

        # Preserve manual operator edits while transforming only URLs in place
        current_base = self._strip_signature(self.message_edit.toPlainText())
        if checked:
            updated_base = self.provider.sanitize_message(current_base, strip_link_protocols=True)
        else:
            url_map: dict[str, str] = {}
            for full_url in re.findall(r"https?://\S+", self.original_message_text):
                cleaned = self.provider.sanitize_message(full_url, strip_link_protocols=True)
                if cleaned and cleaned != full_url:
                    url_map[cleaned] = full_url
            updated_base = current_base
            for cleaned, full_url in sorted(url_map.items(), key=lambda kv: len(kv[0]), reverse=True):
                updated_base = re.sub(
                    r"(?<!://)" + re.escape(cleaned),
                    lambda _m, replacement=full_url: replacement,
                    updated_base,
                )
        self._set_message_text(updated_base)
        self._apply_selected_signature()

    def _parse_recipients(self, raw: str) -> tuple[list[str], Optional[str]]:
        """Analizza e valida uno o più destinatari secondo la modalità singola o multipla (`_parse_recipients`).

        Args:
            raw (str): Testo inserito nel campo destinatari.

        Returns:
            tuple[list[str], Optional[str]]: Coppia `(lista_normalizzati, eventuale_errore)`.
        """
        if not self.allow_multiple_recipients:
            normalized, err = self.provider.validate_and_normalize_recipient(
                raw, default_prefix=self.default_prefix
            )
            if err or not normalized:
                return [], err or self.tr("Destinatario non valido")
            return [normalized], None

        parts = [p.strip() for p in re.split(r"[,;\n]+", raw or "") if p.strip()]
        if not parts:
            return [], self.tr("Inserire almeno un destinatario valido.")
        seen: set[str] = set()
        normalized_list: list[str] = []
        for entry in parts:
            norm, err = self.provider.validate_and_normalize_recipient(
                entry, default_prefix=self.default_prefix
            )
            if err or not norm:
                return [], f"{entry}: {err or self.tr('Destinatario non valido')}"
            if norm not in seen:
                seen.add(norm)
                normalized_list.append(norm)
        return normalized_list, None

    def _validate_recipient_live(self) -> None:
        """Verifica e valida destinatario in tempo reale (`_validate_recipient_live`) di `InstantMessagingSendDialog`.
        """
        raw = self.recipient_input.text()
        normalized_list, err = self._parse_recipients(raw)
        if err or not normalized_list:
            self.recipient_status_lbl.setText(f"⚠️ {err or self.tr('Destinatario non valido')}")
            self.recipient_status_lbl.setStyleSheet(
                "color: #dc2626; font-size: 11px; border: none; background: transparent; padding: 0;"
            )
            self.send_btn.setEnabled(False)
            self.send_btn.setStyleSheet(
                "background-color: #94a3b8; color: #ffffff; font-weight: bold; font-size: 13px; "
                "padding: 10px 20px; border-radius: 6px; border: none;"
            )
        else:
            if len(normalized_list) == 1:
                display_str = self.provider.format_recipient_display(normalized_list[0])
                self.recipient_status_lbl.setText(
                    self.tr("✅ Destinatario normalizzato: <b>{recipient}</b>").format(recipient=display_str)
                )
            else:
                formatted = ", ".join(self.provider.format_recipient_display(n) for n in normalized_list)
                self.recipient_status_lbl.setText(
                    self.tr("✅ {count} destinatari pronti: <b>{recipients}</b>").format(
                        count=len(normalized_list), recipients=formatted
                    )
                )
            self.recipient_status_lbl.setStyleSheet(
                "color: #16a34a; font-size: 11px; border: none; background: transparent; padding: 0;"
            )
            self.send_btn.setEnabled(True)
            self.send_btn.setStyleSheet(
                f"background-color: {self.provider.primary_color_hex}; color: #ffffff; "
                "font-weight: bold; font-size: 13px; padding: 10px 20px; border-radius: 6px; border: none;"
            )

    def _on_send_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a invio cliccato (`_on_send_clicked`) di `InstantMessagingSendDialog`.
        """
        raw = self.recipient_input.text()
        normalized_list, err = self._parse_recipients(raw)
        if err or not normalized_list:
            QMessageBox.warning(
                self,
                self.tr("Destinatario Non Valido"),
                self.tr("Inserisci un destinatario valido prima di procedere:\n{error}").format(error=err),
            )
            return

        text = self.message_edit.toPlainText().strip()
        if not text:
            QMessageBox.warning(
                self,
                self.tr("Messaggio Vuoto"),
                self.tr("Il corpo del messaggio non può essere vuoto."),
            )
            return

        has_attachment = bool(self.attachment_path and hasattr(self.provider, "dispatch_file"))
        if self.copy_cb.isChecked() and not has_attachment:
            clipboard = QApplication.clipboard()
            clipboard.setText(text)

        auto_send = True
        if hasattr(self, "auto_send_cb") and self.auto_send_cb.isVisible():
            auto_send = self.auto_send_cb.isChecked()

        # Hide the dialog and yield foreground permission BEFORE opening whatsapp://
        # so Qt/Windows does not pull focus back to PaoloSoft while WhatsApp Desktop activates.
        if self.isVisible():
            self.hide()
            QApplication.processEvents()
        allow_whatsapp_foreground_transfer()

        msg_client = MessagingServiceClient()
        provider_dict = getattr(self.provider, "__dict__", {}) or {}
        has_instance_override = (
            ("dispatch_file" in provider_dict) if has_attachment else ("dispatch" in provider_dict)
        )
        wait_each = len(normalized_list) > 1

        def _dispatch_single(target: str) -> Any:
            """Invia il messaggio o allegato a un singolo destinatario normalizzato (`_dispatch_single`).

            Args:
                target (str): Recapito già normalizzato.

            Returns:
                Any: Risultato `DispatchResult`.
            """
            if not has_instance_override and type(self.provider).__module__.startswith("services.whatsapp"):
                wire_target = f"+{target}" if (target and target.isdigit()) else target
                if has_attachment:
                    return msg_client.send_file(
                        wire_target,
                        self.attachment_path,
                        caption=text,
                        default_prefix=self.default_prefix,
                        prefer_desktop=True,
                        auto_send=auto_send,
                        wait_for_completion=wait_each,
                    )
                return msg_client.send_text(
                    wire_target,
                    text,
                    provider_id=getattr(self.provider, "provider_id", "whatsapp"),
                    default_prefix=self.default_prefix,
                    prefer_desktop=True,
                    auto_send=auto_send,
                    strip_link_protocols=False,
                    wait_for_completion=wait_each,
                )
            if has_attachment:
                return self.provider.dispatch_file(
                    target,
                    self.attachment_path,
                    caption_text=text,
                    prefer_desktop=True,
                    auto_send=auto_send,
                )
            return self.provider.dispatch(target, text, prefer_desktop=True, auto_send=auto_send)

        def _dispatch_task():
            """Invia o notifica task asincrono / schedulato (`_dispatch_task`) di `InstantMessagingSendDialog`.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            if len(normalized_list) == 1:
                return _dispatch_single(normalized_list[0])
            errors: list[str] = []
            last_res: Any = None
            for target in normalized_list:
                res = _dispatch_single(target)
                last_res = res
                if not getattr(res, "success", False):
                    disp = self.provider.format_recipient_display(target)
                    errors.append(f"{disp}: {getattr(res, 'error', None) or 'Invio fallito'}")
            if not errors:
                return last_res or DispatchResult(success=True, method_used="multi", target_uri="")
            return DispatchResult(
                success=False,
                method_used=getattr(last_res, "method_used", "") if last_res else "",
                target_uri="",
                error="\n".join(errors),
            )

        def _on_dispatch_done(result: Any) -> None:
            """Gestisce l'evento o il callback relativo a invio done (`_on_dispatch_done`) di `InstantMessagingSendDialog`.

            Args:
                result (Any): Parametro relativo a risultato (`result`).
            """
            self._send_worker = None
            if not result.success and result.error:
                QMessageBox.warning(self.parentWidget() or self, self.tr("Avviso Invio"), result.error)
            self.accept()

        if not self._default_async_send:
            _on_dispatch_done(_dispatch_task())
            return

        worker = BackgroundTask(
            _dispatch_task,
            error_fallback=lambda exc: DispatchResult(success=False, error=str(exc)),
            parent=self,
        )
        worker.result_ready.connect(_on_dispatch_done)
        self._send_worker = worker
        worker.start()
