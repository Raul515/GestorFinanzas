# Plan Técnico Spec 018: Estado de Fondos/Huchas, Ciclo Real del Presupuesto BASE y Compensación Segura

Este plan técnico desarrolla la [Especificación 018](file:///c:/Users/Raul_515/Desktop/ProyectosAntigravity/GestorFinanzas/specs/018-estado-fondos-huchas/spec.md) en **4 fases estrictamente secuenciales** sobre la rama `feat/spec-018-estado-fondos-huchas`. Al concluir cada fase con el 100 % de sus pruebas en verde, el agente se detendrá obligatoriamente para solicitar autorización del usuario antes de pasar a la fase siguiente.

---

## Fase 1 — Ciclo Real de `Presupuesto BASE`, Prioridad de Personalizados, Materialización Día 1 y Compensación RF-9 Segura

**Objetivo:** Corregir la herencia virtual de `"BASE"` (materializando únicamente en el Día 1 real y respetando al 100 % los presupuestos personalizados incluidos `0,00 €`), sincronizar `MonthlyBudget` (`<= actual`) sobre `Fondo de emergencia`, y blindar RF-9 evitando recortes falsos sobre `0 €` mediante filtro `>= compensación` + respaldo automático sobre el tope global `30 %` de `M+1`.

### Entregables y Cambios Planificados
1. **Modelos SQLite (`src/backend/domain/models/`):**
   - En `budgets.py` y `__init__.py`: modelo `BudgetMonthInitialization` (`month` PK, `initialized_at`, `source` in `{"BASE_DAY1", "CUSTOM_FULL"}`).
   - En `guidelines.py` y `__init__.py`: modelo `MonthlyTargetAdjustment` (`id`, `month`, `block`, `amount`, `source_month`, `description`, `created_at`) para persistir recortes compensatorios sobre el bloque `WANTS` (`30 %`).
2. **Motor `BASE` Día 1 y Sincronización `Fondo de emergencia`:**
   - `src/backend/services/safety_guard.py`: crear `ensure_current_month_initialized(db, today_date=None)` idempotente; refactorizar `get_effective_monthly_budgets(db, month)` eliminando la fusión virtual de `"BASE"` sobre meses pasados/futuros (materializando únicamente `current_ym` si procede).
   - `src/backend/services/budget_sync_service.py` *(o helper compartido en servicios)*: propagar deltas de `MonthlyBudget` (`month != "BASE"` y `month <= current_ym`) sobre `EmergencyFund.current_balance` + `sync_fund_state()`, y ejecutar `apply_base_diff_to_current_month()` cuando el usuario actualice `"BASE"` con la casilla activada.
   - `src/backend/database/componentes/personal_repo.py` y `src/backend/api/routers/budgets.py`: soportar `mark_custom_full` / `propagate_to_current_month` en `/budgets/bulk` sin romper contratos previos; invocar sincronización de `Fondo de emergencia` en `create_budget()` / `save_budgets_bulk()`.
   - `src/backend/api/main.py`: llamar a `ensure_current_month_initialized(db)` de forma segura en arranque cuando `"BASE"` tenga al menos una partida configurada.
3. **Compensación RF-9 Segura y Ajuste del Tope `30 %`:**
   - `src/backend/domain/schemas/guidelines.py`: añadir `WANTS_TARGET_COMPENSATION_NEXT_MONTH` a `DeficitActionType` (soportando también `WANTS_COMPENSATION_NEXT_MONTH` cuando `target_subcategory_id is None`), campos opcionales `wants_target_adjustment` / `effective_target_wants` en `MonthlyGuidelineReport` y meta ajustada en `MonthlyGuidelineRequest`.
   - `src/backend/services/guidelines_application_service.py`: validar `budget_val >= request.amount` en `WANTS_COMPENSATION_NEXT_MONTH` y `NEEDS_ABSORPTION_CURRENT_WANTS` (lanzando `ValueError` -> `HTTP 400`), persistir `MonthlyTargetAdjustment` cuando aplique al tope `30 %` de `M+1`, e inyectar `wants_target_adjustment` al evaluar `get_monthly_guidelines_report()`.
   - `src/backend/services/guidelines_service.py` y `src/backend/services/financial_calculator.py`: descontar `wants_target_adjustment` en `target_wants = max(0.0, round(0.30 * real_income - wants_target_adjustment, 2))` conservando compatibilidad de firma con llamadas previas.
4. **Interfaz Streamlit Fase 1:**
   - `src/frontend/api/personal.py` & `api_client.py`: soporte de `mark_custom_full`, `propagate_diff` y carga de ajustes compensatorios en resumen mensual (`get_monthly_target_adjustments` o incluido en `monthly_guideline_report` / `/budgets/`).
   - `src/frontend/views/personal_monthly_view.py`: en *Personalizar Presupuesto de X*, guardar enviando `mark_custom_full=True`; si un mes futuro aún está vacío, mostrar botón `"📋 Precargar desde Presupuesto BASE"`; aplicar/mostrar la meta ajustada del `30 %` en tarjetas de categoría/gráfico 50/30/20 cuando haya compensación activa del mes previo.
   - `src/frontend/views/settings_view.py`: checkbox `"☑ Aplicar cambios modificados al mes en curso (YYYY-MM)"` en Presupuesto Base y eliminación de ceros artificiales en meses pasados al crear subcategoría personalizada.
   - `src/frontend/services/guidelines_view.py`: filtrar selector de compensación RF-9 exclusivamente a subcategorías con presupuesto `>= exceso`; si ninguna subcategoría alcanza el importe, cambiar automáticamente el botón a compensación sobre el **Tope Global del `30 %` en `M+1`**.

### Verificación Fase 1
- `.\venv\Scripts\python -m compileall -q src tests`
- `.\venv\Scripts\pytest -v tests/unit/test_base_budget_lifecycle.py tests/unit/test_guidelines_service.py tests/unit/test_guidelines_view.py tests/unit/test_safety_guard_service.py tests/integration/test_guidelines_api.py tests/integration/test_safety_guard_api.py tests/integration/test_emergency_fund_sync.py`

---

## Fase 2 — Dominio, Modelos SQLite y Motor SSOT de Fondos Personales

**Objetivo:** Construir el núcleo de negocio desacoplado de **Estado Fondos / Huchas**: filtro canónico de subcategorías, tablas `PersonalFundMovement` / `PersonalFundConfig`, esquemas Pydantic v2 y servicio puro `personal_funds_service.py`.

### Entregables y Cambios Planificados
1. **`src/backend/domain/constants.py`:** añadir `JOINT_SAVINGS_SUBCATEGORY_NAME` e `is_eligible_personal_fund_subcategory(category, subcategory)` excluyendo `"Aportación Cuenta Conjunta (Ahorro Futuro)"`.
2. **`src/backend/domain/models/personal_funds.py` [NEW] y `__init__.py`:** `PersonalFundMovement` (`WITHDRAWAL`, `RESET`, `TRANSFER_OUT`, `TRANSFER_IN`) y `PersonalFundConfig` (`target_amount`).
3. **`src/backend/domain/schemas/personal_funds.py` [NEW]:** esquemas Pydantic v2 100 % en inglés para saldos, movimientos, retiradas, puesta a 0 €, traspasos, metas y alertas de emergencia.
4. **`src/backend/services/personal_funds_service.py` [NEW]:** cómputo acumulado (`Presupuestado <= actual + Transacciones + Ajuste_Ajustes + Traspasos_In - Retiradas - Traspasos_Out`), operaciones atómicas (`withdraw`, `reset`, `transfer`, `update_config`, `delete_movement`), sincronización con `EmergencyFund` + `sync_fund_state()`, y verificación `validate_no_negative_fund_impact()`.

### Verificación Fase 2
- `.\venv\Scripts\python -m compileall -q src tests`
- `.\venv\Scripts\pytest -v tests/unit/test_personal_funds_service.py`

---

## Fase 3 — Endpoints REST, Guardias Anti-Negativo (`HTTP 400`) y Backup

**Objetivo:** Exponer la API `/personal-funds/*`, blindar las operaciones transversales que reducen fondos ya retirados e integrar las nuevas tablas en copias de seguridad.

### Entregables y Cambios Planificados
1. **`src/backend/api/routers/personal_funds.py` [NEW] y `src/backend/api/main.py`:** registrar `/personal-funds/` (`GET /`, `POST /{id}/withdraw`, `POST /{id}/reset`, `POST /transfer`, `PUT /{id}/config`, `DELETE /movements/{id}`).
2. **Guardias transversales `HTTP 400`:**
   - `src/backend/api/routers/transactions.py` / `transaction_service.py` (`DELETE /transactions/{id}`).
   - `src/backend/services/guidelines_application_service.py` (`revert_guideline_strategy`, devolviendo `HTTP 400` vía `ValueError` en `routers/guidelines.py`).
   - `src/backend/database/componentes/personal_repo.py` (`save_budgets_bulk`, `create_budget`, y recuento de `personal_fund_movements` en `check_subcategory_usage`).
3. **`src/backend/services/backup_service.py`:** añadir `"personal_fund_movements"` y `"personal_fund_configs"` (y `"budget_month_initializations"`, `"monthly_target_adjustments"`) a `ESSENTIAL_TABLES`.

### Verificación Fase 3
- `.\venv\Scripts\python -m compileall -q src tests`
- `.\venv\Scripts\pytest -v tests/integration/test_personal_funds_api.py tests/integration/test_transactions_api.py tests/integration/test_guidelines_api.py`

---

## Fase 4 — Interfaz Streamlit (`🏦 Estado Fondos / Huchas`), Documentación y Hoja de Ruta Móvil

**Objetivo:** Entregar la 3ª pestaña operativa en Streamlit, actualizar la documentación viva del proyecto e incorporar la hoja de ruta móvil futura (Spec 016).

### Entregables y Cambios Planificados
1. **`src/frontend/api/personal.py` & `api_client.py`:** clientes HTTP con invalidación de caché y manejo detallado de mensajes `HTTP 400`.
2. **`src/frontend/views/personal_funds_view.py` [NEW] y `src/frontend/app.py`:** pestaña `"🏦 Estado Fondos / Huchas"`, KPIs agregados, secciones diferenciadas (*Ahorro e Inversión* vs *Huchas de Deseos*), barras de progreso, acciones (*Retirar X €*, *Poner a 0 €*, *Traspasar*, *Meta €*), advertencia constitucional (Principio 8) al bajar de 3 meses el Fondo de emergencia, desglose de saldo inicial en Ajustes e historial global con fecha `DD/MM/AAAA` y reversión `🗑️`.
3. **Documentación:** actualizar `specs/README.md`, `README.md` y `MEMORY.md` (incluyendo la hoja de ruta futura de integración móvil Spec 016).

### Verificación Fase 4
- `.\venv\Scripts\python -m compileall -q src tests`
- `.\venv\Scripts\pytest -v tests/unit/test_personal_funds_view.py tests/unit/test_categories_client.py`
