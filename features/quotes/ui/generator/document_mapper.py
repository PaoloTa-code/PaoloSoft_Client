"""Modulo `features/quotes/ui/generator/document_mapper.py` dedicato a documento mapper (del modulo Preventivi e Conferme)."""
import datetime

from api_sdk.client import get_shared_api_client
from api_sdk.remote_catalogs import CatalogHttpCache
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DocumentKind, DiscountType
from features.quotes.domain.value_objects import (
    CityTaxPolicy,
    DEFAULT_CITY_TAX_EXEMPT_UNDER_AGE,
    DEFAULT_CITY_TAX_MAX_NIGHTS,
    DEFAULT_CITY_TAX_RATE,
    GuestName,
    StayPeriod,
    PartyComposition,
    Language,
    Discount,
    OfferValidity,
    RatePlanSnapshot,
    PaymentTermsSnapshot,
    EndingSnapshot,
)
from features.quotes.domain.line_items import SectionLineItem
from features.quotes.rendering.context_builder import DocumentContextBuilder
from features.quotes.ui.generator.html_override_parser import (
    apply_html_overrides_to_document,
    extract_html_text,
)


class GeneratorDocumentMapperMixin:
    """Mixin funzionale `GeneratorDocumentMapperMixin` per la gestione di generatore documento mapper mixin (del modulo Preventivi e Conferme).
    """

    def _update_multi_option_visibility(self) -> None:
        """Aggiorna e sincronizza multiplo opzione visibility (`_update_multi_option_visibility`) di `GeneratorDocumentMapperMixin`.
        """
        is_ind_quote = (
            not self.current_mode.is_group
            and self.current_mode.kind == DocumentKind.QUOTATION
        )
        self.multi_option_check.setVisible(is_ind_quote)

    def _update_room_titles(self) -> None:
        """Aggiorna e sincronizza camera titoli (`_update_room_titles`) di `GeneratorDocumentMapperMixin`."""
        is_multi = (
            self.multi_option_check.isChecked()
            and not self.current_mode.is_group
            and self.current_mode.kind == DocumentKind.QUOTATION
        )
        for idx, r_inp in enumerate(self.room_inputs, start=1):
            if is_multi:
                r_inp.set_title(f"Proposta {idx}")
            else:
                r_inp.set_title(f"Camera {idx}" if len(self.room_inputs) > 1 else "Camera")

    def _on_multi_option_toggled(self, checked: bool) -> None:
        """Gestisce l'evento o il callback relativo a multiplo opzione toggled (`_on_multi_option_toggled`) di `GeneratorDocumentMapperMixin`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        self.mark_dirty()
        self._update_room_titles()
        self.update_preview()

    def _resolve_active_city_tax_policy(self) -> CityTaxPolicy:
        """Restituisce la policy Tassa di Soggiorno attiva (snapshot salvato oppure regolamento di sistema) (`_resolve_active_city_tax_policy`).

        Returns:
            CityTaxPolicy: Regole correnti di calcolo dell'imposta di soggiorno.
        """
        loaded_policy = getattr(self, "loaded_city_tax_policy", None)
        if self.loaded_document_id is not None and isinstance(loaded_policy, dict) and loaded_policy:
            return CityTaxPolicy.from_dict(loaded_policy)

        settings = CatalogHttpCache.get_system_settings()
        if settings is None:
            return CityTaxPolicy()

        raw_rate = getattr(settings, "city_tax_rate_per_person_night", None)
        raw_max_n = getattr(settings, "city_tax_max_nights", None)
        raw_age = getattr(settings, "city_tax_exempt_under_age", None)
        return CityTaxPolicy(
            rate_per_person_night=(
                max(0.0, float(raw_rate)) if raw_rate is not None else DEFAULT_CITY_TAX_RATE
            ),
            max_nights=(
                max(0, int(raw_max_n)) if raw_max_n is not None else DEFAULT_CITY_TAX_MAX_NIGHTS
            ),
            exempt_under_age=(
                max(0, int(raw_age)) if raw_age is not None else DEFAULT_CITY_TAX_EXEMPT_UNDER_AGE
            ),
            apply_to_children=bool(getattr(settings, "city_tax_apply_to_children", False)),
            apply_to_infants=bool(getattr(settings, "city_tax_apply_to_infants", False)),
        )

    def build_domain_document(self, session, for_preview: bool = True) -> Document:
        """Costruisce e restituisce dominio documento (`build_domain_document`) di `GeneratorDocumentMapperMixin`.

        Args:
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            for_preview (bool): Parametro relativo a per anteprima (`for_preview`).

        Returns:
            Document: Istanza di `Document` risultante dall'esecuzione.
        """
        mode = self.current_mode
        kind = mode.kind
        is_group = mode.is_group
        is_group_series = bool(getattr(mode, "is_group_series", False))
        lang = Language(self.lang_combo.currentText() or "IT")

        raw_first = self.first_name.text().strip()
        raw_last = self.last_name.text().strip()
        phone = self.phone_edit.text().strip()
        email = self.email_edit.text().strip()

        if for_preview:
            display_first = raw_first or "[Nome]"
            display_last = raw_last or "[Cognome]"
        else:
            display_first = raw_first or "Nome"
            display_last = raw_last or "Cognome"

        guest = GuestName(display_first, display_last, phone=phone, email=email)

        group_series_items = []
        if is_group_series and hasattr(self, "group_series_panel"):
            group_series_items = self.group_series_panel.to_domain_groups(session, lang)
            if group_series_items:
                cins = [g.effective_stay.check_in for g in group_series_items]
                couts = [g.effective_stay.check_out for g in group_series_items]
                check_in = min(cins)
                check_out = max(couts)
            else:
                q_cin, q_cout = self.group_series_panel.get_date_bounds()
                check_in = q_cin.toPyDate()
                check_out = q_cout.toPyDate()
        elif self.room_inputs:
            cins = [r.check_in_date.toPyDate() for r in self.room_inputs]
            couts = [r.check_out_date.toPyDate() for r in self.room_inputs]
            check_in = min(cins)
            check_out = max(couts)
        elif self.meeting_inputs:
            m_starts = [m.date_edit.date().toPyDate() for m in self.meeting_inputs]
            m_ends = [
                (m.end_date_edit.date().toPyDate() if hasattr(m, "end_date_edit") else m.date_edit.date().toPyDate())
                for m in self.meeting_inputs
            ]
            check_in = min(m_starts)
            check_out = max(m_ends)
        else:
            check_in = self.check_in.date().toPyDate()
            check_out = self.check_out.date().toPyDate()
        if check_out < check_in:
            check_out = check_in if (not self.room_inputs and self.meeting_inputs) else (check_in + datetime.timedelta(days=1))
        stay = StayPeriod(check_in, check_out)

        is_multi_option = (
            self.multi_option_check.isChecked()
            and not is_group
            and not is_group_series
            and kind == DocumentKind.QUOTATION
        )
        if is_group_series:
            if group_series_items:
                total_adults = sum(g.total_adults for g in group_series_items)
                total_children = sum(g.total_children for g in group_series_items)
                total_infants = sum(g.total_infants for g in group_series_items)
            else:
                total_adults, total_children, total_infants = 2, 0, 0
        elif is_multi_option and self.room_inputs:
            total_adults = max(r.adults for r in self.room_inputs)
            total_children = max(r.children for r in self.room_inputs)
            total_infants = max(r.infants for r in self.room_inputs)
        else:
            total_adults = sum(r.adults * r.quantity for r in self.room_inputs)
            total_children = sum(r.children * r.quantity for r in self.room_inputs)
            total_infants = sum(r.infants * r.quantity for r in self.room_inputs)
        if not is_group_series and not self.room_inputs:
            total_adults = 2
            total_children = 0
            total_infants = 0
        party = PartyComposition(total_adults, total_children, total_infants)

        discount_type = DiscountType[self.disc_type.currentText()]
        discount = Discount(
            kind=discount_type,
            amount=self.disc_amount.value(),
            reason=self.disc_reason.text(),
        )

        prog_num = 0
        ref_id = ""
        existing_status_id = None
        source_quote = (
            self.source_quote_hash if kind == DocumentKind.CONFIRMATION else None
        )
        if self.loaded_document_id is not None:
            existing_meta = getattr(self, "_loaded_quote_meta", None) or {}
            if int(existing_meta.get("id") or 0) != int(self.loaded_document_id):
                try:
                    existing_meta = get_shared_api_client().core.get_quote(int(self.loaded_document_id)) or {}
                except Exception:
                    existing_meta = {}
            if existing_meta:
                ex_kind = str(existing_meta.get("kind") or "").strip().upper()
                if ex_kind == kind.value:
                    prog_num = int(existing_meta.get("progressive_number") or 1)
                    ref_id = str(existing_meta.get("hash_id") or "")
                    source_quote = existing_meta.get("source_quote_hash")
                    existing_status_id = existing_meta.get("status_id")
                elif ex_kind == "Q" and kind == DocumentKind.CONFIRMATION:
                    source_quote = existing_meta.get("hash_id")

        rp_id = self.rate_plan_combo.currentData()
        rp_name = ""
        rp_conditions = ""
        rate_plans_remote = CatalogHttpCache.get_items("rate_plans")
        if rp_id:
            rp = next((r for r in rate_plans_remote if r.id == rp_id), None)
            if rp:
                rp_snap = self.loaded_rate_plan_snapshot
                if (
                    rp_snap
                    and rp_snap.get("rate_plan_id") == rp.id
                    and rp_snap.get("lang") == lang.code
                    and rp_snap.get("name")
                ):
                    rp_name = rp_snap["name"]
                    rp_conditions = rp_snap.get("conditions") or ""
                else:
                    rp_name = rp.get_localized("name", lang)
                    rp_conditions = rp.get_localized("conditions_text", lang)
        elif is_group_series and hasattr(self, "group_series_panel"):
            first_series_rp_id = self.group_series_panel.get_first_explicit_rate_plan_id()
            if first_series_rp_id:
                first_rp = next((r for r in rate_plans_remote if r.id == first_series_rp_id), None)
                if first_rp:
                    rp_id = first_rp.id
                    rp_name = first_rp.get_localized("name", lang)
                    rp_conditions = first_rp.get_localized("conditions_text", lang)
        elif self.room_inputs:
            first_room_rp_id = next(
                (r.rate_plan_combo.currentData() for r in self.room_inputs if r.rate_plan_combo.currentData()),
                None
            )
            if first_room_rp_id:
                first_rp = next((r for r in rate_plans_remote if r.id == first_room_rp_id), None)
                if first_rp:
                    rp_id = first_rp.id
                    rp_name = first_rp.get_localized("name", lang)
                    rp_conditions = first_rp.get_localized("conditions_text", lang)

        pm_id = self.payment_combo.currentData()
        validity = (
            OfferValidity(
                expiration_date=self.exp_datetime.date().toPyDate(),
                expiration_time=self.exp_datetime.time().toPyTime(),
            )
            if self.exp_group.isChecked()
            else None
        )

        doc = Document(
            id=self.loaded_document_id,
            kind=kind,
            is_group=is_group,
            is_group_series=is_group_series,
            group_series=group_series_items if is_group_series else [],
            is_multi_option=is_multi_option,
            hash_id=ref_id,
            source_quote_hash=source_quote,
            progressive_number=prog_num,
            status_id=existing_status_id,
            language=lang,
            guest_name=guest,
            stay_period=stay,
            party_composition=party,
            discount=discount,
            rate_plan=RatePlanSnapshot(
                rate_plan_id=rp_id,
                name=rp_name,
                conditions=rp_conditions,
            ),
            payment_terms=PaymentTermsSnapshot(
                payment_method_id=pm_id,
                instructions=self.payment_text_edit.toPlainText(),
            ),
            ending=EndingSnapshot(
                ending_id=self.ending_combo.currentData(),
                text=self.ending_text_edit.toPlainText().strip(),
            ),
            validity=validity,
            caparra_amount=(
                self.caparra_spin.value() if mode.show_caparra else 0.0
            ),
            payment_link_url=(
                self.payment_link_url_edit.text().strip()
                if kind == DocumentKind.QUOTATION
                and hasattr(self, "payment_link_check")
                and self.payment_link_check.isChecked()
                else None
            ),
            payment_link_amount=(
                self.payment_link_amount_spin.value()
                if kind == DocumentKind.QUOTATION
                and hasattr(self, "payment_link_check")
                and self.payment_link_check.isChecked()
                else None
            ),
            payment_link_reference=(
                self.payment_link_ref_edit.text().strip()
                if kind == DocumentKind.QUOTATION
                and hasattr(self, "payment_link_check")
                and self.payment_link_check.isChecked()
                else None
            ),
            guest_notes=self.guest_notes_edit.toPlainText().strip(),
            include_city_tax_in_total=bool(
                hasattr(self, "include_city_tax_check") and self.include_city_tax_check.isChecked()
            ),
            city_tax_policy=self._resolve_active_city_tax_policy(),
            pms_metadata=(
                self.billing_card.export_pms_metadata(getattr(self, "loaded_pms_metadata", None))
                if hasattr(self, "billing_card")
                else None
            ),
        )

        if not is_group_series:
            for r_inp in self.room_inputs:
                room_item = r_inp.to_domain(session, lang)
                if room_item is not None:
                    doc.rooms.append(room_item)

        for m_inp in self.meeting_inputs:
            doc.meetings.append(m_inp.to_domain(session, lang))

        for supp_comp in self.supp_inputs:
            supp_item = supp_comp.to_domain(
                session, lang, loaded_snapshots=self.loaded_supp_snapshots
            )
            if supp_item is not None:
                doc.supplements.append(supp_item)

        order = 0
        for sec_comp in self.sec_items:
            sec_item = sec_comp.to_domain(
                session,
                lang,
                display_order=order,
                loaded_snapshots=self.loaded_sec_snapshots,
            )
            if sec_item is not None:
                doc.sections.append(sec_item)
                order += 1

        if self.exp_group.isChecked() and validity:
            exp_sec = next(
                (
                    s
                    for s in CatalogHttpCache.get_items("template_sections")
                    if s.internal_name == "Scadenza Offerta"
                ),
                None,
            )
            if exp_sec:
                sec_snap = (getattr(self, "loaded_sec_snapshots", None) or {}).get(exp_sec.id)
                if sec_snap and sec_snap.get("lang") == lang.code and sec_snap.get("title"):
                    title = sec_snap["title"]
                    content = sec_snap.get("content") or ""
                    exp_is_modified = bool(sec_snap.get("is_modified", False))
                else:
                    title = exp_sec.get_localized("title", lang)
                    content = exp_sec.get_localized("content_text", lang)
                    exp_is_modified = False
                if content:
                    content = DocumentContextBuilder.apply_validity_placeholders(
                        content,
                        validity.expiration_date,
                        validity.expiration_time,
                    )
                doc.sections.append(
                    SectionLineItem(
                        section_id=exp_sec.id,
                        display_order=order,
                        snapshot_title=title,
                        snapshot_content=content,
                        internal_name="Scadenza Offerta",
                        is_modified=exp_is_modified,
                    )
                )
                order += 1

        for csec in getattr(self, "loaded_custom_sections", None) or []:
            c_title = (csec.get("title") or "").strip()
            c_content = (csec.get("content") or "").strip()
            if c_title or c_content:
                doc.sections.append(
                    SectionLineItem(
                        section_id=0,
                        display_order=order,
                        snapshot_title=c_title,
                        snapshot_content=c_content,
                        internal_name=csec.get("internal_name") or "Custom",
                        is_modified=True,
                    )
                )
                order += 1

        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
            self.apply_manual_preview_overrides_to_document(doc, session=session)

        return doc

    @staticmethod
    def _extract_html_text(el) -> str:
        """Analizza ed estrae HTML testo (`_extract_html_text`) di `GeneratorDocumentMapperMixin`.

        Args:
            el: Parametro relativo a el (`el`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return extract_html_text(el)

    def apply_manual_preview_overrides_to_document(
        self, doc: Document, session=None
    ) -> None:
        """Esegue la procedura di manuale anteprima sovrascritture a documento (`apply_manual_preview_overrides_to_document`) di `GeneratorDocumentMapperMixin`.

        Args:
            doc (Document): Istanza del documento o del modello ORM associato.
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        """
        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "_web_view_dirty", False):
            if hasattr(self, "sync_live_preview_html"):
                self.sync_live_preview_html()

        raw_html = getattr(self, "_current_preview_html", "") or ""
        if not raw_html.strip():
            return

        sec_snapshots, custom_sections = apply_html_overrides_to_document(
            raw_html,
            doc,
            session=session,
            loaded_rate_plan_snapshot=getattr(self, "loaded_rate_plan_snapshot", None),
            loaded_sec_snapshots=getattr(self, "loaded_sec_snapshots", None),
        )
        self.loaded_sec_snapshots = sec_snapshots
        self.loaded_custom_sections = custom_sections
