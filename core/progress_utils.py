"""Helper puri per il calcolo dell'avanzamento multi-step nelle finestre operative (`core/progress_utils.py`)."""
from __future__ import annotations


def compute_clamped_step_progress(step: int, total: int, current_max: int) -> tuple[int, int]:
    """Calcola `(new_max, display_value)` mantenendo la barra al di sotto del 100% fino al completamento reale (`compute_clamped_step_progress`).

    Args:
        step (int): Indice del passo corrente notificato dal worker.
        total (int): Numero totale di passi dichiarati dal worker.
        current_max (int): Valore massimo corrente configurato sulla `QProgressBar`.

    Returns:
        tuple[int, int]: Coppia `(effective_max, display_value)` da applicare alla `QProgressBar`.
    """
    effective_max = total if total > 0 else max(1, int(current_max or 1))
    clamped_step = max(0, min(step, effective_max))
    display_val = (
        min(clamped_step, max(1, effective_max - 1))
        if clamped_step >= effective_max
        else clamped_step
    )
    return effective_max, display_val
