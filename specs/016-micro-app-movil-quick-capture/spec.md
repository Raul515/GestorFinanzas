# Especificación 016: Micro-App Móvil Ligera "Quick-Capture" para Gastos Personales

## 1. Resumen Ejecutivo y Visión

Actualmente, el Gestor de Finanzas Personales se opera principalmente desde la interfaz web de escritorio en Streamlit (`http://localhost:8501`). Si bien Streamlit es excelente para el análisis patrimonial profundo, visualización anual y toma de decisiones estratégicas, resulta poco práctico cuando el usuario se encuentra fuera de casa (en un bar, restaurante, supermercado o gasolinera) y necesita registrar un gasto cotidiano de 2,50 € o 35,00 € en menos de 5 segundos.

El objetivo de la **Especificación 016** es desarrollar una **micro-aplicación móvil ultra-ligera y autónoma (*Quick-Capture*)**, diseñada con los siguientes pilares fundamentales:

1. **Ergonomía Transaccional Móvil (Captura en 5 Segundos)**:
   - Pantalla optimizada para uso con una sola mano en teléfonos móviles (360px - 450px de ancho).
   - Teclado numérico táctil de gran tamaño con botones de importes rápidos (`+1€`, `+2€`, `+5€`, `+10€`, `+20€`).
   - Carrusel de chips de acceso inmediato con las subcategorías de gasto más frecuentes del usuario (ej. *"☕ Café"*, *"🛒 Supermercado"*, *"🍽️ Restaurante"*, *"⛽ Gasolina"*, *"💊 Farmacia"*) más buscador predictivo instantáneo.
   - Guardado inmediato con feedback háptico (vibración corta) y reseteo del formulario en < 100 ms.
2. **Funcionamiento 100% Offline-First en la Calle**:
   - Operativa autónoma en la memoria local del teléfono (IndexedDB / LocalStorage) sin requerir conexión a internet ni acceso al servidor doméstico.
   - Cola interna de salida (*Outbox Queue*) que almacena las transacciones con identificadores únicos UUIDv4 idempotentes (`event_id`).
3. **Sincronización Directa por Wi-Fi Doméstica (Zero-Apps en el Móvil)**:
   - **Sin necesidad de instalar Syncthing en el móvil**: Al llegar a casa y conectarse a la red Wi-Fi local, la micro-app detecta automáticamente el backend en el PC (`http://<ip-pc>:8000`) y vuelca los gastos pendientes en un único lote atómico (`POST /api/mobile/sync`).
   - **Compatibilidad con Syncthing opcional**: Para entornos o usuarios que prefieran sincronización basada en carpetas compartidas, la app mantiene la capacidad de exportar e importar archivos JSON delta (`evt_mob_*.json`) en `sync/mobile/`.
4. **Despliegue Dual: PWA Instantánea + APK de Android**:
   - **Vía PWA (Instantánea en 1 clic)**: El backend FastAPI sirve la aplicación compilada en `http://<ip-pc>:8000/mobile/`. Se instala en la pantalla de inicio de Android (Chrome) o iPhone (Safari) con soporte offline total mediante Service Worker y Web Manifest.
   - **Vía APK de Android (GitHub Actions)**: Pipeline de integración continua en `.github/workflows/build-mobile-apk.yml` que compila el archivo `.apk` nativo mediante Capacitor en la nube y lo entrega listo para sideloading sin exigir la instalación de SDKs pesados en el ordenador local.
5. **Ámbito Acotado a Gastos Personales (MVP) con Arquitectura Extensible**:
   - Para este MVP se capturan exclusivamente **Gastos Personales** (`👤 Personal`), eliminando sobrecargas cognitivas.
   - El código se estructura de forma modular, preparando el soporte futuro para la **Economía del Hogar** (`👥 Hogar / Conjunto`) y vistas analíticas ligeras (`📊 Resumen`, `💬 Copiloto`) sin rehacer el núcleo.

---

## 2. Historias de Usuario (HU)

- **HU-1 (Anotar Gasto en 5 Segundos)**: Como usuario que acaba de pagar un café o el menú del día, quiero abrir la app en mi teléfono, teclear el importe, tocar el chip de la categoría y pulsar "Guardar" en menos de 5 segundos para no postergar ni olvidar el registro contable.
- **HU-2 (Captura Offline en la Calle)**: Como usuario que está en un comercio sin cobertura o fuera de la red de mi casa, quiero poder registrar gastos con normalidad, teniendo la certeza de que quedan guardados de forma segura en la memoria de mi teléfono.
- **HU-3 (Sincronización Automática al Llegar a Casa)**: Como usuario, quiero que al llegar a casa y conectarme a la Wi-Fi doméstica, la app detecte el ordenador y vuelque todos mis gastos pendientes a la base de datos sin tener que instalar aplicaciones secundarias en el móvil ni abrir la web del ordenador.
- **HU-4 (Instalación Inmediata como PWA)**: Como usuario con iPhone o Android, quiero poder escanear un código QR en la pantalla de mi ordenador y añadir la app a mi pantalla de inicio como una aplicación nativa en 10 segundos.
- **HU-5 (Descarga Directa de APK Android)**: Como usuario de Android que prefiere una app empaquetada, quiero poder descargar un archivo `.apk` compilado limpiamente desde GitHub Actions para instalarlo directamente en mi teléfono.
- **HU-6 (Protección contra Duplicados)**: Como usuario, quiero que si por un fallo de red un lote de gastos se reintenta varias veces, el sistema garantice que ninguna transacción se duplique en mi contabilidad.

---

## 3. Requerimientos Funcionales (RF)

### 3.1 Contratos y Esquemas Backend (`src/backend/domain/schemas/mobile.py`)

- **RF-1 (Esquemas Pydantic v2 de Transacción Móvil)**:
  - `MobileTransactionPayload`:
    - `event_id`: str (UUIDv4 obligatorio para deduplicación e idempotencia).
    - `scope`: str (por defecto `"PERSONAL"`, preparado para `"JOINT"` a futuro).
    - `amount`: float (estrictamente > 0).
    - `description`: str (concepto del gasto, 1-200 caracteres).
    - `date`: date (fecha contable, por defecto fecha local).
    - `subcategory_id`: int (ID de la subcategoría en la base de datos local).
    - `subcategory_name`: str (nombre descriptivo de la subcategoría para resiliencia).
    - `created_at_utc`: str (marca de tiempo ISO 8601 UTC de creación en el móvil).
  - `MobileSyncRequest`:
    - `device_id`: str (identificador del teléfono móvil emisor).
    - `transactions`: List[MobileTransactionPayload].
  - `MobileSyncResponse`:
    - `success`: bool.
    - `processed_count`: int.
    - `ignored_duplicates_count`: int.
    - `server_timestamp_utc`: str.
  - `MobileCatalogResponse`:
    - `device_id`: str (ID del host local).
    - `last_updated_utc`: str.
    - `personal_subcategories`: List[dict] (con id, name, category_id, category_name e `is_frequent` booleano).
    - `frequent_concepts`: List[str] (los 15 conceptos más repetidos en los últimos 3 meses).

### 3.2 Capa de Servicio Backend (`src/backend/services/mobile_sync_service.py`)

- **RF-2 (Generador y Caché del Catálogo Móvil)**:
  - Método `get_mobile_catalog(db: Session) -> MobileCatalogResponse`:
    - Recupera todas las subcategorías activas agrupadas por Necesidades Básicas (50%), Deseos (30%) y Ahorro e Inversión (20%).
    - Consulta las transacciones de los últimos 90 días para identificar las 6 subcategorías con mayor número de operaciones y marcarlas con `is_frequent = True` (para los chips rápidos del móvil).
    - Extrae los 15 conceptos más recurrentes para sugerencias de texto en el formulario móvil.
- **RF-3 (Ingesta Atómica y Deduplicación Idempotente)**:
  - Método `process_mobile_sync(db: Session, request: MobileSyncRequest) -> MobileSyncResponse`:
    - Inicia una transacción atómica en SQLite.
    - Para cada `item` en `request.transactions`:
      - Comprueba si el `event_id` ya fue procesado o si existe una transacción con idéntica fecha, subcategoría, importe y concepto exacto creado en la misma ventana temporal.
      - Si ya existe, se incrementa `ignored_duplicates_count` y se omite.
      - Si es nueva, se inserta una entidad `Transaction` (con fecha, subcategoría, importe, concepto).
    - Ejecuta `db.commit()` garantizando persistencia atómica.
    - Si ocurre un error, ejecuta `db.rollback()` e informa en los logs estructurados con nivel `logger.error` (Principio 13).
- **RF-4 (Soporte Opcional de Ingesta por Ficheros para Syncthing)**:
  - Método `process_mobile_inbox_folder(db: Session, inbox_dir: Path) -> int`:
    - Examina la carpeta `sync/mobile/inbox/`.
    - Lee e ingesta ficheros `evt_mob_*.json`, archivándolos tras su procesamiento en `sync/mobile/processed/` o `sync/mobile/error/`.

### 3.3 Endpoints REST de FastAPI (`src/backend/api/routers/mobile.py`)

- **RF-5 (Endpoints Móviles en `/api/mobile`)**:
  - `GET /api/mobile/catalog`: Retorna el catálogo completo con cabeceras de caché `ETag` / `Cache-Control`.
  - `POST /api/mobile/sync`: Recibe `MobileSyncRequest` y devuelve `MobileSyncResponse`.
  - `GET /api/mobile/status`: Retorna estado de salud del backend, fecha/hora del servidor y total de transacciones registradas hoy.
  - `POST /api/mobile/process-folder`: Disparador administrativo para forzar la lectura de la carpeta de sincronización física.

### 3.4 Interfaz de Usuario Móvil en `src/mobile/` (Vite + React 19 + TypeScript + Tailwind)

- **RF-6 (Pantalla de Captura Rápida de Gastos)**:
  - Formulario ultra-rápido:
    - Display de importe prominente en euros (`0,00 €`).
    - Teclado numérico táctil en pantalla optimizado para pulgares.
    - Fila de importes rápidos (`+1€`, `+2€`, `+5€`, `+10€`, `+20€`).
    - Chips horizontales táctiles con las subcategorías frecuentes (`☕ Café`, `🛒 Súper`, `🍽️ Menú`, `⛽ Gasolina`, `💊 Farmacia`).
    - Buscador desplegable modal para seleccionar cualquier otra subcategoría del catálogo.
    - Campo de concepto opcional con sugerencias rápidas.
    - Selector de fecha nativo (por defecto `Hoy`).
    - Botón de guardado grande `[⚡ Guardar Gasto]` que almacena en cola local y limpia el formulario inmediatamente (< 100 ms).
- **RF-7 (Persistencia Offline en el Teléfono)**:
  - Motor de almacenamiento en `IndexedDB` (con fallback transparente a `localStorage`).
  - Cada gasto guardado se encola con estado `PENDING_SYNC` y un UUIDv4 propio.
- **RF-8 (Motor de Sincronización Wi-Fi en el Móvil)**:
  - Comprobador periódico de conectividad (Network Information API / ping suave a `/api/mobile/status`).
  - Al detectar conexión con el backend doméstico, envía automáticamente el lote de gastos pendientes.
  - Indicador visual discreto de estado en la cabecera: `🟢 Sincronizado` o `🟠 3 pendientes`.
  - Botón manual de reintento `[🔄 Sincronizar Ahora]` para forzar el volcado en cualquier momento.
  - Opción de exportar los gastos en un archivo `.json` para copia de seguridad o transferencia manual.

### 3.5 Servidor Web PWA y Panel en Streamlit

- **RF-9 (Alojamiento PWA en FastAPI)**:
  - En `src/backend/api/main.py`: Montar la carpeta `src/mobile/dist` bajo `/mobile` utilizando `StaticFiles(directory=..., html=True)`.
  - Service Worker registrado para funcionamiento sin conexión y `manifest.json` con iconos y colores de tema (`#0f172a`).
- **RF-10 (Tarjeta del Companion Móvil en Streamlit)**:
  - En `src/frontend/app.py` (`⚙️ Ajustes y Sistema` -> `📱 Companion Móvil Quick-Capture`):
    - Detección de la IP local del ordenador en la red Wi-Fi (ej. `http://192.168.1.45:8000/mobile`).
    - Código QR renderizado en pantalla para escanear con la cámara del teléfono y abrir la micro-app en 1 segundo.
    - Enlace a la guía de instalación y enlace de descarga del APK compilado.
    - Visor con las últimas transacciones recibidas desde el móvil.

### 3.6 Mejoras de Productividad y Ergonomía Móvil (Fases 7 a 13)

- **RF-11 (Vista "Mi Mes" y Ejecución Presupuestaria 50/30/20)**:
  - Endpoint `GET /api/mobile/summary` que calcula en tiempo real el presupuesto del mes seleccionado, el gasto total, disponible y progreso en Necesidades (50%), Deseos (30%) y Ahorro (20%), junto con el estado del Fondo de Emergencia en meses cubiertos.
  - Endpoint `POST /api/mobile/budget` que permite reasignar importes presupuestarios por subcategoría desde el teléfono.
  - Pestaña `[📊 Mi Mes]` con interfaz interactiva y edición in-situ.

- **RF-12 (Auto-Actualizador In-App OTA para APK Android)**:
  - Endpoints `GET /api/mobile/version`, `GET /api/mobile/download-apk` y `POST /api/mobile/upload-apk`.
  - Detección automática al abrir la micro-app de nuevas versiones mediante comparación de `version_code`.
  - Banner táctil superior que permite actualizar el APK con 1 tap sin necesidad de reinstalar manualmente.
  - Panel de distribución en Streamlit para publicar nuevos APKs compilados.

- **RF-13 (Historial del Mes con Borrado Seguro Offline/Online)**:
  - Endpoint `DELETE /api/mobile/transactions/{identifier}` que resuelve tanto por `mobile_event_id` como por ID numérico de transacción.
  - Interfaz en `HistoryView` con botón `[🗑️]` y confirmación antes de eliminar.
  - Soporte offline: si no hay conexión con el servidor, el apunte se elimina inmediatamente de la pantalla y el borrado remoto se encola en `gestor_mobile_pending_deletes` para ejecutarse en el siguiente reintento.

- **RF-14 (Semáforo y Alerta Preventiva en Vivo para Techo de Presupuesto de Deseos)**:
  - Cálculo instantáneo en `QuickCaptureView` mientras el usuario teclea el importe: `projectedSpent = wants.spent + inputAmount`.
  - Semáforo reactivo: Verde (< 80%), Amarillo de advertencia (80% - 99.9%) y Rojo de límite superado (>= 100%) con cálculo del sobrecoste en euros antes de guardar.

- **RF-15 (Buscador Instantáneo de Gastos Históricos y Caché Offline)**:
  - Endpoints `GET /api/mobile/transactions/search` y `GET /api/mobile/transactions/history-cache`.
  - Búsqueda táctil a 0 ms sobre las transacciones locales y una caché histórica de 12 meses guardada en el dispositivo.
  - Posibilidad de extender la búsqueda a todo el histórico en el servidor con 1 tap si se está conectado.
  - Píldora `[ÚLTIMO]` para el pago más reciente y formato de fechas estrictamente en `DD/MM/AAAA`.

- **RF-16 (Captura con Foto del Ticket de Compra)**:
  - Botón `[📷 Foto Ticket]` en el formulario de captura.
  - Captura desde la cámara nativa del teléfono con compresión client-side en canvas (< 250 KB en formato JPEG/WebP).
  - Almacenamiento seguro en el servidor bajo `sync/mobile/receipts/` vinculado al `event_id`.

- **RF-17 (Captura de Ingresos Extraordinarios y Bizums)**:
  - Conmutador táctil `[🔴 Gasto | 🟢 Ingreso]` en el formulario de captura rápida.
  - Asignación directa como ingreso contable en el mes activo para registrar bizums recibidos o reembolsos en segundos.

- **RF-18 (Atajos Rápidos de Importe y Presets Frecuentes con Modo Híbrido y 1-Tap)**:
  - Carrusel horizontal deslizable de botones táctiles situado en la zona de acción ergonómica de `QuickCaptureView`.
  - Presets preconfigurados por defecto:
    - *☕ Café*: 1,50 €, concepto "Café".
    - *🍽️ Cena*: 20,00 €, concepto "Cena".
    - *🎬 Cine*: 5,50 €, concepto "Cine".
  - Mecanismo de Interacción Híbrida:
    - **Tap corto (< 500 ms)**: Precarga instantáneamente el importe, subcategoría y concepto en el formulario para permitir revisión, adjuntar foto de ticket o ajustar antes de guardar.
    - **Pulsación larga (long-press >= 500 ms)**: Guardado directo e inmediato (1-Tap real) con vibración háptica, feedback visual de carga progresiva durante la pulsación y Toast de confirmación con botón `[Deshacer]`.
  - Salvaguarda del Techo de Presupuesto de Deseos (30%):
    - Si el preset corresponde a la categoría de Deseos y su importe provocaría sobrepasar el techo presupuestario o ya está sobrepasado (semáforo rojo), la pulsación larga bloquea el guardado directo: precarga el formulario y muestra la alerta preventiva para que el usuario confirme voluntariamente.
  - Gestor de Presets Personalizables:
    - Botón de gestión táctil `[⚙️ Atajos]` para añadir nuevos atajos, modificar importes, cambiar subcategoría o eliminar presets.
    - Persistencia en el almacenamiento del cliente (`localStorage` bajo `gestor_mobile_quick_presets`).
  - Ergonomía y Micro-guía de Uso:
    - Indicador informativo visible en la interfaz: *"💡 Toca para rellenar · Mantén pulsado para guardar directo"*.

- **RF-19 (Hardening de Seguridad Integral y Blindaje de Acceso Post-Auditoría)**:
  - Fuga Cero de Credenciales: El endpoint público `GET /api/mobile/status` no debe retornar jamás el secreto maestro `pairing_token` en texto claro. Solo evaluará y reportará si la petición entrante está autenticada (`authenticated: True/False`).
  - Endpoint de Emparejamiento Administrativo: Se implementa `GET /api/mobile/admin/pairing-token` protegido para uso del panel Streamlit en el host o peticiones autenticadas.
  - Autenticación Obligatoria en Operaciones Sensibles: `POST /api/mobile/upload-apk` y `POST /api/mobile/process-folder` exigen de forma estricta el token de emparejamiento maestro mediante `verify_mobile_token`.
  - Prevención de XSS en PWA: La PWA monolítica estática (`dist/index.html`) escapa rigurosamente cualquier dato introducido por el usuario (`escapeHtml()`) antes de interpolarlo en el DOM vía `innerHTML` (`description`, `subcategory_name`, `concept`, `presets`, `searchQueryHist`).
  - Nombres Defensivos en Comprobantes: Si un `event_id` carece de caracteres alfanuméricos válidos, `save_receipt_file()` genera un identificador aleatorio criptográficamente seguro (`secrets.token_hex(8)`) para evitar colisiones en `receipt_.jpg`.

- **RF-20 (Optimización de Rendimiento, Sondeo Adaptativo y Eficiencia de I/O)**:
  - Sondeo adaptativo en el cliente móvil: ciclo de presencia periódico ampliado a 60s (frente a 15s), con suspensión automática cuando la ventana o pestaña móvil pasa a segundo plano (`document.visibilityState !== "visible"`).
  - Desacoplamiento de caché pesada: la descarga de los 12 meses históricos y catálogo completo se ejecuta únicamente en el arranque de la aplicación, al navegar a la pestaña de Historial/Buscador o de forma reactiva tras una mutación contable (`POST /sync` o `DELETE`), erradicando el ciclo voraz de serialización a `localStorage` cada 15 segundos.
  - Carga ansiosa relacional en SQLite: los métodos `get_historical_cache()` y `search_transactions()` aplican `joinedload(Transaction.subcategory).joinedload(Subcategory.category)` para reducir de $O(N)$ consultas individuales a una única consulta SQL unificada.
  - Agregación analítica delegada a base de datos: el cálculo de frecuencias y conceptos en `get_mobile_catalog()` se delega al motor SQL mediante `func.count()` y `GROUP BY`, evitando la instanciación de cientos de objetos ORM en la memoria RAM del servidor.
  - Eficiencia en worker de sincronización en disco: el worker en segundo plano de FastAPI (`run_periodic_mobile_sync_checker`) comprueba la existencia física de ficheros JSON en `sync/mobile/inbox/` antes de solicitar y abrir conexiones con `SessionLocal()`.
  - Memoización de credenciales en cliente web: `api_client.py` mantiene en memoria el token de emparejamiento activo evitando peticiones HTTP redundantes a `/api/mobile/status` antes de cada llamada de catálogo.

- **RF-21 (Configuración Dinámica de Servidor, Soporte APK y Detección de Red)**:
  - Soporte APK Nativo y Origen Desacoplado: La aplicación móvil no asume de forma estricta `window.location.origin` (que en Capacitor/Android resuelve a `https://localhost`), admitiendo una URL base configurable almacenada en `localStorage` (`gestor_mobile_server_url`).
  - Auto-captura desatendida: Si el usuario abre la app escaneando el código QR con un parámetro de servidor o desde un navegador web con IP de red, la URL se detecta y almacena automáticamente sin intervención manual.
  - Modal táctil de configuración: Interfaz accesible desde la cabecera para cambiar la dirección del servidor (IP:puerto) y token de emparejamiento, con botón de prueba en vivo que comprueba la respuesta del endpoint `/api/mobile/status` con timeout defensivo.
  - Paridad de Alto Rendimiento: Toda llamada de red en la PWA monolítica (`dist/index.html`) adopta la URL base configurada, preservando el ciclo adaptativo de 60s, la pausa en segundo plano y la carga diferida de datos pesados.

- **RF-22 (Resiliencia de Integración, Consistencia Temporal y Limpieza Física de Huérfanos - Fase 18)**:
  - Imputación Horaria Local Estricta: Registro y cálculo de fechas en la micro-app móvil bajo el huso horario local real (CET/CEST de España), evitando que compras nocturnas o de madrugada (00:00 - 02:00) sufran desfases de día o mes por serialización ingenua a UTC (`toISOString`).
  - Tipificación Coherente de Ingresos al Vuelo: Creación automática de subcategorías bajo la categoría de ingresos cuando `item.type == 'INCOME'`, garantizando que aportaciones o bizums extraordinarios nunca se clasifiquen como gastos de ocio en `Deseos (30%)`.
  - Salvaguarda contra `QuotaExceededError` en Almacenamiento Local: Captura preventiva de la excepción de cuota de `localStorage` tanto en React como en la PWA monolítica, liberando megabytes mediante el purgado defensivo de `receipt_base64` en transacciones ya sincronizadas con el servidor (`SYNCED`).
  - Cola Persistente de Borrados Offline (`PENDING_DELETES`): Mecanismo de persistencia local para eliminaciones solicitadas sin cobertura de red, aplicándolas atómicamente en el backend en la siguiente reconexión.
  - Mitigación de Colas Envenenadas (*Poisoned Queue*): Marcado automático con estado `SYNC_ERROR` ante rechazos HTTP 422 en lotes de sincronización para evitar bucles infinitos de reintento que drenen la batería del teléfono.
  - Eliminación Física de Tickets Huérfanos en Disco: Supresión inmediata y permanente del archivo físico en `sync/mobile/receipts/` al borrar una transacción vinculada (tanto desde el móvil como desde el panel de escritorio o repositorio SQLite).
  - Cómputo Total en Resumen Mensual: Integración contable de gastos sin subcategoría (`unassigned_spent`) en el total mensual y balance presupuestario de la vista `Mi Mes`.

- **RF-23 (Compatibilidad y Despliegue en Contenedores Docker - Fase 19)**:
  - Montaje y Despliegue de la PWA Compilada: Volumen montado de `src/mobile` en `docker-compose.yml` e instrucción `COPY src/mobile` en `images/backend/Dockerfile` para servir la PWA real compilada en `/mobile` en entornos contenerizados.
  - Soporte Universal de CORS: Configuración de `CORSMiddleware` en FastAPI (`allow_origins=["*"]`, `allow_headers=["*"]`) resolviendo de forma limpia las peticiones Preflight `OPTIONS` del APK nativo de Android (Capacitor) con cabeceras `X-Mobile-Pairing-Token`.
  - Propagación Dinámica de Servidor y Auto-Sincronización de Origen: Inclusión de parámetro `server=http://{local_ip}:8000` en el QR y detección automática de `window.location.origin` en la PWA para evitar el bloqueo con IPs obsoletas al cambiar de red Wi-Fi o router.
  - Aislamiento de Red Docker y Exclusión Estricta de Hotspot: Asignación de subred dedicada `172.28.199.0/24` en Docker Compose y exclusión explícita del rango Hotspot de iPhone (`172.20.10.0/24`) en el endpoint administrativo del pairing token para blindaje de seguridad (`SEC-01`).
  - Detección Dinámica de IP del PC y Ajuste Interactivo en Streamlit: Soporte de variable `HOST_IP` y panel desplegable en la interfaz con alerta de contenedor y recálculo en tiempo real de QR y URLs.

- **RF-24 (Soporte Dual HTTPS Opcional vía Tailscale Serve, Blindaje Proxy SEC-01 y Endurecimiento iOS WebKit)**:
  - Convivencia Dual HTTP/HTTPS: Soporte opcional de `MOBILE_PUBLIC_URL` (en `.env` / Docker y editable temporalmente por sesión en `mobile_view.py`) para URLs HTTPS como `tailscale serve --bg 8000`, manteniendo operativo el acceso `http://<IP_LOCAL>:8000/mobile/` para usuarios sin Tailscale.
  - Blindaje Proxy SEC-01: `_verify_admin_network_access` en `src/backend/api/routers/mobile.py` rechaza con `HTTP 403` cualquier petición a `/api/mobile/admin/*` que incluya cabeceras de proxy (`X-Forwarded-For`, `Forwarded`, `X-Real-IP`, `Tailscale-User-Login`, `Tailscale-User-Name`), impidiendo su exposición a través de túneles inversos.
  - Endurecimiento iOS WebKit y Mixed Content: `sanitizeForCache` en `src/mobile/public-pwa/sw.js` reconstruye respuestas marcadas como `redirected` antes de guardarlas en caché para Safari/Chrome iOS, y `ServerConfigModal.tsx` advierte sobre bloqueos *Mixed Content* si se introduce `http://` desde un origen `https://`.

- **RF-25 (Fondos y Huchas Personales en Móvil con Cola Offline FIFO — Post-Spec 018)**:
  - Consulta de Estado SSOT y Caché Offline: `GET /api/mobile/personal-funds` (protegido con `verify_mobile_token`) retorna `PersonalFundsOverviewResponse` desde `personal_funds_service.py`; el cliente móvil persiste caché local (`gestor_mobile_personal_funds_cache`) y proyecta visualmente transacciones locales pendientes y operaciones en cola FIFO mediante `offlineEngine.ts`.
  - Cola Offline FIFO e Idempotencia por `event_id`: Soporte para acciones `WITHDRAWAL`, `TRANSFER` y `CONFIG` (`target_amount`) ordenadas por `created_at_utc` vía `POST /api/mobile/personal-funds/sync`, más `PUT /api/mobile/personal-funds/{subcategory_id}/config` y `DELETE /api/mobile/personal-funds/movements/{identifier}`. La columna `mobile_event_id` en `PersonalFundMovement` garantiza idempotencia (`DUPLICATE`) y el procesamiento por ítem devuelve `ERROR` si hay saldo insuficiente (concurrencia PC ↔ Móvil) sin bloquear eventos posteriores ni entrar en reintentos infinitos (`SYNC_ERROR`).
  - Exportación e Ingesta Syncthing: `exporter.ts` incluye la cola pendiente de huchas (`fund_movements`) junto a `transactions` en el archivo JSON exportado, y `process_mobile_inbox_folder()` las procesa automáticamente en orden (primero transacciones, después huchas).
  - Interfaz Táctil (5ª Pestaña `Huchas`): Nueva pestaña en `NavigationBar` (`Captura | Buscar | Huchas | Historial | Mi Mes`) con tarjetas por bloque (*Ahorro* / *Deseos*), barras de progreso, aviso Principio 8 para *Fondo de Emergencia*, acciones de retirar, traspasar, editar meta y listado de movimientos con deshacer/descartar errores.

- **RF-26 (Selector Jerárquico Categoría → Subcategoría en Captura Rápida — Fase 22)**:
  - Diseño Híbrido (Propuesta C): En modo `EXPENSE`, `CategoryChips` incorpora un *segmented control* compacto de 3 bloques (`Necesidad | Deseo | Ahorro`) encima del carrusel horizontal filtrado **exclusivamente** por el bloque activo (ordenadas por `is_frequent` descendente y luego alfabéticamente). En modo `INCOME`, no se muestra la barra de 3 categorías (solo existe `Ingresos Netos`) y se listan únicamente sus subcategorías.
  - Estado Inicial y Selección Explícita (Opción 2b): Al abrir la app en modo gasto, el bloque inicial es siempre **`Deseos` (`WANTS`)** y `selectedSubcat` arranca en `null`. Al cambiar de bloque se limpia `selectedSubcat = null` hasta que el usuario seleccione explícitamente una subcategoría (evitando guardados accidentales); el refresco del catálogo no sobrescribe un `null` intencional y el botón principal indica `"Selecciona una subcategoría"` cuando ya hay importe pero falta subcategoría.
  - Paleta de Colores Móvil: Se mantiene la paleta actual de la app móvil (`Necesidad` = Esmeralda, `Deseo` = Ámbar, `Ahorro` = Índigo, `Ingreso` = Sky), centralizada en `EXPENSE_BLOCK_META` (`src/mobile/src/utils/categories.ts`).
  - Modal `"Ver todas"` con Pestañas y Búsqueda Global: En modo `EXPENSE`, muestra pestañas sincronizadas con el bloque activo (`Necesidad | Deseo | Ahorro`). Con buscador vacío filtra solo por la pestaña activa; con texto de búsqueda realiza **búsqueda global en las 3 categorías** mostrando junto a cada resultado una insignia con su bloque de pertenencia. Al elegir una subcategoría de otro bloque se sincroniza automáticamente `activeBlock`, y al pulsar `+` para crear subcategoría al vuelo se preselecciona el bloque activo.
  - Sincronización con Atajos 1-Tap y Agrupación en `ManagePresetsModal`: Al precargar un atajo rápido en `QuickCaptureView` se sincroniza `activeBlock` con la categoría de su subcategoría; en `ManagePresetsModal.tsx`, los desplegables de subcategoría (edición y alta de nuevo atajo) se agrupan con `<optgroup>` por los 3 bloques de gasto.
  - Actualización Automática PWA: Versión de la app actualizada a **`1.5.1`** (`code: 15`) y `CACHE_NAME` en `public-pwa/sw.js` incrementado a **`gestor-finanzas-mobile-v18`**, recompilando `src/mobile/dist/` (`npm run build:pwa`). Sin cambios requeridos en backend.

- **RF-27 (Rediseño Analítico de `Mi Mes` y Calendarios en App Móvil — Fases 23 y 24)**:
  - **Contrato Backend SSOT de Transacciones Mensuales (Fase 23)**:
    - `MobileMonthlySummaryResponse` (`GET /api/mobile/summary?month=YYYY-MM`) incorpora el campo retrocompatible `transactions: List[MobileHistoricalTransactionItem] = Field(default_factory=list)` con todas las transacciones reales del mes consultado (tanto de PC como de móvil), cargadas mediante `joinedload` en la misma consulta ya existente (0 queries adicionales en SQLite) y ordenadas por fecha descendente e `id` descendente.
    - Se mantiene operativo `POST /api/mobile/budget` en el backend por retrocompatibilidad con APKs anteriores, retirándose únicamente su exposición y edición en la interfaz móvil.
  - **Estructura de la Vista `Mi Mes` (Opción 1B — Fase 24)**:
    - Se retira de `MonthlySummaryView.tsx` la lista editable `"Presupuestos por Categoría"` (la edición de presupuestos queda exclusivamente en PC).
    - Orden vertical confirmado de `Mi Mes`:
      1. Cabecera con selector de mes (`◀`, `<select>`, `▶`, recarga).
      2. Tarjetas gemelas compactas (*Gastado Total / Ingresos* y *Disponible*).
      3. Bloque **Presupuesto 50/30/20** (3 barras horizontales conservadas por ahora encima del gráfico circular).
      4. **Gráfico Circular Interactivo (Donut)** por bloque (`Necesidades`, `Deseos`, `Ahorro`, `Sin Asignar`) + tarjeta contextual del sector seleccionado.
      5. **Calendario Mensual Global** con popover al pulsar un día marcado.
      6. Tarjeta del **Fondo de Seguridad**.
  - **Gráfico Circular Interactivo (Donut SVG) y Casos Borde**:
    - Representa el **Real Total del mes** (`MonthlyBudget + ∑ Transacciones`) con paleta móvil consistente: `Necesidades (50%)` Esmeralda (`#10B981`), `Deseos (30%)` Ámbar (`#F59E0B`), `Ahorro e Inversión (20%)` Índigo (`#6366F1`) y `Sin Asignar` Gris pizarra (`#64748B`).
    - Cuando `total_income > 0` y `total_spent <= total_income`, el 100 % equivale a los ingresos netos reales (`Necesidades + Deseos + Ahorro + Sin Asignar = 100 %`).
    - **Caso borde Déficit / Sin ingresos** (`total_spent > total_income` o `total_income == 0`): `Sin Asignar` desaparece (`0 €`, nunca negativo), el Donut reparte el 100 % proporcionalmente sobre `total_spent` y muestra un aviso en el centro (`Déficit: -X,XX €` o `Sin ingresos aún`). En meses vacíos (`0 €` ingresos y `0 €` gastos), anillo vacío con mensaje *"Sin movimientos en este mes"*.
    - **Interacción al pulsar un sector**:
      - `Necesidades`, `Deseos` o `Ahorro`: muestra tarjeta resumen debajo con importe real (€), % real sobre ingresos (vs objetivo 50 % / 30 % / 20 %) y botón **`Ver detalle →`**.
      - `Sin Asignar`: muestra resumen debajo con importe libre disponible, % sobre ingresos netos y recordatorio *"Disponible para ahorro o pautas en PC"*, **sin botón de detalle**.
  - **Calendario Mensual Global y Regla de Partidas Fijas (Opción 2A)**:
    - Cuadrícula mensual estándar **Lunes a Domingo** (`L M X J V S D`) sincronizada con el mes seleccionado.
    - Marca únicamente **transacciones reales con fecha** (`DD/MM/AAAA`); las partidas fijas presupuestadas en `MonthlyBudget > 0` sin fecha se reflejan mediante nota informativa clara (`📌 +X,XX € en partidas fijas presupuestadas este mes`) para garantizar cuadre exacto con el Donut.
    - **Indicadores visuales por día**: puntos coloreados por bloque (**Esmeralda** Necesidad, **Ámbar** Deseo, **Índigo** Ahorro, **Sky** Ingreso). *(Nota de diseño modificable: si tras uso real resulta más limpio visualmente, podrá conmutarse a puntos simples `🔴 Gasto` / `🟢 Ingreso`).*
    - Al pulsar un día con movimientos, se abre un popover / *bottom-sheet* (`DayTransactionsSheet`) con fecha en formato español **`DD/MM/AAAA`** (Principio 13), resumen del día (`+Ingresos`, `-Gastos`), listado completo de movimientos y acceso al visor de foto del ticket (`ReceiptViewerModal`) si existe.
  - **Vista Multi-Pantalla de Detalle por Categoría con *Swipe* (3 Pantallas)**:
    - Accesible desde **`Ver detalle →`** del sector pulsado (`Necesidades`, `Deseos` o `Ahorro`), con cabecera (`← Volver`, bloque y mes), gesto horizontal táctil (*swipe*) y pestañas superiores clicables:
      1. **📅 Calendario del Bloque**: calendario mensual (L–D) marcando los días con gastos de esa categoría (Opción 2A: aviso de partidas fijas presupuestadas si `budgeted_amount > 0`) y listado de movimientos del día pulsado con visor de ticket.
      2. **📈 Evolución del Mes (Gráfico Lineal SVG — Opción 2C)**: curva **acumulada día a día** del 1 al día actual (o fin de mes en meses pasados), arrancando en el Día 1 desde el importe fijo presupuestado (`MonthlyBudget`) para coincidir al céntimo con el Donut, con **línea horizontal punteada de referencia** en el objetivo del bloque (50 % / 30 % / 20 %), tooltip táctil (`DD/MM/AAAA` e importe) y selector rápido **`Acumulado | Diario`**.
      3. **🧩 Desglose y Métricas**: ranking de subcategorías del bloque ordenadas por importe real (diferenciando fijo presupuestado vs transacciones) y KPIs complementarios (nº de movimientos, gasto medio diario, día de mayor gasto, comparativa vs mes anterior si hay caché y proyección a fin de mes en el mes en curso).
  - **Motor Offline, Deduplicación y Actualización PWA**:
    - Funciones puras en `src/mobile/src/utils/monthlyAnalytics.ts` que combinan `summary.transactions` (caché mensual) con fallback a `historyCache` + `transactions` (`PENDING_SYNC`), deduplicando por `mobile_event_id`.
    - Versión de la app actualizada a **`1.5.2`** (`code: 16`) y `CACHE_NAME` en `public-pwa/sw.js` incrementado a **`gestor-finanzas-mobile-v19`**, recompilando `src/mobile/dist/` (`npm run build:pwa`).

---

## 4. Requerimientos No Funcionales y Restricciones Técnicas

1. **Rendimiento de la App Móvil**:
   - Tiempo de carga inicial (Time-to-Interactive) inferior a 300 ms.
   - Tiempo total para registrar un gasto habitual: < 5 segundos.
2. **Privacidad y Soberanía de Datos (Constitución Principio 10)**:
   - Todo el flujo de datos transcurre de forma 100% local dentro de la red Wi-Fi de la vivienda o mediante archivos cifrados. Ningún dato viaja a servidores externos o nubes de terceros.
3. **Paridad de Código e Idioma (AGENTS.md Directriz 7)**:
   - Todo el código backend, contratos, endpoints y variables en inglés (`MobileTransactionPayload`, `MobileSyncService`, `/api/mobile/sync`).
   - Toda la interfaz móvil, documentación y mensajes al usuario 100% en español.
4. **Idempotencia Absoluta**:
   - Cada movimiento emitido por el teléfono cuenta con un UUIDv4 generado en el momento del guardado. Ningún fallo o reintento de sincronización puede provocar un doble apunte contable.
