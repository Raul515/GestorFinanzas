"""
Pruebas de integración para los endpoints de la API de pautas deterministas (/guidelines).
Verifica los contratos REST para evaluación mensual y diagnóstico anual.
"""

import pytest
from fastapi.testclient import TestClient


def test_api_monthly_guidelines_surplus(client: TestClient):
    """Verifica que el endpoint /guidelines/monthly evalúe correctamente un escenario de excedente."""
    payload = {
        "month_key": "2026-05",
        "month_name": "Mayo",
        "real_income": 3000.0,
        "budget_income": 3000.0,
        "real_needs": 1200.0,  # 40% vs 50% meta -> 300 € excedente
        "real_wants": 700.0,
        "real_savings": 1100.0,
        "safety_status": {
            "is_configured": True,
            "coverage_months": 2.5,
            "target_months": 3.0,
            "gap": 500.0,
        },
    }

    response = client.post("/guidelines/monthly", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["month_key"] == "2026-05"
    assert data["real_income"] == 3000.0
    assert data["savings_rate"] == pytest.approx(36.67, 0.01)
    assert len(data["guidelines"]) >= 1

    # Escenario detectado debe ser NEEDS_SURPLUS
    scenarios = [g["scenario_type"] for g in data["guidelines"]]
    assert "NEEDS_SURPLUS" in scenarios

    # Tabla sinóptica presente
    assert len(data["synoptic_table"]) >= 1


def test_api_monthly_guidelines_deficit(client: TestClient):
    """Verifica que el endpoint /guidelines/monthly gestione jerarquía de absorción en déficit."""
    payload = {
        "month_key": "2026-06",
        "month_name": "Junio",
        "real_income": 2000.0,
        "budget_income": 2000.0,
        "real_needs": 1200.0,  # 60% vs 50% meta -> 200 € exceso
        "real_wants": 500.0,
        "real_savings": 300.0,
    }

    response = client.post("/guidelines/monthly", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["month_key"] == "2026-06"
    assert data["status_severity"] == "alert"
    scenarios = [g["scenario_type"] for g in data["guidelines"]]
    assert "NEEDS_DEFICIT" in scenarios


def test_api_annual_guidelines(client: TestClient):
    """Verifica que el endpoint /guidelines/annual evalúe correctamente métricas consolidadas."""
    metrics = {
        "ingresos_anual_real": 36000.0,
        "nec_anual_real": 18000.0,
        "des_anual_real": 9000.0,
        "aho_anual_real": 8000.0,
        "pct_nec_real": 50.0,
        "pct_des_real": 25.0,
        "pct_aho_real": 22.22,
        "ahorro_acumulado_total": 8000.0,
    }

    response = client.post("/guidelines/annual", json={"metrics": metrics})
    assert response.status_code == 200
    data = response.json()

    assert "overall_health" in data
    assert data["average_savings_rate"] == pytest.approx(22.22, 0.01)
    assert len(data["guidelines"]) >= 1


def test_api_apply_strategy_fire_incomplete_fund(client: TestClient, db_session, seed_data):
    """Verifica la ejecución atómica de la estrategia FIRE con sincronización del Fondo de Emergencia."""
    from backend.domain.models import emergency_fund as ef_models

    ef = ef_models.EmergencyFund(
        target_amount=3000.0,
        current_balance=1000.0,
        target_months=3,
        is_completed=False,
    )
    db_session.add(ef)
    db_session.commit()

    payload = {
        "month_key": "2026-10",
        "strategy_type": "FIRE",
        "is_partial": False,
        "savings_allocations": [
            {"subcategory_id": seed_data["sub_emergencia_id"], "amount": 500.0}
        ],
        "wants_allocations": [],
    }

    response = client.post("/guidelines/apply-strategy", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert data["transactions_created"] == 1
    assert data["budgets_updated"] == 0
    assert data["emergency_fund_updated"] is True
    assert data["new_emergency_fund_balance"] == 1500.0


def test_api_apply_strategy_80_20(client: TestClient, db_session, seed_data):
    """Verifica la aplicación de la regla 80/20 con aporte a ahorro y transacción real en deseos (sin tocar presupuesto)."""
    from backend.domain.models import guidelines as guideline_models

    payload = {
        "month_key": "2026-10",
        "strategy_type": "HYBRID_80_20",
        "is_partial": True,
        "savings_allocations": [
            {"subcategory_id": seed_data["sub_emergencia_id"], "amount": 400.0}
        ],
        "wants_allocations": [
            {"subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 100.0}
        ],
    }

    response = client.post("/guidelines/apply-strategy", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert data["transactions_created"] == 2
    assert data["budgets_updated"] == 0

    # Verificar persistencia en AppliedGuidelineStrategy
    applied = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter(
            guideline_models.AppliedGuidelineStrategy.month == "2026-10",
            guideline_models.AppliedGuidelineStrategy.scenario_type == "NEEDS_SURPLUS",
        )
        .first()
    )
    assert applied is not None
    assert applied.is_partial is True
    assert applied.allocated_amount == 500.0

    # Verificar que /guidelines/monthly reconoce la estrategia aplicada y suprime las tarjetas interactivas
    m_req = {
        "month_key": "2026-10",
        "month_name": "Octubre",
        "real_income": 2000.0,
        "budget_income": 2000.0,
        "real_needs": 500.0,
        "real_wants": 300.0,
        "real_savings": 400.0,
    }
    m_res = client.post("/guidelines/monthly", json=m_req)
    assert m_res.status_code == 200
    m_data = m_res.json()
    surplus_items = [g for g in m_data["guidelines"] if g["scenario_type"] == "NEEDS_SURPLUS"]
    assert len(surplus_items) == 1
    assert "Colchón Prudencial Activo" in surplus_items[0]["title"]
    assert len(surplus_items[0]["strategies"]) == 0


def test_api_sweep_month_surplus(client: TestClient, db_session, seed_data):
    """Verifica que el barrido de fin de mes cree la transacción y actualice el saldo del fondo."""
    from backend.domain.models import emergency_fund as ef_models

    ef = ef_models.EmergencyFund(
        target_amount=2000.0,
        current_balance=1800.0,
        target_months=2,
        is_completed=False,
    )
    db_session.add(ef)
    db_session.commit()

    payload = {
        "month_key": "2026-10",
        "amount": 250.0,
        "target_subcategory_id": seed_data["sub_emergencia_id"],
    }

    response = client.post("/guidelines/sweep", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert data["amount_swept"] == 250.0
    assert data["emergency_fund_updated"] is True
    assert data["new_emergency_fund_balance"] == 2050.0


def test_api_compensate_wants_deficit_next_month(client: TestClient, db_session, seed_data):
    """Verifica que el ajuste compensatorio por exceso en deseos reduzca el presupuesto del mes siguiente."""
    from backend.domain.models import budgets as pres_models

    base_budget = pres_models.MonthlyBudget(
        month="BASE",
        subcategory_id=seed_data["sub_ocio_id"],
        amount=400.0,
    )
    db_session.add(base_budget)
    db_session.commit()

    payload = {
        "month_key": "2026-10",
        "action_type": "WANTS_COMPENSATION_NEXT_MONTH",
        "amount": 150.0,
        "target_subcategory_id": seed_data["sub_ocio_id"],
    }

    response = client.post("/guidelines/compensate-deficit", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert data["target_month"] == "2026-11"
    assert data["budgets_updated"] == 1
    assert data["new_budget_amount"] == 250.0

    # Comprobar persistencia en base de datos
    saved_budget = (
        db_session.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.month == "2026-11",
            pres_models.MonthlyBudget.subcategory_id == seed_data["sub_ocio_id"],
        )
        .first()
    )
    assert saved_budget is not None
    assert saved_budget.amount == 250.0


def test_api_compensate_needs_absorption_current_month(client: TestClient, db_session, seed_data):
    """Verifica la amortiguación de un déficit de necesidades desde el presupuesto de deseos del mes en curso."""
    from backend.domain.models import budgets as pres_models

    curr_budget = pres_models.MonthlyBudget(
        month="2026-10",
        subcategory_id=seed_data["sub_ocio_id"],
        amount=300.0,
    )
    db_session.add(curr_budget)
    db_session.commit()

    payload = {
        "month_key": "2026-10",
        "action_type": "NEEDS_ABSORPTION_CURRENT_WANTS",
        "amount": 100.0,
        "target_subcategory_id": seed_data["sub_ocio_id"],
    }

    response = client.post("/guidelines/compensate-deficit", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert data["target_month"] == "2026-10"
    assert data["budgets_updated"] == 1
    assert data["new_budget_amount"] == 200.0


def test_api_compensate_freeze_wants(client: TestClient, db_session, seed_data):
    """Verifica que la congelación de deseos ante caída de ingresos fije las partidas de ocio a 0.00 €."""
    from backend.domain.models import budgets as pres_models

    curr_budget = pres_models.MonthlyBudget(
        month="2026-10",
        subcategory_id=seed_data["sub_ocio_id"],
        amount=350.0,
    )
    db_session.add(curr_budget)
    db_session.commit()

    payload = {
        "month_key": "2026-10",
        "action_type": "FREEZE_WANTS",
        "target_subcategory_ids": [seed_data["sub_ocio_id"]],
    }

    response = client.post("/guidelines/compensate-deficit", json=payload)
    assert response.status_code == 200
    data = response.json()

    assert data["success"] is True
    assert data["target_month"] == "2026-10"
    assert data["budgets_updated"] == 1
    assert data["new_budget_amount"] == 0.0


def test_api_revert_strategy(client: TestClient, db_session, seed_data):
    """Verifica que el endpoint /revert-strategy elimine transacciones vinculadas y desaplique la estrategia."""
    from backend.domain.models import guidelines as guideline_models, transactions as tx_models, emergency_fund as ef_models

    fund = ef_models.EmergencyFund(current_balance=500.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # 1. Aplicar estrategia híbrida
    payload_apply = {
        "month_key": "2026-10",
        "strategy_type": "HYBRID_80_20",
        "is_partial": False,
        "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 400.0}],
        "wants_allocations": [{"subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 100.0}],
    }
    res_apply = client.post("/guidelines/apply-strategy", json=payload_apply)
    assert res_apply.status_code == 200
    assert fund.current_balance == 900.0

    # Comprobar que las transacciones tienen applied_strategy_id asignado
    txs = db_session.query(tx_models.Transaction).all()
    assert len(txs) == 2
    strat_id = txs[0].applied_strategy_id
    assert strat_id is not None
    assert txs[1].applied_strategy_id == strat_id

    # 2. Revertir la estrategia
    res_revert = client.post("/guidelines/revert-strategy", json={"month_key": "2026-10", "scenario_type": "NEEDS_SURPLUS"})
    assert res_revert.status_code == 200
    rev_data = res_revert.json()
    assert rev_data["success"] is True
    assert rev_data["transactions_reverted"] == 2
    assert rev_data["emergency_fund_reverted"] == 400.0

    # 3. Validar estado en base de datos
    db_session.refresh(fund)
    assert fund.current_balance == 500.0
    assert db_session.query(tx_models.Transaction).count() == 0
    assert db_session.query(guideline_models.AppliedGuidelineStrategy).count() == 0


def test_cascade_revert_on_single_transaction_deletion(client: TestClient, db_session, seed_data):
    """Verifica que al eliminar una transacción vinculada a una estrategia desde /transactions, se revierta todo el lote en cascada."""
    from backend.domain.models import guidelines as guideline_models, transactions as tx_models, emergency_fund as ef_models

    fund = ef_models.EmergencyFund(current_balance=200.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # 1. Aplicar estrategia híbrida
    payload_apply = {
        "month_key": "2026-10",
        "strategy_type": "HYBRID_80_20",
        "is_partial": False,
        "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 400.0}],
        "wants_allocations": [{"subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 100.0}],
    }
    res_apply = client.post("/guidelines/apply-strategy", json=payload_apply)
    assert res_apply.status_code == 200
    assert fund.current_balance == 600.0

    # Localizar la transacción de Deseos
    wants_tx = (
        db_session.query(tx_models.Transaction)
        .filter(tx_models.Transaction.subcategory_id == seed_data["sub_hucha_ocio_id"])
        .first()
    )
    assert wants_tx is not None

    # 2. Eliminar la transacción de Deseos directamente por su ID
    res_del = client.delete(f"/transactions/{wants_tx.id}")
    assert res_del.status_code == 200

    # 3. Validar que la transacción de ahorro también se eliminó en cascada y se restó el saldo del fondo
    db_session.refresh(fund)
    assert fund.current_balance == 200.0
    assert db_session.query(tx_models.Transaction).count() == 0
    assert db_session.query(guideline_models.AppliedGuidelineStrategy).count() == 0


def test_api_sweep_month_surplus_inherit_strategy(client: TestClient, db_session, seed_data):
    """Verifica que el barrido con modo INHERIT_STRATEGY distribuya proporcionalmente el remanente."""
    from backend.domain.models import emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    fund = ef_models.EmergencyFund(current_balance=500.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # 1. Aplicar estrategia 80/20 con colchón (250 € aplicados, 250 € colchón)
    payload_apply = {
        "month_key": "2026-11",
        "strategy_type": "HYBRID_80_20",
        "is_partial": True,
        "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 200.0}],
        "wants_allocations": [{"subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 50.0}],
    }
    res_apply = client.post("/guidelines/apply-strategy", json=payload_apply)
    assert res_apply.status_code == 200
    assert fund.current_balance == 700.0

    # 2. Ejecutar barrido inteligente heredando la estrategia para un remanente de 100 €
    payload_sweep = {
        "month_key": "2026-11",
        "amount": 100.0,
        "mode": "INHERIT_STRATEGY",
    }
    res_sweep = client.post("/guidelines/sweep", json=payload_sweep)
    assert res_sweep.status_code == 200
    data_sweep = res_sweep.json()
    assert data_sweep["success"] is True
    assert data_sweep["mode_applied"] == "INHERIT_STRATEGY"
    assert data_sweep["amount_swept"] == 100.0
    assert data_sweep["transactions_created"] == 2

    # El fondo de emergencia debe haber recibido el 80% (80 €) de los 100 €
    db_session.refresh(fund)
    assert fund.current_balance == 780.0

    # Comprobar que la estrategia aplicada se actualizó (cushion reducido)
    strat = db_session.query(guideline_models.AppliedGuidelineStrategy).filter_by(month="2026-11").first()
    assert strat is not None
    assert strat.cushion_amount == 150.0  # 250 - 100 = 150


def test_api_apply_and_revert_extraordinary_income_strategy(client: TestClient, db_session, seed_data):
    """Verifica el ciclo de vida completo de la estrategia de ingreso extraordinario (aplicación, informe y reversión)."""
    from backend.domain.models import emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    fund = ef_models.EmergencyFund(current_balance=100.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # 1. Aplicar estrategia de ingreso extraordinario (400 € a fondo de emergencia, 100 € a ocio)
    payload_apply = {
        "month_key": "2026-12",
        "strategy_type": "EXTRAORDINARY_INCOME",
        "is_partial": False,
        "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 400.0}],
        "wants_allocations": [{"subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 100.0}],
    }
    res_apply = client.post("/guidelines/apply-strategy", json=payload_apply)
    assert res_apply.status_code == 200
    data_apply = res_apply.json()
    assert data_apply["success"] is True
    assert data_apply["transactions_created"] == 2
    assert data_apply["emergency_fund_updated"] is True
    assert data_apply["new_emergency_fund_balance"] == 500.0

    # Verificar AppliedGuidelineStrategy con scenario_type == "EXTRAORDINARY_INCOME"
    strat = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-12", scenario_type="EXTRAORDINARY_INCOME")
        .first()
    )
    assert strat is not None
    assert strat.strategy_type == "EXTRAORDINARY_INCOME"
    assert strat.allocated_amount == 500.0

    # Verificar transacciones vinculadas y descripciones
    txs = db_session.query(tx_models.Transaction).filter_by(applied_strategy_id=strat.id).all()
    assert len(txs) == 2
    assert any("[Pauta EXTRAORDINARY_INCOME] Bonus Extraordinario" in t.description for t in txs)
    assert any("[Pauta EXTRAORDINARY_INCOME] Bonus Extraordinario a Deseos" in t.description for t in txs)

    # 2. Consultar pautas mensuales y verificar que muestra el estado asignado
    req_monthly = {
        "month_key": "2026-12",
        "month_name": "Diciembre",
        "real_income": 2500.0,
        "budget_income": 2000.0,
        "real_needs": 1000.0,
        "real_wants": 600.0,
        "real_savings": 900.0,
        "safety_status": {
            "current_balance": 500.0,
            "target_amount": 1500.0,
            "coverage_months": 1.0,
            "is_emergency_fund_completed": False,
        },
    }
    res_monthly = client.post("/guidelines/monthly", json=req_monthly)
    assert res_monthly.status_code == 200
    data_monthly = res_monthly.json()
    bonus_guidelines = [g for g in data_monthly["guidelines"] if g["scenario_type"] == "EXTRAORDINARY_INCOME"]
    assert len(bonus_guidelines) == 1
    assert "Ingreso Extraordinario Asignado" in bonus_guidelines[0]["title"]
    assert len(bonus_guidelines[0]["strategies"]) == 0

    # 3. Revertir la estrategia atómicamente
    payload_revert = {
        "month_key": "2026-12",
        "scenario_type": "EXTRAORDINARY_INCOME",
    }
    res_revert = client.post("/guidelines/revert-strategy", json=payload_revert)
    assert res_revert.status_code == 200
    data_revert = res_revert.json()
    assert data_revert["success"] is True
    assert data_revert["transactions_reverted"] == 2
    assert data_revert["emergency_fund_reverted"] == 400.0

    # Verificar que el fondo de emergencia se restauró y la estrategia y transacciones se borraron
    db_session.refresh(fund)
    assert fund.current_balance == 100.0
    assert db_session.query(tx_models.Transaction).filter_by(applied_strategy_id=strat.id).count() == 0
    assert (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-12", scenario_type="EXTRAORDINARY_INCOME")
        .count()
        == 0
    )


def test_cascade_revert_on_bonus_transaction_deletion(client: TestClient, db_session, seed_data):
    """Verifica que la eliminación individual de una transacción de bonus revierta en cascada toda la estrategia."""
    from backend.domain.models import emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    fund = ef_models.EmergencyFund(current_balance=200.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # 1. Aplicar estrategia de bonus
    payload_apply = {
        "month_key": "2026-12",
        "strategy_type": "EXTRAORDINARY_INCOME",
        "is_partial": False,
        "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 300.0}],
        "wants_allocations": [{"subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 100.0}],
    }
    res = client.post("/guidelines/apply-strategy", json=payload_apply)
    assert res.status_code == 200
    assert fund.current_balance == 500.0

    # 2. Localizar una de las transacciones creadas (por ejemplo la de ocio) y borrarla mediante endpoint DELETE
    strat = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-12", scenario_type="EXTRAORDINARY_INCOME")
        .first()
    )
    assert strat is not None
    tx_wants = (
        db_session.query(tx_models.Transaction)
        .filter_by(applied_strategy_id=strat.id, subcategory_id=seed_data["sub_hucha_ocio_id"])
        .first()
    )
    assert tx_wants is not None

    res_del = client.delete(f"/transactions/{tx_wants.id}")
    assert res_del.status_code == 200

    # 3. Validar reversión en cascada: fondo restaurado a 200, transacciones y estrategia borradas
    db_session.refresh(fund)
    assert fund.current_balance == 200.0
    assert db_session.query(tx_models.Transaction).filter_by(applied_strategy_id=strat.id).count() == 0
    assert (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-12", scenario_type="EXTRAORDINARY_INCOME")
        .count()
        == 0
    )


def test_api_sweep_standalone_and_revert(client: TestClient, db_session, seed_data):
    """Verifica que el barrido tradicional cree MONTH_END_SWEEP y pueda revertirse atómicamente."""
    from backend.domain.models import emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    fund = ef_models.EmergencyFund(current_balance=1200.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # 1. Ejecutar barrido standalone de 400 € al Fondo de Emergencia
    res_sweep = client.post(
        "/guidelines/sweep",
        json={
            "month_key": "2026-11",
            "amount": 400.0,
            "target_subcategory_id": seed_data["sub_emergencia_id"],
            "mode": "DEFAULT_SAVINGS",
        },
    )
    assert res_sweep.status_code == 200
    data_sweep = res_sweep.json()
    assert data_sweep["success"] is True
    assert data_sweep["emergency_fund_updated"] is True
    assert data_sweep["new_emergency_fund_balance"] == 1600.0

    sweep_entry = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-11", scenario_type="MONTH_END_SWEEP")
        .first()
    )
    assert sweep_entry is not None
    assert sweep_entry.allocated_amount == 400.0
    sweep_txs = db_session.query(tx_models.Transaction).filter_by(applied_strategy_id=sweep_entry.id).all()
    assert len(sweep_txs) == 1
    assert sweep_txs[0].description == "[Pauta] Barrido Cierre de Mes"

    # 2. Verificar que /guidelines/monthly incluye MONTH_END_SWEEP en applied_strategies con nombres enriquecidos
    res_monthly = client.post(
        "/guidelines/monthly",
        json={
            "month_key": "2026-11",
            "month_name": "Noviembre",
            "real_income": 2000.0,
            "budget_income": 2000.0,
            "real_needs": 700.0,
            "real_wants": 400.0,
            "real_savings": 900.0,
        },
    )
    assert res_monthly.status_code == 200
    monthly_data = res_monthly.json()
    assert "MONTH_END_SWEEP" in (monthly_data.get("applied_strategies") or {})
    assert monthly_data["applied_strategies"]["MONTH_END_SWEEP"]["allocated_amount"] == 400.0
    assert monthly_data["applied_strategies"]["MONTH_END_SWEEP"]["split_config"]["savings"][0]["name"] == "Fondo de emergencia"
    # La propiedad singular legacy no se contamina con MONTH_END_SWEEP
    assert monthly_data.get("applied_strategy") is None

    # 3. Revertir exclusivamente MONTH_END_SWEEP
    res_rev = client.post(
        "/guidelines/revert-strategy",
        json={"month_key": "2026-11", "scenario_type": "MONTH_END_SWEEP"},
    )
    assert res_rev.status_code == 200
    rev_data = res_rev.json()
    assert rev_data["success"] is True
    assert rev_data["transactions_reverted"] == 1
    assert rev_data["emergency_fund_reverted"] == 400.0

    db_session.refresh(fund)
    assert fund.current_balance == 1200.0
    assert fund.is_completed is False
    assert db_session.query(tx_models.Transaction).count() == 0
    assert db_session.query(guideline_models.AppliedGuidelineStrategy).count() == 0


def test_api_sweep_inherit_cushion_and_revert_preserves_initial_strategy(client: TestClient, db_session, seed_data):
    """Verifica que revertir un barrido post-colchón restaure el colchón y preserve intacta la estrategia inicial."""
    from backend.domain.models import emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    fund = ef_models.EmergencyFund(current_balance=500.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # 1. Aplicar 80/20 con colchón (250 € aplicados, 250 € colchón)
    res_apply = client.post(
        "/guidelines/apply-strategy",
        json={
            "month_key": "2026-11",
            "strategy_type": "HYBRID_80_20",
            "is_partial": True,
            "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 200.0}],
            "wants_allocations": [{"subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 50.0}],
        },
    )
    assert res_apply.status_code == 200
    assert fund.current_balance == 700.0

    # 2. Barrer el colchón completo (250 €) heredando la estrategia
    res_sweep = client.post(
        "/guidelines/sweep",
        json={"month_key": "2026-11", "amount": 250.0, "mode": "INHERIT_STRATEGY"},
    )
    assert res_sweep.status_code == 200
    db_session.refresh(fund)
    assert fund.current_balance == 900.0  # 700 + 200 (80% de 250)

    needs_strat = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-11", scenario_type="NEEDS_SURPLUS")
        .first()
    )
    sweep_strat = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-11", scenario_type="MONTH_END_SWEEP")
        .first()
    )
    assert needs_strat is not None and sweep_strat is not None
    assert needs_strat.cushion_amount == 0.0
    assert needs_strat.is_partial is False
    assert needs_strat.allocated_amount == 500.0
    assert sweep_strat.allocated_amount == 250.0

    # 3. Deshacer únicamente el Barrido
    res_rev = client.post(
        "/guidelines/revert-strategy",
        json={"month_key": "2026-11", "scenario_type": "MONTH_END_SWEEP"},
    )
    assert res_rev.status_code == 200
    rev_data = res_rev.json()
    assert rev_data["success"] is True
    assert rev_data["transactions_reverted"] == 2
    assert rev_data["emergency_fund_reverted"] == 200.0

    db_session.refresh(fund)
    db_session.refresh(needs_strat)
    assert fund.current_balance == 700.0  # Se mantiene la aportación inicial de 200 €
    assert needs_strat.allocated_amount == 250.0
    assert needs_strat.cushion_amount == 250.0
    assert bool(needs_strat.is_partial) is True
    assert (
        db_session.query(tx_models.Transaction).filter_by(applied_strategy_id=needs_strat.id).count() == 2
    )
    assert (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-11", scenario_type="MONTH_END_SWEEP")
        .count()
        == 0
    )


def test_api_multiple_sweeps_consolidated_and_cascade_delete_restores_cushion(client: TestClient, db_session, seed_data):
    """Verifica consolidación de múltiples barridos y restauración de colchón al borrar una tx desde historial."""
    from backend.domain.models import categories as cat_models, emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    sub_index = cat_models.Subcategory(name="Inversión Indexada", category_id=seed_data["cat_ahorro_id"])
    db_session.add(sub_index)
    fund = ef_models.EmergencyFund(current_balance=1000.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    # Aplicar FIRE parcial (200 € aplicados, 200 € colchón)
    client.post(
        "/guidelines/apply-strategy",
        json={
            "month_key": "2026-11",
            "strategy_type": "FIRE",
            "is_partial": True,
            "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 200.0}],
            "wants_allocations": [],
        },
    )

    # Primer barrido de 100 € y segundo barrido de 150 € en el mismo mes (Opción 2A consolidada)
    client.post(
        "/guidelines/sweep",
        json={
            "month_key": "2026-11",
            "amount": 100.0,
            "target_subcategory_id": sub_index.id,
            "mode": "DEFAULT_SAVINGS",
        },
    )
    client.post(
        "/guidelines/sweep",
        json={
            "month_key": "2026-11",
            "amount": 150.0,
            "target_subcategory_id": seed_data["sub_emergencia_id"],
            "mode": "DEFAULT_SAVINGS",
        },
    )

    sweeps = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-11", scenario_type="MONTH_END_SWEEP")
        .all()
    )
    assert len(sweeps) == 1
    assert sweeps[0].allocated_amount == 250.0

    needs_strat = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-11", scenario_type="NEEDS_SURPLUS")
        .first()
    )
    assert needs_strat.cushion_amount == 0.0
    assert needs_strat.allocated_amount == 400.0

    # Borrar una de las transacciones del barrido vía DELETE /transactions/{id}
    sweep_tx = db_session.query(tx_models.Transaction).filter_by(applied_strategy_id=sweeps[0].id).first()
    res_del = client.delete(f"/transactions/{sweep_tx.id}")
    assert res_del.status_code == 200

    db_session.refresh(fund)
    db_session.refresh(needs_strat)
    assert fund.current_balance == 1200.0  # 1000 + 200 inicial; los 150 del segundo barrido se revirtieron
    assert needs_strat.cushion_amount == 200.0
    assert needs_strat.allocated_amount == 200.0
    assert needs_strat.is_partial is True
    assert db_session.query(tx_models.Transaction).filter_by(applied_strategy_id=needs_strat.id).count() == 1


def test_api_sweep_does_not_hijack_extraordinary_income_and_legacy_revert(client: TestClient, db_session, seed_data):
    """Verifica que un barrido en mes con Bonus no altere EXTRAORDINARY_INCOME y que barridos legacy sean revertibles."""
    import datetime
    from backend.domain.models import emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    fund = ef_models.EmergencyFund(current_balance=500.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    client.post(
        "/guidelines/apply-strategy",
        json={
            "month_key": "2026-10",
            "strategy_type": "EXTRAORDINARY_INCOME",
            "is_partial": False,
            "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 400.0}],
            "wants_allocations": [],
        },
    )
    client.post(
        "/guidelines/sweep",
        json={
            "month_key": "2026-10",
            "amount": 150.0,
            "target_subcategory_id": seed_data["sub_emergencia_id"],
            "mode": "DEFAULT_SAVINGS",
        },
    )

    bonus_strat = (
        db_session.query(guideline_models.AppliedGuidelineStrategy)
        .filter_by(month="2026-10", scenario_type="EXTRAORDINARY_INCOME")
        .first()
    )
    assert bonus_strat.allocated_amount == 400.0  # Intacto, no contaminado por el barrido

    # Caso legacy sin applied_strategy_id en otro mes
    legacy_tx = tx_models.Transaction(
        date=datetime.date(2026, 9, 28),
        subcategory_id=seed_data["sub_emergencia_id"],
        amount=80.0,
        description="[Pauta] Barrido Cierre de Mes",
        applied_strategy_id=None,
    )
    db_session.add(legacy_tx)
    fund.current_balance = 1130.0  # +80
    db_session.commit()

    res_m = client.post(
        "/guidelines/monthly",
        json={
            "month_key": "2026-09",
            "month_name": "Septiembre",
            "real_income": 2000.0,
            "budget_income": 2000.0,
            "real_needs": 1000.0,
            "real_wants": 600.0,
            "real_savings": 400.0,
        },
    )
    assert "MONTH_END_SWEEP" in res_m.json()["applied_strategies"]

    res_rev_legacy = client.post(
        "/guidelines/revert-strategy",
        json={"month_key": "2026-09", "scenario_type": "MONTH_END_SWEEP"},
    )
    assert res_rev_legacy.status_code == 200
    assert res_rev_legacy.json()["success"] is True
    assert res_rev_legacy.json()["transactions_reverted"] == 1
    assert res_rev_legacy.json()["emergency_fund_reverted"] == 80.0
    db_session.refresh(fund)
    assert fund.current_balance == 1050.0


def test_api_apply_strategy_rejects_ephemeral_wants_consumables(client: TestClient, db_session, seed_data):
    """Verifica que /guidelines/apply-strategy rechace con HTTP 400 destinos de Deseos efímeros no hucha."""
    from backend.domain.models import emergency_fund as ef_models, guidelines as guideline_models, transactions as tx_models

    fund = ef_models.EmergencyFund(current_balance=500.0, target_months=3, target_amount=1500.0, is_completed=False)
    db_session.add(fund)
    db_session.commit()

    res = client.post(
        "/guidelines/apply-strategy",
        json={
            "month_key": "2026-11",
            "strategy_type": "HYBRID_80_20",
            "is_partial": False,
            "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 200.0}],
            "wants_allocations": [{"subcategory_id": seed_data["sub_ocio_id"], "amount": 50.0}],
        },
    )
    assert res.status_code == 400
    assert "Hucha" in res.json()["detail"]

    db_session.refresh(fund)
    assert fund.current_balance == 500.0
    assert db_session.query(tx_models.Transaction).count() == 0
    assert db_session.query(guideline_models.AppliedGuidelineStrategy).count() == 0





