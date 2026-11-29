"""Modulo `features/breakfast/ui/breakfast_table_presenter.py` dedicato a colazioni tabella presenter UI (del modulo Report Colazioni)."""
from __future__ import annotations

from datetime import date
import logging
from typing import Any, Callable, List, Optional

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from core.formatting import WEEKDAY_SHORT_IT
from core.service_ports import get_core_service_client
from features.breakfast import (
    BreakfastDayReport,
    BreakfastRoomItem,
    get_breakfast_adult_price,
    get_breakfast_box_price,
    get_breakfast_child_price,
    get_breakfast_room_service_price,
    normalize_breakfast_room_key,
)

ReportDispatchStore: Any = None


def _get_report_dispatch_store() -> Any:
    """Carica in modo lazy `ReportDispatchStore` solo quando disponibile (`_get_report_dispatch_store`).

    Returns:
        Any: Classe `ReportDispatchStore` oppure `None` su Thin Client HTTP.
    """
    global ReportDispatchStore
    if ReportDispatchStore is not None:
        return ReportDispatchStore
    try:
        from core.db.report_dispatches import ReportDispatchStore as _DbStore
        ReportDispatchStore = _DbStore
    except ImportError:
        return None
    return ReportDispatchStore

logger = logging.getLogger(__name__)

COL_ROOM = 0
COL_BOOKER = 1
COL_GUESTS = 2
COL_BOARD = 3
COL_ADULTS = 4
COL_CHILDREN = 5
COL_BOX = 6
COL_FREE = 7
COL_ROOM_SERVICE = 8
COL_INFANTS = 9
COL_TOT_PAX = 10
COL_TOT_COST = 11
COL_STATUS = 12


def _build_ledger_entries_for_report(
    active_rooms: list[BreakfastRoomItem],
    room_service_price: float,
) -> list[dict[str, Any]]:
    """Costruisce e restituisce registro giornaliero colazioni voci per report (`_build_ledger_entries_for_report`) (del modulo Report Colazioni).

    Args:
        active_rooms (list[BreakfastRoomItem]): Parametro relativo a attivo camere (`active_rooms`).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        list[dict[str, Any]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    entries: list[dict[str, Any]] = []
    for rm in active_rooms:
        if getattr(rm, "is_manual_override", False):
            rm_src = "manual_override" if rm.reservation_id else "manual_extra"
        elif not rm.reservation_id:
            rm_src = "manual_extra"
        else:
            rm_src = "pms"
        base_meta = {
            "room_number": str(rm.room_number or "").strip(),
            "reservation_id": str(rm.reservation_id or "").strip(),
            "reservation_code": str(rm.reservation_code or "").strip(),
            "booker_name": str(rm.booker_name or "").strip(),
            "guest_names": str(rm.guest_names or "").strip(),
            "meal_note": str(rm.meal_note or "").strip(),
            "check_in_date": rm.check_in_date.isoformat() if rm.check_in_date else None,
            "check_out_date": rm.check_out_date.isoformat() if rm.check_out_date else None,
        }
        entries.append(
            {
                **base_meta,
                "board_name": str(rm.board_name or "Camera e Colazione").strip(),
                "adults_normal": int(rm.adults_normal),
                "children_normal": int(rm.children_normal),
                "box_count": int(rm.box_count),
                "free_count": int(rm.free_count),
                "infants_count": int(rm.infants_count),
                "is_room_service": False,
                "entry_source": rm_src,
            }
        )
        if rm.has_active_room_service:
            rs_src = "manual_override" if (getattr(rm, "is_manual_override", False) or not rm.reservation_id) else "pms"
            entries.append(
                {
                    **base_meta,
                    "board_name": "Room Service",
                    "adults_normal": 0,
                    "children_normal": 0,
                    "box_count": 0,
                    "free_count": 0,
                    "infants_count": 0,
                    "is_room_service": True,
                    "pax_display": "R.S.",
                    "total_pax": 0,
                    "total_cost": rm.effective_room_service_cost(room_service_price),
                    "preserve_explicit_cost": True,
                    "entry_source": rs_src,
                }
            )
    return entries


def _merge_preserved_manual_extra_entries(
    entries: list[dict[str, Any]],
    existing: Optional[dict[str, Any]],
    active_keys: set[str],
    report_rs_keys: set[str],
    all_report_keys: Optional[set[str]] = None,
) -> None:
    """Normalizza e trasforma preserved manuale aggiuntivo voci (`_merge_preserved_manual_extra_entries`) (del modulo Report Colazioni).

    Args:
        entries (list[dict[str, Any]]): Parametro relativo a voci (`entries`).
        existing (Optional[dict[str, Any]]): Parametro relativo a esistente (`existing`).
        active_keys (set[str]): Parametro relativo a attivo chiavi (`active_keys`).
        report_rs_keys (set[str]): Parametro relativo a report Room Service chiavi (`report_rs_keys`).
        all_report_keys (Optional[set[str]]): Chiavi di tutte le camere presenti nella tabella UI (incluse Room Only azzerate).
    """
    if not existing or not isinstance(existing, dict):
        return
    known_ui_keys = all_report_keys or set()
    for prev_e in existing.get("entries") or []:
        rk = normalize_breakfast_room_key(prev_e.get("room_number"))
        prev_src = str(prev_e.get("entry_source") or "").strip().lower()
        # Non ripristinare override di camere che l'operatore ha appena rivisto/azzerato nella tabella UI
        if prev_src == "manual_override" and rk and rk in known_ui_keys:
            continue
        if prev_e.get("is_room_service"):
            if prev_src in ("manual_extra", "excel_import") and (
                not rk or rk not in report_rs_keys
            ):
                entries.append(dict(prev_e))
        elif prev_src == "manual_extra":
            if not rk or rk not in active_keys:
                entries.append(dict(prev_e))


def persist_manual_breakfast_baseline_and_ledger(
    rep: BreakfastDayReport,
    *,
    channel: str,
    recipients: str = "",
    adult_price: Optional[float] = None,
    child_price: Optional[float] = None,
    box_price: Optional[float] = None,
    room_service_price: Optional[float] = None,
    core_client_factory: Optional[Callable[[], Any]] = None,
    dispatch_store: Any = None,
    record_dispatch: bool = True,
) -> None:
    """Salva in modo persistente manuale colazioni baseline e registro giornaliero colazioni (`persist_manual_breakfast_baseline_and_ledger`) (del modulo Report Colazioni).

    Args:
        rep (BreakfastDayReport): Parametro relativo a rep (`rep`).
        channel (str): Canale di invio o distribuzione utilizzato (es. `'email'`, `'whatsapp'`, `'both'`).
        recipients (str): Lista o stringa di destinatari (indirizzi email o numeri telefonici).
        adult_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (Optional[float]): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (Optional[float]): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (Optional[float]): Tariffa unitaria applicata per il supplemento Room Service.
        core_client_factory (Optional[Callable[[], Any]]): Funzione callable o callback per nucleo client factory (`core_client_factory`).
        dispatch_store (Any): Parametro relativo a invio archivio / store (`dispatch_store`).
        record_dispatch (bool): Se `True`, aggiorna anche la baseline di invio in `report_dispatches` (usare `False` per solo salvataggio override DB).
    """
    ap = adult_price if adult_price is not None else get_breakfast_adult_price()
    cp = child_price if child_price is not None else get_breakfast_child_price()
    bp = box_price if box_price is not None else get_breakfast_box_price()
    rsp = room_service_price if room_service_price is not None else get_breakfast_room_service_price()
    summary = (
        f"Report Colazioni {rep.service_date:%d/%m/%Y} "
        f"({len(rep.rooms_with_breakfast)} camere, {rep.total_pax_breakfast} pax)"
    )

    if not rep.rooms:
        logger.debug("Skipping breakfast baseline/ledger save on empty report (%s)", rep.service_date)
        return

    core_cli = (core_client_factory or get_core_service_client)()
    if record_dispatch:
        store_cls = dispatch_store or _get_report_dispatch_store()
        dispatch_kwargs = {
            "report_key": "breakfast.daily",
            "report_date": rep.service_date.isoformat(),
            "content_hash": rep.service_content_fingerprint(),
            "channel": channel,
            "recipients": recipients,
            "trigger_source": "manual_ui",
            "summary": summary,
            "snapshot_json": rep.to_dispatch_snapshot_json(),
        }
        try:
            core_cli.record_report_dispatch(**dispatch_kwargs)
        except Exception:
            logger.debug("Could not record breakfast baseline via CoreApiClient (%s)", channel, exc_info=True)
            if store_cls is not None:
                try:
                    store_cls.record_dispatch(**dispatch_kwargs)
                except Exception:
                    logger.debug("Could not record breakfast baseline locally (%s)", channel, exc_info=True)

    try:
        active_rooms = rep.rooms_with_breakfast
        active_keys = {normalize_breakfast_room_key(rm.room_number) for rm in active_rooms if rm.room_number}
        report_rs_keys = {
            normalize_breakfast_room_key(rm.room_number)
            for rm in active_rooms
            if rm.has_active_room_service and rm.room_number
        }
        entries = _build_ledger_entries_for_report(active_rooms, rsp)
        existing = core_cli.get_breakfast_ledger_day(rep.service_date)
        if not entries and existing and (
            int(existing.get("total_rooms") or 0) > 0
            or int(existing.get("total_rs_rooms") or 0) > 0
        ):
            logger.info(
                "Preserving populated breakfast DB ledger for %s rather than overwriting with 0 rooms.",
                rep.service_date,
            )
            return

        all_report_keys = {normalize_breakfast_room_key(rm.room_number) for rm in rep.rooms if rm.room_number}
        _merge_preserved_manual_extra_entries(
            entries,
            existing,
            active_keys,
            report_rs_keys,
            all_report_keys=all_report_keys,
        )
        core_cli.save_breakfast_ledger_day(
            service_date=rep.service_date,
            entries=entries,
            query_date=rep.query_date,
            adult_price=ap,
            child_price=cp,
            box_price=bp,
            room_service_price=rsp,
            source="manual_ui",
            sync_excel=False,
        )
    except Exception:
        logger.debug("Could not persist breakfast daily ledger (%s)", channel, exc_info=True)


def format_price_tag(val: float) -> str:
    """Formatta e genera l'output per prezzo etichetta (`format_price_tag`) (del modulo Report Colazioni).

    Args:
        val (float): Valore di input da elaborare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    f_val = float(val)
    return f"€{int(f_val)}" if f_val.is_integer() else f"€{f_val:.2f}"


def build_table_headers(
    tr_fn: Callable[[str], str],
    *,
    adult_price: float,
    child_price: float,
    box_price: float,
    room_service_price: float,
) -> list[str]:
    """Costruisce e restituisce tabella intestazioni (`build_table_headers`) (del modulo Report Colazioni).

    Args:
        tr_fn (Callable[[str], str]): Funzione callable o callback per traduzione funzione (`tr_fn`).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        list[str]: Collezione degli elementi estratti o elaborati.
    """
    return [
        tr_fn("Camera"),
        tr_fn("Prenotante"),
        tr_fn("Ospiti"),
        tr_fn("Trattamento"),
        tr_fn("Adulti ({p})").format(p=format_price_tag(adult_price)),
        tr_fn("Bambini ({p})").format(p=format_price_tag(child_price)),
        tr_fn("Box ({p})").format(p=format_price_tag(box_price)),
        tr_fn("Free (€0)"),
        tr_fn("Room Service ({p})").format(p=format_price_tag(room_service_price)),
        tr_fn("Neonati (<=3a)"),
        tr_fn("Tot. Pax"),
        tr_fn("Tot. Costo (€)"),
        tr_fn("Stato Check-in"),
    ]


def row_rs_widgets(table: QTableWidget, row: int) -> tuple[Optional[QCheckBox], Optional[QDoubleSpinBox]]:
    """Esegue l'operazione di riga Room Service widget grafici (`row_rs_widgets`) (del modulo Report Colazioni).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        row (int): Riga dati (modello ORM, dizionario o elemento di tabella).

    Returns:
        tuple[Optional[QCheckBox], Optional[QDoubleSpinBox]]: Collezione degli elementi estratti o elaborati.
    """
    wrap = table.cellWidget(row, COL_ROOM_SERVICE)
    if wrap is not None:
        return getattr(wrap, "_checkbox", None), getattr(wrap, "_price_spin", None)
    return None, None


def row_breakfast_pax(table: QTableWidget, row: int) -> int:
    """Esegue l'operazione di riga colazioni ospiti (pax) (`row_breakfast_pax`) (del modulo Report Colazioni).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        row (int): Riga dati (modello ORM, dizionario o elemento di tabella).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    cols = (COL_ADULTS, COL_CHILDREN, COL_BOX, COL_FREE)
    return sum(
        w.value() if isinstance(w, QSpinBox) else 0
        for w in (table.cellWidget(row, c) for c in cols)
    )


def resolve_widget_row(table: QTableWidget, widget: QWidget) -> int:
    """Individua e risolve widget grafico riga (`resolve_widget_row`) (del modulo Report Colazioni).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        widget (QWidget): Parametro relativo a widget grafico (`widget`).

    Returns:
        int: Valore numerico o monetario calcolato.
    """
    cols = (COL_ADULTS, COL_CHILDREN, COL_BOX, COL_FREE, COL_ROOM_SERVICE)
    for r in range(table.rowCount()):
        for c in cols:
            if table.cellWidget(r, c) is widget:
                return r
    return -1


def recalculate_row(
    table: QTableWidget,
    row: int,
    *,
    adult_price: float,
    child_price: float,
    box_price: float,
    room_service_price: float,
    tr_fn: Callable[[str], str],
) -> None:
    """Esegue l'operazione di ricalcolo riga (`recalculate_row`) (del modulo Report Colazioni).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        row (int): Riga dati (modello ORM, dizionario o elemento di tabella).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.
        tr_fn (Callable[[str], str]): Funzione callable o callback per traduzione funzione (`tr_fn`).
    """
    sp_a = table.cellWidget(row, COL_ADULTS)
    sp_c = table.cellWidget(row, COL_CHILDREN)
    sp_b = table.cellWidget(row, COL_BOX)
    sp_f = table.cellWidget(row, COL_FREE)
    chk_rs, sp_rs = row_rs_widgets(table, row)
    rs_wrap = table.cellWidget(row, COL_ROOM_SERVICE)

    a_cnt = sp_a.value() if isinstance(sp_a, QSpinBox) else 0
    c_cnt = sp_c.value() if isinstance(sp_c, QSpinBox) else 0
    b_cnt = sp_b.value() if isinstance(sp_b, QSpinBox) else 0
    f_cnt = sp_f.value() if isinstance(sp_f, QSpinBox) else 0

    tot_pax = a_cnt + c_cnt + b_cnt + f_cnt
    has_bf = tot_pax > 0

    if isinstance(chk_rs, QCheckBox) and isinstance(sp_rs, QDoubleSpinBox):
        if not has_bf:
            chk_rs.blockSignals(True)
            chk_rs.setChecked(False)
            chk_rs.setEnabled(False)
            chk_rs.blockSignals(False)
            sp_rs.blockSignals(True)
            sp_rs.setValue(room_service_price)
            sp_rs.setEnabled(False)
            sp_rs._custom_override = False  # type: ignore[attr-defined]
            sp_rs.blockSignals(False)
            tip = tr_fn(
                "Room Service non disponibile su camere Room Only senza colazione: "
                "aggiungi prima almeno 1 colazione (Adulti, Bambini, Box o Free)."
            )
        else:
            chk_rs.setEnabled(True)
            sp_rs.setEnabled(chk_rs.isChecked())
            tip = tr_fn(
                "Attiva il supplemento Room Service per questa camera "
                "(importo modificabile singolarmente nel campo accanto)."
            )
        chk_rs.setToolTip(tip)
        if rs_wrap is not None:
            rs_wrap.setToolTip(tip)

    rs_active = bool(has_bf and isinstance(chk_rs, QCheckBox) and chk_rs.isChecked())
    rs_cost = sp_rs.value() if (rs_active and isinstance(sp_rs, QDoubleSpinBox)) else 0.0
    tot_cost = (a_cnt * adult_price) + (c_cnt * child_price) + (b_cnt * box_price) + rs_cost

    item_pax = table.item(row, COL_TOT_PAX)
    if item_pax:
        item_pax.setText(str(tot_pax))

    item_cost = table.item(row, COL_TOT_COST)
    if item_cost:
        item_cost.setText(f"{tot_cost:.2f}")


def append_room_row(
    table: QTableWidget,
    rm: BreakfastRoomItem,
    *,
    adult_price: float,
    child_price: float,
    box_price: float,
    room_service_price: float,
    service_date: Optional[date],
    tr_fn: Callable[[str], str],
    on_count_changed: Callable[[QWidget], None],
    on_rs_toggle: Callable[[QWidget], None],
    on_rs_price_changed: Callable[[QWidget], None],
) -> None:
    """Esegue l'operazione di accodamento camera riga (`append_room_row`) (del modulo Report Colazioni).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        rm (BreakfastRoomItem): Parametro relativo a rm (`rm`).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.
        service_date (Optional[date]): Data effettiva di fruizione del servizio (colazione o governante).
        tr_fn (Callable[[str], str]): Funzione callable o callback per traduzione funzione (`tr_fn`).
        on_count_changed (Callable[[QWidget], None]): Parametro relativo a su conteggio modificato (`on_count_changed`).
        on_rs_toggle (Callable[[QWidget], None]): Parametro relativo a su Room Service commutazione (`on_rs_toggle`).
        on_rs_price_changed (Callable[[QWidget], None]): Parametro relativo a su Room Service prezzo modificato (`on_rs_price_changed`).
    """
    row_idx = table.rowCount()
    table.insertRow(row_idx)

    item_room = QTableWidgetItem(str(rm.room_number))
    item_room.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    item_room.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    item_room.setData(Qt.ItemDataRole.UserRole, rm)
    table.setItem(row_idx, COL_ROOM, item_room)

    table.setItem(row_idx, COL_BOOKER, QTableWidgetItem(rm.booker_name))
    table.setItem(row_idx, COL_GUESTS, QTableWidgetItem(rm.guest_names))
    board_lbl = rm.board_name or ("Camera e Colazione" if rm.has_breakfast_included else "Room Only")
    table.setItem(row_idx, COL_BOARD, QTableWidgetItem(board_lbl))

    for col, val in (
        (COL_ADULTS, rm.adults_normal),
        (COL_CHILDREN, rm.children_normal),
        (COL_BOX, rm.box_count),
        (COL_FREE, rm.free_count),
    ):
        spin = QSpinBox()
        spin.setRange(0, 30)
        spin.setValue(val)
        spin.valueChanged.connect(lambda _v=0, w=spin: on_count_changed(w))
        table.setCellWidget(row_idx, col, spin)

    has_bf = rm.has_active_breakfast
    rs_active = rm.has_active_room_service
    has_custom_rs = rm.room_service_price_override is not None
    init_rs_price = float(rm.room_service_price_override) if has_custom_rs else float(room_service_price)

    rs_wrap = QWidget()
    rs_lay = QHBoxLayout(rs_wrap)
    rs_lay.setContentsMargins(4, 1, 4, 1)
    rs_lay.setSpacing(4)

    chk_rs = QCheckBox()
    chk_rs.setEnabled(has_bf)
    chk_rs.setChecked(rs_active)

    sp_rs_price = QDoubleSpinBox()
    sp_rs_price.setRange(0.0, 1000.0)
    sp_rs_price.setDecimals(2)
    sp_rs_price.setPrefix("€ ")
    sp_rs_price.setValue(init_rs_price)
    sp_rs_price.setEnabled(rs_active)
    sp_rs_price._custom_override = has_custom_rs  # type: ignore[attr-defined]

    rs_lay.addWidget(chk_rs)
    rs_lay.addWidget(sp_rs_price, 1)
    rs_wrap._checkbox = chk_rs  # type: ignore[attr-defined]
    rs_wrap._price_spin = sp_rs_price  # type: ignore[attr-defined]

    tip = (
        tr_fn(
            "Attiva il supplemento Room Service per questa camera "
            "(importo modificabile singolarmente nel campo accanto)."
        )
        if has_bf
        else tr_fn(
            "Room Service non disponibile su camere Room Only senza colazione: "
            "aggiungi prima almeno 1 colazione (Adulti, Bambini, Box o Free)."
        )
    )
    rs_wrap.setToolTip(tip)
    chk_rs.setToolTip(tip)
    chk_rs.stateChanged.connect(lambda _st=0, w=rs_wrap: on_rs_toggle(w))
    sp_rs_price.valueChanged.connect(lambda _val=0.0, w=rs_wrap: on_rs_price_changed(w))
    table.setCellWidget(row_idx, COL_ROOM_SERVICE, rs_wrap)

    item_infant = QTableWidgetItem(str(rm.infants_count) if rm.infants_count > 0 else "-")
    item_infant.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    table.setItem(row_idx, COL_INFANTS, item_infant)

    item_pax = QTableWidgetItem(str(rm.total_pax_breakfast))
    item_pax.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    item_pax.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    table.setItem(row_idx, COL_TOT_PAX, item_pax)

    cost_val = rm.total_cost(adult_price, child_price, box_price, room_service_price)
    item_cost = QTableWidgetItem(f"{cost_val:.2f}")
    item_cost.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    item_cost.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    table.setItem(row_idx, COL_TOT_COST, item_cost)

    status_label = QLabel()
    if rm.is_in_house:
        if rm.check_out_date and service_date and rm.check_out_date == service_date:
            status_label.setText(tr_fn("🔵 In casa (Partenza)"))
            status_label.setStyleSheet("color: #0284c7; font-weight: bold; padding: 2px;")
        else:
            status_label.setText(tr_fn("🟢 In casa"))
            status_label.setStyleSheet("color: #15803d; font-weight: bold; padding: 2px;")
    else:
        status_label.setText(tr_fn("🟠 Arrivo (Da effettuare)"))
        status_label.setStyleSheet("color: #b45309; font-weight: bold; padding: 2px;")
    status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    table.setCellWidget(row_idx, COL_STATUS, status_label)


def _read_room_item_from_row(
    table: QTableWidget,
    r_idx: int,
    *,
    query_date: date,
    service_date: date,
    room_service_price: float,
) -> BreakfastRoomItem:
    """Recupera e restituisce camera elemento da riga (`_read_room_item_from_row`) (del modulo Report Colazioni).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        r_idx (int): Valore numerico o indice per r idx (`r_idx`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
        service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.

    Returns:
        BreakfastRoomItem: Istanza di `BreakfastRoomItem` risultante dall'esecuzione.
    """
    r_item = table.item(r_idx, COL_ROOM)
    r_num = (r_item.text() if r_item else "").strip()
    booker_item = table.item(r_idx, COL_BOOKER)
    guests_item = table.item(r_idx, COL_GUESTS)
    board_item = table.item(r_idx, COL_BOARD)
    booker = booker_item.text() if booker_item else ""
    guests = guests_item.text() if guests_item else ""
    board = board_item.text() if board_item else "Camera e Colazione"

    sp_a = table.cellWidget(r_idx, COL_ADULTS)
    sp_c = table.cellWidget(r_idx, COL_CHILDREN)
    sp_b = table.cellWidget(r_idx, COL_BOX)
    sp_f = table.cellWidget(r_idx, COL_FREE)
    chk_rs, sp_rs = row_rs_widgets(table, r_idx)

    a_cnt = sp_a.value() if isinstance(sp_a, QSpinBox) else 0
    c_cnt = sp_c.value() if isinstance(sp_c, QSpinBox) else 0
    b_cnt = sp_b.value() if isinstance(sp_b, QSpinBox) else 0
    f_cnt = sp_f.value() if isinstance(sp_f, QSpinBox) else 0

    status_w = table.cellWidget(r_idx, COL_STATUS)
    is_in_house = not (isinstance(status_w, QLabel) and "arrivo" in status_w.text().lower())
    has_bb = bool(a_cnt + c_cnt + b_cnt + f_cnt > 0)
    rs_active = bool(has_bb and isinstance(chk_rs, QCheckBox) and chk_rs.isChecked())
    rs_override: Optional[float] = None
    if rs_active and isinstance(sp_rs, QDoubleSpinBox):
        if getattr(sp_rs, "_custom_override", False) or abs(sp_rs.value() - room_service_price) > 1e-6:
            rs_override = round(max(0.0, float(sp_rs.value())), 2)

    orig_rm: Optional[BreakfastRoomItem] = r_item.data(Qt.ItemDataRole.UserRole) if r_item else None
    if orig_rm is not None:
        pms_bb = (
            orig_rm.pms_has_breakfast_included
            if orig_rm.pms_has_breakfast_included is not None
            else orig_rm.has_breakfast_included
        )
        pms_a = orig_rm.pms_adults_normal if orig_rm.pms_adults_normal is not None else orig_rm.adults_normal
        pms_c = orig_rm.pms_children_normal if orig_rm.pms_children_normal is not None else orig_rm.children_normal
        pms_b = orig_rm.pms_box_count if orig_rm.pms_box_count is not None else orig_rm.box_count
        pms_f = orig_rm.pms_free_count if orig_rm.pms_free_count is not None else orig_rm.free_count
        pms_rs = orig_rm.pms_room_service if orig_rm.pms_room_service is not None else orig_rm.has_active_room_service
        modified_vs_pms = (
            a_cnt != pms_a
            or c_cnt != pms_c
            or b_cnt != pms_b
            or f_cnt != pms_f
            or rs_active != pms_rs
            or rs_override != orig_rm.room_service_price_override
        )
        return BreakfastRoomItem(
            room_number=r_num,
            reservation_id=orig_rm.reservation_id,
            reservation_code=orig_rm.reservation_code,
            booker_name=booker or orig_rm.booker_name,
            guest_names=guests or orig_rm.guest_names,
            board_name=board,
            has_breakfast_included=has_bb,
            check_in_date=orig_rm.check_in_date or query_date,
            check_out_date=orig_rm.check_out_date or service_date,
            is_in_house=is_in_house,
            adults_normal=a_cnt,
            children_normal=c_cnt,
            box_count=b_cnt,
            free_count=f_cnt,
            infants_count=orig_rm.infants_count,
            room_service=rs_active,
            room_service_price_override=rs_override,
            room_pax_adults=max(orig_rm.room_pax_adults, a_cnt + b_cnt + f_cnt),
            room_pax_children=max(orig_rm.room_pax_children, c_cnt),
            meal_note=orig_rm.meal_note,
            guests=list(orig_rm.guests),
            is_manual_override=bool(modified_vs_pms),
            pms_has_breakfast_included=bool(pms_bb),
            pms_adults_normal=pms_a,
            pms_children_normal=pms_c,
            pms_box_count=pms_b,
            pms_free_count=pms_f,
            pms_room_service=bool(pms_rs),
        )
    return BreakfastRoomItem(
        room_number=r_num,
        reservation_id="",
        reservation_code="",
        booker_name=booker,
        guest_names=guests,
        board_name=board,
        has_breakfast_included=has_bb,
        check_in_date=query_date,
        check_out_date=service_date,
        is_in_house=is_in_house,
        adults_normal=a_cnt,
        children_normal=c_cnt,
        box_count=b_cnt,
        free_count=f_cnt,
        infants_count=0,
        room_service=rs_active,
        room_service_price_override=rs_override,
        room_pax_adults=max(a_cnt + b_cnt + f_cnt, 1),
        room_pax_children=c_cnt,
        is_manual_override=True,
        pms_has_breakfast_included=False,
    )


def _merge_next_day_rooms(
    rooms: List[BreakfastRoomItem],
    existing_report: Optional[BreakfastDayReport],
    service_date: date,
) -> Optional[List[BreakfastRoomItem]]:
    """Normalizza e trasforma successivo giorno camere (`_merge_next_day_rooms`) (del modulo Report Colazioni).

    Args:
        rooms (List[BreakfastRoomItem]): Parametro relativo a camere (`rooms`).
        existing_report (Optional[BreakfastDayReport]): Parametro relativo a esistente report (`existing_report`).
        service_date (date): Data effettiva di fruizione del servizio (colazione o governante).

    Returns:
        Optional[List[BreakfastRoomItem]]: Collezione degli elementi estratti o elaborati.
    """
    if (
        existing_report is None
        or existing_report.next_day_rooms is None
        or existing_report.service_date != service_date
    ):
        return None
    staying_rooms = [rm for rm in rooms if rm.check_out_date is None or rm.check_out_date > service_date]
    staying_res_ids = {rm.reservation_id for rm in staying_rooms if rm.reservation_id}
    staying_assigned_rooms = {
        rm.room_number
        for rm in staying_rooms
        if rm.room_number and not rm.room_number.startswith("Non ass.")
    }
    arriving_next_day: List[BreakfastRoomItem] = []
    for rm in existing_report.next_day_rooms:
        if rm.reservation_id and rm.reservation_id in staying_res_ids:
            continue
        if (
            rm.room_number in staying_assigned_rooms
            and not (rm.check_in_date is not None and rm.check_in_date >= service_date)
        ):
            continue
        arriving_next_day.append(rm)
    return staying_rooms + arriving_next_day


def build_report_from_table(
    table: QTableWidget,
    *,
    query_date: date,
    service_date: date,
    room_service_price: float,
    existing_report: Optional[BreakfastDayReport],
) -> BreakfastDayReport:
    """Costruisce e restituisce report da tabella (`build_report_from_table`) (del modulo Report Colazioni).

    Args:
        table (QTableWidget): Parametro relativo a tabella (`table`).
        query_date (date): Data di interrogazione del Cruscotto o del Planning PMS.
        service_date (date): Data effettiva di fruizione del servizio (colazione o governante).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.
        existing_report (Optional[BreakfastDayReport]): Parametro relativo a esistente report (`existing_report`).

    Returns:
        BreakfastDayReport: Istanza di `BreakfastDayReport` risultante dall'esecuzione.
    """
    rooms = [
        _read_room_item_from_row(
            table,
            r_idx,
            query_date=query_date,
            service_date=service_date,
            room_service_price=room_service_price,
        )
        for r_idx in range(table.rowCount())
    ]
    preserved_forecast = (
        list(existing_report.forecast_days)
        if existing_report is not None and existing_report.service_date == service_date
        else []
    )
    return BreakfastDayReport(
        query_date=query_date,
        service_date=service_date,
        rooms=rooms,
        next_day_rooms=_merge_next_day_rooms(rooms, existing_report, service_date),
        forecast_days=preserved_forecast,
    )


def update_summary_labels(
    rep: BreakfastDayReport,
    *,
    adult_price: float,
    child_price: float,
    box_price: float,
    room_service_price: float,
    lbl_tot_rooms: QLabel,
    lbl_tot_pax: QLabel,
    lbl_tot_rs: QLabel,
    lbl_tot_cost: QLabel,
    lbl_pending_checkin: QLabel,
    lbl_forecast_summary: Optional[QLabel] = None,
) -> None:
    """Aggiorna e sincronizza riepilogo etichette (`update_summary_labels`) (del modulo Report Colazioni).

    Args:
        rep (BreakfastDayReport): Parametro relativo a rep (`rep`).
        adult_price (float): Tariffa giornaliera colazione applicata per ciascun ospite adulto.
        child_price (float): Tariffa giornaliera colazione applicata per ciascun bambino.
        box_price (float): Tariffa unitaria applicata per ciascun Breakfast Box (cestino colazione).
        room_service_price (float): Tariffa unitaria applicata per il supplemento Room Service.
        lbl_tot_rooms (QLabel): Parametro relativo a lbl totale camere (`lbl_tot_rooms`).
        lbl_tot_pax (QLabel): Parametro relativo a lbl totale ospiti (pax) (`lbl_tot_pax`).
        lbl_tot_rs (QLabel): Parametro relativo a lbl totale Room Service (`lbl_tot_rs`).
        lbl_tot_cost (QLabel): Importo o valore economico per lbl totale cost (`lbl_tot_cost`).
        lbl_pending_checkin (QLabel): Parametro relativo a lbl in attesa check-in (`lbl_pending_checkin`).
        lbl_forecast_summary (Optional[QLabel]): Etichetta opzionale per mostrare l'anteprima del Forecast +7 giorni.
    """
    col_rooms = rep.rooms_with_breakfast
    rs_rooms = rep.rooms_with_room_service
    rs_cost = round(sum(r.effective_room_service_cost(room_service_price) for r in rs_rooms), 2)
    tot_pax = rep.total_pax_breakfast
    tot_cost = rep.total_cost(adult_price, child_price, box_price, room_service_price)

    lbl_tot_rooms.setText(f"Camere con Colazione: <strong>{len(col_rooms)}</strong>")
    lbl_tot_pax.setText(f"Totale Pax Colazione: <strong>{tot_pax}</strong>")
    lbl_tot_rs.setText(f"Room Service: <strong style='color: #9d174d;'>{len(rs_rooms)} (€ {rs_cost:.2f})</strong>")
    lbl_tot_cost.setText(f"Totale Importo: <strong style='color: #059669;'>€ {tot_cost:.2f}</strong>")

    pending = rep.pending_checkin_rooms
    if pending:
        pending_str = ", ".join(f"#{r}" for r in pending)
        lbl_pending_checkin.setText(f"⚠️ Camere ancora in attesa di check-in ({len(pending)}): {pending_str}")
    else:
        lbl_pending_checkin.setText("✅ Tutte le camere risultano già in casa.")

    if lbl_forecast_summary is not None:
        fc_days = getattr(rep, "forecast_days", None) or []
        if fc_days:
            items = [
                f"<b>{WEEKDAY_SHORT_IT[d.service_date.weekday()].capitalize()} {d.service_date:%d/%m}</b>: "
                f"{d.total_pax} pax ({d.rooms_count} cam.)"
                for d in fc_days
            ]
            lbl_forecast_summary.setText("📅 Forecast +7gg (escl. Room Only): " + " &nbsp;|&nbsp; ".join(items))
            lbl_forecast_summary.setVisible(True)
        else:
            lbl_forecast_summary.setText("")
            lbl_forecast_summary.setVisible(False)
