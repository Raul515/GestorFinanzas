"""
Vista PC (Streamlit) para el Asistente de Configuración Inicial (4 pasos),
la pestaña principal '💼 Nómina y Fijos' y el bloque '📌 Nómina y Fijos de {Mes}' (Spec 023).
"""

import unicodedata
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

import streamlit as st

try:
    from frontend import api_client
except ImportError:
    import api_client  # type: ignore

_BLOCK_ORDER = [
    ("INCOME", "Ingresos Netos", "#2e7d32"),
    ("NEEDS", "Necesidades Básicas", "#1565c0"),
    ("WANTS", "Deseos y Estilo de vida", "#ef6c00"),
    ("SAVINGS", "Ahorro e Inversión", "#00838f"),
]

_QUICK_SUGGESTIONS: List[Tuple[str, str, Tuple[str, ...]]] = [
    ("🏠 Alquiler / Hipoteca", "Alquiler / Hipoteca", ("vivienda", "alquiler", "hipoteca")),
    ("💡 Luz / Gas", "Luz y Gas", ("suministros", "luz", "agua", "gas")),
    ("📶 Internet y Móvil", "Internet y Móvil", ("suministros", "internet", "telefon")),
    ("🏋️ Gimnasio", "Gimnasio", ("gimnasio", "deporte", "salud", "otros caprichos", "ocio")),
    ("🎬 Suscripciones", "Suscripciones", ("suscrip", "entretenimiento", "ocio")),
    ("🏦 Ahorro Fijo a Hucha", "Ahorro Fijo Mensual", ("fondo de emergencia", "amortizacion", "ahorro")),
]


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", (text or "").strip().lower())
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _format_iso_es(raw: Any) -> str:
    if not raw:
        return ""
    s = str(raw).strip().split("T")[0].split(" ")[0]
    try:
        return date.fromisoformat(s).strftime("%d/%m/%Y")
    except ValueError:
        return s


def _classify_cat_block(cat: Optional[Dict[str, Any]]) -> str:
    if not cat:
        return "WANTS"
    ctype = _norm(str(cat.get("tipo") or cat.get("type") or ""))
    cname = _norm(str(cat.get("nombre") or cat.get("name") or ""))
    if ctype == "ingreso" or "ingreso" in cname:
        return "INCOME"
    if ctype == "ahorro" or "ahorro" in cname or "inversion" in cname:
        return "SAVINGS"
    if "necesidad" in cname:
        return "NEEDS"
    return "WANTS"


def _build_subcategory_catalog(
    categorias: List[Dict[str, Any]],
    todas_subcats: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[int, Dict[str, Any]]]:
    """Separa subcategorías en ingresos vs gastos/ahorro con etiquetas legibles."""
    cat_map = {int(c["id"]): c for c in (categorias or []) if c.get("id") is not None}
    income_subs: List[Dict[str, Any]] = []
    expense_subs: List[Dict[str, Any]] = []
    by_id: Dict[int, Dict[str, Any]] = {}

    for sub in todas_subcats or []:
        if sub.get("is_archived", False):
            continue
        sid = sub.get("id")
        if sid is None:
            continue
        cid = sub.get("categoria_id") if sub.get("categoria_id") is not None else sub.get("category_id")
        cat = cat_map.get(int(cid)) if cid is not None else None
        sname = str(sub.get("nombre") or sub.get("name") or f"Subcategoría #{sid}")
        cname = str(cat.get("nombre") or cat.get("name") or "General") if cat else "General"
        block = _classify_cat_block(cat)
        entry = {
            "id": int(sid),
            "name": sname,
            "category_id": int(cid) if cid is not None else 0,
            "category_name": cname,
            "block": block,
            "label": f"{cname} · {sname}",
        }
        by_id[int(sid)] = entry
        if block == "INCOME":
            income_subs.append(entry)
        else:
            expense_subs.append(entry)

    return income_subs, expense_subs, by_id


def _find_best_subcategory_id(
    candidates: List[Dict[str, Any]],
    keywords: Tuple[str, ...],
) -> Optional[int]:
    if not candidates:
        return None
    for kw in keywords:
        n_kw = _norm(kw)
        for sub in candidates:
            if n_kw in _norm(sub["name"]):
                return int(sub["id"])
    return int(candidates[0]["id"])


def _day_options_list() -> List[Optional[int]]:
    return [None, *list(range(1, 29))]


def _format_day_option(val: Optional[int]) -> str:
    return "Sin día específico" if val is None else f"Día {val}"


def request_open_onboarding_wizard() -> None:
    """Marca la apertura manual del Asistente de Configuración Inicial en el siguiente ciclo."""
    st.session_state["open_onboarding_wizard_requested"] = True
    st.session_state.pop("onboarding_wizard_draft", None)


def _init_wizard_draft(
    status_data: Dict[str, Any],
    income_subs: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Construye el borrador del Asistente precargado con los datos existentes (o vacío listo para empezar)."""
    templates = status_data.get("templates") or []
    income_items: List[Dict[str, Any]] = []
    expense_items: List[Dict[str, Any]] = []
    uid_counter = 1

    for tpl in templates:
        entry = {
            "_uid": uid_counter,
            "id": tpl.get("id"),
            "name": str(tpl.get("name") or ""),
            "subcategory_id": int(tpl.get("subcategory_id") or 0),
            "amount": float(tpl.get("amount") or 0.0),
            "charge_day": tpl.get("charge_day"),
            "is_active": bool(tpl.get("is_active", True)),
        }
        uid_counter += 1
        if tpl.get("block") == "INCOME":
            income_items.append(entry)
        else:
            expense_items.append(entry)

    # Si no hay ningún ingreso todavía, preañadir una fila cómoda para "Nómina"
    if not income_items and income_subs:
        nom_id = _find_best_subcategory_id(income_subs, ("nomina", "salario", "sueldo")) or income_subs[0]["id"]
        income_items.append(
            {
                "_uid": uid_counter,
                "id": None,
                "name": "Nómina",
                "subcategory_id": nom_id,
                "amount": 0.0,
                "charge_day": None,
                "is_active": True,
            }
        )
        uid_counter += 1

    return {
        "step": 1,
        "next_uid": uid_counter,
        "has_existing_data": bool(status_data.get("has_existing_data", False)),
        "current_month_key": str(status_data.get("current_month_key") or date.today().strftime("%Y-%m")),
        "cycle_start_day": int(status_data.get("cycle_start_day") or 1),
        "income_items": income_items,
        "expense_items": expense_items,
        "emergency_fund_balance": float(status_data.get("emergency_fund_balance") or 0.0),
        "emergency_fund_target_months": max(3, int(status_data.get("emergency_fund_target_months") or 3)),
        "apply_to_current_cycle": True,
    }


def _render_wizard_body(
    status_data: Dict[str, Any],
    categorias: List[Dict[str, Any]],
    todas_subcats: List[Dict[str, Any]],
) -> None:
    """Contenido paso a paso del Asistente de Configuración Inicial (4 pasos)."""
    income_subs, expense_subs, sub_by_id = _build_subcategory_catalog(categorias, todas_subcats)
    if "onboarding_wizard_draft" not in st.session_state:
        st.session_state["onboarding_wizard_draft"] = _init_wizard_draft(
            status_data, income_subs
        )
    draft = st.session_state["onboarding_wizard_draft"]
    step = int(draft.get("step", 1))

    step_titles = {
        1: "Paso 1 de 4 · Tu Ciclo de Nómina",
        2: "Paso 2 de 4 · Nómina e Ingresos Fijos",
        3: "Paso 3 de 4 · Gastos y Ahorros Fijos Mensuales",
        4: "Paso 4 de 4 · Fondo de Emergencia y Confirmación",
    }
    st.progress(step / 4.0, text=step_titles.get(step, ""))

    if draft.get("has_existing_data"):
        st.caption(
            "Tus datos actuales están precargados. Al guardar se actualizará tu plantilla sin alterar meses pasados."
        )

    day_opts = _day_options_list()

    # ------------------------------------------------------------------
    # PASO 1: DÍA DE INICIO DEL CICLO FINANCIERO
    # ------------------------------------------------------------------
    if step == 1:
        st.markdown("#### 📅 ¿Qué día del mes sueles cobrar tu nómina?")
        st.caption(
            "Tu mes financiero irá de nómina a nómina (ej. día 25 → del 25 de un mes al 24 del siguiente). "
            "Si prefieres meses naturales, déjalo en el día 1."
        )
        cur_day = max(1, min(28, int(draft.get("cycle_start_day", 1))))
        chosen_day = st.selectbox(
            "Día de inicio del ciclo financiero (1–28)",
            options=list(range(1, 29)),
            index=cur_day - 1,
            key="ob_wiz_cycle_day_sel",
        )
        selected_day = chosen_day if chosen_day is not None else cur_day
        draft["cycle_start_day"] = selected_day

        preview = api_client.preview_onboarding_cycle_change(selected_day)
        if preview:
            msg = str(preview.get("message") or "")
            if preview.get("scenario") == "NO_CHANGE":
                c_start = _format_iso_es(status_data.get("current_cycle_start"))
                c_end = _format_iso_es(status_data.get("current_cycle_end"))
                st.info(f"📅 Ciclo actual ({draft['current_month_key']}): del **{c_start}** al **{c_end}**.")
            elif preview.get("uses_grace_window"):
                st.success(f"✅ {msg}")
            else:
                st.info(f"ℹ️ {msg}")

    # ------------------------------------------------------------------
    # PASO 2: INGRESOS FIJOS MENSUALES (ENTRADAS ILIMITADAS)
    # ------------------------------------------------------------------
    elif step == 2:
        st.markdown("#### 💶 Tu Nómina y otros ingresos fijos mensuales")
        st.caption(
            "Puedes añadir tantos ingresos fijos mensuales como necesites (nómina, alquiler cobrado, ayudas...). "
            "El día habitual es opcional."
        )
        if not income_subs:
            st.warning("No se encontraron subcategorías de Ingresos Netos.")
        else:
            inc_sub_ids = [s["id"] for s in income_subs]
            inc_sub_labels = {s["id"]: s["name"] for s in income_subs}
            rows_to_remove: List[int] = []

            for idx, item in enumerate(draft["income_items"]):
                uid = item["_uid"]
                c1, c2, c3, c4, c5 = st.columns([2.2, 1.8, 1.3, 1.4, 0.5])
                with c1:
                    item["name"] = st.text_input(
                        "Nombre",
                        value=item["name"],
                        placeholder="Ej: Nómina Empresa",
                        key=f"ob_inc_name_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c2:
                    sel_sub_idx = inc_sub_ids.index(item["subcategory_id"]) if item["subcategory_id"] in inc_sub_ids else 0
                    item["subcategory_id"] = st.selectbox(
                        "Subcategoría",
                        options=inc_sub_ids,
                        index=sel_sub_idx,
                        format_func=lambda sid: inc_sub_labels.get(sid, str(sid)),
                        key=f"ob_inc_sub_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c3:
                    item["amount"] = st.number_input(
                        "Importe (€)",
                        min_value=0.0,
                        value=float(item["amount"] or 0.0),
                        step=50.0,
                        key=f"ob_inc_amt_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c4:
                    cur_d = item.get("charge_day")
                    d_idx = day_opts.index(cur_d) if cur_d in day_opts else 0
                    item["charge_day"] = st.selectbox(
                        "Día (opc.)",
                        options=day_opts,
                        index=d_idx,
                        format_func=_format_day_option,
                        key=f"ob_inc_day_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c5:
                    if idx == 0:
                        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                    if st.button("🗑️", key=f"ob_inc_del_{uid}", help="Quitar ingreso"):
                        rows_to_remove.append(uid)

            if rows_to_remove:
                draft["income_items"] = [i for i in draft["income_items"] if i["_uid"] not in rows_to_remove]
                st.rerun(scope="fragment")

            if st.button("➕ Añadir otro ingreso fijo mensual", key="ob_btn_add_income", width="content"):
                default_inc_id = _find_best_subcategory_id(income_subs, ("otros ingresos", "nomina")) or inc_sub_ids[0]
                draft["income_items"].append(
                    {
                        "_uid": draft["next_uid"],
                        "id": None,
                        "name": "",
                        "subcategory_id": default_inc_id,
                        "amount": 0.0,
                        "charge_day": None,
                        "is_active": True,
                    }
                )
                draft["next_uid"] += 1
                st.rerun(scope="fragment")

            total_inc = round(sum(float(i["amount"] or 0.0) for i in draft["income_items"]), 2)
            st.info(f"💶 **Total Ingresos Fijos Mensuales**: **{total_inc:,.2f} €**")

    # ------------------------------------------------------------------
    # PASO 3: GASTOS Y AHORROS FIJOS MENSUALES (ENTRADAS ILIMITADAS)
    # ------------------------------------------------------------------
    elif step == 3:
        st.markdown("#### 🧾 Tus Gastos y Ahorros Fijos Mensuales")
        st.info(
            "Añade aquí **solo compromisos fijos automáticos** de todos los meses (alquiler, luz, fibra, "
            "suscripciones, cuota mensual de ahorro a una hucha). Los gastos variables diarios (supermercado, "
            "cenas, gasolina) **NO** van aquí: los registrarás como transacciones cuando ocurran."
        )

        if not expense_subs:
            st.warning("No se encontraron subcategorías de gastos o ahorro.")
        else:
            exp_sub_ids = [s["id"] for s in expense_subs]
            exp_sub_labels = {s["id"]: s["label"] for s in expense_subs}

            st.caption("Añadido rápido en 1 clic (puedes crear todas las entradas que necesites):")
            chip_cols = st.columns(3)
            for idx_s, (chip_label, default_name, kws) in enumerate(_QUICK_SUGGESTIONS):
                with chip_cols[idx_s % 3]:
                    if st.button(chip_label, key=f"ob_chip_{idx_s}", width="stretch"):
                        sub_id = _find_best_subcategory_id(expense_subs, kws) or exp_sub_ids[0]
                        draft["expense_items"].append(
                            {
                                "_uid": draft["next_uid"],
                                "id": None,
                                "name": default_name,
                                "subcategory_id": sub_id,
                                "amount": 0.0,
                                "charge_day": None,
                                "is_active": True,
                            }
                        )
                        draft["next_uid"] += 1
                        st.rerun(scope="fragment")

            st.markdown("<div style='margin-top: 8px;'></div>", unsafe_allow_html=True)
            rows_to_remove_exp: List[int] = []
            for idx, item in enumerate(draft["expense_items"]):
                uid = item["_uid"]
                c1, c2, c3, c4, c5 = st.columns([2.0, 2.2, 1.2, 1.4, 0.5])
                with c1:
                    item["name"] = st.text_input(
                        "Concepto fijo",
                        value=item["name"],
                        placeholder="Ej: Alquiler, Luz, Netflix...",
                        key=f"ob_exp_name_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c2:
                    sel_idx = exp_sub_ids.index(item["subcategory_id"]) if item["subcategory_id"] in exp_sub_ids else 0
                    item["subcategory_id"] = st.selectbox(
                        "Bloque · Subcategoría",
                        options=exp_sub_ids,
                        index=sel_idx,
                        format_func=lambda sid: exp_sub_labels.get(sid, str(sid)),
                        key=f"ob_exp_sub_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c3:
                    item["amount"] = st.number_input(
                        "€/mes",
                        min_value=0.0,
                        value=float(item["amount"] or 0.0),
                        step=10.0,
                        key=f"ob_exp_amt_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c4:
                    cur_d = item.get("charge_day")
                    d_idx = day_opts.index(cur_d) if cur_d in day_opts else 0
                    item["charge_day"] = st.selectbox(
                        "Día (opc.)",
                        options=day_opts,
                        index=d_idx,
                        format_func=_format_day_option,
                        key=f"ob_exp_day_{uid}",
                        label_visibility="visible" if idx == 0 else "collapsed",
                    )
                with c5:
                    if idx == 0:
                        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                    if st.button("🗑️", key=f"ob_exp_del_{uid}", help="Quitar partida"):
                        rows_to_remove_exp.append(uid)

            if rows_to_remove_exp:
                draft["expense_items"] = [i for i in draft["expense_items"] if i["_uid"] not in rows_to_remove_exp]
                st.rerun(scope="fragment")

            if st.button("➕ Añadir entrada personalizada", key="ob_btn_add_expense", width="content"):
                draft["expense_items"].append(
                    {
                        "_uid": draft["next_uid"],
                        "id": None,
                        "name": "",
                        "subcategory_id": exp_sub_ids[0],
                        "amount": 0.0,
                        "charge_day": None,
                        "is_active": True,
                    }
                )
                draft["next_uid"] += 1
                st.rerun(scope="fragment")

            total_inc = round(sum(float(i["amount"] or 0.0) for i in draft["income_items"]), 2)
            total_exp = round(sum(float(i["amount"] or 0.0) for i in draft["expense_items"] if i.get("is_active", True)), 2)
            free_margin = round(total_inc - total_exp, 2)
            pct_fixed = (total_exp / total_inc * 100.0) if total_inc > 0 else 0.0
            st.markdown("---")
            k1, k2, k3 = st.columns(3)
            k1.metric("Ingresos Fijos", f"{total_inc:,.2f} €")
            k2.metric("Compromisos Fijos", f"{total_exp:,.2f} €", f"{pct_fixed:.1f} % de ingresos" if total_inc > 0 else None)
            k3.metric("Margen Libre Variable", f"{free_margin:,.2f} €")

    # ------------------------------------------------------------------
    # PASO 4: FONDO DE EMERGENCIA Y CONFIRMACIÓN
    # ------------------------------------------------------------------
    elif step == 4:
        st.markdown("#### 🛡️ Tu Fondo de Emergencia (Colchón de Seguridad)")
        st.caption(
            "Por regla constitucional (Principio 8), se recomienda cubrir al menos 3 meses de tus "
            "Necesidades Básicas antes de asumir inversiones de riesgo."
        )
        c_ef1, c_ef2 = st.columns(2)
        with c_ef1:
            draft["emergency_fund_balance"] = st.number_input(
                "Saldo real que ya tienes apartado hoy (€)",
                min_value=0.0,
                value=float(draft.get("emergency_fund_balance", 0.0)),
                step=100.0,
                key="ob_ef_balance_input",
            )
        with c_ef2:
            draft["emergency_fund_target_months"] = st.number_input(
                "Meses objetivo de cobertura (mínimo 3)",
                min_value=3,
                max_value=24,
                value=max(3, int(draft.get("emergency_fund_target_months", 3))),
                step=1,
                key="ob_ef_months_input",
            )

        needs_sum = round(
            sum(
                float(i["amount"] or 0.0)
                for i in draft["expense_items"]
                if i.get("is_active", True) and sub_by_id.get(int(i["subcategory_id"]), {}).get("block") == "NEEDS"
            ),
            2,
        )
        ef_target_preview = round(needs_sum * draft["emergency_fund_target_months"], 2)
        if needs_sum > 0:
            cov_months = draft["emergency_fund_balance"] / needs_sum
            st.info(
                f"🎯 Con **{needs_sum:,.2f} €/mes** en Necesidades Fijas, tu objetivo de "
                f"**{draft['emergency_fund_target_months']} meses** equivale a **{ef_target_preview:,.2f} €** "
                f"(cobertura actual estimada: **{cov_months:.1f} meses**)."
            )

        draft["apply_to_current_cycle"] = st.checkbox(
            f"Aplicar esta nómina y gastos fijos también al ciclo actual en curso ({draft['current_month_key']})",
            value=bool(draft.get("apply_to_current_cycle", True)),
            key="ob_apply_current_chk",
            help="Nunca modifica meses pasados cerrados. Si lo desmarcas, solo actualizará tu plantilla para ciclos futuros.",
        )

    # ------------------------------------------------------------------
    # BARRA DE NAVEGACIÓN DEL ASISTENTE
    # ------------------------------------------------------------------
    st.markdown("<hr style='margin: 14px 0;'>", unsafe_allow_html=True)
    nav1, nav2, nav3 = st.columns([1.4, 1.3, 1.5])
    with nav1:
        if st.button("Configurar más tarde", key="ob_btn_dismiss", width="stretch"):
            st.session_state["onboarding_wizard_dismissed"] = True
            st.session_state["open_onboarding_wizard_requested"] = False
            st.session_state.pop("onboarding_wizard_draft", None)
            st.rerun()
    with nav2:
        if step > 1 and st.button("◀ Anterior", key="ob_btn_prev", width="stretch"):
            draft["step"] = step - 1
            st.rerun(scope="fragment")
    with nav3:
        if step < 4:
            if st.button("Siguiente ▶", key="ob_btn_next", type="primary", width="stretch"):
                draft["step"] = step + 1
                st.rerun(scope="fragment")
        else:
            if st.button("💾 Guardar Configuración", key="ob_btn_save", type="primary", width="stretch"):
                payload_items: List[Dict[str, Any]] = []
                for entry in draft["income_items"] + draft["expense_items"]:
                    clean_name = str(entry.get("name") or "").strip()
                    amt = round(float(entry.get("amount") or 0.0), 2)
                    if not clean_name and amt <= 0.0:
                        continue
                    if not clean_name:
                        sub_info = sub_by_id.get(int(entry.get("subcategory_id") or 0))
                        clean_name = sub_info["name"] if sub_info else "Partida fija"
                    payload_items.append(
                        {
                            "id": entry.get("id"),
                            "name": clean_name,
                            "subcategory_id": int(entry["subcategory_id"]),
                            "amount": amt,
                            "charge_day": entry.get("charge_day"),
                            "is_active": bool(entry.get("is_active", True)),
                        }
                    )

                ok, msg, resp_data = api_client.apply_onboarding_setup(
                    cycle_start_day=int(draft["cycle_start_day"]),
                    items=payload_items,
                    emergency_fund_balance=float(draft["emergency_fund_balance"]),
                    emergency_fund_target_months=int(draft["emergency_fund_target_months"]),
                    apply_to_current_cycle=bool(draft["apply_to_current_cycle"]),
                )
                if ok:
                    st.session_state["onboarding_wizard_dismissed"] = True
                    st.session_state["open_onboarding_wizard_requested"] = False
                    st.session_state.pop("onboarding_wizard_draft", None)
                    st.session_state.pop("personal_active_month_idx", None)
                    st.session_state["_sync_sidebar_year_from_cycle"] = True
                    st.cache_data.clear()
                    cycle_msg = (resp_data or {}).get("cycle_message")
                    st.toast(f"{msg}" + (f" {cycle_msg}" if cycle_msg else ""), icon="🧭")
                    st.rerun()
                else:
                    st.error(f"❌ {msg}")


def _handle_wizard_dismiss() -> None:
    st.session_state["onboarding_wizard_dismissed"] = True
    st.session_state["open_onboarding_wizard_requested"] = False
    st.session_state.pop("onboarding_wizard_draft", None)


@st.dialog("🧭 Asistente de Configuración Inicial", width="large", on_dismiss=_handle_wizard_dismiss)
def _open_onboarding_dialog(
    status_data: Dict[str, Any],
    categorias: List[Dict[str, Any]],
    todas_subcats: List[Dict[str, Any]],
) -> None:
    _render_wizard_body(status_data, categorias, todas_subcats)


def maybe_open_onboarding_wizard(
    categorias: List[Dict[str, Any]],
    todas_subcats: List[Dict[str, Any]],
) -> None:
    """Abre el Asistente de 4 pasos automáticamente en BD vacía o bajo petición manual del usuario."""
    manual_req = bool(st.session_state.get("open_onboarding_wizard_requested", False))
    dismissed = bool(st.session_state.get("onboarding_wizard_dismissed", False))
    if not manual_req and dismissed:
        return

    status_data = api_client.get_onboarding_status()
    if not status_data:
        return

    if manual_req or bool(status_data.get("is_onboarding_pending", False)):
        st.session_state["open_onboarding_wizard_requested"] = False
        _open_onboarding_dialog(status_data, categorias, todas_subcats)


def render_fixed_commitments_view(
    categorias: List[Dict[str, Any]],
    todas_subcats: List[Dict[str, Any]],
    colores_cabecera: Dict[str, str],
) -> None:
    """Renderiza la 4ª pestaña principal '💼 Nómina y Fijos' (Plantilla Mensual por ítem)."""
    head_c1, head_c2 = st.columns([3.2, 1.4])
    with head_c1:
        st.header("💼 Nómina y Gastos Fijos Mensuales")
        st.caption(
            "Gestiona tu lista de ingresos y pagos fijos automáticos de todos los meses. "
            "Se aplican solos el Día 1 de cada ciclo y nunca alteran ciclos pasados cerrados."
        )
    with head_c2:
        st.markdown("<div style='margin-top: 22px;'></div>", unsafe_allow_html=True)
        if st.button("🧭 Asistente Guiado", key="btn_open_wizard_from_fixed_tab", width="stretch", type="primary"):
            request_open_onboarding_wizard()
            st.rerun()

    data = api_client.get_fixed_commitment_templates()
    if not data:
        st.warning("No se pudo cargar la plantilla de compromisos fijos desde el backend.")
        return

    current_ym = str(data.get("current_month_key") or date.today().strftime("%Y-%m"))
    tot_inc = float(data.get("total_income", 0.0) or 0.0)
    tot_nec = float(data.get("total_needs", 0.0) or 0.0)
    tot_des = float(data.get("total_wants", 0.0) or 0.0)
    tot_aho = float(data.get("total_savings", 0.0) or 0.0)
    free_margin = float(data.get("free_variable_margin", 0.0) or 0.0)
    items: List[Dict[str, Any]] = list(data.get("items") or [])

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Ingresos Fijos", f"{tot_inc:,.2f} €/mes")
    k2.metric("Gastos Fijos (Nec. + Des.)", f"{(tot_nec + tot_des):,.2f} €/mes")
    k3.metric("Ahorro Fijo (Huchas)", f"{tot_aho:,.2f} €/mes")
    k4.metric("Margen Libre Variable", f"{free_margin:,.2f} €/mes")

    st.markdown("<br>", unsafe_allow_html=True)

    income_subs, expense_subs, _ = _build_subcategory_catalog(categorias, todas_subcats)
    all_subs = income_subs + expense_subs
    all_sub_ids = [s["id"] for s in all_subs]
    all_sub_labels = {s["id"]: s["label"] for s in all_subs}
    day_opts = _day_options_list()

    with st.expander("➕ Añadir Nueva Partida Fija Mensual", expanded=(len(items) == 0)):
        if not all_sub_ids:
            st.info("No hay subcategorías disponibles.")
        else:
            with st.form("form_add_fixed_commitment_tpl", clear_on_submit=True):
                fc1, fc2, fc3, fc4 = st.columns([2.0, 2.4, 1.2, 1.4])
                with fc1:
                    new_name = st.text_input("Nombre de la partida", placeholder="Ej: Alquiler, Luz, Netflix, Nómina...")
                with fc2:
                    new_sub_id = st.selectbox(
                        "Bloque · Subcategoría",
                        options=all_sub_ids,
                        format_func=lambda sid: all_sub_labels.get(sid, str(sid)),
                    )
                with fc3:
                    new_amt = st.number_input("Importe (€/mes)", min_value=0.0, value=0.0, step=10.0)
                with fc4:
                    new_day = st.selectbox(
                        "Día habitual (opc.)",
                        options=day_opts,
                        format_func=_format_day_option,
                    )
                prop_curr = st.checkbox(
                    f"Aplicar también al ciclo actual en curso ({current_ym})",
                    value=True,
                    help="Desmárcalo si quieres que entre en vigor únicamente a partir del próximo ciclo.",
                )
                if st.form_submit_button("💾 Guardar Partida Fija", width="stretch", type="primary"):
                    if not new_name.strip():
                        st.warning("Introduce un nombre para la partida fija.")
                    elif new_sub_id is None:
                        st.warning("Selecciona una subcategoría válida.")
                    else:
                        ok, msg, _ = api_client.create_fixed_commitment_template(
                            name=new_name.strip(),
                            subcategory_id=new_sub_id,
                            amount=new_amt,
                            charge_day=new_day,
                            is_active=True,
                            propagate_to_current_cycle=prop_curr,
                        )
                        if ok:
                            st.toast(msg, icon="✅")
                            st.rerun()
                        else:
                            st.error(f"❌ {msg}")

    if not items:
        st.info(
            "Todavía no tienes ninguna partida fija mensual configurada. "
            "Usa el botón **🧭 Asistente Guiado** arriba o añade tu primera partida."
        )
        return

    for block_key, block_title, fallback_color in _BLOCK_ORDER:
        block_items = [it for it in items if it.get("block") == block_key]
        if not block_items:
            continue
        h_color = colores_cabecera.get(block_title, fallback_color)
        active_sum = sum(float(it.get("amount") or 0.0) for it in block_items if it.get("is_active", True))
        st.markdown(
            f"""<div style="border-left: 6px solid {h_color}; padding-left: 12px; margin-top: 20px; margin-bottom: 10px;">
<h4 style="margin: 0; color: inherit; font-family: 'Inter', sans-serif;">{block_title} <span style="font-size: 0.85em; opacity: 0.8;">({active_sum:,.2f} €/mes activos)</span></h4>
</div>""",
            unsafe_allow_html=True,
        )

        for it in block_items:
            tpl_id = int(it["id"])
            is_active = bool(it.get("is_active", True))
            c_day = it.get("charge_day")
            amt = float(it.get("amount") or 0.0)
            day_badge = f" · 📅 Día {c_day}" if c_day is not None else ""
            status_badge = "" if is_active else " &nbsp; <span style='background: rgba(245, 158, 11, 0.2); color: #f59e0b; padding: 2px 6px; border-radius: 4px; font-size: 0.75rem;'>⏸️ Pausada</span>"
            opacity_style = "" if is_active else "opacity: 0.6;"

            row_c1, row_c2, row_c3, row_c4, row_c5 = st.columns([3.4, 1.3, 0.45, 0.45, 0.45])
            with row_c1:
                st.markdown(
                    f"<div style='{opacity_style}'><strong>{it['name']}</strong>{status_badge}<br>"
                    f"<span style='font-size: 0.82rem; opacity: 0.75;'>{it.get('subcategory_name', '')}{day_badge}</span></div>",
                    unsafe_allow_html=True,
                )
            with row_c2:
                st.markdown(
                    f"<div style='text-align: right; font-weight: 700; padding-top: 6px; {opacity_style}'>{amt:,.2f} €</div>",
                    unsafe_allow_html=True,
                )
            with row_c3:
                with st.popover("✏️", help="Editar partida fija"):
                    ed_name = st.text_input("Nombre", value=str(it["name"]), key=f"ed_fc_name_{tpl_id}")
                    cur_sub_id = int(it["subcategory_id"])
                    sub_idx = all_sub_ids.index(cur_sub_id) if cur_sub_id in all_sub_ids else 0
                    ed_sub = st.selectbox(
                        "Bloque · Subcategoría",
                        options=all_sub_ids,
                        index=sub_idx,
                        format_func=lambda sid: all_sub_labels.get(sid, str(sid)),
                        key=f"ed_fc_sub_{tpl_id}",
                    )
                    ed_amt = st.number_input(
                        "Importe (€/mes)",
                        min_value=0.0,
                        value=amt,
                        step=10.0,
                        key=f"ed_fc_amt_{tpl_id}",
                    )
                    d_idx = day_opts.index(c_day) if c_day in day_opts else 0
                    ed_day = st.selectbox(
                        "Día habitual (opc.)",
                        options=day_opts,
                        index=d_idx,
                        format_func=_format_day_option,
                        key=f"ed_fc_day_{tpl_id}",
                    )
                    ed_prop = st.checkbox(
                        f"Aplicar también al ciclo actual ({current_ym})",
                        value=True,
                        key=f"ed_fc_prop_{tpl_id}",
                    )
                    if st.button("Guardar cambios", key=f"btn_save_fc_{tpl_id}", type="primary", width="stretch"):
                        ok, msg, _ = api_client.update_fixed_commitment_template(
                            template_id=tpl_id,
                            name=ed_name.strip(),
                            subcategory_id=ed_sub if ed_sub is not None else cur_sub_id,
                            amount=ed_amt,
                            charge_day=ed_day,
                            clear_charge_day=(ed_day is None),
                            propagate_to_current_cycle=ed_prop,
                        )
                        if ok:
                            st.toast(msg, icon="✏️")
                            st.rerun()
                        else:
                            st.error(msg)
            with row_c4:
                toggle_icon = "⏸️" if is_active else "▶️"
                toggle_help = "Pausar partida (deja de aplicarse en nuevos ciclos)" if is_active else "Reactivar partida"
                if st.button(toggle_icon, key=f"btn_toggle_fc_{tpl_id}", help=toggle_help):
                    ok, msg, _ = api_client.update_fixed_commitment_template(
                        template_id=tpl_id,
                        is_active=(not is_active),
                        propagate_to_current_cycle=True,
                    )
                    if ok:
                        st.toast("Partida pausada." if is_active else "Partida reactivada.", icon=toggle_icon)
                        st.rerun()
                    else:
                        st.error(msg)
            with row_c5:
                with st.popover("🗑️", help="Eliminar partida fija"):
                    st.markdown(f"¿Eliminar **{it['name']}** ({amt:,.2f} €/mes)?")
                    st.caption("Los meses pasados conservarán su histórico intacto.")
                    del_prop = st.checkbox(
                        f"Retirar también del ciclo actual ({current_ym})",
                        value=True,
                        key=f"del_fc_prop_{tpl_id}",
                    )
                    if st.button("Confirmar", key=f"btn_del_fc_{tpl_id}", type="primary", width="stretch"):
                        ok, msg = api_client.delete_fixed_commitment_template(
                            template_id=tpl_id,
                            propagate_to_current_cycle=del_prop,
                        )
                        if ok:
                            st.toast(msg, icon="🗑️")
                            st.rerun()
                        else:
                            st.error(msg)


def render_monthly_fixed_commitments_section(
    mes_key: str,
    nombre_mes: str,
    colores_cabecera: Dict[str, str],
) -> None:
    """Renderiza el bloque compacto '📌 Nómina y Fijos de {Mes}' dentro de Gestión Mensual (PC)."""
    with st.expander(f"📌 Nómina y Fijos de {nombre_mes}", expanded=False):
        st.caption(
            f"Ajusta el importe de cualquier recibo fijo solo para {nombre_mes} (por ejemplo, si la luz vino más cara). "
            "Para cambios permanentes entra en **💼 Nómina y Fijos**; para pagos o ingresos puntuales de un solo día, "
            "regístralos como **Transacción**."
        )
        m_data = api_client.get_monthly_fixed_commitments(mes_key)
        if not m_data:
            st.warning("No se pudo cargar el desglose de fijos de este ciclo.")
            return

        if m_data.get("is_future_uninitialized"):
            st.info(
                f"{nombre_mes} es un ciclo futuro aún no iniciado: tus partidas activas de **💼 Nómina y Fijos** "
                "se materializarán automáticamente al llegar el Día 1 de este ciclo."
            )
            return

        m_items: List[Dict[str, Any]] = list(m_data.get("items") or [])
        if not m_items:
            st.info(
                f"No hay compromisos fijos materializados en {nombre_mes}. "
                "Configura tu plantilla en la pestaña **💼 Nómina y Fijos** o abre el **🧭 Asistente Guiado**."
            )
            return

        for block_key, block_title, fallback_color in _BLOCK_ORDER:
            b_items = [it for it in m_items if it.get("block") == block_key]
            if not b_items:
                continue
            h_color = colores_cabecera.get(block_title, fallback_color)
            b_sum = sum(float(it.get("amount") or 0.0) for it in b_items)
            st.markdown(
                f"<div style='border-left: 4px solid {h_color}; padding-left: 8px; margin-top: 12px; margin-bottom: 6px;'>"
                f"<strong>{block_title}</strong> <span style='opacity: 0.75; font-size: 0.85em;'>({b_sum:,.2f} €)</span></div>",
                unsafe_allow_html=True,
            )
            for it in b_items:
                item_id = int(it["id"])
                amt = float(it.get("amount") or 0.0)
                tpl_amt = it.get("template_amount")
                is_mod = bool(it.get("is_modified_from_template", False))
                due_es = _format_iso_es(it.get("due_date"))
                due_txt = f" · 📅 {due_es}" if due_es else ""
                mod_badge = (
                    f" &nbsp; <span style='background: rgba(59, 130, 246, 0.2); color: #60a5fa; padding: 1px 6px; border-radius: 4px; font-size: 0.72rem;'>✏️ Ajustado (plantilla: {float(tpl_amt):,.2f} €)</span>"
                    if is_mod and tpl_amt is not None
                    else (" &nbsp; <span style='background: rgba(59, 130, 246, 0.2); color: #60a5fa; padding: 1px 6px; border-radius: 4px; font-size: 0.72rem;'>✏️ Ajustado</span>" if is_mod else "")
                )

                mc1, mc2, mc3, mc4 = st.columns([3.3, 1.3, 0.6, 0.6])
                with mc1:
                    st.markdown(
                        f"**{it['name']}**{mod_badge}<br>"
                        f"<span style='font-size: 0.8rem; opacity: 0.75;'>{it.get('subcategory_name', '')}{due_txt}</span>",
                        unsafe_allow_html=True,
                    )
                with mc2:
                    st.markdown(
                        f"<div style='text-align: right; font-weight: 700; padding-top: 6px;'>{amt:,.2f} €</div>",
                        unsafe_allow_html=True,
                    )
                with mc3:
                    with st.popover("✏️", help=f"Ajustar importe solo en {nombre_mes}"):
                        st.markdown(f"**{it['name']}** ({nombre_mes})")
                        new_m_amt = st.number_input(
                            "Importe para este ciclo (€)",
                            min_value=0.0,
                            value=amt,
                            step=5.0,
                            key=f"m_fc_amt_{mes_key}_{item_id}",
                        )
                        if st.button("Guardar importe", key=f"btn_save_m_fc_{mes_key}_{item_id}", type="primary", width="stretch"):
                            ok, msg, _ = api_client.update_monthly_fixed_commitment_amount(item_id, new_m_amt)
                            if ok:
                                st.toast(msg, icon="✏️")
                                st.rerun()
                            else:
                                st.error(msg)
                with mc4:
                    if is_mod and it.get("template_id") is not None:
                        if st.button(
                            "↩️",
                            key=f"btn_rst_m_fc_{mes_key}_{item_id}",
                            help="Restablecer al importe de la plantilla mensual",
                            width="stretch",
                        ):
                            ok, msg, _ = api_client.reset_monthly_fixed_commitment(item_id)
                            if ok:
                                st.toast(msg, icon="↩️")
                                st.rerun()
                            else:
                                st.error(msg)
