"""Modulo `features/quotes/ui/generator/html_override_parser.py` dedicato a HTML sovrascrittura parser (del modulo Preventivi e Conferme)."""
from __future__ import annotations

from dataclasses import replace
import html
import re
from typing import Any, Optional

import lxml.html

from api_sdk.client_config import is_http_thin_client
from api_sdk.remote_catalogs import CatalogHttpCache
from features.quotes.domain.document import Document
from features.quotes.domain.line_items import SectionLineItem
from features.quotes.domain.value_objects import (
    EndingSnapshot,
    PaymentTermsSnapshot,
    RatePlanSnapshot,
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
    if ct_nodes and city_tax_sec is not None:
        ct_el = ct_nodes[0].xpath(
            ".//*[contains(concat(' ', normalize-space(@class), ' '), ' city-tax-text ')]"
        )
        raw_ct = extract_html_text(ct_el[0] if ct_el else ct_nodes[0])
        if raw_ct.startswith("*"):
            raw_ct = raw_ct.lstrip("*").strip()
        if raw_ct:
            city_tax_sec = replace(city_tax_sec, snapshot_content=raw_ct)

    secs_containers = root.xpath(
        "//div[contains(concat(' ', normalize-space(@class), ' '), ' sections ')]"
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

        db_sec_map: dict[int, Any] = {}
        needed_sec_ids = {
            int(raw_sid)
            for child in secs_container
            if isinstance(child.tag, str)
            and child.tag.lower() not in ("h1", "h2", "h3")
            for raw_sid in ((child.get("data-section-id") or "").strip(),)
            if raw_sid.isdigit() and int(raw_sid) > 0 and int(raw_sid) not in by_id
        }
        if needed_sec_ids:
            if session is None or is_http_thin_client():
                for sec_dto in CatalogHttpCache.get_items("template_sections"):
                    if sec_dto.id in needed_sec_ids:
                        db_sec_map[sec_dto.id] = sec_dto
            else:
                from features.quotes.persistence.models import TemplateSection

                for db_sec in (
                    session.query(TemplateSection)
                    .filter(TemplateSection.id.in_(needed_sec_ids))
                    .all()
                ):
                    db_sec_map[db_sec.id] = db_sec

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
                        parsed_sections[-1] = replace(prev, snapshot_content=new_c)
                    else:
                        parsed_sections.append(
                            SectionLineItem(
                                section_id=0,
                                display_order=0,
                                snapshot_title="",
                                snapshot_content=extra_txt,
                                internal_name="Custom",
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
                elif sec_id_val in db_sec_map:
                    db_sec = db_sec_map[sec_id_val]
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
                parsed_sections.append(
                    SectionLineItem(
                        section_id=matched_sec.section_id,
                        display_order=0,
                        snapshot_title=title_text,
                        snapshot_content=content_text,
                        internal_name=raw_internal or matched_sec.internal_name,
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

    for s in doc.sections:
        if s.section_id and s.section_id > 0:
            sec_snapshots[s.section_id] = {
                "lang": doc.language.code,
                "title": s.snapshot_title,
                "content": s.snapshot_content,
                "internal_name": s.internal_name,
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
