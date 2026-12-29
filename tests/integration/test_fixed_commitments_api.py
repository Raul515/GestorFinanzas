"""Pruebas de integración REST (PC y Móvil) para Compromisos Fijos y Onboarding (Spec 023 - Fase 1)."""

import datetime
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.domain.models import categories as cat_models
from backend.services.backup_service import ESSENTIAL_TABLES
from backend.services.mobile_sync_service import MobileSyncService


def test_fixed_commitments_essential_tables_registered():
    """Las dos nuevas tablas de Spec 023 deben figurar en ESSENTIAL_TABLES para backups seguros."""
    assert "fixed_commitment_templates" in ESSENTIAL_TABLES
    assert "monthly_fixed_commitments" in ESSENTIAL_TABLES


def test_pc_fixed_commitments_onboarding_crud_and_monthly_edit(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Flujo completo REST PC: estado vacío -> onboarding -> CRUD plantillas -> ajuste de ciclo -> reset."""
    curr_ym = datetime.date.today().strftime("%Y-%m")

    # 1. Estado inicial vacío
    st_res = client.get("/fixed-commitments/status")
    assert st_res.status_code == 200
    assert st_res.json()["is_onboarding_pending"] is True

    # 2. Preview de cambio de ciclo
    prev_res = client.get("/fixed-commitments/cycle-preview", params={"cycle_start_day": 1})
    assert prev_res.status_code == 200
    assert prev_res.json()["requested_cycle_start_day"] == 1

    # 3. Guardar Onboarding con entradas ilimitadas y día opcional
    ob_res = client.post(
        "/fixed-commitments/onboarding",
        json={
            "cycle_start_day": 1,
            "items": [
                {
                    "name": "Nómina Principal",
                    "subcategory_id": seed_data["sub_salario_id"],
                    "amount": 1950.0,
                    "charge_day": 1,
                },
                {
                    "name": "Alquiler",
                    "subcategory_id": seed_data["sub_alquiler_id"],
                    "amount": 600.0,
                    "charge_day": 2,
                },
                {
                    "name": "Gimnasio",
                    "subcategory_id": seed_data["sub_ocio_id"],
                    "amount": 35.0,
                    "charge_day": 10,
                },
            ],
            "emergency_fund_balance": 1500.0,
            "emergency_fund_target_months": 3,
            "apply_to_current_cycle": True,
        },
    )
    assert ob_res.status_code == 200
    ob_data = ob_res.json()
    assert ob_data["success"] is True
    assert ob_data["status"]["is_onboarding_pending"] is False
    assert ob_data["status"]["emergency_fund_balance"] == 1500.0

    # 4. Crear nueva plantilla fija y propagarla al ciclo en curso
    cr_res = client.post(
        "/fixed-commitments/templates",
        json={
            "name": "Internet Fibra",
            "subcategory_id": seed_data["sub_alquiler_id"],
            "amount": 29.90,
            "charge_day": 8,
            "propagate_to_current_cycle": True,
        },
    )
    assert cr_res.status_code == 201
    fibra_id = cr_res.json()["id"]

    # 5. Consultar listado mensual y editar importe de Alquiler solo en este mes
    m_res = client.get(f"/fixed-commitments/monthly/{curr_ym}")
    assert m_res.status_code == 200
    m_data = m_res.json()
    assert m_data["total_income"] == 1950.0
    assert m_data["total_needs"] == 629.90
    alquiler_item = next(i for i in m_data["items"] if i["name"] == "Alquiler")
    assert alquiler_item["due_date"] == f"{curr_ym}-02"

    patch_res = client.patch(
        f"/fixed-commitments/monthly/{alquiler_item['id']}",
        json={"amount": 650.0},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["amount"] == 650.0
    assert patch_res.json()["is_modified_from_template"] is True

    # 6. Restablecer a valor de plantilla
    rst_res = client.post(f"/fixed-commitments/monthly/{alquiler_item['id']}/reset")
    assert rst_res.status_code == 200
    assert rst_res.json()["amount"] == 600.0
    assert rst_res.json()["is_modified_from_template"] is False

    # 7. Pausar y borrar Fibra
    upd_res = client.put(
        f"/fixed-commitments/templates/{fibra_id}",
        json={"is_active": False, "propagate_to_current_cycle": True},
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["is_active"] is False

    del_res = client.delete(f"/fixed-commitments/templates/{fibra_id}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True


def test_subcategory_delete_blocked_when_linked_to_fixed_commitment(
    client: TestClient,
    db_session: Session,
    seed_data: dict[str, int],
):
    """Eliminar una subcategoría personalizada con una partida fija vinculada devuelve HTTP 409."""
    custom_sub = cat_models.Subcategory(name="Streaming Custom", category_id=seed_data["cat_deseos_id"])
    db_session.add(custom_sub)
    db_session.commit()

    cr_res = client.post(
        "/fixed-commitments/templates",
        json={
            "name": "Disney+",
            "subcategory_id": custom_sub.id,
            "amount": 9.99,
            "propagate_to_current_cycle": False,
        },
    )
    assert cr_res.status_code == 201

    usage_res = client.get(f"/categories/subcategories/{custom_sub.id}/usage")
    assert usage_res.status_code == 200
    assert usage_res.json()["fixed_commitments_count"] == 1
    assert usage_res.json()["can_delete"] is False

    del_res = client.delete(f"/categories/subcategories/{custom_sub.id}")
    assert del_res.status_code == 409
    assert "partidas fijas" in del_res.json()["detail"].lower()


def test_mobile_fixed_commitments_auth_and_summary_integration(
    client: TestClient,
    seed_data: dict[str, int],
):
    """Los endpoints móviles exigen X-Mobile-Pairing-Token y /api/mobile/summary expone fijos + onboarding."""
    curr_ym = datetime.date.today().strftime("%Y-%m")
    token = MobileSyncService().get_or_create_pairing_token()
    headers = {"X-Mobile-Pairing-Token": token}

    # Sin token -> 403
    assert client.get("/api/mobile/fixed-commitments/status").status_code == 403
    assert client.get("/api/mobile/fixed-commitments/templates").status_code == 403

    # Con token -> onboarding pendiente en /status y /summary
    st_res = client.get("/api/mobile/fixed-commitments/status", headers=headers)
    assert st_res.status_code == 200
    assert st_res.json()["is_onboarding_pending"] is True

    sum_empty = client.get(f"/api/mobile/summary?month={curr_ym}", headers=headers)
    assert sum_empty.status_code == 200
    assert sum_empty.json()["is_onboarding_pending"] is True
    assert sum_empty.json()["fixed_commitments"] == []

    # Aplicar onboarding desde móvil
    ob_res = client.post(
        "/api/mobile/fixed-commitments/onboarding",
        headers=headers,
        json={
            "cycle_start_day": 1,
            "items": [
                {
                    "name": "Nómina",
                    "subcategory_id": seed_data["sub_salario_id"],
                    "amount": 1800.0,
                    "charge_day": 1,
                },
                {
                    "name": "Alquiler",
                    "subcategory_id": seed_data["sub_alquiler_id"],
                    "amount": 650.0,
                    "charge_day": 5,
                },
            ],
            "emergency_fund_balance": 900.0,
            "emergency_fund_target_months": 3,
            "apply_to_current_cycle": True,
        },
    )
    assert ob_res.status_code == 200
    assert ob_res.json()["status"]["is_onboarding_pending"] is False

    # Verificar que /api/mobile/summary incluye los fixed_commitments con due_date
    sum_filled = client.get(f"/api/mobile/summary?month={curr_ym}", headers=headers)
    assert sum_filled.status_code == 200
    s_data = sum_filled.json()
    assert s_data["is_onboarding_pending"] is False
    assert s_data["total_income"] == 1800.0
    assert len(s_data["fixed_commitments"]) == 2
    alq = next(f for f in s_data["fixed_commitments"] if f["name"] == "Alquiler")
    assert alq["due_date"] == f"{curr_ym}-05"

    # Editar importe del ciclo desde móvil
    patch_m = client.patch(
        f"/api/mobile/fixed-commitments/monthly/{alq['id']}",
        headers=headers,
        json={"amount": 680.0},
    )
    assert patch_m.status_code == 200
    assert patch_m.json()["amount"] == 680.0
