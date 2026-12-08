"""Modulo `features/quotes/availability.py` dedicato al matching cataloghi disponibilità sul Thin Client."""
from __future__ import annotations

import logging
import re
from typing import Any, Optional

logger = logging.getLogger(__name__)


_RT_KEYWORDS_MAP: tuple[tuple[str, str], ...] = (
    ("disabili", "standard con supporto disabili"),
    ("jacuzzi", "suite sea view jacuzzi"),
    ("king", "suite king sea view"),
    ("junior suite", "junior suite"),
    ("exclusive", "suite exclusive"),
    ("cinema", "suite cinema"),
    ("quadrupl", "quadruple"),
    ("tripla", "tripla"),
    ("deluxe", "deluxe"),
    ("standard", "standard"),
    ("singol", "doppia uso singolo"),
)
_NRF_KEYWORDS = (
    "non rimborsabile",
    "non-rimborsabile",
    "non rimborsabili",
    "non-refundable",
    "not refundable",
    "unrefundable",
    "nrf",
    "prepagat",
    "nessun rimborso",
    "no rimborso",
    "penale 100",
    "100% penale",
)
_FLEX_14_KEYWORDS = ("14 gg", "14 giorni", "14 days", "14-day", "14gg")
_FLEX_KEYWORDS = ("flessibile", "flexible", "cancellazione gratuita", "free cancellation")
_RE_FB = re.compile(r"\bfb\b")
_RE_HB = re.compile(r"\bhb\b")
_RE_BB = re.compile(r"\bbb\b")
_RE_RO = re.compile(r"\bro\b")


class CatalogMatcher:
    """Classe `CatalogMatcher` che rappresenta e gestisce catalogo risolutore di corrispondenze (del modulo Preventivi e Conferme).

    Attributes:
        _session: Parametro relativo a sessione (`_session`).
        _room_types: Parametro relativo a camera tipi (`_room_types`).
        _rate_plans: Parametro relativo a tariffa piani tariffari (`_rate_plans`).
        _board_bases: Parametro relativo a trattamento bases (`_board_bases`).
        _rt_exact (dict[str, int]): Parametro relativo a tipologia risorsa (ResourceType) exact (`_rt_exact`).
        _rt_it_by_name (dict[str, int]): Stringa o testo per tipologia risorsa (ResourceType) italiano per nome (`_rt_it_by_name`).
        _rt_it_list (list[tuple[str, int]]): Parametro relativo a tipologia risorsa (ResourceType) italiano elenco (`_rt_it_list`).
        _rp_exact (dict[str, int]): Parametro relativo a rp exact (`_rp_exact`).
        _rp_names (list[tuple[str, int]]): Parametro relativo a rp nomi (`_rp_names`).
        _rp_nrf_id (Optional[int]): Identificativo univoco relativo a rp nrf (`_rp_nrf_id`).
        _rp_14_id (Optional[int]): Identificativo univoco relativo a rp 14 (`_rp_14_id`).
        _rp_flex_id (Optional[int]): Identificativo univoco relativo a rp flex (`_rp_flex_id`).
    """

    def __init__(
        self,
        session: Any = None,
        *,
        room_types: Optional[list[Any]] = None,
        rate_plans: Optional[list[Any]] = None,
        board_bases: Optional[list[Any]] = None,
    ) -> None:
        """Inizializza una nuova istanza di `CatalogMatcher` configurando lo stato interno e le dipendenze.

        Args:
            session (Any): Sessione SQLAlchemy attiva (opzionale se vengono passate liste DTO).
            room_types (Optional[list[Any]]): Lista opzionale tipologie camera (ORM o DTO).
            rate_plans (Optional[list[Any]]): Lista opzionale piani tariffari (ORM o DTO).
            board_bases (Optional[list[Any]]): Lista opzionale trattamenti (ORM o DTO).
        """
        self._session = session
        self._room_types = list(room_types or [])
        self._rate_plans = list(rate_plans or [])
        self._board_bases = list(board_bases or [])

        # Precompute O(1) exact maps + small cached lists (OPT-06)
        self._rt_exact: dict[str, int] = {}
        self._rt_it_by_name: dict[str, int] = {}
        self._rt_it_list: list[tuple[str, int]] = []
        for rt in self._room_types:
            for val in rt.get_translations_map("name").values():
                if val:
                    k = val.strip().lower()
                    if k and k not in self._rt_exact:
                        self._rt_exact[k] = rt.id
            it_name = rt.get_localized("name", "IT").strip().lower()
            if it_name:
                self._rt_it_by_name.setdefault(it_name, rt.id)
                self._rt_it_list.append((it_name, rt.id))

        self._rp_exact: dict[str, int] = {}
        self._rp_names: list[tuple[str, int]] = []
        self._rp_nrf_id: Optional[int] = None
        self._rp_14_id: Optional[int] = None
        self._rp_flex_id: Optional[int] = None
        self._rp_group_id: Optional[int] = None
        for rp in self._rate_plans:
            for val in rp.get_translations_map("name").values():
                v_low = (val or "").strip().lower()
                if v_low:
                    self._rp_exact.setdefault(v_low, rp.id)
                    self._rp_names.append((v_low, rp.id))
            rp_it = rp.get_localized("name", "IT").lower()
            if self._rp_nrf_id is None and ("non rimborsabile" in rp_it or "nrf" in rp_it):
                self._rp_nrf_id = rp.id
            if self._rp_14_id is None and "14" in rp_it:
                self._rp_14_id = rp.id
            if self._rp_flex_id is None and ("flessibile" in rp_it or "flexible" in rp_it):
                self._rp_flex_id = rp.id
            if self._rp_group_id is None and ("gruppo" in rp_it or "group" in rp_it):
                self._rp_group_id = rp.id

        self._bb_exact: dict[str, int] = {}
        self._bb_fb_id: Optional[int] = None
        self._bb_hb_id: Optional[int] = None
        self._bb_bb_id: Optional[int] = None
        self._bb_ro_id: Optional[int] = None
        for bb in self._board_bases:
            for val in bb.get_translations_map("name").values():
                if val:
                    k = val.strip().lower()
                    if k:
                        self._bb_exact.setdefault(k, bb.id)
            bb_it = bb.get_localized("name", "IT").lower()
            if self._bb_fb_id is None and ("full board" in bb_it or "pensione completa" in bb_it or _RE_FB.search(bb_it)):
                self._bb_fb_id = bb.id
            if self._bb_hb_id is None and ("half board" in bb_it or "mezza pensione" in bb_it or _RE_HB.search(bb_it)):
                self._bb_hb_id = bb.id
            if self._bb_bb_id is None and ("breakfast" in bb_it or "b&b" in bb_it or "colazione" in bb_it or _RE_BB.search(bb_it)):
                self._bb_bb_id = bb.id
            if self._bb_ro_id is None and (
                "room only" in bb_it
                or "solo camera" in bb_it
                or "solo pernottamento" in bb_it
                or _RE_RO.search(bb_it)
            ):
                self._bb_ro_id = bb.id

    def match_room_type_id(self, raw_name: str) -> Optional[int]:
        """Esegue l'operazione di corrispondenza camera tipo ID (`match_room_type_id`) di `CatalogMatcher`.

        Args:
            raw_name (str): Stringa o testo per grezzo nome (`raw_name`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not raw_name:
            return None
        norm = raw_name.strip().lower()

        exact_id = self._rt_exact.get(norm)
        if exact_id is not None:
            return exact_id

        for token, target_name in _RT_KEYWORDS_MAP:
            if token in norm:
                hit_id = self._rt_it_by_name.get(target_name)
                if hit_id is not None:
                    return hit_id

        for rt_name, rt_id in self._rt_it_list:
            if rt_name in norm or norm in rt_name:
                return rt_id

        return None

    def match_rate_plan_id(self, raw_rate_name: str, cancellation_summary: str = "") -> Optional[int]:
        """Esegue l'operazione di corrispondenza tariffa piano tariffario ID (`match_rate_plan_id`) di `CatalogMatcher`.

        Args:
            raw_rate_name (str): Stringa o testo per grezzo tariffa nome (`raw_rate_name`).
            cancellation_summary (str): Parametro relativo a cancellazione riepilogo (`cancellation_summary`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        clean_rate = (raw_rate_name or "").strip().lower()
        clean_canc = (cancellation_summary or "").strip()
        text_to_search = f"{clean_rate} {clean_canc.lower()}".strip()
        if not text_to_search:
            return None

        if clean_rate in self._rp_exact:
            return self._rp_exact[clean_rate]
        if text_to_search in self._rp_exact:
            return self._rp_exact[text_to_search]

        if self._rp_nrf_id is not None and any(kw in text_to_search for kw in _NRF_KEYWORDS):
            return self._rp_nrf_id

        if self._rp_14_id is not None and any(kw in text_to_search for kw in _FLEX_14_KEYWORDS):
            return self._rp_14_id

        if self._rp_flex_id is not None and any(kw in text_to_search for kw in _FLEX_KEYWORDS):
            return self._rp_flex_id

        if self._rp_group_id is not None and ("grupp" in text_to_search or "group" in text_to_search):
            return self._rp_group_id

        for v_low, rp_id in self._rp_names:
            if v_low in text_to_search or text_to_search in v_low:
                return rp_id

        return None

    def match_board_basis_id(self, raw_board_name: str) -> Optional[int]:
        """Esegue l'operazione di corrispondenza trattamento ID (`match_board_basis_id`) di `CatalogMatcher`.

        Args:
            raw_board_name (str): Stringa o testo per grezzo trattamento nome (`raw_board_name`).

        Returns:
            Optional[int]: Valore numerico o monetario calcolato.
        """
        if not raw_board_name or not raw_board_name.strip():
            return None
        norm = raw_board_name.strip().lower()

        exact_id = self._bb_exact.get(norm)
        if exact_id is not None:
            return exact_id

        if self._bb_fb_id is not None and ("full board" in norm or "pensione completa" in norm or _RE_FB.search(norm)):
            return self._bb_fb_id

        if self._bb_hb_id is not None and ("half board" in norm or "mezza pensione" in norm or _RE_HB.search(norm)):
            return self._bb_hb_id

        if self._bb_bb_id is not None and (
            "bed and breakfast" in norm
            or "bed & breakfast" in norm
            or "b&b" in norm
            or "colazione" in norm
            or _RE_BB.search(norm)
        ):
            return self._bb_bb_id

        if self._bb_ro_id is not None and (
            "room only" in norm
            or "solo camera" in norm
            or "solo pernottamento" in norm
            or "solo alloggio" in norm
            or _RE_RO.search(norm)
        ):
            return self._bb_ro_id

        return None
