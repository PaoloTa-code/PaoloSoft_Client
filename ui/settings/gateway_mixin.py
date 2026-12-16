"""Modulo `ui/settings/gateway_mixin.py` dedicato a gateway di pagamento mixin (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from datetime import date
from typing import Optional
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from api_sdk.remote_catalogs import CatalogHttpCache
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
from .theme import (
    SETTINGS_SECTION_META,
    SettingsSectionCard,
    apply_status_pill_style,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)


class SettingsGatewayMixin:
    """Mixin funzionale `SettingsGatewayMixin` per la gestione di impostazioni gateway di pagamento mixin (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _run_verify_async (bool): Parametro relativo a esecuzione verifica asincrono (`_run_verify_async`).
    """

    _run_verify_async: bool = True

    def setup_payment_gateway_tab(self):
        """Esegue l'operazione di configurazione pagamento gateway di pagamento scheda UI (`setup_payment_gateway_tab`) di `SettingsGatewayMixin`.

        Returns:
            QWidget: Pagina shell con barra azioni superiore fissa e card di configurazione Teya.
        """
        self._teya_verify_worker: Optional[BackgroundTask] = None
        meta = SETTINGS_SECTION_META.get("gateway")

        self.gw_status_lbl = QLabel()
        self.gw_status_lbl.setVisible(False)

        self.test_teya_btn = QPushButton(self.tr("Verifica Accesso Teya"))
        self.test_teya_btn.setObjectName("settingsSecondaryBtn")
        self.test_teya_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
        self.test_teya_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_teya_btn.clicked.connect(self.test_teya_connection)

        self.save_gw_btn = QPushButton(self.tr("Salva Impostazioni Gateway"))
        self.save_gw_btn.setObjectName("settingsPrimaryBtn")
        self.save_gw_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        self.save_gw_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_gw_btn.clicked.connect(self.save_payment_gateway_settings)

        page_shell, layout, _title_lbl = build_settings_page_shell(
            self.tr("Gateway di Pagamento (Teya)"),
            meta.subtitle if meta else "",
            accent_color=meta.accent_color if meta else "#0284C7",
            badge_widget=self.gw_status_lbl,
            actions=[self.test_teya_btn, self.save_gw_btn],
            scrollable=True,
        )

        # 1. Card: Connessione e Credenziali Gateway
        gw_card = SettingsSectionCard(
            self.tr("Connessione e Credenziali Gateway"),
            accent_color="#0284C7",
            subtitle=self.tr("Parametri di accesso al portale Teya Business per la generazione e verifica dei link di pagamento."),
        )
        gw_grid = QGridLayout()
        gw_grid.setHorizontalSpacing(14)
        gw_grid.setVerticalSpacing(10)

        self.gw_provider_combo = configure_responsive_combo(QComboBox(), min_chars=12)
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
            self.gw_provider_combo.addItem("Teya Business (teya)", "teya")

        self.teya_url_input = QLineEdit()
        self.teya_url_input.setPlaceholderText("https://business.teya.com")

        self.teya_username_input = QLineEdit()
        self.teya_username_input.setPlaceholderText("Email o username di accesso a business.teya.com")

        self.teya_password_input = QLineEdit()
        self.teya_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        pwd_wrap = QWidget()
        pwd_wrap.setObjectName("settingsTransparentBox")
        pwd_layout = QHBoxLayout(pwd_wrap)
        pwd_layout.setContentsMargins(0, 0, 0, 0)
        pwd_layout.setSpacing(6)
        pwd_layout.addWidget(self.teya_password_input, 1)
        self.teya_show_pwd_btn = QPushButton(self.tr("Mostra"))
        self.teya_show_pwd_btn.setObjectName("settingsGhostBtn")
        self.teya_show_pwd_btn.setCheckable(True)
        self.teya_show_pwd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.teya_show_pwd_btn.toggled.connect(
            lambda checked: self.teya_password_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        pwd_layout.addWidget(self.teya_show_pwd_btn)

        gw_grid.addWidget(make_field_block(self.tr("Provider Gateway"), self.gw_provider_combo), 0, 0)
        gw_grid.addWidget(make_field_block(self.tr("URL Portale Teya"), self.teya_url_input), 0, 1)
        gw_grid.addWidget(make_field_block(self.tr("Email / Username Teya"), self.teya_username_input), 1, 0)
        gw_grid.addWidget(make_field_block(self.tr("Password Teya"), pwd_wrap), 1, 1)
        gw_grid.setColumnStretch(0, 1)
        gw_grid.setColumnStretch(1, 1)
        gw_card.body_layout.addLayout(gw_grid)
        layout.addWidget(gw_card)

        # 2. Card: Causale Sicura Teya e Predefiniti Preventivi
        defaults_card = SettingsSectionCard(
            self.tr("Causale Sicura Teya e Predefiniti Preventivi"),
            accent_color="#0F766E",
            subtitle=self.tr("Configura l'importo predefinito del link e il formato della causale compatibile con i limiti Teya (max 60 caratteri)."),
        )
        def_grid = QGridLayout()
        def_grid.setHorizontalSpacing(14)
        def_grid.setVerticalSpacing(10)

        self.teya_default_target_combo = configure_responsive_combo(QComboBox(), min_chars=12)
        self.teya_default_target_combo.addItem(self.tr("Totale preventivo"), "total")
        self.teya_default_target_combo.addItem(self.tr("Caparra confirmatoria"), "caparra")

        self.teya_template_preset_combo = configure_responsive_combo(QComboBox(), min_chars=14)
        self.teya_template_preset_combo.addItem(self.tr("-- Scegli un formato preimpostato --"), "")
        for preset_label, preset_tpl in PAYMENT_DESCRIPTION_PRESETS:
            self.teya_template_preset_combo.addItem(preset_label, preset_tpl)
        self.teya_template_preset_combo.currentIndexChanged.connect(self._on_teya_template_preset_selected)

        self.teya_template_input = QLineEdit()
        self.teya_template_input.setPlaceholderText(DEFAULT_TEYA_SAFE_PAYMENT_DESCRIPTION_TEMPLATE)
        self.teya_template_input.textChanged.connect(self._update_teya_template_preview)

        def_grid.addWidget(make_field_block(self.tr("Importo Link Predefinito"), self.teya_default_target_combo), 0, 0)
        def_grid.addWidget(make_field_block(self.tr("Modelli Rapidi Causale"), self.teya_template_preset_combo), 0, 1)
        def_grid.addWidget(make_field_block(self.tr("Modello Causale / Riferimento"), self.teya_template_input), 1, 0, 1, 2)
        def_grid.setColumnStretch(0, 1)
        def_grid.setColumnStretch(1, 1)
        defaults_card.body_layout.addLayout(def_grid)

        # Sub-card segnaposto e anteprima live
        chips_card = QFrame()
        chips_card.setObjectName("settingsSubCard")
        chips_vbox = QVBoxLayout(chips_card)
        chips_vbox.setContentsMargins(12, 10, 12, 10)
        chips_vbox.setSpacing(6)

        chips_lbl = QLabel(self.tr("Segnaposto rapidi (clicca per inserire nel modello):"))
        chips_lbl.setObjectName("settingsFieldLabel")
        chips_vbox.addWidget(chips_lbl)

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
            row_h.setSpacing(5)
            for tok in row_tokens:
                btn = QPushButton(tok)
                btn.setObjectName("settingsChipBtn")
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setToolTip(placeholder_docs.get(tok, tok))
                btn.clicked.connect(lambda _checked=False, t=tok: self._insert_teya_template_placeholder(t))
                row_h.addWidget(btn)
            row_h.addStretch(1)
            chips_vbox.addLayout(row_h)

        self.teya_template_preview_lbl = QLabel()
        self.teya_template_preview_lbl.setWordWrap(True)
        chips_vbox.addWidget(self.teya_template_preview_lbl)

        teya_hint_lbl = QLabel(
            self.tr(
                "Suggerimento Teya: evita '/' o virgole (es. "
                "\"{room_code} dal {check_in_day} al {check_out_day} {check_out_month} {last_name}\" -> "
                "\"DLX dal 6 al 12 Dicembre Rossi\") e resta entro 60 caratteri."
            )
        )
        teya_hint_lbl.setWordWrap(True)
        teya_hint_lbl.setObjectName("settingsFieldHint")
        chips_vbox.addWidget(teya_hint_lbl)
        defaults_card.body_layout.addWidget(chips_card)
        self._update_teya_template_preview()

        self.teya_default_enabled_cb = QCheckBox(
            self.tr("Abilita link di pagamento di default sui nuovi preventivi")
        )
        defaults_card.body_layout.addWidget(self.teya_default_enabled_cb)
        layout.addWidget(defaults_card)

        # 3. Card collassabile: Header HTTP Playwright / API
        self.teya_headers_editor = BrowserHeadersEditorWidget("Teya Business")
        layout.addWidget(self.teya_headers_editor)
        layout.addStretch(1)

        install_settings_wheel_guard(page_shell)
        return page_shell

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
                "Payments service unreachable during settings load: %s",
                exc,
            )
            return

    def _set_gw_status_badge(self, text: str, tone: str = "info") -> None:
        """Aggiorna la pillola di stato nella barra superiore del Gateway (`_set_gw_status_badge`).

        Args:
            text (str): Messaggio di stato sintetico.
            tone (str): Tono semantico (`'info'`, `'success'`, `'danger'`, `'warning'`).
        """
        self.gw_status_lbl.setText(text)
        apply_status_pill_style(self.gw_status_lbl, tone, compact=True)
        self.gw_status_lbl.setVisible(bool(text))

    def save_payment_gateway_settings(self):
        """Salva in modo persistente pagamento gateway di pagamento impostazioni (`save_payment_gateway_settings`) di `SettingsGatewayMixin`.
        """
        custom_headers: Optional[dict[str, str]] = None
        if hasattr(self, "teya_headers_editor"):
            try:
                custom_headers = self.teya_headers_editor.validate_and_get_headers()
            except ConfigurationFormatError as exc:
                self._set_gw_status_badge(self.tr("Header HTTP non validi"), "danger")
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
            self._set_gw_status_badge(self.tr("Salvato"), "success")
            QMessageBox.information(
                self,
                self.tr("Impostazioni Salvate"),
                self.tr("Le credenziali e impostazioni del Gateway di Pagamento sono state salvate con successo."),
            )
        except Exception as e:
            self._set_gw_status_badge(self.tr("Errore salvataggio"), "danger")
            QMessageBox.critical(self, self.tr("Errore"), str(e))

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
                self._set_gw_status_badge(self.tr("Header HTTP non validi"), "danger")
                QMessageBox.warning(
                    self,
                    self.tr("Header HTTP Teya non validi"),
                    str(exc),
                )
                return
        self._last_teya_preview_headers = preview_headers

        self._set_gw_status_badge(self.tr("Verifica in corso..."), "info")
        self.test_teya_btn.setEnabled(False)

        use_unattended = True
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
            self._set_gw_status_badge(self.tr("Accesso verificato"), "success")
            QMessageBox.information(self, self.tr("Verifica Connessione Teya"), msg)
        else:
            self._set_gw_status_badge(self.tr("Verifica fallita"), "danger")
            low_msg = str(msg or "").lower()
            if any(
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
