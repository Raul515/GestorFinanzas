"""
Pruebas unitarias de Fase 1 (Spec 018):
Ciclo real de Presupuesto BASE (Día 1), prioridad absoluta de Presupuestos Personalizados (incluidos 0,00 €),
convivencia con Transacciones (Presupuesto + Tx = Real), propagación incremental (diff) a mitad de mes,
sincronización híbrida de MonthlyBudget en Fondo de Emergencia y compensación RF-9 segura.
"""

import datetime
from unittest.mock import patch

import pytest
from sqlalchemy.orm import Session

from backend.database.componentes.sqlite_crud import SQLiteRepository
from backend.domain.models import (
    budgets as pres_models,
    emergency_fund as ef_models,
    transactions as tx_models,
)
from backend.domain.schemas import (
    guidelines as g_schemas,
    transactions as tx_schemas,
)
from backend.services.financial_calculator import calculate_category_totals
from backend.services.guidelines_application_service import (
    compensate_guideline_deficit,
    delete_monthly_target_adjustment,
    get_monthly_guidelines_report,
    get_monthly_target_adjustments,
)
from backend.services.guidelines_service import evaluate_monthly_guidelines
from backend.services.mobile.summary_service import get_mobile_monthly_summary
from backend.services.safety_guard import (
    ensure_current_month_initialized,
    get_effective_monthly_budgets,
)


def test_day1_materialization_idempotent_and_preserves_future_and_past(db_session: Session, seed_data: dict[str, int]):
    """Casos 1, 2 y 6: BASE no se carga en meses futuros ni pasados; solo materializa el Día 1 real de forma idempotente."""
    repo = SQLiteRepository(db_session)
    # Noviembre (pasado) con presupuesto personalizado propio
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_salario_id"], "amount": 2000.0},
            {"month": "2026-11", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 650.0},
        ]
    )

    # En Diciembre (2026-12-01), consultar Octubre (pasado vacío) y Enero 2027 (futuro) devuelve vacío
    with patch("backend.services.safety_guard.datetime") as mock_dt:
        mock_dt.date.today.return_value = datetime.date(2026, 12, 1)
        mock_dt.datetime = datetime.datetime

        assert get_effective_monthly_budgets(db_session, "2026-10", target_date=datetime.date(2026, 12, 1)) == []
        assert get_effective_monthly_budgets(db_session, "2027-01", target_date=datetime.date(2026, 12, 1)) == []

        nov_rows = get_effective_monthly_budgets(db_session, "2026-11", target_date=datetime.date(2026, 12, 1))
        assert {r.subcategory_id: r.amount for r in nov_rows} == {seed_data["sub_alquiler_id"]: 650.0}

        # Consultar el mes actual (2026-12) materializa BASE en Día 1
        dec_rows = get_effective_monthly_budgets(db_session, "2026-12", target_date=datetime.date(2026, 12, 1))
        assert {r.subcategory_id: r.amount for r in dec_rows} == {
            seed_data["sub_alquiler_id"]: 700.0,
            seed_data["sub_salario_id"]: 2000.0,
        }

        # Si el usuario pone a 0 € una partida en 2026-12, Día 1 NO vuelve a reescribirla
        repo.save_budgets_bulk([{"month": "2026-12", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 0.0}])
        assert ensure_current_month_initialized(db_session, target_date=datetime.date(2026, 12, 2)) is False
        dec_after = get_effective_monthly_budgets(db_session, "2026-12", target_date=datetime.date(2026, 12, 2))
        assert {r.subcategory_id: r.amount for r in dec_after}[seed_data["sub_alquiler_id"]] == 0.0


def test_preexisting_transaction_adds_on_top_of_base_day1(db_session: Session, seed_data: dict[str, int]):
    """Caso 3: Una transacción previa en Real no impide la materialización BASE en Presupuesto; Real = Presupuesto + Tx."""
    repo = SQLiteRepository(db_session)
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 50.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_salario_id"], "amount": 2000.0},
        ]
    )
    # Transacción ya anotada en 2027-01 antes o el Día 1
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2027, 1, 1),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=10.0,
            description="Matrícula gimnasio",
        )
    )

    jan_budgets = get_effective_monthly_budgets(db_session, "2027-01", target_date=datetime.date(2027, 1, 1))
    jan_map = {b.subcategory_id: b.amount for b in jan_budgets}
    assert jan_map[seed_data["sub_ocio_id"]] == 50.0

    totals = calculate_category_totals(
        [{"id": c.id, "nombre": c.name, "tipo": c.type} for c in repo.get_categories()],
        [{"id": s.id, "nombre": s.name, "categoria_id": s.category_id} for s in repo.get_subcategories()],
        [{"subcategoria_id": b.subcategory_id, "cantidad": b.amount} for b in jan_budgets],
        [{"subcategoria_id": t.subcategory_id, "cantidad": t.amount} for t in repo.get_transactions("2027-01")],
        "Ingresos Netos",
        "Necesidades Básicas",
        "Deseos",
        "Ahorro e Inversión",
    )
    ocio_detail = totals["Deseos"]["subcategorias_detalle"][seed_data["sub_ocio_id"]]
    assert ocio_detail["presupuesto"] == 50.0
    assert ocio_detail["real"] == 60.0


def test_custom_full_zero_values_override_base_on_day1_and_midmonth(db_session: Session, seed_data: dict[str, int]):
    """Caso 4A y 4B: Presupuesto Personalizado completo respeta los 0,00 € frente a BASE y no toca transacciones reales."""
    repo = SQLiteRepository(db_session)
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 100.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_salario_id"], "amount": 2000.0},
        ]
    )

    # 4B: Guardar personalizado en Diciembre para Enero futuro poniendo Alquiler y Ocio a 0,00 €
    repo.save_budgets_bulk(
        [
            {"month": "2027-01", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 0.0},
            {"month": "2027-01", "subcategory_id": seed_data["sub_ocio_id"], "amount": 0.0},
            {"month": "2027-01", "subcategory_id": seed_data["sub_salario_id"], "amount": 1800.0},
        ],
        mark_custom_full=True,
        target_date=datetime.date(2026, 12, 10),
    )

    # Al llegar el 1 de Enero, los 0,00 € del personalizado prevalecen intactos
    jan_budgets = get_effective_monthly_budgets(db_session, "2027-01", target_date=datetime.date(2027, 1, 1))
    jan_map = {b.subcategory_id: b.amount for b in jan_budgets}
    assert jan_map[seed_data["sub_alquiler_id"]] == 0.0
    assert jan_map[seed_data["sub_ocio_id"]] == 0.0
    assert jan_map[seed_data["sub_salario_id"]] == 1800.0

    # 4A: En Diciembre, Día 1 copia BASE (Ocio = 100 €) y usuario mete Tx = 10 € -> midmonth cambia Ocio a 30 €
    get_effective_monthly_budgets(db_session, "2026-12", target_date=datetime.date(2026, 12, 1))
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 12, 5),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=10.0,
            description="Entrada cine",
        )
    )
    repo.save_budgets_bulk(
        [
            {"month": "2026-12", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "2026-12", "subcategory_id": seed_data["sub_ocio_id"], "amount": 30.0},
            {"month": "2026-12", "subcategory_id": seed_data["sub_salario_id"], "amount": 2000.0},
        ],
        mark_custom_full=True,
        target_date=datetime.date(2026, 12, 15),
    )
    dec_budgets = get_effective_monthly_budgets(db_session, "2026-12", target_date=datetime.date(2026, 12, 15))
    dec_txs = repo.get_transactions("2026-12")
    assert {b.subcategory_id: b.amount for b in dec_budgets}[seed_data["sub_ocio_id"]] == 30.0
    assert sum(t.amount for t in dec_txs if t.subcategory_id == seed_data["sub_ocio_id"]) == 10.0


def test_base_midmonth_diff_propagation_respects_custom_items_and_past(db_session: Session, seed_data: dict[str, int]):
    """Caso 8: Modificar BASE a mitad de mes propaga solo las partidas modificadas sin pisar otras partidas personalizadas."""
    repo = SQLiteRepository(db_session)
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 0.0},
            {"month": "2026-11", "subcategory_id": seed_data["sub_ocio_id"], "amount": 90.0},
            {"month": "2026-12", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 850.0},
            {"month": "2026-12", "subcategory_id": seed_data["sub_ocio_id"], "amount": 0.0},
        ],
        target_date=datetime.date(2026, 12, 1),
    )

    # A mitad de Diciembre añado Ocio = 40 € en BASE con propagate_base_diff_to_current=True
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 40.0},
        ],
        propagate_base_diff_to_current=True,
        target_date=datetime.date(2026, 12, 15),
    )

    dec_map = {
        b.subcategory_id: b.amount
        for b in db_session.query(pres_models.MonthlyBudget).filter_by(month="2026-12").all()
    }
    nov_map = {
        b.subcategory_id: b.amount
        for b in db_session.query(pres_models.MonthlyBudget).filter_by(month="2026-11").all()
    }
    assert dec_map[seed_data["sub_ocio_id"]] == 40.0
    assert dec_map[seed_data["sub_alquiler_id"]] == 850.0  # Personalizado intacto!
    assert nov_map[seed_data["sub_ocio_id"]] == 90.0  # Pasado intacto!


def test_rf9_partial_cut_preserved_by_day1_and_validates_zero_budget(db_session: Session, seed_data: dict[str, int]):
    """Caso 5: Recorte parcial RF-9 se respeta el Día 1 y rechaza subcategorías con 0 € o saldo insuficiente."""
    repo = SQLiteRepository(db_session)
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_salario_id"], "amount": 2000.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 100.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 0.0},
        ]
    )

    # Reporte de exceso Deseos en 2026-12 (+40 €): solo Hucha de Ocio (>= 40) debe ser elegible; Ocio (0 €) NO.
    report = get_monthly_guidelines_report(
        db=db_session,
        month_key="2026-12",
        month_name="Diciembre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=700.0,
        real_wants=640.0,
        real_savings=400.0,
    )
    wants_item = next(i for i in report.guidelines if i.scenario_type.value == "WANTS_DEFICIT")
    eligible_ids = [e.subcategory_id for e in (wants_item.eligible_compensation_subcategories or [])]
    assert eligible_ids == [seed_data["sub_hucha_ocio_id"]]

    # Intentar recortar Ocio (0 €) debe fallar con ValueError
    with pytest.raises(ValueError, match="insuficiente"):
        compensate_guideline_deficit(
            db_session,
            g_schemas.CompensateDeficitRequest(
                month_key="2026-12",
                action_type=g_schemas.DeficitActionType.WANTS_COMPENSATION_NEXT_MONTH,
                amount=40.0,
                target_subcategory_id=seed_data["sub_ocio_id"],
            ),
        )

    # Recortar Hucha de Ocio (100 >= 40) funciona y Día 1 de 2027-01 respeta 60 € mientras carga el resto desde BASE
    res = compensate_guideline_deficit(
        db_session,
        g_schemas.CompensateDeficitRequest(
            month_key="2026-12",
            action_type=g_schemas.DeficitActionType.WANTS_COMPENSATION_NEXT_MONTH,
            amount=40.0,
            target_subcategory_id=seed_data["sub_hucha_ocio_id"],
        ),
    )
    assert res.new_budget_amount == 60.0

    jan_budgets = get_effective_monthly_budgets(db_session, "2027-01", target_date=datetime.date(2027, 1, 1))
    jan_map = {b.subcategory_id: b.amount for b in jan_budgets}
    assert jan_map[seed_data["sub_hucha_ocio_id"]] == 60.0
    assert jan_map[seed_data["sub_alquiler_id"]] == 700.0
    assert jan_map[seed_data["sub_salario_id"]] == 2000.0


def test_rf9_global_30_pct_cap_fallback_and_mobile_sync(db_session: Session, seed_data: dict[str, int]):
    """Caso 5 respaldo: Si ninguna subcategoría alcanza el exceso, recorta el Tope Global del 30% en M+1."""
    repo = SQLiteRepository(db_session)
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_salario_id"], "amount": 2000.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 0.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_hucha_ocio_id"], "amount": 15.0},
        ]
    )

    # Ninguna subcategoría alcanza 40 € -> eligible_compensation_subcategories == []
    rep_dec = get_monthly_guidelines_report(
        db=db_session,
        month_key="2026-12",
        month_name="Diciembre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1000.0,
        real_wants=640.0,
        real_savings=400.0,
    )
    w_item = next(i for i in rep_dec.guidelines if i.scenario_type.value == "WANTS_DEFICIT")
    assert w_item.eligible_compensation_subcategories == []

    # Ejecutar respaldo sobre Tope 30% en 2027-01 (-40 €)
    comp = compensate_guideline_deficit(
        db_session,
        g_schemas.CompensateDeficitRequest(
            month_key="2026-12",
            action_type=g_schemas.DeficitActionType.WANTS_TARGET_COMPENSATION_NEXT_MONTH,
            amount=40.0,
        ),
    )
    assert comp.target_adjusted is True
    assert comp.target_adjustment_amount == 40.0
    assert get_monthly_target_adjustments(db_session, "2027-01").wants_adjustment == 40.0

    # Evaluar Pautas en 2027-01 con ingreso = 2000 € (30% = 600 -> ajustado 560 €) y gasto = 580 € -> avisa +20 €
    rep_jan = get_monthly_guidelines_report(
        db=db_session,
        month_key="2027-01",
        month_name="Enero",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1000.0,
        real_wants=580.0,
        real_savings=400.0,
    )
    assert rep_jan.wants_target_adjustment == 40.0
    assert rep_jan.effective_target_wants == 560.0
    jan_excess = next(i for i in rep_jan.guidelines if i.scenario_type.value == "WANTS_DEFICIT")
    assert jan_excess.delta_amount == 20.0

    # Verificar calculate_category_totals y Mobile Summary coherentes (560 €)
    jan_budgets = get_effective_monthly_budgets(db_session, "2027-01", target_date=datetime.date(2027, 1, 1))
    totals = calculate_category_totals(
        [{"id": c.id, "nombre": c.name, "tipo": c.type} for c in repo.get_categories()],
        [{"id": s.id, "nombre": s.name, "categoria_id": s.category_id} for s in repo.get_subcategories()],
        [{"subcategoria_id": b.subcategory_id, "cantidad": b.amount} for b in jan_budgets],
        [],
        "Ingresos Netos",
        "Necesidades Básicas",
        "Deseos",
        "Ahorro e Inversión",
        wants_target_adjustment=40.0,
    )
    assert totals["Deseos"]["presupuesto"] == 560.0
    assert totals["Deseos"]["meta_base_30_pct"] == 600.0

    mobile_sum = get_mobile_monthly_summary(db_session, month_key="2027-01")
    wants_mob = next(c for c in mobile_sum.categories if c.rule_percentage == 30.0)
    assert wants_mob.budget == 560.0

    # Revertir ajuste compensatorio
    assert comp.adjustment_id is not None
    assert delete_monthly_target_adjustment(db_session, comp.adjustment_id) is True
    assert get_monthly_target_adjustments(db_session, "2027-01").wants_adjustment == 0.0


def test_emergency_fund_hybrid_budget_and_tx_sync(db_session: Session, seed_data: dict[str, int]):
    """Punto Técnico 2: Fondo de Emergencia sincroniza tanto MonthlyBudget (<= hoy) en Día 1 / edición como Transacciones."""
    repo = SQLiteRepository(db_session)
    ef = ef_models.EmergencyFund(current_balance=1000.0, target_months=3, target_amount=2100.0, is_completed=False)
    db_session.add(ef)
    db_session.commit()

    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_emergencia_id"], "amount": 200.0},
        ]
    )

    # Personalizar futuro 2027-01 en Diciembre con 250 € en Fondo de emergencia -> NO cambia el saldo en Diciembre
    repo.save_budgets_bulk(
        [
            {"month": "2027-01", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "2027-01", "subcategory_id": seed_data["sub_emergencia_id"], "amount": 250.0},
        ],
        mark_custom_full=True,
        target_date=datetime.date(2026, 12, 10),
    )
    db_session.refresh(ef)
    assert ef.current_balance == 1000.0

    # Llega el 1 de Enero real -> suma automáticamente los 250 € una sola vez -> 1250 €
    ensure_current_month_initialized(db_session, target_date=datetime.date(2027, 1, 1))
    db_session.refresh(ef)
    assert ef.current_balance == 1250.0

    # Idempotencia al día siguiente: no suma dos veces
    ensure_current_month_initialized(db_session, target_date=datetime.date(2027, 1, 2))
    db_session.refresh(ef)
    assert ef.current_balance == 1250.0

    # Modificar presupuesto del mes actual (250 -> 300) suma delta +50 -> 1300 €
    repo.save_budgets_bulk(
        [{"month": "2027-01", "subcategory_id": seed_data["sub_emergencia_id"], "amount": 300.0}],
        target_date=datetime.date(2027, 1, 5),
    )
    db_session.refresh(ef)
    assert ef.current_balance == 1300.0

    # Añadir transacción adicional de 150 € suma encima -> 1450 €
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2027, 1, 10),
            subcategory_id=seed_data["sub_emergencia_id"],
            amount=150.0,
            description="Extra ahorro",
        )
    )
    db_session.refresh(ef)
    assert ef.current_balance == 1450.0
