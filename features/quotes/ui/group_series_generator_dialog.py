"""Generatore / Importatore rapido per Serie di Gruppi con modello camere, date e fasce stagionali (`group_series_generator_dialog.py`)."""
from __future__ import annotations

from datetime import date, timedelta
import re
from typing import Any, Optional

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from features.quotes.domain.value_objects import round_currency
from features.quotes.ui.components.catalog_snapshot import CatalogSnapshot


_DATE_TOKEN_RE = re.compile(r"\b(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?\b")
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")


def _parse_single_date_match(day_s: str, month_s: str, year_s: Optional[str], default_year: int) -> Optional[date]:
    """Converte una tripla giorno/mese/anno opzionale in `datetime.date` (`_parse_single_date_match`).

    Args:
        day_s (str): Giorno testuale (`1`..`31`).
        month_s (str): Mese testuale (`1`..`12`).
        year_s (Optional[str]): Anno opzionale a 2 o 4 cifre.
        default_year (int): Anno predefinito quando omesso nella stringa.

    Returns:
        Optional[date]: Data valida oppure `None` se non valida.
    """
    try:
        day = int(day_s)
        month = int(month_s)
        if year_s:
            yr = int(year_s)
            if yr < 100:
                yr += 2000
        else:
            yr = int(default_year)
        return date(yr, month, day)
    except ValueError:
        return None


def parse_series_dates_text(
    raw_text: str,
    *,
    default_nights: int = 2,
    default_year: Optional[int] = None,
    label_pattern: str = "Gruppo {n}",
) -> tuple[list[dict[str, Any]], list[str]]:
    """Analizza un elenco testuale di date (incollato da email o Excel) in slot gruppo (`parse_series_dates_text`).

    Formati supportati per riga:
    - `12/04/2027 - 15/04/2027` oppure `12/04/2027 -> 15/04/2027` oppure `12/04/2027<TAB>15/04/2027`
    - `Gruppo Primavera | 12/04/2027 - 15/04/2027` (oppure `Tour 01; 12/04/2027 - 15/04/2027`)
    - `2027-04-12 - 2027-04-15` (ISO)
    - `12/04 - 15/04` (usa `default_year`)
    - `12/04/2027` (solo check-in: aggiunge automaticamente `default_nights`)

    Args:
        raw_text (str): Testo multi-riga incollato dall'operatore.
        default_nights (int): Notti predefinite quando viene indicata una sola data per riga.
        default_year (Optional[int]): Anno di fallback se non indicato (default anno corrente).
        label_pattern (str): Modello etichetta quando non presente nella riga (es. `'Gruppo {n}'`).

    Returns:
        tuple[list[dict[str, Any]], list[str]]: Coppia `(slots, errors)` dove ogni slot contiene `label`, `check_in`, `check_out`.
    """
    eff_year = int(default_year or date.today().year)
    eff_nights = max(1, int(default_nights or 1))
    slots: list[dict[str, Any]] = []
    errors: list[str] = []

    for line_no, raw_line in enumerate((raw_text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        explicit_label = ""
        parse_part = line
        for sep in ("|", ";"):
            if sep in line:
                left, right = line.split(sep, 1)
                if not _DATE_TOKEN_RE.search(left) and not _ISO_DATE_RE.search(left):
                    explicit_label = left.strip()
                    parse_part = right.strip()
                break

        found_dates: list[date] = []
        iso_matches = list(_ISO_DATE_RE.finditer(parse_part))
        if iso_matches:
            for m in iso_matches:
                try:
                    found_dates.append(date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
                except ValueError:
                    pass
        else:
            for m in _DATE_TOKEN_RE.finditer(parse_part):
                dt = _parse_single_date_match(m.group(1), m.group(2), m.group(3), eff_year)
                if dt is not None:
                    found_dates.append(dt)

        if not found_dates:
            errors.append(f"Riga {line_no}: nessuna data riconosciuta ('{line[:40]}').")
            continue

        cin = found_dates[0]
        if len(found_dates) >= 2:
            cout = found_dates[1]
            if cout <= cin:
                # Se solo giorno/mese a cavallo d'anno (es. 30/12 - 02/01)
                try:
                    cout_next = date(cout.year + 1, cout.month, cout.day)
                except ValueError:
                    cout_next = cin + timedelta(days=eff_nights)
                if cout_next > cin and (cout_next - cin).days <= 60:
                    cout = cout_next
                else:
                    errors.append(
                        f"Riga {line_no}: check-out ({cout.strftime('%d/%m/%Y')}) non successivo a check-in ({cin.strftime('%d/%m/%Y')})."
                    )
                    continue
        else:
            cout = cin + timedelta(days=eff_nights)

        idx_n = len(slots) + 1
        lbl = explicit_label or label_pattern.replace("{n}", str(idx_n))
        slots.append({"label": lbl, "check_in": cin, "check_out": cout})

    return slots, errors


def generate_recurring_series_dates(
    start_date: date,
    *,
    count: int,
    interval_days: int,
    nights: int,
    label_pattern: str = "Gruppo {n}",
) -> list[dict[str, Any]]:
    """Genera una sequenza ricorrente di partenze gruppo (`generate_recurring_series_dates`).

    Args:
        start_date (date): Data check-in del primo gruppo.
        count (int): Numero totale di gruppi da generare (es. `30`).
        interval_days (int): Intervallo in giorni tra check-in consecutivi (es. `7` settimanale, `14` bisettimanale).
        nights (int): Numero di notti per ciascun gruppo.
        label_pattern (str): Prefisso etichetta con segnaposto `{n}` (es. `'Gruppo {n}'`).

    Returns:
        list[dict[str, Any]]: Lista ordinata di dizionari `{label, check_in, check_out}`.
    """
    eff_count = max(1, min(200, int(count or 1)))
    eff_interval = max(1, int(interval_days or 7))
    eff_nights = max(1, int(nights or 1))
    out: list[dict[str, Any]] = []
    for idx in range(eff_count):
        cin = start_date + timedelta(days=idx * eff_interval)
        cout = cin + timedelta(days=eff_nights)
        lbl = (label_pattern or "Gruppo {n}").replace("{n}", str(idx + 1))
        out.append({"label": lbl, "check_in": cin, "check_out": cout})
    return out


def apply_seasonal_pricing(
    base_rooms: list[dict[str, Any]],
    check_in: date,
    seasons: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Clona le righe camera base applicando l'eventuale fascia stagionale di prezzo corrispondente (`apply_seasonal_pricing`).

    Le camere marcate `is_complimentary=True` (FOC) rimangono sempre a `0.0`.

    Args:
        base_rooms (list[dict[str, Any]]): Elenco dizionari camera modello.
        check_in (date): Data di arrivo del gruppo su cui valutare la fascia stagionale.
        seasons (list[dict[str, Any]]): Fasce stagionali `{start_date, end_date, mode ('PERCENT'|'FIXED_DELTA'), value}`.

    Returns:
        list[dict[str, Any]]: Nuove righe camera con `unit_price` aggiornato e arrotondato ai centesimi.
    """
    matched_season: Optional[dict[str, Any]] = None
    for season in seasons or []:
        s_start = season.get("start_date")
        s_end = season.get("end_date")
        if isinstance(s_start, date) and isinstance(s_end, date) and s_start <= check_in <= s_end:
            matched_season = season
            break

    result: list[dict[str, Any]] = []
    for room in base_rooms:
        cloned = dict(room)
        if bool(cloned.get("is_complimentary", False)):
            cloned["unit_price"] = 0.0
            result.append(cloned)
            continue

        base_price = max(0.0, float(cloned.get("unit_price") or 0.0))
        if matched_season is not None:
            mode = str(matched_season.get("mode") or "PERCENT").upper()
            val = float(matched_season.get("value") or 0.0)
            if mode == "PERCENT":
                adj_price = base_price * (1.0 + (val / 100.0))
            else:
                adj_price = base_price + val
            cloned["unit_price"] = round_currency(max(0.0, adj_price))
        else:
            cloned["unit_price"] = round_currency(base_price)
        result.append(cloned)
    return result


class GroupSeriesGeneratorDialog(QDialog):
    """Dialogo rapido per generare o importare una Serie di Gruppi da modello camere, date e fasce stagionali (`GroupSeriesGeneratorDialog`).

    Attributes:
        generated_groups (list[dict[str, Any]]): Lista gruppi prodotti alla conferma del dialogo.
        apply_mode (str): Modalità scelta (`'append'`, `'replace'`, `'apply_rooms_to_existing'`).
        template_rooms (list[dict[str, Any]]): Righe camera modello configurate.
        seasons (list[dict[str, Any]]): Fasce stagionali configurate.
    """

    def __init__(
        self,
        catalog_snapshot: CatalogSnapshot,
        *,
        initial_rooms: Optional[list[dict[str, Any]]] = None,
        existing_groups_count: int = 0,
        parent=None,
    ) -> None:
        """Inizializza il generatore rapido di Serie di Gruppi (`__init__`).

        Args:
            catalog_snapshot (CatalogSnapshot): Snapshot cataloghi camere, trattamenti e piani tariffari.
            initial_rooms (Optional[list[dict[str, Any]]]): Eventuali camere del gruppo attivo per precompilare il modello.
            existing_groups_count (int): Numero di gruppi già presenti nella serie corrente.
            parent: Widget genitore PyQt6 opzionale.
        """
        super().__init__(parent)
        self._catalog = catalog_snapshot
        self._existing_count = max(0, int(existing_groups_count or 0))
        self.generated_groups: list[dict[str, Any]] = []
        self.apply_mode: str = "append"
        self.template_rooms: list[dict[str, Any]] = []
        self.seasons: list[dict[str, Any]] = []

        self.setWindowTitle(self.tr("⚡ Genera / Importa Serie di Gruppi"))
        self.resize(900, 680)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # 1. Modello Camere Base
        tpl_box = QGroupBox(self.tr("1. Modello Camere Base (applicato a ciascun gruppo)"))
        tpl_layout = QVBoxLayout(tpl_box)
        self.rooms_table = QTableWidget(0, 8)
        self.rooms_table.setHorizontalHeaderLabels(
            [
                self.tr("Tipologia Camera"),
                self.tr("Qtà"),
                self.tr("Ad."),
                self.tr("Bamb."),
                self.tr("Trattamento"),
                self.tr("Prezzo €"),
                self.tr("Tariffa"),
                self.tr("FOC"),
            ]
        )
        r_hdr = self.rooms_table.horizontalHeader()
        r_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        r_hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        for c_i in (1, 2, 3, 5, 6, 7):
            r_hdr.setSectionResizeMode(c_i, QHeaderView.ResizeMode.ResizeToContents)
        self.rooms_table.setMinimumHeight(135)
        tpl_layout.addWidget(self.rooms_table)

        tpl_btns = QHBoxLayout()
        add_tpl_btn = QPushButton(self.tr("➕ Aggiungi Camera al Modello"))
        add_tpl_btn.clicked.connect(lambda: self._add_template_room_row())
        rem_tpl_btn = QPushButton(self.tr("🗑 Rimuovi Riga"))
        rem_tpl_btn.clicked.connect(self._remove_selected_template_room)
        tpl_btns.addWidget(add_tpl_btn)
        tpl_btns.addWidget(rem_tpl_btn)
        tpl_btns.addStretch()
        tpl_layout.addLayout(tpl_btns)
        root.addWidget(tpl_box)

        # 2. Date della Serie (Incolla oppure Ricorrente)
        dates_box = QGroupBox(self.tr("2. Date dei Gruppi della Serie"))
        dates_layout = QVBoxLayout(dates_box)
        self.dates_tabs = QTabWidget()

        # Tab A: Incolla elenco date
        paste_tab = QWidget()
        paste_layout = QVBoxLayout(paste_tab)
        paste_hint = QLabel(
            self.tr(
                "Incolla una riga per gruppo da email o Excel. Formati supportati: "
                "'12/04/2027 - 15/04/2027', 'Gruppo Primavera | 12/04/2027 - 15/04/2027', '12/04/2027\\t15/04/2027' o solo data arrivo."
            )
        )
        paste_hint.setWordWrap(True)
        paste_hint.setStyleSheet("color: #475569; font-size: 11px;")
        paste_layout.addWidget(paste_hint)

        paste_opts = QHBoxLayout()
        paste_opts.addWidget(QLabel(self.tr("Notti default (se solo check-in):")))
        self.paste_default_nights = QSpinBox()
        self.paste_default_nights.setRange(1, 60)
        self.paste_default_nights.setValue(3)
        paste_opts.addWidget(self.paste_default_nights)
        paste_opts.addWidget(QLabel(self.tr("Anno default:")))
        self.paste_default_year = QSpinBox()
        self.paste_default_year.setRange(2024, 2040)
        self.paste_default_year.setValue(date.today().year)
        paste_opts.addWidget(self.paste_default_year)
        paste_opts.addWidget(QLabel(self.tr("Prefisso nome:")))
        self.paste_label_pattern = QLineEdit("Gruppo {n}")
        paste_opts.addWidget(self.paste_label_pattern)
        paste_layout.addLayout(paste_opts)

        self.paste_dates_edit = QPlainTextEdit()
        self.paste_dates_edit.setPlaceholderText(
            "10/04/2027 - 13/04/2027\n17/04/2027 - 20/04/2027\nGruppo Ponte 25 Aprile | 24/04/2027 - 27/04/2027"
        )
        self.paste_dates_edit.setMinimumHeight(95)
        self.paste_dates_edit.textChanged.connect(self._update_paste_preview)
        paste_layout.addWidget(self.paste_dates_edit)

        self.paste_status_lbl = QLabel(self.tr("0 gruppi rilevati"))
        self.paste_status_lbl.setStyleSheet("font-size: 11px; color: #0284c7; font-weight: bold;")
        paste_layout.addWidget(self.paste_status_lbl)
        self.dates_tabs.addTab(paste_tab, self.tr("📋 Incolla Elenco Date"))

        # Tab B: Generatore Ricorrente
        rec_tab = QWidget()
        rec_form = QFormLayout(rec_tab)
        self.rec_start_date = QDateEdit()
        self.rec_start_date.setCalendarPopup(True)
        self.rec_start_date.setDisplayFormat("dd/MM/yyyy")
        self.rec_start_date.setDate(QDate.currentDate().addDays(30))
        self.rec_count_spin = QSpinBox()
        self.rec_count_spin.setRange(1, 100)
        self.rec_count_spin.setValue(30)
        self.rec_interval_spin = QSpinBox()
        self.rec_interval_spin.setRange(1, 90)
        self.rec_interval_spin.setValue(7)
        self.rec_interval_spin.setSuffix(self.tr(" giorni"))
        self.rec_nights_spin = QSpinBox()
        self.rec_nights_spin.setRange(1, 60)
        self.rec_nights_spin.setValue(3)
        self.rec_nights_spin.setSuffix(self.tr(" notti"))
        self.rec_label_edit = QLineEdit("Gruppo {n}")
        rec_form.addRow(self.tr("Prima data Check-in:"), self.rec_start_date)
        rec_form.addRow(self.tr("Numero di Gruppi:"), self.rec_count_spin)
        rec_form.addRow(self.tr("Intervallo tra partenze:"), self.rec_interval_spin)
        rec_form.addRow(self.tr("Durata di ciascun gruppo:"), self.rec_nights_spin)
        rec_form.addRow(self.tr("Modello nome gruppo:"), self.rec_label_edit)
        self.dates_tabs.addTab(rec_tab, self.tr("🔁 Ricorrenza Automatica (es. 30 gruppi)"))

        dates_layout.addWidget(self.dates_tabs)
        root.addWidget(dates_box)

        # 3. Fasce Stagionali di Prezzo (Opzionale)
        season_box = QGroupBox(self.tr("3. Fasce Stagionali di Prezzo (Opzionale — adegua le tariffe in base al check-in)"))
        season_layout = QVBoxLayout(season_box)
        self.seasons_table = QTableWidget(0, 5)
        self.seasons_table.setHorizontalHeaderLabels(
            [self.tr("Nome Fascia"), self.tr("Dal"), self.tr("Al"), self.tr("Variazione"), self.tr("Valore")]
        )
        s_hdr = self.seasons_table.horizontalHeader()
        s_hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for c_i in (1, 2, 3, 4):
            s_hdr.setSectionResizeMode(c_i, QHeaderView.ResizeMode.ResizeToContents)
        self.seasons_table.setMinimumHeight(85)
        season_layout.addWidget(self.seasons_table)

        s_btns = QHBoxLayout()
        add_s_btn = QPushButton(self.tr("➕ Aggiungi Fascia Stagionale"))
        add_s_btn.clicked.connect(self._add_season_row)
        rem_s_btn = QPushButton(self.tr("🗑 Rimuovi Fascia"))
        rem_s_btn.clicked.connect(self._remove_selected_season_row)
        s_btns.addWidget(add_s_btn)
        s_btns.addWidget(rem_s_btn)
        s_btns.addStretch()
        season_layout.addLayout(s_btns)
        root.addWidget(season_box)

        # 4. Modalità applicazione & azioni
        footer = QHBoxLayout()
        footer.addWidget(QLabel(self.tr("Azione:")))
        self.apply_mode_combo = QComboBox()
        self.apply_mode_combo.addItem(self.tr("Sostituisci lista gruppi corrente"), "replace")
        self.apply_mode_combo.addItem(self.tr("Aggiungi in coda ai gruppi esistenti"), "append")
        if self._existing_count > 0:
            self.apply_mode_combo.addItem(
                self.tr("Aggiorna solo camere e tariffe sui {cnt} gruppi esistenti (mantieni date)").format(
                    cnt=self._existing_count
                ),
                "apply_rooms_to_existing",
            )
        footer.addWidget(self.apply_mode_combo, 1)

        cancel_btn = QPushButton(self.tr("Annulla"))
        cancel_btn.clicked.connect(self.reject)
        generate_btn = QPushButton(self.tr("⚡ Genera / Applica Serie"))
        generate_btn.setStyleSheet(
            "background-color: #0284c7; color: #ffffff; font-weight: bold; border-radius: 4px; padding: 6px 16px;"
        )
        generate_btn.clicked.connect(self._on_generate)
        footer.addWidget(cancel_btn)
        footer.addWidget(generate_btn)
        root.addLayout(footer)

        # Precompila righe modello
        if initial_rooms:
            for r in initial_rooms:
                self._add_template_room_row(r)
        else:
            self._add_template_room_row()

    def _add_template_room_row(self, seed: Optional[dict[str, Any]] = None) -> None:
        """Aggiunge una riga camera al modello base del generatore (`_add_template_room_row`).

        Args:
            seed (Optional[dict[str, Any]]): Eventuali valori iniziali della riga camera.
        """
        r_idx = self.rooms_table.rowCount()
        self.rooms_table.insertRow(r_idx)

        room_combo = QComboBox()
        for rt_id, rt_lbl in self._catalog.room_types:
            room_combo.addItem(rt_lbl, rt_id)
        if seed and seed.get("room_type_id") is not None:
            i = room_combo.findData(seed["room_type_id"])
            if i >= 0:
                room_combo.setCurrentIndex(i)

        qty_spin = QSpinBox()
        qty_spin.setRange(1, 500)
        qty_spin.setValue(int((seed or {}).get("quantity") or 10))

        ad_spin = QSpinBox()
        ad_spin.setRange(0, 20)
        ad_spin.setValue(int((seed or {}).get("adults", 2)))

        ch_spin = QSpinBox()
        ch_spin.setRange(0, 10)
        ch_spin.setValue(int((seed or {}).get("children", 0)))

        board_combo = QComboBox()
        for bb_id, bb_lbl in self._catalog.board_bases:
            board_combo.addItem(bb_lbl, bb_id)
        if seed and seed.get("board_basis_id") is not None:
            i = board_combo.findData(seed["board_basis_id"])
            if i >= 0:
                board_combo.setCurrentIndex(i)

        price_spin = QDoubleSpinBox()
        price_spin.setRange(0.0, 100000.0)
        price_spin.setDecimals(2)
        price_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        price_spin.setValue(float((seed or {}).get("unit_price") or 0.0))

        rate_combo = QComboBox()
        rate_combo.addItem(self.tr("Per Notte"), "PER_NIGHT")
        rate_combo.addItem(self.tr("Per Soggiorno"), "PER_STAY")
        if seed and seed.get("rate_type"):
            i = rate_combo.findData(str(seed["rate_type"]))
            if i >= 0:
                rate_combo.setCurrentIndex(i)

        foc_chk = QCheckBox()
        is_foc = bool((seed or {}).get("is_complimentary", False))
        foc_chk.setChecked(is_foc)
        price_spin.setEnabled(not is_foc)
        foc_chk.toggled.connect(lambda checked, sp=price_spin: (sp.setEnabled(not checked), sp.setValue(0.0) if checked else None))

        foc_wrap = QWidget()
        foc_lay = QHBoxLayout(foc_wrap)
        foc_lay.setContentsMargins(0, 0, 0, 0)
        foc_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        foc_lay.addWidget(foc_chk)

        self.rooms_table.setCellWidget(r_idx, 0, room_combo)
        self.rooms_table.setCellWidget(r_idx, 1, qty_spin)
        self.rooms_table.setCellWidget(r_idx, 2, ad_spin)
        self.rooms_table.setCellWidget(r_idx, 3, ch_spin)
        self.rooms_table.setCellWidget(r_idx, 4, board_combo)
        self.rooms_table.setCellWidget(r_idx, 5, price_spin)
        self.rooms_table.setCellWidget(r_idx, 6, rate_combo)
        self.rooms_table.setCellWidget(r_idx, 7, foc_wrap)

    def _remove_selected_template_room(self) -> None:
        """Rimuove la riga camera selezionata dal modello base (`_remove_selected_template_room`)."""
        row = self.rooms_table.currentRow()
        if row >= 0:
            self.rooms_table.removeRow(row)

    def _add_season_row(self) -> None:
        """Aggiunge una fascia stagionale opzionale nella tabella (`_add_season_row`)."""
        r_idx = self.seasons_table.rowCount()
        self.seasons_table.insertRow(r_idx)

        name_ed = QLineEdit(self.tr("Alta Stagione"))
        start_ed = QDateEdit()
        start_ed.setCalendarPopup(True)
        start_ed.setDisplayFormat("dd/MM/yyyy")
        start_ed.setDate(QDate(date.today().year, 7, 1))

        end_ed = QDateEdit()
        end_ed.setCalendarPopup(True)
        end_ed.setDisplayFormat("dd/MM/yyyy")
        end_ed.setDate(QDate(date.today().year, 8, 31))

        mode_combo = QComboBox()
        mode_combo.addItem(self.tr("% sul prezzo base"), "PERCENT")
        mode_combo.addItem(self.tr("€ +/- per camera"), "FIXED_DELTA")

        val_spin = QDoubleSpinBox()
        val_spin.setRange(-10000.0, 10000.0)
        val_spin.setDecimals(2)
        val_spin.setValue(15.0)

        self.seasons_table.setCellWidget(r_idx, 0, name_ed)
        self.seasons_table.setCellWidget(r_idx, 1, start_ed)
        self.seasons_table.setCellWidget(r_idx, 2, end_ed)
        self.seasons_table.setCellWidget(r_idx, 3, mode_combo)
        self.seasons_table.setCellWidget(r_idx, 4, val_spin)

    def _remove_selected_season_row(self) -> None:
        """Rimuove la fascia stagionale selezionata (`_remove_selected_season_row`)."""
        row = self.seasons_table.currentRow()
        if row >= 0:
            self.seasons_table.removeRow(row)

    def _update_paste_preview(self) -> None:
        """Aggiorna il riepilogo live delle date riconosciute nell'area di incolla (`_update_paste_preview`)."""
        slots, errs = parse_series_dates_text(
            self.paste_dates_edit.toPlainText(),
            default_nights=self.paste_default_nights.value(),
            default_year=self.paste_default_year.value(),
            label_pattern=self.paste_label_pattern.text().strip() or "Gruppo {n}",
        )
        if errs:
            self.paste_status_lbl.setText(
                self.tr("{ok} gruppi rilevati · ⚠️ {err} righe non valide ({first})").format(
                    ok=len(slots), err=len(errs), first=errs[0]
                )
            )
            self.paste_status_lbl.setStyleSheet("font-size: 11px; color: #b45309; font-weight: bold;")
        else:
            self.paste_status_lbl.setText(self.tr("✅ {ok} gruppi pronti per la generazione").format(ok=len(slots)))
            self.paste_status_lbl.setStyleSheet("font-size: 11px; color: #16a34a; font-weight: bold;")

    def _collect_template_rooms(self) -> list[dict[str, Any]]:
        """Estrae le righe camera configurate nel modello base (`_collect_template_rooms`).

        Returns:
            list[dict[str, Any]]: Elenco dizionari camera pronti per la clonazione sui gruppi.
        """
        rooms: list[dict[str, Any]] = []
        for r_idx in range(self.rooms_table.rowCount()):
            room_cb = self.rooms_table.cellWidget(r_idx, 0)
            qty_sp = self.rooms_table.cellWidget(r_idx, 1)
            ad_sp = self.rooms_table.cellWidget(r_idx, 2)
            ch_sp = self.rooms_table.cellWidget(r_idx, 3)
            board_cb = self.rooms_table.cellWidget(r_idx, 4)
            price_sp = self.rooms_table.cellWidget(r_idx, 5)
            rate_cb = self.rooms_table.cellWidget(r_idx, 6)
            foc_wrap = self.rooms_table.cellWidget(r_idx, 7)
            foc_chk = foc_wrap.findChild(QCheckBox) if foc_wrap is not None else None
            rt_id = room_cb.currentData() if room_cb is not None else None
            if rt_id is None:
                continue
            is_foc = bool(foc_chk.isChecked()) if foc_chk is not None else False
            rooms.append(
                {
                    "room_type_id": rt_id,
                    "board_basis_id": board_cb.currentData() if board_cb is not None else None,
                    "rate_plan_id": None,
                    "quantity": int(qty_sp.value()) if qty_sp is not None else 1,
                    "adults": int(ad_sp.value()) if ad_sp is not None else 2,
                    "children": int(ch_sp.value()) if ch_sp is not None else 0,
                    "infants": 0,
                    "unit_price": 0.0 if is_foc else (float(price_sp.value()) if price_sp is not None else 0.0),
                    "rate_type": str(rate_cb.currentData() or "PER_NIGHT") if rate_cb is not None else "PER_NIGHT",
                    "is_complimentary": is_foc,
                    "stay_note": "",
                    "cleaning_note": "",
                    "meal_note": "",
                }
            )
        return rooms

    def _collect_seasons(self) -> list[dict[str, Any]]:
        """Estrae le fasce stagionali configurate nella tabella (`_collect_seasons`).

        Returns:
            list[dict[str, Any]]: Lista di dizionari fascia stagionale.
        """
        seasons: list[dict[str, Any]] = []
        for r_idx in range(self.seasons_table.rowCount()):
            name_ed = self.seasons_table.cellWidget(r_idx, 0)
            s_ed = self.seasons_table.cellWidget(r_idx, 1)
            e_ed = self.seasons_table.cellWidget(r_idx, 2)
            m_cb = self.seasons_table.cellWidget(r_idx, 3)
            v_sp = self.seasons_table.cellWidget(r_idx, 4)
            if s_ed is None or e_ed is None:
                continue
            seasons.append(
                {
                    "name": name_ed.text().strip() if name_ed is not None else "",
                    "start_date": s_ed.date().toPyDate(),
                    "end_date": e_ed.date().toPyDate(),
                    "mode": str(m_cb.currentData() or "PERCENT") if m_cb is not None else "PERCENT",
                    "value": float(v_sp.value()) if v_sp is not None else 0.0,
                }
            )
        return seasons

    def _on_generate(self) -> None:
        """Valida i parametri, genera la lista di gruppi con stagionalità e chiude con esito positivo (`_on_generate`)."""
        base_rooms = self._collect_template_rooms()
        if not base_rooms:
            QMessageBox.warning(
                self,
                self.tr("Modello Camere Vuoto"),
                self.tr("Aggiungi almeno una tipologia di camera al modello base."),
            )
            return

        seasons = self._collect_seasons()
        mode = str(self.apply_mode_combo.currentData() or "replace")
        self.apply_mode = mode
        self.template_rooms = base_rooms
        self.seasons = seasons

        if mode == "apply_rooms_to_existing":
            self.generated_groups = []
            self.accept()
            return

        if self.dates_tabs.currentIndex() == 0:
            slots, errs = parse_series_dates_text(
                self.paste_dates_edit.toPlainText(),
                default_nights=self.paste_default_nights.value(),
                default_year=self.paste_default_year.value(),
                label_pattern=self.paste_label_pattern.text().strip() or "Gruppo {n}",
            )
            if not slots:
                msg = errs[0] if errs else self.tr("Inserisci almeno una riga con le date del gruppo.")
                QMessageBox.warning(self, self.tr("Date Non Valide"), msg)
                return
        else:
            slots = generate_recurring_series_dates(
                self.rec_start_date.date().toPyDate(),
                count=self.rec_count_spin.value(),
                interval_days=self.rec_interval_spin.value(),
                nights=self.rec_nights_spin.value(),
                label_pattern=self.rec_label_edit.text().strip() or "Gruppo {n}",
            )

        out: list[dict[str, Any]] = []
        for idx, slot in enumerate(slots):
            cin: date = slot["check_in"]
            cout: date = slot["check_out"]
            priced_rooms = apply_seasonal_pricing(base_rooms, cin, seasons)
            for pr in priced_rooms:
                pr["check_in"] = cin
                pr["check_out"] = cout
            out.append(
                {
                    "group_id": None,
                    "display_order": idx,
                    "label": slot["label"],
                    "check_in": cin,
                    "check_out": cout,
                    "rooms": priced_rooms,
                    "supplements": [],
                    "discount_type": "NONE",
                    "discount_amount": 0.0,
                    "discount_reason": "",
                    "notes": "",
                    "pms_reservation_code": None,
                    "pms_inserted_at": None,
                    "pms_insertion_notes": None,
                }
            )

        self.generated_groups = out
        self.accept()
