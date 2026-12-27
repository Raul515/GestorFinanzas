# Especificación 020: Paquete A1 — Modo Privacidad, Calculadora en Teclado y Compensación de Reembolsos (Bizums)

- **Estado**: En desarrollo (Fases 1–3 completadas; Fase 4 de refinamiento QA aprobada y pendiente de implementación en `feat/spec-020-privacidad-calculadora-reembolsos`)
- **Rama de trabajo**: `feat/spec-020-privacidad-calculadora-reembolsos` (nacida de `develop`)
- **Ámbito**: Perfil Personal — Companion Móvil PWA/APK (`v1.7.0` / `sw.js v22`), Backend FastAPI/SQLite y Frontend PC (Streamlit). La Cuenta Conjunta (Spec 010) no se ve afectada.
- **Ítems de `BACKLOG.md` cubiertos**: `#1` (Modo Privacidad `👁️`), `#2` (Gastos Divididos y Compensación de Reembolsos / Bizums) y `#3` (Teclado Numérico con Calculadora Integrada `+, -, ÷2, =`).

---

## 1. Motivación

Este paquete resuelve tres necesidades de altísima frecuencia en el uso diario real (especialmente al salir a cenar, viajar o compartir pagos con amigos):
1. **Privacidad en público (`#1`)**: abrir la app móvil en el metro, en un restaurante o al enseñarla sin exponer en pantalla tu sueldo, huchas ni Fondo de Emergencia.
2. **Cálculos rápidos sin cambiar de app (`#3`)**: dividir una cuenta a medias (`47,80 ÷ 2`) o sumar dos tickets (`12,40 + 3,50`) directamente desde el teclado numérico de captura rápida.
3. **Contabilidad 50/30/20 real ante reembolsos Bizum (`#2`)**: si adelantas `90,00 €` de una cena entre 3 amigos y recibes `60,00 €` por Bizum, hoy el sistema suma `+90 €` en Deseos y `+60 €` en Ingresos (distorsionando los topes 50/30/20 y el % real). Con la compensación vinculada, el gasto neto real en Deseos pasa a ser **`30,00 €`** y los `60,00 €` reembolsados **no** inflan tus ingresos.

---

## 2. Principios Constitucionales y Reglas de Diseño

1. **SSOT Contable (Principio 2)**: Toda deducción de reembolsos sobre el gasto neto (`net_amount = max(0, amount - reimbursed_amount)`) se calcula de forma determinista y unificada en el backend (`financial_calculator.py`, `mobile/summary_service.py`, `personal_funds_service.py`), sin duplicar fórmulas divergentes en PC.
2. **Validación Defensiva Anti-Exceso (Principio 5)**: Un gasto nunca puede recibir reembolsos acumulados superiores a su importe original (`sum(reimbursements) <= original_expense.amount`); el backend rechaza cualquier exceso con `HTTP 400`.
3. **Idiomas y Fechas (Principios 12 y 13)**: Columnas SQLite, esquemas Pydantic y endpoints 100 % en inglés (`reimburses_transaction_id`, `reimburses_mobile_event_id`, `is_reimbursable`, `reimbursed_amount`, `net_amount`); UI y mensajes 100 % en español con fechas `DD/MM/AAAA`.
4. **Retrocompatibilidad 100 %**: Todas las transacciones existentes (sin vínculo de reembolso) se comportan de forma idéntica al sistema actual.

---

## 3. Requisitos Funcionales

### RF-1: Modo Privacidad en 1 Toque en App Móvil (`👁️` / `🙈`)
- **Control en Cabecera (`App.tsx`)**: botón discreto de icono (`Eye` / `EyeOff`) junto al indicador de conexión en la barra superior de la app móvil.
- **Persistencia local**: estado `privacyMode: boolean` guardado en `localStorage` (`gestor_mobile_privacy_mode`, defecto `false`), disponible al instante incluso offline.
- **Cobertura global mediante contexto/helper (`PrivacyContext` / `formatPrivateEuro`)**:
  - Enmascara todos los importes monetarios visibles con **`•••• €`** en:
    - `Mi Mes` (`MonthlySummaryView`, tarjetas balance, barras 50/30/20, `MonthlyDonutChart`, `MonthlyCalendar`, `DayTransactionsSheet`, `CategoryLineChart` y `CategoryDetailModal`).
    - `Huchas` (`PersonalFundsView`: saldos, metas, totales y movimientos).
    - `Historial` (`HistoryView`) y `Buscar` (`SearchView`).
    - `Captura` (`QuickCaptureView`: semáforo/saldo restante de Deseos y atajos rápidos si muestran importe).
  - **Excepción ergonómica en `Captura`**: el importe que el usuario está tecleando activamente en el teclado numérico (`amountStr`) permanece visible para poder introducir la cifra sin errores.

### RF-2: Teclado Numérico con Calculadora Integrada (`+`, `-`, `÷2`, `=`)
- **Micro-barra de operadores en `NumericKeypad.tsx`**:
  - Incorpora botones táctiles compactos **`+`**, **`-`**, **`÷`**, **`÷2`** (atajo 1-toque para dividir el importe actual entre 2 con redondeo a 2 decimales) y **`=`**.
  - Muestra una previsualización discreta de la expresión en curso encima del visor (ej. `47,80 ÷ 2 =` o `12,40 + 3,50 =`) y evalúa de forma segura y determinista (sin `eval()`, usando parser aritmético puro en `src/mobile/src/utils/calculator.ts`).
  - Redondeo bancario/estándar a 2 decimales (`Math.round(val * 100) / 100`), protegiendo contra división por cero y resultados negativos (acotado a `>= 0`).
  - Al pulsar `Guardar` con una expresión pendiente (ej. `12,40 + 3,50` sin haber pulsado `=`), resuelve automáticamente el resultado antes de guardar.

### RF-3: Gastos Divididos y Compensación de Reembolsos (Bizums) — Backend SSOT + PC + Móvil
- **Modelo de Datos (`Transaction` en `src/backend/domain/models/transactions.py`)**:
  - `is_reimbursable: Mapped[bool]` (defecto `False`): marca opcional indicando que el usuario espera reembolso parcial/total en ese gasto.
  - `reimburses_transaction_id: Mapped[Optional[int]]` (`ForeignKey("transactions.id", ondelete="SET NULL")`, indexado): vincula una transacción de tipo ingreso/devolución (`R`) con el gasto original (`E`) que compensa.
  - `reimburses_mobile_event_id: Mapped[Optional[str]]` (`String(36)`, nullable, indexado): permite vincular un reembolso offline desde el móvil a un gasto también creado en el móvil antes de conocer su `id` SQLite, resolviendo el `reimburses_transaction_id` automáticamente durante `POST /api/mobile/sync`.
  - Migración defensiva idempotente en `sqlite_db.py` (`ALTER TABLE transactions ADD COLUMN ...` + índices).
- **Reglas Contables SSOT**:
  1. **No infla ingresos**: toda transacción `R` con `reimburses_transaction_id IS NOT NULL` **se excluye** del cómputo de `Ingresos Netos` (por tanto no altera las metas 50/30/20).
  2. **Deducción directa sobre el gasto original (`E`)**: el gasto efectivo de `E` en su subcategoría y bloque pasa a ser `net_amount(E) = round(max(0.0, E.amount - sum(R.amount)), 2)`.
  3. **Imputación inter-ciclo (si el Bizum llega días después en el siguiente ciclo)**: el descuento de `R` se imputa siempre al **gasto original `E`** (en el ciclo de `E`), garantizando que nunca aparezca un gasto negativo en el ciclo siguiente.
  4. **Validación estricta (`HTTP 400`)**:
     - Solo se puede vincular un reembolso a una transacción de **gasto marcada como compartida (`is_reimbursable == True`)** (no a un ingreso, no a otro reembolso y no a gastos no compartidos).
     - `sum(reimbursements_for_E) + R.amount <= E.amount` (prohibido reembolsar más del importe pagado).
     - Si el gasto original `E` pertenece a una hucha personal y el reembolso reduciría el saldo de la hucha por debajo de `0,00 €`, aplica `validate_no_negative_fund_impact()` (`HTTP 400`).
  5. **Borrado seguro con bloqueo estricto (Opción A — `HTTP 400`)**:
     - Borrar un reembolso `R` restaura automáticamente el importe bruto/neto de `E`.
     - **Bloqueo estricto de borrado sobre el gasto original `E`**: mientras `E` tenga uno o más reembolsos vinculados (`reimbursed_amount > 0`), el backend **prohíbe eliminar `E` (`HTTP 400`)** indicando que deben eliminarse primero los reembolsos asociados (evitando así convertir Bizums en ingresos fantasma o borrar apuntes en cascada sin revisión).
  6. **Salvaguarda para despistes — Cambio retroactivo de estado `🤝 Compartido` (`PATCH`)**:
     - Endpoints `PATCH /transactions/{id}/reimbursable` (PC) y `PATCH /api/mobile/transactions/{identifier}/reimbursable` (Móvil autenticado) permitiendo marcar o desmarcar `is_reimbursable` en cualquier gasto existente desde el historial de **ambas interfaces (PC y Móvil)**.
     - Validación `HTTP 400`: solo aplicable a gastos (no a ingresos ni reembolsos), y prohibido desactivar (`False`) si el gasto ya tiene reembolsos vinculados (`reimbursed_amount > 0`).
- **Interfaz PC (Streamlit — `personal_monthly_view.py`)**:
  - En el formulario de nueva transacción: checkbox opcional *"Compartido / Espero reembolso"* (`is_reimbursable`).
  - En el historial mensual:
    - Los gastos con reembolsos vinculados muestran claramente el desglose: **`90,00 € → Neto: 30,00 €`** *(Reembolsado: 60,00 €)* y badge `🤝 Pendiente reembolso` si está marcado como reembolsable y aún no compensado.
    - Botón toggle rápido **`🤝`** en las filas de gasto para activar o desactivar el estado compartido a posteriori (deshabilitado si ya tiene reembolsos vinculados).
    - Acción rápida **`💸 Reembolso`** (popover) visible **únicamente** en filas de gastos marcados como **`🤝 Compartido` (`is_reimbursable == True`)** con saldo pendiente `> 0`, asignando automáticamente por defecto la subcategoría canónica **`"Devoluciones y Reembolsos"`** y validando en vivo el máximo reembolsable.
    - En el popover de borrado `🗑️`: si el gasto tiene reembolsos vinculados (`reimbursed_amount > 0`), muestra bloqueo/aviso explícito indicando que primero deben borrarse los reembolsos asociados.
- **Interfaz Móvil (PWA `v1.7.0` / `code: 18` / `sw.js v22`)**:
  - En `Captura` (modo `Gasto`): píldora opcional discreta `🤝 Compartido` (`is_reimbursable`); la fila de chips de conceptos frecuentes (`ConceptSuggestions.tsx`) se muestra a **100 % de ancho** debajo de la fila `[Input Concepto + 🤝 Compartido + 📷]` y excluye descripciones automáticas del sistema (`[Pauta%`) desde `get_mobile_catalog()`.
  - En `Captura` (modo `Ingreso`): selector **"🔗 Compensar un gasto reciente (Bizum)"** visible **únicamente** cuando existen gastos marcados como **`🤝 Compartido` (`is_reimbursable === true`)** con saldo pendiente `> 0`. Al seleccionar uno, **autoselecciona automáticamente la subcategoría `"Devoluciones y Reembolsos"`** y valida que el importe no supere el pendiente.
  - En `Historial` (`HistoryView.tsx` + `App.tsx`):
    - Botón táctil **`🤝`** en filas de gasto para marcar/desmarcar como compartido a posteriori (online vía `PATCH` o local si `PENDING_SYNC`, bloqueado si ya tiene reembolsos vinculados).
    - Al eliminar una transacción (`handleDeleteTransaction`): si tiene reembolsos vinculados bloquea el borrado (y revierte ante `HTTP 400` del servidor); tras borrado válido, **purga inmediatamente** el apunte de `transactions`, `historyCache` y `rawSummariesMap` (recalculando totales en caché offline) y lanza `refreshHeavyData(true)` si el servidor está online para evitar registros fantasma en Calendario/Buscar/Reembolsos.
  - En `Mi Mes`, `Historial`, `Buscar` y `DayTransactionsSheet`: muestran el **importe neto** del gasto compensado (con detalle del reembolso vinculado) y respetan `net_amount` en el Donut, barras 50/30/20, calendarios y gráfico lineal (tanto online como offline en `offlineEngine.ts` y `monthlyAnalytics.ts`).

---

## 4. Criterios de Aceptación Globales

1. **Modo Privacidad (`RF-1`)**: activar `👁️` enmascara el 100 % de importes en las 5 pestañas y modales, persiste tras recargar la PWA y deja visible únicamente la cifra en tecleo activo en `Captura`.
2. **Calculadora (`RF-2`)**: `47,80 ÷ 2` produce `23,90`; `12,40 + 3,50` produce `15,90`; `20 - 5,50` produce `14,50`; división por 0 y valores negativos se manejan sin errores ni `NaN`.
3. **Reembolsos (`RF-3`)**: con un gasto marcado como `🤝 Compartido` de `90 €` en Deseos y `60 €` en Bizums vinculados (asignados automáticamente a `Devoluciones y Reembolsos`), `Ingresos Netos` no cambia, `Deseos` computa exactamente `30,00 €`, intentar vincular `40 €` extra o vincular sobre un gasto no compartido devuelve `HTTP 400`, intentar borrar el gasto mientras tenga Bizums vinculados devuelve `HTTP 400`, el toggle `🤝` funciona en ambos historiales (PC y Móvil), el borrado purga al instante todas las cachés móviles sin dejar registros fantasma, y PC + Móvil (`v1.7.0` / `sw.js v22`) coinciden al céntimo.
