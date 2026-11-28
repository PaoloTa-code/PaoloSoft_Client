"""Modulo `features/housekeeping/ui/housekeeping_dialog.py` dedicato a Situazione Governante finestra di dialogo (del modulo Situazione Governante)."""
from __future__ import annotations

import os
from datetime import date, timedelta
from typing import Optional

from PyQt6.QtCore import QDate, QTimer, Qt, QUrl
from PyQt6.QtGui import QBrush, QColor, QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client_config import is_http_thin_client
from core.config import app_dir
from core.ui_ports import (
    create_background_task,
    create_email_send_dialog,
    create_messaging_send_dialog,
)


def get_hotel_name(default: str = "") -> str:
    """Restituisce il nome struttura via HTTP su Thin Client o bridge DB locale (`get_hotel_name`).

    Args:
        default (str): Fallback se assente.

    Returns:
        str: Nome struttura alberghiera.
    """
    if is_http_thin_client():
        try:
            from api_sdk.remote_catalogs import CatalogHttpCache

            return str(getattr(CatalogHttpCache.get_system_settings(), "hotel_name", "") or "") or default
        except Exception:
            return default
    from core.db.settings_bridge import get_hotel_name as _db_get_hotel

    return _db_get_hotel(default=default)
from services.whatsapp import WhatsAppProvider

from features.housekeeping import (
    HousekeepingReport,
    HousekeepingRoomRow,
    fetch_housekeeping_report,
)
from features.housekeeping.config import (
    get_housekeeping_default_export_dir,
    get_housekeeping_include_maintenance,
)
from features.housekeeping.pdf_export import (
    format_italian_date,
)
from features.housekeeping.report_runner import HousekeepingReportRunner
from features.housekeeping.ui.housekeeping_presenter import (
    COL_DATES as _COL_DATES,
    COL_NOTE as _COL_NOTE,
    COL_PAX as _COL_PAX,
    COL_ROOM as _COL_ROOM,
    COL_STATUS as _COL_STATUS,
    COL_TYPE as _COL_TYPE,
    FILTER_ALL as _FILTER_ALL,
    FILTER_ARRIVO as _FILTER_ARRIVO,
    FILTER_FERMATA as _FILTER_FERMATA,
    FILTER_MAINT as _FILTER_MAINT,
    FILTER_PARTENZA as _FILTER_PARTENZA,
    FILTER_PARTENZA_ARRIVO as _FILTER_PARTENZA_ARRIVO,
    build_summary_metrics,
    filter_and_search_rows,
    filter_maintenance_rows,
    make_readonly_cell,
    populate_rooms_table_widget,
)


class HousekeepingReportDialog(QDialog):
    """Finestra interattiva per sincronizzazione, verifica e stampa della Situazione Governante.

    Attributes:
        _report (Optional[HousekeepingReport]): Parametro relativo a report (`_report`).
        _active_filter (str): Parametro relativo a attivo filtro (`_active_filter`).
        _populating_table (bool): Parametro relativo a populating tabella (`_populating_table`).
        _sync_in_progress (bool): Parametro relativo a sincronizzazione in avanzamento (`_sync_in_progress`).
        _worker: Parametro relativo a thread worker (`_worker`).
    """

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        *,
        initial_date: Optional[date] = None,
        initial_report: Optional[HousekeepingReport] = None,
        auto_load: bool = False,
    ) -> None:
        """Inizializza una nuova istanza di `HousekeepingReportDialog` configurando lo stato interno e le dipendenze.

        Args:
            parent (Optional[QWidget]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
            initial_date (Optional[date]): Data o timestamp di riferimento per iniziale data (`initial_date`).
            initial_report (Optional[HousekeepingReport]): Parametro relativo a iniziale report (`initial_report`).
            auto_load (bool): Flag booleano di controllo per automatico caricamento (`auto_load`).
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Situazione Governante - Gestione Camere"))
        self.resize(1120, 740)
        self.setMinimumSize(900, 600)

        self._report: Optional[HousekeepingReport] = initial_report
        self._active_filter: str = _FILTER_ALL
        self._populating_table: bool = False
        self._sync_in_progress: bool = False
        self._worker = None

        default_date = initial_date or (
            initial_report.report_date if initial_report else date.today() + timedelta(days=1)
        )
        self._setup_ui(default_date)

        if self._report is not None:
            self.set_report(self._report)
        elif auto_load:
            QTimer.singleShot(80, self.sync_from_pms)

    def _build_top_bar(self, root: QVBoxLayout, target_date: date) -> None:
        """Costruisce e restituisce principale barra (`_build_top_bar`) di `HousekeepingReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
            target_date (date): Data o timestamp di riferimento per destinazione / target data (`target_date`).
        """
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        lbl_date = QLabel(self.tr("Data servizio:"))
        lbl_date.setStyleSheet("font-weight: 700; color: #0f172a;")
        top_bar.addWidget(lbl_date)

        self.btn_prev_day = QPushButton("◀")
        self.btn_prev_day.setFixedWidth(30)
        self.btn_prev_day.setToolTip(self.tr("Giorno precedente"))
        self.btn_prev_day.clicked.connect(lambda: self._shift_date(-1))
        top_bar.addWidget(self.btn_prev_day)

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("dd/MM/yyyy")
        self.date_edit.setDate(QDate(target_date.year, target_date.month, target_date.day))
        self.date_edit.setFixedWidth(122)
        top_bar.addWidget(self.date_edit)

        self.btn_next_day = QPushButton("▶")
        self.btn_next_day.setFixedWidth(30)
        self.btn_next_day.setToolTip(self.tr("Giorno successivo"))
        self.btn_next_day.clicked.connect(lambda: self._shift_date(1))
        top_bar.addWidget(self.btn_next_day)

        self.btn_today = QPushButton(self.tr("Oggi"))
        self.btn_today.clicked.connect(lambda: self._set_date_and_sync(date.today()))
        top_bar.addWidget(self.btn_today)

        self.btn_tomorrow = QPushButton(self.tr("Domani"))
        self.btn_tomorrow.clicked.connect(lambda: self._set_date_and_sync(date.today() + timedelta(days=1)))
        top_bar.addWidget(self.btn_tomorrow)

        self.btn_sync = QPushButton(self.tr("🔄 Sincronizza da TeamSystem PMS"))
        self.btn_sync.setStyleSheet(
            "background-color: #0f766e; color: white; font-weight: 700; padding: 6px 14px; border-radius: 4px;"
        )
        self.btn_sync.clicked.connect(self.sync_from_pms)
        top_bar.addWidget(self.btn_sync)

        top_bar.addStretch()

        self.chk_maintenance = QCheckBox(self.tr("Includi fuori servizio in stampa"))
        self.chk_maintenance.setChecked(get_housekeeping_include_maintenance())
        top_bar.addWidget(self.chk_maintenance)
        root.addLayout(top_bar)

    def _build_progress_and_banner(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce avanzamento e banner (`_build_progress_and_banner`) di `HousekeepingReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        progress_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setVisible(False)
        self.progress_bar.setFixedHeight(14)
        progress_row.addWidget(self.progress_bar, 1)

        self.lbl_status = QLabel(
            self.tr("Pronto. Data impostata su domani; premi 'Sincronizza da TeamSystem PMS' per caricare i dati.")
        )
        self.lbl_status.setStyleSheet("color: #475569; font-size: 12px;")
        progress_row.addWidget(self.lbl_status, 2)
        root.addLayout(progress_row)

        self.info_banner = QFrame()
        self.info_banner.setVisible(False)
        self.info_banner.setStyleSheet(
            "QFrame { background-color: #eff6ff; border: 1px solid #60a5fa; border-radius: 6px; padding: 5px 10px; }"
        )
        banner_lay = QHBoxLayout(self.info_banner)
        banner_lay.setContentsMargins(8, 5, 8, 5)
        self.lbl_info_banner = QLabel()
        self.lbl_info_banner.setWordWrap(True)
        self.lbl_info_banner.setStyleSheet("color: #1e3a8a; font-size: 12px; border: none;")
        banner_lay.addWidget(self.lbl_info_banner, 1)
        root.addWidget(self.info_banner)

    def _build_kpi_and_filters(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce kpi e filtri (`_build_kpi_and_filters`) di `HousekeepingReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self.lbl_kpi_partenza = self._make_kpi_label("#be123c", "#fff1f2")
        self.lbl_kpi_arrivo = self._make_kpi_label("#1d4ed8", "#eff6ff")
        self.lbl_kpi_pa = self._make_kpi_label("#b45309", "#fffbeb")
        self.lbl_kpi_fermata = self._make_kpi_label("#0f766e", "#f0fdfa")
        for w in (
            self.lbl_kpi_partenza,
            self.lbl_kpi_arrivo,
            self.lbl_kpi_pa,
            self.lbl_kpi_fermata,
        ):
            kpi_row.addWidget(w, 1)
        root.addLayout(kpi_row)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self._filter_buttons: dict[str, QPushButton] = {}
        filter_defs = (
            (_FILTER_ALL, self.tr("Tutte")),
            (_FILTER_PARTENZA, self.tr("Partenza")),
            (_FILTER_ARRIVO, self.tr("Arrivo")),
            (_FILTER_PARTENZA_ARRIVO, self.tr("Partenza/Arrivo")),
            (_FILTER_FERMATA, self.tr("Fermata")),
            (_FILTER_MAINT, self.tr("🔧 Fuori servizio")),
        )
        for key, label in filter_defs:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _checked=False, k=key: self._select_filter(k))
            self._filter_buttons[key] = btn
            filter_row.addWidget(btn)

        filter_row.addStretch()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(self.tr("Cerca camera, stato, tipologia o nota..."))
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setFixedWidth(260)
        self.search_edit.textChanged.connect(self._refresh_table_view)
        filter_row.addWidget(self.search_edit)
        root.addLayout(filter_row)

    def _build_tables_stack(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce tabelle pila di widget (`_build_tables_stack`) di `HousekeepingReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        self.stack = QStackedWidget()

        self.rooms_table = QTableWidget(0, 6)
        self.rooms_table.setHorizontalHeaderLabels(
            [
                self.tr("Camera"),
                self.tr("Stato"),
                self.tr("Check-in / Check-out"),
                self.tr("Tipologia Alloggio"),
                self.tr("Ospiti"),
                self.tr("Note Governante / Letti"),
            ]
        )
        self.rooms_table.verticalHeader().setVisible(False)
        self.rooms_table.setWordWrap(True)
        self.rooms_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        header = self.rooms_table.horizontalHeader()
        for col in (_COL_ROOM, _COL_STATUS, _COL_DATES, _COL_TYPE, _COL_PAX):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(_COL_NOTE, QHeaderView.ResizeMode.Stretch)
        self.rooms_table.itemChanged.connect(self._on_room_table_item_changed)
        self.stack.addWidget(self.rooms_table)

        self.maint_table = QTableWidget(0, 5)
        self.maint_table.setHorizontalHeaderLabels(
            [
                self.tr("Camera"),
                self.tr("Codice"),
                self.tr("Tipologia"),
                self.tr("Periodo Blocco"),
                self.tr("Motivo / Nota PMS"),
            ]
        )
        self.maint_table.verticalHeader().setVisible(False)
        self.maint_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        m_hdr = self.maint_table.horizontalHeader()
        for c_i in range(4):
            m_hdr.setSectionResizeMode(c_i, QHeaderView.ResizeMode.ResizeToContents)
        m_hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.stack.addWidget(self.maint_table)
        root.addWidget(self.stack, 1)

        hint_lbl = QLabel(
            self.tr(
                "Suggerimento: puoi modificare direttamente nella tabella la colonna Camera "
                "(le prenotazioni non fissate su PMS mostrano già il numero di Planning) oppure le Note Governante."
            )
        )
        hint_lbl.setStyleSheet("color: #64748b; font-size: 11px;")
        root.addWidget(hint_lbl)

    def _build_bottom_bar(self, root: QVBoxLayout) -> None:
        """Costruisce e restituisce bottom barra (`_build_bottom_bar`) di `HousekeepingReportDialog`.

        Args:
            root (QVBoxLayout): Parametro relativo a radice (`root`).
        """
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        button_specs = (
            ("btn_print", self.tr("🖨️ Stampa Foglio"), "#1e293b", self.print_direct),
            ("btn_pdf", self.tr("📄 Esporta PDF..."), "#b91c1c", self.export_pdf_dialog),
            ("btn_excel", self.tr("📊 Esporta Excel..."), "#15803d", self.export_excel_dialog),
            ("btn_email", self.tr("✉️ Invia Email Governante..."), "#0284c7", self.open_email_dialog),
            ("btn_whatsapp", self.tr("💬 Invia WhatsApp (PDF)..."), "#16a34a", self.open_whatsapp_dialog),
        )
        for attr, label, bg_hex, handler in button_specs:
            btn = QPushButton(label)
            btn.setStyleSheet(
                f"background-color: {bg_hex}; color: white; font-weight: 700; padding: 8px 16px; border-radius: 4px;"
            )
            btn.clicked.connect(handler)
            setattr(self, attr, btn)
            bottom.addWidget(btn)

        bottom.addStretch()
        btn_close = QPushButton(self.tr("Chiudi"))
        btn_close.clicked.connect(self.close)
        bottom.addWidget(btn_close)
        root.addLayout(bottom)

    def _setup_ui(self, target_date: date) -> None:
        """Esegue l'operazione di configurazione interfaccia utente (UI) (`_setup_ui`) di `HousekeepingReportDialog`.

        Args:
            target_date (date): Data o timestamp di riferimento per destinazione / target data (`target_date`).
        """
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        self._build_top_bar(root, target_date)
        self._build_progress_and_banner(root)
        self._build_kpi_and_filters(root)
        self._build_tables_stack(root)
        self._build_bottom_bar(root)
        self._update_filter_styles()
        self._set_export_buttons_enabled(False)

    @staticmethod
    def _make_kpi_label(border_hex: str, bg_hex: str) -> QLabel:
        """Costruisce e restituisce kpi etichetta (`_make_kpi_label`) di `HousekeepingReportDialog`.

        Args:
            border_hex (str): Parametro relativo a bordo hex (`border_hex`).
            bg_hex (str): Parametro relativo a bg hex (`bg_hex`).

        Returns:
            QLabel: Istanza di `QLabel` risultante dall'esecuzione.
        """
        lbl = QLabel("-")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet(
            f"background-color: {bg_hex}; border: 1px solid {border_hex}; "
            f"border-radius: 5px; padding: 6px; font-weight: 700; color: #0f172a;"
        )
        return lbl

    def _current_query_date(self) -> date:
        """Esegue l'operazione di corrente query data (`_current_query_date`) di `HousekeepingReportDialog`.

        Returns:
            date: Istanza di `date` risultante dall'esecuzione.
        """
        qd = self.date_edit.date()
        return date(qd.year(), qd.month(), qd.day())

    def _shift_date(self, delta_days: int) -> None:
        """Esegue l'operazione di shift data (`_shift_date`) di `HousekeepingReportDialog`.

        Args:
            delta_days (int): Parametro relativo a delta giorni (`delta_days`).
        """
        new_date = self._current_query_date() + timedelta(days=delta_days)
        self.date_edit.setDate(QDate(new_date.year, new_date.month, new_date.day))
        self.sync_from_pms()

    def _set_date_and_sync(self, new_date: date) -> None:
        """Imposta e aggiorna data e sincronizzazione (`_set_date_and_sync`) di `HousekeepingReportDialog`.

        Args:
            new_date (date): Data o timestamp di riferimento per nuovo data (`new_date`).
        """
        self.date_edit.setDate(QDate(new_date.year, new_date.month, new_date.day))
        self.sync_from_pms()

    def _set_export_buttons_enabled(self, enabled: bool) -> None:
        """Imposta e aggiorna esportazione pulsanti abilitato (`_set_export_buttons_enabled`) di `HousekeepingReportDialog`.

        Args:
            enabled (bool): Parametro relativo a abilitato (`enabled`).
        """
        for b in (self.btn_print, self.btn_pdf, self.btn_excel, self.btn_email, self.btn_whatsapp):
            b.setEnabled(enabled)

    def sync_from_pms(self) -> None:
        """Aggiorna e sincronizza da PMS TeamSystem (`sync_from_pms`) di `HousekeepingReportDialog`."""
        if self._sync_in_progress:
            return
        self._sync_in_progress = True
        target_date = self._current_query_date()
        self.btn_sync.setEnabled(False)
        self._set_export_buttons_enabled(False)
        self.progress_bar.setVisible(True)
        self.progress_bar.setRange(0, 0)
        self.lbl_status.setText(
            self.tr("Sincronizzazione Situazione Governante per il ") + target_date.strftime("%d/%m/%Y") + "..."
        )

        worker = create_background_task(
            fetch_housekeeping_report,
            target_date,
            pass_progress_cb=True,
            initial_step=(1, 3, self.tr("Avvio connessione TeamSystem PMS...")),
            error_fallback=lambda exc: (False, None, str(exc)),
            parent=self,
        )
        self._worker = worker
        worker.step_progress.connect(self._on_sync_progress)
        worker.result_ready.connect(self._on_sync_finished)
        worker.error.connect(self._on_sync_error)
        worker.finished.connect(self._clear_worker)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _clear_worker(self) -> None:
        """Rimuove o azzera thread worker (`_clear_worker`) di `HousekeepingReportDialog`."""
        self._worker = None

    def closeEvent(self, event) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `HousekeepingReportDialog` arrestando eventuali task attivi.

        Args:
            event: Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        worker = self._worker
        if worker is not None:
            for sig_name in ("step_progress", "result_ready", "error", "finished"):
                sig = getattr(worker, sig_name, None)
                if sig is not None:
                    try:
                        sig.disconnect()
                    except Exception:
                        pass
            try:
                if worker.isRunning():
                    worker.quit()
                    worker.wait(2500)
            except RuntimeError:
                pass
            self._worker = None
        super().closeEvent(event)

    def _on_sync_progress(self, step: int, total: int, message: str) -> None:
        """Gestisce l'evento o il callback relativo a sincronizzazione avanzamento (`_on_sync_progress`) di `HousekeepingReportDialog`.

        Args:
            step (int): Indice numerico del passo corrente nell'operazione multi-step.
            total (int): Numero totale di passi previsti per l'operazione.
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        """
        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(step)
        if message:
            self.lbl_status.setText(message)

    def _on_sync_finished(self, result: object) -> None:
        """Gestisce l'evento o il callback relativo a sincronizzazione completato (`_on_sync_finished`) di `HousekeepingReportDialog`.

        Args:
            result (object): Parametro relativo a risultato (`result`).
        """
        self._sync_in_progress = False
        self.btn_sync.setEnabled(True)
        self.progress_bar.setVisible(False)
        if not isinstance(result, tuple) or len(result) != 3:
            self._set_export_buttons_enabled(self._report is not None)
            self.lbl_status.setText(self.tr("Risposta inattesa dal servizio PMS."))
            return
        ok, report, err_msg = result
        if not ok or report is None:
            self._set_export_buttons_enabled(self._report is not None)
            self.lbl_status.setText(f"Errore sincronizzazione PMS: {err_msg}")
            QMessageBox.warning(self, self.tr("Errore TeamSystem PMS"), str(err_msg or "Dati non disponibili."))
            return
        self.set_report(report)

    def _on_sync_error(self, err_msg: str) -> None:
        """Gestisce l'evento o il callback relativo a sincronizzazione errore (`_on_sync_error`) di `HousekeepingReportDialog`.

        Args:
            err_msg (str): Parametro relativo a errore messaggio (`err_msg`).
        """
        self._sync_in_progress = False
        self.btn_sync.setEnabled(True)
        self.progress_bar.setVisible(False)
        self._set_export_buttons_enabled(self._report is not None)
        self.lbl_status.setText(f"Errore sincronizzazione PMS: {err_msg}")
        QMessageBox.critical(self, self.tr("Errore Sincronizzazione"), str(err_msg))

    def set_report(self, report: HousekeepingReport) -> None:
        """Imposta e aggiorna report (`set_report`) di `HousekeepingReportDialog`.

        Args:
            report (HousekeepingReport): Oggetto di dominio contenente i dati elaborati del report giornaliero.
        """
        self._report = report
        self.date_edit.setDate(QDate(report.report_date.year, report.report_date.month, report.report_date.day))
        self._set_export_buttons_enabled(True)
        self._refresh_summary_widgets()
        self._refresh_table_view()
        pms_date_info = (
            f" · Data PMS: {report.active_hotel_date.strftime('%d/%m/%Y')}"
            if report.active_hotel_date
            else ""
        )
        self.lbl_status.setText(
            f"{format_italian_date(report.report_date)} — Sincronizzato ({report.source}){pms_date_info}"
        )

    def get_current_report(self) -> Optional[HousekeepingReport]:
        """Recupera e restituisce corrente report (`get_current_report`) di `HousekeepingReportDialog`.

        Returns:
            Optional[HousekeepingReport]: Istanza di `Optional[HousekeepingReport]` risultante dall'esecuzione.
        """
        return self._report

    def _select_filter(self, filter_key: str) -> None:
        """Individua e risolve filtro (`_select_filter`) di `HousekeepingReportDialog`.

        Args:
            filter_key (str): Parametro relativo a filtro chiave (`filter_key`).
        """
        self._active_filter = filter_key
        self._update_filter_styles()
        self._refresh_table_view()

    def _update_filter_styles(self) -> None:
        """Aggiorna e sincronizza filtro stili grafici (`_update_filter_styles`) di `HousekeepingReportDialog`.
        """
        for key, btn in self._filter_buttons.items():
            active = key == self._active_filter
            btn.setChecked(active)
            if active:
                btn.setStyleSheet(
                    "background-color: #0f172a; color: white; font-weight: 700; padding: 5px 10px; border-radius: 4px;"
                )
            else:
                btn.setStyleSheet(
                    "background-color: #f1f5f9; color: #334155; padding: 5px 10px; border: 1px solid #cbd5e1; border-radius: 4px;"
                )

    def _refresh_summary_widgets(self) -> None:
        """Aggiorna e sincronizza riepilogo widget grafici (`_refresh_summary_widgets`) di `HousekeepingReportDialog`.
        """
        if self._report is None:
            return
        metrics = build_summary_metrics(self._report)
        kpi = metrics["kpi"]
        self.lbl_kpi_partenza.setText(kpi["partenza"])
        self.lbl_kpi_arrivo.setText(kpi["arrivo"])
        self.lbl_kpi_pa.setText(kpi["partenza_arrivo"])
        self.lbl_kpi_fermata.setText(kpi["fermata"])

        banner_html = metrics["banner_html"]
        self.lbl_info_banner.setText(banner_html)
        self.info_banner.setVisible(bool(banner_html))

        for key, text in metrics["filters"].items():
            self._filter_buttons[key].setText(text)

    def _refresh_table_view(self) -> None:
        """Aggiorna e sincronizza tabella vista (`_refresh_table_view`) di `HousekeepingReportDialog`."""
        if self._report is None:
            return
        if self._active_filter == _FILTER_MAINT:
            self.stack.setCurrentWidget(self.maint_table)
            self._populate_maintenance_table()
            return

        self.stack.setCurrentWidget(self.rooms_table)
        self._populate_rooms_table()

    def _populate_maintenance_table(self) -> None:
        """Compila e popola manutenzione / fuori servizio tabella (`_populate_maintenance_table`) di `HousekeepingReportDialog`.
        """
        assert self._report is not None
        rows = filter_maintenance_rows(self._report, self.search_edit.text())
        self.maint_table.setRowCount(len(rows))
        for idx, m in enumerate(rows):
            reason = " · ".join(p for p in (m.reason, m.note, m.housekeeper_note) if p)
            vals = (m.room_number, m.room_type_code, m.room_type_name, m.period_label, reason or "-")
            for c_i, val in enumerate(vals):
                item = QTableWidgetItem(val)
                item.setForeground(QBrush(QColor("#0f172a")))
                self.maint_table.setItem(idx, c_i, item)
        self.maint_table.resizeRowsToContents()

    def _populate_rooms_table(self) -> None:
        """Compila e popola camere tabella (`_populate_rooms_table`) di `HousekeepingReportDialog`."""
        assert self._report is not None
        rows = filter_and_search_rows(self._report, self._active_filter, self.search_edit.text())
        self._populating_table = True
        try:
            populate_rooms_table_widget(self.rooms_table, rows, tr_fn=self.tr)
        finally:
            self._populating_table = False

    @staticmethod
    def _ro_item(text: str, bg: QColor, *, center: bool = False) -> QTableWidgetItem:
        """Esegue l'operazione di ro elemento (`_ro_item`) di `HousekeepingReportDialog`.

        Args:
            text (str): Stringa di testo da analizzare, formattare o visualizzare.
            bg (QColor): Parametro relativo a bg (`bg`).
            center (bool): Parametro relativo a center (`center`).

        Returns:
            QTableWidgetItem: Istanza di `QTableWidgetItem` risultante dall'esecuzione.
        """
        return make_readonly_cell(text, bg, center=center)

    def _on_room_table_item_changed(self, item: QTableWidgetItem) -> None:
        """Gestisce l'evento o il callback relativo a camera tabella elemento modificato (`_on_room_table_item_changed`) di `HousekeepingReportDialog`.

        Args:
            item (QTableWidgetItem): Elemento singolo della collezione in elaborazione.
        """
        if self._populating_table or self._report is None:
            return
        col = item.column()
        if col not in (_COL_ROOM, _COL_NOTE):
            return
        room_item = self.rooms_table.item(item.row(), _COL_ROOM)
        if room_item is None:
            return
        row_obj = room_item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(row_obj, HousekeepingRoomRow):
            return

        if col == _COL_ROOM:
            raw = item.text().strip()
            if not raw or raw == row_obj.room_number:
                row_obj.assigned_room_override = ""
            else:
                row_obj.assigned_room_override = raw
            self._refresh_summary_widgets()
            QTimer.singleShot(0, self._refresh_table_view)
        elif col == _COL_NOTE:
            edited = item.text().strip()
            if edited != row_obj.combined_note:
                row_obj.bed_layout = ""
                row_obj.pms_housekeeping_note = ""
                row_obj.manual_note = edited

    def _default_export_dir(self) -> str:
        """Esegue l'operazione di predefinito esportazione directory (`_default_export_dir`) di `HousekeepingReportDialog`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        configured = get_housekeeping_default_export_dir()
        if configured and os.path.isdir(configured):
            return configured
        return os.getcwd()

    def print_direct(self) -> None:
        """Esegue l'operazione di stampa diretto (Layer 1) (`print_direct`) di `HousekeepingReportDialog`."""
        if self._report is None:
            return
        ok, msg = HousekeepingReportRunner.print_report(
            self._report,
            include_maintenance=self.chk_maintenance.isChecked(),
        )
        if not ok:
            QMessageBox.warning(self, self.tr("Errore Stampa"), msg)

    def export_pdf_dialog(self) -> None:
        """Formatta e genera l'output per PDF finestra di dialogo (`export_pdf_dialog`) di `HousekeepingReportDialog`.
        """
        if self._report is None:
            return
        rep = self._report
        default_name = f"Situazione_Governante_{rep.report_date.strftime('%Y%m%d')}.pdf"
        target_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Esporta Situazione Governante (PDF)"),
            os.path.join(self._default_export_dir(), default_name),
            self.tr("Documenti PDF (*.pdf)"),
        )
        if not target_path:
            return
        ok, res = HousekeepingReportRunner.export_pdf(
            rep,
            target_path,
            include_maintenance=self.chk_maintenance.isChecked(),
        )
        if not ok:
            QMessageBox.critical(self, self.tr("Errore Esportazione PDF"), res)
            return
        ans = QMessageBox.question(
            self,
            self.tr("PDF Esportato"),
            self.tr("PDF salvato con successo in:\n") + f"{res}\n\n" + self.tr("Vuoi aprirlo adesso?"),
        )
        if ans == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(res))

    def export_excel_dialog(self) -> None:
        """Formatta e genera l'output per Excel finestra di dialogo (`export_excel_dialog`) di `HousekeepingReportDialog`.
        """
        if self._report is None:
            return
        rep = self._report
        default_name = f"Situazione_Governante_{rep.report_date.strftime('%Y%m%d')}.xlsx"
        target_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Esporta Situazione Governante (Excel)"),
            os.path.join(self._default_export_dir(), default_name),
            self.tr("Cartelle Excel (*.xlsx)"),
        )
        if not target_path:
            return
        ok, res = HousekeepingReportRunner.export_excel(
            rep,
            target_path,
            include_maintenance=self.chk_maintenance.isChecked(),
        )
        if not ok:
            QMessageBox.critical(self, self.tr("Errore Esportazione Excel"), res)
            return
        ans = QMessageBox.question(
            self,
            self.tr("Excel Esportato"),
            self.tr("File Excel salvato in:\n") + f"{target_path}\n\n" + self.tr("Vuoi aprirlo adesso?"),
        )
        if ans == QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(target_path))

    def _prepare_temp_pdf_and_context(self) -> tuple[str, dict] | None:
        """Avvia, configura o prepara temporaneo PDF e contesto (`_prepare_temp_pdf_and_context`) di `HousekeepingReportDialog`.

        Returns:
            tuple[str, dict] | None: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        if self._report is None:
            return None
        ok, resolved_pdf, ctx = HousekeepingReportRunner.generate_temp_pdf_and_context(
            self._report,
            include_maintenance=self.chk_maintenance.isChecked(),
        )
        if not ok:
            QMessageBox.critical(
                self,
                self.tr("Errore PDF"),
                self.tr("Impossibile generare il PDF da allegare:\n") + str(resolved_pdf),
            )
            return None
        return resolved_pdf, ctx

    def open_email_dialog(self) -> None:
        """Avvia, configura o prepara email finestra di dialogo (`open_email_dialog`) di `HousekeepingReportDialog`.
        """
        prepared = self._prepare_temp_pdf_and_context()
        if prepared is None:
            return
        pdf_res, ctx = prepared
        recipients, subject, body = HousekeepingReportRunner.build_email_payload(ctx)
        dialog = create_email_send_dialog(
            raw_email=recipients,
            config=None,
            parent=self,
            initial_subject=subject,
            attachments=[pdf_res],
            enable_inbox_reply=False,
            editable_plain_mode=True,
            plain_body=body,
            allow_multiple_recipients=True,
            window_title=self.tr("Invia Situazione Governante"),
            subtitle_text=self.tr("Invio PDF Situazione Governante al reparto piani / governante"),
            recipient_label=self.tr("Destinatari Governante / Piani:"),
            recipient_placeholder=self.tr("es. governante@hotel.it, piani@hotel.it"),
        )
        if dialog.exec() == QDialog.DialogCode.Accepted and self._report is not None:
            sent_to = dialog.email_input.text().strip() if hasattr(dialog, "email_input") else recipients
            summary_txt = f"Situazione Governante {self._report.report_date:%d/%m/%Y} ({len(self._report.rows)} camere)"
            fp = self._report.content_fingerprint(include_maintenance=self.chk_maintenance.isChecked())
            if is_http_thin_client():
                from api_sdk.client import PaoloSoftApiClient

                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sdk.core.record_report_dispatch({
                        "report_key": "housekeeping.daily",
                        "report_date": self._report.report_date.isoformat(),
                        "content_hash": fp,
                        "channel": "email",
                        "recipients": sent_to,
                        "trigger_source": "manual_ui",
                        "summary": summary_txt,
                    })
                except Exception:
                    pass
                finally:
                    sdk.close()
            else:
                from core.db.report_dispatches import ReportDispatchStore

                ReportDispatchStore.record_dispatch(
                    report_key="housekeeping.daily",
                    report_date=self._report.report_date.isoformat(),
                    content_hash=fp,
                    channel="email",
                    recipients=sent_to,
                    trigger_source="manual_ui",
                    summary=summary_txt,
                )

    def open_whatsapp_dialog(self) -> None:
        """Avvia, configura o prepara whatsapp finestra di dialogo (`open_whatsapp_dialog`) di `HousekeepingReportDialog`.
        """
        prepared = self._prepare_temp_pdf_and_context()
        if prepared is None or self._report is None:
            return
        pdf_res, ctx = prepared
        rep = self._report
        raw_recipient, body = HousekeepingReportRunner.build_whatsapp_message(ctx)

        dialog = create_messaging_send_dialog(
            provider=WhatsAppProvider(),
            raw_recipient=raw_recipient,
            message_text=body,
            default_prefix="39",
            doc_reference=f"Governante {rep.report_date.strftime('%d/%m/%Y')}",
            parent=self,
            attachment_path=pdf_res,
            allow_multiple_recipients=True,
        )
        if dialog.exec() == QDialog.DialogCode.Accepted:
            sent_to = dialog.recipient_input.text().strip() if hasattr(dialog, "recipient_input") else raw_recipient
            summary_txt = f"Situazione Governante {rep.report_date:%d/%m/%Y} ({len(rep.rows)} camere)"
            fp = rep.content_fingerprint(include_maintenance=self.chk_maintenance.isChecked())
            if is_http_thin_client():
                from api_sdk.client import PaoloSoftApiClient

                sdk = PaoloSoftApiClient.from_active_config()
                try:
                    sdk.core.record_report_dispatch({
                        "report_key": "housekeeping.daily",
                        "report_date": rep.report_date.isoformat(),
                        "content_hash": fp,
                        "channel": "whatsapp",
                        "recipients": sent_to,
                        "trigger_source": "manual_ui",
                        "summary": summary_txt,
                    })
                except Exception:
                    pass
                finally:
                    sdk.close()
            else:
                from core.db.report_dispatches import ReportDispatchStore

                ReportDispatchStore.record_dispatch(
                    report_key="housekeeping.daily",
                    report_date=rep.report_date.isoformat(),
                    content_hash=fp,
                    channel="whatsapp",
                    recipients=sent_to,
                    trigger_source="manual_ui",
                    summary=summary_txt,
                )
