"""Modulo `features/breakfast/domain.py` dedicato a dominio (del modulo Report Colazioni)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import hashlib
import json
import re
from typing import Any, List, Optional, Sequence



def normalize_breakfast_room_key(room_number: Any) -> str:
    """Normalizza e trasforma colazioni camera chiave (`normalize_breakfast_room_key`) (del modulo Report Colazioni).

    Args:
        room_number (Any): Parametro relativo a camera numero (`room_number`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    s = str(room_number or "").strip()
    if not s:
        return ""
    if s.isdigit():
        return str(int(s))
    if re.fullmatch(r"\d+\.0+", s):
        return str(int(float(s)))
    return s.upper()


def compute_breakfast_weekly_fingerprint(sunday_date: date, stats: dict[str, Any]) -> str:
    """Calcola colazioni settimanale fingerprint (`compute_breakfast_weekly_fingerprint`) (del modulo Report Colazioni).

    Args:
        sunday_date (date): Data della domenica di chiusura della settimana colazioni.
        stats (dict[str, Any]): Parametro relativo a statistiche (`stats`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    payload = {
        "sunday_date": sunday_date.isoformat(),
        "week_total_pax": int((stats or {}).get("week_total_pax") or 0),
        "week_total_cost": round(float((stats or {}).get("week_total_cost") or 0.0), 2),
        "days": (stats or {}).get("days") or (stats or {}).get("daily_totals") or {},
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def compute_guest_age(birth_date: Optional[date], target_date: Optional[date] = None) -> Optional[int]:
    """Calcola ospite età (`compute_guest_age`) (del modulo Report Colazioni).

    Args:
        birth_date (Optional[date]): Data o timestamp di riferimento per birth data (`birth_date`).
        target_date (Optional[date]): Data o timestamp di riferimento per destinazione / target data (`target_date`).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    if not birth_date:
        return None
    ref = target_date or date.today()
    if birth_date > ref:
        return 0
    years = ref.year - birth_date.year
    if (ref.month, ref.day) < (birth_date.month, birth_date.day):
        years -= 1
    return max(0, years)


@dataclass
class BreakfastGuestItem:
    """Classe `BreakfastGuestItem` che rappresenta e gestisce colazioni ospite elemento (del modulo Report Colazioni).

    Attributes:
        name (str): Parametro relativo a nome (`name`).
        birth_date (Optional[date]): Data o timestamp di riferimento per birth data (`birth_date`).
        age (Optional[int]): Parametro relativo a età (`age`).
        category (str): Parametro relativo a categoria (`category`).
    """

    name: str
    birth_date: Optional[date] = None
    age: Optional[int] = None
    category: str = "ADULT"  # "ADULT", "CHILD", "INFANT"


@dataclass
class BreakfastRoomItem:
    """Classe `BreakfastRoomItem` che rappresenta e gestisce colazioni camera elemento (del modulo Report Colazioni).

    Attributes:
        room_number (str): Parametro relativo a camera numero (`room_number`).
        reservation_id (str): ID interno GraphQL della prenotazione su TeamSystem Hospitality PMS.
        reservation_code (str): Stringa o testo per prenotazione codice (`reservation_code`).
        booker_name (str): Stringa o testo per booker nome (`booker_name`).
        guest_names (str): Parametro relativo a ospite nomi (`guest_names`).
        board_name (str): Stringa o testo per trattamento nome (`board_name`).
        has_breakfast_included (bool): Flag booleano di controllo per presenza di colazioni included (`has_breakfast_included`).
        check_in_date (Optional[date]): Data o timestamp di riferimento per verifica in data (`check_in_date`).
        check_out_date (Optional[date]): Data o timestamp di riferimento per verifica output data (`check_out_date`).
        is_in_house (bool): Flag booleano di controllo per verifica in house (`is_in_house`).
        adults_normal (int): Parametro relativo a adulti ordinario (`adults_normal`).
        children_normal (int): Parametro relativo a bambini ordinario (`children_normal`).
    """

    room_number: str
    reservation_id: str
    reservation_code: str
    booker_name: str
    guest_names: str
    board_name: str
    has_breakfast_included: bool
    check_in_date: Optional[date] = None
    check_out_date: Optional[date] = None
    is_in_house: bool = True  # True if already checked in, False if arriving today (pending check-in)

    # Editable breakfast quantities
    adults_normal: int = 0
    children_normal: int = 0
    box_count: int = 0
    free_count: int = 0
    infants_count: int = 0  # Informative only (<= 3 years old, 0€, excluded from paying pax)
    room_service: bool = False  # Service supplement (requires active breakfast; never standalone on Room Only)
    room_service_price_override: Optional[float] = None  # Per-room custom R.S. fee (None = report/default tariff)

    # Actual room occupants (for PDF Pax column display, e.g. Room Only 2A)
    room_pax_adults: int = 0
    room_pax_children: int = 0

    # Additional metadata / notes
    meal_note: str = ""
    guests: List[BreakfastGuestItem] = field(default_factory=list)
    has_checked_out_early: bool = False  # True if guest checked out before 05:00 (e.g. kept for BOX)
    is_manual_override: bool = False  # True if counts/R.S. were manually edited by operator vs PMS baseline
    pms_has_breakfast_included: Optional[bool] = None  # Original PMS chargeCategory.breakfastIncluded flag
    pms_adults_normal: Optional[int] = None
    pms_children_normal: Optional[int] = None
    pms_box_count: Optional[int] = None
    pms_free_count: Optional[int] = None
    pms_room_service: Optional[bool] = None

    @property
    def effective_pms_breakfast_included(self) -> bool:
        """Indica se il trattamento originale sul PMS includeva la colazione (`effective_pms_breakfast_included`).

        Returns:
            bool: `True` se la prenotazione sul PMS include la colazione, `False` se Room Only.
        """
        if self.pms_has_breakfast_included is not None:
            return bool(self.pms_has_breakfast_included)
        return bool(self.has_breakfast_included)

    @property
    def total_pax_breakfast(self) -> int:
        """Esegue l'operazione di totale ospiti (pax) colazioni (`total_pax_breakfast`) di `BreakfastRoomItem`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return self.adults_normal + self.children_normal + self.box_count + self.free_count

    @property
    def has_active_breakfast(self) -> bool:
        """Verifica la condizione relativa a attivo colazioni (`has_active_breakfast`) di `BreakfastRoomItem`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return self.total_pax_breakfast > 0

    @property
    def has_active_room_service(self) -> bool:
        """Verifica la condizione relativa a attivo camera servizio (`has_active_room_service`) di `BreakfastRoomItem`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool(self.room_service and self.has_active_breakfast)

    def effective_room_service_cost(self, room_service_price: float = 20.0) -> float:
        """Esegue l'operazione di effettivo camera servizio cost (`effective_room_service_cost`) di `BreakfastRoomItem`.

        Args:
            room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        if not self.has_active_room_service:
            return 0.0
        unit = (
            self.room_service_price_override
            if self.room_service_price_override is not None
            else room_service_price
        )
        return round(max(0.0, float(unit)), 2)

    def breakfast_only_cost(
        self,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
    ) -> float:
        """Esegue l'operazione di colazioni esclusivamente cost (`breakfast_only_cost`) di `BreakfastRoomItem`.

        Args:
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        cost = (
            float(self.adults_normal) * float(adult_price)
            + float(self.children_normal) * float(child_price)
            + float(self.box_count) * float(box_price)
        )
        return round(cost, 2)

    def breakfast_allocation_label(self) -> str:
        """Esegue l'operazione di colazioni allocazione etichetta (`breakfast_allocation_label`) di `BreakfastRoomItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        parts: list[str] = []
        if self.adults_normal > 0:
            parts.append(f"{self.adults_normal}A")
        if self.children_normal > 0:
            parts.append(f"{self.children_normal}B")
        if self.box_count > 0:
            parts.append(f"{self.box_count} BOX")
        if self.free_count > 0:
            parts.append(f"{self.free_count} Free")
        if self.has_active_room_service:
            parts.append("R.S.")
        return "+".join(parts) if parts else "0"

    def total_cost(
        self,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
        room_service_price: float = 20.0,
    ) -> float:
        """Esegue l'operazione di totale cost (`total_cost`) di `BreakfastRoomItem`.

        Args:
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        cost = self.breakfast_only_cost(adult_price, child_price, box_price) + self.effective_room_service_cost(
            room_service_price
        )
        return round(cost, 2)

    def colazione_display_str(self) -> str:
        """Esegue l'operazione di colazione visualizzazione stringa (`colazione_display_str`) di `BreakfastRoomItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        normal_pax = self.adults_normal + self.children_normal + self.free_count
        parts = []
        if normal_pax > 0:
            parts.append(f"SI ({normal_pax})")
        if self.box_count > 0:
            parts.append(f"BOX ({self.box_count})")
        if self.has_active_room_service:
            parts.append("R.S.")
        return " ".join(parts)

    def pax_display_str(self) -> str:
        """Esegue l'operazione di ospiti (pax) visualizzazione stringa (`pax_display_str`) di `BreakfastRoomItem`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        guest_c = len([g for g in self.guests if g.category == "CHILD"]) if self.guests else 0
        bfast_c = self.children_normal
        c_count = max(self.room_pax_children, guest_c, bfast_c)

        guest_a = len([g for g in self.guests if g.category == "ADULT"]) if self.guests else 0
        # box_count may cover both adults and children in the room; avoid double-counting children as extra adults
        bfast_a = max(self.adults_normal + self.free_count, self.total_pax_breakfast - c_count)
        tot_a = max(self.room_pax_adults, guest_a, bfast_a)
        if tot_a <= 0:
            tot_a = 1

        child_ages = [str(g.age) for g in self.guests if g.age is not None and 3 < g.age < 10]

        parts = []
        if tot_a > 0:
            parts.append(f"{tot_a}A")
        if c_count > 0:
            age_s = f" ({','.join(child_ages)})" if child_ages else ""
            parts.append(f"{c_count}B{age_s}")

        return " ".join(parts) if parts else "1A"


@dataclass
class BreakfastDiffRoomEntry:
    """Classe `BreakfastDiffRoomEntry` che rappresenta e gestisce colazioni differenze camera voce (del modulo Report Colazioni).

    Attributes:
        room_key (str): Parametro relativo a camera chiave (`room_key`).
        room_number (str): Parametro relativo a camera numero (`room_number`).
        booker_name (str): Stringa o testo per booker nome (`booker_name`).
        guest_names (str): Parametro relativo a ospite nomi (`guest_names`).
        board_name (str): Stringa o testo per trattamento nome (`board_name`).
        adults_normal (int): Parametro relativo a adulti ordinario (`adults_normal`).
        children_normal (int): Parametro relativo a bambini ordinario (`children_normal`).
        box_count (int): Valore numerico o indice per Breakfast Box conteggio (`box_count`).
        free_count (int): Valore numerico o indice per gratuito conteggio (`free_count`).
        room_service (bool): Parametro relativo a camera servizio (`room_service`).
        total_pax (int): Parametro relativo a totale ospiti (pax) (`total_pax`).
        colazione (str): Parametro relativo a colazione (`colazione`).
    """

    room_key: str
    room_number: str
    booker_name: str = ""
    guest_names: str = ""
    board_name: str = ""
    adults_normal: int = 0
    children_normal: int = 0
    box_count: int = 0
    free_count: int = 0
    room_service: bool = False
    total_pax: int = 0
    colazione: str = ""
    pax_label: str = ""
    meal_note: str = ""
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Esegue l'operazione di a dizionario (`to_dict`) di `BreakfastDiffRoomEntry`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return {
            "room_key": self.room_key,
            "room_number": self.room_number,
            "booker_name": self.booker_name,
            "guest_names": self.guest_names,
            "board_name": self.board_name,
            "adults_normal": int(self.adults_normal),
            "children_normal": int(self.children_normal),
            "box_count": int(self.box_count),
            "free_count": int(self.free_count),
            "room_service": bool(self.room_service),
            "total_pax": int(self.total_pax),
            "colazione": self.colazione,
            "pax_label": self.pax_label,
            "meal_note": self.meal_note,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BreakfastDiffRoomEntry":
        """Esegue l'operazione di da dizionario (`from_dict`) di `BreakfastDiffRoomEntry`.

        Args:
            data (dict[str, Any]): Dizionario o payload di dati strutturati.

        Returns:
            'BreakfastDiffRoomEntry': Istanza di `'BreakfastDiffRoomEntry'` risultante dall'esecuzione.
        """
        a = int(data.get("adults_normal") or 0)
        c = int(data.get("children_normal") or 0)
        b = int(data.get("box_count") or 0)
        f = int(data.get("free_count") or 0)
        rs = bool(data.get("room_service", False))
        tot = int(data.get("total_pax") if data.get("total_pax") is not None else (a + c + b + f))
        rm_num = str(data.get("room_number") or "").strip()
        rm_key = str(data.get("room_key") or normalize_breakfast_room_key(rm_num))
        pax_lbl = str(data.get("pax_label") or "").strip()
        if not pax_lbl:
            parts: list[str] = []
            if a > 0:
                parts.append(f"{a}A")
            if c > 0:
                parts.append(f"{c}B")
            if b > 0:
                parts.append(f"{b} BOX")
            if f > 0:
                parts.append(f"{f} Free")
            if rs and tot > 0:
                parts.append("R.S.")
            pax_lbl = "+".join(parts) if parts else str(tot)
        return cls(
            room_key=rm_key,
            room_number=rm_num,
            booker_name=str(data.get("booker_name") or "").strip(),
            guest_names=str(data.get("guest_names") or "").strip(),
            board_name=str(data.get("board_name") or "").strip(),
            adults_normal=a,
            children_normal=c,
            box_count=b,
            free_count=f,
            room_service=rs,
            total_pax=tot,
            colazione=str(data.get("colazione") or "").strip(),
            pax_label=pax_lbl,
            meal_note=str(data.get("meal_note") or "").strip(),
            reason=str(data.get("reason") or "").strip(),
        )


@dataclass
class BreakfastRoomChange:
    """Classe `BreakfastRoomChange` che rappresenta e gestisce colazioni camera modifica (del modulo Report Colazioni).

    Attributes:
        room_key (str): Parametro relativo a camera chiave (`room_key`).
        room_number (str): Parametro relativo a camera numero (`room_number`).
        before (BreakfastDiffRoomEntry): Parametro relativo a prima di (`before`).
        after (BreakfastDiffRoomEntry): Parametro relativo a after (`after`).
        changes_summary (str): Parametro relativo a modifiche riepilogo (`changes_summary`).
    """

    room_key: str
    room_number: str
    before: BreakfastDiffRoomEntry
    after: BreakfastDiffRoomEntry
    changes_summary: str

    def to_dict(self) -> dict[str, Any]:
        """Esegue l'operazione di a dizionario (`to_dict`) di `BreakfastRoomChange`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return {
            "room_key": self.room_key,
            "room_number": self.room_number,
            "before": self.before.to_dict(),
            "after": self.after.to_dict(),
            "changes_summary": self.changes_summary,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BreakfastRoomChange":
        """Esegue l'operazione di da dizionario (`from_dict`) di `BreakfastRoomChange`.

        Args:
            data (dict[str, Any]): Dizionario o payload di dati strutturati.

        Returns:
            'BreakfastRoomChange': Istanza di `'BreakfastRoomChange'` risultante dall'esecuzione.
        """
        before = BreakfastDiffRoomEntry.from_dict(data.get("before") or {})
        after = BreakfastDiffRoomEntry.from_dict(data.get("after") or {})
        rm_num = str(data.get("room_number") or after.room_number or before.room_number).strip()
        rm_key = str(data.get("room_key") or normalize_breakfast_room_key(rm_num))
        return cls(
            room_key=rm_key,
            room_number=rm_num,
            before=before,
            after=after,
            changes_summary=str(data.get("changes_summary") or "").strip(),
        )


@dataclass
class BreakfastReportDiff:
    """Classe `BreakfastReportDiff` che rappresenta e gestisce colazioni report differenze (del modulo Report Colazioni).

    Attributes:
        service_date (str): Data effettiva di fruizione del servizio (colazione o governante).
        has_baseline (bool): Flag booleano di controllo per presenza di baseline (`has_baseline`).
        baseline_sent_at (Optional[str]): Data o timestamp di riferimento per baseline Posta Inviata at (`baseline_sent_at`).
        baseline_channel (Optional[str]): Parametro relativo a baseline canale (`baseline_channel`).
        previous_rooms_count (int): Valore numerico o indice per precedente camere conteggio (`previous_rooms_count`).
        previous_total_pax (int): Parametro relativo a precedente totale ospiti (pax) (`previous_total_pax`).
        current_rooms_count (int): Valore numerico o indice per corrente camere conteggio (`current_rooms_count`).
        current_total_pax (int): Parametro relativo a corrente totale ospiti (pax) (`current_total_pax`).
        added_rooms (List[BreakfastDiffRoomEntry]): Parametro relativo a added camere (`added_rooms`).
        removed_rooms (List[BreakfastDiffRoomEntry]): Parametro relativo a rimosso camere (`removed_rooms`).
        modified_rooms (List[BreakfastRoomChange]): Parametro relativo a modificato camere (`modified_rooms`).
    """

    service_date: str
    has_baseline: bool = False
    baseline_sent_at: Optional[str] = None
    baseline_channel: Optional[str] = None
    previous_rooms_count: int = 0
    previous_total_pax: int = 0
    current_rooms_count: int = 0
    current_total_pax: int = 0
    added_rooms: List[BreakfastDiffRoomEntry] = field(default_factory=list)
    removed_rooms: List[BreakfastDiffRoomEntry] = field(default_factory=list)
    modified_rooms: List[BreakfastRoomChange] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        """Verifica la condizione relativa a modifiche (`has_changes`) di `BreakfastReportDiff`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        return bool(self.added_rooms or self.removed_rooms or self.modified_rooms)

    @property
    def delta_rooms(self) -> int:
        """Esegue l'operazione di delta camere (`delta_rooms`) di `BreakfastReportDiff`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return int(self.current_rooms_count) - int(self.previous_rooms_count)

    @property
    def delta_pax(self) -> int:
        """Esegue l'operazione di delta ospiti (pax) (`delta_pax`) di `BreakfastReportDiff`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return int(self.current_total_pax) - int(self.previous_total_pax)

    @property
    def added_room_keys(self) -> set[str]:
        """Esegue l'operazione di added camera chiavi (`added_room_keys`) di `BreakfastReportDiff`.

        Returns:
            set[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return {r.room_key for r in self.added_rooms if r.room_key}

    @property
    def modified_room_keys(self) -> set[str]:
        """Esegue l'operazione di modificato camera chiavi (`modified_room_keys`) di `BreakfastReportDiff`.

        Returns:
            set[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return {c.room_key for c in self.modified_rooms if c.room_key}

    def format_baseline_time(self) -> str:
        """Formatta e genera l'output per baseline orario (`format_baseline_time`) di `BreakfastReportDiff`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        raw = str(self.baseline_sent_at or "").strip()
        if not raw:
            return "precedente"
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt.strftime("%d/%m %H:%M")
        except Exception:
            return raw.replace("T", " ")[:16]

    def format_added_rooms_inline(self) -> str:
        """Formatta e genera l'output per added camere in linea (`format_added_rooms_inline`) di `BreakfastReportDiff`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not self.added_rooms:
            return "Nessuna"
        parts: list[str] = []
        for r in self.added_rooms:
            guest = f" - {r.booker_name}" if r.booker_name else ""
            parts.append(f"#{r.room_number} ({r.pax_label}{guest})")
        return ", ".join(parts)

    def format_removed_rooms_inline(self) -> str:
        """Formatta e genera l'output per rimosso camere in linea (`format_removed_rooms_inline`) di `BreakfastReportDiff`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not self.removed_rooms:
            return "Nessuna"
        parts: list[str] = []
        for r in self.removed_rooms:
            reason = f" — {r.reason}" if r.reason else ""
            parts.append(f"#{r.room_number} ({r.pax_label}{reason})")
        return ", ".join(parts)

    def format_modified_rooms_inline(self) -> str:
        """Formatta e genera l'output per modificato camere in linea (`format_modified_rooms_inline`) di `BreakfastReportDiff`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not self.modified_rooms:
            return "Nessuna"
        return ", ".join(f"#{c.room_number} ({c.changes_summary})" for c in self.modified_rooms)

    def format_summary_text(self) -> str:
        """Formatta e genera l'output per riepilogo testo (`format_summary_text`) di `BreakfastReportDiff`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not self.has_changes:
            return "Nessuna variazione rilevata rispetto al report precedente."
        lines: list[str] = []
        if self.added_rooms:
            add_pax = sum(r.total_pax for r in self.added_rooms)
            lines.append(f"• CAMERE AGGIUNTE (+{len(self.added_rooms)} camere, +{add_pax} pax):")
            for r in self.added_rooms:
                who = r.guest_names or r.booker_name
                who_txt = f" — {who}" if who else ""
                note_txt = f" [Nota: {r.meal_note}]" if r.meal_note else ""
                lines.append(f"  + Camera #{r.room_number}: {r.pax_label} ({r.total_pax} pax){who_txt}{note_txt}")
        if self.modified_rooms:
            lines.append(f"• CAMERE MODIFICATE ({len(self.modified_rooms)}):")
            for c in self.modified_rooms:
                lines.append(f"  ~ Camera #{c.room_number}: {c.changes_summary}")
        if self.removed_rooms:
            rem_pax = sum(r.total_pax for r in self.removed_rooms)
            lines.append(f"• CAMERE RIMOSSE / ESCLUSE (-{len(self.removed_rooms)} camere, -{rem_pax} pax):")
            for r in self.removed_rooms:
                reason_txt = f" — {r.reason}" if r.reason else ""
                lines.append(f"  - Camera #{r.room_number}: {r.pax_label} ({r.total_pax} pax){reason_txt}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        """Esegue l'operazione di a dizionario (`to_dict`) di `BreakfastReportDiff`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        return {
            "service_date": self.service_date,
            "has_baseline": bool(self.has_baseline),
            "baseline_sent_at": self.baseline_sent_at,
            "baseline_channel": self.baseline_channel,
            "previous_rooms_count": int(self.previous_rooms_count),
            "previous_total_pax": int(self.previous_total_pax),
            "current_rooms_count": int(self.current_rooms_count),
            "current_total_pax": int(self.current_total_pax),
            "added_rooms": [r.to_dict() for r in self.added_rooms],
            "removed_rooms": [r.to_dict() for r in self.removed_rooms],
            "modified_rooms": [c.to_dict() for c in self.modified_rooms],
        }

    @classmethod
    def from_dict(cls, data: Optional[dict[str, Any]]) -> Optional["BreakfastReportDiff"]:
        """Esegue l'operazione di da dizionario (`from_dict`) di `BreakfastReportDiff`.

        Args:
            data (Optional[dict[str, Any]]): Dizionario o payload di dati strutturati.

        Returns:
            Optional['BreakfastReportDiff']: Istanza di `Optional['BreakfastReportDiff']` risultante dall'esecuzione.
        """
        if not data or not isinstance(data, dict):
            return None
        return cls(
            service_date=str(data.get("service_date") or ""),
            has_baseline=bool(data.get("has_baseline", False)),
            baseline_sent_at=data.get("baseline_sent_at"),
            baseline_channel=data.get("baseline_channel"),
            previous_rooms_count=int(data.get("previous_rooms_count") or 0),
            previous_total_pax=int(data.get("previous_total_pax") or 0),
            current_rooms_count=int(data.get("current_rooms_count") or 0),
            current_total_pax=int(data.get("current_total_pax") or 0),
            added_rooms=[BreakfastDiffRoomEntry.from_dict(x) for x in (data.get("added_rooms") or [])],
            removed_rooms=[BreakfastDiffRoomEntry.from_dict(x) for x in (data.get("removed_rooms") or [])],
            modified_rooms=[BreakfastRoomChange.from_dict(x) for x in (data.get("modified_rooms") or [])],
        )


def _room_sort_key(room_number: str) -> tuple[int, str]:
    """Esegue l'operazione di camera ordinamento chiave (`_room_sort_key`) (del modulo Report Colazioni).

    Args:
        room_number (str): Parametro relativo a camera numero (`room_number`).

    Returns:
        tuple[int, str]: Collezione degli elementi estratti o elaborati.
    """
    digits = re.sub(r"\D", "", str(room_number or ""))
    return (int(digits) if digits else 99999, str(room_number or ""))


def compute_breakfast_diff(
    previous_snapshot: Optional[dict[str, Any]],
    current_report: "BreakfastDayReport",
    *,
    baseline_sent_at: Optional[str] = None,
    baseline_channel: Optional[str] = None,
) -> BreakfastReportDiff:
    """Calcola colazioni differenze (`compute_breakfast_diff`) (del modulo Report Colazioni).

    Args:
        previous_snapshot (Optional[dict[str, Any]]): Parametro relativo a precedente snapshot (`previous_snapshot`).
        current_report ('BreakfastDayReport'): Parametro relativo a corrente report (`current_report`).
        baseline_sent_at (Optional[str]): Data o timestamp di riferimento per baseline Posta Inviata at (`baseline_sent_at`).
        baseline_channel (Optional[str]): Parametro relativo a baseline canale (`baseline_channel`).

    Returns:
        BreakfastReportDiff: Istanza di `BreakfastReportDiff` risultante dall'esecuzione.
    """
    cur_snapshot = current_report.to_dispatch_snapshot()
    cur_entries = [BreakfastDiffRoomEntry.from_dict(x) for x in cur_snapshot.get("rooms") or []]
    cur_rooms_count = len(cur_entries)
    cur_total_pax = sum(r.total_pax for r in cur_entries)

    if not previous_snapshot or not isinstance(previous_snapshot, dict):
        return BreakfastReportDiff(
            service_date=current_report.service_date.isoformat(),
            has_baseline=False,
            baseline_sent_at=baseline_sent_at,
            baseline_channel=baseline_channel,
            previous_rooms_count=0,
            previous_total_pax=0,
            current_rooms_count=cur_rooms_count,
            current_total_pax=cur_total_pax,
            added_rooms=[],
            removed_rooms=[],
            modified_rooms=[],
        )

    prev_entries = [BreakfastDiffRoomEntry.from_dict(x) for x in previous_snapshot.get("rooms") or []]
    prev_by_key: dict[str, BreakfastDiffRoomEntry] = {}
    for entry in prev_entries:
        k = entry.room_key or normalize_breakfast_room_key(entry.room_number)
        if k:
            prev_by_key[k] = entry

    cur_by_key: dict[str, BreakfastDiffRoomEntry] = {}
    for entry in cur_entries:
        k = entry.room_key or normalize_breakfast_room_key(entry.room_number)
        if k:
            cur_by_key[k] = entry

    noshow_keys = {normalize_breakfast_room_key(r.room_number) for r in current_report.excluded_noshow_rooms}
    early_co_keys = {normalize_breakfast_room_key(r.room_number) for r in current_report.excluded_early_checkout_rooms}
    room_only_keys = {normalize_breakfast_room_key(r.room_number) for r in current_report.rooms_room_only}

    partial_metadata = bool(previous_snapshot.get("partial_metadata", False))

    added: list[BreakfastDiffRoomEntry] = []
    removed: list[BreakfastDiffRoomEntry] = []
    modified: list[BreakfastRoomChange] = []

    for k, cur_e in cur_by_key.items():
        if k not in prev_by_key:
            added.append(cur_e)
        else:
            prev_e = prev_by_key[k]
            diffs: list[str] = []
            if partial_metadata:
                prev_counts = (
                    prev_e.adults_normal + prev_e.free_count,
                    prev_e.children_normal,
                    prev_e.box_count,
                    bool(prev_e.room_service),
                )
                cur_counts = (
                    cur_e.adults_normal + cur_e.free_count,
                    cur_e.children_normal,
                    cur_e.box_count,
                    bool(cur_e.room_service),
                )
                if prev_counts != cur_counts:
                    diffs.append(f"{prev_e.pax_label} → {cur_e.pax_label}")
            else:
                if (
                    prev_e.adults_normal != cur_e.adults_normal
                    or prev_e.children_normal != cur_e.children_normal
                    or prev_e.box_count != cur_e.box_count
                    or prev_e.free_count != cur_e.free_count
                    or bool(prev_e.room_service) != bool(cur_e.room_service)
                ):
                    diffs.append(f"{prev_e.pax_label} → {cur_e.pax_label}")
                if prev_e.board_name.lower() != cur_e.board_name.lower():
                    diffs.append(f"trattamento: {prev_e.board_name or '-'} → {cur_e.board_name or '-'}")
                if prev_e.meal_note != cur_e.meal_note:
                    diffs.append(f"nota: {prev_e.meal_note or '-'} → {cur_e.meal_note or '-'}")
            if diffs:
                modified.append(
                    BreakfastRoomChange(
                        room_key=k,
                        room_number=cur_e.room_number,
                        before=prev_e,
                        after=cur_e,
                        changes_summary="; ".join(diffs),
                    )
                )

    for k, prev_e in prev_by_key.items():
        if k not in cur_by_key:
            if k in noshow_keys:
                reason = "no-show / check-in non effettuato"
            elif k in early_co_keys:
                reason = "partenza anticipata (check-out)"
            elif k in room_only_keys:
                reason = "passata a Room Only"
            else:
                reason = "cancellata / rimossa"
            removed.append(
                BreakfastDiffRoomEntry(
                    **{**prev_e.to_dict(), "reason": reason},
                )
            )

    added.sort(key=lambda r: _room_sort_key(r.room_number))
    removed.sort(key=lambda r: _room_sort_key(r.room_number))
    modified.sort(key=lambda c: _room_sort_key(c.room_number))

    return BreakfastReportDiff(
        service_date=current_report.service_date.isoformat(),
        has_baseline=True,
        baseline_sent_at=baseline_sent_at,
        baseline_channel=baseline_channel,
        previous_rooms_count=len(prev_entries),
        previous_total_pax=sum(r.total_pax for r in prev_entries),
        current_rooms_count=cur_rooms_count,
        current_total_pax=cur_total_pax,
        added_rooms=added,
        removed_rooms=removed,
        modified_rooms=modified,
    )


@dataclass
class BreakfastForecastDay:
    """Riepilogo previsionale colazioni per singolo giorno futuro (escluso Room Only) (`BreakfastForecastDay`).

    Attributes:
        service_date (date): Data di servizio della colazione prevista.
        rooms_count (int): Numero di camere con colazione attiva (escluso Room Only).
        total_pax (int): Numero totale di coperti colazione (adulti, bambini ed eventuali Box).
        adults_pax (int): Numero di coperti adulto (inclusi eventuali Box assegnati ad adulti).
        children_pax (int): Numero di coperti bambino (inclusi eventuali Box assegnati a bambini).
        box_pax (int): Numero di Breakfast Box previsti dalle note prenotazione.
    """

    service_date: date
    rooms_count: int = 0
    total_pax: int = 0
    adults_pax: int = 0
    children_pax: int = 0
    box_pax: int = 0

    def breakdown_label(self) -> str:
        """Restituisce l'etichetta sintetica `XA+YB` dei coperti colazione (`breakdown_label`).

        Returns:
            str: Stringa compatta con suddivisione adulti e bambini.
        """
        base = f"{self.adults_pax}A+{self.children_pax}B"
        if self.box_pax > 0:
            return f"{base} ({self.box_pax} Box)"
        return base

    def to_dict(self) -> dict[str, Any]:
        """Serializza `BreakfastForecastDay` in dizionario JSON (`to_dict`).

        Returns:
            dict[str, Any]: Rappresentazione dizionario dei dati previsionali del giorno.
        """
        return {
            "service_date": self.service_date.isoformat(),
            "rooms_count": int(self.rooms_count),
            "total_pax": int(self.total_pax),
            "adults_pax": int(self.adults_pax),
            "children_pax": int(self.children_pax),
            "box_pax": int(self.box_pax),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BreakfastForecastDay":
        """Ricostruisce `BreakfastForecastDay` da dizionario serializzato (`from_dict`).

        Args:
            data (dict[str, Any]): Payload dizionario contenente data e contatori.

        Returns:
            BreakfastForecastDay: Istanza ricostruita di `BreakfastForecastDay`.
        """
        raw_d = data.get("service_date")
        if isinstance(raw_d, date) and not isinstance(raw_d, datetime):
            parsed_d = raw_d
        else:
            parsed_d = date.fromisoformat(str(raw_d or "")[:10])
        return cls(
            service_date=parsed_d,
            rooms_count=int(data.get("rooms_count") or 0),
            total_pax=int(data.get("total_pax") or 0),
            adults_pax=int(data.get("adults_pax") or 0),
            children_pax=int(data.get("children_pax") or 0),
            box_pax=int(data.get("box_pax") or 0),
        )


def compute_breakfast_pax_breakdown(
    rooms: Sequence[BreakfastRoomItem],
) -> tuple[int, int, int, int, int, int, int]:
    """Calcola in modo uniforme i totali colazioni/Room Only da un elenco di camere (`compute_breakfast_pax_breakdown`).

    Args:
        rooms (Sequence[BreakfastRoomItem]): Camere da aggregare.

    Returns:
        tuple[int, int, int, int, int, int, int]: Tupla `(total_col, col_a, col_b, total_no, no_a, no_b, box_pax)`.
    """
    rooms_col = [r for r in rooms if r.has_active_breakfast]
    rooms_no_col = [r for r in rooms if not r.has_active_breakfast]

    total_pax_col = sum(r.total_pax_breakfast for r in rooms_col)
    total_pax_col_a = 0
    total_pax_col_b = 0
    total_box_pax = 0
    for r in rooms_col:
        norm_a = r.adults_normal + r.free_count
        norm_b = r.children_normal
        guest_c = len([g for g in r.guests if g.category == "CHILD"]) if r.guests else 0
        known_c = max(r.room_pax_children, guest_c, norm_b)
        box_b = min(r.box_count, max(0, known_c - norm_b))
        box_a = r.box_count - box_b
        total_pax_col_a += norm_a + box_a
        total_pax_col_b += norm_b + box_b
        total_box_pax += r.box_count

    total_pax_no_a = sum(
        max(r.room_pax_adults, len([g for g in r.guests if g.category == "ADULT"]) if r.guests else 0, 1)
        for r in rooms_no_col
    )
    total_pax_no_b = sum(
        max(r.room_pax_children, len([g for g in r.guests if g.category == "CHILD"]) if r.guests else 0, 0)
        for r in rooms_no_col
    )
    total_pax_no = total_pax_no_a + total_pax_no_b
    return (
        total_pax_col,
        total_pax_col_a,
        total_pax_col_b,
        total_pax_no,
        total_pax_no_a,
        total_pax_no_b,
        total_box_pax,
    )


@dataclass
class BreakfastDayReport:
    """Classe `BreakfastDayReport` che rappresenta e gestisce colazioni giorno report (del modulo Report Colazioni).

    Attributes:
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
        service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
        rooms (List[BreakfastRoomItem]): Parametro relativo a camere (`rooms`).
        next_day_rooms (Optional[List[BreakfastRoomItem]]): Parametro relativo a successivo giorno camere (`next_day_rooms`).
        forecast_days (List[BreakfastForecastDay]): Riepilogo previsionale colazioni dei 7 giorni successivi (escluso Room Only).
        excluded_noshow_rooms (List[BreakfastRoomItem]): Parametro relativo a esclusi No-Show camere (`excluded_noshow_rooms`).
        excluded_early_checkout_rooms (List[BreakfastRoomItem]): Parametro relativo a esclusi anticipato check-out camere (`excluded_early_checkout_rooms`).
    """

    query_date: date       # Target date queried in PMS (OGGI, e.g. 09/11/2026)
    service_date: date     # Breakfast service date (DOMANI, e.g. 10/11/2026)
    rooms: List[BreakfastRoomItem] = field(default_factory=list)
    next_day_rooms: Optional[List[BreakfastRoomItem]] = None
    forecast_days: List[BreakfastForecastDay] = field(default_factory=list)
    excluded_noshow_rooms: List[BreakfastRoomItem] = field(default_factory=list)
    excluded_early_checkout_rooms: List[BreakfastRoomItem] = field(default_factory=list)

    @property
    def next_service_date(self) -> date:
        """Esegue l'operazione di successivo servizio data (`next_service_date`) di `BreakfastDayReport`.

        Returns:
            date: Istanza di `date` risultante dall'esecuzione.
        """
        return self.service_date + timedelta(days=1)

    def get_next_day_rooms(self) -> List[BreakfastRoomItem]:
        """Recupera e restituisce successivo giorno camere (`get_next_day_rooms`) di `BreakfastDayReport`.

        Returns:
            List[BreakfastRoomItem]: Collezione degli elementi estratti o elaborati.
        """
        if self.next_day_rooms is not None:
            return list(self.next_day_rooms)
        return [
            r
            for r in self.rooms
            if r.check_out_date is None or r.check_out_date > self.service_date
        ]

    @property
    def rooms_with_breakfast(self) -> List[BreakfastRoomItem]:
        """Esegue l'operazione di camere con colazioni (`rooms_with_breakfast`) di `BreakfastDayReport`.

        Returns:
            List[BreakfastRoomItem]: Collezione degli elementi estratti o elaborati.
        """
        return [r for r in self.rooms if r.has_active_breakfast]

    @property
    def rooms_room_only(self) -> List[BreakfastRoomItem]:
        """Esegue l'operazione di camere camera esclusivamente (`rooms_room_only`) di `BreakfastDayReport`.

        Returns:
            List[BreakfastRoomItem]: Collezione degli elementi estratti o elaborati.
        """
        return [r for r in self.rooms if not r.has_active_breakfast]

    @property
    def total_pax_breakfast(self) -> int:
        """Esegue l'operazione di totale ospiti (pax) colazioni (`total_pax_breakfast`) di `BreakfastDayReport`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return sum(r.total_pax_breakfast for r in self.rooms)

    @property
    def total_pax_no_breakfast(self) -> int:
        """Esegue l'operazione di totale ospiti (pax) nessun colazioni (`total_pax_no_breakfast`) di `BreakfastDayReport`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return sum(
            len(r.guests) if r.guests else 1
            for r in self.rooms
            if not r.has_active_breakfast
        )

    @property
    def rooms_with_room_service(self) -> List[BreakfastRoomItem]:
        """Esegue l'operazione di camere con camera servizio (`rooms_with_room_service`) di `BreakfastDayReport`.

        Returns:
            List[BreakfastRoomItem]: Collezione degli elementi estratti o elaborati.
        """
        return [r for r in self.rooms if r.has_active_room_service]

    def total_cost(
        self,
        adult_price: float = 12.0,
        child_price: float = 6.0,
        box_price: float = 6.0,
        room_service_price: float = 20.0,
    ) -> float:
        """Esegue l'operazione di totale cost (`total_cost`) di `BreakfastDayReport`.

        Args:
            adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
            child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
            box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
            room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.

        Returns:
            float: Valore numerico o monetario calcolato.
        """
        return round(
            sum(
                r.total_cost(adult_price, child_price, box_price, room_service_price)
                for r in self.rooms
            ),
            2,
        )

    @property
    def pending_checkin_rooms(self) -> List[str]:
        """Esegue l'operazione di in attesa check-in camere (`pending_checkin_rooms`) di `BreakfastDayReport`.

        Returns:
            List[str]: Collezione degli elementi estratti o elaborati.
        """
        return sorted(
            [r.room_number for r in self.rooms if (not r.is_in_house and not r.has_checked_out_early)],
            key=lambda x: (len(x), x),
        )

    def to_dispatch_snapshot(self) -> dict[str, Any]:
        """Esegue l'operazione di a invio snapshot (`to_dispatch_snapshot`) di `BreakfastDayReport`.

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        bf_rooms = sorted(
            self.rooms_with_breakfast,
            key=lambda r: (
                normalize_breakfast_room_key(r.room_number),
                str(r.reservation_code or "").strip(),
                str(r.reservation_id or "").strip(),
            ),
        )
        entries: list[dict[str, Any]] = []
        for r in bf_rooms:
            entries.append(
                {
                    "room_key": normalize_breakfast_room_key(r.room_number),
                    "room_number": str(r.room_number or "").strip(),
                    "booker_name": " ".join(str(r.booker_name or "").split()),
                    "guest_names": " ".join(str(r.guest_names or "").split()),
                    "board_name": " ".join(str(r.board_name or "").split()),
                    "adults_normal": int(r.adults_normal),
                    "children_normal": int(r.children_normal),
                    "box_count": int(r.box_count),
                    "free_count": int(r.free_count),
                    "room_service": bool(r.has_active_room_service),
                    "total_pax": int(r.total_pax_breakfast),
                    "colazione": r.colazione_display_str(),
                    "pax_label": r.breakfast_allocation_label(),
                    "meal_note": " ".join(str(r.meal_note or "").split()),
                }
            )
        return {
            "version": 1,
            "service_date": self.service_date.isoformat(),
            "total_rooms": len(entries),
            "total_pax": sum(int(e["total_pax"]) for e in entries),
            "rooms": entries,
        }

    def to_dispatch_snapshot_json(self) -> str:
        """Esegue l'operazione di a invio snapshot JSON (`to_dispatch_snapshot_json`) di `BreakfastDayReport`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return json.dumps(self.to_dispatch_snapshot(), sort_keys=True, ensure_ascii=False)

    def service_content_fingerprint(self) -> str:
        """Esegue l'operazione di servizio contenuto fingerprint (`service_content_fingerprint`) di `BreakfastDayReport`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        bf_rooms = sorted(
            self.rooms_with_breakfast,
            key=lambda r: (
                normalize_breakfast_room_key(r.room_number),
                str(r.room_number or "").strip(),
            ),
        )
        room_entries = [
            {
                "room_key": normalize_breakfast_room_key(r.room_number),
                "board": " ".join(str(r.board_name or "").split()).lower(),
                "adults": int(r.adults_normal),
                "children": int(r.children_normal),
                "box": int(r.box_count),
                "free": int(r.free_count),
                "room_service": bool(r.has_active_room_service),
                "note": " ".join(str(r.meal_note or "").split()),
            }
            for r in bf_rooms
        ]
        payload = {
            "service_date": self.service_date.isoformat(),
            "rooms": room_entries,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def content_fingerprint(self) -> str:
        """Esegue l'operazione di contenuto fingerprint (`content_fingerprint`) di `BreakfastDayReport`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.service_content_fingerprint()

    def format_excluded_rooms_note(self) -> str:
        """Formatta e genera l'output per esclusi camere nota (`format_excluded_rooms_note`) di `BreakfastDayReport`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        from features.breakfast.message_formatter import format_excluded_rooms_note

        return format_excluded_rooms_note(self)

    def format_update_email_body(
        self,
        diff: BreakfastReportDiff,
        *,
        hotel_name: Optional[str] = None,
        template: Optional[str] = None,
        sent_at: Optional[datetime] = None,
    ) -> str:
        """Formatta e genera l'output per aggiornamento email corpo (`format_update_email_body`) di `BreakfastDayReport`.

        Args:
            diff (BreakfastReportDiff): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            template (Optional[str]): Parametro relativo a modello (template) (`template`).
            sent_at (Optional[datetime]): Data o timestamp di riferimento per Posta Inviata at (`sent_at`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        from features.breakfast.message_formatter import format_update_email_body

        return format_update_email_body(
            self,
            diff,
            hotel_name=hotel_name,
            template=template,
            sent_at=sent_at,
        )

    def format_whatsapp_message(
        self,
        diff: Optional[BreakfastReportDiff] = None,
        *,
        hotel_name: Optional[str] = None,
        same_day_effective: bool = False,
        sent_at: Optional[datetime] = None,
    ) -> str:
        """Formatta e genera l'output per whatsapp messaggio (`format_whatsapp_message`) di `BreakfastDayReport`.

        Args:
            diff (Optional[BreakfastReportDiff]): Oggetto contenente le differenze rilevate rispetto alla versione precedente del report.
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            same_day_effective (bool): Parametro relativo a medesimo giorno effettivo (`same_day_effective`).
            sent_at (Optional[datetime]): Data o timestamp di riferimento per Posta Inviata at (`sent_at`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        from features.breakfast.message_formatter import format_whatsapp_message

        return format_whatsapp_message(
            self,
            diff,
            hotel_name=hotel_name,
            same_day_effective=same_day_effective,
            sent_at=sent_at,
        )

    def format_email_body(
        self,
        hotel_name: Optional[str] = None,
        template: Optional[str] = None,
    ) -> str:
        """Formatta e genera l'output per email corpo (`format_email_body`) di `BreakfastDayReport`.

        Args:
            hotel_name (Optional[str]): Denominazione della struttura alberghiera.
            template (Optional[str]): Parametro relativo a modello (template) (`template`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        from features.breakfast.message_formatter import format_email_body

        return format_email_body(self, hotel_name=hotel_name, template=template)

    def format_forecast_text(self, *, markdown: bool = False) -> str:
        """Formatta l'elenco previsionale a 7 giorni per testo Email o WhatsApp (`format_forecast_text`).

        Args:
            markdown (bool): Se `True`, usa formattazione grassetto compatibile WhatsApp.

        Returns:
            str: Blocco testuale del Forecast 7 giorni oppure stringa vuota se assente.
        """
        from features.breakfast.message_formatter import format_forecast_text

        return format_forecast_text(self.forecast_days, markdown=markdown)


MANUAL_BREAKFAST_ENTRY_SOURCES: frozenset[str] = frozenset({"manual_override", "manual_extra"})


def apply_manual_breakfast_overrides(
    report: BreakfastDayReport,
    ledger_day: Optional[dict[str, Any]],
    *,
    same_day_effective: bool = False,
    default_room_service_price: Optional[float] = None,
) -> list[str]:
    """Riapplica gli override/extra manuali salvati nel registro DB sulle camere attive del report PMS (`apply_manual_breakfast_overrides`).

    Preserva le modifiche manuali dell'operatore (es. colazioni aggiunte a camere Room Only o
    Room Service attivato manualmente la sera prima) quando lo scheduler mattutino o una nuova
    sincronizzazione PMS rilegge la prenotazione ancora marcata Room Only sul PMS.
    Le camere realmente cancellate, no-show o partite anticipatamente (escluse dal PMS in
    modalità `same_day_effective=True`) non vengono mai ripristinate.

    Args:
        report (BreakfastDayReport): Report giornaliero appena mappato dai dati grezzi del PMS.
        ledger_day (Optional[dict[str, Any]]): Record giornaliero letto da `BreakfastLedgerStore.get_day()`.
        same_day_effective (bool): Se `True`, indica il giro effettivo del mattino (es. 05:00).
        default_room_service_price (Optional[float]): Tariffa Room Service predefinita per rilevare override tariffari per camera.

    Returns:
        list[str]: Elenco dei numeri camera su cui sono stati applicati override/extra manuali.
    """
    if not ledger_day or not isinstance(ledger_day, dict):
        return []
    raw_entries = list(ledger_day.get("entries") or [])
    if not raw_entries:
        return []

    ref_rs_price = (
        float(default_room_service_price)
        if default_room_service_price is not None
        else float(ledger_day.get("room_service_price") or 20.0)
    )

    manual_regular_by_res: dict[str, dict[str, Any]] = {}
    manual_regular_by_room: dict[str, dict[str, Any]] = {}
    manual_rs_by_res: dict[str, dict[str, Any]] = {}
    manual_rs_by_room: dict[str, dict[str, Any]] = {}
    unlinked_manual_regulars: list[dict[str, Any]] = []
    unlinked_manual_rs: dict[str, dict[str, Any]] = {}

    for entry in raw_entries:
        src = str(entry.get("entry_source") or "").strip().lower()
        if src not in MANUAL_BREAKFAST_ENTRY_SOURCES:
            continue
        res_id = str(entry.get("reservation_id") or "").strip()
        r_key = normalize_breakfast_room_key(entry.get("room_number"))
        is_rs = bool(entry.get("is_room_service", False))
        if is_rs:
            if res_id:
                manual_rs_by_res[res_id] = entry
            if r_key:
                manual_rs_by_room[r_key] = entry
                if not res_id:
                    unlinked_manual_rs[r_key] = entry
        else:
            if res_id:
                manual_regular_by_res[res_id] = entry
            if r_key:
                manual_regular_by_room[r_key] = entry
            if not res_id and r_key:
                unlinked_manual_regulars.append(entry)

    if not (
        manual_regular_by_res
        or manual_regular_by_room
        or manual_rs_by_res
        or manual_rs_by_room
    ):
        return []

    excluded_keys = {
        normalize_breakfast_room_key(r.room_number)
        for r in (list(report.excluded_noshow_rooms) + list(report.excluded_early_checkout_rooms))
        if r.room_number
    }
    excluded_res_ids = {
        str(r.reservation_id or "").strip()
        for r in (list(report.excluded_noshow_rooms) + list(report.excluded_early_checkout_rooms))
        if str(r.reservation_id or "").strip()
    }

    applied_rooms: list[str] = []
    matched_room_keys: set[str] = set()

    for rm in report.rooms:
        res_id = str(rm.reservation_id or "").strip()
        r_key = normalize_breakfast_room_key(rm.room_number)
        if r_key:
            matched_room_keys.add(r_key)

        # Se una entry ha un reservation_id diverso da questa camera (es. camera riassegnata), non applicare
        reg_entry = manual_regular_by_res.get(res_id) if res_id else None
        if reg_entry is None and r_key in manual_regular_by_room:
            cand = manual_regular_by_room[r_key]
            cand_res = str(cand.get("reservation_id") or "").strip()
            if not cand_res or not res_id or cand_res == res_id:
                reg_entry = cand

        rs_entry = manual_rs_by_res.get(res_id) if res_id else None
        if rs_entry is None and r_key in manual_rs_by_room:
            cand_rs = manual_rs_by_room[r_key]
            cand_rs_res = str(cand_rs.get("reservation_id") or "").strip()
            if not cand_rs_res or not res_id or cand_rs_res == res_id:
                rs_entry = cand_rs

        if reg_entry is None and rs_entry is None:
            continue

        # Preserva lo stato originale proveniente dal PMS prima di sovrascrivere
        if rm.pms_has_breakfast_included is None:
            rm.pms_has_breakfast_included = bool(rm.has_breakfast_included)
        if rm.pms_adults_normal is None:
            rm.pms_adults_normal = int(rm.adults_normal)
        if rm.pms_children_normal is None:
            rm.pms_children_normal = int(rm.children_normal)
        if rm.pms_box_count is None:
            rm.pms_box_count = int(rm.box_count)
        if rm.pms_free_count is None:
            rm.pms_free_count = int(rm.free_count)
        if rm.pms_room_service is None:
            rm.pms_room_service = bool(rm.room_service)

        changed = False
        if reg_entry is not None:
            rm.adults_normal = max(0, int(reg_entry.get("adults_normal") or 0))
            rm.children_normal = max(0, int(reg_entry.get("children_normal") or 0))
            rm.box_count = max(0, int(reg_entry.get("box_count") or 0))
            rm.free_count = max(0, int(reg_entry.get("free_count") or 0))
            if rm.has_active_breakfast:
                rm.has_breakfast_included = True
            changed = True

        if rs_entry is not None and rm.has_active_breakfast:
            rm.room_service = True
            raw_rs_cost = rs_entry.get("total_cost")
            if raw_rs_cost is not None:
                rs_val = round(max(0.0, float(raw_rs_cost)), 2)
                if abs(rs_val - ref_rs_price) > 1e-6:
                    rm.room_service_price_override = rs_val
            changed = True

        if changed:
            rm.is_manual_override = True
            applied_rooms.append(rm.room_number)

    # Conserva eventuali camere walk-in / manuali senza reservation_id aggiunte manualmente
    for extra in unlinked_manual_regulars:
        r_num = str(extra.get("room_number") or "").strip()
        r_key = normalize_breakfast_room_key(r_num)
        if not r_key or r_key in matched_room_keys or r_key in excluded_keys:
            continue
        res_id = str(extra.get("reservation_id") or "").strip()
        if res_id and res_id in excluded_res_ids:
            continue
        a_cnt = max(0, int(extra.get("adults_normal") or 0))
        c_cnt = max(0, int(extra.get("children_normal") or 0))
        b_cnt = max(0, int(extra.get("box_count") or 0))
        f_cnt = max(0, int(extra.get("free_count") or 0))
        if (a_cnt + c_cnt + b_cnt + f_cnt) <= 0:
            continue
        rs_match = unlinked_manual_rs.get(r_key)
        rs_active = rs_match is not None
        rs_override: Optional[float] = None
        if rs_match is not None and rs_match.get("total_cost") is not None:
            rs_val = round(max(0.0, float(rs_match["total_cost"])), 2)
            if abs(rs_val - ref_rs_price) > 1e-6:
                rs_override = rs_val
        report.rooms.append(
            BreakfastRoomItem(
                room_number=r_num,
                reservation_id="",
                reservation_code=str(extra.get("reservation_code") or "").strip(),
                booker_name=str(extra.get("booker_name") or "Extra Manuale").strip(),
                guest_names=str(extra.get("guest_names") or extra.get("booker_name") or "").strip(),
                board_name=str(extra.get("board_name") or "Extra Manuale").strip(),
                has_breakfast_included=True,
                check_in_date=report.query_date,
                check_out_date=report.service_date,
                is_in_house=True,
                adults_normal=a_cnt,
                children_normal=c_cnt,
                box_count=b_cnt,
                free_count=f_cnt,
                infants_count=max(0, int(extra.get("infants_count") or 0)),
                room_service=rs_active,
                room_service_price_override=rs_override,
                room_pax_adults=max(a_cnt + b_cnt + f_cnt, 1),
                room_pax_children=c_cnt,
                meal_note=str(extra.get("meal_note") or "").strip(),
                is_manual_override=True,
                pms_has_breakfast_included=False,
            )
        )
        matched_room_keys.add(r_key)
        applied_rooms.append(r_num)

    if applied_rooms:
        report.rooms.sort(key=lambda r: _room_sort_key(r.room_number))
    return applied_rooms


def build_breakfast_pms_charges(
    report: BreakfastDayReport,
    *,
    adult_price: float = 12.0,
    child_price: float = 6.0,
    box_price: float = 6.0,
    room_service_price: float = 20.0,
    pos_mapping: Optional[dict[str, Any]] = None,
) -> tuple[list[Any], list[BreakfastRoomItem]]:
    """Costruisce l'elenco degli addebiti da inviare al conto PMS TeamSystem (`build_breakfast_pms_charges`).

    Regole di addebito:
    - **Prenotazioni Room Only** (`effective_pms_breakfast_included == False`):
      addebita tutte le colazioni effettive aggiunte dall'operatore (Adulti -> `'Colazione Extra'`,
      Bambini -> `'Colazione Extra Bambino'`, Box -> `'Breakfast Box'`, reparto `'Colazione Extra'`;
      i gratuiti `free_count` a 0 € non vengono addebitati) più eventuale **Room Service**
      (reparto `'Servizi'`, nome `'Room Service BB'`).
    - **Prenotazioni con colazione inclusa (B&B / HB / FB)** (`effective_pms_breakfast_included == True`):
      non addebita le colazioni incluse nel trattamento; addebita **esclusivamente** il supplemento
      **Room Service** (reparto `'Servizi'`, nome `'Room Service BB'`) se attivato.

    Args:
        report (BreakfastDayReport): Report giornaliero corrente modificato dall'operatore.
        adult_price (float): Tariffa unitaria colazione adulto in Euro.
        child_price (float): Tariffa unitaria colazione bambino in Euro.
        box_price (float): Tariffa unitaria Breakfast Box in Euro.
        room_service_price (float): Tariffa predefinita supplemento Room Service in Euro.
        pos_mapping (Optional[dict[str, Any]]): Eventuale mappatura POS opzionale (`pms_extra_breakfast_*`, `pms_room_service_*`).

    Returns:
        tuple[list[PmsBillChargeItem], list[BreakfastRoomItem]]: Coppia `(addebiti_pronti, camere_senza_id_pms)`.
    """
    from services.contracts.pms import PmsBillChargeItem

    charges: list[PmsBillChargeItem] = []
    unlinked_rooms: list[BreakfastRoomItem] = []

    ap = round(max(0.0, float(adult_price)), 2)
    cp = round(max(0.0, float(child_price)), 2)
    bp = round(max(0.0, float(box_price)), 2)
    rsp = round(max(0.0, float(room_service_price)), 2)

    pmap = pos_mapping if isinstance(pos_mapping, dict) else {}
    extra_prod_id = str(pmap.get("pms_extra_breakfast_product_id") or "").strip()
    extra_cat_id = str(pmap.get("pms_extra_breakfast_category_id") or "").strip()
    extra_cat_name = str(pmap.get("pms_extra_breakfast_category_name") or "").strip() or "Colazione Extra"
    extra_vat_id = str(pmap.get("pms_extra_breakfast_vat_id") or "").strip()
    extra_desc = str(pmap.get("pms_extra_breakfast_description") or "").strip()

    rs_prod_id = str(pmap.get("pms_room_service_product_id") or "").strip()
    rs_cat_id = str(pmap.get("pms_room_service_category_id") or "").strip()
    rs_cat_name = str(pmap.get("pms_room_service_category_name") or "").strip() or "Servizi"
    rs_vat_id = str(pmap.get("pms_room_service_vat_id") or "").strip()
    rs_desc = str(pmap.get("pms_room_service_description") or "").strip() or "Room Service BB"

    for rm in report.rooms:
        room_charges: list[PmsBillChargeItem] = []
        is_room_only_on_pms = not rm.effective_pms_breakfast_included

        if is_room_only_on_pms:
            if rm.adults_normal > 0 and ap > 0:
                room_charges.append(
                    PmsBillChargeItem(
                        charge_category_name=extra_cat_name,
                        description=extra_desc or "Colazione Extra",
                        unit_price_eur=ap,
                        quantity=int(rm.adults_normal),
                        competence_date=report.service_date,
                        room_number=rm.room_number,
                        reservation_id=str(rm.reservation_code or "").strip(),
                        reserved_resource_id=str(rm.reservation_id or "").strip(),
                        booker_name=rm.booker_name,
                        charge_category_id=extra_cat_id,
                        vat_id=extra_vat_id,
                        pms_product_id=extra_prod_id,
                    )
                )
            if rm.children_normal > 0 and cp > 0:
                room_charges.append(
                    PmsBillChargeItem(
                        charge_category_name=extra_cat_name,
                        description=f"{extra_desc} (Bambino)" if extra_desc else "Colazione Extra Bambino",
                        unit_price_eur=cp,
                        quantity=int(rm.children_normal),
                        competence_date=report.service_date,
                        room_number=rm.room_number,
                        reservation_id=str(rm.reservation_code or "").strip(),
                        reserved_resource_id=str(rm.reservation_id or "").strip(),
                        booker_name=rm.booker_name,
                        charge_category_id=extra_cat_id,
                        vat_id=extra_vat_id,
                        pms_product_id=extra_prod_id,
                    )
                )
            if rm.box_count > 0 and bp > 0:
                room_charges.append(
                    PmsBillChargeItem(
                        charge_category_name=extra_cat_name,
                        description="Breakfast Box",
                        unit_price_eur=bp,
                        quantity=int(rm.box_count),
                        competence_date=report.service_date,
                        room_number=rm.room_number,
                        reservation_id=str(rm.reservation_code or "").strip(),
                        reserved_resource_id=str(rm.reservation_id or "").strip(),
                        booker_name=rm.booker_name,
                        charge_category_id=extra_cat_id,
                        vat_id=extra_vat_id,
                    )
                )

        if rm.has_active_room_service:
            rs_unit = rm.effective_room_service_cost(rsp)
            if rs_unit > 0:
                room_charges.append(
                    PmsBillChargeItem(
                        charge_category_name=rs_cat_name,
                        description=rs_desc,
                        unit_price_eur=rs_unit,
                        quantity=1,
                        competence_date=report.service_date,
                        room_number=rm.room_number,
                        reservation_id=str(rm.reservation_code or "").strip(),
                        reserved_resource_id=str(rm.reservation_id or "").strip(),
                        booker_name=rm.booker_name,
                        charge_category_id=rs_cat_id,
                        vat_id=rs_vat_id,
                        pms_product_id=rs_prod_id,
                    )
                )

        if not room_charges:
            continue

        has_pms_link = bool(str(rm.reservation_code or "").strip() or str(rm.reservation_id or "").strip())
        if not has_pms_link:
            unlinked_rooms.append(rm)
            continue

        charges.extend(room_charges)

    return charges, unlinked_rooms


def build_breakfast_pms_removal_candidates(
    report: BreakfastDayReport,
    *,
    pos_mapping: Optional[dict[str, Any]] = None,
) -> list[Any]:
    """Costruisce l'elenco degli addebiti Room Service / Colazioni Extra potenzialmente rimovibili dal PMS (`build_breakfast_pms_removal_candidates`).

    Per ogni camera collegata al PMS, genera i candidati per le voci attualmente azzerate o disattivate
    (es. checkbox Room Service tolta o ospiti Room Only portati a 0), così da poterle verificare ed
    eliminare dai conti aperti su TeamSystem PMS.

    Args:
        report (BreakfastDayReport): Report giornaliero corrente modificato dall'operatore.
        pos_mapping (Optional[dict[str, Any]]): Eventuale mappatura POS (`pms_extra_breakfast_*`, `pms_room_service_*`).

    Returns:
        list[PmsBillChargeItem]: Elenco candidati da verificare/eliminare via `/bills/charges/delete`.
    """
    from services.contracts.pms import PmsBillChargeItem

    candidates: list[PmsBillChargeItem] = []
    pmap = pos_mapping if isinstance(pos_mapping, dict) else {}
    extra_cat_id = str(pmap.get("pms_extra_breakfast_category_id") or "").strip()
    extra_cat_name = str(pmap.get("pms_extra_breakfast_category_name") or "").strip() or "Colazione Extra"
    extra_desc = str(pmap.get("pms_extra_breakfast_description") or "").strip()
    extra_adult_desc = extra_desc or "Colazione Extra"
    extra_child_desc = f"{extra_desc} (Bambino)" if extra_desc else "Colazione Extra Bambino"

    rs_cat_id = str(pmap.get("pms_room_service_category_id") or "").strip()
    rs_cat_name = str(pmap.get("pms_room_service_category_name") or "").strip() or "Servizi"
    rs_desc = str(pmap.get("pms_room_service_description") or "").strip() or "Room Service BB"

    for rm in report.rooms:
        res_code_or_id = str(rm.reservation_code or "").strip()
        rr_id = str(rm.reservation_id or "").strip()
        if not (res_code_or_id or rr_id):
            continue

        if not rm.has_active_room_service:
            candidates.append(
                PmsBillChargeItem(
                    charge_category_name=rs_cat_name,
                    description=rs_desc,
                    unit_price_eur=0.0,
                    quantity=1,
                    competence_date=report.service_date,
                    room_number=rm.room_number,
                    reservation_id=res_code_or_id,
                    reserved_resource_id=rr_id,
                    booker_name=rm.booker_name,
                    charge_category_id=rs_cat_id,
                )
            )

        is_room_only_on_pms = not rm.effective_pms_breakfast_included
        if is_room_only_on_pms:
            if rm.adults_normal <= 0:
                candidates.append(
                    PmsBillChargeItem(
                        charge_category_name=extra_cat_name,
                        description=extra_adult_desc,
                        unit_price_eur=0.0,
                        quantity=1,
                        competence_date=report.service_date,
                        room_number=rm.room_number,
                        reservation_id=res_code_or_id,
                        reserved_resource_id=rr_id,
                        booker_name=rm.booker_name,
                        charge_category_id=extra_cat_id,
                    )
                )
            if rm.children_normal <= 0:
                candidates.append(
                    PmsBillChargeItem(
                        charge_category_name=extra_cat_name,
                        description=extra_child_desc,
                        unit_price_eur=0.0,
                        quantity=1,
                        competence_date=report.service_date,
                        room_number=rm.room_number,
                        reservation_id=res_code_or_id,
                        reserved_resource_id=rr_id,
                        booker_name=rm.booker_name,
                        charge_category_id=extra_cat_id,
                    )
                )
            if rm.box_count <= 0:
                candidates.append(
                    PmsBillChargeItem(
                        charge_category_name=extra_cat_name,
                        description="Breakfast Box",
                        unit_price_eur=0.0,
                        quantity=1,
                        competence_date=report.service_date,
                        room_number=rm.room_number,
                        reservation_id=res_code_or_id,
                        reserved_resource_id=rr_id,
                        booker_name=rm.booker_name,
                        charge_category_id=extra_cat_id,
                    )
                )

    return candidates
