"""Modulo `ui/settings/email_mixin.py` dedicato a email mixin (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Optional
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)
from core.paths import resource_path
from microservices.clients.email_client import EmailServiceClient
from services.email import EmailConfig
from ui.shell.async_runner import BackgroundTask
from .theme import (
    SETTINGS_SECTION_META,
    SettingsInfoBanner,
    SettingsSectionCard,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)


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
        meta = SETTINGS_SECTION_META.get("email")

        self.test_full_btn = QPushButton(self.tr("Verifica Completa"))
        self.test_full_btn.setObjectName("settingsBlueBtn")
        self.test_full_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#FFFFFF", 14))
        self.test_full_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_full_btn.setToolTip(self.tr("Verifica connessione SMTP e accesso cartella IMAP Posta Inviata"))
        self.test_full_btn.clicked.connect(self._on_test_full_clicked)

        self.save_email_top_btn = QPushButton(self.tr("Salva Impostazioni Email"))
        self.save_email_top_btn.setObjectName("settingsPrimaryBtn")
        self.save_email_top_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        self.save_email_top_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_email_top_btn.clicked.connect(self.save_email_settings)
        self.save_email_btn = self.save_email_top_btn

        page_shell, layout, _title_lbl = build_settings_page_shell(
            self.tr("Posta Elettronica (SMTP / IMAP)"),
            meta.subtitle if meta else "",
            accent_color=meta.accent_color if meta else "#0284C7",
            actions=[self.test_full_btn, self.save_email_top_btn],
            scrollable=True,
        )

        # Banner di stato diagnostica (nascosto finché vuoto)
        self._email_status_banner = SettingsInfoBanner("", tone="info")
        self._email_status_banner.setVisible(False)
        self.email_status_lbl = self._email_status_banner.text_lbl
        layout.addWidget(self._email_status_banner)

        # 1. Card SMTP
        self.test_smtp_btn = QPushButton(self.tr("Test Connessione SMTP"))
        self.test_smtp_btn.setObjectName("settingsSecondaryBtn")
        self.test_smtp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_smtp_btn.clicked.connect(self._on_test_smtp_clicked)

        smtp_card = SettingsSectionCard(
            self.tr("Server SMTP (Invio Email)"),
            accent_color="#0284C7",
            subtitle=self.tr("Credenziali e parametri del server in uscita utilizzati per inviare preventivi, conferme e report."),
            header_actions=[self.test_smtp_btn],
        )
        smtp_grid = QGridLayout()
        smtp_grid.setHorizontalSpacing(14)
        smtp_grid.setVerticalSpacing(10)

        self.smtp_host_input = QLineEdit()
        self.smtp_host_input.setPlaceholderText("es. mail.hotel.it oppure smtp.gmail.com")

        self.smtp_port_input = QSpinBox()
        self.smtp_port_input.setRange(1, 65535)
        self.smtp_port_input.setValue(587)

        self.smtp_encryption_combo = configure_responsive_combo(QComboBox(), min_chars=8)
        self.smtp_encryption_combo.addItem("STARTTLS", "STARTTLS")
        self.smtp_encryption_combo.addItem("SSL/TLS", "SSL/TLS")
        self.smtp_encryption_combo.addItem("Nessuna", "NONE")
        self.smtp_encryption_combo.currentIndexChanged.connect(self._on_smtp_encryption_changed)

        from core.property_profile import get_property_profile

        profile = get_property_profile()
        self.sender_name_input = QLineEdit()
        self.sender_name_input.setPlaceholderText(f"es. {profile.short_hotel_name}")

        self.sender_email_input = QLineEdit()
        self.sender_email_input.setPlaceholderText(f"es. {profile.info_email}")

        self.smtp_username_input = QLineEdit()
        self.smtp_username_input.setPlaceholderText("Username o indirizzo email completo")

        self.smtp_password_input = QLineEdit()
        self.smtp_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        pwd_wrap = QWidget()
        pwd_wrap.setObjectName("settingsTransparentBox")
        pwd_layout = QHBoxLayout(pwd_wrap)
        pwd_layout.setContentsMargins(0, 0, 0, 0)
        pwd_layout.setSpacing(6)
        pwd_layout.addWidget(self.smtp_password_input, 1)
        self.smtp_show_pwd_btn = QPushButton(self.tr("Mostra"))
        self.smtp_show_pwd_btn.setObjectName("settingsGhostBtn")
        self.smtp_show_pwd_btn.setCheckable(True)
        self.smtp_show_pwd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.smtp_show_pwd_btn.toggled.connect(
            lambda checked: self.smtp_password_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        pwd_layout.addWidget(self.smtp_show_pwd_btn)

        smtp_grid.addWidget(make_field_block(self.tr("Server SMTP"), self.smtp_host_input), 0, 0, 1, 2)
        smtp_grid.addWidget(make_field_block(self.tr("Porta"), self.smtp_port_input), 0, 2)
        smtp_grid.addWidget(make_field_block(self.tr("Crittografia"), self.smtp_encryption_combo), 0, 3)

        smtp_grid.addWidget(make_field_block(self.tr("Nome Mittente"), self.sender_name_input), 1, 0, 1, 2)
        smtp_grid.addWidget(make_field_block(self.tr("Indirizzo Email Mittente"), self.sender_email_input), 1, 2, 1, 2)

        smtp_grid.addWidget(make_field_block(self.tr("Nome Utente SMTP"), self.smtp_username_input), 2, 0, 1, 2)
        smtp_grid.addWidget(make_field_block(self.tr("Password SMTP"), pwd_wrap), 2, 2, 1, 2)

        smtp_grid.setColumnStretch(0, 2)
        smtp_grid.setColumnStretch(1, 2)
        smtp_grid.setColumnStretch(2, 1)
        smtp_grid.setColumnStretch(3, 2)
        smtp_card.body_layout.addLayout(smtp_grid)
        layout.addWidget(smtp_card)

        # 2. Card IMAP
        self.detect_folders_btn = QPushButton(self.tr("Rileva Cartelle IMAP"))
        self.detect_folders_btn.setObjectName("settingsSecondaryBtn")
        self.detect_folders_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.detect_folders_btn.clicked.connect(self._on_detect_imap_folders_clicked)

        self.imap_group = SettingsSectionCard(
            self.tr("Server IMAP (Copia Posta Inviata)"),
            accent_color="#0284C7",
            subtitle=self.tr("Salva automaticamente copia conforme di ogni email inviata nella cartella Posta Inviata della webmail."),
            header_actions=[self.detect_folders_btn],
        )

        self.imap_append_sent_cb = QCheckBox(
            self.tr("Archivia copia conforme nella cartella Posta Inviata (IMAP)")
        )
        self.imap_append_sent_cb.setChecked(True)
        self.imap_append_sent_cb.toggled.connect(self._on_imap_append_toggled)

        self.imap_same_as_smtp_cb = QCheckBox(self.tr("Usa stesse credenziali e host del server SMTP"))
        self.imap_same_as_smtp_cb.toggled.connect(self._on_imap_same_toggled)

        imap_checks = QHBoxLayout()
        imap_checks.setContentsMargins(0, 0, 0, 0)
        imap_checks.setSpacing(20)
        imap_checks.addWidget(self.imap_append_sent_cb)
        imap_checks.addWidget(self.imap_same_as_smtp_cb)
        imap_checks.addStretch(1)
        self.imap_group.body_layout.addLayout(imap_checks)

        imap_grid = QGridLayout()
        imap_grid.setHorizontalSpacing(14)
        imap_grid.setVerticalSpacing(10)

        self.imap_host_input = QLineEdit()
        self.imap_host_input.setPlaceholderText("es. imap.hotel.it oppure imap.gmail.com")

        self.imap_port_input = QSpinBox()
        self.imap_port_input.setRange(1, 65535)
        self.imap_port_input.setValue(993)

        self.imap_encryption_combo = configure_responsive_combo(QComboBox(), min_chars=8)
        self.imap_encryption_combo.addItem("SSL/TLS", "SSL/TLS")
        self.imap_encryption_combo.addItem("STARTTLS", "STARTTLS")
        self.imap_encryption_combo.addItem("Nessuna", "NONE")

        self.imap_username_input = QLineEdit()
        self.imap_username_input.setPlaceholderText("Username o indirizzo email IMAP")

        self.imap_password_input = QLineEdit()
        self.imap_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        imap_pwd_wrap = QWidget()
        imap_pwd_wrap.setObjectName("settingsTransparentBox")
        imap_pwd_layout = QHBoxLayout(imap_pwd_wrap)
        imap_pwd_layout.setContentsMargins(0, 0, 0, 0)
        imap_pwd_layout.setSpacing(6)
        imap_pwd_layout.addWidget(self.imap_password_input, 1)
        self.imap_show_pwd_btn = QPushButton(self.tr("Mostra"))
        self.imap_show_pwd_btn.setObjectName("settingsGhostBtn")
        self.imap_show_pwd_btn.setCheckable(True)
        self.imap_show_pwd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.imap_show_pwd_btn.toggled.connect(
            lambda checked: self.imap_password_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        imap_pwd_layout.addWidget(self.imap_show_pwd_btn)

        self.imap_sent_folder_input = QLineEdit("Sent")
        self.imap_sent_folder_input.setPlaceholderText("Sent oppure Posta inviata")

        self.email_bcc_self_cb = QCheckBox(
            self.tr("Invia sempre copia nascosta (Bcc) all'indirizzo mittente")
        )

        imap_grid.addWidget(make_field_block(self.tr("Server IMAP"), self.imap_host_input), 0, 0, 1, 2)
        imap_grid.addWidget(make_field_block(self.tr("Porta"), self.imap_port_input), 0, 2)
        imap_grid.addWidget(make_field_block(self.tr("Crittografia"), self.imap_encryption_combo), 0, 3)

        imap_grid.addWidget(make_field_block(self.tr("Nome Utente IMAP"), self.imap_username_input), 1, 0, 1, 2)
        imap_grid.addWidget(make_field_block(self.tr("Password IMAP"), imap_pwd_wrap), 1, 2, 1, 2)

        imap_grid.addWidget(make_field_block(self.tr("Cartella Posta Inviata"), self.imap_sent_folder_input), 2, 0, 1, 2)
        imap_grid.addWidget(self.email_bcc_self_cb, 2, 2, 1, 2, Qt.AlignmentFlag.AlignVCenter)

        imap_grid.setColumnStretch(0, 2)
        imap_grid.setColumnStretch(1, 2)
        imap_grid.setColumnStretch(2, 1)
        imap_grid.setColumnStretch(3, 2)
        self.imap_group.body_layout.addLayout(imap_grid)
        layout.addWidget(self.imap_group)
        layout.addStretch(1)

        tab_layout = QVBoxLayout(self.email_tab)
        tab_layout.setContentsMargins(0, 0, 0, 0)
        tab_layout.addWidget(page_shell)

        install_settings_wheel_guard(page_shell)
        self._on_imap_append_toggled(self.imap_append_sent_cb.isChecked())

    def _set_email_status_message(self, message: str, tone: str = "info") -> None:
        """Aggiorna il banner diagnostico Email con messaggio e tono semantico (`_set_email_status_message`).

        Args:
            message (str): Testo dello stato da mostrare all'operatore.
            tone (str): Tono semantico (`'info'`, `'success'`, `'danger'`).
        """
        self.email_status_lbl.setText(message)
        if hasattr(self, "_email_status_banner"):
            self._email_status_banner.set_tone(tone)
            self._email_status_banner.setVisible(bool(message))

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
        self._set_email_status_message(status_message, "info")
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
                self._set_email_status_message(f"✅ {msg}", "success")
                QMessageBox.information(self, self.tr("Test SMTP Riuscito"), msg)
            else:
                self._set_email_status_message(f"❌ {msg}", "danger")
                QMessageBox.warning(self, self.tr("Errore Test SMTP"), msg)
            return

        if mode == "imap_folders":
            if ok and folders:
                self._set_email_status_message(
                    self.tr("✅ Cartelle IMAP trovate: {count}").format(count=len(folders)),
                    "success",
                )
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
                self._set_email_status_message(f"❌ {msg}", "danger")
                QMessageBox.warning(self, self.tr("Errore IMAP"), msg)
            return

        if mode == "full":
            if not ok:
                self._set_email_status_message(f"❌ {msg}", "danger")
                if msg.startswith("SMTP: "):
                    QMessageBox.warning(self, self.tr("Verifica Fallita (SMTP)"), msg[6:])
                elif msg.startswith("IMAP: "):
                    QMessageBox.warning(self, self.tr("Verifica Fallita (IMAP)"), msg[6:])
                else:
                    QMessageBox.warning(self, self.tr("Verifica Fallita"), msg)
                return

            if msg == "SMTP_ONLY":
                self._set_email_status_message(
                    self.tr("✅ Verifica SMTP Superata (copia IMAP Posta Inviata disattivata)."),
                    "success",
                )
                QMessageBox.information(
                    self,
                    self.tr("Verifica Riuscita (Solo SMTP)"),
                    self.tr(
                        "Connessione e autenticazione SMTP verificate con successo.\n"
                        "L'archiviazione IMAP nella cartella Posta Inviata è attualmente disattivata."
                    ),
                )
                return

            self._set_email_status_message(
                self.tr("✅ Verifica Completa Superata: sia SMTP che IMAP sono operativi!"),
                "success",
            )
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
