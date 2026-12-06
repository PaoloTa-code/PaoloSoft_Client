"""Modulo `ui/settings/pms_mixin.py` dedicato a PMS TeamSystem mixin (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations
from core.exceptions import ConfigurationFormatError, SettingsPortNotRegisteredError

import logging
import sys
from types import SimpleNamespace
from typing import Any, Callable, Optional

from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import (
    QComboBox,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QTableWidgetItem,
    QWidget,
)

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache, extract_item_translations
from core.property_profile import DEFAULT_PROPERTY_PROFILE, get_property_profile
from microservices.clients import CoreApiClient
from microservices.clients.pms_client import PmsServiceClient
from services.contracts.payments import get_payment_gateway_display_name
from ui.shell.async_runner import BackgroundTask
from ui.shell.option_expiration_coordinator import format_options_check_feedback
from .pms_subpages import (
    build_pms_connection_page,
    build_pms_expiration_page,
    build_pms_notes_page,
    build_pms_notifications_page,
    build_pms_rooms_page,
    create_pms_footer_bar,
)
from .registry import PmsSettingsPort, SettingsPageRegistry

logger = logging.getLogger(__name__)

DEFAULT_TEAMSYSTEM_PMS_URL = DEFAULT_PROPERTY_PROFILE.default_pms_url

# Compatibility module hook patched in isolated PMS tests (defaults to None when using registry port).
PmsApplicationService: Any = None


def _normalize_pms_login_url(raw_url: str) -> str:
    """Normalizza e trasforma PMS TeamSystem autenticazione / login URL (`_normalize_pms_login_url`) (del pannello Impostazioni dell'interfaccia PyQt6).

    Args:
        raw_url (str): Indirizzo URL/URI per grezzo URL (`raw_url`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean = (raw_url or "").strip() or DEFAULT_TEAMSYSTEM_PMS_URL
    clean = clean.replace(
        "hostpitality-pms.teamsystem.cloud",
        "hospitality-pms.teamsystem.cloud",
    )
    if not clean.startswith(("http://", "https://")):
        clean = "https://" + clean
    return clean


class SettingsPmsMixin:
    """Mixin funzionale `SettingsPmsMixin` per la gestione di impostazioni PMS TeamSystem mixin (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _run_pms_verify_async (bool): Parametro relativo a esecuzione PMS TeamSystem verifica asincrono (`_run_pms_verify_async`).
    """

    _run_pms_verify_async: bool = True

    @staticmethod
    def _require_pms_port() -> PmsSettingsPort:
        """Esegue l'operazione di richiesta PMS TeamSystem porta (`_require_pms_port`) di `SettingsPmsMixin`.

        Returns:
            PmsSettingsPort: Istanza di `PmsSettingsPort` risultante dall'esecuzione.

        Raises:
            SettingsPortNotRegisteredError: Se si verifica una condizione di errore gestita da `SettingsPortNotRegisteredError`.
        """
        port = SettingsPageRegistry.get_pms_port()
        if port is None:
            raise SettingsPortNotRegisteredError("PmsSettingsPort is not registered in SettingsPageRegistry.")
        return port

    @classmethod
    def _create_pms_service(cls) -> Any:
        """Costruisce e restituisce PMS TeamSystem servizio (`_create_pms_service`) di `SettingsPmsMixin`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        override = getattr(sys.modules[__name__], "PmsApplicationService", None)
        if override is not None:
            return override()
        return cls._require_pms_port().pms_service_cls()

    def setup_pms_tab(self) -> QScrollArea:
        """Esegue l'operazione di configurazione PMS TeamSystem scheda UI (`setup_pms_tab`) di `SettingsPmsMixin`.

        Returns:
            QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
        """
        self._setup_pms_all_pages()
        return self.pms_conn_tab

    def _setup_pms_all_pages(self) -> None:
        """Esegue l'operazione di configurazione PMS TeamSystem tutti gli elementi pagine (`_setup_pms_all_pages`) di `SettingsPmsMixin`.
        """
        self._pms_verify_worker: Optional[BackgroundTask] = None
        self._pms_status_labels: list[QLabel] = []

        self.pms_conn_tab = self._setup_pms_connection_page()
        self.pms_notes_tab = self._setup_pms_notes_page()
        self.pms_rooms_tab = self._setup_pms_rooms_page()
        self.pms_expiration_tab = self._setup_pms_expiration_page()
        self.pms_notify_tab = self._setup_pms_notifications_page()
        self.pms_tab = self.pms_conn_tab

    def _create_pms_footer_bar(self, include_test_btn: bool = False) -> tuple[QWidget, QLabel]:
        """Costruisce e restituisce PMS TeamSystem barra inferiore barra (`_create_pms_footer_bar`) di `SettingsPmsMixin`.

        Args:
            include_test_btn (bool): Flag booleano di controllo per inclusione test pulsante (`include_test_btn`).

        Returns:
            tuple[QWidget, QLabel]: Collezione degli elementi estratti o elaborati.
        """
        return create_pms_footer_bar(
            self,
            include_test_btn=include_test_btn,
            on_save=self.save_pms_settings,
            on_test=self.test_pms_connection if include_test_btn else None,
        )

    def _update_pms_status(self, text: str, style: str) -> None:
        """Aggiorna e sincronizza PMS TeamSystem stato (`_update_pms_status`) di `SettingsPmsMixin`.

        Args:
            text (str): Stringa di testo da analizzare, formattare o visualizzare.
            style (str): Parametro relativo a stile grafico (`style`).
        """
        if hasattr(self, "_pms_status_labels"):
            for lbl in self._pms_status_labels:
                lbl.setText(text)
                lbl.setStyleSheet(style)
        elif hasattr(self, "pms_status_lbl"):
            self.pms_status_lbl.setText(text)
            self.pms_status_lbl.setStyleSheet(style)

    def _setup_pms_connection_page(self) -> QScrollArea:
        """Esegue l'operazione di configurazione PMS TeamSystem connessione pagina (`_setup_pms_connection_page`) di `SettingsPmsMixin`.

        Returns:
            QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
        """
        return build_pms_connection_page(self)

    def _setup_pms_notes_page(self) -> QScrollArea:
        """Esegue l'operazione di configurazione PMS TeamSystem note pagina (`_setup_pms_notes_page`) di `SettingsPmsMixin`.

        Returns:
            QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
        """
        return build_pms_notes_page(self, self._require_pms_port())

    def _setup_pms_rooms_page(self) -> QScrollArea:
        """Esegue l'operazione di configurazione PMS TeamSystem camere pagina (`_setup_pms_rooms_page`) di `SettingsPmsMixin`.

        Returns:
            QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
        """
        return build_pms_rooms_page(self)

    def _setup_pms_expiration_page(self) -> QScrollArea:
        """Esegue l'operazione di configurazione PMS TeamSystem scadenza pagina (`_setup_pms_expiration_page`) di `SettingsPmsMixin`.

        Returns:
            QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
        """
        return build_pms_expiration_page(self)

    def _setup_pms_notifications_page(self) -> QScrollArea:
        """Esegue l'operazione di configurazione PMS TeamSystem notifiche pagina (`_setup_pms_notifications_page`) di `SettingsPmsMixin`.

        Returns:
            QScrollArea: Istanza di `QScrollArea` risultante dall'esecuzione.
        """
        return build_pms_notifications_page(self)

    def _insert_placeholder_to_active_notify_edit(self, tag: str) -> None:
        """Esegue l'operazione di inserimento placeholder a attivo notifica campo di modifica (`_insert_placeholder_to_active_notify_edit`) di `SettingsPmsMixin`.

        Args:
            tag (str): Parametro relativo a etichetta (`tag`).
        """
        target = getattr(self, "_last_focused_notify_edit", None)
        if target is None and hasattr(self, "pms_notify_lang_tabs"):
            curr_idx = self.pms_notify_lang_tabs.currentIndex()
            lang = self.pms_notify_lang_tabs.tabText(curr_idx)
            bundle = self.pms_notify_inputs.get(lang, {})
            target = bundle.get("email_body")
        if isinstance(target, QLineEdit):
            target.insert(tag)
            target.setFocus()
        elif isinstance(target, QPlainTextEdit):
            cursor = target.textCursor()
            cursor.insertText(tag)
            target.setTextCursor(cursor)
            target.setFocus()

    def eventFilter(self, obj, event):
        """Filtra e intercetta gli eventi Qt sui widget registrati di `SettingsPmsMixin`.

        Args:
            obj: Parametro relativo a oggetto (`obj`).
            event: Evento PyQt6 ricevuto dal widget o dalla finestra.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        if event.type() == QEvent.Type.FocusIn:
            if obj in (
                getattr(self, "pms_note_template_edit", None),
                getattr(self, "pms_quote_note_template_edit", None),
            ):
                self._last_focused_pms_note_edit = obj
            elif hasattr(self, "pms_notify_inputs"):
                for bundle in self.pms_notify_inputs.values():
                    if obj in bundle.values():
                        self._last_focused_notify_edit = obj
                        break
        return super().eventFilter(obj, event) if hasattr(super(), "eventFilter") else False

    def _insert_placeholder_to_pms_note(self, tag: str) -> None:
        """Esegue l'operazione di inserimento placeholder a PMS TeamSystem nota (`_insert_placeholder_to_pms_note`) di `SettingsPmsMixin`.

        Args:
            tag (str): Parametro relativo a etichetta (`tag`).
        """
        target = getattr(self, "_last_focused_pms_note_edit", None) or self.pms_note_template_edit
        cursor = target.textCursor()
        cursor.insertText(tag)
        target.setTextCursor(cursor)
        target.setFocus()

    def _reset_pms_note_template(self) -> None:
        """Rimuove o azzera PMS TeamSystem nota modello (template) (`_reset_pms_note_template`) di `SettingsPmsMixin`.
        """
        preset = self._require_pms_port().preset_clean_2_lines
        self.pms_note_template_edit.setPlainText(preset)
        idx = self.pms_note_preset_combo.findData(preset)
        if idx >= 0:
            self.pms_note_preset_combo.setCurrentIndex(idx)

    def _reset_pms_quote_note_template(self) -> None:
        """Rimuove o azzera PMS TeamSystem preventivo nota modello (template) (`_reset_pms_quote_note_template`) di `SettingsPmsMixin`.
        """
        if hasattr(self, "pms_quote_note_template_edit"):
            self.pms_quote_note_template_edit.setPlainText(
                self._require_pms_port().preset_quote_clean
            )

    def _on_pms_preset_combo_changed(self, _index: int) -> None:
        """Gestisce l'evento o il callback relativo a PMS TeamSystem preset menu a tendina modificato (`_on_pms_preset_combo_changed`) di `SettingsPmsMixin`.

        Args:
            _index (int): Valore numerico o indice per indice (`_index`).
        """
        data = self.pms_note_preset_combo.currentData()
        if data and data != "custom":
            self.pms_note_template_edit.blockSignals(True)
            self.pms_note_template_edit.setPlainText(data)
            self.pms_note_template_edit.blockSignals(False)
            self._update_pms_note_preview()

    def _on_pms_note_template_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a PMS TeamSystem nota modello (template) modificato (`_on_pms_note_template_changed`) di `SettingsPmsMixin`.
        """
        current_text = self.pms_note_template_edit.toPlainText().strip()
        matched = False
        for i in range(self.pms_note_preset_combo.count()):
            if self.pms_note_preset_combo.itemData(i) == current_text:
                self.pms_note_preset_combo.blockSignals(True)
                self.pms_note_preset_combo.setCurrentIndex(i)
                self.pms_note_preset_combo.blockSignals(False)
                matched = True
                break
        if not matched:
            idx = self.pms_note_preset_combo.findData("custom")
            if idx >= 0:
                self.pms_note_preset_combo.blockSignals(True)
                self.pms_note_preset_combo.setCurrentIndex(idx)
                self.pms_note_preset_combo.blockSignals(False)
        self._update_pms_note_preview()

    def _update_pms_note_preview(self) -> None:
        """Aggiorna e sincronizza PMS TeamSystem nota anteprima (`_update_pms_note_preview`) di `SettingsPmsMixin`.
        """
        pms_port = self._require_pms_port()
        tpl = self.pms_note_template_edit.toPlainText()
        gw_name = getattr(self, "_pms_preview_gateway_name", "Teya")
        preview = pms_port.note_engine.render(
            tpl, pms_port.note_context_cls.sample_preview(gateway_name=gw_name)
        )
        self.pms_note_preview_edit.setPlainText(preview)

    def _update_pms_quote_note_preview(self) -> None:
        """Aggiorna e sincronizza PMS TeamSystem preventivo nota anteprima (`_update_pms_quote_note_preview`) di `SettingsPmsMixin`.
        """
        if not hasattr(self, "pms_quote_note_template_edit") or not hasattr(self, "pms_quote_note_preview_edit"):
            return
        pms_port = self._require_pms_port()
        tpl = self.pms_quote_note_template_edit.toPlainText().strip() or pms_port.preset_quote_clean
        gw_name = getattr(self, "_pms_preview_gateway_name", "Teya")
        preview = pms_port.note_engine.render(
            tpl, pms_port.note_context_cls.sample_quote_preview(gateway_name=gw_name)
        )
        self.pms_quote_note_preview_edit.setPlainText(preview)

    def load_pms_settings(self) -> None:
        """Carica e inizializza PMS TeamSystem impostazioni (`load_pms_settings`) di `SettingsPmsMixin`."""
        pms_port = self._require_pms_port()
        if is_http_thin_client():
            CatalogHttpCache.load_all(force_refresh=True)
            settings = CatalogHttpCache.get_system_settings()
            self._pms_preview_gateway_name = get_payment_gateway_display_name(
                getattr(settings, "payment_gateway_provider", None) or "teya"
            )
            self.pms_url_input.setText(getattr(settings, "pms_url", None) or DEFAULT_TEAMSYSTEM_PMS_URL)
            self.pms_username_input.setText(getattr(settings, "pms_username", None) or "")
            self.pms_password_input.clear()
            self.pms_password_input.setPlaceholderText(
                self.tr("•••••••• (password salvata sul Server; lascia vuoto per mantenerla)")
                if getattr(settings, "has_pms_password", False)
                else self.tr("Password account PMS")
            )
            raw_hl = getattr(settings, "pms_headless", None)
            self.pms_headless_cb.setChecked(True if raw_hl is None else bool(raw_hl))
            provider_val = getattr(settings, "pms_provider", None) or "teamsystem"
            idx = self.pms_provider_combo.findData(provider_val)
            if idx >= 0:
                self.pms_provider_combo.setCurrentIndex(idx)
            if hasattr(self, "pms_headers_editor"):
                self.pms_headers_editor.set_headers(getattr(settings, "pms_request_headers", None) or {})

            tpl = getattr(settings, "pms_reservation_note_template", None) or pms_port.preset_clean_2_lines
            self.pms_note_template_edit.setPlainText(tpl)
            self._on_pms_note_template_changed()

            if hasattr(self, "pms_quote_note_template_edit"):
                quote_tpl = getattr(settings, "pms_quote_note_template", None) or pms_port.preset_quote_clean
                self.pms_quote_note_template_edit.setPlainText(quote_tpl)
                self._update_pms_quote_note_preview()
            if hasattr(self, "pms_option_release_note_template_edit"):
                self.pms_option_release_note_template_edit.setText(
                    getattr(settings, "pms_option_release_note_template", None) or ""
                )

            self.pms_stay_note_template_edit.setText(getattr(settings, "pms_stay_note_template", None) or "")
            self.pms_cleaning_note_template_edit.setText(getattr(settings, "pms_cleaning_note_template", None) or "")
            self.pms_meal_note_template_edit.setText(getattr(settings, "pms_meal_note_template", None) or "")

            self._refresh_options_scheduler_hint_label()

            if hasattr(self, "pms_notify_on_expiration_cb"):
                notify_val = getattr(settings, "pms_option_notify_on_expiration", None)
                self.pms_notify_on_expiration_cb.setChecked(True if notify_val is None else bool(notify_val))

            if hasattr(self, "pms_notify_inputs"):
                default_tpls = pms_port.default_option_expired_templates
                for lang_code, inputs in self.pms_notify_inputs.items():
                    def_bundle = default_tpls.get(lang_code) or default_tpls.get("IT", {})
                    s_val = settings.get_raw_localized("option_expired_email_subject", lang_code) or def_bundle.get("email_subject", "")
                    b_val = settings.get_raw_localized("option_expired_email_body", lang_code) or def_bundle.get("email_body", "")
                    w_val = settings.get_raw_localized("option_expired_whatsapp_text", lang_code) or def_bundle.get("whatsapp_text", "")
                    inputs["email_subject"].setText(s_val)
                    inputs["email_body"].setPlainText(b_val)
                    inputs["whatsapp_text"].setPlainText(w_val)

            self._refresh_option_expirations_status_label()
            self._load_pms_room_mappings()
            return

        from core.db.engine import get_session
        from core.db.models import SystemSettings
        from services.teamsystem.credentials import resolve_pms_config

        session = get_session()
        try:
            settings = session.query(SystemSettings).first()
            cfg = resolve_pms_config(settings=settings, allow_file_fallback=True)
            pms_svc = self._create_pms_service()
            gw_resolver = getattr(pms_svc, "get_active_gateway_name", None)
            if callable(gw_resolver):
                self._pms_preview_gateway_name = gw_resolver(session=session)
            else:
                self._pms_preview_gateway_name = get_payment_gateway_display_name(
                    getattr(settings, "payment_gateway_provider", None) or "teya"
                )
            self.pms_url_input.setText(cfg.login_url)
            self.pms_username_input.setText(cfg.username)
            self.pms_password_input.setText(cfg.password)
            self.pms_headless_cb.setChecked(cfg.headless)
            idx = self.pms_provider_combo.findData(cfg.provider)
            if idx >= 0:
                self.pms_provider_combo.setCurrentIndex(idx)
            if hasattr(self, "pms_headers_editor"):
                self.pms_headers_editor.set_headers(cfg.request_headers_dict)

            tpl = cfg.reservation_note_template or pms_port.preset_clean_2_lines
            self.pms_note_template_edit.setPlainText(tpl)
            self._on_pms_note_template_changed()

            if hasattr(self, "pms_quote_note_template_edit"):
                quote_tpl = getattr(cfg, "quote_note_template", "") or pms_port.preset_quote_clean
                self.pms_quote_note_template_edit.setPlainText(quote_tpl)
                self._update_pms_quote_note_preview()
            if hasattr(self, "pms_option_release_note_template_edit"):
                self.pms_option_release_note_template_edit.setText(
                    getattr(settings, "pms_option_release_note_template", "") or ""
                )

            self.pms_stay_note_template_edit.setText(getattr(settings, "pms_stay_note_template", "") or "")
            self.pms_cleaning_note_template_edit.setText(getattr(settings, "pms_cleaning_note_template", "") or "")
            self.pms_meal_note_template_edit.setText(getattr(settings, "pms_meal_note_template", "") or "")

            self._refresh_options_scheduler_hint_label()

            if hasattr(self, "pms_notify_on_expiration_cb"):
                notify_val = getattr(settings, "pms_option_notify_on_expiration", None)
                self.pms_notify_on_expiration_cb.setChecked(True if notify_val is None else bool(notify_val))

            if hasattr(self, "pms_notify_inputs") and settings:
                default_tpls = pms_port.default_option_expired_templates
                for lang_code, inputs in self.pms_notify_inputs.items():
                    def_bundle = default_tpls.get(lang_code) or default_tpls.get("IT", {})
                    s_val = settings.get_raw_localized("option_expired_email_subject", lang_code) or def_bundle.get("email_subject", "")
                    b_val = settings.get_raw_localized("option_expired_email_body", lang_code) or def_bundle.get("email_body", "")
                    w_val = settings.get_raw_localized("option_expired_whatsapp_text", lang_code) or def_bundle.get("whatsapp_text", "")
                    inputs["email_subject"].setText(s_val)
                    inputs["email_body"].setPlainText(b_val)
                    inputs["whatsapp_text"].setPlainText(w_val)

            self._refresh_option_expirations_status_label()
        finally:
            session.close()
        self._load_pms_room_mappings()

    def _refresh_option_expirations_status_label(self) -> None:
        """Aggiorna e sincronizza opzione scadenze stato etichetta (`_refresh_option_expirations_status_label`) di `SettingsPmsMixin`.
        """
        if not hasattr(self, "pms_option_expirations_status_lbl"):
            return
        if is_http_thin_client():
            self.pms_option_expirations_status_lbl.setText(
                self.tr("Monitoraggio opzioni scadute attivo sul Server centrale.")
            )
            return
        try:
            store = self._require_pms_port().option_expiration_store
            active_opts = store.get_active_options()
            expired_opts = store.get_expired_options()
            self.pms_option_expirations_status_lbl.setText(
                self.tr("Opzioni attive tracciate: {active} (scadute da rilasciare: {expired})").format(
                    active=len(active_opts),
                    expired=len(expired_opts),
                )
            )
        except Exception as exc:
            logger.debug("Ignoring option expiration status count error: %s", exc)
            self.pms_option_expirations_status_lbl.setText("")

    def _open_options_scheduler_settings(self) -> None:
        """Avvia, configura o prepara opzioni scheduler impostazioni (`_open_options_scheduler_settings`) di `SettingsPmsMixin`.
        """
        if hasattr(self, "open_section"):
            self.open_section("scheduler")
            return
        main_win = self.window()
        if hasattr(main_win, "open_settings_section"):
            main_win.open_settings_section("scheduler")

    def _refresh_options_scheduler_hint_label(self) -> None:
        """Aggiorna e sincronizza opzioni scheduler suggerimento etichetta (`_refresh_options_scheduler_hint_label`) di `SettingsPmsMixin`.
        """
        if not hasattr(self, "pms_option_scheduler_status_lbl"):
            return
        status_note = ""
        try:
            if is_http_thin_client():
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    tasks = sdk.core.list_scheduler_tasks().get("tasks") or []
                finally:
                    sdk.close()
                for sp in tasks:
                    if sp.get("task_id") == "options_expiration" or sp.get("job_key") == "options.check_expired":
                        if sp.get("enabled"):
                            mins = max(1, int(sp.get("interval_minutes") or 10))
                            status_note = self.tr("Stato attuale: attivo ogni {mins} min.").format(mins=mins)
                        else:
                            status_note = self.tr("Stato attuale: disattivato nella pianificazione.")
                        break
            else:
                from services.scheduler.presets import load_saved_task_specs

                for spec in load_saved_task_specs():
                    if spec.task_id == "options_expiration" or spec.job_key == "options.check_expired":
                        if spec.enabled:
                            mins = max(1, int(spec.interval_minutes or 10))
                            status_note = self.tr("Stato attuale: attivo ogni {mins} min.").format(mins=mins)
                        else:
                            status_note = self.tr("Stato attuale: disattivato nella pianificazione.")
                        break
        except Exception as exc:
            logger.debug("Ignoring scheduler hint refresh error: %s", exc)
            status_note = ""
        base_msg = self.tr(
            "Il controllo periodico delle opzioni scadute è gestito centralmente dal microservizio core-api "
            "(con lock distribuito su Firebird e cronologia esecuzioni)."
        )
        self.pms_option_scheduler_status_lbl.setText(f"{base_msg} {status_note}".strip())

    def check_pms_option_expirations_now(self) -> None:
        """Verifica e valida PMS TeamSystem opzione scadenze immediatamente (`check_pms_option_expirations_now`) di `SettingsPmsMixin`.
        """
        main_win = self.window()
        if hasattr(main_win, "check_expired_pms_options"):
            main_win.check_expired_pms_options(silent=False)
            self._refresh_option_expirations_status_label()
            self._load_pms_room_mappings()
            return

        notify_enabled = (
            self.pms_notify_on_expiration_cb.isChecked()
            if hasattr(self, "pms_notify_on_expiration_cb")
            else True
        )

        def _run_check() -> dict:
            """Esegue la procedura di verifica (`_run_check`) di `SettingsPmsMixin`.

            Returns:
                dict: Dizionario strutturato con i dati risultanti dall'operazione.
            """
            try:
                return CoreApiClient().run_options_check_expired(
                    notify=notify_enabled,
                    trigger_source="manual_ui",
                )
            except Exception as exc:
                return {
                    "ok": False,
                    "status": "ERROR",
                    "summary": f"Errore durante il controllo scadenza opzioni:\n{exc}",
                    "error_message": str(exc),
                }

        def _on_done(res: dict) -> None:
            """Gestisce l'evento o il callback relativo a done (`_on_done`) di `SettingsPmsMixin`.

            Args:
                res (dict): Oggetto risultato restituito dall'operazione precedente.
            """
            self._pms_opt_check_worker = None
            btn = getattr(self, "pms_check_expirations_now_btn", None) or getattr(
                self, "pms_check_expired_options_btn", None
            )
            if btn is not None:
                btn.setEnabled(True)
            self._refresh_option_expirations_status_label()
            is_warning, message = format_options_check_feedback(
                res,
                default_title_msg=self.tr("Controllo scadenze completato."),
            )
            title = self.tr("Controllo Scadenza Opzioni PMS")
            if is_warning:
                QMessageBox.warning(self, title, message)
            else:
                QMessageBox.information(self, title, message)

        if not getattr(self, "_run_pms_verify_async", True):
            _on_done(_run_check())
            return

        btn = getattr(self, "pms_check_expirations_now_btn", None) or getattr(
            self, "pms_check_expired_options_btn", None
        )
        if btn is not None:
            btn.setEnabled(False)
        worker = BackgroundTask(
            _run_check,
            error_fallback=lambda exc: {"ok": False, "status": "ERROR", "summary": str(exc), "error_message": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(_on_done)
        self._pms_opt_check_worker = worker
        worker.start()

    def save_pms_settings(self) -> None:
        """Salva in modo persistente PMS TeamSystem impostazioni (`save_pms_settings`) di `SettingsPmsMixin`.
        """
        raw_url = _normalize_pms_login_url(self.pms_url_input.text())
        custom_headers: Optional[dict[str, str]] = None
        if hasattr(self, "pms_headers_editor"):
            try:
                custom_headers = self.pms_headers_editor.validate_and_get_headers()
            except ConfigurationFormatError as exc:
                self._update_pms_status(
                    self.tr("❌ Header HTTP non validi: {error}").format(error=str(exc)),
                    "color: #dc2626; font-weight: bold; font-size: 11px;",
                )
                QMessageBox.warning(
                    self,
                    self.tr("Header HTTP TeamSystem non validi"),
                    str(exc),
                )
                return

        if is_http_thin_client():
            try:
                settings = CatalogHttpCache.get_system_settings()
                payload: dict[str, Any] = {
                    "pms_provider": self.pms_provider_combo.currentData() or "teamsystem",
                    "pms_url": raw_url,
                    "pms_username": self.pms_username_input.text().strip(),
                    "pms_headless": self.pms_headless_cb.isChecked(),
                    "pms_reservation_note_template": self.pms_note_template_edit.toPlainText().strip(),
                    "pms_stay_note_template": self.pms_stay_note_template_edit.text().strip(),
                    "pms_cleaning_note_template": self.pms_cleaning_note_template_edit.text().strip(),
                    "pms_meal_note_template": self.pms_meal_note_template_edit.text().strip(),
                }
                if custom_headers is not None:
                    payload["pms_request_headers"] = custom_headers
                raw_pwd = self.pms_password_input.text()
                if raw_pwd:
                    payload["pms_password"] = raw_pwd
                if hasattr(self, "pms_quote_note_template_edit"):
                    payload["pms_quote_note_template"] = self.pms_quote_note_template_edit.toPlainText().strip()
                if hasattr(self, "pms_option_release_note_template_edit"):
                    payload["pms_option_release_note_template"] = (
                        self.pms_option_release_note_template_edit.text().strip()
                    )
                if hasattr(self, "pms_notify_on_expiration_cb"):
                    payload["pms_option_notify_on_expiration"] = self.pms_notify_on_expiration_cb.isChecked()
                if hasattr(self, "pms_notify_inputs"):
                    for lang_code, inputs in self.pms_notify_inputs.items():
                        settings.set_localized("option_expired_email_subject", lang_code, inputs["email_subject"].text().strip())
                        settings.set_localized("option_expired_email_body", lang_code, inputs["email_body"].toPlainText().strip())
                        settings.set_localized("option_expired_whatsapp_text", lang_code, inputs["whatsapp_text"].toPlainText().strip())
                    payload["translations"] = extract_item_translations(settings)

                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sdk.core.update_system_settings(payload)
                finally:
                    sdk.close()
                self._save_pms_room_mappings()
                CatalogHttpCache.invalidate()

                if hasattr(self, "run_save_hooks"):
                    self.run_save_hooks("pms")
                else:
                    if hasattr(self, "save_breakfast_settings"):
                        self.save_breakfast_settings(silent=True)
                    if hasattr(self, "save_housekeeping_settings"):
                        self.save_housekeeping_settings(silent=True)

                self._refresh_options_scheduler_hint_label()
                self._refresh_option_expirations_status_label()
                self.pms_url_input.setText(raw_url)
                self._update_pms_status(
                    self.tr("✅ Impostazioni PMS salvate con successo!"),
                    "color: #16a34a; font-weight: bold; font-size: 11px;",
                )
                QMessageBox.information(
                    self,
                    self.tr("Impostazioni Salvate"),
                    self.tr("Le credenziali e impostazioni del PMS TeamSystem sono state salvate con successo."),
                )
            except Exception as exc:
                self._update_pms_status(
                    self.tr("❌ Errore durante il salvataggio: {error}").format(error=str(exc)),
                    "color: #dc2626; font-weight: bold; font-size: 11px;",
                )
            return

        from core.db.engine import get_session
        from core.db.models import SystemSettings

        session = get_session()
        try:
            settings = session.query(SystemSettings).first()
            if not settings:
                settings = SystemSettings()
                session.add(settings)

            settings.pms_provider = self.pms_provider_combo.currentData() or "teamsystem"
            settings.pms_url = raw_url
            settings.pms_username = self.pms_username_input.text().strip()
            settings.pms_password = self.pms_password_input.text()
            settings.pms_headless = self.pms_headless_cb.isChecked()
            settings.pms_reservation_note_template = self.pms_note_template_edit.toPlainText().strip()
            if hasattr(self, "pms_quote_note_template_edit"):
                settings.pms_quote_note_template = self.pms_quote_note_template_edit.toPlainText().strip()
            if hasattr(self, "pms_option_release_note_template_edit"):
                settings.pms_option_release_note_template = (
                    self.pms_option_release_note_template_edit.text().strip()
                )
            settings.pms_stay_note_template = self.pms_stay_note_template_edit.text().strip()
            settings.pms_cleaning_note_template = self.pms_cleaning_note_template_edit.text().strip()
            settings.pms_meal_note_template = self.pms_meal_note_template_edit.text().strip()

            if hasattr(self, "pms_notify_on_expiration_cb"):
                settings.pms_option_notify_on_expiration = self.pms_notify_on_expiration_cb.isChecked()

            if hasattr(self, "pms_notify_inputs"):
                for lang_code, inputs in self.pms_notify_inputs.items():
                    settings.set_localized("option_expired_email_subject", lang_code, inputs["email_subject"].text().strip())
                    settings.set_localized("option_expired_email_body", lang_code, inputs["email_body"].toPlainText().strip())
                    settings.set_localized("option_expired_whatsapp_text", lang_code, inputs["whatsapp_text"].toPlainText().strip())

            session.commit()
            self._save_pms_room_mappings()
            if custom_headers is not None:
                from services.browser_headers_store import set_provider_request_headers

                set_provider_request_headers("teamsystem", custom_headers)
            if hasattr(self, "run_save_hooks"):
                self.run_save_hooks("pms")
            else:
                if hasattr(self, "save_breakfast_settings"):
                    self.save_breakfast_settings(silent=True)
                if hasattr(self, "save_housekeeping_settings"):
                    self.save_housekeeping_settings(silent=True)

            self._refresh_options_scheduler_hint_label()
            self._refresh_option_expirations_status_label()
            self.pms_url_input.setText(raw_url)
            self._update_pms_status(
                self.tr("✅ Impostazioni PMS salvate con successo!"),
                "color: #16a34a; font-weight: bold; font-size: 11px;",
            )
            QMessageBox.information(
                self,
                self.tr("Impostazioni Salvate"),
                self.tr("Le credenziali e impostazioni del PMS TeamSystem sono state salvate con successo."),
            )
        except Exception as exc:
            session.rollback()
            self._update_pms_status(
                self.tr("❌ Errore durante il salvataggio: {error}").format(error=str(exc)),
                "color: #dc2626; font-weight: bold; font-size: 11px;",
            )
        finally:
            session.close()

    def _start_pms_verify_task(
        self,
        sync_fn: Callable[[], tuple[bool, str]],
        async_fn: Callable[[Any], tuple[bool, str]],
    ) -> None:
        """Avvia, configura o prepara PMS TeamSystem verifica task asincrono / schedulato (`_start_pms_verify_task`) di `SettingsPmsMixin`.

        Args:
            sync_fn (Callable[[], tuple[bool, str]]): Funzione callable o callback per sincronizzazione funzione (`sync_fn`).
            async_fn (Callable[[Any], tuple[bool, str]]): Funzione callable o callback per asincrono funzione (`async_fn`).
        """
        if not self._run_pms_verify_async:
            ok, msg = sync_fn()
            self._on_pms_verify_finished(ok, msg)
            return

        worker = BackgroundTask(
            lambda progress_cb=None: async_fn(progress_cb),
            pass_progress_cb=True,
            error_fallback=lambda exc: (False, str(exc)),
            parent=self,
        )
        worker.step_progress.connect(
            lambda _step, _tot, msg: self._update_pms_status(
                f"⏳ {msg}", "color: #0284c7; font-weight: bold; font-size: 11px;"
            )
        )
        worker.result_ready.connect(lambda res: self._on_pms_verify_finished(*res))
        worker.finished.connect(worker.deleteLater)
        self._pms_verify_worker = worker
        worker.start()

    def test_pms_connection(self) -> None:
        """Esegue l'operazione di test PMS TeamSystem connessione (`test_pms_connection`) di `SettingsPmsMixin`.
        """
        if self._pms_verify_worker is not None and self._pms_verify_worker.isRunning():
            return

        url = _normalize_pms_login_url(self.pms_url_input.text())
        user = self.pms_username_input.text().strip()
        pwd = self.pms_password_input.text()
        use_http = is_http_thin_client() or getattr(sys.modules[__name__], "PmsApplicationService", None) is None
        if not user or (not pwd and not use_http):
            QMessageBox.warning(
                self,
                self.tr("Credenziali Mancanti"),
                self.tr("Inserisci Email e Password TeamSystem ID prima di verificare l'accesso al PMS."),
            )
            return

        preview_headers: Optional[dict[str, str]] = None
        if hasattr(self, "pms_headers_editor"):
            try:
                preview_headers = self.pms_headers_editor.validate_and_get_headers()
            except ConfigurationFormatError as exc:
                self._update_pms_status(
                    self.tr("❌ Header HTTP non validi: {error}").format(error=str(exc)),
                    "color: #dc2626; font-weight: bold; font-size: 11px;",
                )
                QMessageBox.warning(
                    self,
                    self.tr("Header HTTP TeamSystem non validi"),
                    str(exc),
                )
                return

        cfg = SimpleNamespace(
            provider=self.pms_provider_combo.currentData() or "teamsystem",
            login_url=url,
            username=user,
            password=pwd,
            headless=self.pms_headless_cb.isChecked(),
            request_headers=tuple((preview_headers or {}).items()),
            request_headers_dict=dict(preview_headers or {}),
        )

        self._update_pms_status(
            self.tr("⏳ Verifica accesso a TeamSystem PMS in corso..."),
            "color: #0284c7; font-weight: bold; font-size: 11px;",
        )
        self.test_pms_btn.setEnabled(False)

        if use_http:
            pms_client = PmsServiceClient()
            self._start_pms_verify_task(
                lambda: pms_client.verify_session(
                    headless=cfg.headless,
                    config=cfg,
                    request_headers=preview_headers,
                ),
                lambda progress_cb: pms_client.verify_session(
                    headless=cfg.headless,
                    config=cfg,
                    request_headers=preview_headers,
                    progress_cb=progress_cb,
                ),
            )
            return

        svc = self._create_pms_service()
        self._start_pms_verify_task(
            lambda: svc.factory.get_client(config=cfg).verify_credentials(),
            lambda progress_cb: svc.get_client(config=cfg).verify_credentials(progress_cb=progress_cb),
        )

    def _on_pms_verify_finished(self, ok: bool, msg: str) -> None:
        """Gestisce l'evento o il callback relativo a PMS TeamSystem verifica completato (`_on_pms_verify_finished`) di `SettingsPmsMixin`.

        Args:
            ok (bool): Parametro relativo a esito positivo (`ok`).
            msg (str): Messaggio descrittivo o payload da inviare/registrare.
        """
        self._pms_verify_worker = None
        if hasattr(self, "test_pms_btn"):
            self.test_pms_btn.setEnabled(True)
        if ok:
            self._update_pms_status(f"✅ {msg}", "color: #16a34a; font-weight: bold; font-size: 11px;")
            QMessageBox.information(self, self.tr("Verifica Accesso PMS"), msg)
        else:
            self._update_pms_status(
                self.tr("❌ Verifica accesso fallita"),
                "color: #dc2626; font-weight: bold; font-size: 11px;",
            )
            QMessageBox.warning(self, self.tr("Verifica Accesso PMS"), msg)

    @staticmethod
    def _default_pms_room_type_options() -> list[tuple[str, str]]:
        """Restituisce l'elenco di default delle coppie `(codice_pms, etichetta)` dal profilo struttura (`_default_pms_room_type_options`).

        Returns:
            list[tuple[str, str]]: Coppie `(code, label)` disponibili offline.
        """
        profile = get_property_profile()
        label_map = dict(getattr(profile, "pms_room_code_labels", ()) or ())
        ordered: list[tuple[str, str]] = []
        seen: set[str] = set()
        for code in (
            list(label_map.keys())
            + list(getattr(profile, "pms_unambiguous_token_codes", ()) or ())
            + list(getattr(profile, "pms_exact_token_codes", ()) or ())
        ):
            c_up = str(code or "").strip().upper()
            if c_up and c_up not in seen:
                seen.add(c_up)
                ordered.append((c_up, label_map.get(c_up, c_up)))
        return ordered

    @staticmethod
    def _extract_pms_mapping_code(combo: QComboBox) -> str:
        """Estrae il codice PMS normalizzato dal combobox di mappatura camera (`_extract_pms_mapping_code`).

        Args:
            combo (QComboBox): Selettore tipologia PMS della riga tabella.

        Returns:
            str: Codice PMS maiuscolo (es. `'STD_MAT'`) oppure stringa vuota per modalità automatica.
        """
        cur_txt = (combo.currentText() or "").strip()
        idx_match = combo.findText(cur_txt)
        if idx_match >= 0:
            return str(combo.itemData(idx_match) or "").strip().upper()
        if not cur_txt or cur_txt.lower().startswith("automatico"):
            return ""
        return cur_txt.split("—", 1)[0].split(" ", 1)[0].strip().upper()

    def _populate_pms_room_mapping_combo(
        self,
        combo: QComboBox,
        options: list[tuple[str, str]],
        selected_code: str,
    ) -> None:
        """Popola un combobox di mappatura camera preservando il codice selezionato (`_populate_pms_room_mapping_combo`).

        Args:
            combo (QComboBox): Selettore tipologia PMS da aggiornare.
            options (list[tuple[str, str]]): Coppie `(code, label)` disponibili.
            selected_code (str): Codice PMS attualmente configurato sulla tipologia PaoloSoft.
        """
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(self.tr("Automatico (riconoscimento per nome)"), "")
        seen_codes: set[str] = set()
        for code, label in options:
            c_up = str(code or "").strip().upper()
            if not c_up or c_up in seen_codes:
                continue
            seen_codes.add(c_up)
            lbl_txt = f"{c_up} — {label}" if (label and label.upper() != c_up) else c_up
            combo.addItem(lbl_txt, c_up)
        clean_sel = str(selected_code or "").strip().upper()
        if clean_sel:
            idx = combo.findData(clean_sel)
            if idx < 0:
                combo.addItem(clean_sel, clean_sel)
                idx = combo.findData(clean_sel)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        else:
            combo.setCurrentIndex(0)
        combo.blockSignals(False)

    def _load_pms_room_mappings(
        self,
        *,
        live_options: Optional[list[tuple[str, str]]] = None,
    ) -> None:
        """Carica le tipologie camera PaoloSoft nella tabella di mappatura verso TeamSystem PMS (`_load_pms_room_mappings`).

        Args:
            live_options (Optional[list[tuple[str, str]]]): Eventuale elenco live `(code, name)` scaricato dal PMS.
        """
        table = getattr(self, "pms_room_mapping_table", None)
        if table is None:
            return

        if live_options is not None:
            self._pms_room_type_options = list(live_options)
        options = getattr(self, "_pms_room_type_options", None) or self._default_pms_room_type_options()

        # Preserva eventuali modifiche non ancora salvate se stiamo solo aggiornando le opzioni live
        unsaved_choices: dict[int, str] = {}
        if live_options is not None and hasattr(self, "_pms_room_mapping_combos"):
            for rt_id, cb in self._pms_room_mapping_combos.items():
                unsaved_choices[rt_id] = self._extract_pms_mapping_code(cb)

        rows: list[tuple[int, str, str, str]] = []
        try:
            if is_http_thin_client():
                items = CatalogHttpCache.get_items("room_types")
                items = sorted(items, key=lambda x: ((getattr(x, "sort_order", 0) or 0), int(x.id or 0)))
                for rt in items:
                    if getattr(rt, "id", None) is None:
                        continue
                    rows.append(
                        (
                            int(rt.id),
                            rt.get_localized("name", "IT"),
                            rt.get_raw_localized("name", "EN") if hasattr(rt, "get_raw_localized") else "",
                            str(getattr(rt, "pms_room_code", "") or "").strip().upper(),
                        )
                    )
            else:
                from core.db.engine import get_session
                from features.quotes.persistence.models import RoomType

                session = get_session()
                try:
                    items = session.query(RoomType).order_by(RoomType.sort_order.asc(), RoomType.id.asc()).all()
                    for rt in items:
                        rows.append(
                            (
                                int(rt.id),
                                rt.get_localized("name", "IT"),
                                rt.get_raw_localized("name", "EN"),
                                str(getattr(rt, "pms_room_code", "") or "").strip().upper(),
                            )
                        )
                finally:
                    session.close()
        except Exception as exc:
            logger.debug("Ignoring room type mapping load error: %s", exc)
            return

        self._pms_room_mapping_combos: dict[int, QComboBox] = {}
        self._pms_room_mapping_initial: dict[int, str] = {}
        table.setRowCount(len(rows))
        for row_idx, (rt_id, name_it, name_en, pms_code) in enumerate(rows):
            table.setRowHeight(row_idx, 34)
            table.setItem(row_idx, 0, QTableWidgetItem(name_it))
            table.setItem(row_idx, 1, QTableWidgetItem(name_en))
            combo = QComboBox()
            combo.setEditable(True)
            combo.setMinimumHeight(28)
            effective_code = unsaved_choices.get(rt_id, pms_code)
            self._populate_pms_room_mapping_combo(combo, options, effective_code)
            table.setCellWidget(row_idx, 2, combo)
            self._pms_room_mapping_combos[rt_id] = combo
            self._pms_room_mapping_initial[rt_id] = pms_code

    def _save_pms_room_mappings(self) -> None:
        """Persiste su DB o Server le mappature `RoomType.pms_room_code` modificate nella pagina PMS (`_save_pms_room_mappings`)."""
        combos: dict[int, QComboBox] = getattr(self, "_pms_room_mapping_combos", {}) or {}
        initial: dict[int, str] = getattr(self, "_pms_room_mapping_initial", {}) or {}
        if not combos:
            return

        changed: dict[int, str] = {}
        for rt_id, combo in combos.items():
            new_code = self._extract_pms_mapping_code(combo)
            if new_code != initial.get(rt_id, ""):
                changed[rt_id] = new_code
        if not changed:
            return

        if is_http_thin_client():
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                for rt_id, new_code in changed.items():
                    sdk.core.update_catalog_item("room_types", rt_id, {"pms_room_code": new_code})
            finally:
                sdk.close()
        else:
            from core.db.engine import get_session
            from features.quotes.persistence.models import RoomType

            session = get_session()
            try:
                for rt_id, new_code in changed.items():
                    rt_obj = session.get(RoomType, rt_id)
                    if rt_obj is not None:
                        rt_obj.pms_room_code = new_code
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

        for rt_id, new_code in changed.items():
            initial[rt_id] = new_code
        rooms_tab = getattr(self, "rooms_tab", None)
        if rooms_tab is not None and hasattr(rooms_tab, "load_data"):
            try:
                rooms_tab.load_data()
            except Exception:
                pass

    def load_live_pms_resource_types(self) -> None:
        """Scarica dal vivo (Layer 1 GraphQL) le tipologie camera esistenti su TeamSystem PMS (`load_live_pms_resource_types`)."""
        btn = getattr(self, "pms_load_room_types_btn", None)
        lbl = getattr(self, "pms_room_mapping_status_lbl", None)
        if btn is not None:
            btn.setEnabled(False)
        if lbl is not None:
            lbl.setText(self.tr("⏳ Caricamento tipologie camera da TeamSystem PMS via Layer 1 API..."))
            lbl.setStyleSheet("font-weight: bold; font-size: 11px; color: #0284c7;")

        def _fetch_types() -> dict[str, Any]:
            """Interroga il microservizio PMS o il client locale Layer 1 per l'elenco tipologie (`_fetch_types`).

            Returns:
                dict[str, Any]: Dizionario `{ok, source, items, warning}`.
            """
            try:
                if is_http_thin_client():
                    return PmsServiceClient().fetch_resource_types(live=True, unattended=True)
                from core.db.engine import get_session

                svc = self._create_pms_service()
                session = get_session()
                try:
                    client = svc.get_client(session=session, headless_override=True)
                finally:
                    session.close()
                if hasattr(client, "fetch_pms_resource_types"):
                    items = client.fetch_pms_resource_types(unattended=True)
                    if items:
                        return {"ok": True, "source": "live", "items": items, "warning": None}
                return {
                    "ok": True,
                    "source": "fallback",
                    "items": [{"code": c, "name": n} for c, n in self._default_pms_room_type_options()],
                    "warning": "Nessuna tipologia ricevuta dal PMS; usato l'elenco locale.",
                }
            except Exception as exc:
                return {
                    "ok": False,
                    "source": "fallback",
                    "items": [{"code": c, "name": n} for c, n in self._default_pms_room_type_options()],
                    "warning": str(exc),
                }

        def _on_loaded(res: dict[str, Any]) -> None:
            """Aggiorna la tabella mappature con le tipologie PMS scaricate (`_on_loaded`).

            Args:
                res (dict[str, Any]): Risposta `{ok, source, items, warning}`.
            """
            self._pms_rt_worker = None
            if btn is not None:
                btn.setEnabled(True)
            items = res.get("items") or []
            live_opts = [
                (str(it.get("code") or "").strip().upper(), str(it.get("name") or it.get("description") or "").strip())
                for it in items
                if isinstance(it, dict) and str(it.get("code") or "").strip()
            ]
            if live_opts:
                self._load_pms_room_mappings(live_options=live_opts)
            source = str(res.get("source") or "fallback")
            warn = res.get("warning")
            if lbl is not None:
                if source == "live" and live_opts:
                    lbl.setText(
                        self.tr("✅ Caricate {n} tipologie reali dal PMS TeamSystem (Layer 1).").format(n=len(live_opts))
                    )
                    lbl.setStyleSheet("font-weight: bold; font-size: 11px; color: #16a34a;")
                else:
                    lbl.setText(
                        self.tr("⚠️ Caricato elenco predefinito ({n} tipologie): {warn}").format(
                            n=len(live_opts),
                            warn=warn or self.tr("PMS non raggiungibile"),
                        )
                    )
                    lbl.setStyleSheet("font-weight: normal; font-size: 11px; color: #b45309;")

        if not getattr(self, "_run_pms_verify_async", True):
            _on_loaded(_fetch_types())
            return

        worker = BackgroundTask(
            _fetch_types,
            error_fallback=lambda exc: {
                "ok": False,
                "source": "fallback",
                "items": [{"code": c, "name": n} for c, n in self._default_pms_room_type_options()],
                "warning": str(exc),
            },
            parent=self,
        )
        worker.result_ready.connect(_on_loaded)
        worker.finished.connect(worker.deleteLater)
        self._pms_rt_worker = worker
        worker.start()
