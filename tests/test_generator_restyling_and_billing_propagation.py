"""Test UI, geometria anti-overlap e propagazione end-to-end Dati di Fatturazione Document Generator -> PmsInsertDialog (`tests/test_generator_restyling_and_billing_propagation.py`)."""
from __future__ import annotations

import pathlib
from types import SimpleNamespace

from PyQt6.QtWidgets import QApplication

import api_sdk.remote_catalogs as remote_cat_mod
import services.contracts.payments as payments_mod
from api_sdk.remote_catalogs import CatalogHttpCache, RemoteCatalogItemDto, RemoteSystemSettingsDto
from features.quotes.domain.enums import PricingLogic
from features.quotes.remote_mapper import (
    api_payload_to_document,
    build_thin_client_pms_reservation_request,
    build_thin_client_pms_reservation_request_for_series_group,
    document_to_api_payload,
)
from features.quotes.ui.components.supplement_row import SupplementRowComponent
from features.quotes.ui.generator import GeneratorTab
from features.quotes.ui.generator.billing_section import GeneratorBillingCard
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
from services.contracts.pms import PmsCapabilities

_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza condivisa `QApplication` caricando il foglio `assets/style.qss` (`_ensure_qapp`).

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


def _install_generator_stubs(monkeypatch) -> None:
    """Inietta cataloghi locali fittizi in `CatalogHttpCache` per istanziare `GeneratorTab` senza chiamate HTTP (`_install_generator_stubs`).

    Args:
        monkeypatch: Fixture pytest per patching temporaneo.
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
                {"id": 1, "translations": {"name": {"IT": "Tariffa Flessibile"}, "conditions_text": {"IT": "Flessibile"}}},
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
        "supplements": [
            RemoteCatalogItemDto.from_api_dict(
                "supplements",
                {
                    "id": 10,
                    "default_price": 20.0,
                    "pricing_logic": "PER_NIGHT",
                    "pms_charge_category_id": "cat-park",
                    "pms_charge_category_name": "PARKING",
                    "pms_vat_rate": 22.0,
                    "send_to_pms": True,
                    "translations": {"name": {"IT": "Garage Coperto"}},
                },
            ),
            RemoteCatalogItemDto.from_api_dict(
                "supplements",
                {
                    "id": 11,
                    "default_price": 45.0,
                    "pricing_logic": "PER_PERSON_PER_NIGHT",
                    "pms_charge_category_id": "cat-rist",
                    "pms_charge_category_name": "RISTORANTE",
                    "pms_vat_rate": 10.0,
                    "send_to_pms": True,
                    "translations": {"name": {"IT": "Cena Ristorante 3 Portate"}},
                },
            ),
        ],
        "template_sections": [
            RemoteCatalogItemDto.from_api_dict(
                "template_sections",
                {"id": 1, "internal_name": "Check-in / Check-out", "sort_order": 1, "default_in_quote": True},
            ),
        ],
    }
    monkeypatch.setattr(CatalogHttpCache, "load_all", staticmethod(lambda force_refresh=False: None))
    monkeypatch.setattr(CatalogHttpCache, "get_items", staticmethod(lambda k: list(items.get(k, []))))
    monkeypatch.setattr(CatalogHttpCache, "get_languages", staticmethod(lambda: []))
    monkeypatch.setattr(
        CatalogHttpCache,
        "get_system_settings",
        staticmethod(lambda: RemoteSystemSettingsDto(raw={"default_rate_plan_id": 1, "default_payment_method_id": 1})),
    )
    monkeypatch.setattr(payments_mod, "get_payment_verification", lambda **_kw: None)
    monkeypatch.setattr(GeneratorTab, "_use_lightweight_preview", True)
    monkeypatch.setattr(GeneratorTab, "_force_regenerate_preview", lambda self: None)


def test_supplement_row_has_zero_overlap_at_narrow_and_standard_widths() -> None:
    """Verifica geometricamente che i controlli di `SupplementRowComponent` non si sovrappongano mai (nemmeno a 360px)."""
    app = _ensure_qapp()
    spec = {
        "name": "Cena Ristorante 3 Portate",
        "unit_price": 45.0,
        "pricing_logic": PricingLogic.PER_PERSON_PER_NIGHT.value,
        "quantity": 2,
        "duration_units": 3,
        "send_to_pms": True,
        "pms_charge_category_id": "cat-rist",
        "pms_charge_category_name": "RISTORANTE",
        "pms_vat_rate": 10.0,
    }
    row = SupplementRowComponent(spec, is_custom_row=True, stay_nights=4, total_guests=2)
    try:
        for test_width in (360, 480):
            row.widget.resize(test_width, 160)
            row.widget.show()
            app.processEvents()
            controls = [
                ("name_edit", row.name_edit),
                ("duplicate_btn", row.duplicate_btn),
                ("remove_btn", row.remove_btn),
                ("price_spin", row.price_spin),
                ("qty_combo", row.qty_combo),
                ("duration_spin", row.duration_spin),
                ("logic_combo", row.logic_combo),
                ("send_pms_cb", row.send_pms_cb),
                ("pms_badge", row.pms_badge),
                ("subtotal_lbl", row.subtotal_lbl),
            ]
            visible = [(n, w.geometry()) for n, w in controls if w.isVisible()]
            for i in range(len(visible)):
                for j in range(i + 1, len(visible)):
                    n1, r1 = visible[i]
                    n2, r2 = visible[j]
                    assert not r1.intersects(r2), (
                        f"Overlap a larghezza {test_width}px tra {n1} ({r1}) e {n2} ({r2})"
                    )
            assert row.logic_combo.width() >= test_width - 40
    finally:
        row.widget.close()


def test_generator_billing_inline_validation_pms_search_and_propagation_to_pms_dialog(monkeypatch) -> None:
    """Verifica compilazione Dati di Fatturazione in `GeneratorTab`, assenza Voucher/Segmento, validazione SDI e riporto automatico in `PmsInsertDialog`."""
    app = _ensure_qapp()
    _install_generator_stubs(monkeypatch)
    monkeypatch.setattr(PmsInsertDialog, "_run_async", False)
    monkeypatch.setattr(PmsInsertDialog, "_load_option_release_note_template", staticmethod(lambda: ""))
    monkeypatch.setattr(PmsInsertDialog, "_load_pms_payment_methods_async", lambda *a, **kw: None)
    monkeypatch.setattr(GeneratorBillingCard, "_run_async", False)

    tab = GeneratorTab()
    try:
        tab.resize(1360, 860)
        tab.show()
        app.processEvents()

        # 1. Nessun overflow orizzontale nella colonna sinistra (con font Windows reali o fallback)
        assert tab.left_panel.viewport().width() >= 460
        assert tab.sec_hint_lbl.wordWrap() is True
        if tab.fontMetrics().averageCharWidth() <= 9:
            assert tab.left_panel.widget().minimumSizeHint().width() <= tab.left_panel.viewport().width()

        # 2. Assenza assoluta di campi Voucher e Segmento di Mercato nella card fatturazione
        assert not hasattr(tab.billing_card, "voucher_edit")
        assert not hasattr(tab.billing_card, "market_segment_combo")

        # 3. Validazione inline live su Codice SDI e Ospite separato
        tab.billing_card.billing_sdi_edit.setText("ABC")
        assert tab.billing_card.billing_sdi_edit.property("validationState") == "error"
        assert tab.billing_card.billing_validation_lbl.isVisible()

        tab.billing_card.billing_sdi_edit.setText("M5UXCR1")
        assert tab.billing_card.billing_sdi_edit.property("validationState") == "valid"
        assert not tab.billing_card.billing_validation_lbl.isVisible()

        # 4. Compilazione completa ospite, camera, fatturazione, PA e ospite separato nel Document Generator
        tab.first_name.setText("Mario")
        tab.last_name.setText("Rossi")
        tab.phone_edit.setText("+39 333 1234567")
        tab.email_edit.setText("mario.rossi@acme.it")
        tab.room_inputs[0].room_combo.setCurrentIndex(0)
        tab.room_inputs[0].board_combo.setCurrentIndex(0)
        tab.room_inputs[0].price_spin.setValue(200.0)

        bc = tab.billing_card
        bc.billing_name_edit.setText("Acme Hospitality S.r.l.")
        bc.billing_vat_edit.setText("IT01234567890")
        bc.billing_cf_edit.setText("01234567890")
        bc.billing_sdi_edit.setText("M5UXCR1")
        bc.billing_pec_edit.setText("amm@pec.acme.it")
        bc.billing_email_edit.setText("fatture@acme.it")
        bc.billing_phone_edit.setText("+39 02 9988776")
        bc.billing_address_edit.setText("Via Montenapoleone 12")
        bc.billing_postal_edit.setText("20121")
        bc.billing_city_edit.setText("Milano")
        bc.billing_province_edit.setText("MI")
        bc.billing_country_edit.setText("IT")
        # Regime acconti bloccato esclusivamente su Caparra Confirmatoria (NON_FISCAL)
        assert bc.fiscal_advances_combo.isEnabled() is False
        assert bc.fiscal_advances_combo.findData("INVOICE") == -1
        assert bc.fiscal_advances_combo.findData("RECEIPT") == -1
        assert bc.fiscal_advances_combo.currentData() == "NON_FISCAL"
        bc.billing_split_payment_cb.setChecked(True)
        bc.pa_fields_cb.setChecked(True)
        bc.pa_cig_edit.setText("Z998877665")
        bc.pa_cup_edit.setText("J11B22000330001")
        bc.booker_differs_cb.setChecked(True)
        bc.main_guest_first_name_edit.setText("Luca")
        bc.main_guest_last_name_edit.setText("Verdi")

        # Preservazione chiavi extra preesistenti (es. tags_ids da PMS)
        tab.loaded_pms_metadata = {"tags_ids": ["tag-vip"]}

        # 5. Serializzazione Document -> payload HTTP -> deserializzazione -> PmsReservationRequest -> PmsInsertDialog!
        doc = tab.build_domain_document(None, for_preview=False)
        assert isinstance(doc.pms_metadata, dict)
        assert doc.pms_metadata["company_name"] == "Acme Hospitality S.r.l."
        assert doc.pms_metadata["tags_ids"] == ["tag-vip"]
        assert "voucher" not in doc.pms_metadata
        assert "market_segment_id" not in doc.pms_metadata

        payload = document_to_api_payload(doc)
        payload["id"] = 777
        payload["hash_id"] = "C2026-0777"
        payload["kind"] = "C"

        rebuilt_doc = api_payload_to_document(payload)
        assert rebuilt_doc.pms_metadata is not None
        assert rebuilt_doc.pms_metadata["billing_info"]["sdi_code"] == "M5UXCR1"

        pms_req = build_thin_client_pms_reservation_request(payload, settings=SimpleNamespace())
        assert pms_req.company_name == "Acme Hospitality S.r.l."
        assert pms_req.billing_info is not None
        assert pms_req.billing_info.vat_number == "IT01234567890"
        assert pms_req.billing_info.sdi_code == "M5UXCR1"
        assert pms_req.billing_info.split_payment is True
        assert pms_req.billing_info.default_fiscal_type is None
        assert pms_req.fiscal_type_for_advances == "NON_FISCAL"
        assert pms_req.pa_cig == "Z998877665"
        assert pms_req.booker_differs_from_guest is True
        assert pms_req.main_guest_first_name == "Luca"
        assert pms_req.main_guest_last_name == "Verdi"

        class _DummyPmsService:
            """Servizio PMS stub minimale per verificare il popolamento in `PmsInsertDialog`."""

            def get_capabilities(self) -> PmsCapabilities:
                """Restituisce capacità TeamSystem di test (`get_capabilities`)."""
                return PmsCapabilities(provider="teamsystem", display_name="TeamSystem PMS")

        dlg = PmsInsertDialog(request=pms_req, pms_service=_DummyPmsService())
        try:
            assert dlg.enable_billing_cb.isChecked() is True
            assert dlg.company_name_edit.text() == "Acme Hospitality S.r.l."
            assert dlg.billing_name_edit.text() == "Acme Hospitality S.r.l."
            assert dlg.billing_vat_edit.text() == "IT01234567890"
            assert dlg.billing_sdi_edit.text() == "M5UXCR1"
            assert dlg.billing_pec_edit.text() == "amm@pec.acme.it"
            assert dlg.billing_address_edit.text() == "Via Montenapoleone 12"
            assert dlg.billing_postal_edit.text() == "20121"
            assert dlg.billing_city_edit.text() == "Milano"
            assert dlg.billing_province_edit.text() == "MI"
            assert dlg.fiscal_advances_combo.currentData() == "NON_FISCAL"
            assert dlg.fiscal_advances_combo.isEnabled() is False
            assert dlg.billing_split_payment_cb.isChecked() is True
            assert dlg.pa_cig_edit.text() == "Z998877665"
            assert dlg.booker_differs_cb.isChecked() is True
            assert dlg.main_guest_first_name_edit.text() == "Luca"
            assert dlg.main_guest_last_name_edit.text() == "Verdi"
            assert dlg.auto_emit_deposit_cb.isChecked() is False  # Tutela fiscale preservata
        finally:
            dlg.close()

        # 6. Round-trip su Serie di Gruppi: la richiesta singolo gruppo eredita la fatturazione del documento
        series_payload = dict(payload)
        series_payload["is_group"] = True
        series_payload["is_group_series"] = True
        series_payload["group_series"] = [
            {
                "group_id": 901,
                "display_order": 0,
                "label": "Gruppo Maggio",
                "stay_period": {"check_in": "2026-05-10", "check_out": "2026-05-12"},
                "rooms": payload["rooms"],
                "supplements": [],
                "discount": {"kind": "NONE", "amount": 0.0, "reason": ""},
                "notes": "",
            }
        ]
        grp_req, _single_doc, _grp = build_thin_client_pms_reservation_request_for_series_group(
            series_payload, 0, settings=SimpleNamespace()
        )
        assert grp_req.billing_info is not None
        assert grp_req.billing_info.sdi_code == "M5UXCR1"
        assert grp_req.company_name == "Acme Hospitality S.r.l."
        assert grp_req.auto_confirm_deposit is False

        # 7. Clear & Reload nella card fatturazione
        bc.clear_fields(emit_change=False)
        assert bc.has_any_data() is False
        assert bc.billing_name_edit.text() == ""
        bc.load_pms_metadata(payload["pms_metadata"])
        assert bc.billing_name_edit.text() == "Acme Hospitality S.r.l."
        assert bc.billing_sdi_edit.text() == "M5UXCR1"
        assert bc.pa_fields_cb.isChecked() is True
        assert bc.booker_differs_cb.isChecked() is True
    finally:
        tab.close()


def test_generator_billing_card_pms_customer_lookup_autofills_fields(monkeypatch) -> None:
    """Verifica che la ricerca 'Cerca PMS' nella card Fatturazione compili automaticamente P.IVA, SDI, indirizzo e ID azienda."""
    _ensure_qapp()
    monkeypatch.setattr(GeneratorBillingCard, "_run_async", False)

    class _FakePmsClient:
        """Client PMS fittizio per testare la ricerca anagrafica aziendale (`_FakePmsClient`)."""

        def search_customers(self, *, query: str, customer_type: str, limit: int = 15):
            """Restituisce un'azienda di test coerente con TeamSystem (`search_customers`)."""
            assert query == "Beta"
            assert customer_type == "COMPANY"
            return [
                {
                    "id": "ts-comp-99",
                    "name": "Beta Soluzioni S.p.A.",
                    "vatNumber": "IT09876543210",
                    "fiscalCode": "09876543210",
                    "sdiCode": "SUBM70N",
                    "pecEmail": "beta@pec.it",
                    "email": "billing@beta.it",
                    "address": "Corso Italia 44",
                    "postalCode": "10121",
                    "city": "Torino",
                    "province": "TO",
                    "countryIso": "IT",
                }
            ]

    import features.quotes.ui.generator.billing_section as billing_mod

    monkeypatch.setattr(billing_mod, "get_pms_service_client", lambda: _FakePmsClient())

    changes: list[int] = []
    card = GeneratorBillingCard(on_change=lambda: changes.append(1))
    card.connect_signals()
    try:
        card.billing_name_edit.setText("Beta")
        card.search_pms_customer_for_role("COMPANY", from_primary=True)

        assert card.billing_name_edit.text() == "Beta Soluzioni S.p.A."
        assert card.billing_vat_edit.text() == "IT09876543210"
        assert card.billing_sdi_edit.text() == "SUBM70N"
        assert card.billing_city_edit.text() == "Torino"
        assert not card.linked_pms_badge_lbl.isHidden()
        meta = card.export_pms_metadata()
        assert meta["company_id"] == "ts-comp-99"
        assert meta["company_name"] == "Beta Soluzioni S.p.A."
        assert meta["billing_info"]["sdi_code"] == "SUBM70N"
        assert len(changes) >= 1
    finally:
        card.close()
