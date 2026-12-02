"""Test PyQt6 Thin Client per l'editor header HTTP (`BrowserHeadersEditorWidget`), Impostazioni PMS/Teya e `TeyaAuthDialog`."""
from __future__ import annotations

from typing import Any

from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget
import pytest

from core.exceptions import ConfigurationFormatError
from ui.payments.teya_auth_dialog import (
    TeyaAuthDialog,
    _is_teya_host,
    apply_headers_to_webengine_profile,
)
from ui.settings.gateway_mixin import SettingsGatewayMixin
from ui.settings.headers_editor import BrowserHeadersEditorWidget
from ui.settings.pms_mixin import SettingsPmsMixin


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    """Inizializza un'istanza `QApplication` condivisa per i test PyQt6 (`qapp`).

    Returns:
        QApplication: Applicazione Qt attiva.
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_browser_headers_editor_widget_crud_presets_and_validation(qapp: QApplication) -> None:
    """Verifica inserimento, aggiornamento preset, rimozione, reset e validazione live su `BrowserHeadersEditorWidget`."""
    widget = BrowserHeadersEditorWidget("TeamSystem PMS")
    assert widget.validate_and_get_headers() == {}

    widget.set_headers({"User-Agent": "CustomUA/1.0", "X-Hotel": "TreFontane"})
    assert widget.validate_and_get_headers() == {
        "User-Agent": "CustomUA/1.0",
        "X-Hotel": "TreFontane",
    }
    assert "impronta sessione" in widget.validation_lbl.text().lower()

    # Aggiornamento case-insensitive senza duplicare la riga
    widget.add_or_update_header("user-agent", "CustomUA/2.0")
    assert widget.headers_table.rowCount() == 2
    assert widget.validate_and_get_headers()["user-agent"] == "CustomUA/2.0"

    # Header vietato -> errore validazione
    widget.add_or_update_header("Cookie", "sid=123")
    with pytest.raises(ConfigurationFormatError):
        widget.validate_and_get_headers()
    assert widget.validation_lbl.text().startswith("❌")

    # Rimozione riga selezionata e reset completo
    widget.headers_table.selectRow(2)
    widget.remove_selected_rows()
    assert "Cookie" not in widget.validate_and_get_headers()

    widget.clear_headers()
    assert widget.headers_table.rowCount() == 0
    assert widget.validate_and_get_headers() == {}


def test_gateway_settings_mixin_loads_saves_and_previews_headers(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica che `SettingsGatewayMixin` carichi, salvi e inoltri in anteprima gli header HTTP di Teya."""

    class _DummyGatewayTab(QWidget, SettingsGatewayMixin):
        """Widget contenitore minimo per testare `SettingsGatewayMixin` (`_DummyGatewayTab`)."""

        _run_verify_async = False

    calls: dict[str, Any] = {}

    class _FakePaymentsClient:
        """Client HTTP pagamenti mock (`_FakePaymentsClient`)."""

        def get_config(self) -> dict[str, Any]:
            """Restituisce configurazione Teya con header personalizzati (`get_config`).

            Returns:
                dict[str, Any]: Configurazione fittizia.
            """
            return {
                "payment_gateway_provider": "teya",
                "supported_providers": [{"provider_id": "teya", "display_name": "Teya Business"}],
                "teya_url": "https://business.teya.com",
                "teya_username": "teya@hotel.it",
                "has_teya_password": True,
                "teya_default_description_template": "Soggiorno {guest_name}",
                "payment_link_default_target": "total",
                "payment_link_enabled_by_default": False,
                "teya_request_headers": {"User-Agent": "TeyaLoaded/1.0", "X-Desk": "A"},
            }

        def save_config(self, **kwargs: Any) -> dict[str, Any]:
            """Registra i parametri di salvataggio ricevuti (`save_config`).

            Args:
                **kwargs (Any): Campi salvati.

            Returns:
                dict[str, Any]: Conferma fittizia.
            """
            calls["saved"] = dict(kwargs)
            return {"ok": True}

        def verify_session(self, **kwargs: Any) -> tuple[bool, str]:
            """Registra i parametri di verifica sessione ricevuti (`verify_session`).

            Args:
                **kwargs (Any): Campi verifica.

            Returns:
                tuple[bool, str]: Esito positivo simulato.
            """
            calls["verified"] = dict(kwargs)
            return True, "OK Teya"

    import ui.settings.gateway_mixin as gw_mod

    monkeypatch.setattr(gw_mod, "PaymentsServiceClient", _FakePaymentsClient)
    monkeypatch.setattr(QMessageBox, "information", lambda *_a, **_k: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_a, **_k: QMessageBox.StandardButton.Ok)

    tab = _DummyGatewayTab()
    scroll = tab.setup_payment_gateway_tab()
    scroll.setParent(tab)
    tab.load_payment_gateway_settings()
    assert tab.teya_headers_editor.validate_and_get_headers() == {
        "User-Agent": "TeyaLoaded/1.0",
        "X-Desk": "A",
    }

    tab.teya_headers_editor.add_or_update_header("Accept-Language", "it-IT,it;q=0.9")
    tab.save_payment_gateway_settings()
    assert calls["saved"]["teya_request_headers"] == {
        "User-Agent": "TeyaLoaded/1.0",
        "X-Desk": "A",
        "Accept-Language": "it-IT,it;q=0.9",
    }

    tab.test_teya_connection()
    assert calls["verified"]["request_headers"] == {
        "User-Agent": "TeyaLoaded/1.0",
        "X-Desk": "A",
        "Accept-Language": "it-IT,it;q=0.9",
    }


def test_pms_settings_mixin_loads_saves_and_previews_headers(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica che `SettingsPmsMixin` carichi, salvi e inoltri in anteprima gli header HTTP di TeamSystem PMS."""

    class _DummyPmsTab(QWidget, SettingsPmsMixin):
        """Widget contenitore minimo per testare `SettingsPmsMixin` (`_DummyPmsTab`)."""

        _run_pms_verify_async = False

    calls: dict[str, Any] = {}

    class _FakeSettingsDto:
        """DTO impostazioni di sistema mock (`_FakeSettingsDto`)."""

        payment_gateway_provider = "teya"
        pms_provider = "teamsystem"
        pms_url = "https://hospitality-pms.teamsystem.cloud/login"
        pms_username = "pms@hotel.it"
        has_pms_password = True
        pms_headless = True
        pms_reservation_note_template = "Rif {confirmation_code}"
        pms_quote_note_template = "Prev {quote_code}"
        pms_option_release_note_template = ""
        pms_stay_note_template = ""
        pms_cleaning_note_template = ""
        pms_meal_note_template = ""
        pms_option_notify_on_expiration = True
        pms_request_headers = {"User-Agent": "PmsLoaded/1.0", "X-Pms-Station": "FrontDesk"}

        def get_raw_localized(self, *_args: Any, **_kwargs: Any) -> str:
            """Restituisce stringa vuota per i template localizzati (`get_raw_localized`).

            Returns:
                str: Stringa vuota.
            """
            return ""

        def set_localized(self, *_args: Any, **_kwargs: Any) -> None:
            """Ignora l'impostazione traduzioni nei test (`set_localized`)."""

    class _FakeCoreApi:
        """Client `core` mock per `PaoloSoftApiClient` (`_FakeCoreApi`)."""

        def list_scheduler_tasks(self) -> dict[str, Any]:
            """Restituisce elenco task vuoto (`list_scheduler_tasks`).

            Returns:
                dict[str, Any]: Dizionario vuoto.
            """
            return {"tasks": []}

        def update_system_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
            """Registra il payload inviato a `PUT /api/v1/settings/system` (`update_system_settings`).

            Args:
                payload (dict[str, Any]): Payload impostazioni PMS.

            Returns:
                dict[str, Any]: Esito simulato.
            """
            calls["saved_payload"] = dict(payload)
            return {"ok": True}

    class _FakeSdk:
        """Client SDK mock (`_FakeSdk`)."""

        def __init__(self) -> None:
            """Inizializza attributo `.core` (`_FakeSdk`)."""
            self.core = _FakeCoreApi()

        @classmethod
        def from_active_config(cls) -> "_FakeSdk":
            """Restituisce istanza mock (`from_active_config`).

            Returns:
                _FakeSdk: Istanza fittizia.
            """
            return cls()

        def close(self) -> None:
            """Chiude il client fittizio (`close`)."""

    class _FakePmsClient:
        """Client HTTP PMS mock (`_FakePmsClient`)."""

        def verify_session(self, **kwargs: Any) -> tuple[bool, str]:
            """Registra i parametri di verifica sessione PMS (`verify_session`).

            Args:
                **kwargs (Any): Argomenti inoltrati.

            Returns:
                tuple[bool, str]: Esito positivo simulato.
            """
            calls["pms_verified"] = dict(kwargs)
            return True, "OK PMS"

    class _FakeNoteEngine:
        """Motore note mock (`_FakeNoteEngine`)."""

        @staticmethod
        def render(tpl: str, _ctx: Any) -> str:
            """Restituisce il template grezzo (`render`).

            Args:
                tpl (str): Template.
                _ctx (Any): Contesto.

            Returns:
                str: Template non elaborato.
            """
            return tpl

    class _FakeNoteCtx:
        """Contesto note mock (`_FakeNoteCtx`)."""

        @staticmethod
        def sample_preview(**_kwargs: Any) -> dict[str, Any]:
            """Restituisce contesto anteprima conferma (`sample_preview`).

            Returns:
                dict[str, Any]: Dizionario vuoto.
            """
            return {}

        @staticmethod
        def sample_quote_preview(**_kwargs: Any) -> dict[str, Any]:
            """Restituisce contesto anteprima preventivo (`sample_quote_preview`).

            Returns:
                dict[str, Any]: Dizionario vuoto.
            """
            return {}

    class _FakePmsPort:
        """Porta impostazioni PMS mock (`_FakePmsPort`)."""

        preset_clean_2_lines = "Rif {confirmation_code}"
        preset_executive_3_lines = "Exec {confirmation_code}"
        preset_financial_focus = "Fin {confirmation_code}"
        preset_quote_clean = "Prev {quote_code}"
        preset_reception_full = "Rec {confirmation_code}"
        default_option_expired_templates = {"IT": {"email_subject": "", "email_body": "", "whatsapp_text": ""}}
        note_engine = _FakeNoteEngine
        note_context_cls = _FakeNoteCtx

    import ui.settings.pms_mixin as pms_mod
    import ui.settings.pms_subpages as pms_sub_mod

    monkeypatch.setattr(pms_mod, "is_http_thin_client", lambda: True)
    monkeypatch.setattr(pms_mod, "PaoloSoftApiClient", _FakeSdk)
    monkeypatch.setattr(pms_mod, "PmsServiceClient", _FakePmsClient)
    monkeypatch.setattr(pms_mod.CatalogHttpCache, "load_all", lambda **_k: ({}, _FakeSettingsDto()))
    monkeypatch.setattr(pms_mod.CatalogHttpCache, "get_system_settings", lambda **_k: _FakeSettingsDto())
    monkeypatch.setattr(pms_mod.CatalogHttpCache, "invalidate", lambda *_a, **_k: None)
    monkeypatch.setattr(pms_sub_mod, "_get_supported_languages", lambda: ["IT"])
    monkeypatch.setattr(_DummyPmsTab, "_require_pms_port", staticmethod(lambda: _FakePmsPort()))
    monkeypatch.setattr(QMessageBox, "information", lambda *_a, **_k: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *_a, **_k: QMessageBox.StandardButton.Ok)

    tab = _DummyPmsTab()
    pms_scroll = tab.setup_pms_tab()
    pms_scroll.setParent(tab)
    tab.load_pms_settings()
    assert tab.pms_headers_editor.validate_and_get_headers() == {
        "User-Agent": "PmsLoaded/1.0",
        "X-Pms-Station": "FrontDesk",
    }

    tab.pms_headers_editor.add_or_update_header("X-Pms-Station", "Reception-2")
    tab.save_pms_settings()
    assert calls["saved_payload"]["pms_request_headers"] == {
        "User-Agent": "PmsLoaded/1.0",
        "X-Pms-Station": "Reception-2",
    }

    tab.test_pms_connection()
    assert calls["pms_verified"]["request_headers"] == {
        "User-Agent": "PmsLoaded/1.0",
        "X-Pms-Station": "Reception-2",
    }


def test_teya_auth_dialog_headers_profile_and_host_scoping(qapp: QApplication) -> None:
    """Verifica allineamento header del profilo WebEngine di `TeyaAuthDialog` e filtro host `*.teya.com`."""
    assert _is_teya_host("business.teya.com") is True
    assert _is_teya_host("id.teya.com") is True
    assert _is_teya_host("teya.com") is True
    assert _is_teya_host("evilteya.com") is False
    assert _is_teya_host("challenges.cloudflare.com") is False

    applied: dict[str, Any] = {}

    class _FakeProfile:
        """Mock minimale di `QWebEngineProfile` (`_FakeProfile`)."""

        def setHttpUserAgent(self, ua: str) -> None:
            """Registra lo User-Agent applicato (`setHttpUserAgent`).

            Args:
                ua (str): Valore `User-Agent`.
            """
            applied["ua"] = ua

        def setHttpAcceptLanguage(self, lang: str) -> None:
            """Registra `Accept-Language` applicato (`setHttpAcceptLanguage`).

            Args:
                lang (str): Valore `Accept-Language`.
            """
            applied["lang"] = lang

        def setUrlRequestInterceptor(self, interceptor: Any) -> None:
            """Registra l'interceptor configurato (`setUrlRequestInterceptor`).

            Args:
                interceptor (Any): Oggetto interceptor QtWebEngine.
            """
            applied["interceptor"] = interceptor

    apply_headers_to_webengine_profile(
        _FakeProfile(),
        {
            "User-Agent": "TeyaWebView/134.0",
            "Accept-Language": "it-IT,it;q=0.9",
            "X-Desk-Header": "1",
        },
    )
    assert applied["ua"] == "TeyaWebView/134.0"
    assert applied["lang"] == "it-IT,it;q=0.9"

    dlg = TeyaAuthDialog(
        request_headers={"User-Agent": "TeyaWebView/134.0", "X-Custom": "abc"},
        create_webview=False,
    )
    assert dlg._request_headers == {"User-Agent": "TeyaWebView/134.0", "X-Custom": "abc"}
    dlg.close()
