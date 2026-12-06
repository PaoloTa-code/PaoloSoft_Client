"""Modulo `ui/settings/gateway_mixin.py` dedicato a gateway di pagamento mixin (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from datetime import date
from typing import Optional
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QScrollArea,
    QWidget,
    QVBoxLayout,
    QGroupBox,
    QFormLayout,
    QComboBox,
    QLineEdit,
    QHBoxLayout,
    QPushButton,
    QCheckBox,
    QLabel,
    QMessageBox,
)
from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.config import is_local_service_url
from core.exceptions import ConfigurationFormatError
from core.paths import resource_path
from microservices.clients.payments_client import PaymentsServiceClient
from services.contracts.payments import (
    DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE,
    PAYMENT_DESCRIPTION_PLACEHOLDERS,
    PAYMENT_DESCRIPTION_PRESETS,
    TEYA_MERCHANT_REFERENCE_MAX_LEN,
    format_payment_reference_template,
    validate_payment_reference_for_teya,
)
from ui.settings.headers_editor import BrowserHeadersEditorWidget
from ui.shell.async_runner import BackgroundTask


class SettingsGatewayMixin:
    """Mixin funzionale `SettingsGatewayMixin` per la gestione di impostazioni gateway di pagamento mixin (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _run_verify_async (bool): Parametro relativo a esecuzione verifica asincrono (`_run_verify_async`).
    """

    _run_verify_async: bool = True

    def setup_payment_gateway_tab(self):
        """Esegue l'operazione di configurazione pagamento gateway di pagamento scheda UI (`setup_payment_gateway_tab`) di `SettingsGatewayMixin`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        self._teya_verify_worker: Optional[BackgroundTask] = None
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(14)
        layout.setContentsMargins(16, 16, 16, 16)

        # 1. Gateway Provider & Credentials Group
        gw_group = QGroupBox(self.tr("Configurazione Gateway di Pagamento"))
        gw_group.setStyleSheet("font-weight: bold;")
        gw_layout = QFormLayout(gw_group)
        gw_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.gw_provider_combo = QComboBox()
        try:
            providers_list = PaymentsServiceClient().get_config().get("supported_providers") or []
            if providers_list:
                for p in providers_list:
                    pid = str(p.get("provider_id") or "")
                    disp = str(p.get("display_name") or pid)
                    if pid:
                        self.gw_provider_combo.addItem(f"{disp} ({pid})", pid)
        except Exception:
            pass
        if self.gw_provider_combo.count() == 0:
            try:
                from services.teya.factory import PaymentGatewayFactory

                for pid, disp in PaymentGatewayFactory.get_supported_providers():
                    self.gw_provider_combo.addItem(f"{disp} ({pid})", pid)
            except ImportError:
                self.gw_provider_combo.addItem("Teya Business (teya)", "teya")
        gw_layout.addRow(self.tr("Provider Gateway:"), self.gw_provider_combo)

        self.teya_url_input = QLineEdit()
        self.teya_url_input.setPlaceholderText("https://business.teya.com")
        gw_layout.addRow(self.tr("URL Portale Teya:"), self.teya_url_input)

        self.teya_username_input = QLineEdit()
        self.teya_username_input.setPlaceholderText("Email o username di accesso a business.teya.com")
        gw_layout.addRow(self.tr("Email / Username Teya:"), self.teya_username_input)

        self.teya_password_input = QLineEdit()
        self.teya_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        pwd_layout = QHBoxLayout()
        pwd_layout.addWidget(self.teya_password_input)
        self.teya_show_pwd_btn = QPushButton(self.tr("Mostra"))
        self.teya_show_pwd_btn.setCheckable(True)
        self.teya_show_pwd_btn.toggled.connect(
            lambda checked: self.teya_password_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        pwd_layout.addWidget(self.teya_show_pwd_btn)
        gw_layout.addRow(self.tr("Password Teya:"), pwd_layout)

        layout.addWidget(gw_group)

        # 2. Defaults Group
        defaults_group = QGroupBox(self.tr("Impostazioni Predefinite per i Preventivi"))
        defaults_group.setStyleSheet("font-weight: bold;")
        def_layout = QFormLayout(defaults_group)
        def_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.teya_default_target_combo = QComboBox()
        self.teya_default_target_combo.addItem(self.tr("Totale preventivo"), "total")
        self.teya_default_target_combo.addItem(self.tr("Caparra confirmatoria"), "caparra")
        def_layout.addRow(self.tr("Importo Link Predefinito:"), self.teya_default_target_combo)

        self.teya_template_preset_combo = QComboBox()
        self.teya_template_preset_combo.setStyleSheet("font-weight: normal;")
        self.teya_template_preset_combo.addItem(self.tr("-- Scegli un formato preimpostato --"), "")
        for preset_label, preset_tpl in PAYMENT_DESCRIPTION_PRESETS:
            self.teya_template_preset_combo.addItem(preset_label, preset_tpl)
        self.teya_template_preset_combo.currentIndexChanged.connect(self._on_teya_template_preset_selected)
        def_layout.addRow(self.tr("Modelli Rapidi Causale:"), self.teya_template_preset_combo)

        self.teya_template_input = QLineEdit()
        self.teya_template_input.setStyleSheet("font-weight: normal;")
        self.teya_template_input.setPlaceholderText(DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE)
        self.teya_template_input.textChanged.connect(self._update_teya_template_preview)
        def_layout.addRow(self.tr("Modello Causale / Riferimento:"), self.teya_template_input)

        # Pulsanti rapidi per inserire segnaposto senza caratteri speciali
        chips_container = QWidget()
        chips_vbox = QVBoxLayout(chips_container)
        chips_vbox.setContentsMargins(0, 0, 0, 0)
        chips_vbox.setSpacing(4)

        quick_rows = (
            (
                "{room_code}",
                "{stay_range}",
                "{stay_range_short}",
                "{check_in_day}",
                "{check_out_day}",
                "{check_out_month}",
                "{check_out_month_short}",
            ),
            (
                "{last_name}",
                "{first_name}",
                "{guest_name}",
                "{room_name}",
                "{check_in_text}",
                "{check_out_text}",
                "{quote_ref}",
            ),
        )
        placeholder_docs = dict(PAYMENT_DESCRIPTION_PLACEHOLDERS)
        for row_tokens in quick_rows:
            row_h = QHBoxLayout()
            row_h.setContentsMargins(0, 0, 0, 0)
            row_h.setSpacing(4)
            for tok in row_tokens:
                btn = QPushButton(tok)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setToolTip(placeholder_docs.get(tok, tok))
                btn.setStyleSheet(
                    "QPushButton { background-color: #f1f5f9; color: #0f172a; border: 1px solid #cbd5e1; "
                    "border-radius: 4px; padding: 2px 6px; font-family: Consolas, monospace; font-size: 11px; "
                    "font-weight: normal; } "
                    "QPushButton:hover { background-color: #e0f2fe; border-color: #0284c7; color: #0369a1; }"
                )
                btn.clicked.connect(lambda _checked=False, t=tok: self._insert_teya_template_placeholder(t))
                row_h.addWidget(btn)
            row_h.addStretch(1)
            chips_vbox.addLayout(row_h)

        self.teya_template_preview_lbl = QLabel()
        self.teya_template_preview_lbl.setWordWrap(True)
        self.teya_template_preview_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #334155;")
        chips_vbox.addWidget(self.teya_template_preview_lbl)

        teya_hint_lbl = QLabel(
            self.tr(
                "Suggerimento Teya: usa segnaposto senza '/' o virgole (es. "
                "\"{room_code} dal {check_in_day} al {check_out_day} {check_out_month} {last_name}\" -> "
                "\"DLX dal 6 al 12 Dicembre Rossi\") e resta entro 60 caratteri."
            )
        )
        teya_hint_lbl.setWordWrap(True)
        teya_hint_lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #64748b;")
        chips_vbox.addWidget(teya_hint_lbl)
        def_layout.addRow(self.tr("Segnaposto e Anteprima:"), chips_container)
        self._update_teya_template_preview()

        self.teya_default_enabled_cb = QCheckBox(self.tr("Abilita link di pagamento di default sui nuovi preventivi"))
        def_layout.addRow("", self.teya_default_enabled_cb)

        layout.addWidget(defaults_group)

        # 2b. Custom Playwright / API Request Headers Group
        self.teya_headers_editor = BrowserHeadersEditorWidget("Teya Business", parent=container)
        layout.addWidget(self.teya_headers_editor)

        # 3. Actions & Status
        from ui.button_styles import apply_button_style

        actions_layout = QHBoxLayout()
        self.save_gw_btn = QPushButton(self.tr("Salva Impostazioni Gateway"))
        self.save_gw_btn.setIcon(QIcon(resource_path("assets/icons/save.svg")))
        apply_button_style(self.save_gw_btn, "#0284c7", padding_v=8, padding_h=16, radius=6)
        self.save_gw_btn.clicked.connect(self.save_payment_gateway_settings)
        actions_layout.addWidget(self.save_gw_btn)

        self.test_teya_btn = QPushButton(self.tr("Verifica Accesso Teya"))
        self.test_teya_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
        apply_button_style(
            self.test_teya_btn,
            "#f1f5f9",
            fg="#334155",
            border="#cbd5e1",
            padding_v=8,
            padding_h=16,
            radius=6,
        )
        self.test_teya_btn.clicked.connect(self.test_teya_connection)
        actions_layout.addWidget(self.test_teya_btn)

        self.gw_status_lbl = QLabel()
        self.gw_status_lbl.setStyleSheet("font-size: 11px; font-weight: bold;")
        actions_layout.addWidget(self.gw_status_lbl)
        actions_layout.addStretch()

        layout.addLayout(actions_layout)
        layout.addStretch()

        scroll.setWidget(container)
        return scroll

    def _on_teya_template_preset_selected(self, index: int) -> None:
        """Applica al campo modello il formato preimpostato selezionato dalla tendina (`_on_teya_template_preset_selected`).

        Args:
            index (int): Indice selezionato in `teya_template_preset_combo`.
        """
        if not hasattr(self, "teya_template_preset_combo") or index <= 0:
            return
        preset_tpl = self.teya_template_preset_combo.itemData(index)
        if isinstance(preset_tpl, str) and preset_tpl.strip():
            self.teya_template_input.setText(preset_tpl)
            self._update_teya_template_preview()

    def _insert_teya_template_placeholder(self, token: str) -> None:
        """Inserisce un segnaposto cliccato nella posizione corrente del cursore di `teya_template_input` (`_insert_teya_template_placeholder`).

        Args:
            token (str): Segnaposto da inserire (es. `'{room_code}'`).
        """
        if not hasattr(self, "teya_template_input"):
            return
        current = self.teya_template_input.text()
        pos = self.teya_template_input.cursorPosition()
        prefix = current[:pos]
        suffix = current[pos:]
        spacer_before = " " if prefix and not prefix.endswith(" ") else ""
        spacer_after = " " if suffix and not suffix.startswith(" ") else ""
        updated = f"{prefix}{spacer_before}{token}{spacer_after}{suffix}"
        self.teya_template_input.setText(updated)
        self.teya_template_input.setCursorPosition(len(prefix) + len(spacer_before) + len(token))
        self.teya_template_input.setFocus()

    def _update_teya_template_preview(self) -> None:
        """Aggiorna l'anteprima in tempo reale della causale e la verifica di compatibilità Teya (`_update_teya_template_preview`)."""
        if not hasattr(self, "teya_template_preview_lbl") or not hasattr(self, "teya_template_input"):
            return
        tpl = self.teya_template_input.text().strip() or DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE
        sample = format_payment_reference_template(
            tpl,
            room_name="Deluxe",
            pms_room_code="DLX_MAT",
            check_in=date(2026, 12, 6),
            check_out=date(2026, 12, 12),
            first_name="Mario",
            last_name="Rossi",
            guest_name="Mario Rossi",
            quote_ref="Q2026-0001",
        )
        ok, issues = validate_payment_reference_for_teya(sample)
        char_len = len(sample)
        if ok:
            self.teya_template_preview_lbl.setText(
                self.tr('Anteprima: "{preview}" ({n}/{max_len} car.) — ✅ Compatibile Teya').format(
                    preview=sample,
                    n=char_len,
                    max_len=TEYA_MERCHANT_REFERENCE_MAX_LEN,
                )
            )
            self.teya_template_preview_lbl.setStyleSheet(
                "font-weight: bold; font-size: 11px; color: #15803d;"
            )
        else:
            details = "; ".join(issues)
            self.teya_template_preview_lbl.setText(
                self.tr(
                    'Anteprima: "{preview}" ({n}/{max_len} car.) — ⚠️ {issues} '
                    "(verrà sanitizzata automaticamente prima dell'invio a Teya)"
                ).format(
                    preview=sample,
                    n=char_len,
                    max_len=TEYA_MERCHANT_REFERENCE_MAX_LEN,
                    issues=details,
                )
            )
            self.teya_template_preview_lbl.setStyleSheet(
                "font-weight: bold; font-size: 11px; color: #b45309;"
            )

    def load_payment_gateway_settings(self):
        """Carica e inizializza pagamento gateway di pagamento impostazioni (`load_payment_gateway_settings`) di `SettingsGatewayMixin`.
        """
        client = PaymentsServiceClient()
        try:
            cfg = client.get_config()
            active_provider = cfg.get("payment_gateway_provider") or "teya"
            idx = self.gw_provider_combo.findData(active_provider)
            if idx >= 0:
                self.gw_provider_combo.setCurrentIndex(idx)
            self.teya_url_input.setText(cfg.get("teya_url") or "https://business.teya.com")
            self.teya_username_input.setText(cfg.get("teya_username") or "")
            self.teya_password_input.setText("")
            self._has_saved_teya_password = bool(cfg.get("has_teya_password"))
            if self._has_saved_teya_password:
                self.teya_password_input.setPlaceholderText(
                    self.tr("(password salvata — lascia vuoto per mantenere)")
                )
            self.teya_template_input.setText(
                cfg.get("teya_default_description_template")
                or DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE
            )
            self._update_teya_template_preview()
            tgt = cfg.get("payment_link_default_target") or "total"
            idx = self.teya_default_target_combo.findData(tgt)
            if idx >= 0:
                self.teya_default_target_combo.setCurrentIndex(idx)
            self.teya_default_enabled_cb.setChecked(bool(cfg.get("payment_link_enabled_by_default", False)))
            if hasattr(self, "teya_headers_editor"):
                self.teya_headers_editor.set_headers(cfg.get("teya_request_headers") or {})
            return
        except Exception as exc:
            import logging

            logging.getLogger(__name__).warning(
                "Payments service unreachable during settings load, falling back to local DB: %s",
                exc,
            )

        from api_sdk.client_config import get_active_server_profile, is_http_thin_client

        if is_http_thin_client() or not is_local_service_url(get_active_server_profile().server_url):
            return

        from core.db.engine import get_session
        from core.db.models import SystemSettings

        self._has_saved_teya_password = False
        session = get_session()
        try:
            settings = session.query(SystemSettings).first()
            if settings:
                active_provider = getattr(settings, "payment_gateway_provider", "teya") or "teya"
                idx = self.gw_provider_combo.findData(active_provider)
                if idx >= 0:
                    self.gw_provider_combo.setCurrentIndex(idx)
                self.teya_url_input.setText(getattr(settings, "teya_url", "https://business.teya.com") or "https://business.teya.com")
                self.teya_username_input.setText(getattr(settings, "teya_username", "") or "")
                self.teya_password_input.setText(getattr(settings, "teya_password", "") or "")
                self.teya_template_input.setText(
                    getattr(settings, "teya_default_description_template", "")
                    or DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE
                )
                self._update_teya_template_preview()
                tgt = getattr(settings, "payment_link_default_target", "total") or "total"
                idx = self.teya_default_target_combo.findData(tgt)
                if idx >= 0:
                    self.teya_default_target_combo.setCurrentIndex(idx)
                self.teya_default_enabled_cb.setChecked(bool(getattr(settings, "payment_link_enabled_by_default", False)))
            if hasattr(self, "teya_headers_editor"):
                from services.browser_headers_store import get_provider_request_headers

                self.teya_headers_editor.set_headers(get_provider_request_headers("teya"))
        finally:
            session.close()

    def save_payment_gateway_settings(self):
        """Salva in modo persistente pagamento gateway di pagamento impostazioni (`save_payment_gateway_settings`) di `SettingsGatewayMixin`.
        """
        custom_headers: Optional[dict[str, str]] = None
        if hasattr(self, "teya_headers_editor"):
            try:
                custom_headers = self.teya_headers_editor.validate_and_get_headers()
            except ConfigurationFormatError as exc:
                self.gw_status_lbl.setText(
                    self.tr("❌ Header HTTP non validi: {error}").format(error=str(exc))
                )
                self.gw_status_lbl.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 11px;")
                QMessageBox.warning(
                    self,
                    self.tr("Header HTTP Teya non validi"),
                    str(exc),
                )
                return

        client = PaymentsServiceClient()
        try:
            client.save_config(
                payment_gateway_provider=self.gw_provider_combo.currentData() or "teya",
                teya_url=self.teya_url_input.text().strip() or "https://business.teya.com",
                teya_username=self.teya_username_input.text().strip(),
                teya_password=self.teya_password_input.text() or None,
                teya_default_description_template=(
                    self.teya_template_input.text().strip()
                    or DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE
                ),
                payment_link_default_target=self.teya_default_target_combo.currentData() or "total",
                payment_link_enabled_by_default=self.teya_default_enabled_cb.isChecked(),
                teya_request_headers=custom_headers,
            )
            CatalogHttpCache.invalidate()
            if self.teya_password_input.text():
                self._has_saved_teya_password = True
            self.gw_status_lbl.setText(self.tr("✅ Impostazioni Gateway salvate con successo!"))
            self.gw_status_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
            QMessageBox.information(
                self,
                self.tr("Impostazioni Salvate"),
                self.tr("Le credenziali e impostazioni del Gateway di Pagamento sono state salvate con successo."),
            )
        except Exception as e:
            self.gw_status_lbl.setText(
                self.tr("❌ Errore durante il salvataggio: {error}").format(error=str(e))
            )
            self.gw_status_lbl.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 11px;")

    def test_teya_connection(self):
        """Esegue l'operazione di test Teya Business connessione (`test_teya_connection`) di `SettingsGatewayMixin`.
        """
        if self._teya_verify_worker is not None and self._teya_verify_worker.isRunning():
            return

        url = self.teya_url_input.text().strip() or "https://business.teya.com"
        user = self.teya_username_input.text().strip()
        pwd = self.teya_password_input.text()
        prov_id = self.gw_provider_combo.currentData() or "teya"
        client = PaymentsServiceClient()
        has_pwd = bool(pwd) or bool(getattr(self, "_has_saved_teya_password", False))

        if not user or not has_pwd:
            QMessageBox.warning(
                self,
                self.tr("Credenziali Mancanti"),
                self.tr("Inserisci Email e Password di Teya prima di verificare la connessione."),
            )
            return

        preview_headers: Optional[dict[str, str]] = None
        if hasattr(self, "teya_headers_editor"):
            try:
                preview_headers = self.teya_headers_editor.validate_and_get_headers()
            except ConfigurationFormatError as exc:
                self.gw_status_lbl.setText(
                    self.tr("❌ Header HTTP non validi: {error}").format(error=str(exc))
                )
                self.gw_status_lbl.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 11px;")
                QMessageBox.warning(
                    self,
                    self.tr("Header HTTP Teya non validi"),
                    str(exc),
                )
                return
        self._last_teya_preview_headers = preview_headers

        self.gw_status_lbl.setText(self.tr("⏳ Verifica accesso a Teya in corso..."))
        self.gw_status_lbl.setStyleSheet("color: #0284c7; font-weight: bold; font-size: 11px;")
        self.test_teya_btn.setEnabled(False)

        use_unattended = is_http_thin_client()
        if not self._run_verify_async:
            ok, msg = client.verify_session(
                headless=True,
                unattended=use_unattended,
                portal_url=url,
                username=user,
                password=pwd or None,
                provider_id=prov_id,
                request_headers=preview_headers,
            )
            self._on_teya_verify_finished(ok, msg)
            return

        worker = BackgroundTask(
            lambda: client.verify_session(
                headless=True,
                unattended=use_unattended,
                portal_url=url,
                username=user,
                password=pwd or None,
                provider_id=prov_id,
                request_headers=preview_headers,
            ),
            error_fallback=lambda exc: (False, str(exc)),
            parent=self,
        )
        worker.result_ready.connect(lambda res: self._on_teya_verify_finished(*res))
        worker.finished.connect(worker.deleteLater)
        self._teya_verify_worker = worker
        worker.start()

    def _on_teya_verify_finished(self, ok: bool, msg: str) -> None:
        """Gestisce l'evento o il callback relativo a Teya Business verifica completato (`_on_teya_verify_finished`) di `SettingsGatewayMixin`.

        Args:
            ok (bool): Parametro relativo a esito positivo (`ok`).
            msg (str): Messaggio descrittivo o payload da inviare/registrare.
        """
        self._teya_verify_worker = None
        self.test_teya_btn.setEnabled(True)
        if ok:
            self.gw_status_lbl.setText(f"✅ {msg}")
            self.gw_status_lbl.setStyleSheet("color: #16a34a; font-weight: bold; font-size: 11px;")
            QMessageBox.information(self, self.tr("Verifica Connessione Teya"), msg)
        else:
            self.gw_status_lbl.setText(self.tr("❌ Verifica fallita"))
            self.gw_status_lbl.setStyleSheet("color: #dc2626; font-weight: bold; font-size: 11px;")
            low_msg = str(msg or "").lower()
            if is_http_thin_client() and any(
                k in low_msg for k in ("teya_interactive_login_required", "captcha", "verifica interattiva", "409")
            ):
                reply = QMessageBox.question(
                    self,
                    self.tr("Accesso Interattivo Teya Richiesto"),
                    self.tr(
                        "{msg}\n\nVuoi aprire la finestra di accesso Teya per risolvere il CAPTCHA e sincronizzare la sessione con il Server?"
                    ).format(msg=msg),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if reply == QMessageBox.StandardButton.Yes:
                    from ui.payments.teya_auth_dialog import TeyaAuthDialog

                    TeyaAuthDialog(
                        request_headers=getattr(self, "_last_teya_preview_headers", None),
                        parent=self,
                    ).exec()
                return
            QMessageBox.warning(self, self.tr("Verifica Connessione Teya"), msg)
