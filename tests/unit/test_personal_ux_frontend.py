"""
Pruebas Unitarias para la Reestructuración de UX/UI del Frontend (Spec 013 / Spec 017).
Valida la arquitectura modular de navegación, visibilidad condicional del sidebar,
sincronización con session_state, confinamiento del banner de aportaciones y
optimización a 2 pestañas con navegación ágil de 1 clic en la Cuenta Personal.
"""

import ast
import os


def _frontend_path(*parts: str) -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "../../src/frontend", *parts))


def _read_file(*parts: str) -> str:
    with open(_frontend_path(*parts), "r", encoding="utf-8") as f:
        return f.read()


def test_app_py_syntax_and_compilation():
    """Valida que app.py compila sin errores sintácticos."""
    app_path = _frontend_path("app.py")
    assert os.path.exists(app_path), "src/frontend/app.py debe existir"
    parsed = ast.parse(_read_file("app.py"))
    assert parsed is not None


def test_app_py_sidebar_conditional_modular_navigation():
    """Valida los Requerimientos Funcionales RF-1 y RF-2 de la Spec 013."""
    code = _read_file("app.py")

    assert 'if context_mode == "👤 Mi Perfil Personal":' in code
    assert 'modulo_personal = st.sidebar.radio(' in code
    assert 'st.session_state["personal_active_module"]' in code
    assert '"📊 Presupuesto y Meses"' in code
    assert '"🧠 Inversión y Mercado (IA)"' in code
    assert '"⚙️ Ajustes y Sistema"' in code


def test_app_py_tab_lists_per_module():
    """Valida los Requerimientos Funcionales RF-3, RF-4 y RF-5 en app.py y personal_monthly_view.py."""
    app_code = _read_file("app.py")
    monthly_code = _read_file("views", "personal_monthly_view.py")

    assert 'if modulo_personal == "📊 Presupuesto y Meses":' in app_code
    assert '"📊 Resumen Anual"' in app_code
    assert '"📅 Gestión Mensual"' in app_code
    assert '"💼 Nómina y Fijos"' in app_code
    assert 'btn_personal_prev_month' in monthly_code
    assert 'btn_personal_next_month' in monthly_code
    assert 'personal_active_month_idx' in monthly_code

    assert 'elif modulo_personal == "🧠 Inversión y Mercado (IA)":' in app_code
    assert '"🌐 Radar Macro y Noticias"' in app_code
    assert '"🔍 Screener y Oportunidades"' in app_code
    assert '"🔬 Análisis Fundamental (Deep Dive)"' in app_code
    assert '"💬 Copiloto Patrimonial"' in app_code
    assert '"🏛️ Comité Asesor Multiagente"' in app_code

    assert 'elif modulo_personal == "⚙️ Ajustes y Sistema":' in app_code
    assert '"⚙️ Ciclo, Subcategorías y Fondo de Emergencia"' in app_code
    assert '"💾 Base de Datos y Copias de Seguridad"' in app_code
    assert '"🚀 Actualizaciones del Sistema"' in app_code


def test_app_py_household_banner_confinement():
    """Valida que el banner de aportación al hogar esté confinado exclusivamente a Presupuesto y Meses."""
    code = _read_file("app.py")

    pos_banner_call = code.find('render_personal_assisted_contribution_banner(year_selected)')
    pos_budget = code.find('if modulo_personal == "📊 Presupuesto y Meses":')
    pos_ai = code.find('elif modulo_personal == "🧠 Inversión y Mercado (IA)":')

    assert pos_banner_call != -1, "La llamada al banner asistido debe existir"
    assert pos_budget != -1, "El módulo de presupuesto debe existir"
    assert pos_ai != -1, "El módulo de IA debe existir"
    assert pos_budget < pos_banner_call < pos_ai


def test_app_py_subcategories_management_expander():
    """Valida la integración de gestión de subcategorías personalizadas y acceso al asistente en settings_view.py."""
    code = _read_file("views", "settings_view.py")

    pos_subcat_expander = code.find("🏷️ Administrar Subcategorías Personalizadas")
    pos_wizard_btn = code.find("🧭 Abrir Asistente Guiado")

    assert pos_subcat_expander != -1, "El expander de subcategorías personalizadas debe existir"
    assert pos_wizard_btn != -1, "El acceso directo al Asistente Guiado debe existir"
    assert pos_wizard_btn < pos_subcat_expander

    assert "api_client.create_subcategory" in code
    assert "api_client.update_subcategory" in code
    assert "api_client.delete_subcategory" in code


def test_app_py_subcategory_form_simplified_without_legacy_base_inputs():
    """Valida que el alta de subcategorías quedó simplificada (Spec 023) sin los campos legacy de Presupuesto BASE."""
    code = _read_file("views", "settings_view.py")
    assert "sel_new_subcat_parent" in code
    assert "txt_new_subcat_name" in code
    assert "sel_new_subcat_start_month" not in code
    assert "num_new_subcat_budget" not in code


def test_personal_monthly_view_tags_filter_and_edit_popover():
    """Valida los entregables de Fase 2 (Spec 021): etiquetas #, filtro con resumen neto y popover ✏️ alineado."""
    monthly_code = _read_file("views", "personal_monthly_view.py")
    assert 'key=f"tags_{mes_key}"' in monthly_code
    assert 'key=f"filter_tag_{mes_key}"' in monthly_code
    assert 'with st.popover("✏️", help="Editar transacción"):' in monthly_code
    assert "api_client.update_transaccion" in monthly_code
    assert "col_shared, col_reimb, col_edit, col_del" in monthly_code

    from frontend.views.personal_monthly_view import _parse_tags_input

    parsed = _parse_tags_input("Viaje-Roma, #navidad; viaje-roma  #Coche")
    assert parsed == ["#viaje-roma", "#navidad", "#coche"]


def test_api_client_update_transaccion_handles_200_and_400(monkeypatch):
    """Valida que update_transaccion envíe PUT /transactions/{id}, limpie caché en 200 y propague detalle 400."""
    from types import SimpleNamespace
    from frontend import api_client
    from frontend.api import http as api_http

    calls = []
    cache_cleared = []

    def fake_request(method, endpoint, **kwargs):
        calls.append((method, endpoint, kwargs))
        if endpoint.endswith("/42"):
            return SimpleNamespace(status_code=200, json=lambda: {"id": 42})
        return SimpleNamespace(
            status_code=400,
            json=lambda: {"detail": "El importe no puede ser inferior a los reembolsos."},
            text="bad request",
        )

    monkeypatch.setattr(api_http, "request", fake_request)
    monkeypatch.setattr(api_http, "clear_cache_hook", lambda name: cache_cleared.append(name))

    ok, msg = api_client.update_transaccion(
        42,
        fecha="2026-12-15",
        subcategoria_id=3,
        cantidad=55.5,
        concepto="Cena centro",
        tags=["#viaje-roma"],
    )
    assert ok is True
    assert "actualizada" in msg.lower()
    assert cache_cleared == ["clear_annual_cache"]
    assert calls[0][0] == "PUT"
    assert calls[0][1] == "/transactions/42"
    assert calls[0][2]["json"]["tags"] == ["#viaje-roma"]

    ok_err, msg_err = api_client.update_transaccion(99, cantidad=10.0)
    assert ok_err is False
    assert "reembolsos" in msg_err.lower()
