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
from core.paths import resource_path
from microservices.clients.email_client import EmailServiceClient
from services.email import generate_signature_html
from ui.web_view_utils import create_sandboxed_html_view
from .theme import (
    SettingsSectionCard,
    build_dialog_header,
    build_settings_dialog_stylesheet,
    install_settings_wheel_guard,
    tinted_svg_icon,
)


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
        self.resize(820, 720)
        self.setStyleSheet(build_settings_dialog_stylesheet())

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(
            build_dialog_header(
                title,
                self.tr("Personalizza nome operatore, reparto e codice HTML della firma con anteprima istantanea."),
            )
        )

        body_host = QWidget()
        main_layout = QVBoxLayout(body_host)
        main_layout.setContentsMargins(16, 14, 16, 16)
        main_layout.setSpacing(12)

        info_card = SettingsSectionCard(
            self.tr("Identità Operatore"),
            accent_color="#0284C7",
        )
        form_layout = QFormLayout()
        form_layout.setHorizontalSpacing(14)
        form_layout.setVerticalSpacing(8)
        self.operator_name_input = QLineEdit()
        self.operator_name_input.setPlaceholderText("Es. Mario Rossi")
        self.department_input = QLineEdit()
        self.department_input.setPlaceholderText("Es. Booking Department")
        self.sort_order_spin = QSpinBox()
        self.sort_order_spin.setRange(0, 999)
        self.is_default_cb = QCheckBox(self.tr("Imposta come firma predefinita per l'invio email"))

        form_layout.addRow(self.tr("Nome Operatore *:"), self.operator_name_input)
        form_layout.addRow(self.tr("Reparto / Ruolo:"), self.department_input)
        form_layout.addRow(self.tr("Ordine Elenco:"), self.sort_order_spin)
        form_layout.addRow("", self.is_default_cb)
        info_card.body_layout.addLayout(form_layout)
        main_layout.addWidget(info_card)

        self.reset_template_btn = QPushButton(self.tr("Genera / Reimposta Modello Resort"))
        self.reset_template_btn.setObjectName("settingsSecondaryBtn")
        self.reset_template_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#1E40AF", 14))
        self.reset_template_btn.clicked.connect(self._reset_to_standard_template)

        preview_card = SettingsSectionCard(
            self.tr("Anteprima e Codice HTML"),
            accent_color="#0F766E",
            header_actions=[self.reset_template_btn],
        )
        self.content_tabs = QTabWidget()

        self.web_view = self._create_web_view()
        self.content_tabs.addTab(self.web_view, self.tr("Anteprima Grafica"))

        self.source_edit = QPlainTextEdit()
        self.source_edit.setStyleSheet(
            "font-family: Consolas, 'Courier New', monospace; font-size: 11.5px;"
        )
        self.content_tabs.addTab(self.source_edit, self.tr("Sorgente HTML"))

        self.content_tabs.currentChanged.connect(self._on_tab_changed)
        preview_card.body_layout.addWidget(self.content_tabs)
        main_layout.addWidget(preview_card, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText(self.tr("Salva Firma"))
            ok_btn.setObjectName("settingsPrimaryBtn")
        if cancel_btn:
            cancel_btn.setText(self.tr("Annulla"))
            cancel_btn.setObjectName("settingsGhostBtn")
        buttons.accepted.connect(self.save_and_accept)
        buttons.rejected.connect(self.reject)
        main_layout.addWidget(buttons)

        root_layout.addWidget(body_host, 1)
        install_settings_wheel_guard(self)
        self._load_data()

    def _create_web_view(self) -> QWidget:
        """Costruisce e restituisce il widget di anteprima HTML isolato (`_create_web_view`) di `EmailSignatureDialog`.

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        return create_sandboxed_html_view(lightweight=self._use_lightweight_preview)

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
