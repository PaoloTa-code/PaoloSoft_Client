"""Modulo `features/housekeeping/pms_mapper.py` dedicato a PMS TeamSystem mapper (del modulo Situazione Governante)."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from services.contracts.pms import RawHousekeepingSnapshot

from features.housekeeping.domain import (
    STATE_ARRIVO,
    STATE_FERMATA,
    STATE_PARTENZA,
    STATE_PARTENZA_ARRIVO,
    UNASSIGNED_ROOM,
    HousekeepingMaintenanceRow,
    HousekeepingReport,
    HousekeepingRoomRow,
    room_sort_key,
)
from features.housekeeping.room_tetris import (
    _build_resource_type_index,
    _extract_localized_text,
    _extract_rt_code_and_name,
    _is_non_overnight_or_canceled,
    _is_residence_resource_type,
    _parse_date,
    resolve_planning_room_tetris,
)


def _pick_occupancy_for_date(
    ros: list[dict[str, Any]],
    raw_role: str,
    query_date: date,
) -> dict[str, Any]:
    """Esegue l'operazione di pick occupazione per data (`_pick_occupancy_for_date`) (del modulo Situazione Governante).

    Args:
        ros (list[dict[str, Any]]): Parametro relativo a ros (`ros`).
        raw_role (str): Parametro relativo a grezzo ruolo (`raw_role`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    valid_ros = [ro for ro in (ros or []) if isinstance(ro, dict)]
    if not valid_ros:
        return {}
    if len(valid_ros) == 1:
        return valid_ros[0]

    for ro in valid_ros:
        rs = _parse_date(ro.get("start"))
        re_d = _parse_date(ro.get("end"))
        if rs is None or re_d is None:
            continue
        if raw_role == "P" and re_d == query_date:
            return ro
        if raw_role == "A" and rs == query_date:
            return ro
        if raw_role == "F" and rs <= query_date < re_d:
            return ro
    return valid_ros[-1] if raw_role == "P" else valid_ros[0]


def _expand_occupancies_for_date(
    ros: list[dict[str, Any]],
    start_d: date,
    end_d: date,
    query_date: date,
) -> list[tuple[str, str, dict[str, Any]]]:
    """Esegue l'operazione di expand occupancies per data (`_expand_occupancies_for_date`) (del modulo Situazione Governante).

    Args:
        ros (list[dict[str, Any]]): Parametro relativo a ros (`ros`).
        start_d (date): Parametro relativo a avvio d (`start_d`).
        end_d (date): Parametro relativo a fine d (`end_d`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.

    Returns:
        list[tuple[str, str, dict[str, Any]]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    if end_d == query_date:
        return [("P", STATE_PARTENZA, _pick_occupancy_for_date(ros, "P", query_date))]
    if start_d == query_date:
        return [("A", STATE_ARRIVO, _pick_occupancy_for_date(ros, "A", query_date))]
    if start_d < query_date < end_d:
        valid_ros = [ro for ro in (ros or []) if isinstance(ro, dict)]
        if len(valid_ros) >= 2:
            dep_ros: list[dict[str, Any]] = []
            arr_ros: list[dict[str, Any]] = []
            for ro in valid_ros:
                rs = _parse_date(ro.get("start"))
                re_d = _parse_date(ro.get("end"))
                if re_d == query_date and (rs is None or rs < re_d):
                    dep_ros.append(ro)
                if rs == query_date and (re_d is None or rs < re_d):
                    arr_ros.append(ro)
            if dep_ros and arr_ros:
                dep_ro = dep_ros[-1]
                arr_ro = arr_ros[0]
                dep_res = dep_ro.get("resource") if isinstance(dep_ro.get("resource"), dict) else {}
                arr_res = arr_ro.get("resource") if isinstance(arr_ro.get("resource"), dict) else {}
                dep_code = str(dep_res.get("code") or "").strip()
                arr_code = str(arr_res.get("code") or "").strip()
                if dep_code and arr_code and dep_code == arr_code:
                    return [("F", STATE_FERMATA, arr_ro)]
                return [
                    ("P", STATE_PARTENZA, dep_ro),
                    ("A", STATE_ARRIVO, arr_ro),
                ]
        return [("F", STATE_FERMATA, _pick_occupancy_for_date(ros, "F", query_date))]
    return []


def _age_on_date(birth_date_val: Any, ref_date: date) -> Optional[int]:
    """Esegue l'operazione di età su data (`_age_on_date`) (del modulo Situazione Governante).

    Args:
        birth_date_val (Any): Parametro relativo a birth data valore (`birth_date_val`).
        ref_date (date): Data o timestamp di riferimento per riferimento data (`ref_date`).

    Returns:
        Optional[int]: Valore numerico o monetario calcolato.
    """
    bd = _parse_date(birth_date_val)
    if bd is None:
        return None
    years = ref_date.year - bd.year - ((ref_date.month, ref_date.day) < (bd.month, bd.day))
    return max(0, years)


def _select_active_guest_occupancies(
    guest_occs: list[dict[str, Any]],
    rr: dict[str, Any],
    query_date: date,
) -> list[dict[str, Any]]:
    """Filtra `guestOccupancies` agli ospiti effettivamente presenti su `query_date` quando i campi `start`/`end` dell'ospite sono valorizzati; in caso contrario mantiene tutti i record.

    Args:
        guest_occs (list[dict[str, Any]]): Parametro relativo a ospite occs (`guest_occs`).
        rr (dict[str, Any]): Parametro relativo a rr (`rr`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.

    Returns:
        list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    if not guest_occs:
        return []
    rr_end = _parse_date(rr.get("end"))
    is_departure_room = rr_end is not None and rr_end == query_date

    dated_matches: list[dict[str, Any]] = []
    has_any_dates = False
    for go in guest_occs:
        gs = _parse_date(go.get("start"))
        ge = _parse_date(go.get("end"))
        if gs is None and ge is None:
            continue
        has_any_dates = True
        if is_departure_room:
            if (gs is None or gs < query_date) and (ge is None or query_date <= ge):
                dated_matches.append(go)
        else:
            if (gs is None or gs <= query_date) and (ge is None or query_date < ge):
                dated_matches.append(go)

    if has_any_dates and dated_matches:
        return dated_matches
    return guest_occs


_PRE_CHECKIN_PHASES = frozenset({"RESERVATION", "OPTION", "OPZIONE", "CONFIRMED", "BOOKED"})


def _resolve_guests(
    rr: dict[str, Any],
    query_date: date,
) -> tuple[int, int, str, bool]:
    """Individua e risolve ospiti (`_resolve_guests`) (del modulo Situazione Governante).

    Args:
        rr (dict[str, Any]): Parametro relativo a rr (`rr`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.

    Returns:
        tuple[int, int, str, bool]: Collezione degli elementi estratti o elaborati.
    """
    hdr_adults = max(0, int(rr.get("adults") or 0))
    hdr_children = max(0, int(rr.get("children") or 0))
    phase = str(rr.get("phase") or "").strip().upper()
    raw_guest_occs = [go for go in (rr.get("guestOccupancies") or []) if isinstance(go, dict)]
    guest_occs = _select_active_guest_occupancies(raw_guest_occs, rr, query_date)

    child_labels: list[str] = []
    total_co_children = 0
    for co in rr.get("childOccupancies") or []:
        if not isinstance(co, dict):
            continue
        qty = int(co.get("quantity") or 0)
        if qty <= 0:
            continue
        total_co_children += qty
        child_obj = co.get("child") or {}
        tax_label = _extract_localized_text(child_obj.get("taxonomy"))
        if tax_label:
            child_labels.append(f"{qty} {tax_label}" if qty > 1 else tax_label)

    children_summary = ", ".join(child_labels)

    if guest_occs:
        kids = 0
        adults = 0
        for go in guest_occs:
            guest = go.get("guest") or {}
            person = guest.get("person") or {}
            age = _age_on_date(person.get("birthDate"), query_date)
            go_type = str(go.get("type") or "").upper()
            is_explicit_child = any(tok in go_type for tok in ("CHILD", "BAMBIN", "INFANT", "NEONAT"))
            if age is not None:
                if age < 18:
                    kids += 1
                else:
                    adults += 1
            elif is_explicit_child:
                kids += 1
            else:
                adults += 1
        target_children = max(hdr_children, total_co_children)
        target_total = max(hdr_adults + target_children, hdr_adults + hdr_children)
        guest_total = adults + kids
        estimated = False
        if phase in _PRE_CHECKIN_PHASES and 0 < guest_total < target_total:
            missing = target_total - guest_total
            add_kids = min(missing, max(0, target_children - kids))
            add_adults = min(missing - add_kids, max(0, hdr_adults - adults))
            remainder = missing - add_kids - add_adults
            if remainder > 0:
                add_adults += remainder
            kids += add_kids
            adults += add_adults
            estimated = True
        effective_summary = children_summary if kids > 0 else ""
        return adults, kids, effective_summary, estimated

    return hdr_adults, hdr_children, children_summary, (hdr_adults + hdr_children == 0)


_STAY_HOUSEKEEPING_NOTE_TYPES = frozenset({"HOUSEKEEPING", "CLEANING"})


def _collect_stay_housekeeping_notes(
    rr: dict[str, Any],
    *,
    extra_notes: Optional[list[Any]] = None,
) -> list[str]:
    """Analizza ed estrae soggiorno Situazione Governante note (`_collect_stay_housekeeping_notes`) (del modulo Situazione Governante).

    Args:
        rr (dict[str, Any]): Parametro relativo a rr (`rr`).
        extra_notes (Optional[list[Any]]): Parametro relativo a aggiuntivo note (`extra_notes`).

    Returns:
        list[str]: Collezione degli elementi estratti o elaborati.
    """
    notes: list[str] = []
    for source_list in (
        rr.get("notes") or [],
        (rr.get("reservation") or {}).get("notes") or [],
        extra_notes or [],
    ):
        for note_obj in source_list:
            if not isinstance(note_obj, dict):
                continue
            if str(note_obj.get("type") or "").strip().upper() in _STAY_HOUSEKEEPING_NOTE_TYPES:
                desc = " ".join(str(note_obj.get("description") or "").split()).strip()
                if desc:
                    notes.append(desc)
    return _dedupe_str_list(notes)


def _dedupe_str_list(items: list[str]) -> list[str]:
    """Esegue l'operazione di dedupe stringa elenco (`_dedupe_str_list`) (del modulo Situazione Governante).

    Args:
        items (list[str]): Parametro relativo a elementi (`items`).

    Returns:
        list[str]: Collezione degli elementi estratti o elaborati.
    """
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        clean = " ".join(str(item or "").split()).strip()
        if not clean:
            continue
        low = clean.casefold()
        if low not in seen:
            seen.add(low)
            out.append(clean)
    return out


def _extract_bed_layout(clean_entry: Optional[dict[str, Any]], rr_id: str) -> str:
    """Analizza ed estrae letto allestimento / layout (`_extract_bed_layout`) (del modulo Situazione Governante).

    Args:
        clean_entry (Optional[dict[str, Any]]): Parametro relativo a pulizia voce (`clean_entry`).
        rr_id (str): Identificativo univoco relativo a rr (`rr_id`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not clean_entry:
        return ""
    clean_rr = clean_entry.get("reservedResource") or {}
    clean_rr_id = str(clean_rr.get("id") or "").strip() if isinstance(clean_rr, dict) else ""
    if isinstance(clean_rr, dict) and ((rr_id and clean_rr_id == rr_id) or (not rr_id and not clean_rr_id)):
        for ro_cl in clean_rr.get("resourceOccupancies") or []:
            if not isinstance(ro_cl, dict):
                continue
            rr_layout = _extract_localized_text(
                (ro_cl.get("reservedResourceLayout") or {}).get("description")
            )
            if rr_layout:
                return rr_layout
    return _extract_localized_text((clean_entry.get("layout") or {}).get("description"))


def _format_board(charge_cat: Any) -> tuple[str, str]:
    """Formatta e genera l'output per trattamento (`_format_board`) (del modulo Situazione Governante).

    Args:
        charge_cat (Any): Parametro relativo a charge cat (`charge_cat`).

    Returns:
        tuple[str, str]: Collezione degli elementi estratti o elaborati.
    """
    if not isinstance(charge_cat, dict):
        return "", ""
    code = str(charge_cat.get("code") or "").strip()
    name = str(charge_cat.get("name") or "").strip()
    if code:
        return code, name
    b = bool(charge_cat.get("breakfastIncluded"))
    l = bool(charge_cat.get("lunchIncluded"))
    d = bool(charge_cat.get("dinnerIncluded"))
    if b and l and d:
        code = "FB"
    elif b and (l or d):
        code = "HB"
    elif b:
        code = "BB"
    else:
        code = "RO"
    return code, name


def _collect_physical_and_technical_movements(
    snapshot: RawHousekeepingSnapshot,
    rt_index: dict[str, dict[str, Any]],
    query_date: date,
) -> tuple[
    dict[tuple[str, str], dict[str, Any]],
    dict[str, dict[str, Any]],
    set[str],
    list[HousekeepingMaintenanceRow],
    list[tuple[str, HousekeepingRoomRow]],
]:
    """Analizza ed estrae fisico e tecnico movimenti camere (`_collect_physical_and_technical_movements`) (del modulo Situazione Governante).

    Args:
        snapshot (RawHousekeepingSnapshot): Snapshot grezzo dei dati estratti dal PMS TeamSystem.
        rt_index (dict[str, dict[str, Any]]): Valore numerico o indice per tipologia risorsa (ResourceType) indice (`rt_index`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.

    Returns:
        tuple[dict[tuple[str, str], dict[str, Any]], dict[str, dict[str, Any]], set[str], list[HousekeepingMaintenanceRow], list[tuple[str, HousekeepingRoomRow]]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    clean_by_code_rr: dict[tuple[str, str], dict[str, Any]] = {}
    clean_by_code: dict[str, dict[str, Any]] = {}
    physical_room_codes: set[str] = set()
    maintenance_rows: list[HousekeepingMaintenanceRow] = []
    technical_movements: list[tuple[str, HousekeepingRoomRow]] = []

    for cl in snapshot.raw_cleaning_resources or ():
        if not isinstance(cl, dict):
            continue
        code = str(cl.get("code") or "").strip()
        if not code:
            continue

        rt_obj = cl.get("resourceType")
        if not isinstance(rt_obj, dict) or rt_obj.get("timeConfiguration") is not None:
            continue
        if _is_residence_resource_type(rt_obj, rt_index):
            continue

        physical_room_codes.add(code)
        clean_by_code.setdefault(code, cl)
        cl_rr = cl.get("reservedResource") or {}
        if isinstance(cl_rr, dict) and cl_rr.get("id"):
            clean_by_code_rr[(code, str(cl_rr["id"]))] = cl

        rt_code, rt_name = _extract_rt_code_and_name(rt_obj, rt_index)
        room_hk_note = " ".join(str(cl.get("housekeeperNote") or "").split()).strip()

        for unav in cl.get("unavailabilities") or []:
            if not isinstance(unav, dict):
                continue
            u_start = _parse_date(unav.get("start"))
            u_end = _parse_date(unav.get("end"))
            if not u_start or not u_end or u_start > u_end:
                continue

            desc = " · ".join(
                _dedupe_str_list(
                    [
                        str(unav.get("name") or ""),
                        str(unav.get("note") or ""),
                        room_hk_note,
                    ]
                )
            )
            if u_end == query_date:
                role, status_lbl, note_lbl = (
                    "P",
                    STATE_PARTENZA,
                    (f"Manutenzione: {desc}" if desc else "Manutenzione"),
                )
            elif u_start == query_date and u_start < u_end:
                role, status_lbl, note_lbl = (
                    "A",
                    STATE_ARRIVO,
                    (f"Manutenzione/Blocco: {desc}" if desc else "Manutenzione/Blocco"),
                )
            elif u_start < query_date < u_end:
                role, status_lbl, note_lbl = (
                    "F",
                    STATE_FERMATA,
                    (f"Manutenzione/Blocco: {desc}" if desc else "Manutenzione/Blocco"),
                )
            else:
                continue

            technical_movements.append(
                (
                    role,
                    HousekeepingRoomRow(
                        status=status_lbl,
                        room_number=code,
                        is_technical_block=True,
                        room_type_code=rt_code,
                        room_type_name=rt_name,
                        arrival_date=u_start,
                        departure_date=u_end,
                        nights=max(0, (u_end - u_start).days),
                        pms_housekeeping_note=note_lbl,
                    ),
                )
            )

    return clean_by_code_rr, clean_by_code, physical_room_codes, maintenance_rows, technical_movements


def _build_reservation_movement_row(
    rr: dict[str, Any],
    state_label: str,
    ro: dict[str, Any],
    *,
    start_d: date,
    end_d: date,
    adults: int,
    children: int,
    children_summary: str,
    estimated: bool,
    guest_name: str,
    board_code: str,
    board_name: str,
    origin_name: str,
    rt_index: dict[str, dict[str, Any]],
    tetris_assignments: dict[str, str],
    clean_by_code_rr: dict[tuple[str, str], dict[str, Any]],
    clean_by_code: dict[str, dict[str, Any]],
) -> HousekeepingRoomRow:
    """Costruisce e restituisce prenotazione movimento camera riga (`_build_reservation_movement_row`) (del modulo Situazione Governante).

    Args:
        rr (dict[str, Any]): Parametro relativo a rr (`rr`).
        state_label (str): Stringa o testo per stato etichetta (`state_label`).
        ro (dict[str, Any]): Parametro relativo a ro (`ro`).
        start_d (date): Parametro relativo a avvio d (`start_d`).
        end_d (date): Parametro relativo a fine d (`end_d`).
        adults (int): Parametro relativo a adulti (`adults`).
        children (int): Parametro relativo a bambini (`children`).
        children_summary (str): Parametro relativo a bambini riepilogo (`children_summary`).
        estimated (bool): Parametro relativo a estimated (`estimated`).
        guest_name (str): Stringa o testo per ospite nome (`guest_name`).
        board_code (str): Stringa o testo per trattamento codice (`board_code`).
        board_name (str): Stringa o testo per trattamento nome (`board_name`).
        origin_name (str): Stringa o testo per origine nome (`origin_name`).
        rt_index (dict[str, dict[str, Any]]): Valore numerico o indice per tipologia risorsa (ResourceType) indice (`rt_index`).
        tetris_assignments (dict[str, str]): Parametro relativo a algoritmo RoomTetris assegnazioni (`tetris_assignments`).
        clean_by_code_rr (dict[tuple[str, str], dict[str, Any]]): Parametro relativo a pulizia per codice rr (`clean_by_code_rr`).
        clean_by_code (dict[str, dict[str, Any]]): Stringa o testo per pulizia per codice (`clean_by_code`).

    Returns:
        HousekeepingRoomRow: Istanza di `HousekeepingRoomRow` risultante dall'esecuzione.
    """
    rr_id = str(rr.get("id") or "").strip()
    res_obj = ro.get("resource") if isinstance(ro, dict) else None
    has_fixed_room = isinstance(res_obj, dict) and bool(str(res_obj.get("code") or "").strip())

    is_provisional = False
    is_unassigned = False
    if has_fixed_room:
        room_number = str(res_obj["code"]).strip()
    elif rr_id in tetris_assignments:
        room_number = tetris_assignments[rr_id]
        is_provisional = True
    else:
        room_number = UNASSIGNED_ROOM
        is_unassigned = True

    clean_exact = (
        clean_by_code_rr.get((room_number, rr_id))
        if (rr_id and not is_unassigned)
        else None
    )
    clean_entry = (
        clean_exact or clean_by_code.get(room_number)
        if not is_unassigned
        else None
    )

    assigned_code, assigned_name = _extract_rt_code_and_name(
        ro.get("assignedResourceType") if isinstance(ro, dict) else None,
        rt_index,
    )
    if (not assigned_code or not assigned_name) and clean_entry:
        cl_code, cl_name = _extract_rt_code_and_name(clean_entry.get("resourceType"), rt_index)
        assigned_code = assigned_code or cl_code
        assigned_name = assigned_name or cl_name

    req_code, req_name = _extract_rt_code_and_name(
        ro.get("reservedResourceType") if isinstance(ro, dict) else None,
        rt_index,
        fallback_id=ro.get("reservedResourceTypeId") if isinstance(ro, dict) else None,
    )
    assigned_code = assigned_code or req_code
    assigned_name = assigned_name or req_name

    extra_clean_notes = (
        ((clean_exact.get("reservedResource") or {}).get("notes") or [])
        if isinstance(clean_exact, dict)
        else []
    )
    stay_notes = _collect_stay_housekeeping_notes(rr, extra_notes=extra_clean_notes)
    room_hk_note = (
        " ".join(str((clean_entry or {}).get("housekeeperNote") or "").split()).strip()
        if not is_unassigned
        else ""
    )
    all_notes = _dedupe_str_list([*stay_notes, room_hk_note])
    bed_layout = _extract_bed_layout(clean_entry, rr_id) if not is_unassigned else ""
    reservation = rr.get("reservation") or {}

    return HousekeepingRoomRow(
        status=state_label,
        room_number=room_number,
        is_unassigned=is_unassigned,
        is_provisional_planning=is_provisional,
        room_type_code=assigned_code,
        room_type_name=assigned_name,
        requested_room_type_code=req_code,
        requested_room_type_name=req_name,
        adults=adults,
        children=children,
        children_summary=children_summary,
        guest_count_estimated=estimated,
        guest_name=guest_name,
        reservation_id=str(reservation.get("id") or "").strip(),
        reserved_resource_id=rr_id,
        phase=str(rr.get("phase") or "").strip(),
        arrival_date=start_d,
        departure_date=end_d,
        nights=max(0, (end_d - start_d).days),
        board_code=board_code,
        board_name=board_name,
        origin_name=origin_name,
        bed_layout=bed_layout,
        pms_housekeeping_note=" · ".join(all_notes),
    )


def _collect_reservation_movements(
    snapshot: RawHousekeepingSnapshot,
    rt_index: dict[str, dict[str, Any]],
    tetris_assignments: dict[str, str],
    clean_by_code_rr: dict[tuple[str, str], dict[str, Any]],
    clean_by_code: dict[str, dict[str, Any]],
    query_date: date,
) -> list[tuple[str, HousekeepingRoomRow]]:
    """Analizza ed estrae prenotazione movimenti camere (`_collect_reservation_movements`) (del modulo Situazione Governante).

    Args:
        snapshot (RawHousekeepingSnapshot): Snapshot grezzo dei dati estratti dal PMS TeamSystem.
        rt_index (dict[str, dict[str, Any]]): Valore numerico o indice per tipologia risorsa (ResourceType) indice (`rt_index`).
        tetris_assignments (dict[str, str]): Parametro relativo a algoritmo RoomTetris assegnazioni (`tetris_assignments`).
        clean_by_code_rr (dict[tuple[str, str], dict[str, Any]]): Parametro relativo a pulizia per codice rr (`clean_by_code_rr`).
        clean_by_code (dict[str, dict[str, Any]]): Stringa o testo per pulizia per codice (`clean_by_code`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.

    Returns:
        list[tuple[str, HousekeepingRoomRow]]: Collezione degli elementi estratti o elaborati.
    """
    movements: list[tuple[str, HousekeepingRoomRow]] = []
    for rr in snapshot.raw_reserved_resources or ():
        if not isinstance(rr, dict) or _is_non_overnight_or_canceled(rr):
            continue

        start_d = _parse_date(rr.get("start"))
        end_d = _parse_date(rr.get("end"))
        if start_d is None or end_d is None:
            continue

        occ_entries = _expand_occupancies_for_date(
            rr.get("resourceOccupancies") or [], start_d, end_d, query_date
        )
        if not occ_entries:
            continue

        adults, children, children_summary, estimated = _resolve_guests(rr, query_date)
        reservation = rr.get("reservation") or {}
        main_guest = (reservation.get("reference") or {}).get("mainGuest") or {}
        guest_name = " ".join(str(main_guest.get("name") or "").split()).strip()
        portal_name = " ".join(
            str((((reservation.get("portalInfo") or {}).get("portal") or {}).get("name")) or "").split()
        ).strip()
        origin_name = portal_name or " ".join(
            str(((reservation.get("origin") or {}).get("name")) or "").split()
        ).strip()
        board_code, board_name = _format_board(rr.get("chargeCategory"))

        for raw_role, state_label, ro in occ_entries:
            if isinstance(ro, dict) and _is_residence_resource_type(
                ro.get("assignedResourceType") or ro.get("reservedResourceType"),
                rt_index,
                fallback_id=ro.get("reservedResourceTypeId"),
            ):
                continue
            row = _build_reservation_movement_row(
                rr,
                state_label,
                ro,
                start_d=start_d,
                end_d=end_d,
                adults=adults,
                children=children,
                children_summary=children_summary,
                estimated=estimated,
                guest_name=guest_name,
                board_code=board_code,
                board_name=board_name,
                origin_name=origin_name,
                rt_index=rt_index,
                tetris_assignments=tetris_assignments,
                clean_by_code_rr=clean_by_code_rr,
                clean_by_code=clean_by_code,
            )
            movements.append((raw_role, row))

    return movements


def _merge_same_role_rows(items: list[HousekeepingRoomRow]) -> HousekeepingRoomRow:
    """Normalizza e trasforma medesimo ruolo righe (`_merge_same_role_rows`) (del modulo Situazione Governante).

    Args:
        items (list[HousekeepingRoomRow]): Parametro relativo a elementi (`items`).

    Returns:
        HousekeepingRoomRow: Istanza di `HousekeepingRoomRow` risultante dall'esecuzione.
    """
    if len(items) == 1:
        return items[0]
    primary = next((r for r in items if not r.is_technical_block), items[0])
    notes = _dedupe_str_list([r.pms_housekeeping_note for r in items if r.pms_housekeeping_note])
    bed = next((r.bed_layout for r in items if r.bed_layout), primary.bed_layout)
    return HousekeepingRoomRow(
        status=primary.status,
        room_number=primary.room_number,
        is_unassigned=primary.is_unassigned,
        is_provisional_planning=primary.is_provisional_planning,
        is_technical_block=all(r.is_technical_block for r in items),
        room_type_code=primary.room_type_code,
        room_type_name=primary.room_type_name,
        requested_room_type_code=primary.requested_room_type_code,
        requested_room_type_name=primary.requested_room_type_name,
        adults=primary.adults,
        children=primary.children,
        children_summary=primary.children_summary,
        guest_count_estimated=primary.guest_count_estimated,
        guest_name=primary.guest_name,
        reservation_id=primary.reservation_id,
        reserved_resource_id=primary.reserved_resource_id,
        phase=primary.phase,
        arrival_date=primary.arrival_date,
        departure_date=primary.departure_date,
        nights=primary.nights,
        board_code=primary.board_code,
        board_name=primary.board_name,
        origin_name=primary.origin_name,
        bed_layout=bed,
        pms_housekeeping_note=" · ".join(notes),
    )


def _consolidate_movements_by_room(
    movements: list[tuple[str, HousekeepingRoomRow]],
) -> list[HousekeepingRoomRow]:
    """Esegue l'operazione di consolidamento movimenti camere per camera (`_consolidate_movements_by_room`) (del modulo Situazione Governante).

    Args:
        movements (list[tuple[str, HousekeepingRoomRow]]): Parametro relativo a movimenti camere (`movements`).

    Returns:
        list[HousekeepingRoomRow]: Collezione degli elementi estratti o elaborati.
    """
    unassigned_rows: list[HousekeepingRoomRow] = []
    grouped_by_room: dict[str, list[tuple[str, HousekeepingRoomRow]]] = {}
    for raw_role, row in movements:
        if row.is_unassigned:
            unassigned_rows.append(row)
        else:
            grouped_by_room.setdefault(row.room_number, []).append((raw_role, row))

    final_rows: list[HousekeepingRoomRow] = []
    for room_code in sorted(grouped_by_room.keys(), key=room_sort_key):
        items = grouped_by_room[room_code]
        p_items = [r for role, r in items if role == "P"]
        a_items = [r for role, r in items if role == "A"]
        f_items = [r for role, r in items if role == "F"]

        if p_items and a_items:
            dep = _merge_same_role_rows(p_items)
            arr = _merge_same_role_rows(a_items)
            merged_notes: list[str] = []
            for dep_block in p_items:
                if dep_block.is_technical_block and dep_block.pms_housekeeping_note:
                    raw_dep_note = dep_block.pms_housekeeping_note.strip()
                    if raw_dep_note == "Manutenzione":
                        merged_notes.append("Partenza (Manutenzione)")
                    else:
                        clean_dep_note = raw_dep_note.removeprefix("Manutenzione:").strip()
                        if clean_dep_note and clean_dep_note != arr.pms_housekeeping_note:
                            merged_notes.append(f"Partenza (Manutenzione): {clean_dep_note}")
            if arr.pms_housekeeping_note:
                merged_notes.append(arr.pms_housekeeping_note)

            final_rows.append(
                HousekeepingRoomRow(
                    status=STATE_PARTENZA_ARRIVO,
                    room_number=room_code,
                    is_unassigned=False,
                    is_provisional_planning=arr.is_provisional_planning,
                    is_technical_block=arr.is_technical_block,
                    room_type_code=arr.room_type_code or dep.room_type_code,
                    room_type_name=arr.room_type_name or dep.room_type_name,
                    requested_room_type_code=arr.requested_room_type_code,
                    requested_room_type_name=arr.requested_room_type_name,
                    adults=arr.adults,
                    children=arr.children,
                    children_summary=arr.children_summary,
                    guest_count_estimated=arr.guest_count_estimated,
                    guest_name=arr.guest_name,
                    reservation_id=arr.reservation_id,
                    reserved_resource_id=arr.reserved_resource_id,
                    phase=arr.phase,
                    arrival_date=arr.arrival_date,
                    departure_date=arr.departure_date,
                    nights=arr.nights,
                    board_code=arr.board_code,
                    board_name=arr.board_name,
                    origin_name=arr.origin_name,
                    bed_layout=arr.bed_layout,
                    pms_housekeeping_note=" · ".join(_dedupe_str_list(merged_notes)),
                )
            )
            if f_items:
                final_rows.append(_merge_same_role_rows(f_items))
        else:
            if p_items:
                final_rows.append(_merge_same_role_rows(p_items))
            if a_items:
                final_rows.append(_merge_same_role_rows(a_items))
            if f_items:
                final_rows.append(_merge_same_role_rows(f_items))

    final_rows.extend(unassigned_rows)
    return final_rows


def map_snapshot_to_housekeeping_report(
    snapshot: RawHousekeepingSnapshot,
    *,
    hotel_name: str = "",
) -> HousekeepingReport:
    """Converte RawHousekeepingSnapshot nel modello per-camera con stati Partenza/Arrivo/Partenza/Arrivo/Fermata.

    Args:
        snapshot (RawHousekeepingSnapshot): Snapshot grezzo dei dati estratti dal PMS TeamSystem.
        hotel_name (str): Denominazione della struttura alberghiera.

    Returns:
        HousekeepingReport: Istanza di `HousekeepingReport` risultante dall'esecuzione.
    """
    query_date = snapshot.query_date
    rt_index = _build_resource_type_index(snapshot.raw_resource_types)
    tetris_assignments = resolve_planning_room_tetris(snapshot)

    (
        clean_by_code_rr,
        clean_by_code,
        physical_room_codes,
        maintenance_rows,
        technical_movements,
    ) = _collect_physical_and_technical_movements(snapshot, rt_index, query_date)

    movements = _collect_reservation_movements(
        snapshot,
        rt_index,
        tetris_assignments,
        clean_by_code_rr,
        clean_by_code,
        query_date,
    )
    movements.extend(technical_movements)
    final_rows = _consolidate_movements_by_room(movements)
    maintenance_rows.sort(key=lambda m: room_sort_key(m.room_number))

    return HousekeepingReport(
        report_date=query_date,
        hotel_name=(hotel_name or snapshot.hotel_name or "").strip(),
        active_hotel_date=snapshot.active_hotel_date,
        source=snapshot.source,
        generated_at=datetime.now(),
        rows=final_rows,
        maintenance_rows=maintenance_rows,
        total_physical_rooms=len(physical_room_codes),
    )
