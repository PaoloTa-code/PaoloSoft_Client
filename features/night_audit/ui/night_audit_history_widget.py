"""Modulo `features/night_audit/ui/night_audit_history_widget.py` per il Riepilogo Multi-Data e Storico Verifiche."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
import os
from typing import Any, Callable, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import get_core_service_client, get_document_service_client
from core.ui_ports import (
    create_background_task,
    create_email_send_dialog,
    create_messaging_send_dialog,
    stop_background_task,
)
from features.night_audit.domain import (
    DEPT_BAR,
    DEPT_EXTRA_BREAKFAST,
    DEPT_LABELS_IT,
    DEPT_POOL_BAR,
    DEPT_RESTAURANT,
    STATUS_CLOSED,
    TARGET_DEPT_KEYS,
    format_bill_account_label,
    format_eur_it,
    format_selected_departments_label,
    normalize_selected_departments,
    resolve_night_audit_date_range,
)
from features.night_audit.message_formatter import (
    DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_SUBJECT,
    DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_TEMPLATE,
    DEFAULT_NIGHT_AUDIT_SUMMARY_WHATSAPP_TEMPLATE,
    build_night_audit_summary_message_context,
    render_night_audit_template,
)

logger = logging.getLogger(__name__)

_DEPT_ICONS: dict[str, str] = {
    DEPT_BAR: "☕",
    DEPT_RESTAURANT: "🍽️",
    DEPT_POOL_BAR: "🏖️",
    DEPT_EXTRA_BREAKFAST: "🥐",
}

_DEPT_COL_INDEX: dict[str, int] = {
    DEPT_BAR: 3,
    DEPT_RESTAURANT: 4,
    DEPT_POOL_BAR: 5,
    DEPT_EXTRA_BREAKFAST: 6,
}


def _resolve_hotel_name(default: str = "Hotel") -> str:
    """Legge il nome struttura dalla cache HTTP del Thin Client (`_resolve_hotel_name`).

    Args:
        default (str): Valore di fallback se il catalogo non è disponibile.

    Returns:
        str: Denominazione struttura configurata.
    """
    try:
        from api_sdk.remote_catalogs import CatalogHttpCache

        name = (CatalogHttpCache.get_system_settings().hotel_name or "").strip()
        return name or default
    except Exception:
        return default


def _format_iso_date_it(iso_str: str) -> str:
    """Converte una data ISO `YYYY-MM-DD` in `dd/MM/yyyy` (`_format_iso_date_it`).

    Args:
        iso_str (str): Stringa data ISO.

    Returns:
        str: Data formattata in italiano.
    """
    raw = str(iso_str or "").strip()[:10]
    try:
        return datetime.strptime(raw, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return raw


class NightAuditHistoryWidget(QWidget):
    """Widget PyQt6 per il Riepilogo Multi-Data (Periodo), Sync Mancanti, Export Integrale e Invio Email/WhatsApp (`NightAuditHistoryWidget`).

    Attributes:
        _on_open_date (Optional[Callable[[date], None]]): Callback invocata al doppio clic su una data per aprirla nel Tab 1.
        _summary_data (Optional[dict[str, Any]]): Ultimo payload `GET /api/v1/night-audit/summary` caricato dal Server.
        _selected_departments (list[str]): Elenco dei reparti correntemente selezionati nel filtro del riepilogo.
        _dept_toggle_buttons (dict[str, QPushButton]): Toggle multi-selezione reparti nella toolbar del riepilogo.
        _dept_kpi_labels (dict[str, QLabel]): Card KPI subtotali per reparto nel periodo.
        _worker (Any): Eventuale worker asincrono di caricamento/sync in esecuzione.
    """

    def __init__(
        self,
        *,
        on_open_date: Optional[Callable[[date], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il widget Riepilogo & Storico Periodo (`__init__`).

        Args:
            on_open_date (Optional[Callable[[date], None]]): Callback invocata per riaprire una data nel Tab 1.
            parent (Optional[QWidget]): Widget genitore opzionale.
        """
        super().__init__(parent)
        self._on_open_date = on_open_date
        self._summary_data: Optional[dict[str, Any]] = None
        self._selected_departments: list[str] = list(TARGET_DEPT_KEYS)
        self._dept_toggle_buttons: dict[str, QPushButton] = {}
        self._dept_kpi_labels: dict[str, QLabel] = {}
        self._worker: Any = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Costruisce barre periodo, multiselezione reparti, KPI, avviso giorni mancanti, tabelle e azioni (`_setup_ui`)."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # 1. Barra Periodo & Preset rapidi
        date_bar = QHBoxLayout()
        date_bar.setSpacing(6)

        today = date.today()
        default_start = today - timedelta(days=6)
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.start_date_edit.setDate(QDate(default_start.year, default_start.month, default_start.day))

        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.end_date_edit.setDate(QDate(today.year, today.month, today.day))

        btn_yesterday = QPushButton(self.tr("Ieri"))
        btn_yesterday.clicked.connect(lambda: self._apply_range_preset("yesterday"))
        btn_7d = QPushButton(self.tr("Ultimi 7 gg"))
        btn_7d.clicked.connect(lambda: self._apply_range_preset("last_7_days"))
        btn_prev_wk = QPushButton(self.tr("Settimana scorsa"))
        btn_prev_wk.clicked.connect(lambda: self._apply_range_preset("previous_week"))
        btn_cur_m = QPushButton(self.tr("Mese corrente"))
        btn_cur_m.clicked.connect(lambda: self._apply_range_preset("current_month"))
        btn_prev_m = QPushButton(self.tr("Mese scorso"))
        btn_prev_m.clicked.connect(lambda: self._apply_range_preset("previous_month"))
        btn_30d = QPushButton(self.tr("Ultimi 30 gg"))
        btn_30d.clicked.connect(lambda: self._apply_range_preset("last_n_days", last_n_days=30))

        self.btn_refresh = QPushButton(self.tr("🔄 Aggiorna"))
        self.btn_refresh.clicked.connect(self.refresh)

        self.btn_sync_missing = QPushButton(self.tr("☁️ Sincronizza mancanti dal PMS"))
        self.btn_sync_missing.setStyleSheet(
            "QPushButton { background-color: #0284C7; color: white; font-weight: 700; "
            "padding: 5px 12px; border-radius: 5px; border: none; }"
            "QPushButton:hover { background-color: #0369A1; }"
            "QPushButton:disabled { background-color: #94A3B8; }"
        )
        self.btn_sync_missing.clicked.connect(self.sync_missing_days)

        date_bar.addWidget(QLabel(self.tr("Dal:")))
        date_bar.addWidget(self.start_date_edit)
        date_bar.addWidget(QLabel(self.tr("Al:")))
        date_bar.addWidget(self.end_date_edit)
        date_bar.addWidget(btn_yesterday)
        date_bar.addWidget(btn_7d)
        date_bar.addWidget(btn_prev_wk)
        date_bar.addWidget(btn_cur_m)
        date_bar.addWidget(btn_prev_m)
        date_bar.addWidget(btn_30d)
        date_bar.addStretch()
        date_bar.addWidget(self.btn_refresh)
        date_bar.addWidget(self.btn_sync_missing)
        layout.addLayout(date_bar)

        # 2. Barra Multiselezione Reparti + Filtri + Azioni Export / Invio
        dept_bar = QHBoxLayout()
        dept_bar.setSpacing(6)
        dept_bar.addWidget(QLabel(self.tr("Reparti inclusi:")))

        for dk in TARGET_DEPT_KEYS:
            btn = QPushButton(f"✓ {_DEPT_ICONS[dk]} {DEPT_LABELS_IT[dk]}")
            btn.setCheckable(True)
            btn.setChecked(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, key=dk: self._on_dept_toggle_clicked(key, checked))
            self._dept_toggle_buttons[dk] = btn
            dept_bar.addWidget(btn)

        self.btn_all_depts = QPushButton(self.tr("Tutti"))
        self.btn_all_depts.clicked.connect(self._select_all_departments)
        dept_bar.addWidget(self.btn_all_depts)

        self.chk_anomalies = QCheckBox(self.tr("Solo giornate con anomalie"))
        self.chk_anomalies.toggled.connect(lambda _c: self._render_daily_table())
        dept_bar.addSpacing(8)
        dept_bar.addWidget(self.chk_anomalies)
        dept_bar.addStretch()

        self.btn_export_pdf = QPushButton(self.tr("📄 Esporta PDF..."))
        self.btn_export_pdf.clicked.connect(self.export_pdf)
        self.btn_export_excel = QPushButton(self.tr("📊 Esporta Excel..."))
        self.btn_export_excel.clicked.connect(self.export_excel)
        self.btn_send_email = QPushButton(self.tr("✉️ Invia Email..."))
        self.btn_send_email.clicked.connect(self.open_email_dialog)
        self.btn_send_whatsapp = QPushButton(self.tr("💬 Invia WhatsApp..."))
        self.btn_send_whatsapp.clicked.connect(self.open_whatsapp_dialog)

        dept_bar.addWidget(self.btn_export_pdf)
        dept_bar.addWidget(self.btn_export_excel)
        dept_bar.addWidget(self.btn_send_email)
        dept_bar.addWidget(self.btn_send_whatsapp)
        layout.addLayout(dept_bar)
        self._refresh_dept_toggle_styles()

        # Progress bar sincronizzazione multi-giorno
        prog_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumHeight(14)
        self.progress_bar.setVisible(False)
        self.progress_lbl = QLabel("")
        self.progress_lbl.setStyleSheet("color: #475569; font-size: 11px;")
        self.progress_lbl.setVisible(False)
        prog_row.addWidget(self.progress_bar, 1)
        prog_row.addWidget(self.progress_lbl)
        layout.addLayout(prog_row)

        # 3. Banner Giorni Non Sincronizzati (visibile solo se presenti missing_dates)
        self.missing_days_banner = QLabel("")
        self.missing_days_banner.setWordWrap(True)
        self.missing_days_banner.setStyleSheet(
            "background: #FFFBEB; color: #92400E; border: 1px solid #F59E0B; "
            "border-radius: 6px; padding: 6px 10px; font-size: 11px; font-weight: 600;"
        )
        self.missing_days_banner.setVisible(False)
        layout.addWidget(self.missing_days_banner)

        # 4. Barra KPI Periodo + 4 Mini-Card Totali Reparto
        kpi_frame = QFrame()
        kpi_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; }"
        )
        kpi_vlay = QVBoxLayout(kpi_frame)
        kpi_vlay.setContentsMargins(12, 8, 12, 8)
        kpi_vlay.setSpacing(6)

        kpi_top = QHBoxLayout()
        self.kpi_days_lbl = QLabel(self.tr("Giornate: 0"))
        self.kpi_days_lbl.setStyleSheet("font-weight: 700; color: #0F172A; border: none;")
        self.kpi_checked_lbl = QLabel(self.tr("Totale Post-it periodo: € 0,00"))
        self.kpi_checked_lbl.setStyleSheet("font-weight: 700; color: #854D0E; border: none;")
        self.kpi_pms_lbl = QLabel(self.tr("Totale PMS periodo: € 0,00"))
        self.kpi_pms_lbl.setStyleSheet("font-weight: 600; color: #334155; border: none;")
        self.kpi_delta_lbl = QLabel(self.tr("Differenza: € 0,00"))
        self.kpi_delta_lbl.setStyleSheet("font-weight: 600; color: #334155; border: none;")
        self.kpi_anom_lbl = QLabel(self.tr("Avvisi / Mancanti: 0 / 0"))
        self.kpi_anom_lbl.setStyleSheet("font-weight: 600; color: #B45309; border: none;")
        kpi_top.addWidget(self.kpi_days_lbl)
        kpi_top.addSpacing(14)
        kpi_top.addWidget(self.kpi_checked_lbl)
        kpi_top.addSpacing(14)
        kpi_top.addWidget(self.kpi_pms_lbl)
        kpi_top.addSpacing(14)
        kpi_top.addWidget(self.kpi_delta_lbl)
        kpi_top.addSpacing(14)
        kpi_top.addWidget(self.kpi_anom_lbl)
        kpi_top.addStretch()
        kpi_vlay.addLayout(kpi_top)

        dept_kpi_row = QHBoxLayout()
        dept_kpi_row.setSpacing(8)
        for dk in TARGET_DEPT_KEYS:
            lbl = QLabel(f"{_DEPT_ICONS[dk]} {DEPT_LABELS_IT[dk]}: € 0,00 / € 0,00 (0/0)")
            lbl.setStyleSheet(
                "background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 4px; "
                "padding: 4px 8px; font-size: 11px; color: #0F172A; font-weight: 600;"
            )
            self._dept_kpi_labels[dk] = lbl
            dept_kpi_row.addWidget(lbl, 1)
        kpi_vlay.addLayout(dept_kpi_row)
        layout.addWidget(kpi_frame)

        # 5. Doppia Sottoscheda: Riepilogo Giorno per Giorno + Dettaglio Addebiti del Periodo
        self.sub_tabs = QTabWidget()

        # Tab A: Riepilogo Giorno per Giorno
        daily_tab = QWidget()
        daily_lay = QVBoxLayout(daily_tab)
        daily_lay.setContentsMargins(4, 6, 4, 4)
        daily_lay.setSpacing(4)

        self.table = QTableWidget(0, 12)
        self.table.setHorizontalHeaderLabels(
            [
                self.tr("Data"),
                self.tr("Stato / Reparti"),
                self.tr("Spuntati"),
                self.tr("Bar"),
                self.tr("Ristorante"),
                self.tr("Bar Piscina"),
                self.tr("Colaz. Extra"),
                self.tr("Totale Post-it"),
                self.tr("Totale PMS"),
                self.tr("Differenza"),
                self.tr("Avvisi"),
                self.tr("Mancanti"),
            ]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(10, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(11, QHeaderView.ResizeMode.ResizeToContents)
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        daily_lay.addWidget(self.table, 1)

        hint = QLabel(
            self.tr("💡 Fai doppio clic su una giornata per riaprirla nella scheda Verifica Giornaliera.")
        )
        hint.setStyleSheet("color: #64748B; font-size: 11px;")
        daily_lay.addWidget(hint)
        self.sub_tabs.addTab(daily_tab, self.tr("📅 Riepilogo Giorno per Giorno"))

        # Tab B: Dettaglio Addebiti del Periodo
        items_tab = QWidget()
        items_lay = QVBoxLayout(items_tab)
        items_lay.setContentsMargins(4, 6, 4, 4)

        self.items_table = QTableWidget(0, 11)
        self.items_table.setHorizontalHeaderLabels(
            [
                self.tr("Data"),
                self.tr("Camera"),
                self.tr("Ospite / Pren."),
                self.tr("Conto"),
                self.tr("Reparto PMS"),
                self.tr("Descrizione"),
                self.tr("Qtà"),
                self.tr("Importo €"),
                self.tr("Spunta"),
                self.tr("Controllo Reparto"),
                self.tr("Note"),
            ]
        )
        self.items_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.items_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.items_table.setAlternatingRowColors(False)
        self.items_table.verticalHeader().setVisible(False)
        ihdr = self.items_table.horizontalHeader()
        ihdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        ihdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        ihdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        ihdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Interactive)
        self.items_table.setColumnWidth(3, 185)
        ihdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        ihdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        ihdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        ihdr.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        ihdr.setSectionResizeMode(8, QHeaderView.ResizeMode.ResizeToContents)
        ihdr.setSectionResizeMode(9, QHeaderView.ResizeMode.Stretch)
        ihdr.setSectionResizeMode(10, QHeaderView.ResizeMode.Stretch)
        items_lay.addWidget(self.items_table, 1)
        self.sub_tabs.addTab(items_tab, self.tr("📋 Dettaglio Addebiti del Periodo"))

        layout.addWidget(self.sub_tabs, 1)

    # ------------------------------------------------------------------
    # Gestione filtri periodo & multiselezione reparti
    # ------------------------------------------------------------------

    def current_date_range(self) -> tuple[date, date]:
        """Restituisce la coppia ordinata `(start_date, end_date)` dai selettori UI (`current_date_range`).

        Returns:
            tuple[date, date]: Intervallo date inclusivo.
        """
        q1 = self.start_date_edit.date()
        q2 = self.end_date_edit.date()
        d1 = date(q1.year(), q1.month(), q1.day())
        d2 = date(q2.year(), q2.month(), q2.day())
        return (min(d1, d2), max(d1, d2))

    def selected_departments(self) -> list[str]:
        """Restituisce l'elenco normalizzato dei reparti selezionati per il riepilogo (`selected_departments`).

        Returns:
            list[str]: Chiavi canoniche di reparto selezionate.
        """
        return list(normalize_selected_departments(self._selected_departments))

    def _apply_range_preset(self, preset: str, *, last_n_days: int = 7) -> None:
        """Applica un preset rapido di date e ricarica il riepilogo dal Server (`_apply_range_preset`).

        Args:
            preset (str): Chiave preset (`yesterday`, `last_7_days`, `previous_week`, `current_month`, `previous_month`, `last_n_days`).
            last_n_days (int): Ampiezza per il preset `last_n_days`.
        """
        s_d, e_d = resolve_night_audit_date_range(preset, last_n_days=last_n_days)
        self.start_date_edit.setDate(QDate(s_d.year, s_d.month, s_d.day))
        self.end_date_edit.setDate(QDate(e_d.year, e_d.month, e_d.day))
        self.refresh()

    def _on_dept_toggle_clicked(self, dept_key: str, checked: bool) -> None:
        """Attiva o disattiva un reparto nel filtro riepilogo impedendo selezione vuota (`_on_dept_toggle_clicked`).

        Args:
            dept_key (str): Chiave reparto cliccata.
            checked (bool): Nuovo stato toggle.
        """
        cur = list(normalize_selected_departments(self._selected_departments))
        if checked:
            if dept_key not in cur:
                cur.append(dept_key)
        else:
            if len(cur) <= 1 and dept_key in cur:
                btn = self._dept_toggle_buttons.get(dept_key)
                if btn is not None:
                    btn.blockSignals(True)
                    btn.setChecked(True)
                    btn.blockSignals(False)
                return
            cur = [k for k in cur if k != dept_key]
        self._selected_departments = list(normalize_selected_departments(cur))
        self._refresh_dept_toggle_styles()
        self.refresh()

    def _select_all_departments(self) -> None:
        """Seleziona tutti e 4 i reparti e aggiorna il riepilogo (`_select_all_departments`)."""
        self._selected_departments = list(TARGET_DEPT_KEYS)
        self._refresh_dept_toggle_styles()
        self.refresh()

    def _refresh_dept_toggle_styles(self) -> None:
        """Aggiorna testi e stili dei 4 pulsanti toggle reparto (`_refresh_dept_toggle_styles`)."""
        sel_set = set(normalize_selected_departments(self._selected_departments))
        for dk in TARGET_DEPT_KEYS:
            btn = self._dept_toggle_buttons[dk]
            is_sel = dk in sel_set
            btn.blockSignals(True)
            btn.setChecked(is_sel)
            btn.blockSignals(False)
            prefix = "✓ " if is_sel else "○ "
            btn.setText(f"{prefix}{_DEPT_ICONS[dk]} {DEPT_LABELS_IT[dk]}")
            if is_sel:
                btn.setStyleSheet(
                    "QPushButton { background: #E0F2FE; border: 1.5px solid #0284C7; color: #0369A1; "
                    "border-radius: 5px; padding: 4px 8px; font-weight: 700; font-size: 11px; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background: #F8FAFC; border: 1px dashed #CBD5E1; color: #94A3B8; "
                    "border-radius: 5px; padding: 4px 8px; font-weight: 500; font-size: 11px; }"
                )

    # ------------------------------------------------------------------
    # Caricamento asincrono Riepilogo & Sync Mancanti dal PMS
    # ------------------------------------------------------------------

    def refresh(self) -> None:
        """Carica in modo asincrono il Riepilogo Periodo filtrato dal Server (`refresh`)."""
        start_d, end_d = self.current_date_range()
        depts = self.selected_departments()

        if self._worker is not None:
            stop_background_task(self._worker, timeout_ms=500, block=False)
            self._worker = None

        self.btn_refresh.setEnabled(False)
        self.btn_sync_missing.setEnabled(False)

        def _fetch() -> dict[str, Any]:
            """Interroga in background `GET /api/v1/night-audit/summary` sul Server (`_fetch`).

            Returns:
                dict[str, Any]: Payload riepilogo periodo.
            """
            client = get_core_service_client()
            if hasattr(client, "get_night_audit_summary"):
                return client.get_night_audit_summary(
                    start_d,
                    end_d,
                    departments=depts,
                )
            # Fallback compatibilità per mock legacy che espongono solo list_night_audit_sessions
            sessions = client.list_night_audit_sessions(start_date=start_d, end_date=end_d, limit=365)
            return self._build_fallback_summary_from_sessions(start_d, end_d, sessions, depts)

        worker = create_background_task(_fetch, parent=self)
        worker.result_ready.connect(self._on_loaded)
        worker.error.connect(self._on_load_error)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    @staticmethod
    def _build_fallback_summary_from_sessions(
        start_d: date,
        end_d: date,
        sessions: list[dict[str, Any]],
        depts: list[str],
    ) -> dict[str, Any]:
        """Costruisce un payload riepilogo minimale di fallback da `list_night_audit_sessions` (`_build_fallback_summary_from_sessions`).

        Args:
            start_d (date): Data iniziale.
            end_d (date): Data finale.
            sessions (list[dict[str, Any]]): Sessioni grezze.
            depts (list[str]): Reparti selezionati.

        Returns:
            dict[str, Any]: Struttura compatibile con `_apply_summary_data`.
        """
        daily_rows: list[dict[str, Any]] = []
        items: list[dict[str, Any]] = []
        sum_chk = 0
        sum_pms = 0
        sum_mis = 0
        sum_unm = 0
        closed_cnt = 0
        for s in sessions or []:
            tot = s.get("totals") or {}
            chk_c = int(tot.get("checked_target_cents") or 0)
            pms_c = int(tot.get("pms_target_cents") or 0)
            mis_c = int(tot.get("mismatch_count") or 0)
            unm_c = int(tot.get("unmatched_tickets_count") or 0)
            st = str(s.get("status") or "OPEN").upper()
            if st == STATUS_CLOSED:
                closed_cnt += 1
            sum_chk += chk_c
            sum_pms += pms_c
            sum_mis += mis_c
            sum_unm += unm_c
            iso_d = str(s.get("audit_date") or "")
            daily_rows.append(
                {
                    "audit_date": iso_d,
                    "audit_date_it": _format_iso_date_it(iso_d),
                    "synced": True,
                    "status": st,
                    "status_label": "Chiuso ✅" if st == STATUS_CLOSED else "In corso",
                    "checked_cents": chk_c,
                    "pms_cents": pms_c,
                    "delta_cents": chk_c - pms_c,
                    "checked_count": int(tot.get("checked_count") or 0),
                    "total_count": int(tot.get("total_target_count") or 0),
                    "mismatch_count": mis_c,
                    "unmatched_tickets_count": unm_c,
                    "by_department": tot.get("by_department") or {},
                }
            )
            for it in s.get("items") or []:
                items.append({"audit_date": iso_d, "audit_date_it": _format_iso_date_it(iso_d), **it})

        return {
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "start_date_it": start_d.strftime("%d/%m/%Y"),
            "end_date_it": end_d.strftime("%d/%m/%Y"),
            "period_label": f"{start_d.strftime('%d/%m/%Y')} – {end_d.strftime('%d/%m/%Y')}",
            "selected_departments": list(depts),
            "missing_dates": [],
            "totals": {
                "days_in_range": len(daily_rows),
                "synced_days_count": len(daily_rows),
                "closed_days_count": closed_cnt,
                "missing_days_count": 0,
                "pms_target_cents": sum_pms,
                "checked_target_cents": sum_chk,
                "delta_cents": sum_chk - sum_pms,
                "mismatch_count": sum_mis,
                "unmatched_tickets_count": sum_unm,
                "by_department": {},
            },
            "daily_rows": daily_rows,
            "items": items,
            "unmatched_tickets": [],
        }

    def sync_missing_days(self) -> None:
        """Sincronizza in background dal PMS i giorni mancanti dell'intervallo preservando spunte e note (`sync_missing_days`)."""
        start_d, end_d = self.current_date_range()
        depts = self.selected_departments()
        if (end_d - start_d).days + 1 > 62:
            QMessageBox.warning(
                self,
                self.tr("Intervallo troppo ampio"),
                self.tr("La sincronizzazione multi-giorno dal PMS supporta fino a 62 giorni consecutivi per volta."),
            )
            return

        if self._worker is not None:
            stop_background_task(self._worker, timeout_ms=500, block=False)
            self._worker = None

        self.btn_refresh.setEnabled(False)
        self.btn_sync_missing.setEnabled(False)
        self.progress_bar.setRange(0, 5)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.progress_lbl.setText(self.tr("Sincronizzazione giornate mancanti da TeamSystem PMS..."))
        self.progress_lbl.setVisible(True)

        def _task(progress_cb=None) -> dict[str, Any]:
            """Invoca `POST /api/v1/night-audit/summary/sync-missing` in background (`_task`).

            Args:
                progress_cb: Callback avanzamento `(step, total, message)`.

            Returns:
                dict[str, Any]: Risposta con `summary`, `synced_dates` e `warnings`.
            """
            return get_core_service_client().sync_night_audit_summary_missing(
                start_d,
                end_d,
                departments=depts,
                refresh_open_days=False,
                headless=True,
                unattended=False,
                progress_cb=progress_cb,
            )

        worker = create_background_task(_task, pass_progress_cb=True, parent=self)
        worker.step_progress.connect(self._on_sync_progress)
        worker.result_ready.connect(self._on_sync_missing_done)
        worker.error.connect(self._on_load_error)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_sync_progress(self, step: int, total: int, message: str) -> None:
        """Aggiorna la barra di avanzamento durante la sync multi-giorno (`_on_sync_progress`).

        Args:
            step (int): Passo corrente.
            total (int): Passi totali.
            message (str): Messaggio di stato dal Server.
        """
        tot = max(1, int(total or 5))
        self.progress_bar.setRange(0, tot)
        self.progress_bar.setValue(min(int(step or 0), tot))
        if message:
            self.progress_lbl.setText(str(message))

    def _on_sync_missing_done(self, res: dict[str, Any]) -> None:
        """Applica il riepilogo aggiornato dopo la sync PMS delle giornate mancanti (`_on_sync_missing_done`).

        Args:
            res (dict[str, Any]): Risposta `sync_night_audit_summary_missing`.
        """
        self.progress_bar.setVisible(False)
        self.progress_lbl.setVisible(False)
        summary = res.get("summary") if isinstance(res, dict) and "summary" in res else res
        self._on_loaded(summary or {})

        synced_dates = list((res or {}).get("synced_dates") or [])
        warnings = [w for w in ((res or {}).get("warnings") or []) if str(w).strip()]
        if synced_dates:
            msg = self.tr("Sincronizzate {n} giornate dal PMS preservando tutte le spunte esistenti.").format(
                n=len(synced_dates)
            )
            if warnings:
                msg += "\n\n" + "\n".join(f"• {w}" for w in warnings)
            QMessageBox.information(self, self.tr("Sincronizzazione Completata"), msg)
        elif warnings:
            QMessageBox.information(
                self,
                self.tr("Avvisi Sincronizzazione PMS"),
                "\n".join(f"• {w}" for w in warnings),
            )

    def _on_loaded(self, summary: dict[str, Any]) -> None:
        """Popola KPI, card reparti, banner giorni mancanti e entrambe le tabelle (`_on_loaded`).

        Args:
            summary (dict[str, Any]): Payload riepilogo periodo.
        """
        self.btn_refresh.setEnabled(True)
        self.btn_sync_missing.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_lbl.setVisible(False)
        self._worker = None
        self._summary_data = dict(summary or {})
        self._render_summary_view()

    def _on_load_error(self, err: Any) -> None:
        """Mostra avviso non bloccante in caso di errore di rete o PMS (`_on_load_error`).

        Args:
            err (Any): Eccezione o messaggio di errore.
        """
        self.btn_refresh.setEnabled(True)
        self.btn_sync_missing.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_lbl.setVisible(False)
        self._worker = None
        QMessageBox.warning(
            self,
            self.tr("Errore Riepilogo Periodo"),
            self.tr("Impossibile elaborare il riepilogo del periodo:\n{err}").format(err=str(err)),
        )

    # ------------------------------------------------------------------
    # Rendering KPI & Tabelle
    # ------------------------------------------------------------------

    def _render_summary_view(self) -> None:
        """Aggiorna KPI, card reparti, avviso giorni mancanti, tabella giornaliera e dettaglio addebiti (`_render_summary_view`)."""
        data = self._summary_data or {}
        totals = data.get("totals") or {}
        by_dept = totals.get("by_department") or {}
        selected = list(normalize_selected_departments(data.get("selected_departments") or self._selected_departments))
        selected_set = set(selected)

        days_in_range = int(totals.get("days_in_range") or 0)
        days_synced = int(totals.get("synced_days_count") or 0)
        days_closed = int(totals.get("closed_days_count") or 0)
        chk_c = int(totals.get("checked_target_cents") or 0)
        pms_c = int(totals.get("pms_target_cents") or 0)
        delta_c = int(totals.get("delta_cents") or (chk_c - pms_c))
        mis_cnt = int(totals.get("mismatch_count") or 0)
        unm_cnt = int(totals.get("unmatched_tickets_count") or 0)

        self.kpi_days_lbl.setText(
            self.tr("Giornate: {cl}/{tot} chiuse ({syn} sincr.)").format(
                cl=days_closed,
                tot=days_in_range,
                syn=days_synced,
            )
        )
        self.kpi_checked_lbl.setText(
            self.tr("Totale Post-it: {val}").format(val=format_eur_it(chk_c))
        )
        self.kpi_pms_lbl.setText(
            self.tr("Totale PMS: {val}").format(val=format_eur_it(pms_c))
        )
        self.kpi_delta_lbl.setText(
            self.tr("Differenza: {val}").format(val=format_eur_it(delta_c))
        )
        self.kpi_delta_lbl.setStyleSheet(
            "font-weight: 700; color: #15803D; border: none;"
            if delta_c == 0
            else "font-weight: 700; color: #B45309; border: none;"
        )
        self.kpi_anom_lbl.setText(
            self.tr("Avvisi / Mancanti: {m} / {u}").format(m=mis_cnt, u=unm_cnt)
        )

        # Card subtotali reparti
        for dk in TARGET_DEPT_KEYS:
            lbl = self._dept_kpi_labels[dk]
            d = by_dept.get(dk) or {}
            d_chk = int(d.get("checked_cents") or 0)
            d_pms = int(d.get("pms_cents") or 0)
            d_cnt_c = int(d.get("checked_count") or 0)
            d_cnt_t = int(d.get("total_count") or 0)
            if dk in selected_set:
                lbl.setText(
                    f"{_DEPT_ICONS[dk]} {DEPT_LABELS_IT[dk]}: "
                    f"{format_eur_it(d_chk)} / {format_eur_it(d_pms)} ({d_cnt_c}/{d_cnt_t})"
                )
                lbl.setStyleSheet(
                    "background: #FFFFFF; border: 1px solid #BAE6FD; border-radius: 4px; "
                    "padding: 4px 8px; font-size: 11px; color: #0F172A; font-weight: 600;"
                )
            else:
                lbl.setText(f"{_DEPT_ICONS[dk]} {DEPT_LABELS_IT[dk]}: {self.tr('escluso')}")
                lbl.setStyleSheet(
                    "background: #F8FAFC; border: 1px dashed #CBD5E1; border-radius: 4px; "
                    "padding: 4px 8px; font-size: 11px; color: #94A3B8; font-weight: 500;"
                )

        # Banner giorni mancanti
        missing = list(data.get("missing_dates") or [])
        if missing:
            preview_dates = ", ".join(_format_iso_date_it(d) for d in missing[:8])
            more = f" (+{len(missing) - 8})" if len(missing) > 8 else ""
            self.missing_days_banner.setText(
                self.tr(
                    "⚠️ {n} giornate nell'intervallo non sono ancora sincronizzate dal PMS ({dates}{more}). "
                    "Premi 'Sincronizza mancanti dal PMS' per completare i dati senza perdere le spunte esistenti."
                ).format(n=len(missing), dates=preview_dates, more=more)
            )
            self.missing_days_banner.setVisible(True)
        else:
            self.missing_days_banner.setVisible(False)

        self._render_daily_table()
        self._render_items_table()

    def _render_daily_table(self) -> None:
        """Popola la sottoscheda Riepilogo Giorno per Giorno nascondendo le colonne dei reparti esclusi (`_render_daily_table`)."""
        data = self._summary_data or {}
        selected_set = set(normalize_selected_departments(data.get("selected_departments") or self._selected_departments))
        for dk, col_idx in _DEPT_COL_INDEX.items():
            self.table.setColumnHidden(col_idx, dk not in selected_set)

        rows = list(data.get("daily_rows") or [])
        only_anom = self.chk_anomalies.isChecked()
        self.table.setRowCount(0)

        for dr in rows:
            is_synced = bool(dr.get("synced", True))
            delta_c = int(dr.get("delta_cents") or 0)
            mis_cnt = int(dr.get("mismatch_count") or 0)
            unm_cnt = int(dr.get("unmatched_tickets_count") or 0)
            chk_cnt = int(dr.get("checked_count") or 0)
            tot_cnt = int(dr.get("total_count") or 0)
            has_anom = (not is_synced) or delta_c != 0 or mis_cnt > 0 or unm_cnt > 0 or chk_cnt != tot_cnt
            if only_anom and not has_anom:
                continue

            row_idx = self.table.rowCount()
            self.table.insertRow(row_idx)
            iso_d = str(dr.get("audit_date") or "")
            date_it = str(dr.get("audit_date_it") or _format_iso_date_it(iso_d))

            if not is_synced:
                status_lbl = self.tr("Non sincronizzata")
            else:
                base_st = str(dr.get("status_label") or dr.get("status") or "")
                sess_depts = dr.get("session_selected_departments")
                if sess_depts and len(normalize_selected_departments(sess_depts)) < len(TARGET_DEPT_KEYS):
                    status_lbl = f"{base_st} ({format_selected_departments_label(sess_depts, short=True)})"
                else:
                    status_lbl = base_st

            d_by = dr.get("by_department") or {}
            dept_vals = [
                format_eur_it(int((d_by.get(dk) or {}).get("checked_cents") or 0)) if is_synced else "—"
                for dk in TARGET_DEPT_KEYS
            ]
            vals = [
                date_it,
                status_lbl,
                f"{chk_cnt}/{tot_cnt}" if is_synced else "—",
                dept_vals[0],
                dept_vals[1],
                dept_vals[2],
                dept_vals[3],
                format_eur_it(int(dr.get("checked_cents") or 0)) if is_synced else "—",
                format_eur_it(int(dr.get("pms_cents") or 0)) if is_synced else "—",
                format_eur_it(delta_c) if is_synced else "—",
                str(mis_cnt) if is_synced else "—",
                str(unm_cnt) if is_synced else "—",
            ]
            for col_idx, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col_idx == 0:
                    item.setData(Qt.ItemDataRole.UserRole, iso_d)
                if col_idx in (1, 2, 10, 11):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                elif col_idx in (3, 4, 5, 6, 7, 8, 9):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if not is_synced:
                    item.setBackground(QColor("#FFFBEB"))
                    item.setForeground(QColor("#92400E"))
                else:
                    if col_idx == 9 and delta_c != 0:
                        item.setForeground(QColor("#B45309"))
                    elif col_idx == 10 and mis_cnt > 0:
                        item.setForeground(QColor("#DC2626"))
                    elif col_idx == 11 and unm_cnt > 0:
                        item.setForeground(QColor("#DC2626"))
                self.table.setItem(row_idx, col_idx, item)

    def _render_items_table(self) -> None:
        """Popola la sottoscheda Dettaglio Addebiti del Periodo filtrati sui reparti attivi (`_render_items_table`)."""
        data = self._summary_data or {}
        items = list(data.get("items") or [])
        self.items_table.setRowCount(0)

        bold_font = QFont(self.items_table.font())
        bold_font.setBold(True)
        fm_bold = QFontMetrics(bold_font)
        needed_bill_w = self.items_table.horizontalHeader().fontMetrics().horizontalAdvance(self.tr("Conto")) + 28
        has_closed_doc = False

        for row_idx, it in enumerate(items):
            self.items_table.insertRow(row_idx)
            is_open = bool(it.get("is_bill_open", True))
            checked = bool(it.get("checked"))
            has_mis = bool(it.get("has_mismatch"))
            acct_lbl = str(it.get("bill_account_label") or "").strip() or format_bill_account_label(
                is_open, str(it.get("bill_document_label") or "")
            )
            if "-" in acct_lbl:
                has_closed_doc = True
            needed_bill_w = max(needed_bill_w, fm_bold.horizontalAdvance(acct_lbl) + 32)

            guest = str(it.get("guest_name") or "").strip()
            res_code = str(it.get("reservation_code") or "").strip()
            guest_lbl = f"{guest} (#{res_code})" if (guest and res_code) else (guest or (f"#{res_code}" if res_code else "—"))
            mis_lbl = (
                f"⚠️ {it.get('mismatch_message') or self.tr('Reparto sospetto')}"
                if has_mis
                else self.tr("✓ OK")
            )
            vals = [
                str(it.get("audit_date_it") or _format_iso_date_it(str(it.get("audit_date") or ""))),
                str(it.get("room_number") or "—"),
                guest_lbl,
                acct_lbl,
                str(it.get("charge_category_name") or "—"),
                str(it.get("description") or "—"),
                str(int(it.get("quantity") or 1)),
                format_eur_it(int(it.get("total_cents") or 0)),
                "☑" if checked else "☐",
                mis_lbl,
                str(it.get("operator_note") or ""),
            ]
            bg_color: Optional[QColor] = None
            if has_mis:
                bg_color = QColor("#FFFBEB")
            elif checked:
                bg_color = QColor("#F0FDF4")

            for col_idx, txt in enumerate(vals):
                cell = QTableWidgetItem(txt)
                if col_idx in (0, 1, 3, 6, 8):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                elif col_idx == 7:
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    cell.setFont(bold_font)
                if col_idx == 3 and not is_open:
                    cell.setFont(bold_font)
                    cell.setForeground(QColor("#1E293B"))
                    raw_num = str(it.get("bill_document_number") or "").strip()
                    if raw_num:
                        cell.setToolTip(self.tr("Documento PMS: {num}").format(num=raw_num))
                elif col_idx == 9:
                    cell.setForeground(QColor("#92400E") if has_mis else QColor("#15803D"))
                if bg_color is not None:
                    cell.setBackground(bg_color)
                self.items_table.setItem(row_idx, col_idx, cell)

        self.items_table.setColumnWidth(3, max(185 if has_closed_doc else 100, needed_bill_w))
        self.sub_tabs.setTabText(
            1,
            self.tr("📋 Dettaglio Addebiti del Periodo ({n})").format(n=len(items)),
        )

    # ------------------------------------------------------------------
    # Export Integrale PDF / Excel & Invio Manuale Email / WhatsApp
    # ------------------------------------------------------------------

    def _require_summary_data(self) -> Optional[dict[str, Any]]:
        """Verifica che esista un riepilogo caricato prima di esportare o inviare (`_require_summary_data`).

        Returns:
            Optional[dict[str, Any]]: Payload riepilogo oppure `None` con avviso.
        """
        if not self._summary_data:
            QMessageBox.information(
                self,
                self.tr("Nessun dato"),
                self.tr("Premi 'Aggiorna' per caricare il riepilogo del periodo selezionato."),
            )
            return None
        return self._summary_data

    def _load_msg_config_best_effort(self) -> dict[str, Any]:
        """Recupera destinatari e template configurati sul Server (`_load_msg_config_best_effort`).

        Returns:
            dict[str, Any]: Dizionario configurazione Night Audit.
        """
        try:
            return get_core_service_client().get_night_audit_config() or {}
        except Exception:
            return {}

    def export_pdf(self) -> None:
        """Esporta il riepilogo periodo integrale filtrato in PDF A4 Landscape (`export_pdf`)."""
        summary = self._require_summary_data()
        if summary is None:
            return
        s_iso = str(summary.get("start_date") or "").replace("-", "")[:8] or "inizio"
        e_iso = str(summary.get("end_date") or s_iso).replace("-", "")[:8]
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva PDF Riepilogo Addebiti"),
            f"Riepilogo_Addebiti_{s_iso}_{e_iso}.pdf",
            "PDF (*.pdf)",
        )
        if not out_path:
            return
        ok, res_path, _raw = get_document_service_client().generate_night_audit_summary_pdf(
            summary,
            hotel_name=_resolve_hotel_name(),
            output_path=out_path,
        )
        if ok:
            QMessageBox.information(
                self,
                self.tr("PDF Esportato"),
                self.tr("PDF Riepilogo Periodo salvato correttamente in:\n{p}").format(p=res_path),
            )
        else:
            QMessageBox.warning(
                self,
                self.tr("Errore Export PDF"),
                self.tr("Impossibile generare il PDF del riepilogo:\n{err}").format(err=res_path),
            )

    def export_excel(self) -> None:
        """Esporta il riepilogo periodo integrale multi-foglio filtrato in `.xlsx` (`export_excel`)."""
        summary = self._require_summary_data()
        if summary is None:
            return
        s_iso = str(summary.get("start_date") or "").replace("-", "")[:8] or "inizio"
        e_iso = str(summary.get("end_date") or s_iso).replace("-", "")[:8]
        out_path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva Excel Riepilogo Addebiti"),
            f"Riepilogo_Addebiti_{s_iso}_{e_iso}.xlsx",
            "Excel (*.xlsx)",
        )
        if not out_path:
            return
        ok, res_path, _raw = get_document_service_client().generate_night_audit_summary_excel(
            summary,
            hotel_name=_resolve_hotel_name(),
            output_path=out_path,
        )
        if ok:
            QMessageBox.information(
                self,
                self.tr("Excel Esportato"),
                self.tr("Excel Riepilogo Periodo salvato correttamente in:\n{p}").format(p=res_path),
            )
        else:
            QMessageBox.warning(
                self,
                self.tr("Errore Export Excel"),
                self.tr("Impossibile generare l'Excel del riepilogo:\n{err}").format(err=res_path),
            )

    def open_email_dialog(self) -> None:
        """Genera sia PDF che Excel integrali del periodo e apre `EmailSendDialog` con entrambi gli allegati (`open_email_dialog`)."""
        summary = self._require_summary_data()
        if summary is None:
            return
        hotel_name = _resolve_hotel_name()
        cfg = self._load_msg_config_best_effort()
        ctx = build_night_audit_summary_message_context(summary, hotel_name=hotel_name)
        subject = render_night_audit_template(
            str(cfg.get("summary_email_subject") or DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_SUBJECT),
            ctx,
        )
        body_plain = render_night_audit_template(
            str(cfg.get("summary_email_template") or DEFAULT_NIGHT_AUDIT_SUMMARY_EMAIL_TEMPLATE),
            ctx,
        )
        body_html = (
            "<p>"
            + body_plain.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
            + "</p>"
        )
        recipients = str(cfg.get("email_recipients") or "").strip()

        doc_cli = get_document_service_client()
        attachments: list[str] = []
        ok_pdf, pdf_path, _ = doc_cli.generate_night_audit_summary_pdf(summary, hotel_name=hotel_name)
        if ok_pdf and pdf_path and os.path.isfile(pdf_path):
            attachments.append(pdf_path)
        ok_xls, xls_path, _ = doc_cli.generate_night_audit_summary_excel(summary, hotel_name=hotel_name)
        if ok_xls and xls_path and os.path.isfile(xls_path):
            attachments.append(xls_path)

        dlg = create_email_send_dialog(
            recipients=recipients,
            subject=subject,
            body_html=body_html,
            attachments=attachments,
            parent=self,
        )
        dlg.exec()

    def open_whatsapp_dialog(self) -> None:
        """Genera il PDF integrale del periodo e apre `MessagingSendDialog` precompilato (`open_whatsapp_dialog`)."""
        summary = self._require_summary_data()
        if summary is None:
            return
        hotel_name = _resolve_hotel_name()
        cfg = self._load_msg_config_best_effort()
        ctx = build_night_audit_summary_message_context(summary, hotel_name=hotel_name)
        wa_text = render_night_audit_template(
            str(cfg.get("summary_whatsapp_template") or DEFAULT_NIGHT_AUDIT_SUMMARY_WHATSAPP_TEMPLATE),
            ctx,
        )
        recipients = str(cfg.get("whatsapp_recipients") or "").strip()

        attachment_path: Optional[str] = None
        ok_pdf, pdf_path, _ = get_document_service_client().generate_night_audit_summary_pdf(
            summary,
            hotel_name=hotel_name,
        )
        if ok_pdf and pdf_path and os.path.isfile(pdf_path):
            attachment_path = pdf_path

        dlg = create_messaging_send_dialog(
            recipient=recipients,
            message_text=wa_text,
            attachment_path=attachment_path,
            parent=self,
        )
        dlg.exec()

    def _on_row_double_clicked(self, row: int, _col: int) -> None:
        """Apre la data selezionata nella scheda principale Verifica Giornaliera (`_on_row_double_clicked`).

        Args:
            row (int): Indice riga cliccata.
            _col (int): Indice colonna cliccata.
        """
        if self._on_open_date is None:
            return
        item = self.table.item(row, 0)
        if item is None:
            return
        iso_d = str(item.data(Qt.ItemDataRole.UserRole) or "")
        try:
            target = datetime.strptime(iso_d[:10], "%Y-%m-%d").date()
        except ValueError:
            return
        self._on_open_date(target)

    def cleanup(self) -> None:
        """Arresta in sicurezza eventuali worker asincroni alla chiusura del dialog (`cleanup`)."""
        if self._worker is not None:
            stop_background_task(self._worker, timeout_ms=500, block=False)
            self._worker = None
