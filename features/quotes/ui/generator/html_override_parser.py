"""Modulo `features/quotes/ui/generator/html_override_parser.py` dedicato a HTML sovrascrittura parser e patching selettivo (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from dataclasses import replace
import html
import re
from typing import Any, Optional, Sequence

import lxml.html

from api_sdk.remote_catalogs import CatalogHttpCache
from features.quotes.domain.document import Document
from features.quotes.domain.line_items import SectionLineItem
from features.quotes.domain.value_objects import (
    EndingSnapshot,
    Language,
    OfferValidity,
    PaymentTermsSnapshot,
    RatePlanSnapshot,
)
from features.quotes.rendering.context_builder import DocumentContextBuilder


def _parse_html_root(raw_html: str) -> tuple[Any, bool]:
    """Analizza una stringa HTML UTF-8 preservando il flag documento completo (`_parse_html_root`).

    Args:
        raw_html (str): Sorgente HTML da analizzare.

    Returns:
        tuple[Any, bool]: Coppia `(root_element, is_full_document)`.
    """
    parser = lxml.html.HTMLParser(encoding="utf-8")
    root = lxml.html.fromstring(raw_html.encode("utf-8"), parser=parser)
    stripped = raw_html.lstrip().lower()
    is_full_doc = stripped.startswith("<!doctype") or stripped.startswith("<html")
    return root, is_full_doc


def _parse_html_snippet(snippet_html: str) -> Any:
    """Analizza un singolo frammento HTML UTF-8 in elemento `lxml` (`_parse_html_snippet`).

    Args:
        snippet_html (str): Frammento HTML con un solo elemento radice.

    Returns:
        Any: Elemento `lxml.html.HtmlElement` pronto per l'inserimento nel DOM.
    """
    parser = lxml.html.HTMLParser(encoding="utf-8")
    return lxml.html.fromstring(snippet_html.encode("utf-8"), parser=parser)


def _serialize_html_root(root: Any, *, is_full_doc: bool) -> str:
    """Serializza un albero DOM `lxml.html` in stringa HTML senza alterare gli spazi pre-wrap (`_serialize_html_root`).

    Args:
        root (Any): Elemento radice del DOM.
        is_full_doc (bool): Se `True`, antepone `<!DOCTYPE html>`.

    Returns:
        str: Documento o frammento HTML serializzato.
    """
    if is_full_doc:
        return lxml.html.tostring(
            root,
            encoding="unicode",
            method="html",
            doctype="<!DOCTYPE html>",
        )
    return lxml.html.tostring(root, encoding="unicode", method="html")


def _find_body_container(root: Any) -> Any:
    """Restituisce l'elemento `<body>` del documento oppure la radice stessa per frammenti (`_find_body_container`).

    Args:
        root (Any): Elemento radice del DOM.

    Returns:
        Any: Nodo contenitore principale in cui inserire blocchi di primo livello.
    """
    if getattr(root, "tag", "").lower() == "body":
        return root
    bodies = root.xpath("//body")
    return bodies[0] if bodies else root


def _find_divs_by_class(container: Any, css_class: str) -> list[Any]:
    """Trova tutti i `<div>` che possiedono una specifica classe CSS (`_find_divs_by_class`).

    Args:
        container (Any): Nodo radice o contenitore da interrogare.
        css_class (str): Nome esatto della classe CSS.

    Returns:
        list[Any]: Lista di nodi `<div>` corrispondenti.
    """
    return list(
        container.xpath(
            f".//div[contains(concat(' ', normalize-space(@class), ' '), ' {css_class} ')]"
        )
    )


def _normalize_compare_text(text: Optional[str]) -> str:
    """Normalizza il testo di confronto eliminando differenze di fine riga e spazi finali (`_normalize_compare_text`).

    Args:
        text (Optional[str]): Testo sorgente da normalizzare.

    Returns:
        str: Testo normalizzato per confronti stabili.
    """
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in raw.split("\n")).strip()


def _insert_after(anchor: Any, new_el: Any) -> bool:
    """Inserisce `new_el` subito dopo `anchor` nello stesso genitore DOM (`_insert_after`).

    Args:
        anchor (Any): Nodo esistente di riferimento.
        new_el (Any): Nuovo nodo da inserire.

    Returns:
        bool: `True` se l'inserimento è riuscito.
    """
    parent = anchor.getparent()
    if parent is None:
        return False
    idx = list(parent).index(anchor)
    parent.insert(idx + 1, new_el)
    return True


def _insert_before(anchor: Any, new_el: Any) -> bool:
    """Inserisce `new_el` subito prima di `anchor` nello stesso genitore DOM (`_insert_before`).

    Args:
        anchor (Any): Nodo esistente di riferimento.
        new_el (Any): Nuovo nodo da inserire.

    Returns:
        bool: `True` se l'inserimento è riuscito.
    """
    parent = anchor.getparent()
    if parent is None:
        return False
    idx = list(parent).index(anchor)
    parent.insert(idx, new_el)
    return True


def _replace_node(old_el: Any, new_el: Any) -> bool:
    """Sostituisce `old_el` con `new_el` preservando la posizione nel genitore DOM (`_replace_node`).

    Args:
        old_el (Any): Nodo esistente da sostituire.
        new_el (Any): Nuovo nodo sostitutivo.

    Returns:
        bool: `True` se la sostituzione è riuscita.
    """
    parent = old_el.getparent()
    if parent is None:
        return False
    idx = list(parent).index(old_el)
    parent.remove(old_el)
    parent.insert(idx, new_el)
    return True


def _remove_node(el: Any) -> None:
    """Rimuove un nodo dal proprio genitore DOM se collegato (`_remove_node`).

    Args:
        el (Any): Elemento DOM da rimuovere.
    """
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)


def render_payment_link_box_html(
    *,
    title: str,
    body: str,
    cta: str,
    payment_url: str,
) -> str:
    """Genera il blocco HTML canonico del box Link di Pagamento Online (`render_payment_link_box_html`).

    Args:
        title (str): Titolo del riquadro pagamento online.
        body (str): Testo descrittivo con importo e nome gateway.
        cta (str): Etichetta del pulsante di pagamento.
        payment_url (str): URL HTTP/HTTPS verificato del link di pagamento.

    Returns:
        str: Snippet HTML `<div class="payment-link-box">...</div>` conforme a `live_preview.html`.
    """
    esc_title = html.escape(title or "Pagamento Online con Carta di Credito")
    esc_body = html.escape(body or "")
    esc_cta = html.escape(cta or "Paga Online Ora")
    esc_url = html.escape(payment_url or "", quote=True)
    return (
        '<div class="payment-link-box" style="margin-bottom: 22px; padding: 14px 18px; '
        'background-color: #f0fdf4; border: 1.5px solid #16a34a; border-radius: 8px;">'
        '<h4 style="color: #15803d; font-size: 12.5pt; margin: 0 0 6px 0; '
        f"font-family: Arial, 'Segoe UI', sans-serif;\">💳 {esc_title}</h4>"
        f'<p style="margin: 0 0 10px 0; font-size: 11pt; color: #166534;">{esc_body}</p>'
        '<div style="margin: 6px 0 4px 0;">'
        f'<a href="{esc_url}" style="background-color: #16a34a; color: #ffffff; '
        'padding: 9px 18px; border-radius: 6px; text-decoration: none; font-weight: bold; '
        f'font-size: 11pt; display: inline-block;">💳 {esc_cta}</a>'
        '<span style="font-size: 9.5pt; color: #475569; margin-left: 12px; '
        f'word-break: break-all;">{esc_url}</span>'
        "</div></div>"
    )


def render_section_item_html(
    *,
    section_id: int,
    internal_name: str,
    title: str,
    content: str,
) -> str:
    """Genera il blocco HTML canonico di una sezione clausola (`render_section_item_html`).

    Args:
        section_id (int): Identificativo univoco della `TemplateSection` nel catalogo.
        internal_name (str): Nome interno della sezione.
        title (str): Titolo localizzato della sezione.
        content (str): Contenuto testuale localizzato della sezione.

    Returns:
        str: Snippet HTML `<div class="section-item" ...>...</div>` conforme a `live_preview.html`.
    """
    sid_attr = str(section_id) if section_id and section_id > 0 else ""
    esc_internal = html.escape(internal_name or "", quote=True)
    esc_title = html.escape(title or "")
    esc_content = html.escape(content or "")
    return (
        f'<div class="section-item" data-section-id="{sid_attr}" '
        f'data-internal-name="{esc_internal}" style="margin-bottom: 14px;">'
        '<p class="clause-title" style="font-weight: bold; font-size: 11pt; '
        "font-family: Arial, 'Segoe UI', sans-serif; color: #222222; "
        f'margin: 12px 0 4px 0;"><strong style="font-weight: bold;">{esc_title}</strong></p>'
        '<div class="clause-content" style="white-space: pre-wrap; font-size: 11pt; '
        "font-family: Arial, 'Segoe UI', sans-serif; line-height: 1.4; color: #333333; "
        f'margin: 0 0 10px 0;">{esc_content}</div>'
        "</div>"
    )


def render_city_tax_html(
    *,
    section_id: int,
    internal_name: str,
    content: str,
) -> str:
    """Genera il blocco HTML canonico della Tassa di Soggiorno (`render_city_tax_html`).

    Args:
        section_id (int): Identificativo univoco della `TemplateSection` Tassa di Soggiorno.
        internal_name (str): Nome interno della sezione (`'Tassa Soggiorno'`).
        content (str): Testo localizzato della tassa di soggiorno.

    Returns:
        str: Snippet HTML `<div class="city-tax" ...>...</div>` conforme a `live_preview.html`.
    """
    sid_attr = str(section_id) if section_id and section_id > 0 else ""
    esc_internal = html.escape(internal_name or "Tassa Soggiorno", quote=True)
    esc_content = html.escape(content or "")
    return (
        f'<div class="city-tax" data-section-id="{sid_attr}" '
        f'data-internal-name="{esc_internal}" style="text-align: right; margin-bottom: 22px;">'
        '<p class="city-tax-text" style="font-style: italic; color: #555555; margin: 0;">'
        f"<em>* {esc_content}</em></p></div>"
    )


def patch_payment_link_in_html(raw_html: str, payment_box_html: Optional[str]) -> str:
    """Inserisce, aggiorna o rimuove selettivamente il box Link di Pagamento nell'HTML preservando le modifiche manuali (`patch_payment_link_in_html`).

    Args:
        raw_html (str): HTML corrente dell'anteprima (anche modificato manualmente).
        payment_box_html (Optional[str]): Nuovo snippet `<div class="payment-link-box">...</div>` oppure `None` per rimuoverlo.

    Returns:
        str: HTML aggiornato con tutte le altre modifiche manuali intatte.
    """
    if not (raw_html or "").strip():
        return raw_html
    try:
        root, is_full_doc = _parse_html_root(raw_html)
    except Exception:
        return raw_html

    body = _find_body_container(root)
    existing_boxes = _find_divs_by_class(body, "payment-link-box")

    if not payment_box_html or not payment_box_html.strip():
        if not existing_boxes:
            return raw_html
        for box in existing_boxes:
            _remove_node(box)
        return _serialize_html_root(root, is_full_doc=is_full_doc)

    new_box = _parse_html_snippet(payment_box_html)
    if existing_boxes:
        _replace_node(existing_boxes[0], new_box)
        for dup in existing_boxes[1:]:
            _remove_node(dup)
        return _serialize_html_root(root, is_full_doc=is_full_doc)

    # Inserimento nella posizione canonica del template: dopo .payment, oppure prima di .sections/.ending
    inserted = False
    payment_nodes = _find_divs_by_class(body, "payment")
    if payment_nodes:
        inserted = _insert_after(payment_nodes[-1], new_box)
    if not inserted:
        sections_nodes = _find_divs_by_class(body, "sections")
        if sections_nodes:
            inserted = _insert_before(sections_nodes[0], new_box)
    if not inserted:
        ending_nodes = _find_divs_by_class(body, "ending")
        if ending_nodes:
            inserted = _insert_before(ending_nodes[0], new_box)
    if not inserted:
        city_tax_nodes = _find_divs_by_class(body, "city-tax")
        if city_tax_nodes:
            inserted = _insert_after(city_tax_nodes[-1], new_box)
    if not inserted:
        total_nodes = _find_divs_by_class(body, "total")
        if total_nodes:
            inserted = _insert_after(total_nodes[-1], new_box)
    if not inserted:
        body.append(new_box)

    return _serialize_html_root(root, is_full_doc=is_full_doc)


def upsert_city_tax_in_html(raw_html: str, city_tax_html: Optional[str]) -> str:
    """Inserisce, aggiorna o rimuove selettivamente il blocco `.city-tax` nell'HTML (`upsert_city_tax_in_html`).

    Args:
        raw_html (str): HTML corrente dell'anteprima.
        city_tax_html (Optional[str]): Nuovo snippet `<div class="city-tax">...</div>` oppure `None` per rimuoverlo.

    Returns:
        str: HTML aggiornato preservando le altre modifiche manuali.
    """
    if not (raw_html or "").strip():
        return raw_html
    try:
        root, is_full_doc = _parse_html_root(raw_html)
    except Exception:
        return raw_html

    body = _find_body_container(root)
    existing_nodes = _find_divs_by_class(body, "city-tax")

    if not city_tax_html or not city_tax_html.strip():
        if not existing_nodes:
            return raw_html
        for node in existing_nodes:
            _remove_node(node)
        return _serialize_html_root(root, is_full_doc=is_full_doc)

    new_node = _parse_html_snippet(city_tax_html)
    if existing_nodes:
        _replace_node(existing_nodes[0], new_node)
        for dup in existing_nodes[1:]:
            _remove_node(dup)
        return _serialize_html_root(root, is_full_doc=is_full_doc)

    inserted = False
    total_nodes = _find_divs_by_class(body, "total")
    if total_nodes:
        inserted = _insert_after(total_nodes[-1], new_node)
    if not inserted:
        for cls_name in ("payment", "payment-link-box", "sections", "ending"):
            anchors = _find_divs_by_class(body, cls_name)
            if anchors:
                inserted = _insert_before(anchors[0], new_node)
                break
    if not inserted:
        body.append(new_node)

    return _serialize_html_root(root, is_full_doc=is_full_doc)


def _match_section_element(
    child: Any,
    *,
    section_id: int,
    internal_name: str = "",
    fallback_titles: Sequence[str] = (),
) -> bool:
    """Verifica se un elemento figlio di `.sections` corrisponde a una specifica sezione catalogo (`_match_section_element`).

    Args:
        child (Any): Elemento DOM candidato dentro `<div class="sections">`.
        section_id (int): ID della `TemplateSection`.
        internal_name (str): Nome interno opzionale della sezione.
        fallback_titles (Sequence[str]): Eventuali titoli noti per il fallback se gli attributi `data-*` mancano.

    Returns:
        bool: `True` se l'elemento DOM rappresenta la sezione cercata.
    """
    if not isinstance(getattr(child, "tag", None), str):
        return False
    if child.tag.lower() in ("h1", "h2", "h3"):
        return False

    raw_sid = (child.get("data-section-id") or "").strip()
    if section_id > 0 and raw_sid.isdigit() and int(raw_sid) == section_id:
        return True

    raw_internal = (child.get("data-internal-name") or "").strip()
    if internal_name and raw_internal and raw_internal.lower() == internal_name.strip().lower():
        return True

    if fallback_titles and not raw_sid:
        parsed_title, _ = _parse_section_child(child)
        norm_title = _normalize_compare_text(parsed_title).lower()
        if norm_title:
            norm_targets = {
                _normalize_compare_text(t).lower()
                for t in fallback_titles
                if (t or "").strip()
            }
            if norm_title in norm_targets:
                return True

    return False


def _ensure_sections_container(body: Any, conditions_title: str) -> Any:
    """Individua o crea il contenitore `<div class="sections">` nella posizione canonica (`_ensure_sections_container`).

    Args:
        body (Any): Elemento `<body>` (o radice frammento) del documento.
        conditions_title (str): Intestazione `<h3>` localizzata del blocco condizioni.

    Returns:
        Any: Nodo `<div class="sections">` pronto a ricevere `.section-item`.
    """
    existing = _find_divs_by_class(body, "sections")
    if existing:
        return existing[0]

    esc_heading = html.escape(conditions_title or "Condizioni e Politiche")
    container_html = (
        '<div class="sections" style="margin-bottom: 22px;">'
        '<h3 style="color: #0056b3; font-size: 13pt; '
        "font-family: Arial, 'Segoe UI', sans-serif; "
        'border-bottom: 1px solid #cccccc; padding-bottom: 4px; '
        f'margin-top: 20px; margin-bottom: 10px;">{esc_heading}</h3>'
        "</div>"
    )
    secs_el = _parse_html_snippet(container_html)

    inserted = False
    ending_nodes = _find_divs_by_class(body, "ending")
    if ending_nodes:
        inserted = _insert_before(ending_nodes[0], secs_el)
    if not inserted:
        for cls_name in ("payment-link-box", "payment", "city-tax", "total"):
            anchors = _find_divs_by_class(body, cls_name)
            if anchors:
                inserted = _insert_after(anchors[-1], secs_el)
                break
    if not inserted:
        body.append(secs_el)
    return secs_el


def upsert_section_in_html(
    raw_html: str,
    *,
    section_id: int,
    internal_name: str,
    section_html: str,
    ordered_section_ids: Sequence[int] = (),
    conditions_title: str = "Condizioni e Politiche",
    fallback_titles: Sequence[str] = (),
) -> str:
    """Inserisce o sostituisce selettivamente una sezione catalogo in `.sections` rispettando l'ordine del modulo (`upsert_section_in_html`).

    Args:
        raw_html (str): HTML corrente dell'anteprima.
        section_id (int): ID della `TemplateSection` da inserire o ripristinare.
        internal_name (str): Nome interno della sezione.
        section_html (str): Snippet HTML `<div class="section-item" ...>...</div>`.
        ordered_section_ids (Sequence[int]): Ordine corrente degli ID sezione nel pannello sinistro.
        conditions_title (str): Titolo `<h3>` da usare qualora `.sections` debba essere creato ex novo.
        fallback_titles (Sequence[str]): Titoli opzionali di fallback per individuare una sezione priva di `data-section-id`.

    Returns:
        str: HTML aggiornato con tutte le altre modifiche manuali e sezioni personalizzate preservate.
    """
    if not (raw_html or "").strip() or not (section_html or "").strip():
        return raw_html
    try:
        root, is_full_doc = _parse_html_root(raw_html)
    except Exception:
        return raw_html

    body = _find_body_container(root)
    secs_container = _ensure_sections_container(body, conditions_title)
    new_el = _parse_html_snippet(section_html)

    matches = [
        child
        for child in list(secs_container)
        if _match_section_element(
            child,
            section_id=section_id,
            internal_name=internal_name,
            fallback_titles=fallback_titles,
        )
    ]
    if matches:
        _replace_node(matches[0], new_el)
        for dup in matches[1:]:
            _remove_node(dup)
        return _serialize_html_root(root, is_full_doc=is_full_doc)

    # Inserimento ordinato in base a ordered_section_ids (le sezioni custom senza data-section-id restano in coda)
    rank_map = {int(sid): idx for idx, sid in enumerate(ordered_section_ids) if sid}
    target_rank = rank_map.get(int(section_id), len(rank_map))
    inserted = False
    for child in list(secs_container):
        if not isinstance(getattr(child, "tag", None), str) or child.tag.lower() in ("h1", "h2", "h3"):
            continue
        raw_sid = (child.get("data-section-id") or "").strip()
        if raw_sid.isdigit() and int(raw_sid) > 0:
            child_rank = rank_map.get(int(raw_sid), len(rank_map) + 1)
            if child_rank > target_rank:
                inserted = _insert_before(child, new_el)
                break
        else:
            # Sezione custom aggiunta manualmente: inseriamo le sezioni catalogo prima delle sezioni custom finali
            inserted = _insert_before(child, new_el)
            break

    if not inserted:
        secs_container.append(new_el)

    return _serialize_html_root(root, is_full_doc=is_full_doc)


def remove_section_from_html(
    raw_html: str,
    *,
    section_id: int,
    internal_name: str = "",
    fallback_titles: Sequence[str] = (),
) -> str:
    """Rimuove selettivamente una sezione da `.sections` preservando tutte le altre modifiche manuali (`remove_section_from_html`).

    Se il contenitore `.sections` rimane senza alcuna clausola residua (solo intestazione `<h3>`),
    rimuove in modo pulito anche il contenitore vuoto.

    Args:
        raw_html (str): HTML corrente dell'anteprima.
        section_id (int): ID della `TemplateSection` da rimuovere.
        internal_name (str): Nome interno opzionale della sezione.
        fallback_titles (Sequence[str]): Titoli opzionali di fallback per individuare nodi senza `data-section-id`.

    Returns:
        str: HTML aggiornato senza la sezione deselezionata.
    """
    if not (raw_html or "").strip():
        return raw_html
    try:
        root, is_full_doc = _parse_html_root(raw_html)
    except Exception:
        return raw_html

    body = _find_body_container(root)
    secs_containers = _find_divs_by_class(body, "sections")
    if not secs_containers:
        return raw_html

    removed_any = False
    for secs_container in list(secs_containers):
        for child in list(secs_container):
            if _match_section_element(
                child,
                section_id=section_id,
                internal_name=internal_name,
                fallback_titles=fallback_titles,
            ):
                _remove_node(child)
                removed_any = True

        remaining_items = [
            ch
            for ch in secs_container
            if isinstance(getattr(ch, "tag", None), str)
            and ch.tag.lower() not in ("h1", "h2", "h3")
        ]
        if removed_any and not remaining_items:
            _remove_node(secs_container)

    if not removed_any:
        return raw_html
    return _serialize_html_root(root, is_full_doc=is_full_doc)


def reorder_sections_in_html(raw_html: str, ordered_section_ids: Sequence[int]) -> str:
    """Riordina gli elementi `.section-item` catalogo dentro `.sections` preservandone il contenuto modificato (`reorder_sections_in_html`).

    Args:
        raw_html (str): HTML corrente dell'anteprima.
        ordered_section_ids (Sequence[int]): Ordine desiderato degli ID delle sezioni catalogo.

    Returns:
        str: HTML con le sezioni riordinate e tutte le modifiche manuali intatte.
    """
    if not (raw_html or "").strip() or not ordered_section_ids:
        return raw_html
    try:
        root, is_full_doc = _parse_html_root(raw_html)
    except Exception:
        return raw_html

    body = _find_body_container(root)
    secs_containers = _find_divs_by_class(body, "sections")
    if not secs_containers:
        return raw_html

    secs_container = secs_containers[0]
    rank_map = {int(sid): idx for idx, sid in enumerate(ordered_section_ids) if sid}
    headings: list[Any] = []
    catalog_nodes: list[tuple[int, int, Any]] = []
    other_nodes: list[Any] = []

    for pos, child in enumerate(list(secs_container)):
        if not isinstance(getattr(child, "tag", None), str):
            continue
        if child.tag.lower() in ("h1", "h2", "h3"):
            headings.append(child)
            continue
        raw_sid = (child.get("data-section-id") or "").strip()
        if raw_sid.isdigit() and int(raw_sid) in rank_map:
            catalog_nodes.append((rank_map[int(raw_sid)], pos, child))
        else:
            other_nodes.append(child)

    if len(catalog_nodes) < 2:
        return raw_html

    catalog_nodes.sort(key=lambda item: (item[0], item[1]))
    for child in list(secs_container):
        secs_container.remove(child)
    for h in headings:
        secs_container.append(h)
    for _, _, node in catalog_nodes:
        secs_container.append(node)
    for node in other_nodes:
        secs_container.append(node)

    return _serialize_html_root(root, is_full_doc=is_full_doc)


def inspect_sections_in_html(raw_html: str) -> dict[str, Any]:
    """Ispeziona le sezioni presenti nell'HTML dell'anteprima per sincronizzare spunte e badge di modifica (`inspect_sections_in_html`).

    Args:
        raw_html (str): Sorgente HTML dell'anteprima corrente.

    Returns:
        dict[str, Any]: Dizionario con `has_template_structure`, `has_city_tax`, `city_tax_section_id`,
        `city_tax_content`, `sections_by_id` e `sections_by_internal_name`.
    """
    result: dict[str, Any] = {
        "has_template_structure": False,
        "has_city_tax": False,
        "city_tax_is_included": False,
        "city_tax_section_id": None,
        "city_tax_content": "",
        "sections_by_id": {},
        "sections_by_internal_name": {},
    }
    if not (raw_html or "").strip():
        return result
    try:
        root, _ = _parse_html_root(raw_html)
    except Exception:
        return result

    result["has_template_structure"] = bool(
        root.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' header ')]")
    )

    ct_nodes = root.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' city-tax ')]")
    if ct_nodes:
        result["has_city_tax"] = True
        result["city_tax_is_included"] = (
            (ct_nodes[0].get("data-city-tax-included") or "").strip().lower() == "true"
        )
        raw_ct_sid = (ct_nodes[0].get("data-section-id") or "").strip()
        if raw_ct_sid.isdigit() and int(raw_ct_sid) > 0:
            result["city_tax_section_id"] = int(raw_ct_sid)
        ct_el = ct_nodes[0].xpath(
            ".//*[contains(concat(' ', normalize-space(@class), ' '), ' city-tax-text ')]"
        )
        raw_ct = extract_html_text(ct_el[0] if ct_el else ct_nodes[0])
        if raw_ct.startswith("*"):
            raw_ct = raw_ct.lstrip("*").strip()
        result["city_tax_content"] = raw_ct

    secs_containers = root.xpath(
        "//div[contains(concat(' ', normalize-space(@class), ' '), ' sections ')]"
    )
    if secs_containers:
        for child in secs_containers[0]:
            if not isinstance(getattr(child, "tag", None), str) or child.tag.lower() in ("h1", "h2", "h3"):
                continue
            title_text, content_text = _parse_section_child(child)
            if not title_text and not content_text:
                continue
            raw_sid = (child.get("data-section-id") or "").strip()
            raw_internal = (child.get("data-internal-name") or "").strip()
            if raw_sid.isdigit() and int(raw_sid) > 0:
                result["sections_by_id"][int(raw_sid)] = (title_text, content_text)
            if raw_internal:
                result["sections_by_internal_name"][raw_internal.lower()] = (title_text, content_text)

    return result


def compute_section_is_modified(
    *,
    template_section: Any,
    language: Language | str,
    title: str,
    content: str,
    validity: Optional[OfferValidity] = None,
    internal_name: str = "",
) -> bool:
    """Determina se una sezione del documento differisce dal proprio modello originale nel catalogo (`compute_section_is_modified`).

    Args:
        template_section (Any): Oggetto `TemplateSection` (ORM o DTO remoto) di riferimento.
        language (Language | str): Lingua del documento.
        title (str): Titolo attualmente presente nel documento.
        content (str): Contenuto attualmente presente nel documento.
        validity (Optional[OfferValidity]): Eventuale validità offerta per risolvere i segnaposto di `Scadenza Offerta`.
        internal_name (str): Eventuale nome interno della sezione.

    Returns:
        bool: `True` se titolo o contenuto sono stati modificati rispetto al modello originale.
    """
    if template_section is None:
        return False

    lang_obj = language if isinstance(language, Language) else Language(str(language or "IT"))
    eff_internal = (internal_name or getattr(template_section, "internal_name", "") or "").strip()
    orig_title = template_section.get_localized("title", lang_obj) or ""
    orig_content = template_section.get_localized("content_text", lang_obj) or ""
    if eff_internal == "Scadenza Offerta" and validity is not None:
        orig_content = DocumentContextBuilder.apply_validity_placeholders(
            orig_content,
            validity.expiration_date,
            validity.expiration_time,
        )

    if eff_internal == "Tassa Soggiorno":
        return _normalize_compare_text(content) != _normalize_compare_text(orig_content)

    return (
        _normalize_compare_text(title) != _normalize_compare_text(orig_title)
        or _normalize_compare_text(content) != _normalize_compare_text(orig_content)
    )


def extract_html_text(el) -> str:
    """Analizza ed estrae HTML testo (`extract_html_text`) (del modulo Preventivi e Conferme).

    Args:
        el: Parametro relativo a el (`el`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if el is None:
        return ""
    raw = lxml.html.tostring(el, encoding="unicode")
    m = re.match(r"(?is)^<[^>]+>(.*)</[^>]+>\s*$", raw)
    inner = m.group(1) if m else raw
    inner = re.sub(r"(?i)<br\s*/?>", "\n", inner)
    inner = re.sub(r"(?i)<li\b[^>]*>", "\n• ", inner)
    inner = re.sub(r"([^\n])\n?<(?:p|div|h[1-6])\b[^>]*>", r"\1\n", inner, flags=re.IGNORECASE)
    inner = re.sub(r"(?i)<(?:p|div|h[1-6])\b[^>]*>", "", inner)
    inner = re.sub(r"(?i)</(?:p|div|h[1-6]|li)>", "\n", inner)
    inner = re.sub(r"<[^>]+>", "", inner)
    inner = html.unescape(inner)
    lines = [line.rstrip() for line in inner.split("\n")]
    return "\n".join(lines).strip()


def _extract_clause_content(root, css_class: str) -> Optional[str]:
    """Analizza ed estrae clause contenuto (`_extract_clause_content`) (del modulo Preventivi e Conferme).

    Args:
        root: Parametro relativo a radice (`root`).
        css_class (str): Parametro relativo a css classe (`css_class`).

    Returns:
        Optional[str]: Stringa formattata o percorso risultante dall'elaborazione.
    """
    nodes = root.xpath(f"//div[contains(concat(' ', normalize-space(@class), ' '), ' {css_class} ')]")
    if not nodes:
        return None
    cc = nodes[0].xpath(".//*[contains(concat(' ', normalize-space(@class), ' '), ' clause-content ')]")
    if cc:
        return extract_html_text(cc[0])
    return None


def _parse_section_child(child) -> tuple[str, str]:
    """Analizza ed estrae sezione documento bambino (`_parse_section_child`) (del modulo Preventivi e Conferme).

    Args:
        child: Parametro relativo a bambino (`child`).

    Returns:
        tuple[str, str]: Collezione degli elementi estratti o elaborati.
    """
    title_nodes = child.xpath(
        ".//*[contains(concat(' ', normalize-space(@class), ' '), ' clause-title ')] | ./h4"
    )
    content_nodes = child.xpath(
        ".//*[contains(concat(' ', normalize-space(@class), ' '), ' clause-content ')]"
    )
    title_node_set = set(title_nodes)
    content_node_set = set(content_nodes)

    title_text = extract_html_text(title_nodes[0]) if title_nodes else ""
    if content_nodes:
        content_parts = [extract_html_text(cn) for cn in content_nodes]
        for sub in child:
            if not isinstance(sub.tag, str):
                continue
            if sub in title_node_set or sub in content_node_set:
                continue
            sub_desc = set(sub.iter())
            if not sub_desc.isdisjoint(title_node_set) or not sub_desc.isdisjoint(content_node_set):
                continue
            extra_sub = extract_html_text(sub)
            if extra_sub:
                content_parts.append(extra_sub)
        return title_text, "\n".join(p for p in content_parts if p)

    other_parts = []
    for sub in child:
        if not isinstance(sub.tag, str):
            continue
        if sub in title_node_set or not set(sub.iter()).isdisjoint(title_node_set):
            continue
        txt = extract_html_text(sub)
        if txt:
            other_parts.append(txt)
    if other_parts:
        return title_text, "\n".join(other_parts)
    if not title_nodes:
        return title_text, extract_html_text(child)
    return title_text, ""


def _load_catalog_sections_map(session: Any, section_ids: set[int]) -> dict[int, Any]:
    """Carica in blocco le definizioni catalogo `TemplateSection` per gli ID richiesti (`_load_catalog_sections_map`).

    Args:
        session (Any): Sessione SQLAlchemy attiva oppure `None` su Thin Client HTTP.
        section_ids (set[int]): Insieme di ID sezione da caricare.

    Returns:
        dict[int, Any]: Mappa `{section_id: TemplateSection}` per confronto e risoluzione nomi interni.
    """
    if not section_ids:
        return {}
    out: dict[int, Any] = {}
    for sec_dto in CatalogHttpCache.get_items("template_sections"):
        if sec_dto.id in section_ids:
            out[sec_dto.id] = sec_dto
    return out


def apply_html_overrides_to_document(
    raw_html: str,
    doc: Document,
    *,
    session=None,
    loaded_rate_plan_snapshot: Optional[dict[str, Any]] = None,
    loaded_sec_snapshots: Optional[dict[int, dict[str, Any]]] = None,
) -> tuple[dict[int, dict[str, Any]], list[dict[str, Any]]]:
    """Esegue la procedura di HTML sovrascritture a documento (`apply_html_overrides_to_document`) (del modulo Preventivi e Conferme).

    Args:
        raw_html (str): Stringa o testo per grezzo HTML (`raw_html`).
        doc (Document): Istanza del documento o del modello ORM associato.
        session: Sessione SQLAlchemy attiva per le operazioni di persistenza sul database.
        loaded_rate_plan_snapshot (Optional[dict[str, Any]]): Parametro relativo a caricato tariffa piano tariffario snapshot (`loaded_rate_plan_snapshot`).
        loaded_sec_snapshots (Optional[dict[int, dict[str, Any]]]): Parametro relativo a caricato secondi / sezione snapshot (`loaded_sec_snapshots`).

    Returns:
        tuple[dict[int, dict[str, Any]], list[dict[str, Any]]]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    sec_snapshots = dict(loaded_sec_snapshots or {})
    if not raw_html.strip():
        return sec_snapshots, []

    doc.custom_preview_html = raw_html
    try:
        parser = lxml.html.HTMLParser(encoding="utf-8")
        root = lxml.html.fromstring(raw_html.encode("utf-8"), parser=parser)
    except Exception:
        return sec_snapshots, []

    has_template_structure = bool(
        root.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' header ')]")
    )

    guest_notes = _extract_clause_content(root, "guest-notes")
    if guest_notes is not None:
        doc.guest_notes = guest_notes

    new_conds = _extract_clause_content(root, "rate-plan")
    if new_conds is not None:
        doc.rate_plan = RatePlanSnapshot(
            rate_plan_id=doc.rate_plan.rate_plan_id,
            name=doc.rate_plan.name,
            conditions=new_conds,
        )
        if loaded_rate_plan_snapshot is not None:
            loaded_rate_plan_snapshot["conditions"] = new_conds

    new_pay = _extract_clause_content(root, "payment")
    if new_pay is not None:
        doc.payment_terms = PaymentTermsSnapshot(
            payment_method_id=doc.payment_terms.payment_method_id,
            instructions=new_pay,
        )

    end_nodes = root.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' ending ')]")
    if end_nodes:
        cc = end_nodes[0].xpath(
            ".//*[contains(concat(' ', normalize-space(@class), ' '), ' clause-content ')]"
        )
        target_el = cc[0] if cc else end_nodes[0]
        doc.ending = EndingSnapshot(
            ending_id=doc.ending.ending_id,
            text=extract_html_text(target_el),
        )

    ct_nodes = root.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' city-tax ')]")
    city_tax_sec = next((s for s in doc.sections if s.internal_name == "Tassa Soggiorno"), None)
    ct_node_is_included = bool(
        ct_nodes and (ct_nodes[0].get("data-city-tax-included") or "").strip().lower() == "true"
    )
    if bool(getattr(doc, "include_city_tax_in_total", False)) or ct_node_is_included:
        # Quando la Tassa di Soggiorno è inclusa nel totale, il blocco .city-tax è gestito
        # dal backend e non deve sovrascrivere lo snapshot della clausola legacy "esclusa".
        pass
    elif ct_nodes:
        ct_el = ct_nodes[0].xpath(
            ".//*[contains(concat(' ', normalize-space(@class), ' '), ' city-tax-text ')]"
        )
        raw_ct = extract_html_text(ct_el[0] if ct_el else ct_nodes[0])
        if raw_ct.startswith("*"):
            raw_ct = raw_ct.lstrip("*").strip()
        if city_tax_sec is not None:
            if raw_ct:
                city_tax_sec = replace(city_tax_sec, snapshot_content=raw_ct)
        else:
            raw_ct_sid = (ct_nodes[0].get("data-section-id") or "").strip()
            ct_sid = int(raw_ct_sid) if raw_ct_sid.isdigit() else 0
            if ct_sid > 0 and raw_ct:
                city_tax_sec = SectionLineItem(
                    section_id=ct_sid,
                    display_order=0,
                    snapshot_title="Tassa di Soggiorno",
                    snapshot_content=raw_ct,
                    internal_name="Tassa Soggiorno",
                )
    elif has_template_structure and city_tax_sec is not None:
        # L'utente ha eliminato il blocco city-tax manualmente dall'HTML del documento
        city_tax_sec = None

    secs_containers = root.xpath(
        "//div[contains(concat(' ', normalize-space(@class), ' '), ' sections ')]"
    )
    all_needed_sec_ids: set[int] = set()
    if city_tax_sec is not None and city_tax_sec.section_id and city_tax_sec.section_id > 0:
        all_needed_sec_ids.add(city_tax_sec.section_id)
    for existing_s in doc.sections:
        if existing_s.section_id and existing_s.section_id > 0:
            all_needed_sec_ids.add(existing_s.section_id)
    if secs_containers:
        for child in secs_containers[0]:
            if isinstance(child.tag, str) and child.tag.lower() not in ("h1", "h2", "h3"):
                raw_sid = (child.get("data-section-id") or "").strip()
                if raw_sid.isdigit() and int(raw_sid) > 0:
                    all_needed_sec_ids.add(int(raw_sid))

    catalog_sec_map = _load_catalog_sections_map(session, all_needed_sec_ids)

    if city_tax_sec is not None and city_tax_sec.section_id and city_tax_sec.section_id in catalog_sec_map:
        tpl_ct = catalog_sec_map[city_tax_sec.section_id]
        ct_title = city_tax_sec.snapshot_title or tpl_ct.get_localized("title", doc.language)
        ct_modified = compute_section_is_modified(
            template_section=tpl_ct,
            language=doc.language,
            title=ct_title,
            content=city_tax_sec.snapshot_content,
            validity=doc.validity,
            internal_name="Tassa Soggiorno",
        )
        city_tax_sec = replace(
            city_tax_sec,
            snapshot_title=ct_title,
            is_modified=ct_modified,
        )

    if secs_containers:
        secs_container = secs_containers[0]
        existing_other = [s for s in doc.sections if s.internal_name != "Tassa Soggiorno"]
        by_id = {s.section_id: s for s in existing_other if s.section_id and s.section_id > 0}
        seen_ids: set[int] = set()
        matched_existing_objs: set[int] = set()
        parsed_sections: list[SectionLineItem] = []

        existing_other_by_title: dict[str, list[SectionLineItem]] = {}
        for cand in existing_other:
            norm_t = (cand.snapshot_title or "").strip().lower()
            if norm_t:
                existing_other_by_title.setdefault(norm_t, []).append(cand)

        for child in secs_container:
            if not isinstance(child.tag, str) or child.tag.lower() in ("h1", "h2", "h3"):
                continue

            has_clause_structure = bool(
                child.xpath(
                    ".//*[contains(concat(' ', normalize-space(@class), ' '), ' clause-title ')] "
                    "| ./h4 | .//*[contains(concat(' ', normalize-space(@class), ' '), ' clause-content ')]"
                )
            ) or "section-item" in (child.get("class") or "")

            if not has_clause_structure:
                extra_txt = extract_html_text(child)
                if extra_txt:
                    if parsed_sections:
                        prev = parsed_sections[-1]
                        new_c = (
                            f"{prev.snapshot_content}\n{extra_txt}".strip()
                            if prev.snapshot_content
                            else extra_txt
                        )
                        prev_tpl = catalog_sec_map.get(prev.section_id) if prev.section_id else None
                        prev_mod = (
                            compute_section_is_modified(
                                template_section=prev_tpl,
                                language=doc.language,
                                title=prev.snapshot_title,
                                content=new_c,
                                validity=doc.validity,
                                internal_name=prev.internal_name,
                            )
                            if prev_tpl is not None
                            else True
                        )
                        parsed_sections[-1] = replace(
                            prev,
                            snapshot_content=new_c,
                            is_modified=prev_mod,
                        )
                    else:
                        parsed_sections.append(
                            SectionLineItem(
                                section_id=0,
                                display_order=0,
                                snapshot_title="",
                                snapshot_content=extra_txt,
                                internal_name="Custom",
                                is_modified=True,
                            )
                        )
                continue

            title_text, content_text = _parse_section_child(child)
            if not title_text and not content_text:
                continue

            raw_sec_id = (child.get("data-section-id") or "").strip()
            raw_internal = (child.get("data-internal-name") or "").strip()
            sec_id_val = int(raw_sec_id) if raw_sec_id.isdigit() else 0

            matched_sec: Optional[SectionLineItem] = None
            if sec_id_val > 0 and sec_id_val not in seen_ids:
                if sec_id_val in by_id:
                    matched_sec = by_id[sec_id_val]
                    seen_ids.add(sec_id_val)
                    matched_existing_objs.add(id(matched_sec))
                elif sec_id_val in catalog_sec_map:
                    db_sec = catalog_sec_map[sec_id_val]
                    seen_ids.add(sec_id_val)
                    matched_sec = SectionLineItem(
                        section_id=db_sec.id,
                        display_order=0,
                        snapshot_title=title_text,
                        snapshot_content=content_text,
                        internal_name=raw_internal or db_sec.internal_name,
                    )

            if matched_sec is None and title_text:
                norm_t = title_text.strip().lower()
                for cand in existing_other_by_title.get(norm_t, ()):
                    if id(cand) not in matched_existing_objs and (
                        not cand.section_id or cand.section_id not in seen_ids
                    ):
                        matched_sec = cand
                        matched_existing_objs.add(id(cand))
                        if cand.section_id:
                            seen_ids.add(cand.section_id)
                        break

            if matched_sec is not None:
                eff_internal = raw_internal or matched_sec.internal_name
                tpl_sec = catalog_sec_map.get(matched_sec.section_id) if matched_sec.section_id else None
                sec_is_mod = (
                    compute_section_is_modified(
                        template_section=tpl_sec,
                        language=doc.language,
                        title=title_text,
                        content=content_text,
                        validity=doc.validity,
                        internal_name=eff_internal,
                    )
                    if tpl_sec is not None
                    else bool(matched_sec.is_modified)
                )
                parsed_sections.append(
                    SectionLineItem(
                        section_id=matched_sec.section_id,
                        display_order=0,
                        snapshot_title=title_text,
                        snapshot_content=content_text,
                        internal_name=eff_internal,
                        is_modified=sec_is_mod,
                    )
                )
            else:
                parsed_sections.append(
                    SectionLineItem(
                        section_id=0,
                        display_order=0,
                        snapshot_title=title_text,
                        snapshot_content=content_text,
                        internal_name="Custom",
                        is_modified=True,
                    )
                )

        final_sections: list[SectionLineItem] = []
        order_idx = 0
        if city_tax_sec is not None:
            final_sections.append(replace(city_tax_sec, display_order=order_idx))
            order_idx += 1
        for psec in parsed_sections:
            final_sections.append(replace(psec, display_order=order_idx))
            order_idx += 1
        doc.sections = final_sections
    elif has_template_structure:
        # Se il documento ha struttura completa ma nessun blocco .sections, conserva solo l'eventuale city-tax presente
        doc.sections = [replace(city_tax_sec, display_order=0)] if city_tax_sec is not None else []

    active_sec_ids = {s.section_id for s in doc.sections if s.section_id and s.section_id > 0}
    if has_template_structure:
        for stale_sid in [sid for sid in list(sec_snapshots.keys()) if sid not in active_sec_ids]:
            sec_snapshots.pop(stale_sid, None)

    for s in doc.sections:
        if s.section_id and s.section_id > 0:
            sec_snapshots[s.section_id] = {
                "lang": doc.language.code,
                "title": s.snapshot_title,
                "content": s.snapshot_content,
                "internal_name": s.internal_name,
                "is_modified": bool(s.is_modified),
            }
    custom_sections = [
        {
            "display_order": s.display_order,
            "title": s.snapshot_title,
            "content": s.snapshot_content,
            "internal_name": s.internal_name or "Custom",
        }
        for s in doc.sections
        if not s.section_id or s.section_id <= 0
    ]
    return sec_snapshots, custom_sections
