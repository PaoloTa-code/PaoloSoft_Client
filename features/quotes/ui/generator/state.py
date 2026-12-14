"""Modulo `features/quotes/ui/generator/state.py` dedicato a stato (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class GeneratorState:
    """Classe `GeneratorState` che rappresenta e gestisce generatore stato (del modulo Preventivi e Conferme).

    Attributes:
        loaded_document_id (Optional[int]): Identificativo univoco relativo a caricato documento (`loaded_document_id`).
        loaded_document_hash (Optional[str]): Parametro relativo a caricato documento codice hash (`loaded_document_hash`).
        loaded_document_type (Optional[str]): Parametro relativo a caricato documento tipo (`loaded_document_type`).
        source_quote_hash (Optional[str]): Codice hash del preventivo originario da cui deriva la conferma.
        loaded_language (Optional[str]): Parametro relativo a caricato lingua (`loaded_language`).
        is_manual_preview_editing (bool): Flag booleano di controllo per verifica manuale anteprima modifica (`is_manual_preview_editing`).
        has_manual_preview_override (bool): Flag booleano di controllo per presenza di manuale anteprima sovrascrittura (`has_manual_preview_override`).
        web_view_dirty (bool): Parametro relativo a web vista modificato (`web_view_dirty`).
        current_preview_html (str): Stringa o testo per corrente anteprima HTML (`current_preview_html`).
        loaded_supp_snapshots (dict[int, dict[str, Any]]): Parametro relativo a caricato supplemento snapshot (`loaded_supp_snapshots`).
        loaded_sec_snapshots (dict[int, dict[str, Any]]): Parametro relativo a caricato secondi / sezione snapshot (`loaded_sec_snapshots`).
        loaded_custom_sections (list[dict[str, Any]]): Parametro relativo a caricato personalizzato sezioni documento (`loaded_custom_sections`).
        loaded_pms_metadata (dict[str, Any]): Eventuali metadati PMS/fatturazione caricati dal documento per preservare campi extra.
        loaded_city_tax_policy (Optional[dict[str, Any]]): Snapshot immutabile della policy Tassa di Soggiorno di un documento salvato.
        last_backend_totals (Optional[dict[str, Any]]): Ultimo riepilogo totali calcolato autorevolmente dal backend (`/api/v1/quotes/preview`).
    """

    loaded_document_id: Optional[int] = None
    loaded_document_hash: Optional[str] = None
    loaded_document_type: Optional[str] = None
    source_quote_hash: Optional[str] = None
    loaded_language: Optional[str] = None

    is_manual_preview_editing: bool = False
    has_manual_preview_override: bool = False
    web_view_dirty: bool = False
    current_preview_html: str = ""

    loaded_supp_snapshots: dict[int, dict[str, Any]] = field(default_factory=dict)
    loaded_sec_snapshots: dict[int, dict[str, Any]] = field(default_factory=dict)
    loaded_custom_sections: list[dict[str, Any]] = field(default_factory=list)
    loaded_rate_plan_snapshot: Optional[dict[str, Any]] = None
    loaded_pms_metadata: dict[str, Any] = field(default_factory=dict)
    loaded_city_tax_policy: Optional[dict[str, Any]] = None
    last_backend_totals: Optional[dict[str, Any]] = None

    is_dirty: bool = False
    is_loading: bool = True

    active_scraping_room: Any = None
    linked_incoming_email: Any = None
