"""Modulo `features/breakfast/ui/breakfast_dialog.py` dedicato a colazioni finestra di dialogo (del modulo Report Colazioni)."""
from __future__ import annotations

import logging
import os
import re
from datetime import date, timedelta
from typing import Any, Optional

from PyQt6.QtCore import QDate, QObject
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from features.breakfast import (
    BreakfastDayReport,
    BreakfastPdfGenerator,
    BreakfastRoomItem,
    BreakfastWeeklyExcelManager,
    build_breakfast_pms_charges,
    build_breakfast_pms_removal_candidates,
    extract_breakfast_report,
    get_breakfast_adult_price,
    get_breakfast_box_price,
    get_breakfast_child_price,
    get_breakfast_email_recipients,
    get_breakfast_excel_path,
    get_breakfast_min_adult_age,
    get_breakfast_min_child_age,
    get_breakfast_room_service_price,
    get_breakfast_weekly_summary_recipients,
    set_breakfast_excel_path,
)
from features.breakfast.config import (
    get_breakfast_whatsapp_recipients,
    load_breakfast_settings,
)
from features.breakfast.report_runner import BreakfastReportRunner
from features.breakfast.ui.breakfast_history_widget import BreakfastHistoryWidget
from features.breakfast.ui.breakfast_table_presenter import (
    append_room_row as _append_table_room_row,
    build_report_from_table as _build_table_report,
    build_table_headers as _build_table_headers,
    format_price_tag as _format_price_tag_helper,
    persist_manual_breakfast_baseline_and_ledger as _persist_baseline_impl,
    recalculate_row as _recalculate_table_row,
    resolve_widget_row as _resolve_table_widget_row,
    row_breakfast_pax as _row_table_breakfast_pax,
    row_rs_widgets as _row_table_rs_widgets,
    update_summary_labels as _update_table_summary_labels,
)
from services.contracts.pms import PmsBillChargesBatchResult
from core.service_ports import (
    get_core_service_client,
    get_document_service_client,
    get_email_service_client,
    get_pms_service_client,
)
from core.paths import app_dir
from core.property_profile import get_property_profile
from core.ui_ports import (
    apply_button_style,
    create_background_task,
    create_email_send_dialog,
    create_messaging_send_dialog,
)
from services.email import (
    compose_html_with_signature,
    strip_signature_from_html,
)
from microservices.clients.messaging_client import MessagingServiceClient
from services.whatsapp import (
    WhatsAppProvider,
    format_phone_display,
    parse_and_validate_whatsapp_recipients,
)

ReportDispatchStore = None


def _get_report_dispatch_store():
    """Restituisce l'eventuale store sostitutivo iniettato nei test (`_get_report_dispatch_store`).

    Returns:
        Any: Eventuale mock iniettato oppure `None` nel Thin Client HTTP.
    """
    return ReportDispatchStore


def get_hotel_name(default: str = "") -> str:
    """Restituisce il nome struttura dalla cache HTTP di sistema (`get_hotel_name`).

    Args:
        default (str): Valore di fallback se il nome hotel non è configurato.

    Returns:
        str: Nome dell'hotel configurato oppure `default`.
    """
    try:
        from api_sdk.remote_catalogs import CatalogHttpCache

        name = (CatalogHttpCache.get_system_settings().hotel_name or "").strip()
        return name or default
    except Exception:
        return default

logger = logging.getLogger(__name__)


def _persist_manual_breakfast_baseline_and_ledger(
    rep: BreakfastDayReport,
    *,
    channel: str,
    recipients: str = "",
    adult_price: Optional[float] = None,
    child_price: Optional[float] = None,
    box_price: Optional[float] = None,
    room_service_price: Optional[float] = None,
    record_dispatch: bool = True,
) -> None:
    """Salva in modo persistente manuale colazioni baseline e registro giornaliero colazioni (`_persist_manual_breakfast_baseline_and_ledger`) (del modulo Report Colazioni).

    Args:
        rep (BreakfastDayReport): Parametro relativo a rep (`rep`).
        channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
        recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
        adult_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (Optional[float]): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
        record_dispatch (bool): Se `True`, aggiorna anche la baseline di invio in `report_dispatches`.
    """
    _persist_baseline_impl(
        rep,
        channel=channel,
        recipients=recipients,
        adult_price=adult_price,
        child_price=child_price,
        box_price=box_price,
        room_service_price=room_service_price,
        core_client_factory=get_core_service_client,
        dispatch_store=_get_report_dispatch_store(),
        record_dispatch=record_dispatch,
    )


class BreakfastEmailSendDialog(QObject):
    """Finestra di dialogo modale PyQt6 `BreakfastEmailSendDialog` per la gestione di colazioni email invio finestra di dialogo (del modulo Report Colazioni).

    Attributes:
        _last_signature_id (Optional[int]): Identificativo univoco relativo a ultimo firma email (`_last_signature_id`).
        report: Oggetto di dominio contenente i dati elaborati del report giornaliero.
        pdf_path: Percorso sul filesystem per PDF percorso (`pdf_path`).
        hotel_name: Denominazione della struttura alberghiera.
        _adult_price: Importo o valore economico per adulto prezzo (`_adult_price`).
        _child_price: Importo o valore economico per bambino prezzo (`_child_price`).
        _box_price: Importo o valore economico per Breakfast Box prezzo (`_box_price`).
        _room_service_price: Importo o valore economico per camera servizio prezzo (`_room_service_price`).
        _dialog: Parametro relativo a finestra di dialogo (`_dialog`).
        recipients_edit: Parametro relativo a destinatari campo di modifica (`recipients_edit`).
        subject_edit: Parametro relativo a oggetto dell'email campo di modifica (`subject_edit`).
        preview_btn: Parametro relativo a anteprima pulsante (`preview_btn`).
    """

    _last_signature_id: Optional[int] = None
    _strip_signature_from_html = staticmethod(strip_signature_from_html)
    _compose_html_with_signature = staticmethod(compose_html_with_signature)

    def __init__(
        self,
        report: BreakfastDayReport,
        pdf_path: str,
        hotel_name: Optional[str] = None,
        parent=None,
        *,
        adult_price: Optional[float] = None,
        child_price: Optional[float] = None,
        box_price: Optional[float] = None,
        room_service_price: Optional[float] = None,
    ) -> None:
        """Inizializza una nuova istanza di `BreakfastEmailSendDialog` configurando lo stato interno e le dipendenze.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            pdf_path (str): Percorso sul filesystem per PDF percorso (`pdf_path`).
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
            adult_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (Optional[float]): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
        """
        super().__init__(parent)
        profile = get_property_profile()
        resolved_hotel_name = hotel_name or profile.short_hotel_name
        self.report = report
        self.pdf_path = pdf_path
        self.hotel_name = resolved_hotel_name
        self._adult_price = adult_price
        self._child_price = child_price
        self._box_price = box_price
        self._room_service_price = room_service_price

        day_names = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
        w_name = day_names[report.service_date.weekday()]
        subject = f"Report Colazioni per il giorno {w_name} {report.service_date.strftime('%d/%m/%Y')}"

        self._dialog = create_email_send_dialog(
            raw_email=get_breakfast_email_recipients(),
            config=None,
            parent=parent,
            initial_subject=subject,
            attachments=[pdf_path] if pdf_path else [],
            enable_inbox_reply=False,
            editable_plain_mode=True,
            plain_body=report.format_email_body(hotel_name=resolved_hotel_name),
            allow_multiple_recipients=True,
            remember_last_signature=False,
            window_title=self.tr("Invia Report Colazioni via Email"),
            subtitle_text=self.tr("Invia il report PDF delle colazioni a ristorante e direzione."),
            recipient_label=self.tr("<b>Destinatari (separati da virgola o punto e virgola):</b>"),
            recipient_placeholder=profile.restaurant_email_placeholder,
            config_provider=lambda: get_email_service_client().load_email_config(
                default_sender_name=resolved_hotel_name
            ),
        )

        # Restore and persist operator signature choice across breakfast sends
        saved_sig_id = type(self)._last_signature_id
        combo = getattr(self._dialog, "signature_combo", None)
        if combo is not None:
            if saved_sig_id is not None:
                idx = combo.findData(saved_sig_id)
                if idx >= 0:
                    combo.setCurrentIndex(idx)
            combo.currentIndexChanged.connect(self._on_breakfast_signature_changed)

        # Backward-compatible widget aliases expected by existing callers/tests
        self.recipients_edit = self._dialog.email_input
        self.subject_edit = self._dialog.subject_input
        self.preview_btn = self._dialog.preview_email_btn

    def _on_breakfast_signature_changed(self, _idx: int) -> None:
        """Gestisce l'evento o il callback relativo a colazioni firma email modificato (`_on_breakfast_signature_changed`) di `BreakfastEmailSendDialog`.

        Args:
            _idx (int): Valore numerico o indice per idx (`_idx`).
        """
        combo = getattr(self._dialog, "signature_combo", None)
        if combo is not None:
            type(self)._last_signature_id = combo.currentData()

    @property
    def _custom_html(self) -> Optional[str]:
        """Esegue l'operazione di personalizzato HTML (`_custom_html`) di `BreakfastEmailSendDialog`.

        Returns:
            Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self._dialog.current_html if self._dialog._manual_preview_override else None

    @_custom_html.setter
    def _custom_html(self, value: Optional[str]) -> None:
        """Esegue l'operazione di personalizzato HTML (`_custom_html`) di `BreakfastEmailSendDialog`.

        Args:
            value (Optional[str]): Valore da assegnare, convertire o validare.
        """
        if value:
            self._dialog.current_html = value
            self._dialog._manual_preview_override = True
        else:
            self._dialog._manual_preview_override = False

    def exec(self) -> int:
        """Esegue l'operazione di esecuzione (`exec`) di `BreakfastEmailSendDialog`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        res = self._dialog.exec()
        if res == QDialog.DialogCode.Accepted:
            _persist_manual_breakfast_baseline_and_ledger(
                self.report,
                channel="email",
                recipients=self.recipients_edit.text().strip(),
                adult_price=self._adult_price,
                child_price=self._child_price,
                box_price=self._box_price,
                room_service_price=self._room_service_price,
            )
        return res

    def __getattr__(self, name: str):
        """Risolve dinamicamente l'accesso agli attributi delegati o caricati in modo lazy di `BreakfastEmailSendDialog`.

        Args:
            name (str): Parametro relativo a nome (`name`).

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        return getattr(self._dialog, name)


class BreakfastMultiChannelSendDialog(QDialog):
    """Finestra di dialogo PyQt6 `BreakfastMultiChannelSendDialog` per inviare il Report Colazioni PDF contemporaneamente via Email e a 1, 2, 3 o più contatti WhatsApp.

    Attributes:
        _run_async (bool): Se `True`, esegue l'invio multicanale in thread secondario.
        report (BreakfastDayReport): Report giornaliero delle colazioni (con eventuale forecast 7 giorni).
        pdf_path (str): Percorso del file PDF allegato a entrambi i canali.
        hotel_name (str): Nome della struttura alberghiera.
        email_cb (QCheckBox): Casella di attivazione canale Email.
        whatsapp_cb (QCheckBox): Casella di attivazione canale WhatsApp.
        email_input (QLineEdit): Campo destinatari email (separati da virgola/punto e virgola).
        whatsapp_input (QLineEdit): Campo destinatari WhatsApp (separati da virgola/punto e virgola, nessun limite).
        wa_status_lbl (QLabel): Etichetta di validazione live dei contatti WhatsApp.
        subject_input (QLineEdit): Campo oggetto email.
        email_body_edit (QTextEdit): Corpo testo email.
        whatsapp_body_edit (QTextEdit): Didascalia messaggio WhatsApp.
        send_btn (QPushButton): Pulsante di invio multicanale.
    """

    _run_async: bool = True

    def __init__(
        self,
        report: BreakfastDayReport,
        pdf_path: str,
        hotel_name: Optional[str] = None,
        parent=None,
        *,
        adult_price: Optional[float] = None,
        child_price: Optional[float] = None,
        box_price: Optional[float] = None,
        room_service_price: Optional[float] = None,
    ) -> None:
        """Inizializza la finestra di invio combinato Email + WhatsApp (`BreakfastMultiChannelSendDialog`).

        Args:
            report (BreakfastDayReport): Report giornaliero da inviare.
            pdf_path (str): Percorso assoluto del PDF generato da allegare.
            hotel_name (Optional[str]): Nome della struttura alberghiera.
            parent: Widget genitore PyQt6 opzionale.
            adult_price (Optional[float]): Tariffa colazione adulto per registrazione ledger.
            child_price (Optional[float]): Tariffa colazione bambino per registrazione ledger.
            box_price (Optional[float]): Tariffa Breakfast Box per registrazione ledger.
            room_service_price (Optional[float]): Tariffa Room Service per registrazione ledger.
        """
        super().__init__(parent)
        profile = get_property_profile()
        resolved_hotel = hotel_name or profile.short_hotel_name
        self.report = report
        self.pdf_path = os.path.abspath(pdf_path) if pdf_path else ""
        self.hotel_name = resolved_hotel
        self._adult_price = adult_price
        self._child_price = child_price
        self._box_price = box_price
        self._room_service_price = room_service_price
        self._worker = None

        self.setWindowTitle(self.tr("Invia Report Colazioni — Email + WhatsApp"))
        self.resize(760, 680)

        day_names = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
        w_name = day_names[report.service_date.weekday()]
        default_subject = f"Report Colazioni per il giorno {w_name} {report.service_date.strftime('%d/%m/%Y')}"
        same_day = report.service_date <= date.today()

        root = QVBoxLayout(self)
        root.setSpacing(10)

        info_lbl = QLabel(
            self.tr(
                "Invia il PDF delle colazioni (con Forecast 7 giorni) contemporaneamente via Email e a uno, due, tre o più contatti WhatsApp."
            )
        )
        info_lbl.setWordWrap(True)
        info_lbl.setStyleSheet("color: #334155; font-size: 12px;")
        root.addWidget(info_lbl)

        ch_group = QGroupBox(self.tr("Canali e Destinatari"))
        ch_form = QFormLayout(ch_group)
        ch_form.setSpacing(8)

        ch_row = QHBoxLayout()
        self.email_cb = QCheckBox(self.tr("✉️ Invia via Email (PDF allegato)"))
        self.email_cb.setChecked(True)
        self.whatsapp_cb = QCheckBox(self.tr("💬 Invia via WhatsApp (PDF allegato)"))
        self.whatsapp_cb.setChecked(True)
        ch_row.addWidget(self.email_cb)
        ch_row.addWidget(self.whatsapp_cb)
        ch_row.addStretch()
        ch_form.addRow(self.tr("Canali Attivi:"), ch_row)

        self.email_input = QLineEdit(get_breakfast_email_recipients())
        self.email_input.setPlaceholderText(profile.restaurant_email_placeholder)
        ch_form.addRow(self.tr("Destinatari Email:"), self.email_input)

        self.whatsapp_input = QLineEdit(get_breakfast_whatsapp_recipients())
        self.whatsapp_input.setPlaceholderText(
            "+39 333 1111111, +39 334 2222222, +39 335 3333333 (separati da virgola — nessun limite)"
        )
        ch_form.addRow(self.tr("Destinatari WhatsApp:"), self.whatsapp_input)

        self.wa_status_lbl = QLabel("")
        self.wa_status_lbl.setWordWrap(True)
        self.wa_status_lbl.setStyleSheet("font-size: 11px;")
        ch_form.addRow("", self.wa_status_lbl)

        self.subject_input = QLineEdit(default_subject)
        ch_form.addRow(self.tr("Oggetto Email:"), self.subject_input)
        root.addWidget(ch_group)

        body_tabs = QTabWidget()
        self.email_body_edit = QTextEdit()
        self.email_body_edit.setAcceptRichText(False)
        self.email_body_edit.setPlainText(report.format_email_body(hotel_name=resolved_hotel))
        body_tabs.addTab(self.email_body_edit, self.tr("✉️ Testo Email"))

        self.whatsapp_body_edit = QTextEdit()
        self.whatsapp_body_edit.setAcceptRichText(False)
        self.whatsapp_body_edit.setPlainText(
            report.format_whatsapp_message(hotel_name=resolved_hotel, same_day_effective=same_day)
        )
        body_tabs.addTab(self.whatsapp_body_edit, self.tr("💬 Messaggio WhatsApp"))
        root.addWidget(body_tabs, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton(self.tr("Annulla"))
        cancel_btn.clicked.connect(self.reject)
        self.send_btn = QPushButton(self.tr("🚀 Invia Email + WhatsApp"))
        self.send_btn.setStyleSheet(
            "background-color: #7c3aed; color: white; font-weight: bold; padding: 9px 18px; border-radius: 5px;"
        )
        self.send_btn.clicked.connect(self._on_send_clicked)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.send_btn)
        root.addLayout(btn_row)

        self.email_cb.stateChanged.connect(self._validate_live)
        self.whatsapp_cb.stateChanged.connect(self._validate_live)
        self.email_input.textChanged.connect(self._validate_live)
        self.whatsapp_input.textChanged.connect(self._validate_live)
        self._validate_live()

    def _validate_live(self) -> None:
        """Valida in tempo reale canali selezionati, indirizzi email e contatti WhatsApp multipli (`_validate_live`)."""
        send_email = self.email_cb.isChecked()
        send_wa = self.whatsapp_cb.isChecked()
        self.email_input.setEnabled(send_email)
        self.subject_input.setEnabled(send_email)
        self.whatsapp_input.setEnabled(send_wa)

        email_ok = True
        if send_email:
            email_parts = [p.strip() for p in re.split(r"[,;\n]+", self.email_input.text() or "") if p.strip()]
            email_ok = bool(email_parts) and all("@" in p for p in email_parts)

        wa_ok = True
        if send_wa:
            valid_wa, nums, err = parse_and_validate_whatsapp_recipients(
                self.whatsapp_input.text(), default_prefix="39"
            )
            wa_ok = valid_wa and bool(nums)
            if wa_ok:
                disp = ", ".join(format_phone_display(n) for n in nums)
                self.wa_status_lbl.setText(
                    self.tr("✅ {count} contatti WhatsApp pronti: <b>{nums}</b>").format(
                        count=len(nums), nums=disp
                    )
                )
                self.wa_status_lbl.setStyleSheet("color: #16a34a; font-size: 11px;")
            else:
                self.wa_status_lbl.setText(f"⚠️ {err or self.tr('Inserisci almeno un numero WhatsApp valido.')}")
                self.wa_status_lbl.setStyleSheet("color: #dc2626; font-size: 11px;")
        else:
            self.wa_status_lbl.setText("")

        can_send = (send_email or send_wa) and email_ok and wa_ok
        self.send_btn.setEnabled(can_send)
        if send_email and send_wa:
            self.send_btn.setText(self.tr("🚀 Invia Email + WhatsApp"))
        elif send_email:
            self.send_btn.setText(self.tr("✉️ Invia Solo Email"))
        elif send_wa:
            self.send_btn.setText(self.tr("💬 Invia Solo WhatsApp"))
        else:
            self.send_btn.setText(self.tr("Seleziona almeno un canale"))

    def _on_send_clicked(self) -> None:
        """Avvia l'invio combinato verso tutti i destinatari Email e WhatsApp configurati (`_on_send_clicked`)."""
        send_email = self.email_cb.isChecked()
        send_wa = self.whatsapp_cb.isChecked()
        if not (send_email or send_wa):
            return

        email_raw = self.email_input.text().strip()
        wa_raw = self.whatsapp_input.text().strip()
        subject = self.subject_input.text().strip()
        email_plain = self.email_body_edit.toPlainText().strip()
        wa_caption = self.whatsapp_body_edit.toPlainText().strip()

        wa_numbers: list[str] = []
        if send_wa:
            valid_wa, wa_numbers, wa_err = parse_and_validate_whatsapp_recipients(wa_raw, default_prefix="39")
            if not valid_wa or not wa_numbers:
                QMessageBox.warning(
                    self,
                    self.tr("Destinatari WhatsApp Non Validi"),
                    wa_err or self.tr("Verifica i numeri WhatsApp inseriti."),
                )
                return

        self.send_btn.setEnabled(False)

        def _work() -> dict[str, Any]:
            """Esegue l'invio sincrono su Email e tutti i contatti WhatsApp (`_work`).

            Returns:
                dict[str, Any]: Esito dettagliato per ciascun canale.
            """
            email_ok = False
            wa_sent: list[str] = []
            errors: list[str] = []
            attachments = [self.pdf_path] if (self.pdf_path and os.path.isfile(self.pdf_path)) else []

            if send_email:
                html_body = "<br/>".join(email_plain.splitlines())
                ok_mail, mail_msg = get_email_service_client().send_email(
                    recipient=email_raw,
                    subject=subject,
                    html_content=html_body,
                    custom_plain_text=email_plain,
                    attachments=attachments,
                    default_sender_name=self.hotel_name,
                )
                if ok_mail:
                    email_ok = True
                else:
                    errors.append(f"Email: {mail_msg or 'Invio fallito'}")

            if send_wa:
                msg_client = MessagingServiceClient()
                for num in wa_numbers:
                    wire_num = f"+{num}" if (num and num.isdigit()) else num
                    res = msg_client.send_file(
                        wire_num,
                        self.pdf_path,
                        caption=wa_caption,
                        default_prefix="39",
                        prefer_desktop=True,
                        auto_send=True,
                        wait_for_completion=True,
                    )
                    if res.success:
                        wa_sent.append(format_phone_display(num))
                    else:
                        errors.append(f"WhatsApp {format_phone_display(num)}: {res.error or 'Invio fallito'}")

            return {
                "email_ok": email_ok,
                "email_recipients": email_raw if email_ok else "",
                "wa_sent": wa_sent,
                "errors": errors,
            }

        def _on_done(outcome: dict[str, Any]) -> None:
            """Elabora l'esito dell'invio multicanale e aggiorna baseline/ledger (`_on_done`).

            Args:
                outcome (dict[str, Any]): Risultato restituito dal worker di invio.
            """
            self._worker = None
            self.send_btn.setEnabled(True)
            email_ok = bool(outcome.get("email_ok"))
            wa_sent: list[str] = list(outcome.get("wa_sent") or [])
            errors: list[str] = list(outcome.get("errors") or [])

            summary_parts: list[str] = []
            if email_ok:
                summary_parts.append(f"Email: {outcome.get('email_recipients', '')}")
            if wa_sent:
                summary_parts.append(f"WhatsApp ({len(wa_sent)}): {', '.join(wa_sent)}")

            if email_ok or wa_sent:
                ch = "both" if (email_ok and wa_sent) else ("email" if email_ok else "whatsapp")
                _persist_manual_breakfast_baseline_and_ledger(
                    self.report,
                    channel=ch,
                    recipients=" | ".join(summary_parts),
                    adult_price=self._adult_price,
                    child_price=self._child_price,
                    box_price=self._box_price,
                    room_service_price=self._room_service_price,
                )

            if errors and not summary_parts:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Invio Multicanale"),
                    "\n".join(errors),
                )
                return

            if errors:
                QMessageBox.warning(
                    self,
                    self.tr("Invio Completato con Avvisi"),
                    self.tr("Inviato a:\n{sent}\n\nAvvisi/Errori:\n{errs}").format(
                        sent="\n".join(summary_parts),
                        errs="\n".join(errors),
                    ),
                )
            else:
                QMessageBox.information(
                    self,
                    self.tr("Invio Completato"),
                    self.tr("Report Colazioni inviato correttamente:\n{sent}").format(
                        sent="\n".join(summary_parts)
                    ),
                )
            self.accept()

        if not self._run_async:
            _on_done(_work())
            return

        worker = create_background_task(
            _work,
            error_fallback=lambda exc: {"email_ok": False, "wa_sent": [], "errors": [str(exc)]},
            parent=self,
        )
        worker.result_ready.connect(_on_done)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()


class BreakfastReportDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `BreakfastReportDialog` per la gestione di colazioni report finestra di dialogo (del modulo Report Colazioni).

    Attributes:
        _run_async (bool): Parametro relativo a esecuzione asincrono (`_run_async`).
        COL_ROOM: Parametro relativo a colonna camera (`COL_ROOM`).
        COL_BOOKER: Parametro relativo a colonna booker (`COL_BOOKER`).
        COL_GUESTS: Parametro relativo a colonna ospiti (`COL_GUESTS`).
        COL_BOARD: Parametro relativo a colonna trattamento (`COL_BOARD`).
        COL_ADULTS: Parametro relativo a colonna adulti (`COL_ADULTS`).
        COL_CHILDREN: Parametro relativo a colonna bambini (`COL_CHILDREN`).
        COL_BOX: Parametro relativo a colonna Breakfast Box (`COL_BOX`).
        COL_FREE: Parametro relativo a colonna gratuito (`COL_FREE`).
        COL_ROOM_SERVICE: Parametro relativo a colonna camera servizio (`COL_ROOM_SERVICE`).
        COL_INFANTS: Parametro relativo a colonna neonati (`COL_INFANTS`).
        COL_TOT_PAX: Parametro relativo a colonna totale ospiti (pax) (`COL_TOT_PAX`).
    """

    _run_async: bool = True

    COL_ROOM = 0
    COL_BOOKER = 1
    COL_GUESTS = 2
    COL_BOARD = 3
    COL_ADULTS = 4
    COL_CHILDREN = 5
    COL_BOX = 6
    COL_FREE = 7
    COL_ROOM_SERVICE = 8
    COL_INFANTS = 9
    COL_TOT_PAX = 10
    COL_TOT_COST = 11
    COL_STATUS = 12

    def __init__(self, pms_service=None, parent=None) -> None:
        """Inizializza una nuova istanza di `BreakfastReportDialog` configurando lo stato interno e le dipendenze.

        Args:
            pms_service: Parametro relativo a PMS TeamSystem servizio (`pms_service`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.pms_service = pms_service
        self.report: Optional[BreakfastDayReport] = None
        self._worker: Optional[Any] = None
        self._pms_charge_baseline: dict[tuple[str, str, str], Any] = {}
        self._cached_pos_mapping: Optional[dict[str, Any]] = None

        self.setWindowTitle(self.tr("Report Colazioni & Pasti — PaoloSoft Hotel Management"))
        self.resize(1260, 740)
        self.setMinimumSize(1020, 600)

        # Prices & age configuration
        self.adult_price = get_breakfast_adult_price()
        self.child_price = get_breakfast_child_price()
        self.box_price = get_breakfast_box_price()
        self.room_service_price = get_breakfast_room_service_price()
        self.min_adult_age = get_breakfast_min_adult_age()
        self.min_child_age = get_breakfast_min_child_age()

        self._build_ui()
        self._init_default_dates()

    @staticmethod
    def _format_price_tag(val: float) -> str:
        """Formatta e genera l'output per prezzo etichetta (`_format_price_tag`) di `BreakfastReportDialog`.

        Args:
            val (float): Valore di input da elaborare.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return _format_price_tag_helper(val)

    def _refresh_table_headers(self) -> None:
        """Aggiorna e sincronizza tabella intestazioni (`_refresh_table_headers`) di `BreakfastReportDialog`.
        """
        headers = _build_table_headers(
            self.tr,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
        )
        self.table.setHorizontalHeaderLabels(headers)

    def _build_top_controls_group(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce principale controlli gruppo (`_build_top_controls_group`) di `BreakfastReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        top_group = QGroupBox(self.tr("Parametri Rilevazione e Sincronizzazione PMS"))
        top_group.setStyleSheet("QGroupBox { font-weight: bold; color: #1e293b; border: 1px solid #cbd5e1; border-radius: 6px; margin-top: 6px; padding-top: 10px; }")
        top_layout = QHBoxLayout(top_group)
        top_layout.setSpacing(12)

        top_layout.addWidget(QLabel(self.tr("Data PMS (OGGI):")))
        self.query_date_edit = QDateEdit()
        self.query_date_edit.setCalendarPopup(True)
        self.query_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.query_date_edit.dateChanged.connect(self._on_query_date_changed)
        top_layout.addWidget(self.query_date_edit)

        top_layout.addWidget(QLabel(self.tr("Data Colazione (DOMANI):")))
        self.service_date_edit = QDateEdit()
        self.service_date_edit.setCalendarPopup(True)
        self.service_date_edit.setDisplayFormat("dd/MM/yyyy")
        top_layout.addWidget(self.service_date_edit)

        rs_lbl = QLabel(self.tr("Tariffa Room Service:"))
        rs_lbl.setStyleSheet("color: #9d174d; font-weight: bold;")
        top_layout.addWidget(rs_lbl)
        self.rs_price_spin = QDoubleSpinBox()
        self.rs_price_spin.setRange(0.0, 1000.0)
        self.rs_price_spin.setDecimals(2)
        self.rs_price_spin.setPrefix("€ ")
        self.rs_price_spin.setValue(self.room_service_price)
        self.rs_price_spin.setToolTip(
            self.tr(
                "Tariffa predefinita del Room Service caricata dalle Impostazioni. "
                "Modificala qui per sovrascriverla in questo report (è possibile personalizzare anche singole camere in tabella)."
            )
        )
        self.rs_price_spin.valueChanged.connect(self._on_global_rs_price_changed)
        top_layout.addWidget(self.rs_price_spin)

        self.headless_check = QCheckBox(self.tr("Browser visibile"))
        self.headless_check.setChecked(False)
        top_layout.addWidget(self.headless_check)

        self.sync_btn = QPushButton(self.tr("🔄 Sincronizza da PMS TeamSystem"))
        apply_button_style(self.sync_btn, "#2563eb", padding_v=7, padding_h=16, radius=4)
        self.sync_btn.clicked.connect(self.start_pms_sync)
        top_layout.addWidget(self.sync_btn)

        top_layout.addStretch()
        root.addWidget(top_group)

    def _build_progress_row(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce avanzamento riga (`_build_progress_row`) di `BreakfastReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 6)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        self.progress_label = QLabel()
        self.progress_label.setStyleSheet("color: #0284c7; font-weight: 500;")
        self.progress_label.setVisible(False)

        prog_layout = QHBoxLayout()
        prog_layout.addWidget(self.progress_bar, 1)
        prog_layout.addWidget(self.progress_label)
        root.addLayout(prog_layout)

    def _build_rooms_table_section(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce camere tabella sezione documento (`_build_rooms_table_section`) di `BreakfastReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        self.table = QTableWidget()
        self.table.setColumnCount(13)
        self._refresh_table_headers()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        for col, width in (
            (self.COL_ROOM, 70),
            (self.COL_ADULTS, 82),
            (self.COL_CHILDREN, 82),
            (self.COL_BOX, 76),
            (self.COL_FREE, 76),
            (self.COL_ROOM_SERVICE, 145),
            (self.COL_INFANTS, 84),
            (self.COL_TOT_PAX, 66),
            (self.COL_TOT_COST, 92),
        ):
            self.table.setColumnWidth(col, width)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(True)
        self.table.setStyleSheet(
            "QTableWidget { gridline-color: #94a3b8; selection-background-color: #e0f2fe; }"
            "QHeaderView::section { background-color: #f1f5f9; font-weight: bold; padding: 6px; border: 1px solid #94a3b8; }"
        )
        root.addWidget(self.table, 1)

        tbl_actions = QHBoxLayout()
        self.add_room_btn = QPushButton(self.tr("+ Aggiungi Camera Manualmente"))
        self.add_room_btn.clicked.connect(self._add_empty_room_row)
        tbl_actions.addWidget(self.add_room_btn)
        tbl_actions.addStretch()

        self.btn_insert_pms = QPushButton(self.tr("💳 Inserisci in PMS"))
        apply_button_style(self.btn_insert_pms, "#be185d", padding_v=7, padding_h=16, radius=4)
        self.btn_insert_pms.setToolTip(
            self.tr(
                "Inserisce sul conto TeamSystem PMS le colazioni extra delle prenotazioni Room Only "
                "e i supplementi Room Service (sia BB sia Room Only), con verifica anti-duplicati."
            )
        )
        self.btn_insert_pms.clicked.connect(self.insert_charges_to_pms)
        tbl_actions.addWidget(self.btn_insert_pms)
        root.addLayout(tbl_actions)

    def _build_summary_banner(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce riepilogo banner (`_build_summary_banner`) di `BreakfastReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        self.summary_frame = QFrame()
        self.summary_frame.setStyleSheet("background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 8px;")
        sum_layout = QVBoxLayout(self.summary_frame)
        sum_layout.setContentsMargins(10, 6, 10, 6)

        stats_layout = QHBoxLayout()
        self.lbl_tot_rooms = QLabel(self.tr("Camere con Colazione: <strong>0</strong>"))
        self.lbl_tot_pax = QLabel(self.tr("Totale Pax Colazione: <strong>0</strong>"))
        self.lbl_tot_rs = QLabel(self.tr("Room Service: <strong style='color: #9d174d;'>0 (€ 0.00)</strong>"))
        self.lbl_tot_cost = QLabel(self.tr("Totale Importo: <strong style='color: #059669;'>€ 0.00</strong>"))
        self.lbl_tot_cost.setFont(QFont("Segoe UI", 11))

        for lbl in (self.lbl_tot_rooms, self.lbl_tot_pax, self.lbl_tot_rs, self.lbl_tot_cost):
            stats_layout.addWidget(lbl)
        stats_layout.addStretch()
        sum_layout.addLayout(stats_layout)

        self.lbl_pending_checkin = QLabel(self.tr("Nessuna camera in attesa."))
        self.lbl_pending_checkin.setStyleSheet("color: #b45309; font-weight: bold; margin-top: 4px;")
        sum_layout.addWidget(self.lbl_pending_checkin)

        self.lbl_forecast_summary = QLabel("")
        self.lbl_forecast_summary.setStyleSheet("color: #0369a1; font-size: 11px; margin-top: 2px;")
        self.lbl_forecast_summary.setWordWrap(True)
        self.lbl_forecast_summary.setVisible(False)
        sum_layout.addWidget(self.lbl_forecast_summary)
        root.addWidget(self.summary_frame)

    def _build_bottom_action_buttons(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce bottom action pulsanti (`_build_bottom_action_buttons`) di `BreakfastReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        bottom_layout = QHBoxLayout()
        bottom_layout.setSpacing(6)

        button_specs = (
            ("btn_excel", self.tr("📊 Aggiorna Excel"), "#059669", self.export_excel),
            ("btn_weekly_summary", self.tr("📸 Riepilogo Sett."), "#0d9488", self.show_or_send_weekly_summary),
            ("btn_pdf", self.tr("📄 Anteprima PDF"), "#475569", self.export_pdf),
            ("btn_print", self.tr("🖨️ Stampa PDF"), "#0369a1", self.print_pdf),
            ("btn_email", self.tr("✉️ Email (PDF)..."), "#0284c7", self.open_email_dialog),
            ("btn_whatsapp", self.tr("💬 WhatsApp (PDF)..."), "#16a34a", self.open_whatsapp_dialog),
            ("btn_send_all", self.tr("📤 Email + WA..."), "#7c3aed", self.open_multi_channel_dialog),
        )
        for attr, label, bg_hex, handler in button_specs:
            btn = QPushButton(label)
            apply_button_style(btn, bg_hex, padding_v=8, padding_h=10, radius=4)
            btn.clicked.connect(handler)
            setattr(self, attr, btn)
            bottom_layout.addWidget(btn)

        bottom_layout.addStretch()

        self.btn_close = QPushButton(self.tr("Chiudi"))
        self.btn_close.clicked.connect(self.close)
        bottom_layout.addWidget(self.btn_close)
        root.addLayout(bottom_layout)

    def _build_ui(self) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `BreakfastReportDialog`."""
        outer_root = QVBoxLayout(self)
        outer_root.setSpacing(8)
        outer_root.setContentsMargins(10, 10, 10, 10)

        self.main_tabs = QTabWidget()
        outer_root.addWidget(self.main_tabs, 1)

        daily_tab = QWidget()
        root = QVBoxLayout(daily_tab)
        root.setSpacing(10)
        root.setContentsMargins(8, 10, 8, 8)

        self._build_top_controls_group(root)
        self._build_progress_row(root)
        self._build_rooms_table_section(root)
        self._build_summary_banner(root)
        self._build_bottom_action_buttons(root)

        self.main_tabs.addTab(daily_tab, self.tr("📋 Report del Giorno"))
        self.history_widget = BreakfastHistoryWidget(self)
        self.main_tabs.addTab(self.history_widget, self.tr("📚 Storico & Registro DB"))
        self.main_tabs.currentChanged.connect(self._on_main_tab_changed)

    def _on_main_tab_changed(self, idx: int) -> None:
        """Gestisce l'evento o il callback relativo a principale scheda UI modificato (`_on_main_tab_changed`) di `BreakfastReportDialog`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
        """
        if idx == 1 and hasattr(self, "history_widget"):
            self.history_widget.refresh_data()

    def _record_baseline_and_ledger(
        self,
        rep: BreakfastDayReport,
        *,
        channel: str,
        recipients: str = "",
        record_dispatch: bool = True,
    ) -> None:
        """Salva in modo persistente baseline e registro giornaliero colazioni (`_record_baseline_and_ledger`) di `BreakfastReportDialog`.

        Args:
            rep (BreakfastDayReport): Parametro relativo a rep (`rep`).
            channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
            recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
            record_dispatch (bool): Se `True`, aggiorna anche `report_dispatches` oltre al registro DB.
        """
        _persist_manual_breakfast_baseline_and_ledger(
            rep,
            channel=channel,
            recipients=recipients,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
            record_dispatch=record_dispatch,
        )

    def _init_default_dates(self) -> None:
        """Avvia, configura o prepara predefinito date (`_init_default_dates`) di `BreakfastReportDialog`."""
        today = date.today()
        tomorrow = today + timedelta(days=1)
        self.query_date_edit.setDate(QDate(today.year, today.month, today.day))
        self.service_date_edit.setDate(QDate(tomorrow.year, tomorrow.month, tomorrow.day))

    def _on_query_date_changed(self, qdate: QDate) -> None:
        """Gestisce l'evento o il callback relativo a query data modificato (`_on_query_date_changed`) di `BreakfastReportDialog`.

        Args:
            qdate (QDate): Parametro relativo a qdate (`qdate`).
        """
        q_d = date(qdate.year(), qdate.month(), qdate.day())
        s_d = q_d + timedelta(days=1)
        self.service_date_edit.setDate(QDate(s_d.year, s_d.month, s_d.day))

    def get_query_date(self) -> date:
        """Recupera e restituisce query data (`get_query_date`) di `BreakfastReportDialog`.

        Returns:
            date: Istanza di `date` risultante dall'esecuzione.
        """
        qd = self.query_date_edit.date()
        return date(qd.year(), qd.month(), qd.day())

    def get_service_date(self) -> date:
        """Recupera e restituisce servizio data (`get_service_date`) di `BreakfastReportDialog`.

        Returns:
            date: Istanza di `date` risultante dall'esecuzione.
        """
        sd = self.service_date_edit.date()
        return date(sd.year(), sd.month(), sd.day())

    # -------------------------------------------------------------
    # PMS Synchronization
    # -------------------------------------------------------------

    def start_pms_sync(self) -> None:
        """Avvia, configura o prepara PMS TeamSystem sincronizzazione (`start_pms_sync`) di `BreakfastReportDialog`.
        """
        if self._worker is not None and self._worker.isRunning():
            return

        q_date = self.get_query_date()
        s_date = self.get_service_date()

        self.sync_btn.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(1)
        self.progress_label.setVisible(True)
        self.progress_label.setText(self.tr("Connessione a TeamSystem PMS..."))

        headless_override = not self.headless_check.isChecked()
        if self.pms_service is not None:
            client = self.pms_service.get_client(headless_override=headless_override)
        else:
            client = get_pms_service_client().as_pms_client(headless_override=headless_override)

        def _run_breakfast(progress_cb=None):
            """Esegue la procedura di colazioni (`_run_breakfast`) di `BreakfastReportDialog`.

            Args:
                progress_cb: Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            report = extract_breakfast_report(
                client,
                query_date=q_date,
                service_date=s_date,
                progress_cb=progress_cb,
            )
            try:
                from features.breakfast.domain import apply_manual_breakfast_overrides

                saved_day = get_core_service_client().get_breakfast_ledger_day(report.service_date)
                apply_manual_breakfast_overrides(
                    report,
                    saved_day,
                    same_day_effective=False,
                    default_room_service_price=self.room_service_price,
                )
            except Exception as exc_ov:
                logger.debug("Manual breakfast overrides re-apply skipped on UI sync: %s", exc_ov)
            return True, "Estrazione completata con successo.", report

        worker = create_background_task(
            _run_breakfast,
            pass_progress_cb=True,
            initial_step=(1, 6, "Avvio sessione protetta TeamSystem PMS..."),
            error_fallback=lambda exc: (False, str(exc), None),
            parent=self,
        )
        worker.step_progress.connect(self._on_sync_progress)
        worker.result_ready.connect(lambda res: self._on_sync_finished(*res))
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_sync_progress(self, step: int, total: int, msg: str) -> None:
        """Gestisce l'evento o il callback relativo a sincronizzazione avanzamento (`_on_sync_progress`) di `BreakfastReportDialog`.

        Args:
            step (int): Indice numerico del passo corrente nell'operazione multi-step.
            total (int): Numero totale di passi previsti per l'operazione.
            msg (str): Messaggio descrittivo o payload da inviare/registrare.
        """
        self.progress_bar.setMaximum(total)
        self.progress_bar.setValue(step)
        self.progress_label.setText(msg)

    def _on_sync_finished(self, success: bool, msg: str, report: Optional[BreakfastDayReport]) -> None:
        """Gestisce l'evento o il callback relativo a sincronizzazione completato (`_on_sync_finished`) di `BreakfastReportDialog`.

        Args:
            success (bool): Parametro relativo a success (`success`).
            msg (str): Messaggio descrittivo o payload da inviare/registrare.
            report (Optional[BreakfastDayReport]): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        """
        self._worker = None
        self.sync_btn.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_label.setVisible(False)

        if not success or report is None:
            QMessageBox.warning(self, self.tr("Errore Sincronizzazione"), f"Impossibile completare la sincronizzazione con il PMS:\n{msg}")
            return

        self.report = report
        if report.query_date is not None:
            self.query_date_edit.blockSignals(True)
            self.query_date_edit.setDate(QDate(report.query_date.year, report.query_date.month, report.query_date.day))
            self.query_date_edit.blockSignals(False)
        if report.service_date is not None:
            self.service_date_edit.blockSignals(True)
            self.service_date_edit.setDate(QDate(report.service_date.year, report.service_date.month, report.service_date.day))
            self.service_date_edit.blockSignals(False)
        self._populate_table_from_report(report)

    # -------------------------------------------------------------
    # Table Population and Live Auto-Calculation
    # -------------------------------------------------------------

    @staticmethod
    def _charge_baseline_key(item: Any) -> tuple[str, str, str]:
        """Costruisce la chiave canonica di confronto per un addebito colazione/room service (`_charge_baseline_key`).

        Args:
            item (Any): Oggetto `PmsBillChargeItem` da indicizzare nella baseline locale.

        Returns:
            tuple[str, str, str]: Chiave `(id_risorsa_o_prenotazione, data_competenza_iso, descrizione_norm)`.
        """
        rr_or_res = str(
            getattr(item, "reserved_resource_id", "") or getattr(item, "reservation_id", "") or ""
        ).strip()
        comp_date = str(getattr(item, "competence_date_iso", "") or "").strip()
        desc = str(getattr(item, "description", "") or "").strip().lower()
        return (rr_or_res, comp_date, desc)

    def _compute_pms_charge_diff(
        self,
        rep: BreakfastDayReport,
        pos_mapping: Optional[dict[str, Any]],
    ) -> tuple[list[Any], list[Any], list[Any], list[Any]]:
        """Calcola addebiti da inserire, da rimuovere e da sostituire sul PMS (`_compute_pms_charge_diff`).

        Confronta gli addebiti correnti derivati dalla tabella con la baseline memorizzata al caricamento
        o all'ultima sincronizzazione, individuando sia gli addebiti completamente rimossi sia le voci
        modificate per quantità o prezzo unitario.

        Args:
            rep (BreakfastDayReport): Report giornaliero corrente estratto dalla griglia.
            pos_mapping (Optional[dict[str, Any]]): Eventuale configurazione mappatura POS colazioni/servizi.

        Returns:
            tuple[list[Any], list[Any], list[Any], list[Any]]: Quadrupla
                `(desired_charges, to_delete_charges, to_replace_delete_charges, unlinked_rooms)`.
        """
        desired_charges, unlinked_rooms = build_breakfast_pms_charges(
            rep,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
            pos_mapping=pos_mapping,
        )
        desired_by_key = {self._charge_baseline_key(ch): ch for ch in desired_charges}
        to_delete_charges: list[Any] = []
        to_replace_delete_charges: list[Any] = []

        for key, prev_ch in self._pms_charge_baseline.items():
            cur_ch = desired_by_key.get(key)
            if cur_ch is None:
                to_delete_charges.append(prev_ch)
                continue
            prev_qty = int(getattr(prev_ch, "quantity", 1) or 1)
            cur_qty = int(getattr(cur_ch, "quantity", 1) or 1)
            prev_price = float(getattr(prev_ch, "unit_price_eur", 0.0) or 0.0)
            cur_price = float(getattr(cur_ch, "unit_price_eur", 0.0) or 0.0)
            if prev_qty != cur_qty or abs(prev_price - cur_price) > 0.005:
                to_replace_delete_charges.append(prev_ch)

        return desired_charges, to_delete_charges, to_replace_delete_charges, unlinked_rooms

    def _populate_table_from_report(self, report: BreakfastDayReport) -> None:
        """Compila e popola tabella da report (`_populate_table_from_report`) di `BreakfastReportDialog`.

        Args:
            report (BreakfastDayReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        """
        self.table.setRowCount(0)
        self.table.setSortingEnabled(False)

        for rm in report.rooms:
            self._append_room_row(rm)

        try:
            self._cached_pos_mapping = load_breakfast_settings()
        except Exception:
            self._cached_pos_mapping = {}

        baseline_charges, _unlinked = build_breakfast_pms_charges(
            report,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
            pos_mapping=self._cached_pos_mapping,
        )
        self._pms_charge_baseline = {
            self._charge_baseline_key(ch): ch for ch in baseline_charges
        }

        self._refresh_summary_and_pending()

    def _row_rs_widgets(self, row: int) -> tuple[Optional[QCheckBox], Optional[QDoubleSpinBox]]:
        """Esegue l'operazione di riga Room Service widget grafici (`_row_rs_widgets`) di `BreakfastReportDialog`.

        Args:
            row (int): Riga dati (modello ORM, dizionario o elemento di tabella).

        Returns:
            tuple[Optional[QCheckBox], Optional[QDoubleSpinBox]]: Collezione degli elementi estratti o elaborati.
        """
        return _row_table_rs_widgets(self.table, row)

    def _resolve_widget_row(self, widget: QWidget) -> int:
        """Individua e risolve widget grafico riga (`_resolve_widget_row`) di `BreakfastReportDialog`.

        Args:
            widget (QWidget): Parametro relativo a widget grafico (`widget`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return _resolve_table_widget_row(self.table, widget)

    def _on_row_widget_changed(self, widget: QWidget) -> None:
        """Gestisce l'evento o il callback relativo a riga widget grafico modificato (`_on_row_widget_changed`) di `BreakfastReportDialog`.

        Args:
            widget (QWidget): Parametro relativo a widget grafico (`widget`).
        """
        row = self._resolve_widget_row(widget)
        if row >= 0:
            self._on_cell_value_changed(row)

    def _on_global_rs_price_changed(self, value: float) -> None:
        """Gestisce l'evento o il callback relativo a globale Room Service prezzo modificato (`_on_global_rs_price_changed`) di `BreakfastReportDialog`.

        Args:
            value (float): Valore da assegnare, convertire o validare.
        """
        self.room_service_price = round(max(0.0, float(value)), 2)
        self._refresh_table_headers()
        for r in range(self.table.rowCount()):
            _chk_rs, sp_rs = self._row_rs_widgets(r)
            if isinstance(sp_rs, QDoubleSpinBox) and not getattr(sp_rs, "_custom_override", False):
                sp_rs.blockSignals(True)
                sp_rs.setValue(self.room_service_price)
                sp_rs.blockSignals(False)
            self._recalculate_row(r)
        self._refresh_summary_and_pending()

    def _on_rs_checkbox_changed(self, rs_wrap: QWidget) -> None:
        """Gestisce l'evento o il callback relativo a Room Service casella di spunta modificato (`_on_rs_checkbox_changed`) di `BreakfastReportDialog`.

        Args:
            rs_wrap (QWidget): Parametro relativo a Room Service incapsulamento (`rs_wrap`).
        """
        row = self._resolve_widget_row(rs_wrap)
        if row < 0:
            return
        chk_rs, sp_rs = self._row_rs_widgets(row)
        if not isinstance(chk_rs, QCheckBox) or not isinstance(sp_rs, QDoubleSpinBox):
            return
        tot_pax = self._row_breakfast_pax(row)
        if tot_pax <= 0:
            chk_rs.blockSignals(True)
            chk_rs.setChecked(False)
            chk_rs.setEnabled(False)
            chk_rs.blockSignals(False)
            sp_rs.blockSignals(True)
            sp_rs.setValue(self.room_service_price)
            sp_rs.setEnabled(False)
            sp_rs._custom_override = False  # type: ignore[attr-defined]
            sp_rs.blockSignals(False)
        elif chk_rs.isChecked():
            sp_rs.setEnabled(True)
            if not getattr(sp_rs, "_custom_override", False):
                sp_rs.blockSignals(True)
                sp_rs.setValue(self.room_service_price)
                sp_rs.blockSignals(False)
        else:
            sp_rs.blockSignals(True)
            sp_rs.setValue(self.room_service_price)
            sp_rs.setEnabled(False)
            sp_rs._custom_override = False  # type: ignore[attr-defined]
            sp_rs.blockSignals(False)
        self._recalculate_row(row)
        self._refresh_summary_and_pending()

    def _on_rs_price_spin_changed(self, rs_wrap: QWidget) -> None:
        """Gestisce l'evento o il callback relativo a Room Service prezzo controllo numerico modificato (`_on_rs_price_spin_changed`) di `BreakfastReportDialog`.

        Args:
            rs_wrap (QWidget): Parametro relativo a Room Service incapsulamento (`rs_wrap`).
        """
        row = self._resolve_widget_row(rs_wrap)
        if row < 0:
            return
        _chk_rs, sp_rs = self._row_rs_widgets(row)
        if isinstance(sp_rs, QDoubleSpinBox):
            sp_rs._custom_override = True  # type: ignore[attr-defined]
        self._recalculate_row(row)
        self._refresh_summary_and_pending()

    def _row_breakfast_pax(self, row: int) -> int:
        """Esegue l'operazione di riga colazioni ospiti (pax) (`_row_breakfast_pax`) di `BreakfastReportDialog`.

        Args:
            row (int): Riga dati (modello ORM, dizionario o elemento di tabella).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return _row_table_breakfast_pax(self.table, row)

    def _recalculate_row(self, row: int) -> None:
        """Esegue l'operazione di ricalcolo riga (`_recalculate_row`) di `BreakfastReportDialog`.

        Args:
            row (int): Riga dati (modello ORM, dizionario o elemento di tabella).
        """
        _recalculate_table_row(
            self.table,
            row,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
            tr_fn=self.tr,
        )

    def _append_room_row(self, rm: BreakfastRoomItem) -> None:
        """Esegue l'operazione di accodamento camera riga (`_append_room_row`) di `BreakfastReportDialog`.

        Args:
            rm (BreakfastRoomItem): Parametro relativo a rm (`rm`).
        """
        _append_table_room_row(
            self.table,
            rm,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
            service_date=self.report.service_date if self.report else self.get_service_date(),
            tr_fn=self.tr,
            on_count_changed=self._on_row_widget_changed,
            on_rs_toggle=self._on_rs_checkbox_changed,
            on_rs_price_changed=self._on_rs_price_spin_changed,
        )

    def _add_empty_room_row(self) -> None:
        """Esegue l'operazione di aggiunta vuoto camera riga (`_add_empty_room_row`) di `BreakfastReportDialog`.
        """
        new_rm = BreakfastRoomItem(
            room_number=f"Camera-{self.table.rowCount() + 1}",
            reservation_id="",
            reservation_code="",
            booker_name="Ospite Diretto",
            guest_names="",
            board_name="Camera e Colazione",
            has_breakfast_included=True,
            adults_normal=1,
            children_normal=0,
            box_count=0,
            free_count=0,
            infants_count=0,
            room_service=False,
            is_in_house=True,
        )
        self._append_room_row(new_rm)
        self._refresh_summary_and_pending()

    def _on_cell_value_changed(self, row: int) -> None:
        """Gestisce l'evento o il callback relativo a cella valore modificato (`_on_cell_value_changed`) di `BreakfastReportDialog`.

        Args:
            row (int): Riga dati (modello ORM, dizionario o elemento di tabella).
        """
        try:
            self._recalculate_row(row)
            self._refresh_summary_and_pending()
        except Exception as exc:
            logger.debug("Error updating cell calculations: %s", exc)

    def _build_report_from_table(self) -> BreakfastDayReport:
        """Costruisce e restituisce report da tabella (`_build_report_from_table`) di `BreakfastReportDialog`.

        Returns:
            BreakfastDayReport: Istanza di `BreakfastDayReport` risultante dall'esecuzione.
        """
        return _build_table_report(
            self.table,
            query_date=self.get_query_date(),
            service_date=self.get_service_date(),
            room_service_price=self.room_service_price,
            existing_report=self.report,
        )

    def _refresh_summary_and_pending(self) -> None:
        """Aggiorna e sincronizza riepilogo e in attesa (`_refresh_summary_and_pending`) di `BreakfastReportDialog`.
        """
        rep = self._build_report_from_table()
        _update_table_summary_labels(
            rep,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
            lbl_tot_rooms=self.lbl_tot_rooms,
            lbl_tot_pax=self.lbl_tot_pax,
            lbl_tot_rs=self.lbl_tot_rs,
            lbl_tot_cost=self.lbl_tot_cost,
            lbl_pending_checkin=self.lbl_pending_checkin,
            lbl_forecast_summary=self.lbl_forecast_summary,
        )
        if hasattr(self, "btn_insert_pms"):
            pending_charges, to_delete_charges, to_replace_delete_charges, _unlinked = self._compute_pms_charge_diff(
                rep,
                self._cached_pos_mapping,
            )
            add_count = len(pending_charges)
            del_count = len(to_delete_charges) + len(to_replace_delete_charges)
            if add_count > 0 and del_count > 0:
                self.btn_insert_pms.setText(
                    self.tr("💳 Sincronizza PMS (+{add} / -{rem})").format(add=add_count, rem=del_count)
                )
            elif add_count > 0:
                self.btn_insert_pms.setText(self.tr("💳 Inserisci in PMS ({count})").format(count=add_count))
            elif del_count > 0:
                self.btn_insert_pms.setText(self.tr("💳 Rimuovi da PMS ({count})").format(count=del_count))
            else:
                self.btn_insert_pms.setText(self.tr("💳 Inserisci / Sincronizza PMS"))

    # -------------------------------------------------------------
    # Export Actions
    # -------------------------------------------------------------

    def _prompt_excel_lock_action(self, reason: str, allow_orphan_override: bool = False) -> str:
        """Esegue l'operazione di finestra di conferma Excel lock di concorrenza action (`_prompt_excel_lock_action`) di `BreakfastReportDialog`.

        Args:
            reason (str): Parametro relativo a motivazione (`reason`).
            allow_orphan_override (bool): Flag booleano di controllo per abilitazione orfano sovrascrittura (`allow_orphan_override`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if allow_orphan_override:
            msg_text = self.tr(
                "Attenzione sul file Excel delle colazioni:\n\n{reason}\n\n"
                "Se sei certo che nessun PC abbia il file aperto, premi 'Ignora' per rimuovere/ignorare il blocco orfano e procedere, oppure 'Riprova'."
            ).format(reason=reason)
            buttons = (
                QMessageBox.StandardButton.Ignore
                | QMessageBox.StandardButton.Retry
                | QMessageBox.StandardButton.Cancel
            )
            default_btn = QMessageBox.StandardButton.Retry
        else:
            msg_text = self.tr(
                "Impossibile procedere sul file Excel delle colazioni:\n\n{reason}\n\n"
                "Chiudi il file su eventuali PC o attendi la fine dell'operazione in corso, "
                "quindi premi Riprova."
            ).format(reason=reason)
            buttons = QMessageBox.StandardButton.Retry | QMessageBox.StandardButton.Cancel
            default_btn = QMessageBox.StandardButton.Retry

        reply = QMessageBox.warning(
            self,
            self.tr("File Excel Bloccato o Aperto"),
            msg_text,
            buttons,
            default_btn,
        )
        if allow_orphan_override and reply == QMessageBox.StandardButton.Ignore:
            return "ignore"
        if reply == QMessageBox.StandardButton.Retry:
            return "retry"
        return "cancel"

    def _prompt_excel_lock_retry(self, reason: str) -> bool:
        """Esegue l'operazione di finestra di conferma Excel lock di concorrenza nuovo tentativo (`_prompt_excel_lock_retry`) di `BreakfastReportDialog`.

        Args:
            reason (str): Parametro relativo a motivazione (`reason`).

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self._prompt_excel_lock_action(reason, allow_orphan_override=False) == "retry"

    def _ensure_excel_unlocked_with_retry(
        self, file_path: str, require_write: bool = True
    ) -> tuple[bool, bool]:
        """Verifica e valida Excel sbloccato con nuovo tentativo (`_ensure_excel_unlocked_with_retry`) di `BreakfastReportDialog`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            require_write (bool): Parametro relativo a richiesta scrittura (`require_write`).

        Returns:
            tuple[bool, bool]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        if file_path and not os.path.exists(file_path):
            return True, False
        ignore_orphans = False
        while True:
            status = BreakfastWeeklyExcelManager.check_excel_file_status(
                file_path,
                require_write=require_write,
                ignore_orphan_office_locks=ignore_orphans,
            )
            if status["available"]:
                return True, ignore_orphans
            allow_override = status.get("lock_kind") == "office_orphan_suspect"
            action = self._prompt_excel_lock_action(
                str(status["reason"]), allow_orphan_override=allow_override
            )
            if action == "ignore" and allow_override:
                orphan_path = status.get("orphan_lock_path")
                if orphan_path:
                    BreakfastWeeklyExcelManager.remove_orphan_office_lock(file_path, orphan_path)
                ignore_orphans = True
                continue
            if action == "retry":
                continue
            return False, False

    def _resolve_or_prompt_excel_path(self) -> Optional[str]:
        """Individua e risolve oppure finestra di conferma Excel percorso (`_resolve_or_prompt_excel_path`) di `BreakfastReportDialog`.

        Returns:
            Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        path = get_breakfast_excel_path()
        if path:
            return path
        QMessageBox.warning(
            self,
            self.tr("Percorso File Excel sul Server Mancante"),
            self.tr(
                "In modalità Client remoto il file Excel settimanale è gestito sul Server.\n"
                "Configura prima il percorso del file Excel lato Server in Impostazioni → PMS: Report Colazioni."
            ),
        )
        return None

    def _prompt_monday_turnover_email(self, rep: BreakfastDayReport) -> tuple[Optional[bool], str]:
        """Esegue l'operazione di finestra di conferma lunedì turnover email (`_prompt_monday_turnover_email`) di `BreakfastReportDialog`.

        Args:
            rep (BreakfastDayReport): Parametro relativo a rep (`rep`).

        Returns:
            tuple[Optional[bool], str]: Collezione degli elementi estratti o elaborati.
        """
        new_sheet_name = BreakfastWeeklyExcelManager.format_weekly_sheet_name(rep.service_date)
        rec = get_breakfast_weekly_summary_recipients().strip()
        rec_display = f"a <b>{rec}</b>" if rec else "(nessun indirizzo configurato in Impostazioni)"
        turnover_msg = self.tr(
            "È stato rilevato l'aggiornamento per <b>Lunedì</b> e il file contiene i dati della settimana conclusa.<br/><br/>"
            "Vuoi inviare anche l'<b>email di riepilogo settimanale</b> prima di creare il nuovo foglio settimanale <b>{new_sheet_name}</b>?<br/>"
            "• <b>Sì</b>: genera screenshot, archivia la settimana, invia email {rec_display}, mantiene intatto il foglio della settimana precedente e crea il nuovo foglio '{new_sheet_name}' con Lunedì<br/>"
            "• <b>No</b>: archivia la settimana senza inviare email, mantiene intatto il foglio della settimana precedente e crea il nuovo foglio '{new_sheet_name}' con Lunedì"
        ).format(rec_display=rec_display, new_sheet_name=new_sheet_name)

        reply = QMessageBox.question(
            self,
            self.tr("Chiusura Settimanale Rilevata (Lunedì)"),
            turnover_msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Cancel:
            return None, rec
        return reply == QMessageBox.StandardButton.Yes, rec

    def _run_monday_turnover_email(self, rep: BreakfastDayReport, path: str, rec: str) -> str:
        """Esegue la procedura di lunedì turnover email (`_run_monday_turnover_email`) di `BreakfastReportDialog`.

        Args:
            rep (BreakfastDayReport): Parametro relativo a rep (`rep`).
            path (str): Percorso del file o della directory sul filesystem.
            rec (str): Parametro relativo a rec (`rec`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not rec:
            return "\n\n(Email settimanale non inviata: nessun indirizzo configurato in Impostazioni)."
        try:
            wk_res = get_core_service_client().run_breakfast_weekly(
                sunday_date=rep.service_date - timedelta(days=1),
                excel_path=path,
                delivery_channel="email",
                recipients=rec,
                only_if_changed=False,
                trigger_source="manual_ui",
            )
            if wk_res.get("ok"):
                return f"\n\nEmail riepilogo settimanale inviata a {rec}."
            err_txt = wk_res.get("error_message") or wk_res.get("summary") or "Invio fallito."
            return f"\n\nAvviso invio email settimanale: {err_txt}"
        except Exception as exc_wk:
            return f"\n\nAvviso invio email settimanale: {exc_wk}"

    def _run_aux_async(
        self,
        work_fn,
        on_done,
        error_fallback,
    ) -> None:
        """Esegue la procedura di aux asincrono (`_run_aux_async`) di `BreakfastReportDialog`.

        Args:
            work_fn: Funzione callable o callback per work funzione (`work_fn`).
            on_done: Parametro relativo a su done (`on_done`).
            error_fallback: Parametro relativo a errore fallback (`error_fallback`).
        """
        if not self._run_async:
            on_done(work_fn())
            return
        self._set_action_buttons_enabled(False)
        worker = create_background_task(
            work_fn,
            error_fallback=error_fallback,
            parent=self,
        )

        def _wrapped(res):
            """Esegue l'operazione di wrapped (`_wrapped`) di `BreakfastReportDialog`.

            Args:
                res: Oggetto risultato restituito dall'operazione precedente.
            """
            self._aux_worker = None
            self._set_action_buttons_enabled(True)
            on_done(res)

        worker.result_ready.connect(_wrapped)
        self._aux_worker = worker
        worker.start()

    def export_excel(self) -> None:
        """Formatta e genera l'output per Excel (`export_excel`) di `BreakfastReportDialog`."""
        rep = self._build_report_from_table()
        if not rep.rooms:
            QMessageBox.warning(
                self,
                self.tr("Nessuna Camera"),
                self.tr("Non ci sono alloggi da esportare. Sincronizza prima dal PMS o aggiungi camere manualmente."),
            )
            return
        path = self._resolve_or_prompt_excel_path()
        if not path:
            return

        proceed, ignore_orphans = self._ensure_excel_unlocked_with_retry(path, require_write=True)
        if not proceed:
            return

        hotel_name = get_hotel_name()
        is_monday_turnover = BreakfastWeeklyExcelManager.needs_weekly_turnover(path, rep.service_date)
        if (not is_monday_turnover) and rep.service_date.weekday() == 0:
            is_monday_turnover = True
        send_turnover_mail = False
        turnover_recipients = ""
        if is_monday_turnover:
            send_choice, turnover_recipients = self._prompt_monday_turnover_email(rep)
            if send_choice is None:
                return
            send_turnover_mail = send_choice

        def _export_work() -> dict[str, Any]:
            """Formatta e genera l'output per work (`_export_work`) di `BreakfastReportDialog`.

            Returns:
                dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
            """
            turnover_note = (
                self._run_monday_turnover_email(rep, path, turnover_recipients)
                if is_monday_turnover and send_turnover_mail
                else ""
            )
            ok, msg = get_document_service_client().update_breakfast_weekly_excel(
                rep,
                excel_path=path,
                adult_price=self.adult_price,
                child_price=self.child_price,
                box_price=self.box_price,
                room_service_price=self.room_service_price,
                hotel_name=hotel_name,
                ignore_orphan_office_locks=ignore_orphans,
            )
            return {"ok": ok, "msg": msg, "note": turnover_note}

        def _finish_export(res: dict[str, Any]) -> None:
            """Esegue l'operazione di completamento esportazione (`_finish_export`) di `BreakfastReportDialog`.

            Args:
                res (dict[str, Any]): Oggetto risultato restituito dall'operazione precedente.
            """
            ok = bool(res.get("ok"))
            msg = str(res.get("msg") or "")
            note = str(res.get("note") or "")
            if ok:
                self._record_baseline_and_ledger(rep, channel="excel", recipients=os.path.basename(path))
                title = self.tr("Chiusura Settimanale Completata") if is_monday_turnover else self.tr("Excel Aggiornato")
                QMessageBox.information(self, title, f"{msg}{note}")
                return
            if any(k in msg.lower() for k in ("aperto", "bloccato", "in uso")) and self._prompt_excel_lock_retry(msg):
                self._run_aux_async(
                    _export_work,
                    _finish_export,
                    lambda exc: {"ok": False, "msg": str(exc), "note": ""},
                )
                return
            err_title = self.tr("Errore Chiusura Settimanale") if is_monday_turnover else self.tr("Errore Excel")
            QMessageBox.critical(self, err_title, msg)

        self._run_aux_async(
            _export_work,
            _finish_export,
            lambda exc: {"ok": False, "msg": str(exc), "note": ""},
        )

    def show_or_send_weekly_summary(self) -> None:
        """Avvia, configura o prepara oppure invio settimanale riepilogo (`show_or_send_weekly_summary`) di `BreakfastReportDialog`.
        """
        path = get_breakfast_excel_path()
        if not path:
            QMessageBox.warning(
                self,
                self.tr("File Non Trovato"),
                self.tr("File Excel settimanale non configurato o non presente."),
            )
            return

        proceed_summary, _ = self._ensure_excel_unlocked_with_retry(path, require_write=False)
        if not proceed_summary:
            return

        runner = BreakfastReportRunner(
            excel_manager_cls=BreakfastWeeklyExcelManager,
            pdf_generator_cls=BreakfastPdfGenerator,
        )
        hotel_name = get_hotel_name()
        today = date.today()
        last_sunday = today - timedelta(days=1) if today.weekday() == 0 else today

        ok, out_path, stats = runner.render_weekly_summary_image(path, sunday_date=last_sunday, hotel_name=hotel_name)
        if not ok:
            QMessageBox.critical(self, self.tr("Errore Screenshot"), f"Impossibile generare lo screenshot:\n{out_path}")
            return

        rec = get_breakfast_weekly_summary_recipients().strip()
        summary_msg = self.tr(
            "Screenshot ad alta risoluzione dell'intera settimana generato con successo!<br/><br/>"
            "• Totale Presenze Settimana: <b>{tot_pax} pax</b><br/>"
            "• Incasso Complessivo Colazioni: <b>€ {tot_cost:.2f}</b><br/>"
            "• Destinatario configurato: <b>{rec_info}</b><br/><br/>"
            "Vuoi aprire lo screenshot adesso e inviarlo via email alla Direzione?"
        ).format(
            tot_pax=stats.get("week_total_pax", 0),
            tot_cost=stats.get("week_total_cost", 0.0),
            rec_info=rec or "Nessuno (configuralo in Impostazioni)",
        )
        reply = QMessageBox.question(
            self,
            self.tr("Screenshot Settimanale Generato"),
            summary_msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )

        try:
            os.startfile(out_path)
        except Exception as exc:
            logger.debug("Could not auto-open weekly screenshot %s: %s", out_path, exc)

        if reply != QMessageBox.StandardButton.Yes:
            return
        if not rec:
            QMessageBox.warning(
                self,
                self.tr("Destinatario Mancante"),
                self.tr("Configura l'indirizzo email in Impostazioni -> PMS: Report Colazioni per inviare il riepilogo."),
            )
            return

        def _send_weekly_work() -> tuple[bool, str]:
            """Invia o notifica settimanale work (`_send_weekly_work`) di `BreakfastReportDialog`.

            Returns:
                tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
            """
            return runner.send_weekly_summary_archive(
                excel_path=path,
                image_path=out_path,
                stats=stats,
                sunday_date=last_sunday,
                recipients=rec,
                hotel_name=hotel_name,
            )

        def _on_weekly_sent(outcome: tuple[bool, str]) -> None:
            """Gestisce l'evento o il callback relativo a settimanale Posta Inviata (`_on_weekly_sent`) di `BreakfastReportDialog`.

            Args:
                outcome (tuple[bool, str]): Parametro relativo a esito (`outcome`).
            """
            ok_mail, mail_msg = outcome
            if ok_mail:
                QMessageBox.information(
                    self,
                    self.tr("Email Inviata"),
                    self.tr("Riepilogo settimanale inviato con successo a:\n{rec}").format(rec=rec),
                )
            else:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Invio Email"),
                    f"Impossibile inviare l'email:\n{mail_msg}",
                )

        self._run_aux_async(_send_weekly_work, _on_weekly_sent, lambda exc: (False, str(exc)))

    def export_pdf(self) -> Optional[str]:
        """Formatta e genera l'output per PDF (`export_pdf`) di `BreakfastReportDialog`.

        Returns:
            Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        rep = self._build_report_from_table()
        runner = BreakfastReportRunner(
            excel_manager_cls=BreakfastWeeklyExcelManager,
            pdf_generator_cls=BreakfastPdfGenerator,
        )
        ok, out_path = runner.generate_day_pdf(rep, hotel_name=get_hotel_name())
        if ok:
            try:
                os.startfile(out_path)
            except Exception:
                pass
            return out_path
        QMessageBox.critical(self, self.tr("Errore PDF"), f"Impossibile generare il PDF:\n{out_path}")
        return None

    def print_pdf(self) -> None:
        """Esegue l'operazione di stampa PDF (`print_pdf`) di `BreakfastReportDialog`."""
        rep = self._build_report_from_table()
        if not rep.rooms:
            QMessageBox.warning(
                self,
                self.tr("Nessuna Camera"),
                self.tr("Non ci sono alloggi da stampare. Sincronizza prima dal PMS o aggiungi camere manualmente."),
            )
            return

        runner = BreakfastReportRunner(
            excel_manager_cls=BreakfastWeeklyExcelManager,
            pdf_generator_cls=BreakfastPdfGenerator,
        )
        ok, msg = runner.print_day_pdf(rep, hotel_name=get_hotel_name())
        if ok:
            self._record_baseline_and_ledger(rep, channel="print", recipients="Stampante locale")
            QMessageBox.information(self, self.tr("Stampa Inviata"), msg)
        else:
            QMessageBox.critical(self, self.tr("Errore Stampa"), f"Impossibile stampare il report:\n{msg}")

    def open_email_dialog(self) -> None:
        """Avvia, configura o prepara email finestra di dialogo (`open_email_dialog`) di `BreakfastReportDialog`.
        """
        rep = self._build_report_from_table()
        hotel_name = get_hotel_name()
        runner = BreakfastReportRunner(
            excel_manager_cls=BreakfastWeeklyExcelManager,
            pdf_generator_cls=BreakfastPdfGenerator,
        )
        ok, out_path = runner.generate_day_pdf(rep, hotel_name=hotel_name)
        if not ok:
            QMessageBox.critical(self, self.tr("Errore PDF"), f"Impossibile generare il PDF da allegare all'email:\n{out_path}")
            return

        dialog = BreakfastEmailSendDialog(
            report=rep,
            pdf_path=out_path,
            hotel_name=hotel_name,
            parent=self,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
        )
        dialog.exec()

    def open_whatsapp_dialog(self) -> None:
        """Apre il dialogo di invio WhatsApp allegando il PDF del Report Colazioni completo di Forecast (`open_whatsapp_dialog`)."""
        rep = self._build_report_from_table()
        hotel_name = get_hotel_name()
        runner = BreakfastReportRunner(
            excel_manager_cls=BreakfastWeeklyExcelManager,
            pdf_generator_cls=BreakfastPdfGenerator,
        )
        ok, out_path = runner.generate_day_pdf(rep, hotel_name=hotel_name)
        if not ok:
            QMessageBox.critical(
                self,
                self.tr("Errore PDF"),
                self.tr("Impossibile generare il PDF da inviare via WhatsApp:\n{err}").format(err=out_path),
            )
            return

        raw_recipient = get_breakfast_whatsapp_recipients().strip()
        same_day = rep.service_date <= date.today()
        body = rep.format_whatsapp_message(hotel_name=hotel_name, same_day_effective=same_day)
        dialog = create_messaging_send_dialog(
            provider=WhatsAppProvider(),
            raw_recipient=raw_recipient,
            message_text=body,
            default_prefix="39",
            doc_reference=f"Colazioni {rep.service_date:%d/%m/%Y}",
            parent=self,
            attachment_path=out_path,
            allow_multiple_recipients=True,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            sent_to = (
                dialog.recipient_input.text().strip()
                if hasattr(dialog, "recipient_input")
                else raw_recipient
            )
            self._record_baseline_and_ledger(rep, channel="whatsapp", recipients=sent_to)

    def open_multi_channel_dialog(self) -> None:
        """Apre il dialogo di invio combinato Email + WhatsApp multi-destinatario con PDF allegato (`open_multi_channel_dialog`)."""
        rep = self._build_report_from_table()
        hotel_name = get_hotel_name()
        runner = BreakfastReportRunner(
            excel_manager_cls=BreakfastWeeklyExcelManager,
            pdf_generator_cls=BreakfastPdfGenerator,
        )
        ok, out_path = runner.generate_day_pdf(rep, hotel_name=hotel_name)
        if not ok:
            QMessageBox.critical(
                self,
                self.tr("Errore PDF"),
                self.tr("Impossibile generare il PDF per l'invio multicanale:\n{err}").format(err=out_path),
            )
            return

        dialog = BreakfastMultiChannelSendDialog(
            report=rep,
            pdf_path=out_path,
            hotel_name=hotel_name,
            parent=self,
            adult_price=self.adult_price,
            child_price=self.child_price,
            box_price=self.box_price,
            room_service_price=self.room_service_price,
        )
        dialog._run_async = self._run_async
        dialog.exec()

    def insert_charges_to_pms(self) -> None:
        """Sincronizza sul PMS TeamSystem gli addebiti di colazioni extra e Room Service (`insert_charges_to_pms`).

        Esegue prima le eventuali rimozioni rilevate rispetto alla baseline (es. Room Service disattivato o
        colazioni extra portate a zero / modificate) e successivamente gli inserimenti idempotenti sui conti aperti.
        """
        if self._worker is not None and self._worker.isRunning():
            return

        rep = self._build_report_from_table()
        if not rep.rooms:
            QMessageBox.warning(
                self,
                self.tr("Nessuna Camera"),
                self.tr("Sincronizza prima il report dal PMS per poter inserire addebiti sui conti."),
            )
            return

        try:
            pos_mapping = load_breakfast_settings()
        except Exception:
            pos_mapping = {}
        self._cached_pos_mapping = pos_mapping

        charges, to_delete_charges, to_replace_delete_charges, unlinked_rooms = self._compute_pms_charge_diff(
            rep,
            pos_mapping,
        )
        all_deletions = [*to_delete_charges, *to_replace_delete_charges]
        used_fallback_scan = False
        if not charges and not all_deletions:
            fallback_candidates = build_breakfast_pms_removal_candidates(rep, pos_mapping=pos_mapping)
            if fallback_candidates:
                all_deletions = fallback_candidates
                used_fallback_scan = True

        if not charges and not all_deletions:
            extra_note = ""
            if unlinked_rooms:
                nums = ", ".join(f"#{r.room_number}" for r in unlinked_rooms)
                extra_note = self.tr(
                    "\n\nNota: le camere aggiunte manualmente senza prenotazione PMS ({nums}) non possono essere addebitate automaticamente."
                ).format(nums=nums)
            QMessageBox.information(
                self,
                self.tr("Nessun Addebito Extra da Sincronizzare"),
                self.tr(
                    "Non risultano colazioni extra su prenotazioni Room Only né supplementi Room Service "
                    "da inserire o rimuovere sul PMS TeamSystem.{extra_note}"
                ).format(extra_note=extra_note),
            )
            return

        def _fmt_charge_li(ch: Any) -> str:
            """Formatta una riga HTML riepilogativa per conferma operatore (`_fmt_charge_li`).

            Args:
                ch (Any): Oggetto `PmsBillChargeItem` da mostrare nel riepilogo.

            Returns:
                str: Elemento `<li>...</li>` formattato in HTML.
            """
            who = f" — {ch.booker_name}" if ch.booker_name else ""
            return (
                f"<li><b>Camera #{ch.room_number}</b>{who}: "
                f"<b>{ch.description}</b> ({ch.quantity}× € {ch.unit_price_eur:.2f} = <b>€ {ch.total_eur:.2f}</b>) "
                f"— Reparto: <i>{ch.charge_category_name}</i></li>"
            )

        sections_html: list[str] = []
        if all_deletions:
            del_items_html = "".join(_fmt_charge_li(ch) for ch in all_deletions)
            if used_fallback_scan:
                sections_html.append(
                    self.tr(
                        "<b>Verifica e rimozione eventuali addebiti residui ({count} voci controllate)</b> "
                        "(data competenza <b>{svc_date}</b>):<ul>{items}</ul>"
                    ).format(
                        count=len(all_deletions),
                        svc_date=rep.service_date.strftime("%d/%m/%Y"),
                        items=del_items_html,
                    )
                )
            else:
                sections_html.append(
                    self.tr(
                        "<span style='color:#b91c1c;'><b>Rimozioni da conti aperti ({count})</b></span> "
                        "(data competenza <b>{svc_date}</b>):<ul>{items}</ul>"
                    ).format(
                        count=len(all_deletions),
                        svc_date=rep.service_date.strftime("%d/%m/%Y"),
                        items=del_items_html,
                    )
                )

        if charges:
            grand_total = sum(float(ch.total_eur) for ch in charges)
            ins_items_html = "".join(_fmt_charge_li(ch) for ch in charges)
            sections_html.append(
                self.tr(
                    "<b>Inserimenti / Conferme su conti aperti ({count}, totale € {total:.2f})</b> "
                    "(data competenza <b>{svc_date}</b>):<ul>{items}</ul>"
                    "Gli addebiti già presenti sul conto PMS verranno saltati automaticamente (controllo anti-duplicati)."
                ).format(
                    count=len(charges),
                    total=round(grand_total, 2),
                    svc_date=rep.service_date.strftime("%d/%m/%Y"),
                    items=ins_items_html,
                )
            )

        unlinked_html = ""
        if unlinked_rooms:
            u_nums = ", ".join(f"#{r.room_number}" for r in unlinked_rooms)
            unlinked_html = (
                f"<br/><span style='color:#b45309;'>⚠️ Escluse (senza link prenotazione PMS): {u_nums}</span>"
            )

        confirm_msg = "".join(sections_html) + unlinked_html + self.tr(
            "<br/><br/>Vuoi procedere con la sincronizzazione in PMS?"
        )
        reply = QMessageBox.question(
            self,
            self.tr("Conferma Sincronizzazione Addebiti su PMS"),
            confirm_msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        # Salva nel DB gli override manuali (senza alterare la baseline di invio Email/WhatsApp)
        self._record_baseline_and_ledger(
            rep,
            channel="pms_charges",
            recipients="TeamSystem PMS",
            record_dispatch=False,
        )

        total_ops = len(all_deletions) + len(charges)
        headless_override = not self.headless_check.isChecked()
        self._set_action_buttons_enabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, max(total_ops, 1) + 2)
        self.progress_bar.setValue(1)
        self.progress_label.setVisible(True)
        self.progress_label.setText(self.tr("Sincronizzazione addebiti con il PMS TeamSystem..."))

        def _insert_work(progress_cb=None):
            """Esegue in sequenza rimozioni e inserimenti batch degli addebiti sul PMS TeamSystem (`_insert_work`).

            Args:
                progress_cb: Callback opzionale `(step, total, message)`.

            Returns:
                PmsBillChargesBatchResult: Risultato combinato dell'operazione sul PMS.
            """
            del_res = None
            ins_res = None

            if all_deletions:
                if self.pms_service is not None:
                    client = self.pms_service.get_client(headless_override=headless_override)
                    if hasattr(client, "delete_bill_charges"):
                        del_res = client.delete_bill_charges(
                            all_deletions,
                            progress_cb=progress_cb,
                            operator_confirmed=True,
                        )
                else:
                    del_res = get_pms_service_client().delete_bill_charges(
                        all_deletions,
                        operator_confirmed=True,
                        headless=headless_override,
                        progress_cb=progress_cb,
                    )

            if charges:
                if self.pms_service is not None:
                    client = self.pms_service.get_client(headless_override=headless_override)
                    ins_res = client.insert_bill_charges(charges, progress_cb=progress_cb)
                else:
                    ins_res = get_pms_service_client().insert_bill_charges(
                        charges,
                        operator_confirmed=True,
                        headless=headless_override,
                        progress_cb=progress_cb,
                    )

            if del_res is not None and ins_res is not None:
                merged_items = tuple(getattr(del_res, "items", ()) or ()) + tuple(
                    getattr(ins_res, "items", ()) or ()
                )
                merged_err = int(getattr(del_res, "error_count", 0) or 0) + int(
                    getattr(ins_res, "error_count", 0) or 0
                )
                err_msgs = [
                    str(m)
                    for m in (
                        getattr(del_res, "error_message", None),
                        getattr(ins_res, "error_message", None),
                    )
                    if m
                ]
                return PmsBillChargesBatchResult(
                    success=(merged_err == 0 and bool(getattr(del_res, "success", True)) and bool(getattr(ins_res, "success", True))),
                    inserted_count=int(getattr(ins_res, "inserted_count", 0) or 0),
                    deleted_count=int(getattr(del_res, "deleted_count", 0) or 0),
                    skipped_duplicate_count=int(getattr(ins_res, "skipped_duplicate_count", 0) or 0),
                    error_count=merged_err,
                    items=merged_items,
                    error_message="; ".join(err_msgs) if err_msgs else None,
                    execution_time_sec=round(
                        float(getattr(del_res, "execution_time_sec", 0.0) or 0.0)
                        + float(getattr(ins_res, "execution_time_sec", 0.0) or 0.0),
                        2,
                    ),
                )
            if ins_res is not None:
                return ins_res
            if del_res is not None:
                return del_res
            return PmsBillChargesBatchResult(success=True)

        def _on_done(result) -> None:
            """Presenta all'operatore il riepilogo di inserimenti, rimozioni, saltati ed errori (`_on_done`).

            Args:
                result: Oggetto `PmsBillChargesBatchResult` oppure errore testuale di fallback.
            """
            self._worker = None
            self._set_action_buttons_enabled(True)
            self.progress_bar.setVisible(False)
            self.progress_label.setVisible(False)

            if isinstance(result, str):
                QMessageBox.critical(
                    self,
                    self.tr("Errore Sincronizzazione Addebiti PMS"),
                    self.tr("Impossibile completare l'operazione sul PMS:\n{err}").format(err=result),
                )
                return

            result_items = tuple(getattr(result, "items", ()) or ())
            if int(getattr(result, "error_count", 0) or 0) == 0 and bool(getattr(result, "success", True)):
                self._pms_charge_baseline = {
                    self._charge_baseline_key(ch): ch for ch in charges
                }
                self._refresh_summary_and_pending()

            detail_lines: list[str] = []
            not_found_count = 0
            for it in result_items:
                status = str(getattr(it, "status", "") or "")
                if status == "INSERTED":
                    icon = "✅"
                elif status == "DELETED":
                    icon = "🗑️"
                elif status == "NOT_FOUND":
                    icon = "ℹ️"
                    not_found_count += 1
                elif status == "SKIPPED_DUPLICATE":
                    icon = "⏭️"
                else:
                    icon = "❌"
                detail_lines.append(
                    f"{icon} Camera #{it.room_number} — {it.description} ({it.quantity}× € {it.unit_price_eur:.2f}): {it.message}"
                )

            ins_count = int(getattr(result, "inserted_count", 0) or 0)
            del_count = int(getattr(result, "deleted_count", 0) or 0)
            skip_count = int(getattr(result, "skipped_duplicate_count", 0) or 0)
            err_count = int(getattr(result, "error_count", 0) or 0)

            summary_parts = [
                self.tr("Operazione completata in {sec:.1f}s:").format(
                    sec=float(getattr(result, "execution_time_sec", 0.0) or 0.0)
                ),
                self.tr("• Inseriti sul conto PMS: {ins}").format(ins=ins_count),
                self.tr("• Rimossi dal conto PMS: {rem}").format(rem=del_count),
                self.tr("• Già presenti (saltati): {skip}").format(skip=skip_count),
            ]
            if not_found_count > 0:
                summary_parts.append(
                    self.tr("• Non trovati / già assenti sul conto: {nf}").format(nf=not_found_count)
                )
            summary_parts.append(self.tr("• Errori: {err}").format(err=err_count))

            full_text = "\n".join(summary_parts)
            if detail_lines:
                full_text += "\n\n" + "\n".join(detail_lines)
            elif getattr(result, "error_message", None):
                full_text += f"\n\nDettaglio: {result.error_message}"

            if err_count > 0 or not getattr(result, "success", False):
                QMessageBox.warning(self, self.tr("Sincronizzazione Addebiti PMS — Completata con Avvisi"), full_text)
            elif del_count > 0 and ins_count == 0:
                QMessageBox.information(self, self.tr("Addebiti Rimossi dal PMS"), full_text)
            else:
                QMessageBox.information(self, self.tr("Addebiti Sincronizzati su PMS"), full_text)

        if not self._run_async:
            try:
                _on_done(_insert_work())
            except Exception as exc:
                _on_done(str(exc))
            return

        worker = create_background_task(
            _insert_work,
            pass_progress_cb=True,
            initial_step=(1, max(total_ops, 1) + 2, "Connessione Layer 1 API TeamSystem PMS..."),
            error_fallback=lambda exc: str(exc),
            parent=self,
        )
        worker.step_progress.connect(self._on_sync_progress)
        worker.result_ready.connect(_on_done)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _set_action_buttons_enabled(self, enabled: bool) -> None:
        """Imposta e aggiorna action pulsanti abilitato (`_set_action_buttons_enabled`) di `BreakfastReportDialog`.

        Args:
            enabled (bool): Parametro relativo a abilitato (`enabled`).
        """
        for attr in (
            "sync_btn",
            "btn_insert_pms",
            "btn_excel",
            "btn_pdf",
            "btn_print",
            "btn_email",
            "btn_whatsapp",
            "btn_send_all",
            "btn_weekly_summary",
            "excel_btn",
            "pdf_btn",
            "print_btn",
            "email_btn",
            "weekly_btn",
        ):
            btn = getattr(self, attr, None)
            if btn is not None and hasattr(btn, "setEnabled"):
                btn.setEnabled(enabled)

    def closeEvent(self, event) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `BreakfastReportDialog` arrestando eventuali task attivi.

        Args:
            event: Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        from core.ui_ports import stop_background_task

        self._worker = stop_background_task(getattr(self, "_worker", None))
        self._aux_worker = stop_background_task(getattr(self, "_aux_worker", None))
        if hasattr(self, "history_widget") and hasattr(self.history_widget, "shutdown"):
            self.history_widget.shutdown()
        super().closeEvent(event)
