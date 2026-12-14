"""Test Client UI, remote_mapper e HTTP SDK per Anagrafiche Avanzate, Fatturazione diretta in preview, Prenotante != Ospite, Tag e PA (`tests/test_pms_advanced_parties_and_billing_ui.py`).

Verifica su **prenotazioni camere alberghiere ordinarie** (oltre a miste/opzioni):
- Idratazione `pms_metadata` in `build_thin_client_pms_reservation_request` (sia dal documento sia da `source_quote` in conversione Opzione -> Conferma).
- Dati di Fatturazione direttamente visibili nella preview di `PmsInsertDialog` senza accordion nascosto,
  rimozione UI di Voucher e Segmento di Mercato, divulgazione progressiva per PA e registro operativo.
- Caricamento live `refresh_pms_reservation_metadata()` (Tag multi-selezione).
- Ricerca live anagrafiche `search_pms_customer_for_role("COMPANY")` con collegamento ID e precompilazione automatica dati di fatturazione,
  e scollegamento ID su modifica manuale del nome.
- Validazione inline live + controllo pre-invio (ospite separato, codice SDI invalido) e assemblaggio completo
  `PmsReservationRequest` in `start_insertion()` preservando la Modalità Assistita (`auto_confirm_deposit=False`).
- Client HTTP `PmsServiceClient.get_reservation_metadata()`, `search_customers()`, `insert_reservation()`.
"""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QMessageBox

from features.quotes.remote_mapper import build_thin_client_pms_reservation_request
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
from microservices.clients.pms_client import PmsServiceClient
from services.contracts.pms import (
    PmsBillingInfo,
    PmsInsertionResult,
    PmsReservationRequest,
    PmsRoomReservationItem,
)

_QAPP_REF: Optional[QApplication] = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza condivisa `QApplication` per i test PyQt6 (`_ensure_qapp`)."""
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


@pytest.fixture(autouse=True)
def _sync_pms_dialog(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disattiva worker async, popup modali bloccanti e template remoti nei test UI (`_sync_pms_dialog`)."""
    monkeypatch.setattr(PmsInsertDialog, "_run_async", False)
    monkeypatch.setattr(PmsInsertDialog, "_load_option_release_note_template", staticmethod(lambda: ""))
    monkeypatch.setattr(QMessageBox, "information", lambda *_a, **_k: QMessageBox.StandardButton.Ok)


class _StubAdvancedPmsService:
    """Stub servizio PMS completo di metadati, ricerca clienti live e cattura `PmsReservationRequest`."""

    provider_name = "TeamSystem Test"

    def __init__(self) -> None:
        self.captured: list[PmsReservationRequest] = []
        self.metadata_calls: int = 0
        self.search_calls: list[dict[str, Any]] = []

    def as_pms_client(self, **_kwargs: Any) -> "_StubAdvancedPmsService":
        return self

    def get_payment_methods(self, **_kwargs: Any) -> list[dict[str, Any]]:
        return []

    def get_reservation_metadata(self, **_kwargs: Any) -> dict[str, Any]:
        self.metadata_calls += 1
        return {
            "ok": True,
            "source": "live",
            "market_segments": [
                {"id": "seg-corp", "name": "Corporate", "color": "#2563eb", "order": 1},
                {"id": "seg-leis", "name": "Leisure", "color": "#10b981", "order": 2},
            ],
            "tags": [
                {"id": "tag-vip", "label": "VIP", "color": "#f59e0b", "order": 1},
                {"id": "tag-direct", "label": "Diretto", "color": "#0284c7", "order": 2},
            ],
            "warning": None,
        }

    def search_customers(
        self,
        query: str,
        *,
        customer_type: Optional[str] = None,
        limit: int = 15,
        **_kwargs: Any,
    ) -> dict[str, Any]:
        self.search_calls.append({"query": query, "customer_type": customer_type, "limit": limit})
        if customer_type == "COMPANY":
            return {
                "ok": True,
                "source": "live",
                "customers": [
                    {
                        "id": "cust-acme-1",
                        "type": "COMPANY",
                        "name": "Acme S.r.l.",
                        "vat_number": "IT01234567890",
                        "fiscal_code": "01234567890",
                        "sdi_code": "M5UXCR1",
                        "pec_email": "acme@pec.it",
                        "email": "fatture@acme.it",
                        "phone": "+3902123456",
                        "iata_code": "",
                        "address": "Via Roma 10",
                        "postal_code": "20121",
                        "city": "Milano",
                        "province": "MI",
                        "country_iso": "IT",
                        "split_payment": True,
                        "physical_person": False,
                        "default_fiscal_type": "INVOICE",
                    }
                ],
                "warning": None,
            }
        return {"ok": True, "source": "live", "customers": [], "warning": None}

    def insert_reservation(
        self,
        request: PmsReservationRequest,
        progress_cb: Optional[Any] = None,
    ) -> PmsInsertionResult:
        _ = progress_cb
        self.captured.append(request)
        return PmsInsertionResult(success=True, message="OK", pms_reference="2026/950")


def _make_regular_room_request(**overrides: Any) -> PmsReservationRequest:
    """Costruisce una `PmsReservationRequest` di camere alberghiere ordinarie senza sale meeting."""
    rm = PmsRoomReservationItem(
        room_name="Matrimoniale Standard",
        rate_plan_name="Tariffa Base",
        board_basis_name="BB",
        check_in=date(2026, 9, 10),
        check_out=date(2026, 9, 12),
        adults=2,
        children=0,
        infants=0,
        quantity=1,
        list_total_price=320.0,
        agreed_total_price=300.0,
        pms_room_code="STD_MAT",
    )
    defaults: dict[str, Any] = {
        "document_id": 88,
        "document_hash": "RM-UI-01",
        "source_quote_hash": None,
        "first_name": "Mario",
        "last_name": "Rossi",
        "email": "mario@example.it",
        "phone": "+393330001111",
        "check_in": date(2026, 9, 10),
        "check_out": date(2026, 9, 12),
        "rate_plan_name": "Tariffa Base",
        "reservation_note": "Soggiorno standard",
        "rooms": (rm,),
        "meetings": (),
    }
    defaults.update(overrides)
    return PmsReservationRequest(**defaults)


# ---------------------------------------------------------------------------
# 1. Idratazione pms_metadata su remote_mapper (documento e Opzione -> Conferma)
# ---------------------------------------------------------------------------

def test_remote_mapper_hydrates_pms_metadata_on_quote_and_confirmation_conversion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica che `build_thin_client_pms_reservation_request` ripristini `pms_metadata` dal preventivo sorgente in conversione Opzione -> Conferma."""
    from features.quotes import remote_mapper as rm_mod
    from services.contracts import payments as pay_mod

    monkeypatch.setattr(rm_mod.CatalogHttpCache, "get_items", lambda _k: [])
    monkeypatch.setattr(pay_mod, "get_payment_verification", lambda **_kw: None)

    fake_settings = SimpleNamespace(
        payment_gateway_provider="teya",
        pms_reservation_note_template="",
        pms_quote_note_template="",
        pms_option_release_note_template="",
        pms_stay_note_template="",
        pms_cleaning_note_template="",
        pms_meal_note_template="",
    )

    source_quote_payload: dict[str, Any] = {
        "id": 10,
        "kind": "Q",
        "hash_id": "OPT-SRC-1",
        "pms_inserted_at": "2026-08-01T10:00:00Z",
        "pms_insertion_notes": "Codice PMS: 2026/100",
        "pms_metadata": {
            "company_id": "cust-acme-1",
            "company_name": "Acme S.r.l.",
            "agency_name": "Viaggi Italia",
            "agency_iata_code": "12345678",
            "booker_differs_from_guest": True,
            "main_guest_first_name": "Luca",
            "main_guest_last_name": "Bianchi",
            "billing_info": {
                "target": "COMPANY",
                "name": "Acme S.r.l.",
                "vat_number": "IT01234567890",
                "sdi_code": "M5UXCR1",
                "pec_email": "acme@pec.it",
            },
            "fiscal_type_for_advances": "INVOICE",
            "market_segment_id": "seg-corp",
            "tags_ids": ["tag-vip"],
            "voucher": "VCH-OPT-1",
            "pa_cig": "Z112233445",
        },
    }

    fake_sdk = MagicMock()
    fake_sdk.core.get_quote_by_hash.return_value = source_quote_payload

    confirmation_payload: dict[str, Any] = {
        "id": 20,
        "kind": "C",
        "hash_id": "CNF-20",
        "source_quote_hash": "OPT-SRC-1",
        "language": "IT",
        "guest_name": {"first_name": "Mario", "last_name": "Rossi", "email": "mario@test.it", "phone": "+39333"},
        "stay_period": {"check_in": "2026-09-10", "check_out": "2026-09-12", "nights": 2},
        "party_composition": {"adults": 2, "children": 0, "infants": 0},
        "rooms": [
            {
                "room_type_id": None,
                "board_basis_id": None,
                "quantity": 1,
                "unit_price": 150.0,
                "rate_type": "PER_NIGHT",
                "snapshot_room_name": "Matrimoniale Standard",
                "snapshot_board_name": "BB",
                "occupancy": {"adults": 2, "children": 0, "infants": 0},
            }
        ],
        "meetings": [],
        "supplements": [],
        "sections": [],
        "pms_metadata": None,
    }

    req = build_thin_client_pms_reservation_request(
        confirmation_payload,
        settings=fake_settings,
        sdk=fake_sdk,
    )
    assert req.convert_existing_option is True
    assert req.existing_pms_code == "2026" or req.existing_pms_code is not None
    assert req.company_id == "cust-acme-1"
    assert req.company_name == "Acme S.r.l."
    assert req.agency_name == "Viaggi Italia"
    assert req.agency_iata_code == "12345678"
    assert req.booker_differs_from_guest is True
    assert req.pms_main_guest_full_name == "Bianchi Luca"
    assert req.billing_info is not None and req.billing_info.sdi_code == "M5UXCR1"
    assert req.billing_info.default_fiscal_type is None
    # Tutela fiscale inderogabile: anche se il preventivo storico aveva INVOICE, viene normalizzato a NON_FISCAL
    assert req.fiscal_type_for_advances == "NON_FISCAL"
    assert req.market_segment_id == "seg-corp"
    assert req.tags_ids == ("tag-vip",)
    assert req.voucher == "VCH-OPT-1"
    assert req.pa_cig == "Z112233445"
    assert req.auto_confirm_deposit is False


# ---------------------------------------------------------------------------
# 2. PmsInsertDialog su prenotazione camere ordinarie
# ---------------------------------------------------------------------------

def test_pms_insert_dialog_regular_room_parties_billing_search_and_submission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica UI gestionale completa in `PmsInsertDialog`: fatturazione diretta in preview, rimozione Voucher/Segmento, ricerca live, validazione inline e invio."""
    _ensure_qapp()
    svc = _StubAdvancedPmsService()
    req = _make_regular_room_request()

    warnings_shown: list[str] = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda _p, _t, msg: (warnings_shown.append(str(msg)), QMessageBox.StandardButton.Ok)[1],
    )

    dlg = PmsInsertDialog(req, pms_service=svc)
    try:
        # 1. Dati di fatturazione direttamente visibili nella preview (nessun accordion nascosto),
        #    Voucher e Segmento/Mercato rimossi dalla UI, PA e registro tecnico collassati a riposo.
        assert not hasattr(dlg, "advanced_parties_toggle_btn")
        assert not hasattr(dlg, "voucher_edit")
        assert not hasattr(dlg, "market_segment_combo")
        assert dlg.billing_fields_container.isHidden() is False
        assert dlg.enable_billing_cb.isChecked() is False
        assert dlg.fiscal_extras_toggle_btn.isChecked() is False
        assert dlg.fiscal_extras_container.isHidden() is True
        assert dlg.log_toggle_btn.isChecked() is False
        assert dlg.step_log.isHidden() is True
        assert bool(dlg.billing_vat_edit.accessibleName())
        assert bool(dlg.billing_sdi_edit.accessibleName())

        # Digitazione diretta in un campo fiscale attiva automaticamente l'invio fatturazione
        dlg.billing_vat_edit.setText("IT09998887776")
        dlg.billing_vat_edit.textEdited.emit("IT09998887776")
        assert dlg.enable_billing_cb.isChecked() is True
        assert "IT09998887776" in dlg.summary_lbl.text()
        dlg._clear_billing_fields()
        assert dlg.enable_billing_cb.isChecked() is False

        # 2. Carica metadati PMS live (Tag multi-selezione)
        dlg.refresh_pms_reservation_metadata()
        assert svc.metadata_calls >= 1
        assert dlg.tags_list_widget.count() == 2

        # 3. Ricerca live Azienda -> auto-collega ID e precompila tutti i dati di fatturazione
        dlg.company_name_edit.setText("Acme")
        dlg.search_pms_customer_for_role("COMPANY")
        assert dlg._selected_company_id == "cust-acme-1"
        assert dlg.company_name_edit.text() == "Acme S.r.l."
        assert dlg.enable_billing_cb.isChecked() is True
        assert dlg.billing_vat_edit.text() == "IT01234567890"
        assert dlg.billing_sdi_edit.text() == "M5UXCR1"
        assert dlg.billing_pec_edit.text() == "acme@pec.it"
        assert dlg.billing_city_edit.text() == "Milano"
        assert dlg.billing_province_edit.text() == "MI"
        assert dlg.billing_split_payment_cb.isChecked() is True
        assert dlg.fiscal_extras_toggle_btn.isChecked() is True
        assert "Acme S.r.l." in dlg.summary_lbl.text()

        # Modifica manuale del nome azienda scollega l'ID PMS (segnale textEdited)
        dlg.company_name_edit.textEdited.emit("Acme Modificata")
        assert dlg._selected_company_id == ""
        # Ripristina ricerca live
        dlg.company_name_edit.setText("Acme")
        dlg.search_pms_customer_for_role("COMPANY")
        assert dlg._selected_company_id == "cust-acme-1"

        # 4. Validazione ospite separato senza nome -> feedback inline + blocca invio con warning
        dlg.booker_differs_cb.setChecked(True)
        assert dlg.main_guest_validation_lbl.isHidden() is False
        dlg.start_insertion()
        assert len(svc.captured) == 0
        assert any("Ospite principale" in w for w in warnings_shown)

        # Compila ospite principale separato -> feedback inline risolto
        dlg.main_guest_first_name_edit.setText("Luca")
        dlg.main_guest_last_name_edit.setText("Bianchi")
        dlg.main_guest_email_edit.setText("luca@example.it")
        assert dlg.main_guest_validation_lbl.isHidden() is True

        # 5. Validazione codice SDI invalido -> feedback inline + stato error + blocca invio
        warnings_shown.clear()
        dlg.billing_sdi_edit.setText("12")
        assert dlg.billing_sdi_edit.property("validationState") == "error"
        assert dlg.billing_validation_lbl.isHidden() is False
        assert "SDI" in dlg.preflight_status_lbl.text()
        dlg.start_insertion()
        assert len(svc.captured) == 0
        assert any("SDI" in w for w in warnings_shown)

        # Ripristina SDI valido + imposta Agenzia/IATA, Tag, PA e Acconti
        dlg.billing_sdi_edit.setText("M5UXCR1")
        assert dlg.billing_sdi_edit.property("validationState") == "valid"
        assert dlg.billing_validation_lbl.isHidden() is True
        dlg.agency_name_edit.setText("Viaggi Italia TO")
        dlg.agency_iata_edit.setText("87654321")
        dlg.tags_list_widget.item(0).setCheckState(Qt.CheckState.Checked)
        dlg.pa_fields_cb.setChecked(True)
        dlg.pa_cig_edit.setText("Z554433221")
        dlg.pa_cup_edit.setText("C112233445")
        dlg.pa_order_edit.setText("ORD-UI-7")
        dlg.pa_id_doc_edit.setText("IDD-UI-8")
        # Regime acconti bloccato esclusivamente su Caparra Confirmatoria (NON_FISCAL)
        assert dlg.fiscal_advances_combo.isEnabled() is False
        assert dlg.fiscal_advances_combo.count() == 1
        assert dlg.fiscal_advances_combo.findData("INVOICE") == -1
        assert dlg.fiscal_advances_combo.findData("RECEIPT") == -1
        assert dlg.fiscal_advances_combo.currentData() == "NON_FISCAL"

        # 6. Avvio inserimento riuscito con tutela fiscale intatta ed espansione automatica log
        dlg.start_insertion()
        assert dlg.log_toggle_btn.isChecked() is True
        assert len(svc.captured) == 1
        sent = svc.captured[0]
        assert sent.auto_confirm_deposit is False
        assert sent.booker_differs_from_guest is True
        assert sent.pms_main_guest_full_name == "Bianchi Luca"
        assert sent.company_id == "cust-acme-1"
        assert sent.company_name == "Acme S.r.l."
        assert sent.agency_name == "Viaggi Italia TO"
        assert sent.agency_iata_code == "87654321"
        assert sent.billing_info is not None
        assert sent.billing_info.target == "COMPANY"
        assert sent.billing_info.sdi_code == "M5UXCR1"
        assert sent.billing_info.pec_email == "acme@pec.it"
        assert sent.billing_info.split_payment is True
        assert sent.billing_info.default_fiscal_type is None
        assert sent.fiscal_type_for_advances == "NON_FISCAL"
        assert sent.tags_ids == ("tag-vip",)
        assert sent.pa_cig == "Z554433221"
        assert sent.pa_cup == "C112233445"
        assert sent.pa_order == "ORD-UI-7"
        assert sent.pa_id_documento == "IDD-UI-8"
    finally:
        dlg.close()


def test_pms_insert_dialog_auto_expands_pa_and_shows_prepopulated_billing() -> None:
    """Verifica che i dati precompilati (azienda, fatturazione, PA, tag) siano subito visibili e le opzioni PA auto-espanse."""
    _ensure_qapp()
    svc = _StubAdvancedPmsService()
    req = _make_regular_room_request(
        company_name="Precompilata S.r.l.",
        billing_info=PmsBillingInfo(
            target="COMPANY",
            name="Precompilata S.r.l.",
            vat_number="IT01234567890",
            sdi_code="M5UXCR1",
        ),
        pa_cig="Z998877665",
        tags_ids=("tag-vip",),
    )
    dlg = PmsInsertDialog(req, pms_service=svc)
    try:
        assert not hasattr(dlg, "voucher_edit")
        assert not hasattr(dlg, "market_segment_combo")
        assert dlg.company_name_edit.text() == "Precompilata S.r.l."
        assert dlg.enable_billing_cb.isChecked() is True
        assert dlg.billing_fields_container.isHidden() is False
        assert dlg.billing_vat_edit.text() == "IT01234567890"
        assert dlg.fiscal_extras_toggle_btn.isChecked() is True
        assert dlg.fiscal_extras_container.isHidden() is False
        assert dlg.pa_fields_cb.isChecked() is True
        assert dlg.pa_cig_edit.text() == "Z998877665"
        assert "Precompilata S.r.l." in dlg.summary_lbl.text()
    finally:
        dlg.close()


# ---------------------------------------------------------------------------
# 3. PmsServiceClient HTTP SDK
# ---------------------------------------------------------------------------

def test_pms_service_client_http_serialization_for_advanced_endpoints() -> None:
    """Verifica `get_reservation_metadata()`, `search_customers()` e `insert_reservation()` su `PmsServiceClient`."""
    client = PmsServiceClient(base_url="http://127.0.0.1:8765", api_token="tok-test")
    mock_http = MagicMock()
    client._http = lambda: mock_http  # type: ignore[method-assign]

    mock_http.get.side_effect = [
        {"ok": True, "source": "live", "market_segments": [{"id": "seg-1", "name": "Corp"}], "tags": [{"id": "t-1", "label": "VIP"}]},
        {"ok": True, "source": "live", "customers": [{"id": "c-1", "name": "Acme S.r.l.", "sdi_code": "M5UXCR1"}]},
    ]
    mock_http.post.return_value = {
        "success": True,
        "message": "OK",
        "pms_reference": "2026/999",
        "warnings": [],
        "steps_completed": [],
        "execution_time_sec": 0.4,
    }

    meta = client.get_reservation_metadata(force_refresh=True)
    assert meta["ok"] is True
    assert meta["tags"][0]["id"] == "t-1"
    url_meta, kw_meta = mock_http.get.call_args_list[0].args[0], mock_http.get.call_args_list[0].kwargs
    assert url_meta == "/api/v1/pms/reservation-metadata"
    assert kw_meta["params"]["force_refresh"] == "true"

    res_search = client.search_customers("Acme", customer_type="COMPANY", limit=12)
    assert res_search["customers"][0]["id"] == "c-1"
    url_s, kw_s = mock_http.get.call_args_list[1].args[0], mock_http.get.call_args_list[1].kwargs
    assert url_s == "/api/v1/pms/customers/search"
    assert kw_s["params"]["q"] == "Acme"
    assert kw_s["params"]["customer_type"] == "COMPANY"
    assert kw_s["params"]["limit"] == "12"

    req = _make_regular_room_request(
        company_id="c-1",
        company_name="Acme S.r.l.",
        agency_name="TO Test",
        agency_iata_code="11223344",
        booker_differs_from_guest=True,
        main_guest_first_name="Luca",
        main_guest_last_name="Bianchi",
        billing_info=PmsBillingInfo(
            target="COMPANY",
            name="Acme S.r.l.",
            vat_number="IT01234567890",
            sdi_code="M5UXCR1",
            pec_email="acme@pec.it",
        ),
        fiscal_type_for_advances="INVOICE",
        market_segment_id="seg-1",
        tags_ids=("t-1",),
        voucher="VCH-1",
        pa_cig="Z000000001",
    )
    ins = client.insert_reservation(req)
    assert ins.success is True
    assert ins.pms_reference == "2026/999"
    post_url = mock_http.post.call_args.args[0]
    post_body = mock_http.post.call_args.kwargs["json"]
    assert post_url == "/api/v1/pms/reservations"
    assert post_body["company_id"] == "c-1"
    assert post_body["agency_iata_code"] == "11223344"
    assert post_body["booker_differs_from_guest"] is True
    assert post_body["main_guest_first_name"] == "Luca"
    assert post_body["billing_info"]["sdi_code"] == "M5UXCR1"
    assert post_body["fiscal_type_for_advances"] == "INVOICE"
    assert post_body["tags_ids"] == ["t-1"]
    assert post_body["voucher"] == "VCH-1"
    assert post_body["pa_cig"] == "Z000000001"
    assert post_body["auto_confirm_deposit"] is False
