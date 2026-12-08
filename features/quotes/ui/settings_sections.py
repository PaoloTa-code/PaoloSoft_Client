"""Modulo `features/quotes/ui/settings_sections.py` dedicato a impostazioni sezioni documento (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from typing import Any, Callable

from api_sdk.client import get_shared_api_client
from api_sdk.remote_catalogs import (
    CatalogHttpCache,
    RemoteBoardBasis,
    RemoteDocStatus,
    RemoteDocumentEnding,
    RemoteMeetingRoom,
    RemoteMeetingRoomLayout,
    RemotePaymentMethod,
    RemoteRatePlan,
    RemoteRoomType,
    RemoteSupplement,
    RemoteSupportedLanguage,
    RemoteTemplateSection,
)
from core.i18n import get_ui_lang_code
from features.quotes.domain.enums import PricingLogic

SupportedLanguage = RemoteSupportedLanguage
BoardBasis = RemoteBoardBasis
DocStatus = RemoteDocStatus
DocumentEnding = RemoteDocumentEnding
MeetingRoom = RemoteMeetingRoom
MeetingRoomLayout = RemoteMeetingRoomLayout
PaymentMethod = RemotePaymentMethod
RatePlan = RemoteRatePlan
RoomType = RemoteRoomType
Supplement = RemoteSupplement
TemplateSection = RemoteTemplateSection


def register_quote_settings_tabs(
    settings_host: Any,
    *,
    crud_widget_cls: Callable[..., Any],
    meeting_dialog_cls: Any,
) -> None:
    """Avvia, configura o prepara preventivo impostazioni schede UI (`register_quote_settings_tabs`) (del modulo Preventivi e Conferme).

    Args:
        settings_host (Any): Parametro relativo a impostazioni host (`settings_host`).
        crud_widget_cls (Callable[..., Any]): Parametro relativo a catalogo CRUD widget grafico cls (`crud_widget_cls`).
        meeting_dialog_cls (Any): Parametro relativo a sala meeting finestra di dialogo cls (`meeting_dialog_cls`).
    """
    tr = getattr(settings_host, "tr", lambda text: text)

    specs: list[tuple[str, str, str, Any, dict[str, Any]]] = [
        (
            "rooms",
            "rooms_tab",
            tr("Room Types"),
            RoomType,
            dict(
                headers=["Order", "Name (IT)", "Name (EN)", "Tipologia PMS"],
                columns=["sort_order", "name:IT", "name:EN", "pms_room_code"],
                editable_columns=["sort_order", "pms_room_code", "name", "description"],
                order_by_col="sort_order",
            ),
        ),
        (
            "meeting_rooms",
            "meeting_rooms_tab",
            tr("Meeting Rooms"),
            MeetingRoom,
            dict(
                headers=["Order", "Name (IT)", "Name (EN)", "Max Pax", "Net Rate (€)"],
                columns=["sort_order", "name:IT", "name:EN", "max_occupancy", "default_net_rate"],
                editable_columns=[
                    "sort_order",
                    "name",
                    "description",
                    "max_occupancy",
                    "default_net_rate",
                ],
                order_by_col="sort_order",
                custom_dialog_class=meeting_dialog_cls,
            ),
        ),
        (
            "board_bases",
            "board_bases_tab",
            tr("Board Basis"),
            BoardBasis,
            dict(
                headers=["Name (IT)", "Name (EN)"],
                columns=["name:IT", "name:EN"],
                editable_columns=["name", "description"],
                is_default_setter="default_board_basis_id",
            ),
        ),
        (
            "rate_plans",
            "rate_plans_tab",
            tr("Rate Plans"),
            RatePlan,
            dict(
                headers=["Name (IT)", "Name (EN)"],
                columns=["name:IT", "name:EN"],
                editable_columns=["name", "conditions_text"],
                is_default_setter="default_rate_plan_id",
                is_group_default_setter="default_rate_plan_group_id",
            ),
        ),
        (
            "supplements",
            "supplements_tab",
            tr("Supplements"),
            Supplement,
            dict(
                headers=["Name (IT)", "Name (EN)", "Price (€)", "Logic", "PMS"],
                columns=["name:IT", "name:EN", "default_price", "pricing_logic", "send_to_pms"],
                editable_columns=[
                    "name",
                    "description",
                    "default_price",
                    "pricing_logic",
                    "send_to_pms",
                    "pms_product_id",
                    "pms_charge_category_name",
                    "pms_description",
                ],
            ),
        ),
        (
            "payments",
            "payments_tab",
            tr("Payment Methods"),
            PaymentMethod,
            dict(
                headers=["Name (IT)", "Name (EN)"],
                columns=["name:IT", "name:EN"],
                editable_columns=["name", "instructions_text", "confirmation_text"],
                is_default_setter="default_payment_method_id",
                is_group_default_setter="default_payment_method_group_id",
            ),
        ),
        (
            "sections",
            "sections_tab",
            tr("Template Sections"),
            TemplateSection,
            dict(
                headers=[
                    "Order",
                    "Section Name",
                    "Title (IT)",
                    "Title (EN)",
                    "Default (Quote)",
                    "Default (Group Quote)",
                    "Default (Confirm)",
                    "Default (Group Confirm)",
                ],
                columns=[
                    "sort_order",
                    "internal_name",
                    "title:IT",
                    "title:EN",
                    "is_default_on",
                    "is_default_group",
                    "is_default_confirmation",
                    "is_default_group_confirmation",
                ],
                editable_columns=[
                    "sort_order",
                    "internal_name",
                    "title",
                    "content_text",
                    "is_default_on",
                    "is_default_group",
                    "is_default_confirmation",
                    "is_default_group_confirmation",
                ],
                order_by_col="sort_order",
            ),
        ),
        (
            "endings",
            "endings_tab",
            tr("Document Endings"),
            DocumentEnding,
            dict(
                headers=["Name (IT)", "Name (EN)", "Type (Q/C)"],
                columns=["name:IT", "name:EN", "document_type"],
                editable_columns=["document_type", "name", "text"],
                is_default_setter="document_endings",
                is_group_default_setter="document_endings",
            ),
        ),
        (
            "statuses",
            "statuses_tab",
            tr("Document Statuses"),
            DocStatus,
            dict(
                headers=["Name (IT)", "Name (EN)", "Default (Quote)", "Default (Confirm)"],
                columns=["name:IT", "name:EN", "is_default_quote", "is_default_confirmation"],
                editable_columns=["name", "is_default_quote", "is_default_confirmation"],
            ),
        ),
        (
            "languages",
            "languages_tab",
            tr("Languages"),
            SupportedLanguage,
            dict(
                headers=["Order", "Code", "Language Name", "Default"],
                columns=["sort_order", "code", "name", "is_default"],
                editable_columns=["sort_order", "code", "name", "is_default"],
                order_by_col="sort_order",
            ),
        ),
    ]

    for key, attr_name, title, model_cls, kwargs in specs:
        if hasattr(settings_host, "register_lazy_tab"):
            settings_host.register_lazy_tab(
                key,
                title,
                lambda mc=model_cls, kw=kwargs: crud_widget_cls(mc, **kw),
                attr_name=attr_name,
            )
        else:
            widget = crud_widget_cls(model_cls, **kwargs)
            settings_host.register_tab(key, widget, title, attr_name=attr_name)


class QuotesGeneralDefaultsAdapter:
    """Adattatore e client di integrazione `QuotesGeneralDefaultsAdapter` per preventivi generale valori predefiniti adattatore (del modulo Preventivi e Conferme).
    """

    @staticmethod
    def _set_combo_selection(combo: Any, target_id: Any) -> None:
        """Imposta e aggiorna menu a tendina selezione (`_set_combo_selection`) di `QuotesGeneralDefaultsAdapter`.

        Args:
            combo (Any): Parametro relativo a menu a tendina (`combo`).
            target_id (Any): Identificativo univoco relativo a destinazione / target (`target_id`).
        """
        if target_id:
            idx = combo.findData(target_id)
            if idx >= 0:
                combo.setCurrentIndex(idx)

    def load_defaults(self, host: Any, session: Any, settings: Any) -> None:
        """Carica e inizializza valori predefiniti (`load_defaults`) di `QuotesGeneralDefaultsAdapter`.

        Args:
            host (Any): Parametro relativo a host (`host`).
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
        """
        tr = getattr(host, "tr", lambda text: text)
        lang = get_ui_lang_code()
        none_label = tr("-- Nessuno / Primo Disponibile --")

        for combo in (
            host.default_rate_plan_combo,
            host.default_rate_plan_group_combo,
            host.default_board_basis_combo,
            host.default_payment_method_combo,
            host.default_payment_method_group_combo,
            host.default_quote_ending_combo,
            host.default_quote_ending_group_combo,
            host.default_confirmation_ending_combo,
            host.default_confirmation_ending_group_combo,
        ):
            combo.clear()
            combo.addItem(none_label, None)

        CatalogHttpCache.load_all()
        rate_plans = CatalogHttpCache.get_items("rate_plans")
        board_bases = CatalogHttpCache.get_items("board_bases")
        payment_methods = CatalogHttpCache.get_items("payment_methods")
        doc_endings = CatalogHttpCache.get_items("document_endings")
        sections = CatalogHttpCache.get_items("template_sections")
        if settings is None:
            settings = CatalogHttpCache.get_system_settings()
        sec_val = next((s for s in sections if s.internal_name == "Scadenza Offerta"), None)

        for rp in rate_plans:
            rp_name = rp.get_localized("name", lang)
            host.default_rate_plan_combo.addItem(rp_name, rp.id)
            host.default_rate_plan_group_combo.addItem(rp_name, rp.id)

        for bb in board_bases:
            host.default_board_basis_combo.addItem(bb.get_localized("name", lang), bb.id)

        for pm in payment_methods:
            pm_name = pm.get_localized("name", lang)
            host.default_payment_method_combo.addItem(pm_name, pm.id)
            host.default_payment_method_group_combo.addItem(pm_name, pm.id)

        for end in doc_endings:
            end_name = end.get_localized("name", lang)
            if end.document_type == "Q":
                host.default_quote_ending_combo.addItem(end_name, end.id)
                host.default_quote_ending_group_combo.addItem(end_name, end.id)
            elif end.document_type == "C":
                host.default_confirmation_ending_combo.addItem(end_name, end.id)
                host.default_confirmation_ending_group_combo.addItem(end_name, end.id)

        if settings:
            self._set_combo_selection(host.default_rate_plan_combo, settings.default_rate_plan_id)
            self._set_combo_selection(
                host.default_rate_plan_group_combo, settings.default_rate_plan_group_id
            )
            self._set_combo_selection(host.default_board_basis_combo, settings.default_board_basis_id)
            self._set_combo_selection(
                host.default_payment_method_combo, settings.default_payment_method_id
            )
            self._set_combo_selection(
                host.default_payment_method_group_combo, settings.default_payment_method_group_id
            )
            self._set_combo_selection(host.default_quote_ending_combo, settings.default_quote_ending_id)
            self._set_combo_selection(
                host.default_quote_ending_group_combo, settings.default_quote_ending_group_id
            )
            self._set_combo_selection(
                host.default_confirmation_ending_combo, settings.default_confirmation_ending_id
            )
            self._set_combo_selection(
                host.default_confirmation_ending_group_combo,
                settings.default_confirmation_ending_group_id,
            )

        val_rule = (
            settings.validity_days_before_checkin
            if settings and settings.validity_days_before_checkin is not None
            else 0
        )
        idx_rule = host.validity_rule_combo.findData(val_rule)
        host.validity_rule_combo.setCurrentIndex(idx_rule if idx_rule >= 0 else 0)

        if sec_val:
            host.default_validity_ind_check.setChecked(bool(sec_val.is_default_on))
            host.default_validity_grp_check.setChecked(bool(sec_val.is_default_group))
        else:
            host.default_validity_ind_check.setChecked(True)
            host.default_validity_grp_check.setChecked(False)

    def save_defaults(self, host: Any, session: Any, settings: Any) -> None:
        """Salva in modo persistente valori predefiniti (`save_defaults`) di `QuotesGeneralDefaultsAdapter`.

        Args:
            host (Any): Parametro relativo a host (`host`).
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            settings (Any): Oggetto o dizionario contenente le impostazioni di sistema (`SystemSettings`).
        """
        settings.default_rate_plan_id = host.default_rate_plan_combo.currentData()
        settings.default_rate_plan_group_id = host.default_rate_plan_group_combo.currentData()
        settings.default_board_basis_id = host.default_board_basis_combo.currentData()
        settings.default_payment_method_id = host.default_payment_method_combo.currentData()
        settings.default_payment_method_group_id = host.default_payment_method_group_combo.currentData()
        settings.default_quote_ending_id = host.default_quote_ending_combo.currentData()
        settings.default_quote_ending_group_id = host.default_quote_ending_group_combo.currentData()
        settings.default_confirmation_ending_id = host.default_confirmation_ending_combo.currentData()
        settings.default_confirmation_ending_group_id = (
            host.default_confirmation_ending_group_combo.currentData()
        )
        settings.validity_days_before_checkin = host.validity_rule_combo.currentData() or 0

        ind_on = host.default_validity_ind_check.isChecked()
        grp_on = host.default_validity_grp_check.isChecked()
        sec_val = next(
            (
                s
                for s in CatalogHttpCache.get_items("template_sections")
                if s.internal_name == "Scadenza Offerta"
            ),
            None,
        )
        if sec_val and sec_val.id:
            get_shared_api_client().core.update_catalog_item(
                "template_sections",
                sec_val.id,
                {"is_default_on": ind_on, "is_default_group": grp_on},
            )
            CatalogHttpCache.invalidate()


def register_quotes_settings_adapters(registry: Any, *, hook_cls: Any) -> None:
    """Avvia, configura o prepara preventivi impostazioni adattatori (`register_quotes_settings_adapters`) (del modulo Preventivi e Conferme).

    Args:
        registry (Any): Istanza del registro dei provider o degli adattatori.
        hook_cls (Any): Parametro relativo a hook cls (`hook_cls`).
    """
    registry.register_model("meeting_room", MeetingRoom)
    registry.register_model("meeting_room_layout", MeetingRoomLayout)
    registry.register_model("pricing_logic", PricingLogic)

    registry.register_crud_hook(
        TemplateSection,
        hook_cls(
            protected_readonly_fields={
                "internal_name": (
                    ("Scadenza Offerta", "Tassa Soggiorno"),
                    "Nome identificativo di sistema protetto (non modificabile).",
                )
            },
            label_overrides={"is_default_confirmation": "is_default_confirmation_sec"},
        ),
    )
    registry.register_crud_hook(
        Supplement,
        hook_cls(
            enum_fields={"pricing_logic": PricingLogic},
        ),
    )
    registry.register_general_defaults_port(QuotesGeneralDefaultsAdapter())
    registry.register_section_registrar("quotes", register_quote_settings_tabs)
