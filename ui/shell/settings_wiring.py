"""Modulo `ui/shell/settings_wiring.py` dedicato a impostazioni collegamento dipendenze (della shell principale PyQt6)."""
from __future__ import annotations


def register_settings_page_adapters() -> None:
    """Registra gli adattatori delle pagine Impostazioni per il Thin Client HTTP (`register_settings_page_adapters`)."""
    from features.breakfast.ui.breakfast_settings import register_breakfast_settings_tab
    from features.housekeeping.ui.housekeeping_settings import register_housekeeping_settings_tab
    from features.night_audit.ui.night_audit_settings import register_night_audit_settings_tab
    from features.credits_audit.ui.credits_audit_settings import register_credits_audit_settings_tab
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
    SettingsPageRegistry.register_pms_port(
        PmsSettingsPort(
            pms_service_cls=PmsServiceClient,
            option_expiration_service_cls=None,
            option_expiration_store=None,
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
    SettingsPageRegistry.register_section_registrar("night_audit", register_night_audit_settings_tab)
    SettingsPageRegistry.register_section_registrar("credits_audit", register_credits_audit_settings_tab)
