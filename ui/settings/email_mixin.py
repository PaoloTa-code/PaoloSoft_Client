"""Modulo `ui/settings/email_mixin.py` dedicato a email mixin (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Optional
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QScrollArea,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QGroupBox,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QComboBox,
    QCheckBox,
    QMessageBox,
)
from api_sdk.client_config import is_http_thin_client
from microservices.clients.email_client import EmailServiceClient
from services.email import EmailConfig
from ui.shell.async_runner import BackgroundTask


def _execute_email_diagnostic_check(
    mode: str,
    cfg: EmailConfig,
    *,
    omit_empty_passwords: bool = False,
) -> tuple[bool, str, list[str]]:
    """Esegue la procedura di email diagnostic verifica (`_execute_email_diagnostic_check`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        mode (str): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
        cfg (EmailConfig): Parametro relativo a configurazione (`cfg`).
        omit_empty_passwords (bool): Parametro relativo a omit vuoto passwords (`omit_empty_passwords`).

    Returns:
        tuple[bool, str, list[str]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    client = EmailServiceClient()
    res = client.test_connection(
        mode=mode,
        config=cfg,
        omit_empty_passwords=omit_empty_passwords,
    )
    ok = bool(res.get("ok"))
    smtp_ok = bool(res.get("smtp_ok"))
    smtp_msg = str(res.get("smtp_message") or "")
    imap_ok = bool(res.get("imap_ok"))
    imap_msg = str(res.get("imap_message") or "")
    folders = list(res.get("imap_folders") or [])
    if mode == "smtp":
        return smtp_ok, smtp_msg, []
    if mode == "imap_folders":
        return imap_ok, imap_msg, folders
    if mode == "full":
        if not smtp_ok:
            return False, f"SMTP: {smtp_msg}", []
        if not cfg.imap_append_sent:
            return True, "SMTP_ONLY", []
        if not imap_ok:
            return False, f"IMAP: {imap_msg}", []
        return True, "FULL_OK", folders
    return ok, smtp_msg or imap_msg, folders


class SettingsEmailMixin:
    """Mixin funzionale `SettingsEmailMixin` per la gestione di impostazioni email mixin (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _run_diagnostics_async (bool): Parametro relativo a esecuzione diagnostica asincrono (`_run_diagnostics_async`).
    """

    _run_diagnostics_async: bool = True

    def setup_email_tab(self):
        """Esegue l'operazione di configurazione email scheda UI (`setup_email_tab`) di `SettingsEmailMixin`.
        """
        self._email_diag_worker: Optional[BackgroundTask] = None
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(14)
        layout.setContentsMargins(16, 16, 16, 16)

        # Top Action Bar: prominent save button always visible without scrolling
        top_bar = QHBoxLayout()
        header_title = QLabel(self.tr("<b>Configurazione Posta Elettronica (SMTP / IMAP)</b>"))
        header_title.setStyleSheet("font-size: 13px; color: #0284c7;")
        top_bar.addWidget(header_title)
        top_bar.addStretch()

        from ui.button_styles import apply_button_style

        self.save_email_top_btn = QPushButton(self.tr("💾 Salva Impostazioni Email"))
        apply_button_style(self.save_email_top_btn, "#16a34a", padding_v=6, padding_h=16, radius=4)
        self.save_email_top_btn.clicked.connect(self.save_email_settings)
        top_bar.addWidget(self.save_email_top_btn)
        layout.addLayout(top_bar)

        # 1. SMTP Group
        smtp_group = QGroupBox(self.tr("Configurazione Server SMTP (Invio Email)"))
        smtp_group.setStyleSheet("font-weight: bold;")
        smtp_layout = QFormLayout(smtp_group)
        smtp_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.smtp_host_input = QLineEdit()
        self.smtp_host_input.setPlaceholderText("es. mail.hotel.it oppure smtp.gmail.com")
        smtp_layout.addRow(self.tr("Server SMTP:"), self.smtp_host_input)

        self.smtp_port_input = QSpinBox()
        self.smtp_port_input.setRange(1, 65535)
        self.smtp_port_input.setValue(587)
        smtp_layout.addRow(self.tr("Porta SMTP:"), self.smtp_port_input)

        self.smtp_encryption_combo = QComboBox()
        self.smtp_encryption_combo.addItem("STARTTLS", "STARTTLS")
        self.smtp_encryption_combo.addItem("SSL/TLS", "SSL/TLS")
        self.smtp_encryption_combo.addItem("Nessuna", "NONE")
        self.smtp_encryption_combo.currentIndexChanged.connect(self._on_smtp_encryption_changed)
        smtp_layout.addRow(self.tr("Crittografia SMTP:"), self.smtp_encryption_combo)

        from core.property_profile import get_property_profile

        profile = get_property_profile()
        self.sender_name_input = QLineEdit()
        self.sender_name_input.setPlaceholderText(f"es. {profile.short_hotel_name}")
        smtp_layout.addRow(self.tr("Nome Mittente:"), self.sender_name_input)

        self.sender_email_input = QLineEdit()
        self.sender_email_input.setPlaceholderText(f"es. {profile.info_email}")
        smtp_layout.addRow(self.tr("Indirizzo Email Mittente:"), self.sender_email_input)

        self.smtp_username_input = QLineEdit()
        self.smtp_username_input.setPlaceholderText("Username o indirizzo email completo")
        smtp_layout.addRow(self.tr("Nome Utente SMTP:"), self.smtp_username_input)

        self.smtp_password_input = QLineEdit()
        self.smtp_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        pwd_layout = QHBoxLayout()
        pwd_layout.addWidget(self.smtp_password_input)
        self.smtp_show_pwd_btn = QPushButton(self.tr("Mostra"))
        self.smtp_show_pwd_btn.setCheckable(True)
        self.smtp_show_pwd_btn.toggled.connect(
            lambda checked: self.smtp_password_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        pwd_layout.addWidget(self.smtp_show_pwd_btn)
        smtp_layout.addRow(self.tr("Password SMTP:"), pwd_layout)

        self.test_smtp_btn = QPushButton(self.tr("Verifica Connessione SMTP"))
        apply_button_style(
            self.test_smtp_btn,
            "#ffffff",
            fg="#1e293b",
            border="#cbd5e1",
            padding_v=6,
            padding_h=14,
            radius=4,
            font_weight="normal",
        )
        self.test_smtp_btn.clicked.connect(self._on_test_smtp_clicked)
        smtp_layout.addRow("", self.test_smtp_btn)

        layout.addWidget(smtp_group)

        # 2. IMAP Group
        self.imap_group = QGroupBox(self.tr("Configurazione Server IMAP (Copia Posta Inviata)"))
        self.imap_group.setStyleSheet("font-weight: bold;")
        imap_layout = QFormLayout(self.imap_group)
        imap_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.imap_append_sent_cb = QCheckBox(
            self.tr("Archivia copia conforme nella cartella Posta Inviata (IMAP)")
        )
        self.imap_append_sent_cb.setChecked(True)
        self.imap_append_sent_cb.toggled.connect(self._on_imap_append_toggled)
        imap_layout.addRow("", self.imap_append_sent_cb)

        self.imap_same_as_smtp_cb = QCheckBox(self.tr("Usa stesse credenziali e host del server SMTP"))
        self.imap_same_as_smtp_cb.toggled.connect(self._on_imap_same_toggled)
        imap_layout.addRow("", self.imap_same_as_smtp_cb)

        self.imap_host_input = QLineEdit()
        self.imap_host_input.setPlaceholderText("es. imap.hotel.it oppure imap.gmail.com")
        imap_layout.addRow(self.tr("Server IMAP:"), self.imap_host_input)

        self.imap_port_input = QSpinBox()
        self.imap_port_input.setRange(1, 65535)
        self.imap_port_input.setValue(993)
        imap_layout.addRow(self.tr("Porta IMAP:"), self.imap_port_input)

        self.imap_encryption_combo = QComboBox()
        self.imap_encryption_combo.addItem("SSL/TLS", "SSL/TLS")
        self.imap_encryption_combo.addItem("STARTTLS", "STARTTLS")
        self.imap_encryption_combo.addItem("Nessuna", "NONE")
        imap_layout.addRow(self.tr("Crittografia IMAP:"), self.imap_encryption_combo)

        self.imap_username_input = QLineEdit()
        self.imap_username_input.setPlaceholderText("Username o indirizzo email IMAP")
        imap_layout.addRow(self.tr("Nome Utente IMAP:"), self.imap_username_input)

        self.imap_password_input = QLineEdit()
        self.imap_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        imap_pwd_layout = QHBoxLayout()
        imap_pwd_layout.addWidget(self.imap_password_input)
        self.imap_show_pwd_btn = QPushButton(self.tr("Mostra"))
        self.imap_show_pwd_btn.setCheckable(True)
        self.imap_show_pwd_btn.toggled.connect(
            lambda checked: self.imap_password_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        imap_pwd_layout.addWidget(self.imap_show_pwd_btn)
        imap_layout.addRow(self.tr("Password IMAP:"), imap_pwd_layout)

        folder_layout = QHBoxLayout()
        self.imap_sent_folder_input = QLineEdit("Sent")
        self.imap_sent_folder_input.setPlaceholderText("Sent oppure Posta inviata")
        folder_layout.addWidget(self.imap_sent_folder_input)
        self.detect_folders_btn = QPushButton(self.tr("Rileva Cartelle dal Server"))
        apply_button_style(
            self.detect_folders_btn,
            "#ffffff",
            fg="#1e293b",
            border="#cbd5e1",
            padding_v=6,
            padding_h=12,
            radius=4,
            font_weight="normal",
        )
        self.detect_folders_btn.clicked.connect(self._on_detect_imap_folders_clicked)
        folder_layout.addWidget(self.detect_folders_btn)
        imap_layout.addRow(self.tr("Cartella Posta Inviata:"), folder_layout)

        self.email_bcc_self_cb = QCheckBox(
            self.tr("Invia sempre una copia nascosta (Bcc) all'indirizzo mittente (ulteriore garanzia)")
        )
        imap_layout.addRow("", self.email_bcc_self_cb)

        self.test_full_btn = QPushButton(self.tr("Verifica Completa (SMTP + IMAP Sent)"))
        apply_button_style(self.test_full_btn, "#0284c7", padding_v=8, padding_h=16, radius=4)
        self.test_full_btn.clicked.connect(self._on_test_full_clicked)
        imap_layout.addRow("", self.test_full_btn)

        layout.addWidget(self.imap_group)

        # Status & Action
        self.email_status_lbl = QLabel()
        self.email_status_lbl.setWordWrap(True)
        self.email_status_lbl.setStyleSheet("font-size: 11px;")
        layout.addWidget(self.email_status_lbl)

        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        self.save_email_btn = QPushButton(self.tr("Salva Impostazioni Email"))
        apply_button_style(self.save_email_btn, "#16a34a", padding_v=10, padding_h=24, radius=4)
        self.save_email_btn.clicked.connect(self.save_email_settings)
        btn_layout.addWidget(self.save_email_btn)
        layout.addLayout(btn_layout)

        scroll.setWidget(container)
        tab_layout = QVBoxLayout(self.email_tab)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(scroll)

        self._on_imap_append_toggled(self.imap_append_sent_cb.isChecked())

    def _on_smtp_encryption_changed(self, idx: int):
        """Gestisce l'evento o il callback relativo a SMTP cifratura modificato (`_on_smtp_encryption_changed`) di `SettingsEmailMixin`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
        """
        enc = self.smtp_encryption_combo.currentData() or self.smtp_encryption_combo.currentText()
        if enc == "STARTTLS":
            self.smtp_port_input.setValue(587)
        elif enc == "SSL/TLS":
            self.smtp_port_input.setValue(465)
        elif enc in ("NONE", "Nessuna"):
            self.smtp_port_input.setValue(25)

    def _on_imap_append_toggled(self, checked: bool) -> None:
        """Gestisce l'evento o il callback relativo a IMAP accodamento toggled (`_on_imap_append_toggled`) di `SettingsEmailMixin`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        if checked:
            self.imap_group.setTitle(
                self.tr("Configurazione Server IMAP (Copia Posta Inviata - Attiva)")
            )
        else:
            self.imap_group.setTitle(
                self.tr("Configurazione Server IMAP (Disattivata - Invio solo SMTP)")
            )
        same_as_smtp = self.imap_same_as_smtp_cb.isChecked()
        self.imap_same_as_smtp_cb.setEnabled(checked)
        self.imap_host_input.setEnabled(checked and not same_as_smtp)
        self.imap_port_input.setEnabled(checked)
        self.imap_encryption_combo.setEnabled(checked)
        self.imap_username_input.setEnabled(checked and not same_as_smtp)
        self.imap_password_input.setEnabled(checked and not same_as_smtp)
        self.imap_show_pwd_btn.setEnabled(checked)
        self.imap_sent_folder_input.setEnabled(checked)
        self.detect_folders_btn.setEnabled(checked and not self._is_email_diag_running())

    def _on_imap_same_toggled(self, checked: bool):
        """Gestisce l'evento o il callback relativo a IMAP medesimo toggled (`_on_imap_same_toggled`) di `SettingsEmailMixin`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        if checked:
            smtp_h = self.smtp_host_input.text().strip()
            if smtp_h.startswith("smtp."):
                self.imap_host_input.setText(smtp_h.replace("smtp.", "imap.", 1))
            else:
                self.imap_host_input.setText(smtp_h)
            self.imap_username_input.setText(self.smtp_username_input.text().strip())
            self.imap_password_input.setText(self.smtp_password_input.text())
        imap_enabled = self.imap_append_sent_cb.isChecked()
        self.imap_host_input.setEnabled(imap_enabled and not checked)
        self.imap_username_input.setEnabled(imap_enabled and not checked)
        self.imap_password_input.setEnabled(imap_enabled and not checked)

    def _get_current_email_config(self) -> EmailConfig:
        """Recupera e restituisce corrente email configurazione (`_get_current_email_config`) di `SettingsEmailMixin`.

        Returns:
            EmailConfig: Istanza di `EmailConfig` risultante dall'esecuzione.
        """
        return EmailConfig(
            smtp_host=self.smtp_host_input.text().strip(),
            smtp_port=self.smtp_port_input.value(),
            smtp_encryption=(
                self.smtp_encryption_combo.currentData()
                or self.smtp_encryption_combo.currentText()
            ),
            smtp_username=self.smtp_username_input.text().strip(),
            smtp_password=self.smtp_password_input.text(),
            sender_name=self.sender_name_input.text().strip(),
            sender_email=self.sender_email_input.text().strip(),
            imap_host=self.imap_host_input.text().strip(),
            imap_port=self.imap_port_input.value(),
            imap_encryption=(
                self.imap_encryption_combo.currentData()
                or self.imap_encryption_combo.currentText()
            ),
            imap_username=self.imap_username_input.text().strip(),
            imap_password=self.imap_password_input.text(),
            imap_sent_folder=self.imap_sent_folder_input.text().strip() or "Sent",
            email_bcc_self=self.email_bcc_self_cb.isChecked(),
            imap_append_sent=self.imap_append_sent_cb.isChecked(),
        )

    def _is_email_diag_running(self) -> bool:
        """Verifica la condizione relativa a email diag in esecuzione (`_is_email_diag_running`) di `SettingsEmailMixin`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool(self._email_diag_worker is not None and self._email_diag_worker.isRunning())

    def _set_diag_buttons_enabled(self, enabled: bool) -> None:
        """Imposta e aggiorna diag pulsanti abilitato (`_set_diag_buttons_enabled`) di `SettingsEmailMixin`.

        Args:
            enabled (bool): Parametro relativo a abilitato (`enabled`).
        """
        self.test_smtp_btn.setEnabled(enabled)
        self.detect_folders_btn.setEnabled(enabled and self.imap_append_sent_cb.isChecked())
        self.test_full_btn.setEnabled(enabled)

    def _start_email_diagnostic(self, mode: str, status_message: str) -> None:
        """Avvia, configura o prepara email diagnostic (`_start_email_diagnostic`) di `SettingsEmailMixin`.

        Args:
            mode (str): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
            status_message (str): Parametro relativo a stato messaggio (`status_message`).
        """
        if self._is_email_diag_running():
            return
        cfg = self._get_current_email_config()
        omit_pwds = bool(
            getattr(self, "_has_saved_smtp_password", False)
            or getattr(self, "_has_saved_imap_password", False)
        )
        self.email_status_lbl.setText(status_message)
        self.email_status_lbl.setStyleSheet("color: #0284c7; font-size: 11px;")
        self._set_diag_buttons_enabled(False)

        if not self._run_diagnostics_async:
            ok, msg, folders = _execute_email_diagnostic_check(
                mode, cfg, omit_empty_passwords=omit_pwds
            )
            self._on_email_diagnostic_finished(mode, ok, msg, folders)
            return

        worker = BackgroundTask(
            lambda: (mode, *_execute_email_diagnostic_check(mode, cfg, omit_empty_passwords=omit_pwds)),
            error_fallback=lambda exc: (mode, False, str(exc), []),
            parent=self,
        )
        worker.result_ready.connect(lambda res: self._on_email_diagnostic_finished(*res))
        worker.finished.connect(worker.deleteLater)
        self._email_diag_worker = worker
        worker.start()

    def _on_email_diagnostic_finished(self, mode: str, ok: bool, msg: str, folders: list) -> None:
        """Gestisce l'evento o il callback relativo a email diagnostic completato (`_on_email_diagnostic_finished`) di `SettingsEmailMixin`.

        Args:
            mode (str): Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
            ok (bool): Parametro relativo a esito positivo (`ok`).
            msg (str): Messaggio descrittivo o payload da inviare/registrare.
            folders (list): Parametro relativo a cartelle (`folders`).
        """
        self._email_diag_worker = None
        self._set_diag_buttons_enabled(True)
        if mode == "smtp":
            if ok:
                self.email_status_lbl.setText(f"✅ {msg}")
                self.email_status_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
                QMessageBox.information(self, self.tr("Test SMTP Riuscito"), msg)
            else:
                self.email_status_lbl.setText(f"❌ {msg}")
                self.email_status_lbl.setStyleSheet("color: #dc2626; font-size: 11px;")
                QMessageBox.warning(self, self.tr("Errore Test SMTP"), msg)
            return

        if mode == "imap_folders":
            if ok and folders:
                self.email_status_lbl.setText(
                    self.tr("✅ Cartelle IMAP trovate: {count}").format(count=len(folders))
                )
                self.email_status_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
                for f in folders:
                    if f.lower() in ["sent", "posta inviata", "inbox.sent", "sent messages", "sent items"]:
                        self.imap_sent_folder_input.setText(f)
                        break
                QMessageBox.information(
                    self,
                    self.tr("Cartelle IMAP Rilevate"),
                    self.tr(
                        "Cartelle disponibili sul server:\n{folders}\n\nCartella Posta Inviata impostata su: {sent}"
                    ).format(
                        folders="\n".join([f"• {f}" for f in folders]),
                        sent=self.imap_sent_folder_input.text(),
                    ),
                )
            else:
                self.email_status_lbl.setText(f"❌ {msg}")
                self.email_status_lbl.setStyleSheet("color: #dc2626; font-size: 11px;")
                QMessageBox.warning(self, self.tr("Errore IMAP"), msg)
            return

        if mode == "full":
            if not ok:
                self.email_status_lbl.setText(f"❌ {msg}")
                self.email_status_lbl.setStyleSheet("color: #dc2626; font-size: 11px;")
                if msg.startswith("SMTP: "):
                    QMessageBox.warning(self, self.tr("Verifica Fallita (SMTP)"), msg[6:])
                elif msg.startswith("IMAP: "):
                    QMessageBox.warning(self, self.tr("Verifica Fallita (IMAP)"), msg[6:])
                else:
                    QMessageBox.warning(self, self.tr("Verifica Fallita"), msg)
                return

            if msg == "SMTP_ONLY":
                self.email_status_lbl.setText(
                    self.tr("✅ Verifica SMTP Superata (copia IMAP Posta Inviata disattivata).")
                )
                self.email_status_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
                QMessageBox.information(
                    self,
                    self.tr("Verifica Riuscita (Solo SMTP)"),
                    self.tr(
                        "Connessione e autenticazione SMTP verificate con successo.\n"
                        "L'archiviazione IMAP nella cartella Posta Inviata è attualmente disattivata."
                    ),
                )
                return

            self.email_status_lbl.setText(
                self.tr("✅ Verifica Completa Superata: sia SMTP che IMAP sono operativi!")
            )
            self.email_status_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
            QMessageBox.information(
                self,
                self.tr("Verifica Completa Riuscita"),
                self.tr(
                    "Tutti i controlli sono stati superati:\n"
                    "• Connessione e autenticazione SMTP: OK\n"
                    "• Connessione e accesso Posta Inviata IMAP: OK"
                ),
            )

    def _on_test_smtp_clicked(self):
        """Gestisce l'evento o il callback relativo a test SMTP cliccato (`_on_test_smtp_clicked`) di `SettingsEmailMixin`.
        """
        self._start_email_diagnostic("smtp", self.tr("Test connessione SMTP in corso..."))

    def _on_detect_imap_folders_clicked(self):
        """Gestisce l'evento o il callback relativo a rilevamento IMAP cartelle cliccato (`_on_detect_imap_folders_clicked`) di `SettingsEmailMixin`.
        """
        self._start_email_diagnostic(
            "imap_folders", self.tr("Connessione e recupero cartelle IMAP in corso...")
        )

    def _on_test_full_clicked(self):
        """Gestisce l'evento o il callback relativo a test completo cliccato (`_on_test_full_clicked`) di `SettingsEmailMixin`.
        """
        self._start_email_diagnostic(
            "full", self.tr("Verifica completa SMTP + IMAP in corso...")
        )

    def load_email_settings(self):
        """Carica e inizializza email impostazioni (`load_email_settings`) di `SettingsEmailMixin`."""
        client = EmailServiceClient()
        cfg = None
        try:
            s = client.load_config_summary()
            self._has_saved_smtp_password = bool(s.get("has_smtp_password"))
            self._has_saved_imap_password = bool(s.get("has_imap_password"))
            cfg = EmailConfig(
                smtp_host=str(s.get("smtp_host") or ""),
                smtp_port=int(s.get("smtp_port") or 587),
                smtp_encryption=str(s.get("smtp_encryption") or "STARTTLS"),
                smtp_username=str(s.get("smtp_username") or ""),
                smtp_password="",
                sender_name=str(s.get("sender_name") or ""),
                sender_email=str(s.get("sender_email") or ""),
                imap_host=str(s.get("imap_host") or ""),
                imap_port=int(s.get("imap_port") or 993),
                imap_encryption=str(s.get("imap_encryption") or "SSL/TLS"),
                imap_username=str(s.get("imap_username") or ""),
                imap_password="",
                imap_sent_folder=str(s.get("imap_sent_folder") or "Sent"),
                imap_append_sent=bool(s.get("imap_append_sent", True)),
                email_bcc_self=bool(s.get("email_bcc_self", False)),
            )
            if self._has_saved_smtp_password:
                self.smtp_password_input.setPlaceholderText(
                    self.tr("(password salvata — lascia vuoto per mantenere)")
                )
            if self._has_saved_imap_password:
                self.imap_password_input.setPlaceholderText(
                    self.tr("(password salvata — lascia vuoto per mantenere)")
                )
        except Exception as exc:
            import logging

            logging.getLogger(__name__).warning(
                "Email service unreachable during settings load, falling back to local DB: %s",
                exc,
            )
            cfg = None

        if cfg is None:
            self._has_saved_smtp_password = False
            self._has_saved_imap_password = False
            if not is_http_thin_client():
                try:
                    from services.email import load_email_settings_values

                    cfg = load_email_settings_values()
                except Exception:
                    cfg = None
            if not cfg:
                return

        self.smtp_host_input.setText(cfg.smtp_host or "")

        # Set encryption with blocked signals so it doesn't overwrite custom port
        enc = (cfg.smtp_encryption or "STARTTLS").strip()
        enc_key = "NONE" if enc.upper() in {"NONE", "NESSUNA"} else enc
        idx = self.smtp_encryption_combo.findData(enc_key)
        if idx < 0:
            idx = self.smtp_encryption_combo.findText(enc)
        if idx >= 0:
            self.smtp_encryption_combo.blockSignals(True)
            self.smtp_encryption_combo.setCurrentIndex(idx)
            self.smtp_encryption_combo.blockSignals(False)
        self.smtp_port_input.setValue(int(cfg.smtp_port or 587))

        self.sender_name_input.setText(cfg.sender_name or "")
        self.sender_email_input.setText(cfg.sender_email or "")
        self.smtp_username_input.setText(cfg.smtp_username or "")
        self.smtp_password_input.setText(cfg.smtp_password or "")

        imap_append = bool(cfg.imap_append_sent)
        self.imap_append_sent_cb.setChecked(imap_append)

        self.imap_host_input.setText(cfg.imap_host or "")
        i_enc = (cfg.imap_encryption or "SSL/TLS").strip()
        i_enc_key = "NONE" if i_enc.upper() in {"NONE", "NESSUNA"} else i_enc
        i_idx = self.imap_encryption_combo.findData(i_enc_key)
        if i_idx < 0:
            i_idx = self.imap_encryption_combo.findText(i_enc)
        if i_idx >= 0:
            self.imap_encryption_combo.blockSignals(True)
            self.imap_encryption_combo.setCurrentIndex(i_idx)
            self.imap_encryption_combo.blockSignals(False)
        self.imap_port_input.setValue(int(cfg.imap_port or 993))

        self.imap_username_input.setText(cfg.imap_username or "")
        self.imap_password_input.setText(cfg.imap_password or "")
        self.imap_sent_folder_input.setText(cfg.imap_sent_folder or "Sent")
        self.email_bcc_self_cb.setChecked(bool(cfg.email_bcc_self))
        self._on_imap_append_toggled(imap_append)

    def save_email_settings(self):
        """Salva in modo persistente email impostazioni (`save_email_settings`) di `SettingsEmailMixin`."""
        try:
            cfg = self._get_current_email_config()
            omit_pwds = bool(
                getattr(self, "_has_saved_smtp_password", False)
                or getattr(self, "_has_saved_imap_password", False)
            )
            EmailServiceClient().save_config(cfg, omit_empty_passwords=omit_pwds)
            if cfg.smtp_password:
                self._has_saved_smtp_password = True
            if cfg.imap_password:
                self._has_saved_imap_password = True
            QMessageBox.information(
                self,
                self.tr("Impostazioni Salvate"),
                self.tr("Le impostazioni di invio email e sincronizzazione IMAP sono state salvate con successo."),
            )
        except Exception as e:
            QMessageBox.critical(
                self,
                self.tr("Errore"),
                self.tr("Impossibile salvare le impostazioni email: {error}").format(error=str(e)),
            )
