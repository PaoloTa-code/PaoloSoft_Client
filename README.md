# PaoloSoft Client (`PaoloSoft_client`)

Thin Client Desktop PyQt6 + QWebEngineView 100% HTTP verso `PaoloSoft_server2` (`:27400`). Zero Firebird, zero Playwright, zero WhatsApp locale.

## Avvio e Configurazione Rapida
1. Apri `config.json` e imposta l'indirizzo del Server in `server_url` (es. `"http://192.168.10.85:27400"`, oppure `"http://127.0.0.1:27400"` se gira sullo stesso PC del Server) e l'eventuale `api_token`.
2. Fai doppio clic su **`Avvia-Client.bat`**: al primo avvio prepara automaticamente `venv\` e le librerie PyQt6, quindi apre la **Splash Screen** grafica (verifica aggiornamenti GitHub + connessione Server).
3. Per forzare un aggiornamento manuale da GitHub prima dell'avvio: esegui **`Aggiorna-Client.bat`**.
