# PaoloSoft Client (`PaoloSoft_client`)

Thin Client Desktop PyQt6 + QWebEngineView 100% HTTP verso `PaoloSoft_server2` (`:27400`). Zero Firebird, zero Playwright, zero WhatsApp locale.

## Avvio e Configurazione Rapida
1. Fai doppio clic su **`Configura-Client.bat`** (zero parametri): aggiorna il codice, importa automaticamente `client_production_config.json` (oppure chiede solo IP Server e Token), crea il collegamento Desktop e avvia l'app.
2. In alternativa apri `config.json` e imposta `server_url` (es. `"http://192.168.10.85:27400"` oppure `"http://127.0.0.1:27400"` sullo stesso PC) e `api_token`, quindi fai doppio clic su **`Avvia-Client.bat`**.
3. Per forzare un aggiornamento manuale da GitHub prima dell'avvio: esegui **`Aggiorna-Client.bat`**.
