"""Modulo `features/breakfast/ui/breakfast_history_widget.py` dedicato a colazioni cronologia widget grafico (del modulo Report Colazioni)."""
from __future__ import annotations

from datetime import date, timedelta
import logging
import os
from typing import Any, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.paths import app_dir
from features.breakfast.config import (
    get_breakfast_adult_price,
    get_breakfast_box_price,
    get_breakfast_child_price,
    get_breakfast_excel_path,
    get_breakfast_room_service_price,
)
from features.breakfast.domain import normalize_breakfast_room_key
from core.service_ports import get_core_service_client
from core.ui_ports import create_task_manager
from ui.button_styles import apply_button_style

logger = logging.getLogger(__name__)

_SOURCE_LABELS: dict[str, str] = {
    "manual_ui": "UI Pomeriggio",
    "task_scheduler_5am": "Auto 05:00",
    "task_scheduler": "Pianificato",
    "manual_history_edit": "Modifica Storico",
    "excel_import": "Import Excel",
    "pms": "PMS",
    "manual_extra": "Extra Manuale",
    "manual_override": "Modifica Manuale",
}


class BreakfastHistoryWidget(QWidget):
    """Componente grafico PyQt6 `BreakfastHistoryWidget` dedicato a colazioni cronologia widget grafico (del modulo Report Colazioni).

    Attributes:
        _run_async (bool): Parametro relativo a esecuzione asincrono (`_run_async`).
        _days_cache (list[dict[str, Any]]): Parametro relativo a giorni cache (`_days_cache`).
        _selected_day (Optional[dict[str, Any]]): Parametro relativo a selezionato giorno (`_selected_day`).
        _is_loading_entries: Parametro relativo a verifica caricamento voci (`_is_loading_entries`).
        _task_manager: Parametro relativo a task asincrono / schedulato gestore (`_task_manager`).
    """

    _run_async: bool = True

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        """Inizializza una nuova istanza di `BreakfastHistoryWidget` configurando lo stato interno e le dipendenze.

        Args:
            parent (Optional[QWidget]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self._days_cache: list[dict[str, Any]] = []
        self._selected_day: Optional[dict[str, Any]] = None
        self._is_loading_entries = False
        self._task_manager = create_task_manager(self)
        self._build_ui()
        self._apply_preset("month")

    def shutdown(self) -> None:
        """Esegue l'operazione di arresto (`shutdown`) di `BreakfastHistoryWidget`."""
        self._task_manager.shutdown()

    def _source_label(self, raw: str) -> str:
        """Esegue l'operazione di sorgente etichetta (`_source_label`) di `BreakfastHistoryWidget`.

        Args:
            raw (str): Dato grezzo non ancora parsato o normalizzato.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        clean = str(raw or "").strip().lower()
        return _SOURCE_LABELS.get(clean, raw or "-")

    def _build_ui(self) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `BreakfastHistoryWidget`."""
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 8, 6, 6)
        root.setSpacing(8)

        # 1. Period Filter Bar
        filter_row = QHBoxLayout()
        filter_row.setSpacing(8)

        filter_row.addWidget(QLabel(self.tr("Periodo:")))
        self.preset_combo = QComboBox()
        self.preset_combo.addItem(self.tr("Oggi"), "today")
        self.preset_combo.addItem(self.tr("Settimana Corrente"), "week")
        self.preset_combo.addItem(self.tr("Mese Corrente"), "month")
        self.preset_combo.addItem(self.tr("Ultimi 30 Giorni"), "last30")
        self.preset_combo.addItem(self.tr("Tutto lo Storico"), "all")
        self.preset_combo.addItem(self.tr("Intervallo Personalizzato"), "custom")
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        filter_row.addWidget(self.preset_combo)

        filter_row.addWidget(QLabel(self.tr("Dal:")))
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("dd/MM/yyyy")
        filter_row.addWidget(self.start_date_edit)

        filter_row.addWidget(QLabel(self.tr("Al:")))
        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("dd/MM/yyyy")
        filter_row.addWidget(self.end_date_edit)

        self.refresh_btn = QPushButton(self.tr("🔄 Aggiorna"))
        apply_button_style(self.refresh_btn, "#2563eb", padding_v=5, padding_h=12, radius=4)
        self.refresh_btn.clicked.connect(self.refresh_data)
        filter_row.addWidget(self.refresh_btn)

        filter_row.addStretch(1)

        self.import_excel_btn = QPushButton(self.tr("📥 Importa da Excel (.xlsx)..."))
        apply_button_style(self.import_excel_btn, "#0d9488", padding_v=5, padding_h=12, radius=4)
        self.import_excel_btn.clicked.connect(self._on_import_from_excel)
        filter_row.addWidget(self.import_excel_btn)

        root.addLayout(filter_row)

        # 2. Period KPI Summary Banner
        kpi_frame = QFrame()
        kpi_frame.setStyleSheet(
            "QFrame { background-color: #f8fafc; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px; }"
        )
        kpi_layout = QHBoxLayout(kpi_frame)
        kpi_layout.setContentsMargins(10, 4, 10, 4)
        kpi_layout.setSpacing(16)

        self.lbl_kpi_days = QLabel(self.tr("Giorni: <b>0</b>"))
        self.lbl_kpi_rooms = QLabel(self.tr("Camere: <b>0</b>"))
        self.lbl_kpi_pax = QLabel(self.tr("Pax: <b>0</b>"))
        self.lbl_kpi_box = QLabel(self.tr("BOX: <b>0</b>"))
        self.lbl_kpi_rs = QLabel(self.tr("R.S.: <b>0</b>"))
        self.lbl_kpi_cost = QLabel(self.tr("Incasso Periodo: <b style='color:#059669;'>€ 0.00</b>"))
        self.lbl_kpi_avg = QLabel(self.tr("Media/gg: <b>0.0 pax</b>"))

        for lbl in (
            self.lbl_kpi_days,
            self.lbl_kpi_rooms,
            self.lbl_kpi_pax,
            self.lbl_kpi_box,
            self.lbl_kpi_rs,
            self.lbl_kpi_cost,
            self.lbl_kpi_avg,
        ):
            kpi_layout.addWidget(lbl)
        kpi_layout.addStretch(1)
        root.addWidget(kpi_frame)

        # 3. Master-Detail Vertical Splitter
        splitter = QSplitter(Qt.Orientation.Vertical)

        # Top: Days Summary Table
        days_container = QWidget()
        days_v = QVBoxLayout(days_container)
        days_v.setContentsMargins(0, 0, 0, 0)
        days_v.setSpacing(4)

        days_hdr = QLabel(self.tr("<b>Registro Giornaliero (seleziona un giorno per visualizzare o modificare le camere)</b>"))
        days_hdr.setStyleSheet("color: #1e293b; font-size: 11px;")
        days_v.addWidget(days_hdr)

        self.days_table = QTableWidget(0, 11)
        self.days_table.setHorizontalHeaderLabels(
            [
                self.tr("Data"),
                self.tr("Giorno"),
                self.tr("Camere"),
                self.tr("Pax"),
                self.tr("Adulti"),
                self.tr("Bambini"),
                self.tr("BOX"),
                self.tr("R.S."),
                self.tr("Totale (€)"),
                self.tr("Origine"),
                self.tr("Ultimo Agg."),
            ]
        )
        self.days_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.days_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.days_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.days_table.setAlternatingRowColors(True)
        self.days_table.verticalHeader().setVisible(False)
        d_hdr = self.days_table.horizontalHeader()
        for col in range(10):
            d_hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        d_hdr.setSectionResizeMode(10, QHeaderView.ResizeMode.Stretch)
        self.days_table.itemSelectionChanged.connect(self._on_day_selection_changed)
        days_v.addWidget(self.days_table, 1)
        splitter.addWidget(days_container)

        # Bottom: Day Detail Room Entries Table + Inline Editing Controls
        detail_container = QWidget()
        detail_v = QVBoxLayout(detail_container)
        detail_v.setContentsMargins(0, 4, 0, 0)
        detail_v.setSpacing(6)

        detail_hdr_row = QHBoxLayout()
        self.detail_title_lbl = QLabel(self.tr("<b>Dettaglio Giorno:</b> seleziona una data sopra"))
        self.detail_title_lbl.setStyleSheet("color: #0f172a; font-size: 12px;")
        detail_hdr_row.addWidget(self.detail_title_lbl, 1)

        self.detail_totals_lbl = QLabel("")
        self.detail_totals_lbl.setStyleSheet("color: #0369a1; font-weight: bold; font-size: 11px;")
        detail_hdr_row.addWidget(self.detail_totals_lbl)
        detail_v.addLayout(detail_hdr_row)

        self.entries_table = QTableWidget(0, 12)
        self.entries_table.setHorizontalHeaderLabels(
            [
                self.tr("Camera"),
                self.tr("Ospite / Prenotante"),
                self.tr("Trattamento"),
                self.tr("Adulti"),
                self.tr("Bambini"),
                self.tr("Box"),
                self.tr("Free"),
                self.tr("R.S."),
                self.tr("Tot. Pax"),
                self.tr("Tot. Costo (€)"),
                self.tr("Origine"),
                self.tr("Note"),
            ]
        )
        self.entries_table.setAlternatingRowColors(True)
        self.entries_table.verticalHeader().setVisible(False)
        e_hdr = self.entries_table.horizontalHeader()
        e_hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        e_hdr.setStretchLastSection(True)
        for col, width in (
            (0, 68),
            (1, 155),
            (2, 130),
            (3, 72),
            (4, 72),
            (5, 70),
            (6, 70),
            (7, 145),
            (8, 66),
            (9, 96),
            (10, 110),
        ):
            self.entries_table.setColumnWidth(col, width)
        detail_v.addWidget(self.entries_table, 1)

        # Editing & Re-Sync Action Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        self.add_extra_btn = QPushButton(self.tr("+ Aggiungi Extra / Room-Only"))
        self.add_extra_btn.clicked.connect(
            lambda _checked=False: self._add_manual_entry_row(is_room_service=False)
        )
        btn_row.addWidget(self.add_extra_btn)

        self.add_rs_btn = QPushButton(self.tr("+ Aggiungi Room Service (R.S.)"))
        self.add_rs_btn.clicked.connect(
            lambda _checked=False: self._add_manual_entry_row(is_room_service=True)
        )
        btn_row.addWidget(self.add_rs_btn)

        self.remove_row_btn = QPushButton(self.tr("🗑️ Rimuovi Riga"))
        self.remove_row_btn.clicked.connect(self._remove_selected_entry_row)
        btn_row.addWidget(self.remove_row_btn)

        btn_row.addStretch(1)

        self.save_db_btn = QPushButton(self.tr("💾 Salva Modifiche DB"))
        apply_button_style(self.save_db_btn, "#0284c7", padding_v=6, padding_h=14, radius=4)
        self.save_db_btn.clicked.connect(
            lambda _checked=False: self._save_selected_day(sync_excel=False)
        )
        btn_row.addWidget(self.save_db_btn)

        self.save_and_sync_excel_btn = QPushButton(self.tr("📊 Salva & Ri-sincronizza su Excel"))
        apply_button_style(self.save_and_sync_excel_btn, "#059669", padding_v=6, padding_h=14, radius=4)
        self.save_and_sync_excel_btn.clicked.connect(
            lambda _checked=False: self._save_selected_day(sync_excel=True)
        )
        btn_row.addWidget(self.save_and_sync_excel_btn)

        detail_v.addLayout(btn_row)
        splitter.addWidget(detail_container)
        splitter.setSizes([240, 320])
        root.addWidget(splitter, 1)

        self._set_detail_controls_enabled(False)

    def _set_detail_controls_enabled(self, enabled: bool) -> None:
        """Imposta e aggiorna dettaglio controlli abilitato (`_set_detail_controls_enabled`) di `BreakfastHistoryWidget`.

        Args:
            enabled (bool): Parametro relativo a abilitato (`enabled`).
        """
        for w in (
            self.add_extra_btn,
            self.add_rs_btn,
            self.remove_row_btn,
            self.save_db_btn,
            self.save_and_sync_excel_btn,
        ):
            w.setEnabled(enabled)

    def _apply_preset(self, preset: str) -> None:
        """Esegue la procedura di preset (`_apply_preset`) di `BreakfastHistoryWidget`.

        Args:
            preset (str): Parametro relativo a preset (`preset`).
        """
        today = date.today()
        idx = self.preset_combo.findData(preset)
        if idx >= 0:
            self.preset_combo.blockSignals(True)
            self.preset_combo.setCurrentIndex(idx)
            self.preset_combo.blockSignals(False)

        if preset == "today":
            s_d, e_d = today, today
        elif preset == "week":
            s_d = today - timedelta(days=today.weekday())
            e_d = s_d + timedelta(days=6)
        elif preset == "month":
            s_d = today.replace(day=1)
            next_month = (s_d.replace(day=28) + timedelta(days=4)).replace(day=1)
            e_d = next_month - timedelta(days=1)
        elif preset == "last30":
            s_d = today - timedelta(days=30)
            e_d = today + timedelta(days=1)
        elif preset == "all":
            s_d = date(2020, 1, 1)
            e_d = today + timedelta(days=365)
        else:
            return

        self.start_date_edit.setDate(QDate(s_d.year, s_d.month, s_d.day))
        self.end_date_edit.setDate(QDate(e_d.year, e_d.month, e_d.day))

    def _on_preset_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a preset modificato (`_on_preset_changed`) di `BreakfastHistoryWidget`.
        """
        preset = str(self.preset_combo.currentData() or "custom")
        if preset != "custom":
            self._apply_preset(preset)
            self.refresh_data()

    def _get_filter_dates(self) -> tuple[Optional[date], Optional[date]]:
        """Recupera e restituisce filtro date (`_get_filter_dates`) di `BreakfastHistoryWidget`.

        Returns:
            tuple[Optional[date], Optional[date]]: Collezione degli elementi estratti o elaborati.
        """
        preset = str(self.preset_combo.currentData() or "custom")
        if preset == "all":
            return None, None
        qs = self.start_date_edit.date()
        qe = self.end_date_edit.date()
        return date(qs.year(), qs.month(), qs.day()), date(qe.year(), qe.month(), qe.day())

    def _run_history_task(self, key: str, work_fn, on_done) -> None:
        """Esegue la procedura di cronologia task asincrono / schedulato (`_run_history_task`) di `BreakfastHistoryWidget`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            work_fn: Funzione callable o callback per work funzione (`work_fn`).
            on_done: Parametro relativo a su done (`on_done`).
        """
        if not self._run_async:
            on_done(work_fn())
            return
        self._task_manager.start(
            key,
            work_fn,
            on_result=on_done,
            error_fallback=lambda exc: {"__error__": exc},
        )

    def refresh_data(self, *, select_service_date: Optional[str] = None) -> None:
        """Aggiorna e sincronizza dati (`refresh_data`) di `BreakfastHistoryWidget`.

        Args:
            select_service_date (Optional[str]): Data o timestamp di riferimento per selezione servizio data (`select_service_date`).
        """
        start_d, end_d = self._get_filter_dates()
        prev_selected = select_service_date or (
            str(self._selected_day.get("service_date") or "") if self._selected_day else None
        )

        def _work():
            """Esegue l'operazione di work (`_work`) di `BreakfastHistoryWidget`.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            client = get_core_service_client()
            return client.list_breakfast_ledger_range(
                start_date=start_d,
                end_date=end_d,
                limit=500,
                include_entries=False,
            )

        def _apply(res: Any) -> None:
            """Esegue l'operazione di applicazione (`_apply`) di `BreakfastHistoryWidget`.

            Args:
                res (Any): Oggetto risultato restituito dall'operazione precedente.
            """
            if isinstance(res, dict) and "__error__" in res:
                exc = res["__error__"]
                logger.warning("Failed to load breakfast ledger range: %s", exc)
                QMessageBox.warning(
                    self,
                    self.tr("Errore Storico Colazioni"),
                    self.tr("Impossibile caricare il registro colazioni dal database:\n{err}").format(err=exc),
                )
                return

            days = list(res.get("days") or [])
            totals = dict(res.get("totals") or {})
            self._days_cache = days

            self.lbl_kpi_days.setText(self.tr("Giorni: <b>{n}</b>").format(n=int(totals.get("days_count") or 0)))
            self.lbl_kpi_rooms.setText(self.tr("Camere: <b>{n}</b>").format(n=int(totals.get("total_rooms") or 0)))
            self.lbl_kpi_pax.setText(self.tr("Pax: <b>{n}</b>").format(n=int(totals.get("total_pax") or 0)))
            self.lbl_kpi_box.setText(self.tr("BOX: <b>{n}</b>").format(n=int(totals.get("total_box") or 0)))
            self.lbl_kpi_rs.setText(self.tr("R.S.: <b>{n}</b>").format(n=int(totals.get("total_rs_rooms") or 0)))
            self.lbl_kpi_cost.setText(
                self.tr("Incasso Periodo: <b style='color:#059669;'>€ {c:.2f}</b>").format(
                    c=float(totals.get("total_cost") or 0.0)
                )
            )
            self.lbl_kpi_avg.setText(
                self.tr("Media/gg: <b>{p:.1f} pax</b> (€ {c:.2f})").format(
                    p=float(totals.get("avg_pax_per_day") or 0.0),
                    c=float(totals.get("avg_cost_per_day") or 0.0),
                )
            )

            self.days_table.blockSignals(True)
            self.days_table.setRowCount(len(days))
            row_to_select = -1
            for idx, d in enumerate(days):
                s_iso = str(d.get("service_date") or "")
                try:
                    y, m, dd = s_iso.split("-")
                    disp_date = f"{dd}/{m}/{y}"
                except Exception:
                    disp_date = s_iso
                upd = str(d.get("updated_at") or "").replace("T", " ")[:16]
                vals = (
                    disp_date,
                    str(d.get("weekday") or ""),
                    str(int(d.get("total_rooms") or 0)),
                    str(int(d.get("total_pax") or 0)),
                    str(int(d.get("total_adults") or 0)),
                    str(int(d.get("total_children") or 0)),
                    str(int(d.get("total_box") or 0)),
                    str(int(d.get("total_rs_rooms") or 0)),
                    f"{float(d.get('total_cost') or 0.0):.2f}",
                    self._source_label(str(d.get("source") or "")),
                    upd,
                )
                for col, txt in enumerate(vals):
                    item = QTableWidgetItem(txt)
                    if col == 0:
                        item.setData(Qt.ItemDataRole.UserRole, s_iso)
                        item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                    if col in (2, 3, 4, 5, 6, 7):
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    elif col == 8:
                        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                        item.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                        item.setForeground(QColor("#047857"))
                    self.days_table.setItem(idx, col, item)
                if prev_selected and s_iso == prev_selected:
                    row_to_select = idx
            self.days_table.blockSignals(False)

            if days:
                target_row = row_to_select if row_to_select >= 0 else 0
                self.days_table.selectRow(target_row)
                self._load_day_detail(str(days[target_row].get("service_date") or ""))
            else:
                self._selected_day = None
                self.entries_table.setRowCount(0)
                self.detail_title_lbl.setText(self.tr("<b>Dettaglio Giorno:</b> nessun dato registrato nel periodo"))
                self.detail_totals_lbl.setText("")
                self._set_detail_controls_enabled(False)

        if not self._run_async:
            try:
                res = _work()
            except Exception as exc:
                res = {"__error__": exc}
            _apply(res)
            return
        self._run_history_task("refresh_data", _work, _apply)

    def _on_day_selection_changed(self) -> None:
        """Gestisce l'evento o il callback relativo a giorno selezione modificato (`_on_day_selection_changed`) di `BreakfastHistoryWidget`.
        """
        rows = self.days_table.selectionModel().selectedRows()
        if not rows:
            return
        idx = rows[0].row()
        item = self.days_table.item(idx, 0)
        if item is None:
            return
        s_iso = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if s_iso:
            self._load_day_detail(s_iso)

    def _load_day_detail(self, service_date_iso: str) -> None:
        """Carica e inizializza giorno dettaglio (`_load_day_detail`) di `BreakfastHistoryWidget`.

        Args:
            service_date_iso (str): Parametro relativo a servizio data ISO (`service_date_iso`).
        """
        try:
            y, m, d = service_date_iso.split("-")
            s_date = date(int(y), int(m), int(d))
            client = get_core_service_client()
            day_data = client.get_breakfast_ledger_day(s_date)
        except Exception as exc:
            logger.warning("Failed to load breakfast day detail %s: %s", service_date_iso, exc)
            return
        if not day_data:
            return

        self._selected_day = day_data
        ap = float(day_data.get("adult_price") or get_breakfast_adult_price())
        cp = float(day_data.get("child_price") or get_breakfast_child_price())
        bp = float(day_data.get("box_price") or get_breakfast_box_price())
        rsp = float(
            day_data.get("room_service_price")
            if day_data.get("room_service_price") is not None
            else get_breakfast_room_service_price()
        )
        self.detail_title_lbl.setText(
            self.tr(
                "<b>Dettaglio Giorno:</b> {wd} {dt}  —  Tariffe: Adulto € {ap:.2f} | Bambino € {cp:.2f} | BOX € {bp:.2f} | R.S. € {rsp:.2f}"
            ).format(
                wd=day_data.get("weekday") or "",
                dt=s_date.strftime("%d/%m/%Y"),
                ap=ap,
                cp=cp,
                bp=bp,
                rsp=rsp,
            )
        )

        self._is_loading_entries = True
        try:
            self.entries_table.setRowCount(0)
            for entry in self._merge_day_entries_for_editor(day_data.get("entries") or [], default_rs_price=rsp):
                self._append_entry_row(entry)
        finally:
            self._is_loading_entries = False
        self._set_detail_controls_enabled(True)
        self._recalculate_detail_totals()

    @staticmethod
    def _merge_day_entries_for_editor(
        raw_entries: list[dict[str, Any]],
        *,
        default_rs_price: float,
    ) -> list[dict[str, Any]]:
        """Accorpa in una singola riga camera eventuali coppie `(colazione + Room Service)` per l'editor storico (`_merge_day_entries_for_editor`).

        Preserva invariati gli eventuali Room Service autonomi (`0` pax) la cui camera non compare tra
        le righe colazione ordinarie.

        Args:
            raw_entries (list[dict[str, Any]]): Voci grezze del registro DB per la giornata selezionata.
            default_rs_price (float): Tariffa predefinita del Room Service per la giornata.

        Returns:
            list[dict[str, Any]]: Elenco normalizzato di righe pronte per la tabella editor dello Storico DB.
        """
        merged: list[dict[str, Any]] = []
        reg_index_by_room: dict[str, int] = {}

        for raw in raw_entries:
            if not raw.get("is_room_service"):
                item = dict(raw)
                item["_rs_active"] = False
                item["_rs_price"] = round(max(0.0, float(default_rs_price)), 2)
                rk = normalize_breakfast_room_key(item.get("room_number"))
                if rk and rk not in reg_index_by_room:
                    reg_index_by_room[rk] = len(merged)
                merged.append(item)

        for raw in raw_entries:
            if not raw.get("is_room_service"):
                continue
            rk = normalize_breakfast_room_key(raw.get("room_number"))
            rs_cost = round(max(0.0, float(raw.get("total_cost") if raw.get("total_cost") is not None else default_rs_price)), 2)
            if rk and rk in reg_index_by_room and not merged[reg_index_by_room[rk]].get("_rs_active"):
                target = merged[reg_index_by_room[rk]]
                target["_rs_active"] = True
                target["_rs_price"] = rs_cost
                target["_rs_orig_entry"] = dict(raw)
                target["total_cost"] = round(float(target.get("total_cost") or 0.0) + rs_cost, 2)
            else:
                item = dict(raw)
                item["_rs_active"] = True
                item["_rs_price"] = rs_cost
                merged.append(item)

        return merged

    def _active_tariffs(self) -> tuple[float, float, float, float]:
        """Esegue l'operazione di attivo tariffs (`_active_tariffs`) di `BreakfastHistoryWidget`.

        Returns:
            tuple[float, float, float, float]: Collezione degli elementi estratti o elaborati.
        """
        if self._selected_day:
            rsp_raw = self._selected_day.get("room_service_price")
            return (
                float(self._selected_day.get("adult_price") or get_breakfast_adult_price()),
                float(self._selected_day.get("child_price") or get_breakfast_child_price()),
                float(self._selected_day.get("box_price") or get_breakfast_box_price()),
                float(rsp_raw if rsp_raw is not None else get_breakfast_room_service_price()),
            )
        return (
            get_breakfast_adult_price(),
            get_breakfast_child_price(),
            get_breakfast_box_price(),
            get_breakfast_room_service_price(),
        )

    def _append_entry_row(self, entry: dict[str, Any]) -> None:
        """Esegue l'operazione di accodamento voce riga (`_append_entry_row`) di `BreakfastHistoryWidget`.

        Args:
            entry (dict[str, Any]): Parametro relativo a voce (`entry`).
        """
        row_idx = self.entries_table.rowCount()
        self.entries_table.insertRow(row_idx)

        it_room = QTableWidgetItem(str(entry.get("room_number") or ""))
        it_room.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        it_room.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        it_room.setData(Qt.ItemDataRole.UserRole, dict(entry))
        self.entries_table.setItem(row_idx, 0, it_room)

        guest_disp = str(entry.get("guest_names") or entry.get("booker_name") or "").strip()
        self.entries_table.setItem(row_idx, 1, QTableWidgetItem(guest_disp))
        self.entries_table.setItem(
            row_idx,
            2,
            QTableWidgetItem(str(entry.get("board_name") or ("Room Service" if entry.get("is_room_service") else "Camera e Colazione"))),
        )

        sp_a = QSpinBox()
        sp_a.setRange(0, 30)
        sp_a.setValue(int(entry.get("adults_normal") or 0))
        sp_a.valueChanged.connect(lambda _val=0, w=sp_a: self._on_entry_widget_changed(w))
        self.entries_table.setCellWidget(row_idx, 3, sp_a)

        sp_c = QSpinBox()
        sp_c.setRange(0, 30)
        sp_c.setValue(int(entry.get("children_normal") or 0))
        sp_c.valueChanged.connect(lambda _val=0, w=sp_c: self._on_entry_widget_changed(w))
        self.entries_table.setCellWidget(row_idx, 4, sp_c)

        sp_b = QSpinBox()
        sp_b.setRange(0, 30)
        sp_b.setValue(int(entry.get("box_count") or 0))
        sp_b.valueChanged.connect(lambda _val=0, w=sp_b: self._on_entry_widget_changed(w))
        self.entries_table.setCellWidget(row_idx, 5, sp_b)

        sp_f = QSpinBox()
        sp_f.setRange(0, 30)
        sp_f.setValue(int(entry.get("free_count") or 0))
        sp_f.valueChanged.connect(lambda _val=0, w=sp_f: self._on_entry_widget_changed(w))
        self.entries_table.setCellWidget(row_idx, 6, sp_f)

        _ap, _cp, _bp, default_rsp = self._active_tariffs()
        rs_checked = bool(entry.get("_rs_active", entry.get("is_room_service", False)))
        raw_rs_price = entry.get("_rs_price")
        if raw_rs_price is None:
            raw_rs_price = entry.get("total_cost") if entry.get("is_room_service") else default_rsp
        init_rs_price = round(max(0.0, float(raw_rs_price if raw_rs_price is not None else default_rsp)), 2)
        if init_rs_price <= 0.0 and not rs_checked:
            init_rs_price = round(max(0.0, float(default_rsp)), 2)

        rs_wrap = QWidget()
        rs_wrap.setStyleSheet("background: transparent;")
        rs_lay = QHBoxLayout(rs_wrap)
        rs_lay.setContentsMargins(4, 1, 4, 1)
        rs_lay.setSpacing(4)

        chk_rs = QCheckBox()
        chk_rs.setEnabled(True)
        chk_rs.setChecked(rs_checked)
        chk_rs.setToolTip(
            self.tr("Attiva o disattiva il supplemento Room Service per questa camera (modificabile anche su date passate).")
        )

        sp_rs = QDoubleSpinBox()
        sp_rs.setRange(0.0, 1000.0)
        sp_rs.setDecimals(2)
        sp_rs.setPrefix("€ ")
        sp_rs.setValue(init_rs_price)
        sp_rs.setEnabled(rs_checked)

        rs_lay.addWidget(chk_rs)
        rs_lay.addWidget(sp_rs, 1)
        rs_wrap._checkbox = chk_rs  # type: ignore[attr-defined]
        rs_wrap._price_spin = sp_rs  # type: ignore[attr-defined]
        chk_rs.stateChanged.connect(
            lambda _st=0, w=rs_wrap: self._on_entry_widget_changed(w, rs_toggled=True)
        )
        sp_rs.valueChanged.connect(
            lambda _val=0.0, w=rs_wrap: self._on_entry_widget_changed(w, rs_price_changed=True)
        )
        self.entries_table.setCellWidget(row_idx, 7, rs_wrap)

        a_init = int(entry.get("adults_normal") or 0)
        c_init = int(entry.get("children_normal") or 0)
        b_init = int(entry.get("box_count") or 0)
        f_init = int(entry.get("free_count") or 0)
        init_pax = a_init + c_init + b_init + f_init
        it_pax = QTableWidgetItem(str(init_pax if init_pax > 0 else int(entry.get("total_pax") or 0)))
        it_pax.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        it_pax.setFlags(it_pax.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.entries_table.setItem(row_idx, 8, it_pax)

        sp_cost = QDoubleSpinBox()
        sp_cost.setRange(0.0, 9999.99)
        sp_cost.setDecimals(2)
        sp_cost.setPrefix("€ ")
        sp_cost.setValue(float(entry.get("total_cost") or 0.0))
        sp_cost.valueChanged.connect(lambda _val=0.0: self._recalculate_detail_totals())
        self.entries_table.setCellWidget(row_idx, 9, sp_cost)

        src_raw = str(entry.get("entry_source") or "pms")
        it_src = QTableWidgetItem(self._source_label(src_raw))
        it_src.setData(Qt.ItemDataRole.UserRole, src_raw)
        it_src.setFlags(it_src.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.entries_table.setItem(row_idx, 10, it_src)

        self.entries_table.setItem(row_idx, 11, QTableWidgetItem(str(entry.get("meal_note") or "")))

    def _resolve_entry_widget_row(self, widget: QWidget) -> int:
        """Individua e risolve voce widget grafico riga (`_resolve_entry_widget_row`) di `BreakfastHistoryWidget`.

        Args:
            widget (QWidget): Parametro relativo a widget grafico (`widget`).

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        for r in range(self.entries_table.rowCount()):
            for c in (3, 4, 5, 6, 7, 9):
                if self.entries_table.cellWidget(r, c) is widget:
                    return r
        return -1

    def _on_entry_widget_changed(
        self,
        widget: QWidget,
        *,
        rs_toggled: bool = False,
        rs_price_changed: bool = False,
    ) -> None:
        """Gestisce l'evento o il callback relativo a voce widget grafico modificato (`_on_entry_widget_changed`) di `BreakfastHistoryWidget`.

        Args:
            widget (QWidget): Parametro relativo a widget grafico (`widget`).
            rs_toggled (bool): Parametro relativo a Room Service toggled (`rs_toggled`).
            rs_price_changed (bool): `True` se è cambiata la tariffa R.S. della singola riga.
        """
        if self._is_loading_entries:
            return
        row = self._resolve_entry_widget_row(widget)
        if row >= 0:
            self._on_entry_row_changed(row, rs_toggled=rs_toggled, rs_price_changed=rs_price_changed)

    def _row_rs_widgets(self, row: int) -> tuple[Optional[QCheckBox], Optional[QDoubleSpinBox]]:
        """Restituisce la coppia `(checkbox, spinbox_prezzo)` del Room Service per una riga (`_row_rs_widgets`).

        Args:
            row (int): Indice della riga nella tabella di dettaglio.

        Returns:
            tuple[Optional[QCheckBox], Optional[QDoubleSpinBox]]: Checkbox e spinbox tariffa R.S. della riga.
        """
        wrap = self.entries_table.cellWidget(row, 7)
        if wrap is not None:
            return getattr(wrap, "_checkbox", None), getattr(wrap, "_price_spin", None)
        return None, None

    def _row_rs_checkbox(self, row: int) -> Optional[QCheckBox]:
        """Esegue l'operazione di riga Room Service casella di spunta (`_row_rs_checkbox`) di `BreakfastHistoryWidget`.

        Args:
            row (int): Riga dati (modello ORM, dizionario o elemento di tabella).

        Returns:
            Optional[QCheckBox]: Istanza di `Optional[QCheckBox]` risultante dall'esecuzione.
        """
        chk, _sp = self._row_rs_widgets(row)
        return chk

    def _on_entry_row_changed(
        self,
        row: int,
        *,
        rs_toggled: bool = False,
        rs_price_changed: bool = False,
    ) -> None:
        """Gestisce l'evento o il callback relativo a voce riga modificato (`_on_entry_row_changed`) di `BreakfastHistoryWidget`.

        Args:
            row (int): Riga dati (modello ORM, dizionario o elemento di tabella).
            rs_toggled (bool): Parametro relativo a Room Service toggled (`rs_toggled`).
            rs_price_changed (bool): `True` se è stata modificata la tariffa Room Service della riga.
        """
        if self._is_loading_entries:
            return
        sp_a = self.entries_table.cellWidget(row, 3)
        sp_c = self.entries_table.cellWidget(row, 4)
        sp_b = self.entries_table.cellWidget(row, 5)
        sp_f = self.entries_table.cellWidget(row, 6)
        chk_rs, sp_rs = self._row_rs_widgets(row)
        sp_cost = self.entries_table.cellWidget(row, 9)

        a = sp_a.value() if isinstance(sp_a, QSpinBox) else 0
        c = sp_c.value() if isinstance(sp_c, QSpinBox) else 0
        b = sp_b.value() if isinstance(sp_b, QSpinBox) else 0
        f = sp_f.value() if isinstance(sp_f, QSpinBox) else 0
        is_rs = chk_rs.isChecked() if isinstance(chk_rs, QCheckBox) else False
        tot_pax = a + c + b + f

        ap, cp, bp, rsp = self._active_tariffs()
        if isinstance(sp_rs, QDoubleSpinBox):
            sp_rs.setEnabled(is_rs)
            if is_rs and rs_toggled and sp_rs.value() <= 0.0:
                sp_rs.blockSignals(True)
                sp_rs.setValue(round(float(rsp), 2))
                sp_rs.blockSignals(False)
        rs_val = round(float(sp_rs.value()), 2) if (is_rs and isinstance(sp_rs, QDoubleSpinBox)) else 0.0

        it_pax = self.entries_table.item(row, 8)
        if it_pax:
            it_pax.setText(str(tot_pax))

        if isinstance(sp_cost, QDoubleSpinBox):
            base_bf_cost = round(a * ap + c * cp + b * bp, 2)
            sp_cost.blockSignals(True)
            sp_cost.setValue(round(base_bf_cost + rs_val, 2))
            sp_cost.blockSignals(False)

        self._recalculate_detail_totals()

    def _recalculate_detail_totals(self) -> None:
        """Esegue l'operazione di ricalcolo dettaglio totali (`_recalculate_detail_totals`) di `BreakfastHistoryWidget`.
        """
        if self._is_loading_entries:
            return
        reg_rooms = 0
        rs_rooms = 0
        tot_pax = 0
        tot_cost = 0.0
        for r in range(self.entries_table.rowCount()):
            chk_rs = self._row_rs_checkbox(r)
            is_rs = chk_rs.isChecked() if isinstance(chk_rs, QCheckBox) else False
            sp_cost = self.entries_table.cellWidget(r, 9)
            cost_val = sp_cost.value() if isinstance(sp_cost, QDoubleSpinBox) else 0.0
            it_pax = self.entries_table.item(r, 8)
            pax_val = int(it_pax.text()) if (it_pax and it_pax.text().isdigit()) else 0
            tot_cost += cost_val
            if pax_val > 0:
                reg_rooms += 1
                tot_pax += pax_val
                if is_rs:
                    rs_rooms += 1
            elif is_rs:
                rs_rooms += 1
            else:
                reg_rooms += 1
        self.detail_totals_lbl.setText(
            self.tr("Camere: {rm} | R.S.: {rs} | Pax: {px} | Totale: € {c:.2f}").format(
                rm=reg_rooms,
                rs=rs_rooms,
                px=tot_pax,
                c=tot_cost,
            )
        )

    def _add_manual_entry_row(self, *, is_room_service: bool) -> None:
        """Esegue l'operazione di aggiunta manuale voce riga (`_add_manual_entry_row`) di `BreakfastHistoryWidget`.

        Args:
            is_room_service (bool): Flag booleano di controllo per verifica camera servizio (`is_room_service`).
        """
        if not self._selected_day:
            return
        ap, _, _, rsp = self._active_tariffs()
        entry = {
            "room_number": "",
            "booker_name": "",
            "guest_names": "",
            "board_name": "Room Service" if is_room_service else "Extra Mattina",
            "adults_normal": 0 if is_room_service else 1,
            "children_normal": 0,
            "box_count": 0,
            "free_count": 0,
            "infants_count": 0,
            "is_room_service": is_room_service,
            "_rs_active": is_room_service,
            "_rs_price": rsp,
            "total_pax": 0 if is_room_service else 1,
            "total_cost": rsp if is_room_service else ap,
            "entry_source": "manual_extra",
            "meal_note": "",
        }
        self._append_entry_row(entry)
        new_row = self.entries_table.rowCount() - 1
        self.entries_table.setCurrentCell(new_row, 0)
        self.entries_table.editItem(self.entries_table.item(new_row, 0))
        self._recalculate_detail_totals()

    def _remove_selected_entry_row(self) -> None:
        """Rimuove o azzera selezionato voce riga (`_remove_selected_entry_row`) di `BreakfastHistoryWidget`.
        """
        row = self.entries_table.currentRow()
        if row >= 0:
            self.entries_table.removeRow(row)
            self._recalculate_detail_totals()

    def _collect_entries_from_table(self) -> list[dict[str, Any]]:
        """Analizza ed estrae voci da tabella (`_collect_entries_from_table`) di `BreakfastHistoryWidget`.

        Se una camera presenta sia colazioni (`pax > 0`) sia `R.S.` spuntato, emette in modo
        coerente entrambe le voci del registro giornaliero (voce colazione ordinaria + voce
        supplemento Room Service separata) preservando l'integrità dei conteggi pax ed Excel.

        Returns:
            list[dict[str, Any]]: Elenco di dizionari entry pronti per `save_breakfast_ledger_day`.
        """
        _ap, _cp, _bp, default_rsp = self._active_tariffs()
        entries: list[dict[str, Any]] = []
        for r in range(self.entries_table.rowCount()):
            it_room = self.entries_table.item(r, 0)
            rm_num = (it_room.text() if it_room else "").strip()
            if not rm_num:
                continue
            orig = it_room.data(Qt.ItemDataRole.UserRole) if it_room else {}
            orig_d = orig if isinstance(orig, dict) else {}

            guest_txt = (self.entries_table.item(r, 1).text() if self.entries_table.item(r, 1) else "").strip()
            board_txt = (self.entries_table.item(r, 2).text() if self.entries_table.item(r, 2) else "").strip()
            sp_a = self.entries_table.cellWidget(r, 3)
            sp_c = self.entries_table.cellWidget(r, 4)
            sp_b = self.entries_table.cellWidget(r, 5)
            sp_f = self.entries_table.cellWidget(r, 6)
            chk_rs, sp_rs = self._row_rs_widgets(r)
            sp_cost = self.entries_table.cellWidget(r, 9)
            it_src = self.entries_table.item(r, 10)
            note_txt = (self.entries_table.item(r, 11).text() if self.entries_table.item(r, 11) else "").strip()

            a = sp_a.value() if isinstance(sp_a, QSpinBox) else 0
            c = sp_c.value() if isinstance(sp_c, QSpinBox) else 0
            b = sp_b.value() if isinstance(sp_b, QSpinBox) else 0
            f = sp_f.value() if isinstance(sp_f, QSpinBox) else 0
            pax_sum = a + c + b + f
            is_rs = chk_rs.isChecked() if isinstance(chk_rs, QCheckBox) else False
            rs_val = round(max(0.0, float(sp_rs.value())), 2) if isinstance(sp_rs, QDoubleSpinBox) else default_rsp
            cost_val = round(max(0.0, float(sp_cost.value())), 2) if isinstance(sp_cost, QDoubleSpinBox) else 0.0
            src_raw = str(it_src.data(Qt.ItemDataRole.UserRole) or "manual_extra") if it_src else "manual_extra"
            res_id = str(orig_d.get("reservation_id") or "")
            res_code = str(orig_d.get("reservation_code") or "")
            common_meta = {
                "room_number": rm_num,
                "reservation_id": res_id,
                "reservation_code": res_code,
                "booker_name": str(orig_d.get("booker_name") or guest_txt),
                "guest_names": guest_txt,
                "meal_note": note_txt,
                "check_in_date": orig_d.get("check_in_date"),
                "check_out_date": orig_d.get("check_out_date"),
            }

            if pax_sum > 0 and is_rs:
                bf_cost = round(max(0.0, cost_val - rs_val), 2)
                entries.append(
                    {
                        **common_meta,
                        "board_name": board_txt or "Camera e Colazione",
                        "adults_normal": a,
                        "children_normal": c,
                        "box_count": b,
                        "free_count": f,
                        "infants_count": int(orig_d.get("infants_count") or 0),
                        "is_room_service": False,
                        "total_pax": pax_sum,
                        "total_cost": bf_cost,
                        "preserve_explicit_cost": True,
                        "entry_source": src_raw,
                    }
                )
                rs_orig = orig_d.get("_rs_orig_entry") if isinstance(orig_d.get("_rs_orig_entry"), dict) else {}
                rs_src = str(rs_orig.get("entry_source") or ("manual_override" if res_id else "manual_extra"))
                entries.append(
                    {
                        **common_meta,
                        "board_name": "Room Service",
                        "adults_normal": 0,
                        "children_normal": 0,
                        "box_count": 0,
                        "free_count": 0,
                        "infants_count": 0,
                        "is_room_service": True,
                        "pax_display": "R.S.",
                        "total_pax": 0,
                        "total_cost": rs_val,
                        "preserve_explicit_cost": True,
                        "entry_source": rs_src,
                    }
                )
            elif pax_sum == 0 and is_rs:
                entries.append(
                    {
                        **common_meta,
                        "board_name": board_txt or "Room Service",
                        "adults_normal": 0,
                        "children_normal": 0,
                        "box_count": 0,
                        "free_count": 0,
                        "infants_count": 0,
                        "is_room_service": True,
                        "pax_display": "R.S.",
                        "total_pax": 0,
                        "total_cost": cost_val if cost_val > 0.0 else rs_val,
                        "preserve_explicit_cost": True,
                        "entry_source": src_raw,
                    }
                )
            else:
                entries.append(
                    {
                        **common_meta,
                        "board_name": board_txt or "Camera e Colazione",
                        "adults_normal": a,
                        "children_normal": c,
                        "box_count": b,
                        "free_count": f,
                        "infants_count": int(orig_d.get("infants_count") or 0),
                        "is_room_service": False,
                        "total_pax": pax_sum,
                        "total_cost": cost_val,
                        "preserve_explicit_cost": True,
                        "entry_source": src_raw,
                    }
                )
        return entries

    def _save_selected_day(self, *, sync_excel: bool) -> None:
        """Salva in modo persistente selezionato giorno (`_save_selected_day`) di `BreakfastHistoryWidget`.

        Args:
            sync_excel (bool): Parametro relativo a sincronizzazione Excel (`sync_excel`).
        """
        if not self._selected_day:
            return
        s_iso = str(self._selected_day.get("service_date") or "")
        try:
            y, m, d = s_iso.split("-")
            s_date = date(int(y), int(m), int(d))
        except Exception:
            return

        entries = self._collect_entries_from_table()
        ap, cp, bp, rsp = self._active_tariffs()

        def _work() -> dict[str, Any]:
            """Esegue l'operazione di work (`_work`) di `BreakfastHistoryWidget`.

            Returns:
                dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
            """
            client = get_core_service_client()
            return client.save_breakfast_ledger_day(
                s_date,
                entries,
                adult_price=ap,
                child_price=cp,
                box_price=bp,
                room_service_price=rsp,
                source="manual_history_edit",
                sync_excel=sync_excel,
            )

        def _done(res: Any) -> None:
            """Esegue l'operazione di done (`_done`) di `BreakfastHistoryWidget`.

            Args:
                res (Any): Oggetto risultato restituito dall'operazione precedente.
            """
            self._set_detail_controls_enabled(True)
            if isinstance(res, dict) and "__error__" in res:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Salvataggio"),
                    self.tr("Impossibile salvare il giorno nel database:\n{err}").format(err=res["__error__"]),
                )
                return

            self.refresh_data(select_service_date=s_iso)
            if sync_excel:
                if res.get("excel_ok"):
                    QMessageBox.information(
                        self,
                        self.tr("DB & Excel Aggiornati"),
                        self.tr("Modifiche salvate nel database e sincronizzate su Excel:\n{msg}").format(
                            msg=res.get("excel_message") or "OK"
                        ),
                    )
                else:
                    QMessageBox.warning(
                        self,
                        self.tr("DB Salvato — Avviso Excel"),
                        self.tr("Modifiche salvate nel database Firebird, ma l'aggiornamento Excel non è riuscito:\n{msg}").format(
                            msg=res.get("excel_message") or "File aperto o non configurato."
                        ),
                    )
            else:
                QMessageBox.information(
                    self,
                    self.tr("Registro DB Salvato"),
                    self.tr("Giorno {dt} salvato correttamente nel database Firebird.").format(
                        dt=s_date.strftime("%d/%m/%Y")
                    ),
                )

        if not self._run_async:
            try:
                _done(_work())
            except Exception as exc:
                _done({"__error__": exc})
            return

        self._set_detail_controls_enabled(False)
        self._run_history_task("save_day", _work, _done)

    def _prompt_fallback_monday(self, unmapped_sheets: list[str]) -> Optional[date]:
        """Esegue l'operazione di finestra di conferma fallback lunedì (`_prompt_fallback_monday`) di `BreakfastHistoryWidget`.

        Args:
            unmapped_sheets (list[str]): Parametro relativo a unmapped fogli Excel (`unmapped_sheets`).

        Returns:
            Optional[date]: Istanza di `Optional[date]` risultante dall'esecuzione.
        """
        dlg = QDialog(self)
        dlg.setWindowTitle(self.tr("Data Lunedì di Riferimento"))
        lay = QVBoxLayout(dlg)
        lbl = QLabel(
            self.tr(
                "Uno o più fogli ({sheets}) non contengono una data nel titolo.\n"
                "Seleziona il Lunedì della settimana per importarli:"
            ).format(sheets=", ".join(unmapped_sheets))
        )
        lbl.setWordWrap(True)
        lay.addWidget(lbl)

        form = QFormLayout()
        d_edit = QDateEdit()
        d_edit.setCalendarPopup(True)
        d_edit.setDisplayFormat("dd/MM/yyyy")
        today = date.today()
        mon = today - timedelta(days=today.weekday())
        d_edit.setDate(QDate(mon.year, mon.month, mon.day))
        form.addRow(self.tr("Lunedì della settimana:"), d_edit)
        lay.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        lay.addWidget(btns)

        if dlg.exec() == QDialog.DialogCode.Accepted:
            qd = d_edit.date()
            chosen = date(qd.year(), qd.month(), qd.day())
            return chosen - timedelta(days=chosen.weekday())
        return None

    def _prompt_excel_import_options(
        self,
        *,
        default_file: str = "",
        default_date: Optional[date] = None,
    ) -> Optional[tuple[str, Optional[date], bool]]:
        """Mostra il dialogo di scelta file Excel e ambito importazione (singola giornata o tutto il file) (`_prompt_excel_import_options`).

        Args:
            default_file (str): Percorso iniziale del file Excel (precompilato dalle impostazioni se configurato).
            default_date (Optional[date]): Data predefinita per l'importazione di una singola giornata (default: oggi).

        Returns:
            Optional[tuple[str, Optional[date], bool]]: Tupla `(file_path, target_date_or_None, overwrite_existing)`
                oppure `None` se l'operatore annulla.
        """
        dlg = QDialog(self)
        dlg.setWindowTitle(self.tr("Importa Registro Colazioni da Excel (.xlsx)"))
        dlg.setMinimumWidth(520)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)

        intro = QLabel(
            self.tr(
                "Scegli se importare <b>solo una singola giornata</b> (senza modificare gli altri giorni "
                "già presenti nel database) oppure l'intero file Excel settimanale:"
            )
        )
        intro.setWordWrap(True)
        lay.addWidget(intro)

        file_row = QHBoxLayout()
        file_edit = QLineEdit(default_file)
        file_edit.setMaximumWidth(16777215)
        file_edit.setPlaceholderText(self.tr("Percorso file Excel (.xlsx)..."))
        browse_btn = QPushButton(self.tr("Sfoglia..."))

        def _browse() -> None:
            """Apre il selettore file per individuare il file Excel colazioni (`.xlsx`) (`_browse`)."""
            cur = file_edit.text().strip()
            if cur and os.path.isfile(cur):
                start = cur
            else:
                start = os.path.join(app_dir(), "archive", "colazioni")
                if not os.path.isdir(start):
                    start = app_dir()
            picked, _ = QFileDialog.getOpenFileName(
                dlg,
                self.tr("Seleziona File Excel Settimanale Colazioni (.xlsx)"),
                start,
                self.tr("File Excel (*.xlsx);;Tutti i file (*.*)"),
            )
            if picked:
                file_edit.setText(picked)

        browse_btn.clicked.connect(_browse)
        file_row.addWidget(QLabel(self.tr("File Excel:")))
        file_row.addWidget(file_edit, 1)
        file_row.addWidget(browse_btn)
        lay.addLayout(file_row)

        rb_single = QRadioButton(self.tr("Importa solo una giornata specifica:"))
        rb_single.setChecked(True)
        rb_all = QRadioButton(self.tr("Importa tutto il file Excel (tutti i fogli e tutte le giornate)"))

        day_edit = QDateEdit()
        day_edit.setCalendarPopup(True)
        day_edit.setDisplayFormat("dd/MM/yyyy")
        ref_d = default_date or date.today()
        day_edit.setDate(QDate(ref_d.year, ref_d.month, ref_d.day))

        single_row = QHBoxLayout()
        single_row.addWidget(rb_single)
        single_row.addWidget(day_edit)
        single_row.addStretch(1)
        lay.addLayout(single_row)
        lay.addWidget(rb_all)

        rb_single.toggled.connect(lambda checked: day_edit.setEnabled(bool(checked)))

        overwrite_chk = QCheckBox(self.tr("Sovrascrivi nel database se la giornata esiste già"))
        overwrite_chk.setChecked(True)
        lay.addWidget(overwrite_chk)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok_btn = btns.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText(self.tr("Importa"))
            apply_button_style(ok_btn, "#0d9488", padding_v=5, padding_h=14, radius=4)
        cancel_btn = btns.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setText(self.tr("Annulla"))
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        lay.addWidget(btns)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None

        chosen_path = file_edit.text().strip()
        if not chosen_path:
            QMessageBox.warning(
                self,
                self.tr("File Excel Mancante"),
                self.tr("Seleziona prima un file Excel (.xlsx) da importare."),
            )
            return None

        target_d: Optional[date] = None
        if rb_single.isChecked():
            qd = day_edit.date()
            target_d = date(qd.year(), qd.month(), qd.day())
        return chosen_path, target_d, bool(overwrite_chk.isChecked())

    def run_excel_import(
        self,
        chosen: str,
        *,
        target_date: Optional[date] = None,
        overwrite_existing: bool = True,
    ) -> None:
        """Avvia l'importazione da file Excel (singola giornata o intera cartella) nel registro DB (`run_excel_import`).

        Args:
            chosen (str): Percorso del file Excel `.xlsx` da importare.
            target_date (Optional[date]): Data singola da importare, oppure `None` per importare tutti i giorni.
            overwrite_existing (bool): Se `True`, sovrascrive eventuali giornate già presenti nel DB.
        """
        def _import_work(fb_mon: Optional[date] = None) -> dict[str, Any]:
            """Esegue l'operazione di importazione work (`_import_work`) di `BreakfastHistoryWidget`.

            Args:
                fb_mon (Optional[date]): Lunedì di riferimento opzionale per fogli senza data nel titolo.

            Returns:
                dict[str, Any]: Dizionario strutturato con l'esito dell'importazione.
            """
            client = get_core_service_client()
            return client.import_breakfast_ledger_excel(
                chosen,
                fallback_monday=fb_mon,
                overwrite_existing=overwrite_existing,
                target_date=target_date,
            )

        def _finish_import(res: Any, *, prompted: bool = False) -> None:
            """Esegue l'operazione di completamento importazione (`_finish_import`) di `BreakfastHistoryWidget`.

            Args:
                res (Any): Oggetto risultato restituito dall'operazione precedente.
                prompted (bool): `True` se è già stato richiesto il lunedì di fallback.
            """
            if hasattr(self, "import_excel_btn"):
                self.import_excel_btn.setEnabled(True)
            if isinstance(res, dict) and "__error__" in res:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Importazione Excel"),
                    self.tr("Impossibile importare il file Excel:\n{err}").format(err=res["__error__"]),
                )
                return

            unmapped = list(res.get("unmapped_sheets") or [])
            if not prompted and int(res.get("imported_days") or 0) == 0 and unmapped:
                fb_mon = self._prompt_fallback_monday(unmapped)
                if fb_mon is not None:
                    if not self._run_async:
                        try:
                            _finish_import(_import_work(fb_mon), prompted=True)
                        except Exception as exc:
                            _finish_import({"__error__": exc}, prompted=True)
                        return
                    if hasattr(self, "import_excel_btn"):
                        self.import_excel_btn.setEnabled(False)
                    self._run_history_task(
                        "import_excel",
                        lambda: _import_work(fb_mon),
                        lambda r2: _finish_import(r2, prompted=True),
                    )
                    return

            if not res.get("ok"):
                QMessageBox.warning(
                    self,
                    self.tr("Importazione Excel"),
                    str(res.get("error") or self.tr("Nessun dato importato.")),
                )
                return

            imported_dates = list(res.get("imported_dates") or [])
            select_iso = target_date.isoformat() if target_date else (imported_dates[-1] if imported_dates else None)
            if target_date is not None:
                cur_s, cur_e = self._get_filter_dates()
                if (cur_s is not None and target_date < cur_s) or (cur_e is not None and target_date > cur_e):
                    self._apply_preset("all")
            else:
                self._apply_preset("all")

            self.refresh_data(select_service_date=select_iso)
            if target_date is not None:
                if int(res.get("imported_days") or 0) > 0:
                    msg_ok = self.tr(
                        "Importata la giornata del {dt} ({entries} righe) nel database Firebird da:\n{path}"
                    ).format(
                        dt=target_date.strftime("%d/%m/%Y"),
                        entries=int(res.get("imported_entries") or 0),
                        path=os.path.basename(chosen),
                    )
                else:
                    msg_ok = self.tr(
                        "La giornata del {dt} era già presente nel database (nessuna sovrascrittura eseguita)."
                    ).format(dt=target_date.strftime("%d/%m/%Y"))
            else:
                msg_ok = self.tr(
                    "Importati {days} giorni ({entries} righe) nel database Firebird da:\n{path}"
                ).format(
                    days=int(res.get("imported_days") or 0),
                    entries=int(res.get("imported_entries") or 0),
                    path=os.path.basename(chosen),
                )
            QMessageBox.information(self, self.tr("Importazione Completata"), msg_ok)

        if not self._run_async:
            try:
                _finish_import(_import_work())
            except Exception as exc:
                _finish_import({"__error__": exc})
            return

        if hasattr(self, "import_excel_btn"):
            self.import_excel_btn.setEnabled(False)
        self._run_history_task("import_excel", _import_work, _finish_import)

    def _on_import_from_excel(self) -> None:
        """Gestisce l'evento o il callback relativo a importazione da Excel (`_on_import_from_excel`) di `BreakfastHistoryWidget`."""
        cfg_excel = (get_breakfast_excel_path() or "").strip()
        opts = self._prompt_excel_import_options(
            default_file=cfg_excel,
            default_date=date.today(),
        )
        if opts is None:
            return
        chosen, target_d, overwrite_existing = opts
        self.run_excel_import(
            chosen,
            target_date=target_d,
            overwrite_existing=overwrite_existing,
        )
