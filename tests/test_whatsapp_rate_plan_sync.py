"""Test di regressione Client per allineamento piano tariffario su contesto, conversione multi-opzione e scraping (`tests/test_whatsapp_rate_plan_sync.py`)."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QApplication, QComboBox, QInputDialog

from api_sdk.remote_catalogs import CatalogHttpCache, RemoteCatalogItemDto, RemoteSystemSettingsDto
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DocumentKind, RateType
from features.quotes.domain.line_items import RoomLineItem
from features.quotes.domain.modes import WorkflowModeFactory
from features.quotes.domain.scraping import ScrapedRoomOffer
from features.quotes.domain.value_objects import (
    GuestName,
    Language,
    PartyComposition,
    RatePlanSnapshot,
    StayPeriod,
)
from features.quotes.rendering.context_builder import DocumentContextBuilder
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot
from features.quotes.ui.components.room_row import RoomRowComponent
from features.quotes.ui.generator.persistence_controller import GeneratorPersistenceMixin
from features.quotes.ui.generator.scraping_controller import GeneratorScrapingMixin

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


def _install_catalog_cache(monkeypatch) -> CatalogSnapshot:
    """Popola `CatalogHttpCache` con dati fittizi comprensivi di piano Flessibile e NRF (`_install_catalog_cache`).

    Args:
        monkeypatch: Fixture pytest per patching temporaneo.

    Returns:
        CatalogSnapshot: Snapshot cataloghi coerente con la cache fittizia.
    """
    room_items = [
        RemoteCatalogItemDto.from_api_dict(
            "room_types",
            {"id": 1, "translations": {"name": {"IT": "Classic"}, "description": {"IT": "Camera Classic"}}},
        ),
    ]
    board_items = [
        RemoteCatalogItemDto.from_api_dict(
            "board_bases",
            {"id": 100, "translations": {"name": {"IT": "B&B"}, "description": {"IT": "Colazione"}}},
        ),
    ]
    rp_items = [
        RemoteCatalogItemDto.from_api_dict(
            "rate_plans",
            {
                "id": 10,
                "translations": {
                    "name": {"IT": "Tariffa Flessibile"},
                    "conditions_text": {"IT": "Cancellazione gratuita entro 7 giorni."},
                },
            },
        ),
        RemoteCatalogItemDto.from_api_dict(
            "rate_plans",
            {
                "id": 20,
                "translations": {
                    "name": {"IT": "Tariffa Non Rimborsabile (NRF)"},
                    "conditions_text": {"IT": "Prepagata, non rimborsabile."},
                },
            },
        ),
    ]
    items_map = {
        "room_types": room_items,
        "board_bases": board_items,
        "rate_plans": rp_items,
    }
    monkeypatch.setattr(CatalogHttpCache, "load_all", staticmethod(lambda force_refresh=False: None))
    monkeypatch.setattr(CatalogHttpCache, "get_items", staticmethod(lambda key: list(items_map.get(key, []))))
    monkeypatch.setattr(
        CatalogHttpCache,
        "get_system_settings",
        staticmethod(lambda: RemoteSystemSettingsDto(raw={"default_rate_plan_id": 10})),
    )
    return CatalogSnapshot(
        ui_lang="it",
        room_types=((1, "Classic"),),
        rate_plans=((10, "Tariffa Flessibile"), (20, "Tariffa Non Rimborsabile (NRF)")),
        board_bases=((100, "B&B"),),
        board_name_to_id={"b&b": 100},
    )


def test_client_context_builder_fallback_and_uniform_promotion() -> None:
    """Verifica che `DocumentContextBuilder` lato Client sia allineato al Server su fallback legacy e promozione uniforme."""
    stay = StayPeriod(date(2026, 7, 10), date(2026, 7, 13))

    # 1. Fallback condizioni legacy dalla testa documento
    doc_legacy = Document(
        id=1,
        kind=DocumentKind.CONFIRMATION,
        hash_id="C-1",
        progressive_number=1,
        status_id=3,
        language=Language.IT,
        guest_name=GuestName("Mario", "Rossi"),
        stay_period=stay,
        party_composition=PartyComposition(2, 0, 0),
        rooms=[
            RoomLineItem(
                1, 1, 1, 120.0, RateType.PER_NIGHT, "Classic", "", "B&B", "",
                rate_plan_id=20,
                snapshot_rate_plan_name="Tariffa Non Rimborsabile (NRF)",
                snapshot_rate_plan_conditions="",
            )
        ],
        rate_plan=RatePlanSnapshot(20, "Tariffa Non Rimborsabile (NRF)", "Prepagata, non rimborsabile."),
    )
    ctx_legacy = DocumentContextBuilder().build(doc_legacy)
    assert ctx_legacy["rooms"][0]["rate_plan_conditions"] == "Prepagata, non rimborsabile."
    assert ctx_legacy["snapshot_rate_plan_conditions"] == "Prepagata, non rimborsabile."

    # 2. Promozione piano uniforme esplicito sopra default obsoleto
    doc_override = Document(
        id=2,
        kind=DocumentKind.CONFIRMATION,
        hash_id="C-2",
        progressive_number=2,
        status_id=3,
        language=Language.IT,
        guest_name=GuestName("Mario", "Rossi"),
        stay_period=stay,
        party_composition=PartyComposition(2, 0, 0),
        rooms=[
            RoomLineItem(
                1, 1, 1, 100.0, RateType.PER_NIGHT, "Classic", "", "B&B", "",
                rate_plan_id=20,
                snapshot_rate_plan_name="Tariffa Non Rimborsabile (NRF)",
                snapshot_rate_plan_conditions="Prepagata, non rimborsabile.",
            )
        ],
        rate_plan=RatePlanSnapshot(10, "Tariffa Flessibile", "Cancellazione gratuita."),
    )
    ctx_override = DocumentContextBuilder().build(doc_override)
    assert ctx_override["snapshot_rate_plan_name"] == "Tariffa Non Rimborsabile (NRF)"
    assert ctx_override["snapshot_rate_plan_conditions"] == "Prepagata, non rimborsabile."


def test_multi_option_conversion_shows_rate_plan_and_syncs_document_combo(monkeypatch) -> None:
    """Verifica che la conversione multi-opzione mostri il piano in lista e allinei `rate_plan_combo` alla proposta scelta."""
    _ensure_qapp()
    snap = _install_catalog_cache(monkeypatch)
    captured_items: list[str] = []

    def _fake_get_item(_parent, _title, _label, items, *_args, **_kwargs):
        captured_items.extend(items)
        return items[1], True  # Sceglie la Proposta 2 (NRF)

    monkeypatch.setattr(QInputDialog, "getItem", _fake_get_item)

    class _ConversionHarness(GeneratorPersistenceMixin):
        """Harness minimale per testare `_confirm_proposal_selection_on_conversion`."""

        def __init__(self) -> None:
            self.multi_option_check = SimpleNamespace(isChecked=lambda: True, blockSignals=lambda _v: False, setChecked=lambda _v: None)
            self.rate_plan_combo = QComboBox()
            for rp_id, rp_name in snap.rate_plans:
                self.rate_plan_combo.addItem(rp_name, rp_id)
            self.rate_plan_combo.setCurrentIndex(0)  # Default Flessibile (10)
            self.loaded_rate_plan_snapshot = {"rate_plan_id": 10, "name": "Tariffa Flessibile"}
            self.room_inputs: list[RoomRowComponent] = []
            self.inherited_synced = 0

        def remove_room_row(self, comp: RoomRowComponent) -> None:
            if comp in self.room_inputs:
                self.room_inputs.remove(comp)

        def _sync_room_inherited_rate_plan_labels(self) -> None:
            self.inherited_synced += 1

        @staticmethod
        def tr(text: str) -> str:
            return text

    harness = _ConversionHarness()
    q_mode = WorkflowModeFactory.from_selection(DocumentKind.QUOTATION, is_group=False)
    c_mode = WorkflowModeFactory.from_selection(DocumentKind.CONFIRMATION, is_group=False)

    r1 = RoomRowComponent(QDate(2026, 7, 10), QDate(2026, 7, 13), q_mode, lambda: None, lambda _r: None)
    r1.populate_catalog(None, catalog_snapshot=snap)
    r1.room_combo.setCurrentIndex(r1.room_combo.findData(1))
    r1.board_combo.setCurrentIndex(r1.board_combo.findData(100))
    r1.rate_plan_combo.setCurrentIndex(r1.rate_plan_combo.findData(10))
    r1.price_spin.setValue(120.0)

    r2 = RoomRowComponent(QDate(2026, 7, 10), QDate(2026, 7, 13), q_mode, lambda: None, lambda _r: None)
    r2.populate_catalog(None, catalog_snapshot=snap)
    r2.room_combo.setCurrentIndex(r2.room_combo.findData(1))
    r2.board_combo.setCurrentIndex(r2.board_combo.findData(100))
    r2.rate_plan_combo.setCurrentIndex(r2.rate_plan_combo.findData(20))
    r2.loaded_rate_plan_snapshot = {"rate_plan_id": 20, "name": "Tariffa Non Rimborsabile (NRF)"}
    r2.price_spin.setValue(100.0)

    harness.room_inputs = [r1, r2]
    converted = harness._confirm_proposal_selection_on_conversion(c_mode)

    assert converted is True
    assert "[Tariffa Flessibile]" in captured_items[0]
    assert "[Tariffa Non Rimborsabile (NRF)]" in captured_items[1]
    assert harness.rate_plan_combo.currentData() == 20
    assert harness.loaded_rate_plan_snapshot == {"rate_plan_id": 20, "name": "Tariffa Non Rimborsabile (NRF)"}
    assert harness.inherited_synced == 1


def test_apply_scraped_offer_syncs_document_rate_plan_only_for_single_room(monkeypatch) -> None:
    """Verifica che `_apply_scraped_offer` aggiorni `rate_plan_combo` su camera singola e lo preservi in multi-camera/multi-opzione."""
    _ensure_qapp()
    snap = _install_catalog_cache(monkeypatch)

    class _ScrapeHarness(GeneratorScrapingMixin):
        """Harness minimale per testare `_apply_scraped_offer`."""

        def __init__(self, *, multi_option: bool = False) -> None:
            self.rate_plan_combo = QComboBox()
            for rp_id, rp_name in snap.rate_plans:
                self.rate_plan_combo.addItem(rp_name, rp_id)
            self.rate_plan_combo.setCurrentIndex(0)  # Default Flessibile (10)
            self.multi_option_check = SimpleNamespace(isChecked=lambda: multi_option)
            self.loaded_rate_plan_snapshot = None
            self.room_inputs: list[RoomRowComponent] = []
            self._active_scraping_room = None
            self.dirty = False
            self.previews = 0

        def _sync_room_inherited_rate_plan_labels(self) -> None:
            for r in self.room_inputs:
                r.set_inherited_rate_plan_label(self.rate_plan_combo.currentText())

        def set_dirty(self, val: bool) -> None:
            self.dirty = val

        def update_preview(self) -> None:
            self.previews += 1

    nrf_offer = ScrapedRoomOffer(
        raw_room_name="Classic",
        raw_rate_plan_name="Tariffa Non Rimborsabile (NRF)",
        raw_board_name="B&B",
        price=300.0,
        rate_type=RateType.PER_STAY,
        nights=3,
        matched_room_type_id=1,
        matched_rate_plan_id=20,
        matched_board_basis_id=100,
    )
    mode = WorkflowModeFactory.from_selection(DocumentKind.QUOTATION, is_group=False)

    # 1. Camera singola non multi-opzione: aggiorna anche rate_plan_combo a NRF (20)
    h_single = _ScrapeHarness(multi_option=False)
    r_single = RoomRowComponent(QDate(2026, 7, 10), QDate(2026, 7, 13), mode, lambda: None, lambda _r: None)
    r_single.populate_catalog(None, catalog_snapshot=snap)
    h_single.room_inputs = [r_single]
    h_single._active_scraping_room = r_single
    h_single._apply_scraped_offer(nrf_offer)
    assert r_single.rate_plan_combo.currentData() == 20
    assert h_single.rate_plan_combo.currentData() == 20

    # 2. Multi-camera: preserva il default Flessibile (10) a livello documento
    h_multi = _ScrapeHarness(multi_option=False)
    r_a = RoomRowComponent(QDate(2026, 7, 10), QDate(2026, 7, 13), mode, lambda: None, lambda _r: None)
    r_b = RoomRowComponent(QDate(2026, 7, 10), QDate(2026, 7, 13), mode, lambda: None, lambda _r: None)
    r_a.populate_catalog(None, catalog_snapshot=snap)
    r_b.populate_catalog(None, catalog_snapshot=snap)
    h_multi.room_inputs = [r_a, r_b]
    h_multi._active_scraping_room = r_b
    h_multi._apply_scraped_offer(nrf_offer)
    assert r_b.rate_plan_combo.currentData() == 20
    assert h_multi.rate_plan_combo.currentData() == 10

    # 3. Multi-opzione con 1 camera: preserva comunque il default Flessibile (10)
    h_mo = _ScrapeHarness(multi_option=True)
    r_mo = RoomRowComponent(QDate(2026, 7, 10), QDate(2026, 7, 13), mode, lambda: None, lambda _r: None)
    r_mo.populate_catalog(None, catalog_snapshot=snap)
    h_mo.room_inputs = [r_mo]
    h_mo._active_scraping_room = r_mo
    h_mo._apply_scraped_offer(nrf_offer)
    assert r_mo.rate_plan_combo.currentData() == 20
    assert h_mo.rate_plan_combo.currentData() == 10
