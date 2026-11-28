"""Modulo `services/email/signatures.py` dedicato a firme email (del servizio Email SMTP/IMAP e firme operatore)."""
from __future__ import annotations

import html
import re
from typing import Optional

SIGNATURE_START_MARKER = "<!-- START EMAIL SIGNATURE -->"
SIGNATURE_END_MARKER = "<!-- END EMAIL SIGNATURE -->"
QUOTED_START_MARKER = "<!-- START QUOTED EMAIL -->"
QUOTED_END_MARKER = "<!-- END QUOTED EMAIL -->"

MARKDOWN_SIGNATURE_SEPARATOR = "\n\n—\n"

_PATTERN_SIG_HTML = re.compile(
    r"(?:\s*<br\s*/?>)*\s*<!-- START EMAIL SIGNATURE -->[\s\S]*?<!-- END EMAIL SIGNATURE -->"
)
_PATTERN_QUOTE_HTML = re.compile(
    r"(?:\s*<br\s*/?>)*\s*<!-- START QUOTED EMAIL -->[\s\S]*?<!-- END QUOTED EMAIL -->"
)
_PATTERN_MARKDOWN_SIG = re.compile(
    r"(?:^|\n{1,2})—\n(?:\*[^\n]+\*(?:\n_[^\n]+_)?|_[^\n]+_)\s*$"
)


def strip_signature_from_html(html_str: str, *, strip_quoted: bool = False) -> str:
    """Esegue l'operazione di rimozione firma email da HTML (`strip_signature_from_html`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        html_str (str): Stringa o testo per HTML stringa (`html_str`).
        strip_quoted (bool): Parametro relativo a rimozione citato (`strip_quoted`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not html_str:
        return ""
    cleaned = _PATTERN_SIG_HTML.sub("", html_str)
    if strip_quoted:
        cleaned = _PATTERN_QUOTE_HTML.sub("", cleaned)
    return cleaned.strip()


def compose_html_with_signature(
    html_str: str,
    signature_html: Optional[str],
    quoted_reply_html: Optional[str] = None,
    *,
    strip_quoted: bool = True,
    plain_separator: str = "<br><br>",
) -> str:
    """Formatta e genera l'output per HTML con firma email (`compose_html_with_signature`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        html_str (str): Stringa o testo per HTML stringa (`html_str`).
        signature_html (Optional[str]): Stringa o testo per firma email HTML (`signature_html`).
        quoted_reply_html (Optional[str]): Stringa o testo per citato risposta HTML (`quoted_reply_html`).
        strip_quoted (bool): Parametro relativo a rimozione citato (`strip_quoted`).
        plain_separator (str): Parametro relativo a testo semplice separator (`plain_separator`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    cleaned_html = strip_signature_from_html(html_str, strip_quoted=strip_quoted)
    tail_blocks: list[str] = []

    if signature_html and signature_html.strip():
        sig_block = (
            f"\n{SIGNATURE_START_MARKER}\n"
            '<div class="email-signature" style="margin-top: 30px; padding-top: 20px; border-top: 1px solid #e2e8f0;">\n'
            f"{signature_html}\n"
            "</div>\n"
            f"{SIGNATURE_END_MARKER}\n"
        )
        tail_blocks.append(sig_block)

    if quoted_reply_html and quoted_reply_html.strip():
        tail_blocks.append(quoted_reply_html)

    if not tail_blocks:
        return cleaned_html

    combined_tail = "\n".join(tail_blocks)
    if "</body>" in cleaned_html:
        return cleaned_html.replace("</body>", f"{combined_tail}</body>", 1)
    return f"{cleaned_html}{plain_separator}{combined_tail}"


def format_signature_markdown(operator_name: str, department: str = "Booking Department") -> str:
    """Formatta e genera l'output per firma email Markdown (`format_signature_markdown`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        operator_name (str): Stringa o testo per operatore nome (`operator_name`).
        department (str): Parametro relativo a department (`department`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    name = (operator_name or "").strip()
    dept = (department or "").strip()
    if not name and not dept:
        return ""
    lines = []
    if name:
        lines.append(f"*{name}*")
    if dept:
        lines.append(f"_{dept}_")
    return "\n".join(lines)


def compose_markdown_with_signature(
    body_text: str,
    operator_name: str,
    department: str = "Booking Department",
) -> str:
    """Formatta e genera l'output per Markdown con firma email (`compose_markdown_with_signature`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        body_text (str): Stringa o testo per corpo testo (`body_text`).
        operator_name (str): Stringa o testo per operatore nome (`operator_name`).
        department (str): Parametro relativo a department (`department`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    base = strip_markdown_signature(body_text or "")
    sig_lines = format_signature_markdown(operator_name, department)
    if not sig_lines:
        return base
    if not base:
        return f"{MARKDOWN_SIGNATURE_SEPARATOR}{sig_lines}"
    return f"{base}{MARKDOWN_SIGNATURE_SEPARATOR}{sig_lines}"


def format_signature_plain_email(operator_name: str, department: str = "Booking Department") -> str:
    """Formatta e genera l'output per firma email testo semplice email (`format_signature_plain_email`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        operator_name (str): Stringa o testo per operatore nome (`operator_name`).
        department (str): Parametro relativo a department (`department`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    name = (operator_name or "").strip()
    dept = (department or "").strip()
    if not name and not dept:
        return ""
    parts = [p for p in (name, dept) if p]
    return "\n\n-- \n" + "\n".join(parts)


def strip_markdown_signature(text: str) -> str:
    """Esegue l'operazione di rimozione Markdown firma email (`strip_markdown_signature`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        text (str): Stringa di testo da analizzare, formattare o visualizzare.

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    if not text:
        return ""
    return _PATTERN_MARKDOWN_SIG.sub("", text).rstrip()


def generate_signature_html(operator_name: str, department: str = "Booking Department") -> str:
    """Costruisce e restituisce firma email HTML (`generate_signature_html`) (del servizio Email SMTP/IMAP e firme operatore).

    Args:
        operator_name (str): Stringa o testo per operatore nome (`operator_name`).
        department (str): Parametro relativo a department (`department`).

    Returns:
        str: Stringa formattata o percorso risultante dall'elaborazione.
    """
    from core.property_profile import get_property_profile

    profile = get_property_profile()
    name_escaped = html.escape((operator_name or "").strip())
    dept_escaped = html.escape((department or "Booking Department").strip())
    website_url = html.escape(profile.website_url, quote=True)
    website_display = html.escape(profile.website_display)
    info_email = html.escape(profile.info_email)
    info_email_href = html.escape(profile.info_email, quote=True)
    phone_display = html.escape(profile.phone_display)
    mobile_display = html.escape(profile.mobile_display)
    addr_1 = html.escape(profile.address_line1)
    addr_2 = html.escape(profile.address_line2)
    brand_alt = html.escape(profile.brand_alt_text, quote=True)
    banner_alt = html.escape(profile.banner_alt_text, quote=True)
    logo_url = html.escape(profile.signature_logo_url, quote=True)
    banner_url = html.escape(profile.signature_banner_url, quote=True)
    fb_url = html.escape(profile.facebook_url, quote=True)
    fb_icon = html.escape(profile.signature_facebook_icon_url, quote=True)
    li_url = html.escape(profile.linkedin_url, quote=True)
    li_icon = html.escape(profile.signature_linkedin_icon_url, quote=True)
    ig_url = html.escape(profile.instagram_url, quote=True)
    ig_icon = html.escape(profile.signature_instagram_icon_url, quote=True)
    wa_url = html.escape(profile.whatsapp_url, quote=True)
    wa_icon = html.escape(profile.signature_whatsapp_icon_url, quote=True)
    tt_url = html.escape(profile.tiktok_url, quote=True)
    tt_icon = html.escape(profile.signature_tiktok_icon_url, quote=True)

    return f"""<!-- MASTER WRAPPER TABLE -->
<table cellpadding="0" cellspacing="0" border="0" style="font-family: Arial, sans-serif; font-size: 13px; color: #101010; line-height: 1.4; background-color: #ffffff; max-width: 600px; width: 100%;">
  <tr>
    <td valign="top">
      
      <!-- TOP SECTION: LOGO AND CONTACTS -->
      <table cellpadding="0" cellspacing="0" border="0" width="100%">
        <tr>
          <!-- LEFT COLUMN: Prominent Company Logo (Dark Mode Protected) -->
          <td valign="top" bgcolor="#ffffff" style="padding-right: 25px; border-right: 2px solid #002060; padding-top: 5px; background-color: #ffffff;">
            <a href="{website_url}" target="_blank" rel="noopener noreferrer">
              <img alt="{brand_alt}" width="200" style="display: block; width: 200px; height: auto; border: none;" 
                   src="{logo_url}" />
            </a>
          </td>
          
          <!-- RIGHT COLUMN: Name & Contacts -->
          <td valign="top" style="padding-left: 25px;">
            
            <!-- Name -->
            <div style="font-size: 13pt; color: #002060; font-weight: bold;">
              {name_escaped}
            </div>
            
            <!-- Bulletproof Spacing -->
            <table cellpadding="0" cellspacing="0" border="0"><tr><td height="2" style="font-size: 2px; line-height: 2px;">&nbsp;</td></tr></table>
            
            <!-- Department -->
            <div style="font-size: 10pt; color: #002060;">
              {dept_escaped}
            </div>
            
            <!-- Bulletproof Spacing -->
            <table cellpadding="0" cellspacing="0" border="0"><tr><td height="12" style="font-size: 12px; line-height: 12px;">&nbsp;</td></tr></table>
            
            <!-- Contact Info Grid -->
            <table cellpadding="0" cellspacing="0" border="0" style="font-size: 9pt; font-family: Arial, sans-serif; line-height: 1.6;">
              <tr>
                <td style="color: #002060; font-weight: bold; padding-right: 8px;">Tel:</td>
                <td style="color: #101010;">{phone_display}</td>
              </tr>
              <tr>
                <td style="color: #002060; font-weight: bold; padding-right: 8px;">Mobile:</td>
                <td style="color: #101010;">{mobile_display}</td>
              </tr>
              <tr>
                <td style="color: #002060; font-weight: bold; padding-right: 8px;">E-Mail:</td>
                <td>
                  <a href="mailto:{info_email_href}" style="color: #1474bd; text-decoration: none;">{info_email}</a>
                </td>
              </tr>
              <tr>
                <td style="color: #002060; font-weight: bold; padding-right: 8px;">Website:</td>
                <td>
                  <a href="{website_url}" target="_blank" rel="noopener noreferrer" style="color: #1474bd; text-decoration: none;">{website_display}</a>
                </td>
              </tr>
              <tr>
                <td valign="top" style="color: #05385f; font-weight: bold; padding-right: 8px;">Address:</td>
                <td style="color: #101010;">
                  {addr_1}<br>
                  {addr_2}
                </td>
              </tr>
            </table>

            <!-- Bulletproof Spacing -->
            <table cellpadding="0" cellspacing="0" border="0"><tr><td height="15" style="font-size: 15px; line-height: 15px;">&nbsp;</td></tr></table>

            <!-- Social Media Icons (Dark Mode Protected) -->
            <table cellpadding="0" cellspacing="0" border="0" bgcolor="#ffffff" style="background-color: #ffffff;">
              <tr>
                <td style="padding-right: 8px;">
                  <a href="{fb_url}" target="_blank" rel="noopener noreferrer" style="text-decoration: none;">
                    <img alt="Facebook" border="0" width="20" height="20" style="display: block; border: none;" 
                         src="{fb_icon}" />
                  </a>
                </td>
                <td style="padding-right: 8px;">
                  <a href="{li_url}" target="_blank" rel="noopener noreferrer" style="text-decoration: none;">
                    <img alt="LinkedIn" border="0" width="20" height="20" style="display: block; border: none;" 
                         src="{li_icon}" />
                  </a>
                </td>
                <td style="padding-right: 8px;">
                  <a href="{ig_url}" target="_blank" rel="noopener noreferrer" style="text-decoration: none;">
                    <img alt="Instagram" border="0" width="20" height="20" style="display: block; border: none;" 
                         src="{ig_icon}" />
                  </a>
                </td>
                <td style="padding-right: 8px;">
                  <a href="{wa_url}" target="_blank" rel="noopener noreferrer" style="text-decoration: none;">
                    <img alt="WhatsApp" border="0" width="20" height="20" style="display: block; border: none;" 
                         src="{wa_icon}" />
                  </a>
                </td>
                <td>
                  <a href="{tt_url}" target="_blank" rel="noopener noreferrer" style="text-decoration: none;">
                    <img alt="TikTok" border="0" width="20" height="20" style="display: block; border: none;" 
                         src="{tt_icon}" />
                  </a>
                </td>
              </tr>
            </table>

          </td>
        </tr>
      </table>

      <!-- Vertical Spacer before Banner -->
      <table cellpadding="0" cellspacing="0" border="0" width="100%">
        <tr><td height="25" style="font-size: 25px; line-height: 25px;">&nbsp;</td></tr>
      </table>

      <!-- BOTTOM SECTION: Banner (Mobile Responsive) -->
      <table cellpadding="0" cellspacing="0" border="0" width="100%" style="max-width: 500px;">
        <tr>
          <td>
            <a href="{website_url}" target="_blank" rel="noopener noreferrer">
              <img alt="{banner_alt}" border="0" width="100%" style="display: block; width: 100%; max-width: 500px; height: auto; border: none;" 
                   src="{banner_url}" />
            </a>
          </td>
        </tr>
      </table>

      <!-- Vertical Spacer before Disclaimer -->
      <table cellpadding="0" cellspacing="0" border="0" width="100%">
        <tr><td height="10" style="font-size: 10px; line-height: 10px;">&nbsp;</td></tr>
      </table>

      <!-- BOTTOM SECTION: Disclaimer -->
      <table cellpadding="0" cellspacing="0" border="0" width="100%" style="max-width: 500px;">
        <tr>
          <td style="font-family: Arial, sans-serif; font-size: 7pt; color: #959595; text-align: justify; line-height: 1.3;">
            The content of this email is confidential and intended for the recipient specified in message only. It is strictly forbidden to share any part of this message with any third party, without a written consent of the sender. If you received this message by mistake, please reply to this message and follow with its deletion, so that we can ensure such a mistake does not occur in the future.
          </td>
        </tr>
      </table>

    </td>
  </tr>
</table>"""
