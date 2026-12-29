"""Pruebas unitarias del servicio SSOT de Compromisos Fijos y Onboarding (Spec 023 - Fase 1)."""

import datetime
import pytest
from sqlalchemy.orm import Session

from backend.domain.models import (
    budgets as pres_models,
    categories as cat_models,
    emergency_fund as ef_models,
    fixed_commitments as fc_models,
)
from backend.domain.schemas.fixed_commitments import (
    FixedCommitmentTemplateCreate,
    FixedCommitmentTemplateUpdate,
    OnboardingApplyRequest,
    OnboardingCommitmentInput,
)
from backend.domain.schemas.personal_funds import PersonalFundWithdrawRequest
from backend.services import fixed_commitment_service, personal_funds_service
from backend.services.guidelines_application_service import _decrement_budget_with_base_fallback
from backend.services.safety_guard import ensure_current_month_initialized


def test_legacy_migration_zero_deviation_and_idempotency(
    db_session: Session,
    seed_data: dict[str, int],
):
    """Migrar BASE y meses históricos legacy genera plantillas y fijos mensuales con 0,00 € de desviación."""
    db_session.add_all(
        [
            pres_models.MonthlyBudget(month="BASE", subcategory_id=seed_data["sub_salario_id"], amount=2200.0),
            pres_models.MonthlyBudget(month="BASE", subcategory_id=seed_data["sub_alquiler_id"], amount=750.0),
            pres_models.MonthlyBudget(month="2026-10", subcategory_id=seed_data["sub_salario_id"], amount=2100.0),
            pres_models.MonthlyBudget(month="2026-10", subcategory_id=seed_data["sub_alquiler_id"], amount=750.0),
        ]
    )
    db_session.commit()

    assert fixed_commitment_service.migrate_legacy_budgets_to_fixed_commitments(db_session) is True
    # Segunda ejecución debe ser no-op idempotente
    assert fixed_commitment_service.migrate_legacy_budgets_to_fixed_commitments(db_session) is False

    tpl_res = fixed_commitment_service.list_templates(db_session)
    assert len(tpl_res.items) == 2
    assert tpl_res.total_income == 2200.0
    assert tpl_res.total_needs == 750.0
    assert tpl_res.free_variable_margin == 1450.0

    oct_res = fixed_commitment_service.list_monthly_commitments(db_session, "2026-10")
    assert len(oct_res.items) == 2
    assert oct_res.total_income == 2100.0
    assert oct_res.total_needs == 750.0
    nom_oct = next(i for i in oct_res.items if i.subcategory_id == seed_data["sub_salario_id"])
    assert nom_oct.is_modified_from_template is True
    assert nom_oct.template_amount == 2200.0


def test_onboarding_status_and_atomic_apply_brand_new_db(
    db_session: Session,
    seed_data: dict[str, int],
):
    """En BD vacía el onboarding arranca pendiente y aplica ciclo día 25, múltiples fijos y FE sin doble suma."""
    ref_date = datetime.date(2026, 12, 10)
    st_before = fixed_commitment_service.get_onboarding_status(db_session, target_date=ref_date)
    assert st_before.is_onboarding_pending is True
    assert st_before.has_existing_data is False

    req = OnboardingApplyRequest(
        cycle_start_day=25,
        items=[
            OnboardingCommitmentInput(
                name="Nómina Empresa",
                subcategory_id=seed_data["sub_salario_id"],
                amount=2000.0,
                charge_day=25,
            ),
            OnboardingCommitmentInput(
                name="Alquiler piso",
                subcategory_id=seed_data["sub_alquiler_id"],
                amount=650.0,
                charge_day=1,
            ),
            OnboardingCommitmentInput(
                name="Fibra Digi",
                subcategory_id=seed_data["sub_alquiler_id"],
                amount=25.0,
                charge_day=5,
            ),
            OnboardingCommitmentInput(
                name="Netflix",
                subcategory_id=seed_data["sub_ocio_id"],
                amount=12.99,
                charge_day=14,
            ),
            OnboardingCommitmentInput(
                name="Aportación Fondo Emergencia",
                subcategory_id=seed_data["sub_emergencia_id"],
                amount=200.0,
                charge_day=26,
            ),
        ],
        emergency_fund_balance=1200.0,
        emergency_fund_target_months=4,
        apply_to_current_cycle=True,
    )
    res = fixed_commitment_service.apply_onboarding_setup(db_session, req, target_date=ref_date)
    assert res.success is True
    assert res.status.is_onboarding_pending is False
    assert res.status.cycle_start_day == 25
    assert res.status.current_month_key == "2026-12"
    assert res.status.current_cycle_start == "2026-11-25"
    assert res.status.current_cycle_end == "2026-12-24"

    # El saldo del FE debe coincidir exactamente con 1200.0 € (sin sumar doblemente los 200 € del mes)
    ef = db_session.query(ef_models.EmergencyFund).first()
    assert ef is not None
    assert ef.current_balance == 1200.0
    assert ef.target_months == 4
    assert ef.target_amount == 2700.0  # 4 * (650 + 25)

    # MonthlyBudget de BASE y 2026-12 deben reflejar la suma agrupada (650 + 25 = 675 €)
    b_alq = (
        db_session.query(pres_models.MonthlyBudget)
        .filter(
            pres_models.MonthlyBudget.month == "2026-12",
            pres_models.MonthlyBudget.subcategory_id == seed_data["sub_alquiler_id"],
        )
        .first()
    )
    assert b_alq is not None
    assert b_alq.amount == 675.0

    # Fechas due_date resueltas dentro del ciclo 25/11/2026 - 24/12/2026
    monthly = fixed_commitment_service.list_monthly_commitments(db_session, "2026-12", target_date=ref_date)
    by_name = {i.name: i for i in monthly.items}
    assert by_name["Nómina Empresa"].due_date == "2026-11-25"
    assert by_name["Aportación Fondo Emergencia"].due_date == "2026-11-26"
    assert by_name["Alquiler piso"].due_date == "2026-12-01"
    assert by_name["Fibra Digi"].due_date == "2026-12-05"
    assert by_name["Netflix"].due_date == "2026-12-14"


def test_template_crud_pause_and_preserve_history(
    db_session: Session,
    seed_data: dict[str, int],
):
    """Crear, pausar y eliminar plantillas actualiza BASE y ciclo actual sin tocar ciclos pasados."""
    nov_date = datetime.date(2026, 11, 15)
    dec_date = datetime.date(2026, 12, 5)

    luz = fixed_commitment_service.create_template(
        db_session,
        FixedCommitmentTemplateCreate(
            name="Luz",
            subcategory_id=seed_data["sub_alquiler_id"],
            amount=48.0,
            charge_day=5,
            propagate_to_current_cycle=True,
        ),
        target_date=nov_date,
    )
    fibra = fixed_commitment_service.create_template(
        db_session,
        FixedCommitmentTemplateCreate(
            name="Fibra",
            subcategory_id=seed_data["sub_alquiler_id"],
            amount=25.0,
            charge_day=12,
            propagate_to_current_cycle=True,
        ),
        target_date=nov_date,
    )

    # Materialización Día 1 de diciembre
    assert ensure_current_month_initialized(db_session, target_date=dec_date) is True
    dec_list = fixed_commitment_service.list_monthly_commitments(db_session, "2026-12", target_date=dec_date)
    assert dec_list.total_needs == 73.0

    # Pausar Fibra en diciembre con propagación al ciclo actual -> diciembre baja a 48 €, noviembre sigue en 73 €
    paused = fixed_commitment_service.update_template(
        db_session,
        fibra.id,
        FixedCommitmentTemplateUpdate(is_active=False, propagate_to_current_cycle=True),
        target_date=dec_date,
    )
    assert paused is not None and paused.is_active is False

    assert fixed_commitment_service.list_monthly_commitments(db_session, "2026-12", target_date=dec_date).total_needs == 48.0
    assert fixed_commitment_service.list_monthly_commitments(db_session, "2026-11", target_date=dec_date).total_needs == 73.0

    # Eliminar Luz con propagación en diciembre -> noviembre mantiene sus 73 € históricos
    assert fixed_commitment_service.delete_template(db_session, luz.id, propagate_to_current_cycle=True, target_date=dec_date) is True
    assert fixed_commitment_service.list_monthly_commitments(db_session, "2026-12", target_date=dec_date).total_needs == 0.0
    assert fixed_commitment_service.list_monthly_commitments(db_session, "2026-11", target_date=dec_date).total_needs == 73.0


def test_monthly_edit_reset_and_anti_negative_fund_guard(
    db_session: Session,
    seed_data: dict[str, int],
):
    """Editar importe en un ciclo modifica solo ese ciclo, permite reset y respeta guardia anti-negativos."""
    ref_date = datetime.date(2026, 12, 10)
    sub_proyectos = cat_models.Subcategory(name="Hucha Proyectos", category_id=seed_data["cat_ahorro_id"])
    db_session.add(sub_proyectos)
    db_session.commit()

    fixed_commitment_service.create_template(
        db_session,
        FixedCommitmentTemplateCreate(
            name="Luz",
            subcategory_id=seed_data["sub_alquiler_id"],
            amount=50.0,
            charge_day=5,
            propagate_to_current_cycle=True,
        ),
        target_date=ref_date,
    )
    fixed_commitment_service.create_template(
        db_session,
        FixedCommitmentTemplateCreate(
            name="Ahorro Proyectos",
            subcategory_id=sub_proyectos.id,
            amount=300.0,
            propagate_to_current_cycle=True,
        ),
        target_date=ref_date,
    )

    monthly = fixed_commitment_service.list_monthly_commitments(db_session, "2026-12", target_date=ref_date)
    luz_m = next(i for i in monthly.items if i.name == "Luz")
    proj_m = next(i for i in monthly.items if i.name == "Ahorro Proyectos")

    # Editar Luz solo en 2026-12
    edited = fixed_commitment_service.update_monthly_commitment_amount(
        db_session, luz_m.id, 67.30, target_date=ref_date
    )
    assert edited is not None
    assert edited.amount == 67.30
    assert edited.is_modified_from_template is True
    # Plantilla permanece en 50 €
    assert fixed_commitment_service.list_templates(db_session, target_date=ref_date).total_needs == 50.0

    # Restablecer Luz a plantilla
    reset_luz = fixed_commitment_service.reset_monthly_commitment_to_template(
        db_session, luz_m.id, target_date=ref_date
    )
    assert reset_luz is not None
    assert reset_luz.amount == 50.0
    assert reset_luz.is_modified_from_template is False

    # Retirar 250 € de Hucha Proyectos -> intentar bajar el fijo a 100 € debe bloquear con ValueError
    personal_funds_service.withdraw_from_fund(
        db_session,
        sub_proyectos.id,
        PersonalFundWithdrawRequest(
            amount=250.0,
            movement_date=ref_date,
            description="Retirada proyecto",
        ),
        target_date=ref_date,
    )
    with pytest.raises(ValueError, match="negativo"):
        fixed_commitment_service.update_monthly_commitment_amount(
            db_session, proj_m.id, 100.0, target_date=ref_date
        )


def test_rf9_deficit_reduction_syncs_monthly_commitments(
    db_session: Session,
    seed_data: dict[str, int],
):
    """Al recortar presupuesto de Deseos por RF-9, las partidas fijas del ciclo se reducen en paralelo."""
    ref_date = datetime.date(2026, 12, 10)
    fixed_commitment_service.create_template(
        db_session,
        FixedCommitmentTemplateCreate(
            name="Suscripciones Ocio",
            subcategory_id=seed_data["sub_ocio_id"],
            amount=40.0,
            propagate_to_current_cycle=True,
        ),
        target_date=ref_date,
    )
    new_b = _decrement_budget_with_base_fallback(db_session, "2026-12", seed_data["sub_ocio_id"], 15.0)
    db_session.commit()
    assert new_b == 25.0
    monthly = fixed_commitment_service.list_monthly_commitments(db_session, "2026-12", target_date=ref_date)
    assert monthly.total_wants == 25.0
    assert monthly.items[0].is_modified_from_template is True
