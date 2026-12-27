import datetime
import pytest
from pathlib import Path

from backend.database.componentes.sqlite_crud import SQLiteRepository
from backend.domain.models.emergency_fund import EmergencyFund
from backend.domain.schemas.mobile import MobileSyncRequest, MobileTransactionPayload
from backend.domain.schemas.personal_funds import PersonalFundWithdrawRequest
from backend.domain.schemas.transactions import TransactionCreate
from backend.services.financial_calculator import calculate_category_totals
from backend.services.mobile.ingestion_service import process_mobile_sync
from backend.services.mobile.summary_service import get_mobile_monthly_summary
from backend.services.personal_funds_service import (
    get_personal_funds_overview,
    withdraw_from_fund,
)


def test_reimbursement_net_accounting_and_zero_income_inflation(db_session, seed_data):
    """Un gasto de 90 € con dos Bizums de 30 € computa 30 € netos en Deseos y 0 € de inflación en Ingresos."""
    repo = SQLiteRepository(db_session)

    # Nómina real: 2.000 €
    repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 1),
            subcategory_id=seed_data["sub_salario_id"],
            amount=2000.0,
            description="Nómina diciembre",
        )
    )

    # Cena compartida entre 3 amigos: 90 € pagados por el usuario
    dinner_tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 10),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=90.0,
            description="Cena Navidad amigos",
            is_reimbursable=True,
        )
    )
    assert dinner_tx.is_reimbursable is True

    # Llegan 2 Bizums de 30 € vinculados a la cena
    r1 = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 10),
            subcategory_id=seed_data["sub_salario_id"],
            amount=30.0,
            description="Bizum Juan cena",
            reimburses_transaction_id=dinner_tx.id,
        )
    )
    r2 = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 11),
            subcategory_id=seed_data["sub_salario_id"],
            amount=30.0,
            description="Bizum Marta cena",
            reimburses_transaction_id=dinner_tx.id,
        )
    )

    assert r1.reimburses_transaction_id == dinner_tx.id
    assert r2.reimburses_transaction_id == dinner_tx.id
    assert r1.is_reimbursable is False

    month_txs = repo.get_transactions("2026-12")
    refreshed_dinner = next(t for t in month_txs if t.id == dinner_tx.id)
    assert refreshed_dinner.reimbursed_amount == 60.0
    assert refreshed_dinner.net_amount == 30.0

    # Verificar calculate_category_totals (SSOT PC)
    cats = [{"id": c.id, "nombre": c.name, "tipo": c.type} for c in repo.get_categories()]
    subcats = [{"id": s.id, "nombre": s.name, "categoria_id": s.category_id} for s in repo.get_subcategories()]
    tx_dicts = [
        {
            "id": t.id,
            "subcategoria_id": t.subcategory_id,
            "cantidad": t.amount,
            "reimburses_transaction_id": t.reimburses_transaction_id,
            "reimbursed_amount": t.reimbursed_amount,
            "net_amount": t.net_amount,
        }
        for t in month_txs
    ]
    totals = calculate_category_totals(
        categorias=cats,
        todas_subcats=subcats,
        presupuestos_m=[],
        transacciones_m=tx_dicts,
        ingresos_name="Ingresos Netos",
        necesidades_name="Necesidades Básicas",
        deseos_name="Deseos",
        ahorro_name="Ahorro e Inversión",
    )

    assert totals["Ingresos Netos"]["real"] == 2000.0  # No inflado a 2060 €
    assert totals["Deseos"]["real"] == 30.0  # Neto: 90 - 60 = 30 €
    assert totals["Deseos"]["presupuesto"] == 600.0  # 30% exacto de 2000 €

    # Verificar mobile summary (SSOT Móvil)
    mob_summary = get_mobile_monthly_summary(db_session, month_key="2026-12")
    assert mob_summary.total_income == 2000.0
    assert mob_summary.wants is not None
    assert mob_summary.wants.spent == 30.0
    assert mob_summary.total_spent == 30.0


def test_cross_cycle_reimbursement_deducts_from_original_cycle_only(db_session, seed_data):
    """Si el Bizum llega en el ciclo siguiente (2027-01), descuenta el gasto de 2026-12 sin crear gasto negativo en 2027-01."""
    repo = SQLiteRepository(db_session)

    expense_dec = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 28),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=80.0,
            description="Entradas concierto",
            is_reimbursable=True,
        )
    )
    repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2027, 1, 3),
            subcategory_id=seed_data["sub_salario_id"],
            amount=40.0,
            description="Bizum entradas enero",
            reimburses_transaction_id=expense_dec.id,
        )
    )

    dec_summary = get_mobile_monthly_summary(db_session, month_key="2026-12")
    jan_summary = get_mobile_monthly_summary(db_session, month_key="2027-01")

    assert dec_summary.wants is not None
    assert dec_summary.wants.spent == 40.0
    assert jan_summary.total_income == 0.0
    assert jan_summary.wants is not None
    assert jan_summary.wants.spent == 0.0
    assert jan_summary.total_spent == 0.0


def test_reimbursement_validations_reject_excess_and_invalid_targets(db_session, seed_data):
    """Rechaza exceso sobre el gasto original, vincular a un ingreso o encadenar reembolso sobre reembolso."""
    repo = SQLiteRepository(db_session)

    income_tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 1),
            subcategory_id=seed_data["sub_salario_id"],
            amount=1500.0,
            description="Nómina",
        )
    )
    expense_tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 5),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=50.0,
            description="Regalo conjunto",
            is_reimbursable=True,
        )
    )
    non_shared_tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 5),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=25.0,
            description="Café individual",
            is_reimbursable=False,
        )
    )

    # 1. Prohibido vincular a un ingreso
    with pytest.raises(ValueError, match="gasto"):
        repo.create_transaction(
            TransactionCreate(
                date=datetime.date(2026, 12, 6),
                subcategory_id=seed_data["sub_salario_id"],
                amount=20.0,
                description="Intento inválido sobre ingreso",
                reimburses_transaction_id=income_tx.id,
            )
        )

    # 1b. Prohibido vincular a un gasto NO marcado como 🤝 Compartido (Fase 4)
    with pytest.raises(ValueError, match="compartido"):
        repo.create_transaction(
            TransactionCreate(
                date=datetime.date(2026, 12, 6),
                subcategory_id=seed_data["sub_salario_id"],
                amount=10.0,
                description="Bizum sobre gasto no compartido",
                reimburses_transaction_id=non_shared_tx.id,
            )
        )

    # Toggle retroactivo a compartido habilita la vinculación
    toggled = repo.set_transaction_reimbursable(non_shared_tx.id, True)
    assert toggled is not None and toggled.is_reimbursable is True
    # Y se puede volver a desmarcar mientras no tenga reembolsos
    toggled_off = repo.set_transaction_reimbursable(non_shared_tx.id, False)
    assert toggled_off is not None and toggled_off.is_reimbursable is False

    # 2. Primer reembolso válido de 30 €
    reimb_1 = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 6),
            subcategory_id=seed_data["sub_salario_id"],
            amount=30.0,
            description="Bizum 1",
            reimburses_transaction_id=expense_tx.id,
        )
    )

    # 3. Prohibido superar los 20 € restantes
    with pytest.raises(ValueError, match="supera el importe pendiente"):
        repo.create_transaction(
            TransactionCreate(
                date=datetime.date(2026, 12, 7),
                subcategory_id=seed_data["sub_salario_id"],
                amount=20.01,
                description="Bizum excesivo",
                reimburses_transaction_id=expense_tx.id,
            )
        )

    # 4. Prohibido encadenar reembolso sobre otro reembolso
    with pytest.raises(ValueError, match="ya es un reembolso"):
        repo.create_transaction(
            TransactionCreate(
                date=datetime.date(2026, 12, 7),
                subcategory_id=seed_data["sub_salario_id"],
                amount=10.0,
                description="Reembolso encadenado",
                reimburses_transaction_id=reimb_1.id,
            )
        )

    # 5. Prohibido desmarcar como compartido si ya tiene reembolsos vinculados
    with pytest.raises(ValueError, match="reembolsos vinculados"):
        repo.set_transaction_reimbursable(expense_tx.id, False)

    # 6. Prohibido borrar el gasto original mientras tenga reembolsos vinculados (Opción A)
    with pytest.raises(ValueError, match="Elimina primero los reembolsos asociados"):
        repo.delete_transaction(expense_tx.id)

    # Borrando primero el reembolso, ya sí se puede eliminar el gasto original
    assert repo.delete_transaction(reimb_1.id) is True
    assert repo.delete_transaction(expense_tx.id) is True


def test_reimbursement_personal_fund_negative_guard_and_emergency_fund_sync(db_session, seed_data):
    """Protege huchas personales contra saldos negativos y mantiene sincronizado EmergencyFund al crear y borrar."""
    repo = SQLiteRepository(db_session)

    # Dotación a Hucha de Ocio de 100 € y retirada de 80 € (quedan 20 € disponibles)
    hucha_tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 2),
            subcategory_id=seed_data["sub_hucha_ocio_id"],
            amount=100.0,
            description="Aportación hucha viaje",
            is_reimbursable=True,
        )
    )
    withdraw_from_fund(
        db_session,
        seed_data["sub_hucha_ocio_id"],
        PersonalFundWithdrawRequest(
            amount=80.0,
            movement_date=datetime.date(2026, 12, 3),
            description="Reserva hotel",
        ),
        target_date=datetime.date(2026, 12, 3),
    )

    # Intentar reembolsar 30 € sobre la aportación de 100 € dejaría la hucha en -10 € -> bloqueado
    with pytest.raises(ValueError, match="negativo"):
        repo.create_transaction(
            TransactionCreate(
                date=datetime.date(2026, 12, 4),
                subcategory_id=seed_data["sub_salario_id"],
                amount=30.0,
                description="Reembolso bloqueado",
                reimburses_transaction_id=hucha_tx.id,
            )
        )

    # Reembolsar 20 € sí es válido y deja el saldo disponible de la hucha exactamente en 0 €
    valid_reimb = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 4),
            subcategory_id=seed_data["sub_salario_id"],
            amount=20.0,
            description="Reembolso exacto disponible",
            reimburses_transaction_id=hucha_tx.id,
        )
    )
    overview = get_personal_funds_overview(db_session, target_date=datetime.date(2026, 12, 5))
    hucha_summary = next(f for f in overview.funds if f.subcategory_id == seed_data["sub_hucha_ocio_id"])
    assert hucha_summary.tx_contributed == 80.0
    assert hucha_summary.available_balance == 0.0

    # Al borrar el reembolso, la hucha recupera sus 20 €
    repo.delete_transaction(valid_reimb.id)
    overview_restored = get_personal_funds_overview(db_session, target_date=datetime.date(2026, 12, 5))
    hucha_restored = next(f for f in overview_restored.funds if f.subcategory_id == seed_data["sub_hucha_ocio_id"])
    assert hucha_restored.available_balance == 20.0

    # Sincronización con Fondo de Emergencia
    ef_tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 5),
            subcategory_id=seed_data["sub_emergencia_id"],
            amount=100.0,
            description="Dotación EF",
            is_reimbursable=True,
        )
    )
    assert db_session.query(EmergencyFund).first().current_balance == 100.0

    ef_reimb = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 6),
            subcategory_id=seed_data["sub_salario_id"],
            amount=40.0,
            description="Ajuste reembolso EF",
            reimburses_transaction_id=ef_tx.id,
        )
    )
    assert db_session.query(EmergencyFund).first().current_balance == 60.0

    # Bloqueo estricto al intentar borrar ef_tx mientras tiene ef_reimb vinculado
    with pytest.raises(ValueError, match="Elimina primero los reembolsos asociados"):
        repo.delete_transaction(ef_tx.id)
    assert db_session.query(EmergencyFund).first().current_balance == 60.0

    # Borrar primero el reembolso restaura EF a 100 € y después borrar ef_tx lo deja en 0 €
    repo.delete_transaction(ef_reimb.id)
    assert db_session.query(EmergencyFund).first().current_balance == 100.0
    repo.delete_transaction(ef_tx.id)
    assert db_session.query(EmergencyFund).first().current_balance == 0.0


def test_mobile_offline_batch_resolves_reimburses_mobile_event_id(db_session, seed_data, tmp_path: Path):
    """Un lote móvil offline con reembolso enviado incluso antes que el gasto original resuelve el vínculo por event_id."""
    sync_req = MobileSyncRequest(
        device_id="mob-test-device",
        transactions=[
            # El reembolso viene primero en la lista (tal como ocurre al hacer prepend en el estado móvil)
            MobileTransactionPayload(
                event_id="mob-evt-bizum-1",
                type="INCOME",
                amount=45.0,
                description="Bizum mitad cena",
                date=datetime.date(2026, 12, 15),
                subcategory_id=seed_data["sub_salario_id"],
                subcategory_name="Nómina",
                reimburses_mobile_event_id="mob-evt-dinner-1",
            ),
            MobileTransactionPayload(
                event_id="mob-evt-dinner-1",
                type="EXPENSE",
                amount=90.0,
                description="Cena japonesa",
                date=datetime.date(2026, 12, 15),
                subcategory_id=seed_data["sub_ocio_id"],
                subcategory_name="Ocio y Salidas",
                is_reimbursable=True,
            ),
        ],
    )

    res = process_mobile_sync(
        db=db_session,
        request=sync_req,
        deleted_events_file=tmp_path / "deleted.json",
        save_receipt_cb=lambda _eid, _b64: None,
    )
    assert res.processed_count == 2

    summary = get_mobile_monthly_summary(db_session, month_key="2026-12")
    assert summary.total_income == 0.0
    assert summary.wants is not None
    assert summary.wants.spent == 45.0
    dinner_item = next(t for t in summary.transactions if t.mobile_event_id == "mob-evt-dinner-1")
    bizum_item = next(t for t in summary.transactions if t.mobile_event_id == "mob-evt-bizum-1")
    assert dinner_item.is_reimbursable is True
    assert dinner_item.reimbursed_amount == 45.0
    assert dinner_item.net_amount == 45.0
    assert bizum_item.reimburses_transaction_id == dinner_item.id
