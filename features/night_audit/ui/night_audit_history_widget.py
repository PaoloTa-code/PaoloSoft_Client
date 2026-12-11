"""Modulo `features/night_audit/ui/night_audit_history_widget.py` per la consultazione dello Storico Verifiche."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Callable, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.service_ports import get_core_service_client
from core.ui_ports import create_background_task, stop_background_task
from features.night_audit.domain import STATUS_CLOSED, format_eur_it


class NightAuditHistoryWidget(QWidget):
    """Widget PyQt6 per la consultazione dello storico delle chiusure notturne salvate su Firebird 5.0 (`NightAuditHistoryWidget`).

    Attributes:
        _on_open_date (Optional[Callable[[date], None]]): Callback invocata al doppio clic su una data per aprirla nel Tab 1.
        _sessions (list[dict[str, Any]]): Elenco sessioni storiche caricate dal Server.
        _worker (Any): Eventuale worker asincrono di caricamento in esecuzione.
    """

    def __init__(
        self,
        *,
        on_open_date: Optional[Callable[[date], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il widget storico con filtri periodo, barra KPI e tabella cliccabile (`__init__`).

        Args:
            on_open_date (Optional[Callable[[date], None]]): Callback invocata per riaprire una data in Verifica Giornaliera.
            parent (Optional[QWidget]): Widget genitore opzionale.
        """
        super().__init__(parent)
        self._on_open_date = on_open_date
        self._sessions: list[dict[str, Any]] = []
        self._worker: Any = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Costruisce filtri di periodo, KPI aggregati e tabella storico (`_setup_ui`)."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        # Barra filtri periodo
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(8)

        today = date.today()
        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.start_date_edit.setDate(QDate(today.year, today.month, today.day).addDays(-30))

        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.end_date_edit.setDate(QDate(today.year, today.month, today.day))

        btn_7d = QPushButton(self.tr("Ultimi 7 giorni"))
        btn_7d.clicked.connect(lambda: self._apply_preset_days(7))
        btn_30d = QPushButton(self.tr("Ultimi 30 giorni"))
        btn_30d.clicked.connect(lambda: self._apply_preset_days(30))
        btn_month = QPushButton(self.tr("Mese corrente"))
        btn_month.clicked.connect(self._apply_preset_current_month)

        self.chk_anomalies = QCheckBox(self.tr("Solo giornate con anomalie"))
        self.chk_anomalies.toggled.connect(lambda _c: self.refresh())

        self.btn_refresh = QPushButton(self.tr("🔄 Aggiorna storico"))
        self.btn_refresh.clicked.connect(self.refresh)

        filter_bar.addWidget(QLabel(self.tr("Dal:")))
        filter_bar.addWidget(self.start_date_edit)
        filter_bar.addWidget(QLabel(self.tr("Al:")))
        filter_bar.addWidget(self.end_date_edit)
        filter_bar.addWidget(btn_7d)
        filter_bar.addWidget(btn_30d)
        filter_bar.addWidget(btn_month)
        filter_bar.addWidget(self.chk_anomalies)
        filter_bar.addStretch()
        filter_bar.addWidget(self.btn_refresh)
        layout.addLayout(filter_bar)

        # Barra KPI periodo
        kpi_frame = QFrame()
        kpi_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 6px; }"
        )
        kpi_lay = QHBoxLayout(kpi_frame)
        kpi_lay.setContentsMargins(12, 8, 12, 8)
        self.kpi_days_lbl = QLabel(self.tr("Giornate: 0"))
        self.kpi_days_lbl.setStyleSheet("font-weight: 700; color: #0F172A; border: none;")
        self.kpi_checked_lbl = QLabel(self.tr("Totale Post-it periodo: € 0,00"))
        self.kpi_checked_lbl.setStyleSheet("font-weight: 700; color: #854D0E; border: none;")
        self.kpi_pms_lbl = QLabel(self.tr("Totale PMS periodo: € 0,00"))
        self.kpi_pms_lbl.setStyleSheet("font-weight: 600; color: #334155; border: none;")
        self.kpi_anom_lbl = QLabel(self.tr("Giornate con anomalie: 0"))
        self.kpi_anom_lbl.setStyleSheet("font-weight: 600; color: #B45309; border: none;")
        kpi_lay.addWidget(self.kpi_days_lbl)
        kpi_lay.addSpacing(18)
        kpi_lay.addWidget(self.kpi_checked_lbl)
        kpi_lay.addSpacing(18)
        kpi_lay.addWidget(self.kpi_pms_lbl)
        kpi_lay.addSpacing(18)
        kpi_lay.addWidget(self.kpi_anom_lbl)
        kpi_lay.addStretch()
        layout.addWidget(kpi_frame)

        # Tabella storico
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(
            [
                self.tr("Data"),
                self.tr("Stato"),
                self.tr("Spuntati"),
                self.tr("Totale Post-it"),
                self.tr("Totale PMS"),
                self.tr("Differenza"),
                self.tr("Avvisi Reparto"),
                self.tr("Biglietti Mancanti"),
                self.tr("Ultimo Sync"),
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
        self.table.cellDoubleClicked.connect(self._on_row_double_clicked)
        layout.addWidget(self.table, 1)

        hint = QLabel(self.tr("💡 Fai doppio clic su una giornata per riaprirla nella scheda Verifica Giornaliera."))
        hint.setStyleSheet("color: #64748B; font-size: 11px;")
        layout.addWidget(hint)

    def _apply_preset_days(self, days: int) -> None:
        """Imposta il range sugli ultimi `days` giorni e aggiorna la tabella (`_apply_preset_days`).

        Args:
            days (int): Ampiezza dell'intervallo in giorni.
        """
        today = date.today()
        start = today - timedelta(days=days)
        self.start_date_edit.setDate(QDate(start.year, start.month, start.day))
        self.end_date_edit.setDate(QDate(today.year, today.month, today.day))
        self.refresh()

    def _apply_preset_current_month(self) -> None:
        """Imposta il range sul mese solare corrente e aggiorna la tabella (`_apply_preset_current_month`)."""
        today = date.today()
        self.start_date_edit.setDate(QDate(today.year, today.month, 1))
        self.end_date_edit.setDate(QDate(today.year, today.month, today.day))
        self.refresh()

    def refresh(self) -> None:
        """Carica in modo asincrono lo storico verifiche dal Server (`refresh`)."""
        qd_start = self.start_date_edit.date()
        qd_end = self.end_date_edit.date()
        start_d = date(qd_start.year(), qd_start.month(), qd_start.day())
        end_d = date(qd_end.year(), qd_end.month(), qd_end.day())
        only_anom = self.chk_anomalies.isChecked()

        if self._worker is not None:
            stop_background_task(self._worker, timeout_ms=500, block=False)
            self._worker = None

        self.btn_refresh.setEnabled(False)

        def _fetch() -> list[dict[str, Any]]:
            """Interroga in background l'endpoint storico sessioni sul Server (`_fetch`).

            Returns:
                list[dict[str, Any]]: Elenco riepilogativo delle sessioni trovate.
            """
            client = get_core_service_client()
            return client.list_night_audit_sessions(
                start_date=start_d,
                end_date=end_d,
                only_with_anomalies=only_anom,
                limit=365,
            )

        worker = create_background_task(_fetch, parent=self)
        worker.result_ready.connect(self._on_loaded)
        worker.error.connect(self._on_load_error)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def _on_loaded(self, sessions: list[dict[str, Any]]) -> None:
        """Popola la tabella storico e i KPI aggregati (`_on_loaded`).

        Args:
            sessions (list[dict[str, Any]]): Sessioni restituite dall'endpoint `/api/v1/night-audit/sessions`.
        """
        self.btn_refresh.setEnabled(True)
        self._worker = None
        self._sessions = list(sessions or [])
        self.table.setRowCount(0)

        sum_checked = 0
        sum_pms = 0
        anom_days = 0

        for row_idx, sess in enumerate(self._sessions):
            self.table.insertRow(row_idx)
            iso_d = str(sess.get("audit_date") or "")
            try:
                date_it = datetime.strptime(iso_d[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
            except ValueError:
                date_it = iso_d

            status = str(sess.get("status") or "OPEN").upper()
            status_lbl = self.tr("Chiuso ✅") if status == STATUS_CLOSED else self.tr("In corso")

            tot = sess.get("totals") or {}
            chk_c = int(tot.get("checked_target_cents") or 0)
            pms_c = int(tot.get("pms_target_cents") or 0)
            delta_c = int(tot.get("delta_cents") or (chk_c - pms_c))
            chk_cnt = int(tot.get("checked_count") or 0)
            tot_cnt = int(tot.get("total_target_count") or 0)
            mis_cnt = int(tot.get("mismatch_count") or 0)
            unm_cnt = int(tot.get("unmatched_tickets_count") or 0)

            sum_checked += chk_c
            sum_pms += pms_c
            has_anom = delta_c != 0 or mis_cnt > 0 or unm_cnt > 0 or chk_cnt != tot_cnt
            if has_anom:
                anom_days += 1

            synced_raw = str(sess.get("synced_at") or "").replace("T", " ")[:16]

            vals = [
                date_it,
                status_lbl,
                f"{chk_cnt}/{tot_cnt}",
                format_eur_it(chk_c),
                format_eur_it(pms_c),
                format_eur_it(delta_c),
                str(mis_cnt),
                str(unm_cnt),
                synced_raw or "—",
            ]
            for col_idx, text in enumerate(vals):
                item = QTableWidgetItem(text)
                if col_idx == 0:
                    item.setData(Qt.ItemDataRole.UserRole, iso_d)
                if col_idx in (1, 2, 6, 7):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                elif col_idx in (3, 4, 5):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if col_idx == 5 and delta_c != 0:
                    item.setForeground(QColor("#B45309"))
                elif col_idx == 6 and mis_cnt > 0:
                    item.setForeground(QColor("#DC2626"))
                elif col_idx == 7 and unm_cnt > 0:
                    item.setForeground(QColor("#DC2626"))
                self.table.setItem(row_idx, col_idx, item)

        self.kpi_days_lbl.setText(self.tr("Giornate: {n}").format(n=len(self._sessions)))
        self.kpi_checked_lbl.setText(self.tr("Totale Post-it periodo: {val}").format(val=format_eur_it(sum_checked)))
        self.kpi_pms_lbl.setText(self.tr("Totale PMS periodo: {val}").format(val=format_eur_it(sum_pms)))
        self.kpi_anom_lbl.setText(self.tr("Giornate con anomalie: {n}").format(n=anom_days))

    def _on_load_error(self, err: Any) -> None:
        """Mostra un avviso non bloccante in caso di errore caricamento storico (`_on_load_error`).

        Args:
            err (Any): Eccezione o messaggio di errore.
        """
        self.btn_refresh.setEnabled(True)
        self._worker = None
        QMessageBox.warning(
            self,
            self.tr("Errore Storico"),
            self.tr("Impossibile caricare lo storico verifiche:\n{err}").format(err=str(err)),
        )

    def _on_row_double_clicked(self, row: int, _col: int) -> None:
        """Apre la data selezionata nella scheda principale di verifica (`_on_row_double_clicked`).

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
        """Arresta in sicurezza eventuali worker in esecuzione alla chiusura del dialog (`cleanup`)."""
        if self._worker is not None:
            stop_background_task(self._worker, timeout_ms=500, block=False)
            self._worker = None
