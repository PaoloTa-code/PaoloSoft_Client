# PaoloSoft Client — Regole di Architettura & Sviluppo

## 0. Topologia Repository (2 Repository Autonomi — Monorepo Dismesso)
| Ruolo | Repository GitHub | Branch | Cartella Locale Dev | Note Operative |
| :--- | :--- | :--- | :--- | :--- |
| **Client Autonomo (questo repo)** | `git@github.com:PaoloTa-code/PaoloSoft_Client.git` | **`main`** | `Desktop\PaoloSoft_client` | Thin Client GUI PyQt6 + `QWebEngineView` 100% HTTP (`api_sdk/`). **Zero Firebird/SQLAlchemy/Playwright/FastAPI**, zero segreti in Git. |
| **Server Autonomo (repo gemello)** | `git@github.com:PaoloTa-code/PaoloSoft_Server.git` | **`main`** | `Desktop\PaoloSoft_server2` | Backend headless FastAPI + Firebird 5.0 + Multi-PMS + Teya + Email + Documenti + Scheduler + WhatsApp Bridge. |

- Lo sviluppo, i test (`.\venv\Scripts\python.exe -m pytest`) e i rilasci del Client avvengono **direttamente in questo repository** su `main` (nessun monorepo né script di export).
- In caso di modifiche a contratti API condivisi, allineare anche il repository gemello `Desktop\PaoloSoft_server2`.

## 1. Thin Client 100% HTTP & Confini Architetturali
- Ogni persistenza DB, generazione PDF/DOCX/Excel, automazione PMS TeamSystem, Teya API, Email e WhatsApp passa dalle API REST del Server (`api_sdk/` e `microservices/clients/`).
- **Divieto Assoluto Dipendenze Backend**: vietato importare `sqlalchemy`, `firebird`, `core.db`, `playwright`, `fastapi`, `uvicorn`, `docxtpl`, `jinja2` nei moduli Client.
- **Architettura Esagonale (`features/` -> `core/ui_ports.py`)**: i moduli in `features/` non devono importare direttamente `ui.*`; usare i port registrati in `core/ui_ports.py`.

## 2. Tutela Fiscale e Contabile (`PmsInsertDialog`)
- **Modalità Assistita (`auto_confirm_deposit=False`)**: default inderogabile.
- In `PmsInsertDialog`, per conferme e conversioni opzione (`not is_optioned`), il pulsante `Inserisci Caparra Confirmatoria` è pre-attivato automaticamente **solo** con pagamento online verificato (`payment_verified_amount > 0`) o richiesta manuale esplicita.
- Per CAPTCHA/autenticazione Teya usare `TeyaAuthDialog` (`QWebEngineView`).

## 3. Configurazione Portabile & Esecuzione (Solo Python / Sorgente)
- **Zero PyInstaller / `.exe`**: esecuzione diretta da sorgenti Python (`venv\Scripts\pythonw.exe`).
- Puntamento Server e token risiedono in `config.json` (UTF-8 senza BOM) dentro la cartella locale del Client (`config.example.json` come modello).
- **Regola Postazioni LAN**: ogni PC deve avere la **propria cartella locale `PaoloSoft_client`** sul proprio disco `C:` (un `venv` Python non è portabile via rete UNC tra PC diversi).
- Launcher: `Avvia-Client.bat`, `Aggiorna-Client.bat` (`deploy/client/Update-Client.ps1`, compatibile PowerShell 5.1).

## 4. Policy di Version Control (`git commit` / `git push`)
- **Regola Mandatoria**: **NON eseguire `git commit` né `git push` se non espressamente richiesto dall'utente** (es. *"push"*, *"committa"*).
- Mai committare `config.json`, token o file locali (`logs/`, `.deps_hash`, `venv/`). Validare sempre prima con `.\venv\Scripts\python.exe -m pytest`.

## 5. Gerarchia Eccezioni & Coordinate Sorgente
- Tutte le eccezioni applicative devono risiedere in `core/exceptions.py` (`PaoloSoftError` + classe built-in appropriata, codice `PS-<DOMINIO>-<NNN>`). Vietato sollevare eccezioni built-in generiche nei moduli di produzione.
- Ogni errore/avviso mostrato in UI (`QMessageBox`, `BackgroundTask`, Tray) deve preservare le coordinate `[file:riga:carattere]` tramite `core/error_location.py`.

## 6. Docstring in Stile Google in Italiano
- Tutti i moduli, classi, funzioni e metodi devono avere docstring Google-style in italiano chiaro con sezioni `Attributes:`, `Args:`, `Returns:`/`Yields:`, `Raises:` quando pertinenti.
