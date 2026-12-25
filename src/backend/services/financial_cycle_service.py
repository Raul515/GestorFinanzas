"""Servicio SSOT del Ciclo Financiero Personal Configurable (Spec 019)."""

import datetime
import logging
from typing import List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.domain.models.financial_cycle import FinancialCycleRule
from backend.domain.models.guidelines import AppliedGuidelineStrategy
from backend.domain.models.transactions import Transaction
from backend.domain.schemas.financial_cycle import (
    FinancialCycleConfigResponse,
    FinancialCyclePreviewResponse,
    FinancialCycleRuleItem,
)
from backend.utils.dates import (
    CycleRuleSpec,
    cycle_date_range,
    get_active_day_for_month,
    get_next_month_key,
    get_prev_month_key,
    is_cycle_end_window,
    is_natural_month_range,
    nominal_cycle_key_for_start,
    nominal_cycle_start_date,
    resolve_cycle_key,
)

logger = logging.getLogger(__name__)

GRACE_WINDOW_DAYS = 5


def _fmt_es(d: datetime.date) -> str:
    return d.strftime("%d/%m/%Y")


def get_cycle_rules_orm(db: Session) -> List[FinancialCycleRule]:
    """Devuelve todas las reglas de ciclo financiero ordenadas ascendentemente por mes efectivo."""
    return (
        db.query(FinancialCycleRule)
        .order_by(FinancialCycleRule.effective_from_month.asc())
        .all()
    )


def get_cycle_rule_specs(db: Session) -> List[CycleRuleSpec]:
    """Devuelve las reglas como especificaciones puras inmutables para `utils.dates`."""
    return [
        CycleRuleSpec(
            effective_from_month=r.effective_from_month,
            cycle_start_day=r.cycle_start_day,
            effective_start_date=r.effective_start_date,
        )
        for r in get_cycle_rules_orm(db)
    ]


def get_active_cycle_start_day(
    db: Session,
    month_key: Optional[str] = None,
    target_date: Optional[datetime.date] = None,
) -> int:
    """Devuelve el `cycle_start_day` vigente para `month_key` o la fecha indicada."""
    specs = get_cycle_rule_specs(db)
    ref_month = month_key or resolve_cycle_key(target_date or datetime.date.today(), specs)
    return get_active_day_for_month(ref_month, specs)


def get_financial_cycle_range_for_month(
    db: Session,
    month_key: str,
) -> Tuple[datetime.date, datetime.date]:
    """Resuelve `(start_date, end_date)` del ciclo financiero personal `month_key`."""
    return cycle_date_range(month_key, get_cycle_rule_specs(db))


def resolve_current_cycle_key(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> str:
    """Resuelve la clave `YYYY-MM` del ciclo financiero activo para `target_date`."""
    return resolve_cycle_key(target_date or datetime.date.today(), get_cycle_rule_specs(db))


def _has_applied_strategy_in_range(
    db: Session,
    month_key: str,
    start_d: datetime.date,
    end_d: datetime.date,
) -> bool:
    """Comprueba si existe alguna pauta o barrido aplicado en `month_key` con transacciones en `[start_d, end_d]`."""
    strategies = (
        db.query(AppliedGuidelineStrategy)
        .filter(AppliedGuidelineStrategy.month == month_key)
        .all()
    )
    if not strategies:
        return False
    strat_ids = [s.id for s in strategies]
    tx_count = (
        db.query(Transaction)
        .filter(
            Transaction.applied_strategy_id.in_(strat_ids),
            Transaction.date.between(start_d, end_d),
        )
        .count()
    )
    return tx_count > 0


def _candidate_starts_for_day(
    today: datetime.date,
    new_day: int,
) -> Tuple[datetime.date, datetime.date]:
    """Devuelve `(recent_start <= today, upcoming_start > today)` para `new_day` (1..28)."""
    day = max(1, min(28, new_day))
    cur_month_start = datetime.date(today.year, today.month, day)
    if cur_month_start <= today:
        recent_start = cur_month_start
        next_y, next_m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        upcoming_start = datetime.date(next_y, next_m, day)
    else:
        prev_y, prev_m = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
        recent_start = datetime.date(prev_y, prev_m, day)
        upcoming_start = cur_month_start
    return recent_start, upcoming_start


def _next_valid_future_start(
    cur_key: str,
    cur_start: datetime.date,
    upcoming_start: datetime.date,
    new_day: int,
) -> Tuple[str, datetime.date]:
    """Asegura que el inicio futuro elegido tenga clave nominal estrictamente mayor que `cur_key`."""
    eff_start = upcoming_start
    eff_key = nominal_cycle_key_for_start(eff_start, new_day)
    while eff_start <= cur_start or eff_key <= cur_key:
        eff_key = get_next_month_key(eff_key)
        eff_start = nominal_cycle_start_date(eff_key, new_day)
    return eff_key, eff_start


def _compute_transition_plan(
    db: Session,
    new_day: int,
    target_date: Optional[datetime.date] = None,
) -> FinancialCyclePreviewResponse:
    """Calcula de forma determinista el efecto de cambiar a `new_day` sin mutar la BD."""
    today = target_date or datetime.date.today()
    clean_day = new_day
    if clean_day < 1 or clean_day > 28:
        raise ValueError("El día de inicio del mes financiero debe estar entre 1 y 28.")

    orm_rules = get_cycle_rules_orm(db)
    # Separar reglas ya vigentes (o pasadas) de una eventual regla futura pendiente
    active_rules = [r for r in orm_rules if r.effective_start_date <= today]
    pending_rules = [r for r in orm_rules if r.effective_start_date > today]
    replaces_pending = bool(pending_rules)

    active_specs = [
        CycleRuleSpec(
            effective_from_month=r.effective_from_month,
            cycle_start_day=r.cycle_start_day,
            effective_start_date=r.effective_start_date,
        )
        for r in active_rules
    ]
    cur_key = resolve_cycle_key(today, active_specs)
    cur_start, _ = cycle_date_range(cur_key, active_specs)
    cur_day = get_active_day_for_month(cur_key, active_specs)

    if clean_day == cur_day:
        msg = (
            f"Tu ciclo financiero actual ya inicia el día {clean_day}."
            if not replaces_pending
            else f"Se cancelará el cambio futuro pendiente y seguirás iniciando el día {clean_day}."
        )
        return FinancialCyclePreviewResponse(
            current_cycle_start_day=cur_day,
            requested_cycle_start_day=clean_day,
            scenario="NO_CHANGE",
            replaces_pending_rule=replaces_pending,
            message=msg,
        )

    recent_start, upcoming_start = _candidate_starts_for_day(today, clean_day)
    days_since_recent = (today - recent_start).days
    recent_key = nominal_cycle_key_for_start(recent_start, clean_day)

    # Escenario B: Ventana de gracia de 0..5 días tras el inicio reciente
    in_grace = 0 <= days_since_recent <= GRACE_WINDOW_DAYS
    can_apply_grace = in_grace and recent_start > cur_start and recent_key > cur_key

    if can_apply_grace:
        safeguard_blocked = _has_applied_strategy_in_range(db, cur_key, recent_start, today)
        if not safeguard_blocked:
            bridge_key = get_prev_month_key(recent_key)
            bridge_end = recent_start - datetime.timedelta(days=1)
            next_spec = list(active_specs) + [
                CycleRuleSpec(
                    effective_from_month=recent_key,
                    cycle_start_day=clean_day,
                    effective_start_date=recent_start,
                )
            ]
            _, eff_end = cycle_date_range(recent_key, next_spec)
            bridge_start, _ = cycle_date_range(bridge_key, next_spec)
            bridge_days = (bridge_end - bridge_start).days + 1
            return FinancialCyclePreviewResponse(
                current_cycle_start_day=cur_day,
                requested_cycle_start_day=clean_day,
                scenario="GRACE_WINDOW",
                effective_from_month=recent_key,
                effective_start_date=recent_start,
                effective_end_date=eff_end,
                bridge_month_key=bridge_key,
                bridge_start_date=bridge_start,
                bridge_end_date=bridge_end,
                bridge_days_count=bridge_days,
                uses_grace_window=True,
                grace_days_elapsed=days_since_recent,
                replaces_pending_rule=replaces_pending,
                message=(
                    f"Dentro de los {GRACE_WINDOW_DAYS} días de margen ({days_since_recent} día(s) desde el "
                    f"{_fmt_es(recent_start)}): {recent_key} arrancará desde el {_fmt_es(recent_start)} "
                    f"(mes puente {bridge_key}: {_fmt_es(bridge_start)} – {_fmt_es(bridge_end)}, {bridge_days} días)."
                ),
            )
        # Bloqueado por salvaguarda de pautas/barridos aplicados
        eff_key, eff_start = _next_valid_future_start(cur_key, cur_start, upcoming_start, clean_day)
        bridge_key = get_prev_month_key(eff_key)
        bridge_end = eff_start - datetime.timedelta(days=1)
        next_spec = list(active_specs) + [
            CycleRuleSpec(
                effective_from_month=eff_key,
                cycle_start_day=clean_day,
                effective_start_date=eff_start,
            )
        ]
        _, eff_end = cycle_date_range(eff_key, next_spec)
        bridge_start, _ = cycle_date_range(bridge_key, next_spec)
        bridge_days = (bridge_end - bridge_start).days + 1
        return FinancialCyclePreviewResponse(
            current_cycle_start_day=cur_day,
            requested_cycle_start_day=clean_day,
            scenario="DEFERRED_STRATEGY_SAFEGUARD",
            effective_from_month=eff_key,
            effective_start_date=eff_start,
            effective_end_date=eff_end,
            bridge_month_key=bridge_key,
            bridge_start_date=bridge_start,
            bridge_end_date=bridge_end,
            bridge_days_count=bridge_days,
            uses_grace_window=False,
            grace_days_elapsed=days_since_recent,
            replaces_pending_rule=replaces_pending,
            message=(
                f"Hay una pauta o barrido aplicado entre el {_fmt_es(recent_start)} y hoy: "
                f"por seguridad, el cambio se programará para el {_fmt_es(eff_start)} ({eff_key}) "
                f"con mes puente {bridge_key} ({_fmt_es(bridge_start)} – {_fmt_es(bridge_end)}, {bridge_days} días)."
            ),
        )

    # Escenario A o C: programar al próximo inicio futuro válido
    eff_key, eff_start = _next_valid_future_start(cur_key, cur_start, upcoming_start, clean_day)
    bridge_key = get_prev_month_key(eff_key)
    bridge_end = eff_start - datetime.timedelta(days=1)
    next_spec = list(active_specs) + [
        CycleRuleSpec(
            effective_from_month=eff_key,
            cycle_start_day=clean_day,
            effective_start_date=eff_start,
        )
    ]
    _, eff_end = cycle_date_range(eff_key, next_spec)
    bridge_start, _ = cycle_date_range(bridge_key, next_spec)
    bridge_days = (bridge_end - bridge_start).days + 1

    scenario = "DEFERRED_AFTER_GRACE" if days_since_recent > GRACE_WINDOW_DAYS and recent_start > cur_start else "UPCOMING"
    prefix = (
        f"Pasados más de {GRACE_WINDOW_DAYS} días desde el {_fmt_es(recent_start)}: "
        if scenario == "DEFERRED_AFTER_GRACE"
        else ""
    )
    return FinancialCyclePreviewResponse(
        current_cycle_start_day=cur_day,
        requested_cycle_start_day=clean_day,
        scenario=scenario,
        effective_from_month=eff_key,
        effective_start_date=eff_start,
        effective_end_date=eff_end,
        bridge_month_key=bridge_key,
        bridge_start_date=bridge_start,
        bridge_end_date=bridge_end,
        bridge_days_count=bridge_days,
        uses_grace_window=False,
        grace_days_elapsed=days_since_recent if scenario == "DEFERRED_AFTER_GRACE" else None,
        replaces_pending_rule=replaces_pending,
        message=(
            f"{prefix}el nuevo ciclo {eff_key} (día {clean_day}) entrará en vigor el {_fmt_es(eff_start)} "
            f"(mes puente {bridge_key}: {_fmt_es(bridge_start)} – {_fmt_es(bridge_end)}, {bridge_days} días)."
        ),
    )


def get_financial_cycle_config(
    db: Session,
    target_date: Optional[datetime.date] = None,
) -> FinancialCycleConfigResponse:
    """Devuelve el estado completo del ciclo financiero personal."""
    today = target_date or datetime.date.today()
    orm_rules = get_cycle_rules_orm(db)
    specs = [
        CycleRuleSpec(
            effective_from_month=r.effective_from_month,
            cycle_start_day=r.cycle_start_day,
            effective_start_date=r.effective_start_date,
        )
        for r in orm_rules
    ]
    cur_key = resolve_cycle_key(today, specs)
    cur_start, cur_end = cycle_date_range(cur_key, specs)
    cur_day = get_active_day_for_month(cur_key, specs)
    pending_orm = next((r for r in orm_rules if r.effective_start_date > today), None)

    return FinancialCycleConfigResponse(
        cycle_start_day=cur_day,
        current_month_key=cur_key,
        current_cycle_start=cur_start,
        current_cycle_end=cur_end,
        is_cycle_end_window=is_cycle_end_window(today, cur_key, specs, window_days=GRACE_WINDOW_DAYS),
        is_natural_month=is_natural_month_range(cur_key, cur_start, cur_end),
        pending_rule=FinancialCycleRuleItem.model_validate(pending_orm) if pending_orm else None,
        rules=[FinancialCycleRuleItem.model_validate(r) for r in orm_rules],
    )


def preview_cycle_change(
    db: Session,
    cycle_start_day: int,
    target_date: Optional[datetime.date] = None,
) -> FinancialCyclePreviewResponse:
    """Calcula la vista previa del cambio de día de inicio del mes financiero."""
    return _compute_transition_plan(db, cycle_start_day, target_date=target_date)


def update_cycle_start_day(
    db: Session,
    cycle_start_day: int,
    target_date: Optional[datetime.date] = None,
) -> FinancialCycleConfigResponse:
    """Persiste una nueva vigencia de ciclo financiero reemplazando reglas futuras pendientes si existen."""
    today = target_date or datetime.date.today()
    preview = _compute_transition_plan(db, cycle_start_day, target_date=today)

    # Eliminar cualquier regla futura pendiente antes de insertar la nueva decisión
    pending_rules = (
        db.query(FinancialCycleRule)
        .filter(FinancialCycleRule.effective_start_date > today)
        .all()
    )
    for pr in pending_rules:
        db.delete(pr)
    if pending_rules:
        db.flush()

    if (
        preview.scenario != "NO_CHANGE"
        and preview.effective_from_month is not None
        and preview.effective_start_date is not None
    ):
        existing_same_month = (
            db.query(FinancialCycleRule)
            .filter(FinancialCycleRule.effective_from_month == preview.effective_from_month)
            .first()
        )
        if existing_same_month:
            existing_same_month.cycle_start_day = preview.requested_cycle_start_day
            existing_same_month.effective_start_date = preview.effective_start_date
        else:
            db.add(
                FinancialCycleRule(
                    effective_from_month=preview.effective_from_month,
                    cycle_start_day=preview.requested_cycle_start_day,
                    effective_start_date=preview.effective_start_date,
                )
            )
        db.commit()
        if preview.uses_grace_window:
            from backend.services.safety_guard import ensure_current_month_initialized

            ensure_current_month_initialized(db, target_date=today)
    else:
        db.commit()

    logger.info(
        "Regla de ciclo financiero actualizada: día %d, escenario %s (efectivo desde %s).",
        preview.requested_cycle_start_day,
        preview.scenario,
        preview.effective_from_month,
    )
    return get_financial_cycle_config(db, target_date=today)
