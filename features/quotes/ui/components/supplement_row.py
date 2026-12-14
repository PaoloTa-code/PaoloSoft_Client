"""Modulo `features/quotes/ui/components/supplement_row.py` dedicato a supplemento riga (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from typing import Any, Callable, Optional
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from core.paths import resource_path
from features.quotes.domain.enums import PricingLogic
from features.quotes.domain.line_items import AbstractSupplement, SupplementLineItem
from features.quotes.domain.value_objects import Language, round_currency
from features.quotes.ui.components.base import GeneratorRowComponent
from features.quotes.ui.pms_insert_theme import tinted_svg_icon
from services.contracts.pms import normalize_vat_rate_percent

_LOGIC_SHORT_LABELS: tuple[tuple[PricingLogic, str], ...] = (
    (PricingLogic.PER_STAY, "Una tantum"),
    (PricingLogic.PER_NIGHT, "Per notte"),
    (PricingLogic.PER_DAY, "Per giorno"),
    (PricingLogic.PER_PERSON, "Per persona"),
    (PricingLogic.PER_PERSON_PER_NIGHT, "A pers./notte"),
    (PricingLogic.PER_PERSON_PER_DAY, "A pers./giorno"),
    (PricingLogic.PER_UNIT, "Per unità"),
)

_NIGHT_LOGICS: frozenset[PricingLogic] = frozenset(
    {PricingLogic.PER_NIGHT, PricingLogic.PER_PERSON_PER_NIGHT}
)
_DAY_LOGICS: frozenset[PricingLogic] = frozenset(
    {PricingLogic.PER_DAY, PricingLogic.PER_PERSON_PER_DAY}
)
_DURATION_LOGICS: frozenset[PricingLogic] = _NIGHT_LOGICS | _DAY_LOGICS


class SupplementRowComponent(GeneratorRowComponent):
    """Componente grafico PyQt6 `SupplementRowComponent` per righe catalogo, articoli POS e addebiti generici (`SupplementRowComponent`).

    Supporta istanze multiple dello stesso supplemento da catalogo, titolo editabile inline
    (con localizzazione automatica finché non personalizzato), campo dedicato `Notti`/`Giorni`
    separato da `Qtà`, pulsante di duplicazione rapida e subtotale calcolato live.

    Attributes:
        _on_change (Optional[Callable[[], None]]): Callback invocato alla modifica dei controlli della riga.
        _on_remove (Optional[Callable[['SupplementRowComponent'], None]]): Callback di rimozione riga.
        _on_duplicate (Optional[Callable[['SupplementRowComponent'], None]]): Callback di duplicazione riga.
        is_custom_row (bool): `True` se la riga è un addebito POS/generico privo di catalogo o forzato custom.
        supplement_id (Optional[int]): ID catalogo `Supplement` o `None` per addebiti dinamici.
        default_price (float): Tariffa unitaria iniziale.
        max_quantity (int): Quantità massima proposta nella combobox.
        is_name_custom (bool): `True` se il titolo è stato personalizzato manualmente dall'operatore.
        checkbox (QCheckBox): Casella di attivazione della riga nel documento.
        name_edit (QLineEdit): Campo descrizione inline editabile su tutte le righe.
        duplicate_btn (QPushButton): Pulsante di duplicazione rapida della riga.
        remove_btn (QPushButton): Pulsante rimozione riga.
        logic_combo (QComboBox): Selettore cadenza (`PricingLogic`).
        price_spin (QDoubleSpinBox): Spinbox prezzo unitario in Euro.
        qty_combo (QComboBox): Selettore quantità (unità/auto).
        duration_lbl (QLabel): Etichetta dinamica `Notti:` o `Giorni:`.
        duration_spin (QSpinBox): Selettore numero esplicito di notti o giorni.
        pms_badge (QLabel): Etichetta visiva reparto/IVA PMS o `Solo Doc`.
        subtotal_lbl (QLabel): Etichetta live del subtotale calcolato della riga.
        send_pms_cb (QCheckBox): Flag per inviare l'addebito automaticamente sul conto TeamSystem PMS.
    """

    def __init__(
        self,
        supplement: Any,
        on_change: Optional[Callable[[], None]] = None,
        max_quantity: int = 20,
        on_remove: Optional[Callable[["SupplementRowComponent"], None]] = None,
        *,
        is_custom_row: bool = False,
        on_duplicate: Optional[Callable[["SupplementRowComponent"], None]] = None,
        stay_nights: int = 1,
        total_guests: int = 2,
        doc_lang: Optional[str] = None,
        duration_units: Optional[int] = None,
        is_name_custom: bool = False,
    ) -> None:
        """Inizializza una riga supplemento catalogo o addebito POS/generico (`__init__`).

        Args:
            supplement (Any): Istanza DTO catalogo `RemoteCatalogItemDto` oppure dizionario specifica POS/generico.
            on_change (Optional[Callable[[], None]]): Callback invocato al cambio valore.
            max_quantity (int): Quantità massima della combobox.
            on_remove (Optional[Callable[['SupplementRowComponent'], None]]): Callback al clic su `✕`.
            is_custom_row (bool): Se `True`, marca la riga come dinamica/custom.
            on_duplicate (Optional[Callable[['SupplementRowComponent'], None]]): Callback al clic su `⧉`.
            stay_nights (int): Numero di notti correnti del soggiorno per precompilare `Notti`/`Giorni`.
            total_guests (int): Totale ospiti correnti per il calcolo del subtotale live.
            doc_lang (Optional[str]): Lingua documento corrente (es. `'IT'`, `'EN'`) per la localizzazione catalogo.
            duration_units (Optional[int]): Numero esplicito di notti/giorni salvato, oppure `None` per seguire il soggiorno.
            is_name_custom (bool): Se `True`, blocca la sovrascrittura automatica del titolo al cambio lingua.
        """
        w = QWidget()
        super().__init__(w)
        self._on_change = on_change
        self._on_remove = on_remove
        self._on_duplicate = on_duplicate
        self._doc_lang: str = (doc_lang or get_ui_lang_code() or "IT").strip().upper()
        self._stay_nights: int = max(1, int(stay_nights or 1))
        self._total_guests: int = max(1, int(total_guests or 1))
        self._user_edited_title: bool = False

        if isinstance(supplement, dict):
            raw_sid = supplement.get("supplement_id")
            self.supplement_id: Optional[int] = int(raw_sid) if raw_sid is not None else None
            self.is_custom_row = bool(is_custom_row or self.supplement_id is None)
            self.default_price = float(supplement.get("unit_price", supplement.get("default_price", 0.0)) or 0.0)
            init_qty = max(1, int(supplement.get("quantity", 1) or 1))
            raw_logic = supplement.get("pricing_logic") or "PER_STAY"
            init_name = str(supplement.get("name") or supplement.get("snapshot_supplement_name") or "").strip()
            init_desc = str(supplement.get("description") or supplement.get("snapshot_supplement_description") or "")
            raw_dur = duration_units if duration_units is not None else supplement.get("duration_units")
            cat_item = (
                next((s for s in CatalogHttpCache.get_items("supplements") if s.id == self.supplement_id), None)
                if self.supplement_id is not None
                else None
            )
            self._catalog_auto_name: str = (
                cat_item.get_localized("name", self._doc_lang) if cat_item is not None else ""
            )
            if not init_name and self._catalog_auto_name:
                init_name = self._catalog_auto_name
            explicit_custom_flag = bool(supplement.get("is_name_custom", is_name_custom))
            if self.supplement_id is None:
                self.is_name_custom = True
            elif explicit_custom_flag:
                self.is_name_custom = True
            elif self._catalog_auto_name and init_name:
                # Verifica se il nome salvato coincide con una traduzione di catalogo
                cat_names = {
                    str(v).strip().lower()
                    for v in (cat_item.get_translations_map("name").values() if cat_item is not None else ())
                    if str(v or "").strip()
                }
                self.is_name_custom = bool(cat_names and init_name.strip().lower() not in cat_names)
            else:
                self.is_name_custom = False
            init_pos = {
                "pms_product_id": supplement.get("pms_product_id"),
                "pms_charge_category_id": supplement.get("pms_charge_category_id"),
                "pms_charge_category_name": str(supplement.get("pms_charge_category_name") or ""),
                "pms_vat_id": supplement.get("pms_vat_id"),
                "pms_vat_rate": supplement.get("pms_vat_rate"),
                "pms_description": str(supplement.get("pms_description") or init_name),
                "send_to_pms": bool(supplement.get("send_to_pms", False)),
                "target_room_index": supplement.get("target_room_index"),
            }
        else:
            self.supplement_id = getattr(supplement, "id", None)
            self.is_custom_row = bool(is_custom_row or self.supplement_id is None)
            self.default_price = float(getattr(supplement, "default_price", 0.0) or 0.0)
            init_qty = 1
            raw_logic = getattr(getattr(supplement, "pricing_logic", None), "value", getattr(supplement, "pricing_logic", "PER_STAY"))
            self._catalog_auto_name = supplement.get_localized("name", self._doc_lang)
            init_name = self._catalog_auto_name
            init_desc = ""
            raw_dur = duration_units
            self.is_name_custom = bool(is_name_custom)
            init_pos = {
                "pms_product_id": getattr(supplement, "pms_product_id", None),
                "pms_charge_category_id": getattr(supplement, "pms_charge_category_id", None),
                "pms_charge_category_name": str(getattr(supplement, "pms_charge_category_name", "") or ""),
                "pms_vat_id": getattr(supplement, "pms_vat_id", None),
                "pms_vat_rate": getattr(supplement, "pms_vat_rate", None),
                "pms_description": str(getattr(supplement, "pms_description", "") or ""),
                "send_to_pms": bool(getattr(supplement, "send_to_pms", False)),
                "target_room_index": None,
            }

        self.max_quantity = max(1, max_quantity)
        try:
            init_logic = (
                raw_logic
                if isinstance(raw_logic, PricingLogic)
                else PricingLogic(str(raw_logic or "PER_STAY").strip().upper())
            )
        except ValueError:
            init_logic = PricingLogic.PER_STAY

        self._custom_description: str = init_desc
        self._default_pos_meta: dict[str, Any] = dict(init_pos)
        self._pos_meta: dict[str, Any] = dict(init_pos)

        if raw_dur is not None and int(raw_dur) > 0:
            self._explicit_duration_units: Optional[int] = int(raw_dur)
            self._duration_manually_overridden: bool = True
        else:
            self._explicit_duration_units = None
            self._duration_manually_overridden = False

        w.setObjectName("suppCard")
        w.setStyleSheet(
            "QWidget#suppCard {"
            "  background-color: #F8FAFC;"
            "  border: 1px solid #CBD5E1;"
            "  border-radius: 8px;"
            "}"
            "QWidget#suppCard:hover {"
            "  border-color: #94A3B8;"
            "  background-color: #FFFFFF;"
            "}"
            "QWidget#suppCard QLabel {"
            "  background-color: transparent;"
            "  border: none;"
            "}"
            "QWidget#suppCard QComboBox,"
            "QWidget#suppCard QDoubleSpinBox,"
            "QWidget#suppCard QSpinBox {"
            "  max-width: 16777215px;"
            "}"
        )

        card_lay = QVBoxLayout(w)
        card_lay.setContentsMargins(10, 9, 10, 9)
        card_lay.setSpacing(8)

        # Riga 1 (Testata): attivazione, titolo editabile inline, duplica e rimozione
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(6)

        self.checkbox = QCheckBox("")
        self.checkbox.setChecked(True)
        self.checkbox.setFixedWidth(20)
        self.checkbox.setProperty("supp_id", self.supplement_id)
        self.checkbox.setAccessibleName("Attiva supplemento nel documento")
        self.checkbox.setToolTip("Includi o escludi temporaneamente questa riga dal documento")

        self.name_edit: QLineEdit = QLineEdit(init_name)
        self.name_edit.setPlaceholderText("Descrizione addebito / supplemento...")
        self.name_edit.setAccessibleName("Descrizione supplemento")
        self.name_edit.setToolTip(
            "Titolo della voce sul documento (modificabile es. 'Garage notte 31/12'). "
            "Se non modificato, si traduce automaticamente al cambio lingua."
        )
        self.name_edit.setStyleSheet(
            "QLineEdit { font-weight: 600; color: #0F172A; font-size: 12.5px; padding: 4px 8px; "
            "border: 1px solid #94A3B8; border-radius: 6px; background-color: #FFFFFF; max-width: 16777215px; }"
            "QLineEdit:focus { border: 2px solid #0284C7; padding: 3px 7px; }"
        )
        self.name_edit.textEdited.connect(self._on_name_edited)
        header_row.addWidget(self.checkbox)
        header_row.addWidget(self.name_edit, 1)

        self.duplicate_btn = QPushButton("")
        self.duplicate_btn.setObjectName("compactIconBtn")
        self.duplicate_btn.setIcon(tinted_svg_icon(resource_path("assets/icons/copy.svg"), "#334155", 13))
        self.duplicate_btn.setFixedSize(28, 28)
        self.duplicate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.duplicate_btn.setAccessibleName("Duplica supplemento")
        self.duplicate_btn.setToolTip("Duplica supplemento (es. per aggiungere una tariffa diversa su un'altra notte)")
        self.duplicate_btn.clicked.connect(self._handle_duplicate)
        header_row.addWidget(self.duplicate_btn)

        self.remove_btn = QPushButton("×")
        self.remove_btn.setObjectName("clearIconBtn")
        self.remove_btn.setFixedSize(28, 28)
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.setAccessibleName("Rimuovi supplemento")
        self.remove_btn.setToolTip("Rimuovi supplemento dal documento")
        self.remove_btn.clicked.connect(self._handle_remove)
        header_row.addWidget(self.remove_btn)
        card_lay.addLayout(header_row)

        # Riga 2 (Parametri economici su griglia a 2 fasce — zero overlap a qualsiasi larghezza)
        params_grid = QGridLayout()
        params_grid.setContentsMargins(0, 0, 0, 0)
        params_grid.setHorizontalSpacing(8)
        params_grid.setVerticalSpacing(4)

        lbl_style = "color: #334155; font-size: 11.5px; font-weight: 600; background-color: transparent; border: none;"
        price_lbl = QLabel("Prezzo unitario")
        price_lbl.setStyleSheet(lbl_style)

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.0, 99999.0)
        self.price_spin.setDecimals(2)
        self.price_spin.setSuffix(" €")
        self.price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.price_spin.setValue(self.default_price)
        self.price_spin.setMinimumWidth(92)
        self.price_spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.price_spin.setAccessibleName("Prezzo unitario supplemento")
        self.price_spin.setToolTip("Prezzo unitario (0,00 € = Incluso / Omaggio)")
        price_lbl.setBuddy(self.price_spin)

        qty_lbl = QLabel("Quantità")
        qty_lbl.setStyleSheet(lbl_style)

        self.qty_combo = QComboBox()
        self.qty_combo.setEditable(True)
        self.set_max_quantity(max(self.max_quantity, init_qty))
        self.qty_combo.setCurrentText(str(init_qty))
        self.qty_combo.setMinimumWidth(68)
        self.qty_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.qty_combo.setAccessibleName("Quantità supplemento")
        self.qty_combo.setToolTip("Numero di unità / auto / pezzi (separato dalle notti/giorni)")
        qty_lbl.setBuddy(self.qty_combo)

        self.duration_lbl = QLabel("Notti")
        self.duration_lbl.setStyleSheet(lbl_style)

        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(1, 365)
        self.duration_spin.setMinimumWidth(68)
        self.duration_spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.duration_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.duration_spin.setAccessibleName("Notti o giorni supplemento")
        self.duration_spin.setToolTip(
            "Numero di notti o giorni applicati a questo supplemento "
            "(precompilato dalle date soggiorno, liberamente modificabile es. 3 notti su 4)"
        )
        self.duration_lbl.setBuddy(self.duration_spin)

        logic_lbl = QLabel("Cadenza di calcolo")
        logic_lbl.setStyleSheet(lbl_style)

        self.logic_combo = QComboBox()
        for logic_enum, logic_lbl_txt in _LOGIC_SHORT_LABELS:
            self.logic_combo.addItem(logic_lbl_txt, logic_enum.value)
        self.logic_combo.setMinimumWidth(140)
        self.logic_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.logic_combo.setAccessibleName("Cadenza di calcolo supplemento")
        self.logic_combo.setToolTip("Cadenza di calcolo / Pricing logic")
        logic_lbl.setBuddy(self.logic_combo)
        self.pricing_logic = init_logic

        params_grid.addWidget(price_lbl, 0, 0)
        params_grid.addWidget(qty_lbl, 0, 1)
        params_grid.addWidget(self.duration_lbl, 0, 2)
        params_grid.addWidget(self.price_spin, 1, 0)
        params_grid.addWidget(self.qty_combo, 1, 1)
        params_grid.addWidget(self.duration_spin, 1, 2)
        params_grid.addWidget(logic_lbl, 2, 0, 1, 3)
        params_grid.addWidget(self.logic_combo, 3, 0, 1, 3)
        params_grid.setColumnStretch(0, 3)
        params_grid.setColumnStretch(1, 2)
        params_grid.setColumnStretch(2, 2)
        card_lay.addLayout(params_grid)

        # Riga 3 (Integrazione PMS + Subtotale live): Flag invio, badge reparto/IVA e totale riga live
        pms_row = QHBoxLayout()
        pms_row.setContentsMargins(0, 2, 0, 0)
        pms_row.setSpacing(6)

        self.send_pms_cb = QCheckBox("Invia al PMS")
        self.send_pms_cb.setToolTip("Invia automaticamente questo addebito sul conto TeamSystem PMS")
        self.send_pms_cb.setStyleSheet("QCheckBox { font-size: 11.5px; color: #334155; font-weight: 600; }")
        self.send_pms_cb.toggled.connect(self._on_send_pms_toggled)
        pms_row.addWidget(self.send_pms_cb)

        self.pms_badge = QLabel()
        self.pms_badge.setStyleSheet("font-size: 10.5px; font-weight: 700; padding: 2px 7px; border-radius: 8px;")
        pms_row.addWidget(self.pms_badge)
        pms_row.addStretch()

        self.subtotal_lbl = QLabel("0,00 €")
        self.subtotal_lbl.setStyleSheet(
            "font-size: 11.5px; font-weight: 700; color: #1E40AF; "
            "background-color: #EFF6FF; border: 1px solid #93C5FD; "
            "border-radius: 8px; padding: 2px 9px;"
        )
        pms_row.addWidget(self.subtotal_lbl)
        card_lay.addLayout(pms_row)

        self._sync_duration_controls()
        self._refresh_pms_controls()
        self._update_subtotal_display()

        self.price_spin.valueChanged.connect(self._update_subtotal_display)
        self.qty_combo.currentTextChanged.connect(self._update_subtotal_display)
        self.logic_combo.currentIndexChanged.connect(self._on_logic_changed)
        self.duration_spin.valueChanged.connect(self._on_duration_changed)

        self.widget.setVisible(True)
        if on_change is not None:
            self.connect_signals(on_change)

    def _on_name_edited(self, new_text: str) -> None:
        """Registra la personalizzazione manuale del titolo della riga (`_on_name_edited`).

        Args:
            new_text (str): Nuovo testo digitato dall'operatore.
        """
        self._user_edited_title = True
        if self.supplement_id is not None and self._catalog_auto_name:
            self.is_name_custom = new_text.strip() != self._catalog_auto_name.strip()
        else:
            self.is_name_custom = True

    def apply_language(self, lang_code: str) -> None:
        """Aggiorna il titolo visualizzato nella nuova lingua documento se non personalizzato (`apply_language`).

        Args:
            lang_code (str): Codice lingua (es. `'IT'`, `'EN'`, `'DE'`).
        """
        self._doc_lang = (lang_code or "IT").strip().upper()
        if self.supplement_id is None or self.is_name_custom:
            return
        cat_item = next(
            (s for s in CatalogHttpCache.get_items("supplements") if s.id == self.supplement_id),
            None,
        )
        if cat_item is None:
            return
        localized = cat_item.get_localized("name", self._doc_lang)
        self._catalog_auto_name = localized
        prev_b = self.name_edit.blockSignals(True)
        try:
            self.name_edit.setText(localized)
        finally:
            self.name_edit.blockSignals(prev_b)

    def _default_duration_for_logic(self, logic: Optional[PricingLogic] = None) -> int:
        """Restituisce il valore predefinito di notti/giorni dal soggiorno corrente (`_default_duration_for_logic`).

        Args:
            logic (Optional[PricingLogic]): Logica da valutare (default: quella corrente).

        Returns:
            int: Numero di notti o giorni predefinito (`>= 1`).
        """
        eff_logic = logic or self.pricing_logic
        if eff_logic in _DAY_LOGICS:
            return max(1, self._stay_nights + 1)
        if eff_logic in _NIGHT_LOGICS:
            return max(1, self._stay_nights)
        return 1

    def _sync_duration_controls(self) -> None:
        """Mostra o nasconde il selettore `Notti`/`Giorni` in base alla cadenza attiva (`_sync_duration_controls`)."""
        logic = self.pricing_logic
        uses_dur = logic in _DURATION_LOGICS
        self.duration_lbl.setVisible(uses_dur)
        self.duration_spin.setVisible(uses_dur)
        if not uses_dur:
            return
        self.duration_lbl.setText("Giorni" if logic in _DAY_LOGICS else "Notti")
        target_val = (
            self._explicit_duration_units
            if (self._duration_manually_overridden and self._explicit_duration_units is not None)
            else self._default_duration_for_logic(logic)
        )
        prev_b = self.duration_spin.blockSignals(True)
        try:
            self.duration_spin.setValue(max(1, int(target_val)))
        finally:
            self.duration_spin.blockSignals(prev_b)

    def _on_logic_changed(self, _idx: int) -> None:
        """Aggiorna controlli durata e subtotale live quando cambia la cadenza (`_on_logic_changed`).

        Args:
            _idx (int): Indice selezionato nella combobox.
        """
        if self.pricing_logic not in _DURATION_LOGICS:
            self._duration_manually_overridden = False
            self._explicit_duration_units = None
        self._sync_duration_controls()
        self._update_subtotal_display()

    def _on_duration_changed(self, value: int) -> None:
        """Registra la modifica manuale di `Notti`/`Giorni` e aggiorna il subtotale live (`_on_duration_changed`).

        Args:
            value (int): Nuovo numero di notti o giorni impostato dall'operatore.
        """
        clean_val = max(1, int(value))
        default_val = self._default_duration_for_logic()
        if clean_val == default_val:
            self._duration_manually_overridden = False
            self._explicit_duration_units = None
        else:
            self._duration_manually_overridden = True
            self._explicit_duration_units = clean_val
        self._update_subtotal_display()

    def update_stay_context(self, stay_nights: int, total_guests: int) -> None:
        """Sincronizza notti soggiorno e numero ospiti correnti aggiornando durata automatica e subtotale (`update_stay_context`).

        Args:
            stay_nights (int): Numero di notti del soggiorno corrente.
            total_guests (int): Numero totale di ospiti corrente.
        """
        self._stay_nights = max(1, int(stay_nights or 1))
        self._total_guests = max(1, int(total_guests or 1))
        if not self._duration_manually_overridden and self.pricing_logic in _DURATION_LOGICS:
            prev_b = self.duration_spin.blockSignals(True)
            try:
                self.duration_spin.setValue(self._default_duration_for_logic())
            finally:
                self.duration_spin.blockSignals(prev_b)
        self._update_subtotal_display()

    @property
    def quantity(self) -> int:
        """Restituisce la quantità intera (unità/auto) selezionata sulla riga (`quantity`).

        Returns:
            int: Quantità intera (`>= 1`).
        """
        try:
            return max(1, int(self.qty_combo.currentText().strip() or "1"))
        except (ValueError, TypeError):
            return 1

    @property
    def duration_units(self) -> Optional[int]:
        """Restituisce l'eventuale override esplicito di notti/giorni (`duration_units`).

        Returns:
            Optional[int]: Numero esplicito (`>= 1`) se personalizzato su una logica giornaliera, altrimenti `None`.
        """
        if self.pricing_logic not in _DURATION_LOGICS:
            return None
        return self._explicit_duration_units

    def set_duration_units(self, value: Optional[int]) -> None:
        """Imposta programmaticamente il numero di notti/giorni della riga (`set_duration_units`).

        Args:
            value (Optional[int]): Numero esplicito (`>= 1`) oppure `None` per seguire automaticamente il soggiorno.
        """
        if value is not None and int(value) > 0:
            self._explicit_duration_units = int(value)
            self._duration_manually_overridden = True
        else:
            self._explicit_duration_units = None
            self._duration_manually_overridden = False
        self._sync_duration_controls()
        self._update_subtotal_display()

    def effective_duration_units(self) -> int:
        """Calcola il numero effettivo di notti o giorni applicato alla riga (`effective_duration_units`).

        Returns:
            int: Moltiplicatore di durata effettivo (`1` per cadenze non giornaliere).
        """
        if self.pricing_logic not in _DURATION_LOGICS:
            return 1
        if self._duration_manually_overridden and self._explicit_duration_units is not None:
            return max(1, int(self._explicit_duration_units))
        return self._default_duration_for_logic()

    def calculate_live_subtotal(self) -> float:
        """Calcola in tempo reale il subtotale della riga supplemento (`calculate_live_subtotal`).

        Returns:
            float: Importo totale calcolato della riga in Euro.
        """
        unit_p = float(self.price_spin.value())
        qty = self.quantity
        dur = self.effective_duration_units()
        guests = max(1, self._total_guests)
        logic = self.pricing_logic
        if logic in (PricingLogic.PER_NIGHT, PricingLogic.PER_DAY):
            return round_currency(unit_p * qty * dur)
        if logic == PricingLogic.PER_PERSON:
            return round_currency(unit_p * qty * guests)
        if logic in (PricingLogic.PER_PERSON_PER_NIGHT, PricingLogic.PER_PERSON_PER_DAY):
            return round_currency(unit_p * qty * guests * dur)
        return round_currency(unit_p * qty)

    def _update_subtotal_display(self) -> None:
        """Aggiorna il badge con la formula compatta e il totale calcolato live della riga (`_update_subtotal_display`)."""
        if not hasattr(self, "subtotal_lbl"):
            return
        total = self.calculate_live_subtotal()
        unit_p = float(self.price_spin.value())
        if unit_p <= 0.0:
            self.subtotal_lbl.setText("Incluso (0,00 €)")
            self.subtotal_lbl.setToolTip("Supplemento omaggio / incluso")
            return
        qty = self.quantity
        dur = self.effective_duration_units()
        guests = max(1, self._total_guests)
        logic = self.pricing_logic
        parts: list[str] = [f"{unit_p:,.2f} €"]
        if qty > 1:
            parts.append(f"× {qty}")
        if logic in (PricingLogic.PER_PERSON, PricingLogic.PER_PERSON_PER_NIGHT, PricingLogic.PER_PERSON_PER_DAY):
            parts.append(f"× {guests} osp.")
        if logic in _NIGHT_LOGICS:
            parts.append(f"× {dur} {'notte' if dur == 1 else 'notti'}")
        elif logic in _DAY_LOGICS:
            parts.append(f"× {dur} {'giorno' if dur == 1 else 'giorni'}")
        formula = " ".join(parts)
        self.subtotal_lbl.setText(f"= {total:,.2f} €")
        self.subtotal_lbl.setToolTip(f"Calcolo riga: {formula} = {total:,.2f} €")

    def export_spec(self) -> dict[str, Any]:
        """Esporta lo stato completo della riga come dizionario serializzabile per duplicazione o reload (`export_spec`).

        Returns:
            dict[str, Any]: Dizionario pronto per ricreare una `SupplementRowComponent` identica.
        """
        meta = self.get_pos_metadata()
        meta["supplement_id"] = self.supplement_id
        meta["name"] = self.name_edit.text().strip()
        meta["description"] = self._custom_description
        meta["unit_price"] = float(self.price_spin.value())
        meta["pricing_logic"] = self.pricing_logic.value
        meta["quantity"] = self.quantity
        meta["duration_units"] = self.duration_units
        meta["is_name_custom"] = bool(self.is_name_custom)
        meta["is_custom_row"] = bool(self.is_custom_row)
        return meta

    @property
    def pricing_logic(self) -> PricingLogic:
        """Restituisce la cadenza di calcolo attualmente selezionata sulla riga (`pricing_logic`).

        Returns:
            PricingLogic: Enum `PricingLogic` corrente.
        """
        raw = self.logic_combo.currentData() if hasattr(self, "logic_combo") else "PER_STAY"
        try:
            return PricingLogic(str(raw or "PER_STAY"))
        except ValueError:
            return PricingLogic.PER_STAY

    @pricing_logic.setter
    def pricing_logic(self, value: PricingLogic | str) -> None:
        """Imposta la cadenza selezionata sulla combobox della riga (`pricing_logic`).

        Args:
            value (PricingLogic | str): Nuova logica di tariffazione.
        """
        val = value.value if isinstance(value, PricingLogic) else str(value or "PER_STAY").strip().upper()
        idx = self.logic_combo.findData(val)
        if idx >= 0:
            self.logic_combo.setCurrentIndex(idx)
        if hasattr(self, "duration_spin"):
            self._sync_duration_controls()
        if hasattr(self, "subtotal_lbl"):
            self._update_subtotal_display()

    def _on_send_pms_toggled(self, checked: bool) -> None:
        """Aggiorna stato interno e badge PMS al clic della checkbox `PMS` (`_on_send_pms_toggled`).

        Args:
            checked (bool): Stato del flag invio al PMS.
        """
        self._pos_meta["send_to_pms"] = bool(checked)
        self._update_pms_badge()

    def _refresh_pms_controls(self) -> None:
        """Sincronizza checkbox e badge PMS con i metadati correnti della riga (`_refresh_pms_controls`)."""
        has_cat = bool(
            str(self._pos_meta.get("pms_charge_category_id") or "").strip()
            or str(self._pos_meta.get("pms_charge_category_name") or "").strip()
            or str(self._pos_meta.get("pms_product_id") or "").strip()
        )
        self.send_pms_cb.blockSignals(True)
        self.send_pms_cb.setEnabled(has_cat)
        self.send_pms_cb.setChecked(bool(has_cat and self._pos_meta.get("send_to_pms", False)))
        if not has_cat:
            self.send_pms_cb.setToolTip(
                "Nessun reparto/articolo POS PMS associato (solo documento). "
                "Collegalo in Impostazioni o scegli da 'Da POS PMS'."
            )
        else:
            self.send_pms_cb.setToolTip("Invia automaticamente questo addebito sul conto TeamSystem PMS")
        self.send_pms_cb.blockSignals(False)
        self._update_pms_badge()

    def _update_pms_badge(self) -> None:
        """Aggiorna colore e testo del badge reparto/IVA PMS sulla riga (`_update_pms_badge`)."""
        cat_name = str(self._pos_meta.get("pms_charge_category_name") or "").strip()
        vat_rate = self._pos_meta.get("pms_vat_rate")
        send_on = bool(self.send_pms_cb.isChecked() and self.send_pms_cb.isEnabled())
        if send_on and (cat_name or self._pos_meta.get("pms_product_id")):
            lbl = cat_name or "POS"
            if vat_rate is not None:
                vf = normalize_vat_rate_percent(vat_rate)
                if vf is not None:
                    vstr = str(int(vf)) if vf.is_integer() else f"{vf:g}"
                    lbl = f"{lbl} · IVA {vstr}%"
            self.pms_badge.setText(lbl)
            self.pms_badge.setStyleSheet(
                "background-color: #F3E8FF; color: #6B21A8; border: 1px solid #D8B4FE; "
                "font-size: 10.5px; font-weight: 700; padding: 2px 7px; border-radius: 8px;"
            )
        else:
            self.pms_badge.setText("Solo Doc")
            self.pms_badge.setStyleSheet(
                "background-color: #F1F5F9; color: #475569; border: 1px solid #CBD5E1; "
                "font-size: 10.5px; font-weight: 600; padding: 2px 7px; border-radius: 8px;"
            )

    def get_pos_metadata(self) -> dict[str, Any]:
        """Restituisce una copia dei metadati POS correnti della riga (`get_pos_metadata`).

        Returns:
            dict[str, Any]: Dizionario campi POS (`pms_product_id`, `pms_charge_category_id`, ecc.).
        """
        out = dict(self._pos_meta)
        out["send_to_pms"] = bool(self.send_pms_cb.isChecked() and self.send_pms_cb.isEnabled())
        return out

    def apply_pos_metadata(self, meta: dict[str, Any]) -> None:
        """Applica metadati POS caricati da un documento salvato o dal selettore POS (`apply_pos_metadata`).

        Args:
            meta (dict[str, Any]): Dizionario contenente i campi `pms_*`, `pricing_logic`, `duration_units`, `is_name_custom`.
        """
        for key in (
            "pms_product_id",
            "pms_charge_category_id",
            "pms_charge_category_name",
            "pms_vat_id",
            "pms_vat_rate",
            "pms_description",
            "send_to_pms",
            "target_room_index",
        ):
            if key in meta:
                self._pos_meta[key] = meta[key]
        if meta.get("pricing_logic") is not None:
            self.pricing_logic = meta["pricing_logic"]
        if "duration_units" in meta:
            self.set_duration_units(meta["duration_units"])
        if "is_name_custom" in meta:
            self.is_name_custom = bool(meta["is_name_custom"])
        self._refresh_pms_controls()
        self._update_subtotal_display()

    def _handle_duplicate(self) -> None:
        """Invoca il callback di duplicazione riga (`_handle_duplicate`)."""
        if self._on_duplicate is not None:
            self._on_duplicate(self)

    def _handle_remove(self) -> None:
        """Gestisce l'evento o il callback relativo a rimozione (`_handle_remove`) di `SupplementRowComponent`."""
        self.checkbox.setChecked(False)
        self.widget.hide()
        if self._on_remove is not None:
            self._on_remove(self)

    def set_max_quantity(self, max_q: int) -> None:
        """Imposta e aggiorna massimo quantità (`set_max_quantity`) di `SupplementRowComponent`.

        Args:
            max_q (int): Parametro relativo a massimo q (`max_q`).
        """
        self.max_quantity = max(1, max_q)
        cur_val = self.qty_combo.currentText()
        self.qty_combo.clear()
        self.qty_combo.addItems([str(i) for i in range(1, self.max_quantity + 1)])
        if cur_val:
            self.qty_combo.setCurrentText(cur_val)
        else:
            self.qty_combo.setCurrentText("1")

    def connect_signals(self, on_change: Optional[Callable[[], None]] = None) -> None:
        """Esegue l'operazione di connessione segnali Qt (`connect_signals`) di `SupplementRowComponent`.

        Args:
            on_change (Optional[Callable[[], None]]): Parametro relativo a su modifica (`on_change`).
        """
        cb = on_change or self._on_change
        if cb is not None:
            self.checkbox.stateChanged.connect(cb)
            self.qty_combo.currentTextChanged.connect(cb)
            self.price_spin.valueChanged.connect(cb)
            self.logic_combo.currentIndexChanged.connect(cb)
            self.duration_spin.valueChanged.connect(cb)
            self.send_pms_cb.toggled.connect(cb)
            self.name_edit.textChanged.connect(cb)

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `SupplementRowComponent`."""
        sigs: list[Any] = [
            self.checkbox.stateChanged,
            self.qty_combo.currentTextChanged,
            self.price_spin.valueChanged,
            self.logic_combo.currentIndexChanged,
            self.duration_spin.valueChanged,
            self.send_pms_cb.toggled,
            self.name_edit.textChanged,
        ]
        for sig in sigs:
            try:
                sig.disconnect()
            except TypeError:
                pass
        # Riallaccia i collegamenti interni della riga
        self.send_pms_cb.toggled.connect(self._on_send_pms_toggled)
        self.price_spin.valueChanged.connect(self._update_subtotal_display)
        self.qty_combo.currentTextChanged.connect(self._update_subtotal_display)
        self.logic_combo.currentIndexChanged.connect(self._on_logic_changed)
        self.duration_spin.valueChanged.connect(self._on_duration_changed)

    def reset_to_default(self) -> None:
        """Rimuove o azzera a predefinito (`reset_to_default`) di `SupplementRowComponent`."""
        self.checkbox.setChecked(False)
        self.qty_combo.setCurrentText("1")
        self.price_spin.setValue(float(self.default_price))
        self.set_duration_units(None)
        self._pos_meta = dict(self._default_pos_meta)
        self._refresh_pms_controls()
        self.widget.hide()

    def to_domain(
        self,
        session: Any,
        lang: Language,
        **kwargs: Any,
    ) -> Optional[SupplementLineItem]:
        """Converte la riga UI nell'entità di dominio `SupplementLineItem` (`to_domain`).

        Args:
            session (Any): Sessione SQLAlchemy attiva oppure `None`.
            lang (Language): Lingua selezionata sul documento.
            **kwargs (Any): Parametri opzionali (incluso `loaded_snapshots`).

        Returns:
            Optional[SupplementLineItem]: Istanza validata o `None` se deselezionata.
        """
        _ = session
        if not self.checkbox.isChecked():
            return None

        supp_quantity = self.quantity
        effective_logic = self.pricing_logic
        eff_duration = self.duration_units
        meta = self.get_pos_metadata()
        edited_name = self.name_edit.text().strip()

        if self.supplement_id is None:
            custom_name = edited_name or "Addebito POS"
            pms_desc = (
                custom_name
                if self._user_edited_title
                else (str(meta.get("pms_description") or "").strip() or custom_name)
            )
            return AbstractSupplement.create(
                supplement_id=None,
                quantity=supp_quantity,
                default_price=float(self.price_spin.value()),
                pricing_logic=effective_logic,
                snapshot_supplement_name=custom_name,
                snapshot_supplement_description=self._custom_description,
                pms_product_id=(str(meta["pms_product_id"]).strip() if meta.get("pms_product_id") else None),
                pms_charge_category_id=(
                    str(meta["pms_charge_category_id"]).strip() if meta.get("pms_charge_category_id") else None
                ),
                pms_charge_category_name=str(meta.get("pms_charge_category_name") or "").strip(),
                pms_vat_id=(str(meta["pms_vat_id"]).strip() if meta.get("pms_vat_id") else None),
                pms_vat_rate=(float(meta["pms_vat_rate"]) if meta.get("pms_vat_rate") is not None else None),
                pms_description=pms_desc,
                send_to_pms=bool(meta.get("send_to_pms", False)),
                target_room_index=meta.get("target_room_index"),
                duration_units=eff_duration,
                is_name_custom=True,
            )

        supp = next(
            (s for s in CatalogHttpCache.get_items("supplements") if s.id == self.supplement_id),
            None,
        )
        if not supp:
            fallback_name = edited_name or "Supplemento"
            pms_desc = fallback_name if self.is_name_custom else (str(meta.get("pms_description") or "").strip() or fallback_name)
            return AbstractSupplement.create(
                supplement_id=self.supplement_id,
                quantity=supp_quantity,
                default_price=float(self.price_spin.value()),
                pricing_logic=effective_logic,
                snapshot_supplement_name=fallback_name,
                snapshot_supplement_description=self._custom_description,
                pms_product_id=(str(meta["pms_product_id"]).strip() if meta.get("pms_product_id") else None),
                pms_charge_category_id=(
                    str(meta["pms_charge_category_id"]).strip() if meta.get("pms_charge_category_id") else None
                ),
                pms_charge_category_name=str(meta.get("pms_charge_category_name") or "").strip(),
                pms_vat_id=(str(meta["pms_vat_id"]).strip() if meta.get("pms_vat_id") else None),
                pms_vat_rate=(float(meta["pms_vat_rate"]) if meta.get("pms_vat_rate") is not None else None),
                pms_description=pms_desc,
                send_to_pms=bool(meta.get("send_to_pms", False)),
                target_room_index=meta.get("target_room_index"),
                duration_units=eff_duration,
                is_name_custom=bool(self.is_name_custom),
            )

        if self.is_name_custom and edited_name:
            supp_name = edited_name
            supp_desc = self._custom_description or supp.get_localized("description", lang)
            pms_desc = edited_name
        else:
            supp_name = supp.get_localized("name", lang) or edited_name
            supp_desc = supp.get_localized("description", lang)
            pms_desc = str(meta.get("pms_description") or "").strip() or supp.get_localized("name", "IT") or supp_name

        return AbstractSupplement.create(
            supplement_id=supp.id,
            quantity=supp_quantity,
            default_price=float(self.price_spin.value()),
            pricing_logic=effective_logic,
            snapshot_supplement_name=supp_name,
            snapshot_supplement_description=supp_desc,
            pms_product_id=(str(meta["pms_product_id"]).strip() if meta.get("pms_product_id") else None),
            pms_charge_category_id=(
                str(meta["pms_charge_category_id"]).strip() if meta.get("pms_charge_category_id") else None
            ),
            pms_charge_category_name=str(meta.get("pms_charge_category_name") or "").strip(),
            pms_vat_id=(str(meta["pms_vat_id"]).strip() if meta.get("pms_vat_id") else None),
            pms_vat_rate=(float(meta["pms_vat_rate"]) if meta.get("pms_vat_rate") is not None else None),
            pms_description=pms_desc,
            send_to_pms=bool(meta.get("send_to_pms", False)),
            target_room_index=meta.get("target_room_index"),
            duration_units=eff_duration,
            is_name_custom=bool(self.is_name_custom),
        )
