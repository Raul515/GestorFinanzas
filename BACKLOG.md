# BACKLOG.md — Mejoras Pendientes y Deuda Técnica Priorizada

Listado vivo de evoluciones y deuda técnica **pendiente de implementar** (las decisiones ya ejecutadas residen en [CHANGELOG.md](CHANGELOG.md) y el estado actual en [MEMORY.md](MEMORY.md)).

> Nota: Los gastos fijos recurrentes (alquiler, suscripciones, suministros) ya se gestionan mediante el **Presupuesto BASE** (Spec 018), por lo que quedan cubiertos sin necesidad de un módulo separado de radar de suscripciones.

---

## Organización por Paquetes de Implementación

Orden sugerido de ejecución agrupando ítems de la **misma prioridad** y dominio para entregas coherentes y verificables:

| Orden | Paquete | Prioridad | Depende de | Ítems incluidos | Objetivo / Valor conjunto |
| :---: | :--- | :---: | :--- | :--- | :--- |
| ✅ | **A1 — Privacidad, Calculadora y Reembolsos Netos** | ✅ Completado | — | *Spec 020* | Implementado en Spec 020 (`v1.7.0`): modo privacidad `👁️`, calculadora integrada (`+, -, ÷, ÷2, =`) y compensación neta de reembolsos Bizum en PC y Móvil. |
| ✅ | **A2 — Edición Completa, Historial Agrupado y Etiquetas** | ✅ Completado | — | *Spec 021* | Implementado en Spec 021 (`v1.8.0`): edición `PUT` con guardias SSOT y cola offline, `Historial` unificado agrupado con *swipe* (`✏️ / ⚡ Atajo / 🗑️`) y etiquetas `#hashtags` con resumen neto de evento. |
| ✅ | **A3 — Vista Detalle de Huchas Móvil (`+ Aportar`, Evolución y Desglose)** | ✅ Completado | — | *Spec 022* | Implementado en Spec 022 (`v1.9.1`): tarjetas limpias, `FundDetailModal` (`+ Aportar` 50/30/20 + micro-celebración `100 %`, `Evolución` por tramos fijos `1S/1M/3M/6M/1A/Todo` con línea de meta y `Desglose` e historial exclusivo). |
| **1º** | **A7 — Onboarding Guiado y Gestión de Nómina / Gastos Fijos (PC y Móvil)** | 🔴 Alta | Ninguna bloqueante | `#1` | Cuestionario inicial guiado para nómina y gastos fijos, mejor accesibilidad fuera de Ajustes y replanteamiento del modelo `Presupuesto BASE` frente a entrada manual mensual. |
| **2º** | **A4 — Barrido y Pautas Deterministas desde el Móvil** | 🔴 Alta | `A7` *(modelo de presupuesto)* | `#2` | Permite revisar pautas recomendadas y ejecutar/deshacer el barrido de cierre de ciclo (`<= 5 días` antes de la nómina) en `Mi Mes` sin encender el PC. |
| **3º** | **A5 — Economía del Hogar y Huchas Conjuntas en Móvil** | 🔴 Alta | Independiente de `A7`/`A4` | `#3` | Switch `[👤 Personal \| 👥 Hogar]` con pagador, tarjeta de liquidación (*quién debe a quién*), Huchas Compartidas (`Spec 010 + Spec 016`) y paginación en `GET /joint/transactions/search`. |
| **4º** | **M1 — Pulido UX Móvil y Comparativa 6 Ciclos** | 🟡 Media | `A4`, `A5` | `#5`, `#9` | *Pull-to-Refresh* / *Skeletons* / conmutador de calendario y barras apiladas de últimos 6 ciclos con resumen de cierre. |
| **5º** | **M2 — IA en Streaming, Newsletters y Rendimiento PC** | 🟡 Media | Independiente *(paralelizable)* | `#6`, `#7`, `#8` | Streaming SSE en Copiloto/Comité, conector MCP Gmail (`gmail.readonly`) y downsampling en Altair. |
| **6º** | **A6 — App Móvil Autónoma Simple (Sin IA)** | 🔴 Alta *(última)* | `A7`, `A4`, `A5`, `M1` | `#4` | Persistencia local completa en dispositivo para operar presupuesto, huchas y 50/30/20 sin depender del PC/Docker (excluyendo módulos de análisis e IA). |

---

## Prioridad Alta

*(Ordenados por secuencia de ejecución recomendada según dependencias técnicas: `A7 → A4 → A5 → [M1 → M2] → A6`)*

1. **Onboarding Guiado y Replanteamiento de Nómina / Gastos Fijos (`A7` — PC y Móvil — 1º en orden)** *(UX / Arquitectura)*:
   - **Problema actual**: los casos de uso de inicio de la app —especialmente configurar la nómina y los gastos fijos— resultan poco intuitivos para usuarios nuevos; en PC, la edición de la plantilla **`Presupuesto BASE`** queda algo oculta y difícil de encontrar.
   - **Alternativas a diseñar y evaluar**:
     - Lanzar un **cuestionario/asistente guiado** la primera vez que se abre la app para introducir nómina y gastos fijos habituales, rellenando la configuración automáticamente y dejando un acceso claro para modificarlos después.
     - **Replantear el modelo contable**: valorar si conviene mantener el esquema actual de plantilla `Presupuesto BASE` (con materialización automática el Día 1) o simplificarlo permitiendo que cada mes se registren de forma manual y directa.
   - **Ámbito**: incluir la posibilidad de configurar y modificar estos datos tanto desde **PC** como desde **Móvil**.
2. **Pautas Deterministas y Barrido de Cierre de Ciclo desde el Móvil (`A4` — `Spec 008 + Spec 019` — 2º en orden)** *(Backend + Móvil)*:
   - Durante la ventana de cierre del ciclo financiero (`<= 5 días` antes de la nómina), mostrar en `Mi Mes` la tarjeta de **Pauta / Barrido recomendado** y permitir ejecutar o deshacer el barrido del remanente `Sin Asignar` hacia tus huchas directamente desde el móvil usando el motor SSOT backend.
3. **Huchas Conjuntas y Gastos del Hogar en Móvil (`A5` — `Spec 010 + Spec 016` — 3º en orden)** *(Backend + Móvil)*:
   - Selector táctil `[👤 Personal | 👥 Hogar]` en captura rápida móvil con elección de pagador (`[Pagué Yo]` / `[Pagó Mi Pareja]` / `[Cuenta Común]`), imputando a `joint_transactions` y mostrando liquidación (*quién debe a quién*).
   - Visualización de saldo y meta de las huchas de amortización compartidas (`JointSinkingFund`) con aportaciones o traspasos rápidos desde el móvil.
   - **Paginación en Buscador Conjunto** *(movida desde `M2`)*: añadir `limit` y `offset` en `GET /joint/transactions/search` (actualmente retorna el listado completo sin paginar) para soportar búsquedas ágiles tanto en PC como en móvil.
4. **App Móvil Autónoma / Independiente del PC (`A6` — Versión Simple sin Módulos de IA — 6º en orden, última por dependencias)** *(Arquitectura Móvil)*:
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
8. **Downsampling en Series Largas de Altair** *(PC)*:
   - Pre-agregación en Python para series largas en gráficos Altair *(la paginación de `GET /joint/transactions/search` se movió a `A5 #3`)*.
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
