"""Modulo Layer 0 `core/jwt_utils.py` per la decodifica sicura della scadenza dei token JWT."""
from __future__ import annotations

import base64
import json
from typing import Optional


def decode_jwt_exp(token: str) -> Optional[float]:
    """Estrae il timestamp POSIX `exp` da un JWT senza verificarne la firma crittografica (`decode_jwt_exp`).

    Args:
        token (str): Token JWT grezzo oppure preceduto dal prefisso `'Bearer '`.

    Returns:
        Optional[float]: Timestamp Unix di scadenza se valido e positivo, altrimenti `None`.
    """
    raw = (token or "").strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    parts = raw.split(".")
    if len(parts) != 3 or not parts[1]:
        return None
    try:
        padded = parts[1] + ("=" * (-len(parts[1]) % 4))
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        if isinstance(payload, dict) and isinstance(payload.get("exp"), (int, float)):
            exp_val = float(payload["exp"])
            return exp_val if exp_val > 0 else None
    except Exception:
        return None
    return None
