"""Modulo `features/quotes/ui/dashboard_tab.py` dedicato a Dashboard scheda UI (del modulo Preventivi e Conferme)."""
from core.exceptions import UnknownMessagingProviderError
import logging
from PyQt6.QtGui import QIcon

logger = logging.getLogger(__name__)
from PyQt6.QtWidgets import (
    QApplication, QDialog, QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QMenu, QMessageBox, QLineEdit, QLabel, QPushButton, QHeaderView, QAbstractItemView
)
from PyQt6.QtCore import Qt, pyqtSignal, QEvent

from api_sdk.client_config import is_http_thin_client
from core.i18n import get_ui_lang_code
from core.ui_ports import (
    create_email_send_dialog,
    create_messaging_send_dialog,
    create_pms_deposit_dialog,
    open_settings_section,
)
from core.paths import resource_path
from features.quotes.domain.enums import DocumentKind
from features.quotes.ui.dispatch_helper import record_document_dispatch_safely


def get_session():
    """Restituisce una sessione SQLAlchemy locale quando disponibile (`get_session`).

    Returns:
        Any: Sessione DB locale.
    """
    from core.db.engine import get_session as _get_session

    return _get_session()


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

    def _is_remote_thin_client(self) -> bool:
        """Verifica se la postazione opera come Thin Client HTTP (`_is_remote_thin_client`).

        Returns:
            bool: `True` se il client usa esclusivamente HTTP anziché il database locale.
        """
        try:
            return is_http_thin_client()
        except Exception:
            return False

    def load_data(self, limit: int = 500):
        """Carica e inizializza dati (`load_data`) di `DashboardTab`.

        Args:
            limit (int): Numero massimo di record o messaggi da restituire.
        """
        if self._is_remote_thin_client():
            from api_sdk.client import PaoloSoftApiClient

            sdk = PaoloSoftApiClient.from_active_config()
            try:
                rows = sdk.core.list_quotes(limit=int(limit or 500))
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile caricare l'elenco preventivi dal Server:\n{error}").format(error=str(exc)),
                )
                return
            finally:
                sdk.close()
            self.all_docs_data = []
            for row in rows:
                ref_str = str(row.get("hash_id") or "")
                source_q = str(row.get("source_quote_hash") or "")
                ref_display = f"{ref_str} (da #{source_q})" if source_q else ref_str
                status_text = str(row.get("status_label") or "")
                pms_notes_low = str(row.get("pms_insertion_notes") or "").lower()
                if row.get("pms_inserted_at"):
                    if "cancellata" in pms_notes_low:
                        pms_tag = "PMS (Cancellata)"
                    elif "opzionata" in pms_notes_low or str(row.get("document_type") or "Q") == "Q":
                        pms_tag = "PMS ✓ (Opzionata)"
                    else:
                        pms_tag = "PMS ✓"
                    status_text = f"{status_text} · {pms_tag}" if status_text else pms_tag
                total_num = float(row.get("grand_total") or 0.0)
                total_fmt = f"da {total_num:.2f}" if bool(row.get("is_multi_option", False)) else f"{total_num:.2f}"
                self.all_docs_data.append({
                    "id": row["id"],
                    "ref_display": ref_display,
                    "ref_raw": ref_str,
                    "source_quote": source_q,
                    "is_group": bool(row.get("is_group", False)),
                    "document_type": str(row.get("document_type") or "Q"),
                    "type": f"{'Quote' if row.get('document_type') == 'Q' else 'Confirmation'}{' (Group)' if row.get('is_group') else ''}",
                    "created": str(row.get("created_at") or "")[:16].replace("T", " "),
                    "guest": f"{row.get('first_name') or ''} {row.get('last_name') or ''}".strip(),
                    "check_in": str(row.get("check_in") or ""),
                    "status": status_text,
                    "total": total_fmt,
                    "caparra_amount": float(row.get("caparra_amount") or row.get("grand_total") or 0.0),
                })
            self.filter_data()
            return

        session = get_session()
        try:
            from sqlalchemy.orm import contains_eager, joinedload, selectinload
            from features.quotes.persistence.models import (
                DocumentModel as Document,
                Request,
            )

            ui_lang = get_ui_lang_code()
            query = (
                session.query(Document)
                .join(Document.request)
                .join(Request.guest)
                .options(
                    contains_eager(Document.request).contains_eager(Request.guest),
                    joinedload(Document.status_def),
                    selectinload(Document.rooms),
                )
                .order_by(Document.created_at.desc(), Document.id.desc())
            )
            if limit is not None and limit > 0:
                query = query.limit(int(limit))
            docs = query.all()

            self.all_docs_data = []
            for doc in docs:
                status_text = (
                    doc.status_def.get_localized("name", ui_lang)
                    if doc.status_def
                    else ""
                )
                if getattr(doc, "pms_inserted_at", None):
                    pms_notes = (getattr(doc, "pms_insertion_notes", None) or "").lower()
                    if "cancellata" in pms_notes:
                        pms_tag = "PMS ✓ (Cancellata)"
                    elif "opzione" in pms_notes:
                        pms_tag = "PMS ✓ (Opzionata)"
                    else:
                        pms_tag = "PMS ✓"
                    status_text = f"{status_text} · {pms_tag}" if status_text else pms_tag

                ref_str = doc.document_hash_id or ""
                source_q = doc.source_quote_hash or ""
                if source_q:
                    ref_display = f"{ref_str} (da #{source_q})"
                else:
                    ref_display = ref_str

                created_dt = doc.created_at
                if hasattr(created_dt, "strftime"):
                    created_str = created_dt.strftime("%Y-%m-%d %H:%M")
                elif created_dt:
                    created_str = str(created_dt)[:16]
                else:
                    created_str = ""

                self.all_docs_data.append({
                    "id": doc.id,
                    "ref_display": ref_display,
                    "ref_raw": ref_str,
                    "source_quote": source_q,
                    "is_group": bool(doc.is_group),
                    "type": f"{'Quote' if doc.document_type == 'Q' else 'Confirmation'}{' (Group)' if doc.is_group else ''}",
                    "created": created_str,
                    "guest": f"{doc.request.guest.first_name} {doc.request.guest.last_name}",
                    "check_in": str(doc.request.check_in_date),
                    "status": status_text,
                    "total": (
                        (
                            f"da {doc.grand_total:.2f}"
                            if len({round(float(r.total_line_price or 0.0), 2) for r in doc.rooms}) > 1
                            else f"{doc.grand_total:.2f}"
                        )
                        if getattr(doc, "is_multi_option", False)
                        and doc.rooms
                        and (doc.grand_total or 0.0) > 0
                        else (
                            (
                                f"da {min(r.total_line_price for r in doc.rooms):.2f}"
                                if min(r.total_line_price for r in doc.rooms)
                                != max(r.total_line_price for r in doc.rooms)
                                else f"{min(r.total_line_price for r in doc.rooms):.2f}"
                            )
                            if getattr(doc, "is_multi_option", False)
                            and doc.rooms
                            and any(r.total_line_price for r in doc.rooms)
                            else f"{doc.grand_total:.2f}"
                        )
                    ),
                })
        finally:
            session.close()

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
        dep_ctx: Optional[tuple[str, str, float]] = None
        status_items: list[tuple[int, str]] = []
        ui_lang = get_ui_lang_code()
        if self._is_remote_thin_client():
            from api_sdk.remote_catalogs import CatalogHttpCache

            doc_row = next((d for d in self.all_docs_data if d.get("id") == doc_id), None)
            if doc_row:
                d_type = str(doc_row.get("document_type") or "Q")
                is_grp = bool(doc_row.get("is_group", False))
                has_pms = "PMS ✓" in str(doc_row.get("status") or "")
                if d_type in ("C", "Q") and not is_grp:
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
                if d_type in ("C", "Q"):
                    dep_ctx = (
                        str(doc_row.get("ref_raw") or ""),
                        str(doc_row.get("guest") or ""),
                        float(doc_row.get("caparra_amount") or 0.0),
                    )
            try:
                status_items = [
                    (st.id, st.get_localized("name", ui_lang))
                    for st in CatalogHttpCache.get_items("doc_statuses")
                    if st.id is not None
                ]
            except Exception:
                status_items = []
        else:
            from features.quotes.persistence.models import DocStatus, DocumentModel as Document

            session = get_session()
            try:
                doc_orm = session.get(Document, doc_id)
                if doc_orm and doc_orm.document_type in ("C", "Q") and not doc_orm.is_group:
                    if doc_orm.document_type == "Q":
                        pms_lbl = (
                            self.tr("Inserisci Opzione in PMS (Già opzionata ✓)...")
                            if getattr(doc_orm, "pms_inserted_at", None)
                            else self.tr("Inserisci in PMS come Opzione...")
                        )
                    else:
                        pms_lbl = (
                            self.tr("Inserisci Prenotazione in PMS (Già inserita ✓)...")
                            if getattr(doc_orm, "pms_inserted_at", None)
                            else self.tr("Inserisci Prenotazione in PMS...")
                        )
                if doc_orm and doc_orm.document_type in ("C", "Q"):
                    guest = doc_orm.request.guest if doc_orm.request else None
                    g_name = f"{(guest.first_name if guest else '')} {(guest.last_name if guest else '')}".strip()
                    dep_amt = float(doc_orm.caparra_amount or doc_orm.grand_total or 0.0)
                    dep_ctx = (str(doc_orm.document_hash_id or ""), g_name, dep_amt)

                all_statuses = session.query(DocStatus).all()
                status_items = [
                    (st.id, st.get_localized("name", ui_lang)) for st in all_statuses
                ]
            finally:
                session.close()

        pms_action = None
        if pms_lbl is not None:
            pms_action = menu.addAction(pms_lbl)
            pms_action.setIcon(QIcon(resource_path("assets/icons/save.svg")))

        deposit_action = None
        if dep_ctx is not None:
            deposit_action = menu.addAction(self.tr("💰 Gestisci Caparra / Documento Fiscale PMS..."))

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
        elif deposit_action is not None and action == deposit_action and dep_ctx is not None:
            self.open_deposit_dialog_for_document(*dep_ctx)
        elif action == delete_action:
            self.delete_document(doc_id)
        else:
            for status_id, act in status_actions.items():
                if action == act:
                    self.change_status(doc_id, status_id)
                    break

    def open_deposit_dialog_for_document(self, doc_hash: str, guest_name: str, amount: float) -> None:
        """Apre il dialogo 2-step di caparra/documento fiscale precompilato per il documento selezionato (`open_deposit_dialog_for_document`).

        Args:
            doc_hash (str): Hash o riferimento prenotazione del documento.
            guest_name (str): Nominativo ospite.
            amount (float): Importo caparra suggerito in Euro.
        """
        dlg = create_pms_deposit_dialog(
            reservation_code=doc_hash,
            guest_name=guest_name,
            expected_amount=amount,
            default_note=f"Caparra rif. {doc_hash}" if doc_hash else "",
            parent=self,
        )
        dlg.exec()

    def change_status(self, doc_id, status_id, session=None):
        """Esegue l'operazione di modifica stato (`change_status`) di `DashboardTab`.

        Args:
            doc_id: Identificativo univoco relativo a documento (`doc_id`).
            status_id: Identificativo univoco relativo a stato (`status_id`).
            session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        """
        if session is None and self._is_remote_thin_client():
            from api_sdk.client import PaoloSoftApiClient

            sdk = PaoloSoftApiClient.from_active_config()
            try:
                sdk.core.patch_quote_status(int(doc_id), status_id=int(status_id))
            finally:
                sdk.close()
            self.load_data()
            return

        own_session = session is None
        db_session = session if session is not None else get_session()
        try:
            from features.quotes.persistence.models import DocumentModel as Document

            doc = db_session.get(Document, doc_id)
            if doc:
                doc.status_id = status_id
                db_session.commit()
                self.load_data()
        except Exception as e:
            db_session.rollback()
            QMessageBox.critical(
                self,
                self.tr("Database Error"),
                self.tr("Failed to update status:\n{error}").format(error=str(e)),
            )
        finally:
            if own_session:
                db_session.close()

    def send_messaging_from_dashboard(self, doc_id: int, provider_id: str = "whatsapp"):
        """Invia o notifica messaggistica istantanea da Dashboard (`send_messaging_from_dashboard`) di `DashboardTab`.

        Args:
            doc_id (int): Identificativo univoco relativo a documento (`doc_id`).
            provider_id (str): Identificativo univoco relativo a provider (`provider_id`).

        Raises:
            UnknownMessagingProviderError: Se si verifica una condizione di errore gestita da `UnknownMessagingProviderError`.
        """
        from core.service_ports import get_messaging_service_client

        if self._is_remote_thin_client():
            from api_sdk.client import PaoloSoftApiClient
            from core.service_ports import get_document_service_client
            from features.quotes.remote_mapper import RemoteConfigurationRepository, api_payload_to_document
            from features.quotes.rendering.context_builder import DocumentContextBuilder
            from services.whatsapp import get_messaging_registry

            sdk = PaoloSoftApiClient.from_active_config()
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
            finally:
                sdk.close()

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
                sdk2 = PaoloSoftApiClient.from_active_config()
                try:
                    sdk2.core.patch_quote_status(
                        int(doc_id),
                        dispatch_channel=provider_id,
                        recipient_contact=updated_phone,
                    )
                finally:
                    sdk2.close()
                self.load_data()
            return

        from features.quotes.persistence.repository import (
            SQLAlchemyDocumentRepository,
            SQLAlchemyConfigurationRepository,
        )
        from features.quotes.rendering import DocumentRenderingService
        from services.whatsapp import get_messaging_registry

        session = get_session()
        try:
            provider = get_messaging_registry().get(provider_id)
            if not provider:
                raise UnknownMessagingProviderError(f"Unknown messaging provider: {provider_id}")

            repo = SQLAlchemyDocumentRepository(session)
            config = SQLAlchemyConfigurationRepository(session)
            doc = repo.get_by_id(doc_id)
            if not doc:
                QMessageBox.warning(self, self.tr("Avviso"), self.tr("Documento non trovato."))
                return

            renderer = DocumentRenderingService(config)
            msg_text = renderer.render_whatsapp(doc)

            default_prefix = str(get_messaging_service_client().load_settings().get("default_country_prefix") or "39")

            guest_recipient = (doc.guest_name.phone or "").strip()
            doc_ref = doc.hash_id or f"#{doc_id}"

            if not guest_recipient:
                QMessageBox.warning(
                    self,
                    self.tr("Recapito Telefonico Mancante"),
                    self.tr("Questo documento non ha un recapito telefonico associato all'ospite."),
                )
                return
        except Exception as e:
            session.rollback()
            QMessageBox.warning(
                self,
                self.tr("Errore"),
                self.tr("Impossibile preparare il messaggio: {error}").format(error=str(e)),
            )
            return
        finally:
            session.close()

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
            record_document_dispatch_safely(
                self,
                get_session,
                doc_id,
                channel=provider_id,
                updated_phone=updated_phone,
                on_success=self.load_data,
                error_title=self.tr("Errore"),
                error_prefix=self.tr("Impossibile registrare l'invio messaggio: "),
            )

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
        """Invia o notifica email da Dashboard (`send_email_from_dashboard`) di `DashboardTab`.

        Args:
            doc_id (int): Identificativo univoco relativo a documento (`doc_id`).
        """
        from core.service_ports import get_email_service_client

        if self._is_remote_thin_client():
            from api_sdk.client import PaoloSoftApiClient

            sdk = PaoloSoftApiClient.from_active_config()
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
                from core.service_ports import get_document_service_client
                from features.quotes.remote_mapper import RemoteConfigurationRepository, api_payload_to_document
                from features.quotes.rendering.context_builder import DocumentContextBuilder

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
            finally:
                sdk.close()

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
                sdk2 = PaoloSoftApiClient.from_active_config()
                try:
                    sdk2.core.patch_quote_status(
                        int(doc_id),
                        dispatch_channel="email",
                        recipient_contact=updated_email,
                    )
                finally:
                    sdk2.close()
                self.load_data()
            return

        from features.quotes.persistence.repository import (
            SQLAlchemyDocumentRepository,
            SQLAlchemyConfigurationRepository,
        )
        from features.quotes.rendering import DocumentRenderingService

        session = get_session()
        try:
            repo = SQLAlchemyDocumentRepository(session)
            config = SQLAlchemyConfigurationRepository(session)
            doc = repo.get_by_id(doc_id)
            if not doc:
                QMessageBox.warning(self, self.tr("Avviso"), self.tr("Documento non trovato."))
                return

            guest_email = (doc.guest_name.email or "").strip()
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

            renderer = DocumentRenderingService(config)
            html_out = renderer.render_html(doc, resource_path("templates/live_preview.html"))
            doc_ref = doc.hash_id or f"#{doc_id}"
            is_conf = (doc.kind == DocumentKind.CONFIRMATION)
            doc_lang = str(getattr(doc.language, "code", doc.language) or "IT").strip().upper() or "IT"
        except Exception as e:
            session.rollback()
            QMessageBox.warning(
                self,
                self.tr("Errore Email"),
                self.tr("Impossibile preparare l'invio email:\n{error}").format(error=str(e)),
            )
            return
        finally:
            session.close()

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
            record_document_dispatch_safely(
                self,
                get_session,
                doc_id,
                channel="email",
                updated_email=updated_email,
                on_success=self.load_data,
                error_title=self.tr("Errore Email"),
                error_prefix=self.tr("Impossibile registrare l'invio email:\n"),
            )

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
        """Rimuove o azzera documento (`delete_document`) di `DashboardTab`.

        Args:
            doc_id: Identificativo univoco relativo a documento (`doc_id`).
        """
        if self._is_remote_thin_client():
            from api_sdk.client import PaoloSoftApiClient
            from api_sdk.client_config import get_remote_client_session_id

            my_sid = get_remote_client_session_id()
            sdk_chk = PaoloSoftApiClient.from_active_config()
            try:
                locks = sdk_chk.core.list_document_locks()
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
            finally:
                sdk_chk.close()

            reply = QMessageBox.question(
                self,
                self.tr("Delete Document"),
                self.tr("Are you sure you want to permanently delete this document?\nThis cannot be undone."),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            sdk = PaoloSoftApiClient.from_active_config()
            try:
                deleted = sdk.core.delete_quote(int(doc_id))
            except Exception as exc:
                QMessageBox.critical(
                    self,
                    self.tr("Errore Server"),
                    self.tr("Impossibile eliminare il documento sul Server:\n{error}").format(error=str(exc)),
                )
                return
            finally:
                sdk.close()
            if deleted:
                main_win = self._find_main_window()
                if main_win is not None and hasattr(main_win, "generator_tab"):
                    gen = main_win.generator_tab
                    if getattr(gen, "loaded_document_id", None) == doc_id and hasattr(gen, "clear_form"):
                        gen.clear_form(force=True)
                self.load_data()
                self.document_deleted.emit(doc_id)
            return

        from core.db.engine import get_concurrency_manager
        from features.quotes.service import DocumentApplicationService
        from features.quotes.persistence.repository import (
            SQLAlchemyConfigurationRepository,
            SQLAlchemyDocumentRepository,
        )

        main_window = self._find_main_window()
        already_loaded_here = bool(
            main_window
            and hasattr(main_window, "generator_tab")
            and main_window.generator_tab.loaded_document_id == doc_id
        )

        cm = get_concurrency_manager()
        acquired_here = False
        if not already_loaded_here:
            acquired, locked_by = cm.acquire_document_lock(doc_id)
            if not acquired:
                QMessageBox.warning(
                    self,
                    self.tr("Documento in uso"),
                    self.tr(
                        "Impossibile eliminare il documento: è attualmente aperto in modifica da:\n<b>{user}</b>"
                    ).format(user=locked_by or self.tr("un altro utente")),
                )
                return
            acquired_here = True

        try:
            reply = QMessageBox.question(
                self,
                self.tr("Delete Document"),
                self.tr("Are you sure you want to permanently delete this document?\nThis cannot be undone."),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )

            if reply != QMessageBox.StandardButton.Yes:
                return

            session = get_session()
            try:
                repo = SQLAlchemyDocumentRepository(session)
                config = SQLAlchemyConfigurationRepository(session)
                app_service = DocumentApplicationService(repo, config)
                deleted = app_service.delete_document(doc_id)
                if deleted:
                    session.commit()
                    try:
                        cm.release_document_lock(doc_id)
                        acquired_here = False
                    except Exception as exc:
                        logger.debug("Unable to release lock after delete for doc %s: %s", doc_id, exc)
                    self.load_data()
                    self.document_deleted.emit(doc_id)

                    if already_loaded_here and main_window and hasattr(main_window, "generator_tab"):
                        main_window.generator_tab.clear_form(force=True)
            except Exception as e:
                session.rollback()
                QMessageBox.critical(
                    self,
                    self.tr("Database Error"),
                    self.tr("Failed to delete document:\n{error}").format(error=str(e)),
                )
            finally:
                session.close()
        finally:
            if acquired_here:
                try:
                    cm.release_document_lock(doc_id)
                except Exception as exc:
                    logger.debug("Unable to release cleanup lock for doc %s: %s", doc_id, exc)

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
        """Esegue l'operazione di inserimento in PMS TeamSystem da Dashboard (`insert_into_pms_from_dashboard`) di `DashboardTab`.

        Args:
            doc_id (int): Identificativo univoco relativo a documento (`doc_id`).
        """
        from features.quotes.ui.pms_insert_dialog import PmsInsertDialog

        if self._is_remote_thin_client():
            from datetime import datetime
            from api_sdk.client import PaoloSoftApiClient
            from api_sdk.remote_catalogs import CatalogHttpCache
            from features.quotes.remote_mapper import build_thin_client_pms_reservation_request
            from core.service_ports import get_pms_service_client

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

            sdk = PaoloSoftApiClient.from_active_config()
            try:
                CatalogHttpCache.load_all(force_refresh=True)
                doc_payload = sdk.core.get_quote(int(doc_id))
                sys_settings = CatalogHttpCache.get_system_settings()
                request = build_thin_client_pms_reservation_request(
                    doc_payload,
                    settings=sys_settings,
                    sdk=sdk,
                )
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    self.tr("Errore Preparazione PMS"),
                    self.tr("Impossibile preparare i dati per il PMS:\n{error}").format(error=str(exc)),
                )
                return
            finally:
                sdk.close()
            already_raw = doc_payload.get("pms_inserted_at")
            already_at = datetime.fromisoformat(str(already_raw)) if already_raw else None
            already_notes = str(doc_payload.get("pms_insertion_notes") or "")
            raw_hl = getattr(sys_settings, "pms_headless", None)
            dlg = PmsInsertDialog(
                request=request,
                pms_service=pms_client,
                initial_headless=True if raw_hl is None else bool(raw_hl),
                already_inserted_at=already_at,
                already_inserted_notes=already_notes,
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
            return

        from features.quotes.pms_service import PmsApplicationService
        from features.quotes.persistence.models import DocumentModel as Document
        from features.quotes.persistence.repository import SQLAlchemyDocumentRepository

        pms_service = PmsApplicationService()
        session = get_session()
        try:
            pms_cfg = pms_service.get_credentials_config(session)
            if not pms_cfg.is_configured:
                res = QMessageBox.question(
                    self,
                    self.tr("Credenziali PMS Mancanti"),
                    self.tr(
                        "Le credenziali di accesso a TeamSystem Hospitality PMS non sono ancora configurate.\n\n"
                        "Vuoi aprire la scheda Impostazioni PMS adesso per inserirle?"
                    ),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                )
                if res == QMessageBox.StandardButton.Yes:
                    open_settings_section(self, "pms")
                return

            doc_orm = session.get(Document, doc_id)
            repo = SQLAlchemyDocumentRepository(session)
            saved_doc = repo.get_by_id(doc_id)
            if not doc_orm or not saved_doc:
                QMessageBox.warning(
                    self,
                    self.tr("Documento Non Trovato"),
                    self.tr("Impossibile caricare il documento selezionato."),
                )
                return

            request = pms_service.build_reservation_request(
                session=session,
                doc=saved_doc,
                is_group=bool(doc_orm.is_group),
            )
            already_at = doc_orm.pms_inserted_at
            already_notes = doc_orm.pms_insertion_notes
        except ValueError as val_err:
            QMessageBox.warning(self, self.tr("Validazione PMS"), str(val_err))
            return
        except Exception as exc:
            QMessageBox.critical(
                self,
                self.tr("Errore Preparazione PMS"),
                self.tr("Impossibile preparare i dati per il PMS:\n{error}").format(
                    error=str(exc)
                ),
            )
            return
        finally:
            session.close()

        dlg = PmsInsertDialog(
            request=request,
            pms_service=pms_service,
            initial_headless=pms_cfg.headless,
            already_inserted_at=already_at,
            already_inserted_notes=already_notes,
            parent=self,
        )
        if dlg.exec() == PmsInsertDialog.DialogCode.Accepted:
            self.load_data()
            main_win = self._find_main_window()
            if main_win and hasattr(main_win, "generator_tab"):
                gen = main_win.generator_tab
                if getattr(gen, "loaded_document_id", None) == doc_id and hasattr(
                    gen, "_update_pms_button_visibility"
                ):
                    gen._update_pms_button_visibility()
