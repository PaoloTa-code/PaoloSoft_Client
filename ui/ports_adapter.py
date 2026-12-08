"""Modulo `ui/ports_adapter.py` dedicato a porte applicative adattatore (dell'interfaccia grafica PyQt6)."""
from __future__ import annotations

from typing import Any, Optional

from core.ui_ports import register_ui_ports


def _create_background_task(task_fn: Any, *args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce in background task asincrono / schedulato (`_create_background_task`) (dell'interfaccia grafica PyQt6).

    Args:
        task_fn (Any): Funzione di lavoro da eseguire nel thread secondario.
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.shell.async_runner import BackgroundTask

    return BackgroundTask(task_fn, *args, **kwargs)


def _stop_background_task(worker: Any, timeout_ms: int = 2500, *, block: bool = False) -> Any:
    """Chiude, arresta o rilascia in background task asincrono / schedulato (`_stop_background_task`) (dell'interfaccia grafica PyQt6).

    Args:
        worker (Any): Parametro relativo a thread worker (`worker`).
        timeout_ms (int): Tempo massimo di attesa espresso in millisecondi.
        block (bool): Se `True`, attende in modo sincrono la terminazione del worker.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.shell.async_runner import stop_background_task

    return stop_background_task(worker, timeout_ms=timeout_ms, block=block)


def _create_task_manager(owner: Any = None) -> Any:
    """Costruisce e restituisce task asincrono / schedulato gestore (`_create_task_manager`) (dell'interfaccia grafica PyQt6).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.shell.async_runner import TaskManager

    return TaskManager(owner)


def _create_email_send_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce email invio finestra di dialogo (`_create_email_send_dialog`) (dell'interfaccia grafica PyQt6).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.email_send_dialog import EmailSendDialog

    return EmailSendDialog(*args, **kwargs)


def _create_inbox_browser_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce casella Posta in Arrivo browser finestra di dialogo (`_create_inbox_browser_dialog`) (dell'interfaccia grafica PyQt6).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.email_send_dialog import InboxBrowserDialog

    return InboxBrowserDialog(*args, **kwargs)


def _create_messaging_send_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce messaggistica istantanea invio finestra di dialogo (`_create_messaging_send_dialog`) (dell'interfaccia grafica PyQt6).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.messaging_dialog import InstantMessagingSendDialog

    return InstantMessagingSendDialog(*args, **kwargs)


def _get_last_messaging_signature_id() -> Optional[int]:
    """Recupera e restituisce ultimo messaggistica istantanea firma email ID (`_get_last_messaging_signature_id`) (dell'interfaccia grafica PyQt6).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    from ui.messaging_dialog import InstantMessagingSendDialog

    return getattr(InstantMessagingSendDialog, "_last_signature_id", None)


def _create_payment_link_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce pagamento link finestra di dialogo (`_create_payment_link_dialog`) (dell'interfaccia grafica PyQt6).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.payment_link_dialog import PaymentLinkDialog

    return PaymentLinkDialog(*args, **kwargs)


def _create_teya_auth_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce la finestra WebView per risoluzione CAPTCHA Teya (`_create_teya_auth_dialog`).

    Args:
        *args (Any): Argomenti posizionali inoltrati a `TeyaAuthDialog`.
        **kwargs (Any): Argomenti nominali inoltrati a `TeyaAuthDialog`.

    Returns:
        Any: Istanza `TeyaAuthDialog`.
    """
    from ui.payments.teya_auth_dialog import TeyaAuthDialog

    return TeyaAuthDialog(*args, **kwargs)


def register_qt_print_port_adapters() -> None:
    """Avvia, configura o prepara PyQt6 stampa porta adattatori (`register_qt_print_port_adapters`) (dell'interfaccia grafica PyQt6).
    """
    from ui.shell.ports_wiring import register_qt_print_port_adapters as _wire_qt_print_ports

    _wire_qt_print_ports()


def _apply_button_style(*args: Any, **kwargs: Any) -> Any:
    """Adattatore port per `ui.button_styles.apply_button_style` (`_apply_button_style`)."""
    from ui.button_styles import apply_button_style

    return apply_button_style(*args, **kwargs)


def _extract_clipboard_plain_text(*args: Any, **kwargs: Any) -> str:
    """Adattatore port per `ui.clipboard_utils.extract_clipboard_plain_text` (`_extract_clipboard_plain_text`)."""
    from ui.clipboard_utils import extract_clipboard_plain_text

    return extract_clipboard_plain_text(*args, **kwargs)


def _install_global_clipboard_paste_support(*args: Any, **kwargs: Any) -> Any:
    """Adattatore port per `ui.clipboard_utils.install_global_clipboard_paste_support` (`_install_global_clipboard_paste_support`)."""
    from ui.clipboard_utils import install_global_clipboard_paste_support

    return install_global_clipboard_paste_support(*args, **kwargs)


def register_ui_ports_defaults() -> None:
    """Avvia, configura o prepara interfaccia utente (UI) porte applicative valori predefiniti (`register_ui_ports_defaults`) (dell'interfaccia grafica PyQt6).
    """
    register_ui_ports(
        background_task_factory=_create_background_task,
        stop_background_task_factory=_stop_background_task,
        task_manager_factory=_create_task_manager,
        email_send_dialog_factory=_create_email_send_dialog,
        inbox_browser_dialog_factory=_create_inbox_browser_dialog,
        messaging_send_dialog_factory=_create_messaging_send_dialog,
        last_messaging_signature_id_getter=_get_last_messaging_signature_id,
        payment_link_dialog_factory=_create_payment_link_dialog,
        teya_auth_dialog_factory=_create_teya_auth_dialog,
        button_style_applier=_apply_button_style,
        clipboard_plain_text_extractor=_extract_clipboard_plain_text,
        clipboard_paste_installer=_install_global_clipboard_paste_support,
    )
