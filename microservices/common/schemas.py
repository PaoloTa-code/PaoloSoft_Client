"""Modulo `microservices/common/schemas.py` dedicato a schemi Pydantic (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

from typing import Any, Optional
from pydantic import BaseModel, Field, model_validator

from core.error_location import ensure_error_message_with_location


class HealthResponse(BaseModel):
    """Schema Pydantic `HealthResponse` per la validazione e serializzazione di stato di salute (/health) risposta (dell'architettura Microservizi FastAPI).

    Attributes:
        service (str): Parametro relativo a servizio (`service`).
        status (str): Stato contabile, operativo o del documento.
        version (str): Parametro relativo a versione (`version`).
        uptime_seconds (float): Parametro relativo a uptime secondi (`uptime_seconds`).
        port (Optional[int]): Porta TCP di ascolto o connessione del servizio.
        interactive_session (Optional[bool]): Parametro relativo a interattivo sessione (`interactive_session`).
        db_connected (Optional[bool]): Parametro relativo a database connesso (`db_connected`).
        capabilities (list[str]): Parametro relativo a capabilities (`capabilities`).
        details (dict[str, Any]): Dizionario opzionale con metadati diagnostici aggiuntivi.
    """
    service: str
    status: str = "ok"
    version: str = "6.0.0"
    uptime_seconds: float = 0.0
    port: Optional[int] = None
    interactive_session: Optional[bool] = None
    db_connected: Optional[bool] = None
    capabilities: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)


class ErrorResponse(BaseModel):
    """Schema Pydantic `ErrorResponse` per la validazione e serializzazione di errore risposta (dell'architettura Microservizi FastAPI).

    Attributes:
        ok (bool): Parametro relativo a esito positivo (`ok`).
        error_code (str): Stringa o testo per errore codice (`error_code`).
        message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        request_id (str): Identificativo univoco relativo a richiesta (`request_id`).
        source_location (Optional[dict[str, Any]]): Coordinate sorgente (`file`, `line`, `column`, `function`, `label`) in cui si è verificato l'errore.
        details (dict[str, Any]): Dizionario opzionale con metadati diagnostici aggiuntivi.
    """
    ok: bool = False
    error_code: str
    message: str
    request_id: str = ""
    source_location: Optional[dict[str, Any]] = None
    details: dict[str, Any] = Field(default_factory=dict)


class ActionResult(BaseModel):
    """Schema Pydantic `ActionResult` per la validazione e serializzazione di action risultato (dell'architettura Microservizi FastAPI).

    Attributes:
        ok (bool): Parametro relativo a esito positivo (`ok`).
        message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        data (dict[str, Any]): Dizionario o payload di dati strutturati.
    """
    ok: bool
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _ensure_error_location(self) -> "ActionResult":
        """Arricchisce automaticamente `message` con `[file:riga:carattere]` quando `ok=False` (`_ensure_error_location`).

        Returns:
            ActionResult: Istanza validata con coordinate sorgente allegate sugli esiti negativi.
        """
        if not self.ok and self.message:
            self.message = ensure_error_message_with_location(self.message, skip_files=(__file__,))
        return self
