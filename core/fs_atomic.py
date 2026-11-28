"""Modulo `core/fs_atomic.py` dedicato a fs atomico (del nucleo infrastrutturale di PaoloSoft)."""
from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from typing import Any, Optional

logger = logging.getLogger(__name__)

_RETRY_DELAYS_SEC = (0.02, 0.05, 0.1, 0.2, 0.4)


def _replace_with_retry(src_tmp: str, dst_path: str) -> None:
    """Esegue l'operazione di sostituzione con nuovo tentativo (`_replace_with_retry`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        src_tmp (str): Parametro relativo a sorgente temporaneo (`src_tmp`).
        dst_path (str): Percorso sul filesystem per dst percorso (`dst_path`).
    """
    for idx, delay in enumerate(_RETRY_DELAYS_SEC):
        try:
            os.replace(src_tmp, dst_path)
            return
        except PermissionError:
            if idx == len(_RETRY_DELAYS_SEC) - 1:
                raise
            time.sleep(delay)


def atomic_write_text(
    path: str,
    content: str,
    *,
    encoding: str = "utf-8",
) -> None:
    """Esegue l'operazione di atomico scrittura testo (`atomic_write_text`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        path (str): Percorso del file o della directory sul filesystem.
        content (str): Parametro relativo a contenuto (`content`).
        encoding (str): Parametro relativo a encoding (`encoding`).
    """
    abs_target = os.path.abspath(path)
    parent_dir = os.path.dirname(abs_target) or "."
    os.makedirs(parent_dir, exist_ok=True)
    base_name = os.path.basename(abs_target) or "file"

    tmp_path: Optional[str] = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=encoding,
            dir=parent_dir,
            prefix=f".{base_name}.",
            suffix=".tmp",
            delete=False,
        ) as tf:
            tmp_path = tf.name
            tf.write(content)
            tf.flush()
            try:
                os.fsync(tf.fileno())
            except OSError:
                # Some network shares or virtual filesystems do not support fsync
                pass

        _replace_with_retry(tmp_path, abs_target)
        tmp_path = None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def atomic_write_json(
    path: str,
    payload: Any,
    *,
    indent: Optional[int] = 2,
    ensure_ascii: bool = False,
    encoding: str = "utf-8",
) -> None:
    """Esegue l'operazione di atomico scrittura JSON (`atomic_write_json`) (del nucleo infrastrutturale di PaoloSoft).

    Args:
        path (str): Percorso del file o della directory sul filesystem.
        payload (Any): Parametro relativo a payload (`payload`).
        indent (Optional[int]): Parametro relativo a indent (`indent`).
        ensure_ascii (bool): Parametro relativo a verifica e creazione ascii (`ensure_ascii`).
        encoding (str): Parametro relativo a encoding (`encoding`).
    """
    serialized = json.dumps(payload, indent=indent, ensure_ascii=ensure_ascii)
    atomic_write_text(path, serialized, encoding=encoding)
