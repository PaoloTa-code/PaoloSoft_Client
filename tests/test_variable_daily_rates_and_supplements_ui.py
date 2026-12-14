"""Test UI PyQt6 per tariffe giornaliere variabili, durata supplementi, duplicazione, rinomina inline e Data competenza PMS (`tests/test_variable_daily_rates_and_supplements_ui.py`)."""
from __future__ import annotations

from datetime import date

import pytest
from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication, QDateEdit

from api_sdk.remote_catalogs import CatalogHttpCache, RemoteCatalogItemDto
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DocumentKind, PricingLogic, RateType
from features.quotes.domain.line_items import AbstractSupplement, RoomLineItem
from features.quotes.domain.modes import WorkflowModeFactory
from features.quotes.domain.scraping import (
    AvailabilityQuery,
    ScrapedAvailabilityResult,
    ScrapedRoomOffer,
)
from features.quotes.domain.value_objects import (
    GuestName,
    Language,
    PartyComposition,
    StayPeriod,
)
from features.quotes.remote_mapper import api_payload_to_document, document_to_api_payload
from features.quotes.ui.components.room_row import RoomRowComponent
from features.quotes.ui.components.supplement_row import SupplementRowComponent
from features.quotes.ui.generator.persistence_serializer import (
    build_loaded_model_shim_from_api_dict,
    extract_loaded_document_snapshots,
)
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
from features.quotes.ui.web_availability_dialog import WebAvailabilityDialog
from services.contracts.pms import (
    PmsBillChargeItem,
    PmsReservationRequest,
    PmsRoomReservationItem,
)


_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce o crea l'istanza condivisa `QApplication` per i test UI."""
    global _QAPP_REF
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    _QAPP_REF = app
    return app


def _bona_marco_daily_prices() -> tuple[tuple[str, float], ...]:
    """Restituisce le 4 tariffe giornaliere del caso 25485 Bona Marco."""
    return (
        ("2026-12-29", 119.33),
        ("2026-12-30", 119.33),
        ("2026-12-31", 300.00),
        ("2027-01-01", 119.33),
    )


def _make_catalog_supplement() -> RemoteCatalogItemDto:
    """Costruisce un DTO catalogo `Garage` con traduzioni IT/EN/DE e mapping POS."""
    return RemoteCatalogItemDto(
        id=10,
        translations={
            "name": {"IT": "Garage", "EN": "Garage Parking", "DE": "Tiefgarage"},
            "description": {"IT": "Posto auto coperto", "EN": "Covered parking"},
        },
        default_price=20.0,
        pricing_logic="PER_NIGHT",
        pms_charge_category_id="cat-park",
        pms_charge_category_name="PARKING",
        pms_vat_id="vat-22",
        pms_vat_rate=22.0,
        pms_description="Garage Auto",
        send_to_pms=True,
    )


def test_web_availability_dialog_displays_variable_daily_rates(monkeypatch) -> None:
    """Verifica che `WebAvailabilityDialog` mostri range 'Variabile' e barra breakdown notte per notte."""
    _ensure_qapp()
    monkeypatch.setattr(CatalogHttpCache, "get_items", lambda _k: [])
    stay = StayPeriod(date(2026, 12, 29), date(2027, 1, 2))
    offer = ScrapedRoomOffer(
        raw_room_name="Standard Matrimoniale",
        raw_rate_plan_name="Tariffa Flessibile",
        raw_board_name="BB",
        price=657.99,
        rate_type=RateType.PER_STAY,
        nights=4,
        daily_prices=_bona_marco_daily_prices(),
    )
    res = ScrapedAvailabilityResult(
        query=AvailabilityQuery(stay=stay, occupancy=(PartyComposition(2, 0, 0),)),
        offers=(offer,),
    )
    dlg = WebAvailabilityDialog(res)
    try:
        assert dlg.table.rowCount() == 1
        night_col = dlg.table.item(0, 3).text()
        assert "Variabile" in night_col
        assert "119.33" in night_col and "300.00" in night_col
        assert "657.99" in dlg.table.item(0, 4).text()
        assert not dlg.daily_breakdown_banner.isHidden()
        banner_txt = dlg.daily_breakdown_banner.text()
        assert "29/12" in banner_txt and "31/12" in banner_txt and "300.00" in banner_txt
    finally:
        dlg.close()


def test_room_row_daily_prices_panel_date_sync_and_uniform_reset(monkeypatch) -> None:
    """Verifica pannello 'Tariffe per notte' in `RoomRowComponent`: modifica notte, estensione date, reset uniforme e `to_domain()`."""
    _ensure_qapp()
    rt_dto = RemoteCatalogItemDto(id=1, translations={"name": {"IT": "Standard"}, "description": {"IT": ""}})
    bb_dto = RemoteCatalogItemDto(id=2, translations={"name": {"IT": "BB"}, "description": {"IT": ""}})
    monkeypatch.setattr(
        CatalogHttpCache,
        "get_items",
        lambda k: [rt_dto] if k == "room_types" else ([bb_dto] if k == "board_bases" else []),
    )

    mode = WorkflowModeFactory.from_selection(DocumentKind.CONFIRMATION, is_group=False)
    row = RoomRowComponent(
        default_cin=QDate(2026, 12, 29),
        default_cout=QDate(2027, 1, 2),
        mode=mode,
        on_change=lambda: None,
        on_remove=lambda _r: None,
    )
    try:
        row.room_combo.addItem("Standard", 1)
        row.room_combo.setCurrentIndex(0)
        row.board_combo.addItem("BB", 2)
        row.board_combo.setCurrentIndex(0)

        row.set_daily_prices(_bona_marco_daily_prices(), auto_expand=True)
        assert row.has_daily_prices_enabled is True
        assert row.has_variable_daily_prices is True
        assert row.price_spin.isEnabled() is False
        assert row.calculate_line_total() == 657.99

        # Modifica manuale della notte 31/12 a 350 €
        row._daily_spinboxes["2026-12-31"].setValue(350.00)
        assert row.calculate_line_total() == 707.99

        dom = row.to_domain(None, Language.IT)
        assert dom is not None
        assert dom.has_variable_daily_prices is True
        assert dict(dom.daily_prices)["2026-12-31"] == 350.00
        assert dom.calculate_total(StayPeriod(date(2026, 12, 29), date(2027, 1, 2))) == 707.99

        # Estensione check-out di 1 notte: preserva le 4 notti esistenti e aggiunge 02/01
        row.check_out_edit.setDate(QDate(2027, 1, 3))
        updated_map = dict(row.get_daily_prices())
        assert len(updated_map) == 5
        assert updated_map["2026-12-31"] == 350.00
        assert "2027-01-02" in updated_map

        # Rendi uniforme
        row.clear_daily_prices(emit_change=False)
        assert row.has_daily_prices_enabled is False
        assert row.price_spin.isEnabled() is True
        assert row.get_daily_prices() == ()
    finally:
        row.widget.close()


def test_supplement_row_duration_units_inline_rename_language_and_clone(monkeypatch) -> None:
    """Verifica `SupplementRowComponent`: separazione Qtà vs Notti, subtotale live, traduzione automatica vs rinomina inline e `export_spec`."""
    _ensure_qapp()
    garage_dto = _make_catalog_supplement()
    monkeypatch.setattr(
        CatalogHttpCache,
        "get_items",
        lambda k: [garage_dto] if k == "supplements" else [],
    )

    row = SupplementRowComponent(
        garage_dto,
        stay_nights=4,
        total_guests=2,
        doc_lang="IT",
    )
    try:
        assert not row.duration_spin.isHidden()
        assert row.duration_spin.value() == 4
        assert row.calculate_live_subtotal() == 80.00

        # Imposta 3 notti su soggiorno di 4 notti (Qtà=1) -> 60.00 € (mai 240.00 €!)
        row.duration_spin.setValue(3)
        assert row.duration_units == 3
        assert row.calculate_live_subtotal() == 60.00
        assert "60.00" in row.subtotal_lbl.text()

        # Non rinominato -> cambio lingua aggiorna il titolo dal catalogo
        row.apply_language("EN")
        assert row.name_edit.text() == "Garage Parking"
        assert row.is_name_custom is False

        dom_en = row.to_domain(None, Language("EN"))
        assert dom_en is not None
        assert dom_en.snapshot_supplement_name == "Garage Parking"
        assert dom_en.duration_units == 3
        assert dom_en.is_name_custom is False
        assert dom_en.pms_description == "Garage Auto"

        # Rinomina inline -> is_name_custom=True, preservato su cambio lingua e verso PMS
        row.name_edit.setText("Garage (notte 31/12)")
        row._on_name_edited("Garage (notte 31/12)")
        assert row.is_name_custom is True
        row.apply_language("DE")
        assert row.name_edit.text() == "Garage (notte 31/12)"
        row.price_spin.setValue(30.0)
        row.duration_spin.setValue(1)
        assert row.calculate_live_subtotal() == 30.00

        dom_custom = row.to_domain(None, Language("DE"))
        assert dom_custom is not None
        assert dom_custom.snapshot_supplement_name == "Garage (notte 31/12)"
        assert dom_custom.pms_description == "Garage (notte 31/12)"
        assert dom_custom.duration_units == 1
        assert dom_custom.is_name_custom is True

        # Clone via export_spec() (simula pulsante Duplica)
        spec = row.export_spec()
        clone = SupplementRowComponent(spec, stay_nights=4, total_guests=2, doc_lang="IT")
        try:
            assert clone.supplement_id == 10
            assert clone.duration_units == 1
            assert clone.is_name_custom is True
            assert clone.name_edit.text() == "Garage (notte 31/12)"
            assert clone.calculate_live_subtotal() == 30.00
        finally:
            clone.widget.close()
    finally:
        row.widget.close()


def test_remote_mapper_and_serializer_preserve_duplicate_catalog_supplements(monkeypatch) -> None:
    """Verifica round-trip completo API + serializer con 2 istanze dello stesso `supplement_id` e `daily_prices`."""
    garage_dto = _make_catalog_supplement()
    monkeypatch.setattr(
        CatalogHttpCache,
        "get_items",
        lambda k: [garage_dto] if k == "supplements" else [],
    )
    stay = StayPeriod(date(2026, 12, 29), date(2027, 1, 2))
    doc = Document(
        id=25485,
        kind=DocumentKind.CONFIRMATION,
        hash_id="C2026-25485",
        progressive_number=1,
        status_id=3,
        language=Language.IT,
        guest_name=GuestName("Marco", "Bona"),
        stay_period=stay,
        party_composition=PartyComposition(2, 0, 0),
        rooms=[
            RoomLineItem(
                room_type_id=1,
                board_basis_id=2,
                quantity=1,
                unit_price=657.99,
                rate_type=RateType.PER_STAY,
                snapshot_room_name="Standard",
                snapshot_room_description="",
                snapshot_board_name="BB",
                snapshot_board_description="",
                daily_prices=_bona_marco_daily_prices(),
            )
        ],
        supplements=[
            AbstractSupplement.create(
                supplement_id=10,
                quantity=1,
                default_price=20.0,
                pricing_logic=PricingLogic.PER_NIGHT,
                snapshot_supplement_name="Garage",
                duration_units=3,
                is_name_custom=False,
                send_to_pms=True,
            ),
            AbstractSupplement.create(
                supplement_id=10,
                quantity=1,
                default_price=30.0,
                pricing_logic=PricingLogic.PER_NIGHT,
                snapshot_supplement_name="Garage (notte 31/12)",
                duration_units=1,
                is_name_custom=True,
                send_to_pms=True,
            ),
        ],
    )
    payload = document_to_api_payload(doc)
    rebuilt = api_payload_to_document(payload)
    assert rebuilt.rooms[0].daily_prices == _bona_marco_daily_prices()
    assert len(rebuilt.supplements) == 2
    assert [s.duration_units for s in rebuilt.supplements] == [3, 1]
    assert [s.is_name_custom for s in rebuilt.supplements] == [False, True]

    snaps = extract_loaded_document_snapshots(None, payload)
    assert len(snaps.loaded_supplements) == 2
    assert snaps.loaded_supplements[0]["supplement_id"] == 10
    assert snaps.loaded_supplements[0]["duration_units"] == 3
    assert snaps.loaded_supplements[1]["supplement_id"] == 10
    assert snaps.loaded_supplements[1]["duration_units"] == 1
    assert snaps.loaded_supplements[1]["name"] == "Garage (notte 31/12)"

    doc_shim, _req_shim = build_loaded_model_shim_from_api_dict(payload)
    assert len(doc_shim.rooms[0].daily_prices) == 4


def test_pms_insert_dialog_variable_daily_rates_and_editable_competence_date(monkeypatch) -> None:
    """Verifica in `PmsInsertDialog` il dettaglio tariffe giornaliere PMS e la colonna editabile 'Data competenza'."""
    _ensure_qapp()
    monkeypatch.setattr(PmsInsertDialog, "_run_async", False)
    monkeypatch.setattr(PmsInsertDialog, "_load_option_release_note_template", staticmethod(lambda: ""))
    monkeypatch.setattr(PmsInsertDialog, "_load_pms_payment_methods_async", lambda *a, **kw: None)

    ci, co = date(2026, 12, 29), date(2027, 1, 2)
    req = PmsReservationRequest(
        document_id=25485,
        document_hash="C2026-25485",
        source_quote_hash=None,
        first_name="Marco",
        last_name="Bona",
        email="marco@example.com",
        phone="333",
        check_in=ci,
        check_out=co,
        rate_plan_name="Flessibile",
        reservation_note="",
        rooms=(
            PmsRoomReservationItem(
                room_name="Standard",
                rate_plan_name="Flessibile",
                board_basis_name="BB",
                check_in=ci,
                check_out=co,
                adults=2,
                children=0,
                infants=0,
                quantity=1,
                list_total_price=657.99,
                agreed_total_price=657.99,
                daily_prices=_bona_marco_daily_prices(),
            ),
        ),
        bill_charges=(
            PmsBillChargeItem(
                charge_category_name="PARKING",
                charge_category_id="cat-park",
                description="Garage",
                unit_price_eur=20.0,
                quantity=3,
                competence_date=ci,
            ),
            PmsBillChargeItem(
                charge_category_name="PARKING",
                charge_category_id="cat-park",
                description="Garage (notte 31/12)",
                unit_price_eur=30.0,
                quantity=1,
                competence_date=ci,
            ),
        ),
    )

    class _DummyPmsService:
        """Servizio PMS stub minimale per test UI `PmsInsertDialog`."""

        def fetch_active_payment_methods(self, **_kw):
            return []

    dlg = PmsInsertDialog(request=req, pms_service=_DummyPmsService())
    try:
        assert dlg.pos_charges_table.columnCount() == 7
        assert dlg.pos_charges_table.rowCount() == 2

        date_ed_0 = dlg.pos_charges_table.cellWidget(0, 6)
        date_ed_1 = dlg.pos_charges_table.cellWidget(1, 6)
        assert isinstance(date_ed_0, QDateEdit)
        assert isinstance(date_ed_1, QDateEdit)
        assert date_ed_0.minimumDate() == QDate(2026, 12, 29)
        assert date_ed_0.maximumDate() == QDate(2027, 1, 2)

        # Operatore imposta competenza 31/12/2026 sul secondo addebito Garage
        date_ed_1.setDate(QDate(2026, 12, 31))
        selected = dlg.get_selected_bill_charges()
        assert len(selected) == 2
        assert selected[0].competence_date == date(2026, 12, 29)
        assert selected[0].quantity == 3
        assert selected[1].competence_date == date(2026, 12, 31)
        assert selected[1].quantity == 1
        assert selected[1].unit_price_eur == 30.0
    finally:
        dlg.close()
