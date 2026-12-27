# 🏭 SynthDataFactory

[![CI](https://github.com/JesusRosaB/SynthDataFactory/actions/workflows/ci.yml/badge.svg)](https://github.com/JesusRosaB/SynthDataFactory/actions/workflows/ci.yml)
[![Licencia: MIT](https://img.shields.io/badge/licencia-MIT-green.svg)](LICENSE)
[![Versión](https://img.shields.io/badge/versi%C3%B3n-3.0.1-blue.svg)](CHANGELOG.md)

[🇪🇸 Español](README.md) | [🇬🇧 English](README.en.md)

![Demo: registro, diseño del esquema, lanzamiento, progreso y descarga del fichero generado](docs/assets/es/hero.gif)

**Generador open source de datos sintéticos.**

**SynthDataFactory** es una plataforma Open Source, contenerizada y basada en eventos para generar datasets complejos, simular tráfico IoT y probar sistemas de Big Data en tiempo real.

> **v3.0.0 es la versión de endurecimiento y fiabilidad**: no añade tipos de datos ni conectores nuevos, sino que hace que lo que ya existía sea seguro de ejecutar y se comporte correctamente (contraseña obligatoria en Redis, secretos cifrados, protección SSRF, cuotas y límites de peticiones, ficheros de salida siempre válidos, estados honestos). Hay cambios que rompen compatibilidad: lee el [CHANGELOG](CHANGELOG.md) y las [notas de seguridad](docs/SECURITY.md) antes de actualizar una instalación existente.

---

## ⚡ Inicio rápido (60 segundos)

Necesitas [Docker](https://docs.docker.com/get-docker/) con Docker Compose v2 (`docker compose`) y `git`.

```bash
git clone https://github.com/JesusRosaB/SynthDataFactory.git
cd SynthDataFactory
cp .env.example .env
sed -i "s|^REDIS_PASSWORD=.*|REDIS_PASSWORD=$(openssl rand -hex 32)|" .env   # en macOS: sed -i '' ...
docker compose up -d --build
```

Abre **http://localhost**, pulsa **Crear cuenta** (usuario de 3+ caracteres, contraseña de 8+), diseña tu esquema y pulsa **LANZAR AHORA**.

<details>
<summary>Windows (PowerShell)</summary>

```powershell
git clone https://github.com/JesusRosaB/SynthDataFactory.git
cd SynthDataFactory
Copy-Item .env.example .env
(Get-Content .env) -replace '^REDIS_PASSWORD=.*', "REDIS_PASSWORD=$(python -c 'import secrets; print(secrets.token_hex(32))')" | Set-Content .env
docker compose up -d --build
```

</details>

![Terminal: clonar, crear .env, docker compose up y comprobar que la web responde (grabación renderizada con la salida real de los comandos)](docs/assets/install-terminal.gif)

*La animación es una grabación de terminal renderizada a partir de la salida real de estos comandos (las líneas de compilación de imágenes se resumen con una marca explícita).*

---

## 📋 Características Principales

Este no es un simple script de Python. Es una arquitectura de servicios contenerizados (Nginx, API, Redis y workers) pensada para ser fácil de usar y de escalar.

- **🎨 Diseño Visual No-Code**: Interfaz web (Vue.js + Bootstrap 5) para diseñar tus modelos de datos sin programar.

- **💾 Persistencia Inteligente**:
  - **Auto-guardado**: Tu configuración se guarda automáticamente en el navegador mientras trabajas.
  - **Plantillas Reutilizables**: Guarda, carga y duplica configuraciones con nombres personalizados.
  - **Exportar/Importar**: Comparte configuraciones entre equipos como archivos JSON.

- **📤 Multi-Salida (Sinks)**: 8 destinos:
  - **📂 Archivos** en 5 formatos: JSON, CSV, XML, TOML y TOON (descarga directa).
  - **🗄️ Bases de Datos**: PostgreSQL, MongoDB y MySQL.
  - **📡 IoT/Messaging**: MQTT, Kafka, RabbitMQ.
  - **🌐 Web**: HTTP Webhooks (POST).

- **🤖 Generación Inteligente**: 20 tipos de campo (ver la [tabla de tipos](#tipos-de-campo)), distribuciones ponderadas (p. ej. 80 % "OK", 20 % "Error"), rangos numéricos, series temporales sintéticas y porcentaje de nulos configurable por campo.

- **✨ Asistente IA (Groq)**: genera esquemas y sugiere sink/config desde lenguaje natural. Es **opcional** y requiere una API key propia (ver [AI_ASSISTANT.md](AI_ASSISTANT.md)); sin clave el botón no aparece.

- **⚡ Arquitectura No Bloqueante**: la API encola las simulaciones en Redis y un worker en segundo plano las ejecuta, así que la interfaz no se congela. Por defecto hay **un único worker** (una simulación se ejecuta a la vez, el resto espera en cola); para ejecutar varias en paralelo escala los workers (`docker compose up -d --scale backend-worker=3`). Cada usuario puede tener hasta 5 simulaciones activas (`SDF_MAX_CONCURRENT_PER_USER`).

- **🎛️ Control**: Start, Pause, Resume y Stop (con estado intermedio `stopping`), histórico y estadísticas.

- **🔐 Multi-Usuario**: registro/login con token y aislamiento por usuario de simulaciones, histórico y ficheros. Cuotas y límites de peticiones.

- **🏭 Modo Multi-Sensor**: simula flotas de dispositivos (1-50 desde la interfaz, hasta `SDF_MAX_DEVICES` = 10 000 desde la API) inyectando IDs únicos rotativos en `sensor_id`.

- **🔍 Vista Previa** y **✅ Validación** de la configuración antes de lanzar.

---

## 🏗️ Arquitectura

El sistema se compone de 4 servicios orquestados con Docker Compose:

- **Frontend (Nginx)**: sirve la UI (con sus dependencias incluidas, funciona sin Internet) y actúa como proxy inverso hacia la API.
- **API (FastAPI)**: recibe las órdenes, valida, aplica cuotas y gestiona los ficheros.
- **Redis**: broker de mensajería y almacenamiento de estado (protegido con contraseña, sin puerto publicado en el host).
- **Worker (Python RQ)**: ejecuta la generación y gestiona las conexiones (Kafka, MQTT, etc.).

```mermaid
graph LR
    User[👤 Usuario] -->|HTTP :80| Frontend[Nginx Frontend]
    Frontend -->|Proxy /api| API[FastAPI Backend]
    API -->|Encola Tareas| Redis[(Redis)]
    Redis -->|Consume Jobs| Worker[RQ Worker]
    Worker -->|Genera Datos| Sinks[📂 Files / 📡 Kafka / 🌐 HTTP / 🗄️ DB]
```

---

## 🚀 Instalación y Despliegue

### Requisitos Previos

- Docker con Docker Compose v2 (comando `docker compose`, no el antiguo `docker-compose`).
- `git`.
- Puertos **80** (web) y **8000** (API, solo en `127.0.0.1`) libres en tu máquina.

### Pasos

1. **Clonar el repositorio**:

```bash
git clone https://github.com/JesusRosaB/SynthDataFactory.git
cd SynthDataFactory
```

2. **Crear el fichero `.env`** (obligatorio: sin él `docker compose` falla con `required variable REDIS_PASSWORD is missing`):

```bash
cp .env.example .env                      # PowerShell: Copy-Item .env.example .env
```

   Genera una contraseña aleatoria para Redis y pégala en `REDIS_PASSWORD=` dentro de `.env`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

   `REDIS_PASSWORD` es la **única variable obligatoria**; todas las demás son opcionales y vienen comentadas con su valor por defecto en `.env.example`. El fichero `.env` está en `.gitignore`: no lo subas a git.

3. **Arrancar los servicios**:

```bash
docker compose up -d --build
```

4. **Acceder a la plataforma**: abre 👉 **http://localhost**

5. **Crear tu usuario**: no existen credenciales por defecto. Pulsa **Crear cuenta** en el modal de acceso; el registro te deja con la sesión iniciada. El usuario se normaliza a minúsculas y a los caracteres `[a-z0-9_-]` (mínimo 3), la contraseña debe tener al menos 8 caracteres, y los nombres que terminan en `-` seguido de 8 caracteres hexadecimales están reservados.

![Modal de registro de usuario](docs/assets/es/02-register.png)

La documentación interactiva de la API (Swagger UI en `/docs`, `/en/docs`; ReDoc en `/redoc`) carga sus recursos desde un CDN, así que esas páginas sí necesitan Internet; la aplicación web no.

### Cambiar los puertos

Si el puerto 80 (o el 8000) está ocupado, edita `docker-compose.yml` y cambia el lado izquierdo del mapeo, por ejemplo `"8080:80"` en el servicio `frontend` (la web pasa a estar en http://localhost:8080) o `"127.0.0.1:8001:8000"` en `backend-api`. Después ejecuta `docker compose up -d`.

### Operación diaria

```bash
docker compose ps                               # estado de los servicios
docker compose logs -f backend-worker           # logs del worker (también: backend-api, frontend, redis)
docker compose up -d --scale backend-worker=3   # 3 workers = hasta 3 simulaciones a la vez
docker compose down                             # parar (conserva datos); añade -v para borrar también Redis
```

Tras cambiar `.env` ejecuta `docker compose up -d` (un simple `restart` **no** relee `.env`).

---

## 🔒 Configuración y Seguridad

Todas las variables se definen en `.env` (plantilla: [.env.example](.env.example)). Vacío = valor por defecto. Detalle completo del modelo de seguridad y de sus límites: [docs/SECURITY.md](docs/SECURITY.md).

| Variable | Por defecto | Descripción |
|---|---|---|
| `REDIS_PASSWORD` | **obligatoria** | Contraseña de Redis (`requirepass` y clientes) |
| `GROQ_API_KEY` | vacía | Activa el Asistente IA |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Modelo de Groq que usa el Asistente IA (vacía = por defecto) |
| `SDF_SECRET_KEY` | fichero autogenerado | Clave Fernet para cifrar secretos de los sinks |
| `SDF_SECRET_KEY_FILE` | `data_output/.sdf_secret_key` | Dónde se guarda la clave autogenerada |
| `AUTH_TOKEN_TTL_SECONDS` | 604800 (7 días) | Vida del token de sesión |
| `SDF_BLOCK_PRIVATE_TARGETS` | `true` (compose) | Rechaza destinos HTTP en loopback/redes privadas |
| `SDF_MAX_RECORDS` | 10000000 | Registros por simulación |
| `SDF_MAX_DEVICES` | 10000 | Dispositivos por simulación |
| `SDF_MAX_CONCURRENT_PER_USER` | 5 | Simulaciones activas por usuario |
| `SDF_MAX_USER_STORAGE_MB` | 2048 | Almacenamiento de salida por usuario. No hay endpoint de borrado: para liberar cuota, borra ficheros de `data_output/` en el host (los nombres llevan el prefijo `{owner_key}__`) |
| `SDF_JOB_TIMEOUT_SECONDS` | 86400 | Timeout del job (`registros × delay` debe caber) |
| `SDF_MAX_CONSECUTIVE_ERRORS` | 20 | Errores seguidos del sink antes de fallar |
| `SDF_HEARTBEAT_STALE_SECONDS` | 30 | Sin latido del worker = simulación en `error` |
| `SDF_LOGIN_RATE_LIMIT` | 5 | Intentos de login por minuto (IP + cuenta) |
| `SDF_REGISTER_RATE_LIMIT` | 10 | Registros por hora y IP |
| `SDF_DOWNLOAD_TOKEN_RATE_LIMIT` | 60 | Tokens de descarga por minuto y usuario |
| `SDF_AI_RATE_LIMIT` | 10 | Peticiones IA por minuto y usuario |
| `SDF_LOG_LEVEL` / `SDF_LOG_TRACEBACKS` | `INFO` / desactivado | Registro de logs |

Puntos clave:

- Los secretos de los sinks (contraseñas, URIs, URLs HTTP) se cifran con Fernet antes de guardarse. **Haz copia de `data_output/.sdf_secret_key`** (o fija `SDF_SECRET_KEY`): si se pierde, los secretos guardados no se pueden descifrar.
- El puerto de la API (8000) solo se publica en `127.0.0.1`. Usa el frontend (puerto 80) o un proxy inverso que **sobrescriba** `X-Real-IP`. No hay TLS: para algo más que localhost pon un proxy con HTTPS delante.
- Los límites de peticiones se aplican por la IP que ve la API; detrás del proxy de Docker todas las conexiones del host pueden parecer una sola IP (ver [docs/SECURITY.md](docs/SECURITY.md)).
- **Descargas**: el botón pide un token de un solo uso (60 s, ligado a usuario y fichero); el token de sesión nunca va en la URL.
- Al detener una simulación pasa por `stopping`; `stopped` solo aparece cuando el fichero ya está cerrado y completo.
- Limitaciones conocidas (inyección de fórmulas en CSV, DNS rebinding, contenedores como root con `./backend` montado en lectura/escritura, sinks no HTTP sin filtro SSRF...): [docs/SECURITY.md](docs/SECURITY.md). Para reportar una vulnerabilidad: [SECURITY.md](SECURITY.md).

---

## 📖 Guía de Uso

### 0. Acceso de Usuario

- Crea cuenta o inicia sesión desde el modal inicial o la barra superior.
- Las simulaciones, el histórico y las descargas quedan aisladas por usuario.

![Pantalla principal tras iniciar sesión: configuración global, selector de destino y diseñador de esquema](docs/assets/es/03-main-config.png)

### 1. Configuración Global

- **Nombre**: identificador de la tarea (se usa en el nombre del fichero).
- **Registros**: cuántas filas/mensajes generar.
- **Delay**: espera en segundos entre mensajes (0 = máxima velocidad). Úsalo para que el progreso sea visible o para simular cadencia real.
- **Dispositivos**: si pones > 1, se inyecta un campo `sensor_id` (y `firmware_ver`) que rota entre IDs virtuales.

💡 Tu configuración se guarda automáticamente: si recargas la página, todo sigue como lo dejaste.

### 2. Elegir Destino (Sink)

- **File**: se guarda en el servidor y se descarga desde la pestaña *Archivos*. JSON, CSV, XML, TOML y TOON.
- **MQTT**: Host y Topic (el puerto, 1883 por defecto, solo se puede cambiar vía API: la interfaz no tiene campo de puerto MQTT). **Kafka**: Bootstrap Servers y Topic. **RabbitMQ**: Host y Queue.
- **HTTP**: URL del endpoint (POST del JSON). Con `SDF_BLOCK_PRIVATE_TARGETS=true` (por defecto) no se permiten destinos locales/privados.
- **PostgreSQL** y **MySQL**: host, puerto, base de datos, usuario, password y tabla. **MongoDB**: URI, base de datos y colección.

### 3. Diseñar el Modelo (Schema)

Pulsa **+ Campo** y elige nombre y tipo. Cada campo admite un `% Null` para simular datos sucios.

![Animación: añadir campos al esquema (nombre, email, entero con rango, lista con pesos, fecha/hora y serie temporal)](docs/assets/es/schema-builder.gif)

![Constructor de esquema con seis campos configurados](docs/assets/es/04-schema-builder.png)

<a id="tipos-de-campo"></a>

#### Tipos de campo

Los datos realistas usan [Faker](https://faker.readthedocs.io/) con locale `es_ES`. Parámetros no indicados = valor por defecto. Todos los tipos aceptan `% Null` (0-100).

| Tipo (UI) | `type` | Parámetros | Resultado |
|---|---|---|---|
| Entero | `int` | `min` (0), `max` (100) | Entero uniforme en `[min, max]` |
| Decimal | `float` | `min` (0), `max` (100) | Decimal uniforme con 2 decimales |
| Nombre Persona | `name` | - | Nombre completo |
| Email | `email` | - | Dirección de email |
| Ciudad / País | `city` / `country` | - | Nombre de ciudad / país |
| Teléfono | `phone` | - | Número de teléfono |
| Dirección | `address` | - | Dirección postal en una línea |
| Empresa / Profesión | `company` / `job` | - | Nombre de empresa / puesto |
| IP Address | `ip_address` | - | IPv4 |
| Latitud / Longitud | `latitude` / `longitude` | - | Coordenada con 6 decimales |
| Tarjeta Crédito | `credit_card` | - | Número ficticio |
| IBAN | `iban` | - | IBAN ficticio |
| URL | `url` | - | URL |
| Lista Opciones | `choice` | `options` (lista), `weights` (opcional, misma longitud) | Elige una opción; con pesos `0.7,0.2,0.1` la primera sale el 70 % de las veces (sin pesos válidos, uniforme) |
| Fecha/Hora | `datetime` | - | Instante de generación, ISO 8601 UTC |
| UUID | `uuid` | - | UUID v4 |
| Serie Temporal | `timeseries` | `base_value` (50), `trend_slope` (0), `seasonal_amplitude` (0), `seasonal_period` (10), `noise_level` (0) | `base + pendiente·paso + amplitud·sen(2π·paso/periodo) + ruido` |

Además, cada fila incluye automáticamente `_timestamp` (UTC).

🔍 **Vista Previa**: antes de lanzar, pulsa *Vista Previa* para ver un objeto JSON de ejemplo (una sola muestra generada en el navegador, no filas reales).

![Modal de vista previa con un objeto JSON de ejemplo](docs/assets/es/05-preview.png)

### 4. Gestión de Plantillas

1. Diseña tu configuración (pasos 1-3).
2. En la pestaña **Plantillas** pulsa **Guardar Plantilla** y ponle nombre.
3. Haz clic en una plantilla para cargarla; también puedes **Duplicar** 📋, **Eliminar** 🗑️, **Exportar** 💾 (JSON) e **Importar** 📤.

![Pestaña Plantillas con una plantilla guardada](docs/assets/es/08-templates.png)

### 5. Lanzar y Monitorizar

1. Pulsa **LANZAR AHORA**. Se valida la configuración y se aplican las cuotas.
2. El progreso aparece en tiempo real en la pestaña **Activas**.
3. Puedes **pausar**, **reanudar** o **detener** la simulación.
4. Si el destino es *File*, el fichero aparece en **Archivos** al terminar y se descarga con un clic.

![Simulación en ejecución con barra de progreso en la pestaña Activas](docs/assets/es/06-running.png)

![Animación: lanzar, pausar, reanudar y detener una simulación](docs/assets/es/run-control.gif)

---

## 🎯 Interfaz

El sidebar tiene **5 pestañas**:

1. **🎬 Activas**: simulaciones en curso, progreso en tiempo real, pausa/reanudación/parada.
2. **📑 Plantillas**: configuraciones guardadas, con acciones de cargar, duplicar, eliminar, exportar e importar.
3. **📊 Dashboard**: totales de simulaciones y registros, duración media y distribución por estado y formato.
4. **📁 Archivos**: ficheros generados, con descarga directa.
5. **🕘 Histórico**: últimas simulaciones con estado final, duración, volumen y formato.

| Dashboard | Archivos | Histórico |
|---|---|---|
| ![Dashboard con métricas agregadas](docs/assets/es/10-dashboard.png) | ![Pestaña Archivos con un fichero descargable](docs/assets/es/09-files.png) | ![Pestaña Histórico](docs/assets/es/11-history.png) |

---

## 🔌 API

Todo lo que hace la interfaz se puede hacer por API. Swagger UI: `http://localhost/docs` (ES) y `http://localhost/en/docs` (EN); ReDoc: `http://localhost/redoc`.

![Swagger UI de la API](docs/assets/es/12-swagger.png)

Ejemplo mínimo con `curl`:

```bash
TOKEN=$(curl -s -X POST http://localhost/api/auth/register -H 'Content-Type: application/json' \
  -d '{"username":"apiuser","password":"una-clave-larga"}' | python -c "import sys,json; print(json.load(sys.stdin)['token'])")

curl -s -X POST http://localhost/api/simulation/start -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"simulation_name":"demo_api","total_records":100,"target_type":"file","file_format":"csv",
       "schema_fields":[{"name":"nombre","type":"name"},{"name":"edad","type":"int","min":18,"max":65}]}'
```

---

## 🤖 Asistente IA (opcional)

Con una `GROQ_API_KEY` válida aparece el botón **Asistente IA** y `/api/ai/generate-schema` genera esquemas desde lenguaje natural. La clave es opcional y se define con `GROQ_API_KEY` (el modelo se puede cambiar con `GROQ_MODEL`); sin clave el botón simplemente no se muestra.

![Animación: abrir el asistente IA, escribir una descripción, generar y ver el esquema cargado en el constructor](docs/assets/es/ai-assistant.gif)

| | |
|---|---|
| ![Modal del asistente IA](docs/assets/es/13-ai-assistant.png) | ![Esquema generado por la IA cargado en el constructor](docs/assets/es/14-ai-result.png) |

 Guía de configuración, ejemplos y solución de problemas: [AI_ASSISTANT.md](AI_ASSISTANT.md) ([English](AI_ASSISTANT.en.md)).

---

## 🛠️ Desarrollo Local

### Estructura de Carpetas

```
SynthDataFactory/
├── docker-compose.yml
├── .env.example            # plantilla de variables de entorno
├── LICENSE  CHANGELOG.md  SECURITY.md
├── AI_ASSISTANT.md  AI_ASSISTANT.en.md
├── .github/workflows/ci.yml  # lint + tests
├── docs/
│   ├── SECURITY.md         # modelo de seguridad y límites
│   └── assets/             # capturas, GIFs y scripts para regenerarlos (capture/)
├── data_output/            # ficheros generados (montado en API y worker)
├── backend/
│   ├── main.py             # API (FastAPI)
│   ├── worker.py           # ejecución de simulaciones (RQ)
│   ├── config.py  limits.py  i18n.py  logging_setup.py  redis_client.py
│   ├── core/               # generator, sinks, state, quotas, heartbeat, redaction, ai_schema
│   ├── security/           # passwords, secretbox, ssrf, ratelimit, paths
│   └── tests/              # pytest (unitarios + integration/ con testcontainers)
└── frontend/
    ├── src/                # index.html, app.js y vendor/ (Vue, Bootstrap, iconos)
    └── nginx.conf          # proxy inverso, cabeceras de seguridad y CSP
```

Los volúmenes de Docker montan `./backend` en los contenedores, de modo que los cambios en Python se aplican al reiniciar (`docker compose restart backend-api backend-worker`); para nuevas dependencias hay que reconstruir.

### Comandos Útiles

```bash
docker compose down && docker compose build --no-cache && docker compose up -d   # reconstruir
docker compose logs -f                      # todos los logs
docker compose logs -f backend-worker       # un servicio
```

### Tests

```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
ruff check . && ruff format --check .
pytest                                      # los tests de integration/ necesitan Docker
```

### Regenerar capturas y GIFs

Los scripts están en [docs/assets/capture/](docs/assets/capture/README.md).

---

## 🆕 Novedades: v3.0.0

Versión de **endurecimiento y fiabilidad** (detalle y notas de actualización desde 2.x en el [CHANGELOG](CHANGELOG.md)):

- **Seguridad**: argon2id para contraseñas, secretos de sinks cifrados, protección SSRF en el sink HTTP, tokens de descarga de un solo uso, Redis con contraseña y sin puerto expuesto, cabeceras de seguridad y CSP, vendorización de las dependencias del frontend.
- **Límites**: cuotas por usuario (registros, dispositivos, concurrencia, almacenamiento) y límites de peticiones en login, registro, descargas e IA.
- **Corrección**: ficheros JSON/CSV/XML/TOML/TOON siempre válidos, estado final honesto (una ejecución donde todo falla acaba en `error`), `stopped` solo con el fichero cerrado, latido del worker y timeouts.
- **Operación**: escalado de workers con `--scale`, logs con redacción de secretos, CI y tests de integración.
- **Rompe compatibilidad**: `REDIS_PASSWORD` obligatoria, API solo en `127.0.0.1`, descargas con token, destinos HTTP privados bloqueados por defecto. Ver [CHANGELOG](CHANGELOG.md#300---2026-12-27).

Las versiones anteriores, v2.0 ("Collaborative Data Ops": multiusuario, sinks de PostgreSQL/MongoDB/MySQL, dashboard e histórico, pausa/reanudación, asistente IA, formato TOON y series temporales) y v1.0 (primera versión: plantillas, auto-guardado, exportar/importar, vista previa, pesos, Swagger bilingüe), están resumidas en el CHANGELOG.

---

## 💡 Casos de Uso

### 1. Testing de Sistemas Big Data

```
Registros: 1.000.000 · Sink: Kafka · Esquema: user_id, action, revenue
```

### 2. Simulación de Flota IoT

```
Registros: 10.000 · Dispositivos: 50 (UI) · Delay: 5 s · Sink: MQTT
Esquema: temperatura, humedad, bateria, gps_lat, gps_lon
```

### 3. Datos de Prueba para Desarrollo

```
Registros: 5.000 · Sink: File (CSV) · Esquema: nombre, email, ciudad, edad, suscripcion
```

### 4. Load Testing de APIs

```
Registros: 100.000 · Delay: 0 · Sink: HTTP Webhook · Esquema: request_id, endpoint, method, payload
```

---

## 🤝 Contribución

¡Las Pull Requests son bienvenidas!

1. Haz un **Fork** del proyecto.
2. Crea tu rama (`git checkout -b feature/AmazingFeature`).
3. Haz commit de tus cambios (`git commit -m 'Add some AmazingFeature'`).
4. Push a la rama (`git push origin feature/AmazingFeature`).
5. Abre una **Pull Request** (el CI ejecuta lint y tests).

### Ideas para el futuro

- 🔌 Más conectores (S3, ClickHouse, Redis Streams...).
- 🔐 RBAC avanzado (roles/permisos) y SSO.
- 🎲 Tipos de datos estructurados (JSON anidado, arrays).
- 🧱 Imágenes sin root y UI precompilada (CSP sin `unsafe-eval`).

---

## 📄 Licencia

Distribuido bajo la licencia MIT. Ver [LICENSE](LICENSE).

---

## 🙏 Agradecimientos

- [Faker](https://faker.readthedocs.io/) - Generación de datos realistas
- [FastAPI](https://fastapi.tiangolo.com/) - Framework API moderno
- [Vue.js](https://vuejs.org/) - Framework JavaScript progresivo
- [Redis](https://redis.io/) - Almacenamiento en memoria
- [Python-RQ](https://python-rq.org/) - Background jobs

---

**Hecho con ❤️ y mucho ☕ Café.**
