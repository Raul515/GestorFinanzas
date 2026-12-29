"""
Servicio del Dominio: Salvaguarda de Seguridad Patrimonial (Safety Guard).
Implementa la regla constitucional de protección (Principio 5):
Queda terminantemente prohibido sugerir, asignar o permitir inversiones con riesgo si el fondo
de emergencia no cubre al menos el número de meses objetivo (mínimo 3 meses) de necesidades esenciales.
"""

import calendar
import datetime
import logging
from typing import Dict, List, Optional
from sqlalchemy.orm import Session, selectinload

from backend.domain.constants import (
    CategoryBlock,
    classify_category_block,
    is_emergency_fund_subcategory,
)
from backend.domain.models import budgets as pres_models
from backend.domain.models import categories as cat_models
from backend.domain.models import transactions as tx_models
from backend.domain.models.emergency_fund import EmergencyFund
from backend.domain.schemas.emergency_fund import SafetyStatusResponse
from backend.services.financial_cycle_service import (
    get_financial_cycle_range_for_month,
    resolve_current_cycle_key,
)

logger = logging.getLogger(__name__)


def apply_ef_budget_delta(
    db: Session,
    delta: float,
    target_mes: Optional[str] = None,
) -> None:
    """Ajusta el saldo del Fondo de Emergencia ante cambios presupuestarios manteniendo coherencia con Safety Guard."""
    rounded_delta = round(float(delta or 0.0), 2)
    if abs(rounded_delta) <= 0.0:
        return
    fund = db.query(EmergencyFund).first()
    if not fund:
        fund = EmergencyFund(
            current_balance=0.0,
            target_months=3,
            target_amount=0.0,
            is_completed=False,
        )
        db.add(fund)
        db.flush()
    fund.current_balance = round(max(0.0, float(fund.current_balance or 0.0) + rounded_delta), 2)
    monthly_needs = resolve_monthly_needs(db, target_mes)
    sync_fund_state(fund, monthly_needs)


def ensure_current_month_initialized(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> bool:
    """
    Materializa de forma idempotente la plantilla 'BASE' en el mes actual real (Día 1),
    únicamente para subcategorías que aún no tengan fila propia y nunca sobre meses
    personalizados completamente (CUSTOM_FULL) ni en meses futuros/pasados.
    """
    current_ym = resolve_current_cycle_key(db, target_date)
    init_row = (
        db.query(pres_models.BudgetMonthInitialization)
        .filter(pres_models.BudgetMonthInitialization.month == current_ym)
        .first()
    )

    ef_subcat_ids = {
        s.id
        for s in db.query(cat_models.Subcategory).all()
        if is_emergency_fund_subcategory(s)
    }

    if init_row is not None:
        if init_row.source == "CUSTOM_FULL" and not init_row.ef_budget_synced:
            ef_rows = []
            if ef_subcat_ids:
                ef_rows = (
                    db.query(pres_models.MonthlyBudget)
                    .filter(
                        pres_models.MonthlyBudget.month == current_ym,
                        pres_models.MonthlyBudget.subcategory_id.in_(ef_subcat_ids),
                    )
                    .all()
                )
            ef_delta = round(sum(float(r.amount or 0.0) for r in ef_rows), 2)
            init_row.ef_budget_synced = True
            if ef_delta > 0.0:
                apply_ef_budget_delta(db, ef_delta, target_mes=current_ym)
            db.commit()
            return True
        return False

    from backend.domain.models import fixed_commitments as fc_models

    active_templates = (
        db.query(fc_models.FixedCommitmentTemplate)
        .filter(fc_models.FixedCommitmentTemplate.is_active.is_(True))
        .order_by(fc_models.FixedCommitmentTemplate.id.asc())
        .all()
    )
    base_list = (
        db.query(pres_models.MonthlyBudget)
        .filter(pres_models.MonthlyBudget.month == "BASE")
        .all()
    )
    if not active_templates and not base_list:
        return False

    existing_specific = (
        db.query(pres_models.MonthlyBudget)
        .filter(pres_models.MonthlyBudget.month == current_ym)
        .all()
    )
    existing_sub_ids = {s.subcategory_id for s in existing_specific}

    # Materializar también las partidas fijas detalladas del ciclo si hay plantillas activas
    existing_fc_count = (
        db.query(fc_models.MonthlyFixedCommitment)
        .filter(fc_models.MonthlyFixedCommitment.month == current_ym)
        .count()
    )
    if active_templates and existing_fc_count == 0:
        for tpl in active_templates:
            db.add(
                fc_models.MonthlyFixedCommitment(
                    month=current_ym,
                    template_id=tpl.id,
                    name=tpl.name,
                    subcategory_id=tpl.subcategory_id,
                    amount=round(float(tpl.amount or 0.0), 2),
                    charge_day=tpl.charge_day,
                    is_modified_from_template=False,
                )
            )
        db.flush()

    source_totals: Dict[int, float] = {}
    if active_templates:
        for tpl in active_templates:
            source_totals[tpl.subcategory_id] = round(
                source_totals.get(tpl.subcategory_id, 0.0) + round(float(tpl.amount or 0.0), 2),
                2,
            )
    else:
        for b in base_list:
            source_totals[b.subcategory_id] = round(float(b.amount or 0.0), 2)

    ef_delta = 0.0
    inserted = 0
    for sub_id, amt in source_totals.items():
        if sub_id not in existing_sub_ids:
            db.add(
                pres_models.MonthlyBudget(
                    month=current_ym,
                    subcategory_id=sub_id,
                    amount=amt,
                )
            )
            inserted += 1
            if sub_id in ef_subcat_ids and amt > 0.0:
                ef_delta = round(ef_delta + amt, 2)

    db.add(
        pres_models.BudgetMonthInitialization(
            month=current_ym,
            source="BASE_DAY1",
            ef_budget_synced=True,
        )
    )
    db.flush()

    if ef_delta > 0.0:
        apply_ef_budget_delta(db, ef_delta, target_mes=current_ym)

    db.commit()
    logger.info(
        "Materialización Día 1 ejecutada en %s: %d partidas copiadas desde BASE (EF delta: %.2f €).",
        current_ym,
        inserted,
        ef_delta,
    )
    return True


def get_effective_monthly_budgets(
    db: Session,
    month: str,
    target_date: Optional[datetime.date] = None,
) -> List[pres_models.MonthlyBudget]:
    """
    Retorna las asignaciones presupuestarias reales de `month`.
    Para 'BASE' devuelve la plantilla base.
    Para el mes en curso real (YYYY-MM), asegura la materialización idempotente del Día 1.
    Nunca fusiona virtualmente 'BASE' sobre meses pasados ni futuros aún no iniciados.
    """
    if month == "BASE":
        return (
            db.query(pres_models.MonthlyBudget)
            .filter(pres_models.MonthlyBudget.month == "BASE")
            .all()
        )

    current_ym = resolve_current_cycle_key(db, target_date)
    if month == current_ym:
        ensure_current_month_initialized(db, target_date=target_date)

    return (
        db.query(pres_models.MonthlyBudget)
        .filter(pres_models.MonthlyBudget.month == month)
        .all()
    )


def resolve_monthly_needs(db: Session, mes: Optional[str] = None) -> float:
    """
    Calcula el gasto mensual de referencia presupuestado en Necesidades Básicas
    para un mes, su fusión con BASE o el fallback histórico más reciente.
    """
    categories = db.query(cat_models.Category).all()
    cat_nec = next(
        (c for c in categories if classify_category_block(c) == CategoryBlock.NEEDS),
        None,
    )
    if not cat_nec:
        return 0.0

    subcats = (
        db.query(cat_models.Subcategory)
        .filter(cat_models.Subcategory.category_id == cat_nec.id)
        .all()
    )
    subcat_ids = {s.id for s in subcats}
    if not subcat_ids:
        return 0.0

    target_mes = mes or resolve_current_cycle_key(db)
    effective = get_effective_monthly_budgets(db, target_mes)
    val = sum(float(p.amount or 0.0) for p in effective if p.subcategory_id in subcat_ids)
    if val > 0:
        return round(val, 2)

    # Fallback 1: Mes más reciente con presupuesto de Necesidades configurado (> 0)
    recent_budget_rows = (
        db.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.subcategory_id.in_(subcat_ids),
            pres_models.MonthlyBudget.amount > 0,
            pres_models.MonthlyBudget.month != "BASE",
        )
        .order_by(pres_models.MonthlyBudget.month.desc())
        .all()
    )
    seen_months: List[str] = []
    for row in recent_budget_rows:
        if row.month not in seen_months:
            seen_months.append(row.month)
    for m_str in seen_months:
        m_pres = (
            db.query(pres_models.MonthlyBudget)
            .filter(
                pres_models.MonthlyBudget.month == m_str,
                pres_models.MonthlyBudget.subcategory_id.in_(subcat_ids),
            )
            .all()
        )
        m_val = sum(float(p.amount or 0.0) for p in m_pres)
        if m_val > 0:
            return round(m_val, 2)

    # Fallback 2: Transacciones de Necesidades registradas en el mes más reciente (rango Date exacto)
    recent_tx = (
        db.query(tx_models.Transaction)
        .filter(
            tx_models.Transaction.subcategory_id.in_(subcat_ids),
            tx_models.Transaction.amount > 0,
        )
        .order_by(tx_models.Transaction.date.desc())
        .first()
    )
    if recent_tx and recent_tx.date:
        tx_cycle_key = resolve_current_cycle_key(db, recent_tx.date)
        start_d, end_d = get_financial_cycle_range_for_month(db, tx_cycle_key)
        month_txs = (
            db.query(tx_models.Transaction)
            .options(selectinload(tx_models.Transaction.reimbursements))
            .filter(
                tx_models.Transaction.subcategory_id.in_(subcat_ids),
                tx_models.Transaction.reimburses_transaction_id.is_(None),
                tx_models.Transaction.date.between(start_d, end_d),
            )
            .all()
        )
        tx_sum = sum(float(t.net_amount or 0.0) for t in month_txs)
        if tx_sum > 0:
            return round(tx_sum, 2)

    return 0.0


def evaluate_safety_status(
    fund: EmergencyFund,
    monthly_needs: float,
) -> SafetyStatusResponse:
    """
    Evalúa la cobertura actual del fondo de emergencia frente al gasto mensual en necesidades básicas.
    Retorna un objeto estructurado SafetyStatusResponse con métricas cuantitativas y mensaje diagnóstico.
    """
    monthly_needs = max(0.0, round(monthly_needs, 2))
    target_months = max(3, fund.target_months)
    current_balance = max(0.0, round(fund.current_balance, 2))
    prev_target = fund.target_amount if fund.target_amount is not None else 0.0

    # Si no hay necesidades en el mes pero el fondo ya tiene una meta previa (> 0),
    # inferir las necesidades de referencia para mantener la consistencia global del estado
    if monthly_needs <= 0.0 and prev_target > 0:
        monthly_needs = round(prev_target / target_months, 2)

    target_amount = round(target_months * monthly_needs, 2)

    if monthly_needs <= 0.0:
        coverage_months = 0.0
        is_completed = False
        can_invest = False
        gap = 0.0
        message = (
            "Presupuesto de necesidades básicas no configurado o en 0 €. "
            "Configure sus gastos de Necesidades Básicas en la plantilla BASE "
            "para calcular su meta de seguridad."
        )
    else:
        coverage_months = round(current_balance / monthly_needs, 2)
        is_completed = current_balance >= target_amount
        can_invest = is_completed
        gap = round(max(0.0, target_amount - current_balance), 2)

        if is_completed:
            message = (
                f"Fondo de seguridad cubierto: {coverage_months:.1f} meses de gastos esenciales "
                f"({current_balance:,.2f} € acumulados frente a meta de {target_amount:,.2f} €). "
                "Habilitado para evaluar inversiones en activos de riesgo."
            )
        else:
            message = (
                f"Fondo de seguridad en construcción: {coverage_months:.1f} / {target_months} meses cubiertos "
                f"({current_balance:,.2f} € de {target_amount:,.2f} €). "
                f"Faltan {gap:,.2f} € para completar la reserva mínima. "
                "Se bloquean recomendaciones de inversión en activos de riesgo."
            )

    return SafetyStatusResponse(
        current_balance=current_balance,
        target_amount=target_amount,
        coverage_months=coverage_months,
        target_months=target_months,
        monthly_needs_reference=monthly_needs,
        is_completed=is_completed,
        can_invest=can_invest,
        gap=gap,
        message=message,
        investing_allowed=can_invest,
        target_3m=target_amount,
    )


def sync_fund_state(
    fund: EmergencyFund,
    monthly_needs: float,
) -> EmergencyFund:
    """
    Actualiza los campos target_amount e is_completed de la entidad EmergencyFund
    en función de las necesidades mensuales vigentes y el saldo actual.
    """
    prev_target = fund.target_amount if fund.target_amount is not None else 0.0
    status = evaluate_safety_status(fund, monthly_needs)
    if status.target_amount > 0:
        fund.target_amount = status.target_amount
        fund.is_completed = status.is_completed
    elif prev_target > 0 and fund.current_balance >= prev_target:
        fund.is_completed = True
    return fund

