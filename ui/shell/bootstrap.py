"""Modulo `ui/shell/bootstrap.py` dedicato a inizializzazione (della shell principale PyQt6)."""
from datetime import datetime
import os
import sys
import traceback
from typing import Optional
from PyQt6.QtCore import Qt, QThread
from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon, QToolTip

from api_sdk.client_config import is_http_thin_client
from core.config import get_configured_database_path, get_service_endpoint, is_local_service_url
from core.error_location import ensure_error_message_with_location, format_exception_with_location
from ui.clipboard_utils import install_global_clipboard_paste_support
from ui.shell.i18n_qt import TranslationManager
from core.paths import app_dir, resource_path
from ui.shell.main_window import MainWindow

_ORIG_QT_ERROR_HOOKS: dict[str, object] = {}


def install_qt_error_location_hooks() -> None:
    """Installa hook idempotenti su `QMessageBox.critical/warning` e `QSystemTrayIcon.showMessage` per allegare `[file:riga:carattere]` (`install_qt_error_location_hooks`)."""
    for method_name in ("critical", "warning"):
        current_fn = getattr(QMessageBox, method_name, None)
        if current_fn is None or getattr(current_fn, "_paolosoft_error_loc_wrapped", False):
            continue
        _ORIG_QT_ERROR_HOOKS[f"QMessageBox.{method_name}"] = current_fn

        def _make_msgbox_wrapper(orig_fn):
            """Costruisce il wrapper statico per `QMessageBox` che arricchisce il testo con `[file:riga:carattere]` (`_make_msgbox_wrapper`).

            Args:
                orig_fn: Metodo originale `QMessageBox.critical` o `QMessageBox.warning`.

            Returns:
                Callable: Funzione wrapper idempotente.
            """
            def _wrapped(*args, **kwargs):
                """Intercetta il messaggio mostrato all'utente allegando file, riga e carattere se assenti (`_wrapped`).

                Args:
                    *args: Argomenti posizionali PyQt6 (`parent, title, text, ...`).
                    **kwargs: Argomenti nominali PyQt6.

                Returns:
                    Any: Pulsante selezionato restituito dal `QMessageBox` originale.
                """
                args_list = list(args)
                if len(args_list) >= 3 and isinstance(args_list[2], str):
                    args_list[2] = ensure_error_message_with_location(
                        args_list[2],
                        skip_files=(__file__,),
                    )
                elif isinstance(kwargs.get("text"), str):
                    kwargs = dict(kwargs)
                    kwargs["text"] = ensure_error_message_with_location(
                        kwargs["text"],
                        skip_files=(__file__,),
                    )
                return orig_fn(*args_list, **kwargs)

            _wrapped._paolosoft_error_loc_wrapped = True
            return staticmethod(_wrapped)

        setattr(QMessageBox, method_name, _make_msgbox_wrapper(current_fn))

    current_tray_fn = getattr(QSystemTrayIcon, "showMessage", None)
    if current_tray_fn is not None and not getattr(current_tray_fn, "_paolosoft_error_loc_wrapped", False):
        _ORIG_QT_ERROR_HOOKS["QSystemTrayIcon.showMessage"] = current_tray_fn

        def _wrapped_tray_show(self_tray, *args, **kwargs):
            """Intercetta le notifiche di errore o avviso nella System Tray allegando `[file:riga:carattere]` (`_wrapped_tray_show`).

            Args:
                self_tray: Istanza `QSystemTrayIcon`.
                *args: Argomenti posizionali `(title, msg, icon, msecs)`.
                **kwargs: Argomenti nominali opzionali.

            Returns:
                Any: Risultato del metodo originale `QSystemTrayIcon.showMessage`.
            """
            args_list = list(args)
            icon_val = args_list[2] if len(args_list) >= 3 else kwargs.get("icon")
            is_err_icon = icon_val in (
                QSystemTrayIcon.MessageIcon.Warning,
                QSystemTrayIcon.MessageIcon.Critical,
            )
            if is_err_icon:
                if len(args_list) >= 2 and isinstance(args_list[1], str):
                    args_list[1] = ensure_error_message_with_location(
                        args_list[1],
                        skip_files=(__file__,),
                    )
                elif isinstance(kwargs.get("msg"), str):
                    kwargs = dict(kwargs)
                    kwargs["msg"] = ensure_error_message_with_location(
                        kwargs["msg"],
                        skip_files=(__file__,),
                    )
            return current_tray_fn(self_tray, *args_list, **kwargs)

        _wrapped_tray_show._paolosoft_error_loc_wrapped = True
        setattr(QSystemTrayIcon, "showMessage", _wrapped_tray_show)


def uninstall_qt_error_location_hooks() -> None:
    """Ripristina i metodi originali di `QMessageBox` e `QSystemTrayIcon` (utile nei test) (`uninstall_qt_error_location_hooks`)."""
    for method_name in ("critical", "warning"):
        orig = _ORIG_QT_ERROR_HOOKS.pop(f"QMessageBox.{method_name}", None)
        if orig is not None:
            setattr(QMessageBox, method_name, orig)
    orig_tray = _ORIG_QT_ERROR_HOOKS.pop("QSystemTrayIcon.showMessage", None)
    if orig_tray is not None:
        setattr(QSystemTrayIcon, "showMessage", orig_tray)


def register_runtime_adapters() -> None:
    """Avvia, configura o prepara runtime adattatori (`register_runtime_adapters`) (della shell principale PyQt6).
    """
    from microservices.clients.ports_wiring import register_microservice_client_ports
    from ui.ports_adapter import register_ui_ports_defaults
    from ui.shell.ports_wiring import register_qt_print_port_adapters
    from ui.shell.settings_wiring import register_settings_page_adapters

    if not is_http_thin_client():
        from core.db.token_store import get_system_settings_token_store
        from features.quotes.persistence import register_persistence_adapters
        from services.email import register_email_persistence_adapters
        from services.teamsystem import register_teamsystem_contract_adapters
        from services.teamsystem.credentials import register_pms_persistence_adapters
        from services.teya import register_teya_payment_adapters
        from services.token_store import register_token_store_factory

        register_email_persistence_adapters()
        register_pms_persistence_adapters()
        register_teamsystem_contract_adapters()
        register_teya_payment_adapters()
        register_persistence_adapters()
        register_token_store_factory(get_system_settings_token_store)
    else:
        from services.contracts.payments import register_payment_provider_adapters

        def _http_payment_verification_lookup(
            document_hash: Optional[str] = None,
            payment_url: Optional[str] = None,
        ) -> Optional[dict]:
            """Interroga il Server HTTP `/api/v1/payments/verifications` sul Thin Client (`_http_payment_verification_lookup`).

            Args:
                document_hash (Optional[str]): Hash documento di riferimento.
                payment_url (Optional[str]): URL completo del link di pagamento.

            Returns:
                Optional[dict]: Record di verifica pagamento più recente oppure `None`.
            """
            if not document_hash and not payment_url:
                return None
            try:
                from microservices.clients.payments_client import PaymentsServiceClient

                client = PaymentsServiceClient()
                try:
                    rows = client.list_verifications(
                        document_hash=document_hash,
                        payment_url=payment_url,
                        limit=1,
                    )
                finally:
                    client.close()
                return dict(rows[0]) if rows and isinstance(rows[0], dict) else None
            except Exception:
                return None

        register_payment_provider_adapters(
            display_name_resolver=lambda pid: "Teya" if (pid or "teya").strip().lower() == "teya" else (pid or "Online").strip().capitalize(),
            verification_lookup=_http_payment_verification_lookup,
        )

    register_microservice_client_ports()
    register_ui_ports_defaults()
    register_qt_print_port_adapters()
    register_settings_page_adapters()


def _configure_runtime_env() -> None:
    """Avvia, configura o prepara runtime ambiente (`_configure_runtime_env`) (della shell principale PyQt6).
    """
    if "QTWEBENGINE_CHROMIUM_FLAGS" not in os.environ:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--no-sandbox --disable-gpu-compositing"

    if "PLAYWRIGHT_BROWSERS_PATH" in os.environ:
        return

    candidates = (
        os.path.join(app_dir(), "_internal", "ms-playwright"),
        os.path.join(app_dir(), "ms-playwright"),
        os.path.join(app_dir(), "_internal", "playwright", "driver", "package", ".local-browsers"),
        resource_path("ms-playwright"),
    )
    for path in candidates:
        if os.path.exists(path):
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = path
            break


def _create_qt_application() -> QApplication:
    """Costruisce e restituisce PyQt6 applicazione (`_create_qt_application`) (della shell principale PyQt6).

    Returns:
        QApplication: Istanza di `QApplication` risultante dall'esecuzione.
    """
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    app = QApplication(sys.argv)
    app.setApplicationName("PaoloSoft")
    app.setApplicationDisplayName("PaoloSoft")
    app.setStyle("Fusion")

    # Forza una palette leggibile ad alto contrasto per tutti i QToolTip anche in Windows Dark Mode
    tip_palette = QToolTip.palette()
    tip_palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#FFFFFF"))
    tip_palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#0F172A"))
    tip_palette.setColor(QPalette.ColorRole.Window, QColor("#FFFFFF"))
    tip_palette.setColor(QPalette.ColorRole.WindowText, QColor("#0F172A"))
    tip_palette.setColor(QPalette.ColorRole.Text, QColor("#0F172A"))
    QToolTip.setPalette(tip_palette)

    TranslationManager.init_app(app)
    app.setWindowIcon(QIcon(resource_path("assets/icon.jpg")))

    qss_path = resource_path("assets/style.qss")
    if os.path.exists(qss_path):
        with open(qss_path, "r", encoding="utf-8") as fh:
            qss_content = fh.read()
        assets_dir = resource_path("assets").replace("\\", "/")
        qss_content = qss_content.replace("url(assets/", f"url({assets_dir}/")
        app.setStyleSheet(qss_content)
    install_qt_error_location_hooks()
    install_global_clipboard_paste_support(app)
    return app


def _verify_or_heal_local_database(app: QApplication, active_db: str) -> bool:
    """Verifica e valida oppure auto-ripristino locale database (`_verify_or_heal_local_database`) (della shell principale PyQt6).

    Args:
        app (QApplication): Parametro relativo a applicazione (`app`).
        active_db (str): Parametro relativo a attivo database (`active_db`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    from core.db.engine import (
        check_database_integrity,
        init_database,
        is_firebird_target,
        quarantine_and_restore_malformed_database,
        reconnect_engine,
    )

    if is_firebird_target(active_db):
        # Ensure Firebird engine / local .fdb file is initialized before integrity check
        init_database(active_db)
        is_healthy, err_msg = check_database_integrity(active_db)
        if is_healthy:
            return True
        QMessageBox.critical(
            None,
            app.tr("Errore Database Firebird"),
            app.tr(
                "Impossibile aprire o verificare il database Firebird:\n{error}\n\n"
                "Verificare il servizio Firebird, le credenziali o ripristinare un backup .fbk."
            ).format(error=err_msg),
        )
        return False

    is_healthy, err_msg = check_database_integrity(active_db)
    if is_healthy:
        return True

    ok, restored_desc = quarantine_and_restore_malformed_database(active_db, err_msg)
    if not ok:
        QMessageBox.critical(
            None,
            app.tr("Errore Fatale Database"),
            app.tr(
                "Impossibile avviare o riparare il database locale:\n{error}\n\n"
                "Verificare i permessi del disco o ripristinare manualmente un backup."
            ).format(error=err_msg),
        )
        return False

    reconnect_engine(active_db)
    QMessageBox.warning(
        None,
        app.tr("Ripristino Database di Emergenza"),
        app.tr(
            "Attenzione: il file database locale risultava danneggiato o incompleto "
            "(errore: {error}).\n\n"
            "Per garantire la continuità operativa, il file danneggiato è stato archiviato come copia di sicurezza "
            "ed è stato:\n"
            "• {source}\n\n"
            "L'applicazione verrà avviata regolarmente."
        ).format(error=err_msg, source=restored_desc),
    )
    return True


def _remote_target_host(custom_db: Optional[str]) -> Optional[str]:
    """Esegue l'operazione di remoto destinazione / target host (`_remote_target_host`) (della shell principale PyQt6).

    Args:
        custom_db (Optional[str]): Parametro relativo a personalizzato database (`custom_db`).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    from urllib.parse import urlparse
    from core.db.firebird_runtime import _FB_TCP_TARGET_RE

    core_ep = get_service_endpoint("core_api")
    if not is_local_service_url(core_ep):
        return (urlparse(core_ep).hostname or "").strip() or None

    raw_db = str(custom_db or "").strip()
    if raw_db:
        match = _FB_TCP_TARGET_RE.match(raw_db)
        if match:
            db_host = match.group(1).strip().lower()
            if db_host not in ("127.0.0.1", "localhost", "0.0.0.0", "::1"):
                return match.group(1).strip()
    return None


def _is_remote_core_api_online(timeout: float = 1.5) -> bool:
    """Verifica la condizione relativa a remoto nucleo API online (`_is_remote_core_api_online`) (della shell principale PyQt6).

    Args:
        timeout (float): Tempo massimo di attesa espresso in secondi.

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    import httpx

    core_ep = get_service_endpoint("core_api").rstrip("/")
    try:
        with httpx.Client(timeout=timeout, trust_env=False) as client:
            resp = client.get(f"{core_ep}/health")
        return resp.status_code == 200
    except Exception:
        return False


def get_active_database_path() -> str:
    """Wrapper lazy per risolvere il percorso DB attivo in locale (`get_active_database_path`).

    Returns:
        str: Percorso database locale o target Firebird attivo.
    """
    from core.db.engine import get_active_database_path as _fn

    return _fn()


def check_path_accessible(db_path: str) -> bool:
    """Wrapper lazy per verificare la raggiungibilità del DB locale/TCP (`check_path_accessible`).

    Args:
        db_path (str): Percorso database locale o stringa di connessione Firebird TCP.

    Returns:
        bool: `True` se raggiungibile, `False` altrimenti.
    """
    from core.db.engine import check_path_accessible as _fn

    return _fn(db_path)


def ensure_schema_and_seed(target_engine=None, seed_defaults: bool = True) -> None:
    """Wrapper lazy per inizializzazione schema e seeding locale (`ensure_schema_and_seed`).

    Args:
        target_engine: Motore SQLAlchemy opzionale.
        seed_defaults (bool): Se `True`, esegue il seeding iniziale dei cataloghi.
    """
    from core.db.engine import ensure_schema_and_seed as _fn

    _fn(target_engine, seed_defaults=seed_defaults)


def _prepare_database(app: QApplication) -> tuple[bool, int]:
    """Avvia, configura o prepara database (`_prepare_database`) (della shell principale PyQt6).

    Args:
        app (QApplication): Parametro relativo a applicazione (`app`).

    Returns:
        tuple[bool, int]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    from core.db.engine import (
        get_concurrency_manager,
        get_engine,
        init_database,
    )
    from ui.recovery_dialog import DatabaseRecoveryDialog

    custom_db = get_configured_database_path()
    remote_host = _remote_target_host(custom_db)

    if remote_host:
        db_ready = bool(custom_db) and check_path_accessible(custom_db)
        api_ready = _is_remote_core_api_online()
        if not db_ready or not api_ready:
            missing: list[str] = []
            if not db_ready:
                missing.append(app.tr("Database Firebird ({host}:3050)").format(host=remote_host))
            if not api_ready:
                missing.append(app.tr("Microservizi PaoloSoft ({host}:27400-27405)").format(host=remote_host))
            QMessageBox.critical(
                None,
                app.tr("Server Non Raggiungibile"),
                app.tr(
                    "Impossibile avviare PaoloSoft Client.\n\n"
                    "Il server {host} non risponde:\n• {details}\n\n"
                    "Devi prima accendere il server {host} e verificare che database e microservizi siano avviati."
                ).format(host=remote_host, details="\n• ".join(missing)),
            )
            return False, 1
        init_database(custom_db)
    elif custom_db:
        if not check_path_accessible(custom_db):
            recovery_dialog = DatabaseRecoveryDialog(custom_db)
            if recovery_dialog.exec() != DatabaseRecoveryDialog.DialogCode.Accepted:
                return False, 0
        else:
            init_database(custom_db)
    else:
        target_db = get_active_database_path()
        if not _verify_or_heal_local_database(app, target_db):
            return False, 1

    try:
        register_runtime_adapters()
        ensure_schema_and_seed(get_engine())
    except Exception as exc:
        QMessageBox.critical(
            None,
            app.tr("Errore Inizializzazione Database"),
            app.tr(
                "Si è verificato un errore critico durante l'apertura del database:\n{error}\n\n"
                "L'applicazione non può continuare."
            ).format(error=str(exc)),
        )
        return False, 1

    try:
        get_concurrency_manager().register()
    except Exception:
        pass

    return True, 0


def install_qt_excepthook(app: QApplication):
    """Avvia, configura o prepara PyQt6 excepthook (`install_qt_excepthook`) (della shell principale PyQt6).

    Args:
        app (QApplication): Parametro relativo a applicazione (`app`).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    previous_hook = sys.excepthook
    handling = False

    def _qt_excepthook(exc_type, exc_value, exc_tb) -> None:
        """Esegue l'operazione di PyQt6 excepthook (`_qt_excepthook`) (della shell principale PyQt6).

        Args:
            exc_type: Parametro relativo a eccezione tipo (`exc_type`).
            exc_value: Parametro relativo a eccezione valore (`exc_value`).
            exc_tb: Parametro relativo a eccezione tb (`exc_tb`).
        """
        nonlocal handling
        if issubclass(exc_type, KeyboardInterrupt):
            previous_hook(exc_type, exc_value, exc_tb)
            return

        details = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        log_path = os.path.join(app_dir(), "runtime_error.log")
        try:
            with open(log_path, "a", encoding="utf-8") as fh:
                fh.write(f"\n[{datetime.now().isoformat(timespec='seconds')}]\n{details}")
        except OSError:
            pass

        if sys.stderr is not None:
            try:
                sys.stderr.write(details)
                sys.stderr.flush()
            except Exception:
                pass

        if handling:
            return
        handling = True
        try:
            if QThread.currentThread() == app.thread():
                formatted_err = format_exception_with_location(
                    exc_value,
                    tb=exc_tb,
                    fallback_message=exc_type.__name__,
                    skip_files=(__file__,),
                )
                QMessageBox.critical(
                    app.activeWindow(),
                    app.tr("Errore Imprevisto"),
                    app.tr(
                        "Si è verificato un errore imprevisto nell'interfaccia:\n\n"
                        "{error}\n\n"
                        "Dettagli tecnici salvati in:\n{log_path}"
                    ).format(error=formatted_err, log_path=log_path),
                )
        finally:
            handling = False

    sys.excepthook = _qt_excepthook
    return previous_hook


def _ensure_local_microservices_started() -> None:
    """Verifica e valida locale microservizi avviato (`_ensure_local_microservices_started`) (della shell principale PyQt6).
    """
    try:
        from urllib.parse import urlparse
        from core.config import get_microservices_config
        from services.scheduler import LocalServicesSupervisor
        from services.scheduler.supervisor import DEFAULT_RUNTIME_SERVICE_KEYS

        cfg = get_microservices_config()
        endpoints = cfg.get("endpoints") or {}
        local_keys: list[str] = []
        for key in DEFAULT_RUNTIME_SERVICE_KEYS:
            url = endpoints.get(key)
            host = (urlparse(str(url or "")).hostname or "").strip().lower()
            if host in ("127.0.0.1", "localhost", "0.0.0.0"):
                local_keys.append(key)
        if local_keys:
            LocalServicesSupervisor.start(
                only=local_keys,
                wait_ready=True,
                ready_timeout_sec=8.0,
            )
    except Exception:
        pass


def _run_splash_bootstrap(app: QApplication) -> tuple[bool, int]:
    """Visualizza la Splash Screen con progress in basso, verifica aggiornamenti e connessione Server (`_run_splash_bootstrap`).

    Args:
        app (QApplication): Istanza `QApplication` attiva.

    Returns:
        tuple[bool, int]: Coppia `(ready, exit_code)` indicante se procedere ad aprire `MainWindow`.
    """
    from PyQt6.QtCore import QEventLoop
    from api_sdk.client_config import get_active_server_profile
    from ui.shell.server_connection_dialog import ServerConnectionDialog
    from ui.shell.splash_screen import StartupOutcome, StartupSplashScreen, StartupWorker

    while True:
        profile = get_active_server_profile()
        if not is_http_thin_client() and is_local_service_url(profile.server_url):
            # Avvio locale integrato: prepara DB e avvia microservizi su localhost se non attivi
            if not _is_remote_core_api_online(timeout=0.8):
                db_ok, db_code = _prepare_database(app)
                if not db_ok:
                    return False, db_code
                _ensure_local_microservices_started()
            else:
                try:
                    register_runtime_adapters()
                except Exception:
                    pass
        else:
            try:
                register_runtime_adapters()
            except Exception:
                pass

        splash = StartupSplashScreen()
        splash.show()
        app.processEvents()

        loop = QEventLoop()
        captured: list[StartupOutcome] = []

        worker = StartupWorker(profile=profile)
        worker.progress_changed.connect(lambda step, total, msg: splash.set_progress(step, total, msg))

        def _on_done(outcome_obj: object) -> None:
            """Riceve l'esito dal thread `StartupWorker` e sblocca l'event loop (`_on_done`).

            Args:
                outcome_obj (object): Istanza `StartupOutcome` prodotta dal worker.
            """
            if isinstance(outcome_obj, StartupOutcome):
                captured.append(outcome_obj)
            loop.quit()

        worker.finished_outcome.connect(_on_done)
        worker.start()
        loop.exec()
        worker.wait(2000)
        splash.close()

        outcome = captured[0] if captured else StartupOutcome(ready=False, error_kind="error", error_message="Errore sconosciuto.")
        if outcome.ready:
            if (
                outcome.update_result is not None
                and outcome.update_result.updated
                and os.path.basename(sys.argv[0]).lower() == "main.py"
                and os.environ.get("PAOLOSOFT_REEXEC_DONE") != "1"
            ):
                os.environ["PAOLOSOFT_REEXEC_DONE"] = "1"
                try:
                    os.execv(sys.executable, [sys.executable, *sys.argv])
                except OSError:
                    pass
            return True, 0

        conn_dlg = ServerConnectionDialog(initial_error=outcome.error_message)
        if conn_dlg.exec() != ServerConnectionDialog.DialogCode.Accepted:
            return False, 1


def launch_application() -> int:
    """Avvia, configura o prepara applicazione (`launch_application`) (della shell principale PyQt6).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    _configure_runtime_env()
    app = _create_qt_application()

    ready, exit_code = _run_splash_bootstrap(app)
    if not ready:
        return exit_code

    previous_hook = install_qt_excepthook(app)
    window = MainWindow()
    window.show()
    try:
        return app.exec()
    finally:
        sys.excepthook = previous_hook
        if not is_http_thin_client():
            try:
                from core.db.engine import (
                    checkpoint_active_database,
                    get_concurrency_manager,
                    get_engine,
                )

                try:
                    get_concurrency_manager().unregister()
                except Exception:
                    pass
                try:
                    checkpoint_active_database()
                except Exception:
                    pass
                try:
                    get_engine().dispose()
                except Exception:
                    pass
            except Exception:
                pass
