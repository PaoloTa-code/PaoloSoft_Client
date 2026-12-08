# Catalogo e Architettura delle Eccezioni (`core/exceptions.py`)

Questo documento descrive la gerarchia strutturata delle eccezioni di **PaoloSoft**, progettata secondo i principi del Clean Code e della programmazione orientata agli oggetti Python (PCAP).

Tutte le eccezioni applicative sono centralizzate nel modulo Layer 0 [`core/exceptions.py`](../core/exceptions.py) (privo di dipendenze verso database, servizi, feature o interfaccia grafica) per garantire:
1. **Assenza totale di `Exception` generiche**: nessuna classe concreta deriva direttamente da `Exception` e nessun modulo di produzione solleva `Exception`, `RuntimeError`, `ValueError`, `PermissionError`, `FileNotFoundError`, `KeyError` o `NotImplementedError` generici.
2. **Ereditarietà dalla classe built-in Python più appropriata**: ogni eccezione eredita sia da `PaoloSoftError` sia dall'eccezione standard Python semanticamente corretta (`ValueError`, `RuntimeError`, `PermissionError`, `FileNotFoundError`, `KeyError`, `NotImplementedError`, `ConnectionError`, `TimeoutError`).
3. **Codice univoco (`PS-<DOMINIO>-<NNN>`) e descrizione diagnostica completa**: ogni eccezione espone un attributo `code`, una `description` dettagliata della causa/risoluzione, il messaggio contestuale `message` e il dizionario opzionale `details`, oltre ai metodi `format_debug()` e `to_dict()`.
4. **Coordinate sorgente automatiche (`[file:riga:carattere]`)**: tramite [`core/error_location.py`](../core/error_location.py), ogni `PaoloSoftError`, ogni risposta HTTP di errore (`ErrorResponse` / `ActionResult`), ogni errore di job/CLI/worker asincrono e ogni finestra `QMessageBox.critical` / `QMessageBox.warning` o notifica tray di errore include automaticamente il file relativo, la riga e il carattere (1-based) in cui si è verificato il problema, preservando l'origine lato Server anche quando l'errore arriva sul Thin Client.

---

## 1. Diagramma della Gerarchia Principale

```mermaid
classDiagram
    class Exception
    class ValueError
    class RuntimeError
    class PermissionError
    class FileNotFoundError
    class KeyError
    class NotImplementedError
    class ConnectionError
    class TimeoutError

    class PaoloSoftError {
        +str code
        +str description
        +str message
        +dict details
        +format_debug() str
        +to_dict() dict
    }

    Exception <|-- PaoloSoftError
    PaoloSoftError <|-- PaoloSoftValidationError
    ValueError <|-- PaoloSoftValidationError

    PaoloSoftError <|-- PaoloSoftRuntimeError
    RuntimeError <|-- PaoloSoftRuntimeError

    PaoloSoftError <|-- PaoloSoftPermissionError
    PermissionError <|-- PaoloSoftPermissionError

    PaoloSoftError <|-- PaoloSoftFileNotFoundError
    FileNotFoundError <|-- PaoloSoftFileNotFoundError

    PaoloSoftError <|-- PaoloSoftLookupError
    KeyError <|-- PaoloSoftLookupError

    PaoloSoftError <|-- PaoloSoftNotImplementedError
    NotImplementedError <|-- PaoloSoftNotImplementedError

    PaoloSoftRuntimeError <|-- PaoloSoftConnectionError
    ConnectionError <|-- PaoloSoftConnectionError

    PaoloSoftRuntimeError <|-- PaoloSoftTimeoutError
    TimeoutError <|-- PaoloSoftTimeoutError
```

---

## 2. Classi Base di Categoria

| Codice | Classe Eccezione | Base Python | Descrizione Completa |
| :--- | :--- | :--- | :--- |
| `PS-GEN-000` | `PaoloSoftError` | `Exception` | Errore applicativo strutturato di PaoloSoft con codice identificativo e contesto diagnostico. |
| `PS-VAL-000` | `PaoloSoftValidationError` | `ValueError` | Violazione di validazione dei dati di input, parametri di configurazione o invarianti di dominio. |
| `PS-RUN-000` | `PaoloSoftRuntimeError` | `RuntimeError` | Errore operativo a tempo di esecuzione in un flusso applicativo, job schedulato o integrazione esterna. |
| `PS-PERM-000` | `PaoloSoftPermissionError` | `PermissionError` | Operazione bloccata da un lock concorrente su file/risorsa o da un vincolo di permessi/sicurezza. |
| `PS-FILE-000` | `PaoloSoftFileNotFoundError` | `FileNotFoundError` | File o risorsa locale obbligatoria (database, template o allegato) non trovata sul filesystem. |
| `PS-LKP-000` | `PaoloSoftLookupError` | `KeyError` | Chiave o identificativo richiesto non registrato all'interno del registro o catalogo applicativo. |
| `PS-NIMPL-000` | `PaoloSoftNotImplementedError` | `NotImplementedError` | Funzionalità, strategia di calcolo o capacità del provider esterno non supportata o non implementata. |
| `PS-CONN-000` | `PaoloSoftConnectionError` | `ConnectionError`, `RuntimeError` | Impossibile stabilire o mantenere la connessione di rete verso il microservizio, database o gateway esterno. |
| `PS-TIME-000` | `PaoloSoftTimeoutError` | `TimeoutError`, `RuntimeError` | Superato il tempo massimo di attesa (timeout) durante un'operazione di rete o automazione browser. |

---

## 3. Catalogo Completo delle Eccezioni di Dominio e Servizio

### 3.1 Core, Configurazione, Database Firebird 5.0, Localizzazione & Porte (`PS-CFG-*`, `PS-DB-*`, `PS-LOC-*`, `PS-PORT-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-CFG-001` | `ConfigurationFormatError` | `PaoloSoftValidationError` (`ValueError`) | `core/config.py` | Il file di configurazione locale `config.json` è corrotto o non contiene un oggetto JSON valido alla radice. |
| `PS-DB-001` | `FirebirdDependencyMissingError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `core/db/firebird_runtime.py` | I pacchetti Python obbligatori per Firebird 5.0 (`firebird-driver`, `sqlalchemy-firebird`) non sono installati nell'ambiente virtuale corrente. |
| `PS-DB-002` | `FirebirdCredentialsMissingError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `core/db/firebird_runtime.py` | La password per la connessione TCP a Firebird 5.0 non è configurata. Impostare la variabile d'ambiente `FIREBIRD_PASSWORD` oppure la chiave `firebird_password` in `config.json`. |
| `PS-DB-003` | `DatabaseMigrationConfigError` | `PaoloSoftValidationError` (`ValueError`) | `core/db/migrations/legacy_migrator.py` | L'orchestratore di migrazione schema è stato invocato senza un'istanza valida di SQLAlchemy Engine. |
| `PS-DB-004` | `UnsafeSystemSettingsColumnError` | `PaoloSoftValidationError` (`ValueError`) | `core/db/settings_bridge.py` | Tentativo di lettura o scrittura su una colonna di `system_settings` non presente nella whitelist dello schema ORM. |
| `PS-DB-005` | `DatabaseSourceNotFoundError` | `PaoloSoftFileNotFoundError` (`FileNotFoundError`) | `scripts/migrate_sqlite_to_firebird.py` | Il file database SQLite sorgente specificato per la migrazione storica verso Firebird 5.0 non esiste sul disco. |
| `PS-DB-006` | `DatabaseIntegrityCheckError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `scripts/migrate_sqlite_to_firebird.py` | Controllo di integrità del database o verifica di coerenza del numero di record tra SQLite e Firebird fallito. |
| `PS-DB-007` | `DatabaseTargetUnreachableError` | `PaoloSoftConnectionError` (`ConnectionError`, `RuntimeError`) | `core/db/lifecycle.py` | Il database esplicitamente configurato in `config.json` non è raggiungibile o ha fallito il controllo di integrità; il fallback silenzioso verso un nuovo database vuoto è bloccato per proteggere i dati di produzione. |
| `PS-LOC-001` | `InvalidLanguageCodeError` | `PaoloSoftValidationError` (`ValueError`) | `core/localization.py` | Il codice lingua fornito al sistema di localizzazione è vuoto o non rispetta il formato previsto. |
| `PS-PORT-001` | `PrintPortNotRegisteredError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `core/print_ports.py` | Nessun adattatore di rendering PDF o stampa fisica risulta registrato in `PrintPortRegistry`. |
| `PS-PORT-002` | `ServicePortNotRegisteredError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `core/service_ports.py` | La porta client del microservizio richiesto non è stata registrata durante il bootstrap dell'applicazione. |
| `PS-PORT-003` | `UiPortNotRegisteredError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `core/ui_ports.py` | L'adattatore UI richiesto non risulta registrato in `core.ui_ports`: verificare l'inizializzazione della shell Qt. |
| `PS-PORT-004` | `SettingsPortNotRegisteredError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `ui/settings/meeting_dialog.py`, `ui/settings/pms_mixin.py` | Modello ORM o porta applicativa mancante in `SettingsPageRegistry` durante l'apertura delle impostazioni UI. |

---

### 3.2 CLI, Scheduler & Topologia LAN (`PS-CLI-*`, `PS-SCHED-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-CLI-001` | `CliInvalidDateArgumentError` | `PaoloSoftValidationError` (`ValueError`) | `cli/commands/helpers.py` | Argomento data della riga di comando non valido: è richiesto il formato standard ISO `YYYY-MM-DD`. |
| `PS-CLI-002` | `CliUnknownTaskError` | `PaoloSoftValidationError` (`ValueError`) | `cli/commands/scheduler.py`, `services/scheduler/models.py` | Identificativo del job o task schedulato sconosciuto: verificare i preset supportati dallo scheduler. |
| `PS-SCHED-001` | `SchedulerNetworkConfigError` | `PaoloSoftValidationError` (`ValueError`) | `services/scheduler/nssm_scripts.py`, `services/scheduler/topology_setup.py` | Parametri di rete o topologia LAN non validi (`bind_host`, `lan_subnet`, IP server o percorso Firebird mancante). |
| `PS-SCHED-002` | `ServerTopologyDiscoveryError` | `PaoloSoftConnectionError` (`ConnectionError`, `RuntimeError`) | `services/scheduler/topology_setup.py` | Impossibile completare la configurazione della topologia Server/Client LAN per mancata raggiungibilità del server PaoloSoft o blocco sul file database Firebird (`.fdb`). |

---

### 3.3 Dominio Preventivi & Conferme, Persistenza e UI (`PS-QT-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-QT-001` | `DocumentInvariantError` | `PaoloSoftValidationError` (`ValueError`) | `features/quotes/domain/document.py`, `features/quotes/domain/value_objects.py` | Violazione di un invariante del dominio Preventivi/Conferme (importi o progressivi negativi, date check-in/out invertite, sconto > 100%, anagrafica ospite o `hash_id` mancante). |
| `PS-QT-002` | `LineItemValidationError` | `PaoloSoftValidationError` (`ValueError`) | `features/quotes/domain/line_items.py` | Riga documento (camera, supplemento, sezione o sala meeting) con quantità inferiore a 1, prezzo/aliquota/capienza negativa o logica di calcolo non valida. |
| `PS-QT-003` | `UnsupportedPricingStrategyError` | `PaoloSoftNotImplementedError` (`NotImplementedError`) | `features/quotes/domain/pricing.py` | Strategia di tariffazione camera o logica di calcolo supplemento non registrata nel motore di pricing. |
| `PS-QT-004` | `ScrapingOccupancyValidationError` | `PaoloSoftValidationError` (`ValueError`) | `features/quotes/domain/scraping.py` | La richiesta di verifica disponibilità web deve contenere almeno una configurazione di occupazione camera. |
| `PS-QT-005` | `OptionExpirationValidationError` | `PaoloSoftValidationError` (`ValueError`) | `features/quotes/option_expiration_repository.py`, `features/quotes/option_expiration_store.py` | Parametri obbligatori mancanti per la registrazione o l'acquisizione (`claim`) delle scadenze opzioni PMS. |
| `PS-QT-006` | `OptionNotificationDispatchError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `features/quotes/option_expirations.py`, `microservices/core_api/jobs/options_job.py` | Invio della notifica di rilascio opzione scaduta fallito sul canale di messaggistica o email configurato. |
| `PS-QT-007` | `QuoteConversionCancelledError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `features/quotes/ui/generator/persistence_controller.py` | Conversione del Preventivo in Conferma interrotta su richiesta esplicita dell'operatore. |
| `PS-QT-008` | `CrudValidationError` | `PaoloSoftValidationError` (`ValueError`) | `ui/settings/crud_dialog.py` | Valore non valido inserito nella finestra di modifica catalogo CRUD (es. valore numerico negativo). |

---

### 3.4 Report Colazioni & Situazione Governante (`PS-BF-*`, `PS-HK-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-BF-001` | `ExcelFileLockError` | `PaoloSoftPermissionError` (`PermissionError`) | `features/breakfast/weekly_excel/locks.py` | Il file Excel settimanale delle colazioni risulta bloccato da un'altra postazione/istanza di Excel oppure il file di lock sidecar non può essere acquisito o rimosso. |
| `PS-BF-002` | `PmsBreakfastExtractionUnsupportedError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `features/breakfast/cruscotto_mapper.py` | Il client PMS configurato non supporta l'estrazione dei dati di occupazione dal Cruscotto per il report colazioni. |
| `PS-HK-001` | `PmsHousekeepingUnsupportedError` | `PaoloSoftNotImplementedError` (`NotImplementedError`) | `services/contracts/pms.py` | Il provider PMS selezionato non implementa l'estrazione dello snapshot per il report Situazione Governante. |

---

### 3.5 Integrazione TeamSystem Hospitality PMS (`PS-PMS-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-PMS-001` | `PmsReservationValidationError` | `PaoloSoftValidationError` (`ValueError`) | `services/contracts/pms.py`, `features/quotes/pms_service.py` | Dati della richiesta di inserimento prenotazione PMS incompleti o non validi (nome/cognome ospite, camere allocate o date di arrivo/partenza incoerenti). |
| `PS-PMS-002` | `PmsProviderNotConfiguredError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/contracts/pms.py` | Factory del client PMS o risolutore delle credenziali non registrato nei contratti del servizio PMS. |
| `PS-PMS-003` | `UnsupportedPmsProviderError` | `PaoloSoftValidationError` (`ValueError`) | `services/teamsystem/factory.py` | Identificativo del provider PMS non supportato dalla factory (atteso: `'teamsystem'`). |
| `PS-PMS-004` | `TeamSystemAuthExpiredError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/teamsystem/graphql.py` | Token di autenticazione TeamSystem Hospitality (`hic-token`) mancante, scaduto o rifiutato dall'API GraphQL (HTTP 401/403). |
| `PS-PMS-005` | `TeamSystemSecurityChallengeError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/teamsystem/session.py`, `services/teamsystem/client.py` | TeamSystem ID richiede una verifica di sicurezza interattiva (CAPTCHA, Cloudflare Turnstile o codice 2FA/OTP) non completabile in modalità headless non presidiata. |
| `PS-PMS-006` | `TeamSystemSsoLoginError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/teamsystem/session.py` | Autenticazione SSO su TeamSystem ID fallita per credenziali rifiutate, chiusura imprevista della finestra/popup del browser o timeout nel caricamento della Dashboard PMS. |
| `PS-PMS-007` | `TeamSystemDrawerExecutionError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/teamsystem/drawer.py`, `services/teamsystem/deposit.py` | Errore nell'automazione Layer 2 DOM del pannello prenotazione/caparra di TeamSystem PMS (camera/tariffa/metodo di pagamento non trovato, errore carrello o rifiuto del salvataggio). |

---

### 3.6 Gateway di Pagamento Teya Business (`PS-TEYA-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-TEYA-001` | `PaymentLinkValidationError` | `PaoloSoftValidationError` (`ValueError`) | `services/teya/models.py` | Parametri di creazione del link di pagamento Teya non validi: l'importo deve essere positivo e la causale non vuota. |
| `PS-TEYA-002` | `UnsupportedPaymentGatewayError` | `PaoloSoftValidationError` (`ValueError`) | `services/teya/factory.py` | Provider del gateway di pagamento sconosciuto o non registrato in `PaymentGatewayFactory`. |
| `PS-TEYA-003` | `TeyaCredentialsError` | `PaoloSoftValidationError` (`ValueError`) | `services/teya/auth.py` | Credenziali di accesso a Teya Business mancanti o rifiutate dal portale di autenticazione `id.teya.com`. |
| `PS-TEYA-004` | `TeyaCaptchaChallengeError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/teya/auth.py`, `services/teya/dom_link_creator.py`, `services/teya/dom_status_checker.py`, `services/teya/gateway.py` | Rilevata sfida anti-bot (CAPTCHA) o richiesta di login interattivo sul portale Teya Business durante l'esecuzione in modalità browser headless. |
| `PS-TEYA-005` | `TeyaLoginTimeoutError` | `PaoloSoftTimeoutError` (`TimeoutError`, `RuntimeError`) | `services/teya/auth.py` | Timeout durante l'autenticazione sul portale Teya Business: la dashboard non è risultata attiva entro il limite massimo. |
| `PS-TEYA-006` | `TeyaDomLinkCreationError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/teya/dom_link_creator.py` | Creazione del link di pagamento Teya tramite fallback Layer 2 DOM fallita (errore selettore scadenza calendario, errore restituito dal portale o mancata estrazione dell'URL). |

---

### 3.7 Email SMTP/IMAP & Messaggistica Istantanea WhatsApp/Telegram (`PS-EMAIL-*`, `PS-WA-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-EMAIL-001` | `EmailServerNotConfiguredError` | `PaoloSoftValidationError` (`ValueError`) | `services/email/imap_client.py`, `services/email/smtp_sender.py` | Hostname del server di posta SMTP o IMAP non configurato nelle impostazioni di sistema. |
| `PS-EMAIL-002` | `EmailSignatureNotFoundError` | `PaoloSoftValidationError` (`ValueError`) | `services/email/storage.py` | La firma email operatore richiesta non esiste nella tabella `email_signatures` del database. |
| `PS-WA-001` | `UnknownMessagingProviderError` | `PaoloSoftValidationError` (`ValueError`) | `features/quotes/ui/dashboard_tab.py`, `features/quotes/ui/generator/export_controller.py` | Provider di messaggistica istantanea sconosciuto o non registrato (provider validi: `'whatsapp'`, `'telegram'`). |
| `PS-WA-002` | `WhatsAppAttachmentValidationError` | `PaoloSoftValidationError` (`ValueError`) | `services/whatsapp/attachment_staging.py` | Il file allegato per WhatsApp Desktop non ha superato la validazione (file assente, vuoto, oltre la dimensione massima consentita o privo di intestazione `%PDF-` valida). |

---

### 3.8 Microservizi HTTP, Sicurezza Percorsi & Job Schedulati (`PS-MS-*`, `PS-SEC-*`, `PS-JOB-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-MS-001` | `UnknownMicroserviceError` | `PaoloSoftLookupError` (`KeyError`) | `microservices/clients/factory.py` | Chiave identificativa del microservizio sconosciuta in `MicroserviceClientFactory`. |
| `PS-MS-002` | `ServiceClientError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `microservices/common/http_client.py` | Errore di comunicazione HTTP o risposta di errore restituita da un microservizio interno di PaoloSoft. |
| `PS-MS-003` | `ServiceUnavailableError` | `ServiceClientError`, `PaoloSoftConnectionError` (`ConnectionError`, `RuntimeError`) | `microservices/common/http_client.py` | Il microservizio PaoloSoft target non è raggiungibile via HTTP (connessione rifiutata, timeout o HTTP 503). |
| `PS-MS-004` | `ServiceApiError` | `ServiceClientError` (`RuntimeError`) | `microservices/common/http_client.py` | Il microservizio PaoloSoft ha restituito una risposta di errore applicativo HTTP (4xx/5xx) o un payload non JSON. |
| `PS-SEC-001` | `PathSecurityViolationError` | `PaoloSoftValidationError` (`ValueError`) | `microservices/common/path_security.py`, `microservices/core_api/jobs/breakfast_jobs.py` | Violazione delle regole di sandboxing dei percorsi file: percorso UNC di rete o directory fuori dai perimetri consentiti. |
| `PS-JOB-001` | `BackupJobExecutionError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `microservices/core_api/jobs/backup_job.py` | Esecuzione del job schedulato di backup del database fallita o target database remoto non supportato. |
| `PS-JOB-002` | `BreakfastJobExecutionError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `microservices/core_api/jobs/breakfast_jobs.py` | Esecuzione del job schedulato Report Colazioni (giornaliero o riepilogo settimanale Excel) fallita durante la generazione PDF/PNG o il recapito su Email/WhatsApp. |
| `PS-JOB-003` | `HousekeepingJobExecutionError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `microservices/core_api/jobs/housekeeping_jobs.py` | Esecuzione del job schedulato Situazione Governante fallita durante l'estrazione dallo snapshot PMS, la generazione del PDF o il recapito. |

---

### 3.9 Check-in da Smartphone & Pipeline OCR Locale (`PS-CHK-*`)

| Codice | Classe Eccezione | Categoria Base | Moduli | Descrizione Completa |
| :--- | :--- | :--- | :--- | :--- |
| `PS-CHK-001` | `CheckinSessionNotFoundError` | `PaoloSoftLookupError` (`KeyError`) | `features/checkin/`, `microservices/checkin_service/` | La sessione di check-in da smartphone o lo slot ospite richiesto non è presente nel database locale. |
| `PS-CHK-002` | `CheckinOcrRuntimeUnavailableError` | `PaoloSoftConnectionError` (`ConnectionError`, `RuntimeError`) | `services/checkin_ocr/ollama_provider.py` | Il servizio OCR/VLM locale (Ollama) non è raggiungibile, ha superato il timeout o non ha il modello configurato disponibile. |
| `PS-CHK-003` | `CheckinOcrExtractionError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/checkin_ocr/ollama_provider.py`, `services/checkin_ocr/pipeline.py` | Elaborazione OCR/VLM fallita o payload JSON restituito dal modello non conforme durante la lettura del documento. |
| `PS-CHK-004` | `CheckinMediaStorageError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/checkin_ocr/image_prep.py`, `features/checkin/persistence/` | Operazione di lettura, scrittura o pulizia dei file media di check-in nella directory protetta fallita. |
| `PS-CHK-005` | `CheckinValidationError` | `PaoloSoftValidationError` (`ValueError`) | `services/checkin_ocr/`, `features/checkin/`, `microservices/checkin_service/` | Validazione fallita per immagine documento, dati anagrafici ospite o coerenza dei ruoli Alloggiati Web / TeamSystem. |
| `PS-CHK-006` | `CheckinPmsSyncError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `services/teamsystem/guests.py`, `services/teamsystem/attachments.py` | Scrittura delle anagrafiche ospiti o caricamento degli allegati garanzia verso TeamSystem Hospitality PMS non riuscito. |
| `PS-CHK-007` | `CheckinPairingError` | `PaoloSoftPermissionError` (`PermissionError`) | `microservices/checkin_service/` | Codice di pairing QR non valido o scaduto oppure sessione di autenticazione smartphone non autorizzata sulla VLAN. |
| `PS-CHK-008` | `CheckinAuthFormRenderError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `microservices/checkin_service/`, `services/document_rendering/` | Impossibile generare o renderizzare in immagine JPEG il Modulo Autorizzazione firmato dall'ospite (errore template HTML, decodifica tracce firma o motore Chromium/Pillow). |
| `PS-CHK-009` | `CheckinSessionLockedError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `microservices/checkin_service/` | La camera selezionata è attualmente aperta o in fase di firma ospite su un altro dispositivo associato. Attendere il rilascio oppure confermare la presa in carico. |
| `PS-CHK-011` | `CheckinParkingConfirmationRequiredError` | `PaoloSoftRuntimeError` (`RuntimeError`) | `microservices/checkin_service/`, `features/checkin/ui/checkin_dialog.py` | L'opzione veicolo/parcheggio della sessione check-in è vuota o non associata a un articolo POS attivo: è richiesta conferma operatore prima dell'invio. |

---

## 4. Guida al Debug e Utilizzo

Ogni eccezione sollevata da PaoloSoft fornisce accesso immediato ai metadati diagnostici:

```python
from core.exceptions import EXCEPTION_BY_CODE, FirebirdCredentialsMissingError, PaoloSoftError

try:
    raise FirebirdCredentialsMissingError(
        "Password Firebird non configurata per 192.168.10.85/3050:paolosoft",
        details={"host": "192.168.10.85", "port": 3050},
    )
except PaoloSoftError as exc:
    print(exc.code)            # "PS-DB-002"
    print(exc.description)     # "La password per la connessione TCP a Firebird 5.0 non è configurata..."
    print(exc.message)         # "Password Firebird non configurata per 192.168.10.85/3050:paolosoft"
    print(exc.details)         # {"host": "192.168.10.85", "port": 3050}
    print(exc.format_debug())  # "[PS-DB-002] FirebirdCredentialsMissingError: ... (...) | details=..."
    print(exc.to_dict())       # {"exception": "FirebirdCredentialsMissingError", "code": "PS-DB-002", ...}
```

### Guardrail Automatici (`tests/test_exceptions_hierarchy.py`)
La suite di test verifica automaticamente tramite ispezione AST dell'intera codebase che:
- Nessun modulo di produzione sollevi eccezioni generiche (`Exception`, `RuntimeError`, `ValueError`, `PermissionError`, `FileNotFoundError`, `KeyError`, `NotImplementedError`, `ConnectionError`, `TimeoutError`).
- Nessuna classe di eccezione venga definita fuori da `core/exceptions.py`.
- Ogni eccezione abbia un codice univoco `PS-<DOMINIO>-<NNN>`, una descrizione completa e compaia in questo documento (`docs/EXCEPTIONS.md`).
