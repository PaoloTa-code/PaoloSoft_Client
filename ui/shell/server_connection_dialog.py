"""Finestra di dialogo PyQt6 per configurazione e pairing verso il Server PaoloSoft in LAN (`ServerConnectionDialog`)."""
from __future__ import annotations

import os
from typing import Any, Callable, Optional

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from api_sdk.client import PaoloSoftApiClient
from api_sdk.client_config import (
    ClientConfig,
    ServerProfile,
    import_psconnect_json,
    load_client_config,
    save_server_profile,
)
from core.exceptions import PaoloSoftRuntimeError


class ServerConnectionDialog(QDialog):
    """Dialog modale per gestire URL del Server, token DPAPI, test connessione e import `.psconnect` (`ServerConnectionDialog`).

    Attributes:
        selected_profile (Optional[ServerProfile]): Profilo salvato e attivato alla conferma.
    """

    def __init__(
        self,
        *,
        initial_error: str = "",
        client_factory: Optional[Callable[[ServerProfile], PaoloSoftApiClient]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        """Inizializza il dialog di connessione al Server PaoloSoft (`ServerConnectionDialog`).

        Args:
            initial_error (str): Eventuale messaggio diagnostico da mostrare in apertura.
            client_factory (Optional[Callable[[ServerProfile], PaoloSoftApiClient]]): Factory opzionale per test connessione iniettata nei test.
            parent (Optional[QWidget]): Finestra genitore opzionale.
        """
        super().__init__(parent)
        self.setWindowTitle(self.tr("Connessione al Server PaoloSoft"))
        from ui.shell.app_icon import apply_window_app_icon

        apply_window_app_icon(self)
        self.setMinimumWidth(520)
        self._client_factory = client_factory or PaoloSoftApiClient.from_profile
        self._config: ClientConfig = load_client_config()
        self.selected_profile: Optional[ServerProfile] = None

        self._setup_ui(initial_error=initial_error)
        self._populate_profiles()

    def _setup_ui(self, *, initial_error: str) -> None:
        """Costruisce i controlli del form connessione Server e import pairing (`_setup_ui`).

        Args:
            initial_error (str): Testo errore opzionale da evidenziare in alto.
        """
        root = QVBoxLayout(self)
        root.setSpacing(12)

        intro = QLabel(
            self.tr(
                "Configura l'indirizzo del Server PaoloSoft in rete LAN o importa il file `.psconnect` "
                "generato dalla workstation Server."
            )
        )
        intro.setWordWrap(True)
        root.addWidget(intro)

        self.error_banner = QLabel()
        self.error_banner.setWordWrap(True)
        self.error_banner.setStyleSheet(
            "background-color: #fef2f2; color: #991b1b; border: 1px solid #fecaca; "
            "border-radius: 6px; padding: 8px;"
        )
        if initial_error.strip():
            self.error_banner.setText(initial_error.strip())
            self.error_banner.setVisible(True)
        else:
            self.error_banner.setVisible(False)
        root.addWidget(self.error_banner)

        form = QFormLayout()
        form.setSpacing(8)

        self.profile_combo = QComboBox()
        self.profile_combo.currentIndexChanged.connect(self._on_profile_selected)
        form.addRow(self.tr("Profilo Salvato:"), self.profile_combo)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Es. Server Principale")
        form.addRow(self.tr("Nome Profilo:"), self.name_input)

        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("http://192.168.1.50:27400")
        form.addRow(self.tr("URL Server (:27400):"), self.url_input)

        tok_row = QHBoxLayout()
        self.token_input = QLineEdit()
        self.token_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_input.setPlaceholderText(self.tr("Token API LAN (cifrato localmente con Windows DPAPI)"))
        self.show_token_btn = QPushButton(self.tr("Mostra"))
        self.show_token_btn.setCheckable(True)
        self.show_token_btn.toggled.connect(
            lambda checked: self.token_input.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        tok_row.addWidget(self.token_input, 1)
        tok_row.addWidget(self.show_token_btn)
        form.addRow(self.tr("Token API LAN:"), tok_row)

        self.hotel_input = QLineEdit()
        self.hotel_input.setPlaceholderText("Opzionale — popolato automaticamente al test")
        form.addRow(self.tr("Struttura / Hotel:"), self.hotel_input)

        self.verify_tls_cb = QCheckBox(self.tr("Verifica certificati TLS (per connessioni HTTPS)"))
        self.verify_tls_cb.setChecked(True)
        form.addRow("", self.verify_tls_cb)

        self.auto_update_cb = QCheckBox(self.tr("Controlla aggiornamenti da GitHub allo Splash Screen"))
        self.auto_update_cb.setChecked(True)
        form.addRow("", self.auto_update_cb)

        root.addLayout(form)

        self.test_status_lbl = QLabel("")
        self.test_status_lbl.setWordWrap(True)
        root.addWidget(self.test_status_lbl)

        tools_row = QHBoxLayout()
        self.import_btn = QPushButton(self.tr("📂 Importa .psconnect..."))
        self.import_btn.clicked.connect(self._on_import_psconnect)
        self.test_btn = QPushButton(self.tr("🔌 Testa Connessione"))
        self.test_btn.clicked.connect(self._on_test_connection)
        tools_row.addWidget(self.import_btn)
        tools_row.addWidget(self.test_btn)
        tools_row.addStretch(1)
        root.addLayout(tools_row)

        actions_row = QHBoxLayout()
        actions_row.addStretch(1)
        self.cancel_btn = QPushButton(self.tr("Annulla"))
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn = QPushButton(self.tr("💾 Salva e Connetti"))
        self.save_btn.setDefault(True)
        self.save_btn.setStyleSheet(
            "background-color: #0284c7; color: white; font-weight: bold; padding: 6px 14px; border-radius: 4px;"
        )
        self.save_btn.clicked.connect(self._on_save_and_accept)
        actions_row.addWidget(self.cancel_btn)
        actions_row.addWidget(self.save_btn)
        root.addLayout(actions_row)

    def _populate_profiles(self) -> None:
        """Popola la combobox con i profili salvati selezionando quello attivo (`_populate_profiles`)."""
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        active_idx = 0
        for idx, prof in enumerate(self._config.profiles):
            self.profile_combo.addItem(prof.name, prof)
            if prof.name == self._config.active_profile:
                active_idx = idx
        self.profile_combo.blockSignals(False)
        if self.profile_combo.count() > 0:
            self.profile_combo.setCurrentIndex(active_idx)
            self._apply_profile_to_fields(self.profile_combo.currentData())

    def _apply_profile_to_fields(self, prof: Optional[ServerProfile]) -> None:
        """Compila tutti i campi del form con i valori del profilo selezionato (`_apply_profile_to_fields`).

        Args:
            prof (Optional[ServerProfile]): Profilo selezionato o `None`.
        """
        if prof is None:
            return
        self.name_input.setText(prof.name)
        self.url_input.setText(prof.server_url)
        self.token_input.setText(prof.api_token)
        self.hotel_input.setText(prof.hotel_name)
        self.verify_tls_cb.setChecked(bool(prof.verify_tls))
        self.auto_update_cb.setChecked(bool(prof.auto_update))

    def _on_profile_selected(self, index: int) -> None:
        """Aggiorna i campi al cambio di selezione del profilo salvato (`_on_profile_selected`).

        Args:
            index (int): Indice selezionato nella `QComboBox`.
        """
        prof = self.profile_combo.itemData(index)
        if isinstance(prof, ServerProfile):
            self._apply_profile_to_fields(prof)

    def _current_profile_from_fields(self) -> ServerProfile:
        """Costruisce un'istanza `ServerProfile` dai valori inseriti nella UI (`_current_profile_from_fields`).

        Returns:
            ServerProfile: Profilo normalizzato pronto per test o salvataggio DPAPI.
        """
        return ServerProfile(
            name=self.name_input.text().strip() or "Server LAN",
            server_url=self.url_input.text().strip().rstrip("/") or "http://127.0.0.1:27400",
            api_token=self.token_input.text().strip(),
            hotel_name=self.hotel_input.text().strip(),
            verify_tls=self.verify_tls_cb.isChecked(),
            auto_update=self.auto_update_cb.isChecked(),
        )

    def _on_import_psconnect(self) -> None:
        """Apre un file `.psconnect`, lo importa in modo cifrato e compila il modulo (`_on_import_psconnect`)."""
        path, _ = QFileDialog.getOpenFileName(
            self,
            self.tr("Seleziona file di pairing PaoloSoft"),
            "",
            "PaoloSoft Connect (*.psconnect *.json);;Tutti i file (*.*)",
        )
        if not path or not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read()
            imported = import_psconnect_json(raw)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Importazione non riuscita"),
                self.tr("Impossibile leggere il file .psconnect selezionato:\n{err}").format(err=str(exc)),
            )
            return

        self._config = load_client_config()
        self._populate_profiles()
        self._apply_profile_to_fields(imported)
        self.test_status_lbl.setStyleSheet("color: #15803d; font-weight: bold;")
        self.test_status_lbl.setText(self.tr("✅ Profilo importato da .psconnect. Clicca 'Testa Connessione' o salva."))

    def run_connection_test(self) -> tuple[bool, str, dict[str, Any]]:
        """Esegue `/ready` + `/api/v1/system/compatibility` verso il Server indicato nel form (`run_connection_test`).

        Returns:
            tuple[bool, str, dict[str, Any]]: Esito, messaggio leggibile e dizionario compatibility.
        """
        prof = self._current_profile_from_fields()
        client: Optional[PaoloSoftApiClient] = None
        try:
            client = self._client_factory(prof)
            client.check_ready(timeout=4.0)
            compat = client.check_compatibility(timeout=5.0)
            hotel = str(compat.get("hotel_name") or "").strip()
            ver = str(compat.get("server_version") or "?")
            backend = str(compat.get("db_backend") or "?")
            msg = f"✅ Connesso — {hotel or 'Server'} (v{ver}, DB: {backend})"
            return True, msg, compat
        except PaoloSoftRuntimeError as exc:
            return False, f"❌ Errore Server: {exc}", {}
        except Exception as exc:
            return False, f"❌ Connessione fallita: {exc}", {}
        finally:
            if client is not None:
                client.close()

    def _on_test_connection(self) -> None:
        """Gestisce il click sul pulsante `Testa Connessione` mostrando risultato immediato (`_on_test_connection`)."""
        self.test_status_lbl.setStyleSheet("color: #0284c7;")
        self.test_status_lbl.setText(self.tr("⏳ Verifica raggiungibilità Server e autenticazione LAN..."))
        ok, msg, compat = self.run_connection_test()
        if ok:
            if compat.get("hotel_name") and not self.hotel_input.text().strip():
                self.hotel_input.setText(str(compat["hotel_name"]))
            self.error_banner.setVisible(False)
            self.test_status_lbl.setStyleSheet("color: #15803d; font-weight: bold;")
        else:
            self.test_status_lbl.setStyleSheet("color: #b91c1c; font-weight: bold;")
        self.test_status_lbl.setText(msg)

    def _on_save_and_accept(self) -> None:
        """Salva in modo sicuro tramite DPAPI il profilo configurato e chiude il dialog con esito positivo (`_on_save_and_accept`)."""
        prof = self._current_profile_from_fields()
        self._config = save_server_profile(prof, activate=True)
        self.selected_profile = prof
        self.accept()
