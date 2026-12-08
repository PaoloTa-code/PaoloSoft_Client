"""Test per dialogo check-in Desktop PyQt6: anteprima addebito Auto, prompt `PS-CHK-011` e riepilogo inserimento PMS (`tests/test_checkin_dialog_parking_prompt.py`)."""
from __future__ import annotations

from typing import Any

import pytest
from PyQt6.QtWidgets import QApplication, QMessageBox

from core.exceptions import CheckinParkingConfirmationRequiredError
from features.checkin.ui.checkin_dialog import CheckinDesktopDialog
from services.contracts.pms import PmsPosCatalog, PmsPosDepartment, PmsPosProduct

_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza condivisa `QApplication` per i test PyQt6 (`_ensure_qapp`).

    Returns:
        QApplication: Applicazione Qt condivisa.
    """
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


def _sample_session(*, car_option: str = "1 Auto") -> dict[str, Any]:
    """Costruisce una sessione check-in completa pronta per l'invio a TeamSystem (`_sample_session`).

    Args:
        car_option (str): Valore `guarantee_meta['car_option']`.

    Returns:
        dict[str, Any]: Dizionario sessione check-in.
    """
    return {
        "id": "sess-pk-1",
        "pms_reserved_resource_id": "rr-1",
        "pms_reservation_id": "res-1",
        "pms_reservation_code": "2026/100",
        "room_number": "205",
        "room_type_label": "Deluxe",
        "arrival_date": "2026-12-20",
        "departure_date": "2026-12-23",
        "main_guest_name": "Luigi Bianchi",
        "expected_adults": 1,
        "expected_children": 0,
        "status": "QUEUED_FOR_PC",
        "has_auth_form_signed": False,
        "guarantee_meta": {"car_option": car_option} if car_option is not None else {},
        "guests": [
            {
                "id": "g-1",
                "slot_index": 1,
                "guest_type": "SINGLE_GUEST",
                "ocr_status": "DONE",
                "data": {
                    "guest_type": "SINGLE_GUEST",
                    "first_name": "Luigi",
                    "last_name": "Bianchi",
                    "gender": "MALE",
                    "birth_date": "1985-04-10",
                    "birth_address": {"country_id": "c-it", "country_name": "Italia"},
                    "residence_address": {"country_id": "c-it", "country_name": "Italia"},
                    "citizenship_country_id": "c-it",
                    "citizenship_name": "Italia",
                    "document": {
                        "document_id": "doc-cie",
                        "document_ps_code": "IDELE",
                        "number": "CA12345AA",
                        "expiration_date": "2032-01-01",
                    },
                },
            }
        ],
    }


def test_checkin_dialog_car_preview_and_ps_chk_011_prompt_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica formattazione anteprima Auto in header e retry automatico con prompt su `PS-CHK-011`."""
    _ensure_qapp()
    monkeypatch.setattr(CheckinDesktopDialog, "_run_async", False)

    pos_cat = PmsPosCatalog(
        departments=(PmsPosDepartment(id="cat-park", name="PARKING", default_vat_id="v10", default_vat_rate=10.0),),
        products=(
            PmsPosProduct(
                id="p-auto",
                description="Garage Auto",
                unit_price_eur=15.0,
                charge_category_id="cat-park",
                charge_category_name="PARKING",
                vat_id="v10",
                vat_rate=10.0,
            ),
        ),
    )
    import api_sdk.remote_catalogs as remote_cat_mod

    monkeypatch.setattr(remote_cat_mod.CatalogHttpCache, "get_pos_catalog", staticmethod(lambda **_kw: pos_cat))

    submit_calls: list[dict[str, Any]] = []
    info_popups: list[tuple[str, str]] = []
    monkeypatch.setattr(
        QMessageBox,
        "information",
        lambda _p, title, text, *_a, **_k: info_popups.append((str(title), str(text))) or QMessageBox.StandardButton.Ok,
    )

    class _FakeCheckinClient:
        """Client HTTP check-in fittizio per testare flusso prompt `PS-CHK-011`."""

        def get_parking_mapping(self) -> dict[str, str]:
            """Restituisce mappatura con solo `auto` configurato."""
            return {"auto": "p-auto", "van": "", "bus": "", "moto": ""}

        def patch_guest_slot(self, *_args, **_kwargs) -> dict[str, Any]:
            """Simula salvataggio slot ospite."""
            return {}

        def submit_to_pms(self, session_id: str, **kwargs: Any) -> dict[str, Any]:
            """Solleva `PS-CHK-011` al primo invio senza override, poi completa l'invio."""
            submit_calls.append({"session_id": session_id, **kwargs})
            if "car_option_override" not in kwargs and not kwargs.get("skip_parking_charge"):
                raise CheckinParkingConfirmationRequiredError(
                    "Selezionare Auto prima dell'invio.",
                    details={"reason": "CAR_OPTION_EMPTY", "nights": 3, "car_option": ""},
                )
            chosen = kwargs.get("car_option_override") or ""
            return {
                "ok": True,
                "session": _sample_session(car_option=chosen),
                "attachments": {"uploaded": 0, "skipped": 0},
                "parking_charge": (
                    {"status": "SKIPPED_BY_OPERATOR", "message": "Saltato"}
                    if kwargs.get("skip_parking_charge")
                    else {
                        "status": "INSERTED",
                        "description": "Garage Auto",
                        "quantity": 3,
                        "unit_price_eur": 15.0,
                        "total_eur": 45.0,
                    }
                ),
                "message": "1 ospite registrato in Alloggi.",
            }

        def list_sessions(self, **_kwargs) -> list[dict[str, Any]]:
            """Restituisce una lista vuota per `refresh_sessions`."""
            return []

    dlg = CheckinDesktopDialog(client=_FakeCheckinClient(), autoload=False)  # type: ignore[arg-type]
    try:
        # 1) Anteprima header per tutti i casi
        assert "3 notti × € 15,00 = € 45,00" in dlg._format_car_option_preview(_sample_session(car_option="1 Auto"))
        assert "No Auto" in dlg._format_car_option_preview(_sample_session(car_option="No Auto"))
        assert "non mappato ⚠️" in dlg._format_car_option_preview(_sample_session(car_option="1 Van"))
        assert "Non specificata ⚠️" in dlg._format_car_option_preview(_sample_session(car_option=""))

        dlg._parking_mapping = {}
        assert dlg._format_car_option_preview(_sample_session(car_option="")) == ""
        dlg._parking_mapping = None

        # 2) Carica sessione con Auto vuota -> submit triggers prompt -> retry con "1 Auto"
        dlg._load_session_into_editor(_sample_session(car_option=""))
        prompt_calls: list[str] = []
        monkeypatch.setattr(
            dlg,
            "_prompt_parking_confirmation",
            lambda exc: prompt_calls.append(str(exc.code)) or ("1 Auto", False),
        )
        dlg._submit_current_session_to_pms()

        assert prompt_calls == ["PS-CHK-011"]
        assert len(submit_calls) == 2
        assert submit_calls[1]["car_option_override"] == "1 Auto"
        assert info_popups
        assert "Parcheggio PMS: Inserito — Garage Auto" in info_popups[-1][1]

        # 3) Secondo scenario: operatore sceglie 'Invia senza addebito parcheggio'
        submit_calls.clear()
        dlg._load_session_into_editor(_sample_session(car_option=""))
        monkeypatch.setattr(dlg, "_prompt_parking_confirmation", lambda _exc: (None, True))
        dlg._submit_current_session_to_pms()
        assert len(submit_calls) == 2
        assert submit_calls[1]["skip_parking_charge"] is True
    finally:
        dlg.close()
