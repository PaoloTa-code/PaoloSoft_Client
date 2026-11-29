"""Modulo `ui/settings/signature_dialog.py` dedicato a firma email finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from typing import Optional
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QCheckBox,
    QHBoxLayout,
    QPushButton,
    QTabWidget,
    QPlainTextEdit,
    QDialogButtonBox,
    QMessageBox,
    QTextEdit,
    QWidget,
)
from microservices.clients.email_client import EmailServiceClient
from services.email import generate_signature_html


class EmailSignatureDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `EmailSignatureDialog` per la gestione di email firma email finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        _use_lightweight_preview (bool): Parametro relativo a utilizzo leggero anteprima (`_use_lightweight_preview`).
        signature_id: Identificativo univoco relativo a firma email (`signature_id`).
        operator_name_input: Parametro relativo a operatore nome input (`operator_name_input`).
        department_input: Parametro relativo a department input (`department_input`).
        sort_order_spin: Parametro relativo a ordinamento ordine controllo numerico (`sort_order_spin`).
        is_default_cb: Funzione callable o callback per verifica predefinito callback (`is_default_cb`).
        reset_template_btn: Parametro relativo a reimpostazione modello (template) pulsante (`reset_template_btn`).
        content_tabs: Parametro relativo a contenuto schede UI (`content_tabs`).
        web_view: Parametro relativo a web vista (`web_view`).
        source_edit: Parametro relativo a sorgente campo di modifica (`source_edit`).
    """

    _use_lightweight_preview: bool = False

    def __init__(self, signature_id: Optional[int] = None, parent=None):
        """Inizializza una nuova istanza di `EmailSignatureDialog` configurando lo stato interno e le dipendenze.

        Args:
            signature_id (Optional[int]): Identificativo univoco relativo a firma email (`signature_id`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.signature_id = signature_id
        title = self.tr("Modifica Firma Operatore") if signature_id else self.tr("Nuova Firma Operatore")
        self.setWindowTitle(title)
        self.resize(780, 700)

        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(12)

        form_layout = QFormLayout()
        self.operator_name_input = QLineEdit()
        self.operator_name_input.setPlaceholderText("Es. Mario Rossi")
        self.department_input = QLineEdit()
        self.department_input.setPlaceholderText("Es. Booking Department")
        self.sort_order_spin = QSpinBox()
        self.sort_order_spin.setRange(0, 999)
        self.is_default_cb = QCheckBox(self.tr("Imposta come firma predefinita per l'invio email"))

        form_layout.addRow(self.tr("Nome Operatore:"), self.operator_name_input)
        form_layout.addRow(self.tr("Reparto / Ruolo:"), self.department_input)
        form_layout.addRow(self.tr("Ordine Elenco:"), self.sort_order_spin)
        form_layout.addRow("", self.is_default_cb)

        main_layout.addLayout(form_layout)

        # Template reset helper button
        reset_bar = QHBoxLayout()
        from ui.button_styles import apply_button_style

        self.reset_template_btn = QPushButton(self.tr("🔄 Genera / Reimposta HTML con Modello Standard Resort"))
        apply_button_style(
            self.reset_template_btn,
            "#ffffff",
            fg="#1e293b",
            border="#cbd5e1",
            padding_v=6,
            padding_h=12,
            radius=4,
            font_weight="normal",
            font_size=11,
        )
        self.reset_template_btn.clicked.connect(self._reset_to_standard_template)
        reset_bar.addWidget(self.reset_template_btn)
        reset_bar.addStretch()
        main_layout.addLayout(reset_bar)

        # Tabs for preview / edit
        self.content_tabs = QTabWidget()

        # Visual preview
        self.web_view = self._create_web_view()
        self.content_tabs.addTab(self.web_view, self.tr("Anteprima Grafica"))

        # Source editor
        self.source_edit = QPlainTextEdit()
        self.source_edit.setStyleSheet(
            "font-family: Consolas, 'Courier New', monospace; font-size: 11px;"
        )
        self.content_tabs.addTab(self.source_edit, self.tr("Sorgente HTML"))

        self.content_tabs.currentChanged.connect(self._on_tab_changed)
        main_layout.addWidget(self.content_tabs)

        # Dialog Buttons
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.save_and_accept)
        buttons.rejected.connect(self.reject)
        main_layout.addWidget(buttons)

        self._load_data()

    def _create_web_view(self) -> QWidget:
        """Costruisce e restituisce web vista (`_create_web_view`) di `EmailSignatureDialog`.

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        if self._use_lightweight_preview:
            view = QTextEdit()
            view.setReadOnly(True)
            return view
        try:
            from PyQt6.QtWebEngineCore import QWebEngineSettings
            from PyQt6.QtWebEngineWidgets import QWebEngineView

            view = QWebEngineView()
            settings = view.settings()
            if settings is not None:
                settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, False)
                settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, False)
                settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
                settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessFileUrls, False)
            return view
        except Exception:
            view = QTextEdit()
            view.setReadOnly(True)
            return view

    def _load_data(self):
        """Carica e inizializza dati (`_load_data`) di `EmailSignatureDialog`."""
        client = EmailServiceClient()
        if self.signature_id:
            sig = client.get_signature(self.signature_id)
            if sig:
                self.operator_name_input.setText(sig.operator_name or "")
                self.department_input.setText(sig.department or "")
                self.sort_order_spin.setValue(sig.sort_order or 0)
                self.is_default_cb.setChecked(bool(sig.is_default))
                self.source_edit.setPlainText(sig.html_content or "")
                self.web_view.setHtml(sig.html_content or "")
        else:
            max_order = client.count_signatures()
            self.sort_order_spin.setValue(max_order)
            self.department_input.setText("Booking Department")
            initial_html = generate_signature_html("Nome Operatore", "Booking Department")
            self.source_edit.setPlainText(initial_html)
            self.web_view.setHtml(initial_html)

    def _on_tab_changed(self, idx: int):
        """Gestisce l'evento o il callback relativo a scheda UI modificato (`_on_tab_changed`) di `EmailSignatureDialog`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
        """
        if idx == 0:
            html = self.source_edit.toPlainText()
            self.web_view.setHtml(html)

    def _reset_to_standard_template(self):
        """Rimuove o azzera a standard modello (template) (`_reset_to_standard_template`) di `EmailSignatureDialog`.
        """
        op_name = self.operator_name_input.text().strip() or "Nome Operatore"
        dept = self.department_input.text().strip() or "Booking Department"
        std_html = generate_signature_html(op_name, dept)
        self.source_edit.setPlainText(std_html)
        self.web_view.setHtml(std_html)

    def save_and_accept(self):
        """Salva in modo persistente e accept (`save_and_accept`) di `EmailSignatureDialog`."""
        op_name = self.operator_name_input.text().strip()
        dept = self.department_input.text().strip()
        if not op_name:
            QMessageBox.warning(self, self.tr("Campo Obbligatorio"), self.tr("Inserisci il nome dell'operatore."))
            return
        if not dept:
            dept = "Booking Department"

        html = self.source_edit.toPlainText().strip()
        if not html:
            QMessageBox.warning(self, self.tr("Campo Obbligatorio"), self.tr("Il codice HTML della firma non può essere vuoto."))
            return

        is_default = self.is_default_cb.isChecked()
        sort_order = self.sort_order_spin.value()

        try:
            EmailServiceClient().save_signature(
                operator_name=op_name,
                department=dept,
                html_content=html,
                is_default=is_default,
                sort_order=sort_order,
                signature_id=self.signature_id,
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, self.tr("Errore Salvataggio"), str(e))
