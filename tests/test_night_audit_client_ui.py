"""Test UI PyQt6 Thin Client per `NightAuditDialog`, `NightAuditHistoryWidget` e `NightAuditSettingsPanel` (`tests/test_night_audit_client_ui.py`)."""
from __future__ import annotations

from datetime import date
import sys
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

from features.night_audit.ui.night_audit_dialog import NightAuditDialog
from features.night_audit.ui.night_audit_history_widget import NightAuditHistoryWidget
from features.night_audit.ui.night_audit_settings import NightAuditSettingsPanel
from services.contracts.pms import PmsPosCatalog, PmsPosDepartment
from ui.ports_adapter import register_ui_ports_defaults
from ui.shell.home_registry import HomeLauncherRegistry


class _FakeCoreClient:
    """Client HTTP fittizio in memoria per testare l'UI Night Audit senza rete (`_FakeCoreClient`)."""

    def __init__(self) -> None:
        self.session: dict[str, Any] = {
            "id": 1,
            "audit_date": "2026-12-11",
            "pms_hotel_date": "2026-12-11",
            "status": "OPEN",
            "synced_at": "2026-12-11T23:45:00",
            "notes": "",
            "items": [
                {
                    "id": 10,
                    "pms_production_id": "p1",
                    "room_number": "101",
                    "guest_name": "Rossi Mario",
                    "reservation_code": "25370",
                    "reservation_id": "res_1",
                    "is_bill_open": True,
                    "charge_category_name": "Bar",
                    "description": "Spritz Bar",
                    "quantity": 1,
                    "total_cents": 1550,
                    "assigned_dept_key": "bar",
                    "scope_kind": "target_department",
                    "has_mismatch": False,
                    "mismatch_message": "",
                    "checked": False,
                    "operator_note": "",
                    "is_removed_from_pms": False,
                },
                {
                    "id": 11,
                    "pms_production_id": "p2",
                    "room_number": "102",
                    "guest_name": "Bianchi Anna",
                    "reservation_code": "25309",
                    "reservation_id": "res_2",
                    "is_bill_open": False,
                    "charge_category_name": "Bar",
                    "description": "Colazione",
                    "quantity": 2,
                    "total_cents": 2400,
                    "assigned_dept_key": "bar",
                    "expected_dept_key": "extra_breakfast",
                    "scope_kind": "target_department",
                    "has_mismatch": True,
                    "mismatch_message": "Catalogo POS 'Colazione' → atteso Colazioni Extra",
                    "checked": False,
                    "operator_note": "",
                    "is_removed_from_pms": False,
                },
                {
                    "id": 12,
                    "pms_production_id": "p3",
                    "room_number": "103",
                    "guest_name": "Verdi Luigi",
                    "reservation_code": "25310",
                    "reservation_id": "res_3",
                    "is_bill_open": True,
                    "charge_category_name": "Parking",
                    "description": "Parking Auto",
                    "quantity": 1,
                    "total_cents": 2000,
                    "assigned_dept_key": "",
                    "scope_kind": "other_department",
                    "has_mismatch": False,
                    "mismatch_message": "",
                    "checked": False,
                    "operator_note": "",
                    "is_removed_from_pms": False,
                },
            ],
            "unmatched_tickets": [],
            "totals": {},
        }
        self._recompute()

    def _recompute(self) -> None:
        pms_c = sum(it["total_cents"] for it in self.session["items"] if it["scope_kind"] == "target_department")
        chk_c = sum(it["total_cents"] for it in self.session["items"] if it["checked"])
        chk_cnt = sum(1 for it in self.session["items"] if it["checked"])
        tot_cnt = sum(1 for it in self.session["items"] if it["scope_kind"] == "target_department")
        mis_cnt = sum(1 for it in self.session["items"] if it["has_mismatch"])
        cl_cnt = sum(
            1
            for it in self.session["items"]
            if it["scope_kind"] == "target_department" and not it["is_bill_open"]
        )
        unm_c = sum(t["amount_cents"] for t in self.session["unmatched_tickets"])
        by_dept = {
            k: {
                "pms_cents": sum(it["total_cents"] for it in self.session["items"] if it["assigned_dept_key"] == k),
                "checked_cents": sum(it["total_cents"] for it in self.session["items"] if it["assigned_dept_key"] == k and it["checked"]),
                "total_count": sum(1 for it in self.session["items"] if it["assigned_dept_key"] == k),
                "checked_count": sum(1 for it in self.session["items"] if it["assigned_dept_key"] == k and it["checked"]),
                "mismatch_count": sum(1 for it in self.session["items"] if it["assigned_dept_key"] == k and it["has_mismatch"]),
            }
            for k in ("bar", "restaurant", "pool_bar", "extra_breakfast")
        }
        euros = chk_c // 100
        rem = chk_c % 100
        self.session["totals"] = {
            "pms_target_cents": pms_c,
            "checked_target_cents": chk_c,
            "delta_cents": chk_c - pms_c,
            "checked_count": chk_cnt,
            "total_target_count": tot_cnt,
            "mismatch_count": mis_cnt,
            "closed_bill_count": cl_cnt,
            "unmatched_tickets_count": len(self.session["unmatched_tickets"]),
            "unmatched_tickets_cents": unm_c,
            "is_balanced": chk_cnt == tot_cnt and chk_c == pms_c and not self.session["unmatched_tickets"],
            "post_it_text": f"11/12/2026 Totale: € {euros},{rem:02d}",
            "by_department": by_dept,
        }

    def get_night_audit_session(self, _d: Any) -> dict[str, Any]:
        return self.session

    def sync_night_audit_session(
        self,
        _d: Any,
        *,
        headless: Any = True,
        unattended: bool = False,
        progress_cb: Any = None,
    ) -> dict[str, Any]:
        if progress_cb is not None:
            progress_cb(2, 5, "Lettura addebiti PMS...")
        return self.session

    def list_night_audit_sessions(self, **_kw: Any) -> list[dict[str, Any]]:
        return [self.session]

    def update_night_audit_item(self, _d: Any, item_id: int, *, checked=None, operator_note=None) -> dict[str, Any]:
        for it in self.session["items"]:
            if it["id"] == item_id:
                if checked is not None:
                    it["checked"] = checked
                if operator_note is not None:
                    it["operator_note"] = operator_note
        self._recompute()
        return self.session

    def add_night_audit_unmatched_ticket(self, _d: Any, **kw: Any) -> dict[str, Any]:
        self.session["unmatched_tickets"].append({"id": 99, **kw})
        self._recompute()
        return self.session

    def delete_night_audit_unmatched_ticket(self, _d: Any, ticket_id: int) -> dict[str, Any]:
        self.session["unmatched_tickets"] = [t for t in self.session["unmatched_tickets"] if t["id"] != ticket_id]
        self._recompute()
        return self.session

    def get_night_audit_config(self) -> dict[str, Any]:
        return {
            "department_category_ids": {"bar": ["cat_bar"], "restaurant": [], "pool_bar": [], "extra_breakfast": ["cat_bf"]},
            "department_category_names": {"bar": ["Bar"], "restaurant": ["Ristorante"], "pool_bar": ["Bar Piscina"], "extra_breakfast": ["Colazione Extra"]},
            "department_keywords": {"bar": ["bar"], "restaurant": ["cena"], "pool_bar": ["bar piscina"], "extra_breakfast": ["colazione"]},
            "excluded_keywords": ["room service"],
            "email_recipients": "dir@hotel.it",
            "email_subject": "Controllo {data}",
            "email_template": "Totale {totale_post_it}",
            "whatsapp_recipients": "",
            "whatsapp_template": "{totale_post_it}",
        }

    def preview_night_audit_classification(self, **_kw: Any) -> dict[str, Any]:
        return {
            "ok": True,
            "has_mismatch": True,
            "scope_kind": "suspect_other_department",
            "mismatch_message": "Parola chiave 'colazione' → atteso Colazioni Extra",
        }


def test_night_audit_dialog_post_it_filters_and_unmatched_tickets(monkeypatch) -> None:
    """Verifica aggiornamento live del box Post-it, filtri rapidi, toggle altri reparti e biglietti mancanti."""
    _app = QApplication.instance() or QApplication([])
    fake_core = _FakeCoreClient()
    monkeypatch.setattr("features.night_audit.ui.night_audit_dialog.get_core_service_client", lambda: fake_core)

    dlg = NightAuditDialog(initial_date=date(2026, 12, 11), auto_load_saved=True)
    try:
        # Di default Parking (other_department) è nascosto -> 2 righe visibili
        assert dlg.table.rowCount() == 2
        assert dlg.post_it_label.text() == "11/12/2026 Totale: € 0,00"

        # Spunta prima riga (€ 15,50) -> il box Post-it si aggiorna subito
        dlg.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        assert dlg.post_it_label.text() == "11/12/2026 Totale: € 15,50"

        # Filtro 'Solo avvisi reparto' -> mostra solo la riga Colazione errata (1 riga)
        dlg.chk_only_mismatch.setChecked(True)
        assert dlg.table.rowCount() == 1
        assert "Colazione" in dlg.table.item(0, 5).text()
        dlg.chk_only_mismatch.setChecked(False)

        # Filtro 'Solo conti chiusi' -> mostra solo cam. 102 (Conto chiuso)
        dlg.chk_only_closed_bills.setChecked(True)
        assert dlg.table.rowCount() == 1
        assert "Conto chiuso" in dlg.table.item(0, 3).text()
        dlg.chk_only_closed_bills.setChecked(False)

        # Toggle 'Mostra anche altri reparti extra' -> compare anche Parking Auto (3 righe)
        dlg.chk_show_other_depts.setChecked(True)
        assert dlg.table.rowCount() == 3

        # Aggiunta biglietto cartaceo non presente sul PMS
        dlg.unm_room_edit.setText("205")
        dlg.unm_amount_spin.setValue(18.50)
        dlg.unm_desc_edit.setText("Aperitivo firmato")
        dlg._on_add_unmatched_ticket()
        assert dlg.unmatched_table.rowCount() == 1
    finally:
        dlg.close()


def test_night_audit_settings_panel_and_home_tile(monkeypatch) -> None:
    """Verifica pannello Impostazioni (test live descrizione) e presenza tile Home con scorciatoia Ctrl+E."""
    _app = QApplication.instance() or QApplication([])
    fake_core = _FakeCoreClient()

    class _FakePms:
        def fetch_pos_catalog(self) -> PmsPosCatalog:
            return PmsPosCatalog(
                departments=(
                    PmsPosDepartment(id="cat_bar", name="Bar"),
                    PmsPosDepartment(id="cat_bf", name="Colazione Extra"),
                )
            )

    monkeypatch.setattr("features.night_audit.ui.night_audit_settings.get_core_service_client", lambda: fake_core)
    monkeypatch.setattr("features.night_audit.ui.night_audit_settings.get_pms_service_client", lambda: _FakePms())

    class _Host:
        def tr(self, s: str) -> str:
            return s

    panel = NightAuditSettingsPanel(_Host())
    w = panel.setup_night_audit_tab()
    try:
        panel.load_night_audit_settings()
        panel.test_desc_edit.setText("Colazione extra")
        panel._on_test_description_clicked()
        assert "Colazioni Extra" in panel.test_result_lbl.text()
    finally:
        w.close()

    tile = HomeLauncherRegistry.get_tile("night_audit.report")
    assert tile is not None
    assert tile.category_id == "operations"
    assert tile.shortcut == "Ctrl+E"


def test_night_audit_background_tasks_real_signals(monkeypatch) -> None:
    """Verifica che i worker `BackgroundTask` reali in Night Audit usino `result_ready` e `step_progress` senza errori nei slot Qt (`test_night_audit_background_tasks_real_signals`)."""
    app = QApplication.instance() or QApplication([])
    register_ui_ports_defaults()

    slot_errors: list[tuple[Any, Any, Any]] = []
    monkeypatch.setattr(sys, "excepthook", lambda etype, eval_, etb: slot_errors.append((etype, eval_, etb)))

    fake_core = _FakeCoreClient()
    progress_steps: list[tuple[int, int, str]] = []

    class _FakePms:
        def fetch_pos_catalog(self) -> PmsPosCatalog:
            return PmsPosCatalog(
                departments=(
                    PmsPosDepartment(id="cat_bar", name="Bar"),
                    PmsPosDepartment(id="cat_bf", name="Colazione Extra"),
                )
            )

        def sync_pos_catalog(self) -> PmsPosCatalog:
            return self.fetch_pos_catalog()

    monkeypatch.setattr("features.night_audit.ui.night_audit_dialog.get_core_service_client", lambda: fake_core)
    monkeypatch.setattr("features.night_audit.ui.night_audit_history_widget.get_core_service_client", lambda: fake_core)
    monkeypatch.setattr("features.night_audit.ui.night_audit_settings.get_core_service_client", lambda: fake_core)
    monkeypatch.setattr("features.night_audit.ui.night_audit_settings.get_pms_service_client", lambda: _FakePms())

    dlg = NightAuditDialog(initial_date=date(2026, 12, 11), auto_load_saved=False)
    hist = NightAuditHistoryWidget()

    class _Host:
        def tr(self, s: str) -> str:
            return s

    panel = NightAuditSettingsPanel(_Host())
    settings_widget = panel.setup_night_audit_tab()
    try:
        # 1. NightAuditDialog.sync_from_pms -> step_progress + result_ready (non finished)
        orig_on_sync_progress = dlg._on_sync_progress

        def _capture_progress(step: int, total: int, message: str) -> None:
            progress_steps.append((step, total, message))
            orig_on_sync_progress(step, total, message)

        monkeypatch.setattr(dlg, "_on_sync_progress", _capture_progress)
        dlg.sync_from_pms()
        sync_worker = dlg._active_worker
        assert sync_worker is not None
        assert sync_worker.wait(5000)
        for _ in range(10):
            app.processEvents()
            if dlg._active_worker is None:
                break

        assert not slot_errors, f"Eccezioni negli slot Qt: {slot_errors}"
        assert dlg._active_worker is None
        assert dlg.btn_sync_pms.isEnabled() is True
        assert dlg.table.rowCount() == 2
        assert dlg.post_it_label.text() == "11/12/2026 Totale: € 0,00"
        assert (2, 5, "Lettura addebiti PMS...") in progress_steps

        # 2. NightAuditHistoryWidget.refresh -> result_ready (non finished)
        hist.refresh()
        hist_worker = hist._worker
        assert hist_worker is not None
        assert hist_worker.wait(5000)
        for _ in range(10):
            app.processEvents()
            if hist._worker is None:
                break

        assert not slot_errors, f"Eccezioni negli slot Qt: {slot_errors}"
        assert hist._worker is None
        assert hist.btn_refresh.isEnabled() is True
        assert hist.table.rowCount() == 1

        # 3. NightAuditSettingsPanel._on_sync_pos_clicked -> result_ready (non finished)
        panel._on_sync_pos_clicked()
        pos_worker = panel._worker
        assert pos_worker is not None
        assert pos_worker.wait(5000)
        for _ in range(10):
            app.processEvents()
            if panel._worker is None:
                break

        assert not slot_errors, f"Eccezioni negli slot Qt: {slot_errors}"
        assert panel._worker is None
        assert panel.btn_sync_pos.isEnabled() is True
    finally:
        dlg.close()
        hist.close()
        settings_widget.close()
        app.processEvents()
