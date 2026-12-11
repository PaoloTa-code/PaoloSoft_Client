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


class CheckinServicePort(Protocol):
    """Protocollo strutturale `CheckinServicePort` per il client HTTP del Check-in da Smartphone (`core/service_ports.py`)."""

    def get_status(self) -> dict[str, Any]:
        """Restituisce lo stato operativo Ollama GPU e l'URL PWA (`get_status`).

        Returns:
            dict[str, Any]: Stato runtime AI locale e indirizzo PWA.
        """
        ...

    def create_pairing_code(
        self,
        *,
        server_url: Optional[str] = None,
        ttl_seconds: int = 300,
        device_label: Optional[str] = None,
    ) -> dict[str, Any]:
        """Genera codice OTP monouso e URL QR di pairing (`create_pairing_code`).

        Args:
            server_url (Optional[str]): URL server opzionale.
            ttl_seconds (int): Validità codice in secondi.
            device_label (Optional[str]): Nome suggerito opzionale per l'iPad/dispositivo.

        Returns:
            dict[str, Any]: Dizionario con `code`, `pairing_url`, `checkin_url`, `ttl_seconds`, `device_label`.
        """
        ...

    def list_devices(self, *, include_revoked: bool = False) -> list[dict[str, Any]]:
        """Elenca i dispositivi iPad e smartphone associati al check-in (`list_devices`).

        Args:
            include_revoked (bool): Se `True`, include anche i dispositivi revocati.

        Returns:
            list[dict[str, Any]]: Elenco dispositivi associati.
        """
        ...

    def rename_device(self, device_id: str, label: str) -> dict[str, Any]:
        """Rinomina un dispositivo associato (`rename_device`).

        Args:
            device_id (str): Identificativo `dev_...` del dispositivo.
            label (str): Nuova etichetta leggibile.

        Returns:
            dict[str, Any]: Record dispositivo aggiornato.
        """
        ...

    def revoke_device(self, device_id: str) -> dict[str, Any]:
        """Revoca l'accesso di un singolo dispositivo associato (`revoke_device`).

        Args:
            device_id (str): Identificativo `dev_...` del dispositivo.

        Returns:
            dict[str, Any]: Esito revoca con eventuale conteggio lease rilasciati.
        """
        ...

    def lookup_documents(self) -> list[dict[str, Any]]:
        """Recupera il catalogo tipi documento TeamSystem (`lookup_documents`).

        Returns:
            list[dict[str, Any]]: Elenco tipologie documento.
        """
        ...

    def lookup_countries(self, *, query: Optional[str] = None, limit: int = 300) -> list[dict[str, Any]]:
        """Recupera o cerca gli Stati TeamSystem (`lookup_countries`).

        Args:
            query (Optional[str]): Filtro opzionale.
            limit (int): Numero massimo di risultati.

        Returns:
            list[dict[str, Any]]: Elenco Paesi TeamSystem.
        """
        ...

    def lookup_municipalities(self, query: str, *, limit: int = 30) -> list[dict[str, Any]]:
        """Cerca i Comuni Italiani TeamSystem (`lookup_municipalities`).

        Args:
            query (str): Prefisso comune.
            limit (int): Numero massimo risultati.

        Returns:
            list[dict[str, Any]]: Elenco Comuni trovati.
        """
        ...

    def list_sessions(
        self,
        *,
        status: Optional[str] = None,
        arrival_date: Optional[str] = None,
        only_with_media: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Elenca le sessioni check-in dal Server (`list_sessions`).

        Args:
            status (Optional[str]): Filtro stato.
            arrival_date (Optional[str]): Filtro data arrivo.
            only_with_media (bool): Se `True`, solo sessioni con foto attive.
            limit (int): Limite risultati.

        Returns:
            list[dict[str, Any]]: Lista sessioni.
        """
        ...

    def get_session(self, session_id: str, *, sync_pms_guests: bool = False) -> dict[str, Any]:
        """Recupera il dettaglio completo di una sessione (`get_session`).

        Args:
            session_id (str): UUID sessione.
            sync_pms_guests (bool): Se `True`, sincronizza eventuali anagrafiche già presenti sul PMS negli slot vuoti.

        Returns:
            dict[str, Any]: Dettaglio sessione.
        """
        ...

    def delete_session(self, session_id: str) -> dict[str, Any]:
        """Elimina definitivamente una sessione check-in e tutte le sue foto dal Server (`delete_session`).

        Args:
            session_id (str): UUID sessione.

        Returns:
            dict[str, Any]: Riepilogo eliminazione.
        """
        ...

    def purge_sessions(
        self,
        *,
        session_ids: Optional[list[str]] = None,
        only_synced: bool = False,
        delete_all: bool = False,
    ) -> dict[str, Any]:
        """Elimina manualmente in blocco sessioni check-in e relative foto dal Server (`purge_sessions`).

        Args:
            session_ids (Optional[list[str]]): Eventuali UUID sessione specifici.
            only_synced (bool): Solo sessioni già sincronizzate su TeamSystem.
            delete_all (bool): Elimina tutte le sessioni check-in salvate.

        Returns:
            dict[str, Any]: Riepilogo sessioni e file eliminati.
        """
        ...

    def add_guest_slot(self, session_id: str) -> dict[str, Any]:
        """Aggiunge uno slot ospite alla sessione (`add_guest_slot`).

        Args:
            session_id (str): UUID sessione.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        ...

    def delete_guest_slot(self, session_id: str, slot_index: int) -> dict[str, Any]:
        """Rimuove uno slot ospite dalla sessione (`delete_guest_slot`).

        Args:
            session_id (str): UUID sessione.
            slot_index (int): Indice 1-based dello slot.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        ...

    def patch_guest_slot(
        self,
        session_id: str,
        slot_index: int,
        *,
        data: Optional[dict[str, Any]] = None,
        guest_type: Optional[str] = None,
        is_minor_without_document: Optional[bool] = None,
        without_document: Optional[bool] = None,
        without_document_member_type: Optional[str] = None,
        copy_from_guarantor: bool = False,
    ) -> dict[str, Any]:
        """Aggiorna i dati anagrafici, lo switch senza documento o copia i dati dal garante (`patch_guest_slot`).

        Args:
            session_id (str): UUID sessione.
            slot_index (int): Indice 1-based dello slot.
            data (Optional[dict[str, Any]]): Dati anagrafici modificati.
            guest_type (Optional[str]): Ruolo ospite esplicito.
            is_minor_without_document (Optional[bool]): Alias retrocompatibile del toggle senza documento.
            without_document (Optional[bool]): Toggle rapido Familiare / Membro gruppo senza documento.
            without_document_member_type (Optional[str]): `'FAMILY'` oppure `'GROUP_MEMBER'`.
            copy_from_guarantor (bool): Se `True`, copia Cognome/Cittadinanza/Residenza da Ospite 1.

        Returns:
            dict[str, Any]: Sessione aggiornata.
        """
        ...

    def submit_to_pms(
        self,
        session_id: str,
        *,
        operation_id: Optional[str] = None,
        upload_guarantee: bool = True,
        upload_documents: bool = True,
        upload_auth_form: bool = True,
    ) -> dict[str, Any]:
        """Invia gli ospiti e gli allegati (documenti, garanzia e modulo firmato) a TeamSystem (`submit_to_pms`).

        Args:
            session_id (str): UUID sessione.
            operation_id (Optional[str]): ID operazione opzionale.
            upload_guarantee (bool): Se `True`, allega anche le foto garanzia.
            upload_documents (bool): Se `True`, allega anche le foto dei documenti ospiti.
            upload_auth_form (bool): Se `True`, allega anche il Modulo Autorizzazione firmato.

        Returns:
            dict[str, Any]: Esito sincronizzazione PMS.
        """
        ...

    def get_auth_form_prefill(self, session_id: str) -> dict[str, Any]:
        """Recupera i dati precompilati del Modulo Autorizzazione per una sessione (`get_auth_form_prefill`).

        Args:
            session_id (str): UUID sessione.

        Returns:
            dict[str, Any]: Payload di precompilazione.
        """
        ...

    def update_guarantee_meta(self, session_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Aggiorna le impostazioni pre-firma e/o i campi carta in RAM (`update_guarantee_meta`).

        Args:
            session_id (str): UUID sessione.
            payload (dict[str, Any]): Campi da aggiornare.

        Returns:
            dict[str, Any]: Risposta con `session` e `card_data`.
        """
        ...

    def retry_card_ocr(self, session_id: str, *, ocr_mode: str = "classic") -> dict[str, Any]:
        """Riesegue l'OCR sulla carta di credito salvata nella sessione (`retry_card_ocr`).

        Args:
            session_id (str): UUID sessione.
            ocr_mode (str): Modalità OCR (`'classic'` o `'ai'`).

        Returns:
            dict[str, Any]: Risposta con `session` e `card_data`.
        """
        ...

    def download_media_bytes(self, media_id: str) -> bytes:
        """Scarica i byte autenticati di una foto check-in (`download_media_bytes`).

        Args:
            media_id (str): UUID media.

        Returns:
            bytes: Payload binario immagine.
        """
        ...

    def delete_media_manual(self, media_id: str) -> dict[str, Any]:
        """Elimina manualmente una singola foto dal Server (`delete_media_manual`).

        Args:
            media_id (str): UUID media.

        Returns:
            dict[str, Any]: Riepilogo eliminazione.
        """
        ...

    def get_config(self) -> dict[str, Any]:
        """Recupera la configurazione AI/OCR Check-in e i modelli disponibili (`get_config`).

        Returns:
            dict[str, Any]: Configurazione corrente e lista modelli Ollama.
        """
        ...

    def update_config(
        self,
        *,
        vlm_model: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        num_ctx: Optional[int] = None,
        vlm_model_num_ctx: Optional[dict[str, int]] = None,
        keep_alive: Optional[int | str] = None,
        ollama_flash_attention: Optional[bool] = None,
        ollama_kv_cache_type: Optional[str] = None,
        ollama_num_parallel: Optional[int] = None,
        ollama_max_loaded_models: Optional[int] = None,
        warmup_on_startup: Optional[bool] = None,
        ollama_autostart_on_startup: Optional[bool] = None,
        vlm_max_image_dimension: Optional[int] = None,
        ocr_enabled: Optional[bool] = None,
        ollama_base_url: Optional[str] = None,
        allow_mobile_direct_pms_submit: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Aggiorna a caldo modello VLM o parametri AI/runtime sul Server (`update_config`).

        Args:
            vlm_model (Optional[str]): Tag modello Ollama da attivare.
            timeout_seconds (Optional[float]): Timeout massimo in secondi.
            num_ctx (Optional[int]): Context window (`num_ctx`) per il modello scelto.
            vlm_model_num_ctx (Optional[dict[str, int]]): Mappa opzionale `{modello: num_ctx}`.
            keep_alive (Optional[int | str]): Permanenza modello in VRAM (`-1`, `0` o durata es. `'30m'`).
            ollama_flash_attention (Optional[bool]): Abilita `OLLAMA_FLASH_ATTENTION=1`.
            ollama_kv_cache_type (Optional[str]): Quantizzazione KV cache (`'q8_0'`, `'f16'`, `'q4_0'`).
            ollama_num_parallel (Optional[int]): Slot paralleli Ollama (`1..4`).
            ollama_max_loaded_models (Optional[int]): Massimo modelli simultanei in VRAM (`1..4`).
            warmup_on_startup (Optional[bool]): Pre-caricamento VRAM all'avvio del Server.
            ollama_autostart_on_startup (Optional[bool]): Avvio automatico Ollama locale allo startup del Server.
            vlm_max_image_dimension (Optional[int]): Lato lungo max in pixel per copia immagini VLM.
            ocr_enabled (Optional[bool]): Abilitazione OCR.
            ollama_base_url (Optional[str]): URL base Ollama.

        Returns:
            dict[str, Any]: Configurazione aggiornata e stato verifica modello.
        """
        ...

    def warmup_model(
        self,
        *,
        model: Optional[str] = None,
        num_ctx: Optional[int] = None,
        keep_alive: Optional[int | str] = None,
        restart_ollama: bool = False,
        apply_runtime_env: bool = False,
    ) -> dict[str, Any]:
        """Pre-carica il modello VLM in VRAM sul Server (con eventuale riavvio Ollama locale) (`warmup_model`).

        Args:
            model (Optional[str]): Modello opzionale da pre-caricare.
            num_ctx (Optional[int]): Context window opzionale.
            keep_alive (Optional[int | str]): Permanenza in VRAM opzionale.
            restart_ollama (bool): Se `True`, riavvia `ollama serve` locale con le env vars aggiornate.
            apply_runtime_env (bool): Se `True`, aggiorna le variabili ambiente utente Windows.

        Returns:
            dict[str, Any]: Report del pre-caricamento VRAM.
        """
        ...

    def pull_model(self, model: str, *, set_active: bool = True) -> dict[str, Any]:
        """Avvia sul Server il download in background di un modello Ollama (`pull_model`).

        Args:
            model (str): Tag modello Ollama da scaricare.
            set_active (bool): Se `True`, attiva il modello al termine.

        Returns:
            dict[str, Any]: Stato iniziale del download.
        """
        ...

    def get_pull_status(self) -> dict[str, Any]:
        """Interroga l'avanzamento live del download modello Ollama (`get_pull_status`).

        Returns:
            dict[str, Any]: Stato avanzamento download.
        """
        ...

    def retry_guest_ocr(
        self,
        session_id: str,
        slot_index: int,
        *,
        hint_document_type: Optional[str] = None,
        ocr_mode: str = "classic",
    ) -> dict[str, Any]:
        """Riavvia l'elaborazione OCR (classica o AI) sulle foto già salvate di uno slot ospite (`retry_guest_ocr`).

        Args:
            session_id (str): UUID sessione.
            slot_index (int): Indice 1-based dello slot ospite.
            hint_document_type (Optional[str]): Eventuale suggerimento tipo documento.
            ocr_mode (str): Modalità richiesta (`'classic'` di default senza LLM, oppure `'ai'`).

        Returns:
            dict[str, Any]: Sessione aggiornata con slot in stato `PROCESSING`.
        """
        ...

    def purge_media_manual(
        self,
        *,
        session_ids: Optional[list[str]] = None,
        only_synced: bool = False,
        departed_before: Optional[str] = None,
    ) -> dict[str, Any]:
        """Elimina manualmente in blocco le foto filtrate dal Server (`purge_media_manual`).

        Args:
            session_ids (Optional[list[str]]): Eventuali ID sessione.
            only_synced (bool): Solo sessioni già sincronizzate su PMS.
            departed_before (Optional[str]): Solo partenze entro la data ISO.

        Returns:
            dict[str, Any]: Riepilogo file eliminati e byte liberati.
        """
        ...


def get_checkin_service_client() -> CheckinServicePort:
    """Recupera il client HTTP del modulo Check-in da Smartphone tramite port esagonale (`get_checkin_service_client`).

    Returns:
        CheckinServicePort: Istanza registrata del client Check-in.
    """
    return _get_service_client("checkin")
