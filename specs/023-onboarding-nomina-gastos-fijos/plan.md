# Plan de Implementación — Spec 023: Paquete A7 (Onboarding Guiado y Gestión Híbrida de Nómina y Gastos Fijos)

Ejecución estrictamente **fase a fase** en la rama `feat/spec-023-onboarding-nomina-gastos-fijos`, validando el 100 % de las pruebas acotadas al cierre de cada fase y respetando las puertas de confirmación SDD (`AGENTS.md` §2.2).

---

## Fase 1: Backend SSOT, Migración Transparente y Contratos REST (PC + Móvil) *(Completada)*

- **Objetivo**: Construir las entidades `FixedCommitmentTemplate` y `MonthlyFixedCommitment`, su migración automática sin pérdida desde `monthly_budgets`, el servicio SSOT sincronizado con `MonthlyBudget` / `SafetyGuard` / `PersonalFunds` / `Guidelines RF-9`, y los endpoints REST para PC y Companion Móvil.
- **Entregables**:
  1. `src/backend/domain/models/fixed_commitments.py` *(nuevo)* y registro en `src/backend/domain/models/__init__.py`:
     - Modelos SQLAlchemy 2.0 `FixedCommitmentTemplate` y `MonthlyFixedCommitment`.
  2. `src/backend/domain/schemas/fixed_commitments.py` *(nuevo)* y extensión de `src/backend/domain/schemas/mobile.py`:
     - Esquemas Pydantic v2 para CRUD de plantillas (`charge_day` validado `1..28` o `None`), ajustes por ciclo, estado/aplicación de Onboarding (entradas ilimitadas) e ítems enriquecidos con `due_date` en `MobileMonthlySummaryResponse`.
  3. `src/backend/database/componentes/sqlite_db.py`, `personal_repo.py` y `src/backend/services/backup_service.py`:
     - Migración defensiva e inicialización idempotente desde `monthly_budgets` (`"BASE"` y `"YYYY-MM"` con `amount > 0`) garantizando `0,00 €` de desviación.
     - Inclusión de `fixed_commitment_templates` y `monthly_fixed_commitments` en `ESSENTIAL_TABLES`.
     - Bloqueo en `check_subcategory_usage()` / `delete_subcategory()` cuando una subcategoría personalizada tenga compromisos fijos vinculados (`HTTP 409` / `ValueError`).
  4. `src/backend/services/fixed_commitment_service.py` *(nuevo)* + integración en `safety_guard.py`, `guidelines_application_service.py` y `services/mobile/summary_service.py`:
     - `get_onboarding_status()`, `apply_onboarding_setup()`, CRUD de plantillas con propagación opcional al ciclo actual, edición/reset de importe en `monthly_fixed_commitments` (sin alta de puntuales huérfanos) y recálculo atómico de `MonthlyBudget` con `validate_no_negative_fund_impact()` y `apply_ef_budget_delta()`.
     - Materialización Día 1 en `ensure_current_month_initialized()` copiando plantillas activas a `monthly_fixed_commitments`.
     - Ajuste coherente en `_decrement_budget_with_base_fallback()` si `RF-9` recorta presupuesto de `Deseos` en `M+1`.
  5. `src/backend/api/routers/fixed_commitments.py` *(nuevo)*, registro en `src/backend/api/main.py` y endpoints espejo en `src/backend/api/routers/mobile.py` (con `X-Mobile-Pairing-Token`).
  6. Pruebas automatizadas acotadas:
     - `tests/unit/test_fixed_commitment_service.py` *(nuevo)* y `tests/integration/test_fixed_commitments_api.py` *(nuevo)* cubriendo migración desde `BASE`/`YYYY-MM`, onboarding ilimitado con `charge_day`, pausa/reactivación, edición puntual de ciclo + reset, guardias `HTTP 400` de huchas, protección `HTTP 409` de subcategorías, materialización Día 1 y resumen móvil.
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_fixed_commitment_service.py tests/integration/test_fixed_commitments_api.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```

---

## Fase 2: Frontend PC (Streamlit) — Asistente Guiado, Pestaña `💼 Nómina y Fijos` y Limpieza de Formularios de 25 Casillas *(Completada)*

- **Objetivo**: Incorporar en PC el Asistente de Configuración Inicial de 4 pasos, la nueva 4ª pestaña `💼 Nómina y Fijos` y la edición limpia de importes fijos del ciclo en `📅 Gestión Mensual`, retirando los dos formularios antiguos de ~25 subcategorías.
- **Entregables**:
  1. `src/frontend/api/personal.py` y `src/frontend/api_client.py`:
     - Métodos cliente HTTP con invalidación de caché para `status`, `onboarding`, CRUD de plantillas y edición/reset de fijos mensuales.
  2. `src/frontend/views/fixed_commitments_view.py` *(nuevo)* y `src/frontend/app.py`:
     - **Asistente Guiado de 4 Pasos** (`@st.dialog` / flujo paso a paso): autodisparo no bloqueante en BD vacía (*"Configurar más tarde"*) y apertura precargada desde **`🧭 Asistente Guiado`**, soportando entradas ilimitadas con `Nombre`, `Subcategoría`, `Importe (€)` y `Día habitual opcional (1..28)`.
     - **4ª Pestaña `💼 Nómina y Fijos`** en `📊 Presupuesto y Meses`: KPIs de ingresos/gastos/ahorro fijo y margen libre variable, listado agrupado por bloques con `✏️ Editar`, `⏸️ Pausar/Reactivar`, `🗑️ Eliminar` y formulario `+ Añadir Partida Fija`.
  3. `src/frontend/views/personal_monthly_view.py` y `src/frontend/views/settings_view.py`:
     - Retirar `✏️ Personalizar Presupuesto de {Mes}` y sustituirlo por **`📌 Nómina y Fijos de {Mes}`** (edición de importe en ese ciclo o restablecer a plantilla).
     - Retirar `⚙️ Formulario de Configuración del Presupuesto Base` de Ajustes, simplificar el alta de subcategorías personalizadas a `Categoría + Nombre` y añadir acceso directo a `💼 Nómina y Fijos` y `🧭 Asistente Guiado`.
  4. Pruebas unitarias de frontend PC (`tests/unit/test_fixed_commitments_view.py` y adaptación de tests de vistas afectados).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_fixed_commitments_view.py tests/unit/test_frontend_views.py
  .\venv\Scripts\python -m compileall -q src tests
  ```

---

## Fase 3: Companion Móvil (`v1.10.0` → `v1.10.3` / `code: 25` / `sw.js v29`) — Asistente, `💼 Nómina y Fijos` y Conmutador `📌 Fijos` en Calendario y Evolución *(Completada)*

- **Objetivo**: Llevar al móvil el Asistente de 4 pasos, la gestión de `💼 Nómina y Fijos` (`Este Ciclo | Plantilla Mensual`) con lectura offline + edición online, el recordatorio activable `📌 Fijos` en el Calendario de `Mi Mes` y soporte 100 % de Modo Privacidad `👁️`.
- **Entregables**:
  1. `src/mobile/src/types.ts` y `src/mobile/src/services/api.ts`:
     - Tipos `MobileFixedCommitmentTemplate`, `MobileMonthlyFixedCommitmentItem`, `MobileOnboardingStatus` y llamadas REST autenticadas con `X-Mobile-Pairing-Token`.
  2. `src/mobile/src/components/OnboardingWizardModal.tsx` *(nuevo)*:
     - Flujo táctil de 4 pasos con píldoras sugeridas, entradas ilimitadas con `charge_day` opcional (`1..28`), barra 50/30/20 en vivo, autodisparo en BD vacía (*"Configurar más tarde"*) y precarga online para usuarios actuales.
  3. `src/mobile/src/components/FixedCommitmentsModal.tsx` *(nuevo)*:
     - Pestañas **`Este Ciclo`** (editar importe puntual del recibo en el mes o restablecer a plantilla) y **`Plantilla Mensual`** (crear, editar, pausar/reactivar, eliminar fijos + botón `🧭 Asistente`), modo solo lectura cuando la app está `Offline` y enmascaramiento total con `PrivacyContext` (`👁️`).
  4. `src/mobile/src/components/MonthlySummaryView.tsx`, `MonthlyCalendarGrid.tsx`, `DayTransactionsSheet.tsx`, `CategoryDetailModal.tsx`, `ConnectionModal.tsx` y `App.tsx`:
     - Botón/tarjeta **`💼 Nómina y Fijos`** en `Mi Mes` y acceso en `ConnectionModal` (`⚙️`).
     - Conmutador **`📌 Fijos`** en la cabecera del Calendario (`gestor_mobile_calendar_show_fixed` en `localStorage`): muestra marcador `📌` en días con recibos fijos previstos y sección informativa separada en el popover del día sin doble suma.
  5. Bump a **`1.10.0`** (`code: 22`) en `src/mobile/package.json` y `App.tsx`, `CACHE_NAME` `gestor-finanzas-mobile-v26` en `src/mobile/public-pwa/sw.js` y compilación `npm run build:pwa`.
- **Verificación**:
  ```powershell
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  .\venv\Scripts\pytest -v tests/integration/test_fixed_commitments_api.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```
