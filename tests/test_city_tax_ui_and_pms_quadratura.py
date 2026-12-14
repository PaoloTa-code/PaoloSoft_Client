"""Test UI Client per Tassa di Soggiorno (Impostazioni Generali, GeneratorTab, preview backend, link pagamento e quadratura PMS) (`tests/test_city_tax_ui_and_pms_quadratura.py`)."""
from __future__ import annotations

import pathlib
from datetime import date
from types import SimpleNamespace
from typing import Any

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication, QMessageBox, QWidget

import api_sdk.client as sdk_client_mod
import features.quotes.ui.generator.preview_controller as preview_ctrl_mod
import features.quotes.ui.generator.persistence_controller as persist_ctrl_mod
import services.contracts.payments as payments_mod
import ui.settings.general_mixin as general_mixin_mod
from api_sdk.remote_catalogs import CatalogHttpCache, RemoteCatalogItemDto, RemoteSystemSettingsDto
from features.quotes.remote_mapper import (
    api_payload_to_document,
    build_thin_client_pms_reservation_request,
    build_thin_client_pms_reservation_request_for_series_group,
    document_to_api_payload,
)
from features.quotes.ui.generator import GeneratorTab
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
from services.contracts.pms import PmsCapabilities
from ui.settings.general_mixin import SettingsGeneralMixin

_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza condivisa `QApplication` caricando `assets/style.qss` (`_ensure_qapp`).

    Returns:
        QApplication: Applicazione Qt attiva.
    """
    global _QAPP_REF
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    root = pathlib.Path(__file__).resolve().parent.parent
    qss_path = root / "assets" / "style.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8-sig"))
    _QAPP_REF = app
    return app


def _install_catalog_stubs(monkeypatch, *, system_settings_raw: dict[str, Any] | None = None) -> None:
    """Configura cataloghi fittizi in `CatalogHttpCache` per test UI senza server HTTP reale (`_install_catalog_stubs`).

    Args:
        monkeypatch: Fixture pytest.
        system_settings_raw (dict[str, Any] | None): Eventuali impostazioni di sistema personalizzate.
    """
    items = {
        "room_types": [
            RemoteCatalogItemDto.from_api_dict(
                "room_types",
                {"id": 1, "translations": {"name": {"IT": "Deluxe Matrimoniale"}}, "pms_room_code": "DLX"},
            ),
        ],
        "board_bases": [
            RemoteCatalogItemDto.from_api_dict(
                "board_bases",
                {"id": 1, "translations": {"name": {"IT": "Bed & Breakfast"}}},
            ),
        ],
        "rate_plans": [
            RemoteCatalogItemDto.from_api_dict(
                "rate_plans",
                {"id": 1, "translations": {"name": {"IT": "Tariffa Standard"}, "conditions_text": {"IT": "Standard"}}},
            ),
        ],
        "payment_methods": [
            RemoteCatalogItemDto.from_api_dict(
                "payment_methods",
                {"id": 1, "translations": {"name": {"IT": "Bonifico"}, "instructions": {"IT": "IBAN IT00"}}},
            ),
        ],
        "document_endings": [
            RemoteCatalogItemDto.from_api_dict(
                "document_endings",
                {"id": 1, "document_type": "Q", "translations": {"name": {"IT": "Standard"}, "text": {"IT": "Saluti."}}},
            ),
            RemoteCatalogItemDto.from_api_dict(
                "document_endings",
                {"id": 2, "document_type": "C", "translations": {"name": {"IT": "Conferma"}, "text": {"IT": "A presto."}}},
            ),
        ],
        "supplements": [],
        "template_sections": [
            RemoteCatalogItemDto.from_api_dict(
                "template_sections",
                {
                    "id": 9,
                    "internal_name": "Tassa Soggiorno",
                    "sort_order": 1,
                    "is_default_on": True,
                    "translations": {
                        "title": {"IT": "Tassa di Soggiorno"},
                        "content_text": {"IT": "Tassa di soggiorno esclusa (€ 1,50 a persona a notte)."},
                    },
                },
            ),
        ],
    }
    raw_cfg = {
        "hotel_name": "Hotel Portici Test",
        "default_rate_plan_id": 1,
        "default_payment_method_id": 1,
        "city_tax_rate_per_person_night": 1.50,
        "city_tax_max_nights": 10,
        "city_tax_exempt_under_age": 14,
        "city_tax_apply_to_children": False,
        "city_tax_apply_to_infants": False,
    }
    if system_settings_raw:
        raw_cfg.update(system_settings_raw)
    settings_dto = RemoteSystemSettingsDto(raw=dict(raw_cfg))

    monkeypatch.setattr(CatalogHttpCache, "load_all", staticmethod(lambda force_refresh=False: None))
    monkeypatch.setattr(CatalogHttpCache, "invalidate", staticmethod(lambda entity_type=None: None))
    monkeypatch.setattr(CatalogHttpCache, "get_items", staticmethod(lambda k: list(items.get(k, []))))
    monkeypatch.setattr(CatalogHttpCache, "get_languages", staticmethod(lambda: []))
    monkeypatch.setattr(CatalogHttpCache, "get_system_settings", staticmethod(lambda: settings_dto))
    monkeypatch.setattr(payments_mod, "get_payment_verification", lambda **_kw: None)


def test_settings_general_city_tax_defaults_and_save_payload(monkeypatch) -> None:
    """Verifica default Comune di Portici e salvataggio di tutti e 5 i campi Tassa di Soggiorno in Impostazioni Generali."""
    app = _ensure_qapp()
    _install_catalog_stubs(
        monkeypatch,
        system_settings_raw={
            "city_tax_rate_per_person_night": None,
            "city_tax_max_nights": None,
            "city_tax_exempt_under_age": None,
            "city_tax_apply_to_children": False,
            "city_tax_apply_to_infants": False,
        },
    )

    saved_payloads: list[dict[str, Any]] = []

    class _FakeCore:
        """Stub client HTTP Core per catturare il PATCH impostazioni (`_FakeCore`)."""

        def update_system_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
            """Memorizza il payload salvato (`update_system_settings`)."""
            saved_payloads.append(dict(payload))
            return {"ok": True}

    monkeypatch.setattr(general_mixin_mod, "get_shared_api_client", lambda: SimpleNamespace(core=_FakeCore()))
    monkeypatch.setattr(general_mixin_mod, "_notify_generator_refresh", lambda: None)
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **kw: QMessageBox.StandardButton.Ok))

    class _HostSettingsWidget(QWidget, SettingsGeneralMixin):
        """Widget minimale ospite per testare `SettingsGeneralMixin` (`_HostSettingsWidget`)."""

        def __init__(self) -> None:
            """Inizializza la scheda generale (`__init__`)."""
            super().__init__()
            self.general_tab = self
            self.setup_general_tab()

    host = _HostSettingsWidget()
    try:
        app.processEvents()
        # Verifica default ufficiali Comune di Portici
        assert host.city_tax_rate_spin.value() == 1.50
        assert host.city_tax_max_nights_spin.value() == 10
        assert host.city_tax_exempt_age_spin.value() == 14
        assert host.city_tax_children_check.isChecked() is False
        assert host.city_tax_infants_check.isChecked() is False

        # Modifica valori incluso max_nights=0 (nessun limite) e salva
        host.city_tax_rate_spin.setValue(2.50)
        host.city_tax_max_nights_spin.setValue(0)
        host.city_tax_exempt_age_spin.setValue(12)
        host.city_tax_children_check.setChecked(True)
        host.city_tax_infants_check.setChecked(False)

        host.save_settings()
        assert len(saved_payloads) == 1
        sent = saved_payloads[0]
        assert sent["city_tax_rate_per_person_night"] == 2.50
        assert sent["city_tax_max_nights"] == 0
        assert sent["city_tax_exempt_under_age"] == 12
        assert sent["city_tax_apply_to_children"] is True
        assert sent["city_tax_apply_to_infants"] is False
    finally:
        host.close()


def test_generator_city_tax_checkbox_backend_preview_payment_link_and_persistence(monkeypatch) -> None:
    """Verifica checkbox Tassa di Soggiorno nel GeneratorTab: calcolo backend, preview HTML, link pagamento, load/clear e protezione sezione legacy."""
    app = _ensure_qapp()
    _install_catalog_stubs(monkeypatch)
    monkeypatch.setattr(GeneratorTab, "_use_lightweight_preview", True)

    preview_calls: list[tuple[dict[str, Any], bool]] = []
    saved_doc_from_server: dict[str, Any] = {}

    class _FakeCore:
        """Stub CoreApiClient che simula `POST /api/v1/quotes/preview` e `GET /api/v1/quotes/{id}` (`_FakeCore`)."""

        def preview_quote(self, document: dict[str, Any], *, use_saved_city_tax_policy: bool = False) -> dict[str, Any]:
            """Simula il calcolo autorevole lato backend (`preview_quote`)."""
            preview_calls.append((dict(document), bool(use_saved_city_tax_policy)))
            incl = bool(document.get("include_city_tax_in_total", False))
            policy = (
                dict(document.get("city_tax_policy") or {})
                if use_saved_city_tax_policy and isinstance(document.get("city_tax_policy"), dict)
                else {
                    "rate_per_person_night": 1.50,
                    "max_nights": 10,
                    "exempt_under_age": 14,
                    "apply_to_children": False,
                    "apply_to_infants": False,
                }
            )
            rate = float(policy.get("rate_per_person_night", 1.50))
            person_nights = 6  # 2 adulti * 3 notti
            ct_amt = round(person_nights * rate, 2)
            included_ct = ct_amt if incl else 0.0
            accomm = 300.0
            grand = round(accomm + included_ct, 2)
            stmt = (
                f"Tassa di Soggiorno di € {rate:.2f} a persona, a notte inclusa nel totale (€ {ct_amt:.2f})"
                if incl
                else ""
            )
            html_out = (
                "<!DOCTYPE html><html><body>"
                '<div class="header">Test</div>'
                f'<div class="total">Totale: € {grand:.2f}</div>'
                + (
                    f'<div class="city-tax" data-city-tax-included="true"><p class="city-tax-text"><em>* {stmt}</em></p></div>'
                    if incl
                    else '<div class="city-tax" data-section-id="9"><p class="city-tax-text"><em>* Esclusa</em></p></div>'
                )
                + "</body></html>"
            )
            return {
                "ok": True,
                "html": html_out,
                "totals": {
                    "subtotal": accomm,
                    "discount_savings": 0.0,
                    "accommodation_total": accomm,
                    "include_city_tax_in_total": incl,
                    "city_tax_person_nights": person_nights,
                    "city_tax_amount": ct_amt,
                    "included_city_tax_amount": included_ct,
                    "grand_total": grand,
                    "gross_total_before_discount": grand,
                    "city_tax_policy": policy,
                    "city_tax_included_statement": stmt,
                    "is_multi_option": False,
                    "proposal_totals": [],
                },
            }

        def get_quote(self, doc_id: int) -> dict[str, Any]:
            """Restituisce il documento salvato con policy Tassa di Soggiorno storica (`get_quote`)."""
            return dict(saved_doc_from_server)

        def acquire_document_lock(self, *_a, **_kw) -> dict[str, Any]:
            """Simula acquisizione lock documento (`acquire_document_lock`)."""
            return {"acquired": True}

        def release_document_lock(self, *_a, **_kw) -> dict[str, Any]:
            """Simula rilascio lock documento (`release_document_lock`)."""
            return {"released": True}

        def list_option_expirations(self, **_kw) -> list[dict[str, Any]]:
            """Restituisce lista opzioni vuota (`list_option_expirations`)."""
            return []

    fake_sdk = SimpleNamespace(core=_FakeCore())
    monkeypatch.setattr(sdk_client_mod, "get_shared_api_client", lambda: fake_sdk)
    monkeypatch.setattr(preview_ctrl_mod, "get_shared_api_client", lambda: fake_sdk)
    monkeypatch.setattr(persist_ctrl_mod, "get_shared_api_client", lambda: fake_sdk)

    tab = GeneratorTab()
    try:
        tab.resize(1360, 860)
        tab.show()
        app.processEvents()

        # Default unchecked
        assert tab.include_city_tax_check.isChecked() is False

        # Setup camera 3 notti, 2 adulti, € 300
        tab.first_name.setText("Giulia")
        tab.last_name.setText("Bianchi")
        r0 = tab.room_inputs[0]
        r0.room_combo.setCurrentIndex(0)
        r0.board_combo.setCurrentIndex(0)
        r0.check_in_edit.setDate(QDate(2026, 7, 10))
        r0.check_out_edit.setDate(QDate(2026, 7, 13))
        r0.adults_combo.setCurrentText("2")
        r0.price_spin.setValue(300.0)

        # Attiva link di pagamento su "Totale preventivo"
        tab.payment_link_check.setChecked(True)
        idx_tot = tab.payment_link_target_combo.findData("total")
        tab.payment_link_target_combo.setCurrentIndex(idx_tot)
        tab.update_preview()
        app.processEvents()

        assert "300.00" in tab.header_total_pill.text()
        assert tab.city_tax_amount_badge.text() == "Esclusa"

        # Spunta Tassa di Soggiorno -> chiamata backend /api/v1/quotes/preview + totale € 309,00 + link aggiornato
        preview_calls.clear()
        tab.include_city_tax_check.setChecked(True)
        app.processEvents()

        assert len(preview_calls) >= 1
        last_payload, last_use_saved = preview_calls[-1]
        assert last_payload["include_city_tax_in_total"] is True
        assert last_use_saved is False
        assert "309.00" in tab.header_total_pill.text()
        assert tab.city_tax_amount_badge.text() == "+€ 9,00"
        assert "Inclusa nel totale" in tab.city_tax_summary_lbl.text()
        assert "inclusa nel totale" in tab.right_panel.html
        assert tab.payment_link_amount_spin.value() == 309.0

        # Verifica zero overlap dentro city_tax_panel
        assert not tab.include_city_tax_check.geometry().intersects(tab.city_tax_amount_badge.geometry())
        assert not tab.include_city_tax_check.geometry().intersects(tab.city_tax_summary_lbl.geometry())

        # _sync_section_states_from_preview_html NON deve marcare come modificata la sezione legacy Tassa Soggiorno
        tab._sync_section_states_from_preview_html()
        ct_sec_comp = next(s for s in tab.sec_items if s.internal_name == "Tassa Soggiorno")
        assert ct_sec_comp.is_modified is False

        # Verifica load_document ripristina include_city_tax_in_total e policy snapshot storica (€ 2,00)
        doc_obj = tab.build_domain_document(None, for_preview=False)
        saved_doc_from_server.clear()
        saved_doc_from_server.update(document_to_api_payload(doc_obj))
        saved_doc_from_server["id"] = 501
        saved_doc_from_server["hash_id"] = "Q2026-0501"
        saved_doc_from_server["include_city_tax_in_total"] = True
        saved_doc_from_server["city_tax_policy"] = {
            "rate_per_person_night": 2.00,
            "max_nights": 5,
            "exempt_under_age": 14,
            "apply_to_children": False,
            "apply_to_infants": False,
        }

        preview_calls.clear()
        tab._confirm_discard_unsaved = False
        tab.load_document(501)
        app.processEvents()

        assert tab.include_city_tax_check.isChecked() is True
        assert tab.loaded_city_tax_policy is not None
        assert tab.loaded_city_tax_policy["rate_per_person_night"] == 2.00
        assert preview_calls[-1][1] is True  # use_saved_city_tax_policy=True per documento caricato!
        assert tab.city_tax_amount_badge.text() == "+€ 12,00"
        assert "312.00" in tab.header_total_pill.text()

        # Clear form ripristina checkbox a False e azzera lo snapshot
        tab.clear_form(force=True)
        app.processEvents()
        assert tab.include_city_tax_check.isChecked() is False
        assert tab.loaded_city_tax_policy is None
    finally:
        tab.close()


def test_pms_insert_dialog_keeps_net_room_rates_and_shows_city_tax_quadratura_ok(monkeypatch) -> None:
    """Verifica che PmsInsertDialog mantenga tariffe PMS al netto della tassa e mostri Quadratura OK con dettaglio detrazione tassa."""
    app = _ensure_qapp()
    _install_catalog_stubs(monkeypatch)
    monkeypatch.setattr(PmsInsertDialog, "_run_async", False)
    monkeypatch.setattr(PmsInsertDialog, "_load_option_release_note_template", staticmethod(lambda: ""))
    monkeypatch.setattr(PmsInsertDialog, "_load_pms_payment_methods_async", lambda *a, **kw: None)

    payload: dict[str, Any] = {
        "id": 888,
        "hash_id": "C2026-0888",
        "kind": "C",
        "language": "IT",
        "guest_name": {"first_name": "Marco", "last_name": "Neri", "phone": "+39 333 0000000", "email": "m@neri.it"},
        "stay_period": {"check_in": "2026-08-01", "check_out": "2026-08-04"},
        "party_composition": {"adults": 2, "children": 1, "infants": 0},
        "discount": {"kind": "NONE", "amount": 0.0, "reason": ""},
        "rate_plan": {"rate_plan_id": 1, "name": "Tariffa Standard", "conditions": ""},
        "payment_terms": {"payment_method_id": 1, "instructions": ""},
        "ending": {"ending_id": 2, "text": ""},
        "include_city_tax_in_total": True,
        "city_tax_policy": {
            "rate_per_person_night": 1.50,
            "max_nights": 10,
            "exempt_under_age": 14,
            "apply_to_children": False,
            "apply_to_infants": False,
        },
        "rooms": [
            {
                "room_type_id": 1,
                "board_basis_id": 1,
                "quantity": 1,
                "occupancy": {"adults": 2, "children": 1, "infants": 0},
                "rate_type": "PER_STAY",
                "unit_price": 300.0,
                "total_line_price": 300.0,
                "snapshot_room_name": "Deluxe Matrimoniale",
                "snapshot_board_name": "Bed & Breakfast",
                "custom_stay": {"check_in": "2026-08-01", "check_out": "2026-08-04"},
            }
        ],
        "meetings": [],
        "supplements": [],
        "sections": [],
    }

    source_doc = api_payload_to_document(payload)
    assert source_doc.accommodation_total == 300.0
    assert source_doc.included_city_tax_amount == 9.0  # 2 adulti * 3 notti * 1,50 (bambino esente!)
    assert source_doc.grand_total == 309.0

    pms_req = build_thin_client_pms_reservation_request(payload, settings=SimpleNamespace())
    # Le tariffe inviate al PMS devono restare rigorosamente al NETTO della tassa di soggiorno!
    assert len(pms_req.rooms) == 1
    assert pms_req.rooms[0].agreed_total_price == 300.0

    class _DummyPmsService:
        """Servizio PMS stub minimale (`_DummyPmsService`)."""

        def get_capabilities(self) -> PmsCapabilities:
            """Restituisce capacità TeamSystem (`get_capabilities`)."""
            return PmsCapabilities(provider="teamsystem", display_name="TeamSystem PMS")

    dlg = PmsInsertDialog(
        request=pms_req,
        pms_service=_DummyPmsService(),
        source_doc=source_doc,
        doc_grand_total=source_doc.grand_total,
    )
    try:
        dlg.show()
        app.processEvents()

        # Quadratura OK: € 300,00 PMS == € 309,00 Documento - € 9,00 Tassa di Soggiorno!
        assert dlg.folio_balance_badge.text() == "Quadratura OK"
        folio_html = dlg.folio_breakdown_lbl.text()
        assert "309.00" in folio_html
        assert "-€ 9.00" in folio_html
        assert "Tassa di Soggiorno (calcolata dal PMS)" in folio_html
        assert "Netto Soggiorno atteso sul PMS" in folio_html
        assert "300.00" in folio_html
    finally:
        dlg.close()

    # Verifica anche Serie di Gruppi: single_group_doc conserva policy/flag, mentre PMS resta al netto
    series_payload = dict(payload)
    series_payload["is_group"] = True
    series_payload["is_group_series"] = True
    series_payload["group_series"] = [
        {
            "group_id": 101,
            "display_order": 0,
            "label": "Gruppo Estate",
            "stay_period": {"check_in": "2026-08-01", "check_out": "2026-08-04"},
            "rooms": payload["rooms"],
            "supplements": [],
            "discount": {"kind": "NONE", "amount": 0.0, "reason": ""},
            "notes": "",
        }
    ]
    grp_req, single_group_doc, _grp = build_thin_client_pms_reservation_request_for_series_group(
        series_payload, 0, settings=SimpleNamespace()
    )
    assert grp_req.rooms[0].agreed_total_price == 300.0
    assert single_group_doc.include_city_tax_in_total is True
    assert single_group_doc.included_city_tax_amount == 9.0
    assert single_group_doc.grand_total == 309.0
