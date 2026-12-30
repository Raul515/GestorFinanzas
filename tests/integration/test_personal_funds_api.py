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


def test_create_personal_fund_custom_names_and_needs_block(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Spec 024: crear huchas sin keyword 'hucha'/'fondo' en WANTS y NEEDS con is_fund=True y total_needs_reserves."""
    res_wants = client.post(
        "/personal-funds/",
        json={"name": "Japón 2027", "block": "WANTS", "target_amount": 2500.0},
    )
    assert res_wants.status_code == 200
    wants_data = res_wants.json()
    assert wants_data["subcategory_name"] == "Japón 2027"
    assert wants_data["category_block"] == "WANTS"
    assert wants_data["target_amount"] == 2500.0

    res_needs = client.post(
        "/personal-funds/",
        json={"name": "Dentista", "block": "NEEDS", "target_amount": 400.0},
    )
    assert res_needs.status_code == 200
    needs_data = res_needs.json()
    assert needs_data["subcategory_name"] == "Dentista"
    assert needs_data["category_block"] == "NEEDS"
    assert needs_data["target_amount"] == 400.0

    # Duplicado en el mismo bloque debe devolver HTTP 400
    dup = client.post(
        "/personal-funds/",
        json={"name": "dentista", "block": "NEEDS"},
    )
    assert dup.status_code == 400

    # Verificar is_fund=True en BD y en el endpoint /categories/subcategories/
    sub_needs = db_session.get(cat_models.Subcategory, needs_data["subcategory_id"])
    assert sub_needs is not None and sub_needs.is_fund is True
    subcats_api = client.get("/categories/subcategories/").json()
    sub_api_map = {s["id"]: s for s in subcats_api}
    assert sub_api_map[wants_data["subcategory_id"]]["is_fund"] is True
    assert sub_api_map[needs_data["subcategory_id"]]["is_fund"] is True

    # Aportar 120 € a la hucha NEEDS y comprobar total_needs_reserves en overview
    today_iso = datetime.date.today().isoformat()
    assert client.post(
        "/transactions/",
        json={
            "date": today_iso,
            "amount": 120.0,
            "description": "Provisión dentista",
            "subcategory_id": needs_data["subcategory_id"],
        },
    ).status_code in (200, 201)

    overview = client.get("/personal-funds/").json()
    assert overview["total_needs_reserves"] == 120.0
    fund_ids = {f["subcategory_id"] for f in overview["funds"]}
    assert wants_data["subcategory_id"] in fund_ids
    assert needs_data["subcategory_id"] in fund_ids


def test_delete_personal_fund_hybrid_physical_archived_and_guards(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Spec 024 RF-7: blinda huchas base, exige saldo 0 y sin fijos activos, PHYSICAL sin historial y ARCHIVED con historial."""
    from backend.domain.models import fixed_commitments as fc_models

    # 1. Crear huchas base (como en fábrica) y verificar blindaje HTTP 400 + is_default_fund=True
    hucha_necesidades = cat_models.Subcategory(
        name="Hucha de Necesidades e Imprevistos",
        category_id=seed_data["cat_necesidades_id"],
        is_fund=True,
    )
    hucha_ocio = cat_models.Subcategory(
        name="Hucha de Ocio",
        category_id=seed_data["cat_deseos_id"],
        is_fund=True,
    )
    db_session.add_all([hucha_necesidades, hucha_ocio])
    db_session.commit()

    ov_base = client.get("/personal-funds/").json()
    base_by_id = {f["subcategory_id"]: f for f in ov_base["funds"]}
    assert base_by_id[seed_data["sub_emergencia_id"]]["is_default_fund"] is True
    assert base_by_id[hucha_necesidades.id]["is_default_fund"] is True
    assert base_by_id[hucha_ocio.id]["is_default_fund"] is True

    for base_id in (seed_data["sub_emergencia_id"], hucha_necesidades.id, hucha_ocio.id):
        assert client.delete(f"/personal-funds/{base_id}").status_code == 400

    # 2. Hucha de prueba recién creada sin movimientos -> borrado PHYSICAL
    tmp_res = client.post("/personal-funds/", json={"name": "Prueba Borrar", "block": "WANTS"})
    assert tmp_res.status_code == 200
    tmp_id = tmp_res.json()["subcategory_id"]
    assert tmp_res.json()["is_default_fund"] is False

    del_phys = client.delete(f"/personal-funds/{tmp_id}")
    assert del_phys.status_code == 200
    assert del_phys.json()["deleted_mode"] == "PHYSICAL"
    db_session.expire_all()
    assert db_session.get(cat_models.Subcategory, tmp_id) is None

    # 3. Bloqueo con partida fija activa en Nómina y Fijos (aun con saldo 0 €)
    fc_fund_id = client.post("/personal-funds/", json={"name": "Seguro Anual", "block": "NEEDS"}).json()["subcategory_id"]
    tpl = fc_models.FixedCommitmentTemplate(
        name="Reserva Seguro",
        subcategory_id=fc_fund_id,
        amount=0.0,
        is_active=True,
    )
    db_session.add(tpl)
    db_session.commit()
    res_fc_block = client.delete(f"/personal-funds/{fc_fund_id}")
    assert res_fc_block.status_code == 400
    assert "Nómina y Fijos" in res_fc_block.json()["detail"]

    # 4. Hucha con historial: aporte 150 € -> bloqueo saldo > 0 -> traspaso 150 € a FE -> borrado ARCHIVED
    roma_id = client.post("/personal-funds/", json={"name": "Viaje Roma", "block": "WANTS", "target_amount": 1000.0}).json()["subcategory_id"]
    today_iso = datetime.date.today().isoformat()
    assert client.post(
        "/transactions/",
        json={"date": today_iso, "amount": 150.0, "description": "Ahorro Roma", "subcategory_id": roma_id},
    ).status_code in (200, 201)

    res_bal_block = client.delete(f"/personal-funds/{roma_id}")
    assert res_bal_block.status_code == 400
    assert "150.00" in res_bal_block.json()["detail"]

    # Traspasar los 150 € a Fondo de emergencia para vaciarla
    tr_res = client.post(
        "/personal-funds/transfer",
        json={
            "from_subcategory_id": roma_id,
            "to_subcategory_id": seed_data["sub_emergencia_id"],
            "amount": 150.0,
            "movement_date": today_iso,
            "description": "Cierre Viaje Roma",
        },
    )
    assert tr_res.status_code == 200

    del_arch = client.delete(f"/personal-funds/{roma_id}")
    assert del_arch.status_code == 200
    assert del_arch.json()["deleted_mode"] == "ARCHIVED"

    # Verificar que desaparece de /personal-funds/, sus movimientos propios (TRANSFER_OUT)
    # no aparecen como "Subcategoría #XX", FE conserva los +150 € y deshacer el TRANSFER_IN
    # con contraparte archivada queda bloqueado con HTTP 400
    ov_after = client.get("/personal-funds/").json()
    active_ids = {f["subcategory_id"] for f in ov_after["funds"]}
    assert roma_id not in active_ids
    assert all(m["subcategory_id"] != roma_id for m in ov_after["movements"])
    assert all("Subcategoría #" not in m["subcategory_name"] for m in ov_after["movements"])
    fe_after = next(f for f in ov_after["funds"] if f["subcategory_id"] == seed_data["sub_emergencia_id"])
    assert fe_after["transfers_in"] == 150.0

    fe_in_mov = next(
        m
        for m in ov_after["movements"]
        if m["subcategory_id"] == seed_data["sub_emergencia_id"] and m["movement_type"] == "TRANSFER_IN"
    )
    res_undo_arch_tr = client.delete(f"/personal-funds/movements/{fe_in_mov['id']}")
    assert res_undo_arch_tr.status_code == 400
    assert "Viaje Roma" in res_undo_arch_tr.json()["detail"]

    # Verificar que una retirada de hucha archivada tampoco aparece en movements
    w_fund_id = client.post("/personal-funds/", json={"name": "Prueba Retiro", "block": "WANTS"}).json()["subcategory_id"]
    assert client.post(
        "/transactions/",
        json={"date": today_iso, "amount": 10.0, "description": "Prueba Retiro", "subcategory_id": w_fund_id},
    ).status_code in (200, 201)
    assert client.post(
        f"/personal-funds/{w_fund_id}/withdraw",
        json={"amount": 10.0, "movement_date": today_iso, "description": "Sacar prueba"},
    ).status_code == 200
    assert client.delete(f"/personal-funds/{w_fund_id}").status_code == 200
    ov_after_w = client.get("/personal-funds/").json()
    assert all(m["subcategory_id"] != w_fund_id for m in ov_after_w["movements"])

    # Verificar que la fila sigue archivada en BD y se puede crear otra hucha limpia con el mismo nombre
    db_session.expire_all()
    roma_row = db_session.get(cat_models.Subcategory, roma_id)
    assert roma_row is not None and roma_row.is_archived is True

    recreated = client.post("/personal-funds/", json={"name": "Viaje Roma", "block": "WANTS"})
    assert recreated.status_code == 200
    assert recreated.json()["subcategory_id"] != roma_id
    assert recreated.json()["available_balance"] == 0.0
