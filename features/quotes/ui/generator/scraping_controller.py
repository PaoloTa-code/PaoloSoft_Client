"""Modulo `features/quotes/ui/generator/scraping_controller.py` dedicato a scraping disponibilità web controller (del modulo Preventivi e Conferme)."""
from PyQt6.QtWidgets import QMessageBox, QDialog

from api_sdk.remote_catalogs import CatalogHttpCache
from core.ui_ports import create_background_task
from features.quotes.availability import CatalogMatcher
from features.quotes.domain.enums import RateType
from features.quotes.domain.scraping import (
    AvailabilityQuery,
    ScrapedAvailabilityResult,
    ScrapedRoomOffer,
)
from features.quotes.domain.value_objects import StayPeriod, PartyComposition, Language
from features.quotes.ui.components import RoomRowComponent
from features.quotes.ui.web_availability_dialog import WebAvailabilityDialog
from core.service_ports import get_pms_service_client
from services.contracts.pms import RawBookingSearchQuery, ScrapingParty


def _build_remote_catalog_matcher() -> CatalogMatcher:
    """Costruisce un `CatalogMatcher` pure-Python dai cataloghi HTTP del Server (`_build_remote_catalog_matcher`).

    Returns:
        CatalogMatcher: Istanza pronta per risolvere corrispondenze camere, piani e trattamenti.
    """
    CatalogHttpCache.load_all()
    return CatalogMatcher(
        room_types=CatalogHttpCache.get_items("room_types"),
        rate_plans=CatalogHttpCache.get_items("rate_plans"),
        board_bases=CatalogHttpCache.get_items("board_bases"),
    )


def _execute_scrape_query(query: AvailabilityQuery) -> ScrapedAvailabilityResult:
    """Esegue la ricerca disponibilità web sul Server e associa i cataloghi remoti (`_execute_scrape_query`).

    Args:
        query (AvailabilityQuery): Criteri di ricerca soggiorno e occupazione.

    Returns:
        ScrapedAvailabilityResult: Offerte web normalizzate e mappate sui cataloghi.
    """
    raw_q = RawBookingSearchQuery(
        check_in=query.stay.check_in,
        check_out=query.stay.check_out,
        occupancy=tuple(
            ScrapingParty(adults=p.adults, children=p.children, infants=p.infants)
            for p in query.occupancy
        ),
        language_code=query.language.code if hasattr(query.language, "code") else str(query.language or "IT"),
        property_url=(getattr(query, "property_url", "") or "").strip(),
    )
    raw_res = get_pms_service_client().scrape_availability(raw_q)
    matcher = _build_remote_catalog_matcher()
    matched_offers: list[ScrapedRoomOffer] = []
    for o in raw_res.offers:
        meta = dict(o.metadata or {})
        if o.raw_availability_label and "raw_availability_label" not in meta:
            meta["raw_availability_label"] = o.raw_availability_label
        if o.image_url and "image_url" not in meta:
            meta["image_url"] = o.image_url
        matched_offers.append(
            ScrapedRoomOffer(
                raw_room_name=o.raw_room_name,
                raw_rate_plan_name=o.raw_rate_plan_name,
                raw_board_name=o.raw_board_name,
                price=o.price,
                rate_type=RateType(str(o.rate_mode or "PER_STAY")),
                nights=o.nights,
                matched_room_type_id=matcher.match_room_type_id(o.raw_room_name),
                matched_rate_plan_id=matcher.match_rate_plan_id(o.raw_rate_plan_name, o.cancellation_summary or ""),
                matched_board_basis_id=matcher.match_board_basis_id(o.raw_board_name),
                currency=o.currency,
                cancellation_summary=o.cancellation_summary or "",
                metadata=meta,
                daily_prices=tuple(getattr(o, "daily_prices", ()) or ()),
            )
        )
    return ScrapedAvailabilityResult(
        query=query,
        offers=tuple(matched_offers),
        source_provider=raw_res.source_provider,
        raw_response_info=raw_res.raw_response_info,
        error_message=raw_res.error_message,
    )


def create_scraping_worker(query: AvailabilityQuery, parent=None):
    """Costruisce e restituisce scraping disponibilità web thread worker (`create_scraping_worker`) (del modulo Preventivi e Conferme).

    Args:
        query (AvailabilityQuery): Oggetto query contenente i criteri di ricerca, importo o stato pagamento.
        parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    return create_background_task(_execute_scrape_query, query, parent=parent)


ScrapingWorker = create_scraping_worker


class GeneratorScrapingMixin:
    """Mixin funzionale `GeneratorScrapingMixin` per la gestione di generatore scraping disponibilità web mixin (del modulo Preventivi e Conferme).
    """

    def _set_web_retrieve_visible(self, visible: bool) -> None:
        """Imposta e aggiorna web recupero visibile (`_set_web_retrieve_visible`) di `GeneratorScrapingMixin`.

        Args:
            visible (bool): Parametro relativo a visibile (`visible`).
        """
        for r_inp in self.room_inputs:
            r_inp.fetch_web_btn.setVisible(visible)

    def fetch_web_rates_for_room(self, room_row: RoomRowComponent) -> None:
        """Recupera e restituisce web tariffe per camera (`fetch_web_rates_for_room`) di `GeneratorScrapingMixin`.

        Args:
            room_row (RoomRowComponent): Parametro relativo a camera riga (`room_row`).
        """
        existing_worker = getattr(self, "_scraping_worker", None)
        if existing_worker is not None and existing_worker.isRunning():
            return

        cin = room_row.check_in_date.toPyDate()
        cout = room_row.check_out_date.toPyDate()
        if cout <= cin:
            QMessageBox.warning(
                self,
                self.tr("Date non valide"),
                self.tr("La data di check-out deve essere successiva alla data di check-in."),
            )
            return

        stay = StayPeriod(cin, cout)
        occupancy_list = [
            PartyComposition(
                adults=room_row.adults,
                children=room_row.children,
                infants=room_row.infants,
            )
        ]

        lang_code = self.lang_combo.currentText() or "IT"
        query = AvailabilityQuery(
            stay=stay,
            occupancy=tuple(occupancy_list),
            language=Language(lang_code),
        )

        self._active_scraping_room = room_row
        room_row.fetch_web_btn.setEnabled(False)
        room_row.fetch_web_btn.setText(self.tr("Ricerca in corso..."))

        self._scraping_worker = create_scraping_worker(query, parent=self)
        self._scraping_worker.result_ready.connect(self._on_web_rates_finished)
        self._scraping_worker.error.connect(self._on_web_rates_error)
        self._scraping_worker.finished.connect(self._scraping_worker.deleteLater)
        self._scraping_worker.start()

    def fetch_web_rates(self) -> None:
        """Recupera e restituisce web tariffe (`fetch_web_rates`) di `GeneratorScrapingMixin`."""
        if self.room_inputs:
            self.fetch_web_rates_for_room(self.room_inputs[0])

    def _on_web_rates_finished(self, result: ScrapedAvailabilityResult) -> None:
        """Gestisce l'evento o il callback relativo a web tariffe completato (`_on_web_rates_finished`) di `GeneratorScrapingMixin`.

        Args:
            result (ScrapedAvailabilityResult): Parametro relativo a risultato (`result`).
        """
        self._scraping_worker = None
        if getattr(self, "_active_scraping_room", None) and self._active_scraping_room in self.room_inputs:
            self._active_scraping_room.fetch_web_btn.setEnabled(True)
            self._active_scraping_room.fetch_web_btn.setText(self.tr("Recupera dal Web"))

        if not result.has_availability:
            if getattr(result, "error_message", None):
                QMessageBox.warning(
                    self,
                    self.tr("Errore Recupero Tariffe"),
                    self.tr("Impossibile completare il recupero dal booking engine:\n{error}").format(
                        error=result.error_message
                    ),
                )
                return
            base_msg = self.tr(
                "Il booking engine non ha restituito alloggi o tariffe disponibili "
                "per le date e l'occupazione selezionate."
            )
            diag_info = (getattr(result, "raw_response_info", "") or "").strip()
            if diag_info and not diag_info.lower().startswith("extracted 0 offers"):
                base_msg = f"{base_msg}\n\n{diag_info}"
            QMessageBox.information(
                self,
                self.tr("Nessuna Tariffa Trovata"),
                base_msg,
            )
            return

        dialog = WebAvailabilityDialog(result, self, initial_room_type_name=None)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.selected_offer:
            self._apply_scraped_offer(dialog.selected_offer)

    def _on_web_rates_error(self, err_msg: str) -> None:
        """Gestisce l'evento o il callback relativo a web tariffe errore (`_on_web_rates_error`) di `GeneratorScrapingMixin`.

        Args:
            err_msg (str): Parametro relativo a errore messaggio (`err_msg`).
        """
        self._scraping_worker = None
        if getattr(self, "_active_scraping_room", None) and self._active_scraping_room in self.room_inputs:
            self._active_scraping_room.fetch_web_btn.setEnabled(True)
            self._active_scraping_room.fetch_web_btn.setText(self.tr("Recupera dal Web"))
        QMessageBox.warning(
            self,
            self.tr("Errore Recupero Tariffe"),
            self.tr("Impossibile completare il recupero dal booking engine:\n{error}").format(error=err_msg),
        )

    def _apply_scraped_offer(self, offer: ScrapedRoomOffer) -> None:
        """Esegue la procedura di estratto via web offerta (`_apply_scraped_offer`) di `GeneratorScrapingMixin`.

        Args:
            offer (ScrapedRoomOffer): Parametro relativo a offerta (`offer`).
        """
        target_row = getattr(self, "_active_scraping_room", None)
        if target_row is None or target_row not in self.room_inputs:
            if not self.room_inputs:
                self.add_room_row()
            target_row = self.room_inputs[0]

        # 1. Apply Room Type (with on-the-fly matcher fallback if needed)
        target_rt_id = offer.matched_room_type_id
        if target_rt_id is None and offer.raw_room_name:
            target_rt_id = _build_remote_catalog_matcher().match_room_type_id(offer.raw_room_name)

        if target_rt_id is not None:
            idx = target_row.room_combo.findData(target_rt_id)
            if idx >= 0:
                target_row.loaded_room_snapshot = None
                target_row.room_combo.setCurrentIndex(idx)

        # 2. Apply Board Basis (with on-the-fly matcher fallback if needed)
        target_bb_id = offer.matched_board_basis_id
        if target_bb_id is None and offer.raw_board_name:
            target_bb_id = _build_remote_catalog_matcher().match_board_basis_id(offer.raw_board_name)

        if target_bb_id is not None:
            idx = target_row.board_combo.findData(target_bb_id)
            if idx >= 0:
                target_row.loaded_board_snapshot = None
                target_row.board_combo.setCurrentIndex(idx)

        # 3. Apply Price (preserving variable per-night breakdown when returned by Booking Engine)
        if getattr(offer, "has_variable_daily_prices", False):
            target_row.set_daily_prices(offer.daily_prices, auto_expand=True)
        else:
            if getattr(target_row, "has_daily_prices_enabled", False):
                target_row.clear_daily_prices(emit_change=False)
            if target_row.rate_type_combo.currentData() == "PER_NIGHT":
                target_row.price_spin.setValue(offer.per_night_price)
            else:
                target_row.price_spin.setValue(offer.total_stay_price)

        # 4. Apply Rate Plan (with on-the-fly matcher fallback if needed)
        target_rp_id = offer.matched_rate_plan_id
        if target_rp_id is None and (offer.raw_rate_plan_name or offer.cancellation_summary):
            target_rp_id = _build_remote_catalog_matcher().match_rate_plan_id(
                offer.raw_rate_plan_name,
                offer.cancellation_summary,
            )

        # Reset snapshot so preview loads live conditions from DB for the newly selected rate plan
        self.loaded_rate_plan_snapshot = None
        if target_rp_id is not None:
            # Apply to this specific room row
            row_rp_idx = target_row.rate_plan_combo.findData(target_rp_id)
            if row_rp_idx >= 0:
                target_row.rate_plan_combo.setCurrentIndex(row_rp_idx)

            # Aggiorna il piano del documento se non impostato oppure su camera singola (non multi-opzione)
            is_single_room = len(self.room_inputs) == 1 and not (
                hasattr(self, "multi_option_check") and self.multi_option_check.isChecked()
            )
            idx = self.rate_plan_combo.findData(target_rp_id)
            if idx >= 0 and (self.rate_plan_combo.currentIndex() < 0 or is_single_room):
                prev_rp = self.rate_plan_combo.blockSignals(True)
                try:
                    self.rate_plan_combo.setCurrentIndex(idx)
                finally:
                    self.rate_plan_combo.blockSignals(prev_rp)
                if hasattr(self, "_sync_room_inherited_rate_plan_labels"):
                    self._sync_room_inherited_rate_plan_labels()

        self.set_dirty(True)
        self._active_scraping_room = None
        self.update_preview()
