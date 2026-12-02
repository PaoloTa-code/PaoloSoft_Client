"""Modulo `core/error_location.py` dedicato al tracciamento di file, riga e carattere per errori, eccezioni e messaggi diagnostici (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

from dataclasses import dataclass
import inspect
import os
import re
import sys
import traceback
from types import FrameType, TracebackType
from typing import Any, Iterable, Optional

_PROJECT_ROOT: str = os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
_THIS_FILE_NORM: str = os.path.normcase(os.path.abspath(__file__))

# Riconosce tag di posizione già presenti come `[microservices/common/path_security.py:298:9]` o `[checkin.js:108:15]`
_LOCATION_TAG_RE = re.compile(r"\[[^\[\]\r\n:]+(?:\.[A-Za-z0-9_]+|>[A-Za-z0-9_]*):\d+:\d+\]")
_LOCATION_EXTRACT_RE = re.compile(r"\[([^\[\]\r\n:]+(?:\.[A-Za-z0-9_]+|>[A-Za-z0-9_]*)):(\d+):(\d+)\]")


@dataclass(frozen=True)
class SourceLocation:
    """Coordinate sorgente esatte di un errore, eccezione o avviso utente (`SourceLocation`).

    Attributes:
        file (str): Percorso normalizzato del file sorgente (relativo al progetto se interno).
        line (int): Numero di riga (1-based) in cui si è verificato l'errore.
        column (int): Numero di carattere/colonna (1-based) sulla riga sorgente.
        function (str): Nome della funzione o metodo contenente il punto dell'errore.
    """

    file: str
    line: int
    column: int
    function: str = ""

    def format_short(self) -> str:
        """Restituisce la coordinata compatta `file:riga:carattere` (`format_short`).

        Returns:
            str: Stringa nel formato `percorso/file.py:riga:carattere`.
        """
        return f"{self.file}:{self.line}:{self.column}"

    def format_tag(self) -> str:
        """Restituisce il tag diagnostico racchiuso tra parentesi quadre (`format_tag`).

        Returns:
            str: Stringa nel formato `[percorso/file.py:riga:carattere]`.
        """
        return f"[{self.file}:{self.line}:{self.column}]"

    def to_dict(self) -> dict[str, Any]:
        """Serializza le coordinate sorgente in un dizionario JSON-compatibile (`to_dict`).

        Returns:
            dict[str, Any]: Dizionario con chiavi `file`, `line`, `column`, `function` e `label`.
        """
        return {
            "file": self.file,
            "line": int(self.line),
            "column": int(self.column),
            "function": self.function,
            "label": self.format_short(),
        }

    @classmethod
    def from_dict(cls, data: Any) -> Optional["SourceLocation"]:
        """Ricostruisce un'istanza `SourceLocation` da un dizionario strutturato (`from_dict`).

        Args:
            data (Any): Dizionario contenente almeno `file` e `line` (e opzionalmente `column`, `function`).

        Returns:
            Optional[SourceLocation]: Istanza valida oppure `None` se i campi obbligatori mancano.
        """
        if not isinstance(data, dict):
            return None
        raw_file = str(data.get("file") or "").strip()
        if not raw_file:
            return None
        try:
            line_num = max(1, int(data.get("line") or 1))
            col_num = max(1, int(data.get("column") or 1))
        except (TypeError, ValueError):
            return None
        fn_name = str(data.get("function") or "").strip()
        return cls(file=raw_file, line=line_num, column=col_num, function=fn_name)


def normalize_source_file(filename: Optional[str]) -> str:
    """Normalizza un percorso sorgente rendendolo relativo alla root di progetto e leggibile (`normalize_source_file`).

    Evita di esporre percorsi assoluti locali del sistema operativo nei messaggi utente e uniforma
    i separatori su `/` tra Windows, Server e Client.

    Args:
        filename (Optional[str]): Percorso sorgente grezzo dal frame Python o dal traceback.

    Returns:
        str: Percorso normalizzato con separatore `/` oppure `'<unknown>'` se vuoto.
    """
    raw = str(filename or "").strip()
    if not raw:
        return "<unknown>"
    if raw.startswith("<") and raw.endswith(">"):
        return raw

    abs_norm = os.path.normcase(os.path.abspath(raw))
    abs_raw = os.path.abspath(raw)
    for root_candidate in (_PROJECT_ROOT, os.path.normcase(os.getcwd())):
        if root_candidate and (
            abs_norm == root_candidate or abs_norm.startswith(root_candidate + os.sep)
        ):
            try:
                rel = os.path.relpath(abs_raw, root_candidate)
                if not rel.startswith(".."):
                    return rel.replace("\\", "/")
            except ValueError:
                pass

    fwd = abs_raw.replace("\\", "/")
    for marker in ("/site-packages/", "/dist-packages/", "/Lib/"):
        idx = fwd.lower().rfind(marker.lower())
        if idx >= 0:
            return fwd[idx + len(marker) :]
    return os.path.basename(fwd) or raw


def _is_project_file(filename: Optional[str]) -> bool:
    """Verifica se un file sorgente appartiene al codice applicativo di PaoloSoft (`_is_project_file`).

    Esclude directory virtuali (`venv/`, `.venv/`, `site-packages/`) e file esterni di libreria.

    Args:
        filename (Optional[str]): Percorso del file sorgente da verificare.

    Returns:
        bool: `True` se il file appartiene alla codebase PaoloSoft, `False` altrimenti.
    """
    raw = str(filename or "").strip()
    if not raw or (raw.startswith("<") and raw.endswith(">")):
        return False
    abs_norm = os.path.normcase(os.path.abspath(raw))
    if not (abs_norm == _PROJECT_ROOT or abs_norm.startswith(_PROJECT_ROOT + os.sep)):
        return False
    rel_low = abs_norm[len(_PROJECT_ROOT) :].replace("\\", "/").lower()
    if any(seg in rel_low for seg in ("/venv/", "/.venv/", "/site-packages/", "/dist-packages/")):
        return False
    return True


def _normalize_skip_set(skip_files: Iterable[str]) -> set[str]:
    """Normalizza l'insieme dei file da ignorare durante l'ispezione dello stack (`_normalize_skip_set`).

    Args:
        skip_files (Iterable[str]): Percorsi file da saltare risalendo i frame.

    Returns:
        set[str]: Insieme di percorsi assoluti normalizzati (case-folded su Windows).
    """
    skipped: set[str] = {_THIS_FILE_NORM}
    for item in skip_files:
        if item:
            skipped.add(os.path.normcase(os.path.abspath(str(item))))
    return skipped


def _extract_column_from_code_lasti(code_obj: Any, lasti: int) -> int:
    """Estrae la colonna del carattere (1-based) dall'offset bytecode di un frame Python 3.11+ (`_extract_column_from_code_lasti`).

    Args:
        code_obj (Any): Oggetto `types.CodeType` del frame corrente.
        lasti (int): Indice dell'istruzione bytecode (`frame.f_lasti` o `tb.tb_lasti`).

    Returns:
        int: Numero di carattere (1-based) sulla riga, oppure `1` se non disponibile.
    """
    if code_obj is None or not hasattr(code_obj, "co_positions"):
        return 1
    try:
        instr_idx = int(lasti) // 2
        if instr_idx < 0:
            return 1
        for idx, pos in enumerate(code_obj.co_positions()):
            if idx == instr_idx:
                col_offset = pos[2]
                if col_offset is not None and col_offset >= 0:
                    return int(col_offset) + 1
                break
    except Exception:
        pass
    return 1


def extract_location_from_frame(frame: Optional[FrameType]) -> Optional[SourceLocation]:
    """Estrae file, riga e carattere (1-based) da un frame Python attivo (`extract_location_from_frame`).

    Args:
        frame (Optional[FrameType]): Frame di esecuzione Python da ispezionare.

    Returns:
        Optional[SourceLocation]: Coordinate sorgente rilevate oppure `None` se `frame` è nullo.
    """
    if frame is None:
        return None
    try:
        code_obj = frame.f_code
        filename = normalize_source_file(code_obj.co_filename)
        lineno = max(1, int(frame.f_lineno or code_obj.co_firstlineno or 1))
        col = _extract_column_from_code_lasti(code_obj, frame.f_lasti)
        fn_name = str(code_obj.co_name or "")
        return SourceLocation(file=filename, line=lineno, column=col, function=fn_name)
    except Exception:
        return None


def extract_location_from_callable(func: Any) -> Optional[SourceLocation]:
    """Estrae file, riga e carattere (1-based) della definizione di una funzione o endpoint (`extract_location_from_callable`).

    Utile ad esempio per errori di validazione Pydantic (`RequestValidationError`) prima che
    il corpo della route FastAPI inizi l'esecuzione.

    Args:
        func (Any): Funzione, metodo o callable Python (eventualmente decorato).

    Returns:
        Optional[SourceLocation]: Coordinate della definizione sorgente oppure `None`.
    """
    if func is None:
        return None
    try:
        target = inspect.unwrap(func)
        code_obj = getattr(target, "__code__", None)
        if code_obj is None:
            return None
        filename = normalize_source_file(code_obj.co_filename)
        lineno = max(1, int(code_obj.co_firstlineno or 1))
        col = 1
        try:
            lines, _start = inspect.getsourcelines(target)
            if lines:
                first_line = lines[0]
                stripped = first_line.lstrip(" \t")
                col = (len(first_line) - len(stripped)) + 1
        except Exception:
            pass
        return SourceLocation(
            file=filename,
            line=lineno,
            column=max(1, col),
            function=str(code_obj.co_name or ""),
        )
    except Exception:
        return None


def capture_caller_location(
    *,
    skip_files: Iterable[str] = (),
    prefer_project: bool = True,
) -> Optional[SourceLocation]:
    """Risale lo stack corrente per individuare file, riga e carattere del chiamante (`capture_caller_location`).

    Args:
        skip_files (Iterable[str]): File wrapper interni da saltare (oltre a `core/error_location.py`).
        prefer_project (bool): Se `True`, privilegia il primo frame applicativo PaoloSoft se presente.

    Returns:
        Optional[SourceLocation]: Coordinate sorgente del chiamante oppure `None`.
    """
    skipped = _normalize_skip_set(skip_files)
    try:
        frame: Optional[FrameType] = sys._getframe(1)
    except ValueError:
        return None

    fallback_loc: Optional[SourceLocation] = None
    try:
        while frame is not None:
            raw_file = frame.f_code.co_filename
            norm_abs = (
                os.path.normcase(os.path.abspath(raw_file))
                if raw_file and not (raw_file.startswith("<") and raw_file.endswith(">"))
                else raw_file
            )
            if norm_abs not in skipped:
                loc = extract_location_from_frame(frame)
                if loc is not None:
                    if fallback_loc is None:
                        fallback_loc = loc
                    if not prefer_project or _is_project_file(raw_file):
                        return loc
            frame = frame.f_back
    finally:
        del frame
    return fallback_loc


def extract_traceback_location(
    tb: Optional[TracebackType],
    *,
    skip_files: Iterable[str] = (),
) -> Optional[SourceLocation]:
    """Estrae file, riga e carattere esatti dal punto di origine di un traceback Python (`extract_traceback_location`).

    Privilegia il frame più profondo appartenente alla codebase PaoloSoft (saltando wrapper interni);
    se nessun frame appartiene al progetto, restituisce il frame più interno del traceback.

    Args:
        tb (Optional[TracebackType]): Oggetto traceback associato a un'eccezione.
        skip_files (Iterable[str]): Percorsi file interni aggiuntivi da ignorare.

    Returns:
        Optional[SourceLocation]: Coordinate sorgente dell'errore oppure `None`.
    """
    if tb is None:
        return None
    skipped = _normalize_skip_set(skip_files)
    try:
        summaries = traceback.extract_tb(tb)
    except Exception:
        return None
    if not summaries:
        return None

    project_loc: Optional[SourceLocation] = None
    fallback_loc: Optional[SourceLocation] = None

    for summary in summaries:
        raw_file = summary.filename or ""
        norm_abs = (
            os.path.normcase(os.path.abspath(raw_file))
            if raw_file and not (raw_file.startswith("<") and raw_file.endswith(">"))
            else raw_file
        )
        if norm_abs in skipped:
            continue
        col_raw = getattr(summary, "colno", None)
        column = (int(col_raw) + 1) if (col_raw is not None and int(col_raw) >= 0) else 1
        lineno = max(1, int(summary.lineno or 1))
        loc = SourceLocation(
            file=normalize_source_file(raw_file),
            line=lineno,
            column=column,
            function=str(summary.name or ""),
        )
        fallback_loc = loc
        if _is_project_file(raw_file):
            project_loc = loc

    return project_loc or fallback_loc


def has_source_location_tag(text: Optional[str]) -> bool:
    """Verifica se un messaggio contiene già il tag `[file:riga:carattere]` (`has_source_location_tag`).

    Args:
        text (Optional[str]): Messaggio testuale da ispezionare.

    Returns:
        bool: `True` se è già presente una coordinata sorgente formattata, `False` altrimenti.
    """
    if not text:
        return False
    return bool(_LOCATION_TAG_RE.search(str(text)))


def parse_source_location_tag(text: Optional[str]) -> Optional[SourceLocation]:
    """Estrae l'eventuale `SourceLocation` incorporato in una stringa di errore (`parse_source_location_tag`).

    Args:
        text (Optional[str]): Testo contenente un tag `[file:riga:carattere]`.

    Returns:
        Optional[SourceLocation]: Coordinate estratte oppure `None` se assenti.
    """
    if not text:
        return None
    match = _LOCATION_EXTRACT_RE.search(str(text))
    if not match:
        return None
    try:
        return SourceLocation(
            file=match.group(1),
            line=max(1, int(match.group(2))),
            column=max(1, int(match.group(3))),
        )
    except (TypeError, ValueError):
        return None


def extract_exception_location(
    exc: Optional[BaseException],
    *,
    tb: Optional[TracebackType] = None,
    skip_files: Iterable[str] = (),
) -> Optional[SourceLocation]:
    """Individua file, riga e carattere esatti in cui si è verificata un'eccezione (`extract_exception_location`).

    Ordine di priorità:
    1. Origine remota/esplicita già allegata in `exc.details["source_location"]` (es. errori propagati dal Server HTTP).
    2. Tag `[file:riga:carattere]` già presente nel messaggio dell'eccezione.
    3. Coordinate sintattiche dirette per `SyntaxError` (`filename`, `lineno`, `offset`).
    4. Frame sorgente del traceback (`tb` esplicito o `exc.__traceback__`).
    5. Coordinate catturate alla costruzione di `PaoloSoftError` (`exc.source_location`).
    6. Eccezione causa (`exc.__cause__`).

    Args:
        exc (Optional[BaseException]): Eccezione da analizzare.
        tb (Optional[TracebackType]): Traceback opzionale (es. da `sys.excepthook`).
        skip_files (Iterable[str]): File wrapper interni da saltare.

    Returns:
        Optional[SourceLocation]: Coordinate sorgente rilevate oppure `None`.
    """
    if exc is None:
        return extract_traceback_location(tb, skip_files=skip_files) if tb is not None else None

    details = getattr(exc, "details", None)
    if isinstance(details, dict):
        # Se la posizione è stata propagata da un microservizio remoto, ha priorità assoluta
        if details.get("source_location_remote") or details.get("service"):
            remote_loc = SourceLocation.from_dict(details.get("source_location"))
            if remote_loc is not None:
                return remote_loc

    # Se il testo grezzo dell'eccezione contiene già un tag (es. propagato via HTTP/RPC), preservarlo
    raw_msg = getattr(exc, "message", None)
    if isinstance(raw_msg, str):
        parsed_raw = parse_source_location_tag(raw_msg)
        if parsed_raw is not None:
            return parsed_raw

    if isinstance(exc, SyntaxError) and getattr(exc, "filename", None) and getattr(exc, "lineno", None):
        return SourceLocation(
            file=normalize_source_file(exc.filename),
            line=max(1, int(exc.lineno or 1)),
            column=max(1, int(getattr(exc, "offset", None) or 1)),
        )

    eff_tb = tb if tb is not None else getattr(exc, "__traceback__", None)
    tb_loc = extract_traceback_location(eff_tb, skip_files=skip_files)
    if tb_loc is not None:
        return tb_loc

    stored_loc = getattr(exc, "source_location", None)
    if isinstance(stored_loc, SourceLocation):
        return stored_loc
    if isinstance(details, dict):
        det_loc = SourceLocation.from_dict(details.get("source_location"))
        if det_loc is not None:
            return det_loc

    cause = getattr(exc, "__cause__", None)
    if cause is not None and cause is not exc:
        return extract_exception_location(cause, skip_files=skip_files)

    return None


def append_source_location(message: str, location: Optional[SourceLocation]) -> str:
    """Appende in modo idempotente il tag `[file:riga:carattere]` a un messaggio di errore (`append_source_location`).

    Args:
        message (str): Messaggio di errore leggibile per l'utente.
        location (Optional[SourceLocation]): Coordinate sorgente da allegare.

    Returns:
        str: Messaggio arricchito con `[file:riga:carattere]` senza duplicazioni.
    """
    clean = str(message or "").strip()
    if location is None:
        return clean
    if has_source_location_tag(clean):
        return clean
    tag = location.format_tag()
    if not clean:
        return tag
    return f"{clean} {tag}"


def format_exception_with_location(
    exc: BaseException,
    *,
    tb: Optional[TracebackType] = None,
    fallback_message: str = "",
    skip_files: Iterable[str] = (),
) -> str:
    """Formatta qualsiasi eccezione Python assicurando la presenza di `[file:riga:carattere]` (`format_exception_with_location`).

    Args:
        exc (BaseException): Istanza di eccezione catturata.
        tb (Optional[TracebackType]): Traceback opzionale se diverso da `exc.__traceback__`.
        fallback_message (str): Testo di ripiego se `str(exc)` è vuoto.
        skip_files (Iterable[str]): Percorsi file interni da escludere dal calcolo del frame.

    Returns:
        str: Messaggio completo di coordinate sorgente `[file:riga:carattere]`.
    """
    loc = extract_exception_location(exc, tb=tb, skip_files=skip_files)
    raw = str(exc).strip() or str(fallback_message or "").strip() or exc.__class__.__name__
    return append_source_location(raw, loc)


def ensure_error_message_with_location(
    message: str,
    *,
    exc: Optional[BaseException] = None,
    skip_files: Iterable[str] = (),
) -> str:
    """Garantisce che un messaggio d'errore o avviso utente riporti `[file:riga:carattere]` (`ensure_error_message_with_location`).

    Se il messaggio contiene già un tag di posizione lo lascia invariato; altrimenti ricava la posizione
    dall'eccezione esplicita `exc`, dall'eccezione attiva in `sys.exc_info()` oppure dal chiamante nello stack.

    Args:
        message (str): Testo dell'errore o dell'avviso da restituire all'utente.
        exc (Optional[BaseException]): Eccezione associata, se disponibile.
        skip_files (Iterable[str]): File wrapper da saltare nella ricerca del chiamante.

    Returns:
        str: Messaggio garantito con suffisso `[file:riga:carattere]`.
    """
    clean = str(message or "").strip()
    if has_source_location_tag(clean):
        return clean
    active_exc = exc
    active_tb: Optional[TracebackType] = None
    if active_exc is None:
        _etype, current_exc, current_tb = sys.exc_info()
        if current_exc is not None:
            active_exc = current_exc
            active_tb = current_tb
    loc = (
        extract_exception_location(active_exc, tb=active_tb, skip_files=skip_files)
        if active_exc is not None
        else None
    )
    if loc is None:
        loc = capture_caller_location(skip_files=skip_files)
    return append_source_location(clean, loc)


__all__ = [
    "SourceLocation",
    "append_source_location",
    "capture_caller_location",
    "ensure_error_message_with_location",
    "extract_exception_location",
    "extract_location_from_callable",
    "extract_location_from_frame",
    "extract_traceback_location",
    "format_exception_with_location",
    "has_source_location_tag",
    "normalize_source_file",
    "parse_source_location_tag",
]
