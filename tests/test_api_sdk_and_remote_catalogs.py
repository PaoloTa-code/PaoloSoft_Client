"""Test di regressione per `api_sdk` (`_SdkHttpSession`, pooling condiviso, `source_location`) e `RemoteSystemSettingsDto` (`tests/test_api_sdk_and_remote_catalogs.py`)."""
from __future__ import annotations

import httpx
import pytest

from api_sdk.client import (
    PaoloSoftApiClient,
    _SdkHttpSession,
    get_shared_api_client,
    reset_shared_api_client,
)
from api_sdk.client_config import ServerProfile
from api_sdk.remote_catalogs import RemoteSystemSettingsDto
from core.exceptions import ServiceApiError


def test_remote_system_settings_dto_getattr_setattr_and_translations() -> None:
    """Verifica lettura/scrittura dinamica attributi e gestione dunder PEP 562 su `RemoteSystemSettingsDto` (`test_remote_system_settings_dto_getattr_setattr_and_translations`)."""
    dto = RemoteSystemSettingsDto.from_api_dict(
        {
            "id": 7,
            "pms_provider": "teamsystem",
            "pms_option_release_note_template": "Rilascio {expiration_date}",
            "translations": {
                "header_title": {"IT": "Preventivo", "EN": "Quote"},
            },
        }
    )

    assert dto.id == 7
    assert dto.pms_provider == "teamsystem"
    assert dto.non_existent_key is None
    assert dto.get_localized("header_title", "EN") == "Quote"
    assert dto.get_localized("header_title", "DE") == "Preventivo"

    dto.pms_provider = "teamsystem_v2"
    dto.custom_runtime_flag = True
    assert dto.raw["pms_provider"] == "teamsystem_v2"
    assert dto.raw["custom_runtime_flag"] is True
    assert dto.custom_runtime_flag is True

    with pytest.raises(AttributeError):
        _ = dto.__nonexistent_dunder__


def test_sdk_http_session_reuses_single_pool_and_preserves_remote_source_location() -> None:
    """Verifica che `_SdkHttpSession` riutilizzi un singolo `httpx.Client` tra timeout diversi e preservi `source_location` sugli errori API (`test_sdk_http_session_reuses_single_pool_and_preserves_remote_source_location`)."""
    seen_timeouts: list[object] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_timeouts.append(request.extensions.get("timeout"))
        if request.url.path == "/ok":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(
            500,
            json={
                "error_code": "PS-SRV-001",
                "message": "Errore interno simulato",
                "source_location": {
                    "file": "microservices/core_api/routers/system.py",
                    "line": 123,
                    "column": 5,
                },
            },
        )

    sess = _SdkHttpSession(
        "core_api",
        "http://test.local",
        api_token="tok-123",
        timeout=30.0,
        max_retries=0,
        transport=httpx.MockTransport(handler),
    )
    try:
        c1 = sess._client(5.0)
        c2 = sess._client(60.0)
        c3 = sess._client(180.0)
        assert c1 is c2 is c3

        assert sess.request("GET", "/ok", timeout=5.0) == {"ok": True}
        assert sess.request("GET", "/ok", timeout=90.0) == {"ok": True}
        assert sess._pooled_client is c1
        assert len(seen_timeouts) == 2

        with pytest.raises(ServiceApiError) as exc_info:
            sess.request("GET", "/boom", timeout=10.0)
        msg = str(exc_info.value)
        assert "microservices/core_api/routers/system.py:123:5" in msg
    finally:
        sess.close()
    assert sess._pooled_client is None


def test_shared_api_client_reuses_instance_and_resets_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica il singleton thread-safe `get_shared_api_client()` e la chiusura/ricreazione su `reset_shared_api_client()` (`test_shared_api_client_reuses_instance_and_resets_cleanly`)."""
    profile_a = ServerProfile(name="LAN A", server_url="http://192.168.1.10:27400", api_token="tokA", verify_tls=True)
    profile_b = ServerProfile(name="LAN B", server_url="http://192.168.1.20:27400", api_token="tokB", verify_tls=True)
    active = {"profile": profile_a}

    monkeypatch.setattr("api_sdk.client.get_active_server_profile", lambda: active["profile"])
    reset_shared_api_client()
    try:
        c1 = get_shared_api_client()
        c2 = get_shared_api_client()
        assert c1 is c2
        assert c1.base_url == "http://192.168.1.10:27400"

        # Cambio profilo server -> ricrea automaticamente il client condiviso
        active["profile"] = profile_b
        c3 = get_shared_api_client()
        assert c3 is not c1
        assert c3.base_url == "http://192.168.1.20:27400"

        # Reset esplicito -> nuovo client alla chiamata successiva
        reset_shared_api_client()
        c4 = get_shared_api_client()
        assert c4 is not c3

        # Supporto context manager su PaoloSoftApiClient
        with PaoloSoftApiClient(base_url="http://127.0.0.1:27400") as scoped:
            assert scoped.base_url == "http://127.0.0.1:27400"
    finally:
        reset_shared_api_client()


def test_bootstrap_http_payment_verification_lookup_parses_server_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica che l'adapter di verifica pagamenti registrato da `register_runtime_adapters()` interroghi `/api/v1/payments/verifications` senza kwarg obsoleti ed estragga il dizionario `verification` dalla busta JSON del Server (`test_bootstrap_http_payment_verification_lookup_parses_server_envelope`).

    Args:
        monkeypatch (pytest.MonkeyPatch): Fixture pytest per sostituire temporaneamente il client SDK condiviso.
    """
    from services.contracts.payments import get_payment_verification
    from ui.shell.bootstrap import register_runtime_adapters

    seen_queries: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/payments/verifications"
        params = dict(request.url.params)
        seen_queries.append(params)
        assert "limit" not in params
        if params.get("document_hash") == "C2026-0001":
            return httpx.Response(
                200,
                json={
                    "found": True,
                    "verification": {
                        "status": "PAID",
                        "paid_amount": 150.0,
                        "document_hash": "C2026-0001",
                    },
                },
            )
        return httpx.Response(200, json={"found": False, "verification": None})

    transport = httpx.MockTransport(handler)
    client = PaoloSoftApiClient(
        base_url="http://test.local",
        api_token="tok",
        transports={"payments": transport},
    )
    register_runtime_adapters()
    monkeypatch.setattr("api_sdk.client.get_shared_api_client", lambda: client)
    try:
        found = get_payment_verification(document_hash="C2026-0001")
        assert isinstance(found, dict)
        assert found["status"] == "PAID"
        assert found["paid_amount"] == 150.0

        missing = get_payment_verification(document_hash="C2026-9999")
        assert missing is None
        assert len(seen_queries) == 2
    finally:
        client.close()
