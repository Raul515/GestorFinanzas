"""
Pruebas de integración API para Spec 018 Fase 1:
- Endpoints /budgets/{month} y /budgets/bulk (mark_custom_full, propagate_base_diff_to_current)
- Validación HTTP 400 en /guidelines/compensate-deficit sobre subcategorías sin presupuesto suficiente
- Respaldo automático sobre Tope Global 30% y CRUD /guidelines/target-adjustments/{month}
"""

import datetime
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.domain.models import budgets as pres_models


def test_api_budgets_bulk_custom_full_and_base_diff_propagation(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Verifica el flujo completo de endpoints /budgets/bulk y consultas por mes."""
    today = datetime.date.today()
    curr_ym = today.strftime("%Y-%m")
    next_year = today.year + 1
    future_ym = f"{next_year}-01"

    # 1. Guardar BASE inicial
    res_base = client.post(
        "/budgets/bulk",
        json=[
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 0.0},
        ],
    )
    assert res_base.status_code == 200

    # 2. Consultar un mes futuro no personalizado devuelve [] (sin fusión fantasma de BASE)
    res_fut = client.get(f"/budgets/{future_ym}")
    assert res_fut.status_code == 200
    assert res_fut.json() == []

    # 3. Guardar personalizado en curr_ym cambiando Alquiler = 850 y Ocio = 0 (CUSTOM_FULL)
    res_curr = client.post(
        "/budgets/bulk?mark_custom_full=true",
        json=[
            {"month": curr_ym, "subcategory_id": seed_data["sub_alquiler_id"], "amount": 850.0},
            {"month": curr_ym, "subcategory_id": seed_data["sub_ocio_id"], "amount": 0.0},
        ],
    )
    assert res_curr.status_code == 200

    # 4. Editar BASE modificando solo Ocio (0 -> 40) con propagate_base_diff_to_current=true
    res_diff = client.post(
        "/budgets/bulk?propagate_base_diff_to_current=true",
        json=[
            {"month": "BASE", "subcategory_id": seed_data["sub_alquiler_id"], "amount": 700.0},
            {"month": "BASE", "subcategory_id": seed_data["sub_ocio_id"], "amount": 40.0},
        ],
    )
    assert res_diff.status_code == 200

    res_curr_after = client.get(f"/budgets/{curr_ym}")
    curr_map = {item["subcategory_id"]: item["amount"] for item in res_curr_after.json()}
    assert curr_map[seed_data["sub_ocio_id"]] == 40.0
    assert curr_map[seed_data["sub_alquiler_id"]] == 850.0


def test_api_compensate_deficit_rejects_insufficient_subcat_and_adjusts_30_pct(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Verifica rechazo HTTP 400 al recortar subcategoría en 0 € y respaldo sobre Tope 30% en M+1."""
    db_session.add_all(
        [
            pres_models.MonthlyBudget(month="BASE", subcategory_id=seed_data["sub_ocio_id"], amount=0.0),
            pres_models.MonthlyBudget(month="BASE", subcategory_id=seed_data["sub_hucha_ocio_id"], amount=20.0),
        ]
    )
    db_session.commit()

    # 1. Consultar /guidelines/monthly para 2026-12 con exceso de 40 €: ninguna subcat elegible ([])
    rep_res = client.post(
        "/guidelines/monthly",
        json={
            "month_key": "2026-12",
            "month_name": "Diciembre",
            "real_income": 2000.0,
            "budget_income": 2000.0,
            "real_needs": 1000.0,
            "real_wants": 640.0,
            "real_savings": 400.0,
        },
    )
    assert rep_res.status_code == 200
    rep_data = rep_res.json()
    wants_def = next(i for i in rep_data["guidelines"] if i["scenario_type"] == "WANTS_DEFICIT")
    assert wants_def["eligible_compensation_subcategories"] == []

    # 2. Intentar compensar sobre Ocio (0 €) -> HTTP 400
    bad_res = client.post(
        "/guidelines/compensate-deficit",
        json={
            "month_key": "2026-12",
            "action_type": "WANTS_COMPENSATION_NEXT_MONTH",
            "amount": 40.0,
            "target_subcategory_id": seed_data["sub_ocio_id"],
        },
    )
    assert bad_res.status_code == 400
    assert "insuficiente" in bad_res.json()["detail"].lower()

    # 3. Compensar sobre el Tope Global del 30% en 2027-01
    ok_res = client.post(
        "/guidelines/compensate-deficit",
        json={
            "month_key": "2026-12",
            "action_type": "WANTS_TARGET_COMPENSATION_NEXT_MONTH",
            "amount": 40.0,
        },
    )
    assert ok_res.status_code == 200
    ok_data = ok_res.json()
    assert ok_data["target_adjusted"] is True
    assert ok_data["target_adjustment_amount"] == 40.0
    adj_id = ok_data["adjustment_id"]

    # 4. Consultar ajustes activos de 2027-01 y evaluar 2027-01
    adj_res = client.get("/guidelines/target-adjustments/2027-01")
    assert adj_res.status_code == 200
    assert adj_res.json()["wants_adjustment"] == 40.0
    assert len(adj_res.json()["items"]) == 1

    jan_rep = client.post(
        "/guidelines/monthly",
        json={
            "month_key": "2027-01",
            "month_name": "Enero",
            "real_income": 2000.0,
            "budget_income": 2000.0,
            "real_needs": 1000.0,
            "real_wants": 570.0,
            "real_savings": 400.0,
        },
    )
    assert jan_rep.status_code == 200
    jan_json = jan_rep.json()
    assert jan_json["wants_target_adjustment"] == 40.0
    assert jan_json["effective_target_wants"] == 560.0

    # 5. Eliminar ajuste compensatorio
    del_res = client.delete(f"/guidelines/target-adjustments/{adj_id}")
    assert del_res.status_code == 200
    assert client.get("/guidelines/target-adjustments/2027-01").json()["wants_adjustment"] == 0.0
