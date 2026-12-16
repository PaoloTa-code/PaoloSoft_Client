"""Modulo `ui/settings/layout_dialog.py` dedicato a allestimento / layout finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QFormLayout,
    QLineEdit,
    QSpinBox,
    QCheckBox,
    QDialogButtonBox,
    QMessageBox,
)
from .common import _get_supported_languages
from .theme import (
    SettingsSectionCard,
    build_dialog_header,
    build_settings_dialog_stylesheet,
    install_settings_wheel_guard,
)


class LayoutEditDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `LayoutEditDialog` per la gestione di allestimento / layout campo di modifica finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        name_inputs (dict[str, QLineEdit]): Parametro relativo a nome campi di input (`name_inputs`).
        pax_input: Parametro relativo a ospiti (pax) input (`pax_input`).
        is_default_check: Flag booleano di controllo per verifica predefinito verifica (`is_default_check`).
    """
    def __init__(self, layout_data=None, parent=None):
        """Inizializza una nuova istanza di `LayoutEditDialog` configurando lo stato interno e le dipendenze.

        Args:
            layout_data: Parametro relativo a allestimento / layout dati (`layout_data`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        title_txt = self.tr("Modifica Disposizione") if layout_data else self.tr("Nuova Disposizione")
        self.setWindowTitle(title_txt)
        self.setMinimumWidth(480)
        self.setStyleSheet(build_settings_dialog_stylesheet())

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(
            build_dialog_header(
                title_txt,
                self.tr("Definisci nome multilingua e capienza massima per la disposizione della sala."),
            )
        )

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(12)

        card = SettingsSectionCard(
            self.tr("Dettagli Disposizione"),
            accent_color="#0F766E",
        )
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)

        self.name_inputs: dict[str, QLineEdit] = {}
        existing_trans = (
            (layout_data.get("translations") or {}).get("name", {})
            if layout_data
            else {}
        )
        for lang_code, lang_name in _get_supported_languages():
            inp = QLineEdit()
            if lang_code == "IT":
                inp.setPlaceholderText(self.tr("es. a Platea, a Ferro di Cavallo"))
            elif lang_code == "EN":
                inp.setPlaceholderText(self.tr("e.g. Theater, U-Shape"))
            inp.setText(existing_trans.get(lang_code, "") or "")
            self.name_inputs[lang_code] = inp
            req_mark = " *" if lang_code == "IT" else ""
            form.addRow(
                self.tr("Nome ({lang_name} - {lang_code}){req}:").format(
                    lang_name=lang_name, lang_code=lang_code, req=req_mark
                ),
                inp,
            )

        self.pax_input = QSpinBox()
        self.pax_input.setRange(1, 9999)
        self.pax_input.setValue(30)

        self.is_default_check = QCheckBox(
            self.tr("Imposta come disposizione predefinita per questa sala")
        )

        if layout_data:
            self.pax_input.setValue(layout_data.get("max_occupancy", 30) or 30)
            self.is_default_check.setChecked(bool(layout_data.get("is_default", False)))

        form.addRow(self.tr("Capienza Max (Pax) *:"), self.pax_input)
        form.addRow("", self.is_default_check)
        card.body_layout.addLayout(form)
        layout.addWidget(card)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText(self.tr("Salva Disposizione"))
            ok_btn.setObjectName("settingsPrimaryBtn")
        if cancel_btn:
            cancel_btn.setText(self.tr("Annulla"))
            cancel_btn.setObjectName("settingsGhostBtn")
        buttons.accepted.connect(self.validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        root_layout.addWidget(content, 1)
        install_settings_wheel_guard(self)

    def validate_and_accept(self):
        """Verifica e valida e accept (`validate_and_accept`) di `LayoutEditDialog`."""
        first_inp = self.name_inputs.get("IT") or next(iter(self.name_inputs.values()), None)
        if first_inp and not first_inp.text().strip():
            QMessageBox.warning(
                self,
                self.tr("Campo Obbligatorio"),
                self.tr("Inserisci il nome della disposizione (IT)."),
            )
            first_inp.setFocus()
            return
        self.accept()

    def get_data(self):
        """Recupera e restituisce dati (`get_data`) di `LayoutEditDialog`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        name_map = {
            code: inp.text().strip()
            for code, inp in self.name_inputs.items()
            if inp.text().strip()
        }
        return {
            "translations": {"name": name_map},
            "max_occupancy": self.pax_input.value(),
            "is_default": self.is_default_check.isChecked(),
        }
