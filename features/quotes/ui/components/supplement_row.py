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
    QPushButton,
    QWidget,
)

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.i18n import get_ui_lang_code
from features.quotes.domain.enums import PricingLogic
from features.quotes.domain.line_items import AbstractSupplement, SupplementLineItem
from features.quotes.domain.value_objects import Language
from features.quotes.ui.components.base import GeneratorRowComponent


class SupplementRowComponent(GeneratorRowComponent):
    """Componente grafico PyQt6 `SupplementRowComponent` dedicato a supplemento riga componente (del modulo Preventivi e Conferme).

    Attributes:
        _on_change: Parametro relativo a su modifica (`_on_change`).
        _on_remove: Parametro relativo a su rimozione (`_on_remove`).
        supplement_id: Identificativo univoco relativo a supplemento (`supplement_id`).
        default_price: Importo o valore economico per predefinito prezzo (`default_price`).
        max_quantity: Parametro relativo a massimo quantità (`max_quantity`).
        pricing_logic: Parametro relativo a tariffazione logica di calcolo (`pricing_logic`).
        checkbox: Parametro relativo a casella di spunta (`checkbox`).
        price_spin: Parametro relativo a prezzo controllo numerico (`price_spin`).
        qty_combo: Parametro relativo a quantità menu a tendina (`qty_combo`).
        remove_btn: Parametro relativo a rimozione pulsante (`remove_btn`).
    """

    def __init__(
        self,
        supplement: Any,
        on_change: Optional[Callable[[], None]] = None,
        max_quantity: int = 20,
        on_remove: Optional[Callable[["SupplementRowComponent"], None]] = None,
    ) -> None:
        """Inizializza una nuova istanza di `SupplementRowComponent` configurando lo stato interno e le dipendenze.

        Args:
            supplement (Any): Istanza ORM `Supplement` o DTO `RemoteCatalogItemDto`.
            on_change (Optional[Callable[[], None]]): Parametro relativo a su modifica (`on_change`).
            max_quantity (int): Parametro relativo a massimo quantità (`max_quantity`).
            on_remove (Optional[Callable[['SupplementRowComponent'], None]]): Parametro relativo a su rimozione (`on_remove`).
        """
        w = QWidget()
        super().__init__(w)
        self._on_change = on_change
        self._on_remove = on_remove
        self.supplement_id = supplement.id
        self.default_price = supplement.default_price
        self.max_quantity = max(1, max_quantity)
        raw_logic = getattr(supplement.pricing_logic, "value", supplement.pricing_logic)
        self.pricing_logic = (
            supplement.pricing_logic
            if isinstance(supplement.pricing_logic, PricingLogic)
            else PricingLogic(str(raw_logic or "PER_STAY"))
        )

        w.setStyleSheet(
            "QWidget {"
            "  background-color: #FFFFFF;"
            "  border: 1px solid #E2E8F0;"
            "  border-radius: 4px;"
            "}"
            "QWidget:hover {"
            "  border-color: #CBD5E1;"
            "}"
        )

        hlay = QHBoxLayout(w)
        hlay.setContentsMargins(6, 4, 6, 4)
        hlay.setSpacing(8)

        logic_val = self.pricing_logic.value
        cb_label = f"{supplement.get_localized('name', get_ui_lang_code())} ({logic_val})"
        self.checkbox = QCheckBox(cb_label)
        self.checkbox.setProperty("supp_id", supplement.id)
        self.checkbox.setStyleSheet("QCheckBox { font-weight: 500; color: #1E293B; font-size: 12px; }")

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.0, 99999.0)
        self.price_spin.setDecimals(2)
        self.price_spin.setSuffix(" €")
        self.price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.price_spin.setValue(supplement.default_price)
        self.price_spin.setFixedWidth(85)
        self.price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.price_spin.setToolTip("Prezzo unitario / Unit price (modificabile)")

        self.qty_combo = QComboBox()
        self.qty_combo.setEditable(True)
        self.set_max_quantity(self.max_quantity)
        self.qty_combo.setCurrentText("1")
        self.qty_combo.setFixedWidth(60)
        self.qty_combo.setToolTip("Quantità / Quantity")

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

        hlay.addWidget(self.checkbox, 1)
        hlay.addWidget(self.price_spin)
        hlay.addWidget(self.qty_combo)
        hlay.addWidget(self.remove_btn)

        # Connect state change to toggle row visibility
        self.checkbox.stateChanged.connect(self._sync_visibility)

        if on_change is not None:
            self.connect_signals(on_change)

    def _sync_visibility(self, state: int) -> None:
        """Aggiorna e sincronizza visibility (`_sync_visibility`) di `SupplementRowComponent`.

        Args:
            state (int): Parametro relativo a stato (`state`).
        """
        if self.checkbox.isChecked():
            self.widget.show()
        else:
            self.widget.hide()

    def _handle_remove(self) -> None:
        """Gestisce l'evento o il callback relativo a rimozione (`_handle_remove`) di `SupplementRowComponent`.
        """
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

    def disconnect_signals(self) -> None:
        """Esegue l'operazione di disconnect segnali Qt (`disconnect_signals`) di `SupplementRowComponent`.
        """
        for sig in (
            self.checkbox.stateChanged,
            self.qty_combo.currentTextChanged,
            self.price_spin.valueChanged,
        ):
            try:
                sig.disconnect()
            except TypeError:
                pass

    def reset_to_default(self) -> None:
        """Rimuove o azzera a predefinito (`reset_to_default`) di `SupplementRowComponent`."""
        self.checkbox.setChecked(False)
        self.qty_combo.setCurrentText("1")
        self.price_spin.setValue(float(self.default_price))
        self.widget.hide()

    def to_domain(
        self,
        session: Any,
        lang: Language,
        **kwargs: Any,
    ) -> Optional[SupplementLineItem]:
        """Esegue l'operazione di a dominio (`to_domain`) di `SupplementRowComponent`.

        Args:
            session (Any): Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
            lang (Language): Codice o enum della lingua selezionata (es. `'it'`, `'en'`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Optional[SupplementLineItem]: Istanza di `Optional[SupplementLineItem]` risultante dall'esecuzione.
        """
        if not self.checkbox.isChecked():
            return None
        if session is None or is_http_thin_client():
            supp = next(
                (s for s in CatalogHttpCache.get_items("supplements") if s.id == self.supplement_id),
                None,
            )
        else:
            from features.quotes.persistence.models import Supplement

            supp = session.get(Supplement, self.supplement_id)
        if not supp:
            return None
        try:
            supp_quantity = int(self.qty_combo.currentText().strip())
        except (ValueError, TypeError):
            supp_quantity = 1

        loaded_snapshots: dict[int, dict] = kwargs.get("loaded_snapshots") or {}
        supp_snap = loaded_snapshots.get(supp.id)
        effective_logic = (
            supp_snap["pricing_logic"]
            if supp_snap and supp_snap.get("pricing_logic") is not None
            else self.pricing_logic
        )
        if supp_snap and supp_snap.get("lang") == lang.code and supp_snap.get("name"):
            supp_name = supp_snap["name"]
            supp_desc = supp_snap.get("description") or ""
        else:
            supp_name = supp.get_localized("name", lang)
            supp_desc = supp.get_localized("description", lang)

        return AbstractSupplement.create(
            supplement_id=supp.id,
            quantity=max(1, supp_quantity),
            default_price=self.price_spin.value(),
            pricing_logic=effective_logic,
            snapshot_supplement_name=supp_name,
            snapshot_supplement_description=supp_desc,
        )
