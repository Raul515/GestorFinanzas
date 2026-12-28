# Plan de Implementación — Spec 022: Paquete A3 (Vista de Detalle de Huchas Móvil)

Ejecución estrictamente **fase a fase** en la rama `feat/spec-022-detalle-huchas-movil`, validando el 100 % de las pruebas acotadas al cierre de cada fase y solicitando confirmación explícita antes de continuar a la siguiente (salvo instrucción expresa del desarrollador).

---

## Fase 1: Backend SSOT — Serie Cronológica `ledger_events` en `PersonalFundsOverviewResponse` (Completada)

- **Objetivo**: Exponer en `GET /personal-funds/` y `GET /api/mobile/personal-funds` el libro mayor cronológico exacto (`ledger_events`) de todas las huchas elegibles sin descuadres frente a `available_balance`.
- **Entregables**:
  1. `src/backend/domain/schemas/personal_funds.py`: añadir `PersonalFundLedgerEventType`, `PersonalFundLedgerEvent` y el campo `ledger_events: List[PersonalFundLedgerEvent]` en `PersonalFundsOverviewResponse`.
  2. `src/backend/services/personal_funds_service.py`: construir `ledger_events` unificando:
     - `ADJUSTMENT` (cuando `abs(manual_adjustment) > 0` en Fondo de Emergencia, fechado al inicio de la serie).
     - `BUDGET` (`MonthlyBudget` `!= 'BASE'` y `<= current_ym` con `amount > 0`, fechado en el Día 1 real de su ciclo financiero vía `get_financial_cycle_range_for_month`).
     - `CONTRIBUTION` (`Transaction` sobre subcategorías de huchas con `reimburses_transaction_id IS NULL`, usando importe neto tras reembolsos vinculados Spec 020, `tags` Spec 021 e indicador `is_strategy_managed`).
     - `WITHDRAWAL`, `RESET`, `TRANSFER_IN`, `TRANSFER_OUT` (`PersonalFundMovement`).
  3. Pruebas unitarias y de integración (`tests/unit/test_personal_funds_service.py` y `tests/integration/test_mobile_api.py`) verificando que la suma de `signed_amount` por `subcategory_id` en `ledger_events` cuadra exactamente con `available_balance` en todos los escenarios (saldo inicial FE, presupuestos, reembolsos Bizum, retiradas y traspasos).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_personal_funds_service.py tests/integration/test_personal_funds_api.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```

---

## Fase 2: Companion Móvil (`v1.9.0` / `code: 20` / `sw.js v24`) — `FundDetailModal` (`Acciones` + `Evolución` `1A` + `Desglose`), Micro-Celebración y Limpieza de Tarjetas (Completada)

- **Objetivo**: Implementar la experiencia táctil completa de detalle de hucha con *swipe*, acción directa `+ Aportar` (Opción 1A), gráfico evolutivo con rango `1A` por defecto, desglose con historial exclusivo, integración de `PENDING_EDITS` y Modo Privacidad `👁️`.
- **Entregables**:
  1. `src/mobile/src/types.ts` y `src/mobile/src/services/offlineEngine.ts`:
     - Tipado `PersonalFundLedgerEvent` en `PersonalFundsOverviewData`.
     - Ampliación de `projectOfflinePersonalFundsOverview()` para proyectar `pendingTransactions`, `pendingEdits` (Spec 021) y `queuedFundMovements` tanto sobre `funds` como sobre `ledger_events`.
  2. `src/mobile/src/utils/fundAnalytics.ts` *(nuevo)*:
     - Construcción pura de la serie evolutiva filtrada por ventana **`3M` | `6M` | `1A` *(defecto)* | `Todo`** con punto de apertura exacto al inicio del rango, métricas de ritmo medio por ciclo y estimación de ciclos hasta la meta.
  3. `src/mobile/src/components/FundEvolutionChart.tsx` *(nuevo)*:
     - Gráfico lineal SVG interactivo de saldo acumulado con píldoras `3M | 6M | 1A | Todo` (`1A` por defecto), línea horizontal punteada de `Meta`, inspección táctil por fecha (`DD/MM/AAAA`) y soporte completo de `PrivacyContext` (`formatEuro` y `formatCompactEuro(val, isPrivacyMode)`).
  4. `src/mobile/src/components/FundDetailModal.tsx` *(nuevo)*:
     - Vista multi-pantalla con *swipe* (`⚡ Acciones` ↔ `📈 Evolución` ↔ `📊 Desglose`), sin botón `👁️` extra en cabecera.
     - En `⚡ Acciones`: tarjeta hero con micro-celebración visual al `>= 100 %` (y vibración/celebración al cruzar el `100 %`), más formularios en línea para `➕ Aportar` (Opción 1A con `#hashtags` y aviso si excede Deseos 30 %), `💸 Retirar`, `🔁 Traspasar` y `🎯 Meta` (con aviso Principio 8 en Fondo de Emergencia).
     - En `📊 Desglose`: bloques de composición del saldo, KPIs de ritmo/meta e historial filtrado exclusivo de esa hucha con opción de cancelar pendientes o deshacer retiradas/traspasos.
  5. `src/mobile/src/components/PersonalFundsView.tsx` y `src/mobile/src/App.tsx`:
     - Limpieza de las tarjetas principales (Opción 2A: retirar botones `Meta` y `Retirar` de cada tarjeta, haciéndolas pulsables con `›` hacia `FundDetailModal`).
     - Conexión de `onContributeFund` → `handleSaveExpense`, `pendingEdits`, resúmenes mensuales y subcategorías desde `App.tsx`.
  6. Bump a **`1.9.0`** (`code: 20`) en `src/mobile/package.json` y `App.tsx`, `CACHE_NAME` `gestor-finanzas-mobile-v24` en `src/mobile/public-pwa/sw.js` y compilación `npm run build:pwa`.
- **Verificación**:
  ```powershell
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  .\venv\Scripts\pytest -v tests/unit/test_personal_funds_service.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```
