import html
import logging
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import altair as alt
import pandas as pd
import streamlit as st

from backend.domain.constants import is_default_personal_subcategory

try:
    from frontend import api_client
    from frontend.components.ui_cards import open_receipt_dialog
    from frontend.services.financial_calculator import (
        calculate_503020_percentages,
        calculate_annual_metrics,
        calculate_category_totals,
    )
    from frontend.services.guidelines_view import (
        render_annual_guidelines_expander,
        render_monthly_guidelines_expander,
    )
    from frontend.utils.formatting import format_datetime_es as _shared_format_datetime_es
except ImportError:
    import api_client  # type: ignore
    from components.ui_cards import open_receipt_dialog  # type: ignore
    from services.financial_calculator import (  # type: ignore
        calculate_503020_percentages,
        calculate_annual_metrics,
        calculate_category_totals,
    )
    from services.guidelines_view import (  # type: ignore
        render_annual_guidelines_expander,
        render_monthly_guidelines_expander,
    )
    from utils.formatting import format_datetime_es as _shared_format_datetime_es  # type: ignore

logger = logging.getLogger(__name__)

MESES_NOMBRES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]


def _format_datetime_es(raw: Any) -> str:
    return _shared_format_datetime_es(raw, fallback="")


def _parse_tags_input(raw_text: str) -> List[str]:
    """Divide y normaliza una cadena de etiquetas separadas por comas, puntos y coma o espacios."""
    if not raw_text or not raw_text.strip():
        return []
    tokens = re.split(r"[,;\s]+", raw_text.strip())
    result: List[str] = []
    seen = set()
    for tok in tokens:
        clean = tok.strip().lower().lstrip("#")
        clean = re.sub(r"[^a-z0-9áéíóúüñ_-]+", "", clean).strip("-_")
        if not clean:
            continue
        normalized = f"#{clean[:31]}"
        if normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
            if len(result) >= 8:
                break
    return result


def _parse_iso_date_safe(raw_fecha: str, fallback: date) -> date:
    """Convierte una fecha ISO ('YYYY-MM-DD'...) a datetime.date de forma segura."""
    try:
        if raw_fecha and raw_fecha != "—":
            return date.fromisoformat(raw_fecha.split("T")[0])
    except ValueError:
        pass
    return fallback


def render_personal_monthly_view(year_selected: int, categorias: List[Dict[str, Any]], todas_subcats: List[Dict[str, Any]], subcat_options: Dict[int, str], colores_cabecera: Dict[str, str], ingresos_name: str, necesidades_name: str, deseos_name: str, ahorro_name: str) -> None:
    """Renderiza la pestaña de Gestión Mensual personal."""
    cycle_cfg = api_client.get_financial_cycle_config() or {}
    if "personal_active_month_idx" not in st.session_state:
        cur_m_key = str(cycle_cfg.get("current_month_key") or "")
        if "-" in cur_m_key:
            try:
                st.session_state["personal_active_month_idx"] = min(max(int(cur_m_key.split("-")[1]) - 1, 0), 11)
            except ValueError:
                st.session_state["personal_active_month_idx"] = min(max(datetime.now().month - 1, 0), 11)
        else:
            st.session_state["personal_active_month_idx"] = min(max(datetime.now().month - 1, 0), 11)

    col_nav_prev, col_nav_sel, col_nav_next, _ = st.columns([1.2, 2.6, 1.2, 3.0])
    with col_nav_prev:
        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        if st.button("◀ Mes Anterior", width="stretch", key="btn_personal_prev_month", help="Ir al mes anterior"):
            st.session_state["personal_active_month_idx"] = (st.session_state["personal_active_month_idx"] - 1) % 12
            st.rerun()

    with col_nav_sel:
        cur_idx = st.session_state["personal_active_month_idx"] % 12
        selected_month_name = st.selectbox(
            "Selecciona Mes a Gestionar",
            MESES_NOMBRES,
            index=cur_idx,
            key=f"sel_personal_month_display_{cur_idx}",
        )
        if selected_month_name != MESES_NOMBRES[st.session_state["personal_active_month_idx"]]:
            st.session_state["personal_active_month_idx"] = MESES_NOMBRES.index(selected_month_name)
            st.rerun()
        idx = st.session_state["personal_active_month_idx"] + 1
        mes_key = f"{year_selected}-{idx:02d}"
        nombre_mes = selected_month_name

    with col_nav_next:
        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        if st.button("Mes Siguiente ▶", width="stretch", key="btn_personal_next_month", help="Ir al mes siguiente"):
            st.session_state["personal_active_month_idx"] = (st.session_state["personal_active_month_idx"] + 1) % 12
            st.rerun()

    st.header(f"Gestión de Finanzas - {nombre_mes} {year_selected}")
    from backend.utils.dates import CycleRuleSpec, cycle_date_range
    rule_specs = [
        CycleRuleSpec(
            effective_from_month=str(r["effective_from_month"]),
            cycle_start_day=int(r["cycle_start_day"]),
            effective_start_date=date.fromisoformat(str(r["effective_start_date"])),
        )
        for r in (cycle_cfg.get("rules") or [])
    ]
    c_start, c_end = cycle_date_range(mes_key, rule_specs)
    cycle_start_day = int(cycle_cfg.get("cycle_start_day", 1) or 1)
    if cycle_start_day != 1 or not cycle_cfg.get("is_natural_month", True):
        st.caption(
            f"📅 Ciclo financiero ({mes_key}): del **{c_start.strftime('%d/%m/%Y')}** al **{c_end.strftime('%d/%m/%Y')}**"
        )


    # Cargar datos del mes
    presupuestos_m = api_client.get_presupuestos(mes_key)
    transacciones_m = api_client.get_transacciones(mes_key)
    target_adjustments_m = api_client.get_monthly_target_adjustments(mes_key)
    wants_adj_m = float((target_adjustments_m or {}).get("wants_adjustment", 0.0) or 0.0)

    if not categorias:
        st.info("La base de datos está vacía o el backend no está corriendo.")
        pass

    # Detección defensiva de subcategorías recién creadas en transacciones
    known_subcat_ids = {s['id'] for s in todas_subcats}
    tx_unknown = any(
        (t.get('subcategoria_id') if t.get('subcategoria_id') is not None else t.get('subcategory_id')) not in known_subcat_ids
        for t in (transacciones_m or [])
        if (t.get('subcategoria_id') if t.get('subcategoria_id') is not None else t.get('subcategory_id')) is not None
    )
    if tx_unknown:
        api_client.clear_categories_cache()
        st.cache_data.clear()
        todas_subcats = api_client.get_subcategorias()
        categorias = api_client.get_categorias()
        subcat_options = (
            {
                int(s['id']): str(s.get('nombre') or s.get('name') or f"Subcategoría #{s['id']}")
                for s in todas_subcats
                if s.get('id') is not None
            }
            if todas_subcats
            else {}
        )

    # Totales del mes
    totales_m = calculate_category_totals(
        categorias, todas_subcats, presupuestos_m, transacciones_m,
        ingresos_name, necesidades_name, deseos_name, ahorro_name,
        wants_target_adjustment=wants_adj_m,
    )

    # 1. RESUMEN KPI DEL MES
    real_ing = totales_m.get(ingresos_name, {}).get("real", 0.0)
    pres_ing = totales_m.get(ingresos_name, {}).get("presupuesto", 0.0)

    real_nec_m = totales_m.get(necesidades_name, {}).get("real", 0.0)
    pres_nec_m = totales_m.get(necesidades_name, {}).get("presupuesto", 0.0)

    real_des_m = totales_m.get(deseos_name, {}).get("real", 0.0)
    pres_des_m = totales_m.get(deseos_name, {}).get("presupuesto", 0.0)

    real_aho_m = totales_m.get(ahorro_name, {}).get("real", 0.0)
    pres_aho_m = totales_m.get(ahorro_name, {}).get("presupuesto", 0.0)

    total_gasto_real_m = real_nec_m + real_des_m + real_aho_m
    total_gasto_pres_m = pres_nec_m + pres_des_m + pres_aho_m

    m_kpi1, m_kpi2, m_kpi3 = st.columns(3)
    with m_kpi1:
        st.metric(label="Ingresos Totales (Real)", value=f"{real_ing:,.2f} €", delta=f"{real_ing - pres_ing:,.2f} € vs Presupuesto")
    with m_kpi2:
        st.metric(label="Gastos Totales (Real)", value=f"{total_gasto_real_m:,.2f} €", delta=f"{total_gasto_real_m - total_gasto_pres_m:,.2f} € vs Presupuesto", delta_color="inverse")
    with m_kpi3:
        bal_m = real_ing - total_gasto_real_m
        st.metric(label="Balance Neto (Ahorro)", value=f"{bal_m:,.2f} €", delta=f"{bal_m - (pres_ing - total_gasto_pres_m):,.2f} € vs Presupuesto")

    st.markdown("<br>", unsafe_allow_html=True)

    # 2. GRÁFICOS COMPARATIVOS PRESUPUESTO VS REAL POR CATEGORÍA (Estilo Excel)
    with st.expander("📊 Gráficos Comparativos (Presupuesto vs Real)", expanded=True):
        g_col1, g_col2 = st.columns(2)
    
        for index_cat, cat in enumerate(categorias):
            n_cat = cat['nombre']
            info_c = totales_m.get(n_cat, {})
            subcats_c = info_c.get("subcategorias", [])
            if not subcats_c:
                continue
        
            chart_data_cat = []
            sub_det_map = info_c.get("subcategorias_detalle", {}) or {}
            for s in subcats_c:
                s_id = s['id']
                s_det = sub_det_map.get(int(s_id)) if s_id is not None else None
                if s_det is not None:
                    pval = float(s_det.get("presupuesto", 0.0) or 0.0)
                    rval_total = float(s_det.get("real", 0.0) or 0.0)
                else:
                    pval = 0.0
                    if presupuestos_m:
                        pm = [p for p in presupuestos_m if (p.get('subcategoria_id') if p.get('subcategoria_id') is not None else p.get('subcategory_id')) == s_id]
                        if pm:
                            pval = pm[0].get('cantidad') if pm[0].get('cantidad') is not None else pm[0].get('amount', 0.0)
                    rval_trans = 0.0
                    if transacciones_m:
                        rval_trans = sum(t.get('cantidad', t.get('amount', 0.0)) for t in transacciones_m if (t.get('subcategoria_id') if t.get('subcategoria_id') is not None else t.get('subcategory_id')) == s_id)
                    rval_total = pval + rval_trans
            
                chart_data_cat.append({"Concepto": s['nombre'], "Tipo": "Presupuesto", "Monto": pval})
                chart_data_cat.append({"Concepto": s['nombre'], "Tipo": "Real", "Monto": rval_total})
        
            # Añadir Total al gráfico
            t_pres_c = info_c.get("presupuesto", 0.0)
            t_real_c = info_c.get("real", 0.0)
            chart_data_cat.append({"Concepto": "Total", "Tipo": "Presupuesto", "Monto": t_pres_c})
            chart_data_cat.append({"Concepto": "Total", "Tipo": "Real", "Monto": t_real_c})
        
            df_chart = pd.DataFrame(chart_data_cat)
        
            target_col = g_col1 if (index_cat % 2 == 0) else g_col2
            with target_col:
                chart_bars = alt.Chart(df_chart).mark_bar().encode(
                    x=alt.X('Concepto:N', title=None, sort=None),
                    y=alt.Y('Monto:Q', title="Euros (€)"),
                    color=alt.Color('Tipo:N', scale=alt.Scale(
                        domain=['Presupuesto', 'Real'],
                        range=['#d4e157', '#ec407a']
                    )),
                    xOffset='Tipo:N',
                    tooltip=['Concepto', 'Tipo', alt.Tooltip('Monto:Q', format=',.2f')]
                ).properties(height=220, title=f"{n_cat}")
                st.altair_chart(chart_bars, width="stretch")

    st.markdown("<br>", unsafe_allow_html=True)

    # 3. FORMULARIO CON CATEGORÍA Y SUBCATEGORÍA FILTRADA PARA AÑADIR TRANSACCIÓN
    st.markdown("##### ➕ Añadir Nueva Transacción")

    # Reset selectivo de campos tras inserción (Cantidad, Concepto, Etiquetas y flag compartido a blanco)
    if st.session_state.get(f"reset_tx_{mes_key}"):
        st.session_state[f"txt_{mes_key}"] = ""
        st.session_state[f"num_{mes_key}"] = 0.0
        st.session_state[f"tags_{mes_key}"] = ""
        st.session_state[f"chk_reimb_{mes_key}"] = False
        st.session_state[f"reset_tx_{mes_key}"] = False

    f_col1, f_col2, f_col3, f_col4, f_col5, f_col6 = st.columns([1.8, 2, 2, 2.5, 1.5, 1.2])

    with f_col1:
        today_local = date.today()
        default_tx_date = today_local if c_start <= today_local <= c_end else c_end
        fecha_val = st.date_input(
            "Fecha",
            value=default_tx_date,
            key=f"dt_{mes_key}",
            format="DD/MM/YYYY",
        )
    
    with f_col2:
        cat_options = {c['id']: c['nombre'] for c in categorias}
        cat_sel_id = st.selectbox("Categoría", options=list(cat_options.keys()), format_func=lambda x: cat_options[x], key=f"cat_sb_{mes_key}")
    
    with f_col3:
        subcats_filtradas = [s for s in todas_subcats if (s.get('categoria_id') if s.get('categoria_id') is not None else s.get('category_id')) == cat_sel_id]
        subcat_opts = {s['id']: s['nombre'] for s in subcats_filtradas}
        subcat_sel_id = st.selectbox("Subcategoría", options=list(subcat_opts.keys()), format_func=lambda x: subcat_opts[x], key=f"subcat_sb_{mes_key}") if subcat_opts else None
    
    with f_col4:
        conc_val = st.text_input("Concepto / Causa", key=f"txt_{mes_key}")
    
    with f_col5:
        cant_val = st.number_input("Cantidad (€)", min_value=0.0, step=10.0, key=f"num_{mes_key}")
    
    with f_col6:
        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        btn_add = st.button("Guardar", key=f"btn_add_{mes_key}", width="stretch")

    selected_cat_obj = next((c for c in categorias if c.get("id") == cat_sel_id), None)
    is_selected_cat_income = bool(
        selected_cat_obj and (selected_cat_obj.get("tipo") or selected_cat_obj.get("type")) == "ingreso"
    )
    extra_col1, extra_col2 = st.columns([2.2, 1.8])
    with extra_col1:
        tags_raw_val = st.text_input(
            "🏷️ Etiquetas opcionales (#)",
            placeholder="#viaje-roma, #navidad",
            key=f"tags_{mes_key}",
            help="Separa varias etiquetas con comas o espacios. También puedes escribir #etiqueta directamente en el Concepto y se detectará sola al guardar.",
        )
    is_reimbursable_val = False
    with extra_col2:
        if not is_selected_cat_income:
            st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
            is_reimbursable_val = st.checkbox(
                "🤝 Compartido / Espero reembolso (Bizum)",
                key=f"chk_reimb_{mes_key}",
                help="Marca este gasto si adelantaste dinero de amigos/familia y esperas recibir Bizums para compensarlo sobre el gasto neto.",
            )

    if btn_add:
        if subcat_sel_id and cant_val > 0:
            parsed_tags = _parse_tags_input(tags_raw_val)
            create_kwargs: Dict[str, Any] = {}
            if is_reimbursable_val:
                create_kwargs["is_reimbursable"] = True
            if parsed_tags:
                create_kwargs["tags"] = parsed_tags
            api_client.create_transaccion(fecha_val, subcat_sel_id, cant_val, conc_val, **create_kwargs)
            st.session_state[f"reset_tx_{mes_key}"] = True
            st.toast("¡Transacción guardada correctamente!", icon="✅")
            st.rerun()
        else:
            st.error("Por favor, selecciona una subcategoría y una cantidad mayor a 0.")

    # Historial de Transacciones del Mes (Spec 006 / Spec 020 / Spec 021)
    with st.expander(f"📋 Historial de Transacciones de {nombre_mes}"):
        if not transacciones_m:
            st.info("No hay transacciones registradas en este mes.")
        else:
            st.caption(
                f"Listado de transacciones registradas para {nombre_mes}. "
                "Pulsa en 🤝 para marcar/desmarcar compartido, 💸 para vincular un Bizum, ✏️ para editar, 📷 para ver el ticket o 🗑️ para eliminar."
            )

            all_month_tags = sorted(
                {
                    str(tag).strip().lower()
                    for t in transacciones_m
                    for tag in (t.get("tags") or [])
                    if str(tag).strip()
                }
            )
            selected_tag_filter = "Todas"
            if all_month_tags:
                tag_f_col1, tag_f_col2 = st.columns([1.6, 3.4])
                with tag_f_col1:
                    selected_tag_filter = st.selectbox(
                        "🏷️ Filtrar por etiqueta (#)",
                        options=["Todas", *all_month_tags],
                        key=f"filter_tag_{mes_key}",
                    )
                if selected_tag_filter != "Todas":
                    tag_rows = [
                        t
                        for t in transacciones_m
                        if selected_tag_filter in [str(x).strip().lower() for x in (t.get("tags") or [])]
                    ]
                    subcat_lookup_tmp = {s["id"]: s for s in todas_subcats}
                    cat_lookup_tmp = {c["id"]: c for c in categorias}
                    ev_net_spent = 0.0
                    ev_income = 0.0
                    ev_dates: List[str] = []
                    for t in tag_rows:
                        raw_d = str(t.get("fecha") or t.get("date") or "").split("T")[0]
                        if raw_d:
                            ev_dates.append(raw_d)
                        is_reimb = (
                            t.get("reimburses_transaction_id") is not None
                            or bool(t.get("reimburses_mobile_event_id"))
                        )
                        if is_reimb:
                            continue
                        sid = t.get("subcategoria_id") if t.get("subcategoria_id") is not None else t.get("subcategory_id")
                        sub_o = subcat_lookup_tmp.get(sid)
                        cid = (sub_o.get("categoria_id") if sub_o.get("categoria_id") is not None else sub_o.get("category_id")) if sub_o else None
                        cat_o = cat_lookup_tmp.get(cid) if cid else None
                        is_inc = bool(
                            cat_o and ((cat_o.get("tipo") or cat_o.get("type")) == "ingreso" or (cat_o.get("nombre") or cat_o.get("name")) == ingresos_name)
                        )
                        amt_t = float(t.get("cantidad") if t.get("cantidad") is not None else t.get("amount", 0.0))
                        reimb_t = float(t.get("reimbursed_amount") or 0.0)
                        net_t = float(t.get("net_amount")) if t.get("net_amount") is not None else round(max(0.0, amt_t - reimb_t), 2)
                        if is_inc:
                            ev_income += amt_t
                        else:
                            ev_net_spent += net_t
                    date_range_txt = ""
                    if ev_dates:
                        ev_dates.sort()
                        d_min = _parse_iso_date_safe(ev_dates[0], default_tx_date).strftime("%d/%m/%Y")
                        d_max = _parse_iso_date_safe(ev_dates[-1], default_tx_date).strftime("%d/%m/%Y")
                        date_range_txt = f" · 📅 {d_min}" if d_min == d_max else f" · 📅 {d_min} – {d_max}"
                    inc_extra = f" · Ingresos: **+{ev_income:,.2f} €**" if ev_income > 0 else ""
                    with tag_f_col2:
                        st.markdown("<div style='margin-top: 22px;'></div>", unsafe_allow_html=True)
                        st.info(
                            f"🏷️ **Evento {selected_tag_filter}**: Gasto neto acumulado **{ev_net_spent:,.2f} €** "
                            f"({len(tag_rows)} mov.){inc_extra}{date_range_txt}"
                        )

            h_col1, h_col2, h_col3, h_col4, h_col5, h_col6 = st.columns([1.1, 1.8, 1.8, 1.8, 2.2, 2.6])
            with h_col1:
                st.markdown("**Fecha**")
            with h_col2:
                st.markdown("**Concepto / Subcat.**")
            with h_col3:
                st.markdown("**Categoría**")
            with h_col4:
                st.markdown("**Importe**")
            with h_col5:
                st.markdown("**Descripción**")
            with h_col6:
                st.markdown("**Acción**")
            st.markdown("<hr style='margin: 4px 0 10px 0;'>", unsafe_allow_html=True)

            subcat_map = {s['id']: s for s in todas_subcats}
            cat_map = {c['id']: c for c in categorias}
            tx_by_id = {
                int(t["id"]): t
                for t in transacciones_m
                if t.get("id") is not None
            }
            income_cat_ids = {
                c["id"]
                for c in categorias
                if (c.get("tipo") or c.get("type")) == "ingreso" or c.get("nombre") == ingresos_name
            }
            income_subcats = [
                s
                for s in todas_subcats
                if (s.get("categoria_id") if s.get("categoria_id") is not None else s.get("category_id")) in income_cat_ids
            ]
            expense_subcats = [
                s
                for s in todas_subcats
                if (s.get("categoria_id") if s.get("categoria_id") is not None else s.get("category_id")) not in income_cat_ids
            ]
            # Priorizar estrictamente la subcategoría canónica 'Devoluciones y Reembolsos' (Spec 020 Fase 4)
            default_reimb_subcat_id: Optional[int] = None
            for match_terms in (
                ("devoluciones y reembolsos",),
                ("reembolso", "devolucion", "devolución"),
                ("bizum",),
                ("otros", "extra"),
            ):
                for s in income_subcats:
                    sname_low = str(s.get("nombre") or s.get("name") or "").lower()
                    if any(term in sname_low for term in match_terms):
                        default_reimb_subcat_id = int(s["id"])
                        break
                if default_reimb_subcat_id is not None:
                    break
            if default_reimb_subcat_id is None and income_subcats:
                default_reimb_subcat_id = int(income_subcats[0]["id"])

            sorted_transacciones = sorted(
                transacciones_m,
                key=lambda x: str(x.get('fecha') or x.get('date') or ''),
                reverse=True,
            )
            if selected_tag_filter != "Todas":
                sorted_transacciones = [
                    t
                    for t in sorted_transacciones
                    if selected_tag_filter in [str(x).strip().lower() for x in (t.get("tags") or [])]
                ]
            has_any_receipt = any(bool(t.get("receipt_filename")) for t in sorted_transacciones)

            for tx in sorted_transacciones:
                tx_id = tx.get("id")
                tx_sub_id = tx.get("subcategoria_id") if tx.get("subcategoria_id") is not None else tx.get("subcategory_id")
                tx_sub = subcat_map.get(tx_sub_id)
                if not tx_sub and tx_sub_id:
                    api_client.clear_categories_cache()
                    st.cache_data.clear()
                    fresh_subcats = api_client.get_subcategorias()
                    fresh_cats = api_client.get_categorias()
                    if fresh_subcats:
                        subcat_map = {s['id']: s for s in fresh_subcats}
                        tx_sub = subcat_map.get(tx_sub_id)
                    if fresh_cats:
                        cat_map = {c['id']: c for c in fresh_cats}
                sub_nombre = (tx_sub.get("nombre") or tx_sub.get("name")) if tx_sub else f"Subcategoría #{tx_sub_id}"

                cat_id = (tx_sub.get("categoria_id") if tx_sub.get("categoria_id") is not None else tx_sub.get("category_id")) if tx_sub else None
                cat_obj = cat_map.get(cat_id) if cat_id else None
                cat_nombre = (cat_obj.get("nombre") or cat_obj.get("name")) if cat_obj else "—"

                raw_fecha = str(tx.get("fecha") or tx.get("date") or "—")
                try:
                    if raw_fecha and raw_fecha != "—":
                        dt_parts = raw_fecha.split("T")[0].split("-")
                        if len(dt_parts) == 3:
                            tx_fecha = f"{dt_parts[2]}/{dt_parts[1]}/{dt_parts[0]}"
                        else:
                            tx_fecha = raw_fecha
                    else:
                        tx_fecha = "—"
                except Exception:
                    tx_fecha = raw_fecha

                tx_monto = float(tx.get("cantidad") if tx.get("cantidad") is not None else tx.get("amount", 0.0))
                tx_desc = tx.get("concepto") or tx.get("description") or "—"
                tx_tags = [str(tag) for tag in (tx.get("tags") or []) if str(tag).strip()]
                reimburses_id = tx.get("reimburses_transaction_id")
                is_reimb_row = reimburses_id is not None or bool(tx.get("reimburses_mobile_event_id"))
                reimbursed_amt = float(tx.get("reimbursed_amount") or 0.0)
                net_amt = (
                    float(tx.get("net_amount"))
                    if tx.get("net_amount") is not None
                    else round(max(0.0, tx_monto - reimbursed_amt), 2)
                )
                is_shared_flag = bool(tx.get("is_reimbursable", False))
                is_income_row = bool(
                    cat_obj and ((cat_obj.get("tipo") or cat_obj.get("type")) == "ingreso" or cat_nombre == ingresos_name)
                )
                is_pauta_tx = bool(tx.get("applied_strategy_id") or str(tx_desc).startswith("[Pauta "))
                is_joint_tx = bool(tx.get("joint_contribution_uuid"))
                can_toggle_shared = (
                    tx_id is not None
                    and not is_income_row
                    and not is_reimb_row
                    and reimbursed_amt <= 0.0
                )
                can_add_reimbursement = (
                    tx_id is not None
                    and not is_income_row
                    and not is_reimb_row
                    and is_shared_flag
                    and net_amt > 0.0
                    and default_reimb_subcat_id is not None
                )

                r_col1, r_col2, r_col3, r_col4, r_col5, r_col6 = st.columns([1.1, 1.8, 1.8, 1.8, 2.2, 2.6])
                with r_col1:
                    st.write(tx_fecha)
                with r_col2:
                    st.write(sub_nombre)
                with r_col3:
                    st.write(cat_nombre)
                with r_col4:
                    if is_reimb_row:
                        st.markdown(f"**+{tx_monto:,.2f} €**")
                        st.caption("💸 Reembolso vinculado")
                    elif reimbursed_amt > 0.0:
                        st.markdown(f"**Neto: {net_amt:,.2f} €**")
                        st.caption(f"Bruto: {tx_monto:,.2f} € · Reemb.: -{reimbursed_amt:,.2f} €")
                    elif is_shared_flag:
                        st.write(f"{tx_monto:,.2f} €")
                        st.caption("🤝 Pendiente reembolso")
                    else:
                        st.write(f"{tx_monto:,.2f} €")
                with r_col5:
                    if is_reimb_row and reimburses_id is not None:
                        parent_ref = tx_by_id.get(int(reimburses_id))
                        parent_label = (
                            parent_ref.get("concepto") or parent_ref.get("description")
                            if parent_ref
                            else f"Gasto #{reimburses_id}"
                        )
                        st.write(tx_desc)
                        st.caption(f"🔗 Compensa: {parent_label}")
                    else:
                        st.write(tx_desc)
                    if tx_tags:
                        badges_html = " ".join(
                            f"<span style='display:inline-block;padding:1px 7px;margin:2px 2px 0 0;"
                            f"border-radius:10px;font-size:11px;font-weight:600;"
                            f"background:rgba(99,102,241,0.18);color:#818cf8;border:1px solid rgba(99,102,241,0.35);'>"
                            f"{html.escape(tag)}</span>"
                            for tag in tx_tags
                        )
                        st.markdown(badges_html, unsafe_allow_html=True)
                with r_col6:
                    receipt_fn = tx.get("receipt_filename")
                    if has_any_receipt:
                        col_rx, col_shared, col_reimb, col_edit, col_del = st.columns(5)
                    else:
                        col_rx = None
                        col_shared, col_reimb, col_edit, col_del = st.columns(4)

                    if col_rx is not None and receipt_fn:
                        with col_rx:
                            if st.button("📷", key=f"btn_view_rx_{mes_key}_{tx_id}", help="Ver foto del ticket"):
                                open_receipt_dialog(
                                    receipt_filename=str(receipt_fn),
                                    concept=str(tx_desc),
                                    amount_label=f"{tx_monto:,.2f} €",
                                    date_label=tx_fecha,
                                )

                    if can_toggle_shared and tx_id is not None:
                        with col_shared:
                            toggle_help = (
                                "Quitar marca de gasto compartido"
                                if is_shared_flag
                                else "Marcar como gasto compartido (para poder vincular Bizums)"
                            )
                            toggle_type = "primary" if is_shared_flag else "secondary"
                            if st.button(
                                "🤝",
                                key=f"btn_toggle_shared_{mes_key}_{tx_id}",
                                help=toggle_help,
                                type=toggle_type,
                            ):
                                ok_t, msg_t = api_client.toggle_transaction_reimbursable(
                                    int(tx_id), not is_shared_flag
                                )
                                if ok_t:
                                    st.toast(msg_t, icon="🤝")
                                    st.rerun()
                                else:
                                    st.error(msg_t)

                    if can_add_reimbursement and default_reimb_subcat_id is not None and tx_id is not None:
                        with col_reimb:
                            with st.popover("💸", help="Registrar Bizum / reembolso recibido sobre este gasto compartido"):
                                st.markdown(f"**💸 Reembolso sobre:** {tx_desc}")
                                st.caption(
                                    f"Pagado: {tx_monto:,.2f} € · Pendiente máx.: **{net_amt:,.2f} €** · Subcat.: *Devoluciones y Reembolsos*"
                                )
                                default_reimb_amt = (
                                    round(net_amt / 2.0, 2)
                                    if is_shared_flag and reimbursed_amt == 0.0 and net_amt >= 0.02
                                    else round(net_amt, 2)
                                )
                                reimb_amt_in = st.number_input(
                                    "Importe recibido (€)",
                                    min_value=0.01,
                                    max_value=float(round(net_amt, 2)),
                                    value=float(max(0.01, min(default_reimb_amt, round(net_amt, 2)))),
                                    step=1.0,
                                    key=f"reimb_amt_{mes_key}_{tx_id}",
                                )
                                reimb_date_in = st.date_input(
                                    "Fecha recepción",
                                    value=default_tx_date,
                                    format="DD/MM/YYYY",
                                    key=f"reimb_dt_{mes_key}_{tx_id}",
                                )
                                reimb_desc_in = st.text_input(
                                    "Concepto",
                                    value=f"Reembolso Bizum - {tx_desc if tx_desc != '—' else sub_nombre}",
                                    key=f"reimb_txt_{mes_key}_{tx_id}",
                                )
                                if st.button(
                                    "Vincular Reembolso",
                                    key=f"btn_save_reimb_{mes_key}_{tx_id}",
                                    type="primary",
                                    width="stretch",
                                ):
                                    ok_r, msg_r = api_client.create_reembolso_vinculado(
                                        reimb_date_in,
                                        default_reimb_subcat_id,
                                        float(reimb_amt_in),
                                        reimb_desc_in.strip() or f"Reembolso - {sub_nombre}",
                                        int(tx_id),
                                    )
                                    if ok_r:
                                        st.toast("¡Reembolso vinculado al gasto neto!", icon="💸")
                                        st.rerun()
                                    else:
                                        st.error(msg_r)

                    if tx_id is not None:
                        with col_edit:
                            with st.popover("✏️", help="Editar transacción"):
                                st.markdown("**✏️ Editar Transacción**")
                                if is_pauta_tx:
                                    st.warning(
                                        "🔒 Este movimiento procede de una **Pauta o Barrido aplicado** y no puede editarse directamente. Deshaz la pauta si necesitas revertirlo."
                                    )
                                elif is_joint_tx:
                                    st.warning(
                                        "🔒 Este movimiento está vinculado a la **Cuenta Conjunta**. Modifícalo desde la pestaña Cuenta Conjunta."
                                    )
                                else:
                                    edit_date_val = st.date_input(
                                        "Fecha",
                                        value=_parse_iso_date_safe(raw_fecha, default_tx_date),
                                        format="DD/MM/YYYY",
                                        key=f"edit_dt_{mes_key}_{tx_id}",
                                    )
                                    if is_reimb_row:
                                        candidate_subcats = income_subcats or todas_subcats
                                    elif reimbursed_amt > 0.0:
                                        candidate_subcats = expense_subcats or todas_subcats
                                    else:
                                        candidate_subcats = todas_subcats
                                    edit_sub_options: Dict[int, str] = {}
                                    for s_opt in candidate_subcats:
                                        s_opt_id = int(s_opt["id"])
                                        s_opt_cid = s_opt.get("categoria_id") if s_opt.get("categoria_id") is not None else s_opt.get("category_id")
                                        c_opt = cat_map.get(s_opt_cid)
                                        c_opt_name = (c_opt.get("nombre") or c_opt.get("name")) if c_opt else ""
                                        s_opt_name = str(s_opt.get("nombre") or s_opt.get("name") or f"Sub #{s_opt_id}")
                                        edit_sub_options[s_opt_id] = f"{c_opt_name} · {s_opt_name}" if c_opt_name else s_opt_name
                                    sub_id_keys = list(edit_sub_options.keys())
                                    cur_sub_idx = sub_id_keys.index(int(tx_sub_id)) if tx_sub_id is not None and int(tx_sub_id) in sub_id_keys else 0
                                    edit_subcat_val = st.selectbox(
                                        "Subcategoría",
                                        options=sub_id_keys,
                                        index=cur_sub_idx,
                                        format_func=lambda x: edit_sub_options.get(x, f"Sub #{x}"),
                                        key=f"edit_sub_{mes_key}_{tx_id}",
                                    )
                                    min_edit_amt = round(max(0.01, reimbursed_amt), 2) if reimbursed_amt > 0.0 else 0.01
                                    edit_amount_val = st.number_input(
                                        "Importe (€)",
                                        min_value=float(min_edit_amt),
                                        value=float(max(min_edit_amt, round(tx_monto, 2))),
                                        step=1.0,
                                        key=f"edit_amt_{mes_key}_{tx_id}",
                                    )
                                    edit_desc_val = st.text_input(
                                        "Concepto / Descripción",
                                        value="" if tx_desc == "—" else str(tx_desc),
                                        key=f"edit_desc_{mes_key}_{tx_id}",
                                    )
                                    edit_tags_val = st.text_input(
                                        "🏷️ Etiquetas (#)",
                                        value=", ".join(tx_tags),
                                        placeholder="#viaje-roma, #navidad",
                                        key=f"edit_tags_{mes_key}_{tx_id}",
                                        help="Separa etiquetas por comas o espacios. También se detectan #hashtags escritos en el Concepto.",
                                    )
                                    if st.button(
                                        "Guardar Cambios",
                                        key=f"btn_save_edit_{mes_key}_{tx_id}",
                                        type="primary",
                                        width="stretch",
                                    ):
                                        ok_ed, msg_ed = api_client.update_transaccion(
                                            int(tx_id),
                                            fecha=edit_date_val,
                                            subcategoria_id=edit_subcat_val,
                                            cantidad=float(edit_amount_val),
                                            concepto=edit_desc_val.strip(),
                                            tags=_parse_tags_input(edit_tags_val),
                                        )
                                        if ok_ed:
                                            st.toast(msg_ed, icon="✏️")
                                            st.rerun()
                                        else:
                                            st.error(msg_ed)

                    with col_del:
                        with st.popover("🗑️", help="Eliminar transacción"):
                            st.markdown(f"¿Eliminar apunte de **{tx_monto:,.2f} €**?")
                            st.caption(f"{sub_nombre} ({tx_fecha})")
                            if reimbursed_amt > 0.0:
                                st.error(
                                    f"🔒 **Borrado bloqueado**: este gasto tiene **{reimbursed_amt:,.2f} €** "
                                    "en reembolsos Bizum vinculados. Elimina primero los reembolsos asociados "
                                    "para no distorsionar tus Ingresos Netos."
                                )
                            if is_pauta_tx:
                                st.warning("⚠️ **Estrategia Vinculada**: Al eliminar esta transacción, se anulará la estrategia completa y se revertirán también sus transacciones hermanas.")
                            if st.button(
                                "Confirmar",
                                key=f"btn_del_tx_{mes_key}_{tx_id}",
                                type="primary",
                                width="stretch",
                                disabled=(reimbursed_amt > 0.0),
                            ):
                                if tx_id is not None:
                                    ok_del, err_del = api_client.delete_transaction_detailed(int(tx_id))
                                    if ok_del:
                                        msg = "Estrategia y transacciones revertidas correctamente" if is_pauta_tx else "Transacción eliminada correctamente"
                                        st.toast(msg, icon="🗑️")
                                        st.rerun()
                                    else:
                                        st.error(err_del)

    # Personalizar Presupuesto del Mes (Opcional)
    with st.expander(f"✏️ Personalizar Presupuesto de {nombre_mes} (Opcional)"):
        st.caption("Personaliza la columna Presupuesto de este mes (incluidos los 0,00 €). El Presupuesto Personalizado tiene prioridad total sobre BASE y no modifica tus transacciones reales.")
        current_ym_today = str(cycle_cfg.get("current_month_key") or date.today().strftime("%Y-%m"))
        is_empty_future_month = (mes_key > current_ym_today) and not presupuestos_m
        if is_empty_future_month:
            pre_c1, pre_c2 = st.columns([2.2, 1.8])
            with pre_c1:
                st.info("Este mes futuro aún no ha llegado: todas las cajas arrancan a 0,00 €. Si guardas ahora, tus valores (incluidos 0,00 €) prevalecerán sobre BASE.")
            with pre_c2:
                st.markdown("<div style='margin-top: 4px;'></div>", unsafe_allow_html=True)
                if st.button("📋 Precargar desde Presupuesto BASE", key=f"btn_preload_base_{mes_key}", width="stretch"):
                    base_rows = api_client.get_presupuestos("BASE") or []
                    base_preload_map: Dict[int, float] = {}
                    for p in base_rows:
                        raw_sid = p.get("subcategoria_id") if p.get("subcategoria_id") is not None else p.get("subcategory_id")
                        if raw_sid is not None:
                            raw_amt = p.get("cantidad") if p.get("cantidad") is not None else p.get("amount", 0.0)
                            base_preload_map[int(raw_sid)] = float(raw_amt or 0.0)
                    for s_item in todas_subcats:
                        sid = int(s_item["id"])
                        st.session_state[f"pm_in_{mes_key}_{sid}"] = base_preload_map.get(sid, 0.0)
                    st.toast("Plantilla BASE precargada en pantalla. Edita lo que necesites y pulsa Guardar.", icon="📋")
                    st.rerun()

        with st.form(key=f"form_pres_mes_{mes_key}"):
            mes_pres_nuevos = []
            p_mes_map = {(p.get('subcategoria_id') if p.get('subcategoria_id') is not None else p.get('subcategory_id')): (p.get('cantidad') if p.get('cantidad') is not None else p.get('amount', 0.0)) for p in presupuestos_m} if presupuestos_m else {}
        
            for cat in categorias:
                n_cat = cat['nombre']
                subcats_c = [s for s in todas_subcats if (s.get('categoria_id') if s.get('categoria_id') is not None else s.get('category_id')) == cat['id']]
                if not subcats_c:
                    continue
                st.markdown(f"**{n_cat}**")
                cols_m = st.columns(2)
                for i_s, s in enumerate(subcats_c):
                    input_key = f"pm_in_{mes_key}_{s['id']}"
                    v_actual = st.session_state.get(input_key, p_mes_map.get(s['id'], 0.0))
                    with cols_m[i_s % 2]:
                        nv = st.number_input(
                            label=f"{s['nombre']} (€)",
                            min_value=0.0,
                            value=float(v_actual),
                            step=10.0,
                            key=input_key,
                        )
                        mes_pres_nuevos.append({
                            "mes": mes_key,
                            "subcategoria_id": s['id'],
                            "cantidad": nv
                        })
        
            btn_save_m = st.form_submit_button(f"💾 Guardar Presupuesto de {nombre_mes}", width="stretch")
            if btn_save_m:
                res_m = api_client.save_presupuestos_bulk(mes_pres_nuevos, mark_custom_full=True)
                if res_m is not None:
                    st.success(f"¡Presupuesto personalizado de {nombre_mes} guardado correctamente!")
                    st.rerun()

    st.markdown("---")

    # 3. TABLAS POR CATEGORÍA DEL MES
    for cat in categorias:
        n_cat = cat['nombre']
        info_c = totales_m.get(n_cat, {})
        subcats_c = info_c.get("subcategorias", [])
    
        if not subcats_c:
            continue
        
        h_color = colores_cabecera.get(n_cat, "#333333")
    
        st.markdown(f"""<div style="border-left: 6px solid {h_color}; padding-left: 12px; margin-top: 25px; margin-bottom: 12px;">
<h3 style="margin: 0; color: inherit; font-family: 'Inter', sans-serif; font-weight: 700;">{n_cat}</h3>
</div>""", unsafe_allow_html=True)
    
        c_tb, c_ds = st.columns([3, 1])
    
        t_pres_c = info_c.get("presupuesto", 0.0)
        t_real_c = info_c.get("real", 0.0)
    
        with c_tb:
            f_html = ""
            sub_det_table_map = info_c.get("subcategorias_detalle", {}) or {}
            for s in subcats_c:
                s_id = s['id']
                s_det = sub_det_table_map.get(int(s_id)) if s_id is not None else None
                if s_det is not None:
                    pval = float(s_det.get("presupuesto", 0.0) or 0.0)
                    rval_total = float(s_det.get("real", 0.0) or 0.0)
                else:
                    pval = 0.0
                    if presupuestos_m:
                        pm = [p for p in presupuestos_m if (p.get('subcategoria_id') if p.get('subcategoria_id') is not None else p.get('subcategory_id')) == s_id]
                        if pm:
                            pval = pm[0].get('cantidad') if pm[0].get('cantidad') is not None else pm[0].get('amount', 0.0)
                    rval_trans = 0.0
                    if transacciones_m:
                        rval_trans = sum(t.get('cantidad', t.get('amount', 0.0)) for t in transacciones_m if (t.get('subcategoria_id') if t.get('subcategoria_id') is not None else t.get('subcategory_id')) == s_id)
                    rval_total = pval + rval_trans
            
                f_html += f"""<tr style="border-bottom: 1px solid rgba(128, 128, 128, 0.2);">
<td style="padding: 10px; font-weight: 500; color: inherit;">{s['nombre']}</td>
<td style="padding: 10px; text-align: right; font-variant-numeric: tabular-nums; color: inherit;">{pval:,.2f} €</td>
<td style="padding: 10px; text-align: right; font-variant-numeric: tabular-nums; color: inherit;">{rval_total:,.2f} €</td>
</tr>"""
        
            t_html = f"""<table style="width: 100%; border-collapse: collapse; font-family: 'Inter', sans-serif; color: inherit;">
<thead>
<tr style="background-color: {h_color}; color: #ffffff !important; text-align: left; font-weight: 600;">
<th style="padding: 12px; border-bottom: 2px solid rgba(0,0,0,0.1); border-top-left-radius: 4px; color: #ffffff;">Concepto</th>
<th style="padding: 12px; border-bottom: 2px solid rgba(0,0,0,0.1); text-align: right; color: #ffffff;">Presupuesto</th>
<th style="padding: 12px; border-bottom: 2px solid rgba(0,0,0,0.1); text-align: right; border-top-right-radius: 4px; color: #ffffff;">Real</th>
</tr>
</thead>
<tbody>
{f_html}
<tr style="font-weight: bold; background-color: rgba(128, 128, 128, 0.15);">
<td style="padding: 12px; border-bottom-left-radius: 4px; color: inherit;">TOTAL</td>
<td style="padding: 12px; text-align: right; font-variant-numeric: tabular-nums; color: inherit;">{t_pres_c:,.2f} €</td>
<td style="padding: 12px; text-align: right; font-variant-numeric: tabular-nums; border-bottom-right-radius: 4px; color: inherit;">{t_real_c:,.2f} €</td>
</tr>
</tbody>
</table>"""
            st.markdown(t_html, unsafe_allow_html=True)
        
        with c_ds:
            if cat['tipo'] == 'ingreso':
                desv = t_real_c - t_pres_c
                pos = desv >= 0
            else:
                if n_cat == "Ahorro e Inversión":
                    desv = t_real_c - t_pres_c
                    pos = desv >= 0
                else:
                    desv = t_pres_c - t_real_c
                    pos = desv >= 0
        
            if pos:
                bg_c = "rgba(46, 125, 50, 0.15)"
                brd_c = "#2e7d32"
                txt_c = "#4caf50"
                sg = "+"
            else:
                bg_c = "rgba(198, 40, 40, 0.15)"
                brd_c = "#c62828"
                txt_c = "#ef5350"
                sg = ""
            
            ds_card = f"""<div style="background-color: {bg_c}; border: 2px solid {brd_c}; padding: 22px 15px; border-radius: 8px; text-align: center; margin-top: 38px;">
<span style="color: inherit; font-size: 13px; font-weight: 600; display: block; text-transform: uppercase; letter-spacing: 0.5px; margin-bottom: 5px;">Desviación Total</span>
<span style="color: {txt_c}; font-size: 24px; font-weight: 700; display: block; font-variant-numeric: tabular-nums;">{sg}{desv:,.2f} €</span>
</div>"""
            st.markdown(ds_card, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # 4. EXPANDIBLE CON GRÁFICO CIRCULAR DE PORCENTAJES REALES (Cumplimiento 50/30/20)
    with st.expander("🍰 Porcentajes Reales de los Bloques (Cumplimiento 50/30/20)", expanded=True):
        pct_nec, pct_des, pct_aho, pct_sin, real_sin_asignar = calculate_503020_percentages(
            real_ing, real_nec_m, real_des_m, real_aho_m
        )
    
        df_pie_m = pd.DataFrame([
            {"Bloque": "Necesidades Totales", "Porcentaje": pct_nec, "Monto": real_nec_m},
            {"Bloque": "Deseos Totales", "Porcentaje": pct_des, "Monto": real_des_m},
            {"Bloque": "Ahorros Totales", "Porcentaje": pct_aho, "Monto": real_aho_m},
            {"Bloque": "Sin Asignar", "Porcentaje": pct_sin, "Monto": real_sin_asignar}
        ])
    
        p_col1, p_col2 = st.columns([1.5, 1])
        with p_col1:
            pie_chart = alt.Chart(df_pie_m).mark_arc(innerRadius=0, outerRadius=140).encode(
                theta=alt.Theta(field="Porcentaje", type="quantitative"),
                color=alt.Color(field="Bloque", type="nominal", scale=alt.Scale(
                    domain=["Necesidades Totales", "Deseos Totales", "Ahorros Totales", "Sin Asignar"],
                    range=["#1b6289", "#f27231", "#1b7332", "#78909c"]
                ), title=None),
                tooltip=["Bloque", alt.Tooltip("Porcentaje:Q", format=".1f", title="Porcentaje (%)"), alt.Tooltip("Monto:Q", format=",.2f", title="Monto Real (€)")]
            ).properties(height=340, title="Porcentajes Reales de los Bloques")
        
            st.altair_chart(pie_chart, width="stretch")
        
        with p_col2:
            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown("##### 🎯 Metas 50/30/20")
        
            wants_meta_label = (
                f"(Meta ajustada: {pres_des_m:,.2f} € | -{wants_adj_m:,.2f} € comp.)"
                if wants_adj_m > 0.0
                else "(Meta: 30%)"
            )
            wants_excess_flag = (real_des_m > pres_des_m) if wants_adj_m > 0.0 else (pct_des > 30)
            st.markdown(f"""
            <div style="background: rgba(27, 98, 137, 0.15); border-left: 5px solid #1b6289; padding: 10px 14px; border-radius: 6px; margin-bottom: 10px;">
                <span style="font-weight: 600; font-size: 13px;">Necesidades: <strong>{pct_nec:.1f}%</strong></span> <span style="font-size: 12px; opacity: 0.8;">(Meta: 50%)</span><br>
                <span style="font-size: 14px; font-weight: 700; color: {'#4caf50' if pct_nec <= 50 else '#ef5350'};">{real_nec_m:,.2f} €</span>
            </div>
        
            <div style="background: rgba(242, 114, 49, 0.15); border-left: 5px solid #f27231; padding: 10px 14px; border-radius: 6px; margin-bottom: 10px;">
                <span style="font-weight: 600; font-size: 13px;">Deseos: <strong>{pct_des:.1f}%</strong></span> <span style="font-size: 12px; opacity: 0.8;">{wants_meta_label}</span><br>
                <span style="font-size: 14px; font-weight: 700; color: {'#4caf50' if not wants_excess_flag else '#ef5350'};">{real_des_m:,.2f} €</span>
            </div>
        
            <div style="background: rgba(27, 115, 50, 0.15); border-left: 5px solid #1b7332; padding: 10px 14px; border-radius: 6px; margin-bottom: 10px;">
                <span style="font-weight: 600; font-size: 13px;">Ahorro: <strong>{pct_aho:.1f}%</strong></span> <span style="font-size: 12px; opacity: 0.8;">(Meta: 20%)</span><br>
                <span style="font-size: 14px; font-weight: 700; color: {'#4caf50' if pct_aho >= 20 else '#ef5350'};">{real_aho_m:,.2f} €</span>
            </div>
        
            <div style="background: rgba(120, 144, 156, 0.15); border-left: 5px solid #78909c; padding: 10px 14px; border-radius: 6px;">
                <span style="font-weight: 600; font-size: 13px;">Sin Asignar: <strong>{pct_sin:.1f}%</strong></span><br>
                <span style="font-size: 14px; font-weight: 700; color: #78909c;">{real_sin_asignar:,.2f} €</span>
            </div>
            """, unsafe_allow_html=True)

            adj_items = (target_adjustments_m or {}).get("items", []) or []
            if adj_items:
                with st.popover(f"↩️ Ajustes al Tope 30% ({len(adj_items)})", width="stretch"):
                    st.caption("Reducciones compensatorias activas procedentes de meses previos:")
                    for adj in adj_items:
                        adj_id = adj.get("id")
                        adj_amt = float(adj.get("amount", 0.0) or 0.0)
                        adj_desc = adj.get("description") or f"Compensación ({adj.get('source_month') or ''})"
                        c_a1, c_a2 = st.columns([3, 1])
                        with c_a1:
                            st.write(f"- **-{adj_amt:,.2f} €**: {adj_desc}")
                        with c_a2:
                            if adj_id is not None and st.button("🗑️", key=f"btn_del_adj_{mes_key}_{adj_id}", help="Anular ajuste compensatorio"):
                                if api_client.delete_monthly_target_adjustment(int(adj_id)):
                                    st.toast("Ajuste compensatorio anulado.", icon="🗑️")
                                    st.rerun()

    # Spec 008: Pautas Deterministas de Gestión y Compensación Presupuestaria
    safety_status_m = api_client.get_safety_status(mes_key)
    monthly_guideline_report = api_client.get_monthly_guidelines(
        month_key=mes_key,
        month_name=nombre_mes,
        real_income=real_ing,
        budget_income=pres_ing,
        real_needs=real_nec_m,
        real_wants=real_des_m,
        real_savings=real_aho_m,
        safety_status=safety_status_m,
    )
    if monthly_guideline_report:
        st.markdown("<br>", unsafe_allow_html=True)
        render_monthly_guidelines_expander(
            monthly_guideline_report,
            expanded=False,
            subcategories=todas_subcats,
            categories=categorias,
            api_client=api_client,
        )

    # 5. TARJETA RESUMEN DEL FONDO DE EMERGENCIA (SAFETY GUARD)
    if safety_status_m:
        st.markdown("<br>", unsafe_allow_html=True)
        with st.container():
            st.markdown("##### 🛡️ Estado del Fondo de Emergencia (Safety Guard)")
            col_sg1, col_sg2, col_sg3 = st.columns([1, 1, 2])
            with col_sg1:
                st.metric("Saldo Acumulado", f"{safety_status_m['current_balance']:,.2f} €")
            with col_sg2:
                st.metric("Meta Objetivo", f"{safety_status_m['target_amount']:,.2f} €", f"{safety_status_m['coverage_months']:.1f} / {safety_status_m['target_months']} meses")
            with col_sg3:
                if safety_status_m['is_completed']:
                    st.success(f"**Fondo Completo ({safety_status_m['coverage_months']:.1f} meses cubiertos)**: Capacidad de inversión autorizada.")
                else:
                    st.warning(f"**En Construcción ({safety_status_m['coverage_months']:.1f} / {safety_status_m['target_months']} meses)**: Faltan {safety_status_m['gap']:,.2f} €. Se prioriza la aportación a 'Fondo de emergencia' antes de invertir.")




