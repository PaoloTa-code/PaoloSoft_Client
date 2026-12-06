"""Modulo `features/quotes/ui/generator/export_controller.py` dedicato a esportazione controller (del modulo Preventivi e Conferme)."""
import html
import logging
import os
import tempfile
from typing import Optional

from PyQt6.QtCore import QMimeData
from PyQt6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTextEdit, QVBoxLayout

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from features.quotes.remote_mapper import (
    RemoteConfigurationRepository,
    api_payload_to_document,
    document_to_api_payload,
)
from core.exceptions import UnknownMessagingProviderError
from core.paths import resource_path, sanitize_filename_component
from core.service_ports import (
    get_document_service_client,
    get_email_service_client,
    get_messaging_service_client,
)
from core.ui_ports import (
    create_email_send_dialog,
    create_inbox_browser_dialog,
    create_messaging_send_dialog,
    get_last_messaging_signature_id,
    open_settings_section,
)
from features.quotes.rendering.context_builder import DocumentContextBuilder
from features.quotes.ui.dispatch_helper import (
    html_to_plain_clipboard_text,
    record_document_dispatch_safely,
)
from services.email import (
    EmailConfig,  # noqa: F401
    IncomingEmailMessage,
    compose_markdown_with_signature,
    sanitize_incoming_html,
)
from services.whatsapp import get_messaging_registry

logger = logging.getLogger(__name__)


def get_session():
    """Restituisce una sessione SQLAlchemy locale per la modalità stand-alone/Server (`get_session`).

    Returns:
        Any: Sessione database SQLAlchemy aperta tramite `core.db.engine.get_session`.
    """
    from core.db.engine import get_session as _real_get_session

    return _real_get_session()


def SQLAlchemyDocumentRepository(session):
    """Istanzia in modo lazy il repository SQLAlchemy dei documenti preventivi (`SQLAlchemyDocumentRepository`).

    Args:
        session: Sessione database SQLAlchemy attiva.

    Returns:
        Any: Istanza di `SQLAlchemyDocumentRepository`.
    """
    from features.quotes.persistence.repository import SQLAlchemyDocumentRepository as _Repo

    return _Repo(session)


def SQLAlchemyConfigurationRepository(session):
    """Istanzia in modo lazy il repository SQLAlchemy di configurazione preventivi (`SQLAlchemyConfigurationRepository`).

    Args:
        session: Sessione database SQLAlchemy attiva.

    Returns:
        Any: Istanza di `SQLAlchemyConfigurationRepository`.
    """
    from features.quotes.persistence.repository import SQLAlchemyConfigurationRepository as _ConfigRepo

    return _ConfigRepo(session)


def DocumentApplicationService(repo, config=None):
    """Istanzia in modo lazy il servizio applicativo dei documenti (`DocumentApplicationService`).

    Args:
        repo: Repository persistenza documenti.
        config: Repository opzionale delle configurazioni.

    Returns:
        Any: Istanza di `DocumentApplicationService`.
    """
    from features.quotes.service import DocumentApplicationService as _Service

    return _Service(repo, config) if config is not None else _Service(repo)


def DocumentRenderingService(config):
    """Istanzia in modo lazy il servizio locale di rendering HTML/WhatsApp (`DocumentRenderingService`).

    Args:
        config: Repository configurazioni utilizzato dal motore di rendering.

    Returns:
        Any: Istanza di `DocumentRenderingService`.
    """
    from features.quotes.rendering import DocumentRenderingService as _Renderer

    return _Renderer(config)


class GeneratorExportMixin:
    """Mixin funzionale `GeneratorExportMixin` per la gestione di generatore esportazione mixin (del modulo Preventivi e Conferme).
    """

    def _validate_before_generate(self, mode) -> bool:
        """Verifica e valida prima di generazione (`_validate_before_generate`) di `GeneratorExportMixin`.

        Args:
            mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if not self.first_name.text().strip() or not self.last_name.text().strip():
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("First and Last name are required."),
            )
            return False

        if mode.is_confirmation and not self.payment_text_edit.toPlainText().strip():
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("Payment Text is required for Confirmations."),
            )
            return False

        if not self.room_inputs:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("Please add at least one room."),
            )
            return False

        if self.check_out.date() <= self.check_in.date():
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("La data di check-out deve essere successiva alla data di check-in (soggiorno minimo 1 notte)."),
            )
            return False

        for idx, r_inp in enumerate(self.room_inputs, start=1):
            if r_inp.check_out_date <= r_inp.check_in_date:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("La data di check-out per la Camera {idx} deve essere successiva al check-in.").format(idx=idx),
                )
                return False
            if (r_inp.adults + r_inp.children + r_inp.infants) < 1:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("La Camera {idx} deve avere almeno un ospite (adulto, bambino o infant).").format(idx=idx),
                )
                return False

        if self.multi_option_check.isChecked() and len(self.room_inputs) < 2:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("L'opzione 'Proposte alternative' richiede l'inserimento di almeno due camere/proposte."),
            )
            return False

        has_zero_price = any(
            (pspin := getattr(r, "price_spin", getattr(r, "unit_price_spin", None))) is not None and pspin.value() <= 0.0
            for r in self.room_inputs
        )
        if has_zero_price and getattr(self, "_confirm_zero_price_rooms", True):
            res = QMessageBox.question(
                self,
                self.tr("Prezzo a zero"),
                self.tr(
                    "Attenzione: una o più camere hanno un prezzo pari a 0,00 €.\n"
                    "Vuoi proseguire comunque con il salvataggio?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if res != QMessageBox.StandardButton.Yes:
                return False

        for idx, r_inp in enumerate(self.room_inputs, start=1):
            if r_inp.room_combo.currentData() is None:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("Seleziona la tipologia di alloggio per la Camera {idx}.").format(idx=idx),
                )
                return False

        global_rp = self.rate_plan_combo.currentData()
        all_rooms_have_rp = (
            len(self.room_inputs) > 0
            and all(r.rate_plan_combo.currentData() is not None for r in self.room_inputs if r.room_combo.currentData() is not None)
        )
        if global_rp is None and not all_rooms_have_rp:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("Seleziona un piano tariffario (predefinito o per ciascuna camera) prima di salvare o generare il documento."),
            )
            return False

        if self.exp_group.isChecked():
            max_val_date = self.get_max_validity_date()
            if self.exp_date.date() > max_val_date:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("Offer validity date cannot be after the maximum allowed date ({max_date}).").format(
                        max_date=max_val_date.toString("dd/MM/yyyy")
                    ),
                )
                return False
        return True

    def _confirm_caparra_if_needed(self, mode, doc) -> bool:
        """Esegue l'operazione di conferma caparra se necessario (`_confirm_caparra_if_needed`) di `GeneratorExportMixin`.

        Args:
            mode: Modalità operativa selezionata (es. Individuale, Gruppo, Meeting).
            doc: Istanza del documento o del modello ORM associato.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if not (mode.is_confirmation and mode.show_caparra):
            return True
        if self.caparra_spin.value() <= 0.0 and getattr(self, "_confirm_zero_caparra", True):
            res = QMessageBox.question(
                self,
                self.tr("Verifica Caparra Confirmatoria"),
                self.tr(
                    "L'importo della caparra confirmatoria è impostato a 0,00 €.\n\n"
                    "È corretto procedere con il salvataggio della conferma senza caparra?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if res != QMessageBox.StandardButton.Yes:
                self.caparra_spin.setFocus()
                return False
        if self.caparra_spin.value() > doc.grand_total and getattr(self, "_confirm_excess_caparra", True):
            res = QMessageBox.question(
                self,
                self.tr("Verifica Caparra Confirmatoria"),
                self.tr(
                    "L'importo della caparra confirmatoria (€ {caparra:,.2f}) è superiore al totale del soggiorno (€ {total:,.2f}), "
                    "ad esempio per anticipo della tassa di soggiorno o extra.\n\n"
                    "Confermi l'importo e vuoi procedere con il salvataggio?"
                ).format(caparra=self.caparra_spin.value(), total=doc.grand_total),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if res != QMessageBox.StandardButton.Yes:
                self.caparra_spin.setFocus()
                return False
        return True

    def _persist_generated_document(self, session, app_service, doc) -> bool:
        """Salva in modo persistente generato documento (`_persist_generated_document`) di `GeneratorExportMixin`.

        Args:
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            app_service: Parametro relativo a applicazione servizio (`app_service`).
            doc: Istanza del documento o del modello ORM associato.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        from features.quotes.persistence.models import DocumentModel

        try:
            app_service.create_document(doc)
            if (
                getattr(self, "is_manual_preview_editing", False)
                or getattr(self, "has_manual_preview_override", False)
            ) and doc.hash_id:
                self.patch_preview_document_reference(doc.hash_id)
                doc.custom_preview_html = self.current_preview_html
                if doc.id is not None:
                    saved_model = session.get(DocumentModel, doc.id)
                    if saved_model is not None:
                        saved_model.custom_preview_html = self.current_preview_html
            session.commit()
            return True
        except Exception as db_err:
            session.rollback()
            QMessageBox.critical(
                self,
                self.tr("Database Error"),
                self.tr("Impossibile salvare il documento nel database:\n{error}").format(error=str(db_err)),
            )
            return False

    def _archive_generated_docx(self, app_service, config, doc) -> None:
        """Esegue l'operazione di archivio generato documento Word DOCX (`_archive_generated_docx`) di `GeneratorExportMixin`.

        Args:
            app_service: Parametro relativo a applicazione servizio (`app_service`).
            config: Oggetto di configurazione del servizio (Email, PMS, Teya o App).
            doc: Istanza del documento o del modello ORM associato.
        """
        try:
            renderer = DocumentRenderingService(config)
            primary_file, _ = app_service.archive_document(
                doc,
                renderer,
                resource_path("templates/base_template.docx"),
            )
            QMessageBox.information(
                self,
                self.tr("Success"),
                self.tr("Document generated and archived!\nSaved to:\n{path}").format(path=primary_file),
            )
        except Exception as export_err:
            QMessageBox.warning(
                self,
                self.tr("Avviso Archiviazione Word"),
                self.tr(
                    "Il documento è stato salvato nel database (Rif: {ref}), "
                    "ma non è stato possibile generare il file Word:\n{error}"
                ).format(ref=doc.hash_id or f"#{doc.id}", error=str(export_err)),
            )

    def _archive_generated_docx_http(self, sdk: PaoloSoftApiClient, doc) -> None:
        """Genera tramite servizio remoto il DOCX e lo archivia sul Server (`_archive_generated_docx_http`).

        Args:
            sdk (PaoloSoftApiClient): Client SDK HTTP autenticato verso il Server.
            doc: Documento di dominio persistito completo di progressivo e `hash_id`.
        """
        try:
            ctx = DocumentContextBuilder(RemoteConfigurationRepository()).build(doc)
            safe_last_name = sanitize_filename_component(doc.guest_name.last_name)
            filename = f"{doc.kind.value}_{doc.hash_id}_{safe_last_name}.docx"
            with tempfile.TemporaryDirectory() as tmp_dir:
                tmp_path = os.path.join(tmp_dir, filename)
                get_document_service_client().render_docx(ctx, tmp_path)
                with open(tmp_path, "rb") as fh:
                    docx_bytes = fh.read()
            upload_res = sdk.core.upload_quote_archive(
                int(doc.id),
                filename=filename,
                content_bytes=docx_bytes,
                target="primary",
            )
            settings = CatalogHttpCache.get_system_settings()
            if getattr(settings, "secondary_archive_path", None) and str(settings.secondary_archive_path).strip():
                sdk.core.upload_quote_archive(
                    int(doc.id),
                    filename=filename,
                    content_bytes=docx_bytes,
                    target="secondary",
                )
            archived_path = (
                (upload_res.get("path") if isinstance(upload_res, dict) else None)
                or filename
            )
            QMessageBox.information(
                self,
                self.tr("Success"),
                self.tr("Document generated and archived!\nSaved to:\n{path}").format(path=archived_path),
            )
        except Exception as export_err:
            QMessageBox.warning(
                self,
                self.tr("Avviso Archiviazione Word"),
                self.tr(
                    "Il documento è stato salvato sul Server (Rif: {ref}), "
                    "ma non è stato possibile archiviare il file Word:\n{error}"
                ).format(ref=doc.hash_id or f"#{doc.id}", error=str(export_err)),
            )

    def _generate_document_http(self, mode, *, is_quote_to_conf: bool) -> None:
        """Esegue salvataggio, lock concorrente e archiviazione DOCX tramite API REST HTTP (`_generate_document_http`).

        Args:
            mode: Modalità operativa selezionata (`WorkflowMode`).
            is_quote_to_conf (bool): `True` se si sta convertendo un Preventivo in nuova Conferma.
        """
        from api_sdk.client_config import ensure_remote_session_identity

        doc = self.build_domain_document(None, for_preview=False)
        if not self._confirm_caparra_if_needed(mode, doc):
            return
        if not doc.rooms:
            QMessageBox.warning(
                self,
                self.tr("Validation Error"),
                self.tr("Please select a valid room type."),
            )
            return

        payload = document_to_api_payload(doc)
        target_doc_id = None if is_quote_to_conf else self.loaded_document_id
        if is_quote_to_conf:
            payload["id"] = None
            payload["hash_id"] = None
            payload["progressive_number"] = None
            payload["kind"] = "C"

        sid, machine, user_name = ensure_remote_session_identity()
        sdk = PaoloSoftApiClient.from_active_config()
        try:
            saved_dict = sdk.core.save_quote(
                payload,
                doc_id=(int(target_doc_id) if target_doc_id is not None else None),
                assign_progressive=True,
                session_id=sid,
            )
            saved_doc = api_payload_to_document(saved_dict)
            if (
                getattr(self, "is_manual_preview_editing", False)
                or getattr(self, "has_manual_preview_override", False)
            ) and saved_doc.hash_id:
                self.patch_preview_document_reference(saved_doc.hash_id)
                saved_doc.custom_preview_html = self.current_preview_html
                patch_payload = document_to_api_payload(saved_doc)
                patch_payload["custom_preview_html"] = self.current_preview_html
                saved_dict = sdk.core.save_quote(
                    patch_payload,
                    doc_id=int(saved_doc.id),
                    assign_progressive=False,
                    session_id=sid,
                )
                saved_doc = api_payload_to_document(saved_dict)

            self.loaded_document_id = saved_doc.id
            self.loaded_document_hash = saved_doc.hash_id
            self.loaded_document_type = saved_doc.kind.value
            self._loaded_quote_meta = dict(saved_dict)
            if saved_doc.kind.value == "Q" and saved_doc.hash_id:
                self.source_quote_hash = saved_doc.hash_id
            if getattr(self, "has_manual_preview_override", False) and hasattr(self, "_sync_section_states_from_preview_html"):
                self._sync_section_states_from_preview_html()
            self.set_dirty(False)
            if saved_doc.id is not None:
                try:
                    sdk.core.acquire_document_lock(
                        int(saved_doc.id),
                        session_id=sid,
                        machine_name=machine,
                        user_name=user_name,
                    )
                except Exception as exc:
                    logger.debug("Unable to acquire HTTP document lock for doc %s: %s", saved_doc.id, exc)
            self._notify_dashboard_refresh()
            self._archive_generated_docx_http(sdk, saved_doc)
        except Exception as api_err:
            QMessageBox.critical(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile salvare il documento sul Server:\n{error}").format(error=str(api_err)),
            )
            return
        finally:
            sdk.close()
        self.update_preview()

    def generate_document(self) -> None:
        """Costruisce e restituisce documento (`generate_document`) di `GeneratorExportMixin`."""
        mode = self.current_mode
        is_quote_to_conf = self.loaded_document_type == "Q" and mode.kind.value == "C"

        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
            self.sync_live_preview_html()
            if getattr(self, "is_manual_preview_editing", False):
                self.mark_dirty()

        if self.loaded_document_id is not None and not is_quote_to_conf and not self.is_dirty:
            QMessageBox.information(
                self,
                self.tr("Information"),
                self.tr("Nessuna modifica rilevata da salvare."),
            )
            return

        if not self._validate_before_generate(mode):
            return

        if is_http_thin_client():
            self._generate_document_http(mode, is_quote_to_conf=is_quote_to_conf)
            return

        from core.db.engine import get_concurrency_manager

        session = get_session()
        try:
            doc = self.build_domain_document(session, for_preview=False)
            if not self._confirm_caparra_if_needed(mode, doc):
                return
            if not doc.rooms:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("Please select a valid room type."),
                )
                return

            repo = SQLAlchemyDocumentRepository(session)
            config = SQLAlchemyConfigurationRepository(session)
            app_service = DocumentApplicationService(repo, config)
            if not self._persist_generated_document(session, app_service, doc):
                return

            self.loaded_document_id = doc.id
            self.loaded_document_hash = doc.hash_id
            self.loaded_document_type = doc.kind.value
            if doc.kind.value == "Q" and doc.hash_id:
                self.source_quote_hash = doc.hash_id
            if getattr(self, "has_manual_preview_override", False) and hasattr(self, "_sync_section_states_from_preview_html"):
                self._sync_section_states_from_preview_html()
            self.set_dirty(False)
            try:
                get_concurrency_manager().acquire_document_lock(doc.id)
            except Exception as exc:
                logger.debug("Unable to acquire document lock for doc %s: %s", doc.id, exc)
            self._notify_dashboard_refresh()
            self._archive_generated_docx(app_service, config, doc)
        finally:
            session.close()
        self.update_preview()

    def ensure_document_saved_for_send(self, action_name: str) -> bool:
        """Verifica e valida documento salvato per invio (`ensure_document_saved_for_send`) di `GeneratorExportMixin`.

        Args:
            action_name (str): Stringa o testo per action nome (`action_name`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        mode = self.current_mode
        needs_save = (
            self.loaded_document_id is None
            or self.is_dirty
            or (self.loaded_document_type != mode.kind.value)
        )
        if needs_save:
            low_action = action_name.lower()
            if "email" in low_action:
                action_desc = self.tr("l'invio tramite Email")
            elif "pms" in low_action:
                action_desc = self.tr("l'inserimento della prenotazione nel PMS")
            else:
                action_desc = self.tr("l'invio del messaggio")
            res = QMessageBox.question(
                self,
                self.tr("Salvataggio Richiesto"),
                self.tr(
                    "Per procedere con {action_desc}, il documento deve prima essere salvato nel database con il relativo codice identificativo ufficiale.\n\n"
                    "Vuoi salvare e generare il documento adesso?"
                ).format(action_desc=action_desc),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if res != QMessageBox.StandardButton.Yes:
                return False
            self.generate_document()
            if (
                self.loaded_document_id is None
                or self.is_dirty
                or (self.loaded_document_type != mode.kind.value)
            ):
                return False
        return True

    def _notify_dashboard_refresh(self) -> None:
        """Invia o notifica Dashboard aggiornamento (`_notify_dashboard_refresh`) di `GeneratorExportMixin`.
        """
        for win in (
            self.window(),
            QApplication.activeWindow(),
            *QApplication.topLevelWidgets(),
        ):
            if win and hasattr(win, "dashboard_tab"):
                try:
                    win.dashboard_tab.load_data()
                except Exception as exc:
                    logger.debug("Unable to refresh dashboard tab after save: %s", exc)
                break

    def open_inbox_email_selector(self, *_args) -> None:
        """Avvia, configura o prepara casella Posta in Arrivo email selettore DOM (`open_inbox_email_selector`) di `GeneratorExportMixin`.

        Args:
            *_args: Parametro relativo a argomenti (`_args`).
        """
        try:
            email_cfg = get_email_service_client().load_email_config()

            if not (email_cfg.imap_host or "").strip():
                res = QMessageBox.question(
                    self,
                    self.tr("Configurazione IMAP Mancante"),
                    self.tr(
                        "Il server IMAP per la lettura della Posta in Arrivo non è ancora configurato.\n\n"
                        "Vuoi aprire la scheda Impostazioni Email adesso per configurarlo?"
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if res == QMessageBox.StandardButton.Yes:
                    open_settings_section(self, "email")
                return

            initial_query = self.email_edit.text().strip() or self.last_name.text().strip()
            dlg = create_inbox_browser_dialog(
                config=email_cfg,
                initial_query=initial_query,
                folder="INBOX",
                parent=self,
            )
            if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_message is not None:
                self.set_linked_incoming_email(dlg.selected_message, auto_fill_guest=True)
        except Exception as e:
            QMessageBox.warning(
                self,
                self.tr("Errore Selezione Email"),
                self.tr("Impossibile aprire la selezione della Posta in Arrivo:\n{error}").format(error=str(e)),
            )

    def set_linked_incoming_email(
        self,
        msg: Optional[IncomingEmailMessage],
        auto_fill_guest: bool = True,
    ) -> None:
        """Imposta e aggiorna collegato in ingresso email (`set_linked_incoming_email`) di `GeneratorExportMixin`.

        Args:
            msg (Optional[IncomingEmailMessage]): Messaggio descrittivo o payload da inviare/registrare.
            auto_fill_guest (bool): Flag booleano di controllo per automatico compilazione ospite (`auto_fill_guest`).
        """
        self.linked_incoming_email = msg
        if msg is None:
            if hasattr(self, "linked_email_info_lbl"):
                self.linked_email_info_lbl.clear()
            if hasattr(self, "linked_email_frame"):
                self.linked_email_frame.setVisible(False)
            return

        if auto_fill_guest:
            reply_addr = msg.effective_reply_email
            if reply_addr:
                self.email_edit.setText(reply_addr)
            if not self.first_name.text().strip() and not self.last_name.text().strip():
                fn, ln = msg.first_last_name_guess
                if fn:
                    self.first_name.setText(fn)
                if ln:
                    self.last_name.setText(ln)

        if hasattr(self, "linked_email_info_lbl") and hasattr(self, "linked_email_frame"):
            date_str = html.escape(msg.formatted_date or msg.date_str or "")
            sender_str = html.escape(msg.display_sender)
            subj_str = html.escape(msg.subject or "(Nessun oggetto)")
            snippet_raw = (msg.snippet or msg.plain_body or "").strip()
            snippet_escaped = html.escape(snippet_raw).replace("\n", "<br>") if snippet_raw else "<i>(Nessun testo)</i>"
            self.linked_email_info_lbl.setText(
                f"<b>🔗 In risposta a:</b> {sender_str} ({date_str})<br>"
                f"<b>📌 Oggetto:</b> {subj_str}<br>"
                f"<b>💬 Prime righe:</b> «{snippet_escaped}»"
            )
            self.linked_email_frame.setVisible(True)

    def view_linked_incoming_email(self, *_args) -> None:
        """Esegue l'operazione di vista collegato in ingresso email (`view_linked_incoming_email`) di `GeneratorExportMixin`.

        Args:
            *_args: Parametro relativo a argomenti (`_args`).
        """
        msg: Optional[IncomingEmailMessage] = getattr(self, "linked_incoming_email", None)
        if msg is None:
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(self.tr("Messaggio Email Collegato — {subject}").format(subject=msg.subject))
        dlg.resize(720, 520)
        layout = QVBoxLayout(dlg)
        header = QLabel(
            f"<b>Da:</b> {html.escape(msg.display_sender)}<br>"
            f"<b>Data:</b> {html.escape(msg.formatted_date or msg.date_str)}<br>"
            f"<b>Oggetto:</b> {html.escape(msg.subject)}"
        )
        header.setWordWrap(True)
        header.setStyleSheet(
            "background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px; font-size: 12px;"
        )
        layout.addWidget(header)

        viewer = QTextEdit()
        viewer.setReadOnly(True)
        if msg.plain_body and msg.plain_body.strip():
            viewer.setPlainText(msg.plain_body)
        elif msg.html_body and msg.html_body.strip():
            try:
                viewer.setHtml(sanitize_incoming_html(msg.html_body))
            except Exception:
                viewer.setPlainText(msg.snippet or "")
        else:
            viewer.setPlainText(msg.snippet or "")
        layout.addWidget(viewer, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton(self.tr("Chiudi"))
        close_btn.clicked.connect(dlg.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)
        dlg.exec()

    def send_preview_to_email(self) -> None:
        """Invia o notifica anteprima a email (`send_preview_to_email`) di `GeneratorExportMixin`."""
        if not self.ensure_document_saved_for_send("email"):
            return

        raw_email = self.email_edit.text().strip()
        if not raw_email or "@" not in raw_email:
            QMessageBox.warning(
                self,
                self.tr("Email Mancante o Non Valida"),
                self.tr("Inserisci un indirizzo email valido per l'ospite prima di inviare."),
            )
            self.email_edit.setFocus()
            return

        if is_http_thin_client():
            try:
                email_cfg = get_email_service_client().load_email_config()
                imap_missing = bool(email_cfg.imap_append_sent and not email_cfg.imap_host)
                if not email_cfg.smtp_host or not email_cfg.sender_email or imap_missing:
                    res = QMessageBox.question(
                        self,
                        self.tr("Configurazione Email Incompleta"),
                        self.tr(
                            "I parametri SMTP e IMAP per l'invio email non sono ancora configurati.\n\n"
                            "Vuoi aprire la scheda Impostazioni Email adesso per configurarli?"
                        ),
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    )
                    if res == QMessageBox.StandardButton.Yes:
                        open_settings_section(self, "email")
                    return

                doc_ref = self.loaded_document_hash or f"#{self.loaded_document_id}"
                is_conf = self.loaded_document_type == "C"
                if not self.loaded_document_hash and self.loaded_document_id is not None:
                    sdk = PaoloSoftApiClient.from_active_config()
                    try:
                        doc_data = sdk.core.get_quote(int(self.loaded_document_id))
                    finally:
                        sdk.close()
                    if doc_data:
                        doc_ref = str(doc_data.get("hash_id") or doc_ref)
                        is_conf = str(doc_data.get("kind") or "") == "C"

                if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
                    self.sync_live_preview_html()
                    self.patch_preview_document_reference(doc_ref)
                elif not self.current_preview_html or "-- (" in self.current_preview_html:
                    self.update_preview()
            except Exception as e:
                QMessageBox.warning(
                    self,
                    self.tr("Errore Email"),
                    self.tr("Impossibile preparare l'invio email:\n{error}").format(error=str(e)),
                )
                return
            session_factory = None
        else:
            from features.quotes.persistence.models import DocumentModel

            session = get_session()
            try:
                email_cfg = get_email_service_client().load_email_config()

                imap_missing = bool(email_cfg.imap_append_sent and not email_cfg.imap_host)
                if not email_cfg.smtp_host or not email_cfg.sender_email or imap_missing:
                    res = QMessageBox.question(
                        self,
                        self.tr("Configurazione Email Incompleta"),
                        self.tr(
                            "I parametri SMTP e IMAP per l'invio email non sono ancora configurati.\n\n"
                            "Vuoi aprire la scheda Impostazioni Email adesso per configurarli?"
                        ),
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    )
                    if res == QMessageBox.StandardButton.Yes:
                        open_settings_section(self, "email")
                    return

                doc_model = session.get(DocumentModel, self.loaded_document_id)
                doc_ref = (
                    doc_model.document_hash_id
                    if doc_model and doc_model.document_hash_id
                    else f"#{self.loaded_document_id}"
                )
                is_conf = doc_model.document_type == "C" if doc_model else False

                if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
                    self.sync_live_preview_html()
                    self.patch_preview_document_reference(doc_ref)
                else:
                    if not self.current_preview_html or "-- (" in self.current_preview_html:
                        self.update_preview()
            except Exception as e:
                session.rollback()
                QMessageBox.warning(
                    self,
                    self.tr("Errore Email"),
                    self.tr("Impossibile preparare l'invio email:\n{error}").format(error=str(e)),
                )
                return
            finally:
                session.close()
            session_factory = get_session

        doc_lang = str(self.lang_combo.currentData() or "IT").strip().upper() if hasattr(self, "lang_combo") else "IT"
        dlg = create_email_send_dialog(
            raw_email=raw_email,
            html_content=self.current_preview_html,
            config=email_cfg,
            doc_reference=doc_ref,
            is_confirmation=is_conf,
            initial_reply_email=getattr(self, "linked_incoming_email", None),
            language=doc_lang,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.set_linked_incoming_email(dlg.selected_reply_email, auto_fill_guest=False)
            new_email = dlg.email_input.text().strip()
            updated_email = None
            if new_email and new_email != raw_email:
                prev_b = self.email_edit.blockSignals(True)
                try:
                    self.email_edit.setText(new_email)
                finally:
                    self.email_edit.blockSignals(prev_b)
                updated_email = new_email

            record_document_dispatch_safely(
                self,
                session_factory,
                self.loaded_document_id,
                channel="email",
                updated_email=updated_email,
                on_success=self._notify_dashboard_refresh,
                error_title=self.tr("Errore Email"),
                error_prefix=self.tr("Impossibile aggiornare lo stato di invio email:\n"),
            )

    def copy_preview_to_clipboard(self) -> None:
        """Esegue l'operazione di copia anteprima a Appunti di sistema (`copy_preview_to_clipboard`) di `GeneratorExportMixin`.
        """
        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
            self.sync_live_preview_html()
        if self.current_preview_html:
            clipboard = QApplication.clipboard()
            mime_data = QMimeData()
            mime_data.setHtml(self.current_preview_html)
            mime_data.setText(html_to_plain_clipboard_text(self.current_preview_html))
            clipboard.setMimeData(mime_data)
            QMessageBox.information(
                self,
                self.tr("Copied"),
                self.tr("Preview formatted content copied to clipboard!"),
            )
        else:
            QMessageBox.warning(
                self, self.tr("Warning"), self.tr("No preview available to copy.")
            )

    @staticmethod
    def _decorate_whatsapp_line_with_icon(line: str) -> str:
        """Esegue l'operazione di decorate whatsapp riga con icona (`_decorate_whatsapp_line_with_icon`) di `GeneratorExportMixin`.

        Args:
            line (str): Parametro relativo a riga (`line`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        from features.quotes.rendering.whatsapp_html_converter import decorate_whatsapp_line_with_icon

        return decorate_whatsapp_line_with_icon(line)

    @staticmethod
    def html_to_whatsapp_text(html_text: str) -> str:
        """Esegue l'operazione di HTML a whatsapp testo (`html_to_whatsapp_text`) di `GeneratorExportMixin`.

        Args:
            html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        from features.quotes.rendering.whatsapp_html_converter import html_to_whatsapp_text as _convert

        return _convert(html_text)

    def copy_preview_to_whatsapp(self) -> None:
        """Esegue l'operazione di copia anteprima a whatsapp (`copy_preview_to_whatsapp`) di `GeneratorExportMixin`.
        """
        session = None
        try:
            if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
                self.sync_live_preview_html()
                wa_text = self.html_to_whatsapp_text(self.current_preview_html)
            elif is_http_thin_client():
                doc = self.build_domain_document(None, for_preview=True)
                ctx = DocumentContextBuilder(RemoteConfigurationRepository()).build(doc)
                wa_text = get_document_service_client().render_whatsapp_text(ctx)
            else:
                session = get_session()
                doc = self.build_domain_document(session, for_preview=True)
                config = SQLAlchemyConfigurationRepository(session)
                renderer = DocumentRenderingService(config)
                wa_text = renderer.render_whatsapp(doc)

            email_client = get_email_service_client()
            last_msg_sig_id = get_last_messaging_signature_id()
            target_sig = (
                email_client.get_signature(last_msg_sig_id)
                if last_msg_sig_id
                else None
            )
            if target_sig is None:
                sigs = email_client.list_signatures()
                target_sig = next((s for s in sigs if s.is_default), None) or (sigs[0] if sigs else None)
            if target_sig:
                wa_text = compose_markdown_with_signature(
                    wa_text,
                    target_sig.operator_name,
                    target_sig.department,
                )

            clipboard = QApplication.clipboard()
            clipboard.setText(wa_text)
            QMessageBox.information(
                self,
                self.tr("Copied"),
                self.tr("WhatsApp formatted content copied to clipboard!"),
            )
        except Exception as e:
            QMessageBox.warning(
                self,
                self.tr("Warning"),
                self.tr("Could not generate WhatsApp text: {error}").format(error=str(e)),
            )
        finally:
            if session is not None:
                session.close()

    def send_preview_to_messaging(self, provider_id: str = "whatsapp") -> None:
        """Invia o notifica anteprima a messaggistica istantanea (`send_preview_to_messaging`) di `GeneratorExportMixin`.

        Args:
            provider_id (str): Identificativo univoco relativo a provider (`provider_id`).

        Raises:
            UnknownMessagingProviderError: Se si verifica una condizione di errore gestita da `UnknownMessagingProviderError`.
        """
        if not self.ensure_document_saved_for_send("messaging"):
            return

        raw_recipient = self.phone_edit.text().strip()
        if not raw_recipient:
            QMessageBox.warning(
                self,
                self.tr("Recapito Telefonico Mancante"),
                self.tr("Inserisci un numero di telefono / cellulare per l'ospite prima di inviare."),
            )
            self.phone_edit.setFocus()
            return

        if is_http_thin_client():
            try:
                provider = get_messaging_registry().get(provider_id)
                if not provider:
                    raise UnknownMessagingProviderError(f"Unknown messaging provider: {provider_id}")

                doc_ref = self.loaded_document_hash or f"#{self.loaded_document_id}"
                doc = None
                if self.loaded_document_id is not None:
                    sdk = PaoloSoftApiClient.from_active_config()
                    try:
                        doc_data = sdk.core.get_quote(int(self.loaded_document_id))
                    finally:
                        sdk.close()
                    if doc_data:
                        doc_ref = str(doc_data.get("hash_id") or doc_ref)
                        doc = api_payload_to_document(doc_data)

                if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
                    self.sync_live_preview_html()
                    self.patch_preview_document_reference(doc_ref)
                    msg_text = self.html_to_whatsapp_text(self.current_preview_html)
                else:
                    if doc is None:
                        doc = self.build_domain_document(None, for_preview=True)
                    ctx = DocumentContextBuilder(RemoteConfigurationRepository()).build(doc)
                    msg_text = get_document_service_client().render_whatsapp_text(ctx)

                clipboard = QApplication.clipboard()
                clipboard.setText(msg_text)
                default_prefix = str(get_messaging_service_client().load_settings().get("default_country_prefix") or "39")
            except Exception as e:
                QMessageBox.warning(
                    self,
                    self.tr("Warning"),
                    self.tr("Could not open messaging client: {error}").format(error=str(e)),
                )
                return
            session_factory = None
        else:
            from features.quotes.persistence.models import DocumentModel

            session = get_session()
            try:
                provider = get_messaging_registry().get(provider_id)
                if not provider:
                    raise UnknownMessagingProviderError(f"Unknown messaging provider: {provider_id}")

                doc_model = session.get(DocumentModel, self.loaded_document_id)
                doc_ref = (
                    doc_model.document_hash_id
                    if doc_model and doc_model.document_hash_id
                    else f"#{self.loaded_document_id}"
                )

                repo = SQLAlchemyDocumentRepository(session)
                config = SQLAlchemyConfigurationRepository(session)

                if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
                    self.sync_live_preview_html()
                    self.patch_preview_document_reference(doc_ref)
                    msg_text = self.html_to_whatsapp_text(self.current_preview_html)
                else:
                    doc = repo.get_by_id(self.loaded_document_id)
                    if not doc:
                        doc = self.build_domain_document(session, for_preview=True)
                    renderer = DocumentRenderingService(config)
                    msg_text = renderer.render_whatsapp(doc)

                clipboard = QApplication.clipboard()
                clipboard.setText(msg_text)

                default_prefix = str(get_messaging_service_client().load_settings().get("default_country_prefix") or "39")
            except Exception as e:
                session.rollback()
                QMessageBox.warning(
                    self,
                    self.tr("Warning"),
                    self.tr("Could not open messaging client: {error}").format(error=str(e)),
                )
                return
            finally:
                session.close()
            session_factory = get_session

        dlg = create_messaging_send_dialog(
            provider=provider,
            raw_recipient=raw_recipient,
            message_text=msg_text,
            default_prefix=default_prefix,
            doc_reference=doc_ref,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_val = dlg.recipient_input.text().strip()
            updated_phone = None
            if new_val and new_val != raw_recipient and not new_val.startswith("@"):
                prev_b = self.phone_edit.blockSignals(True)
                try:
                    self.phone_edit.setText(new_val)
                finally:
                    self.phone_edit.blockSignals(prev_b)
                updated_phone = new_val

            record_document_dispatch_safely(
                self,
                session_factory,
                self.loaded_document_id,
                channel=provider_id,
                updated_phone=updated_phone,
                on_success=self._notify_dashboard_refresh,
                error_title=self.tr("Warning"),
                error_prefix=self.tr("Could not update messaging dispatch status: "),
            )

    def send_preview_to_whatsapp(self) -> None:
        """Invia o notifica anteprima a whatsapp (`send_preview_to_whatsapp`) di `GeneratorExportMixin`."""
        self.send_preview_to_messaging("whatsapp")

    def send_preview_to_telegram(self) -> None:
        """Invia o notifica anteprima a Telegram (`send_preview_to_telegram`) di `GeneratorExportMixin`."""
        self.send_preview_to_messaging("telegram")
