# Especificación 022: Paquete A3 — Vista de Detalle de Huchas Móvil (`+ Aportar`, Evolución, Desglose y Micro-Celebración)

- **Estado**: Completada (Fases 1–2 y ajuste `v1.9.1` validados en uso real y fusionados en `develop`)
- **Rama de trabajo**: `feat/spec-022-detalle-huchas-movil` (nacida de `develop`)
- **Ámbito**: Perfil Personal — Backend FastAPI/SQLite (`personal_funds_service.py`) y Companion Móvil PWA/APK (`v1.9.1` / `code: 21` / `sw.js v25`). La interfaz PC Streamlit (`personal_funds_view.py`) y la Cuenta Conjunta (Spec 010) no se modifican.
- **Ítem de `BACKLOG.md` cubierto**: `#1` (Paquete A3: Vista de Detalle de Huchas Móvil con Acciones `+ Aportar` / `Retirar` / `Traspasar` / `Meta`, Gráfico de Evolución SVG, Desglose y Micro-Celebración al `100 %`).

---

## 1. Motivación

La pestaña **`Huchas`** del Companion Móvil (`PersonalFundsView.tsx`) mostraba tarjetas con botones directos de `Meta` y `Retirar`, pero carecía de:
1. Un flujo directo **`+ Aportar`** desde la propia hucha (obligando a volver a `Captura` y buscar manualmente la subcategoría).
2. Visibilidad histórica de **cómo ha evolucionado el saldo acumulado** de cada fondo de ahorro o hucha de deseos respecto a su meta.
3. Un **desglose analítico e historial filtrado por hucha** con la misma ergonomía multi-pantalla con *swipe* estrenada en el Donut interactivo de `Mi Mes` (`CategoryDetailModal.tsx`).

---

## 2. Principios Constitucionales e Integración Transversal

1. **SSOT Contable sin Descuadres (Principios 2 y 7)**:
   - El backend (`personal_funds_service.py`) construye y expone la serie cronológica exacta `ledger_events` de todas las huchas elegibles combinando las 4 fuentes reales que componen `available_balance`: saldo inicial/ajuste (`ADJUSTMENT`), presupuestos materializados `<= ciclo actual` (`BUDGET`, fechados en el Día 1 real de cada ciclo financiero según Spec 019), aportaciones por transacciones netas (`CONTRIBUTION`, usando `net_amount` según Spec 020) y movimientos de hucha (`WITHDRAWAL`, `RESET`, `TRANSFER_IN`, `TRANSFER_OUT`).
   - El cliente móvil (`offlineEngine.ts`) superpone sobre `ledger_events` las transacciones locales `PENDING_SYNC`, las ediciones offline `gestor_mobile_pending_edits` (Spec 021) y la cola FIFO `gestor_mobile_fund_movements_queue`, garantizando `0,00 €` de diferencia entre el último punto de la gráfica y `available_balance` tanto online como offline.
2. **Modo Privacidad `👁️` (Spec 020 RF-1)**:
   - El conmutador `👁️` permanece exclusivamente en la cabecera principal de la app (igual que en el detalle del Donut de `Mi Mes`).
   - Cuando el Modo Privacidad está activo, **el 100 % de los importes** en la lista de `Huchas` y en las 3 pantallas de detalle (`Acciones`, ejes/línea de meta/tooltips/tarjetas de `Evolución`, y bloques/KPIs/historial de `Desglose`) se enmascaran con `•••• €` (`••• €` compacto en eje Y SVG), manteniendo legible únicamente la caja `<input>` activa mientras el usuario teclea un importe.
3. **Idiomas, Fechas y Salvaguarda del Fondo de Emergencia (Principios 8, 12 y 13)**:
   - Contratos Pydantic/REST 100 % en inglés (`ledger_events`, `PersonalFundLedgerEvent`); interfaz y mensajes 100 % en español con fechas `DD/MM/AAAA`.
   - Toda retirada o traspaso saliente desde `"Fondo de emergencia"` muestra el aviso preventivo constitucional de la reserva mínima de 3 meses (Principio 8), y toda aportación vía `+ Aportar` sincroniza `EmergencyFund.current_balance`.

---

## 3. Requisitos Funcionales

### RF-1: Libro Mayor Cronológico SSOT por Hucha (`ledger_events`) y Proyección Offline
- **Esquema Backend (`src/backend/domain/schemas/personal_funds.py`)**:
  - Nuevo tipo `PersonalFundLedgerEventType`: `"ADJUSTMENT" | "BUDGET" | "CONTRIBUTION" | "WITHDRAWAL" | "RESET" | "TRANSFER_IN" | "TRANSFER_OUT"`.
  - Nuevo modelo `PersonalFundLedgerEvent`:
    - `event_key: str` (identificador estable ej. `adj:{sub_id}`, `bud:{id}`, `tx:{id}`, `mov:{id}`).
    - `subcategory_id: int`
    - `event_type: PersonalFundLedgerEventType`
    - `event_date: datetime.date` (ISO `YYYY-MM-DD`).
    - `signed_amount: float` (`> 0` para entradas `ADJUSTMENT`/`BUDGET`/`CONTRIBUTION`/`TRANSFER_IN`, `< 0` para salidas `WITHDRAWAL`/`RESET`/`TRANSFER_OUT`; `ADJUSTMENT` conserva su signo real).
    - `amount: float` (valor absoluto redondeado a 2 decimales).
    - `description: str`
    - `source_id: Optional[int] = None` (`Transaction.id` o `PersonalFundMovement.id`).
    - `mobile_event_id: Optional[str] = None`
    - `is_strategy_managed: bool = False` (`True` cuando proviene de una Pauta o Barrido `applied_strategy_id IS NOT NULL`).
    - `tags: List[str] = Field(default_factory=list)`
  - `PersonalFundsOverviewResponse` incorpora `ledger_events: List[PersonalFundLedgerEvent]` y `app_start_date: Optional[datetime.date]` (fecha real de inicio de uso de la app: mínimo entre primera transacción, primer movimiento de hucha y primer ciclo presupuestado), fechando el ajuste inicial `ADJUSTMENT` del Fondo de Emergencia en `min(app_start_date, primer_evento_propio)`.
- **Proyección Offline Unificada (`src/mobile/src/services/offlineEngine.ts`)**:
  - `projectOfflinePersonalFundsOverview()` recibe opcionalmente `pendingEdits?: QueuedTransactionEdit[]` (Spec 021) además de `pendingTransactions` y `queuedFundMovements`:
    1. Aplica ediciones offline pendientes sobre eventos `tx:{id}` / `mobile_event_id` existentes en `ledger_events` y ajusta `tx_contributed` / `available_balance` diferencialmente (incluyendo cambios de importe o de subcategoría hacia/desde una hucha).
    2. Añade eventos virtuales `PENDING_SYNC` por cada transacción local pendiente asignada a una hucha y por cada movimiento FIFO pendiente (`WITHDRAWAL`, `TRANSFER`), recalculando `available_balance`, `progress_percentage` y `ledger_events`.

### RF-2: Limpieza de Tarjetas en `PersonalFundsView.tsx` (Opción 2A)
- Las tarjetas del listado principal de `Huchas` eliminan los botones individuales `Meta` y `Retirar`, pasando a ser tarjetas táctiles limpias que muestran:
  - Nombre de la hucha, insignias `🛡️ Seguridad` (si es Fondo de Emergencia) y `✅ Completada` (si `target_amount > 0` y `available_balance >= target_amount`), resumen compacto de fuentes y flecha `›` (`ChevronRight`) a la derecha.
  - Saldo disponible destacado (`/ Meta` si está configurada) y barra de progreso horizontal con `%` y cuantía restante.
- En la cabecera general de `Huchas` se conservan los botones globales `Traspasar` y `Refrescar`.
- Tocar cualquier tarjeta abre `FundDetailModal` posicionado en su primera pantalla (`⚡ Acciones`).

### RF-3: Vista Multi-Pantalla `FundDetailModal` con *Swipe* (`Acciones` ↔ `Evolución` ↔ `Desglose`)
- **Navegación y Cabecera**:
  - Estructura gemela a `CategoryDetailModal.tsx`: botón `← Volver`, título y saldo actual de la hucha en cabecera (sin botón `👁️` duplicado en cabecera), selector superior de 3 pestañas con indicadores de página y soporte de *swipe* horizontal (`threshold >= 48 px`).
- **Pantalla 1 — `⚡ Acciones` y Micro-Celebración `100 %`**:
  - **Tarjeta Hero de Estado**: saldo disponible, meta objetivo, barra de progreso animada y estado restante.
  - **Micro-Celebración de Meta (`>= 100 %`)**:
    - Cuando la hucha tiene `target_amount > 0` y `available_balance >= target_amount`, muestra una tarjeta/banner esmeralda de meta alcanzada con icono/destellos animados sutiles.
    - Si una operación **`+ Aportar`** o **`Traspasar`** hace cruzar el umbral de `< 100 %` a `>= 100 %`, dispara vibración háptica suave (`[30, 50, 40]`) y animación destacada de celebración (`🎉 ¡Meta completada!`).
  - **Selector Táctil en Línea de 4 Acciones** (sin abrir sub-modales superpuestos):
    1. **`➕ Aportar` (Opción 1A — Transacción 50/30/20)**:
       - Formulario en línea con **Importe (€)** (chips rápidos `+20 €`, `+50 €`, `+100 €`, y botón `Completar meta` si `target > available_balance`), **Fecha** (`DD/MM/AAAA` visual sobre `<input type="date">`, por defecto hoy) y **Concepto / `#etiqueta` opcional** (procesado con `extractHashtagsFromDescription()` de Spec 021).
       - Si la hucha pertenece a **`Deseos (30 %)`** y el importe proyectado supera el presupuesto del 30 % del ciclo correspondiente, muestra un aviso preventivo ámbar/rojo (sin bloquear el guardado manual, coherente con `Captura`).
       - Al confirmar, invoca el flujo estándar `onSaveExpense(newTx)` (`MobileTransaction` `EXPENSE` en la subcategoría de la hucha), actualizando al instante la hucha, `Mi Mes`, `EmergencyFund` (si aplica) e `Historial`.
    2. **`💸 Retirar`**: formulario en línea con validación `0 < importe <= available_balance`, botón `Máx`, fecha, concepto opcional y alerta Principio 8 si `is_emergency_fund`.
    3. **`🔁 Traspasar`**: formulario en línea con selector de hucha destino (preseleccionando la hucha actual como origen), importe (`<= available_balance`), fecha, concepto y alerta Principio 8 si el origen es `is_emergency_fund`.
    4. **`🎯 Meta`**: formulario en línea para fijar, modificar o desactivar (`0`) el `target_amount` de la hucha.
- **Pantalla 2 — `📈 Evolución` (`FundEvolutionChart.tsx`)**:
  - **Selector de Rango Temporal**: 6 píldoras en barra propia **`1S` | `1M` | `3M` | `6M` | `1A` | `Todo`**, con **`1A` (1 año) activo por defecto**.
  - **Muestreo por Tramos Temporales Fijos** (máx. 6 intervalos / 7 puntos por rango, evaluando el saldo acumulado exacto a cierre de cada fecha de corte `event_date <= d_i` y cerrando exactamente en `available_balance`):
    - **`1S`**: 7 días naturales (1 punto por día).
    - **`1M`**: 7 puntos (6 intervalos iguales de ~5 días).
    - **`3M`**: 7 puntos (6 tramos quincenales de ~15 días).
    - **`6M`**: 7 puntos (6 tramos mensuales, 1 punto por mes).
    - **`1A`**: 7 puntos (6 tramos bimestrales, 1 punto cada 2 meses, con etiquetas diferenciando año ej. `Dic 25 .. Dic 26`).
    - **`Todo`**: desde `app_start_date` hasta hoy, dividido dinámicamente en hasta 6 intervalos iguales (máx. 7 puntos; 1 punto/día si pasaron `< 6 días`).
  - **Gráfico SVG Interactivo**:
    - Curva, área sombreada, puntos fijos visibles/pulsables con línea guía vertical punteada en el punto activo, línea horizontal punteada de **`Meta`** (si `target_amount > 0`), tooltip de saldo y variación del tramo, y enmascaramiento completo bajo Modo Privacidad `👁️`.
- **Pantalla 3 — `📊 Desglose`**:
  - **Composición Transparente del Saldo**: desglose visual de entradas (`Presupuestado`, `Aportaciones`, `Ajustes/Inicial`, `Traspasos recibidos`) frente a salidas (`Retiradas`, `Traspasos enviados`) cuadrando con `available_balance`.
  - **KPIs de Ritmo**: `Aportación neta media / ciclo` (sobre los últimos 6 ciclos con actividad o vida de la hucha) y, si existe meta pendiente (`target > available_balance`) y ritmo positivo, **`Ciclos estimados hasta la meta`**.
  - **Historial Exclusivo de la Hucha**: listado cronológico descendente de todos los eventos de esa hucha (`ledger_events` + pendientes locales), distinguiendo visualmente `➕ Aportación` (con sus `#tags` o insignia `⚙️ Pauta`), `📅 Presupuesto`, `📥/📤 Traspaso` y `💸 Retirada`, permitiendo cancelar pendientes o deshacer retiradas/traspasos sincronizados.

---

## 4. Criterios de Aceptación

1. **Cuadre Exacto `0,00 €` Online y Offline (`RF-1`)**: el último punto del gráfico `Evolución` y la suma de `Desglose` coinciden al céntimo con `available_balance` en todas las huchas (incluido `Fondo de emergencia` con saldo inicial, presupuestos materializados, transacciones editadas offline y cola FIFO).
2. **Flujo `+ Aportar` 100 % Integrado (`RF-2` y `RF-3`)**: tocar una hucha limpia abre `FundDetailModal`; aportar desde `➕ Aportar` incrementa el saldo de la hucha, refleja el gasto/ahorro en `Mi Mes` e `Historial`, extrae `#hashtags` si se escriben en el concepto, sincroniza `EmergencyFund` si aplica y dispara la micro-celebración al alcanzar el `100 %` de la meta.
3. **Privacidad Integral (`RF-3`)**: con `👁️` activo en la cabecera principal, ningún importe numérico queda expuesto en texto ni en ejes/tooltips SVG dentro de `Huchas` ni de `FundDetailModal`, compilado en `v1.9.1` (`code: 21`, `sw.js v25`).
