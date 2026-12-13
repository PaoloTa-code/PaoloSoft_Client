"""Modulo `features/credits_audit/ui/credits_audit_history_widget.py` per il Riepilogo & Storico Periodo Accrediti."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import logging
from typing import Any, Callable, Optional

from PyQt6.QtCore import QDate, Qt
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
from features.credits_audit.domain import (
    DEFAULT_SELECTED_GROUPS,
    GROUP_LABELS_IT,
    TARGET_GROUP_KEYS,
    format_eur_it,
    normalize_selected_groups,
)
from features.credits_audit.message_formatter import (
    build_credits_audit_summary_message_context,
    render_credits_audit_template,
)

logger = logging.getLogger(__name__)


def _fmt_date_it(iso_str: str) -> str:
    """Converte una data ISO `YYYY-MM-DD` in `dd/MM/yyyy` (`_fmt_date_it`).

    Args:
        iso_str (str): Data ISO.

    Returns:
        str: Data formattata.
    """
    raw = str(iso_str or "").strip()[:10]
    try:
        return datetime.strptime(raw, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return raw


class CreditsAuditHistoryWidget(QWidget):
    """Scheda Tab 2 `Riepilogo & Storico Periodo` per il Controllo Accrediti & Incassi (`CreditsAuditHistoryWidget`).

    Attributes:
        _on_open_date (Optional[Callable[[date], None]]): Callback invocata per aprire una data nel Tab 1.
        _summary_data (Optional[dict[str, Any]]): Ultimo riepilogo periodo caricato dal Server.
        _active_worker (Any): Eventuale worker asincrono di sync multi-giorno.
        _group_checks (dict[str, QCheckBox]): Checkbox filtro gruppi.
    """

    def __init__(
        self,
        *,
        on_open_date: Optional[Callable[[date], None]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la scheda Riepilogo & Storico Periodo (`__init__`).

        Args:
            on_open_date (Optional[Callable[[date], None]]): Callback per aprire una data nella scheda giornaliera.
            parent (Optional[QWidget]): Widget genitore PyQt6.
        """
        super().__init__(parent)
        self._on_open_date = on_open_date
        self._summary_data: Optional[dict[str, Any]] = None
        self._active_worker: Any = None
        self._group_checks: dict[str, QCheckBox] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Costruisce i controlli del Riepilogo Periodo (`_setup_ui`)."""
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(8)

        # 1. Toolbar intervallo date & preset
        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)
        today = date.today()
        first_month = today.replace(day=1)

        self.start_edit = QDateEdit()
        self.start_edit.setCalendarPopup(True)
        self.start_edit.setDisplayFormat("dd/MM/yyyy")
        self.start_edit.setDate(QDate(first_month.year, first_month.month, first_month.day))

        self.end_edit = QDateEdit()
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setDisplayFormat("dd/MM/yyyy")
        self.end_edit.setDate(QDate(today.year, today.month, today.day))

        btn_7d = QPushButton(self.tr("Ultimi 7 gg"))
        btn_7d.clicked.connect(lambda: self._apply_preset("7d"))
        btn_month = QPushButton(self.tr("Mese corrente"))
        btn_month.clicked.connect(lambda: self._apply_preset("month"))
        btn_prev_month = QPushButton(self.tr("Mese scorso"))
        btn_prev_month.clicked.connect(lambda: self._apply_preset("prev_month"))

        self.btn_refresh = QPushButton(self.tr("🔄 Aggiorna"))
        self.btn_refresh.clicked.connect(self.refresh)

        self.btn_sync_missing = QPushButton(self.tr("⬇️ Sincronizza mancanti dal PMS"))
        self.btn_sync_missing.setStyleSheet(
            "QPushButton { background-color: #059669; color: white; font-weight: 700; "
            "padding: 5px 12px; border-radius: 6px; border: none; }"
            "QPushButton:hover { background-color: #047857; }"
            "QPushButton:disabled { background-color: #94A3B8; }"
        )
        self.btn_sync_missing.clicked.connect(self.sync_missing_from_pms)

        top_bar.addWidget(QLabel(self.tr("Dal:")))
        top_bar.addWidget(self.start_edit)
        top_bar.addWidget(QLabel(self.tr("Al:")))
        top_bar.addWidget(self.end_edit)
        top_bar.addWidget(btn_7d)
        top_bar.addWidget(btn_month)
        top_bar.addWidget(btn_prev_month)
        top_bar.addStretch()
        top_bar.addWidget(self.btn_refresh)
        top_bar.addWidget(self.btn_sync_missing)
        root.addLayout(top_bar)

        # 2. Filtro gruppi multiselezione (default: Carte & POS + Altri)
        grp_bar = QHBoxLayout()
        grp_bar.setSpacing(10)
        grp_bar.addWidget(QLabel(self.tr("Gruppi inclusi:")))
        default_set = set(DEFAULT_SELECTED_GROUPS)
        for gk in TARGET_GROUP_KEYS:
            cb = QCheckBox(GROUP_LABELS_IT[gk])
            cb.setChecked(gk in default_set)
            cb.toggled.connect(lambda _c: self.refresh())
            self._group_checks[gk] = cb
            grp_bar.addWidget(cb)
        grp_bar.addStretch()
        root.addLayout(grp_bar)

        # Progress bar sync multi-giorno
        self.progress_bar = QProgressBar()
        self.progress_bar.setMaximumHeight(12)
        self.progress_bar.setVisible(False)
        self.progress_lbl = QLabel("")
        self.progress_lbl.setStyleSheet("color: #475569; font-size: 11px;")
        self.progress_lbl.setVisible(False)
        root.addWidget(self.progress_bar)
        root.addWidget(self.progress_lbl)

        # 3. KPI periodo
        kpi_frame = QFrame()
        kpi_frame.setStyleSheet("QFrame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 8px; }")
        kpi_lay = QVBoxLayout(kpi_frame)
        kpi_lay.setContentsMargins(12, 8, 12, 8)
        self.kpi_main_lbl = QLabel(self.tr("Totale PMS: € 0,00   |   Spuntato (Post-it): € 0,00   |   Differenza: € 0,00"))
        self.kpi_main_lbl.setStyleSheet("font-size: 12px; font-weight: 700; color: #0F172A; border: none;")
        self.kpi_sub_lbl = QLabel(self.tr("Giornate chiuse: 0/0   •   Circuiti: —"))
        self.kpi_sub_lbl.setStyleSheet("font-size: 11px; color: #475569; border: none;")
        kpi_lay.addWidget(self.kpi_main_lbl)
        kpi_lay.addWidget(self.kpi_sub_lbl)
        root.addWidget(kpi_frame)

        # 4. Tabella Giorni del Periodo
        self.days_table = QTableWidget(0, 8)
        self.days_table.setHorizontalHeaderLabels(
            [
                self.tr("Data"),
                self.tr("Stato"),
                self.tr("Righe Spuntate"),
                self.tr("Totale PMS €"),
                self.tr("Spuntato €"),
                self.tr("Delta €"),
                self.tr("Circuiti Spuntati"),
                self.tr("Note"),
            ]
        )
        self.days_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.days_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.days_table.verticalHeader().setVisible(False)
        self.days_table.cellDoubleClicked.connect(self._on_row_double_clicked)
        hdr = self.days_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.days_table, 1)

        # 5. Barra azioni export/invio periodo
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.btn_export_pdf = QPushButton(self.tr("📄 Esporta PDF Periodo..."))
        self.btn_export_pdf.clicked.connect(self.export_summary_pdf)
        self.btn_export_excel = QPushButton(self.tr("📊 Esporta Excel Periodo..."))
        self.btn_export_excel.clicked.connect(self.export_summary_excel)
        self.btn_send_email = QPushButton(self.tr("✉️ Invia Email Periodo..."))
        self.btn_send_email.clicked.connect(self.send_summary_email)
        self.btn_send_wa = QPushButton(self.tr("💬 Invia WhatsApp Periodo..."))
        self.btn_send_wa.clicked.connect(self.send_summary_whatsapp)
        foot.addWidget(self.btn_export_pdf)
        foot.addWidget(self.btn_export_excel)
        foot.addSpacing(8)
        foot.addWidget(self.btn_send_email)
        foot.addWidget(self.btn_send_wa)
        foot.addStretch()
        root.addLayout(foot)

    def _selected_groups(self) -> list[str]:
        """Restituisce i gruppi selezionati nelle checkbox (`_selected_groups`).

        Returns:
            list[str]: Elenco chiavi gruppo attive.
        """
        picked = [gk for gk in TARGET_GROUP_KEYS if self._group_checks[gk].isChecked()]
        return list(normalize_selected_groups(picked, default=DEFAULT_SELECTED_GROUPS))

    def _apply_preset(self, kind: str) -> None:
        """Applica un preset rapido alle date del periodo (`_apply_preset`).

        Args:
            kind (str): `'7d'`, `'month'` oppure `'prev_month'`.
        """
        today = date.today()
        if kind == "7d":
            s = today - timedelta(days=6)
            e = today
        elif kind == "month":
            s = today.replace(day=1)
            e = today
        else:
            first_this = today.replace(day=1)
            e = first_this - timedelta(days=1)
            s = e.replace(day=1)
        self.start_edit.setDate(QDate(s.year, s.month, s.day))
        self.end_edit.setDate(QDate(e.year, e.month, e.day))
        self.refresh()

    def _date_range(self) -> tuple[date, date]:
        """Restituisce l'intervallo `(start_date, end_date)` selezionato (`_date_range`).

        Returns:
            tuple[date, date]: Coppia ordinata di date.
        """
        qs = self.start_edit.date()
        qe = self.end_edit.date()
        d1 = date(qs.year(), qs.month(), qs.day())
        d2 = date(qe.year(), qe.month(), qe.day())
        return (min(d1, d2), max(d1, d2))

    def refresh(self) -> None:
        """Ricarica dal Server il riepilogo del periodo selezionato (`refresh`)."""
        s_d, e_d = self._date_range()
        try:
            summary = get_core_service_client().get_credits_audit_summary(
                s_d,
                e_d,
                groups=self._selected_groups(),
            )
            self._apply_summary(summary)
        except Exception as exc:
            logger.debug("Unable to load credits audit summary: %s", exc)

    def _apply_summary(self, summary: dict[str, Any]) -> None:
        """Popola KPI e tabella giornaliera con il riepilogo ricevuto (`_apply_summary`).

        Args:
            summary (dict[str, Any]): Payload riepilogo periodo.
        """
        self._summary_data = summary
        pms_c = int(summary.get("total_pms_cents") or 0)
        chk_c = int(summary.get("total_checked_cents") or 0)
        delta_c = int(summary.get("delta_cents") or 0)
        self.kpi_main_lbl.setText(
            self.tr("Totale PMS: {pms}   |   Spuntato (Post-it): {chk}   |   Differenza: {delta}").format(
                pms=format_eur_it(pms_c),
                chk=format_eur_it(chk_c),
                delta=format_eur_it(delta_c),
            )
        )
        methods = summary.get("by_method") or []
        m_str = " • ".join(
            f"{m.get('method_name')}: {format_eur_it(int(m.get('checked_cents') or 0))}"
            for m in methods[:5]
        ) or "—"
        self.kpi_sub_lbl.setText(
            self.tr("Giornate chiuse: {c}/{t} (mancanti: {m})   •   Anomalie manuali: {u}   •   Circuiti: {circ}").format(
                c=int(summary.get("closed_days") or 0),
                t=int(summary.get("total_days") or 0),
                m=int(summary.get("missing_days") or 0),
                u=int(summary.get("unmatched_count") or 0),
                circ=m_str,
            )
        )

        days = summary.get("days") or []
        self.days_table.setRowCount(len(days))
        for r_idx, d in enumerate(days):
            iso_d = str(d.get("audit_date") or "")
            st = str(d.get("status") or "MISSING")
            st_lbl = "Chiusa ✅" if st == "CLOSED" else ("Aperta" if st == "OPEN" else "Mancante")
            d_item = QTableWidgetItem(_fmt_date_it(iso_d))
            d_item.setData(Qt.ItemDataRole.UserRole, iso_d)
            self.days_table.setItem(r_idx, 0, d_item)
            self.days_table.setItem(r_idx, 1, QTableWidgetItem(st_lbl))
            self.days_table.setItem(
                r_idx,
                2,
                QTableWidgetItem(f"{int(d.get('checked_count') or 0)}/{int(d.get('items_count') or 0)}"),
            )
            self.days_table.setItem(r_idx, 3, QTableWidgetItem(format_eur_it(int(d.get("total_pms_cents") or 0))))
            self.days_table.setItem(r_idx, 4, QTableWidgetItem(format_eur_it(int(d.get("total_checked_cents") or 0))))
            self.days_table.setItem(r_idx, 5, QTableWidgetItem(format_eur_it(int(d.get("delta_cents") or 0))))
            self.days_table.setItem(r_idx, 6, QTableWidgetItem(str(d.get("post_it_breakdown") or "")))
            self.days_table.setItem(r_idx, 7, QTableWidgetItem(str(d.get("notes") or "")))

    def _on_row_double_clicked(self, row: int, _col: int) -> None:
        """Apre nel Tab 1 la data selezionata con doppio clic (`_on_row_double_clicked`).

        Args:
            row (int): Indice riga.
            _col (int): Indice colonna.
        """
        it = self.days_table.item(row, 0)
        if it is None or self._on_open_date is None:
            return
        iso_d = str(it.data(Qt.ItemDataRole.UserRole) or "")
        try:
            dt = datetime.strptime(iso_d[:10], "%Y-%m-%d").date()
            self._on_open_date(dt)
        except ValueError:
            pass

    def sync_missing_from_pms(self) -> None:
        """Sincronizza in background dal PMS le giornate mancanti o aperte nel periodo (`sync_missing_from_pms`)."""
        if self._active_worker is not None:
            stop_background_task(self._active_worker, timeout_ms=500, block=False)
            self._active_worker = None

        s_d, e_d = self._date_range()
        groups = self._selected_groups()
        self.btn_sync_missing.setEnabled(False)
        self.progress_bar.setRange(0, 5)
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.progress_lbl.setText(self.tr("Sincronizzazione giornate mancanti da TeamSystem PMS..."))
        self.progress_lbl.setVisible(True)

        def _task(progress_cb=None):
            return get_core_service_client().sync_credits_audit_summary_missing(
                s_d,
                e_d,
                groups=groups,
                include_open_sessions=True,
                progress_cb=progress_cb,
            )

        def _on_prog(step: int, total: int, msg: str) -> None:
            self.progress_bar.setRange(0, max(1, int(total or 5)))
            self.progress_bar.setValue(min(int(step or 0), max(1, int(total or 5))))
            if msg:
                self.progress_lbl.setText(msg)

        def _on_done(res: dict[str, Any]) -> None:
            self.btn_sync_missing.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.progress_lbl.setVisible(False)
            self._active_worker = None
            if isinstance(res, dict):
                self._apply_summary(res)

        def _on_err(err: Any) -> None:
            self.btn_sync_missing.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.progress_lbl.setVisible(False)
            self._active_worker = None
            QMessageBox.warning(self, self.tr("Errore sincronizzazione"), str(err))

        worker = create_background_task(
            _task,
            pass_progress_cb=True,
            parent=self,
        )
        worker.step_progress.connect(_on_prog)
        worker.result_ready.connect(_on_done)
        worker.error.connect(_on_err)
        worker.finished.connect(worker.deleteLater)
        self._active_worker = worker
        worker.start()

    def export_summary_pdf(self) -> None:
        """Esporta il PDF A4 Landscape del riepilogo periodo (`export_summary_pdf`)."""
        if not self._summary_data:
            return
        s_iso = str(self._summary_data.get("start_date") or "").replace("-", "")[:8]
        e_iso = str(self._summary_data.get("end_date") or s_iso).replace("-", "")[:8]
        path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva PDF Riepilogo Accrediti"),
            f"Riepilogo_Accrediti_{s_iso}_{e_iso}.pdf",
            "PDF (*.pdf)",
        )
        if not path:
            return
        ok, res, _raw = get_document_service_client().generate_credits_audit_summary_pdf(
            self._summary_data,
            output_path=path,
        )
        if not ok:
            QMessageBox.warning(self, self.tr("Errore export PDF"), str(res))
        else:
            QMessageBox.information(self, self.tr("PDF Esportato"), self.tr("Salvato in:\n{p}").format(p=res))

    def export_summary_excel(self) -> None:
        """Esporta il file `.xlsx` a 4 fogli del riepilogo periodo (`export_summary_excel`)."""
        if not self._summary_data:
            return
        s_iso = str(self._summary_data.get("start_date") or "").replace("-", "")[:8]
        e_iso = str(self._summary_data.get("end_date") or s_iso).replace("-", "")[:8]
        path, _ = QFileDialog.getSaveFileName(
            self,
            self.tr("Salva Excel Riepilogo Accrediti"),
            f"Riepilogo_Accrediti_{s_iso}_{e_iso}.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        ok, res, _raw = get_document_service_client().generate_credits_audit_summary_excel(
            self._summary_data,
            output_path=path,
        )
        if not ok:
            QMessageBox.warning(self, self.tr("Errore export Excel"), str(res))
        else:
            QMessageBox.information(self, self.tr("Excel Esportato"), self.tr("Salvato in:\n{p}").format(p=res))

    def send_summary_email(self) -> None:
        """Apre il dialogo di invio Email con PDF + Excel allegati del riepilogo periodo (`send_summary_email`)."""
        if not self._summary_data:
            return
        ok_p, pdf_path, _b1 = get_document_service_client().generate_credits_audit_summary_pdf(self._summary_data)
        ok_x, xlsx_path, _b2 = get_document_service_client().generate_credits_audit_summary_excel(self._summary_data)
        attachments: list[str] = []
        if ok_p and pdf_path:
            attachments.append(pdf_path)
        if ok_x and xlsx_path:
            attachments.append(xlsx_path)

        cfg = get_core_service_client().get_credits_audit_config() or {}
        ctx = build_credits_audit_summary_message_context(self._summary_data)
        subj = render_credits_audit_template(cfg.get("summary_email_subject") or "Riepilogo Accrediti {periodo}", ctx)
        body = render_credits_audit_template(cfg.get("summary_email_template") or "", ctx)
        dlg = create_email_send_dialog(
            parent=self,
            to_email=str(cfg.get("email_recipients") or ""),
            subject=subj,
            body=body,
            attachments=attachments,
        )
        dlg.exec()

    def send_summary_whatsapp(self) -> None:
        """Apre il dialogo di invio WhatsApp con PDF allegato del riepilogo periodo (`send_summary_whatsapp`)."""
        if not self._summary_data:
            return
        ok_p, pdf_path, _b1 = get_document_service_client().generate_credits_audit_summary_pdf(self._summary_data)
        cfg = get_core_service_client().get_credits_audit_config() or {}
        ctx = build_credits_audit_summary_message_context(self._summary_data)
        text = render_credits_audit_template(cfg.get("summary_whatsapp_template") or "", ctx)
        dlg = create_messaging_send_dialog(
            parent=self,
            phone=str(cfg.get("whatsapp_recipients") or ""),
            message=text,
            attachments=[pdf_path] if (ok_p and pdf_path) else [],
        )
        dlg.exec()
