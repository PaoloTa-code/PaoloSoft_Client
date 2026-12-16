"""Pannello Impostazioni dedicato alla configurazione AI / OCR locale (Ollama GPU) (`ui/settings/checkin_ai_widget.py`).

Consente di configurare a caldo dal Thin Client Desktop tutti i parametri di accelerazione LLM/prefill
sul Server PaoloSoft: modello VLM attivo, context window (`num_ctx`) memorizzata per singolo modello,
permanenza VRAM (`keep_alive`, default `-1`), risoluzione massima immagini VLM, `OLLAMA_FLASH_ATTENTION=1`,
quantizzazione KV Cache (`q8_0`/`f16`/`q4_0`), `OLLAMA_NUM_PARALLEL`, `OLLAMA_MAX_LOADED_MODELS`,
avvio automatico + pre-caricamento VRAM allo startup del Server e riavvio guidato di Ollama locale.
"""
from __future__ import annotations

from typing import Any, Optional

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from core.paths import resource_path
from core.service_ports import CheckinServicePort, get_checkin_service_client
from ui.shell.async_runner import BackgroundTask, stop_background_task
from .theme import (
    SETTINGS_SECTION_META,
    SettingsInfoBanner,
    SettingsSectionCard,
    apply_status_pill_style,
    build_settings_page_shell,
    configure_responsive_combo,
    install_settings_wheel_guard,
    make_field_block,
    tinted_svg_icon,
)

_CTX_PRESETS: tuple[tuple[str, int], ...] = (
    ("2048 tok — Ultraleggero (1 foto)", 2048),
    ("3072 tok — Compatto", 3072),
    ("4096 tok — Consigliato GPU 8 GB (default)", 4096),
    ("6144 tok — Medio (fronte + retro)", 6144),
    ("8192 tok — Ampio (2 foto alta risoluzione)", 8192),
    ("12288 tok — Esteso", 12288),
    ("16384 tok — Grande", 16384),
    ("32768 tok — Molto grande", 32768),
)

_KEEP_ALIVE_PRESETS: tuple[tuple[str, int | str], ...] = (
    ("Sempre in VRAM (-1 · Consigliato, zero reload)", -1),
    ("30 minuti (30m)", "30m"),
    ("15 minuti (15m)", "15m"),
    ("5 minuti (5m · Default Ollama)", "5m"),
    ("Scarica subito dopo ogni richiesta (0)", 0),
)

_KV_CACHE_OPTIONS: tuple[tuple[str, str], ...] = (
    ("q8_0 — Consigliato (dimezza VRAM KV cache, stessa qualità)", "q8_0"),
    ("f16 — Massima precisione (consuma il doppio di VRAM)", "f16"),
    ("q4_0 — Minima VRAM (massimo contesto su GPU 8 GB)", "q4_0"),
)

_FALLBACK_RECOMMENDED_MODELS: tuple[dict[str, str], ...] = (
    {"id": "qwen3-vl:2b-instruct", "label": "qwen3-vl:2b-instruct (Ultra-veloce · ~1.9 GB)"},
    {"id": "qwen2.5vl:3b", "label": "qwen2.5vl:3b (Veloce · ~3.2 GB)"},
    {"id": "qwen3-vl:4b-instruct", "label": "qwen3-vl:4b-instruct (Bilanciato · ~3.3 GB)"},
    {"id": "qwen2.5vl:7b", "label": "qwen2.5vl:7b (Alta Precisione · ~6.0 GB · RTX 8+ GB)"},
)


class CheckinAiSettingsWidget(QWidget):
    """Widget PyQt6 per configurare Ollama VLM, context window per modello, `keep_alive` e accelerazione prefill (`CheckinAiSettingsWidget`).

    Attributes:
        _client (CheckinServicePort): Client HTTP verso il Server PaoloSoft.
        _model_num_ctx_map (dict[str, int]): Mappa `{modello: num_ctx}` caricata dal Server e aggiornata live.
        _installed_models (list[str]): Tag Ollama attualmente installati sul Server.
        _is_local_ollama (bool): `True` se Ollama gira sulla stessa macchina del Server (`127.0.0.1`/`localhost`).
        _default_num_ctx (int): Valore `num_ctx` globale di fallback per modelli senza preset specifico.
        _warmup_worker (Optional[BackgroundTask]): Worker asincrono per pre-caricamento VRAM / riavvio Ollama.
        _pull_poll_timer (QTimer): Timer di polling durante il download di un modello Ollama.
        status_badge (QLabel): Badge stato connessione Ollama GPU.
        ollama_url_edit (QLineEdit): Campo URL base HTTP del runtime Ollama.
        model_combo (QComboBox): Selettore editabile del modello VLM attivo.
        ocr_enabled_cb (QCheckBox): Abilitazione pipeline OCR automatica.
        ctx_preset_combo (QComboBox): Preset rapidi per la context window (`num_ctx`).
        num_ctx_spin (QSpinBox): Valore numerico esatto della context window (`1024..65536`) per il modello selezionato.
        keep_alive_combo (QComboBox): Selettore parametro `keep_alive` (default `-1`).
        vlm_img_dim_spin (QSpinBox): Lato lungo massimo in pixel della copia immagini inviata al VLM.
        timeout_spin (QSpinBox): Timeout massimo inferenza Ollama in secondi.
        flash_attention_cb (QCheckBox): Abilita `OLLAMA_FLASH_ATTENTION=1`.
        kv_cache_combo (QComboBox): Quantizzazione KV Cache (`OLLAMA_KV_CACHE_TYPE`).
        num_parallel_spin (QSpinBox): Slot paralleli Ollama (`OLLAMA_NUM_PARALLEL`).
        max_loaded_spin (QSpinBox): Massimo modelli simultanei in VRAM (`OLLAMA_MAX_LOADED_MODELS`).
        autostart_ollama_cb (QCheckBox): Avvia automaticamente `ollama serve` locale allo startup Server.
        warmup_startup_cb (QCheckBox): Pre-carica automaticamente il modello in VRAM allo startup Server.
        env_preview_label (QLabel): Anteprima compatta delle variabili `OLLAMA_*` calcolate.
        feedback_label (QLabel): Messaggio operativo di conferma/errore/timing.
        btn_save (QPushButton): Salva configurazione a caldo sul Server.
        btn_warmup (QPushButton): Salva e pre-carica subito il modello in VRAM.
        btn_restart_ollama (QPushButton): Salva, applica `OLLAMA_*`, riavvia Ollama locale e pre-carica in VRAM.
    """

    def __init__(
        self,
        *,
        client: Optional[CheckinServicePort] = None,
        autoload: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il pannello Impostazioni AI & OCR Ollama (`__init__`).

        Args:
            client (Optional[CheckinServicePort]): Client HTTP opzionale (utile nei test unitari).
            autoload (bool): Se `True`, carica subito stato e configurazione corrente dal Server.
            parent (Optional[QWidget]): Widget padre PyQt6.
        """
        super().__init__(parent)
        self._client: CheckinServicePort = client or get_checkin_service_client()
        self._model_num_ctx_map: dict[str, int] = {}
        self._installed_models: list[str] = []
        self._is_local_ollama: bool = True
        self._default_num_ctx: int = 4096
        self._syncing_controls: bool = False
        self._warmup_worker: Optional[BackgroundTask] = None
        self._pull_poll_timer = QTimer(self)
        self._pull_poll_timer.setInterval(1500)
        self._pull_poll_timer.timeout.connect(self._poll_pull_status)

        self._build_ui()
        if autoload:
            self.load_config()

    def _build_ui(self) -> None:
        """Costruisce il layout completo del pannello impostazioni AI/Ollama con barra azioni fissa e card (`_build_ui`)."""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        meta = SETTINGS_SECTION_META.get("checkin_ai")

        self.status_badge = QLabel("Verifica Ollama...")
        apply_status_pill_style(self.status_badge, "neutral", compact=True)

        self.btn_refresh = QPushButton("Aggiorna")
        self.btn_refresh.setObjectName("settingsGhostBtn")
        self.btn_refresh.setIcon(tinted_svg_icon(resource_path("assets/icons/refresh.svg"), "#334155", 13))
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.load_config)

        self.btn_warmup = QPushButton("Pre-carica VRAM")
        self.btn_warmup.setObjectName("settingsBlueBtn")
        self.btn_warmup.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_warmup.setToolTip(
            "Salva i parametri correnti e carica subito il modello in VRAM con num_ctx e keep_alive configurati."
        )
        self.btn_warmup.clicked.connect(lambda: self._run_warmup(restart_ollama=False))

        self.btn_restart_ollama = QPushButton("Riavvia Ollama")
        self.btn_restart_ollama.setObjectName("settingsWarningBtn")
        self.btn_restart_ollama.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_restart_ollama.setToolTip(
            "Salva, applica OLLAMA_FLASH_ATTENTION / OLLAMA_KV_CACHE_TYPE / OLLAMA_KEEP_ALIVE, "
            "riavvia il processo ollama serve locale e pre-carica il modello in VRAM."
        )
        self.btn_restart_ollama.clicked.connect(lambda: self._run_warmup(restart_ollama=True))

        self.btn_save = QPushButton("Salva AI")
        self.btn_save.setObjectName("settingsPrimaryBtn")
        self.btn_save.setIcon(tinted_svg_icon(resource_path("assets/icons/save.svg"), "#FFFFFF", 14))
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.clicked.connect(self.save_config)

        page, root, _title_lbl = build_settings_page_shell(
            "AI e OCR Locale Check-in (Ollama GPU)",
            meta.subtitle if meta else "Modello Vision locale Ollama GPU, context window, VRAM keep_alive e Flash Attention.",
            accent_color=meta.accent_color if meta else "#7C3AED",
            badge_widget=self.status_badge,
            actions=[self.btn_refresh, self.btn_warmup, self.btn_restart_ollama, self.btn_save],
            scrollable=True,
        )

        root.addWidget(
            SettingsInfoBanner(
                "Ottimizza velocità di prefill e reattività del modello Vision locale (RTX GPU). "
                "<b>La context window viene azzerata completamente tra un documento e l'altro</b> "
                "(chiamate stateless: nessun dato di un ospite resta nel contesto successivo).",
                tone="info",
            )
        )

        self._feedback_banner = SettingsInfoBanner("", tone="success")
        self._feedback_banner.setVisible(False)
        self.feedback_label = self._feedback_banner.text_lbl
        root.addWidget(self._feedback_banner)

        # Card 1: Connessione Ollama e Modello VLM
        card_model = SettingsSectionCard(
            "Runtime Ollama e Modello Vision",
            accent_color="#7C3AED",
            subtitle="Endpoint del runtime Ollama locale o LAN e modello multimodale utilizzato per l'estrazione documenti.",
        )
        model_grid = QGridLayout()
        model_grid.setHorizontalSpacing(14)
        model_grid.setVerticalSpacing(10)

        self.ollama_url_edit = QLineEdit("http://127.0.0.1:11434")
        self.ollama_url_edit.setPlaceholderText("http://127.0.0.1:11434")
        self.ollama_url_edit.textChanged.connect(self._update_env_preview)

        model_wrap = QWidget()
        model_wrap.setObjectName("settingsTransparentBox")
        model_row = QHBoxLayout(model_wrap)
        model_row.setContentsMargins(0, 0, 0, 0)
        model_row.setSpacing(6)
        self.model_combo = configure_responsive_combo(QComboBox(), min_chars=16)
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.model_combo.currentIndexChanged.connect(self._on_model_selection_changed)
        self.model_combo.editTextChanged.connect(self._on_model_text_changed)
        model_row.addWidget(self.model_combo, 1)

        self.btn_pull_model = QPushButton("Scarica Modello")
        self.btn_pull_model.setObjectName("settingsSecondaryBtn")
        self.btn_pull_model.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_pull_model.clicked.connect(self._on_pull_model_clicked)
        model_row.addWidget(self.btn_pull_model)

        model_grid.addWidget(make_field_block("URL Server Ollama", self.ollama_url_edit), 0, 0)
        model_grid.addWidget(make_field_block("Modello VLM Attivo", model_wrap), 0, 1)
        model_grid.setColumnStretch(0, 1)
        model_grid.setColumnStretch(1, 2)
        card_model.body_layout.addLayout(model_grid)

        pull_row = QHBoxLayout()
        pull_row.setSpacing(8)
        self.pull_progress = QProgressBar()
        self.pull_progress.setRange(0, 100)
        self.pull_progress.setFixedHeight(16)
        self.pull_progress.setVisible(False)
        pull_row.addWidget(self.pull_progress, 1)
        self.pull_status_lbl = QLabel("")
        self.pull_status_lbl.setStyleSheet("color: #1E40AF; font-size: 11.5px; font-weight: 600;")
        self.pull_status_lbl.setVisible(False)
        pull_row.addWidget(self.pull_status_lbl)
        card_model.body_layout.addLayout(pull_row)

        self.ocr_enabled_cb = QCheckBox("Abilita pipeline OCR / AI automatica per il Check-in da Smartphone")
        self.ocr_enabled_cb.setChecked(True)
        card_model.body_layout.addWidget(self.ocr_enabled_cb)
        root.addWidget(card_model)

        # Card 2: Context Window, keep_alive e Riduzione Prefill
        card_ctx = SettingsSectionCard(
            "Context Window (per modello), keep_alive e Prefill",
            accent_color="#0284C7",
            subtitle="La context window viene memorizzata separatamente per ogni modello; 4096–8192 tok è ottimale su GPU 8 GB.",
        )

        ctx_wrap = QWidget()
        ctx_wrap.setObjectName("settingsTransparentBox")
        ctx_row = QHBoxLayout(ctx_wrap)
        ctx_row.setContentsMargins(0, 0, 0, 0)
        ctx_row.setSpacing(8)
        self.ctx_preset_combo = configure_responsive_combo(QComboBox(), min_chars=16)
        for label, val in _CTX_PRESETS:
            self.ctx_preset_combo.addItem(label, val)
        self.ctx_preset_combo.addItem("Personalizzato...", None)
        self.ctx_preset_combo.currentIndexChanged.connect(self._on_ctx_preset_changed)
        ctx_row.addWidget(self.ctx_preset_combo, 1)

        self.num_ctx_spin = QSpinBox()
        self.num_ctx_spin.setRange(1024, 65536)
        self.num_ctx_spin.setSingleStep(512)
        self.num_ctx_spin.setSuffix(" tok")
        self.num_ctx_spin.setValue(4096)
        self.num_ctx_spin.setMinimumWidth(120)
        self.num_ctx_spin.valueChanged.connect(self._on_num_ctx_spin_changed)
        ctx_row.addWidget(self.num_ctx_spin)
        card_ctx.body_layout.addWidget(make_field_block("Context Window (num_ctx)", ctx_wrap))

        ctx_grid = QGridLayout()
        ctx_grid.setHorizontalSpacing(14)
        ctx_grid.setVerticalSpacing(10)

        self.keep_alive_combo = configure_responsive_combo(QComboBox(), min_chars=12)
        self.keep_alive_combo.setEditable(True)
        self.keep_alive_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for label, val in _KEEP_ALIVE_PRESETS:
            self.keep_alive_combo.addItem(label, val)
        self.keep_alive_combo.currentIndexChanged.connect(self._update_env_preview)
        self.keep_alive_combo.editTextChanged.connect(self._update_env_preview)

        self.vlm_img_dim_spin = QSpinBox()
        self.vlm_img_dim_spin.setRange(512, 2400)
        self.vlm_img_dim_spin.setSingleStep(128)
        self.vlm_img_dim_spin.setSuffix(" px")
        self.vlm_img_dim_spin.setValue(1280)
        self.vlm_img_dim_spin.setToolTip(
            "Ridimensiona in memoria solo la copia inviata al VLM per ridurre i vision token di prefill. "
            "Le foto originali archiviate per RapidOCR e TeamSystem restano a 1800 px."
        )

        self.timeout_spin = QSpinBox()
        self.timeout_spin.setRange(15, 300)
        self.timeout_spin.setSingleStep(15)
        self.timeout_spin.setSuffix(" s")
        self.timeout_spin.setValue(120)

        ctx_grid.addWidget(
            make_field_block("Permanenza VRAM (keep_alive)", self.keep_alive_combo),
            0,
            0,
            Qt.AlignmentFlag.AlignTop,
        )
        ctx_grid.addWidget(
            make_field_block("Lato max foto AI (prefill)", self.vlm_img_dim_spin),
            0,
            1,
            Qt.AlignmentFlag.AlignTop,
        )
        ctx_grid.addWidget(
            make_field_block("Timeout inferenza AI", self.timeout_spin),
            0,
            2,
            Qt.AlignmentFlag.AlignTop,
        )
        ctx_grid.setColumnStretch(0, 2)
        ctx_grid.setColumnStretch(1, 1)
        ctx_grid.setColumnStretch(2, 1)
        card_ctx.body_layout.addLayout(ctx_grid)

        prefill_hint = QLabel(
            "Riduce i vision token del prefill (1024–1280 px = prefill 2–3× più rapido). "
            "Le foto originali archiviate sul Server per RapidOCR e TeamSystem restano sempre ad alta risoluzione (1800 px)."
        )
        prefill_hint.setWordWrap(True)
        prefill_hint.setObjectName("settingsFieldHint")
        card_ctx.body_layout.addWidget(prefill_hint)
        root.addWidget(card_ctx)

        # Card 3: Accelerazione GPU Runtime Ollama e Avvio Server
        card_gpu = SettingsSectionCard(
            "Accelerazione GPU Runtime Ollama e Avvio Server",
            accent_color="#0F766E",
            subtitle="Parametri applicati al processo ollama serve locale (Flash Attention, KV Cache quantizzata e startup).",
        )

        self.flash_attention_cb = QCheckBox(
            "Abilita Flash Attention (OLLAMA_FLASH_ATTENTION=1) — accelera il prefill e abilita KV Cache quantizzata"
        )
        self.flash_attention_cb.setChecked(True)
        self.flash_attention_cb.toggled.connect(self._on_flash_attention_toggled)
        card_gpu.body_layout.addWidget(self.flash_attention_cb)

        gpu_grid = QGridLayout()
        gpu_grid.setHorizontalSpacing(14)
        gpu_grid.setVerticalSpacing(10)

        self.kv_cache_combo = configure_responsive_combo(QComboBox(), min_chars=14)
        for label, code in _KV_CACHE_OPTIONS:
            self.kv_cache_combo.addItem(label, code)
        self.kv_cache_combo.currentIndexChanged.connect(self._update_env_preview)

        self.num_parallel_spin = QSpinBox()
        self.num_parallel_spin.setRange(1, 4)
        self.num_parallel_spin.setValue(1)
        self.num_parallel_spin.setToolTip("Consigliato 1 su GPU 8 GB: evita duplicazione della KV cache.")
        self.num_parallel_spin.valueChanged.connect(self._update_env_preview)

        self.max_loaded_spin = QSpinBox()
        self.max_loaded_spin.setRange(1, 4)
        self.max_loaded_spin.setValue(1)
        self.max_loaded_spin.setToolTip("Consigliato 1: mantiene in VRAM solo il modello VLM attivo.")
        self.max_loaded_spin.valueChanged.connect(self._update_env_preview)

        gpu_grid.addWidget(make_field_block("KV Cache (OLLAMA_KV_CACHE_TYPE)", self.kv_cache_combo), 0, 0)
        gpu_grid.addWidget(make_field_block("Slot paralleli", self.num_parallel_spin), 0, 1)
        gpu_grid.addWidget(make_field_block("Max modelli in VRAM", self.max_loaded_spin), 0, 2)
        gpu_grid.setColumnStretch(0, 3)
        gpu_grid.setColumnStretch(1, 1)
        gpu_grid.setColumnStretch(2, 1)
        card_gpu.body_layout.addLayout(gpu_grid)

        self.autostart_ollama_cb = QCheckBox(
            "Avvia automaticamente Ollama locale all'avvio di PaoloSoft Server se spento"
        )
        self.autostart_ollama_cb.setChecked(True)
        card_gpu.body_layout.addWidget(self.autostart_ollama_cb)

        self.warmup_startup_cb = QCheckBox(
            "Pre-carica automaticamente il modello in VRAM all'avvio del Server (reattivo alla prima richiesta)"
        )
        self.warmup_startup_cb.setChecked(True)
        card_gpu.body_layout.addWidget(self.warmup_startup_cb)

        self.env_preview_label = QLabel("")
        self.env_preview_label.setWordWrap(True)
        self.env_preview_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.env_preview_label.setStyleSheet(
            "background-color: #0F172A; border: 1px solid #334155; border-radius: 6px; padding: 8px 10px; "
            "font-family: Consolas, monospace; font-size: 11px; color: #E2E8F0;"
        )
        card_gpu.body_layout.addWidget(make_field_block("Variabili ambiente runtime calcolate", self.env_preview_label))
        root.addWidget(card_gpu)
        root.addStretch(1)

        outer.addWidget(page)
        install_settings_wheel_guard(page)
        self._update_env_preview()

    def _set_feedback(self, message: str, tone: str = "info") -> None:
        """Aggiorna il banner operativo di feedback AI/Ollama (`_set_feedback`).

        Args:
            message (str): Testo di feedback da mostrare.
            tone (str): Tono semantico (`'info'`, `'success'`, `'warning'`, `'danger'`).
        """
        self.feedback_label.setText(message)
        if hasattr(self, "_feedback_banner"):
            self._feedback_banner.set_tone(tone)
            self._feedback_banner.setVisible(bool(message))

    def _selected_model_id(self) -> str:
        """Restituisce il tag modello Ollama attualmente selezionato o digitato (`_selected_model_id`).

        Returns:
            str: Tag modello pulito (es. `'qwen3-vl:4b-instruct'`).
        """
        idx = self.model_combo.currentIndex()
        txt = self.model_combo.currentText().strip()
        if idx >= 0 and self.model_combo.itemText(idx).strip() == txt:
            data = self.model_combo.itemData(idx)
            if isinstance(data, str) and data.strip():
                return data.strip()
        # Se l'utente ha modificato il testo manualmente o selezionato un tag libero
        if " [" in txt:
            return txt.split(" [", 1)[0].strip()
        return txt

    def _selected_keep_alive_value(self) -> int | str:
        """Restituisce il valore `keep_alive` selezionato o digitato pronto per il payload API (`_selected_keep_alive_value`).

        Returns:
            int | str: `-1`, `0`, secondi interi o stringa durata (es. `'30m'`).
        """
        idx = self.keep_alive_combo.currentIndex()
        txt = self.keep_alive_combo.currentText().strip()
        if idx >= 0 and self.keep_alive_combo.itemText(idx).strip() == txt:
            data = self.keep_alive_combo.itemData(idx)
            if data is not None:
                return data
        if txt in ("-1", "0"):
            return int(txt)
        if txt.lstrip("-").isdigit():
            val = int(txt)
            return -1 if val < 0 else val
        return txt or -1

    def _set_keep_alive_ui(self, raw_value: Any) -> None:
        """Sincronizza la combobox `keep_alive` col valore ricevuto dal Server (`_set_keep_alive_ui`).

        Args:
            raw_value (Any): Valore `keep_alive` (es. `-1`, `0`, `'30m'`).
        """
        norm = -1 if str(raw_value).strip() == "-1" else (0 if str(raw_value).strip() == "0" else raw_value)
        for i in range(self.keep_alive_combo.count()):
            if str(self.keep_alive_combo.itemData(i)) == str(norm):
                self.keep_alive_combo.setCurrentIndex(i)
                return
        self.keep_alive_combo.setEditText(str(norm if norm is not None else -1))

    def _sync_ctx_preset_from_spin(self, val: int) -> None:
        """Allinea `ctx_preset_combo` al valore corrente della spinbox `num_ctx_spin` (`_sync_ctx_preset_from_spin`).

        Args:
            val (int): Valore `num_ctx` selezionato.
        """
        prev = self.ctx_preset_combo.blockSignals(True)
        matched = False
        for i in range(self.ctx_preset_combo.count()):
            if self.ctx_preset_combo.itemData(i) == val:
                self.ctx_preset_combo.setCurrentIndex(i)
                matched = True
                break
        if not matched:
            self.ctx_preset_combo.setCurrentIndex(self.ctx_preset_combo.count() - 1)
        self.ctx_preset_combo.blockSignals(prev)

    def _lookup_saved_ctx_for_model(self, model_id: str) -> int:
        """Restituisce la context window memorizzata per `model_id` o il valore globale di fallback (`_lookup_saved_ctx_for_model`).

        Args:
            model_id (str): Tag modello Ollama.

        Returns:
            int: Dimensione finestra di contesto in token.
        """
        target = str(model_id or "").strip().lower()
        for k, v in self._model_num_ctx_map.items():
            if k.strip().lower() == target:
                return int(v)
        return int(self._default_num_ctx)

    def _on_model_selection_changed(self) -> None:
        """Aggiorna la context window mostrata quando l'utente cambia modello VLM (`_on_model_selection_changed`)."""
        if self._syncing_controls:
            return
        mid = self._selected_model_id()
        if not mid:
            return
        target_ctx = self._lookup_saved_ctx_for_model(mid)
        self._syncing_controls = True
        try:
            self.num_ctx_spin.setValue(target_ctx)
            self._sync_ctx_preset_from_spin(target_ctx)
        finally:
            self._syncing_controls = False
        self._update_pull_button_state()

    def _on_model_text_changed(self) -> None:
        """Aggiorna lo stato del pulsante download quando l'utente digita un tag modello personalizzato (`_on_model_text_changed`)."""
        if self._syncing_controls:
            return
        self._update_pull_button_state()

    def _on_ctx_preset_changed(self) -> None:
        """Sincronizza la spinbox `num_ctx_spin` al cambio di preset rapido (`_on_ctx_preset_changed`)."""
        if self._syncing_controls:
            return
        val = self.ctx_preset_combo.currentData()
        if isinstance(val, int):
            self._syncing_controls = True
            try:
                self.num_ctx_spin.setValue(val)
                mid = self._selected_model_id()
                if mid:
                    self._model_num_ctx_map[mid] = val
            finally:
                self._syncing_controls = False

    def _on_num_ctx_spin_changed(self, val: int) -> None:
        """Aggiorna la mappa per-modello e il preset rapido al cambio manuale di `num_ctx` (`_on_num_ctx_spin_changed`).

        Args:
            val (int): Nuovo valore `num_ctx` inserito nella spinbox.
        """
        if self._syncing_controls:
            return
        self._sync_ctx_preset_from_spin(int(val))
        mid = self._selected_model_id()
        if mid:
            self._model_num_ctx_map[mid] = int(val)

    def _on_flash_attention_toggled(self, checked: bool) -> None:
        """Aggiorna la compatibilità di KV Cache quando Flash Attention cambia stato (`_on_flash_attention_toggled`).

        Args:
            checked (bool): `True` se Flash Attention è abilitato.
        """
        self.kv_cache_combo.setEnabled(bool(checked))
        if not checked:
            idx_f16 = self.kv_cache_combo.findData("f16")
            if idx_f16 >= 0:
                self.kv_cache_combo.setCurrentIndex(idx_f16)
        self._update_env_preview()

    def _update_env_preview(self) -> None:
        """Aggiorna l'anteprima delle variabili ambiente `OLLAMA_*` mostrate all'operatore (`_update_env_preview`)."""
        fa_val = "1" if self.flash_attention_cb.isChecked() else "0"
        kv_val = str(self.kv_cache_combo.currentData() or "q8_0") if self.flash_attention_cb.isChecked() else "f16"
        ka_val = str(self._selected_keep_alive_value())
        np_val = str(int(self.num_parallel_spin.value()))
        ml_val = str(int(self.max_loaded_spin.value()))
        self.env_preview_label.setText(
            f"OLLAMA_FLASH_ATTENTION={fa_val}  |  OLLAMA_KV_CACHE_TYPE={kv_val}  |  "
            f"OLLAMA_KEEP_ALIVE={ka_val}  |  OLLAMA_NUM_PARALLEL={np_val}  |  "
            f"OLLAMA_MAX_LOADED_MODELS={ml_val}"
        )

    def _is_model_installed(self, model_id: str) -> bool:
        """Verifica se `model_id` risulta tra i modelli installati in Ollama (`_is_model_installed`).

        Args:
            model_id (str): Tag modello Ollama.

        Returns:
            bool: `True` se presente nella lista installata dal Server.
        """
        target = str(model_id or "").strip().lower()
        if not target:
            return False
        for item in self._installed_models:
            cand = str(item or "").strip().lower()
            if cand == target or cand == f"{target}:latest":
                return True
        return False

    def _update_pull_button_state(self) -> None:
        """Aggiorna testo ed abilitazione del pulsante `Scarica Modello` (`_update_pull_button_state`)."""
        mid = self._selected_model_id()
        if not mid:
            self.btn_pull_model.setEnabled(False)
            self.btn_pull_model.setText("Scarica Modello")
            return
        if self._is_model_installed(mid):
            self.btn_pull_model.setEnabled(False)
            self.btn_pull_model.setText("Già Installato ✓")
        else:
            self.btn_pull_model.setEnabled(True)
            self.btn_pull_model.setText("Scarica su Ollama")

    def load_config(self) -> None:
        """Carica configurazione AI/OCR e stato runtime Ollama dal Server (`load_config`)."""
        try:
            resp = self._client.get_config()
        except Exception as exc:
            self.status_badge.setText("Server / Modulo Check-in non raggiungibile")
            apply_status_pill_style(self.status_badge, "danger", compact=True)
            self._set_feedback(f"Impossibile leggere la configurazione AI dal Server: {exc}", "danger")
            return

        cfg = resp.get("config") if isinstance(resp.get("config"), dict) else {}
        reachable = bool(resp.get("ollama_reachable"))
        model_ok = bool(resp.get("vlm_model_available"))
        self._is_local_ollama = bool(resp.get("is_local_ollama", True))
        self.btn_restart_ollama.setEnabled(self._is_local_ollama)

        avail_raw = resp.get("available_models")
        self._installed_models = (
            [str(m).strip() for m in avail_raw if str(m).strip()] if isinstance(avail_raw, list) else []
        )
        recommended_raw = resp.get("recommended_models")
        recommended = (
            recommended_raw if isinstance(recommended_raw, list) and recommended_raw else list(_FALLBACK_RECOMMENDED_MODELS)
        )

        active_model = str(cfg.get("vlm_model") or "qwen2.5vl:7b").strip()
        raw_map = cfg.get("vlm_model_num_ctx")
        self._model_num_ctx_map = (
            {str(k).strip(): int(v) for k, v in raw_map.items() if str(k or "").strip()}
            if isinstance(raw_map, dict)
            else {}
        )
        self._default_num_ctx = max(1024, min(65536, int(cfg.get("num_ctx") or 4096)))

        if reachable and model_ok:
            self.status_badge.setText(f"Ollama GPU OK ({active_model})")
            apply_status_pill_style(self.status_badge, "success", compact=True)
        elif reachable:
            self.status_badge.setText(f"Ollama online · modello '{active_model}' da scaricare")
            apply_status_pill_style(self.status_badge, "warning", compact=True)
        else:
            self.status_badge.setText("Ollama non raggiungibile")
            apply_status_pill_style(self.status_badge, "warning", compact=True)

        self._syncing_controls = True
        try:
            self.ollama_url_edit.setText(str(cfg.get("ollama_base_url") or "http://127.0.0.1:11434"))
            self.ocr_enabled_cb.setChecked(bool(cfg.get("ocr_enabled", True)))
            self.timeout_spin.setValue(max(15, min(300, int(round(float(cfg.get("timeout_seconds") or 120))))))

            self.model_combo.clear()
            seen: set[str] = set()
            sel_idx = 0
            for item in recommended:
                mid = str(item.get("id") or "").strip()
                if not mid or mid in seen:
                    continue
                seen.add(mid)
                lbl = str(item.get("label") or mid)
                suffix = " [Installato ✓]" if self._is_model_installed(mid) else " [Da scaricare]"
                self.model_combo.addItem(f"{lbl}{suffix}", mid)
                if mid.lower() == active_model.lower():
                    sel_idx = self.model_combo.count() - 1
            for mid in self._installed_models:
                if mid in seen:
                    continue
                seen.add(mid)
                self.model_combo.addItem(f"{mid} [Installato ✓]", mid)
                if mid.lower() == active_model.lower():
                    sel_idx = self.model_combo.count() - 1
            if active_model and active_model not in seen:
                suffix = " [Installato ✓]" if self._is_model_installed(active_model) else " [Da scaricare]"
                self.model_combo.addItem(f"{active_model}{suffix}", active_model)
                sel_idx = self.model_combo.count() - 1
            if self.model_combo.count() > 0:
                self.model_combo.setCurrentIndex(sel_idx)

            active_ctx = self._lookup_saved_ctx_for_model(active_model)
            self.num_ctx_spin.setValue(active_ctx)
            self._sync_ctx_preset_from_spin(active_ctx)

            self._set_keep_alive_ui(cfg.get("keep_alive", -1))
            self.vlm_img_dim_spin.setValue(max(512, min(2400, int(cfg.get("vlm_max_image_dimension") or 1280))))

            fa_enabled = bool(cfg.get("ollama_flash_attention", True))
            self.flash_attention_cb.setChecked(fa_enabled)
            kv_type = str(cfg.get("ollama_kv_cache_type") or "q8_0").strip().lower()
            kv_idx = self.kv_cache_combo.findData(kv_type)
            if kv_idx >= 0:
                self.kv_cache_combo.setCurrentIndex(kv_idx)
            self.kv_cache_combo.setEnabled(fa_enabled)

            self.num_parallel_spin.setValue(max(1, min(4, int(cfg.get("ollama_num_parallel") or 1))))
            self.max_loaded_spin.setValue(max(1, min(4, int(cfg.get("ollama_max_loaded_models") or 1))))
            self.autostart_ollama_cb.setChecked(bool(cfg.get("ollama_autostart_on_startup", True)))
            self.warmup_startup_cb.setChecked(bool(cfg.get("warmup_on_startup", True)))
        finally:
            self._syncing_controls = False

        self._update_env_preview()
        self._update_pull_button_state()

        last_wu = resp.get("last_warmup_status")
        if isinstance(last_wu, dict) and last_wu.get("warmed_up"):
            self._set_feedback(
                f"Ultimo warmup VRAM riuscito: {last_wu.get('model')} · ctx {last_wu.get('num_ctx')} · "
                f"keep_alive={last_wu.get('keep_alive')} · load {last_wu.get('load_ms')} ms.",
                "success",
            )

    def _collect_update_kwargs(self) -> dict[str, Any]:
        """Raccoglie i parametri modificati nella UI nel dizionario pronto per `update_config()` (`_collect_update_kwargs`).

        Returns:
            dict[str, Any]: Argomenti keyword da inviare a `CheckinServicePort.update_config`.
        """
        chosen_model = self._selected_model_id()
        chosen_ctx = int(self.num_ctx_spin.value())
        per_model_map = dict(self._model_num_ctx_map)
        if chosen_model:
            per_model_map[chosen_model] = chosen_ctx
        return {
            "ollama_base_url": self.ollama_url_edit.text().strip() or "http://127.0.0.1:11434",
            "vlm_model": chosen_model or "qwen2.5vl:7b",
            "ocr_enabled": self.ocr_enabled_cb.isChecked(),
            "timeout_seconds": float(self.timeout_spin.value()),
            "num_ctx": chosen_ctx,
            "vlm_model_num_ctx": per_model_map,
            "keep_alive": self._selected_keep_alive_value(),
            "vlm_max_image_dimension": int(self.vlm_img_dim_spin.value()),
            "ollama_flash_attention": self.flash_attention_cb.isChecked(),
            "ollama_kv_cache_type": str(self.kv_cache_combo.currentData() or "q8_0")
            if self.flash_attention_cb.isChecked()
            else "f16",
            "ollama_num_parallel": int(self.num_parallel_spin.value()),
            "ollama_max_loaded_models": int(self.max_loaded_spin.value()),
            "ollama_autostart_on_startup": self.autostart_ollama_cb.isChecked(),
            "warmup_on_startup": self.warmup_startup_cb.isChecked(),
        }

    def save_config(self) -> bool:
        """Salva la configurazione AI/Ollama sul Server senza riavvio (`save_config`).

        Returns:
            bool: `True` se il salvataggio sul Server ha avuto successo, `False` altrimenti.
        """
        kwargs = self._collect_update_kwargs()
        try:
            res = self._client.update_config(**kwargs)
            self._default_num_ctx = int(kwargs["num_ctx"])
            self._model_num_ctx_map = dict(kwargs["vlm_model_num_ctx"])
            self._set_feedback(
                f"Impostazioni AI salvate sul Server: modello '{kwargs['vlm_model']}', "
                f"context window {kwargs['num_ctx']} tok, keep_alive={kwargs['keep_alive']}, "
                f"Flash Attention={'1' if kwargs['ollama_flash_attention'] else '0'}, "
                f"KV cache={kwargs['ollama_kv_cache_type']}.",
                "success",
            )
            if res.get("ollama_reachable") and res.get("vlm_model_available"):
                self.status_badge.setText(f"Ollama GPU OK ({kwargs['vlm_model']})")
                apply_status_pill_style(self.status_badge, "success", compact=True)
            return True
        except Exception as exc:
            self._set_feedback(f"Errore salvataggio impostazioni AI: {exc}", "danger")
            QMessageBox.warning(self, "Errore salvataggio impostazioni AI", str(exc))
            return False

    def _run_warmup(self, *, restart_ollama: bool) -> None:
        """Salva le impostazioni e lancia in background warmup VRAM / riavvio Ollama locale (`_run_warmup`).

        Args:
            restart_ollama (bool): Se `True`, riavvia `ollama serve` locale applicando le env vars prima del warmup.
        """
        if not self.save_config():
            return
        if self._warmup_worker is not None and self._warmup_worker.isRunning():
            return
        kwargs = self._collect_update_kwargs()
        self._set_action_buttons_enabled(False)
        action_txt = (
            "Riavvio Ollama locale con Flash Attention/KV Cache e pre-caricamento VRAM in corso..."
            if restart_ollama
            else f"Pre-caricamento '{kwargs['vlm_model']}' (ctx {kwargs['num_ctx']}) in VRAM in corso..."
        )
        self._set_feedback(action_txt, "info")

        def _task() -> dict[str, Any]:
            """Invoca `warmup_model()` sul Server in un thread worker (`_task`).

            Returns:
                dict[str, Any]: Esito del pre-caricamento VRAM.
            """
            return self._client.warmup_model(
                model=kwargs["vlm_model"],
                num_ctx=kwargs["num_ctx"],
                keep_alive=kwargs["keep_alive"],
                restart_ollama=restart_ollama,
                apply_runtime_env=restart_ollama,
            )

        worker = BackgroundTask(_task, parent=self)
        self._warmup_worker = worker
        worker.result_ready.connect(self._on_warmup_finished)
        worker.error.connect(self._on_warmup_error)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _set_action_buttons_enabled(self, enabled: bool) -> None:
        """Abilita o disabilita i pulsanti d'azione durante operazioni lunghe (`_set_action_buttons_enabled`).

        Args:
            enabled (bool): Stato abilitazione desiderato.
        """
        self.btn_save.setEnabled(enabled)
        self.btn_warmup.setEnabled(enabled)
        self.btn_restart_ollama.setEnabled(enabled and self._is_local_ollama)

    def _on_warmup_finished(self, res: dict[str, Any]) -> None:
        """Aggiorna la UI al completamento del warmup VRAM o riavvio Ollama (`_on_warmup_finished`).

        Args:
            res (dict[str, Any]): Risposta JSON dell'endpoint `/api/v1/checkin/models/warmup`.
        """
        self._warmup_worker = None
        self._set_action_buttons_enabled(True)
        if res.get("ok"):
            restarted_note = " (Ollama locale riavviato con nuove env)" if res.get("ollama_restarted") else ""
            self._set_feedback(
                f"Modello '{res.get('model')}' pronto in VRAM{restarted_note} · "
                f"ctx {res.get('num_ctx')} · keep_alive={res.get('keep_alive')} · "
                f"caricamento {res.get('load_ms', 0)} ms.",
                "success",
            )
            self.load_config()
        else:
            err = str(res.get("error") or "Errore sconosciuto durante warmup VRAM.")
            self._set_feedback(f"Warmup VRAM non completato: {err}", "danger")

    def _on_warmup_error(self, err_msg: str) -> None:
        """Gestisce errori del worker di warmup VRAM (`_on_warmup_error`).

        Args:
            err_msg (str): Messaggio diagnostico dell'eccezione catturata.
        """
        self._warmup_worker = None
        self._set_action_buttons_enabled(True)
        self._set_feedback(f"Errore warmup VRAM / riavvio Ollama: {err_msg}", "danger")

    def _on_pull_model_clicked(self) -> None:
        """Avvia sul Server il download del modello Ollama selezionato (`_on_pull_model_clicked`)."""
        chosen = self._selected_model_id()
        if not chosen:
            return
        try:
            st = self._client.pull_model(chosen, set_active=True)
            self._apply_pull_ui(st)
            if st.get("active") or st.get("running"):
                self._pull_poll_timer.start()
            elif st.get("done"):
                self.load_config()
        except Exception as exc:
            QMessageBox.warning(self, "Errore download modello Ollama", str(exc))

    def _poll_pull_status(self) -> None:
        """Interroga l'avanzamento del download modello Ollama in corso (`_poll_pull_status`)."""
        try:
            st = self._client.get_pull_status()
            self._apply_pull_ui(st)
            if not (st.get("active") or st.get("running")):
                self._pull_poll_timer.stop()
                self.load_config()
        except Exception:
            self._pull_poll_timer.stop()

    def _apply_pull_ui(self, st: dict[str, Any]) -> None:
        """Aggiorna progress bar ed etichetta durante il download modello (`_apply_pull_ui`).

        Args:
            st (dict[str, Any]): Dizionario stato pull restituito dal Server.
        """
        running = bool(st.get("active") or st.get("running"))
        pct = max(0, min(100, int(st.get("percent") or 0)))
        status_txt = str(st.get("status") or "download").strip()
        self.pull_progress.setVisible(running)
        self.pull_progress.setValue(pct)
        self.pull_status_lbl.setVisible(running or bool(st.get("error")))
        if running:
            self.pull_status_lbl.setText(f"Download {st.get('model')}: {pct}% ({status_txt})")
            self.btn_pull_model.setEnabled(False)
        elif st.get("error"):
            self.pull_status_lbl.setText(f"Errore download: {st.get('error')}")
            self.pull_status_lbl.setStyleSheet("color: #B91C1C; font-size: 11px; font-weight: 600;")

    def shutdown(self) -> None:
        """Arresta timer e worker asincroni alla chiusura della finestra Impostazioni (`shutdown`)."""
        self._pull_poll_timer.stop()
        if self._warmup_worker is not None:
            self._warmup_worker = stop_background_task(self._warmup_worker)
