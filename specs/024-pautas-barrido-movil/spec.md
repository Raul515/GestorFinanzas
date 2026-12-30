# Especificación 024: Paquete A4 — Pautas Deterministas y Barrido de Cierre de Ciclo desde el Móvil (con Paridad de Margen en PC)

- **Estado**: Aprobada — Lista para iniciar Fase 1
- **Rama de trabajo**: `feat/spec-024-pautas-barrido-movil` (nacida de `develop`)
- **Ámbito**: Perfil Personal — Backend FastAPI/SQLite (`services/mobile/guidelines_mobile_service.py`, `services/mobile/summary_service.py`, `schemas/mobile.py`, `routers/mobile.py`), Frontend PC Streamlit (`services/guidelines_view.py`) y Companion Móvil PWA/APK (`v1.11.0` / `code: 26` / `sw.js v30`). La Cuenta Conjunta (Spec 010) permanece aislada y sin cambios.
- **Ítem de `BACKLOG.md` cubierto**: `#1` (Paquete A4: Pautas Deterministas y Barrido de Cierre de Ciclo desde el Móvil).

---

## 1. Motivación y Problemas Resueltos

1. **Dependencia del escritorio para el cierre de ciclo y pautas 50/30/20**: todo el motor determinista de pautas, estrategias de excedente/bonus, compensaciones de déficit y barrido reversible (`Spec 008 + Spec 018 + Spec 019 + Spec 023`) residía en el backend, pero carecía de interfaz en el Companion Móvil (`PWA / APK`).
2. **Riesgo de quedarse a `0,00 €` al barrer días antes de cobrar (*Leave-Behind Buffer*)**: al activarse la ventana de cierre `<= 5 días` antes del próximo cobro de nómina (`Spec 019`), un barrido rígido del `100 %` de `Sin Asignar` obligaba a esperar hasta el último día si el usuario quería conservar un pequeño margen (`20 €` / `50 €`) para gastos menudos previos al ingreso.
3. **Visibilidad y protección de transacciones de pauta en `Historial` móvil**: las transacciones automáticas `[Pauta ...]` (`applied_strategy_id != None`) no mostraban distintivo propio ni filtro rápido en `Historial` móvil, pudiendo inducir a intentos de edición manual (bloqueados con `HTTP 400` por `personal_repo.py`).

---

## 2. Principios Constitucionales e Integración Transversal

1. **Fuente Única de Verdad en Backend (Principios 2, 3, 4, 5 y 7)**:
   - El cliente móvil **jamás recalcula** objetivos 50/30/20, excedentes, desvíos ni ventanas de cierre para evaluar pautas: un servicio SSOT (`guidelines_mobile_service.py`) resuelve en servidor los agregados reales del ciclo `YYYY-MM` (respetando reembolsos Bizum netos de Spec 020, ciclo configurable de Spec 019, compromisos fijos mensuales de Spec 023 y ajustes `MonthlyTargetAdjustment` de Spec 018) e invoca `get_monthly_guidelines_report()`.
   - `GET /api/mobile/summary` incluye un resumen ligero `guidelines_badge` para pintar el estado vivo en `Mi Mes` con **0 peticiones HTTP adicionales** al abrir la pestaña.
2. **Salvaguardas Patrimoniales, Anti-Negativos y Ventana Estricta (Principio 8 + Specs 008/018/019)**:
   - Mientras `EmergencyFund` no cubra los **3 meses mínimos** (`is_emergency_fund_completed == False`), las estrategias positivas (`FIRE`, `80 %` de `Híbrido 80/20`, `Bonus`) bloquean o redirigen forzosamente al Fondo de Emergencia, y el `20 %` de `Bonus 80/20` queda bloqueado.
   - El `20 %` de Deseos en `Híbrido 80/20` y `Bonus 80/20` solo acepta subcategorías de provisión (`is_wants_reserve_subcategory()`), admitiendo en móvil **división multi-hucha** (de 2 a 4 particiones en pasos del `5 %` que sumen exactamente `20,0 %`).
   - El **Barrido de Cierre (`MONTH_END_SWEEP`)** solo se habilita dentro de la ventana estricta de los últimos 5 días del ciclo actual (`is_cycle_end_window == True`) o en ciclos pasados ya cerrados (`month_key < current_cycle_key`) cuando `unassigned_amount > 5.00 €` (**Opción 4A**). Fuera de ventana en el ciclo actual (o futuro), el backend rechaza `POST /api/mobile/guidelines/sweep` con `HTTP 400` y la UI muestra la fecha exacta de apertura en `DD/MM/AAAA`.
   - Toda reversión (`↩️ Deshacer Estrategia` / `↩️ Deshacer Barrido`) pasa por `validate_no_negative_fund_impact()` (`HTTP 400`), revierte `EmergencyFund` y restaura el colchón prudencial (`restore_sweep_cushion_if_needed()`).
3. **Consistencia Offline/Online, Privacidad, Idioma y Fechas (Principios 9, 10, 12 y 13)**:
   - En modo `Offline`, el móvil muestra el último informe de pautas cacheado del ciclo en **modo solo lectura**.
   - En modo `Online`, antes de evaluar o ejecutar cualquier acción mutadora de pautas/barrido, si existen movimientos locales pendientes (`PENDING_SYNC` o `PENDING_EDITS`), el móvil ejecuta automáticamente la sincronización previa; si persiste algún `SYNC_ERROR`, bloquea la ejecución avisando al usuario para no barrer saldo ya gastado offline.
   - El 100 % de los importes en la tarjeta de `Mi Mes` y en `GuidelinesModal` respetan el **Modo Privacidad `👁️`** (`•••• €`, Spec 020).
   - Código, esquemas y rutas REST 100 % en inglés; interfaz, mensajes y documentación 100 % en español; fechas visibles siempre en **`DD/MM/AAAA`**.

---

## 3. Requisitos Funcionales

### RF-1: Tarjeta Contextual Siempre Visible en `Mi Mes` (Opción 1A)
- En `MonthlySummaryView.tsx`, justo debajo de `💼 Nómina y Gastos Fijos`, se renderiza siempre una tarjeta de ancho completo **`🧭 Pautas y Cierre de Ciclo`** que adapta su acento visual, icono y subtítulo al estado SSOT (`guidelines_badge`):
  1. **Barrido listo (`is_sweep_ready == True`)**: acento esmeralda destacado indicando el remanente disponible para barrer a huchas.
  2. **Pauta o desvío activo (`ALERT` / `WARNING` o excedente operable)**: acento coral/ámbar/índigo indicando el nº de pautas o desvío principal.
  3. **Barrido o estrategia ya ejecutada sin desvíos pendientes**: acento esmeralda suave confirmando el importe optimizado/barrido.
  4. **Ciclo en orden fuera de ventana de cierre**: estilo neutro discreto (`Cumplimiento 50/30/20 en orden · Cierre disponible desde el DD/MM/AAAA (en X días)`).

### RF-2: Vista Dedicada `GuidelinesModal` con 2 Pestañas (`🧹 Cierre y Barrido` | `🧭 Pautas 50/30/20`)
- Al tocar la tarjeta en `Mi Mes`, se abre `GuidelinesModal.tsx` a pantalla completa (`fixed inset-0 z-40`), seleccionando por defecto:
  - **`🧹 Cierre y Barrido`** si `is_sweep_allowed` es `True` (últimos 5 días del ciclo o ciclo pasado con remanente/barrido aplicado).
  - **`🧭 Pautas 50/30/20`** durante el resto del ciclo.
- Tras ejecutar o deshacer cualquier acción, el móvil recarga coordinadamente el informe de pautas, el resumen de `Mi Mes`, `historyCache` y `personalFunds` (actualizando al instante Donut, Calendario, Historial y Huchas).

### RF-3: Selector *"Dejar Margen en Cuenta"* en Barrido (`PC + Móvil`) y Reversión Independiente
- Tanto en **Móvil (`GuidelinesModal.tsx`)** como en **PC (`src/frontend/services/guidelines_view.py`)**, cuando el barrido está activo (`unassigned_amount > 5.00 €`), el usuario dispone de píldoras rápidas para elegir cuánto barrer del saldo `Sin Asignar`:
  - **`Barrer 100 %`** (por defecto), **`Dejar 20 €`**, **`Dejar 50 €`** (habilitadas cuando `Sin Asignar` supera dicho margen) o **`Importe manual`** (`> 0 €` y `<= Sin Asignar`).
- Si existe un **Colchón Prudencial (50 %)** activo en el ciclo, permite elegir entre **`✨ Completar estrategia del mes`** (`INHERIT_STRATEGY`, con vista previa proporcional por hucha sobre el importe elegido) o **`🏦 Enviar 100 % a una Hucha de Ahorro`** (`DEFAULT_SAVINGS`).
- Como `MONTH_END_SWEEP` acumula importes sobre la misma entidad consolidada del mes, si el usuario barre dejando margen a falta de 3 días y el último día barre el resto, ambos quedan agrupados y pueden revertirse juntos en 1 toque con **`↩️ Deshacer Barrido`**.
- Fuera de la ventana de 5 días en el ciclo actual (**Opción 4A**), la pestaña muestra el aviso bloqueado con la fecha exacta `DD/MM/AAAA` y días restantes, más un botón directo para pasar a `🧭 Pautas 50/30/20`.

### RF-4: Paridad Completa de Pautas y Compensaciones en Móvil (Opción 2A + Divisor Multi-Hucha 80/20)
- En la pestaña **`🧭 Pautas 50/30/20`** de `GuidelinesModal.tsx` se presentan tarjetas táctiles legibles (sin tablas HTML anchas):
  1. **Semáforo diagnóstico del ciclo** + estado de cobertura del Fondo de Emergencia (`X.X / 3.0 meses`) y ajuste compensatorio activo sobre el tope del 30 % si existe.
  2. **Estrategias de Excedente (`NEEDS_SURPLUS`) e Ingreso Extraordinario (`EXTRAORDINARY_INCOME`)**:
     - Conmutador **`100 % Total`** | **`50 % con Colchón Prudencial`** (en `NEEDS_SURPLUS`, preseleccionando `100 %` en ventana de cierre y `50 %` fuera de ella).
     - Selector de estrategia (`🚀 Acelerador FIRE`, `🎯 Sinking Fund 50/50`, `✨ Híbrido 80/20` y opciones de `Bonus`), respetando bloqueo por liquidez libre real (`available_allocation_amount <= 5 €`), advertencia por exceso en Deseos y salvaguarda del Fondo de Emergencia.
     - **Divisor multi-hucha del `20 %` en `Híbrido 80/20`**: cuando existan `>= 2` subcategorías elegibles en Huchas de Deseos, interruptor *"Dividir el 20 % entre varias huchas"* permitiendo de **2 a 4 particiones** en pasos del `5 %` con validación exacta `∑ = 20,0 %`.
     - Botón con confirmación **`↩️ Deshacer Estrategia`** para estrategias ya aplicadas.
  3. **Acciones de Compensación de Déficit**:
     - `WANTS_DEFICIT`: selector para programar recorte en `M+1` sobre una partida fija de Deseos con presupuesto suficiente (`>= exceso`) o sobre el **`🎯 Tope Global del 30 %`**, más visualización y botón para **anular recortes compensatorios activos** (`DELETE /api/mobile/guidelines/target-adjustments/{id}`).
     - `NEEDS_DEFICIT`: selector y acción **`⚡ Amortiguar con Deseos del ciclo`** cuando exista partida fija elegible `>= exceso`.
     - `INCOME_SHORTFALL`: acción **`❄️ Congelar Deseos fijos de este ciclo a 0 €`** con confirmación.

### RF-5: Distintivo `🧭 Pauta`, Protección de Edición y Chip de Filtro en `Historial` Móvil
- `MobileHistoricalTransactionItem` expone `applied_strategy_id: Optional[int] = None`.
- Toda transacción con `applied_strategy_id != null` (o descripción legacy `[Pauta...`) se identifica como movimiento de pauta:
  - En `SwipeableTransactionCard.tsx`: muestra insignia **`🧭 Pauta`** y oculta/desactiva la acción `✏️ Editar` (y `🤝 Compartido` / `⚡ Atajo`) para evitar errores manuales, manteniendo `🗑️ Borrar` (que en backend revierte atómicamente la estrategia vinculada si se confirma).
  - En `HistoryView.tsx`: se añade un nuevo chip en la barra de filtros rápidos **`🧭 Pautas`** para listar exclusivamente las asignaciones automáticas de estrategias y barridos.

---

## 4. Criterios de Aceptación

1. `GET /api/mobile/guidelines?month=YYYY-MM` calcula en backend los mismos importes e idénticas pautas que `POST /guidelines/monthly` en PC para el mismo ciclo.
2. `POST /api/mobile/guidelines/sweep` rechaza con `HTTP 400` importes `> Sin Asignar` o intentos fuera de la ventana `<= 5 días` en el ciclo abierto actual, y acepta importes parciales (*dejar margen*) tanto en PC como en Móvil.
3. En `Regla 80/20` móvil, el divisor multi-hucha solo habilita `⚡ Aplicar 80/20` cuando las particiones suman exactamente `20,0 %` sobre huchas de Deseos válidas (`is_wants_reserve_subcategory`).
4. Con **Modo Privacidad `👁️`** activo, ningún importe en euros queda expuesto en la tarjeta de `Mi Mes` ni dentro de `GuidelinesModal`.
5. `HistoryView` filtra correctamente por `🧭 Pautas` y `SwipeableTransactionCard` marca los movimientos de pauta sin ofrecer edición manual.
6. Todas las pruebas acotadas de backend (`pytest`), frontend PC (`pytest`), chequeo estático TypeScript (`tsc --noEmit`), tests móviles y `npm run build:pwa` (`v1.11.0`, `code: 26`, `sw.js v30`) pasan al 100 %.
