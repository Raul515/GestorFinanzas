# BACKLOG.md — Mejoras Pendientes y Deuda Técnica Priorizada

Listado vivo de evoluciones y deuda técnica **pendiente de implementar** (las decisiones ya ejecutadas residen en [CHANGELOG.md](CHANGELOG.md) y el estado actual en [MEMORY.md](MEMORY.md)).

> Nota: La nómina y los gastos fijos recurrentes (alquiler, suscripciones, suministros y reservas mensuales) ya se gestionan mediante la capa híbrida **`💼 Nómina y Fijos`** + Asistente Guiado en PC y Móvil (Spec 023), por lo que quedan cubiertos sin necesidad de un módulo separado de radar de suscripciones.

---

## Organización por Paquetes de Implementación

Orden sugerido de ejecución agrupando ítems de la **misma prioridad** y dominio para entregas coherentes y verificables:

| Orden | Paquete | Prioridad | Depende de | Ítems incluidos | Objetivo / Valor conjunto |
| :---: | :--- | :---: | :--- | :--- | :--- |
| ✅ | **A1 — Privacidad, Calculadora y Reembolsos Netos** | ✅ Completado | — | *Spec 020* | Implementado en Spec 020 (`v1.7.0`): modo privacidad `👁️`, calculadora integrada (`+, -, ÷, ÷2, =`) y compensación neta de reembolsos Bizum en PC y Móvil. |
| ✅ | **A2 — Edición Completa, Historial Agrupado y Etiquetas** | ✅ Completado | — | *Spec 021* | Implementado en Spec 021 (`v1.8.0`): edición `PUT` con guardias SSOT y cola offline, `Historial` unificado agrupado con *swipe* (`✏️ / ⚡ Atajo / 🗑️`) y etiquetas `#hashtags` con resumen neto de evento. |
| ✅ | **A3 — Vista Detalle de Huchas Móvil (`+ Aportar`, Evolución y Desglose)** | ✅ Completado | — | *Spec 022* | Implementado en Spec 022 (`v1.9.1`): tarjetas limpias, `FundDetailModal` (`+ Aportar` 50/30/20 + micro-celebración `100 %`, `Evolución` por tramos fijos `1S/1M/3M/6M/1A/Todo` con línea de meta y `Desglose` e historial exclusivo). |
| ✅ | **A7 — Onboarding Guiado y Gestión de Nómina / Gastos Fijos (PC y Móvil)** | ✅ Completado | — | *Spec 023* | Implementado en Spec 023 (`v1.10.3`): modelo híbrido mensual sincronizado con `MonthlyBudget`, Asistente Guiado de 4 pasos PC/Móvil, pestaña/modal `💼 Nómina y Fijos`, ajuste puntual de ciclo y conmutador `📌 Fijos` en Calendario y Evolución. |
| ✅ | **A4 — Barrido y Pautas Deterministas desde el Móvil** | ✅ Completado | — | *Spec 024* | Implementado en Spec 024 (`v1.11.4`): pautas y barrido `CUSTOM_SPLIT` en móvil/PC, aviso preventivo, `Hucha de Necesidades e Imprevistos`, `➕ Nueva Hucha` y borrado híbrido `is_archived` en 3 bloques. |
| **1º** | **A5 — Economía del Hogar y Huchas Conjuntas en Móvil** | 🔴 Alta | Independiente de `A4` | `#1` | Switch `[👤 Personal \| 👥 Hogar]` con pagador, tarjeta de liquidación (*quién debe a quién*), Huchas Compartidas (`Spec 010 + Spec 016`) y paginación en `GET /joint/transactions/search`. |
| **2º** | **M1 — Pulido UX Móvil y Comparativa 6 Ciclos** | 🟡 Media | `A5` | `#3`, `#7` | *Pull-to-Refresh* / *Skeletons* / conmutador de calendario y barras apiladas de últimos 6 ciclos con resumen de cierre. |
| **3º** | **M2 — IA en Streaming, Newsletters y Rendimiento PC** | 🟡 Media | Independiente *(paralelizable)* | `#4`, `#5`, `#6` | Streaming SSE en Copiloto/Comité, conector MCP Gmail (`gmail.readonly`) y downsampling en Altair. |
| **4º** | **A6 — App Móvil Autónoma Simple (Sin IA)** | 🔴 Alta *(última)* | `A5`, `M1` | `#2` | Persistencia local completa en dispositivo para operar presupuesto, huchas y 50/30/20 sin depender del PC/Docker (excluyendo módulos de análisis e IA). |

---

## Prioridad Alta

*(Ordenados por secuencia de ejecución recomendada según dependencias técnicas: `A5 → [M1 → M2] → A6`)*

1. **Huchas Conjuntas y Gastos del Hogar en Móvil (`A5` — `Spec 010 + Spec 016` — 1º en orden)** *(Backend + Móvil)*:
   - Selector táctil `[👤 Personal | 👥 Hogar]` en captura rápida móvil con elección de pagador (`[Pagué Yo]` / `[Pagó Mi Pareja]` / `[Cuenta Común]`), imputando a `joint_transactions` y mostrando liquidación (*quién debe a quién*).
   - Visualización de saldo y meta de las huchas de amortización compartidas (`JointSinkingFund`) con aportaciones o traspasos rápidos desde el móvil.
   - **Paginación en Buscador Conjunto** *(movida desde `M2`)*: añadir `limit` y `offset` en `GET /joint/transactions/search` (actualmente retorna el listado completo sin paginar) para soportar búsquedas ágiles tanto en PC como en móvil.
2. **App Móvil Autónoma / Independiente del PC (`A6` — Versión Simple sin Módulos de IA — 4º en orden, última por dependencias)** *(Arquitectura Móvil)*:
   - Persistencia local completa en el dispositivo (SQLite embebido en Capacitor o IndexedDB estructurado) para operar catálogo, presupuestos, histórico completo, Fondo de Emergencia, huchas y cálculo 50/30/20 de forma 100 % autónoma sin tener el PC/Docker encendido.
   - **Alcance simplificado**: enfocada únicamente en gestión financiera diaria y huchas, **sin** incluir los módulos de análisis de inversión ni IA (Radar Macro, Screener, Deep Dive, Copiloto ni Comité LangGraph). Copias/exportación directa y sincronización opcional con PC cuando esté disponible.

---

## Prioridad Media

3. **Pulido Nativo de Interacción Móvil (*Pull-to-Refresh*, *Skeleton Loaders* y Conmutador de Calendario)** *(Frontend/UX)*:
   - Deslizar hacia abajo para recargar en `Mi Mes` y `Huchas`, esqueletos de carga suaves al cambiar de ciclo y opción en ajustes móviles para alternar en el Calendario Global entre puntos por bloque y puntos simples (`🔴 Gasto` / `🟢 Ingreso`).
4. **Streaming de Respuestas de IA (`SSE` + `st.write_stream`) y Acceso Compacto al Copiloto en Móvil** *(Backend + PC/Móvil)*:
   - Sustituir el modo por lotes en endpoints agénticos (`/copilot`, `/committee`) por `Server-Sent Events` consumidos con `st.write_stream()` en Streamlit para reducir el *Time-to-First-Token* (`< 500 ms`), y habilitar opcionalmente consultas rápidas desde móvil cuando el PC esté encendido.
5. **Conector MCP / Gmail para Newsletters Financieras** *(Backend)*:
   - Conector de solo lectura (`gmail.readonly`) filtrado estrictamente por remitente o etiqueta (ej. `newsletter-inversion`) manteniendo aislamiento absoluto de correos personales (Principio 9).
   - Síntesis ejecutiva (~3 min de lectura) y traducción automática de pautas cuantitativas (Yield, Payout, crecimiento de dividendos) a presets del Screener o candidatos de Watchlist.
6. **Downsampling en Series Largas de Altair** *(PC)*:
   - Pre-agregación en Python para series largas en gráficos Altair *(la paginación de `GET /joint/transactions/search` se movió a `A5 #1`)*.
7. **Comparativa Multi-Ciclo (Últimos 6 Meses) y Tarjeta "Resumen de Cierre de Ciclo" en Móvil** *(Frontend/UX)*:
   - Gráfico SVG de barras apiladas de los últimos 6 ciclos (`50/30/20 + Ahorro real`) en `Mi Mes` y tarjeta resumen al cerrar cada ciclo (`% ahorrado vs ciclo anterior`, comercio top y día récord).
8. **Modo Híbrido Opcional de Cierre de Ciclo (`Opción C` de Spec 024 — *Rollover* por Bloque a las Barras de `M+1` Combinable con Barrido a Huchas)** *(Backend + PC/Móvil — documentado para posible evolución futura)*:
   - Actualmente Spec 024 implementa la **Opción A Evolucionada** (reparto libre por `%` hacia Huchas de Ahorro, Deseos y Necesidades, manteniendo cada ciclo limpio con el 50/30/20 puro de su propia nómina).
   - **Diseño preparado si en el futuro se desea habilitar `Opción C`**: añadir en `🧹 Cierre y Barrido` un segundo modo **`🔄 Pasar sobrante a las barras del próximo ciclo (Rollover por categoría)`** que registre `AppliedGuidelineStrategy(strategy_type="ROLLOVER_NEXT_CYCLE")` cerrando `Sin Asignar` en `M` y creando ajustes positivos `MonthlyTargetAdjustment` por bloque (`+Necesidades` y `+Deseos` según lo sobrado en cada bloque) en `M+1`, mostrando `Remanente del ciclo anterior (+X €)` en el disponible de `M+1` **excluido de `ingresos_anual_real`** (0 doble conteo anual), 100 % reversible con `↩️ Deshacer` y cortable en cualquier ciclo aplicando una pauta a Ahorro.

---

## Prioridad Baja / Largo Plazo

9. **"Seguro para Gastar Hoy" (*Safe-to-Spend*) y Marca de Ritmo (*Pacing*) en Barras 50/30/20** *(Frontend/UX)*:
   - Píldora opcional en `Mi Mes` con el margen diario disponible en Deseos hasta fin de ciclo y marca vertical sutil en las barras 50/30/20 indicando el `%` de días transcurridos del ciclo.
10. **OCR Inteligente de Tickets con IA (Foto → Autorrelleno de Captura)** *(Backend + Móvil)*:
    - Endpoint opcional bajo demanda `POST /api/mobile/receipts/parse` (reutilizando `GEMINI_API_KEY`, enviando solo la imagen del ticket según Principio 9) para extraer importe, comercio, fecha y sugerir subcategoría automáticamente.
11. **Autocompletado Inteligente Comercio → Subcategoría** *(Backend + Móvil)*:
    - Mapa determinista `{comercio → subcategoría más frecuente}` en `/api/mobile/catalog` (0 tokens IA) para preseleccionar subcategoría al pulsar un comercio sugerido.
12. **Widgets de Pantalla de Inicio (APK Android) y Recordatorios Locales** *(Móvil APK)*:
    - Widget Android con resumen rápido y botón `+ Gasto`, más recordatorio local opcional (ej. aviso al abrirse la ventana de barrido de fin de ciclo).
13. **Gamificación Sutil en Móvil (Días Sin Gasto de Deseos y Racha de Ciclos)** *(Frontend/UX)*:
    - Indicador discreto de días sin gasto en Deseos dentro del ciclo y racha de ciclos cumpliendo `>= 20 %` de ahorro.
14. **Mejoras Futuras de Copias de Seguridad (Post-Spec 011)** *(verificado contra `backup_service.py` y `routers/backup.py`)*:
    - *Descarga directa desde catálogo*: endpoint `GET /backup/download/local/{filename}` y acción por fila para descargar instantáneas históricas sin generar una copia nueva.
    - *Rotación de snapshots `safety_prerestore_*.db`*: archivar snapshots anteriores al encadenar restauraciones consecutivas sin rollback intermedio.
    - *Sanitización de `custom_name` en Windows*: filtrar caracteres inválidos (`:`, `*`, `?`, `"`, `<`, `>`, `|`) para evitar `OSError` (`WinError 123`).
    - *Reset de estado UI tras restauración*: limpiar `st.session_state` del cargador de archivos y confirmación tras restaurar.
    - *Ampliación de `ESSENTIAL_TABLES`*: añadir `applied_guideline_strategies`, `joint_sinking_funds`, `joint_monthly_contributions` y `joint_sinking_fund_transfers` (nota: `joint_accounts`, `joint_transactions`, `financial_cycle_rules`, `fixed_commitment_templates` y `monthly_fixed_commitments` ya están incluidas).
    - *Gradación `DEGRADED` en salud*: devolver estado `DEGRADED` si `PRAGMA integrity_check` pasa pero faltan tablas esenciales (hoy solo retorna `DEGRADED` cuando falta el fichero `.db`).
    - *Visor de Instantáneas en Modo Solo Lectura*: inspección temporal de copias históricas sin sobrescribir `finanzas.db`.
    - *Compresión, cifrado y nube*: copias `.db.gz`/`.zip`, cifrado AES-256-GCM/SQLCipher, sincronización WebDAV/Nextcloud/S3/Drive y alertas si transcurren > 30 días sin backup.
15. **Modernización de UI PC**:
    - Paso 1: refinamiento visual en Streamlit con CSS/componentes personalizados.
    - Paso 2: frontend desacoplado moderno (React / Next.js / Vue / Tauri) consumiendo la API FastAPI actual.
16. **Caché Compartida de Análisis Fundamental (`Deep Dive`)**:
    - Compartir informes cualitativos/cuantitativos cacheados (TTL 14 días) entre instancias/usuarios amigos para ahorrar cuota de Google GenAI.
17. **Tailscale Sidecar Opcional en Docker**:
    - Contenedor opcional `tailscale/tailscale` + `TS_AUTHKEY` bajo perfil Compose para evitar instalar Tailscale en el SO del host *(el soporte HTTPS vía `MOBILE_PUBLIC_URL` + `tailscale serve` en host ya está implementado)*.
18. **Captura Rápida por Voz / Lenguaje Natural (`🎙️ "14,50 en Mercadona"`)** *(Frontend/UX — última de Prioridad Baja)*:
    - Web Speech API nativa + parser determinista para rellenar importe, concepto y fecha hablando.
