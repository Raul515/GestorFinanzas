"""
Utilidades de Presentación y Renderizado para Pautas Deterministas de Gestión (Spec 008).
Genera tablas sinópticas, tarjetas de estrategia con cifras reales, controles interactivos de
asignación de capital y jerarquías de compensación compatibles con Streamlit (Light y Dark mode).
Completamente desacoplado del backend (Fase 3: Asignaciones Positivas y Barrido de Cierre).
"""

import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
import streamlit as st

from backend.domain.constants import (
    CategoryBlock,
    classify_category_block,
    is_joint_savings_subcategory,
    is_reserve_fund_subcategory,
    is_wants_reserve_subcategory,
)


class GuidelineSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ALERT = "alert"


def _build_eligible_compensation_options(raw_eligible: Any) -> Dict[Any, str]:
    """Construye el mapeo {subcategory_id: etiqueta} desde dict, _DataNode u objeto Pydantic."""
    options: Dict[Any, str] = {}
    for entry in raw_eligible:
        s_id = entry.get("subcategory_id") if isinstance(entry, dict) else getattr(entry, "subcategory_id", None)
        s_name = entry.get("name") if isinstance(entry, dict) else getattr(entry, "name", None)
        s_avail = entry.get("available_budget", 0.0) if isinstance(entry, dict) else getattr(entry, "available_budget", 0.0)
        if s_id is not None:
            options[int(s_id)] = f"{s_name} (Presup.: {float(s_avail or 0.0):,.2f} €)"
    return options


class _DataNode:
    """Adaptador ligero que permite acceder tanto por clave como por atributo a datos estructurados."""

    def __init__(self, data: Any):
        self._data = data

    def __getattr__(self, name: str) -> Any:
        if isinstance(self._data, dict):
            val = self._data.get(name)
        else:
            val = getattr(self._data, name, None)

        if isinstance(val, dict):
            return _DataNode(val)
        if isinstance(val, list):
            return [_DataNode(x) if isinstance(x, (dict, list)) else x for x in val]
        return val

    def __getitem__(self, item: Any) -> Any:
        if isinstance(self._data, dict):
            val = self._data[item]
        else:
            val = getattr(self._data, str(item))
        if isinstance(val, dict):
            return _DataNode(val)
        return val

    def __bool__(self) -> bool:
        return bool(self._data)

    def keys(self) -> List[Any]:
        if isinstance(self._data, dict):
            return list(self._data.keys())
        return []

    def get(self, key: str, default: Any = None) -> Any:
        if isinstance(self._data, dict):
            val = self._data.get(key, default)
        else:
            val = getattr(self._data, key, default)
        if isinstance(val, dict):
            return _DataNode(val)
        return val


def _to_node(data: Any) -> Any:
    if data is None or isinstance(data, _DataNode):
        return data
    return _DataNode(data)


def _get_severity_colors(severity: Any) -> Tuple[str, str, str]:
    """Retorna tupla de (color_borde, color_fondo, icono) según la severidad."""
    sev_str = str(getattr(severity, "value", severity)).lower()
    if sev_str == "alert":
        return "#c62828", "rgba(198, 40, 40, 0.08)", "🚨"
    if sev_str == "warning":
        return "#ef6c00", "rgba(239, 108, 0, 0.08)", "⚠️"
    return "#1565c0", "rgba(21, 101, 192, 0.08)", "💡"


def resolve_sweep_amount_from_margin(
    unassigned_cash: float,
    margin_mode: str,
    custom_amount: Optional[float] = None,
) -> Tuple[float, float]:
    """Calcula `(importe_a_barrer, margen_en_cuenta)` a partir del modo elegido (Spec 024)."""
    avail = round(max(0.0, float(unassigned_cash or 0.0)), 2)
    if avail <= 0.0:
        return 0.0, 0.0

    if margin_mode == "LEAVE_20":
        eff = round(max(0.0, avail - 20.0), 2)
        return eff, round(avail - eff, 2)
    if margin_mode == "LEAVE_50":
        eff = round(max(0.0, avail - 50.0), 2)
        return eff, round(avail - eff, 2)
    if margin_mode == "CUSTOM":
        raw = custom_amount if isinstance(custom_amount, (int, float)) else avail
        eff = round(min(max(0.0, float(raw)), avail), 2)
        return eff, round(max(0.0, avail - eff), 2)

    return avail, 0.0


def _render_sweep_margin_selector(unassigned_cash: float, m_key: str) -> Tuple[float, float]:
    """Renderiza el selector rápido de margen en cuenta para el Barrido de Fin de Ciclo."""
    avail = round(max(0.0, float(unassigned_cash or 0.0)), 2)
    options: List[str] = ["FULL"]
    if avail > 20.0:
        options.append("LEAVE_20")
    if avail > 50.0:
        options.append("LEAVE_50")
    options.append("CUSTOM")

    labels = {
        "FULL": f"💯 Barrer 100% ({avail:,.2f} €)",
        "LEAVE_20": f"🛟 Dejar 20 € (barrer {avail - 20.0:,.2f} €)",
        "LEAVE_50": f"🛟 Dejar 50 € (barrer {avail - 50.0:,.2f} €)",
        "CUSTOM": "✏️ Importe manual",
    }
    selected_mode = st.radio(
        "Importe a Barrer (Margen en Cuenta):",
        options=options,
        index=0,
        format_func=lambda opt: labels.get(opt, opt),
        horizontal=True,
        key=f"sweep_margin_mode_{m_key}",
    )
    if not isinstance(selected_mode, str) or selected_mode not in labels:
        selected_mode = "FULL"

    custom_val: Optional[float] = None
    if selected_mode == "CUSTOM":
        raw_input = st.number_input(
            "Importe manual a barrer (€):",
            min_value=0.01,
            max_value=max(0.01, avail),
            value=max(0.01, avail),
            step=5.0,
            key=f"sweep_custom_amount_{m_key}",
        )
        if isinstance(raw_input, (int, float)):
            custom_val = float(raw_input)

    eff_amount, left_margin = resolve_sweep_amount_from_margin(avail, selected_mode, custom_val)
    if left_margin > 0.005:
        st.caption(
            f"🛟 Barrerás **{eff_amount:,.2f} €** y dejarás **{left_margin:,.2f} €** de margen en cuenta "
            "(podrás barrer el resto más adelante dentro del cierre)."
        )
    return eff_amount, left_margin


_SWEEP_SPLIT_PRESETS: Dict[str, str] = {
    "SINGLE": "💯 100% a una hucha",
    "SPLIT_50_50": "⚖️ 50% / 50%",
    "SPLIT_80_20": "✨ 80% / 20%",
    "CUSTOM": "✏️ Reparto % personalizado",
}


def build_sweep_fund_options(
    savings_subcats: List[Dict[str, Any]],
    reserve_wants_subcats: List[Dict[str, Any]],
    needs_fund_subcats: List[Dict[str, Any]],
    is_ef_completed: bool,
) -> Dict[Any, str]:
    """Construye las huchas destino elegibles del barrido en los 3 bloques (Spec 024, Principio 8)."""
    options: Dict[Any, str] = {}
    for s in savings_subcats:
        if is_joint_savings_subcategory(s):
            continue
        options[s["id"]] = f"🔒 {s.get('nombre') or s.get('name')} (Ahorro)"
    if is_ef_completed:
        for s in reserve_wants_subcats:
            options[s["id"]] = f"🎯 {s.get('nombre') or s.get('name')} (Deseos)"
    for s in needs_fund_subcats:
        options[s["id"]] = f"🛒 {s.get('nombre') or s.get('name')} (Necesidades)"
    return options


def build_sweep_split_allocations(amount: float, rows: List[Tuple[Any, float]]) -> List[Dict[str, Any]]:
    """Convierte filas `(hucha, %)` en asignaciones al céntimo; la última fila absorbe el redondeo."""
    total = round(max(0.0, amount), 2)
    allocations: List[Dict[str, Any]] = []
    accumulated = 0.0
    for idx, (sub_id, pct) in enumerate(rows):
        if idx == len(rows) - 1:
            part = round(total - accumulated, 2)
        else:
            part = round(total * pct / 100.0, 2)
            accumulated = round(accumulated + part, 2)
        allocations.append({"subcategory_id": sub_id, "amount": part, "percentage": round(pct, 2)})
    return allocations


def _handle_sweep_response(res: Any, success_msg: str, success_icon: str) -> None:
    """Gestiona la respuesta del backend tras ejecutar un barrido (toast + rerun o error legible)."""
    if res and res.get("success"):
        st.toast(success_msg, icon=success_icon)
        st.rerun()
    else:
        detail = res.get("detail") if isinstance(res, dict) and res.get("detail") else None
        st.error(detail or "No se pudo ejecutar el barrido en el backend.")


def _render_sweep_destination_and_execute(
    *,
    m_key: str,
    eff_amount: float,
    fund_options: Dict[Any, str],
    default_target: Any,
    select_key: str,
    button_key: str,
    button_label: str,
    api_client: Any,
    is_confirmed: bool,
) -> None:
    """Selector de destino del barrido: 100 % a una hucha o reparto % libre multi-hucha (1..4 filas)."""
    fund_ids = list(fund_options.keys())
    if not fund_ids:
        st.warning("No hay huchas elegibles como destino del barrido. Crea una en **🏦 Estado Fondos / Huchas**.")
        return

    def _label(x: Any) -> str:
        return fund_options.get(x, f"Subcat {x}")

    preset = "SINGLE"
    if len(fund_ids) >= 2:
        raw_preset = st.radio(
            "Reparto del barrido entre tus huchas:",
            options=list(_SWEEP_SPLIT_PRESETS.keys()),
            index=0,
            format_func=lambda opt: _SWEEP_SPLIT_PRESETS.get(opt, opt),
            horizontal=True,
            key=f"sweep_split_preset_{select_key}",
        )
        if isinstance(raw_preset, str) and raw_preset in _SWEEP_SPLIT_PRESETS:
            preset = raw_preset

    btn_disabled_base = eff_amount <= 0.0 or not is_confirmed

    if preset == "SINGLE":
        col_sel, col_btn = st.columns([2, 1])
        with col_sel:
            target_id = st.selectbox(
                "Hucha destino del barrido:",
                options=fund_ids,
                index=fund_ids.index(default_target) if default_target in fund_ids else 0,
                format_func=_label,
                key=select_key,
            )
        with col_btn:
            st.markdown("<div style='margin-top: 26px;'></div>", unsafe_allow_html=True)
            if st.button(
                f"{button_label} ({eff_amount:,.2f} €)",
                disabled=btn_disabled_base,
                key=button_key,
                type="primary",
            ):
                if api_client and is_confirmed:
                    res = api_client.sweep_month_surplus(m_key, eff_amount, target_id, mode="DEFAULT_SAVINGS")
                    _handle_sweep_response(res, f"¡Barrido ejecutado ({eff_amount:,.2f} €)!", "🧹")
        return

    if preset == "SPLIT_50_50":
        base_pcts = [50.0, 50.0]
    elif preset == "SPLIT_80_20":
        base_pcts = [80.0, 20.0]
    else:
        max_rows = min(4, len(fund_ids))
        raw_rows = st.selectbox(
            "Número de huchas destino (máximo 4):",
            options=list(range(2, max_rows + 1)),
            index=0,
            key=f"sweep_split_rows_{select_key}",
        )
        n_rows = raw_rows if isinstance(raw_rows, int) else 2
        even = round(100.0 / n_rows, 1)
        base_pcts = [even] * (n_rows - 1) + [round(100.0 - even * (n_rows - 1), 1)]

    ordered_candidates = [default_target] + [fid for fid in fund_ids if fid != default_target] if default_target in fund_ids else fund_ids
    rows: List[Tuple[Any, float]] = []
    sum_pct = 0.0
    for i, base_pct in enumerate(base_pcts):
        c_sel, c_pct = st.columns([1.6, 1])
        with c_sel:
            default_id = ordered_candidates[i % len(ordered_candidates)]
            row_sub_id = st.selectbox(
                f"Hucha {i + 1}:",
                options=fund_ids,
                index=fund_ids.index(default_id),
                format_func=_label,
                key=f"sweep_split_sub_{preset}_{len(base_pcts)}_{i}_{select_key}",
            )
        with c_pct:
            if preset == "CUSTOM":
                raw_pct = st.number_input(
                    f"% Hucha {i + 1}:",
                    min_value=1.0,
                    max_value=100.0,
                    step=5.0,
                    value=base_pct,
                    key=f"sweep_split_pct_{len(base_pcts)}_{i}_{select_key}",
                )
                row_pct = raw_pct if isinstance(raw_pct, (int, float)) else base_pct
            else:
                row_pct = base_pct
                st.markdown(
                    f"<div style='margin-top: 30px; font-weight: 600;'>{row_pct:.0f}% · {eff_amount * row_pct / 100.0:,.2f} €</div>",
                    unsafe_allow_html=True,
                )
        sum_pct += row_pct
        rows.append((row_sub_id, row_pct))

    selected_ids = [r[0] for r in rows]
    is_sum_valid = abs(sum_pct - 100.0) < 0.01
    is_unique = len(set(selected_ids)) == len(selected_ids)
    if not is_unique:
        st.warning("⚠️ Elige una hucha distinta en cada fila del reparto.")
    elif is_sum_valid:
        preview = " · ".join(
            f"{_label(a['subcategory_id'])}: **{a['amount']:,.2f} €**"
            for a in build_sweep_split_allocations(eff_amount, rows)
        )
        st.caption(f"✅ Reparto completo (100%): {preview}")
    else:
        st.warning(f"⚠️ La suma de porcentajes debe ser 100% (actual: {sum_pct:.1f}%).")

    if st.button(
        f"⚡ Ejecutar Reparto ({eff_amount:,.2f} €)",
        disabled=btn_disabled_base or not is_sum_valid or not is_unique,
        key=f"btn_sweep_split_{select_key}",
        type="primary",
    ):
        if api_client and is_confirmed and is_sum_valid and is_unique:
            res = api_client.sweep_month_surplus(
                m_key,
                eff_amount,
                mode="CUSTOM_SPLIT",
                allocations=build_sweep_split_allocations(eff_amount, rows),
            )
            _handle_sweep_response(res, f"¡Barrido repartido entre {len(rows)} huchas ({eff_amount:,.2f} €)!", "🧹")


def render_monthly_guidelines_expander(
    report_data: Any,
    expanded: bool = False,
    subcategories: Optional[List[Dict[str, Any]]] = None,
    categories: Optional[List[Dict[str, Any]]] = None,
    api_client: Any = None,
) -> None:
    """
    Renderiza el componente desplegable de pautas de actuación y compensación mensual en Streamlit.
    Acepta tanto diccionarios provenientes de la API como objetos serializados.
    Incorpora controles interactivos para ejecución de estrategias y barrido de fin de mes.
    """
    if not report_data:
        return

    report = _to_node(report_data)
    m_key = str(report.month_key or "curr")

    # Detección de mes vacío sin datos financieros (sin actividad contable)
    is_empty = (
        bool(getattr(report, "is_empty_month", False))
        or report.overall_status == "Mes sin Información Financiera"
        or (
            float(report.real_income or 0.0) == 0.0
            and float(report.real_needs or 0.0) == 0.0
            and float(report.real_wants or 0.0) == 0.0
            and float(report.real_savings or 0.0) == 0.0
            and not (report.guidelines and any("Optimizado" in (g.title or "") or "Colchón" in (g.title or "") for g in report.guidelines))
            and not getattr(report, "applied_strategy", None)
            and not getattr(report, "applied_strategies", None)
        )
    )

    if is_empty:
        expander_title = "ℹ️ Pautas de Actuación Presupuestaria (Mes sin Información Financiera)"
        with st.expander(expander_title, expanded=expanded):
            st.markdown(
                """<div style="background: rgba(128, 128, 128, 0.08); border-left: 5px solid #757575; padding: 12px 16px; border-radius: 6px; margin: 4px 0 10px 0;">
<span style="font-weight: 700; font-size: 14px; text-transform: uppercase; color: #757575;">ℹ️ Mes sin Información Financiera</span><br>
<span style="font-size: 13px; opacity: 0.9;">No se han registrado ingresos ni gastos en este mes. Las pautas deterministas y los cálculos 50/30/20 se activarán automáticamente en cuanto introduzcas datos presupuestarios o transacciones.</span>
</div>""",
                unsafe_allow_html=True,
            )
        return

    border_color, bg_color, icon = _get_severity_colors(report.status_severity)

    overall_status = report.overall_status or "Evaluación Presupuestaria"
    expander_title = (
        f"{icon} Pautas de Actuación y Compensación Presupuestaria ({overall_status})"
    )

    # Identificar subcategorías de Ahorro y Deseos
    savings_subcats: List[Dict[str, Any]] = []
    wants_subcats: List[Dict[str, Any]] = []
    needs_fund_subcats: List[Dict[str, Any]] = []
    emergency_subcat_id: Optional[int] = None

    if subcategories and categories:
        cat_map = {c.get("id"): c for c in categories}
        for s in subcategories:
            if s.get("is_archived", False):
                continue
            c_id = s.get("categoria_id") if s.get("categoria_id") is not None else s.get("category_id")
            cat = cat_map.get(c_id, {})
            cat_type = str(cat.get("tipo") or cat.get("type", "")).lower()
            cat_name = str(cat.get("nombre") or cat.get("name", "")).lower()
            s_name = str(s.get("nombre") or s.get("name", "")).lower()

            if cat_type == "ahorro" or "ahorro" in cat_name:
                savings_subcats.append(s)
                if "emergencia" in s_name:
                    emergency_subcat_id = s.get("id")
            elif "deseos" in cat_name or (cat_type == "gasto" and "deseos" in cat_name):
                wants_subcats.append(s)
            elif classify_category_block(cat) == CategoryBlock.NEEDS and is_reserve_fund_subcategory(s):
                needs_fund_subcats.append(s)

    reserve_wants_subcats: List[Dict[str, Any]] = [
        s for s in wants_subcats if is_wants_reserve_subcategory(s)
    ]

    with st.expander(expander_title, expanded=expanded):
        # 1. Resumen ejecutivo de cabecera
        w_adj = float(getattr(report, "wants_target_adjustment", 0.0) or 0.0)
        eff_wants = float(getattr(report, "effective_target_wants", 0.0) or 0.0)
        wants_hdr_label = (
            f"Deseos (Meta ajustada {eff_wants:,.2f} € [-{w_adj:,.2f} € comp.])"
            if w_adj > 0.0
            else "Deseos (30% meta)"
        )
        st.markdown(
            f"""<div style="background: {bg_color}; border-left: 5px solid {border_color}; padding: 10px 14px; border-radius: 6px; margin-bottom: 14px;">
<span style="font-weight: 700; font-size: 14px; text-transform: uppercase; color: {border_color};">{icon} Diagnóstico del Mes: {overall_status}</span><br>
<span style="font-size: 13px; opacity: 0.9;">Ingresos Reales: <strong>{float(report.real_income or 0.0):,.2f} €</strong> | Necesidades (50% meta): <strong>{float(report.real_needs or 0.0):,.2f} €</strong> | {wants_hdr_label}: <strong>{float(report.real_wants or 0.0):,.2f} €</strong> | Ahorro Real: <strong>{float(report.real_savings or 0.0):,.2f} € ({float(report.savings_rate or 0.0):.1f}%)</strong></span>
</div>""",
            unsafe_allow_html=True,
        )

        # 2. Tabla Sinóptica de Decisión Rápida (Formato HTML compacto inmune a sangrías CommonMark)
        synoptic_table = report.synoptic_table or []
        if synoptic_table:
            st.markdown("##### 📋 Tabla Sinóptica de Compensación Rápida")
            table_rows_html = ""
            for row in synoptic_table:
                touch_ef = str(row.touch_emergency_fund or "")
                ef_color = "#ef5350" if "NUNCA" in touch_ef or "NO" in touch_ef else "#2e7d32"
                table_rows_html += (
                    f'<tr style="border-bottom: 1px solid rgba(128, 128, 128, 0.2);">'
                    f'<td style="padding: 8px 10px; font-weight: 600; color: inherit;">{row.scenario_name}</td>'
                    f'<td style="padding: 8px 10px; color: inherit;">{row.funding_source}</td>'
                    f'<td style="padding: 8px 10px; text-align: center; font-weight: bold; color: {ef_color};">{touch_ef}</td>'
                    f'<td style="padding: 8px 10px; color: inherit;">{row.budget_action}</td>'
                    f'</tr>'
                )

            clean_table_html = (
                '<div style="overflow-x: auto; margin-bottom: 1.25rem;">'
                '<table style="width: 100%; border-collapse: collapse; font-size: 12.5px; color: inherit;">'
                '<thead><tr style="background-color: #1565c0; color: #ffffff;">'
                '<th style="padding: 8px 10px; text-align: left; border-top-left-radius: 4px;">Tipo de Situación</th>'
                '<th style="padding: 8px 10px; text-align: left;">¿De dónde se saca el dinero?</th>'
                '<th style="padding: 8px 10px; text-align: center;">¿Se toca el Fondo de Emergencia?</th>'
                '<th style="padding: 8px 10px; text-align: left; border-top-right-radius: 4px;">Acción Presupuestaria</th>'
                f'</tr></thead><tbody>{table_rows_html}</tbody></table></div>'
            )
            st.markdown(clean_table_html, unsafe_allow_html=True)

        # 3. Detalle de Pautas y Estrategias Activas
        today = datetime.date.today()
        current_ym = today.strftime("%Y-%m")
        backend_sweep_flag = getattr(report, "is_cycle_end_window", None)
        if isinstance(backend_sweep_flag, bool):
            is_month_end_window = backend_sweep_flag
        else:
            is_month_end_window = (today.day >= 26 and m_key == current_ym) or (m_key < current_ym)
        unassigned_cash = float(report.unassigned_amount or 0.0)
        is_sweep_active = is_month_end_window and unassigned_cash > 5.0 and bool(savings_subcats)

        guidelines = report.guidelines or []
        visible_guidelines = []
        for g in guidelines:
            raw_scen = getattr(g.scenario_type, "value", g.scenario_type)
            scen_type = str(raw_scen or "")
            if "." in scen_type:
                scen_type = scen_type.split(".")[-1]

            if is_sweep_active:
                # A fin de mes, suprimir únicamente avisos redundantes de dinero sin asignar / óptimo,
                # manteniendo visibles las estrategias de asignación positiva (FIRE, Sinking, 80/20 y Bonus).
                if scen_type in ("HIGH_UNASSIGNED", "OPTIMAL"):
                    continue

            visible_guidelines.append(g)

        if visible_guidelines:
            st.markdown("##### 🔍 Pautas Operativas y Asignación con Cifras Reales")

        is_ef_completed = bool(report.is_emergency_fund_completed)
        ef_target = float(report.emergency_fund_target_months or 3.0)
        ef_coverage = float(report.emergency_fund_coverage_months or 0.0)

        for g_idx, g in enumerate(visible_guidelines):
            g_border, g_bg, g_icon = _get_severity_colors(g.severity)
            if "Optimizado" in (g.title or "") or "Asignado" in (g.title or ""):
                g_icon = "✅"
            raw_scen = getattr(g.scenario_type, "value", g.scenario_type)
            scen_type = str(raw_scen or "")
            if "." in scen_type:
                scen_type = scen_type.split(".")[-1]

            clean_title = (g.title or "").strip()
            # Si el título ya contiene un emoji al inicio, no duplicarlo
            if clean_title.startswith(("💡", "✅", "⚠️", "🚨", "🛡️", "🔍")):
                display_title = clean_title
            else:
                display_title = f"{g_icon} {clean_title}"

            st.markdown(
                f"""<div style="background: {g_bg}; border: 1px solid {g_border}; border-left: 6px solid {g_border}; border-radius: 8px; padding: 14px 18px; margin-bottom: 14px;">
<h4 style="margin: 0 0 6px 0; color: inherit; font-size: 16px; font-weight: 700;">{display_title}</h4>
<p style="margin: 0 0 10px 0; font-size: 13.5px; line-height: 1.45; color: inherit;">{g.summary_headline}</p>
<div style="background: rgba(0, 0, 0, 0.05); padding: 8px 12px; border-radius: 6px; font-size: 12.5px;"><strong>🛡️ Regla sobre el Fondo de Emergencia:</strong> {g.emergency_fund_rule}</div>
</div>""",
                unsafe_allow_html=True,
            )

            # Botón "↩️ Deshacer Estrategia" si el estado ya está optimizado, en colchón o asignado (centrado con popover de confirmación)
            if "Optimizado" in g.title or "Colchón Prudencial" in g.title or "Asignado" in g.title:
                st.markdown("<div style='margin-top: -6px; margin-bottom: 8px;'></div>", unsafe_allow_html=True)
                _, rev_center, _ = st.columns([1.2, 1.6, 1.2])
                with rev_center:
                    with st.popover("↩️ Deshacer Estrategia", help="Revierte la estrategia aplicada eliminando transacciones vinculadas y restaurando saldos", width="stretch"):
                        st.markdown("##### ⚠️ ¿Deshacer Estrategia?")
                        st.warning(
                            "¿Estás seguro de que deseas deshacer la estrategia aplicada? "
                            "Se revertirán las transacciones generadas y el saldo del Fondo de Emergencia volverá a su estado anterior."
                        )
                        if st.button("Sí, deshacer estrategia", key=f"btn_revert_strat_confirm_{m_key}_{g_idx}", type="primary", width="stretch"):
                            if api_client:
                                res = api_client.revert_guideline_strategy(month_key=m_key, scenario_type=scen_type)
                                if res and res.get("success"):
                                    st.toast("Estrategia deshecha exitosamente. El capital vuelve a estar disponible.", icon="↩️")
                                    st.rerun()
                                else:
                                    st.error("No se pudo revertir la estrategia en el backend.")

            # A. Jerarquía de Compensación (si aplica: déficit)
            comp_steps = g.compensation_hierarchy or []
            if comp_steps:
                st.markdown("**Jerarquía de Compensación Presupuestaria:**")
                for step in comp_steps:
                    can_touch = bool(step.can_touch_emergency_fund)
                    ef_tag = "⚠️ REQUIERE FUERZA MAYOR" if can_touch else "🔒 GASTO CORRIENTE"
                    amt = float(step.amount or 0.0)
                    amt_color = "#ef5350" if amt > 0 else "inherit"
                    border_step = "#ef5350" if can_touch else "#1565c0"
                    st.markdown(
                        f"""<div style="padding: 8px 12px; border-radius: 6px; margin-bottom: 6px; background: rgba(128,128,128,0.08); border-left: 4px solid {border_step}; font-size: 13px;">
<span style="font-weight: 700;">Línea {step.priority} ({step.source_block}):</span> <strong style="color: {amt_color};">{amt:,.2f} €</strong> — {step.action_text} <span style="font-size: 11px; float: right; opacity: 0.8; font-weight: 600;">{ef_tag}</span>
</div>""",
                        unsafe_allow_html=True,
                    )

            # Amortiguación interactiva de Necesidades desde Deseos (Fase 4: NEEDS_DEFICIT)
            if scen_type == "NEEDS_DEFICIT" and wants_subcats:
                excess_amt = float(g.delta_amount or 0.0)
                st.markdown(
                    f"""<div style="background: rgba(239, 108, 0, 0.08); border: 1px solid #ef6c00; border-left: 6px solid #ef6c00; border-radius: 8px; padding: 12px 16px; margin: 10px 0 12px 0;">
<h5 style="margin: 0 0 4px 0; color: inherit; font-size: 14.5px; font-weight: 700;">⚡ Amortiguar con Deseos del Mes (Protección del Fondo de Emergencia)</h5>
<p style="margin: 0; font-size: 13px; opacity: 0.95;">Absorbe el déficit de <strong>{excess_amt:,.2f} €</strong> reduciendo el presupuesto de Deseos de este mes (<strong>{m_key}</strong>) para evitar tocar tu Fondo de Emergencia.</p>
</div>""",
                    unsafe_allow_html=True,
                )
                raw_eligible_needs = getattr(g, "eligible_compensation_subcategories", None)
                if raw_eligible_needs is not None:
                    sub_opts_wants = _build_eligible_compensation_options(raw_eligible_needs)
                else:
                    sub_opts_wants = {s["id"]: s["nombre"] for s in wants_subcats}

                if not sub_opts_wants:
                    st.info(
                        f"Ninguna subcategoría de Deseos en {m_key} dispone de presupuesto ≥ {excess_amt:,.2f} € "
                        f"para amortiguar este déficit. La absorción pasará directamente al ahorro mensual (Línea 2)."
                    )
                else:
                    abs_col1, abs_col2 = st.columns([2, 1])
                    with abs_col1:
                        target_abs_id = st.selectbox(
                            "Subcategoría de Deseos a Reducir:",
                            options=list(sub_opts_wants.keys()),
                            format_func=lambda x: sub_opts_wants.get(x, f"Subcat {x}"),
                            key=f"needs_absorb_sub_{m_key}_{g_idx}",
                        )
                    with abs_col2:
                        st.markdown("<div style='margin-top: 26px;'></div>", unsafe_allow_html=True)
                        if st.button(f"⚡ Amortiguar ({excess_amt:,.2f} €)", key=f"btn_absorb_{m_key}_{g_idx}", type="primary"):
                            if api_client:
                                res = api_client.compensate_guideline_deficit(
                                    month_key=m_key,
                                    action_type="NEEDS_ABSORPTION_CURRENT_WANTS",
                                    amount=excess_amt,
                                    target_subcategory_id=target_abs_id,
                                )
                                if res and res.get("success"):
                                    st.toast(f"¡Amortiguación aplicada! Presupuesto reducido en {excess_amt:,.2f} €.", icon="⚡")
                                    st.rerun()
                                else:
                                    err_msg = res.get("detail") if isinstance(res, dict) and res.get("detail") else "No se pudo aplicar la amortiguación en el backend."
                                    st.error(err_msg)

            # B. Estrategias de Asignación de Capital (NEEDS_SURPLUS y EXTRAORDINARY_INCOME)
            strategies = g.strategies or []
            if strategies:
                st.markdown("**Estrategias de Asignación con Cifras Reales:**")

                applied_strategies_map = getattr(report, "applied_strategies", None)
                has_applied_sweep = bool(applied_strategies_map and applied_strategies_map.get("MONTH_END_SWEEP"))
                raw_avail = getattr(g, "available_allocation_amount", None)
                avail_alloc: Optional[float] = float(raw_avail) if raw_avail is not None else None
                absorbed_amt = float(getattr(g, "absorbed_amount", 0.0) or 0.0)
                wants_excess_amt = float(getattr(g, "wants_excess_amount", 0.0) or 0.0)
                is_liquidity_blocked = avail_alloc is not None and avail_alloc <= 5.0

                if avail_alloc is not None:
                    if is_liquidity_blocked:
                        if has_applied_sweep:
                            st.info(
                                f"🔒 **Liquidez ya liquidada por el Barrido de Fin de Mes** "
                                f"(sin asignar restante: **{avail_alloc:,.2f} €**). "
                                "Para aplicar otra estrategia sobre el excedente, pulsa primero **↩️ Deshacer Barrido** más abajo."
                            )
                        else:
                            st.info(
                                f"🔒 **Sin liquidez libre suficiente en cuenta corriente** "
                                f"(sin asignar actual: **{avail_alloc:,.2f} €**). "
                                "Los botones de asignación quedan deshabilitados para evitar dobles asignaciones."
                            )
                    elif absorbed_amt > 0.01:
                        st.info(
                            f"ℹ️ **Ajuste por liquidez libre real**: Excedente teórico **{float(g.delta_amount or 0.0):,.2f} €** · "
                            f"Ya absorbido por otros bloques/asignaciones **{absorbed_amt:,.2f} €** · "
                            f"**Disponible operable: {avail_alloc:,.2f} €**."
                        )

                if wants_excess_amt > 0.01:
                    st.warning(
                        f"⚠️ **Deseos excedidos (+{wants_excess_amt:,.2f} € sobre el 30%)**: "
                        "No es recomendable desviar el 20% adicional hacia Deseos este mes; prioriza **Acelerador FIRE** o **Sinking Fund**."
                    )

                # Selector de modalidad para Excedente en Necesidades
                is_partial = False
                factor = 1.0
                if scen_type == "NEEDS_SURPLUS":
                    default_mode_idx = 0 if is_month_end_window else 1
                    mode_col1, mode_col2 = st.columns([1.8, 1])
                    with mode_col1:
                        mode_sel = st.radio(
                            "Modalidad de Traspaso del Excedente:",
                            ["Traspaso Total (100%)", "Traspaso con Colchón Prudencial (50% en Necesidades)"],
                            index=default_mode_idx,
                            horizontal=True,
                            key=f"mode_surplus_{m_key}_{g_idx}",
                        )
                        is_partial = "50%" in mode_sel
                        factor = 0.5 if is_partial else 1.0
                    with mode_col2:
                        base_surplus_val = float(g.delta_amount or 0.0)
                        surplus_val = min(base_surplus_val, avail_alloc) if avail_alloc is not None else base_surplus_val
                        if is_partial:
                            st.info(f"💡 Traspasas {surplus_val * 0.5:,.2f} € y reservas {surplus_val * 0.5:,.2f} € internamente en Necesidades.")
                        else:
                            st.info(f"💡 Traspasas el 100% ({surplus_val:,.2f} €) a las partidas elegidas.")

                cols = st.columns(len(strategies))
                for s_idx, strat in enumerate(strategies):
                    with cols[s_idx]:
                        raw_items = strat.breakdown_items or []
                        items_html = "".join([f"<li style='margin-bottom: 5px;'>{it}</li>" for it in raw_items])
                        st.markdown(
                            f"""<div style="background: rgba(128,128,128,0.06); border: 1px solid rgba(128,128,128,0.2); border-radius: 8px; padding: 12px; margin-bottom: 10px;">
<span style="background: #1565c0; color: white; padding: 2px 6px; border-radius: 4px; font-size: 11px; font-weight: 700; text-transform: uppercase;">{strat.badge}</span>
<h5 style="margin: 8px 0 4px 0; font-size: 14px; font-weight: 700; color: inherit;">{strat.name}</h5>
<p style="font-size: 12px; opacity: 0.9; margin-bottom: 8px;">{strat.description}</p>
<ul style="padding-left: 18px; margin: 0; font-size: 12px; line-height: 1.4;">{items_html}</ul>
</div>""",
                            unsafe_allow_html=True,
                        )

                        # Controles interactivos y botón "⚡ Aplicar" (Fase 3)
                        raw_strat_base = float(strat.allocation_amount or g.delta_amount or 0.0)
                        surplus_base = min(raw_strat_base, avail_alloc) if avail_alloc is not None else raw_strat_base
                        eff_amount = surplus_base * factor

                        # --- ESTRATEGIA 1: FIRE (100% Ahorro) ---
                        if s_idx == 0 and scen_type == "NEEDS_SURPLUS":
                            if not is_ef_completed:
                                st.caption("🔒 **Fondo de Emergencia Incompleto**: Destino asignado forzosamente al fondo por salvaguarda patrimonial.")
                                target_sub_id = emergency_subcat_id or (savings_subcats[0]["id"] if savings_subcats else 1)
                            else:
                                sub_opts = {s["id"]: s["nombre"] for s in savings_subcats}
                                target_sub_id = st.selectbox(
                                    "Subcategoría Destino (Ahorro/Inversión):",
                                    options=list(sub_opts.keys()),
                                    format_func=lambda x: sub_opts.get(x, f"Subcat {x}"),
                                    key=f"fire_sub_{m_key}_{g_idx}",
                                )

                            if st.button(
                                f"⚡ Aplicar FIRE ({eff_amount:,.2f} €)",
                                disabled=is_liquidity_blocked,
                                key=f"btn_fire_{m_key}_{g_idx}",
                                type="primary",
                            ):
                                if api_client:
                                    payload = {
                                        "month_key": m_key,
                                        "strategy_type": "FIRE",
                                        "is_partial": is_partial,
                                        "savings_allocations": [{"subcategory_id": target_sub_id, "amount": eff_amount}],
                                        "wants_allocations": [],
                                    }
                                    res = api_client.apply_guideline_strategy(payload)
                                    if res and res.get("success"):
                                        st.toast(f"¡Acelerador FIRE aplicado exitosamente ({eff_amount:,.2f} €)!", icon="🚀")
                                        st.rerun()
                                    else:
                                        st.error("No se pudo aplicar la estrategia en el backend.")

                        # --- ESTRATEGIA 2: SINKING FUND (50% Medio Plazo + 50% Largo Plazo) ---
                        elif s_idx == 1 and scen_type == "NEEDS_SURPLUS":
                            half_amt = eff_amount * 0.5
                            sub_opts = {s["id"]: s["nombre"] for s in savings_subcats}
                            sub_keys = list(sub_opts.keys())

                            sub_med_id = st.selectbox(
                                f"Destino Medio Plazo (50% = {half_amt:,.2f} €):",
                                options=sub_keys,
                                index=0 if sub_keys else 0,
                                format_func=lambda x: sub_opts.get(x, f"Subcat {x}"),
                                key=f"sinking_med_{m_key}_{g_idx}",
                            )
                            sub_long_id = st.selectbox(
                                f"Destino Largo Plazo (50% = {half_amt:,.2f} €):",
                                options=sub_keys,
                                index=min(1, len(sub_keys) - 1) if sub_keys else 0,
                                format_func=lambda x: sub_opts.get(x, f"Subcat {x}"),
                                key=f"sinking_long_{m_key}_{g_idx}",
                            )

                            if st.button(
                                f"⚡ Aplicar Sinking Fund ({eff_amount:,.2f} €)",
                                disabled=is_liquidity_blocked,
                                key=f"btn_sinking_{m_key}_{g_idx}",
                            ):
                                if api_client:
                                    payload = {
                                        "month_key": m_key,
                                        "strategy_type": "SINKING_FUND",
                                        "is_partial": is_partial,
                                        "savings_allocations": [
                                            {"subcategory_id": sub_med_id, "amount": half_amt},
                                            {"subcategory_id": sub_long_id, "amount": half_amt},
                                        ],
                                        "wants_allocations": [],
                                    }
                                    res = api_client.apply_guideline_strategy(payload)
                                    if res and res.get("success"):
                                        st.toast("¡Sinking Fund aplicado exitosamente!", icon="🎯")
                                        st.rerun()
                                    else:
                                        st.error("No se pudo aplicar la estrategia en el backend.")

                        # --- ESTRATEGIA 3: REGLA 80/20 (80% Ahorro + 20% Deseos) ---
                        elif s_idx == 2 and scen_type == "NEEDS_SURPLUS":
                            amt_80 = eff_amount * 0.8
                            amt_20 = eff_amount * 0.2

                            # Destino Ahorro (80%)
                            if not is_ef_completed:
                                st.caption(f"🔒 **80% ({amt_80:,.2f} €)** al Fondo de Emergencia (en construcción).")
                                sub_80_id = emergency_subcat_id or (savings_subcats[0]["id"] if savings_subcats else 1)
                            else:
                                sub_opts_sav = {s["id"]: s["nombre"] for s in savings_subcats}
                                sub_80_id = st.selectbox(
                                    f"Destino Ahorro (80% = {amt_80:,.2f} €):",
                                    options=list(sub_opts_sav.keys()),
                                    format_func=lambda x: sub_opts_sav.get(x, f"Subcat {x}"),
                                    key=f"sub_80_{m_key}_{g_idx}",
                                )

                            # Destino Deseos (20%) — Solo Huchas / Fondos de provisión futura
                            has_reserve_wants = bool(reserve_wants_subcats)
                            wants_allocations: List[Dict[str, Any]] = []
                            is_split_valid = True

                            if not has_reserve_wants:
                                st.warning(
                                    "🔒 No hay subcategorías de **Hucha / Fondo en Deseos** "
                                    "(p. ej. *Hucha de Ocio* o *Fondo para Viajes y Vacaciones*). "
                                    "Crea una en Ajustes o utiliza **Acelerador FIRE** / **Sinking Fund**."
                                )
                            else:
                                sub_opts_wants = {s["id"]: s["nombre"] for s in reserve_wants_subcats}
                                split_wants = False
                                if len(reserve_wants_subcats) >= 2:
                                    split_wants = st.checkbox(
                                        f"Dividir el 20% ({amt_20:,.2f} €) entre varias huchas de deseos",
                                        value=False,
                                        key=f"chk_split_{m_key}_{g_idx}",
                                    )

                                if not split_wants:
                                    sub_20_id = st.selectbox(
                                        f"Hucha / Fondo de Deseos (+{amt_20:,.2f} € provisión):",
                                        options=list(sub_opts_wants.keys()),
                                        format_func=lambda x: sub_opts_wants.get(x, f"Subcat {x}"),
                                        key=f"wants_single_{m_key}_{g_idx}",
                                    )
                                    wants_allocations.append({"subcategory_id": sub_20_id, "amount": amt_20, "percentage": 20.0})
                                else:
                                    max_splits = min(4, len(reserve_wants_subcats))
                                    num_splits = st.selectbox(
                                        "Número de divisiones (máximo 4):",
                                        options=list(range(2, max_splits + 1)),
                                        index=0,
                                        key=f"num_splits_{m_key}_{g_idx}",
                                    )
                                    sum_pct = 0.0
                                    for sp_i in range(num_splits):
                                        sp_col1, sp_col2 = st.columns([1.5, 1])
                                        with sp_col1:
                                            sp_sub_id = st.selectbox(
                                                f"Hucha Deseos {sp_i+1}:",
                                                options=list(sub_opts_wants.keys()),
                                                index=min(sp_i, max(0, len(sub_opts_wants)-1)),
                                                format_func=lambda x: sub_opts_wants.get(x, f"Subcat {x}"),
                                                key=f"split_sub_{num_splits}_{sp_i}_{m_key}_{g_idx}",
                                            )
                                        with sp_col2:
                                            if num_splits == 2:
                                                default_pct = 10.0
                                            elif num_splits == 3:
                                                default_pct = 10.0 if sp_i == 0 else 5.0
                                            else:
                                                default_pct = 5.0

                                            sp_pct = st.number_input(
                                                f"% Partición {sp_i+1}:",
                                                min_value=5.0,
                                                max_value=20.0,
                                                step=5.0,
                                                value=default_pct,
                                                key=f"split_pct_{num_splits}_{sp_i}_{m_key}_{g_idx}",
                                            )
                                        sum_pct += sp_pct
                                        part_amt = eff_amount * (sp_pct / 100.0)
                                        wants_allocations.append({"subcategory_id": sp_sub_id, "amount": part_amt, "percentage": sp_pct})

                                    if abs(sum_pct - 20.0) < 0.01:
                                        st.success("✅ Reparto completado: 20.0%")
                                        is_split_valid = True
                                    else:
                                        st.warning(f"⚠️ La suma debe ser 20.0% (actual: {sum_pct:.1f}%)")
                                        is_split_valid = False

                            if wants_excess_amt > 0.01:
                                st.caption("⚠️ Deseos ya excedidos este mes: evita añadir más saldo a Deseos.")

                            if st.button(
                                f"⚡ Aplicar 80/20 ({eff_amount:,.2f} €)",
                                disabled=(not is_split_valid) or is_liquidity_blocked or (not has_reserve_wants),
                                key=f"btn_8020_{m_key}_{g_idx}",
                            ):
                                if api_client:
                                    payload = {
                                        "month_key": m_key,
                                        "strategy_type": "HYBRID_80_20",
                                        "is_partial": is_partial,
                                        "savings_allocations": [{"subcategory_id": sub_80_id, "amount": amt_80}],
                                        "wants_allocations": wants_allocations,
                                    }
                                    res = api_client.apply_guideline_strategy(payload)
                                    if res and res.get("success"):
                                        st.toast("¡Estrategia 80/20 aplicada con éxito!", icon="✨")
                                        st.rerun()
                                    else:
                                        st.error("No se pudo aplicar la estrategia en el backend.")

                        # --- ESTRATEGIAS DE BONUS / PAGA EXTRA ---
                        # Estrategia 0: Inyección a Fondo de Emergencia
                        elif scen_type == "EXTRAORDINARY_INCOME" and s_idx == 0:
                            if not is_ef_completed:
                                st.caption("🔒 **Inyección a Fondo de Emergencia**: El extra se canaliza forzosamente al fondo hasta completar los 3 meses.")
                                target_bonus_sub = emergency_subcat_id or (savings_subcats[0]["id"] if savings_subcats else 1)
                                if st.button(
                                    f"⚡ Inyectar al Fondo ({eff_amount:,.2f} €)",
                                    disabled=is_liquidity_blocked,
                                    key=f"btn_bonus_ef_{m_key}_{g_idx}_{s_idx}",
                                    type="primary",
                                ):
                                    if api_client:
                                        payload = {
                                            "month_key": m_key,
                                            "strategy_type": "EXTRAORDINARY_INCOME",
                                            "is_partial": False,
                                            "savings_allocations": [{"subcategory_id": target_bonus_sub, "amount": eff_amount}],
                                            "wants_allocations": [],
                                        }
                                        res = api_client.apply_guideline_strategy(payload)
                                        if res and res.get("success"):
                                            st.toast("¡Fondo de Emergencia fortalecido con éxito!", icon="🛡️")
                                            st.rerun()
                            else:
                                st.caption("✅ **Fondo Completo**: Ya cubres la meta de 3 meses. Recomendamos la opción 2 (Regla 80/20), pero puedes reforzarlo si lo deseas.")
                                target_bonus_sub = emergency_subcat_id or (savings_subcats[0]["id"] if savings_subcats else 1)
                                if st.button(
                                    f"⚡ Reforzar Fondo ({eff_amount:,.2f} €)",
                                    disabled=is_liquidity_blocked,
                                    key=f"btn_bonus_ef_{m_key}_{g_idx}_{s_idx}",
                                ):
                                    if api_client:
                                        payload = {
                                            "month_key": m_key,
                                            "strategy_type": "EXTRAORDINARY_INCOME",
                                            "is_partial": False,
                                            "savings_allocations": [{"subcategory_id": target_bonus_sub, "amount": eff_amount}],
                                            "wants_allocations": [],
                                        }
                                        res = api_client.apply_guideline_strategy(payload)
                                        if res and res.get("success"):
                                            st.toast("¡Fondo de Emergencia reforzado con éxito!", icon="🛡️")
                                            st.rerun()

                        # Estrategia 1: Regla de Bonus (80% Inversión / 20% Hucha de Deseos)
                        elif scen_type == "EXTRAORDINARY_INCOME" and s_idx == 1:
                            sub_opts_sav = {s["id"]: s["nombre"] for s in savings_subcats}
                            sub_opts_wants = {s["id"]: s["nombre"] for s in reserve_wants_subcats}

                            if not is_ef_completed:
                                st.caption("🔒 **Bloqueado por Salvaguarda Patrimonial**: No se puede destinar capital extraordinario a ocio/disfrute mientras el Fondo de Emergencia no cubra los 3 meses mínimos obligatorios.")
                            elif not reserve_wants_subcats:
                                st.warning(
                                    "🔒 No hay subcategorías de **Hucha / Fondo en Deseos** "
                                    "(p. ej. *Hucha de Ocio* o *Fondo para Viajes y Vacaciones*)."
                                )
                                st.button(
                                    f"⚡ Aplicar Distribución de Bonus ({eff_amount:,.2f} €)",
                                    disabled=True,
                                    key=f"btn_bonus_split_{m_key}_{g_idx}_{s_idx}",
                                )
                            else:
                                st.caption("🎉 **Regla de Bonus (80/20)**: 80% a inversión y 20% a Hucha de Deseos (provisión futura).")
                                target_inv_id = st.selectbox(
                                    f"Inversión (80% = {eff_amount * 0.8:,.2f} €):",
                                    options=list(sub_opts_sav.keys()),
                                    format_func=lambda x: sub_opts_sav.get(x, f"Subcat {x}"),
                                    key=f"bonus_inv_{m_key}_{g_idx}_{s_idx}",
                                )
                                target_wants_id = st.selectbox(
                                    f"Hucha / Fondo de Deseos (20% = {eff_amount * 0.2:,.2f} €):",
                                    options=list(sub_opts_wants.keys()),
                                    format_func=lambda x: sub_opts_wants.get(x, f"Subcat {x}"),
                                    key=f"bonus_wants_{m_key}_{g_idx}_{s_idx}",
                                )
                                if wants_excess_amt > 0.01:
                                    st.caption("⚠️ Deseos ya excedidos este mes: evita añadir más saldo a Deseos.")
                                if st.button(
                                    f"⚡ Aplicar Distribución de Bonus ({eff_amount:,.2f} €)",
                                    disabled=is_liquidity_blocked,
                                    key=f"btn_bonus_split_{m_key}_{g_idx}_{s_idx}",
                                ):
                                    if api_client:
                                        payload = {
                                            "month_key": m_key,
                                            "strategy_type": "EXTRAORDINARY_INCOME",
                                            "is_partial": False,
                                            "savings_allocations": [{"subcategory_id": target_inv_id, "amount": eff_amount * 0.8}],
                                            "wants_allocations": [{"subcategory_id": target_wants_id, "amount": eff_amount * 0.2}],
                                        }
                                        res = api_client.apply_guideline_strategy(payload)
                                        if res and res.get("success"):
                                            st.toast("¡Bonus distribuido con éxito!", icon="🎉")
                                            st.rerun()

            # Ajuste compensatorio para exceso en Deseos (Fase 4: WANTS_DEFICIT + Spec 018 RF-4)
            if scen_type == "WANTS_DEFICIT" and wants_subcats:
                excess_amt = float(g.delta_amount or 0.0)
                try:
                    parts = m_key.split("-")
                    y, m = int(parts[0]), int(parts[1])
                    next_m_key = f"{y + 1}-01" if m == 12 else f"{y}-{m + 1:02d}"
                except Exception:
                    next_m_key = m_key

                st.markdown(
                    f"""<div style="background: rgba(198, 40, 40, 0.08); border: 1px solid #c62828; border-left: 6px solid #c62828; border-radius: 8px; padding: 12px 16px; margin: 12px 0;">
<h5 style="margin: 0 0 4px 0; color: inherit; font-size: 14.5px; font-weight: 700;">⚡ Opción A: Programar Ajuste Compensatorio al Próximo Mes ({next_m_key})</h5>
<p style="margin: 0; font-size: 13px; opacity: 0.95;">Restaura la disciplina patrimonial reduciendo en <strong>{excess_amt:,.2f} €</strong> el presupuesto de Deseos del mes siguiente (<strong>{next_m_key}</strong>) para devolver al ahorro lo restado este mes.</p>
</div>""",
                    unsafe_allow_html=True,
                )
                raw_eligible_wants = getattr(g, "eligible_compensation_subcategories", None)
                if raw_eligible_wants is not None:
                    eligible_opts = _build_eligible_compensation_options(raw_eligible_wants)
                    if not eligible_opts:
                        st.info(
                            f"Ninguna subcategoría de Deseos en {next_m_key} tiene presupuesto ≥ {excess_amt:,.2f} € "
                            f"(no se permiten presupuestos negativos). El recorte se aplicará directamente al **Tope Global del 30%** de {next_m_key}."
                        )
                        if st.button(
                            f"⚡ Recortar Tope 30% en {next_m_key} (-{excess_amt:,.2f} €)",
                            key=f"btn_wants_comp_{m_key}_{g_idx}",
                            type="primary",
                        ):
                            if api_client:
                                res = api_client.compensate_guideline_deficit(
                                    month_key=m_key,
                                    action_type="WANTS_TARGET_COMPENSATION_NEXT_MONTH",
                                    amount=excess_amt,
                                )
                                if res and res.get("success"):
                                    st.toast(f"¡Tope 30% de {next_m_key} recortado en -{excess_amt:,.2f} €!", icon="⚡")
                                    st.rerun()
                                else:
                                    err_msg = res.get("detail") if isinstance(res, dict) and res.get("detail") else "No se pudo programar el ajuste compensatorio en el backend."
                                    st.error(err_msg)
                    else:
                        eligible_opts["TARGET_30_PCT"] = (
                            f"🎯 Tope Global del 30% en {next_m_key} (-{excess_amt:,.2f} € sobre la meta)"
                        )
                        w_col1, w_col2 = st.columns([2, 1])
                        with w_col1:
                            target_sel = st.selectbox(
                                f"Subcategoría o Tope de Deseos a Reducir en {next_m_key}:",
                                options=list(eligible_opts.keys()),
                                format_func=lambda x: eligible_opts.get(x, str(x)),
                                key=f"wants_comp_sub_{m_key}_{g_idx}",
                            )
                        with w_col2:
                            st.markdown("<div style='margin-top: 26px;'></div>", unsafe_allow_html=True)
                            if st.button(f"⚡ Programar Recorte ({excess_amt:,.2f} €)", key=f"btn_wants_comp_{m_key}_{g_idx}", type="primary"):
                                if api_client:
                                    if target_sel == "TARGET_30_PCT":
                                        res = api_client.compensate_guideline_deficit(
                                            month_key=m_key,
                                            action_type="WANTS_TARGET_COMPENSATION_NEXT_MONTH",
                                            amount=excess_amt,
                                        )
                                    else:
                                        res = api_client.compensate_guideline_deficit(
                                            month_key=m_key,
                                            action_type="WANTS_COMPENSATION_NEXT_MONTH",
                                            amount=excess_amt,
                                            target_subcategory_id=int(target_sel),
                                        )
                                    if res and res.get("success"):
                                        st.toast(f"¡Ajuste compensatorio programado para {next_m_key} (-{excess_amt:,.2f} €)!", icon="⚡")
                                        st.rerun()
                                    else:
                                        err_msg = res.get("detail") if isinstance(res, dict) and res.get("detail") else "No se pudo programar el ajuste compensatorio en el backend."
                                        st.error(err_msg)
                else:
                    w_col1, w_col2 = st.columns([2, 1])
                    with w_col1:
                        sub_opts_wants = {s["id"]: s["nombre"] for s in wants_subcats}
                        target_next_id = st.selectbox(
                            f"Subcategoría de Deseos a Reducir en {next_m_key}:",
                            options=list(sub_opts_wants.keys()),
                            format_func=lambda x: sub_opts_wants.get(x, f"Subcat {x}"),
                            key=f"wants_comp_sub_{m_key}_{g_idx}",
                        )
                    with w_col2:
                        st.markdown("<div style='margin-top: 26px;'></div>", unsafe_allow_html=True)
                        if st.button(f"⚡ Programar Recorte ({excess_amt:,.2f} €)", key=f"btn_wants_comp_{m_key}_{g_idx}", type="primary"):
                            if api_client:
                                res = api_client.compensate_guideline_deficit(
                                    month_key=m_key,
                                    action_type="WANTS_COMPENSATION_NEXT_MONTH",
                                    amount=excess_amt,
                                    target_subcategory_id=target_next_id,
                                )
                                if res and res.get("success"):
                                    st.toast(f"¡Ajuste compensatorio programado para {next_m_key} (-{excess_amt:,.2f} €)!", icon="⚡")
                                    st.rerun()
                                else:
                                    err_msg = res.get("detail") if isinstance(res, dict) and res.get("detail") else "No se pudo programar el ajuste compensatorio en el backend."
                                    st.error(err_msg)

            # Congelación de ocio ante caída de ingresos (Fase 4: INCOME_SHORTFALL)
            if scen_type == "INCOME_SHORTFALL" and wants_subcats:
                st.markdown(
                    f"""<div style="background: rgba(2, 119, 189, 0.08); border: 1px solid #0277bd; border-left: 6px solid #0277bd; border-radius: 8px; padding: 12px 16px; margin: 12px 0;">
<h5 style="margin: 0 0 4px 0; color: inherit; font-size: 14.5px; font-weight: 700;">❄️ Protocolo de Contingencia: Congelar Deseos del Mes ({m_key})</h5>
<p style="margin: 0; font-size: 13px; opacity: 0.95;">Ante la caída imprevista de ingresos en <strong>{m_key}</strong>, reduce temporalmente a 0.00 € las partidas de Deseos para garantizar el pago de Necesidades Básicas.</p>
</div>""",
                    unsafe_allow_html=True,
                )
                if st.button(f"❄️ Congelar Deseos de Este Mes ({m_key})", key=f"btn_freeze_{m_key}_{g_idx}", type="primary"):
                    if api_client:
                        res = api_client.compensate_guideline_deficit(
                            month_key=m_key,
                            action_type="FREEZE_WANTS",
                            target_subcategory_ids=[s["id"] for s in wants_subcats],
                        )
                        if res and res.get("success"):
                            st.toast("¡Partidas de Deseos congeladas a 0 € con éxito!", icon="❄️")
                            st.rerun()
                        else:
                            st.error("No se pudo congelar las partidas de Deseos en el backend.")

            # Recomendación operativa: SÓLO mostrar en Dinero Sin Asignar (HIGH_UNASSIGNED)
            if scen_type == "HIGH_UNASSIGNED" and g.key_recommendation:
                st.markdown(
                    f'<div style="padding-left: 24px; margin-top: -4px; margin-bottom: 12px; font-size: 13.5px; opacity: 0.9;">'
                    f'💡 <strong>Recomendación Operativa:</strong> {g.key_recommendation}'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        # 4. Acción de Barrido de Cierre de Ciclo (escoba final tras las pautas, Spec 024 Opción A Evolucionada)
        applied_map_all = getattr(report, "applied_strategies", None)
        applied_keys = [k for k in (applied_map_all.keys() if applied_map_all else []) if k != "MONTH_END_SWEEP"]
        has_any_applied_guideline = bool(applied_keys) or bool(getattr(report, "applied_strategy", None))
        sweep_fund_options = build_sweep_fund_options(
            savings_subcats, reserve_wants_subcats, needs_fund_subcats, is_ef_completed
        )
        if is_sweep_active:
            if visible_guidelines:
                st.markdown("---")

            # Detectar si hay un colchón prudencial activo de una estrategia previa
            applied = getattr(report, "applied_strategy", None)
            has_active_cushion = False
            cushion_amt = 0.0
            strat_label = ""
            split_cfg = None

            if applied:
                is_partial = bool(applied.get("is_partial", False))
                cushion_amt = float(applied.get("cushion_amount", 0.0))
                if is_partial and cushion_amt > 0:
                    has_active_cushion = True
                    raw_type = applied.get("strategy_type", "")
                    strat_name_map = {
                        "FIRE": "El Acelerador FIRE (100% Ahorro)",
                        "SINKING_FUND": "Sinking Fund",
                        "HYBRID_80_20": "El Enfoque Híbrido (Regla 80/20)",
                        "EIGHTY_TWENTY": "El Enfoque Híbrido (Regla 80/20)",
                    }
                    strat_label = strat_name_map.get(raw_type, f"Estrategia {raw_type}")
                    split_cfg = applied.get("split_config")

            default_target = (
                emergency_subcat_id
                if (not is_ef_completed and emergency_subcat_id in sweep_fund_options)
                else (next(iter(sweep_fund_options.keys())) if sweep_fund_options else None)
            )

            if has_active_cushion:
                st.markdown(
                    f"""<div style="background: rgba(21, 101, 192, 0.08); border: 1px solid #1565c0; border-left: 6px solid #1565c0; border-radius: 8px; padding: 12px 16px; margin-bottom: 12px;">
<h5 style="margin: 0 0 4px 0; color: inherit; font-size: 15px; font-weight: 700;">🧹 Barrido de Fin de Mes (Liquidación de Colchón y Remanente)</h5>
<p style="margin: 0; font-size: 13px; opacity: 0.95;">Has alcanzado el cierre del mes con un remanente en cuenta corriente de <strong>{unassigned_cash:,.2f} €</strong> (mantienes un colchón prudencial de <strong>{cushion_amt:,.2f} €</strong> no consumido en Necesidades Básicas tras ejecutar <em>{strat_label}</em>).</p>
</div>""",
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    f"""<div style="background: rgba(21, 101, 192, 0.08); border: 1px solid #1565c0; border-left: 6px solid #1565c0; border-radius: 8px; padding: 12px 16px; margin-bottom: 12px;">
<h5 style="margin: 0 0 4px 0; color: inherit; font-size: 15px; font-weight: 700;">🧹 Barrido de Fin de Mes (Cierre Contable)</h5>
<p style="margin: 0; font-size: 13px; opacity: 0.95;">Has alcanzado el cierre del mes con un remanente no gastado de <strong>{unassigned_cash:,.2f} €</strong>. Repártelo entre tus huchas (Ahorro, Deseos o Necesidades) para cerrar el ciclo sin dinero suelto.</p>
</div>""",
                    unsafe_allow_html=True,
                )

            # Aviso preventivo: mucho sin asignar y ninguna pauta aplicada todavía
            real_income_val = float(report.real_income or 0.0)
            unassigned_pct = (unassigned_cash / real_income_val * 100.0) if real_income_val > 0 else 0.0
            has_pending_strategies = any(bool(g.strategies) for g in visible_guidelines)
            requires_confirmation = (not has_any_applied_guideline) and (
                unassigned_pct >= 15.0 or has_pending_strategies
            )
            is_confirmed = True
            if requires_confirmation:
                pending_txt = (
                    " y tienes pautas recomendadas sin aplicar (FIRE, Sinking o 80/20)" if has_pending_strategies else ""
                )
                st.warning(
                    f"⚠️ **Antes de barrer**: aún tienes un **{unassigned_pct:.1f} %** de tus ingresos sin asignar "
                    f"(**{unassigned_cash:,.2f} €**){pending_txt} y todavía no has aplicado ninguna pauta 50/30/20 este ciclo. "
                    "Te recomendamos revisar primero las pautas de arriba: el barrido es la escoba final para lo que quede suelto."
                )
                is_confirmed = st.checkbox(
                    "Entiendo la recomendación y quiero ejecutar el barrido directamente",
                    value=False,
                    key=f"chk_confirm_direct_sweep_{m_key}",
                )

            eff_sweep_amount, _ = _render_sweep_margin_selector(unassigned_cash, m_key)

            if has_active_cushion:
                sweep_mode = st.radio(
                    "Modalidad de Liquidación del Remanente:",
                    options=["INHERIT_STRATEGY", "DEFAULT_SAVINGS"],
                    format_func=lambda x: (
                        f"✨ Completar estrategia del mes ({strat_label})"
                        if x == "INHERIT_STRATEGY"
                        else "🏦 Repartir en mis huchas (% libre)"
                    ),
                    key=f"sweep_mode_{m_key}",
                    horizontal=True,
                )

                if sweep_mode == "INHERIT_STRATEGY":
                    if split_cfg:
                        orig_s = split_cfg.get("savings", []) or []
                        orig_w = split_cfg.get("wants", []) or []
                        orig_n = split_cfg.get("needs", []) or []
                        tot_orig = sum(float(x.get("amount", 0.0)) for x in orig_s + orig_w + orig_n)
                        if tot_orig > 0:
                            sub_names = {
                                s["id"]: s["nombre"] for s in (savings_subcats + wants_subcats + needs_fund_subcats)
                            }
                            items_preview = []
                            for prefix, group in (("🔒 Ahorro", orig_s), ("🎯 Deseos", orig_w), ("🛒 Necesidades", orig_n)):
                                for x in group:
                                    sh = float(x.get("amount", 0.0)) / tot_orig
                                    nm = x.get("name") or sub_names.get(x.get("subcategory_id"), f"Subcat {x.get('subcategory_id')}")
                                    items_preview.append(f"{prefix} ({nm}): **{eff_sweep_amount * sh:,.2f} €** ({sh*100:.0f}%)")
                            st.caption("Distribución proporcional según la pauta del mes: " + " · ".join(items_preview))

                    if st.button(
                        f"⚡ Liquidar y Completar Estrategia ({eff_sweep_amount:,.2f} €)",
                        disabled=eff_sweep_amount <= 0.0 or not is_confirmed,
                        key=f"btn_sweep_inherit_{m_key}",
                        type="primary",
                    ):
                        if api_client and is_confirmed:
                            res = api_client.sweep_month_surplus(
                                month_key=m_key,
                                amount=eff_sweep_amount,
                                mode="INHERIT_STRATEGY",
                            )
                            _handle_sweep_response(
                                res,
                                f"¡Estrategia completada! Barrido proporcional de {eff_sweep_amount:,.2f} € ejecutado.",
                                "✨",
                            )
                else:
                    _render_sweep_destination_and_execute(
                        m_key=m_key,
                        eff_amount=eff_sweep_amount,
                        fund_options=sweep_fund_options,
                        default_target=default_target,
                        select_key=f"sweep_target_cushion_{m_key}",
                        button_key=f"btn_sweep_def_{m_key}",
                        button_label="⚡ Barrer a Hucha",
                        api_client=api_client,
                        is_confirmed=is_confirmed,
                    )
            else:
                _render_sweep_destination_and_execute(
                    m_key=m_key,
                    eff_amount=eff_sweep_amount,
                    fund_options=sweep_fund_options,
                    default_target=default_target,
                    select_key=f"sweep_target_trad_{m_key}",
                    button_key=f"btn_sweep_{m_key}",
                    button_label="⚡ Ejecutar Barrido",
                    api_client=api_client,
                    is_confirmed=is_confirmed,
                )

            if not is_ef_completed and reserve_wants_subcats:
                st.caption(
                    "🛡️ Fondo de Emergencia en construcción: las huchas de Deseos no aparecen como destino "
                    "hasta completar los 3 meses de cobertura (Principio 8)."
                )

        # 5. Estado de Barrido de Fin de Mes Ejecutado y Opción Atómica de Deshacer
        applied_strategies_map = getattr(report, "applied_strategies", None)
        sweep_data = applied_strategies_map.get("MONTH_END_SWEEP") if applied_strategies_map else None
        if sweep_data:
            if visible_guidelines or is_sweep_active:
                st.markdown("---")
            swept_amt = float(sweep_data.get("allocated_amount", 0.0) or 0.0)
            sweep_mode = str(sweep_data.get("strategy_type", "DEFAULT_SAVINGS"))
            mode_labels = {
                "INHERIT_STRATEGY": "Continuidad de Estrategia",
                "CUSTOM_SPLIT": "Reparto % entre varias huchas",
                "DEFAULT_SAVINGS": "100% a una hucha",
            }
            mode_label = mode_labels.get(sweep_mode, "100% a una hucha")
            sweep_cfg = sweep_data.get("split_config")
            dest_parts: List[str] = []
            if sweep_cfg:
                sub_name_lookup = {
                    s["id"]: s["nombre"] for s in (savings_subcats + wants_subcats + needs_fund_subcats)
                }
                for icon_dest, cfg_key in (("🔒", "savings"), ("🎯", "wants"), ("🛒", "needs")):
                    for item in sweep_cfg.get(cfg_key, []) or []:
                        s_id = item.get("subcategory_id")
                        nm = item.get("name") or sub_name_lookup.get(s_id, f"Subcat {s_id}")
                        dest_parts.append(f"{icon_dest} {nm}: <strong>{float(item.get('amount', 0.0)):,.2f} €</strong>")

            dest_html = f"<p style='margin: 6px 0 0 0; font-size: 12.5px; opacity: 0.9;'>Destino: {' · '.join(dest_parts)}</p>" if dest_parts else ""
            st.markdown(
                f"""<div style="background: rgba(46, 125, 50, 0.08); border: 1px solid #2e7d32; border-left: 6px solid #2e7d32; border-radius: 8px; padding: 12px 16px; margin-bottom: 10px;">
<h5 style="margin: 0 0 4px 0; color: inherit; font-size: 15px; font-weight: 700;">✅ Barrido de Fin de Mes Ejecutado ({swept_amt:,.2f} € transferidos)</h5>
<p style="margin: 0; font-size: 13px; opacity: 0.95;">Modalidad aplicada: <strong>{mode_label}</strong>. Si te has equivocado o prefieres aplicar otra estrategia sobre el excedente, puedes revertir este barrido por completo.</p>{dest_html}
</div>""",
                unsafe_allow_html=True,
            )
            _, sw_rev_center, _ = st.columns([1.2, 1.6, 1.2])
            with sw_rev_center:
                with st.popover(
                    "↩️ Deshacer Barrido",
                    help="Revierte únicamente las transacciones del barrido, restaura el Fondo de Emergencia y el colchón previo si aplica",
                    width="stretch",
                ):
                    st.markdown("##### ⚠️ ¿Deshacer Barrido?")
                    st.warning(
                        "¿Estás seguro de que deseas deshacer el barrido de fin de mes? "
                        "El saldo volverá a estar disponible en Sin Asignar sin eliminar otras estrategias previas."
                    )
                    if st.button(
                        "Sí, deshacer barrido",
                        key=f"btn_revert_sweep_confirm_{m_key}",
                        type="primary",
                        width="stretch",
                    ):
                        if api_client:
                            res = api_client.revert_guideline_strategy(month_key=m_key, scenario_type="MONTH_END_SWEEP")
                            if res and res.get("success"):
                                st.toast("Barrido deshecho exitosamente. El capital vuelve a estar sin asignar.", icon="↩️")
                                st.rerun()
                            else:
                                st.error("No se pudo deshacer el barrido en el backend.")


def render_annual_guidelines_expander(
    report_data: Any,
    expanded: bool = False,
) -> None:
    """
    Renderiza el componente de diagnóstico y pautas anuales en la Pestaña 0 de Streamlit.
    Acepta tanto diccionarios de la API como objetos serializados.
    """
    if not report_data:
        return

    report = _to_node(report_data)
    is_empty_year = (
        report.overall_health == "Año sin Información Financiera"
        or (
            not report.guidelines
            and float(report.average_savings_rate or 0.0) == 0.0
            and "sin Información" in str(report.overall_health or "")
        )
    )

    if is_empty_year:
        expander_title = "ℹ️ Diagnóstico Estructural y Pautas Anuales (Año sin Información Financiera)"
        with st.expander(expander_title, expanded=expanded):
            st.markdown(
                """<div style="background: rgba(128, 128, 128, 0.08); border-left: 5px solid #757575; padding: 12px 16px; border-radius: 6px; margin: 4px 0 10px 0;">
<span style="font-weight: 700; font-size: 14px; text-transform: uppercase; color: #757575;">ℹ️ Año sin Información Financiera</span><br>
<span style="font-size: 13.5px; opacity: 0.95;">No se han registrado transacciones ni presupuesto en este ejercicio. El diagnóstico estructural y la detección de riesgos se activarán automáticamente cuando haya actividad financiera.</span>
</div>""",
                unsafe_allow_html=True,
            )
        return

    border_color, bg_color, icon = _get_severity_colors(report.status_severity)

    overall_health = report.overall_health or "Consolidado Anual"
    expander_title = (
        f"{icon} Diagnóstico Estructural y Pautas Anuales ({overall_health})"
    )

    with st.expander(expander_title, expanded=expanded):
        avg_savings = float(report.average_savings_rate or 0.0)
        summary = report.summary_text or ""
        st.markdown(
            f"""<div style="background: {bg_color}; border-left: 5px solid {border_color}; padding: 12px 16px; border-radius: 6px; margin-bottom: 14px;">
<span style="font-weight: 700; font-size: 14px; text-transform: uppercase; color: {border_color};">{icon} Estado Anual Consolidado: {overall_health}</span><br>
<span style="font-size: 13.5px; opacity: 0.95;">Tasa de Ahorro Media Anual: <strong>{avg_savings:.2f}%</strong> (Meta mínima: 20.00%) — {summary}</span>
</div>""",
            unsafe_allow_html=True,
        )

        guidelines = report.guidelines or []
        if guidelines:
            st.markdown("##### 🔬 Análisis de Factores Estructurales")
            for g in guidelines:
                g_border, g_bg, g_icon = _get_severity_colors(g.severity)
                st.markdown(
                    f"""<div style="background: {g_bg}; border: 1px solid {g_border}; border-left: 5px solid {g_border}; border-radius: 8px; padding: 12px 16px; margin-bottom: 12px;">
<div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
<h5 style="margin: 0; font-size: 15px; font-weight: 700; color: inherit;">{g_icon} {g.title}</h5>
<span style="background: {g_border}; color: white; font-size: 11px; font-weight: 700; padding: 2px 7px; border-radius: 4px;">{g.metric_value_text}</span>
</div>
<p style="margin: 0 0 8px 0; font-size: 13px; line-height: 1.45; color: inherit;">{g.description}</p>
<div style="background: rgba(0,0,0,0.05); padding: 8px 12px; border-radius: 6px; font-size: 12.5px;"><strong>🛠️ Plan de Calibración:</strong> {g.action_plan}</div>
</div>""",
                    unsafe_allow_html=True,
                )


__all__ = [
    "GuidelineSeverity",
    "resolve_sweep_amount_from_margin",
    "render_monthly_guidelines_expander",
    "render_annual_guidelines_expander",
]
