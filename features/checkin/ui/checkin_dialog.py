"""Finestra principale Desktop PyQt6 per revisione Check-in Mobile, invio a TeamSystem e pulizia manuale foto (`features/checkin/ui/checkin_dialog.py`)."""
from __future__ import annotations

from datetime import date
import re
from typing import Any, Callable, Optional

from PyQt6.QtCore import QDate, QRegularExpression, Qt, QTimer, QUrl
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QDesktopServices,
    QFont,
    QGuiApplication,
    QKeySequence,
    QRegularExpressionValidator,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDateEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.exceptions import CheckinParkingConfirmationRequiredError
from core.service_ports import CheckinServicePort, get_checkin_service_client
from core.ui_ports import create_task_manager
from features.checkin.ui.pairing_dialog import SmartphonePairingDialog
from features.checkin.ui.photo_viewer import CheckinPhotoViewerWidget
from services.contracts.checkin import (
    ALLOGGIATI_GUEST_TYPE_CODES,
    ALLOGGIATI_MAX_DOC_NUMBER_LEN,
    ALLOGGIATI_MAX_FIRST_NAME_LEN,
    ALLOGGIATI_MAX_LAST_NAME_LEN,
    AUTH_FORM_HOTEL_ROOMS,
    DOCUMENT_PS_LABELS_IT,
    GUARANTOR_GUEST_TYPES,
    GUEST_TYPE_FAMILY,
    GUEST_TYPE_GROUP_HEAD,
    GUEST_TYPE_GROUP_MEMBER,
    GUEST_TYPE_HEAD_OF_FAMILY,
    GUEST_TYPE_LABELS_IT,
    GUEST_TYPE_SINGLE,
    SESSION_STATUS_DRAFT,
    SESSION_STATUS_ERROR,
    SESSION_STATUS_QUEUED_FOR_PC,
    SESSION_STATUS_SYNCED_TO_PMS,
)

_SESSION_STATUS_LABELS: dict[str, str] = {
    SESSION_STATUS_DRAFT: "In bozza",
    SESSION_STATUS_QUEUED_FOR_PC: "In coda al PC",
    "SYNCING": "Invio PMS...",
    SESSION_STATUS_SYNCED_TO_PMS: "Inviato a TeamSystem",
    SESSION_STATUS_ERROR: "Errore",
}

_FALLBACK_DOC_TYPES: list[dict[str, Any]] = [
    {"id": "", "code_italian_ps": code, "name_it": label}
    for code, label in DOCUMENT_PS_LABELS_IT.items()
]

_DEFAULT_RECOMMENDED_VLM_MODELS: list[dict[str, Any]] = [
    {
        "id": "qwen3-vl:2b-instruct",
        "label": "Qwen 3 VL 2B Instruct — Ultra-veloce, diretto (~1.9 GB · GPU 4 GB / Dev)",
        "vram_hint": "~1.9 GB VRAM",
    },
    {
        "id": "qwen3-vl:2b",
        "label": "Qwen 3 VL 2B — Leggero (~1.9 GB · GPU 4 GB / Dev)",
        "vram_hint": "~1.9 GB VRAM",
    },
    {
        "id": "qwen2.5vl:3b",
        "label": "Qwen 2.5 VL 3B — Veloce (~3.2 GB · GPU 6 GB)",
        "vram_hint": "~3.2 GB VRAM",
    },
    {
        "id": "qwen3-vl:4b-instruct",
        "label": "Qwen 3 VL 4B Instruct — Bilanciato, diretto (~3.3 GB · GPU 6-8 GB)",
        "vram_hint": "~3.3 GB VRAM",
    },
    {
        "id": "qwen2.5vl:7b",
        "label": "Qwen 2.5 VL 7B — Massima precisione (~6.0 GB · RTX 8+ GB)",
        "vram_hint": "~6 GB VRAM",
    },
]

_OCR_BADGE_STYLES: dict[str, str] = {
    "PROCESSING": "padding: 4px 8px; border-radius: 6px; background: #DBEAFE; color: #1D4ED8; font-weight: 700; font-size: 12px;",
    "READY": "padding: 4px 8px; border-radius: 6px; background: #DCFCE7; color: #166534; font-weight: 700; font-size: 12px;",
    "NEEDS_REVIEW": "padding: 4px 8px; border-radius: 6px; background: #FFFBEB; color: #92400E; border: 1px solid #FDE68A; font-weight: 600; font-size: 12px;",
    "FAILED": "padding: 4px 8px; border-radius: 6px; background: #FEE2E2; color: #991B1B; font-weight: 700; font-size: 12px;",
    "PENDING": "padding: 4px 8px; border-radius: 6px; background: #F1F5F9; color: #334155; font-weight: 700; font-size: 12px;",
}

_FIELD_STYLE_WARN = (
    "QLineEdit, QComboBox { background-color: #FFFBEB; border: 1px solid #FDE68A; border-left: 3px solid #F59E0B; border-radius: 4px; color: #1E293B; padding: 2px 5px; }"
)
_FIELD_STYLE_LOW = (
    "QLineEdit, QComboBox { background-color: #FEF2F2; border: 1px solid #FECACA; border-left: 3px solid #EF4444; border-radius: 4px; color: #1E293B; padding: 2px 5px; }"
)
_LABEL_STYLE_WARN = "color: #92400E; font-weight: 600;"
_LABEL_STYLE_LOW = "color: #991B1B; font-weight: 600;"


def _format_bytes_mb(num_bytes: int) -> str:
    """Formatta un volume in byte come stringa leggibile in KB o MB (`_format_bytes_mb`).

    Args:
        num_bytes (int): Numero di byte.

    Returns:
        str: Stringa formattata (es. `'1.4 MB'` oppure `'320 KB'`).
    """
    val = max(0, int(num_bytes or 0))
    if val >= 1024 * 1024:
        return f"{val / (1024 * 1024):.1f} MB"
    if val >= 1024:
        return f"{val // 1024} KB"
    return f"{val} B"


class _MunicipalityPickerWidget(QWidget):
    """Campo di ricerca e selezione di un Comune Italiano TeamSystem con suggerimenti live (`_MunicipalityPickerWidget`).

    Attributes:
        _client (CheckinServicePort): Client HTTP per `/api/v1/checkin/lookups/municipalities`.
        _selected (dict[str, Any]): Ultimo comune selezionato (`id`, `name`, `province`, `postal_code`).
        _last_results (dict[str, dict[str, Any]]): Mappa testo visualizzato -> metadati comune.
        line_edit (QLineEdit): Casella di input del comune.
        search_btn (QPushButton): Pulsante di ricerca immediata su catalogo TeamSystem.
    """

    _run_async: bool = True

    def __init__(self, *, client: CheckinServicePort, parent: Optional[QWidget] = None) -> None:
        """Inizializza il selettore comune italiano (`__init__`).

        Args:
            client (CheckinServicePort): Client HTTP per interrogare i comuni TeamSystem.
            parent (Optional[QWidget]): Widget genitore PyQt6.
        """
        super().__init__(parent)
        self._client = client
        self._selected: dict[str, Any] = {}
        self._last_results: dict[str, dict[str, Any]] = {}
        try:
            self._tasks = create_task_manager(self)
        except Exception:
            self._tasks = None

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)

        self.line_edit = QLineEdit()
        self.line_edit.setPlaceholderText("Digita comune italiano e premi Cerca...")
        self.line_edit.returnPressed.connect(self._run_lookup)
        lay.addWidget(self.line_edit, 1)

        self.search_btn = QPushButton("Cerca")
        self.search_btn.setFixedWidth(58)
        self.search_btn.clicked.connect(self._run_lookup)
        lay.addWidget(self.search_btn)

    def set_value(
        self,
        *,
        municipality_id: Optional[str],
        city: Optional[str],
        province: Optional[str],
        postal_code: Optional[str] = None,
    ) -> None:
        """Popola il selettore con un comune già risolto (`set_value`).

        Args:
            municipality_id (Optional[str]): ID TeamSystem del comune.
            city (Optional[str]): Nome del comune.
            province (Optional[str]): Sigla provincia (2 caratteri).
            postal_code (Optional[str]): CAP opzionale.
        """
        self._selected = {
            "id": municipality_id,
            "name": city or "",
            "province": province or "",
            "postal_code": postal_code or "",
        }
        if city:
            txt = f"{city} ({province})" if province else str(city)
            self.line_edit.setText(txt)
        else:
            self.line_edit.clear()

    def get_value(self) -> dict[str, Optional[str]]:
        """Restituisce i metadati del comune attualmente selezionato o digitato (`get_value`).

        Returns:
            dict[str, Optional[str]]: Dizionario con `municipality_id`, `city`, `province`, `postal_code`.
        """
        txt = self.line_edit.text().strip()
        if not txt:
            return {"municipality_id": None, "city": None, "province": None, "postal_code": None}
        if txt in self._last_results:
            m = self._last_results[txt]
            return {
                "municipality_id": m.get("id"),
                "city": m.get("name"),
                "province": m.get("province"),
                "postal_code": m.get("postal_code"),
            }
        expected_txt = (
            f"{self._selected.get('name')} ({self._selected.get('province')})"
            if self._selected.get("province")
            else str(self._selected.get("name") or "")
        )
        if txt == expected_txt:
            return {
                "municipality_id": self._selected.get("id"),
                "city": self._selected.get("name") or None,
                "province": self._selected.get("province") or None,
                "postal_code": self._selected.get("postal_code") or None,
            }
        return {
            "municipality_id": self._selected.get("id"),
            "city": txt,
            "province": self._selected.get("province") or None,
            "postal_code": self._selected.get("postal_code") or None,
        }

    def _run_lookup(self) -> None:
        """Interroga il catalogo Comuni del Server in background e applica un `QCompleter` o selezione automatica (`_run_lookup`)."""
        q = self.line_edit.text().split("(")[0].strip()
        if len(q) < 2:
            return

        def _apply_items(items: list[dict[str, Any]]) -> None:
            self.search_btn.setEnabled(True)
            if self.line_edit.text().split("(")[0].strip() != q:
                return
            if not items:
                return
            self._last_results = {}
            labels: list[str] = []
            for m in items:
                base_lbl = f"{m['name']} ({m['province']})" if m.get("province") else str(m["name"])
                lbl = f"{base_lbl} [ex {m['historical_alias']}]" if m.get("historical_alias") else base_lbl
                self._last_results[lbl] = m
                labels.append(lbl)

            if len(items) == 1:
                m = items[0]
                self.set_value(
                    municipality_id=m.get("id"),
                    city=m.get("name"),
                    province=m.get("province"),
                    postal_code=m.get("postal_code"),
                )
                return

            comp = QCompleter(labels, self.line_edit)
            comp.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            comp.setFilterMode(Qt.MatchFlag.MatchContains)

            def _on_picked(lbl: str) -> None:
                """Memorizza il comune scelto dal menu di autocompletamento (`_on_picked`).

                Args:
                    lbl (str): Etichetta selezionata.
                """
                m = self._last_results.get(lbl)
                if m:
                    self._selected = dict(m)
                    clean_lbl = f"{m['name']} ({m['province']})" if m.get("province") else str(m["name"])
                    self.line_edit.setText(clean_lbl)

            comp.activated.connect(_on_picked)
            self.line_edit.setCompleter(comp)
            comp.complete()

        if not self._run_async or self._tasks is None:
            try:
                items = self._client.lookup_municipalities(q, limit=25)
            except Exception:
                return
            _apply_items(items)
            return

        self.search_btn.setEnabled(False)
        self._tasks.start(
            "municipality_lookup",
            lambda query=q: self._client.lookup_municipalities(query, limit=25),
            on_result=_apply_items,
            error_fallback=lambda _exc: [],
            replace_existing=True,
        )


class GuestSlotEditorWidget(QWidget):
    """Form di revisione anagrafica per un singolo slot ospite (`Ospite 1..N`) (`GuestSlotEditorWidget`).

    Attributes:
        slot_index (int): Indice 1-based dello slot nella camera.
        _client (CheckinServicePort): Client HTTP per ricerche comuni.
        _guest_data (dict[str, Any]): Payload anagrafico base dello slot.
        _countries (list[dict[str, Any]]): Catalogo Paesi TeamSystem.
        _doc_types (list[dict[str, Any]]): Catalogo Tipi Documento TeamSystem.
        _on_minor_toggle (Optional[Callable[[int, bool], None]]): Callback attivata sul toggle minore senza documento.
        _on_retry_ocr (Optional[Callable[[int, str], None]]): Callback per riavviare l'OCR (`'classic'` o `'ai'`) sulle foto salvate.
        _on_confirm_and_save (Optional[Callable[[], Any]]): Callback opzionale per il pulsante 1-clic `Verifica OK · Salva Ospite`.
        _ocr_status (str): Stato OCR corrente dello slot (`PENDING`, `PROCESSING`, `READY`, `NEEDS_REVIEW`, `FAILED`).
        _form_content (QWidget): Contenitore del form bloccato automaticamente durante `PROCESSING`.
        ocr_progress_frame (QFrame): Pannello barra di avanzamento OCR visibile solo in stato `PROCESSING`.
        ocr_progress_lbl (QLabel): Etichetta testuale della fase OCR corrente.
        ocr_progress_bar (QProgressBar): Barra percentuale di avanzamento OCR live.
        review_summary_frame (QFrame): Barra discreta di controllo rapido visibile quando esistono campi da verificare o completare.
        review_summary_lbl (QLabel): Testo riepilogativo dei campi da verificare rispetto alla foto.
        btn_confirm_yellow (QPushButton): Pulsante 1-clic `Verifica OK · Salva Ospite` per confermare e salvare subito lo slot.
        btn_retry_ocr (Optional[QPushButton]): Pulsante 1-click per rieseguire l'OCR classico sulla foto già caricata.
        btn_extract_ai (Optional[QPushButton]): Pulsante 1-click per migliorare/estrarre i campi con l'AI Ollama locale.
    """

    def __init__(
        self,
        *,
        guest: dict[str, Any],
        countries: list[dict[str, Any]],
        doc_types: list[dict[str, Any]],
        client: CheckinServicePort,
        on_minor_toggle: Optional[Callable[[int, bool], None]] = None,
        on_copy_from_guarantor: Optional[Callable[[int], None]] = None,
        on_retry_ocr: Optional[Callable[[int, str], None]] = None,
        on_confirm_and_save: Optional[Callable[[], Any]] = None,
        is_group_reservation: bool = False,
        ai_available: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Costruisce l'editor completo per uno slot ospite con evidenziazione delicata dei campi da verificare, limiti Alloggiati, switch senza documento e scelta Classico/AI (`__init__`).

        Args:
            guest (dict[str, Any]): DTO dello slot ospite restituito dal Server.
            countries (list[dict[str, Any]]): Catalogo Stati TeamSystem.
            doc_types (list[dict[str, Any]]): Catalogo Tipi Documento TeamSystem.
            client (CheckinServicePort): Client HTTP per lookup comuni.
            on_minor_toggle (Optional[Callable[[int, bool], None]]): Callback per lo switch Familiare / Membro gruppo senza documento.
            on_copy_from_guarantor (Optional[Callable[[int], None]]): Callback 1-click per copiare Cognome/Cittadinanza/Residenza da Ospite 1.
            on_retry_ocr (Optional[Callable[[int, str], None]]): Callback `(slot_index, ocr_mode)` per rilanciare OCR classico o AI.
            on_confirm_and_save (Optional[Callable[[], Any]]): Callback opzionale invocata dal pulsante 1-clic `Verifica OK · Salva Ospite`.
            is_group_reservation (bool): `True` se la prenotazione è di gruppo (`isGroup=True`).
            ai_available (bool): Indica se Ollama AI è raggiungibile e pronto per l'estrazione opzionale.
            parent (Optional[QWidget]): Widget padre PyQt6.
        """
        super().__init__(parent)
        self.slot_index = int(guest.get("slot_index") or 1)
        self._client = client
        self._guest_data = dict(guest.get("data") or {})
        self._countries = list(countries or [])
        self._doc_types = list(doc_types or _FALLBACK_DOC_TYPES)
        self._on_minor_toggle = on_minor_toggle
        self._on_copy_from_guarantor = on_copy_from_guarantor
        self._on_retry_ocr = on_retry_ocr
        self._on_confirm_and_save = on_confirm_and_save
        self._is_group_reservation = bool(is_group_reservation)
        self._ai_available = bool(ai_available)
        self._ocr_status = str(guest.get("ocr_status") or "PENDING").upper()
        self.btn_retry_ocr: Optional[QPushButton] = None
        self.btn_extract_ai: Optional[QPushButton] = None
        self.btn_copy_from_guarantor: Optional[QPushButton] = None
        self._field_highlights: dict[str, tuple[str, list[QLabel], list[QWidget]]] = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(2, 2, 2, 2)
        outer.setSpacing(4)

        # Header stato OCR + retry classico + estrazione opzionale AI + toggle minore
        status_row = QHBoxLayout()
        ocr_st = self._ocr_status
        eng = str(guest.get("ocr_engine") or "").lower()
        eng_prefix = (
            "TeamSystem PMS"
            if eng == "pms"
            else ("OCR Classico" if eng == "classic" else ("OCR AI" if eng == "ai" else "OCR"))
        )
        badges = [f"{eng_prefix}: {ocr_st}"]
        if guest.get("mrz_valid"):
            badges.append("MRZ ✓")
        if guest.get("fiscal_code_valid"):
            badges.append("CF ✓")
        self.ocr_badge = QLabel("  |  ".join(badges))
        self.ocr_badge.setStyleSheet(_OCR_BADGE_STYLES.get(ocr_st, _OCR_BADGE_STYLES["PENDING"]))
        status_row.addWidget(self.ocr_badge)

        if guest.get("has_front_image") and ocr_st != "PROCESSING" and self._on_retry_ocr is not None:
            btn_lbl = "↻ Riprova OCR" if ocr_st == "FAILED" else "↻ OCR Classico"
            self.btn_retry_ocr = QPushButton(btn_lbl)
            if ocr_st == "FAILED":
                self.btn_retry_ocr.setStyleSheet(
                    "background: #1D4ED8; color: #FFFFFF; font-weight: 700; padding: 4px 10px; border-radius: 6px;"
                )
            else:
                self.btn_retry_ocr.setStyleSheet("padding: 3px 8px; font-size: 12px;")
            self.btn_retry_ocr.clicked.connect(self._handle_retry_ocr_clicked)
            status_row.addWidget(self.btn_retry_ocr)

            ai_lbl = "✨ Estrai con AI" if ocr_st == "FAILED" else "✨ Migliora con AI"
            self.btn_extract_ai = QPushButton(ai_lbl)
            self.btn_extract_ai.setStyleSheet(
                "background: #6D28D9; color: #FFFFFF; font-weight: 700; padding: 4px 10px; border-radius: 6px; font-size: 12px;"
            )
            self.btn_extract_ai.setEnabled(self._ai_available)
            self.btn_extract_ai.setToolTip(
                "Esegue l'estrazione sulle foto salvate usando il modello AI Ollama selezionato nella barra in alto."
                if self._ai_available
                else "AI Ollama non attiva o modello mancante: compila i campi manualmente oppure attiva un modello AI nella barra in alto."
            )
            self.btn_extract_ai.clicked.connect(self._handle_extract_ai_clicked)
            status_row.addWidget(self.btn_extract_ai)

        status_row.addStretch()

        no_doc_label = (
            "Membro gruppo senza documento"
            if self._is_group_reservation
            else "Familiare senza documento (Capo Famiglia = Ospite 1)"
        )
        self.minor_cb = QCheckBox(no_doc_label)
        cur_gt = str(guest.get("guest_type") or "")
        self.minor_cb.setChecked(cur_gt in (GUEST_TYPE_FAMILY, GUEST_TYPE_GROUP_MEMBER))
        self.minor_cb.toggled.connect(self._handle_minor_toggled)
        status_row.addWidget(self.minor_cb)

        if self.slot_index > 1:
            self.btn_copy_from_guarantor = QPushButton("📋 Copia da Ospite 1")
            self.btn_copy_from_guarantor.setStyleSheet("padding: 3px 8px; font-size: 12px;")
            self.btn_copy_from_guarantor.setToolTip(
                "Copia Cognome, Cittadinanza e Residenza da Ospite 1 (Capo Famiglia / Capo Gruppo)."
            )
            self.btn_copy_from_guarantor.setVisible(cur_gt in (GUEST_TYPE_FAMILY, GUEST_TYPE_GROUP_MEMBER))
            self.btn_copy_from_guarantor.clicked.connect(self._handle_copy_from_guarantor_clicked)
            status_row.addWidget(self.btn_copy_from_guarantor)
        outer.addLayout(status_row)

        # Pannello di avanzamento OCR live (visibile solo in stato PROCESSING)
        self.ocr_progress_frame = QFrame()
        self.ocr_progress_frame.setStyleSheet(
            "QFrame { background: #EFF6FF; border: 1px solid #93C5FD; border-radius: 8px; }"
        )
        prog_lay = QVBoxLayout(self.ocr_progress_frame)
        prog_lay.setContentsMargins(10, 8, 10, 8)
        prog_lay.setSpacing(5)
        self.ocr_progress_lbl = QLabel("Estrazione OCR AI in corso...")
        self.ocr_progress_lbl.setWordWrap(True)
        self.ocr_progress_lbl.setStyleSheet("border: none; color: #1E3A8A; font-weight: 700; font-size: 12px;")
        self.ocr_progress_bar = QProgressBar()
        self.ocr_progress_bar.setRange(0, 100)
        self.ocr_progress_bar.setValue(15)
        self.ocr_progress_bar.setTextVisible(True)
        self.ocr_progress_bar.setFixedHeight(18)
        prog_lay.addWidget(self.ocr_progress_lbl)
        prog_lay.addWidget(self.ocr_progress_bar)
        self.ocr_progress_frame.setVisible(ocr_st == "PROCESSING")
        outer.addWidget(self.ocr_progress_frame)

        # Barra discreta di invito alla verifica rapida con salvataggio 1-clic
        self.review_summary_frame = QFrame()
        self.review_summary_frame.setStyleSheet(
            "QFrame { background: #FFFBEB; border: 1px solid #FDE68A; border-left: 3px solid #F59E0B; border-radius: 6px; }"
        )
        rev_lay = QHBoxLayout(self.review_summary_frame)
        rev_lay.setContentsMargins(8, 5, 8, 5)
        rev_lay.setSpacing(8)
        self.review_summary_lbl = QLabel("")
        self.review_summary_lbl.setWordWrap(True)
        self.review_summary_lbl.setStyleSheet("border: none; color: #78350F; font-weight: 600; font-size: 11.5px;")
        rev_lay.addWidget(self.review_summary_lbl, 1)
        self.btn_confirm_yellow = QPushButton("✓ Verifica OK · Salva Ospite")
        self.btn_confirm_yellow.setToolTip(
            "Conferma i campi verificati rispetto alla foto e salva subito le modifiche dello slot ospite."
        )
        self.btn_confirm_yellow.setStyleSheet(
            "QPushButton { background: #FFFFFF; color: #166534; border: 1px solid #86EFAC; border-radius: 5px; font-weight: 600; padding: 3px 10px; font-size: 11.5px; }"
            "QPushButton:hover { background: #F0FDF4; }"
        )
        self.btn_confirm_yellow.clicked.connect(self._handle_confirm_and_save_clicked)
        rev_lay.addWidget(self.btn_confirm_yellow)
        self.review_summary_frame.setVisible(False)
        outer.addWidget(self.review_summary_frame)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setMinimumHeight(140)
        scroll.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        content = QWidget()
        self._form_content = content
        form = QFormLayout(content)
        form.setContentsMargins(2, 2, 6, 4)
        form.setSpacing(5)

        warnings = list(guest.get("warnings") or [])
        if guest.get("ocr_error"):
            warnings.insert(0, f"Errore OCR: {guest['ocr_error']}")
        if warnings:
            warn_lbl = QLabel("\n".join(f"• {w}" for w in warnings))
            warn_lbl.setWordWrap(True)
            warn_bg = "#FEF2F2" if ocr_st == "FAILED" else "#FFFBEB"
            warn_fg = "#991B1B" if ocr_st == "FAILED" else "#78350F"
            warn_border = "#FECACA" if ocr_st == "FAILED" else "#FDE68A"
            warn_lbl.setStyleSheet(
                f"padding: 6px 8px; border-radius: 6px; background: {warn_bg}; color: {warn_fg}; border: 1px solid {warn_border}; font-size: 11.5px;"
            )
            form.addRow(warn_lbl)

        conf = guest.get("field_confidence") if isinstance(guest.get("field_confidence"), dict) else {}

        self.guest_type_cb = QComboBox()
        for code in (
            GUEST_TYPE_SINGLE,
            GUEST_TYPE_HEAD_OF_FAMILY,
            GUEST_TYPE_FAMILY,
            GUEST_TYPE_GROUP_HEAD,
            GUEST_TYPE_GROUP_MEMBER,
        ):
            ps_num = ALLOGGIATI_GUEST_TYPE_CODES.get(code, "")
            lbl = f"{ps_num} · {GUEST_TYPE_LABELS_IT.get(code, code)}" if ps_num else GUEST_TYPE_LABELS_IT.get(code, code)
            self.guest_type_cb.addItem(lbl, code)
        self._select_combo_data(self.guest_type_cb, str(guest.get("guest_type") or GUEST_TYPE_SINGLE))
        self.guest_type_cb.currentIndexChanged.connect(self._refresh_conditional_state)
        form.addRow("Tipo Ospite (Alloggiati):", self.guest_type_cb)

        no_digits_validator = QRegularExpressionValidator(QRegularExpression(r"^[^\d]*$"), self)
        self.last_name_ed = QLineEdit(str(self._guest_data.get("last_name") or ""))
        self.last_name_ed.setMaxLength(ALLOGGIATI_MAX_LAST_NAME_LEN)
        self.last_name_ed.setValidator(no_digits_validator)
        self.first_name_ed = QLineEdit(str(self._guest_data.get("first_name") or ""))
        self.first_name_ed.setMaxLength(ALLOGGIATI_MAX_FIRST_NAME_LEN)
        self.first_name_ed.setValidator(no_digits_validator)
        self.gender_cb = QComboBox()
        self.gender_cb.addItem("-- Seleziona --", "")
        self.gender_cb.addItem("Maschio (MALE)", "MALE")
        self.gender_cb.addItem("Femmina (FEMALE)", "FEMALE")
        self._select_combo_data(self.gender_cb, str(self._guest_data.get("gender") or ""))
        self.birth_date_ed = QLineEdit(str(self._guest_data.get("birth_date") or ""))
        self.birth_date_ed.setPlaceholderText("YYYY-MM-DD")
        self.fiscal_code_ed = QLineEdit(str(self._guest_data.get("fiscal_code") or ""))
        self.fiscal_code_ed.setMaxLength(16)

        self.citizenship_cb = self._build_country_combo(
            selected_id=self._guest_data.get("citizenship_country_id"),
            selected_iso=self._guest_data.get("citizenship_iso"),
            selected_name=self._guest_data.get("citizenship_name"),
        )

        self._add_conf_row(form, "Cognome * (max 50):", "last_name", conf.get("last_name"), self.last_name_ed)
        self._add_conf_row(form, "Nome * (max 30):", "first_name", conf.get("first_name"), self.first_name_ed)
        self._add_conf_row(form, "Genere *:", "gender", conf.get("gender"), self.gender_cb)
        self._add_conf_row(form, "Data nascita *:", "birth_date", conf.get("birth_date"), self.birth_date_ed)
        self._add_conf_row(form, "Cittadinanza *:", "citizenship", conf.get("citizenship"), self.citizenship_cb)
        self._add_conf_row(form, "Codice Fiscale:", "fiscal_code", conf.get("fiscal_code"), self.fiscal_code_ed)

        # Luogo di nascita
        ba = self._guest_data.get("birth_address") if isinstance(self._guest_data.get("birth_address"), dict) else {}
        self.birth_country_cb = self._build_country_combo(
            selected_id=ba.get("country_id"),
            selected_iso=ba.get("country_iso"),
            selected_name=ba.get("country_name"),
        )
        self.birth_country_cb.currentIndexChanged.connect(self._refresh_conditional_state)
        self.birth_muni = _MunicipalityPickerWidget(client=self._client)
        self.birth_muni.set_value(
            municipality_id=ba.get("municipality_id"),
            city=ba.get("city"),
            province=ba.get("province"),
            postal_code=ba.get("postal_code"),
        )
        self.birth_city_foreign_ed = QLineEdit(str(ba.get("city") or ""))
        birth_conf = conf.get("birth_address") or conf.get("birth_place")
        birth_is_it = str(ba.get("country_iso") or "").upper() in ("", "IT")
        birth_muni_lbl = QLabel("Comune nascita (IT):")
        birth_city_lbl = QLabel("Città nascita (Estero):")
        self._add_conf_row(
            form,
            "Stato nascita *:",
            "birth_address",
            birth_conf,
            self.birth_country_cb,
            extra_labels=[birth_muni_lbl] if birth_is_it else [],
            extra_widgets=[self.birth_muni.line_edit] if birth_is_it else [],
        )
        form.addRow(birth_muni_lbl, self.birth_muni)
        form.addRow(birth_city_lbl, self.birth_city_foreign_ed)

        # Residenza (solo TeamSystem PMS, non trasmessa ad Alloggiati Web)
        ra = self._guest_data.get("residence_address") if isinstance(self._guest_data.get("residence_address"), dict) else {}
        self.res_country_cb = self._build_country_combo(
            selected_id=ra.get("country_id"),
            selected_iso=ra.get("country_iso"),
            selected_name=ra.get("country_name"),
        )
        self.res_country_cb.currentIndexChanged.connect(self._refresh_conditional_state)
        self.res_muni = _MunicipalityPickerWidget(client=self._client)
        self.res_muni.set_value(
            municipality_id=ra.get("municipality_id"),
            city=ra.get("city"),
            province=ra.get("province"),
            postal_code=ra.get("postal_code"),
        )
        self.res_address_ed = QLineEdit(str(ra.get("address") or ""))
        res_conf = conf.get("residence_address") or conf.get("residence")
        res_is_it = str(ra.get("country_iso") or "").upper() in ("", "IT")
        res_muni_lbl = QLabel("Comune residenza (IT):")
        res_addr_lbl = QLabel("Indirizzo residenza:")
        self._add_conf_row(
            form,
            "Stato residenza (solo PMS) *:",
            "residence_address",
            res_conf,
            self.res_country_cb,
            extra_labels=[res_muni_lbl] if res_is_it else [],
            extra_widgets=[self.res_muni.line_edit] if res_is_it else [],
        )
        form.addRow(res_muni_lbl, self.res_muni)
        form.addRow(res_addr_lbl, self.res_address_ed)

        # Documento d'Identità
        doc = self._guest_data.get("document") if isinstance(self._guest_data.get("document"), dict) else {}
        self.doc_group = QGroupBox("Documento d'Identità (Alloggiati Web)")
        doc_form = QFormLayout(self.doc_group)
        self.doc_type_cb = QComboBox()
        self.doc_type_cb.setMaxVisibleItems(20)
        self.doc_type_cb.addItem("-- Seleziona tipo documento --", {})
        for dt in self._doc_types:
            self.doc_type_cb.addItem(
                f"{dt.get('name_it') or dt.get('code_italian_ps')} ({dt.get('code_italian_ps')})",
                dict(dt),
            )
        self._select_doc_type(doc.get("document_id"), doc.get("document_ps_code"))
        self.doc_number_ed = QLineEdit(str(doc.get("number") or ""))
        self.doc_number_ed.setMaxLength(ALLOGGIATI_MAX_DOC_NUMBER_LEN)
        self.doc_exp_ed = QLineEdit(str(doc.get("expiration_date") or ""))
        self.doc_exp_ed.setPlaceholderText("YYYY-MM-DD")
        self.doc_country_cb = self._build_country_combo(
            selected_id=doc.get("issue_country_id"),
            selected_iso=doc.get("issue_country_iso"),
            selected_name=doc.get("issue_country_name"),
        )
        self.doc_country_cb.currentIndexChanged.connect(self._refresh_conditional_state)
        self.doc_city_muni = _MunicipalityPickerWidget(client=self._client)
        self.doc_city_muni.set_value(
            municipality_id=None,
            city=doc.get("issue_city"),
            province=None,
        )

        exp_conf = conf.get("document_expiry_date") or conf.get("document_expiration")
        doc_is_it = str(doc.get("issue_country_iso") or "").upper() in ("", "IT")
        doc_city_lbl = QLabel("Comune emissione (IT):")
        self._add_conf_row(doc_form, "Tipo Documento *:", "document_type", conf.get("document_type"), self.doc_type_cb)
        self._add_conf_row(doc_form, "Numero * (max 20):", "document_number", conf.get("document_number"), self.doc_number_ed)
        self._add_conf_row(doc_form, "Scadenza (TeamSystem) *:", "document_expiry_date", exp_conf, self.doc_exp_ed)
        self._add_conf_row(
            doc_form,
            "Stato emissione *:",
            "document_issue_place",
            conf.get("document_issue_place"),
            self.doc_country_cb,
            extra_labels=[doc_city_lbl] if doc_is_it else [],
            extra_widgets=[self.doc_city_muni.line_edit] if doc_is_it else [],
        )
        doc_form.addRow(doc_city_lbl, self.doc_city_muni)
        form.addRow(self.doc_group)

        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        self._refresh_conditional_state()
        self._refresh_review_summary()
        self.update_ocr_progress(guest)

    def is_processing(self) -> bool:
        """Indica se lo slot ospite è attualmente in fase di estrazione OCR sul Server (`is_processing`).

        Returns:
            bool: `True` quando `ocr_status == 'PROCESSING'`.
        """
        return self._ocr_status == "PROCESSING"

    def update_ocr_progress(self, guest: dict[str, Any]) -> None:
        """Aggiorna barra di avanzamento, etichetta di fase e blocco dei campi editabili dello slot (`update_ocr_progress`).

        Args:
            guest (dict[str, Any]): DTO dello slot ospite eventualmente arricchito con `ocr_progress`.
        """
        self._ocr_status = str(guest.get("ocr_status") or self._ocr_status or "PENDING").upper()
        processing = self._ocr_status == "PROCESSING"

        # Blocca tutti i controlli di modifica mentre il motore AI sta estraendo i dati
        self._form_content.setEnabled(not processing)
        self.minor_cb.setEnabled(not processing)
        if self.btn_copy_from_guarantor is not None:
            self.btn_copy_from_guarantor.setEnabled(not processing)
        if self.btn_retry_ocr is not None:
            self.btn_retry_ocr.setEnabled(not processing)
            self.btn_retry_ocr.setVisible(not processing)
        if self.btn_extract_ai is not None:
            self.btn_extract_ai.setEnabled((not processing) and self._ai_available)
            self.btn_extract_ai.setVisible(not processing)

        self.ocr_progress_frame.setVisible(processing)
        if processing:
            prog = guest.get("ocr_progress") if isinstance(guest.get("ocr_progress"), dict) else {}
            pct = max(5, min(99, int(prog.get("percent") or 15)))
            step = int(prog.get("step") or 1)
            total_steps = int(prog.get("total_steps") or 4)
            msg = str(prog.get("message") or "Lettura documento in corso...")
            model = str(prog.get("model") or "").strip()
            elapsed = prog.get("elapsed_sec")
            parts = [f"Fase {step}/{total_steps}", msg]
            if model:
                parts.append(f"Motore: {model}")
            if isinstance(elapsed, (int, float)):
                parts.append(f"{int(round(elapsed))}s")
            self.ocr_progress_lbl.setText("  ·  ".join(parts))
            self.ocr_progress_bar.setValue(pct)
            self.ocr_badge.setText(f"OCR: PROCESSING ({pct}%)")
            self.ocr_badge.setStyleSheet(_OCR_BADGE_STYLES["PROCESSING"])

    def _handle_retry_ocr_clicked(self) -> None:
        """Inoltra al dialogo genitore la richiesta di rilanciare l'estrazione OCR classica sullo slot corrente (`_handle_retry_ocr_clicked`)."""
        if self._on_retry_ocr is not None and not self.is_processing():
            self._on_retry_ocr(self.slot_index, "classic")

    def _handle_extract_ai_clicked(self) -> None:
        """Inoltra al dialogo genitore la richiesta di migliorare/estrarre i dati dello slot tramite AI Ollama (`_handle_extract_ai_clicked`)."""
        if self._on_retry_ocr is not None and not self.is_processing():
            self._on_retry_ocr(self.slot_index, "ai")

    def _handle_copy_from_guarantor_clicked(self) -> None:
        """Inoltra al dialogo genitore la richiesta di copiare Cognome/Cittadinanza/Residenza da Ospite 1 (`_handle_copy_from_guarantor_clicked`)."""
        if self._on_copy_from_guarantor is not None and not self.is_processing():
            self._on_copy_from_guarantor(self.slot_index)

    @staticmethod
    def _classify_confidence_tier(fc: Any) -> str:
        """Determina il livello visivo di evidenziazione del campo (`'warn'` giallo, `'low'` rosso, `''` normale) (`_classify_confidence_tier`).

        Args:
            fc (Any): Dizionario `FieldConfidence` restituito dal Server.

        Returns:
            str: `'warn'` per campi stimati/da verificare (`auto_filled` o `MEDIUM`), `'low'` per `LOW`, oppure `''`.
        """
        if not isinstance(fc, dict):
            return ""
        lvl = str(fc.get("level") or "").upper()
        if lvl == "LOW":
            return "low"
        if fc.get("auto_filled") or lvl == "MEDIUM":
            return "warn"
        return ""

    def _add_conf_row(
        self,
        form_layout: QFormLayout,
        base_text: str,
        field_key: str,
        fc: Any,
        widget: QWidget,
        *,
        extra_labels: Optional[list[QLabel]] = None,
        extra_widgets: Optional[list[QWidget]] = None,
    ) -> None:
        """Aggiunge una riga al form applicando evidenziazione gialla/rossa, tooltip diagnostico e reset automatico su modifica (`_add_conf_row`).

        Args:
            form_layout (QFormLayout): Layout form di destinazione.
            base_text (str): Etichetta testuale base della riga.
            field_key (str): Chiave logica del campo in `field_confidence`.
            fc (Any): Metadati `FieldConfidence` del campo.
            widget (QWidget): Controllo di input principale della riga.
            extra_labels (Optional[list[QLabel]]): Eventuali etichette secondarie collegate (es. Comune IT).
            extra_widgets (Optional[list[QWidget]]): Eventuali controlli secondari collegati.
        """
        lbl = QLabel(self._label_with_conf(base_text, fc))
        form_layout.addRow(lbl, widget)

        tier = self._classify_confidence_tier(fc)
        if not tier:
            return

        all_labels = [lbl] + list(extra_labels or [])
        all_widgets = [widget] + list(extra_widgets or [])
        note = str(fc.get("note") or "").strip() if isinstance(fc, dict) else ""
        tooltip = note or (
            "Campo mancante o incerto: controllare sulla foto del documento."
            if tier == "low"
            else "Campo stimato automaticamente o da verificare sulla foto del documento."
        )
        lbl_style = _LABEL_STYLE_LOW if tier == "low" else _LABEL_STYLE_WARN
        inp_style = _FIELD_STYLE_LOW if tier == "low" else _FIELD_STYLE_WARN

        for l_item in all_labels:
            l_item.setStyleSheet(lbl_style)
            l_item.setToolTip(tooltip)
        for w_item in all_widgets:
            w_item.setStyleSheet(inp_style)
            w_item.setToolTip(tooltip)
            w_item.setProperty("reviewHighlight", tier)
            if isinstance(w_item, QLineEdit):
                w_item.textEdited.connect(lambda _t, k=field_key: self._clear_field_highlight(k))
            elif isinstance(w_item, QComboBox):
                w_item.currentIndexChanged.connect(lambda _i, k=field_key: self._clear_field_highlight(k))
                if w_item.isEditable() and w_item.lineEdit() is not None:
                    w_item.lineEdit().textEdited.connect(lambda _t, k=field_key: self._clear_field_highlight(k))

        self._field_highlights[field_key] = (tier, all_labels, all_widgets)

    def _clear_field_highlight(self, field_key: str) -> None:
        """Rimuove l'evidenziazione gialla/rossa da un campo appena verificato o modificato dall'operatore (`_clear_field_highlight`).

        Args:
            field_key (str): Chiave del campo da ripristinare allo stile normale.
        """
        entry = self._field_highlights.pop(field_key, None)
        if entry is None:
            return
        _tier, labels, widgets = entry
        for l_item in labels:
            l_item.setStyleSheet("")
        for w_item in widgets:
            w_item.setStyleSheet("")
            w_item.setProperty("reviewHighlight", "")
        self._refresh_review_summary()

    def _handle_confirm_and_save_clicked(self) -> None:
        """Conferma i campi evidenziati in crema tenue e, se disponibile, salva subito lo slot ospite (`_handle_confirm_and_save_clicked`)."""
        self.clear_yellow_highlights()
        if self._on_confirm_and_save is not None and not self.is_processing():
            self._on_confirm_and_save()

    def clear_yellow_highlights(self) -> None:
        """Conferma in un clic tutti i campi evidenziati in crema tenue lasciando accesi eventuali campi mancanti (`clear_yellow_highlights`)."""
        yellow_keys = [k for k, (tier, _ls, _ws) in self._field_highlights.items() if tier == "warn"]
        for key in yellow_keys:
            self._clear_field_highlight(key)

    def _refresh_review_summary(self) -> None:
        """Aggiorna la barra discreta di controllo rapido in cima allo slot (`_refresh_review_summary`)."""
        warn_count = sum(1 for tier, _ls, _ws in self._field_highlights.values() if tier == "warn")
        low_count = sum(1 for tier, _ls, _ws in self._field_highlights.values() if tier == "low")
        if warn_count == 0 and low_count == 0:
            self.review_summary_frame.setVisible(False)
            return
        if low_count > 0 and warn_count == 0:
            lbl_low = f"{low_count} campo da completare" if low_count == 1 else f"{low_count} campi da completare"
            self.review_summary_lbl.setText(f"Controllo rapido: {lbl_low} (evidenziati in rosa tenue), poi clicca \"Salva Modifiche Ospite\".")
            self.review_summary_frame.setStyleSheet(
                "QFrame { background: #FEF2F2; border: 1px solid #FECACA; border-left: 3px solid #EF4444; border-radius: 6px; }"
            )
            self.review_summary_lbl.setStyleSheet("border: none; color: #991B1B; font-weight: 600; font-size: 11.5px;")
            self.btn_confirm_yellow.setVisible(False)
        else:
            lbl_warn = f"{warn_count} campo da verificare" if warn_count == 1 else f"{warn_count} campi da verificare"
            extra_low = f" e {low_count} da completare" if low_count else ""
            self.review_summary_lbl.setText(
                f"Controllo rapido: {lbl_warn}{extra_low} rispetto alla foto, poi clicca \"Salva Modifiche Ospite\"."
            )
            self.review_summary_frame.setStyleSheet(
                "QFrame { background: #FFFBEB; border: 1px solid #FDE68A; border-left: 3px solid #F59E0B; border-radius: 6px; }"
            )
            self.review_summary_lbl.setStyleSheet("border: none; color: #78350F; font-weight: 600; font-size: 11.5px;")
            self.btn_confirm_yellow.setVisible(low_count == 0)
        self.review_summary_frame.setVisible(True)

    @staticmethod
    def _label_with_conf(base_text: str, fc: Any) -> str:
        """Arricchisce l'etichetta di campo con un'indicazione discreta `(da verificare)` o `(da completare)` basata sulla confidenza OCR (`_label_with_conf`).

        Args:
            base_text (str): Etichetta testuale di base.
            fc (Any): Dizionario `FieldConfidence` opzionale.

        Returns:
            str: Etichetta annotata per l'operatore.
        """
        if not isinstance(fc, dict):
            return base_text
        if fc.get("auto_filled"):
            return f"{base_text} (da verificare)"
        lvl = str(fc.get("level") or "").upper()
        if lvl == "LOW":
            return f"{base_text} (da completare)"
        if lvl == "MEDIUM":
            return f"{base_text} (da verificare)"
        return base_text

    def _build_country_combo(
        self,
        *,
        selected_id: Optional[str],
        selected_iso: Optional[str],
        selected_name: Optional[str],
    ) -> QComboBox:
        """Costruisce una `QComboBox` popolata con il catalogo Stati TeamSystem selezionando il valore corrente (`_build_country_combo`).

        Args:
            selected_id (Optional[str]): ID Paese TeamSystem.
            selected_iso (Optional[str]): Codice ISO-2 Paese.
            selected_name (Optional[str]): Nome Paese leggibile (usato se il catalogo è vuoto).

        Returns:
            QComboBox: Combobox configurata e preselezionata.
        """
        cb = QComboBox()
        cb.setEditable(True)
        cb.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        cb.addItem("-- Seleziona Stato --", {})

        matched_idx = 0
        sel_iso_up = str(selected_iso or "").strip().upper()
        for c in self._countries:
            lbl = f"{c.get('name_it') or c.get('name_en')} ({c.get('iso_code')})"
            cb.addItem(lbl, dict(c))
            idx = cb.count() - 1
            if selected_id and c.get("id") == selected_id:
                matched_idx = idx
            elif matched_idx == 0 and sel_iso_up and str(c.get("iso_code") or "").upper() == sel_iso_up:
                matched_idx = idx

        if matched_idx == 0 and (selected_id or selected_iso or selected_name):
            custom = {
                "id": selected_id,
                "iso_code": sel_iso_up,
                "name_it": selected_name or sel_iso_up,
                "language": "it" if sel_iso_up == "IT" else "en",
            }
            cb.addItem(f"{custom['name_it']} ({sel_iso_up})", custom)
            matched_idx = cb.count() - 1

        cb.setCurrentIndex(matched_idx)
        return cb

    @staticmethod
    def _select_combo_data(cb: QComboBox, target_val: str) -> None:
        """Seleziona l'elemento di `QComboBox` il cui `UserRole` coincide con `target_val` (`_select_combo_data`).

        Args:
            cb (QComboBox): Combobox target.
            target_val (str): Valore da selezionare.
        """
        for idx in range(cb.count()):
            if cb.itemData(idx) == target_val:
                cb.setCurrentIndex(idx)
                return

    def _select_doc_type(self, doc_id: Optional[str], ps_code: Optional[str]) -> None:
        """Seleziona il tipo documento corrispondente a `doc_id` o `ps_code` (`_select_doc_type`).

        Args:
            doc_id (Optional[str]): ID TeamSystem del tipo documento.
            ps_code (Optional[str]): Codice Polizia di Stato (`IDELE`, `PASOR`, ecc.).
        """
        for idx in range(1, self.doc_type_cb.count()):
            meta = self.doc_type_cb.itemData(idx) or {}
            if doc_id and meta.get("id") == doc_id:
                self.doc_type_cb.setCurrentIndex(idx)
                return
            if ps_code and meta.get("code_italian_ps") == ps_code:
                self.doc_type_cb.setCurrentIndex(idx)
                return

    @staticmethod
    def _current_country_meta(cb: QComboBox) -> dict[str, Any]:
        """Restituisce i metadati Paese associati all'elemento corrente (o digitato) della combobox (`_current_country_meta`).

        Args:
            cb (QComboBox): Combobox Paesi.

        Returns:
            dict[str, Any]: Dizionario con `id`, `iso_code`, `name_it`, `language` (vuoto se non selezionato).
        """
        cur_txt = cb.currentText().strip()
        cur_idx = cb.currentIndex()
        if cur_idx >= 0 and cb.itemText(cur_idx).strip().lower() == cur_txt.lower():
            data = cb.itemData(cur_idx)
            if isinstance(data, dict):
                return dict(data)
        if cur_txt:
            low = cur_txt.lower()
            for idx in range(1, cb.count()):
                meta = cb.itemData(idx)
                if not isinstance(meta, dict):
                    continue
                lbl = cb.itemText(idx).strip().lower()
                name_it = str(meta.get("name_it") or "").strip().lower()
                name_en = str(meta.get("name_en") or "").strip().lower()
                iso = str(meta.get("iso_code") or "").strip().lower()
                if low in (lbl, name_it, name_en, iso):
                    return dict(meta)
        data = cb.currentData()
        return dict(data) if isinstance(data, dict) else {}

    def _refresh_conditional_state(self) -> None:
        """Abilita/disabilita dinamicamente la sezione documento e i campi Comune italiano in base a Tipo e Stato (`_refresh_conditional_state`)."""
        gt = str(self.guest_type_cb.currentData() or GUEST_TYPE_SINGLE)
        needs_doc = gt in GUARANTOR_GUEST_TYPES
        self.doc_group.setEnabled(needs_doc)
        self.doc_group.setTitle(
            "Documento d'Identità (Alloggiati Web — Obbligatorio)"
            if needs_doc
            else "Documento d'Identità (Non richiesto — Campi vuoti in Alloggiati Web)"
        )
        if self.btn_copy_from_guarantor is not None:
            self.btn_copy_from_guarantor.setVisible(not needs_doc)

        birth_iso = str(self._current_country_meta(self.birth_country_cb).get("iso_code") or "").upper()
        self.birth_muni.setEnabled(not birth_iso or birth_iso == "IT")
        self.birth_city_foreign_ed.setEnabled(bool(birth_iso and birth_iso != "IT"))

        res_iso = str(self._current_country_meta(self.res_country_cb).get("iso_code") or "").upper()
        self.res_muni.setEnabled(not res_iso or res_iso == "IT")

        doc_iso = str(self._current_country_meta(self.doc_country_cb).get("iso_code") or "").upper()
        self.doc_city_muni.setEnabled(not doc_iso or doc_iso == "IT")

    def _handle_minor_toggled(self, checked: bool) -> None:
        """Propaga al dialogo genitore il cambio dello switch `Minore senza documento` (`_handle_minor_toggled`).

        Args:
            checked (bool): Nuovo stato dello switch.
        """
        if self._on_minor_toggle is not None:
            self._on_minor_toggle(self.slot_index, checked)

    def collect_payload(self) -> tuple[str, dict[str, Any]]:
        """Raccoglie tutti i valori correnti del form producendo `(guest_type, data_dict)` (`collect_payload`).

        Returns:
            tuple[str, dict[str, Any]]: Tupla `(guest_type, data)` compatibile con `PATCH /api/v1/checkin/sessions/{id}/guests/{slot}`.
        """
        gt = str(self.guest_type_cb.currentData() or GUEST_TYPE_SINGLE)
        cit = self._current_country_meta(self.citizenship_cb)
        bc = self._current_country_meta(self.birth_country_cb)
        rc = self._current_country_meta(self.res_country_cb)
        dc = self._current_country_meta(self.doc_country_cb)
        doc_meta = self.doc_type_cb.currentData() if isinstance(self.doc_type_cb.currentData(), dict) else {}

        b_iso = str(bc.get("iso_code") or "").upper() or None
        bm = self.birth_muni.get_value() if b_iso in (None, "IT") else {}
        birth_address = {
            "country_id": bc.get("id"),
            "country_iso": b_iso,
            "country_name": bc.get("name_it") or bc.get("name_en"),
            "municipality_id": bm.get("municipality_id") if b_iso == "IT" else None,
            "province": bm.get("province") if b_iso == "IT" else None,
            "city": bm.get("city") if b_iso == "IT" else (self.birth_city_foreign_ed.text().strip() or None),
            "address": None,
            "postal_code": bm.get("postal_code") if b_iso == "IT" else None,
        }

        r_iso = str(rc.get("iso_code") or "").upper() or None
        rm = self.res_muni.get_value() if r_iso in (None, "IT") else {}
        residence_address = {
            "country_id": rc.get("id"),
            "country_iso": r_iso,
            "country_name": rc.get("name_it") or rc.get("name_en"),
            "municipality_id": rm.get("municipality_id") if r_iso == "IT" else None,
            "province": rm.get("province") if r_iso == "IT" else None,
            "city": rm.get("city") if r_iso == "IT" else None,
            "address": self.res_address_ed.text().strip() or None,
            "postal_code": rm.get("postal_code") if r_iso == "IT" else None,
        }

        d_iso = str(dc.get("iso_code") or "").upper() or None
        dm = self.doc_city_muni.get_value() if d_iso in (None, "IT") else {}
        prev_doc = self._guest_data.get("document") if isinstance(self._guest_data.get("document"), dict) else {}
        sel_doc_ps = doc_meta.get("code_italian_ps") or None
        sel_doc_id = doc_meta.get("id") or None
        if not sel_doc_id and sel_doc_ps and prev_doc.get("document_ps_code") == sel_doc_ps:
            sel_doc_id = prev_doc.get("document_id") or None
        document = {
            "document_id": sel_doc_id,
            "document_ps_code": sel_doc_ps,
            "document_label": doc_meta.get("name_it") or None,
            "number": self.doc_number_ed.text().strip().upper() or None,
            "expiration_date": self.doc_exp_ed.text().strip() or None,
            "issue_date": prev_doc.get("issue_date"),
            "issue_country_id": dc.get("id"),
            "issue_country_iso": d_iso,
            "issue_country_name": dc.get("name_it") or dc.get("name_en"),
            "issue_city": dm.get("city") if d_iso == "IT" else None,
            "release_by": prev_doc.get("release_by"),
        }

        data = {
            "guest_type": gt,
            "last_name": self.last_name_ed.text().strip().upper(),
            "first_name": self.first_name_ed.text().strip().upper(),
            "gender": self.gender_cb.currentData() or None,
            "birth_date": self.birth_date_ed.text().strip() or None,
            "birth_address": birth_address,
            "residence_address": residence_address,
            "citizenship_country_id": cit.get("id"),
            "citizenship_iso": str(cit.get("iso_code") or "").upper() or None,
            "citizenship_name": cit.get("name_it") or cit.get("name_en"),
            "language": str(cit.get("language") or self._guest_data.get("language") or "it").lower(),
            "fiscal_code": self.fiscal_code_ed.text().strip().upper() or None,
            "document": document,
        }
        return gt, data


class ManualMediaPurgeDialog(QDialog):
    """Dialogo esplicito per la pulizia manuale delle foto archiviate sul Server (`ManualMediaPurgeDialog`).

    Attributes:
        _client (CheckinServicePort): Client HTTP verso il Server.
        _current_session_id (Optional[str]): ID della sessione attualmente selezionata (se presente).
        _current_room_label (str): Etichetta camera corrente.
    """

    _run_async: bool = True

    def __init__(
        self,
        *,
        client: CheckinServicePort,
        sessions: list[dict[str, Any]],
        current_session_id: Optional[str] = None,
        current_room_label: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il pannello di pulizia manuale foto mostrando spazio occupato e opzioni di filtro (`__init__`).

        Args:
            client (CheckinServicePort): Client HTTP del modulo check-in.
            sessions (list[dict[str, Any]]): Sessioni caricate per riepilogo foto/spazio occupato.
            current_session_id (Optional[str]): Eventuale sessione correntemente selezionata.
            current_room_label (str): Numero camera della sessione selezionata.
            parent (Optional[QWidget]): Widget padre PyQt6.
        """
        super().__init__(parent)
        self._client = client
        self._current_session_id = current_session_id
        self._current_room_label = current_room_label
        try:
            self._tasks = create_task_manager(self)
        except Exception:
            self._tasks = None

        self.setWindowTitle("Gestione & Pulizia Manuale Foto — Check-in Mobile")
        self.setMinimumWidth(480)
        self.setModal(True)

        total_files = sum(int(s.get("active_media_count") or 0) for s in sessions)
        total_bytes = sum(int(s.get("active_media_bytes") or 0) for s in sessions)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        info = QLabel(
            f"Le foto acquisite restano sul Server finché non decidi tu di eliminarle.\n"
            f"Attualmente presenti in archivio: {total_files} file ({_format_bytes_mb(total_bytes)})."
        )
        info.setWordWrap(True)
        info.setStyleSheet("padding: 8px 10px; border-radius: 8px; background: #F1F5F9; font-weight: 600;")
        lay.addWidget(info)

        self.rb_current = QRadioButton(
            f"Elimina tutte le foto solo della camera selezionata ({current_room_label or 'nessuna'})"
        )
        self.rb_current.setEnabled(bool(current_session_id))

        self.rb_synced = QRadioButton("Elimina foto di tutti i check-in già inviati a TeamSystem")
        self.rb_departed = QRadioButton("Elimina foto di camere con ospiti partiti entro la data:")

        date_row = QHBoxLayout()
        date_row.setContentsMargins(24, 0, 0, 0)
        self.departed_date = QDateEdit(QDate.currentDate())
        self.departed_date.setCalendarPopup(True)
        self.departed_date.setDisplayFormat("yyyy-MM-dd")
        date_row.addWidget(QLabel("Partenza <= "))
        date_row.addWidget(self.departed_date)
        date_row.addStretch()

        if current_session_id:
            self.rb_current.setChecked(True)
        else:
            self.rb_synced.setChecked(True)

        lay.addWidget(self.rb_current)
        lay.addWidget(self.rb_synced)
        lay.addWidget(self.rb_departed)
        lay.addLayout(date_row)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Annulla")
        btn_cancel.clicked.connect(self.reject)
        btn_exec = QPushButton("Elimina Foto Selezionate")
        btn_exec.setStyleSheet("background: #B91C1C; color: #FFFFFF; font-weight: 700; padding: 6px 14px;")
        btn_exec.clicked.connect(self._execute_purge)
        self.btn_exec = btn_exec
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_exec)
        lay.addLayout(btn_row)

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        """Arresta i task di pulizia in corso prima di chiudere il dialogo (`closeEvent`).

        Args:
            event (Any): Evento Qt `QCloseEvent`.
        """
        if self._tasks is not None:
            self._tasks.shutdown()
        super().closeEvent(event)

    def _execute_purge(self) -> None:
        """Chiede conferma esplicita ed esegue la pulizia manuale sul Server in background (`_execute_purge`)."""
        if self.rb_current.isChecked() and self._current_session_id:
            desc = f"tutte le foto della camera {self._current_room_label}"
            kwargs: dict[str, Any] = {"session_ids": [self._current_session_id]}
        elif self.rb_synced.isChecked():
            desc = "tutte le foto dei check-in già inviati a TeamSystem"
            kwargs = {"only_synced": True}
        else:
            dt_iso = self.departed_date.date().toString("yyyy-MM-dd")
            desc = f"tutte le foto delle camere con partenza <= {dt_iso}"
            kwargs = {"departed_before": dt_iso}

        ans = QMessageBox.question(
            self,
            "Conferma eliminazione manuale foto",
            f"Vuoi eliminare definitivamente dal Server {desc}?\nL'operazione non può essere annullata.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        def _on_done(outcome: tuple[bool, Any]) -> None:
            self.btn_exec.setEnabled(True)
            ok, payload = outcome
            if not ok:
                QMessageBox.critical(self, "Errore pulizia foto", str(payload))
                return
            res = payload or {}
            QMessageBox.information(
                self,
                "Pulizia completata",
                f"Eliminati {res.get('deleted_files', 0)} file "
                f"({_format_bytes_mb(int(res.get('freed_bytes') or 0))}) "
                f"su {res.get('sessions_affected', 0)} camere.",
            )
            self.accept()

        if not self._run_async or self._tasks is None:
            try:
                res = self._client.purge_media_manual(**kwargs)
            except Exception as exc:
                _on_done((False, exc))
                return
            _on_done((True, res))
            return

        self.btn_exec.setEnabled(False)
        self._tasks.start(
            "purge_media",
            lambda kw=kwargs: (True, self._client.purge_media_manual(**kw)),
            on_result=_on_done,
            error_fallback=lambda exc: (False, exc),
            replace_existing=True,
        )


class MultiRoomGuaranteeDialog(QDialog):
    """Dialogo per selezionare una o più camere garantite dall'ospite su prenotazione singola o multipla (`MultiRoomGuaranteeDialog`).

    Attributes:
        _current_room (str): Camera principale della sessione corrente.
        _checkboxes (dict[str, QCheckBox]): Mappa numero camera -> checkbox di selezione.
        _room_search_text (dict[str, str]): Mappa numero camera -> stringa ricercabile (numero + cognome).
    """

    def __init__(
        self,
        *,
        current_room: str,
        selected_rooms: list[str],
        reservation_rooms: Optional[list[str]] = None,
        arrival_rooms: Optional[list[dict[str, Any]]] = None,
        hotel_rooms: Optional[list[str]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il selettore multi-camera filtrabile per Desktop (`__init__`).

        Args:
            current_room (str): Numero camera corrente della sessione.
            selected_rooms (list[str]): Camere attualmente selezionate come garantite.
            reservation_rooms (Optional[list[str]]): Camere della medesima prenotazione.
            arrival_rooms (Optional[list[dict[str, Any]]]): Altre camere in arrivo nella stessa data con nominativo.
            hotel_rooms (Optional[list[str]]): Elenco completo delle camere dell'hotel.
            parent (Optional[QWidget]): Widget genitore opzionale.
        """
        super().__init__(parent)
        self._current_room = str(current_room or "").strip()
        self.setWindowTitle("Camere coperte dalla garanzia / Modulo")
        self.resize(560, 480)
        self._checkboxes: dict[str, QCheckBox] = {}
        self._room_search_text: dict[str, str] = {}

        init_selected = list(dict.fromkeys(str(r).strip() for r in (selected_rooms or []) if str(r).strip()))
        if not init_selected and self._current_room and self._current_room.lower() != "non assegnata":
            init_selected = [self._current_room]
        selected_set = set(init_selected)

        lay = QVBoxLayout(self)
        lay.setSpacing(8)

        intro = QLabel(
            "Seleziona tutte le camere per cui questo ospite firma il Modulo Autorizzazione e fornisce garanzia "
            "(anche appartenenti a prenotazioni separate):"
        )
        intro.setWordWrap(True)
        lay.addWidget(intro)

        self.search_ed = QLineEdit()
        self.search_ed.setPlaceholderText("Filtra per numero camera o cognome (es. 205, Rossi)...")
        self.search_ed.textChanged.connect(self._apply_filter)
        lay.addWidget(self.search_ed)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        c_lay = QVBoxLayout(container)
        c_lay.setSpacing(10)

        arr_by_room: dict[str, str] = {}
        for item in arrival_rooms or []:
            if not isinstance(item, dict):
                continue
            rn = str(item.get("room_number") or "").strip()
            if rn:
                arr_by_room[rn] = str(item.get("main_guest_name") or "").strip()

        seen_added: set[str] = set()

        def _add_checkbox(target_layout: QHBoxLayout, room_code: str, label_suffix: str = "") -> None:
            """Crea e registra una checkbox camera nel layout specificato (`_add_checkbox`).

            Args:
                target_layout (QHBoxLayout): Riga layout target.
                room_code (str): Codice camera (es. `'205'` o `'Tutto il Gruppo'`).
                label_suffix (str): Testo descrittivo aggiuntivo opzionale.
            """
            if room_code in seen_added:
                return
            seen_added.add(room_code)
            txt = f"{room_code}{label_suffix}"
            cb = QCheckBox(txt)
            cb.setChecked(room_code in selected_set)
            cb.stateChanged.connect(self._update_summary)
            self._checkboxes[room_code] = cb
            self._room_search_text[room_code] = f"{room_code} {label_suffix}".lower()
            target_layout.addWidget(cb)

        # Gruppo 1: Camera corrente + sorelle + Arrivi di oggi
        top_rooms: list[tuple[str, str]] = []
        for rn in ([self._current_room] + list(reservation_rooms or [])):
            clean_rn = str(rn or "").strip()
            if clean_rn and clean_rn.lower() != "non assegnata":
                gname = arr_by_room.get(clean_rn, "")
                suf = " (camera corrente)" if clean_rn == self._current_room else (f" · {gname}" if gname else " (stessa pren.)")
                if not any(x[0] == clean_rn for x in top_rooms):
                    top_rooms.append((clean_rn, suf))
        for rn, gname in sorted(arr_by_room.items()):
            if not any(x[0] == rn for x in top_rooms):
                suf = f" · {gname}" if (gname and gname.lower() != "ospite senza nominativo") else ""
                top_rooms.append((rn, suf))

        if top_rooms:
            gb_top = QGroupBox("Prenotazione corrente e arrivi del giorno")
            top_v = QVBoxLayout(gb_top)
            row_l: Optional[QHBoxLayout] = None
            for idx, (rn, suf) in enumerate(top_rooms):
                if idx % 2 == 0:
                    row_l = QHBoxLayout()
                    top_v.addLayout(row_l)
                assert row_l is not None
                _add_checkbox(row_l, rn, suf)
            if len(top_rooms) % 2 == 1 and row_l is not None:
                row_l.addStretch()
            c_lay.addWidget(gb_top)

        # Gruppo 2: Tutte le camere hotel raggruppate per piano
        all_hotel = list(hotel_rooms or AUTH_FORM_HOTEL_ROOMS)
        extra_hotel = [str(r).strip() for r in all_hotel if str(r).strip() and str(r).strip() not in seen_added]
        if extra_hotel:
            gb_all = QGroupBox("Tutte le camere dell'hotel")
            all_v = QVBoxLayout(gb_all)
            row_h: Optional[QHBoxLayout] = None
            col = 0
            for rn in extra_hotel:
                if rn == "Tutto il Gruppo":
                    continue
                if col % 5 == 0:
                    row_h = QHBoxLayout()
                    all_v.addLayout(row_h)
                assert row_h is not None
                _add_checkbox(row_h, rn)
                col += 1
            if col % 5 != 0 and row_h is not None:
                row_h.addStretch()
            if "Tutto il Gruppo" in all_hotel and "Tutto il Gruppo" not in seen_added:
                grp_row = QHBoxLayout()
                _add_checkbox(grp_row, "Tutto il Gruppo", " (copre l'intero gruppo)")
                grp_row.addStretch()
                all_v.addLayout(grp_row)
            c_lay.addWidget(gb_all)

        c_lay.addStretch()
        scroll.setWidget(container)
        lay.addWidget(scroll, 1)

        self.summary_lbl = QLabel("")
        self.summary_lbl.setStyleSheet("font-weight: 600; color: #1E3A8A;")
        self.summary_lbl.setWordWrap(True)
        lay.addWidget(self.summary_lbl)

        btns = QHBoxLayout()
        btns.addStretch()
        btn_cancel = QPushButton("Annulla")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Salva camere garantite")
        btn_ok.setStyleSheet("background: #1D4ED8; color: #FFFFFF; font-weight: 700; padding: 6px 14px; border-radius: 6px;")
        btn_ok.clicked.connect(self._accept_selection)
        btns.addWidget(btn_cancel)
        btns.addWidget(btn_ok)
        lay.addLayout(btns)
        self._update_summary()

    def _apply_filter(self, text: str) -> None:
        """Filtra visivamente le checkbox camere in base al testo cercato (`_apply_filter`).

        Args:
            text (str): Query testuale digitata dall'operatore.
        """
        q = str(text or "").strip().lower()
        for room_code, cb in self._checkboxes.items():
            hay = self._room_search_text.get(room_code, room_code.lower())
            cb.setVisible((not q) or (q in hay) or cb.isChecked())

    def get_selected_rooms(self) -> list[str]:
        """Restituisce l'elenco ordinato delle camere attualmente selezionate (`get_selected_rooms`).

        Returns:
            list[str]: Elenco dei codici camera spuntati.
        """
        out: list[str] = []
        if self._current_room and self._current_room in self._checkboxes and self._checkboxes[self._current_room].isChecked():
            out.append(self._current_room)
        for room_code, cb in self._checkboxes.items():
            if cb.isChecked() and room_code not in out:
                out.append(room_code)
        return out

    def _update_summary(self) -> None:
        """Aggiorna l'etichetta riepilogativa delle camere selezionate (`_update_summary`)."""
        sel = self.get_selected_rooms()
        self.summary_lbl.setText(
            f"Selezionate ({len(sel)}): {', '.join(sel)}" if sel else "Nessuna camera selezionata."
        )

    def _accept_selection(self) -> None:
        """Valida che almeno una camera sia selezionata prima di confermare il dialogo (`_accept_selection`)."""
        if not self.get_selected_rooms():
            QMessageBox.warning(self, "Selezione richiesta", "Seleziona almeno una camera da garantire.")
            return
        self.accept()


class CheckinDesktopDialog(QDialog):
    """Finestra Desktop principale per gestire la Coda Check-in Mobile, rivedere foto/anagrafiche, cambiare modello AI live e inviare a TeamSystem (`CheckinDesktopDialog`).

    Attributes:
        _client (CheckinServicePort): Client HTTP verso il Server Unificato.
        _sessions (list[dict[str, Any]]): Elenco corrente delle sessioni nella coda sinistra.
        _current_session (Optional[dict[str, Any]]): Sessione attualmente aperta nell'editor.
        _countries (list[dict[str, Any]]): Cache catalogo Paesi TeamSystem.
        _doc_types (list[dict[str, Any]]): Cache catalogo Tipi Documento TeamSystem.
        _guest_editors (dict[int, GuestSlotEditorWidget]): Mappa `slot_index -> widget editor`.
        _installed_models (list[str]): Elenco dei modelli Ollama risultanti installati sul Server.
        _active_model (str): Identificativo del modello VLM attivo sul Server.
        _active_timeout_seconds (int): Timeout inferenza OCR attualmente configurato sul Server (secondi).
        _active_num_ctx (int): Context window (`num_ctx`) attualmente configurata per il modello attivo.
        _model_num_ctx_map (dict[str, int]): Mappa `{modello: num_ctx}` caricata dal Server.
        _active_keep_alive (int | str): Permanenza modello in VRAM (`keep_alive`, default `-1`).
        _ollama_reachable (bool): Stato raggiungibilità del runtime Ollama sul Server.
        _ai_model_ready (bool): `True` se Ollama è raggiungibile e il modello AI selezionato è disponibile.
        _pulling_model (bool): `True` mentre è attivo il download di un modello AI dal Server.
        _ocr_poll_timer (QTimer): Timer di polling live (1.5s) durante l'elaborazione OCR di uno slot.
        _pull_poll_timer (QTimer): Timer di polling live (1.5s) durante il download di un modello Ollama.
        classic_ocr_label (QLabel): Pillola di stato del motore OCR classico (default, senza LLM).
        ctx_spin (QSpinBox): Selettore rapido context window (`num_ctx`) modificabile live dalla toolbar AI.
        timeout_spin (QSpinBox): Selettore timeout OCR modificabile live dalla toolbar AI.
        btn_delete_session (QPushButton): Pulsante per eliminare definitivamente la sessione selezionata e le sue foto.
        btn_purge_sessions (QPushButton): Pulsante per svuotare la coda di sessioni e ripartire da zero.
    """

    _run_async: bool = True

    def __init__(
        self,
        *,
        client: Optional[CheckinServicePort] = None,
        parent: Optional[QWidget] = None,
        autoload: bool = True,
    ) -> None:
        """Inizializza la finestra Check-in Mobile Desktop (`__init__`).

        Args:
            client (Optional[CheckinServicePort]): Client HTTP opzionale (utile per iniezione in test).
            parent (Optional[QWidget]): Widget padre PyQt6.
            autoload (bool): Se `True`, carica subito stato GPU, cataloghi e coda sessioni dal Server.
        """
        super().__init__(parent)
        self._client = client or get_checkin_service_client()
        self._sessions: list[dict[str, Any]] = []
        self._current_session: Optional[dict[str, Any]] = None
        self._pending_session_id: Optional[str] = None
        self._countries: list[dict[str, Any]] = []
        self._doc_types: list[dict[str, Any]] = list(_FALLBACK_DOC_TYPES)
        self._guest_editors: dict[int, GuestSlotEditorWidget] = {}
        self._installed_models: list[str] = []
        self._active_model: str = ""
        self._active_timeout_seconds: int = 120
        self._active_num_ctx: int = 4096
        self._model_num_ctx_map: dict[str, int] = {}
        self._active_keep_alive: int | str = -1
        self._ollama_reachable: bool = False
        self._ai_model_ready: bool = False
        self._pulling_model: bool = False
        self._checkin_base_url: str = ""
        self._parking_mapping: Optional[dict[str, str]] = None
        try:
            self._tasks = create_task_manager(self)
        except Exception:
            self._tasks = None

        self._ocr_poll_timer = QTimer(self)
        self._ocr_poll_timer.setInterval(1500)
        self._ocr_poll_timer.timeout.connect(self._poll_active_session_ocr)

        self._pull_poll_timer = QTimer(self)
        self._pull_poll_timer.setInterval(1500)
        self._pull_poll_timer.timeout.connect(self._poll_model_pull_status)

        self.setWindowTitle("PaoloSoft — Check-in da Smartphone (Coda & Revisione)")
        self.setWindowFlags(
            self.windowFlags()
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 6, 8, 6)
        root.setSpacing(6)

        # Barra superiore filtri e azioni
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(QLabel("Filtro stato:"))
        self.filter_status_cb = QComboBox()
        self.filter_status_cb.addItem("Tutte le sessioni", "")
        self.filter_status_cb.addItem("In coda al PC", SESSION_STATUS_QUEUED_FOR_PC)
        self.filter_status_cb.addItem("In bozza", SESSION_STATUS_DRAFT)
        self.filter_status_cb.addItem("Inviate a TeamSystem", SESSION_STATUS_SYNCED_TO_PMS)
        self.filter_status_cb.addItem("In errore", SESSION_STATUS_ERROR)
        self.filter_status_cb.currentIndexChanged.connect(self.refresh_sessions)
        top.addWidget(self.filter_status_cb)

        self.only_media_cb = QCheckBox("Solo con foto su server")
        self.only_media_cb.toggled.connect(self.refresh_sessions)
        top.addWidget(self.only_media_cb)

        btn_refresh = QPushButton("Aggiorna")
        btn_refresh.clicked.connect(self.refresh_all)
        top.addWidget(btn_refresh)

        top.addStretch()

        self.allow_mobile_pms_cb = QCheckBox("Invio diretto PMS da iPad/Smartphone")
        self.allow_mobile_pms_cb.setToolTip(
            "Se attivo, abilita il pulsante 'Invia a TeamSystem' direttamente dalla PWA su iPad/Smartphone."
        )
        self.allow_mobile_pms_cb.toggled.connect(self._on_allow_mobile_pms_toggled)
        top.addWidget(self.allow_mobile_pms_cb)

        btn_pair = QPushButton("Dispositivi & Pairing QR")
        btn_pair.setStyleSheet("background: #0F2942; color: #FFFFFF; font-weight: 700; padding: 5px 10px;")
        btn_pair.clicked.connect(self.open_pairing_dialog)
        top.addWidget(btn_pair)

        btn_purge = QPushButton("Gestione & Pulizia Foto...")
        btn_purge.clicked.connect(self.open_media_purge_dialog)
        top.addWidget(btn_purge)
        root.addLayout(top)

        # Barra runtime AI locale: stato GPU + selettore modello live (senza riavvio né script)
        ai_bar_frame = QFrame()
        ai_bar_frame.setStyleSheet(
            "QFrame { background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; }"
        )
        ai_bar = QHBoxLayout(ai_bar_frame)
        ai_bar.setContentsMargins(8, 4, 8, 4)
        ai_bar.setSpacing(6)

        self.classic_ocr_label = QLabel("OCR Classico: Pronto")
        self.classic_ocr_label.setStyleSheet(
            "padding: 3px 9px; border-radius: 10px; background: #DCFCE7; color: #166534; font-weight: 700;"
        )
        self.classic_ocr_label.setToolTip("Motore OCR classico su CPU eseguito di default ad ogni scansione (zero LLM).")
        ai_bar.addWidget(self.classic_ocr_label)

        self.gpu_status_label = QLabel("AI GPU: ...")
        self.gpu_status_label.setStyleSheet(
            "padding: 3px 9px; border-radius: 10px; background: #E2E8F0; color: #334155; font-weight: 700;"
        )
        ai_bar.addWidget(self.gpu_status_label)

        model_lbl = QLabel("Modello AI:")
        model_lbl.setStyleSheet("border: none; font-weight: 600; color: #334155;")
        ai_bar.addWidget(model_lbl)

        self.model_combo = QComboBox()
        self.model_combo.setMinimumWidth(210)
        self.model_combo.currentIndexChanged.connect(self._on_model_combo_changed)
        ai_bar.addWidget(self.model_combo)

        ctx_lbl = QLabel("Ctx:")
        ctx_lbl.setStyleSheet("border: none; font-weight: 600; color: #334155;")
        ai_bar.addWidget(ctx_lbl)

        self.ctx_spin = QSpinBox()
        self.ctx_spin.setRange(1024, 65536)
        self.ctx_spin.setSingleStep(512)
        self.ctx_spin.setValue(4096)
        self.ctx_spin.setToolTip(
            "Context window Ollama (num_ctx) per il modello scelto. Azzerata automaticamente ad ogni documento. "
            "Altre opzioni (keep_alive, Flash Attention, KV Cache) in Impostazioni → AI & OCR Check-in (Ollama)."
        )
        self.ctx_spin.valueChanged.connect(self._update_apply_model_button)
        ai_bar.addWidget(self.ctx_spin)

        timeout_lbl = QLabel("Timeout:")
        timeout_lbl.setStyleSheet("border: none; font-weight: 600; color: #334155;")
        ai_bar.addWidget(timeout_lbl)

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(15, 300)
        self.timeout_spin.setSingleStep(15)
        self.timeout_spin.setSuffix(" s")
        self.timeout_spin.setValue(120)
        self.timeout_spin.setToolTip("Timeout massimo inferenza AI Ollama (consigliato: 120 s)")
        self.timeout_spin.valueChanged.connect(self._update_apply_model_button)
        ai_bar.addWidget(self.timeout_spin)

        self.btn_apply_model = QPushButton("Usa Modello")
        self.btn_apply_model.setEnabled(False)
        self.btn_apply_model.clicked.connect(self._apply_or_pull_selected_model)
        ai_bar.addWidget(self.btn_apply_model)

        self.model_pull_bar = QProgressBar()
        self.model_pull_bar.setRange(0, 100)
        self.model_pull_bar.setFixedWidth(130)
        self.model_pull_bar.setFixedHeight(16)
        self.model_pull_bar.setVisible(False)
        ai_bar.addWidget(self.model_pull_bar)

        self.model_pull_lbl = QLabel("")
        self.model_pull_lbl.setStyleSheet("border: none; color: #1E40AF; font-size: 11.5px; font-weight: 600;")
        self.model_pull_lbl.setVisible(False)
        ai_bar.addWidget(self.model_pull_lbl)

        ai_bar.addStretch()
        root.addWidget(ai_bar_frame)

        # Splitter a 3 colonne: Coda compatta | Editor Ospiti | Visualizzatore Foto ampio
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.main_splitter = splitter

        # Colonna 1: Coda Sessioni
        left_w = QWidget()
        left_w.setMinimumWidth(175)
        left_l = QVBoxLayout(left_w)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(5)
        left_l.addWidget(QLabel("<b>Coda Check-in Mobile</b>"))
        self.queue_table = QTableWidget(0, 2)
        self.queue_table.setHorizontalHeaderLabels(["Camera", "Inserito nel PMS"])
        self.queue_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.queue_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.queue_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.queue_table.verticalHeader().setVisible(False)
        self.queue_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.queue_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.queue_table.itemSelectionChanged.connect(self._on_queue_selection_changed)
        self.queue_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.queue_table.customContextMenuRequested.connect(self._on_queue_context_menu)
        self._queue_delete_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.queue_table)
        self._queue_delete_shortcut.activated.connect(self._delete_selected_session)
        left_l.addWidget(self.queue_table, 1)

        queue_actions = QHBoxLayout()
        queue_actions.setSpacing(6)
        self.btn_delete_session = QPushButton("Cancella Camera")
        self.btn_delete_session.setEnabled(False)
        self.btn_delete_session.setToolTip(
            "Cancella definitivamente la camera selezionata dalla coda (incluse le foto) per ricominciare daccapo. Scorciatoia: tasto Canc."
        )
        self.btn_delete_session.setStyleSheet(
            "QPushButton { background: #FFF5F5; color: #B91C1C; border: 1px solid #FECACA; font-weight: 700; padding: 5px 10px; border-radius: 6px; }"
            "QPushButton:disabled { background: #F8FAFC; color: #94A3B8; border-color: #E2E8F0; }"
        )
        self.btn_delete_session.clicked.connect(self._delete_selected_session)
        queue_actions.addWidget(self.btn_delete_session)

        self.btn_purge_sessions = QPushButton("Svuota Coda")
        self.btn_purge_sessions.setEnabled(False)
        self.btn_purge_sessions.setToolTip(
            "Elimina tutte le camere visualizzate nella coda (e relative foto) dal Server per ripartire da zero."
        )
        self.btn_purge_sessions.setStyleSheet(
            "QPushButton { background: #FFFFFF; color: #991B1B; border: 1px solid #FCA5A5; font-weight: 600; padding: 5px 10px; border-radius: 6px; }"
            "QPushButton:disabled { background: #F8FAFC; color: #94A3B8; border-color: #E2E8F0; }"
        )
        self.btn_purge_sessions.clicked.connect(self._purge_visible_or_all_sessions)
        queue_actions.addWidget(self.btn_purge_sessions)
        left_l.addLayout(queue_actions)
        splitter.addWidget(left_w)

        # Colonna 2: Editor Revisione Ospiti
        center_w = QWidget()
        center_l = QVBoxLayout(center_w)
        center_l.setContentsMargins(4, 0, 4, 0)
        center_l.setSpacing(5)

        self.session_header_lbl = QLabel("Seleziona una camera dalla coda a sinistra.")
        self.session_header_lbl.setStyleSheet(
            "padding: 5px 8px; border-radius: 6px; background: #F8FAFC; border: 1px solid #CBD5E1; font-weight: 700; font-size: 12px;"
        )
        self.session_header_lbl.setWordWrap(True)
        center_l.addWidget(self.session_header_lbl)

        slot_tools = QHBoxLayout()
        slot_tools.setSpacing(6)
        self.btn_add_slot = QPushButton("+ Aggiungi Ospite")
        self.btn_add_slot.setEnabled(False)
        self.btn_add_slot.clicked.connect(self._add_guest_slot)
        self.btn_del_slot = QPushButton("Rimuovi Ospite Corrente")
        self.btn_del_slot.setEnabled(False)
        self.btn_del_slot.clicked.connect(self._remove_current_guest_slot)
        self.btn_save_slot = QPushButton("Salva Modifiche Ospite")
        self.btn_save_slot.setEnabled(False)
        self.btn_save_slot.clicked.connect(self._save_current_guest_slot)
        slot_tools.addWidget(self.btn_add_slot)
        slot_tools.addWidget(self.btn_del_slot)
        slot_tools.addStretch()
        slot_tools.addWidget(self.btn_save_slot)
        center_l.addLayout(slot_tools)

        self.guest_tabs = QTabWidget()
        self.guest_tabs.currentChanged.connect(self._sync_viewer_for_current_tab)
        center_l.addWidget(self.guest_tabs, 1)

        pms_bar = QHBoxLayout()
        pms_bar.setSpacing(6)
        self.upload_guarantee_cb = QCheckBox("Allega foto (Documenti + Carta + Modulo Firmato) su TeamSystem")
        self.upload_guarantee_cb.setChecked(True)
        pms_bar.addWidget(self.upload_guarantee_cb)

        self.btn_open_auth_form = QPushButton("Apri Modulo (Browser)")
        self.btn_open_auth_form.setEnabled(False)
        self.btn_open_auth_form.setToolTip("Apre il Modulo Autorizzazione precompilato nel browser del PC.")
        self.btn_open_auth_form.clicked.connect(self._open_auth_form_in_browser)
        pms_bar.addWidget(self.btn_open_auth_form)

        self.btn_edit_rooms = QPushButton("Camere garantite...")
        self.btn_edit_rooms.setEnabled(False)
        self.btn_edit_rooms.setToolTip(
            "Seleziona più camere coperte dalla garanzia/Modulo di questo ospite (prenotazione singola o multipla)."
        )
        self.btn_edit_rooms.clicked.connect(self._edit_guaranteed_rooms)
        pms_bar.addWidget(self.btn_edit_rooms)
        pms_bar.addStretch()

        self.btn_submit_pms = QPushButton("Invia a TeamSystem (Alloggi + Allegati)")
        self.btn_submit_pms.setEnabled(False)
        self.btn_submit_pms.setStyleSheet(
            "background: #15803D; color: #FFFFFF; font-weight: 700; padding: 6px 14px; border-radius: 6px;"
        )
        self.btn_submit_pms.clicked.connect(self._submit_current_session_to_pms)
        pms_bar.addWidget(self.btn_submit_pms)
        center_l.addLayout(pms_bar)
        splitter.addWidget(center_w)

        # Colonna 3: Anteprima Foto Affiancata Ampia
        right_w = QWidget()
        right_w.setMinimumWidth(340)
        right_l = QVBoxLayout(right_w)
        right_l.setContentsMargins(0, 0, 0, 0)
        right_l.setSpacing(5)
        right_l.addWidget(QLabel("<b>Foto Acquisite (Documenti & Garanzia)</b>"))
        self.photo_viewer = CheckinPhotoViewerWidget(
            client=self._client,
            on_delete_media=self._delete_single_media_manual,
        )
        right_l.addWidget(self.photo_viewer, 1)
        splitter.addWidget(right_w)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        splitter.setStretchFactor(2, 5)
        root.addWidget(splitter, 1)

        self._apply_responsive_window_geometry(parent)

        if autoload:
            self.refresh_all()

    def _apply_responsive_window_geometry(self, parent: Optional[QWidget] = None) -> None:
        """Adatta dimensioni, posizione e proporzioni delle 3 colonne al monitor attivo privilegiando l'ampiezza dell'anteprima documento (`_apply_responsive_window_geometry`).

        Args:
            parent (Optional[QWidget]): Eventuale finestra genitore da cui rilevare il monitor attivo.
        """
        screen = None
        if parent is not None:
            try:
                screen = parent.screen()
            except Exception:
                screen = None
        if screen is None:
            screen = QGuiApplication.primaryScreen()

        if screen is not None:
            avail = screen.availableGeometry()
            max_w = max(780, avail.width() - 28)
            max_h = max(500, avail.height() - 40)
            target_w = min(1760, max(int(avail.width() * 0.94), min(1440, max_w)), max_w)
            target_h = min(980, max(int(avail.height() * 0.90), min(820, max_h)), max_h)
            min_w = min(860, max_w)
            min_h = min(500, max_h)
            self.setMinimumSize(min_w, min_h)
            self.resize(target_w, target_h)
            x = avail.x() + max(0, (avail.width() - target_w) // 2)
            y = avail.y() + max(0, (avail.height() - target_h) // 2)
            self.move(x, y)
        else:
            target_w = 1520
            self.setMinimumSize(860, 500)
            self.resize(target_w, 860)

        # Proporzioni colonne: ~14% Coda | ~37% Form anagrafico | ~49% Anteprima Documento (massima leggibilità)
        queue_w = max(185, min(240, int(target_w * 0.14)))
        form_w = max(420, min(610, int(target_w * 0.37)))
        photo_w = max(440, target_w - queue_w - form_w - 24)
        self.main_splitter.setSizes([queue_w, form_w, photo_w])

    def _run_bg(
        self,
        key: str,
        fn: Callable[[], Any],
        on_ok: Callable[[Any], None],
        *,
        on_err: Optional[Callable[[Exception], None]] = None,
        replace_existing: bool = True,
        skip_if_running: bool = False,
    ) -> None:
        """Esegue un'operazione HTTP in background via `TaskManager` (o sincrona se `_run_async=False`) (`_run_bg`).

        Args:
            key (str): Chiave univoca del task nel `TaskManager`.
            fn (Callable[[], Any]): Callable bloccante da eseguire nel worker thread.
            on_ok (Callable[[Any], None]): Callback eseguita sul thread UI in caso di successo.
            on_err (Optional[Callable[[Exception], None]]): Callback eseguita sul thread UI in caso di eccezione.
            replace_existing (bool): Se `True`, sostituisce un task precedente con la stessa chiave.
            skip_if_running (bool): Se `True`, ignora l'invocazione se `key` è già attivo.
        """
        if not self._run_async or self._tasks is None:
            try:
                res = fn()
            except Exception as exc:
                if on_err is not None:
                    on_err(exc)
                return
            on_ok(res)
            return

        if skip_if_running and self._tasks.is_running(key):
            return

        def _dispatch(outcome: tuple[bool, Any]) -> None:
            ok, payload = outcome
            if ok:
                on_ok(payload)
            elif on_err is not None:
                on_err(payload)

        self._tasks.start(
            key,
            lambda: (True, fn()),
            on_result=_dispatch,
            error_fallback=lambda exc: (False, exc),
            replace_existing=replace_existing,
        )

    def refresh_all(self) -> None:
        """Aggiorna stato AI GPU, cataloghi lookup TeamSystem e coda sessioni senza bloccare il thread UI (`refresh_all`)."""
        if not self._run_async or self._tasks is None:
            self._load_status()
            self._load_lookups()
            self.refresh_sessions()
            return

        selected_id = self._current_session.get("id") if self._current_session else None
        status_filter = str(self.filter_status_cb.currentData() or "") or None
        only_media = self.only_media_cb.isChecked()

        def _fetch_all() -> dict[str, Any]:
            bundle: dict[str, Any] = {
                "status": None,
                "status_err": None,
                "docs": None,
                "countries": None,
                "sessions": None,
                "sessions_err": None,
            }
            try:
                bundle["status"] = self._client.get_status()
            except Exception as exc:
                bundle["status_err"] = exc
            try:
                bundle["docs"] = self._client.lookup_documents()
            except Exception:
                bundle["docs"] = None
            try:
                bundle["countries"] = self._client.lookup_countries(limit=300)
            except Exception:
                bundle["countries"] = None
            try:
                bundle["sessions"] = self._client.list_sessions(
                    status=status_filter,
                    only_with_media=only_media,
                    limit=200,
                )
            except Exception as exc:
                bundle["sessions_err"] = exc
            return bundle

        def _apply_all(bundle: dict[str, Any]) -> None:
            if bundle.get("status_err") is not None:
                self._apply_status_error(bundle["status_err"])
            elif isinstance(bundle.get("status"), dict):
                self._apply_status_payload(bundle["status"])
            self._apply_lookups_payload(bundle.get("docs"), bundle.get("countries"))
            if bundle.get("sessions_err") is not None:
                self._apply_sessions_error(bundle["sessions_err"])
            elif bundle.get("sessions") is not None:
                self._apply_sessions_list(list(bundle["sessions"]), selected_id=selected_id)

        self._run_bg("refresh_all", _fetch_all, _apply_all, replace_existing=True)

    @staticmethod
    def _is_missing_checkin_endpoint_error(exc: Exception) -> bool:
        """Verifica se l'eccezione HTTP indica che il Server in esecuzione non espone ancora le API Check-in (`_is_missing_checkin_endpoint_error`).

        Args:
            exc (Exception): Eccezione catturata da `CheckinServiceClient`.

        Returns:
            bool: `True` se il Server ha risposto `HTTP 404` sulle rotte `/api/v1/checkin/*`.
        """
        return getattr(exc, "status_code", None) == 404

    def closeEvent(self, event: Any) -> None:
        """Arresta i timer di polling live e i worker HTTP prima di chiudere la finestra Desktop (`closeEvent`).

        Args:
            event (Any): Evento Qt `QCloseEvent`.
        """
        self._ocr_poll_timer.stop()
        self._pull_poll_timer.stop()
        if self._tasks is not None:
            self._tasks.shutdown()
        if hasattr(self, "photo_viewer") and hasattr(self.photo_viewer, "shutdown_tasks"):
            self.photo_viewer.shutdown_tasks()
        super().closeEvent(event)

    def _load_status(self) -> None:
        """Aggiorna in background il badge di stato del motore Ollama GPU e il selettore live dei modelli AI sul Server (`_load_status`)."""
        self._run_bg(
            "status",
            self._client.get_status,
            self._apply_status_payload,
            on_err=self._apply_status_error,
            replace_existing=True,
        )

    def _apply_status_payload(self, st: dict[str, Any]) -> None:
        """Applica sul thread UI lo stato AI/OCR restituito dal Server (`_apply_status_payload`).

        Args:
            st (dict[str, Any]): Dizionario restituito da `GET /api/v1/checkin/status`.
        """
        self._checkin_base_url = str(st.get("checkin_url") or "").strip().rstrip("/")
        self.allow_mobile_pms_cb.blockSignals(True)
        self.allow_mobile_pms_cb.setChecked(bool(st.get("allow_mobile_direct_pms_submit", False)))
        self.allow_mobile_pms_cb.blockSignals(False)
        self._ollama_reachable = bool(st.get("ollama_reachable"))
        self._ai_model_ready = bool(self._ollama_reachable and st.get("vlm_model_available"))
        for ed in self._guest_editors.values():
            ed._ai_available = self._ai_model_ready
            if ed.btn_extract_ai is not None and not ed.is_processing():
                ed.btn_extract_ai.setEnabled(self._ai_model_ready)
        self._active_model = str(st.get("vlm_model") or "").strip()
        classic_ok = st.get("classic_ocr_available", True)
        classic_eng = str(st.get("classic_ocr_engine") or "classic:rapidocr").replace("classic:", "")
        if classic_ok:
            self.classic_ocr_label.setText(f"OCR Classico OK ({classic_eng})")
            self.classic_ocr_label.setStyleSheet(
                "padding: 4px 10px; border-radius: 10px; background: #DCFCE7; color: #166534; font-weight: 700;"
            )
        else:
            self.classic_ocr_label.setText("OCR Classico: Non disponibile")
            self.classic_ocr_label.setStyleSheet(
                "padding: 4px 10px; border-radius: 10px; background: #FEF3C7; color: #92400E; font-weight: 700;"
            )
        if st.get("timeout_seconds") is not None:
            try:
                self._active_timeout_seconds = max(15, min(300, int(round(float(st["timeout_seconds"])))))
            except (TypeError, ValueError):
                pass
        if st.get("num_ctx") is not None:
            try:
                self._active_num_ctx = max(1024, min(65536, int(st["num_ctx"])))
            except (TypeError, ValueError):
                pass
        raw_ctx_map = st.get("vlm_model_num_ctx")
        if isinstance(raw_ctx_map, dict):
            self._model_num_ctx_map = {
                str(k).strip(): max(1024, min(65536, int(v)))
                for k, v in raw_ctx_map.items()
                if str(k or "").strip()
            }
        if st.get("keep_alive") is not None:
            self._active_keep_alive = st["keep_alive"]
        self.ctx_spin.blockSignals(True)
        self.ctx_spin.setValue(self._active_num_ctx)
        self.ctx_spin.setEnabled(not self._pulling_model)
        self.ctx_spin.blockSignals(False)
        self.timeout_spin.blockSignals(True)
        self.timeout_spin.setValue(self._active_timeout_seconds)
        self.timeout_spin.setEnabled(not self._pulling_model)
        self.timeout_spin.blockSignals(False)
        avail_raw = st.get("available_models")
        installed = [str(m).strip() for m in avail_raw if str(m).strip()] if isinstance(avail_raw, list) else []
        if st.get("vlm_model_available") and self._active_model and self._active_model not in installed:
            installed.append(self._active_model)
        self._installed_models = installed

        fa_flag = "1" if st.get("ollama_flash_attention", True) else "0"
        kv_type = str(st.get("ollama_kv_cache_type") or "q8_0")
        self.gpu_status_label.setToolTip(
            f"Context window: {self._active_num_ctx} tok (azzerata ad ogni documento) · "
            f"keep_alive={self._active_keep_alive} · Flash Attention={fa_flag} · KV Cache={kv_type}"
        )
        if self._ollama_reachable and st.get("vlm_model_available"):
            self.gpu_status_label.setText(f"AI GPU OK ({self._active_model})")
            self.gpu_status_label.setStyleSheet(
                "padding: 4px 10px; border-radius: 10px; background: #DCFCE7; color: #166534; font-weight: 700;"
            )
        elif self._ollama_reachable:
            self.gpu_status_label.setText(f"Modello mancante ({self._active_model or '-'})")
            self.gpu_status_label.setStyleSheet(
                "padding: 4px 10px; border-radius: 10px; background: #FEF3C7; color: #92400E; font-weight: 700;"
            )
        else:
            self.gpu_status_label.setText("AI GPU Offline")
            self.gpu_status_label.setStyleSheet(
                "padding: 4px 10px; border-radius: 10px; background: #FEF3C7; color: #92400E; font-weight: 700;"
            )

        rec = st.get("recommended_models")
        self._populate_model_selector(
            recommended=rec if isinstance(rec, list) and rec else _DEFAULT_RECOMMENDED_VLM_MODELS,
            installed=self._installed_models,
            active=self._active_model,
        )

        pull_st = st.get("pull_status") if isinstance(st.get("pull_status"), dict) else {}
        if pull_st.get("active") or pull_st.get("running"):
            self._apply_pull_status_ui(pull_st)
            if not self._pull_poll_timer.isActive():
                self._pull_poll_timer.start()

    def _apply_status_error(self, exc: Exception) -> None:
        """Aggiorna i badge della toolbar AI in caso di errore nel recupero stato (`_apply_status_error`).

        Args:
            exc (Exception): Eccezione HTTP o di rete ricevuta.
        """
        self._ollama_reachable = False
        self._ai_model_ready = False
        self.model_combo.setEnabled(False)
        self.btn_apply_model.setEnabled(False)
        if self._is_missing_checkin_endpoint_error(exc):
            self.gpu_status_label.setText("Server da riavviare (modulo Check-in non attivo)")
        else:
            self.gpu_status_label.setText("Server non raggiungibile")
        self.gpu_status_label.setStyleSheet(
            "padding: 4px 10px; border-radius: 10px; background: #FEE2E2; color: #991B1B; font-weight: 700;"
        )

    @staticmethod
    def _is_model_installed(model_id: str, installed: list[str]) -> bool:
        """Verifica se `model_id` corrisponde a un modello già scaricato in Ollama (`_is_model_installed`).

        Args:
            model_id (str): Nome modello (es. `'qwen2.5vl:3b'`).
            installed (list[str]): Lista modelli installati restituiti dal Server.

        Returns:
            bool: `True` se il modello è già presente localmente sul Server.
        """
        target = str(model_id or "").strip().lower()
        if not target:
            return False
        for item in installed:
            cand = str(item or "").strip().lower()
            if cand == target or cand.startswith(f"{target}:") or target.startswith(f"{cand}:"):
                return True
        return False

    def _populate_model_selector(
        self,
        *,
        recommended: list[dict[str, Any]],
        installed: list[str],
        active: str,
    ) -> None:
        """Popola la combobox dei modelli AI combinando profili consigliati e modelli già presenti in Ollama (`_populate_model_selector`).

        Args:
            recommended (list[dict[str, Any]]): Catalogo modelli consigliati dal Server.
            installed (list[str]): Modelli attualmente scaricati in Ollama.
            active (str): Modello correntemente attivo in `config.json`.
        """
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        seen: set[str] = set()
        selected_idx = 0

        for item in recommended:
            mid = str(item.get("id") or "").strip()
            if not mid or mid in seen:
                continue
            seen.add(mid)
            is_inst = self._is_model_installed(mid, installed)
            lbl = str(item.get("label") or mid)
            suffix = " [Installato ✓]" if is_inst else " [Da scaricare]"
            self.model_combo.addItem(f"{lbl}{suffix}", mid)
            if mid.lower() == active.lower():
                selected_idx = self.model_combo.count() - 1

        for mid in installed:
            if mid in seen:
                continue
            seen.add(mid)
            self.model_combo.addItem(f"{mid} [Installato ✓]", mid)
            if mid.lower() == active.lower():
                selected_idx = self.model_combo.count() - 1

        if active and active not in seen:
            is_inst = self._is_model_installed(active, installed)
            suffix = " [Installato ✓]" if is_inst else " [Da scaricare]"
            self.model_combo.addItem(f"{active}{suffix}", active)
            selected_idx = self.model_combo.count() - 1

        if self.model_combo.count() > 0:
            self.model_combo.setCurrentIndex(selected_idx)
        self.model_combo.setEnabled(not self._pulling_model and self.model_combo.count() > 0)
        self.model_combo.blockSignals(False)
        self._update_apply_model_button()

    def _on_model_combo_changed(self) -> None:
        """Sincronizza la context window `ctx_spin` per il modello selezionato nella toolbar AI (`_on_model_combo_changed`)."""
        chosen = str(self.model_combo.currentData() or "").strip()
        if chosen:
            target_low = chosen.lower()
            matched_ctx = None
            for mk, mv in self._model_num_ctx_map.items():
                if mk.lower() == target_low:
                    matched_ctx = int(mv)
                    break
            if matched_ctx is not None:
                self.ctx_spin.blockSignals(True)
                self.ctx_spin.setValue(matched_ctx)
                self.ctx_spin.blockSignals(False)
        self._update_apply_model_button()

    def _update_apply_model_button(self) -> None:
        """Aggiorna etichetta e abilitazione del pulsante `Usa Modello / Scarica e Attiva` (`_update_apply_model_button`)."""
        if self._pulling_model:
            self.btn_apply_model.setEnabled(False)
            self.btn_apply_model.setText("Download in corso...")
            return
        chosen = str(self.model_combo.currentData() or "").strip()
        if not chosen:
            self.btn_apply_model.setEnabled(False)
            self.btn_apply_model.setText("Usa Modello")
            return
        is_inst = self._is_model_installed(chosen, self._installed_models)
        is_active = chosen.lower() == self._active_model.lower()
        timeout_changed = int(self.timeout_spin.value()) != int(self._active_timeout_seconds)
        ctx_changed = int(self.ctx_spin.value()) != int(self._active_num_ctx)
        if is_inst and is_active and not timeout_changed and not ctx_changed:
            self.btn_apply_model.setText("Attivo ✓")
            self.btn_apply_model.setEnabled(False)
        elif is_inst and is_active and (timeout_changed or ctx_changed):
            self.btn_apply_model.setText("Salva Parametri" if ctx_changed else "Salva Timeout")
            self.btn_apply_model.setEnabled(True)
        elif is_inst:
            self.btn_apply_model.setText("Usa Modello")
            self.btn_apply_model.setEnabled(True)
        else:
            self.btn_apply_model.setText("Scarica e Attiva")
            self.btn_apply_model.setEnabled(self._ollama_reachable)

    def _apply_or_pull_selected_model(self) -> None:
        """Attiva subito il modello AI selezionato (con `num_ctx` e timeout) se già installato oppure avvia il download streaming su Ollama in background (`_apply_or_pull_selected_model`)."""
        chosen = str(self.model_combo.currentData() or "").strip()
        if not chosen or self._pulling_model:
            return
        new_timeout = float(self.timeout_spin.value())
        new_ctx = int(self.ctx_spin.value())
        if self._is_model_installed(chosen, self._installed_models):
            def _on_switched(_res: Any) -> None:
                self._active_timeout_seconds = int(new_timeout)
                self._active_num_ctx = new_ctx
                self._model_num_ctx_map[chosen] = new_ctx
                self.model_pull_lbl.setText(
                    f"Configurazione attiva: {chosen} · ctx {new_ctx} · timeout {int(new_timeout)}s (nessun riavvio)"
                )
                self.model_pull_lbl.setStyleSheet("border: none; color: #166534; font-size: 12px; font-weight: 700;")
                self.model_pull_lbl.setVisible(True)
                self._load_status()

            self._run_bg(
                "model_apply",
                lambda: self._client.update_config(
                    vlm_model=chosen,
                    timeout_seconds=new_timeout,
                    num_ctx=new_ctx,
                ),
                _on_switched,
                on_err=lambda exc: self._show_checkin_api_warning("Errore cambio modello AI", exc),
            )
            return

        # Modello non ancora installato: salva eventuale nuovo timeout/num_ctx e avvia pull asincrono su Ollama
        need_cfg_update = (
            int(new_timeout) != int(self._active_timeout_seconds)
            or new_ctx != int(self._active_num_ctx)
        )

        def _do_pull() -> dict[str, Any]:
            if need_cfg_update:
                self._client.update_config(
                    timeout_seconds=new_timeout,
                    vlm_model_num_ctx={chosen: new_ctx},
                )
            return self._client.pull_model(chosen, set_active=True)

        def _on_pull_started(st: dict[str, Any]) -> None:
            if need_cfg_update:
                self._active_timeout_seconds = int(new_timeout)
                self._model_num_ctx_map[chosen] = new_ctx
            self._apply_pull_status_ui(st)
            if st.get("active") or st.get("running"):
                self._pull_poll_timer.start()
            elif st.get("done"):
                self._load_status()

        self._run_bg(
            "model_apply",
            _do_pull,
            _on_pull_started,
            on_err=lambda exc: self._show_checkin_api_warning("Errore download modello AI", exc),
        )

    def _show_checkin_api_warning(self, title: str, exc: Exception) -> None:
        """Mostra un avviso diagnostico chiaro distinguendo il caso `HTTP 404` (Server da riavviare) dagli altri errori (`_show_checkin_api_warning`).

        Args:
            title (str): Titolo del dialogo di avviso.
            exc (Exception): Eccezione catturata dal client HTTP.
        """
        if self._is_missing_checkin_endpoint_error(exc):
            QMessageBox.warning(
                self,
                "Server PaoloSoft da riavviare",
                "Il Server attualmente in esecuzione non ha ancora caricato questo endpoint Check-in (HTTP 404).\n\n"
                "Esegui 'Ferma-Server.bat' e poi 'Avvia-Server.bat' nella cartella del Server e riprova.\n\n"
                f"Dettaglio tecnico:\n{exc}",
            )
            return
        QMessageBox.warning(self, title, str(exc))

    def _apply_pull_status_ui(self, st: dict[str, Any]) -> None:
        """Aggiorna la barra di avanzamento download modello AI nella toolbar superiore (`_apply_pull_status_ui`).

        Args:
            st (dict[str, Any]): Dizionario di stato restituito da `/api/v1/checkin/models/pull*`.
        """
        running = bool(st.get("active") or st.get("running"))
        self._pulling_model = running
        model_name = str(st.get("model") or "").strip()
        pct = max(0, min(100, int(st.get("percent") or 0)))
        status_txt = str(st.get("status") or "download").strip()
        completed_b = int(st.get("completed_bytes") or 0)
        total_b = int(st.get("total_bytes") or 0)

        self.model_combo.setEnabled(not running)
        self._update_apply_model_button()

        if running:
            self.model_pull_bar.setVisible(True)
            self.model_pull_bar.setValue(pct)
            size_part = (
                f" ({_format_bytes_mb(completed_b)} / {_format_bytes_mb(total_b)})"
                if total_b > 0
                else ""
            )
            self.model_pull_lbl.setText(f"Scaricamento {model_name}: {pct}%{size_part} · {status_txt}")
            self.model_pull_lbl.setStyleSheet("border: none; color: #1D4ED8; font-size: 12px; font-weight: 700;")
            self.model_pull_lbl.setVisible(True)
        else:
            self.model_pull_bar.setVisible(False)
            if st.get("done") and not st.get("error"):
                self.model_pull_lbl.setText(f"Modello '{model_name}' scaricato e attivato!")
                self.model_pull_lbl.setStyleSheet("border: none; color: #166534; font-size: 12px; font-weight: 700;")
                self.model_pull_lbl.setVisible(True)

    def _poll_model_pull_status(self) -> None:
        """Interroga periodicamente in background lo stato del download modello AI su Ollama finché non termina (`_poll_model_pull_status`)."""
        def _apply_pull(st: dict[str, Any]) -> None:
            self._apply_pull_status_ui(st)
            if not (st.get("active") or st.get("running")):
                self._pull_poll_timer.stop()
                if st.get("error"):
                    QMessageBox.warning(self, "Errore download modello AI", str(st["error"]))
                self._load_status()

        self._run_bg(
            "pull_poll",
            self._client.get_pull_status,
            _apply_pull,
            skip_if_running=True,
            replace_existing=False,
        )

    def _apply_lookups_payload(
        self,
        docs: Any,
        countries: Any,
        parking_map: Optional[dict[str, str]] = None,
    ) -> None:
        """Aggiorna le cache locali di tipi documento, paesi TeamSystem e mappatura veicoli (`_apply_lookups_payload`).

        Args:
            docs (Any): Elenco tipi documento o `None`.
            countries (Any): Elenco stati o `None`.
            parking_map (Optional[dict[str, str]]): Mappatura veicoli -> articoli POS letta dal Server.
        """
        if docs:
            self._doc_types = list(docs)
        if countries:
            self._countries = list(countries)
        if parking_map is not None:
            self._parking_mapping = dict(parking_map)
            if self._current_session is not None and hasattr(self, "session_header_lbl"):
                cur_text = self.session_header_lbl.text()
                if " | Auto:" not in cur_text:
                    self._load_session_into_editor(self._current_session)

    def _load_lookups(self) -> None:
        """Carica in background i cataloghi Paesi, Tipi Documento e mappatura veicoli dal Server (`_load_lookups`)."""
        def _fetch() -> tuple[Any, Any, Optional[dict[str, str]]]:
            """Scarica cataloghi anagrafici e mappatura veicoli in background (`_fetch`).

            Returns:
                tuple[Any, Any, Optional[dict[str, str]]]: Tupla `(docs, countries, parking_map)`.
            """
            docs = None
            countries = None
            parking_map: Optional[dict[str, str]] = None
            try:
                docs = self._client.lookup_documents()
            except Exception:
                pass
            try:
                countries = self._client.lookup_countries(limit=300)
            except Exception:
                pass
            try:
                getter = getattr(self._client, "get_parking_mapping", None)
                if callable(getter):
                    parking_map = dict(getter() or {})
            except Exception:
                pass
            try:
                from api_sdk.remote_catalogs import CatalogHttpCache

                CatalogHttpCache.get_pos_catalog(force_refresh=False, allow_browser_refresh=False)
            except Exception:
                pass
            return docs, countries, parking_map

        self._run_bg(
            "lookups",
            _fetch,
            lambda triple: self._apply_lookups_payload(triple[0], triple[1], triple[2]),
            skip_if_running=True,
            replace_existing=False,
        )

    @staticmethod
    def _build_queue_pms_status_item(sess: dict[str, Any]) -> QTableWidgetItem:
        """Costruisce la cella `Inserito nel PMS` della coda laterale con colore e stato chiari (`_build_queue_pms_status_item`).

        Args:
            sess (dict[str, Any]): Dizionario sessione check-in restituito dal Server.

        Returns:
            QTableWidgetItem: Elemento tabella formattato con l'esito di inserimento nel PMS.
        """
        st_code = str(sess.get("status") or "").upper()
        guests = sess.get("guests") or []
        any_proc = any(str(g.get("ocr_status") or "").upper() == "PROCESSING" for g in guests)

        if st_code == SESSION_STATUS_SYNCED_TO_PMS:
            text, fg, bg, bold = "✓ Inserito nel PMS", "#166534", "#DCFCE7", True
        elif st_code == "SYNCING":
            text, fg, bg, bold = "Invio nel PMS...", "#1D4ED8", "#DBEAFE", True
        elif st_code == SESSION_STATUS_ERROR:
            text, fg, bg, bold = "✗ Errore PMS", "#991B1B", "#FEE2E2", True
        elif any_proc:
            text, fg, bg, bold = "Non inserito (OCR...)", "#1D4ED8", "#EFF6FF", False
        else:
            text, fg, bg, bold = "Non inserito", "#92400E", "#FEF3C7", False

        if sess.get("has_auth_form_signed"):
            text = f"{text} · Modulo ✓"

        lease = sess.get("active_lease")
        if isinstance(lease, dict):
            dev_lbl = str(lease.get("device_label") or "iPad")
            if lease.get("mode") == "GUEST_SIGNING":
                text = f"{text} | ✍️ In firma: {dev_lbl}"
            else:
                text = f"{text} | 📱 {dev_lbl}"

        item = QTableWidgetItem(text)
        item.setForeground(QBrush(QColor(fg)))
        item.setBackground(QBrush(QColor(bg)))
        if bold:
            font = QFont(item.font())
            font.setBold(True)
            item.setFont(font)
        return item

    def refresh_sessions(self) -> None:
        """Ricarica in background la tabella Coda Check-in Mobile applicando i filtri correnti (`refresh_sessions`)."""
        selected_id = self._current_session.get("id") if self._current_session else None
        status_filter = str(self.filter_status_cb.currentData() or "") or None
        only_media = self.only_media_cb.isChecked()
        self._run_bg(
            "sessions",
            lambda: self._client.list_sessions(
                status=status_filter,
                only_with_media=only_media,
                limit=200,
            ),
            lambda sessions: self._apply_sessions_list(list(sessions), selected_id=selected_id),
            on_err=self._apply_sessions_error,
            replace_existing=True,
        )

    def _apply_sessions_error(self, exc: Exception) -> None:
        """Mostra il messaggio di errore sul caricamento della coda sessioni (`_apply_sessions_error`).

        Args:
            exc (Exception): Eccezione HTTP o di rete catturata.
        """
        if self._is_missing_checkin_endpoint_error(exc):
            QMessageBox.warning(
                self,
                "Modulo Check-in non attivo sul Server",
                "Il Server PaoloSoft attualmente in esecuzione non ha ancora caricato gli endpoint "
                "del Check-in da Smartphone (HTTP 404).\n\n"
                "Aggiorna o riavvia il Server (es. 'Ferma-Server.bat' + 'Avvia-Server.bat' oppure "
                "'Aggiorna-Server.bat') e riprova.\n\n"
                f"Dettaglio tecnico:\n{exc}",
            )
        else:
            QMessageBox.warning(self, "Errore caricamento coda", f"Impossibile caricare le sessioni:\n{exc}")

    def _apply_sessions_list(self, sessions: list[dict[str, Any]], *, selected_id: Optional[str]) -> None:
        """Popola la tabella coda sinistra con le sessioni ricevute dal Server (`_apply_sessions_list`).

        Args:
            sessions (list[dict[str, Any]]): Elenco sessioni check-in dal Server.
            selected_id (Optional[str]): Eventuale sessione da mantenere selezionata.
        """
        self._sessions = list(sessions)
        self.queue_table.blockSignals(True)
        self.queue_table.setRowCount(len(self._sessions))
        row_to_select = -1
        for idx, s in enumerate(self._sessions):
            room_item = QTableWidgetItem(str(s.get("room_number") or "N/A"))
            room_item.setData(Qt.ItemDataRole.UserRole, s.get("id"))
            room_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            room_font = QFont(room_item.font())
            room_font.setBold(True)
            room_item.setFont(room_font)
            self.queue_table.setItem(idx, 0, room_item)
            self.queue_table.setItem(idx, 1, self._build_queue_pms_status_item(s))
            if selected_id and s.get("id") == selected_id:
                row_to_select = idx
        self.queue_table.blockSignals(False)

        self.btn_purge_sessions.setEnabled(bool(self._sessions))

        if row_to_select >= 0:
            self.queue_table.selectRow(row_to_select)
            self._load_session_into_editor(self._sessions[row_to_select])
        elif self._sessions:
            self.queue_table.selectRow(0)
            self._load_session_into_editor(self._sessions[0])
        else:
            self._clear_editor()

    def _on_queue_selection_changed(self) -> None:
        """Carica in background la sessione selezionata nella tabella di sinistra dentro l'editor centrale (`_on_queue_selection_changed`)."""
        row = self.queue_table.currentRow()
        if row < 0 or row >= len(self._sessions):
            self._pending_session_id = None
            self._clear_editor()
            return
        cached_sess = self._sessions[row]
        sid = str(cached_sess.get("id") or "")
        self._pending_session_id = sid

        def _on_loaded(fresh: dict[str, Any]) -> None:
            if self._pending_session_id != sid:
                return
            for idx, s in enumerate(self._sessions):
                if str(s.get("id") or "") == sid:
                    self._sessions[idx] = fresh
                    break
            self._load_session_into_editor(fresh)

        def _on_failed(_exc: Exception) -> None:
            if self._pending_session_id != sid:
                return
            self._load_session_into_editor(cached_sess)

        def _fetch_session_with_pms(session_id: str = sid) -> dict[str, Any]:
            """Recupera la sessione attivando la sincronizzazione anagrafiche PMS con fallback compatibile (`_fetch_session_with_pms`).

            Args:
                session_id (str): UUID della sessione selezionata.

            Returns:
                dict[str, Any]: Sessione aggiornata.
            """
            try:
                return self._client.get_session(session_id, sync_pms_guests=True)
            except TypeError:
                return self._client.get_session(session_id)

        self._run_bg(
            "load_session",
            _fetch_session_with_pms,
            _on_loaded,
            on_err=_on_failed,
            replace_existing=True,
        )

    def _clear_editor(self) -> None:
        """Ripulisce l'editor centrale e il visualizzatore quando non vi è alcuna sessione selezionata (`_clear_editor`)."""
        self._ocr_poll_timer.stop()
        self._current_session = None
        self._guest_editors.clear()
        self.guest_tabs.clear()
        self.session_header_lbl.setText("Nessuna sessione selezionata.")
        self.btn_add_slot.setEnabled(False)
        self.btn_del_slot.setEnabled(False)
        self.btn_save_slot.setEnabled(False)
        self.btn_submit_pms.setEnabled(False)
        self.upload_guarantee_cb.setEnabled(False)
        self.btn_open_auth_form.setEnabled(False)
        self.btn_edit_rooms.setEnabled(False)
        self.btn_delete_session.setEnabled(False)
        self.photo_viewer.set_media_items([])

    def _load_session_into_editor(self, sess: dict[str, Any]) -> None:
        """Popola le tab `Ospite 1..N` e il visualizzatore foto con la sessione corrente, bloccando eventuali slot in elaborazione OCR (`_load_session_into_editor`).

        Args:
            sess (dict[str, Any]): DTO completo della sessione.
        """
        prev_tab_idx = max(0, self.guest_tabs.currentIndex())
        # Se il dialogo era stato aperto prima del login PMS, ricarica i cataloghi reali (con UUID TeamSystem)
        if not self._countries or not any(str(dt.get("id") or "").strip() for dt in self._doc_types):
            self._load_lookups()
        self._current_session = sess
        st_lbl = _SESSION_STATUS_LABELS.get(str(sess.get("status") or ""), str(sess.get("status") or ""))
        guests = list(sess.get("guests") or [])
        any_proc = any(str(g.get("ocr_status") or "").upper() == "PROCESSING" for g in guests)
        ocr_note = " | OCR AI IN CORSO..." if any_proc else ""
        stay_warn = str(sess.get("stay_nights_warning") or "").strip()
        stay_part = f"\n⚠ {stay_warn}" if stay_warn else ""
        err_part = f"\nErrore: {sess['last_error']}" if sess.get("last_error") else ""
        g_meta = sess.get("guarantee_meta") if isinstance(sess.get("guarantee_meta"), dict) else {}
        af_lbl = "Firmato ✓" if sess.get("has_auth_form_signed") else "Non firmato"
        g_mode = str(g_meta.get("guarantee_mode") or "").upper()
        if g_mode == "CASH_DEPOSIT" and g_meta.get("deposit_amount"):
            g_lbl = f"Contanti € {g_meta['deposit_amount']}"
        elif g_meta.get("card_last4"):
            g_lbl = f"Carta ****{g_meta['card_last4']}"
        elif g_mode == "NONE":
            g_lbl = "Solo Privacy"
        else:
            g_lbl = "Carta/Foto"
        car_lbl = self._format_car_option_preview(sess)
        sel_rooms = [str(r).strip() for r in (g_meta.get("selected_rooms") or []) if str(r).strip()]
        rooms_lbl = ""
        if len(sel_rooms) > 1 or "Tutto il Gruppo" in sel_rooms:
            rooms_lbl = f" | Camere garantite: {', '.join(sel_rooms)}"
        cov_room = str(g_meta.get("covered_by_room") or "").strip()
        cov_lbl = f" | ✓ Garanzia coperta da Cam. {cov_room}" if cov_room else ""
        lease = sess.get("active_lease")
        lease_lbl = ""
        if isinstance(lease, dict):
            dev_lbl = str(lease.get("device_label") or "iPad")
            if lease.get("mode") == "GUEST_SIGNING":
                lease_lbl = f" | ✍️ In firma su {dev_lbl}"
            else:
                lease_lbl = f" | 📱 In uso su {dev_lbl}"
        self.session_header_lbl.setText(
            f"Camera {sess.get('room_number') or 'Non assegnata'} ({sess.get('room_type_label') or '-'}) — "
            f"{sess.get('main_guest_name') or ''} | Pren. {sess.get('pms_reservation_code') or '-'} | "
            f"{sess.get('arrival_date') or ''} → {sess.get('departure_date') or ''} | Stato: {st_lbl}{ocr_note}{lease_lbl}\n"
            f"Modulo: {af_lbl} | Garanzia: {g_lbl}{car_lbl}{rooms_lbl}{cov_lbl}{stay_part}{err_part}"
        )
        self.btn_edit_rooms.setText(
            f"Camere garantite ({len(sel_rooms)})..." if len(sel_rooms) > 1 else "Camere garantite..."
        )

        self.guest_tabs.blockSignals(True)
        self.guest_tabs.clear()
        self._guest_editors.clear()

        for g in guests:
            slot_idx = int(g.get("slot_index") or 1)
            editor = GuestSlotEditorWidget(
                guest=g,
                countries=self._countries,
                doc_types=self._doc_types,
                client=self._client,
                on_minor_toggle=self._on_minor_toggle_changed,
                on_copy_from_guarantor=self._on_copy_from_guarantor_clicked,
                on_retry_ocr=self._retry_slot_ocr,
                on_confirm_and_save=self._save_current_guest_slot,
                is_group_reservation=bool(sess.get("is_group_reservation")),
                ai_available=self._ai_model_ready,
            )
            self._guest_editors[slot_idx] = editor
            d = g.get("data") or {}
            short_name = f"{d.get('last_name') or ''}".strip()
            ocr_st = str(g.get("ocr_status") or "").upper()
            if ocr_st == "PROCESSING":
                tab_title = f"Ospite {slot_idx} (OCR...)"
            elif ocr_st == "FAILED":
                tab_title = f"Ospite {slot_idx} (Errore OCR)"
            elif short_name:
                tab_title = f"Ospite {slot_idx} ({short_name})"
            else:
                tab_title = f"Ospite {slot_idx}"
            self.guest_tabs.addTab(editor, tab_title)

        if self.guest_tabs.count() > 0:
            self.guest_tabs.setCurrentIndex(min(prev_tab_idx, self.guest_tabs.count() - 1))
        self.guest_tabs.blockSignals(False)

        self._sync_viewer_for_current_tab()
        self._update_action_buttons_for_ocr_state()
        self._ensure_ocr_polling()

    def _update_action_buttons_for_ocr_state(self) -> None:
        """Abilita o blocca tutti i pulsanti di modifica e invio PMS in base allo stato OCR live della sessione (`_update_action_buttons_for_ocr_state`)."""
        if not self._current_session:
            self.btn_add_slot.setEnabled(False)
            self.btn_del_slot.setEnabled(False)
            self.btn_save_slot.setEnabled(False)
            self.btn_submit_pms.setEnabled(False)
            self.upload_guarantee_cb.setEnabled(False)
            self.btn_open_auth_form.setEnabled(False)
            self.btn_edit_rooms.setEnabled(False)
            self.btn_delete_session.setEnabled(False)
            return

        self.btn_delete_session.setEnabled(True)
        self.btn_open_auth_form.setEnabled(True)
        self.btn_edit_rooms.setEnabled(True)

        guests = list(self._current_session.get("guests") or [])
        any_proc = any(str(g.get("ocr_status") or "").upper() == "PROCESSING" for g in guests)
        cur_widget = self.guest_tabs.currentWidget()
        cur_proc = isinstance(cur_widget, GuestSlotEditorWidget) and cur_widget.is_processing()

        lock_tip = "Estrazione OCR AI in corso su almeno uno slot: puoi comunque inviare gli ospiti già pronti." if any_proc else ""
        cur_tip = "Estrazione OCR AI in corso per questo ospite: attendere il completamento per modificarlo." if cur_proc else ""

        self.btn_add_slot.setEnabled(True)
        self.btn_add_slot.setToolTip("")
        self.btn_del_slot.setEnabled(len(guests) > 1 and not cur_proc)
        self.btn_del_slot.setToolTip(cur_tip)
        self.btn_save_slot.setEnabled(len(guests) > 0 and not cur_proc)
        self.btn_save_slot.setToolTip(cur_tip)
        # L'OCR in corso NON blocca mai l'invio a TeamSystem degli ospiti già pronti
        self.btn_submit_pms.setEnabled(len(guests) > 0)
        self.btn_submit_pms.setToolTip(lock_tip)
        self.upload_guarantee_cb.setEnabled(True)

    def _ensure_ocr_polling(self) -> None:
        """Avvia o arresta il polling live (1.5s) in base alla presenza di slot in stato `PROCESSING` (`_ensure_ocr_polling`)."""
        guests = list((self._current_session or {}).get("guests") or [])
        any_proc = any(str(g.get("ocr_status") or "").upper() == "PROCESSING" for g in guests)
        if any_proc:
            if not self._ocr_poll_timer.isActive():
                self._ocr_poll_timer.start()
        else:
            self._ocr_poll_timer.stop()

    def _poll_active_session_ocr(self) -> None:
        """Interroga il Server in background per aggiornare la barra di avanzamento OCR e sbloccare automaticamente il form al termine (`_poll_active_session_ocr`)."""
        if not self._current_session:
            self._ocr_poll_timer.stop()
            return
        sid = str(self._current_session.get("id") or "")
        if not sid:
            self._ocr_poll_timer.stop()
            return

        prev_statuses = {
            int(g.get("slot_index") or 0): str(g.get("ocr_status") or "").upper()
            for g in (self._current_session.get("guests") or [])
        }

        def _apply_fresh(fresh: dict[str, Any]) -> None:
            if not self._current_session or str(self._current_session.get("id") or "") != sid:
                return
            for idx, s in enumerate(self._sessions):
                if s.get("id") == sid:
                    self._sessions[idx] = fresh
                    if idx < self.queue_table.rowCount():
                        self.queue_table.setItem(idx, 1, self._build_queue_pms_status_item(fresh))
                    break

            fresh_statuses = {
                int(g.get("slot_index") or 0): str(g.get("ocr_status") or "").upper()
                for g in (fresh.get("guests") or [])
            }
            if fresh_statuses == prev_statuses:
                self._current_session = fresh
                for g in fresh.get("guests") or []:
                    sidx = int(g.get("slot_index") or 0)
                    ed = self._guest_editors.get(sidx)
                    if ed is not None:
                        ed.update_ocr_progress(g)
                self._update_action_buttons_for_ocr_state()
                self._ensure_ocr_polling()
                return

            self._load_session_into_editor(fresh)

        self._run_bg(
            "ocr_poll",
            lambda session_id=sid: self._client.get_session(session_id),
            _apply_fresh,
            skip_if_running=True,
            replace_existing=False,
        )

    def _retry_slot_ocr(self, slot_index: int, ocr_mode: str = "classic") -> None:
        """Riavvia in background l'estrazione OCR (`classic` senza LLM oppure `ai` via Ollama) sulle foto già caricate per lo slot indicato (`_retry_slot_ocr`).

        Args:
            slot_index (int): Indice 1-based dello slot ospite.
            ocr_mode (str): Modalità richiesta (`'classic'` oppure `'ai'`).
        """
        if not self._current_session:
            return
        sid = str(self._current_session["id"])
        self._run_bg(
            "retry_ocr",
            lambda: self._client.retry_guest_ocr(sid, slot_index, ocr_mode=ocr_mode),
            self._load_session_into_editor,
            on_err=lambda exc: self._show_checkin_api_warning("Errore riavvio OCR", exc),
        )

    def _sync_viewer_for_current_tab(self) -> None:
        """Aggiorna le foto visibili nel pannello destro dando priorità allo slot ospite attivo + garanzia camera (`_sync_viewer_for_current_tab`)."""
        if not self._current_session:
            self.photo_viewer.set_media_items([])
            return
        cur_widget = self.guest_tabs.currentWidget()
        cur_slot = cur_widget.slot_index if isinstance(cur_widget, GuestSlotEditorWidget) else 1

        ordered_media: list[dict[str, Any]] = []
        seen_keys: set[tuple[Any, str]] = set()
        seen_ids: set[str] = set()

        def _append_unique(raw_media: dict[str, Any], slot_idx: Optional[int] = None) -> None:
            """Accoda un elemento media al visualizzatore deduplicando per ID e coppia `(slot, ruolo)` (`_append_unique`).

            Args:
                raw_media (dict[str, Any]): Metadati media ricevuti dal Server.
                slot_idx (Optional[int]): Eventuale indice 1-based dello slot ospite.
            """
            mid = str(raw_media.get("id") or "")
            role = str(raw_media.get("media_role") or "")
            role_key = (slot_idx, role)
            if (mid and mid in seen_ids) or role_key in seen_keys:
                return
            if mid:
                seen_ids.add(mid)
            seen_keys.add(role_key)
            item = dict(raw_media)
            if slot_idx is not None:
                item["slot_index"] = slot_idx
            ordered_media.append(item)

        # Prima le foto dello slot corrente
        for g in self._current_session.get("guests") or []:
            if int(g.get("slot_index") or 0) == cur_slot:
                for m in g.get("media") or []:
                    _append_unique(m, cur_slot)
        # Poi il Modulo Autorizzazione firmato e le foto garanzia della camera
        for m in self._current_session.get("auth_form_media") or []:
            _append_unique(m, None)
        for m in self._current_session.get("guarantee_media") or []:
            _append_unique(m, None)
        # Infine eventuali foto degli altri slot
        for g in self._current_session.get("guests") or []:
            sidx = int(g.get("slot_index") or 0)
            if sidx != cur_slot:
                for m in g.get("media") or []:
                    _append_unique(m, sidx)

        self.photo_viewer.set_media_items(ordered_media)
        self._update_action_buttons_for_ocr_state()

    def _on_minor_toggle_changed(self, slot_index: int, is_minor: bool) -> None:
        """Applica sul Server in background il toggle `Familiare / Membro gruppo senza documento` aggiornando automaticamente `Ospite 1` (`_on_minor_toggle_changed`).

        Args:
            slot_index (int): Indice 1-based dello slot ospite.
            is_minor (bool): Nuovo stato dello switch senza documento.
        """
        if not self._current_session:
            return
        sid = self._current_session["id"]
        is_group = bool(self._current_session.get("is_group_reservation"))
        member_type = GUEST_TYPE_GROUP_MEMBER if is_group else GUEST_TYPE_FAMILY
        self._run_bg(
            "patch_guest",
            lambda: self._client.patch_guest_slot(
                sid,
                slot_index,
                is_minor_without_document=is_minor,
                without_document=is_minor,
                without_document_member_type=member_type,
                copy_from_guarantor=is_minor,
            ),
            self._load_session_into_editor,
            on_err=lambda exc: QMessageBox.warning(self, "Errore cambio tipo ospite", str(exc)),
        )

    def _on_copy_from_guarantor_clicked(self, slot_index: int) -> None:
        """Copia sul Server in background Cognome, Cittadinanza e Residenza da Ospite 1 nello slot corrente (`_on_copy_from_guarantor_clicked`).

        Args:
            slot_index (int): Indice 1-based dello slot destinatario.
        """
        if not self._current_session:
            return
        sid = self._current_session["id"]
        self._run_bg(
            "patch_guest",
            lambda: self._client.patch_guest_slot(
                sid,
                slot_index,
                copy_from_guarantor=True,
            ),
            self._load_session_into_editor,
            on_err=lambda exc: QMessageBox.warning(self, "Errore copia da Ospite 1", str(exc)),
        )

    def _save_current_guest_slot(self) -> bool:
        """Salva sul Server (in background se `_run_async=True`) le modifiche correnti della tab ospite attiva (`_save_current_guest_slot`).

        Returns:
            bool: `True` se il salvataggio è riuscito (o avviato in background), `False` se bloccato/fallito.
        """
        if not self._current_session:
            return False
        widget = self.guest_tabs.currentWidget()
        if not isinstance(widget, GuestSlotEditorWidget) or widget.is_processing():
            return False
        sid = self._current_session["id"]
        slot_index = widget.slot_index
        gt, data = widget.collect_payload()

        if not self._run_async or self._tasks is None:
            try:
                updated = self._client.patch_guest_slot(
                    sid,
                    slot_index,
                    guest_type=gt,
                    data=data,
                )
                self._load_session_into_editor(updated)
                return True
            except Exception as exc:
                QMessageBox.warning(self, "Errore salvataggio ospite", str(exc))
                return False

        self.btn_save_slot.setEnabled(False)

        def _on_saved(updated: dict[str, Any]) -> None:
            self._load_session_into_editor(updated)

        def _on_save_err(exc: Exception) -> None:
            self._update_action_buttons_for_ocr_state()
            QMessageBox.warning(self, "Errore salvataggio ospite", str(exc))

        self._run_bg(
            "save_slot",
            lambda: self._client.patch_guest_slot(sid, slot_index, guest_type=gt, data=data),
            _on_saved,
            on_err=_on_save_err,
        )
        return True

    def _add_guest_slot(self) -> None:
        """Aggiunge uno slot ospite alla camera corrente in background (`_add_guest_slot`)."""
        if not self._current_session:
            return
        sid = self._current_session["id"]

        def _on_added(updated: dict[str, Any]) -> None:
            self._load_session_into_editor(updated)
            self.guest_tabs.setCurrentIndex(self.guest_tabs.count() - 1)

        self._run_bg(
            "guest_slot_mutation",
            lambda: self._client.add_guest_slot(sid),
            _on_added,
            on_err=lambda exc: QMessageBox.warning(self, "Errore aggiunta ospite", str(exc)),
        )

    def _remove_current_guest_slot(self) -> None:
        """Rimuove lo slot ospite correntemente visualizzato previa conferma in background (`_remove_current_guest_slot`)."""
        if not self._current_session:
            return
        widget = self.guest_tabs.currentWidget()
        if not isinstance(widget, GuestSlotEditorWidget) or widget.is_processing():
            return
        ans = QMessageBox.question(
            self,
            "Rimuovi Ospite",
            f"Rimuovere Ospite {widget.slot_index} da questa camera?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        sid = self._current_session["id"]
        slot_index = widget.slot_index
        self._run_bg(
            "guest_slot_mutation",
            lambda: self._client.delete_guest_slot(sid, slot_index),
            self._load_session_into_editor,
            on_err=lambda exc: QMessageBox.warning(self, "Errore rimozione ospite", str(exc)),
        )

    def _ensure_parking_mapping_loaded_async(self) -> None:
        """Scarica in background la mappatura veicoli -> articoli POS senza bloccare il thread Qt (`_ensure_parking_mapping_loaded_async`)."""
        def _fetch() -> dict[str, str]:
            """Esegue la chiamata HTTP `/api/v1/checkin/parking-mapping` (`_fetch`).

            Returns:
                dict[str, str]: Mappatura veicoli restituita dal Server.
            """
            getter = getattr(self._client, "get_parking_mapping", None)
            return dict(getter() or {}) if callable(getter) else {}

        self._run_bg(
            "parking_mapping",
            _fetch,
            lambda mapping: setattr(self, "_parking_mapping", dict(mapping or {})),
            skip_if_running=True,
            replace_existing=False,
        )

    def _get_parking_mapping_safe(self) -> dict[str, str]:
        """Recupera in modo fail-open e memorizza in cache la mappatura veicoli -> articoli POS (`_get_parking_mapping_safe`).

        Returns:
            dict[str, str]: Mappa `{vehicle_type: pms_product_id}` oppure dizionario vuoto.
        """
        if self._parking_mapping is None:
            if not self._run_async:
                try:
                    getter = getattr(self._client, "get_parking_mapping", None)
                    self._parking_mapping = dict(getter() or {}) if callable(getter) else {}
                except Exception:
                    self._parking_mapping = {}
            else:
                self._ensure_parking_mapping_loaded_async()
                return {}
        return self._parking_mapping

    def _get_pos_catalog_safe(self) -> Any:
        """Legge in modo fail-open la cache del catalogo POS TeamSystem senza eseguire HTTP sul thread Qt (`_get_pos_catalog_safe`).

        Returns:
            Any: Oggetto `PmsPosCatalog` oppure `None` se non ancora in cache.
        """
        try:
            from api_sdk.remote_catalogs import CatalogHttpCache

            if not self._run_async:
                return CatalogHttpCache.get_pos_catalog(force_refresh=False, allow_browser_refresh=False)
            return getattr(CatalogHttpCache, "_pos_catalog", None)
        except Exception:
            return None

    def _format_car_option_preview(self, sess: dict[str, Any]) -> str:
        """Costruisce l'etichetta sintetica di riepilogo dell'eventuale addebito veicolo nel header sessione (`_format_car_option_preview`).

        Args:
            sess (dict[str, Any]): Dizionario completo della sessione check-in aperta.

        Returns:
            str: Stringa formattata pronta per l'header oppure `''`.
        """
        g_meta = sess.get("guarantee_meta") if isinstance(sess.get("guarantee_meta"), dict) else {}
        raw_car = str(g_meta.get("car_option") or "").strip()
        mapping = self._get_parking_mapping_safe()
        has_any_mapping = any(bool(str(v or "").strip()) for v in mapping.values())

        if not raw_car:
            return " | Auto: Non specificata ⚠️" if has_any_mapping else ""

        lowered = re.sub(r"\s+", " ", raw_car.lower())
        if lowered in ("no auto", "no", "nessuna", "nessuna auto", "0", "0 auto"):
            return " | Auto: No Auto"

        match = re.match(r"^\s*(?:(\d+)\s*)?(auto|van|bus|moto)\b", raw_car, re.IGNORECASE)
        if not match:
            return f" | Auto: {raw_car}"

        cnt = int(match.group(1)) if match.group(1) else 1
        if cnt <= 0:
            return " | Auto: No Auto"
        v_type = match.group(2).lower()
        prod_id = str(mapping.get(v_type) or "").strip()
        catalog = self._get_pos_catalog_safe()
        prod = None
        if prod_id and catalog is not None:
            for cand in getattr(catalog, "products", ()) or ():
                if (
                    str(getattr(cand, "id", "") or "").strip() == prod_id
                    and bool(getattr(cand, "active", True))
                    and float(getattr(cand, "unit_price_eur", 0.0) or 0.0) > 0.0
                ):
                    prod = cand
                    break
        if prod is None:
            return f" | Auto: {raw_car} (non mappato ⚠️)" if has_any_mapping else f" | Auto: {raw_car}"

        nights = 1
        try:
            arr_d = date.fromisoformat(str(sess.get("arrival_date") or "").strip()[:10])
            dep_d = date.fromisoformat(str(sess.get("departure_date") or "").strip()[:10])
            nights = max(1, (dep_d - arr_d).days)
        except Exception:
            nights = 1
        unit_p = float(getattr(prod, "unit_price_eur", 0.0) or 0.0)
        qty = cnt * nights
        tot_p = round(qty * unit_p, 2)
        nights_lbl = "notte" if nights == 1 else "notti"
        unit_str = f"{unit_p:.2f}".replace(".", ",")
        tot_str = f"{tot_p:.2f}".replace(".", ",")
        if cnt == 1:
            return f" | Auto: {raw_car} ({nights} {nights_lbl} × € {unit_str} = € {tot_str})"
        return f" | Auto: {raw_car} ({qty} unità × € {unit_str} = € {tot_str})"

    def _prompt_parking_confirmation(
        self,
        exc: CheckinParkingConfirmationRequiredError,
    ) -> Optional[tuple[Optional[str], bool]]:
        """Mostra un prompt rapido all'operatore per confermare veicolo o saltare l'addebito parcheggio (`_prompt_parking_confirmation`).

        Args:
            exc (CheckinParkingConfirmationRequiredError): Eccezione `PS-CHK-011` restituita dal Server.

        Returns:
            Optional[tuple[Optional[str], bool]]: `(car_option_override, skip_parking_charge)` oppure `None` se annullato.
        """
        dlg = QDialog(self)
        dlg.setWindowTitle("Conferma Veicolo & Parcheggio")
        dlg.setMinimumWidth(440)
        lay = QVBoxLayout(dlg)
        lay.setSpacing(10)

        msg_lbl = QLabel(str(exc.message or exc))
        msg_lbl.setWordWrap(True)
        msg_lbl.setStyleSheet("font-size: 12px; color: #0F172A;")
        lay.addWidget(msg_lbl)

        details = dict(getattr(exc, "details", None) or {})
        reason = str(details.get("reason") or "")
        nights = int(details.get("nights") or 1)
        nights_lbl = "notte" if nights == 1 else "notti"
        info_lbl = QLabel(
            f"Soggiorno: <b>{nights} {nights_lbl}</b> · "
            "Scegli l'opzione veicolo corretta oppure prosegui senza addebito parcheggio sul conto PMS."
        )
        info_lbl.setWordWrap(True)
        info_lbl.setStyleSheet("font-size: 11px; color: #475569;")
        lay.addWidget(info_lbl)

        combo = QComboBox()
        for choice in ("No Auto", "1 Auto", "2 Auto", "3 Auto", "1 Van", "1 Bus", "1 Moto"):
            combo.addItem(choice, choice)
        cur_raw = str(details.get("car_option") or "").strip()
        if cur_raw:
            idx = combo.findData(cur_raw)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        elif reason == "CAR_OPTION_EMPTY":
            idx_one = combo.findData("1 Auto")
            if idx_one >= 0:
                combo.setCurrentIndex(idx_one)

        form = QFormLayout()
        form.addRow("Veicolo ospite:", combo)
        lay.addLayout(form)

        outcome: dict[str, Any] = {"result": None}
        btns = QHBoxLayout()
        btn_cancel = QPushButton("Annulla")
        btn_skip = QPushButton("Invia senza addebito parcheggio")
        btn_confirm = QPushButton("Conferma e Invia")
        btn_confirm.setStyleSheet("background: #15803D; color: #FFFFFF; font-weight: 700; padding: 6px 12px;")

        def _accept_choice() -> None:
            """Conferma la scelta del veicolo e chiude il dialogo (`_accept_choice`)."""
            outcome["result"] = (str(combo.currentData() or combo.currentText()).strip(), False)
            dlg.accept()

        def _accept_skip() -> None:
            """Conferma l'invio saltando l'addebito parcheggio (`_accept_skip`)."""
            outcome["result"] = (None, True)
            dlg.accept()

        btn_cancel.clicked.connect(dlg.reject)
        btn_skip.clicked.connect(_accept_skip)
        btn_confirm.clicked.connect(_accept_choice)
        btns.addWidget(btn_cancel)
        btns.addStretch()
        btns.addWidget(btn_skip)
        btns.addWidget(btn_confirm)
        lay.addLayout(btns)

        if dlg.exec() == int(QDialog.DialogCode.Accepted):
            return outcome["result"]
        return None

    def _submit_current_session_to_pms(self) -> None:
        """Avvia il flusso di invio della sessione check-in a TeamSystem (`_submit_current_session_to_pms`)."""
        self._submit_session_to_pms()

    def _submit_session_to_pms(
        self,
        *,
        car_option_override: Optional[str] = None,
        skip_parking_charge: bool = False,
    ) -> None:
        """Salva tutti gli slot pronti e invia ospiti, foto e eventuale addebito parcheggio a TeamSystem (`_submit_session_to_pms`).

        Args:
            car_option_override (Optional[str]): Eventuale opzione veicolo scelta dal prompt (`PS-CHK-011`).
            skip_parking_charge (bool): Se `True`, prosegue senza addebito parcheggio.
        """
        if not self._current_session:
            return
        if car_option_override is None and not skip_parking_charge:
            processing_slots = [idx for idx, ed in sorted(self._guest_editors.items()) if ed.is_processing()]
            if processing_slots:
                lbls = ", ".join(f"Ospite {i}" for i in processing_slots)
                ans_proc = QMessageBox.question(
                    self,
                    "OCR ancora in corso",
                    f"Estrazione OCR ancora in esecuzione sul Server per: {lbls}.\n\n"
                    "Vuoi inviare subito a TeamSystem gli ospiti già pronti (e le foto acquisite)?\n"
                    "L'OCR continuerà in background e potrai reinviare la camera al termine.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if ans_proc != QMessageBox.StandardButton.Yes:
                    return

            sorted_slots = sorted(self._guest_editors.keys())
            total_slots = len(sorted_slots)
            compiled_indices = [
                idx
                for idx in sorted_slots
                if self._guest_editors[idx].last_name_ed.text().strip()
                or self._guest_editors[idx].first_name_ed.text().strip()
                or self._guest_editors[idx].doc_number_ed.text().strip()
                or self._guest_editors[idx].minor_cb.isChecked()
            ]
            empty_indices = [idx for idx in sorted_slots if idx not in compiled_indices]
            if 0 < len(compiled_indices) < total_slots:
                compiled_lbl = ", ".join(f"Ospite {idx}" for idx in compiled_indices)
                empty_lbl = ", ".join(f"Ospite {idx}" for idx in empty_indices)
                existing_pms_count = max(
                    int(self._current_session.get("registered_guests_pms") or 0),
                    len(list(self._current_session.get("existing_pms_guest_ids") or [])),
                )
                pms_note = (
                    f"Su TeamSystem risulta già registrato/i {existing_pms_count} ospite/i: "
                    "non verrà sovrascritto e i nuovi ospiti verranno aggiunti in coda.\n\n"
                    if existing_pms_count > 0
                    else "Eventuali ospiti già inseriti direttamente su TeamSystem verranno preservati "
                    "senza sovrascriverli.\n\n"
                )
                ans = QMessageBox.question(
                    self,
                    "Invio parziale ospiti",
                    f"Hai compilato {len(compiled_indices)} ospite/i su {total_slots} "
                    f"({compiled_lbl}; vuoti: {empty_lbl}).\n\n"
                    f"{pms_note}"
                    "Vuoi inviare ora a TeamSystem gli ospiti già compilati?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.Yes,
                )
                if ans != QMessageBox.StandardButton.Yes:
                    return

        sid = self._current_session["id"]
        slot_snapshots: list[tuple[int, str, dict[str, Any]]] = []
        for slot_idx in sorted(self._guest_editors.keys()):
            editor = self._guest_editors[slot_idx]
            if editor.is_processing():
                continue
            gt, data = editor.collect_payload()
            slot_snapshots.append((slot_idx, gt, data))

        self.btn_submit_pms.setEnabled(False)
        self.btn_submit_pms.setText("Invio a TeamSystem in corso...")
        upload_photos = self.upload_guarantee_cb.isChecked()

        def _do_save_and_submit() -> dict[str, Any]:
            """Salva le modifiche anagrafiche e invia la sessione al PMS (`_do_save_and_submit`).

            Returns:
                dict[str, Any]: Dizionario con esito stage (`'save'`, `'ok'`, `'submit'`).
            """
            for slot_idx, gt, data in slot_snapshots:
                try:
                    self._client.patch_guest_slot(sid, slot_idx, guest_type=gt, data=data)
                except Exception as exc:
                    return {"stage": "save", "slot_idx": slot_idx, "error": exc}
            try:
                kwargs: dict[str, Any] = {
                    "upload_guarantee": upload_photos,
                    "upload_documents": upload_photos,
                    "upload_auth_form": upload_photos,
                }
                if car_option_override is not None:
                    kwargs["car_option_override"] = car_option_override
                if skip_parking_charge:
                    kwargs["skip_parking_charge"] = True
                res = self._client.submit_to_pms(sid, **kwargs)
                updated = res.get("session") or self._client.get_session(sid)
                return {"stage": "ok", "res": res, "updated": updated}
            except Exception as exc:
                return {"stage": "submit", "error": exc}

        def _on_submit_done(outcome: dict[str, Any]) -> None:
            """Gestisce il risultato dell'invio PMS includendo eventuale prompt `PS-CHK-011` (`_on_submit_done`).

            Args:
                outcome (dict[str, Any]): Risultato restituito dal worker asincrono.
            """
            self.btn_submit_pms.setText("Invia a TeamSystem (Alloggi + Allegati)")
            stage = outcome.get("stage")
            if stage == "save":
                self._update_action_buttons_for_ocr_state()
                QMessageBox.warning(
                    self,
                    f"Errore salvataggio Ospite {outcome.get('slot_idx')}",
                    str(outcome.get("error")),
                )
                return
            if stage == "ok":
                res = outcome.get("res") or {}
                updated = outcome.get("updated")
                if updated is not None:
                    self._load_session_into_editor(updated)
                self.refresh_sessions()
                att = res.get("attachments") or {}
                pk_info = res.get("parking_charge")
                pk_line = ""
                if isinstance(pk_info, dict):
                    pk_st = str(pk_info.get("status") or "")
                    if pk_st == "INSERTED":
                        pk_line = (
                            f"\nParcheggio PMS: Inserito — {pk_info.get('description')} "
                            f"({pk_info.get('quantity')}× € {float(pk_info.get('unit_price_eur') or 0.0):.2f} "
                            f"= € {float(pk_info.get('total_eur') or 0.0):.2f})."
                        )
                    elif pk_st == "SKIPPED_DUPLICATE":
                        pk_line = (
                            f"\nParcheggio PMS: Già presente sul conto PMS "
                            f"({pk_info.get('description') or 'Parcheggio'})."
                        )
                    elif pk_st == "ERROR":
                        pk_line = f"\nParcheggio PMS: Errore — {pk_info.get('message')}"
                QMessageBox.information(
                    self,
                    "Inviato a TeamSystem",
                    f"{res.get('message') or 'Ospiti registrati nel tab Alloggi.'}\n"
                    f"Allegati caricati (Documenti + Carta + Modulo): {att.get('uploaded', 0)} (già presenti: {att.get('skipped', 0)})."
                    f"{pk_line}\n\n"
                    "Promemoria: il check-in finale su TeamSystem resta manuale in reception.",
                )
                self._update_action_buttons_for_ocr_state()
                return

            exc = outcome.get("error")
            if isinstance(exc, CheckinParkingConfirmationRequiredError):
                self._update_action_buttons_for_ocr_state()
                prompt_res = self._prompt_parking_confirmation(exc)
                if prompt_res is not None:
                    chosen_car, do_skip = prompt_res
                    self._submit_session_to_pms(
                        car_option_override=chosen_car,
                        skip_parking_charge=do_skip,
                    )
                return

            err_text = str(exc)
            exc_details = getattr(exc, "details", None)
            extra_errors = exc_details.get("errors") if isinstance(exc_details, dict) else None
            if isinstance(extra_errors, list) and extra_errors:
                missing_lines = [str(e) for e in extra_errors if str(e) and str(e) not in err_text]
                if missing_lines:
                    err_text = f"{err_text}\n\nDettaglio campi:\n" + "\n".join(f"• {line}" for line in missing_lines)
            QMessageBox.critical(self, "Errore invio a TeamSystem", err_text)
            self.refresh_sessions()
            self._update_action_buttons_for_ocr_state()

        self._run_bg(
            "submit_pms",
            _do_save_and_submit,
            _on_submit_done,
            on_err=lambda exc: _on_submit_done({"stage": "submit", "error": exc}),
        )

    def _delete_single_media_manual(self, media_id: str) -> None:
        """Elimina manualmente dal Server in background una singola foto previa conferma dell'operatore (`_delete_single_media_manual`).

        Args:
            media_id (str): UUID del file immagine da eliminare.
        """
        ans = QMessageBox.question(
            self,
            "Elimina foto",
            "Eliminare definitivamente questa foto dal Server?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return

        def _on_deleted(_res: Any) -> None:
            self.photo_viewer.clear_cache(media_id)
            self.refresh_sessions()

        self._run_bg(
            "delete_media",
            lambda: self._client.delete_media_manual(media_id),
            _on_deleted,
            on_err=lambda exc: QMessageBox.warning(self, "Errore eliminazione foto", str(exc)),
        )

    def _on_allow_mobile_pms_toggled(self, checked: bool) -> None:
        """Abilita o disabilita sul Server in background l'invio diretto a TeamSystem da iPad/Smartphone (`_on_allow_mobile_pms_toggled`).

        Args:
            checked (bool): Nuovo stato della checkbox.
        """
        val = bool(checked)

        def _on_err(exc: Exception) -> None:
            self.allow_mobile_pms_cb.blockSignals(True)
            self.allow_mobile_pms_cb.setChecked(not val)
            self.allow_mobile_pms_cb.blockSignals(False)
            self._show_checkin_api_warning("Errore aggiornamento impostazione iPad", exc)

        self._run_bg(
            "toggle_mobile_pms",
            lambda: self._client.update_config(allow_mobile_direct_pms_submit=val),
            lambda _res: None,
            on_err=_on_err,
        )

    def _open_auth_form_in_browser(self) -> None:
        """Apre il Modulo Autorizzazione precompilato della sessione corrente nel browser predefinito (`_open_auth_form_in_browser`)."""
        if not self._current_session:
            return
        sid = str(self._current_session.get("id") or "").strip()
        if not sid:
            return
        base = self._checkin_base_url or "http://127.0.0.1:27400/checkin"
        QDesktopServices.openUrl(QUrl(f"{base}/modulo?session_id={sid}"))

    def _edit_guaranteed_rooms(self) -> None:
        """Apre il selettore multi-camera garantita per associare più camere alla garanzia corrente (`_edit_guaranteed_rooms`)."""
        if not self._current_session:
            return
        sess = self._current_session
        sid = str(sess.get("id") or "").strip()
        if not sid:
            return
        g_meta = sess.get("guarantee_meta") if isinstance(sess.get("guarantee_meta"), dict) else {}
        cur_room = str(sess.get("room_number") or "").strip()
        cur_selected = list(g_meta.get("selected_rooms") or ([] if not cur_room or cur_room == "Non assegnata" else [cur_room]))

        def _open_picker(prefill_data: dict[str, Any]) -> None:
            pf = prefill_data or {}
            dlg = MultiRoomGuaranteeDialog(
                current_room=cur_room,
                selected_rooms=list(pf.get("selected_rooms") or cur_selected),
                reservation_rooms=list(pf.get("reservation_rooms") or pf.get("available_rooms") or []),
                arrival_rooms=list(pf.get("arrival_rooms") or []),
                hotel_rooms=list(pf.get("hotel_rooms") or AUTH_FORM_HOTEL_ROOMS),
                parent=self,
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            chosen = dlg.get_selected_rooms()
            self._run_bg(
                "save_guaranteed_rooms",
                lambda rooms=chosen: self._client.update_guarantee_meta(sid, {"selected_rooms": rooms}),
                lambda res: (
                    self._load_session_into_editor(res.get("session"))
                    if isinstance(res, dict) and isinstance(res.get("session"), dict)
                    else self.refresh_sessions()
                ),
                on_err=lambda exc: self._show_checkin_api_warning("Errore salvataggio camere garantite", exc),
            )

        self._run_bg(
            "load_prefill_rooms",
            lambda session_id=sid: self._client.get_auth_form_prefill(session_id),
            lambda pf: _open_picker(pf if isinstance(pf, dict) else {}),
            on_err=lambda _exc: _open_picker({}),
            replace_existing=True,
        )

    def open_pairing_dialog(self) -> None:
        """Apre il dialogo di pairing QR Code 1-click per smartphone (`open_pairing_dialog`)."""
        SmartphonePairingDialog(client=self._client, parent=self).exec()
        self._load_status()

    def open_media_purge_dialog(self) -> None:
        """Apre il pannello di gestione e pulizia manuale delle foto archiviate sul Server (`open_media_purge_dialog`)."""
        cur_id = self._current_session.get("id") if self._current_session else None
        cur_room = str(self._current_session.get("room_number") or "") if self._current_session else ""
        dlg = ManualMediaPurgeDialog(
            client=self._client,
            sessions=self._sessions,
            current_session_id=cur_id,
            current_room_label=cur_room,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.photo_viewer.clear_cache()
            self.refresh_sessions()

    def _on_queue_context_menu(self, pos: Any) -> None:
        """Mostra il menu contestuale tasto destro sulla coda laterale per cancellare rapidamente una camera (`_on_queue_context_menu`).

        Args:
            pos (Any): Posizione `QPoint` del clic rispetto alla viewport della tabella.
        """
        idx = self.queue_table.indexAt(pos)
        if not idx.isValid():
            return
        self.queue_table.selectRow(idx.row())
        menu = QMenu(self)
        act_del = menu.addAction("Cancella camera dalla coda...")
        chosen = menu.exec(self.queue_table.viewport().mapToGlobal(pos))
        if chosen == act_del:
            self._delete_selected_session()

    def _delete_selected_session(self) -> None:
        """Elimina definitivamente la sessione check-in attualmente selezionata (e relative foto) previa conferma (`_delete_selected_session`)."""
        if not self._current_session:
            return
        sid = str(self._current_session.get("id") or "").strip()
        if not sid:
            return
        room_lbl = str(self._current_session.get("room_number") or "N/A")
        guest_lbl = str(self._current_session.get("main_guest_name") or "").strip()
        media_cnt = int(self._current_session.get("active_media_count") or 0)
        desc = f"Camera {room_lbl}" + (f" ({guest_lbl})" if guest_lbl else "")
        lease = self._current_session.get("active_lease")
        signing_warn = ""
        if isinstance(lease, dict) and lease.get("mode") == "GUEST_SIGNING":
            dev_lbl = str(lease.get("device_label") or "un iPad")
            signing_warn = f"\n\n⚠ ATTENZIONE: l'ospite sta attualmente firmando il Modulo su {dev_lbl}!"
        ans = QMessageBox.question(
            self,
            "Elimina sessione check-in",
            f"Vuoi eliminare definitivamente la sessione di {desc} "
            f"(incluse {media_cnt} foto salvate sul Server) per ricominciare daccapo?\n\n"
            f"Eventuali dati già inviati a TeamSystem non verranno modificati.{signing_warn}",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._ocr_poll_timer.stop()

        def _on_deleted(_res: Any) -> None:
            self.photo_viewer.clear_cache()
            self._current_session = None
            self.refresh_sessions()

        self._run_bg(
            "delete_session",
            lambda: self._client.delete_session(sid),
            _on_deleted,
            on_err=lambda exc: self._show_checkin_api_warning("Errore eliminazione sessione", exc),
        )

    def _purge_visible_or_all_sessions(self) -> None:
        """Elimina tutte le sessioni visualizzate (o l'intera coda) e le relative foto in background per ripartire da zero (`_purge_visible_or_all_sessions`)."""
        if not self._sessions:
            return
        is_filtered = bool(str(self.filter_status_cb.currentData() or "")) or self.only_media_cb.isChecked()
        count = len(self._sessions)
        scope_desc = (
            f"le {count} sessioni attualmente filtrate"
            if is_filtered
            else f"TUTTE le {count} sessioni in coda"
        )
        ans = QMessageBox.question(
            self,
            "Svuota coda check-in",
            f"Vuoi eliminare definitivamente {scope_desc} e tutte le relative foto dal Server "
            "per ricominciare daccapo?\n\n"
            "L'operazione non può essere annullata (i dati già salvati su TeamSystem restano intatti).",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._ocr_poll_timer.stop()
        filtered_ids = [str(s["id"]) for s in self._sessions if s.get("id")]

        def _do_purge() -> dict[str, Any]:
            if is_filtered:
                return self._client.purge_sessions(session_ids=filtered_ids)
            return self._client.purge_sessions(delete_all=True)

        def _on_purged(res: dict[str, Any]) -> None:
            self.photo_viewer.clear_cache()
            self._current_session = None
            self.refresh_sessions()
            QMessageBox.information(
                self,
                "Coda svuotata",
                f"Eliminate {res.get('deleted_sessions', 0)} sessioni e "
                f"{res.get('deleted_files', 0)} foto "
                f"({_format_bytes_mb(int(res.get('freed_bytes') or 0))}).",
            )

        self._run_bg(
            "purge_sessions",
            _do_purge,
            _on_purged,
            on_err=lambda exc: self._show_checkin_api_warning("Errore svuotamento coda", exc),
        )
