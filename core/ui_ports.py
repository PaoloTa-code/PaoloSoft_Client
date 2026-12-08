"""Modulo `core/ui_ports.py` dedicato a interfaccia utente (UI) porte applicative (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations
from core.exceptions import UiPortNotRegisteredError

from dataclasses import dataclass
from typing import Any, Callable, Optional


@dataclass
class _UiPortsRegistry:
    """Classe `_UiPortsRegistry` che rappresenta e gestisce interfaccia utente (UI) porte applicative registro (del nucleo infrastrutturale di PaoloSoft).

    Attributes:
        background_task_factory (Optional[Callable[..., Any]]): Funzione callable o callback per in background task asincrono / schedulato factory (`background_task_factory`).
        stop_background_task_factory (Optional[Callable[..., Any]]): Funzione callable o callback per arresto in background task asincrono / schedulato factory (`stop_background_task_factory`).
        task_manager_factory (Optional[Callable[..., Any]]): Funzione callable o callback per task asincrono / schedulato gestore factory (`task_manager_factory`).
        email_send_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per email invio finestra di dialogo factory (`email_send_dialog_factory`).
        inbox_browser_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per casella Posta in Arrivo browser finestra di dialogo factory (`inbox_browser_dialog_factory`).
        messaging_send_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per messaggistica istantanea invio finestra di dialogo factory (`messaging_send_dialog_factory`).
        last_messaging_signature_id_getter (Optional[Callable[[], Optional[int]]]): Funzione callable o callback per ultimo messaggistica istantanea firma email ID getter (`last_messaging_signature_id_getter`).
        payment_link_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per pagamento link finestra di dialogo factory (`payment_link_dialog_factory`).
        teya_auth_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per WebView CAPTCHA Teya (`teya_auth_dialog_factory`).
    """
    background_task_factory: Optional[Callable[..., Any]] = None
    stop_background_task_factory: Optional[Callable[..., Any]] = None
    task_manager_factory: Optional[Callable[..., Any]] = None
    email_send_dialog_factory: Optional[Callable[..., Any]] = None
    inbox_browser_dialog_factory: Optional[Callable[..., Any]] = None
    messaging_send_dialog_factory: Optional[Callable[..., Any]] = None
    last_messaging_signature_id_getter: Optional[Callable[[], Optional[int]]] = None
    payment_link_dialog_factory: Optional[Callable[..., Any]] = None
    teya_auth_dialog_factory: Optional[Callable[..., Any]] = None
    button_style_applier: Optional[Callable[..., Any]] = None
    clipboard_plain_text_extractor: Optional[Callable[..., str]] = None
    clipboard_paste_installer: Optional[Callable[..., Any]] = None


_REGISTRY = _UiPortsRegistry()


def register_ui_ports(
    *,
    background_task_factory: Optional[Callable[..., Any]] = None,
    stop_background_task_factory: Optional[Callable[..., Any]] = None,
    task_manager_factory: Optional[Callable[..., Any]] = None,
    email_send_dialog_factory: Optional[Callable[..., Any]] = None,
    inbox_browser_dialog_factory: Optional[Callable[..., Any]] = None,
    messaging_send_dialog_factory: Optional[Callable[..., Any]] = None,
    last_messaging_signature_id_getter: Optional[Callable[[], Optional[int]]] = None,
    payment_link_dialog_factory: Optional[Callable[..., Any]] = None,
    teya_auth_dialog_factory: Optional[Callable[..., Any]] = None,
    button_style_applier: Optional[Callable[..., Any]] = None,
    clipboard_plain_text_extractor: Optional[Callable[..., str]] = None,
    clipboard_paste_installer: Optional[Callable[..., Any]] = None,
) -> None:
    """Avvia, configura o prepara interfaccia utente (UI) porte applicative (`register_ui_ports`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        background_task_factory (Optional[Callable[..., Any]]): Funzione callable o callback per in background task asincrono / schedulato factory (`background_task_factory`).
        stop_background_task_factory (Optional[Callable[..., Any]]): Funzione callable o callback per arresto in background task asincrono / schedulato factory (`stop_background_task_factory`).
        task_manager_factory (Optional[Callable[..., Any]]): Funzione callable o callback per task asincrono / schedulato gestore factory (`task_manager_factory`).
        email_send_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per email invio finestra di dialogo factory (`email_send_dialog_factory`).
        inbox_browser_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per casella Posta in Arrivo browser finestra di dialogo factory (`inbox_browser_dialog_factory`).
        messaging_send_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per messaggistica istantanea invio finestra di dialogo factory (`messaging_send_dialog_factory`).
        last_messaging_signature_id_getter (Optional[Callable[[], Optional[int]]]): Funzione callable o callback per ultimo messaggistica istantanea firma email ID getter (`last_messaging_signature_id_getter`).
        payment_link_dialog_factory (Optional[Callable[..., Any]]): Funzione callable o callback per pagamento link finestra di dialogo factory (`payment_link_dialog_factory`).
        teya_auth_dialog_factory (Optional[Callable[..., Any]]): Factory opzionale per apertura dialogo WebView CAPTCHA Teya (`teya_auth_dialog_factory`).
    """
    if background_task_factory is not None:
        _REGISTRY.background_task_factory = background_task_factory
    if stop_background_task_factory is not None:
        _REGISTRY.stop_background_task_factory = stop_background_task_factory
    if task_manager_factory is not None:
        _REGISTRY.task_manager_factory = task_manager_factory
    if email_send_dialog_factory is not None:
        _REGISTRY.email_send_dialog_factory = email_send_dialog_factory
    if inbox_browser_dialog_factory is not None:
        _REGISTRY.inbox_browser_dialog_factory = inbox_browser_dialog_factory
    if messaging_send_dialog_factory is not None:
        _REGISTRY.messaging_send_dialog_factory = messaging_send_dialog_factory
    if last_messaging_signature_id_getter is not None:
        _REGISTRY.last_messaging_signature_id_getter = last_messaging_signature_id_getter
    if payment_link_dialog_factory is not None:
        _REGISTRY.payment_link_dialog_factory = payment_link_dialog_factory
    if teya_auth_dialog_factory is not None:
        _REGISTRY.teya_auth_dialog_factory = teya_auth_dialog_factory
    if button_style_applier is not None:
        _REGISTRY.button_style_applier = button_style_applier
    if clipboard_plain_text_extractor is not None:
        _REGISTRY.clipboard_plain_text_extractor = clipboard_plain_text_extractor
    if clipboard_paste_installer is not None:
        _REGISTRY.clipboard_paste_installer = clipboard_paste_installer


def _require(fn: Optional[Callable[..., Any]], port_name: str) -> Callable[..., Any]:
    """Esegue l'operazione di richiesta (`_require`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        fn (Optional[Callable[..., Any]]): Parametro relativo a funzione (`fn`).
        port_name (str): Stringa o testo per porta nome (`port_name`).

    Returns:
        Callable[..., Any]: Istanza di `Callable[..., Any]` risultante dall'esecuzione.

    Raises:
        UiPortNotRegisteredError: Se si verifica una condizione di errore gestita da `UiPortNotRegisteredError`.
    """
    if fn is None:
        raise UiPortNotRegisteredError(
            f"UI port '{port_name}' is not registered. Ensure shell UI adapters are initialized."
        )
    return fn


def create_background_task(task_fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce in background task asincrono / schedulato (`create_background_task`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        task_fn (Callable[..., Any]): Funzione di lavoro da eseguire nel thread secondario.
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    factory = _require(_REGISTRY.background_task_factory, "background_task_factory")
    return factory(task_fn, *args, **kwargs)


def stop_background_task(worker: Any, timeout_ms: int = 2500, *, block: bool = False) -> Any:
    """Chiude, arresta o rilascia un task in background tramite il port registrato (`stop_background_task`).

    Args:
        worker (Any): Thread worker da arrestare.
        timeout_ms (int): Tempo massimo di attesa espresso in millisecondi (usato solo con `block=True`).
        block (bool): Se `True`, attende in modo sincrono la terminazione del thread.

    Returns:
        Any: Risultato restituito dall'adattatore di arresto registrato.
    """
    if worker is None:
        return None
    stopper = _REGISTRY.stop_background_task_factory
    if stopper is None:
        return None
    try:
        return stopper(worker, timeout_ms=timeout_ms, block=block)
    except TypeError:
        return stopper(worker, timeout_ms=timeout_ms)


def create_task_manager(owner: Any = None) -> Any:
    """Costruisce e restituisce task asincrono / schedulato gestore (`create_task_manager`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        owner (Any): Oggetto proprietario responsabile del ciclo di vita del componente o del task.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    factory = _require(_REGISTRY.task_manager_factory, "task_manager_factory")
    return factory(owner)


def create_email_send_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce email invio finestra di dialogo (`create_email_send_dialog`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    factory = _require(_REGISTRY.email_send_dialog_factory, "email_send_dialog_factory")
    return factory(*args, **kwargs)


def create_inbox_browser_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce casella Posta in Arrivo browser finestra di dialogo (`create_inbox_browser_dialog`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    factory = _require(_REGISTRY.inbox_browser_dialog_factory, "inbox_browser_dialog_factory")
    return factory(*args, **kwargs)


def create_messaging_send_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce e restituisce messaggistica istantanea invio finestra di dialogo (`create_messaging_send_dialog`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    factory = _require(_REGISTRY.messaging_send_dialog_factory, "messaging_send_dialog_factory")
    return factory(*args, **kwargs)


def get_last_messaging_signature_id() -> Optional[int]:
    """Recupera e restituisce ultimo messaggistica istantanea firma email ID (`get_last_messaging_signature_id`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    getter = _REGISTRY.last_messaging_signature_id_getter
    if getter is None:
        return None
    return getter()


def create_payment_link_dialog(*args: Any, dialog_cls: Optional[Callable[..., Any]] = None, **kwargs: Any) -> Any:
    """Costruisce e restituisce pagamento link finestra di dialogo (`create_payment_link_dialog`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
        dialog_cls (Optional[Callable[..., Any]]): Parametro relativo a finestra di dialogo cls (`dialog_cls`).
        **kwargs (Any): Parametri nominali opzionali aggiuntivi.

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    if dialog_cls is not None:
        return dialog_cls(*args, **kwargs)
    factory = _require(_REGISTRY.payment_link_dialog_factory, "payment_link_dialog_factory")
    return factory(*args, **kwargs)


def create_teya_auth_dialog(*args: Any, **kwargs: Any) -> Any:
    """Costruisce il dialogo WebView per sblocco CAPTCHA e rinnovo sessione Teya tramite UI port (`create_teya_auth_dialog`).

    Args:
        *args (Any): Argomenti posizionali inoltrati alla factory del dialog.
        **kwargs (Any): Argomenti nominali inoltrati alla factory del dialog.

    Returns:
        Any: Istanza di `TeyaAuthDialog` registrata dagli adattatori UI.
    """
    factory = _require(_REGISTRY.teya_auth_dialog_factory, "teya_auth_dialog_factory")
    return factory(*args, **kwargs)


def apply_button_style(*args: Any, **kwargs: Any) -> Any:
    """Applica lo stile standard di pulsante tramite port UI senza import diretto di `ui.*` (`apply_button_style`).

    Args:
        *args (Any): Argomenti posizionali inoltrati all'adattatore di stile pulsanti.
        **kwargs (Any): Argomenti nominali inoltrati all'adattatore di stile pulsanti.

    Returns:
        Any: Valore restituito dall'adattatore se registrato, altrimenti `None`.
    """
    applier = _REGISTRY.button_style_applier
    if applier is None:
        return None
    return applier(*args, **kwargs)


def extract_clipboard_plain_text(*args: Any, **kwargs: Any) -> str:
    """Estrae testo semplice dagli appunti tramite port UI (`extract_clipboard_plain_text`).

    Args:
        *args (Any): Argomenti posizionali inoltrati all'adattatore clipboard.
        **kwargs (Any): Argomenti nominali inoltrati all'adattatore clipboard.

    Returns:
        str: Testo estratto dagli appunti (o stringa vuota se non registrato).
    """
    extractor = _REGISTRY.clipboard_plain_text_extractor
    if extractor is None:
        return ""
    return str(extractor(*args, **kwargs) or "")


def install_global_clipboard_paste_support(*args: Any, **kwargs: Any) -> Any:
    """Installa il supporto globale di incolla testo pulito tramite port UI (`install_global_clipboard_paste_support`).

    Args:
        *args (Any): Argomenti posizionali inoltrati all'adattatore clipboard.
        **kwargs (Any): Argomenti nominali inoltrati all'adattatore clipboard.

    Returns:
        Any: Valore restituito dall'adattatore se registrato, altrimenti `None`.
    """
    installer = _REGISTRY.clipboard_paste_installer
    if installer is None:
        return None
    return installer(*args, **kwargs)


def open_settings_section(source_widget: Any, section: str | int) -> bool:
    """Avvia, configura o prepara impostazioni sezione documento (`open_settings_section`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        source_widget (Any): Parametro relativo a sorgente widget grafico (`source_widget`).
        section (str | int): Parametro relativo a sezione documento (`section`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if source_widget is None:
        return False
    finder = getattr(source_widget, "_find_main_window", None)
    main_win = finder() if callable(finder) else None
    if main_win is None and hasattr(source_widget, "window"):
        main_win = source_widget.window()
    if main_win is not None and hasattr(main_win, "open_settings_section"):
        main_win.open_settings_section(section)
        return True
    return False
