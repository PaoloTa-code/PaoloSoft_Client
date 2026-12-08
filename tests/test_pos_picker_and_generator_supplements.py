"""Test UI e serializzazione HTTP per `PmsPosPickerDialog`, righe supplemento custom/POS e `remote_mapper` (`tests/test_pos_picker_and_generator_supplements.py`)."""
from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import QApplication

from core.localization import Language
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DocumentKind, PricingLogic, RateType
from features.quotes.domain.line_items import AbstractSupplement, MeetingRoomLineItem, RoomLineItem
from features.quotes.domain.value_objects import GuestName, PartyComposition, StayPeriod
from features.quotes.remote_mapper import api_payload_to_document, document_to_api_payload
from features.quotes.ui.components.supplement_row import SupplementRowComponent
from features.quotes.ui.pos_picker_dialog import PmsPosPickerDialog
from services.contracts.pms import (
    PmsPosCatalog,
    PmsPosDepartment,
    PmsPosProduct,
    normalize_vat_rate_percent,
)

_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza condivisa `QApplication` per i test PyQt6 (`_ensure_qapp`).

    Returns:
        QApplication: Istanza Qt attiva.
    """
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


def _sample_pos_catalog() -> PmsPosCatalog:
    """Costruisce un catalogo POS sintetico con due reparti (`PARKING` e `RISTORANTE`) (`_sample_pos_catalog`).

    Returns:
        PmsPosCatalog: Catalogo POS pronto per test UI.
    """
    return PmsPosCatalog(
        departments=(
            PmsPosDepartment(id="cat-park", name="PARKING", default_vat_id="vat-10", default_vat_rate=10.0),
            PmsPosDepartment(id="cat-rist", name="RISTORANTE", default_vat_id="vat-10", default_vat_rate=10.0),
        ),
        products=(
            PmsPosProduct(
                id="p-gar",
                description="Garage Auto",
                unit_price_eur=15.0,
                charge_category_id="cat-park",
                charge_category_name="PARKING",
                vat_id="vat-10",
                vat_rate=10.0,
            ),
            PmsPosProduct(
                id="p-acqua",
                description="Acqua Frizzante",
                unit_price_eur=3.0,
                charge_category_id="cat-rist",
                charge_category_name="RISTORANTE",
                vat_id="vat-10",
                vat_rate=10.0,
            ),
        ),
        synced_at="2026-12-08T16:00:00",
    )


def test_pos_picker_dialog_tabs_filter_pos_select_and_generic_charge() -> None:
    """Verifica tab reparti/IVA, filtro live, selezione articolo POS e creazione addebito generico on-the-spot."""
    _ensure_qapp()
    cat = _sample_pos_catalog()

    dlg = PmsPosPickerDialog(catalog=cat)
    try:
        # 2 reparti + 1 tab permanente Addebito Generico
        assert dlg.dept_tabs.count() == 3
        assert "PARKING (IVA: 10%)" in dlg.dept_tabs.tabText(0)
        assert "RISTORANTE (IVA: 10%)" in dlg.dept_tabs.tabText(1)

        # Filtro testuale live nasconde gli articoli non corrispondenti
        dlg.search_edit.setText("Garage")
        _dept_p, lst_p, _tab_p = dlg._dept_lists[0]
        _dept_r, lst_r, _tab_r = dlg._dept_lists[1]
        assert not lst_p.item(0).isHidden()
        assert lst_r.item(0).isHidden()

        # Selezione articolo POS compila form e restituisce specifica completa
        dlg._on_product_clicked(lst_p.item(0))
        dlg._on_accept()
        spec = dlg.get_selected_charge_spec()
        assert spec is not None
        assert spec["name"] == "Garage Auto"
        assert spec["pms_product_id"] == "p-gar"
        assert spec["pms_charge_category_id"] == "cat-park"
        assert spec["unit_price"] == 15.0
        assert spec["send_to_pms"] is True
    finally:
        dlg.close()

    # Flusso Addebito Generico on-the-spot (es. Cenone Vigilia €220 a persona a notte)
    dlg_gen = PmsPosPickerDialog(catalog=cat, start_generic=True)
    try:
        assert dlg_gen.dept_tabs.currentIndex() == 2
        dlg_gen.doc_desc_edit.setText("Cenone della Vigilia di Capodanno")
        idx_rist = dlg_gen.dept_combo.findText("RISTORANTE", flags=dlg_gen.dept_combo.findText.__self__.findText.__defaults__[0] if False else None) if False else -1
        for i in range(dlg_gen.dept_combo.count()):
            data = dlg_gen.dept_combo.itemData(i)
            if isinstance(data, PmsPosDepartment) and data.id == "cat-rist":
                dlg_gen.dept_combo.setCurrentIndex(i)
                break
        dlg_gen.price_spin.setValue(220.0)
        idx_ppn = dlg_gen.logic_combo.findData(PricingLogic.PER_PERSON_PER_NIGHT.value)
        assert idx_ppn >= 0
        dlg_gen.logic_combo.setCurrentIndex(idx_ppn)
        dlg_gen.qty_spin.setValue(1)
        dlg_gen.send_to_pms_cb.setChecked(True)
        dlg_gen._on_accept()

        spec_g = dlg_gen.get_selected_charge_spec()
        assert spec_g is not None
        assert spec_g["pms_product_id"] is None
        assert spec_g["name"] == "Cenone della Vigilia di Capodanno"
        assert spec_g["unit_price"] == 220.0
        assert spec_g["pricing_logic"] == PricingLogic.PER_PERSON_PER_NIGHT.value
        assert spec_g["pms_charge_category_id"] == "cat-rist"
        assert spec_g["send_to_pms"] is True
    finally:
        dlg_gen.close()


def test_supplement_row_and_remote_mapper_pos_roundtrip() -> None:
    """Verifica `SupplementRowComponent` custom/POS e round-trip completo `document_to_api_payload` / `api_payload_to_document`."""
    _ensure_qapp()
    spec = {
        "name": "Cenone della Vigilia di Capodanno",
        "pms_description": "Cenone San Silvestro",
        "unit_price": 220.0,
        "pricing_logic": PricingLogic.PER_PERSON_PER_NIGHT.value,
        "quantity": 1,
        "send_to_pms": True,
        "pms_product_id": None,
        "pms_charge_category_id": "cat-rist",
        "pms_charge_category_name": "RISTORANTE",
        "pms_vat_id": "vat-10",
        "pms_vat_rate": 10.0,
        "target_room_index": 0,
    }
    row = SupplementRowComponent(spec, is_custom_row=True)
    dom_item = row.to_domain(None, Language("IT"))
    assert dom_item is not None
    assert dom_item.supplement_id is None
    assert dom_item.snapshot_supplement_name == "Cenone della Vigilia di Capodanno"
    assert dom_item.pricing_logic == PricingLogic.PER_PERSON_PER_NIGHT
    assert dom_item.pms_charge_category_id == "cat-rist"
    assert dom_item.target_room_index == 0

    stay = StayPeriod(date(2026, 12, 30), date(2027, 1, 2))
    party = PartyComposition(adults=2, children=1, infants=0)
    doc = Document(
        id=99,
        kind=DocumentKind.CONFIRMATION,
        hash_id="C2026-9901",
        progressive_number=99,
        status_id=3,
        language=Language("IT"),
        guest_name=GuestName("Mario", "Rossi", phone="333", email="m@example.com"),
        stay_period=stay,
        party_composition=party,
        rooms=[
            RoomLineItem(
                room_type_id=1,
                board_basis_id=1,
                quantity=1,
                unit_price=120.0,
                rate_type=RateType.PER_NIGHT,
                snapshot_room_name="Standard",
                snapshot_room_description="",
                snapshot_board_name="B&B",
                snapshot_board_description="",
                occupancy=party,
            )
        ],
        supplements=[dom_item],
        meetings=[
            MeetingRoomLineItem(
                meeting_room_id=None,
                quantity=1,
                net_rate=100.0,
                vat_percentage=22.0,
                snapshot_meeting_room_name="Sala Bellini",
                duration_slot="Giornata",
                layout="Platea",
                occupancy_details="20 pax",
                meeting_date=date(2026, 12, 31),
                pms_product_id="p-meet",
                pms_charge_category_id="cat-meet",
                pms_charge_category_name="CONGRESSI",
                pms_vat_id="vat-22",
                send_to_pms=True,
            )
        ],
    )
    payload = document_to_api_payload(doc)
    rebuilt = api_payload_to_document(payload)
    assert len(rebuilt.supplements) == 1
    rs = rebuilt.supplements[0]
    assert rs.supplement_id is None
    assert rs.pms_charge_category_id == "cat-rist"
    assert rs.pms_description == "Cenone San Silvestro"
    assert rs.send_to_pms is True
    assert rs.target_room_index == 0
    assert rebuilt.meetings[0].pms_product_id == "p-meet"
    assert rebuilt.meetings[0].send_to_pms is True


def test_normalize_vat_rate_percent_and_department_display_label() -> None:
    """Verifica la normalizzazione delle aliquote IVA frazionarie TeamSystem e `display_label`."""
    assert normalize_vat_rate_percent(0.1) == 10.0
    assert normalize_vat_rate_percent(0.22) == 22.0
    assert normalize_vat_rate_percent(0.04) == 4.0
    assert normalize_vat_rate_percent(0) == 0.0
    assert normalize_vat_rate_percent(10.0) == 10.0
    assert normalize_vat_rate_percent(22.5) == 22.5
    assert normalize_vat_rate_percent(None) is None

    dept_10 = PmsPosDepartment(id="c1", name="CAMERA", default_vat_rate=0.1)
    dept_22 = PmsPosDepartment(id="c2", name="SALE MEETING", default_vat_rate=0.22)
    dept_zero = PmsPosDepartment(id="c3", name="BOLLI", default_vat_rate=0)
    assert dept_10.display_label == "CAMERA (IVA: 10%)"
    assert dept_22.display_label == "SALE MEETING (IVA: 22%)"
    assert dept_zero.display_label == "BOLLI (IVA: 0%)"


def test_supplement_row_uses_vertical_card_layout_and_keeps_domain_mapping() -> None:
    """Verifica che `SupplementRowComponent` adotti il layout a scheda verticale (`QVBoxLayout`) mantenendo `to_domain()`."""
    from PyQt6.QtWidgets import QVBoxLayout

    _ensure_qapp()
    spec = {
        "name": "Garage Coperto",
        "pms_description": "Garage Notturno",
        "unit_price": 18.0,
        "pricing_logic": PricingLogic.PER_NIGHT.value,
        "quantity": 1,
        "send_to_pms": True,
        "pms_charge_category_id": "cat-park",
        "pms_charge_category_name": "PARKING",
    }
    row = SupplementRowComponent(spec, is_custom_row=True)
    try:
        assert row.widget.objectName() == "suppCard"
        card_layout = row.widget.layout()
        assert isinstance(card_layout, QVBoxLayout)
        assert card_layout.count() == 3
        dom = row.to_domain(None, Language("IT"))
        assert dom is not None
        assert dom.snapshot_supplement_name == "Garage Coperto"
        assert dom.default_price == 18.0
        assert dom.pricing_logic == PricingLogic.PER_NIGHT
    finally:
        row.widget.close()


def test_confirmed_reservation_rate_update_preserves_existing_pms_code(monkeypatch) -> None:
    """Verifica che una prenotazione già confermata (`pms_inserted_at` presente) invii `existing_pms_code` al PMS."""
    from datetime import datetime
    from types import SimpleNamespace
    import api_sdk.remote_catalogs as remote_cat_mod
    import services.contracts.payments as payments_mod
    from features.quotes.remote_mapper import build_thin_client_pms_reservation_request
    from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
    from services.contracts.pms import PmsCapabilities

    _ensure_qapp()
    monkeypatch.setattr(remote_cat_mod.CatalogHttpCache, "get_items", staticmethod(lambda *_a, **_kw: ()))
    monkeypatch.setattr(remote_cat_mod.CatalogHttpCache, "get_system_settings", staticmethod(lambda *_a, **_kw: None))
    monkeypatch.setattr(payments_mod, "get_payment_verification", lambda **_kw: None)
    stay = StayPeriod(date(2026, 8, 10), date(2026, 8, 13))
    party = PartyComposition(adults=2, children=0, infants=0)
    doc = Document(
        id=101,
        kind=DocumentKind.CONFIRMATION,
        hash_id="C2026-1010",
        progressive_number=101,
        status_id=3,
        language=Language("IT"),
        guest_name=GuestName("Anna", "Verdi", phone="333", email="a@example.com"),
        stay_period=stay,
        party_composition=party,
        rooms=[
            RoomLineItem(
                room_type_id=1,
                board_basis_id=1,
                quantity=1,
                unit_price=140.0,
                rate_type=RateType.PER_NIGHT,
                snapshot_room_name="Superior",
                snapshot_room_description="",
                snapshot_board_name="B&B",
                snapshot_board_description="",
                occupancy=party,
            )
        ],
    )
    doc_payload = document_to_api_payload(doc)
    doc_payload["is_optioned"] = False
    doc_payload["pms_inserted_at"] = "2026-08-01T10:00:00"
    doc_payload["pms_insertion_notes"] = "Prenotazione (Codice PMS: 25151) inserita!"

    req = build_thin_client_pms_reservation_request(doc_payload, settings=SimpleNamespace())
    assert req.existing_pms_code == "25151"
    assert req.convert_existing_option is True
    assert req.is_optioned is False

    class _DummyService:
        """Servizio PMS minimale per istanziare `PmsInsertDialog` nei test (`_DummyService`)."""

        def get_capabilities(self) -> PmsCapabilities:
            """Restituisce capacità fittizie (`get_capabilities`)."""
            return PmsCapabilities(provider="teamsystem", display_name="TeamSystem PMS")

    monkeypatch.setattr(PmsInsertDialog, "_load_pms_payment_methods_async", lambda *a, **kw: None)
    dlg = PmsInsertDialog(
        req,
        _DummyService(),
        already_inserted_at=datetime(2026, 8, 1, 10, 0),
        already_inserted_notes="Prenotazione (Codice PMS: 25151) inserita!",
    )
    try:
        assert "Aggiorna prenotazione PMS esistente (#25151)" in dlg.convert_option_cb.text()
        assert "Converti e aggiorna opzione" not in dlg.convert_option_cb.text()
    finally:
        dlg.close()
