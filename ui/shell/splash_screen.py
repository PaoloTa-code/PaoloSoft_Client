"""Finestra di avvio (`StartupSplashScreen`) con aggiornamenti GitHub, verifica Server e avanzamento in basso."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import os
import subprocess
import sys
from typing import Any, Callable, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import ServerProfile, get_active_server_profile
from core.exceptions import ServiceApiError, ServiceClientError
from core.paths import app_dir, resource_path


@dataclass
class GitUpdateCheckResult:
    """Risultato della verifica/pull aggiornamenti GitHub in fase di avvio (`GitUpdateCheckResult`).

    Attributes:
        checked (bool): Indica se la cartella `.git` è presente ed è stata interrogata.
        updated (bool): `True` se nuovi commit sono stati scaricati con fast-forward.
        deps_updated (bool): `True` se `requirements.txt` ha richiesto aggiornamento `pip`.
        skipped_reason (str): Eventuale motivo per cui l'aggiornamento è stato saltato in sicurezza.
        commit_short (str): Hash abbreviato del commit attivo dopo la verifica.
    """

    checked: bool = False
    updated: bool = False
    deps_updated: bool = False
    skipped_reason: str = ""
    commit_short: str = ""


@dataclass
class StartupOutcome:
    """Esito strutturato delle verifiche iniziali prima di aprire la finestra principale (`StartupOutcome`).

    Attributes:
        ready (bool): `True` se il Server risponde ed i dati di bootstrap sono pronti.
        error_kind (str): Codice sintetico di blocco (`'unreachable'`, `'unauthorized'`, `'incompatible'`, `'error'`).
        error_message (str): Messaggio descrittivo localizzato in italiano per l'operatore.
        server_url (str): URL del Server contattato durante l'avvio.
        update_result (GitUpdateCheckResult): Esito controllo aggiornamenti GitHub.
        compatibility (dict[str, Any]): Dati restituiti da `/api/v1/system/compatibility`.
        bootstrap (dict[str, Any]): Cataloghi e impostazioni iniziali restituiti da `/api/v1/catalogs/bootstrap`.
    """

    ready: bool = False
    error_kind: str = ""
    error_message: str = ""
    server_url: str = ""
    update_result: GitUpdateCheckResult = field(default_factory=GitUpdateCheckResult)
    compatibility: dict[str, Any] = field(default_factory=dict)
    bootstrap: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Arricchisce `error_message` con `[file:riga:carattere]` sugli esiti di avvio falliti (`__post_init__`)."""
        if not self.ready and self.error_message:
            from core.error_location import ensure_error_message_with_location

            self.error_message = ensure_error_message_with_location(
                self.error_message,
                skip_files=(__file__,),
            )


def run_github_startup_update(
    *,
    repo_dir: Optional[str] = None,
    auto_update: bool = True,
    install_deps: Optional[bool] = None,
    command_runner: Optional[Callable[..., subprocess.CompletedProcess]] = None,
    status_cb: Optional[Callable[[str], None]] = None,
) -> GitUpdateCheckResult:
    """Controlla e applica in sicurezza eventuali aggiornamenti fast-forward da GitHub (`run_github_startup_update`).

    Args:
        repo_dir (Optional[str]): Directory radice del repository Client/App (default `app_dir()`).
        auto_update (bool): Se `False`, salta il fetch/pull remoto mantenendo comunque tracciato il commit.
        install_deps (Optional[bool]): Se `True` (o `None` in cartella Client portabile), riesegue `pip install -r` al cambio hash `requirements`.
        command_runner (Optional[Callable[..., subprocess.CompletedProcess]]): Runner iniettabile per test unitari.
        status_cb (Optional[Callable[[str], None]]): Callback opzionale per aggiornare la dicitura in basso.

    Returns:
        GitUpdateCheckResult: Dettagli sull'eventuale aggiornamento applicato o saltato.
    """
    root = os.path.abspath(repo_dir or app_dir())
    git_dir = os.path.join(root, ".git")
    should_install_deps = (
        bool(install_deps)
        if install_deps is not None
        else (not os.path.isdir(os.path.join(root, "core", "db")))
    )
    if not auto_update:
        return GitUpdateCheckResult(checked=False, skipped_reason="auto_update_disabled")
    if not os.path.exists(git_dir):
        return GitUpdateCheckResult(checked=False, skipped_reason="no_git_repo")

    def _run(args: list[str], timeout: float = 12.0) -> subprocess.CompletedProcess:
        """Esegue un sottocomando senza aprire finestre console (`_run`).

        Args:
            args (list[str]): Comando ed argomenti.
            timeout (float): Timeout esecuzione in secondi.

        Returns:
            subprocess.CompletedProcess: Esito processo completato.
        """
        if command_runner is not None:
            return command_runner(args, cwd=root, timeout=timeout)
        creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        return subprocess.run(
            args,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=creationflags,
            check=False,
        )

    try:
        if status_cb:
            status_cb("Verifica stato repository GitHub...")
        st_proc = _run(["git", "status", "--porcelain"], timeout=6.0)
        if st_proc.returncode != 0:
            return GitUpdateCheckResult(checked=False, skipped_reason="git_unavailable")
        if (st_proc.stdout or "").strip():
            return GitUpdateCheckResult(checked=True, skipped_reason="dirty_worktree")

        if status_cb:
            status_cb("Ricerca aggiornamenti su GitHub...")
        fetch_proc = _run(["git", "fetch", "--quiet", "origin"], timeout=12.0)
        if fetch_proc.returncode != 0:
            return GitUpdateCheckResult(checked=True, skipped_reason="fetch_offline")

        local_sha = (_run(["git", "rev-parse", "HEAD"], timeout=5.0).stdout or "").strip()
        up_proc = _run(["git", "rev-parse", "@{u}"], timeout=5.0)
        if up_proc.returncode != 0:
            return GitUpdateCheckResult(checked=True, skipped_reason="no_upstream", commit_short=local_sha[:7])
        remote_sha = (up_proc.stdout or "").strip()
        if not remote_sha or local_sha == remote_sha:
            return GitUpdateCheckResult(checked=True, updated=False, commit_short=local_sha[:7])

        if status_cb:
            status_cb("Scaricamento aggiornamenti da GitHub...")
        pull_proc = _run(["git", "pull", "--ff-only"], timeout=20.0)
        if pull_proc.returncode != 0:
            return GitUpdateCheckResult(checked=True, skipped_reason="ff_only_rejected", commit_short=local_sha[:7])

        new_sha = (_run(["git", "rev-parse", "HEAD"], timeout=5.0).stdout or "").strip()
        deps_updated = False
        if should_install_deps:
            req_file = os.path.join(root, "requirements-client.txt")
            if not os.path.isfile(req_file):
                req_file = os.path.join(root, "requirements.txt")
            if os.path.isfile(req_file):
                with open(req_file, "rb") as fh:
                    digest = hashlib.sha256(fh.read()).hexdigest().lower()
                stamp_file = os.path.join(root, ".deps_hash")
                prev = ""
                if os.path.isfile(stamp_file):
                    with open(stamp_file, "r", encoding="utf-8") as sfh:
                        prev = sfh.read().strip().lower()
                if digest != prev:
                    if status_cb:
                        status_cb("Aggiornamento librerie Python Client...")
                    pip_proc = _run([sys.executable, "-m", "pip", "install", "-q", "-r", req_file], timeout=90.0)
                    if pip_proc.returncode == 0:
                        deps_updated = True
                        with open(stamp_file, "w", encoding="utf-8") as sfh:
                            sfh.write(digest)

        return GitUpdateCheckResult(
            checked=True,
            updated=(new_sha != local_sha),
            deps_updated=deps_updated,
            commit_short=(new_sha or local_sha)[:7],
        )
    except Exception:
        return GitUpdateCheckResult(checked=True, skipped_reason="update_error")


class StartupWorker(QThread):
    """Thread di bootstrap sequenziale che aggiorna diciture e barra della Splash Screen (`StartupWorker`).

    Signals:
        progress_changed (int, int, str): Passo corrente, totale passi e dicitura italiana di avanzamento.
        finished_outcome (object): Istanza `StartupOutcome` al termine della sequenza.
    """

    progress_changed = pyqtSignal(int, int, str)
    finished_outcome = pyqtSignal(object)

    def __init__(
        self,
        *,
        profile: Optional[ServerProfile] = None,
        client_factory: Optional[Callable[[ServerProfile], PaoloSoftApiClient]] = None,
        git_updater: Optional[Callable[..., GitUpdateCheckResult]] = None,
        check_updates: bool = True,
        require_server: bool = True,
        expected_protocol_version: int = 1,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il worker asincrono di avvio Client (`StartupWorker`).

        Args:
            profile (Optional[ServerProfile]): Profilo Server da contattare (default profilo attivo).
            client_factory (Optional[Callable[[ServerProfile], PaoloSoftApiClient]]): Factory opzionale per test SDK.
            git_updater (Optional[Callable[..., GitUpdateCheckResult]]): Funzione aggiornamento GitHub iniettabile.
            check_updates (bool): Se `True`, esegue il controllo GitHub allo step iniziale.
            require_server (bool): Se `True`, fallisce con `server_unreachable` se il Server è offline.
            expected_protocol_version (int): Versione minima di protocollo attesa sul Server.
            parent (Optional[QWidget]): Oggetto Qt genitore.
        """
        super().__init__(parent)
        self._profile = profile
        self._client_factory = client_factory or PaoloSoftApiClient.from_profile
        self._git_updater = git_updater or run_github_startup_update
        self._check_updates = bool(check_updates)
        self._require_server = bool(require_server)
        self._expected_protocol_version = int(expected_protocol_version)

    def run(self) -> None:
        """Esegue le fasi ordinate di controllo aggiornamenti, handshake Server e bootstrap cataloghi (`run`)."""
        total = 5
        profile = self._profile or get_active_server_profile()
        outcome = StartupOutcome(server_url=profile.server_url)

        self.progress_changed.emit(1, total, "Inizializzazione configurazione postazione Client...")

        if self._check_updates and profile.auto_update:
            self.progress_changed.emit(2, total, "Controllo aggiornamenti su GitHub...")
            outcome.update_result = self._git_updater(
                auto_update=True,
                status_cb=lambda msg: self.progress_changed.emit(2, total, msg),
            )
            if outcome.update_result.updated:
                self.progress_changed.emit(
                    2,
                    total,
                    f"Aggiornamento applicato ({outcome.update_result.commit_short}) — verifica Server...",
                )
        else:
            self.progress_changed.emit(2, total, "Controllo aggiornamenti saltato...")

        self.progress_changed.emit(3, total, f"Connessione al Server ({profile.server_url})...")
        api_client: Optional[PaoloSoftApiClient] = None
        try:
            api_client = self._client_factory(profile)
            api_client.check_ready(timeout=4.0)
        except ServiceClientError as exc:
            if self._require_server:
                outcome.error_kind = "unreachable"
                outcome.error_message = (
                    f"Impossibile raggiungere il Server PaoloSoft su {profile.server_url}.\n{exc}"
                )
                self.finished_outcome.emit(outcome)
                return
            outcome.ready = True
            self.finished_outcome.emit(outcome)
            return
        finally:
            if api_client is not None and outcome.error_kind:
                api_client.close()

        self.progress_changed.emit(4, total, "Verifica compatibilità protocollo e autenticazione...")
        try:
            compat = api_client.check_compatibility(timeout=5.0)
            outcome.compatibility = compat
            proto = int(compat.get("api_protocol_version") or 0)
            if proto < self._expected_protocol_version:
                from core.error_location import ensure_error_message_with_location

                outcome.error_kind = "incompatible"
                outcome.error_message = ensure_error_message_with_location(
                    f"Versione Server non compatibile (protocollo v{proto} < v{self._expected_protocol_version})."
                )
                self.finished_outcome.emit(outcome)
                return
        except ServiceApiError as exc:
            outcome.error_kind = "unauthorized" if exc.status_code == 401 else "error"
            outcome.error_message = str(exc)
            self.finished_outcome.emit(outcome)
            return
        except ServiceClientError as exc:
            outcome.error_kind = "unreachable"
            outcome.error_message = str(exc)
            self.finished_outcome.emit(outcome)
            return

        self.progress_changed.emit(5, total, "Caricamento cataloghi, lingue e impostazioni dal Server...")
        try:
            outcome.bootstrap = api_client.bootstrap()
        except ServiceClientError as exc:
            outcome.error_kind = "error"
            outcome.error_message = f"Errore durante il caricamento cataloghi dal Server: {exc}"
            self.finished_outcome.emit(outcome)
            return
        finally:
            api_client.close()

        self.progress_changed.emit(total, total, "Apertura interfaccia principale...")
        outcome.ready = True
        self.finished_outcome.emit(outcome)


class StartupSplashScreen(QWidget):
    """Splash Screen frameless di avvio Client con logo centrato e diciture di avanzamento in basso (`StartupSplashScreen`).

    Attributes:
        progress_bar (QProgressBar): Barra sottile di avanzamento posizionata nella fascia inferiore.
        status_label (QLabel): Dicitura live in italiano sullo stato corrente del caricamento.
        version_label (QLabel): Indicatore versione client in basso a destra.
    """

    def __init__(self, *, app_version: str = "6.0.0", parent: Optional[QWidget] = None) -> None:
        """Costruisce la finestra Splash Screen con layout moderno ed area di stato inferiore (`StartupSplashScreen`).

        Args:
            app_version (str): Versione visualizzata nella fascia di stato inferiore.
            parent (Optional[QWidget]): Widget genitore opzionale.
        """
        super().__init__(
            parent,
            Qt.WindowType.SplashScreen
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(540, 320)
        from ui.shell.app_icon import apply_window_app_icon, get_app_icon_png_path

        apply_window_app_icon(self)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)

        card = QFrame()
        card.setObjectName("splashCard")
        card.setStyleSheet(
            """
            #splashCard {
                background-color: qlineargradient(
                    x1:0, y1:0, x2:1, y2:1,
                    stop:0 #0f172a,
                    stop:0.6 #1e293b,
                    stop:1 #0f172a
                );
                border: 1px solid #334155;
                border-radius: 14px;
            }
            """
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 28, 28, 20)
        card_layout.setSpacing(10)

        card_layout.addStretch(1)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(14)
        brand_row.addStretch(1)

        logo_lbl = QLabel()
        icon_path = get_app_icon_png_path()
        if icon_path and os.path.isfile(icon_path):
            pix = QPixmap(icon_path).scaled(
                58,
                58,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_lbl.setPixmap(pix)
            logo_lbl.setStyleSheet("background: transparent;")
        else:
            logo_lbl.setText("🏨")
            logo_lbl.setStyleSheet("font-size: 38px; background: transparent;")
        brand_row.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel("PaoloSoft")
        title_lbl.setFont(QFont("Segoe UI", 26, QFont.Weight.Bold))
        title_lbl.setStyleSheet("color: #f8fafc; background: transparent;")
        subtitle_lbl = QLabel("Hotel Operations & Quotation Client")
        subtitle_lbl.setFont(QFont("Segoe UI", 10))
        subtitle_lbl.setStyleSheet("color: #94a3b8; background: transparent;")
        title_col.addWidget(title_lbl)
        title_col.addWidget(subtitle_lbl)
        brand_row.addLayout(title_col)
        brand_row.addStretch(1)
        card_layout.addLayout(brand_row)

        card_layout.addStretch(1)

        # Fascia inferiore richiesta dall'operatore: barra + dicitura live + versione
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 5)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setStyleSheet(
            """
            QProgressBar {
                background-color: #1e293b;
                border: none;
                border-radius: 3px;
            }
            QProgressBar::chunk {
                background-color: #38bdf8;
                border-radius: 3px;
            }
            """
        )
        card_layout.addWidget(self.progress_bar)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 4, 0, 0)
        self.status_label = QLabel("Inizializzazione PaoloSoft...")
        self.status_label.setFont(QFont("Segoe UI", 9))
        self.status_label.setStyleSheet("color: #cbd5e1; background: transparent;")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self.version_label = QLabel(f"v{app_version}")
        self.version_label.setFont(QFont("Segoe UI", 8))
        self.version_label.setStyleSheet("color: #64748b; background: transparent;")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        footer.addWidget(self.status_label, 1)
        footer.addWidget(self.version_label, 0)
        card_layout.addLayout(footer)

        outer.addWidget(card)

    def set_progress(self, step: int, total: int, message: str) -> None:
        """Aggiorna barra e dicitura nella fascia inferiore della Splash Screen (`set_progress`).

        Args:
            step (int): Passo raggiunto.
            total (int): Numero complessivo di passi.
            message (str): Dicitura descrittiva in italiano da mostrare in basso.
        """
        if total > 0:
            self.progress_bar.setRange(0, total)
            self.progress_bar.setValue(max(0, min(step, total)))
        else:
            self.progress_bar.setRange(0, 0)
        self.status_label.setText(str(message or "").strip())

    def paintEvent(self, event) -> None:
        """Gestisce il ridisegno traslucido dell'ombreggiatura esterna (`paintEvent`).

        Args:
            event: Evento Qt `QPaintEvent`.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))
        super().paintEvent(event)
