"""Card integrata `GeneratorBillingCard` per Dati di Fatturazione e Intestatario nel Document Generator (`features/quotes/ui/generator/billing_section.py`).

Replica stile, campi, validazione inline immediata, ricerca anagrafica TeamSystem PMS e
divulgazione progressiva (PA / Split Payment / Ospite separato) di `PmsInsertDialog`,
permettendo la compilazione direttamente nel Document Generator e il riporto automatico
in `PmsInsertDialog` tramite `pms_metadata`.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import get_pms_service_client
from core.ui_ports import create_background_task, stop_background_task
from features.quotes.domain.pms import PmsBillingInfo
from features.quotes.ui.generator.theme import (
    GeneratorSectionCard,
    apply_field_validation_state,
    apply_status_pill_style,
    configure_responsive_combo,
    make_field_block,
)

_SDI_REGEX = re.compile(r"^[A-Za-z0-9]{6,7}$")
_EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class GeneratorBillingCard(GeneratorSectionCard):
    """Card gestionale PyQt6 per Dati di Fatturazione, Intestatario e Soggetti PMS (`GeneratorBillingCard`).

    Attributes:
        _run_async (bool): Se `True`, esegue la ricerca anagrafica PMS su thread worker in background.
        _on_change (Optional[Callable[[], None]]): Callback notificato a ogni modifica dei campi.
        _get_guest_context (Optional[Callable[[], dict[str, str]]]): Callback che fornisce nome, cognome, email e telefono dell'ospite.
        billing_status_pill (QLabel): Pillola di stato nell'intestazione (`Non impostati`, `Pronti per PMS`, `Controlla dati`).
        billing_target_combo (QComboBox): Selettore intestatario (`COMPANY`, `AGENCY`, `PERSON`).
        fiscal_advances_combo (QComboBox): Selettore documento fiscale acconti (`""`, `INVOICE`, `RECEIPT`, `NON_FISCAL`).
        billing_name_edit (QLineEdit): Ragione sociale o nominativo intestatario.
        billing_vat_edit (QLineEdit): Partita IVA.
        billing_cf_edit (QLineEdit): Codice Fiscale.
        billing_sdi_edit (QLineEdit): Codice Destinatario SDI (6–7 caratteri).
        billing_pec_edit (QLineEdit): PEC fatturazione elettronica.
        billing_email_edit (QLineEdit): Email fatturazione.
        billing_phone_edit (QLineEdit): Telefono fatturazione.
        billing_address_edit (QLineEdit): Indirizzo sede/residenza.
        billing_postal_edit (QLineEdit): CAP.
        billing_city_edit (QLineEdit): Comune o città.
        billing_province_edit (QLineEdit): Provincia (2 lettere).
        billing_country_edit (QLineEdit): Codice ISO-2 nazione (default `IT`).
    """

    _run_async: bool = True

    def __init__(
        self,
        *,
        on_change: Optional[Callable[[], None]] = None,
        get_guest_context: Optional[Callable[[], dict[str, str]]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la card Dati di Fatturazione e Intestatario (`__init__`).

        Args:
            on_change (Optional[Callable[[], None]]): Callback invocato al cambio di qualsiasi campo.
            get_guest_context (Optional[Callable[[], dict[str, str]]]): Fornitore dei dati ospite correnti per la funzione `Copia da Ospite`.
            parent (Optional[QWidget]): Widget genitore PyQt6 opzionale.
        """
        self._on_change = on_change
        self._get_guest_context = get_guest_context
        self._signals_connected: bool = False
        self._suppress_change: bool = False
        self._search_worker: Optional[Any] = None

        self._selected_company_id: str = ""
        self._selected_agency_id: str = ""
        self._selected_main_guest_id: str = ""

        self.billing_status_pill = QLabel()
        self.clear_billing_btn = QPushButton("Pulisci")
        self.clear_billing_btn.setObjectName("ghostAction")
        self.clear_billing_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_billing_btn.setToolTip("Svuota tutti i campi di fatturazione e i soggetti collegati")
        self.clear_billing_btn.clicked.connect(lambda _c=False: self.clear_fields(emit_change=True))

        super().__init__(
            "Dati di Fatturazione",
            accent_color="#1D4ED8",
            subtitle="Salvati nel documento e riportati automaticamente in Inserimento PMS.",
            badge_widget=self.billing_status_pill,
            header_actions=[self.clear_billing_btn],
            collapsible=True,
            collapsed=False,
            parent=parent,
        )
        self._build_fields()
        self._refresh_target_dependent_ui()
        self._refresh_status_and_validation()

    def _build_fields(self) -> None:
        """Costruisce la griglia ordinata di tutti i campi di fatturazione e divulgazione progressiva (`_build_fields`)."""
        body = self.body_layout

        # Riga 0: Intestatario + Documento Fiscale Acconti
        row0 = QGridLayout()
        row0.setContentsMargins(0, 0, 0, 0)
        row0.setHorizontalSpacing(10)
        row0.setVerticalSpacing(8)

        self.billing_target_combo = configure_responsive_combo(QComboBox())
        self.billing_target_combo.addItem("Azienda / Società", "COMPANY")
        self.billing_target_combo.addItem("Agenzia / Tour Operator", "AGENCY")
        self.billing_target_combo.addItem("Persona Fisica (Prenotante)", "PERSON")
        self.billing_target_combo.currentIndexChanged.connect(self._on_target_changed)

        self.fiscal_advances_combo = configure_responsive_combo(QComboBox())
        self.fiscal_advances_combo.addItem("Predefinito PMS", "")
        self.fiscal_advances_combo.addItem("Fattura (INVOICE)", "INVOICE")
        self.fiscal_advances_combo.addItem("Ricevuta / Scontrino (RECEIPT)", "RECEIPT")
        self.fiscal_advances_combo.addItem("Non Fiscale (NON_FISCAL)", "NON_FISCAL")

        row0.addWidget(make_field_block("Intestatario Fattura", self.billing_target_combo), 0, 0)
        row0.addWidget(make_field_block("Documento Fiscale Acconti", self.fiscal_advances_combo), 0, 1)
        row0.setColumnStretch(0, 1)
        row0.setColumnStretch(1, 1)
        body.addLayout(row0)

        # Riga 1: Ragione Sociale + Cerca PMS / Copia da Ospite + Badge PMS OK + IATA (se Agenzia)
        name_grid = QGridLayout()
        name_grid.setContentsMargins(0, 0, 0, 0)
        name_grid.setHorizontalSpacing(10)
        name_grid.setVerticalSpacing(8)

        self.billing_name_edit = QLineEdit()
        self.billing_name_edit.setPlaceholderText("Ragione sociale o nominativo intestatario")
        self.billing_name_edit.returnPressed.connect(self._search_pms_for_current_target)
        self.billing_name_edit.textEdited.connect(self._on_primary_name_edited)

        self.search_pms_party_btn = QPushButton("Cerca PMS")
        self.search_pms_party_btn.setObjectName("secondaryAction")
        self.search_pms_party_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_pms_party_btn.setToolTip(
            "Cerca l'anagrafica su TeamSystem PMS e compila automaticamente tutti i dati fiscali"
        )
        self.search_pms_party_btn.clicked.connect(lambda _c=False: self._search_pms_for_current_target())

        self.copy_guest_billing_btn = QPushButton("Copia Ospite")
        self.copy_guest_billing_btn.setObjectName("ghostAction")
        self.copy_guest_billing_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_guest_billing_btn.setToolTip("Copia nome, cognome, email e telefono dalla scheda Dati Ospite")
        self.copy_guest_billing_btn.clicked.connect(self._copy_from_guest_info)

        self.linked_pms_badge_lbl = QLabel("PMS OK")
        apply_status_pill_style(self.linked_pms_badge_lbl, "success", compact=True)
        self.linked_pms_badge_lbl.setVisible(False)

        self.agency_iata_edit = QLineEdit()
        self.agency_iata_edit.setPlaceholderText("Es. 38201234")
        self._iata_block = make_field_block("Codice IATA", self.agency_iata_edit)
        self._iata_block.setVisible(False)

        name_grid.addWidget(
            make_field_block(
                "Ragione Sociale / Intestatario",
                self.billing_name_edit,
                trailing_widgets=[
                    self.search_pms_party_btn,
                    self.copy_guest_billing_btn,
                    self.linked_pms_badge_lbl,
                ],
            ),
            0,
            0,
            1,
            3,
        )
        name_grid.addWidget(self._iata_block, 0, 3, 1, 1)
        name_grid.setColumnStretch(0, 3)
        name_grid.setColumnStretch(1, 2)
        name_grid.setColumnStretch(2, 2)
        name_grid.setColumnStretch(3, 2)
        body.addLayout(name_grid)

        # Griglia fiscale compatta a 2 colonne (ottimale per 460–560px)
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)

        self.billing_vat_edit = QLineEdit()
        self.billing_vat_edit.setPlaceholderText("Es. IT01234567890")
        self.billing_cf_edit = QLineEdit()
        self.billing_cf_edit.setPlaceholderText("11 cifre o 16 caratteri")

        grid.addWidget(make_field_block("Partita IVA", self.billing_vat_edit), 0, 0, 1, 6)
        grid.addWidget(make_field_block("Codice Fiscale", self.billing_cf_edit), 0, 6, 1, 6)

        self.billing_sdi_edit = QLineEdit()
        self.billing_sdi_edit.setPlaceholderText("6-7 car. (es. M5UXCR1)")
        self.billing_sdi_edit.setMaxLength(7)
        self.billing_pec_edit = QLineEdit()
        self.billing_pec_edit.setPlaceholderText("azienda@pec.it")

        grid.addWidget(make_field_block("Codice SDI", self.billing_sdi_edit), 1, 0, 1, 5)
        grid.addWidget(make_field_block("PEC Fatturazione", self.billing_pec_edit), 1, 5, 1, 7)

        self.billing_email_edit = QLineEdit()
        self.billing_email_edit.setPlaceholderText("fatture@azienda.it")
        self.billing_phone_edit = QLineEdit()
        self.billing_phone_edit.setPlaceholderText("+39 ...")

        grid.addWidget(make_field_block("Email Fatturazione", self.billing_email_edit), 2, 0, 1, 7)
        grid.addWidget(make_field_block("Telefono", self.billing_phone_edit), 2, 7, 1, 5)

        self.billing_address_edit = QLineEdit()
        self.billing_address_edit.setPlaceholderText("Via / Piazza e numero civico")
        grid.addWidget(make_field_block("Indirizzo", self.billing_address_edit), 3, 0, 1, 12)

        self.billing_postal_edit = QLineEdit()
        self.billing_postal_edit.setPlaceholderText("20121")
        self.billing_city_edit = QLineEdit()
        self.billing_city_edit.setPlaceholderText("Comune / Città")
        self.billing_province_edit = QLineEdit()
        self.billing_province_edit.setPlaceholderText("MI")
        self.billing_province_edit.setMaxLength(2)
        self.billing_country_edit = QLineEdit("IT")
        self.billing_country_edit.setPlaceholderText("IT")
        self.billing_country_edit.setMaxLength(2)

        grid.addWidget(make_field_block("CAP", self.billing_postal_edit), 4, 0, 1, 3)
        grid.addWidget(make_field_block("Comune / Città", self.billing_city_edit), 4, 3, 1, 5)
        grid.addWidget(make_field_block("Prov.", self.billing_province_edit), 4, 8, 1, 2)
        grid.addWidget(make_field_block("Stato", self.billing_country_edit), 4, 10, 1, 2)

        for col_i in range(12):
            grid.setColumnStretch(col_i, 1)
        body.addLayout(grid)

        # Feedback inline immediato (validazione e stato ricerca PMS)
        self.billing_validation_lbl = QLabel()
        self.billing_validation_lbl.setWordWrap(True)
        self.billing_validation_lbl.setStyleSheet("color: #991B1B; font-size: 11.5px; font-weight: 600;")
        self.billing_validation_lbl.setVisible(False)
        body.addWidget(self.billing_validation_lbl)

        self.party_search_status_lbl = QLabel()
        self.party_search_status_lbl.setWordWrap(True)
        self.party_search_status_lbl.setVisible(False)
        body.addWidget(self.party_search_status_lbl)

        # Divulgazione progressiva 1: Regime speciale & PA (Split Payment, Ditta ind., CIG/CUP)
        self.fiscal_extras_toggle_btn = QPushButton()
        self.fiscal_extras_toggle_btn.setObjectName("disclosureToggle")
        self.fiscal_extras_toggle_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.fiscal_extras_toggle_btn.setCheckable(True)
        self.fiscal_extras_toggle_btn.setChecked(False)
        self.fiscal_extras_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fiscal_extras_toggle_btn.toggled.connect(self._on_toggle_fiscal_extras)
        body.addWidget(self.fiscal_extras_toggle_btn)

        self.fiscal_extras_container = QFrame()
        self.fiscal_extras_container.setObjectName("pmsSubCard")
        fe_vbox = QVBoxLayout(self.fiscal_extras_container)
        fe_vbox.setContentsMargins(10, 9, 10, 9)
        fe_vbox.setSpacing(7)

        self.billing_split_payment_cb = QCheckBox("Split Payment (Pubblica Amministrazione)")
        self.billing_physical_person_cb = QCheckBox("Ditta individuale / Persona fisica con P.IVA")
        fe_vbox.addWidget(self.billing_split_payment_cb)
        fe_vbox.addWidget(self.billing_physical_person_cb)

        self.pa_fields_cb = QCheckBox("Includi Codici PA (CIG, CUP, N. Ordine, ID Documento)")
        self.pa_fields_cb.setStyleSheet("font-weight: 600; color: #334155;")
        self.pa_fields_cb.toggled.connect(self._on_pa_toggled)
        fe_vbox.addWidget(self.pa_fields_cb)

        self.pa_fields_container = QWidget()
        self.pa_fields_container.setObjectName("genTransparentBox")
        pa_grid = QGridLayout(self.pa_fields_container)
        pa_grid.setContentsMargins(0, 2, 0, 0)
        pa_grid.setHorizontalSpacing(8)
        pa_grid.setVerticalSpacing(6)

        self.pa_cig_edit = QLineEdit()
        self.pa_cig_edit.setPlaceholderText("CIG")
        self.pa_cup_edit = QLineEdit()
        self.pa_cup_edit.setPlaceholderText("CUP")
        self.pa_order_edit = QLineEdit()
        self.pa_order_edit.setPlaceholderText("N. Ordine")
        self.pa_id_doc_edit = QLineEdit()
        self.pa_id_doc_edit.setPlaceholderText("ID Documento")

        pa_grid.addWidget(make_field_block("CIG", self.pa_cig_edit), 0, 0)
        pa_grid.addWidget(make_field_block("CUP", self.pa_cup_edit), 0, 1)
        pa_grid.addWidget(make_field_block("N. Ordine PA", self.pa_order_edit), 1, 0)
        pa_grid.addWidget(make_field_block("ID Documento PA", self.pa_id_doc_edit), 1, 1)
        pa_grid.setColumnStretch(0, 1)
        pa_grid.setColumnStretch(1, 1)
        self.pa_fields_container.setVisible(False)
        fe_vbox.addWidget(self.pa_fields_container)

        self.fiscal_extras_container.setVisible(False)
        body.addWidget(self.fiscal_extras_container)

        # Divulgazione progressiva 2: Ospite separato e soggetti PMS secondari
        self.extra_parties_toggle_btn = QPushButton()
        self.extra_parties_toggle_btn.setObjectName("disclosureToggle")
        self.extra_parties_toggle_btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.extra_parties_toggle_btn.setCheckable(True)
        self.extra_parties_toggle_btn.setChecked(False)
        self.extra_parties_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.extra_parties_toggle_btn.toggled.connect(self._on_toggle_extra_parties)
        body.addWidget(self.extra_parties_toggle_btn)

        self.extra_parties_container = QFrame()
        self.extra_parties_container.setObjectName("pmsSubCard")
        ep_vbox = QVBoxLayout(self.extra_parties_container)
        ep_vbox.setContentsMargins(10, 9, 10, 9)
        ep_vbox.setSpacing(8)

        self.booker_differs_cb = QCheckBox("Ospite principale diverso dal Prenotante")
        self.booker_differs_cb.setStyleSheet("font-weight: 600; color: #0F2942;")
        self.booker_differs_cb.toggled.connect(self._on_booker_differs_toggled)
        ep_vbox.addWidget(self.booker_differs_cb)

        self.main_guest_container = QWidget()
        self.main_guest_container.setObjectName("genTransparentBox")
        mg_grid = QGridLayout(self.main_guest_container)
        mg_grid.setContentsMargins(0, 2, 0, 2)
        mg_grid.setHorizontalSpacing(8)
        mg_grid.setVerticalSpacing(6)

        self.main_guest_first_name_edit = QLineEdit()
        self.main_guest_first_name_edit.setPlaceholderText("Es. Luca")
        self.main_guest_last_name_edit = QLineEdit()
        self.main_guest_last_name_edit.setPlaceholderText("Es. Bianchi")
        self.main_guest_email_edit = QLineEdit()
        self.main_guest_email_edit.setPlaceholderText("opzionale")
        self.main_guest_phone_edit = QLineEdit()
        self.main_guest_phone_edit.setPlaceholderText("opzionale")
        self.main_guest_first_name_edit.textEdited.connect(self._clear_main_guest_id)
        self.main_guest_last_name_edit.textEdited.connect(self._clear_main_guest_id)

        self.search_main_guest_btn = QPushButton("Cerca PMS")
        self.search_main_guest_btn.setObjectName("secondaryAction")
        self.search_main_guest_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_main_guest_btn.clicked.connect(lambda _c=False: self.search_pms_customer_for_role("PERSON"))

        self.main_guest_id_badge_lbl = QLabel("PMS OK")
        apply_status_pill_style(self.main_guest_id_badge_lbl, "success", compact=True)
        self.main_guest_id_badge_lbl.setVisible(False)

        mg_grid.addWidget(make_field_block("Nome Ospite *", self.main_guest_first_name_edit), 0, 0)
        mg_grid.addWidget(
            make_field_block(
                "Cognome Ospite *",
                self.main_guest_last_name_edit,
                trailing_widgets=[self.search_main_guest_btn, self.main_guest_id_badge_lbl],
            ),
            0,
            1,
        )
        mg_grid.addWidget(make_field_block("Email Ospite", self.main_guest_email_edit), 1, 0)
        mg_grid.addWidget(make_field_block("Telefono Ospite", self.main_guest_phone_edit), 1, 1)
        mg_grid.setColumnStretch(0, 1)
        mg_grid.setColumnStretch(1, 1)
        self.main_guest_container.setVisible(False)
        ep_vbox.addWidget(self.main_guest_container)

        # Eventuale soggetto secondario (es. Agenzia intermediaria quando si fattura all'Azienda)
        sec_grid = QGridLayout()
        sec_grid.setContentsMargins(0, 2, 0, 0)
        sec_grid.setHorizontalSpacing(8)
        sec_grid.setVerticalSpacing(6)

        self.secondary_agency_name_edit = QLineEdit()
        self.secondary_agency_name_edit.setPlaceholderText("Agenzia / TO intermediaria (opzionale)")
        self.secondary_agency_name_edit.textEdited.connect(self._on_secondary_agency_edited)
        self.search_secondary_agency_btn = QPushButton("Cerca PMS")
        self.search_secondary_agency_btn.setObjectName("secondaryAction")
        self.search_secondary_agency_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_secondary_agency_btn.clicked.connect(lambda _c=False: self.search_pms_customer_for_role("AGENCY"))

        self._secondary_agency_block = make_field_block(
            "Agenzia / Tour Operator collegata",
            self.secondary_agency_name_edit,
            trailing_widgets=[self.search_secondary_agency_btn],
        )

        self.secondary_company_name_edit = QLineEdit()
        self.secondary_company_name_edit.setPlaceholderText("Azienda collegata (opzionale)")
        self.secondary_company_name_edit.textEdited.connect(self._on_secondary_company_edited)
        self.search_secondary_company_btn = QPushButton("Cerca PMS")
        self.search_secondary_company_btn.setObjectName("secondaryAction")
        self.search_secondary_company_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_secondary_company_btn.clicked.connect(lambda _c=False: self.search_pms_customer_for_role("COMPANY"))

        self._secondary_company_block = make_field_block(
            "Azienda / Società collegata",
            self.secondary_company_name_edit,
            trailing_widgets=[self.search_secondary_company_btn],
        )

        sec_grid.addWidget(self._secondary_agency_block, 0, 0)
        sec_grid.addWidget(self._secondary_company_block, 1, 0)
        ep_vbox.addLayout(sec_grid)

        self.extra_parties_container.setVisible(False)
        body.addWidget(self.extra_parties_container)

        # Collegamenti interni permanenti per validazione e pillole stato
        for ed in self._all_line_edits():
            ed.textChanged.connect(self._handle_internal_field_changed)
        for cb in (
            self.billing_split_payment_cb,
            self.billing_physical_person_cb,
            self.pa_fields_cb,
            self.booker_differs_cb,
        ):
            cb.toggled.connect(self._handle_internal_field_changed)
        self.fiscal_advances_combo.currentIndexChanged.connect(self._handle_internal_field_changed)

        self._update_disclosure_labels()

    def _all_line_edits(self) -> tuple[QLineEdit, ...]:
        """Restituisce tutti i campi `QLineEdit` della card per collegamento/validazione uniforme (`_all_line_edits`).

        Returns:
            tuple[QLineEdit, ...]: Tupla di tutti i campi testuali della scheda fatturazione.
        """
        return (
            self.billing_name_edit,
            self.billing_vat_edit,
            self.billing_cf_edit,
            self.billing_sdi_edit,
            self.billing_pec_edit,
            self.billing_email_edit,
            self.billing_phone_edit,
            self.billing_address_edit,
            self.billing_postal_edit,
            self.billing_city_edit,
            self.billing_province_edit,
            self.billing_country_edit,
            self.agency_iata_edit,
            self.pa_cig_edit,
            self.pa_cup_edit,
            self.pa_order_edit,
            self.pa_id_doc_edit,
            self.main_guest_first_name_edit,
            self.main_guest_last_name_edit,
            self.main_guest_email_edit,
            self.main_guest_phone_edit,
            self.secondary_agency_name_edit,
            self.secondary_company_name_edit,
        )

    def connect_signals(self, on_change: Optional[Callable[[], None]] = None) -> None:
        """Abilita l'inoltro delle modifiche della card al callback del generatore (`connect_signals`).

        Args:
            on_change (Optional[Callable[[], None]]): Callback da invocare a ogni variazione.
        """
        if on_change is not None:
            self._on_change = on_change
        self._signals_connected = True

    def disconnect_signals(self) -> None:
        """Sospende l'inoltro delle modifiche verso il generatore durante caricamenti o reset (`disconnect_signals`)."""
        self._signals_connected = False

    def _notify_change(self) -> None:
        """Notifica il callback registrato quando i segnali esterni sono attivi (`_notify_change`)."""
        if self._signals_connected and not self._suppress_change and self._on_change is not None:
            self._on_change()

    def _handle_internal_field_changed(self, *_args) -> None:
        """Aggiorna stato, validazione inline e notifica esterna alla modifica di un campo (`_handle_internal_field_changed`).

        Args:
            *_args: Argomenti opzionali dei segnali Qt.
        """
        self._refresh_status_and_validation()
        self._update_disclosure_labels()
        self._notify_change()

    def _on_target_changed(self, _idx: int) -> None:
        """Adegua visibilità di `Codice IATA`, `Copia Ospite` e campi secondari al cambio intestatario (`_on_target_changed`).

        Args:
            _idx (int): Indice selezionato nella combobox intestatario.
        """
        self._refresh_target_dependent_ui()
        self._refresh_status_and_validation()
        self._notify_change()

    def _on_primary_name_edited(self, _txt: str) -> None:
        """Invalida l'eventuale ID PMS collegato quando l'operatore riscrive manualmente l'intestatario (`_on_primary_name_edited`).

        Args:
            _txt (str): Nuovo testo digitato dall'operatore.
        """
        target = str(self.billing_target_combo.currentData() or "COMPANY").upper()
        if target == "COMPANY":
            self._selected_company_id = ""
        elif target == "AGENCY":
            self._selected_agency_id = ""
        self._refresh_target_dependent_ui()

    def _on_secondary_agency_edited(self, _txt: str) -> None:
        """Invalida l'ID PMS Agenzia se modificata manualmente nel pannello secondario (`_on_secondary_agency_edited`).

        Args:
            _txt (str): Nuovo testo digitato.
        """
        self._selected_agency_id = ""

    def _on_secondary_company_edited(self, _txt: str) -> None:
        """Invalida l'ID PMS Azienda se modificata manualmente nel pannello secondario (`_on_secondary_company_edited`).

        Args:
            _txt (str): Nuovo testo digitato.
        """
        self._selected_company_id = ""

    def _clear_main_guest_id(self, _txt: str) -> None:
        """Invalida l'ID PMS Ospite principale se modificato manualmente (`_clear_main_guest_id`).

        Args:
            _txt (str): Nuovo testo digitato.
        """
        self._selected_main_guest_id = ""
        self.main_guest_id_badge_lbl.setVisible(False)

    def _refresh_target_dependent_ui(self) -> None:
        """Aggiorna pulsanti contestuali e badge PMS in base all'intestatario selezionato (`_refresh_target_dependent_ui`)."""
        target = str(self.billing_target_combo.currentData() or "COMPANY").upper()
        self._iata_block.setVisible(target == "AGENCY")
        self.copy_guest_billing_btn.setVisible(target == "PERSON")
        self._secondary_agency_block.setVisible(target != "AGENCY")
        self._secondary_company_block.setVisible(target != "COMPANY")

        if target == "COMPANY":
            self.billing_name_edit.setPlaceholderText("Ragione sociale Azienda (es. Acme S.r.l.)")
            linked = bool(self._selected_company_id)
            self.linked_pms_badge_lbl.setToolTip(f"ID Azienda TeamSystem: {self._selected_company_id}")
        elif target == "AGENCY":
            self.billing_name_edit.setPlaceholderText("Nome Agenzia o Tour Operator")
            linked = bool(self._selected_agency_id)
            self.linked_pms_badge_lbl.setToolTip(f"ID Agenzia TeamSystem: {self._selected_agency_id}")
        else:
            self.billing_name_edit.setPlaceholderText("Nome e Cognome intestatario persona fisica")
            linked = False
        self.linked_pms_badge_lbl.setVisible(linked)
        self.main_guest_id_badge_lbl.setVisible(bool(self._selected_main_guest_id))

    def _on_toggle_fiscal_extras(self, checked: bool) -> None:
        """Espande o comprime il riquadro PA e regime speciale (`_on_toggle_fiscal_extras`).

        Args:
            checked (bool): Stato espanso del riquadro.
        """
        self.fiscal_extras_container.setVisible(bool(checked))
        self._update_disclosure_labels()

    def _on_pa_toggled(self, checked: bool) -> None:
        """Mostra o nasconde la griglia codici PA CIG/CUP/Ordine/ID Doc (`_on_pa_toggled`).

        Args:
            checked (bool): Stato della spunta PA.
        """
        self.pa_fields_container.setVisible(bool(checked))
        if checked and not self.fiscal_extras_toggle_btn.isChecked():
            self.fiscal_extras_toggle_btn.setChecked(True)
        self._update_disclosure_labels()

    def _on_toggle_extra_parties(self, checked: bool) -> None:
        """Espande o comprime il riquadro Ospite separato e soggetti PMS secondari (`_on_toggle_extra_parties`).

        Args:
            checked (bool): Stato espanso del riquadro.
        """
        self.extra_parties_container.setVisible(bool(checked))
        self._update_disclosure_labels()

    def _on_booker_differs_toggled(self, checked: bool) -> None:
        """Mostra o nasconde i campi Ospite principale separato dal Prenotante (`_on_booker_differs_toggled`).

        Args:
            checked (bool): Stato della spunta.
        """
        self.main_guest_container.setVisible(bool(checked))
        if checked and not self.extra_parties_toggle_btn.isChecked():
            self.extra_parties_toggle_btn.setChecked(True)
        self._refresh_status_and_validation()
        self._update_disclosure_labels()

    def _update_disclosure_labels(self) -> None:
        """Aggiorna i titoli dei pulsanti di divulgazione progressiva con riepilogo compatto (`_update_disclosure_labels`)."""
        arrow_f = "▾" if self.fiscal_extras_container.isVisible() else "▸"
        f_tags: list[str] = []
        if self.billing_split_payment_cb.isChecked():
            f_tags.append("Split Payment")
        if self.billing_physical_person_cb.isChecked():
            f_tags.append("Ditta ind.")
        if self.pa_fields_cb.isChecked():
            pa_cnt = sum(
                1
                for ed in (self.pa_cig_edit, self.pa_cup_edit, self.pa_order_edit, self.pa_id_doc_edit)
                if ed.text().strip()
            )
            f_tags.append(f"PA ({pa_cnt})" if pa_cnt else "PA")
        f_suffix = f" · {', '.join(f_tags)}" if f_tags else ""
        self.fiscal_extras_toggle_btn.setText(
            f"{arrow_f} Opzioni PA e Regime Speciale (Split Payment, CIG){f_suffix}"
        )

        arrow_p = "▾" if self.extra_parties_container.isVisible() else "▸"
        p_tags: list[str] = []
        if self.booker_differs_cb.isChecked():
            mg_name = f"{self.main_guest_first_name_edit.text().strip()} {self.main_guest_last_name_edit.text().strip()}".strip()
            p_tags.append(f"Ospite: {mg_name}" if mg_name else "Ospite separato")
        if self._secondary_agency_block.isVisible() and self.secondary_agency_name_edit.text().strip():
            p_tags.append(f"Agenzia: {self.secondary_agency_name_edit.text().strip()}")
        if self._secondary_company_block.isVisible() and self.secondary_company_name_edit.text().strip():
            p_tags.append(f"Azienda: {self.secondary_company_name_edit.text().strip()}")
        p_suffix = f" · {', '.join(p_tags)}" if p_tags else ""
        self.extra_parties_toggle_btn.setText(
            f"{arrow_p} Ospite diverso e Soggetti PMS aggiuntivi{p_suffix}"
        )

    def _copy_from_guest_info(self) -> None:
        """Copia nominativo, email e telefono dalla scheda Dati Ospite nella fatturazione (`_copy_from_guest_info`)."""
        if self._get_guest_context is None:
            return
        ctx = self._get_guest_context() or {}
        full_name = f"{ctx.get('first_name', '').strip()} {ctx.get('last_name', '').strip()}".strip()
        if full_name:
            self.billing_name_edit.setText(full_name)
        if ctx.get("email", "").strip() and not self.billing_email_edit.text().strip():
            self.billing_email_edit.setText(ctx["email"].strip())
        if ctx.get("phone", "").strip() and not self.billing_phone_edit.text().strip():
            self.billing_phone_edit.setText(ctx["phone"].strip())

    def has_billing_data(self) -> bool:
        """Indica se è stato compilato almeno un dato fiscale o intestatario di fatturazione (`has_billing_data`).

        Returns:
            bool: `True` se la scheda contiene dati di fatturazione da salvare.
        """
        country = self.billing_country_edit.text().strip().upper()
        return bool(
            any(
                ed.text().strip()
                for ed in (
                    self.billing_name_edit,
                    self.billing_vat_edit,
                    self.billing_cf_edit,
                    self.billing_sdi_edit,
                    self.billing_pec_edit,
                    self.billing_email_edit,
                    self.billing_phone_edit,
                    self.billing_address_edit,
                    self.billing_postal_edit,
                    self.billing_city_edit,
                    self.billing_province_edit,
                )
            )
            or self.billing_split_payment_cb.isChecked()
            or self.billing_physical_person_cb.isChecked()
            or (country and country != "IT")
        )

    def has_any_data(self) -> bool:
        """Indica se la card contiene almeno un dato fiscale, soggetto PMS, acconto o codice PA (`has_any_data`).

        Returns:
            bool: `True` se esistono metadati da persistere nel documento.
        """
        return bool(
            self.has_billing_data()
            or bool(self._selected_company_id)
            or bool(self._selected_agency_id)
            or bool(self._selected_main_guest_id)
            or bool(self.agency_iata_edit.text().strip())
            or bool(self.secondary_agency_name_edit.text().strip())
            or bool(self.secondary_company_name_edit.text().strip())
            or bool(str(self.fiscal_advances_combo.currentData() or "").strip())
            or self.booker_differs_cb.isChecked()
            or (
                self.pa_fields_cb.isChecked()
                and any(
                    ed.text().strip()
                    for ed in (self.pa_cig_edit, self.pa_cup_edit, self.pa_order_edit, self.pa_id_doc_edit)
                )
            )
        )

    def validate_inline(self) -> list[str]:
        """Esegue la validazione inline live dei campi fiscali e dell'ospite separato (`validate_inline`).

        Returns:
            list[str]: Elenco dei messaggi di errore rilevati (vuoto se tutto valido).
        """
        errors: list[str] = []

        sdi = self.billing_sdi_edit.text().strip()
        if sdi:
            if not _SDI_REGEX.match(sdi):
                apply_field_validation_state(self.billing_sdi_edit, "error")
                errors.append("Codice SDI non valido: inserire 6 caratteri (PA) o 7 caratteri alfanumerici.")
            else:
                apply_field_validation_state(self.billing_sdi_edit, "valid")
        else:
            apply_field_validation_state(self.billing_sdi_edit, "normal")

        for ed, lbl_name in (
            (self.billing_pec_edit, "PEC Fatturazione"),
            (self.billing_email_edit, "Email Fatturazione"),
        ):
            val = ed.text().strip()
            if val and not _EMAIL_REGEX.match(val):
                apply_field_validation_state(ed, "warning")
                errors.append(f"{lbl_name}: controlla il formato dell'indirizzo email.")
            else:
                apply_field_validation_state(ed, "normal")

        if self.booker_differs_cb.isChecked():
            mg_fn = self.main_guest_first_name_edit.text().strip()
            mg_ln = self.main_guest_last_name_edit.text().strip()
            apply_field_validation_state(self.main_guest_first_name_edit, "normal" if mg_fn else "error")
            apply_field_validation_state(self.main_guest_last_name_edit, "normal" if mg_ln else "error")
            if not mg_fn or not mg_ln:
                errors.append("Ospite diverso dal Prenotante: compila sia Nome sia Cognome dell'ospite.")
        else:
            apply_field_validation_state(self.main_guest_first_name_edit, "normal")
            apply_field_validation_state(self.main_guest_last_name_edit, "normal")

        return errors

    def _refresh_status_and_validation(self) -> None:
        """Aggiorna la pillola stato in testata e il messaggio di validazione inline (`_refresh_status_and_validation`)."""
        errors = self.validate_inline()
        has_data = self.has_any_data()
        self.clear_billing_btn.setEnabled(has_data)

        if errors:
            self.billing_status_pill.setText("Verifica dati")
            apply_status_pill_style(self.billing_status_pill, "danger", compact=True)
            self.billing_validation_lbl.setText(" · ".join(errors))
            self.billing_validation_lbl.setVisible(True)
        elif has_data:
            self.billing_status_pill.setText("Pronti per PMS")
            apply_status_pill_style(self.billing_status_pill, "success", compact=True)
            self.billing_validation_lbl.clear()
            self.billing_validation_lbl.setVisible(False)
        else:
            self.billing_status_pill.setText("Opzionali")
            apply_status_pill_style(self.billing_status_pill, "neutral", compact=True)
            self.billing_validation_lbl.clear()
            self.billing_validation_lbl.setVisible(False)

    def build_billing_info(self) -> Optional[PmsBillingInfo]:
        """Costruisce l'oggetto `PmsBillingInfo` dai campi correnti se compilati (`build_billing_info`).

        Returns:
            Optional[PmsBillingInfo]: Oggetto fatturazione pronto per PMS, oppure `None` se vuoto.
        """
        if not self.has_billing_data():
            return None
        target = str(self.billing_target_combo.currentData() or "COMPANY").strip().upper()
        adv_type = str(self.fiscal_advances_combo.currentData() or "").strip().upper() or None
        return PmsBillingInfo(
            target=target,
            name=self.billing_name_edit.text().strip(),
            vat_number=self.billing_vat_edit.text().strip().upper(),
            fiscal_code=self.billing_cf_edit.text().strip().upper(),
            sdi_code=self.billing_sdi_edit.text().strip().upper(),
            pec_email=self.billing_pec_edit.text().strip(),
            email=self.billing_email_edit.text().strip(),
            phone=self.billing_phone_edit.text().strip(),
            address=self.billing_address_edit.text().strip(),
            postal_code=self.billing_postal_edit.text().strip(),
            city=self.billing_city_edit.text().strip(),
            province=self.billing_province_edit.text().strip().upper(),
            country_iso=(self.billing_country_edit.text().strip().upper() or "IT"),
            split_payment=bool(self.billing_split_payment_cb.isChecked()),
            physical_person=bool(self.billing_physical_person_cb.isChecked()),
            default_fiscal_type=adv_type,
            iata_code=self.agency_iata_edit.text().strip() if target == "AGENCY" else "",
        )

    def export_pms_metadata(self, base_meta: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Serializza i dati della scheda nel formato `pms_metadata` compatibile con `PmsInsertDialog` (`export_pms_metadata`).

        Preserva eventuali chiavi extra già salvate sul documento (es. `tags_ids`) senza mai
        inserire `voucher` o `market_segment_id`.

        Args:
            base_meta (Optional[dict[str, Any]]): Eventuali metadati PMS preesistenti caricati dal documento.

        Returns:
            dict[str, Any]: Dizionario compatto `pms_metadata` pronto per il salvataggio sul Server.
        """
        managed_keys = {
            "company_id",
            "company_name",
            "agency_id",
            "agency_name",
            "agency_iata_code",
            "booker_differs_from_guest",
            "main_guest_id",
            "main_guest_first_name",
            "main_guest_last_name",
            "main_guest_email",
            "main_guest_phone",
            "billing_info",
            "fiscal_type_for_advances",
            "pa_cig",
            "pa_cup",
            "pa_order",
            "pa_id_documento",
        }
        out: dict[str, Any] = {}
        if isinstance(base_meta, dict):
            for k, v in base_meta.items():
                if k not in managed_keys and k not in ("voucher", "market_segment_id") and v:
                    out[k] = v

        target = str(self.billing_target_combo.currentData() or "COMPANY").strip().upper()
        primary_name = self.billing_name_edit.text().strip()

        company_name = primary_name if target == "COMPANY" else self.secondary_company_name_edit.text().strip()
        agency_name = primary_name if target == "AGENCY" else self.secondary_agency_name_edit.text().strip()
        iata_code = self.agency_iata_edit.text().strip()

        if self._selected_company_id:
            out["company_id"] = self._selected_company_id
        if company_name:
            out["company_name"] = company_name
        if self._selected_agency_id:
            out["agency_id"] = self._selected_agency_id
        if agency_name:
            out["agency_name"] = agency_name
        if iata_code and (agency_name or self._selected_agency_id):
            out["agency_iata_code"] = iata_code

        adv_type = str(self.fiscal_advances_combo.currentData() or "").strip().upper()
        if adv_type:
            out["fiscal_type_for_advances"] = adv_type

        billing_obj = self.build_billing_info()
        if billing_obj is not None:
            out["billing_info"] = billing_obj.to_dict()

        if self.pa_fields_cb.isChecked():
            for key, ed in (
                ("pa_cig", self.pa_cig_edit),
                ("pa_cup", self.pa_cup_edit),
                ("pa_order", self.pa_order_edit),
                ("pa_id_documento", self.pa_id_doc_edit),
            ):
                val = ed.text().strip()
                if val:
                    out[key] = val

        if self.booker_differs_cb.isChecked():
            mg_fn = self.main_guest_first_name_edit.text().strip()
            mg_ln = self.main_guest_last_name_edit.text().strip()
            mg_em = self.main_guest_email_edit.text().strip()
            mg_ph = self.main_guest_phone_edit.text().strip()
            if self._selected_main_guest_id or mg_fn or mg_ln:
                out["booker_differs_from_guest"] = True
                if self._selected_main_guest_id:
                    out["main_guest_id"] = self._selected_main_guest_id
                if mg_fn:
                    out["main_guest_first_name"] = mg_fn
                if mg_ln:
                    out["main_guest_last_name"] = mg_ln
                if mg_em:
                    out["main_guest_email"] = mg_em
                if mg_ph:
                    out["main_guest_phone"] = mg_ph

        return out

    def load_pms_metadata(self, meta: Optional[dict[str, Any]]) -> None:
        """Ripristina tutti i campi della scheda a partire dal dizionario `pms_metadata` salvato (`load_pms_metadata`).

        Args:
            meta (Optional[dict[str, Any]]): Dizionario `pms_metadata` proveniente dal Server o `None`.
        """
        self._suppress_change = True
        try:
            self.clear_fields(emit_change=False)
            if not isinstance(meta, dict) or not meta:
                return

            billing_raw = meta.get("billing_info")
            billing_obj: Optional[PmsBillingInfo] = None
            if isinstance(billing_raw, dict) and billing_raw:
                try:
                    billing_obj = PmsBillingInfo.from_dict(billing_raw)
                except Exception:
                    billing_obj = None

            comp_id = str(meta.get("company_id") or "").strip()
            comp_name = str(meta.get("company_name") or "").strip()
            ag_id = str(meta.get("agency_id") or "").strip()
            ag_name = str(meta.get("agency_name") or "").strip()
            ag_iata = str(meta.get("agency_iata_code") or (billing_obj.iata_code if billing_obj else "") or "").strip()

            self._selected_company_id = comp_id
            self._selected_agency_id = ag_id

            if billing_obj is not None:
                target = str(billing_obj.target or "COMPANY").strip().upper()
            elif ag_name or ag_id:
                target = "AGENCY"
            else:
                target = "COMPANY"

            idx_t = self.billing_target_combo.findData(target)
            if idx_t >= 0:
                self.billing_target_combo.setCurrentIndex(idx_t)

            fta = str(
                meta.get("fiscal_type_for_advances")
                or (billing_obj.default_fiscal_type if billing_obj else "")
                or ""
            ).strip().upper()
            idx_fta = self.fiscal_advances_combo.findData(fta)
            if idx_fta >= 0:
                self.fiscal_advances_combo.setCurrentIndex(idx_fta)

            primary_name = ""
            if billing_obj is not None and billing_obj.name:
                primary_name = billing_obj.name
            elif target == "COMPANY":
                primary_name = comp_name
            elif target == "AGENCY":
                primary_name = ag_name
            self.billing_name_edit.setText(primary_name)

            if target != "AGENCY" and ag_name:
                self.secondary_agency_name_edit.setText(ag_name)
            if target != "COMPANY" and comp_name:
                self.secondary_company_name_edit.setText(comp_name)
            self.agency_iata_edit.setText(ag_iata)

            if billing_obj is not None:
                self.billing_vat_edit.setText(billing_obj.vat_number or "")
                self.billing_cf_edit.setText(billing_obj.fiscal_code or "")
                self.billing_sdi_edit.setText(billing_obj.sdi_code or "")
                self.billing_pec_edit.setText(billing_obj.pec_email or "")
                self.billing_email_edit.setText(billing_obj.email or "")
                self.billing_phone_edit.setText(billing_obj.phone or "")
                self.billing_address_edit.setText(billing_obj.address or "")
                self.billing_postal_edit.setText(billing_obj.postal_code or "")
                self.billing_city_edit.setText(billing_obj.city or "")
                self.billing_province_edit.setText(billing_obj.province or "")
                self.billing_country_edit.setText(billing_obj.country_iso or "IT")
                self.billing_split_payment_cb.setChecked(bool(billing_obj.split_payment))
                self.billing_physical_person_cb.setChecked(bool(billing_obj.physical_person))

            pa_cig = str(meta.get("pa_cig") or "").strip()
            pa_cup = str(meta.get("pa_cup") or "").strip()
            pa_ord = str(meta.get("pa_order") or "").strip()
            pa_idd = str(meta.get("pa_id_documento") or "").strip()
            has_pa = bool(pa_cig or pa_cup or pa_ord or pa_idd)
            self.pa_cig_edit.setText(pa_cig)
            self.pa_cup_edit.setText(pa_cup)
            self.pa_order_edit.setText(pa_ord)
            self.pa_id_doc_edit.setText(pa_idd)
            self.pa_fields_cb.setChecked(has_pa)
            self.pa_fields_container.setVisible(has_pa)

            has_fiscal_extras = bool(
                has_pa
                or self.billing_split_payment_cb.isChecked()
                or self.billing_physical_person_cb.isChecked()
            )
            self.fiscal_extras_toggle_btn.setChecked(has_fiscal_extras)
            self.fiscal_extras_container.setVisible(has_fiscal_extras)

            booker_diff = bool(meta.get("booker_differs_from_guest", False))
            self._selected_main_guest_id = str(meta.get("main_guest_id") or "").strip() if booker_diff else ""
            self.main_guest_first_name_edit.setText(
                str(meta.get("main_guest_first_name") or "").strip() if booker_diff else ""
            )
            self.main_guest_last_name_edit.setText(
                str(meta.get("main_guest_last_name") or "").strip() if booker_diff else ""
            )
            self.main_guest_email_edit.setText(
                str(meta.get("main_guest_email") or "").strip() if booker_diff else ""
            )
            self.main_guest_phone_edit.setText(
                str(meta.get("main_guest_phone") or "").strip() if booker_diff else ""
            )
            self.booker_differs_cb.setChecked(booker_diff)
            self.main_guest_container.setVisible(booker_diff)

            has_extra_parties = bool(
                booker_diff
                or (target != "AGENCY" and ag_name)
                or (target != "COMPANY" and comp_name)
            )
            self.extra_parties_toggle_btn.setChecked(has_extra_parties)
            self.extra_parties_container.setVisible(has_extra_parties)
        finally:
            self._refresh_target_dependent_ui()
            self._refresh_status_and_validation()
            self._update_disclosure_labels()
            self._suppress_change = False

    def clear_fields(self, *, emit_change: bool = False) -> None:
        """Azzera tutti i campi di fatturazione, soggetti PMS e stato validazione (`clear_fields`).

        Args:
            emit_change (bool): Se `True`, notifica il generatore padre marcando il documento modificato.
        """
        prev_sup = self._suppress_change
        self._suppress_change = True
        try:
            self._selected_company_id = ""
            self._selected_agency_id = ""
            self._selected_main_guest_id = ""
            self.billing_target_combo.setCurrentIndex(0)
            self.fiscal_advances_combo.setCurrentIndex(0)
            for ed in self._all_line_edits():
                ed.clear()
                apply_field_validation_state(ed, "normal")
            self.billing_country_edit.setText("IT")
            self.billing_split_payment_cb.setChecked(False)
            self.billing_physical_person_cb.setChecked(False)
            self.pa_fields_cb.setChecked(False)
            self.pa_fields_container.setVisible(False)
            self.fiscal_extras_toggle_btn.setChecked(False)
            self.fiscal_extras_container.setVisible(False)
            self.booker_differs_cb.setChecked(False)
            self.main_guest_container.setVisible(False)
            self.extra_parties_toggle_btn.setChecked(False)
            self.extra_parties_container.setVisible(False)
            self.party_search_status_lbl.clear()
            self.party_search_status_lbl.setVisible(False)
        finally:
            self._refresh_target_dependent_ui()
            self._refresh_status_and_validation()
            self._update_disclosure_labels()
            self._suppress_change = prev_sup
        if emit_change:
            self._notify_change()

    # ------------------------------------------------------------------
    # Ricerca Anagrafiche TeamSystem PMS direttamente dal Document Generator
    # ------------------------------------------------------------------

    def _search_pms_for_current_target(self) -> None:
        """Avvia la ricerca su TeamSystem PMS coerente con l'intestatario attivo (`_search_pms_for_current_target`)."""
        target = str(self.billing_target_combo.currentData() or "COMPANY").strip().upper()
        self.search_pms_customer_for_role(target, from_primary=True)

    def _set_search_status(self, text: str, tone: str = "info") -> None:
        """Mostra feedback immediato sullo stato della ricerca anagrafica PMS (`_set_search_status`).

        Args:
            text (str): Messaggio di stato per l'operatore.
            tone (str): Tono semantico (`'info'`, `'success'`, `'warning'`, `'danger'`).
        """
        if not text:
            self.party_search_status_lbl.clear()
            self.party_search_status_lbl.setVisible(False)
            return
        apply_status_pill_style(self.party_search_status_lbl, tone, compact=True)
        self.party_search_status_lbl.setText(text)
        self.party_search_status_lbl.setVisible(True)

    def search_pms_customer_for_role(self, role: str, *, from_primary: bool = False) -> None:
        """Interroga TeamSystem PMS per cercare Azienda, Agenzia o Persona Fisica e precompilare i dati (`search_pms_customer_for_role`).

        Args:
            role (str): Ruolo TeamSystem (`'COMPANY'`, `'AGENCY'` o `'PERSON'`).
            from_primary (bool): `True` se la ricerca nasce dal campo principale `billing_name_edit`.
        """
        role_up = (role or "COMPANY").strip().upper()
        if from_primary:
            query = self.billing_name_edit.text().strip()
        elif role_up == "COMPANY":
            query = self.secondary_company_name_edit.text().strip() or self.billing_name_edit.text().strip()
        elif role_up == "AGENCY":
            query = self.secondary_agency_name_edit.text().strip() or self.billing_name_edit.text().strip()
        else:
            query = f"{self.main_guest_first_name_edit.text().strip()} {self.main_guest_last_name_edit.text().strip()}".strip()

        if len(query) < 2:
            self._set_search_status("Digita almeno 2 caratteri prima di cercare su TeamSystem PMS.", "warning")
            return

        self._set_search_status(f"Ricerca '{query}' in TeamSystem PMS...", "info")
        self.search_pms_party_btn.setEnabled(False)

        def _do_search() -> list[dict[str, Any]]:
            pms = get_pms_service_client()
            res = pms.search_customers(query=query, customer_type=role_up, limit=15)
            return list(res or [])

        if not self._run_async:
            try:
                rows = _do_search()
                self._on_pms_search_done(role_up, rows, from_primary=from_primary)
            except Exception as exc:
                self._on_pms_search_error(str(exc))
            return

        if self._search_worker is not None:
            stop_background_task(self._search_worker)
            self._search_worker = None
        worker = create_background_task(_do_search, parent=self)
        self._search_worker = worker
        worker.finished_result.connect(
            lambda rows: self._on_pms_search_done(role_up, list(rows or []), from_primary=from_primary)
        )
        worker.failed.connect(self._on_pms_search_error)
        worker.start()

    def _on_pms_search_error(self, err_msg: str) -> None:
        """Gestisce eventuali errori di rete/autenticazione durante la ricerca PMS (`_on_pms_search_error`).

        Args:
            err_msg (str): Messaggio di errore restituito dal servizio.
        """
        self._search_worker = None
        self.search_pms_party_btn.setEnabled(True)
        self._set_search_status(f"Ricerca PMS non riuscita: {err_msg}", "danger")

    def _on_pms_search_done(self, role: str, rows: list[dict[str, Any]], *, from_primary: bool = False) -> None:
        """Elabora i risultati della ricerca anagrafica PMS e popola i campi fiscali (`_on_pms_search_done`).

        Args:
            role (str): Ruolo cercato (`'COMPANY'`, `'AGENCY'` o `'PERSON'`).
            rows (list[dict[str, Any]]): Risultati restituiti dal Server PMS.
            from_primary (bool): Indica se la selezione proviene dal campo principale intestatario.
        """
        self._search_worker = None
        self.search_pms_party_btn.setEnabled(True)
        if not rows:
            self._set_search_status("Nessuna anagrafica trovata su TeamSystem PMS: puoi compilare manualmente.", "warning")
            return

        chosen: Optional[dict[str, Any]] = rows[0] if len(rows) == 1 else None
        if chosen is None:
            labels: list[str] = []
            for r in rows:
                name = str(r.get("displayName") or r.get("name") or f"{r.get('firstName', '')} {r.get('lastName', '')}").strip()
                vat = str(r.get("vatNumber") or r.get("vat_number") or "").strip()
                city = str(r.get("city") or "").strip()
                bits = [b for b in (name, f"P.IVA {vat}" if vat else "", city) if b]
                labels.append(" · ".join(bits) or str(r.get("id") or "?"))
            picked, ok = QInputDialog.getItem(
                self,
                "Seleziona Anagrafica TeamSystem PMS",
                "Scegli l'anagrafica da collegare e importare:",
                labels,
                0,
                False,
            )
            if not ok or not picked:
                self._set_search_status("Selezione annullata.", "neutral")
                return
            chosen = rows[labels.index(picked)]

        self._apply_pms_customer_record(role, chosen, from_primary=from_primary)

    def _apply_pms_customer_record(self, role: str, rec: dict[str, Any], *, from_primary: bool = False) -> None:
        """Applica un record anagrafico TeamSystem ai campi di fatturazione e/o soggetto (`_apply_pms_customer_record`).

        Args:
            role (str): Ruolo dell'anagrafica selezionata (`'COMPANY'`, `'AGENCY'` o `'PERSON'`).
            rec (dict[str, Any]): Dizionario restituito dalla ricerca clienti TeamSystem.
            from_primary (bool): Se `True`, popola sempre anche i campi fiscali principali.
        """
        cid = str(rec.get("id") or "").strip()
        full_name = str(
            rec.get("name")
            or rec.get("displayName")
            or f"{rec.get('firstName', '')} {rec.get('lastName', '')}"
        ).strip()
        target = str(self.billing_target_combo.currentData() or "COMPANY").strip().upper()

        self._suppress_change = True
        try:
            if role == "PERSON" and not from_primary:
                self._selected_main_guest_id = cid
                fn = str(rec.get("firstName") or "").strip()
                ln = str(rec.get("lastName") or "").strip()
                if not fn and not ln and full_name:
                    parts = full_name.split(" ", 1)
                    fn, ln = parts[0], (parts[1] if len(parts) > 1 else "")
                self.main_guest_first_name_edit.setText(fn)
                self.main_guest_last_name_edit.setText(ln)
                if rec.get("email"):
                    self.main_guest_email_edit.setText(str(rec["email"]).strip())
                if rec.get("phone"):
                    self.main_guest_phone_edit.setText(str(rec["phone"]).strip())
            else:
                if role == "COMPANY":
                    self._selected_company_id = cid
                    if not from_primary and target != "COMPANY":
                        self.secondary_company_name_edit.setText(full_name)
                elif role == "AGENCY":
                    self._selected_agency_id = cid
                    if not from_primary and target != "AGENCY":
                        self.secondary_agency_name_edit.setText(full_name)

                if from_primary or role == target:
                    if full_name:
                        self.billing_name_edit.setText(full_name)
                    for key_list, edit in (
                        (("vatNumber", "vat_number"), self.billing_vat_edit),
                        (("fiscalCode", "fiscal_code"), self.billing_cf_edit),
                        (("sdiCode", "sdi_code", "sdi"), self.billing_sdi_edit),
                        (("pecEmail", "pec_email", "pec"), self.billing_pec_edit),
                        (("email", "mainEmail"), self.billing_email_edit),
                        (("phone", "telephone"), self.billing_phone_edit),
                        (("address", "street"), self.billing_address_edit),
                        (("postalCode", "postal_code", "zipCode"), self.billing_postal_edit),
                        (("city",), self.billing_city_edit),
                        (("province",), self.billing_province_edit),
                        (("countryIso", "country_iso", "country"), self.billing_country_edit),
                        (("iataCode", "iata_code"), self.agency_iata_edit),
                    ):
                        for k in key_list:
                            val = str(rec.get(k) or "").strip()
                            if val:
                                edit.setText(val)
                                break
                    if rec.get("splitPayment") is not None or rec.get("split_payment") is not None:
                        sp = bool(rec.get("splitPayment", rec.get("split_payment", False)))
                        self.billing_split_payment_cb.setChecked(sp)
                        if sp:
                            self.fiscal_extras_toggle_btn.setChecked(True)
                    if rec.get("physicalPerson") is not None or rec.get("physical_person") is not None:
                        pp = bool(rec.get("physicalPerson", rec.get("physical_person", False)))
                        self.billing_physical_person_cb.setChecked(pp)
                        if pp:
                            self.fiscal_extras_toggle_btn.setChecked(True)
        finally:
            self._refresh_target_dependent_ui()
            self._refresh_status_and_validation()
            self._update_disclosure_labels()
            self._suppress_change = False

        self._set_search_status(f"Anagrafica collegata da PMS: {full_name or cid}", "success")
        self._notify_change()
