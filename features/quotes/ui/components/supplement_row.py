"""Modulo `features/quotes/ui/components/supplement_row.py` dedicato a supplemento riga (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from typing import Any, Callable, Optional
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from features.quotes.domain.enums import PricingLogic
from features.quotes.domain.line_items import AbstractSupplement, SupplementLineItem
from features.quotes.domain.value_objects import Language
from features.quotes.ui.components.base import GeneratorRowComponent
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


class SupplementRowComponent(GeneratorRowComponent):
    """Componente grafico PyQt6 `SupplementRowComponent` per righe catalogo, articoli POS e addebiti generici (`SupplementRowComponent`).

    Attributes:
        _on_change (Optional[Callable[[], None]]): Callback invocato alla modifica dei controlli della riga.
        _on_remove (Optional[Callable[['SupplementRowComponent'], None]]): Callback di rimozione riga.
        is_custom_row (bool): `True` se la riga è stata inserita da `Da POS PMS` o `Addebito Generico`.
        supplement_id (Optional[int]): ID catalogo `Supplement` o `None` per addebiti dinamici.
        default_price (float): Tariffa unitaria iniziale.
        max_quantity (int): Quantità massima proposta nella combobox.
        checkbox (QCheckBox): Casella di attivazione della riga nel documento.
        name_edit (Optional[QLineEdit]): Campo descrizione inline editabile per righe POS/generiche.
        logic_combo (QComboBox): Selettore cadenza (`PricingLogic`).
        price_spin (QDoubleSpinBox): Spinbox prezzo unitario in Euro.
        qty_combo (QComboBox): Selettore quantità.
        pms_badge (QLabel): Etichetta visiva reparto/IVA PMS o `Solo Doc`.
        send_pms_cb (QCheckBox): Flag per inviare l'addebito automaticamente sul conto TeamSystem PMS.
        remove_btn (QPushButton): Pulsante rimozione riga.
    """

    def __init__(
        self,
        supplement: Any,
        on_change: Optional[Callable[[], None]] = None,
        max_quantity: int = 20,
        on_remove: Optional[Callable[["SupplementRowComponent"], None]] = None,
        *,
        is_custom_row: bool = False,
    ) -> None:
        """Inizializza una riga supplemento catalogo o addebito POS/generico (`__init__`).

        Args:
            supplement (Any): Istanza DTO catalogo `RemoteCatalogItemDto` oppure dizionario specifica POS/generico.
            on_change (Optional[Callable[[], None]]): Callback invocato al cambio valore.
            max_quantity (int): Quantità massima della combobox.
            on_remove (Optional[Callable[['SupplementRowComponent'], None]]): Callback al clic su `✕`.
            is_custom_row (bool): Se `True`, costruisce una riga dinamica/generica con nome editabile inline.
        """
        w = QWidget()
        super().__init__(w)
        self._on_change = on_change
        self._on_remove = on_remove
        self.is_custom_row = bool(is_custom_row or isinstance(supplement, dict))

        if isinstance(supplement, dict):
            self.supplement_id: Optional[int] = supplement.get("supplement_id")
            self.default_price = float(supplement.get("unit_price", supplement.get("default_price", 0.0)) or 0.0)
            init_qty = max(1, int(supplement.get("quantity", 1) or 1))
            raw_logic = supplement.get("pricing_logic") or "PER_STAY"
            init_name = str(supplement.get("name") or supplement.get("snapshot_supplement_name") or "").strip()
            init_desc = str(supplement.get("description") or supplement.get("snapshot_supplement_description") or "")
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
            self.default_price = float(getattr(supplement, "default_price", 0.0) or 0.0)
            init_qty = 1
            raw_logic = getattr(getattr(supplement, "pricing_logic", None), "value", getattr(supplement, "pricing_logic", "PER_STAY"))
            init_name = supplement.get_localized("name", get_ui_lang_code())
            init_desc = ""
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

        w.setObjectName("suppCard")
        w.setStyleSheet(
            "QWidget#suppCard {"
            "  background-color: #FFFFFF;"
            "  border: 1px solid #CBD5E1;"
            "  border-radius: 6px;"
            "}"
            "QWidget#suppCard:hover {"
            "  border-color: #94A3B8;"
            "  background-color: #F8FAFC;"
            "}"
        )

        card_lay = QVBoxLayout(w)
        card_lay.setContentsMargins(10, 8, 10, 8)
        card_lay.setSpacing(6)

        # Riga 1 (Testata): attivazione, titolo/descrizione e pulsante rimozione
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(6)

        if self.is_custom_row:
            self.checkbox = QCheckBox("")
            self.checkbox.setChecked(True)
            self.checkbox.setFixedWidth(18)
            self.name_edit: Optional[QLineEdit] = QLineEdit(init_name)
            self.name_edit.setPlaceholderText("Descrizione addebito / supplemento...")
            self.name_edit.setStyleSheet(
                "QLineEdit { font-weight: 600; color: #0F172A; font-size: 12px; padding: 3px 6px; "
                "border: 1px solid #CBD5E1; border-radius: 4px; background-color: #FFFFFF; }"
            )
            header_row.addWidget(self.checkbox)
            header_row.addWidget(self.name_edit, 1)
        else:
            self.name_edit = None
            self.checkbox = QCheckBox(init_name)
            self.checkbox.setProperty("supp_id", self.supplement_id)
            self.checkbox.setStyleSheet("QCheckBox { font-weight: 600; color: #0F172A; font-size: 12px; }")
            header_row.addWidget(self.checkbox, 1)

        self.remove_btn = QPushButton("✕")
        self.remove_btn.setFixedSize(24, 24)
        self.remove_btn.setToolTip("Rimuovi supplemento dal preventivo")
        self.remove_btn.setStyleSheet(
            "QPushButton {"
            "  background-color: transparent;"
            "  color: #94A3B8;"
            "  border: 1px solid #CBD5E1;"
            "  border-radius: 4px;"
            "  font-weight: bold;"
            "  font-size: 11px;"
            "}"
            "QPushButton:hover {"
            "  background-color: #FEE2E2;"
            "  color: #DC2626;"
            "  border-color: #FCA5A5;"
            "}"
        )
        self.remove_btn.clicked.connect(self._handle_remove)
        header_row.addWidget(self.remove_btn)
        card_lay.addLayout(header_row)

        # Riga 2 (Parametri economici): Prezzo, Quantità, Cadenza
        params_row = QHBoxLayout()
        params_row.setContentsMargins(0, 0, 0, 0)
        params_row.setSpacing(6)

        lbl_style = "color: #64748B; font-size: 11px; font-weight: 600;"
        price_lbl = QLabel("Prezzo:")
        price_lbl.setStyleSheet(lbl_style)
        params_row.addWidget(price_lbl)

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.0, 99999.0)
        self.price_spin.setDecimals(2)
        self.price_spin.setSuffix(" €")
        self.price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.price_spin.setValue(self.default_price)
        self.price_spin.setFixedWidth(90)
        self.price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.price_spin.setToolTip("Prezzo unitario / Unit price (0,00 € = Incluso / Omaggio)")
        params_row.addWidget(self.price_spin)

        qty_lbl = QLabel("Qtà:")
        qty_lbl.setStyleSheet(lbl_style)
        params_row.addWidget(qty_lbl)

        self.qty_combo = QComboBox()
        self.qty_combo.setEditable(True)
        self.set_max_quantity(max(self.max_quantity, init_qty))
        self.qty_combo.setCurrentText(str(init_qty))
        self.qty_combo.setFixedWidth(60)
        self.qty_combo.setToolTip("Quantità / Quantity")
        params_row.addWidget(self.qty_combo)

        logic_lbl = QLabel("Cadenza:")
        logic_lbl.setStyleSheet(lbl_style)
        params_row.addWidget(logic_lbl)

        self.logic_combo = QComboBox()
        for logic_enum, logic_lbl_txt in _LOGIC_SHORT_LABELS:
            self.logic_combo.addItem(logic_lbl_txt, logic_enum.value)
        self.logic_combo.setMinimumWidth(120)
        self.logic_combo.setToolTip("Cadenza di calcolo / Pricing logic")
        self.pricing_logic = init_logic
        params_row.addWidget(self.logic_combo, 1)
        card_lay.addLayout(params_row)

        # Riga 3 (Integrazione PMS): Flag invio e badge reparto/IVA
        pms_row = QHBoxLayout()
        pms_row.setContentsMargins(0, 0, 0, 0)
        pms_row.setSpacing(6)

        self.send_pms_cb = QCheckBox("Invia al PMS")
        self.send_pms_cb.setToolTip("Invia automaticamente questo addebito sul conto TeamSystem PMS")
        self.send_pms_cb.setStyleSheet("QCheckBox { font-size: 11px; color: #475569; font-weight: 500; }")
        self.send_pms_cb.toggled.connect(self._on_send_pms_toggled)
        pms_row.addWidget(self.send_pms_cb)

        self.pms_badge = QLabel()
        self.pms_badge.setStyleSheet("font-size: 10px; font-weight: bold; padding: 2px 6px; border-radius: 4px;")
        pms_row.addWidget(self.pms_badge)
        pms_row.addStretch()
        card_lay.addLayout(pms_row)

        self._refresh_pms_controls()

        self.checkbox.stateChanged.connect(self._sync_visibility)
        if self.is_custom_row:
            self.widget.setVisible(True)

        if on_change is not None:
            self.connect_signals(on_change)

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
                "background-color: #EDE9FE; color: #5B21B6; border: 1px solid #C4B5FD; "
                "font-size: 10px; font-weight: bold; padding: 2px 6px; border-radius: 4px;"
            )
        else:
            self.pms_badge.setText("Solo Doc")
            self.pms_badge.setStyleSheet(
                "background-color: #F1F5F9; color: #64748B; border: 1px solid #E2E8F0; "
                "font-size: 10px; font-weight: 600; padding: 2px 6px; border-radius: 4px;"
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
            meta (dict[str, Any]): Dizionario contenente i campi `pms_*` e `target_room_index`.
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
        self._refresh_pms_controls()

    def _sync_visibility(self, _state: int) -> None:
        """Aggiorna e sincronizza visibility (`_sync_visibility`) di `SupplementRowComponent`.

        Args:
            _state (int): Parametro relativo a stato (`_state`).
        """
        if self.checkbox.isChecked():
            self.widget.show()
        else:
            self.widget.hide()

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
            self.send_pms_cb.toggled.connect(cb)
            if self.name_edit is not None:
                self.name_edit.textChanged.connect(cb)

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `SupplementRowComponent`."""
        sigs: list[Any] = [
            self.checkbox.stateChanged,
            self.qty_combo.currentTextChanged,
            self.price_spin.valueChanged,
            self.logic_combo.currentIndexChanged,
            self.send_pms_cb.toggled,
        ]
        if self.name_edit is not None:
            sigs.append(self.name_edit.textChanged)
        for sig in sigs:
            try:
                sig.disconnect()
            except TypeError:
                pass
        # Riallaccia i collegamenti interni della riga
        self.checkbox.stateChanged.connect(self._sync_visibility)
        self.send_pms_cb.toggled.connect(self._on_send_pms_toggled)

    def reset_to_default(self) -> None:
        """Rimuove o azzera a predefinito (`reset_to_default`) di `SupplementRowComponent`."""
        self.checkbox.setChecked(False)
        self.qty_combo.setCurrentText("1")
        self.price_spin.setValue(float(self.default_price))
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
        try:
            supp_quantity = int(self.qty_combo.currentText().strip())
        except (ValueError, TypeError):
            supp_quantity = 1

        effective_logic = self.pricing_logic
        meta = self.get_pos_metadata()

        if self.is_custom_row or not self.supplement_id:
            custom_name = (
                self.name_edit.text().strip()
                if self.name_edit is not None
                else ""
            ) or "Addebito POS"
            pms_desc = str(meta.get("pms_description") or "").strip() or custom_name
            return AbstractSupplement.create(
                supplement_id=self.supplement_id,
                quantity=max(1, supp_quantity),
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
            )

        supp = next(
            (s for s in CatalogHttpCache.get_items("supplements") if s.id == self.supplement_id),
            None,
        )
        if not supp:
            return None

        loaded_snapshots: dict[int, dict] = kwargs.get("loaded_snapshots") or {}
        supp_snap = loaded_snapshots.get(supp.id)
        if supp_snap and supp_snap.get("lang") == lang.code and supp_snap.get("name"):
            supp_name = supp_snap["name"]
            supp_desc = supp_snap.get("description") or ""
        else:
            supp_name = supp.get_localized("name", lang)
            supp_desc = supp.get_localized("description", lang)

        pms_desc = str(meta.get("pms_description") or "").strip() or supp.get_localized("name", "IT") or supp_name
        return AbstractSupplement.create(
            supplement_id=supp.id,
            quantity=max(1, supp_quantity),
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
        )
