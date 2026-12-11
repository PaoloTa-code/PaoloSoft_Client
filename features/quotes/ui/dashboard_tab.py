"""Modulo `features/quotes/ui/dashboard_tab.py` dedicato a Dashboard scheda UI (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import logging
from typing import Optional

from core.exceptions import UnknownMessagingProviderError
from PyQt6.QtGui import QIcon

logger = logging.getLogger(__name__)
from PyQt6.QtWidgets import (
    QApplication, QDialog, QInputDialog, QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QMenu, QMessageBox, QLineEdit, QLabel, QPushButton, QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import Qt, pyqtSignal, QEvent

from api_sdk.client import get_shared_api_client
from core.i18n import get_ui_lang_code
from core.ui_ports import (
    create_email_send_dialog,
    create_messaging_send_dialog,
    open_settings_section,
)
from core.paths import resource_path
from features.quotes.domain.enums import DocumentKind


class DashboardTab(QWidget):
    """Componente grafico PyQt6 `DashboardTab` dedicato a Dashboard scheda UI (del modulo Preventivi e Conferme).

    Attributes:
        document_load_requested: Parametro relativo a documento caricamento requested (`document_load_requested`).
        document_deleted: Parametro relativo a documento deleted (`document_deleted`).
        search_input: Parametro relativo a ricerca input (`search_input`).
        refresh_btn: Parametro relativo a aggiornamento pulsante (`refresh_btn`).
        create_btn: Parametro relativo a creazione pulsante (`create_btn`).
        table: Parametro relativo a tabella (`table`).
        all_docs_data: Parametro relativo a tutti gli elementi documenti dati (`all_docs_data`).
    """
    document_load_requested = pyqtSignal(int)
    document_deleted = pyqtSignal(int)

    def __init__(self):
        """Inizializza una nuova istanza di `DashboardTab` configurando lo stato interno e le dipendenze."""
        super().__init__()
        layout = QVBoxLayout()

        # Search Bar
        search_layout = QHBoxLayout()
        search_icon = QLabel("🔍")
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(self.tr("Search by Reference, Quote #, or Guest Name..."))
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.filter_data)

        self.refresh_btn = QPushButton(self.tr("Refresh"))
        self.refresh_btn.setIcon(QIcon(resource_path("assets/icons/refresh.svg")))
        self.refresh_btn.clicked.connect(self.load_data)

        create_label = self.tr("Crea Documento") if get_ui_lang_code() == "it" else self.tr("Create Document")
        self.create_btn = QPushButton(create_label)
        self.create_btn.setIcon(QIcon(resource_path("assets/icons/add.svg")))
        self.create_btn.setStyleSheet(
            "background-color: #0284c7; color: white; font-weight: bold; padding: 6px 14px; border-radius: 4px;"
        )
        self.create_btn.setToolTip(self.tr("Create a new quotation / document (Ctrl+N)"))
        self.create_btn.clicked.connect(self._on_create_clicked)

        search_layout.addWidget(search_icon)
        search_layout.addWidget(self.search_input)
        search_layout.addWidget(self.refresh_btn)
        search_layout.addWidget(self.create_btn)
        layout.addLayout(search_layout)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(7)
        self.table.setHorizontalHeaderLabels([
            self.tr("Reference"),
            self.tr("Type"),
            self.tr("Created"),
            self.tr("Guest"),
            self.tr("Check-in"),
            self.tr("Status"),
            self.tr("Total"),
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)
        self.table.doubleClicked.connect(self.on_double_click)

        layout.addWidget(self.table)
        self.setLayout(layout)

        self.all_docs_data = []
        self.load_data()

    def changeEvent(self, event: QEvent) -> None:
        """Esegue l'operazione di modifica evento (`changeEvent`) di `DashboardTab`.

        Args:
            event (QEvent): Evento PyQt6 ricevuto dal widget o dalla finestra.
        """
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate_ui()
        super().changeEvent(event)

    def retranslate_ui(self) -> None:
        """Aggiorna dinamicamente tutte le etichette e i testi traducibili dell'interfaccia di `DashboardTab`.
        """
        self.search_input.setPlaceholderText(self.tr("Search by Reference, Quote #, or Guest Name..."))
        self.refresh_btn.setText(self.tr("Refresh"))
        if hasattr(self, "create_btn"):
            create_label = self.tr("Crea Documento") if get_ui_lang_code() == "it" else self.tr("Create Document")
            self.create_btn.setText(create_label)
            self.create_btn.setToolTip(self.tr("Create a new quotation / document (Ctrl+N)"))
        self.table.setHorizontalHeaderLabels([
            self.tr("Reference"),
            self.tr("Type"),
            self.tr("Created"),
            self.tr("Guest"),
            self.tr("Check-in"),
            self.tr("Status"),
            self.tr("Total"),
        ])
        self.load_data()

    def _on_create_clicked(self) -> None:
        """Gestisce l'evento o il callback relativo a creazione cliccato (`_on_create_clicked`) di `DashboardTab`.
        """
        main_win = self.window()
        if hasattr(main_win, "create_new_document"):
            main_win.create_new_document()
        elif hasattr(main_win, "tabs") and hasattr(main_win, "generator_tab"):
            main_win.tabs.setCurrentWidget(main_win.generator_tab)
            if hasattr(main_win.generator_tab, "clear_form"):
                main_win.generator_tab.clear_form()

    def load_data(self, limit: int = 500):
        """Carica l'elenco preventivi e conferme dal Server tramite API HTTP (`load_data`).

        Args:
            limit (int): Numero massimo di documenti da recuperare.
        """
        try:
            rows = get_shared_api_client().core.list_quotes(limit=int(limit or 500))
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile caricare l'elenco preventivi dal Server:\n{error}").format(error=str(exc)),
            )
            return
        self.all_docs_data = []
        for row in rows:
            ref_str = str(row.get("hash_id") or "")
            source_q = str(row.get("source_quote_hash") or "")
            ref_display = f"{ref_str} (da #{source_q})" if source_q else ref_str
            is_series = bool(row.get("is_group_series", False))
            series_cnt = int(row.get("series_groups_count") or 0)
            series_pms_cnt = int(row.get("series_pms_inserted_count") or 0)
            status_text = str(row.get("status_label") or "")
            pms_notes_low = str(row.get("pms_insertion_notes") or "").lower()
            if is_series and series_cnt > 0:
                if series_pms_cnt > 0:
                    pms_tag = f"PMS ✓ ({series_pms_cnt}/{series_cnt})"
                    status_text = f"{status_text} · {pms_tag}" if status_text else pms_tag
            elif row.get("pms_inserted_at"):
                if "cancellata" in pms_notes_low:
                    pms_tag = "PMS (Cancellata)"
                elif "opzionata" in pms_notes_low or str(row.get("document_type") or "Q") == "Q":
                    pms_tag = "PMS ✓ (Opzionata)"
                else:
                    pms_tag = "PMS ✓"
                status_text = f"{status_text} · {pms_tag}" if status_text else pms_tag
            total_num = float(row.get("grand_total") or 0.0)
            total_fmt = f"da {total_num:.2f}" if bool(row.get("is_multi_option", False)) else f"{total_num:.2f}"
            base_kind = "Quote" if row.get("document_type") == "Q" else "Confirmation"
            if is_series:
                type_label = f"{base_kind} (Group Series · {series_cnt})" if series_cnt else f"{base_kind} (Group Series)"
            elif row.get("is_group"):
                type_label = f"{base_kind} (Group)"
            else:
                type_label = base_kind
            self.all_docs_data.append({
                "id": row["id"],
                "ref_display": ref_display,
                "ref_raw": ref_str,
                "source_quote": source_q,
                "is_group": bool(row.get("is_group", False)),
                "is_group_series": is_series,
                "series_groups_count": series_cnt,
                "series_pms_inserted_count": series_pms_cnt,
                "document_type": str(row.get("document_type") or "Q"),
                "type": type_label,
                "created": str(row.get("created_at") or "")[:16].replace("T", " "),
                "guest": f"{row.get('first_name') or ''} {row.get('last_name') or ''}".strip(),
                "check_in": str(row.get("check_in") or ""),
                "status": status_text,
                "total": total_fmt,
                "caparra_amount": float(row.get("caparra_amount") or row.get("grand_total") or 0.0),
            })
        self.filter_data()

    def filter_data(self):
        """Normalizza e trasforma dati (`filter_data`) di `DashboardTab`."""
        query = self.search_input.text().strip().lower() if hasattr(self, "search_input") else ""

        if not query:
            filtered = self.all_docs_data
        else:
            filtered = [
                d for d in self.all_docs_data
                if query in d["ref_raw"].lower()
                or query in d["source_quote"].lower()
                or query in d["guest"].lower()
                or query in d["type"].lower()
                or ("gruppo" in query and d.get("is_group", False))
                or ("serie" in query and d.get("is_group_series", False))
                or query in d["status"].lower()
                or query in d["created"].lower()
            ]

        was_sorting = self.table.isSortingEnabled()
        self.table.setSortingEnabled(False)
        self.table.setUpdatesEnabled(False)
        try:
            self.table.setRowCount(len(filtered))
            for row, item in enumerate(filtered):
                self.table.setItem(row, 0, QTableWidgetItem(item["ref_display"]))
                self.table.setItem(row, 1, QTableWidgetItem(item["type"]))
                self.table.setItem(row, 2, QTableWidgetItem(item["created"]))
                self.table.setItem(row, 3, QTableWidgetItem(item["guest"]))
                self.table.setItem(row, 4, QTableWidgetItem(item["check_in"]))
                self.table.setItem(row, 5, QTableWidgetItem(item["status"]))
                self.table.setItem(row, 6, QTableWidgetItem(item["total"]))
                self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, item["id"])
        finally:
            self.table.setUpdatesEnabled(True)
            self.table.setSortingEnabled(was_sorting)

    def on_double_click(self, index):
        """Gestisce l'evento o il callback relativo a doppio click (`on_double_click`) di `DashboardTab`.

        Args:
            index: Parametro relativo a indice (`index`).
        """
        row = index.row()
        item = self.table.item(row, 0)
        if item:
            doc_id = item.data(Qt.ItemDataRole.UserRole)
            if doc_id:
                self.load_document(doc_id)

    def show_context_menu(self, pos):
        """Avvia, configura o prepara contesto barra dei menu (`show_context_menu`) di `DashboardTab`.

        Args:
            pos: Parametro relativo a posizione (`pos`).
        """
        item = self.table.itemAt(pos)
        if item is None:
            return

        row = item.row()
        doc_id = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)

        menu = QMenu()
        load_action = menu.addAction(self.tr("Load into Generator (Edit / Confirm)"))
        load_action.setIcon(QIcon(resource_path("assets/icons/edit.svg")))

        wa_action = menu.addAction(self.tr("Invia con WhatsApp..."))
        wa_action.setIcon(QIcon(resource_path("assets/icons/whatsapp.svg")))

        email_action = menu.addAction(self.tr("Invia con Email..."))
        email_action.setIcon(QIcon(resource_path("assets/icons/email.svg")))

        pms_lbl: Optional[str] = None
        status_items: list[tuple[int, str]] = []
        ui_lang = get_ui_lang_code()
        from api_sdk.remote_catalogs import CatalogHttpCache

        doc_row = next((d for d in self.all_docs_data if d.get("id") == doc_id), None)
        if doc_row:
            d_type = str(doc_row.get("document_type") or "Q")
            has_pms = "PMS ✓" in str(doc_row.get("status") or "")
            if d_type in ("C", "Q"):
                if d_type == "Q":
                    pms_lbl = (
                        self.tr("Inserisci Opzione in PMS (Già opzionata ✓)...")
                        if has_pms
                        else self.tr("Inserisci in PMS come Opzione...")
                    )
                else:
                    pms_lbl = (
                        self.tr("Inserisci Prenotazione in PMS (Già inserita ✓)...")
                        if has_pms
                        else self.tr("Inserisci Prenotazione in PMS...")
                    )
        try:
            status_items = [
                (st.id, st.get_localized("name", ui_lang))
                for st in CatalogHttpCache.get_items("doc_statuses")
                if st.id is not None
            ]
        except Exception:
            status_items = []

        pms_action = None
        if pms_lbl is not None:
            pms_action = menu.addAction(pms_lbl)
            pms_action.setIcon(QIcon(resource_path("assets/icons/save.svg")))

        status_menu = menu.addMenu(self.tr("Change Status"))
        status_actions = {
            st_id: status_menu.addAction(st_label)
            for st_id, st_label in status_items
        }

        menu.addSeparator()
        delete_action = menu.addAction(self.tr("Delete Document"))
        delete_action.setIcon(QIcon(resource_path("assets/icons/trash.svg")))

        action = menu.exec(self.table.viewport().mapToGlobal(pos))
        if action == load_action:
            self.load_document(doc_id)
        elif action == wa_action:
            self.send_whatsapp_from_dashboard(doc_id)
        elif action == email_action:
            self.send_email_from_dashboard(doc_id)
        elif pms_action is not None and action == pms_action:
            self.insert_into_pms_from_dashboard(doc_id)
        elif action == delete_action:
            self.delete_document(doc_id)
        else:
            for status_id, act in status_actions.items():
                if action == act:
                    self.change_status(doc_id, status_id)
                    break

    def change_status(self, doc_id, status_id, session=None):
        """Aggiorna lo stato del documento sul Server tramite API HTTP (`change_status`).

        Args:
            doc_id: Identificativo univoco del documento.
            status_id: Identificativo del nuovo stato documento.
            session: Parametro ignorato nel Thin Client HTTP (mantenuto per firma compatibile).
        """
        _ = session
        try:
            get_shared_api_client().core.patch_quote_status(int(doc_id), status_id=int(status_id))
            self.load_data()
        except Exception as e:
            QMessageBox.critical(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile aggiornare lo stato del documento:\n{error}").format(error=str(e)),
            )

    def send_messaging_from_dashboard(self, doc_id: int, provider_id: str = "whatsapp"):
        """Invia un documento tramite messaggistica istantanea dalla Dashboard via API HTTP (`send_messaging_from_dashboard`).

        Args:
            doc_id (int): Identificativo univoco del documento.
            provider_id (str): Identificativo del provider di messaggistica (`'whatsapp'`, `'telegram'`).

        Raises:
            UnknownMessagingProviderError: Se il provider richiesto non è registrato.
        """
        from core.service_ports import get_document_service_client, get_messaging_service_client
        from features.quotes.remote_mapper import RemoteConfigurationRepository, api_payload_to_document
        from features.quotes.rendering.context_builder import DocumentContextBuilder
        from services.whatsapp import get_messaging_registry

        sdk = get_shared_api_client()
        try:
            provider = get_messaging_registry().get(provider_id)
            if not provider:
                raise UnknownMessagingProviderError(f"Unknown messaging provider: {provider_id}")
            doc_payload = sdk.core.get_quote(int(doc_id))
            if not doc_payload:
                QMessageBox.warning(self, self.tr("Avviso"), self.tr("Documento non trovato."))
                return
            doc_obj = api_payload_to_document(doc_payload)
            ctx = DocumentContextBuilder(RemoteConfigurationRepository()).build(doc_obj)
            msg_text = get_document_service_client().render_whatsapp_text(ctx)
            default_prefix = str(
                get_messaging_service_client().load_settings().get("default_country_prefix") or "39"
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore"),
                self.tr("Impossibile preparare il messaggio: {error}").format(error=str(exc)),
            )
            return

        guest_obj = doc_payload.get("guest_name") or {}
        guest_recipient = str(guest_obj.get("phone") or "").strip()
        doc_ref = str(doc_payload.get("hash_id") or f"#{doc_id}")
        if not guest_recipient:
            QMessageBox.warning(
                self,
                self.tr("Recapito Telefonico Mancante"),
                self.tr("Questo documento non ha un recapito telefonico associato all'ospite."),
            )
            return
        dlg = create_messaging_send_dialog(
            provider=provider,
            raw_recipient=guest_recipient,
            message_text=msg_text,
            default_prefix=default_prefix,
            doc_reference=doc_ref,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_val = dlg.recipient_input.text().strip()
            updated_phone = (
                new_val
                if (new_val and new_val != guest_recipient and not new_val.startswith("@"))
                else None
            )
            sdk.core.patch_quote_status(
                int(doc_id),
                dispatch_channel=provider_id,
                recipient_contact=updated_phone,
            )
            self.load_data()

    def send_whatsapp_from_dashboard(self, doc_id: int):
        """Invia o notifica whatsapp da Dashboard (`send_whatsapp_from_dashboard`) di `DashboardTab`.

        Args:
            doc_id (int): Identificativo univoco relativo a documento (`doc_id`).
        """
        self.send_messaging_from_dashboard(doc_id, provider_id="whatsapp")

    def send_telegram_from_dashboard(self, doc_id: int):
        """Invia o notifica Telegram da Dashboard (`send_telegram_from_dashboard`) di `DashboardTab`.

        Args:
            doc_id (int): Identificativo univoco relativo a documento (`doc_id`).
        """
        self.send_messaging_from_dashboard(doc_id, provider_id="telegram")

    def send_email_from_dashboard(self, doc_id: int):
        """Invia un documento via Email dalla Dashboard tramite API HTTP (`send_email_from_dashboard`).

        Args:
            doc_id (int): Identificativo univoco del documento.
        """
        from core.service_ports import get_document_service_client, get_email_service_client
        from features.quotes.remote_mapper import RemoteConfigurationRepository, api_payload_to_document
        from features.quotes.rendering.context_builder import DocumentContextBuilder

        sdk = get_shared_api_client()
        try:
            doc_payload = sdk.core.get_quote(int(doc_id))
            guest_obj = doc_payload.get("guest_name") or {}
            guest_email = str(guest_obj.get("email") or "").strip()
            if not guest_email or "@" not in guest_email:
                QMessageBox.warning(
                    self,
                    self.tr("Email Mancante o Non Valida"),
                    self.tr("Questo documento non ha un indirizzo email valido associato all'ospite."),
                )
                return
            email_cfg = get_email_service_client().load_email_config()
            imap_missing = bool(email_cfg.imap_append_sent and not email_cfg.imap_host)
            if not email_cfg.smtp_host or not email_cfg.sender_email or imap_missing:
                QMessageBox.warning(
                    self,
                    self.tr("Configurazione Email Incompleta"),
                    self.tr("I parametri SMTP e IMAP per l'invio email non sono ancora configurati nelle Impostazioni."),
                )
                return
            doc_obj = api_payload_to_document(doc_payload)
            ctx = DocumentContextBuilder(RemoteConfigurationRepository()).build(doc_obj)
            html_out = get_document_service_client().render_html(ctx)
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore Email"),
                self.tr("Impossibile preparare l'invio email:\n{error}").format(error=str(exc)),
            )
            return

        doc_ref = str(doc_payload.get("hash_id") or f"#{doc_id}")
        is_conf = str(doc_payload.get("kind") or "Q").upper() == "C"
        doc_lang = str(doc_payload.get("language_code") or "IT").strip().upper() or "IT"
        dlg = create_email_send_dialog(
            raw_email=guest_email,
            html_content=html_out,
            config=email_cfg,
            doc_reference=doc_ref,
            is_confirmation=is_conf,
            language=doc_lang,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_email = dlg.email_input.text().strip()
            updated_email = new_email if (new_email and new_email != guest_email) else None
            sdk.core.patch_quote_status(
                int(doc_id),
                dispatch_channel="email",
                recipient_contact=updated_email,
            )
            self.load_data()

    def _find_main_window(self):
        """Individua e risolve principale finestra (`_find_main_window`) di `DashboardTab`.

        Returns:
            Istanza di `Any` risultante dall'esecuzione.
        """
        win = self.window()
        if win is not self and hasattr(win, "generator_tab"):
            return win
        active = QApplication.activeWindow()
        if active and hasattr(active, "generator_tab"):
            return active
        for top in QApplication.topLevelWidgets():
            if hasattr(top, "generator_tab"):
                return top
        return None

    def delete_document(self, doc_id):
        """Elimina un documento sul Server previa verifica dei lock concorrenti (`delete_document`).

        Args:
            doc_id: Identificativo univoco del documento da eliminare.
        """
        from api_sdk.client_config import get_remote_client_session_id

        my_sid = get_remote_client_session_id()
        sdk = get_shared_api_client()
        try:
            locks = sdk.core.list_document_locks()
            for lk in locks:
                if isinstance(lk, dict) and int(lk.get("document_id") or 0) == int(doc_id):
                    lk_sid = str(lk.get("session_id") or "")
                    if not my_sid or lk_sid != my_sid:
                        owner = str(lk.get("locked_by") or "altra postazione")
                        QMessageBox.warning(
                            self,
                            self.tr("Documento Bloccato"),
                            self.tr(
                                "Impossibile eliminare il documento perché è attualmente aperto in modifica da {owner}."
                            ).format(owner=owner),
                        )
                        return
        except Exception:
            pass

        reply = QMessageBox.question(
            self,
            self.tr("Delete Document"),
            self.tr("Are you sure you want to permanently delete this document?\nThis cannot be undone."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            deleted = sdk.core.delete_quote(int(doc_id))
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Server"),
                self.tr("Impossibile eliminare il documento sul Server:\n{error}").format(error=str(exc)),
            )
            return
        if deleted:
            main_win = self._find_main_window()
            if main_win is not None and hasattr(main_win, "generator_tab"):
                gen = main_win.generator_tab
                if getattr(gen, "loaded_document_id", None) == doc_id and hasattr(gen, "clear_form"):
                    gen.clear_form(force=True)
            self.load_data()
            self.document_deleted.emit(doc_id)

    def load_document(self, doc_id):
        """Carica e inizializza documento (`load_document`) di `DashboardTab`.

        Args:
            doc_id: Identificativo univoco relativo a documento (`doc_id`).
        """
        self.document_load_requested.emit(doc_id)
        main_window = self._find_main_window()
        if main_window and hasattr(main_window, "load_document_into_generator"):
            main_window.load_document_into_generator(doc_id)

    def insert_into_pms_from_dashboard(self, doc_id: int) -> None:
        """Apre il dialogo di inserimento in PMS TeamSystem dalla Dashboard tramite API HTTP (`insert_into_pms_from_dashboard`).

        Args:
            doc_id (int): Identificativo univoco del documento.
        """
        from datetime import datetime
        from api_sdk.remote_catalogs import CatalogHttpCache
        from core.service_ports import get_pms_service_client
        from features.quotes.remote_mapper import build_thin_client_pms_reservation_request
        from features.quotes.ui.pms_insert_dialog import PmsInsertDialog

        pms_client = get_pms_service_client()
        try:
            status = pms_client.session_status()
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore Server PMS"),
                self.tr("Impossibile verificare lo stato PMS sul Server:\n{error}").format(error=str(exc)),
            )
            return
        if not status.get("configured", True):
            res = QMessageBox.question(
                self,
                self.tr("Credenziali PMS Mancanti"),
                self.tr(
                    "Le credenziali PMS sul Server non sono ancora configurate.\n\n"
                    "Vuoi aprire la scheda Impostazioni PMS adesso per inserirle?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if res == QMessageBox.StandardButton.Yes:
                open_settings_section(self, "pms")
            return

        sdk = get_shared_api_client()
        already_at = None
        already_notes = ""
        source_doc_obj = None
        doc_grand_total = None
        try:
            CatalogHttpCache.load_all(force_refresh=True)
            doc_payload = sdk.core.get_quote(int(doc_id))
            sys_settings = CatalogHttpCache.get_system_settings()
            if doc_payload.get("is_group_series"):
                from features.quotes.remote_mapper import build_thin_client_pms_reservation_request_for_series_group

                api_groups = list(doc_payload.get("group_series") or [])
                if not api_groups:
                    QMessageBox.warning(self, self.tr("Serie Vuota"), self.tr("Nessun gruppo trovato nella Serie."))
                    return
                choices = []
                for idx_g, g in enumerate(api_groups):
                    sp = g.get("stay_period") or {}
                    lbl = str(g.get("label") or f"Gruppo {idx_g + 1}")
                    code = str(g.get("pms_reservation_code") or "").strip()
                    pms_flag = f" [✓ #{code}]" if code else (" [✓]" if g.get("pms_inserted_at") else "")
                    choices.append(f"{idx_g + 1}. {lbl} ({sp.get('check_in', '')} → {sp.get('check_out', '')}){pms_flag}")
                picked, ok = QInputDialog.getItem(
                    self,
                    self.tr("Seleziona Gruppo da Inserire nel PMS"),
                    self.tr("Quale gruppo della Serie desideri inviare al PMS TeamSystem?"),
                    choices,
                    0,
                    False,
                )
                if not ok or not picked:
                    return
                chosen_idx = choices.index(picked)
                request, source_doc_obj, grp_item = build_thin_client_pms_reservation_request_for_series_group(
                    doc_payload,
                    chosen_idx,
                    settings=sys_settings,
                )
                already_at = grp_item.pms_inserted_at
                already_notes = str(grp_item.pms_insertion_notes or "")
                doc_grand_total = grp_item.group_total
            else:
                request = build_thin_client_pms_reservation_request(
                    doc_payload,
                    settings=sys_settings,
                    sdk=sdk,
                )
                already_raw = doc_payload.get("pms_inserted_at")
                already_at = datetime.fromisoformat(str(already_raw)) if already_raw else None
                already_notes = str(doc_payload.get("pms_insertion_notes") or "")
                doc_grand_total = doc_payload.get("grand_total")
        except Exception as exc:
            QMessageBox.warning(
                self,
                self.tr("Errore Preparazione PMS"),
                self.tr("Impossibile preparare i dati per il PMS:\n{error}").format(error=str(exc)),
            )
            return
        raw_hl = getattr(sys_settings, "pms_headless", None)
        dlg = PmsInsertDialog(
            request=request,
            pms_service=pms_client,
            initial_headless=True if raw_hl is None else bool(raw_hl),
            already_inserted_at=already_at,
            already_inserted_notes=already_notes,
            source_doc=source_doc_obj,
            doc_grand_total=doc_grand_total,
            parent=self,
        )
        if dlg.exec() == PmsInsertDialog.DialogCode.Accepted:
            self.load_data()
            main_win = self._find_main_window()
            if main_win is not None and hasattr(main_win, "generator_tab"):
                gen = main_win.generator_tab
                if getattr(gen, "loaded_document_id", None) == doc_id:
                    gen._loaded_quote_meta = None
                    gen._cached_pms_opt_key = None
                    gen._cached_pms_opt_rec = None
                    if hasattr(gen, "_update_pms_button_visibility"):
                        gen._update_pms_button_visibility()
