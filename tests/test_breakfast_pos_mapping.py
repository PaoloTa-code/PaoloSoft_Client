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


def test_breakfast_removal_candidates_and_dialog_sync_deletion_flow(monkeypatch) -> None:
    """Verifica generazione candidati di rimozione e flusso UI di sincronizzazione/eliminazione addebiti PMS."""
    from datetime import date
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication, QMessageBox
    import features.breakfast.config as bf_cfg_mod
    import features.breakfast.ui.breakfast_dialog as bf_dlg_mod
    from features.breakfast.domain import (
        BreakfastDayReport,
        BreakfastRoomItem,
        build_breakfast_pms_removal_candidates,
    )
    from features.breakfast.ui.breakfast_dialog import BreakfastReportDialog
    from services.contracts.pms import PmsBillChargeOutcome, PmsBillChargesBatchResult

    _app = QApplication.instance() or QApplication([])

    report = BreakfastDayReport(
        query_date=date(2026, 8, 12),
        service_date=date(2026, 8, 12),
        rooms=[
            BreakfastRoomItem(
                room_number="101",
                reservation_code="res-101",
                reservation_id="rr-101",
                booker_name="Rossi Mario",
                guest_names="Rossi Mario",
                board_name="BB",
                has_breakfast_included=True,
                adults_normal=2,
                room_service=True,
            ),
            BreakfastRoomItem(
                room_number="102",
                reservation_code="res-102",
                reservation_id="rr-102",
                booker_name="Bianchi Luca",
                guest_names="Bianchi Luca",
                board_name="RO",
                has_breakfast_included=False,
                adults_normal=0,
                children_normal=0,
                box_count=0,
                room_service=False,
            ),
            BreakfastRoomItem(
                room_number="103",
                reservation_code="",
                reservation_id="",
                booker_name="Manuale",
                guest_names="Manuale",
                board_name="RO",
                has_breakfast_included=False,
            ),
        ],
    )

    candidates = build_breakfast_pms_removal_candidates(
        report,
        pos_mapping={
            "pms_room_service_category_id": "cat-srv",
            "pms_room_service_category_name": "Servizi",
            "pms_room_service_description": "Room Service BB",
            "pms_extra_breakfast_category_id": "cat-rist",
            "pms_extra_breakfast_category_name": "RISTORANTE",
            "pms_extra_breakfast_description": "Colazione Buffet",
        },
    )
    # 101 ha RS attivo (nessun candidato), 102 è RO con tutto a 0 -> RS + Adulto + Bambino + Box, 103 non collegata al PMS -> esclusa
    assert all(c.room_number == "102" for c in candidates)
    assert {c.description for c in candidates} == {
        "Room Service BB",
        "Colazione Buffet",
        "Colazione Buffet (Bambino)",
        "Breakfast Box",
    }

    # Test dialogo completo: caricamento baseline con Room Service attivo -> rimozione spunta -> chiamata delete_bill_charges
    monkeypatch.setattr(bf_cfg_mod, "load_breakfast_settings", lambda: {})
    monkeypatch.setattr(bf_dlg_mod, "load_breakfast_settings", lambda: {})
    monkeypatch.setattr(BreakfastReportDialog, "_init_default_dates", lambda self: None)
    monkeypatch.setattr(BreakfastReportDialog, "_record_baseline_and_ledger", lambda *a, **kw: True)
    monkeypatch.setattr(
        QMessageBox,
        "question",
        staticmethod(lambda *a, **kw: QMessageBox.StandardButton.Yes),
    )
    info_titles: list[str] = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        staticmethod(lambda _p, title, _msg, *a, **kw: info_titles.append(str(title)) or QMessageBox.StandardButton.Ok),
    )

    deleted_calls: list[list[Any]] = []
    inserted_calls: list[list[Any]] = []

    class _StubPmsClient:
        """Client PMS fittizio per catturare `delete_bill_charges` e `insert_bill_charges` (`_StubPmsClient`)."""

        def delete_bill_charges(self, charges: list[Any], **_kw: Any) -> PmsBillChargesBatchResult:
            """Registra gli addebiti passati a `delete_bill_charges` (`delete_bill_charges`)."""
            deleted_calls.append(list(charges))
            return PmsBillChargesBatchResult(
                success=True,
                deleted_count=len(charges),
                items=tuple(
                    PmsBillChargeOutcome(
                        room_number=c.room_number,
                        description=c.description,
                        charge_category_name=c.charge_category_name,
                        quantity=c.quantity,
                        unit_price_eur=c.unit_price_eur,
                        total_eur=c.total_eur,
                        status="DELETED",
                        message="Rimosso",
                    )
                    for c in charges
                ),
            )

        def insert_bill_charges(self, charges: list[Any], **_kw: Any) -> PmsBillChargesBatchResult:
            """Registra gli addebiti passati a `insert_bill_charges` (`insert_bill_charges`)."""
            inserted_calls.append(list(charges))
            return PmsBillChargesBatchResult(success=True, inserted_count=len(charges))

    class _StubPmsService:
        """Servizio PMS fittizio per `BreakfastReportDialog` (`_StubPmsService`)."""

        def get_client(self, headless_override: Any = None) -> _StubPmsClient:
            """Restituisce lo stub client PMS (`get_client`)."""
            return _StubPmsClient()

    dlg = BreakfastReportDialog(pms_service=_StubPmsService())
    dlg._run_async = False
    try:
        initial_report = BreakfastDayReport(
            query_date=date(2026, 8, 12),
            service_date=date(2026, 8, 12),
            rooms=[report.rooms[0]],
        )
        dlg.report = initial_report
        dlg._populate_table_from_report(initial_report)
        assert len(dlg._pms_charge_baseline) == 1
        assert "(1)" in dlg.btn_insert_pms.text()

        # L'operatore toglie la spunta Room Service sulla camera 101
        rs_cb, _rs_spin = dlg._row_rs_widgets(0)
        assert rs_cb is not None
        rs_cb.setChecked(False)
        dlg._refresh_summary_and_pending()
        assert "Rimuovi da PMS (1)" in dlg.btn_insert_pms.text()

        dlg.insert_charges_to_pms()
        assert len(deleted_calls) == 1
        assert len(deleted_calls[0]) == 1
        assert deleted_calls[0][0].room_number == "101"
        assert deleted_calls[0][0].description == "Room Service BB"
        assert inserted_calls == []
        assert dlg._pms_charge_baseline == {}
        assert any("Rimossi" in t for t in info_titles)
    finally:
        dlg.close()
