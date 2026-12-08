"""Modulo `ui/shell/bootstrap.py` dedicato a inizializzazione (della shell principale PyQt6)."""
from datetime import datetime
import os
import sys
import traceback
from typing import Optional
from PyQt6.QtCore import Qt, QThread
from PyQt6.QtGui import QColor, QIcon, QPalette
from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon, QToolTip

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
    """Avvia, configura o prepara gli adattatori Thin Client 100% HTTP e i port PyQt6 (`register_runtime_adapters`)."""
    from microservices.clients.ports_wiring import register_microservice_client_ports
    from services.contracts.payments import register_payment_provider_adapters
    from ui.ports_adapter import register_ui_ports_defaults
    from ui.shell.ports_wiring import register_qt_print_port_adapters
    from ui.shell.settings_wiring import register_settings_page_adapters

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
            from api_sdk.client import get_shared_api_client

            res = get_shared_api_client().payments.get_verifications(
                document_hash=document_hash,
                payment_url=payment_url,
            )
            if isinstance(res, dict):
                ver = res.get("verification")
                if res.get("found") and isinstance(ver, dict):
                    return dict(ver)
            return None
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
    """Configura le variabili d'ambiente QtWebEngine del Thin Client senza disabilitare il sandbox Chromium di default (`_configure_runtime_env`)."""
    if "QTWEBENGINE_CHROMIUM_FLAGS" not in os.environ:
        flags = ["--disable-gpu-compositing"]
        if os.environ.get("PAOLOSOFT_WEBENGINE_NO_SANDBOX", "").strip() == "1":
            flags.insert(0, "--no-sandbox")
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(flags)


def _create_qt_application() -> QApplication:
    """Costruisce e restituisce PyQt6 applicazione (`_create_qt_application`) (della shell principale PyQt6).

    Returns:
        QApplication: Istanza di `QApplication` risultante dall'esecuzione.
    """
    from ui.shell.app_icon import (
        configure_windows_app_id,
        install_app_icon_event_filter,
        load_app_icon,
    )

    configure_windows_app_id()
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
    app.setWindowIcon(load_app_icon())
    install_app_icon_event_filter(app)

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

    from ui.shell.app_icon import apply_window_app_icon

    previous_hook = install_qt_excepthook(app)
    window = MainWindow()
    window.show()
    apply_window_app_icon(window)
    try:
        return app.exec()
    finally:
        sys.excepthook = previous_hook
        try:
            from api_sdk.client import reset_shared_api_client
            from microservices.common.http_client import close_all_active_http_clients

            reset_shared_api_client()
            close_all_active_http_clients()
        except Exception:
            pass
