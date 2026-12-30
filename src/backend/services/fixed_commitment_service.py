"""
Servicio SSOT de Compromisos Fijos Mensuales y Onboarding Guiado (Spec 023 - Paquete A7).
Mantiene la sincronización atómica entre FixedCommitmentTemplate / MonthlyFixedCommitment
y MonthlyBudget ('BASE' y 'YYYY-MM'), preservando SafetyGuard, Huchas Personales y Pautas RF-9.
"""

import datetime
import logging
from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from backend.domain.constants import (
    CategoryBlock,
    classify_category_block,
    is_emergency_fund_subcategory,
    is_income_category,
)
from backend.domain.models import (
    budgets as pres_models,
    categories as cat_models,
    emergency_fund as ef_models,
    financial_cycle as fc_cycle_models,
    fixed_commitments as fc_models,
    transactions as tx_models,
)
from backend.domain.schemas.fixed_commitments import (
    FixedCommitmentTemplateCreate,
    FixedCommitmentTemplateItem,
    FixedCommitmentTemplateUpdate,
    FixedCommitmentsTemplatesResponse,
    MonthlyFixedCommitmentItem,
    MonthlyFixedCommitmentsResponse,
    OnboardingApplyRequest,
    OnboardingApplyResponse,
    OnboardingStatusResponse,
)
from backend.services.financial_cycle_service import (
    _candidate_starts_for_day,
    get_active_cycle_start_day,
    get_financial_cycle_config,
    get_financial_cycle_range_for_month,
    resolve_current_cycle_key,
    update_cycle_start_day,
)
from backend.services.personal_funds_service import validate_no_negative_fund_impact
from backend.services.safety_guard import (
    apply_ef_budget_delta,
    ensure_current_month_initialized,
    resolve_monthly_needs,
    sync_fund_state,
)
from backend.utils.dates import nominal_cycle_key_for_start

logger = logging.getLogger(__name__)


def _classify_block_str(cat: Optional[cat_models.Category]) -> str:
    """Retorna el bloque normalizado en inglés ('INCOME', 'NEEDS', 'WANTS', 'SAVINGS')."""
    if is_income_category(cat):
        return "INCOME"
    block = classify_category_block(cat)
    if block == CategoryBlock.NEEDS:
        return "NEEDS"
    if block == CategoryBlock.WANTS:
        return "WANTS"
    if block == CategoryBlock.SAVINGS:
        return "SAVINGS"
    return "WANTS"


def resolve_charge_date_in_cycle(
    charge_day: Optional[int],
    cycle_start: datetime.date,
    cycle_end: datetime.date,
) -> Optional[datetime.date]:
    """Resuelve la fecha exacta dentro de `[cycle_start, cycle_end]` para `charge_day` (1..28)."""
    if charge_day is None:
        return None
    if charge_day < 1 or charge_day > 28:
        return None
    cursor = cycle_start
    while cursor <= cycle_end:
        if cursor.day == charge_day:
            return cursor
        cursor += datetime.timedelta(days=1)
    return None


def _compute_kpi_totals(items: List[Tuple[str, float]]) -> Tuple[float, float, float, float, float]:
    """Calcula `(income, needs, wants, savings, free_variable_margin)` redondeados a 2 decimales."""
    income = 0.0
    needs = 0.0
    wants = 0.0
    savings = 0.0
    for block, amt in items:
        val = round(amt or 0.0, 2)
        if block == "INCOME":
            income += val
        elif block == "NEEDS":
            needs += val
        elif block == "WANTS":
            wants += val
        elif block == "SAVINGS":
            savings += val
    income = round(income, 2)
    needs = round(needs, 2)
    wants = round(wants, 2)
    savings = round(savings, 2)
    free_margin = round(income - (needs + wants + savings), 2)
    return income, needs, wants, savings, free_margin


def _to_template_item(tpl: fc_models.FixedCommitmentTemplate) -> FixedCommitmentTemplateItem:
    sub = tpl.subcategory
    cat = sub.category if sub else None
    return FixedCommitmentTemplateItem(
        id=tpl.id,
        name=tpl.name,
        subcategory_id=tpl.subcategory_id,
        subcategory_name=sub.name if sub else f"Subcategoría #{tpl.subcategory_id}",
        category_id=cat.id if cat else 0,
        category_name=cat.name if cat else "General",
        block=_classify_block_str(cat),
        amount=round(tpl.amount or 0.0, 2),
        charge_day=tpl.charge_day,
        is_active=tpl.is_active,
    )


def _to_monthly_item(
    row: fc_models.MonthlyFixedCommitment,
    cycle_start: datetime.date,
    cycle_end: datetime.date,
) -> MonthlyFixedCommitmentItem:
    sub = row.subcategory
    cat = sub.category if sub else None
    tpl = row.template
    due = resolve_charge_date_in_cycle(row.charge_day, cycle_start, cycle_end)
    return MonthlyFixedCommitmentItem(
        id=row.id,
        month=row.month,
        template_id=row.template_id,
        name=row.name,
        subcategory_id=row.subcategory_id,
        subcategory_name=sub.name if sub else f"Subcategoría #{row.subcategory_id}",
        category_id=cat.id if cat else 0,
        category_name=cat.name if cat else "General",
        block=_classify_block_str(cat),
        amount=round(row.amount or 0.0, 2),
        charge_day=row.charge_day,
        due_date=due.isoformat() if due else None,
        template_amount=round(tpl.amount, 2) if tpl is not None else None,
        is_modified_from_template=row.is_modified_from_template,
    )


def migrate_legacy_budgets_to_fixed_commitments(db: Session) -> bool:
    """
    Migración idempotente sin pérdida desde `monthly_budgets` ('BASE' y 'YYYY-MM' > 0)
    hacia `fixed_commitment_templates` y `monthly_fixed_commitments`.
    Garantiza desviación contable de 0,00 € para usuarios existentes.
    """
    changed = False
    subcats_map = {s.id: s for s in db.query(cat_models.Subcategory).all()}

    # 1. Poblar plantillas desde BASE si aún no existen plantillas pero sí BASE > 0
    templates_count = db.query(fc_models.FixedCommitmentTemplate).count()
    if templates_count == 0:
        base_rows = (
            db.query(pres_models.MonthlyBudget)
            .filter(
                pres_models.MonthlyBudget.month == "BASE",
                pres_models.MonthlyBudget.amount > 0.0,
            )
            .order_by(pres_models.MonthlyBudget.subcategory_id.asc())
            .all()
        )
        for b in base_rows:
            sub = subcats_map.get(b.subcategory_id)
            if not sub:
                continue
            db.add(
                fc_models.FixedCommitmentTemplate(
                    name=sub.name[:120],
                    subcategory_id=b.subcategory_id,
                    amount=round(b.amount or 0.0, 2),
                    charge_day=None,
                    is_active=True,
                )
            )
            changed = True
        if changed:
            db.flush()

    # 2. Poblar ciclos YYYY-MM existentes con MonthlyBudget > 0 que aún no tengan filas en monthly_fixed_commitments
    existing_months_with_fc = {
        row[0]
        for row in db.query(fc_models.MonthlyFixedCommitment.month).distinct().all()
    }
    legacy_month_rows = (
        db.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.month != "BASE",
            pres_models.MonthlyBudget.amount > 0.0,
        )
        .order_by(
            pres_models.MonthlyBudget.month.asc(),
            pres_models.MonthlyBudget.subcategory_id.asc(),
        )
        .all()
    )
    rows_by_month: Dict[str, List[pres_models.MonthlyBudget]] = defaultdict(list)
    for row in legacy_month_rows:
        if row.month not in existing_months_with_fc:
            rows_by_month[row.month].append(row)

    if rows_by_month:
        templates = db.query(fc_models.FixedCommitmentTemplate).order_by(fc_models.FixedCommitmentTemplate.id.asc()).all()
        templates_by_sub: Dict[int, List[fc_models.FixedCommitmentTemplate]] = defaultdict(list)
        for tpl in templates:
            templates_by_sub[tpl.subcategory_id].append(tpl)

        for month_key, mb_rows in rows_by_month.items():
            for b in mb_rows:
                sub = subcats_map.get(b.subcategory_id)
                if not sub:
                    continue
                amt = round(b.amount or 0.0, 2)
                matching_tpls = templates_by_sub.get(b.subcategory_id, [])
                if len(matching_tpls) == 1:
                    tpl = matching_tpls[0]
                    db.add(
                        fc_models.MonthlyFixedCommitment(
                            month=month_key,
                            template_id=tpl.id,
                            name=tpl.name,
                            subcategory_id=b.subcategory_id,
                            amount=amt,
                            charge_day=tpl.charge_day,
                            is_modified_from_template=(amt != round(tpl.amount or 0.0, 2)),
                        )
                    )
                else:
                    db.add(
                        fc_models.MonthlyFixedCommitment(
                            month=month_key,
                            template_id=None,
                            name=sub.name[:120],
                            subcategory_id=b.subcategory_id,
                            amount=amt,
                            charge_day=None,
                            is_modified_from_template=True,
                        )
                    )
                changed = True

    if changed:
        db.commit()
        logger.info("Migración idempotente de presupuestos legacy a compromisos fijos completada.")
    return changed


def _sync_base_monthly_budgets(db: Session) -> None:
    """Recalcula `monthly_budgets(month='BASE')` a partir de las plantillas activas."""
    active_templates = (
        db.query(fc_models.FixedCommitmentTemplate)
        .filter(fc_models.FixedCommitmentTemplate.is_active.is_(True))
        .all()
    )
    sum_by_sub: Dict[int, float] = defaultdict(float)
    for tpl in active_templates:
        sum_by_sub[tpl.subcategory_id] = round(
            sum_by_sub[tpl.subcategory_id] + round(tpl.amount or 0.0, 2),
            2,
        )

    existing_base = (
        db.query(pres_models.MonthlyBudget)
        .filter(pres_models.MonthlyBudget.month == "BASE")
        .all()
    )
    existing_map = {b.subcategory_id: b for b in existing_base}

    for sub_id in set(existing_map.keys()) | set(sum_by_sub.keys()):
        new_amt = round(sum_by_sub.get(sub_id, 0.0), 2)
        if sub_id in existing_map:
            existing_map[sub_id].amount = new_amt
        elif new_amt > 0.0:
            db.add(
                pres_models.MonthlyBudget(
                    month="BASE",
                    subcategory_id=sub_id,
                    amount=new_amt,
                )
            )
    db.flush()


def _sync_concrete_month_budgets(
    db: Session,
    month: str,
    target_date: Optional[datetime.date] = None,
    sync_emergency_fund: bool = True,
) -> float:
    """
    Sincroniza `monthly_budgets(month=YYYY-MM)` desde `monthly_fixed_commitments(month=YYYY-MM)`
    aplicando la guardia anti-negativos `validate_no_negative_fund_impact` y `apply_ef_budget_delta`.
    Retorna el delta aplicado sobre el Fondo de Emergencia.
    """
    current_ym = resolve_current_cycle_key(db, target_date)
    monthly_items = (
        db.query(fc_models.MonthlyFixedCommitment)
        .filter(fc_models.MonthlyFixedCommitment.month == month)
        .all()
    )
    sum_by_sub: Dict[int, float] = defaultdict(float)
    for item in monthly_items:
        sum_by_sub[item.subcategory_id] = round(
            sum_by_sub[item.subcategory_id] + round(item.amount or 0.0, 2),
            2,
        )

    existing_rows = (
        db.query(pres_models.MonthlyBudget)
        .filter(pres_models.MonthlyBudget.month == month)
        .all()
    )
    existing_map = {b.subcategory_id: b for b in existing_rows}
    old_map = {b.subcategory_id: round(b.amount or 0.0, 2) for b in existing_rows}

    proposed_deltas: Dict[int, float] = {}
    all_sub_ids = set(existing_map.keys()) | set(sum_by_sub.keys())
    for sub_id in all_sub_ids:
        new_amt = round(sum_by_sub.get(sub_id, 0.0), 2)
        old_amt = old_map.get(sub_id, 0.0)
        delta = round(new_amt - old_amt, 2)
        if delta != 0.0:
            proposed_deltas[sub_id] = delta

    if month <= current_ym and proposed_deltas:
        validate_no_negative_fund_impact(db, proposed_deltas)

    for sub_id in all_sub_ids:
        new_amt = round(sum_by_sub.get(sub_id, 0.0), 2)
        if sub_id in existing_map:
            existing_map[sub_id].amount = new_amt
        elif new_amt > 0.0:
            db.add(
                pres_models.MonthlyBudget(
                    month=month,
                    subcategory_id=sub_id,
                    amount=new_amt,
                )
            )

    init_row = (
        db.query(pres_models.BudgetMonthInitialization)
        .filter(pres_models.BudgetMonthInitialization.month == month)
        .first()
    )
    if init_row is None:
        db.add(
            pres_models.BudgetMonthInitialization(
                month=month,
                source="BASE_DAY1",
                ef_budget_synced=(month <= current_ym),
            )
        )
    db.flush()

    ef_delta = 0.0
    if month <= current_ym and proposed_deltas:
        ef_subcat_ids = {
            s.id
            for s in db.query(cat_models.Subcategory).all()
            if is_emergency_fund_subcategory(s)
        }
        for sub_id, delta in proposed_deltas.items():
            if sub_id in ef_subcat_ids:
                ef_delta = round(ef_delta + delta, 2)
        if sync_emergency_fund and abs(ef_delta) > 0.0:
            apply_ef_budget_delta(db, ef_delta, target_mes=current_ym)
    return ef_delta


def materialize_templates_for_cycle(db: Session, month: str) -> int:
    """
    Copia las plantillas activas en `monthly_fixed_commitments(month=month)` si aún no existen filas
    para ese ciclo. Retorna el número de filas creadas.
    """
    existing_count = (
        db.query(fc_models.MonthlyFixedCommitment)
        .filter(fc_models.MonthlyFixedCommitment.month == month)
        .count()
    )
    if existing_count > 0:
        return 0

    active_templates = (
        db.query(fc_models.FixedCommitmentTemplate)
        .filter(fc_models.FixedCommitmentTemplate.is_active.is_(True))
        .order_by(fc_models.FixedCommitmentTemplate.id.asc())
        .all()
    )
    created = 0
    for tpl in active_templates:
        db.add(
            fc_models.MonthlyFixedCommitment(
                month=month,
                template_id=tpl.id,
                name=tpl.name,
                subcategory_id=tpl.subcategory_id,
                amount=round(tpl.amount or 0.0, 2),
                charge_day=tpl.charge_day,
                is_modified_from_template=False,
            )
        )
        created += 1
    if created > 0:
        db.flush()
    return created


def apply_rf9_budget_reduction_to_monthly_commitments(
    db: Session,
    target_month: str,
    subcategory_id: int,
    delta_amount: float,
) -> None:
    """
    Mantiene la paridad entre `monthly_fixed_commitments` y `monthly_budgets` cuando
    la Compensación RF-9 (Spec 008) recorta una subcategoría de Deseos en `M+1`.
    """
    remaining = round(delta_amount or 0.0, 2)
    if remaining <= 0.0:
        return
    rows = (
        db.query(fc_models.MonthlyFixedCommitment)
        .filter(
            fc_models.MonthlyFixedCommitment.month == target_month,
            fc_models.MonthlyFixedCommitment.subcategory_id == subcategory_id,
        )
        .order_by(fc_models.MonthlyFixedCommitment.id.desc())
        .all()
    )
    for row in rows:
        if remaining <= 0.0:
            break
        cur_amt = round(row.amount or 0.0, 2)
        if cur_amt <= 0.0:
            continue
        cut = round(min(cur_amt, remaining), 2)
        row.amount = round(max(0.0, cur_amt - cut), 2)
        row.is_modified_from_template = True
        remaining = round(remaining - cut, 2)


def is_onboarding_pending(db: Session) -> bool:
    """Retorna True únicamente si el perfil personal está completamente vacío (sin fijos, presupuestos ni transacciones)."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    has_templates = db.query(fc_models.FixedCommitmentTemplate).count() > 0
    if has_templates:
        return False
    has_positive_budgets = (
        db.query(pres_models.MonthlyBudget)
        .filter(pres_models.MonthlyBudget.amount > 0.0)
        .count()
        > 0
    )
    if has_positive_budgets:
        return False
    has_transactions = db.query(tx_models.Transaction).count() > 0
    return not has_transactions


def get_onboarding_status(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> OnboardingStatusResponse:
    """Devuelve el estado de onboarding y la precarga completa de ciclo, plantillas y Fondo de Emergencia."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    pending = is_onboarding_pending(db)
    cycle_cfg = get_financial_cycle_config(db, target_date=target_date)
    templates = (
        db.query(fc_models.FixedCommitmentTemplate)
        .options(
            joinedload(fc_models.FixedCommitmentTemplate.subcategory).joinedload(
                cat_models.Subcategory.category
            )
        )
        .order_by(fc_models.FixedCommitmentTemplate.id.asc())
        .all()
    )
    ef = db.query(ef_models.EmergencyFund).first()
    monthly_needs = resolve_monthly_needs(db, cycle_cfg.current_month_key)
    return OnboardingStatusResponse(
        is_onboarding_pending=pending,
        has_existing_data=not pending,
        cycle_start_day=cycle_cfg.cycle_start_day,
        current_month_key=cycle_cfg.current_month_key,
        current_cycle_start=cycle_cfg.current_cycle_start.isoformat(),
        current_cycle_end=cycle_cfg.current_cycle_end.isoformat(),
        emergency_fund_balance=round(ef.current_balance or 0.0, 2) if ef else 0.0,
        emergency_fund_target_months=ef.target_months or 3 if ef else 3,
        emergency_fund_monthly_needs=round(monthly_needs or 0.0, 2),
        templates=[_to_template_item(t) for t in templates],
    )


def apply_onboarding_setup(
    db: Session,
    payload: OnboardingApplyRequest,
    target_date: Optional[datetime.date] = None,
) -> OnboardingApplyResponse:
    """
    Aplica de forma atómica los 4 pasos del Asistente de Configuración Inicial:
    1) Ciclo financiero (siendo inmediato en BD vacía o respetando Spec 019 si hay histórico).
    2) Lista ilimitada de ingresos/gastos/ahorros fijos mensuales con día opcional 1..28.
    3) Propagación opcional al ciclo actual con guardias anti-negativos.
    4) Saldo actual y meses objetivo del Fondo de Emergencia (sin doble conteo).
    """
    migrate_legacy_budgets_to_fixed_commitments(db)
    today = target_date or datetime.date.today()

    if payload.emergency_fund_target_months < 3:
        raise ValueError("El objetivo del Fondo de Emergencia no puede ser inferior a 3 meses (Principio 8).")

    # Validar existencia de todas las subcategorías antes de mutar
    valid_sub_ids = {s.id for s in db.query(cat_models.Subcategory).all()}
    for item in payload.items:
        if item.subcategory_id not in valid_sub_ids:
            raise ValueError(f"La subcategoría {item.subcategory_id} no existe.")

    is_brand_new_db = (
        db.query(fc_cycle_models.FinancialCycleRule).count() == 0
        and db.query(tx_models.Transaction).count() == 0
        and db.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.month != "BASE",
            pres_models.MonthlyBudget.amount > 0.0,
        )
        .count()
        == 0
    )

    cycle_message: Optional[str] = None
    try:
        # Paso 1: Día de inicio del ciclo financiero
        if is_brand_new_db:
            if payload.cycle_start_day != 1:
                recent_start, _ = _candidate_starts_for_day(today, payload.cycle_start_day)
                eff_key = nominal_cycle_key_for_start(recent_start, payload.cycle_start_day)
                db.add(
                    fc_cycle_models.FinancialCycleRule(
                        effective_from_month=eff_key,
                        cycle_start_day=payload.cycle_start_day,
                        effective_start_date=recent_start,
                    )
                )
                db.flush()
                cycle_message = (
                    f"Ciclo financiero inicial configurado el día {payload.cycle_start_day} "
                    f"(ciclo actual {eff_key} desde el {recent_start.strftime('%d/%m/%Y')})."
                )
        else:
            current_day = get_active_cycle_start_day(db, target_date=today)
            has_pending_rule = (
                db.query(fc_cycle_models.FinancialCycleRule)
                .filter(fc_cycle_models.FinancialCycleRule.effective_start_date > today)
                .count()
                > 0
            )
            if payload.cycle_start_day != current_day or has_pending_rule:
                updated_cycle = update_cycle_start_day(db, payload.cycle_start_day, target_date=today)
                if updated_cycle.pending_rule:
                    cycle_message = (
                        f"Cambio a día {updated_cycle.pending_rule.cycle_start_day} programado para "
                        f"{updated_cycle.pending_rule.effective_from_month} "
                        f"({updated_cycle.pending_rule.effective_start_date.strftime('%d/%m/%Y')})."
                    )
                else:
                    cycle_message = f"Ciclo financiero actualizado al día {updated_cycle.cycle_start_day}."

        # Paso 2 y 3: Reconciliar plantillas fijas recurrentes
        existing_templates = {
            t.id: t for t in db.query(fc_models.FixedCommitmentTemplate).all()
        }
        kept_ids = set()
        reconciled_templates: List[fc_models.FixedCommitmentTemplate] = []

        for entry in payload.items:
            amt = round(entry.amount or 0.0, 2)
            if entry.id is not None and entry.id in existing_templates:
                tpl = existing_templates[entry.id]
                tpl.name = entry.name
                tpl.subcategory_id = entry.subcategory_id
                tpl.amount = amt
                tpl.charge_day = entry.charge_day
                tpl.is_active = entry.is_active
                kept_ids.add(tpl.id)
                reconciled_templates.append(tpl)
            else:
                tpl = fc_models.FixedCommitmentTemplate(
                    name=entry.name,
                    subcategory_id=entry.subcategory_id,
                    amount=amt,
                    charge_day=entry.charge_day,
                    is_active=entry.is_active,
                )
                db.add(tpl)
                reconciled_templates.append(tpl)

        for old_id, old_tpl in existing_templates.items():
            if old_id not in kept_ids:
                db.delete(old_tpl)

        db.flush()
        _sync_base_monthly_budgets(db)

        current_ym = resolve_current_cycle_key(db, today)
        if payload.apply_to_current_cycle:
            existing_monthly = (
                db.query(fc_models.MonthlyFixedCommitment)
                .filter(fc_models.MonthlyFixedCommitment.month == current_ym)
                .all()
            )
            by_tpl_id = {m.template_id: m for m in existing_monthly if m.template_id is not None}
            active_tpls = [t for t in reconciled_templates if t.is_active]
            active_tpl_ids = {t.id for t in active_tpls}

            for m_row in existing_monthly:
                if m_row.template_id is None or m_row.template_id not in active_tpl_ids:
                    db.delete(m_row)

            for tpl in active_tpls:
                if tpl.id in by_tpl_id:
                    m_row = by_tpl_id[tpl.id]
                    m_row.name = tpl.name
                    m_row.subcategory_id = tpl.subcategory_id
                    m_row.amount = round(tpl.amount or 0.0, 2)
                    m_row.charge_day = tpl.charge_day
                    m_row.is_modified_from_template = False
                else:
                    db.add(
                        fc_models.MonthlyFixedCommitment(
                            month=current_ym,
                            template_id=tpl.id,
                            name=tpl.name,
                            subcategory_id=tpl.subcategory_id,
                            amount=round(tpl.amount or 0.0, 2),
                            charge_day=tpl.charge_day,
                            is_modified_from_template=False,
                        )
                    )
            db.flush()
            # No sumar ef_delta automáticamente porque en Paso 4 el usuario indica su saldo exacto actual
            _sync_concrete_month_budgets(db, current_ym, target_date=today, sync_emergency_fund=False)

        # Paso 4: Fondo de Emergencia (saldo exacto actual + meses objetivo >= 3)
        ef = db.query(ef_models.EmergencyFund).first()
        if not ef:
            ef = ef_models.EmergencyFund(
                current_balance=0.0,
                target_months=3,
                target_amount=0.0,
                is_completed=False,
            )
            db.add(ef)
            db.flush()
        ef.target_months = payload.emergency_fund_target_months
        ef.current_balance = round(max(0.0, payload.emergency_fund_balance), 2)
        monthly_needs = resolve_monthly_needs(db, current_ym)
        sync_fund_state(ef, monthly_needs)

        db.commit()
    except Exception:
        db.rollback()
        raise

    logger.info(
        "Asistente de Configuración Inicial aplicado (%d partidas, ciclo día %d, aplicado a %s=%s).",
        len(payload.items),
        payload.cycle_start_day,
        current_ym,
        payload.apply_to_current_cycle,
    )
    return OnboardingApplyResponse(
        success=True,
        message="Configuración inicial de nómina, gastos fijos y fondo de emergencia guardada correctamente.",
        cycle_message=cycle_message,
        applied_to_current_cycle=payload.apply_to_current_cycle,
        status=get_onboarding_status(db, target_date=today),
    )


def list_templates(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> FixedCommitmentsTemplatesResponse:
    """Lista la plantilla recurrente mensual completa con KPIs de margen fijo vs libre."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    current_ym = resolve_current_cycle_key(db, target_date)
    templates = (
        db.query(fc_models.FixedCommitmentTemplate)
        .options(
            joinedload(fc_models.FixedCommitmentTemplate.subcategory).joinedload(
                cat_models.Subcategory.category
            )
        )
        .order_by(
            fc_models.FixedCommitmentTemplate.is_active.desc(),
            fc_models.FixedCommitmentTemplate.charge_day.is_(None).asc(),
            fc_models.FixedCommitmentTemplate.charge_day.asc(),
            fc_models.FixedCommitmentTemplate.id.asc(),
        )
        .all()
    )
    items = [_to_template_item(t) for t in templates]
    active_items = [i for i in items if i.is_active]
    inc, nec, des, aho, free = _compute_kpi_totals([(i.block, i.amount) for i in active_items])
    return FixedCommitmentsTemplatesResponse(
        current_month_key=current_ym,
        total_income=inc,
        total_needs=nec,
        total_wants=des,
        total_savings=aho,
        free_variable_margin=free,
        active_count=len(active_items),
        paused_count=len(items) - len(active_items),
        items=items,
    )


def create_template(
    db: Session,
    payload: FixedCommitmentTemplateCreate,
    target_date: Optional[datetime.date] = None,
) -> FixedCommitmentTemplateItem:
    """Crea una nueva partida fija recurrente y la propaga opcionalmente al ciclo actual."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    sub = (
        db.query(cat_models.Subcategory)
        .options(joinedload(cat_models.Subcategory.category))
        .filter(cat_models.Subcategory.id == payload.subcategory_id)
        .first()
    )
    if not sub or bool(getattr(sub, "is_archived", False)):
        raise ValueError(f"La subcategoría {payload.subcategory_id} no existe o está archivada.")

    today = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, today)
    try:
        if payload.propagate_to_current_cycle:
            ensure_current_month_initialized(db, target_date=today)

        tpl = fc_models.FixedCommitmentTemplate(
            name=payload.name,
            subcategory_id=payload.subcategory_id,
            amount=round(payload.amount, 2),
            charge_day=payload.charge_day,
            is_active=payload.is_active,
        )
        db.add(tpl)
        db.flush()
        _sync_base_monthly_budgets(db)

        if payload.propagate_to_current_cycle and tpl.is_active:
            db.add(
                fc_models.MonthlyFixedCommitment(
                    month=current_ym,
                    template_id=tpl.id,
                    name=tpl.name,
                    subcategory_id=tpl.subcategory_id,
                    amount=tpl.amount,
                    charge_day=tpl.charge_day,
                    is_modified_from_template=False,
                )
            )
            db.flush()
            _sync_concrete_month_budgets(db, current_ym, target_date=today)

        db.commit()
        db.refresh(tpl)
    except Exception:
        db.rollback()
        raise

    tpl.subcategory = sub
    return _to_template_item(tpl)


def update_template(
    db: Session,
    template_id: int,
    payload: FixedCommitmentTemplateUpdate,
    target_date: Optional[datetime.date] = None,
) -> Optional[FixedCommitmentTemplateItem]:
    """Edita o pausa/reactiva una partida fija recurrente, propagando opcionalmente al ciclo actual."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    tpl = (
        db.query(fc_models.FixedCommitmentTemplate)
        .options(
            joinedload(fc_models.FixedCommitmentTemplate.subcategory).joinedload(
                cat_models.Subcategory.category
            )
        )
        .filter(fc_models.FixedCommitmentTemplate.id == template_id)
        .first()
    )
    if not tpl:
        return None

    if payload.subcategory_id is not None:
        sub_exists = (
            db.query(cat_models.Subcategory)
            .filter(cat_models.Subcategory.id == payload.subcategory_id)
            .first()
        )
        if not sub_exists or bool(getattr(sub_exists, "is_archived", False)):
            raise ValueError(f"La subcategoría {payload.subcategory_id} no existe o está archivada.")

    today = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, today)
    try:
        if payload.propagate_to_current_cycle:
            ensure_current_month_initialized(db, target_date=today)

        if payload.name is not None:
            tpl.name = payload.name
        if payload.subcategory_id is not None:
            tpl.subcategory_id = payload.subcategory_id
        if payload.amount is not None:
            tpl.amount = round(payload.amount, 2)
        if payload.clear_charge_day:
            tpl.charge_day = None
        elif payload.charge_day is not None:
            tpl.charge_day = payload.charge_day
        if payload.is_active is not None:
            tpl.is_active = payload.is_active

        db.flush()
        _sync_base_monthly_budgets(db)

        if payload.propagate_to_current_cycle:
            current_row = (
                db.query(fc_models.MonthlyFixedCommitment)
                .filter(
                    fc_models.MonthlyFixedCommitment.month == current_ym,
                    fc_models.MonthlyFixedCommitment.template_id == tpl.id,
                )
                .first()
            )
            if tpl.is_active:
                if current_row:
                    current_row.name = tpl.name
                    current_row.subcategory_id = tpl.subcategory_id
                    current_row.amount = tpl.amount
                    current_row.charge_day = tpl.charge_day
                    current_row.is_modified_from_template = False
                else:
                    db.add(
                        fc_models.MonthlyFixedCommitment(
                            month=current_ym,
                            template_id=tpl.id,
                            name=tpl.name,
                            subcategory_id=tpl.subcategory_id,
                            amount=tpl.amount,
                            charge_day=tpl.charge_day,
                            is_modified_from_template=False,
                        )
                    )
            elif current_row is not None:
                db.delete(current_row)

            db.flush()
            _sync_concrete_month_budgets(db, current_ym, target_date=today)

        db.commit()
    except Exception:
        db.rollback()
        raise

    refreshed = (
        db.query(fc_models.FixedCommitmentTemplate)
        .options(
            joinedload(fc_models.FixedCommitmentTemplate.subcategory).joinedload(
                cat_models.Subcategory.category
            )
        )
        .filter(fc_models.FixedCommitmentTemplate.id == template_id)
        .first()
    )
    return _to_template_item(refreshed) if refreshed else None


def delete_template(
    db: Session,
    template_id: int,
    propagate_to_current_cycle: bool = True,
    target_date: Optional[datetime.date] = None,
) -> bool:
    """Elimina una partida fija recurrente (protegiendo meses pasados y guardias anti-negativos)."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    tpl = (
        db.query(fc_models.FixedCommitmentTemplate)
        .filter(fc_models.FixedCommitmentTemplate.id == template_id)
        .first()
    )
    if not tpl:
        return False

    today = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, today)
    try:
        # Desvincular referencias en meses pasados/otros para conservar su histórico intacto
        linked_rows = (
            db.query(fc_models.MonthlyFixedCommitment)
            .filter(fc_models.MonthlyFixedCommitment.template_id == template_id)
            .all()
        )
        removed_from_current = False
        for row in linked_rows:
            if propagate_to_current_cycle and row.month == current_ym:
                db.delete(row)
                removed_from_current = True
            else:
                row.template_id = None

        db.delete(tpl)
        db.flush()
        _sync_base_monthly_budgets(db)

        if removed_from_current:
            _sync_concrete_month_budgets(db, current_ym, target_date=today)

        db.commit()
    except Exception:
        db.rollback()
        raise

    return True


def list_monthly_commitments(
    db: Session,
    month: str,
    target_date: Optional[datetime.date] = None,
) -> MonthlyFixedCommitmentsResponse:
    """Lista los compromisos fijos materializados de un ciclo concreto (YYYY-MM) con `due_date`."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    today = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, today)
    if month == current_ym:
        ensure_current_month_initialized(db, target_date=today)

    start_d, end_d = get_financial_cycle_range_for_month(db, month)
    rows = (
        db.query(fc_models.MonthlyFixedCommitment)
        .options(
            joinedload(fc_models.MonthlyFixedCommitment.subcategory).joinedload(
                cat_models.Subcategory.category
            ),
            joinedload(fc_models.MonthlyFixedCommitment.template),
        )
        .filter(fc_models.MonthlyFixedCommitment.month == month)
        .order_by(
            fc_models.MonthlyFixedCommitment.charge_day.is_(None).asc(),
            fc_models.MonthlyFixedCommitment.charge_day.asc(),
            fc_models.MonthlyFixedCommitment.id.asc(),
        )
        .all()
    )
    items = [_to_monthly_item(r, start_d, end_d) for r in rows]
    inc, nec, des, aho, free = _compute_kpi_totals([(i.block, i.amount) for i in items])
    return MonthlyFixedCommitmentsResponse(
        month=month,
        cycle_start_date=start_d.isoformat(),
        cycle_end_date=end_d.isoformat(),
        is_future_uninitialized=(month > current_ym and len(items) == 0),
        total_income=inc,
        total_needs=nec,
        total_wants=des,
        total_savings=aho,
        free_variable_margin=free,
        items=items,
    )


def update_monthly_commitment_amount(
    db: Session,
    item_id: int,
    amount: float,
    target_date: Optional[datetime.date] = None,
) -> Optional[MonthlyFixedCommitmentItem]:
    """Edita únicamente el importe de un compromiso fijo materializado en su ciclo."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    row = (
        db.query(fc_models.MonthlyFixedCommitment)
        .options(
            joinedload(fc_models.MonthlyFixedCommitment.subcategory).joinedload(
                cat_models.Subcategory.category
            ),
            joinedload(fc_models.MonthlyFixedCommitment.template),
        )
        .filter(fc_models.MonthlyFixedCommitment.id == item_id)
        .first()
    )
    if not row:
        return None

    clean_amt = round(amount, 2)
    if clean_amt < 0.0:
        raise ValueError("El importe no puede ser negativo.")

    today = target_date or datetime.date.today()
    try:
        row.amount = clean_amt
        if row.template is not None:
            row.is_modified_from_template = clean_amt != round(row.template.amount or 0.0, 2)
        else:
            row.is_modified_from_template = True
        db.flush()
        _sync_concrete_month_budgets(db, row.month, target_date=today)
        db.commit()
    except Exception:
        db.rollback()
        raise

    start_d, end_d = get_financial_cycle_range_for_month(db, row.month)
    return _to_monthly_item(row, start_d, end_d)


def reset_monthly_commitment_to_template(
    db: Session,
    item_id: int,
    target_date: Optional[datetime.date] = None,
) -> Optional[MonthlyFixedCommitmentItem]:
    """Restablece el importe de un compromiso fijo de ciclo al valor vigente en su plantilla."""
    migrate_legacy_budgets_to_fixed_commitments(db)
    row = (
        db.query(fc_models.MonthlyFixedCommitment)
        .options(
            joinedload(fc_models.MonthlyFixedCommitment.subcategory).joinedload(
                cat_models.Subcategory.category
            ),
            joinedload(fc_models.MonthlyFixedCommitment.template),
        )
        .filter(fc_models.MonthlyFixedCommitment.id == item_id)
        .first()
    )
    if not row:
        return None
    if row.template is None:
        raise ValueError("Esta partida del ciclo ya no tiene una plantilla recurrente vinculada.")

    today = target_date or datetime.date.today()
    try:
        row.amount = round(row.template.amount or 0.0, 2)
        row.name = row.template.name
        row.charge_day = row.template.charge_day
        row.is_modified_from_template = False
        db.flush()
        _sync_concrete_month_budgets(db, row.month, target_date=today)
        db.commit()
    except Exception:
        db.rollback()
        raise

    start_d, end_d = get_financial_cycle_range_for_month(db, row.month)
    return _to_monthly_item(row, start_d, end_d)
