"""Test unitari UI PyQt6 lato Client per `TeyaAuthDialog`, preset causale e contatore 60 caratteri."""
from __future__ import annotations

import base64
import json
import time
from types import SimpleNamespace

from services.contracts.payments import (
    DEFAULT_LEGACY_PAYMENT_DESCRIPTION_TEMPLATE,
    PAYMENT_DESCRIPTION_PRESETS,
    TEYA_MERCHANT_REFERENCE_MAX_LEN,
    PaymentLinkQuery,
)


_QAPP_REF = None


def _ensure_qapp():
    """Restituisce o inizializza l'istanza globale `QApplication` mantenendone un riferimento vivo (`_ensure_qapp`).

    Returns:
        QApplication: Istanza Qt attiva.
    """
    global _QAPP_REF
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    _QAPP_REF = app
    return app


def _make_jwt(exp_ts: int) -> str:
    """Genera un JWT sintetico firmato fittiziamente con claim `exp` specificato (`_make_jwt`).

    Args:
        exp_ts (int): Timestamp Unix di scadenza `exp`.

    Returns:
        str: Header Bearer JWT sintatticamente valido.
    """
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "RS256"}).encode("utf-8")).decode("ascii").rstrip("=")
    pl = base64.urlsafe_b64encode(json.dumps({"sub": "u1", "exp": exp_ts}).encode("utf-8")).decode("ascii").rstrip("=")
    return f"Bearer {hdr}.{pl}.sig"


def test_teya_auth_dialog_filters_id_token_and_expired_jwt():
    """Verifica che `_extract_tokens_from_origins` scarti `id_token`, chiavi Sardine e JWT scaduti (`test_teya_auth_dialog_filters_id_token_and_expired_jwt`)."""
    from ui.payments.teya_auth_dialog import _extract_tokens_from_origins

    expired_jwt = _make_jwt(int(time.time()) - 120)
    valid_jwt = _make_jwt(int(time.time()) + 3600)
    id_tok = _make_jwt(int(time.time()) + 3600)

    extracted = _extract_tokens_from_origins(
        [
            {
                "origin": "https://business.teya.com",
                "localStorage": [
                    {"name": "oidc.id_token", "value": id_tok},
                    {"name": "stale_access_token", "value": expired_jwt},
                    {"name": "sardine_device_token", "value": id_tok},
                    {
                        "name": "oidc.user:business",
                        "value": json.dumps({"access_token": valid_jwt, "refresh_token": "rt-ok-12345678"}),
                    },
                    {"name": "payByLink.savedStoreId", "value": "store-uuid-99"},
                ],
            }
        ]
    )
    assert extracted["auth_token"] == valid_jwt
    assert extracted["refresh_token"] == "rt-ok-12345678"
    assert extracted["store_id"] == "store-uuid-99"

    extracted_none = _extract_tokens_from_origins(
        [
            {
                "origin": "https://business.teya.com",
                "localStorage": [
                    {"name": "id_token", "value": id_tok},
                    {"name": "access_token", "value": expired_jwt},
                ],
            }
        ]
    )
    assert extracted_none["auth_token"] is None


def test_settings_gateway_mixin_presets_placeholder_chips_and_live_preview(monkeypatch):
    """Verifica tendina preset, pulsanti segnaposto e anteprima live compatibilità Teya in `SettingsGatewayMixin` (`test_settings_gateway_mixin_presets_placeholder_chips_and_live_preview`).

    Args:
        monkeypatch: Fixture pytest monkeypatch.
    """
    _ensure_qapp()
    from PyQt6.QtWidgets import QWidget

    from microservices.clients.payments_client import PaymentsServiceClient
    from ui.settings.gateway_mixin import SettingsGatewayMixin

    monkeypatch.setattr(
        PaymentsServiceClient,
        "get_config",
        lambda self: {"supported_providers": [{"provider_id": "teya", "display_name": "Teya"}]},
    )

    class _HostWidget(SettingsGatewayMixin, QWidget):
        """Widget contenitore minimo per testare `SettingsGatewayMixin` (`_HostWidget`)."""

        pass

    host = _HostWidget()
    tab = host.setup_payment_gateway_tab()
    try:
        assert hasattr(host, "teya_template_preset_combo")
        assert hasattr(host, "teya_template_preview_lbl")
        assert host.teya_template_preset_combo.count() == len(PAYMENT_DESCRIPTION_PRESETS) + 1

        host.teya_template_preset_combo.setCurrentIndex(1)
        assert host.teya_template_input.text() == "{room_code} {stay_range} {last_name}"
        assert "DLX dal 6 al 12 Dicembre Rossi" in host.teya_template_preview_lbl.text()
        assert "Compatibile Teya" in host.teya_template_preview_lbl.text()

        host.teya_template_input.setText(DEFAULT_LEGACY_PAYMENT_DESCRIPTION_TEMPLATE)
        assert "⚠️" in host.teya_template_preview_lbl.text()

        host.teya_template_input.setText("{room_code}")
        host.teya_template_input.setCursorPosition(len("{room_code}"))
        host._insert_teya_template_placeholder("{last_name}")
        assert host.teya_template_input.text() == "{room_code} {last_name}"
    finally:
        tab.close()
        host.close()


def test_payment_link_dialog_reference_counter_and_sanitize_button():
    """Verifica contatore caratteri (max 60) e pulsante `'Pulisci per Teya'` in `PaymentLinkDialog` (`test_payment_link_dialog_reference_counter_and_sanitize_button`)."""
    _ensure_qapp()
    from ui.payment_link_dialog import PaymentLinkDialog

    dirty_ref = "Soggiorno in Camera Deluxe dal 25/12/2026 al 31/12/2026, Mario Rossi"
    dlg = PaymentLinkDialog(
        mode="generate",
        query=PaymentLinkQuery(amount=100.0, reference_text=dirty_ref),
        gateway_name="Teya",
    )
    try:
        assert hasattr(dlg, "ref_validation_lbl")
        assert hasattr(dlg, "sanitize_ref_btn")
        assert "⚠️" in dlg.ref_validation_lbl.text()
        assert dlg.sanitize_ref_btn.isHidden() is False

        dlg._on_sanitize_ref_clicked()
        cleaned = dlg.ref_edit.text()
        assert len(cleaned) <= TEYA_MERCHANT_REFERENCE_MAX_LEN
        assert "/" not in cleaned
        assert "," not in cleaned
        assert "✅" in dlg.ref_validation_lbl.text()
        assert dlg.sanitize_ref_btn.isHidden() is True
    finally:
        dlg.close()


def test_generator_payment_mixin_formats_clean_room_code_template():
    """Verifica che `GeneratorPaymentMixin._get_default_payment_reference` compili `'{room_code} dal {check_in_day} al {check_out_day} {check_out_month} {last_name}'` (`test_generator_payment_mixin_formats_clean_room_code_template`)."""
    _ensure_qapp()
    from PyQt6.QtCore import QDate
    from PyQt6.QtWidgets import QComboBox, QDateEdit, QLineEdit

    from features.quotes.ui.generator.payment_controller import GeneratorPaymentMixin

    class _FakeGen(GeneratorPaymentMixin):
        """Stub leggero di `GeneratorTab` per verificare `_get_default_payment_reference` (`_FakeGen`)."""

        def __init__(self) -> None:
            """Inizializza i widget sorgente del preventivo di prova (`__init__`)."""
            self.first_name = QLineEdit("Mario")
            self.last_name = QLineEdit("Rossi")
            self.check_in = QDateEdit(QDate(2026, 12, 6))
            self.check_out = QDateEdit(QDate(2026, 12, 12))
            rc = QComboBox()
            rc.addItem("Deluxe", 5)
            rc.setCurrentIndex(0)
            self.room_inputs = [SimpleNamespace(room_combo=rc)]
            self.source_quote_hash = "Q2026-0042"

        def _load_system_settings_for_payments(self):
            """Restituisce un oggetto impostazioni con il modello pulito personalizzato (`_load_system_settings_for_payments`).

            Returns:
                SimpleNamespace: Impostazioni simulate.
            """
            return SimpleNamespace(
                teya_default_description_template="{room_code} dal {check_in_day} al {check_out_day} {check_out_month} {last_name}"
            )

        def _resolve_first_room_pms_code(self, room_type_id) -> str:
            """Simula risoluzione codice PMS `DLX_MAT` per la camera Deluxe (`_resolve_first_room_pms_code`).

            Args:
                room_type_id: ID camera selezionato.

            Returns:
                str: Codice PMS simulato.
            """
            return "DLX_MAT" if room_type_id == 5 else ""

    gen = _FakeGen()
    ref = gen._get_default_payment_reference()
    assert ref == "DLX dal 6 al 12 Dicembre Rossi"
