"""Test UI e contabile per la tabella addebiti POS in `PmsInsertDialog` (`tests/test_pms_insert_dialog_pos_charges.py`)."""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

import pytest
from PyQt6.QtWidgets import QApplication, QCheckBox, QComboBox

from core.localization import Language
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DiscountType, DocumentKind, PricingLogic, RateType
from features.quotes.domain.line_items import AbstractSupplement, RoomLineItem
from features.quotes.domain.value_objects import Discount, GuestName, PartyComposition, StayPeriod
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
from services.contracts.pms import (
    PmsBillChargeItem,
    PmsInsertionResult,
    PmsReservationRequest,
    PmsRoomReservationItem,
)

_QAPP_REF: Optional[QApplication] = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza condivisa `QApplication` per i test PyQt6 (`_ensure_qapp`).

    Returns:
        QApplication: Applicazione Qt attiva.
    """
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


@pytest.fixture(autouse=True)
def _sync_pms_dialog(monkeypatch: pytest.MonkeyPatch) -> None:
    """Disattiva thread async e letture template remote nei test `PmsInsertDialog` (`_sync_pms_dialog`).

    Args:
        monkeypatch (pytest.MonkeyPatch): Fixture pytest per override temporanei.
    """
    monkeypatch.setattr(PmsInsertDialog, "_run_async", False)
    monkeypatch.setattr(PmsInsertDialog, "_load_option_release_note_template", staticmethod(lambda: ""))


class _StubPmsService:
    """Stub servizio PMS che cattura richieste inviate (`_StubPmsService`)."""

    provider_name = "TeamSystem Test"

    def __init__(self) -> None:
        """Inizializza elenco richieste catturate (`__init__`)."""
        self.captured: list[PmsReservationRequest] = []

    def as_pms_client(self, **_kwargs: Any) -> "_StubPmsService":
        """Restituisce l'istanza corrente (`as_pms_client`).

        Returns:
            _StubPmsService: Istanza stub.
        """
        return self

    def list_payment_methods(self, **_kwargs: Any) -> list[Any]:
        """Restituisce elenco vuoto modalità di pagamento (`list_payment_methods`).

        Returns:
            list[Any]: Lista vuota.
        """
        return []

    def insert_reservation(self, request: PmsReservationRequest, progress_cb: Optional[Any] = None) -> PmsInsertionResult:
        """Cattura la richiesta e restituisce esito positivo (`insert_reservation`).

        Args:
            request (PmsReservationRequest): Richiesta completa di camere e `bill_charges`.
            progress_cb (Optional[Any]): Callback opzionale.

        Returns:
            PmsInsertionResult: Esito positivo simulato.
        """
        _ = progress_cb
        self.captured.append(request)
        return PmsInsertionResult(success=True, message="OK", pms_reference="2026/888", charges_inserted_count=len(request.bill_charges))


def _make_source_doc_and_request(*, is_optioned: bool, quantity_rooms: int = 1) -> tuple[Document, PmsReservationRequest]:
    """Costruisce coppia `(Document, PmsReservationRequest)` con supplemento POS a pagamento e omaggio `0,00 €` (`_make_source_doc_and_request`).

    Args:
        is_optioned (bool): `True` per Opzione, `False` per Conferma.
        quantity_rooms (int): Numero di camere nella richiesta (per testare selettore conto camera).

    Returns:
        tuple[Document, PmsReservationRequest]: Documento sorgente e richiesta PMS.
    """
    stay = StayPeriod(date(2026, 12, 20), date(2026, 12, 22))
    party = PartyComposition(adults=2, children=0, infants=0)
    room_dom = RoomLineItem(
        room_type_id=1,
        board_basis_id=1,
        quantity=quantity_rooms,
        unit_price=100.0,
        rate_type=RateType.PER_NIGHT,
        snapshot_room_name="Deluxe",
        snapshot_room_description="",
        snapshot_board_name="B&B",
        snapshot_board_description="",
        occupancy=party,
    )
    garage_dom = AbstractSupplement.create(
        None,
        1,
        15.0,
        PricingLogic.PER_NIGHT,
        "Garage",
        "",
        pms_product_id="p-gar",
        pms_charge_category_id="cat-park",
        pms_charge_category_name="PARKING",
        pms_vat_id="vat-10",
        pms_vat_rate=10.0,
        pms_description="Garage Auto",
        send_to_pms=True,
    )
    omaggio_dom = AbstractSupplement.create(
        None,
        1,
        0.0,
        PricingLogic.PER_STAY,
        "Bottiglia Benvenuto",
        "",
        pms_product_id="p-wine",
        pms_charge_category_id="cat-bar",
        pms_charge_category_name="BAR",
        pms_vat_id="vat-22",
        pms_vat_rate=22.0,
        pms_description="Bottiglia Omaggio",
        send_to_pms=True,
    )
    doc = Document(
        id=55,
        kind=DocumentKind.QUOTATION if is_optioned else DocumentKind.CONFIRMATION,
        hash_id="Q-55" if is_optioned else "C-55",
        progressive_number=55,
        status_id=1 if is_optioned else 3,
        language=Language("IT"),
        guest_name=GuestName("Mario", "Rossi", phone="333", email="m@example.com"),
        stay_period=stay,
        party_composition=party,
        rooms=[room_dom],
        supplements=[garage_dom, omaggio_dom],
        discount=Discount(DiscountType.FIXED, 20.0),
    )

    room_item = PmsRoomReservationItem(
        room_name="Deluxe",
        rate_plan_name="BAR",
        board_basis_name="B&B",
        check_in=date(2026, 12, 20),
        check_out=date(2026, 12, 22),
        adults=2,
        children=0,
        infants=0,
        quantity=quantity_rooms,
        list_total_price=200.0 * quantity_rooms,
        agreed_total_price=200.0 * quantity_rooms - 20.0,
        pms_room_code="DLX",
    )
    garage_chg = PmsBillChargeItem(
        charge_category_name="PARKING",
        description="Garage Auto",
        unit_price_eur=15.0,
        quantity=2,
        competence_date=date(2026, 12, 20),
        charge_category_id="cat-park",
        vat_id="vat-10",
        pms_product_id="p-gar",
    )
    req = PmsReservationRequest(
        document_id=55,
        document_hash=doc.hash_id,
        source_quote_hash="Q-55",
        first_name="Mario",
        last_name="Rossi",
        email="m@example.com",
        phone="333",
        check_in=date(2026, 12, 20),
        check_out=date(2026, 12, 22),
        rooms=(room_item,),
        rate_plan_name="BAR",
        reservation_note="",
        is_optioned=is_optioned,
        register_deposit=False,
        bill_charges=(garage_chg,),
    )
    return doc, req


def test_pms_insert_dialog_shows_pos_on_option_excludes_complimentary_and_toggles() -> None:
    """Verifica tabella POS su Opzione, riga omaggio `0,00 €` disabilitata, deselezione e quadratura banner."""
    _ensure_qapp()
    doc_opt, req_opt = _make_source_doc_and_request(is_optioned=True, quantity_rooms=1)
    dlg = PmsInsertDialog(
        request=req_opt,
        pms_service=_StubPmsService(),
        source_doc=doc_opt,
        doc_grand_total=doc_opt.grand_total,
    )
    try:
        # 1 riga POS a pagamento + 1 riga omaggio 0,00 €
        assert dlg.pos_charges_table.rowCount() == 2
        assert dlg.pos_charges_table.item(0, 1).text() == "Garage Auto"
        assert "Incluso" in dlg.pos_charges_table.item(1, 4).text()

        # Riga omaggio ha checkbox disabilitata ed è esclusa da get_selected_bill_charges()
        comp_cb = dlg.pos_charges_table.cellWidget(1, 0).findChild(QCheckBox)
        assert comp_cb is not None
        assert comp_cb.isEnabled() is False
        assert comp_cb.isChecked() is False

        sel_initial = dlg.get_selected_bill_charges()
        assert len(sel_initial) == 1
        assert sel_initial[0].description == "Garage Auto"
        assert "Addebiti POS € 30.00" in dlg.pos_reconcile_lbl.text()

        # Deselezionando Garage, get_selected_bill_charges() si svuota e il banner aggiorna
        pay_cb = dlg.pos_charges_table.cellWidget(0, 0).findChild(QCheckBox)
        assert pay_cb is not None
        pay_cb.setChecked(False)
        assert dlg.get_selected_bill_charges() == ()
        assert "Addebiti POS € 0.00" in dlg.pos_reconcile_lbl.text()
    finally:
        dlg.close()


def test_pms_insert_dialog_multiroom_account_selector_on_confirmation() -> None:
    """Verifica scelta conto destinazione multi-camera (`Camera 2`) su Conferma."""
    _ensure_qapp()
    doc_conf, req_conf = _make_source_doc_and_request(is_optioned=False, quantity_rooms=2)
    dlg = PmsInsertDialog(
        request=req_conf,
        pms_service=_StubPmsService(),
        source_doc=doc_conf,
        doc_grand_total=doc_conf.grand_total,
    )
    try:
        combo = dlg.pos_charges_table.cellWidget(0, 5)
        assert isinstance(combo, QComboBox)
        assert combo.isEnabled() is True
        idx_cam2 = combo.findData(1)
        assert idx_cam2 >= 0
        combo.setCurrentIndex(idx_cam2)
        selected = dlg.get_selected_bill_charges()
        assert len(selected) == 1
        assert selected[0].target_room_index == 1
    finally:
        dlg.close()
