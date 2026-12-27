# BACKLOG.md — Mejoras Pendientes y Deuda Técnica Priorizada

Listado vivo de evoluciones y deuda técnica **pendiente de implementar** (las decisiones ya ejecutadas residen en [CHANGELOG.md](CHANGELOG.md) y el estado actual en [MEMORY.md](MEMORY.md)).

> Nota: Los gastos fijos recurrentes (alquiler, suscripciones, suministros) ya se gestionan mediante el **Presupuesto BASE** (Spec 018), por lo que quedan cubiertos sin necesidad de un módulo separado de radar de suscripciones.

---

## Organización por Paquetes de Implementación

Orden sugerido de ejecución agrupando ítems de la **misma prioridad** y dominio para entregas coherentes y verificables:

| Paquete | Prioridad | Ítems incluidos | Objetivo / Valor conjunto |
| :--- | :--- | :--- | :--- |
| **A1 — Privacidad, Calculadora y Reembolsos Netos** | ✅ Completado | *Spec 020* | Implementado en Spec 020 (`v1.7.0`): modo privacidad `👁️`, calculadora integrada (`+, -, ÷, ÷2, =`) y compensación neta de reembolsos Bizum en PC y Móvil. |
| **A2 — Edición Completa, Historial Agrupado y Etiquetas** | ✅ Completado | *Spec 021* | Implementado en Spec 021 (`v1.8.0`): edición `PUT` con guardias SSOT y cola offline, `Historial` unificado agrupado con *swipe* (`✏️ / ⚡ Atajo / 🗑️`) y etiquetas `#hashtags` con resumen neto de evento. |
| **A3 — Vista Detalle de Huchas Móvil (`+ Aportar`, Evolución y Desglose)** | 🔴 Alta | `#1` | Al pulsar cualquier hucha abre vista multi-pantalla estilo Donut (`Acciones: + Aportar / Retirar / Traspasar / Meta` ↔ `Evolución SVG con línea de meta` ↔ `Desglose y movimientos de esa hucha`) + micro-celebración al `100 %`. |
| **A4 — Barrido y Pautas Deterministas desde el Móvil** | 🔴 Alta | `#2` | Permite revisar pautas recomendadas y ejecutar/deshacer el barrido de cierre de ciclo (`<= 5 días` antes de la nómina) en `Mi Mes` sin encender el PC. |
| **A5 — Economía del Hogar y Huchas Conjuntas en Móvil** | 🔴 Alta | `#3` | Switch `[👤 Personal \| 👥 Hogar]` con pagador, tarjeta de liquidación (*quién debe a quién*) y gestión de Huchas Compartidas (`Spec 010 + Spec 016`). |
| **A6 — App Móvil Autónoma Simple (Sin IA)** | 🔴 Alta | `#4` | Persistencia local completa en dispositivo para operar presupuesto, huchas y 50/30/20 sin depender del PC/Docker (excluyendo módulos de análisis e IA). |
| **M1 — Pulido UX Móvil y Comparativa 6 Ciclos** | 🟡 Media | `#5`, `#9` | *Pull-to-Refresh* / *Skeletons* / conmutador de calendario y barras apiladas de últimos 6 ciclos con resumen de cierre. |
| **M2 — IA en Streaming, Newsletters y Rendimiento PC** | 🟡 Media | `#6`, `#7`, `#8` | Streaming SSE en Copiloto/Comité, conector MCP Gmail (`gmail.readonly`), paginación en buscador conjunto y downsampling en Altair. |

---

## Prioridad Alta

1. **Vista de Detalle de Huchas Móvil (Acciones `+ Aportar` / `Retirar` / `Meta`, Gráfico de Evolución y Desglose + Micro-Celebración)** *(Frontend/UX + Backend ligero — Siguiente en orden)*:
   - **Tarjetas principales limpias**: al tocar cualquier fondo/hucha en `PersonalFundsView.tsx`, abre una vista de detalle multi-pantalla con *swipe* coherente con la vista de detalle del Donut en `Mi Mes` (sin calendario):
     1. **Acciones** *(en el lugar del calendario)*: operar directamente sobre esa hucha con **`+ Aportar`** (crea la transacción de aportación sin volver a `Captura`), **`💸 Retirar`**, **`🔄 Traspasar`** y **`🎯 Meta`** (con micro-celebración visual al alcanzar el `100 %` de la meta).
     2. **Evolución**: gráfico lineal interactivo SVG con la progresión temporal del saldo acumulado de la hucha (y línea horizontal punteada marcando la meta configurada si existe).
     3. **Desglose**: composición transparente del saldo (`Presupuestado + Aportaciones + Ajustes + Traspasos In - Retiradas - Traspasos Out`), métricas clave (ritmo mensual medio, meses estimados hasta la meta) e historial filtrado exclusivo de esa hucha.
2. **Pautas Deterministas y Barrido de Cierre de Ciclo desde el Móvil (`Spec 008 + Spec 019`)** *(Backend + Móvil)*:
   - Durante la ventana de cierre del ciclo financiero (`<= 5 días` antes de la nómina), mostrar en `Mi Mes` la tarjeta de **Pauta / Barrido recomendado** y permitir ejecutar o deshacer el barrido del remanente `Sin Asignar` hacia tus huchas directamente desde el móvil usando el motor SSOT backend.
3. **Huchas Conjuntas y Gastos del Hogar en Móvil (`Spec 010 + Spec 016`)** *(Backend + Móvil)*:
   - Selector táctil `[👤 Personal | 👥 Hogar]` en captura rápida móvil con elección de pagador (`[Pagué Yo]` / `[Pagó Mi Pareja]` / `[Cuenta Común]`), imputando a `joint_transactions` y mostrando liquidación (*quién debe a quién*).
   - Visualización de saldo y meta de las huchas de amortización compartidas (`JointSinkingFund`) con aportaciones o traspasos rápidos desde el móvil.
4. **App Móvil Autónoma / Independiente del PC (Versión Simple sin Módulos de IA)** *(Arquitectura Móvil)*:
   - Persistencia local completa en el dispositivo (SQLite embebido en Capacitor o IndexedDB estructurado) para operar catálogo, presupuestos, histórico completo, Fondo de Emergencia, huchas y cálculo 50/30/20 de forma 100 % autónoma sin tener el PC/Docker encendido.
   - **Alcance simplificado**: enfocada únicamente en gestión financiera diaria y huchas, **sin** incluir los módulos de análisis de inversión ni IA (Radar Macro, Screener, Deep Dive, Copiloto ni Comité LangGraph). Copias/exportación directa y sincronización opcional con PC cuando esté disponible.

---

## Prioridad Media

5. **Pulido Nativo de Interacción Móvil (*Pull-to-Refresh*, *Skeleton Loaders* y Conmutador de Calendario)** *(Frontend/UX)*:
   - Deslizar hacia abajo para recargar en `Mi Mes` y `Huchas`, esqueletos de carga suaves al cambiar de ciclo y opción en ajustes móviles para alternar en el Calendario Global entre puntos por bloque y puntos simples (`🔴 Gasto` / `🟢 Ingreso`).
6. **Streaming de Respuestas de IA (`SSE` + `st.write_stream`) y Acceso Compacto al Copiloto en Móvil** *(Backend + PC/Móvil)*:
   - Sustituir el modo por lotes en endpoints agénticos (`/copilot`, `/committee`) por `Server-Sent Events` consumidos con `st.write_stream()` en Streamlit para reducir el *Time-to-First-Token* (`< 500 ms`), y habilitar opcionalmente consultas rápidas desde móvil cuando el PC esté encendido.
7. **Conector MCP / Gmail para Newsletters Financieras** *(Backend)*:
   - Conector de solo lectura (`gmail.readonly`) filtrado estrictamente por remitente o etiqueta (ej. `newsletter-inversion`) manteniendo aislamiento absoluto de correos personales (Principio 9).
   - Síntesis ejecutiva (~3 min de lectura) y traducción automática de pautas cuantitativas (Yield, Payout, crecimiento de dividendos) a presets del Screener o candidatos de Watchlist.
8. **Paginación en Buscador Conjunto y Downsampling Altair** *(Backend + PC)*:
   - Añadir `limit` y `offset` en `GET /joint/transactions/search` (actualmente retorna el listado completo sin paginar) y pre-agregación en Python para series largas en Altair.
9. **Comparativa Multi-Ciclo (Últimos 6 Meses) y Tarjeta "Resumen de Cierre de Ciclo" en Móvil** *(Frontend/UX — última de Prioridad Media)*:
   - Gráfico SVG de barras apiladas de los últimos 6 ciclos (`50/30/20 + Ahorro real`) en `Mi Mes` y tarjeta resumen al cerrar cada ciclo (`% ahorrado vs ciclo anterior`, comercio top y día récord).

---

## Prioridad Baja / Largo Plazo

10. **"Seguro para Gastar Hoy" (*Safe-to-Spend*) y Marca de Ritmo (*Pacing*) en Barras 50/30/20** *(Frontend/UX)*:
    - Píldora opcional en `Mi Mes` con el margen diario disponible en Deseos hasta fin de ciclo y marca vertical sutil en las barras 50/30/20 indicando el `%` de días transcurridos del ciclo.
11. **OCR Inteligente de Tickets con IA (Foto → Autorrelleno de Captura)** *(Backend + Móvil)*:
    - Endpoint opcional bajo demanda `POST /api/mobile/receipts/parse` (reutilizando `GEMINI_API_KEY`, enviando solo la imagen del ticket según Principio 9) para extraer importe, comercio, fecha y sugerir subcategoría automáticamente.
12. **Autocompletado Inteligente Comercio → Subcategoría** *(Backend + Móvil)*:
    - Mapa determinista `{comercio → subcategoría más frecuente}` en `/api/mobile/catalog` (0 tokens IA) para preseleccionar subcategoría al pulsar un comercio sugerido.
13. **Widgets de Pantalla de Inicio (APK Android) y Recordatorios Locales** *(Móvil APK)*:
    - Widget Android con resumen rápido y botón `+ Gasto`, más recordatorio local opcional (ej. aviso al abrirse la ventana de barrido de fin de ciclo).
14. **Gamificación Sutil en Móvil (Días Sin Gasto de Deseos y Racha de Ciclos)** *(Frontend/UX)*:
    - Indicador discreto de días sin gasto en Deseos dentro del ciclo y racha de ciclos cumpliendo `>= 20 %` de ahorro.
15. **Mejoras Futuras de Copias de Seguridad (Post-Spec 011)** *(verificado contra `backup_service.py` y `routers/backup.py`)*:
    - *Descarga directa desde catálogo*: endpoint `GET /backup/download/local/{filename}` y acción por fila para descargar instantáneas históricas sin generar una copia nueva.
    - *Rotación de snapshots `safety_prerestore_*.db`*: archivar snapshots anteriores al encadenar restauraciones consecutivas sin rollback intermedio.
    - *Sanitización de `custom_name` en Windows*: filtrar caracteres inválidos (`:`, `*`, `?`, `"`, `<`, `>`, `|`) para evitar `OSError` (`WinError 123`).
    - *Reset de estado UI tras restauración*: limpiar `st.session_state` del cargador de archivos y confirmación tras restaurar.
    - *Ampliación de `ESSENTIAL_TABLES`*: añadir `applied_guideline_strategies`, `joint_sinking_funds`, `joint_monthly_contributions` y `joint_sinking_fund_transfers` (nota: `joint_accounts`, `joint_transactions` y `financial_cycle_rules` ya están incluidas).
    - *Gradación `DEGRADED` en salud*: devolver estado `DEGRADED` si `PRAGMA integrity_check` pasa pero faltan tablas esenciales (hoy solo retorna `DEGRADED` cuando falta el fichero `.db`).
    - *Visor de Instantáneas en Modo Solo Lectura*: inspección temporal de copias históricas sin sobrescribir `finanzas.db`.
    - *Compresión, cifrado y nube*: copias `.db.gz`/`.zip`, cifrado AES-256-GCM/SQLCipher, sincronización WebDAV/Nextcloud/S3/Drive y alertas si transcurren > 30 días sin backup.
16. **Modernización de UI PC**:
    - Paso 1: refinamiento visual en Streamlit con CSS/componentes personalizados.
    - Paso 2: frontend desacoplado moderno (React / Next.js / Vue / Tauri) consumiendo la API FastAPI actual.
17. **Caché Compartida de Análisis Fundamental (`Deep Dive`)**:
    - Compartir informes cualitativos/cuantitativos cacheados (TTL 14 días) entre instancias/usuarios amigos para ahorrar cuota de Google GenAI.
18. **Tailscale Sidecar Opcional en Docker**:
    - Contenedor opcional `tailscale/tailscale` + `TS_AUTHKEY` bajo perfil Compose para evitar instalar Tailscale en el SO del host *(el soporte HTTPS vía `MOBILE_PUBLIC_URL` + `tailscale serve` en host ya está implementado)*.
19. **Captura Rápida por Voz / Lenguaje Natural (`🎙️ "14,50 en Mercadona"`)** *(Frontend/UX — última de Prioridad Baja)*:
    - Web Speech API nativa + parser determinista para rellenar importe, concepto y fecha hablando.
