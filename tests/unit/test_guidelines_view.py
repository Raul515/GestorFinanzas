"""
Pruebas unitarias para el módulo de presentación visual de pautas deterministas (Spec 008).
Verifica que las funciones de renderizado de Streamlit generen las tablas sinópticas,
tarjetas con cifras reales y jerarquías de compensación sin fallos de ejecución,
tanto con diccionarios JSON de la API como con objetos de reporte.
"""

from unittest.mock import MagicMock, patch
import pytest

from backend.services.guidelines_service import (
    evaluate_annual_guidelines,
    evaluate_monthly_guidelines,
)
from frontend.services.guidelines_view import (
    GuidelineSeverity,
    _DataNode,
    _get_severity_colors,
    render_annual_guidelines_expander,
    render_monthly_guidelines_expander,
)


def test_data_node_adapter():
    """Verifica que _DataNode permita acceso tanto por atributo como por clave anidada."""
    data = {
        "status_severity": "warning",
        "guidelines": [
            {"title": "Pauta 1", "strategies": [{"name": "FIRE", "badge": "fire"}]}
        ],
    }
    node = _DataNode(data)
    assert node.status_severity == "warning"
    assert len(node.guidelines) == 1
    assert node.guidelines[0].title == "Pauta 1"
    assert node.guidelines[0].strategies[0].name == "FIRE"
    assert node.guidelines[0].strategies[0].badge == "fire"
    assert node["status_severity"] == "warning"


def test_get_severity_colors():
    """Verifica la asignación coherente de colores e iconos según la severidad."""
    border, bg, icon = _get_severity_colors(GuidelineSeverity.ALERT)
    assert border == "#c62828"
    assert "198, 40, 40" in bg
    assert icon == "🚨"

    border, bg, icon = _get_severity_colors("alert")
    assert border == "#c62828"
    assert icon == "🚨"

    border, bg, icon = _get_severity_colors(GuidelineSeverity.WARNING)
    assert border == "#ef6c00"
    assert "239, 108, 0" in bg
    assert icon == "⚠️"

    border, bg, icon = _get_severity_colors(GuidelineSeverity.INFO)
    assert border == "#1565c0"
    assert "21, 101, 192" in bg
    assert icon == "💡"


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
def test_render_monthly_guidelines_surplus(mock_caption, mock_cols, mock_markdown, mock_expander):
    """Verifica el renderizado de un informe mensual con excedente y estrategias de asignación."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    def _mock_cols_handler(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols_handler

    safety_status = {
        "current_balance": 200.0,
        "target_amount": 1200.0,
        "coverage_months": 1.0,
        "target_months": 3.0,
        "is_completed": False,
        "gap": 1000.0,
    }

    report = evaluate_monthly_guidelines(
        month_key="2026-10",
        month_name="Octubre",
        real_income=1350.0,
        budget_income=1350.0,
        real_needs=100.0,
        real_wants=405.0,
        real_savings=270.0,
        safety_status=safety_status,
    )

    render_monthly_guidelines_expander(report, expanded=False)

    mock_expander.assert_called_once()
    assert "Pautas de Actuación y Compensación Presupuestaria" in mock_expander.call_args[0][0]

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "Tabla Sinóptica de Compensación Rápida" in combined_html
    assert "¿De dónde se saca el dinero?" in combined_html
    assert "575.00 €" in combined_html
    assert "Fondo de Emergencia" in combined_html


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
def test_render_monthly_guidelines_from_dict(mock_caption, mock_cols, mock_markdown, mock_expander):
    """Verifica que render_monthly_guidelines_expander acepte diccionarios JSON directos de la API."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    dict_report = {
        "month_key": "2026-10",
        "month_name": "Octubre",
        "overall_status": "Excedente en Necesidades",
        "status_severity": "info",
        "real_income": 3000.0,
        "real_needs": 1000.0,
        "real_wants": 900.0,
        "real_savings": 1100.0,
        "savings_rate": 36.7,
        "synoptic_table": [
            {
                "scenario_name": "Excedente",
                "funding_source": "Sobrante de Necesidades",
                "touch_emergency_fund": "NO (Aporte)",
                "budget_action": "Invertir excedente",
            }
        ],
        "guidelines": [],
    }

    render_monthly_guidelines_expander(dict_report, expanded=False)
    mock_expander.assert_called_once()
    assert "Pautas de Actuación y Compensación Presupuestaria" in mock_expander.call_args[0][0]


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
def test_render_monthly_guidelines_deficit_hierarchy(mock_caption, mock_cols, mock_markdown, mock_expander):
    """Verifica el renderizado de un informe mensual con déficit y jerarquía de absorción."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    report = evaluate_monthly_guidelines(
        month_key="2026-10",
        month_name="Octubre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1300.0,
        real_wants=600.0,
        real_savings=100.0,
        safety_status=None,
    )

    render_monthly_guidelines_expander(report, expanded=True)

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "Jerarquía de Compensación Presupuestaria:" in combined_html
    assert "Línea 1" in combined_html
    assert "Línea 2" in combined_html
    assert "300.00 €" in combined_html


@patch("streamlit.expander")
@patch("streamlit.markdown")
def test_render_annual_guidelines(mock_markdown, mock_expander):
    """Verifica el renderizado del informe de diagnóstico estructural anual."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    ann_metrics = {
        "ingresos_anual_real": 24000.0,
        "aho_anual_real": 2400.0,
        "nec_anual_real": 14000.0,
        "des_anual_real": 7600.0,
        "pct_aho_real": 10.0,
        "pct_nec_real": 58.33,
        "pct_des_real": 31.67,
    }

    report = evaluate_annual_guidelines(ann_metrics)
    render_annual_guidelines_expander(report, expanded=False)

    mock_expander.assert_called_once()
    assert "Diagnóstico Estructural y Pautas Anuales" in mock_expander.call_args[0][0]

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "Tasa de Ahorro Anual Deficitaria" in combined_html
    assert "Rigidez Estructural" in combined_html
    assert "10.00%" in combined_html


def test_render_none_handles_gracefully():
    """Verifica que si el reporte es None no lance excepción."""
    render_monthly_guidelines_expander(None)
    render_annual_guidelines_expander(None)


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
@patch("streamlit.radio")
@patch("streamlit.button")
@patch("streamlit.selectbox")
def test_clean_html_table_and_suppressed_caption_on_surplus(
    mock_selectbox,
    mock_button,
    mock_radio,
    mock_caption,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """
    Verifica los Puntos 1 y 2:
    1º: La tabla sinóptica está libre de sangrías CommonMark indebidas (cierre limpio de tabla).
    2º: La recomendación operativa NO se muestra en tarjetas de excedente (NEEDS_SURPLUS).
    """
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    def _mock_cols_surplus(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols_surplus
    mock_radio.return_value = "Traspaso Total (100%)"

    report = evaluate_monthly_guidelines(
        month_key="2026-10",
        month_name="Octubre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=700.0,  # 35% vs 50% -> 300 € excedente
        real_wants=600.0,
        real_savings=700.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    cats = [
        {"id": 1, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
    ]
    subcats = [
        {"id": 10, "nombre": "Fondo de emergencia", "categoria_id": 1},
        {"id": 11, "nombre": "Inversión Indexada", "categoria_id": 1},
        {"id": 20, "nombre": "Ocio y Salidas", "categoria_id": 2},
    ]

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    # Punto 1: Tabla HTML cerrada correctamente
    assert "<tbody>" in combined_html
    assert "</tbody></table></div>" in combined_html
    # No deben existir bloques <pre><code> generados por sangrías de 4 espacios
    assert "<pre><code>" not in combined_html

    # Punto 2: No debe haber caption de "Recomendación Operativa" en NEEDS_SURPLUS
    caption_calls = [call[0][0] for call in mock_caption.call_args_list if call[0]]
    combined_captions = " ".join(caption_calls)
    assert "Recomendación Operativa:" not in combined_captions


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
def test_operational_caption_retained_on_high_unassigned(
    mock_caption, mock_cols, mock_markdown, mock_expander
):
    """Verifica que la recomendación operativa SÍ se mantenga para Dinero Sin Asignar (HIGH_UNASSIGNED)."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx
    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols

    report = evaluate_monthly_guidelines(
        month_key="2026-10",
        month_name="Octubre",
        real_income=3000.0,
        budget_income=3000.0,
        real_needs=1000.0,
        real_wants=600.0,
        real_savings=600.0,  # 800 € sin asignar (26.7% > 5%)
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    render_monthly_guidelines_expander(report, expanded=True)

    rendered_calls = [call[0][0] for call in mock_caption.call_args_list if call[0]] + [
        call[0][0] for call in mock_markdown.call_args_list if call[0]
    ]
    combined_rendered = " ".join(rendered_calls)
    assert "Recomendación Operativa:" in combined_rendered


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
@patch("streamlit.selectbox")
@patch("streamlit.button")
def test_render_wants_deficit_and_needs_deficit_interactive_controls(
    mock_button,
    mock_selectbox,
    mock_caption,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Verifica que para WANTS_DEFICIT y NEEDS_DEFICIT se rendericen los controles de ajuste y amortiguación."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 1, "nombre": "Necesidades Básicas", "tipo": "gasto"},
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 10, "nombre": "Alquiler", "categoria_id": 1},
        {"id": 20, "nombre": "Ocio", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]

    # Report con WANTS_DEFICIT (35% en deseos)
    report_wants = evaluate_monthly_guidelines(
        month_key="2026-10",
        month_name="Octubre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1000.0,
        real_wants=700.0,  # 35% vs 30% -> 100 € exceso
        real_savings=300.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    render_monthly_guidelines_expander(
        report_wants,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "Programar Ajuste Compensatorio al Próximo Mes" in combined_html
    assert "2026-11" in combined_html
    assert "100.00 €" in combined_html

    # Report con NEEDS_DEFICIT (55% en necesidades)
    mock_markdown.reset_mock()
    report_needs = evaluate_monthly_guidelines(
        month_key="2026-10",
        month_name="Octubre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1100.0,  # 55% vs 50% -> 100 € exceso
        real_wants=500.0,
        real_savings=400.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    render_monthly_guidelines_expander(
        report_needs,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    markdown_calls_needs = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html_needs = " ".join(markdown_calls_needs)

    assert "Amortiguar con Deseos del Mes" in combined_html_needs
    assert "Protección del Fondo de Emergencia" in combined_html_needs


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
@patch("streamlit.button")
def test_render_income_shortfall_freeze_controls(
    mock_button,
    mock_caption,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Verifica que para INCOME_SHORTFALL se renderice el protocolo de congelación de deseos."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
    ]
    subcats = [
        {"id": 20, "nombre": "Ocio", "categoria_id": 2},
    ]

    report = evaluate_monthly_guidelines(
        month_key="2026-10",
        month_name="Octubre",
        real_income=1500.0,
        budget_income=2000.0,  # -25% caída ingresos
        real_needs=900.0,
        real_wants=300.0,
        real_savings=300.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "Congelar Deseos del Mes" in combined_html


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.radio")
@patch("streamlit.button")
def test_render_intelligent_sweep_with_active_cushion(
    mock_button,
    mock_radio,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Verifica que el barrido presente la opción inteligente de heredar estrategia si hay colchón activo."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx
    mock_radio.return_value = "INHERIT_STRATEGY"

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 1, "nombre": "Necesidades Básicas", "tipo": "gasto"},
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 10, "nombre": "Alquiler", "categoria_id": 1},
        {"id": 20, "nombre": "Viajes", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]

    applied_strat = {
        "month": "2026-01",  # Mes pasado para activar ventana de barrido
        "scenario_type": "NEEDS_SURPLUS",
        "strategy_type": "HYBRID_80_20",
        "is_partial": True,
        "allocated_amount": 200.0,
        "cushion_amount": 200.0,
        "split_config": {
            "savings": [{"subcategory_id": 30, "amount": 160.0}],
            "wants": [{"subcategory_id": 20, "amount": 40.0}],
        },
    }

    report = evaluate_monthly_guidelines(
        month_key="2026-01",
        month_name="Enero",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=600.0,
        real_wants=400.0,
        real_savings=400.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
        applied_strategy=applied_strat,
    )

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "Barrido de Fin de Mes (Liquidación de Colchón y Remanente)" in combined_html
    assert mock_radio.called
    radio_kwargs = mock_radio.call_args[1]
    assert "INHERIT_STRATEGY" in mock_radio.call_args[1].get("options", mock_radio.call_args[0][1] if len(mock_radio.call_args[0]) > 1 else [])


@patch("streamlit.expander")
@patch("streamlit.markdown")
def test_render_empty_month_notice(mock_markdown, mock_expander):
    """Verifica que un mes vacío muestre aviso neutro y no tablas ni cálculos erróneos."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    empty_report = evaluate_monthly_guidelines(
        month_key="2026-04",
        month_name="Abril",
        real_income=0.0,
        budget_income=0.0,
        real_needs=0.0,
        real_wants=0.0,
        real_savings=0.0,
    )

    render_monthly_guidelines_expander(empty_report, expanded=True)

    mock_expander.assert_called_once()
    assert "Mes sin Información Financiera" in mock_expander.call_args[0][0]

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "No se han registrado ingresos ni gastos en este mes" in combined_html
    assert "Tabla Sinóptica" not in combined_html
    assert "Diagnóstico del Mes: Cumplimiento" not in combined_html


@patch("streamlit.expander")
@patch("streamlit.markdown")
def test_render_empty_year_notice(mock_markdown, mock_expander):
    """Verifica que un año vacío muestre aviso neutro y no tablas ni cálculos erróneos."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    empty_annual = evaluate_annual_guidelines({
        "ingresos_anual_real": 0.0,
        "nec_anual_real": 0.0,
        "des_anual_real": 0.0,
        "aho_anual_real": 0.0,
        "pct_nec_real": 0.0,
        "pct_des_real": 0.0,
        "pct_aho_real": 0.0,
        "ahorro_acumulado_total": 0.0,
    })

    render_annual_guidelines_expander(empty_annual, expanded=True)

    mock_expander.assert_called_once()
    assert "Año sin Información Financiera" in mock_expander.call_args[0][0]

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    assert "No se han registrado transacciones ni presupuesto en este ejercicio" in combined_html


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.radio")
@patch("streamlit.selectbox")
@patch("streamlit.button")
def test_render_suppressed_recommendations_when_sweep_active(
    mock_button,
    mock_selectbox,
    mock_radio,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """
    Verifica la convivencia a fin de mes cuando el barrido está activo (Spec 008 RF-8):
    1º: Las tarjetas de excedente no aplicado (FIRE, Sinking Fund, 80/20) SÍ permanecen visibles.
    2º: Se suprimen únicamente los avisos redundantes de Dinero Sin Asignar Elevado (HIGH_UNASSIGNED) y OPTIMAL.
    3º: Se renderiza también el barrido de fin de mes y el selector de modalidad preselecciona el 100% (index=0).
    """
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx
    mock_radio.return_value = "Traspaso Total (100%)"

    def _mock_cols_sweep(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols_sweep

    cats = [
        {"id": 1, "nombre": "Necesidades Básicas", "tipo": "gasto"},
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 10, "nombre": "Alquiler", "categoria_id": 1},
        {"id": 20, "nombre": "Ocio", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]

    # Mes pasado (2026-01) con excedente en necesidades no aplicado y dinero sin asignar
    report = evaluate_monthly_guidelines(
        month_key="2026-01",
        month_name="Enero",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=700.0,   # Meta: 1000.0 -> Excedente 300.0
        real_wants=400.0,
        real_savings=400.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    markdown_calls = [call[0][0] for call in mock_markdown.call_args_list if call[0]]
    combined_html = " ".join(markdown_calls)

    # El barrido DEBE aparecer porque es fin de mes y hay remanente > 5€
    assert "🧹 Barrido de Fin de Mes (Cierre Contable)" in combined_html
    # Las estrategias de NEEDS_SURPLUS deben convivir y NO quedar suprimidas
    assert "El Acelerador FIRE" in combined_html
    assert "El Enfoque Híbrido" in combined_html
    assert "Pautas Operativas y Asignación con Cifras Reales" in combined_html
    # El selector de modalidad en cierre de mes debe preseleccionar Traspaso Total (index=0)
    assert mock_radio.call_args[1].get("index") == 0
    # HIGH_UNASSIGNED sigue suprimido para no duplicar la caja de Barrido
    assert "Dinero Sin Asignar Elevado" not in combined_html


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.info")
@patch("streamlit.warning")
@patch("streamlit.caption")
@patch("streamlit.radio")
@patch("streamlit.selectbox")
@patch("streamlit.button")
def test_render_wants_excess_warning_and_liquidity_cap(
    mock_button,
    mock_selectbox,
    mock_radio,
    mock_caption,
    mock_warning,
    mock_info,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Verifica el aviso por Deseos excedidos y el acotamiento al disponible operable real."""
    mock_expander.return_value.__enter__.return_value = MagicMock()
    mock_radio.return_value = "Traspaso Total (100%)"

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 1, "nombre": "Necesidades Básicas", "tipo": "gasto"},
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 20, "nombre": "Ocio", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]

    # Necesidades +300 € excedente, pero Deseos +200 € sobre el 30% -> 100 € libres
    report = evaluate_monthly_guidelines(
        month_key="2026-01",
        month_name="Enero",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=700.0,
        real_wants=800.0,
        real_savings=400.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    info_texts = " ".join(str(c[0][0]) for c in mock_info.call_args_list if c[0])
    warning_texts = " ".join(str(c[0][0]) for c in mock_warning.call_args_list if c[0])
    button_labels = [str(c[0][0]) for c in mock_button.call_args_list if c[0]]

    assert "Disponible operable: 100.00 €" in info_texts
    assert "Deseos excedidos (+200.00 €" in warning_texts
    assert any("Aplicar FIRE (100.00 €)" in lbl for lbl in button_labels)


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.info")
@patch("streamlit.warning")
@patch("streamlit.popover")
@patch("streamlit.radio")
@patch("streamlit.selectbox")
@patch("streamlit.button")
def test_render_executed_sweep_undo_and_disable_double_allocation(
    mock_button,
    mock_selectbox,
    mock_radio,
    mock_popover,
    mock_warning,
    mock_info,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Verifica la tarjeta de Barrido Ejecutado con botón Deshacer aunque unassigned sea 0, y bloqueo de botones."""
    mock_expander.return_value.__enter__.return_value = MagicMock()
    mock_popover.return_value.__enter__.return_value = MagicMock()
    mock_radio.return_value = "Traspaso Total (100%)"

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 20, "nombre": "Ocio", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]

    applied_sweep = {
        "month": "2026-01",
        "scenario_type": "MONTH_END_SWEEP",
        "strategy_type": "DEFAULT_SAVINGS",
        "is_partial": False,
        "allocated_amount": 500.0,
        "cushion_amount": 0.0,
        "split_config": {
            "savings": [{"subcategory_id": 30, "amount": 500.0, "name": "Fondo de emergencia"}],
            "wants": [],
        },
    }

    report = evaluate_monthly_guidelines(
        month_key="2026-01",
        month_name="Enero",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=700.0,
        real_wants=400.0,
        real_savings=900.0,  # 0.00 € sin asignar tras barrer 500 €
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
        applied_strategies={"MONTH_END_SWEEP": applied_sweep},
    )

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    combined_html = " ".join(c[0][0] for c in mock_markdown.call_args_list if c[0])
    info_texts = " ".join(str(c[0][0]) for c in mock_info.call_args_list if c[0])
    popover_labels = [str(c[0][0]) for c in mock_popover.call_args_list if c[0]]
    fire_calls = [c for c in mock_button.call_args_list if c[0] and "Aplicar FIRE" in str(c[0][0])]

    assert "Barrido de Fin de Mes Ejecutado (500.00 € transferidos)" in combined_html
    assert "Fondo de emergencia" in combined_html
    assert "<strong>500.00 €</strong>" in combined_html
    assert "**500.00 €**" not in combined_html
    assert "↩️ Deshacer Barrido" in popover_labels
    assert "Liquidez ya liquidada por el Barrido de Fin de Mes" in info_texts
    assert len(fire_calls) == 1
    assert fire_calls[0][1].get("disabled") is True


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
@patch("streamlit.button")
@patch("streamlit.selectbox")
def test_render_extraordinary_income_ef_incomplete_keys_are_unique(
    mock_selectbox, mock_button, mock_caption, mock_cols, mock_markdown, mock_expander
):
    """Verifica que el renderizado de Ingreso Extraordinario con fondo incompleto no duplique claves de widgets."""
    mock_exp_ctx = MagicMock()
    mock_expander.return_value.__enter__.return_value = mock_exp_ctx

    def _mock_cols_handler(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols_handler

    captured_keys = []

    def _button_spy(*args, **kwargs):
        if "key" in kwargs:
            captured_keys.append(kwargs["key"])
        return False

    def _selectbox_spy(*args, **kwargs):
        if "key" in kwargs:
            captured_keys.append(kwargs["key"])
        return args[0] if args else None

    mock_button.side_effect = _button_spy
    mock_selectbox.side_effect = _selectbox_spy

    cats = [
        {"id": 1, "nombre": "Ingresos Netos", "tipo": "ingreso"},
        {"id": 2, "nombre": "Necesidades Básicas", "tipo": "gasto"},
        {"id": 3, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 4, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 10, "nombre": "Fondo de emergencia", "categoria_id": 4},
        {"id": 20, "nombre": "Ocio", "categoria_id": 3},
    ]

    # Ingresos reales (2500 €) > presupuesto (2000 €) en un 25% con Fondo de Emergencia incompleto
    report = evaluate_monthly_guidelines(
        month_key="2026-11",
        month_name="Noviembre",
        real_income=2500.0,
        budget_income=2000.0,
        real_needs=1000.0,
        real_wants=500.0,
        real_savings=500.0,
        safety_status={"is_completed": False, "coverage_months": 1.2, "target_months": 3.0, "gap": 1500.0},
    )

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )

    # Verificar que se capturaron claves y que NINGUNA está duplicada
    assert len(captured_keys) > 0
    assert len(captured_keys) == len(set(captured_keys)), f"Claves duplicadas encontradas: {captured_keys}"
    assert "btn_bonus_ef_2026-11_0_0" in captured_keys or any("btn_bonus_ef" in k for k in captured_keys)

    # Verificar que las captions de bloqueo y canalización aparecieron
    caption_calls = [call[0][0] for call in mock_caption.call_args_list if call[0]]
    combined_captions = " ".join(caption_calls)
    assert "Inyección a Fondo de Emergencia" in combined_captions
    assert "Bloqueado por Salvaguarda Patrimonial" in combined_captions


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.warning")
@patch("streamlit.checkbox")
@patch("streamlit.radio")
@patch("streamlit.selectbox")
@patch("streamlit.button")
def test_render_80_20_filters_only_wants_reserve_subcategories(
    mock_button,
    mock_selectbox,
    mock_radio,
    mock_checkbox,
    mock_warning,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Verifica que 80/20 muestre solo Huchas/Fondos de Deseos y bloquee si no existe ninguno."""
    mock_expander.return_value.__enter__.return_value = MagicMock()
    mock_radio.return_value = "Traspaso Total (100%)"
    mock_checkbox.return_value = False

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        res = []
        for _ in range(n):
            c = MagicMock()
            c.__enter__.return_value = c
            res.append(c)
        return res

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 2, "nombre": "Deseos", "tipo": "gasto"},
        {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats_with_one_reserve = [
        {"id": 20, "nombre": "Entretenimiento (Tomar algo...)", "categoria_id": 2},
        {"id": 21, "nombre": "Salir a comer fuera", "categoria_id": 2},
        {"id": 22, "nombre": "Hucha de Ocio", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]

    report = evaluate_monthly_guidelines(
        month_key="2026-01",
        month_name="Enero",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=700.0,
        real_wants=400.0,
        real_savings=400.0,
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats_with_one_reserve,
        categories=cats,
    )

    wants_sb_call = next(
        c for c in mock_selectbox.call_args_list if c[1].get("key") == "wants_single_2026-01_0"
    )
    assert wants_sb_call[1]["options"] == [22]  # Solo Hucha de Ocio; excluye Tomar algo y Comer fuera
    split_checkbox_calls = [
        c for c in mock_checkbox.call_args_list if str(c[1].get("key", "")).startswith("chk_split_")
    ]
    assert split_checkbox_calls == []  # Con < 2 huchas no ofrece dividir

    # Sin ninguna Hucha/Fondo en Deseos -> deshabilita 80/20 con aviso
    mock_button.reset_mock()
    mock_warning.reset_mock()
    subcats_without_reserve = [
        {"id": 20, "nombre": "Entretenimiento (Tomar algo...)", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]
    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats_without_reserve,
        categories=cats,
    )
    warn_texts = " ".join(str(c[0][0]) for c in mock_warning.call_args_list if c[0])
    btn_8020 = next(c for c in mock_button.call_args_list if c[1].get("key") == "btn_8020_2026-01_0")
    assert "Hucha / Fondo en Deseos" in warn_texts
    assert btn_8020[1].get("disabled") is True


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.info")
@patch("streamlit.selectbox")
@patch("streamlit.button")
def test_render_wants_deficit_filters_eligible_and_offers_30_pct_fallback(
    mock_button,
    mock_selectbox,
    mock_info,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Spec 018 RF-4: Solo muestra subcategorías >= exceso (+ TARGET_30_PCT) y usa Tope 30% cuando ninguna alcanza."""
    mock_expander.return_value.__enter__.return_value = MagicMock()
    mock_button.return_value = False

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        return [MagicMock(__enter__=lambda s: s, __exit__=lambda *a: False) for _ in range(n)]

    mock_cols.side_effect = _mock_cols

    cats = [
        {"id": 2, "nombre": "Deseos y Estilo de vida", "tipo": "gasto"},
        {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
    ]
    subcats = [
        {"id": 20, "nombre": "Entretenimiento (Tomar algo...)", "categoria_id": 2},
        {"id": 22, "nombre": "Fondo para Viajes y Vacaciones", "categoria_id": 2},
        {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
    ]

    # Caso A: ninguna subcategoría alcanza el exceso (eligible_compensation_subcategories == [])
    report_empty_eligible = evaluate_monthly_guidelines(
        month_key="2026-12",
        month_name="Diciembre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1000.0,
        real_wants=640.0,
        real_savings=400.0,
    )
    for item in report_empty_eligible.guidelines:
        if item.scenario_type.value == "WANTS_DEFICIT":
            item.eligible_compensation_subcategories = []

    render_monthly_guidelines_expander(
        report_empty_eligible,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )
    info_txt = " ".join(str(c[0][0]) for c in mock_info.call_args_list if c[0])
    btn_labels = [str(c[0][0]) for c in mock_button.call_args_list if c[0]]
    assert "Tope Global del 30%" in info_txt
    assert any("Recortar Tope 30% en 2027-01" in lbl for lbl in btn_labels)

    from backend.domain.schemas.guidelines import EligibleBudgetSubcategory

    # Caso B: Fondo para Viajes (100 €) alcanza el exceso -> solo aparece Fondo para Viajes + TARGET_30_PCT
    mock_selectbox.reset_mock()
    mock_button.reset_mock()
    mock_info.reset_mock()
    for item in report_empty_eligible.guidelines:
        if item.scenario_type.value == "WANTS_DEFICIT":
            item.eligible_compensation_subcategories = [
                EligibleBudgetSubcategory(subcategory_id=22, name="Fondo para Viajes y Vacaciones", available_budget=100.0)
            ]

    render_monthly_guidelines_expander(
        report_empty_eligible,
        expanded=True,
        subcategories=subcats,
        categories=cats,
    )
    wants_sb = next(c for c in mock_selectbox.call_args_list if c[1].get("key") == "wants_comp_sub_2026-12_0")
    assert wants_sb[1]["options"] == [22, "TARGET_30_PCT"]


def test_resolve_sweep_amount_from_margin_modes():
    """Valida el cálculo de importe a barrer y margen en cuenta en PC (Spec 024)."""
    from frontend.services.guidelines_view import resolve_sweep_amount_from_margin

    assert resolve_sweep_amount_from_margin(150.0, "FULL") == (150.0, 0.0)
    assert resolve_sweep_amount_from_margin(150.0, "LEAVE_20") == (130.0, 20.0)
    assert resolve_sweep_amount_from_margin(150.0, "LEAVE_50") == (100.0, 50.0)
    assert resolve_sweep_amount_from_margin(150.0, "CUSTOM", 85.5) == (85.5, 64.5)
    # Acotamiento defensivo si el importe manual supera el disponible o es negativo
    assert resolve_sweep_amount_from_margin(150.0, "CUSTOM", 220.0) == (150.0, 0.0)
    assert resolve_sweep_amount_from_margin(15.0, "LEAVE_20") == (0.0, 15.0)
    # Fallback seguro ante valores inesperados
    assert resolve_sweep_amount_from_margin(90.0, "UNKNOWN") == (90.0, 0.0)


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
@patch("streamlit.radio")
@patch("streamlit.button")
@patch("streamlit.selectbox")
@patch("streamlit.toast")
@patch("streamlit.rerun")
def test_pc_sweep_margin_selector_dispatches_discounted_amount(
    mock_rerun,
    mock_toast,
    mock_selectbox,
    mock_button,
    mock_radio,
    mock_caption,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Verifica que al elegir 'Dejar 50 €' en el barrido PC se envíe (Sin Asignar - 50 €) al backend."""
    mock_expander.return_value.__enter__.return_value = MagicMock()

    def _mock_cols(spec):
        n = spec if isinstance(spec, int) else len(spec)
        return [MagicMock(__enter__=lambda self: self, __exit__=lambda self, *a: None) for _ in range(n)]

    mock_cols.side_effect = _mock_cols
    mock_radio.side_effect = lambda label, options, **kw: "LEAVE_50" if kw.get("key", "").startswith("sweep_margin_mode_") else options[0]
    mock_selectbox.side_effect = lambda label, options, **kw: options[0]
    mock_button.side_effect = lambda label, **kw: kw.get("key") == "btn_sweep_2025-10"

    api_mock = MagicMock()
    api_mock.sweep_month_surplus.return_value = {"success": True}

    cats = [{"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"}]
    subcats = [{"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3}]

    report = evaluate_monthly_guidelines(
        month_key="2025-10",
        month_name="Octubre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1000.0,
        real_wants=600.0,
        real_savings=200.0,  # 200 € sin asignar
    )
    report.is_cycle_end_window = True

    render_monthly_guidelines_expander(
        report,
        expanded=True,
        subcategories=subcats,
        categories=cats,
        api_client=api_mock,
    )

    api_mock.sweep_month_surplus.assert_called_once_with("2025-10", 150.0, 30, mode="DEFAULT_SAVINGS")








def test_build_sweep_split_allocations_and_fund_options_principle_8():
    """Spec 024: reparto al céntimo (última fila absorbe redondeo) y huchas destino en 3 bloques con Principio 8."""
    from frontend.services.guidelines_view import build_sweep_fund_options, build_sweep_split_allocations

    allocs = build_sweep_split_allocations(100.01, [(30, 50.0), (22, 50.0)])
    assert [a["subcategory_id"] for a in allocs] == [30, 22]
    assert round(sum(a["amount"] for a in allocs), 2) == 100.01
    assert [a["percentage"] for a in allocs] == [50.0, 50.0]

    allocs_3 = build_sweep_split_allocations(90.0, [(1, 33.3), (2, 33.3), (3, 33.4)])
    assert round(sum(a["amount"] for a in allocs_3), 2) == 90.0

    savings = [
        {"id": 30, "nombre": "Fondo de emergencia"},
        {"id": 31, "nombre": "Aportación Cuenta Conjunta (Ahorro Futuro)"},
    ]
    wants = [{"id": 22, "nombre": "Hucha de Ocio"}]
    needs = [{"id": 12, "nombre": "Hucha de Necesidades e Imprevistos"}]

    opts_incomplete = build_sweep_fund_options(savings, wants, needs, is_ef_completed=False)
    assert list(opts_incomplete.keys()) == [30, 12]  # Sin Deseos (Principio 8) ni puente conjunto
    opts_complete = build_sweep_fund_options(savings, wants, needs, is_ef_completed=True)
    assert list(opts_complete.keys()) == [30, 22, 12]
    assert "(Necesidades)" in opts_complete[12]


_SPLIT_CATS = [
    {"id": 1, "nombre": "Necesidades Básicas", "tipo": "gasto"},
    {"id": 2, "nombre": "Deseos y Estilo de vida", "tipo": "gasto"},
    {"id": 3, "nombre": "Ahorro e Inversión", "tipo": "ahorro"},
]
_SPLIT_SUBCATS = [
    {"id": 10, "nombre": "Alquiler", "categoria_id": 1},
    {"id": 12, "nombre": "Taller y Revisión", "categoria_id": 1, "is_fund": True},
    {"id": 22, "nombre": "Hucha de Ocio", "categoria_id": 2},
    {"id": 30, "nombre": "Fondo de emergencia", "categoria_id": 3},
]


def _cols_factory(spec, **_kw):
    n = spec if isinstance(spec, int) else len(spec)
    return [MagicMock(__enter__=lambda self: self, __exit__=lambda self, *a: None) for _ in range(n)]


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
@patch("streamlit.warning")
@patch("streamlit.checkbox")
@patch("streamlit.radio")
@patch("streamlit.button")
@patch("streamlit.selectbox")
@patch("streamlit.toast")
@patch("streamlit.rerun")
def test_pc_sweep_custom_split_50_50_dispatches_allocations(
    mock_rerun,
    mock_toast,
    mock_selectbox,
    mock_button,
    mock_radio,
    mock_checkbox,
    mock_warning,
    mock_caption,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Spec 024: preset 50/50 envía CUSTOM_SPLIT con 2 huchas y la hucha NEEDS con is_fund aparece como destino."""
    mock_expander.return_value.__enter__.return_value = MagicMock()
    mock_cols.side_effect = _cols_factory
    mock_checkbox.return_value = True
    mock_radio.side_effect = lambda label, options, **kw: (
        "SPLIT_50_50" if kw.get("key", "").startswith("sweep_split_preset_") else options[0]
    )
    mock_selectbox.side_effect = lambda label, options, **kw: options[kw.get("index", 0) or 0]
    mock_button.side_effect = lambda label, **kw: kw.get("key") == "btn_sweep_split_sweep_target_trad_2025-10"

    api_mock = MagicMock()
    api_mock.sweep_month_surplus.return_value = {"success": True}

    report = evaluate_monthly_guidelines(
        month_key="2025-10",
        month_name="Octubre",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=1000.0,
        real_wants=600.0,
        real_savings=200.0,  # 200 € sin asignar
        safety_status={"is_completed": True, "coverage_months": 3.0, "target_months": 3.0},
    )
    report.is_cycle_end_window = True

    render_monthly_guidelines_expander(
        report, expanded=True, subcategories=_SPLIT_SUBCATS, categories=_SPLIT_CATS, api_client=api_mock
    )

    preset_radio = next(c for c in mock_radio.call_args_list if c[1].get("key", "").startswith("sweep_split_preset_"))
    assert preset_radio[1]["options"] == ["SINGLE", "SPLIT_50_50", "SPLIT_80_20", "CUSTOM"]
    split_selects = [c for c in mock_selectbox.call_args_list if c[1].get("key", "").startswith("sweep_split_sub_")]
    assert split_selects and split_selects[0][1]["options"] == [30, 22, 12]

    api_mock.sweep_month_surplus.assert_called_once_with(
        "2025-10",
        200.0,
        mode="CUSTOM_SPLIT",
        allocations=[
            {"subcategory_id": 30, "amount": 100.0, "percentage": 50.0},
            {"subcategory_id": 22, "amount": 100.0, "percentage": 50.0},
        ],
    )


@patch("streamlit.expander")
@patch("streamlit.markdown")
@patch("streamlit.columns")
@patch("streamlit.caption")
@patch("streamlit.warning")
@patch("streamlit.checkbox")
@patch("streamlit.radio")
@patch("streamlit.button")
@patch("streamlit.selectbox")
def test_pc_pre_sweep_warning_requires_explicit_confirmation(
    mock_selectbox,
    mock_button,
    mock_radio,
    mock_checkbox,
    mock_warning,
    mock_caption,
    mock_cols,
    mock_markdown,
    mock_expander,
):
    """Spec 024: con >= 15 % sin asignar y sin pautas aplicadas, el barrido exige confirmación explícita."""
    mock_expander.return_value.__enter__.return_value = MagicMock()
    mock_cols.side_effect = _cols_factory
    mock_checkbox.return_value = False
    mock_radio.side_effect = lambda label, options, **kw: options[kw.get("index", 0) or 0]
    mock_selectbox.side_effect = lambda label, options, **kw: options[kw.get("index", 0) or 0]
    mock_button.side_effect = lambda label, **kw: kw.get("key") == "btn_sweep_2026-01"

    api_mock = MagicMock()
    report = evaluate_monthly_guidelines(
        month_key="2026-01",
        month_name="Enero",
        real_income=2000.0,
        budget_income=2000.0,
        real_needs=700.0,
        real_wants=400.0,
        real_savings=400.0,  # 500 € sin asignar (25 %)
        safety_status={"is_completed": False, "coverage_months": 1.0, "target_months": 3.0},
    )
    report.is_cycle_end_window = True

    render_monthly_guidelines_expander(
        report, expanded=True, subcategories=_SPLIT_SUBCATS, categories=_SPLIT_CATS, api_client=api_mock
    )

    warn_text = " ".join(str(c[0][0]) for c in mock_warning.call_args_list if c[0])
    assert "Antes de barrer" in warn_text
    assert "25.0 %" in warn_text
    confirm_calls = [c for c in mock_checkbox.call_args_list if c[1].get("key") == "chk_confirm_direct_sweep_2026-01"]
    assert len(confirm_calls) == 1
    # FE incompleto: Hucha de Ocio (Deseos) excluida como destino, Necesidades sí
    preset_radio = next(c for c in mock_radio.call_args_list if c[1].get("key", "").startswith("sweep_split_preset_"))
    assert preset_radio is not None
    sweep_btn = next(c for c in mock_button.call_args_list if c[1].get("key") == "btn_sweep_2026-01")
    assert sweep_btn[1].get("disabled") is True
    api_mock.sweep_month_surplus.assert_not_called()
