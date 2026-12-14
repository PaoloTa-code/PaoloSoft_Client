"""Modulo `features/quotes/ui/generator/preview_controller.py` dedicato a anteprima controller (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import html
import json
import logging
import re
from typing import Any, Optional

logger = logging.getLogger(__name__)
from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QWidget

from api_sdk.client import get_shared_api_client
from api_sdk.remote_catalogs import CatalogHttpCache
from core.paths import resource_path
from core.service_ports import get_document_service_client
from features.quotes.domain.enums import DocumentKind
from features.quotes.domain.value_objects import Language, OfferValidity
from features.quotes.remote_mapper import RemoteConfigurationRepository, document_to_api_payload
from features.quotes.rendering import DocumentContextBuilder, DocumentRenderingService
from features.quotes.ui.generator.html_override_parser import (
    compute_section_is_modified,
    inspect_sections_in_html,
    patch_payment_link_in_html,
    remove_section_from_html,
    render_city_tax_html,
    render_payment_link_box_html,
    render_section_item_html,
    reorder_sections_in_html,
    upsert_city_tax_in_html,
    upsert_section_in_html,
)
from core.ui_ports import extract_clipboard_plain_text


class _LightweightPreviewPage:
    """Classe `_LightweightPreviewPage` che rappresenta e gestisce leggero anteprima pagina (del modulo Preventivi e Conferme).

    Attributes:
        _view: Parametro relativo a vista (`_view`).
        last_js (str): Ultimo snippet JavaScript eseguito sulla pagina leggera.
    """

    def __init__(self, view: "_LightweightPreviewView") -> None:
        """Inizializza una nuova istanza di `_LightweightPreviewPage` configurando lo stato interno e le dipendenze.

        Args:
            view ('_LightweightPreviewView'): Parametro relativo a vista (`view`).
        """
        self._view = view
        self.last_js: str = ""

    def runJavaScript(self, _js: str) -> None:
        """Esegue l'operazione di esecuzione java script (`runJavaScript`) di `_LightweightPreviewPage`.

        Args:
            _js (str): Parametro relativo a JavaScript (`_js`).
        """
        self.last_js = _js or ""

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

        Abilita il supporto clipboard e menu contestuale Incolla/Copia/Taglia nella vista anteprima.

        Returns:
            QWidget: Istanza di `QWidget` risultante dall'esecuzione.
        """
        if self._use_lightweight_preview:
            view = _LightweightPreviewView()
            view.setProperty("paolosoft_editable_preview", False)
            view._paolosoft_paste_handler = self._paste_clipboard_into_preview
            return view

        from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
        from PyQt6.QtWebEngineWidgets import QWebEngineView

        owner = self

        class _EditablePreviewWebEngineView(QWebEngineView):
            """Sottoclasse `QWebEngineView` con menu contestuale e supporto completo agli appunti (`_EditablePreviewWebEngineView`)."""

            def contextMenuEvent(self, event) -> None:
                """Mostra un menu contestuale coerente con la modalità di modifica sul posto e gli appunti (`contextMenuEvent`).

                Args:
                    event: Evento `QContextMenuEvent` ricevuto dalla vista web.
                """
                page = self.page()
                if page is None:
                    super().contextMenuEvent(event)
                    return

                menu = QMenu(self)
                is_editing = bool(self.property("paolosoft_editable_preview"))
                if is_editing:
                    cut_act = menu.addAction(self.tr("Taglia"))
                    cut_act.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.Cut))

                    copy_act = menu.addAction(self.tr("Copia"))
                    copy_act.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.Copy))

                    paste_act = menu.addAction(self.tr("Incolla"))
                    paste_act.setEnabled(bool(extract_clipboard_plain_text()))
                    paste_act.triggered.connect(lambda: owner._paste_clipboard_into_preview())

                    menu.addSeparator()
                    sel_all_act = menu.addAction(self.tr("Seleziona tutto"))
                    sel_all_act.triggered.connect(
                        lambda: page.triggerAction(QWebEnginePage.WebAction.SelectAll)
                    )

                    menu.addSeparator()
                    undo_act = menu.addAction(self.tr("Annulla"))
                    undo_act.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.Undo))

                    redo_act = menu.addAction(self.tr("Ripeti"))
                    redo_act.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.Redo))
                else:
                    copy_act = menu.addAction(self.tr("Copia"))
                    copy_act.triggered.connect(lambda: page.triggerAction(QWebEnginePage.WebAction.Copy))

                    sel_all_act = menu.addAction(self.tr("Seleziona tutto"))
                    sel_all_act.triggered.connect(
                        lambda: page.triggerAction(QWebEnginePage.WebAction.SelectAll)
                    )

                try:
                    menu.exec(event.globalPos())
                finally:
                    menu.deleteLater()

        view = _EditablePreviewWebEngineView()
        settings = view.settings()
        if settings is not None:
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanAccessClipboard, True)
            settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanPaste, True)
        view.setProperty("paolosoft_editable_preview", False)
        view._paolosoft_paste_handler = self._paste_clipboard_into_preview
        return view

    def _paste_clipboard_into_preview(self) -> bool:
        """Incolla testo semplice pulito dagli appunti nell'anteprima quando la modifica sul posto è attiva (`_paste_clipboard_into_preview`).

        Returns:
            bool: `True` se del testo è stato incollato nell'anteprima, `False` altrimenti.
        """
        if not getattr(self, "is_manual_preview_editing", False):
            return False

        text = extract_clipboard_plain_text(QApplication.clipboard())
        if not text:
            return False

        if hasattr(self, "right_panel") and isinstance(self.right_panel, _LightweightPreviewView):
            escaped_html = html.escape(text).replace("\n", "<br>")
            cur = getattr(self.right_panel, "html", "") or getattr(self, "_current_preview_html", "") or ""
            if "</body>" in cur.lower():
                updated = re.sub(
                    r"(?i)</body>",
                    lambda _m: f"<span>{escaped_html}</span></body>",
                    cur,
                    count=1,
                )
            else:
                updated = f"{cur}<span>{escaped_html}</span>"
            self.right_panel.setHtml(updated)
            self._current_preview_html = updated
        else:
            js_text = json.dumps(text)
            js = f"""
            (function(txt) {{
                if (!document.body || document.body.contentEditable !== 'true') return;
                try {{
                    if (document.execCommand('insertText', false, txt)) {{
                        return;
                    }}
                }} catch (e) {{}}
                try {{
                    var sel = window.getSelection();
                    if (sel && sel.rangeCount > 0) {{
                        var range = sel.getRangeAt(0);
                        range.deleteContents();
                        var frag = document.createDocumentFragment();
                        var lines = txt.split('\\n');
                        for (var i = 0; i < lines.length; i++) {{
                            if (i > 0) frag.appendChild(document.createElement('br'));
                            frag.appendChild(document.createTextNode(lines[i]));
                        }}
                        var lastNode = frag.lastChild;
                        range.insertNode(frag);
                        if (lastNode) {{
                            range.setStartAfter(lastNode);
                            range.collapse(true);
                            sel.removeAllRanges();
                            sel.addRange(range);
                        }}
                    }}
                }} catch (e) {{}}
            }})({js_text});
            """
            self._run_preview_js(js)

        self._web_view_dirty = True
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
        return True

    def _apply_preview_edit_mode_js(self, enabled: bool) -> None:
        """Applica via JavaScript lo stato `contentEditable` e lo stile bordo dell'anteprima (`_apply_preview_edit_mode_js`).

        Args:
            enabled (bool): `True` per attivare la modifica sul posto, `False` per disattivarla.
        """
        if enabled:
            js = """
            document.body.contentEditable = 'true';
            document.body.style.outline = '2px dashed #0284c7';
            document.body.style.outlineOffset = '4px';
            document.body.style.cursor = 'text';
            """
        else:
            js = """
            document.body.contentEditable = 'false';
            document.body.style.outline = 'none';
            document.body.style.cursor = 'default';
            """
        self._run_preview_js(js)

    def _apply_patched_preview_html(self, patched_html: str) -> None:
        """Applica un HTML modificato selettivamente all'anteprima mantenendo l'eventuale modalità di modifica attiva (`_apply_patched_preview_html`).

        Args:
            patched_html (str): HTML risultante dal patching selettivo.
        """
        self._current_preview_html = patched_html
        self._web_view_dirty = False
        if not hasattr(self, "right_panel") or self.right_panel is None:
            return

        still_editing = bool(getattr(self, "is_manual_preview_editing", False))
        if still_editing and hasattr(self.right_panel, "loadFinished"):
            panel = self.right_panel

            def _reapply_edit_mode(_ok: bool = True) -> None:
                """Riattiva `contentEditable` dopo il ricaricamento del DOM nella vista web (`_reapply_edit_mode`).

                Args:
                    _ok (bool): Esito caricamento segnalato da `loadFinished`.
                """
                try:
                    panel.loadFinished.disconnect(_reapply_edit_mode)
                except (TypeError, RuntimeError):
                    pass
                if getattr(self, "is_manual_preview_editing", False):
                    self._apply_preview_edit_mode_js(True)

            panel.loadFinished.connect(_reapply_edit_mode)

        self.right_panel.setHtml(patched_html)
        self.right_panel._last_auto_html = patched_html

    def _get_preview_template_labels(self, lang: Language) -> dict[str, Any]:
        """Recupera le etichette localizzate del documento per la lingua indicata (`_get_preview_template_labels`).

        Args:
            lang (Language): Lingua del documento corrente.

        Returns:
            dict[str, Any]: Dizionario di etichette localizzate dal catalogo JSON.
        """
        return DocumentContextBuilder(None)._get_labels(lang)

    def _lookup_template_section(
        self,
        *,
        sec_id: Optional[int] = None,
        internal_name: Optional[str] = None,
    ) -> Any:
        """Carica una singola `TemplateSection` originale da `CatalogHttpCache` o database locale (`_lookup_template_section`).

        Args:
            sec_id (Optional[int]): Identificativo opzionale della sezione catalogo.
            internal_name (Optional[str]): Nome interno opzionale della sezione catalogo.

        Returns:
            Any: Istanza `TemplateSection` (ORM o DTO remoto) oppure `None`.
        """
        items = CatalogHttpCache.get_items("template_sections")
        if sec_id:
            found = next((s for s in items if s.id == sec_id), None)
            if found is not None:
                return found
        if internal_name:
            return next((s for s in items if s.internal_name == internal_name), None)
        return None

    def _load_all_catalog_sections_by_id(self) -> dict[int, Any]:
        """Carica tutte le `TemplateSection` del catalogo indicizzate per ID (`_load_all_catalog_sections_by_id`).

        Returns:
            dict[int, Any]: Mappa `{section_id: TemplateSection}` utilizzabile fuori sessione.
        """
        return {
            int(s.id): s
            for s in CatalogHttpCache.get_items("template_sections")
            if getattr(s, "id", None) is not None
        }

    def _get_ordered_catalog_section_ids(self) -> list[int]:
        """Restituisce l'ordine corrente degli ID sezione nel pannello sinistro seguito da `Scadenza Offerta` (`_get_ordered_catalog_section_ids`).

        Returns:
            list[int]: Elenco ordinato di ID sezione catalogo.
        """
        ordered = [
            int(it.sec_id)
            for it in getattr(self, "sec_items", ())
            if getattr(it, "sec_id", None) and getattr(it, "internal_name", "") != "Tassa Soggiorno"
        ]
        exp_sec = self._lookup_template_section(internal_name="Scadenza Offerta")
        if exp_sec is not None and getattr(exp_sec, "id", None):
            exp_id = int(exp_sec.id)
            if exp_id not in ordered:
                ordered.append(exp_id)
        return ordered

    def _sync_payment_link_to_preview(self) -> None:
        """Sincronizza il riquadro Link di Pagamento nell'anteprima sia in modalità automatica sia dopo modifiche manuali (`_sync_payment_link_to_preview`)."""
        if getattr(self, "is_loading", False):
            return
        is_manual = bool(
            getattr(self, "is_manual_preview_editing", False)
            or getattr(self, "has_manual_preview_override", False)
        )
        if not is_manual:
            self.update_preview()
            return

        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "_web_view_dirty", False):
            self.sync_live_preview_html()

        current_html = getattr(self, "_current_preview_html", "") or ""
        if not current_html.strip():
            return

        is_quote = self.current_mode.kind == DocumentKind.QUOTATION
        is_checked = bool(hasattr(self, "payment_link_check") and self.payment_link_check.isChecked())
        raw_url = (
            self.payment_link_url_edit.text().strip()
            if hasattr(self, "payment_link_url_edit")
            else ""
        )
        safe_url = raw_url if raw_url.lower().startswith(("https://", "http://")) else ""

        box_html: Optional[str] = None
        if is_quote and is_checked and safe_url:
            lang = Language(self.lang_combo.currentText() or "IT")
            labels = self._get_preview_template_labels(lang)
            try:
                gateway_name = (
                    self._resolve_active_gateway_name()
                    if hasattr(self, "_resolve_active_gateway_name")
                    else "Teya"
                ) or "Teya"
            except Exception:
                gateway_name = "Teya"
            pay_amount = (
                float(self.payment_link_amount_spin.value() or 0.0)
                if hasattr(self, "payment_link_amount_spin")
                else 0.0
            )
            body_tpl = labels.get(
                "online_payment_body",
                "Per confermare la prenotazione, puoi effettuare il pagamento sicuro di {amount} euro tramite il nostro gateway certificato {gateway_name}:",
            )
            online_body = body_tpl.format(
                amount=f"{pay_amount:.2f}",
                gateway_name=gateway_name,
            )
            box_html = render_payment_link_box_html(
                title=labels.get("online_payment_title", "Pagamento Online con Carta di Credito"),
                body=online_body,
                cta=labels.get("online_payment_cta", "Paga Online Ora"),
                payment_url=safe_url,
            )

        patched = patch_payment_link_in_html(current_html, box_html)
        if patched != current_html:
            self._apply_patched_preview_html(patched)

    def _sync_section_toggle_to_preview(
        self,
        *,
        sec_id: int,
        internal_name: str,
        is_checked: bool,
        sec_comp: Any = None,
    ) -> None:
        """Sincronizza spunta/deselezione di una sezione ripristinando il testo originale dal DB al reinserimento (`_sync_section_toggle_to_preview`).

        Args:
            sec_id (int): Identificativo univoco della `TemplateSection`.
            internal_name (str): Nome interno della sezione.
            is_checked (bool): Nuovo stato della casella di spunta.
            sec_comp (Any): Eventuale `SectionRowComponent` associato per azzerare il badge di modifica.
        """
        if getattr(self, "is_loading", False):
            return

        snapshots = getattr(self, "loaded_sec_snapshots", None)
        prev_snap = snapshots.pop(sec_id, None) if isinstance(snapshots, dict) else None
        if sec_comp is not None and hasattr(sec_comp, "set_modified"):
            sec_comp.set_modified(False)

        is_manual = bool(
            getattr(self, "is_manual_preview_editing", False)
            or getattr(self, "has_manual_preview_override", False)
        )
        if not is_manual:
            self.update_preview()
            return

        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "_web_view_dirty", False):
            self.sync_live_preview_html()

        current_html = getattr(self, "_current_preview_html", "") or ""
        if not current_html.strip():
            return

        tpl_sec = self._lookup_template_section(sec_id=sec_id, internal_name=internal_name)
        eff_internal = (
            internal_name
            or (getattr(tpl_sec, "internal_name", "") if tpl_sec is not None else "")
            or ""
        )
        lang = Language(self.lang_combo.currentText() or "IT")
        orig_title = tpl_sec.get_localized("title", lang) if tpl_sec is not None else ""
        fallback_titles = tuple(
            t for t in ((prev_snap or {}).get("title"), orig_title) if t
        )

        if not is_checked:
            if eff_internal == "Tassa Soggiorno":
                patched = upsert_city_tax_in_html(current_html, None)
            else:
                patched = remove_section_from_html(
                    current_html,
                    section_id=sec_id,
                    internal_name=eff_internal,
                    fallback_titles=fallback_titles,
                )
        else:
            if tpl_sec is None:
                return
            orig_content = tpl_sec.get_localized("content_text", lang) or ""
            if eff_internal == "Scadenza Offerta" and hasattr(self, "exp_datetime"):
                orig_content = DocumentContextBuilder.apply_validity_placeholders(
                    orig_content,
                    self.exp_datetime.date().toPyDate(),
                    self.exp_datetime.time().toPyTime(),
                )
            if eff_internal == "Tassa Soggiorno":
                ct_html = render_city_tax_html(
                    section_id=int(tpl_sec.id),
                    internal_name=eff_internal,
                    content=orig_content,
                )
                patched = upsert_city_tax_in_html(current_html, ct_html)
            else:
                sec_html = render_section_item_html(
                    section_id=int(tpl_sec.id),
                    internal_name=eff_internal,
                    title=orig_title,
                    content=orig_content,
                )
                labels = self._get_preview_template_labels(lang)
                patched = upsert_section_in_html(
                    current_html,
                    section_id=int(tpl_sec.id),
                    internal_name=eff_internal,
                    section_html=sec_html,
                    ordered_section_ids=self._get_ordered_catalog_section_ids(),
                    conditions_title=labels.get("conditions_title", "Condizioni e Politiche"),
                    fallback_titles=fallback_titles,
                )

        if patched != current_html:
            self._apply_patched_preview_html(patched)

    def _sync_section_order_to_preview(self) -> None:
        """Sincronizza il nuovo ordine delle sezioni nell'anteprima anche in presenza di modifiche manuali (`_sync_section_order_to_preview`)."""
        if getattr(self, "is_loading", False):
            return
        is_manual = bool(
            getattr(self, "is_manual_preview_editing", False)
            or getattr(self, "has_manual_preview_override", False)
        )
        if not is_manual:
            self.update_preview()
            return

        if getattr(self, "is_manual_preview_editing", False) or getattr(self, "_web_view_dirty", False):
            self.sync_live_preview_html()

        current_html = getattr(self, "_current_preview_html", "") or ""
        if not current_html.strip():
            return

        patched = reorder_sections_in_html(
            current_html,
            self._get_ordered_catalog_section_ids(),
        )
        if patched != current_html:
            self._apply_patched_preview_html(patched)

    def _sync_section_states_from_preview_html(self) -> None:
        """Allinea spunte e indicatori di modifica delle sezioni a partire dall'HTML corrente dell'anteprima (`_sync_section_states_from_preview_html`)."""
        raw_html = getattr(self, "_current_preview_html", "") or ""
        if not raw_html.strip():
            return

        info = inspect_sections_in_html(raw_html)
        catalog_by_id = self._load_all_catalog_sections_by_id()
        lang = Language(self.lang_combo.currentText() or "IT")
        validity = (
            OfferValidity(
                expiration_date=self.exp_datetime.date().toPyDate(),
                expiration_time=self.exp_datetime.time().toPyTime(),
            )
            if hasattr(self, "exp_group") and self.exp_group.isChecked() and hasattr(self, "exp_datetime")
            else None
        )
        snapshots = getattr(self, "loaded_sec_snapshots", None)
        if not isinstance(snapshots, dict):
            snapshots = {}
            self.loaded_sec_snapshots = snapshots

        sections_by_id: dict[int, tuple[str, str]] = info["sections_by_id"]
        sections_by_name: dict[str, tuple[str, str]] = info["sections_by_internal_name"]
        has_tpl = bool(info["has_template_structure"])

        for sec_comp in getattr(self, "sec_items", ()):
            sid = int(sec_comp.sec_id)
            tpl_sec = catalog_by_id.get(sid)
            internal = sec_comp.internal_name or (getattr(tpl_sec, "internal_name", "") if tpl_sec else "")

            if internal == "Tassa Soggiorno":
                if info.get("city_tax_is_included") or (
                    hasattr(self, "include_city_tax_check") and self.include_city_tax_check.isChecked()
                ):
                    continue
                if info["has_city_tax"]:
                    ct_content = info["city_tax_content"]
                    is_mod = compute_section_is_modified(
                        template_section=tpl_sec,
                        language=lang,
                        title=tpl_sec.get_localized("title", lang) if tpl_sec else "Tassa di Soggiorno",
                        content=ct_content,
                        validity=validity,
                        internal_name=internal,
                    )
                    sec_comp.set_modified(is_mod)
                    snapshots[sid] = {
                        "lang": lang.code,
                        "title": tpl_sec.get_localized("title", lang) if tpl_sec else "Tassa di Soggiorno",
                        "content": ct_content,
                        "internal_name": internal,
                        "is_modified": is_mod,
                    }
                    if not sec_comp.checkbox.isChecked():
                        prev_b = sec_comp.checkbox.blockSignals(True)
                        sec_comp.checkbox.setChecked(True)
                        sec_comp.checkbox.blockSignals(prev_b)
                elif has_tpl:
                    sec_comp.set_modified(False)
                    snapshots.pop(sid, None)
                    if sec_comp.checkbox.isChecked():
                        prev_b = sec_comp.checkbox.blockSignals(True)
                        sec_comp.checkbox.setChecked(False)
                        sec_comp.checkbox.blockSignals(prev_b)
                continue

            found_pair = sections_by_id.get(sid)
            if found_pair is None and internal:
                found_pair = sections_by_name.get(internal.strip().lower())

            if found_pair is not None:
                parsed_title, parsed_content = found_pair
                is_mod = compute_section_is_modified(
                    template_section=tpl_sec,
                    language=lang,
                    title=parsed_title,
                    content=parsed_content,
                    validity=validity,
                    internal_name=internal,
                )
                sec_comp.set_modified(is_mod)
                snapshots[sid] = {
                    "lang": lang.code,
                    "title": parsed_title,
                    "content": parsed_content,
                    "internal_name": internal,
                    "is_modified": is_mod,
                }
                if not sec_comp.checkbox.isChecked():
                    prev_b = sec_comp.checkbox.blockSignals(True)
                    sec_comp.checkbox.setChecked(True)
                    sec_comp.checkbox.blockSignals(prev_b)
            elif has_tpl:
                sec_comp.set_modified(False)
                snapshots.pop(sid, None)
                if sec_comp.checkbox.isChecked():
                    prev_b = sec_comp.checkbox.blockSignals(True)
                    sec_comp.checkbox.setChecked(False)
                    sec_comp.checkbox.blockSignals(prev_b)

        # Sincronizza anche la sezione speciale Scadenza Offerta se eliminata manualmente
        if has_tpl and hasattr(self, "exp_group"):
            exp_sec = next(
                (s for s in catalog_by_id.values() if getattr(s, "internal_name", "") == "Scadenza Offerta"),
                None,
            )
            if exp_sec is not None:
                exp_id = int(exp_sec.id)
                exp_pair = sections_by_id.get(exp_id) or sections_by_name.get("scadenza offerta")
                if exp_pair is not None:
                    e_title, e_content = exp_pair
                    e_mod = compute_section_is_modified(
                        template_section=exp_sec,
                        language=lang,
                        title=e_title,
                        content=e_content,
                        validity=validity,
                        internal_name="Scadenza Offerta",
                    )
                    snapshots[exp_id] = {
                        "lang": lang.code,
                        "title": e_title,
                        "content": e_content,
                        "internal_name": "Scadenza Offerta",
                        "is_modified": e_mod,
                    }
                    if not self.exp_group.isChecked():
                        prev_e = self.exp_group.blockSignals(True)
                        self.exp_group.setChecked(True)
                        self.exp_group.blockSignals(prev_e)
                elif self.exp_group.isChecked():
                    snapshots.pop(exp_id, None)
                    prev_e = self.exp_group.blockSignals(True)
                    self.exp_group.setChecked(False)
                    self.exp_group.blockSignals(prev_e)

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
        """Rigenera l'anteprima HTML e i totali autorevoli tramite il backend `POST /api/v1/quotes/preview` (`_force_regenerate_preview`).

        In caso di test offline senza server HTTP attivo, esegue il fallback sul rendering
        del microservizio documentale locale preservando l'aggiornamento di pillola totale e badge tassa.
        """
        try:
            CatalogHttpCache.load_all()
            doc = self.build_domain_document(None, for_preview=True)

            html_out: Optional[str] = None
            totals: dict[str, Any] = {}
            use_saved_policy = bool(
                self.loaded_document_id is not None
                and isinstance(getattr(self, "loaded_city_tax_policy", None), dict)
                and self.loaded_city_tax_policy
            )
            try:
                api_payload = document_to_api_payload(doc)
                resp = get_shared_api_client().core.preview_quote(
                    api_payload,
                    use_saved_city_tax_policy=use_saved_policy,
                )
                if isinstance(resp, dict) and resp.get("ok") and isinstance(resp.get("html"), str):
                    html_out = resp["html"]
                    if isinstance(resp.get("totals"), dict):
                        totals = dict(resp["totals"])
            except Exception as backend_exc:
                logger.debug("Backend /api/v1/quotes/preview non disponibile, uso fallback locale: %s", backend_exc)

            if html_out is None:
                ctx = DocumentContextBuilder(RemoteConfigurationRepository()).build(doc)
                html_out = get_document_service_client().render_html(ctx, template_name="live_preview.html")
                totals = {
                    "subtotal": float(getattr(doc, "subtotal", 0.0) or 0.0),
                    "discount_savings": float(getattr(doc, "discount_savings", 0.0) or 0.0),
                    "accommodation_total": float(getattr(doc, "accommodation_total", 0.0) or 0.0),
                    "include_city_tax_in_total": bool(getattr(doc, "include_city_tax_in_total", False)),
                    "city_tax_person_nights": int(getattr(doc, "city_tax_person_nights", 0) or 0),
                    "city_tax_amount": float(getattr(doc, "city_tax_amount", 0.0) or 0.0),
                    "included_city_tax_amount": float(getattr(doc, "included_city_tax_amount", 0.0) or 0.0),
                    "grand_total": float(getattr(doc, "grand_total", 0.0) or 0.0),
                    "gross_total_before_discount": float(getattr(doc, "gross_total_before_discount", 0.0) or 0.0),
                    "city_tax_policy": doc.city_tax_policy.to_dict(),
                    "city_tax_included_statement": str(ctx.get("city_tax_included_statement") or ""),
                    "is_multi_option": bool(getattr(doc, "is_multi_option", False)),
                    "proposal_totals": [
                        {
                            "index": idx,
                            "proposal_with_extras_total": float(p.get("proposal_with_extras_total", 0.0) or 0.0),
                            "city_tax_amount": float(p.get("city_tax_amount", 0.0) or 0.0),
                            "included_city_tax_amount": float(p.get("included_city_tax_amount", 0.0) or 0.0),
                        }
                        for idx, p in enumerate(ctx.get("proposals") or [])
                    ],
                }

            self.last_backend_totals = totals
            is_multi = bool(totals.get("is_multi_option", getattr(doc, "is_multi_option", False)))
            if is_multi and totals.get("proposal_totals"):
                eff_tot = min(
                    float(p.get("proposal_with_extras_total", 0.0) or 0.0)
                    for p in totals["proposal_totals"]
                )
            elif is_multi and doc.rooms and doc.proposal_grand_totals:
                eff_tot = min(doc.proposal_grand_totals)
            else:
                eff_tot = float(totals.get("grand_total", getattr(doc, "grand_total", 0.0)) or 0.0)

            if hasattr(self, "_update_header_summary"):
                self._update_header_summary(grand_total=eff_tot, is_multi_option=is_multi)
            if hasattr(self, "_update_city_tax_summary_ui"):
                self._update_city_tax_summary_ui(totals)

            self._current_preview_html = html_out
            self.right_panel.setHtml(html_out)
            self.right_panel._last_auto_html = html_out
        except ValueError as e:
            self.right_panel.setHtml(f"<h3>Validation Error: {html.escape(str(e))}</h3>")
        except Exception as e:
            self._current_preview_html = ""
            self.right_panel.setHtml(f"<p>Error rendering preview: {html.escape(str(e))}</p>")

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
        if hasattr(self, "right_panel") and self.right_panel is not None:
            self.right_panel.setProperty("paolosoft_editable_preview", bool(checked))
        if hasattr(self, "format_bold_btn"):
            self.format_bold_btn.setVisible(checked)
        if hasattr(self, "format_italic_btn"):
            self.format_italic_btn.setVisible(checked)
        if hasattr(self, "format_underline_btn"):
            self.format_underline_btn.setVisible(checked)
        if hasattr(self, "format_list_btn"):
            self.format_list_btn.setVisible(checked)
        if hasattr(self, "format_paste_btn"):
            self.format_paste_btn.setVisible(checked)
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
            from features.quotes.ui.generator.theme import apply_status_pill_style

            self.preview_mode_lbl.setText(self.tr("Modifica Manuale ATTIVA (scrivi nell'anteprima)"))
            apply_status_pill_style(self.preview_mode_lbl, "warning", compact=True)
            self.edit_preview_btn.setText(self.tr("Blocca Modifiche"))
            self._apply_preview_edit_mode_js(True)
        else:
            from features.quotes.ui.generator.theme import apply_status_pill_style

            self.preview_mode_lbl.setText(self.tr("Modifiche Manuali Conservate"))
            apply_status_pill_style(self.preview_mode_lbl, "info", compact=True)
            self.edit_preview_btn.setText(self.tr("Modifica sul Posto"))
            self._apply_preview_edit_mode_js(False)
            self.sync_live_preview_html()
            self._web_view_dirty = False
            self._sync_section_states_from_preview_html()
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
        if hasattr(self, "right_panel") and self.right_panel is not None:
            self.right_panel.setProperty("paolosoft_editable_preview", False)
        for sec_comp in getattr(self, "sec_items", ()):
            if hasattr(sec_comp, "set_modified"):
                sec_comp.set_modified(False)
        self.edit_preview_btn.setChecked(False)
        if hasattr(self, "format_bold_btn"):
            self.format_bold_btn.setVisible(False)
        if hasattr(self, "format_italic_btn"):
            self.format_italic_btn.setVisible(False)
        if hasattr(self, "format_underline_btn"):
            self.format_underline_btn.setVisible(False)
        if hasattr(self, "format_list_btn"):
            self.format_list_btn.setVisible(False)
        if hasattr(self, "format_paste_btn"):
            self.format_paste_btn.setVisible(False)
        if hasattr(self, "reset_preview_btn"):
            self.reset_preview_btn.setVisible(False)
        from features.quotes.ui.generator.theme import apply_status_pill_style

        self.preview_mode_lbl.setText(self.tr("Sincronizzato con modulo"))
        apply_status_pill_style(self.preview_mode_lbl, "success", compact=True)
        if hasattr(self, "mark_dirty"):
            self.mark_dirty()
        self._force_regenerate_preview()
