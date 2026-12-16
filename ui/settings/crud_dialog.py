"""Modulo `ui/settings/crud_dialog.py` dedicato a catalogo CRUD finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6)."""
from __future__ import annotations
from core.exceptions import CrudValidationError

from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from api_sdk.remote_catalogs import (
    CatalogHttpCache,
    extract_item_translations,
    is_supported_language_model,
    is_translatable_item,
    is_translatable_model,
)
from .common import _get_supported_languages
from .registry import SettingsPageRegistry
from .theme import (
    SettingsSectionCard,
    build_dialog_header,
    build_settings_dialog_stylesheet,
    configure_responsive_combo,
    install_settings_wheel_guard,
)


class CrudDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `CrudDialog` per la gestione di catalogo CRUD finestra di dialogo (del pannello Impostazioni dell'interfaccia PyQt6).

    Attributes:
        LABEL_OVERRIDES: Parametro relativo a etichetta sovrascritture (`LABEL_OVERRIDES`).
        MULTILINE_FIELDS: Parametro relativo a multiline campi (`MULTILINE_FIELDS`).
        model_class: Parametro relativo a modello classe (`model_class`).
        columns: Parametro relativo a colonne (`columns`).
        item: Elemento singolo della collezione in elaborazione.
        _crud_hook: Parametro relativo a catalogo CRUD hook (`_crud_hook`).
        layout: Parametro relativo a allestimento / layout (`layout`).
        inputs (dict[str, QWidget]): Parametro relativo a campi di input (`inputs`).
        translation_inputs (dict[tuple[str, str], QWidget]): Parametro relativo a traduzione campi di input (`translation_inputs`).
        buttons: Parametro relativo a pulsanti (`buttons`).
        common_group: Parametro relativo a comune gruppo (`common_group`).
        trans_group: Parametro relativo a trans gruppo (`trans_group`).
    """
    LABEL_OVERRIDES = {
        "is_default": "Lingua Predefinita (Default Language)",
        "is_default_quote": "Stato Predefinito Preventivo (Default Quote Status)",
        "is_default_confirmation": "Stato Predefinito Conferma (Default Confirm Status)",
        "is_default_on": "Attivo di default per Preventivi (Quote)",
        "is_default_group": "Attivo di default per Preventivi Gruppi (Group Quote)",
        "is_default_confirmation_sec": "Attivo di default per Conferme (Confirm)",
        "is_default_group_confirmation": "Attivo di default per Conferme Gruppi (Group Confirm)",
        "document_type": "Tipo Documento (Q/C):",
        "sort_order": "Numero Ordine (Sort Order):",
        "pms_room_code": "Tipologia Camera PMS (es. STD_MAT):",
        "code": "Codice Lingua (es. IT, EN, DE, FR):",
        "internal_name": "Nome Identificativo Sezione:",
        "default_price": "Prezzo Predefinito (€):",
        "default_net_rate": "Tariffa Netta Predefinita (€):",
        "max_occupancy": "Occupazione Massima (pax):",
        "pricing_logic": "Logica Prezzo:",
        "send_to_pms": "Invia automaticamente al PMS:",
        "pms_product_id": "Articolo POS PMS:",
        "pms_charge_category_name": "Reparto POS PMS:",
        "pms_description": "Descrizione su Conto PMS:",
        "name": "Nome / Name:",
        "title": "Titolo Sezione / Section Title:",
        "description": "Descrizione / Features:",
        "conditions_text": "Condizioni / Conditions:",
        "instructions_text": "Istruzioni di Pagamento (Preventivo / Quote):",
        "confirmation_text": "Istruzioni di Pagamento (Conferma / Confirm):",
        "content_text": "Testo Contenuto / Content Text:",
        "text": "Testo di Chiusura / Closing Text:",
    }

    MULTILINE_FIELDS = {
        "description",
        "conditions_text",
        "instructions_text",
        "confirmation_text",
        "content_text",
        "text",
    }

    def __init__(self, model_class, columns, item=None, parent=None):
        """Inizializza una nuova istanza di `CrudDialog` configurando lo stato interno e le dipendenze.

        Args:
            model_class: Parametro relativo a modello classe (`model_class`).
            columns: Parametro relativo a colonne (`columns`).
            item: Elemento singolo della collezione in elaborazione.
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.model_class = model_class
        self.columns = columns
        self.item = item
        self._crud_hook = SettingsPageRegistry.get_crud_hook(model_class)
        action_lbl = self.tr("Modifica") if item else self.tr("Nuovo elemento")
        self.setWindowTitle(f"{action_lbl} — {model_class.__name__}")
        self.setMinimumWidth(660)
        self.setStyleSheet(build_settings_dialog_stylesheet())

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(
            build_dialog_header(
                f"{action_lbl}: {model_class.__name__}",
                self.tr("Configura parametri operativi e testi localizzati nelle lingue supportate."),
            )
        )

        body_host = QWidget()
        self.layout = QVBoxLayout(body_host)
        self.layout.setSpacing(12)
        self.layout.setContentsMargins(16, 14, 16, 16)
        self.inputs: dict[str, QWidget] = {}
        self.translation_inputs: dict[tuple[str, str], QWidget] = {}
        self._pos_extra_fields: dict[str, Any] = {
            "pms_charge_category_id": getattr(item, "pms_charge_category_id", None) if item else None,
            "pms_vat_id": getattr(item, "pms_vat_id", None) if item else None,
            "pms_vat_rate": getattr(item, "pms_vat_rate", None) if item else None,
        }

        is_translatable = is_translatable_model(model_class)
        translatable_set = (
            set(getattr(model_class, "TRANSLATABLE_FIELDS", ())) if is_translatable else set()
        )

        common_cols = []
        translatable_cols = []
        for col in self.columns:
            if col == "id":
                continue
            base_col = col.split(":", 1)[0] if ":" in col else col
            if is_translatable and base_col in translatable_set:
                if base_col not in translatable_cols:
                    translatable_cols.append(base_col)
            else:
                if base_col not in common_cols:
                    common_cols.append(base_col)
        if is_translatable:
            for tf in model_class.TRANSLATABLE_FIELDS:
                if tf not in translatable_cols:
                    translatable_cols.append(tf)

        def create_common_input(col: str) -> QWidget:
            """Costruisce e restituisce comune input (`create_common_input`) di `CrudDialog`.

            Args:
                col (str): Parametro relativo a colonna (`col`).

            Returns:
                QWidget: Istanza di `QWidget` risultante dall'esecuzione.
            """
            if col in (
                "is_default",
                "is_default_quote",
                "is_default_confirmation",
                "is_default_on",
                "is_default_group",
                "is_default_group_confirmation",
                "send_to_pms",
            ):
                inp = QCheckBox()
                if item:
                    inp.setChecked(bool(getattr(item, col, False)))
            elif col == "pms_product_id":
                inp = QComboBox()
                inp.addItem(self.tr("-- Nessun articolo POS PMS collegato --"), "")
                cur_pid = str(getattr(item, col, "") or "").strip() if item else ""
                try:
                    pos_cat = CatalogHttpCache.get_pos_catalog(force_refresh=False, allow_browser_refresh=False)
                    for prod in getattr(pos_cat, "products", ()) or ():
                        if not getattr(prod, "active", True):
                            continue
                        lbl_p = f"{prod.description} — € {float(prod.unit_price_eur or 0.0):.2f} ({prod.charge_category_name})"
                        inp.addItem(lbl_p, {
                            "id": prod.id,
                            "description": prod.description,
                            "category_id": prod.charge_category_id,
                            "category_name": prod.charge_category_name,
                            "vat_id": prod.vat_id,
                            "vat_rate": prod.vat_rate,
                            "price": float(prod.unit_price_eur or 0.0),
                        })
                except Exception:
                    pass
                if cur_pid:
                    matched_idx = -1
                    for idx_i in range(1, inp.count()):
                        d_i = inp.itemData(idx_i)
                        if isinstance(d_i, dict) and d_i.get("id") == cur_pid:
                            matched_idx = idx_i
                            break
                    if matched_idx < 0:
                        inp.addItem(f"ID POS: {cur_pid}", {"id": cur_pid})
                        matched_idx = inp.count() - 1
                    inp.setCurrentIndex(matched_idx)

                def _on_pos_product_picked(_idx: int, combo_ref: QComboBox = inp) -> None:
                    """Aggiorna i campi POS collegati al cambio articolo selezionato (`_on_pos_product_picked`).

                    Args:
                        _idx (int): Indice elemento selezionato nella combobox.
                        combo_ref (QComboBox): Riferimento alla combobox articolo POS.
                    """
                    pdata = combo_ref.currentData()
                    if not isinstance(pdata, dict):
                        self._pos_extra_fields["pms_charge_category_id"] = None
                        self._pos_extra_fields["pms_vat_id"] = None
                        self._pos_extra_fields["pms_vat_rate"] = None
                        return
                    self._pos_extra_fields["pms_charge_category_id"] = pdata.get("category_id")
                    self._pos_extra_fields["pms_vat_id"] = pdata.get("vat_id")
                    self._pos_extra_fields["pms_vat_rate"] = pdata.get("vat_rate")
                    cat_inp = self.inputs.get("pms_charge_category_name")
                    if isinstance(cat_inp, QLineEdit) and pdata.get("category_name"):
                        cat_inp.setText(str(pdata["category_name"]))
                    desc_inp = self.inputs.get("pms_description")
                    if isinstance(desc_inp, QLineEdit) and not desc_inp.text().strip() and pdata.get("description"):
                        desc_inp.setText(str(pdata["description"]))
                    send_inp = self.inputs.get("send_to_pms")
                    if isinstance(send_inp, QCheckBox):
                        send_inp.setChecked(True)

                inp.currentIndexChanged.connect(_on_pos_product_picked)
            elif col == "pms_room_code":
                from core.property_profile import get_property_profile

                inp = QComboBox()
                inp.setEditable(True)
                inp.addItem("Automatico (riconoscimento per nome)", "")
                profile = get_property_profile()
                known_codes: set[str] = set()
                for code, label in getattr(profile, "pms_room_code_labels", ()) or ():
                    c_up = str(code).strip().upper()
                    if c_up and c_up not in known_codes:
                        known_codes.add(c_up)
                        inp.addItem(f"{c_up} — {label}", c_up)
                cur_val = str(getattr(item, col, "") or "").strip().upper() if item else ""
                if cur_val:
                    idx = inp.findData(cur_val)
                    if idx < 0:
                        inp.addItem(cur_val, cur_val)
                        idx = inp.findData(cur_val)
                    if idx >= 0:
                        inp.setCurrentIndex(idx)
                else:
                    inp.setCurrentIndex(0)
                inp.setToolTip(
                    self.tr(
                        "Associa questa tipologia PaoloSoft a una tipologia camera esistente su TeamSystem PMS "
                        "(utile per camere generiche come 'Doppia Matrimoniale', 'Doppia Uso Singolo', 'Tripla')."
                    )
                )
            elif col == "document_type":
                inp = QComboBox()
                inp.addItem("Preventivo / Quote (Q)", "Q")
                inp.addItem("Conferma / Confirmation (C)", "C")
                if item:
                    val = getattr(item, col, None)
                    if val is not None:
                        idx = inp.findData(val)
                        if idx < 0:
                            idx = inp.findText(str(val))
                        if idx >= 0:
                            inp.setCurrentIndex(idx)
            elif "logic" in col or "type" in col:
                inp = QComboBox()
                if "logic" in col:
                    for code_l, label_l in (
                        ("PER_DAY", "Per Giorno"),
                        ("PER_NIGHT", "Per Notte"),
                        ("PER_STAY", "Per Soggiorno (una tantum)"),
                        ("PER_PERSON", "A Persona"),
                        ("PER_PERSON_PER_NIGHT", "A Persona / Notte"),
                        ("PER_PERSON_PER_DAY", "A Persona / Giorno"),
                        ("PER_UNIT", "Per Unità"),
                    ):
                        inp.addItem(label_l, code_l)
                if item:
                    val = getattr(item, col, None)
                    if val is not None:
                        val_key = val.name if hasattr(val, "name") else str(val)
                        idx = inp.findData(val_key)
                        if idx < 0:
                            idx = inp.findText(val_key)
                        if idx >= 0:
                            inp.setCurrentIndex(idx)
            elif "order" in col or "occupancy" in col:
                inp = QSpinBox()
                inp.setMaximum(9999)
                if item:
                    val = getattr(item, col, 0)
                    inp.setValue(int(val) if val is not None else 0)
            elif "price" in col or "amount" in col or "rate" in col:
                inp = QDoubleSpinBox()
                inp.setMaximum(1000000.0)
                inp.setDecimals(2)
                inp.setSuffix(" €")
                inp.setText = lambda t, w=inp: w.setValue(float(t) if t else 0.0)
                if item:
                    val = getattr(item, col, 0.0)
                    inp.setValue(float(val) if val is not None else 0.0)
            else:
                inp = QLineEdit()
                if item and hasattr(item, col):
                    val = getattr(item, col)
                    if val is not None:
                        inp.setText(str(val))
                    if (
                        self._crud_hook
                        and col in self._crud_hook.protected_readonly_fields
                    ):
                        protected_vals, tip = self._crud_hook.protected_readonly_fields[col]
                        if val in protected_vals:
                            inp.setReadOnly(True)
                            inp.setToolTip(self.tr(tip))
                    elif (
                        col == "code"
                        and is_supported_language_model(model_class)
                        and str(val or "").strip().upper() == "IT"
                    ):
                        inp.setReadOnly(True)
                        inp.setToolTip(
                            self.tr("Il codice lingua di sistema 'IT' è protetto e non modificabile.")
                        )
            return inp

        def create_translatable_input(field_name: str, lang_code: str) -> QWidget:
            """Costruisce e restituisce traducibile input (`create_translatable_input`) di `CrudDialog`.

            Args:
                field_name (str): Stringa o testo per campo nome (`field_name`).
                lang_code (str): Codice ISO della lingua (es. `'it'` o `'en'`).

            Returns:
                QWidget: Istanza di `QWidget` risultante dall'esecuzione.
            """
            raw_val = (
                item.get_raw_localized(field_name, lang_code)
                if item and is_translatable_item(item)
                else ""
            )
            if field_name in self.MULTILINE_FIELDS:
                inp = QTextEdit()
                inp.setAcceptRichText(False)
                inp.setMinimumHeight(90 if field_name == "description" else 140)
                inp.setPlainText(raw_val)
            else:
                inp = QLineEdit()
                inp.setText(raw_val)
            return inp

        if common_cols:
            self.common_group = SettingsSectionCard(
                self.tr("Parametri e Opzioni Operative"),
                accent_color="#0F766E",
            )
            common_form = QFormLayout()
            common_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
            common_form.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            common_form.setHorizontalSpacing(16)
            common_form.setVerticalSpacing(8)
            for col in common_cols:
                inp = create_common_input(col)
                if isinstance(inp, QComboBox):
                    configure_responsive_combo(inp, min_chars=12)
                self.inputs[col] = inp
                row_label = self.LABEL_OVERRIDES.get(col, col.replace("_", " ").title() + ":")
                if self._crud_hook and col in self._crud_hook.label_overrides:
                    override_key = self._crud_hook.label_overrides[col]
                    row_label = self.LABEL_OVERRIDES.get(override_key, row_label)
                common_form.addRow(row_label, inp)
            self.common_group.body_layout.addLayout(common_form)
            self.layout.addWidget(self.common_group)

        if translatable_cols:
            self.trans_group = SettingsSectionCard(
                self.tr("Testi e Traduzioni (Localizzazione)"),
                accent_color="#0284C7",
            )
            self.lang_tabs = QTabWidget()
            for lang_code, lang_name in _get_supported_languages():
                lang_widget = QWidget()
                lang_form = QFormLayout()
                lang_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
                lang_form.setFormAlignment(
                    Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
                )
                lang_form.setHorizontalSpacing(16)
                lang_form.setVerticalSpacing(8)
                for field_name in translatable_cols:
                    inp = create_translatable_input(field_name, lang_code)
                    self.translation_inputs[(field_name, lang_code)] = inp
                    self.inputs[f"{field_name}:{lang_code}"] = inp
                    if lang_code == "IT" and field_name not in self.inputs:
                        self.inputs[field_name] = inp
                    row_label = self.LABEL_OVERRIDES.get(
                        field_name, field_name.replace("_", " ").title() + ":"
                    )
                    lang_form.addRow(row_label, inp)
                lang_widget.setLayout(lang_form)
                self.lang_tabs.addTab(lang_widget, f"{lang_name} ({lang_code})")
            self.trans_group.body_layout.addWidget(self.lang_tabs)
            self.layout.addWidget(self.trans_group)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel_btn = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if ok_btn:
            ok_btn.setText(self.tr("Salva"))
            ok_btn.setObjectName("settingsPrimaryBtn")
        if cancel_btn:
            cancel_btn.setText(self.tr("Annulla"))
            cancel_btn.setObjectName("settingsGhostBtn")
        self.buttons.accepted.connect(self.validate_and_accept)
        self.buttons.rejected.connect(self.reject)

        self.layout.addWidget(self.buttons)
        root_layout.addWidget(body_host, 1)
        install_settings_wheel_guard(self)

    def validate_and_accept(self):
        """Verifica e valida e accept (`validate_and_accept`) di `CrudDialog`.

        Raises:
            CrudValidationError: Se si verifica una condizione di errore gestita da `CrudValidationError`.
        """
        name_inp = self.inputs.get("name:IT") or self.inputs.get("name")
        if isinstance(name_inp, QLineEdit):
            name_val = name_inp.text().strip()
            if not name_val:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("The 'Name' field is required and cannot be empty."),
                )
                name_inp.setFocus()
                return

        if "internal_name" in self.inputs:
            int_val = self.inputs["internal_name"].text().strip()
            if not int_val:
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr("The 'Section Name' field is required and cannot be empty."),
                )
                self.inputs["internal_name"].setFocus()
                return

        if is_supported_language_model(self.model_class):
            code_inp = self.inputs.get("code")
            if isinstance(code_inp, QLineEdit):
                code_val = code_inp.text().strip().upper()
                if not (code_val.isalpha() and code_val.isascii() and 2 <= len(code_val) <= 5):
                    QMessageBox.warning(
                        self,
                        self.tr("Validation Error"),
                        self.tr("Il codice lingua deve contenere da 2 a 5 lettere ASCII (es. IT, EN, DE, FR)."),
                    )
                    code_inp.setFocus()
                    return
            is_def_inp = self.inputs.get("is_default")
            if (
                self.item is not None
                and bool(getattr(self.item, "is_default", False))
                and isinstance(is_def_inp, QCheckBox)
                and not is_def_inp.isChecked()
            ):
                QMessageBox.warning(
                    self,
                    self.tr("Validation Error"),
                    self.tr(
                        "Deve esistere sempre una lingua predefinita.\n"
                        "Imposta un'altra lingua come predefinita per sostituirla."
                    ),
                )
                is_def_inp.setChecked(True)
                return

        for col, inp in self.inputs.items():
            if isinstance(inp, QLineEdit) and ("price" in col or "amount" in col or "rate" in col):
                raw = inp.text().strip().replace(",", ".")
                if raw:
                    try:
                        val = float(raw)
                        if val < 0:
                            raise CrudValidationError("Negative numbers not allowed.")
                    except ValueError:
                        label = self.LABEL_OVERRIDES.get(col, col)
                        QMessageBox.warning(
                            self,
                            self.tr("Invalid Input"),
                            self.tr(
                                "The field '{field}' must be a valid non-negative number.\nProvided: '{val}'"
                            ).format(field=label, val=inp.text()),
                        )
                        inp.setFocus()
                        inp.selectAll()
                        return

        self.accept()

    def get_data(self):
        """Recupera e restituisce dati (`get_data`) di `CrudDialog`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        data = {}
        trans_widget_ids = {id(w) for w in self.translation_inputs.values()}
        for col, inp in self.inputs.items():
            if id(inp) in trans_widget_ids:
                continue
            if isinstance(inp, QCheckBox):
                data[col] = inp.isChecked()
            elif isinstance(inp, QComboBox):
                enum_cls = self._crud_hook.enum_fields.get(col) if self._crud_hook else None
                if enum_cls is not None:
                    raw_enum_key = str(inp.currentData() or inp.currentText())
                    data[col] = enum_cls[raw_enum_key]
                elif col == "pms_room_code":
                    cur_txt = (inp.currentText() or "").strip()
                    idx_match = inp.findText(cur_txt)
                    if idx_match >= 0:
                        raw_code = str(inp.itemData(idx_match) or "").strip().upper()
                    else:
                        if cur_txt.lower().startswith("automatico"):
                            raw_code = ""
                        else:
                            raw_code = cur_txt.split("—", 1)[0].split(" ", 1)[0].strip().upper()
                    data[col] = raw_code
                elif col == "document_type":
                    data[col] = inp.currentData() or inp.currentText()
                elif col == "pms_product_id":
                    pdata = inp.currentData()
                    data[col] = str(pdata["id"]).strip() if isinstance(pdata, dict) and pdata.get("id") else None
                else:
                    data[col] = inp.currentData() or inp.currentText()
            elif isinstance(inp, QTextEdit):
                data[col] = inp.toPlainText()
            elif isinstance(inp, (QSpinBox, QDoubleSpinBox)):
                data[col] = inp.value()
            else:
                val = inp.text().strip()
                if col == "code":
                    val = val.upper()
                if "price" in col or "amount" in col or "rate" in col:
                    try:
                        data[col] = float(val.replace(",", ".")) if val else 0.0
                    except ValueError:
                        data[col] = 0.0
                elif "occupancy" in col:
                    try:
                        data[col] = int(val) if val else 0
                    except ValueError:
                        data[col] = 0
                else:
                    data[col] = val

        if self.translation_inputs:
            translations: dict[str, dict[str, str]] = {}
            if self.item and is_translatable_item(self.item):
                translations = extract_item_translations(self.item)
            for (field_name, lang_code), inp in self.translation_inputs.items():
                if isinstance(inp, QTextEdit):
                    txt_val = inp.toPlainText()
                elif isinstance(inp, QLineEdit):
                    txt_val = inp.text().strip()
                else:
                    txt_val = ""
                bucket = translations.get(field_name)
                if not isinstance(bucket, dict):
                    bucket = {}
                bucket[lang_code] = txt_val
                translations[field_name] = bucket
            data["translations"] = translations

        for extra_k, extra_v in getattr(self, "_pos_extra_fields", {}).items():
            if extra_k not in data:
                data[extra_k] = extra_v

        return data
