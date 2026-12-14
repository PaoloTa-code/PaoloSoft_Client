"""Modulo `features/quotes/ui/generator/pms_controller.py` dedicato a PMS TeamSystem controller (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from PyQt6.QtWidgets import QInputDialog, QMessageBox

from api_sdk.client import get_shared_api_client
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
        sdk = get_shared_api_client()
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

    def _update_pms_button_visibility(self) -> None:
        """Aggiorna e sincronizza PMS TeamSystem pulsante visibility (`_update_pms_button_visibility`) di `GeneratorPmsMixin`.
        """
        if not hasattr(self, "insert_pms_btn"):
            return
        mode = self.current_mode
        is_eligible_mode = bool(mode.is_confirmation or mode.is_quote)
        self.insert_pms_btn.setVisible(is_eligible_mode)
        if hasattr(self, "pms_reservation_status_combo"):
            show_status_combo = bool(mode.is_confirmation)
            self.pms_reservation_status_combo.setVisible(show_status_combo)
        if not is_eligible_mode:
            return

        if getattr(mode, "is_group_series", False) and hasattr(self, "group_series_panel"):
            done_cnt, tot_cnt = self.group_series_panel.get_pms_progress()
            if hasattr(self, "pms_reservation_status_combo"):
                self.pms_reservation_status_combo.setVisible(False)
            if mode.is_quote:
                self.insert_pms_btn.setText(
                    self.tr("Inserisci Gruppo come Opzione ({done}/{tot})").format(done=done_cnt, tot=tot_cnt)
                )
            else:
                self.insert_pms_btn.setText(
                    self.tr("Inserisci Gruppo in PMS ({done}/{tot})").format(done=done_cnt, tot=tot_cnt)
                )
            self.insert_pms_btn.setToolTip(
                self.tr("Seleziona un singolo gruppo della Serie e avvia l'inserimento assistito nel PMS TeamSystem.")
            )
            return

        inserted_at = None
        insertion_notes = ""
        doc_hash = ""
        doc_status_name = ""
        if self.loaded_document_id is not None and self.loaded_document_type in ("C", "Q"):
            meta = getattr(self, "_loaded_quote_meta", None) or {}
            if int(meta.get("id") or 0) != int(self.loaded_document_id):
                try:
                    meta = get_shared_api_client().core.get_quote(int(self.loaded_document_id)) or {}
                    self._loaded_quote_meta = meta
                except Exception:
                    meta = {}
            inserted_at = _parse_optional_iso_dt(meta.get("pms_inserted_at"))
            insertion_notes = str(meta.get("pms_insertion_notes") or "").strip()
            doc_hash = str(meta.get("hash_id") or getattr(self, "loaded_document_hash", "") or "").strip()
            doc_status_name = str(meta.get("status_name") or "").strip()

        # Resolve reservation status indicator ("Cancellata", "Opzionata", "No Show", "Confermata")
        indicator_status = "Opzionata" if mode.is_quote else "Confermata"
        opt_rec = None
        if doc_hash or self.loaded_document_id is not None:
            cache_key = (self.loaded_document_id, doc_hash)
            if getattr(self, "_cached_pms_opt_key", None) == cache_key:
                opt_rec = getattr(self, "_cached_pms_opt_rec", None)
            else:
                try:
                    opts = get_shared_api_client().core.list_option_expirations(only_expired=False)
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
                self._cached_pms_opt_key = cache_key
                self._cached_pms_opt_rec = opt_rec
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
                    self.insert_pms_btn.setText(self.tr("Opzione PMS (Già inserita)"))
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
                self.insert_pms_btn.setText(self.tr("Inserisci in PMS (Già inserita)"))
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

    def insert_series_group_into_pms(self, group_index: Optional[int] = None) -> None:
        """Avvia l'inserimento assistito nel PMS TeamSystem per un singolo gruppo della Serie (`insert_series_group_into_pms`).

        Mantiene sempre la Modalità Assistita (`auto_confirm_deposit=False`) e aggiorna i metadati PMS
        specifici del gruppo selezionato.

        Args:
            group_index (Optional[int]): Indice 0-based del gruppo da inviare; se `None`, chiede all'operatore quale gruppo scegliere.
        """
        mode = self.current_mode
        if not (mode.is_confirmation or mode.is_quote):
            return

        if not self.ensure_document_saved_for_send("pms"):
            return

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

        doc_dict = get_shared_api_client().core.get_quote(int(self.loaded_document_id))
        if not doc_dict:
            QMessageBox.warning(
                self,
                self.tr("Documento Non Trovato"),
                self.tr("Impossibile caricare la Serie di Gruppi salvata dal Server."),
            )
            return

        self._loaded_quote_meta = doc_dict
        if hasattr(self, "billing_card") and self.billing_card.has_any_data():
            local_meta = self.billing_card.export_pms_metadata(getattr(self, "loaded_pms_metadata", None))
            if local_meta and not doc_dict.get("pms_metadata"):
                doc_dict = dict(doc_dict)
                doc_dict["pms_metadata"] = local_meta
        api_groups = list(doc_dict.get("group_series") or [])
        if hasattr(self, "group_series_panel"):
            self.group_series_panel.sync_pms_metadata_from_api_groups(api_groups)

        if not api_groups:
            QMessageBox.warning(
                self,
                self.tr("Serie Vuota"),
                self.tr("Nessun gruppo trovato nel documento salvato."),
            )
            return

        chosen_idx = group_index
        if chosen_idx is None:
            choices: list[str] = []
            for idx_g, g in enumerate(api_groups):
                sp = g.get("stay_period") or {}
                lbl = str(g.get("label") or f"Gruppo {idx_g + 1}")
                cin_s = str(sp.get("check_in") or "")
                cout_s = str(sp.get("check_out") or "")
                code = str(g.get("pms_reservation_code") or "").strip()
                pms_flag = f" [✓ #{code}]" if code else (" [✓]" if g.get("pms_inserted_at") else "")
                choices.append(f"{idx_g + 1}. {lbl} ({cin_s} → {cout_s}){pms_flag}")

            default_idx = (
                self.group_series_panel.get_selected_group_index()
                if hasattr(self, "group_series_panel")
                else 0
            )
            default_idx = max(0, min(default_idx, len(choices) - 1))
            picked, ok = QInputDialog.getItem(
                self,
                self.tr("Seleziona Gruppo da Inserire nel PMS"),
                self.tr("Quale gruppo della Serie desideri inviare al PMS TeamSystem?"),
                choices,
                default_idx,
                False,
            )
            if not ok or not picked:
                return
            chosen_idx = choices.index(picked)

        if chosen_idx < 0 or chosen_idx >= len(api_groups):
            QMessageBox.warning(
                self,
                self.tr("Gruppo Non Valido"),
                self.tr("Il gruppo selezionato non è valido."),
            )
            return

        try:
            from features.quotes.remote_mapper import build_thin_client_pms_reservation_request_for_series_group

            request, single_group_doc, grp_item = build_thin_client_pms_reservation_request_for_series_group(
                doc_dict,
                chosen_idx,
                settings=settings,
            )
        except ValueError as val_err:
            QMessageBox.warning(self, self.tr("Validazione PMS"), str(val_err))
            return
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Preparazione PMS"),
                self.tr("Impossibile preparare i dati del gruppo per il PMS:\n{error}").format(error=str(exc)),
            )
            return

        raw_hl = getattr(settings, "pms_headless", None)
        dlg = PmsInsertDialog(
            request=request,
            pms_service=get_pms_service_client(),
            initial_headless=True if raw_hl is None else bool(raw_hl),
            already_inserted_at=grp_item.pms_inserted_at,
            already_inserted_notes=grp_item.pms_insertion_notes,
            source_doc=single_group_doc,
            doc_grand_total=single_group_doc.grand_total,
            parent=self,
        )
        if dlg.exec() == PmsInsertDialog.DialogCode.Accepted:
            try:
                refreshed = get_shared_api_client().core.get_quote(int(self.loaded_document_id))
                if refreshed:
                    self._loaded_quote_meta = refreshed
                    if hasattr(self, "billing_card") and isinstance(refreshed.get("pms_metadata"), dict):
                        self.loaded_pms_metadata = dict(refreshed["pms_metadata"])
                        self.billing_card.load_pms_metadata(self.loaded_pms_metadata)
                    if hasattr(self, "group_series_panel"):
                        self.group_series_panel.sync_pms_metadata_from_api_groups(
                            refreshed.get("group_series") or []
                        )
            except Exception:
                self._loaded_quote_meta = None
            self._cached_pms_opt_key = None
            self._cached_pms_opt_rec = None
            self._update_pms_button_visibility()
            self._notify_dashboard_refresh()

    def insert_current_confirmation_into_pms(self) -> None:
        """Esegue l'operazione di inserimento corrente conferma in PMS TeamSystem (`insert_current_confirmation_into_pms`) di `GeneratorPmsMixin`.
        """
        mode = self.current_mode
        if getattr(mode, "is_group_series", False):
            self.insert_series_group_into_pms(group_index=None)
            return
        if not (mode.is_confirmation or mode.is_quote):
            QMessageBox.warning(
                self,
                self.tr("Operazione Non Disponibile"),
                self.tr(
                    "L'inserimento automatico nel PMS è disponibile esclusivamente per Preventivi e Conferme."
                ),
            )
            return

        if not self.ensure_document_saved_for_send("pms"):
            return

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

        doc_dict = get_shared_api_client().core.get_quote(int(self.loaded_document_id))
        if not doc_dict:
            QMessageBox.warning(
                self,
                self.tr("Documento Non Trovato"),
                self.tr("Impossibile caricare la Conferma salvata dal Server."),
            )
            return

        self._loaded_quote_meta = doc_dict
        if hasattr(self, "billing_card") and self.billing_card.has_any_data():
            local_meta = self.billing_card.export_pms_metadata(getattr(self, "loaded_pms_metadata", None))
            if local_meta and not doc_dict.get("pms_metadata"):
                doc_dict = dict(doc_dict)
                doc_dict["pms_metadata"] = local_meta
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
        source_doc_obj = None
        try:
            source_doc_obj = api_payload_to_document(doc_dict)
        except Exception:
            source_doc_obj = None
        dlg = PmsInsertDialog(
            request=request,
            pms_service=get_pms_service_client(),
            initial_headless=True if raw_hl is None else bool(raw_hl),
            already_inserted_at=_parse_optional_iso_dt(doc_dict.get("pms_inserted_at")),
            already_inserted_notes=doc_dict.get("pms_insertion_notes"),
            source_doc=source_doc_obj,
            doc_grand_total=doc_dict.get("grand_total"),
            parent=self,
        )
        if dlg.exec() == PmsInsertDialog.DialogCode.Accepted:
            try:
                refreshed = get_shared_api_client().core.get_quote(int(self.loaded_document_id))
                if refreshed:
                    self._loaded_quote_meta = refreshed
                    if hasattr(self, "billing_card") and isinstance(refreshed.get("pms_metadata"), dict):
                        self.loaded_pms_metadata = dict(refreshed["pms_metadata"])
                        self.billing_card.load_pms_metadata(self.loaded_pms_metadata)
                else:
                    self._loaded_quote_meta = None
            except Exception:
                self._loaded_quote_meta = None
            self._cached_pms_opt_key = None
            self._cached_pms_opt_rec = None
            self._update_pms_button_visibility()
            self._notify_dashboard_refresh()

    insert_current_document_into_pms = insert_current_confirmation_into_pms
