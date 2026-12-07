"""Modulo `features/breakfast/weekly_excel/locks.py` dedicato a lock di concorrenza (del modulo Report Colazioni)."""
from __future__ import annotations
from core.exceptions import ExcelFileLockError

import contextlib
import ctypes
import getpass
import json
import logging
import os
import re
import socket
import sys
import time
import uuid
from typing import Any, Optional

logger = logging.getLogger(__name__)

LOCK_STALE_SECONDS = 60


def _facade_cls():
    """Esegue l'operazione di facciata cls (`_facade_cls`) (del modulo Report Colazioni).

    Returns:
        Istanza di `Any` risultante dall'esecuzione.
    """
    mod = sys.modules.get("features.breakfast.excel_manager")
    if mod is not None:
        return getattr(mod, "BreakfastWeeklyExcelManager", None)
    return None


def ensure_excel_parent_dir(file_path: str) -> tuple[bool, str]:
    """Verifica l'accessibilità o crea la cartella padre del file Excel gestendo in sicurezza i percorsi UNC (`ensure_excel_parent_dir`).

    Evita chiamate superflue a `os.makedirs` su cartelle di rete già esistenti (prevenendo errori
    `[WinError 5]` sulla radice `\\\\host\\share\\`) e traduce eventuali `PermissionError`/`OSError`
    in un messaggio diagnostico chiaro per l'operatore.

    Args:
        file_path (str): Percorso locale o di rete UNC (`\\\\host\\share\\...`) del file Excel.

    Returns:
        tuple[bool, str]: `(True, "")` se la cartella è accessibile o creata, altrimenti `(False, messaggio)`.
    """
    clean = (file_path or "").strip()
    if not clean:
        return False, "Nessun percorso file Excel (.xlsx) specificato nelle impostazioni."
    dir_name = os.path.dirname(os.path.abspath(clean))
    if not dir_name:
        return True, ""
    if os.path.isdir(dir_name):
        return True, ""
    is_unc = clean.startswith("\\\\") or dir_name.startswith("\\\\")
    try:
        os.makedirs(dir_name, exist_ok=True)
        return True, ""
    except PermissionError as exc:
        if is_unc:
            return (
                False,
                f"Accesso negato alla cartella di rete '{dir_name}' ({exc}). "
                "Verifica che il Server PaoloSoft giri con un utente Windows autorizzato ad accedere "
                "alla condivisione di rete (non NT AUTHORITY\\SYSTEM) e che il PC remoto sia acceso.",
            )
        return False, f"Accesso negato alla cartella '{dir_name}': {exc}."
    except OSError as exc:
        if is_unc:
            return (
                False,
                f"Cartella di rete '{dir_name}' non raggiungibile ({exc}). "
                "Verifica che il PC remoto sia acceso e raggiungibile in rete locale.",
            )
        return False, f"Impossibile accedere o creare la cartella '{dir_name}': {exc}."


def extract_office_lock_owner(lock_path: str) -> str:
    """Analizza ed estrae Microsoft Office / Excel lock di concorrenza proprietario (`extract_office_lock_owner`) (del modulo Report Colazioni).

    Args:
        lock_path (str): Percorso sul filesystem per lock di concorrenza percorso (`lock_path`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    try:
        name = os.path.basename(lock_path)
        if name.startswith(".~lock."):
            with open(lock_path, "r", encoding="utf-8", errors="ignore") as f:
                txt = f.read(512).strip()
            return txt.split(",")[0].strip()

        with open(lock_path, "rb") as f:
            raw = f.read(512)
        if len(raw) >= 2 and 1 <= raw[0] <= 64 and 1 + raw[0] <= len(raw):
            cand = raw[1 : 1 + raw[0]]
            if all(32 <= b < 127 for b in cand):
                decoded = cand.decode("ascii", errors="ignore").strip()
                if decoded:
                    return decoded
        m = re.search(rb"[A-Za-z0-9_.\- ]{2,40}", raw)
        if m:
            return m.group(0).decode("ascii", errors="ignore").strip()
    except Exception:
        pass
    return ""


def diagnose_windows_write_error(target_path: str) -> tuple[Optional[int], bool]:
    """Esegue l'operazione di diagnose Windows scrittura errore (`diagnose_windows_write_error`) (del modulo Report Colazioni).

    Args:
        target_path (str): Percorso sul filesystem per destinazione / target percorso (`target_path`).

    Returns:
        tuple[Optional[int], bool]: Collezione degli elementi estratti o elaborati.
    """
    if os.name != "nt":
        return None, False
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetFileAttributesW.argtypes = [ctypes.c_wchar_p]
        k32.GetFileAttributesW.restype = ctypes.c_uint32
        k32.CreateFileW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_uint32,
            ctypes.c_void_p,
        ]
        k32.CreateFileW.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.restype = ctypes.c_int

        attrs = int(k32.GetFileAttributesW(target_path))
        is_readonly = bool(attrs != 0xFFFFFFFF and (attrs & 0x1))

        invalid_handle = ctypes.c_void_p(-1).value
        handle = k32.CreateFileW(target_path, 0xC0000000, 3, None, 3, 0x80, None)
        if handle not in (None, invalid_handle, -1):
            k32.CloseHandle(handle)
            return 0, is_readonly
        err = int(ctypes.get_last_error() or 0)
        return err, is_readonly
    except Exception:
        return None, False


def probe_os_write_access(
    target_path: str,
    retries: int = 2,
    retry_delay: float = 0.12,
    diag_fn=None,
) -> tuple[bool, Optional[int], Optional[int], bool]:
    """Esegue l'operazione di sonda di verifica sistema operativo scrittura access (`probe_os_write_access`) (del modulo Report Colazioni).

    Args:
        target_path (str): Percorso sul filesystem per destinazione / target percorso (`target_path`).
        retries (int): Parametro relativo a nuovi tentativi (`retries`).
        retry_delay (float): Parametro relativo a nuovo tentativo ritardo (`retry_delay`).
        diag_fn: Funzione callable o callback per diag funzione (`diag_fn`).

    Returns:
        tuple[bool, Optional[int], Optional[int], bool]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    diag = diag_fn or diagnose_windows_write_error
    last_winerr: Optional[int] = None
    last_errno: Optional[int] = None
    last_readonly = False

    for attempt in range(max(1, int(retries) + 1)):
        try:
            with open(target_path, "r+b"):
                return True, None, None, False
        except (PermissionError, OSError) as exc:
            last_errno = getattr(exc, "errno", None)
            winerr, is_ro = diag(target_path)
            last_winerr = winerr if winerr not in (None, 0) else getattr(exc, "winerror", None)
            last_readonly = is_ro

            is_sharing = last_winerr in (32, 33) or (
                last_winerr is None and isinstance(exc, PermissionError) and not is_ro
            )
            if is_sharing and attempt < retries:
                time.sleep(retry_delay)
                continue
            return False, last_winerr, last_errno, last_readonly

    return False, last_winerr, last_errno, last_readonly


def remove_orphan_office_lock(file_path: str, lock_path: str, probe_fn=None) -> bool:
    """Rimuove o azzera orfano Microsoft Office / Excel lock di concorrenza (`remove_orphan_office_lock`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        lock_path (str): Percorso sul filesystem per lock di concorrenza percorso (`lock_path`).
        probe_fn: Funzione callable o callback per sonda di verifica funzione (`probe_fn`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if not lock_path or not os.path.isfile(lock_path):
        return False
    base = os.path.basename(lock_path)
    if not (base.startswith("~$") or base.startswith(".~lock.")):
        return False
    facade = _facade_cls()
    probe = probe_fn or (
        getattr(facade, "_probe_os_write_access", probe_os_write_access)
        if facade is not None
        else probe_os_write_access
    )
    clean_path = os.path.normpath(file_path.strip()) if file_path else ""
    if clean_path and os.path.isfile(clean_path) and os.path.getsize(clean_path) > 0:
        ok_target, *_ = probe(clean_path, retries=0)
        if not ok_target:
            return False
    ok_lock, *_ = probe(lock_path, retries=0)
    if not ok_lock:
        return False
    try:
        os.remove(lock_path)
        logger.info("Removed unlocked orphan Office lock file: %s", lock_path)
        return True
    except OSError as exc:
        logger.warning("Could not remove orphan Office lock file %s: %s", lock_path, exc)
        return False


def check_excel_file_status(
    file_path: str,
    ignore_own_lock: bool = False,
    require_write: bool = True,
    ignore_orphan_office_locks: bool = False,
    *,
    cls=None,
) -> dict[str, Any]:
    """Verifica e valida Excel file stato (`check_excel_file_status`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        ignore_own_lock (bool): Parametro relativo a esclusione own lock di concorrenza (`ignore_own_lock`).
        require_write (bool): Parametro relativo a richiesta scrittura (`require_write`).
        ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
        cls: Parametro relativo a cls (`cls`).

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    owner_fn = cls._extract_office_lock_owner if cls is not None else extract_office_lock_owner
    probe_fn = cls._probe_os_write_access if cls is not None else probe_os_write_access

    if not (file_path or "").strip():
        return {
            "available": False,
            "reason": "Nessun percorso file Excel (.xlsx) specificato nelle impostazioni.",
            "lock_kind": "invalid_path",
            "orphan_lock_path": None,
            "owner": "",
        }

    clean_path = os.path.normpath(file_path.strip())
    base_name = os.path.basename(clean_path)
    dir_name = os.path.dirname(os.path.abspath(clean_path))

    sidecar = f"{clean_path}.lock"
    if os.path.isfile(sidecar):
        try:
            with open(sidecar, "r", encoding="utf-8") as f:
                lock_data = json.load(f)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            logger.warning("Corrupt sidecar lock file %s: %s", sidecar, exc)
            lock_data = {}

        try:
            ts = float(lock_data.get("ts") or os.path.getmtime(sidecar))
        except (OSError, TypeError, ValueError):
            ts = 0.0
        age = time.time() - ts
        # Allow up to 5 minutes of negative clock skew across SMB LAN workstations before treating as corrupt
        if -300.0 <= age < LOCK_STALE_SECONDS:
            is_mine = (
                ignore_own_lock
                and lock_data.get("pid") == os.getpid()
                and lock_data.get("hostname") == socket.gethostname()
            )
            if not is_mine:
                host = lock_data.get("hostname") or "altra postazione"
                user = lock_data.get("username") or ""
                who = f"{host} ({user})" if user else host
                msg = (
                    f"Il file '{base_name}' è attualmente in uso da un'altra postazione PaoloSoft ({who}). "
                    "Attendi qualche secondo e premi Riprova."
                )
                logger.warning("Excel pre-flight blocked by sidecar lock %s: %s", sidecar, who)
                return {
                    "available": False,
                    "reason": msg,
                    "lock_kind": "sidecar",
                    "orphan_lock_path": None,
                    "owner": who,
                }
        else:
            try:
                os.remove(sidecar)
            except OSError:
                pass

    target_exists = os.path.isfile(clean_path) and os.path.getsize(clean_path) > 0
    target_ok = True
    target_winerr: Optional[int] = None
    target_errno: Optional[int] = None
    target_readonly = False
    if target_exists:
        target_ok, target_winerr, target_errno, target_readonly = probe_fn(clean_path, retries=0)

    if dir_name and os.path.isdir(dir_name):
        office_locks = [
            os.path.join(dir_name, f"~${base_name}"),
            os.path.join(dir_name, f".~lock.{base_name}#"),
        ]
        for lock_candidate in office_locks:
            if not os.path.isfile(lock_candidate):
                continue
            owner = owner_fn(lock_candidate)
            owner_note = f" da '{owner}'" if owner else ""
            lock_name = os.path.basename(lock_candidate)
            lock_ok, lock_winerr, *_ = probe_fn(lock_candidate, retries=0)

            target_sharing_locked = (not target_ok) and (
                target_winerr in (32, 33) or (target_winerr is None and not target_readonly)
            )
            lockfile_sharing_locked = (not lock_ok) and (
                lock_winerr in (32, 33) or lock_winerr is None
            )

            if target_sharing_locked or lockfile_sharing_locked:
                msg = (
                    f"Il file Excel '{base_name}' risulta attualmente aperto in Excel{owner_note}. "
                    "Chiudi il file in Excel e premi Riprova."
                )
                logger.warning(
                    "Excel pre-flight blocked by active Office lock %s (target_ok=%s winerr=%s, lock_ok=%s winerr=%s)",
                    lock_candidate,
                    target_ok,
                    target_winerr,
                    lock_ok,
                    lock_winerr,
                )
                return {
                    "available": False,
                    "reason": msg,
                    "lock_kind": "office_active",
                    "orphan_lock_path": None,
                    "owner": owner,
                }

            if not ignore_orphan_office_locks and target_ok:
                msg = (
                    f"Trovato il file di blocco Excel '{lock_name}'{owner_note}, ma '{base_name}' "
                    "non risulta bloccato dal sistema (possibile residuo di chiusura anomala o caduta di rete). "
                    "Se nessuno sta modificando il file in Excel, puoi ignorare questo blocco e procedere."
                )
                logger.warning("Detected unlocked suspected orphan Office lock file: %s", lock_candidate)
                return {
                    "available": False,
                    "reason": msg,
                    "lock_kind": "office_orphan_suspect",
                    "orphan_lock_path": lock_candidate,
                    "owner": owner,
                }

    if target_exists and not target_ok:
        is_first_sharing = target_winerr in (32, 33) or (
            target_winerr is None and not target_readonly
        )
        if is_first_sharing:
            target_ok, target_winerr, target_errno, target_readonly = probe_fn(
                clean_path, retries=2, retry_delay=0.15
            )

        if not target_ok:
            if target_winerr == 5 or target_readonly:
                if not require_write:
                    return {
                        "available": True,
                        "reason": "",
                        "lock_kind": "none",
                        "orphan_lock_path": None,
                        "owner": "",
                    }
                msg = (
                    f"Accesso in scrittura negato per '{base_name}' (file in sola lettura o permessi "
                    "della cartella di rete insufficienti). Verifica gli attributi del file e i permessi di scrittura."
                )
                logger.warning(
                    "Excel pre-flight permission denied (path=%s winerr=%s errno=%s readonly=%s)",
                    clean_path,
                    target_winerr,
                    target_errno,
                    target_readonly,
                )
                return {
                    "available": False,
                    "reason": msg,
                    "lock_kind": "permission",
                    "orphan_lock_path": None,
                    "owner": "",
                }

            if target_winerr in (53, 55, 64, 65, 67, 121, 1231, 1232):
                msg = (
                    f"Cartella di rete temporaneamente non raggiungibile per '{base_name}' "
                    f"(codice errore Windows {target_winerr}). Verifica la connessione e premi Riprova."
                )
                logger.warning(
                    "Excel pre-flight network error (path=%s winerr=%s errno=%s)",
                    clean_path,
                    target_winerr,
                    target_errno,
                )
                return {
                    "available": False,
                    "reason": msg,
                    "lock_kind": "network",
                    "orphan_lock_path": None,
                    "owner": "",
                }

            err_detail = f" (codice Windows {target_winerr})" if target_winerr else ""
            msg = (
                f"Impossibile accedere al file '{base_name}': il file risulta attualmente aperto o bloccato "
                f"da un'altra postazione/programma{err_detail}. Chiudi il file in Excel o nell'anteprima di Esplora File e premi Riprova."
            )
            logger.warning(
                "Excel pre-flight sharing violation (path=%s winerr=%s errno=%s)",
                clean_path,
                target_winerr,
                target_errno,
            )
            return {
                "available": False,
                "reason": msg,
                "lock_kind": "os_sharing",
                "orphan_lock_path": None,
                "owner": "",
            }

    return {
        "available": True,
        "reason": "",
        "lock_kind": "none",
        "orphan_lock_path": None,
        "owner": "",
    }


def check_excel_file_available(
    file_path: str,
    ignore_own_lock: bool = False,
    require_write: bool = True,
    ignore_orphan_office_locks: bool = False,
    *,
    cls=None,
) -> tuple[bool, str]:
    """Verifica e valida Excel file disponibili (`check_excel_file_available`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        ignore_own_lock (bool): Parametro relativo a esclusione own lock di concorrenza (`ignore_own_lock`).
        require_write (bool): Parametro relativo a richiesta scrittura (`require_write`).
        ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
        cls: Parametro relativo a cls (`cls`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    if cls is not None:
        status = cls.check_excel_file_status(
            file_path,
            ignore_own_lock=ignore_own_lock,
            require_write=require_write,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
        )
    else:
        status = check_excel_file_status(
            file_path,
            ignore_own_lock=ignore_own_lock,
            require_write=require_write,
            ignore_orphan_office_locks=ignore_orphan_office_locks,
        )
    return bool(status["available"]), str(status["reason"])


@contextlib.contextmanager
def file_operation_lock(file_path: str, ignore_orphan_office_locks: bool = False, *, cls=None):
    """Esegue l'operazione di file operazione lock di concorrenza (`file_operation_lock`) (del modulo Report Colazioni).

    Args:
        file_path (str): Percorso locale del file sul filesystem.
        ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
        cls: Parametro relativo a cls (`cls`).

    Yields:
        Valore o risorsa prodotta iterativamente dal generatore/context manager.

    Raises:
        ExcelFileLockError: Se si verifica una condizione di errore gestita da `ExcelFileLockError`.
    """
    avail_fn = cls.check_excel_file_available if cls is not None else check_excel_file_available
    clean_path = os.path.normpath(file_path.strip())
    ok, msg = avail_fn(clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks)
    if not ok:
        raise ExcelFileLockError(msg)

    ok_dir, dir_err = ensure_excel_parent_dir(clean_path)
    if not ok_dir:
        raise ExcelFileLockError(dir_err)

    sidecar = f"{clean_path}.lock"
    payload = {
        "hostname": socket.gethostname(),
        "username": getpass.getuser(),
        "pid": os.getpid(),
        "ts": time.time(),
    }
    acquired = False
    for _attempt in range(3):
        try:
            with open(sidecar, "x", encoding="utf-8") as f:
                json.dump(payload, f)
            acquired = True
            break
        except FileExistsError:
            ok2, msg2 = avail_fn(
                clean_path, ignore_orphan_office_locks=ignore_orphan_office_locks
            )
            if not ok2:
                raise ExcelFileLockError(msg2)
            try:
                os.remove(sidecar)
            except FileNotFoundError:
                pass
            except OSError as rm_exc:
                raise ExcelFileLockError(
                    f"Impossibile rimuovere il lock scaduto '{os.path.basename(sidecar)}': {rm_exc}"
                ) from rm_exc
        except (PermissionError, OSError) as io_exc:
            raise ExcelFileLockError(
                f"Accesso negato in scrittura nella cartella di '{os.path.basename(clean_path)}': {io_exc}"
            ) from io_exc

    if not acquired:
        raise ExcelFileLockError(
            f"Il file '{os.path.basename(clean_path)}' è attualmente bloccato da un'altra operazione."
        )

    try:
        yield
    finally:
        try:
            if os.path.isfile(sidecar):
                with open(sidecar, "r", encoding="utf-8") as f:
                    cur = json.load(f)
                if (
                    isinstance(cur, dict)
                    and cur.get("pid") == os.getpid()
                    and cur.get("hostname") == socket.gethostname()
                ):
                    os.remove(sidecar)
        except Exception as exc:
            logger.debug("Ignoring sidecar lock release issue for %s: %s", sidecar, exc)


def atomic_save_workbook(
    wb: Any,
    file_path: str,
    ignore_orphan_office_locks: bool = False,
    *,
    cls=None,
) -> tuple[bool, str]:
    """Esegue l'operazione di atomico salvataggio cartella di lavoro Excel (`atomic_save_workbook`) (del modulo Report Colazioni).

    Args:
        wb (Any): Cartella di lavoro Excel (`Workbook` di `openpyxl`).
        file_path (str): Percorso locale del file sul filesystem.
        ignore_orphan_office_locks (bool): Se `True`, ignora eventuali file di lock temporanei di Excel/Office rimasti orfani.
        cls: Parametro relativo a cls (`cls`).

    Returns:
        tuple[bool, str]: Tupla contenente l'esito booleano dell'operazione e i relativi dettagli o messaggi.
    """
    avail_fn = cls.check_excel_file_available if cls is not None else check_excel_file_available
    clean_path = os.path.normpath(file_path.strip())
    ok, msg = avail_fn(
        clean_path,
        ignore_own_lock=True,
        ignore_orphan_office_locks=ignore_orphan_office_locks,
    )
    if not ok:
        return False, msg

    tmp_path = f"{clean_path}.tmp.{socket.gethostname()}.{os.getpid()}.{uuid.uuid4().hex[:8]}"
    try:
        wb.save(tmp_path)
        for replace_attempt in range(4):
            try:
                os.replace(tmp_path, clean_path)
                return True, ""
            except PermissionError:
                if replace_attempt < 3:
                    time.sleep(0.15)
                    continue
                raise
        return True, ""
    except PermissionError:
        return (
            False,
            f"Impossibile salvare il file Excel '{os.path.basename(clean_path)}': "
            "il file risulta aperto in Microsoft Excel o bloccato in rete. Chiudilo e premi Riprova.",
        )
    except Exception as exc:
        return False, f"Errore durante il salvataggio del file Excel: {exc}"
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass
