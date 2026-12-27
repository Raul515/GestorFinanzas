import datetime
import pytest

from backend.database.componentes.sqlite_crud import SQLiteRepository
from backend.domain.models.emergency_fund import EmergencyFund
from backend.domain.models.transactions import Transaction
from backend.domain.schemas.personal_funds import PersonalFundWithdrawRequest
from backend.domain.schemas.transactions import TransactionCreate, TransactionUpdate
from backend.services.mobile.ingestion_service import get_mobile_catalog
from backend.services.mobile.summary_service import search_transactions
from backend.services.personal_funds_service import withdraw_from_fund
from backend.services.transaction_service import (
    extract_hashtags_from_description,
    normalize_tags,
)


def test_normalize_tags_and_extract_hashtags():
    """Valida normalización determinista (minúsculas, '#', guiones, dedup, máx. 8, máx. 32 chars) y limpieza de concepto."""
    tags = normalize_tags(
        [
            "Viaje Roma",
            "#viaje-roma",
            "  NAVIDAD 2026 ",
            "###coche_taller",
            "etiqueta-extremadamente-larga-que-excede-el-limite-de-32-caracteres",
            "t5",
            "t6",
            "t7",
            "t8",
            "t9",
            "t10",
            "   ",
        ]
    )
    assert tags[0] == "#viaje-roma"
    assert tags[1] == "#navidad-2026"
    assert tags[2] == "#coche_taller"
    assert len(tags[3]) <= 32
    assert len(tags) == 8  # Límite máximo por transacción

    clean_desc, extracted = extract_hashtags_from_description(
        "Cena Trattoria #Viaje-Roma #amigos",
        explicit_tags=["#roma-2026", "viaje-roma"],
    )
    assert clean_desc == "Cena Trattoria"
    assert extracted == ["#roma-2026", "#viaje-roma", "#amigos"]

    # Si el concepto solo tiene el hashtag, se conserva para no quedar vacío
    only_tag_desc, only_tags = extract_hashtags_from_description("#navidad")
    assert only_tag_desc == "#navidad"
    assert only_tags == ["#navidad"]


def test_create_and_update_transaction_basic_and_tags(db_session, seed_data):
    """Permite crear con hashtags embebidos y editar fecha, importe, subcategoría, concepto y etiquetas."""
    repo = SQLiteRepository(db_session)

    tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 10),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=42.5,
            description="Cena Trattoria #viaje-roma",
            tags=["#Italia"],
        )
    )
    assert tx.description == "Cena Trattoria"
    assert tx.tags == ["#italia", "#viaje-roma"]

    # Editar sin pasar tags preserva los existentes y extrae un nuevo hashtag del concepto
    updated = repo.update_transaction(
        tx.id,
        TransactionUpdate(
            date=datetime.date(2026, 12, 11),
            amount=50.0,
            description="Cena Trattoria Centro #amigos",
            subcategory_id=seed_data["sub_alquiler_id"],
        ),
    )
    assert updated is not None
    assert updated.date == datetime.date(2026, 12, 11)
    assert updated.amount == 50.0
    assert updated.subcategory_id == seed_data["sub_alquiler_id"]
    assert updated.description == "Cena Trattoria Centro"
    assert updated.tags == ["#italia", "#viaje-roma", "#amigos"]

    # Limpiar etiquetas explícitamente con []
    cleared = repo.update_transaction(
        tx.id,
        TransactionUpdate(tags=[]),
    )
    assert cleared is not None
    assert cleared.tags == []


def test_update_transaction_differential_emergency_fund_sync(db_session, seed_data):
    """Sincroniza el saldo de EmergencyFund al subir/bajar importe o mover una transacción desde/hacia Fondo de emergencia."""
    repo = SQLiteRepository(db_session)
    ef = EmergencyFund(current_balance=1000.0, target_months=6)
    db_session.add(ef)
    db_session.commit()

    # 1. Crear aportación de 200 € al Fondo de emergencia -> saldo 1200 €
    tx = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 5),
            subcategory_id=seed_data["sub_emergencia_id"],
            amount=200.0,
            description="Aportación mensual FE",
        )
    )
    db_session.refresh(ef)
    assert ef.current_balance == 1200.0

    # 2. Subir importe a 350 € (+150 €) -> saldo 1350 €
    repo.update_transaction(tx.id, TransactionUpdate(amount=350.0))
    db_session.refresh(ef)
    assert ef.current_balance == 1350.0

    # 3. Bajar importe a 100 € (-250 €) -> saldo 1100 €
    repo.update_transaction(tx.id, TransactionUpdate(amount=100.0))
    db_session.refresh(ef)
    assert ef.current_balance == 1100.0

    # 4. Mover fuera del Fondo de emergencia hacia Ocio (-100 €) -> saldo 1000 €
    repo.update_transaction(tx.id, TransactionUpdate(subcategory_id=seed_data["sub_ocio_id"]))
    db_session.refresh(ef)
    assert ef.current_balance == 1000.0

    # 5. Mover de vuelta al Fondo de emergencia con nuevo importe 250 € (+250 €) -> saldo 1250 €
    repo.update_transaction(
        tx.id,
        TransactionUpdate(subcategory_id=seed_data["sub_emergencia_id"], amount=250.0),
    )
    db_session.refresh(ef)
    assert ef.current_balance == 1250.0


def test_update_transaction_blocks_personal_fund_overdraft(db_session, seed_data):
    """Bloquea reducir o mover una aportación de hucha si ya se retiró dinero y el saldo quedaría negativo."""
    repo = SQLiteRepository(db_session)
    today = datetime.date.today()

    deposit_tx = repo.create_transaction(
        TransactionCreate(
            date=today,
            subcategory_id=seed_data["sub_hucha_ocio_id"],
            amount=100.0,
            description="Aporte hucha ocio",
        )
    )

    withdraw_from_fund(
        db_session,
        seed_data["sub_hucha_ocio_id"],
        PersonalFundWithdrawRequest(
            amount=80.0,
            movement_date=today,
            description="Retirada parcial",
        ),
        target_date=today,
    )

    # Reducir de 100 € a 70 € dejaría saldo -10 € -> ValueError
    with pytest.raises(ValueError, match="quedaría en negativo"):
        repo.update_transaction(deposit_tx.id, TransactionUpdate(amount=70.0))

    # Mover a otra subcategoría dejaría saldo -80 € -> ValueError
    with pytest.raises(ValueError, match="quedaría en negativo"):
        repo.update_transaction(deposit_tx.id, TransactionUpdate(subcategory_id=seed_data["sub_ocio_id"]))

    # Reducir justo hasta 80 € deja saldo 0,00 € -> permitido
    ok = repo.update_transaction(deposit_tx.id, TransactionUpdate(amount=80.0))
    assert ok is not None
    assert ok.amount == 80.0


def test_update_transaction_blocks_strategy_and_joint_rows(db_session, seed_data):
    """Impide editar transacciones gestionadas por pautas/barridos o por la Cuenta Conjunta."""
    repo = SQLiteRepository(db_session)

    tx_strat = Transaction(
        date=datetime.date(2026, 12, 15),
        subcategory_id=seed_data["sub_ocio_id"],
        amount=50.0,
        description="[Pauta] Barrido",
        applied_strategy_id=99,
    )
    tx_joint = Transaction(
        date=datetime.date(2026, 12, 16),
        subcategory_id=seed_data["sub_alquiler_id"],
        amount=300.0,
        description="Aportación cuenta conjunta",
        joint_contribution_uuid="joint-uuid-1234",
    )
    db_session.add_all([tx_strat, tx_joint])
    db_session.commit()

    with pytest.raises(ValueError, match="Pauta o Barrido"):
        repo.update_transaction(tx_strat.id, TransactionUpdate(amount=60.0))

    with pytest.raises(ValueError, match="Cuenta Conjunta"):
        repo.update_transaction(tx_joint.id, TransactionUpdate(amount=310.0))


def test_update_transaction_reimbursement_integrity_guards(db_session, seed_data):
    """Protege la integridad bidireccional entre gasto compartido y sus reembolsos Bizum vinculados."""
    repo = SQLiteRepository(db_session)

    expense = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 10),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=90.0,
            description="Cena compartida",
            is_reimbursable=True,
        )
    )
    reimb = repo.create_transaction(
        TransactionCreate(
            date=datetime.date(2026, 12, 11),
            subcategory_id=seed_data["sub_salario_id"],
            amount=60.0,
            description="Bizum amigos",
            reimburses_transaction_id=expense.id,
        )
    )

    # 1. No se puede bajar el gasto por debajo de los 60 € ya reembolsados
    with pytest.raises(ValueError, match="no puede ser inferior a los reembolsos"):
        repo.update_transaction(expense.id, TransactionUpdate(amount=50.0))

    # 2. No se puede cambiar el gasto a Ingresos mientras tenga reembolsos
    with pytest.raises(ValueError, match="cambiar a Ingresos"):
        repo.update_transaction(expense.id, TransactionUpdate(subcategory_id=seed_data["sub_salario_id"]))

    # 3. No se puede desmarcar is_reimbursable mientras tenga reembolsos
    with pytest.raises(ValueError, match="desmarcar este gasto como compartido"):
        repo.update_transaction(expense.id, TransactionUpdate(is_reimbursable=False))

    # 4. Sí se puede ajustar el gasto a 75 € (>= 60 €)
    upd_exp = repo.update_transaction(expense.id, TransactionUpdate(amount=75.0))
    assert upd_exp is not None
    assert upd_exp.amount == 75.0

    # 5. Al editar el reembolso, no puede superar los 75 € del gasto padre ni pasarse a categoría de gasto
    with pytest.raises(ValueError, match="supera el máximo disponible"):
        repo.update_transaction(reimb.id, TransactionUpdate(amount=80.0))

    with pytest.raises(ValueError, match="Ingresos Netos"):
        repo.update_transaction(reimb.id, TransactionUpdate(subcategory_id=seed_data["sub_ocio_id"]))

    # 6. Ajustar el reembolso a 45 € (<= 75 €) funciona correctamente
    upd_reimb = repo.update_transaction(reimb.id, TransactionUpdate(amount=45.0))
    assert upd_reimb is not None
    assert upd_reimb.amount == 45.0


def test_mobile_catalog_frequent_tags_and_search_by_tag(db_session, seed_data):
    """El catálogo móvil expone frequent_tags ordenadas por uso y search_transactions filtra por #etiqueta."""
    repo = SQLiteRepository(db_session)
    today = datetime.date.today()

    repo.create_transaction(
        TransactionCreate(
            date=today,
            subcategory_id=seed_data["sub_ocio_id"],
            amount=35.0,
            description="Cena Pasta #viaje-roma #amigos",
        )
    )
    repo.create_transaction(
        TransactionCreate(
            date=today,
            subcategory_id=seed_data["sub_alquiler_id"],
            amount=120.0,
            description="Hotel Roma",
            tags=["#viaje-roma"],
        )
    )
    repo.create_transaction(
        TransactionCreate(
            date=today,
            subcategory_id=seed_data["sub_ocio_id"],
            amount=15.0,
            description="Regalo primo",
            tags=["#navidad"],
        )
    )

    catalog = get_mobile_catalog(db_session)
    assert catalog.frequent_tags[0] == "#viaje-roma"
    assert "#amigos" in catalog.frequent_tags
    assert "#navidad" in catalog.frequent_tags

    res_with_hash = search_transactions(db_session, query_text="#viaje-roma")
    assert res_with_hash.total_found == 2
    assert all("#viaje-roma" in item.tags for item in res_with_hash.items)

    res_without_hash = search_transactions(db_session, query_text="viaje-roma")
    assert res_without_hash.total_found == 2
