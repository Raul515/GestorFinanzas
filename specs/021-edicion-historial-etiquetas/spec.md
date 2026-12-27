# Especificación 021: Paquete A2 — Edición Completa de Movimientos, Historial Agrupado con Swipe-to-Action y Etiquetas Libres (`#hashtags`)

- **Estado**: Aprobada (Pendiente de iniciar Fase 1 en rama `feat/spec-021-edicion-historial-etiquetas`)
- **Rama de trabajo**: `feat/spec-021-edicion-historial-etiquetas` (nacida de `develop`)
- **Ámbito**: Perfil Personal — Backend FastAPI/SQLite, Frontend PC (Streamlit) y Companion Móvil PWA/APK (`v1.8.0` / `code: 19` / `sw.js v23`). La Cuenta Conjunta (Spec 010) no se ve afectada.
- **Ítems de `BACKLOG.md` cubiertos**: `#1` (Edición de Movimientos + *Swipe-to-Action* + Historial Agrupado por Día `F3 + B3`) y `#2` (Etiquetas / Hashtags Libres `#viaje-roma`, `#navidad`, `#coche`).

---

## 1. Motivación

Tras consolidar en la Spec 020 el modo privacidad, la calculadora integrada y la contabilidad neta de reembolsos Bizum, este **Paquete A2** resuelve dos fricciones clave del uso diario:
1. **Corrección sin destruir histórico (`#1`)**: evitar tener que borrar y volver a introducir desde cero un gasto o ingreso cuando hubo una errata en el importe, fecha, subcategoría, concepto, foto o etiquetas, modernizando además el `Historial` móvil con agrupación diaria unificada (PC + Móvil), filtros rápidos y acciones *swipe* (`✏️ Editar`, `⚡ Crear Atajo 1-Tap`, `🗑️ Borrar`).
2. **Seguimiento transversal de eventos sin ensuciar subcategorías (`#2`)**: etiquetar gastos de distintas subcategorías (vuelos, hotel, restaurantes, ocio) bajo un mismo hashtag (`#viaje-roma`, `#navidad`, `#coche`) y consultar al instante el **coste neto total del evento** en el buscador y en el historial mensual.

---

## 2. Principios Constitucionales y Reglas de Diseño

1. **SSOT Contable y Guardias Patrimoniales (Principios 2 y 5)**: Toda edición pasa por un único motor transaccional en el backend (`update_transaction`), recalculando diferencias netas sobre `EmergencyFund` y bloqueando con `HTTP 400` cualquier edición que deje una hucha personal en saldo negativo (`validate_no_negative_fund_impact`) o rompa la consistencia con reembolsos Bizum (Spec 020) o pautas/cuenta conjunta (Specs 008 y 010).
2. **Idiomas y Fechas (Principios 12 y 13)**: Columnas SQLite, esquemas Pydantic y endpoints 100 % en inglés (`tags`, `frequent_tags`, `PUT /transactions/{id}`, `PUT /api/mobile/transactions/{identifier}`); UI, mensajes y documentación 100 % en español con fechas `DD/MM/AAAA`.
3. **Paridad Offline-First**: En móvil, editar un movimiento `PENDING_SYNC` muta directamente la cola local; editar sin conexión un movimiento ya `SYNCED` lo registra en `gestor_mobile_pending_edits` (LWW por identificador) proyectando los cambios al instante en todas las vistas.

---

## 3. Requisitos Funcionales

### RF-1: Edición Transaccional SSOT (`PUT`) con Guardias Contables (Backend + PC + Móvil Offline)
- **Endpoints REST**:
  - `PUT /transactions/{transaction_id}` (PC Streamlit / REST general).
  - `PUT /api/mobile/transactions/{identifier}` (Companion Móvil autenticado con `X-Mobile-Pairing-Token`, aceptando `id` numérico o `mobile_event_id`).
- **Campos editables**: `date`, `subcategory_id` (o `subcategory_name` en móvil), `amount` (`> 0`), `description`, `is_reimbursable`, `tags`, y comprobante en móvil (`receipt_base64` / `remove_receipt`).
- **Guardias estrictas `HTTP 400`**:
  1. **Movimientos protegidos de sistema**: prohibido editar individualmente transacciones pertenecientes a una **Pauta / Barrido aplicado** (`applied_strategy_id IS NOT NULL`) o vinculadas a una **Aportación a Cuenta Conjunta** (`joint_contribution_uuid IS NOT NULL`).
  2. **Coherencia con Reembolsos Bizum (Spec 020)**:
     - Si la transacción es un **gasto con reembolsos ya vinculados (`reimbursed_amount > 0`)**: prohibido rebajar `amount` por debajo de `reimbursed_amount`, prohibido moverla a una subcategoría de `Ingresos` y prohibido desactivar `is_reimbursable`.
     - Si la transacción es un **reembolso vinculado (`reimburses_transaction_id IS NOT NULL`)**: se revalida que la suma de reembolsos del gasto padre con el nuevo importe no supere el importe bruto del gasto padre, que permanezca en una subcategoría de ingresos y que no provoque saldo negativo en la hucha del gasto padre.
  3. **Sincronización diferencial con Huchas Personales y `EmergencyFund` (Spec 018)**:
     - Se calcula el delta neto por subcategoría entre el estado anterior y el nuevo (`{old_sub_id: -old_net, new_sub_id: +new_net}`, o `{sub_id: new_net - old_net}` si no cambia de subcategoría).
     - Se ejecuta `validate_no_negative_fund_impact(db, deltas)` antes de confirmar (`HTTP 400` si alguna hucha quedase en `< 0,00 €`).
     - Se aplica el delta exacto sobre `EmergencyFund.current_balance` cuando la subcategoría anterior y/o la nueva sea `"Fondo de emergencia"` (o en edición de un reembolso vinculado a `"Fondo de emergencia"`).
- **Edición en PC (`personal_monthly_view.py` — Opción 2A)**:
  - Nueva acción fija **`✏️`** integrada en la rejilla alineada del historial mensual (`🤝 | 💸 | ✏️ | 🗑️`, o `📷 | 🤝 | 💸 | ✏️ | 🗑️` cuando haya tickets en el mes), abriendo un popover prellenado (`DD/MM/AAAA`, categoría/subcategoría, concepto, importe y etiquetas `#`).
- **Edición en Móvil (`EditTransactionSheet.tsx` + Cola Offline `PENDING_EDITS`)**:
  - *Bottom sheet* táctil prellenado con importe, fecha, categoría/subcategoría jerárquica, concepto, etiquetas `#`, estado `🤝 Compartido` y foto del ticket.
  - Si el movimiento es `PENDING_SYNC`, actualiza directamente el elemento en `localStorage.transactions`.
  - Si el movimiento está sincronizado (`SYNCED` o de `historyCache`): online envía `PUT /api/mobile/transactions/{identifier}` y refresca cachés; offline guarda la edición en `gestor_mobile_pending_edits` y proyecta optimistamente los cambios en `transactions`, `historyCache` y `rawSummariesMap`.

### RF-2: Historial Móvil Unificado Agrupado por Día, Filtros y *Swipe-to-Action* (con `⚡ Crear Atajo 1-Tap`)
- **Historial Unificado PC + Móvil (`HistoryView.tsx` — Opción 1A)**:
  - Mantiene en la parte superior el bloque de sincronización cuando existan operaciones `PENDING_SYNC`, `PENDING_EDITS` o `SYNC_ERROR`.
  - El listado principal combina y deduplica (por `mobile_event_id`) los movimientos locales del teléfono y `historyCache` (incluyendo los registrados en PC).
- **Agrupación visual por Día**:
  - Cabecera diaria con etiqueta natural (**`Hoy`**, **`Ayer`** o **`DD/MM/AAAA`**) y balance/gasto neto del día a la derecha (respetando Modo Privacidad `👁️` y descontando reembolsos Bizum).
- **Chips rápidos de filtro**:
  - Alcance temporal: **`Este ciclo`** *(activo por defecto)* | **`Últimos 12 meses`**.
  - Filtros combinables: **`Con ticket 📷`**, **`Solo ingresos`**, **`Compartidos 🤝`** y filtro por bloque (**`Necesidad`**, **`Deseo`**, **`Ahorro`**).
- **Tarjeta Interactiva Compartida (`SwipeableTransactionCard.tsx`) en `Historial` y `Buscar`**:
  - Sustituye el botón `🗑️` fijo en cada fila por un indicador/botón discreto de acciones **`⋯`** a la derecha (conservando el botón `📷` si tiene ticket y el toggle/badge `🤝`).
  - **Deslizar hacia la izquierda (*swipe-left*)** (con guarda de `20 px` desde el borde de pantalla para no interferir con el gesto "Atrás" de Android/iOS y bloqueo ante scroll vertical) o **pulsar `⋯`** despliega la bandeja de acciones:
    1. **`✏️ Editar`**: abre `EditTransactionSheet`.
    2. **`⚡ Atajo`** *(solo en gastos ordinarios)*: **crea directamente un botón en la barra de Atajos Rápidos 1-Tap** (`QuickPresetChips`) con el emoji, concepto, importe y subcategoría de ese gasto (evitando duplicados idénticos y confirmando con toast `"⚡ Añadido a tus Atajos 1-Tap"`).
    3. **`🗑️ Borrar`**: abre el modal de confirmación de borrado (respetando el bloqueo estricto si tiene reembolsos vinculados).

### RF-3: Sistema de Etiquetas / Hashtags Libres (`#viaje-roma`, `#navidad`) y Resumen Neto de Evento
- **Modelo y Normalización Canónica (`tags`)**:
  - Nueva columna `tags: Optional[str]` en `transactions` (migración defensiva idempotente en `sqlite_db.py`), almacenada como JSON array compacto y expuesta como `tags: List[str]` en todos los esquemas Pydantic y TypeScript.
  - Normalización determinista (`normalize_tags`): minúsculas, prefijo `#` obligatorio, espacios internos convertidos a `-`, caracteres permitidos `[a-z0-9áéíóúüñ_-]`, máx. `32` caracteres por etiqueta, sin duplicados y máx. `8` etiquetas por transacción.
  - **Auto-extracción desde el concepto**: cualquier token `#etiqueta` escrito dentro de `description` (ej. `"Cena Trattoria #viaje-roma"`) se extrae automáticamente a `tags` (`["#viaje-roma"]`) limpiando el concepto (`"Cena Trattoria"`), tanto en móvil como en PC/backend.
  - `/api/mobile/catalog` añade `frequent_tags: List[str]` con las etiquetas más usadas en los últimos 12 meses.
- **Ergonomía 2/3 + 1/3 en `Captura` Móvil (`QuickCaptureView.tsx` + `ConceptSuggestions.tsx` — Propuesta 3A)**:
  - **Fila 1**: `[ Input Concepto ]` + `[ 🤝 Compartido ]` + `[ 📷 ]`.
  - **Fila 2 (distribución ~2/3 + ~1/3)**:
    - **Izquierda (~2/3)**: carrusel horizontal con los chips de conceptos más frecuentes.
    - **Derecha (~1/3, alineado bajo `🤝 Compartido` + `📷`)**: botón píldora compacto **`# Etiqueta`** (mostrando contador activo ej. `# 2` cuando hay etiquetas seleccionadas).
  - Al pulsar **`# Etiqueta`**, se despliega debajo un panel compacto con chips de `frequent_tags`, mini-input `+ etiqueta` para añadir/quitar etiquetas y **aviso explícito de ayuda**: *"💡 También puedes escribir `#etiqueta` dentro del Concepto y se detectará sola al guardar."*
- **Buscador Móvil (`SearchView.tsx`) y Filtro en PC (`personal_monthly_view.py`)**:
  - En `Buscar` (sin texto): bloque **`🏷️ Tus Etiquetas (#)`** con chips táctiles de las etiquetas existentes.
  - En `Buscar` (al seleccionar o buscar una `#etiqueta`): **Tarjeta Resumen del Evento** encima de los resultados mostrando:
    - **Gasto Neto Total del Evento** (usando `net_amount` para descontar Bizums vinculados, más ingresos no reembolso si los hubiera).
    - Nº de movimientos, rango de fechas (`DD/MM/AAAA – DD/MM/AAAA`) y desglose por bloques (`Necesidades` / `Deseos` / `Ahorro`).
  - En PC (`personal_monthly_view.py`): campo opcional de etiquetas al crear/editar transacción, visualización de píldoras `#tag` en la columna de descripción y selector de filtro por `#etiqueta` encima del historial mensual con resumen del total neto filtrado.

---

## 4. Criterios de Aceptación Globales

1. **Integridad Contable en Edición (`RF-1`)**: editar importe o subcategoría actualiza al céntimo el 50/30/20, huchas y `EmergencyFund`, rechazando con `HTTP 400` sobregiros de huchas, rebajas por debajo de Bizums recibidos o edición de pautas/aportaciones conjuntas.
2. **Historial Unificado y *Swipe* (`RF-2`)**: `Historial` móvil muestra apuntes de PC + Móvil agrupados por día con totales netos exactos; deslizar o pulsar `⋯` en `Historial` y `Buscar` permite editar (online y offline), crear un **Atajo 1-Tap** directo o borrar.
3. **Etiquetas y Resumen de Evento (`RF-3`)**: la fila 2/3 + 1/3 en `Captura` mantiene la pantalla compacta, escribir `#viaje-roma` en el concepto o elegirlo en `# Etiqueta` normaliza la etiqueta y limpia el concepto, y buscar `#viaje-roma` muestra el gasto neto real acumulado del evento en `v1.8.0` (`sw.js v23`).
