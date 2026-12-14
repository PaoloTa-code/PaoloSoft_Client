"""Modulo `features/quotes/rendering/whatsapp_html_converter.py` dedicato a whatsapp HTML convertitore (del modulo Preventivi e Conferme)."""
from __future__ import annotations

import html
import re

_EXISTING_WA_ICONS = (
    "🏨",
    "✅",
    "🗓",
    "👥",
    "📝",
    "🏷",
    "🛏",
    "🏛",
    "➕",
    "💸",
    "💰",
    "⏳",
    "📋",
    "💳",
)

_WA_SUFFIX_ICONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "🏨",
        (
            "preventivo di soggiorno",
            "stay quotation",
            "quote for your stay",
            "aufenthaltsangebot",
            "devis de séjour",
            "presupuesto de estancia",
        ),
    ),
    (
        "✅",
        (
            "conferma di prenotazione",
            "booking confirmation",
            "buchungsbestätigung",
            "confirmation de réservation",
            "confirmación de reserva",
        ),
    ),
)

_WA_PREFIX_ICONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("🗓", ("check-in:", "check-out:")),
    (
        "👥",
        (
            "numero di ospiti:",
            "ospiti:",
            "number of guests:",
            "guests:",
            "anzahl der gäste:",
            "gäste:",
            "nombre d'hôtes:",
            "hôtes:",
            "número de huéspedes:",
            "huéspedes:",
        ),
    ),
    (
        "📝",
        (
            "note e richieste speciali",
            "special requests and notes",
            "besondere wünsche",
            "demandes spéciales",
            "peticiones especiales",
            "note:",
            "notes:",
            "hinweise:",
            "notas:",
        ),
    ),
    (
        "🛏",
        (
            "tipologie di camera",
            "proposte di soggiorno",
            "room types",
            "stay proposals",
            "zimmerkategorien",
            "aufenthaltsangebote",
            "catégories de chambres",
            "propositions de séjour",
            "tipos de habitación",
            "propuestas de estancia",
        ),
    ),
    (
        "🏛",
        (
            "sala meeting",
            "sale meeting",
            "meeting room",
            "tagungsraum",
            "salle de réunion",
            "sala de reuniones",
        ),
    ),
    (
        "➕",
        (
            "servizi aggiuntivi",
            "costi extra",
            "additional services",
            "extra costs",
            "zusätzliche leistungen",
            "services supplémentaires",
            "servicios adicionales",
        ),
    ),
    ("💸", ("sconto", "discount", "rabatt", "remise", "descuento")),
    (
        "💰",
        (
            "totale complessivo",
            "totale offerta",
            "total stay",
            "total amount",
            "gesamtpreis",
            "gesamtbetrag",
            "total du séjour",
            "montant total",
            "total estancia",
            "importe total",
        ),
    ),
    (
        "⏳",
        (
            "scadenza offerta",
            "offer expires",
            "angebot gültig bis",
            "validité de l'offre",
            "validez de la oferta",
        ),
    ),
    (
        "📋",
        (
            "piano tariffario",
            "condizioni tariffarie",
            "rate plan",
            "tarifplan",
            "plan tarifaire",
            "plan tarifario",
        ),
    ),
    (
        "💳",
        (
            "modalità di pagamento",
            "payment method",
            "zahlungsmodalitäten",
            "modalités de paiement",
            "métodos de pago",
        ),
    ),
)

_PROPOSAL_PREFIX_RE = re.compile(r"^(?:proposta|proposal|angebot|proposition|propuesta)\s+\d+\b")


def decorate_whatsapp_line_with_icon(line: str) -> str:
    """Esegue l'operazione di decorate whatsapp riga con icona (`decorate_whatsapp_line_with_icon`) (del modulo Preventivi e Conferme).

    Args:
        line (str): Parametro relativo a riga (`line`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not line or line.startswith("•"):
        return line
    if any(icon in line for icon in _EXISTING_WA_ICONS):
        return line

    plain = line.strip()
    while len(plain) >= 2 and (
        (plain.startswith("*") and plain.endswith("*"))
        or (plain.startswith("_") and plain.endswith("_"))
    ):
        plain = plain[1:-1].strip()
    low = plain.replace("*", "").replace("_", "").replace("~", "").strip().lower()

    for icon, prefixes in _WA_SUFFIX_ICONS:
        if low.startswith(prefixes):
            return f"{line} {icon}"

    for icon, prefixes in _WA_PREFIX_ICONS:
        if low.startswith(prefixes):
            return f"{icon} {line}"

    if _PROPOSAL_PREFIX_RE.match(low):
        return f"🏷 {line}"
    return line


def _preserve_prewrap_match(match: re.Match) -> str:
    """Esegue l'operazione di conservazione prewrap corrispondenza (`_preserve_prewrap_match`) (del modulo Preventivi e Conferme).

    Args:
        match (re.Match): Parametro relativo a corrispondenza (`match`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    tag, attrs, inner = match.group(1), match.group(2), match.group(3)
    return f"<{tag}{attrs}>{inner.replace(chr(10), '<br>')}</{tag}>"


def _strip_ignored_html_blocks(html_text: str) -> str:
    """Esegue l'operazione di rimozione ignored HTML blocks (`_strip_ignored_html_blocks`) (del modulo Preventivi e Conferme).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    text = re.sub(r"(?is)<style[^>]*>.*?</style>", "", html_text)
    text = re.sub(r"(?is)<script[^>]*>.*?</script>", "", text)
    text = re.sub(r"(?is)<head[^>]*>.*?</head>", "", text)
    text = re.sub(r"(?is)<!--.*?-->", "", text)

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(
        r"(?is)<(div|p|pre)([^>]*white-space\s*:\s*pre-wrap[^>]*)>(.*?)</\1>",
        _preserve_prewrap_match,
        text,
    )
    text = re.sub(
        r"(?i)(<(?:html|body|div|p|h[1-6]|ul|ol|li)\b[^>]*>)\s*\n\s*",
        r"\1",
        text,
    )
    text = re.sub(
        r"(?i)\s*\n\s*(</?(?:html|body|div|p|h[1-6]|ul|ol|li|br)\b[^>]*>)",
        r"\1",
        text,
    )
    return re.sub(r"[ \t]*\n[ \t]*", " ", text)


def _wrap_whatsapp_marker(inner: str, marker: str) -> str:
    """Esegue l'operazione di incapsulamento whatsapp marker (`_wrap_whatsapp_marker`) (del modulo Preventivi e Conferme).

    Args:
        inner (str): Parametro relativo a inner (`inner`).
        marker (str): Parametro relativo a marker (`marker`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not inner or not inner.strip():
        return inner
    lead_ws = inner[: len(inner) - len(inner.lstrip(" \t"))]
    trail_ws = inner[len(inner.rstrip(" \t")) :]
    core = inner.strip(" \t")
    out_parts: list[str] = []
    for part in re.split(r"(?i)(<br\s*/?>)", core):
        if re.fullmatch(r"(?i)<br\s*/?>", part):
            out_parts.append(part)
        elif part.strip():
            p_lead = part[: len(part) - len(part.lstrip(" \t"))]
            p_trail = part[len(part.rstrip(" \t")) :]
            p_core = part.strip(" \t")
            if p_core.startswith(marker) and p_core.endswith(marker) and len(p_core) >= 2:
                out_parts.append(f"{p_lead}{p_core}{p_trail}")
            else:
                out_parts.append(f"{p_lead}{marker}{p_core}{marker}{p_trail}")
        else:
            out_parts.append(part)
    return f"{lead_ws}{''.join(out_parts)}{trail_ws}"


def _convert_inline_formatting(text: str) -> str:
    """Normalizza e trasforma in linea formattazione (`_convert_inline_formatting`) (del modulo Preventivi e Conferme).

    Args:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    text = re.sub(
        r"(?is)<(b|strong)[^>]*>(.*?)</\1>",
        lambda m: _wrap_whatsapp_marker(m.group(2), "*"),
        text,
    )
    text = re.sub(
        r"(?is)<(i|em)[^>]*>(.*?)</\1>",
        lambda m: _wrap_whatsapp_marker(m.group(2), "_"),
        text,
    )
    return re.sub(
        r"(?is)<(s|strike|del)[^>]*>(.*?)</\1>",
        lambda m: _wrap_whatsapp_marker(m.group(2), "~"),
        text,
    )


def _heading_sub(match: re.Match) -> str:
    """Esegue l'operazione di heading sotto-elemento (`_heading_sub`) (del modulo Preventivi e Conferme).

    Args:
        match (re.Match): Parametro relativo a corrispondenza (`match`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    inner = re.sub(r"<[^>]+>", "", match.group(1)).strip()
    if not inner:
        return "\n"
    while inner.startswith("*") and inner.endswith("*") and len(inner) >= 2:
        inner = inner[1:-1].strip()
    return f"\n\n*{inner}*\x00HEND\x00"


def _link_sub(match: re.Match) -> str:
    """Esegue l'operazione di link sotto-elemento (`_link_sub`) (del modulo Preventivi e Conferme).

    Args:
        match (re.Match): Parametro relativo a corrispondenza (`match`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    url = match.group(1).strip()
    link_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", match.group(2))).strip()
    if not link_text or link_text == url:
        return url
    return f"{link_text}: {url}"


def _convert_structure_and_tags(text: str) -> str:
    """Normalizza e trasforma structure e etichette (`_convert_structure_and_tags`) (del modulo Preventivi e Conferme).

    Args:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    text = re.sub(r"(?is)<h[1-6][^>]*>(.*?)</h[1-6]>", _heading_sub, text)
    text = re.sub(r'(?is)<a[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', _link_sub, text)
    text = re.sub(r"(?is)<li[^>]*>(.*?)</li>", r"\n• \1", text)
    text = re.sub(r"(?i)<(?:ul|ol)[^>]*>", "", text)
    text = re.sub(r"(?i)</(?:ul|ol)>", "", text)
    text = re.sub(
        r"(?is)<(p|div)[^>]*>\s*(?:<br\s*/?>|&nbsp;|\s)*</\1>",
        "\n\n",
        text,
    )
    text = re.sub(
        r'(?i)<div[^>]*class=["\'][^"\']*\b(?:header|details|guest-notes|rooms|meetings|rate-plan|supplements|discounts|total|city-tax|payment|payment-link-box|sections|ending|section-item)\b[^"\']*["\'][^>]*>',
        "\n\n",
        text,
    )
    text = re.sub(
        r'(?is)(<span[^>]*id=["\']doc-ref["\'][^>]*>.*?</span>\s*</p>)',
        r"\1\n\n",
        text,
    )
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)<p[^>]*>", "\n", text)
    text = re.sub(r"(?i)</p>", "", text)
    text = re.sub(r"(?i)<div[^>]*>", "\n", text)
    text = re.sub(r"(?i)</div>", "", text)
    text = re.sub(r"(?i)</?span[^>]*>", "", text)
    text = re.sub(r"\x00HEND\x00\s*\n*", "\n", text)
    text = text.replace("\x00HEND\x00", "\n")
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    return re.sub(r"(https?://\S+)\s+\1\b", r"\1", text)


def html_to_whatsapp_text(html_text: str) -> str:
    """Esegue l'operazione di HTML a whatsapp testo (`html_to_whatsapp_text`) (del modulo Preventivi e Conferme).

    Args:
        html_text (str): Stringa contenente il codice sorgente HTML da elaborare o convertire.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not html_text:
        return ""
    text = _strip_ignored_html_blocks(html_text)
    text = _convert_inline_formatting(text)
    text = _convert_structure_and_tags(text)
    lines = [
        decorate_whatsapp_line_with_icon(re.sub(r"[ \t]+", " ", line).strip())
        for line in text.split("\n")
    ]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
