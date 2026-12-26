# Especificación 020: Paquete A1 — Modo Privacidad, Calculadora en Teclado y Compensación de Reembolsos (Bizums)

- **Estado**: Completada (Fases 1–3 verificadas en rama `feat/spec-020-privacidad-calculadora-reembolsos`)
- **Rama de trabajo**: `feat/spec-020-privacidad-calculadora-reembolsos` (nacida de `develop`)
- **Ámbito**: Perfil Personal — Companion Móvil PWA/APK (`v1.7.0` / `sw.js v21`), Backend FastAPI/SQLite y Frontend PC (Streamlit). La Cuenta Conjunta (Spec 010) no se ve afectada.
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
     - Solo se puede vincular un reembolso a una transacción de **gasto** (no a un ingreso ni a otro reembolso).
     - `sum(reimbursements_for_E) + R.amount <= E.amount` (prohibido reembolsar más del importe pagado).
     - Si el gasto original `E` pertenece a una hucha personal y el reembolso reduciría el saldo de la hucha por debajo de `0,00 €`, aplica `validate_no_negative_fund_impact()` (`HTTP 400`).
  5. **Borrado seguro**:
     - Borrar un reembolso `R` restaura automáticamente el importe bruto/neto de `E`.
     - Si se borra el gasto original `E`, sus reembolsos vinculados quedan desvinculados (`reimburses_transaction_id = NULL` vía `ondelete="SET NULL"`) con advertencia previa en la confirmación de borrado.
- **Interfaz PC (Streamlit — `personal_monthly_view.py`)**:
  - En el formulario de nueva transacción: checkbox opcional *"Compartido / Espero reembolso"* (`is_reimbursable`).
  - En el historial mensual:
    - Los gastos con reembolsos vinculados muestran claramente el desglose: **`90,00 € → Neto: 30,00 €`** *(Reembolsado: 60,00 €)* y badge `🤝 Pendiente reembolso` si está marcado como reembolsable y aún no compensado.
    - Acción rápida **`💸 Reembolso`** (popover) en cada fila de gasto para registrar en 1 paso un Bizum/reembolso vinculado (`amount`, `date`, `description`) con validación en vivo del máximo reembolsable.
- **Interfaz Móvil (PWA `v1.7.0` / `code: 18` / `sw.js v21`)**:
  - En `Captura` (modo `Gasto`): píldora opcional discreta `🤝 Compartido` (`is_reimbursable`).
  - En `Captura` (modo `Ingreso`): opción rápida **"🔗 Compensar un gasto reciente"** que despliega un selector con los gastos recientes de los últimos 30 días (priorizando los marcados como `🤝 Compartido` con saldo pendiente de reembolsar) y valida el importe máximo.
  - En `Mi Mes`, `Historial`, `Buscar` y `DayTransactionsSheet`: muestran el **importe neto** del gasto compensado (con detalle del reembolso vinculado) y respetan `net_amount` en el Donut, barras 50/30/20, calendarios y gráfico lineal (tanto online como offline en `offlineEngine.ts` y `monthlyAnalytics.ts`).

---

## 4. Criterios de Aceptación Globales

1. **Modo Privacidad (`RF-1`)**: activar `👁️` enmascara el 100 % de importes en las 5 pestañas y modales, persiste tras recargar la PWA y deja visible únicamente la cifra en tecleo activo en `Captura`.
2. **Calculadora (`RF-2`)**: `47,80 ÷ 2` produce `23,90`; `12,40 + 3,50` produce `15,90`; `20 - 5,50` produce `14,50`; división por 0 y valores negativos se manejan sin errores ni `NaN`.
3. **Reembolsos (`RF-3`)**: con un gasto de `90 €` en Deseos y `60 €` en Bizums vinculados, `Ingresos Netos` no cambia, `Deseos` computa exactamente `30,00 €`, intentar vincular `40 €` extra devuelve `HTTP 400`, y PC + Móvil (`v1.7.0`) coinciden al céntimo.
