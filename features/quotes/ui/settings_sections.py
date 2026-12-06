"""Modulo `features/quotes/ui/settings_sections.py` dedicato a impostazioni sezioni documento (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import importlib.util
from typing import Any, Callable, Optional

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import is_http_thin_client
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

def _has_module_spec(module_name: str) -> bool:
    """Verifica in sicurezza la disponibilità di moduli ORM lato Server (`_has_module_spec`).

    Args:
        module_name (str): Nome del modulo da controllare.

    Returns:
        bool: `True` se presente nel runtime.
    """
    try:
        return importlib.util.find_spec(module_name) is not None
    except (ImportError, ModuleNotFoundError, ValueError):
        return False


_HAS_ORM_MODELS = _has_module_spec("sqlalchemy") and _has_module_spec("core.db.models")

if _HAS_ORM_MODELS:
    from core.db.models import SupportedLanguage
    from features.quotes.persistence.models import (
        BoardBasis,
        DocStatus,
        DocumentEnding,
        DocumentMeetingModel,
        DocumentModel,
        DocumentRoomModel,
        DocumentSectionModel,
        DocumentSupplementModel,
        MeetingRoom,
        MeetingRoomLayout,
        PaymentMethod,
        RatePlan,
        RoomType,
        Supplement,
        TemplateSection,
    )
else:
    SupportedLanguage = RemoteSupportedLanguage
    BoardBasis = RemoteBoardBasis
    DocStatus = RemoteDocStatus
    DocumentEnding = RemoteDocumentEnding
    DocumentMeetingModel = None  # type: ignore[assignment]
    DocumentModel = None  # type: ignore[assignment]
    DocumentRoomModel = None  # type: ignore[assignment]
    DocumentSectionModel = None  # type: ignore[assignment]
    DocumentSupplementModel = None  # type: ignore[assignment]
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
                headers=["Name (IT)", "Name (EN)", "Price (€)", "Logic"],
                columns=["name:IT", "name:EN", "default_price", "pricing_logic"],
                editable_columns=["name", "description", "default_price", "pricing_logic"],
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


def _clear_sys_settings_fk(sys_settings: Any, obj_id: int, *attrs: str) -> None:
    """Rimuove o azzera sistema impostazioni fk (`_clear_sys_settings_fk`) (del modulo Preventivi e Conferme).

    Args:
        sys_settings (Any): Parametro relativo a sistema impostazioni (`sys_settings`).
        obj_id (int): Identificativo univoco relativo a oggetto (`obj_id`).
        *attrs (str): Parametro relativo a attrs (`attrs`).
    """
    if not sys_settings:
        return
    for attr in attrs:
        if getattr(sys_settings, attr, None) == obj_id:
            setattr(sys_settings, attr, None)


def _check_doc_status_delete(session: Any, obj: Any, _sys_settings: Any) -> Optional[tuple[str, str]]:
    """Verifica e valida documento stato eliminazione (`_check_doc_status_delete`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        _sys_settings (Any): Parametro relativo a sistema impostazioni (`_sys_settings`).

    Returns:
        Optional[tuple[str, str]]: Collezione degli elementi estratti o elaborati.
    """
    in_use = session.query(DocumentModel).filter_by(status_id=obj.id).count()
    if in_use:
        return (
            "Cannot Delete",
            f"This status is assigned to {in_use} document(s).\nChange their status from the Dashboard first.",
        )
    return None


def _doc_status_before_add(session: Any, data: dict[str, Any]) -> None:
    """Esegue l'operazione di documento stato prima di aggiunta (`_doc_status_before_add`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        data (dict[str, Any]): Dizionario o payload di dati strutturati.
    """
    if data.get("is_default_quote"):
        session.query(DocStatus).update({DocStatus.is_default_quote: False})
    if data.get("is_default_confirmation"):
        session.query(DocStatus).update({DocStatus.is_default_confirmation: False})


def _doc_status_before_edit(session: Any, obj: Any, data: dict[str, Any]) -> None:
    """Esegue l'operazione di documento stato prima di campo di modifica (`_doc_status_before_edit`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        data (dict[str, Any]): Dizionario o payload di dati strutturati.
    """
    if data.get("is_default_quote"):
        session.query(DocStatus).filter(DocStatus.id != obj.id).update(
            {DocStatus.is_default_quote: False}
        )
    if data.get("is_default_confirmation"):
        session.query(DocStatus).filter(DocStatus.id != obj.id).update(
            {DocStatus.is_default_confirmation: False}
        )


def _check_template_section_delete(_session: Any, obj: Any, _sys_settings: Any) -> Optional[tuple[str, str]]:
    """Verifica e valida modello (template) sezione documento eliminazione (`_check_template_section_delete`) (del modulo Preventivi e Conferme).

    Args:
        _session (Any): Parametro relativo a sessione (`_session`).
        obj (Any): Parametro relativo a oggetto (`obj`).
        _sys_settings (Any): Parametro relativo a sistema impostazioni (`_sys_settings`).

    Returns:
        Optional[tuple[str, str]]: Collezione degli elementi estratti o elaborati.
    """
    if obj.internal_name in ("Scadenza Offerta", "Tassa Soggiorno"):
        return (
            "Cannot Delete System Section",
            f"'{obj.internal_name}' is a built-in system section.\n"
            "You can edit its text or default toggles instead of deleting it.",
        )
    return None


def _cleanup_template_section(session: Any, obj: Any, _sys_settings: Any) -> None:
    """Rimuove o azzera modello (template) sezione documento (`_cleanup_template_section`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        _sys_settings (Any): Parametro relativo a sistema impostazioni (`_sys_settings`).
    """
    session.query(DocumentSectionModel).filter_by(section_id=obj.id).update(
        {DocumentSectionModel.section_id: None}
    )


def _cleanup_document_ending(session: Any, obj: Any, sys_settings: Any) -> None:
    """Rimuove o azzera documento chiusura documento (`_cleanup_document_ending`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        sys_settings (Any): Parametro relativo a sistema impostazioni (`sys_settings`).
    """
    session.query(DocumentModel).filter_by(ending_id=obj.id).update(
        {DocumentModel.ending_id: None}
    )
    _clear_sys_settings_fk(
        sys_settings,
        obj.id,
        "default_quote_ending_id",
        "default_quote_ending_group_id",
        "default_confirmation_ending_id",
        "default_confirmation_ending_group_id",
    )


def _cleanup_rate_plan(session: Any, obj: Any, sys_settings: Any) -> None:
    """Rimuove o azzera tariffa piano tariffario (`_cleanup_rate_plan`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        sys_settings (Any): Parametro relativo a sistema impostazioni (`sys_settings`).
    """
    session.query(DocumentModel).filter_by(rate_plan_id=obj.id).update(
        {DocumentModel.rate_plan_id: None}
    )
    session.query(DocumentRoomModel).filter_by(rate_plan_id=obj.id).update(
        {DocumentRoomModel.rate_plan_id: None}
    )
    _clear_sys_settings_fk(
        sys_settings,
        obj.id,
        "default_rate_plan_id",
        "default_rate_plan_group_id",
    )


def _cleanup_payment_method(session: Any, obj: Any, sys_settings: Any) -> None:
    """Rimuove o azzera pagamento metodo (`_cleanup_payment_method`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        sys_settings (Any): Parametro relativo a sistema impostazioni (`sys_settings`).
    """
    session.query(DocumentModel).filter_by(payment_method_id=obj.id).update(
        {DocumentModel.payment_method_id: None}
    )
    _clear_sys_settings_fk(
        sys_settings,
        obj.id,
        "default_payment_method_id",
        "default_payment_method_group_id",
    )


def _cleanup_board_basis(session: Any, obj: Any, sys_settings: Any) -> None:
    """Rimuove o azzera trattamento (`_cleanup_board_basis`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        sys_settings (Any): Parametro relativo a sistema impostazioni (`sys_settings`).
    """
    session.query(DocumentRoomModel).filter_by(board_basis_id=obj.id).update(
        {DocumentRoomModel.board_basis_id: None}
    )
    _clear_sys_settings_fk(sys_settings, obj.id, "default_board_basis_id")


def _cleanup_room_type(session: Any, obj: Any, _sys_settings: Any) -> None:
    """Rimuove o azzera camera tipo (`_cleanup_room_type`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        _sys_settings (Any): Parametro relativo a sistema impostazioni (`_sys_settings`).
    """
    session.query(DocumentRoomModel).filter_by(room_type_id=obj.id).update(
        {DocumentRoomModel.room_type_id: None}
    )


def _cleanup_supplement(session: Any, obj: Any, _sys_settings: Any) -> None:
    """Rimuove o azzera supplemento (`_cleanup_supplement`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        _sys_settings (Any): Parametro relativo a sistema impostazioni (`_sys_settings`).
    """
    session.query(DocumentSupplementModel).filter_by(supplement_id=obj.id).update(
        {DocumentSupplementModel.supplement_id: None}
    )


def _cleanup_meeting_room(session: Any, obj: Any, _sys_settings: Any) -> None:
    """Rimuove o azzera sala meeting camera (`_cleanup_meeting_room`) (del modulo Preventivi e Conferme).

    Args:
        session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        obj (Any): Parametro relativo a oggetto (`obj`).
        _sys_settings (Any): Parametro relativo a sistema impostazioni (`_sys_settings`).
    """
    session.query(DocumentMeetingModel).filter_by(meeting_room_id=obj.id).update(
        {DocumentMeetingModel.meeting_room_id: None}
    )
    session.query(MeetingRoomLayout).filter_by(meeting_room_id=obj.id).delete()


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

        if session is None or is_http_thin_client():
            CatalogHttpCache.load_all()
            rate_plans = CatalogHttpCache.get_items("rate_plans")
            board_bases = CatalogHttpCache.get_items("board_bases")
            payment_methods = CatalogHttpCache.get_items("payment_methods")
            doc_endings = CatalogHttpCache.get_items("document_endings")
            sections = CatalogHttpCache.get_items("template_sections")
            if settings is None:
                settings = CatalogHttpCache.get_system_settings()
            sec_val = next((s for s in sections if s.internal_name == "Scadenza Offerta"), None)
        else:
            rate_plans = session.query(RatePlan).all()
            board_bases = session.query(BoardBasis).all()
            payment_methods = session.query(PaymentMethod).all()
            doc_endings = session.query(DocumentEnding).all()
            sec_val = session.query(TemplateSection).filter_by(internal_name="Scadenza Offerta").first()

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
        if session is None or is_http_thin_client():
            sec_val = next(
                (
                    s
                    for s in CatalogHttpCache.get_items("template_sections")
                    if s.internal_name == "Scadenza Offerta"
                ),
                None,
            )
            if sec_val and sec_val.id:
                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sdk.core.update_catalog_item(
                        "template_sections",
                        sec_val.id,
                        {"is_default_on": ind_on, "is_default_group": grp_on},
                    )
                finally:
                    sdk.close()
                CatalogHttpCache.invalidate()
        else:
            sec_val = session.query(TemplateSection).filter_by(internal_name="Scadenza Offerta").first()
            if sec_val:
                sec_val.is_default_on = ind_on
                sec_val.is_default_group = grp_on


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
        DocStatus,
        hook_cls(
            before_add=_doc_status_before_add,
            before_edit=_doc_status_before_edit,
            check_can_delete=_check_doc_status_delete,
        ),
    )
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
            check_can_delete=_check_template_section_delete,
            cleanup_before_delete=_cleanup_template_section,
        ),
    )
    registry.register_crud_hook(
        DocumentEnding,
        hook_cls(cleanup_before_delete=_cleanup_document_ending),
    )
    registry.register_crud_hook(
        RatePlan,
        hook_cls(cleanup_before_delete=_cleanup_rate_plan),
    )
    registry.register_crud_hook(
        PaymentMethod,
        hook_cls(cleanup_before_delete=_cleanup_payment_method),
    )
    registry.register_crud_hook(
        BoardBasis,
        hook_cls(cleanup_before_delete=_cleanup_board_basis),
    )
    registry.register_crud_hook(
        RoomType,
        hook_cls(cleanup_before_delete=_cleanup_room_type),
    )
    registry.register_crud_hook(
        Supplement,
        hook_cls(
            enum_fields={"pricing_logic": PricingLogic},
            cleanup_before_delete=_cleanup_supplement,
        ),
    )
    registry.register_crud_hook(
        MeetingRoom,
        hook_cls(cleanup_before_delete=_cleanup_meeting_room),
    )
    registry.register_general_defaults_port(QuotesGeneralDefaultsAdapter())
    registry.register_section_registrar("quotes", register_quote_settings_tabs)
