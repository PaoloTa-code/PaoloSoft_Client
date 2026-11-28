"""Finestra operatore a 2 step per registrare caparre ed emettere documenti fiscali via API multi-PMS (`DepositEmitDialog`)."""
from __future__ import annotations

from typing import Any, Callable, Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client import PaoloSoftApiClient
from core.exceptions import PaoloSoftRuntimeError, ServiceApiError

_FISCAL_TYPE_LABELS = {
    "NON_FISCAL": "Ricevuta Non Fiscale / Caparra",
    "RECEIPT": "Ricevuta / Documento Fiscale",
    "INVOICE": "Fattura Anticipata / Caparra",
}


class DepositEmitDialog(QDialog):
    """Dialog PyQt6 a 2 step per preparare ed emettere caparre o documenti fiscali senza aprire TeamSystem (`DepositEmitDialog`).

    Signals:
        deposit_completed (dict): Emesso quando `/api/v1/pms/deposits/emit` completa bozza o emissione definitiva.
    """

    deposit_completed = pyqtSignal(dict)

    def __init__(
        self,
        *,
        reservation_id: Optional[str] = None,
        reservation_code: Optional[str] = None,
        guest_name: str = "",
        expected_amount: float = 0.0,
        payment_card_circuit: Optional[str] = None,
        default_note: str = "",
        api_client: Optional[PaoloSoftApiClient] = None,
        client_factory: Optional[Callable[[], PaoloSoftApiClient]] = None,
        auto_prepare: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il dialog a due step `prepare` -> `emit` rispettando la tutela fiscale (`DepositEmitDialog`).

        Args:
            reservation_id (Optional[str]): ID interno prenotazione sul PMS se noto.
            reservation_code (Optional[str]): Codice prenotazione PMS leggibile.
            guest_name (str): Nominativo ospite per riepilogo operatore.
            expected_amount (float): Importo caparra verificato espresso in Euro.
            payment_card_circuit (Optional[str]): Eventuale circuito carta (es. `VISA`, `MASTERCARD`).
            default_note (str): Nota iniziale suggerita per il documento.
            api_client (Optional[PaoloSoftApiClient]): Client SDK condiviso opzionale.
            client_factory (Optional[Callable[[], PaoloSoftApiClient]]): Factory client opzionale per i test.
            auto_prepare (bool): Se `True`, esegue subito la preparazione (`/deposits/prepare`) se è indicato codice o ID.
            parent (Optional[QWidget]): Widget genitore opzionale.
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Gestione Caparra & Documenti Fiscali PMS"))
        self.setMinimumWidth(620)

        self._owns_client = api_client is None
        self._api_client = api_client
        self._client_factory = client_factory or PaoloSoftApiClient.from_active_config
        self._initial_circuit = (payment_card_circuit or "").strip() or None
        self._prepared_data: dict[str, Any] = {}
        self.emit_result: Optional[dict[str, Any]] = None

        self._setup_ui(
            reservation_id=reservation_id or "",
            reservation_code=reservation_code or "",
            guest_name=guest_name,
            expected_amount=expected_amount,
            default_note=default_note,
        )
        if auto_prepare and (reservation_id or reservation_code):
            self.prepare_deposit()

    def _get_client(self) -> PaoloSoftApiClient:
        """Restituisce il client SDK verso il Server (`_get_client`).

        Returns:
            PaoloSoftApiClient: Client HTTP attivo.
        """
        if self._api_client is None:
            self._api_client = self._client_factory()
        return self._api_client

    def _setup_ui(
        self,
        *,
        reservation_id: str,
        reservation_code: str,
        guest_name: str,
        expected_amount: float,
        default_note: str,
    ) -> None:
        """Costruisce i controlli di ricerca prenotazione, riepilogo casse/duplicati ed emissione a due pulsanti (`_setup_ui`).

        Args:
            reservation_id (str): ID interno PMS iniziale.
            reservation_code (str): Codice prenotazione PMS iniziale.
            guest_name (str): Nome ospite iniziale.
            expected_amount (float): Importo iniziale in Euro.
            default_note (str): Nota predefinita.
        """
        root = QVBoxLayout(self)
        root.setSpacing(10)

        # Header provider
        self.provider_lbl = QLabel(self.tr("PMS: verifica in corso..."))
        self.provider_lbl.setStyleSheet(
            "background-color: #f1f5f9; color: #0f172a; padding: 6px 10px; "
            "border-radius: 5px; font-weight: bold;"
        )
        root.addWidget(self.provider_lbl)

        # Step 1: Dati Prenotazione & Prepare
        src_group = QGroupBox(self.tr("1. Prenotazione e Importo"))
        src_form = QFormLayout(src_group)
        src_form.setSpacing(6)

        code_row = QHBoxLayout()
        self.res_code_input = QLineEdit(reservation_code)
        self.res_code_input.setPlaceholderText("Es. 2026-0142 o hash")
        self.res_id_input = QLineEdit(reservation_id)
        self.res_id_input.setPlaceholderText("ID interno PMS (opzionale)")
        self.prepare_btn = QPushButton(self.tr("🔍 Carica Casse e Controlla Caparre"))
        self.prepare_btn.clicked.connect(self.prepare_deposit)
        code_row.addWidget(self.res_code_input, 2)
        code_row.addWidget(self.res_id_input, 1)
        code_row.addWidget(self.prepare_btn)
        src_form.addRow(self.tr("Codice / ID Prenotazione:"), code_row)

        self.guest_lbl = QLabel(guest_name or "-")
        src_form.addRow(self.tr("Intestatario / Ospite:"), self.guest_lbl)

        self.amount_spin = QDoubleSpinBox()
        self.amount_spin.setRange(0.01, 999999.99)
        self.amount_spin.setDecimals(2)
        self.amount_spin.setSuffix(" €")
        self.amount_spin.setValue(max(0.01, float(expected_amount or 0.01)))
        src_form.addRow(self.tr("Importo Caparra:"), self.amount_spin)

        root.addWidget(src_group)

        # Warning duplicato
        self.duplicate_banner = QLabel()
        self.duplicate_banner.setWordWrap(True)
        self.duplicate_banner.setVisible(False)
        self.duplicate_banner.setStyleSheet(
            "background-color: #fffbeb; color: #92400e; border: 1px solid #fde68a; "
            "border-radius: 6px; padding: 8px; font-weight: bold;"
        )
        root.addWidget(self.duplicate_banner)

        self.allow_dup_cb = QCheckBox(self.tr("Consenti inserimento anche se è già presente una caparra dello stesso importo"))
        self.allow_dup_cb.setVisible(False)
        root.addWidget(self.allow_dup_cb)

        # Step 2: Parametri Documento & Cassa
        emit_group = QGroupBox(self.tr("2. Parametri Contabili e Documento Fiscale"))
        emit_form = QFormLayout(emit_group)
        emit_form.setSpacing(6)

        self.cash_desk_combo = QComboBox()
        emit_form.addRow(self.tr("Cassa PMS:"), self.cash_desk_combo)

        self.payment_method_combo = QComboBox()
        emit_form.addRow(self.tr("Metodo di Pagamento:"), self.payment_method_combo)

        self.fiscal_type_combo = QComboBox()
        for code, lbl in _FISCAL_TYPE_LABELS.items():
            self.fiscal_type_combo.addItem(self.tr(lbl), code)
        self.fiscal_type_combo.currentIndexChanged.connect(self._on_fiscal_type_changed)
        emit_form.addRow(self.tr("Tipologia Documento:"), self.fiscal_type_combo)

        self.vat_input = QLineEdit()
        self.vat_input.setPlaceholderText("ID / Codice aliquota IVA opzionale sul PMS")
        self.vat_input.setEnabled(False)
        emit_form.addRow(self.tr("Aliquota IVA (opzionale):"), self.vat_input)

        self.note_input = QLineEdit(default_note)
        self.note_input.setPlaceholderText("Nota caparra / riferimento pagamento Teya")
        emit_form.addRow(self.tr("Note Documento:"), self.note_input)

        self.send_mail_cb = QCheckBox(self.tr("Invia ricevuta automaticamente via email dal PMS (se supportato)"))
        emit_form.addRow("", self.send_mail_cb)

        self.existing_lbl = QLabel(self.tr("Nessuna preparazione eseguita."))
        self.existing_lbl.setWordWrap(True)
        self.existing_lbl.setStyleSheet("color: #475569; font-size: 11px;")
        emit_form.addRow(self.tr("Depositi già presenti:"), self.existing_lbl)

        root.addWidget(emit_group)

        self.status_frame = QFrame()
        self.status_frame.setVisible(False)
        st_layout = QVBoxLayout(self.status_frame)
        self.status_lbl = QLabel()
        self.status_lbl.setWordWrap(True)
        st_layout.addWidget(self.status_lbl)
        root.addWidget(self.status_frame)

        # Azioni finali con netta distinzione tra Bozza ed Emissione Fiscale
        actions = QHBoxLayout()
        self.close_btn = QPushButton(self.tr("Chiudi"))
        self.close_btn.clicked.connect(self.reject)

        self.draft_btn = QPushButton(self.tr("💾 Salva in Bozza (Assistito)"))
        self.draft_btn.setStyleSheet(
            "background-color: #0284c7; color: white; font-weight: bold; padding: 7px 14px; border-radius: 4px;"
        )
        self.draft_btn.clicked.connect(lambda: self.submit_deposit(draft=True))

        self.emit_btn = QPushButton(self.tr("🧾 Emetti Documento Fiscale"))
        self.emit_btn.setStyleSheet(
            "background-color: #c2410c; color: white; font-weight: bold; padding: 7px 14px; border-radius: 4px;"
        )
        self.emit_btn.clicked.connect(lambda: self.submit_deposit(draft=False))

        actions.addWidget(self.close_btn)
        actions.addStretch(1)
        actions.addWidget(self.draft_btn)
        actions.addWidget(self.emit_btn)
        root.addLayout(actions)

    def _on_fiscal_type_changed(self) -> None:
        """Abilita il campo aliquota IVA quando è selezionata l'emissione fattura (`_on_fiscal_type_changed`)."""
        ft = str(self.fiscal_type_combo.currentData() or "NON_FISCAL")
        self.vat_input.setEnabled(ft in ("INVOICE", "RECEIPT"))

    def prepare_deposit(self) -> bool:
        """Esegue lo Step 1 chiamando `/api/v1/pms/deposits/prepare` e popola casse/metodi/avvisi (`prepare_deposit`).

        Returns:
            bool: `True` se la preparazione è riuscita.
        """
        res_id = self.res_id_input.text().strip() or None
        res_code = self.res_code_input.text().strip() or None
        if not res_id and not res_code:
            QMessageBox.warning(
                self,
                self.tr("Dati mancanti"),
                self.tr("Inserisci almeno il Codice Prenotazione o l'ID interno PMS prima di preparare la caparra."),
            )
            return False

        try:
            prep = self._get_client().pms.prepare_deposit(
                {
                    "reservation_id": res_id,
                    "reservation_code": res_code,
                    "expected_amount": float(self.amount_spin.value()),
                    "payment_card_circuit": self._initial_circuit,
                    "currency": "EUR",
                }
            )
        except ServiceApiError as exc:
            self._show_error(str(exc), error_code=exc.error_code)
            return False
        except PaoloSoftRuntimeError as exc:
            self._show_error(str(exc))
            return False

        self._prepared_data = dict(prep or {})
        provider_name = str(prep.get("provider") or "pms").upper()
        self.provider_lbl.setText(self.tr("PMS Attivo: {prov} — Dati sincronizzati").format(prov=provider_name))
        if prep.get("reservation_id"):
            self.res_id_input.setText(str(prep["reservation_id"]))
        if prep.get("reservation_code"):
            self.res_code_input.setText(str(prep["reservation_code"]))

        guest_text = str(prep.get("customer_name") or prep.get("main_guest_name") or "-")
        self.guest_lbl.setText(guest_text)

        self.cash_desk_combo.clear()
        desks = list(prep.get("cash_desks") or [])
        rec_desk = prep.get("recommended_cash_desk_id")
        rec_desk_idx = 0
        for idx, d in enumerate(desks):
            label = f"{d.get('name') or d.get('code') or d.get('cash_desk_id')} ({d.get('code') or ''})".strip()
            self.cash_desk_combo.addItem(label, d.get("cash_desk_id"))
            if rec_desk and d.get("cash_desk_id") == rec_desk:
                rec_desk_idx = idx
        if self.cash_desk_combo.count() > 0:
            self.cash_desk_combo.setCurrentIndex(rec_desk_idx)

        self.payment_method_combo.clear()
        methods = list(prep.get("payment_methods") or [])
        rec_pm = prep.get("recommended_payment_method_id")
        rec_pm_idx = 0
        for idx, m in enumerate(methods):
            self.payment_method_combo.addItem(str(m.get("name") or m.get("payment_id")), m.get("payment_id"))
            if rec_pm and m.get("payment_id") == rec_pm:
                rec_pm_idx = idx
        if self.payment_method_combo.count() > 0:
            self.payment_method_combo.setCurrentIndex(rec_pm_idx)

        self.fiscal_type_combo.clear()
        for code in list(prep.get("supported_fiscal_types") or ["NON_FISCAL", "RECEIPT", "INVOICE"]):
            self.fiscal_type_combo.addItem(self.tr(_FISCAL_TYPE_LABELS.get(code, code)), code)
        self._on_fiscal_type_changed()

        existing = list(prep.get("existing_deposits") or [])
        if existing:
            parts = []
            for dep in existing:
                amt = dep.get("totalAmount")
                amt_eur = f"€ {float(amt) / 100.0:.2f}" if isinstance(amt, (int, float)) else "?"
                parts.append(f"{dep.get('documentNumber') or dep.get('id') or 'Deposito'} ({amt_eur})")
            self.existing_lbl.setText(", ".join(parts))
        else:
            self.existing_lbl.setText(self.tr("Nessuna caparra registrata sulla prenotazione."))

        dup = bool(prep.get("equivalent_exists"))
        self.duplicate_banner.setVisible(dup)
        self.allow_dup_cb.setVisible(dup)
        if dup:
            self.duplicate_banner.setText(
                self.tr(
                    "⚠️ Attenzione: risulta già presente una caparra con lo stesso importo su questa prenotazione. "
                    "Verifica prima di procedere per evitare duplicati contabili."
                )
            )
            self.allow_dup_cb.setChecked(False)

        self.status_frame.setVisible(False)
        return bool(prep.get("ok"))

    def submit_deposit(
        self,
        *,
        draft: bool,
        bypass_confirm_prompt: bool = False,
    ) -> Optional[dict[str, Any]]:
        """Esegue lo Step 2 chiamando `/api/v1/pms/deposits/emit` in bozza o emissione fiscale definitiva (`submit_deposit`).

        Args:
            draft (bool): Se `True` salva come bozza non emessa; se `False` richiede conferma esplicita operatore.
            bypass_confirm_prompt (bool): Solo per test automatizzati che validano il payload dopo conferma.

        Returns:
            Optional[dict[str, Any]]: Risposta restituita dal Server oppure `None` se annullato/bloccato.
        """
        amount = float(self.amount_spin.value())
        fiscal_type = str(self.fiscal_type_combo.currentData() or "NON_FISCAL")
        cash_desk_id = self.cash_desk_combo.currentData()
        payment_active_id = self.payment_method_combo.currentData()

        operator_confirmed = False
        if not draft:
            if not bypass_confirm_prompt:
                answer = QMessageBox.warning(
                    self,
                    self.tr("Conferma Obbligatoria Emissione Documento"),
                    self.tr(
                        "Stai per EMETTERE IN DEFINITIVO il seguente documento sul PMS:\n\n"
                        "• Tipologia: {ftype}\n"
                        "• Importo: € {amount:.2f}\n"
                        "• Cassa: {desk}\n"
                        "• Ospite: {guest}\n\n"
                        "Confermi l'emissione fiscale/contabile definitiva?"
                    ).format(
                        ftype=self.fiscal_type_combo.currentText(),
                        amount=amount,
                        desk=self.cash_desk_combo.currentText() or "-",
                        guest=self.guest_lbl.text() or "-",
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if answer != QMessageBox.StandardButton.Yes:
                    return None
            operator_confirmed = True

        payload = {
            "amount": amount,
            "reservation_id": self.res_id_input.text().strip() or None,
            "reservation_code": self.res_code_input.text().strip() or None,
            "currency": "EUR",
            "fiscal_type": fiscal_type,
            "draft": bool(draft),
            "operator_confirmed_fiscal_emission": bool(operator_confirmed),
            "idempotency_key": self._prepared_data.get("idempotency_key") or None,
            "cash_desk_id": str(cash_desk_id) if cash_desk_id else None,
            "customer_id": self._prepared_data.get("customer_id") or None,
            "payment_active_id": str(payment_active_id) if payment_active_id else None,
            "payment_card_circuit": self._initial_circuit,
            "note": self.note_input.text().strip(),
            "vat_id": self.vat_input.text().strip() or None,
            "send_receipt_by_mail": self.send_mail_cb.isChecked() if not draft else None,
            "allow_duplicate_override": self.allow_dup_cb.isChecked(),
        }

        try:
            res = self._get_client().pms.emit_deposit(payload)
        except ServiceApiError as exc:
            self._show_error(str(exc), error_code=exc.error_code)
            return None
        except PaoloSoftRuntimeError as exc:
            self._show_error(str(exc))
            return None

        self.emit_result = dict(res or {})
        self.status_frame.setVisible(True)
        if res.get("ok"):
            self.status_frame.setStyleSheet(
                "background-color: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 8px;"
            )
            self.status_lbl.setStyleSheet("color: #166534; font-weight: bold;")
            doc_num = res.get("document_number") or res.get("deposit_document_id") or ""
            suffix = f" ({doc_num})" if doc_num else ""
            self.status_lbl.setText(f"✅ {res.get('message') or 'Operazione completata'}{suffix}")
            self.deposit_completed.emit(self.emit_result)
        else:
            self._show_error(str(res.get("message") or "Operazione rifiutata dal PMS."), error_code=res.get("error_code"))
        return self.emit_result

    def _show_error(self, message: str, *, error_code: Optional[str] = None) -> None:
        """Mostra nel pannello inferiore l'errore restituito dal Server con indicazione chiara (`_show_error`).

        Args:
            message (str): Testo dell'errore ricevuto.
            error_code (Optional[str]): Eventuale codice strutturato dell'errore API.
        """
        prefix = f"[{error_code}] " if error_code else ""
        self.status_frame.setVisible(True)
        self.status_frame.setStyleSheet(
            "background-color: #fef2f2; border: 1px solid #fecaca; border-radius: 6px; padding: 8px;"
        )
        self.status_lbl.setStyleSheet("color: #991b1b; font-weight: bold;")
        self.status_lbl.setText(f"❌ {prefix}{message}")

    def closeEvent(self, event) -> None:
        """Chiude il client HTTP proprietario alla chiusura della finestra (`closeEvent`).

        Args:
            event: Evento Qt `QCloseEvent`.
        """
        if self._owns_client and self._api_client is not None:
            self._api_client.close()
        super().closeEvent(event)
