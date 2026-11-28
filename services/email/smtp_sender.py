"""Modulo `services/email/smtp_sender.py` dedicato a SMTP mittente (del servizio Email SMTP/IMAP e firme operatore)."""
from __future__ import annotations
from core.exceptions import EmailServerNotConfiguredError

import smtplib
import ssl
from typing import Callable, Optional, Tuple

from services.email.models import EmailConfig


def create_smtp_client(config: EmailConfig) -> smtplib.SMTP:
    """Costruisce e restituisce SMTP client (`create_smtp_client`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).

    Returns:
        smtplib.SMTP: Istanza di `smtplib.SMTP` risultante dall'esecuzione.

    Raises:
        EmailServerNotConfiguredError: Se si verifica una condizione di errore gestita da `EmailServerNotConfiguredError`.
    """
    host = (config.smtp_host or "").strip()
    port = int(config.smtp_port or 587)
    enc = (config.smtp_encryption or "STARTTLS").upper()

    if not host:
        raise EmailServerNotConfiguredError("Server SMTP non configurato.")

    if enc == "SSL/TLS":
        context = ssl.create_default_context()
        client = smtplib.SMTP_SSL(host, port, context=context, timeout=12)
    else:
        client = smtplib.SMTP(host, port, timeout=12)
        if enc == "STARTTLS":
            context = ssl.create_default_context()
            client.ehlo()
            client.starttls(context=context)
            client.ehlo()

    if config.smtp_username and config.smtp_password:
        client.login(config.smtp_username.strip(), config.smtp_password)
    return client


def test_smtp_connection(
    config: EmailConfig,
    create_client_fn: Optional[Callable[[EmailConfig], smtplib.SMTP]] = None,
) -> Tuple[bool, str]:
    """Esegue l'operazione di test SMTP connessione (`test_smtp_connection`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        config (EmailConfig): Oggetto di configurazione del servizio (Email, PMS, Teya o App).
        create_client_fn (Optional[Callable[[EmailConfig], smtplib.SMTP]]): Funzione callable o callback per creazione client funzione (`create_client_fn`).

    Returns:
        Tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    factory = create_client_fn or create_smtp_client
    try:
        client = factory(config)
        client.quit()
        return True, "Connessione SMTP e autenticazione riuscite con successo!"
    except Exception as exc:
        return False, f"Errore connessione SMTP:\n{str(exc)}"
