"""Modulo `features/housekeeping/room_tetris.py` dedicato a camera algoritmo RoomTetris (del modulo Situazione Governante)."""
from __future__ import annotations

from bisect import bisect_right
from datetime import date, datetime
from typing import Any, Optional

from services.contracts.pms import RawHousekeepingSnapshot


def _parse_date(value: Any) -> Optional[date]:
    """Analizza ed estrae data (`_parse_date`) (del modulo Situazione Governante).

    Args:
        value (Any): Valore da assegnare, convertire o validare.

    Returns:
        Optional[date]: Istanza di `Optional[date]` risultante dall'esecuzione.
    """
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _extract_localized_text(val: Any) -> str:
    """Analizza ed estrae localizzato testo (`_extract_localized_text`) (del modulo Situazione Governante).

    Args:
        val (Any): Valore di input da elaborare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not val:
        return ""
    if isinstance(val, str):
        return " ".join(val.split()).strip()
    if isinstance(val, dict):
        if "description" in val:
            return _extract_localized_text(val.get("description"))
        if "value" in val:
            return " ".join(str(val.get("value") or "").split()).strip()
        return ""
    if isinstance(val, list):
        candidates: list[tuple[str, str]] = []
        for item in val:
            if isinstance(item, dict):
                lang = str(item.get("language") or "").strip().lower()
                text = " ".join(str(item.get("value") or "").split()).strip()
                if text:
                    candidates.append((lang, text))
            elif isinstance(item, str) and item.strip():
                candidates.append(("", " ".join(item.split()).strip()))
        for pref_lang in ("it", "en", ""):
            for lang, text in candidates:
                if lang == pref_lang:
                    return text
        if candidates:
            return candidates[0][1]
    return ""


def _build_resource_type_index(
    raw_types: tuple[dict[str, Any], ...] | list[dict[str, Any]],
) -> dict[str, tuple[str, str]]:
    """Costruisce e restituisce risorsa / camera tipo indice (`_build_resource_type_index`) (del modulo Situazione Governante).

    Args:
        raw_types (tuple[dict[str, Any], ...] | list[dict[str, Any]]): Parametro relativo a grezzo tipi (`raw_types`).

    Returns:
        dict[str, tuple[str, str]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    index: dict[str, tuple[str, str]] = {}
    for rt in raw_types or ():
        if not isinstance(rt, dict):
            continue
        code = str(rt.get("code") or "").strip()
        label = _extract_localized_text(rt.get("customName")) or _extract_localized_text(rt.get("name"))
        rt_id = str(rt.get("id") or "").strip()
        if rt_id:
            index[rt_id] = (code, label)
        if code:
            index[f"code:{code}"] = (code, label)
    return index


def _extract_rt_code_and_name(
    rt_obj: Any,
    rt_index: dict[str, tuple[str, str]],
    fallback_id: Any = None,
) -> tuple[str, str]:
    """Analizza ed estrae tipologia risorsa (ResourceType) codice e nome (`_extract_rt_code_and_name`) (del modulo Situazione Governante).

    Args:
        rt_obj (Any): Parametro relativo a tipologia risorsa (ResourceType) oggetto (`rt_obj`).
        rt_index (dict[str, tuple[str, str]]): Valore numerico o indice per tipologia risorsa (ResourceType) indice (`rt_index`).
        fallback_id (Any): Identificativo univoco relativo a fallback (`fallback_id`).

    Returns:
        tuple[str, str]: Collezione degli elementi estratti o elaborati.
    """
    if not isinstance(rt_obj, dict):
        fid = str(fallback_id or "").strip()
        return rt_index.get(fid, ("", ""))

    code = str(rt_obj.get("code") or "").strip()
    name = _extract_localized_text(rt_obj.get("customName")) or _extract_localized_text(rt_obj.get("name"))
    rt_id = str(rt_obj.get("id") or fallback_id or "").strip()
    if (not code or not name) and rt_id in rt_index:
        idx_code, idx_name = rt_index[rt_id]
        code = code or idx_code
        name = name or idx_name
    elif (not name) and code and f"code:{code}" in rt_index:
        _, idx_name = rt_index[f"code:{code}"]
        name = idx_name
    return code, name


def _is_residence_resource_type(
    rt_obj: Any,
    rt_index: dict[str, tuple[str, str]],
    fallback_id: Any = None,
) -> bool:
    """Identifica gli alloggi Residence veri e propri (tipologia `RES`), esclusi dal foglio governante.

    Args:
        rt_obj (Any): Parametro relativo a tipologia risorsa (ResourceType) oggetto (`rt_obj`).
        rt_index (dict[str, tuple[str, str]]): Valore numerico o indice per tipologia risorsa (ResourceType) indice (`rt_index`).
        fallback_id (Any): Identificativo univoco relativo a fallback (`fallback_id`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    code, name = _extract_rt_code_and_name(rt_obj, rt_index, fallback_id=fallback_id)
    code_up = code.strip().upper()
    name_up = name.strip().upper()
    return code_up == "RES" or "RESIDENCE" in code_up or "RESIDENCE" in name_up


def _is_non_overnight_or_canceled(rr: dict[str, Any]) -> bool:
    """Verifica la condizione relativa a non pernottamento oppure cancellato (`_is_non_overnight_or_canceled`) (del modulo Situazione Governante).

    Args:
        rr (dict[str, Any]): Parametro relativo a rr (`rr`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    reservation = rr.get("reservation") or {}
    res_state = reservation.get("reservationState") or {}
    if res_state.get("canceled") is True or res_state.get("noshow") is True:
        return True

    phase = str(rr.get("phase") or "").upper()
    if phase in ("CANCELED", "CANCELLED", "NOSHOW", "NO_SHOW"):
        return True

    start_d = _parse_date(rr.get("start"))
    end_d = _parse_date(rr.get("end"))
    if start_d is None or end_d is None or start_d >= end_d:
        return True

    for ro in rr.get("resourceOccupancies") or []:
        if not isinstance(ro, dict):
            continue
        assigned_rt = ro.get("assignedResourceType") or {}
        if isinstance(assigned_rt, dict) and assigned_rt.get("timeConfiguration") is not None:
            return True
    return False


def _merge_sorted_intervals(
    spans: list[tuple[date, date]],
) -> tuple[list[tuple[date, date]], list[date]]:
    """Normalizza e trasforma ordinato intervalli (`_merge_sorted_intervals`) (del modulo Situazione Governante).

    Args:
        spans (list[tuple[date, date]]): Parametro relativo a spans (`spans`).

    Returns:
        tuple[list[tuple[date, date]], list[date]]: Collezione degli elementi estratti o elaborati.
    """
    if not spans:
        return [], []
    ordered = sorted(spans, key=lambda item: (item[0], item[1]))
    merged: list[tuple[date, date]] = [ordered[0]]
    for s_d, e_d in ordered[1:]:
        prev_s, prev_e = merged[-1]
        if s_d <= prev_e:
            if e_d > prev_e:
                merged[-1] = (prev_s, e_d)
        else:
            merged.append((s_d, e_d))
    return merged, [s for s, _ in merged]


def _merged_interval_conflicts(
    merged: list[tuple[date, date]],
    starts: list[date],
    s_d: date,
    e_d: date,
) -> bool:
    """Esegue l'operazione di unito intervallo conflitti (`_merged_interval_conflicts`) (del modulo Situazione Governante).

    Args:
        merged (list[tuple[date, date]]): Parametro relativo a unito (`merged`).
        starts (list[date]): Parametro relativo a starts (`starts`).
        s_d (date): Parametro relativo a s d (`s_d`).
        e_d (date): Parametro relativo a e d (`e_d`).

    Returns:
        bool: `True` se la verifica o l'operazione ha avuto esito positivo, `False` altrimenti.
    """
    if not merged:
        return False
    idx = bisect_right(starts, s_d)
    if idx > 0 and merged[idx - 1][1] > s_d:
        return True
    if idx < len(merged) and merged[idx][0] < e_d:
        return True
    return False


def _insert_merged_interval(
    merged: list[tuple[date, date]],
    starts: list[date],
    s_d: date,
    e_d: date,
) -> None:
    """Esegue l'operazione di inserimento unito intervallo (`_insert_merged_interval`) (del modulo Situazione Governante).

    Args:
        merged (list[tuple[date, date]]): Parametro relativo a unito (`merged`).
        starts (list[date]): Parametro relativo a starts (`starts`).
        s_d (date): Parametro relativo a s d (`s_d`).
        e_d (date): Parametro relativo a e d (`e_d`).
    """
    idx = bisect_right(starts, s_d)
    merged.insert(idx, (s_d, e_d))
    starts.insert(idx, s_d)


def _collect_tetris_room_catalog(
    snapshot: RawHousekeepingSnapshot,
    rt_index: dict[str, tuple[str, str]],
) -> tuple[dict[str, list[tuple[str, str]]], dict[str, list[str]]]:
    """Analizza ed estrae algoritmo RoomTetris camera catalogo (`_collect_tetris_room_catalog`) (del modulo Situazione Governante).

    Args:
        snapshot (RawHousekeepingSnapshot): Snapshot grezzo dei dati estratti dal PMS TeamSystem.
        rt_index (dict[str, tuple[str, str]]): Valore numerico o indice per tipologia risorsa (ResourceType) indice (`rt_index`).

    Returns:
        tuple[dict[str, list[tuple[str, str]]], dict[str, list[str]]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    rooms_by_rt: dict[str, list[tuple[str, str]]] = {}
    seen_by_rt: dict[str, set[tuple[str, str]]] = {}
    room_ids_by_code: dict[str, list[str]] = {}

    for rt in snapshot.raw_resource_types or ():
        if not isinstance(rt, dict) or rt.get("timeConfiguration") is not None:
            continue
        if _is_residence_resource_type(rt, rt_index):
            continue
        rt_id = str(rt.get("id") or "").strip()
        if not rt_id:
            continue
        raw_res = [r for r in (rt.get("resources") or []) if isinstance(r, dict) and r.get("code")]
        raw_res.sort(key=lambda r: int(r.get("roomTetrisOrder") or 0))
        candidates: list[tuple[str, str]] = []
        rt_seen = seen_by_rt.setdefault(rt_id, set())
        for r in raw_res:
            r_id = str(r.get("id") or "").strip()
            r_code = str(r.get("code") or "").strip()
            if r_id and r_code and (r_id, r_code) not in rt_seen:
                rt_seen.add((r_id, r_code))
                candidates.append((r_id, r_code))
                room_ids_by_code.setdefault(r_code, []).append(r_id)
        if candidates:
            rooms_by_rt[rt_id] = candidates

    if rooms_by_rt:
        return rooms_by_rt, room_ids_by_code

    # Fallback da raw_cleaning_resources nei test sintetici senza raw_resource_types
    for cl in snapshot.raw_cleaning_resources or ():
        if not isinstance(cl, dict):
            continue
        rt_obj = cl.get("resourceType")
        if not isinstance(rt_obj, dict) or rt_obj.get("timeConfiguration") is not None:
            continue
        rt_id = str(rt_obj.get("id") or "").strip()
        r_code = str(cl.get("code") or "").strip()
        r_id = str(cl.get("id") or r_code).strip()
        rt_seen = seen_by_rt.setdefault(rt_id, set())
        if rt_id and r_code and (r_id, r_code) not in rt_seen:
            rt_seen.add((r_id, r_code))
            rooms_by_rt.setdefault(rt_id, []).append((r_id, r_code))
            room_ids_by_code.setdefault(r_code, []).append(r_id)

    return rooms_by_rt, room_ids_by_code


def _seed_occupied_spans_and_unassigned_queue(
    snapshot: RawHousekeepingSnapshot,
    room_ids_by_code: dict[str, list[str]],
) -> tuple[
    dict[str, list[tuple[date, date]]],
    dict[str, list[tuple[date, date]]],
    list[tuple[date, date, int, str, str]],
]:
    """Esegue l'operazione di popolamento iniziale (seeding) occupied spans e non assegnate coda (`_seed_occupied_spans_and_unassigned_queue`) (del modulo Situazione Governante).

    Args:
        snapshot (RawHousekeepingSnapshot): Snapshot grezzo dei dati estratti dal PMS TeamSystem.
        room_ids_by_code (dict[str, list[str]]): Stringa o testo per camera ID per codice (`room_ids_by_code`).

    Returns:
        tuple[dict[str, list[tuple[date, date]]], dict[str, list[tuple[date, date]]], list[tuple[date, date, int, str, str]]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    occupied_by_room_id: dict[str, list[tuple[date, date]]] = {}
    occupied_by_room_code: dict[str, list[tuple[date, date]]] = {}

    for cl in snapshot.raw_cleaning_resources or ():
        if not isinstance(cl, dict):
            continue
        r_code = str(cl.get("code") or "").strip()
        if not r_code:
            continue
        for unav in cl.get("unavailabilities") or []:
            if not isinstance(unav, dict):
                continue
            us = _parse_date(unav.get("start"))
            ue = _parse_date(unav.get("end"))
            if us and ue and us < ue:
                occupied_by_room_code.setdefault(r_code, []).append((us, ue))
                for rid in room_ids_by_code.get(r_code, ()):
                    occupied_by_room_id.setdefault(rid, []).append((us, ue))

    planning_source = snapshot.raw_planning_resources or snapshot.raw_reserved_resources
    unassigned_queue: list[tuple[date, date, int, str, str]] = []
    for seq_idx, rr in enumerate(planning_source or ()):
        if not isinstance(rr, dict) or _is_non_overnight_or_canceled(rr):
            continue
        rr_id = str(rr.get("id") or "").strip()
        for ro in rr.get("resourceOccupancies") or []:
            if not isinstance(ro, dict):
                continue
            s_d = _parse_date(ro.get("start") or rr.get("start"))
            e_d = _parse_date(ro.get("end") or rr.get("end"))
            if not s_d or not e_d or s_d >= e_d:
                continue
            res_obj = ro.get("resource")
            if isinstance(res_obj, dict) and (res_obj.get("id") or res_obj.get("code")):
                rid = str(res_obj.get("id") or "").strip()
                rcode = str(res_obj.get("code") or "").strip()
                if rid:
                    occupied_by_room_id.setdefault(rid, []).append((s_d, e_d))
                if rcode:
                    occupied_by_room_code.setdefault(rcode, []).append((s_d, e_d))
            else:
                art = ro.get("assignedResourceType") or ro.get("reservedResourceType") or {}
                rt_id = str(art.get("id") or ro.get("reservedResourceTypeId") or "").strip()
                if rt_id:
                    unassigned_queue.append((s_d, e_d, seq_idx, rr_id, rt_id))

    return occupied_by_room_id, occupied_by_room_code, unassigned_queue


def _build_room_interval_index(
    rooms_by_rt: dict[str, list[tuple[str, str]]],
    occupied_by_room_id: dict[str, list[tuple[date, date]]],
    occupied_by_room_code: dict[str, list[tuple[date, date]]],
) -> tuple[
    dict[tuple[str, str], tuple[list[tuple[date, date]], list[date]]],
    dict[str, list[tuple[str, str]]],
    dict[str, list[tuple[str, str]]],
]:
    """Costruisce e restituisce camera intervallo indice (`_build_room_interval_index`) (del modulo Situazione Governante).

    Args:
        rooms_by_rt (dict[str, list[tuple[str, str]]]): Parametro relativo a camere per tipologia risorsa (ResourceType) (`rooms_by_rt`).
        occupied_by_room_id (dict[str, list[tuple[date, date]]]): Identificativo univoco relativo a occupied per camera (`occupied_by_room_id`).
        occupied_by_room_code (dict[str, list[tuple[date, date]]]): Stringa o testo per occupied per camera codice (`occupied_by_room_code`).

    Returns:
        tuple[dict[tuple[str, str], tuple[list[tuple[date, date]], list[date]]], dict[str, list[tuple[str, str]]], dict[str, list[tuple[str, str]]]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    room_intervals: dict[tuple[str, str], tuple[list[tuple[date, date]], list[date]]] = {}
    by_id_keys: dict[str, list[tuple[str, str]]] = {}
    by_code_keys: dict[str, list[tuple[str, str]]] = {}
    for rt_cands in rooms_by_rt.values():
        for cand in rt_cands:
            if cand in room_intervals:
                continue
            cand_id, cand_code = cand
            raw_spans = (occupied_by_room_id.get(cand_id) or []) + (occupied_by_room_code.get(cand_code) or [])
            room_intervals[cand] = _merge_sorted_intervals(raw_spans)
            by_id_keys.setdefault(cand_id, []).append(cand)
            by_code_keys.setdefault(cand_code, []).append(cand)
    return room_intervals, by_id_keys, by_code_keys


def _mark_assigned_span(
    cand: tuple[str, str],
    s_d: date,
    e_d: date,
    room_intervals: dict[tuple[str, str], tuple[list[tuple[date, date]], list[date]]],
    by_id_keys: dict[str, list[tuple[str, str]]],
    by_code_keys: dict[str, list[tuple[str, str]]],
) -> None:
    """Esegue l'operazione di marcatura assegnato span (`_mark_assigned_span`) (del modulo Situazione Governante).

    Args:
        cand (tuple[str, str]): Parametro relativo a cand (`cand`).
        s_d (date): Parametro relativo a s d (`s_d`).
        e_d (date): Parametro relativo a e d (`e_d`).
        room_intervals (dict[tuple[str, str], tuple[list[tuple[date, date]], list[date]]]): Parametro relativo a camera intervalli (`room_intervals`).
        by_id_keys (dict[str, list[tuple[str, str]]]): Parametro relativo a per ID chiavi (`by_id_keys`).
        by_code_keys (dict[str, list[tuple[str, str]]]): Parametro relativo a per codice chiavi (`by_code_keys`).
    """
    cand_id, cand_code = cand
    merged, starts = room_intervals[cand]
    _insert_merged_interval(merged, starts, s_d, e_d)
    id_peers = by_id_keys.get(cand_id, ())
    for peer in id_peers:
        if peer != cand:
            p_m, p_s = room_intervals[peer]
            if not _merged_interval_conflicts(p_m, p_s, s_d, e_d):
                _insert_merged_interval(p_m, p_s, s_d, e_d)
    for peer in by_code_keys.get(cand_code, ()):
        if peer != cand and peer not in id_peers:
            p_m, p_s = room_intervals[peer]
            if not _merged_interval_conflicts(p_m, p_s, s_d, e_d):
                _insert_merged_interval(p_m, p_s, s_d, e_d)


def resolve_planning_room_tetris(snapshot: RawHousekeepingSnapshot) -> dict[str, str]:
    """Individua e risolve Planning PMS camera algoritmo RoomTetris (`resolve_planning_room_tetris`) (del modulo Situazione Governante).

    Args:
        snapshot (RawHousekeepingSnapshot): Snapshot grezzo dei dati estratti dal PMS TeamSystem.

    Returns:
        dict[str, str]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    rt_index = _build_resource_type_index(snapshot.raw_resource_types)
    rooms_by_rt, room_ids_by_code = _collect_tetris_room_catalog(snapshot, rt_index)
    if not rooms_by_rt:
        return {}

    occupied_by_id, occupied_by_code, unassigned_queue = _seed_occupied_spans_and_unassigned_queue(
        snapshot,
        room_ids_by_code,
    )
    room_intervals, by_id_keys, by_code_keys = _build_room_interval_index(
        rooms_by_rt,
        occupied_by_id,
        occupied_by_code,
    )

    unassigned_queue.sort(key=lambda item: (item[0], item[2]))
    resolved: dict[str, str] = {}
    for s_d, e_d, _seq, rr_id, rt_id in unassigned_queue:
        for cand in rooms_by_rt.get(rt_id, ()):
            merged, starts = room_intervals[cand]
            if _merged_interval_conflicts(merged, starts, s_d, e_d):
                continue
            _mark_assigned_span(cand, s_d, e_d, room_intervals, by_id_keys, by_code_keys)
            if rr_id and rr_id not in resolved:
                resolved[rr_id] = cand[1]
            break
    return resolved
