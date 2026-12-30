"""Servicio SSOT de Pautas Deterministas y Barrido de Cierre para el Companion Móvil (Spec 024)."""

from datetime import date, timedelta
import logging
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from backend.domain.constants import (
    CategoryBlock,
    classify_category_block,
    is_eligible_personal_fund_subcategory,
    is_emergency_fund_subcategory,
    is_wants_reserve_subcategory,
)
from backend.domain.models.categories import Category, Subcategory
from backend.domain.schemas.guidelines import (
    MonthlyGuidelineReport,
    MonthlyScenarioType,
    SweepRequest,
    SweepResponse,
)
from backend.domain.schemas.mobile import (
    MobileGuidelineSubcategoryOption,
    MobileGuidelinesBadgeSummary,
    MobileMonthlyGuidelinesResponse,
)
from backend.services.financial_cycle_service import (
    get_cycle_rule_specs,
    get_financial_cycle_range_for_month,
)
from backend.services.guidelines_application_service import (
    get_monthly_guidelines_report,
    get_monthly_target_adjustments,
    get_next_month_key,
    sweep_month_surplus,
)
from backend.utils.dates import is_cycle_end_window, resolve_cycle_key

logger = logging.getLogger(__name__)

MONTH_NAMES_ES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]

SWEEP_WINDOW_DAYS = 5
SWEEP_MIN_UNASSIGNED_EUR = 5.0


def _month_name_es(month_key: str) -> str:
    parts = (month_key or "").split("-")
    if len(parts) == 2:
        try:
            idx = int(parts[1]) - 1
            if 0 <= idx < 12:
                return MONTH_NAMES_ES[idx]
        except ValueError:
            pass
    return month_key


def _collect_guideline_subcategories(
    db: Session,
) -> Tuple[
    List[MobileGuidelineSubcategoryOption],
    List[MobileGuidelineSubcategoryOption],
    List[MobileGuidelineSubcategoryOption],
    List[MobileGuidelineSubcategoryOption],
    Optional[int],
]:
    """Recopila subcategorías de Ahorro, Deseos, Huchas de Deseos y todas las Huchas elegibles."""
    categories = db.query(Category).order_by(Category.id).all()
    cat_by_id = {c.id: c for c in categories}
    subcats = db.query(Subcategory).order_by(Subcategory.id).all()

    savings_opts: List[MobileGuidelineSubcategoryOption] = []
    wants_opts: List[MobileGuidelineSubcategoryOption] = []
    reserve_wants_opts: List[MobileGuidelineSubcategoryOption] = []
    all_funds_opts: List[MobileGuidelineSubcategoryOption] = []
    ef_subcat_id: Optional[int] = None

    for sub in subcats:
        if getattr(sub, "is_archived", False):
            continue
        cat = cat_by_id.get(sub.category_id)
        if not cat:
            continue
        block = classify_category_block(cat)
        if block is None or block == CategoryBlock.INCOME:
            continue
        is_ef = is_emergency_fund_subcategory(sub)
        is_reserve = is_wants_reserve_subcategory(sub)
        is_fund_eligible = is_eligible_personal_fund_subcategory(cat, sub)
        opt = MobileGuidelineSubcategoryOption(
            id=sub.id,
            name=sub.name,
            category_id=cat.id,
            category_name=cat.name,
            block=block.value,
            is_emergency_fund=is_ef,
            is_wants_reserve=is_reserve,
            is_eligible_fund=is_fund_eligible,
        )
        if block == CategoryBlock.SAVINGS:
            savings_opts.append(opt)
            if is_ef and ef_subcat_id is None:
                ef_subcat_id = sub.id
        elif block == CategoryBlock.WANTS:
            wants_opts.append(opt)
            if is_reserve:
                reserve_wants_opts.append(opt)

        if is_fund_eligible:
            all_funds_opts.append(opt)

    return savings_opts, wants_opts, reserve_wants_opts, all_funds_opts, ef_subcat_id


def _compute_sweep_window_metadata(
    db: Session,
    month_key: str,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """Calcula ventana de barrido (`<= 5 días` antes del cierre o ciclo pasado cerrado)."""
    ref_today = today or date.today()
    cycle_specs = get_cycle_rule_specs(db)
    current_cycle_key = resolve_cycle_key(ref_today, cycle_specs)
    start_d, end_d = get_financial_cycle_range_for_month(db, month_key)

    window_start_d = max(start_d, end_d - timedelta(days=SWEEP_WINDOW_DAYS))
    is_past = month_key < current_cycle_key
    is_future = month_key > current_cycle_key
    is_allowed = is_cycle_end_window(
        ref_today, month_key, cycle_specs, window_days=SWEEP_WINDOW_DAYS
    )

    if is_past:
        days_until_window = 0
        days_until_end = 0
    else:
        days_until_window = max(0, (window_start_d - ref_today).days)
        days_until_end = max(0, (end_d - ref_today).days)

    return {
        "is_past_cycle": is_past,
        "is_future_cycle": is_future,
        "is_sweep_allowed": is_allowed,
        "days_until_sweep_window": days_until_window,
        "days_until_cycle_end": days_until_end,
        "sweep_window_start_date": window_start_d.isoformat(),
    }


def build_guidelines_badge_from_report(
    report: MonthlyGuidelineReport,
    window_meta: Dict[str, Any],
    has_savings_subcategories: bool,
) -> MobileGuidelinesBadgeSummary:
    """Construye el resumen compacto sin importes embebidos en texto (100 % compatible con Modo Privacidad)."""
    is_sweep_allowed = bool(window_meta["is_sweep_allowed"])
    unassigned = round(max(0.0, report.unassigned_amount), 2)
    is_sweep_ready = is_sweep_allowed and unassigned > SWEEP_MIN_UNASSIGNED_EUR and has_savings_subcategories

    applied_map = report.applied_strategies or {}
    sweep_data = applied_map.get("MONTH_END_SWEEP")
    has_applied_sweep = bool(sweep_data)
    applied_sweep_amount = (
        round(float(sweep_data.get("allocated_amount", 0.0) or 0.0), 2)
        if isinstance(sweep_data, dict)
        else 0.0
    )

    applied_primary = report.applied_strategy
    has_active_cushion = bool(
        isinstance(applied_primary, dict)
        and applied_primary.get("is_partial")
        and float(applied_primary.get("cushion_amount", 0.0) or 0.0) > 0.0
    )

    visible_items = []
    actionable_items = []
    for item in report.guidelines:
        if is_sweep_ready and item.scenario_type in (
            MonthlyScenarioType.HIGH_UNASSIGNED,
            MonthlyScenarioType.OPTIMAL,
        ):
            continue
        visible_items.append(item)

        is_already_optimized = (
            "Optimizado" in item.title or "Asignado" in item.title
        ) and not item.strategies
        if item.scenario_type != MonthlyScenarioType.OPTIMAL and not is_already_optimized:
            actionable_items.append(item)

    primary_scenario: Optional[str] = None
    primary_delta = 0.0
    if actionable_items:
        # Priorizar alertas -> warnings -> info
        severity_rank = {"alert": 0, "warning": 1, "info": 2}
        sorted_act = sorted(
            actionable_items,
            key=lambda g: severity_rank.get(g.severity.value, 9),
        )
        top = sorted_act[0]
        primary_scenario = top.scenario_type.value
        primary_delta = round(abs(top.delta_amount), 2)

    return MobileGuidelinesBadgeSummary(
        overall_status=report.overall_status,
        status_severity=report.status_severity.value,
        is_empty_month=report.is_empty_month,
        unassigned_amount=unassigned,
        is_sweep_allowed=is_sweep_allowed,
        is_sweep_ready=is_sweep_ready,
        has_applied_sweep=has_applied_sweep,
        applied_sweep_amount=applied_sweep_amount,
        has_active_cushion=has_active_cushion,
        active_guidelines_count=len(visible_items),
        actionable_guidelines_count=len(actionable_items),
        primary_scenario_type=primary_scenario,
        primary_delta_amount=primary_delta,
        days_until_sweep_window=window_meta["days_until_sweep_window"],
        days_until_cycle_end=window_meta["days_until_cycle_end"],
        sweep_window_start_date=window_meta["sweep_window_start_date"],
    )


def evaluate_mobile_guidelines_from_aggregates(
    db: Session,
    *,
    month_key: str,
    real_income: float,
    budget_income: float,
    real_needs: float,
    real_wants: float,
    real_savings: float,
    safety_status: Dict[str, Any],
    has_savings_subcategories: bool,
    today: Optional[date] = None,
) -> Tuple[MonthlyGuidelineReport, MobileGuidelinesBadgeSummary, Dict[str, Any]]:
    """Evalúa informe SSOT y badge móvil a partir de agregados ya resueltos del ciclo."""
    report = get_monthly_guidelines_report(
        db=db,
        month_key=month_key,
        month_name=_month_name_es(month_key),
        real_income=real_income,
        budget_income=budget_income,
        real_needs=real_needs,
        real_wants=real_wants,
        real_savings=real_savings,
        safety_status=safety_status,
    )
    window_meta = _compute_sweep_window_metadata(db, month_key, today=today)
    report.is_cycle_end_window = window_meta["is_sweep_allowed"]
    badge = build_guidelines_badge_from_report(
        report=report,
        window_meta=window_meta,
        has_savings_subcategories=has_savings_subcategories,
    )
    return report, badge, window_meta


def get_mobile_monthly_guidelines(
    db: Session,
    month_key: Optional[str] = None,
    today: Optional[date] = None,
) -> MobileMonthlyGuidelinesResponse:
    """Construye la respuesta SSOT completa de Pautas y Barrido para el Companion Móvil."""
    from backend.services.mobile.summary_service import compute_mobile_cycle_aggregates

    agg = compute_mobile_cycle_aggregates(db, month_key=month_key)
    target_month = agg["month_key"]
    (
        savings_opts,
        wants_opts,
        reserve_wants_opts,
        all_funds_opts,
        ef_subcat_id,
    ) = _collect_guideline_subcategories(db)

    report, badge, window_meta = evaluate_mobile_guidelines_from_aggregates(
        db=db,
        month_key=target_month,
        real_income=agg["real_income"],
        budget_income=agg["budget_income"],
        real_needs=agg["real_needs"],
        real_wants=agg["real_wants"],
        real_savings=agg["real_savings"],
        safety_status=agg["safety_status"],
        has_savings_subcategories=bool(all_funds_opts),
        today=today,
    )

    next_m = get_next_month_key(target_month)
    curr_adj = get_monthly_target_adjustments(db, target_month)
    next_adj = get_monthly_target_adjustments(db, next_m)
    unassigned_pct = (
        round((report.unassigned_amount / report.real_income) * 100.0, 1)
        if report.real_income > 0.0
        else 0.0
    )
    applied_map = report.applied_strategies or {}
    has_non_sweep_applied = any(k != "MONTH_END_SWEEP" for k in applied_map.keys())

    return MobileMonthlyGuidelinesResponse(
        report=report,
        badge=badge,
        is_past_cycle=window_meta["is_past_cycle"],
        is_future_cycle=window_meta["is_future_cycle"],
        is_sweep_allowed=window_meta["is_sweep_allowed"],
        is_sweep_ready=badge.is_sweep_ready,
        unassigned_percentage=unassigned_pct,
        has_any_applied_guideline=has_non_sweep_applied,
        days_until_sweep_window=window_meta["days_until_sweep_window"],
        days_until_cycle_end=window_meta["days_until_cycle_end"],
        sweep_window_start_date=window_meta["sweep_window_start_date"],
        next_month_key=next_m,
        savings_subcategories=savings_opts,
        wants_subcategories=wants_opts,
        reserve_wants_subcategories=reserve_wants_opts,
        all_fund_subcategories=all_funds_opts,
        emergency_fund_subcategory_id=ef_subcat_id,
        current_month_target_adjustments=curr_adj,
        next_month_target_adjustments=next_adj,
    )


def execute_mobile_sweep(
    db: Session,
    request: SweepRequest,
    today: Optional[date] = None,
) -> SweepResponse:
    """Ejecuta el barrido desde el móvil aplicando validación SSOT de ventana estricta y liquidez."""
    state = get_mobile_monthly_guidelines(db, month_key=request.month_key, today=today)
    if not state.is_sweep_allowed:
        open_iso = state.sweep_window_start_date or ""
        parts = open_iso.split("-")
        open_es = f"{parts[2]}/{parts[1]}/{parts[0]}" if len(parts) == 3 else open_iso
        raise ValueError(
            f"El barrido de cierre aún no está disponible para este ciclo. "
            f"Se habilitará a partir del {open_es} (5 días antes del cierre del ciclo)."
        )

    available_unassigned = round(max(0.0, state.report.unassigned_amount), 2)
    req_amount = round(request.amount, 2)
    if available_unassigned <= 0.0:
        raise ValueError("No hay saldo Sin Asignar disponible para barrer en este ciclo.")
    if req_amount > available_unassigned + 0.01:
        raise ValueError(
            f"El importe a barrer ({req_amount:,.2f} €) supera el saldo Sin Asignar disponible "
            f"({available_unassigned:,.2f} €)."
        )

    sanitized_req = request.model_copy(update={"amount": min(req_amount, available_unassigned)})
    return sweep_month_surplus(db, sanitized_req)
