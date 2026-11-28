"""Modulo `features/quotes/ui/generator/preview_controller.py` dedicato a anteprima controller (del modulo Preventivi e Conferme)."""
import html
import json
import logging
import re

logger = logging.getLogger(__name__)
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QWidget, QMessageBox

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.paths import resource_path
from core.service_ports import get_document_service_client
from features.quotes.remote_mapper import RemoteConfigurationRepository
from features.quotes.rendering import DocumentContextBuilder, DocumentRenderingService


class _LightweightPreviewPage:
    """Classe `_LightweightPreviewPage` che rappresenta e gestisce leggero anteprima pagina (del modulo Preventivi e Conferme).

    Attributes:
        _view: Parametro relativo a vista (`_view`).
    """
    def __init__(self, view: "_LightweightPreviewView") -> None:
        """Inizializza una nuova istanza di `_LightweightPreviewPage` configurando lo stato interno e le dipendenze.

        Args:
            view ('_LightweightPreviewView'): Parametro relativo a vista (`view`).
        """
        self._view = view

    def runJavaScript(self, _js: str) -> None:
        """Esegue l'operazione di esecuzione java script (`runJavaScript`) di `_LightweightPreviewPage`.

        Args:
            _js (str): Parametro relativo a JavaScript (`_js`).
        """
        pass

    def toHtml(self, cb) -> None:
        """Esegue l'operazione di a HTML (`toHtml`) di `_LightweightPreviewPage`.

        Args:
            cb: Parametro relativo a callback (`cb`).
        """
        cb(self._view.html)


class _LightweightPreviewView(QWidget):
    """Componente grafico PyQt6 `_LightweightPreviewView` dedicato a leggero anteprima vista (del modulo Preventivi e Conferme).

    Attributes:
        html (str): Parametro relativo a HTML (`html`).
        _page: Parametro relativo a pagina (`_page`).
    """
    def __init__(self) -> None:
        """Inizializza una nuova istanza di `_LightweightPreviewView` configurando lo stato interno e le dipendenze.
        """
        super().__init__()
        self.html: str = ""
        self._page = _LightweightPreviewPage(self)

    def setHtml(self, content: str) -> None:
        """Esegue l'operazione di impostazione HTML (`setHtml`) di `_LightweightPreviewView`.

        Args:
            content (str): Parametro relativo a contenuto (`content`).
        """
        self.html = content or ""

    def page(self) -> _LightweightPreviewPage:
        """Esegue l'operazione di pagina (`page`) di `_LightweightPreviewView`.

        Returns:
            _LightweightPreviewPage: Istanza di `_LightweightPreviewPage` risultante dall'esecuzione.
        """
        return self._page


def patch_document_reference_in_html(html_text: str, new_ref: str) -> str:
    """Esegue l'operazione di aggiornamento parziale documento riferimento in HTML (`patch_document_reference_in_html`) (del modulo Preventivi e Conferme).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.
        new_ref (str): Parametro relativo a nuovo riferimento (`new_ref`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    clean_ref = (new_ref or "").strip()
    if not html_text or not clean_ref or clean_ref.startswith("#"):
        return html_text
    escaped_ref = html.escape(clean_ref)
    updated, count = re.subn(
        r'(<span\s+id=["\']doc-ref["\'][^>]*>).*?(</span>)',
        lambda m: f"{m.group(1)}{escaped_ref}{m.group(2)}",
        html_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if count == 0:
        for placeholder in (
            "-- (In attesa di salvataggio)",
            "-- (Pending save)",
            "-- (Ausstehend)",
            "-- (En attente d'enregistrement)",
            "-- (Pendiente de guardar)",
        ):
            updated = updated.replace(placeholder, escaped_ref)
    return updated


class GeneratorPreviewMixin:
    """Mixin funzionale `GeneratorPreviewMixin` per la gestione di generatore anteprima mixin (del modulo Preventivi e Conferme).

    Attributes:
        _use_lightweight_preview (bool): Parametro relativo a utilizzo leggero anteprima (`_use_lightweight_preview`).
    """

    _use_lightweight_preview: bool = False

    def _create_web_view(self) -> QWidget:
        """Costruisce e restituisce web vista (`_create_web_view`) di `GeneratorPreviewMixin`.

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        if self._use_lightweight_preview:
            return _LightweightPreviewView()
        from PyQt6.QtWebEngineWidgets import QWebEngineView
        return QWebEngineView()

    def schedule_preview_update(self) -> None:
        """Avvia, configura o prepara anteprima aggiornamento (`schedule_preview_update`) di `GeneratorPreviewMixin`.
        """
        if getattr(self, "is_loading", False):
            return
        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
            return
        timer = getattr(self, "_preview_debounce_timer", None)
        if timer is not None:
            timer.start()
        else:
            self.update_preview()

    def on_user_field_changed(self, *_args) -> None:
        """Gestisce l'evento o il callback relativo a utente campo modificato (`on_user_field_changed`) di `GeneratorPreviewMixin`.

        Args:
            *_args: Parametro relativo a argomenti (`_args`).
        """
        if getattr(self, "is_loading", False):
            return
        self.mark_dirty()
        self.update_preview()

    def on_user_text_changed(self, *_args) -> None:
        """Gestisce l'evento o il callback relativo a utente testo modificato (`on_user_text_changed`) di `GeneratorPreviewMixin`.

        Args:
            *_args: Parametro relativo a argomenti (`_args`).
        """
        if getattr(self, "is_loading", False):
            return
        self.mark_dirty()
        self.schedule_preview_update()

    def update_preview(self) -> None:
        """Aggiorna e sincronizza anteprima (`update_preview`) di `GeneratorPreviewMixin`."""
        timer = getattr(self, "_preview_debounce_timer", None)
        if timer is not None and timer.isActive():
            timer.stop()
        if getattr(self, "is_loading", False):
            return
        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "has_manual_preview_override", False):
            return
        self._force_regenerate_preview()

    def _force_regenerate_preview(self) -> None:
        """Esegue l'operazione di forzatura regenerate anteprima (`_force_regenerate_preview`) di `GeneratorPreviewMixin`.
        """
        if is_http_thin_client():
            try:
                CatalogHttpCache.load_all()
                doc = self.build_domain_document(None, for_preview=True)
                ctx = DocumentContextBuilder(RemoteConfigurationRepository()).build(doc)
                html_out = get_document_service_client().render_html(ctx, template_name="live_preview.html")
                self._current_preview_html = html_out
                self.right_panel.setHtml(html_out)
                self.right_panel._last_auto_html = html_out
            except ValueError as e:
                self.right_panel.setHtml(f"<h3>Validation Error: {html.escape(str(e))}</h3>")
            except Exception as e:
                self._current_preview_html = ""
                self.right_panel.setHtml(f"<p>Error rendering preview: {html.escape(str(e))}</p>")
            return

        from core.db.engine import get_session
        from features.quotes.persistence.repository import SQLAlchemyConfigurationRepository

        session = get_session()
        try:
            doc = self.build_domain_document(session, for_preview=True)
            config = SQLAlchemyConfigurationRepository(session)
            renderer = DocumentRenderingService(config)
            html_out = renderer.render_html(
                doc, resource_path("templates/live_preview.html")
            )
            self._current_preview_html = html_out
            self.right_panel.setHtml(html_out)
            self.right_panel._last_auto_html = html_out
        except ValueError as e:
            self.right_panel.setHtml(f"<h3>Validation Error: {html.escape(str(e))}</h3>")
        except Exception as e:
            self._current_preview_html = ""
            self.right_panel.setHtml(f"<p>Error rendering preview: {html.escape(str(e))}</p>")
        finally:
            session.close()

    def patch_preview_document_reference(self, new_ref: str) -> None:
        """Esegue l'operazione di aggiornamento parziale anteprima documento riferimento (`patch_preview_document_reference`) di `GeneratorPreviewMixin`.

        Args:
            new_ref (str): Parametro relativo a nuovo riferimento (`new_ref`).
        """
        clean_ref = (new_ref or "").strip()
        if not clean_ref or clean_ref.startswith("#"):
            return

        current = getattr(self, "_current_preview_html", "") or ""
        if current:
            self._current_preview_html = patch_document_reference_in_html(current, clean_ref)

        if hasattr(self, "right_panel"):
            if hasattr(self.right_panel, "html"):
                # Lightweight / dummy web view in tests
                self.right_panel.setHtml(self._current_preview_html)
            else:
                js_ref = json.dumps(clean_ref)
                self._run_preview_js(
                    f"(function(){{ var el = document.getElementById('doc-ref'); if (el) el.textContent = {js_ref}; }})();"
                )

    def _run_preview_js(self, js: str) -> None:
        """Esegue la procedura di anteprima JavaScript (`_run_preview_js`) di `GeneratorPreviewMixin`.

        Args:
            js (str): Parametro relativo a JavaScript (`js`).
        """
        if hasattr(self, "right_panel") and hasattr(self.right_panel, "page"):
            try:
                page = self.right_panel.page()
                if page and hasattr(page, "runJavaScript"):
                    page.runJavaScript(js)
            except Exception as exc:
                logger.debug("Preview runJavaScript error ignored: %s", exc)

    def _exec_preview_command(self, cmd: str) -> None:
        """Esegue l'operazione di esecuzione anteprima comando (`_exec_preview_command`) di `GeneratorPreviewMixin`.

        Args:
            cmd (str): Parametro relativo a comando (`cmd`).
        """
        self._run_preview_js(f"document.execCommand('{cmd}', false, null);")

    def sync_live_preview_html(self) -> str:
        """Aggiorna e sincronizza in tempo reale anteprima HTML (`sync_live_preview_html`) di `GeneratorPreviewMixin`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not hasattr(self, "right_panel") or not hasattr(self.right_panel, "page"):
            return getattr(self, "_current_preview_html", "")

        try:
            page = self.right_panel.page()
            if not page or not hasattr(page, "toHtml"):
                return getattr(self, "_current_preview_html", "")

            loop = QEventLoop()
            result = {"html": getattr(self, "_current_preview_html", ""), "done": False}

            def _cb(content: str) -> None:
                """Esegue l'operazione di callback (`_cb`) di `GeneratorPreviewMixin`.

                Args:
                    content (str): Parametro relativo a contenuto (`content`).
                """
                result["html"] = content
                result["done"] = True
                loop.quit()

            QTimer.singleShot(1500, loop.quit)
            page.toHtml(_cb)
            if not result["done"]:
                loop.exec()

            raw_html = result["html"]
            for attr in (
                ' contenteditable="true"',
                ' contenteditable="false"',
                'contenteditable="true"',
                'contenteditable="false"',
                'outline: 2px dashed rgb(2, 132, 199);',
                'outline: none;',
                'outline-offset: 4px;',
                'cursor: text;',
                'cursor: default;',
            ):
                raw_html = raw_html.replace(attr, "")
            if raw_html.strip():
                if isinstance(self.right_panel, _LightweightPreviewView):
                    last_auto = getattr(self.right_panel, "_last_auto_html", None)
                    curr = getattr(self, "_current_preview_html", "")
                    if last_auto is not None and raw_html == last_auto and curr and curr != raw_html:
                        return curr
                    self._current_preview_html = raw_html
                else:
                    body_text = re.sub(
                        r"(?is)<head[^>]*>.*?</head>|<style[^>]*>.*?</style>|<script[^>]*>.*?</script>|<[^>]+>",
                        "",
                        raw_html,
                    ).strip()
                    if body_text:
                        self._current_preview_html = raw_html
            return getattr(self, "_current_preview_html", "")
        except Exception:
            return getattr(self, "_current_preview_html", "")

    def _on_toggle_edit_preview(self, checked: bool) -> None:
        """Gestisce l'evento o il callback relativo a commutazione campo di modifica anteprima (`_on_toggle_edit_preview`) di `GeneratorPreviewMixin`.

        Args:
            checked (bool): Parametro relativo a checked (`checked`).
        """
        self.is_manual_preview_editing = checked
        if hasattr(self, "format_bold_btn"):
            self.format_bold_btn.setVisible(checked)
        if hasattr(self, "format_italic_btn"):
            self.format_italic_btn.setVisible(checked)
        if hasattr(self, "format_underline_btn"):
            self.format_underline_btn.setVisible(checked)
        if hasattr(self, "format_list_btn"):
            self.format_list_btn.setVisible(checked)
        if hasattr(self, "reset_preview_btn"):
            self.reset_preview_btn.setVisible(checked or getattr(self, "has_manual_preview_override", False))

        if checked:
            timer = getattr(self, "_preview_debounce_timer", None)
            if timer is not None and timer.isActive():
                timer.stop()
                self._force_regenerate_preview()
            self.has_manual_preview_override = True
            self._web_view_dirty = True
            if hasattr(self, "mark_dirty"):
                self.mark_dirty()
            self.preview_mode_lbl.setText(self.tr("✏️ Modifica Manuale ATTIVA (Scrivi direttamente nel testo)"))
            self.preview_mode_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #d97706;")
            self.edit_preview_btn.setText(self.tr("Blocca Modifiche"))
            self.edit_preview_btn.setStyleSheet(
                "background-color: #fef08a; color: #854d0e; font-weight: bold; border-radius: 4px; padding: 4px 10px;"
            )
            js = """
            document.body.contentEditable = 'true';
            document.body.style.outline = '2px dashed #0284c7';
            document.body.style.outlineOffset = '4px';
            document.body.style.cursor = 'text';
            """
            self._run_preview_js(js)
        else:
            self.preview_mode_lbl.setText(self.tr("🔒 Modifiche Manuali Conservate"))
            self.preview_mode_lbl.setStyleSheet("font-size: 11px; font-weight: bold; color: #0284c7;")
            self.edit_preview_btn.setText(self.tr("Modifica sul Posto"))
            self.edit_preview_btn.setStyleSheet("padding: 4px 10px; font-weight: normal;")
            js = """
            document.body.contentEditable = 'false';
            document.body.style.outline = 'none';
            document.body.style.cursor = 'default';
            """
            self._run_preview_js(js)
            self.sync_live_preview_html()
            self._web_view_dirty = False
            if hasattr(self, "mark_dirty"):
                self.mark_dirty()

    def _on_reset_preview_from_form(self) -> None:
        """Gestisce l'evento o il callback relativo a reimpostazione anteprima da modulo UI (`_on_reset_preview_from_form`) di `GeneratorPreviewMixin`.
        """
        reply = QMessageBox.question(
            self,
            self.tr("Ripristina Anteprima"),
            self.tr("Vuoi annullare tutte le modifiche manuali sul testo e rigenerare l'anteprima dai dati del modulo?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.is_manual_preview_editing = False
        self.has_manual_preview_override = False
        self._web_view_dirty = False
        self.loaded_sec_snapshots = {}
        self.loaded_custom_sections = []
        self.edit_preview_btn.setChecked(False)
        if hasattr(self, "format_bold_btn"):
            self.format_bold_btn.setVisible(False)
        if hasattr(self, "format_italic_btn"):
            self.format_italic_btn.setVisible(False)
        if hasattr(self, "format_underline_btn"):
            self.format_underline_btn.setVisible(False)
        if hasattr(self, "format_list_btn"):
            self.format_list_btn.setVisible(False)
        if hasattr(self, "reset_preview_btn"):
            self.reset_preview_btn.setVisible(False)
        self.preview_mode_lbl.setText(self.tr("🟢 Sincronizzato con modulo"))
        self.preview_mode_lbl.setStyleSheet("font-size: 11px; color: #16a34a; font-weight: bold;")
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
        self._force_regenerate_preview()
