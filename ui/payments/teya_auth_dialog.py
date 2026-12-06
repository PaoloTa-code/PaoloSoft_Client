"""Finestra WebView client per risolvere CAPTCHA / login Teya e caricare cookie/token sul Server (`TeyaAuthDialog`)."""
from __future__ import annotations

import json
import os
import time
import webbrowser
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from PyQt6.QtCore import QUrl, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client import PaoloSoftApiClient
from core.browser_headers import normalize_and_validate_headers, split_playwright_headers
from core.exceptions import PaoloSoftRuntimeError
from core.jwt_utils import decode_jwt_exp
from core.paths import data_path

_DEFAULT_TEYA_PORTAL_URL = "https://business.teya.com"
_TOKEN_EXTRACT_JS = """
(() => {
  const readStore = (store) => {
    const items = [];
    try {
      for (let i = 0; i < store.length; i++) {
        const k = store.key(i);
        items.push({ name: k, value: store.getItem(k) });
      }
    } catch (e) {}
    return items;
  };
  return JSON.stringify({
    origin: window.location.origin,
    localStorage: readStore(window.localStorage),
    sessionStorage: readStore(window.sessionStorage)
  });
})();
"""


def _is_usable_access_jwt(candidate: str) -> bool:
    """Verifica che un candidato token estratto dallo storage sia un JWT non scaduto (`_is_usable_access_jwt`).

    Args:
        candidate (str): Stringa candidata estratta da `localStorage`/`sessionStorage`.

    Returns:
        bool: `True` se la stringa ha struttura JWT e non risulta scaduta.
    """
    text = str(candidate or "").strip()
    if text.startswith("Bearer "):
        text = text[7:].strip()
    if text.count(".") < 2:
        return False
    exp = decode_jwt_exp(text)
    if exp is not None and (exp - time.time()) <= 30.0:
        return False
    return True


def _extract_tokens_from_origins(origins: list[dict[str, Any]]) -> dict[str, Optional[str]]:
    """Estrae `auth_token`, `refresh_token`, `store_id` e `company_id` dai valori Web Storage catturati (`_extract_tokens_from_origins`).

    Scarta esplicitamente JWT già scaduti e chiavi non access-token (`id_token`, `csrf`,
    `sardine`, `device_token`) per evitare che `TeyaAuthDialog` invii al Server un token
    errato o obsoleto presente nel profilo persistente.

    Args:
        origins (list[dict[str, Any]]): Elenco origini `localStorage`/`sessionStorage`.

    Returns:
        dict[str, Optional[str]]: Dizionario con token e identificativi Teya individuati.
    """
    auth_token: Optional[str] = None
    refresh_token: Optional[str] = None
    store_id: Optional[str] = None
    company_id: Optional[str] = None

    def _scan_value(key_low: str, raw_val: Any) -> None:
        """Analizza una singola coppia chiave-valore per individuare JWT o ID Teya (`_scan_value`).

        Args:
            key_low (str): Chiave normalizzata in minuscolo.
            raw_val (Any): Valore stringa o oggetto JSON annidato.
        """
        nonlocal auth_token, refresh_token, store_id, company_id
        if not raw_val:
            return
        text = str(raw_val).strip()
        if text.startswith("{"):
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    cand_at = parsed.get("access_token")
                    if not auth_token and isinstance(cand_at, str) and _is_usable_access_jwt(cand_at):
                        auth_token = cand_at.strip()
                    if not refresh_token and isinstance(parsed.get("refresh_token"), str) and parsed["refresh_token"].strip():
                        refresh_token = parsed["refresh_token"].strip()
                    if not store_id and parsed.get("store_id"):
                        store_id = str(parsed["store_id"]).strip()
                    if not company_id and parsed.get("company_id"):
                        company_id = str(parsed["company_id"]).strip()
            except Exception:
                pass
        is_excluded_token_key = any(
            bad in key_low for bad in ("id_token", "idtoken", "csrf", "sardine", "device", "refresh")
        )
        if (
            not auth_token
            and not is_excluded_token_key
            and ("access_token" in key_low or "accesstoken" in key_low or key_low in ("token", "auth_token", "bearer_token"))
            and _is_usable_access_jwt(text)
        ):
            auth_token = text
        elif not refresh_token and "refresh_token" in key_low and len(text) > 10:
            refresh_token = text
        elif not store_id and ("store_id" in key_low or key_low == "storeid" or "savedstoreid" in key_low) and len(text) >= 4:
            store_id = text
        elif not company_id and ("company_id" in key_low or key_low == "companyid") and len(text) >= 4:
            company_id = text

    for origin in origins:
        for entry in list(origin.get("localStorage") or []):
            _scan_value(str(entry.get("name") or "").lower(), entry.get("value"))
    return {
        "auth_token": auth_token,
        "refresh_token": refresh_token,
        "store_id": store_id,
        "company_id": company_id,
    }


def _is_teya_host(host: str) -> bool:
    """Verifica se l'hostname di una richiesta appartiene al dominio `teya.com` (`_is_teya_host`).

    Args:
        host (str): Hostname estratto dall'URL della richiesta WebEngine.

    Returns:
        bool: `True` se l'host è `teya.com` oppure un suo sottodominio.
    """
    clean = str(host or "").strip().lower()
    return clean == "teya.com" or clean.endswith(".teya.com")


def apply_headers_to_webengine_profile(
    profile: Any,
    request_headers: Optional[dict[str, str]],
    parent: Optional[QWidget] = None,
) -> Any:
    """Applica gli header HTTP personalizzati di Teya a un `QWebEngineProfile` (`apply_headers_to_webengine_profile`).

    Configura `User-Agent` e `Accept-Language` direttamente sul profilo e registra un
    `QWebEngineUrlRequestInterceptor` limitato ai soli host `*.teya.com` per eventuali header extra.

    Args:
        profile (Any): Istanza `QWebEngineProfile` (o mock compatibile nei test).
        request_headers (Optional[dict[str, str]]): Mappa di header HTTP personalizzati per Teya.
        parent (Optional[QWidget]): Oggetto Qt proprietario per il ciclo di vita dell'interceptor.

    Returns:
        Any: Istanza dell'interceptor installato (da mantenere referenziata) oppure `None`.
    """
    if profile is None or not request_headers:
        return None
    clean_headers = normalize_and_validate_headers(request_headers)
    user_agent, extra_headers, accept_language = split_playwright_headers(clean_headers)
    if user_agent and hasattr(profile, "setHttpUserAgent"):
        profile.setHttpUserAgent(user_agent)
    if accept_language and hasattr(profile, "setHttpAcceptLanguage"):
        profile.setHttpAcceptLanguage(accept_language)
    if not extra_headers or not hasattr(profile, "setUrlRequestInterceptor"):
        return None

    try:
        from PyQt6.QtWebEngineCore import QWebEngineUrlRequestInterceptor

        class _TeyaHeadersInterceptor(QWebEngineUrlRequestInterceptor):
            """Interceptor QtWebEngine che allega header HTTP personalizzati alle sole richieste verso `*.teya.com` (`_TeyaHeadersInterceptor`).

            Attributes:
                _headers (dict[str, str]): Mappa degli header HTTP extra da applicare.
            """

            def __init__(self, headers_map: dict[str, str], owner: Optional[QWidget] = None) -> None:
                """Inizializza l'interceptor con la mappa di header extra (`_TeyaHeadersInterceptor`).

                Args:
                    headers_map (dict[str, str]): Header extra da iniettare verso host Teya.
                    owner (Optional[QWidget]): Genitore Qt opzionale.
                """
                super().__init__(owner)
                self._headers = dict(headers_map)

            def interceptRequest(self, info: Any) -> None:
                """Allega gli header personalizzati solo alle richieste destinate a host `*.teya.com` (`interceptRequest`).

                Args:
                    info (Any): Oggetto `QWebEngineUrlRequestInfo` della richiesta intercettata.
                """
                try:
                    url = info.requestUrl()
                    host = str(url.host() if hasattr(url, "host") else "").strip()
                    if not _is_teya_host(host):
                        return
                    for h_name, h_val in self._headers.items():
                        info.setHttpHeader(h_name.encode("latin-1"), h_val.encode("latin-1"))
                except Exception:
                    pass

        interceptor = _TeyaHeadersInterceptor(extra_headers, parent)
        profile.setUrlRequestInterceptor(interceptor)
        return interceptor
    except Exception:
        return None


class TeyaAuthDialog(QDialog):
    """Dialog con browser QtWebEngine integrato per risolvere CAPTCHA Teya e sincronizzare la sessione sul Server (`TeyaAuthDialog`).

    Signals:
        session_uploaded (dict): Emesso al termine dell'upload riuscito verso `/api/v1/payments/session/upload`.
    """

    session_uploaded = pyqtSignal(dict)

    def __init__(
        self,
        *,
        portal_url: str = _DEFAULT_TEYA_PORTAL_URL,
        api_client: Optional[PaoloSoftApiClient] = None,
        client_factory: Optional[Callable[[], PaoloSoftApiClient]] = None,
        request_headers: Optional[dict[str, str]] = None,
        create_webview: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza la finestra di autenticazione interattiva Teya lato Client (`TeyaAuthDialog`).

        Args:
            portal_url (str): URL iniziale del portale Teya Business da aprire.
            api_client (Optional[PaoloSoftApiClient]): Client SDK condiviso opzionale.
            client_factory (Optional[Callable[[], PaoloSoftApiClient]]): Factory opzionale per test SDK.
            request_headers (Optional[dict[str, str]]): Eventuali header HTTP personalizzati da applicare al profilo WebView.
            create_webview (bool): Se `False`, salta la creazione del widget Chromium (utile nei test headless).
            parent (Optional[QWidget]): Widget genitore opzionale.
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Rinnovo Sessione / CAPTCHA Teya Business"))
        self.resize(980, 740)

        self.portal_url = (portal_url or _DEFAULT_TEYA_PORTAL_URL).strip() or _DEFAULT_TEYA_PORTAL_URL
        self._owns_client = api_client is None
        self._api_client = api_client
        self._client_factory = client_factory or PaoloSoftApiClient.from_active_config
        self._request_headers: dict[str, str] = (
            normalize_and_validate_headers(request_headers) if request_headers is not None else {}
        )
        self._explicit_request_headers = request_headers is not None
        self._cookies: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._origins: dict[str, dict[str, Any]] = {}
        self._uploaded_result: Optional[dict[str, Any]] = None
        self._upload_in_flight = False
        self.webview: Any = None
        self._profile: Any = None
        self._headers_interceptor: Any = None

        self._setup_ui(create_webview=create_webview)

    def _resolve_active_request_headers(self) -> dict[str, str]:
        """Recupera gli header HTTP personalizzati di Teya da applicare al WebView (`_resolve_active_request_headers`).

        Returns:
            dict[str, str]: Mappa normalizzata degli header HTTP attivi per Teya.
        """
        if self._explicit_request_headers:
            return dict(self._request_headers)
        try:
            res = self._get_client().payments.get_request_headers()
            raw = res.get("headers") if isinstance(res, dict) else None
            if isinstance(raw, dict):
                self._request_headers = normalize_and_validate_headers(raw)
                return dict(self._request_headers)
        except Exception:
            pass
        return dict(self._request_headers)

    def _get_client(self) -> PaoloSoftApiClient:
        """Restituisce l'istanza `PaoloSoftApiClient` verso il Server (`_get_client`).

        Returns:
            PaoloSoftApiClient: Istanza configurata del client SDK.
        """
        if self._api_client is None:
            self._api_client = self._client_factory()
        return self._api_client

    def _setup_ui(self, *, create_webview: bool) -> None:
        """Costruisce barra superiore, eventuale `QWebEngineView` e comandi di sincronizzazione (`_setup_ui`).

        Args:
            create_webview (bool): Se `True`, istanzia `QWebEngineView` con ascolto cookie.
        """
        root = QVBoxLayout(self)
        root.setSpacing(8)

        banner = QLabel(
            self.tr(
                "🔐 Completa l'eventuale verifica CAPTCHA e l'accesso su Teya Business. "
                "Appena raggiunto il portale aziendale, token e cookie verranno inviati in modo sicuro al Server PaoloSoft."
            )
        )
        banner.setWordWrap(True)
        banner.setStyleSheet(
            "background-color: #eff6ff; color: #1e3a8a; border: 1px solid #bfdbfe; "
            "border-radius: 6px; padding: 8px; font-weight: bold;"
        )
        root.addWidget(banner)

        self.status_label = QLabel(self.tr("Caricamento portale Teya in corso..."))
        self.status_label.setStyleSheet("color: #475569; font-size: 11px;")
        root.addWidget(self.status_label)

        if create_webview:
            try:
                from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
                from PyQt6.QtWebEngineWidgets import QWebEngineView

                profile_dir = data_path(os.path.join("data", "teya_webview_profile"))
                os.makedirs(profile_dir, exist_ok=True)
                self._profile = QWebEngineProfile("paolosoft_teya_portal", self)
                self._profile.setPersistentStoragePath(profile_dir)
                self._profile.setCachePath(os.path.join(profile_dir, "cache"))
                self._profile.setPersistentCookiesPolicy(
                    QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies
                )
                active_headers = self._resolve_active_request_headers()
                if active_headers:
                    self._headers_interceptor = apply_headers_to_webengine_profile(
                        self._profile,
                        active_headers,
                        parent=self,
                    )
                cookie_store = self._profile.cookieStore()
                cookie_store.cookieAdded.connect(self._on_qt_cookie_added)
                cookie_store.loadAllCookies()

                page = QWebEnginePage(self._profile, self)
                self.webview = QWebEngineView(self)
                self.webview.setPage(page)
                self.webview.urlChanged.connect(self._on_url_changed)
                self.webview.loadFinished.connect(self._on_load_finished)
                self.webview.load(QUrl(self.portal_url))
                root.addWidget(self.webview, 1)
            except Exception as exc:
                self.status_label.setText(self.tr("WebView non disponibile: {err}").format(err=str(exc)))
                root.addStretch(1)
        else:
            self.status_label.setText(self.tr("Modalità WebView disabilitata (pronta per acquisizione manuale/test)."))
            root.addStretch(1)

        btn_row = QHBoxLayout()
        self.reload_btn = QPushButton(self.tr("↻ Ricarica Teya"))
        self.reload_btn.clicked.connect(self._reload_portal)
        self.open_system_browser_btn = QPushButton(self.tr("🌐 Apri nel Browser di Sistema"))
        self.open_system_browser_btn.setToolTip(
            self.tr("Apre il portale Teya nel tuo browser predefinito (Chrome/Edge) per operare manualmente.")
        )
        self.open_system_browser_btn.clicked.connect(self._open_in_system_browser)
        self.sync_btn = QPushButton(self.tr("✅ Ho Completato Accesso — Invia Sessione al Server"))
        self.sync_btn.setStyleSheet(
            "background-color: #16a34a; color: white; font-weight: bold; padding: 6px 14px; border-radius: 4px;"
        )
        self.sync_btn.clicked.connect(self._on_sync_clicked)
        self.cancel_btn = QPushButton(self.tr("Annulla"))
        self.cancel_btn.clicked.connect(self.reject)

        btn_row.addWidget(self.reload_btn)
        btn_row.addWidget(self.open_system_browser_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.sync_btn)
        root.addLayout(btn_row)

    def _open_in_system_browser(self) -> None:
        """Apre l'URL del portale Teya nel browser predefinito del sistema operativo (`_open_in_system_browser`)."""
        webbrowser.open(self.portal_url)

    def _on_sync_clicked(self) -> None:
        """Estrae gli storage correnti del WebView prima di inviare la sessione Teya al Server (`_on_sync_clicked`)."""
        if self.webview is not None:
            def _after_js(raw_json: Any) -> None:
                """Riceve lo snapshot JS estratto e avvia il caricamento sessione (`_after_js`).

                Args:
                    raw_json (Any): Stringa JSON con `localStorage`/`sessionStorage` correnti.
                """
                if raw_json and isinstance(raw_json, str):
                    try:
                        snap = json.loads(raw_json)
                        if isinstance(snap, dict):
                            self.capture_storage_snapshot(snap)
                    except Exception:
                        pass
                self.submit_captured_session(interactive_errors=True)

            try:
                self.webview.page().runJavaScript(_TOKEN_EXTRACT_JS, _after_js)
                return
            except Exception:
                pass
        self.submit_captured_session(interactive_errors=True)

    def _reload_portal(self) -> None:
        """Ricarica l'URL iniziale del portale Teya all'interno del WebView (`_reload_portal`)."""
        if self.webview is not None:
            self.webview.load(QUrl(self.portal_url))

    def _on_qt_cookie_added(self, cookie: Any) -> None:
        """Intercetta e memorizza ogni cookie aggiunto dal profilo `QWebEngineProfile` (`_on_qt_cookie_added`).

        Args:
            cookie (Any): Istanza `QNetworkCookie` proveniente da `QWebEngineCookieStore`.
        """
        try:
            domain = str(cookie.domain() or "").strip()
            if "teya" not in domain.lower():
                return
            name = bytes(cookie.name()).decode("utf-8", errors="ignore")
            value = bytes(cookie.value()).decode("utf-8", errors="ignore")
            path = str(cookie.path() or "/")
            exp_dt = cookie.expirationDate()
            expires = float(exp_dt.toSecsSinceEpoch()) if exp_dt and exp_dt.isValid() else None
            self.capture_cookie(
                {
                    "name": name,
                    "value": value,
                    "domain": domain,
                    "path": path,
                    "expires": expires,
                    "httpOnly": bool(cookie.isHttpOnly()),
                    "secure": bool(cookie.isSecure()),
                }
            )
        except Exception:
            pass

    def capture_cookie(self, cookie_dict: dict[str, Any]) -> None:
        """Registra un cookie Teya normalizzato per il successivo upload verso il Server (`capture_cookie`).

        Args:
            cookie_dict (dict[str, Any]): Dizionario con `name`, `value`, `domain`, `path`, flag HTTPS.
        """
        name = str(cookie_dict.get("name") or "").strip()
        if not name:
            return
        domain = str(cookie_dict.get("domain") or ".teya.com").strip()
        path = str(cookie_dict.get("path") or "/").strip() or "/"
        self._cookies[(domain, path, name)] = {
            "name": name,
            "value": str(cookie_dict.get("value") or ""),
            "domain": domain,
            "path": path,
            "expires": cookie_dict.get("expires"),
            "httpOnly": bool(cookie_dict.get("httpOnly", False)),
            "secure": bool(cookie_dict.get("secure", True)),
            "sameSite": cookie_dict.get("sameSite"),
        }

    def capture_storage_snapshot(self, snapshot: dict[str, Any]) -> None:
        """Memorizza uno snapshot JSON di `localStorage` e `sessionStorage` per l'estrazione token (`capture_storage_snapshot`).

        Args:
            snapshot (dict[str, Any]): Oggetto contenente `origin`, `localStorage`, `sessionStorage`.
        """
        origin = str(snapshot.get("origin") or "").strip()
        if not origin:
            return
        merged_items = list(snapshot.get("localStorage") or []) + list(snapshot.get("sessionStorage") or [])
        self._origins[origin] = {
            "origin": origin,
            "localStorage": merged_items,
        }

    def _on_url_changed(self, url: QUrl) -> None:
        """Aggiorna la barra di stato mentre l'operatore naviga tra login SSO e dashboard (`_on_url_changed`).

        Args:
            url (QUrl): Nuovo URL visualizzato nel WebView.
        """
        raw = url.toString()
        self.status_label.setText(self.tr("Pagina corrente: {url}").format(url=raw))

    def _on_load_finished(self, ok: bool) -> None:
        """Al termine del caricamento su `business.teya.com` estrae eventuale token storage e valuta auto-upload (`_on_load_finished`).

        Args:
            ok (bool): Esito caricamento pagina dal motore Chromium.
        """
        if not ok or self.webview is None:
            return
        current = self.webview.url().toString()
        parsed = urlparse(current)
        host = (parsed.hostname or "").lower()
        if host.endswith("business.teya.com") and "/login" not in (parsed.path or "").lower():
            try:
                self.webview.page().runJavaScript(_TOKEN_EXTRACT_JS, self._handle_js_storage_result)
            except Exception:
                pass

    def _handle_js_storage_result(self, raw_json: Any) -> None:
        """Riceve dal WebView il dump JSON degli storage ed esegue upload automatico se trovato un Bearer token (`_handle_js_storage_result`).

        Args:
            raw_json (Any): Stringa JSON prodotta da `_TOKEN_EXTRACT_JS`.
        """
        if not raw_json or not isinstance(raw_json, str):
            return
        try:
            snap = json.loads(raw_json)
        except Exception:
            return
        if isinstance(snap, dict):
            self.capture_storage_snapshot(snap)
        payload = self.build_upload_payload()
        if payload.get("auth_token") and not self._upload_in_flight and self._uploaded_result is None:
            self.submit_captured_session(interactive_errors=False)

    def build_upload_payload(self) -> dict[str, Any]:
        """Costruisce il payload conforme a `PaymentSessionUploadRequestSchema` dai dati acquisiti (`build_upload_payload`).

        Returns:
            dict[str, Any]: Payload pronto per `POST /api/v1/payments/session/upload`.
        """
        origins_list = list(self._origins.values())
        extracted = _extract_tokens_from_origins(origins_list)
        return {
            "provider_id": "teya",
            "auth_token": extracted.get("auth_token"),
            "refresh_token": extracted.get("refresh_token"),
            "store_id": extracted.get("store_id"),
            "company_id": extracted.get("company_id"),
            "cookies": list(self._cookies.values()),
            "origins": origins_list,
        }

    def submit_captured_session(self, *, interactive_errors: bool = True) -> bool:
        """Invia cookie e token catturati al Server tramite `/api/v1/payments/session/upload` (`submit_captured_session`).

        Args:
            interactive_errors (bool): Se `True`, mostra `QMessageBox` in caso di assenza dati o errore API.

        Returns:
            bool: `True` se il Server ha accettato la sessione e il dialog è stato chiuso positivamente.
        """
        if self._upload_in_flight:
            return False
        payload = self.build_upload_payload()
        if not payload["cookies"] and not payload["auth_token"]:
            if interactive_errors:
                QMessageBox.warning(
                    self,
                    self.tr("Sessione non ancora acquisita"),
                    self.tr(
                        "Nessun token o cookie Teya rilevato finora. "
                        "Completa prima l'accesso nel portale all'interno della finestra."
                    ),
                )
            return False

        self._upload_in_flight = True
        try:
            res = self._get_client().payments.upload_session(payload)
            self._uploaded_result = dict(res or {})
            self.status_label.setText(self.tr("✅ Sessione Teya sincronizzata con il Server."))
            self.session_uploaded.emit(self._uploaded_result)
            self.accept()
            return True
        except PaoloSoftRuntimeError as exc:
            if interactive_errors:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Sincronizzazione Sessione"),
                    self.tr("Impossibile inviare la sessione al Server PaoloSoft:\n{err}").format(err=str(exc)),
                )
            return False
        finally:
            self._upload_in_flight = False

    def closeEvent(self, event) -> None:
        """Libera l'eventuale client SDK creato internamente alla chiusura del dialog (`closeEvent`).

        Args:
            event: Evento Qt `QCloseEvent`.
        """
        if self._owns_client and self._api_client is not None:
            self._api_client.close()
        super().closeEvent(event)
