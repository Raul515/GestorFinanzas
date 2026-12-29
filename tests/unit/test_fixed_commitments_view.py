"""Pruebas unitarias de Fase 2 (Frontend PC Streamlit: Asistente Guiado y 💼 Nómina y Fijos)."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from frontend import api_client
from frontend.views import fixed_commitments_view as fc_view


def _sample_catalog():
    categorias = [
        {"id": 1, "nombre": "Ingresos Netos", "tipo": "ingreso"},
        {"id": 2, "nombre": "Necesidades Básicas", "tipo": "gasto"},
        {"id": 3, "nombre": "Deseos y Estilo de vida", "tipo": "gasto"},
        {"id": 4, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 10, "nombre": "Nómina", "categoria_id": 1},
        {"id": 11, "nombre": "Otros Ingresos", "categoria_id": 1},
        {"id": 20, "nombre": "Vivienda (Alquiler / Hipoteca)", "categoria_id": 2},
        {"id": 21, "nombre": "Suministros (Luz, agua, gas, internet)", "categoria_id": 2},
        {"id": 30, "nombre": "Entretenimiento (Tomar algo...)", "categoria_id": 3},
        {"id": 40, "nombre": "Fondo de emergencia", "categoria_id": 4},
    ]
    return categorias, subcats


def test_build_subcategory_catalog_and_quick_suggestions():
    """Separa ingresos de gastos/ahorro y resuelve correctamente las píldoras rápidas."""
    cats, subs = _sample_catalog()
    inc_subs, exp_subs, by_id = fc_view._build_subcategory_catalog(cats, subs)

    assert [s["id"] for s in inc_subs] == [10, 11]
    assert [s["id"] for s in exp_subs] == [20, 21, 30, 40]
    assert by_id[20]["block"] == "NEEDS"
    assert by_id[40]["block"] == "SAVINGS"

    assert fc_view._find_best_subcategory_id(exp_subs, ("vivienda", "alquiler")) == 20
    assert fc_view._find_best_subcategory_id(exp_subs, ("suministros", "luz")) == 21
    assert fc_view._find_best_subcategory_id(exp_subs, ("fondo de emergencia", "ahorro")) == 40


def test_init_wizard_draft_empty_vs_existing_user():
    """BD vacía precarga fila 'Nómina' lista; usuario existente precarga todas sus plantillas y FE."""
    cats, subs = _sample_catalog()
    inc_subs, _, _ = fc_view._build_subcategory_catalog(cats, subs)

    # Caso 1: BD vacía
    empty_draft = fc_view._init_wizard_draft(
        {
            "is_onboarding_pending": True,
            "has_existing_data": False,
            "cycle_start_day": 1,
            "current_month_key": "2026-12",
            "emergency_fund_balance": 0.0,
            "emergency_fund_target_months": 3,
            "templates": [],
        },
        inc_subs,
    )
    assert empty_draft["step"] == 1
    assert len(empty_draft["income_items"]) == 1
    assert empty_draft["income_items"][0]["name"] == "Nómina"
    assert empty_draft["income_items"][0]["subcategory_id"] == 10
    assert empty_draft["expense_items"] == []

    # Caso 2: Usuario existente con plantillas migradas
    existing_draft = fc_view._init_wizard_draft(
        {
            "is_onboarding_pending": False,
            "has_existing_data": True,
            "cycle_start_day": 25,
            "current_month_key": "2026-12",
            "emergency_fund_balance": 1200.0,
            "emergency_fund_target_months": 4,
            "templates": [
                {
                    "id": 1,
                    "name": "Nómina Empresa",
                    "subcategory_id": 10,
                    "block": "INCOME",
                    "amount": 2100.0,
                    "charge_day": 25,
                    "is_active": True,
                },
                {
                    "id": 2,
                    "name": "Alquiler",
                    "subcategory_id": 20,
                    "block": "NEEDS",
                    "amount": 650.0,
                    "charge_day": 1,
                    "is_active": True,
                },
            ],
        },
        inc_subs,
    )
    assert existing_draft["has_existing_data"] is True
    assert existing_draft["cycle_start_day"] == 25
    assert existing_draft["emergency_fund_balance"] == 1200.0
    assert existing_draft["emergency_fund_target_months"] == 4
    assert len(existing_draft["income_items"]) == 1
    assert existing_draft["income_items"][0]["charge_day"] == 25
    assert len(existing_draft["expense_items"]) == 1
    assert existing_draft["expense_items"][0]["amount"] == 650.0


def test_pc_api_client_fixed_commitments_wrappers_and_cache_invalidation():
    """Los wrappers de api_client delegan correctamente, propagan errores HTTP 400 e invalidan caché anual."""
    mock_ok_resp = SimpleNamespace(status_code=200, json=lambda: {"message": "OK", "id": 7})
    mock_err_resp = SimpleNamespace(
        status_code=400,
        json=lambda: {"detail": "La operación dejaría un saldo negativo en la hucha."},
        text="Bad Request",
    )

    with patch("frontend.api.personal.http.request", return_value=mock_ok_resp) as mock_req, patch(
        "frontend.api.personal.http.clear_cache_hook"
    ) as mock_clear:
        ok, msg, data = api_client.apply_onboarding_setup(
            cycle_start_day=25,
            items=[{"name": "Nómina", "subcategory_id": 10, "amount": 2000.0, "charge_day": 25}],
            emergency_fund_balance=1200.0,
            emergency_fund_target_months=3,
        )
        assert ok is True
        assert data is not None and data["id"] == 7
        mock_req.assert_called_once()
        mock_clear.assert_called_with("clear_annual_cache")

    with patch("frontend.api.personal.http.request", return_value=mock_err_resp):
        ok_err, msg_err, data_err = api_client.update_monthly_fixed_commitment_amount(99, 50.0)
        assert ok_err is False
        assert data_err is None
        assert "negativo" in msg_err.lower()

    with patch("frontend.api.personal.http.request", return_value=mock_ok_resp) as mock_rst, patch(
        "frontend.api.personal.http.clear_cache_hook"
    ) as mock_clear_rst:
        ok_rst, _, _ = api_client.reset_monthly_fixed_commitment(99)
        assert ok_rst is True
        mock_rst.assert_called_once()
        mock_clear_rst.assert_called_with("clear_annual_cache")

    with patch("frontend.api.personal.http.request", return_value=mock_err_resp):
        ok_rst_err, msg_rst_err, data_rst_err = api_client.reset_monthly_fixed_commitment(99)
        assert ok_rst_err is False
        assert data_rst_err is None
        assert "negativo" in msg_rst_err.lower()


def test_legacy_25_input_forms_retired_and_new_tab_wired():
    """Confirma que los formularios antiguos de 25 subcategorías fueron retirados y la 4ª pestaña está integrada."""
    root = Path(__file__).resolve().parents[2]
    settings_src = (root / "src" / "frontend" / "views" / "settings_view.py").read_text(encoding="utf-8")
    monthly_src = (root / "src" / "frontend" / "views" / "personal_monthly_view.py").read_text(encoding="utf-8")
    app_src = (root / "src" / "frontend" / "app.py").read_text(encoding="utf-8")

    assert "form_presupuesto_base" not in settings_src
    assert "num_new_subcat_budget" not in settings_src
    assert "request_open_onboarding_wizard" in settings_src

    assert "form_pres_mes_" not in monthly_src
    assert "render_monthly_fixed_commitments_section" in monthly_src

    assert "💼 Nómina y Fijos" in app_src
    assert "maybe_open_onboarding_wizard" in app_src
    assert "render_fixed_commitments_view" in app_src
