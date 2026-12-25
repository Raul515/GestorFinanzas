"""Pruebas unitarias del motor SSOT de ciclos financieros personales (Spec 019 - Fase 1)."""

import datetime
from sqlalchemy.orm import Session

from backend.domain.models.categories import Category, Subcategory
from backend.domain.models.financial_cycle import FinancialCycleRule
from backend.domain.models.guidelines import AppliedGuidelineStrategy
from backend.domain.models.transactions import Transaction
from backend.services.financial_cycle_service import (
    get_financial_cycle_config,
    preview_cycle_change,
    update_cycle_start_day,
)
from backend.utils.dates import (
    CycleRuleSpec,
    cycle_date_range,
    is_cycle_end_window,
    nominal_cycle_key_for_start,
    nominal_cycle_start_date,
    resolve_cycle_key,
)


def test_default_natural_month_partition_and_year_rollover():
    """Sin reglas, el comportamiento es 100% mes natural."""
    assert cycle_date_range("2026-12", []) == (datetime.date(2026, 12, 1), datetime.date(2026, 12, 31))
    assert cycle_date_range("2024-02", []) == (datetime.date(2024, 2, 1), datetime.date(2024, 2, 29))
    assert resolve_cycle_key(datetime.date(2026, 12, 31), []) == "2026-12"
    assert is_cycle_end_window(datetime.date(2026, 12, 26), "2026-12", []) is True
    assert is_cycle_end_window(datetime.date(2026, 12, 25), "2026-12", []) is False


def test_majority_of_days_naming_rule():
    """Valida regla de mayoría de días para días <= 15 y >= 16."""
    assert nominal_cycle_start_date("2026-12", 1) == datetime.date(2026, 12, 1)
    assert nominal_cycle_start_date("2026-12", 5) == datetime.date(2026, 12, 5)
    assert nominal_cycle_start_date("2026-12", 15) == datetime.date(2026, 12, 15)
    assert nominal_cycle_start_date("2026-12", 16) == datetime.date(2026, 11, 16)
    assert nominal_cycle_start_date("2026-12", 25) == datetime.date(2026, 11, 25)
    assert nominal_cycle_start_date("2027-01", 25) == datetime.date(2026, 12, 25)
    assert nominal_cycle_start_date("2026-12", 28) == datetime.date(2026, 11, 28)

    assert nominal_cycle_key_for_start(datetime.date(2026, 12, 5), 5) == "2026-12"
    assert nominal_cycle_key_for_start(datetime.date(2026, 11, 25), 25) == "2026-12"
    assert nominal_cycle_key_for_start(datetime.date(2026, 12, 25), 25) == "2027-01"


def test_continuous_partition_across_multiple_rule_changes():
    """Garantiza end(M) = start(M+1) - 1 día en cambios sucesivos (1 -> 25 -> 1)."""
    rules = [
        CycleRuleSpec("2027-01", 25, datetime.date(2026, 12, 25)),
        CycleRuleSpec("2027-07", 1, datetime.date(2027, 7, 1)),
    ]

    # Nov 2026 congelado en natural
    assert cycle_date_range("2026-11", rules) == (datetime.date(2026, 11, 1), datetime.date(2026, 11, 30))
    # Dic 2026 puente corto (24 días)
    assert cycle_date_range("2026-12", rules) == (datetime.date(2026, 12, 1), datetime.date(2026, 12, 24))
    # Ene 2027 ya en ciclo 25..24
    assert cycle_date_range("2027-01", rules) == (datetime.date(2026, 12, 25), datetime.date(2027, 1, 24))
    # Jun 2027 puente largo (37 días)
    assert cycle_date_range("2027-06", rules) == (datetime.date(2027, 5, 25), datetime.date(2027, 6, 30))
    # Jul 2027 de vuelta a mes natural
    assert cycle_date_range("2027-07", rules) == (datetime.date(2027, 7, 1), datetime.date(2027, 7, 31))

    # Invariante global sin huecos ni solapes durante todo el rango
    months = [
        "2026-10", "2026-11", "2026-12",
        "2027-01", "2027-02", "2027-03", "2027-04", "2027-05", "2027-06", "2027-07", "2027-08",
    ]
    prev_end = None
    for mk in months:
        s_d, e_d = cycle_date_range(mk, rules)
        assert s_d <= e_d
        if prev_end is not None:
            assert s_d == prev_end + datetime.timedelta(days=1)
        prev_end = e_d
        assert resolve_cycle_key(s_d, rules) == mk
        assert resolve_cycle_key(e_d, rules) == mk

    # Ventana de barrido para ciclo 2027-01 (25/12/2026 .. 24/01/2027)
    assert is_cycle_end_window(datetime.date(2027, 1, 18), "2027-01", rules) is False
    assert is_cycle_end_window(datetime.date(2027, 1, 19), "2027-01", rules) is True
    assert is_cycle_end_window(datetime.date(2027, 1, 24), "2027-01", rules) is True


def test_transition_scenarios_a_b_c_and_replace_pending(db_session: Session):
    """Valida escenarios A (antes), B (gracia <=5d), C (>5d) y reemplazo de regla pendiente."""
    # Escenario A: hoy es 10/12/2026 -> cambio a día 25 entra el 25/12/2026 (2027-01)
    prev_a = preview_cycle_change(db_session, 25, target_date=datetime.date(2026, 12, 10))
    assert prev_a.scenario == "UPCOMING"
    assert prev_a.effective_from_month == "2027-01"
    assert prev_a.effective_start_date == datetime.date(2026, 12, 25)
    assert prev_a.bridge_month_key == "2026-12"
    assert prev_a.bridge_days_count == 24

    # Persistir y verificar que al cambiar de opinión antes del 25/12 se reemplaza la regla pendiente
    update_cycle_start_day(db_session, 25, target_date=datetime.date(2026, 12, 10))
    cfg = update_cycle_start_day(db_session, 20, target_date=datetime.date(2026, 12, 12))
    assert len(cfg.rules) == 1
    assert cfg.pending_rule is not None
    assert cfg.pending_rule.cycle_start_day == 20
    assert cfg.pending_rule.effective_start_date == datetime.date(2026, 12, 20)

    # Limpiar para probar Escenario B (gracia 2 días tras el 25/12)
    db_session.query(FinancialCycleRule).delete()
    db_session.commit()
    prev_b = preview_cycle_change(db_session, 25, target_date=datetime.date(2026, 12, 27))
    assert prev_b.scenario == "GRACE_WINDOW"
    assert prev_b.uses_grace_window is True
    assert prev_b.grace_days_elapsed == 2
    assert prev_b.effective_from_month == "2027-01"
    assert prev_b.effective_start_date == datetime.date(2026, 12, 25)

    # Escenario C: hoy es 31/12/2026 (6 días tras el 25/12 > 5 días)
    prev_c = preview_cycle_change(db_session, 25, target_date=datetime.date(2026, 12, 31))
    assert prev_c.scenario == "DEFERRED_AFTER_GRACE"
    assert prev_c.uses_grace_window is False
    assert prev_c.effective_from_month == "2027-02"
    assert prev_c.effective_start_date == datetime.date(2027, 1, 25)
    assert prev_c.bridge_month_key == "2027-01"
    assert prev_c.bridge_days_count == 24


def test_grace_window_blocked_by_applied_strategy_safeguard(db_session: Session):
    """Si hay pauta o barrido aplicado en [recent_start, today], pospone el cambio al siguiente ciclo."""
    cat = Category(name="Ahorro e Inversión (20%)", type="expense")
    db_session.add(cat)
    db_session.flush()
    sub = Subcategory(name="Inversión Largo Plazo", category_id=cat.id)
    db_session.add(sub)
    db_session.flush()

    strat = AppliedGuidelineStrategy(
        month="2026-12",
        scenario_type="MONTH_END_SWEEP",
        strategy_type="DEFAULT_SAVINGS",
        allocated_amount=100.0,
    )
    db_session.add(strat)
    db_session.flush()

    tx = Transaction(
        date=datetime.date(2026, 12, 26),
        amount=100.0,
        description="Barrido fin de mes",
        subcategory_id=sub.id,
        applied_strategy_id=strat.id,
    )
    db_session.add(tx)
    db_session.commit()

    prev = preview_cycle_change(db_session, 25, target_date=datetime.date(2026, 12, 27))
    assert prev.scenario == "DEFERRED_STRATEGY_SAFEGUARD"
    assert prev.uses_grace_window is False
    assert prev.effective_from_month == "2027-02"
    assert prev.effective_start_date == datetime.date(2027, 1, 25)

    cfg = get_financial_cycle_config(db_session, target_date=datetime.date(2026, 12, 27))
    assert cfg.cycle_start_day == 1


def test_cycle_25_integrates_repo_base_init_and_mobile_summary(db_session: Session):
    """Con ciclo día 25 (desde 2026-12), verifica transacciones, BASE Día 1 del ciclo y resumen móvil."""
    from backend.database.componentes.sqlite_crud import SQLiteRepository
    from backend.domain.models.budgets import MonthlyBudget
    from backend.services.mobile.summary_service import get_mobile_monthly_summary
    from backend.services.safety_guard import ensure_current_month_initialized

    # Regla activa para 2026-12 (25/11/2026 .. 24/12/2026)
    db_session.add(
        FinancialCycleRule(
            effective_from_month="2026-12",
            cycle_start_day=25,
            effective_start_date=datetime.date(2026, 11, 25),
        )
    )
    cat_inc = Category(name="Ingresos Netos", type="income")
    cat_wants = Category(name="Deseos (30%)", type="expense")
    db_session.add_all([cat_inc, cat_wants])
    db_session.flush()
    sub_nom = Subcategory(name="Salario NETO", category_id=cat_inc.id)
    sub_ocio = Subcategory(name="Ocio", category_id=cat_wants.id)
    db_session.add_all([sub_nom, sub_ocio])
    db_session.flush()

    db_session.add(MonthlyBudget(month="BASE", subcategory_id=sub_nom.id, amount=2000.0))
    db_session.add_all([
        Transaction(date=datetime.date(2026, 11, 24), amount=10.0, description="Ciclo anterior", subcategory_id=sub_ocio.id),
        Transaction(date=datetime.date(2026, 11, 25), amount=30.0, description="Inicio dic", subcategory_id=sub_ocio.id),
        Transaction(date=datetime.date(2026, 12, 24), amount=20.0, description="Fin dic", subcategory_id=sub_ocio.id),
        Transaction(date=datetime.date(2026, 12, 25), amount=40.0, description="Inicio ene", subcategory_id=sub_ocio.id),
    ])
    db_session.commit()

    # 1. Materialización BASE ocurre el 25/11/2026 sobre clave 2026-12
    assert ensure_current_month_initialized(db_session, target_date=datetime.date(2026, 11, 25)) is True
    nom_dec = (
        db_session.query(MonthlyBudget)
        .filter(MonthlyBudget.month == "2026-12", MonthlyBudget.subcategory_id == sub_nom.id)
        .first()
    )
    assert nom_dec is not None and nom_dec.amount == 2000.0

    # 2. Repositorio filtra exactamente 25/11 .. 24/12
    repo = SQLiteRepository(db_session)
    dec_txs = repo.get_transactions("2026-12")
    assert sorted(t.description for t in dec_txs) == ["Fin dic", "Inicio dic"]

    # 3. Resumen móvil devuelve metadatos de ciclo y mismas transacciones
    summary = get_mobile_monthly_summary(db_session, month="2026-12")
    assert summary.cycle_start_day == 25
    assert summary.cycle_start_date == "2026-11-25"
    assert summary.cycle_end_date == "2026-12-24"
    assert summary.total_income == 2000.0
    assert summary.total_spent == 50.0
    assert sorted(t.description for t in summary.transactions) == ["Fin dic", "Inicio dic"]
