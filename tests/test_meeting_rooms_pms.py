"""Test Client Thin UI, mapping e HTTP SDK per Sale Meeting su TeamSystem PMS (`tests/test_meeting_rooms_pms.py`).

Verifica:
- Round-trip `remote_mapper` per documenti solo sale meeting (singolo giorno `co==ci` e multi-giorno).
- Componente `MeetingRowComponent` (date inizio/fine, orari, sync fascia oraria, note PMS).
- `PmsInsertDialog` per prenotazioni solo sale e miste camere + sale + POS, refresh catalogo PMS live,
  verifica disponibilità, collegamento camera master, collegamento prenotazione esistente e tutela fiscale.
- Serializzazione HTTP di `PmsServiceClient` (`insert_reservation`, `get_time_resources`, `check_time_resource_availability`).
"""
from __future__ import annotations

from datetime import date, time
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QDate, QTime
from PyQt6.QtWidgets import QApplication, QMessageBox

from core.localization import Language
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DiscountType, DocumentKind, PricingLogic, RateType
from features.quotes.domain.line_items import AbstractSupplement, MeetingRoomLineItem, RoomLineItem
from features.quotes.domain.value_objects import (
    Discount,
    GuestName,
    OfferValidity,
    PartyComposition,
    StayPeriod,
)
from features.quotes.remote_mapper import api_payload_to_document, document_to_api_payload
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot
from features.quotes.ui.components.meeting_row import MeetingRowComponent
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
from microservices.clients.pms_client import PmsServiceClient
from services.contracts.pms import (
    PmsBillChargeItem,
    PmsInsertionResult,
    PmsMeetingRoomReservationItem,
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


class _StubMeetingPmsService:
    """Stub servizio PMS completo di risorse orarie, disponibilità e cattura richieste (`_StubMeetingPmsService`)."""

    provider_name = "TeamSystem Test"

    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self.captured: list[PmsReservationRequest] = []
        self.avail_calls: list[dict[str, Any]] = []

    def as_pms_client(self, **_kwargs: Any) -> "_StubMeetingPmsService":
        return self

    def get_payment_methods(self, **_kwargs: Any) -> list[dict[str, Any]]:
        return []

    def get_time_resources(self, **_kwargs: Any) -> dict[str, Any]:
        return {
            "ok": True,
            "source": "live",
            "meeting_rooms": [
                {
                    "id": "res-francisca",
                    "code": "Sala Francisca",
                    "resource_type_id": "rt-meet",
                    "resource_type_name": "Sala Meeting",
                    "activity_from": "07:00",
                    "activity_to": "22:00",
                },
                {
                    "id": "res-julia",
                    "code": "Sala Julia Sala",
                    "resource_type_id": "rt-meet",
                    "resource_type_name": "Sala Meeting",
                    "activity_from": "07:00",
                    "activity_to": "22:00",
                },
            ],
            "layouts": [
                {"id": "lay-platea", "code": "Platea", "occupation": 80, "description": ""},
                {"id": "lay-ferro", "code": "Ferro di Cavallo", "occupation": 35, "description": ""},
            ],
            "market_segments": [
                {"id": "seg-corp", "name": "Corporate"},
                {"id": "seg-mice", "name": "MICE"},
            ],
            "warning": None,
        }

    def check_time_resource_availability(self, **kwargs: Any) -> dict[str, Any]:
        self.avail_calls.append(kwargs)
        return {
            "ok": True,
            "checked": True,
            "available": self.available,
            "available_resource_ids": ["res-francisca"] if self.available else [],
            "available_resources": (
                [{"id": "res-francisca", "code": "Sala Francisca"}] if self.available else []
            ),
            "warning": None,
        }

    def insert_reservation(
        self,
        request: PmsReservationRequest,
        progress_cb: Optional[Any] = None,
    ) -> PmsInsertionResult:
        _ = progress_cb
        self.captured.append(request)
        return PmsInsertionResult(success=True, message="OK", pms_reference="2026/901")


def _make_meeting_request(**overrides: Any) -> PmsReservationRequest:
    """Costruisce una `PmsReservationRequest` di esempio con sala meeting."""
    m = PmsMeetingRoomReservationItem(
        meeting_room_name="Sala Julia",
        start_date=date(2026, 11, 10),
        end_date=date(2026, 11, 10),
        start_time="09:00",
        end_time="18:00",
        agreed_total_price=488.0,
        layout_name="Platea",
        max_occupancy=40,
        cleaning_note="40 pax — Platea",
    )
    defaults: dict[str, Any] = {
        "document_id": 55,
        "document_hash": "MTG-UI1",
        "source_quote_hash": None,
        "first_name": "Elena",
        "last_name": "Bianchi",
        "email": "elena@example.it",
        "phone": "+393331234567",
        "check_in": date(2026, 11, 10),
        "check_out": date(2026, 11, 10),
        "rate_plan_name": "Tariffa Base",
        "reservation_note": "Evento aziendale",
        "rooms": (),
        "meetings": (m,),
    }
    defaults.update(overrides)
    return PmsReservationRequest(**defaults)


def test_remote_mapper_round_trip_for_meeting_only_document() -> None:
    """Verifica serializzazione e deserializzazione completa `remote_mapper` per documenti solo sale meeting (anche singolo giorno)."""
    meeting = MeetingRoomLineItem(
        meeting_room_id=7,
        quantity=2,
        net_rate=400.0,
        vat_percentage=22.0,
        snapshot_meeting_room_name="Sala Julia",
        duration_slot="Intera giornata",
        layout="Platea",
        occupancy_details="40 pax",
        meeting_date=date(2026, 12, 1),
        meeting_end_date=date(2026, 12, 2),
        start_time="08:30",
        end_time="17:30",
        stay_note="Welcome desk",
        cleaning_note="40 pax — Platea",
        meal_note="Coffee break 10:30",
        pms_resource_type_id="rt-meet",
        pms_resource_id="res-julia",
        pms_resource_code="Sala Julia Sala",
        pms_layout_id="lay-platea",
    )
    doc = Document(
        id=None,
        progressive_number=12,
        status_id=1,
        kind=DocumentKind.CONFIRMATION,
        hash_id="MAP-M01",
        language=Language.IT,
        guest_name=GuestName(first_name="Marco", last_name="Verdi"),
        stay_period=StayPeriod(date(2026, 12, 1), date(2026, 12, 1)),  # singolo giorno co==ci!
        party_composition=PartyComposition(adults=1, children=0, infants=0),
        validity=OfferValidity(expiration_date=date(2026, 11, 20), expiration_time=time(18, 0)),
        rooms=[],
        meetings=[meeting],
    )
    payload = document_to_api_payload(doc)
    assert payload["stay_period"]["check_in"] == "2026-12-01"
    assert payload["stay_period"]["check_out"] == "2026-12-01"
    assert len(payload["meetings"]) == 1
    assert payload["meetings"][0]["meeting_end_date"] == "2026-12-02"
    assert payload["meetings"][0]["start_time"] == "08:30"
    assert payload["meetings"][0]["end_time"] == "17:30"
    assert payload["meetings"][0]["pms_resource_id"] == "res-julia"

    rebuilt = api_payload_to_document(payload)
    assert rebuilt.stay_period.check_in == date(2026, 12, 1)
    assert rebuilt.stay_period.check_out == date(2026, 12, 1)
    assert len(rebuilt.meetings) == 1
    rm = rebuilt.meetings[0]
    assert rm.meeting_end_date == date(2026, 12, 2)
    assert rm.start_time == "08:30"
    assert rm.end_time == "17:30"
    assert rm.stay_note == "Welcome desk"
    assert rm.cleaning_note == "40 pax — Platea"
    assert rm.meal_note == "Coffee break 10:30"
    assert rm.pms_resource_type_id == "rt-meet"
    assert rm.pms_resource_id == "res-julia"
    assert rm.pms_resource_code == "Sala Julia Sala"
    assert rm.pms_layout_id == "lay-platea"


def test_meeting_row_component_multiday_times_and_notes_round_trip(monkeypatch) -> None:
    """Verifica `MeetingRowComponent`: sync fascia oraria, date multi-giorno, orari e note PMS nel `to_domain`."""
    from api_sdk.remote_catalogs import CatalogHttpCache

    _ensure_qapp()
    fake_mr = SimpleNamespace(
        id=7,
        name_it="Sala Julia",
        name_en="Julia Room",
        description_it="Proiettore 4K",
        description_en="4K Projector",
        max_capacity=60,
        full_day_rate=400.0,
        half_day_rate=250.0,
        vat_rate=22.0,
        pms_resource_type_id="rt-meet",
        pms_resource_id="res-julia",
        pms_resource_code="Sala Julia Sala",
        default_start_time="08:45",
        default_end_time="17:45",
        get_localized=lambda field, lang="IT": (
            "Sala Julia" if field == "name" else "Proiettore 4K"
        ),
        layouts=[
            SimpleNamespace(id=1, name_it="Platea", name_en="Theatre", capacity=60, pms_layout_id="lay-platea"),
        ],
    )
    monkeypatch.setattr(
        CatalogHttpCache,
        "get_items",
        lambda cat: [fake_mr] if cat == "meeting_rooms" else [],
    )
    snap = CatalogSnapshot(
        ui_lang="IT",
        meeting_rooms=((7, "Sala Julia"),),
        layouts_by_meeting_room={
            7: [
                {
                    "id": 1,
                    "translations_name": {"IT": "Platea", "EN": "Theatre"},
                    "name_it": "Platea",
                    "name_en": "Theatre",
                    "max_occupancy": 60,
                    "is_default": True,
                    "pms_layout_id": "lay-platea",
                }
            ]
        },
    )

    row = MeetingRowComponent(
        default_date=QDate(2026, 11, 10),
        get_lang_callable=lambda: "IT",
        on_change=lambda: None,
        on_remove=lambda _w: None,
        catalog_snapshot=snap,
    )
    idx_mr = row.meeting_combo.findData(7)
    assert idx_mr >= 0
    row.meeting_combo.setCurrentIndex(idx_mr)
    row.populate_layouts(catalog_snapshot=snap)

    # Cambio fascia oraria -> aggiorna start_time_edit / end_time_edit
    idx_mattina = row.duration_combo.findText("Mattina", )
    if idx_mattina >= 0:
        row.duration_combo.setCurrentIndex(idx_mattina)
        assert row.start_time_edit.time() == QTime(9, 0)
        assert row.end_time_edit.time() == QTime(13, 0)

    # Impostazione manuale multi-giorno + orario personalizzato + note PMS
    row.date_edit.setDate(QDate(2026, 11, 10))
    row.end_date_edit.setDate(QDate(2026, 11, 12))
    row.start_time_edit.setTime(QTime(8, 30))
    row.end_time_edit.setTime(QTime(17, 15))
    row.stay_note_edit.setText("Accoglienza VIP")
    row.cleaning_note_edit.setText("40 pax Platea")
    row.meal_note_edit.setText("Coffee break 11:00")

    item = row.to_domain(None, Language.IT)
    assert item is not None
    assert item.meeting_date == date(2026, 11, 10)
    assert item.meeting_end_date == date(2026, 11, 12)
    assert item.start_time == "08:30"
    assert item.end_time == "17:15"
    assert item.stay_note == "Accoglienza VIP"
    assert item.cleaning_note == "40 pax Platea"
    assert item.meal_note == "Coffee break 11:00"
    assert item.pms_resource_id == "res-julia"
    assert item.pms_resource_code == "Sala Julia Sala"
    assert item.pms_layout_id == "lay-platea"

    # Reload round-trip su nuovo componente
    row2 = MeetingRowComponent(
        default_date=QDate(2026, 11, 1),
        get_lang_callable=lambda: "IT",
        on_change=lambda: None,
        on_remove=lambda _w: None,
        catalog_snapshot=snap,
    )
    row2.load_from_model(item, "IT")
    assert row2.end_date_edit.date() == QDate(2026, 11, 12)
    assert row2.start_time_edit.time() == QTime(8, 30)
    assert row2.end_time_edit.time() == QTime(17, 15)
    assert row2.stay_note_edit.text() == "Accoglienza VIP"
    assert row2.cleaning_note_edit.text() == "40 pax Platea"
    assert row2.meal_note_edit.text() == "Coffee break 11:00"


def test_pms_insert_dialog_meeting_only_options_availability_and_fiscal_safety(monkeypatch) -> None:
    """Verifica `PmsInsertDialog` solo sale meeting: live refresh, badge disponibilità, azienda, segmento, overbooking, tutela fiscale."""
    _ensure_qapp()
    warnings_shown: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, m: warnings_shown.append(str(m)))

    svc = _StubMeetingPmsService(available=True)
    req = _make_meeting_request()
    dlg = PmsInsertDialog(request=req, pms_service=svc)

    # Riepilogo evento (non "0 notti") e toggle note camere nascosto su solo sale
    assert "Evento:" in dlg.summary_lbl.text()
    assert "0 notti" not in dlg.summary_lbl.text()
    assert dlg.room_notes_toggle_btn.isHidden() is True
    assert len(dlg._meeting_row_widgets) == 1

    # Refresh risorse orarie live popola sale, layout e segmenti mercato
    dlg.refresh_pms_time_resources()
    row_w = dlg._meeting_row_widgets[0]
    assert row_w["resource_combo"].count() == 3  # Auto + Francisca + Julia
    assert row_w["layout_combo"].count() == 3  # Auto + Platea + Ferro
    assert dlg.market_segment_combo.isHidden() is False

    # Seleziona Sala Julia, Layout Platea, Segmento Corporate, Azienda e verifica disponibilità
    row_w["resource_combo"].setCurrentIndex(2)  # Sala Julia Sala
    row_w["layout_combo"].setCurrentIndex(1)  # lay-platea
    row_w["end_date_edit"].setDate(QDate(2026, 11, 12))
    row_w["start_time_edit"].setTime(QTime(8, 30))
    row_w["end_time_edit"].setTime(QTime(17, 30))
    row_w["meal"].setText("Coffee break 11:00")
    dlg.company_name_edit.setText("Acme S.r.l.")
    dlg.market_segment_combo.setCurrentIndex(1)  # seg-corp
    dlg.allow_meeting_overbooking_cb.setChecked(True)

    dlg.check_meetings_availability()
    assert len(svc.avail_calls) == 1
    assert "Libera" in row_w["avail_lbl"].text()

    # Validazione: blocca se attach_existing attivo senza codice PMS
    dlg.attach_existing_cb.setChecked(True)
    dlg.attach_pms_code_edit.setText("")
    dlg.start_insertion()
    assert len(svc.captured) == 0
    assert len(warnings_shown) == 1

    # Inserisce codice PMS esistente e avvia inserimento
    dlg.attach_pms_code_edit.setText("2026/777")
    dlg.start_insertion()
    assert len(svc.captured) == 1
    sent = svc.captured[0]
    assert sent.is_meeting_only is True
    assert sent.check_in == date(2026, 11, 10)
    assert sent.check_out == date(2026, 11, 12)
    assert sent.auto_confirm_deposit is False  # Tutela fiscale inderogabile
    assert sent.company_name == "Acme S.r.l."
    assert sent.market_segment_id == "seg-corp"
    assert sent.allow_meeting_overbooking is True
    assert sent.attach_to_existing_reservation is True
    assert sent.existing_pms_code == "2026/777"
    assert len(sent.meetings) == 1
    sm = sent.meetings[0]
    assert sm.pms_resource_id == "res-julia"
    assert sm.pms_resource_code == "Sala Julia Sala"
    assert sm.pms_layout_id == "lay-platea"
    assert sm.start_time == "08:30"
    assert sm.end_time == "17:30"
    assert sm.meal_note == "Coffee break 11:00"


def test_pms_insert_dialog_mixed_room_meeting_pos_reconciliation_and_master_link() -> None:
    """Verifica `PmsInsertDialog` misto: collegamento `master_room_index`, banner quadratura `Camere + Sale Meeting + Addebiti POS`."""
    _ensure_qapp()
    stay = StayPeriod(date(2026, 11, 10), date(2026, 11, 12))
    party = PartyComposition(adults=2, children=0, infants=0)
    room_li = RoomLineItem(
        room_type_id=1,
        board_basis_id=1,
        quantity=1,
        unit_price=200.0,
        rate_type=RateType.PER_NIGHT,
        snapshot_room_name="Matrimoniale Standard",
        snapshot_room_description="",
        snapshot_board_name="B&B",
        snapshot_board_description="",
        occupancy=party,
    )  # 400
    meet_li = MeetingRoomLineItem(
        meeting_room_id=7,
        quantity=1,
        net_rate=400.0,
        vat_percentage=22.0,
        snapshot_meeting_room_name="Sala Julia",
        duration_slot="Intera giornata",
        layout="Platea",
        occupancy_details="30 pax",
        meeting_date=date(2026, 11, 11),
        meeting_end_date=date(2026, 11, 11),
        start_time="09:00",
        end_time="18:00",
    )  # 488
    pos_li = AbstractSupplement.create(
        None,
        1,
        12.0,
        PricingLogic.PER_STAY,
        "Coffee Break",
        "",
        pms_product_id="p-cb",
        pms_charge_category_id="cat-bar",
        pms_charge_category_name="BAR",
        pms_vat_id="vat-10",
        pms_vat_rate=10.0,
        send_to_pms=True,
    )  # 12
    source_doc = Document(
        id=1,
        progressive_number=1,
        status_id=1,
        kind=DocumentKind.CONFIRMATION,
        hash_id="MIX-UI1",
        language=Language.IT,
        guest_name=GuestName(first_name="Luca", last_name="Verdi"),
        stay_period=stay,
        party_composition=party,
        validity=OfferValidity(expiration_date=date(2026, 11, 1), expiration_time=time(18, 0)),
        rooms=[room_li],
        supplements=[pos_li],
        meetings=[meet_li],
        discount=Discount(kind=DiscountType.FIXED, amount=50.0),
    )  # grand_total = 850.00

    pms_room = PmsRoomReservationItem(
        room_name="Matrimoniale Standard",
        rate_plan_name="Flessibile",
        board_basis_name="B&B",
        check_in=date(2026, 11, 10),
        check_out=date(2026, 11, 12),
        adults=2,
        children=0,
        infants=0,
        quantity=1,
        list_total_price=400.0,
        agreed_total_price=377.48,
    )
    pms_meeting = PmsMeetingRoomReservationItem(
        meeting_room_name="Sala Julia",
        start_date=date(2026, 11, 11),
        end_date=date(2026, 11, 11),
        start_time="09:00",
        end_time="18:00",
        list_total_price=488.0,
        agreed_total_price=460.52,
    )
    pos_charge = PmsBillChargeItem(
        charge_category_name="BAR",
        description="Coffee Break",
        unit_price_eur=12.0,
        quantity=1,
        competence_date=date(2026, 11, 10),
    )
    req = _make_meeting_request(
        document_hash="MIX-UI1",
        check_in=date(2026, 11, 10),
        check_out=date(2026, 11, 12),
        rooms=(pms_room,),
        meetings=(pms_meeting,),
        bill_charges=(pos_charge,),
    )
    svc = _StubMeetingPmsService()
    dlg = PmsInsertDialog(
        request=req,
        pms_service=svc,
        source_doc=source_doc,
        doc_grand_total=source_doc.grand_total,
    )

    banner_txt = dlg.pos_reconcile_lbl.text()
    assert "Camere" in banner_txt
    assert "Sale Meeting" in banner_txt
    assert "850.00" in banner_txt

    # Collega la sala meeting alla Camera 1 (`master_room_index = 0`)
    master_cb = dlg._meeting_row_widgets[0]["master_room_combo"]
    assert master_cb is not None
    idx_cam0 = master_cb.findData(0)
    assert idx_cam0 >= 0
    master_cb.setCurrentIndex(idx_cam0)

    dlg.start_insertion()
    assert len(svc.captured) == 1
    sent = svc.captured[0]
    assert sent.meetings[0].master_room_index == 0
    total_sent = (
        sum(r.agreed_total_price for r in sent.rooms)
        + sum(m.agreed_total_price for m in sent.meetings)
        + sum(c.total_eur for c in sent.bill_charges)
    )
    assert round(total_sent, 2) == 850.0


def test_pms_service_client_http_serialization_for_meetings() -> None:
    """Verifica i payload HTTP di `PmsServiceClient` per `insert_reservation`, `get_time_resources` e `check_time_resource_availability`."""
    client = PmsServiceClient(base_url="http://127.0.0.1:27400")
    fake_http = MagicMock()
    fake_http.get.return_value = {"ok": True, "meeting_rooms": [{"id": "res-julia", "code": "Sala Julia Sala"}]}
    fake_http.post.side_effect = [
        {"ok": True, "checked": True, "available": True, "available_resource_ids": ["res-julia"]},
        {"success": True, "message": "OK", "pms_reference": "2026/999"},
    ]
    client._http = lambda: fake_http  # type: ignore[method-assign]

    tr = client.get_time_resources(force_refresh=True, layer1_only=True)
    assert tr["ok"] is True
    assert fake_http.get.call_args.args[0] == "/api/v1/pms/time-resources"

    av = client.check_time_resource_availability(
        start_date=date(2026, 11, 10),
        end_date=date(2026, 11, 10),
        start_time="09:00",
        end_time="18:00",
        resource_type_id="rt-meet",
        resource_id="res-julia",
    )
    assert av["available"] is True
    av_call = fake_http.post.call_args_list[0]
    assert av_call.args[0] == "/api/v1/pms/time-resources/availability"
    assert av_call.kwargs["json"]["resource_id"] == "res-julia"

    req = _make_meeting_request(
        company_name="Acme S.r.l.",
        market_segment_id="seg-corp",
        allow_meeting_overbooking=True,
        attach_to_existing_reservation=True,
        existing_pms_code="2026/777",
    )
    res = client.insert_reservation(req, headless=True)
    assert res.success is True
    assert res.pms_reference == "2026/999"
    ins_call = fake_http.post.call_args_list[1]
    assert ins_call.args[0] == "/api/v1/pms/reservations"
    body = ins_call.kwargs["json"]
    assert body["rooms"] == []
    assert len(body["meetings"]) == 1
    assert body["meetings"][0]["meeting_room_name"] == "Sala Julia"
    assert body["company_name"] == "Acme S.r.l."
    assert body["market_segment_id"] == "seg-corp"
    assert body["allow_meeting_overbooking"] is True
    assert body["attach_to_existing_reservation"] is True
    assert body["auto_confirm_deposit"] is False
    assert body["operator_confirmed_fiscal_emission"] is False
