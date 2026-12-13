"""Modulo `core/exceptions.py` dedicato a eccezioni (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

from typing import Any, Optional

from core.error_location import (
    SourceLocation,
    append_source_location,
    capture_caller_location,
    extract_traceback_location,
    parse_source_location_tag,
)


class PaoloSoftError(Exception):
    """Errore applicativo strutturato di PaoloSoft con codice identificativo e contesto diagnostico (Codice errore: `PS-GEN-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
        message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        details (dict[str, Any]): Dizionario opzionale con metadati diagnostici aggiuntivi.
        source_location (Optional[SourceLocation]): Coordinate sorgente (`file`, `line`, `column`) del punto di origine dell'errore.
        source_file (str): Percorso normalizzato del file sorgente in cui si è verificato l'errore.
        source_line (int): Numero di riga (1-based) in cui si è verificato l'errore.
        source_column (int): Numero di carattere/colonna (1-based) in cui si è verificato l'errore.
    """

    code: str = "PS-GEN-000"
    description: str = (
        "Errore applicativo strutturato di PaoloSoft con codice identificativo e contesto diagnostico."
    )

    def __init__(
        self,
        message: str = "",
        *,
        code: Optional[str] = None,
        description: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
        source_location: Optional[SourceLocation] = None,
    ) -> None:
        """Inizializza una nuova istanza di `PaoloSoftError` configurando lo stato interno e le dipendenze.

        Args:
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
            code (Optional[str]): Codice identificativo univoco dell'errore o dell'entità.
            description (Optional[str]): Descrizione testuale completa.
            details (Optional[dict[str, Any]]): Dizionario opzionale con metadati diagnostici aggiuntivi.
            source_location (Optional[SourceLocation]): Coordinate sorgente esplicite (opzionale; rilevate automaticamente dallo stack se omesse).
        """
        self.code: str = (code or self.__class__.code).strip()
        self.description: str = (description or self.__class__.description).strip()
        self.message: str = (str(message).strip() if message else self.description)
        self.details: dict[str, Any] = dict(details) if isinstance(details, dict) else {}
        loc = source_location
        if loc is None and isinstance(self.details.get("source_location"), dict):
            loc = SourceLocation.from_dict(self.details.get("source_location"))
        if loc is None:
            loc = parse_source_location_tag(self.message)
        if loc is None:
            loc = capture_caller_location(skip_files=(__file__,))
        self.source_location: Optional[SourceLocation] = loc
        self.source_file: str = loc.file if loc is not None else ""
        self.source_line: int = loc.line if loc is not None else 0
        self.source_column: int = loc.column if loc is not None else 0
        if loc is not None and "source_location" not in self.details:
            self.details["source_location"] = loc.to_dict()
        super().__init__(self.message)

    def get_source_location(self) -> Optional[SourceLocation]:
        """Restituisce le coordinate sorgente più accurate per questa eccezione (`get_source_location`).

        Mantiene le coordinate remote se propagate da un microservizio HTTP; altrimenti privilegia
        il punto di `raise` nel traceback se disponibile, ricadendo sulla posizione di istanziazione.

        Returns:
            Optional[SourceLocation]: Coordinate `file:riga:carattere` oppure `None`.
        """
        if self.details.get("source_location_remote"):
            remote_loc = SourceLocation.from_dict(self.details.get("source_location"))
            if remote_loc is not None:
                return remote_loc
        parsed = parse_source_location_tag(self.message)
        if parsed is not None:
            return parsed
        if self.__traceback__ is not None:
            tb_loc = extract_traceback_location(self.__traceback__, skip_files=(__file__,))
            if tb_loc is not None:
                return tb_loc
        return self.source_location

    def __str__(self) -> str:
        """Restituisce il messaggio di errore comprensivo di `[file:riga:carattere]` (`__str__`).

        Returns:
            str: Messaggio diagnostico leggibile con coordinate sorgente.
        """
        return append_source_location(self.message, self.get_source_location())

    def format_debug(self) -> str:
        """Formatta e genera l'output per debug (`format_debug`) di `PaoloSoftError`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        loc = self.get_source_location()
        loc_part = f" {loc.format_tag()}" if loc is not None else ""
        ctx = f" | details={self.details}" if self.details else ""
        return f"[{self.code}] {self.__class__.__name__}: {self.message}{loc_part} ({self.description}){ctx}"

    def to_dict(self) -> dict[str, Any]:
        """Esegue l'operazione di a dizionario (`to_dict`) di `PaoloSoftError`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        loc = self.get_source_location()
        return {
            "exception": self.__class__.__name__,
            "code": self.code,
            "message": self.message,
            "formatted_message": str(self),
            "description": self.description,
            "source_location": loc.to_dict() if loc is not None else None,
            "details": dict(self.details),
        }


# ============================================================================
# Base Category Exceptions (aligned with standard Python built-in hierarchy)
# ============================================================================


class PaoloSoftValidationError(PaoloSoftError, ValueError):
    """Violazione di validazione dei dati di input, parametri di configurazione o invarianti di dominio (Codice errore: `PS-VAL-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-VAL-000"
    description: str = (
        "Violazione di validazione dei dati di input, parametri di configurazione o invarianti di dominio."
    )


class PaoloSoftRuntimeError(PaoloSoftError, RuntimeError):
    """Errore operativo a tempo di esecuzione in un flusso applicativo, job schedulato o integrazione esterna (Codice errore: `PS-RUN-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-RUN-000"
    description: str = (
        "Errore operativo a tempo di esecuzione in un flusso applicativo, job schedulato o integrazione esterna."
    )


class PaoloSoftPermissionError(PaoloSoftError, PermissionError):
    """Operazione bloccata da un lock concorrente su file/risorsa o da un vincolo di permessi/sicurezza (Codice errore: `PS-PERM-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PERM-000"
    description: str = (
        "Operazione bloccata da un lock concorrente su file/risorsa o da un vincolo di permessi/sicurezza."
    )


class PaoloSoftFileNotFoundError(PaoloSoftError, FileNotFoundError):
    """File o risorsa locale obbligatoria (database, template o allegato) non trovata sul filesystem (Codice errore: `PS-FILE-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-FILE-000"
    description: str = (
        "File o risorsa locale obbligatoria (database, template o allegato) non trovata sul filesystem."
    )


class PaoloSoftLookupError(PaoloSoftError, KeyError):
    """Chiave o identificativo richiesto non registrato all'interno del registro o catalogo applicativo (Codice errore: `PS-LKP-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-LKP-000"
    description: str = (
        "Chiave o identificativo richiesto non registrato all'interno del registro o catalogo applicativo."
    )

    def __str__(self) -> str:
        """Restituisce la rappresentazione testuale leggibile dell'istanza di `PaoloSoftLookupError`.

        Returns:
            str: Stringa formattata comprensiva di `[file:riga:carattere]`.
        """
        return PaoloSoftError.__str__(self)


class PaoloSoftNotImplementedError(PaoloSoftError, NotImplementedError):
    """Funzionalità, strategia di calcolo o capacità del provider esterno non supportata o non implementata (Codice errore: `PS-NIMPL-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-NIMPL-000"
    description: str = (
        "Funzionalità, strategia di calcolo o capacità del provider esterno non supportata o non implementata."
    )


class PaoloSoftConnectionError(PaoloSoftRuntimeError, ConnectionError):
    """Impossibile stabilire o mantenere la connessione di rete verso il microservizio, database o gateway esterno (Codice errore: `PS-CONN-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CONN-000"
    description: str = (
        "Impossibile stabilire o mantenere la connessione di rete verso il microservizio, database o gateway esterno."
    )


class PaoloSoftTimeoutError(PaoloSoftRuntimeError, TimeoutError):
    """Superato il tempo massimo di attesa (timeout) durante un'operazione di rete o automazione browser (Codice errore: `PS-TIME-000`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-TIME-000"
    description: str = (
        "Superato il tempo massimo di attesa (timeout) durante un'operazione di rete o automazione browser."
    )


# ============================================================================
# 1. Core, Configuration, Database, Localization & Ports
# ============================================================================


class ConfigurationFormatError(PaoloSoftValidationError):
    """Il file di configurazione locale config.json è corrotto o non contiene un oggetto JSON valido alla radice (Codice errore: `PS-CFG-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CFG-001"
    description: str = (
        "Il file di configurazione locale config.json è corrotto o non contiene un oggetto JSON valido alla radice."
    )


class FirebirdDependencyMissingError(PaoloSoftRuntimeError):
    """I pacchetti Python obbligatori per Firebird 5.0 ('firebird-driver', 'sqlalchemy-firebird') non sono installati nell'ambiente virtuale corrente (Codice errore: `PS-DB-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-DB-001"
    description: str = (
        "I pacchetti Python obbligatori per Firebird 5.0 ('firebird-driver', 'sqlalchemy-firebird') "
        "non sono installati nell'ambiente virtuale corrente."
    )


class FirebirdCredentialsMissingError(PaoloSoftRuntimeError):
    """La password per la connessione TCP a Firebird 5.0 non è configurata. Impostare la variabile d'ambiente FIREBIRD_PASSWORD oppure la chiave 'firebird_password' in config.json (Codice errore: `PS-DB-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-DB-002"
    description: str = (
        "La password per la connessione TCP a Firebird 5.0 non è configurata. Impostare la variabile "
        "d'ambiente FIREBIRD_PASSWORD oppure la chiave 'firebird_password' in config.json."
    )


class DatabaseMigrationConfigError(PaoloSoftValidationError):
    """L'orchestratore di migrazione schema è stato invocato senza un'istanza valida di SQLAlchemy Engine (Codice errore: `PS-DB-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-DB-003"
    description: str = (
        "L'orchestratore di migrazione schema è stato invocato senza un'istanza valida di SQLAlchemy Engine."
    )


class UnsafeSystemSettingsColumnError(PaoloSoftValidationError):
    """Tentativo di lettura o scrittura su una colonna di system_settings non presente nella whitelist dello schema ORM (Codice errore: `PS-DB-004`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-DB-004"
    description: str = (
        "Tentativo di lettura o scrittura su una colonna di system_settings non presente nella whitelist dello schema ORM."
    )


class DatabaseSourceNotFoundError(PaoloSoftFileNotFoundError):
    """Il file database SQLite sorgente specificato per la migrazione storica verso Firebird 5.0 non esiste sul disco (Codice errore: `PS-DB-005`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-DB-005"
    description: str = (
        "Il file database SQLite sorgente specificato per la migrazione storica verso Firebird 5.0 non esiste sul disco."
    )


class DatabaseIntegrityCheckError(PaoloSoftRuntimeError):
    """Controllo di integrità del database o verifica di coerenza del numero di record tra SQLite e Firebird fallito (Codice errore: `PS-DB-006`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-DB-006"
    description: str = (
        "Controllo di integrità del database o verifica di coerenza del numero di record tra SQLite e Firebird fallito."
    )


class DatabaseTargetUnreachableError(PaoloSoftConnectionError):
    """Il database esplicitamente configurato in config.json non è raggiungibile o ha fallito il controllo di integrità; fallback silenzioso verso un DB vuoto bloccato per sicurezza (Codice errore: `PS-DB-007`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-DB-007"
    description: str = (
        "Il database esplicitamente configurato in config.json non è raggiungibile o ha fallito il controllo di integrità; "
        "il fallback silenzioso verso un nuovo database vuoto è bloccato per proteggere i dati di produzione."
    )


class InvalidLanguageCodeError(PaoloSoftValidationError):
    """Il codice lingua fornito al sistema di localizzazione è vuoto o non rispetta il formato previsto (Codice errore: `PS-LOC-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-LOC-001"
    description: str = (
        "Il codice lingua fornito al sistema di localizzazione è vuoto o non rispetta il formato previsto."
    )


class PrintPortNotRegisteredError(PaoloSoftRuntimeError):
    """Nessun adattatore di rendering PDF o stampa fisica risulta registrato in PrintPortRegistry (Codice errore: `PS-PORT-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PORT-001"
    description: str = (
        "Nessun adattatore di rendering PDF o stampa fisica risulta registrato in PrintPortRegistry."
    )


class ServicePortNotRegisteredError(PaoloSoftRuntimeError):
    """La porta client del microservizio richiesto non è stata registrata durante il bootstrap dell'applicazione (Codice errore: `PS-PORT-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PORT-002"
    description: str = (
        "La porta client del microservizio richiesto non è stata registrata durante il bootstrap dell'applicazione."
    )


class UiPortNotRegisteredError(PaoloSoftRuntimeError):
    """L'adattatore UI richiesto non risulta registrato in core.ui_ports: verificare l'inizializzazione della shell Qt (Codice errore: `PS-PORT-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PORT-003"
    description: str = (
        "L'adattatore UI richiesto non risulta registrato in core.ui_ports: verificare l'inizializzazione della shell Qt."
    )


class SettingsPortNotRegisteredError(PaoloSoftRuntimeError):
    """Modello ORM o porta applicativa mancante in SettingsPageRegistry durante l'apertura delle impostazioni UI (Codice errore: `PS-PORT-004`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PORT-004"
    description: str = (
        "Modello ORM o porta applicativa mancante in SettingsPageRegistry durante l'apertura delle impostazioni UI."
    )


# ============================================================================
# 2. CLI & Scheduler / Topology
# ============================================================================


class CliInvalidDateArgumentError(PaoloSoftValidationError):
    """Argomento data della riga di comando non valido: è richiesto il formato standard ISO YYYY-MM-DD (Codice errore: `PS-CLI-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CLI-001"
    description: str = (
        "Argomento data della riga di comando non valido: è richiesto il formato standard ISO YYYY-MM-DD."
    )


class CliUnknownTaskError(PaoloSoftValidationError):
    """Identificativo del job o task schedulato sconosciuto: verificare i preset supportati dallo scheduler (Codice errore: `PS-CLI-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CLI-002"
    description: str = (
        "Identificativo del job o task schedulato sconosciuto: verificare i preset supportati dallo scheduler."
    )


class SchedulerNetworkConfigError(PaoloSoftValidationError):
    """Parametri di rete o topologia LAN non validi (bind_host, lan_subnet, IP server o percorso Firebird mancante) (Codice errore: `PS-SCHED-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-SCHED-001"
    description: str = (
        "Parametri di rete o topologia LAN non validi (bind_host, lan_subnet, IP server o percorso Firebird mancante)."
    )


class ServerTopologyDiscoveryError(PaoloSoftConnectionError):
    """Impossibile completare la configurazione della topologia Server/Client LAN per mancata raggiungibilità del server PaoloSoft o blocco sul file database Firebird (.fdb) (Codice errore: `PS-SCHED-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-SCHED-002"
    description: str = (
        "Impossibile completare la configurazione della topologia Server/Client LAN per mancata raggiungibilità "
        "del server PaoloSoft o blocco sul file database Firebird (.fdb)."
    )


# ============================================================================
# 3. Quotes & Confirmations Domain, Persistence & UI
# ============================================================================


class DocumentInvariantError(PaoloSoftValidationError):
    """Violazione di un invariante del dominio Preventivi/Conferme (importi o progressivi negativi, date check-in/out invertite, sconto > 100%, anagrafica ospite o hash_id mancante) (Codice errore: `PS-QT-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-001"
    description: str = (
        "Violazione di un invariante del dominio Preventivi/Conferme (importi o progressivi negativi, "
        "date check-in/out invertite, sconto > 100%, anagrafica ospite o hash_id mancante)."
    )


class LineItemValidationError(PaoloSoftValidationError):
    """Riga documento (camera, supplemento, sezione o sala meeting) con quantità inferiore a 1, prezzo/aliquota/capienza negativa o logica di calcolo non valida (Codice errore: `PS-QT-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-002"
    description: str = (
        "Riga documento (camera, supplemento, sezione o sala meeting) con quantità inferiore a 1, "
        "prezzo/aliquota/capienza negativa o logica di calcolo non valida."
    )


class UnsupportedPricingStrategyError(PaoloSoftNotImplementedError):
    """Strategia di tariffazione camera o logica di calcolo supplemento non registrata nel motore di pricing (Codice errore: `PS-QT-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-003"
    description: str = (
        "Strategia di tariffazione camera o logica di calcolo supplemento non registrata nel motore di pricing."
    )


class ScrapingOccupancyValidationError(PaoloSoftValidationError):
    """La richiesta di verifica disponibilità web deve contenere almeno una configurazione di occupazione camera (Codice errore: `PS-QT-004`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-004"
    description: str = (
        "La richiesta di verifica disponibilità web deve contenere almeno una configurazione di occupazione camera."
    )


class OptionExpirationValidationError(PaoloSoftValidationError):
    """Parametri obbligatori mancanti per la registrazione o l'acquisizione (claim) delle scadenze opzioni PMS (Codice errore: `PS-QT-005`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-005"
    description: str = (
        "Parametri obbligatori mancanti per la registrazione o l'acquisizione (claim) delle scadenze opzioni PMS."
    )


class OptionNotificationDispatchError(PaoloSoftRuntimeError):
    """Invio della notifica di rilascio opzione scaduta fallito sul canale di messaggistica o email configurato (Codice errore: `PS-QT-006`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-006"
    description: str = (
        "Invio della notifica di rilascio opzione scaduta fallito sul canale di messaggistica o email configurato."
    )


class QuoteConversionCancelledError(PaoloSoftRuntimeError):
    """Conversione del Preventivo in Conferma interrotta su richiesta esplicita dell'operatore (Codice errore: `PS-QT-007`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-007"
    description: str = (
        "Conversione del Preventivo in Conferma interrotta su richiesta esplicita dell'operatore."
    )


class CrudValidationError(PaoloSoftValidationError):
    """Valore non valido inserito nella finestra di modifica catalogo CRUD (es. valore numerico negativo) (Codice errore: `PS-QT-008`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-QT-008"
    description: str = (
        "Valore non valido inserito nella finestra di modifica catalogo CRUD (es. valore numerico negativo)."
    )


# ============================================================================
# 4. Breakfast & Housekeeping Features
# ============================================================================


class ExcelFileLockError(PaoloSoftPermissionError):
    """Il file Excel settimanale delle colazioni risulta bloccato da un'altra postazione/istanza di Excel oppure il file di lock sidecar non può essere acquisito o rimosso (Codice errore: `PS-BF-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-BF-001"
    description: str = (
        "Il file Excel settimanale delle colazioni risulta bloccato da un'altra postazione/istanza di Excel "
        "oppure il file di lock sidecar non può essere acquisito o rimosso."
    )


class PmsBreakfastExtractionUnsupportedError(PaoloSoftRuntimeError):
    """Il client PMS configurato non supporta l'estrazione dei dati di occupazione dal Cruscotto per il report colazioni (Codice errore: `PS-BF-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-BF-002"
    description: str = (
        "Il client PMS configurato non supporta l'estrazione dei dati di occupazione dal Cruscotto per il report colazioni."
    )


class PmsHousekeepingUnsupportedError(PaoloSoftNotImplementedError):
    """Il provider PMS selezionato non implementa l'estrazione dello snapshot per il report Situazione Governante (Codice errore: `PS-HK-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-HK-001"
    description: str = (
        "Il provider PMS selezionato non implementa l'estrazione dello snapshot per il report Situazione Governante."
    )


# ============================================================================
# 5. TeamSystem Hospitality PMS Integration
# ============================================================================


class PmsReservationValidationError(PaoloSoftValidationError):
    """Dati della richiesta di inserimento prenotazione PMS incompleti o non validi (nome/cognome ospite, camere allocate o date di arrivo/partenza incoerenti) (Codice errore: `PS-PMS-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PMS-001"
    description: str = (
        "Dati della richiesta di inserimento prenotazione PMS incompleti o non validi (nome/cognome ospite, "
        "camere allocate o date di arrivo/partenza incoerenti)."
    )


class PmsProviderNotConfiguredError(PaoloSoftRuntimeError):
    """Factory del client PMS o risolutore delle credenziali non registrato nei contratti del servizio PMS (Codice errore: `PS-PMS-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PMS-002"
    description: str = (
        "Factory del client PMS o risolutore delle credenziali non registrato nei contratti del servizio PMS."
    )


class UnsupportedPmsProviderError(PaoloSoftValidationError):
    """Identificativo del provider PMS non supportato dalla factory (atteso: 'teamsystem') (Codice errore: `PS-PMS-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PMS-003"
    description: str = (
        "Identificativo del provider PMS non supportato dalla factory (atteso: 'teamsystem')."
    )


class TeamSystemAuthExpiredError(PaoloSoftRuntimeError):
    """Token di autenticazione TeamSystem Hospitality (hic-token) mancante, scaduto o rifiutato dall'API GraphQL (HTTP 401/403) (Codice errore: `PS-PMS-004`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PMS-004"
    description: str = (
        "Token di autenticazione TeamSystem Hospitality (hic-token) mancante, scaduto o rifiutato dall'API GraphQL (HTTP 401/403)."
    )


class TeamSystemSecurityChallengeError(PaoloSoftRuntimeError):
    """TeamSystem ID richiede una verifica di sicurezza interattiva (CAPTCHA, Cloudflare Turnstile o codice 2FA/OTP) non completabile in modalità headless non presidiata (Codice errore: `PS-PMS-005`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PMS-005"
    description: str = (
        "TeamSystem ID richiede una verifica di sicurezza interattiva (CAPTCHA, Cloudflare Turnstile o codice 2FA/OTP) "
        "non completabile in modalità headless non presidiata."
    )


class TeamSystemSsoLoginError(PaoloSoftRuntimeError):
    """Autenticazione SSO su TeamSystem ID fallita per credenziali rifiutate, chiusura imprevista della finestra/popup del browser o timeout nel caricamento della Dashboard PMS (Codice errore: `PS-PMS-006`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PMS-006"
    description: str = (
        "Autenticazione SSO su TeamSystem ID fallita per credenziali rifiutate, chiusura imprevista della finestra/popup "
        "del browser o timeout nel caricamento della Dashboard PMS."
    )


class TeamSystemDrawerExecutionError(PaoloSoftRuntimeError):
    """Errore nell'automazione Layer 2 DOM del pannello prenotazione/caparra di TeamSystem PMS (camera/tariffa/metodo di pagamento non trovato, errore carrello o rifiuto del salvataggio) (Codice errore: `PS-PMS-007`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-PMS-007"
    description: str = (
        "Errore nell'automazione Layer 2 DOM del pannello prenotazione/caparra di TeamSystem PMS "
        "(camera/tariffa/metodo di pagamento non trovato, errore carrello o rifiuto del salvataggio)."
    )


# ============================================================================
# 6. Teya Business Payment Gateway
# ============================================================================


class PaymentLinkValidationError(PaoloSoftValidationError):
    """Parametri di creazione del link di pagamento Teya non validi: l'importo deve essere positivo e la causale non vuota (Codice errore: `PS-TEYA-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-TEYA-001"
    description: str = (
        "Parametri di creazione del link di pagamento Teya non validi: l'importo deve essere positivo e la causale non vuota."
    )


class UnsupportedPaymentGatewayError(PaoloSoftValidationError):
    """Provider del gateway di pagamento sconosciuto o non registrato in PaymentGatewayFactory (Codice errore: `PS-TEYA-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-TEYA-002"
    description: str = (
        "Provider del gateway di pagamento sconosciuto o non registrato in PaymentGatewayFactory."
    )


class TeyaCredentialsError(PaoloSoftValidationError):
    """Credenziali di accesso a Teya Business mancanti o rifiutate dal portale di autenticazione id.teya.com (Codice errore: `PS-TEYA-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-TEYA-003"
    description: str = (
        "Credenziali di accesso a Teya Business mancanti o rifiutate dal portale di autenticazione id.teya.com."
    )


class TeyaCaptchaChallengeError(PaoloSoftRuntimeError):
    """Rilevata sfida anti-bot (CAPTCHA) o richiesta di login interattivo sul portale Teya Business durante l'esecuzione in modalità browser headless (Codice errore: `PS-TEYA-004`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-TEYA-004"
    description: str = (
        "Rilevata sfida anti-bot (CAPTCHA) o richiesta di login interattivo sul portale Teya Business "
        "durante l'esecuzione in modalità browser headless."
    )


class TeyaLoginTimeoutError(PaoloSoftTimeoutError):
    """Timeout durante l'autenticazione sul portale Teya Business: la dashboard non è risultata attiva entro il limite massimo (Codice errore: `PS-TEYA-005`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-TEYA-005"
    description: str = (
        "Timeout durante l'autenticazione sul portale Teya Business: la dashboard non è risultata attiva entro il limite massimo."
    )


class TeyaDomLinkCreationError(PaoloSoftRuntimeError):
    """Creazione del link di pagamento Teya tramite fallback Layer 2 DOM fallita (errore selettore scadenza calendario, errore restituito dal portale o mancata estrazione dell'URL) (Codice errore: `PS-TEYA-006`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-TEYA-006"
    description: str = (
        "Creazione del link di pagamento Teya tramite fallback Layer 2 DOM fallita "
        "(errore selettore scadenza calendario, errore restituito dal portale o mancata estrazione dell'URL)."
    )


# ============================================================================
# 7. Email & Instant Messaging
# ============================================================================


class EmailServerNotConfiguredError(PaoloSoftValidationError):
    """Hostname del server di posta SMTP o IMAP non configurato nelle impostazioni di sistema (Codice errore: `PS-EMAIL-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-EMAIL-001"
    description: str = (
        "Hostname del server di posta SMTP o IMAP non configurato nelle impostazioni di sistema."
    )


class EmailSignatureNotFoundError(PaoloSoftValidationError):
    """La firma email operatore richiesta non esiste nella tabella email_signatures del database (Codice errore: `PS-EMAIL-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-EMAIL-002"
    description: str = (
        "La firma email operatore richiesta non esiste nella tabella email_signatures del database."
    )


class UnknownMessagingProviderError(PaoloSoftValidationError):
    """Provider di messaggistica istantanea sconosciuto o non registrato (provider validi: 'whatsapp', 'telegram') (Codice errore: `PS-WA-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-WA-001"
    description: str = (
        "Provider di messaggistica istantanea sconosciuto o non registrato (provider validi: 'whatsapp', 'telegram')."
    )


class WhatsAppAttachmentValidationError(PaoloSoftValidationError):
    """Il file allegato per WhatsApp Desktop non ha superato la validazione (file assente, vuoto, oltre la dimensione massima consentita o privo di intestazione %PDF- valida) (Codice errore: `PS-WA-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-WA-002"
    description: str = (
        "Il file allegato per WhatsApp Desktop non ha superato la validazione (file assente, vuoto, "
        "oltre la dimensione massima consentita o privo di intestazione %PDF- valida)."
    )


# ============================================================================
# 8. Microservices, Path Security & Scheduled Jobs
# ============================================================================


class UnknownMicroserviceError(PaoloSoftLookupError):
    """Chiave identificativa del microservizio sconosciuta in MicroserviceClientFactory (Codice errore: `PS-MS-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-MS-001"
    description: str = (
        "Chiave identificativa del microservizio sconosciuta in MicroserviceClientFactory."
    )


class ServiceClientError(PaoloSoftRuntimeError):
    """Errore di comunicazione HTTP o risposta di errore restituita da un microservizio interno di PaoloSoft (Codice errore: `PS-MS-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
        service: Parametro relativo a servizio (`service`).
        status_code: Stringa o testo per stato codice (`status_code`).
        error_code: Stringa o testo per errore codice (`error_code`).
    """

    code: str = "PS-MS-002"
    description: str = (
        "Errore di comunicazione HTTP o risposta di errore restituita da un microservizio interno di PaoloSoft."
    )

    def __init__(
        self,
        message: str = "",
        *,
        service: str = "",
        status_code: Optional[int] = None,
        error_code: str = "",
        details: Optional[dict[str, Any]] = None,
        code: Optional[str] = None,
        description: Optional[str] = None,
    ) -> None:
        """Inizializza una nuova istanza di `ServiceClientError` configurando lo stato interno e le dipendenze.

        Args:
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
            service (str): Parametro relativo a servizio (`service`).
            status_code (Optional[int]): Stringa o testo per stato codice (`status_code`).
            error_code (str): Stringa o testo per errore codice (`error_code`).
            details (Optional[dict[str, Any]]): Dizionario opzionale con metadati diagnostici aggiuntivi.
            code (Optional[str]): Codice identificativo univoco dell'errore o dell'entità.
            description (Optional[str]): Descrizione testuale completa.
        """
        self.service = service
        self.status_code = status_code
        self.error_code = error_code
        merged_details = dict(details) if isinstance(details, dict) else {}
        if service and "service" not in merged_details:
            merged_details["service"] = service
        if status_code is not None and "status_code" not in merged_details:
            merged_details["status_code"] = status_code
        if error_code and "error_code" not in merged_details:
            merged_details["error_code"] = error_code
        super().__init__(
            message,
            code=code,
            description=description,
            details=merged_details,
        )


class ServiceUnavailableError(ServiceClientError, PaoloSoftConnectionError):
    """Il microservizio PaoloSoft target non è raggiungibile via HTTP (connessione rifiutata, timeout o HTTP 503) (Codice errore: `PS-MS-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-MS-003"
    description: str = (
        "Il microservizio PaoloSoft target non è raggiungibile via HTTP (connessione rifiutata, timeout o HTTP 503)."
    )


class ServiceApiError(ServiceClientError):
    """Il microservizio PaoloSoft ha restituito una risposta di errore applicativo HTTP (4xx/5xx) o un payload non JSON (Codice errore: `PS-MS-004`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-MS-004"
    description: str = (
        "Il microservizio PaoloSoft ha restituito una risposta di errore applicativo HTTP (4xx/5xx) o un payload non JSON."
    )


class PathSecurityViolationError(PaoloSoftValidationError):
    """Violazione delle regole di sandboxing dei percorsi file: percorso UNC di rete o directory fuori dai perimetri consentiti (Codice errore: `PS-SEC-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-SEC-001"
    description: str = (
        "Violazione delle regole di sandboxing dei percorsi file: percorso UNC di rete o directory fuori dai perimetri consentiti."
    )


class BackupJobExecutionError(PaoloSoftRuntimeError):
    """Esecuzione del job schedulato di backup del database fallita o target database remoto non supportato (Codice errore: `PS-JOB-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-JOB-001"
    description: str = (
        "Esecuzione del job schedulato di backup del database fallita o target database remoto non supportato."
    )


class BreakfastJobExecutionError(PaoloSoftRuntimeError):
    """Esecuzione del job schedulato Report Colazioni (giornaliero o riepilogo settimanale Excel) fallita durante la generazione PDF/PNG o il recapito su Email/WhatsApp (Codice errore: `PS-JOB-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-JOB-002"
    description: str = (
        "Esecuzione del job schedulato Report Colazioni (giornaliero o riepilogo settimanale Excel) fallita "
        "durante la generazione PDF/PNG o il recapito su Email/WhatsApp."
    )


class HousekeepingJobExecutionError(PaoloSoftRuntimeError):
    """Esecuzione del job schedulato Situazione Governante fallita durante l'estrazione dallo snapshot PMS, la generazione del PDF o il recapito (Codice errore: `PS-JOB-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-JOB-003"
    description: str = (
        "Esecuzione del job schedulato Situazione Governante fallita durante l'estrazione dallo snapshot PMS, "
        "la generazione del PDF o il recapito."
    )


# ============================================================================
# Check-in da Smartphone & Pipeline OCR Locale (PS-CHK-*)
# ============================================================================


class CheckinSessionNotFoundError(PaoloSoftLookupError):
    """La sessione di check-in o lo slot ospite richiesto non esiste nel database locale (Codice errore: `PS-CHK-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CHK-001"
    description: str = (
        "La sessione di check-in da smartphone o lo slot ospite richiesto non è presente nel database locale."
    )


class CheckinOcrRuntimeUnavailableError(PaoloSoftConnectionError):
    """Il runtime AI/VLM locale (Ollama sulla workstation server) non è raggiungibile o non dispone del modello richiesto (Codice errore: `PS-CHK-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CHK-002"
    description: str = (
        "Il servizio OCR/VLM locale (Ollama) non è raggiungibile, ha superato il timeout o non ha il modello configurato disponibile."
    )


class CheckinOcrExtractionError(PaoloSoftRuntimeError):
    """Errore durante l'estrazione o l'interpretazione dei dati anagrafici dalle immagini del documento (Codice errore: `PS-CHK-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CHK-003"
    description: str = (
        "Elaborazione OCR/VLM fallita o payload JSON restituito dal modello non conforme durante la lettura del documento."
    )


class CheckinMediaStorageError(PaoloSoftRuntimeError):
    """Errore nel salvataggio, lettura o eliminazione dei file immagine di check-in su disco (Codice errore: `PS-CHK-004`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CHK-004"
    description: str = (
        "Operazione di lettura, scrittura o pulizia dei file media di check-in nella directory protetta fallita."
    )


class CheckinValidationError(PaoloSoftValidationError):
    """I dati anagrafici, le immagini caricate o la configurazione dello slot ospite non rispettano i vincoli di check-in e TeamSystem (Codice errore: `PS-CHK-005`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CHK-005"
    description: str = (
        "Validazione fallita per immagine documento, dati anagrafici ospite o coerenza dei ruoli Alloggiati Web / TeamSystem."
    )


class CheckinPmsSyncError(PaoloSoftRuntimeError):
    """Sincronizzazione degli ospiti nel tab Alloggi o degli allegati garanzia nel tab Allegati su TeamSystem fallita (Codice errore: `PS-CHK-006`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CHK-006"
    description: str = (
        "Scrittura delle anagrafiche ospiti o caricamento degli allegati garanzia verso TeamSystem Hospitality PMS non riuscito."
    )


class CheckinPairingError(PaoloSoftPermissionError):
    """Codice di pairing QR scaduto, già utilizzato o autenticazione smartphone sulla VLAN operativa non valida (Codice errore: `PS-CHK-007`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore o dell'entità.
        description (str): Descrizione testuale completa.
    """

    code: str = "PS-CHK-007"
    description: str = (
        "Codice di pairing QR non valido o scaduto oppure sessione di autenticazione smartphone non autorizzata sulla VLAN."
    )


class CheckinAuthFormRenderError(PaoloSoftRuntimeError):
    """Errore durante la precompilazione o il rendering grafico del Modulo Autorizzazione firmato (Codice errore: `PS-CHK-008`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`'PS-CHK-008'`).
        description (str): Descrizione diagnostica in italiano.
    """

    code: str = "PS-CHK-008"
    description: str = (
        "Impossibile generare o renderizzare in immagine JPEG il Modulo Autorizzazione "
        "firmato dall'ospite (errore template HTML, decodifica tracce firma o motore Chromium/Pillow)."
    )


class CheckinSessionLockedError(PaoloSoftRuntimeError):
    """La sessione check-in della camera è attualmente in uso o in firma su un altro iPad/dispositivo (Codice errore: `PS-CHK-009`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`'PS-CHK-009'`).
        description (str): Descrizione diagnostica in italiano.
    """

    code: str = "PS-CHK-009"
    description: str = (
        "La camera selezionata è attualmente aperta o in fase di firma ospite su un altro "
        "dispositivo associato. Attendere il rilascio oppure confermare la presa in carico."
    )


class CheckinParkingConfirmationRequiredError(PaoloSoftRuntimeError):
    """L'invio check-in richiede conferma o completamento dell'opzione veicolo prima dell'addebito su TeamSystem (Codice errore: `PS-CHK-011`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`'PS-CHK-011'`).
        description (str): Descrizione diagnostica in italiano.
    """

    code: str = "PS-CHK-011"
    description: str = (
        "L'opzione veicolo/parcheggio della sessione check-in è vuota o non associata a un articolo POS attivo: "
        "è richiesta una conferma dell'operatore prima di procedere."
    )


class NightAuditError(PaoloSoftRuntimeError):
    """Errore operativo del modulo Controllo Addebiti Bar & Ristorante / Night Audit (Codice errore: `PS-AUD-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`PS-AUD-001`).
        description (str): Descrizione italiana dell'errore.
    """

    code: str = "PS-AUD-001"
    description: str = (
        "Errore operativo durante la sincronizzazione o l'elaborazione del controllo addebiti notturno."
    )


class NightAuditValidationError(PaoloSoftValidationError):
    """Errore di validazione sui dati o filtri del controllo addebiti notturno (Codice errore: `PS-AUD-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`PS-AUD-002`).
        description (str): Descrizione italiana dell'errore.
    """

    code: str = "PS-AUD-002"
    description: str = (
        "Parametri, importi, date o configurazione del controllo addebiti notturno non validi."
    )


class NightAuditNotFoundError(PaoloSoftLookupError):
    """Sessione, riga addebito o biglietto anomalo del controllo notturno non trovato (Codice errore: `PS-AUD-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`PS-AUD-003`).
        description (str): Descrizione italiana dell'errore.
    """

    code: str = "PS-AUD-003"
    description: str = (
        "La sessione, la riga addebito o il biglietto anomalo richiesto nel controllo notturno non esiste."
    )


class CreditsAuditError(PaoloSoftRuntimeError):
    """Errore operativo del modulo Controllo Accrediti & Incassi (Codice errore: `PS-CRD-001`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`PS-CRD-001`).
        description (str): Descrizione italiana dell'errore.
    """

    code: str = "PS-CRD-001"
    description: str = (
        "Errore operativo durante la sincronizzazione PMS, la verifica Teya o l'elaborazione degli accrediti."
    )


class CreditsAuditValidationError(PaoloSoftValidationError):
    """Errore di validazione sui dati o filtri del Controllo Accrediti & Incassi (Codice errore: `PS-CRD-002`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`PS-CRD-002`).
        description (str): Descrizione italiana dell'errore.
    """

    code: str = "PS-CRD-002"
    description: str = (
        "Parametri, importi, date o configurazione del modulo Controllo Accrediti & Incassi non validi."
    )


class CreditsAuditNotFoundError(PaoloSoftLookupError):
    """Sessione, riga accredito o voce anomala del Controllo Accrediti & Incassi non trovata (Codice errore: `PS-CRD-003`).

    Attributes:
        code (str): Codice identificativo univoco dell'errore (`PS-CRD-003`).
        description (str): Descrizione italiana dell'errore.
    """

    code: str = "PS-CRD-003"
    description: str = (
        "La sessione, la riga accredito o la voce anomala richiesta nel Controllo Accrediti & Incassi non esiste."
    )


# Registry of all concrete and base PaoloSoft exception classes for introspection & documentation verification
ALL_PAOLOSOFT_EXCEPTIONS: tuple[type[PaoloSoftError], ...] = (
    PaoloSoftError,
    PaoloSoftValidationError,
    PaoloSoftRuntimeError,
    PaoloSoftPermissionError,
    PaoloSoftFileNotFoundError,
    PaoloSoftLookupError,
    PaoloSoftNotImplementedError,
    PaoloSoftConnectionError,
    PaoloSoftTimeoutError,
    ConfigurationFormatError,
    FirebirdDependencyMissingError,
    FirebirdCredentialsMissingError,
    DatabaseMigrationConfigError,
    UnsafeSystemSettingsColumnError,
    DatabaseSourceNotFoundError,
    DatabaseIntegrityCheckError,
    DatabaseTargetUnreachableError,
    InvalidLanguageCodeError,
    PrintPortNotRegisteredError,
    ServicePortNotRegisteredError,
    UiPortNotRegisteredError,
    SettingsPortNotRegisteredError,
    CliInvalidDateArgumentError,
    CliUnknownTaskError,
    SchedulerNetworkConfigError,
    ServerTopologyDiscoveryError,
    DocumentInvariantError,
    LineItemValidationError,
    UnsupportedPricingStrategyError,
    ScrapingOccupancyValidationError,
    OptionExpirationValidationError,
    OptionNotificationDispatchError,
    QuoteConversionCancelledError,
    CrudValidationError,
    ExcelFileLockError,
    PmsBreakfastExtractionUnsupportedError,
    PmsHousekeepingUnsupportedError,
    PmsReservationValidationError,
    PmsProviderNotConfiguredError,
    UnsupportedPmsProviderError,
    TeamSystemAuthExpiredError,
    TeamSystemSecurityChallengeError,
    TeamSystemSsoLoginError,
    TeamSystemDrawerExecutionError,
    PaymentLinkValidationError,
    UnsupportedPaymentGatewayError,
    TeyaCredentialsError,
    TeyaCaptchaChallengeError,
    TeyaLoginTimeoutError,
    TeyaDomLinkCreationError,
    EmailServerNotConfiguredError,
    EmailSignatureNotFoundError,
    UnknownMessagingProviderError,
    WhatsAppAttachmentValidationError,
    UnknownMicroserviceError,
    ServiceClientError,
    ServiceUnavailableError,
    ServiceApiError,
    PathSecurityViolationError,
    BackupJobExecutionError,
    BreakfastJobExecutionError,
    HousekeepingJobExecutionError,
    CheckinSessionNotFoundError,
    CheckinOcrRuntimeUnavailableError,
    CheckinOcrExtractionError,
    CheckinMediaStorageError,
    CheckinValidationError,
    CheckinPmsSyncError,
    CheckinPairingError,
    CheckinAuthFormRenderError,
    CheckinSessionLockedError,
    CheckinParkingConfirmationRequiredError,
    NightAuditError,
    NightAuditValidationError,
    NightAuditNotFoundError,
    CreditsAuditError,
    CreditsAuditValidationError,
    CreditsAuditNotFoundError,
)

EXCEPTION_BY_CODE: dict[str, type[PaoloSoftError]] = {
    exc_cls.code: exc_cls for exc_cls in ALL_PAOLOSOFT_EXCEPTIONS
}
