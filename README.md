# 💰 Gestor de Finanzas Personales y Comité Asesor Agéntico

[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688.svg?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/Multiagent-LangGraph-FF6F00.svg)](https://langchain-ai.github.io/langgraph/)
[![Google Gemini](https://img.shields.io/badge/AI-Google%20Gemini%20Pro-4285F4.svg?logo=google&logoColor=white)](https://ai.google.dev/)
[![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B.svg?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![SQLite](https://img.shields.io/badge/Database-SQLite%20Local-003B57.svg?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Tests](https://img.shields.io/badge/Tests-276%2F276%20Passed-brightgreen.svg)]()
[![Type Checking](https://img.shields.io/badge/Pyright-0%20Errors-brightgreen.svg)]()

Un sistema integral, local y privado de **Gestión de Finanzas Personales y Asesoramiento Patrimonial Multiagente**, diseñado para el control presupuestario bajo la **metodología 50/30/20**, el blindaje patrimonial estricto mediante **salvaguarda de seguridad** (Principio 9 de la Constitución) y la deliberación de oportunidades de inversión orquestada con **LangGraph** y **Google Gemini Pro**.

---

## 🏛️ Filosofía y Gobernanza (Spec-Driven Development)

El proyecto se rige por la metodología **Desarrollo Guiado por Especificaciones (Spec-Driven Development - SDD)** en modo anclado a especificaciones, bajo los 13 principios innegociables de la [Constitución del Proyecto](docs/constitution.md):

1. **Privacidad y Soberanía de Datos (Principio 10)**: La contabilidad, transacciones y sesiones residen en SQLite local (`finanzas.db`). Ningún dato privado se expone en prompts a modelos de IA; sólo métricas cuantitativas agregadas y neutrales calculadas previamente en Python.
2. **Salvaguarda de Seguridad y Veto Innegociable (Principio 9)**: Si el Fondo de Emergencia cubre `< 3 meses` de necesidades básicas, el sistema levanta de forma determinista un **veto constitucional**, bloqueando cualquier recomendación o compra de renta variable y reorientando el capital a liquidez.
3. **Auditoría de Doble Tesis (Principio 12)**: Prohibido emitir tesis alcistas aisladas. Todo análisis de activos exige la formulación obligatoria de al menos **dos riesgos bajistas severos** (*¿Qué puede salir mal y cuánto beneficio destruiría?*).
4. **Observabilidad y Prohibición de Fallos Silenciosos (Principio 13)**: Prohibido silenciar excepciones con `pass`. Todo error de red o de ejecución se registra en logs estructurados con niveles adecuados.
5. **Estándar Internacional de Nomenclatura (Opción 1)**: Código backend, esquemas Pydantic, base de datos SQLite y endpoints REST 100% en inglés. Interfaz gráfica (Streamlit), documentación y reportes 100% en español.

---

## 🚀 Módulos y Capacidades del Sistema

### 1. 📊 Presupuesto 50/30/20 y Fondo "Sin Asignar"
- **Regla 50/30/20 Dinámica**: Clasificación matemática en *Necesidades Básicas* (50%), *Deseos* (30%) y *Ahorro e Inversión* (20%).
- **Sector Neutro "Sin Asignar"**: Computa el excedente de ingresos reales no comprometidos en el mes, disponible para asignación estratégica o ahorro.
- **Resumen Anual y Mensual**: Cuadros de flujo, desvíos porcentuales, evolución del ahorro y gráficos comparativos interactivos con Altair.
- **Presupuesto Base**: Plantilla maestra editable que se materializa únicamente el Día 1 real de cada mes sin sobrescribir presupuestos personalizados (incluidos `0,00 €`) ni alterar meses pasados o futuros.
- **Estado de Fondos y Huchas Personales (Spec 018)**: Pestaña dedicada (`🏦 Estado Fondos / Huchas`) con saldo acumulado global de fondos de Ahorro (excepto Cuenta Conjunta) y huchas de Deseos, retiradas parciales, puesta a `0,00 €`, traspasos atómicos, metas objetivo, sincronización híbrida con `EmergencyFund` y bloqueos anti-negativos (`HTTP 400`).

### 2. 🛡️ Salvaguarda de Seguridad (Safety Guard)
- **Fondo de Emergencia Dinámico**: Modelo SQLite `EmergencyFund` con cálculo automático de meta (`monthly_needs * 3`). Si los gastos esenciales crecen, la meta se ajusta automáticamente.
- **Semáforo Patrimonial**: Muestra meses reales cubiertos, brecha financiera y estado de habilitación para inversión.

### 3. 🌐 Radar Macroeconómico y Noticias Financieras
- **Indicadores Clave**: Seguimiento automático de índices (IBEX 35, EuroStoxx 50, S&P 500, Nasdaq 100) y rendimientos de deuda soberana (Bono España 10A, Bund Alemán 10A y Bono US 10A).
- **Prima de Riesgo en Vivo**: Cálculo diferencial en puntos básicos entre el bono español y el alemán vía API SDMX del Banco Central Europeo (BCE).
- **Agregador RSS y Yahoo Finance**: Fuentes públicas depuradas (elEconomista, Cinco Días, BCE, Yahoo Finance).
- **Análisis de Impacto con Google Gemini**: Clasificación neutral de relevancia (Alta, Media, Baja), sector y síntesis objetiva sin sensacionalismo.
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
- **Tesis Agéntica Quality Value**: Matriz en tres cuadrantes (*Calidad y Valor*, *Calidad Cara*, *Trampa de Valor*), matriz de riesgos "¿Qué puede salir mal?" y proyección de valoración a 5 años con TIR exigida del 15%-20%.
- **Lista de Seguimiento (Watchlist)**: Registro local persistente en SQLite para monitorizar empresas objetivo con precio y notas.

### 6. 💬 Copiloto Patrimonial (Function Calling & Asistente Conversacional)
- **Bucle de Function Calling Nativo**: Asistente con Google Gemini Pro que invoca herramientas bajo demanda (`get_financial_profile`, `get_watchlist_items`, `get_cached_deepdive`, `get_cached_macro_overview`, `search_local_knowledge`).
- **Persistencia de Sesiones**: Tablas SQLite `copilot_sessions` y `copilot_messages` con auto-generación de títulos, historial cronológico y borrado en cascada.
- **Veto Vinculante y Doble Tesis**: Rechazo automático a recomendar renta variable si el fondo es menor a 3 meses, y formulación obligatoria de riesgos bajistas.

### 7. 🏛️ Comité Asesor de Inversión Multiagente (LangGraph)
Orquestación colegiada mediante un grafo de estados (`StateGraph`) con cinco agentes especializados:
1. 🛡️ **`SafetyGuardAgent`**: Valida deterministamente la liquidez y aplica el cortocircuito condicional si la salvaguarda no está superada.
2. 🌐 **`MacroAgent`**: Audita tipos del BCE, rendimientos soberanos y primas de riesgo.
3. 🔬 **`FundamentalAgent`**: Analiza estados financieros a 4 años, Piotroski Score y elabora la tesis favorable (Bull Case).
4. 🐻 **`RiskThesisAgent` (Red Team)**: Exige y formula al menos **dos riesgos bajistas severos** (Principio 12).
5. ⚖️ **`PortfolioAdvisorAgent` (Supervisor)**: Emite el veredicto final vinculante, plan de despliegue de liquidez por tramos (Tramo Inicial, Acumulación y Colchón de Reserva) y zona de entrada por TIR.

### 8. 📋 Historial y Gestión Segura de Transacciones (Spec 006)
- **Eliminación Segura Interactiva**: Confirmación visual en dos pasos con `st.popover` para prevenir borrados accidentales de apuntes contables.
- **Sincronización Automática del Fondo de Emergencia**: Si se elimina una transacción que aportaba al Fondo de Emergencia, su saldo acumulado se resta automáticamente para evitar descuadres.
- **Reversión en Cascada de Estrategias**: Si una transacción proviene de una estrategia de pautas, el sistema identifica su vinculación (`applied_strategy_id`), revierte todas las transacciones asociadas del lote y reabre la disponibilidad del capital.
- **Usabilidad y Formato Estándar**: Formato de fecha en estándar español `DD/MM/AAAA` y reseteo selectivo inteligente de campos (concepto a blanco y cantidad a 0, preservando fecha y subcategoría para inserciones ágiles).

### 9. 📜 Sistema de Logs Rotativos Persistentes y Observabilidad (Spec 007)
- **Rotación Automática en Disco**: Archivos independientes `logs/backend.log` y `logs/frontend.log` limitados a 5 MB con hasta 3 copias de seguridad rotativas, protegiendo el almacenamiento local.
- **Middleware de Latencia en FastAPI**: Registro estructurado de tiempos de procesamiento de cada petición HTTP en milisegundos y exposición en el encabezado `X-Process-Time`.
- **Filtro Criptográfico de Privacidad (`PrivacyFilter`)**: Sanitización activa e irreversible de claves API de Google Gemini (`AIza...`), tokens Bearer y credenciales antes de ser emitidos a los ficheros de log o la consola.

### 10. 💡 Pautas Deterministas de Gestión y Compensación Presupuestaria (Spec 008)
- **Motor Cuantitativo Determinista Puro**: Diagnóstico financiero matemático en tiempo real (0% consumo de LLM, latencia cero) evaluando desviaciones presupuestarias sobre la regla 50/30/20 y desglosando cifras reales en euros.
- **6 Escenarios Mensuales y Diagnóstico Estructural Anual**:
  - *Superávit en Necesidades Básicas*: Activación de estrategias de aceleración de capital (FIRE, Sinking Fund o Enfoque Híbrido 80/20).
  - *Déficit en Necesidades Básicas*: Jerarquía de compensación presupuestaria en tres líneas de defensa y amortiguación directa desde Deseos sin tocar el Fondo de Emergencia.
  - *Exceso en Deseos*: Veto estricto al Fondo de Emergencia y programación interactiva de ajustes compensatorios para el mes siguiente.
  - *Caída de Ingresos Netos*: Protocolo de contención patrimonial y congelación de partidas de estilo de vida a 0.00 €.
  - *Ingreso Extraordinario (Bonus / Paga Extra)*: Inyección prioritaria a completar los 3 meses de fondo o asignación equilibrada 80% inversión / 20% a Hucha de Deseos (provisión futura, ej. `"Hucha de Ocio"` o `"Fondo para Viajes y Vacaciones"`).
  - *Dinero Sin Asignar Elevado*: Canalización de liquidez ociosa acumulada en cuenta corriente.
  - *Diagnóstico Anual*: Evaluación consolidada de rigidez de costes fijos, lifestyle creep y tasa de ahorro global.
- **Colchón Prudencial, Liquidez Operable y Asignación Atómica**: Selección flexible de despliegue al 100% (preseleccionado por defecto en cierre de mes) o 50% con colchón preventivo dentro de Necesidades. Acotamiento dinámico a la liquidez libre disponible (`Sin Asignar`), advertencia ante Deseos ya excedidos y restricción del 20% de Deseos exclusivamente a Huchas/Fondos de provisión (`HTTP 400` en backend frente a consumo efímero).
- **Barrido Inteligente de Cierre de Mes (Día >= 26)**: Convivencia con las estrategias de excedente (FIRE, Sinking Fund, 80/20 y Bonus) sin suprimirlas, con persistencia consolidada independiente (`MONTH_END_SWEEP`) heredando proporciones (`INHERIT_STRATEGY`) o canalizando al ahorro (`DEFAULT_SAVINGS`).
- **Reversión Independiente (`↩️ Deshacer Estrategia` y `↩️ Deshacer Barrido`)**: Permite anular atómicamente tanto estrategias aplicadas como el barrido de fin de mes de forma independiente (restaurando colchón prudencial previo, transacciones y Fondo de Emergencia).
- **Detección Elegante de Meses y Años Vacíos**: Presentación limpia con estado *"Mes/Año sin Información Financiera"* en períodos sin transacciones ni presupuestos, evitando falsas felicitaciones o tablas engañosas.

### 11. 👥 Finanzas Compartidas y Cuenta Conjunta Multi-Perfil (Spec 010)
- **Privacidad Real e Independencia Absoluta**: Tu perfil personal (`finanzas.db`) nunca sale de tu ordenador; el ocio y los gastos privados permanecen 100% invisibles para tu pareja.
- **Sincronización P2P Descentralizada (Syncthing)**: Intercambio de deltas JSON atómicos y cifrados punto a punto sin servidores centrales en la nube ni bases de datos compartidas.
- **Gestión Integral del Hogar**: Gastos comunes de necesidades (sin ocio), fondo común de aportaciones recibidas y Huchas de Amortización (*Sinking Funds*) con semáforo de salud familiar.
- **Doble Modalidad de Convivencia**: *Pre-Convivencia* (bloqueo automático de alquileres corrientes y canalización exclusiva a ahorro conjunto) y *Convivencia Plena* (gastos corrientes compartidos).
- **Banner Mensual Asistido en 1-Clic**: Detección automática al inicio de cada mes en el perfil individual, prellenado dinámico con la cuota calculada exacta de aportación y asiento atómico en ambas cuentas.
- **Onboarding Automático en 1-Clic y Resiliencia**: Detección de invitaciones de la pareja en buzón de entrada y restablecimiento seguro al Estado Cero en 1 clic.
- 📖 **Documentación**: Consulta el [Manual de Usuario para Parejas](docs/manual_usuario_cuenta_conjunta.md) y la [Guía de Sincronización Syncthing](docs/guia_sincronizacion_syncthing.md).

### 12. 📱 Micro-App Móvil Quick-Capture (Spec 016)
- **Captura Ultrarrápida y Ergonómica en Menos de 5 Segundos**: Diseñada para registrar gastos en la calle sin fricción mediante teclado numérico gigante, chips táctiles de categorías 50/30/20 y sugerencias inteligentes de conceptos frecuentes.
- **Arquitectura 100% Offline-First (PWA & APK Android)**: Funciona plenamente sin cobertura de datos ni internet. Los apuntes se encolan de forma segura en `IndexedDB` local y se sincronizan automáticamente en cuanto el móvil detecta el backend en la red Wi-Fi doméstica o mediante intercambio JSON con Syncthing.
- **Pairing Token de Seguridad Exclusivo**: Blindaje de red local con token criptográfico único generado por el backend (`X-Mobile-Pairing-Token`). Evita que dispositivos de terceros o invitados conectados a la misma Wi-Fi doméstica puedan enviar apuntes o alterar la base de datos personal.
- **Subcategorías al Vuelo y Panel "Mi Mes"**: Permite dar de alta subcategorías directamente desde el móvil al registrar un gasto imprevisto, además de consultar el progreso del presupuesto 50/30/20 del mes actual y ajustar partidas en tiempo real.
- **Distribución Universal y Auto-Actualizador OTA (Over-The-Air)**:
  - Modo PWA instalable al instante escaneando el código QR generado en Streamlit (`http://<IP_LOCAL>:8000/mobile`).
  - App nativa para Android (`.apk`) compilada con Capacitor / GitHub Actions.
  - Actualizador in-app OTA: la app detecta automáticamente nuevas versiones publicadas en el backend y permite actualizarse con 1 toque sin pasar por tiendas ni descargas manuales.
- 📖 **Documentación**: Consulta la [Guía de Compilación de APK Móvil](docs/guia_compilacion_apk_movil.md).

---


## 🛠️ Arquitectura y Tecnologías

```text
┌────────────────────────────────────────────────────────────────────────┐
│                        FRONTEND (Streamlit)                            │
│  • Pestañas: 50/30/20, Radar Macro, Screener, Deep Dive, Copiloto,      │
│              Comité Asesor, Pautas Deterministas, Historial            │
│  • Visualizaciones: Altair (Sparklines, Barras, Donut 50/30/20)        │
│  • Estilos: CSS Modular (Light / Dark Mode Nativo)                     │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTP REST (api_client.py)
┌───────────────────────────────────▼────────────────────────────────────┐
│                         BACKEND (FastAPI)                              │
│  • API Routers: /categories, /budgets, /transactions, /safety-guard,   │
│                 /market, /screener, /deepdive, /watchlist, /copilot,   │
│                 /committee, /guidelines                                │
│  • Middleware: Latencia y Observabilidad (X-Process-Time)              │
│  • Motor Cognitivo LangGraph: StateGraph, Reducers, Cond. Edges        │
│  • Agentes: BaseAgent (Safety, Macro, Fundamental, Risk, Advisor)      │
│  • Modelos LLM: Google Gemini Pro (google-genai SDK)                   │
│  • Servicios Puros: financial_calculator, safety_guard, market_data,    │
│                     equity_deepdive, screener_service, guidelines      │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ SQLAlchemy 2.0 ORM
┌───────────────────────────────────▼────────────────────────────────────┐
│                   PERSISTENCIA LOCAL (SQLite)                          │
│  • src/backend/data/finanzas.db (100% privado en tu equipo)            │
│  • Tablas: categories, subcategories, budgets, transactions,           │
│            emergency_funds, market_cache, watchlist, copilot_sessions, │
│            copilot_messages, applied_guideline_strategies              │
└────────────────────────────────────────────────────────────────────────┘
```

- **Backend**: Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2.0, LangGraph, LangChain Core, Google GenAI SDK (`google-genai`), yfinance, feedparser.
- **Frontend**: Streamlit, Altair, Pandas, Requests.
- **Logging & Observabilidad**: Logging rotativo persistente (5 MB, 3 backups) y filtro de sanitización criptográfica (`PrivacyFilter`).
- **Testing y Calidad**: Pytest (276 pruebas pasando al 100%), Pyright (0 errores), Compileall.
- **Contenedores**: Docker & Docker Compose local.

---

## 📁 Estructura del Proyecto

```text
GestorFinanzas/
├── AGENTS.md                  # Directrices operativas y gobernanza de agentes IA
├── MEMORY.md                  # Memoria persistente del proyecto y registro de decisiones
├── pyproject.toml / pytest.ini # Configuración de herramientas y suite de pruebas
├── pyrightconfig.json         # Configuración del analizador estático Pyright
├── README.md                  # Documentación global del proyecto
├── docker_local/              # Configuración local de Docker Compose
│   ├── docker-compose.yml
│   └── docker-compose.extend.yml
├── docs/                      # Documentación constitucional y metodológica
│   └── constitution.md        # Ley Suprema: Los 13 Principios Innegociables
├── logs/                      # Logs rotativos del sistema (sanitizados con PrivacyFilter)
│   ├── backend.log
│   └── frontend.log
├── requirements/              # Requisitos de dependencias desacoplados
│   ├── backend.txt
│   └── frontend.txt
├── specs/                     # Especificaciones de desarrollo (SDD)
│   ├── README.md              # Índice de especificaciones
│   ├── 000-architecture-map/ # Mapa de arquitectura inicial
│   ├── 000-cimientos-safety-guard/
│   ├── 001-radar-macro-noticias/
│   ├── 002-screener-oportunidades/
│   ├── 003-analisis-fundamental/
│   ├── 004-copiloto-patrimonial/
│   ├── 005-orquestacion-langgraph/
│   ├── 006-gestion-transacciones/
│   ├── 007-sistema-logs-rotativos/
│   ├── 008-pautas-gestion-determinista/
│   ├── 010-finanzas-compartidas-cuenta-conjunta/
│   └── 016-micro-app-movil-quick-capture/
│   └── 018-estado-fondos-huchas/
├── src/
│   ├── backend/               # Servidor FastAPI y arquitectura cognitiva
│   │   ├── agents/            # Motor Cognitivo: Especializaciones de BaseAgent
│   │   ├── api/               # Servidor REST y routers (/guidelines, /committee, /mobile...)
│   │   ├── components/        # Nodos LangGraph, orquestador y herramientas
│   │   ├── database/          # Persistencia SQLite (patrón Repositorio y migraciones)
│   │   ├── domain/            # Modelos ORM, esquemas Pydantic y estados de agentes
│   │   └── services/          # Lógica financiera pura (guidelines, safety_guard, mobile_sync...)
│   ├── frontend/              # Aplicación web Streamlit
│   │   ├── api_client.py      # Cliente HTTP estructurado con observabilidad
│   │   ├── app.py             # Interfaz de usuario interactiva
│   │   ├── services/          # Componentes de presentación visual (guidelines_view)
│   │   ├── views/             # Vistas modulares de la aplicación (incluye companion móvil)
│   │   └── style.css          # Sistema de diseño y estilos CSS
│   └── mobile/                # Micro-App Móvil Quick-Capture (PWA + Capacitor Android)
│       ├── capacitor.config.json # Configuración de empaquetado nativo Android
│       ├── dist/              # Versión PWA estática lista para producción servida por FastAPI
│       └── src/               # Código fuente React, TypeScript y Tailwind CSS
└── tests/                     # Suite de pruebas automatizadas (276 pruebas)
    ├── conftest.py            # Fixtures de base de datos SQLite en memoria
    ├── integration/           # Pruebas de integración de endpoints REST
    └── unit/                  # Pruebas unitarias de servicios, schemas y vistas
```

---

## 📦 Instalación y Puesta en Marcha

### Requisitos Previos
- **Python 3.11** instalado (para ejecución nativa con entorno virtual) o **Docker Desktop** (para ejecución en contenedores).
- **Git** instalado en el sistema.
- **Syncthing** *(Obligatorio únicamente si vas a usar la Cuenta Conjunta en pareja)*: Software de sincronización P2P gratuito y de código abierto para mantener sincronizados los gastos comunes entre dos ordenadores (Windows y Mac) sin servidores en la nube.
- *(Opcional)* **Clave de API de Google Gemini (`GEMINI_API_KEY`)**: Necesaria únicamente para los módulos de inteligencia artificial (Copiloto, Comité Asesor LangGraph y síntesis de noticias). Todo el motor contable 50/30/20, pautas de gestión y cuenta conjunta son **100% locales, deterministas y no requieren conexión ni claves externas**.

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
*(Opcional: Abre `.env` y añade tu `GEMINI_API_KEY` si deseas habilitar los módulos de IA: Copiloto, Comité Asesor LangGraph y síntesis de noticias).*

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
   - **En Windows**: Descarga e instala [SyncTrayzor](https://github.com/canton7/SyncTrayzor/releases) (la interfaz gráfica más cómoda) o el instalador oficial de [syncthing.net](https://syncthing.net/).
   - **En macOS**: Descarga [Syncthing macOS](https://github.com/syncthing/syncthing-macos/releases) o instálalo vía Homebrew en la terminal:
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

Para registrar gastos rápidamente en menos de 5 segundos desde tu teléfono móvil estés donde estés:

1. **Acceso Inmediato vía PWA**:
   - Entra en Streamlit (`http://localhost:8501`) y navega a la pestaña **⚙️ Ajustes -> 📱 Companion Móvil**.
   - Escanea el **Código QR** con la cámara de tu teléfono (ambos dispositivos en la misma red Wi-Fi o mediante IP local `http://<IP_LOCAL>:8000/mobile`).
   - El código QR transfiere de forma segura la URL y tu **Pairing Token personal**.
   - En el navegador del móvil (Chrome o Safari), pulsa en *"Añadir a la pantalla de inicio"* para instalar la PWA como una app nativa con icono propio.
2. **Instalación como App Nativa Android (APK)**:
   - Descarga el archivo APK generado por GitHub Actions desde la pestaña de Ajustes o compílalo tú mismo siguiendo la [Guía de Compilación de APK Móvil](docs/guia_compilacion_apk_movil.md).
   - La app incluye soporte de **actualización OTA in-app**: cuando publiques una nueva versión en el backend, la aplicación mostrará automáticamente un aviso en la barra superior para actualizarse en 1 toque.
3. **Uso 100% Offline**:
   - Puedes capturar tus gastos en la calle sin cobertura ni conexión. Se guardarán en la memoria local de tu teléfono y se transferirán automáticamente a tu base de datos en cuanto llegues a casa y te conectes a la Wi-Fi.

---


## 🧪 Verificación y Suite de Pruebas

El repositorio cuenta con una cobertura integral de pruebas deterministas e integración continua local:

- **Ejecutar la suite completa de pruebas (276 pruebas)**:
  ```powershell
  .\venv\Scripts\pytest -v
  ```
- **Comprobación de tipado estático (Pyright)**:
  ```powershell
  npx pyright src tests
  ```
- **Verificación de sintaxis Python**:
  ```powershell
  .\venv\Scripts\python -m compileall src tests
  ```

---

## ⚖️ Descargo de Responsabilidad (Legal Disclaimer)

Este software ha sido diseñado con fines exclusivamente **educativos, formativos y de organización financiera personal**. Ni los cálculos de ratios contables, ni las alertas de salvaguarda, ni las síntesis generadas por los modelos de lenguaje (Google Gemini) o el Comité Asesor Multiagente (LangGraph) constituyen asesoramiento financiero regulado bajo la normativa **MiFID II** o recomendaciones de inversión vinculantes emitidas por entidades supervisadas (CNMV / SEC). 

Toda inversión en activos financieros conlleva riesgo de pérdida parcial o total del capital. El usuario es el único y exclusivo responsable de sus decisiones patrimoniales.

---

## 📄 Licencia

Este proyecto está bajo la licencia MIT. Consulta el archivo [LICENSE](LICENSE) para más detalles.