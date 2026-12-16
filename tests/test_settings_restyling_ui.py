"""Test UI PyQt6 per il restyling completo del pannello Impostazioni PaoloSoft (`tests/test_settings_restyling_ui.py`).

Verifica i principi chiave di UI/UX applicati trasversalmente alle 27 sezioni Impostazioni:
- Ricerca semantica istantanea in `SettingsTab` con stato vuoto e pulsante di ripristino;
- Filtro live, etichette italiane e abilitazione contestuale su selezione in `BasicCrudWidget`;
- Presenza di `QScrollArea` (senza overflow orizzontale) su `HousekeepingSettingsPanel` e `CreditsAuditSettingsWidget`;
- Divulgazione progressiva collassabile in `SettingsSectionCard` e `BrowserHeadersEditorWidget`.
"""
from __future__ import annotations

from types import SimpleNamespace

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QScrollArea
import pytest

from api_sdk.remote_catalogs import (
    CatalogHttpCache,
    RemoteCatalogItemDto,
    RemoteRoomType,
    RemoteSystemSettingsDto,
)
from features.settings_ui_kit import SettingsSectionCard


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    """Inizializza un'istanza `QApplication` condivisa per i test PyQt6 (`qapp`).

    Returns:
        QApplication: Applicazione Qt attiva.
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_settings_section_card_collapsible_and_title_api(qapp: QApplication) -> None:
    """Verifica divulgazione progressiva (`collapsible`) e compatibilità `setTitle`/`title` di `SettingsSectionCard`."""
    card = SettingsSectionCard(
        "Sezione Avanzata",
        accent_color="#0284C7",
        subtitle="Opzioni secondarie nascoste di default.",
        collapsible=True,
        collapsed=True,
    )
    assert card.title() == "Sezione Avanzata"
    assert card.body_widget.isHidden() is True
    assert card.collapse_btn is not None
    assert card.collapse_btn.isChecked() is False

    card.set_expanded(True)
    assert card.body_widget.isHidden() is False
    assert card.collapse_btn.isChecked() is True

    card.setTitle("Titolo Aggiornato")
    assert card.title() == "Titolo Aggiornato"
    card.close()


def test_browser_headers_editor_progressive_disclosure(qapp: QApplication) -> None:
    """Verifica che `BrowserHeadersEditorWidget` parta compresso quando vuoto e si espanda con header attivi."""
    from ui.settings.headers_editor import BrowserHeadersEditorWidget

    editor = BrowserHeadersEditorWidget("Teya Business")
    assert editor.body_widget.isHidden() is True
    assert "default" in editor.header_count_badge.text().lower()

    editor.set_headers({"User-Agent": "CustomBot/1.0"})
    assert editor.body_widget.isHidden() is False
    assert "1 header" in editor.header_count_badge.text().lower()
    editor.close()


def test_basic_crud_widget_live_filter_and_selection_buttons(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica filtro live, badge conteggio, etichette italiane e abilitazione pulsanti in `BasicCrudWidget`."""
    from ui.settings.basic_crud_widget import BasicCrudWidget

    fake_items = [
        RemoteCatalogItemDto(
            id=1,
            entity_type="room_types",
            sort_order=0,
            pms_room_code="STD_MAT",
            translations={"name": {"IT": "Standard Matrimoniale", "EN": "Standard Double"}},
        ),
        RemoteCatalogItemDto(
            id=2,
            entity_type="room_types",
            sort_order=1,
            pms_room_code="DLX_MAT",
            translations={"name": {"IT": "Deluxe Vista Mare", "EN": "Deluxe Sea View"}},
        ),
    ]
    fake_settings = RemoteSystemSettingsDto(raw={})

    monkeypatch.setattr(CatalogHttpCache, "load_all", lambda force_refresh=False: ({"room_types": fake_items}, fake_settings))
    monkeypatch.setattr(CatalogHttpCache, "get_system_settings", lambda force_refresh=False: fake_settings)
    monkeypatch.setattr(CatalogHttpCache, "get_items", lambda key, force_refresh=False: list(fake_items))

    widget = BasicCrudWidget(
        RemoteRoomType,
        headers=["Ordine", "Nome (IT)", "Nome (EN)", "Tipologia PMS"],
        columns=["sort_order", "name:IT", "name:EN", "pms_room_code"],
        order_by_col="sort_order",
    )
    try:
        assert widget.count_badge.text() == "2 elementi"
        # Verifica lista Hospitality moderna: niente numeri riga, niente griglia DB, niente colonna ID/Ordine
        assert widget.table.verticalHeader().isVisible() is False
        assert widget.table.horizontalHeader().isVisible() is False
        assert widget.table.showGrid() is False
        assert widget.table.columnCount() == 1
        assert widget.table.cellWidget(0, 0) is not None

        # Nessuna riga selezionata -> azioni contestuali disabilitate
        assert widget.edit_btn.isEnabled() is False
        assert widget.delete_btn.isEnabled() is False
        assert widget.move_up_btn.isEnabled() is False
        assert widget.move_down_btn.isEnabled() is False

        # Selezione prima riga -> modifica/elimina/giù attivi, su disabilitato
        widget.table.selectRow(0)
        assert widget.edit_btn.isEnabled() is True
        assert widget.delete_btn.isEnabled() is True
        assert widget.move_up_btn.isEnabled() is False
        assert widget.move_down_btn.isEnabled() is True

        # Filtro live: "deluxe" nasconde riga 0 e mostra solo riga 1
        widget.filter_input.setText("deluxe")
        assert widget.table.isRowHidden(0) is True
        assert widget.table.isRowHidden(1) is False
        assert widget.filter_status_lbl.isHidden() is False
        assert "1 di 2" in widget.filter_status_lbl.text()

        # Reset filtro -> entrambe le righe visibili
        widget.filter_input.clear()
        assert widget.table.isRowHidden(0) is False
        assert widget.table.isRowHidden(1) is False
    finally:
        widget.close()


def test_housekeeping_and_credits_audit_settings_are_scrollable(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica che Governante e Controllo Accrediti usino `QScrollArea` senza overflow orizzontale e `SettingsSectionCard`."""
    import features.credits_audit.ui.credits_audit_settings as ca_mod
    import features.housekeeping.ui.housekeeping_settings as hk_mod

    monkeypatch.setattr(
        hk_mod,
        "load_housekeeping_settings",
        lambda: {
            "include_maintenance": True,
            "default_export_dir": "",
            "default_delivery_channel": "email",
            "email_recipients": ["governante@hotel.it"],
            "email_subject": "Situazione Governante",
            "email_template": "Testo",
            "whatsapp_recipient": "",
            "whatsapp_template": "",
        },
    )
    monkeypatch.setattr(
        ca_mod,
        "get_core_service_client",
        lambda: SimpleNamespace(get_credits_audit_config=lambda: {}),
    )

    hk_panel = hk_mod.HousekeepingSettingsPanel()
    hk_widget = hk_panel.setup_housekeeping_tab()
    ca_widget = ca_mod.CreditsAuditSettingsWidget()
    try:
        hk_scrolls = hk_widget.findChildren(QScrollArea)
        ca_scrolls = ca_widget.findChildren(QScrollArea)
        assert len(hk_scrolls) >= 1
        assert len(ca_scrolls) >= 1
        assert hk_scrolls[0].horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert ca_scrolls[0].horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert len(hk_widget.findChildren(SettingsSectionCard)) >= 3
        assert len(ca_widget.findChildren(SettingsSectionCard)) >= 2
    finally:
        hk_widget.close()
        hk_panel.close()
        ca_widget.close()


def test_settings_tab_semantic_search_and_category_toggle(
    qapp: QApplication,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifica la ricerca semantica (es. 'tassa', 'ollama', 'parcheggio'), stato vuoto e comprimi/espandi in `SettingsTab`."""
    from ui.settings.tab import SettingsTab
    from ui.shell.settings_wiring import register_settings_page_adapters

    register_settings_page_adapters()
    fake_settings = RemoteSystemSettingsDto(raw={"hotel_name": "Hotel Test"})
    fake_catalogs = {
        "languages": [RemoteCatalogItemDto(id=1, entity_type="languages", code="IT", name="Italiano", is_default=True)],
        "room_types": [],
        "board_bases": [],
        "rate_plans": [],
        "payment_methods": [],
        "document_endings": [],
        "template_sections": [],
    }
    monkeypatch.setattr(CatalogHttpCache, "load_all", lambda force_refresh=False: (fake_catalogs, fake_settings))
    monkeypatch.setattr(CatalogHttpCache, "get_system_settings", lambda force_refresh=False: fake_settings)
    monkeypatch.setattr(CatalogHttpCache, "get_items", lambda key, force_refresh=False: list(fake_catalogs.get(key, [])))
    monkeypatch.setattr(CatalogHttpCache, "get_languages", lambda force_refresh=False: list(fake_catalogs["languages"]))

    def _find_nav_item(tree, target_key: str):
        """Individua nella `QTreeWidget` la voce corrispondente a `target_key` (`_find_nav_item`)."""
        for i in range(tree.topLevelItemCount()):
            cat = tree.topLevelItem(i)
            for j in range(cat.childCount()):
                child = cat.child(j)
                if child.data(0, Qt.ItemDataRole.UserRole) == target_key:
                    return child
        return None

    tab = SettingsTab()
    try:
        assert tab.objectName() == "SettingsTab"
        total_leaves = sum(tab.nav_tree.topLevelItem(i).childCount() for i in range(tab.nav_tree.topLevelItemCount()))
        assert total_leaves >= 25

        # Ricerca semantica: "ollama" trova checkin_ai
        tab.search_filter.setText("ollama")
        assert _find_nav_item(tab.nav_tree, "checkin_ai").isHidden() is False
        assert _find_nav_item(tab.nav_tree, "rooms").isHidden() is True
        assert tab.search_empty_frame.isHidden() is True

        # Ricerca semantica: "parcheggio" trova pms_pos (Catalogo POS & Veicoli)
        tab.search_filter.setText("parcheggio")
        assert _find_nav_item(tab.nav_tree, "pms_pos").isHidden() is False

        # Ricerca senza corrispondenze -> mostra stato vuoto
        tab.search_filter.setText("zzzz_inesistente_999")
        assert tab.search_empty_frame.isHidden() is False

        # Reset ricerca -> ripristina tutte le sezioni
        tab.search_filter.clear()
        assert tab.search_empty_frame.isHidden() is True
        assert _find_nav_item(tab.nav_tree, "general").isHidden() is False

        # Toggle comprimi / espandi categorie
        tab._toggle_all_categories()
        assert tab._all_categories_expanded is False
        tab._toggle_all_categories()
        assert tab._all_categories_expanded is True
    finally:
        tab.shutdown()
        tab.close()
