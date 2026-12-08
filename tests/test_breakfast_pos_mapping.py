"""Test per mappatura articoli POS TeamSystem nel Report Colazioni e nelle Impostazioni (`tests/test_breakfast_pos_mapping.py`)."""
from __future__ import annotations

from datetime import date

import pytest
from PyQt6.QtWidgets import QApplication

import features.breakfast.ui.breakfast_settings as bf_settings_mod
from features.breakfast.domain import BreakfastDayReport, BreakfastRoomItem, build_breakfast_pms_charges
from features.breakfast.ui.breakfast_settings import BreakfastSettingsPanel
from services.contracts.pms import PmsPosCatalog, PmsPosDepartment, PmsPosProduct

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


def test_build_breakfast_pms_charges_with_and_without_pos_mapping() -> None:
    """Verifica fallback automatico senza mappatura e propagazione ID/categoria POS con override tariffe preservati."""
    rm_ro = BreakfastRoomItem(
        room_number="101",
        reservation_id="rr-101",
        reservation_code="2026/101",
        booker_name="Mario Rossi",
        guest_names="Mario Rossi",
        board_name="Room Only",
        has_breakfast_included=False,
        adults_normal=2,
        children_normal=1,
        box_count=1,
        room_service=True,
        room_service_price_override=25.0,
    )
    rm_bb = BreakfastRoomItem(
        room_number="102",
        reservation_id="rr-102",
        reservation_code="2026/102",
        booker_name="Anna Verdi",
        guest_names="Anna Verdi",
        board_name="B&B",
        has_breakfast_included=True,
        adults_normal=2,
        room_service=True,
        room_service_price_override=None,
    )
    rep = BreakfastDayReport(
        query_date=date(2026, 12, 20),
        service_date=date(2026, 12, 21),
        rooms=[rm_ro, rm_bb],
    )

    # 1) Senza mappatura -> fallback automatico storico
    charges_def, unlinked = build_breakfast_pms_charges(
        rep,
        adult_price=12.0,
        child_price=6.0,
        box_price=6.0,
        room_service_price=20.0,
    )
    assert unlinked == []
    assert [c.charge_category_name for c in charges_def] == [
        "Colazione Extra",
        "Colazione Extra",
        "Colazione Extra",
        "Servizi",
        "Servizi",
    ]
    assert [c.description for c in charges_def] == [
        "Colazione Extra",
        "Colazione Extra Bambino",
        "Breakfast Box",
        "Room Service BB",
        "Room Service BB",
    ]
    assert charges_def[3].unit_price_eur == 25.0
    assert charges_def[4].unit_price_eur == 20.0

    # 2) Con mappatura POS -> ID prodotto/reparto/IVA propagati e tariffe effettive intatte
    charges_pos, _ = build_breakfast_pms_charges(
        rep,
        adult_price=14.0,
        child_price=7.0,
        box_price=6.0,
        room_service_price=20.0,
        pos_mapping={
            "pms_extra_breakfast_product_id": "prod-bf",
            "pms_extra_breakfast_category_id": "cat-rist",
            "pms_extra_breakfast_category_name": "RISTORANTE",
            "pms_extra_breakfast_vat_id": "vat-10",
            "pms_extra_breakfast_description": "Colazione Buffet",
            "pms_room_service_product_id": "prod-rs",
            "pms_room_service_category_id": "cat-srv",
            "pms_room_service_category_name": "SERVIZI",
            "pms_room_service_vat_id": "vat-10",
            "pms_room_service_description": "Room Service Colazione",
        },
    )
    assert charges_pos[0].pms_product_id == "prod-bf"
    assert charges_pos[0].charge_category_id == "cat-rist"
    assert charges_pos[0].charge_category_name == "RISTORANTE"
    assert charges_pos[0].vat_id == "vat-10"
    assert charges_pos[0].description == "Colazione Buffet"
    assert charges_pos[0].unit_price_eur == 14.0
    assert charges_pos[1].description == "Colazione Buffet (Bambino)"
    assert charges_pos[2].description == "Breakfast Box"
    assert charges_pos[3].pms_product_id == "prod-rs"
    assert charges_pos[3].charge_category_id == "cat-srv"
    assert charges_pos[3].description == "Room Service Colazione"
    assert charges_pos[3].unit_price_eur == 25.0  # override manuale per camera preservato


def test_breakfast_settings_panel_pos_combos_apply_price_and_save_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica popolamento combobox POS, pulsante 'Applica tariffa', salvataggio 10 chiavi e fallback ID assente."""
    _ensure_qapp()
    cat = PmsPosCatalog(
        departments=(
            PmsPosDepartment(id="cat-rist", name="RISTORANTE", default_vat_id="vat-10", default_vat_rate=10.0),
        ),
        products=(
            PmsPosProduct(
                id="prod-bf",
                description="Colazione Buffet",
                unit_price_eur=16.5,
                charge_category_id="cat-rist",
                charge_category_name="RISTORANTE",
                vat_id="vat-10",
                vat_rate=10.0,
            ),
        ),
    )

    import api_sdk.remote_catalogs as remote_cat_mod

    monkeypatch.setattr(
        remote_cat_mod.CatalogHttpCache,
        "get_pos_catalog",
        staticmethod(lambda **_kw: cat),
    )
    saved_batches: list[dict] = []
    monkeypatch.setattr(bf_settings_mod, "save_breakfast_settings_batch", lambda payload: saved_batches.append(dict(payload)))

    cfg_stub = {
        "breakfast_excel_path": "",
        "breakfast_delivery_channel": "email",
        "breakfast_email_recipients": "",
        "breakfast_whatsapp_recipients": "",
        "breakfast_weekly_delivery_channel": "email",
        "breakfast_weekly_summary_recipients": "",
        "breakfast_weekly_whatsapp_recipients": "",
        "breakfast_weekly_summary_subject": "Subj",
        "breakfast_daily_email_subject": "Daily",
        "breakfast_update_email_subject": "Update",
        "breakfast_whatsapp_template": "",
        "breakfast_weekly_summary_body": "",
        "breakfast_email_template": "Tpl",
        "breakfast_update_email_template": "Upd",
        "breakfast_min_adult_age": 10,
        "breakfast_min_child_age": 3,
        "breakfast_adult_price": 12.0,
        "breakfast_child_price": 6.0,
        "breakfast_box_price": 6.0,
        "breakfast_room_service_price": 20.0,
        "pms_extra_breakfast_product_id": "prod-bf",
        "pms_extra_breakfast_category_id": "cat-rist",
        "pms_extra_breakfast_category_name": "RISTORANTE",
        "pms_extra_breakfast_vat_id": "vat-10",
        "pms_extra_breakfast_description": "Colazione Buffet",
        # ID salvato non piu presente nel catalogo corrente -> fallback sintetico preservato
        "pms_room_service_product_id": "prod-rs-legacy",
        "pms_room_service_category_id": "cat-srv",
        "pms_room_service_category_name": "SERVIZI",
        "pms_room_service_vat_id": "vat-10",
        "pms_room_service_description": "Room Service Legacy",
    }
    monkeypatch.setattr(bf_settings_mod, "load_breakfast_settings", lambda: dict(cfg_stub))

    panel = BreakfastSettingsPanel()
    scroll = panel.setup_breakfast_tab()
    assert scroll is not None
    panel.load_breakfast_settings()

    assert panel.pms_extra_breakfast_pos_combo.currentData()["product_id"] == "prod-bf"
    assert panel.pms_room_service_pos_combo.currentData()["product_id"] == "prod-rs-legacy"

    panel._apply_extra_breakfast_pos_price()
    assert panel.pms_breakfast_adult_price_spin.value() == pytest.approx(16.5)

    panel.save_breakfast_settings(silent=True)
    assert len(saved_batches) == 1
    out = saved_batches[0]
    assert out["pms_extra_breakfast_product_id"] == "prod-bf"
    assert out["pms_extra_breakfast_category_name"] == "RISTORANTE"
    assert out["pms_room_service_product_id"] == "prod-rs-legacy"
    assert out["pms_room_service_description"] == "Room Service Legacy"
