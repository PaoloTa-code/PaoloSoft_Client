"""Modulo `features/quotes/ui/generator/tab.py` dedicato a scheda UI (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from typing import Optional
import weakref

from PyQt6.QtCore import Qt, QTimer, QEvent, QObject
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QScrollArea,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from features.quotes.domain.enums import DocumentKind
from features.quotes.domain.modes import WorkflowMode, WorkflowModeFactory
from features.quotes.ui.components import (
    MeetingRowComponent,
    RoomRowComponent,
    SectionRowComponent,
    SupplementRowComponent,
)
from features.quotes.ui.generator.document_mapper import GeneratorDocumentMapperMixin
from features.quotes.ui.generator.export_controller import GeneratorExportMixin
from features.quotes.ui.generator.payment_controller import GeneratorPaymentMixin
from features.quotes.ui.generator.persistence_controller import GeneratorPersistenceMixin
from features.quotes.ui.generator.pms_controller import GeneratorPmsMixin
from features.quotes.ui.generator.preview_controller import GeneratorPreviewMixin
from features.quotes.ui.generator.scraping_controller import GeneratorScrapingMixin
from features.quotes.ui.generator.sections import (
    build_conditions_and_payment_link_groups,
    build_discount_and_expiration_groups,
    build_doc_settings_group,
    build_guest_info_group,
    build_preview_panel,
    build_rooms_and_meetings_groups,
    build_supplements_sections_and_ending_groups,
    build_top_actions_bar,
)
from features.quotes.ui.generator.state import GeneratorState
from ui.clipboard_utils import install_global_clipboard_paste_support


class FormWheelScrollFilter(QObject):
    """Classe `FormWheelScrollFilter` che rappresenta e gestisce modulo UI rotellina del mouse scorrimento filtro (del modulo Preventivi e Conferme).

    Attributes:
        _active_filters (set[FormWheelScrollFilter]): Parametro relativo a attivo filtri (`_active_filters`).
        _scroll_area_ref: Parametro relativo a scorrimento area riferimento (`_scroll_area_ref`).
        _container_ref: Parametro relativo a container riferimento (`_container_ref`).
    """

    _active_filters: set[FormWheelScrollFilter] = set()

    def __init__(
        self,
        scroll_area: QScrollArea,
        container: QWidget,
        parent: Optional[QObject] = None,
    ) -> None:
        """Inizializza una nuova istanza di `FormWheelScrollFilter` configurando lo stato interno e le dipendenze.

        Args:
            scroll_area (QScrollArea): Parametro relativo a scorrimento area (`scroll_area`).
            container (QWidget): Parametro relativo a container (`container`).
            parent (Optional[QObject]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(None)
        self._scroll_area_ref = weakref.ref(scroll_area) if scroll_area is not None else None
        self._container_ref = weakref.ref(container) if container is not None else None
        FormWheelScrollFilter._active_filters.add(self)

    @classmethod
    def cleanup_all(cls) -> None:
        """Rimuove o azzera tutti gli elementi (`cleanup_all`) di `FormWheelScrollFilter`."""
        app = QApplication.instance()
        for f in list(cls._active_filters):
            if app is not None:
                try:
                    app.removeEventFilter(f)
                except Exception:
                    pass
        cls._active_filters.clear()

    @property
    def scroll_area(self) -> Optional[QScrollArea]:
        """Esegue l'operazione di scorrimento area (`scroll_area`) di `FormWheelScrollFilter`.

        Returns:
            Optional[QScrollArea]: Istanza di `Optional[QScrollArea]` risultante dall'esecuzione.
        """
        return self._scroll_area_ref() if self._scroll_area_ref is not None else None

    @property
    def container(self) -> Optional[QWidget]:
        """Esegue l'operazione di container (`container`) di `FormWheelScrollFilter`.

        Returns:
            Optional[QWidget]: Istanza di `Optional[QWidget]` risultante dall'esecuzione.
        """
        return self._container_ref() if self._container_ref is not None else None

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        """Filtra e intercetta gli eventi Qt sui widget registrati di `FormWheelScrollFilter`.

        Args:
            obj (QObject): Parametro relativo a oggetto (`obj`).
            event (QEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if event.type() == QEvent.Type.Wheel:
            try:
                container = self.container
                scroll_area = self.scroll_area
                if container is None or scroll_area is None:
                    self.cleanup()
                    return False
                target = obj
                while target and not isinstance(
                    target, (QComboBox, QAbstractSpinBox, QTextEdit)
                ):
                    target = target.parent()
                if target and container.isAncestorOf(target):
                    if (
                        isinstance(target, QComboBox)
                        and target.view()
                        and target.view().isVisible()
                    ):
                        return False
                    if (
                        isinstance(target, QTextEdit)
                        and target.verticalScrollBar()
                        and target.verticalScrollBar().maximum() > 0
                    ):
                        return False
                    app = QApplication.instance()
                    if app and scroll_area.viewport():
                        app.sendEvent(scroll_area.viewport(), event)
                    return True
            except (RuntimeError, AttributeError):
                return False
        return False

    def cleanup(self) -> None:
        """Esegue l'operazione di pulizia risorse (`cleanup`) di `FormWheelScrollFilter`."""
        FormWheelScrollFilter._active_filters.discard(self)
        app = QApplication.instance()
        if app is not None:
            try:
                app.removeEventFilter(self)
            except Exception:
                pass

    def __del__(self) -> None:
        """Esegue l'operazione di eliminazione (`__del__`) di `FormWheelScrollFilter`."""
        self.cleanup()


def _state_prop(attr: str):
    """Esegue l'operazione di stato proprietà (`_state_prop`) (del modulo Preventivi e Conferme).

    Args:
        attr (str): Parametro relativo a attributo (`attr`).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """

    def _get(self):
        """Esegue l'operazione di recupero (`_get`) (del modulo Preventivi e Conferme).

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        return getattr(self.state, attr)

    def _set(self, value):
        """Esegue l'operazione di impostazione (`_set`) (del modulo Preventivi e Conferme).

        Args:
            value: Valore da assegnare, convertire o validare.
        """
        setattr(self.state, attr, value)

    return property(_get, _set)


class GeneratorTab(
    QWidget,
    GeneratorPersistenceMixin,
    GeneratorExportMixin,
    GeneratorPmsMixin,
    GeneratorPreviewMixin,
    GeneratorDocumentMapperMixin,
    GeneratorPaymentMixin,
    GeneratorScrapingMixin,
):
    """Componente grafico PyQt6 `GeneratorTab` dedicato a generatore scheda UI (del modulo Preventivi e Conferme).

    Attributes:
        _confirm_discard_unsaved (bool): Parametro relativo a conferma scarto non salvate (`_confirm_discard_unsaved`).
        _confirm_zero_price_rooms (bool): Parametro relativo a conferma zero prezzo camere (`_confirm_zero_price_rooms`).
        loaded_document_id: Identificativo univoco relativo a caricato documento (`loaded_document_id`).
        loaded_document_hash: Parametro relativo a caricato documento codice hash (`loaded_document_hash`).
        loaded_document_type: Parametro relativo a caricato documento tipo (`loaded_document_type`).
        source_quote_hash: Codice hash del preventivo originario da cui deriva la conferma.
        loaded_language: Parametro relativo a caricato lingua (`loaded_language`).
        is_manual_preview_editing: Flag booleano di controllo per verifica manuale anteprima modifica (`is_manual_preview_editing`).
        has_manual_preview_override: Flag booleano di controllo per presenza di manuale anteprima sovrascrittura (`has_manual_preview_override`).
        loaded_supp_snapshots: Parametro relativo a caricato supplemento snapshot (`loaded_supp_snapshots`).
        loaded_sec_snapshots: Parametro relativo a caricato secondi / sezione snapshot (`loaded_sec_snapshots`).
        loaded_custom_sections: Parametro relativo a caricato personalizzato sezioni documento (`loaded_custom_sections`).
    """

    _confirm_discard_unsaved: bool = True
    _confirm_zero_price_rooms: bool = True

    loaded_document_id = _state_prop("loaded_document_id")
    loaded_document_hash = _state_prop("loaded_document_hash")
    loaded_document_type = _state_prop("loaded_document_type")
    source_quote_hash = _state_prop("source_quote_hash")
    loaded_language = _state_prop("loaded_language")
    is_manual_preview_editing = _state_prop("is_manual_preview_editing")
    has_manual_preview_override = _state_prop("has_manual_preview_override")
    _web_view_dirty = _state_prop("web_view_dirty")
    loaded_supp_snapshots = _state_prop("loaded_supp_snapshots")
    loaded_sec_snapshots = _state_prop("loaded_sec_snapshots")
    loaded_custom_sections = _state_prop("loaded_custom_sections")
    loaded_rate_plan_snapshot = _state_prop("loaded_rate_plan_snapshot")
    _current_preview_html = _state_prop("current_preview_html")
    is_dirty = _state_prop("is_dirty")
    is_loading = _state_prop("is_loading")
    _active_scraping_room = _state_prop("active_scraping_room")
    linked_incoming_email = _state_prop("linked_incoming_email")

    def __init__(self) -> None:
        """Inizializza una nuova istanza di `GeneratorTab` configurando lo stato interno e le dipendenze."""
        super().__init__()
        self.state = GeneratorState()
        self._scraping_worker = None
        self._payment_worker = None
        self._payment_status_worker = None

        self.room_inputs: list[RoomRowComponent] = []
        self.meeting_inputs: list[MeetingRowComponent] = []
        self.supp_inputs: list[SupplementRowComponent] = []
        self.sec_items: list[SectionRowComponent] = []

        self._preview_debounce_timer = QTimer(self)
        self._preview_debounce_timer.setSingleShot(True)
        self._preview_debounce_timer.setInterval(150)
        self._preview_debounce_timer.timeout.connect(self.update_preview)

        layout = QHBoxLayout()
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.left_container = QWidget()
        left_container_layout = QVBoxLayout(self.left_container)
        left_container_layout.setContentsMargins(0, 0, 0, 0)
        left_container_layout.setSpacing(6)
        left_container_layout.addWidget(build_top_actions_bar(self))

        self.left_panel = QScrollArea()
        self.left_panel.setWidgetResizable(True)
        self.left_panel.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        inner_left_widget = QWidget()
        inner_left_widget.setObjectName("inner_left_widget")
        left_layout = QVBoxLayout()

        left_layout.addWidget(build_doc_settings_group(self))
        left_layout.addWidget(build_guest_info_group(self))

        room_grp, meeting_grp = build_rooms_and_meetings_groups(self)
        left_layout.addWidget(room_grp)
        left_layout.addWidget(meeting_grp)

        cond_grp, pl_grp = build_conditions_and_payment_link_groups(self)
        left_layout.addWidget(cond_grp)
        left_layout.addWidget(pl_grp)

        disc_grp, exp_grp = build_discount_and_expiration_groups(self)
        left_layout.addWidget(disc_grp)
        left_layout.addWidget(exp_grp)

        supp_grp, sec_grp, end_grp = build_supplements_sections_and_ending_groups(self)
        left_layout.addWidget(supp_grp)
        left_layout.addWidget(sec_grp)
        left_layout.addWidget(end_grp)
        left_layout.addStretch()

        inner_left_widget.setLayout(left_layout)
        self.left_panel.setWidget(inner_left_widget)
        left_container_layout.addWidget(self.left_panel, 1)

        app = QApplication.instance()
        if app:
            install_global_clipboard_paste_support(app)
            self._wheel_filter = FormWheelScrollFilter(
                self.left_panel, inner_left_widget, parent=self
            )
            app.installEventFilter(self._wheel_filter)
            wf = self._wheel_filter
            self.destroyed.connect(lambda *_: wf.cleanup())

        right_container = build_preview_panel(self)

        splitter.addWidget(self.left_container)
        splitter.addWidget(right_container)
        self.left_container.setMinimumWidth(380)
        self.left_panel.setMinimumWidth(380)
        splitter.setSizes([400, 800])
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

        layout.addWidget(splitter)
        self.setLayout(layout)

        self.load_dynamic_data()

        if is_http_thin_client():
            s_obj = CatalogHttpCache.get_system_settings()
            if s_obj:
                self.multi_option_check.setChecked(
                    bool(getattr(s_obj, "default_quote_multi_option", False))
                )
        else:
            from core.db.engine import get_session
            from features.quotes.persistence.models import SystemSettings

            session_init = get_session()
            try:
                s_obj = session_init.query(SystemSettings).first()
                if s_obj:
                    self.multi_option_check.setChecked(
                        bool(getattr(s_obj, "default_quote_multi_option", False))
                    )
            finally:
                session_init.close()
        self._update_multi_option_visibility()
        self._update_payment_link_visibility()
        self._update_room_titles()
        self._init_payment_link_defaults()
        self._update_payment_link_visibility()
        self._update_pms_button_visibility()

        self.connect_signals()
        self.is_loading = False
        self.set_dirty(False)
        QTimer.singleShot(500, self.update_preview)

    @property
    def current_preview_html(self) -> str:
        """Esegue l'operazione di corrente anteprima HTML (`current_preview_html`) di `GeneratorTab`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if hasattr(self, "_preview_debounce_timer") and self._preview_debounce_timer.isActive():
            self._preview_debounce_timer.stop()
            self.update_preview()
        return self._current_preview_html

    @current_preview_html.setter
    def current_preview_html(self, value: str) -> None:
        """Esegue l'operazione di corrente anteprima HTML (`current_preview_html`) di `GeneratorTab`.

        Args:
            value (str): Valore da assegnare, convertire o validare.
        """
        if hasattr(self, "_preview_debounce_timer") and self._preview_debounce_timer.isActive():
            self._preview_debounce_timer.stop()
        self._current_preview_html = value

    def changeEvent(self, event: QEvent) -> None:
        """Esegue l'operazione di modifica evento (`changeEvent`) di `GeneratorTab`.

        Args:
            event (QEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate_ui()
        super().changeEvent(event)

    def retranslate_ui(self) -> None:
        """Aggiorna dinamicamente tutte le etichette e i testi traducibili dell'interfaccia di `GeneratorTab`.
        """
        self.doc_group.setTitle(self.tr("Document Settings"))
        self._lbl_doc_type.setText(self.tr("Type:"))
        self._lbl_doc_target.setText(self.tr("Target:"))
        self._lbl_doc_lang.setText(self.tr("Language:"))

        self.guest_group.setTitle(self.tr("Guest Info"))
        self._lbl_first_name.setText(self.tr("First Name *:"))
        self._lbl_last_name.setText(self.tr("Last Name *:"))
        self._lbl_phone.setText(self.tr("Phone / Telefono:"))
        self._lbl_email.setText(self.tr("Email:"))
        self._lbl_guest_notes.setText(self.tr("Special Requests / Notes:"))
        self.guest_notes_edit.setPlaceholderText(
            self.tr("Optional: twin beds, crib, food allergies/intolerances, arrival time...")
        )

        self.room_group.setTitle(self.tr("Rooms"))
        self.multi_option_check.setText(self.tr("Proposte alternative (scelta tra più soluzioni)"))
        self.add_room_btn.setText(self.tr("Add Room"))

        self.meeting_group.setTitle(self.tr("Sale Meeting / Meeting Rooms"))
        self.add_meeting_btn.setText(self.tr("Add Meeting Room / Aggiungi Sala"))

        self.cond_group.setTitle(self.tr("Booking Conditions"))
        self._lbl_rate_plan.setText(self.tr("Rate Plan (Default):"))
        self._lbl_payment_method.setText(self.tr("Payment Method:"))
        self._lbl_payment_text.setText(self.tr("Payment Text:"))
        self._lbl_caparra.setText(self.tr("Caparra Confirmatoria:"))

        self.disc_group.setTitle(self.tr("Discounts"))
        self._lbl_disc_type.setText(self.tr("Type:"))
        self._lbl_disc_amount.setText(self.tr("Amount:"))
        self._lbl_disc_reason.setText(self.tr("Reason:"))

        self.exp_group.setTitle(self.tr("Offer Validity / Scadenza Offerta"))
        self.supp_group.setTitle(self.tr("Supplements"))
        self.sec_group.setTitle(self.tr("Template Sections (Clauses)"))
        self.save_sec_order_btn.setText(self.tr("Save Default Order"))
        self.ending_group.setTitle(self.tr("Document Ending / Chiusura"))
        self._lbl_ending_preset.setText(self.tr("Ending Preset:"))
        self._lbl_ending_text.setText(self.tr("Ending Text:"))

        self.clear_btn.setText(self.tr("Clear / New Document"))
        self.send_email_btn.setText(self.tr("Send by Email"))
        self.send_wa_btn.setText(self.tr("Send To WhatsApp"))
        self.reset_preview_btn.setText(self.tr("Ripristina da Modulo"))
        if hasattr(self, "format_paste_btn"):
            self.format_paste_btn.setText(self.tr("📋 Incolla"))
            self.format_paste_btn.setToolTip(self.tr("Incolla testo dagli appunti (Ctrl+V)"))
        if self.is_manual_preview_editing:
            self.edit_preview_btn.setText(self.tr("Blocca Modifiche"))
            self.preview_mode_lbl.setText(self.tr("✏️ Modifica Manuale ATTIVA (Scrivi direttamente nel testo)"))
        elif self.has_manual_preview_override:
            self.edit_preview_btn.setText(self.tr("Modifica sul Posto"))
            self.preview_mode_lbl.setText(self.tr("🔒 Modifiche Manuali Conservate"))
        else:
            self.edit_preview_btn.setText(self.tr("Modifica sul Posto"))
            self.preview_mode_lbl.setText(self.tr("🟢 Sincronizzato con modulo"))

        self._update_action_state()

    @property
    def check_in(self) -> QDateEdit:
        """Verifica e valida in (`check_in`) di `GeneratorTab`.

        Returns:
            QDateEdit: Istanza di `QDateEdit` risultante dall'esecuzione.
        """
        if self.room_inputs:
            return self.room_inputs[0].check_in_edit
        return self._fallback_cin

    @property
    def check_out(self) -> QDateEdit:
        """Verifica e valida output (`check_out`) di `GeneratorTab`.

        Returns:
            QDateEdit: Istanza di `QDateEdit` risultante dall'esecuzione.
        """
        if self.room_inputs:
            return self.room_inputs[0].check_out_edit
        return self._fallback_cout

    @property
    def current_mode(self) -> WorkflowMode:
        """Esegue l'operazione di corrente modalità (`current_mode`) di `GeneratorTab`.

        Returns:
            WorkflowMode: Istanza di `WorkflowMode` risultante dall'esecuzione.
        """
        kind = (
            DocumentKind.CONFIRMATION
            if self.doc_type_combo.currentIndex() == 1
            else DocumentKind.QUOTATION
        )
        is_group = self.target_type_combo.currentIndex() == 1
        return WorkflowModeFactory.from_selection(kind, is_group)

    def set_dirty(self, dirty: bool) -> None:
        """Imposta e aggiorna modificato (`set_dirty`) di `GeneratorTab`.

        Args:
            dirty (bool): Parametro relativo a modificato (`dirty`).
        """
        self.is_dirty = dirty
        self._update_action_state()

    def mark_dirty(self) -> None:
        """Esegue l'operazione di marcatura modificato (`mark_dirty`) di `GeneratorTab`."""
        if not self.is_loading:
            self.set_dirty(True)

    def _update_action_state(self) -> None:
        """Aggiorna e sincronizza action stato (`_update_action_state`) di `GeneratorTab`."""
        state = self.current_mode.get_action_button_state(
            self.loaded_document_id,
            self.loaded_document_type,
            self.is_dirty,
        )
        self.generate_btn.setText(self.tr(state.text))
        self.generate_btn.setEnabled(state.enabled)
        self.generate_btn.setToolTip(self.tr(state.tooltip) if state.tooltip else "")

        if self.loaded_document_id is None or self.is_dirty:
            send_tip = self.tr("Salva/Genera il documento per creare il codice identificativo ufficiale prima di inviarlo.")
        else:
            send_tip = self.tr("Invia documento ufficiale all'ospite")
        if hasattr(self, "send_email_btn"):
            self.send_email_btn.setToolTip(send_tip)
        if hasattr(self, "send_wa_btn"):
            self.send_wa_btn.setToolTip(send_tip)
        self._update_pms_button_visibility()

    def _set_caparra_visible(self, visible: bool) -> None:
        """Imposta e aggiorna caparra visibile (`_set_caparra_visible`) di `GeneratorTab`.

        Args:
            visible (bool): Parametro relativo a visibile (`visible`).
        """
        self.caparra_spin.setVisible(visible)
        if hasattr(self, "_lbl_caparra"):
            self._lbl_caparra.setVisible(visible)
        parent = self.caparra_spin.parentWidget()
        if parent and parent.layout():
            label = parent.layout().labelForField(self.caparra_spin)
            if label:
                label.setVisible(visible)

    def cleanup_event_filter(self) -> None:
        """Rimuove o azzera evento filtro (`cleanup_event_filter`) di `GeneratorTab`."""
        if hasattr(self, "_wheel_filter") and self._wheel_filter is not None:
            app = QApplication.instance()
            if app:
                try:
                    app.removeEventFilter(self._wheel_filter)
                except Exception:
                    pass

    def closeEvent(self, event) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `GeneratorTab` arrestando eventuali task attivi.

        Args:
            event: Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self.cleanup_event_filter()
        super().closeEvent(event)

    def __del__(self) -> None:
        """Esegue l'operazione di eliminazione (`__del__`) di `GeneratorTab`."""
        self.cleanup_event_filter()
