"""Cálculo de resumen mensual móvil, presupuestos y búsqueda histórica."""

from collections import defaultdict
from datetime import date, datetime, timedelta
import logging
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload, selectinload

from backend.domain.constants import (
    CategoryBlock,
    classify_category_block,
    is_emergency_fund_subcategory,
    is_income_category as is_income_cat_canonical,
)
from backend.domain.models.budgets import MonthlyBudget
from backend.domain.models.categories import Category, Subcategory
from backend.domain.models.emergency_fund import EmergencyFund
from backend.domain.models.guidelines import MonthlyTargetAdjustment
from backend.domain.models.transactions import Transaction
from backend.domain.schemas.mobile import (
    MobileBudgetUpdate,
    MobileCategorySummary,
    MobileEmergencyFundSummary,
    MobileHistoricalTransactionItem,
    MobileMonthlySummaryResponse,
    MobileSearchResponse,
)
from backend.services.financial_calculator import calculate_503020_targets
from backend.services.safety_guard import (
    apply_ef_budget_delta,
    evaluate_safety_status,
    get_effective_monthly_budgets,
    resolve_monthly_needs,
)
from backend.services.financial_cycle_service import (
    get_active_cycle_start_day,
    get_financial_cycle_range_for_month,
    resolve_current_cycle_key,
)

logger = logging.getLogger(__name__)


def _to_historical_transaction_item(tx: Transaction) -> MobileHistoricalTransactionItem:
    """Convierte un modelo Transaction ORM en MobileHistoricalTransactionItem."""
    sub = getattr(tx, "subcategory", None)
    cat_name = sub.category.name if sub and getattr(sub, "category", None) else "General"
    r_fn = getattr(tx, "receipt_filename", None)
    is_reimb_link = (
        getattr(tx, "reimburses_transaction_id", None) is not None
        or bool(getattr(tx, "reimburses_mobile_event_id", None))
    )
    tx_type = (
        "INCOME"
        if is_reimb_link or is_income_cat_canonical(sub.category if sub else None)
        else "EXPENSE"
    )
    gross_amt = round(float(tx.amount or 0.0), 2)
    reimb_amt = round(float(getattr(tx, "reimbursed_amount", 0.0) or 0.0), 2)
    net_amt = round(float(getattr(tx, "net_amount", gross_amt)), 2)
    return MobileHistoricalTransactionItem(
        id=tx.id,
        date=str(tx.date),
        amount=gross_amt,
        description=tx.description or "",
        type=tx_type,
        subcategory_id=tx.subcategory_id if tx.subcategory_id is not None else -1,
        subcategory_name=sub.name if sub else "Sin Subcategoría",
        category_name=cat_name,
        receipt_filename=r_fn,
        receipt_url=f"/api/mobile/receipts/{r_fn}" if r_fn else None,
        mobile_event_id=getattr(tx, "mobile_event_id", None),
        is_reimbursable=getattr(tx, "is_reimbursable", False),
        reimburses_transaction_id=getattr(tx, "reimburses_transaction_id", None),
        reimburses_mobile_event_id=getattr(tx, "reimburses_mobile_event_id", None),
        reimbursed_amount=reimb_amt,
        net_amount=net_amt,
        tags=list(getattr(tx, "tags", None) or []),
        applied_strategy_id=getattr(tx, "applied_strategy_id", None),
    )


def compute_mobile_cycle_aggregates(
    db: Session,
    month_key: Optional[str] = None,
) -> Dict[str, Any]:
    """Resuelve los agregados SSOT de un ciclo para compartirlos entre resumen móvil y pautas."""
    current_m = month_key or resolve_current_cycle_key(db)
    categories = db.query(Category).order_by(Category.id).all()

    effective_budgets = get_effective_monthly_budgets(db, current_m)
    effective_map = {b.subcategory_id: float(b.amount or 0.0) for b in effective_budgets}

    start_d, end_d = get_financial_cycle_range_for_month(db, current_m)
    txs = (
        db.query(Transaction)
        .options(
            joinedload(Transaction.subcategory).joinedload(Subcategory.category),
            selectinload(Transaction.reimbursements),
        )
        .filter(Transaction.date.between(start_d, end_d))
        .all()
    )

    spent_by_subcat: Dict[int, float] = defaultdict(float)
    income_total = 0.0
    subcat_to_cat = {
        s.id: s.category
        for s in db.query(Subcategory).join(Category).all()
    }
    unassigned_spent = 0.0
    for t in txs:
        if not t.amount:
            continue
        if (
            getattr(t, "reimburses_transaction_id", None) is not None
            or getattr(t, "reimburses_mobile_event_id", None)
        ):
            continue
        raw_net = getattr(t, "net_amount", None)
        amt = float(raw_net if raw_net is not None else t.amount)
        if amt <= 0.0:
            continue
        cat = subcat_to_cat.get(t.subcategory_id)
        if is_income_cat_canonical(cat):
            income_total += amt
        elif t.subcategory_id:
            spent_by_subcat[t.subcategory_id] += amt
        else:
            unassigned_spent += amt

    subcats = db.query(Subcategory).all()
    cat_spent: Dict[int, float] = defaultdict(float)
    income_budgeted = 0.0
    for s in subcats:
        cat = subcat_to_cat.get(s.id)
        amt_budgeted = float(effective_map.get(s.id, 0.0))
        amt_spent = float(spent_by_subcat.get(s.id, 0.0))
        if is_income_cat_canonical(cat):
            income_budgeted += amt_budgeted
            continue
        cat_spent[s.category_id] += amt_budgeted + amt_spent

    real_needs = 0.0
    real_wants = 0.0
    real_savings = 0.0
    for cat in categories:
        if is_income_cat_canonical(cat):
            continue
        block = classify_category_block(cat)
        if block == CategoryBlock.NEEDS:
            real_needs += cat_spent[cat.id]
        elif block == CategoryBlock.WANTS:
            real_wants += cat_spent[cat.id]
        elif block == CategoryBlock.SAVINGS:
            real_savings += cat_spent[cat.id]

    if unassigned_spent > 0:
        real_wants += unassigned_spent

    ef = db.query(EmergencyFund).first()
    ef_obj = ef if ef else EmergencyFund(current_balance=0.0, target_months=3, target_amount=0.0)
    monthly_needs = resolve_monthly_needs(db, current_m)
    if monthly_needs <= 0 and not (ef_obj.target_amount and ef_obj.target_amount > 0):
        monthly_needs = 1000.0
    safety = evaluate_safety_status(ef_obj, monthly_needs)

    return {
        "month_key": current_m,
        "real_income": round(income_budgeted + income_total, 2),
        "budget_income": round(income_budgeted, 2),
        "real_needs": round(real_needs, 2),
        "real_wants": round(real_wants, 2),
        "real_savings": round(real_savings, 2),
        "safety_status": {
            "current_balance": safety.current_balance,
            "target_amount": safety.target_amount,
            "coverage_months": safety.coverage_months,
            "target_months": safety.target_months,
            "is_completed": safety.is_completed,
            "gap": safety.gap,
        },
    }


def get_mobile_monthly_summary(
    db: Session,
    month_key: Optional[str] = None,
    month: Optional[str] = None,
) -> MobileMonthlySummaryResponse:
    """Calcula el resumen de ejecución presupuestaria del mes (50/30/20) y fondo de seguridad."""
    current_m = month_key or month or resolve_current_cycle_key(db)
    categories = db.query(Category).order_by(Category.id).all()

    effective_budgets = get_effective_monthly_budgets(db, current_m)
    effective_map = {b.subcategory_id: float(b.amount or 0.0) for b in effective_budgets}

    start_d, end_d = get_financial_cycle_range_for_month(db, current_m)
    cycle_start_day = get_active_cycle_start_day(db, month_key=current_m)
    txs = (
        db.query(Transaction)
        .options(
            joinedload(Transaction.subcategory).joinedload(Subcategory.category),
            selectinload(Transaction.reimbursements),
        )
        .filter(Transaction.date.between(start_d, end_d))
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .all()
    )

    spent_by_subcat: Dict[int, float] = defaultdict(float)
    income_total = 0.0
    subcat_to_cat = {
        s.id: s.category
        for s in db.query(Subcategory).join(Category).all()
    }

    unassigned_spent = 0.0
    for t in txs:
        if not t.amount:
            continue
        # Los reembolsos vinculados no inflan ingresos ni alteran gastos del ciclo en que llegan
        if (
            getattr(t, "reimburses_transaction_id", None) is not None
            or getattr(t, "reimburses_mobile_event_id", None)
        ):
            continue
        raw_net = getattr(t, "net_amount", None)
        amt = float(raw_net if raw_net is not None else t.amount)
        if amt <= 0.0:
            continue
        cat = subcat_to_cat.get(t.subcategory_id)
        if is_income_cat_canonical(cat):
            income_total += amt
        elif t.subcategory_id:
            spent_by_subcat[t.subcategory_id] += amt
        else:
            unassigned_spent += amt

    subcats = db.query(Subcategory).all()
    cat_budgeted: Dict[int, float] = defaultdict(float)
    cat_spent: Dict[int, float] = defaultdict(float)
    subcat_summary_list: List[Dict[str, Any]] = []

    if unassigned_spent > 0:
        subcat_summary_list.append({
            "subcategory_id": -1,
            "subcategory_name": "Sin Subcategoría",
            "category_name": "General",
            "spent": round(unassigned_spent, 2),
            "budget": 0.0,
        })

    income_budgeted = 0.0
    for s in subcats:
        cat = subcat_to_cat.get(s.id)
        amt_budgeted = float(effective_map.get(s.id, 0.0))
        amt_spent = float(spent_by_subcat.get(s.id, 0.0))
        if is_income_cat_canonical(cat):
            income_budgeted += amt_budgeted
            continue
        cat_id = s.category_id
        subcat_real = amt_budgeted + amt_spent
        cat_budgeted[cat_id] += amt_budgeted
        cat_spent[cat_id] += subcat_real
        subcat_summary_list.append({
            "subcategory_id": s.id,
            "subcategory_name": s.name,
            "category_name": cat.name if cat else "General",
            "spent": round(subcat_real, 2),
            "budget": round(amt_budgeted, 2),
        })

    total_income_real = round(income_budgeted + income_total, 2)

    has_income_category = any(is_income_cat_canonical(c) for c in categories)
    if has_income_category:
        rule_target_needs, base_target_wants, rule_target_savings = calculate_503020_targets(total_income_real)
        wants_adj_rows = (
            db.query(MonthlyTargetAdjustment)
            .filter(
                MonthlyTargetAdjustment.month == current_m,
                MonthlyTargetAdjustment.block == "WANTS",
            )
            .all()
        )
        wants_adj = round(sum(float(r.amount or 0.0) for r in wants_adj_rows), 2)
        rule_target_wants = round(max(0.0, base_target_wants - wants_adj), 2) if total_income_real > 0 else 0.0
    else:
        rule_target_needs = None
        rule_target_wants = None
        rule_target_savings = None

    categories_summary: List[MobileCategorySummary] = []
    total_b = 0.0
    total_s = 0.0

    needs_summary = None
    wants_summary = None
    savings_summary = None

    for cat in categories:
        if is_income_cat_canonical(cat):
            continue
        b_amt = round(float(cat_budgeted[cat.id]), 2)
        s_amt = round(float(cat_spent[cat.id]), 2)
        block = classify_category_block(cat)

        rule_pct = 0.0
        rule_budget = b_amt
        if block == CategoryBlock.NEEDS:
            rule_pct = 50.0
            if rule_target_needs is not None:
                rule_budget = rule_target_needs
        elif block == CategoryBlock.WANTS:
            rule_pct = 30.0
            if rule_target_wants is not None:
                rule_budget = rule_target_wants
        elif block == CategoryBlock.SAVINGS:
            rule_pct = 20.0
            if rule_target_savings is not None:
                rule_budget = rule_target_savings

        r_amt = round(rule_budget - s_amt, 2)
        prog = round((s_amt / rule_budget * 100) if rule_budget > 0 else (100.0 if s_amt > 0 else 0.0), 1)

        cat_sum = MobileCategorySummary(
            category_id=cat.id,
            category_name=cat.name,
            budgeted_amount=b_amt,
            spent_amount=s_amt,
            remaining_amount=r_amt,
            rule_percentage=rule_pct,
            spent=s_amt,
            budget=rule_budget,
            remaining=r_amt,
            progress_percentage=prog,
        )
        total_b += b_amt
        total_s += s_amt
        categories_summary.append(cat_sum)

        if rule_pct == 50.0:
            needs_summary = cat_sum
        elif rule_pct == 30.0:
            wants_summary = cat_sum
        elif rule_pct == 20.0:
            savings_summary = cat_sum

    if not needs_summary:
        needs_summary = MobileCategorySummary(
            category_id=0,
            category_name="Necesidades Básicas (50%)",
            budgeted_amount=0,
            spent_amount=0,
            remaining_amount=0,
            rule_percentage=50.0,
            budget=rule_target_needs if rule_target_needs is not None else 0.0,
        )
    if not wants_summary:
        wants_summary = MobileCategorySummary(
            category_id=0,
            category_name="Deseos (30%)",
            budgeted_amount=0,
            spent_amount=0,
            remaining_amount=0,
            rule_percentage=30.0,
            budget=rule_target_wants if rule_target_wants is not None else 0.0,
        )
    if not savings_summary:
        savings_summary = MobileCategorySummary(
            category_id=0,
            category_name="Ahorro e Inversión (20%)",
            budgeted_amount=0,
            spent_amount=0,
            remaining_amount=0,
            rule_percentage=20.0,
            budget=rule_target_savings if rule_target_savings is not None else 0.0,
        )

    if unassigned_spent > 0:
        total_s += unassigned_spent
        if wants_summary:
            wants_summary.spent_amount = round(wants_summary.spent_amount + unassigned_spent, 2)
            wants_summary.spent = wants_summary.spent_amount
            wants_summary.remaining_amount = round(wants_summary.budget - wants_summary.spent_amount, 2)
            wants_summary.remaining = wants_summary.remaining_amount
            wants_summary.progress_percentage = round(
                (wants_summary.spent / wants_summary.budget * 100)
                if wants_summary.budget > 0
                else (100.0 if wants_summary.spent > 0 else 0.0),
                1,
            )

    total_remaining = round(total_income_real - total_s, 2)
    remaining_budget = total_remaining

    ef = db.query(EmergencyFund).first()
    ef_obj = ef if ef else EmergencyFund(current_balance=0.0, target_months=3, target_amount=0.0)
    monthly_needs = resolve_monthly_needs(db, current_m)
    if monthly_needs <= 0 and not (ef_obj.target_amount and ef_obj.target_amount > 0):
        monthly_needs = 1000.0
    safety = evaluate_safety_status(ef_obj, monthly_needs)

    emergency_fund_obj = MobileEmergencyFundSummary(
        current_amount=safety.current_balance,
        target_amount=safety.target_amount,
        months_covered=safety.coverage_months,
        is_funded=safety.is_completed,
    )

    from backend.services.fixed_commitment_service import (
        is_onboarding_pending as check_onboarding_pending,
        list_monthly_commitments,
    )
    from backend.services.mobile.guidelines_mobile_service import (
        evaluate_mobile_guidelines_from_aggregates,
    )

    monthly_fc = list_monthly_commitments(db, current_m)
    onboarding_pending = check_onboarding_pending(db)

    has_savings_subcats = any(
        classify_category_block(subcat_to_cat[s.id]) == CategoryBlock.SAVINGS
        for s in subcats
        if s.id in subcat_to_cat and subcat_to_cat[s.id] is not None
    )
    _, guidelines_badge, _ = evaluate_mobile_guidelines_from_aggregates(
        db=db,
        month_key=current_m,
        real_income=total_income_real,
        budget_income=round(income_budgeted, 2),
        real_needs=needs_summary.spent_amount,
        real_wants=wants_summary.spent_amount,
        real_savings=savings_summary.spent_amount,
        safety_status={
            "current_balance": safety.current_balance,
            "target_amount": safety.target_amount,
            "coverage_months": safety.coverage_months,
            "target_months": safety.target_months,
            "is_completed": safety.is_completed,
            "gap": safety.gap,
        },
        has_savings_subcategories=has_savings_subcats,
    )

    return MobileMonthlySummaryResponse(
        month=current_m,
        total_budgeted=round(total_b, 2),
        total_spent=round(total_s, 2),
        total_remaining=total_remaining,
        total_income=total_income_real,
        remaining_budget=remaining_budget,
        categories=categories_summary,
        emergency_fund_balance=round(safety.current_balance, 2),
        emergency_fund_target_months=safety.target_months,
        emergency_fund_months_covered=safety.coverage_months,
        emergency_fund=emergency_fund_obj,
        needs=needs_summary,
        wants=wants_summary,
        savings=savings_summary,
        subcategories=subcat_summary_list,
        transactions=[_to_historical_transaction_item(tx) for tx in txs],
        cycle_start_day=cycle_start_day,
        cycle_start_date=start_d.isoformat(),
        cycle_end_date=end_d.isoformat(),
        fixed_commitments=monthly_fc.items,
        is_onboarding_pending=onboarding_pending,
        guidelines_badge=guidelines_badge,
    )


def update_mobile_budget(
    db: Session,
    update: Any,
    amount: Optional[float] = None,
    month: Optional[str] = None,
) -> bool:
    """Actualiza o inserta la asignación presupuestaria de una subcategoría para un mes."""
    if isinstance(update, MobileBudgetUpdate):
        target_subcat_id = update.subcategory_id
        target_amount = update.amount
        target_month = update.month or datetime.now().strftime("%Y-%m")
    elif isinstance(update, dict):
        target_subcat_id = update.get("subcategory_id", 0)
        target_amount = float(update.get("amount") or update.get("allocated_amount") or 0.0)
        target_month = update.get("month") or datetime.now().strftime("%Y-%m")
    else:
        target_subcat_id = int(update)
        target_amount = float(amount or 0.0)
        target_month = month or datetime.now().strftime("%Y-%m")

    budget_entry = (
        db.query(MonthlyBudget)
        .filter(
            MonthlyBudget.month == target_month,
            MonthlyBudget.subcategory_id == target_subcat_id,
        )
        .first()
    )
    old_amount = round(float(budget_entry.amount or 0.0), 2) if budget_entry else 0.0
    new_amount = round(float(target_amount or 0.0), 2)
    if budget_entry:
        budget_entry.amount = new_amount
    else:
        budget_entry = MonthlyBudget(
            month=target_month,
            subcategory_id=target_subcat_id,
            amount=new_amount,
        )
        db.add(budget_entry)
    db.flush()

    today_ym = resolve_current_cycle_key(db)
    if target_month != "BASE" and target_month <= today_ym:
        subcat = db.query(Subcategory).filter(Subcategory.id == target_subcat_id).first()
        if subcat and is_emergency_fund_subcategory(subcat):
            delta = round(new_amount - old_amount, 2)
            if abs(delta) > 0.0:
                apply_ef_budget_delta(db, delta, target_mes=today_ym)

    db.commit()
    logger.info("Presupuesto móvil actualizado: mes %s, subcat %d, cantidad %.2f", target_month, target_subcat_id, target_amount)
    return True


def search_transactions(
    db: Session,
    query_text: str,
    limit: int = 50,
) -> MobileSearchResponse:
    """Buscador instantáneo de transacciones históricas en SQLite."""
    clean_q = (query_text or "").strip()
    if not clean_q:
        return MobileSearchResponse(query="", total_found=0, items=[])

    search_filter = f"%{clean_q}%"
    tag_token = clean_q.lower().lstrip("#").strip()
    tag_filter = f"%#{tag_token}%" if tag_token else search_filter
    results = (
        db.query(Transaction)
        .options(
            joinedload(Transaction.subcategory).joinedload(Subcategory.category),
            selectinload(Transaction.reimbursements),
        )
        .join(Subcategory, Transaction.subcategory_id == Subcategory.id)
        .join(Category, Subcategory.category_id == Category.id)
        .filter(
            (Transaction.description.ilike(search_filter))
            | (Subcategory.name.ilike(search_filter))
            | (Transaction.tags_raw.ilike(search_filter))
            | (Transaction.tags_raw.ilike(tag_filter))
        )
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(max(1, min(limit, 200)))
        .all()
    )
    items = [_to_historical_transaction_item(tx) for tx in results]
    return MobileSearchResponse(query=clean_q, total_found=len(items), items=items)


def get_historical_cache(
    db: Session,
    months: int = 12,
) -> List[MobileHistoricalTransactionItem]:
    """Exporta las transacciones de los últimos N meses para caché local del teléfono."""
    cutoff_date = date.today() - timedelta(days=months * 31)
    results = (
        db.query(Transaction)
        .options(
            joinedload(Transaction.subcategory).joinedload(Subcategory.category),
            selectinload(Transaction.reimbursements),
        )
        .join(Subcategory, Transaction.subcategory_id == Subcategory.id)
        .join(Category, Subcategory.category_id == Category.id)
        .filter(Transaction.date >= cutoff_date)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .limit(1000)
        .all()
    )
    return [_to_historical_transaction_item(tx) for tx in results]
