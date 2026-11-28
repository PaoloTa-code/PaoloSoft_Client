"""Modulo `features/quotes/ui/generator/pms_controller.py` dedicato a PMS TeamSystem controller (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from PyQt6.QtWidgets import QMessageBox

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.ui_ports import open_settings_section
from features.quotes.domain.pms import build_pms_reservation_request_from_domain
from features.quotes.remote_mapper import api_payload_to_document
from features.quotes.ui.pms_insert_dialog import PmsInsertDialog
from core.service_ports import get_pms_service_client


def _parse_optional_iso_dt(raw: Any) -> Optional[datetime]:
    """Converte una stringa ISO timestamp in `datetime` se valorizzata (`_parse_optional_iso_dt`).

    Args:
        raw (Any): Timestamp testuale ISO o oggetto `datetime`.

    Returns:
        Optional[datetime]: Istanza `datetime` oppure `None`.
    """
    if isinstance(raw, datetime):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


class GeneratorPmsMixin:
    """Mixin funzionale `GeneratorPmsMixin` per la gestione di generatore PMS TeamSystem mixin (del modulo Preventivi e Conferme).

    Attributes:
        insert_current_document_into_pms: Parametro relativo a inserimento corrente documento in PMS TeamSystem (`insert_current_document_into_pms`).
    """

    def _apply_generator_status_indicator_style(self, status_text: str) -> None:
        """Esegue la procedura di generatore stato indicator stile grafico (`_apply_generator_status_indicator_style`) di `GeneratorPmsMixin`.

        Args:
            status_text (str): Stringa o testo per stato testo (`status_text`).
        """
        if not hasattr(self, "pms_reservation_status_combo"):
            return
        palette = {
            "Confermata": ("#dcfce7", "#166534", "#16a34a"),
            "Opzionata": ("#fef9c3", "#854d0e", "#eab308"),
            "Cancellata": ("#fee2e2", "#991b1b", "#dc2626"),
            "No Show": ("#f1f5f9", "#334155", "#64748b"),
        }
        bg, fg, border = palette.get(status_text, ("#f8fafc", "#334155", "#cbd5e1"))
        self.pms_reservation_status_combo.setStyleSheet(
            f"QComboBox {{ background-color: {bg}; color: {fg}; border: 1px solid {border}; "
            f"border-radius: 4px; padding: 3px 10px; font-weight: bold; font-size: 12px; }}"
        )

    def _on_generator_pms_status_indicator_changed(self, status_text: str) -> None:
        """Gestisce l'evento o il callback relativo a generatore PMS TeamSystem stato indicator modificato (`_on_generator_pms_status_indicator_changed`) di `GeneratorPmsMixin`.

        Args:
            status_text (str): Stringa o testo per stato testo (`status_text`).
        """
        self._apply_generator_status_indicator_style(status_text)
        if getattr(self, "is_loading", False) or self.loaded_document_id is None:
            return
        if is_http_thin_client():
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                doc_hash = (getattr(self, "loaded_document_hash", None) or "").strip()
                if not doc_hash:
                    meta = sdk.core.get_quote(int(self.loaded_document_id)) or {}
                    doc_hash = str(meta.get("hash_id") or "").strip()
                if doc_hash:
                    sdk.core.update_option_status(doc_hash, pms_status=status_text)
                    self._cached_pms_opt_key = None
                    self._cached_pms_opt_rec = None
                if status_text == "Cancellata" and getattr(self, "loaded_document_type", None) == "Q":
                    cancel_st = next(
                        (
                            st
                            for st in CatalogHttpCache.get_items("doc_statuses")
                            if "cancellat" in (st.get_localized("name", "IT") or "").lower()
                        ),
                        None,
                    )
                    if cancel_st and cancel_st.id:
                        sdk.core.patch_quote_status(int(self.loaded_document_id), status_id=int(cancel_st.id))
                    self._loaded_quote_meta = None
                    self._notify_dashboard_refresh()
            except Exception:
                pass
            finally:
                sdk.close()
            return

        from core.db.engine import get_session
        from features.quotes.option_expiration_store import OptionExpirationStore
        from features.quotes.option_expirations import OptionExpirationService
        from features.quotes.persistence.models import DocumentModel

        session = get_session()
        try:
            doc_m = session.get(DocumentModel, self.loaded_document_id)
            if doc_m is not None and doc_m.document_hash_id:
                OptionExpirationStore.update_status(
                    status_text,
                    document_hash=doc_m.document_hash_id,
                    document_id=doc_m.id,
                )
                if status_text == "Cancellata" and doc_m.document_type == "Q":
                    st_c = OptionExpirationService._ensure_canceled_doc_status(session)
                    doc_m.status_id = st_c.id
                    notes = (doc_m.pms_insertion_notes or "").strip()
                    if "(Opzione)" in notes:
                        doc_m.pms_insertion_notes = notes.replace("(Opzione)", "(Cancellata)")
                    elif "Cancellata" not in notes:
                        doc_m.pms_insertion_notes = f"{notes} (Cancellata)".strip()
                    session.commit()
                    self._notify_dashboard_refresh()
        except Exception:
            session.rollback()
        finally:
            session.close()

    def _update_pms_button_visibility(self) -> None:
        """Aggiorna e sincronizza PMS TeamSystem pulsante visibility (`_update_pms_button_visibility`) di `GeneratorPmsMixin`.
        """
        if not hasattr(self, "insert_pms_btn"):
            return
        mode = self.current_mode
        is_eligible_mode = bool((mode.is_confirmation or mode.is_quote) and not mode.is_group)
        self.insert_pms_btn.setVisible(is_eligible_mode)
        if hasattr(self, "pms_reservation_status_combo"):
            show_status_combo = bool(mode.is_confirmation and not mode.is_group)
            self.pms_reservation_status_combo.setVisible(show_status_combo)
        if not is_eligible_mode:
            return

        inserted_at = None
        insertion_notes = ""
        doc_hash = ""
        doc_status_name = ""
        if self.loaded_document_id is not None and self.loaded_document_type in ("C", "Q"):
            if is_http_thin_client():
                meta = getattr(self, "_loaded_quote_meta", None) or {}
                if int(meta.get("id") or 0) != int(self.loaded_document_id):
                    sdk = PaoloSoftApiClient.from_active_config()
                    try:
                        meta = sdk.core.get_quote(int(self.loaded_document_id)) or {}
                        self._loaded_quote_meta = meta
                    except Exception:
                        meta = {}
                    finally:
                        sdk.close()
                inserted_at = _parse_optional_iso_dt(meta.get("pms_inserted_at"))
                insertion_notes = str(meta.get("pms_insertion_notes") or "").strip()
                doc_hash = str(meta.get("hash_id") or getattr(self, "loaded_document_hash", "") or "").strip()
                doc_status_name = str(meta.get("status_name") or "").strip()
            else:
                from core.db.engine import get_session
                from features.quotes.persistence.models import DocumentModel

                session = get_session()
                try:
                    doc_m = session.get(DocumentModel, self.loaded_document_id)
                    if doc_m is not None:
                        inserted_at = doc_m.pms_inserted_at
                        insertion_notes = (doc_m.pms_insertion_notes or "").strip()
                        doc_hash = (doc_m.document_hash_id or "").strip()
                        if doc_m.status_def:
                            doc_status_name = (doc_m.status_def.get_localized("name", "IT") or "").strip()
                finally:
                    session.close()

        # Resolve reservation status indicator ("Cancellata", "Opzionata", "No Show", "Confermata")
        indicator_status = "Opzionata" if mode.is_quote else "Confermata"
        opt_rec = None
        if doc_hash or self.loaded_document_id is not None:
            if is_http_thin_client():
                cache_key = (self.loaded_document_id, doc_hash)
                if getattr(self, "_cached_pms_opt_key", None) == cache_key:
                    opt_rec = getattr(self, "_cached_pms_opt_rec", None)
                else:
                    sdk = PaoloSoftApiClient.from_active_config()
                    try:
                        opts = sdk.core.list_option_expirations(only_expired=False)
                        opt_rec = next(
                            (
                                o
                                for o in opts
                                if isinstance(o, dict)
                                and (
                                    (self.loaded_document_id and o.get("document_id") == self.loaded_document_id)
                                    or (doc_hash and o.get("document_hash") == doc_hash)
                                )
                            ),
                            None,
                        )
                    except Exception:
                        opt_rec = None
                    finally:
                        sdk.close()
                    self._cached_pms_opt_key = cache_key
                    self._cached_pms_opt_rec = opt_rec
            else:
                from features.quotes.option_expiration_store import OptionExpirationStore

                opt_rec = OptionExpirationStore.get_option(
                    document_hash=doc_hash or None,
                    document_id=self.loaded_document_id,
                )
        if opt_rec and opt_rec.get("status") in ("Cancellata", "Opzionata", "No Show", "Confermata"):
            indicator_status = opt_rec["status"]
        elif "cancellata" in insertion_notes.lower() or doc_status_name.lower() == "cancellata":
            indicator_status = "Cancellata"
        elif "no show" in insertion_notes.lower():
            indicator_status = "No Show"

        if hasattr(self, "pms_reservation_status_combo"):
            self.pms_reservation_status_combo.blockSignals(True)
            idx_st = self.pms_reservation_status_combo.findData(indicator_status)
            if idx_st >= 0:
                self.pms_reservation_status_combo.setCurrentIndex(idx_st)
            self._apply_generator_status_indicator_style(indicator_status)
            self.pms_reservation_status_combo.blockSignals(False)

        if mode.is_quote:
            if inserted_at is not None:
                ts_str = inserted_at.strftime("%d/%m/%Y %H:%M")
                if indicator_status == "Cancellata":
                    self.insert_pms_btn.setText(self.tr("Opzione PMS Cancellata"))
                else:
                    self.insert_pms_btn.setText(self.tr("Inserisci in PMS come Opzione (Già opzionata ✓)"))
                self.insert_pms_btn.setToolTip(
                    self.tr("Opzione già inserita in TeamSystem PMS il {timestamp} (Stato: {status})").format(
                        timestamp=ts_str,
                        status=indicator_status,
                    )
                )
            else:
                self.insert_pms_btn.setText(self.tr("Inserisci in PMS come Opzione"))
                if self.loaded_document_id is None or self.is_dirty or self.loaded_document_type != "Q":
                    self.insert_pms_btn.setToolTip(
                        self.tr(
                            "Salva/Genera il Preventivo per assegnare il codice ufficiale prima di inserirlo nel PMS come opzione."
                        )
                    )
                else:
                    self.insert_pms_btn.setToolTip(
                        self.tr("Inserisci questo Preventivo in TeamSystem Hospitality PMS in stato 'Opzionata'")
                    )
        else:
            if inserted_at is not None:
                ts_str = inserted_at.strftime("%d/%m/%Y %H:%M")
                self.insert_pms_btn.setText(self.tr("Inserisci in PMS (Già inserita ✓)"))
                self.insert_pms_btn.setToolTip(
                    self.tr("Prenotazione già inserita in TeamSystem PMS il {timestamp}").format(
                        timestamp=ts_str
                    )
                )
            else:
                self.insert_pms_btn.setText(self.tr("Inserisci in PMS"))
                if self.loaded_document_id is None or self.is_dirty or self.loaded_document_type != "C":
                    self.insert_pms_btn.setToolTip(
                        self.tr(
                            "Salva/Genera la Conferma per assegnare il codice ufficiale prima di inserirla nel PMS."
                        )
                    )
                else:
                    self.insert_pms_btn.setToolTip(
                        self.tr("Inserisci automaticamente questa Conferma in TeamSystem Hospitality PMS")
                    )

    def insert_current_confirmation_into_pms(self) -> None:
        """Esegue l'operazione di inserimento corrente conferma in PMS TeamSystem (`insert_current_confirmation_into_pms`) di `GeneratorPmsMixin`.
        """
        mode = self.current_mode
        if not (mode.is_confirmation or mode.is_quote) or mode.is_group:
            QMessageBox.warning(
                self,
                self.tr("Operazione Non Disponibile"),
                self.tr(
                    "L'inserimento automatico nel PMS è disponibile esclusivamente per Preventivi e Conferme Individuali."
                ),
            )
            return

        if not self.ensure_document_saved_for_send("pms"):
            return

        if is_http_thin_client():
            CatalogHttpCache.load_all(force_refresh=True)
            settings = CatalogHttpCache.get_system_settings()
            has_creds = bool(
                getattr(settings, "pms_username", None)
                and (getattr(settings, "has_pms_password", False) or getattr(settings, "pms_password", None))
            )
            if not has_creds:
                res = QMessageBox.question(
                    self,
                    self.tr("Credenziali PMS Mancanti"),
                    self.tr(
                        "Le credenziali di accesso a TeamSystem Hospitality PMS non sono ancora configurate.\n\n"
                        "Vuoi aprire la scheda Impostazioni PMS adesso per inserirle?"
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if res == QMessageBox.StandardButton.Yes:
                    open_settings_section(self, "pms")
                return

            sdk = PaoloSoftApiClient.from_active_config()
            try:
                doc_dict = sdk.core.get_quote(int(self.loaded_document_id))
            finally:
                sdk.close()
            if not doc_dict:
                QMessageBox.warning(
                    self,
                    self.tr("Documento Non Trovato"),
                    self.tr("Impossibile caricare la Conferma salvata dal Server."),
                )
                return

            self._loaded_quote_meta = doc_dict
            live_payment = ""
            if hasattr(self, "payment_link_worker_status_lbl"):
                live_payment = self.payment_link_worker_status_lbl.text().strip()
            try:
                from features.quotes.remote_mapper import build_thin_client_pms_reservation_request

                request = build_thin_client_pms_reservation_request(
                    doc_dict,
                    settings=settings,
                    payment_status_summary=live_payment or None,
                )
            except ValueError as val_err:
                QMessageBox.warning(self, self.tr("Validazione PMS"), str(val_err))
                return
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Preparazione PMS"),
                    self.tr("Impossibile preparare i dati per il PMS:\n{error}").format(error=str(exc)),
                )
                return

            raw_hl = getattr(settings, "pms_headless", None)
            dlg = PmsInsertDialog(
                request=request,
                pms_service=get_pms_service_client(),
                initial_headless=True if raw_hl is None else bool(raw_hl),
                already_inserted_at=_parse_optional_iso_dt(doc_dict.get("pms_inserted_at")),
                already_inserted_notes=doc_dict.get("pms_insertion_notes"),
                parent=self,
            )
            if dlg.exec() == PmsInsertDialog.DialogCode.Accepted:
                self._loaded_quote_meta = None
                self._cached_pms_opt_key = None
                self._cached_pms_opt_rec = None
                self._update_pms_button_visibility()
                self._notify_dashboard_refresh()
            return

        from core.db.engine import get_session
        from features.quotes.persistence.models import DocumentModel
        from features.quotes.persistence.repository import SQLAlchemyDocumentRepository
        from features.quotes.pms_service import PmsApplicationService

        pms_service = PmsApplicationService()
        session = get_session()
        try:
            pms_cfg = pms_service.get_credentials_config(session)
            if not pms_cfg.is_configured:
                res = QMessageBox.question(
                    self,
                    self.tr("Credenziali PMS Mancanti"),
                    self.tr(
                        "Le credenziali di accesso a TeamSystem Hospitality PMS non sono ancora configurate.\n\n"
                        "Vuoi aprire la scheda Impostazioni PMS adesso per inserirle?"
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if res == QMessageBox.StandardButton.Yes:
                    open_settings_section(self, "pms")
                return

            doc_model = session.get(DocumentModel, self.loaded_document_id)
            repo = SQLAlchemyDocumentRepository(session)
            saved_doc = repo.get_by_id(self.loaded_document_id)
            if not doc_model or not saved_doc:
                QMessageBox.warning(
                    self,
                    self.tr("Documento Non Trovato"),
                    self.tr("Impossibile caricare la Conferma salvata dal database."),
                )
                return

            live_payment = ""
            if hasattr(self, "payment_link_worker_status_lbl"):
                live_payment = self.payment_link_worker_status_lbl.text().strip()

            request = pms_service.build_reservation_request(
                session=session,
                doc=saved_doc,
                is_group=bool(doc_model.is_group),
                live_payment_status=live_payment,
            )
            already_at = doc_model.pms_inserted_at
            already_notes = doc_model.pms_insertion_notes
        except ValueError as val_err:
            QMessageBox.warning(
                self,
                self.tr("Validazione PMS"),
                str(val_err),
            )
            return
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Preparazione PMS"),
                self.tr("Impossibile preparare i dati per il PMS:\n{error}").format(
                    error=str(exc)
                ),
            )
            return
        finally:
            session.close()

        dlg = PmsInsertDialog(
            request=request,
            pms_service=pms_service,
            initial_headless=pms_cfg.headless,
            already_inserted_at=already_at,
            already_inserted_notes=already_notes,
            parent=self,
        )
        if dlg.exec() == PmsInsertDialog.DialogCode.Accepted:
            self._update_pms_button_visibility()
            self._notify_dashboard_refresh()

    insert_current_document_into_pms = insert_current_confirmation_into_pms
