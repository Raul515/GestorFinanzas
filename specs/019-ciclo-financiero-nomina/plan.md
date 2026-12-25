# Plan de Implementación — Spec 019: Ciclo Financiero Configurable (De Nómina a Nómina)

Ejecución estrictamente **fase a fase** en la rama `feat/spec-019-ciclo-financiero-nomina`, validando el 100 % de las pruebas acotadas al cierre de cada fase y esperando autorización explícita antes de iniciar la siguiente.

---

## Fase 1: Modelo `FinancialCycleRule`, Motor SSOT de Ciclos y Endpoints de Configuración (Completada)

- **Objetivo**: Implementar la persistencia de reglas de vigencia de ciclo financiero, el motor matemático puro SSOT (partición continua sin huecos/solapes, regla de mayoría de días, ventana de gracia de 5 días y salvaguarda de estrategias) y la API REST de consulta/previsualización/actualización.
- **Entregables**:
  1. `src/backend/domain/models/financial_cycle.py` *(nuevo)*: modelo SQLAlchemy `FinancialCycleRule` (`id`, `effective_from_month`, `cycle_start_day`, `effective_start_date`, `created_at`).
  2. `src/backend/domain/schemas/financial_cycle.py` *(nuevo)*: esquemas Pydantic v2 (`FinancialCycleRuleItem`, `FinancialCycleConfigResponse`, `FinancialCyclePreviewResponse`, `FinancialCycleUpdateRequest`).
  3. `src/backend/database/componentes/sqlite_db.py` y `src/backend/services/backup_service.py`: registrar modelo en `Base.metadata`, migración defensiva idempotente y añadir `"financial_cycle_rules"` a `ESSENTIAL_TABLES`.
  4. `src/backend/utils/dates.py`: funciones puras `nominal_cycle_start_date(month_key, cycle_start_day)`, `nominal_cycle_key_for_start(start_date, cycle_start_day)`, `cycle_date_range(month_key, rules)`, `resolve_cycle_key(target_date, rules)`, `is_cycle_end_window(target_date, month_key, rules, window_days=5)`.
  5. `src/backend/services/financial_cycle_service.py` *(nuevo)*: lectura de reglas ordenadas, `preview_cycle_change(db, new_day, today)`, `update_cycle_start_day(db, new_day, today)` (incluyendo reemplazo de regla futura pendiente, ventana de gracia 0–5 días y salvaguarda frente a `AppliedGuidelineStrategy` en el tramo `[recent_start, today]`).
  6. `src/backend/api/routers/settings.py` *(nuevo)* y registro en `src/backend/api/main.py`: `GET /settings/financial-cycle`, `GET /settings/financial-cycle/preview`, `PUT /settings/financial-cycle`.
  7. Pruebas unitarias (`tests/unit/test_financial_cycle_service.py`) y de integración (`tests/integration/test_financial_cycle_api.py`).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_financial_cycle_service.py tests/integration/test_financial_cycle_api.py
  .\venv\Scripts\python -m compileall src tests
  ```

---

## Fase 2: Integración Contable Backend — Perfil Personal y API Móvil (Completada)

- **Objetivo**: Conectar todos los servicios contables del Perfil Personal y los endpoints del Companion Móvil al motor SSOT de ciclos, manteniendo la Cuenta Conjunta (`joint_*`) completamente intacta en meses naturales.
- **Entregables**:
  1. `src/backend/database/componentes/personal_repo.py`: `get_transactions(month)` usa `cycle_date_range(month, rules)`; comprobaciones de `current_ym` usan `resolve_cycle_key(target_date, rules)`.
  2. `src/backend/services/safety_guard.py`: `ensure_current_month_initialized()`, `get_effective_monthly_budgets()` y `resolve_monthly_needs()` usan `resolve_cycle_key()` y `cycle_date_range()`.
  3. `src/backend/services/personal_funds_service.py`: reemplaza `ref_date.strftime("%Y-%m")` por `resolve_cycle_key(ref_date, rules)` para `MonthlyBudget.month <= current_cycle_key`.
  4. `src/backend/services/guidelines_application_service.py` y `src/backend/api/routers/guidelines.py`: usa `cycle_date_range()` en filtros de transacciones por `month_key` y expone `cycle_start_date`, `cycle_end_date` e `is_cycle_end_window` en la respuesta/contexto mensual.
  5. `src/backend/services/copilot_tools.py` y `src/backend/components/tools/committee_tools.py`: `target_month` por defecto resuelto con `resolve_cycle_key()`.
  6. `src/backend/domain/schemas/mobile.py`, `src/backend/services/mobile/ingestion_service.py` (catálogo) y `src/backend/services/mobile/summary_service.py`: incluir `cycle_start_day` y `cycle_rules` en `/api/mobile/catalog`, y `cycle_start_day`, `cycle_start_date`, `cycle_end_date` en `/api/mobile/summary` usando `cycle_date_range()` y `resolve_cycle_key()`.
  7. Pruebas acotadas de regresión y nuevos casos (`day=1`, `day=25`, `day=5`, mes puente, `BASE` Día 1 del ciclo, Fondos y Móvil API).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_financial_cycle_service.py tests/unit/test_base_budget_lifecycle.py tests/unit/test_personal_funds_service.py tests/unit/test_mobile_sync_service.py tests/integration/test_financial_cycle_api.py tests/integration/test_mobile_api.py
  ```

---

## Fase 3: Interfaz PC (Streamlit) — Ajustes, Gestión Mensual, Pautas y Resumen Anual (Completada)

- **Objetivo**: Permitir configurar el día de inicio del mes financiero en Ajustes con vista previa en vivo, mostrar el rango real de cada ciclo en Gestión Mensual y Resumen Anual, y activar el Barrido según el cierre real del ciclo.
- **Entregables**:
  1. `src/frontend/api/personal.py` y `src/frontend/api_client.py`: wrappers `get_financial_cycle_config()`, `preview_financial_cycle_change(day)` y `update_financial_cycle_day(day)` con limpieza de cachés.
  2. `src/frontend/views/settings_view.py`: sección **📅 Ciclo Financiero Mensual (Perfil Personal)** con selector `1..28`, vista previa dinámica del mes puente / ventana de gracia de 5 días, nota de exclusión de Cuenta Conjunta y botón de guardado.
  3. `src/frontend/views/personal_monthly_view.py`: inicializar mes activo desde `current_month_key`, mostrar subtítulo `Ciclo: DD/MM/AAAA – DD/MM/AAAA` cuando no es mes natural y pasar `is_cycle_end_window` real al componente de pautas.
  4. `src/frontend/services/guidelines_view.py`: aceptar `is_cycle_end_window` desde el backend (manteniendo fallback compatible si no viene informado) en lugar del hardcodeo `today.day >= 26`.
  5. `src/frontend/views/personal_annual_view.py`: subtítulo discreto con el rango total cubierto por los 12 ciclos del año (`DD/MM/AAAA – DD/MM/AAAA`) cuando `cycle_start_day != 1`.
  6. Tests unitarios frontend (`tests/unit/test_guidelines_view.py` y tests de vista/cliente).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_guidelines_view.py tests/unit/test_financial_cycle_service.py tests/integration/test_financial_cycle_api.py
  .\venv\Scripts\python -m compileall src tests
  ```

---

## Fase 4: Paridad en Companion Móvil (PWA `v1.6.0` / `code: 17` / `sw.js v20`) (Completada)

- **Objetivo**: Garantizar que la app móvil (online y offline) calcule el ciclo actual, agrupe movimientos pendientes y renderice `Mi Mes`, calendarios multi-semana y gráfico lineal evolutivo exactamente alineados con el `cycle_start_day` y las reglas de ciclo del backend.
- **Entregables**:
  1. `src/mobile/src/types.ts` y `src/mobile/src/services/storage/cache.ts`: tipos `MobileCycleRuleItem`, campos `cycle_start_day`, `cycle_rules`, `cycle_start_date`, `cycle_end_date` y persistencia en `localStorage`.
  2. `src/mobile/src/utils/financialCycle.ts` *(nuevo)*: espejo determinista puro de `cycleDateRange()`, `resolveCycleKey()`, `getCurrentFinancialMonthString()` para operación 100 % offline.
  3. `src/mobile/src/services/offlineEngine.ts` y `src/mobile/src/utils/monthlyAnalytics.ts`: reemplazar filtros `date.startsWith(monthStr)` por comprobación de rango `[cycleStart, cycleEnd]`; adaptar `buildCalendarMatrix()` (semanas `L–D` del rango con indicador de cambio de mes) y `buildBlockEvolutionSeries()` (días exactos del rango `[cycleStart..min(today, cycleEnd)]`).
  4. `src/mobile/src/components/MonthlySummaryView.tsx`, `MonthlyCalendar.tsx`, `CategoryLineChart.tsx`, `CategoryDetailModal.tsx` y `App.tsx`: arrancar en el ciclo financiero actual, mostrar rango `DD/MM/AAAA – DD/MM/AAAA`, micro-etiquetas `25 Nov / 1 Dic` en calendario y fechas `DD/MM` en eje X del gráfico lineal.
  5. Bump a versión **`1.6.0`** (`code: 17`) en `package.json` y `App.tsx`, `CACHE_NAME` `gestor-finanzas-mobile-v20` en `public-pwa/sw.js` y compilación de `src/mobile/dist/` (`npm run build:pwa`).
- **Verificación**:
  ```powershell
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  .\venv\Scripts\pytest -v tests/integration/test_mobile_api.py
  ```
