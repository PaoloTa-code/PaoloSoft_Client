"""Finestra di dialogo `PmsPosPickerDialog` per selezionare addebiti dal catalogo POS PMS o inserire addebiti generici on-the-spot."""
from __future__ import annotations

from typing import Any, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from api_sdk.remote_catalogs import CatalogHttpCache
from core.ui_ports import create_background_task, stop_background_task
from features.quotes.domain.enums import PricingLogic
from services.contracts.pms import PmsPosCatalog, PmsPosDepartment, PmsPosProduct

PRICING_LOGIC_LABELS: tuple[tuple[PricingLogic, str], ...] = (
    (PricingLogic.PER_STAY, "Una tantum / Soggiorno (PER_STAY)"),
    (PricingLogic.PER_NIGHT, "Per notte (PER_NIGHT)"),
    (PricingLogic.PER_DAY, "Per giorno (PER_DAY)"),
    (PricingLogic.PER_PERSON, "Per persona (PER_PERSON)"),
    (PricingLogic.PER_PERSON_PER_NIGHT, "A persona, a notte (PER_PERSON_PER_NIGHT)"),
    (PricingLogic.PER_PERSON_PER_DAY, "A persona, al giorno (PER_PERSON_PER_DAY)"),
    (PricingLogic.PER_UNIT, "Per unità (PER_UNIT)"),
)


class PmsPosPickerDialog(QDialog):
    """Dialogo modale PyQt6 modellato su `Conti -> +Addebito -> Da POS` di TeamSystem (`PmsPosPickerDialog`).

    Consente sia di scegliere rapidamente un articolo dal catalogo POS sincronizzato
    (organizzato per tab reparto/IVA) sia di creare al volo un addebito generico
    scegliendo descrizione, reparto/IVA, prezzo unitario, cadenza e quantità.

    Attributes:
        catalog (PmsPosCatalog): Catalogo POS correntemente caricato in memoria.
        start_generic (bool): Se `True`, apre direttamente il tab `Addebito Generico`.
        search_edit (QLineEdit): Casella di filtro testuale live tra reparti e articoli POS.
        sync_btn (QPushButton): Pulsante di aggiornamento live del catalogo POS da TeamSystem.
        sync_status_lbl (QLabel): Etichetta informativa con data/ora ultima sincronizzazione.
        dept_tabs (QTabWidget): Schede per ciascun reparto/IVA PMS + tab finale `Addebito Generico`.
        doc_desc_edit (QLineEdit): Descrizione mostrata al cliente nel preventivo/conferma.
        pms_desc_edit (QLineEdit): Descrizione inviata nella produzione TeamSystem PMS.
        dept_combo (QComboBox): Reparto/IVA PMS assegnato all'addebito.
        price_spin (QDoubleSpinBox): Tariffa unitaria in Euro (`0,00` consentito per omaggi).
        logic_combo (QComboBox): Cadenza di calcolo (`PricingLogic`).
        qty_spin (QSpinBox): Quantità base dell'addebito.
        send_to_pms_cb (QCheckBox): Flag per inviare l'addebito automaticamente al PMS.
    """

    def __init__(
        self,
        *,
        catalog: Optional[PmsPosCatalog] = None,
        start_generic: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il selettore POS PMS e carica i reparti/articoli (`__init__`).

        Args:
            catalog (Optional[PmsPosCatalog]): Catalogo pre-caricato opzionale; se assente usa `CatalogHttpCache`.
            start_generic (bool): Se `True`, posiziona il focus iniziale sul tab `Addebito Generico`.
            parent (Optional[QWidget]): Widget PyQt6 genitore.
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Addebito da POS PMS / Addebito Generico"))
        self.setMinimumWidth(720)
        self.setMinimumHeight(560)

        self.start_generic = bool(start_generic)
        self.catalog: PmsPosCatalog = catalog or PmsPosCatalog()
        self._selected_product: Optional[PmsPosProduct] = None
        self._pms_desc_dirty: bool = False
        self._sync_worker: Any = None
        self._result_spec: Optional[dict[str, Any]] = None
        self._dept_lists: list[tuple[PmsPosDepartment, QListWidget, int]] = []

        self._build_ui()
        if catalog is None:
            self._load_cached_catalog()
        else:
            self._populate_catalog(self.catalog)

        if self.start_generic:
            self.dept_tabs.setCurrentIndex(self.dept_tabs.count() - 1)
            self.doc_desc_edit.setFocus()

    def _build_ui(self) -> None:
        """Costruisce la gerarchia grafica di `PmsPosPickerDialog` (`_build_ui`)."""
        root = QVBoxLayout(self)
        root.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.addWidget(QLabel(self.tr("Cerca articolo POS:")))
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(self.tr("Es. Garage, Decorazione, Bottiglia, Massaggio..."))
        self.search_edit.textChanged.connect(self._on_search_changed)
        top_row.addWidget(self.search_edit, 1)

        self.sync_btn = QPushButton(self.tr("↻ Aggiorna Catalogo POS da PMS"))
        self.sync_btn.clicked.connect(self._start_catalog_sync)
        top_row.addWidget(self.sync_btn)
        root.addLayout(top_row)

        self.sync_status_lbl = QLabel(self.tr("Caricamento catalogo POS..."))
        self.sync_status_lbl.setStyleSheet("font-size: 11px; color: #64748B;")
        root.addWidget(self.sync_status_lbl)

        self.dept_tabs = QTabWidget()
        self.dept_tabs.currentChanged.connect(self._on_tab_changed)
        root.addWidget(self.dept_tabs, 1)

        # Tab generico permanente (sempre l'ultimo)
        self._generic_tab = QWidget()
        gen_lay = QVBoxLayout(self._generic_tab)
        gen_hint = QLabel(
            self.tr(
                "Inserisci qui sotto qualsiasi addebito personalizzato 'on-the-spot' non presente a listino POS\n"
                "(es. 'Cenone della Vigilia di Capodanno', € 220,00 a persona, a notte).\n"
                "Scegli il Reparto PMS (IVA) nel modulo qui sotto per contabilizzarlo sul conto TeamSystem."
            )
        )
        gen_hint.setWordWrap(True)
        gen_hint.setStyleSheet(
            "background-color: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; padding: 10px; color: #334155;"
        )
        gen_lay.addWidget(gen_hint)
        gen_lay.addStretch(1)

        form_box = QGroupBox(self.tr("Dettagli Addebito da Aggiungere al Documento"))
        form_lay = QFormLayout(form_box)
        form_lay.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.doc_desc_edit = QLineEdit()
        self.doc_desc_edit.setPlaceholderText(self.tr("Es. Supplemento Garage / Decorazione Basic / Cenone..."))
        self.doc_desc_edit.textEdited.connect(self._on_doc_desc_edited)
        form_lay.addRow(self.tr("Descrizione su Documento *:"), self.doc_desc_edit)

        self.pms_desc_edit = QLineEdit()
        self.pms_desc_edit.setPlaceholderText(self.tr("Descrizione inviata al conto PMS TeamSystem"))
        self.pms_desc_edit.textEdited.connect(self._on_pms_desc_edited)
        form_lay.addRow(self.tr("Descrizione su PMS:"), self.pms_desc_edit)

        self.dept_combo = QComboBox()
        form_lay.addRow(self.tr("Reparto PMS (IVA):"), self.dept_combo)

        pricing_row = QHBoxLayout()
        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.0, 99999.0)
        self.price_spin.setDecimals(2)
        self.price_spin.setSuffix(" €")
        self.price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.price_spin.setMinimumWidth(100)
        pricing_row.addWidget(self.price_spin)

        pricing_row.addWidget(QLabel(self.tr("Cadenza:")))
        self.logic_combo = QComboBox()
        for logic_enum, logic_lbl in PRICING_LOGIC_LABELS:
            self.logic_combo.addItem(self.tr(logic_lbl), logic_enum.value)
        pricing_row.addWidget(self.logic_combo, 1)

        pricing_row.addWidget(QLabel(self.tr("Quantità:")))
        self.qty_spin = QSpinBox()
        self.qty_spin.setRange(1, 999)
        self.qty_spin.setValue(1)
        pricing_row.addWidget(self.qty_spin)
        form_lay.addRow(self.tr("Tariffa & Calcolo:"), pricing_row)

        self.send_to_pms_cb = QCheckBox(
            self.tr("Invia automaticamente sul conto TeamSystem PMS (Conti -> +Addebito -> Da POS)")
        )
        self.send_to_pms_cb.setChecked(True)
        self.send_to_pms_cb.toggled.connect(self._update_dept_combo_state)
        form_lay.addRow("", self.send_to_pms_cb)

        root.addWidget(form_box)

        btn_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = btn_box.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText(self.tr("Aggiungi al Documento"))
        btn_box.accepted.connect(self._on_accept)
        btn_box.rejected.connect(self.reject)
        root.addWidget(btn_box)

    def _on_doc_desc_edited(self, text: str) -> None:
        """Sincronizza la descrizione PMS se l'operatore non l'ha personalizzata manualmente (`_on_doc_desc_edited`).

        Args:
            text (str): Nuovo testo digitato per il documento.
        """
        if not self._pms_desc_dirty:
            self.pms_desc_edit.setText(text)

    def _on_pms_desc_edited(self, _text: str) -> None:
        """Segna la descrizione PMS come modificata manualmente (`_on_pms_desc_edited`).

        Args:
            _text (str): Nuovo testo digitato per il PMS.
        """
        self._pms_desc_dirty = bool(self.pms_desc_edit.text().strip())

    def _load_cached_catalog(self) -> None:
        """Carica il catalogo POS da `CatalogHttpCache` in modalità non bloccante (`_load_cached_catalog`)."""
        try:
            cat = CatalogHttpCache.get_pos_catalog(force_refresh=False, allow_browser_refresh=False)
            if isinstance(cat, PmsPosCatalog):
                self._populate_catalog(cat)
                return
        except Exception:
            pass
        self._populate_catalog(PmsPosCatalog())

    def _start_catalog_sync(self) -> None:
        """Avvia in background la sincronizzazione live del catalogo POS da TeamSystem (`_start_catalog_sync`)."""
        self.sync_btn.setEnabled(False)
        self.sync_status_lbl.setText(self.tr("⏳ Sincronizzazione live catalogo POS da TeamSystem PMS in corso..."))

        def _fetch() -> PmsPosCatalog:
            """Esegue la chiamata HTTP verso `/api/v1/pms/pos-catalog/sync` (`_fetch`).

            Returns:
                PmsPosCatalog: Catalogo aggiornato dal PMS.
            """
            return CatalogHttpCache.sync_pos_catalog(allow_browser_refresh=True)

        worker = create_background_task(
            _fetch,
            error_fallback=lambda _exc: PmsPosCatalog(),
            parent=self,
        )
        worker.result_ready.connect(self._on_sync_finished)
        worker.finished.connect(worker.deleteLater)
        self._sync_worker = worker
        worker.start()

    def _on_sync_finished(self, result: Any) -> None:
        """Aggiorna la UI al termine del sync live POS (`_on_sync_finished`).

        Args:
            result (Any): Istanza `PmsPosCatalog` restituita dal worker in background.
        """
        self._sync_worker = None
        self.sync_btn.setEnabled(True)
        if isinstance(result, PmsPosCatalog) and (result.departments or result.products):
            self._populate_catalog(result)
            if self.start_generic:
                self.dept_tabs.setCurrentIndex(self.dept_tabs.count() - 1)
        else:
            self.sync_status_lbl.setText(
                self.tr("⚠️ Sincronizzazione POS non completata (verificare la sessione TeamSystem in Impostazioni).")
            )

    def _populate_catalog(self, catalog: PmsPosCatalog) -> None:
        """Popola i tab reparti, le liste articoli POS e il menu reparti (`_populate_catalog`).

        Args:
            catalog (PmsPosCatalog): Catalogo reparti e articoli POS da visualizzare.
        """
        self.catalog = catalog
        cur_idx = self.dept_tabs.currentIndex()
        prev_was_generic = cur_idx >= 0 and self.dept_tabs.widget(cur_idx) is self._generic_tab

        self.dept_tabs.blockSignals(True)
        while self.dept_tabs.count():
            w = self.dept_tabs.widget(0)
            self.dept_tabs.removeTab(0)
            if w is not None and w is not self._generic_tab:
                w.deleteLater()
        self._dept_lists.clear()

        self.dept_combo.clear()
        self.dept_combo.addItem(self.tr("-- Nessun reparto PMS (solo documento) --"), None)

        prods_by_dept: dict[str, list[PmsPosProduct]] = {}
        for prod in catalog.products:
            if not prod.active:
                continue
            prods_by_dept.setdefault(prod.charge_category_id or "", []).append(prod)

        for dept in catalog.departments:
            self.dept_combo.addItem(dept.display_label, dept)
            tab_w = QWidget()
            tab_lay = QVBoxLayout(tab_w)
            tab_lay.setContentsMargins(6, 6, 6, 6)
            lst = QListWidget()
            dept_prods = prods_by_dept.get(dept.id, [])
            for prod in dept_prods:
                item = QListWidgetItem(f"{prod.description} — € {prod.unit_price_eur:.2f}")
                item.setData(Qt.ItemDataRole.UserRole, prod)
                lst.addItem(item)
            if not dept_prods:
                empty_it = QListWidgetItem(self.tr("(Nessun articolo predefinito in questo reparto)"))
                empty_it.setFlags(Qt.ItemFlag.NoItemFlags)
                lst.addItem(empty_it)
            lst.itemClicked.connect(self._on_product_clicked)
            lst.itemDoubleClicked.connect(self._on_product_double_clicked)
            tab_lay.addWidget(lst)
            tab_idx = self.dept_tabs.addTab(tab_w, dept.display_label)
            self._dept_lists.append((dept, lst, tab_idx))

        self.dept_tabs.addTab(self._generic_tab, self.tr("✏️ Addebito Generico"))
        if prev_was_generic or not catalog.departments:
            self.dept_tabs.setCurrentWidget(self._generic_tab)
        else:
            self.dept_tabs.setCurrentIndex(0)
        self.dept_tabs.blockSignals(False)

        if catalog.synced_at:
            self.sync_status_lbl.setText(
                self.tr("Ultimo sync: {ts} · {depts} reparti · {prods} articoli POS").format(
                    ts=catalog.synced_at.replace("T", " ")[:19],
                    depts=len(catalog.departments),
                    prods=len(catalog.products),
                )
            )
        elif catalog.departments or catalog.products:
            self.sync_status_lbl.setText(
                self.tr("{depts} reparti · {prods} articoli POS caricati").format(
                    depts=len(catalog.departments),
                    prods=len(catalog.products),
                )
            )
        else:
            self.sync_status_lbl.setText(
                self.tr("Catalogo POS locale vuoto: premi '↻ Aggiorna Catalogo POS da PMS' o usa 'Addebito Generico'.")
            )

        self._on_search_changed(self.search_edit.text())
        self._update_dept_combo_state()

    def _on_search_changed(self, text: str) -> None:
        """Filtra dal vivo gli articoli nelle schede reparto durante la digitazione (`_on_search_changed`).

        Args:
            text (str): Stringa di ricerca digitata dall'operatore.
        """
        q = (text or "").strip().lower()
        first_matching_tab: Optional[int] = None
        for dept, lst, tab_idx in self._dept_lists:
            visible_count = 0
            for i in range(lst.count()):
                it = lst.item(i)
                prod = it.data(Qt.ItemDataRole.UserRole)
                if not isinstance(prod, PmsPosProduct):
                    it.setHidden(bool(q))
                    continue
                match = (not q) or (q in prod.description.lower()) or (q in dept.name.lower())
                it.setHidden(not match)
                if match:
                    visible_count += 1
            if q:
                self.dept_tabs.setTabText(tab_idx, f"{dept.name} ({visible_count})")
                if visible_count > 0 and first_matching_tab is None:
                    first_matching_tab = tab_idx
            else:
                self.dept_tabs.setTabText(tab_idx, dept.display_label)

        if q and first_matching_tab is not None and self.dept_tabs.currentWidget() is not self._generic_tab:
            self.dept_tabs.setCurrentIndex(first_matching_tab)

    def _on_tab_changed(self, idx: int) -> None:
        """Aggiorna lo stato del form inferiore al cambio scheda reparto / generico (`_on_tab_changed`).

        Args:
            idx (int): Indice della scheda attiva.
        """
        if self.dept_tabs.widget(idx) is self._generic_tab:
            self._selected_product = None
        self._update_dept_combo_state()

    def _update_dept_combo_state(self) -> None:
        """Aggiorna abilitazione del selettore reparto in base al checkbox PMS (`_update_dept_combo_state`)."""
        self.dept_combo.setEnabled(bool(self.send_to_pms_cb.isChecked()))

    def _select_dept_in_combo(self, dept_id: str) -> None:
        """Seleziona nella combobox inferiore il reparto con `dept_id` indicato (`_select_dept_in_combo`).

        Args:
            dept_id (str): Identificativo TeamSystem del reparto.
        """
        for idx in range(self.dept_combo.count()):
            data = self.dept_combo.itemData(idx)
            if isinstance(data, PmsPosDepartment) and data.id == dept_id:
                self.dept_combo.setCurrentIndex(idx)
                return

    def _on_product_clicked(self, item: QListWidgetItem) -> None:
        """Precompila il pannello di conferma quando viene cliccato un articolo POS (`_on_product_clicked`).

        Args:
            item (QListWidgetItem): Elemento lista cliccato dall'operatore.
        """
        prod = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(prod, PmsPosProduct):
            return
        self._selected_product = prod
        self._pms_desc_dirty = False
        self.doc_desc_edit.setText(prod.description)
        self.pms_desc_edit.setText(prod.description)
        self.price_spin.setValue(float(prod.unit_price_eur or 0.0))
        self._select_dept_in_combo(prod.charge_category_id)
        self.send_to_pms_cb.setChecked(True)

    def _on_product_double_clicked(self, item: QListWidgetItem) -> None:
        """Seleziona l'articolo POS e conferma subito il dialogo al doppio clic (`_on_product_double_clicked`).

        Args:
            item (QListWidgetItem): Elemento lista cliccato due volte.
        """
        self._on_product_clicked(item)
        if isinstance(item.data(Qt.ItemDataRole.UserRole), PmsPosProduct):
            self._on_accept()

    def _on_accept(self) -> None:
        """Valida i dati inseriti e memorizza la specifica dell'addebito selezionato (`_on_accept`)."""
        name = self.doc_desc_edit.text().strip()
        if not name:
            QMessageBox.warning(
                self,
                self.tr("Descrizione Mancante"),
                self.tr("Inserisci o seleziona una descrizione per l'addebito prima di confermare."),
            )
            self.doc_desc_edit.setFocus()
            return

        send_pms = bool(self.send_to_pms_cb.isChecked())
        dept_data = self.dept_combo.currentData()
        prod = self._selected_product

        dept_id = ""
        dept_name = ""
        vat_id = ""
        vat_rate: Optional[float] = None
        if isinstance(dept_data, PmsPosDepartment):
            dept_id = dept_data.id
            dept_name = dept_data.name
            vat_id = dept_data.default_vat_id
            vat_rate = dept_data.default_vat_rate
        elif prod is not None:
            dept_id = prod.charge_category_id
            dept_name = prod.charge_category_name
            vat_id = prod.vat_id
            vat_rate = prod.vat_rate

        if send_pms and not dept_id and not dept_name:
            QMessageBox.warning(
                self,
                self.tr("Reparto PMS Obbligatorio"),
                self.tr(
                    "Seleziona un Reparto PMS (IVA) per poter inviare questo addebito sul conto TeamSystem,\n"
                    "oppure deseleziona 'Invia automaticamente sul conto TeamSystem PMS'."
                ),
            )
            self.dept_combo.setFocus()
            return

        pms_desc = self.pms_desc_edit.text().strip() or name
        self._result_spec = {
            "name": name,
            "description": "",
            "pms_description": pms_desc,
            "unit_price": float(self.price_spin.value()),
            "pricing_logic": str(self.logic_combo.currentData() or PricingLogic.PER_STAY.value),
            "quantity": max(1, int(self.qty_spin.value())),
            "send_to_pms": send_pms,
            "pms_product_id": prod.id if prod is not None else None,
            "pms_charge_category_id": dept_id or None,
            "pms_charge_category_name": dept_name,
            "pms_vat_id": vat_id or None,
            "pms_vat_rate": vat_rate,
            "target_room_index": None,
        }
        self.accept()

    def get_selected_charge_spec(self) -> Optional[dict[str, Any]]:
        """Restituisce il dizionario completo dell'addebito confermato dall'operatore (`get_selected_charge_spec`).

        Returns:
            Optional[dict[str, Any]]: Specifica addebito POS/generico o `None` se annullato.
        """
        return dict(self._result_spec) if self._result_spec is not None else None

    def reject(self) -> None:
        """Arresta l'eventuale worker di sincronizzazione alla chiusura annullata (`reject`)."""
        if self._sync_worker is not None:
            stop_background_task(self._sync_worker)
            self._sync_worker = None
        super().reject()
