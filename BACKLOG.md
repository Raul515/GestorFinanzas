# BACKLOG.md — Mejoras Pendientes y Deuda Técnica Priorizada

Listado vivo de evoluciones y deuda técnica **pendiente de implementar** (las decisiones ya ejecutadas residen en [CHANGELOG.md](CHANGELOG.md) y el estado actual en [MEMORY.md](MEMORY.md)).

> Nota: Los gastos fijos recurrentes (alquiler, suscripciones, suministros) ya se gestionan mediante el **Presupuesto BASE** (Spec 018), por lo que quedan cubiertos sin necesidad de un módulo separado de radar de suscripciones.

---

## Organización por Paquetes de Implementación

Orden sugerido de ejecución agrupando ítems de la **misma prioridad** y dominio para entregas coherentes y verificables:

| Paquete | Prioridad | Ítems incluidos | Objetivo / Valor conjunto |
| :--- | :--- | :--- | :--- |
| **A1 — Privacidad, Calculadora y Reembolsos Netos** | 🔴 Alta | `#1`, `#2`, `#3` | Cubre el caso real completo de pagos compartidos con amigos: modo privacidad `👁️`, división con `÷2` / suma en teclado y compensación de Bizums para mostrar el gasto neto real en el 50/30/20. |
| **A2 — Edición Completa, Historial Agrupado y Etiquetas** | 🔴 Alta | `#4`, `#5` | Transforma `Historial` y `Buscar` con edición de movimientos (*swipe* Editar/Duplicar/Borrar + `PUT` offline) y etiquetas libres (`#viaje-roma`, `#navidad`). |
| **A3 — Barrido y Pautas Deterministas desde el Móvil** | 🔴 Alta | `#6` | Permite revisar pautas recomendadas y ejecutar/deshacer el barrido de cierre de ciclo (`<= 5 días` antes de la nómina) en `Mi Mes` sin encender el PC. |
| **A4 — Economía del Hogar y Huchas Conjuntas en Móvil** | 🔴 Alta | `#7` | Switch `[👤 Personal \| 👥 Hogar]` con pagador, tarjeta de liquidación (*quién debe a quién*) y gestión de Huchas Compartidas (`Spec 010 + Spec 016`). |
| **A5 — App Móvil Autónoma Simple (Sin IA)** | 🔴 Alta | `#8` | Persistencia local completa en dispositivo para operar presupuesto, huchas y 50/30/20 sin depender del PC/Docker (excluyendo módulos de análisis e IA). |
| **M1 — Pulido UX Móvil y Comparativa 6 Ciclos** | 🟡 Media | `#9`, `#10`, `#14` | Botón `+ Aportar` y micro-celebración en `Huchas`, *Pull-to-Refresh* / *Skeletons* / conmutador de calendario y barras apiladas de últimos 6 ciclos. |
| **M2 — IA en Streaming, Newsletters y Rendimiento PC** | 🟡 Media | `#11`, `#12`, `#13` | Streaming SSE en Copiloto/Comité, conector MCP Gmail (`gmail.readonly`), paginación en buscador conjunto y downsampling en Altair. |

---

## Prioridad Alta

1. **Modo Privacidad en 1 Toque en App Móvil (`👁️` Ocultar Importes)** *(Frontend/UX — #1 más prioritaria)*:
   - Botón discreto `👁️ / 🙈` en la cabecera de la app móvil que enmascara todos los importes (`•••• €`) en toda la interfaz (`Captura`, `Buscar`, `Huchas`, `Historial`, `Mi Mes` y modales), persistido en `localStorage`, para registrar gastos en público o mostrar la app sin exponer sueldo ni saldos.
2. **Gastos Divididos y Compensación de Reembolsos (Bizums sin distorsionar el 50/30/20)** *(Backend + PC + Móvil)*:
   - Permite marcar un gasto adelantado (ej. cena de `90 €` entre 3 amigos) y vincularle los reembolsos recibidos por Bizum (`60 €`), computando únicamente el **gasto neto real (`30 €`)** en Deseos/Necesidades sin inflar artificialmente los ingresos ni los porcentajes 50/30/20.
3. **Teclado Numérico con Calculadora Integrada (`+`, `-`, `÷2`, `=`) en App Móvil** *(Frontend/UX)*:
   - Micro-barra de operadores encima de `NumericKeypad.tsx` con evaluación en vivo (ej. `47,80 ÷ 2 = 23,90 €` o `12,40 + 3,50 = 15,90 €`) para dividir cuentas o sumar tickets sin salir de la pantalla de captura.
4. **Edición de Movimientos + *Swipe-to-Action* + Historial Agrupado por Día (`F3 + B3` — Frontend + Backend juntos)**:
   - **Qué cambia en la experiencia diaria (Frontend `F3`)**:
     - Hoy, si te equivocas en el importe, fecha, concepto o subcategoría de un gasto ya guardado en el móvil, tienes que borrarlo y volver a introducirlo desde cero.
     - La lista de `Historial` pasa a **agruparse visualmente por día** (`Hoy · -34,50 €`, `Ayer · -18,20 €`, `24/12/2026 · -48,50 €`) con subtítulo de gasto neto diario y **chips rápidos de filtro** (`Solo con ticket 📷`, `Solo ingresos`, `Por bloque`, `Este ciclo`).
     - En cada fila, **deslizar hacia un lado (*swipe-to-action*)** o tocar la tarjeta ofrece 3 acciones inmediatas sin cambiar de pestaña: **Editar** (abre un *bottom sheet* prellenado con los datos actuales), **Duplicar** (precarga el gasto en `Captura` para repetir una compra idéntica) y **Borrar** (con confirmación).
   - **Qué requiere en Backend y Offline (`B3`)**:
     - Nuevo endpoint autenticado `PUT /api/mobile/transactions/{id_o_event_id}` para editar transacciones ya sincronizadas, ejecutando todas las guardias SSOT (recalcula `EmergencyFund` si cambia importe/subcategoría y aplica `validate_no_negative_fund_impact()` devolviendo `HTTP 400` si dejaría una hucha en negativo), más cola offline de ediciones cuando no hay conexión.
5. **Etiquetas / Hashtags Libres (`#viaje-roma`, `#navidad`, `#coche`) en Captura y Buscador** *(Frontend + Backend)*:
   - Campo opcional de etiquetas en transacciones (PC y móvil) y filtro cruzado en `Buscar` para saber cuánto costó un evento completo que abarca varias subcategorías (restaurantes + transporte + hotel + ocio) sin crear subcategorías temporales.
6. **Pautas Deterministas y Barrido de Cierre de Ciclo desde el Móvil (`Spec 008 + Spec 019`)** *(Backend + Móvil)*:
   - Durante la ventana de cierre del ciclo financiero (`<= 5 días` antes de la nómina), mostrar en `Mi Mes` la tarjeta de **Pauta / Barrido recomendado** y permitir ejecutar o deshacer el barrido del remanente `Sin Asignar` hacia tus huchas directamente desde el móvil usando el motor SSOT backend.
7. **Huchas Conjuntas y Gastos del Hogar en Móvil (`Spec 010 + Spec 016`)** *(Backend + Móvil)*:
   - Selector táctil `[👤 Personal | 👥 Hogar]` en captura rápida móvil con elección de pagador (`[Pagué Yo]` / `[Pagó Mi Pareja]` / `[Cuenta Común]`), imputando a `joint_transactions` y mostrando liquidación (*quién debe a quién*).
   - Visualización de saldo y meta de las huchas de amortización compartidas (`JointSinkingFund`) con aportaciones o traspasos rápidos desde el móvil.
8. **App Móvil Autónoma / Independiente del PC (Versión Simple sin Módulos de IA)** *(Arquitectura Móvil)*:
   - Persistencia local completa en el dispositivo (SQLite embebido en Capacitor o IndexedDB estructurado) para operar catálogo, presupuestos, histórico completo, Fondo de Emergencia, huchas y cálculo 50/30/20 de forma 100 % autónoma sin tener el PC/Docker encendido.
   - **Alcance simplificado**: enfocada únicamente en gestión financiera diaria y huchas, **sin** incluir los módulos de análisis de inversión ni IA (Radar Macro, Screener, Deep Dive, Copiloto ni Comité LangGraph). Copias/exportación directa y sincronización opcional con PC cuando esté disponible.

---

## Prioridad Media

9. **Botón Directo `+ Aportar` y Micro-Celebración de Metas en `Huchas` Móvil** *(Frontend/UX)*:
   - Acción directa `+ Aportar` en cada tarjeta de `PersonalFundsView.tsx` (generando el apunte de aportación sin tener que volver a `Captura`) y detalle visual celebratorio al alcanzar el `100 %` de una meta.
10. **Pulido Nativo de Interacción Móvil (*Pull-to-Refresh*, *Skeleton Loaders* y Conmutador de Calendario)** *(Frontend/UX)*:
    - Deslizar hacia abajo para recargar en `Mi Mes` y `Huchas`, esqueletos de carga suaves al cambiar de ciclo y opción en ajustes móviles para alternar en el Calendario Global entre puntos por bloque y puntos simples (`🔴 Gasto` / `🟢 Ingreso`).
11. **Streaming de Respuestas de IA (`SSE` + `st.write_stream`) y Acceso Compacto al Copiloto en Móvil** *(Backend + PC/Móvil)*:
    - Sustituir el modo por lotes en endpoints agénticos (`/copilot`, `/committee`) por `Server-Sent Events` consumidos con `st.write_stream()` en Streamlit para reducir el *Time-to-First-Token* (`< 500 ms`), y habilitar opcionalmente consultas rápidas desde móvil cuando el PC esté encendido.
12. **Conector MCP / Gmail para Newsletters Financieras** *(Backend)*:
    - Conector de solo lectura (`gmail.readonly`) filtrado estrictamente por remitente o etiqueta (ej. `newsletter-inversion`) manteniendo aislamiento absoluto de correos personales (Principio 9).
    - Síntesis ejecutiva (~3 min de lectura) y traducción automática de pautas cuantitativas (Yield, Payout, crecimiento de dividendos) a presets del Screener o candidatos de Watchlist.
13. **Paginación en Buscador Conjunto y Downsampling Altair** *(Backend + PC)*:
    - Añadir `limit` y `offset` en `GET /joint/transactions/search` (actualmente retorna el listado completo sin paginar) y pre-agregación en Python para series largas en Altair.
14. **Comparativa Multi-Ciclo (Últimos 6 Meses) y Tarjeta "Resumen de Cierre de Ciclo" en Móvil** *(Frontend/UX — última de Prioridad Media)*:
    - Gráfico SVG de barras apiladas de los últimos 6 ciclos (`50/30/20 + Ahorro real`) en `Mi Mes` y tarjeta resumen al cerrar cada ciclo (`% ahorrado vs ciclo anterior`, comercio top y día récord).

---

## Prioridad Baja / Largo Plazo

15. **"Seguro para Gastar Hoy" (*Safe-to-Spend*) y Marca de Ritmo (*Pacing*) en Barras 50/30/20** *(Frontend/UX)*:
    - Píldora opcional en `Mi Mes` con el margen diario disponible en Deseos hasta fin de ciclo y marca vertical sutil en las barras 50/30/20 indicando el `%` de días transcurridos del ciclo.
16. **OCR Inteligente de Tickets con IA (Foto → Autorrelleno de Captura)** *(Backend + Móvil)*:
    - Endpoint opcional bajo demanda `POST /api/mobile/receipts/parse` (reutilizando `GEMINI_API_KEY`, enviando solo la imagen del ticket según Principio 9) para extraer importe, comercio, fecha y sugerir subcategoría automáticamente.
17. **Autocompletado Inteligente Comercio → Subcategoría** *(Backend + Móvil)*:
    - Mapa determinista `{comercio → subcategoría más frecuente}` en `/api/mobile/catalog` (0 tokens IA) para preseleccionar subcategoría al pulsar un comercio sugerido.
18. **Widgets de Pantalla de Inicio (APK Android) y Recordatorios Locales** *(Móvil APK)*:
    - Widget Android con resumen rápido y botón `+ Gasto`, más recordatorio local opcional (ej. aviso al abrirse la ventana de barrido de fin de ciclo).
19. **Gamificación Sutil en Móvil (Días Sin Gasto de Deseos y Racha de Ciclos)** *(Frontend/UX)*:
    - Indicador discreto de días sin gasto en Deseos dentro del ciclo y racha de ciclos cumpliendo `>= 20 %` de ahorro.
20. **Mejoras Futuras de Copias de Seguridad (Post-Spec 011)** *(verificado contra `backup_service.py` y `routers/backup.py`)*:
    - *Descarga directa desde catálogo*: endpoint `GET /backup/download/local/{filename}` y acción por fila para descargar instantáneas históricas sin generar una copia nueva.
    - *Rotación de snapshots `safety_prerestore_*.db`*: archivar snapshots anteriores al encadenar restauraciones consecutivas sin rollback intermedio.
    - *Sanitización de `custom_name` en Windows*: filtrar caracteres inválidos (`:`, `*`, `?`, `"`, `<`, `>`, `|`) para evitar `OSError` (`WinError 123`).
    - *Reset de estado UI tras restauración*: limpiar `st.session_state` del cargador de archivos y confirmación tras restaurar.
    - *Ampliación de `ESSENTIAL_TABLES`*: añadir `applied_guideline_strategies`, `joint_sinking_funds`, `joint_monthly_contributions` y `joint_sinking_fund_transfers` (nota: `joint_accounts`, `joint_transactions` y `financial_cycle_rules` ya están incluidas).
    - *Gradación `DEGRADED` en salud*: devolver estado `DEGRADED` si `PRAGMA integrity_check` pasa pero faltan tablas esenciales (hoy solo retorna `DEGRADED` cuando falta el fichero `.db`).
    - *Visor de Instantáneas en Modo Solo Lectura*: inspección temporal de copias históricas sin sobrescribir `finanzas.db`.
    - *Compresión, cifrado y nube*: copias `.db.gz`/`.zip`, cifrado AES-256-GCM/SQLCipher, sincronización WebDAV/Nextcloud/S3/Drive y alertas si transcurren > 30 días sin backup.
21. **Modernización de UI PC**:
    - Paso 1: refinamiento visual en Streamlit con CSS/componentes personalizados.
    - Paso 2: frontend desacoplado moderno (React / Next.js / Vue / Tauri) consumiendo la API FastAPI actual.
22. **Caché Compartida de Análisis Fundamental (`Deep Dive`)**:
    - Compartir informes cualitativos/cuantitativos cacheados (TTL 14 días) entre instancias/usuarios amigos para ahorrar cuota de Google GenAI.
23. **Tailscale Sidecar Opcional en Docker**:
    - Contenedor opcional `tailscale/tailscale` + `TS_AUTHKEY` bajo perfil Compose para evitar instalar Tailscale en el SO del host *(el soporte HTTPS vía `MOBILE_PUBLIC_URL` + `tailscale serve` en host ya está implementado)*.
24. **Captura Rápida por Voz / Lenguaje Natural (`🎙️ "14,50 en Mercadona"`)** *(Frontend/UX — última de Prioridad Baja)*:
    - Web Speech API nativa + parser determinista para rellenar importe, concepto y fecha hablando.
