"""Cliente HTTP para finanzas personales, presupuestos, salvaguarda y pautas."""

from typing import Any, Dict, List, Optional, Tuple

import requests
import streamlit as st

from frontend.api import http

_CATEGORY_KEY_PAIRS = (("name", "nombre"), ("type", "tipo"))
_SUBCATEGORY_KEY_PAIRS = (("name", "nombre"), ("category_id", "categoria_id"))
_BUDGET_KEY_PAIRS = (("month", "mes"), ("amount", "cantidad"), ("subcategory_id", "subcategoria_id"))
_TX_KEY_PAIRS = (
    ("date", "fecha"),
    ("amount", "cantidad"),
    ("description", "concepto"),
    ("subcategory_id", "subcategoria_id"),
)


@st.cache_data(ttl=600, show_spinner=False)
def get_categorias() -> List[Dict[str, Any]]:
    """Obtiene el listado de categorías, normalizando claves en la frontera."""
    raw = http.request("GET", "/categories/", default=[], log_context="get_categorias")
    for cat in raw:
        http.normalize_bidirectional(cat, _CATEGORY_KEY_PAIRS)
        for sub in cat.get("subcategories", []):
            http.normalize_bidirectional(sub, _SUBCATEGORY_KEY_PAIRS)
    return raw


@st.cache_data(ttl=600, show_spinner=False)
def get_subcategorias(categoria_id: Optional[int] = None) -> List[Dict[str, Any]]:
    """Obtiene subcategorías, normalizando claves en la frontera."""
    params = {"category_id": categoria_id} if categoria_id else None
    raw = http.request("GET", "/categories/subcategories/", params=params, default=[], log_context="get_subcategorias")
    for sub in raw:
        http.normalize_bidirectional(sub, _SUBCATEGORY_KEY_PAIRS)
    return raw


def create_subcategory(category_id: int, name: str) -> Optional[Dict[str, Any]]:
    """Crea una subcategoría personal e invalida cachés de categorías y resumen anual."""
    cleaned_name = name.strip() if name else ""
    if not cleaned_name:
        http.logger.warning("Intento de crear subcategoría personal con nombre vacío")
        return None

    res = http.request(
        "POST",
        "/categories/subcategories/",
        json={"category_id": category_id, "name": cleaned_name},
        expected_statuses=(200, 201),
        default=None,
        log_context="create_subcategory",
    )
    if res is not None:
        http.clear_cache_hook("clear_categories_cache")
        http.clear_cache_hook("clear_annual_cache")
        http.logger.info("Subcategoría personal '%s' creada con éxito", cleaned_name)
    return res


def update_subcategory(subcategory_id: int, name: str) -> Optional[Dict[str, Any]]:
    """Actualiza el nombre de una subcategoría personal e invalida cachés."""
    cleaned_name = name.strip() if name else ""
    if not cleaned_name:
        http.logger.warning("Intento de actualizar subcategoría %s con nombre vacío", subcategory_id)
        return None

    res = http.request(
        "PUT",
        f"/categories/subcategories/{subcategory_id}",
        json={"name": cleaned_name},
        default=None,
        log_context=f"update_subcategory({subcategory_id})",
    )
    if res is not None:
        http.clear_cache_hook("clear_categories_cache")
        http.clear_cache_hook("clear_annual_cache")
        http.logger.info("Subcategoría personal %s renombrada a '%s'", subcategory_id, cleaned_name)
    return res


def get_subcategory_usage(subcategory_id: int) -> Optional[Dict[str, Any]]:
    """Consulta la auditoría contable de uso de una subcategoría personal."""
    return http.request(
        "GET",
        f"/categories/subcategories/{subcategory_id}/usage",
        default=None,
        log_context=f"get_subcategory_usage({subcategory_id})",
    )


def delete_subcategory(subcategory_id: int) -> Tuple[bool, str]:
    """Elimina físicamente una subcategoría personal si no tiene histórico contable."""
    url = f"{http.API_URL}/categories/subcategories/{subcategory_id}"
    try:
        response = http._session.delete(url, timeout=10)
        if response.status_code == 200:
            http.clear_cache_hook("clear_categories_cache")
            http.clear_cache_hook("clear_annual_cache")
            http.logger.info("Subcategoría personal %s eliminada con éxito", subcategory_id)
            return True, "Subcategoría eliminada con éxito."
        if response.status_code == 409:
            err_msg = http.safe_error_detail(
                response, "La subcategoría contiene registros vinculados y no puede eliminarse."
            )
            http.logger.warning("Borrado bloqueado por dependencias en subcategoría %s: %s", subcategory_id, err_msg)
            return False, err_msg
        err_msg = http.safe_error_detail(response)
        http.logger.warning("Error al eliminar subcategoría %s (%s): %s", subcategory_id, response.status_code, err_msg)
        return False, f"Error del servidor ({response.status_code}): {err_msg}"
    except requests.exceptions.RequestException as exc:
        http.logger.error("Error de red en delete_subcategory en %s: %s", url, exc)
        return False, f"Error de red o conexión: {exc}"
    except Exception as exc:
        http.logger.error("Error inesperado en delete_subcategory(): %s", exc)
        return False, f"Error inesperado: {exc}"


def get_presupuestos(mes: str) -> List[Dict[str, Any]]:
    """Obtiene presupuestos de un mes, normalizando claves en la frontera."""
    raw = http.request("GET", f"/budgets/{mes}", default=[], log_context=f"get_presupuestos({mes})")
    for p in raw:
        http.normalize_bidirectional(p, _BUDGET_KEY_PAIRS)
    return raw


def create_presupuesto(mes: str, subcategoria_id: int, cantidad: float) -> Optional[Dict[str, Any]]:
    """Crea o actualiza una asignación presupuestaria individual."""
    res = http.request(
        "POST",
        "/budgets/",
        json={"month": mes, "subcategory_id": subcategoria_id, "amount": float(cantidad or 0.0)},
        expected_statuses=(200, 201),
        default=None,
        log_context="create_presupuesto",
    )
    if res is not None:
        http.clear_cache_hook("clear_annual_cache")
        if isinstance(res, dict):
            http.normalize_bidirectional(res, _BUDGET_KEY_PAIRS)
    return res


def get_transacciones(mes: Optional[str] = None) -> List[Dict[str, Any]]:
    """Obtiene transacciones de un mes, normalizando claves en la frontera."""
    params = {"month": mes} if mes else None
    raw = http.request("GET", "/transactions/", params=params, default=[], log_context="get_transacciones")
    for tx in raw:
        http.normalize_bidirectional(tx, _TX_KEY_PAIRS)
    return raw


@st.cache_data(ttl=120, show_spinner=False)
def get_annual_summary_data(year: int) -> Dict[int, Dict[str, Any]]:
    """Recolecta y cachea los presupuestos y transacciones de los 12 meses del año."""
    import sys

    facade = sys.modules.get("frontend.api_client") or sys.modules.get("api_client")
    fetch_budgets = getattr(facade, "get_presupuestos", get_presupuestos) if facade else get_presupuestos
    fetch_txs = getattr(facade, "get_transacciones", get_transacciones) if facade else get_transacciones

    annual_data: Dict[int, Dict[str, Any]] = {}
    for m in range(1, 13):
        mes_key = f"{year}-{m:02d}"
        annual_data[m] = {
            "presupuestos": fetch_budgets(mes_key) or [],
            "transacciones": fetch_txs(mes_key) or [],
        }
    return annual_data


def create_transaccion(
    fecha: Any,
    subcategoria_id: int,
    cantidad: float,
    concepto: str,
    is_reimbursable: bool = False,
    reimburses_transaction_id: Optional[int] = None,
    tags: Optional[List[str]] = None,
) -> Optional[Dict[str, Any]]:
    """Registra una nueva transacción personal (o reembolso vinculado) e invalida la caché anual."""
    payload: Dict[str, Any] = {
        "date": fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha),
        "subcategory_id": subcategoria_id,
        "amount": cantidad,
        "description": concepto,
    }
    if is_reimbursable:
        payload["is_reimbursable"] = True
    if reimburses_transaction_id is not None:
        payload["reimburses_transaction_id"] = reimburses_transaction_id
    if tags:
        payload["tags"] = list(tags)

    res = http.request(
        "POST",
        "/transactions/",
        json=payload,
        default=None,
        log_context="create_transaccion",
    )
    if isinstance(res, dict):
        http.clear_cache_hook("clear_annual_cache")
        http.normalize_bidirectional(res, _TX_KEY_PAIRS)
    return res


def update_transaccion(
    transaction_id: int,
    fecha: Any = None,
    subcategoria_id: Optional[int] = None,
    cantidad: Optional[float] = None,
    concepto: Optional[str] = None,
    is_reimbursable: Optional[bool] = None,
    tags: Optional[List[str]] = None,
) -> Tuple[bool, str]:
    """Actualiza una transacción personal existente (PUT /transactions/{id}) propagando errores HTTP 400."""
    payload: Dict[str, Any] = {}
    if fecha is not None:
        payload["date"] = fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha)
    if subcategoria_id is not None:
        payload["subcategory_id"] = subcategoria_id
    if cantidad is not None:
        payload["amount"] = float(cantidad)
    if concepto is not None:
        payload["description"] = concepto
    if is_reimbursable is not None:
        payload["is_reimbursable"] = is_reimbursable
    if tags is not None:
        payload["tags"] = list(tags)

    resp = http.request(
        "PUT",
        f"/transactions/{transaction_id}",
        json=payload,
        raw_response=True,
        default=None,
        log_context=f"update_transaccion({transaction_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend."
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        return True, "Transacción actualizada correctamente."
    return False, http.safe_error_detail(resp, "No se pudo actualizar la transacción.")


def create_reembolso_vinculado(
    fecha: Any,
    subcategoria_id: int,
    cantidad: float,
    concepto: str,
    reimburses_transaction_id: int,
) -> Tuple[bool, str]:
    """Registra un reembolso/Bizum vinculado devolviendo (ok, mensaje) con detalle HTTP 400 si falla."""
    resp = http.request(
        "POST",
        "/transactions/",
        json={
            "date": fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha),
            "subcategory_id": subcategoria_id,
            "amount": float(cantidad),
            "description": concepto,
            "reimburses_transaction_id": reimburses_transaction_id,
        },
        raw_response=True,
        default=None,
        log_context=f"create_reembolso_vinculado({reimburses_transaction_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend."
    if resp.status_code in (200, 201):
        http.clear_cache_hook("clear_annual_cache")
        return True, "Reembolso vinculado correctamente."
    detail = http.safe_error_detail(resp, "No se pudo vincular el reembolso.")
    return False, detail


def delete_transaction_detailed(transaction_id: int) -> Tuple[bool, str]:
    """Elimina una transacción en el backend retornando (ok, mensaje) con detalle HTTP 400."""
    resp = http.request(
        "DELETE",
        f"/transactions/{transaction_id}",
        raw_response=True,
        default=None,
        log_context=f"delete_transaction({transaction_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend."
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        http.logger.info("Transacción %s eliminada exitosamente en el backend", transaction_id)
        return True, "Transacción eliminada correctamente."
    return False, http.safe_error_detail(resp, "Error al intentar eliminar la transacción.")


def delete_transaction(transaction_id: int) -> bool:
    """Elimina una transacción por su identificador en el backend."""
    res = http.request(
        "DELETE",
        f"/transactions/{transaction_id}",
        default=None,
        log_context=f"delete_transaction({transaction_id})",
    )
    if res is not None:
        http.clear_cache_hook("clear_annual_cache")
        http.logger.info("Transacción %s eliminada exitosamente en el backend", transaction_id)
        return True
    return False


def toggle_transaction_reimbursable(transaction_id: int, is_reimbursable: bool) -> Tuple[bool, str]:
    """Marca o desmarca una transacción de gasto existente como compartida (🤝 Compartido)."""
    resp = http.request(
        "PATCH",
        f"/transactions/{transaction_id}/reimbursable",
        json={"is_reimbursable": is_reimbursable},
        raw_response=True,
        default=None,
        log_context=f"toggle_transaction_reimbursable({transaction_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend."
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        msg = (
            "Gasto marcado como 🤝 Compartido."
            if is_reimbursable
            else "Gasto desmarcado como compartido."
        )
        return True, msg
    return False, http.safe_error_detail(resp, "No se pudo actualizar el estado compartido del gasto.")


def save_presupuestos_bulk(
    presupuestos_list: List[Dict[str, Any]],
    mark_custom_full: bool = False,
    propagate_base_diff_to_current: bool = False,
) -> Any:
    """Guarda presupuestos en bloque e invalida la caché anual."""
    payload = []
    for p in presupuestos_list:
        m = p.get("month") or p.get("mes")
        s = p.get("subcategory_id") if p.get("subcategory_id") is not None else p.get("subcategoria_id")
        a = p.get("amount") if p.get("amount") is not None else p.get("cantidad", 0.0)
        payload.append({"month": m, "subcategory_id": s, "amount": a})

    params: Dict[str, Any] = {}
    if mark_custom_full:
        params["mark_custom_full"] = "true"
    if propagate_base_diff_to_current:
        params["propagate_base_diff_to_current"] = "true"

    res = http.request(
        "POST",
        "/budgets/bulk",
        params=params or None,
        json=payload,
        default=None,
        log_context="save_presupuestos_bulk",
    )
    if res is not None:
        http.clear_cache_hook("clear_annual_cache")
        if isinstance(res, list):
            for item in res:
                http.normalize_bidirectional(item, _BUDGET_KEY_PAIRS)
    return res


def get_safety_status(mes: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Consulta el estado del fondo de emergencia sin invalidar cachés de mercado."""
    params = {"mes": mes} if mes else None
    return http.request("GET", "/advisor/safety-status", params=params, default=None, log_context="get_safety_status")


def update_emergency_fund_config(
    target_months: Optional[int] = None,
    current_balance: Optional[float] = None,
    mes: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Actualiza la configuración del fondo de emergencia."""
    params = {"mes": mes} if mes else None
    data: Dict[str, Any] = {}
    if target_months is not None:
        data["target_months"] = target_months
    if current_balance is not None:
        data["current_balance"] = current_balance
    return http.request(
        "POST",
        "/advisor/emergency-fund/config",
        params=params,
        json=data,
        default=None,
        log_context="update_emergency_fund_config",
    )


def get_monthly_guidelines(
    month_key: str,
    month_name: str,
    real_income: float,
    budget_income: float,
    real_needs: float,
    real_wants: float,
    real_savings: float,
    safety_status: Any = None,
) -> Optional[Dict[str, Any]]:
    """Solicita al backend la evaluación determinista de pautas mensuales."""
    return http.request(
        "POST",
        "/guidelines/monthly",
        json={
            "month_key": month_key,
            "month_name": month_name,
            "real_income": float(real_income or 0.0),
            "budget_income": float(budget_income or 0.0),
            "real_needs": float(real_needs or 0.0),
            "real_wants": float(real_wants or 0.0),
            "real_savings": float(real_savings or 0.0),
            "safety_status": safety_status,
        },
        default=None,
        log_context="get_monthly_guidelines",
    )


def get_annual_guidelines(metrics: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Solicita al backend el diagnóstico estructural y pautas anuales consolidadas."""
    return http.request(
        "POST",
        "/guidelines/annual",
        json={"metrics": metrics},
        default=None,
        log_context="get_annual_guidelines",
    )


def apply_guideline_strategy(payload: dict) -> Optional[Dict[str, Any]]:
    """Ejecuta una estrategia de asignación de capital e invalida la caché anual."""
    res = http.request(
        "POST",
        "/guidelines/apply-strategy",
        json=payload,
        default=None,
        log_context="apply_guideline_strategy",
    )
    if res is not None:
        http.clear_cache_hook("clear_annual_cache")
    return res


def sweep_month_surplus(
    month_key: str,
    amount: float,
    target_subcategory_id: Optional[int] = None,
    mode: str = "DEFAULT_SAVINGS",
    allocations: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """Ejecuta el barrido de fin de mes (100 %, proporcional o reparto % multi-hucha) e invalida la caché anual."""
    payload: Dict[str, Any] = {
        "month_key": month_key,
        "amount": float(amount or 0.0),
        "target_subcategory_id": target_subcategory_id,
        "mode": mode,
    }
    if allocations:
        payload["allocations"] = allocations
    response = http.request(
        "POST",
        "/guidelines/sweep",
        json=payload,
        raw_response=True,
        default=None,
        log_context="sweep_month_surplus",
    )
    if response is None:
        return None
    status_code = getattr(response, "status_code", None)
    if status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        return response.json()
    if status_code == 400:
        return {"success": False, "detail": http.safe_error_detail(response, "Barrido rechazado por validación.")}
    return None


def get_monthly_target_adjustments(mes: str) -> Dict[str, Any]:
    """Obtiene los ajustes compensatorios activos aplicados a los topes 50/30/20 de un mes."""
    return http.request(
        "GET",
        f"/guidelines/target-adjustments/{mes}",
        default={"month": mes, "wants_adjustment": 0.0, "items": []},
        log_context=f"get_monthly_target_adjustments({mes})",
    )


def delete_monthly_target_adjustment(adjustment_id: int) -> bool:
    """Revierte un ajuste compensatorio programado e invalida la caché anual."""
    res = http.request(
        "DELETE",
        f"/guidelines/target-adjustments/{adjustment_id}",
        default=None,
        log_context=f"delete_monthly_target_adjustment({adjustment_id})",
    )
    if res is not None:
        http.clear_cache_hook("clear_annual_cache")
        return True
    return False


# ==============================================================================
# FONDOS Y HUCHAS PERSONALES (SPEC 018)
# ==============================================================================


def _post_personal_funds_action(
    path: str,
    payload: Dict[str, Any],
    log_context: str,
) -> Optional[Dict[str, Any]]:
    """Ejecuta una acción POST sobre /personal-funds/ propagando detalles HTTP 400."""
    response = http.request(
        "POST",
        path,
        json=payload,
        raw_response=True,
        default=None,
        log_context=log_context,
    )
    if response is None:
        return None
    if getattr(response, "status_code", None) == 200:
        http.clear_cache_hook("clear_annual_cache")
        return response.json()
    if getattr(response, "status_code", None) == 400:
        detail = http.safe_error_detail(response, "Operación rechazada por validación.")
        return {"success": False, "detail": detail}
    return None


def create_personal_fund(
    name: str,
    block: str = "SAVINGS",
    target_amount: Optional[float] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Crea una nueva hucha personal en Ahorro, Deseos o Necesidades (Spec 024)."""
    cleaned = name.strip() if name else ""
    if not cleaned:
        return False, "El nombre de la hucha no puede estar vacío.", None
    response = http.request(
        "POST",
        "/personal-funds/",
        json={"name": cleaned, "block": block, "target_amount": target_amount},
        raw_response=True,
        default=None,
        log_context="create_personal_fund",
    )
    if response is None:
        return False, "No se pudo conectar con el servidor backend.", None
    if getattr(response, "status_code", None) in (200, 201):
        http.clear_cache_hook("clear_categories_cache")
        http.clear_cache_hook("clear_annual_cache")
        return True, f"Hucha '{cleaned}' creada correctamente.", response.json()
    return False, http.safe_error_detail(response, "No se pudo crear la hucha."), None


def delete_personal_fund(subcategory_id: int) -> Tuple[bool, str]:
    """Elimina (o archiva si tuvo histórico y ya está a 0 €) una hucha personal creada por el usuario."""
    response = http.request(
        "DELETE",
        f"/personal-funds/{subcategory_id}",
        raw_response=True,
        default=None,
        log_context=f"delete_personal_fund({subcategory_id})",
    )
    if response is None:
        return False, "No se pudo conectar con el servidor backend."
    if getattr(response, "status_code", None) == 200:
        http.clear_cache_hook("clear_categories_cache")
        http.clear_cache_hook("clear_annual_cache")
        data = response.json()
        return True, data.get("message", "Hucha eliminada correctamente.")
    return False, http.safe_error_detail(response, "No se pudo eliminar la hucha.")


def get_personal_funds() -> Optional[Dict[str, Any]]:
    """Obtiene el resumen acumulado de fondos y huchas personales."""
    return http.request(
        "GET",
        "/personal-funds/",
        default=None,
        log_context="get_personal_funds",
    )


def withdraw_personal_fund(
    subcategory_id: int,
    amount: float,
    movement_date: Optional[Any] = None,
    description: str = "",
) -> Optional[Dict[str, Any]]:
    """Registra una retirada parcial de un fondo/hucha personal."""
    payload: Dict[str, Any] = {
        "amount": float(amount or 0.0),
        "description": description,
    }
    if movement_date is not None:
        payload["movement_date"] = (
            movement_date.isoformat() if hasattr(movement_date, "isoformat") else str(movement_date)
        )
    return _post_personal_funds_action(
        f"/personal-funds/{subcategory_id}/withdraw",
        payload,
        f"withdraw_personal_fund({subcategory_id})",
    )


def reset_personal_fund(
    subcategory_id: int,
    movement_date: Optional[Any] = None,
    description: str = "",
) -> Optional[Dict[str, Any]]:
    """Pone a 0,00 € un fondo/hucha personal."""
    payload: Dict[str, Any] = {"description": description}
    if movement_date is not None:
        payload["movement_date"] = (
            movement_date.isoformat() if hasattr(movement_date, "isoformat") else str(movement_date)
        )
    return _post_personal_funds_action(
        f"/personal-funds/{subcategory_id}/reset",
        payload,
        f"reset_personal_fund({subcategory_id})",
    )


def transfer_personal_funds(
    from_subcategory_id: int,
    to_subcategory_id: int,
    amount: float,
    movement_date: Optional[Any] = None,
    description: str = "",
) -> Optional[Dict[str, Any]]:
    """Traspasa saldo atómicamente entre dos fondos/huchas personales."""
    payload: Dict[str, Any] = {
        "from_subcategory_id": from_subcategory_id,
        "to_subcategory_id": to_subcategory_id,
        "amount": float(amount or 0.0),
        "description": description,
    }
    if movement_date is not None:
        payload["movement_date"] = (
            movement_date.isoformat() if hasattr(movement_date, "isoformat") else str(movement_date)
        )
    return _post_personal_funds_action(
        "/personal-funds/transfer",
        payload,
        "transfer_personal_funds",
    )


def update_personal_fund_config(
    subcategory_id: int,
    target_amount: Optional[float],
) -> Optional[Dict[str, Any]]:
    """Actualiza la meta objetivo (€) de un fondo/hucha personal."""
    return http.request(
        "PUT",
        f"/personal-funds/{subcategory_id}/config",
        json={"target_amount": target_amount},
        default=None,
        log_context=f"update_personal_fund_config({subcategory_id})",
    )


def delete_personal_fund_movement(movement_id: int) -> Tuple[bool, str]:
    """Deshace un movimiento de fondo/hucha personal."""
    response = http.request(
        "DELETE",
        f"/personal-funds/movements/{movement_id}",
        raw_response=True,
        default=None,
        log_context=f"delete_personal_fund_movement({movement_id})",
    )
    if response is None:
        return False, "No se pudo conectar con el servidor."
    status_code = getattr(response, "status_code", 0)
    if status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        return True, "Movimiento anulado correctamente."
    detail = http.safe_error_detail(response, "No se pudo anular el movimiento.")
    return False, detail


def compensate_guideline_deficit(
    month_key: str,
    action_type: str,
    amount: float = 0.0,
    target_subcategory_id: Optional[int] = None,
    target_subcategory_ids: Optional[List[int]] = None,
) -> Optional[Dict[str, Any]]:
    """Ejecuta una acción de compensación o contención presupuestaria e invalida la caché anual."""
    response = http.request(
        "POST",
        "/guidelines/compensate-deficit",
        json={
            "month_key": month_key,
            "action_type": action_type,
            "amount": float(amount or 0.0),
            "target_subcategory_id": target_subcategory_id,
            "target_subcategory_ids": target_subcategory_ids,
        },
        raw_response=True,
        default=None,
        log_context="compensate_guideline_deficit",
    )
    if response is None:
        return None
    if getattr(response, "status_code", None) == 200:
        http.clear_cache_hook("clear_annual_cache")
        return response.json()
    if getattr(response, "status_code", None) == 400:
        detail = http.safe_error_detail(response, "Validación presupuestaria rechazada.")
        return {"success": False, "detail": detail}
    return None


def revert_guideline_strategy(month_key: str, scenario_type: str = "NEEDS_SURPLUS") -> Optional[Dict[str, Any]]:
    """Revierte atómicamente una estrategia aplicada e invalida la caché anual."""
    res = http.request(
        "POST",
        "/guidelines/revert-strategy",
        json={"month_key": month_key, "scenario_type": scenario_type},
        default=None,
        log_context="revert_guideline_strategy",
    )
    if res is not None:
        http.clear_cache_hook("clear_annual_cache")
    return res


def get_financial_cycle_config() -> Optional[Dict[str, Any]]:
    """Obtiene la configuración e historial de vigencias del ciclo financiero personal."""
    return http.request(
        "GET",
        "/settings/financial-cycle",
        default=None,
        log_context="get_financial_cycle_config",
    )


def preview_financial_cycle_change(cycle_start_day: int) -> Optional[Dict[str, Any]]:
    """Calcula la vista previa determinista de cambiar el día de inicio del mes financiero."""
    return http.request(
        "GET",
        "/settings/financial-cycle/preview",
        params={"cycle_start_day": cycle_start_day},
        default=None,
        log_context=f"preview_financial_cycle_change({cycle_start_day})",
    )


def update_financial_cycle_day(cycle_start_day: int) -> Optional[Dict[str, Any]]:
    """Actualiza el día de inicio del mes financiero personal e invalida cachés relacionadas."""
    res = http.request(
        "PUT",
        "/settings/financial-cycle",
        json={"cycle_start_day": cycle_start_day},
        default=None,
        log_context=f"update_financial_cycle_day({cycle_start_day})",
    )
    if res is not None:
        http.clear_cache_hook("clear_annual_cache")
    return res


# ==============================================================================
# COMPROMISOS FIJOS MENSUALES Y ONBOARDING GUIADO (SPEC 023)
# ==============================================================================


def get_onboarding_status() -> Optional[Dict[str, Any]]:
    """Obtiene el estado de onboarding y la precarga completa del perfil personal."""
    return http.request(
        "GET",
        "/fixed-commitments/status",
        default=None,
        log_context="get_onboarding_status",
    )


def preview_onboarding_cycle_change(cycle_start_day: int) -> Optional[Dict[str, Any]]:
    """Previsualiza el efecto de cambiar el día de inicio del ciclo dentro del Asistente."""
    return http.request(
        "GET",
        "/fixed-commitments/cycle-preview",
        params={"cycle_start_day": cycle_start_day},
        default=None,
        log_context=f"preview_onboarding_cycle_change({cycle_start_day})",
    )


def apply_onboarding_setup(
    cycle_start_day: int,
    items: List[Dict[str, Any]],
    emergency_fund_balance: float,
    emergency_fund_target_months: int = 3,
    apply_to_current_cycle: bool = True,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Envía atómicamente la configuración de los 4 pasos del Asistente de Configuración Inicial."""
    resp = http.request(
        "POST",
        "/fixed-commitments/onboarding",
        json={
            "cycle_start_day": cycle_start_day,
            "items": items,
            "emergency_fund_balance": emergency_fund_balance,
            "emergency_fund_target_months": emergency_fund_target_months,
            "apply_to_current_cycle": apply_to_current_cycle,
        },
        raw_response=True,
        default=None,
        log_context="apply_onboarding_setup",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend.", None
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        data = resp.json()
        return True, data.get("message", "Configuración guardada correctamente."), data
    return False, http.safe_error_detail(resp, "No se pudo guardar la configuración inicial."), None


def get_fixed_commitment_templates() -> Optional[Dict[str, Any]]:
    """Obtiene la plantilla mensual de nómina y gastos fijos con KPIs."""
    return http.request(
        "GET",
        "/fixed-commitments/templates",
        default=None,
        log_context="get_fixed_commitment_templates",
    )


def create_fixed_commitment_template(
    name: str,
    subcategory_id: int,
    amount: float,
    charge_day: Optional[int] = None,
    is_active: bool = True,
    propagate_to_current_cycle: bool = True,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Crea una nueva partida fija recurrente en la plantilla mensual."""
    resp = http.request(
        "POST",
        "/fixed-commitments/templates",
        json={
            "name": name,
            "subcategory_id": subcategory_id,
            "amount": amount,
            "charge_day": charge_day,
            "is_active": is_active,
            "propagate_to_current_cycle": propagate_to_current_cycle,
        },
        raw_response=True,
        default=None,
        log_context="create_fixed_commitment_template",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend.", None
    if resp.status_code in (200, 201):
        http.clear_cache_hook("clear_annual_cache")
        return True, "Partida fija creada correctamente.", resp.json()
    return False, http.safe_error_detail(resp, "No se pudo crear la partida fija."), None


def update_fixed_commitment_template(
    template_id: int,
    name: Optional[str] = None,
    subcategory_id: Optional[int] = None,
    amount: Optional[float] = None,
    charge_day: Optional[int] = None,
    clear_charge_day: bool = False,
    is_active: Optional[bool] = None,
    propagate_to_current_cycle: bool = True,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Edita o pausa/reactiva una partida fija recurrente."""
    payload: Dict[str, Any] = {
        "propagate_to_current_cycle": propagate_to_current_cycle,
        "clear_charge_day": clear_charge_day,
    }
    if name is not None:
        payload["name"] = name
    if subcategory_id is not None:
        payload["subcategory_id"] = subcategory_id
    if amount is not None:
        payload["amount"] = amount
    if charge_day is not None and not clear_charge_day:
        payload["charge_day"] = charge_day
    if is_active is not None:
        payload["is_active"] = is_active

    resp = http.request(
        "PUT",
        f"/fixed-commitments/templates/{template_id}",
        json=payload,
        raw_response=True,
        default=None,
        log_context=f"update_fixed_commitment_template({template_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend.", None
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        return True, "Partida fija actualizada correctamente.", resp.json()
    return False, http.safe_error_detail(resp, "No se pudo actualizar la partida fija."), None


def delete_fixed_commitment_template(
    template_id: int,
    propagate_to_current_cycle: bool = True,
) -> Tuple[bool, str]:
    """Elimina una partida fija recurrente preservando ciclos históricos."""
    resp = http.request(
        "DELETE",
        f"/fixed-commitments/templates/{template_id}",
        params={"propagate_to_current_cycle": propagate_to_current_cycle},
        raw_response=True,
        default=None,
        log_context=f"delete_fixed_commitment_template({template_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend."
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        return True, "Partida fija eliminada correctamente."
    return False, http.safe_error_detail(resp, "No se pudo eliminar la partida fija.")


def get_monthly_fixed_commitments(month: str) -> Optional[Dict[str, Any]]:
    """Obtiene los compromisos fijos materializados para un ciclo concreto `YYYY-MM`."""
    return http.request(
        "GET",
        f"/fixed-commitments/monthly/{month}",
        default=None,
        log_context=f"get_monthly_fixed_commitments({month})",
    )


def update_monthly_fixed_commitment_amount(
    item_id: int,
    amount: float,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Edita el importe de un compromiso fijo materializado dentro de su ciclo."""
    resp = http.request(
        "PATCH",
        f"/fixed-commitments/monthly/{item_id}",
        json={"amount": amount},
        raw_response=True,
        default=None,
        log_context=f"update_monthly_fixed_commitment_amount({item_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend.", None
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        return True, "Importe del ciclo actualizado correctamente.", resp.json()
    return False, http.safe_error_detail(resp, "No se pudo actualizar el importe del ciclo."), None


def reset_monthly_fixed_commitment(
    item_id: int,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Restablece un compromiso fijo del ciclo a su importe en la plantilla mensual."""
    resp = http.request(
        "POST",
        f"/fixed-commitments/monthly/{item_id}/reset",
        raw_response=True,
        default=None,
        log_context=f"reset_monthly_fixed_commitment({item_id})",
    )
    if resp is None:
        return False, "No se pudo conectar con el servidor backend.", None
    if resp.status_code == 200:
        http.clear_cache_hook("clear_annual_cache")
        return True, "Importe restablecido al valor de la plantilla.", resp.json()
    return False, http.safe_error_detail(resp, "No se pudo restablecer el importe."), None
