"""Test di tutela fiscale e contabile per `PmsInsertDialog` (`tests/test_pms_insert_dialog_fiscal_safety.py`).

Verifica i vincoli inderogabili definiti in `AGENTS.md`:
- Modalità Assistita (`auto_confirm_deposit=False`) sempre attiva di default.
- Pre-attivazione `Inserisci Caparra Confirmatoria` solo su conferma/conversione con importo verificato/esplicito > 0.
- Disattivazione caparra resetta `auto_emit_deposit_cb` e disabilita controlli correlati.
- Richiesta obbligatoria di conferma modale esplicita prima dell'emissione fiscale automatica.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

import pytest
from PyQt6.QtWidgets import QApplication, QMessageBox

from core.progress_utils import compute_clamped_step_progress
from features.quotes.domain.pms import (
    PmsInsertionResult,
    PmsReservationRequest,
    PmsRoomReservationItem,
)
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog

_QAPP_REF: Optional[QApplication] = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza `QApplication` condivisa per i test PyQt6 (`_ensure_qapp`).

    Returns:
        QApplication: Applicazione Qt attiva.
    """
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


def _make_sample_request(**overrides: Any) -> PmsReservationRequest:
    """Costruisce un `PmsReservationRequest` valido con override opzionali (`_make_sample_request`).

    Args:
        **overrides (Any): Campi da sovrascrivere nella dataclass.

    Returns:
        PmsReservationRequest: Richiesta prenotazione valida.
    """
    room = PmsRoomReservationItem(
        room_name="Standard Matrimoniale",
        rate_plan_name="Standard",
        board_basis_name="B&B",
        check_in=date(2026, 12, 20),
        check_out=date(2026, 12, 22),
        adults=2,
        children=0,
        infants=0,
        quantity=1,
        list_total_price=300.0,
        agreed_total_price=300.0,
        pms_room_code="STD_MAT",
    )
    base: dict[str, Any] = {
        "document_id": 101,
        "document_hash": "C2026-0099",
        "source_quote_hash": "Q2026-0099",
        "first_name": "Mario",
        "last_name": "Rossi",
        "email": "mario@example.com",
        "phone": "+39 333 1234567",
        "check_in": date(2026, 12, 20),
        "check_out": date(2026, 12, 22),
        "rooms": (room,),
        "rate_plan_name": "Standard",
        "reservation_note": "Nota test",
        "is_optioned": False,
        "register_deposit": True,
        "deposit_amount": None,
        "payment_verified_amount": None,
        "auto_confirm_deposit": False,
        "operator_confirmed_fiscal_emission": False,
    }
    base.update(overrides)
    return PmsReservationRequest(**base)


class _FakePmsClient:
    """Stub client PMS che registra le richieste ricevute (`_FakePmsClient`).

    Attributes:
        provider_name (str): Nome del provider simulato.
        captured_requests (list[PmsReservationRequest]): Richieste ricevute in `insert_reservation`.
    """

    provider_name = "TeamSystem Test Stub"

    def __init__(self) -> None:
        """Inizializza lo stub vuoto (`__init__`)."""
        self.captured_requests: list[PmsReservationRequest] = []

    def as_pms_client(self, **_kwargs: Any) -> "_FakePmsClient":
        """Restituisce sé stesso come client PMS (`as_pms_client`).

        Args:
            **_kwargs (Any): Parametri opzionali ignorati.

        Returns:
            _FakePmsClient: Istanza corrente.
        """
        return self

    def list_payment_methods(self, **_kwargs: Any) -> list[Any]:
        """Restituisce elenco vuoto di modalità di pagamento (`list_payment_methods`).

        Args:
            **_kwargs (Any): Parametri opzionali ignorati.

        Returns:
            list[Any]: Lista vuota.
        """
        return []

    def insert_reservation(
        self,
        request: PmsReservationRequest,
        progress_cb: Optional[Any] = None,
    ) -> PmsInsertionResult:
        """Registra la richiesta e restituisce esito positivo (`insert_reservation`).

        Args:
            request (PmsReservationRequest): Richiesta di inserimento inviata dal dialogo.
            progress_cb (Optional[Any]): Eventuale callback avanzamento.

        Returns:
            PmsInsertionResult: Risultato positivo simulato.
        """
        self.captured_requests.append(request)
        if progress_cb is not None:
            progress_cb(5, 10, "Simulazione inserimento")
        return PmsInsertionResult(success=True, message="Prenotazione creata (stub)", pms_reference="TS-999")


@pytest.fixture(autouse=True)
def _sync_pms_dialog(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forza esecuzione sincrona e neutralizza lettura cache remota in `PmsInsertDialog` (`_sync_pms_dialog`).

    Args:
        monkeypatch (pytest.MonkeyPatch): Fixture pytest per override temporanei.
    """
    monkeypatch.setattr(PmsInsertDialog, "_run_async", False)
    monkeypatch.setattr(PmsInsertDialog, "_load_option_release_note_template", staticmethod(lambda: ""))


def test_pms_insert_dialog_assisted_mode_default_and_deposit_precheck_rules() -> None:
    """Verifica default modalità assistita e pre-attivazione caparra solo con pagamento verificato/esplicito e non opzione (`test_pms_insert_dialog_assisted_mode_default_and_deposit_precheck_rules`)."""
    _ensure_qapp()
    fake = _FakePmsClient()

    # Caso 1: Conferma senza pagamento verificato -> caparra NON pre-attivata, auto-emit spento e disabilitato
    dlg_unpaid = PmsInsertDialog(
        request=_make_sample_request(payment_verified_amount=0.0, deposit_amount=None, register_deposit=True),
        pms_service=fake,
    )
    try:
        assert dlg_unpaid.register_deposit_cb.isChecked() is False
        assert dlg_unpaid.auto_emit_deposit_cb.isChecked() is False
        assert dlg_unpaid.auto_emit_deposit_cb.isEnabled() is False
        assert dlg_unpaid.deposit_amount_spin.isEnabled() is False
    finally:
        dlg_unpaid.close()

    # Caso 2: Conferma con pagamento verificato > 0 -> caparra pre-attivata, MA auto_emit_deposit_cb SPENTO!
    dlg_paid = PmsInsertDialog(
        request=_make_sample_request(payment_verified_amount=150.0, register_deposit=True),
        pms_service=fake,
    )
    try:
        assert dlg_paid.register_deposit_cb.isChecked() is True
        assert dlg_paid.deposit_amount_spin.value() == pytest.approx(150.0)
        assert dlg_paid.auto_emit_deposit_cb.isChecked() is False
        assert dlg_paid.auto_emit_deposit_cb.isEnabled() is True

        # Se l'operatore spunta auto-emit e poi disattiva la caparra, auto-emit deve azzerarsi!
        dlg_paid.auto_emit_deposit_cb.setChecked(True)
        assert dlg_paid.auto_emit_deposit_cb.isChecked() is True
        dlg_paid.register_deposit_cb.setChecked(False)
        assert dlg_paid.auto_emit_deposit_cb.isChecked() is False
        assert dlg_paid.auto_emit_deposit_cb.isEnabled() is False
        assert dlg_paid.deposit_amount_spin.isEnabled() is False
    finally:
        dlg_paid.close()

    # Caso 3: Opzione -> caparra sempre disattivata e sezione nascosta anche con importo valorizzato
    dlg_opt = PmsInsertDialog(
        request=_make_sample_request(
            is_optioned=True,
            option_expiration_date=date(2026, 12, 18),
            payment_verified_amount=150.0,
            register_deposit=True,
        ),
        pms_service=fake,
    )
    try:
        assert dlg_opt.register_deposit_cb.isChecked() is False
        assert dlg_opt.register_deposit_cb.isEnabled() is False
        assert dlg_opt.deposit_row_container.isHidden() is True
    finally:
        dlg_opt.close()


def test_pms_insert_dialog_requires_explicit_fiscal_confirmation_modal_for_auto_emit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica che l'emissione fiscale automatica richieda conferma esplicita `Yes` nel modal di tutela fiscale (`test_pms_insert_dialog_requires_explicit_fiscal_confirmation_modal_for_auto_emit`)."""
    _ensure_qapp()
    fake = _FakePmsClient()
    question_prompts: list[str] = []
    info_calls: list[str] = []

    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda _p, _t, txt, *_a, **_k: (info_calls.append(str(txt)), QMessageBox.StandardButton.Ok)[1],
    )

    dlg = PmsInsertDialog(
        request=_make_sample_request(payment_verified_amount=200.0, register_deposit=True),
        pms_service=fake,
    )
    try:
        # 1. Modalità assistita (default): nessuna modale fiscale, flag auto_confirm_deposit=False
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda _p, _t, txt, *_a, **_k: (question_prompts.append(str(txt)), QMessageBox.StandardButton.No)[1],
        )
        dlg.start_insertion()
        assert len(question_prompts) == 0
        assert len(fake.captured_requests) == 1
        req_assisted = fake.captured_requests[0]
        assert req_assisted.register_deposit is True
        assert req_assisted.auto_confirm_deposit is False
        assert req_assisted.operator_confirmed_fiscal_emission is False

        # 2. Auto-emit attivato + operatore clicca NO -> inserimento annullato!
        fake.captured_requests.clear()
        dlg.auto_emit_deposit_cb.setChecked(True)
        dlg.start_insertion()
        assert len(question_prompts) == 1
        assert "200.00" in question_prompts[0]
        assert len(fake.captured_requests) == 0

        # 3. Auto-emit attivato + operatore clicca YES -> entrambi i flag fiscali True!
        monkeypatch.setattr(
            QMessageBox,
            "question",
            lambda _p, _t, txt, *_a, **_k: (question_prompts.append(str(txt)), QMessageBox.StandardButton.Yes)[1],
        )
        dlg.start_insertion()
        assert len(fake.captured_requests) == 1
        req_fiscal = fake.captured_requests[0]
        assert req_fiscal.auto_confirm_deposit is True
        assert req_fiscal.operator_confirmed_fiscal_emission is True
    finally:
        dlg.close()


def test_compute_clamped_step_progress_never_reaches_100_before_completion() -> None:
    """Verifica che `compute_clamped_step_progress` mantenga la barra sotto il 100% fino al completamento reale (`test_compute_clamped_step_progress_never_reaches_100_before_completion`)."""
    assert compute_clamped_step_progress(0, 10, 6) == (10, 0)
    assert compute_clamped_step_progress(5, 10, 10) == (10, 5)
    assert compute_clamped_step_progress(10, 10, 10) == (10, 9)
    assert compute_clamped_step_progress(15, 10, 10) == (10, 9)
    assert compute_clamped_step_progress(3, 0, 8) == (8, 3)
