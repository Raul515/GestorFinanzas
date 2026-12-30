"""Vista Streamlit para Estado de Fondos y Huchas Personales (Spec 018)."""

import logging
from datetime import date
from typing import Any, Dict, List

import streamlit as st

try:
    from frontend import api_client
    from frontend.utils.formatting import format_date_es as _shared_format_date_es
except ImportError:
    import api_client  # type: ignore
    from utils.formatting import format_date_es as _shared_format_date_es  # type: ignore

logger = logging.getLogger(__name__)

_MOVEMENT_LABELS: Dict[str, str] = {
    "WITHDRAWAL": "💸 Retirada",
    "RESET": "🧹 Puesta a 0 €",
    "TRANSFER_OUT": "📤 Traspaso Saliente",
    "TRANSFER_IN": "📥 Traspaso Entrante",
}


def _render_fund_card(fund: Dict[str, Any]) -> None:
    """Renderiza una hucha/fondo en formato apilado estilo Cuenta Conjunta con botón Retirar a la derecha."""
    sid = fund["subcategory_id"]
    name = fund["subcategory_name"]
    is_ef = bool(fund.get("is_emergency_fund", False))
    is_default_fund = bool(fund.get("is_default_fund", False)) or is_ef
    available = float(fund.get("available_balance", 0.0) or 0.0)
    b_contrib = float(fund.get("budget_contributed", 0.0) or 0.0)
    t_contrib = float(fund.get("tx_contributed", 0.0) or 0.0)
    manual_adj = float(fund.get("manual_adjustment", 0.0) or 0.0)
    t_in = float(fund.get("transfers_in", 0.0) or 0.0)
    withdrawn = float(fund.get("withdrawn_total", 0.0) or 0.0)
    t_out = float(fund.get("transfers_out", 0.0) or 0.0)
    raw_target = fund.get("target_amount")
    target = float(raw_target) if raw_target is not None and float(raw_target) > 0.0 else 0.0
    progress_pct = float(fund.get("progress_percentage") or 0.0)
    is_completed = target > 0.0 and available >= target

    parts: List[str] = []
    if abs(b_contrib) > 0.0:
        parts.append(f"Presupuestado: {b_contrib:,.2f} €")
    if abs(t_contrib) > 0.0:
        parts.append(f"Transacciones: {t_contrib:,.2f} €")
    if abs(manual_adj) > 0.0:
        parts.append(f"Ajustes/Inicial: {manual_adj:,.2f} €")
    if t_in > 0.0:
        parts.append(f"Traspasos In: +{t_in:,.2f} €")
    if withdrawn > 0.0:
        parts.append(f"Retirado: -{withdrawn:,.2f} €")
    if t_out > 0.0:
        parts.append(f"Traspasos Out: -{t_out:,.2f} €")
    breakdown_txt = " · ".join(parts) if parts else "Sin aportaciones todavía"

    badges = ""
    if is_ef:
        badges += " &nbsp; <span style='background: rgba(56, 189, 248, 0.16); color: #38bdf8; font-weight: 600; font-size: 0.75rem; padding: 2px 8px; border-radius: 4px;'>🛡️ Seguridad</span>"
    if is_completed:
        badges += " &nbsp; <span style='background: rgba(16, 185, 129, 0.2); color: #10b981; font-weight: 600; font-size: 0.75rem; padding: 2px 8px; border-radius: 4px;'>✅ Completada</span>"

    card_border = "#10b981" if is_completed else "#334155"
    target_suffix = (
        f" <small style='font-size: 0.85rem; color: #64748b;'>/ {target:,.2f} €</small>"
        if target > 0.0
        else ""
    )

    col_card, col_action, col_del = st.columns([4.8, 1.0, 0.55], gap="small")
    with col_card:
        st.markdown(
            f"""<div style="background: #1e293b; border: 1px solid {card_border}; border-radius: 10px; padding: 14px; margin-bottom: 8px;">
<h4 style="margin: 0 0 6px 0; color: #38bdf8;">🎯 {name}{badges}</h4>
<p style="font-size: 0.85rem; color: #94a3b8; margin: 0 0 8px 0;">{breakdown_txt}</p>
<h3 style="margin: 0; color: #f8fafc;">{available:,.2f} €{target_suffix}</h3>
</div>""",
            unsafe_allow_html=True,
        )

    with col_action:
        with st.popover("💸 Retirar", width="stretch"):
            if is_ef:
                st.warning(
                    "⚠️ **Principio 8 (Fondo de Emergencia)**: Cualquier retirada reduce tu reserva mínima de seguridad (3 meses). Úsalo solo ante imprevistos reales."
                )
            if available <= 0.0:
                st.info("No hay saldo disponible para retirar.")
            else:
                w_amt = st.number_input(
                    "Importe a retirar (€)",
                    min_value=0.01,
                    max_value=float(available),
                    value=min(50.0, float(available)),
                    step=10.0,
                    key=f"pf_w_amt_{sid}",
                )
                w_date = st.date_input(
                    "Fecha de retirada",
                    value=date.today(),
                    format="DD/MM/YYYY",
                    key=f"pf_w_dt_{sid}",
                )
                w_desc = st.text_input(
                    "Concepto",
                    placeholder="Ej. Billetes de avión, reserva...",
                    key=f"pf_w_desc_{sid}",
                )
                if st.button("Confirmar Retirada", key=f"pf_w_btn_{sid}", type="primary", width="stretch"):
                    res = api_client.withdraw_personal_fund(sid, w_amt, w_date, w_desc)
                    if res and res.get("success"):
                        st.toast(res.get("message", "Retirada registrada."), icon="💸")
                        if res.get("emergency_fund_warning"):
                            st.warning(res["emergency_fund_warning"])
                        st.rerun()
                    else:
                        err = res.get("detail") if isinstance(res, dict) and res.get("detail") else "No se pudo completar la retirada."
                        st.error(err)

    with col_del:
        if not is_default_fund:
            with st.popover("🗑️", help="Eliminar hucha", width="stretch"):
                st.markdown(f"##### 🗑️ Eliminar '{name}'")
                if available > 0.0:
                    st.warning(
                        f"Esta hucha tiene **{available:,.2f} €**. Traspasa o retira primero su saldo "
                        "hasta dejarla a **0,00 €** antes de eliminarla."
                    )
                    st.button(
                        "Eliminar Hucha",
                        key=f"pf_del_fund_btn_{sid}",
                        disabled=True,
                        width="stretch",
                    )
                else:
                    st.caption(
                        "Si nunca tuvo movimientos se eliminará definitivamente; si tuvo historial "
                        "pasado se ocultará conservando intactos tus meses anteriores."
                    )
                    if st.button(
                        "Sí, eliminar hucha",
                        key=f"pf_del_fund_btn_{sid}",
                        type="primary",
                        width="stretch",
                    ):
                        ok_del, msg_del = api_client.delete_personal_fund(sid)
                        if ok_del:
                            st.toast(msg_del, icon="🗑️")
                            st.rerun()
                        else:
                            st.error(msg_del)

    if target > 0.0:
        if is_completed:
            st.markdown(
                """<div style="background-color: #334155; border-radius: 6px; height: 10px; width: 100%; overflow: hidden; margin: 4px 0 6px 0;">
<div style="background-color: #10b981; height: 100%; width: 100%;"></div>
</div>""",
                unsafe_allow_html=True,
            )
            st.caption("Progreso: 100.0% | 🎉 ¡Meta cumplida!")
        else:
            pct_ratio = min(max(available / target, 0.0), 1.0)
            remaining = max(0.0, target - available)
            st.progress(pct_ratio)
            st.caption(f"Progreso: {progress_pct:.1f}% | Faltan {remaining:,.2f} € para alcanzar la meta")

    st.markdown("<div style='margin-bottom: 14px;'></div>", unsafe_allow_html=True)


_FUND_BLOCK_LABELS: Dict[str, str] = {
    "SAVINGS": "💎 Ahorro e Inversión (20%)",
    "WANTS": "🏖️ Deseos y Estilo de vida (30%)",
    "NEEDS": "🛒 Necesidades Básicas (50%)",
}


def _render_create_fund_expander() -> None:
    """Formulario para crear una nueva hucha personal en cualquiera de los 3 bloques (Spec 024)."""
    with st.expander("➕ Crear Nueva Hucha Personal", expanded=False):
        st.caption(
            "Crea una hucha con nombre propio (p. ej. *Japón 2027* o *Dentista*). Aparecerá aquí, en Captura "
            "(PC y Móvil), en las Pautas 50/30/20 y como destino del Barrido de cierre."
        )
        with st.form("pf_create_fund_form", clear_on_submit=True):
            c_name, c_block, c_goal = st.columns([2.2, 2.0, 1.4])
            with c_name:
                new_name = st.text_input("Nombre de la hucha", placeholder="Ej. Viaje a Japón 2027", max_chars=80)
            with c_block:
                new_block = st.selectbox(
                    "Bloque 50/30/20",
                    options=list(_FUND_BLOCK_LABELS.keys()),
                    format_func=lambda b: _FUND_BLOCK_LABELS.get(b, b),
                )
            with c_goal:
                new_goal = st.number_input("Meta objetivo (€, opcional)", min_value=0.0, value=0.0, step=50.0)
            submitted = st.form_submit_button("➕ Crear Hucha", type="primary")
            if submitted:
                ok, msg, _ = api_client.create_personal_fund(
                    new_name or "",
                    block=new_block or "SAVINGS",
                    target_amount=new_goal if new_goal > 0 else None,
                )
                if ok:
                    st.toast(msg, icon="🐷")
                    st.rerun()
                else:
                    st.error(msg)


def render_personal_funds_view() -> None:
    """Renderiza la 3ª pestaña '🏦 Estado Fondos / Huchas' en Presupuesto y Meses."""
    st.header("🏦 Estado de Fondos y Huchas Personales")
    st.caption(
        "Saldo real acumulado de tus huchas y fondos hasta el mes en curso. "
        "Las retiradas aquí no alteran tu 50/30/20 mensual ni tu saldo Sin Asignar."
    )

    overview = api_client.get_personal_funds()
    if not overview:
        st.info("No se pudo cargar el estado de fondos personales. Comprueba que el backend esté activo.")
        return

    funds: List[Dict[str, Any]] = overview.get("funds", []) or []
    movements: List[Dict[str, Any]] = overview.get("movements", []) or []
    ef_status = overview.get("emergency_fund_status")

    # 1. KPIs Globales
    total_needs_reserves = float(overview.get("total_needs_reserves", 0.0) or 0.0)
    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        st.metric("Total Disponible en Huchas", f"{float(overview.get('total_available', 0.0)):,.2f} €")
    with k2:
        st.metric("Ahorro e Inversión", f"{float(overview.get('total_savings_funds', 0.0)):,.2f} €")
    with k3:
        st.metric("Huchas de Deseos", f"{float(overview.get('total_wants_reserves', 0.0)):,.2f} €")
    with k4:
        st.metric("Huchas de Necesidades", f"{total_needs_reserves:,.2f} €")
    with k5:
        st.metric("Total Retirado Histórico", f"{float(overview.get('total_withdrawn', 0.0)):,.2f} €")

    if ef_status and not ef_status.get("is_completed", False) and float(ef_status.get("target_amount", 0.0) or 0.0) > 0:
        st.warning(
            f"🛡️ **Fondo de Emergencia**: {ef_status.get('coverage_months', 0.0):.1f} / "
            f"{ef_status.get('target_months', 3)} meses cubiertos ({ef_status.get('message', '')})"
        )

    # 2. Crear Nueva Hucha (Spec 024) y Traspaso Directo entre Huchas
    _render_create_fund_expander()

    positive_funds = [f for f in funds if float(f.get("available_balance", 0.0) or 0.0) > 0.0]
    if len(funds) >= 2 and positive_funds:
        with st.expander("🔁 Traspasar Saldo entre Fondos / Huchas", expanded=False):
            src_opts = {
                f["subcategory_id"]: f"{f['subcategory_name']} ({float(f['available_balance']):,.2f} €)"
                for f in positive_funds
            }
            dst_all = {f["subcategory_id"]: f["subcategory_name"] for f in funds}
            tr_c1, tr_c2, tr_c3, tr_c4 = st.columns([2, 2, 1.2, 1.4])
            with tr_c1:
                src_id = st.selectbox(
                    "Desde (Origen)",
                    options=list(src_opts.keys()),
                    format_func=lambda x: src_opts[x],
                    key="pf_tr_src",
                )
            with tr_c2:
                dst_opts = {k: v for k, v in dst_all.items() if k != src_id}
                dst_id = st.selectbox(
                    "Hacia (Destino)",
                    options=list(dst_opts.keys()),
                    format_func=lambda x: dst_opts[x],
                    key="pf_tr_dst",
                )
            max_tr = float(
                next(
                    (f["available_balance"] for f in positive_funds if f["subcategory_id"] == src_id),
                    positive_funds[0]["available_balance"],
                )
            )
            with tr_c3:
                tr_amt = st.number_input(
                    "Importe (€)",
                    min_value=0.01,
                    max_value=max_tr,
                    value=min(50.0, max_tr),
                    step=10.0,
                    key="pf_tr_amt",
                )
            with tr_c4:
                tr_dt = st.date_input("Fecha", value=date.today(), format="DD/MM/YYYY", key="pf_tr_dt")

            tr_desc = st.text_input("Concepto del traspaso (opcional)", key="pf_tr_desc")
            src_is_ef = any(f["subcategory_id"] == src_id and f.get("is_emergency_fund") for f in positive_funds)
            if src_is_ef:
                st.warning("⚠️ Vas a traspasar dinero desde tu **Fondo de Emergencia**.")
            if st.button("🔁 Ejecutar Traspaso", key="pf_tr_btn", type="primary"):
                res_tr = api_client.transfer_personal_funds(src_id, dst_id, tr_amt, tr_dt, tr_desc)
                if res_tr and res_tr.get("success"):
                    st.toast(res_tr.get("message", "Traspaso realizado."), icon="🔁")
                    st.rerun()
                else:
                    err = res_tr.get("detail") if isinstance(res_tr, dict) and res_tr.get("detail") else "Error al ejecutar el traspaso."
                    st.error(err)

    # 3. Tarjetas apiladas (una debajo de otra) por bloque
    savings_funds = [f for f in funds if f.get("category_block") == "SAVINGS"]
    wants_funds = [f for f in funds if f.get("category_block") == "WANTS"]
    needs_funds = [f for f in funds if f.get("category_block") == "NEEDS"]

    if savings_funds:
        st.markdown("### 💎 Fondos de Ahorro e Inversión")
        for f in savings_funds:
            _render_fund_card(f)

    if wants_funds:
        st.markdown("### 🏖️ Huchas y Provisiones de Deseos")
        for f in wants_funds:
            _render_fund_card(f)

    if needs_funds:
        st.markdown("### 🛒 Huchas y Provisiones de Necesidades")
        for f in needs_funds:
            _render_fund_card(f)

    if not funds:
        st.info("No hay fondos ni huchas elegibles configurados todavía.")
    else:
        # 4. Panel unificado de administración de metas (estilo Cuenta Conjunta)
        with st.expander("⚙️ Administrar Metas de Huchas", expanded=False):
            fund_opts = {f["subcategory_id"]: f["subcategory_name"] for f in funds}
            sel_fund_id = st.selectbox(
                "Selecciona hucha para configurar su meta",
                options=list(fund_opts.keys()),
                format_func=lambda fid: fund_opts.get(fid, str(fid)),
                key="pf_manage_goal_sel",
            )
            selected_fund = next((f for f in funds if f["subcategory_id"] == sel_fund_id), None)
            if selected_fund:
                st.markdown("##### ✏️ Modificar Parámetros de la Hucha")
                curr_target = float(selected_fund.get("target_amount") or 0.0)
                col_g1, col_g2 = st.columns(2, gap="medium")
                with col_g1:
                    new_target_val = st.number_input(
                        "Meta Objetivo (€, 0 para desactivar)",
                        min_value=0.0,
                        value=curr_target,
                        step=50.0,
                        key=f"pf_manage_goal_amt_{sel_fund_id}",
                    )
                with col_g2:
                    st.write("")
                    st.write("")
                    if st.button(
                        "💾 Guardar Meta",
                        key=f"pf_manage_goal_btn_{sel_fund_id}",
                        width="stretch",
                    ):
                        res_cfg = api_client.update_personal_fund_config(
                            sel_fund_id,
                            new_target_val if new_target_val > 0 else None,
                        )
                        if res_cfg is not None:
                            st.success("Meta actualizada exitosamente.")
                            st.rerun()
                        else:
                            st.error("No se pudo actualizar la meta.")

    # 5. Historial de Movimientos
    st.markdown("---")
    with st.expander(f"📋 Historial de Retiradas y Traspasos ({len(movements)})", expanded=False):
        if not movements:
            st.info("Aún no se han registrado retiradas ni traspasos.")
        else:
            for m in movements:
                m_id = m["id"]
                m_date_es = _shared_format_date_es(m.get("movement_date"), fallback="—")
                m_label = _MOVEMENT_LABELS.get(str(m.get("movement_type", "")), str(m.get("movement_type", "")))
                m_amt = float(m.get("amount", 0.0) or 0.0)
                m_sub = m.get("subcategory_name", "—")
                m_desc = m.get("description") or "—"

                mc1, mc2, mc3, mc4, mc5 = st.columns([1.2, 2.0, 1.8, 2.4, 0.9])
                with mc1:
                    st.write(m_date_es)
                with mc2:
                    st.write(f"**{m_sub}**")
                with mc3:
                    st.write(f"{m_label} · **{m_amt:,.2f} €**")
                with mc4:
                    st.write(m_desc)
                with mc5:
                    if st.button("🗑️", key=f"pf_del_mov_{m_id}", help="Deshacer movimiento"):
                        ok, msg = api_client.delete_personal_fund_movement(int(m_id))
                        if ok:
                            st.toast(msg, icon="🗑️")
                            st.rerun()
                        else:
                            st.error(msg)
