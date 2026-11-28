"""Modulo `microservices/common/progress.py` dedicato a avanzamento (dell'architettura Microservizi FastAPI)."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Optional


class OperationProgressStore:
    """Repository di persistenza `OperationProgressStore` per la gestione di operazione avanzamento archivio / store (dell'architettura Microservizi FastAPI).

    Attributes:
        _ttl_seconds: Parametro relativo a ttl secondi (`_ttl_seconds`).
        _max_operations: Parametro relativo a massimo operazioni (`_max_operations`).
        _max_events_per_op: Parametro relativo a massimo eventi per op (`_max_events_per_op`).
        _lock: Parametro relativo a lock di concorrenza (`_lock`).
        _entries (dict[str, dict[str, Any]]): Parametro relativo a voci (`_entries`).
    """

    def __init__(
        self,
        *,
        ttl_seconds: float = 300.0,
        max_operations: int = 100,
        max_events_per_op: int = 500,
    ) -> None:
        """Inizializza una nuova istanza di `OperationProgressStore` configurando lo stato interno e le dipendenze.

        Args:
            ttl_seconds (float): Parametro relativo a ttl secondi (`ttl_seconds`).
            max_operations (int): Parametro relativo a massimo operazioni (`max_operations`).
            max_events_per_op (int): Parametro relativo a massimo eventi per op (`max_events_per_op`).
        """
        self._ttl_seconds = max(10.0, float(ttl_seconds))
        self._max_operations = max(10, int(max_operations))
        self._max_events_per_op = max(20, int(max_events_per_op))
        self._lock = threading.Lock()
        self._entries: dict[str, dict[str, Any]] = {}

    def _prune_locked(self, now_ts: float) -> None:
        """Rimuove o azzera bloccato (`_prune_locked`) di `OperationProgressStore`.

        Args:
            now_ts (float): Parametro relativo a immediatamente TeamSystem (`now_ts`).
        """
        stale = [
            op_id
            for op_id, state in self._entries.items()
            if (now_ts - float(state.get("updated_at") or 0.0)) > self._ttl_seconds
        ]
        for op_id in stale:
            self._entries.pop(op_id, None)

        while len(self._entries) > self._max_operations:
            oldest_key = min(
                self._entries,
                key=lambda k: float(self._entries[k].get("updated_at") or 0.0),
            )
            self._entries.pop(oldest_key, None)

    def start(self, operation_id: Optional[str]) -> Optional[Callable[[int, int, str], None]]:
        """Esegue l'operazione di avvio (`start`) di `OperationProgressStore`.

        Args:
            operation_id (Optional[str]): Identificativo univoco relativo a operazione (`operation_id`).

        Returns:
            Optional[Callable[[int, int, str], None]]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        clean_id = (operation_id or "").strip()
        if not clean_id:
            return None
        now_ts = time.monotonic()
        with self._lock:
            self._entries[clean_id] = {
                "events": [],
                "done": False,
                "updated_at": now_ts,
            }
            self._prune_locked(now_ts)

        def _cb(step: int, total: int, message: str) -> None:
            """Esegue l'operazione di callback (`_cb`) di `OperationProgressStore`.

            Args:
                step (int): Indice numerico del passo corrente nell'operazione multi-step.
                total (int): Numero totale di passi previsti per l'operazione.
                message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
            """
            with self._lock:
                entry = self._entries.get(clean_id)
                if entry is None:
                    return
                events = entry["events"]
                events.append(
                    {"step": int(step), "total": int(total), "message": str(message or "")}
                )
                if len(events) > self._max_events_per_op:
                    # Keep total offset consistent when trimming extreme histories,
                    # retaining the most recent window in memory.
                    dropped = len(events) - self._max_events_per_op
                    del events[:dropped]
                    entry["trimmed"] = int(entry.get("trimmed", 0)) + dropped
                entry["updated_at"] = time.monotonic()

        return _cb

    def finish(self, operation_id: Optional[str]) -> None:
        """Esegue l'operazione di completamento (`finish`) di `OperationProgressStore`.

        Args:
            operation_id (Optional[str]): Identificativo univoco relativo a operazione (`operation_id`).
        """
        clean_id = (operation_id or "").strip()
        if not clean_id:
            return
        with self._lock:
            entry = self._entries.get(clean_id)
            if entry is not None:
                entry["done"] = True
                entry["updated_at"] = time.monotonic()

    def get(self, operation_id: str, *, since: int = 0) -> dict[str, Any]:
        """Esegue l'operazione di recupero (`get`) di `OperationProgressStore`.

        Args:
            operation_id (str): Identificativo univoco relativo a operazione (`operation_id`).
            since (int): Parametro relativo a since (`since`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        clean_id = (operation_id or "").strip()
        offset = max(0, int(since or 0))
        with self._lock:
            entry = self._entries.get(clean_id)
            if entry is None:
                return {
                    "ok": True,
                    "operation_id": clean_id,
                    "done": False,
                    "events": [],
                    "next_index": offset,
                    "total_events": 0,
                }
            trimmed = int(entry.get("trimmed", 0))
            events_list = entry["events"]
            total_events = trimmed + len(events_list)
            rel_start = max(0, offset - trimmed)
            sliced = [dict(ev) for ev in events_list[rel_start:]]
            return {
                "ok": True,
                "operation_id": clean_id,
                "done": bool(entry.get("done")),
                "events": sliced,
                "next_index": total_events,
                "total_events": total_events,
            }
