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


def _stop_background_task(worker: Any, timeout_ms: int = 2500) -> Any:
    """Chiude, arresta o rilascia in background task asincrono / schedulato (`_stop_background_task`) (dell'interfaccia grafica PyQt6).

    Args:
        worker (Any): Parametro relativo a thread worker (`worker`).
        timeout_ms (int): Tempo massimo di attesa espresso in millisecondi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    from ui.shell.async_runner import stop_background_task

    return stop_background_task(worker, timeout_ms=timeout_ms)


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


def _create_pms_deposit_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce il dialog nativo 2-step per caparre e documenti fiscali (`_create_pms_deposit_dialog`).

    Args:
        *args (Any): Argomenti posizionali inoltrati a `DepositEmitDialog`.
        **kwargs (Any): Argomenti nominali inoltrati a `DepositEmitDialog`.

    Returns:
        Any: Istanza `DepositEmitDialog`.
    """
    from ui.pms.deposit_emit_dialog import DepositEmitDialog

    return DepositEmitDialog(*args, **kwargs)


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
        pms_deposit_dialog_factory=_create_pms_deposit_dialog,
        teya_auth_dialog_factory=_create_teya_auth_dialog,
    )
