"""Modulo `features/quotes/rendering/context_builder.py` dedicato a contesto costruttore (del modulo Preventivi e Conferme)."""
from datetime import datetime
from functools import lru_cache
import json
from typing import Any, Optional

from core.paths import resource_path
from core.property_profile import DEFAULT_PROPERTY_PROFILE, get_property_profile
from features.quotes.domain.document import Document
from features.quotes.domain.enums import DocumentKind, DiscountType, PricingLogic
from features.quotes.domain.value_objects import Language, round_currency
from features.quotes.domain.interfaces import ConfigurationRepository
from features.quotes.domain.line_items import RoomLineItem
from services.contracts.payments import get_payment_gateway_display_name


DEFAULT_HOTEL_NAME = DEFAULT_PROPERTY_PROFILE.hotel_name


class DocumentContextBuilder:
    """Classe `DocumentContextBuilder` che rappresenta e gestisce documento contesto costruttore (del modulo Preventivi e Conferme).

    Attributes:
        _config_repo: Parametro relativo a configurazione repository (`_config_repo`).
    """

    def __init__(self, config_repo: Optional[ConfigurationRepository] = None) -> None:
        """Inizializza una nuova istanza di `DocumentContextBuilder` configurando lo stato interno e le dipendenze.

        Args:
            config_repo (Optional[ConfigurationRepository]): Parametro relativo a configurazione repository (`config_repo`).
        """
        self._config_repo = config_repo

    @staticmethod
    def apply_validity_placeholders(
        content: str,
        validity_date: Any,
        validity_time: Any,
    ) -> str:
        """Esegue la procedura di validità offerta placeholders (`apply_validity_placeholders`) di `DocumentContextBuilder`.

        Args:
            content (str): Parametro relativo a contenuto (`content`).
            validity_date (Any): Data o timestamp di riferimento per validità offerta data (`validity_date`).
            validity_time (Any): Parametro relativo a validità offerta orario (`validity_time`).

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if not content:
            return ""
        out = content
        if validity_time:
            time_str = (
                validity_time.strftime("%H:%M")
                if hasattr(validity_time, "strftime")
                else str(validity_time)
            )
            out = out.replace("[ORA]", time_str).replace("[TIME]", time_str)
        if validity_date:
            date_str = (
                validity_date.strftime("%d/%m/%Y")
                if hasattr(validity_date, "strftime")
                else str(validity_date)
            )
            for token in (
                "[DATA DI VALIDITA\u2019]",
                "[DATA DI VALIDITA']",
                "[DATA DI VALIDITA\u20ac]",
                "[DATA DI VALIDITA]",
                "[VALIDITY DATE]",
            ):
                out = out.replace(token, date_str)
        return out

    def _get_hotel_name(self) -> str:
        """Recupera e restituisce hotel nome (`_get_hotel_name`) di `DocumentContextBuilder`.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        if self._config_repo is not None:
            configured = self._config_repo.get_setting("hotel_name", None)
            if configured and str(configured).strip():
                return str(configured).strip()
        return DEFAULT_HOTEL_NAME

    def build(self, document: Document) -> dict[str, Any]:
        """Esegue l'operazione di costruzione (`build`) di `DocumentContextBuilder`.

        Args:
            document (Document): Entità di dominio `Document` (Preventivo o Conferma).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        labels = self._get_labels(document.language)
        hotel_name = self._get_hotel_name()
        labels["hotel_name"] = hotel_name
        intro_text = self._get_intro(document, labels, hotel_name)
        labels["intro"] = intro_text

        is_it = document.language == Language.IT
        is_quote = document.kind == DocumentKind.QUOTATION
        is_conf = document.kind == DocumentKind.CONFIRMATION

        adults_lbl = labels.get("adults", "Adulti")
        children_lbl = labels.get("children", "Bambini")
        infants_lbl = labels.get("wa_infants", labels.get("infants", "Neonati"))
        zero_guests_lbl = labels.get("zero_guests", "0 Ospiti")
        nights_unit_lbl = labels.get("nights_unit", "notti")
        proposal_word = labels.get("proposal_word", "Proposta")
        per_night_lbl = labels.get("per_night", "per notte")
        per_stay_lbl = labels.get("per_stay", "per soggiorno")

        def _format_guests(adults: int, children: int, infants: int) -> str:
            """Formatta e genera l'output per ospiti (`_format_guests`) di `DocumentContextBuilder`.

            Args:
                adults (int): Parametro relativo a adulti (`adults`).
                children (int): Parametro relativo a bambini (`children`).
                infants (int): Parametro relativo a neonati (`infants`).

            Returns:
                str: Stringa formattata o percorso risultante dall'elaborazione.
            """
            parts = []
            if adults > 0:
                parts.append(f"{adults} {adults_lbl}")
            if children > 0:
                parts.append(f"{children} {children_lbl}")
            if infants > 0:
                parts.append(f"{infants} {infants_lbl}")
            return ", ".join(parts) if parts else zero_guests_lbl

        is_group_series = bool(getattr(document, "is_group_series", False))
        is_multi_option = (
            bool(getattr(document, "is_multi_option", False))
            and not document.is_group
            and not is_group_series
            and is_quote
        )
        complimentary_lbl = str(labels.get("complimentary_label") or ("Omaggio (FOC)" if is_it else "Complimentary (FOC)"))

        # Check if rooms have multiple distinct date ranges across the document
        room_stays = [
            room.get_effective_stay(document.stay_period)
            for room in document.rooms
        ]
        distinct_stays = {(s.check_in, s.check_out) for s in room_stays}
        has_multiple_date_ranges = len(distinct_stays) > 1

        def _build_room_ctx(
            room: RoomLineItem,
            idx: int = 1,
            *,
            base_stay=None,
            force_multi_dates: Optional[bool] = None,
        ) -> dict[str, Any]:
            """Costruisce e restituisce camera contesto (`_build_room_ctx`) di `DocumentContextBuilder`.

            Args:
                room (RoomLineItem): Parametro relativo a camera (`room`).
                idx (int): Parametro relativo a idx (`idx`).
                base_stay: Periodo soggiorno di riferimento (default `document.stay_period`).
                force_multi_dates (Optional[bool]): Sovrascrittura opzionale flag date multiple.

            Returns:
                dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
            """
            ref_stay = base_stay if base_stay is not None else document.stay_period
            proposal_label = f"{proposal_word} {idx}"
            is_comp = bool(getattr(room, "is_complimentary", False))
            line_tot = 0.0 if is_comp else room.calculate_total(ref_stay)
            room_disc_amount = round_currency(document.discount.calculate_savings(line_tot))
            prop_city_tax = document.calculate_proposal_city_tax(room)
            prop_included_tax = prop_city_tax if document.include_city_tax_in_total else 0.0
            proposal_room_grand_total = round_currency(max(0.0, line_tot - room_disc_amount) + prop_included_tax)
            prop_sub_full, prop_disc_full, prop_grand_full = document.calculate_proposal_breakdown(room)
            prop_gross_before_disc = round_currency(prop_sub_full + prop_included_tax)

            eff_stay = room.get_effective_stay(ref_stay)
            has_var_daily = bool(getattr(room, "has_variable_daily_prices", False)) and not is_comp
            daily_prices_ctx = [
                {
                    "day": d_iso,
                    "day_str": f"{d_iso[8:10]}/{d_iso[5:7]}/{d_iso[0:4]}" if len(d_iso) == 10 else d_iso,
                    "price": p_eur,
                }
                for d_iso, p_eur in (getattr(room, "daily_prices", ()) or ())
            ]
            multi_flag = has_multiple_date_ranges if force_multi_dates is None else bool(force_multi_dates)
            has_custom_dates = bool(
                multi_flag
                or (
                    room.custom_stay is not None
                    and (
                        eff_stay.check_in != ref_stay.check_in
                        or eff_stay.check_out != ref_stay.check_out
                    )
                )
            )
            dates_tag = ""
            if has_custom_dates:
                cin_s = eff_stay.check_in.strftime("%d/%m/%Y")
                cout_s = eff_stay.check_out.strftime("%d/%m/%Y")
                n_str = f"{eff_stay.nights} {nights_unit_lbl}"
                dates_tag = f"({cin_s} - {cout_s}, {n_str})"

            room_rp = (getattr(room, "snapshot_rate_plan_name", "") or "").strip()
            room_rp_conds = (getattr(room, "snapshot_rate_plan_conditions", "") or "").strip()
            has_custom_rp = bool(room_rp)
            if (
                has_custom_rp
                and not room_rp_conds
                and document.rate_plan
                and (document.rate_plan.name or "").strip().lower() == room_rp.lower()
            ):
                room_rp_conds = (document.rate_plan.conditions or "").strip()

            eff_rp = room_rp or (document.rate_plan.name if document.rate_plan else "") or ""
            eff_rp_conds = room_rp_conds if has_custom_rp else (document.rate_plan.conditions if document.rate_plan else "") or ""

            stay_n = (getattr(room, "stay_note", "") or "").strip()
            clean_n = (getattr(room, "cleaning_note", "") or "").strip()
            meal_n = (getattr(room, "meal_note", "") or "").strip()
            pms_notes_list = []
            if stay_n:
                pms_notes_list.append({
                    "type": "stay",
                    "label": labels.get("stay_note_label", "Soggiorno"),
                    "text": stay_n,
                })
            if clean_n:
                pms_notes_list.append({
                    "type": "cleaning",
                    "label": labels.get("cleaning_note_label", "Pulizia"),
                    "text": clean_n,
                })
            if meal_n:
                pms_notes_list.append({
                    "type": "meal",
                    "label": labels.get("meal_note_label", "Pasti"),
                    "text": meal_n,
                })

            return {
                "snapshot_room_name": room.snapshot_room_name,
                "rate_plan_name": eff_rp,
                "snapshot_rate_plan_name": room_rp if has_custom_rp else "",
                "rate_plan_conditions": room_rp_conds if has_custom_rp else "",
                "snapshot_rate_plan_conditions": room_rp_conds if has_custom_rp else "",
                "has_custom_rate_plan": has_custom_rp,
                "stay_note": stay_n,
                "cleaning_note": clean_n,
                "meal_note": meal_n,
                "pms_notes": pms_notes_list,
                "has_pms_notes": len(pms_notes_list) > 0,
                "snapshot_room_description": room.snapshot_room_description,
                "board_basis": room.snapshot_board_name,
                "board_description": room.snapshot_board_description,
                "snapshot_board_description": room.snapshot_board_description,
                "rooms_count": room.quantity,
                "adults_count": room.occupancy.adults,
                "children_count": room.occupancy.children,
                "infants_count": room.occupancy.infants,
                "guests_str": _format_guests(
                    room.occupancy.adults,
                    room.occupancy.children,
                    room.occupancy.infants,
                ),
                "has_custom_dates": has_custom_dates,
                "check_in": eff_stay.check_in.strftime("%d/%m/%Y"),
                "check_out": eff_stay.check_out.strftime("%d/%m/%Y"),
                "nights": eff_stay.nights,
                "dates_tag": dates_tag,
                "unit_price": 0.0 if is_comp else room.unit_price,
                "rate_type": room.rate_type.value,
                "is_complimentary": is_comp,
                "complimentary_label": complimentary_lbl,
                "has_daily_prices": bool(daily_prices_ctx) and not is_comp,
                "has_variable_daily_prices": has_var_daily,
                "daily_prices": daily_prices_ctx,
                "unit_label": (
                    per_night_lbl
                    if room.rate_type.value == "PER_NIGHT"
                    else per_stay_lbl
                ),
                "total_line_price": line_tot,
                "price_display_str": complimentary_lbl if is_comp else f"{line_tot:.2f} euro",
                "rate_display_str": (
                    complimentary_lbl
                    if is_comp
                    else (
                        f"{line_tot:.2f} euro"
                        if has_var_daily
                        else f"{room.unit_price:.2f} euro ({per_night_lbl if room.rate_type.value == 'PER_NIGHT' else per_stay_lbl})"
                    )
                ),
                "proposal_number": idx,
                "proposal_label": proposal_label,
                "proposal_grand_total": proposal_room_grand_total,
                "proposal_discount": room_disc_amount,
                "proposal_full_subtotal": prop_sub_full,
                "proposal_gross_before_discount": prop_gross_before_disc,
                "proposal_city_tax_amount": prop_city_tax,
                "proposal_full_discount": prop_disc_full,
                "proposal_with_extras_total": prop_grand_full,
                "proposal_has_strikethrough": bool(
                    prop_disc_full > 0 and prop_gross_before_disc > prop_grand_full
                ),
            }

        rooms_ctx = [_build_room_ctx(room, i) for i, room in enumerate(document.rooms, start=1)]

        included_label = str(labels.get("included_label") or ("Incluso" if is_it else "Included"))

        def _build_supplement_ctx(supp: Any, stay_ref: Any, party_ref: Any) -> dict[str, Any]:
            """Costruisce il contesto di visualizzazione di un supplemento (`_build_supplement_ctx`).

            Args:
                supp (Any): Riga supplemento del documento o di un gruppo della serie.
                stay_ref (Any): Periodo soggiorno di calcolo.
                party_ref (Any): Composizione ospiti di calcolo.

            Returns:
                dict[str, Any]: Dizionario pronto per template HTML/DOCX/WhatsApp/Excel.
            """
            calc_price = round_currency(supp.calculate_total(stay_ref, party_ref))
            is_complimentary = bool(calc_price <= 0.0)
            detail_str = _format_supplement_pricing_detail(
                supp=supp,
                stay=stay_ref,
                party=party_ref,
                labels=labels,
                is_it=is_it,
                is_complimentary=is_complimentary,
            )
            eff_qty = supp.calculate_effective_pms_quantity(stay_ref, party_ref)
            return {
                "snapshot_supplement_name": supp.snapshot_supplement_name,
                "snapshot_supplement_description": supp.snapshot_supplement_description,
                "quantity": supp.quantity,
                "unit_price": round_currency(supp.default_price),
                "pricing_logic": supp.pricing_logic.value,
                "effective_quantity": eff_qty,
                "calculated_price": calc_price,
                "is_complimentary": is_complimentary,
                "pricing_detail_str": detail_str,
                "detail_suffix": f" ({detail_str})" if detail_str else "",
                "price_display_str": included_label if is_complimentary else f"{calc_price:.2f} euro",
            }

        series_groups_ctx: list[dict[str, Any]] = []
        unique_room_catalog: list[dict[str, str]] = []
        unique_board_catalog: list[dict[str, str]] = []
        seen_room_descs: set[str] = set()
        seen_board_descs: set[str] = set()

        if is_group_series:
            for g_idx, grp in enumerate(getattr(document, "group_series", None) or [], start=1):
                g_stay = grp.stay_period
                g_eff_stay = grp.effective_stay
                g_supp_stay = grp.effective_supplement_stay
                g_party = grp.effective_party_composition
                grp_rooms_ctx: list[dict[str, Any]] = []
                for r_idx, r in enumerate(grp.rooms, start=1):
                    r_ctx = _build_room_ctx(r, r_idx, base_stay=g_stay, force_multi_dates=False)
                    grp_rooms_ctx.append(r_ctx)
                    r_name_k = (r.snapshot_room_name or "").strip()
                    r_desc_v = (r.snapshot_room_description or "").strip()
                    if r_name_k and r_desc_v and r_name_k.lower() not in seen_room_descs:
                        seen_room_descs.add(r_name_k.lower())
                        unique_room_catalog.append({"name": r_name_k, "description": r_desc_v})
                    b_name_k = (r.snapshot_board_name or "").strip()
                    b_desc_v = (r.snapshot_board_description or "").strip()
                    if b_name_k and b_desc_v and b_name_k.lower() not in seen_board_descs:
                        seen_board_descs.add(b_name_k.lower())
                        unique_board_catalog.append({"name": b_name_k, "description": b_desc_v})

                grp_supps_ctx = [
                    _build_supplement_ctx(s, g_supp_stay, g_party)
                    for s in grp.supplements
                ]
                grp_label = (grp.label or "").strip() or f"Gruppo {g_idx}"
                series_groups_ctx.append(
                    {
                        "index": g_idx,
                        "group_id": grp.group_id,
                        "display_order": grp.display_order,
                        "label": grp_label,
                        "check_in": g_eff_stay.check_in.strftime("%d/%m/%Y"),
                        "check_out": g_eff_stay.check_out.strftime("%d/%m/%Y"),
                        "check_in_iso": g_eff_stay.check_in.isoformat(),
                        "check_out_iso": g_eff_stay.check_out.isoformat(),
                        "nights": g_eff_stay.nights,
                        "rooms_count": grp.total_rooms_count,
                        "room_nights": grp.total_room_nights,
                        "adults_count": grp.total_adults,
                        "children_count": grp.total_children,
                        "infants_count": grp.total_infants,
                        "total_guests": grp.total_guests,
                        "guests_str": _format_guests(grp.total_adults, grp.total_children, grp.total_infants),
                        "rooms": grp_rooms_ctx,
                        "supplements": grp_supps_ctx,
                        "rooms_subtotal": grp.rooms_subtotal,
                        "supplements_subtotal": grp.supplements_subtotal,
                        "subtotal": grp.subtotal,
                        "discount_type": grp.discount.kind.value,
                        "discount_amount": grp.discount_savings,
                        "discount_reason": grp.discount.reason or "",
                        "city_tax_amount": grp.calculate_city_tax(document.city_tax_policy),
                        "group_total": grp.group_total,
                        "notes": (grp.notes or "").strip(),
                        "pms_reservation_code": grp.pms_reservation_code or "",
                        "is_pms_inserted": grp.is_pms_inserted,
                    }
                )

        series_summary: dict[str, Any] = {}
        if is_group_series:
            all_grps = getattr(document, "group_series", None) or []
            if all_grps:
                first_ci = min(g.effective_stay.check_in for g in all_grps)
                last_co = max(g.effective_stay.check_out for g in all_grps)
            else:
                first_ci = document.stay_period.check_in
                last_co = document.stay_period.check_out
            series_summary = {
                "groups_count": len(all_grps),
                "total_rooms": sum(g.total_rooms_count for g in all_grps),
                "total_room_nights": sum(g.total_room_nights for g in all_grps),
                "total_adults": sum(g.total_adults for g in all_grps),
                "total_children": sum(g.total_children for g in all_grps),
                "total_infants": sum(g.total_infants for g in all_grps),
                "total_guests": sum(g.total_guests for g in all_grps),
                "total_guests_str": _format_guests(
                    sum(g.total_adults for g in all_grps),
                    sum(g.total_children for g in all_grps),
                    sum(g.total_infants for g in all_grps),
                ),
                "first_check_in": first_ci.strftime("%d/%m/%Y"),
                "last_check_out": last_co.strftime("%d/%m/%Y"),
                "series_subtotal": document.series_subtotal,
            }

        months_list = labels.get("months")
        if not isinstance(months_list, list) or len(months_list) < 13:
            months_list = [
                "", "January", "February", "March", "April", "May", "June",
                "July", "August", "September", "October", "November", "December",
            ]

        meetings_ctx = []
        for m in document.meetings:
            if m.meeting_date:
                m_name = months_list[m.meeting_date.month]
                end_d = getattr(m, "effective_end_date", None) or m.meeting_date
                if end_d > m.meeting_date:
                    end_m_name = months_list[end_d.month]
                    if end_d.month == m.meeting_date.month and end_d.year == m.meeting_date.year:
                        date_str = f"{m.meeting_date.day} - {end_d.day} {m_name} {m.meeting_date.year}"
                    else:
                        date_str = (
                            f"{m.meeting_date.day} {m_name} {m.meeting_date.year} - "
                            f"{end_d.day} {end_m_name} {end_d.year}"
                        )
                    end_date_str = f"{end_d.day} {end_m_name} {end_d.year}"
                else:
                    date_str = f"{m.meeting_date.day} {m_name} {m.meeting_date.year}"
                    end_date_str = date_str
            else:
                date_str = ""
                end_date_str = ""

            eff_s_t, eff_e_t = m.effective_time_range
            explicit_time = bool((getattr(m, "start_time", "") or "").strip() and (getattr(m, "end_time", "") or "").strip())
            time_range_str = f"{eff_s_t} - {eff_e_t}" if explicit_time else ""

            occupancy = m.occupancy_details or ""
            snapshot_max = m.max_occupancy
            if not occupancy and snapshot_max:
                arranged_word = labels.get("arranged_as", "disposti" if is_it else "arranged")
                layout_txt = f" {arranged_word} {m.layout}" if m.layout else ""
                occupancy = f"{snapshot_max} pax{layout_txt}"

            desc = (m.snapshot_meeting_room_description or "").strip()
            if desc and occupancy:
                norm_desc = desc.lower().replace("occupazione massima:", "").replace("maximum occupancy:", "").strip()
                norm_occ = occupancy.lower().strip()
                if norm_desc == norm_occ or desc.lower() == occupancy.lower():
                    desc = ""

            meetings_ctx.append({
                "snapshot_meeting_room_name": m.snapshot_meeting_room_name,
                "snapshot_meeting_room_description": desc,
                "snapshot_max_occupancy": snapshot_max,
                "date_str": date_str,
                "end_date_str": end_date_str,
                "duration_days": getattr(m, "duration_days", 1),
                "start_time": getattr(m, "start_time", "") or "",
                "end_time": getattr(m, "end_time", "") or "",
                "time_range_str": time_range_str,
                "duration_slot": m.duration_slot,
                "layout": m.layout,
                "occupancy_details": occupancy,
                "net_rate": m.net_rate,
                "vat_percentage": m.vat_percentage,
                "unit_vat_amount": m.unit_vat_amount,
                "unit_gross_rate": m.unit_gross_rate,
                "quantity": m.quantity,
                "total_gross_price": m.calculate_total(),
            })

        eff_party = document.effective_party_composition
        eff_supp_stay = document.effective_supplement_stay

        supplements_ctx = [
            _build_supplement_ctx(supp, eff_supp_stay, eff_party)
            for supp in document.supplements
        ]

        exp_date = document.validity.expiration_date if document.validity else None
        exp_time = document.validity.expiration_time if document.validity else None
        val_date_str = exp_date.strftime("%d/%m/%Y") if exp_date else None
        val_time_str = exp_time.strftime("%H:%M") if exp_time else None

        sorted_sections = sorted(document.sections, key=lambda s: s.display_order)

        def _render_sec_dict(sec) -> dict[str, Any]:
            """Formatta e genera l'output per secondi / sezione dizionario (`_render_sec_dict`) di `DocumentContextBuilder`.

            Args:
                sec: Parametro relativo a secondi / sezione (`sec`).

            Returns:
                dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
            """
            content = sec.snapshot_content
            has_validity_tokens = bool(
                content
                and any(
                    tok in content
                    for tok in (
                        "[ORA]",
                        "[TIME]",
                        "[DATA DI VALIDITA",
                        "[VALIDITY DATE]",
                    )
                )
            )
            if sec.internal_name == "Scadenza Offerta" or has_validity_tokens:
                content = self.apply_validity_placeholders(content, val_date_str, val_time_str)
            return {
                "section_id": sec.section_id,
                "snapshot_title": sec.snapshot_title,
                "snapshot_content": content,
                "display_order": sec.display_order,
                "internal_name": sec.internal_name,
            }

        other_sections_ctx = [
            _render_sec_dict(sec)
            for sec in sorted_sections
            if sec.internal_name != "Tassa Soggiorno"
        ]
        city_tax_ctx = next(
            (
                _render_sec_dict(sec)
                for sec in sorted_sections
                if sec.internal_name == "Tassa Soggiorno"
            ),
            None,
        )

        include_city_tax = bool(getattr(document, "include_city_tax_in_total", False))
        ct_policy = document.city_tax_policy
        ct_amount = float(document.city_tax_amount)
        ct_included_amount = float(document.included_city_tax_amount)
        ct_person_nights = int(document.city_tax_person_nights)
        use_comma_dec = document.language != Language.EN

        def _fmt_eur_localized(val: float) -> str:
            """Formatta un importo in euro secondo il separatore decimale della lingua attiva (`_fmt_eur_localized`).

            Args:
                val (float): Importo numerico da formattare.

            Returns:
                str: Stringa con due decimali localizzati.
            """
            txt = f"{float(val):.2f}"
            return txt.replace(".", ",") if use_comma_dec else txt

        ct_rate_str = _fmt_eur_localized(ct_policy.rate_per_person_night)
        ct_amount_str = _fmt_eur_localized(ct_included_amount if not is_multi_option else ct_amount)
        city_tax_included_statement = ""
        has_any_rooms = bool(document.all_rooms)
        if include_city_tax and has_any_rooms and ct_policy.rate_per_person_night > 0.0:
            rule_bits: list[str] = []
            if ct_policy.exempt_under_age > 0 and not ct_policy.apply_to_children:
                ex_tpl = str(
                    labels.get("city_tax_exemption_under_age")
                    or (
                        "esenti minori entro il {age}° anno d'età"
                        if is_it
                        else "exempt under {age} years old"
                    )
                )
                rule_bits.append(ex_tpl.format(age=ct_policy.exempt_under_age))
            if ct_policy.max_nights > 0:
                cap_tpl = str(
                    labels.get("city_tax_cap_max_nights")
                    or (
                        "max {max_nights} notti consecutive"
                        if is_it
                        else "max {max_nights} consecutive nights"
                    )
                )
                rule_bits.append(cap_tpl.format(max_nights=ct_policy.max_nights))
            rules_suffix = f" ({', '.join(rule_bits)})" if rule_bits else ""
            if is_multi_option:
                notice_tpl = str(
                    labels.get("city_tax_included_multi_option_notice")
                    or (
                        "Tassa di Soggiorno di € {rate} a persona, a notte inclusa nel totale di ciascuna proposta"
                        if is_it
                        else "City Tax of € {rate} per person, per night included in each proposal total"
                    )
                )
                city_tax_included_statement = notice_tpl.format(rate=ct_rate_str) + rules_suffix + "."
            else:
                notice_tpl = str(
                    labels.get("city_tax_included_notice")
                    or (
                        "Tassa di Soggiorno di € {rate} a persona, a notte inclusa nel totale (€ {amount})"
                        if is_it
                        else "City Tax of € {rate} per person, per night included in the total (€ {amount})"
                    )
                )
                city_tax_included_statement = (
                    notice_tpl.format(rate=ct_rate_str, amount=ct_amount_str) + rules_suffix + "."
                )
            city_tax_ctx = {
                "section_id": (city_tax_ctx.get("section_id") if isinstance(city_tax_ctx, dict) else 0) or 0,
                "snapshot_title": str(labels.get("city_tax_label") or ("Tassa di Soggiorno" if is_it else "City Tax")),
                "snapshot_content": city_tax_included_statement,
                "display_order": (city_tax_ctx.get("display_order") if isinstance(city_tax_ctx, dict) else 999) or 999,
                "internal_name": "Tassa Soggiorno",
                "is_included": True,
            }

        all_sections_rendered = [
            _render_sec_dict(s)
            for s in sorted_sections
            if not (include_city_tax and city_tax_included_statement and s.internal_name == "Tassa Soggiorno")
        ]

        if is_group_series:
            title_key = "quote_group_series" if is_quote else "confirmation_group_series"
        elif document.is_group:
            title_key = "quote_group" if is_quote else "confirmation_group"
        else:
            title_key = "quote" if is_quote else "confirmation"
        doc_title = labels.get(title_key, "Preventivo di Soggiorno")
        discount_savings = document.discount.calculate_savings(document.subtotal)

        multi_option_discount_note = ""
        if is_multi_option and document.discount.kind != DiscountType.NONE and document.discount.amount > 0:
            reason_txt = f" ({document.discount.reason})" if document.discount.reason else ""
            if document.discount.kind == DiscountType.PERCENTAGE:
                multi_option_discount_note = f"-{document.discount.amount:.0f}%{reason_txt}"
            else:
                multi_option_discount_note = f"-{document.discount.amount:.2f} euro{reason_txt}"

        ref_hash = document.hash_id or ""
        pending_lbl = labels.get("pending_save", "-- (In attesa di salvataggio)")
        if not is_quote and document.source_quote_hash:
            conf_origin = labels.get("conf_from_quote", "Conferma da Preventivo #{source_hash}").format(
                source_hash=document.source_quote_hash
            )
            base_ref = ref_hash if ref_hash else pending_lbl
            ref_display = f"{base_ref} ({conf_origin})"
        else:
            ref_display = ref_hash if ref_hash else pending_lbl

        total_guests_str = _format_guests(
            eff_party.adults,
            eff_party.children,
            eff_party.infants,
        )

        # Sanitize payment_link_url scheme to strictly http/https (prevent javascript: href injection)
        raw_pay_url = (document.payment_link_url or "").strip() if is_quote else ""
        safe_pay_url = (
            raw_pay_url
            if raw_pay_url.lower().startswith(("https://", "http://"))
            else ""
        )
        pay_amount_val = (document.payment_link_amount or 0.0) if is_quote else 0.0
        raw_gw_provider = (
            self._config_repo.get_setting("payment_gateway_provider", "teya")
            if self._config_repo is not None
            else "teya"
        )
        gateway_display_name = get_payment_gateway_display_name(raw_gw_provider or "teya") or "Teya"
        online_pay_tpl = labels.get(
            "online_payment_body",
            "Per confermare la prenotazione, puoi effettuare il pagamento sicuro di {amount} euro tramite il nostro gateway certificato {gateway_name}:",
        )
        online_pay_body = online_pay_tpl.format(
            amount=f"{pay_amount_val:.2f}",
            gateway_name=gateway_display_name,
        )
        prof = get_property_profile()
        check_in_time = str(
            (self._config_repo.get_setting("check_in_time", None) if self._config_repo is not None else None)
            or getattr(prof, "check_in_time", None)
            or "15:00"
        ).strip()
        check_out_time = str(
            (self._config_repo.get_setting("check_out_time", None) if self._config_repo is not None else None)
            or getattr(prof, "check_out_time", None)
            or "11:00"
        ).strip()

        eff_doc_rp_name = (document.rate_plan.name if document.rate_plan else "") or ""
        eff_doc_rp_conds = (document.rate_plan.conditions if document.rate_plan else "") or ""
        all_doc_rooms = list(document.all_rooms)
        has_per_room_rp = bool(all_doc_rooms) and all(
            bool((r.snapshot_rate_plan_name or "").strip()) for r in all_doc_rooms
        )
        if not is_multi_option and has_per_room_rp:
            distinct_room_rp_keys = {
                (r.snapshot_rate_plan_name or "").strip().lower()
                for r in all_doc_rooms
            }
            if len(distinct_room_rp_keys) == 1:
                uniform_rp_name = (all_doc_rooms[0].snapshot_rate_plan_name or "").strip()
                uniform_rp_conds = next(
                    (
                        (r.snapshot_rate_plan_conditions or "").strip()
                        for r in all_doc_rooms
                        if (r.snapshot_rate_plan_conditions or "").strip()
                    ),
                    "",
                )
                if not uniform_rp_conds and eff_doc_rp_name.strip().lower() == uniform_rp_name.lower():
                    uniform_rp_conds = eff_doc_rp_conds.strip()
                eff_doc_rp_name = uniform_rp_name
                eff_doc_rp_conds = uniform_rp_conds

        return {
            "document": document,
            "hotel_name": hotel_name,
            "payment_gateway_name": gateway_display_name,
            "check_in_time": check_in_time,
            "check_out_time": check_out_time,
            "lang": document.language.code,
            "language": document.language.code,
            "is_quote": is_quote,
            "is_confirmation": is_conf,
            "is_group": bool(document.is_group),
            "is_group_series": is_group_series,
            "series_summary": series_summary,
            "series_groups": series_groups_ctx,
            "series_subtotal": document.series_subtotal,
            "unique_room_catalog": unique_room_catalog,
            "unique_board_catalog": unique_board_catalog,
            "is_multi_option": is_multi_option,
            "multi_option_discount_note": multi_option_discount_note,
            "has_multiple_date_ranges": has_multiple_date_ranges,
            "proposals": rooms_ctx,
            "proposals_title": labels.get("proposals_title", "Proposte di Soggiorno"),
            "is_it": is_it,
            "doc_title": doc_title,
            "reference": ref_display,
            "ref_display": ref_display,
            "document_hash_id": document.hash_id or "",
            "source_quote_hash": document.source_quote_hash or "",
            "first_name": document.guest_name.first_name,
            "last_name": document.guest_name.last_name,
            "guest_name": {
                "first_name": document.guest_name.first_name,
                "last_name": document.guest_name.last_name,
                "full_name": document.guest_name.full_name,
            },
            "stay_period": {
                "check_in": document.stay_period.check_in,
                "check_out": document.stay_period.check_out,
                "check_in_str": document.stay_period.check_in.strftime("%d/%m/%Y"),
                "check_out_str": document.stay_period.check_out.strftime("%d/%m/%Y"),
                "nights": document.stay_period.nights,
            },
            "check_in_date": document.stay_period.check_in.strftime("%d/%m/%Y"),
            "check_out_date": document.stay_period.check_out.strftime("%d/%m/%Y"),
            "nights": document.stay_period.nights,
            "adults_count": eff_party.adults,
            "children_count": eff_party.children,
            "infants_count": eff_party.infants,
            "total_guests": eff_party.total_guests,
            "total_guests_str": total_guests_str,
            "party": {
                "adults": eff_party.adults,
                "children": eff_party.children,
                "infants": eff_party.infants,
                "total": eff_party.total_guests,
                "summary": total_guests_str,
            },
            "guest_notes": document.guest_notes.strip() if document.guest_notes else "",
            "rooms": rooms_ctx,
            "document_rooms": rooms_ctx,
            "supplements": supplements_ctx,
            "document_supplements": supplements_ctx,
            "sections": other_sections_ctx,
            "document_sections": other_sections_ctx,
            "all_sections": all_sections_rendered,
            "snapshot_city_tax": city_tax_ctx,
            "city_tax_section": city_tax_ctx,
            "include_city_tax_in_total": include_city_tax,
            "city_tax_amount": ct_amount,
            "included_city_tax_amount": ct_included_amount,
            "city_tax_person_nights": ct_person_nights,
            "city_tax_rate_per_person_night": ct_policy.rate_per_person_night,
            "city_tax_rate_str": ct_rate_str,
            "city_tax_max_nights": ct_policy.max_nights,
            "city_tax_exempt_under_age": ct_policy.exempt_under_age,
            "city_tax_included_statement": city_tax_included_statement,
            "meetings": meetings_ctx,
            "meetings_subtotal": document.meetings_subtotal,
            "rooms_subtotal": document.rooms_subtotal,
            "supplements_subtotal": document.supplements_subtotal,
            "subtotal": document.subtotal,
            "accommodation_total": document.accommodation_total,
            "gross_total_before_discount": document.gross_total_before_discount,
            "discount_name": document.discount.reason,
            "discount_reason": document.discount.reason,
            "discount_amount": discount_savings,
            "discount_savings": discount_savings,
            "has_strikethrough_total": bool(
                discount_savings > 0 and document.gross_total_before_discount > document.grand_total
            ),
            "grand_total": document.grand_total,
            "caparra_amount": document.caparra_amount if is_conf else 0.0,
            "payment_link_url": safe_pay_url,
            "payment_link_amount": pay_amount_val,
            "payment_link_reference": (document.payment_link_reference or "") if is_quote else "",
            "online_payment_body": online_pay_body,
            "has_payment_link": bool(is_quote and safe_pay_url),
            "balance_due": document.balance_due if is_conf else 0.0,
            "amount_due": document.balance_due if is_conf else 0.0,
            "snapshot_rate_plan_name": eff_doc_rp_name,
            "snapshot_rate_plan_conditions": eff_doc_rp_conds,
            "has_per_room_rate_plans": has_per_room_rp,
            "snapshot_payment_instructions": document.payment_terms.instructions,
            "snapshot_ending_text": (
                document.ending.text.strip()
                if document.ending.text
                else ""
            ),
            "validity_date": val_date_str,
            "validity_time": val_time_str,
            "generated_date": datetime.now().strftime("%d/%m/%Y"),
            "labels": labels,
        }

    def _get_labels(self, language: Language) -> dict[str, Any]:
        """Recupera e restituisce etichette (`_get_labels`) di `DocumentContextBuilder`.

        Args:
            language (Language): Parametro relativo a lingua (`language`).

        Returns:
            dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
        """
        path = resource_path("locales/document_labels.json")
        try:
            all_labels = _load_document_labels_json(path)
            base: dict[str, Any] = {}
            base.update(all_labels.get("IT", {}))
            if language.code != "IT":
                base.update(all_labels.get("EN", {}))
            if language.code in all_labels:
                base.update(all_labels[language.code])
            return base
        except Exception:
            return {}

    def _get_intro(self, document: Document, labels: dict[str, Any], hotel_name: str) -> str:
        """Recupera e restituisce testo introduttivo (`_get_intro`) di `DocumentContextBuilder`.

        Args:
            document (Document): Entità di dominio `Document` (Preventivo o Conferma).
            labels (dict[str, Any]): Parametro relativo a etichette (`labels`).
            hotel_name (str): Denominazione della struttura alberghiera.

        Returns:
            str: Stringa formattata o percorso risultante dall'elaborazione.
        """
        lang_code = document.language.code
        if document.kind == DocumentKind.QUOTATION:
            field_name = "intro_text"
            default_tpl = labels.get(
                "intro_quote_default",
                "La ringraziamo per l'interesse dimostrato verso {hotel_name}. Siamo lieti di presentarle la nostra migliore proposta.",
            )
        else:
            field_name = "confirmation_intro_text"
            default_tpl = labels.get(
                "intro_conf_default",
                "Siamo lieti di confermare la sua prenotazione presso {hotel_name}.",
            )

        if self._config_repo is not None:
            localized_val = self._config_repo.get_setting(f"{field_name}:{lang_code}", None)
            if localized_val:
                if "{hotel_name}" in str(localized_val):
                    return str(localized_val).replace("{hotel_name}", hotel_name)
                if hotel_name != DEFAULT_HOTEL_NAME and DEFAULT_HOTEL_NAME in str(localized_val):
                    return str(localized_val).replace(DEFAULT_HOTEL_NAME, hotel_name)
                return str(localized_val)

        return default_tpl.format(hotel_name=hotel_name)


def _format_supplement_pricing_detail(
    *,
    supp: Any,
    stay: Any,
    party: Any,
    labels: dict[str, Any],
    is_it: bool,
    is_complimentary: bool,
) -> str:
    """Formatta la stringa localizzata con tariffa e cadenza di un supplemento (`_format_supplement_pricing_detail`).

    Args:
        supp (Any): Riga supplemento del documento.
        stay (Any): Periodo di soggiorno effettivo.
        party (Any): Composizione ospiti effettiva.
        labels (dict[str, Any]): Dizionario etichette tradotte.
        is_it (bool): Indica se la lingua corrente è italiano.
        is_complimentary (bool): Indica se il supplemento ha totale nullo (omaggio).

    Returns:
        str: Stringa esplicativa (es. `'15.00 euro/notte × 3 notti'`) oppure stringa vuota.
    """
    if is_complimentary:
        return ""

    logic = getattr(supp, "pricing_logic", PricingLogic.PER_STAY)
    unit_price = round_currency(float(getattr(supp, "default_price", 0.0) or 0.0))
    qty = max(1, int(getattr(supp, "quantity", 1) or 1))
    eff_dur_fn = getattr(supp, "effective_duration_units", None)
    if callable(eff_dur_fn) and logic in (
        PricingLogic.PER_NIGHT,
        PricingLogic.PER_PERSON_PER_NIGHT,
    ):
        nights = max(1, int(eff_dur_fn(stay)))
    else:
        nights = max(1, int(getattr(stay, "nights", 1) or 1))
    if callable(eff_dur_fn) and logic in (
        PricingLogic.PER_DAY,
        PricingLogic.PER_PERSON_PER_DAY,
    ):
        days = max(1, int(eff_dur_fn(stay)))
    else:
        days = nights + 1
    guests = max(1, int(getattr(party, "total_guests", 1) or 1))

    night_sg = str(labels.get("unit_night_sg") or ("notte" if is_it else "night"))
    night_pl = str(labels.get("unit_night_pl") or ("notti" if is_it else "nights"))
    day_sg = str(labels.get("unit_day_sg") or ("giorno" if is_it else "day"))
    day_pl = str(labels.get("unit_day_pl") or ("giorni" if is_it else "days"))
    person_sg = str(labels.get("unit_person_sg") or ("persona" if is_it else "person"))
    guest_sg = str(labels.get("unit_guest_sg") or ("ospite" if is_it else "guest"))
    guest_pl = str(labels.get("unit_person_pl") or ("ospiti" if is_it else "guests"))

    night_word = night_sg if nights == 1 else night_pl
    day_word = day_sg if days == 1 else day_pl
    guest_word = guest_sg if guests == 1 else guest_pl
    qty_part = f" × {qty}" if qty > 1 else ""

    if logic in (PricingLogic.PER_STAY, PricingLogic.PER_UNIT):
        return f"{unit_price:.2f} euro × {qty}" if qty > 1 else ""
    if logic == PricingLogic.PER_NIGHT:
        return f"{unit_price:.2f} euro/{night_sg}{qty_part} × {nights} {night_word}"
    if logic == PricingLogic.PER_DAY:
        return f"{unit_price:.2f} euro/{day_sg}{qty_part} × {days} {day_word}"
    if logic == PricingLogic.PER_PERSON:
        return f"{unit_price:.2f} euro/{person_sg}{qty_part} × {guests} {guest_word}"
    if logic == PricingLogic.PER_PERSON_PER_NIGHT:
        return f"{unit_price:.2f} euro/{person_sg}/{night_sg}{qty_part} × {guests} {guest_word} × {nights} {night_word}"
    if logic == PricingLogic.PER_PERSON_PER_DAY:
        return f"{unit_price:.2f} euro/{person_sg}/{day_sg}{qty_part} × {guests} {guest_word} × {days} {day_word}"
    return f"{unit_price:.2f} euro × {qty}" if qty > 1 else ""


@lru_cache(maxsize=8)
def _load_document_labels_json(path: str) -> dict[str, Any]:
    """Carica e inizializza documento etichette JSON (`_load_document_labels_json`) (del modulo Preventivi e Conferme).

    Args:
        path (str): Percorso del file o della directory sul filesystem.

    Returns:
        dict[str, Any]: Dizionario strutturato con i dati risultanti dall'operazione.
    """
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
