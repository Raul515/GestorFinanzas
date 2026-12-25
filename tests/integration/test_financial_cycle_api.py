"""Pruebas de integración de los endpoints /settings/financial-cycle (Spec 019 - Fase 1)."""

from fastapi.testclient import TestClient


def test_financial_cycle_api_get_preview_and_put(client: TestClient):
    """Verifica el flujo completo GET, preview, PUT y validación 422 fuera de rango 1..28."""
    # Estado inicial por defecto: día 1 (mes natural)
    r_get = client.get("/settings/financial-cycle")
    assert r_get.status_code == 200
    data = r_get.json()
    assert data["cycle_start_day"] == 1
    assert data["is_natural_month"] is True
    assert data["rules"] == []

    # Validación estricta de rango 1..28
    assert client.get("/settings/financial-cycle/preview?cycle_start_day=0").status_code == 422
    assert client.get("/settings/financial-cycle/preview?cycle_start_day=29").status_code == 422
    assert client.put("/settings/financial-cycle", json={"cycle_start_day": 31}).status_code == 422

    # Preview válido (sin mutar BD)
    r_prev = client.get("/settings/financial-cycle/preview?cycle_start_day=25")
    assert r_prev.status_code == 200
    p_data = r_prev.json()
    assert p_data["requested_cycle_start_day"] == 25
    assert p_data["effective_from_month"] is not None
    assert p_data["bridge_month_key"] is not None

    # Confirmar persistencia
    r_put = client.put("/settings/financial-cycle", json={"cycle_start_day": 25})
    assert r_put.status_code == 200
    u_data = r_put.json()
    assert len(u_data["rules"]) == 1
    assert u_data["rules"][0]["cycle_start_day"] == 25
