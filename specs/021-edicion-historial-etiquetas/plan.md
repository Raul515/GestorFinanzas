# Plan de Implementación — Spec 021: Paquete A2 (Edición Completa, Historial Agrupado y Etiquetas `#hashtags`)

Ejecución estrictamente **fase a fase** en la rama `feat/spec-021-edicion-historial-etiquetas`, validando el 100 % de las pruebas acotadas al cierre de cada fase y solicitando confirmación explícita antes de continuar a la siguiente ( salvo instrucción expresa del desarrollador).

---

## Fase 1: Backend SSOT — Modelo `tags`, Edición Transaccional (`PUT`) con Guardias Contables y Búsqueda por Etiquetas (Completada)

- **Objetivo**: Construir el soporte persistente y validado en SQLite y FastAPI para etiquetas normalizadas (`tags`) y edición atómica de transacciones (`PUT`) respetando todas las invariantes de `EmergencyFund`, huchas personales (Spec 018), reembolsos Bizum (Spec 020) y pautas/cuenta conjunta.
- **Entregables**:
  1. `src/backend/domain/models/transactions.py` y `src/backend/database/componentes/sqlite_db.py`: columna `tags` (`TEXT` JSON) + propiedad `tags: List[str]` y migración defensiva idempotente `ALTER TABLE transactions ADD COLUMN tags TEXT`.
  2. `src/backend/services/transaction_service.py` y `src/backend/database/componentes/personal_repo.py` (+ `db_interface.py`):
     - Helpers `normalize_tags()` y `extract_hashtags_from_description()` reutilizados tanto en `create_transaction` como en `update_transaction`.
     - Método `update_transaction(transaction_id, payload)` con guardias `HTTP 400` (bloqueo de `applied_strategy_id` y `joint_contribution_uuid`, coherencia con `reimbursed_amount` / `reimburses_transaction_id`, `validate_no_negative_fund_impact` diferencial y ajuste exacto de `EmergencyFund`).
  3. `src/backend/domain/schemas/transactions.py` y `src/backend/domain/schemas/mobile.py`: añadir `tags: List[str]` en esquemas de entrada/salida, `TransactionUpdate`, `MobileTransactionUpdatePayload` y `frequent_tags: List[str]` en `MobileCatalogResponse`.
  4. `src/backend/api/routers/transactions.py`, `src/backend/api/routers/mobile.py`, `src/backend/services/mobile/ingestion_service.py`, `src/backend/services/mobile/summary_service.py` y `src/backend/services/mobile_sync_service.py`:
     - Endpoints `PUT /transactions/{transaction_id}` y `PUT /api/mobile/transactions/{identifier}` (con soporte de reemplazo o borrado de foto de ticket).
     - Extracción de `frequent_tags` en `get_mobile_catalog()` y coincidencia por `#etiqueta` en `search_transactions()`.
  5. Pruebas unitarias (`tests/unit/test_transaction_edit_and_tags.py`) y de integración (`tests/integration/test_transaction_edit_and_tags_api.py`).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_transaction_edit_and_tags.py tests/integration/test_transaction_edit_and_tags_api.py tests/unit/test_reimbursements_service.py tests/integration/test_reimbursements_api.py tests/unit/test_mobile_sync_service.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```

---

## Fase 2: Frontend PC (Streamlit) — Etiquetas `#`, Filtro con Total Neto y Popover `✏️ Editar` en Rejilla Fija (Completada)

- **Objetivo**: Exponer en `Gestión Mensual` del ordenador la captura/visualización/filtrado por etiquetas `#` y la edición en línea de transacciones mediante una columna fija `✏️` alineada con `🤝`, `💸` y `🗑️`.
- **Entregables**:
  1. `src/frontend/api/personal.py` y `src/frontend/api_client.py`: parámetro opcional `tags` en `create_transaccion()` y nueva función `update_transaccion(...) -> Tuple[bool, str]` con propagación limpia de errores `HTTP 400` e invalidación de caché anual.
  2. `src/frontend/views/personal_monthly_view.py`:
     - Campo opcional de etiquetas (`#viaje-roma, #navidad`) en *➕ Añadir Nueva Transacción* (con indicación de que también se auto-detectan en el Concepto).
     - Filtro rápido por `#etiqueta` sobre el historial mensual mostrando tarjeta/resumen del gasto neto acumulado de la etiqueta seleccionada.
     - Badges visuales `#tag` junto a la descripción y nueva columna fija **`✏️`** (`🤝 | 💸 | ✏️ | 🗑️`, o con `📷` delante si hay tickets) con popover de edición completo (`DD/MM/AAAA`, subcategoría, concepto, importe y etiquetas).
- **Verificación**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_personal_ux_frontend.py tests/unit/test_financial_calculator.py
  .\venv\Scripts\python -m compileall -q src/frontend tests
  ```

---

## Fase 3: Companion Móvil (`v1.8.0` / `code: 19` / `sw.js v23`) — Historial Unificado Agrupado, *Swipe* (`✏️ / ⚡ Atajo / 🗑️`), Cola Offline `PENDING_EDITS` y Buscador de Eventos `#` (Completada)

- **Objetivo**: Completar la experiencia móvil moderna en `Captura`, `Historial` y `Buscar` con operativa 100 % online y offline.
- **Entregables**:
  1. `src/mobile/src/types.ts`, `services/storage/transactions.ts`, `services/api.ts`, `services/exporter.ts` y `App.tsx`:
     - Soporte de `tags?: string[]`, `frequent_tags?: string[]` y cola offline `gestor_mobile_pending_edits` (`QueuedTransactionEdit`) sincronizada en `handleTriggerSync` con proyección optimista sobre `transactions`, `historyCache` y `rawSummariesMap`.
     - Handler global `handleAddQuickPresetFromTx()` para convertir cualquier gasto en un **Atajo Rápido 1-Tap** (`QuickPresetChips`) en 1 toque.
  2. `src/mobile/src/components/ConceptSuggestions.tsx` y `QuickCaptureView.tsx`:
     - Layout **2/3 + 1/3** en la fila inferior de concepto: carrusel de conceptos frecuentes (~2/3) + botón píldora **`# Etiqueta`** (~1/3 bajo `🤝 Compartido` + `📷`).
     - Panel desplegable compacto de `# Etiqueta` con chips recientes, input `+ nueva` y nota informativa sobre la auto-detección escribiendo `#etiqueta` en el Concepto.
  3. `src/mobile/src/components/EditTransactionSheet.tsx` *(nuevo)* y `src/mobile/src/components/SwipeableTransactionCard.tsx` *(nuevo)*:
     - *Bottom sheet* completo de edición táctil.
     - Tarjeta reutilizable con *swipe-left* seguro (margen `20 px` anti-gesto OS + bloqueo en scroll vertical) y botón accesible `⋯` desplegando **`✏️ Editar`**, **`⚡ Atajo`** (crear botón 1-Tap) y **`🗑️ Borrar`**, aplicada tanto en `Historial` como en `Buscar`.
  4. `src/mobile/src/components/HistoryView.tsx` y `SearchView.tsx`:
     - En `Historial`: vista unificada PC + Móvil agrupada por día (`Hoy`, `Ayer`, `DD/MM/AAAA`) con total neto diario y chips de filtro (`Este ciclo` / `12 meses`, `Con ticket 📷`, `Solo ingresos`, `Compartidos 🤝`, `Por bloque`).
     - En `Buscar`: sección `🏷️ Tus Etiquetas (#)` y **Tarjeta Resumen del Evento** (gasto neto total, nº movimientos, rango de fechas y desglose por bloques) al filtrar por `#etiqueta`.
  5. Bump a versión **`1.8.0`** (`code: 19`) en `src/mobile/package.json` y `App.tsx`, `CACHE_NAME` `gestor-finanzas-mobile-v23` en `src/mobile/public-pwa/sw.js` y compilación `npm run build:pwa`.
- **Verificación**:
  ```powershell
  Set-Location src/mobile; npx tsc --noEmit; npm run build:pwa
  .\venv\Scripts\pytest -v tests/unit/test_transaction_edit_and_tags.py tests/integration/test_transaction_edit_and_tags_api.py tests/integration/test_mobile_api.py
  .\venv\Scripts\python -m compileall -q src tests
  ```
