# BACKLOG.md — Mejoras Pendientes y Deuda Técnica Priorizada

Listado vivo de evoluciones y deuda técnica **pendiente de implementar** (las decisiones ya ejecutadas residen en [CHANGELOG.md](CHANGELOG.md) y el estado actual en [MEMORY.md](MEMORY.md)).

---

## Prioridad Alta

1. **Huchas Conjuntas y Gastos del Hogar en Móvil (`Spec 010 + Spec 016`)**:
   - Selector táctil `[👤 Personal | 👥 Hogar]` en captura rápida móvil con elección de pagador (`[Pagué Yo]` / `[Pagó Mi Pareja]`), imputando a `joint_transactions` y liquidaciones automáticas.
   - Visualización de saldo y meta de las huchas de amortización compartidas (`JointSinkingFund`) con aportaciones o traspasos rápidos desde el móvil.
2. **App Móvil Autónoma / Independiente del PC**:
   - Evaluar e implementar persistencia local completa en el dispositivo (SQLite embebido en Capacitor o IndexedDB estructurado) para operar catálogo, presupuestos, histórico completo, Fondo de Emergencia y cálculo 50/30/20 de forma 100 % autónoma sin tener el PC/Docker encendido.
   - Copias/exportación directa desde el móvil y sincronización opcional (con PC o entre dispositivos vía P2P/nube privada/NAS).

---

## Prioridad Media

3. **Streaming de Respuestas de IA (`SSE` + `st.write_stream`)**:
   - Sustituir el modo por lotes en endpoints agénticos (`/copilot`, `/committee`) por `Server-Sent Events` consumidos con `st.write_stream()` en Streamlit para reducir el *Time-to-First-Token* (< 500 ms).
4. **Conector MCP / Gmail para Newsletters Financieras**:
   - Conector de solo lectura (`gmail.readonly`) filtrado estrictamente por remitente o etiqueta (ej. `newsletter-inversion`) manteniendo aislamiento absoluto de correos personales (Principio 9).
   - Síntesis ejecutiva (~3 min de lectura) y traducción automática de pautas cuantitativas (Yield, Payout, crecimiento de dividendos) a presets del Screener o candidatos de Watchlist.
5. **Paginación en Buscador Conjunto y Downsampling Altair**:
   - Añadir `limit` y `offset` en `GET /joint/transactions/search` (actualmente retorna el listado completo sin paginar) y pre-agregación en Python para series largas en Altair.

---

## Prioridad Baja / Largo Plazo

6. **Mejoras Futuras de Copias de Seguridad (Post-Spec 011)** *(verificado contra `backup_service.py` y `routers/backup.py`)*:
   - *Descarga directa desde catálogo*: endpoint `GET /backup/download/local/{filename}` y acción por fila para descargar instantáneas históricas sin generar una copia nueva.
   - *Rotación de snapshots `safety_prerestore_*.db`*: archivar snapshots anteriores al encadenar restauraciones consecutivas sin rollback intermedio.
   - *Sanitización de `custom_name` en Windows*: filtrar caracteres inválidos (`:`, `*`, `?`, `"`, `<`, `>`, `|`) para evitar `OSError` (`WinError 123`).
   - *Reset de estado UI tras restauración*: limpiar `st.session_state` del cargador de archivos y confirmación tras restaurar.
   - *Ampliación de `ESSENTIAL_TABLES`*: añadir `applied_guideline_strategies`, `joint_sinking_funds`, `joint_monthly_contributions` y `joint_sinking_fund_transfers` (nota: `joint_accounts` y `joint_transactions` ya están incluidas).
   - *Gradación `DEGRADED` en salud*: devolver estado `DEGRADED` si `PRAGMA integrity_check` pasa pero faltan tablas esenciales (hoy solo retorna `DEGRADED` cuando falta el fichero `.db`).
   - *Visor de Instantáneas en Modo Solo Lectura*: inspección temporal de copias históricas sin sobrescribir `finanzas.db`.
   - *Compresión, cifrado y nube*: copias `.db.gz`/`.zip`, cifrado AES-256-GCM/SQLCipher, sincronización WebDAV/Nextcloud/S3/Drive y alertas si transcurren > 30 días sin backup.
7. **Modernización de UI PC**:
   - Paso 1: refinamiento visual en Streamlit con CSS/componentes personalizados.
   - Paso 2: frontend desacoplado moderno (React / Next.js / Vue / Tauri) consumiendo la API FastAPI actual.
8. **Caché Compartida de Análisis Fundamental (`Deep Dive`)**:
   - Compartir informes cualitativos/cuantitativos cacheados (TTL 14 días) entre instancias/usuarios amigos para ahorrar cuota de Google GenAI.
9. **Tailscale Sidecar Opcional en Docker**:
    - Contenedor opcional `tailscale/tailscale` + `TS_AUTHKEY` bajo perfil Compose para evitar instalar Tailscale en el SO del host *(el soporte HTTPS vía `MOBILE_PUBLIC_URL` + `tailscale serve` en host ya está implementado)*.
