"""Modulo `ui/shell/protocols.py` dedicato a protocolli (della shell principale PyQt6)."""
from __future__ import annotations

from typing import Any, Protocol


class AppShellProtocol(Protocol):
    """Protocollo strutturale `AppShellProtocol` che definisce il contratto per applicazione shell grafica protocollo (della shell principale PyQt6).

    Attributes:
        file_menu: Parametro relativo a file barra dei menu (`file_menu`).
        settings_menu: Parametro relativo a impostazioni barra dei menu (`settings_menu`).
        action_home: Azione di navigazione verso la schermata Home (`action_home`).
        action_create: Parametro relativo a action creazione (`action_create`).
        status_bar: Parametro relativo a stato barra (`status_bar`).
        db_status_label: Stringa o testo per database stato etichetta (`db_status_label`).
        users_status_label: Stringa o testo per utenti stato etichetta (`users_status_label`).
        heartbeat_timer: Parametro relativo a heartbeat di sessione timer (`heartbeat_timer`).
    """

    file_menu: Any
    settings_menu: Any
    action_home: Any
    action_create: Any
    status_bar: Any
    db_status_label: Any
    users_status_label: Any
    heartbeat_timer: Any

    def tr(self, text: str, *args: Any, **kwargs: Any) -> str:
        """Esegue l'operazione di traduzione (`tr`) di `AppShellProtocol`.

        Args:
            text (str): Stringa di testo da analizzare, formattare o visualizzare.
            *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        ...

    def menuBar(self) -> Any:
        """Esegue l'operazione di barra dei menu barra (`menuBar`) di `AppShellProtocol`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...

    def statusBar(self) -> Any:
        """Esegue l'operazione di stato barra (`statusBar`) di `AppShellProtocol`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        ...

    def addAction(self, action: Any) -> None:
        """Esegue l'operazione di aggiunta action (`addAction`) di `AppShellProtocol`.

        Args:
            action (Any): Parametro relativo a action (`action`).
        """
        ...

    def close(self) -> bool:
        """Esegue l'operazione di chiusura (`close`) di `AppShellProtocol`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        ...

    def create_new_document(self) -> None:
        """Costruisce e restituisce nuovo documento (`create_new_document`) di `AppShellProtocol`."""
        ...

    def show_home(self) -> None:
        """Visualizza la schermata iniziale Home con le card dei moduli (`show_home`) di `AppShellProtocol`."""
        ...

    def show_generator(self) -> None:
        """Avvia, configura o prepara generatore (`show_generator`) di `AppShellProtocol`."""
        ...

    def show_dashboard(self) -> None:
        """Avvia, configura o prepara Dashboard (`show_dashboard`) di `AppShellProtocol`."""
        ...

    def show_breakfast_report(self) -> None:
        """Avvia, configura o prepara colazioni report (`show_breakfast_report`) di `AppShellProtocol`."""
        ...

    def show_housekeeping_report(self) -> None:
        """Avvia, configura o prepara Situazione Governante report (`show_housekeeping_report`) di `AppShellProtocol`.
        """
        ...

    def show_checkin_mobile(self) -> None:
        """Apre la finestra Desktop per la coda Check-in da Smartphone, pairing QR e pulizia foto (`show_checkin_mobile`)."""
        ...

    def show_night_audit_dialog(self) -> None:
        """Apre la finestra operativa Controllo Addebiti Bar & Ristorante per il portiere di notte (`show_night_audit_dialog`)."""
        ...

    def show_credits_audit_dialog(self) -> None:
        """Apre la finestra operativa Controllo Accrediti & Incassi (`show_credits_audit_dialog`)."""
        ...

    def open_settings_section(self, section_key: str) -> None:
        """Avvia, configura o prepara impostazioni sezione documento (`open_settings_section`) di `AppShellProtocol`.

        Args:
            section_key (str): Parametro relativo a sezione documento chiave (`section_key`).
        """
        ...

    def open_server_connection_dialog(self) -> None:
        """Apre il dialogo per configurazione profilo Server LAN e file `.psconnect` (`open_server_connection_dialog`)."""
        ...

    def open_teya_auth_dialog(self) -> None:
        """Apre il dialogo WebView per risolvere CAPTCHA Teya e sincronizzare i cookie col Server (`open_teya_auth_dialog`)."""
        ...

    def notify_option_expirations_updated(self) -> None:
        """Invia o notifica opzione scadenze aggiornato (`notify_option_expirations_updated`) di `AppShellProtocol`.
        """
        ...
