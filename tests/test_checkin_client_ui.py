"""Test M5 per il Thin Client Desktop (`CheckinServiceClient`, QR Encoder puro Python e componenti PyQt6).

Non importa mai moduli Server (`fastapi`, `sqlalchemy`, `services.checkin_ocr`), risultando eseguibile
anche in isolamento completo dentro il repository autonomo `PaoloSoft_Client`.
"""
from __future__ import annotations

import json
import struct
from typing import Any
import zlib

import httpx
import pytest
from PyQt6.QtWidgets import QApplication

from core.exceptions import CheckinValidationError
from features.checkin.ui.checkin_dialog import CheckinDesktopDialog
from features.checkin.ui.pairing_dialog import SmartphonePairingDialog, render_qr_pixmap
from features.checkin.ui.qr_encoder import encode_qr_matrix
from microservices.clients.checkin_client import CheckinServiceClient
from microservices.clients.factory import ServiceClientRegistry

_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza `QApplication` attiva per i test headless PyQt6 (`_ensure_qapp`).

    Returns:
        QApplication: Applicazione Qt condivisa.
    """
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


def _tiny_png_bytes() -> bytes:
    """Genera un piccolo PNG valido 4x4 pixel per testare il visualizzatore foto (`_tiny_png_bytes`).

    Returns:
        bytes: Byte binari di un'immagine PNG valida.
    """
    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + (b"\x20\x60\xA0" * 4) for _ in range(4))
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")


def test_qr_encoder_generates_valid_iso18004_matrix_and_pixmap() -> None:
    """Verifica struttura ISO/IEC 18004 (quiet zone, 3 finder pattern, dimensioni esatte) e rendering `QPixmap`."""
    _ensure_qapp()
    url = "http://192.168.10.20:27400/checkin/pair?code=AB3D-7K9P"
    mat = encode_qr_matrix(url, quiet_zone=4)
    full_size = len(mat)
    assert full_size >= 21 + 8
    assert all(len(row) == full_size for row in mat)

    # Verifica quiet zone tutta bianca (False)
    for i in range(full_size):
        for q in range(4):
            assert mat[q][i] is False
            assert mat[full_size - 1 - q][i] is False
            assert mat[i][q] is False
            assert mat[i][full_size - 1 - q] is False

    # Verifica presenza dei 3 finder pattern 7x7 (bordo nero + centro 3x3 nero)
    inner = full_size - 8
    for top, left in ((4, 4), (4, 4 + inner - 7), (4 + inner - 7, 4)):
        assert mat[top][left] is True
        assert mat[top][left + 6] is True
        assert mat[top + 6][left] is True
        assert mat[top + 3][left + 3] is True
        assert mat[top + 1][left + 1] is False

    pix = render_qr_pixmap(url, pixel_size=240)
    assert not pix.isNull()
    assert pix.width() == 240 and pix.height() == 240

    with pytest.raises(CheckinValidationError):
        encode_qr_matrix("")


def test_checkin_service_client_and_desktop_dialogs_pure_http() -> None:
    """Verifica `CheckinServiceClient`, `ServiceClientRegistry.checkin`, `SmartphonePairingDialog` e `CheckinDesktopDialog` su trasporto HTTP mockato."""
    _ensure_qapp()
    calls: list[tuple[str, str]] = []
    sample_png = _tiny_png_bytes()

    sample_session: dict[str, Any] = {
        "id": "sess-1",
        "pms_reservation_id": "res-900",
        "pms_reservation_code": "24804",
        "pms_reserved_resource_id": "rr-204",
        "room_number": "204",
        "room_type_label": "SUPERIOR",
        "arrival_date": "2026-12-01",
        "departure_date": "2026-12-04",
        "main_guest_name": "ROSSI MARIO",
        "expected_adults": 2,
        "expected_children": 0,
        "is_group_reservation": False,
        "status": "QUEUED_FOR_PC",
        "guarantee_type": "CREDIT_CARD_PHOTOS",
        "guarantee_synced": False,
        "guarantee_media": [
            {
                "id": "med-guar-1",
                "media_role": "GUARANTEE_FRONT",
                "mime_type": "image/png",
                "width": 4,
                "height": 4,
                "file_size_bytes": len(sample_png),
                "url": "/api/v1/checkin/media/med-guar-1",
            }
        ],
        "has_guarantee_front": True,
        "has_guarantee_back": False,
        "active_media_count": 2,
        "active_media_bytes": len(sample_png) * 2,
        "guests": [
            {
                "id": "g-1",
                "slot_index": 1,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "READY",
                "mrz_valid": True,
                "fiscal_code_valid": True,
                "warnings": [],
                "field_confidence": {"residence": {"level": "MEDIUM", "auto_filled": True, "source": "AUTO_RESIDENCE"}},
                "data": {
                    "guest_type": "SINGLE_GUEST",
                    "last_name": "ROSSI",
                    "first_name": "MARIO",
                    "gender": "MALE",
                    "birth_date": "1985-05-15",
                    "citizenship_country_id": "c-it",
                    "citizenship_iso": "IT",
                    "citizenship_name": "Italia",
                    "birth_address": {"country_id": "c-it", "country_iso": "IT", "municipality_id": "m-rm", "province": "RM", "city": "ROMA"},
                    "residence_address": {"country_id": "c-it", "country_iso": "IT", "municipality_id": "m-rm", "province": "RM", "city": "ROMA"},
                    "document": {
                        "document_id": "doc-cie",
                        "document_ps_code": "IDELE",
                        "number": "CA12345AB",
                        "expiration_date": "2031-05-15",
                        "issue_country_id": "c-it",
                        "issue_country_iso": "IT",
                        "issue_city": "ROMA",
                    },
                },
                "media": [
                    {
                        "id": "med-doc-1",
                        "media_role": "DOC_FRONT",
                        "mime_type": "image/png",
                        "width": 4,
                        "height": 4,
                        "file_size_bytes": len(sample_png),
                        "url": "/api/v1/checkin/media/med-doc-1",
                    }
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path))
        p = request.url.path
        if p == "/api/v1/checkin/status":
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "ollama_reachable": True,
                    "vlm_model_available": True,
                    "vlm_model": "qwen2.5vl:7b",
                    "checkin_url": "http://192.168.10.20:27400/checkin",
                },
            )
        if p == "/api/v1/checkin/pair/code":
            return httpx.Response(
                200,
                json={
                    "code": "AB3D-7K9P",
                    "pairing_url": "http://192.168.10.20:27400/checkin/pair?code=AB3D-7K9P",
                    "checkin_url": "http://192.168.10.20:27400/checkin",
                    "ttl_seconds": 300,
                },
            )
        if p == "/api/v1/checkin/lookups/documents":
            return httpx.Response(200, json={"ok": True, "items": [{"id": "doc-cie", "code_italian_ps": "IDELE", "name_it": "CIE"}]})
        if p == "/api/v1/checkin/lookups/countries":
            return httpx.Response(200, json={"ok": True, "items": [{"id": "c-it", "iso_code": "IT", "name_it": "Italia", "language": "it"}]})
        if p == "/api/v1/checkin/sessions" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "items": [sample_session]})
        if p == "/api/v1/checkin/sessions/sess-1" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "session": sample_session})
        if p == "/api/v1/checkin/sessions/sess-1/guests/1" and request.method == "PATCH":
            body = json.loads(request.content.decode("utf-8"))
            assert body["data"]["last_name"] == "ROSSI"
            return httpx.Response(200, json={"ok": True, "session": sample_session})
        if p.startswith("/api/v1/checkin/media/") and request.method == "GET":
            return httpx.Response(200, content=sample_png, headers={"Content-Type": "image/png"})
        return httpx.Response(404, json={"detail": "Not found"})

    transport = httpx.MockTransport(handler)
    reg = ServiceClientRegistry(transports={"core_api": transport}, unified_base_url="http://test.local", api_token="tok")
    assert isinstance(reg.get("checkin"), CheckinServiceClient)
    cli = reg.checkin

    pair_dlg = SmartphonePairingDialog(client=cli)
    try:
        assert pair_dlg.code_label.text() == "AB3D-7K9P"
        assert "AI GPU Locale Pronta" in pair_dlg.status_label.text()
        assert pair_dlg.qr_label.pixmap() is not None and not pair_dlg.qr_label.pixmap().isNull()
    finally:
        pair_dlg._countdown_timer.stop()
        pair_dlg.close()

    desk_dlg = CheckinDesktopDialog(client=cli)
    try:
        assert desk_dlg.queue_table.rowCount() == 1
        assert desk_dlg.guest_tabs.count() == 1
        assert "AI GPU OK" in desk_dlg.gpu_status_label.text()
        assert desk_dlg._save_current_guest_slot() is True
    finally:
        desk_dlg.close()

    paths = [p for _, p in calls]
    assert "/api/v1/checkin/pair/code" in paths
    assert "/api/v1/checkin/sessions/sess-1/guests/1" in paths
    assert "/api/v1/checkin/media/med-doc-1" in paths


def test_checkin_dialogs_show_restart_hint_on_server_404(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica che un `HTTP 404` sulle rotte check-in (Server non ancora riavviato) mostri una diagnosi chiara."""
    from PyQt6.QtWidgets import QMessageBox

    _ensure_qapp()
    warnings: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda _parent, title, text, *_a, **_k: warnings.append((str(title), str(text))) or QMessageBox.StandardButton.Ok,
    )

    transport = httpx.MockTransport(lambda _req: httpx.Response(404, json={"detail": "Not Found"}))
    reg = ServiceClientRegistry(transports={"core_api": transport}, unified_base_url="http://test.local", api_token="tok")
    cli = reg.checkin

    pair_dlg = SmartphonePairingDialog(client=cli)
    try:
        assert "HTTP 404" in pair_dlg.status_label.text()
        assert "riavvia" in pair_dlg.status_label.text().lower()
        assert "HTTP 404" in pair_dlg.qr_label.text()
    finally:
        pair_dlg._countdown_timer.stop()
        pair_dlg.close()

    desk_dlg = CheckinDesktopDialog(client=cli)
    try:
        assert "riavviare" in desk_dlg.gpu_status_label.text().lower()
        assert warnings
        title, msg = warnings[0]
        assert "Modulo Check-in non attivo" in title
        assert "Avvia-Server.bat" in msg
        assert "http_client.py:" in msg
    finally:
        desk_dlg.close()
