"""
Pruebas unitarias de Fase 4 (Spec 018):
- Métodos cliente de Fondos Personales en frontend.api_client (con propagación HTTP 400)
- Renderizado de personal_funds_view.py (KPIs, secciones Ahorro/Deseos, alerta Principio 8,
  barra de progreso por meta y formato de fecha DD/MM/AAAA)
"""

import datetime
from unittest.mock import MagicMock, patch

from frontend import api_client
from frontend.views.personal_funds_view import render_personal_funds_view


def test_personal_funds_client_methods_and_http_400_handling():
    """Verifica llamadas HTTP de api_client para /personal-funds/* y propagación de error 400."""
    mock_ok = MagicMock()
    mock_ok.status_code = 200
    mock_ok.json.return_value = {"total_available": 500.0, "funds": [], "movements": []}

    with patch.object(api_client._session, "get", return_value=mock_ok) as mock_get:
        res = api_client.get_personal_funds()
        assert res is not None
        assert res["total_available"] == 500.0
        assert "/personal-funds/" in mock_get.call_args[0][0]

    # Withdraw HTTP 400
    mock_400 = MagicMock()
    mock_400.status_code = 400
    mock_400.json.return_value = {"detail": "Saldo insuficiente en hucha."}
    with patch.object(api_client._session, "post", return_value=mock_400):
        res_bad = api_client.withdraw_personal_fund(5, 999.0, datetime.date(2026, 12, 1), "Prueba")
        assert res_bad is not None
        assert res_bad["success"] is False
        assert "Saldo insuficiente" in res_bad["detail"]

    # Reset & Transfer 200
    mock_post_ok = MagicMock()
    mock_post_ok.status_code = 200
    mock_post_ok.json.return_value = {"success": True, "updated_balance": 0.0}
    with patch.object(api_client._session, "post", return_value=mock_post_ok), patch.object(
        api_client, "clear_annual_cache"
    ) as mock_clear:
        res_reset = api_client.reset_personal_fund(5)
        assert res_reset is not None
        assert res_reset["success"] is True
        res_tr = api_client.transfer_personal_funds(1, 5, 50.0)
        assert res_tr is not None
        assert res_tr["success"] is True
        assert mock_clear.call_count == 2

    # Config PUT 200
    with patch.object(api_client._session, "put", return_value=mock_ok):
        assert api_client.update_personal_fund_config(5, 1000.0) is not None

    # Delete movement 200 / 400
    with patch.object(api_client._session, "delete", return_value=mock_ok):
        ok, _ = api_client.delete_personal_fund_movement(10)
        assert ok is True
    with patch.object(api_client._session, "delete", return_value=mock_400):
        ok_bad, msg_bad = api_client.delete_personal_fund_movement(10)
        assert ok_bad is False
        assert "Saldo insuficiente" in msg_bad


def test_create_personal_fund_client_success_validation_and_http_400():
    """Spec 024: crea huchas en cualquier bloque y propaga errores de validación legibles."""
    ok_empty, msg_empty, data_empty = api_client.create_personal_fund("   ", block="NEEDS")
    assert ok_empty is False
    assert "vacío" in msg_empty
    assert data_empty is None

    mock_created = MagicMock()
    mock_created.status_code = 200
    mock_created.json.return_value = {"subcategory_id": 77, "subcategory_name": "Dentista", "category_block": "NEEDS"}
    with patch.object(api_client._session, "post", return_value=mock_created) as mock_post:
        ok, msg, data = api_client.create_personal_fund(" Dentista ", block="NEEDS", target_amount=300.0)
        assert ok is True
        assert "Dentista" in msg
        assert data is not None and data["subcategory_id"] == 77
        sent = mock_post.call_args[1]["json"]
        assert sent == {"name": "Dentista", "block": "NEEDS", "target_amount": 300.0}
        assert "/personal-funds/" in mock_post.call_args[0][0]

    mock_dup = MagicMock()
    mock_dup.status_code = 400
    mock_dup.json.return_value = {"detail": "Ya existe una hucha llamada 'Dentista'."}
    with patch.object(api_client._session, "post", return_value=mock_dup):
        ok_dup, msg_dup, data_dup = api_client.create_personal_fund("Dentista", block="NEEDS")
        assert ok_dup is False
        assert "Ya existe" in msg_dup
        assert data_dup is None


def test_delete_personal_fund_client_success_and_http_400():
    """Spec 024 RF-7: cliente PC para DELETE /personal-funds/{id}."""
    mock_ok = MagicMock()
    mock_ok.status_code = 200
    mock_ok.json.return_value = {"success": True, "deleted_mode": "PHYSICAL", "message": "Hucha eliminada."}
    with patch.object(api_client._session, "delete", return_value=mock_ok) as mock_del:
        ok, msg = api_client.delete_personal_fund(42)
        assert ok is True
        assert "eliminada" in msg
        assert "/personal-funds/42" in mock_del.call_args[0][0]

    mock_400 = MagicMock()
    mock_400.status_code = 400
    mock_400.json.return_value = {"detail": "No puedes eliminar mientras tenga saldo."}
    with patch.object(api_client._session, "delete", return_value=mock_400):
        ok_bad, msg_bad = api_client.delete_personal_fund(42)
        assert ok_bad is False
        assert "saldo" in msg_bad


@patch("streamlit.header")
@patch("streamlit.caption")
@patch("streamlit.columns")
@patch("streamlit.metric")
@patch("streamlit.warning")
@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.container")
@patch("streamlit.progress")
@patch("streamlit.popover")
@patch("streamlit.button")
@patch("streamlit.selectbox")
@patch("streamlit.number_input")
@patch("streamlit.date_input")
@patch("streamlit.text_input")
@patch("streamlit.write")
def test_render_personal_funds_view_sections_dates_and_ef_alert(
    mock_write,
    mock_text_input,
    mock_date_input,
    mock_number_input,
    mock_selectbox,
    mock_button,
    mock_popover,
    mock_progress,
    mock_container,
    mock_markdown,
    mock_expander,
    mock_warning,
    mock_metric,
    mock_cols,
    mock_caption,
    mock_header,
):
    """Verifica el renderizado de tarjetas, metas, alerta Principio 8 y fechas DD/MM/AAAA."""
    ctx_mock = MagicMock()
    ctx_mock.__enter__.return_value = ctx_mock
    ctx_mock.__exit__.return_value = False
    mock_container.return_value = ctx_mock
    mock_expander.return_value = ctx_mock
    mock_popover.return_value = ctx_mock
    mock_button.return_value = False
    mock_selectbox.side_effect = ["SAVINGS", 1, 2, 1]

    def _mock_cols(spec, **kwargs):
        n = spec if isinstance(spec, int) else len(spec)
        return [MagicMock(__enter__=lambda s: s, __exit__=lambda *a: False) for _ in range(n)]

    mock_cols.side_effect = _mock_cols

    sample_overview = {
        "total_available": 1400.0,
        "total_savings_funds": 1000.0,
        "total_wants_reserves": 400.0,
        "total_withdrawn": 100.0,
        "emergency_fund_status": {
            "is_completed": False,
            "coverage_months": 1.0,
            "target_months": 3,
            "target_amount": 3000.0,
            "message": "Faltan 2.000,00 €.",
        },
        "funds": [
            {
                "subcategory_id": 1,
                "subcategory_name": "Fondo de emergencia",
                "category_id": 4,
                "category_name": "Ahorro e Inversión",
                "category_block": "SAVINGS",
                "is_emergency_fund": True,
                "is_default_fund": True,
                "budget_contributed": 200.0,
                "tx_contributed": 300.0,
                "manual_adjustment": 500.0,
                "transfers_in": 0.0,
                "withdrawn_total": 0.0,
                "transfers_out": 0.0,
                "available_balance": 1000.0,
                "target_amount": 3000.0,
                "progress_percentage": 33.3,
            },
            {
                "subcategory_id": 2,
                "subcategory_name": "Fondo para Viajes y Vacaciones",
                "category_id": 3,
                "category_name": "Deseos y Estilo de vida",
                "category_block": "WANTS",
                "is_emergency_fund": False,
                "is_default_fund": True,
                "budget_contributed": 100.0,
                "tx_contributed": 400.0,
                "manual_adjustment": 0.0,
                "transfers_in": 0.0,
                "withdrawn_total": 100.0,
                "transfers_out": 0.0,
                "available_balance": 400.0,
                "target_amount": 1000.0,
                "progress_percentage": 40.0,
            },
            {
                "subcategory_id": 3,
                "subcategory_name": "Fondo de amortización para Proyectos (Medio Plazo)",
                "category_id": 4,
                "category_name": "Ahorro e Inversión",
                "category_block": "SAVINGS",
                "is_emergency_fund": False,
                "is_default_fund": False,
                "budget_contributed": 0.0,
                "tx_contributed": 0.0,
                "manual_adjustment": 0.0,
                "transfers_in": 0.0,
                "withdrawn_total": 0.0,
                "transfers_out": 0.0,
                "available_balance": 0.0,
                "target_amount": None,
                "progress_percentage": None,
            },
        ],
        "movements": [
            {
                "id": 99,
                "subcategory_id": 2,
                "subcategory_name": "Fondo para Viajes y Vacaciones",
                "category_block": "WANTS",
                "movement_type": "WITHDRAWAL",
                "amount": 100.0,
                "movement_date": "2026-11-28",
                "description": "Billetes avión",
                "transfer_group_id": None,
            }
        ],
    }

    with patch.object(api_client, "get_personal_funds", return_value=sample_overview):
        render_personal_funds_view()

    md_text = " ".join(str(c[0][0]) for c in mock_markdown.call_args_list if c[0])
    warn_text = " ".join(str(c[0][0]) for c in mock_warning.call_args_list if c[0])
    write_text = " ".join(str(c[0][0]) for c in mock_write.call_args_list if c[0])
    popover_labels = [str(c[0][0]) for c in mock_popover.call_args_list if c[0]]
    expander_labels = [str(c[0][0]) for c in mock_expander.call_args_list if c[0]]

    assert "Fondos de Ahorro e Inversión" in md_text
    assert "Huchas y Provisiones de Deseos" in md_text
    assert "#1e293b" in md_text
    assert "Presupuestado: 200.00 €" in md_text
    assert "Sin aportaciones todavía" in md_text
    assert "Presup. (≤ hoy)" not in md_text
    assert "Principio 8" in warn_text
    assert popover_labels.count("💸 Retirar") == 3
    assert popover_labels.count("🗑️") == 1  # Solo en la hucha personalizada (is_default_fund=False)
    assert all("Poner a 0" not in lbl for lbl in popover_labels)
    assert all("Meta" not in lbl for lbl in popover_labels)
    assert any("Administrar Metas de Huchas" in lbl for lbl in expander_labels)
    assert any("Crear Nueva Hucha Personal" in lbl for lbl in expander_labels)
    assert "Huchas y Provisiones de Necesidades" not in md_text  # Sin huchas NEEDS no se muestra la sección
    metric_labels = [str(c[0][0]) for c in mock_metric.call_args_list if c[0]]
    assert "Huchas de Necesidades" in metric_labels
    assert mock_progress.call_count == 2
    assert "28/11/2026" in write_text
    assert "2026-11-28" not in write_text


@patch("streamlit.header")
@patch("streamlit.columns")
@patch("streamlit.markdown")
@patch("streamlit.altair_chart")
def test_render_personal_annual_view_sin_asignar_row_and_chart_labels(
    mock_altair,
    mock_markdown,
    mock_cols,
    mock_header,
):
    """Verifica fila Sin Asignar (0,00% presup.) y tooltips Porcentaje/Cantidad en Resumen Anual."""
    from frontend.views.personal_annual_view import render_personal_annual_view

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        return [MagicMock(__enter__=lambda s: s, __exit__=lambda *a: False) for _ in range(n)]

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 1, "nombre": "Ingresos Netos", "tipo": "ingreso"},
        {"id": 2, "nombre": "Necesidades Básicas", "tipo": "gasto"},
        {"id": 3, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 4, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 10, "nombre": "Salario", "categoria_id": 1},
        {"id": 20, "nombre": "Alquiler", "categoria_id": 2},
        {"id": 30, "nombre": "Ocio", "categoria_id": 3},
        {"id": 40, "nombre": "Inversión", "categoria_id": 4},
    ]
    annual_payload = {
        m: {
            "presupuestos": [],
            "transacciones": (
                [
                    {"subcategoria_id": 10, "cantidad": 1000.0},
                    {"subcategoria_id": 20, "cantidad": 200.0},
                    {"subcategoria_id": 30, "cantidad": 100.0},
                    {"subcategoria_id": 40, "cantidad": 200.0},
                ]
                if m == 11
                else []
            ),
        }
        for m in range(1, 13)
    }

    with patch.object(api_client, "get_annual_summary_data", return_value=annual_payload), patch.object(
        api_client, "get_safety_status", return_value=None
    ), patch.object(api_client, "get_annual_guidelines", return_value=None):
        render_personal_annual_view(
            year_selected=2026,
            categorias=cats,
            todas_subcats=subcats,
            colores_cabecera={},
            ingresos_name="Ingresos Netos",
            necesidades_name="Necesidades Básicas",
            deseos_name="Deseos",
            ahorro_name="Ahorro e Inversión",
        )

    md_text = " ".join(str(c[0][0]) for c in mock_markdown.call_args_list if c[0])
    assert "Sin Asignar" in md_text
    assert "500.00 €" in md_text
    assert "0,00%" in md_text
    assert "50.00%" in md_text

    # Verificar columnas de los gráficos Altair (Donut con Porcentaje y Barras con Cantidad)
    chart_specs = [c[0][0].to_dict() for c in mock_altair.call_args_list if c[0]]
    spec_str = str(chart_specs)
    assert "Porcentaje_Grafico" in spec_str
    assert "Porcentaje_Ingresos" in spec_str
    assert "'Cantidad'" in spec_str or '"Cantidad"' in spec_str
    assert "Monto" not in spec_str
