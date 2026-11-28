"""Modulo `ui/shell/settings_wiring.py` dedicato a impostazioni collegamento dipendenze (della shell principale PyQt6)."""
from __future__ import annotations


def register_settings_page_adapters() -> None:
    """Avvia, configura o prepara impostazioni pagina adattatori (`register_settings_page_adapters`) (della shell principale PyQt6).
    """
    from api_sdk.client_config import is_http_thin_client
    from features.breakfast.ui.breakfast_settings import register_breakfast_settings_tab
    from features.housekeeping.ui.housekeeping_settings import register_housekeeping_settings_tab
    from features.quotes.domain.pms import DEFAULT_OPTION_EXPIRED_TEMPLATES
    from features.quotes.domain.pms_note_builder import (
        PRESET_CLEAN_2_LINES,
        PRESET_EXECUTIVE_3_LINES,
        PRESET_FINANCIAL_FOCUS,
        PRESET_QUOTE_CLEAN,
        PRESET_RECEPTION_FULL,
        PmsNoteContext,
        PmsNoteTemplateEngine,
    )
    from features.quotes.ui.settings_sections import register_quotes_settings_adapters
    from microservices.clients.pms_client import PmsServiceClient
    from ui.settings.registry import CrudModelHook, PmsSettingsPort, SettingsPageRegistry

    register_quotes_settings_adapters(SettingsPageRegistry, hook_cls=CrudModelHook)
    if not is_http_thin_client():
        from features.quotes.option_expiration_store import OptionExpirationStore
        from features.quotes.option_expirations import OptionExpirationService
        from features.quotes.pms_service import PmsApplicationService

        pms_cls = PmsApplicationService
        opt_svc_cls = OptionExpirationService
        opt_store = OptionExpirationStore
    else:
        pms_cls = PmsServiceClient
        opt_svc_cls = None
        opt_store = None

    SettingsPageRegistry.register_pms_port(
        PmsSettingsPort(
            pms_service_cls=pms_cls,
            option_expiration_service_cls=opt_svc_cls,
            option_expiration_store=opt_store,
            default_option_expired_templates=DEFAULT_OPTION_EXPIRED_TEMPLATES,
            note_engine=PmsNoteTemplateEngine,
            note_context_cls=PmsNoteContext,
            preset_clean_2_lines=PRESET_CLEAN_2_LINES,
            preset_executive_3_lines=PRESET_EXECUTIVE_3_LINES,
            preset_financial_focus=PRESET_FINANCIAL_FOCUS,
            preset_quote_clean=PRESET_QUOTE_CLEAN,
            preset_reception_full=PRESET_RECEPTION_FULL,
        )
    )
    SettingsPageRegistry.register_section_registrar("breakfast", register_breakfast_settings_tab)
    SettingsPageRegistry.register_section_registrar("housekeeping", register_housekeeping_settings_tab)
