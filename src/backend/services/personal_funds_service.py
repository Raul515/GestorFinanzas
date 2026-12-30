"""
Servicio SSOT de Dominio para Fondos y Huchas Personales (Spec 018).
Calcula saldos acumulados globales (Presupuestos <= mes actual + Transacciones + Traspasos - Retiradas),
sincroniza bidireccionalmente con EmergencyFund y aplica validaciones anti-negativos.
"""

import datetime
import logging
import uuid
from typing import Dict, List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session, aliased, selectinload

from backend.domain.constants import (
    CategoryBlock,
    classify_category_block,
    is_default_personal_subcategory,
    is_eligible_personal_fund_subcategory,
    is_emergency_fund_subcategory,
)
from backend.domain.models import (
    budgets as pres_models,
    categories as cat_models,
    emergency_fund as ef_models,
    fixed_commitments as fc_models,
    personal_funds as pf_models,
    transactions as tx_models,
)
from backend.domain.schemas.personal_funds import (
    PersonalFundActionResponse,
    PersonalFundConfigUpdate,
    PersonalFundCreateRequest,
    PersonalFundDeleteResponse,
    PersonalFundLedgerEvent,
    PersonalFundLedgerEventType,
    PersonalFundMovementItem,
    PersonalFundMovementType,
    PersonalFundResetRequest,
    PersonalFundSummaryItem,
    PersonalFundsOverviewResponse,
    PersonalFundTransferRequest,
    PersonalFundWithdrawRequest,
)
from backend.services.safety_guard import (
    apply_ef_budget_delta,
    ensure_current_month_initialized,
    evaluate_safety_status,
    resolve_monthly_needs,
)
from backend.services.financial_cycle_service import (
    get_financial_cycle_range_for_month,
    resolve_current_cycle_key,
)

logger = logging.getLogger(__name__)


def _get_eligible_subcategories(
    db: Session,
) -> List[Tuple[cat_models.Category, cat_models.Subcategory]]:
    """Retorna pares (Category, Subcategory) elegibles para Fondos y Huchas Personales."""
    categories = {c.id: c for c in db.query(cat_models.Category).all()}
    subcats = (
        db.query(cat_models.Subcategory)
        .order_by(cat_models.Subcategory.category_id, cat_models.Subcategory.id)
        .all()
    )
    eligible: List[Tuple[cat_models.Category, cat_models.Subcategory]] = []
    for sub in subcats:
        if getattr(sub, "is_archived", False):
            continue
        cat = categories.get(sub.category_id)
        if cat and is_eligible_personal_fund_subcategory(cat, sub):
            eligible.append((cat, sub))
    return eligible


def _build_fund_summaries(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> Tuple[List[PersonalFundSummaryItem], Dict[int, PersonalFundSummaryItem]]:
    """Calcula el estado acumulado de todas las huchas elegibles hasta la fecha actual real."""
    ref_date = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, ref_date)
    ensure_current_month_initialized(db, target_date=ref_date)

    eligible_pairs = _get_eligible_subcategories(db)
    if not eligible_pairs:
        return [], {}

    subcat_ids = [sub.id for _, sub in eligible_pairs]

    # 1. Presupuestado acumulado <= mes actual (excluyendo plantilla 'BASE')
    budget_rows = (
        db.query(
            pres_models.MonthlyBudget.subcategory_id,
            func.coalesce(func.sum(pres_models.MonthlyBudget.amount), 0.0),
        )
        .filter(
            pres_models.MonthlyBudget.subcategory_id.in_(subcat_ids),
            pres_models.MonthlyBudget.month != "BASE",
            pres_models.MonthlyBudget.month <= current_ym,
        )
        .group_by(pres_models.MonthlyBudget.subcategory_id)
        .all()
    )
    budget_map: Dict[int, float] = {int(sid): round(float(total or 0.0), 2) for sid, total in budget_rows}

    # 2. Transacciones acumuladas netas (all time, descontando reembolsos vinculados Spec 020 RF-3)
    tx_rows = (
        db.query(
            tx_models.Transaction.subcategory_id,
            func.coalesce(func.sum(tx_models.Transaction.amount), 0.0),
        )
        .filter(
            tx_models.Transaction.subcategory_id.in_(subcat_ids),
            tx_models.Transaction.reimburses_transaction_id.is_(None),
        )
        .group_by(tx_models.Transaction.subcategory_id)
        .all()
    )
    ParentTx = aliased(tx_models.Transaction)
    reimb_rows = (
        db.query(
            ParentTx.subcategory_id,
            func.coalesce(func.sum(tx_models.Transaction.amount), 0.0),
        )
        .join(ParentTx, tx_models.Transaction.reimburses_transaction_id == ParentTx.id)
        .filter(ParentTx.subcategory_id.in_(subcat_ids))
        .group_by(ParentTx.subcategory_id)
        .all()
    )
    reimb_map: Dict[int, float] = {int(sid): round(float(total or 0.0), 2) for sid, total in reimb_rows}
    tx_map: Dict[int, float] = {
        int(sid): round(max(0.0, float(total or 0.0) - reimb_map.get(int(sid), 0.0)), 2)
        for sid, total in tx_rows
    }

    # 3. Movimientos independientes (Retiradas, Puestas a 0 € y Traspasos)
    mov_rows = (
        db.query(
            pf_models.PersonalFundMovement.subcategory_id,
            pf_models.PersonalFundMovement.movement_type,
            func.coalesce(func.sum(pf_models.PersonalFundMovement.amount), 0.0),
        )
        .filter(pf_models.PersonalFundMovement.subcategory_id.in_(subcat_ids))
        .group_by(
            pf_models.PersonalFundMovement.subcategory_id,
            pf_models.PersonalFundMovement.movement_type,
        )
        .all()
    )
    mov_totals: Dict[int, Dict[str, float]] = {}
    for sid, m_type, total in mov_rows:
        bucket = mov_totals.setdefault(int(sid), {})
        bucket[str(m_type)] = round(float(total or 0.0), 2)

    # 4. Metas configuradas
    configs = (
        db.query(pf_models.PersonalFundConfig)
        .filter(pf_models.PersonalFundConfig.subcategory_id.in_(subcat_ids))
        .all()
    )
    config_map: Dict[int, Optional[float]] = {
        c.subcategory_id: (round(float(c.target_amount), 2) if c.target_amount and c.target_amount > 0 else None)
        for c in configs
    }

    ef_record = db.query(ef_models.EmergencyFund).first()

    items: List[PersonalFundSummaryItem] = []
    by_id: Dict[int, PersonalFundSummaryItem] = {}

    for cat, sub in eligible_pairs:
        sid = sub.id
        block = classify_category_block(cat) or CategoryBlock.SAVINGS
        is_ef = is_emergency_fund_subcategory(sub)

        b_contrib = budget_map.get(sid, 0.0)
        t_contrib = tx_map.get(sid, 0.0)
        m_bucket = mov_totals.get(sid, {})
        t_in = m_bucket.get(PersonalFundMovementType.TRANSFER_IN.value, 0.0)
        t_out = m_bucket.get(PersonalFundMovementType.TRANSFER_OUT.value, 0.0)
        w_total = round(
            m_bucket.get(PersonalFundMovementType.WITHDRAWAL.value, 0.0)
            + m_bucket.get(PersonalFundMovementType.RESET.value, 0.0),
            2,
        )

        tracked_net = round(b_contrib + t_contrib + t_in - w_total - t_out, 2)
        manual_adj = 0.0
        if is_ef and ef_record is not None:
            ef_bal = round(float(ef_record.current_balance or 0.0), 2)
            manual_adj = round(ef_bal - tracked_net, 2)
            available = ef_bal
        else:
            available = round(tracked_net, 2)

        target_amt = config_map.get(sid)
        progress_pct: Optional[float] = None
        if target_amt is not None and target_amt > 0.0:
            progress_pct = round(min(100.0, max(0.0, (available / target_amt) * 100.0)), 1)

        summary = PersonalFundSummaryItem(
            subcategory_id=sid,
            subcategory_name=sub.name,
            category_id=cat.id,
            category_name=cat.name,
            category_block=block.value,
            is_emergency_fund=is_ef,
            is_default_fund=is_default_personal_subcategory(sub.name) or is_ef,
            budget_contributed=b_contrib,
            tx_contributed=t_contrib,
            manual_adjustment=manual_adj,
            transfers_in=t_in,
            withdrawn_total=w_total,
            transfers_out=t_out,
            available_balance=available,
            target_amount=target_amt,
            progress_percentage=progress_pct,
        )
        items.append(summary)
        by_id[sid] = summary

    return items, by_id


def _evaluate_ef_warning(db: Session, current_ym: str) -> Optional[str]:
    """Devuelve advertencia constitucional severa si el Fondo de Emergencia queda por debajo de su meta."""
    ef_record = db.query(ef_models.EmergencyFund).first()
    if not ef_record:
        return None
    monthly_needs = resolve_monthly_needs(db, current_ym)
    status = evaluate_safety_status(ef_record, monthly_needs)
    if not status.is_completed and monthly_needs > 0:
        return (
            f"Alerta Patrimonial (Principio 8): El Fondo de Emergencia ha bajado a "
            f"{status.coverage_months:.1f} meses cubiertos ({status.current_balance:,.2f} € "
            f"de {status.target_amount:,.2f} € requeridos). Se recomienda restituirlo antes de invertir en riesgo."
        )
    return None


_LEDGER_TYPE_ORDER: Dict[PersonalFundLedgerEventType, int] = {
    PersonalFundLedgerEventType.ADJUSTMENT: 0,
    PersonalFundLedgerEventType.BUDGET: 1,
    PersonalFundLedgerEventType.CONTRIBUTION: 2,
    PersonalFundLedgerEventType.TRANSFER_IN: 3,
    PersonalFundLedgerEventType.TRANSFER_OUT: 4,
    PersonalFundLedgerEventType.WITHDRAWAL: 5,
    PersonalFundLedgerEventType.RESET: 6,
}


def _resolve_app_start_date(
    db: Session,
    ref_date: datetime.date,
) -> datetime.date:
    """
    Determina la fecha real de inicio de uso de la aplicación (Spec 022):
    mínimo entre la primera transacción, el primer movimiento de hucha y
    el primer día de ciclo del presupuesto mensual más antiguo (excluyendo BASE).
    """
    candidates: List[datetime.date] = []

    min_tx_date = db.query(func.min(tx_models.Transaction.date)).scalar()
    if isinstance(min_tx_date, datetime.date):
        candidates.append(min_tx_date)

    min_mov_date = db.query(func.min(pf_models.PersonalFundMovement.movement_date)).scalar()
    if isinstance(min_mov_date, datetime.date):
        candidates.append(min_mov_date)

    min_budget_month = (
        db.query(func.min(pres_models.MonthlyBudget.month))
        .filter(
            pres_models.MonthlyBudget.month != "BASE",
            pres_models.MonthlyBudget.amount > 0.0,
        )
        .scalar()
    )
    if min_budget_month:
        try:
            candidates.append(get_financial_cycle_range_for_month(db, str(min_budget_month))[0])
        except ValueError:
            pass

    if not candidates:
        return ref_date
    return min(candidates)


def _build_fund_ledger_events(
    db: Session,
    items: List[PersonalFundSummaryItem],
    by_id: Dict[int, PersonalFundSummaryItem],
    movs: List[pf_models.PersonalFundMovement],
    current_ym: str,
    ref_date: datetime.date,
    app_start_date: datetime.date,
) -> List[PersonalFundLedgerEvent]:
    """
    Construye el libro mayor cronológico SSOT por hucha (Spec 022 RF-1):
    unifica ajustes iniciales, presupuestos <= ciclo actual (fechados en Día 1 del ciclo),
    aportaciones por transacciones netas (Spec 020) y movimientos de hucha (retiradas/traspasos).
    La suma de signed_amount por hucha cuadra al céntimo con available_balance.
    """
    if not items:
        return []

    subcat_ids = [f.subcategory_id for f in items]
    events: List[PersonalFundLedgerEvent] = []
    earliest_date_by_sub: Dict[int, datetime.date] = {}

    def _track_date(sid: int, dt: datetime.date) -> None:
        prev = earliest_date_by_sub.get(sid)
        if prev is None or dt < prev:
            earliest_date_by_sub[sid] = dt

    # 1. Presupuestos materializados <= ciclo actual (fechados al Día 1 del ciclo financiero)
    budget_rows = (
        db.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.subcategory_id.in_(subcat_ids),
            pres_models.MonthlyBudget.month != "BASE",
            pres_models.MonthlyBudget.month <= current_ym,
            pres_models.MonthlyBudget.amount > 0.0,
        )
        .all()
    )
    cycle_start_cache: Dict[str, datetime.date] = {}
    for b in budget_rows:
        amt = round(float(b.amount or 0.0), 2)
        if amt <= 0.0:
            continue
        b_month = b.month
        if b_month not in cycle_start_cache:
            try:
                cycle_start_cache[b_month] = get_financial_cycle_range_for_month(db, b_month)[0]
            except ValueError:
                cycle_start_cache[b_month] = ref_date
        ev_date = cycle_start_cache[b_month]
        _track_date(b.subcategory_id, ev_date)
        events.append(
            PersonalFundLedgerEvent(
                event_key=f"bud:{b.id}",
                subcategory_id=b.subcategory_id,
                event_type=PersonalFundLedgerEventType.BUDGET,
                event_date=ev_date,
                signed_amount=amt,
                amount=amt,
                description=f"Presupuesto {b_month}",
                source_id=b.id,
            )
        )

    # 2. Transacciones de aportación (importe neto tras reembolsos vinculados Spec 020)
    tx_rows = (
        db.query(tx_models.Transaction)
        .options(selectinload(tx_models.Transaction.reimbursements))
        .filter(
            tx_models.Transaction.subcategory_id.in_(subcat_ids),
            tx_models.Transaction.reimburses_transaction_id.is_(None),
        )
        .all()
    )
    for tx in tx_rows:
        net_amt = round(max(0.0, float(tx.net_amount)), 2)
        if net_amt <= 0.0:
            continue
        fund_info = by_id.get(tx.subcategory_id)
        desc = (tx.description or "").strip() or (
            fund_info.subcategory_name if fund_info else "Aportación"
        )
        _track_date(tx.subcategory_id, tx.date)
        events.append(
            PersonalFundLedgerEvent(
                event_key=f"tx:{tx.id}",
                subcategory_id=tx.subcategory_id,
                event_type=PersonalFundLedgerEventType.CONTRIBUTION,
                event_date=tx.date,
                signed_amount=net_amt,
                amount=net_amt,
                description=desc,
                source_id=tx.id,
                mobile_event_id=getattr(tx, "mobile_event_id", None),
                is_strategy_managed=getattr(tx, "applied_strategy_id", None) is not None,
                tags=list(getattr(tx, "tags", None) or []),
            )
        )

    # 3. Movimientos independientes (Retiradas, Puestas a 0 € y Traspasos)
    for m in movs:
        if m.subcategory_id not in by_id:
            continue
        amt = round(float(m.amount or 0.0), 2)
        if amt <= 0.0:
            continue
        m_type = PersonalFundMovementType(m.movement_type)
        if m_type == PersonalFundMovementType.TRANSFER_IN:
            ev_type = PersonalFundLedgerEventType.TRANSFER_IN
            signed = amt
            default_desc = "Traspaso recibido"
        elif m_type == PersonalFundMovementType.TRANSFER_OUT:
            ev_type = PersonalFundLedgerEventType.TRANSFER_OUT
            signed = -amt
            default_desc = "Traspaso enviado"
        elif m_type == PersonalFundMovementType.RESET:
            ev_type = PersonalFundLedgerEventType.RESET
            signed = -amt
            default_desc = "Puesta a 0 €"
        else:
            ev_type = PersonalFundLedgerEventType.WITHDRAWAL
            signed = -amt
            default_desc = "Retirada"

        _track_date(m.subcategory_id, m.movement_date)
        events.append(
            PersonalFundLedgerEvent(
                event_key=f"mov:{m.id}",
                subcategory_id=m.subcategory_id,
                event_type=ev_type,
                event_date=m.movement_date,
                signed_amount=signed,
                amount=amt,
                description=(m.description or "").strip() or default_desc,
                source_id=m.id,
                mobile_event_id=getattr(m, "mobile_event_id", None),
            )
        )

    # 4. Ajustes manuales / saldo inicial (Fondo de Emergencia): fechado en inicio real de uso de la app
    for fund in items:
        adj = round(float(fund.manual_adjustment or 0.0), 2)
        if abs(adj) <= 0.0:
            continue
        own_earliest = earliest_date_by_sub.get(fund.subcategory_id)
        adj_date = min(app_start_date, own_earliest) if own_earliest is not None else app_start_date
        events.append(
            PersonalFundLedgerEvent(
                event_key=f"adj:{fund.subcategory_id}",
                subcategory_id=fund.subcategory_id,
                event_type=PersonalFundLedgerEventType.ADJUSTMENT,
                event_date=adj_date,
                signed_amount=adj,
                amount=round(abs(adj), 2),
                description="Saldo inicial / ajuste manual",
            )
        )

    events.sort(
        key=lambda e: (
            e.event_date,
            _LEDGER_TYPE_ORDER.get(e.event_type, 99),
            e.source_id or 0,
            e.event_key,
        )
    )
    return events


def get_personal_funds_overview(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> PersonalFundsOverviewResponse:
    """Retorna la vista consolidada de saldos, metas, historial de movimientos y estado del Fondo de Emergencia."""
    ref_date = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, ref_date)
    items, by_id = _build_fund_summaries(db, target_date=ref_date)

    total_available = round(sum(i.available_balance for i in items), 2)
    total_savings = round(
        sum(i.available_balance for i in items if i.category_block == CategoryBlock.SAVINGS.value),
        2,
    )
    total_wants = round(
        sum(i.available_balance for i in items if i.category_block == CategoryBlock.WANTS.value),
        2,
    )
    total_needs = round(
        sum(i.available_balance for i in items if i.category_block == CategoryBlock.NEEDS.value),
        2,
    )
    total_withdrawn = round(sum(i.withdrawn_total for i in items), 2)

    movs = (
        db.query(pf_models.PersonalFundMovement)
        .order_by(pf_models.PersonalFundMovement.movement_date.desc(), pf_models.PersonalFundMovement.id.desc())
        .all()
    )
    movement_items: List[PersonalFundMovementItem] = []
    for m in movs:
        fund_info = by_id.get(m.subcategory_id)
        if not fund_info:
            continue
        movement_items.append(
            PersonalFundMovementItem(
                id=m.id,
                subcategory_id=m.subcategory_id,
                subcategory_name=fund_info.subcategory_name,
                category_block=fund_info.category_block,
                movement_type=PersonalFundMovementType(m.movement_type),
                amount=round(float(m.amount or 0.0), 2),
                movement_date=m.movement_date,
                description=m.description,
                transfer_group_id=m.transfer_group_id,
                mobile_event_id=getattr(m, "mobile_event_id", None),
                created_at=m.created_at,
            )
        )

    app_start_date = _resolve_app_start_date(db, ref_date)
    ledger_events = _build_fund_ledger_events(
        db, items, by_id, movs, current_ym, ref_date, app_start_date
    )

    ef_status = None
    ef_record = db.query(ef_models.EmergencyFund).first()
    if ef_record is not None:
        ef_status = evaluate_safety_status(ef_record, resolve_monthly_needs(db, current_ym))

    return PersonalFundsOverviewResponse(
        total_available=total_available,
        total_savings_funds=total_savings,
        total_wants_reserves=total_wants,
        total_needs_reserves=total_needs,
        total_withdrawn=total_withdrawn,
        funds=items,
        movements=movement_items,
        ledger_events=ledger_events,
        app_start_date=app_start_date,
        emergency_fund_status=ef_status,
    )


def withdraw_from_fund(
    db: Session,
    subcategory_id: int,
    request: PersonalFundWithdrawRequest,
    target_date: Optional[datetime.date] = None,
    mobile_event_id: Optional[str] = None,
) -> PersonalFundActionResponse:
    """Registra una retirada parcial de un fondo/hucha sin alterar el 50/30/20 mensual."""
    ref_date = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, ref_date)
    _, by_id = _build_fund_summaries(db, target_date=ref_date)

    fund = by_id.get(subcategory_id)
    if not fund:
        raise ValueError("La subcategoría indicada no existe o no es un fondo/hucha elegible.")

    clean_evt = (mobile_event_id or "").strip() or None
    if clean_evt:
        existing = (
            db.query(pf_models.PersonalFundMovement)
            .filter(pf_models.PersonalFundMovement.mobile_event_id == clean_evt)
            .first()
        )
        if existing:
            return PersonalFundActionResponse(
                success=True,
                message="Retirada ya sincronizada previamente.",
                movement_id=existing.id,
                updated_balance=fund.available_balance,
                emergency_fund_warning=None,
            )

    req_amt = round(float(request.amount or 0.0), 2)
    if req_amt <= 0.0:
        raise ValueError("El importe a retirar debe ser mayor a 0,00 €.")
    if fund.available_balance < req_amt:
        raise ValueError(
            f"Saldo insuficiente en '{fund.subcategory_name}': disponible {fund.available_balance:,.2f} €, "
            f"solicitado {req_amt:,.2f} €."
        )

    mov = pf_models.PersonalFundMovement(
        subcategory_id=subcategory_id,
        movement_type=PersonalFundMovementType.WITHDRAWAL.value,
        amount=req_amt,
        movement_date=request.movement_date or ref_date,
        description=(request.description or "").strip() or f"Retirada de {fund.subcategory_name}",
        mobile_event_id=clean_evt,
    )
    db.add(mov)
    db.flush()

    ef_warning = None
    if fund.is_emergency_fund:
        apply_ef_budget_delta(db, -req_amt, target_mes=current_ym)
        ef_warning = _evaluate_ef_warning(db, current_ym)

    db.commit()
    db.refresh(mov)
    updated_bal = round(fund.available_balance - req_amt, 2)
    logger.info("Retirada registrada en fondo %s (%s): -%.2f €.", subcategory_id, fund.subcategory_name, req_amt)
    return PersonalFundActionResponse(
        success=True,
        message=f"Retirados {req_amt:,.2f} € de '{fund.subcategory_name}'.",
        movement_id=mov.id,
        updated_balance=updated_bal,
        emergency_fund_warning=ef_warning,
    )


def reset_fund_to_zero(
    db: Session,
    subcategory_id: int,
    request: Optional[PersonalFundResetRequest] = None,
    target_date: Optional[datetime.date] = None,
) -> PersonalFundActionResponse:
    """Pone una hucha a 0,00 € registrando una retirada por su saldo disponible completo."""
    ref_date = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, ref_date)
    _, by_id = _build_fund_summaries(db, target_date=ref_date)

    fund = by_id.get(subcategory_id)
    if not fund:
        raise ValueError("La subcategoría indicada no existe o no es un fondo/hucha elegible.")
    if fund.available_balance <= 0.0:
        raise ValueError(f"La hucha '{fund.subcategory_name}' ya tiene saldo 0,00 €.")

    req = request or PersonalFundResetRequest()
    reset_amt = round(fund.available_balance, 2)
    mov = pf_models.PersonalFundMovement(
        subcategory_id=subcategory_id,
        movement_type=PersonalFundMovementType.RESET.value,
        amount=reset_amt,
        movement_date=req.movement_date or ref_date,
        description=(req.description or "").strip() or f"Puesta a 0 € de {fund.subcategory_name}",
    )
    db.add(mov)
    db.flush()

    ef_warning = None
    if fund.is_emergency_fund:
        apply_ef_budget_delta(db, -reset_amt, target_mes=current_ym)
        ef_warning = _evaluate_ef_warning(db, current_ym)

    db.commit()
    db.refresh(mov)
    logger.info("Puesta a 0 € en fondo %s (%s): -%.2f €.", subcategory_id, fund.subcategory_name, reset_amt)
    return PersonalFundActionResponse(
        success=True,
        message=f"Hucha '{fund.subcategory_name}' puesta a 0,00 € ({reset_amt:,.2f} € retirados).",
        movement_id=mov.id,
        updated_balance=0.0,
        emergency_fund_warning=ef_warning,
    )


def transfer_between_funds(
    db: Session,
    request: PersonalFundTransferRequest,
    target_date: Optional[datetime.date] = None,
    mobile_event_id: Optional[str] = None,
) -> PersonalFundActionResponse:
    """Ejecuta un traspaso atómico entre dos fondos/huchas personales sin alterar el 50/30/20 mensual."""
    if request.from_subcategory_id == request.to_subcategory_id:
        raise ValueError("La hucha origen y la hucha destino deben ser distintas.")

    ref_date = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, ref_date)
    _, by_id = _build_fund_summaries(db, target_date=ref_date)

    src = by_id.get(request.from_subcategory_id)
    dst = by_id.get(request.to_subcategory_id)
    if not src or not dst:
        raise ValueError("Tanto el origen como el destino deben ser fondos/huchas elegibles.")

    clean_evt = (mobile_event_id or "").strip() or None
    if clean_evt:
        existing = (
            db.query(pf_models.PersonalFundMovement)
            .filter(pf_models.PersonalFundMovement.mobile_event_id == clean_evt)
            .first()
        )
        if existing:
            return PersonalFundActionResponse(
                success=True,
                message="Traspaso ya sincronizado previamente.",
                movement_id=existing.id,
                updated_balance=src.available_balance,
                emergency_fund_warning=None,
            )

    req_amt = round(float(request.amount or 0.0), 2)
    if req_amt <= 0.0:
        raise ValueError("El importe del traspaso debe ser mayor a 0,00 €.")
    if src.available_balance < req_amt:
        raise ValueError(
            f"Saldo insuficiente en origen '{src.subcategory_name}': disponible {src.available_balance:,.2f} €, "
            f"solicitado {req_amt:,.2f} €."
        )

    mov_date = request.movement_date or ref_date
    group_id = str(uuid.uuid4())
    desc_text = (request.description or "").strip() or f"Traspaso de {src.subcategory_name} a {dst.subcategory_name}"

    mov_out = pf_models.PersonalFundMovement(
        subcategory_id=src.subcategory_id,
        movement_type=PersonalFundMovementType.TRANSFER_OUT.value,
        amount=req_amt,
        movement_date=mov_date,
        description=desc_text,
        transfer_group_id=group_id,
        mobile_event_id=clean_evt,
    )
    mov_in = pf_models.PersonalFundMovement(
        subcategory_id=dst.subcategory_id,
        movement_type=PersonalFundMovementType.TRANSFER_IN.value,
        amount=req_amt,
        movement_date=mov_date,
        description=desc_text,
        transfer_group_id=group_id,
    )
    db.add_all([mov_out, mov_in])
    db.flush()

    ef_warning = None
    if src.is_emergency_fund:
        apply_ef_budget_delta(db, -req_amt, target_mes=current_ym)
        ef_warning = _evaluate_ef_warning(db, current_ym)
    elif dst.is_emergency_fund:
        apply_ef_budget_delta(db, req_amt, target_mes=current_ym)

    db.commit()
    db.refresh(mov_out)
    updated_src = round(src.available_balance - req_amt, 2)
    logger.info("Traspaso entre fondos %s -> %s: %.2f € (grupo %s).", src.subcategory_id, dst.subcategory_id, req_amt, group_id)
    return PersonalFundActionResponse(
        success=True,
        message=f"Traspasados {req_amt:,.2f} € de '{src.subcategory_name}' a '{dst.subcategory_name}'.",
        movement_id=mov_out.id,
        updated_balance=updated_src,
        emergency_fund_warning=ef_warning,
    )


def update_fund_config(
    db: Session,
    subcategory_id: int,
    request: PersonalFundConfigUpdate,
    target_date: Optional[datetime.date] = None,
) -> PersonalFundSummaryItem:
    """Crea o actualiza la meta objetivo opcional (€) de una hucha personal."""
    _, by_id = _build_fund_summaries(db, target_date=target_date)
    if subcategory_id not in by_id:
        raise ValueError("La subcategoría indicada no existe o no es un fondo/hucha elegible.")

    target_val = (
        round(float(request.target_amount), 2)
        if request.target_amount is not None and request.target_amount > 0.0
        else None
    )
    cfg = (
        db.query(pf_models.PersonalFundConfig)
        .filter(pf_models.PersonalFundConfig.subcategory_id == subcategory_id)
        .first()
    )
    if cfg:
        cfg.target_amount = target_val
    else:
        cfg = pf_models.PersonalFundConfig(
            subcategory_id=subcategory_id,
            target_amount=target_val,
        )
        db.add(cfg)
    db.commit()

    _, updated_by_id = _build_fund_summaries(db, target_date=target_date)
    return updated_by_id[subcategory_id]


def delete_fund_movement(
    db: Session,
    movement_id: int,
    target_date: Optional[datetime.date] = None,
) -> bool:
    """Elimina un movimiento (o par completo si es traspaso) validando que ningún saldo quede negativo."""
    mov = (
        db.query(pf_models.PersonalFundMovement)
        .filter(pf_models.PersonalFundMovement.id == movement_id)
        .first()
    )
    if not mov:
        return False

    ref_date = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, ref_date)
    _, by_id = _build_fund_summaries(db, target_date=ref_date)

    if mov.transfer_group_id:
        siblings = (
            db.query(pf_models.PersonalFundMovement)
            .filter(pf_models.PersonalFundMovement.transfer_group_id == mov.transfer_group_id)
            .all()
        )
        sibling_sub_ids = {s.subcategory_id for s in siblings}
        archived_sibling = (
            db.query(cat_models.Subcategory)
            .filter(
                cat_models.Subcategory.id.in_(sibling_sub_ids),
                cat_models.Subcategory.is_archived.is_(True),
            )
            .first()
        )
        if archived_sibling is not None:
            raise ValueError(
                f"No se puede deshacer este traspaso porque la hucha '{archived_sibling.name}' "
                "ya fue eliminada."
            )
        in_mov = next(
            (s for s in siblings if s.movement_type == PersonalFundMovementType.TRANSFER_IN.value),
            None,
        )
        if in_mov:
            dst_fund = by_id.get(in_mov.subcategory_id)
            if dst_fund and round(dst_fund.available_balance - float(in_mov.amount or 0.0), 2) < 0.0:
                raise ValueError(
                    f"No se puede deshacer este traspaso: el saldo recibido en '{dst_fund.subcategory_name}' "
                    "ya fue retirado o traspasado."
                )
        for s in siblings:
            fund_info = by_id.get(s.subcategory_id)
            if fund_info and fund_info.is_emergency_fund:
                delta = float(s.amount or 0.0) if s.movement_type == PersonalFundMovementType.TRANSFER_OUT.value else -float(s.amount or 0.0)
                apply_ef_budget_delta(db, delta, target_mes=current_ym)
            db.delete(s)
        db.commit()
        return True

    mov_sub = (
        db.query(cat_models.Subcategory)
        .filter(cat_models.Subcategory.id == mov.subcategory_id)
        .first()
    )
    if mov_sub is not None and getattr(mov_sub, "is_archived", False):
        raise ValueError(
            f"No se puede deshacer este movimiento porque la hucha '{mov_sub.name}' ya fue eliminada."
        )

    fund_info = by_id.get(mov.subcategory_id)
    if fund_info and fund_info.is_emergency_fund:
        apply_ef_budget_delta(db, float(mov.amount or 0.0), target_mes=current_ym)

    db.delete(mov)
    db.commit()
    return True


def delete_fund_movement_by_identifier(
    db: Session,
    identifier: str,
    target_date: Optional[datetime.date] = None,
) -> Optional[int]:
    """Elimina un movimiento de fondo por id numérico o mobile_event_id."""
    clean_id = (identifier or "").strip()
    if not clean_id:
        return None

    if clean_id.isdigit():
        num_id = int(clean_id)
        if delete_fund_movement(db, num_id, target_date=target_date):
            return num_id

    mov = (
        db.query(pf_models.PersonalFundMovement)
        .filter(pf_models.PersonalFundMovement.mobile_event_id == clean_id)
        .first()
    )
    if not mov:
        return None

    mov_id = mov.id
    if delete_fund_movement(db, mov_id, target_date=target_date):
        return mov_id
    return None


def create_personal_fund(
    db: Session,
    request: PersonalFundCreateRequest,
    target_date: Optional[datetime.date] = None,
) -> PersonalFundSummaryItem:
    """Crea una nueva hucha personal en el bloque indicado (`SAVINGS`, `WANTS` o `NEEDS`) con meta opcional."""
    clean_name = (request.name or "").strip()
    if not clean_name:
        raise ValueError("El nombre de la nueva hucha no puede estar vacío.")

    target_block = CategoryBlock(request.block)
    categories = db.query(cat_models.Category).order_by(cat_models.Category.id).all()
    parent_cat = next(
        (c for c in categories if classify_category_block(c) == target_block),
        None,
    )
    if not parent_cat:
        raise ValueError(f"No se encontró la categoría principal para el bloque {request.block}.")

    existing = (
        db.query(cat_models.Subcategory)
        .filter(
            cat_models.Subcategory.category_id == parent_cat.id,
            cat_models.Subcategory.is_archived.is_(False),
            func.lower(cat_models.Subcategory.name) == clean_name.lower(),
        )
        .first()
    )
    if existing:
        if is_eligible_personal_fund_subcategory(parent_cat, existing):
            raise ValueError(f"Ya existe una hucha llamada '{existing.name}' en {parent_cat.name}.")
        existing.is_fund = True
        sub = existing
    else:
        sub = cat_models.Subcategory(
            name=clean_name,
            category_id=parent_cat.id,
            is_fund=True,
        )
        db.add(sub)
        db.flush()

    if request.target_amount is not None and request.target_amount > 0.0:
        rounded_goal = round(float(request.target_amount), 2)
        cfg = (
            db.query(pf_models.PersonalFundConfig)
            .filter(pf_models.PersonalFundConfig.subcategory_id == sub.id)
            .first()
        )
        if cfg:
            cfg.target_amount = rounded_goal
        else:
            db.add(
                pf_models.PersonalFundConfig(
                    subcategory_id=sub.id,
                    target_amount=rounded_goal,
                )
            )

    db.commit()
    _, by_id = _build_fund_summaries(db, target_date=target_date)
    created_summary = by_id.get(sub.id)
    if not created_summary:
        raise ValueError("No se pudo construir el resumen de la hucha recién creada.")
    return created_summary


def delete_personal_fund(
    db: Session,
    subcategory_id: int,
    target_date: Optional[datetime.date] = None,
) -> PersonalFundDeleteResponse:
    """
    Elimina de forma segura e híbrida una hucha personal creada por el usuario (Spec 024):
    - Blinda las huchas base de fábrica (HTTP 400).
    - Exige saldo disponible == 0,00 € y ninguna partida fija activa en Nómina y Fijos (HTTP 400).
    - Sin historial contable: borrado físico total (`PHYSICAL`).
    - Con historial pasado y ya vaciada: archivo lógico (`ARCHIVED`) conservando intacto el histórico.
    """
    sub = (
        db.query(cat_models.Subcategory)
        .filter(cat_models.Subcategory.id == subcategory_id)
        .first()
    )
    if not sub or getattr(sub, "is_archived", False):
        raise ValueError("Hucha personal no encontrada.")

    cat = (
        db.query(cat_models.Category)
        .filter(cat_models.Category.id == sub.category_id)
        .first()
    )
    if not cat or not is_eligible_personal_fund_subcategory(cat, sub):
        raise ValueError("Hucha personal no encontrada.")

    if is_default_personal_subcategory(sub.name) or is_emergency_fund_subcategory(sub):
        raise ValueError(
            f"La hucha '{sub.name}' es una hucha base del sistema y no se puede eliminar."
        )

    ref_date = target_date or datetime.date.today()
    current_ym = resolve_current_cycle_key(db, ref_date)
    _, by_id = _build_fund_summaries(db, target_date=ref_date)
    summary = by_id.get(sub.id)
    available = round(float(summary.available_balance or 0.0), 2) if summary else 0.0
    if available > 0.0:
        raise ValueError(
            f"No puedes eliminar '{sub.name}' mientras tenga saldo disponible "
            f"({available:,.2f} €). Traspasa o retira su saldo hasta dejarla a 0,00 €."
        )

    active_tpl = (
        db.query(fc_models.FixedCommitmentTemplate)
        .filter(
            fc_models.FixedCommitmentTemplate.subcategory_id == sub.id,
            fc_models.FixedCommitmentTemplate.is_active.is_(True),
        )
        .first()
    )
    if active_tpl:
        raise ValueError(
            f"No puedes eliminar '{sub.name}' porque tiene una partida fija activa en "
            f"Nómina y Fijos ('{active_tpl.name}'). Páusala o elimínala primero."
        )

    tx_count = (
        db.query(tx_models.Transaction)
        .filter(tx_models.Transaction.subcategory_id == sub.id)
        .count()
    )
    mov_count = (
        db.query(pf_models.PersonalFundMovement)
        .filter(pf_models.PersonalFundMovement.subcategory_id == sub.id)
        .count()
    )
    fc_tpl_count = (
        db.query(fc_models.FixedCommitmentTemplate)
        .filter(fc_models.FixedCommitmentTemplate.subcategory_id == sub.id)
        .count()
    )
    fc_mon_count = (
        db.query(fc_models.MonthlyFixedCommitment)
        .filter(fc_models.MonthlyFixedCommitment.subcategory_id == sub.id)
        .count()
    )
    nonzero_budget_count = (
        db.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.subcategory_id == sub.id,
            func.abs(pres_models.MonthlyBudget.amount) > 0.001,
        )
        .count()
    )

    sub_name = sub.name
    has_history = (
        tx_count > 0
        or mov_count > 0
        or fc_tpl_count > 0
        or fc_mon_count > 0
        or nonzero_budget_count > 0
    )

    db.query(pf_models.PersonalFundConfig).filter(
        pf_models.PersonalFundConfig.subcategory_id == sub.id
    ).delete()

    if not has_history:
        db.query(pres_models.MonthlyBudget).filter(
            pres_models.MonthlyBudget.subcategory_id == sub.id
        ).delete()
        db.delete(sub)
        db.commit()
        return PersonalFundDeleteResponse(
            success=True,
            subcategory_id=subcategory_id,
            deleted_mode="PHYSICAL",
            message=f"Hucha '{sub_name}' eliminada permanentemente.",
        )

    sub.is_archived = True
    db.query(pres_models.MonthlyBudget).filter(
        pres_models.MonthlyBudget.subcategory_id == sub.id,
        (pres_models.MonthlyBudget.month == "BASE")
        | (pres_models.MonthlyBudget.month > current_ym),
    ).delete(synchronize_session=False)
    db.commit()
    return PersonalFundDeleteResponse(
        success=True,
        subcategory_id=subcategory_id,
        deleted_mode="ARCHIVED",
        message=f"Hucha '{sub_name}' eliminada de tus huchas activas (histórico pasado conservado).",
    )


def validate_no_negative_fund_impact(
    db: Session,
    subcategory_deltas: Dict[int, float],
    target_date: Optional[datetime.date] = None,
) -> None:
    """
    Guardia anti-negativos transversal: rechaza con ValueError si la reducción de aportaciones
    (borrado de transacción, reversión de pauta o rebaja de presupuesto <= actual) dejaría
    alguna hucha con saldo disponible < 0,00 €.
    """
    neg_deltas = {sid: round(float(delta), 2) for sid, delta in subcategory_deltas.items() if round(float(delta), 2) < 0.0}
    if not neg_deltas:
        return

    _, by_id = _build_fund_summaries(db, target_date=target_date)
    for sid, delta in neg_deltas.items():
        fund = by_id.get(sid)
        if not fund:
            continue
        projected = round(fund.available_balance + delta, 2)
        if projected < 0.0:
            raise ValueError(
                f"Operación bloqueada: la hucha '{fund.subcategory_name}' quedaría en negativo "
                f"({projected:,.2f} €) porque ya retiraste o traspasaste parte de ese dinero."
            )
