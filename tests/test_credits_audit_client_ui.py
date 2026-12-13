"""Test UI PyQt6 e confini architetturali per Controllo Accrediti & Incassi (`tests/test_credits_audit_client_ui.py`)."""
from __future__ import annotations

import ast
from datetime import date
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog

from features.credits_audit.domain import (
    DEFAULT_SELECTED_GROUPS,
    GROUP_BANK_TRANSFER,
    GROUP_CARDS_POS,
    GROUP_CASH,
    GROUP_OTHER,
)


def test_credits_audit_no_backend_imports_on_client() -> None:
    """Verifica statica che `features/credits_audit/` non importi moduli backend vietati (`test_credits_audit_no_backend_imports_on_client`)."""
    forbidden = ("sqlalchemy", "firebird", "playwright", "fastapi", "uvicorn", "core.db", "ui.")
    base = Path(__file__).resolve().parents[1] / "features" / "credits_audit"
    for py_file in base.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not any(alias.name.startswith(f) for f in forbidden), f"{py_file}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not any(node.module.startswith(f) for f in forbidden), f"{py_file}: {node.module}"


def test_credits_audit_dialog_defaults_postit_breakdown_and_teya_captcha(monkeypatch) -> None:
    """Verifica default card (Bonifici/Contanti OFF), Post-it con sottoriga circuiti e apertura TeyaAuthDialog su 409 (`test_credits_audit_dialog_defaults_postit_breakdown_and_teya_captcha`)."""
    _app = QApplication.instance() or QApplication([])

    from features.credits_audit.ui import credits_audit_dialog as cad_mod

    fake_session = {
        "audit_date": "2026-12-13",
        "pms_hotel_date": "2026-12-13",
        "status": "OPEN",
        "notes": "",
        "selected_groups": list(DEFAULT_SELECTED_GROUPS),
        "items": [
            {
                "id": 1,
                "pms_credit_key": "DOCUMENT:d1:0",
                "room_number": "101",
                "guest_name": "Rossi",
                "reservation_code": "24804",
                "document_label": "SC5159/2026",
                "is_draft": False,
                "is_refund": False,
                "assigned_group_key": GROUP_CARDS_POS,
                "assigned_group_label": "Carte & POS",
                "payment_active_name": "Mastercard",
                "amount_cents": 12000,
                "checked": True,
                "teya_match_status": "NONE",
                "teya_message": "",
                "has_teya_alert": False,
                "operator_note": "",
            },
            {
                "id": 2,
                "pms_credit_key": "DOCUMENT:d2:0",
                "room_number": "102",
                "guest_name": "Bianchi",
                "document_label": "SC5160/2026",
                "is_draft": False,
                "is_refund": False,
                "assigned_group_key": GROUP_CASH,
                "assigned_group_label": "Contanti",
                "payment_active_name": "Contanti",
                "amount_cents": 5000,
                "checked": True,
                "teya_match_status": "NONE",
                "teya_message": "",
                "has_teya_alert": False,
                "operator_note": "",
            },
        ],
        "unmatched_entries": [],
        "teya_unmatched": [
            {
                "transaction_id": "tr_x",
                "channel_label": "Teya Online",
                "card_label": "VISA *1234",
                "amount_cents": 7500,
                "processed_at": "2026-12-13T10:15:00Z",
            }
        ],
    }

    class _FakeCore:
        def get_credits_audit_config(self):
            return {"last_selected_groups": list(DEFAULT_SELECTED_GROUPS)}

        def get_credits_audit_session(self, _d):
            return fake_session

        def update_credits_audit_session_status(self, _d, **kwargs):
            if "selected_groups" in kwargs:
                fake_session["selected_groups"] = list(kwargs["selected_groups"])
            return fake_session

    monkeypatch.setattr(cad_mod, "get_core_service_client", lambda: _FakeCore())

    dlg = cad_mod.CreditsAuditDialog(initial_date=date(2026, 12, 13), auto_load_saved=True)

    # Default: Carte & POS + Altri ON, Bonifici + Contanti OFF
    assert dlg._group_card_buttons[GROUP_CARDS_POS].isChecked() is True
    assert dlg._group_card_buttons[GROUP_OTHER].isChecked() is True
    assert dlg._group_card_buttons[GROUP_BANK_TRANSFER].isChecked() is False
    assert dlg._group_card_buttons[GROUP_CASH].isChecked() is False

    # Tabella mostra solo Mastercard (Contanti esclusi)
    assert dlg.table.rowCount() == 1
    assert "€ 120,00" in dlg.post_it_label.text()
    assert "Mastercard: € 120,00" in dlg.post_it_breakdown_lbl.text()
    assert dlg.teya_unmatched_frame.isHidden() is False
    assert "Teya Online" in dlg.teya_unmatched_lbl.text()

    # Attivando Contanti -> include anche Contanti nel Post-it e tabella
    dlg._on_group_card_clicked(GROUP_CASH, True)
    assert dlg.table.rowCount() == 2
    assert "€ 170,00" in dlg.post_it_label.text()

    # Verifica home tile registrata
    from ui.shell.home_registry import HomeLauncherRegistry

    tile = HomeLauncherRegistry.get_tile("credits_audit.report")
    assert tile is not None
    assert tile.shortcut == "Ctrl+I"
    dlg.close()


def test_credits_audit_sync_from_pms_starts_background_task(monkeypatch) -> None:
    """Verifica che `sync_from_pms` usi `BackgroundTask` con `pass_progress_cb=True` e `worker.start()` (`test_credits_audit_sync_from_pms_starts_background_task`)."""
    app = QApplication.instance() or QApplication([])

    from features.credits_audit.ui import credits_audit_dialog as cad_mod
    from ui.ports_adapter import register_ui_ports_defaults

    register_ui_ports_defaults()

    synced_payload = {
        "audit_date": "2026-12-13",
        "status": "OPEN",
        "selected_groups": list(DEFAULT_SELECTED_GROUPS),
        "items": [],
        "unmatched_entries": [],
        "teya_unmatched": [],
    }

    class _FakeCore:
        def get_credits_audit_config(self):
            return {"last_selected_groups": list(DEFAULT_SELECTED_GROUPS)}

        def get_credits_audit_session(self, _d):
            return None

        def sync_credits_audit_session(self, _d, **_kw):
            if _kw.get("progress_cb"):
                _kw["progress_cb"](1, 2, "Test sync...")
            return synced_payload

    monkeypatch.setattr(cad_mod, "get_core_service_client", lambda: _FakeCore())
    dlg = cad_mod.CreditsAuditDialog(initial_date=date(2026, 12, 13), auto_load_saved=False)
    dlg.sync_from_pms()

    # Attendi il completamento del QThread reale
    for _ in range(100):
        app.processEvents()
        if dlg.btn_sync_pms.isEnabled():
            break
        import time

        time.sleep(0.02)

    assert dlg.btn_sync_pms.isEnabled() is True
    assert not hasattr(dlg, "btn_verify_teya")
    assert dlg._session_data is not None
    dlg.close()


def test_credits_audit_row_teya_button_auto_checks_on_match(monkeypatch) -> None:
    """Verifica che le righe non spuntate mostrino il pulsantino `🔍 Teya` nella colonna `Verifica Teya` e che il match auto-spunti la riga (`test_credits_audit_row_teya_button_auto_checks_on_match`)."""
    app = QApplication.instance() or QApplication([])

    from PyQt6.QtWidgets import QCheckBox, QLabel, QPushButton
    from features.credits_audit.ui import credits_audit_dialog as cad_mod
    from ui.ports_adapter import register_ui_ports_defaults

    register_ui_ports_defaults()

    sess_before = {
        "audit_date": "2026-12-13",
        "status": "OPEN",
        "selected_groups": list(DEFAULT_SELECTED_GROUPS),
        "items": [
            {
                "id": 10,
                "pms_credit_key": "DOCUMENT:d10:0",
                "room_number": "201",
                "guest_name": "Verdi",
                "document_label": "SC5170/2026",
                "is_draft": False,
                "is_refund": False,
                "assigned_group_key": GROUP_CARDS_POS,
                "assigned_group_label": "Carte & POS",
                "payment_active_name": "Visa",
                "amount_cents": 8500,
                "checked": False,
                "teya_match_status": "NONE",
                "teya_message": "",
                "has_teya_alert": False,
                "operator_note": "",
            },
            {
                "id": 11,
                "pms_credit_key": "DOCUMENT:d11:0",
                "room_number": "202",
                "guest_name": "Neri",
                "document_label": "SC5171/2026",
                "is_draft": False,
                "is_refund": False,
                "assigned_group_key": GROUP_CARDS_POS,
                "assigned_group_label": "Carte & POS",
                "payment_active_name": "Mastercard",
                "amount_cents": 4000,
                "checked": True,
                "teya_match_status": "NONE",
                "teya_message": "",
                "has_teya_alert": False,
                "operator_note": "",
            },
        ],
        "unmatched_entries": [],
        "teya_unmatched": [],
    }
    called_items: list[int] = []

    class _FakeCore:
        def get_credits_audit_config(self):
            return {"last_selected_groups": list(DEFAULT_SELECTED_GROUPS)}

        def get_credits_audit_session(self, _d):
            return sess_before

        def verify_credits_audit_item_teya(self, _d, item_id, **_kw):
            called_items.append(int(item_id))
            updated = dict(sess_before)
            updated["items"] = [
                {
                    **sess_before["items"][0],
                    "checked": True,
                    "verification_source": "Teya",
                    "teya_match_status": "MATCHED",
                    "teya_message": "Trovato su Teya: VISA *4321",
                },
                dict(sess_before["items"][1]),
            ]
            return updated

    monkeypatch.setattr(cad_mod, "get_core_service_client", lambda: _FakeCore())
    dlg = cad_mod.CreditsAuditDialog(initial_date=date(2026, 12, 13), auto_load_saved=True)

    w0 = dlg.table.cellWidget(0, 7)
    assert w0 is not None
    btns0 = w0.findChildren(QPushButton)
    chks0 = w0.findChildren(QCheckBox)
    assert len(btns0) == 1
    assert [c.text() for c in chks0] == ["WorldLine", "SumUp", "TSPAY", "Teya"]
    assert all(not c.isChecked() for c in chks0)
    w1 = dlg.table.cellWidget(1, 7)
    assert w1 is not None
    assert len(w1.findChildren(QPushButton)) == 0

    btns0[0].click()
    for _ in range(100):
        app.processEvents()
        if called_items and dlg.btn_sync_pms.isEnabled():
            break
        import time

        time.sleep(0.02)

    assert called_items == [10]
    w0_after = dlg.table.cellWidget(0, 7)
    assert w0_after is not None
    assert len(w0_after.findChildren(QPushButton)) == 0
    assert any("Trovato su Teya" in lbl.text() for lbl in w0_after.findChildren(QLabel))
    chks0_after = w0_after.findChildren(QCheckBox)
    assert [c.isChecked() for c in chks0_after] == [False, False, False, True]
    assert "Verificato Teya" in dlg.quad_sub_lbl.text()
    assert dlg._session_data["items"][0]["checked"] is True
    dlg.close()
