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
from features.checkin.ui.checkin_dialog import (
    CheckinDesktopDialog,
    ManualMediaPurgeDialog,
    _MunicipalityPickerWidget,
)
from features.checkin.ui.pairing_dialog import SmartphonePairingDialog, render_qr_pixmap
from features.checkin.ui.photo_viewer import CheckinPhotoViewerWidget
from features.checkin.ui.qr_encoder import encode_qr_matrix
from microservices.clients.checkin_client import CheckinServiceClient
from microservices.clients.factory import ServiceClientRegistry

_QAPP_REF: QApplication | None = None


@pytest.fixture(autouse=True)
def _sync_checkin_ui_for_deterministic_tests(
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    """Disattiva il threading asincrono nei test unitari sincroni, lasciandolo attivo nei test esplicitamente asincroni (`_sync_checkin_ui_for_deterministic_tests`).

    Args:
        monkeypatch (pytest.MonkeyPatch): Fixture pytest per override temporanei.
        request (pytest.FixtureRequest): Contesto del test corrente.
    """
    if "async" in request.node.name:
        return
    for cls in (
        CheckinDesktopDialog,
        SmartphonePairingDialog,
        CheckinPhotoViewerWidget,
        _MunicipalityPickerWidget,
        ManualMediaPurgeDialog,
    ):
        monkeypatch.setattr(cls, "_run_async", False)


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


def test_checkin_desktop_locks_ui_during_ocr_polls_to_unlock_retries_and_switches_model() -> None:
    """Verifica blocco completo UI durante `PROCESSING`, barra avanzamento live, sblocco automatico su polling, retry OCR 1-click e cambio/download modello AI live."""
    _ensure_qapp()
    state: dict[str, Any] = {
        "ocr_status": "PROCESSING",
        "progress_pct": 45,
        "active_model": "qwen2.5vl:7b",
        "installed_models": ["qwen2.5vl:7b"],
        "pull_calls": [],
        "config_updates": [],
        "retry_modes": [],
    }

    def _build_session() -> dict[str, Any]:
        g1: dict[str, Any] = {
            "id": "g-1",
            "slot_index": 1,
            "guest_type": "SINGLE_GUEST",
            "ocr_status": state["ocr_status"],
            "ocr_error": "Timeout Ollama" if state["ocr_status"] == "FAILED" else None,
            "has_front_image": True,
            "has_back_image": False,
            "warnings": [],
            "field_confidence": {},
            "data": {
                "guest_type": "SINGLE_GUEST",
                "last_name": "ROSSI" if state["ocr_status"] == "READY" else "",
                "first_name": "MARIO" if state["ocr_status"] == "READY" else "",
            },
            "media": [],
        }
        if state["ocr_status"] == "PROCESSING":
            g1["ocr_progress"] = {
                "stage": "VLM_INFERENCE",
                "percent": state["progress_pct"],
                "step": 3,
                "total_steps": 4,
                "message": "Lettura documento con modello 'qwen2.5vl:3b'...",
                "model": state["active_model"],
                "elapsed_sec": 8.4,
            }
        return {
            "id": "sess-lock",
            "room_number": "105",
            "room_type_label": "DOUBLE",
            "arrival_date": "2026-12-02",
            "departure_date": "2026-12-04",
            "main_guest_name": "ROSSI MARIO",
            "status": "DRAFT",
            "guarantee_media": [],
            "active_media_count": 1,
            "active_media_bytes": 120000,
            "guests": [g1],
        }

    def handler(request: httpx.Request) -> httpx.Response:
        """Simula gli endpoint REST `/api/v1/checkin/config` e `/models/warmup` per il widget Impostazioni AI (`handler`).

        Args:
            request (httpx.Request): Richiesta HTTP intercettata.

        Returns:
            httpx.Response: Risposta JSON simulata del Server.
        """
        p = request.url.path
        if p == "/api/v1/checkin/status":
            active = state["active_model"]
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "ollama_reachable": True,
                    "vlm_model_available": active in state["installed_models"],
                    "vlm_model": active,
                    "available_models": list(state["installed_models"]),
                    "recommended_models": [
                        {"id": "qwen2.5vl:3b", "label": "Qwen 2.5 VL 3B (Veloce / Dev)"},
                        {"id": "qwen2.5vl:7b", "label": "Qwen 2.5 VL 7B (RTX 8GB+)"},
                    ],
                    "pull_status": {"active": False, "done": False},
                },
            )
        if p == "/api/v1/checkin/config" and request.method == "PUT":
            body = json.loads(request.content.decode("utf-8"))
            state["config_updates"].append(body)
            state["active_model"] = body["vlm_model"]
            return httpx.Response(200, json={"ok": True, "config": {"vlm_model": state["active_model"]}})
        if p == "/api/v1/checkin/models/pull" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            state["pull_calls"].append(body)
            state["installed_models"].append(body["model"])
            state["active_model"] = body["model"]
            return httpx.Response(
                202,
                json={
                    "ok": True,
                    "pull": {
                        "active": False,
                        "done": True,
                        "ok": True,
                        "model": body["model"],
                        "percent": 100,
                        "status": "success",
                    },
                },
            )
        if p == "/api/v1/checkin/lookups/documents":
            return httpx.Response(200, json={"ok": True, "items": []})
        if p == "/api/v1/checkin/lookups/countries":
            return httpx.Response(200, json={"ok": True, "items": []})
        if p == "/api/v1/checkin/sessions" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "items": [_build_session()]})
        if p == "/api/v1/checkin/sessions/sess-lock" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "session": _build_session()})
        if p == "/api/v1/checkin/sessions/sess-lock/guests/1/retry-ocr" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8")) if request.content else {}
            state["retry_modes"].append(body.get("ocr_mode", "classic"))
            state["ocr_status"] = "PROCESSING"
            state["progress_pct"] = 10
            return httpx.Response(202, json={"ok": True, "queued": True, "session": _build_session()})
        return httpx.Response(404, json={"detail": "Not found"})

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )
    dlg = CheckinDesktopDialog(client=reg.checkin)
    try:
        # 1. Mentre lo slot 1 è PROCESSING: form dello slot bloccato, barra visibile, polling attivo,
        # MA Invia a TeamSystem e Aggiungi Ospite NON vengono bloccati dall'OCR!
        ed = dlg._guest_editors[1]
        assert ed.is_processing() is True
        assert ed._form_content.isEnabled() is False
        assert ed.minor_cb.isEnabled() is False
        assert ed.ocr_progress_frame.isHidden() is False
        assert ed.ocr_progress_bar.value() == 45
        assert dlg.btn_save_slot.isEnabled() is False
        assert dlg.btn_submit_pms.isEnabled() is True
        assert dlg.btn_add_slot.isEnabled() is True
        assert dlg._ocr_poll_timer.isActive() is True
        assert dlg._save_current_guest_slot() is False

        # 2. Avanzamento progressivo (45% -> 80%): aggiorna la barra senza perdere il blocco
        state["progress_pct"] = 80
        dlg._poll_active_session_ocr()
        assert dlg._guest_editors[1].ocr_progress_bar.value() == 80
        assert dlg._guest_editors[1]._form_content.isEnabled() is False

        # 3. Completamento (PROCESSING -> READY): sblocca form, popola i campi estratti e ferma il polling!
        state["ocr_status"] = "READY"
        dlg._poll_active_session_ocr()
        ed_ready = dlg._guest_editors[1]
        assert ed_ready.is_processing() is False
        assert ed_ready._form_content.isEnabled() is True
        assert ed_ready.ocr_progress_frame.isHidden() is True
        assert ed_ready.last_name_ed.text() == "ROSSI"
        assert dlg.btn_save_slot.isEnabled() is True
        assert dlg.btn_submit_pms.isEnabled() is True
        assert dlg._ocr_poll_timer.isActive() is False

        # 4. In stato FAILED: mostra sia "Riprova OCR" (classic) sia "Estrai con AI" (ai)
        state["ocr_status"] = "FAILED"
        dlg._load_session_into_editor(_build_session())
        ed_fail = dlg._guest_editors[1]
        assert ed_fail.btn_retry_ocr is not None
        assert "Riprova OCR" in ed_fail.btn_retry_ocr.text()
        assert ed_fail.btn_extract_ai is not None
        assert "AI" in ed_fail.btn_extract_ai.text()
        ed_fail.btn_retry_ocr.click()
        assert state["retry_modes"] == ["classic"]
        assert dlg._guest_editors[1].is_processing() is True

        # Verifica anche il pulsante 1-click "Migliora con AI" su uno slot già pronto da OCR classico
        state["ocr_status"] = "READY"
        dlg._load_session_into_editor(_build_session())
        ed_classic = dlg._guest_editors[1]
        assert ed_classic.btn_extract_ai is not None
        assert ed_classic.btn_extract_ai.isEnabled() is True
        ed_classic.btn_extract_ai.click()
        assert state["retry_modes"] == ["classic", "ai"]
        assert dlg._guest_editors[1].is_processing() is True

        # 5. Selettore live Modello AI: sceglie qwen2.5vl:3b (non installato -> "Scarica e Attiva"), poi switch diretto a 7b ("Usa Modello")
        idx_3b = dlg.model_combo.findData("qwen2.5vl:3b")
        assert idx_3b >= 0
        dlg.model_combo.setCurrentIndex(idx_3b)
        assert "Scarica" in dlg.btn_apply_model.text()
        dlg.btn_apply_model.click()
        assert len(state["pull_calls"]) == 1
        assert state["pull_calls"][0]["model"] == "qwen2.5vl:3b"
        assert "qwen2.5vl:3b" in dlg.gpu_status_label.text()

        idx_7b = dlg.model_combo.findData("qwen2.5vl:7b")
        dlg.model_combo.setCurrentIndex(idx_7b)
        assert dlg.btn_apply_model.text() == "Usa Modello"
        dlg.timeout_spin.setValue(150)
        dlg.btn_apply_model.click()
        assert len(state["config_updates"]) == 1
        assert state["config_updates"][0]["vlm_model"] == "qwen2.5vl:7b"
        assert state["config_updates"][0]["timeout_seconds"] == 150.0
    finally:
        dlg.close()
        assert dlg._ocr_poll_timer.isActive() is False
        assert dlg._pull_poll_timer.isActive() is False


def test_checkin_desktop_delete_purge_sessions_and_responsive_geometry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica il dimensionamento responsivo entro lo schermo disponibile e i pulsanti `Elimina Sessione` / `Svuota Coda` (`test_checkin_desktop_delete_purge_sessions_and_responsive_geometry`)."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QGuiApplication
    from PyQt6.QtWidgets import QMessageBox

    _ensure_qapp()
    monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *_a, **_k: QMessageBox.StandardButton.Ok)

    sessions_store: list[dict[str, Any]] = [
        {
            "id": "sess-a",
            "room_number": "101",
            "room_type_label": "DOUBLE",
            "arrival_date": "2026-12-02",
            "departure_date": "2026-12-04",
            "main_guest_name": "ROSSI MARIO",
            "status": "DRAFT",
            "guarantee_media": [],
            "active_media_count": 1,
            "active_media_bytes": 50000,
            "guests": [{"id": "g-a", "slot_index": 1, "guest_type": "SINGLE_GUEST", "ocr_status": "READY", "data": {}, "media": []}],
        },
        {
            "id": "sess-b",
            "room_number": "102",
            "room_type_label": "SINGLE",
            "arrival_date": "2026-12-02",
            "departure_date": "2026-12-03",
            "main_guest_name": "BIANCHI LUCA",
            "status": "SYNCED_TO_PMS",
            "guarantee_media": [],
            "active_media_count": 0,
            "active_media_bytes": 0,
            "guests": [{"id": "g-b", "slot_index": 1, "guest_type": "SINGLE_GUEST", "ocr_status": "PENDING", "data": {}, "media": []}],
        },
    ]
    deleted_ids: list[str] = []
    purge_bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        """Simula gli endpoint REST `/api/v1/checkin/config` e `/models/warmup` per il widget Impostazioni AI (`handler`).

        Args:
            request (httpx.Request): Richiesta HTTP intercettata.

        Returns:
            httpx.Response: Risposta JSON simulata del Server.
        """
        p = request.url.path
        if p == "/api/v1/checkin/status":
            return httpx.Response(200, json={"ok": True, "ollama_reachable": False, "vlm_model_available": False, "vlm_model": "qwen3-vl:2b-instruct"})
        if p in ("/api/v1/checkin/lookups/documents", "/api/v1/checkin/lookups/countries"):
            return httpx.Response(200, json={"ok": True, "items": []})
        if p == "/api/v1/checkin/sessions" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "items": list(sessions_store)})
        if p.startswith("/api/v1/checkin/sessions/") and request.method == "GET":
            sid = p.rsplit("/", 1)[-1]
            found = next((s for s in sessions_store if s["id"] == sid), None)
            return httpx.Response(200, json={"ok": True, "session": found}) if found else httpx.Response(404)
        if p.startswith("/api/v1/checkin/sessions/") and request.method == "DELETE":
            sid = p.rsplit("/", 1)[-1]
            deleted_ids.append(sid)
            sessions_store[:] = [s for s in sessions_store if s["id"] != sid]
            return httpx.Response(200, json={"ok": True, "session_id": sid, "deleted": True, "deleted_files": 1, "freed_bytes": 50000})
        if p == "/api/v1/checkin/sessions/purge" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            purge_bodies.append(body)
            cnt = len(sessions_store)
            sessions_store.clear()
            return httpx.Response(200, json={"ok": True, "deleted_sessions": cnt, "deleted_files": 0, "freed_bytes": 0})
        return httpx.Response(404)

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )
    dlg = CheckinDesktopDialog(client=reg.checkin)
    try:
        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            assert dlg.height() <= avail.height()
            assert dlg.width() <= avail.width()
        assert bool(dlg.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint)
        assert dlg.queue_table.rowCount() == 2
        assert dlg.queue_table.columnCount() == 2
        assert dlg.queue_table.horizontalHeaderItem(0).text() == "Camera"
        assert dlg.queue_table.horizontalHeaderItem(1).text() == "Inserito nel PMS"
        assert dlg.queue_table.item(0, 0).text() == "101"
        assert dlg.queue_table.item(0, 1).text() == "Non inserito"
        assert dlg.queue_table.item(1, 0).text() == "102"
        assert "Inserito nel PMS" in dlg.queue_table.item(1, 1).text()
        # Il pannello laterale Coda non deve mai mostrare il nome del prenotante
        for r in range(dlg.queue_table.rowCount()):
            for c in range(dlg.queue_table.columnCount()):
                cell_txt = dlg.queue_table.item(r, c).text()
                assert "ROSSI" not in cell_txt and "BIANCHI" not in cell_txt
        assert dlg.btn_delete_session.isEnabled() is True
        assert dlg.btn_purge_sessions.isEnabled() is True

        # Elimina la prima sessione selezionata
        dlg.btn_delete_session.click()
        assert deleted_ids == ["sess-a"]
        assert dlg.queue_table.rowCount() == 1

        # Svuota il resto della coda
        dlg.btn_purge_sessions.click()
        assert purge_bodies and purge_bodies[0].get("delete_all") is True
        assert dlg.queue_table.rowCount() == 0
        assert dlg.btn_delete_session.isEnabled() is False
        assert dlg.btn_purge_sessions.isEnabled() is False
    finally:
        dlg.close()


def test_checkin_ai_settings_widget_ctx_per_model_keep_alive_and_flash_attention() -> None:
    """Verifica il pannello Impostazioni `CheckinAiSettingsWidget` (context window per modello, `keep_alive=-1`, Flash Attention=1, KV Cache, resize VLM e warmup)."""
    from ui.settings.checkin_ai_widget import CheckinAiSettingsWidget

    _ensure_qapp()
    saved_payloads: list[dict[str, Any]] = []
    warmup_payloads: list[dict[str, Any]] = []

    cfg_state: dict[str, Any] = {
        "ocr_enabled": True,
        "ollama_base_url": "http://127.0.0.1:11434",
        "vlm_model": "qwen2.5vl:7b",
        "timeout_seconds": 120.0,
        "num_ctx": 8192,
        "vlm_model_num_ctx": {
            "qwen2.5vl:7b": 8192,
            "qwen3-vl:2b-instruct": 3072,
        },
        "keep_alive": -1,
        "ollama_flash_attention": True,
        "ollama_kv_cache_type": "q8_0",
        "ollama_num_parallel": 1,
        "ollama_max_loaded_models": 1,
        "warmup_on_startup": True,
        "ollama_autostart_on_startup": True,
        "vlm_max_image_dimension": 1280,
    }

    def handler(request: httpx.Request) -> httpx.Response:
        """Simula gli endpoint REST `/api/v1/checkin/config` e `/models/warmup` per il widget Impostazioni AI (`handler`).

        Args:
            request (httpx.Request): Richiesta HTTP intercettata.

        Returns:
            httpx.Response: Risposta JSON simulata del Server.
        """
        p = request.url.path
        if p == "/api/v1/checkin/config" and request.method == "GET":
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "config": dict(cfg_state),
                    "is_local_ollama": True,
                    "ollama_reachable": True,
                    "vlm_model_available": True,
                    "available_models": ["qwen2.5vl:7b", "qwen3-vl:2b-instruct"],
                    "recommended_models": [
                        {"id": "qwen3-vl:2b-instruct", "label": "qwen3-vl:2b-instruct"},
                        {"id": "qwen2.5vl:7b", "label": "qwen2.5vl:7b"},
                    ],
                },
            )
        if p == "/api/v1/checkin/config" and request.method == "PUT":
            body = json.loads(request.content.decode("utf-8"))
            saved_payloads.append(body)
            cfg_state.update(body)
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "config": dict(cfg_state),
                    "ollama_reachable": True,
                    "vlm_model_available": True,
                },
            )
        if p == "/api/v1/checkin/models/warmup" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            warmup_payloads.append(body)
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "warmed_up": True,
                    "model": body.get("model") or cfg_state["vlm_model"],
                    "num_ctx": body.get("num_ctx") or cfg_state["num_ctx"],
                    "keep_alive": body.get("keep_alive", -1),
                    "load_ms": 210.0,
                },
            )
        return httpx.Response(404, json={"detail": "Not Found"})

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )
    widget = CheckinAiSettingsWidget(client=reg.checkin)
    try:
        # 1. Valori iniziali caricati dal Server
        assert widget.num_ctx_spin.value() == 8192
        assert widget._selected_keep_alive_value() == -1
        assert widget.flash_attention_cb.isChecked() is True
        assert widget.kv_cache_combo.currentData() == "q8_0"
        assert widget.vlm_img_dim_spin.value() == 1280
        assert widget.warmup_startup_cb.isChecked() is True
        assert "OLLAMA_FLASH_ATTENTION=1" in widget.env_preview_label.text()
        assert "OLLAMA_KEEP_ALIVE=-1" in widget.env_preview_label.text()

        # 2. Cambio modello verso qwen3-vl:2b-instruct -> carica automaticamente num_ctx=3072!
        idx_2b = widget.model_combo.findData("qwen3-vl:2b-instruct")
        assert idx_2b >= 0
        widget.model_combo.setCurrentIndex(idx_2b)
        assert widget.num_ctx_spin.value() == 3072

        # 3. Modifica context window a 4096 e lato max foto a 1024 px -> salva sul Server
        widget.num_ctx_spin.setValue(4096)
        widget.vlm_img_dim_spin.setValue(1024)
        assert widget.save_config() is True
        assert len(saved_payloads) == 1
        sent = saved_payloads[0]
        assert sent["vlm_model"] == "qwen3-vl:2b-instruct"
        assert sent["num_ctx"] == 4096
        assert sent["vlm_model_num_ctx"]["qwen3-vl:2b-instruct"] == 4096
        assert sent["vlm_model_num_ctx"]["qwen2.5vl:7b"] == 8192
        assert sent["keep_alive"] == -1
        assert sent["ollama_flash_attention"] is True
        assert sent["ollama_kv_cache_type"] == "q8_0"
        assert sent["vlm_max_image_dimension"] == 1024
        assert sent["warmup_on_startup"] is True

        # 4. Warmup diretto client HTTP
        wu_res = reg.checkin.warmup_model(
            model="qwen3-vl:2b-instruct",
            num_ctx=4096,
            keep_alive=-1,
            restart_ollama=True,
            apply_runtime_env=True,
        )
        assert wu_res["ok"] is True
        assert warmup_payloads[0]["restart_ollama"] is True
        assert warmup_payloads[0]["keep_alive"] == -1
    finally:
        widget.shutdown()
        widget.close()


def test_checkin_desktop_auth_form_viewer_and_mobile_pms_toggle() -> None:
    """Verifica toggle `Invio diretto PMS da iPad`, visualizzazione Modulo Firmato nel PhotoViewer e nuovi metodi HTTP Client."""
    _ensure_qapp()
    config_updates: list[dict[str, Any]] = []
    submit_payloads: list[dict[str, Any]] = []

    sample_sess = {
        "id": "sess-af-1",
        "room_number": "204",
        "room_type_label": "Matrimoniale",
        "arrival_date": "2026-12-06",
        "departure_date": "2026-12-08",
        "main_guest_name": "Mario Rossi",
        "pms_reservation_code": "24804",
        "status": "QUEUED_FOR_PC",
        "is_group_reservation": False,
        "guarantee_type": "CREDIT_CARD_PHOTOS",
        "guarantee_synced": False,
        "guarantee_meta": {
            "guarantee_mode": "CREDIT_CARD",
            "card_last4": "0366",
            "car_option": "1 Auto",
            "auth_form_signed": True,
        },
        "has_auth_form_signed": True,
        "auth_form_synced": False,
        "auth_form_media_id": "med-af-1",
        "auth_form_media": [
            {
                "id": "med-af-1",
                "media_role": "AUTH_FORM_SIGNED",
                "mime_type": "image/png",
                "width": 4,
                "height": 4,
                "file_size_bytes": 1200,
            }
        ],
        "guarantee_media": [],
        "guests": [
            {
                "id": "g-1",
                "slot_index": 1,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "READY",
                "data": {"first_name": "MARIO", "last_name": "ROSSI"},
                "field_confidence": {},
                "warnings": [],
                "media": [],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/checkin/status":
            return httpx.Response(200, json={
                "ok": True,
                "ollama_reachable": False,
                "vlm_model_available": False,
                "vlm_model": "qwen2.5vl:7b",
                "allow_mobile_direct_pms_submit": True,
                "checkin_url": "http://192.168.1.50:27400/checkin",
            })
        if path == "/api/v1/checkin/config" and request.method == "PUT":
            body = json.loads(request.content.decode("utf-8"))
            config_updates.append(body)
            return httpx.Response(200, json={"ok": True, **body})
        if path == "/api/v1/checkin/lookups/documents":
            return httpx.Response(200, json={"ok": True, "items": []})
        if path == "/api/v1/checkin/lookups/countries":
            return httpx.Response(200, json={"ok": True, "items": []})
        if path == "/api/v1/checkin/sessions" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "items": [sample_sess]})
        if path == "/api/v1/checkin/sessions/sess-af-1" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "session": sample_sess})
        if path == "/api/v1/checkin/media/med-af-1":
            return httpx.Response(200, content=_tiny_png_bytes(), headers={"Content-Type": "image/png"})
        if path == "/api/v1/checkin/sessions/sess-af-1/auth-form/prefill":
            return httpx.Response(200, json={"ok": True, "prefill": {"language": "it", "fields": {"name": "MARIO"}}})
        if path == "/api/v1/checkin/sessions/sess-af-1/guarantee/meta":
            return httpx.Response(200, json={"ok": True, "session": sample_sess, "card_data": None})
        if path == "/api/v1/checkin/sessions/sess-af-1/guarantee/ocr":
            return httpx.Response(200, json={"ok": True, "session": sample_sess, "card_data": {"card_last4": "0366"}})
        if path == "/api/v1/checkin/sessions/sess-af-1/submit-pms":
            submit_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"ok": True, "session": sample_sess, "message": "OK", "attachments": {"uploaded": 1, "skipped": 0}})
        return httpx.Response(404, json={"detail": "Not Found"})

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )
    dlg = CheckinDesktopDialog(client=reg.checkin, autoload=True)
    try:
        assert dlg.allow_mobile_pms_cb.isChecked() is True
        dlg.allow_mobile_pms_cb.setChecked(False)
        assert config_updates and config_updates[-1]["allow_mobile_direct_pms_submit"] is False

        assert "Modulo: Firmato ✓" in dlg.session_header_lbl.text()
        assert "Carta ****0366" in dlg.session_header_lbl.text()
        assert dlg.photo_viewer.media_list.count() == 1
        assert "Modulo Autorizzazione Firmato" in dlg.photo_viewer.media_list.item(0).text()

        # Nuovi metodi Client HTTP
        pf = reg.checkin.get_auth_form_prefill("sess-af-1")
        assert pf["fields"]["name"] == "MARIO"
        reg.checkin.update_guarantee_meta("sess-af-1", {"car_option": "1 Auto"})
        ocr_res = reg.checkin.retry_card_ocr("sess-af-1", ocr_mode="classic")
        assert ocr_res["card_data"]["card_last4"] == "0366"
        reg.checkin.submit_to_pms("sess-af-1", upload_auth_form=True)
        assert submit_payloads[-1]["upload_auth_form"] is True
    finally:
        dlg.close()


def test_checkin_desktop_partial_submit_preserves_doc_id_and_shows_422_field_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica invio parziale (1/2 ospiti compilati senza AttributeError), preservazione `document_id` con fallback doc types e visualizzazione dettagli errori HTTP 422 (`test_checkin_desktop_partial_submit_preserves_doc_id_and_shows_422_field_errors`)."""
    from PyQt6.QtWidgets import QMessageBox

    _ensure_qapp()
    question_calls: list[str] = []
    critical_calls: list[str] = []
    patched_payloads: list[dict[str, Any]] = []

    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda _p, _t, txt, *_a, **_k: (question_calls.append(str(txt)), QMessageBox.StandardButton.Yes)[1],
    )
    monkeypatch.setattr(
        QMessageBox,
        "critical",
        lambda _p, _t, txt, *_a, **_k: (critical_calls.append(str(txt)), QMessageBox.StandardButton.Ok)[1],
    )

    sess_006 = {
        "id": "sess-006",
        "room_number": "006",
        "room_type_label": "DOUBLE",
        "arrival_date": "2026-12-04",
        "departure_date": "2026-12-06",
        "main_guest_name": "MULLER HANS",
        "status": "QUEUED_FOR_PC",
        "guarantee_media": [],
        "active_media_count": 0,
        "active_media_bytes": 0,
        "guests": [
            {
                "id": "g-1",
                "slot_index": 1,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "READY",
                "data": {
                    "guest_type": "SINGLE_GUEST",
                    "last_name": "MULLER",
                    "first_name": "HANS",
                    "gender": "MALE",
                    "birth_date": "1985-04-12",
                    "birth_address": {"country_id": "c-de", "country_iso": "DE", "country_name": "Germania"},
                    "residence_address": {"country_id": "c-de", "country_iso": "DE", "country_name": "Germania"},
                    "citizenship_country_id": "c-de",
                    "citizenship_iso": "DE",
                    "citizenship_name": "Germania",
                    "document": {
                        "document_id": "d-pas",
                        "document_ps_code": "PASOR",
                        "document_label": "Passaporto",
                        "number": "C01X00T47",
                        "expiration_date": "2031-04-12",
                        "issue_country_id": "c-de",
                        "issue_country_iso": "DE",
                        "issue_country_name": "Germania",
                    },
                },
                "media": [],
            },
            {
                "id": "g-2",
                "slot_index": 2,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "PENDING",
                "data": {},
                "media": [],
            },
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        """Simula lookup vuoti + patch slot + HTTP 422 con elenco `errors` dettagliato (`handler`).

        Args:
            request (httpx.Request): Richiesta HTTP intercettata.

        Returns:
            httpx.Response: Risposta JSON simulata del Server.
        """
        p = request.url.path
        if p == "/api/v1/checkin/status":
            return httpx.Response(200, json={"ok": True, "ollama_reachable": False, "vlm_model_available": False})
        if p in ("/api/v1/checkin/lookups/documents", "/api/v1/checkin/lookups/countries"):
            # Cataloghi vuoti per verificare che _FALLBACK_DOC_TYPES non cancelli document_id='d-pas'
            return httpx.Response(200, json={"ok": True, "items": []})
        if p == "/api/v1/checkin/sessions" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "items": [sess_006]})
        if p == "/api/v1/checkin/sessions/sess-006" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "session": sess_006})
        if p.startswith("/api/v1/checkin/sessions/sess-006/guests/") and request.method == "PATCH":
            patched_payloads.append(json.loads(request.content.decode("utf-8")))
            return httpx.Response(200, json={"ok": True, "session": sess_006})
        if p == "/api/v1/checkin/sessions/sess-006/submit-pms" and request.method == "POST":
            return httpx.Response(
                422,
                json={
                    "error_code": "PS-CHK-005",
                    "message": "Impossibile inviare a TeamSystem: completare i campi obbligatori.",
                    "details": {
                        "errors": ["Ospite 1: Genere obbligatorio (M/F)."],
                    },
                },
            )
        return httpx.Response(404)

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )
    dlg = CheckinDesktopDialog(client=reg.checkin)
    try:
        # 1. Invio parziale 1 su 2 -> deve chiedere conferma SENZA crash AttributeError e preservare document_id='d-pas'
        dlg._submit_current_session_to_pms()
        assert len(question_calls) == 1
        assert "1 ospite/i su 2" in question_calls[0]
        assert patched_payloads[0]["data"]["document"]["document_id"] == "d-pas"
        # 2. L'errore HTTP 422 deve mostrare esplicitamente il dettaglio del campo mancante nel QMessageBox
        assert len(critical_calls) == 1
        assert "Ospite 1: Genere obbligatorio (M/F)." in critical_calls[0]
    finally:
        dlg.close()


def test_multi_ipad_pairing_dialog_and_desktop_lease_badges(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica gestione multi-iPad in `SmartphonePairingDialog` (lista, rinomina, revoca) e badge lease in `CheckinDesktopDialog`."""
    from PyQt6.QtWidgets import QInputDialog, QMessageBox

    _ensure_qapp()
    devices_state: list[dict[str, Any]] = [
        {
            "device_id": "dev_111",
            "label": "iPad Bancone 1",
            "platform": "iPadOS",
            "last_seen_at": "2026-12-06T12:00:00+00:00",
            "active": True,
            "active_lease": {"room_number": "204", "mode": "GUEST_SIGNING"},
        },
        {
            "device_id": "dev_222",
            "label": "iPad Bancone 2",
            "platform": "iPadOS",
            "last_seen_at": "2026-12-06T12:01:00+00:00",
            "active": True,
            "active_lease": None,
        },
    ]
    pair_payloads: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/checkin/status":
            return httpx.Response(200, json={"ollama_reachable": True, "vlm_model_available": True, "vlm_model": "qwen2.5vl:7b"})
        if path == "/api/v1/checkin/config":
            return httpx.Response(200, json={"ok": True, "config": {"vlm_model": "qwen2.5vl:7b"}})
        if path == "/api/v1/checkin/pair/code":
            body = json.loads(request.content.decode("utf-8"))
            pair_payloads.append(body)
            return httpx.Response(
                200,
                json={
                    "code": "ABCD-1234",
                    "pairing_url": "http://192.168.1.10:27400/checkin/pair?code=ABCD-1234",
                    "checkin_url": "http://192.168.1.10:27400/checkin",
                    "ttl_seconds": 300,
                    "device_label": body.get("device_label"),
                },
            )
        if path == "/api/v1/checkin/devices" and request.method == "GET":
            return httpx.Response(200, json={"ok": True, "items": list(devices_state)})
        if path == "/api/v1/checkin/devices/dev_222" and request.method == "PATCH":
            body = json.loads(request.content.decode("utf-8"))
            devices_state[1]["label"] = body["label"]
            return httpx.Response(200, json={"ok": True, "device": devices_state[1]})
        if path == "/api/v1/checkin/devices/dev_222" and request.method == "DELETE":
            devices_state.pop(1)
            return httpx.Response(200, json={"ok": True, "released_leases": 0})
        if path == "/api/v1/checkin/lookups/countries":
            return httpx.Response(200, json={"ok": True, "items": []})
        if path == "/api/v1/checkin/lookups/documents":
            return httpx.Response(200, json={"ok": True, "items": []})
        if path == "/api/v1/checkin/sessions":
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "items": [
                        {
                            "id": "sess-lease-1",
                            "room_number": "204",
                            "room_type_label": "Suite",
                            "main_guest_name": "ROSSI MARIO",
                            "pms_reservation_code": "PR-204",
                            "arrival_date": "2026-12-06",
                            "departure_date": "2026-12-08",
                            "status": "DRAFT",
                            "guests": [],
                            "media": [],
                            "guarantee_meta": {},
                            "active_lease": {
                                "device_id": "dev_111",
                                "device_label": "iPad Bancone 1",
                                "mode": "GUEST_SIGNING",
                            },
                        }
                    ],
                },
            )
        return httpx.Response(404, json={"detail": "Not Found"})

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )

    pair_dlg = SmartphonePairingDialog(client=reg.checkin)
    try:
        assert pair_dlg.devices_table.rowCount() == 2
        assert "Cam. 204 (In firma)" in pair_dlg.devices_table.item(0, 2).text()
        assert pair_payloads[-1].get("device_label")

        pair_dlg.devices_table.selectRow(1)
        monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_k: ("iPad Hall", True))
        pair_dlg._on_rename_device()
        assert pair_dlg.devices_table.item(1, 0).text() == "iPad Hall"

        pair_dlg.devices_table.selectRow(1)
        monkeypatch.setattr(QMessageBox, "question", lambda *_a, **_k: QMessageBox.StandardButton.Yes)
        pair_dlg._on_revoke_device()
        assert pair_dlg.devices_table.rowCount() == 1
    finally:
        pair_dlg.close()

    desk_dlg = CheckinDesktopDialog(client=reg.checkin, autoload=True)
    try:
        assert "In firma: iPad Bancone 1" in desk_dlg.queue_table.item(0, 1).text()
        assert "In firma su iPad Bancone 1" in desk_dlg.session_header_lbl.text()
    finally:
        desk_dlg.close()


def test_checkin_photo_viewer_large_preview_live_resize_and_fullscreen_dialog() -> None:
    """Verifica che l'anteprima documento occupi la colonna più ampia, si ridimensioni dinamicamente e apra la finestra ingrandita Fronte/Retro (`test_checkin_photo_viewer_large_preview_live_resize_and_fullscreen_dialog`)."""
    from PyQt6.QtGui import QImage
    from PyQt6.QtCore import QBuffer, QIODevice

    app = _ensure_qapp()

    def _make_doc_png(w: int, h: int) -> bytes:
        """Crea un PNG realistico di dimensioni `w x h` per testare il ridimensionamento del visualizzatore (`_make_doc_png`).

        Args:
            w (int): Larghezza in pixel.
            h (int): Altezza in pixel.

        Returns:
            bytes: Immagine PNG serializzata.
        """
        img = QImage(w, h, QImage.Format.Format_RGB32)
        img.fill(0xFFE2E8F0)
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        img.save(buf, "PNG")
        return bytes(buf.data())

    front_png = _make_doc_png(1200, 760)
    back_png = _make_doc_png(1200, 760)

    sess = {
        "id": "sess-big",
        "room_number": "108",
        "room_type_label": "DOUBLE",
        "arrival_date": "2026-12-04",
        "departure_date": "2026-12-06",
        "main_guest_name": "MATASSA DOMENICO",
        "expected_adults": 2,
        "expected_children": 0,
        "status": "QUEUED_FOR_PC",
        "guarantee_media": [],
        "guests": [
            {
                "id": "g-1",
                "slot_index": 1,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "READY",
                "data": {"last_name": "MATASSA", "first_name": "DOMENICO"},
                "media": [
                    {"id": "m-front", "media_role": "DOC_FRONT", "mime_type": "image/png", "width": 1200, "height": 760, "file_size_bytes": len(front_png), "slot_index": 1},
                    {"id": "m-back", "media_role": "DOC_BACK", "mime_type": "image/png", "width": 1200, "height": 760, "file_size_bytes": len(back_png), "slot_index": 1},
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        """Simula sessione e download fronte/retro ad alta risoluzione (`handler`).

        Args:
            request (httpx.Request): Richiesta HTTP intercettata.

        Returns:
            httpx.Response: Risposta HTTP simulata.
        """
        p = request.url.path
        if p == "/api/v1/checkin/status":
            return httpx.Response(200, json={"ok": True, "ollama_reachable": False, "vlm_model_available": False})
        if p in ("/api/v1/checkin/lookups/documents", "/api/v1/checkin/lookups/countries"):
            return httpx.Response(200, json={"ok": True, "items": []})
        if p == "/api/v1/checkin/sessions":
            return httpx.Response(200, json={"ok": True, "items": [sess]})
        if p == "/api/v1/checkin/sessions/sess-big":
            return httpx.Response(200, json={"ok": True, "session": sess})
        if p == "/api/v1/checkin/media/m-front":
            return httpx.Response(200, content=front_png, headers={"Content-Type": "image/png"})
        if p == "/api/v1/checkin/media/m-back":
            return httpx.Response(200, content=back_png, headers={"Content-Type": "image/png"})
        return httpx.Response(404)

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )
    dlg = CheckinDesktopDialog(client=reg.checkin)
    try:
        dlg.resize(1600, 900)
        dlg.show()
        app.processEvents()

        # 1. La colonna destra (foto) è la più ampia del dialogo
        sizes = dlg.main_splitter.sizes()
        assert len(sizes) == 3
        assert sizes[2] > sizes[0]
        assert sizes[2] >= 440

        # 2. L'anteprima si adatta alla reale larghezza del pannello (non resta bloccata a 260px)
        viewer = dlg.photo_viewer
        viewer._render_current_pixmap()
        pix = viewer.image_label.pixmap()
        assert pix is not None and not pix.isNull()
        assert pix.width() >= 400
        assert viewer.btn_zoom_fit.text() == "Adatta"
        assert viewer.btn_fullscreen.isEnabled()

        # 3. Zoom fino a 6x e aggiornamento etichetta percentuale
        w_fit = pix.width()
        viewer._adjust_zoom(1.5)
        pix_zoomed = viewer.image_label.pixmap()
        assert pix_zoomed is not None and pix_zoomed.width() > w_fit
        assert viewer.btn_zoom_fit.text() == "150%"

        # 4. Finestra ingrandita (FullscreenPhotoDialog) con navigazione Fronte <-> Retro
        fs = viewer.build_fullscreen_dialog()
        assert fs is not None
        try:
            assert "Documento — Fronte (1/2)" in fs.title_label.text()
            fs._step_item(1)
            assert "Documento — Retro (2/2)" in fs.title_label.text()
            fs._set_zoom(1.5)
            assert fs.btn_zoom_fit.text() == "150%"
        finally:
            fs.close()
    finally:
        dlg.close()


def test_guest_slot_editor_highlights_yellow_and_red_fields_and_clears_on_edit() -> None:
    """Verifica evidenziazione gialla (`auto_filled`/`MEDIUM`) e rossa (`LOW`) sui campi dell'editor con barra riepilogo e reset automatico su modifica (`test_guest_slot_editor_highlights_yellow_and_red_fields_and_clears_on_edit`)."""
    from features.checkin.ui.checkin_dialog import GuestSlotEditorWidget

    _ensure_qapp()
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, json={"ok": True, "items": []}))
    reg = ServiceClientRegistry(transports={"core_api": transport}, unified_base_url="http://test.local", api_token="tok")

    guest = {
        "slot_index": 1,
        "guest_type": "SINGLE_GUEST",
        "ocr_status": "NEEDS_REVIEW",
        "field_confidence": {
            "last_name": {"level": "HIGH", "source": "VLM", "auto_filled": False},
            "first_name": {"level": "LOW", "source": "MISSING", "note": "Nome non rilevato."},
            "gender": {
                "level": "MEDIUM",
                "source": "AUTO_FROM_FIRST_NAME",
                "auto_filled": True,
                "note": "Genere stimato dal nome: verificare.",
            },
        },
        "data": {
            "last_name": "ESPOSITO",
            "first_name": "",
            "gender": "MALE",
        },
    }
    saved_calls: list[bool] = []
    ed = GuestSlotEditorWidget(
        guest=guest,
        countries=[{"id": "c-it", "iso_code": "IT", "name_it": "Italia"}],
        doc_types=[{"id": "d-pat", "code_italian_ps": "PATEN", "name_it": "Patente"}],
        client=reg.checkin,
        on_confirm_and_save=lambda: saved_calls.append(True),
    )
    try:
        # Genere stimato -> crema tenue (#FFFBEB), Nome mancante -> rosa tenue (#FEF2F2), Cognome OK -> neutro
        assert ed.gender_cb.property("reviewHighlight") == "warn"
        assert "#FFFBEB" in ed.gender_cb.styleSheet()
        assert "Genere stimato" in ed.gender_cb.toolTip()
        assert ed.first_name_ed.property("reviewHighlight") == "low"
        assert "#FEF2F2" in ed.first_name_ed.styleSheet()
        assert not ed.last_name_ed.property("reviewHighlight")
        assert not ed.review_summary_frame.isHidden()
        assert "1 campo da verificare" in ed.review_summary_lbl.text()
        assert "1 da completare" in ed.review_summary_lbl.text()

        # Pulsante rapido 'Verifica OK · Salva Ospite' pulisce il crema e richiama il salvataggio ospite
        ed._handle_confirm_and_save_clicked()
        assert saved_calls == [True]
        assert ed.gender_cb.property("reviewHighlight") == ""
        assert ed.gender_cb.styleSheet() == ""
        assert ed.first_name_ed.property("reviewHighlight") == "low"
        assert not ed.review_summary_frame.isHidden()

        # Digitazione sul campo mancante rimuove automaticamente l'evidenziazione e nasconde il banner
        ed.first_name_ed.setText("GENNARO")
        ed.first_name_ed.textEdited.emit("GENNARO")
        assert ed.first_name_ed.property("reviewHighlight") == ""
        assert ed.first_name_ed.styleSheet() == ""
        assert ed.review_summary_frame.isHidden()

        # Vincolo zero cifre su Cognome e Nome nel widget Desktop PyQt6
        from PyQt6.QtGui import QValidator

        assert ed.last_name_ed.validator() is not None
        assert ed.first_name_ed.validator() is not None
        assert ed.last_name_ed.validator().validate("R0SSI", 0)[0] == QValidator.State.Invalid
        assert ed.first_name_ed.validator().validate("MARI0", 0)[0] == QValidator.State.Invalid
        assert ed.last_name_ed.validator().validate("D'ANGELO ROSSI", 0)[0] == QValidator.State.Acceptable
        assert ed.first_name_ed.validator().validate("MÜLLER", 0)[0] == QValidator.State.Acceptable
    finally:
        ed.close()


def test_checkin_dialogs_run_http_async_off_main_thread() -> None:
    """Verifica che `CheckinDesktopDialog`, `CheckinPhotoViewerWidget` e `SmartphonePairingDialog` eseguano le chiamate HTTP fuori dal thread UI Qt quando `_run_async=True` (`test_checkin_dialogs_run_http_async_off_main_thread`)."""
    import threading
    import time

    app = _ensure_qapp()
    main_tid = threading.get_ident()
    observed_threads: list[tuple[str, int]] = []
    sample_png = _tiny_png_bytes()

    sess = {
        "id": "sess-async-1",
        "room_number": "301",
        "room_type_label": "SUITE",
        "arrival_date": "2026-12-08",
        "departure_date": "2026-12-10",
        "main_guest_name": "VERDI GIUSEPPE",
        "status": "QUEUED_FOR_PC",
        "guarantee_media": [],
        "guests": [
            {
                "id": "g-a1",
                "slot_index": 1,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "READY",
                "data": {"last_name": "VERDI", "first_name": "GIUSEPPE"},
                "media": [
                    {
                        "id": "med-async-1",
                        "media_role": "DOC_FRONT",
                        "mime_type": "image/png",
                        "width": 4,
                        "height": 4,
                        "file_size_bytes": len(sample_png),
                    }
                ],
            }
        ],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        observed_threads.append((request.url.path, threading.get_ident()))
        p = request.url.path
        if p == "/api/v1/checkin/status":
            return httpx.Response(200, json={"ok": True, "ollama_reachable": True, "vlm_model_available": True, "vlm_model": "qwen2.5vl:7b"})
        if p == "/api/v1/checkin/pair/code":
            return httpx.Response(200, json={"code": "ASYN-1234", "pairing_url": "http://192.168.1.2:27400/checkin/pair?code=ASYN-1234", "checkin_url": "http://192.168.1.2:27400/checkin", "ttl_seconds": 300})
        if p == "/api/v1/checkin/devices":
            return httpx.Response(200, json={"ok": True, "items": [{"device_id": "d1", "label": "iPad Async", "platform": "iPadOS"}]})
        if p in ("/api/v1/checkin/lookups/documents", "/api/v1/checkin/lookups/countries"):
            return httpx.Response(200, json={"ok": True, "items": []})
        if p == "/api/v1/checkin/sessions":
            return httpx.Response(200, json={"ok": True, "items": [sess]})
        if p == "/api/v1/checkin/sessions/sess-async-1":
            return httpx.Response(200, json={"ok": True, "session": sess})
        if p == "/api/v1/checkin/media/med-async-1":
            return httpx.Response(200, content=sample_png, headers={"Content-Type": "image/png"})
        return httpx.Response(404)

    def _wait_until(predicate: Any, timeout_sec: float = 4.0) -> None:
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() < deadline:
            app.processEvents()
            if predicate():
                return
            time.sleep(0.01)
        assert predicate(), "Timeout attesa completamento worker asincroni Check-in"

    reg = ServiceClientRegistry(
        transports={"core_api": httpx.MockTransport(handler)},
        unified_base_url="http://test.local",
        api_token="tok",
    )

    assert CheckinDesktopDialog._run_async is True
    assert SmartphonePairingDialog._run_async is True
    assert CheckinPhotoViewerWidget._run_async is True

    pair_dlg = SmartphonePairingDialog(client=reg.checkin)
    try:
        _wait_until(lambda: pair_dlg.code_label.text() == "ASYN-1234" and pair_dlg.devices_table.rowCount() == 1)
    finally:
        pair_dlg.close()

    desk_dlg = CheckinDesktopDialog(client=reg.checkin)
    try:
        _wait_until(
            lambda: desk_dlg.queue_table.rowCount() == 1
            and desk_dlg.photo_viewer.btn_fullscreen.isEnabled()
            and "AI GPU OK" in desk_dlg.gpu_status_label.text()
        )
    finally:
        desk_dlg.close()

    assert observed_threads, "Attesa almeno una richiesta HTTP asincrona"
    assert all(tid != main_tid for _path, tid in observed_threads), f"Chiamata HTTP sul thread principale: {observed_threads}"


def test_desktop_multi_room_guarantee_picker_and_header_display(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica il selettore `MultiRoomGuaranteeDialog`, l'invio di `selected_rooms` via HTTP e la visualizzazione in testata (`test_desktop_multi_room_guarantee_picker_and_header_display`)."""
    from PyQt6.QtWidgets import QDialog
    from features.checkin.ui.checkin_dialog import MultiRoomGuaranteeDialog

    _ensure_qapp()

    # 1. Test unità su MultiRoomGuaranteeDialog (prenotazione singola + selezione camera in arrivo oggi + filtro)
    picker = MultiRoomGuaranteeDialog(
        current_room="201",
        selected_rooms=["201"],
        reservation_rooms=["201"],
        arrival_rooms=[
            {"room_number": "201", "main_guest_name": "HANS MULLER"},
            {"room_number": "205", "main_guest_name": "MARIO ROSSI"},
        ],
        hotel_rooms=["201", "205", "301", "Tutto il Gruppo"],
    )
    try:
        assert picker.get_selected_rooms() == ["201"]
        picker._checkboxes["205"].setChecked(True)
        picker._checkboxes["301"].setChecked(True)
        assert picker.get_selected_rooms() == ["201", "205", "301"]
        assert "Selezionate (3)" in picker.summary_lbl.text()

        # Filtro per nome ospite mantiene visibile 205 e le selezionate
        picker.search_ed.setText("rossi")
        assert picker._checkboxes["205"].isHidden() is False
    finally:
        picker.close()

    # 2. Test integrazione su CheckinDesktopDialog: intestazione + salvataggio via button `Camere garantite...`
    sess: dict[str, Any] = {
        "id": "sess-mr-1",
        "room_number": "201",
        "room_type_label": "DELUXE",
        "main_guest_name": "HANS MULLER",
        "pms_reservation_code": "26201",
        "arrival_date": "2026-12-11",
        "departure_date": "2026-12-13",
        "status": "DRAFT",
        "has_auth_form_signed": False,
        "guarantee_meta": {"selected_rooms": ["201", "205"], "guarantee_mode": "CREDIT_CARD"},
        "guests": [
            {
                "slot_index": 1,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "READY",
                "data": {"last_name": "MULLER", "first_name": "HANS"},
            }
        ],
        "guarantee_media": [],
        "auth_form_media": [],
    }
    saved_meta_patches: list[dict[str, Any]] = []

    class _FakeMultiRoomClient:
        """Client HTTP check-in fittizio per testare la selezione multi-camera Desktop (`_FakeMultiRoomClient`)."""

        def list_devices(self, **_kw: Any) -> list[dict[str, Any]]:
            return []

        def list_sessions(self, **_kw: Any) -> list[dict[str, Any]]:
            return [sess]

        def get_session(self, session_id: str, *, sync_pms_guests: bool = False) -> dict[str, Any]:
            return sess

        def get_status(self) -> dict[str, Any]:
            return {"ok": True, "ollama_reachable": False, "vlm_model_available": False, "vlm_model": ""}

        def lookup_documents(self) -> list[dict[str, Any]]:
            return []

        def lookup_countries(self, limit: int = 300) -> list[dict[str, Any]]:
            return []

        def get_auth_form_prefill(self, session_id: str) -> dict[str, Any]:
            return {
                "selected_rooms": list(sess["guarantee_meta"]["selected_rooms"]),
                "reservation_rooms": ["201"],
                "arrival_rooms": [{"room_number": "205", "main_guest_name": "MARIO ROSSI"}],
                "hotel_rooms": ["201", "205", "301", "Tutto il Gruppo"],
            }

        def update_guarantee_meta(self, session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
            saved_meta_patches.append(dict(payload))
            sess["guarantee_meta"]["selected_rooms"] = list(payload.get("selected_rooms") or [])
            return {"ok": True, "session": sess}

    monkeypatch.setattr(CheckinDesktopDialog, "_run_async", False)
    monkeypatch.setattr(MultiRoomGuaranteeDialog, "exec", lambda _self: QDialog.DialogCode.Accepted)
    orig_get = MultiRoomGuaranteeDialog.get_selected_rooms
    monkeypatch.setattr(MultiRoomGuaranteeDialog, "get_selected_rooms", lambda _self: ["201", "205", "301"])

    dlg = CheckinDesktopDialog(client=_FakeMultiRoomClient())  # type: ignore[arg-type]
    try:
        assert "Camere garantite: 201, 205" in dlg.session_header_lbl.text()
        assert dlg.btn_edit_rooms.isEnabled() is True
        assert "Camere garantite (2)" in dlg.btn_edit_rooms.text()

        dlg.btn_edit_rooms.click()
        assert saved_meta_patches == [{"selected_rooms": ["201", "205", "301"]}]
        assert "Camere garantite: 201, 205, 301" in dlg.session_header_lbl.text()

        # Verifica anche il banner di sessione coperta da altra camera
        sess["guarantee_meta"] = {"selected_rooms": ["205"], "covered_by_room": "201"}
        dlg._load_session_into_editor(sess)
        assert "Garanzia coperta da Cam. 201" in dlg.session_header_lbl.text()
    finally:
        monkeypatch.setattr(MultiRoomGuaranteeDialog, "get_selected_rooms", orig_get)
        dlg.close()





