"""Modulo `features/night_audit/ui/night_audit_settings.py` per le Impostazioni del Controllo Addebiti Bar & Ristorante."""
from __future__ import annotations

import logging
from typing import Any, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import get_core_service_client, get_pms_service_client
from core.ui_ports import create_background_task, stop_background_task
from features.night_audit.domain import (
    DEPT_BAR,
    DEPT_EXTRA_BREAKFAST,
    DEPT_LABELS_IT,
    DEPT_POOL_BAR,
    DEPT_RESTAURANT,
    TARGET_DEPT_KEYS,
)
from features.night_audit.message_formatter import (
    DEFAULT_NIGHT_AUDIT_EMAIL_SUBJECT,
    DEFAULT_NIGHT_AUDIT_EMAIL_TEMPLATE,
    DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_SUBJECT,
    DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_TEMPLATE,
    DEFAULT_NIGHT_AUDIT_SUMMARY_WHATSAPP_TEMPLATE,
    DEFAULT_NIGHT_AUDIT_WHATSAPP_TEMPLATE,
)

logger = logging.getLogger(__name__)

_DEFAULT_KEYWORDS_UI: dict[str, list[str]] = {
    DEPT_EXTRA_BREAKFAST: [
        "colazione",
        "colazioni",
        "colazione extra",
        "colazioni extra",
        "breakfast",
        "extra breakfast",
        "colaz",
        "extra bf",
        "box colazione",
        "cestino colazione",
        "breakfast box",
        "room service bb",
    ],
    DEPT_POOL_BAR: [
        "bar piscina",
        "pool bar",
        "poolbar",
        "piscina bar",
        "chiosco",
        "chiosco piscina",
        "bar pool",
    ],
    DEPT_RESTAURANT: [
        "ristorante",
        "ristorazione",
        "cena",
        "pranzo",
        "mezza pensione",
        "pensione completa",
        "menu",
        "menù",
        "antipasto",
        "primo",
        "secondo",
        "contorno",
        "coperto",
        "degustazione",
        "tavolo",
        "bistecca",
        "pasta",
        "pesce",
        "pizza",
        "pizzeria",
        "dinner",
        "lunch",
    ],
    DEPT_BAR: [
        "bar",
        "caffè",
        "caffe",
        "cappuccino",
        "espresso",
        "spritz",
        "cocktail",
        "aperitivo",
        "drink",
        "gin",
        "tonic",
        "amaro",
        "liquore",
        "distillato",
        "panino",
        "toast",
        "tramezzino",
        "gelato",
        "bibita",
        "bibite",
        "spremuta",
        "tisana",
        "cioccolata",
    ],
}

_DEFAULT_EXCLUDED_UI: list[str] = [
    "room service",
    "ridotto room service",
    "lettino singolo",
    "letto matrimoniale",
    "letto baldacchino",
]


def _split_csv(raw: str) -> list[str]:
    """Divide una stringa separata da virgole o righe in elenco pulito (`_split_csv`).

    Args:
        raw (str): Testo inserito dall'operatore.

    Returns:
        list[str]: Elenco parole chiave pulite e deduplicate.
    """
    out: list[str] = []
    seen: set[str] = set()
    for line in str(raw or "").splitlines():
        for part in line.split(","):
            tok = part.strip()
            if tok and tok.casefold() not in seen:
                seen.add(tok.casefold())
                out.append(tok)
    return out


class NightAuditSettingsPanel:
    """Pannello Impostazioni per mappatura 4 reparti, regole keyword, test descrizione e template (`NightAuditSettingsPanel`).

    Attributes:
        host (Any): Finestra host `SettingsTab`.
        _pos_departments (list[dict[str, Any]]): Elenco reparti POS sincronizzati da TeamSystem.
        _dept_lists (dict[str, QListWidget]): Liste multi-selezione reparti POS per ciascuno dei 4 slot target.
        _dept_fallback_edits (dict[str, QLineEdit]): Campi nomi reparto fallback (usati anche se il catalogo POS è vuoto).
        _kw_edits (dict[str, QLineEdit]): Campi parole chiave configurabili per ciascuno dei 4 reparti.
        _worker (Any): Eventuale task asincrono in esecuzione.
    """

    def __init__(self, settings_host: Any) -> None:
        """Inizializza il pannello impostazioni Night Audit (`__init__`).

        Args:
            settings_host (Any): Istanza host `SettingsTab`.
        """
        self.host = settings_host
        self._pos_departments: list[dict[str, Any]] = []
        self._dept_lists: dict[str, QListWidget] = {}
        self._dept_fallback_edits: dict[str, QLineEdit] = {}
        self._kw_edits: dict[str, QLineEdit] = {}
        self._worker: Any = None
        self._widget: Optional[QWidget] = None

    def tr(self, text: str) -> str:
        """Inoltra la traduzione all'host `SettingsTab` (`tr`).

        Args:
            text (str): Stringa statica da tradurre.

        Returns:
            str: Testo tradotto.
        """
        return self.host.tr(text)

    def setup_night_audit_tab(self) -> QWidget:
        """Costruisce il widget scorrevole delle impostazioni Controllo Addebiti (`setup_night_audit_tab`).

        Returns:
            QWidget: Contenitore principale della sezione Impostazioni `"night_audit"`.
        """
        outer = QWidget()
        outer_lay = QVBoxLayout(outer)
        outer_lay.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(14)

        # ------------------------------------------------------------------
        # 1. Mappatura dei 4 reparti target verso le ChargeCategories PMS
        # ------------------------------------------------------------------
        grp_depts = QGroupBox(self.tr("1. Associazione dei 4 Reparti Target (TeamSystem POS / ChargeCategories)"))
        depts_vlay = QVBoxLayout(grp_depts)
        depts_vlay.setSpacing(8)

        depts_info = QLabel(
            self.tr(
                "Seleziona uno o più reparti reali di TeamSystem per ciascuna categoria monitorata dal portiere di notte. "
                "Gli addebiti in altri reparti extra (es. Servizi) saranno comunque controllati per rilevare voci fuori posto."
            )
        )
        depts_info.setWordWrap(True)
        depts_info.setStyleSheet("color: #475569; font-size: 11px;")
        depts_vlay.addWidget(depts_info)

        dept_btns = QHBoxLayout()
        self.btn_auto_detect = QPushButton(self.tr("✨ Rileva automaticamente dai reparti PMS"))
        self.btn_auto_detect.clicked.connect(self._on_auto_detect_clicked)
        self.btn_sync_pos = QPushButton(self.tr("🔄 Aggiorna Catalogo POS da TeamSystem"))
        self.btn_sync_pos.clicked.connect(self._on_sync_pos_clicked)
        self.pos_status_lbl = QLabel("")
        self.pos_status_lbl.setStyleSheet("color: #64748B; font-size: 11px;")
        dept_btns.addWidget(self.btn_auto_detect)
        dept_btns.addWidget(self.btn_sync_pos)
        dept_btns.addWidget(self.pos_status_lbl, 1)
        depts_vlay.addLayout(dept_btns)

        grid = QGridLayout()
        grid.setSpacing(10)
        for idx, dept_key in enumerate(TARGET_DEPT_KEYS):
            row = idx // 2
            col = idx % 2
            box = QGroupBox(DEPT_LABELS_IT[dept_key])
            box_lay = QVBoxLayout(box)
            box_lay.setSpacing(4)

            lst = QListWidget()
            lst.setMaximumHeight(110)
            self._dept_lists[dept_key] = lst
            box_lay.addWidget(lst)

            fb = QLineEdit()
            fb.setPlaceholderText(self.tr("Nomi reparto separati da virgola (fallback)"))
            self._dept_fallback_edits[dept_key] = fb
            box_lay.addWidget(fb)
            grid.addWidget(box, row, col)
        depts_vlay.addLayout(grid)
        layout.addWidget(grp_depts)

        # ------------------------------------------------------------------
        # 2. Regole Parole Chiave & Test Descrizione Live
        # ------------------------------------------------------------------
        grp_kw = QGroupBox(self.tr("2. Regole di Controllo Descrizione ↔ Reparto"))
        kw_lay = QVBoxLayout(grp_kw)
        kw_lay.setSpacing(8)

        kw_hint = QLabel(
            self.tr(
                "Livello 1: confronto automatico con gli articoli ufficiali del Catalogo POS di TeamSystem. "
                "Livello 2: parole chiave qui sotto (priorità: Colazioni Extra → Bar Piscina → Ristorante → Bar)."
            )
        )
        kw_hint.setWordWrap(True)
        kw_hint.setStyleSheet("color: #475569; font-size: 11px;")
        kw_lay.addWidget(kw_hint)

        kw_form = QFormLayout()
        kw_form.setSpacing(8)
        for dept_key in (DEPT_EXTRA_BREAKFAST, DEPT_POOL_BAR, DEPT_RESTAURANT, DEPT_BAR):
            edit = QLineEdit()
            edit.setPlaceholderText(self.tr("Parole chiave separate da virgola..."))
            self._kw_edits[dept_key] = edit
            kw_form.addRow(f"{DEPT_LABELS_IT[dept_key]}:", edit)

        self.excluded_kw_edit = QLineEdit()
        self.excluded_kw_edit.setPlaceholderText(self.tr("Descrizioni neutre da non segnalare (separate da virgola)"))
        kw_form.addRow(self.tr("Esclusioni / Neutre:"), self.excluded_kw_edit)
        kw_lay.addLayout(kw_form)

        kw_actions = QHBoxLayout()
        self.btn_reset_kw = QPushButton(self.tr("↺ Ripristina parole chiave predefinite"))
        self.btn_reset_kw.clicked.connect(self._reset_default_keywords)
        kw_actions.addWidget(self.btn_reset_kw)
        kw_actions.addStretch()
        kw_lay.addLayout(kw_actions)

        # Box interattivo "Testa una descrizione"
        test_box = QGroupBox(self.tr("🧪 Testa una descrizione in tempo reale"))
        test_lay = QVBoxLayout(test_box)
        test_row = QHBoxLayout()
        self.test_desc_edit = QLineEdit()
        self.test_desc_edit.setPlaceholderText(self.tr("Es. Colazione extra 2 pax, Spritz, Cena menu..."))
        self.test_cat_combo = QComboBox()
        self.test_cat_combo.setEditable(True)
        self.test_cat_combo.setMinimumWidth(160)
        for sample_cat in ("Bar", "Ristorante", "Bar Piscina", "Colazione Extra", "Servizi", "Minibar", "Piscina"):
            self.test_cat_combo.addItem(sample_cat, "")
        self.btn_test_desc = QPushButton(self.tr("Verifica"))
        self.btn_test_desc.clicked.connect(self._on_test_description_clicked)
        test_row.addWidget(QLabel(self.tr("Descrizione:")))
        test_row.addWidget(self.test_desc_edit, 2)
        test_row.addWidget(QLabel(self.tr("Reparto PMS:")))
        test_row.addWidget(self.test_cat_combo, 1)
        test_row.addWidget(self.btn_test_desc)
        test_lay.addLayout(test_row)

        self.test_result_lbl = QLabel(self.tr("Inserisci una descrizione e premi Verifica per testare le regole attive."))
        self.test_result_lbl.setWordWrap(True)
        self.test_result_lbl.setStyleSheet("color: #475569; font-size: 11px; padding: 4px;")
        test_lay.addWidget(self.test_result_lbl)
        kw_lay.addWidget(test_box)
        layout.addWidget(grp_kw)

        # ------------------------------------------------------------------
        # 3. Invio Riepilogo / Consegne (Manuale & Scheduler)
        # ------------------------------------------------------------------
        grp_msg = QGroupBox(self.tr("3. Destinatari, Canale Predefinito e Modelli Riepilogo (Email / WhatsApp)"))
        msg_form = QFormLayout(grp_msg)
        msg_form.setSpacing(8)

        self.na_default_channel_combo = QComboBox()
        self.na_default_channel_combo.addItem(self.tr("Solo Email"), "email")
        self.na_default_channel_combo.addItem(self.tr("Solo WhatsApp"), "whatsapp")
        self.na_default_channel_combo.addItem(self.tr("Email + WhatsApp"), "both")
        msg_form.addRow(self.tr("Canale Predefinito Scheduler:"), self.na_default_channel_combo)

        self.na_email_recipients_edit = QLineEdit()
        self.na_email_recipients_edit.setPlaceholderText("direzione@hotel.it, reception@hotel.it")
        msg_form.addRow(self.tr("Destinatari Email:"), self.na_email_recipients_edit)

        self.na_wa_recipients_edit = QLineEdit()
        self.na_wa_recipients_edit.setPlaceholderText("+393331234567, +393339876543")
        msg_form.addRow(self.tr("Destinatari WhatsApp:"), self.na_wa_recipients_edit)

        self.na_email_subject_edit = QLineEdit()
        msg_form.addRow(self.tr("Oggetto Email (Giornaliero):"), self.na_email_subject_edit)

        self.na_email_template_edit = QTextEdit()
        self.na_email_template_edit.setAcceptRichText(False)
        self.na_email_template_edit.setMaximumHeight(100)
        msg_form.addRow(self.tr("Modello Email (Giornaliero):"), self.na_email_template_edit)

        self.na_wa_template_edit = QTextEdit()
        self.na_wa_template_edit.setAcceptRichText(False)
        self.na_wa_template_edit.setMaximumHeight(85)
        msg_form.addRow(self.tr("Modello WhatsApp (Giornaliero):"), self.na_wa_template_edit)

        self.na_summary_email_subject_edit = QLineEdit()
        msg_form.addRow(self.tr("Oggetto Email (Riepilogo Periodo):"), self.na_summary_email_subject_edit)

        self.na_summary_email_template_edit = QTextEdit()
        self.na_summary_email_template_edit.setAcceptRichText(False)
        self.na_summary_email_template_edit.setMaximumHeight(110)
        msg_form.addRow(self.tr("Modello Email (Riepilogo Periodo):"), self.na_summary_email_template_edit)

        self.na_summary_wa_template_edit = QTextEdit()
        self.na_summary_wa_template_edit.setAcceptRichText(False)
        self.na_summary_wa_template_edit.setMaximumHeight(90)
        msg_form.addRow(self.tr("Modello WhatsApp (Riepilogo Periodo):"), self.na_summary_wa_template_edit)

        ph_lbl = QLabel(
            self.tr(
                "Segnaposto Giornaliero: {data}, {reparti_inclusi}, {totale_post_it}, {totale_pms}, {delta}, {spuntati}, "
                "{subtotali_reparti}, {blocco_anomalie}, {note_turno}, {nome_hotel}\n"
                "Segnaposto Riepilogo Periodo: {periodo}, {dal}, {al}, {reparti_inclusi}, {giornate_chiuse}, "
                "{giornate_nel_periodo}, {giornate_mancanti}, {totale_post_it}, {totale_pms}, {delta}, "
                "{subtotali_reparti}, {riepilogo_giorni}, {blocco_anomalie}, {nome_hotel}"
            )
        )
        ph_lbl.setWordWrap(True)
        ph_lbl.setStyleSheet("color: #64748B; font-size: 10.5px;")
        msg_form.addRow("", ph_lbl)
        layout.addWidget(grp_msg)

        # Barra salvataggio
        save_bar = QHBoxLayout()
        save_bar.addStretch()
        self.btn_save = QPushButton(self.tr("💾 Salva Impostazioni Controllo Addebiti"))
        self.btn_save.setStyleSheet(
            "QPushButton { background-color: #0284C7; color: white; font-weight: 600; "
            "padding: 7px 16px; border-radius: 6px; border: none; }"
            "QPushButton:hover { background-color: #0369A1; }"
        )
        self.btn_save.clicked.connect(lambda: self.save_night_audit_settings(silent=False))
        save_bar.addWidget(self.btn_save)
        layout.addLayout(save_bar)
        layout.addStretch()

        scroll.setWidget(content)
        outer_lay.addWidget(scroll)
        self._widget = outer
        return outer

    def _populate_department_lists(
        self,
        selected_ids: dict[str, list[str]],
        selected_names: dict[str, list[str]],
    ) -> None:
        """Popola le 4 liste multi-selezione dei reparti POS e il combo di test (`_populate_department_lists`).

        Args:
            selected_ids (dict[str, list[str]]): Mappa `dept_key -> [id]` selezionati.
            selected_names (dict[str, list[str]]): Mappa `dept_key -> [name]` selezionati.
        """
        non_stay = [
            d
            for d in self._pos_departments
            if not d.get("stay_included") and not d.get("city_tax")
        ]
        if non_stay:
            self.pos_status_lbl.setText(
                self.tr("Catalogo POS pronto: {n} reparti disponibili.").format(n=len(non_stay))
            )
            cur_test_txt = self.test_cat_combo.currentText()
            self.test_cat_combo.clear()
            for d in non_stay:
                self.test_cat_combo.addItem(str(d.get("name") or ""), str(d.get("id") or ""))
            if cur_test_txt:
                idx = self.test_cat_combo.findText(cur_test_txt)
                if idx >= 0:
                    self.test_cat_combo.setCurrentIndex(idx)
        else:
            self.pos_status_lbl.setText(
                self.tr("Catalogo POS non ancora sincronizzato: puoi comunque usare i nomi fallback o cliccare 'Aggiorna Catalogo POS'.")
            )

        for dept_key in TARGET_DEPT_KEYS:
            lst = self._dept_lists[dept_key]
            lst.clear()
            sel_ids_set = {str(x).strip() for x in (selected_ids.get(dept_key) or []) if str(x).strip()}
            sel_names_set = {str(x).strip().casefold() for x in (selected_names.get(dept_key) or []) if str(x).strip()}

            for d in non_stay:
                did = str(d.get("id") or "").strip()
                dname = str(d.get("name") or "").strip()
                if not dname:
                    continue
                item = QListWidgetItem(dname)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setData(Qt.ItemDataRole.UserRole, did)
                is_checked = (did and did in sel_ids_set) or (dname.casefold() in sel_names_set)
                item.setCheckState(Qt.CheckState.Checked if is_checked else Qt.CheckState.Unchecked)
                lst.addItem(item)

            self._dept_fallback_edits[dept_key].setText(", ".join(selected_names.get(dept_key) or []))

    def _collect_payload(self) -> dict[str, Any]:
        """Raccoglie i valori correnti dai widget del pannello in formato payload API (`_collect_payload`).

        Returns:
            dict[str, Any]: Dizionario pronto per `PUT /api/v1/night-audit/config` o `classify-preview`.
        """
        ids_map: dict[str, list[str]] = {}
        names_map: dict[str, list[str]] = {}
        for dept_key in TARGET_DEPT_KEYS:
            lst = self._dept_lists[dept_key]
            checked_ids: list[str] = []
            checked_names: list[str] = []
            for idx in range(lst.count()):
                it = lst.item(idx)
                if it is not None and it.checkState() == Qt.CheckState.Checked:
                    did = str(it.data(Qt.ItemDataRole.UserRole) or "").strip()
                    dname = it.text().strip()
                    if did:
                        checked_ids.append(did)
                    if dname:
                        checked_names.append(dname)
            fb_names = _split_csv(self._dept_fallback_edits[dept_key].text())
            ids_map[dept_key] = checked_ids
            # Se sono stati selezionati reparti nella checklist usa quelli (aggiungendo eventuali nomi extra dal fallback)
            merged_names = list(checked_names)
            seen_n = {n.casefold() for n in merged_names}
            if not merged_names:
                for fn in fb_names:
                    if fn.casefold() not in seen_n:
                        seen_n.add(fn.casefold())
                        merged_names.append(fn)
            names_map[dept_key] = merged_names

        kw_map = {
            dept_key: _split_csv(self._kw_edits[dept_key].text())
            for dept_key in TARGET_DEPT_KEYS
        }
        return {
            "department_category_ids": ids_map,
            "department_category_names": names_map,
            "department_keywords": kw_map,
            "excluded_keywords": _split_csv(self.excluded_kw_edit.text()),
            "default_delivery_channel": str(self.na_default_channel_combo.currentData() or "email"),
            "email_recipients": self.na_email_recipients_edit.text().strip(),
            "email_subject": self.na_email_subject_edit.text().strip() or DEFAULT_NIGHT_AUDIT_EMAIL_SUBJECT,
            "email_template": self.na_email_template_edit.toPlainText().strip() or DEFAULT_NIGHT_AUDIT_EMAIL_TEMPLATE,
            "whatsapp_recipients": self.na_wa_recipients_edit.text().strip(),
            "whatsapp_template": self.na_wa_template_edit.toPlainText().strip() or DEFAULT_NIGHT_AUDIT_WHATSAPP_TEMPLATE,
            "summary_email_subject": (
                self.na_summary_email_subject_edit.text().strip() or DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_SUBJECT
            ),
            "summary_email_template": (
                self.na_summary_email_template_edit.toPlainText().strip() or DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_TEMPLATE
            ),
            "summary_whatsapp_template": (
                self.na_summary_wa_template_edit.toPlainText().strip() or DEFAULT_NIGHT_AUDIT_SUMMARY_WHATSAPP_TEMPLATE
            ),
        }

    def load_night_audit_settings(self) -> None:
        """Carica configurazione Night Audit e catalogo POS dal Server (`load_night_audit_settings`)."""
        if not self._dept_lists:
            return
        try:
            pos_cat = get_pms_service_client().fetch_pos_catalog()
            self._pos_departments = [
                {
                    "id": d.id,
                    "name": d.name,
                    "stay_included": d.stay_included,
                    "city_tax": d.city_tax,
                }
                for d in (pos_cat.departments or ())
            ]
        except Exception as exc:
            logger.debug("POS catalog unavailable during night audit settings load: %s", exc)
            self._pos_departments = []

        try:
            cfg = get_core_service_client().get_night_audit_config()
        except Exception as exc:
            logger.warning("Failed to load night audit config from server: %s", exc)
            cfg = {}

        self._populate_department_lists(
            cfg.get("department_category_ids") or {},
            cfg.get("department_category_names") or {
                DEPT_BAR: ["Bar"],
                DEPT_RESTAURANT: ["Ristorante"],
                DEPT_POOL_BAR: ["Bar Piscina"],
                DEPT_EXTRA_BREAKFAST: ["Colazione Extra"],
            },
        )
        kw_cfg = cfg.get("department_keywords") or {}
        for dept_key in TARGET_DEPT_KEYS:
            kws = kw_cfg.get(dept_key) if dept_key in kw_cfg else _DEFAULT_KEYWORDS_UI[dept_key]
            self._kw_edits[dept_key].setText(", ".join(kws or []))
        excl = cfg.get("excluded_keywords")
        if excl is None:
            excl = _DEFAULT_EXCLUDED_UI
        self.excluded_kw_edit.setText(", ".join(excl or []))

        ch_val = str(cfg.get("default_delivery_channel") or "email").strip().lower()
        ch_idx = self.na_default_channel_combo.findData(ch_val)
        self.na_default_channel_combo.setCurrentIndex(max(0, ch_idx))
        self.na_email_recipients_edit.setText(str(cfg.get("email_recipients") or ""))
        self.na_email_subject_edit.setText(str(cfg.get("email_subject") or DEFAULT_NIGHT_AUDIT_EMAIL_SUBJECT))
        self.na_email_template_edit.setPlainText(str(cfg.get("email_template") or DEFAULT_NIGHT_AUDIT_EMAIL_TEMPLATE))
        self.na_wa_recipients_edit.setText(str(cfg.get("whatsapp_recipients") or ""))
        self.na_wa_template_edit.setPlainText(str(cfg.get("whatsapp_template") or DEFAULT_NIGHT_AUDIT_WHATSAPP_TEMPLATE))
        self.na_summary_email_subject_edit.setText(
            str(cfg.get("summary_email_subject") or DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_SUBJECT)
        )
        self.na_summary_email_template_edit.setPlainText(
            str(cfg.get("summary_email_template") or DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_TEMPLATE)
        )
        self.na_summary_wa_template_edit.setPlainText(
            str(cfg.get("summary_whatsapp_template") or DEFAULT_NIGHT_AUDIT_SUMMARY_WHATSAPP_TEMPLATE)
        )

    def save_night_audit_settings(self, *, silent: bool = False) -> None:
        """Persiste la configurazione Night Audit sul Server (`save_night_audit_settings`).

        Args:
            silent (bool): Se `True`, non mostra popup di conferma al termine del salvataggio.
        """
        if not self._dept_lists:
            return
        payload = self._collect_payload()
        try:
            saved = get_core_service_client().save_night_audit_config(payload)
            self._populate_department_lists(
                saved.get("department_category_ids") or {},
                saved.get("department_category_names") or {},
            )
            if not silent:
                QMessageBox.information(
                    self._widget or self.host,
                    self.tr("Impostazioni salvate"),
                    self.tr("Le impostazioni del Controllo Addebiti Bar & Ristorante sono state salvate correttamente."),
                )
        except Exception as exc:
            if not silent:
                QMessageBox.warning(
                    self._widget or self.host,
                    self.tr("Errore salvataggio"),
                    self.tr("Impossibile salvare le impostazioni:\n{err}").format(err=str(exc)),
                )

    def _on_auto_detect_clicked(self) -> None:
        """Richiede al Server il rilevamento automatico dei 4 reparti POS e aggiorna le spunte (`_on_auto_detect_clicked`)."""
        try:
            res = get_core_service_client().auto_detect_night_audit_departments()
            pos_cat = get_pms_service_client().fetch_pos_catalog()
            self._pos_departments = [
                {
                    "id": d.id,
                    "name": d.name,
                    "stay_included": d.stay_included,
                    "city_tax": d.city_tax,
                }
                for d in (pos_cat.departments or ())
            ]
            self._populate_department_lists(
                res.get("department_category_ids") or {},
                res.get("department_category_names") or {},
            )
        except Exception as exc:
            QMessageBox.warning(
                self._widget or self.host,
                self.tr("Rilevamento reparti"),
                self.tr("Errore durante il rilevamento automatico:\n{err}").format(err=str(exc)),
            )

    def _on_sync_pos_clicked(self) -> None:
        """Sincronizza il Catalogo POS da TeamSystem in background e aggiorna le liste reparti (`_on_sync_pos_clicked`)."""
        if self._worker is not None:
            stop_background_task(self._worker, timeout_ms=500, block=False)
            self._worker = None
        self.btn_sync_pos.setEnabled(False)
        self.pos_status_lbl.setText(self.tr("Sincronizzazione Catalogo POS in corso..."))

        def _run():
            """Invoca in background la sincronizzazione del Catalogo POS sul Server (`_run`)."""
            return get_pms_service_client().sync_pos_catalog()

        worker = create_background_task(_run, parent=self._widget or self.host)
        worker.result_ready.connect(self._on_sync_pos_done)
        worker.error.connect(self._on_sync_pos_err)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_sync_pos_done(self, _catalog: Any) -> None:
        """Ricarica le liste reparti dopo la sincronizzazione POS (`_on_sync_pos_done`).

        Args:
            _catalog (Any): Catalogo POS restituito dal task asincrono.
        """
        self.btn_sync_pos.setEnabled(True)
        self._worker = None
        self.load_night_audit_settings()

    def _on_sync_pos_err(self, err: Any) -> None:
        """Gestisce eventuali errori della sincronizzazione POS (`_on_sync_pos_err`).

        Args:
            err (Any): Eccezione o messaggio di errore restituito dal worker.
        """
        self.btn_sync_pos.setEnabled(True)
        self._worker = None
        self.pos_status_lbl.setText(self.tr("Errore sync POS: {err}").format(err=str(err)))

    def _reset_default_keywords(self) -> None:
        """Ripristina nei campi UI le parole chiave predefinite di PaoloSoft (`_reset_default_keywords`)."""
        for dept_key in TARGET_DEPT_KEYS:
            self._kw_edits[dept_key].setText(", ".join(_DEFAULT_KEYWORDS_UI[dept_key]))
        self.excluded_kw_edit.setText(", ".join(_DEFAULT_EXCLUDED_UI))

    def _on_test_description_clicked(self) -> None:
        """Esegue la prova live di una descrizione contro il classificatore del Server (`_on_test_description_clicked`)."""
        desc = self.test_desc_edit.text().strip()
        if not desc:
            self.test_result_lbl.setText(self.tr("Inserisci prima una descrizione da verificare."))
            return
        cat_name = self.test_cat_combo.currentText().strip()
        cat_id = str(self.test_cat_combo.currentData() or "").strip()
        try:
            res = get_core_service_client().preview_night_audit_classification(
                description=desc,
                charge_category_id=cat_id,
                charge_category_name=cat_name,
                config_override=self._collect_payload(),
            )
            if res.get("has_mismatch"):
                msg = str(res.get("mismatch_message") or "")
                scope = str(res.get("scope_kind") or "")
                tag = self.tr("🚨 FUORI REPARTO SOSPETTO") if scope == "suspect_other_department" else self.tr("⚠️ REPARTO SOSPETTO")
                self.test_result_lbl.setText(f"{tag} — {msg}")
                self.test_result_lbl.setStyleSheet(
                    "background: #FEF3C7; color: #92400E; border: 1px solid #F59E0B; "
                    "border-radius: 4px; padding: 6px; font-weight: 600;"
                )
            else:
                self.test_result_lbl.setText(
                    self.tr("✓ OK — Coerente con il reparto '{cat}'.").format(cat=cat_name or "—")
                )
                self.test_result_lbl.setStyleSheet(
                    "background: #DCFCE7; color: #166534; border: 1px solid #86EFAC; "
                    "border-radius: 4px; padding: 6px; font-weight: 600;"
                )
        except Exception as exc:
            self.test_result_lbl.setText(self.tr("Errore verifica: {err}").format(err=str(exc)))
            self.test_result_lbl.setStyleSheet("color: #DC2626; padding: 4px;")


def register_night_audit_settings_tab(settings_host: Any, **_kwargs: Any) -> None:
    """Registra la pagina Impostazioni `'night_audit'` nel `SettingsTab` tramite `SettingsPageRegistry` (`register_night_audit_settings_tab`).

    Args:
        settings_host (Any): Istanza di `SettingsTab`.
        **_kwargs (Any): Eventuali parametri opzionali inoltrati dal registro.
    """
    panel = NightAuditSettingsPanel(settings_host)
    settings_host.pms_night_audit_panel = panel
    settings_host.load_night_audit_settings = panel.load_night_audit_settings
    settings_host.save_night_audit_settings = panel.save_night_audit_settings

    def _build_na() -> QWidget:
        """Costruisce pigramente il widget Impostazioni Night Audit (`_build_na`)."""
        widget = panel.setup_night_audit_tab()
        panel.load_night_audit_settings()
        settings_host.pms_night_audit_tab = widget
        return widget

    def _save_if_built() -> None:
        """Salva silenziosamente se la sezione è stata costruita (`_save_if_built`)."""
        if panel._dept_lists:
            panel.save_night_audit_settings(silent=True)

    if hasattr(settings_host, "register_lazy_tab"):
        settings_host.register_lazy_tab(
            "night_audit",
            settings_host.tr("PMS: Controllo Addebiti (Night Audit)"),
            _build_na,
            attr_name="pms_night_audit_tab",
        )
    else:
        widget = _build_na()
        settings_host.register_tab(
            "night_audit",
            widget,
            settings_host.tr("PMS: Controllo Addebiti (Night Audit)"),
        )
    settings_host.register_load_hook(
        "night_audit",
        lambda: bool(panel._dept_lists) and panel.load_night_audit_settings(),
    )
    settings_host.register_save_hook("pms", _save_if_built)
