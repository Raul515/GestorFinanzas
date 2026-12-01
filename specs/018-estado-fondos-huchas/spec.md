# Especificación 018: Estado de Fondos/Huchas Personales, Ciclo Real del Presupuesto BASE y Compensación Segura

## 1. Resumen Ejecutivo y Visión

Actualmente, la cuenta personal del Gestor de Finanzas calcula ingresos, gastos y ahorro mes a mes bajo la metodología **50/30/20** (`Presupuesto` + `Transacciones`), pero presenta dos carencias funcionales y de precisión contable importantes:

1. **Ausencia de seguimiento acumulado de Fondos y Huchas Personales:**
   - Subcategorías pensadas para acumular capital multimes —como *Inversión Largo Plazo*, *Fondo de amortización para Proyectos*, *Fondo para Viajes y Vacaciones* o *Hucha de Ocio*— reciben dotaciones tanto mediante asignaciones mensuales (`MonthlyBudget`) como mediante apuntes reales y pautas (`Transaction`, *80/20*, *FIRE*, *Barrido de Fin de Mes* o *Móvil*).
   - No existe un panel donde consultar el saldo vivo disponible de cada fondo ni registrar retiradas parciales (ej. gastar `100,00 €` de unos billetes de avión) o puestas a `0,00 €` sin distorsionar el `50/30/20` ni el fondo `"Sin Asignar"` del mes actual.
2. **Ciclo virtual errático del Presupuesto `"BASE"` y agujero en recortes compensatorios (Spec 008 RF-9):**
   - `get_effective_monthly_budgets()` fusiona dinámicamente `"BASE"` sobre cualquier mes sin filas en `monthly_budgets` —incluyendo meses pasados vacíos y todos los meses futuros de años venideros— contaminando el acumulado futuro en huchas y mostrando presupuestos irreales por adelantado.
   - Al programar un recorte compensatorio hacia el mes siguiente (`WANTS_COMPENSATION_NEXT_MONTH`) eligiendo una subcategoría con presupuesto `0,00 €` (o inferior al exceso), `_decrement_budget_with_base_fallback` recorta a `0,00 €` perdiendo la compensación sin restar dinero real ni ajustar el tope calculado del `30 %`.

La **Especificación 018** resuelve integralmente ambos bloques preservando intactos los principios constitucionales (SSOT en `src/backend/services/`, cero cálculos duplicados en Streamlit, inglés en código/BD/API y español en UI/docs).

---

## 2. Principio Contable Inviolable: `Presupuesto` vs. `Real`

Para **todo mes `M` (`YYYY-MM`) y toda subcategoría `s`**, el sistema mantiene dos planos estrictamente separados:

- **Columna `Presupuesto` (`pval`):** proviene únicamente de `monthly_budgets` para `(M, s)`.
- **Columna `Real` (`rval`):** se calcula siempre como:
  $$\text{Real}(M, s) = \text{Presupuesto}(M, s) + \sum \text{Transacciones}(M, s)$$

De ello derivan **3 reglas innegociables**:
1. **Los presupuestos (`"BASE"` o `Personalizado`) SOLO actúan sobre la columna `Presupuesto`:** jamás crean, alteran ni eliminan transacciones (`transactions`).
2. **Las `Transacciones` SOLO suman sobre la columna `Real`:** añadir o eliminar transacciones nunca altera `monthly_budgets`, ni bloquea que el Día 1 se materialice `"BASE"` sobre la columna `Presupuesto`.
3. **Prioridad absoluta del `Presupuesto Personalizado`:**
   **`Presupuesto Personalizado del Mes` > `Presupuesto BASE`**. Si un presupuesto personalizado define una subcategoría en `0,00 €`, ese **`0,00 €` prevalece** y `"BASE"` nunca lo sobreescribe.

---

## 3. Historias de Usuario (HU)

- **HU-1 (Saldo acumulado por hucha):** Como usuario, quiero consultar en **📊 Presupuesto y Meses → 🏦 Estado Fondos / Huchas** el saldo acumulado histórico (`<= mes actual`) de mis huchas de Ahorro (excepto Cuenta Conjunta) y mis huchas de Deseos (ej. *Fondo para Viajes*, *Hucha de Ocio*).
- **HU-2 (Retiradas y Puesta a 0 € sin contaminar el mes):** Como usuario, quiero retirar una cantidad concreta (ej. `100 €` para vuelos) o poner una hucha a `0 €` al finalizar un objetivo sin crear transacciones negativas en el mes actual ni desvirtuar mi `50/30/20`.
- **HU-3 (Deshacer y Reutilización tras poner a 0 €):** Como usuario, quiero poder deshacer una retirada o traspaso por error (`🗑️`), y volver a aportar al mes siguiente sobre una hucha ya puesta a `0 €` manteniendo intacto el histórico (`650 - 500 = 150 €`).
- **HU-4 (Metas y Traspasos entre Huchas):** Como usuario, quiero fijar una meta opcional (€) por hucha con barra de progreso y traspasar saldo directamente entre dos huchas sin afectar al `50/30/20` mensual.
- **HU-5 (Sincronización Híbrida del Fondo de Emergencia):** Como usuario que alimenta el *Fondo de emergencia* tanto con transacciones como presupuestándolo eventualmente, quiero que *Ajustes*, *Safety Guard*, *Móvil* y *Estado Fondos / Huchas* reflejen exactamente el mismo saldo al céntimo y muestren una alerta constitucional severa si una retirada baja de 3 meses de cobertura.
- **HU-6 (Presupuesto BASE únicamente el Día 1 real):** Como usuario, quiero que los meses pasados sin presupuesto y los meses futuros no comenzados no muestren presupuestos `"BASE"` fantasma, materializándose `"BASE"` únicamente el Día 1 real de cada mes sin sobrescribir personalizaciones previas (ni `0,00 €` explícitos) ni recortes RF-9, y respetando siempre mis transacciones en `Real`.
- **HU-7 (Ajustes de BASE a mitad de mes y precarga en futuros):** Como usuario, quiero poder propagar opcionalmente solo las partidas cambiadas (*diff*) al editar `"BASE"` a mitad de mes hacia la columna `Presupuesto` del mes actual, y contar con un botón de precarga opcional desde `"BASE"` al personalizar un mes futuro.
- **HU-8 (Compensación RF-9 real sin pérdidas sobre `0 €`):** Como usuario, quiero que al compensar un exceso en Deseos hacia `M+1`, solo se permitan subcategorías con presupuesto `>= compensación`, y si ninguna alcanza ese importe, la reducción se descuente directamente del **Tope Global del `30 %` de los ingresos en `M+1`**.
- **HU-9 (Protección anti-negativos):** Como usuario, quiero que el sistema impida (`HTTP 400`) borrar transacciones históricas, revertir pautas o rebajar presupuestos ya acumulados (`<= actual`) si con ello una hucha de la que ya retiré dinero quedaría con saldo negativo.

---

## 4. Casos de Uso de Convivencia (`BASE` vs. `Personalizado` vs. `Transacciones`)

1. **Mes pasado (`< mes actual`, ej. Octubre vacío y Noviembre personalizado):** solo lee sus filas explícitas en `monthly_budgets`. Editar `"BASE"` hoy jamás altera meses pasados. No se ejecuta migración retroactiva inicial.
2. **Mes futuro sin personalizar (`> mes actual`, ej. Enero visto desde Diciembre):** `"BASE"` no se fusiona ni materializa hasta el `1 de Enero` real (`today.strftime("%Y-%m")`). Todas las partidas presupuestadas muestran `0,00 €` y no computan en Fondos/Huchas.
3. **Mes en curso al llegar el Día 1 real (`YYYY-MM == hoy`):** si no existe registro previo en `budget_month_initializations` y `"BASE"` tiene al menos una partida configurada, materializa `"BASE"` en `monthly_budgets(hoy)` marcando `source = "BASE_DAY1"`.
4. **Transacciones previas antes del Día 1 o a mitad de mes:** las transacciones van a `transactions` y no crean personalización de presupuesto; el Día 1 `"BASE"` rellena `Presupuesto` (ej. `50 €` en *Gimnasio*) y el mes refleja `Presupuesto = 50 €`, `Real = 50 + 10 = 60 €`.
5. **Presupuesto Personalizado completo (a mitad de mes o adelantado en un mes futuro):** guarda todas las subcategorías (incluyendo `0,00 €` explícitos) y marca el mes como `source = "CUSTOM_FULL"` en `budget_month_initializations`. Tiene prioridad total: sobreescribe lo anterior en `Presupuesto`, nunca es sobrescrito por `"BASE"` (se respetan todos los `0,00 €`) y deja intactas las transacciones (`Real` se recalcula con el nuevo `Presupuesto`).
6. **Recorte puntual RF-9 en `M+1` sin personalizar el mes:** escribe solo la subcategoría recortada (o crea `MonthlyTargetAdjustment` sobre el `30 %`), **sin** marcar `M+1` como `CUSTOM_FULL`. El Día 1 de `M+1` materializa las demás subcategorías desde `"BASE"` y respeta la fila recortada.
7. **Edición de `"BASE"` a mitad de mes en Ajustes:** casilla activada por defecto para aplicar únicamente el *diff* de las subcategorías modificadas en `"BASE"` al `Presupuesto` del mes actual (desmarcable si el usuario quiere mantener congelado el personalizado de este mes).
8. **Alta de nueva subcategoría en Ajustes:** evita escribir ceros artificiales en meses pasados previos al mes de inicio cuando `BASE` ya no se hereda hacia el pasado; los meses futuros nuevos reciben automáticamente esa subcategoría al llegar su Día 1.

---

## 5. Requerimientos Funcionales (RF)

### Fase 1 — Ciclo Real de `Presupuesto BASE`, Prioridad de Personalizados y Compensación RF-9 Segura
- **RF-1 (Tabla `BudgetMonthInitialization` y Materialización Día 1 real):**
  - Nueva tabla `budget_month_initializations` (`month: str PK YYYY-MM`, `initialized_at: datetime`, `source: str in {"BASE_DAY1", "CUSTOM_FULL"}`).
  - `get_effective_monthly_budgets(db, month)` deja de fusionar virtualmente `"BASE"` sobre meses distintos de `"BASE"`:
    - Si `month == "BASE"`: retorna la plantilla `"BASE"`.
    - Si `month == current_ym` (`today.strftime("%Y-%m")`): ejecuta de forma idempotente `ensure_current_month_initialized(db, current_ym)` antes de consultar.
    - Para cualquier mes pasado, actual o futuro (`YYYY-MM`): retorna exclusivamente sus filas reales persistidas en `monthly_budgets`.
  - Ejecución en arranque de FastAPI (`main.py`) y de forma perezosa al consultar `current_ym`. Si `"BASE"` aún está vacío (0 filas), no bloquea el mes como inicializado.
- **RF-2 (Presupuesto Personalizado completo `CUSTOM_FULL` y Precarga Opcional):**
  - El guardado masivo desde *Personalizar Presupuesto de X* envía `mark_custom_full=True` (cabecera o parámetro compatible en `/budgets/bulk`) persistiendo todas las partidas (incluidos `0,00 €`) y registrando `source="CUSTOM_FULL"`.
  - En `personal_monthly_view.py`, si un mes futuro aún está vacío (`not presupuestos_m`), ofrecer un botón secundario **`"📋 Precargar desde Presupuesto BASE"`** que rellena únicamente los valores en memoria/formulario del navegador para facilitar la edición previa a guardar como personalizado.
- **RF-3 (Propagación *diff* a mitad de mes y Limpieza en Alta de Subcategorías):**
  - En `settings_view.py`, añadir checkbox **`☑ Aplicar las partidas modificadas al Presupuesto del mes en curso (YYYY-MM)`** que calcule los cambios (*diff*) respecto al `"BASE"` previo y actualice exclusivamente esas subcategorías en `current_ym`.
  - Limpiar la creación de ceros en meses pasados en `settings_view.py` al crear subcategorías nuevas.
- **RF-4 (Compensación RF-9 Segura y Recorte Global `30 %` en `M+1`):**
  - Nuevo modelo `MonthlyTargetAdjustment` (`id`, `month`, `block`, `amount`, `source_month`, `description`, `created_at`) para persistir ajustes negativos sobre el tope del bloque (`block="WANTS"`).
  - En `guidelines_application_service.py`:
    - Para `WANTS_COMPENSATION_NEXT_MONTH`: si se indica `target_subcategory_id` (en `M+1`), validar que su presupuesto efectivo en `M+1` (o `"BASE"` si `M+1` aún no fue personalizado) sea `>= request.amount`; de lo contrario rechazar con `ValueError` (`HTTP 400`).
    - Soportar nuevo modo/fallback automático (`action_type="WANTS_COMPENSATION_NEXT_MONTH"` con `target_subcategory_id=None` o nuevo `DeficitActionType.WANTS_TARGET_COMPENSATION_NEXT_MONTH`): registra un ajuste en `MonthlyTargetAdjustment` sobre `M+1` reduciendo el tope `30 %` en `-request.amount`.
    - En `NEEDS_ABSORPTION_CURRENT_WANTS`, exigir también que la subcategoría elegida en el mes en curso tenga presupuesto efectivo `>= request.amount` (rechazo `HTTP 400` en caso contrario).
  - En `financial_calculator.py` (`calculate_category_totals`), `guidelines_service.py` y `personal_monthly_view.py`: incorporar el ajuste de tope `WANTS` del mes evaluado (`target_wants = max(0.0, round(base_30_pct - compensation_sum, 2))`), mostrando desglose informativo cuando exista ajuste compensatorio activo y añadiendo parámetro/campo opcional reversible.

### Fase 2 — Dominio, Modelos SQLite y Motor SSOT de Fondos Personales
- **RF-5 (Catálogo Elegible Canónico):**
  - En `src/backend/domain/constants.py`, función pura `is_eligible_personal_fund_subcategory(category, subcategory)` que incluya:
    1. Todas las subcategorías del bloque `CategoryBlock.SAVINGS`, excluyendo explícitamente `"Aportación Cuenta Conjunta (Ahorro Futuro)"`.
    2. Todas las subcategorías del bloque `CategoryBlock.WANTS` que cumplan `is_wants_reserve_subcategory()`.
- **RF-6 (Modelos `PersonalFundMovement` y `PersonalFundConfig`):**
  - `PersonalFundMovement` (`personal_fund_movements`): `id`, `subcategory_id` (FK), `movement_type` (`WITHDRAWAL`, `RESET`, `TRANSFER_OUT`, `TRANSFER_IN`), `amount` (magnitud positiva), `movement_date`, `description`, `transfer_group_id` (nullable UUID), `created_at`.
  - `PersonalFundConfig` (`personal_fund_configs`): `id`, `subcategory_id` (unique FK), `target_amount` (nullable float), `updated_at`.
  - Esquemas Pydantic v2 100% en inglés.
- **RF-7 (Servicio SSOT `personal_funds_service.py` y Sincronización Híbrida del Fondo de Emergencia):**
  - Cálculo por hucha:
    - `budget_contributed`: suma de `MonthlyBudget.amount` donde `month != "BASE"` y `month <= current_ym`.
    - `tx_contributed`: suma de `Transaction.amount` históricas.
    - `transfers_in`: suma de `TRANSFER_IN`.
    - `withdrawn_total`: suma de `WITHDRAWAL + RESET`.
    - `transfers_out`: suma de `TRANSFER_OUT`.
    - Para `"Fondo de emergencia"`: sincronizar deltas de `MonthlyBudget` (`<= current_ym`) al materializar/guardar presupuestos + sincronizar `PersonalFundMovement` + `sync_fund_state()`, exponiendo `manual_adjustment` cuando `EmergencyFund.current_balance` incluya saldo inicial/manual fijado en *Ajustes*, de modo que `available_balance == EmergencyFund.current_balance` al céntimo en todo momento.
    - Para el resto de huchas: `available_balance = round(total_contributed + transfers_in - withdrawn_total - transfers_out, 2)`.
  - Operaciones: `withdraw_from_fund()`, `reset_fund_to_zero()`, `transfer_between_funds()` (par atómico con `transfer_group_id`), `update_fund_config()`, `delete_fund_movement()` (elimina par completo si es traspaso y valida que la anulación de un `TRANSFER_IN` no deje negativo al destinatario).

### Fase 3 — API REST, Guardias Anti-Negativo (`HTTP 400`) y Backup
- **RF-8 (Router `/personal-funds`):**
  - `GET /personal-funds/`: resumen global (KPIs + lista de huchas + historial ordenado por fecha descendente + estado Fondo de Emergencia).
  - `POST /personal-funds/{subcategory_id}/withdraw`
  - `POST /personal-funds/{subcategory_id}/reset`
  - `POST /personal-funds/transfer`
  - `PUT /personal-funds/{subcategory_id}/config`
  - `DELETE /personal-funds/movements/{movement_id}`
- **RF-9 (Bloqueos Duros `HTTP 400` Transversales):**
  - Bloquear con `HTTP 400` antes de confirmar en SQLite:
    - `DELETE /transactions/{id}` si dejaría `available_balance < 0` en una hucha elegible (o `EmergencyFund < 0`).
    - `POST /guidelines/revert-strategy` si alguna de sus transacciones vinculadas sostiene saldo ya retirado de una hucha.
    - `POST /budgets/` y `POST /budgets/bulk` si reducir un presupuesto ya materializado (`<= current_ym`) dejaría `available_balance < 0`.
  - Incluir conteo de `personal_fund_movements` en `check_subcategory_usage()`.
  - Registrar `"personal_fund_movements"` y `"personal_fund_configs"` en `ESSENTIAL_TABLES` de `backup_service.py`.

### Fase 4 — Interfaz Streamlit (`🏦 Estado Fondos / Huchas`), Documentación y Hoja de Ruta Móvil
- **RF-10 (Cliente API e Interfaz `personal_funds_view.py`):**
  - 3ª pestaña **`"🏦 Estado Fondos / Huchas"`** dentro de *📊 Presupuesto y Meses* (`app.py`).
  - KPIs globales, tarjetas por hucha (separadas visualmente entre *Ahorro e Inversión* y *Huchas / Provisiones de Deseos*) con barra de progreso cuando exista `target_amount`, desglose `Presupuestado (<= actual) + Transacciones + Traspasos - Retirado`, aviso constitucional (Principio 8) al retirar/traspasar desde *Fondo de emergencia* por debajo de 3 meses, popovers/modales para *Retirar X €*, *Poner a 0 €*, *Traspasar entre Huchas* y *Meta €*, e historial global con fecha `DD/MM/AAAA` y deshacer `🗑️`.
- **RF-11 (Hoja de Ruta Futura — Integración Móvil Spec 016):**
  - Se documenta formalmente como evolución posterior a Spec 018 la extensión hacia la PWA/APK móvil (`src/mobile/` y `/api/mobile/`): visualización de saldos de huchas en *Mi Mes*, cola offline FIFO para registrar retiradas rápidas desde el móvil y eventos de sincronización compatibles.

---

## 6. Requerimientos No Funcionales y Restricciones

1. **Política de Idioma (Constitución Principio 12):** Backend/ORM/Pydantic/REST 100 % en inglés (`PersonalFundMovement`, `PersonalFundConfig`, `BudgetMonthInitialization`, `MonthlyTargetAdjustment`, `/personal-funds/*`); UI/Docs 100 % en español.
2. **Fechas (Constitución Principio 13):** `DD/MM/AAAA` en Streamlit y selectores; `YYYY-MM-DD` ISO 8601 en SQLite y API.
3. **Observabilidad y Tipado (Constitución Principios 5 y 10):** SQLAlchemy 2.0 + Pydantic v2, redondeo `round(..., 2)` sin drift de coma flotante y logging estructurado sin `except: pass`.
4. **Regla SDD:** Ejecución estricta **fase a fase** en rama `feat/spec-018-estado-fondos-huchas`, deteniéndose tras verificar el 100 % de pruebas acotadas de cada fase.
