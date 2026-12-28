"""
Pruebas unitarias de Fase 2 (Spec 018):
Regla canónica de elegibilidad, cálculo global (Presupuestos <= actual + Transacciones),
retiradas, puesta a 0 €, reutilización posterior, traspasos atómicos, metas,
sincronización híbrida con EmergencyFund y guardia anti-negativos.
"""

import datetime
import pytest
from sqlalchemy.orm import Session

from backend.database.componentes.sqlite_crud import SQLiteRepository
from backend.domain.constants import (
    JOINT_SAVINGS_SUBCATEGORY_NAME,
    is_eligible_personal_fund_subcategory,
)
from backend.domain.models import (
    categories as cat_models,
    emergency_fund as ef_models,
    transactions as tx_models,
)
from backend.domain.schemas import (
    personal_funds as pf_schemas,
    transactions as tx_schemas,
)
from backend.services.personal_funds_service import (
    delete_fund_movement,
    get_personal_funds_overview,
    reset_fund_to_zero,
    transfer_between_funds,
    update_fund_config,
    validate_no_negative_fund_impact,
    withdraw_from_fund,
)


def _setup_extended_funds_catalog(db: Session, base_seed: dict[str, int]) -> dict[str, int]:
    """Añade subcategorías de prueba (Viajes, Largo Plazo, Cuenta Conjunta) al seed_data estándar."""
    s_viajes = cat_models.Subcategory(
        name="Fondo para Viajes y Vacaciones",
        category_id=base_seed["cat_deseos_id"],
    )
    s_largo = cat_models.Subcategory(
        name="Inversión Largo Plazo (Fondos Indexados)",
        category_id=base_seed["cat_ahorro_id"],
    )
    s_conjunta = cat_models.Subcategory(
        name=JOINT_SAVINGS_SUBCATEGORY_NAME,
        category_id=base_seed["cat_ahorro_id"],
    )
    db.add_all([s_viajes, s_largo, s_conjunta])
    db.commit()
    return {
        **base_seed,
        "sub_viajes_id": s_viajes.id,
        "sub_largo_id": s_largo.id,
        "sub_conjunta_id": s_conjunta.id,
    }


def test_canonical_eligibility_excludes_joint_and_consumables():
    """RF-5: Excluye Aportación Cuenta Conjunta y consumibles; incluye Ahorro + Huchas de Deseos."""
    assert is_eligible_personal_fund_subcategory("Ahorro e Inversión", "Fondo de emergencia") is True
    assert is_eligible_personal_fund_subcategory("Ahorro e Inversión", "Inversión Largo Plazo (Fondos Indexados)") is True
    assert is_eligible_personal_fund_subcategory("Ahorro e Inversión", JOINT_SAVINGS_SUBCATEGORY_NAME) is False
    assert is_eligible_personal_fund_subcategory("Deseos y Estilo de vida", "Fondo para Viajes y Vacaciones") is True
    assert is_eligible_personal_fund_subcategory("Deseos y Estilo de vida", "Hucha de Ocio") is True
    assert is_eligible_personal_fund_subcategory("Deseos y Estilo de vida", "Entretenimiento (Tomar algo...)") is False
    assert is_eligible_personal_fund_subcategory("Necesidades Básicas", "Alquiler / Hipoteca") is False


def test_accumulation_withdraw_reset_undo_and_reuse_without_touching_monthly_txs(
    db_session: Session,
    seed_data: dict[str, int],
):
    """HU-1/2/3: Presupuestos (<= hoy) + Tx, retiradas sin crear Tx negativas, puesta a 0 € y reutilización."""
    ids = _setup_extended_funds_catalog(db_session, seed_data)
    repo = SQLiteRepository(db_session)
    ref_dec = datetime.date(2026, 12, 15)

    # BASE y mes futuro 2027-01 NO deben sumarse todavía en 2026-12; 2026-11 y 2026-12 SÍ
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": ids["sub_viajes_id"], "amount": 999.0},
            {"month": "2026-11", "subcategory_id": ids["sub_viajes_id"], "amount": 100.0},
            {"month": "2026-12", "subcategory_id": ids["sub_viajes_id"], "amount": 150.0},
            {"month": "2027-01", "subcategory_id": ids["sub_viajes_id"], "amount": 500.0},
        ],
        target_date=ref_dec,
    )
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 11, 28),
            subcategory_id=ids["sub_viajes_id"],
            amount=250.0,
            description="Barrido Noviembre",
        )
    )
    # Aportación a Cuenta Conjunta no debe aparecer en el catálogo de Huchas Personales
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 12, 1),
            subcategory_id=ids["sub_conjunta_id"],
            amount=300.0,
            description="Aportación conjunta",
        )
    )

    overview = get_personal_funds_overview(db_session, target_date=ref_dec)
    fund_ids = {f.subcategory_id for f in overview.funds}
    assert ids["sub_conjunta_id"] not in fund_ids

    viajes = next(f for f in overview.funds if f.subcategory_id == ids["sub_viajes_id"])
    assert viajes.budget_contributed == 250.0
    assert viajes.tx_contributed == 250.0
    assert viajes.available_balance == 500.0

    # Retirar 100 € -> saldo 400 €, sin crear ninguna Transaction negativa
    tx_count_before = db_session.query(tx_models.Transaction).count()
    res_w = withdraw_from_fund(
        db_session,
        ids["sub_viajes_id"],
        pf_schemas.PersonalFundWithdrawRequest(amount=100.0, description="Billetes avión"),
        target_date=ref_dec,
    )
    assert res_w.updated_balance == 400.0
    assert db_session.query(tx_models.Transaction).count() == tx_count_before

    # Intentar retirar más del disponible -> ValueError
    with pytest.raises(ValueError, match="Saldo insuficiente"):
        withdraw_from_fund(
            db_session,
            ids["sub_viajes_id"],
            pf_schemas.PersonalFundWithdrawRequest(amount=450.0),
            target_date=ref_dec,
        )

    # Poner a 0 € -> retira los 400 € restantes
    res_r = reset_fund_to_zero(db_session, ids["sub_viajes_id"], target_date=ref_dec)
    assert res_r.updated_balance == 0.0

    # Reutilización en mes siguiente: nueva aportación 150 € -> saldo 150 € (650 - 500 = 150)
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 12, 20),
            subcategory_id=ids["sub_viajes_id"],
            amount=150.0,
            description="Nueva aportación",
        )
    )
    overview_after = get_personal_funds_overview(db_session, target_date=ref_dec)
    viajes_after = next(f for f in overview_after.funds if f.subcategory_id == ids["sub_viajes_id"])
    assert viajes_after.available_balance == 150.0

    # Deshacer la puesta a 0 € (400 €) -> saldo vuelve a 550 €
    assert res_r.movement_id is not None
    assert delete_fund_movement(db_session, res_r.movement_id, target_date=ref_dec) is True
    overview_undo = get_personal_funds_overview(db_session, target_date=ref_dec)
    viajes_undo = next(f for f in overview_undo.funds if f.subcategory_id == ids["sub_viajes_id"])
    assert viajes_undo.available_balance == 550.0


def test_atomic_transfer_goal_config_and_undo_protection(db_session: Session, seed_data: dict[str, int]):
    """HU-4: Traspasos atómicos entre huchas, meta objetivo (%) y bloqueo si destino ya retiró el dinero."""
    ids = _setup_extended_funds_catalog(db_session, seed_data)
    repo = SQLiteRepository(db_session)
    ref_dec = datetime.date(2026, 12, 15)

    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 12, 1),
            subcategory_id=ids["sub_largo_id"],
            amount=500.0,
            description="Aportación indexados",
        )
    )

    # Configurar meta de 1000 € en Fondo para Viajes
    cfg_summary = update_fund_config(
        db_session,
        ids["sub_viajes_id"],
        pf_schemas.PersonalFundConfigUpdate(target_amount=1000.0),
        target_date=ref_dec,
    )
    assert cfg_summary.target_amount == 1000.0
    assert cfg_summary.progress_percentage == 0.0

    # Traspasar 250 € de Largo Plazo -> Viajes
    res_t = transfer_between_funds(
        db_session,
        pf_schemas.PersonalFundTransferRequest(
            from_subcategory_id=ids["sub_largo_id"],
            to_subcategory_id=ids["sub_viajes_id"],
            amount=250.0,
            description="Reasignación vacaciones",
        ),
        target_date=ref_dec,
    )
    assert res_t.updated_balance == 250.0

    ov = get_personal_funds_overview(db_session, target_date=ref_dec)
    assert ov.total_available == 500.0
    viajes = next(f for f in ov.funds if f.subcategory_id == ids["sub_viajes_id"])
    assert viajes.available_balance == 250.0
    assert viajes.progress_percentage == 25.0

    # Retirar 100 € de Viajes (quedan 150 €) -> ya no se puede deshacer el traspaso de 250 €
    withdraw_from_fund(
        db_session,
        ids["sub_viajes_id"],
        pf_schemas.PersonalFundWithdrawRequest(amount=100.0),
        target_date=ref_dec,
    )
    assert res_t.movement_id is not None
    with pytest.raises(ValueError, match="ya fue retirado"):
        delete_fund_movement(db_session, res_t.movement_id, target_date=ref_dec)


def test_emergency_fund_hybrid_sync_and_constitutional_warning(db_session: Session, seed_data: dict[str, int]):
    """HU-5 & Opción 1A: Sincronización al céntimo con EmergencyFund + alerta constitucional bajo 3 meses."""
    repo = SQLiteRepository(db_session)
    ref_dec = datetime.date(2026, 12, 15)

    # Saldo inicial previo fijado en Ajustes = 2800 €; Alquiler = 1000 €/mes (meta 3 meses = 3000 €)
    ef = ef_models.EmergencyFund(current_balance=2800.0, target_months=3, target_amount=3000.0, is_completed=False)
    db_session.add(ef)
    db_session.commit()

    repo.save_budgets_bulk(
        [
            {"month": "2026-12", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 1000.0},
            {"month": "2026-12", "subcategory_id": seed_data["sub_emergencia_id"], "amount": 200.0},
        ],
        target_date=ref_dec,
    )
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=ref_dec,
            subcategory_id=seed_data["sub_emergencia_id"],
            amount=100.0,
            description="Aportación extra",
        )
    )

    ov = get_personal_funds_overview(db_session, target_date=ref_dec)
    ef_fund = next(f for f in ov.funds if f.is_emergency_fund)
    # 2800 + 200 (presup) + 100 (tx) = 3100 € -> Fondo completo (>= 3000 €)
    assert ef_fund.budget_contributed == 200.0
    assert ef_fund.tx_contributed == 100.0
    assert ef_fund.manual_adjustment == 2800.0
    assert ef_fund.available_balance == 3100.0

    # Retirar 500 € -> baja a 2600 € (< 3000 €) y dispara advertencia constitucional
    res_w = withdraw_from_fund(
        db_session,
        seed_data["sub_emergencia_id"],
        pf_schemas.PersonalFundWithdrawRequest(amount=500.0, description="Avería coche"),
        target_date=ref_dec,
    )
    db_session.refresh(ef)
    assert ef.current_balance == 2600.0
    assert ef.is_completed is False
    assert res_w.emergency_fund_warning is not None
    assert "Principio 8" in res_w.emergency_fund_warning

    # Deshacer retirada -> vuelve a 3100 € y fondo completo
    assert res_w.movement_id is not None
    delete_fund_movement(db_session, res_w.movement_id, target_date=ref_dec)
    db_session.refresh(ef)
    assert ef.current_balance == 3100.0
    assert bool(ef.is_completed) is True


def test_validate_no_negative_fund_impact_blocks_overdraft(db_session: Session, seed_data: dict[str, int]):
    """RF-9 / HU-9: Bloquea eliminación/rebaja de aportación si dejaría la hucha en negativo."""
    ids = _setup_extended_funds_catalog(db_session, seed_data)
    repo = SQLiteRepository(db_session)
    ref_dec = datetime.date(2026, 12, 15)

    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=ref_dec,
            subcategory_id=ids["sub_viajes_id"],
            amount=300.0,
            description="Ahorro viaje",
        )
    )
    withdraw_from_fund(
        db_session,
        ids["sub_viajes_id"],
        pf_schemas.PersonalFundWithdrawRequest(amount=200.0),
        target_date=ref_dec,
    )

    # Quedan 100 €: reducir 50 € está permitido, reducir 150 € o 300 € queda bloqueado
    validate_no_negative_fund_impact(db_session, {ids["sub_viajes_id"]: -50.0}, target_date=ref_dec)

    with pytest.raises(ValueError, match="negativo"):
        validate_no_negative_fund_impact(db_session, {ids["sub_viajes_id"]: -300.0}, target_date=ref_dec)


def test_ledger_events_exact_reconciliation_across_all_sources(
    db_session: Session,
    seed_data: dict[str, int],
):
    """Spec 022 RF-1: ledger_events cuadra al céntimo con available_balance (ajustes, presupuestos, txs netas, tags, retiradas y traspasos)."""
    ids = _setup_extended_funds_catalog(db_session, seed_data)
    repo = SQLiteRepository(db_session)
    ref_dec = datetime.date(2026, 12, 15)

    # Fondo de emergencia con saldo inicial de 1.000 €
    ef = ef_models.EmergencyFund(current_balance=1000.0, target_months=6)
    db_session.add(ef)
    db_session.commit()

    # Presupuestos (<= actual) + BASE/futuro (no deben aparecer en ledger_events)
    repo.save_budgets_bulk(
        [
            {"month": "BASE", "subcategory_id": ids["sub_viajes_id"], "amount": 999.0},
            {"month": "2026-11", "subcategory_id": ids["sub_viajes_id"], "amount": 100.0},
            {"month": "2026-12", "subcategory_id": ids["sub_viajes_id"], "amount": 150.0},
            {"month": "2027-01", "subcategory_id": ids["sub_viajes_id"], "amount": 500.0},
        ],
        target_date=ref_dec,
    )

    # Aportación compartida con reembolso Bizum parcial (neto 80 €) + etiqueta #viaje-roma
    tx_viaje = repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 12, 5),
            subcategory_id=ids["sub_viajes_id"],
            amount=120.0,
            description="Reserva hotel #viaje-roma",
            is_reimbursable=True,
        )
    )
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 12, 6),
            subcategory_id=ids["sub_salario_id"],
            amount=40.0,
            description="Bizum hotel",
            reimburses_transaction_id=tx_viaje.id,
        )
    )

    # Aportación al Fondo de emergencia (+200 €) -> saldo FE 1200 €
    repo.create_transaction(
        tx_schemas.TransactionCreate(
            date=datetime.date(2026, 12, 8),
            subcategory_id=ids["sub_emergencia_id"],
            amount=200.0,
            description="Aporte mensual FE",
        )
    )

    # Retirada de Viajes (-50 €) y Traspaso Viajes -> Fondo de emergencia (30 €)
    withdraw_from_fund(
        db_session,
        ids["sub_viajes_id"],
        pf_schemas.PersonalFundWithdrawRequest(
            amount=50.0,
            movement_date=datetime.date(2026, 12, 10),
            description="Billete tren",
        ),
        target_date=ref_dec,
    )
    transfer_between_funds(
        db_session,
        pf_schemas.PersonalFundTransferRequest(
            from_subcategory_id=ids["sub_viajes_id"],
            to_subcategory_id=ids["sub_emergencia_id"],
            amount=30.0,
            movement_date=datetime.date(2026, 12, 12),
            description="Refuerzo seguridad",
        ),
        target_date=ref_dec,
    )

    overview = get_personal_funds_overview(db_session, target_date=ref_dec)
    assert len(overview.ledger_events) > 0

    # Verificar orden cronológico ascendente
    dates = [e.event_date for e in overview.ledger_events]
    assert dates == sorted(dates)

    # Verificar cuadre exacto 0,00 € por cada hucha
    for fund in overview.funds:
        fund_events = [e for e in overview.ledger_events if e.subcategory_id == fund.subcategory_id]
        reconstructed = round(sum(e.signed_amount for e in fund_events), 2)
        assert reconstructed == fund.available_balance

    # Verificar detalles concretos de Viajes: 100 (bud) + 150 (bud) + 80 (tx neta) - 50 (wd) - 30 (tr_out) = 250 €
    viajes_events = [e for e in overview.ledger_events if e.subcategory_id == ids["sub_viajes_id"]]
    viajes_types = [e.event_type for e in viajes_events]
    assert pf_schemas.PersonalFundLedgerEventType.BUDGET in viajes_types
    assert pf_schemas.PersonalFundLedgerEventType.CONTRIBUTION in viajes_types
    assert pf_schemas.PersonalFundLedgerEventType.WITHDRAWAL in viajes_types
    assert pf_schemas.PersonalFundLedgerEventType.TRANSFER_OUT in viajes_types
    tx_ev = next(e for e in viajes_events if e.event_type == pf_schemas.PersonalFundLedgerEventType.CONTRIBUTION)
    assert tx_ev.signed_amount == 80.0
    assert tx_ev.tags == ["#viaje-roma"]

    # Verificar que Fondo de emergencia incluye ADJUSTMENT inicial de 1000 € fechado en app_start_date + 200 € + 30 € = 1230 €
    assert overview.app_start_date == datetime.date(2026, 11, 1)
    ef_events = [e for e in overview.ledger_events if e.subcategory_id == ids["sub_emergencia_id"]]
    assert ef_events[0].event_type == pf_schemas.PersonalFundLedgerEventType.ADJUSTMENT
    assert ef_events[0].event_date == datetime.date(2026, 11, 1)
    assert ef_events[0].signed_amount == 1000.0
    assert round(sum(e.signed_amount for e in ef_events), 2) == 1230.0
