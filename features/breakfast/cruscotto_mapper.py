"""Modulo `features/breakfast/cruscotto_mapper.py` dedicato a Cruscotto PMS mapper (del modulo Report Colazioni)."""

from __future__ import annotations
from core.exceptions import PmsBreakfastExtractionUnsupportedError



import logging

import re

from datetime import date, timedelta, datetime

from typing import TYPE_CHECKING, Any, List, Optional



from features.breakfast.config import (
    get_breakfast_min_adult_age,
    get_breakfast_min_child_age,
)

from features.breakfast.domain import (

    BreakfastDayReport,

    BreakfastForecastDay,

    BreakfastGuestItem,

    BreakfastRoomItem,

    compute_breakfast_pax_breakdown,

    compute_guest_age,
)

from services.contracts.pms import (
    PmsProgressCallback,
    RawCruscottoOccupancyResult,
    extract_room_meal_notes,
)

if TYPE_CHECKING:
    from services.teamsystem.graphql import TeamSystemGraphQLClient



logger = logging.getLogger(__name__)

_BOX_KEYWORD_RE = re.compile(r"\b(box|sacco|packed)\b", re.IGNORECASE)
_ROOM_SERVICE_KEYWORD_RE = re.compile(
    r"(?i)(?:\broom[\s\-]*service\b|\bservizio\s+in\s+camera\b|(?<!\w)(?:r\.\s*s\.?|rs\.?)(?!\w))"
)
_NON_DIGIT_RE = re.compile(r"\D")


def _safe_parse_iso_date(raw: Any) -> Optional[date]:
    """Esegue l'operazione di sicuro analisi ISO data (`_safe_parse_iso_date`) (del modulo Report Colazioni).

    Args:
        raw (Any): Dato grezzo non ancora parsato o normalizzato.

    Returns:
        Optional[date]: Istanza di `Optional[date]` risultante dall'esecuzione.
    """
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if isinstance(raw, datetime):
        return raw.date()
    text = str(raw or "").strip()[:10]
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None



class TeamSystemBreakfastManager:
    """Coordinatore operativo `TeamSystemBreakfastManager` responsabile di team sistema colazioni gestore (del modulo Report Colazioni).

    Attributes:
        base_origin: Parametro relativo a base origine (`base_origin`).
        graphql_client: Parametro relativo a GraphQL client (`graphql_client`).
        timeout_ms: Tempo massimo di attesa espresso in millisecondi.
        dismiss_popups_fn: Funzione callable o callback per chiusura popup finestre popup funzione (`dismiss_popups_fn`).
        cruscotto_mgr: Parametro relativo a Cruscotto PMS mgr (`cruscotto_mgr`).
    """

    def __init__(
        self,
        base_origin: str,
        graphql_client: Optional[TeamSystemGraphQLClient],
        timeout_ms: int = 35000,
        dismiss_popups_fn: Optional[Any] = None,
    ) -> None:
        """Inizializza una nuova istanza di `TeamSystemBreakfastManager` configurando lo stato interno e le dipendenze.

        Args:
            base_origin (str): Parametro relativo a base origine (`base_origin`).
            graphql_client (Optional[TeamSystemGraphQLClient]): Parametro relativo a GraphQL client (`graphql_client`).
            timeout_ms (int): Tempo massimo di attesa espresso in millisecondi.
            dismiss_popups_fn (Optional[Any]): Funzione callable o callback per chiusura popup finestre popup funzione (`dismiss_popups_fn`).
        """
        self.base_origin = base_origin.rstrip("/")
        self.graphql_client = graphql_client
        self.timeout_ms = timeout_ms
        self.dismiss_popups_fn = dismiss_popups_fn
        self.cruscotto_mgr = None
        if graphql_client is not None:
            from services.teamsystem.cruscotto import TeamSystemCruscottoManager

            self.cruscotto_mgr = TeamSystemCruscottoManager(
                base_origin=self.base_origin,
                graphql_client=graphql_client,  # type: ignore[arg-type]
                timeout_ms=timeout_ms,
                dismiss_popups_fn=dismiss_popups_fn,
            )

    @staticmethod
    def _emit(
        progress_cb: Optional[PmsProgressCallback],
        step: int,
        total: int,
        msg: str,
    ) -> None:
        """Esegue l'operazione di emissione segnale (`_emit`) di `TeamSystemBreakfastManager`.

        Args:
            progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.
            step (int): Indice numerico del passo corrente nell'operazione multi-step.
            total (int): Numero totale di passi previsti per l'operazione.
            msg (str): Messaggio descrittivo o payload da inviare/registrare.
        """
        logger.info("[Breakfast PMS %d/%d] %s", step, total, msg)
        if progress_cb is not None:
            try:
                progress_cb(step, total, msg)
            except Exception as exc:
                logger.debug("Ignoring Breakfast PMS progress callback error: %s", exc)


    @staticmethod
    def _build_dom_fallback_room(
        idx: int, rr: dict[str, Any], query_date: date, service_date: date
    ) -> BreakfastRoomItem:
        """Costruisce e restituisce DOM (Layer 2) fallback camera (`_build_dom_fallback_room`) di `TeamSystemBreakfastManager`.

        Args:
            idx (int): Parametro relativo a idx (`idx`).
            rr (dict[str, Any]): Parametro relativo a rr (`rr`).
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            service_date (date): Data effettiva di fruizione del servizio (colazione o governante).

        Returns:
            BreakfastRoomItem: Istanza di `BreakfastRoomItem` risultante dall'esecuzione.
        """
        ro_list = rr.get("resourceOccupancies") or []
        room_num = (
            ((ro_list[0].get("resource") or {}).get("code") or f"Cam-{idx + 1}")
            if ro_list
            else f"Cam-{idx + 1}"
        )
        cc = rr.get("chargeCategory") or {}
        has_bb = bool(cc.get("breakfastIncluded"))
        return BreakfastRoomItem(
            room_number=str(room_num),
            reservation_id=str(rr.get("reservationId") or rr.get("id") or f"res_{idx + 1}"),
            reservation_code="",
            booker_name="",
            guest_names="",
            board_name="Camera e Colazione" if has_bb else "Room Only",
            has_breakfast_included=has_bb,
            check_in_date=query_date,
            check_out_date=service_date,
            is_in_house=bool(rr.get("_is_in_house", True)),
            adults_normal=(1 if has_bb else 0),
            children_normal=0,
            box_count=0,
            free_count=0,
            infants_count=0,
        )

    @staticmethod
    def _resolve_room_code_for_resource(
        rr: dict[str, Any], idx: int, query_date: date, allow_unassigned: bool
    ) -> Optional[str]:
        """Individua e risolve camera codice per risorsa / camera (`_resolve_room_code_for_resource`) di `TeamSystemBreakfastManager`.

        Args:
            rr (dict[str, Any]): Parametro relativo a rr (`rr`).
            idx (int): Parametro relativo a idx (`idx`).
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            allow_unassigned (bool): Flag booleano di controllo per abilitazione non assegnate (`allow_unassigned`).

        Returns:
            Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
        """
        r_code = ""
        first_ro_code = ""
        for ro in rr.get("resourceOccupancies") or []:
            code_val = str(((ro.get("resource") or {}).get("code")) or "").strip()
            if not code_val:
                continue
            if not first_ro_code:
                first_ro_code = code_val
            ro_start = _safe_parse_iso_date(ro.get("start"))
            ro_end = _safe_parse_iso_date(ro.get("end"))
            if (ro_start is None or ro_start <= query_date) and (ro_end is None or ro_end > query_date):
                r_code = code_val
                break
        r_code = r_code or first_ro_code
        if r_code:
            return r_code
        if not allow_unassigned:
            return None
        unassigned_uid = str(rr.get("id") or rr.get("reservationId") or f"{idx + 1}").strip()
        return f"Non ass. ({unassigned_uid})"

    @staticmethod
    def _extract_active_occupants(
        rr: dict[str, Any],
        query_date: date,
        service_date: date,
        booker_name: str,
        min_adult_age: int,
        min_child_age: int,
        is_in_house: bool,
    ) -> tuple[int, int, int, str, List[BreakfastGuestItem]]:
        """Analizza ed estrae attivo occupants (`_extract_active_occupants`) di `TeamSystemBreakfastManager`.

        Args:
            rr (dict[str, Any]): Parametro relativo a rr (`rr`).
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
            booker_name (str): Stringa o testo per booker nome (`booker_name`).
            min_adult_age (int): Età minima (in anni compiuti) a partire dalla quale l'ospite è classificato adulto.
            min_child_age (int): Età minima (in anni compiuti) a partire dalla quale il bambino è soggetto a tariffa.
            is_in_house (bool): Flag booleano di controllo per verifica in house (`is_in_house`).

        Returns:
            tuple[int, int, int, str, List[BreakfastGuestItem]]: Collezione degli elementi estratti o elaborati.
        """
        active_go_list: List[dict] = []
        for go in rr.get("guestOccupancies") or []:
            go_start = _safe_parse_iso_date(go.get("start"))
            go_end = _safe_parse_iso_date(go.get("end"))
            if (go_end and go_end <= query_date) or (go_start and go_start >= service_date):
                continue
            active_go_list.append(go)

        guest_names_list: List[str] = []
        guest_items: List[BreakfastGuestItem] = []
        guest_adults = 0
        guest_children = 0
        guest_infants = 0

        for go in active_go_list:
            g = go.get("guest") or {}
            g_name = (g.get("name") or "").strip()
            if g_name:
                guest_names_list.append(g_name)
            bdate = _safe_parse_iso_date((g.get("person") or {}).get("birthDate"))
            age = compute_guest_age(bdate, service_date)
            go_type = str(go.get("type") or "").upper()
            is_explicit_child = "CHILD" in go_type or "BAMBIN" in go_type

            if age is not None:
                if age >= min_adult_age:
                    guest_adults += 1
                    cat = "ADULT"
                elif age > min_child_age:
                    guest_children += 1
                    cat = "CHILD"
                else:
                    guest_infants += 1
                    cat = "INFANT"
            elif is_explicit_child:
                guest_children += 1
                cat = "CHILD"
            else:
                guest_adults += 1
                cat = "ADULT"

            guest_items.append(
                BreakfastGuestItem(name=g_name or booker_name, birth_date=bdate, age=age, category=cat)
            )

        co_adults = 0
        co_children = 0
        co_infants = 0
        for co in rr.get("childOccupancies") or []:
            qty = int(co.get("quantity") or 0)
            if qty <= 0:
                continue
            ch_obj = co.get("child") or {}
            c_min, c_max = ch_obj.get("minAge"), ch_obj.get("maxAge")
            if c_max is not None and int(c_max) <= min_child_age:
                co_infants += qty
            elif c_min is not None and int(c_min) >= min_adult_age:
                co_adults += qty
            else:
                co_children += qty
        co_total = co_adults + co_children + co_infants

        hdr_adults = max(0, int(rr.get("adults") or 0))
        hdr_children = max(0, int(rr.get("children") or 0))
        hdr_total = hdr_adults + hdr_children
        guest_total = guest_adults + guest_children + guest_infants

        if active_go_list and guest_total > 0:
            if is_in_house or guest_total >= hdr_total:
                assigned_adults, assigned_children, assigned_infants = guest_adults, guest_children, guest_infants
            else:
                missing = hdr_total - guest_total
                exp_children = co_children if co_total > 0 else hdr_children
                exp_infants = co_infants if co_total > 0 else 0
                add_children = min(missing, max(0, exp_children - guest_children))
                rem = missing - add_children
                add_infants = min(rem, max(0, exp_infants - guest_infants))
                assigned_adults = guest_adults + (rem - add_infants)
                assigned_children = guest_children + add_children
                assigned_infants = guest_infants + add_infants
        elif co_total > 0 and co_total == hdr_children:
            assigned_adults, assigned_children, assigned_infants = hdr_adults + co_adults, co_children, co_infants
        else:
            assigned_adults = hdr_adults if (hdr_adults > 0 or hdr_children > 0) else 1
            assigned_children, assigned_infants = hdr_children, 0

        guest_names = ", ".join(guest_names_list) if guest_names_list else booker_name
        return assigned_adults, assigned_children, assigned_infants, guest_names, guest_items

    @staticmethod
    def _build_breakfast_room_item(
        *,
        rr: dict[str, Any],
        r_code: str,
        st_date: Optional[date],
        en_date: Optional[date],
        is_in_house: bool,
        is_checked_out: bool,
        query_date: date,
        service_date: date,
        min_adult_age: int,
        min_child_age: int,
    ) -> BreakfastRoomItem:
        """Costruisce e restituisce colazioni camera elemento (`_build_breakfast_room_item`) di `TeamSystemBreakfastManager`.

        Args:
            rr (dict[str, Any]): Parametro relativo a rr (`rr`).
            r_code (str): Stringa o testo per r codice (`r_code`).
            st_date (Optional[date]): Data o timestamp di riferimento per st data (`st_date`).
            en_date (Optional[date]): Data o timestamp di riferimento per inglese data (`en_date`).
            is_in_house (bool): Flag booleano di controllo per verifica in house (`is_in_house`).
            is_checked_out (bool): Flag booleano di controllo per verifica checked output (`is_checked_out`).
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
            min_adult_age (int): Età minima (in anni compiuti) a partire dalla quale l'ospite è classificato adulto.
            min_child_age (int): Età minima (in anni compiuti) a partire dalla quale il bambino è soggetto a tariffa.

        Returns:
            BreakfastRoomItem: Istanza di `BreakfastRoomItem` risultante dall'esecuzione.
        """
        reservation = rr.get("reservation") or {}
        charge_cat = rr.get("chargeCategory") or {}
        board_name = charge_cat.get("name") or "Camera e Colazione"
        has_breakfast_included = charge_cat.get("breakfastIncluded")
        if has_breakfast_included is None:
            has_breakfast_included = "colazione" in board_name.lower() or "bb" in board_name.lower()

        booker_name = ((reservation.get("reference") or {}).get("mainGuest") or {}).get("name") or ""
        room_pax_adults, room_pax_children, assigned_infants, guest_names, guest_items = (
            TeamSystemBreakfastManager._extract_active_occupants(
                rr,
                query_date,
                service_date,
                booker_name,
                min_adult_age,
                min_child_age,
                is_in_house,
            )
        )

        meal_note = " | ".join(extract_room_meal_notes(rr))
        has_box = bool(_BOX_KEYWORD_RE.search(meal_note))
        has_room_service = bool(_ROOM_SERVICE_KEYWORD_RE.search(meal_note))

        if has_breakfast_included:
            if has_box:
                box_count = room_pax_adults + room_pax_children
                adults_normal, children_normal = 0, 0
            else:
                box_count = 0
                adults_normal, children_normal = room_pax_adults, room_pax_children
            room_service = bool(has_room_service and (adults_normal + children_normal + box_count > 0))
        else:
            adults_normal, children_normal, box_count, room_service = 0, 0, 0, False

        return BreakfastRoomItem(
            room_number=r_code,
            reservation_id=str(rr.get("id") or rr.get("reservationId") or ""),
            reservation_code=str(reservation.get("id") or ""),
            booker_name=booker_name,
            guest_names=guest_names,
            board_name=board_name,
            has_breakfast_included=has_breakfast_included,
            check_in_date=st_date,
            check_out_date=en_date,
            is_in_house=(is_in_house or is_checked_out),
            adults_normal=adults_normal,
            children_normal=children_normal,
            box_count=box_count,
            free_count=0,
            infants_count=assigned_infants,
            room_service=room_service,
            room_pax_adults=room_pax_adults,
            room_pax_children=room_pax_children,
            meal_note=meal_note,
            guests=guest_items,
            has_checked_out_early=is_checked_out,
            is_manual_override=False,
            pms_has_breakfast_included=bool(has_breakfast_included),
            pms_adults_normal=adults_normal,
            pms_children_normal=children_normal,
            pms_box_count=box_count,
            pms_free_count=0,
            pms_room_service=room_service,
        )

    @staticmethod
    def _route_room_item(
        item: BreakfastRoomItem,
        *,
        is_checked_out: bool,
        is_in_house: bool,
        same_day_effective: bool,
        exclude_checked_out_without_box: bool,
        rooms: List[BreakfastRoomItem],
        excluded_noshow_out: Optional[List[BreakfastRoomItem]],
        excluded_early_checkout_out: Optional[List[BreakfastRoomItem]],
    ) -> None:
        """Esegue l'operazione di rotta HTTP camera elemento (`_route_room_item`) di `TeamSystemBreakfastManager`.

        Args:
            item (BreakfastRoomItem): Elemento singolo della collezione in elaborazione.
            is_checked_out (bool): Flag booleano di controllo per verifica checked output (`is_checked_out`).
            is_in_house (bool): Flag booleano di controllo per verifica in house (`is_in_house`).
            same_day_effective (bool): Parametro relativo a medesimo giorno effettivo (`same_day_effective`).
            exclude_checked_out_without_box (bool): Parametro relativo a exclude checked output senza Breakfast Box (`exclude_checked_out_without_box`).
            rooms (List[BreakfastRoomItem]): Parametro relativo a camere (`rooms`).
            excluded_noshow_out (Optional[List[BreakfastRoomItem]]): Parametro relativo a esclusi No-Show output (`excluded_noshow_out`).
            excluded_early_checkout_out (Optional[List[BreakfastRoomItem]]): Parametro relativo a esclusi anticipato check-out output (`excluded_early_checkout_out`).
        """
        if not same_day_effective:
            rooms.append(item)
            return
        if is_checked_out:
            if not exclude_checked_out_without_box or item.box_count > 0:
                rooms.append(item)
            elif item.has_active_breakfast and excluded_early_checkout_out is not None:
                excluded_early_checkout_out.append(item)
            return
        if not is_in_house:
            if item.has_active_breakfast and excluded_noshow_out is not None:
                excluded_noshow_out.append(item)
            return
        rooms.append(item)

    def _parse_reserved_resources(
        self,
        rr_list: List[dict],
        query_date: date,
        service_date: date,
        min_adult_age: int,
        min_child_age: int,
        allow_unassigned: bool = False,
        same_day_effective: bool = False,
        exclude_checked_out_without_box: bool = True,
        excluded_noshow_out: Optional[List[BreakfastRoomItem]] = None,
        excluded_early_checkout_out: Optional[List[BreakfastRoomItem]] = None,
    ) -> List[BreakfastRoomItem]:
        """Analizza ed estrae riservate risorse / camere (`_parse_reserved_resources`) di `TeamSystemBreakfastManager`.

        Args:
            rr_list (List[dict]): Parametro relativo a rr elenco (`rr_list`).
            query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
            service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
            min_adult_age (int): Età minima (in anni compiuti) a partire dalla quale l'ospite è classificato adulto.
            min_child_age (int): Età minima (in anni compiuti) a partire dalla quale il bambino è soggetto a tariffa.
            allow_unassigned (bool): Flag booleano di controllo per abilitazione non assegnate (`allow_unassigned`).
            same_day_effective (bool): Parametro relativo a medesimo giorno effettivo (`same_day_effective`).
            exclude_checked_out_without_box (bool): Parametro relativo a exclude checked output senza Breakfast Box (`exclude_checked_out_without_box`).
            excluded_noshow_out (Optional[List[BreakfastRoomItem]]): Parametro relativo a esclusi No-Show output (`excluded_noshow_out`).
            excluded_early_checkout_out (Optional[List[BreakfastRoomItem]]): Parametro relativo a esclusi anticipato check-out output (`excluded_early_checkout_out`).

        Returns:
            List[BreakfastRoomItem]: Collezione degli elementi estratti o elaborati.
        """
        rooms: List[BreakfastRoomItem] = []

        for idx, rr in enumerate(rr_list or []):
            if rr.get("_dom_fallback"):
                dom_item = self._build_dom_fallback_room(idx, rr, query_date, service_date)
                self._route_room_item(
                    dom_item,
                    is_checked_out=False,
                    is_in_house=dom_item.is_in_house,
                    same_day_effective=same_day_effective,
                    exclude_checked_out_without_box=exclude_checked_out_without_box,
                    rooms=rooms,
                    excluded_noshow_out=excluded_noshow_out,
                    excluded_early_checkout_out=excluded_early_checkout_out,
                )
                continue

            end_str = str(rr.get("end") or "").strip()[:10]
            en_date = _safe_parse_iso_date(end_str)
            if end_str and en_date is None:
                logger.warning("Data check-out non valida per risorsa %s: %r", rr.get("id"), end_str)
                continue
            if en_date and en_date <= query_date:
                continue

            start_str = str(rr.get("start") or "").strip()[:10]
            st_date = _safe_parse_iso_date(start_str)
            if start_str and st_date is None:
                logger.warning("Data check-in non valida per risorsa %s: %r", rr.get("id"), start_str)
                continue
            if st_date and st_date >= service_date:
                continue

            phase = (rr.get("phase") or "").upper()
            if phase in ("CANCELED", "CANCELLED", "NOSHOW", "NO_SHOW"):
                continue
            if ((rr.get("reservation") or {}).get("reservationState") or {}).get("canceled") is True:
                continue

            r_code = self._resolve_room_code_for_resource(rr, idx, query_date, allow_unassigned)
            if not r_code:
                continue

            is_checked_out = phase in ("CHECKOUT", "CHECK_OUT", "CHECKED_OUT", "CHECKEDOUT")
            is_in_house = phase in (
                "CHECKIN", "CHECK_IN", "CHECKED_IN", "CHECKEDIN", "IN_HOUSE", "INHOUSE", "OCCUPIED", "STAY"
            )
            item = self._build_breakfast_room_item(
                rr=rr,
                r_code=r_code,
                st_date=st_date,
                en_date=en_date,
                is_in_house=is_in_house,
                is_checked_out=is_checked_out,
                query_date=query_date,
                service_date=service_date,
                min_adult_age=min_adult_age,
                min_child_age=min_child_age,
            )
            self._route_room_item(
                item,
                is_checked_out=is_checked_out,
                is_in_house=is_in_house,
                same_day_effective=same_day_effective,
                exclude_checked_out_without_box=exclude_checked_out_without_box,
                rooms=rooms,
                excluded_noshow_out=excluded_noshow_out,
                excluded_early_checkout_out=excluded_early_checkout_out,
            )

        def _room_num_key(item: BreakfastRoomItem) -> tuple[int, str]:
            """Esegue l'operazione di camera numero chiave (`_room_num_key`) di `TeamSystemBreakfastManager`.

            Args:
                item (BreakfastRoomItem): Elemento singolo della collezione in elaborazione.

            Returns:
                tuple[int, str]: Collezione degli elementi estratti o elaborati.
            """
            digits = _NON_DIGIT_RE.sub("", item.room_number)
            return (int(digits) if digits else 9999, item.room_number)

        rooms.sort(key=_room_num_key)
        if excluded_noshow_out is not None:
            excluded_noshow_out.sort(key=_room_num_key)
        if excluded_early_checkout_out is not None:
            excluded_early_checkout_out.sort(key=_room_num_key)
        return rooms


    @staticmethod
    def _raw_resources_from_dto(resources: List[Any]) -> List[dict]:
        """Esegue l'operazione di grezzo risorse / camere da dto (`_raw_resources_from_dto`) di `TeamSystemBreakfastManager`.

        Args:
            resources (List[Any]): Parametro relativo a risorse / camere (`resources`).

        Returns:
            List[dict]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        converted: List[dict] = []
        for idx, res in enumerate(resources or []):
            if getattr(res, "raw_resource", None):
                converted.append(dict(res.raw_resource))
                continue
            guests_payload = []
            for g in getattr(res, "guests", ()) or ():
                if getattr(g, "raw_guest", None):
                    g_dict = {"name": g.full_name, **g.raw_guest}
                else:
                    g_dict = {
                        "name": getattr(g, "full_name", ""),
                        "person": {"birthDate": getattr(g, "birth_date", None)},
                    }
                guests_payload.append({"type": getattr(g, "guest_type", ""), "guest": g_dict})
            notes_payload = [
                {"type": "RESTAURANT", "description": n}
                for n in (getattr(res, "notes", ()) or ())
                if n
            ]
            ci = getattr(res, "check_in_date", None)
            co = getattr(res, "check_out_date", None)
            converted.append(
                {
                    "id": getattr(res, "reservation_id", "") or f"dto_{idx + 1}",
                    "reservationId": getattr(res, "reservation_id", "") or f"dto_{idx + 1}",
                    "phase": getattr(res, "phase", "") or ("CHECKIN" if getattr(res, "is_in_house", True) else "RESERVATION"),
                    "start": ci.isoformat() if isinstance(ci, date) else (str(ci or "")[:10]),
                    "end": co.isoformat() if isinstance(co, date) else (str(co or "")[:10]),
                    "adults": int(getattr(res, "raw_adults", 0) or 0),
                    "children": int(getattr(res, "raw_children", 0) or 0),
                    "resourceOccupancies": [{"resource": {"code": getattr(res, "room_number", "")}}],
                    "chargeCategory": {
                        "name": getattr(res, "board_name", "") or "Camera e Colazione",
                        "breakfastIncluded": getattr(res, "breakfast_included", None),
                    },
                    "reservation": {
                        "id": getattr(res, "reservation_code", ""),
                        "reservationState": {"canceled": bool(getattr(res, "is_canceled", False))},
                        "reference": {"mainGuest": {"name": getattr(res, "booker_name", "")}},
                        "notes": [],
                    },
                    "guestOccupancies": guests_payload,
                    "notes": notes_payload,
                }
            )
        return converted

    def map_cruscotto_to_breakfast_report(
        self,
        occupancy: RawCruscottoOccupancyResult,
        service_date: Optional[date] = None,
        *,
        same_day_effective: bool = False,
        exclude_checked_out_without_box: bool = True,
    ) -> BreakfastDayReport:
        """Normalizza e trasforma Cruscotto PMS a colazioni report (`map_cruscotto_to_breakfast_report`) di `TeamSystemBreakfastManager`.

        Args:
            occupancy (RawCruscottoOccupancyResult): Payload grezzo di occupazione estratto dal Cruscotto TeamSystem.
            service_date (Optional[date]): Data effettiva di fruizione del servizio (colazione o governante).
            same_day_effective (bool): Parametro relativo a medesimo giorno effettivo (`same_day_effective`).
            exclude_checked_out_without_box (bool): Parametro relativo a exclude checked output senza Breakfast Box (`exclude_checked_out_without_box`).

        Returns:
            BreakfastDayReport: Istanza di `BreakfastDayReport` risultante dall'esecuzione.
        """
        eff_service_date = service_date or occupancy.service_date or (occupancy.query_date + timedelta(days=1))
        min_adult_age = get_breakfast_min_adult_age()
        min_child_age = get_breakfast_min_child_age()
        excluded_noshow: List[BreakfastRoomItem] = []
        excluded_early_checkout: List[BreakfastRoomItem] = []
        primary_rr_list = (
            list(occupancy.raw_reserved_resources)
            if occupancy.raw_reserved_resources
            else self._raw_resources_from_dto(list(occupancy.resources or []))
        )
        rooms = self._parse_reserved_resources(
            rr_list=primary_rr_list,
            query_date=occupancy.query_date,
            service_date=eff_service_date,
            min_adult_age=min_adult_age,
            min_child_age=min_child_age,
            same_day_effective=same_day_effective,
            exclude_checked_out_without_box=exclude_checked_out_without_box,
            excluded_noshow_out=excluded_noshow,
            excluded_early_checkout_out=excluded_early_checkout,
        )
        next_query_date = eff_service_date
        next_service_date = eff_service_date + timedelta(days=1)
        next_rr_source = (
            occupancy.next_day_raw_reserved_resources
            if occupancy.next_day_raw_reserved_resources is not None
            else primary_rr_list
        )
        next_day_rooms = self._parse_reserved_resources(
            rr_list=next_rr_source,
            query_date=next_query_date,
            service_date=next_service_date,
            min_adult_age=min_adult_age,
            min_child_age=min_child_age,
            allow_unassigned=True,
            same_day_effective=False,
        )
        forecast_raw = getattr(occupancy, "forecast_raw_reserved_resources", None)
        forecast_days: List[BreakfastForecastDay] = (
            self.compute_forecast_days(
                list(forecast_raw),
                start_service_date=eff_service_date + timedelta(days=2),
                days_count=7,
                min_adult_age=min_adult_age,
                min_child_age=min_child_age,
            )
            if forecast_raw is not None
            else []
        )
        return BreakfastDayReport(
            query_date=occupancy.query_date,
            service_date=eff_service_date,
            rooms=rooms,
            next_day_rooms=next_day_rooms,
            forecast_days=forecast_days,
            excluded_noshow_rooms=excluded_noshow,
            excluded_early_checkout_rooms=excluded_early_checkout,
        )

    def compute_forecast_days(
        self,
        rr_list: List[dict[str, Any]],
        *,
        start_service_date: date,
        days_count: int = 7,
        min_adult_age: Optional[int] = None,
        min_child_age: Optional[int] = None,
    ) -> List[BreakfastForecastDay]:
        """Calcola il riepilogo previsionale colazioni (escluso Room Only) su N giorni consecutivi (`compute_forecast_days`).

        Args:
            rr_list (List[dict[str, Any]]): Risorse riservate grezze estratte dal Cruscotto PMS.
            start_service_date (date): Prima data di fruizione colazione inclusa nel forecast.
            days_count (int): Numero di giorni consecutivi da elaborare (default `7`).
            min_adult_age (Optional[int]): Soglia età adulto (default da configurazione).
            min_child_age (Optional[int]): Soglia età bambino (default da configurazione).

        Returns:
            List[BreakfastForecastDay]: Elenco ordinato di previsioni giornaliere (solo colazioni attive).
        """
        eff_min_adult = get_breakfast_min_adult_age() if min_adult_age is None else int(min_adult_age)
        eff_min_child = get_breakfast_min_child_age() if min_child_age is None else int(min_child_age)
        total_days = max(1, int(days_count or 7))
        result: List[BreakfastForecastDay] = []
        for offset in range(total_days):
            f_service_date = start_service_date + timedelta(days=offset)
            f_query_date = f_service_date - timedelta(days=1)
            day_rooms = self._parse_reserved_resources(
                rr_list=rr_list,
                query_date=f_query_date,
                service_date=f_service_date,
                min_adult_age=eff_min_adult,
                min_child_age=eff_min_child,
                allow_unassigned=True,
                same_day_effective=False,
            )
            bf_rooms = [r for r in day_rooms if r.has_active_breakfast]
            total_col, col_a, col_b, _no, _no_a, _no_b, box_pax = compute_breakfast_pax_breakdown(bf_rooms)
            result.append(
                BreakfastForecastDay(
                    service_date=f_service_date,
                    rooms_count=len(bf_rooms),
                    total_pax=total_col,
                    adults_pax=col_a,
                    children_pax=col_b,
                    box_pax=box_pax,
                )
            )
        return result


def extract_breakfast_report(
    client: Any,
    query_date: date,
    service_date: date,
    progress_cb: Optional[PmsProgressCallback] = None,
    *,
    same_day_effective: bool = False,
) -> BreakfastDayReport:
    """Analizza ed estrae colazioni report (`extract_breakfast_report`) (del modulo Report Colazioni).

    Args:
        client (Any): Parametro relativo a client (`client`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
        service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
        progress_cb (Optional[PmsProgressCallback]): Callback opzionale `(step, total, message)` per notificare l'avanzamento dell'operazione.
        same_day_effective (bool): Parametro relativo a medesimo giorno effettivo (`same_day_effective`).

    Returns:
        BreakfastDayReport: Istanza di `BreakfastDayReport` risultante dall'esecuzione.

    Raises:
        PmsBreakfastExtractionUnsupportedError: Se si verifica una condizione di errore gestita da `PmsBreakfastExtractionUnsupportedError`.
    """
    if hasattr(client, "fetch_cruscotto_occupancy"):
        raw_occ = client.fetch_cruscotto_occupancy(
            query_date=query_date,
            service_date=service_date,
            progress_cb=progress_cb,
        )
        mgr = TeamSystemBreakfastManager(
            base_origin=getattr(client, "base_origin", ""),
            graphql_client=getattr(client, "graphql_client", None),
            timeout_ms=getattr(client, "timeout_ms", 35000),
            dismiss_popups_fn=getattr(client, "_dismiss_popups", None),
        )
        return mgr.map_cruscotto_to_breakfast_report(
            raw_occ,
            service_date=service_date,
            same_day_effective=same_day_effective,
        )
    if hasattr(client, "extract_breakfast_report"):
        return client.extract_breakfast_report(
            query_date=query_date,
            service_date=service_date,
            progress_cb=progress_cb,
        )
    raise PmsBreakfastExtractionUnsupportedError(
        f"Il provider PMS '{getattr(client, 'provider_name', 'unknown')}' non supporta l'estrazione colazioni."
    )
