"""Test di regressione Client per il bug Rate Plan 'Come da Documento' e per l'UI Serie di Gruppi (`tests/test_rate_plan_bug_and_group_series_ui.py`)."""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication, QComboBox, QDateEdit, QDoubleSpinBox, QGroupBox, QLineEdit, QMessageBox, QTextEdit

from api_sdk.remote_catalogs import CatalogHttpCache, RemoteCatalogItemDto, RemoteSystemSettingsDto
from features.quotes.domain.enums import DocumentKind
from features.quotes.domain.modes import WorkflowModeFactory
from features.quotes.domain.value_objects import Language
from features.quotes.remote_mapper import build_thin_client_pms_reservation_request_for_series_group
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot
from features.quotes.ui.components.group_series_panel import GroupSeriesPanel
from features.quotes.ui.components.room_row import RoomRowComponent
from features.quotes.ui.generator.export_controller import GeneratorExportMixin
from features.quotes.ui.generator.persistence_controller import GeneratorPersistenceMixin
from features.quotes.ui.group_series_conversion_dialog import GroupSeriesConversionDialog
from features.quotes.ui.group_series_generator_dialog import (
    apply_seasonal_pricing,
    generate_recurring_series_dates,
    parse_series_dates_text,
)

_QAPP_REF: QApplication | None = None


def _ensure_qapp() -> QApplication:
    """Restituisce l'istanza condivisa `QApplication` per i test PyQt6 (`_ensure_qapp`).

    Returns:
        QApplication: Applicazione Qt attiva.
    """
    global _QAPP_REF
    app = QApplication.instance() or QApplication([])
    _QAPP_REF = app
    return app


def _make_sample_catalog_snapshot() -> CatalogSnapshot:
    """Costruisce uno snapshot cataloghi sintetico per i test UI senza richieste HTTP (`_make_sample_catalog_snapshot`).

    Returns:
        CatalogSnapshot: Snapshot con tipologie camera, piani tariffari e trattamenti.
    """
    return CatalogSnapshot(
        ui_lang="it",
        room_types=((1, "Doppia Classic"), (2, "Singola Standard")),
        rate_plans=((10, "Tariffa Standard"), (20, "Tariffa Non Rimborsabile")),
        board_bases=((100, "Mezza Pensione"), (101, "B&B")),
        board_name_to_id={"mezza pensione": 100, "b&b": 101},
    )


def _install_fake_catalog_cache(monkeypatch) -> None:
    """Inietta cataloghi e impostazioni fittizie in `CatalogHttpCache` per test isolati (`_install_fake_catalog_cache`).

    Args:
        monkeypatch: Fixture pytest per patching temporaneo.
    """
    room_items = [
        RemoteCatalogItemDto.from_api_dict("room_types", {"id": 1, "translations": {"name": {"IT": "Doppia Classic", "EN": "Classic Twin"}, "description": {"IT": "Balcone"}}, "pms_room_code": "TWN"}),
        RemoteCatalogItemDto.from_api_dict("room_types", {"id": 2, "translations": {"name": {"IT": "Singola Standard", "EN": "Standard Single"}, "description": {"IT": "Singola"}}, "pms_room_code": "SGL"}),
    ]
    board_items = [
        RemoteCatalogItemDto.from_api_dict("board_bases", {"id": 100, "translations": {"name": {"IT": "Mezza Pensione", "EN": "Half Board"}, "description": {"IT": "Colazione e cena"}}}),
        RemoteCatalogItemDto.from_api_dict("board_bases", {"id": 101, "translations": {"name": {"IT": "B&B", "EN": "B&B"}, "description": {"IT": "Colazione"}}}),
    ]
    rp_items = [
        RemoteCatalogItemDto.from_api_dict("rate_plans", {"id": 10, "translations": {"name": {"IT": "Tariffa Standard", "EN": "Standard Rate"}, "conditions_text": {"IT": "Flessibile"}}}),
        RemoteCatalogItemDto.from_api_dict("rate_plans", {"id": 20, "translations": {"name": {"IT": "Tariffa Non Rimborsabile", "EN": "Non-Refundable"}, "conditions_text": {"IT": "Prepagata"}}}),
    ]
    supp_items = [
        RemoteCatalogItemDto.from_api_dict("supplements", {"id": 50, "default_price": 15.0, "pricing_logic": "PER_STAY", "translations": {"name": {"IT": "Drink Benvenuto"}, "description": {"IT": "Aperitivo"}}}),
    ]
    fake_settings = RemoteSystemSettingsDto(
        raw={
            "default_rate_plan_id": 10,
            "default_group_rate_plan_id": 10,
            "validity_days_before_checkin": 0,
            "pms_reservation_note_template": "",
            "pms_quote_note_template": "",
        }
    )
    items_map = {
        "room_types": room_items,
        "board_bases": board_items,
        "rate_plans": rp_items,
        "supplements": supp_items,
    }
    monkeypatch.setattr(CatalogHttpCache, "load_all", staticmethod(lambda force_refresh=False: None))
    monkeypatch.setattr(CatalogHttpCache, "get_items", staticmethod(lambda key: list(items_map.get(key, []))))
    monkeypatch.setattr(CatalogHttpCache, "get_system_settings", staticmethod(lambda: fake_settings))


def test_room_row_inherited_rate_plan_label_and_foc_toggle(monkeypatch) -> None:
    """Verifica l'etichetta dinamica '-- Come da Documento (...) --' e la modalità Omaggio (FOC) su `RoomRowComponent`."""
    _ensure_qapp()
    _install_fake_catalog_cache(monkeypatch)
    snap = _make_sample_catalog_snapshot()
    mode = WorkflowModeFactory.from_selection(DocumentKind.QUOTATION, is_group=True, is_group_series=True)

    row = RoomRowComponent(
        default_cin=QDate(2027, 4, 10),
        default_cout=QDate(2027, 4, 13),
        mode=mode,
        on_change=lambda: None,
        on_remove=lambda _r: None,
    )
    row.populate_catalog(None, catalog_snapshot=snap)

    # Nessun piano globale: etichetta esplicita
    assert "nessuno selezionato" in row.rate_plan_combo.itemText(0).lower()

    # Con piano globale selezionato: mostra il nome effettivo ereditato
    row.set_inherited_rate_plan_label("Tariffa Standard")
    assert "Tariffa Standard" in row.rate_plan_combo.itemText(0)
    assert row.rate_plan_combo.itemData(0) is None

    # Attivazione FOC: prezzo azzerato e bloccato, etichetta Omaggio (FOC), to_domain coerente
    row.room_combo.setCurrentIndex(row.room_combo.findData(2))
    row.board_combo.setCurrentIndex(row.board_combo.findData(100))
    row.price_spin.setValue(85.0)
    row.complimentary_check.setChecked(True)
    assert row.is_complimentary is True
    assert row.price_spin.isEnabled() is False
    assert row.price_spin.value() == 0.0
    assert row.calculate_line_total() == 0.0
    assert "FOC" in row.line_total_lbl.text()

    dom = row.to_domain(None, Language("IT"))
    assert dom is not None
    assert dom.is_complimentary is True
    assert dom.unit_price == 0.0


def test_rate_plan_bug_validation_and_default_application(monkeypatch) -> None:
    """Verifica la risoluzione completa del bug Rate Plan 'Come da Documento' e l'esenzione FOC dal warning prezzo zero."""
    _ensure_qapp()
    _install_fake_catalog_cache(monkeypatch)
    snap = _make_sample_catalog_snapshot()
    warnings_shown: list[str] = []
    questions_shown: list[str] = []

    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, msg: warnings_shown.append(str(msg)))
    monkeypatch.setattr(
        QMessageBox,
        "question",
        lambda _p, _t, msg, *_a, **_k: (questions_shown.append(str(msg)), QMessageBox.StandardButton.Yes)[1],
    )

    class _MiniGeneratorHarness(GeneratorExportMixin, GeneratorPersistenceMixin):
        """Harness minimo per testare validazione e default Rate Plan senza dipendenze HTTP (`_MiniGeneratorHarness`)."""

        def __init__(self) -> None:
            self._confirm_zero_price_rooms = True
            self.loaded_document_id = None
            self.first_name = QLineEdit("Mario")
            self.last_name = QLineEdit("Rossi")
            self.payment_text_edit = QTextEdit("Bonifico")
            self.multi_option_check = SimpleNamespace(isChecked=lambda: False)
            self.rate_plan_combo = QComboBox()
            for rp_id, rp_lbl in snap.rate_plans:
                self.rate_plan_combo.addItem(rp_lbl, rp_id)
            self.rate_plan_combo.setCurrentIndex(-1)  # Simulazione stato vuoto pre-fix
            self.exp_group = QGroupBox()
            self.exp_group.setCheckable(True)
            self.exp_group.setChecked(False)
            self.exp_date = QDateEdit(QDate(2027, 4, 1))
            self._fallback_cin = QDateEdit(QDate(2027, 4, 10))
            self._fallback_cout = QDateEdit(QDate(2027, 4, 13))
            self.room_inputs: list[RoomRowComponent] = []
            self.current_mode = WorkflowModeFactory.from_selection(DocumentKind.QUOTATION, is_group=False)

        @property
        def check_in(self):
            return self.room_inputs[0].check_in_edit if self.room_inputs else self._fallback_cin

        @property
        def check_out(self):
            return self.room_inputs[0].check_out_edit if self.room_inputs else self._fallback_cout

        @staticmethod
        def tr(text: str) -> str:
            return text

    harness = _MiniGeneratorHarness()
    r1 = RoomRowComponent(QDate(2027, 4, 10), QDate(2027, 4, 13), harness.current_mode, lambda: None, lambda _r: None)
    r1.populate_catalog(None, catalog_snapshot=snap)
    r1.room_combo.setCurrentIndex(r1.room_combo.findData(1))
    r1.price_spin.setValue(120.0)
    r1.rate_plan_combo.setCurrentIndex(r1.rate_plan_combo.findData(20))  # Piano esplicito su Camera 1

    r2 = RoomRowComponent(QDate(2027, 4, 10), QDate(2027, 4, 13), harness.current_mode, lambda: None, lambda _r: None)
    r2.populate_catalog(None, catalog_snapshot=snap)
    r2.room_combo.setCurrentIndex(r2.room_combo.findData(2))
    r2.complimentary_check.setChecked(True)  # Camera 2 FOC a 0 € con '-- Come da Documento --'
    r2.rate_plan_combo.setCurrentIndex(0)

    harness.room_inputs = [r1, r2]

    # 1. Bug repro: prima dava errore "nessun piano tariffario" su Camera 2; ora promuove il piano univoco (20) e passa!
    ok = harness._validate_before_generate(harness.current_mode)
    assert ok is True
    assert not warnings_shown
    assert not questions_shown  # Camera 2 è FOC quindi nessun avviso prezzo a zero!
    assert harness.rate_plan_combo.currentData() == 20
    assert "Tariffa Non Rimborsabile" in r2.rate_plan_combo.itemText(0)

    # 2. Verifica che update_rate_plan_default() funzioni finalmente sui nuovi documenti (loaded_document_id is None)
    harness.rate_plan_combo.setCurrentIndex(-1)
    harness.update_rate_plan_default()
    assert harness.rate_plan_combo.currentData() == 10
    assert "Tariffa Standard" in r2.rate_plan_combo.itemText(0)


def test_series_date_parsers_and_seasonal_pricing() -> None:
    """Verifica parsing date incollate, generatore ricorrente a 30 gruppi e fasce stagionali con tutela FOC."""
    raw = (
        "10/04/2027 - 13/04/2027\n"
        "Gruppo Ponte | 24/04/2027 - 27/04/2027\n"
        "2027-05-01\t2027-05-04\n"
        "30/12 - 02/01\n"
        "15/06/2027\n"
    )
    slots, errs = parse_series_dates_text(raw, default_nights=3, default_year=2027)
    assert not errs
    assert len(slots) == 5
    assert slots[0]["check_in"] == date(2027, 4, 10)
    assert slots[0]["check_out"] == date(2027, 4, 13)
    assert slots[1]["label"] == "Gruppo Ponte"
    assert slots[2]["check_in"] == date(2027, 5, 1)
    assert slots[3]["check_in"] == date(2027, 12, 30)
    assert slots[3]["check_out"] == date(2028, 1, 2)
    assert slots[4]["check_out"] == date(2027, 6, 18)

    recurring = generate_recurring_series_dates(
        date(2027, 3, 1), count=30, interval_days=7, nights=3, label_pattern="Tour #{n}"
    )
    assert len(recurring) == 30
    assert recurring[0]["label"] == "Tour #1"
    assert recurring[29]["label"] == "Tour #30"
    assert recurring[29]["check_in"] == date(2027, 3, 1) + timedelta(days=29 * 7)

    base_rooms = [
        {"room_type_id": 1, "quantity": 10, "unit_price": 100.0, "is_complimentary": False},
        {"room_type_id": 2, "quantity": 1, "unit_price": 0.0, "is_complimentary": True},
    ]
    seasons = [
        {"start_date": date(2027, 7, 1), "end_date": date(2027, 8, 31), "mode": "PERCENT", "value": 15.0},
        {"start_date": date(2027, 9, 1), "end_date": date(2027, 9, 30), "mode": "FIXED_DELTA", "value": 20.0},
    ]
    july = apply_seasonal_pricing(base_rooms, date(2027, 7, 15), seasons)
    assert july[0]["unit_price"] == 115.0
    assert july[1]["unit_price"] == 0.0  # FOC invariata

    sept = apply_seasonal_pricing(base_rooms, date(2027, 9, 10), seasons)
    assert sept[0]["unit_price"] == 120.0
    assert sept[1]["unit_price"] == 0.0


def test_group_series_panel_30_groups_conversion_and_single_group_pms(monkeypatch) -> None:
    """Verifica `GroupSeriesPanel` su 30 gruppi, dialogo conversione parziale 24/30 e sicurezza fiscale PMS per singolo gruppo."""
    _ensure_qapp()
    _install_fake_catalog_cache(monkeypatch)
    snap = _make_sample_catalog_snapshot()

    panel = GroupSeriesPanel(
        mode=WorkflowModeFactory.from_selection(DocumentKind.QUOTATION, is_group=True, is_group_series=True),
    )
    try:
        # Caricamento di 30 gruppi
        raw_groups = []
        base_d = date(2027, 4, 1)
        for i in range(30):
            cin = base_d + timedelta(days=i * 7)
            cout = cin + timedelta(days=3)
            raw_groups.append(
                {
                    "group_id": 500 + i,
                    "display_order": i,
                    "label": f"Gruppo {i + 1}",
                    "stay_period": {"check_in": cin.isoformat(), "check_out": cout.isoformat()},
                    "rooms": [
                        {
                            "room_type_id": 1,
                            "board_basis_id": 100,
                            "quantity": 10,
                            "unit_price": 100.0,
                            "rate_type": "PER_NIGHT",
                            "occupancy": {"adults": 2, "children": 0, "infants": 0},
                            "is_complimentary": False,
                        },
                        {
                            "room_type_id": 2,
                            "board_basis_id": 100,
                            "quantity": 1,
                            "unit_price": 0.0,
                            "rate_type": "PER_NIGHT",
                            "occupancy": {"adults": 1, "children": 0, "infants": 0},
                            "is_complimentary": True,
                        },
                    ],
                    "supplements": [],
                    "discount": {"kind": "NONE", "amount": 0.0, "reason": ""},
                    "notes": "",
                }
            )

        panel.load_from_groups(raw_groups, "IT", catalog_snapshot=snap)
        assert panel.get_group_count() == 30
        assert panel.groups_table.rowCount() == 30

        # Validazione: nessun errore, FOC non segnala prezzo a zero
        rep = panel.get_validation_report()
        assert rep["error"] is None
        assert rep["has_zero_price"] is False

        # Conversione Preventivo -> Conferma con deselezione di 6 gruppi (24/30 confermati)
        conv_dlg = GroupSeriesConversionDialog(panel.get_groups_summary())
        try:
            assert len(conv_dlg.get_checked_indices()) == 30
            from PyQt6.QtCore import Qt

            for drop_idx in range(24, 30):
                conv_dlg.table.item(drop_idx, 0).setCheckState(Qt.CheckState.Unchecked)
            assert len(conv_dlg.get_checked_indices()) == 24
            conv_dlg._on_accept()
            panel.keep_only_group_indices(conv_dlg.selected_indices)
        finally:
            conv_dlg.close()

        assert panel.get_group_count() == 24
        dom_groups = panel.to_domain_groups(None, Language("IT"))
        assert len(dom_groups) == 24
        assert dom_groups[0].group_total == 3000.0  # 10 * 3 * 100 + 0 (FOC)

        # Costruzione richiesta PMS per singolo gruppo (#2): verifica Modalità Assistita & series_group_id
        doc_payload = {
            "id": 99,
            "kind": "C",
            "hash_id": "CSER-2027-001",
            "language": "IT",
            "is_group": True,
            "is_group_series": True,
            "guest_name": {"first_name": "Marco", "last_name": "Rossi TO", "phone": "+3902", "email": "to@example.com"},
            "stay_period": {"check_in": "2027-04-01", "check_out": "2027-10-30"},
            "party_composition": {"adults": 500, "children": 0, "infants": 0},
            "discount": {"kind": "NONE", "amount": 0.0, "reason": ""},
            "rate_plan": {"rate_plan_id": 10, "name": "Tariffa Standard", "conditions": ""},
            "payment_terms": {"payment_method_id": None, "instructions": "Bonifico"},
            "ending": {"ending_id": None, "text": ""},
            "group_series": raw_groups[:3],
        }
        pms_req, single_doc, grp_item = build_thin_client_pms_reservation_request_for_series_group(doc_payload, 1)
        assert pms_req.auto_confirm_deposit is False  # Tutela fiscale inderogabile
        assert pms_req.series_group_id == 501
        assert pms_req.is_group is True
        assert "Gruppo 2" in pms_req.group_name
        assert "Rossi TO" in pms_req.group_name
        assert single_doc.grand_total == 3000.0
        assert grp_item.group_id == 501
    finally:
        panel.close()
