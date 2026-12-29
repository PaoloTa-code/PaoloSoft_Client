"""Modulo `features/quotes/ui/generator/persistence_controller.py` dedicato a persistenza controller (del modulo Preventivi e Conferme)."""
import logging
from typing import Any
from PyQt6.QtCore import QDate, QTime, QDateTime
from PyQt6.QtWidgets import QMessageBox, QInputDialog

logger = logging.getLogger(__name__)

from api_sdk.client import get_shared_api_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.exceptions import QuoteConversionCancelledError
from core.i18n import get_ui_lang_code
from features.quotes.domain.enums import DocumentKind
from features.quotes.domain.modes import WorkflowModeFactory
from features.quotes.ui.components import (
    RoomRowComponent,
    MeetingRowComponent,
    SupplementRowComponent,
    SectionRowComponent,
)
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot
from features.quotes.ui.generator.persistence_serializer import (
    build_loaded_model_shim_from_api_dict,
    extract_language_options,
    extract_loaded_document_snapshots,
    fetch_catalog_bundle,
)

_ConversionCancelledError = QuoteConversionCancelledError


class GeneratorPersistenceMixin:
    """Mixin funzionale `GeneratorPersistenceMixin` per la gestione di generatore persistenza mixin (del modulo Preventivi e Conferme).
    """

    def _populate_language_combo(self, preserve_code: str | None = None) -> None:
        """Compila e popola lingua menu a tendina (`_populate_language_combo`) di `GeneratorPersistenceMixin`.

        Args:
            preserve_code (str | None): Stringa o testo per conservazione codice (`preserve_code`).
        """
        codes, default_code = extract_language_options(None)

        prev_b = self.lang_combo.blockSignals(True)
        try:
            self.lang_combo.clear()
            for code in codes:
                self.lang_combo.addItem(code, code)
            target_code = preserve_code or default_code
            idx = self.lang_combo.findText(target_code)
            if idx >= 0:
                self.lang_combo.setCurrentIndex(idx)
            elif self.lang_combo.count() > 0:
                self.lang_combo.setCurrentIndex(0)
        finally:
            self.lang_combo.blockSignals(prev_b)

    def _get_current_stay_nights_and_guests(self) -> tuple[int, int]:
        """Calcola notti e ospiti correnti dal form del generatore per aggiornare i supplementi (`_get_current_stay_nights_and_guests`).

        Returns:
            tuple[int, int]: Coppia `(stay_nights, total_guests)` entrambi `>= 1`.
        """
        is_series = bool(getattr(self.current_mode, "is_group_series", False))
        if is_series and hasattr(self, "group_series_panel"):
            min_cin, max_cout = self.group_series_panel.get_date_bounds()
            nights = max(1, (max_cout.toPyDate() - min_cin.toPyDate()).days)
            return nights, 2
        if self.room_inputs:
            cins = [r.check_in_date.toPyDate() for r in self.room_inputs]
            couts = [r.check_out_date.toPyDate() for r in self.room_inputs]
            nights = max(1, (max(couts) - min(cins)).days)
            is_multi = (
                hasattr(self, "multi_option_check")
                and self.multi_option_check.isChecked()
                and not self.current_mode.is_group
                and self.current_mode.kind == DocumentKind.QUOTATION
            )
            if is_multi:
                guests = max(
                    1,
                    max(r.adults + r.children + r.infants for r in self.room_inputs),
                )
            else:
                guests = max(
                    1,
                    sum((r.adults + r.children + r.infants) * r.quantity for r in self.room_inputs),
                )
            return nights, guests
        cin = self._fallback_cin.date().toPyDate()
        cout = self._fallback_cout.date().toPyDate()
        return max(1, (cout - cin).days), 2

    def _sync_supplements_stay_and_language(self, *, update_language: bool = False) -> None:
        """Sincronizza notti soggiorno, numero ospiti e (opzionalmente) lingua su tutte le righe supplemento (`_sync_supplements_stay_and_language`).

        Args:
            update_language (bool): Se `True`, aggiorna il titolo localizzato sui supplementi di catalogo non personalizzati.
        """
        nights, guests = self._get_current_stay_nights_and_guests()
        doc_lang = (self.lang_combo.currentText() if hasattr(self, "lang_combo") else "IT") or "IT"
        for supp_comp in self.supp_inputs:
            if hasattr(supp_comp, "update_stay_context"):
                supp_comp.update_stay_context(nights, guests)
            if update_language and hasattr(supp_comp, "apply_language"):
                supp_comp.apply_language(doc_lang)

    def _on_room_changed(self, *_args) -> None:
        """Gestisce l'evento o il callback relativo a camera modificato (`_on_room_changed`) di `GeneratorPersistenceMixin`.

        Args:
            *_args: Parametro relativo a argomenti (`_args`).
        """
        self.mark_dirty()
        self._update_room_titles()
        self._sync_supplements_stay_and_language(update_language=False)
        self._update_validity_constraints()
        self.update_preview()

    def _on_series_changed(self, *_args) -> None:
        """Gestisce le modifiche provenienti dal pannello Serie di Gruppi (`_on_series_changed`).

        Args:
            *_args: Argomenti opzionali del segnale Qt.
        """
        if hasattr(self, "group_series_panel"):
            min_cin, max_cout = self.group_series_panel.get_date_bounds()
            prev_ci = self._fallback_cin.blockSignals(True)
            prev_co = self._fallback_cout.blockSignals(True)
            try:
                self._fallback_cin.setDate(min_cin)
                self._fallback_cout.setDate(max_cout)
            finally:
                self._fallback_cin.blockSignals(prev_ci)
                self._fallback_cout.blockSignals(prev_co)
        self.mark_dirty()
        self._update_validity_constraints()
        if hasattr(self, "_update_pms_button_visibility"):
            self._update_pms_button_visibility()
        self.update_preview()

    def _update_series_mode_visibility(self) -> None:
        """Sincronizza la visibilità dei controlli tra modalità standard e modalità Serie di Gruppi (`_update_series_mode_visibility`)."""
        is_series = bool(getattr(self.current_mode, "is_group_series", False))
        if hasattr(self, "room_group"):
            self.room_group.setVisible(not is_series)
        if hasattr(self, "series_group_box"):
            self.series_group_box.setVisible(is_series)
        if hasattr(self, "export_excel_btn"):
            self.export_excel_btn.setVisible(is_series)

    def add_room_row(self, *, session=None, catalog_snapshot=None) -> None:
        """Esegue l'operazione di aggiunta camera riga (`add_room_row`) di `GeneratorPersistenceMixin`.

        Args:
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            catalog_snapshot: Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        if self.room_inputs:
            default_cin = self.room_inputs[-1].check_in_date
            default_cout = self.room_inputs[-1].check_out_date
        else:
            default_cin = self._fallback_cin.date()
            default_cout = self._fallback_cout.date()

        row_comp = RoomRowComponent(
            default_cin=default_cin,
            default_cout=default_cout,
            mode=self.current_mode,
            on_change=self._on_room_changed,
            on_remove=self.remove_room_row,
            on_fetch_web=self.fetch_web_rates_for_room,
        )
        self.rooms_container_layout.addWidget(row_comp.widget)
        self.room_inputs.append(row_comp)

        if catalog_snapshot is not None:
            row_comp.populate_catalog(session, catalog_snapshot=catalog_snapshot)
        else:
            row_comp.populate_catalog(session)

        row_comp.set_inherited_rate_plan_label(self._get_selected_document_rate_plan_label())
        row_comp.connect_signals(self._on_room_changed)
        self._update_room_titles()
        self._on_room_changed()

    def remove_room_row(self, comp: RoomRowComponent) -> None:
        """Rimuove o azzera camera riga (`remove_room_row`) di `GeneratorPersistenceMixin`.

        Args:
            comp (RoomRowComponent): Parametro relativo a comp (`comp`).
        """
        self.rooms_container_layout.removeWidget(comp.widget)
        comp.widget.deleteLater()
        if comp in self.room_inputs:
            self.room_inputs.remove(comp)
        if getattr(self, "_active_scraping_room", None) == comp:
            self._active_scraping_room = None
        self._on_room_changed()

    def add_meeting_row(self, *, catalog_snapshot=None) -> None:
        """Esegue l'operazione di aggiunta sala meeting riga (`add_meeting_row`) di `GeneratorPersistenceMixin`.

        Args:
            catalog_snapshot: Parametro relativo a catalogo snapshot (`catalog_snapshot`).
        """
        row_comp = MeetingRowComponent(
            default_date=self.check_in.date(),
            get_lang_callable=lambda: self.lang_combo.currentText(),
            on_change=self.on_user_field_changed,
            on_remove=self.remove_meeting_row,
            catalog_snapshot=catalog_snapshot,
        )
        self.meetings_container_layout.addWidget(row_comp.widget)
        self.meeting_inputs.append(row_comp)

        row_comp.connect_signals(self.on_user_field_changed)
        row_comp.on_meeting_selection_changed()
        self.mark_dirty()
        self.update_preview()

    def remove_meeting_row(self, comp: MeetingRowComponent) -> None:
        """Rimuove o azzera sala meeting riga (`remove_meeting_row`) di `GeneratorPersistenceMixin`.

        Args:
            comp (MeetingRowComponent): Parametro relativo a comp (`comp`).
        """
        self.meetings_container_layout.removeWidget(comp.widget)
        comp.widget.deleteLater()
        if comp in self.meeting_inputs:
            self.meeting_inputs.remove(comp)
        self.mark_dirty()
        self.update_preview()

    def connect_signals(self) -> None:
        """Esegue l'operazione di connessione segnali Qt (`connect_signals`) di `GeneratorPersistenceMixin`.
        """
        self.doc_type_combo.currentIndexChanged.connect(self.on_doc_type_changed)
        self.target_type_combo.currentIndexChanged.connect(self.on_target_type_changed)
        self.lang_combo.currentIndexChanged.connect(self.on_lang_or_payment_changed)
        self.multi_option_check.toggled.connect(self._on_multi_option_toggled)
        self.first_name.textChanged.connect(self.on_user_text_changed)
        self.last_name.textChanged.connect(self.on_user_text_changed)
        self.phone_edit.textChanged.connect(self.on_user_text_changed)
        self.email_edit.textChanged.connect(self.on_user_text_changed)
        self._fallback_cin.dateChanged.connect(self.on_check_in_changed)
        self._fallback_cout.dateChanged.connect(self.on_user_field_changed)
        self.guest_notes_edit.textChanged.connect(self.on_user_text_changed)
        self.rate_plan_combo.currentIndexChanged.connect(self._on_document_rate_plan_changed)
        self.payment_combo.currentIndexChanged.connect(self.on_payment_method_changed)
        self.payment_text_edit.textChanged.connect(self.on_user_text_changed)
        self.caparra_spin.valueChanged.connect(self.on_user_field_changed)
        self.disc_type.currentIndexChanged.connect(self.on_user_field_changed)
        self.disc_amount.valueChanged.connect(self.on_user_field_changed)
        self.disc_reason.textChanged.connect(self.on_user_text_changed)
        if hasattr(self, "include_city_tax_check"):
            self.include_city_tax_check.toggled.connect(self._on_include_city_tax_toggled)
        self.exp_group.toggled.connect(self._on_validity_group_toggled)
        self.exp_date.dateChanged.connect(self._on_exp_date_or_time_changed)
        self.exp_time.timeChanged.connect(self._on_exp_date_or_time_changed)
        self.exp_datetime.dateTimeChanged.connect(self.on_user_field_changed)
        self.ending_combo.currentIndexChanged.connect(self.on_ending_changed)
        self.ending_text_edit.textChanged.connect(self.on_user_text_changed)
        self.payment_link_check.toggled.connect(self._on_payment_link_toggled)
        self.payment_link_target_combo.currentIndexChanged.connect(self._on_payment_link_target_changed)
        self.payment_link_amount_spin.valueChanged.connect(self._on_payment_link_data_changed)
        self.payment_link_ref_edit.textChanged.connect(self.on_user_text_changed)
        self.payment_link_url_edit.textChanged.connect(self._on_payment_link_data_changed)
        if hasattr(self, "billing_card"):
            self.billing_card.connect_signals(self._on_billing_changed)

    def _on_include_city_tax_toggled(self, _checked: bool) -> None:
        """Gestisce il cambio stato della casella di inclusione Tassa di Soggiorno nel totale (`_on_include_city_tax_toggled`).

        Args:
            _checked (bool): Nuovo stato della casella di inclusione tassa di soggiorno.
        """
        if getattr(self, "is_loading", False):
            return
        self.mark_dirty()
        self.last_backend_totals = None
        self.update_preview()
        if (
            hasattr(self, "payment_link_check")
            and self.payment_link_check.isChecked()
            and hasattr(self, "payment_link_target_combo")
            and self.payment_link_target_combo.currentData() == "total"
            and hasattr(self, "_update_payment_link_amount_from_target")
        ):
            self._update_payment_link_amount_from_target()

    def _on_section_row_toggled(self, sec_comp: SectionRowComponent, is_checked: bool) -> None:
        """Gestisce spunta e deselezione di una sezione clausola aggiornando anteprima e ripristino originale (`_on_section_row_toggled`).

        Args:
            sec_comp (SectionRowComponent): Componente riga sezione modificato dall'utente.
            is_checked (bool): Nuovo stato della casella di spunta.
        """
        if getattr(self, "is_loading", False):
            return
        self.mark_dirty()
        self._sync_section_toggle_to_preview(
            sec_id=int(sec_comp.sec_id),
            internal_name=getattr(sec_comp, "internal_name", "") or "",
            is_checked=bool(is_checked),
            sec_comp=sec_comp,
        )

    _on_section_row_toggled._accepts_section_component = True

    def _on_validity_group_toggled(self, checked: bool) -> None:
        """Gestisce attivazione/disattivazione di Scadenza Offerta sincronizzando anche l'anteprima manuale (`_on_validity_group_toggled`).

        Args:
            checked (bool): Nuovo stato della casella `Offer Validity / Scadenza Offerta`.
        """
        if getattr(self, "is_loading", False):
            return
        self.mark_dirty()
        exp_sec = self._lookup_template_section(internal_name="Scadenza Offerta")
        if exp_sec is not None and getattr(exp_sec, "id", None):
            self._sync_section_toggle_to_preview(
                sec_id=int(exp_sec.id),
                internal_name="Scadenza Offerta",
                is_checked=bool(checked),
            )
        else:
            self.update_preview()

    def get_max_validity_date(self) -> QDate:
        """Recupera e restituisce massimo validità offerta data (`get_max_validity_date`) di `GeneratorPersistenceMixin`.

        Returns:
            QDate: Istanza di `QDate` risultante dall'esecuzione.
        """
        days_before = getattr(self, "_cached_validity_days_before_checkin", None)
        if days_before is None:
            settings = CatalogHttpCache.get_system_settings()
            days_before = getattr(settings, "validity_days_before_checkin", 0) if settings else 0
            if days_before is None:
                days_before = 0
            self._cached_validity_days_before_checkin = int(days_before)
        if getattr(self.current_mode, "is_group_series", False) and hasattr(self, "group_series_panel"):
            min_cin, _ = self.group_series_panel.get_date_bounds()
            return min_cin.addDays(-days_before)
        if self.room_inputs:
            min_cin = min(r.check_in_date for r in self.room_inputs)
            return min_cin.addDays(-days_before)
        return self._fallback_cin.date().addDays(-days_before)

    def _update_validity_constraints(self) -> None:
        """Aggiorna e sincronizza validità offerta constraints (`_update_validity_constraints`) di `GeneratorPersistenceMixin`.
        """
        max_date = self.get_max_validity_date()
        prev_d = self.exp_date.blockSignals(True)
        prev_dt = self.exp_datetime.blockSignals(True)
        try:
            self.exp_date.setMaximumDate(max_date)
            if self.exp_date.date() > max_date:
                self.exp_date.setDate(max_date)
                self.exp_datetime.setDateTime(
                    QDateTime(max_date, self.exp_time.time())
                )
        finally:
            self.exp_date.blockSignals(prev_d)
            self.exp_datetime.blockSignals(prev_dt)

    def _on_exp_date_or_time_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a scadenza data oppure orario modificato (`_on_exp_date_or_time_changed`) di `GeneratorPersistenceMixin`.
        """
        self.mark_dirty()
        max_date = self.get_max_validity_date()
        if self.exp_date.date() > max_date:
            prev_b = self.exp_date.blockSignals(True)
            self.exp_date.setDate(max_date)
            self.exp_date.blockSignals(prev_b)
        new_dt = QDateTime(self.exp_date.date(), self.exp_time.time())
        prev_block = self.exp_datetime.blockSignals(True)
        self.exp_datetime.setDateTime(new_dt)
        self.exp_datetime.blockSignals(prev_block)
        if (
            (getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False))
            and self.exp_group.isChecked()
        ):
            exp_sec = self._lookup_template_section(internal_name="Scadenza Offerta")
            if exp_sec is not None and getattr(exp_sec, "id", None):
                exp_snap = (getattr(self, "loaded_sec_snapshots", None) or {}).get(int(exp_sec.id))
                if not (exp_snap and exp_snap.get("is_modified")):
                    self._sync_section_toggle_to_preview(
                        sec_id=int(exp_sec.id),
                        internal_name="Scadenza Offerta",
                        is_checked=True,
                    )
                    return
        self.update_preview()

    def set_exp_datetime(self, dt: QDateTime) -> None:
        """Imposta e aggiorna scadenza data e ora (`set_exp_datetime`) di `GeneratorPersistenceMixin`.

        Args:
            dt (QDateTime): Parametro relativo a timestamp (`dt`).
        """
        max_date = self.get_max_validity_date()
        target_date = dt.date()
        if target_date > max_date:
            target_date = max_date
        prev_d = self.exp_date.blockSignals(True)
        prev_t = self.exp_time.blockSignals(True)
        prev_dt = self.exp_datetime.blockSignals(True)
        try:
            self.exp_date.setMaximumDate(max_date)
            self.exp_date.setDate(target_date)
            self.exp_time.setTime(dt.time())
            self.exp_datetime.setDateTime(QDateTime(target_date, dt.time()))
        finally:
            self.exp_date.blockSignals(prev_d)
            self.exp_time.blockSignals(prev_t)
            self.exp_datetime.blockSignals(prev_dt)

    def on_check_in_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a verifica in modificato (`on_check_in_changed`) di `GeneratorPersistenceMixin`.
        """
        self.mark_dirty()
        if self.check_out.date() <= self.check_in.date():
            prev_out_block = self.check_out.blockSignals(True)
            try:
                self.check_out.setDate(self.check_in.date().addDays(1))
            finally:
                self.check_out.blockSignals(prev_out_block)

        self._sync_supplements_stay_and_language(update_language=False)
        self._update_validity_constraints()
        self.update_preview()

    def on_payment_method_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a pagamento metodo modificato (`on_payment_method_changed`) di `GeneratorPersistenceMixin`.
        """
        self.mark_dirty()
        self.auto_fill_payment_text()
        self.update_preview()

    def on_ending_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a chiusura documento modificato (`on_ending_changed`) di `GeneratorPersistenceMixin`.
        """
        self.mark_dirty()
        self.auto_fill_ending_text()
        self.update_preview()

    def on_lang_or_payment_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a lingua oppure pagamento modificato (`on_lang_or_payment_changed`) di `GeneratorPersistenceMixin`.
        """
        self.mark_dirty()
        self.auto_fill_payment_text()
        current_ending_id = self.ending_combo.currentData()
        self.populate_ending_combo(preserve_ending_id=current_ending_id)
        self.auto_fill_ending_text()
        for m_inp in self.meeting_inputs:
            m_inp.populate_layouts(preserve_custom=False)
        self._sync_supplements_stay_and_language(update_language=True)
        self.update_preview()

    def update_validity_default(self) -> None:
        """Aggiorna e sincronizza validità offerta predefinito (`update_validity_default`) di `GeneratorPersistenceMixin`.
        """
        mode = self.current_mode
        sec = next(
            (s for s in CatalogHttpCache.get_items("template_sections") if s.internal_name == "Scadenza Offerta"),
            None,
        )

        if sec:
            target_default = mode.is_section_default_enabled(sec)
            prev_b = self.exp_group.blockSignals(True)
            try:
                self.exp_group.setChecked(target_default)
            finally:
                self.exp_group.blockSignals(prev_b)

    def update_section_defaults(self, preserve_custom: bool = False) -> None:
        """Aggiorna e sincronizza sezione documento valori predefiniti (`update_section_defaults`) di `GeneratorPersistenceMixin`.

        Args:
            preserve_custom (bool): Parametro relativo a conservazione personalizzato (`preserve_custom`).
        """
        mode = self.current_mode
        counterpart_kind = (
            DocumentKind.QUOTATION
            if mode.is_confirmation
            else DocumentKind.CONFIRMATION
        )
        counterpart_mode = WorkflowModeFactory.from_selection(
            counterpart_kind,
            is_group=mode.is_group,
            is_group_series=getattr(mode, "is_group_series", False),
        )
        sec_ids = [sc.sec_id for sc in self.sec_items if getattr(sc, "sec_id", None) is not None]
        if not sec_ids:
            self.update_validity_default()
            return

        sec_id_set = set(sec_ids)
        sec_by_id = {
            s.id: s
            for s in CatalogHttpCache.get_items("template_sections")
            if s.id in sec_id_set
        }

        for sec_comp in self.sec_items:
            cb = sec_comp.checkbox
            prev_block = cb.blockSignals(True)
            try:
                sec = sec_by_id.get(sec_comp.sec_id)
                if sec:
                    target_default = mode.is_section_default_enabled(sec)
                    other_default = counterpart_mode.is_section_default_enabled(sec)
                    if preserve_custom and target_default == other_default:
                        continue
                    cb.setChecked(target_default)
            finally:
                cb.blockSignals(prev_block)
        self.update_validity_default()

    def update_section_defaults_for_doc_type(self, is_confirmation: bool) -> None:
        """Aggiorna e sincronizza sezione documento valori predefiniti per documento tipo (`update_section_defaults_for_doc_type`) di `GeneratorPersistenceMixin`.

        Args:
            is_confirmation (bool): Flag booleano di controllo per verifica conferma (`is_confirmation`).
        """
        self.update_section_defaults(
            preserve_custom=self.loaded_document_id is not None
        )

    def _get_selected_document_rate_plan_label(self) -> str | None:
        """Restituisce il nome del piano tariffario attualmente selezionato sul documento (`_get_selected_document_rate_plan_label`).

        Returns:
            str | None: Etichetta del piano tariffario globale se selezionato, altrimenti `None`.
        """
        if not hasattr(self, "rate_plan_combo"):
            return None
        if self.rate_plan_combo.currentData() is not None:
            txt = self.rate_plan_combo.currentText().strip()
            return txt or None
        return None

    def _sync_room_inherited_rate_plan_labels(self) -> None:
        """Aggiorna su tutte le righe camera il testo dell'opzione '-- Come da Documento --' (`_sync_room_inherited_rate_plan_labels`).
        """
        doc_rp_label = self._get_selected_document_rate_plan_label()
        for r_inp in getattr(self, "room_inputs", ()):
            if hasattr(r_inp, "set_inherited_rate_plan_label"):
                r_inp.set_inherited_rate_plan_label(doc_rp_label)
        series_panel = getattr(self, "group_series_panel", None)
        if series_panel is not None and hasattr(series_panel, "set_inherited_rate_plan_label"):
            series_panel.set_inherited_rate_plan_label(doc_rp_label)

    def _on_document_rate_plan_changed(self) -> None:
        """Gestisce il cambio del piano tariffario predefinito del documento (`_on_document_rate_plan_changed`).
        """
        self._sync_room_inherited_rate_plan_labels()
        self.on_user_field_changed()

    def update_rate_plan_default(self, *, force: bool = False) -> None:
        """Applica al documento il piano tariffario predefinito configurato nelle Impostazioni (`update_rate_plan_default`).

        Args:
            force (bool): Se `True`, applica il default anche se un documento è già caricato.
        """
        if self.loaded_document_id is not None and not force:
            return
        mode = self.current_mode
        settings = CatalogHttpCache.get_system_settings()
        target_rp_id = mode.get_default_rate_plan_id(settings)
        if target_rp_id:
            idx = self.rate_plan_combo.findData(target_rp_id)
            if idx >= 0:
                prev_block = self.rate_plan_combo.blockSignals(True)
                try:
                    self.rate_plan_combo.setCurrentIndex(idx)
                finally:
                    self.rate_plan_combo.blockSignals(prev_block)
        self._sync_room_inherited_rate_plan_labels()

    def update_payment_method_default(self) -> None:
        """Aggiorna e sincronizza pagamento metodo predefinito (`update_payment_method_default`) di `GeneratorPersistenceMixin`.
        """
        mode = self.current_mode
        settings = CatalogHttpCache.get_system_settings()
        target_pm_id = mode.get_default_payment_method_id(settings)
        if target_pm_id:
            idx = self.payment_combo.findData(target_pm_id)
            if idx >= 0:
                prev_block = self.payment_combo.blockSignals(True)
                try:
                    self.payment_combo.setCurrentIndex(idx)
                finally:
                    self.payment_combo.blockSignals(prev_block)
                self.auto_fill_payment_text()

    def update_ending_default(self) -> None:
        """Aggiorna e sincronizza chiusura documento predefinito (`update_ending_default`) di `GeneratorPersistenceMixin`.
        """
        self.populate_ending_combo(preserve_ending_id=None)
        self.auto_fill_ending_text()

    def on_target_type_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a destinazione / target tipo modificato (`on_target_type_changed`) di `GeneratorPersistenceMixin`.
        """
        self.mark_dirty()
        mode = self.current_mode
        self._set_web_retrieve_visible(mode.supports_web_retrieval)
        if mode.kind == DocumentKind.CONFIRMATION:
            if hasattr(self, "payment_link_check"):
                prev_pl = self.payment_link_check.blockSignals(True)
                self.payment_link_check.setChecked(False)
                self.payment_link_check.blockSignals(prev_pl)
            if hasattr(self, "payment_link_container"):
                self.payment_link_container.setVisible(False)
            if hasattr(self, "payment_link_group"):
                self.payment_link_group.setVisible(False)

        self._update_multi_option_visibility()
        self._update_series_mode_visibility()
        self._update_payment_link_visibility()
        if hasattr(self, "_update_pms_button_visibility"):
            self._update_pms_button_visibility()
        self._update_room_titles()
        for r_inp in self.room_inputs:
            r_inp.apply_workflow_mode(mode)
        if hasattr(self, "group_series_panel"):
            self.group_series_panel.apply_workflow_mode(mode)
            if getattr(mode, "is_group_series", False) and self.group_series_panel.get_group_count() == 0:
                seed_rooms = [
                    self.group_series_panel._room_component_to_draft(r)
                    for r in self.room_inputs
                    if r.room_combo.currentData() is not None
                ]
                self.group_series_panel.seed_default_group(
                    self.check_in.date(),
                    self.check_out.date(),
                    seed_rooms=seed_rooms or None,
                )
            self._sync_room_inherited_rate_plan_labels()
            self._update_validity_constraints()

        if self.loaded_document_id is None:
            self.update_rate_plan_default()
            self.update_payment_method_default()
            self.update_ending_default()
        self.update_section_defaults()
        self.update_preview()

    def _confirm_proposal_selection_on_conversion(self, mode) -> bool:
        """Esegue l'operazione di conferma proposta selezione su conversione (`_confirm_proposal_selection_on_conversion`) di `GeneratorPersistenceMixin`.

        Args:
            mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.

        Raises:
            _ConversionCancelledError: Se si verifica una condizione di errore gestita da `_ConversionCancelledError`.
        """
        if (
            mode.kind == DocumentKind.CONFIRMATION
            and getattr(mode, "is_group_series", False)
            and hasattr(self, "group_series_panel")
            and self.group_series_panel.get_group_count() > 1
        ):
            from features.quotes.ui.group_series_conversion_dialog import GroupSeriesConversionDialog

            dlg = GroupSeriesConversionDialog(
                self.group_series_panel.get_groups_summary(),
                parent=self,
            )
            if dlg.exec() != GroupSeriesConversionDialog.DialogCode.Accepted:
                prev_b = self.doc_type_combo.blockSignals(True)
                try:
                    self.doc_type_combo.setCurrentIndex(0)
                finally:
                    self.doc_type_combo.blockSignals(prev_b)
                self._update_action_state()
                raise _ConversionCancelledError()
            self.group_series_panel.keep_only_group_indices(dlg.selected_indices)
            return True

        if not (
            mode.kind == DocumentKind.CONFIRMATION
            and self.multi_option_check.isChecked()
            and len(self.room_inputs) > 1
        ):
            return False

        items = []
        for idx, r_inp in enumerate(self.room_inputs, start=1):
            rt_name = r_inp.room_combo.currentText() or f"Camera {idx}"
            bb_name = r_inp.board_combo.currentText() or ""
            bb_txt = f" ({bb_name})" if bb_name else ""
            rp_txt = (
                f" [{r_inp.rate_plan_combo.currentText().strip()}]"
                if r_inp.rate_plan_combo.currentData() is not None
                and r_inp.rate_plan_combo.currentText().strip()
                else ""
            )
            items.append(f"Proposta {idx}: {rt_name}{bb_txt}{rp_txt} - € {r_inp.calculate_line_total():,.2f}")

        chosen, ok = QInputDialog.getItem(
            self,
            self.tr("Selezione Proposta Confermata"),
            self.tr("Il preventivo contiene più proposte alternative.\nQuale proposta intende confermare il cliente?"),
            items,
            0,
            False,
        )
        if not ok or not chosen:
            prev_b = self.doc_type_combo.blockSignals(True)
            try:
                self.doc_type_combo.setCurrentIndex(0)
            finally:
                self.doc_type_combo.blockSignals(prev_b)
            self._update_action_state()
            raise _ConversionCancelledError()

        chosen_comp = self.room_inputs[items.index(chosen)]
        for r in list(self.room_inputs):
            if r != chosen_comp:
                self.remove_room_row(r)
        chosen_rp_id = chosen_comp.rate_plan_combo.currentData()
        if chosen_rp_id is not None and hasattr(self, "rate_plan_combo"):
            rp_idx = self.rate_plan_combo.findData(chosen_rp_id)
            if rp_idx >= 0:
                prev_rp = self.rate_plan_combo.blockSignals(True)
                try:
                    self.rate_plan_combo.setCurrentIndex(rp_idx)
                finally:
                    self.rate_plan_combo.blockSignals(prev_rp)
            chosen_rp_snap = getattr(chosen_comp, "loaded_rate_plan_snapshot", None)
            self.loaded_rate_plan_snapshot = (
                dict(chosen_rp_snap)
                if isinstance(chosen_rp_snap, dict) and chosen_rp_snap.get("rate_plan_id") == chosen_rp_id
                else None
            )
            if hasattr(self, "_sync_room_inherited_rate_plan_labels"):
                self._sync_room_inherited_rate_plan_labels()
        prev_m = self.multi_option_check.blockSignals(True)
        try:
            self.multi_option_check.setChecked(False)
        finally:
            self.multi_option_check.blockSignals(prev_m)
        return True

    def _sync_caparra_from_verified_payment(self, mode) -> bool:
        """Aggiorna e sincronizza caparra da verificato pagamento (`_sync_caparra_from_verified_payment`) di `GeneratorPersistenceMixin`.

        Args:
            mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if mode.kind != DocumentKind.CONFIRMATION:
            return False
        last_ver = getattr(self, "_last_payment_verification", None)
        if not last_ver:
            try:
                from services.contracts.payments import get_payment_verification

                q_hash = getattr(self, "source_quote_hash", "") or ""
                p_url = self.payment_link_url_edit.text().strip() if hasattr(self, "payment_link_url_edit") else ""
                last_ver = get_payment_verification(document_hash=q_hash, payment_url=p_url)
            except Exception:
                last_ver = None
        if last_ver and (getattr(last_ver.get("status"), "value", "") == "PAID" or str(last_ver.get("status")) == "PAID"):
            paid_amt = last_ver.get("paid_amount") or self.payment_link_amount_spin.value()
            if paid_amt and paid_amt > 0:
                prev_c = self.caparra_spin.blockSignals(True)
                self.caparra_spin.setValue(paid_amt)
                self.caparra_spin.blockSignals(prev_c)
                return True
        return False

    def _reset_manual_preview_on_type_change(self) -> None:
        """Rimuove o azzera manuale anteprima su tipo modifica (`_reset_manual_preview_on_type_change`) di `GeneratorPersistenceMixin`.
        """
        if not (getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False)):
            return
        try:
            self.build_domain_document(None, for_preview=True)
        except Exception as exc:
            logger.debug("Ignoring preview build error while resetting manual override: %s", exc)
        self.is_manual_preview_editing = False
        self.has_manual_preview_override = False
        self._web_view_dirty = False
        if hasattr(self, "right_panel") and self.right_panel is not None:
            self.right_panel.setProperty("paolosoft_editable_preview", False)
        if hasattr(self, "format_paste_btn"):
            self.format_paste_btn.setVisible(False)
        if hasattr(self, "edit_preview_btn"):
            self.edit_preview_btn.setChecked(False)
            self.edit_preview_btn.setText(self.tr("Modifica sul Posto"))
        if hasattr(self, "reset_preview_btn"):
            self.reset_preview_btn.setVisible(False)
        if hasattr(self, "preview_mode_lbl"):
            from features.quotes.ui.generator.theme import apply_status_pill_style

            self.preview_mode_lbl.setText(self.tr("Sincronizzato con modulo"))
            apply_status_pill_style(self.preview_mode_lbl, "success", compact=True)

    def on_doc_type_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a documento tipo modificato (`on_doc_type_changed`) di `GeneratorPersistenceMixin`.
        """
        was_dirty = self.is_dirty
        mode = self.current_mode
        try:
            if self._confirm_proposal_selection_on_conversion(mode):
                was_dirty = True
        except _ConversionCancelledError:
            return

        self._update_multi_option_visibility()
        self._update_series_mode_visibility()
        self._update_payment_link_visibility()
        if hasattr(self, "group_series_panel"):
            self.group_series_panel.apply_workflow_mode(mode)
        if hasattr(self, "_update_pms_button_visibility"):
            self._update_pms_button_visibility()
        self._update_room_titles()
        self._set_caparra_visible(mode.show_caparra)
        if self._sync_caparra_from_verified_payment(mode):
            was_dirty = True
        self._set_web_retrieve_visible(mode.supports_web_retrieval)
        self._reset_manual_preview_on_type_change()
        self.update_section_defaults(
            preserve_custom=self.loaded_document_id is not None or bool(getattr(self, "loaded_sec_snapshots", None))
        )
        self.auto_fill_payment_text()
        self.populate_ending_combo()
        self.auto_fill_ending_text()
        self.update_preview()

        if self.loaded_document_id is None:
            self.mark_dirty()
        elif self.loaded_document_type == mode.kind.value and not was_dirty:
            self.set_dirty(False)
        else:
            self._update_action_state()

    def auto_fill_payment_text(self) -> None:
        """Esegue l'operazione di automatico compilazione pagamento testo (`auto_fill_payment_text`) di `GeneratorPersistenceMixin`.
        """
        pm_id = self.payment_combo.currentData()
        prev_block = self.payment_text_edit.blockSignals(True)
        try:
            if not pm_id:
                self.payment_text_edit.clear()
                return

            pm = next(
                (x for x in CatalogHttpCache.get_items("payment_methods") if x.id == pm_id),
                None,
            )
            if pm:
                lang = self.lang_combo.currentText()
                text = self.current_mode.get_payment_instructions(pm, lang) or ""

                ver_info = getattr(self, "_last_payment_verification", None)
                if not ver_info:
                    try:
                        from services.contracts.payments import get_payment_verification

                        q_hash = getattr(self, "source_quote_hash", "") or ""
                        p_url = self.payment_link_url_edit.text().strip() if hasattr(self, "payment_link_url_edit") else ""
                        ver_info = get_payment_verification(document_hash=q_hash, payment_url=p_url)
                    except Exception:
                        ver_info = None

                if (
                    ver_info
                    and ver_info.get("status") is not None
                    and (getattr(ver_info.get("status"), "value", "") == "PAID" or str(ver_info.get("status")) == "PAID")
                    and getattr(self.current_mode, "is_confirmation", False)
                ):
                    ver_dt = ver_info.get("verified_at_str", "")
                    circuit = ver_info.get("card_circuit") or ""
                    circuit_phrase = f" con carta {circuit}" if circuit else ""
                    ver_tag = f"(Verificato il {ver_dt})" if ver_dt else "(Pagamento verificato)"
                    if ver_tag not in text:
                        text = (
                            f"{text} {ver_tag}".strip()
                            if text
                            else f"Il pagamento è stato completato tramite Link Sicuro{circuit_phrase} {ver_tag}"
                        )

                self.payment_text_edit.setText(text or "")
        finally:
            self.payment_text_edit.blockSignals(prev_block)

    def populate_ending_combo(self, preserve_ending_id: int | None = None) -> None:
        """Compila e popola chiusura documento menu a tendina (`populate_ending_combo`) di `GeneratorPersistenceMixin`.

        Args:
            preserve_ending_id (int | None): Identificativo univoco relativo a conservazione chiusura documento (`preserve_ending_id`).
        """
        mode = self.current_mode
        target_type = mode.kind.value
        lang = self.lang_combo.currentText()

        prev_block = self.ending_combo.blockSignals(True)
        self.ending_combo.clear()
        try:
            endings = [
                e for e in CatalogHttpCache.get_items("document_endings")
                if e.document_type == target_type
            ]
            settings = CatalogHttpCache.get_system_settings()

            for ending in endings:
                display_name = ending.get_localized("name", lang)
                self.ending_combo.addItem(display_name, ending.id)

            if preserve_ending_id is not None:
                idx = self.ending_combo.findData(preserve_ending_id)
                if idx >= 0:
                    self.ending_combo.setCurrentIndex(idx)
            else:
                target_ending_id = mode.get_default_ending_id(settings)
                if target_ending_id:
                    idx = self.ending_combo.findData(target_ending_id)
                    if idx >= 0:
                        self.ending_combo.setCurrentIndex(idx)
        finally:
            self.ending_combo.blockSignals(prev_block)

    def auto_fill_ending_text(self) -> None:
        """Esegue l'operazione di automatico compilazione chiusura documento testo (`auto_fill_ending_text`) di `GeneratorPersistenceMixin`.
        """
        ending_id = self.ending_combo.currentData()
        prev_block = self.ending_text_edit.blockSignals(True)
        try:
            if not ending_id:
                self.ending_text_edit.clear()
                return

            ending = next(
                (e for e in CatalogHttpCache.get_items("document_endings") if e.id == ending_id),
                None,
            )
            if ending:
                lang = self.lang_combo.currentText()
                text = ending.get_localized("text", lang)
                self.ending_text_edit.setPlainText(text or "")
        finally:
            self.ending_text_edit.blockSignals(prev_block)

    def load_dynamic_data(self) -> None:
        """Carica e inizializza dinamico dati (`load_dynamic_data`) di `GeneratorPersistenceMixin`."""
        ui_lang = get_ui_lang_code()
        mode = self.current_mode
        self.add_room_row()

        bundle = fetch_catalog_bundle(None, mode)
        self.rate_plan_combo.clear()
        self.rate_plan_combo.setPlaceholderText(
            self.tr("-- Seleziona Piano Tariffario --")
        )
        for rp in bundle["rate_plans"]:
            self.rate_plan_combo.addItem(rp.get_localized("name", ui_lang), rp.id)
        target_rp_id = mode.get_default_rate_plan_id(bundle["settings"])
        rp_idx = self.rate_plan_combo.findData(target_rp_id) if target_rp_id else -1
        self.rate_plan_combo.setCurrentIndex(rp_idx if rp_idx >= 0 else -1)
        self._sync_room_inherited_rate_plan_labels()

        self.payment_combo.clear()
        for pm in bundle["payment_methods"]:
            self.payment_combo.addItem(pm.get_localized("name", ui_lang), pm.id)
        target_pm_id = bundle["default_payment_method_id"]
        if target_pm_id:
            idx = self.payment_combo.findData(target_pm_id)
            if idx >= 0:
                self.payment_combo.setCurrentIndex(idx)

        self.update_supp_selector_combo()

        for sec in bundle["sections"]:
            if sec.internal_name == "Scadenza Offerta":
                continue
            target_def = mode.is_section_default_enabled(sec)
            item = SectionRowComponent(
                sec=sec,
                is_checked=target_def,
                on_change=self._on_section_row_toggled,
                on_move=self.move_section_item,
                on_reorder=self.reorder_section_items,
            )
            self.sec_layout.addWidget(item.widget)
            self.sec_items.append(item)

        self.auto_fill_payment_text()
        self.populate_ending_combo()
        self.auto_fill_ending_text()
        self._update_validity_constraints()
        self.update_validity_default()
        self._set_web_retrieve_visible(mode.supports_web_retrieval)

    def update_supp_selector_combo(self) -> None:
        """Aggiorna il selettore supplementi di catalogo mantenendoli sempre selezionabili per istanze multiple (`update_supp_selector_combo`)."""
        if not hasattr(self, "supp_selector_combo"):
            return
        self.supp_selector_combo.blockSignals(True)
        self.supp_selector_combo.clear()
        self.supp_selector_combo.addItem(self.tr("-- Seleziona supplemento da aggiungere --"), None)

        ui_lang = get_ui_lang_code()
        for supp in CatalogHttpCache.get_items("supplements"):
            if supp.id is None:
                continue
            s_name = supp.get_localized("name", ui_lang)
            price = float(getattr(supp, "default_price", 0.0) or 0.0)
            raw_logic = getattr(supp, "pricing_logic", "PER_STAY")
            logic_str = raw_logic.value if hasattr(raw_logic, "value") else str(raw_logic)
            self.supp_selector_combo.addItem(
                f"{s_name} ({price:.2f} € - {logic_str})", supp.id
            )
        self.supp_selector_combo.blockSignals(False)

        has_active = any(c.checkbox.isChecked() for c in self.supp_inputs)
        if hasattr(self, "supp_empty_lbl"):
            self.supp_empty_lbl.setVisible(not has_active)

    def _create_supplement_component(
        self,
        source: object,
        *,
        is_custom_row: bool = False,
        connect_signals: bool = True,
        insert_index: int | None = None,
    ) -> SupplementRowComponent:
        """Istanzia e inserisce una nuova riga `SupplementRowComponent` nel layout supplementi (`_create_supplement_component`).

        Args:
            source (object): DTO catalogo `Supplement` oppure dizionario specifica salvata/POS/duplicata.
            is_custom_row (bool): Flag riga custom/POS.
            connect_signals (bool): Se `True`, collega subito `on_user_field_changed`.
            insert_index (int | None): Posizione opzionale di inserimento (usata da `duplicate_supplement_component`).

        Returns:
            SupplementRowComponent: Componente creato e agganciato al layout.
        """
        settings = CatalogHttpCache.get_system_settings()
        max_supp_qty = getattr(settings, "max_supplement_quantity", None) or 20
        stay_nights, total_guests = self._get_current_stay_nights_and_guests()
        doc_lang = (self.lang_combo.currentText() if hasattr(self, "lang_combo") else "IT") or "IT"
        change_cb = getattr(self, "on_user_field_changed", None)
        comp = SupplementRowComponent(
            source,
            on_change=change_cb if connect_signals else None,
            max_quantity=max_supp_qty,
            on_remove=self.remove_supplement_component,
            on_duplicate=self.duplicate_supplement_component,
            is_custom_row=is_custom_row,
            stay_nights=stay_nights,
            total_guests=total_guests,
            doc_lang=doc_lang,
        )
        comp.checkbox.setChecked(True)
        comp.widget.show()
        if insert_index is not None and 0 <= insert_index <= len(self.supp_inputs):
            self.supp_layout.insertWidget(insert_index, comp.widget)
            self.supp_inputs.insert(insert_index, comp)
        else:
            self.supp_layout.addWidget(comp.widget)
            self.supp_inputs.append(comp)
        return comp

    def add_selected_supplement(self) -> None:
        """Aggiunge una nuova istanza del supplemento di catalogo selezionato (`add_selected_supplement`)."""
        supp_id = self.supp_selector_combo.currentData()
        if not supp_id:
            return
        supp = next(
            (s for s in CatalogHttpCache.get_items("supplements") if s.id == supp_id),
            None,
        )
        if supp is None:
            return
        self._create_supplement_component(supp, is_custom_row=False, connect_signals=True)
        prev_b = self.supp_selector_combo.blockSignals(True)
        try:
            self.supp_selector_combo.setCurrentIndex(0)
        finally:
            self.supp_selector_combo.blockSignals(prev_b)
        self.update_supp_selector_combo()
        self.mark_dirty()
        self.update_preview()

    def duplicate_supplement_component(self, source_comp: SupplementRowComponent) -> SupplementRowComponent:
        """Duplica una riga supplemento esistente inserendo il clone subito sotto l'originale (`duplicate_supplement_component`).

        Args:
            source_comp (SupplementRowComponent): Riga sorgente da duplicare.

        Returns:
            SupplementRowComponent: Nuova riga duplicata e agganciata al layout.
        """
        spec = source_comp.export_spec()
        try:
            insert_idx = self.supp_inputs.index(source_comp) + 1
        except ValueError:
            insert_idx = len(self.supp_inputs)
        clone = self._create_supplement_component(
            spec,
            is_custom_row=bool(spec.get("is_custom_row", False)),
            connect_signals=True,
            insert_index=insert_idx,
        )
        self.update_supp_selector_combo()
        self.mark_dirty()
        self.update_preview()
        return clone

    def open_pos_picker_dialog(self, *, start_generic: bool = False) -> None:
        """Apre il selettore addebiti POS / Generico e aggiunge la riga scelta al documento (`open_pos_picker_dialog`).

        Args:
            start_generic (bool): Se `True`, apre direttamente il tab `Addebito Generico`.
        """
        from features.quotes.ui.pos_picker_dialog import PmsPosPickerDialog

        dlg = PmsPosPickerDialog(start_generic=start_generic, parent=self)
        if dlg.exec() == PmsPosPickerDialog.DialogCode.Accepted:
            spec = dlg.get_selected_charge_spec()
            if spec:
                self.add_custom_supplement_row(spec, update_ui=True)

    def add_custom_supplement_row(
        self,
        spec: dict[str, Any],
        *,
        update_ui: bool = True,
    ) -> SupplementRowComponent:
        """Aggiunge dinamicamente una riga addebito POS, generica o istanza da catalogo salvata (`add_custom_supplement_row`).

        Args:
            spec (dict[str, Any]): Specifica campi (`name`, `unit_price`, `pricing_logic`, `quantity`, `duration_units`, `pms_*`).
            update_ui (bool): Se `True`, segna modificato e aggiorna l'anteprima live.

        Returns:
            SupplementRowComponent: Componente riga creato e inserito nel pannello supplementi.
        """
        is_custom = spec.get("supplement_id") is None
        comp = self._create_supplement_component(
            spec,
            is_custom_row=is_custom,
            connect_signals=update_ui,
        )
        self.update_supp_selector_combo()
        if update_ui:
            self.mark_dirty()
            self.update_preview()
        return comp

    def remove_supplement_component(self, comp: SupplementRowComponent) -> None:
        """Rimuove definitivamente una riga supplemento dal pannello (`remove_supplement_component`).

        Args:
            comp (SupplementRowComponent): Riga da rimuovere.
        """
        self.supp_layout.removeWidget(comp.widget)
        comp.widget.deleteLater()
        if comp in self.supp_inputs:
            self.supp_inputs.remove(comp)
        self.update_supp_selector_combo()
        self.mark_dirty()
        self.update_preview()

    def _refresh_section_layout_order(self) -> None:
        """Aggiorna e sincronizza sezione documento allestimento / layout ordine (`_refresh_section_layout_order`) di `GeneratorPersistenceMixin`.
        """
        for it in self.sec_items:
            self.sec_layout.removeWidget(it.widget)
        for it in self.sec_items:
            self.sec_layout.addWidget(it.widget)

    @staticmethod
    def _clear_dynamic_rows(layout: object, items: list) -> None:
        """Rimuove o azzera dinamico righe (`_clear_dynamic_rows`) di `GeneratorPersistenceMixin`.

        Args:
            layout (object): Parametro relativo a allestimento / layout (`layout`).
            items (list): Parametro relativo a elementi (`items`).
        """
        for item in list(items):
            layout.removeWidget(item.widget)
            item.widget.deleteLater()
            items.remove(item)

    def reorder_section_items(
        self, dragged_sec_id: int, target_sec_id: int, drop_above: bool
    ) -> None:
        """Esegue l'operazione di reorder sezione documento elementi (`reorder_section_items`) di `GeneratorPersistenceMixin`.

        Args:
            dragged_sec_id (int): Identificativo univoco relativo a dragged secondi / sezione (`dragged_sec_id`).
            target_sec_id (int): Identificativo univoco relativo a destinazione / target secondi / sezione (`target_sec_id`).
            drop_above (bool): Parametro relativo a drop above (`drop_above`).
        """
        if dragged_sec_id == target_sec_id:
            return

        src_idx = next(
            (i for i, item in enumerate(self.sec_items) if item.sec_id == dragged_sec_id),
            None,
        )
        if src_idx is None:
            return

        dragged_item = self.sec_items.pop(src_idx)
        target_idx = next(
            (i for i, item in enumerate(self.sec_items) if item.sec_id == target_sec_id),
            None,
        )
        if target_idx is None:
            self.sec_items.append(dragged_item)
        else:
            insert_idx = target_idx if drop_above else target_idx + 1
            self.sec_items.insert(insert_idx, dragged_item)

        self._refresh_section_layout_order()
        self.mark_dirty()
        self._sync_section_order_to_preview()

    def move_section_item(
        self, item: SectionRowComponent, direction: int
    ) -> None:
        """Esegue l'operazione di spostamento sezione documento elemento (`move_section_item`) di `GeneratorPersistenceMixin`.

        Args:
            item (SectionRowComponent): Elemento singolo della collezione in elaborazione.
            direction (int): Parametro relativo a direction (`direction`).
        """
        idx = self.sec_items.index(item)
        target_idx = idx + direction
        if 0 <= target_idx < len(self.sec_items):
            self.sec_items[idx], self.sec_items[target_idx] = (
                self.sec_items[target_idx],
                self.sec_items[idx],
            )
            self._refresh_section_layout_order()
            self.mark_dirty()
            self._sync_section_order_to_preview()

    def save_default_section_order(self) -> None:
        """Salva sul Server l'ordine predefinito delle sezioni catalogo (`save_default_section_order`)."""
        ordered_ids = [int(item.sec_id) for item in self.sec_items if getattr(item, "sec_id", None) is not None]
        try:
            get_shared_api_client().core.reorder_catalog_items("template_sections", ordered_ids)
            CatalogHttpCache.invalidate()
            QMessageBox.information(
                self,
                self.tr("Success"),
                self.tr("Default section order saved successfully."),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("Could not save section order: {error}").format(error=str(e)),
            )

    def _reload_rate_plans_and_payments(self, session, catalog_snapshot, mode, ui_lang: str) -> None:
        """Aggiorna e sincronizza tariffa piani tariffari e pagamenti (`_reload_rate_plans_and_payments`) di `GeneratorPersistenceMixin`.

        Args:
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            catalog_snapshot: Parametro relativo a catalogo snapshot (`catalog_snapshot`).
            mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
            ui_lang (str): Parametro relativo a interfaccia utente (UI) lingua (`ui_lang`).
        """
        prev_rp = self.rate_plan_combo.currentData()
        settings = CatalogHttpCache.get_system_settings()
        self.rate_plan_combo.clear()
        self.rate_plan_combo.setPlaceholderText(self.tr("-- Seleziona Piano Tariffario --"))
        for rp_id, rp_label in catalog_snapshot.rate_plans:
            self.rate_plan_combo.addItem(rp_label, rp_id)
        rp_idx = self.rate_plan_combo.findData(prev_rp) if prev_rp is not None else -1
        if rp_idx < 0 and prev_rp is None and self.loaded_document_id is None:
            default_rp_id = mode.get_default_rate_plan_id(settings)
            if default_rp_id:
                rp_idx = self.rate_plan_combo.findData(default_rp_id)
        self.rate_plan_combo.setCurrentIndex(rp_idx if rp_idx >= 0 else -1)
        self._sync_room_inherited_rate_plan_labels()

        prev_pm = self.payment_combo.currentData()
        self.payment_combo.clear()
        payment_methods = CatalogHttpCache.get_items("payment_methods")
        for pm in payment_methods:
            self.payment_combo.addItem(pm.get_localized("name", ui_lang), pm.id)
        default_pm_id = mode.get_default_payment_method_id(settings)
        target_pm_idx = self.payment_combo.findData(prev_pm) if prev_pm is not None else -1
        if target_pm_idx < 0 and default_pm_id:
            target_pm_idx = self.payment_combo.findData(default_pm_id)
        if target_pm_idx >= 0:
            self.payment_combo.setCurrentIndex(target_pm_idx)

    def _reload_supplements_list(self, session, settings) -> None:
        """Aggiorna il selettore supplementi e ricrea le righe attive preservando istanze multiple e personalizzazioni (`_reload_supplements_list`).

        Args:
            session: Sessione SQLAlchemy attiva (ignorata sul Thin Client).
            settings: Impostazioni di sistema correnti.
        """
        _ = (session, settings)
        active_specs = [
            supp_comp.export_spec()
            for supp_comp in self.supp_inputs
            if supp_comp.checkbox.isChecked()
        ]
        self._clear_dynamic_rows(self.supp_layout, self.supp_inputs)
        for spec in active_specs:
            self._create_supplement_component(
                spec,
                is_custom_row=bool(spec.get("supplement_id") is None),
                connect_signals=False,
            )
        self.update_supp_selector_combo()

    def _reload_template_sections_list(self, session, mode) -> None:
        """Aggiorna e sincronizza modello (template) sezioni documento elenco (`_reload_template_sections_list`) di `GeneratorPersistenceMixin`.

        Args:
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
        """
        order_map = {it.sec_id: idx for idx, it in enumerate(self.sec_items)}
        checked_secs = {it.sec_id: it.checkbox.isChecked() for it in self.sec_items}
        modified_secs = {it.sec_id: getattr(it, "is_modified", False) for it in self.sec_items}
        for it in self.sec_items:
            self.sec_layout.removeWidget(it.widget)
            it.widget.deleteLater()
        self.sec_items.clear()

        all_db_secs = sorted(
            CatalogHttpCache.get_items("template_sections"),
            key=lambda s: (int(s.sort_order or 0), int(s.id or 0)),
        )
        if order_map:
            all_db_secs.sort(key=lambda s: (order_map.get(s.id, 999), s.sort_order, s.id))

        for sec in all_db_secs:
            if sec.internal_name == "Scadenza Offerta":
                continue
            target_def = mode.is_section_default_enabled(sec)
            checked = (
                checked_secs[sec.id]
                if (sec.id in checked_secs and self.loaded_document_id is not None)
                else target_def
            )
            item = SectionRowComponent(
                sec=sec,
                is_checked=checked,
                on_change=None,
                on_move=self.move_section_item,
                on_reorder=self.reorder_section_items,
            )
            if sec.id in modified_secs and self.loaded_document_id is not None:
                item.set_modified(bool(modified_secs[sec.id]))
            self.sec_layout.addWidget(item.widget)
            self.sec_items.append(item)

    def reload_settings_data(self) -> None:
        """Aggiorna e sincronizza impostazioni dati (`reload_settings_data`) di `GeneratorPersistenceMixin`.
        """
        self._cached_validity_days_before_checkin = None
        was_loading = getattr(self, "is_loading", False)
        self.is_loading = True
        self.disconnect_signals()
        try:
            prev_lang = self.lang_combo.currentText()
            self._populate_language_combo(preserve_code=prev_lang)
            mode = self.current_mode
            ui_lang = get_ui_lang_code()
            catalog_snapshot = CatalogSnapshot.load_remote(ui_lang, force_refresh=True)
            settings = CatalogHttpCache.get_system_settings()
            self._reload_rate_plans_and_payments(None, catalog_snapshot, mode, ui_lang)
            for r_inp in self.room_inputs:
                r_inp.refresh_catalog(None, settings, catalog_snapshot=catalog_snapshot)
            if hasattr(self, "group_series_panel"):
                self.group_series_panel.refresh_catalog(catalog_snapshot=catalog_snapshot)
            for m_inp in self.meeting_inputs:
                m_inp.refresh_catalog(None, preserve_custom=True, catalog_snapshot=catalog_snapshot)
            self._reload_supplements_list(None, settings)
            self._reload_template_sections_list(None, mode)
            prev_ending_id = self.ending_combo.currentData()

            self.populate_ending_combo(preserve_ending_id=prev_ending_id)
            self.auto_fill_ending_text()
            self._update_validity_constraints()
            if self.loaded_document_id is None:
                self.update_validity_default()
        finally:
            self.reconnect_signals()
            self.is_loading = was_loading
        self.update_preview()

    def _acquire_document_lock_for_load(self, doc_id: int) -> None:
        """Acquisisce il lock remoto del documento via API HTTP rilasciando l'eventuale precedente (`_acquire_document_lock_for_load`).

        Args:
            doc_id (int): Identificativo univoco del documento da aprire.
        """
        from api_sdk.client_config import ensure_remote_session_identity

        sid, machine, user_name = ensure_remote_session_identity()
        sdk = get_shared_api_client()
        if getattr(self, "loaded_document_id", None) and self.loaded_document_id != doc_id:
            try:
                sdk.core.release_document_lock(
                    int(self.loaded_document_id),
                    session_id=sid,
                    machine_name=machine,
                    user_name=user_name,
                )
            except Exception as exc:
                logger.debug("Unable to release previous HTTP doc lock (%s): %s", self.loaded_document_id, exc)
        try:
            res = sdk.core.acquire_document_lock(
                int(doc_id),
                session_id=sid,
                machine_name=machine,
                user_name=user_name,
            )
            if not res.get("acquired", True):
                locked_by = res.get("locked_by") or self.tr("un altro utente")
                QMessageBox.warning(
                    self,
                    self.tr("Documento in Uso"),
                    self.tr(
                        "Attenzione: il documento #{doc_id} è attualmente aperto in modifica da:\n"
                        "<b>{user}</b>\n\n"
                        "È possibile consultarlo, ma eventuali modifiche contemporanee potrebbero sovrascriversi a vicenda."
                    ).format(doc_id=doc_id, user=locked_by),
                )
        except Exception as exc:
            logger.debug("Unable to acquire HTTP document lock for doc %s: %s", doc_id, exc)

    def _restore_loaded_preview_and_payment_link(self, doc, is_conf: bool) -> None:
        """Esegue l'operazione di ripristino caricato anteprima e pagamento link (`_restore_loaded_preview_and_payment_link`) di `GeneratorPersistenceMixin`.

        Args:
            doc (DocumentModel): Istanza del documento o del modello ORM associato.
            is_conf (bool): Flag booleano di controllo per verifica conf (`is_conf`).
        """
        saved_custom_html = (getattr(doc, "custom_preview_html", None) or "").strip()
        self.is_manual_preview_editing = False
        self._web_view_dirty = False
        self.has_manual_preview_override = bool(saved_custom_html)
        if hasattr(self, "edit_preview_btn"):
            self.edit_preview_btn.setChecked(False)
            self.edit_preview_btn.setText(self.tr("Modifica sul Posto"))
        if hasattr(self, "right_panel") and self.right_panel is not None:
            self.right_panel.setProperty("paolosoft_editable_preview", False)
        if hasattr(self, "format_bold_btn"):
            self.format_bold_btn.setVisible(False)
            self.format_italic_btn.setVisible(False)
            self.format_underline_btn.setVisible(False)
            self.format_list_btn.setVisible(False)
        if hasattr(self, "format_paste_btn"):
            self.format_paste_btn.setVisible(False)
        if hasattr(self, "reset_preview_btn"):
            self.reset_preview_btn.setVisible(bool(saved_custom_html))
        if hasattr(self, "preview_mode_lbl"):
            from features.quotes.ui.generator.theme import apply_status_pill_style

            if saved_custom_html:
                self.preview_mode_lbl.setText(self.tr("Modifiche Manuali Conservate"))
                apply_status_pill_style(self.preview_mode_lbl, "info", compact=True)
            else:
                self.preview_mode_lbl.setText(self.tr("Sincronizzato con modulo"))
                apply_status_pill_style(self.preview_mode_lbl, "success", compact=True)
        if saved_custom_html:
            self._current_preview_html = saved_custom_html
            if hasattr(self, "right_panel"):
                self.right_panel.setHtml(saved_custom_html)
                self.right_panel._last_auto_html = saved_custom_html

        self._set_caparra_visible(self.current_mode.show_caparra)
        self.caparra_spin.setValue(doc.caparra_amount or 0.0)
        self._last_payment_verification = None
        if hasattr(self, "payment_link_worker_status_lbl"):
            self.payment_link_worker_status_lbl.clear()
        if hasattr(self, "payment_link_check"):
            if is_conf:
                self.payment_link_check.setChecked(False)
                self.payment_link_url_edit.clear()
                self.payment_link_amount_spin.setValue(0.0)
                self.payment_link_ref_edit.clear()
                if hasattr(self, "payment_link_container"):
                    self.payment_link_container.setVisible(False)
                if hasattr(self, "payment_link_group"):
                    self.payment_link_group.setVisible(False)
            else:
                has_pl = bool(getattr(doc, "payment_link_url", None) and doc.payment_link_url.strip())
                self.payment_link_check.setChecked(has_pl)
                self.payment_link_url_edit.setText(getattr(doc, "payment_link_url", "") or "")
                self.payment_link_amount_spin.setValue(getattr(doc, "payment_link_amount", 0.0) or 0.0)
                self.payment_link_ref_edit.setText(getattr(doc, "payment_link_reference", "") or "")
                if hasattr(self, "payment_link_container"):
                    self.payment_link_container.setVisible(has_pl)
                if has_pl:
                    try:
                        from services.contracts.payments import get_payment_verification

                        ver_rec = get_payment_verification(
                            document_hash=doc.document_hash_id,
                            payment_url=doc.payment_link_url,
                        )
                        if ver_rec and (ver_rec.get("status") == "PAID" or getattr(ver_rec.get("status"), "value", "") == "PAID"):
                            self._last_payment_verification = ver_rec
                            dt = ver_rec.get("verified_at_str", "")
                            circ = ver_rec.get("card_circuit") or ""
                            circ_lbl = f" ({circ})" if circ else ""
                            self.payment_link_worker_status_lbl.setText(
                                self.tr("Pagamento APPROVATO{circ} (Verificato il {dt})").format(circ=circ_lbl, dt=dt)
                            )
                    except Exception as exc:
                        logger.debug("Unable to fetch stored payment verification on load: %s", exc)
        self._update_payment_link_visibility()

    def _populate_loaded_items_and_terms(self, session, doc, req, *, raw_doc_dict=None) -> None:
        """Compila e popola caricato elementi e terms (`_populate_loaded_items_and_terms`) di `GeneratorPersistenceMixin`.

        Args:
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            doc: Istanza del documento ORM oppure shim compatibile caricato dal Server.
            req: Richiesta associata al documento (ORM o shim).
            raw_doc_dict: Payload JSON grezzo opzionale dal Server per l'estrazione snapshot.
        """
        is_series_doc = bool(getattr(doc, "is_group_series", False))
        catalog_snapshot = (
            CatalogSnapshot.load_remote(get_ui_lang_code())
            if (doc.rooms or doc.meetings or is_series_doc)
            else None
        )

        self._clear_dynamic_rows(self.rooms_container_layout, self.room_inputs)
        if is_series_doc and hasattr(self, "group_series_panel"):
            self.group_series_panel.load_from_groups(
                getattr(doc, "group_series", None) or [],
                doc.language,
                catalog_snapshot=catalog_snapshot,
            )
        else:
            if hasattr(self, "group_series_panel"):
                self.group_series_panel.clear_series(
                    self._fallback_cin.date(),
                    self._fallback_cout.date(),
                )
            for dr in doc.rooms:
                self.add_room_row(session=session, catalog_snapshot=catalog_snapshot)
                self.room_inputs[-1].load_from_model(
                    dr=dr,
                    doc_lang=doc.language,
                    req=req,
                    session=session,
                    default_cin=self._fallback_cin.date(),
                    default_cout=self._fallback_cout.date(),
                    catalog_snapshot=catalog_snapshot,
                )

        self._clear_dynamic_rows(self.meetings_container_layout, self.meeting_inputs)
        for dm in doc.meetings:
            self.add_meeting_row(catalog_snapshot=catalog_snapshot)
            self.meeting_inputs[-1].load_from_model(
                dm=dm,
                doc_lang=doc.language,
                catalog_snapshot=catalog_snapshot,
            )

        snapshots = extract_loaded_document_snapshots(session, raw_doc_dict if raw_doc_dict is not None else doc)
        self.loaded_supp_snapshots = snapshots.supp_snapshots

        self._clear_dynamic_rows(self.supp_layout, self.supp_inputs)
        loaded_supp_list = getattr(snapshots, "loaded_supplements", None) or []
        for spec in loaded_supp_list:
            self._create_supplement_component(
                spec,
                is_custom_row=bool(spec.get("supplement_id") is None),
                connect_signals=False,
            )

        self._sync_supplements_stay_and_language(update_language=False)
        self.update_supp_selector_combo()

        self.loaded_sec_snapshots = snapshots.sec_snapshots
        self.loaded_custom_sections = snapshots.custom_sections
        if snapshots.sec_order_map:
            order_map = snapshots.sec_order_map
            self.sec_items.sort(key=lambda it: (order_map.get(it.sec_id, 999), it.sec_id))
            self._refresh_section_layout_order()
        doc_sec_ids = snapshots.doc_sec_ids
        catalog_secs_by_id: dict[int, object] = {}
        if getattr(self, "has_manual_preview_override", False) and doc_sec_ids:
            catalog_secs_by_id = self._load_all_catalog_sections_by_id()
        for sec_comp in self.sec_items:
            is_present = sec_comp.sec_id in doc_sec_ids
            sec_comp.checkbox.setChecked(is_present)
            snap = snapshots.sec_snapshots.get(sec_comp.sec_id) if is_present else None
            is_mod = bool(snap.get("is_modified", False)) if snap else False
            if is_present and snap and not is_mod and catalog_secs_by_id:
                tpl_sec = catalog_secs_by_id.get(sec_comp.sec_id)
                if tpl_sec is not None:
                    from features.quotes.ui.generator.html_override_parser import compute_section_is_modified

                    is_mod = compute_section_is_modified(
                        template_section=tpl_sec,
                        language=doc.language,
                        title=snap.get("title") or "",
                        content=snap.get("content") or "",
                        internal_name=snap.get("internal_name") or sec_comp.internal_name,
                    )
                    if is_mod:
                        snap["is_modified"] = True
            sec_comp.set_modified(is_mod)

        self.loaded_rate_plan_snapshot = snapshots.rate_plan_snapshot
        rp_idx = self.rate_plan_combo.findData(doc.rate_plan_id) if doc.rate_plan_id else -1
        if rp_idx < 0 and snapshots.rate_plan_snapshot and snapshots.rate_plan_snapshot.get("name"):
            rp_idx = self.rate_plan_combo.findText(str(snapshots.rate_plan_snapshot["name"]))
        self.rate_plan_combo.setCurrentIndex(rp_idx if rp_idx >= 0 else -1)
        self._sync_room_inherited_rate_plan_labels()
        if doc.payment_method_id:
            pm_idx = self.payment_combo.findData(doc.payment_method_id)
            if pm_idx >= 0:
                self.payment_combo.setCurrentIndex(pm_idx)
        if doc.snapshot_payment_instructions is not None:
            self.payment_text_edit.setText(doc.snapshot_payment_instructions)

        self.populate_ending_combo(preserve_ending_id=doc.ending_id)
        if doc.snapshot_ending_text:
            self.ending_text_edit.setPlainText(doc.snapshot_ending_text)
        else:
            self.auto_fill_ending_text()

        disc_val = doc.discount_type.value if hasattr(doc.discount_type, "value") else str(doc.discount_type or "NONE")
        disc_idx = self.disc_type.findText(disc_val)
        if disc_idx >= 0:
            self.disc_type.setCurrentIndex(disc_idx)
        self.disc_amount.setValue(doc.discount_amount or 0.0)
        self.disc_reason.setText(doc.discount_reason or "")

        if snapshots.has_validity_section:
            self.exp_group.setChecked(True)
            if doc.validity_date and doc.validity_time:
                self.set_exp_datetime(
                    QDateTime(
                        QDate(doc.validity_date.year, doc.validity_date.month, doc.validity_date.day),
                        QTime(doc.validity_time.hour, doc.validity_time.minute),
                    )
                )
        else:
            self.exp_group.setChecked(False)

    def load_document(self, doc_id: int) -> None:
        """Carica e inizializza documento (`load_document`) di `GeneratorPersistenceMixin`.

        Args:
            doc_id (int): Identificativo univoco relativo a documento (`doc_id`).
        """
        if (
            getattr(self, "is_dirty", False)
            and getattr(self, "loaded_document_id", None) != doc_id
            and getattr(self, "_confirm_discard_unsaved", True)
        ):
            res = QMessageBox.question(
                self,
                self.tr("Modifiche non salvate"),
                self.tr(
                    "Ci sono modifiche non salvate nel documento corrente.\n"
                    "Vuoi continuare e perdere le modifiche non salvate?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if res != QMessageBox.StandardButton.Yes:
                return

        self._acquire_document_lock_for_load(doc_id)
        self.is_loading = True
        session = None
        raw_doc_dict = None
        try:
            CatalogHttpCache.load_all(force_refresh=True)
            raw_doc_dict = get_shared_api_client().core.get_quote(int(doc_id))
            if not raw_doc_dict:
                self.is_loading = False
                return
            self._loaded_quote_meta = dict(raw_doc_dict)
            doc, req = build_loaded_model_shim_from_api_dict(raw_doc_dict)
        except Exception as exc:
            self.is_loading = False
            QMessageBox.warning(
                self,
                self.tr("Errore Caricamento Documento"),
                self.tr("Impossibile caricare il documento #{doc_id}:\n{error}").format(
                    doc_id=doc_id, error=str(exc)
                ),
            )
            return

        self.loaded_document_id = doc_id
        self.loaded_document_hash = doc.document_hash_id
        self.loaded_document_type = doc.document_type
        self.loaded_language = doc.language
        guest = req.guest
        self.source_quote_hash = doc.document_hash_id if doc.document_type == "Q" else doc.source_quote_hash
        self._active_scraping_room = None
        if hasattr(self, "set_linked_incoming_email"):
            self.set_linked_incoming_email(None, auto_fill_guest=False)

        self.disconnect_signals()
        try:
            self.first_name.setText(guest.first_name)
            self.last_name.setText(guest.last_name)
            self.phone_edit.setText(getattr(guest, "phone", "") or "")
            self.email_edit.setText(getattr(guest, "email", "") or "")
            self._fallback_cin.setDate(QDate(req.check_in_date.year, req.check_in_date.month, req.check_in_date.day))
            self._fallback_cout.setDate(QDate(req.check_out_date.year, req.check_out_date.month, req.check_out_date.day))
            self._update_validity_constraints()
            self.guest_notes_edit.setPlainText(doc.guest_notes or "")

            loaded_pms_meta = (
                dict(raw_doc_dict.get("pms_metadata") or {})
                if isinstance(raw_doc_dict, dict) and isinstance(raw_doc_dict.get("pms_metadata"), dict)
                else {}
            )
            self.loaded_pms_metadata = loaded_pms_meta
            if hasattr(self, "billing_card"):
                self.billing_card.load_pms_metadata(loaded_pms_meta)

            loaded_ct_policy = (
                dict(raw_doc_dict.get("city_tax_policy") or {})
                if isinstance(raw_doc_dict, dict) and isinstance(raw_doc_dict.get("city_tax_policy"), dict)
                else None
            )
            self.loaded_city_tax_policy = loaded_ct_policy
            self.last_backend_totals = None
            if hasattr(self, "include_city_tax_check"):
                self.include_city_tax_check.setChecked(
                    bool(getattr(doc, "include_city_tax_in_total", False))
                )

            is_conf = doc.document_type == "C"
            self.doc_type_combo.setCurrentIndex(1 if is_conf else 0)
            target_idx = 2 if getattr(doc, "is_group_series", False) else (1 if doc.is_group else 0)
            self.target_type_combo.setCurrentIndex(target_idx)
            self.multi_option_check.setChecked(bool(getattr(doc, "is_multi_option", False)))
            self._update_multi_option_visibility()
            self._update_series_mode_visibility()
            if hasattr(self, "group_series_panel"):
                self.group_series_panel.apply_workflow_mode(self.current_mode)
            self._restore_loaded_preview_and_payment_link(doc, is_conf)

            lang_idx = self.lang_combo.findText(doc.language)
            if lang_idx < 0 and doc.language:
                self.lang_combo.addItem(doc.language, doc.language)
                lang_idx = self.lang_combo.findText(doc.language)
            if lang_idx >= 0:
                self.lang_combo.setCurrentIndex(lang_idx)

            self._populate_loaded_items_and_terms(session, doc, req, raw_doc_dict=raw_doc_dict)
            self._update_validity_constraints()
        finally:
            self.reconnect_signals()
            self.is_loading = False
            self.set_dirty(False)
            self.update_preview()
            self.set_dirty(False)
            if session is not None:
                session.close()

    def _reset_loaded_state_flags(self) -> None:
        """Rimuove o azzera caricato stato flag (`_reset_loaded_state_flags`) di `GeneratorPersistenceMixin`.
        """
        if getattr(self, "loaded_document_id", None):
            from api_sdk.client_config import ensure_remote_session_identity

            sid, machine, user_name = ensure_remote_session_identity()
            try:
                get_shared_api_client().core.release_document_lock(
                    int(self.loaded_document_id),
                    session_id=sid,
                    machine_name=machine,
                    user_name=user_name,
                )
            except Exception as exc:
                logger.debug(
                    "Unable to release HTTP document lock on form reset (%s): %s",
                    self.loaded_document_id,
                    exc,
                )
        self.loaded_document_id = None
        self.loaded_document_hash = None
        self.loaded_document_type = None
        self._loaded_quote_meta = None
        self.source_quote_hash = None
        self.loaded_language = None
        self._last_payment_verification = None
        self.is_manual_preview_editing = False
        self.has_manual_preview_override = False
        if hasattr(self, "edit_preview_btn"):
            self.edit_preview_btn.setChecked(False)
        if hasattr(self, "reset_preview_btn"):
            self.reset_preview_btn.setVisible(False)
        if hasattr(self, "right_panel") and self.right_panel is not None:
            self.right_panel.setProperty("paolosoft_editable_preview", False)
        if hasattr(self, "format_bold_btn"):
            self.format_bold_btn.setVisible(False)
            self.format_italic_btn.setVisible(False)
            self.format_underline_btn.setVisible(False)
            self.format_list_btn.setVisible(False)
        if hasattr(self, "format_paste_btn"):
            self.format_paste_btn.setVisible(False)
        for sec_comp in getattr(self, "sec_items", ()):
            if hasattr(sec_comp, "set_modified"):
                sec_comp.set_modified(False)
        if hasattr(self, "preview_mode_lbl"):
            from features.quotes.ui.generator.theme import apply_status_pill_style

            self.preview_mode_lbl.setText(self.tr("Sincronizzato con modulo"))
            apply_status_pill_style(self.preview_mode_lbl, "success", compact=True)
        self.loaded_supp_snapshots = {}
        self.loaded_sec_snapshots = {}
        self.loaded_custom_sections = []
        self.loaded_rate_plan_snapshot = None
        self.loaded_pms_metadata = {}
        self.loaded_city_tax_policy = None
        self.last_backend_totals = None
        self._web_view_dirty = False
        self._active_scraping_room = None
        if hasattr(self, "set_linked_incoming_email"):
            self.set_linked_incoming_email(None, auto_fill_guest=False)

    def _apply_clear_defaults_from_db(self, mode) -> None:
        """Applica i valori predefiniti dai cataloghi HTTP al reset del modulo (`_apply_clear_defaults_from_db`).

        Args:
            mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
        """
        db_secs = sorted(
            CatalogHttpCache.get_items("template_sections"),
            key=lambda s: (int(s.sort_order or 0), int(s.id or 0)),
        )
        settings = CatalogHttpCache.get_system_settings()

        sec_by_id = {s.id: s for s in db_secs}
        sec_order_map = {s.id: idx for idx, s in enumerate(db_secs)}
        self.sec_items.sort(key=lambda it: sec_order_map.get(it.sec_id, 999))
        self._refresh_section_layout_order()

        for sec_comp in self.sec_items:
            sec = sec_by_id.get(sec_comp.sec_id)
            sec_comp.checkbox.setChecked(mode.is_section_default_enabled(sec) if sec else False)

        self.rate_plan_combo.setPlaceholderText(self.tr("-- Seleziona Piano Tariffario --"))
        target_rp_id = mode.get_default_rate_plan_id(settings)
        rp_idx = self.rate_plan_combo.findData(target_rp_id) if target_rp_id else -1
        self.rate_plan_combo.setCurrentIndex(rp_idx if rp_idx >= 0 else -1)
        self._sync_room_inherited_rate_plan_labels()

        target_pm_id = mode.get_default_payment_method_id(settings)
        pm_idx = self.payment_combo.findData(target_pm_id) if target_pm_id else -1
        if pm_idx >= 0:
            self.payment_combo.setCurrentIndex(pm_idx)
        elif self.payment_combo.count() > 0:
            self.payment_combo.setCurrentIndex(0)

        self.multi_option_check.setChecked(bool(getattr(settings, "default_quote_multi_option", False)))

    def clear_form(self, force: bool = False) -> None:
        """Rimuove o azzera modulo UI (`clear_form`) di `GeneratorPersistenceMixin`.

        Args:
            force (bool): Parametro relativo a forzatura (`force`).
        """
        if (
            self.is_dirty
            and not force
            and getattr(self, "_confirm_discard_unsaved", True)
        ):
            reply = QMessageBox.question(
                self,
                self.tr("Unsaved Changes"),
                self.tr("Ci sono modifiche non salvate. Vuoi scartarle e reimpostare il documento?"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self._reset_loaded_state_flags()
        self.disconnect_signals()
        self.is_loading = True
        try:
            self.first_name.clear()
            self.last_name.clear()
            self.phone_edit.clear()
            self.email_edit.clear()
            self._fallback_cin.setDate(QDate.currentDate())
            self._fallback_cout.setDate(QDate.currentDate().addDays(1))
            self.guest_notes_edit.clear()
            if hasattr(self, "billing_card"):
                self.billing_card.clear_fields(emit_change=False)

            self.doc_type_combo.setCurrentIndex(0)
            self.target_type_combo.setCurrentIndex(0)
            mode = self.current_mode
            self._set_caparra_visible(mode.show_caparra)
            self.caparra_spin.setValue(0.0)
            if hasattr(self, "payment_link_check"):
                self.payment_link_check.setChecked(False)
                self._last_payment_verification = None
                self.payment_link_url_edit.clear()
                self.payment_link_amount_spin.setValue(0.0)
                self.payment_link_ref_edit.clear()
                self.payment_link_worker_status_lbl.clear()
                if hasattr(self, "payment_link_container"):
                    self.payment_link_container.setVisible(False)
            self.lang_combo.setCurrentIndex(0)

            self._clear_dynamic_rows(self.rooms_container_layout, self.room_inputs)
            self.add_room_row()
            if hasattr(self, "group_series_panel"):
                self.group_series_panel.clear_series(
                    self._fallback_cin.date(),
                    self._fallback_cout.date(),
                )
            self._clear_dynamic_rows(self.meetings_container_layout, self.meeting_inputs)
            self._clear_dynamic_rows(self.supp_layout, self.supp_inputs)
            self.update_supp_selector_combo()

            self._apply_clear_defaults_from_db(mode)
            self.auto_fill_payment_text()
            self.populate_ending_combo()
            self.auto_fill_ending_text()

            self.disc_type.setCurrentIndex(0)
            self.disc_amount.setValue(0.0)
            self.disc_reason.clear()
            if hasattr(self, "include_city_tax_check"):
                self.include_city_tax_check.setChecked(False)
            self._update_multi_option_visibility()
            self._update_series_mode_visibility()
            self._update_payment_link_visibility()
            self._update_room_titles()
            self.update_validity_default()
            self.set_exp_datetime(QDateTime(QDate.currentDate(), QTime(23, 59)))
        finally:
            self.reconnect_signals()
            self.is_loading = False
            self.set_dirty(False)
            self.update_preview()
            self.set_dirty(False)

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `GeneratorPersistenceMixin`.
        """
        for sig in (
            self.doc_type_combo.currentIndexChanged,
            self.target_type_combo.currentIndexChanged,
            self.lang_combo.currentIndexChanged,
            self.multi_option_check.toggled,
            self.first_name.textChanged,
            self.last_name.textChanged,
            self.phone_edit.textChanged,
            self.email_edit.textChanged,
            self._fallback_cin.dateChanged,
            self._fallback_cout.dateChanged,
            self.guest_notes_edit.textChanged,
            self.rate_plan_combo.currentIndexChanged,
            self.payment_combo.currentIndexChanged,
            self.payment_text_edit.textChanged,
            self.caparra_spin.valueChanged,
            self.disc_type.currentIndexChanged,
            self.disc_amount.valueChanged,
            self.disc_reason.textChanged,
            *(
                (self.include_city_tax_check.toggled,)
                if hasattr(self, "include_city_tax_check")
                else ()
            ),
            self.exp_group.toggled,
            self.exp_date.dateChanged,
            self.exp_time.timeChanged,
            self.exp_datetime.dateTimeChanged,
            self.ending_combo.currentIndexChanged,
            self.ending_text_edit.textChanged,
            self.payment_link_check.toggled,
            self.payment_link_target_combo.currentIndexChanged,
            self.payment_link_amount_spin.valueChanged,
            self.payment_link_ref_edit.textChanged,
            self.payment_link_url_edit.textChanged,
        ):
            try:
                sig.disconnect()
            except TypeError:
                pass

        for supp_comp in self.supp_inputs:
            supp_comp.disconnect_signals()

        for sec_comp in self.sec_items:
            sec_comp.disconnect_signals()

        for r_inp in self.room_inputs:
            r_inp.disconnect_signals()

        for m_inp in self.meeting_inputs:
            m_inp.disconnect_signals()
        if hasattr(self, "group_series_panel"):
            self.group_series_panel.disconnect_signals()
        if hasattr(self, "billing_card"):
            self.billing_card.disconnect_signals()

    def reconnect_signals(self) -> None:
        """Esegue l'operazione di riconnessione segnali Qt (`reconnect_signals`) di `GeneratorPersistenceMixin`.
        """
        self.connect_signals()
        for supp_comp in self.supp_inputs:
            supp_comp.connect_signals(self.on_user_field_changed)
        for sec_comp in self.sec_items:
            sec_comp.connect_signals(self._on_section_row_toggled)
        for r_inp in self.room_inputs:
            r_inp.connect_signals(self._on_room_changed)
        for m_inp in self.meeting_inputs:
            m_inp.connect_signals(self.on_user_field_changed)
        if hasattr(self, "group_series_panel"):
            self.group_series_panel.connect_signals(self._on_series_changed)
