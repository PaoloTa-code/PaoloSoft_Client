"""Modulo `ui/shell/async_runner.py` dedicato a asincrono esecutore (della shell principale PyQt6)."""
from __future__ import annotations

import atexit
import logging
import threading
import weakref
from typing import Any, Callable, Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from core.error_location import (
    append_source_location,
    extract_exception_location,
    format_exception_with_location,
)

logger = logging.getLogger(__name__)


def _enrich_error_fallback_result(result: Any, exc: BaseException) -> Any:
    """Garantisce che il valore restituito da `error_fallback` contenga `[file:riga:carattere]` dell'eccezione (`_enrich_error_fallback_result`).

    Args:
        result (Any): Risultato restituito dal callback `error_fallback(exc)`.
        exc (BaseException): Eccezione catturata nel thread worker.

    Returns:
        Any: Risultato arricchito con le coordinate sorgente dell'eccezione.
    """
    loc = extract_exception_location(exc, skip_files=(__file__,))
    if loc is None or result is None:
        return result
    if isinstance(result, dict):
        enriched = dict(result)
        is_err = (
            enriched.get("ok") is False
            or str(enriched.get("status") or "").upper() == "ERROR"
            or bool(enriched.get("error_message"))
            or bool(enriched.get("error"))
        )
        if is_err:
            for key in ("error_message", "error", "message", "summary"):
                val = enriched.get(key)
                if isinstance(val, str) and val.strip():
                    enriched[key] = append_source_location(val, loc)
            enriched.setdefault("source_location", loc.to_dict())
        return enriched
    if isinstance(result, tuple) and len(result) >= 2 and result[0] is False and isinstance(result[1], str):
        return (False, append_source_location(result[1], loc), *result[2:])
    for attr in ("error_message", "error", "message"):
        val = getattr(result, attr, None)
        if isinstance(val, str) and val.strip():
            if attr == "message" and getattr(result, "success", False) is True:
                continue
            new_val = append_source_location(val, loc)
            if new_val != val:
                try:
                    object.__setattr__(result, attr, new_val)
                except Exception:
                    pass
    return result

_ACTIVE_TASKS_LOCK = threading.Lock()
_ACTIVE_TASKS: set["BackgroundTask"] = set()
_ATEXIT_REGISTERED = False


def shutdown_all_background_tasks(timeout_ms: int = 1500) -> None:
    """Esegue l'operazione di arresto tutti gli elementi in background task schedulati (`shutdown_all_background_tasks`) (della shell principale PyQt6).

    Args:
        timeout_ms (int): Tempo massimo di attesa espresso in millisecondi.
    """
    with _ACTIVE_TASKS_LOCK:
        tasks = list(_ACTIVE_TASKS)
    for worker in tasks:
        try:
            stop_background_task(worker, timeout_ms=timeout_ms, block=True)
        except Exception:
            pass


def _ensure_atexit_hook() -> None:
    """Verifica e valida atexit hook (`_ensure_atexit_hook`) (della shell principale PyQt6)."""
    global _ATEXIT_REGISTERED
    if not _ATEXIT_REGISTERED:
        _ATEXIT_REGISTERED = True
        atexit.register(shutdown_all_background_tasks)


class BackgroundTask(QThread):
    """Classe `BackgroundTask` che rappresenta e gestisce in background task asincrono / schedulato (della shell principale PyQt6).

    Attributes:
        step_progress: Parametro relativo a passo avanzamento (`step_progress`).
        progress: Parametro relativo a avanzamento (`progress`).
        result_ready: Parametro relativo a risultato prontezza operativa (/ready) (`result_ready`).
        error: Parametro relativo a errore (`error`).
        _task_fn: Funzione callable o callback per task asincrono / schedulato funzione (`_task_fn`).
        _args: Parametro relativo a argomenti (`_args`).
        _kwargs: Parametro relativo a argomenti nominali (`_kwargs`).
        _pass_progress_cb: Funzione callable o callback per pass avanzamento callback (`_pass_progress_cb`).
        _pass_status_cb: Funzione callable o callback per pass stato callback (`_pass_status_cb`).
        _pass_cancel_event: Parametro relativo a pass annullamento evento (`_pass_cancel_event`).
        _error_fallback: Parametro relativo a errore fallback (`_error_fallback`).
        _initial_progress: Parametro relativo a iniziale avanzamento (`_initial_progress`).
    """

    step_progress = pyqtSignal(int, int, str)
    progress = pyqtSignal(str)
    result_ready = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(
        self,
        task_fn: Callable[..., Any],
        *args: Any,
        pass_progress_cb: bool = False,
        pass_status_cb: bool = False,
        pass_cancel_event: bool = False,
        error_fallback: Optional[Callable[[Exception], Any]] = None,
        initial_progress: Optional[str] = None,
        initial_step: Optional[tuple[int, int, str]] = None,
        parent=None,
        **kwargs: Any,
    ) -> None:
        # Never parent QThread directly onto transient dialogs/widgets so closing a window cannot
        # trigger `QThread: Destroyed while thread is still running`.
        """Inizializza una nuova istanza di `BackgroundTask` configurando lo stato interno e le dipendenze.

        Args:
            task_fn (Callable[..., Any]): Funzione di lavoro da eseguire nel thread secondario.
            *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
            pass_progress_cb (bool): Funzione callable o callback per pass avanzamento callback (`pass_progress_cb`).
            pass_status_cb (bool): Funzione callable o callback per pass stato callback (`pass_status_cb`).
            pass_cancel_event (bool): Parametro relativo a pass annullamento evento (`pass_cancel_event`).
            error_fallback (Optional[Callable[[Exception], Any]]): Parametro relativo a errore fallback (`error_fallback`).
            initial_progress (Optional[str]): Parametro relativo a iniziale avanzamento (`initial_progress`).
            initial_step (Optional[tuple[int, int, str]]): Parametro relativo a iniziale passo (`initial_step`).
            parent: Widget o finestra PyQt6 genitore nella gerarchia dell'interfaccia grafica.
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.
        """
        super().__init__(None)
        _ensure_atexit_hook()
        self._task_fn = task_fn
        self._args = args
        self._kwargs = kwargs
        self._pass_progress_cb = pass_progress_cb
        self._pass_status_cb = pass_status_cb
        self._pass_cancel_event = pass_cancel_event
        self._error_fallback = error_fallback
        self._initial_progress = initial_progress
        self._initial_step = initial_step
        self._cancel_event = threading.Event()
        self._emit_lock = threading.Lock()
        self._owner_alive = True
        self._owner_ref = weakref.ref(parent) if parent is not None else None

        if parent is not None and hasattr(parent, "destroyed"):
            try:
                parent.destroyed.connect(self._on_owner_destroyed)
            except Exception:
                pass

        with _ACTIVE_TASKS_LOCK:
            _ACTIVE_TASKS.add(self)
        self.finished.connect(self._on_thread_finished)

    def _on_owner_destroyed(self, *_args: Any) -> None:
        """Gestisce l'evento o il callback relativo a proprietario destroyed (`_on_owner_destroyed`) di `BackgroundTask`.

        Args:
            *_args (Any): Parametro relativo a argomenti (`_args`).
        """
        with self._emit_lock:
            self._owner_alive = False
        self.cancel()

    def _on_thread_finished(self) -> None:
        """Gestisce l'evento o il callback relativo a thread completato (`_on_thread_finished`) di `BackgroundTask`.
        """
        with _ACTIVE_TASKS_LOCK:
            _ACTIVE_TASKS.discard(self)
        try:
            self.deleteLater()
        except Exception:
            pass

    def _should_emit(self) -> bool:
        """Verifica la condizione relativa a emissione segnale (`_should_emit`) di `BackgroundTask`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        with self._emit_lock:
            if not self._owner_alive:
                return False
            if self._owner_ref is not None and self._owner_ref() is None:
                self._owner_alive = False
                return False
            return True

    def cancel(self) -> None:
        """Esegue l'operazione di annullamento (`cancel`) di `BackgroundTask`."""
        self._cancel_event.set()
        self.requestInterruption()

    @property
    def is_cancelled(self) -> bool:
        """Verifica la condizione relativa a cancelled (`is_cancelled`) di `BackgroundTask`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self._cancel_event.is_set()

    def emit_progress(self, message: str) -> None:
        """Invia o notifica avanzamento (`emit_progress`) di `BackgroundTask`.

        Args:
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        """
        if self._should_emit() and not self._cancel_event.is_set():
            self.progress.emit(message)

    def emit_step(self, step: int, total: int, message: str) -> None:
        """Invia o notifica passo (`emit_step`) di `BackgroundTask`.

        Args:
            step (int): Indice numerico del passo corrente nell'operazione multi-step.
            total (int): Numero totale di passi previsti per l'operazione.
            message (str): Testo del messaggio o descrizione dettagliata dell'evento/errore.
        """
        if self._should_emit() and not self._cancel_event.is_set():
            self.step_progress.emit(step, total, message)
            self.progress.emit(message)

    def run(self) -> None:
        """Esegue l'operazione di esecuzione (`run`) di `BackgroundTask`."""
        try:
            if self._initial_step is not None:
                step, total, msg = self._initial_step
                self.emit_step(step, total, msg)
            elif self._initial_progress:
                self.emit_progress(self._initial_progress)

            kwargs = dict(self._kwargs)
            if self._pass_progress_cb:
                kwargs["progress_cb"] = self.emit_step
            if self._pass_status_cb:
                kwargs["status_cb"] = self.emit_progress
            if self._pass_cancel_event:
                kwargs["cancel_event"] = self._cancel_event

            result = self._task_fn(*self._args, **kwargs)
            if self._should_emit() and not self._cancel_event.is_set():
                self.result_ready.emit(result)
        except Exception as exc:
            formatted_err = format_exception_with_location(exc, skip_files=(__file__,))
            logger.exception("Unhandled error in BackgroundTask: %s", formatted_err)
            if not self._should_emit() or self._cancel_event.is_set():
                return
            if self._error_fallback is not None:
                try:
                    fallback_result = self._error_fallback(exc)
                    if self._should_emit() and not self._cancel_event.is_set():
                        self.result_ready.emit(_enrich_error_fallback_result(fallback_result, exc))
                    return
                except Exception:
                    logger.exception("Errore durante l'esecuzione di error_fallback in BackgroundTask")
            if self._should_emit() and not self._cancel_event.is_set():
                self.error.emit(formatted_err)


def stop_background_task(
    worker: Optional[BackgroundTask],
    timeout_ms: int = 2500,
    *,
    block: bool = False,
) -> None:
    """Chiude, arresta o rilascia un `BackgroundTask` disconnettendo i segnali senza bloccare il thread UI di default (`stop_background_task`).

    Il worker rimane tracciato in `_ACTIVE_TASKS` fino al segnale `finished`, evitando la distruzione
    prematura del `QThread` in esecuzione senza congelare la UI durante la chiusura delle finestre.

    Args:
        worker (Optional[BackgroundTask]): Thread worker da arrestare.
        timeout_ms (int): Tempo massimo di attesa in millisecondi quando `block=True`.
        block (bool): Se `True`, attende la terminazione del thread fino a `timeout_ms`
            (usato alla chiusura dell'applicazione in `shutdown_all_background_tasks`).
    """
    if worker is None:
        return None
    try:
        if hasattr(worker, "cancel"):
            worker.cancel()
    except Exception:
        pass
    for sig_name in ("result_ready", "step_progress", "progress", "error"):
        try:
            sig = getattr(worker, sig_name, None)
            if sig is not None:
                sig.disconnect()
        except Exception:
            pass
    try:
        if worker.isRunning():
            worker.quit()
            if block:
                worker.wait(timeout_ms)
    except RuntimeError:
        pass
    return None


class TaskManager(QObject):
    """Coordinatore operativo `TaskManager` responsabile di task asincrono / schedulato gestore (della shell principale PyQt6).

    Attributes:
        _owner: Parametro relativo a proprietario (`_owner`).
        _tasks (dict[str, BackgroundTask]): Parametro relativo a task schedulati (`_tasks`).
        _disposed: Parametro relativo a disposed (`_disposed`).
    """

    def __init__(self, owner: Optional[QObject] = None) -> None:
        """Inizializza una nuova istanza di `TaskManager` configurando lo stato interno e le dipendenze.

        Args:
            owner (Optional[QObject]): Oggetto proprietario responsabile del ciclo di vita del componente o del task.
        """
        super().__init__(owner)
        self._owner = owner
        self._tasks: dict[str, BackgroundTask] = {}
        self._disposed = False
        if owner is not None and hasattr(owner, "destroyed"):
            try:
                owner.destroyed.connect(self._on_owner_destroyed)
            except Exception:
                pass

    def _on_owner_destroyed(self, *_args: Any) -> None:
        """Gestisce l'evento o il callback relativo a proprietario destroyed (`_on_owner_destroyed`) di `TaskManager`.

        Args:
            *_args (Any): Parametro relativo a argomenti (`_args`).
        """
        self._disposed = True
        self.shutdown(timeout_ms=1500)

    def is_running(self, key: Optional[str] = None) -> bool:
        """Verifica la condizione relativa a in esecuzione (`is_running`) di `TaskManager`.

        Args:
            key (Optional[str]): Chiave identificativa del parametro, della sezione o dell'elemento.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if key is not None:
            w = self._tasks.get(key)
            return w is not None and bool(getattr(w, "isRunning", lambda: False)())
        return any(bool(getattr(w, "isRunning", lambda: False)()) for w in self._tasks.values())

    def start(
        self,
        key: str,
        task_fn: Callable[..., Any],
        *args: Any,
        on_result: Optional[Callable[[Any], None]] = None,
        on_step_progress: Optional[Callable[[int, int, str], None]] = None,
        on_progress: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
        replace_existing: bool = True,
        **kwargs: Any,
    ) -> BackgroundTask:
        """Esegue l'operazione di avvio (`start`) di `TaskManager`.

        Args:
            key (str): Chiave identificativa del parametro, della sezione o dell'elemento.
            task_fn (Callable[..., Any]): Funzione di lavoro da eseguire nel thread secondario.
            *args (Any): Argomenti posizionali variabili inoltrati al chiamante o al costruttore base.
            on_result (Optional[Callable[[Any], None]]): Parametro relativo a su risultato (`on_result`).
            on_step_progress (Optional[Callable[[int, int, str], None]]): Parametro relativo a su passo avanzamento (`on_step_progress`).
            on_progress (Optional[Callable[[str], None]]): Parametro relativo a su avanzamento (`on_progress`).
            on_error (Optional[Callable[[str], None]]): Parametro relativo a su errore (`on_error`).
            replace_existing (bool): Parametro relativo a sostituzione esistente (`replace_existing`).
            **kwargs (Any): Parametri nominali opzionali aggiuntivi.

        Returns:
            BackgroundTask: Istanza di `BackgroundTask` risultante dall'esecuzione.
        """
        if replace_existing and key in self._tasks:
            self.stop(key)

        worker = BackgroundTask(task_fn, *args, parent=self._owner, **kwargs)
        if on_step_progress is not None:
            worker.step_progress.connect(on_step_progress)
        if on_progress is not None:
            worker.progress.connect(on_progress)

        def _cleanup_ref() -> None:
            """Rimuove o azzera riferimento (`_cleanup_ref`) di `TaskManager`."""
            if self._tasks.get(key) is worker:
                self._tasks.pop(key, None)

        if on_result is not None:
            worker.result_ready.connect(lambda res: (not self._disposed) and on_result(res))
        if on_error is not None:
            worker.error.connect(lambda err: (not self._disposed) and on_error(err))
        worker.finished.connect(_cleanup_ref)
        self._tasks[key] = worker
        worker.start()
        return worker

    def stop(self, key: str, timeout_ms: int = 2500, *, block: bool = False) -> None:
        """Arresta e rimuove il task identificato da `key` (`stop`).

        Args:
            key (str): Chiave identificativa del task gestito.
            timeout_ms (int): Tempo massimo di attesa espresso in millisecondi (solo se `block=True`).
            block (bool): Se `True`, attende in modo sincrono il termine del worker.
        """
        worker = self._tasks.pop(key, None)
        stop_background_task(worker, timeout_ms=timeout_ms, block=block)

    def shutdown(self, timeout_ms: int = 2500, *, block: bool = False) -> None:
        """Dismette tutti i task attivi nel gestore senza bloccare il thread UI di default (`shutdown`).

        Args:
            timeout_ms (int): Tempo massimo di attesa espresso in millisecondi (solo se `block=True`).
            block (bool): Se `True`, attende in modo sincrono il termine di ciascun worker.
        """
        self._disposed = True
        for key in list(self._tasks.keys()):
            self.stop(key, timeout_ms=timeout_ms, block=block)
