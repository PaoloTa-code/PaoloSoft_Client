"""Modulo `ui/shell/tray_notifier.py` dedicato a System Tray notificatore (della shell principale PyQt6)."""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

from api_sdk.client_config import is_http_thin_client
from core.config import (
    get_service_endpoint,
    get_tray_notifications_config,
    is_local_service_url,
)
from core.paths import resource_path
from microservices.clients import CoreApiClient
from ui.shell.async_runner import BackgroundTask, stop_background_task

logger = logging.getLogger(__name__)


class TrayNotificationController(QObject):
    """Coordinatore operativo `TrayNotificationController` responsabile di System Tray notifica controller (della shell principale PyQt6).

    Attributes:
        _on_open_app: Parametro relativo a su apertura applicazione (`_on_open_app`).
        _on_open_scheduler: Parametro relativo a su apertura scheduler (`_on_open_scheduler`).
        _on_open_microservices: Parametro relativo a su apertura microservizi (`_on_open_microservices`).
        _on_check_options_now: Parametro relativo a su verifica opzioni immediatamente (`_on_check_options_now`).
        _on_exit: Parametro relativo a su uscita (`_on_exit`).
        _notified_ids (set[int]): Parametro relativo a notified ID (`_notified_ids`).
        _notified_outbox_keys (set[str]): Parametro relativo a notified coda di invio outbox chiavi (`_notified_outbox_keys`).
        _offline_streak (int): Parametro relativo a offline streak (`_offline_streak`).
        _last_offline_alert_at (Optional[float]): Data o timestamp di riferimento per ultimo offline alert at (`_last_offline_alert_at`).
        _worker (Optional[BackgroundTask]): Parametro relativo a thread worker (`_worker`).
        _service_start_worker (Optional[BackgroundTask]): Parametro relativo a servizio avvio thread worker (`_service_start_worker`).
        timer: Parametro relativo a timer (`timer`).
    """

    def __init__(
        self,
        *,
        on_open_app: Optional[Callable[[], None]] = None,
        on_open_scheduler: Optional[Callable[[], None]] = None,
        on_open_microservices: Optional[Callable[[], None]] = None,
        on_check_options_now: Optional[Callable[[], None]] = None,
        on_exit: Optional[Callable[[], None]] = None,
        parent: Optional[QObject] = None,
    ) -> None:
        """Inizializza una nuova istanza di `TrayNotificationController` configurando lo stato interno e le dipendenze.

        Args:
            on_open_app (Optional[Callable[[], None]]): Parametro relativo a su apertura applicazione (`on_open_app`).
            on_open_scheduler (Optional[Callable[[], None]]): Parametro relativo a su apertura scheduler (`on_open_scheduler`).
            on_open_microservices (Optional[Callable[[], None]]): Parametro relativo a su apertura microservizi (`on_open_microservices`).
            on_check_options_now (Optional[Callable[[], None]]): Parametro relativo a su verifica opzioni immediatamente (`on_check_options_now`).
            on_exit (Optional[Callable[[], None]]): Parametro relativo a su uscita (`on_exit`).
            parent (Optional[QObject]): Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
        """
        super().__init__(parent)
        self._on_open_app = on_open_app
        self._on_open_scheduler = on_open_scheduler
        self._on_open_microservices = on_open_microservices
        self._on_check_options_now = on_check_options_now
        self._on_exit = on_exit

        self._notified_ids: set[int] = set()
        self._notified_outbox_keys: set[str] = set()
        self._offline_streak: int = 0
        self._last_offline_alert_at: Optional[float] = None
        self._worker: Optional[BackgroundTask] = None
        self._service_start_worker: Optional[BackgroundTask] = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll_async)

        self.tray_icon: Optional[QSystemTrayIcon] = None
        self._menu: Optional[QMenu] = None
        self._status_action: Optional[QAction] = None
        self._start_services_action: Optional[QAction] = None

        self._init_tray_icon()

    def _init_tray_icon(self) -> None:
        """Avvia, configura o prepara System Tray icona (`_init_tray_icon`) di `TrayNotificationController`.
        """
        icon_path = resource_path("assets/icon.jpg")
        icon = QIcon(icon_path)
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip(self.tr("PaoloSoft — Monitoraggio Automazioni"))

        menu = QMenu()
        status_act = menu.addAction(self.tr("PaoloSoft — Monitoraggio attivo"))
        status_act.setEnabled(False)
        menu.addSeparator()

        start_svc_act = None
        if not is_http_thin_client():
            start_svc_act = menu.addAction(self.tr("▶ Avvia Servizi PaoloSoft2 ora"))
            start_svc_act.triggered.connect(self._on_start_services_now)

        if self._on_open_app is not None:
            open_act = menu.addAction(self.tr("Apri PaoloSoft"))
            open_act.triggered.connect(self._on_open_app)
        if self._on_open_scheduler is not None:
            sch_act = menu.addAction(self.tr("Task Schedulati (Windows)..."))
            sch_act.triggered.connect(self._on_open_scheduler)
        if self._on_open_microservices is not None:
            ms_act = menu.addAction(self.tr("Microservizi & Cronologia Job..."))
            ms_act.triggered.connect(self._on_open_microservices)
        if self._on_check_options_now is not None:
            opt_act = menu.addAction(self.tr("Controlla Opzioni PMS ora"))
            opt_act.triggered.connect(self._on_check_options_now)

        ack_act = menu.addAction(self.tr("Segna tutte le notifiche come lette"))
        ack_act.triggered.connect(self.acknowledge_all_alerts)
        menu.addSeparator()

        if self._on_exit is not None:
            exit_act = menu.addAction(self.tr("Esci"))
            exit_act.triggered.connect(self._on_exit)

        tray.setContextMenu(menu)
        tray.messageClicked.connect(self._on_message_clicked)
        tray.activated.connect(self._on_tray_activated)

        self._menu = menu
        self._status_action = status_act
        self._start_services_action = start_svc_act
        self.tray_icon = tray

    def start(self) -> None:
        """Esegue l'operazione di avvio (`start`) di `TrayNotificationController`."""
        cfg = get_tray_notifications_config()
        if not cfg["tray_enabled"]:
            self.stop()
            return
        if self.tray_icon is not None and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()
        interval_ms = max(5, int(cfg["tray_poll_seconds"])) * 1000
        self.timer.start(interval_ms)

    def stop(self) -> None:
        """Esegue l'operazione di arresto (`stop`) di `TrayNotificationController`."""
        try:
            self.timer.stop()
        except Exception:
            pass
        self._worker = stop_background_task(self._worker)
        self._service_start_worker = stop_background_task(self._service_start_worker)
        if self.tray_icon is not None:
            try:
                self.tray_icon.hide()
            except Exception:
                pass

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """Gestisce l'evento o il callback relativo a System Tray activated (`_on_tray_activated`) di `TrayNotificationController`.

        Args:
            reason (QSystemTrayIcon.ActivationReason): Parametro relativo a motivazione (`reason`).
        """
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            if self._on_open_app is not None:
                self._on_open_app()

    def _on_message_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a messaggio cliccato (`_on_message_clicked`) di `TrayNotificationController`.
        """
        if self._on_open_microservices is not None:
            self._on_open_microservices()
        elif self._on_open_app is not None:
            self._on_open_app()

    def _on_start_services_now(self) -> None:
        """Gestisce l'evento o il callback relativo a avvio servizi immediatamente (`_on_start_services_now`) di `TrayNotificationController`.
        """
        if is_http_thin_client():
            return
        if self._service_start_worker is not None and self._service_start_worker.isRunning():
            return
        from services.scheduler.supervisor import LocalServicesSupervisor

        worker = BackgroundTask(
            lambda: LocalServicesSupervisor.ensure_running(wait_ready=True, start_tray_agent=False),
            error_fallback=lambda exc: {"ok": False, "error": str(exc)},
            parent=self,
        )
        worker.result_ready.connect(self._on_start_services_finished)
        worker.finished.connect(worker.deleteLater)
        self._service_start_worker = worker
        worker.start()

    def _on_start_services_finished(self, res: dict[str, Any]) -> None:
        """Gestisce l'evento o il callback relativo a avvio servizi completato (`_on_start_services_finished`) di `TrayNotificationController`.

        Args:
            res (dict[str, Any]): Oggetto risultato restituito dall'operazione precedente.
        """
        self._service_start_worker = None
        if self.tray_icon is None:
            return
        if res.get("ok"):
            self._offline_streak = 0
            started = ", ".join(res.get("started") or []) or "già attivi"
            self.tray_icon.showMessage(
                self.tr("PaoloSoft — Servizi attivi"),
                self.tr("Microservizi PaoloSoft verificati ({started}).").format(started=started),
                QSystemTrayIcon.MessageIcon.Information,
                6000,
            )
            self.poll_async()
        else:
            self.tray_icon.showMessage(
                self.tr("PaoloSoft — Avvio servizi non riuscito"),
                self.tr("Apri PaoloSoft2 per avviare i servizi e verificare i log."),
                QSystemTrayIcon.MessageIcon.Warning,
                8000,
            )

    @staticmethod
    def fetch_unacknowledged_runs(*, include_success: bool = False) -> list[dict[str, Any]]:
        """Recupera e restituisce non confermate esecuzioni (`fetch_unacknowledged_runs`) di `TrayNotificationController`.

        Args:
            include_success (bool): Flag booleano di controllo per inclusione success (`include_success`).

        Returns:
            list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        local_core = (not is_http_thin_client()) and is_local_service_url(get_service_endpoint("core_api"))
        try:
            return CoreApiClient().list_job_runs(
                limit=15,
                unacknowledged=True,
                include_success_notifications=include_success,
            )
        except Exception:
            if not local_core:
                return []
            from core.db.job_runs import JobRunStore

            return JobRunStore.list_unacknowledged_notifications(
                include_success=include_success,
                limit=15,
            )

    @classmethod
    def fetch_health_and_outbox_snapshot(cls) -> dict[str, Any]:
        """Recupera e restituisce stato di salute (/health) e coda di invio outbox snapshot (`fetch_health_and_outbox_snapshot`) di `TrayNotificationController`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        local_core = (not is_http_thin_client()) and is_local_service_url(get_service_endpoint("core_api"))
        local_msg = is_local_service_url(get_service_endpoint("messaging"))
        health_ok = True
        messaging_ok = True
        outbox_items: list[dict[str, Any]] = []

        try:
            client = CoreApiClient(max_retries=0)
            sys_h = client.system_health(timeout=2.5)
            svcs = sys_h.get("services") or {}
            msg_entry = svcs.get("messaging") or {}
            if local_msg and not bool(msg_entry.get("reachable", True)):
                messaging_ok = False
            outbox_items = client.list_pending_deliveries(status="PENDING,FAILED_EXPIRED", limit=50)
        except Exception:
            if local_core:
                health_ok = False
                try:
                    from core.db.delivery_outbox import DeliveryOutboxStore

                    outbox_items = DeliveryOutboxStore.list_items(status="PENDING,FAILED_EXPIRED", limit=50)
                except Exception:
                    outbox_items = []
            else:
                outbox_items = []

        return {
            "health_ok": health_ok,
            "messaging_ok": messaging_ok,
            "local_core": local_core,
            "outbox_items": outbox_items,
        }

    def poll_async(self) -> None:
        """Esegue l'operazione di interrogazione periodica asincrono (`poll_async`) di `TrayNotificationController`.
        """
        cfg = get_tray_notifications_config()
        if not cfg["tray_enabled"]:
            return
        if self._worker is not None and self._worker.isRunning():
            return
        inc_success = bool(cfg["notify_on_success"])
        worker = BackgroundTask(
            lambda: {
                "runs": self.fetch_unacknowledged_runs(include_success=inc_success),
                **self.fetch_health_and_outbox_snapshot(),
            },
            error_fallback=lambda _exc: {"runs": [], "health_ok": True, "messaging_ok": True, "outbox_items": []},
            parent=self,
        )
        worker.result_ready.connect(self._process_polled_snapshot)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        worker.start()

    def poll_sync(self, *, check_health_and_outbox: bool = False) -> list[dict[str, Any]]:
        """Esegue l'operazione di interrogazione periodica sincronizzazione (`poll_sync`) di `TrayNotificationController`.

        Args:
            check_health_and_outbox (bool): Parametro relativo a verifica stato di salute (/health) e coda di invio outbox (`check_health_and_outbox`).

        Returns:
            list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        cfg = get_tray_notifications_config()
        if not cfg["tray_enabled"]:
            return []
        runs = self.fetch_unacknowledged_runs(include_success=bool(cfg["notify_on_success"]))
        self._process_polled_runs(runs)
        if check_health_and_outbox:
            snap = self.fetch_health_and_outbox_snapshot()
            self._process_health_and_outbox(snap, debounce=False)
        return runs

    def poll_health_and_outbox(self, *, debounce: bool = False) -> dict[str, Any]:
        """Esegue l'operazione di interrogazione periodica stato di salute (/health) e coda di invio outbox (`poll_health_and_outbox`) di `TrayNotificationController`.

        Args:
            debounce (bool): Parametro relativo a debounce (`debounce`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        snap = self.fetch_health_and_outbox_snapshot()
        self._process_health_and_outbox(snap, debounce=debounce)
        return snap

    def _process_polled_snapshot(self, payload: dict[str, Any]) -> None:
        """Esegue la procedura di polled snapshot (`_process_polled_snapshot`) di `TrayNotificationController`.

        Args:
            payload (dict[str, Any]): Parametro relativo a payload (`payload`).
        """
        runs = list(payload.get("runs") or [])
        self._process_polled_runs(runs)
        self._process_health_and_outbox(payload, debounce=True)

    def _process_health_and_outbox(self, snap: dict[str, Any], *, debounce: bool = True) -> None:
        """Esegue la procedura di stato di salute (/health) e coda di invio outbox (`_process_health_and_outbox`) di `TrayNotificationController`.

        Args:
            snap (dict[str, Any]): Parametro relativo a snapshot (`snap`).
            debounce (bool): Parametro relativo a debounce (`debounce`).
        """
        health_ok = bool(snap.get("health_ok", True))
        messaging_ok = bool(snap.get("messaging_ok", True))
        outbox_items = list(snap.get("outbox_items") or [])

        if not health_ok or not messaging_ok:
            self._offline_streak += 1
            threshold = 2 if debounce else 1
            if self._offline_streak >= threshold:
                now_mono = time.monotonic()
                if self._last_offline_alert_at is None or (now_mono - self._last_offline_alert_at) >= 900.0:
                    self._last_offline_alert_at = now_mono
                    if self._status_action is not None:
                        self._status_action.setText(self.tr("PaoloSoft — Servizi non attivi!"))
                    if self.tray_icon is not None:
                        self.tray_icon.showMessage(
                            self.tr("PaoloSoft — Microservizi non attivi"),
                            self.tr(
                                "I servizi di automazione risultano spenti o non raggiungibili. "
                                "Apri PaoloSoft2 per avviare i servizi."
                            ),
                            QSystemTrayIcon.MessageIcon.Critical,
                            10000,
                        )
        else:
            self._offline_streak = 0

        if self.tray_icon is None:
            return

        for item in outbox_items:
            st = str(item.get("status") or "").upper()
            attempts = int(item.get("attempts") or 0)
            is_expired = st == "FAILED_EXPIRED"
            is_stuck_pending = st == "PENDING" and attempts >= 3
            if not is_expired and not is_stuck_pending:
                continue
            dedupe_key = f"{item.get('id')}:{st}:{is_stuck_pending}"
            if dedupe_key in self._notified_outbox_keys:
                continue
            self._notified_outbox_keys.add(dedupe_key)
            err_msg = str(item.get("last_error") or "WhatsApp Desktop non pronto").strip()[:110]
            rep_lbl = str(item.get("report_key") or "Report").strip()
            icon = (
                QSystemTrayIcon.MessageIcon.Critical
                if is_expired
                else QSystemTrayIcon.MessageIcon.Warning
            )
            self.tray_icon.showMessage(
                self.tr("PaoloSoft — Invio WhatsApp in sospeso"),
                self.tr(
                    "{report} non ancora consegnato su WhatsApp ({reason}). "
                    "Apri PaoloSoft2 per avviare i servizi o verificare WhatsApp."
                ).format(report=rep_lbl, reason=err_msg),
                icon,
                10000,
            )
            break

    def _process_polled_runs(self, runs: list[dict[str, Any]]) -> None:
        """Esegue la procedura di polled esecuzioni (`_process_polled_runs`) di `TrayNotificationController`.

        Args:
            runs (list[dict[str, Any]]): Parametro relativo a esecuzioni (`runs`).
        """
        self._worker = None
        if self._status_action is not None:
            if runs:
                self._status_action.setText(
                    self.tr("PaoloSoft — {count} avvisi da leggere").format(count=len(runs))
                )
            else:
                self._status_action.setText(self.tr("PaoloSoft — Monitoraggio attivo"))

        if self.tray_icon is None:
            return

        new_alerts = []
        for run in runs:
            rid = run.get("id")
            if rid is None:
                continue
            int_id = int(rid)
            if int_id not in self._notified_ids:
                self._notified_ids.add(int_id)
                new_alerts.append(run)

        if not new_alerts:
            return

        # Display latest alert (or summary if multiple arrived overnight at 05:00)
        latest = new_alerts[0]
        status = str(latest.get("status") or "INFO").upper()
        job_name = str(latest.get("job_name") or "Job")
        summary = str(latest.get("error_message") or latest.get("summary") or "").strip()

        if len(new_alerts) == 1:
            title = f"PaoloSoft — {job_name}"
            body = summary[:240]
        else:
            title = self.tr("PaoloSoft — {count} nuovi avvisi automazioni").format(count=len(new_alerts))
            body = self.tr("Ultimo ({job}): {summary}").format(job=job_name, summary=summary[:180])

        if status == "ERROR":
            icon = QSystemTrayIcon.MessageIcon.Critical
        elif status == "WARNING":
            icon = QSystemTrayIcon.MessageIcon.Warning
        else:
            icon = QSystemTrayIcon.MessageIcon.Information

        try:
            self.tray_icon.showMessage(title, body, icon, 8000)
        except Exception as exc:
            logger.debug("showMessage failed: %s", exc)

    def acknowledge_all_alerts(self) -> int:
        """Esegue l'operazione di acknowledge tutti gli elementi alerts (`acknowledge_all_alerts`) di `TrayNotificationController`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        local_core = (not is_http_thin_client()) and is_local_service_url(get_service_endpoint("core_api"))
        try:
            cnt = CoreApiClient().acknowledge_all_job_runs()
        except Exception:
            if local_core:
                from core.db.job_runs import JobRunStore

                cnt = JobRunStore.acknowledge_all()
            else:
                cnt = 0
        if self._status_action is not None:
            self._status_action.setText(self.tr("PaoloSoft — Monitoraggio attivo"))
        return cnt
