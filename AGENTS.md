# PaoloSoft Client — Regole di Architettura & Sviluppo

1. **Thin Client 100% HTTP (`:27400`)**: ogni persistenza, stampa PDF/DOCX/Excel, PMS TeamSystem, Teya API, Email e WhatsApp passa dalle API REST del Server (`api_sdk/` e `microservices/clients/`).
2. **Divieto Assoluto Dipendenze Backend**: vietato importare `sqlalchemy`, `firebird`, `core.db`, `playwright`, `fastapi`, `uvicorn`, `docxtpl`, `jinja2` o `openpyxl`.
3. **Configurazione Portabile**: puntamento server e token risiedono in `config.json` dentro la cartella Client (`config.example.json` come modello).
4. **CAPTCHA Teya & Fiscale**: usare `TeyaAuthDialog` (`QWebEngineView`) e finestra a 2 step `DepositEmitDialog`.
5. **Eccezioni & Docstring**: usare esclusivamente sottoclassi di `core/exceptions.py` e docstring Google-style in italiano.
6. **Avvio da Batch & Sorgenti Python**: doppio clic su `Avvia-Client.bat` (avvia Splash Screen + `venv\Scripts\pythonw.exe` senza console).
