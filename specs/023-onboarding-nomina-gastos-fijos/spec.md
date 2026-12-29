# Especificación 023: Paquete A7 — Onboarding Guiado y Gestión Híbrida Mensual de Nómina y Gastos Fijos (PC y Móvil)

- **Estado**: Completada (Fases 1–3 y ajustes QA `v1.10.3` validados en uso real)
- **Rama de trabajo**: `feat/spec-023-onboarding-nomina-gastos-fijos` (fusionada en `develop`)
- **Ámbito**: Perfil Personal — Backend FastAPI/SQLite (`fixed_commitment_service.py`, `sqlite_db.py`, `safety_guard.py`, `backup_service.py`, routers `/fixed-commitments` y `/api/mobile/fixed-commitments`), Frontend PC Streamlit (`fixed_commitments_view.py`, `personal_monthly_view.py`, `settings_view.py`, `app.py`) y Companion Móvil PWA/APK (`v1.10.3` / `code: 25` / `sw.js v29`). La Cuenta Conjunta (Spec 010) permanece aislada y sin cambios.
- **Ítem de `BACKLOG.md` cubierto**: `#1` (Paquete A7: Onboarding Guiado y Replanteamiento de Nómina / Gastos Fijos en PC y Móvil).

---

## 1. Motivación y Problemas Resueltos

El sistema previo gestionaba la nómina y los gastos fijos mediante filas agregadas por subcategoría en `monthly_budgets` (`month = "BASE"` y `month = "YYYY-MM"`), presentando cinco limitaciones reales:
1. **Onboarding inexistente y configuración oculta**: un usuario nuevo aterrizaba en pantallas vacías a `0,00 €` y debía localizar un acordeón colapsado a tres niveles dentro de `⚙️ Ajustes y Sistema` en PC.
2. **Falta de gestión en Móvil**: el Companion Móvil (`PWA / APK`) no permitía configurar ni editar la nómina ni los gastos fijos.
3. **Pared de ~25 subcategorías y riesgo de doble conteo**: los formularios antiguos mostraban todas las subcategorías (incluyendo gastos variables diarios como restaurantes o ropa), induciendo a error frente a la identidad contable `Real = Fijos (MonthlyBudget) + ∑Transacciones`.
4. **Sin desglose recibo a recibo**: dentro de una misma subcategoría (ej. `Suministros` o `Suscripciones`) no era posible desglosar partidas con nombre propio (`Luz`, `Fibra`, `Netflix`, `Gimnasio`), pausarlas temporalmente ni asignarles su día habitual de cargo.
5. **Rigidez de `CUSTOM_FULL` al ajustar un recibo en un mes concreto**: si la factura de luz variaba en un mes, había que guardar el formulario completo de ~25 casillas desconectando todo el mes de `BASE`.

---

## 2. Principios Constitucionales e Integración Transversal

1. **Modelo Híbrido Mensual con Compatibilidad SSOT 100 % (Principios 2, 3, 4 y 7)**:
   - Se introduce una capa explícita de **Compromisos Fijos Mensuales** con nombre propio (`FixedCommitmentTemplate` para la plantilla recurrente y `MonthlyFixedCommitment` para los ítems materializados en cada ciclo `YYYY-MM`), manteniendo las transacciones diarias del `Historial` limpias y separadas.
   - **Periodicidad exclusivamente mensual (KISS/YAGNI)**: los pagos anuales o plurianuales (ej. seguro anual) se modelan como una partida fija mensual de reserva/aportación hacia la subcategoría o hucha correspondiente.
   - **Sincronización automática hacia `MonthlyBudget`**: toda escritura sobre plantillas o fijos de un ciclo recalcula `SUM(amount) GROUP BY subcategory_id` sobre `monthly_budgets` (`"BASE"` y/o `"YYYY-MM"`), preservando sin rupturas `financial_calculator.py`, `Resumen Anual`, `Donut Mi Mes`, `SafetyGuard`, `Huchas Personales` (Specs 018 y 022) y `Pautas Deterministas` (Spec 008).
   - **Frontera conceptual pura en `Este Ciclo`**: en un ciclo concreto `YYYY-MM` solo se permite **ajustar el importe** de las partidas fijas materializadas (o restablecerlas a su valor de plantilla), sin botón para crear fijos puntuales de un solo mes; todo ingreso o gasto extraordinario puntual (ej. paga extra) se registra como `Transacción` ordinaria con fecha.
2. **Migración Transparente con `0,00 €` de Desviación para Usuarios Existentes**:
   - Al iniciar el backend (`init_db` / `run_defensive_database_migrations`), si `fixed_commitment_templates` está vacía y existen filas `amount > 0` en `monthly_budgets(month="BASE")`, se crean automáticamente las plantillas equivalentes con el nombre de cada subcategoría.
   - Para todo ciclo `YYYY-MM` existente con filas `amount > 0` en `monthly_budgets` y sin registros en `monthly_fixed_commitments`, se pueblan automáticamente sus filas materializadas enlazadas por `subcategory_id`. Ningún mes histórico, saldo de hucha ni Fondo de Emergencia sufre alteración alguna.
3. **Salvaguardas Financieras, Idiomas, Fechas y Privacidad (Principios 8, 9, 10, 12 y 13)**:
   - Todo recorte o edición en ciclos `<= ciclo actual` pasa por `validate_no_negative_fund_impact()` (`HTTP 400`) y sincroniza diferencialmente `EmergencyFund.current_balance` (`apply_ef_budget_delta()`).
   - Se bloquea con `HTTP 409` / `ValueError` el borrado de subcategorías personalizadas (Spec 015) que tengan plantillas o compromisos fijos vinculados, y se añaden ambas tablas a `ESSENTIAL_TABLES` en `backup_service.py` (Spec 011).
   - Identificadores de código, tablas y API 100 % en inglés; interfaz, textos y mensajes 100 % en español; fechas visibles en `DD/MM/AAAA`.
   - En el Companion Móvil, el 100 % de los importes en el Asistente, en `💼 Nómina y Fijos` y en los recordatorios `📌` del Calendario respetan el **Modo Privacidad `👁️`** (`•••• €`, Spec 020).

---

## 3. Requisitos Funcionales

### RF-1: Modelo de Datos y Migración Defensiva Idempotente
- **Tabla `fixed_commitment_templates`** (`src/backend/domain/models/fixed_commitments.py`):
  - `id: int` (PK)
  - `name: str` (no vacío, máx. 120 caracteres, ej. `"Nómina Empresa"`, `"Alquiler"`, `"Luz"`, `"Netflix"`)
  - `subcategory_id: int` (FK → `subcategories.id`, indexado)
  - `amount: float` (`>= 0.0`, redondeado a 2 decimales)
  - `charge_day: Optional[int]` (`1..28` o `NULL`)
  - `is_active: bool` (por defecto `True`; si es `False`, queda pausado y no suma en `"BASE"` ni se copia a nuevos ciclos)
  - `created_at: datetime.datetime`, `updated_at: datetime.datetime` (UTC)
- **Tabla `monthly_fixed_commitments`**:
  - `id: int` (PK)
  - `month: str` (formato `YYYY-MM`, indexado)
  - `template_id: Optional[int]` (FK → `fixed_commitment_templates.id`, `ondelete="SET NULL"`, indexado)
  - `name: str`
  - `subcategory_id: int` (FK → `subcategories.id`, indexado)
  - `amount: float` (`>= 0.0`, redondeado a 2 decimales)
  - `charge_day: Optional[int]` (`1..28` o `NULL`)
  - `is_modified_from_template: bool` (por defecto `False`; pasa a `True` cuando el usuario ajusta manualmente el importe de ese ciclo respecto a la plantilla, protegiéndolo frente a propagaciones automáticas salvo petición expresa).
- **Migración inicial automática (`sqlite_db.py`)**:
  - Crea ambas tablas si no existen y pobla idempotentemente desde `monthly_budgets` (`"BASE"` y `"YYYY-MM"`) cuando aún no hay registros, garantizando paridad exacta `SUM(monthly_fixed_commitments.amount) == monthly_budgets.amount` por `(month, subcategory_id)`.

### RF-2: Motor SSOT de Compromisos Fijos, Materialización Día 1 y Asistente Onboarding
- **Servicio `src/backend/services/fixed_commitment_service.py`**:
  1. **Estado y Precarga de Onboarding (`get_onboarding_status`)**:
     - `is_onboarding_pending: bool`: `True` únicamente cuando el perfil personal no tiene ninguna plantilla en `fixed_commitment_templates`, ningún presupuesto `> 0` en `monthly_budgets`, ni ninguna fila en `transactions`.
     - Devuelve además el estado actual completo precargado para el Asistente: configuración del ciclo financiero (`cycle_start_day`, rango actual `Spec 019`), plantillas actuales divididas/enriquecidas con bloque (`INCOME`, `NEEDS`, `WANTS`, `SAVINGS`) y estado de `EmergencyFund` (`current_balance`, `target_months`, `monthly_needs`).
  2. **Guardado Atómico del Asistente (`apply_onboarding_setup`)**:
     - Recibe:
       - `cycle_start_day: int` (`1..28`, aplicando la lógica de vigencias de `financial_cycle_service.py` si cambió respecto al activo).
       - `items: List[OnboardingCommitmentInput]` (**número ilimitado** de entradas de ingresos fijos y gastos/ahorros fijos, cada una con `id` opcional si procede de precarga, `name`, `subcategory_id`, `amount`, `charge_day: Optional[int]` `1..28` e `is_active: bool = True`).
       - `emergency_fund_balance: float` (`>= 0.0`) y `emergency_fund_target_months: int` (`>= 3`).
       - `apply_to_current_cycle: bool = True` (propaga la configuración de plantillas activas al ciclo actual en curso `current_ym`, respetando `validate_no_negative_fund_impact` y sincronizando diferencialmente `EmergencyFund`).
  3. **CRUD de Plantilla Mensual (`fixed_commitment_templates`)**:
     - Crear, editar (`name`, `subcategory_id`, `amount`, `charge_day`, `is_active`), pausar/reactivar y eliminar partidas fijas, con opción `propagate_to_current_cycle: bool = True`:
       - Al crear una plantilla activa con propagación: inserta su fila `MonthlyFixedCommitment` en `current_ym`.
       - Al editar/pausar/eliminar con propagación: actualiza o retira la fila `MonthlyFixedCommitment` vinculada por `template_id` en `current_ym` (respetando guardias anti-negativo `HTTP 400`).
     - Recalcula siempre `MonthlyBudget(month="BASE")` (solo plantillas con `is_active == True`) y, si hubo propagación, `MonthlyBudget(month=current_ym)`.
  4. **Ajuste de Importes en un Ciclo Concreto (`monthly_fixed_commitments`)**:
     - Listar los compromisos fijos de `month` (`YYYY-MM`): si `month == current_ym`, garantiza antes `ensure_current_month_initialized()`; si es un ciclo futuro aún no inicializado, retorna lista vacía (más vista previa opcional de plantillas activas) sin materializar antes del Día 1.
     - Editar el importe de un ítem materializado (`PATCH /fixed-commitments/monthly/{item_id}` con `amount >= 0.0`, marcando `is_modified_from_template = True`) y acción de **Restablecer a plantilla** (`POST /fixed-commitments/monthly/{item_id}/reset`, restaurando `template.amount` si `template_id` sigue activo).
     - No existe endpoint ni acción UI para añadir fijos huérfanos puntuales de un solo ciclo.
  5. **Integración con `SafetyGuard` (`ensure_current_month_initialized`) y `Compensación RF-9`**:
     - Al materializar el Día 1 de un nuevo ciclo `current_ym`, copia todas las plantillas `is_active == True` a `monthly_fixed_commitments(month=current_ym)` y sincroniza `monthly_budgets(month=current_ym)` + `BudgetMonthInitialization(source="BASE_DAY1")` + `EmergencyFund`.
     - Si `compensate_deficit` (Spec 008 RF-9) reduce `MonthlyBudget` de una subcategoría de `Deseos` en `M+1`, ajusta coherentemente las filas `monthly_fixed_commitments` de esa subcategoría en `M+1` (o delega en `MonthlyTargetAdjustment` sobre el tope del 30 %, comportamiento estándar ya vigente).

### RF-3: Contratos REST (PC y Companion Móvil)
- **Router PC (`src/backend/api/routers/fixed_commitments.py`, prefijo `/fixed-commitments`)**:
  - `GET /fixed-commitments/status` → estado de onboarding y datos precargados.
  - `POST /fixed-commitments/onboarding` → aplicación atómica del Asistente de 4 pasos.
  - `GET /fixed-commitments/templates` / `POST /fixed-commitments/templates` / `PUT /fixed-commitments/templates/{template_id}` / `DELETE /fixed-commitments/templates/{template_id}`.
  - `GET /fixed-commitments/monthly/{month}` / `PATCH /fixed-commitments/monthly/{item_id}` / `POST /fixed-commitments/monthly/{item_id}/reset`.
- **Router y Resumen Móvil (`src/backend/api/routers/mobile.py` + `summary_service.py`, protegidos con `X-Mobile-Pairing-Token`)**:
  - Espejo móvil bajo `/api/mobile/fixed-commitments/...` (`status`, `onboarding`, `templates`, `monthly/{month}`, `monthly/{item_id}`, `monthly/{item_id}/reset`).
  - `MobileMonthlySummaryResponse` (`GET /api/mobile/summary?month=YYYY-MM`) añade:
    - `fixed_commitments: List[MobileMonthlyFixedCommitmentItem]` (ítems fijos del ciclo con `id`, `template_id`, `name`, `subcategory_id`, `subcategory_name`, `block`, `amount`, `charge_day`, `template_amount`, `is_modified_from_template`, `due_date: Optional[str]` calculada dentro del rango `[cycle_start, cycle_end]` cuando `charge_day` no es nulo).
    - `is_onboarding_pending: bool`.

### RF-4: Rediseño UX en Frontend PC (Streamlit)
1. **Asistente de Configuración Inicial (`🧭 Asistente de Configuración Inicial` — 4 Pasos)**:
   - Se abre automáticamente (una vez por sesión, con botón *"Configurar más tarde"* no bloqueante) cuando `is_onboarding_pending == True`, y bajo demanda desde el botón **`🧭 Asistente Guiado`** precargado con los datos vigentes del usuario.
   - **Paso 1 (Ciclo de Nómina)**: día de inicio `1..28` con vista previa del rango del ciclo (`Spec 019`).
   - **Paso 2 (Ingresos Fijos Mensuales)**: entradas ilimitadas con `Nombre`, `Subcategoría de Ingresos`, `Importe (€)` y `Día habitual opcional (1..28)` (`Sin día` o `1..28`).
   - **Paso 3 (Gastos y Ahorros Fijos Mensuales)**: aviso pedagógico diferenciando fijos automáticos frente a gastos variables diarios, píldoras rápidas de sugerencia (`🏠 Alquiler / Hipoteca`, `💡 Luz / Gas`, `📶 Internet y Móvil`, `🏋️ Gimnasio`, `🎬 Suscripciones`, `🏦 Ahorro fijo a Hucha`, `+ Añadir entrada`), entradas ilimitadas con `Nombre`, `Subcategoría`, `Importe (€)` y `Día habitual opcional (1..28)`, más barra en vivo de margen libre 50/30/20.
   - **Paso 4 (Fondo de Emergencia y Confirmación)**: saldo actual apartado (`€`), objetivo de cobertura (`3..12` meses con cálculo en vivo en `€` según Necesidades Fijas) y casilla `Aplicar estos fijos también al ciclo actual en curso`.
2. **Nueva 4ª Pestaña Principal `💼 Nómina y Fijos` en `📊 Presupuesto y Meses` (`app.py`, `fixed_commitments_view.py`)**:
   - KPIs superiores (`Ingresos Fijos`, `Gastos Fijos`, `Ahorro Fijo`, `Margen Libre Variable`) + botón **`🧭 Asistente Guiado`**.
   - Listado agrupado por bloque (`Ingresos Netos`, `Necesidades Básicas`, `Deseos y Estilo de vida`, `Ahorro e Inversión`) mostrando nombre, subcategoría, día habitual (si existe), estado (`Activa` / `⏸️ Pausada`) e importe mensual, con acciones `✏️ Editar`, `⏸️ Pausar / ▶️ Reactivar`, `🗑️ Eliminar` y formulario `+ Añadir Partida Fija`.
3. **Sustitución de los Formularios Antiguos de 25 Casillas**:
   - En `📅 Gestión Mensual` (`personal_monthly_view.py`): se elimina `✏️ Personalizar Presupuesto de {Mes}` y se reemplaza por **`📌 Nómina y Fijos de {Mes}`**, mostrando únicamente las partidas fijas materializadas de ese ciclo para editar su importe puntual (`✏️`) o restablecerlo a la plantilla (`↩️`), con enlace rápido a `💼 Nómina y Fijos` para cambios permanentes.
   - En `⚙️ Ajustes y Sistema` (`settings_view.py`): se elimina `⚙️ Formulario de Configuración del Presupuesto Base`, se simplifica `➕ Añadir Nueva Subcategoría` a `Categoría Principal + Nombre` y se añade acceso directo a `💼 Nómina y Fijos / 🧭 Asistente Guiado`.

### RF-5: Rediseño UX en Companion Móvil (`PWA / APK` `v1.10.0` / `sw.js v26`)
1. **Navegación y Modo Offline / Online**:
   - Se mantienen las **5 pestañas inferiores** (`Captura | Buscar | Huchas | Historial | Mi Mes`).
   - En **`Mi Mes`** (`MonthlySummaryView.tsx`): tarjeta/botón compacto **`💼 Nómina y Fijos`** bajo la cabecera del ciclo (y banner de partidas fijas pulsable) que abre `FixedCommitmentsModal.tsx`.
   - En el modal de conexión/ajustes **`⚙️`** (`ConnectionModal.tsx`): acceso directo a **`💼 Nómina y Fijos`** y **`🧭 Asistente Inicial`**.
   - **Offline**: `Mi Mes` cachea `fixed_commitments` por ciclo en `localStorage`, permitiendo consultar el desglose de `Este Ciclo` y los recordatorios `📌` del Calendario en solo lectura (mostrando aviso claro de que editar fijos o ejecutar el Asistente requiere estar `En línea`).
2. **Vista `FixedCommitmentsModal.tsx` y `OnboardingWizardModal.tsx`**:
   - `FixedCommitmentsModal` ofrece dos pestañas: **`Este Ciclo`** (editar importe de un recibo materializado ese mes o restablecerlo a plantilla, sin añadir puntuales) y **`Plantilla Mensual`** (crear, editar, pausar/reactivar y eliminar partidas fijas con nombre, subcategoría, importe y día opcional `1..28`, más botón `🧭 Asistente`).
   - `OnboardingWizardModal` implementa los 4 pasos táctiles con entradas ilimitadas y campo `Día (1..28)` opcional, autodisparo no bloqueante si `is_onboarding_pending == True` (recordando `"Configurar más tarde"` en sesión) y precarga online para usuarios existentes.
3. **Conmutador Opcional `📌 Fijos` en el Calendario de `Mi Mes`**:
   - En la cabecera del Calendario (`MonthlyCalendarGrid.tsx`, tanto global como de categoría cuando existen fijos con `due_date`), botón píldora **`📌 Fijos`** persistido en `localStorage` (`gestor_mobile_calendar_show_fixed`).
   - Si está activo, pinta un marcador `📌` en las celdas de fecha con recibos fijos previstos y, al abrir `DayTransactionsSheet.tsx`, muestra un bloque informativo separado **`📌 Recibos fijos previstos este día`** con nombre, subcategoría e importe (sin sumarlos a los totales de transacciones diarias del día).
4. **Privacidad y Versionado**:
   - Enmascaramiento completo con `PrivacyContext` (`👁️` → `•••• €`).
   - Subida a versión **`1.10.0`** (`code: 22`) y Service Worker **`sw.js` `v26`** con compilación `npm run build:pwa`.

---

## 4. Criterios de Aceptación

1. **Migración Exacta (`0,00 €` de desviación)**: al arrancar sobre una base de datos con `BASE` y meses `YYYY-MM` previos, las tablas `fixed_commitment_templates` y `monthly_fixed_commitments` se pueblan automáticamente sin alterar ningún total histórico, saldo de hucha ni cobertura del Fondo de Emergencia.
2. **Onboarding Completo e Ilimitado (PC y Móvil)**: en una BD vacía salta el Asistente de 4 pasos permitiendo crear cualquier número de ingresos y gastos/ahorros fijos con día opcional `1..28`; en una BD con datos, `🧭 Asistente Guiado` abre precargado los valores actuales.
3. **Separación Conceptual Fijo vs. Puntual**: editar el importe de un recibo en `Este Ciclo` actualiza únicamente ese `YYYY-MM` (aplicando guardias `HTTP 400` de huchas y sync de `EmergencyFund`), sin opción de crear fijos puntuales de un solo mes y habiendo retirado los dos formularios antiguos de ~25 casillas en PC.
4. **Calendario Móvil, Offline y Privacidad**: los fijos con día `1..28` aparecen en el Calendario de `Mi Mes` únicamente cuando el usuario activa `📌 Fijos`, funcionan offline en solo lectura desde caché, respetan `👁️` al 100 % y la PWA compila limpia en `v1.10.0` (`sw.js v26`).
