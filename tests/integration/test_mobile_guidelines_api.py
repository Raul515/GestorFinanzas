"""Pruebas de integración REST Móvil para Pautas Deterministas y Barrido de Cierre (Spec 024 - Fase 1)."""

import datetime
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.domain.models import (
    budgets as pres_models,
    categories as cat_models,
    emergency_fund as ef_models,
    transactions as tx_models,
)
from backend.services.mobile import guidelines_mobile_service
from backend.services.mobile_sync_service import MobileSyncService


def _mobile_headers() -> dict[str, str]:
    token = MobileSyncService().get_or_create_pairing_token()
    return {"X-Mobile-Pairing-Token": token}


def _seed_past_month_surplus(db_session: Session, seed_data: dict[str, int], month_key: str = "2025-10") -> None:
    """Siembra un ciclo pasado cerrado con 2000 € ingreso, 600 € necesidades y 400 € deseos (1000 € sin asignar)."""
    db_session.add(
        ef_models.EmergencyFund(
            target_amount=1800.0,
            current_balance=2000.0,
            target_months=3,
            is_completed=True,
        )
    )
    db_session.add(
        pres_models.MonthlyBudget(
            month=month_key,
            subcategory_id=seed_data["sub_salario_id"],
            amount=2000.0,
        )
    )
    db_session.add(
        pres_models.MonthlyBudget(
            month=month_key,
            subcategory_id=seed_data["sub_alquiler_id"],
            amount=600.0,
        )
    )
    db_session.add(
        tx_models.Transaction(
            date=datetime.date(2025, 10, 12),
            subcategory_id=seed_data["sub_ocio_id"],
            amount=400.0,
            description="Cenas octubre",
        )
    )
    db_session.commit()


def test_mobile_guidelines_endpoints_require_pairing_token(client: TestClient):
    """Todos los endpoints /api/mobile/guidelines* deben exigir X-Mobile-Pairing-Token (403 sin token)."""
    assert client.get("/api/mobile/guidelines").status_code == 403
    assert client.post("/api/mobile/guidelines/sweep", json={"month_key": "2025-10", "amount": 50.0}).status_code == 403
    assert client.post(
        "/api/mobile/guidelines/apply-strategy",
        json={"month_key": "2025-10", "strategy_type": "FIRE", "savings_allocations": [], "wants_allocations": []},
    ).status_code == 403
    assert client.post(
        "/api/mobile/guidelines/revert-strategy",
        json={"month_key": "2025-10", "scenario_type": "MONTH_END_SWEEP"},
    ).status_code == 403
    assert client.post(
        "/api/mobile/guidelines/compensate-deficit",
        json={"month_key": "2025-10", "action_type": "WANTS_TARGET_COMPENSATION_NEXT_MONTH", "amount": 25.0},
    ).status_code == 403
    assert client.delete("/api/mobile/guidelines/target-adjustments/999").status_code == 403


def test_mobile_guidelines_summary_badge_sweep_margin_accumulation_and_revert(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Valida SSOT en /summary + /guidelines, barrido dejando margen, exceso 400, applied_strategy_id y reversión."""
    _seed_past_month_surplus(db_session, seed_data, month_key="2025-10")
    headers = _mobile_headers()

    # 1. /api/mobile/summary incluye guidelines_badge sin peticiones extra
    sum_res = client.get("/api/mobile/summary", params={"month": "2025-10"}, headers=headers)
    assert sum_res.status_code == 200
    sum_data = sum_res.json()
    badge = sum_data["guidelines_badge"]
    assert badge is not None
    assert badge["is_sweep_allowed"] is True
    assert badge["is_sweep_ready"] is True
    assert badge["unassigned_amount"] == 1000.0
    assert badge["has_applied_sweep"] is False

    # 2. /api/mobile/guidelines devuelve el informe completo + catálogos
    g_res = client.get("/api/mobile/guidelines", params={"month": "2025-10"}, headers=headers)
    assert g_res.status_code == 200
    g_data = g_res.json()
    assert g_data["is_past_cycle"] is True
    assert g_data["is_sweep_allowed"] is True
    assert g_data["is_sweep_ready"] is True
    assert g_data["report"]["real_income"] == 2000.0
    assert g_data["report"]["real_needs"] == 600.0
    assert g_data["report"]["real_wants"] == 400.0
    assert g_data["report"]["unassigned_amount"] == 1000.0
    assert g_data["emergency_fund_subcategory_id"] == seed_data["sub_emergencia_id"]
    assert any(s["id"] == seed_data["sub_emergencia_id"] for s in g_data["savings_subcategories"])

    # 3. Rechaza barrido que exceda el saldo Sin Asignar disponible
    over_res = client.post(
        "/api/mobile/guidelines/sweep",
        json={
            "month_key": "2025-10",
            "amount": 1050.0,
            "target_subcategory_id": seed_data["sub_emergencia_id"],
            "mode": "DEFAULT_SAVINGS",
        },
        headers=headers,
    )
    assert over_res.status_code == 400
    assert "supera el saldo Sin Asignar" in over_res.json()["detail"]

    # 4. Barrido parcial dejando 50 € de margen (barre 950 €)
    sw1 = client.post(
        "/api/mobile/guidelines/sweep",
        json={
            "month_key": "2025-10",
            "amount": 950.0,
            "target_subcategory_id": seed_data["sub_emergencia_id"],
            "mode": "DEFAULT_SAVINGS",
        },
        headers=headers,
    )
    assert sw1.status_code == 200
    assert sw1.json()["amount_swept"] == 950.0
    assert sw1.json()["new_emergency_fund_balance"] == 2950.0

    # 5. Segundo barrido con los 50 € restantes (se acumula en el mismo MONTH_END_SWEEP)
    sw2 = client.post(
        "/api/mobile/guidelines/sweep",
        json={
            "month_key": "2025-10",
            "amount": 50.0,
            "target_subcategory_id": seed_data["sub_emergencia_id"],
            "mode": "DEFAULT_SAVINGS",
        },
        headers=headers,
    )
    assert sw2.status_code == 200
    assert sw2.json()["new_emergency_fund_balance"] == 3000.0

    # 6. /api/mobile/summary refleja applied_strategy_id en las transacciones de barrido y badge actualizado
    sum_after = client.get("/api/mobile/summary", params={"month": "2025-10"}, headers=headers).json()
    assert sum_after["guidelines_badge"]["has_applied_sweep"] is True
    assert sum_after["guidelines_badge"]["applied_sweep_amount"] == 1000.0
    assert sum_after["guidelines_badge"]["is_sweep_ready"] is False
    pauta_txs = [t for t in sum_after["transactions"] if t.get("applied_strategy_id") is not None]
    assert len(pauta_txs) == 2

    # 7. Revertir MONTH_END_SWEEP deshace ambos barridos acumulados y restaura el Fondo de Emergencia
    rev_res = client.post(
        "/api/mobile/guidelines/revert-strategy",
        json={"month_key": "2025-10", "scenario_type": "MONTH_END_SWEEP"},
        headers=headers,
    )
    assert rev_res.status_code == 200
    rev_data = rev_res.json()
    assert rev_data["success"] is True
    assert rev_data["transactions_reverted"] == 2
    assert rev_data["emergency_fund_reverted"] == 1000.0

    sum_reverted = client.get("/api/mobile/summary", params={"month": "2025-10"}, headers=headers).json()
    assert sum_reverted["guidelines_badge"]["has_applied_sweep"] is False
    assert sum_reverted["guidelines_badge"]["unassigned_amount"] == 1000.0


def test_mobile_sweep_blocked_outside_five_day_window_option_4a(
    db_session: Session,
    seed_data: dict[str, int],
):
    """Opción 4A: fuera de los últimos 5 días del ciclo actual, execute_mobile_sweep lanza ValueError con DD/MM/AAAA."""
    _seed_past_month_surplus(db_session, seed_data, month_key="2026-06")
    from backend.domain.schemas.guidelines import SweepRequest

    # A día 10/06/2026, el cierre de 2026-06 (30/06) abre ventana el 25/06/2026 -> 15 días restantes
    mid_month = datetime.date(2026, 6, 10)
    state = guidelines_mobile_service.get_mobile_monthly_guidelines(
        db_session, month_key="2026-06", today=mid_month
    )
    assert state.is_sweep_allowed is False
    assert state.is_sweep_ready is False
    assert state.sweep_window_start_date == "2026-06-25"
    assert state.days_until_sweep_window == 15

    req = SweepRequest(
        month_key="2026-06",
        amount=100.0,
        target_subcategory_id=seed_data["sub_emergencia_id"],
        mode="DEFAULT_SAVINGS",
    )
    try:
        guidelines_mobile_service.execute_mobile_sweep(db_session, req, today=mid_month)
        assert False, "Debía rechazar el barrido fuera de ventana de 5 días"
    except ValueError as exc:
        assert "25/06/2026" in str(exc)

    # A día 25/06/2026 (exactamente a 5 días del 30/06), sí se permite barrer
    window_open = datetime.date(2026, 6, 25)
    state_open = guidelines_mobile_service.get_mobile_monthly_guidelines(
        db_session, month_key="2026-06", today=window_open
    )
    assert state_open.is_sweep_allowed is True
    assert state_open.days_until_sweep_window == 0


def test_mobile_apply_80_20_multi_reserve_and_deficit_compensation(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Valida estrategia 80/20 multi-hucha de Deseos, bloqueo 400 en ocio efímero, y ajuste/borrado de Tope 30%."""
    _seed_past_month_surplus(db_session, seed_data, month_key="2025-11")
    headers = _mobile_headers()

    # Crear 2 huchas de Deseos elegibles
    cat_wants = db_session.query(cat_models.Category).filter(cat_models.Category.id == seed_data["cat_deseos_id"]).first()
    assert cat_wants is not None
    sub_hucha_ocio = cat_models.Subcategory(category_id=cat_wants.id, name="Hucha de Ocio")
    sub_fondo_viajes = cat_models.Subcategory(category_id=cat_wants.id, name="Fondo para Viajes y Vacaciones")
    db_session.add_all([sub_hucha_ocio, sub_fondo_viajes])
    db_session.commit()

    g_res = client.get("/api/mobile/guidelines", params={"month": "2025-11"}, headers=headers)
    assert g_res.status_code == 200
    reserve_ids = {s["id"] for s in g_res.json()["reserve_wants_subcategories"]}
    assert sub_hucha_ocio.id in reserve_ids
    assert sub_fondo_viajes.id in reserve_ids
    assert seed_data["sub_ocio_id"] not in reserve_ids

    # 1. Ocio efímero en 80/20 debe fallar con HTTP 400
    bad_res = client.post(
        "/api/mobile/guidelines/apply-strategy",
        json={
            "month_key": "2025-11",
            "strategy_type": "HYBRID_80_20",
            "is_partial": False,
            "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 320.0}],
            "wants_allocations": [{"subcategory_id": seed_data["sub_ocio_id"], "amount": 80.0, "percentage": 20.0}],
        },
        headers=headers,
    )
    assert bad_res.status_code == 400

    # 2. Divisor multi-hucha válido (10% + 10% sobre 2 huchas de Deseos)
    ok_res = client.post(
        "/api/mobile/guidelines/apply-strategy",
        json={
            "month_key": "2025-11",
            "strategy_type": "HYBRID_80_20",
            "is_partial": False,
            "savings_allocations": [{"subcategory_id": seed_data["sub_emergencia_id"], "amount": 320.0}],
            "wants_allocations": [
                {"subcategory_id": sub_hucha_ocio.id, "amount": 40.0, "percentage": 10.0},
                {"subcategory_id": sub_fondo_viajes.id, "amount": 40.0, "percentage": 10.0},
            ],
        },
        headers=headers,
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["transactions_created"] == 3

    # 3. Compensar déficit sobre Tope Global 30% en M+1 y luego anularlo
    comp_res = client.post(
        "/api/mobile/guidelines/compensate-deficit",
        json={
            "month_key": "2025-11",
            "action_type": "WANTS_TARGET_COMPENSATION_NEXT_MONTH",
            "amount": 45.0,
        },
        headers=headers,
    )
    assert comp_res.status_code == 200
    comp_data = comp_res.json()
    assert comp_data["target_adjusted"] is True
    assert comp_data["target_month"] == "2025-12"
    adj_id = comp_data["adjustment_id"]
    assert adj_id is not None

    g_after = client.get("/api/mobile/guidelines", params={"month": "2025-11"}, headers=headers).json()
    assert g_after["next_month_target_adjustments"]["wants_adjustment"] == 45.0

    del_res = client.delete(f"/api/mobile/guidelines/target-adjustments/{adj_id}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    g_cleaned = client.get("/api/mobile/guidelines", params={"month": "2025-11"}, headers=headers).json()
    assert g_cleaned["next_month_target_adjustments"]["wants_adjustment"] == 0.0


def test_mobile_create_funds_custom_split_sweep_and_principle_8(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Spec 024 Fase 3: alta de huchas móvil en 3 bloques, reparto CUSTOM_SPLIT, Principio 8 y reversión atómica."""
    _seed_past_month_surplus(db_session, seed_data, month_key="2025-10")
    headers = _mobile_headers()

    # 1. Crear huchas sin keyword en NEEDS y WANTS desde el endpoint móvil
    r_needs = client.post(
        "/api/mobile/personal-funds",
        json={"name": "Taller y Revisión", "block": "NEEDS", "target_amount": 500.0},
        headers=headers,
    )
    assert r_needs.status_code == 200
    needs_fund = r_needs.json()
    assert needs_fund["category_block"] == "NEEDS"

    r_wants = client.post(
        "/api/mobile/personal-funds",
        json={"name": "Escapada 2027", "block": "WANTS", "target_amount": 800.0},
        headers=headers,
    )
    assert r_wants.status_code == 200
    wants_fund = r_wants.json()
    assert wants_fund["category_block"] == "WANTS"

    # 2. Comprobar presencia en all_fund_subcategories y campos nuevos de aviso preventivo
    g_data = client.get("/api/mobile/guidelines", params={"month": "2025-10"}, headers=headers).json()
    assert g_data["unassigned_percentage"] == 50.0
    assert g_data["has_any_applied_guideline"] is False
    all_funds = {f["id"]: f for f in g_data["all_fund_subcategories"]}
    assert all_funds[needs_fund["subcategory_id"]]["block"] == "NEEDS"
    assert all_funds[needs_fund["subcategory_id"]]["is_eligible_fund"] is True
    assert all_funds[wants_fund["subcategory_id"]]["block"] == "WANTS"
    assert all_funds[wants_fund["subcategory_id"]]["is_eligible_fund"] is True

    # 3. Principio 8: con FE incompleto (< 3 meses), no permite repartir barrido hacia WANTS
    ef_row = db_session.query(ef_models.EmergencyFund).first()
    if ef_row:
        ef_row.current_balance = 0.0
        ef_row.is_completed = False
    db_session.commit()

    blocked = client.post(
        "/api/mobile/guidelines/sweep",
        json={
            "month_key": "2025-10",
            "amount": 200.0,
            "mode": "CUSTOM_SPLIT",
            "allocations": [
                {"subcategory_id": seed_data["sub_emergencia_id"], "amount": 100.0, "percentage": 50.0},
                {"subcategory_id": wants_fund["subcategory_id"], "amount": 100.0, "percentage": 50.0},
            ],
        },
        headers=headers,
    )
    assert blocked.status_code == 400

    # 4. CUSTOM_SPLIT 50/50 entre Ahorro (FE) y Necesidades (Taller y Revisión) SÍ permitido
    ok_sweep = client.post(
        "/api/mobile/guidelines/sweep",
        json={
            "month_key": "2025-10",
            "amount": 200.0,
            "mode": "CUSTOM_SPLIT",
            "allocations": [
                {"subcategory_id": seed_data["sub_emergencia_id"], "amount": 100.0, "percentage": 50.0},
                {"subcategory_id": needs_fund["subcategory_id"], "amount": 100.0, "percentage": 50.0},
            ],
        },
        headers=headers,
    )
    assert ok_sweep.status_code == 200

    g_after = client.get("/api/mobile/guidelines", params={"month": "2025-10"}, headers=headers).json()
    sw_applied = g_after["report"]["applied_strategies"]["MONTH_END_SWEEP"]
    assert sw_applied["strategy_type"] == "CUSTOM_SPLIT"
    assert sw_applied["split_config"]["savings"][0]["amount"] == 100.0
    assert sw_applied["split_config"]["needs"][0]["subcategory_id"] == needs_fund["subcategory_id"]
    assert sw_applied["split_config"]["needs"][0]["amount"] == 100.0

    # Verificar sync de EmergencyFund y saldo de Hucha NEEDS
    db_session.expire_all()
    ef_after = db_session.query(ef_models.EmergencyFund).first()
    assert ef_after is not None and ef_after.current_balance == 100.0
    pf_overview = client.get("/api/mobile/personal-funds", headers=headers).json()
    assert pf_overview["total_needs_reserves"] == 100.0

    # 5. Reversión atómica completa de MONTH_END_SWEEP
    rev = client.post(
        "/api/mobile/guidelines/revert-strategy",
        json={"month_key": "2025-10", "scenario_type": "MONTH_END_SWEEP"},
        headers=headers,
    )
    assert rev.status_code == 200
    db_session.expire_all()
    ef_reverted = db_session.query(ef_models.EmergencyFund).first()
    assert ef_reverted is not None and ef_reverted.current_balance == 0.0
    pf_reverted = client.get("/api/mobile/personal-funds", headers=headers).json()
    assert pf_reverted["total_needs_reserves"] == 0.0


def test_mobile_delete_personal_fund_hides_from_catalog_and_guidelines(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Spec 024 RF-7: DELETE /api/mobile/personal-funds/{id} requiere token y oculta huchas archivadas en catálogo y pautas."""
    _seed_past_month_surplus(db_session, seed_data, month_key="2025-10")
    headers = _mobile_headers()

    assert client.delete("/api/mobile/personal-funds/999").status_code == 403

    created = client.post(
        "/api/mobile/personal-funds",
        json={"name": "Escapada Temp", "block": "NEEDS"},
        headers=headers,
    ).json()
    fid = created["subcategory_id"]
    today_iso = datetime.date.today().isoformat()

    # Con movimiento + retirada a 0 € -> archivo lógico desde móvil
    assert client.post(
        "/transactions/",
        json={"date": today_iso, "amount": 50.0, "description": "Aporte temp", "subcategory_id": fid},
    ).status_code in (200, 201)
    assert client.post(
        f"/personal-funds/{fid}/withdraw",
        json={"amount": 50.0, "movement_date": today_iso, "description": "Vaciar temp"},
    ).status_code == 200

    del_res = client.delete(f"/api/mobile/personal-funds/{fid}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted_mode"] == "ARCHIVED"

    # Desaparece de catálogo móvil y de all_fund_subcategories en guidelines
    cat_ids = {s["id"] for s in client.get("/api/mobile/catalog", headers=headers).json()["personal_subcategories"]}
    assert fid not in cat_ids
    g_ids = {
        s["id"]
        for s in client.get("/api/mobile/guidelines", params={"month": "2025-10"}, headers=headers).json()["all_fund_subcategories"]
    }
    assert fid not in g_ids
    pf_ids = {f["subcategory_id"] for f in client.get("/api/mobile/personal-funds", headers=headers).json()["funds"]}
    assert fid not in pf_ids
