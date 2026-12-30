# MEMORY.md — Estado Arquitectónico Vigente

Memoria caliente del proyecto **Gestor de Finanzas Personales**, basado en la metodología **50/30/20** (50 % Necesidades Básicas, 30 % Deseos, 20 % Ahorro e Inversión) con seguimiento dinámico del fondo **Sin Asignar**.

- Para histórico cronológico completo de decisiones y fases cerradas, consultar [CHANGELOG.md](CHANGELOG.md).
- Para mejoras pendientes, ideas y deuda técnica priorizada, consultar [BACKLOG.md](BACKLOG.md).

---

## 1. Arquitectura Actual

### Backend (`src/backend/`)
- **Framework y Tipado**: FastAPI + SQLAlchemy 2.0 (mapeo declarativo fuertemente tipado) + Pydantic v2.
- **Routers REST**: desacoplados en `src/backend/api/routers/`:
  - Finanzas personales: `categories.py`, `budgets.py`, `transactions.py`, `guidelines.py`, `personal_funds.py`, `safety_guard.py`, `fixed_commitments.py`.
  - Finanzas compartidas: paquete `src/backend/api/routers/joint/` (`account.py`, `contributions.py`, `sinking_funds.py`, `sync.py`, `transactions.py`).
  - Mercado e IA: `market.py`, `screener.py`, `deepdive.py`, `watchlist.py`, `copilot.py`, `committee.py`.
  - Sistema y móvil: `backup.py`, `updater.py`, `metrics.py`, `mobile.py`.
- **Servicios SSOT**: lógica desacoplada en `src/backend/services/`:
  - Contabilidad personal: `financial_calculator.py`, `safety_guard.py`, `guidelines_service.py`, `guidelines_application_service.py`, `personal_funds_service.py`, `reimbursement_service.py`, `transaction_service.py`, `fixed_commitment_service.py`.
  - Cuenta conjunta: `joint_accounting_service.py`, `joint_sync_service.py`.
  - Companion móvil: paquete `src/backend/services/mobile/` (`ingestion_service.py`, `summary_service.py`, `funds_service.py`, `pairing_service.py`, `ota_service.py`, `receipt_storage.py`) tras la fachada `mobile_sync_service.py`.
  - Operaciones y mercado: `backup_service.py`, `updater_service.py`, `llm_client.py`, `llm_news_analyst.py`, `llm_quality_value_analyst.py`, `llm_copilot_advisor.py`, `screener_service.py`, `equity_deepdive.py`.
- **Persistencia**: SQLite local en `src/backend/data/finanzas.db` (excluida de Git), accedida mediante repositorios mixin en `src/backend/database/componentes/` (`sqlite_crud.py`, `personal_repo.py`, `market_repo.py`, `joint_repo.py`, `sqlite_db.py`).

### Frontend PC (`src/frontend/`)
- **Stack**: Streamlit 1.60+ y Altair.
- **Vistas modulares**: `src/frontend/app.py` delega en `src/frontend/views/` (incluyendo `personal_monthly_view.py`, `personal_annual_view.py`, `personal_funds_view.py`, `fixed_commitments_view.py`, `settings_view.py`, `mobile_view.py`, `backup_view.py`, `updater_view.py`, vistas IA y el paquete `src/frontend/views/joint/`).
- **Cliente HTTP**: paquete `src/frontend/api/` (`http.py`, `personal.py`, `joint.py`, `market.py`, `ai.py`, `mobile.py`, `system.py`) expuesto tras la fachada `src/frontend/api_client.py`.

### Companion Móvil (`src/mobile/`)
- **Stack unificado**: React 19 + TypeScript + Tailwind CSS v3.4 + Vite 6 (`src/mobile/vite.config.ts`).
- **Versión vigente**: **`1.11.4`** (`code: 30`) con Service Worker **`sw.js` `v34`** (sufijo de hash inyectado automáticamente por Vite al compilar), modo privacidad `👁️` (`gestor_mobile_privacy_mode`), calculadora integrada (`calculator.ts`, sin `eval`), reembolsos Bizum, edición offline (`gestor_mobile_pending_edits`), historial unificado con *swipe* (`✏️ / ⚡ Atajo / 🗑️`) y filtro `🧭 Pautas`, etiquetas `#hashtags`, detalle de huchas en 3 bloques (`FundDetailModal` con `⚙️ Ajustes` para borrado híbrido, selector jerárquico Categoría → Hucha en traspasos y `FundEvolutionChart`), Asistente de Onboarding (`OnboardingWizardModal`), gestión de `💼 Nómina y Fijos` (`FixedCommitmentsModal`), conmutador sincronizado `📌 Fijos` en Calendario/Evolución y `GuidelinesModal` (`🧭 Pautas 50/30/20` | `🧹 Cierre y Barrido` con reparto `%` libre).
- **Empaquetado dual**:
  - **PWA**: `npm run build:pwa` genera `src/mobile/dist/`, servido por FastAPI en `/mobile/` (sin edición manual de un `index.html` monolítico).
  - **APK Android**: Capacitor 7 (`npm run build` → `src/mobile/dist-apk/`), compilada en CI con `.github/workflows/build-mobile-apk.yml`.
- **Emparejamiento**: PIN criptográfico de 6 dígitos y enlace/token; `qrcodegen.py` fue eliminado definitivamente en Spec 017.

### Infraestructura, Sincronización y Stack LLM
- **Entorno y Contenedores**: Python `venv` (3.11, configurado en `pyrightconfig.json`), Docker Compose en `docker_local/` (`docker-compose.yml` + `docker-compose.extend.yml`), carpetas persistentes excluidas de Git en `sync/` (Syncthing P2P y buzón móvil), `backups/` y `logs/`.
- **Modelos LLM vigentes** (`.env.example` y servicios `src/backend/services/`):
  - **Radar Macro / Noticias**: `gemma-4-31b-it` con fallback automático a `gemma-4-26b-a4b-it` y respaldo final a `gemini-3.5-flash-lite` (`GEMINI_NEWS_MODEL`).
  - **Deep Dive, Copiloto y Comité Asesor (LangGraph)**: `gemini-3.5-flash-lite` (`GEMINI_MODEL`, `GEMINI_DEEPDIVE_MODEL`, `GEMINI_COPILOT_MODEL`, `GEMINI_COMMITTEE_MODEL`), con caché de Deep Dive de 14 días (`DEEPDIVE_CACHE_TTL_DAYS`).

---

## 2. Gobernanza y Punteros

- **Constitución**: [docs/constitution.md](docs/constitution.md) — **13 principios** innegociables (1–13).
- **Directrices Operativas**: [AGENTS.md](AGENTS.md) — **6 secciones** (Constitución, SDD fase a fase, política de pruebas acotadas, ramas/pre-commit, comandos oficiales, mantenimiento de memoria).
- **Índice de Especificaciones**: [specs/README.md](specs/README.md) y diseño detallado en `specs/`.
- **Guías de Usuario**:
  - [docs/guia_companion_movil.md](docs/guia_companion_movil.md)
  - [docs/guia_sincronizacion_syncthing.md](docs/guia_sincronizacion_syncthing.md)
  - [docs/manual_usuario_cuenta_conjunta.md](docs/manual_usuario_cuenta_conjunta.md)
- **Memoria Fría**: histórico en [CHANGELOG.md](CHANGELOG.md) y pendientes en [BACKLOG.md](BACKLOG.md).

---

## 3. Invariantes y Gotchas Críticos (NO romper)

### Gobernanza, Idioma y Entorno
- **SDD Spec-Anchored**: nada se implementa sin especificación aprobada en `specs/`; ejecución estrictamente **fase a fase** con autorización explícita tras cada fase.
- **Pruebas acotadas**: prohibido ejecutar la suite global durante el desarrollo de una fase; correr solo las pruebas de la fase/spec activa (`.\venv\Scripts\pytest -v ...`).
- **Idiomas (Principio 12)**: backend, SQLite, modelos SQLAlchemy, esquemas Pydantic, routers y endpoints 100 % en **inglés**; UI (PC y móvil), `specs/`, documentación y chat 100 % en **español**.
- **Paridad de Dependencias (Principio 11)**: toda librería usada en `src/` o instalada en `venv` debe declararse explícitamente en `requirements/backend.txt` o `requirements/frontend.txt` (prohibido confiar en dependencias transitivas).
- **Seguridad Pre-Commit y Exclusiones**: ejecutar siempre `git status -u` antes de commitear (nunca subir `.env*`, `finanzas.db*`, claves o backups); excluir `.agents/` y `.claude/` de cualquier modificación.

### Observabilidad y Formatos
- **Sin Fallos Silenciosos (Principio 10)**: prohibido silenciar excepciones con `pass` ciego; instrumentar con `logging`.
- **Logs Rotativos**: `logs/backend.log` y `logs/frontend.log` con `RotatingFileHandler` (5 MB, 3 backups), middleware de latencia HTTP y `PrivacyFilter` ofuscando secretos a `[REDACTED]`.
- **Formato de Fechas (Principio 13)**: `DD/MM/AAAA` (o `DD/MM/AAAA HH:MM:SS`) en toda la UI, selectores (`format="DD/MM/YYYY"`) y exportes CSV/Excel; **ISO 8601** (`YYYY-MM-DD` / UTC) internamente en SQLite y REST API.

### Salvaguardas Constitucionales
- **Fondo de Emergencia (Principio 8)**: mínimo 3 meses de gastos fijos esenciales antes de recomendar o permitir activos de riesgo.
  - Veto vinculante con cortocircuito condicional en Copiloto y Comité Asesor Multiagente (LangGraph).
  - Alerta visual preventiva en Fondos Personales (PC y móvil) al retirar o traspasar por debajo de 3 meses.
- **Veracidad y Doble Tesis (Principio 7)**: prohibido simular o inventar métricas financieras; los informes de análisis/comité exigen doble tesis con al menos **2 riesgos bajistas severos**.

### SSOT Contable y Reglas de Negocio
- **Objetivos 50/30/20**: calculados únicamente en backend vía `calculate_503020_targets(real_income)` sobre ingreso neto real; prohibido duplicar cálculos en Streamlit.
- **Reembolsos Vinculados / Bizums (`reimbursement_service.py`)**: toda transacción con `reimburses_transaction_id` (o `reimburses_mobile_event_id`) se excluye de `Ingresos Netos` y descuenta directamente sobre el gasto original `E` en el ciclo de `E` (`net_amount = max(0, amount - reimbursed_amount)`), exigiendo `E.is_reimbursable == True` (alternable vía `PATCH .../reimbursable` en PC y Móvil) y bloqueando con `HTTP 400` excesos, objetivos no gasto/no compartidos, borrados de `E` con reembolsos activos o impactos negativos en huchas.
- **Edición Transaccional (`PUT`) y Etiquetas `#hashtags` (`personal_repo.py`, `transaction_service.py`)**: `update_transaction()` aplica las mismas guardias `HTTP 400` (bloquea filas con `applied_strategy_id` o `joint_contribution_uuid`, integridad bidireccional con Bizums, `validate_no_negative_fund_impact` diferencial y sync diferencial de `EmergencyFund`); `normalize_tags()` y `extract_hashtags_from_description()` normalizan etiquetas (`#minúsculas`, máx. 8 por apunte / 32 chars) y limpian el concepto. Los Atajos Rápidos 1-Tap no copian `#hashtags` para evitar contaminación recurrente.
- **Huchas de Deseos y Pautas**:
  - `is_wants_reserve_subcategory()` (incluye `"Hucha de Ocio"` de fábrica) valida con `HTTP 400` que el 20 % de Deseos en `80/20` y `Bonus 80/20` vaya solo a huchas/provisiones.
  - `MONTH_END_SWEEP` es entidad independiente con reversión y restauración automática de colchón (`restore_sweep_cushion_if_needed`).
  - Las estrategias aplicadas vinculan transacciones mediante `applied_strategy_id` con reversión atómica y en cascada.
- **Fondos Personales y Guardias Anti-Negativo**:
  - `is_eligible_personal_fund_subcategory()` incluye Ahorro (excluyendo `"Aportación Cuenta Conjunta (Ahorro Futuro)"`), huchas de Deseos y huchas de Necesidades (`"Hucha de Necesidades e Imprevistos"` de fábrica + `Subcategory.is_fund`).
  - Borrado híbrido seguro (`delete_personal_fund()`, `Subcategory.is_archived`): las 7 huchas base están blindadas (`is_default_fund=True`, `HTTP 400`), exige saldo `0,00 €` y sin fijos activos; sin historial ejecuta borrado físico (`PHYSICAL`), con historial archiva (`ARCHIVED`) filtrando movimientos huérfanos en `overview.movements` y bloqueando deshacer traspasos con contraparte archivada.
  - `validate_no_negative_fund_impact()` bloquea con `HTTP 400` borrados de transacciones, reversiones de estrategia y recortes presupuestarios (`<= mes actual`) que dejen saldo negativo.
  - `"Fondo de emergencia"` mantiene sincronización híbrida bidireccional con `EmergencyFund.current_balance`.
- **Compromisos Fijos Mensuales (`fixed_commitment_service.py`, Spec 023)**:
  - Capa híbrida mensual (`FixedCommitmentTemplate` + `MonthlyFixedCommitment`) con nombre propio y `charge_day` opcional (`1..28`); toda escritura recalcula `MonthlyBudget` (`SUM` por subcategoría) pasando por `validate_no_negative_fund_impact()` y `apply_ef_budget_delta()`.
  - En `Este Ciclo` solo se ajusta o restablece el importe de fijos materializados (sin alta de puntuales huérfanos); los pagos no mensuales se modelan como reserva mensual. Bloqueo `HTTP 409` al borrar subcategorías con compromisos fijos vinculados.
- **Ciclo Real de `Presupuesto BASE`**:
  - Materialización idempotente (`BASE_DAY1`) únicamente al llegar el Día 1 real del mes; nunca altera pasado ni futuro.
  - Prioridad absoluta de presupuestos personalizados (`CUSTOM_FULL`, incluidos los `0,00 €` explícitos).
  - Compensación RF-9 validada `>= exceso` con respaldo automático sobre el tope del 30 % en `M+1` (`MonthlyTargetAdjustment`).
- **Cuenta Conjunta y Subcategorías Offline**:
  - En `calculate_monthly_contributions()`, las huchas llenas (`current_balance >= target_amount`) quedan excluidas de cuota (`0,00 €/mes`).
  - Subcategorías creadas al vuelo offline en el móvil usan IDs negativos temporales resueltos al sincronizar.

### Persistencia, OTA y Docker
- **Modo SQLite (`sqlite_db.py`)**: `SQLITE_JOURNAL_MODE` es **`DELETE` por defecto** (y `docker-compose*.yml` fija `DELETE`) para evitar corrupción WAL/SHM en bind mounts Docker sobre Windows/macOS; `WAL` es opt-in vía variable de entorno. `PRAGMA foreign_keys=ON` siempre activo.
- **Sembrado Idempotente**: `init_db_data.py` usa exclusivamente `get_or_create` por nombre/slug normalizado; **prohibido usar IDs fijos/hardcodeados**.
- **Migraciones Defensivas**: `init_db()` y `run_defensive_database_migrations()` añaden columnas e índices de forma introspectiva sin pérdida de datos.
- **Blindaje OTA (`updater_service.py`)**: `PROTECTED_PATHS` y `PROTECTED_PREFIXES` protegen `finanzas.db*`, `.env*`, `device_id.txt`, `version.json`, `backups/`, `sync/`, `.git/` y `venv/`; consulta `/branches/{branch}` en GitHub API (evitando `HTTP 429` anónimo en `/commits`); compara SHA-256 de `requirements/` (`requires_rebuild=True`).
- **Tablas Esenciales (`backup_service.py`)**: `ESSENTIAL_TABLES` valida `transactions`, `categories`, `subcategories`, `monthly_budgets`, `budget_month_initializations`, `monthly_target_adjustments`, `financial_cycle_rules`, `fixed_commitment_templates`, `monthly_fixed_commitments`, `emergency_funds`, `personal_fund_movements`, `personal_fund_configs`, `joint_accounts`, `joint_transactions` y `watchlist`.

### Seguridad Móvil y Syncthing
- **Autenticación Móvil**: `X-Mobile-Pairing-Token` obligatorio en endpoints protegidos (`/api/mobile/*`, `/upload-apk`, `/process-folder`, recibos, `/personal-funds*`).
- **Aislamiento Admin**: `/api/mobile/admin/*` restringido a loopback/red Docker interna (excluyendo Hotspot `172.20.10.0/24`) con rechazo `HTTP 403` ante cabeceras proxy (`X-Forwarded-For`, `Forwarded`, `X-Real-IP`, `Tailscale-User-*`).
- **PIN y Caché PWA**: PIN de 6 dígitos (TTL 10 min, single-use, máx. 5 intentos); `Cache-Control: no-store` en `/mobile/` y `/mobile/sw.js`; tombstones en `deleted_event_ids.json`; cola FIFO de huchas con `mobile_event_id` y aislamiento de errores `SYNC_ERROR`.
- **Syncthing (`JointSyncService`)**: `_is_sync_file` ignora `.gitkeep`, ocultos y `.tmp`; veto de borrado de subcategorías con transacciones vinculadas y resurrección automática en deltas concurrentes.

### Testing y UI Streamlit
- **Aislamiento de Tests**: `BASE_SYNC_DIR` aislado con `tempdir` en `tests/conftest.py`; `block_unmocked_network` en unitarios frontend; `TestClient` en `tests/integration/` requiere permisos de red local.
- **Streamlit 1.60+**: usar `width='stretch'` o `width='content'` (prohibido `use_container_width`), `st.form(..., clear_on_submit=True)` para formularios limpiables y evitar sobrescribir `st.session_state` de widgets ya instanciados.

---

## 4. Mapa de Especificaciones

| Spec | Alcance | Estado | Notas clave |
| :--- | :--- | :--- | :--- |
| **000** | Cimientos, Safety Guard y API base | Completada | Desacoplamiento SSOT + entidad dinámica `EmergencyFund`. |
| **001** | Radar Macroeconómico y Noticias | Completada | `yfinance`, BCE SDMX, RSS, `MarketCache` 24 h, Gemma 4 + fallback Gemini. |
| **002** | Screener Fundamental Modular | Completada | IBEX 35, EuroStoxx 50, S&P 500 Top 50, ETFs UCITS + tickers propios. |
| **003** | Análisis Fundamental Deep Dive | Completada | Piotroski F-Score (0–9/0–7), FCF 4 años, `Watchlist`, caché 14 días. |
| **004** | Copiloto Patrimonial | Completada | Function Calling bajo demanda, sesiones SQLite, veto 3 meses y doble tesis. |
| **005** | Orquestación Multiagente LangGraph | Completada | `MainInvestmentOrchestrator` (`StateGraph`), cortocircuito Principio 8. |
| **006** | Historial y Borrado de Transacciones | Completada | Visor mensual + `DELETE /transactions/{id}` con reversión `EmergencyFund`. |
| **007** | Sistema de Logs Rotativos | Completada | `logs/backend.log` y `logs/frontend.log`, 5 MB, 3 backups y `PrivacyFilter`. |
| **008** | Pautas Deterministas (Fases 1–10) | Completada | Estrategias 50/30/20, `MONTH_END_SWEEP`, `is_wants_reserve_subcategory` y `HTTP 400`. |
| **009** | Profiling de Latencia APIs Externas | Completada | Búfer circular RAM 1.000 llamadas, percentiles y `/metrics/latency`. |
| **010** | Cuenta Conjunta y Sync Syncthing (Fases 1–7.6) | Completada | Multiperfil dual PC/Mac, huchas, *settlement*, traspasos, buscador y Excel. |
| **011** | Copias de Seguridad (Backup & Restore) | Completada | `sqlite3.backup()`, `PRAGMA integrity_check`, SHA-256, `safety_prerestore` y rollback. |
| **012** | Actualizador OTA en 1 Clic | Completada | Tarball GitHub (`/branches`), anti-Tar-Slip, `_update_lock`, migraciones y rollback. |
| **013** | Reestructuración UX/UI PC | Completada | Sidebar en 3 módulos, visibilidad condicional y navegación mensual 1-clic. |
| **014** | Optimización de Rendimiento | Completada | Keep-Alive pool, índices B-Tree, `@st.cache_data` TTL, lazy load y `joinedload`. |
| **015** | Subcategorías Personalizadas (Fases 1–5) | Completada | CRUD protegido (`HTTP 409`), sembrado idempotente OTA y tolerancia P2P. |
| **016** | Companion Móvil PWA/APK (Fases 1–24) | Completada | Fusionada en `develop` (Tailscale HTTPS, Huchas FIFO, selector jerárquico v1.5.1 y `Mi Mes` analítico v1.5.2 / `sw.js` `v19`). |
| **017** | Unificación SSOT y Modularización (Fases 1–6) | Completada | Eliminación de duplicados PC/Backend/Móvil, mixins y desacoplamiento de vistas. |
| **018** | Estado Fondos / Huchas y Ciclo `BASE` | Completada | Fusionada en `develop` (`aa1d4c1`) y rama `feat/spec-018-estado-fondos-huchas` eliminada. |
| **019** | Ciclo Financiero Configurable (Nómina) | Completada | Fusionada en `develop` y rama efímera eliminada; QA aislado 100 % PASS (`51.156` días, 61/61 pytest, `/browser` PC + Móvil `v1.6.0` / `sw.js` `v20`). |
| **020** | Paquete A1: Privacidad, Calc. y Reembolsos | Completada | Fusionada en `develop` y rama efímera eliminada (Privacidad `👁️`, calculadora teclado, reembolsos Bizum netos con bloqueo `HTTP 400`, toggle `🤝` en PC/Móvil y purga caché `v1.7.0` / `sw.js` `v22`). |
| **021** | Paquete A2: Edición, Historial y `#hashtags` | Completada | Fusionada en `develop` y rama efímera eliminada (`PUT` con guardias SSOT, popover `✏️` alineado y filtro `#tag` en PC, `Historial` unificado agrupado con *swipe* `✏️/⚡/🗑️`, cola offline `PENDING_EDITS` y resumen de evento `#` en `v1.8.0` / `sw.js` `v23`). |
| **022** | Paquete A3: Vista Detalle de Huchas Móvil | Completada | Fusionada en `develop` y rama efímera eliminada (`ledger_events` + `app_start_date` SSOT, tarjetas limpias, `FundDetailModal` con `+ Aportar` 50/30/20 + micro-celebración `100 %`, `Evolución` por tramos fijos `1S/1M/3M/6M/1A/Todo`, `Desglose` e historial exclusivo en `v1.9.1` / `sw.js` `v25`). |
| **023** | Paquete A7: Onboarding y Nómina / Gastos Fijos | Completada | Fusionada en `develop` y rama efímera eliminada (`FixedCommitmentTemplate`/`MonthlyFixedCommitment` sincronizados con `MonthlyBudget`, Asistente 4 pasos PC/Móvil, pestaña `💼 Nómina y Fijos`, conmutador `📌 Fijos` en Calendario/Evolución y PWA `v1.10.3` / `sw.js` `v29`). |
| **024** | Paquete A4: Pautas y Barrido de Cierre en Móvil | Completada | Fusionada en `develop` y rama efímera eliminada (SSOT `/api/mobile/guidelines*`, `GuidelinesModal` `Pautas 50/30/20` primero + `Cierre y Barrido` `CUSTOM_SPLIT` con aviso previo, `Hucha de Necesidades e Imprevistos`, `➕ Nueva Hucha` en 3 bloques, borrado híbrido `is_archived`, traspasos Categoría → Hucha y PWA `v1.11.4` / `sw.js` `v34`). |

---

## 5. Foco Actual y Próximos Pasos Activos

1. **Siguiente spec (`Paquete A5` — Economía del Hogar y Huchas Conjuntas en Móvil)**: Switch `[👤 Personal | 👥 Hogar]`, liquidación (*quién debe a quién*), Huchas Compartidas y paginación en `GET /joint/transactions/search`, seguida de Paquetes **M1/M2** y Paquete **A6** (App Móvil Autónoma Simple sin IA).
2. **Mantenimiento**: consolidar `develop` → `main` tras validación real en uso diario de las nuevas entregas.

---

## 6. Regla de Mantenimiento de `MEMORY.md`

- Este fichero almacena **estado mutable vigente**, NO un log histórico, y debe mantenerse entre **150 y 250 líneas**.
- Al iniciar o cerrar una spec/fase: **sobrescribe** su estado en §4 (1 sola línea por spec) y añade en §3 **únicamente invariantes o gotchas nuevos**.
- Todo registro cronológico de fases/decisiones debe ir a [CHANGELOG.md](CHANGELOG.md), y toda idea nueva o deuda técnica pendiente a [BACKLOG.md](BACKLOG.md).
