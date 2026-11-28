# PaoloSoft Client — Regole di Architettura & Sviluppo

## Repository & Sorgente
- **Repository Client (questo repo)**: `git@github.com:PaoloTa-code/PaoloSoft_Client.git` (`https://github.com/PaoloTa-code/PaoloSoft_Client.git`, branch `main`)
- **Repository Server gemello**: `git@github.com:PaoloTa-code/PaoloSoft_Server.git` (`https://github.com/PaoloTa-code/PaoloSoft_Server.git`, branch `main`)
- **Monorepo sorgente sviluppo**: `git@github.com:PaoloTa-code/preventivatore.git` (branch `cleaning`; `master` produzione legacy intatto)

## Regole Mandatorie
1. **Thin Client 100% HTTP (`:27400` prod / `:27500` staging)**: ogni persistenza, stampa PDF/DOCX/Excel, PMS TeamSystem, Teya API, Email e WhatsApp passa dalle API REST del Server (`api_sdk/` e `microservices/clients/`).
2. **Divieto Assoluto Dipendenze Backend**: vietato importare `sqlalchemy`, `firebird`, `core.db`, `playwright`, `fastapi`, `uvicorn`, `docxtpl`, `jinja2` o `openpyxl`.
3. **Architettura Esagonale (`features/` -> `core/ui_ports.py`)**: i moduli in `features/` non devono importare direttamente `ui.*`; usare i port registrati in `core/ui_ports.py` (es. `create_teya_auth_dialog`).
4. **Configurazione Portabile (UTF-8 senza BOM)**: puntamento server e token risiedono in `config.json` dentro la cartella Client (`config.example.json` come modello; mai committare `config.json`).
5. **CAPTCHA Teya & Link Verificato**: usare `TeyaAuthDialog` (`QWebEngineView`) per l'autenticazione Teya; la registrazione della caparra su PMS è consentita esclusivamente in `PmsInsertDialog` per conferme con link di pagamento online verificato (`payment_verified_amount > 0`).
6. **Eccezioni & Docstring**: usare esclusivamente sottoclassi di `core/exceptions.py` e docstring Google-style in italiano.
7. **Avvio da Batch & Sorgenti Python**: doppio clic su `Avvia-Client.bat` (avvia Splash Screen + `venv\Scripts\pythonw.exe` senza console) e `Aggiorna-Client.bat` per aggiornamenti da `PaoloSoft_Client` (`main`).
