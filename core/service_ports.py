"""Modulo `core/service_ports.py` dedicato a servizio porte applicative (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations
from core.exceptions import ServicePortNotRegisteredError

import threading
from typing import Any, Callable, Optional, Protocol

_LOCK = threading.RLock()
_CLIENT_FACTORIES: dict[str, Callable[[], Any]] = {}
_HEADLESS_BOOTSTRAP_FN: Optional[Callable[..., None]] = None


class CoreApiPort(Protocol):
    """Protocollo strutturale `CoreApiPort` che definisce il contratto per nucleo API porta (del nucleo infrastrutturale di PaoloSoft).
    """
    def run_breakfast_weekly(self, **kwargs: Any) -> dict[str, Any]:
        """Esegue la procedura di colazioni settimanale (`run_breakfast_weekly`) di `CoreApiPort`.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...
    def record_report_dispatch(self, **kwargs: Any) -> Optional[dict[str, Any]]:
        """Salva in modo persistente report invio (`record_report_dispatch`) di `CoreApiPort`.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...
    def list_breakfast_ledger_range(self, **kwargs: Any) -> dict[str, Any]:
        """Elenca gli elementi relativi a colazioni registro giornaliero colazioni intervallo (`list_breakfast_ledger_range`) di `CoreApiPort`.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...
    def get_breakfast_ledger_day(self, service_date: Any) -> Optional[dict[str, Any]]:
        """Recupera e restituisce colazioni registro giornaliero colazioni giorno (`get_breakfast_ledger_day`) di `CoreApiPort`.

        Args:
            service_date (Any): Data effettiva di fruizione del servizio (colazione o governante).

        Returns:
            Optional[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...
    def save_breakfast_ledger_day(self, service_date: Any, entries: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        """Salva in modo persistente colazioni registro giornaliero colazioni giorno (`save_breakfast_ledger_day`) di `CoreApiPort`.

        Args:
            service_date (Any): Data effettiva di fruizione del servizio (colazione o governante).
            entries (list[dict[str, Any]]): Parametro relativo a voci (`entries`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...
    def import_breakfast_ledger_excel(self, file_path: str, **kwargs: Any) -> dict[str, Any]:
        """Esegue l'operazione di importazione colazioni registro giornaliero colazioni Excel (`import_breakfast_ledger_excel`) di `CoreApiPort`.

        Args:
            file_path (str): Percorso locale del file sul filesystem.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...


class PmsServicePort(Protocol):
    """Protocollo strutturale `PmsServicePort` che definisce il contratto per PMS TeamSystem servizio porta (del nucleo infrastrutturale di PaoloSoft).
    """
    def as_pms_client(self, *, headless_override: Optional[bool] = True) -> Any:
        """Esegue l'operazione di as PMS TeamSystem client (`as_pms_client`) di `PmsServicePort`.

        Args:
            headless_override (Optional[bool]): Sovrascrittura opzionale della modalità headless configurata.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...
    def fetch_housekeeping_snapshot(self, *, query_date: Any, headless: Optional[bool] = None, progress_cb: Any = None) -> Any:
        """Recupera e restituisce Situazione Governante snapshot (`fetch_housekeeping_snapshot`) di `PmsServicePort`.

        Args:
            query_date (Any): Data di interrogazione del Cruscotto o del Planning PMS.
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).
            progress_cb (Any): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...
    def scrape_availability(self, raw_query: Any, *, headless: Optional[bool] = None) -> Any:
        """Analizza ed estrae disponibilità (`scrape_availability`) di `PmsServicePort`.

        Args:
            raw_query (Any): Parametro relativo a grezzo query (`raw_query`).
            headless (Optional[bool]): Se `True`, esegue il browser Chromium in modalità invisibile (headless).

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...


class PaymentsServicePort(Protocol):
    """Protocollo strutturale `PaymentsServicePort` che definisce il contratto per pagamenti servizio porta (del nucleo infrastrutturale di PaoloSoft).
    """
    def get_active_provider_display_name(self) -> str:
        """Recupera e restituisce attivo provider visualizzazione nome (`get_active_provider_display_name`) di `PaymentsServicePort`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...
    def save_verification(self, **kwargs: Any) -> Any:
        """Salva in modo persistente verifica pagamento (`save_verification`) di `PaymentsServicePort`.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...


class EmailServicePort(Protocol):
    """Protocollo strutturale `EmailServicePort` che definisce il contratto per email servizio porta (del nucleo infrastrutturale di PaoloSoft).
    """
    def load_email_config(self, **kwargs: Any) -> Any:
        """Carica e inizializza email configurazione (`load_email_config`) di `EmailServicePort`.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...
    def send_email(self, **kwargs: Any) -> tuple[bool, str]:
        """Invia o notifica email (`send_email`) di `EmailServicePort`.

        Args:
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...
    def get_signature(self, sig_id: int) -> Any:
        """Recupera e restituisce firma email (`get_signature`) di `EmailServicePort`.

        Args:
            sig_id (int): Identificativo univoco relativo a firma (`sig_id`).

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...
    def list_signatures(self) -> list[Any]:
        """Elenca gli elementi relativi a firme email (`list_signatures`) di `EmailServicePort`.

        Returns:
            list[Any]: Collezione degli elementi estratti o elaborati.
        """
        ...


class MessagingServicePort(Protocol):
    """Protocollo strutturale `MessagingServicePort` che definisce il contratto per messaggistica istantanea servizio porta (del nucleo infrastrutturale di PaoloSoft).
    """
    def load_settings(self) -> dict[str, Any]:
        """Carica e inizializza impostazioni (`load_settings`) di `MessagingServicePort`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        ...
    def send_text(self, recipient: str, message: str, **kwargs: Any) -> Any:
        """Invia o notifica testo (`send_text`) di `MessagingServicePort`.

        Args:
            recipient (str): Destinatario singolo del messaggio o dell'email.
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...


class DocumentServicePort(Protocol):
    """Protocollo strutturale `DocumentServicePort` che definisce il contratto per documento servizio porta (del nucleo infrastrutturale di PaoloSoft).
    """
    def render_html(self, context: dict[str, Any], *, template_name: str = ..., template_path: Optional[str] = None) -> str:
        """Formatta e genera l'output per HTML (`render_html`) di `DocumentServicePort`.

        Args:
            context (dict[str, Any]): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            template_name (str): Stringa o testo per modello (template) nome (`template_name`).
            template_path (Optional[str]): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...
    def render_docx(self, context: dict[str, Any], output_path: str, *, template_name: str = ..., template_path: Optional[str] = None) -> str:
        """Formatta e genera l'output per documento Word DOCX (`render_docx`) di `DocumentServicePort`.

        Args:
            context (dict[str, Any]): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            output_path (str): Percorso di destinazione in cui salvare il file generato.
            template_name (str): Stringa o testo per modello (template) nome (`template_name`).
            template_path (Optional[str]): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...
    def render_whatsapp_text(self, context: dict[str, Any], *, template_path: Optional[str] = None) -> str:
        """Formatta e genera l'output per whatsapp testo (`render_whatsapp_text`) di `DocumentServicePort`.

        Args:
            context (dict[str, Any]): Contesto browser Playwright (comprensivo di cookie SSO e storage state).
            template_path (Optional[str]): Percorso del file template (HTML o DOCX) da utilizzare per il rendering.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...
    def generate_breakfast_pdf(self, report: Any, **kwargs: Any) -> tuple[bool, str, Optional[bytes]]:
        """Costruisce e restituisce colazioni PDF (`generate_breakfast_pdf`) di `DocumentServicePort`.

        Args:
            report (Any): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...
    def generate_breakfast_weekly_image(self, excel_path: str, **kwargs: Any) -> tuple[bool, str, dict[str, Any], Optional[bytes]]:
        """Costruisce e restituisce colazioni settimanale immagine (`generate_breakfast_weekly_image`) di `DocumentServicePort`.

        Args:
            excel_path (str): Percorso del file Excel settimanale delle colazioni (`.xlsx`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            tuple[bool, str, dict[str, Any], Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...
    def generate_housekeeping_pdf(self, report: Any, **kwargs: Any) -> tuple[bool, str, Optional[bytes]]:
        """Costruisce e restituisce Situazione Governante PDF (`generate_housekeeping_pdf`) di `DocumentServicePort`.

        Args:
            report (Any): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...
    def generate_housekeeping_excel(self, report: Any, **kwargs: Any) -> tuple[bool, str, Optional[bytes]]:
        """Costruisce e restituisce Situazione Governante Excel (`generate_housekeeping_excel`) di `DocumentServicePort`.

        Args:
            report (Any): Oggetto di dominio contenente i dati elaborati del report giornaliero.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            tuple[bool, str, Optional[bytes]]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
        """
        ...


def register_service_client_factories(factories: dict[str, Callable[[], Any]]) -> None:
    """Avvia, configura o prepara servizio client factories (`register_service_client_factories`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        factories (dict[str, Callable[[], Any]]): Parametro relativo a factories (`factories`).
    """
    with _LOCK:
        for key, fn in factories.items():
            if fn is not None:
                _CLIENT_FACTORIES[str(key).strip().lower()] = fn


def register_headless_bootstrap_hook(fn: Callable[..., None]) -> None:
    """Avvia, configura o prepara headless inizializzazione hook (`register_headless_bootstrap_hook`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        fn (Callable[..., None]): Parametro relativo a funzione (`fn`).
    """
    global _HEADLESS_BOOTSTRAP_FN
    with _LOCK:
        _HEADLESS_BOOTSTRAP_FN = fn


def invoke_headless_bootstrap(
    service_name: str,
    *,
    init_db: bool = True,
    register_print_ports: bool = False,
) -> None:
    """Esegue la procedura di headless inizializzazione (`invoke_headless_bootstrap`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        service_name (str): Stringa o testo per servizio nome (`service_name`).
        init_db (bool): Parametro relativo a inizializzazione database (`init_db`).
        register_print_ports (bool): Parametro relativo a registrazione stampa porte applicative (`register_print_ports`).
    """
    with _LOCK:
        fn = _HEADLESS_BOOTSTRAP_FN
    if fn is not None:
        fn(service_name, init_db=init_db, register_print_ports=register_print_ports)


def _get_service_client(service_key: str) -> Any:
    """Recupera e restituisce servizio client (`_get_service_client`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        service_key (str): Chiave identificativa del microservizio (es. `'core_api'`, `'pms'`, `'payments'`, `'email'`, `'document'`, `'messaging'`).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.

    Raises:
        ServicePortNotRegisteredError: Se si verifica una condizione di errore gestita da `ServicePortNotRegisteredError`.
    """
    key = service_key.strip().lower()
    with _LOCK:
        factory = _CLIENT_FACTORIES.get(key)
    if factory is None:
        raise ServicePortNotRegisteredError(
            f"Service client port '{key}' non registrato: esegui il bootstrap applicativo prima dell'uso."
        )
    return factory()


def get_core_service_client() -> CoreApiPort:
    """Recupera e restituisce nucleo servizio client (`get_core_service_client`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        CoreApiPort: Istanza di `CoreApiPort` risultante dall'esecuzione.
    """
    return _get_service_client("core_api")


def get_pms_service_client() -> PmsServicePort:
    """Recupera e restituisce PMS TeamSystem servizio client (`get_pms_service_client`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        PmsServicePort: Istanza di `PmsServicePort` risultante dall'esecuzione.
    """
    return _get_service_client("pms")


def get_payments_service_client() -> PaymentsServicePort:
    """Recupera e restituisce pagamenti servizio client (`get_payments_service_client`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        PaymentsServicePort: Istanza di `PaymentsServicePort` risultante dall'esecuzione.
    """
    return _get_service_client("payments")


def get_email_service_client() -> EmailServicePort:
    """Recupera e restituisce email servizio client (`get_email_service_client`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        EmailServicePort: Istanza di `EmailServicePort` risultante dall'esecuzione.
    """
    return _get_service_client("email")


def get_messaging_service_client() -> MessagingServicePort:
    """Recupera e restituisce messaggistica istantanea servizio client (`get_messaging_service_client`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        MessagingServicePort: Istanza di `MessagingServicePort` risultante dall'esecuzione.
    """
    return _get_service_client("messaging")


def get_document_service_client() -> DocumentServicePort:
    """Recupera e restituisce documento servizio client (`get_document_service_client`) (del nucleo infrastrutturale di PaoloSoft).

    Returns:
        DocumentServicePort: Istanza di `DocumentServicePort` risultante dall'esecuzione.
    """
    return _get_service_client("document")
