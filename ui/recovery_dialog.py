"""Modulo `ui/recovery_dialog.py` dedicato a ripristino database finestra di dialogo (dell'interfaccia grafica PyQt6)."""
import os
from typing import Optional
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QComboBox,
    QPushButton,
    QFileDialog,
    QMessageBox,
    QFrame,
)
from core.config import (
    set_configured_database_path,
    set_fallback_origin_database_path,
)
from core.paths import resource_path
from ui.shell.async_runner import TaskManager


def reconnect_engine(target_path: str) -> None:
    """Riconnette in modo lazy il motore SQLAlchemy al percorso database indicato (`reconnect_engine`).

    Args:
        target_path (str): Percorso o DSN del database Firebird/SQLite di destinazione.
    """
    from core.db.engine import reconnect_engine as _real_reconnect_engine

    _real_reconnect_engine(target_path)


class DatabaseRecoveryDialog(QDialog):
    """Finestra di dialogo modale PyQt6 `DatabaseRecoveryDialog` per la gestione di database ripristino database finestra di dialogo (dell'interfaccia grafica PyQt6).

    Attributes:
        _run_async (bool): Parametro relativo a esecuzione asincrono (`_run_async`).
        unreachable_path: Percorso sul filesystem per unreachable percorso (`unreachable_path`).
        chosen_path (Optional[str]): Percorso sul filesystem per chosen percorso (`chosen_path`).
        _task_manager: Parametro relativo a task asincrono / schedulato gestore (`_task_manager`).
    """

    _run_async: bool = True

    def __init__(self, unreachable_path: str, parent=None) -> None:
        """Inizializza una nuova istanza di `DatabaseRecoveryDialog` configurando lo stato interno e le dipendenze.

        Args:
            unreachable_path (str): Percorso sul filesystem per unreachable percorso (`unreachable_path`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self.unreachable_path = unreachable_path
        self.chosen_path: Optional[str] = None
        self._task_manager = TaskManager(self)

        self.setWindowTitle(self.tr("Database di Rete Non Raggiungibile"))
        self.resize(680, 420)
        self.setWindowIcon(QIcon(resource_path("assets/icon.jpg")))

        self._build_ui()

    def _build_ui(self) -> None:
        """Costruisce e restituisce interfaccia utente (UI) (`_build_ui`) di `DatabaseRecoveryDialog`."""
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        # Warning Header
        header_layout = QHBoxLayout()
        icon_lbl = QLabel("⚠️")
        icon_lbl.setStyleSheet("font-size: 32px;")
        header_text = QLabel(
            self.tr("<b>Impossibile raggiungere il Database Condiviso</b>")
        )
        header_text.setStyleSheet("font-size: 16px; color: #b91c1c;")
        header_layout.addWidget(icon_lbl)
        header_layout.addWidget(header_text)
        header_layout.addStretch()
        layout.addLayout(header_layout)

        # Path details box
        desc_lbl = QLabel(
            self.tr(
                "La cartella di rete o il file specificato non risulta accessibile:\n"
                "<b>{path}</b>\n\n"
                "Ciò può accadere se il computer è disconnesso dalla rete locale, "
                "il Wi-Fi è disattivato, o il server/NAS è momentaneamente spento."
            ).format(path=self.unreachable_path)
        )
        desc_lbl.setWordWrap(True)
        desc_lbl.setStyleSheet(
            "background-color: #fef2f2; border: 1px solid #fecaca; "
            "border-radius: 6px; padding: 12px; color: #1e293b;"
        )
        layout.addWidget(desc_lbl)

        # Backup selection section
        backup_frame = QFrame()
        backup_frame.setStyleSheet(
            "background-color: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px;"
        )
        backup_layout = QVBoxLayout(backup_frame)
        backup_layout.setSpacing(8)

        section_title = QLabel(self.tr("<b>Opzione Consigliata: Seleziona un Backup Locale</b>"))
        section_title.setStyleSheet("color: #0f172a; font-size: 13px;")
        backup_layout.addWidget(section_title)

        from core.db.backup import list_available_backups

        self.backup_combo = QComboBox()
        self.available_backups = list_available_backups()

        if self.available_backups:
            for b in self.available_backups:
                self.backup_combo.addItem(b["display_label"], b["path"])
            backup_layout.addWidget(self.backup_combo)

            self.use_backup_btn = QPushButton(self.tr("Usa Backup Selezionato"))
            self.use_backup_btn.setStyleSheet(
                "background-color: #2563eb; color: #ffffff; font-weight: bold; "
                "padding: 8px 16px; border-radius: 6px;"
            )
            self.use_backup_btn.clicked.connect(self._on_use_backup_clicked)
            backup_layout.addWidget(self.use_backup_btn)
        else:
            no_backup_lbl = QLabel(
                self.tr("<i>Nessun backup automatico trovato nella cartella locale.</i>")
            )
            no_backup_lbl.setStyleSheet("color: #64748b;")
            backup_layout.addWidget(no_backup_lbl)

        layout.addWidget(backup_frame)

        # Alternate Actions Layout
        alt_layout = QHBoxLayout()

        self.retry_btn = QPushButton(self.tr("Riprova Connessione"))
        self.retry_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
        self.retry_btn.clicked.connect(self._on_retry_clicked)

        self.browse_btn = QPushButton(self.tr("Sfoglia Altro Database..."))
        self.browse_btn.clicked.connect(self._on_browse_clicked)

        self.local_default_btn = QPushButton(self.tr("Usa Database Locale Predefinito"))
        self.local_default_btn.clicked.connect(self._on_use_local_default_clicked)

        alt_layout.addWidget(self.retry_btn)
        alt_layout.addWidget(self.browse_btn)
        alt_layout.addWidget(self.local_default_btn)
        layout.addLayout(alt_layout)

        layout.addStretch()

        # Exit action
        bottom_layout = QHBoxLayout()
        bottom_layout.addStretch()
        self.exit_btn = QPushButton(self.tr("Esci dall'Applicazione"))
        self.exit_btn.setStyleSheet("color: #64748b;")
        self.exit_btn.clicked.connect(self.reject)
        bottom_layout.addWidget(self.exit_btn)
        layout.addLayout(bottom_layout)

    def _set_recovery_buttons_enabled(self, enabled: bool) -> None:
        """Imposta e aggiorna ripristino database pulsanti abilitato (`_set_recovery_buttons_enabled`) di `DatabaseRecoveryDialog`.

        Args:
            enabled (bool): Parametro relativo a abilitato (`enabled`).
        """
        for attr in ("use_backup_btn", "retry_btn", "browse_btn", "use_local_btn", "exit_btn"):
            btn = getattr(self, attr, None)
            if btn is not None and hasattr(btn, "setEnabled"):
                btn.setEnabled(enabled)

    def _run_recovery_task(self, key: str, fn, on_done) -> None:
        """Esegue la procedura di ripristino database task asincrono / schedulato (`_run_recovery_task`) di `DatabaseRecoveryDialog`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            fn: Parametro relativo a funzione (`fn`).
            on_done: Parametro relativo a su done (`on_done`).
        """
        if not self._run_async:
            on_done(fn())
            return
        self._set_recovery_buttons_enabled(False)

        def _finish(res) -> None:
            """Esegue l'operazione di completamento (`_finish`) di `DatabaseRecoveryDialog`.

            Args:
                res: Oggetto risultato restituito dall'operazione precedente.
            """
            self._set_recovery_buttons_enabled(True)
            on_done(res)

        self._task_manager.start(
            key,
            fn,
            on_result=_finish,
            error_fallback=lambda exc: (False, str(exc), None),
        )

    def _on_use_backup_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a utilizzo backup cliccato (`_on_use_backup_clicked`) di `DatabaseRecoveryDialog`.
        """
        idx = self.backup_combo.currentIndex()
        if idx < 0:
            return
        selected_path = self.backup_combo.itemData(idx)
        if not selected_path or not os.path.exists(selected_path):
            QMessageBox.critical(
                self,
                self.tr("Errore"),
                self.tr("Il file di backup selezionato non esiste più sul disco."),
            )
            return

        def _work():
            """Esegue l'operazione di work (`_work`) di `DatabaseRecoveryDialog`.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            from core.db.backup import restore_firebird_backup
            from core.db.engine import get_default_database_path

            target_db_path = selected_path
            if selected_path.lower().endswith(".fbk"):
                default_fdb = get_default_database_path()
                ok, res = restore_firebird_backup(selected_path, default_fdb)
                if not ok:
                    return False, str(res), None
                target_db_path = res
            if self.unreachable_path:
                set_fallback_origin_database_path(self.unreachable_path)
            set_configured_database_path(target_db_path)
            reconnect_engine(target_db_path)
            return True, "", target_db_path

        def _done(outcome) -> None:
            """Esegue l'operazione di done (`_done`) di `DatabaseRecoveryDialog`.

            Args:
                outcome: Parametro relativo a esito (`outcome`).
            """
            ok, err, target_db_path = outcome
            if not ok:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Ripristino Backup Firebird"),
                    self.tr("Impossibile ripristinare il backup .fbk:\n{err}").format(err=err),
                )
                return
            self.chosen_path = target_db_path
            self.accept()

        self._run_recovery_task("use_backup", _work, _done)

    def _on_retry_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a nuovo tentativo cliccato (`_on_retry_clicked`) di `DatabaseRecoveryDialog`.
        """
        def _work():
            """Esegue l'operazione di work (`_work`) di `DatabaseRecoveryDialog`.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            from core.db.engine import check_path_accessible

            if check_path_accessible(self.unreachable_path):
                set_fallback_origin_database_path(None)
                set_configured_database_path(self.unreachable_path)
                reconnect_engine(self.unreachable_path)
                return True, "", self.unreachable_path
            return False, "", None

        def _done(outcome) -> None:
            """Esegue l'operazione di done (`_done`) di `DatabaseRecoveryDialog`.

            Args:
                outcome: Parametro relativo a esito (`outcome`).
            """
            ok, _err, chosen = outcome
            if ok:
                self.chosen_path = chosen
                QMessageBox.information(
                    self,
                    self.tr("Connessione Riuscita"),
                    self.tr("Il database condiviso è ora raggiungibile! L'applicazione procederà regolarmente."),
                )
                self.accept()
            else:
                QMessageBox.warning(
                    self,
                    self.tr("Ancora Non Raggiungibile"),
                    self.tr(
                        "Il percorso:\n{path}\nrisulta ancora non accessibile. "
                        "Verificare la connessione di rete e riprovare."
                    ).format(path=self.unreachable_path),
                )

        self._run_recovery_task("retry", _work, _done)

    def _on_browse_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a browse cliccato (`_on_browse_clicked`) di `DatabaseRecoveryDialog`.
        """
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Seleziona Database Firebird o Backup"),
            "",
            self.tr("Database Firebird (*.fdb);;Backup Firebird (*.fbk);;Legacy SQLite (*.db *.sqlite *.sqlite3);;Tutti i file (*.*)"),
        )
        if not file_path:
            return

        def _work():
            """Esegue l'operazione di work (`_work`) di `DatabaseRecoveryDialog`.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            from core.db.backup import restore_firebird_backup
            from core.db.engine import check_path_accessible, get_default_database_path

            target_path = file_path
            if file_path.lower().endswith(".fbk"):
                ok, res = restore_firebird_backup(file_path, get_default_database_path())
                if not ok:
                    return False, "restore", str(res)
                target_path = res
            if check_path_accessible(target_path):
                set_fallback_origin_database_path(None)
                set_configured_database_path(target_path)
                reconnect_engine(target_path)
                return True, "", target_path
            return False, "invalid", ""

        def _done(outcome) -> None:
            """Esegue l'operazione di done (`_done`) di `DatabaseRecoveryDialog`.

            Args:
                outcome: Parametro relativo a esito (`outcome`).
            """
            ok, err_kind, payload = outcome
            if ok:
                self.chosen_path = payload
                self.accept()
            elif err_kind == "restore":
                QMessageBox.critical(
                    self,
                    self.tr("Errore Ripristino Backup"),
                    self.tr("Impossibile ripristinare il backup .fbk:\n{err}").format(err=payload),
                )
            else:
                QMessageBox.critical(
                    self,
                    self.tr("File Non Valido"),
                    self.tr("Impossibile aprire il file selezionato come database Firebird valido."),
                )

        self._run_recovery_task("browse", _work, _done)

    def _on_use_local_default_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a utilizzo locale predefinito cliccato (`_on_use_local_default_clicked`) di `DatabaseRecoveryDialog`.
        """
        def _work():
            """Esegue l'operazione di work (`_work`) di `DatabaseRecoveryDialog`.

            Returns:
                Istanza di `Any` risultante dall'esecuzione.
            """
            from core.db.engine import get_default_database_path

            default_path = get_default_database_path()
            set_fallback_origin_database_path(None)
            set_configured_database_path("")
            reconnect_engine(default_path)
            return True, "", default_path

        def _done(outcome) -> None:
            """Esegue l'operazione di done (`_done`) di `DatabaseRecoveryDialog`.

            Args:
                outcome: Parametro relativo a esito (`outcome`).
            """
            ok, _err, target_path = outcome
            if ok:
                self.chosen_path = target_path
                self.accept()

        self._run_recovery_task("use_local", _work, _done)

    def closeEvent(self, event) -> None:
        """Gestisce l'evento di chiusura della finestra PyQt6 di `DatabaseRecoveryDialog` arrestando eventuali task attivi.

        Args:
            event: Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        self._task_manager.shutdown()
        super().closeEvent(event)
