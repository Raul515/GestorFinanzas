# Plan de Implementación — Spec 024: Paquete A4 (Pautas Deterministas y Barrido de Cierre de Ciclo en Móvil + Margen en PC)

Ejecución estrictamente **fase a fase** en la rama `feat/spec-024-pautas-barrido-movil`, validando el 100 % de las pruebas acotadas al cierre de cada fase y respetando las puertas de confirmación SDD (`AGENTS.md` §2.2).

---

## Fase 1: Backend SSOT Móvil de Pautas/Barrido y Selector *"Dejar Margen"* en PC

- **Objetivo**: Construir el servicio SSOT que evalúa y ejecuta pautas, compensaciones y barrido para el Companion Móvil sin cálculos duplicados en cliente, enriquecer `GET /api/mobile/summary` con `guidelines_badge` y `applied_strategy_id`, exponer los endpoints autenticados `/api/mobile/guidelines*` e incorporar en PC (`guidelines_view.py`) el selector *"Dejar margen en cuenta"* para el Barrido de Fin de Ciclo.
- **Entregables**:
  1. `src/backend/domain/schemas/mobile.py`:
     - Añadir `applied_strategy_id: Optional[int] = None` a `MobileHistoricalTransactionItem`.
     - Definir `MobileGuidelinesBadgeSummary` (estado vivo para la tarjeta de `Mi Mes`), `MobileGuidelineSubcategoryOption` y `MobileMonthlyGuidelinesResponse` (envolviendo `MonthlyGuidelineReport`, metadatos `sweep_window_start_date`, `days_until_sweep_window`, `days_until_cycle_end`, `is_past_cycle`, `is_sweep_allowed`, `is_sweep_ready`, subcategorías elegibles de Ahorro/Deseos/Huchas de Deseos y ajustes compensatorios activos de `M` y `M+1`).
  2. `src/backend/services/mobile/guidelines_mobile_service.py` *(nuevo)* y actualización de `src/backend/services/mobile/summary_service.py`:
     - Resolver en servidor los totales reales del ciclo `YYYY-MM` (`real_income`, `budget_income`, `real_needs`, `real_wants`, `real_savings`, `safety_status`) reutilizando la lógica SSOT de `summary_service.py`.
     - `get_mobile_monthly_guidelines(db, month_key)` y `build_mobile_guidelines_badge(...)` integrado en `get_mobile_monthly_summary()`.
     - `execute_mobile_sweep(db, request)`: valida ventana estricta de 5 días o ciclo pasado cerrado (**Opción 4A**, `HTTP 400` fuera de ventana) y `0 < amount <= unassigned_amount + 0.01` (`HTTP 400`), delegando en `sweep_month_surplus()`.
     - Poblar `applied_strategy_id` en `_to_historical_transaction_item()`.
  3. `src/backend/api/routers/mobile.py`:
     - Endpoints protegidos con `Depends(verify_mobile_token)`:
       - `GET /api/mobile/guidelines` (`?month=YYYY-MM`)
       - `POST /api/mobile/guidelines/sweep`
       - `POST /api/mobile/guidelines/apply-strategy`
       - `POST /api/mobile/guidelines/revert-strategy`
       - `POST /api/mobile/guidelines/compensate-deficit`
       - `DELETE /api/mobile/guidelines/target-adjustments/{adjustment_id}`
  4. `src/frontend/services/guidelines_view.py` (Paridad en PC):
     - Añadir en la sección **`🧹 Barrido de Fin de Mes`** de PC el selector de margen (`Barrer 100 %` | `Dejar 20 €` | `Dejar 50 €` | `Importe manual`) calculando el importe efectivo a barrer tanto en `INHERIT_STRATEGY` (actualizando la vista previa proporcional) como en `DEFAULT_SAVINGS`.
  5. Pruebas automatizadas acotadas:
     - `tests/integration/test_mobile_guidelines_api.py` *(nuevo)*: autenticación `403`, paridad SSOT de evaluación mensual, `guidelines_badge` y `applied_strategy_id` en `/api/mobile/summary`, barrido parcial dejando margen + acumulación + reversión `MONTH_END_SWEEP`, bloqueo `HTTP 400` fuera de ventana de 5 días o por exceso sobre `Sin Asignar`, estrategias `FIRE`/`80-20` multi-hucha con validación Principio 8 / huchas de Deseos, y compensación + borrado de `MonthlyTargetAdjustment`.
     - `tests/unit/test_guidelines_view.py`: pruebas unitarias del cálculo de margen/importe de barrido en PC.
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/integration/test_mobile_guidelines_api.py tests/unit/test_guidelines_view.py tests/integration/test_mobile_api.py tests/integration/test_guidelines_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```

---

## Fase 2: Companion Móvil (`v1.11.0` / `code: 26` / `sw.js v30`) — Tarjeta Viva en `Mi Mes`, `GuidelinesModal` y Filtro `🧭 Pautas`

- **Objetivo**: Construir en la PWA/APK la tarjeta siempre visible `🧭 Pautas y Cierre de Ciclo` en `Mi Mes`, la vista dedicada `GuidelinesModal.tsx` con paridad completa (incluyendo margen en barrido, divisor multi-hucha 80/20, compensaciones de déficit, sincronización previa de cola offline y Modo Privacidad `👁️`), y el distintivo + chip de filtro `🧭 Pautas` en `Historial`.
- **Entregables**:
  1. `src/mobile/src/types.ts` y `src/mobile/src/services/api.ts`:
     - Interfaces TypeScript completas para `MobileGuidelinesBadgeSummary`, `MobileMonthlyGuidelinesResponse` y `applied_strategy_id`.
     - Funciones cliente REST autenticadas (`fetchMobileGuidelines`, `applyMobileGuidelineStrategy`, `revertMobileGuidelineStrategy`, `executeMobileSweep`, `compensateMobileDeficit`, `deleteMobileTargetAdjustment`) y caché de lectura offline por ciclo (`gestor_mobile_guidelines_cache`).
  2. `src/mobile/src/components/GuidelinesModal.tsx` *(nuevo)*:
     - *Segmented control* con auto-selección inteligente: **`🧹 Cierre y Barrido`** (en ventana `<= 5 días` o ciclo pasado operable) y **`🧭 Pautas 50/30/20`** (por defecto fuera de ventana).
     - En **`🧹 Cierre y Barrido`**: píldoras `Barrer 100 %` | `Dejar 20 €` | `Dejar 50 €` | `Manual`, modo `INHERIT_STRATEGY` vs `DEFAULT_SAVINGS`, selector de hucha de Ahorro (FE preseleccionado si `< 3 meses`), tarjeta verde `✅ Barrido Ejecutado` con `↩️ Deshacer Barrido` y tarjeta bloqueada informativa con fecha `DD/MM/AAAA` fuera de ventana (**Opción 4A**).
     - En **`🧭 Pautas 50/30/20`**: diagnóstico semáforo + FE, estrategias `FIRE`, `Sinking 50/50`, `Híbrido 80/20` (con conmutador `100 % | 50 % Colchón` y **divisor multi-hucha de 2 a 4 particiones en pasos del 5 % sumando 20,0 %**), `Bonus`, `↩️ Deshacer Estrategia`, y acciones de compensación de déficit (`M+1` partida fija o Tope 30 % + anular ajustes activos, amortiguar Necesidades y congelar Deseos fijos).
     - Modo solo lectura cuando `Offline`, sincronización previa automática si hay `PENDING_SYNC` / `PENDING_EDITS` (bloqueando si queda `SYNC_ERROR`) y cobertura 100 % de `usePrivacyMode()`.
  3. `src/mobile/src/components/MonthlySummaryView.tsx` y `src/mobile/src/App.tsx`:
     - Tarjeta siempre visible (**Opción 1A**) debajo de `💼 Nómina y Gastos Fijos` con acentos dinámicos y apertura de `GuidelinesModal`, disparando refresco coordinado de resumen, historial y huchas tras cada mutación.
  4. `src/mobile/src/components/SwipeableTransactionCard.tsx` y `src/mobile/src/components/HistoryView.tsx`:
     - Insignia **`🧭 Pauta`** en movimientos con `applied_strategy_id` (o prefijo legacy `[Pauta`), ocultando `✏️ Editar`, `🤝 Compartido` y `⚡ Atajo`.
     - Nuevo chip de filtro rápido **`🧭 Pautas`** en la barra de filtros de `HistoryView.tsx`.
  5. Subida de versión a **`1.11.0`** (`code: 26`) en `src/mobile/package.json` y `src/mobile/src/App.tsx`, `CACHE_NAME` `gestor-finanzas-mobile-v30` en `src/mobile/public-pwa/sw.js` y compilación `npm run build:pwa`.
- **Verificación**:
  ```powershell
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  .\venv\Scripts\pytest -v tests/integration/test_mobile_guidelines_api.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```

---

## Fase 3: Refinamiento Contable y UX (`Opción A Evolucionada`) — Huchas en los 3 Bloques, `➕ Nueva Hucha` y Barrido `%` Libre

- **Objetivo**: Incorporar las mejoras acordadas tras la prueba real en móvil: `🧭 Pautas 50/30/20` como pestaña principal + limpieza de `FONDO SEG.`, aviso preventivo en barrido cuando quedan pautas/alto `%` sin asignar, **Barrido Multi-Hucha con Reparto `%` Libre (`100 %`, `80/20`, `50/50` o manual)** en PC y Móvil, subcategoría base `"Hucha de Necesidades e Imprevistos"` y creación directa **`➕ Nueva Hucha`** en los 3 bloques (`Ahorro`, `Deseos`, `Necesidades`) compatible al 100 % con `Spec 022`.
- **Entregables**:
  1. **Dominio, BD y Huchas (`constants.py`, `models/categories.py`, `sqlite_db.py`, `schemas/personal_funds.py`, `personal_funds_service.py`, `routers/personal_funds.py`, `routers/mobile.py`)**:
     - Añadir `"Hucha de Necesidades e Imprevistos"` a `PERSONAL_CATEGORY_CATALOG` (`NEEDS`), columna `is_fund: bool` en `Subcategory` + migración defensiva y sembrado idempotente en `sqlite_db.py`.
     - Extender `is_eligible_personal_fund_subcategory()` a `NEEDS` (por keyword de reserva o `is_fund=True`), añadir `total_needs_reserves` a `PersonalFundsOverviewResponse` y crear `create_personal_fund()` (`POST /personal-funds` y `POST /api/mobile/personal-funds`).
  2. **Barrido Multi-Hucha `%` Libre (`schemas/guidelines.py`, `guidelines_application_service.py`, `guidelines_mobile_service.py`)**:
     - Añadir `allocations: Optional[List[AllocationItem]]` y modo `CUSTOM_SPLIT` en `SweepRequest` / `sweep_month_surplus()`, admitiendo cualquier hucha elegible (`SAVINGS`, `WANTS`, `NEEDS`), respetando Principio 8 (bloqueo de Deseos si FE `< 3 meses`), sincronización con `EmergencyFund` y reversión atómica.
     - Exponer `all_fund_subcategories` (con su `block`) en `MobileMonthlyGuidelinesResponse`.
  3. **Frontend PC (`guidelines_view.py`, `personal_funds_view.py`, `api/personal.py`, `api_client.py`)**:
     - Repartidor `%` libre (`100 %`, `80/20`, `50/50`, manual `1..4` filas) + aviso preventivo de alto `% Sin Asignar` sin pautas en `guidelines_view.py`.
     - Expander **`➕ Crear Nueva Hucha Personal`** y sección `🛒 Huchas y Provisiones de Necesidades` en `personal_funds_view.py`.
  4. **Companion Móvil (`GuidelinesModal.tsx`, `PersonalFundsView.tsx`, `offlineEngine.ts`, `api.ts`, `types.ts`, `sw.js v31`)**:
     - Eliminar `FONDO SEG. 60.0 / 6 m` y `🛡️ 60.0/6m`; invertir pestañas a `🧭 Pautas 50/30/20` (1ª, principal) | `🧹 Cierre y Barrido` (2ª); aviso preventivo con confirmación si queda alto `%` sin pautas; repartidor `%` libre multi-hucha (`100 %`, `80/20`, `50/50`, manual `1..4` filas).
     - Botón y modal **`➕ Nueva Hucha`** en `PersonalFundsView.tsx` (eligiendo bloque `Ahorro | Deseos | Necesidades`, nombre y meta opcional) + agrupación de los 3 bloques compatible con `FundDetailModal` (Spec 022), recompilando PWA (`sw.js v31`).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/integration/test_mobile_guidelines_api.py tests/integration/test_personal_funds_api.py tests/unit/test_guidelines_view.py tests/integration/test_guidelines_api.py
  .\venv\Scripts\python -m compileall -q src tests
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  ```

---

## Estado de Avance (30/12/2026)

| Bloque | Estado |
| :--- | :--- |
| Fase 1 — Backend SSOT móvil + margen PC | ✅ Commit `2c96ecd` (67/67 pruebas) |
| Fase 2 — Móvil `v1.11.0` (`GuidelinesModal`, tarjeta `Mi Mes`, filtro `🧭 Pautas`) | ✅ En árbol de trabajo (sin commit), probado en real por el usuario |
| Fase 3.1 — Dominio/BD (`is_fund`, Hucha de Necesidades, `create_personal_fund`, `POST /personal-funds` y `/api/mobile/personal-funds`) | ✅ En árbol de trabajo |
| Fase 3.2 — Barrido `CUSTOM_SPLIT` + `all_fund_subcategories`, `unassigned_percentage`, `has_any_applied_guideline` | ✅ En árbol de trabajo |
| Fase 3.3 — Frontend PC (`is_fund` en esquema `Subcategory`, repartidor `%`, aviso previo, `➕ Nueva Hucha`, sección Necesidades) | ✅ Completado (29/29 tests unitarios PC en verde) |
| Fase 3.4 — Móvil (pestañas invertidas, limpieza `FONDO SEG.`, aviso previo, repartidor `%`, `➕ Nueva Hucha`, soporte 3 bloques en `FundDetailModal`/`FundEvolutionChart`/`offlineEngine`, `sw.js v31`) | ✅ Completado |
| Fase 3.5 — Borrado híbrido seguro de huchas creadas por el usuario (`is_archived`, `is_default_fund`, `DELETE /personal-funds/{id}` y `/api/mobile/personal-funds/{id}`, botón `⚙️` en cabecera de `FundDetailModal`, selector jerárquico Categoría → Hucha destino en traspasos, filtrado de movimientos huérfanos + opción `(eliminada)` en edición Móvil/PC, columna `🗑️` en PC, `v1.11.4` / `code: 30` / `sw.js v34`) | ✅ Completado |
| Pruebas acotadas, `compileall`, `tsc`, `build:pwa` | ✅ Completado y validado en uso real por el usuario (`v1.11.4` / `code: 30` / `sw.js v34`) |
