# 💰 Gestor de Finanzas Personales y Comité Asesor Agéntico

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/Multiagent-LangGraph-FF6F00.svg)](https://langchain-ai.github.io/langgraph/)
[![Google GenAI](https://img.shields.io/badge/AI-Gemma%204%20%2B%20Gemini%203.5%20Flash%20Lite-4285F4.svg?logo=google&logoColor=white)](https://ai.google.dev/)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B.svg?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![SQLite](https://img.shields.io/badge/Database-SQLite%20Local-003B57.svg?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Tests](https://img.shields.io/badge/Tests-Pytest%20%2B%20Vitest-brightgreen.svg)]()
[![Type Checking](https://img.shields.io/badge/Pyright-0%20Errors-brightgreen.svg)]()

Un sistema integral, local y privado de **Gestión de Finanzas Personales y Asesoramiento Patrimonial Multiagente**, diseñado para el control presupuestario bajo la **metodología 50/30/20**, el blindaje patrimonial estricto mediante **salvaguarda de seguridad** (Principio 8 de la Constitución) y la deliberación de oportunidades de inversión orquestada con **LangGraph**, **Gemma 4** y **Gemini 3.5 Flash Lite**.

---

## 🏛️ Filosofía y Gobernanza (Spec-Driven Development)

El proyecto se rige por la metodología **Desarrollo Guiado por Especificaciones (Spec-Driven Development - SDD)** en modo anclado a especificaciones, bajo los **13 principios innegociables** de la [Constitución del Proyecto](docs/constitution.md):

1. **Veracidad Cuantitativa y Doble Tesis (Principio 7)**: Prohibido inventar métricas o emitir tesis alcistas aisladas. Todo análisis de activos exige la formulación obligatoria de al menos **dos riesgos bajistas severos** (*¿Qué puede salir mal y cuánto beneficio destruiría?*).
2. **Salvaguarda de Seguridad y Veto Innegociable (Principio 8)**: Si el Fondo de Emergencia cubre `< 3 meses` de necesidades básicas, el sistema levanta de forma determinista un **veto constitucional**, bloqueando cualquier recomendación o compra de renta variable y reorientando el capital a liquidez.
3. **Privacidad Local y Soberanía de Datos (Principio 9)**: La contabilidad, transacciones y sesiones residen en SQLite local (`finanzas.db`). Ningún dato privado se expone en prompts a modelos de IA; sólo métricas cuantitativas agregadas y neutrales calculadas previamente en Python.
4. **Observabilidad y Prohibición de Fallos Silenciosos (Principio 10)**: Prohibido silenciar excepciones con `pass`. Todo error de red o de ejecución se registra en logs rotativos estructurados (`logs/backend.log` y `logs/frontend.log`) con sanitización de credenciales.
5. **Paridad de Dependencias (Principio 11)**: Toda librería usada en producción debe declararse explícitamente en `requirements/backend.txt` o `requirements/frontend.txt` (prohibido depender de paquetes transitivos implícitos).
6. **Estándar Internacional de Nomenclatura y Fechas (Principios 12 y 13)**: Código backend, esquemas Pydantic, base de datos SQLite y endpoints REST 100 % en **inglés**; interfaz gráfica (PC y móvil), documentación y reportes 100 % en **español**. Fechas en formato español `DD/MM/AAAA` en toda la UI y exportes, e **ISO 8601** internamente en SQLite y API.

---

## 🚀 Módulos y Capacidades del Sistema

### 1. 📊 Presupuesto 50/30/20 y Fondo "Sin Asignar"
- **Regla 50/30/20 Dinámica**: Clasificación matemática calculada en backend (SSOT) en *Necesidades Básicas* (50 %), *Deseos* (30 %) y *Ahorro e Inversión* (20 %).
- **Sector Neutro "Sin Asignar"**: Computa el excedente de ingresos reales no comprometidos en el mes, disponible para asignación estratégica o ahorro.
- **Resumen Anual y Mensual**: Cuadros de flujo (con fila explícita de *Sin Asignar*), desvíos porcentuales, evolución del ahorro y gráficos comparativos interactivos con Altair.
- **Presupuesto Base**: Plantilla maestra editable que se materializa únicamente el Día 1 real de cada mes sin sobrescribir presupuestos personalizados (incluidos `0,00 €`) ni alterar meses pasados o futuros.
- **Estado de Fondos y Huchas Personales (Spec 018)**: Pestaña dedicada (`🏦 Estado Fondos / Huchas`) con saldo acumulado global de fondos de Ahorro (excepto Cuenta Conjunta) y huchas de Deseos, retiradas parciales, traspasos atómicos entre huchas, administración centralizada de metas objetivo, sincronización híbrida con `EmergencyFund` y bloqueos anti-negativos (`HTTP 400`).

### 2. 🛡️ Salvaguarda de Seguridad (Safety Guard)
- **Fondo de Emergencia Dinámico**: Modelo SQLite `EmergencyFund` con cálculo automático de meta (`monthly_needs * 3`). Si los gastos esenciales crecen, la meta se ajusta automáticamente.
- **Semáforo Patrimonial**: Muestra meses reales cubiertos, brecha financiera y estado de habilitación para inversión.

### 3. 🌐 Radar Macroeconómico y Noticias Financieras
- **Indicadores Clave**: Seguimiento automático de índices (IBEX 35, EuroStoxx 50, S&P 500, Nasdaq 100) y rendimientos de deuda soberana (Bono España 10A, Bund Alemán 10A y Bono US 10A).
- **Prima de Riesgo en Vivo**: Cálculo diferencial en puntos básicos entre el bono español y el alemán vía API SDMX del Banco Central Europeo (BCE).
- **Agregador RSS y Yahoo Finance**: Fuentes públicas depuradas (elEconomista, Cinco Días, BCE, Yahoo Finance).
- **Análisis de Impacto con Gemma 4**: Clasificación neutral de relevancia (Alta, Media, Baja), sector y síntesis objetiva sin sensacionalismo mediante `gemma-4-31b-it` (fallback automático a `gemma-4-26b-a4b-it` y `gemini-3.5-flash-lite`).
- **Caché SQLite de 24 horas**: Modelo `MarketCache` para evitar llamadas redundantes a APIs externas.

### 4. 🔍 Screener Fundamental y Universos Modulares
- **Universos Bajo Demanda**: IBEX 35, EuroStoxx 50, S&P 500 Top 50, ETFs UCITS de bajas comisiones y lista de tickers personalizados (hasta 50).
- **Múltiplos Contables**: PER, Shiller PE (CAPE), Dividend Yield, ROE, Deuda Neta/EBITDA, Debt/Equity y Expense Ratio.
- **Presets Estratégicos**: *Calidad (Compounders)*, *Alto Dividendo Sostenible*, *Value Investing*, *Crecimiento a Precio Razonable (GARP)* y *ETFs Bajo Coste*.
- **Cero Consumo de Tokens de IA**: Filtrado puramente cuantitativo y persistencia de 24 horas en caché local.

### 5. 🔬 Análisis Fundamental Deep Dive & Quality Value
- **Auditoría Contable a 4 Años**: Extracción histórica de Balance, Cuenta de Resultados y Estado de Flujos de Caja.
- **Piotroski F-Score (0 a 9 puntos)**: Algoritmo determinista puro evaluando Rentabilidad, Apalancamiento/Liquidez y Eficiencia Operativa (con adaptación contable a 7 puntos para banca).
- **Métricas de Caja Libre (FCF)**: FCF Yield, tasa de conversión EBITDA-to-FCF, intensidad CapEx y diagnóstico de foso defensivo (*Moat*).
- **Tesis Agéntica Quality Value (`Gemini 3.5 Flash Lite`, caché 14 días)**: Matriz en tres cuadrantes (*Calidad y Valor*, *Calidad Cara*, *Trampa de Valor*), matriz de riesgos "¿Qué puede salir mal?" y proyección de valoración a 5 años con TIR exigida del 15 %-20 %.
- **Lista de Seguimiento (Watchlist)**: Registro local persistente en SQLite para monitorizar empresas objetivo con precio y notas.

### 6. 💬 Copiloto Patrimonial (Function Calling & Asistente Conversacional)
- **Bucle de Function Calling Nativo**: Asistente con `Gemini 3.5 Flash Lite` que invoca herramientas bajo demanda (`get_financial_profile`, `get_watchlist_items`, `get_cached_deepdive`, `get_cached_macro_overview`, `search_local_knowledge`).
- **Persistencia de Sesiones**: Tablas SQLite `copilot_sessions` y `copilot_messages` con auto-generación de títulos, historial cronológico y borrado en cascada.
- **Veto Vinculante y Doble Tesis**: Rechazo automático a recomendar renta variable si el fondo es menor a 3 meses (Principio 8) y formulación obligatoria de riesgos bajistas (Principio 7).

### 7. 🏛️ Comité Asesor de Inversión Multiagente (LangGraph)
Orquestación colegiada mediante un grafo de estados (`StateGraph`) con cinco agentes especializados:
1. 🛡️ **`SafetyGuardAgent`**: Valida deterministamente la liquidez y aplica el cortocircuito condicional si la salvaguarda no está superada (Principio 8).
2. 🌐 **`MacroAgent`**: Audita tipos del BCE, rendimientos soberanos y primas de riesgo.
3. 🔬 **`FundamentalAgent`**: Analiza estados financieros a 4 años, Piotroski Score y elabora la tesis favorable (Bull Case).
4. 🐻 **`RiskThesisAgent` (Red Team)**: Exige y formula al menos **dos riesgos bajistas severos** (Principio 7).
5. ⚖️ **`PortfolioAdvisorAgent` (Supervisor)**: Emite el veredicto final vinculante, plan de despliegue de liquidez por tramos (Tramo Inicial, Acumulación y Colchón de Reserva) y zona de entrada por TIR.

### 8. 📋 Historial y Gestión Segura de Transacciones (Spec 006)
- **Eliminación Segura Interactiva**: Confirmación visual en dos pasos con `st.popover` para prevenir borrados accidentales de apuntes contables, con validación anti-negativo de fondos (`HTTP 400`).
- **Sincronización Automática del Fondo de Emergencia**: Si se elimina una transacción que aportaba al Fondo de Emergencia, su saldo acumulado se resta automáticamente para evitar descuadres.
- **Reversión en Cascada de Estrategias**: Si una transacción proviene de una estrategia de pautas, el sistema identifica su vinculación (`applied_strategy_id`), revierte todas las transacciones asociadas del lote y reabre la disponibilidad del capital.
- **Usabilidad y Formato Estándar**: Formato de fecha en estándar español `DD/MM/AAAA` y reseteo selectivo inteligente de campos (concepto a blanco y cantidad a 0, preservando fecha y subcategoría para inserciones ágiles).

### 9. 📜 Sistema de Logs Rotativos Persistentes y Observabilidad (Spec 007)
- **Rotación Automática en Disco**: Archivos independientes `logs/backend.log` y `logs/frontend.log` limitados a 5 MB con hasta 3 copias de seguridad rotativas, protegiendo el almacenamiento local.
- **Middleware de Latencia en FastAPI**: Registro estructurado de tiempos de procesamiento de cada petición HTTP en milisegundos y exposición en el encabezado `X-Process-Time`.
- **Filtro Criptográfico de Privacidad (`PrivacyFilter`)**: Sanitización activa e irreversible de claves API de Google Gemini (`AIza...`), tokens Bearer y credenciales antes de ser emitidos a los ficheros de log o la consola.

### 10. 💡 Pautas Deterministas de Gestión y Compensación Presupuestaria (Spec 008)
- **Motor Cuantitativo Determinista Puro**: Diagnóstico financiero matemático en tiempo real (0 % consumo de LLM, latencia cero) evaluando desviaciones presupuestarias sobre la regla 50/30/20 y desglosando cifras reales en euros.
- **6 Escenarios Mensuales y Diagnóstico Estructural Anual**:
  - *Superávit en Necesidades Básicas*: Activación de estrategias de aceleración de capital (FIRE, Sinking Fund o Enfoque Híbrido 80/20).
  - *Déficit en Necesidades Básicas*: Jerarquía de compensación presupuestaria en tres líneas de defensa y amortiguación directa desde Deseos sin tocar el Fondo de Emergencia.
  - *Exceso en Deseos*: Veto estricto al Fondo de Emergencia y programación interactiva de ajustes compensatorios seguros (`>= exceso`) en el mes siguiente, con respaldo automático sobre el Tope 30 % (`MonthlyTargetAdjustment`).
  - *Caída de Ingresos Netos*: Protocolo de contención patrimonial y congelación de partidas de estilo de vida a `0,00 €`.
  - *Ingreso Extraordinario (Bonus / Paga Extra)*: Inyección prioritaria a completar los 3 meses de fondo o asignación equilibrada 80 % inversión / 20 % a Hucha de Deseos (provisión futura, ej. `"Hucha de Ocio"` o `"Fondo para Viajes y Vacaciones"`).
  - *Dinero Sin Asignar Elevado*: Canalización de liquidez ociosa acumulada en cuenta corriente.
  - *Diagnóstico Anual*: Evaluación consolidada de rigidez de costes fijos, lifestyle creep y tasa de ahorro global.
- **Colchón Prudencial, Liquidez Operable y Asignación Atómica**: Selección flexible de despliegue al 100 % (preseleccionado por defecto en cierre de mes) o 50 % con colchón preventivo dentro de Necesidades. Acotamiento dinámico a la liquidez libre disponible (`Sin Asignar`) y restricción del 20 % de Deseos exclusivamente a Huchas/Fondos de provisión (`HTTP 400` en backend frente a consumo efímero).
- **Barrido Inteligente de Cierre de Mes (Día >= 26)**: Convivencia con las estrategias de excedente sin suprimirlas, con persistencia consolidada independiente (`MONTH_END_SWEEP`) heredando proporciones (`INHERIT_STRATEGY`) o canalizando al ahorro (`DEFAULT_SAVINGS`).
- **Reversión Independiente (`↩️ Deshacer Estrategia` y `↩️ Deshacer Barrido`)**: Anulación atómica e independiente con restauración de colchón prudencial previo, transacciones y Fondo de Emergencia.
- **Detección Elegante de Meses y Años Vacíos**: Presentación limpia con estado *"Mes/Año sin Información Financiera"* en períodos sin transacciones ni presupuestos.

### 11. 👥 Finanzas Compartidas y Cuenta Conjunta Multi-Perfil (Spec 010)
- **Privacidad Real e Independencia Absoluta**: Tu perfil personal (`finanzas.db`) nunca sale de tu ordenador; el ocio y los gastos privados permanecen 100 % invisibles para tu pareja.
- **Sincronización P2P Descentralizada (Syncthing)**: Intercambio de deltas JSON atómicos y cifrados punto a punto sin servidores centrales en la nube ni bases de datos compartidas.
- **Gestión Integral del Hogar**: Gastos comunes de necesidades (sin ocio), fondo común de aportaciones recibidas y Huchas de Amortización (*Sinking Funds*) con exclusión automática de cuota en huchas llenas y semáforo de salud familiar.
- **Doble Modalidad de Convivencia**: *Pre-Convivencia* (bloqueo automático de alquileres corrientes y canalización exclusiva a ahorro conjunto) y *Convivencia Plena* (gastos corrientes compartidos).
- **Banner Mensual Asistido en 1-Clic**: Detección automática al inicio de cada mes en el perfil individual, prellenado dinámico con la cuota calculada exacta de aportación y asiento atómico en ambas cuentas.
- **Onboarding Automático en 1-Clic y Resiliencia**: Detección de invitaciones de la pareja en buzón de entrada y restablecimiento seguro al Estado Cero en 1 clic.
- 📖 **Documentación**: Consulta el [Manual de Usuario para Parejas](docs/manual_usuario_cuenta_conjunta.md) y la [Guía de Sincronización Syncthing](docs/guia_sincronizacion_syncthing.md).

### 12. 📱 Companion Móvil Quick-Capture (Spec 016 — v1.5.1)
- **Captura Ultrarrápida en 5 Segundos**: Teclado numérico ergonómico, **selector jerárquico Categoría → Subcategoría** (Fase 22), atajos configurables 1-Tap (con `<optgroup>` por categoría), ingresos/Bizums, fotos de tickets, buscador histórico de 12 meses y sugerencias de conceptos frecuentes.
- **Huchas Personales con Cola Offline FIFO (Fases 20–21)**: Pestaña dedicada `Huchas` para consultar saldos/metas, registrar retiradas, traspasos atómicos, editar metas objetivo y deshacer movimientos, todo 100 % operativo offline con sincronización ordenada y exportación manual JSON para Syncthing.
- **Arquitectura 100 % Offline-First (`localStorage` + PWA/APK)**: Bundle unificado React 19 + Vite 6 + Capacitor 7 (`src/mobile/dist/` para PWA servida en `/mobile/` con Service Worker `sw.js v18` y `dist-apk/` para Android vía GitHub Actions).
- **Seguridad y Conectividad Dual**: Emparejamiento por **PIN criptográfico de 6 dígitos** (TTL 10 min, uso único) y token `X-Mobile-Pairing-Token`, con endpoints `/api/mobile/admin/*` restringidos estrictamente a loopback y soporte **HTTPS opcional vía Tailscale Serve (`MOBILE_PUBLIC_URL`)** para acceso remoto cifrado e instalación PWA.
- **Subcategorías al Vuelo y Panel "Mi Mes"**: Alta de subcategorías desde el móvil (IDs temporales negativos resueltos al sincronizar) y seguimiento en tiempo real del progreso 50/30/20 del mes actual.
- 📖 **Documentación**: Consulta la [Guía del Companion Móvil](docs/guia_companion_movil.md).

### 13. 💾 Copias de Seguridad y Actualizaciones OTA en 1 Clic (Specs 011 y 012)
- **Backup & Restore en Caliente (`sqlite3.backup`)**: Generación atómica de copias `.db` sin detener el servidor, validación obligatoria con `PRAGMA integrity_check` y comprobación de tablas esenciales (`ESSENTIAL_TABLES`), catálogo local de instantáneas con programación periódica, snapshot preventivo antes de restaurar y rollback en 1 clic.
- **Actualizador OTA In-App (Sin Git ni Xcode)**: Consulta directa a la API de GitHub (`/branches/{branch}`, evitando límites `HTTP 429` anónimos y con soporte opcional para `GITHUB_TOKEN`), descompresión segura anti-tar-slip, doble red de seguridad previa (backup SQLite + snapshot de código), blindaje estricto de `finanzas.db*`, `.env*`, `backups/`, `sync/`, `device_id.txt` y `version.json`, detección de cambios en `requirements/` (`requires_rebuild`) y rollback en 1 clic.

### 14. ⚙️ Personalización, UX Modular y Rendimiento (Specs 009, 013, 014, 015 y 017)
- **Subcategorías Personalizadas (Spec 015)**: Alta, edición y borrado protegido con integridad referencial tanto en perfil personal como en cuenta conjunta, sembrado 100 % idempotente (`get_or_create` por nombre) y replicación P2P resiliente con resurrección automática en deltas concurrentes.
- **UX Modular en 3 Áreas y Profiling (Specs 009 y 013)**: Submenú lateral en 3 bloques (*Finanzas Personales*, *Cuenta Conjunta*, *Mercado e IA* + *Ajustes*) con visibilidad condicional y monitorización de latencia de APIs externas (Yahoo Finance, BCE, Gemini) con percentiles en memoria.
- **Rendimiento y Arquitectura SSOT (Specs 014 y 017)**: Cliente HTTP Keep-Alive singleton, SQLite en modo `DELETE` por defecto para integridad en bind mounts de Docker (`WAL` opcional), índices B-Tree, `@st.cache_data` con invalidación selectiva, exportación Excel diferida (lazy) y código modularizado sin duplicaciones entre Backend, Frontend PC y Companion Móvil.

---

## 🛠️ Arquitectura y Tecnologías

```text
┌─────────────────────────────────────┐    ┌─────────────────────────────────────┐
│       FRONTEND PC (Streamlit)       │    │    COMPANION MÓVIL (PWA / APK)      │
│  • 3 Áreas: Personal, Conjunta, IA  │    │  • React 19 + TypeScript + Vite 6   │
│  • Fondos/Huchas, Pautas, Ajustes   │    │  • Capacitor 7 + Service Worker v18 │
│  • Altair + CSS Modular (Dark/Light)│    │  • 100% Offline (localStorage)      │
└──────────────────┬──────────────────┘    └──────────────────┬──────────────────┘
                   │ HTTP REST (src/frontend/api/)            │ HTTPS / Wi-Fi (X-Mobile-Pairing-Token)
┌──────────────────▼──────────────────────────────────────────▼──────────────────┐
│                               BACKEND (FastAPI)                                │
│  • Routers: /categories, /budgets, /transactions, /guidelines, /personal-funds,│
│             /safety-guard, /joint/*, /market, /screener, /deepdive, /watchlist,│
│             /copilot, /committee, /backup, /api/updater, /api/mobile, /metrics │
│  • Middleware: Latencia (X-Process-Time) + Logs Rotativos (PrivacyFilter)      │
│  • Motor LangGraph: StateGraph (Safety, Macro, Fundamental, Risk, Advisor)     │
│  • Modelos LLM: Gemma 4 (Noticias) + Gemini 3.5 Flash Lite (DeepDive/IA)       │
│  • Servicios SSOT: financial_calculator, safety_guard, personal_funds_service, │
│                    guidelines_*, joint_*, mobile/*, backup_service, updater    │
└──────────────────────────────────────┬─────────────────────────────────────────┘
                                       │ SQLAlchemy 2.0 ORM (Repositorios Mixin)
┌──────────────────────────────────────▼─────────────────────────────────────────┐
│                         PERSISTENCIA LOCAL (SQLite)                            │
│  • src/backend/data/finanzas.db (100% privado; modo DELETE en Docker / WAL opt)│
│  • Tablas: categories, subcategories, monthly_budgets, transactions,           │
│            budget_month_initializations, monthly_target_adjustments,           │
│            emergency_funds, personal_fund_movements, personal_fund_configs,    │
│            applied_guideline_strategies, joint_*, market_cache, watchlist,     │
│            copilot_sessions, copilot_messages, backup_schedule_configs         │
└────────────────────────────────────────────────────────────────────────────────┘
```

- **Backend**: Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, LangGraph, LangChain Core, Google GenAI SDK (`google-genai`), yfinance, feedparser.
- **Frontend PC**: Streamlit 1.60+, Altair, Pandas, Requests.
- **Companion Móvil**: React 19, TypeScript, Tailwind CSS v3.4, Vite 6, Capacitor 7 (PWA + APK Android).
- **Logging & Observabilidad**: Logging rotativo persistente (5 MB, 3 backups), profiling de latencia y `PrivacyFilter`.
- **Testing y Calidad**: Pytest (backend/integración/frontend), Vitest (móvil), Pyright (0 errores), Compileall.
- **Contenedores y P2P**: Docker & Docker Compose local, Syncthing (P2P cifrado) y Tailscale Serve opcional.

---

## 📁 Estructura del Proyecto

```text
GestorFinanzas/
├── AGENTS.md                  # Directrices operativas y gobernanza de agentes IA
├── MEMORY.md                  # Memoria caliente vigente (estado arquitectónico e invariantes)
├── CHANGELOG.md               # Historial cronológico completo de fases y decisiones
├── BACKLOG.md                 # Mejoras pendientes y deuda técnica priorizada
├── .env.example               # Plantilla de variables de entorno (LLM, SQLite, móvil, OTA)
├── LICENSE                    # Licencia MIT
├── pytest.ini                 # Configuración de la suite de pruebas Pytest
├── pyrightconfig.json         # Configuración del analizador estático Pyright
├── README.md                  # Documentación global del proyecto
├── docker_local/              # Configuración local de Docker Compose
│   ├── docker-compose.yml
│   └── docker-compose.extend.yml
├── docs/                      # Documentación constitucional y guías de usuario
│   ├── constitution.md        # Ley Suprema: Los 13 Principios Innegociables
│   ├── guia_companion_movil.md
│   ├── guia_sincronizacion_syncthing.md
│   └── manual_usuario_cuenta_conjunta.md
├── logs/                      # Logs rotativos sanitizados (excluidos de Git)
├── backups/                   # Copias de seguridad locales .db (excluidos de Git)
├── sync/                      # Buzones P2P Syncthing y móvil (excluidos de Git)
├── requirements/              # Dependencias desacopladas (Principio 11)
│   ├── backend.txt
│   ├── frontend.txt
│   └── dev.txt
├── specs/                     # Especificaciones SDD (000 a 018)
│   ├── README.md              # Índice completo de especificaciones
│   ├── 000-architecture-map/
│   ├── 000-cimientos-safety-guard/
│   ├── 001-radar-macro-noticias/
│   ├── 002-screener-oportunidades/
│   ├── 003-analisis-fundamental/
│   ├── 004-copiloto-patrimonial/
│   ├── 005-orquestacion-langgraph/
│   ├── 006-gestion-transacciones/
│   ├── 007-sistema-logs-rotativos/
│   ├── 008-pautas-gestion-determinista/
│   ├── 009-metricas-latencia-apis/
│   ├── 010-finanzas-compartidas-multiperfil/
│   ├── 011-gestion-copias-seguridad-backup-restore/
│   ├── 012-actualizaciones-en-interfaz-ota-updater/
│   ├── 013-reestructuracion-ux-frontend/
│   ├── 014-optimizacion-rendimiento/
│   ├── 015-subcategorias-personalizadas/
│   ├── 016-micro-app-movil-quick-capture/
│   ├── 017-unificacion-modularidad-ssot/
│   └── 018-estado-fondos-huchas/
├── src/
│   ├── backend/               # Servidor FastAPI y arquitectura cognitiva
│   │   ├── agents/            # Especializaciones de BaseAgent (LangGraph)
│   │   ├── api/routers/       # Routers REST (incluye paquete joint/)
│   │   ├── components/        # Nodos LangGraph, orquestador y herramientas
│   │   ├── database/          # Persistencia SQLite (repositorios mixin y migraciones)
│   │   ├── domain/            # Modelos ORM, esquemas Pydantic y estados de agentes
│   │   └── services/          # Servicios SSOT (incluye paquete mobile/)
│   ├── frontend/              # Aplicación web Streamlit
│   │   ├── api/               # Cliente HTTP modularizado por dominio (tras api_client.py)
│   │   ├── app.py             # Punto de entrada y navegación modular
│   │   ├── components/        # Componentes reutilizables (ui_cards.py)
│   │   ├── services/          # Presentación visual y utilidades de vista
│   │   ├── utils/             # Formateo de fechas DD/MM/AAAA y moneda
│   │   ├── views/             # Vistas modulares (personal, fondos, joint/, IA, ajustes)
│   │   └── style.css          # Sistema de diseño y estilos CSS
│   └── mobile/                # Companion Móvil unificado (PWA + Capacitor Android)
│       ├── capacitor.config.ts # Configuración nativa Android (Capacitor 7)
│       ├── vite.config.ts     # Compilación dual (build:pwa → dist/, build → dist-apk/)
│       ├── public-pwa/        # Manifiesto, iconos y plantilla Service Worker (sw.js)
│       ├── dist/              # Bundle PWA compilado servido por FastAPI en /mobile/
│       └── src/               # Código fuente React 19, TypeScript y Tailwind CSS
└── tests/                     # Suite de pruebas automatizadas (Pytest)
    ├── conftest.py            # Fixtures SQLite en memoria y aislamiento BASE_SYNC_DIR
    ├── integration/           # Pruebas de integración de endpoints REST
    └── unit/                  # Pruebas unitarias de servicios, schemas y vistas
```

---

## 📦 Instalación y Puesta en Marcha

### Requisitos Previos
- **Python 3.11** instalado (para ejecución nativa con entorno virtual) o **Docker Desktop** (para ejecución en contenedores).
- **Git** instalado en el sistema (opcional si actualizas mediante el OTA Updater integrado).
- **Syncthing** *(Obligatorio únicamente si vas a usar la Cuenta Conjunta en pareja)*: Software de sincronización P2P gratuito y de código abierto para mantener sincronizados los gastos comunes entre dos ordenadores (Windows y Mac) sin servidores en la nube.
- *(Opcional)* **Clave de API de Google Gemini (`GEMINI_API_KEY`)**: Necesaria únicamente para los módulos de inteligencia artificial (Copiloto, Comité Asesor LangGraph, Deep Dive y síntesis de noticias). Todo el motor contable 50/30/20, huchas, pautas de gestión y cuenta conjunta son **100 % locales, deterministas y no requieren conexión ni claves externas**.
- *(Opcional)* **Token de GitHub (`GITHUB_TOKEN`)**: Recomendado en `.env` si realizas comprobaciones frecuentes en el Actualizador OTA desde IPs compartidas para evitar límites anónimos (`HTTP 429`).

---

### Opción 1: Ejecución Local en Entorno Virtual (`venv`)

Esta opción es la recomendada para desarrollo y uso diario ligero. Sigue los pasos según tu sistema operativo:

#### 1. Clonar el repositorio
```bash
git clone https://github.com/Raul515/GestorFinanzas.git
cd GestorFinanzas
```

#### 2. Crear y activar el entorno virtual (`venv`)
- **En Windows (PowerShell)**:
  ```powershell
  python -m venv venv
  .\venv\Scripts\Activate.ps1
  ```
- **En macOS / Linux (Terminal Bash o Zsh)**:
  ```bash
  python3 -m venv venv
  source venv/bin/activate
  ```

#### 3. Instalar dependencias
Con el entorno virtual activo:
```bash
pip install -r requirements/backend.txt
pip install -r requirements/frontend.txt
```

#### 4. Configurar variables de entorno (Opcional - Zero-Config)
El sistema incluye configuración automática *Plug & Play*: si inicias la aplicación sin haber creado el archivo `.env`, el backend lo generará automáticamente a partir de `.env.example` con valores seguros locales.

Si deseas configurarlo manualmente con antelación:
- **En Windows (PowerShell)**:
  ```powershell
  Copy-Item .env.example .env
  ```
- **En macOS / Linux**:
  ```bash
  cp .env.example .env
  ```
*(Opcional: Abre `.env` y añade tu `GEMINI_API_KEY` si deseas habilitar los módulos de IA).*

#### 5. Base de datos local (Auto-Sembrado)
La base de datos SQLite (`src/backend/data/finanzas.db`) y su catálogo oficial de categorías (*Necesidades Básicas, Deseos, Ahorro e Inversión, Ingresos Netos*) se inicializan y siembran **automáticamente** de forma idempotente en cuanto arrancas el backend en el siguiente paso.

*(Opcional: si deseas inicializarla manualmente antes de arrancar los servicios, puedes ejecutar `python src/backend/init_db_data.py`).*

#### 6. Iniciar los Servicios
Necesitarás dos terminales (ambas con el entorno `venv` activado):

- **Terminal 1 — Iniciar el Backend (FastAPI)**:
  - *Windows (PowerShell)*:
    ```powershell
    $env:PYTHONPATH="src"
    .\venv\Scripts\uvicorn backend.api.main:app --reload --port 8000
    ```
  - *macOS / Linux*:
    ```bash
    PYTHONPATH=src uvicorn backend.api.main:app --reload --port 8000
    ```
  *(La documentación interactiva Swagger estará disponible en: `http://localhost:8000/docs`).*

- **Terminal 2 — Iniciar el Frontend (Streamlit)**:
  - *Windows (PowerShell)*:
    ```powershell
    $env:PYTHONPATH="src"
    .\venv\Scripts\streamlit run src/frontend/app.py
    ```
  - *macOS / Linux*:
    ```bash
    PYTHONPATH=src streamlit run src/frontend/app.py
    ```

Accede a la aplicación en tu navegador web en: **`http://localhost:8501`**.

---

### Opción 2: Ejecución con Docker Compose (Multiplataforma)

La opción ideal para poner en marcha el sistema completo en segundos con todas las dependencias aisladas, válida de forma idéntica en **Windows** (con Docker Desktop y motor WSL2) y en **macOS** (Docker Desktop para Apple Silicon M1/M2/M3 o Intel):

1. **Asegúrate de tener Docker Desktop abierto y corriendo**.
2. **Entrar en el directorio de Docker**:
   ```bash
   cd docker_local
   ```
3. **Construir y levantar los contenedores**:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.extend.yml up --build
   ```
4. **Acceder a la aplicación**:
   - Interfaz Gráfica (Streamlit): **`http://localhost:8501`**
   - API REST y Documentación Swagger: **`http://localhost:8000/docs`**
5. **Detener los servicios**:
   Pulsa `Ctrl + C` en la terminal o ejecuta:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.extend.yml down
   ```

---

### 🔄 Puesta en Marcha de la Cuenta Conjunta (Sincronización con Syncthing)

Si vas a compartir la economía del hogar con tu pareja (ej. tu ordenador con Windows y el suyo con Mac), **no necesitas contratar ningún servidor ni subir tus datos a la nube**:

1. **¿Qué hace Syncthing?**:
   Sincroniza en tiempo real y de forma cifrada (punto a punto) la carpeta local `sync/` de la aplicación, transmitiendo únicamente pequeños eventos de gastos comunes o aportaciones. Tu cuenta personal y tu base de datos privada (`finanzas.db`) nunca salen de tu ordenador.
2. **Descarga e Instalación**:
   - **En Windows**: Descarga e instala [SyncTrayzor](https://github.com/canton7/SyncTrayzor/releases) o el instalador oficial de [syncthing.net](https://syncthing.net/).
   - **En macOS**: Descarga [Syncthing macOS](https://github.com/syncthing/syncthing-macos/releases) o instálalo vía Homebrew:
     ```bash
     brew install --cask syncthing
     ```
3. **Emparejamiento en 3 Minutos**:
   - Abre la consola de Syncthing en `http://127.0.0.1:8384` en ambos ordenadores.
   - Copia el **Device ID** de un equipo y añádelo como *Dispositivo Remoto* en el otro.
   - Conecta las carpetas de intercambio (`sync/outbox` de uno hacia `sync/inbox` del otro).
   - ¡Listo! En el momento en que crees el hogar en la aplicación, el segundo equipo detectará automáticamente la invitación con un aviso de **"Unirse al Hogar en 1-Clic"**.
4. 📖 **Guías Detalladas**:
   - Para entender el funcionamiento y uso diario: [Manual de Usuario para Parejas](docs/manual_usuario_cuenta_conjunta.md).
   - Para ver la configuración paso a paso de Syncthing con capturas: [Guía de Sincronización Syncthing](docs/guia_sincronizacion_syncthing.md).

---

### 📱 Puesta en Marcha del Companion Móvil Quick-Capture

Para registrar gastos y gestionar tus huchas personales desde el teléfono estés donde estés:

1. **Acceso y Emparejamiento Seguro (PWA vía Wi-Fi o Tailscale HTTPS)**:
   - Entra en Streamlit (`http://localhost:8501`) y navega a **⚙️ Ajustes → 📱 Companion Móvil**.
   - Genera un **PIN criptográfico de 6 dígitos** (válido durante 10 minutos y de un solo uso) o copia la URL con enlace seguro.
   - Abre en el móvil `http://<IP_LOCAL>:8000/mobile/` (en la misma Wi-Fi doméstica) o tu dominio **HTTPS de Tailscale Serve** si has configurado `MOBILE_PUBLIC_URL` en `.env`, e introduce el PIN para recibir automáticamente tu `X-Mobile-Pairing-Token`.
   - En el navegador del móvil (Chrome o Safari), pulsa en *"Añadir a la pantalla de inicio"* para instalar la PWA; al actualizarse el backend, el Service Worker (`sw.js`) descarga la nueva versión automáticamente.
2. **Instalación como App Nativa Android (APK)**:
   - Descarga el archivo `.apk` compilado por GitHub Actions desde la pestaña de Ajustes o consulta las instrucciones completas de emparejamiento, Tailscale y compilación en la [Guía del Companion Móvil](docs/guia_companion_movil.md).
   - La app incluye **actualización OTA in-app**: detecta nuevas versiones publicadas en el backend y avisa en la interfaz para actualizar en 1 toque.
3. **Uso 100 % Offline**:
   - Puedes capturar gastos, gestionar huchas personales (retiradas, traspasos y metas) y crear subcategorías al vuelo sin cobertura. Todo se encola en `localStorage` y se sincroniza automáticamente en orden FIFO al recuperar conexión con tu PC (o mediante exportación JSON manual para Syncthing).

---

## 🧪 Verificación y Suite de Pruebas

El repositorio cuenta con pruebas automatizadas en Python (`pytest`) y en el Companion Móvil (`vitest`), además de análisis estático con Pyright:

- **Ejecutar pruebas de un módulo o especificación concreta (recomendado durante el desarrollo)**:
  ```powershell
  .\venv\Scripts\pytest -v tests/unit/test_<modulo>.py tests/integration/test_<modulo>.py
  ```
- **Ejecutar la suite completa de Python**:
  ```powershell
  .\venv\Scripts\pytest -v
  ```
- **Comprobación de tipado estático (Pyright) y sintaxis Python**:
  ```powershell
  npx pyright src tests
  .\venv\Scripts\python -m compileall src tests
  ```
- **Pruebas y compilación PWA del Companion Móvil (`src/mobile/`)**:
  ```powershell
  cd src/mobile
  npm run test:run
  npm run build:pwa
  ```

---

## ⚖️ Descargo de Responsabilidad (Legal Disclaimer)

Este software ha sido diseñado con fines exclusivamente **educativos, formativos y de organización financiera personal**. Ni los cálculos de ratios contables, ni las alertas de salvaguarda, ni las síntesis generadas por los modelos de lenguaje (`Gemma 4` / `Gemini 3.5 Flash Lite`) o el Comité Asesor Multiagente (LangGraph) constituyen asesoramiento financiero regulado bajo la normativa **MiFID II** o recomendaciones de inversión vinculantes emitidas por entidades supervisadas (CNMV / SEC).

Toda inversión en activos financieros conlleva riesgo de pérdida parcial o total del capital. El usuario es el único y exclusivo responsable de sus decisiones patrimoniales.

---

## 📄 Licencia

Este proyecto está bajo la licencia MIT. Consulta el archivo [LICENSE](LICENSE) para más detalles.
