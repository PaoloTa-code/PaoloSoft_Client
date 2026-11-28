"""Modulo `features/housekeeping/domain.py` dedicato a dominio (del modulo Situazione Governante)."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Optional

STATE_PARTENZA = "Partenza"
STATE_ARRIVO = "Arrivo"
STATE_PARTENZA_ARRIVO = "Partenza/Arrivo"
STATE_FERMATA = "Fermata"

VALID_HOUSEKEEPING_STATES: tuple[str, ...] = (
    STATE_PARTENZA,
    STATE_ARRIVO,
    STATE_PARTENZA_ARRIVO,
    STATE_FERMATA,
)

UNASSIGNED_ROOM = "?"

_ROOM_NUM_RE = re.compile(r"^(\d+)(.*)$")


def room_sort_key(room_number: str) -> tuple[int, int, str]:
    """Ordinamento naturale delle camere (003, 005, 108, 108A, 319) con '?' alla fine.

    Args:
        room_number (str): Parametro relativo a camera numero (`room_number`).

    Returns:
        tuple[int, int, str]: Collezione degli elementi estratti o elaborati.
    """
    cleaned = str(room_number or "").strip()
    if not cleaned or cleaned == UNASSIGNED_ROOM:
        return (2, 999999, cleaned)
    m = _ROOM_NUM_RE.match(cleaned)
    if m:
        return (0, int(m.group(1)), m.group(2).strip().upper())
    return (1, 0, cleaned.upper())


def format_guests_compact(adults: int, children: int, children_summary: str = "") -> str:
    """Formatta il conteggio ospiti per la stampa governante (es. '2', '3 (2A+1B)').

    Args:
        adults (int): Parametro relativo a adulti (`adults`).
        children (int): Parametro relativo a bambini (`children`).
        children_summary (str): Parametro relativo a bambini riepilogo (`children_summary`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    a = max(0, int(adults or 0))
    c = max(0, int(children or 0))
    total = a + c
    if total == 0:
        return "0"
    if c == 0:
        return str(total)
    detail = f"{a}A+{c}B"
    if children_summary:
        return f"{total} ({detail} · {children_summary})"
    return f"{total} ({detail})"


def _dedupe_parts(parts: list[str]) -> list[str]:
    """Esegue l'operazione di dedupe parti (`_dedupe_parts`) (del modulo Situazione Governante).

    Args:
        parts (list[str]): Parametro relativo a parti (`parts`).

    Returns:
        list[str]: Collezione degli elementi estratti o elaborati.
    """
    seen: set[str] = set()
    out: list[str] = []
    for part in parts:
        text = " ".join(str(part or "").split()).strip()
        if not text:
            continue
        norm = text.casefold()
        if norm in seen:
            continue
        seen.add(norm)
        out.append(text)
    return out


@dataclass
class HousekeepingRoomRow:
    """Singola riga per camera nella Situazione Governante.

    Attributes:
        status (str): Stato contabile, operativo o del documento.
        room_number (str): Parametro relativo a camera numero (`room_number`).
        is_unassigned (bool): Flag booleano di controllo per verifica non assegnate (`is_unassigned`).
        is_provisional_planning (bool): Flag booleano di controllo per verifica provisional Planning PMS (`is_provisional_planning`).
        is_technical_block (bool): Flag booleano di controllo per verifica tecnico blocco (`is_technical_block`).
        room_type_code (str): Stringa o testo per camera tipo codice (`room_type_code`).
        room_type_name (str): Stringa o testo per camera tipo nome (`room_type_name`).
        requested_room_type_code (str): Stringa o testo per requested camera tipo codice (`requested_room_type_code`).
        requested_room_type_name (str): Stringa o testo per requested camera tipo nome (`requested_room_type_name`).
        adults (int): Parametro relativo a adulti (`adults`).
        children (int): Parametro relativo a bambini (`children`).
        children_summary (str): Parametro relativo a bambini riepilogo (`children_summary`).
    """

    status: str  # "Partenza", "Fermata", "Arrivo", "Partenza/Arrivo"
    room_number: str  # es. "108", "005", oppure "?"
    is_unassigned: bool = False
    is_provisional_planning: bool = False
    is_technical_block: bool = False
    room_type_code: str = ""
    room_type_name: str = ""
    requested_room_type_code: str = ""
    requested_room_type_name: str = ""
    adults: int = 0
    children: int = 0
    children_summary: str = ""
    guest_count_estimated: bool = False
    # Uso esclusivamente interno/tooltip reception: mai stampato nel PDF governante.
    guest_name: str = ""
    reservation_id: str = ""
    reserved_resource_id: str = ""
    phase: str = ""
    arrival_date: Optional[date] = None
    departure_date: Optional[date] = None
    nights: int = 0
    board_code: str = ""
    board_name: str = ""
    origin_name: str = ""
    bed_layout: str = ""
    pms_housekeeping_note: str = ""
    manual_note: str = ""
    assigned_room_override: str = ""

    @property
    def effective_room_number(self) -> str:
        """Esegue l'operazione di effettivo camera numero (`effective_room_number`) di `HousekeepingRoomRow`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        override = (self.assigned_room_override or "").strip()
        return override if override else (self.room_number or UNASSIGNED_ROOM).strip()

    @property
    def effective_is_unassigned(self) -> bool:
        """Esegue l'operazione di effettivo verifica non assegnate (`effective_is_unassigned`) di `HousekeepingRoomRow`.

        Returns:
            bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
        """
        if (self.assigned_room_override or "").strip():
            return self.assigned_room_override.strip() == UNASSIGNED_ROOM
        return bool(self.is_unassigned or self.room_number.strip() == UNASSIGNED_ROOM)

    @property
    def total_guests(self) -> int:
        """Esegue l'operazione di totale ospiti (`total_guests`) di `HousekeepingRoomRow`.

        Returns:
            int: Valore numerico o monetario calcolato.
        """
        return max(0, int(self.adults or 0)) + max(0, int(self.children or 0))

    @property
    def guests_label(self) -> str:
        """Esegue l'operazione di ospiti etichetta (`guests_label`) di `HousekeepingRoomRow`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if self.is_technical_block and self.total_guests == 0:
            return "-"
        return format_guests_compact(self.adults, self.children, self.children_summary)

    @property
    def room_type_display(self) -> str:
        """Esegue l'operazione di camera tipo visualizzazione (`room_type_display`) di `HousekeepingRoomRow`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        base = self.room_type_name.strip() or self.room_type_code.strip() or "-"
        if (
            self.requested_room_type_code
            and self.room_type_code
            and self.requested_room_type_code != self.room_type_code
        ):
            req_lbl = self.requested_room_type_name.strip() or self.requested_room_type_code
            return f"{base} (prenotata: {req_lbl})"
        return base

    @property
    def room_type_short(self) -> str:
        """Esegue l'operazione di camera tipo short (`room_type_short`) di `HousekeepingRoomRow`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        return self.room_type_code.strip() or self.room_type_name.strip() or "-"

    @property
    def stay_dates_label(self) -> str:
        """Esegue l'operazione di soggiorno date etichetta (`stay_dates_label`) di `HousekeepingRoomRow`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if self.arrival_date and self.departure_date:
            eff_nights = self.nights if self.nights > 0 else max(0, (self.departure_date - self.arrival_date).days)
            nights_txt = f" ({eff_nights}n)" if eff_nights > 0 else ""
            return (
                f"{self.arrival_date.strftime('%d/%m')} -> "
                f"{self.departure_date.strftime('%d/%m')}{nights_txt}"
            )
        if self.arrival_date:
            return f"In: {self.arrival_date.strftime('%d/%m')}"
        if self.departure_date:
            return f"Out: {self.departure_date.strftime('%d/%m')}"
        return ""

    @property
    def combined_note(self) -> str:
        """Esegue l'operazione di combined nota (`combined_note`) di `HousekeepingRoomRow`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        parts: list[str] = []
        if self.bed_layout.strip():
            parts.append(f"Letti: {self.bed_layout.strip()}")
        if self.pms_housekeeping_note.strip():
            parts.append(self.pms_housekeeping_note.strip())
        if self.manual_note.strip():
            parts.append(self.manual_note.strip())
        return " | ".join(_dedupe_parts(parts))


@dataclass
class HousekeepingMaintenanceRow:
    """Camera in manutenzione / blocco lungo da ResourceHousekeeping.unavailabilities.

    Attributes:
        room_number (str): Parametro relativo a camera numero (`room_number`).
        room_type_code (str): Stringa o testo per camera tipo codice (`room_type_code`).
        room_type_name (str): Stringa o testo per camera tipo nome (`room_type_name`).
        housekeeper_note (str): Stringa o testo per housekeeper nota (`housekeeper_note`).
        reason (str): Parametro relativo a motivazione (`reason`).
        note (str): Parametro relativo a nota (`note`).
        start_date (Optional[date]): Data iniziale dell'intervallo temporale richiesto.
        end_date (Optional[date]): Data finale dell'intervallo temporale richiesto.
    """

    room_number: str
    room_type_code: str = ""
    room_type_name: str = ""
    housekeeper_note: str = ""
    reason: str = ""
    note: str = ""
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @property
    def period_label(self) -> str:
        """Esegue l'operazione di periodo di soggiorno etichetta (`period_label`) di `HousekeepingMaintenanceRow`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if self.start_date and self.end_date:
            return f"{self.start_date.strftime('%d/%m/%Y')} -> {self.end_date.strftime('%d/%m/%Y')}"
        if self.start_date:
            return f"dal {self.start_date.strftime('%d/%m/%Y')}"
        return ""


@dataclass
class HousekeepingReport:
    """Documento completo Situazione Governante per una singola data.

    Attributes:
        report_date (date): Data o timestamp di riferimento per report data (`report_date`).
        hotel_name (str): Denominazione della struttura alberghiera.
        active_hotel_date (Optional[date]): Data o timestamp di riferimento per attivo hotel data (`active_hotel_date`).
        source (str): Parametro relativo a sorgente (`source`).
        generated_at (Optional[datetime]): Data o timestamp di riferimento per generato at (`generated_at`).
        rows (list[HousekeepingRoomRow]): Parametro relativo a righe (`rows`).
        maintenance_rows (list[HousekeepingMaintenanceRow]): Parametro relativo a manutenzione / fuori servizio righe (`maintenance_rows`).
        total_physical_rooms (int): Parametro relativo a totale fisico camere (`total_physical_rooms`).
    """

    report_date: date
    hotel_name: str
    active_hotel_date: Optional[date] = None
    source: str = "unknown"
    generated_at: Optional[datetime] = None
    rows: list[HousekeepingRoomRow] = field(default_factory=list)
    maintenance_rows: list[HousekeepingMaintenanceRow] = field(default_factory=list)
    total_physical_rooms: int = 0

    def rows_for_status(self, status: str) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di righe per stato (`rows_for_status`) di `HousekeepingReport`.

        Args:
            status (str): Stato contabile, operativo o del documento.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        filtered = [r for r in self.rows if r.status == status]
        return sorted(
            filtered,
            key=lambda r: (
                room_sort_key(r.effective_room_number),
                r.room_type_code,
                r.reserved_resource_id,
            ),
        )

    @property
    def partenza_rows(self) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di partenza righe (`partenza_rows`) di `HousekeepingReport`.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        return self.rows_for_status(STATE_PARTENZA)

    @property
    def arrivo_rows(self) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di arrivo righe (`arrivo_rows`) di `HousekeepingReport`.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        return self.rows_for_status(STATE_ARRIVO)

    @property
    def partenza_arrivo_rows(self) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di partenza arrivo righe (`partenza_arrivo_rows`) di `HousekeepingReport`.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        return self.rows_for_status(STATE_PARTENZA_ARRIVO)

    @property
    def fermata_rows(self) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di fermata righe (`fermata_rows`) di `HousekeepingReport`.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        return self.rows_for_status(STATE_FERMATA)

    @property
    def unassigned_rows(self) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di non assegnate righe (`unassigned_rows`) di `HousekeepingReport`.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        return [r for r in self.all_sorted_rows if r.effective_is_unassigned]

    @property
    def provisional_planning_rows(self) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di provisional Planning PMS righe (`provisional_planning_rows`) di `HousekeepingReport`.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        return [r for r in self.all_sorted_rows if r.is_provisional_planning]

    @property
    def all_sorted_rows(self) -> list[HousekeepingRoomRow]:
        """Esegue l'operazione di tutti gli elementi ordinato righe (`all_sorted_rows`) di `HousekeepingReport`.

        Returns:
            list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
        """
        return sorted(
            self.rows,
            key=lambda r: (
                room_sort_key(r.effective_room_number),
                VALID_HOUSEKEEPING_STATES.index(r.status)
                if r.status in VALID_HOUSEKEEPING_STATES
                else 99,
                r.reserved_resource_id,
            ),
        )

    def content_fingerprint(self, *, include_maintenance: bool = True) -> str:
        """Esegue l'operazione di contenuto fingerprint (`content_fingerprint`) di `HousekeepingReport`.

        Args:
            include_maintenance (bool): Se `True`, include nel report anche le camere fuori servizio o in manutenzione.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        room_entries = [
            {
                "room": r.effective_room_number,
                "status": r.status,
                "type": r.room_type_code,
                "req_type": r.requested_room_type_code,
                "adults": int(r.adults or 0),
                "children": int(r.children or 0),
                "children_summary": str(r.children_summary or "").strip(),
                "stay": r.stay_dates_label,
                "note": r.combined_note,
            }
            for r in self.all_sorted_rows
        ]
        maint_entries = []
        if include_maintenance:
            sorted_maint = sorted(
                self.maintenance_rows,
                key=lambda m: (room_sort_key(m.room_number), m.period_label),
            )
            maint_entries = [
                {
                    "room": str(m.room_number or "").strip(),
                    "type": str(m.room_type_code or "").strip(),
                    "period": m.period_label,
                    "reason": " ".join(str(m.reason or "").split()),
                    "note": " ".join(str(m.note or "").split()),
                    "hk_note": " ".join(str(m.housekeeper_note or "").split()),
                }
                for m in sorted_maint
            ]
        payload = {
            "report_date": self.report_date.isoformat(),
            "include_maintenance": bool(include_maintenance),
            "rows": room_entries,
            "maintenance_rows": maint_entries,
        }
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()
