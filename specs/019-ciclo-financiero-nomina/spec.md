# Especificación 019: Ciclo Financiero Configurable (De Nómina a Nómina)

- **Estado**: Completada (Implementada y verificada en las 4 fases, pendiente de prueba real y fusión a `develop`)
- **Rama de trabajo**: `feat/spec-019-ciclo-financiero-nomina` (nacida de `develop`)
- **Ámbito**: Exclusivo del **Perfil Personal** (Backend FastAPI/SQLite, Frontend PC Streamlit y Companion Móvil PWA/APK). La **Cuenta Conjunta (Spec 010)** queda explícitamente excluida y opera siempre en meses naturales (`día 1` a fin de mes) para garantizar la coherencia P2P en Syncthing.

---

## 1. Motivación y Problema a Resolver

En la vida real, la nómina suele cobrarse fuera del día 1 (por ejemplo, el día 25 o el día 5). Con meses naturales rígidos (`1..31`), el usuario que cobra el día 25 y tiene su nómina configurada en `Presupuesto BASE` sufre un desfase constante: el día 27 ya dispone de la nueva nómina en cuenta corriente, pero la aplicación sigue mostrando los límites agotados del mes anterior hasta el día 1, y el barrido de fin de mes (`today.day >= 26`) se dispara justo cuando acaba de cobrar en lugar de los últimos días previos a la siguiente nómina.

Esta especificación introduce un **día de inicio del mes financiero configurable (`cycle_start_day`, entero `1..28`, defecto `1`)**, manteniendo **100 % de retrocompatibilidad** para usuarios en meses naturales (`day = 1`) y garantizando **integridad histórica inviolable** al congelar todos los meses pasados cuando el usuario modifica el día de inicio.

---

## 2. Principios Constitucionales y Reglas Inviolables

1. **SSOT Contable y de Fechas (Principio 2)**: Toda traducción entre clave de periodo (`YYYY-MM`), fechas `(start_date, end_date)` y detección del ciclo activo reside en una única fuente de verdad en `src/backend/utils/dates.py` y `src/backend/services/financial_cycle_service.py`. Queda prohibido recalcular rangos ad hoc en vistas de Streamlit o routers.
2. **Partición Continua del Calendario (Sin Huecos ni Solapes)**:
   - Para cualquier mes financiero `M` (`YYYY-MM`), su fecha de cierre es siempre **`end(M) = start(M + 1) - 1 día`**.
   - Ninguna fecha del calendario puede quedar huérfana ni pertenecer simultáneamente a dos ciclos financieros.
3. **Congelación Estricta de Meses Pasados**:
   - Cambiar `cycle_start_day` **jamás** altera las fechas ni mueve transacciones de meses ya cerrados, preservando pautas aplicadas (`AppliedGuidelineStrategy`), barridos (`MONTH_END_SWEEP`), presupuestos y resúmenes pasados.
4. **Idiomas y Fechas (Principios 12 y 13)**:
   - Modelos SQLAlchemy, esquemas Pydantic, endpoints y variables en inglés (`FinancialCycleRule`, `cycle_start_day`, `effective_from_month`, `effective_start_date`, `/settings/financial-cycle`).
   - Interfaz PC y móvil en español con fechas siempre en formato **`DD/MM/AAAA`** (ISO 8601 internamente en SQLite y REST API).
5. **Paridad de Dependencias y Observabilidad (Principios 10 y 11)**:
   - Prohibido silenciar excepciones con `pass`; sin dependencias externas nuevas.

---

## 3. Requisitos Funcionales

### RF-1: Modelo Persistente de Vigencias (`FinancialCycleRule`)
- Nueva tabla SQLite `financial_cycle_rules`:
  - `id: int` (PK autoincremental).
  - `effective_from_month: str` (`YYYY-MM`, único e indexado): primer mes financiero al que aplica esta regla.
  - `cycle_start_day: int` (`1..28`, validado estrictamente en Pydantic y dominio).
  - `effective_start_date: date` (ISO `YYYY-MM-DD`): fecha real de inicio de `effective_from_month`.
  - `created_at: datetime` (UTC).
- **Estado por defecto (cero configuración)**: si la tabla está vacía, el sistema opera con la regla implícita `cycle_start_day = 1` (meses naturales), garantizando retrocompatibilidad del 100 % sin requerir migración manual de datos existentes.
- **Migración defensiva y Backup**: `sqlite_db.py` crea la tabla de forma idempotente si no existe; `backup_service.py` añade `"financial_cycle_rules"` a `ESSENTIAL_TABLES`.

### RF-2: Convención de Nombrado (`YYYY-MM`) — Regla de Mayoría de Días
- Para un `cycle_start_day` dado (`1..28`) y una clave de periodo `YYYY-MM`:
  - **Si `cycle_start_day <= 15`** (ej. día `1` o día `5`): el periodo `YYYY-MM` comienza el día `cycle_start_day` de ese mismo mes `YYYY-MM` (ej. `2026-12` con día `5` → `05/12/2026 .. 04/01/2027`).
  - **Si `cycle_start_day >= 16`** (ej. día `25` o día `27`): el periodo `YYYY-MM` comienza el día `cycle_start_day` del mes natural **anterior** (ej. `2026-12` con día `25` → `25/11/2026 .. 24/12/2026`, porque esa nómina del 25 de noviembre financia los gastos de diciembre).
- **Regla de cierre universal**: `end(M) = start(next_month(M)) - 1 día`, resolviendo `start(M)` según la regla vigente más reciente con `effective_from_month <= M`.
- **Resolución inversa (`resolve_cycle_key(target_date, rules)`)**: dada una fecha real `target_date`, devuelve exactamente el único `YYYY-MM` tal que `start(M) <= target_date <= end(M)`.

### RF-3: Cambio de Día de Inicio, Mes Puente y Ventana de Gracia de 5 Días
Cuando el usuario solicita cambiar el día activo a `new_day` (`1..28`) en la fecha `today`:
1. **Reemplazo de regla futura pendiente**: Si ya existía una regla futura programada (`effective_start_date > today`) aún no iniciada, se sustituye limpiamente sin dejar filas huérfanas en el historial.
2. **Evaluación de la transición (3 Escenarios)**:
   - Sea `cur_key` el ciclo actualmente abierto para `today` con inicio `cur_start`, `recent_start` el inicio nominal más reciente para `new_day` con `recent_start <= today`, y `upcoming_start` el primer inicio nominal para `new_day` con `upcoming_start > today` cuya clave nominal sea estrictamente mayor que `cur_key`.
   - **Escenario A (Antes del día `new_day` futuro más cercano)**: `effective_start_date = upcoming_start` y `effective_from_month = nominal_key(upcoming_start, new_day)`. El ciclo anterior (`effective_from_month - 1`) actúa como **mes puente** cerrando en `upcoming_start - 1 día`.
   - **Escenario B (Ventana de Gracia de 5 días: `0 <= (today - recent_start).days <= 5`)**:
     - Se aplica de forma **inmediata** con `effective_start_date = recent_start` y `effective_from_month = nominal_key(recent_start, new_day)` **SI Y SOLO SI**:
       1. `recent_start > cur_start` (no colapsa el ciclo previo a `<= 0` días),
       2. `nominal_key(recent_start, new_day) > cur_key` (o `recent_start` inicia limpiamente el periodo que corresponde a la nueva regla), y
       3. **Salvaguarda contable**: no existe ninguna `AppliedGuidelineStrategy` (incluyendo `MONTH_END_SWEEP`) en el ciclo `cur_key` con transacciones vinculadas fechadas en `[recent_start, today]`.
     - El ciclo `cur_key` cierra en `recent_start - 1 día` (mes puente) y los gastos de `[recent_start, today]` pasan a pertenecer al nuevo ciclo ya abierto, disparando la materialización idempotente de `"BASE"` para ese ciclo si aún no existía.
   - **Escenario C (Pasados más de 5 días: `(today - recent_start).days > 5`, o bloqueado por salvaguarda)**:
     - El sistema programa automáticamente la entrada en vigor en `upcoming_start` (próximo inicio futuro), dejando intacto el mes actual y aplicando el mes puente justo antes de `upcoming_start`.
3. **API de Configuración y Previsualización**:
   - `GET /settings/financial-cycle`: retorna la regla activa actual (`cycle_start_day`, `current_month_key`, `current_cycle_start`, `current_cycle_end`, `is_cycle_end_window`), eventual regla futura programada (`pending_rule`) e historial de vigencias (`rules`).
   - `GET /settings/financial-cycle/preview?cycle_start_day=N`: calcula en modo solo lectura (sin mutar BD) la vista previa exacta del cambio (si aplica ventana de gracia de 5 días o entra en el próximo ciclo, fechas del mes puente, fecha de entrada en vigor y mensaje explicativo en español).
   - `PUT /settings/financial-cycle`: persiste la nueva regla (validando `1 <= cycle_start_day <= 28`), reemplaza regla futura pendiente si existe y dispara `ensure_current_month_initialized()` si el ciclo actual cambia.

### RF-4: Integración Contable Backend (Perfil Personal)
- **Transacciones (`personal_repo.get_transactions(month)`)**: filtra `Transaction.date.between(start_date, end_date)` utilizando el rango del ciclo financiero de `month` (en lugar de `1..monthrange`).
- **Materialización `Presupuesto BASE` (`safety_guard.py`)**: `ensure_current_month_initialized()` y `get_effective_monthly_budgets()` resuelven el ciclo actual mediante `resolve_cycle_key(target_date, rules)` en lugar de `strftime("%Y-%m")`. Así, `"BASE"` (incluyendo la nómina presupuestada) se materializa automáticamente el **primer día real del nuevo ciclo financiero** respetando siempre `CUSTOM_FULL`.
- **Fondos / Huchas Personales (`personal_funds_service.py`)**: usa `resolve_cycle_key(ref_date, rules)` para determinar `MonthlyBudget.month <= current_cycle_key`, garantizando coherencia al 100 % con `BASE` y el Fondo de Emergencia.
- **Pautas Deterministas y Ventana de Barrido (`guidelines_application_service.py` y `guidelines_view.py`)**:
  - Todas las consultas de transacciones por `month_key` usan el rango del ciclo financiero.
  - La ventana de barrido de fin de ciclo (`is_cycle_end_window`) se activa cuando el ciclo es pasado (`month_key < current_cycle_key`) o cuando faltan **`<= 5 días`** para el cierre del ciclo actual (`0 <= (cycle_end_date - today).days <= 5`, equivalente exacto a `today.day >= 26` en meses de 30–31 días cuando `cycle_start_day = 1`).
- **Copiloto y Comité (`copilot_tools.py`, `committee_tools.py`)**: resuelven el mes por defecto con `resolve_cycle_key(today, rules)` y delegan la carga de transacciones en `repo.get_transactions(target_month)`.
- **API Móvil (`/api/mobile/catalog` y `/api/mobile/summary`)**:
  - `MobileCatalogResponse` incluye `cycle_start_day: int = 1` y `cycle_rules: List[MobileCycleRuleItem]` (retrocompatible).
  - `MobileMonthlySummaryResponse` incluye `cycle_start_day: int = 1`, `cycle_start_date: Optional[str]` (`YYYY-MM-DD`) y `cycle_end_date: Optional[str]` (`YYYY-MM-DD`), y `get_mobile_monthly_summary()` usa el rango real del ciclo financiero para cargar transacciones y calcular el mes actual por defecto.

### RF-5: Interfaz PC (Streamlit)
- **Ajustes (`settings_view.py`)**: nuevo bloque **📅 Ciclo Financiero Mensual (Perfil Personal)** con selector numérico/desplegable `1..28`, nota explícita indicando que no afecta a la Cuenta Conjunta, **vista previa dinámica en vivo** consultando `GET /settings/financial-cycle/preview` (mostrando mes puente, fecha de entrada en vigor y estado de ventana de gracia de 5 días) y botón de confirmación con invalidación de cachés.
- **Gestión Mensual (`personal_monthly_view.py`)**:
  - Mes inicial por defecto alineado con `current_month_key` del ciclo activo (en vez de `datetime.now().month - 1`).
  - Subtítulo discreto bajo la cabecera con el rango de fechas reales en formato `DD/MM/AAAA – DD/MM/AAAA` cuando el ciclo no coincide con `1..fin de mes`.
  - Paso de `is_cycle_end_window` a `render_monthly_guidelines_expander()` eliminando el hardcodeo `today.day >= 26`.
- **Resumen Anual (`personal_annual_view.py`)**:
  - El año `YYYY` agrupa los 12 ciclos `YYYY-01..YYYY-12` manteniendo `Ene..Dic` en tablas y gráficos.
  - Muestra un subtítulo discreto con el rango total cubierto por esos 12 ciclos (`DD/MM/AAAA – DD/MM/AAAA`) cuando `cycle_start_day != 1`.

### RF-6: Paridad en Companion Móvil (PWA `v1.6.0` / `code: 17` / `sw.js v20`)
- **Almacenamiento y Motor Offline (`storage/cache.ts`, `offlineEngine.ts`, `monthlyAnalytics.ts`)**:
  - Persiste `cycle_start_day` y `cycle_rules` recibidos del catálogo y `cycle_start_date`/`cycle_end_date` en cada resumen mensual cacheado.
  - Helpers puros en TypeScript con la misma lógica SSOT (regla de mayoría de días + partición continua `end(M) = start(M+1) - 1d`) para determinar el ciclo actual al arrancar y agrupar transacciones locales `PENDING_SYNC` por rango `(start_date <= tx.date <= end_date)` en lugar de `tx.date.startsWith(monthStr)`.
- **Vista `Mi Mes` (`MonthlySummaryView.tsx`)**:
  - Arranca en el ciclo financiero actual (no en el mes natural).
  - Muestra el rango real (`DD/MM/AAAA – DD/MM/AAAA`) bajo el selector de mes cuando no es mes natural.
- **Calendarios Multi-Semana (`MonthlyCalendar.tsx`)**:
  - Renderiza las semanas `L–D` exactas entre `cycle_start_date` y `cycle_end_date`, atenuando días fuera del ciclo y mostrando una micro-etiqueta discreta de cambio de mes (`25 Nov`, `1 Dic`) cuando el ciclo cruza dos meses naturales.
- **Gráfico Lineal Evolutivo (`CategoryLineChart.tsx`)**:
  - Eje X y puntos generados desde `cycle_start_date` hasta `min(today, cycle_end_date)` con etiquetas de fecha (`25/11`, `10/12`, `24/12`) cuando `cycle_start_day != 1`.
- **Actualización PWA**: versión **`1.6.0`** (`code: 17`), `CACHE_NAME` en `public-pwa/sw.js` incrementado a **`gestor-finanzas-mobile-v20`**, recompilando `src/mobile/dist/` con `npm run build:pwa`.

---

## 4. Criterios de Aceptación Globales

1. Con `cycle_start_day = 1` (defecto), el 100 % de la suite de pruebas existente y los cálculos mensuales/anuales/móviles producen resultados idénticos al comportamiento anterior.
2. Con `cycle_start_day = 25`:
   - `2026-12` cubre exactamente `25/11/2026` a `24/12/2026`.
   - El `25/11/2026` se materializa `"BASE"` de `2026-12` automáticamente.
   - Entre el `19/12/2026` y el `24/12/2026` se activa el Barrido (`is_cycle_end_window = True`).
3. Cambiar el día en los 3 escenarios (A: antes del inicio futuro; B: dentro de los 5 días siguientes sin pauta/barrido; C: pasados > 5 días o con barrido previo) nunca altera meses pasados cerrados ni genera huecos o solapes de fechas.
4. La Cuenta Conjunta permanece completamente aislada en meses naturales.
5. PC y App Móvil (`v1.6.0` / `sw.js v20`, online y offline) muestran los mismos rangos, totales, calendarios y gráficos evolutivos al céntimo.
