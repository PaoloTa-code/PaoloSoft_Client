"""Test UI PyQt6 Thin Client per `NightAuditDialog`, `NightAuditHistoryWidget` e `NightAuditSettingsPanel` (`tests/test_night_audit_client_ui.py`)."""
from __future__ import annotations

from datetime import date
import sys
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtWidgets import QApplication

from features.night_audit.domain import TARGET_DEPT_KEYS, normalize_selected_departments
from features.night_audit.ui.night_audit_dialog import NightAuditDialog
from features.night_audit.ui.night_audit_history_widget import NightAuditHistoryWidget
from features.night_audit.ui.night_audit_settings import NightAuditSettingsPanel
from services.contracts.pms import PmsPosCatalog, PmsPosDepartment
from ui.ports_adapter import register_ui_ports_defaults
from ui.settings.scheduler_widget import ScheduledTaskSpec, SchedulerSettingsWidget
from ui.shell.home_registry import HomeLauncherRegistry


class _FakeCoreClient:
    """Client HTTP fittizio in memoria per testare l'UI Night Audit senza rete (`_FakeCoreClient`)."""

    def __init__(self) -> None:
        self.session: dict[str, Any] = {
            "id": 1,
            "audit_date": "2026-12-11",
            "pms_hotel_date": "2026-12-11",
            "status": "OPEN",
            "selected_departments": list(TARGET_DEPT_KEYS),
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
                    "bill_account_label": "Aperto",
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
                    "room_number": "300",
                    "guest_name": "Ascione Luigi",
                    "reservation_code": "25309",
                    "reservation_id": "res_2",
                    "is_bill_open": False,
                    "bill_document_number": "S 5159 2026",
                    "bill_document_fiscal_type": "RECEIPT",
                    "bill_document_label": "SC5159/2026",
                    "bill_account_label": "Conto Chiuso - SC5159/2026",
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
                    "bill_account_label": "Aperto",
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
                {
                    "id": 13,
                    "pms_production_id": "p4",
                    "room_number": "204",
                    "guest_name": "Neri Paolo",
                    "reservation_code": "25311",
                    "reservation_id": "res_4",
                    "is_bill_open": True,
                    "bill_account_label": "Aperto",
                    "charge_category_name": "Ristorante",
                    "description": "Cena Ristorante",
                    "quantity": 1,
                    "total_cents": 4000,
                    "assigned_dept_key": "restaurant",
                    "scope_kind": "target_department",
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
        sel_set = set(normalize_selected_departments(self.session.get("selected_departments")))
        target_items = [
            it
            for it in self.session["items"]
            if it["scope_kind"] == "target_department" and it["assigned_dept_key"] in sel_set
        ]
        pms_c = sum(it["total_cents"] for it in target_items)
        chk_c = sum(it["total_cents"] for it in target_items if it["checked"])
        chk_cnt = sum(1 for it in target_items if it["checked"])
        tot_cnt = len(target_items)
        mis_cnt = sum(1 for it in target_items if it["has_mismatch"])
        cl_cnt = sum(1 for it in target_items if not it["is_bill_open"])
        sel_unm = [t for t in self.session["unmatched_tickets"] if t.get("dept_key") in sel_set]
        unm_c = sum(t["amount_cents"] for t in sel_unm)
        by_dept = {
            k: {
                "pms_cents": sum(it["total_cents"] for it in self.session["items"] if it["assigned_dept_key"] == k),
                "checked_cents": sum(it["total_cents"] for it in self.session["items"] if it["assigned_dept_key"] == k and it["checked"]),
                "total_count": sum(1 for it in self.session["items"] if it["assigned_dept_key"] == k),
                "checked_count": sum(1 for it in self.session["items"] if it["assigned_dept_key"] == k and it["checked"]),
                "mismatch_count": sum(1 for it in self.session["items"] if it["assigned_dept_key"] == k and it["has_mismatch"]),
            }
            for k in TARGET_DEPT_KEYS
        }
        euros = chk_c // 100
        rem = chk_c % 100
        self.session["totals"] = {
            "selected_departments": list(normalize_selected_departments(self.session.get("selected_departments"))),
            "pms_target_cents": pms_c,
            "checked_target_cents": chk_c,
            "delta_cents": chk_c - pms_c,
            "checked_count": chk_cnt,
            "total_target_count": tot_cnt,
            "mismatch_count": mis_cnt,
            "closed_bill_count": cl_cnt,
            "unmatched_tickets_count": len(sel_unm),
            "unmatched_tickets_cents": unm_c,
            "is_balanced": chk_cnt == tot_cnt and chk_c == pms_c and not sel_unm,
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

    def update_night_audit_session_status(
        self,
        _d: Any,
        *,
        status: Any = None,
        notes: Any = None,
        selected_departments: Any = None,
    ) -> dict[str, Any]:
        """Simula aggiornamento stato, note e multiselezione reparti (`update_night_audit_session_status`)."""
        if status is not None:
            self.session["status"] = status
        if notes is not None:
            self.session["notes"] = notes
        if selected_departments is not None:
            self.session["selected_departments"] = list(normalize_selected_departments(selected_departments))
        self._recompute()
        return self.session

    def get_night_audit_summary(
        self,
        start_date: Any,
        end_date: Any,
        *,
        departments: Any = None,
        include_other_departments: bool = False,
    ) -> dict[str, Any]:
        """Simula `GET /api/v1/night-audit/summary` filtrato per reparti (`get_night_audit_summary`)."""
        _ = include_other_departments
        sel = list(normalize_selected_departments(departments))
        sel_set = set(sel)
        filt_items = [
            {"audit_date": "2026-12-11", "audit_date_it": "11/12/2026", **it}
            for it in self.session["items"]
            if it["scope_kind"] == "target_department" and it["assigned_dept_key"] in sel_set
        ]
        pms_c = sum(it["total_cents"] for it in filt_items)
        chk_c = sum(it["total_cents"] for it in filt_items if it["checked"])
        return {
            "start_date": start_date.isoformat() if hasattr(start_date, "isoformat") else str(start_date),
            "end_date": end_date.isoformat() if hasattr(end_date, "isoformat") else str(end_date),
            "start_date_it": "11/12/2026",
            "end_date_it": "12/12/2026",
            "period_label": "11/12/2026 – 12/12/2026",
            "selected_departments": sel,
            "missing_dates": ["2026-12-12"],
            "totals": {
                "days_in_range": 2,
                "synced_days_count": 1,
                "closed_days_count": 1 if self.session["status"] == "CLOSED" else 0,
                "missing_days_count": 1,
                "pms_target_cents": pms_c,
                "checked_target_cents": chk_c,
                "delta_cents": chk_c - pms_c,
                "checked_count": sum(1 for it in filt_items if it["checked"]),
                "total_target_count": len(filt_items),
                "mismatch_count": sum(1 for it in filt_items if it["has_mismatch"]),
                "unmatched_tickets_count": 0,
                "by_department": self.session["totals"]["by_department"],
            },
            "daily_rows": [
                {
                    "audit_date": "2026-12-11",
                    "audit_date_it": "11/12/2026",
                    "synced": True,
                    "status": self.session["status"],
                    "status_label": "Chiuso ✅" if self.session["status"] == "CLOSED" else "In corso",
                    "session_selected_departments": self.session["selected_departments"],
                    "checked_cents": chk_c,
                    "pms_cents": pms_c,
                    "delta_cents": chk_c - pms_c,
                    "checked_count": sum(1 for it in filt_items if it["checked"]),
                    "total_count": len(filt_items),
                    "mismatch_count": sum(1 for it in filt_items if it["has_mismatch"]),
                    "unmatched_tickets_count": 0,
                    "by_department": self.session["totals"]["by_department"],
                },
                {
                    "audit_date": "2026-12-12",
                    "audit_date_it": "12/12/2026",
                    "synced": False,
                    "status": "MISSING",
                    "status_label": "Non sincronizzata",
                    "checked_cents": 0,
                    "pms_cents": 0,
                    "delta_cents": 0,
                    "checked_count": 0,
                    "total_count": 0,
                    "mismatch_count": 0,
                    "unmatched_tickets_count": 0,
                    "by_department": {},
                },
            ],
            "items": filt_items,
            "unmatched_tickets": [],
        }

    def sync_night_audit_summary_missing(
        self,
        start_date: Any,
        end_date: Any,
        *,
        departments: Any = None,
        progress_cb: Any = None,
        **_kw: Any,
    ) -> dict[str, Any]:
        """Simula sync multi-giorno con progress callback (`sync_night_audit_summary_missing`)."""
        if progress_cb is not None:
            progress_cb(3, 5, "Sincronizzazione 12/12/2026...")
        summary = self.get_night_audit_summary(start_date, end_date, departments=departments)
        summary["missing_dates"] = []
        return {"ok": True, "synced_dates": ["2026-12-12"], "warnings": [], "summary": summary}

    def get_night_audit_config(self) -> dict[str, Any]:
        return {
            "department_category_ids": {"bar": ["cat_bar"], "restaurant": [], "pool_bar": [], "extra_breakfast": ["cat_bf"]},
            "department_category_names": {"bar": ["Bar"], "restaurant": ["Ristorante"], "pool_bar": ["Bar Piscina"], "extra_breakfast": ["Colazione Extra"]},
            "department_keywords": {"bar": ["bar"], "restaurant": ["cena"], "pool_bar": ["bar piscina"], "extra_breakfast": ["colazione"]},
            "excluded_keywords": ["room service"],
            "default_delivery_channel": "both",
            "email_recipients": "dir@hotel.it",
            "email_subject": "Controllo {data}",
            "email_template": "Totale {totale_post_it}",
            "whatsapp_recipients": "+393331234567",
            "whatsapp_template": "{totale_post_it}",
            "summary_email_subject": "Riepilogo {periodo}",
            "summary_email_template": "Reparti: {reparti_inclusi}\n{totale_post_it}",
            "summary_whatsapp_template": "WA {periodo} {reparti_inclusi}",
            "last_selected_departments": list(TARGET_DEPT_KEYS),
        }

    def save_night_audit_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Simula il salvataggio configurazione Night Audit (`save_night_audit_config`)."""
        self.saved_config = dict(payload)
        return {**self.get_night_audit_config(), **payload}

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
        # Di default Parking (other_department) è nascosto -> 3 righe target visibili (2 Bar + 1 Ristorante)
        assert dlg.table.rowCount() == 3
        assert dlg.post_it_label.text() == "11/12/2026 Totale: € 0,00"

        # Spunta prima riga (€ 15,50) -> il box Post-it si aggiorna subito
        dlg.table.item(0, 0).setCheckState(Qt.CheckState.Checked)
        assert dlg.post_it_label.text() == "11/12/2026 Totale: € 15,50"

        # Filtro 'Solo avvisi reparto' -> mostra solo la riga Colazione errata (1 riga)
        dlg.chk_only_mismatch.setChecked(True)
        assert dlg.table.rowCount() == 1
        assert "Colazione" in dlg.table.item(0, 5).text()
        dlg.chk_only_mismatch.setChecked(False)

        # Filtro 'Solo conti chiusi' -> mostra 'Conto Chiuso - SC5159/2026' completamente entro i margini della colonna!
        dlg.chk_only_closed_bills.setChecked(True)
        assert dlg.table.rowCount() == 1
        bill_txt = dlg.table.item(0, 3).text()
        assert bill_txt == "Conto Chiuso - SC5159/2026"
        bold_f = QFont(dlg.table.font())
        bold_f.setBold(True)
        text_px = QFontMetrics(bold_f).horizontalAdvance(bill_txt)
        assert dlg.table.columnWidth(3) >= text_px + 20
        dlg.chk_only_closed_bills.setChecked(False)

        # Ricerca per numero documento 'SC5159'
        dlg.search_edit.setText("SC5159")
        assert dlg.table.rowCount() == 1
        dlg.search_edit.clear()

        # Multiselezione reparti: deselezionando Ristorante restano solo le 2 righe Bar e chiusura parziale funziona!
        dlg._dept_card_buttons["restaurant"].click()
        assert "restaurant" not in dlg._selected_departments
        assert dlg.table.rowCount() == 2
        dlg._dept_card_buttons["pool_bar"].click()
        dlg._dept_card_buttons["extra_breakfast"].click()
        assert dlg._selected_departments == ["bar"]
        # Guardia: non permette di deselezionare l'ultimo reparto rimasto
        dlg._dept_card_buttons["bar"].click()
        assert dlg._selected_departments == ["bar"]
        # Chiusura giornata parziale senza blocchi sui reparti esclusi
        dlg._toggle_session_closed()
        assert "Chiuso ✅ (Bar)" in dlg.status_badge.text()

        # Ripristina tutti i reparti
        dlg.btn_select_all_depts.click()
        assert len(dlg._selected_departments) == 4

        # Toggle 'Mostra anche altri reparti extra' -> compare anche Parking Auto (4 righe)
        dlg.chk_show_other_depts.setChecked(True)
        assert dlg.table.rowCount() == 4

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
        assert dlg.table.rowCount() == 3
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
        assert hist.table.rowCount() == 2
        assert hist.items_table.rowCount() == 3
        assert hist.missing_days_banner.isVisibleTo(hist) is True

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


def test_night_audit_period_summary_dual_attachments_and_scheduler_monthly_page(monkeypatch, tmp_path) -> None:
    """Verifica Tab 2 (filtro reparto, email con PDF+Excel, impostazioni v2) e pagina 6 + trigger mensile dello Scheduler (`test_night_audit_period_summary_dual_attachments_and_scheduler_monthly_page`).

    Args:
        monkeypatch: Fixture pytest per patching.
        tmp_path: Directory temporanea pytest.
    """
    app = QApplication.instance() or QApplication([])
    register_ui_ports_defaults()
    fake_core = _FakeCoreClient()

    pdf_file = tmp_path / "Riepilogo_Test.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 test")
    xlsx_file = tmp_path / "Riepilogo_Test.xlsx"
    xlsx_file.write_bytes(b"PK\x03\x04test")

    class _FakeDocs:
        """Client documenti fittizio che restituisce percorsi PDF ed Excel temporanei (`_FakeDocs`)."""

        def generate_night_audit_summary_pdf(self, _summary: dict[str, Any], **_kw: Any):
            """Restituisce il PDF temporaneo (`generate_night_audit_summary_pdf`)."""
            return True, str(pdf_file), pdf_file.read_bytes()

        def generate_night_audit_summary_excel(self, _summary: dict[str, Any], **_kw: Any):
            """Restituisce l'Excel temporaneo (`generate_night_audit_summary_excel`)."""
            return True, str(xlsx_file), xlsx_file.read_bytes()

    captured_email: list[dict[str, Any]] = []

    class _FakeDlg:
        """Dialogo fittizio non bloccante (`_FakeDlg`)."""

        def exec(self) -> int:
            """Simula chiusura immediata (`exec`)."""
            return 0

    def _fake_email_dialog(**kwargs: Any) -> _FakeDlg:
        """Cattura i parametri inoltrati a `create_email_send_dialog` (`_fake_email_dialog`)."""
        captured_email.append(kwargs)
        return _FakeDlg()

    monkeypatch.setattr("features.night_audit.ui.night_audit_history_widget.get_core_service_client", lambda: fake_core)
    monkeypatch.setattr("features.night_audit.ui.night_audit_history_widget.get_document_service_client", lambda: _FakeDocs())
    monkeypatch.setattr("features.night_audit.ui.night_audit_history_widget.create_email_send_dialog", _fake_email_dialog)

    hist = NightAuditHistoryWidget()
    try:
        # Deseleziona Ristorante -> colonna Ristorante nascosta, solo 2 righe Bar nel dettaglio
        hist._on_dept_toggle_clicked("restaurant", False)
        if hist._worker is not None:
            assert hist._worker.wait(5000)
            for _ in range(10):
                app.processEvents()
                if hist._worker is None:
                    break
        assert hist.table.isColumnHidden(4) is True  # Colonna Ristorante nascosta
        assert hist.table.isColumnHidden(3) is False  # Colonna Bar visibile
        assert hist.items_table.rowCount() == 2

        # Invia Email -> allega ENTRAMBI PDF + Excel!
        hist.open_email_dialog()
        assert len(captured_email) == 1
        assert captured_email[0]["attachments"] == [str(pdf_file), str(xlsx_file)]
        assert "Bar" in captured_email[0]["body_html"]
    finally:
        hist.close()

    # Scheduler editor: Page 6 (night_audit.send_summary) + trigger 'monthly' con day_of_month=15
    sched = SchedulerSettingsWidget()
    try:
        spec = ScheduledTaskSpec(
            task_id="night_audit_summary",
            task_name=r"\PaoloSoft\PaoloSoft_NightAudit_Riepilogo",
            display_name="Riepilogo Addebiti Bar & Ristorante",
            description="Riepilogo periodico",
            job_key="night_audit.send_summary",
            trigger_kind="monthly",
            time_of_day="08:00",
            day_of_month=15,
            enabled=True,
            options={
                "date_range_preset": "previous_month",
                "last_n_days": 7,
                "departments": ["bar", "restaurant"],
                "sync_from_pms": True,
                "only_if_changed": True,
            },
        )
        sched._specs = [spec]
        monkeypatch.setattr(
            sched,
            "_resolve_thin_client_task_defaults",
            lambda _jk: {"channel": "both", "email_recipients": "dir@hotel.it", "whatsapp_recipients": "+39333"},
        )
        monkeypatch.setattr(sched, "_fetch_recent_dispatches", lambda **_kw: [])
        sched._load_spec_into_editor(spec)

        assert sched.job_options_stack.currentIndex() == 6
        assert sched.day_of_month_spin.isVisibleTo(sched) is True
        assert sched.day_of_month_spin.value() == 15
        assert sched.na_dept_checks["bar"].isChecked() is True
        assert sched.na_dept_checks["restaurant"].isChecked() is True
        assert sched.na_dept_checks["pool_bar"].isChecked() is False

        rebuilt = sched.build_spec_from_editor()
        assert rebuilt is not None
        assert rebuilt.trigger_kind == "monthly"
        assert rebuilt.day_of_month == 15
        assert rebuilt.options["date_range_preset"] == "previous_month"
        assert rebuilt.options["departments"] == ["bar", "restaurant"]
        assert rebuilt.options["only_if_changed"] is True
        assert "Ogni mese il 15 alle 08:00" in sched._format_schedule_summary(rebuilt)
    finally:
        sched.close()
        app.processEvents()
