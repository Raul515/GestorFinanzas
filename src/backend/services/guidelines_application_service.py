"""
Servicio de Aplicación para Pautas Deterministas y Compensación Presupuestaria (Spec 008 / Spec 017).
Orquesta la persistencia de estrategias aplicadas, transacciones vinculadas,
barrido de fin de mes y compensaciones de déficit desacoplado del router HTTP.
"""

import calendar
import datetime
import json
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
from backend.domain.models import (
    budgets as pres_models,
    categories as cat_models,
    emergency_fund as ef_models,
    guidelines as guideline_models,
    transactions as tx_models,
)
from backend.domain.schemas.guidelines import (
    CompensateDeficitRequest,
    CompensateDeficitResponse,
    DeficitActionType,
    EligibleBudgetSubcategory,
    MonthlyGuidelineReport,
    MonthlyScenarioType,
    MonthlyTargetAdjustmentItem,
    MonthlyTargetAdjustmentsResponse,
    StrategyApplyRequest,
    StrategyApplyResponse,
    StrategyRevertRequest,
    StrategyRevertResponse,
    SweepRequest,
    SweepResponse,
)
from backend.services.guidelines_service import evaluate_monthly_guidelines
from backend.services.personal_funds_service import validate_no_negative_fund_impact
from backend.services.safety_guard import evaluate_safety_status, resolve_monthly_needs, sync_fund_state
from backend.services.financial_cycle_service import (
    get_active_cycle_start_day,
    get_cycle_rule_specs,
    get_financial_cycle_range_for_month,
)
from backend.utils.dates import is_cycle_end_window

logger = logging.getLogger(__name__)


def resolve_tx_date(month_key: str, db: Optional[Session] = None) -> datetime.date:
    """Calcula una fecha válida dentro del ciclo financiero (o mes natural) indicado."""
    today = datetime.date.today()
    bounds = _month_date_bounds(month_key, db)
    if bounds is not None:
        start_d, end_d = bounds
        if start_d <= today <= end_d:
            return today
        return end_d
    try:
        parts = month_key.split("-")
        year, month = int(parts[0]), int(parts[1])
        if today.year == year and today.month == month:
            return today
        return datetime.date(year, month, 28)
    except Exception:
        return today


def get_next_month_key(month_key: str) -> str:
    """Calcula la clave YYYY-MM del mes inmediato posterior."""
    try:
        parts = month_key.split("-")
        y, m = int(parts[0]), int(parts[1])
        if m == 12:
            return f"{y + 1}-01"
        return f"{y}-{m + 1:02d}"
    except Exception:
        return month_key


def _month_date_bounds(
    month_key: str,
    db: Optional[Session] = None,
) -> Optional[Tuple[datetime.date, datetime.date]]:
    """Retorna `(start_date, end_date)` del ciclo financiero de `month_key` (o mes natural sin sesión)."""
    try:
        if db is not None:
            return get_financial_cycle_range_for_month(db, month_key)
        y_str, m_str = month_key.split("-")
        y, m = int(y_str), int(m_str)
        last_day = calendar.monthrange(y, m)[1]
        return datetime.date(y, m, 1), datetime.date(y, m, last_day)
    except Exception:
        return None


def _enrich_split_names(db: Session, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Completa el nombre de cada subcategoría en un diccionario de reparto guardado."""
    all_ids = {
        int(item["subcategory_id"])
        for key in ("savings", "wants", "needs")
        for item in cfg.get(key, [])
        if isinstance(item, dict) and item.get("subcategory_id") is not None
    }
    name_map: Dict[int, str] = {}
    if all_ids:
        subs = db.query(cat_models.Subcategory).filter(cat_models.Subcategory.id.in_(all_ids)).all()
        name_map = {s.id: s.name for s in subs}

    for key in ("savings", "wants", "needs"):
        if key not in cfg and key == "needs":
            continue
        enriched_list = []
        for item in cfg.get(key, []):
            if not isinstance(item, dict):
                continue
            item_copy = dict(item)
            sub_id = item_copy.get("subcategory_id")
            if sub_id is not None and not item_copy.get("name"):
                item_copy["name"] = name_map.get(int(sub_id), f"Subcat {sub_id}")
            enriched_list.append(item_copy)
        cfg[key] = enriched_list
    return cfg


def _extract_split_config(
    db: Session,
    applied_record: guideline_models.AppliedGuidelineStrategy,
    include_names: bool = False,
) -> Optional[Dict[str, Any]]:
    """Lee o reconstruye la configuración de reparto (savings/wants) de una estrategia aplicada."""
    raw_cfg = getattr(applied_record, "split_config", None)
    if raw_cfg:
        try:
            parsed = json.loads(raw_cfg)
            if isinstance(parsed, dict) and include_names:
                return _enrich_split_names(db, parsed)
            return parsed
        except Exception as err:
            logger.warning("Error deserializando split_config: %s", err)

    if not applied_record.transactions:
        return None

    s_items = []
    w_items = []
    for tx in applied_record.transactions:
        sub = (
            db.query(cat_models.Subcategory)
            .filter(cat_models.Subcategory.id == tx.subcategory_id)
            .first()
        )
        is_savings = bool(
            sub and sub.category and classify_category_block(sub.category) == CategoryBlock.SAVINGS
        )
        item_data: Dict[str, Any] = {"subcategory_id": tx.subcategory_id, "amount": tx.amount}
        if include_names:
            item_data["name"] = sub.name if sub else f"Subcat {tx.subcategory_id}"
        if is_savings:
            s_items.append(item_data)
        else:
            w_items.append(item_data)
    return {"savings": s_items, "wants": w_items}


def _merge_allocation_items(
    existing_items: Any,
    new_items: list[Tuple[int, float]],
) -> list[Dict[str, Any]]:
    """Agrupa y acumula asignaciones por subcategoría manteniendo el orden."""
    merged: list[Dict[str, Any]] = []
    if isinstance(existing_items, list):
        for item in existing_items:
            if isinstance(item, dict) and item.get("subcategory_id") is not None:
                merged.append(
                    {
                        "subcategory_id": int(item["subcategory_id"]),
                        "amount": round(float(item.get("amount", 0.0)), 2),
                    }
                )
    index_by_sub = {item["subcategory_id"]: idx for idx, item in enumerate(merged)}
    for sub_id, amt in new_items:
        if amt <= 0:
            continue
        if sub_id in index_by_sub:
            idx = index_by_sub[sub_id]
            merged[idx]["amount"] = round(merged[idx]["amount"] + amt, 2)
        else:
            index_by_sub[sub_id] = len(merged)
            merged.append({"subcategory_id": sub_id, "amount": round(float(amt), 2)})
    return merged


def restore_sweep_cushion_if_needed(
    db: Session,
    applied_entry: Optional[guideline_models.AppliedGuidelineStrategy],
) -> int:
    """Restaura el colchón prudencial en la estrategia origen al revertir o eliminar un barrido."""
    if (
        not applied_entry
        or applied_entry.scenario_type != "MONTH_END_SWEEP"
        or not applied_entry.split_config
    ):
        return 0

    try:
        cfg = json.loads(applied_entry.split_config)
    except Exception as err:
        logger.warning("Error deserializando split_config del barrido %s: %s", applied_entry.id, err)
        return 0

    adjustments = cfg.get("origin_adjustments", []) if isinstance(cfg, dict) else []
    restored_count = 0
    for adj in reversed(adjustments):
        if not isinstance(adj, dict):
            continue
        origin_id = adj.get("origin_strategy_id")
        reduced = round(float(adj.get("cushion_reduced", 0.0) or 0.0), 2)
        if not origin_id or reduced <= 0:
            continue
        origin = (
            db.query(guideline_models.AppliedGuidelineStrategy)
            .filter(guideline_models.AppliedGuidelineStrategy.id == origin_id)
            .first()
        )
        if origin:
            origin.cushion_amount = round(float(origin.cushion_amount or 0.0) + reduced, 2)
            origin.allocated_amount = round(max(0.0, float(origin.allocated_amount or 0.0) - reduced), 2)
            if origin.cushion_amount > 0:
                origin.is_partial = bool(adj.get("prev_is_partial", True))
            restored_count += 1
            logger.info(
                "Colchón prudencial restaurado (+%.2f €) en estrategia %s al revertir barrido %s.",
                reduced,
                origin_id,
                applied_entry.id,
            )
    return restored_count


def _apply_emergency_fund_delta(db: Session, delta: float) -> Tuple[bool, Optional[float]]:
    """Actualiza el saldo del Fondo de Emergencia con redondeo consistente a 2 decimales."""
    ef = db.query(ef_models.EmergencyFund).first()
    if not ef:
        return False, None
    ef.current_balance = round(max(0.0, float(ef.current_balance or 0.0) + float(delta)), 2)
    if ef.target_amount and ef.target_amount > 0 and ef.current_balance >= ef.target_amount:
        ef.is_completed = True
    return True, ef.current_balance


def _resolve_target_month_wants_budgets(
    db: Session,
    target_month: str,
) -> List[Tuple[int, str, float]]:
    """
    Retorna [(subcategory_id, name, available_budget)] para todas las subcategorías de Deseos
    en `target_month`. Respeta meses ya inicializados o personalizados (CUSTOM_FULL) y usa BASE
    como respaldo únicamente si `target_month` aún no ha sido inicializado.
    """
    categories = db.query(cat_models.Category).all()
    wants_cat_ids = {
        c.id
        for c in categories
        if classify_category_block(c) == CategoryBlock.WANTS
    }
    if not wants_cat_ids:
        return []

    wants_subcats = (
        db.query(cat_models.Subcategory)
        .filter(cat_models.Subcategory.category_id.in_(wants_cat_ids))
        .order_by(cat_models.Subcategory.id)
        .all()
    )
    if not wants_subcats:
        return []

    target_map = {
        b.subcategory_id: round(float(b.amount or 0.0), 2)
        for b in db.query(pres_models.MonthlyBudget)
        .filter(pres_models.MonthlyBudget.month == target_month)
        .all()
    }
    init_row = (
        db.query(pres_models.BudgetMonthInitialization)
        .filter(pres_models.BudgetMonthInitialization.month == target_month)
        .first()
    )
    base_map: Dict[int, float] = {}
    if init_row is None:
        base_map = {
            b.subcategory_id: round(float(b.amount or 0.0), 2)
            for b in db.query(pres_models.MonthlyBudget)
            .filter(pres_models.MonthlyBudget.month == "BASE")
            .all()
        }

    resolved: List[Tuple[int, str, float]] = []
    for s in wants_subcats:
        s_id = s.id
        if s_id in target_map:
            avail = target_map[s_id]
        elif init_row is None:
            avail = base_map.get(s_id, 0.0)
        else:
            avail = 0.0
        resolved.append((s_id, s.name, max(0.0, avail)))
    return resolved


def get_monthly_target_adjustments(
    db: Session,
    month_key: str,
) -> MonthlyTargetAdjustmentsResponse:
    """Devuelve los ajustes compensatorios activos aplicados a los topes 50/30/20 del mes."""
    rows = (
        db.query(guideline_models.MonthlyTargetAdjustment)
        .filter(guideline_models.MonthlyTargetAdjustment.month == month_key)
        .order_by(guideline_models.MonthlyTargetAdjustment.id.asc())
        .all()
    )
    wants_adj = round(
        sum(float(r.amount or 0.0) for r in rows if r.block.upper() == "WANTS"),
        2,
    )
    items = [MonthlyTargetAdjustmentItem.model_validate(r) for r in rows]
    return MonthlyTargetAdjustmentsResponse(
        month=month_key,
        wants_adjustment=wants_adj,
        items=items,
    )


def delete_monthly_target_adjustment(db: Session, adjustment_id: int) -> bool:
    """Elimina un ajuste compensatorio por su ID."""
    row = (
        db.query(guideline_models.MonthlyTargetAdjustment)
        .filter(guideline_models.MonthlyTargetAdjustment.id == adjustment_id)
        .first()
    )
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True


def _decrement_budget_with_base_fallback(
    db: Session, target_month: str, subcategory_id: int, delta_amount: float
) -> float:
    """Reduce el presupuesto mensual de una subcategoría usando BASE como respaldo si no existe fila."""
    from backend.services.fixed_commitment_service import (
        apply_rf9_budget_reduction_to_monthly_commitments,
    )

    b = (
        db.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.month == target_month,
            pres_models.MonthlyBudget.subcategory_id == subcategory_id,
        )
        .first()
    )
    if b:
        b.amount = round(max(0.0, float(b.amount) - float(delta_amount)), 2)
        apply_rf9_budget_reduction_to_monthly_commitments(db, target_month, subcategory_id, delta_amount)
        return b.amount

    base_b = (
        db.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.month == "BASE",
            pres_models.MonthlyBudget.subcategory_id == subcategory_id,
        )
        .first()
    )
    base_val = float(base_b.amount) if base_b else 0.0
    new_amount = round(max(0.0, base_val - float(delta_amount)), 2)
    db.add(
        pres_models.MonthlyBudget(
            month=target_month,
            subcategory_id=subcategory_id,
            amount=new_amount,
        )
    )
    apply_rf9_budget_reduction_to_monthly_commitments(db, target_month, subcategory_id, delta_amount)
    return new_amount


def get_monthly_guidelines_report(
    db: Session,
    month_key: str,
    month_name: str,
    real_income: float,
    budget_income: float,
    real_needs: float,
    real_wants: float,
    real_savings: float,
    safety_status: Optional[Dict[str, Any]] = None,
) -> MonthlyGuidelineReport:
    """Evalúa las pautas mensuales resolviendo estrategias aplicadas y huérfanas en BD."""
    bounds = _month_date_bounds(month_key, db)
    applied_records = (
        db.query(guideline_models.AppliedGuidelineStrategy)
        .filter(guideline_models.AppliedGuidelineStrategy.month == month_key)
        .all()
    )
    applied_strategies_map: Dict[str, Any] = {}
    for applied_record in applied_records:
        linked_txs = (
            db.query(tx_models.Transaction)
            .filter(tx_models.Transaction.applied_strategy_id == applied_record.id)
            .all()
        )
        pauta_txs = []
        if not linked_txs and applied_record.scenario_type != "MONTH_END_SWEEP":
            pauta_q = db.query(tx_models.Transaction).filter(
                tx_models.Transaction.description.like(f"[Pauta {applied_record.strategy_type}%")
            )
            if bounds:
                pauta_q = pauta_q.filter(tx_models.Transaction.date.between(bounds[0], bounds[1]))
            else:
                pauta_q = pauta_q.filter(tx_models.Transaction.date.like(f"{month_key}%"))
            pauta_txs = pauta_q.all()

        if not linked_txs and not pauta_txs:
            logger.info(
                "Estrategia huérfana %s detectada sin transacciones en mes %s; limpiando registro.",
                applied_record.scenario_type,
                month_key,
            )
            db.delete(applied_record)
            db.commit()
        else:
            split_cfg = _extract_split_config(db, applied_record, include_names=True)
            applied_strategies_map[applied_record.scenario_type] = {
                "id": applied_record.id,
                "month": applied_record.month,
                "scenario_type": applied_record.scenario_type,
                "strategy_type": applied_record.strategy_type,
                "is_partial": applied_record.is_partial,
                "allocated_amount": applied_record.allocated_amount,
                "cushion_amount": applied_record.cushion_amount,
                "split_config": split_cfg,
            }

    if not any(k in applied_strategies_map for k in ("NEEDS_SURPLUS", "EXTRAORDINARY_INCOME")):
        fallback_q = db.query(tx_models.Transaction).filter(
            tx_models.Transaction.description.like("[Pauta %"),
            ~tx_models.Transaction.description.ilike("%Barrido%"),
        )
        if bounds:
            fallback_q = fallback_q.filter(tx_models.Transaction.date.between(bounds[0], bounds[1]))
        else:
            fallback_q = fallback_q.filter(tx_models.Transaction.date.like(f"{month_key}%"))
        pauta_txs = fallback_q.all()
        if pauta_txs:
            total_alloc = sum(t.amount for t in pauta_txs)
            strat_name = "HYBRID_80_20"
            scen_name = "NEEDS_SURPLUS"
            for t in pauta_txs:
                if "FIRE" in t.description:
                    strat_name = "FIRE"
                    break
                if "SINKING" in t.description:
                    strat_name = "SINKING_FUND"
                    break
                if "EXTRAORDINARY" in t.description or "Bonus" in t.description:
                    strat_name = "EXTRAORDINARY_INCOME"
                    scen_name = "EXTRAORDINARY_INCOME"
                    break
            applied_strategies_map[scen_name] = {
                "month": month_key,
                "scenario_type": scen_name,
                "strategy_type": strat_name,
                "is_partial": False,
                "allocated_amount": total_alloc,
                "cushion_amount": 0.0,
            }

    # Compatibilidad con barridos históricos previos a Spec 008 Fase 7 sin applied_strategy_id
    if "MONTH_END_SWEEP" not in applied_strategies_map:
        legacy_sweep_q = db.query(tx_models.Transaction).filter(
            tx_models.Transaction.applied_strategy_id.is_(None),
            tx_models.Transaction.description.like("[Pauta] Barrido%"),
        )
        if bounds:
            legacy_sweep_q = legacy_sweep_q.filter(tx_models.Transaction.date.between(bounds[0], bounds[1]))
        else:
            legacy_sweep_q = legacy_sweep_q.filter(tx_models.Transaction.date.like(f"{month_key}%"))
        legacy_sweeps = legacy_sweep_q.all()
        if legacy_sweeps:
            legacy_savings = []
            for tx in legacy_sweeps:
                sub = (
                    db.query(cat_models.Subcategory)
                    .filter(cat_models.Subcategory.id == tx.subcategory_id)
                    .first()
                )
                legacy_savings.append(
                    {
                        "subcategory_id": tx.subcategory_id,
                        "amount": round(float(tx.amount), 2),
                        "name": sub.name if sub else f"Subcat {tx.subcategory_id}",
                    }
                )
            applied_strategies_map["MONTH_END_SWEEP"] = {
                "month": month_key,
                "scenario_type": "MONTH_END_SWEEP",
                "strategy_type": "DEFAULT_SAVINGS",
                "is_partial": False,
                "allocated_amount": round(sum(float(t.amount) for t in legacy_sweeps), 2),
                "cushion_amount": 0.0,
                "split_config": {"savings": legacy_savings, "wants": [], "legacy": True},
            }

    applied_strategy_dict = applied_strategies_map.get("NEEDS_SURPLUS") or next(
        (v for k, v in applied_strategies_map.items() if k != "MONTH_END_SWEEP"),
        None,
    )

    adj_summary = get_monthly_target_adjustments(db, month_key)

    report = evaluate_monthly_guidelines(
        month_key=month_key,
        month_name=month_name,
        real_income=real_income,
        budget_income=budget_income,
        real_needs=real_needs,
        real_wants=real_wants,
        real_savings=real_savings,
        safety_status=safety_status,
        applied_strategy=applied_strategy_dict,
        applied_strategies=applied_strategies_map,
        wants_target_adjustment=adj_summary.wants_adjustment,
    )
    report.applied_strategy = applied_strategy_dict
    report.applied_strategies = applied_strategies_map
    cycle_specs = get_cycle_rule_specs(db)
    cycle_bounds = _month_date_bounds(month_key, db)
    if cycle_bounds is not None:
        report.cycle_start_day = get_active_cycle_start_day(db, month_key=month_key)
        report.cycle_start_date = cycle_bounds[0].isoformat()
        report.cycle_end_date = cycle_bounds[1].isoformat()
        report.is_cycle_end_window = is_cycle_end_window(
            datetime.date.today(), month_key, cycle_specs
        )

    # Poblar subcategorías elegibles (>= importe a compensar) para evitar recortes falsos sobre 0 €
    for g_item in report.guidelines:
        req_amt = round(float(g_item.delta_amount or 0.0), 2)
        if g_item.scenario_type == MonthlyScenarioType.NEEDS_DEFICIT and req_amt > 0.0:
            wants_avail = _resolve_target_month_wants_budgets(db, month_key)
            g_item.eligible_compensation_subcategories = [
                EligibleBudgetSubcategory(subcategory_id=sid, name=sname, available_budget=avail)
                for sid, sname, avail in wants_avail
                if avail >= req_amt and avail > 0.0
            ]
        elif g_item.scenario_type == MonthlyScenarioType.WANTS_DEFICIT and req_amt > 0.0:
            next_m = get_next_month_key(month_key)
            wants_avail = _resolve_target_month_wants_budgets(db, next_m)
            g_item.eligible_compensation_subcategories = [
                EligibleBudgetSubcategory(subcategory_id=sid, name=sname, available_budget=avail)
                for sid, sname, avail in wants_avail
                if avail >= req_amt and avail > 0.0
            ]

    return report


def apply_guideline_strategy(db: Session, request: StrategyApplyRequest) -> StrategyApplyResponse:
    """Ejecuta atómicamente una estrategia de asignación de capital y sincroniza el Fondo de Emergencia."""
    positive_wants = [item for item in request.wants_allocations if item.amount > 0]
    if positive_wants:
        want_ids = {item.subcategory_id for item in positive_wants}
        want_subs = (
            db.query(cat_models.Subcategory)
            .filter(cat_models.Subcategory.id.in_(want_ids))
            .all()
        )
        want_subs_map = {s.id: s for s in want_subs}
        for item in positive_wants:
            sub = want_subs_map.get(item.subcategory_id)
            is_valid_block = sub is not None and (
                sub.category is None or classify_category_block(sub.category) == CategoryBlock.WANTS
            )
            if (
                not sub
                or bool(getattr(sub, "is_archived", False))
                or not is_valid_block
                or not is_wants_reserve_subcategory(sub)
            ):
                sub_label = sub.name if sub else f"#{item.subcategory_id}"
                raise ValueError(
                    f"La subcategoría '{sub_label}' no es una Hucha o Fondo de Deseos. "
                    "Los excedentes solo pueden destinarse a Ahorro o a Fondos/Huchas de Deseos "
                    "(p. ej. 'Fondo para Viajes y Vacaciones' o 'Hucha de Ocio')."
                )

    tx_date = resolve_tx_date(request.month_key, db)
    created_txs = 0
    ef_updated = False
    new_ef_balance = None

    total_allocated = sum(item.amount for item in request.savings_allocations if item.amount > 0) + sum(
        item.amount for item in request.wants_allocations if item.amount > 0
    )
    cushion = total_allocated if request.is_partial else 0.0
    target_scenario = "EXTRAORDINARY_INCOME" if request.strategy_type == "EXTRAORDINARY_INCOME" else "NEEDS_SURPLUS"

    applied_entry = (
        db.query(guideline_models.AppliedGuidelineStrategy)
        .filter(
            guideline_models.AppliedGuidelineStrategy.month == request.month_key,
            guideline_models.AppliedGuidelineStrategy.scenario_type == target_scenario,
        )
        .first()
    )
    split_dict = {
        "savings": [
            {"subcategory_id": item.subcategory_id, "amount": item.amount, "percentage": item.percentage}
            for item in request.savings_allocations
            if item.amount > 0
        ],
        "wants": [
            {"subcategory_id": item.subcategory_id, "amount": item.amount, "percentage": item.percentage}
            for item in request.wants_allocations
            if item.amount > 0
        ],
    }
    split_json = json.dumps(split_dict)

    if applied_entry:
        applied_entry.strategy_type = request.strategy_type
        applied_entry.is_partial = request.is_partial
        applied_entry.allocated_amount = total_allocated
        applied_entry.cushion_amount = cushion
        applied_entry.split_config = split_json
    else:
        applied_entry = guideline_models.AppliedGuidelineStrategy(
            month=request.month_key,
            scenario_type=target_scenario,
            strategy_type=request.strategy_type,
            is_partial=request.is_partial,
            allocated_amount=total_allocated,
            cushion_amount=cushion,
            split_config=split_json,
        )
        db.add(applied_entry)
    db.flush()

    desc_suffix = "Bonus Extraordinario" if target_scenario == "EXTRAORDINARY_INCOME" else "Asignación de Excedente"

    for item in request.savings_allocations:
        if item.amount <= 0:
            continue
        sub = db.query(cat_models.Subcategory).filter(cat_models.Subcategory.id == item.subcategory_id).first()
        if sub and is_emergency_fund_subcategory(sub):
            updated, bal = _apply_emergency_fund_delta(db, item.amount)
            if updated:
                ef_updated = True
                new_ef_balance = bal

        db.add(
            tx_models.Transaction(
                date=tx_date,
                subcategory_id=item.subcategory_id,
                amount=item.amount,
                description=f"[Pauta {request.strategy_type}] {desc_suffix}",
                applied_strategy_id=applied_entry.id,
            )
        )
        created_txs += 1

    for item in request.wants_allocations:
        if item.amount <= 0:
            continue
        db.add(
            tx_models.Transaction(
                date=tx_date,
                subcategory_id=item.subcategory_id,
                amount=item.amount,
                description=f"[Pauta {request.strategy_type}] {desc_suffix} a Deseos",
                applied_strategy_id=applied_entry.id,
            )
        )
        created_txs += 1

    db.commit()
    logger.info(
        "Estrategia %s aplicada con éxito en mes %s: %d transacciones creadas vinculadas a ID %s.",
        request.strategy_type,
        request.month_key,
        created_txs,
        applied_entry.id,
    )
    return StrategyApplyResponse(
        success=True,
        message=f"Estrategia {request.strategy_type} aplicada exitosamente.",
        month_key=request.month_key,
        transactions_created=created_txs,
        budgets_updated=0,
        emergency_fund_updated=ef_updated,
        new_emergency_fund_balance=new_ef_balance,
    )


def _delete_linked_transactions_and_revert_ef(
    db: Session,
    month_key: str,
    txs: list[tx_models.Transaction],
) -> Tuple[int, float]:
    """Elimina un lote de transacciones de pauta y revierte su efecto en el Fondo de Emergencia."""
    deltas_by_sub: Dict[int, float] = {}
    for tx in txs:
        deltas_by_sub[tx.subcategory_id] = round(
            deltas_by_sub.get(tx.subcategory_id, 0.0) - float(tx.amount or 0.0), 2
        )
    validate_no_negative_fund_impact(db, deltas_by_sub)

    ef_reverted = 0.0
    fund = db.query(ef_models.EmergencyFund).first()
    sub_ids = {tx.subcategory_id for tx in txs}
    subs_by_id: Dict[int, cat_models.Subcategory] = {}
    if sub_ids:
        subs = db.query(cat_models.Subcategory).filter(cat_models.Subcategory.id.in_(sub_ids)).all()
        subs_by_id = {s.id: s for s in subs}

    for tx in txs:
        sub = subs_by_id.get(tx.subcategory_id)
        if fund and sub and is_emergency_fund_subcategory(sub):
            fund.current_balance = round(max(0.0, float(fund.current_balance) - float(tx.amount)), 2)
            ef_reverted = round(ef_reverted + float(tx.amount), 2)
        db.delete(tx)

    reverted_count = len(txs)
    if fund and ef_reverted > 0:
        monthly_needs = resolve_monthly_needs(db, month_key)
        sync_fund_state(fund, monthly_needs)
    return reverted_count, ef_reverted


def revert_guideline_strategy(db: Session, request: StrategyRevertRequest) -> StrategyRevertResponse:
    """Revierte atómicamente una estrategia o barrido aplicado, sus transacciones y su efecto en el Fondo."""
    applied_entry = (
        db.query(guideline_models.AppliedGuidelineStrategy)
        .filter(
            guideline_models.AppliedGuidelineStrategy.month == request.month_key,
            guideline_models.AppliedGuidelineStrategy.scenario_type == request.scenario_type,
        )
        .first()
    )
    if not applied_entry:
        # Fallback para barridos previos sin applied_strategy_id
        if request.scenario_type == "MONTH_END_SWEEP":
            bounds = _month_date_bounds(request.month_key, db)
            legacy_q = db.query(tx_models.Transaction).filter(
                tx_models.Transaction.applied_strategy_id.is_(None),
                tx_models.Transaction.description.like("[Pauta] Barrido%"),
            )
            if bounds:
                legacy_q = legacy_q.filter(tx_models.Transaction.date.between(bounds[0], bounds[1]))
            else:
                legacy_q = legacy_q.filter(tx_models.Transaction.date.like(f"{request.month_key}%"))
            legacy_txs = legacy_q.all()
            if legacy_txs:
                reverted_count, ef_reverted = _delete_linked_transactions_and_revert_ef(
                    db, request.month_key, legacy_txs
                )
                db.commit()
                logger.info(
                    "Barrido histórico en mes %s revertido: %d transacciones eliminadas, %.2f € descontados del fondo.",
                    request.month_key,
                    reverted_count,
                    ef_reverted,
                )
                return StrategyRevertResponse(
                    success=True,
                    message="Barrido revertido exitosamente. El capital vuelve a estar disponible.",
                    month_key=request.month_key,
                    transactions_reverted=reverted_count,
                    emergency_fund_reverted=ef_reverted,
                )

        return StrategyRevertResponse(
            success=False,
            message=f"No existe ninguna estrategia {request.scenario_type} aplicada en el mes {request.month_key}.",
            month_key=request.month_key,
            transactions_reverted=0,
            emergency_fund_reverted=0.0,
        )

    restore_sweep_cushion_if_needed(db, applied_entry)
    linked_txs = (
        db.query(tx_models.Transaction)
        .filter(tx_models.Transaction.applied_strategy_id == applied_entry.id)
        .all()
    )
    reverted_count, ef_reverted = _delete_linked_transactions_and_revert_ef(
        db, request.month_key, linked_txs
    )
    db.delete(applied_entry)
    db.commit()

    logger.info(
        "Estrategia %s en mes %s revertida exitosamente: %d transacciones eliminadas, %.2f € descontados del fondo de emergencia.",
        request.scenario_type,
        request.month_key,
        reverted_count,
        ef_reverted,
    )
    msg = (
        "Barrido de fin de mes revertido exitosamente. El saldo vuelve a Sin Asignar."
        if request.scenario_type == "MONTH_END_SWEEP"
        else "Estrategia revertida exitosamente. El excedente vuelve a estar disponible."
    )
    return StrategyRevertResponse(
        success=True,
        message=msg,
        month_key=request.month_key,
        transactions_reverted=reverted_count,
        emergency_fund_reverted=ef_reverted,
    )


def sweep_month_surplus(db: Session, request: SweepRequest) -> SweepResponse:
    """Ejecuta el barrido de fin de mes como entidad consolidada reversible (MONTH_END_SWEEP)."""
    tx_date = resolve_tx_date(request.month_key, db)
    ef_updated = False
    new_ef_balance = None
    created_txs = 0

    cushion_entry = (
        db.query(guideline_models.AppliedGuidelineStrategy)
        .filter(
            guideline_models.AppliedGuidelineStrategy.month == request.month_key,
            guideline_models.AppliedGuidelineStrategy.cushion_amount > 0,
            guideline_models.AppliedGuidelineStrategy.scenario_type != "MONTH_END_SWEEP",
        )
        .first()
    )
    inherit_source = cushion_entry or (
        db.query(guideline_models.AppliedGuidelineStrategy)
        .filter(
            guideline_models.AppliedGuidelineStrategy.month == request.month_key,
            guideline_models.AppliedGuidelineStrategy.scenario_type != "MONTH_END_SWEEP",
        )
        .first()
    )

    sweep_entry = (
        db.query(guideline_models.AppliedGuidelineStrategy)
        .filter(
            guideline_models.AppliedGuidelineStrategy.month == request.month_key,
            guideline_models.AppliedGuidelineStrategy.scenario_type == "MONTH_END_SWEEP",
        )
        .first()
    )
    if not sweep_entry:
        sweep_entry = guideline_models.AppliedGuidelineStrategy(
            month=request.month_key,
            scenario_type="MONTH_END_SWEEP",
            strategy_type=request.mode,
            is_partial=False,
            allocated_amount=0.0,
            cushion_amount=0.0,
            split_config=None,
        )
        db.add(sweep_entry)
        db.flush()

    mode_applied = request.mode
    new_savings_items: list[Tuple[int, float]] = []
    new_wants_items: list[Tuple[int, float]] = []
    new_needs_items: list[Tuple[int, float]] = []

    if mode_applied == "CUSTOM_SPLIT":
        raw_allocs = list(request.allocations or [])
        if not raw_allocs:
            raw_allocs = list(request.savings_allocations or []) + list(request.wants_allocations or [])
        positive_allocs = [
            item for item in raw_allocs if round(float(item.amount or 0.0), 2) > 0.0
        ]
        if not positive_allocs:
            raise ValueError("Debes indicar al menos una hucha destino con importe mayor que 0,00 €.")

        sum_allocs = round(sum(float(item.amount) for item in positive_allocs), 2)
        if abs(sum_allocs - round(float(request.amount), 2)) > 0.05:
            raise ValueError(
                f"La suma del reparto ({sum_allocs:,.2f} €) no coincide con el importe total a barrer "
                f"({request.amount:,.2f} €)."
            )

        sub_ids = {item.subcategory_id for item in positive_allocs}
        subs_found = (
            db.query(cat_models.Subcategory)
            .filter(cat_models.Subcategory.id.in_(sub_ids))
            .all()
        )
        subs_map = {s.id: s for s in subs_found}

        ef_record = db.query(ef_models.EmergencyFund).first()
        is_ef_ok = True
        if ef_record is not None:
            m_needs = resolve_monthly_needs(db, request.month_key)
            if m_needs > 0.0 or (ef_record.target_amount and ef_record.target_amount > 0.0):
                is_ef_ok = evaluate_safety_status(ef_record, max(m_needs, 0.01)).is_completed

        for item in positive_allocs:
            sub = subs_map.get(item.subcategory_id)
            cat = sub.category if sub else None
            if (
                not sub
                or bool(getattr(sub, "is_archived", False))
                or not cat
                or not is_eligible_personal_fund_subcategory(cat, sub)
            ):
                sub_lbl = sub.name if sub else f"#{item.subcategory_id}"
                raise ValueError(
                    f"La subcategoría '{sub_lbl}' no es una Hucha o Fondo elegible para el barrido."
                )
            blk = classify_category_block(cat)
            if blk == CategoryBlock.WANTS and not is_ef_ok:
                raise ValueError(
                    "Por salvaguarda patrimonial (Principio 8), no puedes desviar el barrido a "
                    "Huchas de Deseos mientras tu Fondo de Emergencia no cubra los 3 meses mínimos."
                )

        # Agrupar posibles filas duplicadas de la misma hucha manteniendo orden
        grouped_allocs: list[Tuple[int, float]] = []
        idx_map: Dict[int, int] = {}
        for item in positive_allocs:
            amt_r = round(float(item.amount), 2)
            if item.subcategory_id in idx_map:
                pos = idx_map[item.subcategory_id]
                prev_sid, prev_amt = grouped_allocs[pos]
                grouped_allocs[pos] = (prev_sid, round(prev_amt + amt_r, 2))
            else:
                idx_map[item.subcategory_id] = len(grouped_allocs)
                grouped_allocs.append((item.subcategory_id, amt_r))

        # Ajustar céntimo residual en la última fila para cuadrar exactamente con request.amount
        target_tot = round(float(request.amount), 2)
        curr_tot = round(sum(a for _, a in grouped_allocs), 2)
        if grouped_allocs and abs(target_tot - curr_tot) > 0.0:
            last_sid, last_amt = grouped_allocs[-1]
            grouped_allocs[-1] = (last_sid, round(max(0.01, last_amt + (target_tot - curr_tot)), 2))

        for sub_id, amt in grouped_allocs:
            sub = subs_map[sub_id]
            blk = classify_category_block(sub.category)
            if blk == CategoryBlock.SAVINGS and is_emergency_fund_subcategory(sub):
                updated, bal = _apply_emergency_fund_delta(db, amt)
                if updated:
                    ef_updated = True
                    new_ef_balance = bal

            db.add(
                tx_models.Transaction(
                    date=tx_date,
                    subcategory_id=sub_id,
                    amount=amt,
                    description="[Pauta] Barrido Cierre de Mes",
                    applied_strategy_id=sweep_entry.id,
                )
            )
            if blk == CategoryBlock.SAVINGS:
                new_savings_items.append((sub_id, amt))
            elif blk == CategoryBlock.WANTS:
                new_wants_items.append((sub_id, amt))
            else:
                new_needs_items.append((sub_id, amt))
            created_txs += 1

    if mode_applied == "INHERIT_STRATEGY" and inherit_source:
        split_cfg = _extract_split_config(db, inherit_source, include_names=False)
        if split_cfg:
            orig_savings = split_cfg.get("savings", [])
            orig_wants = split_cfg.get("wants", [])
            total_orig = sum(float(x.get("amount", 0.0)) for x in orig_savings + orig_wants)

            if total_orig > 0:
                allocated_so_far = 0.0
                items_to_create = []
                all_orig_items = [("savings", x) for x in orig_savings] + [("wants", x) for x in orig_wants]
                for idx, (kind, item) in enumerate(all_orig_items):
                    share = float(item.get("amount", 0.0)) / total_orig
                    if idx == len(all_orig_items) - 1:
                        item_amt = round(request.amount - allocated_so_far, 2)
                    else:
                        item_amt = round(request.amount * share, 2)
                        allocated_so_far += item_amt
                    if item_amt > 0:
                        items_to_create.append((kind, int(item["subcategory_id"]), item_amt))

                for kind, sub_id, amt in items_to_create:
                    sub = db.query(cat_models.Subcategory).filter(cat_models.Subcategory.id == sub_id).first()
                    if kind == "savings" and sub and is_emergency_fund_subcategory(sub):
                        updated, bal = _apply_emergency_fund_delta(db, amt)
                        if updated:
                            ef_updated = True
                            new_ef_balance = bal

                    strat_code = inherit_source.strategy_type or "Estrategia"
                    db.add(
                        tx_models.Transaction(
                            date=tx_date,
                            subcategory_id=sub_id,
                            amount=amt,
                            description=f"[Pauta] Barrido Fin de Mes ({strat_code})",
                            applied_strategy_id=sweep_entry.id,
                        )
                    )
                    if kind == "savings":
                        new_savings_items.append((sub_id, amt))
                    else:
                        new_wants_items.append((sub_id, amt))
                    created_txs += 1
            else:
                mode_applied = "DEFAULT_SAVINGS"
        else:
            mode_applied = "DEFAULT_SAVINGS"

    if mode_applied == "DEFAULT_SAVINGS":
        target_sub_id = request.target_subcategory_id
        if not target_sub_id:
            sub_ef = (
                db.query(cat_models.Subcategory)
                .filter(cat_models.Subcategory.name.ilike("%emergencia%"))
                .first()
            )
            if sub_ef:
                target_sub_id = sub_ef.id
            else:
                first_sav = (
                    db.query(cat_models.Subcategory)
                    .join(cat_models.Category)
                    .filter(cat_models.Category.type == "ahorro")
                    .first()
                )
                if not first_sav:
                    raise ValueError("No se encontró ninguna subcategoría de Ahorro destino.")
                target_sub_id = first_sav.id

        sub = db.query(cat_models.Subcategory).filter(cat_models.Subcategory.id == target_sub_id).first()
        if (
            not sub
            or bool(getattr(sub, "is_archived", False))
            or not sub.category
            or not is_eligible_personal_fund_subcategory(sub.category, sub)
        ):
            sub_lbl = sub.name if sub else f"#{target_sub_id}"
            raise ValueError(f"La subcategoría '{sub_lbl}' no es una Hucha elegible para el barrido.")
        blk = classify_category_block(sub.category)
        if blk == CategoryBlock.WANTS:
            ef_rec = db.query(ef_models.EmergencyFund).first()
            if ef_rec is not None:
                m_n = resolve_monthly_needs(db, request.month_key)
                if (m_n > 0.0 or (ef_rec.target_amount and ef_rec.target_amount > 0.0)) and not evaluate_safety_status(ef_rec, max(m_n, 0.01)).is_completed:
                    raise ValueError(
                        "Por salvaguarda patrimonial (Principio 8), no puedes desviar el barrido a "
                        "Huchas de Deseos mientras tu Fondo de Emergencia no cubra los 3 meses mínimos."
                    )
        if blk == CategoryBlock.SAVINGS and is_emergency_fund_subcategory(sub):
            updated, bal = _apply_emergency_fund_delta(db, request.amount)
            if updated:
                ef_updated = True
                new_ef_balance = bal

        db.add(
            tx_models.Transaction(
                date=tx_date,
                subcategory_id=target_sub_id,
                amount=request.amount,
                description="[Pauta] Barrido Cierre de Mes",
                applied_strategy_id=sweep_entry.id,
            )
        )
        rounded_amt = round(float(request.amount), 2)
        if blk == CategoryBlock.WANTS:
            new_wants_items.append((target_sub_id, rounded_amt))
        elif blk == CategoryBlock.NEEDS:
            new_needs_items.append((target_sub_id, rounded_amt))
        else:
            new_savings_items.append((target_sub_id, rounded_amt))
        created_txs += 1

    existing_cfg: Dict[str, Any] = {}
    if sweep_entry.split_config:
        try:
            parsed_cfg = json.loads(sweep_entry.split_config)
            if isinstance(parsed_cfg, dict):
                existing_cfg = parsed_cfg
        except Exception:
            existing_cfg = {}

    origin_adjustments = list(existing_cfg.get("origin_adjustments", []))
    if cushion_entry and cushion_entry.cushion_amount > 0:
        cushion_consumed = round(min(float(cushion_entry.cushion_amount), float(request.amount)), 2)
        prev_is_partial = cushion_entry.is_partial
        cushion_entry.allocated_amount = round(float(cushion_entry.allocated_amount or 0.0) + cushion_consumed, 2)
        cushion_entry.cushion_amount = round(max(0.0, float(cushion_entry.cushion_amount) - float(request.amount)), 2)
        if cushion_entry.cushion_amount <= 0:
            cushion_entry.is_partial = False
        if cushion_consumed > 0:
            origin_adjustments.append(
                {
                    "origin_strategy_id": cushion_entry.id,
                    "cushion_reduced": cushion_consumed,
                    "prev_is_partial": prev_is_partial,
                }
            )

    modes_history = list(existing_cfg.get("modes", []))
    if mode_applied not in modes_history:
        modes_history.append(mode_applied)

    sweep_entry.strategy_type = mode_applied
    sweep_entry.allocated_amount = round(float(sweep_entry.allocated_amount or 0.0) + float(request.amount), 2)
    merged_needs = _merge_allocation_items(existing_cfg.get("needs", []), new_needs_items)
    new_split_payload: Dict[str, Any] = {
        "savings": _merge_allocation_items(existing_cfg.get("savings", []), new_savings_items),
        "wants": _merge_allocation_items(existing_cfg.get("wants", []), new_wants_items),
        "modes": modes_history,
        "origin_adjustments": origin_adjustments,
    }
    if merged_needs:
        new_split_payload["needs"] = merged_needs
    sweep_entry.split_config = json.dumps(new_split_payload)

    db.commit()
    logger.info(
        "Barrido de fin de mes ejecutado en %s (Modo: %s, ID barrido: %s): %.2f € transferidos en %d transacciones.",
        request.month_key,
        mode_applied,
        sweep_entry.id,
        request.amount,
        created_txs,
    )
    return SweepResponse(
        success=True,
        message=f"Barrido de fin de mes ejecutado exitosamente ({mode_applied}).",
        amount_swept=request.amount,
        mode_applied=mode_applied,
        transactions_created=created_txs,
        emergency_fund_updated=ef_updated,
        new_emergency_fund_balance=new_ef_balance,
    )


def _create_wants_target_compensation(
    db: Session,
    source_month: str,
    target_month: str,
    amount: float,
) -> Tuple[int, float]:
    """Registra una reducción compensatoria sobre el tope global del 30% en el mes objetivo."""
    req_amt = round(float(amount or 0.0), 2)
    if req_amt <= 0.0:
        raise ValueError("El importe a compensar sobre el tope del 30% debe ser mayor a 0,00 €.")

    entry = guideline_models.MonthlyTargetAdjustment(
        month=target_month,
        block="WANTS",
        amount=req_amt,
        source_month=source_month,
        description=f"Compensación por exceso de Deseos en {source_month}",
    )
    db.add(entry)
    db.flush()
    total_adj = round(
        sum(
            float(r.amount or 0.0)
            for r in db.query(guideline_models.MonthlyTargetAdjustment)
            .filter(
                guideline_models.MonthlyTargetAdjustment.month == target_month,
                guideline_models.MonthlyTargetAdjustment.block == "WANTS",
            )
            .all()
        ),
        2,
    )
    return entry.id, total_adj


def compensate_guideline_deficit(
    db: Session, request: CompensateDeficitRequest
) -> CompensateDeficitResponse:
    """Ejecuta atómicamente compensaciones y contención presupuestaria de déficit."""
    budgets_updated = 0
    new_budget_amount = None
    target_adjusted = False
    target_adjustment_amount = None
    adjustment_id = None

    req_amt = round(float(request.amount or 0.0), 2)

    if request.action_type == DeficitActionType.WANTS_COMPENSATION_NEXT_MONTH:
        target_month = get_next_month_key(request.month_key)
        if req_amt <= 0.0:
            raise ValueError("El importe a compensar debe ser mayor a 0,00 €.")
        if request.target_subcategory_id is None:
            adjustment_id, target_adjustment_amount = _create_wants_target_compensation(
                db, request.month_key, target_month, req_amt
            )
            target_adjusted = True
            msg = (
                f"Ajuste compensatorio aplicado al Tope Global del 30% en {target_month}: "
                f"-{req_amt:.2f} € (acumulado -{target_adjustment_amount:.2f} €)."
            )
        else:
            wants_avail = _resolve_target_month_wants_budgets(db, target_month)
            match = next((item for item in wants_avail if item[0] == request.target_subcategory_id), None)
            if match is None:
                raise ValueError("La subcategoría indicada no pertenece al bloque Deseos y Estilo de vida.")
            _, sub_name, avail_budget = match
            if avail_budget < req_amt:
                raise ValueError(
                    f"La subcategoría '{sub_name}' solo dispone de {avail_budget:.2f} € presupuestados "
                    f"en {target_month}, insuficiente para compensar {req_amt:.2f} €. Selecciona una "
                    f"subcategoría con saldo suficiente o aplica el recorte al Tope Global del 30%."
                )
            new_budget_amount = _decrement_budget_with_base_fallback(
                db, target_month, request.target_subcategory_id, req_amt
            )
            budgets_updated = 1
            msg = f"Ajuste compensatorio programado para {target_month}: presupuesto reducido en {req_amt:.2f} €."

    elif request.action_type == DeficitActionType.WANTS_TARGET_COMPENSATION_NEXT_MONTH:
        target_month = get_next_month_key(request.month_key)
        adjustment_id, target_adjustment_amount = _create_wants_target_compensation(
            db, request.month_key, target_month, req_amt
        )
        target_adjusted = True
        msg = (
            f"Ajuste compensatorio aplicado al Tope Global del 30% en {target_month}: "
            f"-{req_amt:.2f} € (acumulado -{target_adjustment_amount:.2f} €)."
        )

    elif request.action_type == DeficitActionType.NEEDS_ABSORPTION_CURRENT_WANTS:
        target_month = request.month_key
        if not request.target_subcategory_id:
            raise ValueError("Se requiere target_subcategory_id para amortiguar desde Deseos.")
        if req_amt <= 0.0:
            raise ValueError("El importe a amortiguar debe ser mayor a 0,00 €.")
        wants_avail = _resolve_target_month_wants_budgets(db, target_month)
        match = next((item for item in wants_avail if item[0] == request.target_subcategory_id), None)
        if match is None:
            raise ValueError("La subcategoría indicada no pertenece al bloque Deseos y Estilo de vida.")
        _, sub_name, avail_budget = match
        if avail_budget < req_amt:
            raise ValueError(
                f"La subcategoría '{sub_name}' solo dispone de {avail_budget:.2f} € presupuestados "
                f"en {target_month}, insuficiente para amortiguar {req_amt:.2f} €."
            )
        new_budget_amount = _decrement_budget_with_base_fallback(
            db, target_month, request.target_subcategory_id, req_amt
        )
        budgets_updated = 1
        msg = f"Amortiguación aplicada en {target_month}: presupuesto de Deseos reducido en {req_amt:.2f} € para cubrir Necesidades."

    elif request.action_type == DeficitActionType.FREEZE_WANTS:
        target_month = request.month_key
        sub_ids = request.target_subcategory_ids or (
            [request.target_subcategory_id] if request.target_subcategory_id else []
        )
        if not sub_ids:
            raise ValueError("Se requiere al menos una subcategoría para congelar Deseos.")
        for s_id in sub_ids:
            b = (
                db.query(pres_models.MonthlyBudget)
                .filter(
                    pres_models.MonthlyBudget.month == target_month,
                    pres_models.MonthlyBudget.subcategory_id == s_id,
                )
                .first()
            )
            if b:
                b.amount = 0.0
            else:
                db.add(
                    pres_models.MonthlyBudget(
                        month=target_month,
                        subcategory_id=s_id,
                        amount=0.0,
                    )
                )
            budgets_updated += 1
        new_budget_amount = 0.0
        msg = f"Congelación aplicada en {target_month}: {budgets_updated} partidas de Deseos fijadas a 0.00 €."
    else:
        raise ValueError(f"Acción no reconocida: {request.action_type}")

    db.commit()
    logger.info("Acción de déficit %s completada en %s: %s", request.action_type, target_month, msg)
    return CompensateDeficitResponse(
        success=True,
        message=msg,
        target_month=target_month,
        budgets_updated=budgets_updated,
        new_budget_amount=new_budget_amount,
        target_adjusted=target_adjusted,
        target_adjustment_amount=target_adjustment_amount,
        adjustment_id=adjustment_id,
    )
