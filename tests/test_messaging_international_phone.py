"""Test di regressione per normalizzazione e invio WhatsApp/Telegram verso numeri internazionali (es. `+41`)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from PyQt6.QtWidgets import QApplication

import ui.messaging_dialog as messaging_dialog_mod
from services.whatsapp import (
    DispatchResult,
    TelegramProvider,
    WhatsAppProvider,
    clean_phone_input,
    normalize_phone_for_whatsapp,
)
from ui.messaging_dialog import InstantMessagingSendDialog


_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza attiva di `QApplication`, creandola se necessario (`_ensure_qapp`).

    Returns:
        QApplication: Istanza Qt attiva per i test dei widget.
    """
    global _QAPP_REF
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        _QAPP_REF = app
    return app  # type: ignore[return-value]


@pytest.mark.parametrize(
    ("raw", "expected_clean"),
    [
        ("+41 79 123 45 67", "+41791234567"),
        ("+41 (0)79 123 45 67", "+41791234567"),
        ("0041 79 123 45 67", "0041791234567"),
        ("\u200e+41 79 123 45 67", "+41791234567"),
        ("\u202a+41 79 123 45 67\u202c", "+41791234567"),
        ("\ufeff\u2066+41 79 123 45 67\u2069", "+41791234567"),
        ("\uff0b41 79 123 45 67", "+41791234567"),
        ("+49 151 23456789", "+4915123456789"),
        ("+44 7911 123456", "+447911123456"),
        ("+39 02 123456", "+3902123456"),
    ],
)
def test_clean_phone_input_strips_invisible_unicode_and_fullwidth_plus(
    raw: str, expected_clean: str
) -> None:
    """Verifica che `clean_phone_input` rimuova caratteri Unicode invisibili e normalizzi `+` fullwidth."""
    assert clean_phone_input(raw) == expected_clean


@pytest.mark.parametrize(
    ("raw", "expected_digits"),
    [
        ("+41 79 123 45 67", "41791234567"),
        ("+41 (0)79 123 45 67", "41791234567"),
        ("0041 79 123 45 67", "41791234567"),
        ("\u200e+41 79 123 45 67", "41791234567"),
        ("\u202a+41 79 123 45 67\u202c", "41791234567"),
        ("\uff0b41 79 123 45 67", "41791234567"),
        ("+49 151 23456789", "4915123456789"),
        ("+44 7911 123456", "447911123456"),
        ("+39 02 123456", "3902123456"),
    ],
)
def test_normalize_phone_for_whatsapp_accepts_international_formats(
    raw: str, expected_digits: str
) -> None:
    """Verifica che `normalize_phone_for_whatsapp` accetti formati internazionali validi."""
    norm, err = normalize_phone_for_whatsapp(raw, default_prefix="39")
    assert err is None
    assert norm == expected_digits


def test_normalize_phone_for_whatsapp_rejects_foreign_number_without_plus() -> None:
    """Verifica che un numero estero privo di `+` o `00` continui a restituire errore."""
    norm, err = normalize_phone_for_whatsapp("41791234567", default_prefix="39")
    assert norm is None
    assert err is not None
    assert "Prefisso internazionale mancante" in err


def test_messaging_dialog_preserves_plus_for_international_send_text_and_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verifica che `InstantMessagingSendDialog` invii il `+` E.164 al Messaging Service HTTP."""
    _ensure_qapp()
    sent_text_calls: list[dict[str, Any]] = []
    sent_file_calls: list[dict[str, Any]] = []

    monkeypatch.setattr(messaging_dialog_mod, "allow_whatsapp_foreground_transfer", lambda: None)
    monkeypatch.setattr(
        messaging_dialog_mod.MessagingServiceClient,
        "load_settings",
        lambda self: {"default_country_prefix": "39", "whatsapp_auto_send_enter": True},
    )

    def _fake_send_text(self, recipient: str, message: str, **kwargs: Any) -> DispatchResult:
        """Registra una chiamata simulata a `send_text` (`_fake_send_text`).

        Args:
            recipient (str): Destinatario ricevuto sul wire HTTP.
            message (str): Testo del messaggio.
            **kwargs (Any): Argomenti opzionali.

        Returns:
            DispatchResult: Esito simulato positivo.
        """
        sent_text_calls.append({"recipient": recipient, "message": message, **kwargs})
        return DispatchResult(success=True, method_used="mock", target_uri="")

    def _fake_send_file(self, recipient: str, file_path: str = "", **kwargs: Any) -> DispatchResult:
        """Registra una chiamata simulata a `send_file` (`_fake_send_file`).

        Args:
            recipient (str): Destinatario ricevuto sul wire HTTP.
            file_path (str): Percorso allegato.
            **kwargs (Any): Argomenti opzionali.

        Returns:
            DispatchResult: Esito simulato positivo.
        """
        sent_file_calls.append({"recipient": recipient, "file_path": file_path, **kwargs})
        return DispatchResult(success=True, method_used="mock", target_uri="")

    monkeypatch.setattr(messaging_dialog_mod.MessagingServiceClient, "send_text", _fake_send_text)
    monkeypatch.setattr(messaging_dialog_mod.MessagingServiceClient, "send_file", _fake_send_file)

    # 1. WhatsApp testo singolo con prefisso +41
    dlg_text = InstantMessagingSendDialog(
        provider=WhatsAppProvider(),
        raw_recipient="+41 79 123 45 67",
        message_text="Preventivo soggiorno",
        default_prefix="39",
        signatures=[],
    )
    dlg_text._default_async_send = False
    dlg_text._on_send_clicked()
    assert [c["recipient"] for c in sent_text_calls] == ["+41791234567"]
    assert normalize_phone_for_whatsapp(sent_text_calls[0]["recipient"], default_prefix="39") == (
        "41791234567",
        None,
    )

    # 2. WhatsApp allegato PDF con prefisso +41
    pdf_file = tmp_path / "preventivo.pdf"
    pdf_file.write_bytes(b"%PDF-1.4\n%%EOF")
    dlg_file = InstantMessagingSendDialog(
        provider=WhatsAppProvider(),
        raw_recipient="+41 79 123 45 67",
        message_text="In allegato il preventivo",
        default_prefix="39",
        signatures=[],
        attachment_path=str(pdf_file),
    )
    dlg_file._default_async_send = False
    dlg_file._on_send_clicked()
    assert [c["recipient"] for c in sent_file_calls] == ["+41791234567"]

    # 3. WhatsApp multiplo (+41 e fisso italiano +39 02)
    sent_text_calls.clear()
    dlg_multi = InstantMessagingSendDialog(
        provider=WhatsAppProvider(),
        raw_recipient="+41 79 123 45 67, +39 02 123456",
        message_text="Riepilogo",
        default_prefix="39",
        signatures=[],
        allow_multiple_recipients=True,
    )
    dlg_multi._default_async_send = False
    dlg_multi._on_send_clicked()
    assert [c["recipient"] for c in sent_text_calls] == ["+41791234567", "+3902123456"]

    # 4. Telegram username (@hotel_guest invariato) e numero internazionale (+41)
    sent_text_calls.clear()
    dlg_tg_user = InstantMessagingSendDialog(
        provider=TelegramProvider(),
        raw_recipient="@hotel_guest",
        message_text="Benvenuto",
        default_prefix="39",
        signatures=[],
    )
    dlg_tg_user._default_async_send = False
    dlg_tg_user._on_send_clicked()
    assert [c["recipient"] for c in sent_text_calls] == ["@hotel_guest"]

    sent_text_calls.clear()
    dlg_tg_phone = InstantMessagingSendDialog(
        provider=TelegramProvider(),
        raw_recipient="+41 79 123 45 67",
        message_text="Benvenuto",
        default_prefix="39",
        signatures=[],
    )
    dlg_tg_phone._default_async_send = False
    dlg_tg_phone._on_send_clicked()
    assert [c["recipient"] for c in sent_text_calls] == ["+41791234567"]
