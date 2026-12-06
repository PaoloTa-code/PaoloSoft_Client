"""Modulo `features/quotes/ui/generator/payment_controller.py` dedicato a pagamento controller (del modulo Preventivi e Conferme)."""
import datetime
import logging
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox

logger = logging.getLogger(__name__)

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.service_ports import get_payments_service_client
from core.ui_ports import create_payment_link_dialog
from services.contracts.payments import (
    DEFAULT_LEGACY_PAYMENT_DESCRIPTION_TEMPLATE,
    PaymentLinkQuery,
    PaymentStatus,
    PaymentStatusQuery,
    format_payment_reference_template,
)


class GeneratorPaymentMixin:
    """Mixin funzionale `GeneratorPaymentMixin` per la gestione di generatore pagamento mixin (del modulo Preventivi e Conferme).
    """

    @staticmethod
    def _resolve_active_gateway_name() -> str:
        """Individua e risolve attivo gateway di pagamento nome (`_resolve_active_gateway_name`) di `GeneratorPaymentMixin`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return get_payments_service_client().get_active_provider_display_name()

    def _update_payment_link_visibility(self) -> None:
        """Aggiorna e sincronizza pagamento link visibility (`_update_payment_link_visibility`) di `GeneratorPaymentMixin`.
        """
        if hasattr(self, "payment_link_group"):
            is_quote = self.current_mode.kind.value == "Q"
            self.payment_link_group.setVisible(is_quote)
            if not is_quote:
                if hasattr(self, "payment_link_check"):
                    prev_b = self.payment_link_check.blockSignals(True)
                    self.payment_link_check.setChecked(False)
                    self.payment_link_check.blockSignals(prev_b)
                if hasattr(self, "payment_link_container"):
                    self.payment_link_container.setVisible(False)

    def _load_system_settings_for_payments(self):
        """Recupera le impostazioni di sistema da cache HTTP o DB locale (`_load_system_settings_for_payments`).

        Returns:
            Any: Oggetto o DTO `SystemSettings` corrente, oppure `None`.
        """
        if is_http_thin_client():
            return CatalogHttpCache.get_system_settings()
        from core.db.engine import get_session
        from features.quotes.persistence.models import SystemSettings

        session = get_session()
        try:
            return session.query(SystemSettings).first()
        finally:
            session.close()

    def _init_payment_link_defaults(self) -> None:
        """Avvia, configura o prepara pagamento link valori predefiniti (`_init_payment_link_defaults`) di `GeneratorPaymentMixin`.
        """
        settings = self._load_system_settings_for_payments()
        if settings:
            def_enabled = bool(getattr(settings, "payment_link_enabled_by_default", False))
            self.payment_link_check.setChecked(def_enabled)
            self.payment_link_container.setVisible(def_enabled)
            def_tgt = (getattr(settings, "payment_link_default_target", "total") or "total").strip().lower()
            idx = self.payment_link_target_combo.findData(def_tgt)
            if idx >= 0:
                self.payment_link_target_combo.setCurrentIndex(idx)

    def _on_payment_link_toggled(self, checked: bool) -> None:
        """Gestisce l'evento o il callback relativo a pagamento link toggled (`_on_payment_link_toggled`) di `GeneratorPaymentMixin`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        self.mark_dirty()
        self.payment_link_container.setVisible(checked)
        if checked:
            if not self.payment_link_ref_edit.text().strip():
                prev_b = self.payment_link_ref_edit.blockSignals(True)
                self.payment_link_ref_edit.setText(self._get_default_payment_reference())
                self.payment_link_ref_edit.blockSignals(prev_b)
            if self.payment_link_amount_spin.value() <= 0.0 or self.payment_link_target_combo.currentData() == "total":
                self._update_payment_link_amount_from_target()
        if hasattr(self, "_sync_payment_link_to_preview"):
            self._sync_payment_link_to_preview()
        else:
            self.update_preview()

    def _on_payment_link_data_changed(self, *_args) -> None:
        """Gestisce le modifiche a URL o importo del link di pagamento sincronizzando anche l'anteprima manuale (`_on_payment_link_data_changed`).

        Args:
            *_args: Argomenti opzionali inoltrati dai segnali Qt.
        """
        if getattr(self, "is_loading", False):
            return
        self.mark_dirty()
        if hasattr(self, "_sync_payment_link_to_preview"):
            self._sync_payment_link_to_preview()
        else:
            self.schedule_preview_update()

    def _on_payment_link_target_changed(self, idx: int) -> None:
        """Gestisce l'evento o il callback relativo a pagamento link destinazione / target modificato (`_on_payment_link_target_changed`) di `GeneratorPaymentMixin`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
        """
        self.mark_dirty()
        self._update_payment_link_amount_from_target()

    def _calculate_current_grand_total(self) -> float:
        """Calcola corrente grand totale (`_calculate_current_grand_total`) di `GeneratorPaymentMixin`.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if is_http_thin_client():
            try:
                doc = self.build_domain_document(None, for_preview=True)
                return getattr(doc, "grand_total", 0.0) or 0.0
            except Exception:
                return 0.0

        from core.db.engine import get_session

        session = get_session()
        try:
            doc = self.build_domain_document(session, for_preview=True)
            return getattr(doc, "grand_total", 0.0) or 0.0
        except Exception:
            return 0.0
        finally:
            session.close()

    def _update_payment_link_amount_from_target(self) -> None:
        """Aggiorna e sincronizza pagamento link importo da destinazione / target (`_update_payment_link_amount_from_target`) di `GeneratorPaymentMixin`.
        """
        target_mode = self.payment_link_target_combo.currentData()
        if target_mode == "caparra":
            val = self.caparra_spin.value()
            if val > 0:
                self.payment_link_amount_spin.setValue(val)
            else:
                grand_tot = self._calculate_current_grand_total()
                self.payment_link_amount_spin.setValue(round(grand_tot * 0.3, 2) if grand_tot > 0 else 0.0)
        elif target_mode == "total":
            grand_tot = self._calculate_current_grand_total()
            self.payment_link_amount_spin.setValue(grand_tot)

    def _resolve_first_room_pms_code(self, room_type_id) -> str:
        """Recupera il codice PMS (`pms_room_code`) della tipologia camera selezionata se disponibile (`_resolve_first_room_pms_code`).

        Args:
            room_type_id: Identificativo numerico `RoomType.id` selezionato nella prima riga camera.

        Returns:
            str: Codice PMS configurato (es. `'DLX_MAT'`, `'STD_MAT'`) oppure stringa vuota.
        """
        if not room_type_id:
            return ""
        try:
            if is_http_thin_client():
                rt = next(
                    (i for i in CatalogHttpCache.get_items("room_types") if i.id == room_type_id),
                    None,
                )
                return str(getattr(rt, "pms_room_code", "") or "").strip() if rt else ""
            from core.db.engine import get_session
            from features.quotes.persistence.models import RoomType

            session = get_session()
            try:
                rt = session.get(RoomType, room_type_id)
                return str(getattr(rt, "pms_room_code", "") or "").strip() if rt else ""
            finally:
                session.close()
        except Exception:
            return ""

    def _get_default_payment_reference(self) -> str:
        """Recupera e restituisce predefinito pagamento riferimento (`_get_default_payment_reference`) di `GeneratorPaymentMixin`.

        Compila il modello configurato nelle impostazioni del gateway supportando tutti i
        segnaposto puliti senza caratteri speciali (`{room_code}`, `{stay_range}`,
        `{check_in_day}`, `{check_out_day}`, `{check_out_month}`, `{last_name}`, ecc.)
        oltre ai segnaposto classici per retrocompatibilità.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        first_name = self.first_name.text().strip()
        last_name = self.last_name.text().strip()
        guest_name = f"{first_name} {last_name}".strip() or "Ospite"
        cin_date = self.check_in.date()
        cout_date = self.check_out.date()
        room_name = "Camera"
        pms_room_code = ""
        if self.room_inputs and hasattr(self.room_inputs[0], "room_combo"):
            room_combo = self.room_inputs[0].room_combo
            room_name = room_combo.currentText().strip() or "Camera"
            pms_room_code = self._resolve_first_room_pms_code(room_combo.currentData())
        quote_ref = str(getattr(self, "source_quote_hash", "") or "").strip()
        try:
            settings = self._load_system_settings_for_payments()
            template = (
                getattr(settings, "payment_link_default_description_template", None)
                or getattr(settings, "teya_default_description_template", None)
                or DEFAULT_LEGACY_PAYMENT_DESCRIPTION_TEMPLATE
            )
            return format_payment_reference_template(
                template,
                room_name=room_name,
                pms_room_code=pms_room_code,
                check_in=cin_date,
                check_out=cout_date,
                guest_name=guest_name,
                first_name=first_name,
                last_name=last_name,
                quote_ref=quote_ref,
            )
        except Exception:
            cin_s = cin_date.toString("dd/MM/yyyy")
            cout_s = cout_date.toString("dd/MM/yyyy")
            return f"Soggiorno in {room_name} dal {cin_s} al {cout_s}, {guest_name}"

    def _on_copy_payment_link_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a copia pagamento link cliccato (`_on_copy_payment_link_clicked`) di `GeneratorPaymentMixin`.
        """
        url = self.payment_link_url_edit.text().strip()
        if url:
            clipboard = QApplication.clipboard()
            if clipboard is not None:
                clipboard.setText(url)
            QMessageBox.information(
                self,
                self.tr("Copiato"),
                self.tr("Link di pagamento copiato negli appunti!"),
            )
        else:
            QMessageBox.warning(
                self,
                self.tr("Attenzione"),
                self.tr("Nessun link di pagamento presente da copiare."),
            )

    def _on_clear_payment_link_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a azzeramento pagamento link cliccato (`_on_clear_payment_link_clicked`) di `GeneratorPaymentMixin`.
        """
        self.mark_dirty()
        self._last_payment_verification = None
        self.payment_link_url_edit.clear()
        self.payment_link_worker_status_lbl.clear()
        if hasattr(self, "_sync_payment_link_to_preview"):
            self._sync_payment_link_to_preview()
        else:
            self.update_preview()

    def _on_generate_payment_link_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a generazione pagamento link cliccato (`_on_generate_payment_link_clicked`) di `GeneratorPaymentMixin`.
        """
        if self.payment_link_target_combo.currentData() == "total" and self.payment_link_amount_spin.value() <= 0.0:
            self._update_payment_link_amount_from_target()

        amount = self.payment_link_amount_spin.value()
        if amount <= 0:
            QMessageBox.warning(
                self,
                self.tr("Importo Non Valido"),
                self.tr("L'importo del link di pagamento deve essere maggiore di zero."),
            )
            return

        ref_text = self.payment_link_ref_edit.text().strip()
        if not ref_text:
            ref_text = self._get_default_payment_reference()
            self.payment_link_ref_edit.setText(ref_text)

        expires_at = None
        if hasattr(self, "exp_group") and self.exp_group.isChecked():
            try:
                expires_at = datetime.datetime.combine(
                    self.exp_date.date().toPyDate(),
                    self.exp_time.time().toPyTime(),
                )
            except Exception as exc:
                logger.debug("Invalid offer expiration widgets state ignored: %s", exc)

        if expires_at is not None and expires_at <= datetime.datetime.now():
            QMessageBox.warning(
                self,
                self.tr("Data di Scadenza nel Passato"),
                self.tr(
                    "La data e l'ora di validità dell'offerta impostate ({exp}) sono nel passato.\n\n"
                    "Per generare il link di pagamento, imposta una data di scadenza futura "
                    "nella sezione 'Validità Offerta' oppure deseleziona la scadenza."
                ).format(exp=expires_at.strftime("%d/%m/%Y %H:%M")),
            )
            return

        gateway_name = self._resolve_active_gateway_name()

        query = PaymentLinkQuery(
            amount=amount,
            reference_text=ref_text,
            expires_at=expires_at,
            quote_ref=getattr(self, "source_quote_hash", "") or "",
            guest_name=f"{self.first_name.text()} {self.last_name.text()}".strip(),
            customer_email=self.email_edit.text().strip(),
            customer_phone=self.phone_edit.text().strip(),
        )

        dialog = create_payment_link_dialog(
            mode="generate",
            query=query,
            gateway_name=gateway_name,
            initial_headless=True,
            parent=self,
            dialog_cls=getattr(self, "_payment_dialog_class", None),
        )
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.generated_result and dialog.generated_result.payment_url:
            self._on_payment_link_worker_finished(dialog.generated_result)
            if hasattr(dialog, "ref_edit") and dialog.ref_edit.text().strip():
                self.payment_link_ref_edit.setText(dialog.ref_edit.text().strip())

    def _on_payment_link_worker_finished(self, result) -> None:
        """Gestisce l'evento o il callback relativo a pagamento link thread worker completato (`_on_payment_link_worker_finished`) di `GeneratorPaymentMixin`.

        Args:
            result: Parametro relativo a risultato (`result`).
        """
        self._payment_worker = None
        if hasattr(self, "generate_payment_link_btn"):
            self.generate_payment_link_btn.setEnabled(True)

        gateway_name = self._resolve_active_gateway_name()

        if result.success and result.payment_url:
            if hasattr(self, "payment_link_check") and not self.payment_link_check.isChecked():
                prev_pl = self.payment_link_check.blockSignals(True)
                self.payment_link_check.setChecked(True)
                self.payment_link_check.blockSignals(prev_pl)
                if hasattr(self, "payment_link_container"):
                    self.payment_link_container.setVisible(True)
            prev_url_b = self.payment_link_url_edit.blockSignals(True)
            self.payment_link_url_edit.setText(result.payment_url)
            self.payment_link_url_edit.blockSignals(prev_url_b)
            self.payment_link_worker_status_lbl.setText(self.tr("✅ Link generato con successo!"))
            self.mark_dirty()
            if hasattr(self, "_sync_payment_link_to_preview"):
                self._sync_payment_link_to_preview()
            else:
                self.update_preview()
            msg = (
                self.tr("Link di pagamento {gateway} creato con successo:\n\n").format(gateway=gateway_name)
                + result.payment_url
                + self.tr("\n\nÈ stato inserito nel preventivo.")
            )
            QMessageBox.information(
                self,
                self.tr("Link di Pagamento Generato"),
                msg,
            )
        else:
            self.payment_link_worker_status_lbl.setText(self.tr("❌ Errore generazione"))
            err_msg = result.error_message or self.tr("Errore sconosciuto")
            msg = (
                self.tr("Impossibile generare il link di pagamento ({gateway}):\n\n").format(gateway=gateway_name)
                + err_msg
                + self.tr("\n\nVerifica le credenziali del gateway in Impostazioni.")
            )
            QMessageBox.warning(
                self,
                self.tr("Errore Gateway {gateway}").format(gateway=gateway_name),
                msg,
            )

    def _on_check_payment_status_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a verifica pagamento stato cliccato (`_on_check_payment_status_clicked`) di `GeneratorPaymentMixin`.
        """
        url = self.payment_link_url_edit.text().strip()
        if not url:
            QMessageBox.information(
                self,
                self.tr("Verifica Pagamento"),
                self.tr("Nessun link di pagamento presente in questo preventivo da verificare."),
            )
            return

        ref_text = self.payment_link_ref_edit.text().strip()
        amount = self.payment_link_amount_spin.value()
        guest_name = f"{self.first_name.text()} {self.last_name.text()}".strip()

        gateway_name = self._resolve_active_gateway_name()

        query = PaymentStatusQuery(
            payment_url=url,
            reference_text=ref_text,
            amount=amount if amount > 0 else None,
            guest_name=guest_name,
            quote_ref=getattr(self, "source_quote_hash", "") or "",
        )

        dialog = create_payment_link_dialog(
            mode="verify",
            status_query=query,
            gateway_name=gateway_name,
            initial_headless=True,
            parent=self,
            dialog_cls=getattr(self, "_payment_dialog_class", None),
        )
        dialog_code = dialog.exec()
        if dialog.status_result is not None:
            self._on_payment_status_worker_finished(
                dialog.status_result,
                applied_from_dialog=(dialog_code == QDialog.DialogCode.Accepted),
            )

    def _on_payment_status_worker_finished(self, result, applied_from_dialog: bool = False) -> None:
        """Gestisce l'evento o il callback relativo a pagamento stato thread worker completato (`_on_payment_status_worker_finished`) di `GeneratorPaymentMixin`.

        Args:
            result: Parametro relativo a risultato (`result`).
            applied_from_dialog (bool): Parametro relativo a applied da finestra di dialogo (`applied_from_dialog`).
        """
        self._payment_status_worker = None
        if hasattr(self, "check_payment_status_btn"):
            self.check_payment_status_btn.setEnabled(True)

        gateway_name = self._resolve_active_gateway_name()

        if result.status == PaymentStatus.PAID:
            now_dt = datetime.datetime.now()
            ver_dt_str = now_dt.strftime("%d/%m/%Y alle %H:%M")
            paid_amt = result.paid_amount if (result.paid_amount is not None and result.paid_amount > 0) else self.payment_link_amount_spin.value()
            card_circuit = getattr(result, "card_circuit", None) or ""
            card_last4 = getattr(result, "card_last4", None) or ""

            # Check if there is an amount difference between gateway and document
            expected_link_amt = self.payment_link_amount_spin.value()
            is_conf = getattr(getattr(self, "current_mode", None), "is_confirmation", False)
            expected_caparra = self.caparra_spin.value() if (hasattr(self, "caparra_spin") and is_conf) else expected_link_amt
            expected_doc_amt = expected_caparra if is_conf else expected_link_amt
            is_diff = bool(paid_amt > 0 and expected_doc_amt > 0 and abs(paid_amt - expected_doc_amt) > 0.01)

            should_update_amount = False
            if is_diff:
                diff = paid_amt - expected_doc_amt
                diff_sign = f"+{diff:.2f}" if diff > 0 else f"{diff:.2f}"
                circuit_line = f"• Circuito carta: {card_circuit}\n" if card_circuit else ""
                diff_prompt = (
                    self.tr("✅ PAGAMENTO RICEVUTO ({gateway})!\n\n").format(gateway=gateway_name)
                    + self.tr("⚠️ ATTENZIONE: L'importo pagato sul gateway è DIVERSO da quello previsto nel documento.\n\n")
                    + self.tr("• Importo pagato su {gateway}: € {paid:.2f}\n").format(gateway=gateway_name, paid=paid_amt)
                    + self.tr("• Importo previsto nel documento: € {expected:.2f}\n").format(expected=expected_doc_amt)
                    + self.tr("• Differenza: € {diff}\n").format(diff=diff_sign)
                    + circuit_line
                    + (self.tr("• Data transazione: ") + str(result.paid_at) + "\n" if result.paid_at else "")
                    + self.tr("\nDesideri aggiornare automaticamente l'importo della caparra confirmatoria versata (e del link) a € {paid:.2f}?").format(paid=paid_amt)
                )
                if applied_from_dialog:
                    should_update_amount = True
                    QMessageBox.information(
                        self,
                        self.tr("Importo Pagamento Aggiornato"),
                        self.tr(
                            "✅ Pagamento verificato con importo differente su {gateway}.\n\n"
                            "L'importo del documento è stato aggiornato a € {paid:.2f} (Differenza: € {diff})."
                        ).format(gateway=gateway_name, paid=paid_amt, diff=diff_sign),
                    )
                else:
                    reply = QMessageBox.question(
                        self,
                        self.tr("Importo Pagamento Differente"),
                        diff_prompt,
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.Yes,
                    )
                    should_update_amount = (reply == QMessageBox.StandardButton.Yes)
            else:
                should_update_amount = True

            self._last_payment_verification = {
                "status": result.status,
                "verified_at": now_dt,
                "verified_at_str": ver_dt_str,
                "paid_at": result.paid_at,
                "paid_amount": paid_amt,
                "card_circuit": card_circuit,
                "card_last4": card_last4,
                "gateway_name": gateway_name,
            }

            # Persist verification details into decoupled store via PaymentsServiceClient for PMS integration
            try:
                doc_hash = getattr(self, "source_quote_hash", "") or ""
                if hasattr(self, "current_mode") and getattr(self.current_mode, "is_confirmation", False):
                    doc_hash = getattr(self, "loaded_document_hash", "") or getattr(self, "source_quote_hash", "") or ""
                url = self.payment_link_url_edit.text().strip()
                status_val = result.status.value if hasattr(result.status, "value") else str(result.status)
                get_payments_service_client().save_verification(
                    document_hash=doc_hash,
                    payment_url=url,
                    status=status_val,
                    card_circuit=card_circuit or None,
                    card_last4=card_last4 or None,
                    paid_amount=paid_amt,
                    transaction_id=getattr(result, "transaction_id", None),
                    paid_at=str(result.paid_at) if result.paid_at else None,
                    verified_at_str=ver_dt_str,
                    gateway_name=gateway_name,
                )
            except Exception as exc:
                logger.warning("Unable to persist payment verification details: %s", exc)

            circuit_lbl = f" ({card_circuit})" if card_circuit else ""
            diff_tag = f" [€ {paid_amt:.2f}]" if is_diff else ""
            self.payment_link_worker_status_lbl.setText(
                self.tr("✅ Pagamento APPROVATO{circuit}{diff}! (Verificato il {dt})").format(
                    circuit=circuit_lbl, diff=diff_tag, dt=ver_dt_str
                )
            )

            # Update link amount spinbox and caparra_spin if user confirmed
            if should_update_amount:
                if paid_amt and paid_amt > 0:
                    prev_p = self.payment_link_amount_spin.blockSignals(True)
                    self.payment_link_amount_spin.setValue(paid_amt)
                    self.payment_link_amount_spin.blockSignals(prev_p)

                    if hasattr(self, "caparra_spin") and is_conf:
                        prev_c = self.caparra_spin.blockSignals(True)
                        self.caparra_spin.setValue(paid_amt)
                        self.caparra_spin.blockSignals(prev_c)

                    self.mark_dirty()

            # If current document is already a Confirmation (or has payment_text_edit),
            # enrich the 'Metodi di pagamento' Payment Text with circuit and verification timestamp
            if hasattr(self, "payment_text_edit") and is_conf:
                cur_text = self.payment_text_edit.toPlainText().strip()
                ver_tag = f"(Verificato il {ver_dt_str})"
                circuit_phrase = f" con carta {card_circuit}" if card_circuit else ""
                if ver_tag not in cur_text:
                    new_text = f"{cur_text} {ver_tag}".strip() if cur_text else f"Il pagamento è stato completato tramite Link Sicuro{circuit_phrase} {ver_tag}"
                    prev_b = self.payment_text_edit.blockSignals(True)
                    self.payment_text_edit.setPlainText(new_text)
                    self.payment_text_edit.blockSignals(prev_b)
                    self.mark_dirty()
                    self.update_preview()

            if not is_diff:
                amt_str = f"{result.paid_amount:.2f} €" if result.paid_amount else ""
                circuit_str = (self.tr("Circuito carta: ") + card_circuit + "\n") if card_circuit else ""
                msg = (
                    self.tr("✅ PAGAMENTO APPROVATO ({gateway})!\n\n").format(gateway=gateway_name)
                    + (self.tr("Importo: ") + amt_str + "\n" if amt_str else "")
                    + circuit_str
                    + (self.tr("Data transazione: ") + str(result.paid_at) + "\n" if result.paid_at else "")
                    + (self.tr("Verificato il: ") + ver_dt_str + "\n\n")
                    + self.tr("Stato: Pagamento approvato\n\n")
                    + self.tr("Il cliente ha pagato con successo. Puoi procedere con la Conferma.")
                )
                QMessageBox.information(
                    self,
                    self.tr("Pagamento Confermato"),
                    msg,
                )
        elif result.status == PaymentStatus.PENDING:
            self.payment_link_worker_status_lbl.setText(self.tr("🟡 In attesa di pagamento"))
            QMessageBox.information(
                self,
                self.tr("Stato Pagamento"),
                self.tr("🟡 IN ATTESA DI PAGAMENTO\n\n")
                + self.tr("Il link risulta ancora attivo ma il cliente non ha ancora completato la transazione ({gateway}).").format(gateway=gateway_name),
            )
        elif result.status == PaymentStatus.EXPIRED:
            self.payment_link_worker_status_lbl.setText(self.tr("🔴 Link scaduto"))
            QMessageBox.warning(
                self,
                self.tr("Stato Pagamento"),
                self.tr("🔴 LINK SCADUTO\n\n")
                + self.tr("Il termine di validità del link di pagamento è scaduto ({gateway}).").format(gateway=gateway_name),
            )
        else:
            self.payment_link_worker_status_lbl.setText(self.tr("❌ Verifica fallita"))
            err_msg = result.error_message or self.tr("Nessuna informazione disponibile")
            QMessageBox.warning(
                self,
                self.tr("Stato Pagamento"),
                self.tr("Impossibile verificare lo stato del pagamento ({gateway}):\n\n").format(gateway=gateway_name)
                + err_msg,
            )
