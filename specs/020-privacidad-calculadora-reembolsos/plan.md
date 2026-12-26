# Plan de Implementación — Spec 020: Paquete A1 (Privacidad, Calculadora y Reembolsos Netos)

Ejecución estrictamente **fase a fase** en la rama `feat/spec-020-privacidad-calculadora-reembolsos`, validando el 100 % de las pruebas acotadas al cierre de cada fase y solicitando confirmación explícita antes de continuar a la siguiente.

---

## Fase 1: Frontend Móvil — Modo Privacidad (`👁️`) y Calculadora Integrada en Teclado (`+, -, ÷2, =`) (Completada)

- **Objetivo**: Entregar de inmediato las dos mejoras de UX diaria 100 % frontend sin riesgo contable (`RF-1` y `RF-2`), dejando el terreno listo para la Fase 3.
- **Entregables**:
  1. `src/mobile/src/utils/calculator.ts` *(nuevo)*: evaluador aritmético puro (sin `eval`) para `+`, `-`, `÷`, `×`, atajo `÷2`, redondeo a 2 decimales y protecciones ante división por cero / negativos.
  2. `src/mobile/src/components/NumericKeypad.tsx` y `QuickCaptureView.tsx`: micro-barra de operadores (`+`, `-`, `÷`, `÷2`, `=`), previsualización de expresión activa y resolución automática al pulsar Guardar.
  3. `src/mobile/src/context/PrivacyContext.tsx` *(nuevo)*: contexto React con estado persistido en `localStorage` (`gestor_mobile_privacy_mode`), toggle en cabecera (`App.tsx` con iconos `Eye` / `EyeOff` declarados en `react-ambient.d.ts`) y helper `formatEuroPrivacy(val, hidden)` aplicado en `MonthlySummaryView`, `MonthlyDonutChart`, `MonthlyCalendar`, `DayTransactionsSheet`, `CategoryLineChart`, `CategoryDetailModal`, `PersonalFundsView`, `HistoryView`, `SearchView` y tarjetas predictivas de `QuickCaptureView`.
  4. Compilación de verificación (`npx tsc --noEmit` y `npm run build:pwa`).
- **Verificación**:
  ```powershell
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  .\venv\Scripts\pytest -v tests/integration/test_mobile_api.py
  ```

---

## Fase 2: Backend SSOT — Modelo, Validaciones y Contabilidad Neta de Reembolsos (Bizums) (Completada)

- **Objetivo**: Implementar en SQLite y servicios SSOT el vínculo de reembolsos (`reimburses_transaction_id`, `reimburses_mobile_event_id`, `is_reimbursable`), evitando distorsionar los ingresos y el 50/30/20, con bloqueos `HTTP 400` ante excesos o impactos negativos en huchas.
- **Entregables**:
  1. `src/backend/domain/models/transactions.py` y `src/backend/database/componentes/sqlite_db.py`: añadir columnas `is_reimbursable`, `reimburses_transaction_id` (`ON DELETE SET NULL`), `reimburses_mobile_event_id` y migración defensiva idempotente con índices.
  2. `src/backend/domain/schemas/transactions.py` y `src/backend/domain/schemas/mobile.py`: exponer `is_reimbursable`, `reimburses_transaction_id`, `reimburses_mobile_event_id`, `reimbursed_amount` y `net_amount` (retrocompatibles).
  3. `src/backend/database/componentes/personal_repo.py` y `src/backend/services/transaction_service.py`: validación estricta al crear reembolso (`target` existe y es gasto, `sum(reimbursements) + amount <= target.amount`, guardia `validate_no_negative_fund_impact` si aplica) y cálculo de `reimbursed_amount` / `net_amount` por gasto.
  4. `src/backend/services/financial_calculator.py`, `src/backend/services/mobile/summary_service.py`, `src/backend/services/mobile/ingestion_service.py` y `src/backend/services/personal_funds_service.py`:
     - Excluir reembolsos vinculados de `Ingresos Netos` y deducirlos del gasto original `E` (incluyendo resolución de `reimburses_mobile_event_id` → `reimburses_transaction_id` en `process_mobile_sync`).
  5. Pruebas unitarias (`tests/unit/test_reimbursements_service.py`) y de integración (`tests/integration/test_reimbursements_api.py` + `tests/integration/test_mobile_api.py`).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_reimbursements_service.py tests/integration/test_reimbursements_api.py tests/unit/test_mobile_sync_service.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```

---

## Fase 3: UI PC (Streamlit) y Companion Móvil (`v1.7.0` / `code: 18` / `sw.js v21`) para Reembolsos (Completada)

- **Objetivo**: Exponer el flujo completo de gastos compartidos y vinculación de reembolsos Bizum tanto en PC (Streamlit) como en la App Móvil (online y offline), compilando la PWA `v1.7.0`.
- **Entregables**:
  1. `src/frontend/api/personal.py`, `src/frontend/api_client.py` y `src/frontend/views/personal_monthly_view.py`: checkbox `🤝 Compartido / Espero reembolso` al registrar gasto, visualización `Bruto → Neto (Reembolsado: X €)` y popover `💸 Reembolso` por fila con validación del máximo reembolsable.
  2. `src/mobile/src/types.ts`, `src/mobile/src/services/api.ts`, `src/mobile/src/services/offlineEngine.ts` y `src/mobile/src/utils/monthlyAnalytics.ts`: soporte completo online/offline de `is_reimbursable`, `reimburses_transaction_id`, `reimburses_mobile_event_id`, `reimbursed_amount` y `net_amount` en resúmenes, Donut, calendarios y evolución.
  3. `src/mobile/src/components/QuickCaptureView.tsx`, `HistoryView.tsx`, `SearchView.tsx`, `DayTransactionsSheet.tsx`: píldora `🤝 Compartido` en modo gasto, selector **"🔗 Compensar un gasto reciente"** en modo ingreso y visualización clara del importe neto vs bruto.
  4. Bump a versión **`1.7.0`** (`code: 18`) en `src/mobile/package.json` y `App.tsx`, `CACHE_NAME` `gestor-finanzas-mobile-v21` en `src/mobile/public-pwa/sw.js` y build `src/mobile/dist/` (`npm run build:pwa`).
- **Verificación**:
  ```powershell
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  .\venv\Scripts\pytest -v tests/unit/test_reimbursements_service.py tests/integration/test_reimbursements_api.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```
