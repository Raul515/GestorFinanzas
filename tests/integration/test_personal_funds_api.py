"""
Pruebas de integración API para Spec 018 Fase 3:
- Router REST /personal-funds/* (GET, withdraw, reset, transfer, config, DELETE movement)
- Bloqueos duros HTTP 400 transversales (DELETE /transactions/{id}, revert-strategy, /budgets/ y /budgets/bulk)
- Auditoría de uso en subcategorías y presencia en ESSENTIAL_TABLES de backup_service.py
"""

import datetime
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.domain.constants import JOINT_SAVINGS_SUBCATEGORY_NAME
from backend.domain.models import categories as cat_models, emergency_fund as ef_models
from backend.services.backup_service import ESSENTIAL_TABLES


def _seed_extra_subcats(db: Session, seed_data: dict[str, int]) -> dict[str, int]:
    s_viajes = cat_models.Subcategory(name="Fondo para Viajes y Vacaciones", category_id=seed_data["cat_deseos_id"])
    s_largo = cat_models.Subcategory(name="Inversión Largo Plazo (Fondos Indexados)", category_id=seed_data["cat_ahorro_id"])
    s_conjunta = cat_models.Subcategory(name=JOINT_SAVINGS_SUBCATEGORY_NAME, category_id=seed_data["cat_ahorro_id"])
    db.add_all([s_viajes, s_largo, s_conjunta])
    db.commit()
    return {
        **seed_data,
        "sub_viajes_id": s_viajes.id,
        "sub_largo_id": s_largo.id,
        "sub_conjunta_id": s_conjunta.id,
    }


def test_personal_funds_api_crud_transfer_goal_and_ef_warning(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Verifica todos los endpoints de /personal-funds/ y la alerta constitucional en Fondo de Emergencia."""
    ids = _seed_extra_subcats(db_session, seed_data)
    today = datetime.date.today()
    curr_ym = today.strftime("%Y-%m")

    ef = ef_models.EmergencyFund(current_balance=2500.0, target_months=3, target_amount=3000.0, is_completed=False)
    db_session.add(ef)
    db_session.commit()

    # Aportar 1000 € de Alquiler (meta EF = 3000 €), 600 € a EF (total EF = 3100 €) y 400 € a Largo Plazo
    assert client.post(
        "/budgets/bulk",
        json=[
            {"month": curr_ym, "subcategory_id": ids["sub_alquiler_id"], "amount": 1000.0},
            {"month": curr_ym, "subcategory_id": ids["sub_emergencia_id"], "amount": 600.0},
        ],
    ).status_code == 200
    assert client.post(
        "/transactions/",
        json={
            "date": today.isoformat(),
            "subcategory_id": ids["sub_largo_id"],
            "amount": 400.0,
            "description": "Indexados",
        },
    ).status_code == 200

    # 1. GET /personal-funds/ excluye Cuenta Conjunta
    ov_res = client.get("/personal-funds/")
    assert ov_res.status_code == 200
    ov = ov_res.json()
    fund_ids = {f["subcategory_id"] for f in ov["funds"]}
    assert ids["sub_conjunta_id"] not in fund_ids
    assert ids["sub_emergencia_id"] in fund_ids
    assert ids["sub_viajes_id"] in fund_ids

    # 2. PUT /config (meta objetivo)
    cfg_res = client.put(f"/personal-funds/{ids['sub_viajes_id']}/config", json={"target_amount": 1000.0})
    assert cfg_res.status_code == 200
    assert cfg_res.json()["target_amount"] == 1000.0

    # 3. POST /transfer (Largo Plazo -> Viajes = 250 €)
    tr_res = client.post(
        "/personal-funds/transfer",
        json={
            "from_subcategory_id": ids["sub_largo_id"],
            "to_subcategory_id": ids["sub_viajes_id"],
            "amount": 250.0,
            "description": "Reserva vacaciones",
        },
    )
    assert tr_res.status_code == 200
    assert tr_res.json()["updated_balance"] == 150.0
    tr_mov_id = tr_res.json()["movement_id"]

    # 4. POST /withdraw en Viajes = 100 € -> queda 150 € -> deshacer traspaso debe dar HTTP 400
    w_res = client.post(
        f"/personal-funds/{ids['sub_viajes_id']}/withdraw",
        json={"amount": 100.0, "description": "Billetes"},
    )
    assert w_res.status_code == 200
    assert w_res.json()["updated_balance"] == 150.0

    bad_undo_tr = client.delete(f"/personal-funds/movements/{tr_mov_id}")
    assert bad_undo_tr.status_code == 400

    # 5. POST /reset en Viajes -> 0.0 €
    r_res = client.post(f"/personal-funds/{ids['sub_viajes_id']}/reset", json={})
    assert r_res.status_code == 200
    assert r_res.json()["updated_balance"] == 0.0

    # 6. Retirar 500 € del Fondo de Emergencia (3100 -> 2600 € < 3000 €) -> alerta Principio 8
    ef_w_res = client.post(
        f"/personal-funds/{ids['sub_emergencia_id']}/withdraw",
        json={"amount": 500.0, "description": "Emergencia médica"},
    )
    assert ef_w_res.status_code == 200
    assert ef_w_res.json()["updated_balance"] == 2600.0
    assert ef_w_res.json()["emergency_fund_warning"] is not None
    assert "Principio 8" in ef_w_res.json()["emergency_fund_warning"]

    # 7. DELETE movimiento inexistente -> HTTP 404
    assert client.delete("/personal-funds/movements/999999").status_code == 404


def test_http_400_guards_on_tx_delete_revert_strategy_and_budget_reduction(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """RF-9: Bloquea con HTTP 400 el borrado de Tx, reversión de pauta y rebaja presupuestaria si dejan saldo < 0."""
    ids = _seed_extra_subcats(db_session, seed_data)
    today = datetime.date.today()
    curr_ym = today.strftime("%Y-%m")

    # A. Transacción directa en Viajes = 300 € -> retirar 200 € -> borrar Tx debe dar HTTP 400
    tx_res = client.post(
        "/transactions/",
        json={
            "date": today.isoformat(),
            "subcategory_id": ids["sub_viajes_id"],
            "amount": 300.0,
            "description": "Ahorro viaje",
        },
    )
    tx_id = tx_res.json()["id"]
    assert client.post(f"/personal-funds/{ids['sub_viajes_id']}/withdraw", json={"amount": 200.0}).status_code == 200

    del_tx_res = client.delete(f"/transactions/{tx_id}")
    assert del_tx_res.status_code == 400
    assert "negativo" in del_tx_res.json()["detail"].lower()

    # B. Estrategia aplicada a Largo Plazo = 400 € -> retirar 300 € -> revertir estrategia debe dar HTTP 400
    strat_res = client.post(
        "/guidelines/apply-strategy",
        json={
            "month_key": curr_ym,
            "strategy_type": "FIRE",
            "is_partial": False,
            "savings_allocations": [{"subcategory_id": ids["sub_largo_id"], "amount": 400.0}],
            "wants_allocations": [],
        },
    )
    assert strat_res.status_code == 200
    assert client.post(f"/personal-funds/{ids['sub_largo_id']}/withdraw", json={"amount": 300.0}).status_code == 200

    rev_res = client.post(
        "/guidelines/revert-strategy",
        json={"month_key": curr_ym, "scenario_type": "NEEDS_SURPLUS"},
    )
    assert rev_res.status_code == 400
    assert "negativo" in rev_res.json()["detail"].lower()

    # C. Presupuesto en Hucha de Ocio = 200 € -> retirar 150 € -> rebajar presupuesto a 10 € debe dar HTTP 400
    assert client.post(
        "/budgets/",
        json={"month": curr_ym, "subcategory_id": ids["sub_hucha_ocio_id"], "amount": 200.0},
    ).status_code == 200
    assert client.post(f"/personal-funds/{ids['sub_hucha_ocio_id']}/withdraw", json={"amount": 150.0}).status_code == 200

    bad_b1 = client.post(
        "/budgets/",
        json={"month": curr_ym, "subcategory_id": ids["sub_hucha_ocio_id"], "amount": 10.0},
    )
    assert bad_b1.status_code == 400

    bad_bulk = client.post(
        "/budgets/bulk",
        json=[{"month": curr_ym, "subcategory_id": ids["sub_hucha_ocio_id"], "amount": 0.0}],
    )
    assert bad_bulk.status_code == 400


def test_subcategory_usage_blocks_delete_with_fund_movements_and_backup_tables(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Verifica conteo de movimientos de hucha en /usage y presencia de tablas en ESSENTIAL_TABLES."""
    today = datetime.date.today()
    curr_ym = today.strftime("%Y-%m")

    sub_custom = cat_models.Subcategory(name="Hucha Moto", category_id=seed_data["cat_deseos_id"])
    db_session.add(sub_custom)
    db_session.commit()

    # Asignar presupuesto y retirar todo para que quede con 0 transacciones pero 1 movimiento en hucha
    assert client.post(
        "/budgets/",
        json={"month": curr_ym, "subcategory_id": sub_custom.id, "amount": 100.0},
    ).status_code == 200
    assert client.post(f"/personal-funds/{sub_custom.id}/withdraw", json={"amount": 100.0}).status_code == 200

    usage = client.get(f"/categories/subcategories/{sub_custom.id}/usage").json()
    assert usage["fund_movements_count"] == 1
    assert usage["can_delete"] is False

    for tbl in (
        "personal_fund_movements",
        "personal_fund_configs",
        "budget_month_initializations",
        "monthly_target_adjustments",
    ):
        assert tbl in ESSENTIAL_TABLES
