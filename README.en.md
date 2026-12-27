# 🏭 SynthDataFactory

[![CI](https://github.com/JesusRosaB/SynthDataFactory/actions/workflows/ci.yml/badge.svg)](https://github.com/JesusRosaB/SynthDataFactory/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-3.0.1-blue.svg)](CHANGELOG.md)

[🇪🇸 Español](README.md) | [🇬🇧 English](README.en.md)

![Demo: register, design the schema, launch, watch progress and download the generated file](docs/assets/en/hero.gif)

**Open source synthetic data generator.**

**SynthDataFactory** is an Open Source, containerized, event-driven platform to generate complex datasets, simulate IoT traffic, and test Big Data systems in real-time.

> **v3.0.0 is the hardening and reliability release**: it adds no new data types or connectors; it makes what already existed safe to run and correct (mandatory Redis password, encrypted secrets, SSRF protection, quotas and rate limits, always-valid output files, honest states). It contains breaking changes: read the [CHANGELOG](CHANGELOG.md) and the [security notes](docs/SECURITY.md) before upgrading an existing installation.

*The screenshots show the Spanish UI (the default); the **EN** button in the top bar switches the interface to English.*

---

## ⚡ Quick start (60 seconds)

You need [Docker](https://docs.docker.com/get-docker/) with Docker Compose v2 (`docker compose`) and `git`.

```bash
git clone https://github.com/JesusRosaB/SynthDataFactory.git
cd SynthDataFactory
cp .env.example .env
sed -i "s|^REDIS_PASSWORD=.*|REDIS_PASSWORD=$(openssl rand -hex 32)|" .env   # on macOS: sed -i '' ...
docker compose up -d --build
```

Open **http://localhost**, click **Crear cuenta** (create account; username 3+ characters, password 8+), design your schema and click **LANZAR AHORA** (launch now).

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

![Terminal: clone, create .env, docker compose up and check the web answers (terminal recording rendered from the real output of the commands)](docs/assets/install-terminal.gif)

*The animation is a terminal recording rendered from the real output of these commands (image build lines are summarised with an explicit marker).*

---

## 📋 Key Features

This is not just a simple Python script. It is a containerised multi-service architecture (Nginx, API, Redis and workers) designed to be easy to use and to scale.

- **🎨 No-Code Visual Design**: Web interface (Vue.js + Bootstrap 5) to design your data models without coding.

- **💾 Smart Persistence**:
  - **Auto-save**: Your configuration is saved automatically in the browser as you work.
  - **Reusable Templates**: Save, load, and duplicate configurations with custom names.
  - **Export/Import**: Share configurations between teams as JSON files.

- **📤 Multi-Output (Sinks)**: 8 destinations:
  - **📂 Files** in 5 formats: JSON, CSV, XML, TOML and TOON (direct download).
  - **🗄️ Databases**: PostgreSQL, MongoDB and MySQL.
  - **📡 IoT/Messaging**: MQTT, Kafka, RabbitMQ.
  - **🌐 Web**: HTTP Webhooks (POST).

- **🤖 Intelligent Generation**: 20 field types (see the [types table](#field-types)), weighted distributions (e.g. 80% "OK", 20% "Error"), numeric ranges, synthetic time series and a configurable null percentage per field.

- **✨ AI Assistant (Groq)**: generates schemas and suggests sink/config from natural language. It is **optional** and needs your own API key (see [AI_ASSISTANT.en.md](AI_ASSISTANT.en.md)); without a key the button does not appear.

- **⚡ Non-Blocking Architecture**: the API queues simulations in Redis and a background worker runs them, so the UI never freezes. By default there is **a single worker** (one simulation runs at a time, the rest wait in the queue); to run several in parallel scale the workers (`docker compose up -d --scale backend-worker=3`). Each user can have up to 5 active simulations (`SDF_MAX_CONCURRENT_PER_USER`).

- **🎛️ Control**: Start, Pause, Resume and Stop (with an intermediate `stopping` state), history and statistics.

- **🔐 Multi-User**: register/login with token and per-user isolation of simulations, history and files. Quotas and rate limits.

- **🏭 Multi-Sensor Mode**: simulate device fleets (1-50 from the UI, up to `SDF_MAX_DEVICES` = 10,000 through the API) injecting rotating unique IDs in `sensor_id`.

- **🔍 Preview** and **✅ Validation** of the configuration before launching.

---

## 🏗️ Architecture

The system is made of 4 services orchestrated by Docker Compose:

- **Frontend (Nginx)**: serves the UI (its dependencies are bundled, it works offline) and acts as a reverse proxy to the API.
- **API (FastAPI)**: receives orders, validates, applies quotas and manages files.
- **Redis**: message broker and state store (password protected, no port published on the host).
- **Worker (Python RQ)**: runs the generation and manages the connections (Kafka, MQTT, etc.).

```mermaid
graph LR
    User[👤 User] -->|HTTP :80| Frontend[Nginx Frontend]
    Frontend -->|Proxy /api| API[FastAPI Backend]
    API -->|Queues Tasks| Redis[(Redis)]
    Redis -->|Consumes Jobs| Worker[RQ Worker]
    Worker -->|Generates Data| Sinks[📂 Files / 📡 Kafka / 🌐 HTTP / 🗄️ DB]
```

---

## 🚀 Installation and Deployment

### Prerequisites

- Docker with Docker Compose v2 (the `docker compose` command, not the old `docker-compose`).
- `git`.
- Ports **80** (web) and **8000** (API, `127.0.0.1` only) free on your machine.

### Steps

1. **Clone the repository**:

```bash
git clone https://github.com/JesusRosaB/SynthDataFactory.git
cd SynthDataFactory
```

2. **Create the `.env` file** (mandatory: without it `docker compose` fails with `required variable REDIS_PASSWORD is missing`):

```bash
cp .env.example .env                      # PowerShell: Copy-Item .env.example .env
```

   Generate a random Redis password and paste it after `REDIS_PASSWORD=` inside `.env`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

   `REDIS_PASSWORD` is the **only required variable**; all others are optional and listed commented out with their defaults in `.env.example`. `.env` is git-ignored: never commit it.

3. **Start the services**:

```bash
docker compose up -d --build
```

4. **Open the platform**: go to 👉 **http://localhost**

5. **Create your user**: there are no default credentials. Click **Crear cuenta** (create account) in the access modal; registering also logs you in. The username is normalised to lowercase and to the characters `[a-z0-9_-]` (minimum 3), the password must be at least 8 characters, and names ending in `-` followed by 8 hexadecimal characters are reserved.

![User registration modal](docs/assets/en/02-register.png)

The interactive API documentation (Swagger UI at `/docs`, `/en/docs`; ReDoc at `/redoc`) loads its assets from a CDN, so those pages do need Internet access; the web application does not.

### Changing ports

If port 80 (or 8000) is busy, edit `docker-compose.yml` and change the left side of the mapping, for example `"8080:80"` on the `frontend` service (the web is then at http://localhost:8080) or `"127.0.0.1:8001:8000"` on `backend-api`. Then run `docker compose up -d`.

### Day-to-day operation

```bash
docker compose ps                               # service status
docker compose logs -f backend-worker           # worker logs (also: backend-api, frontend, redis)
docker compose up -d --scale backend-worker=3   # 3 workers = up to 3 simulations at once
docker compose down                             # stop (keeps data); add -v to also wipe Redis
```

After changing `.env` run `docker compose up -d` (a plain `restart` does **not** re-read `.env`).

---

## 🔒 Configuration and Security

All variables are set in `.env` (template: [.env.example](.env.example)). Empty = default. Full security model and its limits: [docs/SECURITY.md](docs/SECURITY.md).

| Variable | Default | Description |
|---|---|---|
| `REDIS_PASSWORD` | **required** | Redis password (`requirepass` and clients) |
| `GROQ_API_KEY` | empty | Enables the AI Assistant |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq model used by the AI Assistant (empty = default) |
| `SDF_SECRET_KEY` | auto-generated file | Fernet key encrypting sink secrets |
| `SDF_SECRET_KEY_FILE` | `data_output/.sdf_secret_key` | Where the generated key is stored |
| `AUTH_TOKEN_TTL_SECONDS` | 604800 (7 days) | Session token lifetime |
| `SDF_BLOCK_PRIVATE_TARGETS` | `true` (compose) | Reject HTTP targets in loopback/private ranges |
| `SDF_MAX_RECORDS` | 10000000 | Records per simulation |
| `SDF_MAX_DEVICES` | 10000 | Devices per simulation |
| `SDF_MAX_CONCURRENT_PER_USER` | 5 | Active simulations per user |
| `SDF_MAX_USER_STORAGE_MB` | 2048 | Output storage per user. There is no delete endpoint: to free quota, delete files from `data_output/` on the host (names are prefixed `{owner_key}__`) |
| `SDF_JOB_TIMEOUT_SECONDS` | 86400 | Job timeout (`records × delay` must fit) |
| `SDF_MAX_CONSECUTIVE_ERRORS` | 20 | Sink errors in a row before the run fails |
| `SDF_HEARTBEAT_STALE_SECONDS` | 30 | No worker heartbeat = simulation marked `error` |
| `SDF_LOGIN_RATE_LIMIT` | 5 | Login attempts per minute (IP + account) |
| `SDF_REGISTER_RATE_LIMIT` | 10 | Registrations per hour and IP |
| `SDF_DOWNLOAD_TOKEN_RATE_LIMIT` | 60 | Download tokens per minute and user |
| `SDF_AI_RATE_LIMIT` | 10 | AI requests per minute and user |
| `SDF_LOG_LEVEL` / `SDF_LOG_TRACEBACKS` | `INFO` / off | Logging |

Key points:

- Sink secrets (passwords, URIs, HTTP URLs) are Fernet-encrypted before being stored. **Back up `data_output/.sdf_secret_key`** (or set `SDF_SECRET_KEY`): if it is lost, stored secrets cannot be decrypted.
- The API port (8000) is only published on `127.0.0.1`. Use the frontend (port 80) or a reverse proxy that **overwrites** `X-Real-IP`. There is no TLS: for anything beyond localhost put an HTTPS proxy in front.
- Rate limits are keyed on the IP the API sees; behind Docker's proxy all host connections may look like a single IP (see [docs/SECURITY.md](docs/SECURITY.md)).
- **Downloads**: the button requests a single-use token (60 s, bound to user and file); the session token never appears in the URL.
- Stopping a simulation goes through `stopping`; `stopped` only appears once the file is closed and complete.
- Known limitations (CSV formula injection, DNS rebinding, containers running as root with `./backend` bind-mounted read-write, non-HTTP sinks without an SSRF filter...): [docs/SECURITY.md](docs/SECURITY.md). To report a vulnerability: [SECURITY.md](SECURITY.md).

---

## 📖 Usage Guide

### 0. User Access

- Create an account or log in from the initial modal or the top bar.
- Simulations, history and downloads are isolated per user.

![Main screen after login: global configuration, sink selector and schema designer](docs/assets/en/03-main-config.png)

### 1. Global Configuration

- **Name**: task identifier (used in the file name).
- **Records**: how many rows/messages to generate.
- **Delay**: wait in seconds between messages (0 = maximum speed). Use it to make progress visible or to simulate a real cadence.
- **Devices**: if set to > 1, a `sensor_id` field (and `firmware_ver`) is injected, rotating among virtual IDs.

💡 Your configuration is saved automatically: if you reload the page, everything stays as you left it.

### 2. Choose Destination (Sink)

- **File**: saved on the server and downloaded from the *Archivos* (Files) tab. JSON, CSV, XML, TOML and TOON.
- **MQTT**: Host and Topic (the port, 1883 by default, can only be changed through the API: the UI has no MQTT port input). **Kafka**: Bootstrap Servers and Topic. **RabbitMQ**: Host and Queue.
- **HTTP**: endpoint URL (POST of the JSON). With `SDF_BLOCK_PRIVATE_TARGETS=true` (the default) local/private targets are not allowed.
- **PostgreSQL** and **MySQL**: host, port, database, user, password and table. **MongoDB**: URI, database and collection.

### 3. Design the Model (Schema)

Click **+ Campo** (add field) and choose a name and a type. Every field supports a `% Null` to simulate dirty data.

![Animation: adding fields to the schema (name, email, integer with range, weighted choice, datetime and time series)](docs/assets/en/schema-builder.gif)

![Schema builder with six configured fields](docs/assets/en/04-schema-builder.png)

<a id="field-types"></a>

#### Field types

Realistic data uses [Faker](https://faker.readthedocs.io/) with the `es_ES` locale. Unspecified parameters = default value. Every type accepts `% Null` (0-100).

| Type (UI, Spanish) | `type` | Parameters | Result |
|---|---|---|---|
| Entero | `int` | `min` (0), `max` (100) | Uniform integer in `[min, max]` |
| Decimal | `float` | `min` (0), `max` (100) | Uniform decimal with 2 decimals |
| Nombre Persona | `name` | - | Full name |
| Email | `email` | - | Email address |
| Ciudad / País | `city` / `country` | - | City / country name |
| Teléfono | `phone` | - | Phone number |
| Dirección | `address` | - | Postal address on one line |
| Empresa / Profesión | `company` / `job` | - | Company name / job title |
| IP Address | `ip_address` | - | IPv4 |
| Latitud / Longitud | `latitude` / `longitude` | - | Coordinate with 6 decimals |
| Tarjeta Crédito | `credit_card` | - | Fake number |
| IBAN | `iban` | - | Fake IBAN |
| URL | `url` | - | URL |
| Lista Opciones | `choice` | `options` (list), `weights` (optional, same length) | Picks one option; with weights `0.7,0.2,0.1` the first appears 70% of the time (without valid weights, uniform) |
| Fecha/Hora | `datetime` | - | Generation instant, ISO 8601 UTC |
| UUID | `uuid` | - | UUID v4 |
| Serie Temporal | `timeseries` | `base_value` (50), `trend_slope` (0), `seasonal_amplitude` (0), `seasonal_period` (10), `noise_level` (0) | `base + slope·step + amplitude·sin(2π·step/period) + noise` |

In addition, every row automatically includes `_timestamp` (UTC).

🔍 **Preview**: before launching, click *Vista Previa* (preview) to see one sample JSON object (a single sample generated in the browser, not real rows).

![Preview modal with a sample JSON object](docs/assets/en/05-preview.png)

### 4. Template Management

1. Design your configuration (steps 1-3).
2. In the **Plantillas** (Templates) tab click **Guardar Plantilla** (save template) and name it.
3. Click a template to load it; you can also **Duplicate** 📋, **Delete** 🗑️, **Export** 💾 (JSON) and **Import** 📤.

![Templates tab with a saved template](docs/assets/en/08-templates.png)

### 5. Launch and Monitor

1. Click **LANZAR AHORA** (launch now). The configuration is validated and quotas are applied.
2. Progress shows in real time in the **Activas** (Active) tab.
3. You can **pause**, **resume** or **stop** the simulation.
4. If the destination is *File*, the file shows up in **Archivos** when done and downloads with one click.

![Running simulation with progress bar in the Active tab](docs/assets/en/06-running.png)

![Animation: launch, pause, resume and stop a simulation](docs/assets/en/run-control.gif)

---

## 🎯 Interface

The sidebar has **5 tabs**:

1. **🎬 Activas (Active)**: running simulations, real-time progress, pause/resume/stop.
2. **📑 Plantillas (Templates)**: saved configurations, with load, duplicate, delete, export and import actions.
3. **📊 Dashboard**: simulation and record totals, average duration and distribution by status and format.
4. **📁 Archivos (Files)**: generated files, with direct download.
5. **🕘 Histórico (History)**: latest simulations with final status, duration, volume and format.

| Dashboard | Files | History |
|---|---|---|
| ![Dashboard with aggregated metrics](docs/assets/en/10-dashboard.png) | ![Files tab with a downloadable file](docs/assets/en/09-files.png) | ![History tab](docs/assets/en/11-history.png) |

---

## 🔌 API

Everything the UI does can be done through the API. Swagger UI: `http://localhost/docs` (ES) and `http://localhost/en/docs` (EN); ReDoc: `http://localhost/redoc`.

![API Swagger UI](docs/assets/en/12-swagger.png)

Minimal `curl` example:

```bash
TOKEN=$(curl -s -X POST http://localhost/api/auth/register -H 'Content-Type: application/json' \
  -d '{"username":"apiuser","password":"a-long-password"}' | python -c "import sys,json; print(json.load(sys.stdin)['token'])")

curl -s -X POST http://localhost/api/simulation/start -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"simulation_name":"demo_api","total_records":100,"target_type":"file","file_format":"csv",
       "schema_fields":[{"name":"name","type":"name"},{"name":"age","type":"int","min":18,"max":65}]}'
```

---

## 🤖 AI Assistant (optional)

With a valid `GROQ_API_KEY` the **AI Assistant** button appears and `/api/ai/generate-schema` generates schemas from natural language. The key is optional and set with `GROQ_API_KEY` (the model can be changed with `GROQ_MODEL`); without a key the button is simply not shown.

![Animation: open the AI assistant, type a description, generate and see the schema loaded in the builder](docs/assets/en/ai-assistant.gif)

| | |
|---|---|
| ![AI assistant modal](docs/assets/en/13-ai-assistant.png) | ![AI-generated schema loaded in the builder](docs/assets/en/14-ai-result.png) |

 Setup guide, examples and troubleshooting: [AI_ASSISTANT.en.md](AI_ASSISTANT.en.md) ([Español](AI_ASSISTANT.md)).

---

## 🛠️ Local Development

### Folder Structure

```
SynthDataFactory/
├── docker-compose.yml
├── .env.example            # environment variable template
├── LICENSE  CHANGELOG.md  SECURITY.md
├── AI_ASSISTANT.md  AI_ASSISTANT.en.md
├── .github/workflows/ci.yml  # lint + tests
├── docs/
│   ├── SECURITY.md         # security model and limits
│   └── assets/             # screenshots, GIFs and the scripts to regenerate them (capture/)
├── data_output/            # generated files (mounted in API and worker)
├── backend/
│   ├── main.py             # API (FastAPI)
│   ├── worker.py           # simulation execution (RQ)
│   ├── config.py  limits.py  i18n.py  logging_setup.py  redis_client.py
│   ├── core/               # generator, sinks, state, quotas, heartbeat, redaction, ai_schema
│   ├── security/           # passwords, secretbox, ssrf, ratelimit, paths
│   └── tests/              # pytest (unit + integration/ with testcontainers)
└── frontend/
    ├── src/                # index.html, app.js and vendor/ (Vue, Bootstrap, icons)
    └── nginx.conf          # reverse proxy, security headers and CSP
```

Docker volumes mount `./backend` into the containers, so Python changes apply on restart (`docker compose restart backend-api backend-worker`); new dependencies need a rebuild.

### Useful Commands

```bash
docker compose down && docker compose build --no-cache && docker compose up -d   # rebuild
docker compose logs -f                      # all logs
docker compose logs -f backend-worker       # one service
```

### Tests

```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
ruff check . && ruff format --check .
pytest                                      # integration/ tests need Docker
```

### Regenerating screenshots and GIFs

The scripts live in [docs/assets/capture/](docs/assets/capture/README.md).

---

## 🆕 What's New: v3.0.0

The **hardening and reliability** release (details and upgrade notes from 2.x in the [CHANGELOG](CHANGELOG.md)):

- **Security**: argon2id passwords, encrypted sink secrets, SSRF protection on the HTTP sink, single-use download tokens, Redis with a password and no exposed port, security headers and CSP, vendored frontend dependencies.
- **Limits**: per-user quotas (records, devices, concurrency, storage) and rate limits on login, registration, downloads and AI.
- **Correctness**: JSON/CSV/XML/TOML/TOON files always valid, honest final state (a run where everything fails ends in `error`), `stopped` only with the file closed, worker heartbeat and timeouts.
- **Operations**: worker scaling with `--scale`, secret-redacting logs, CI and integration tests.
- **Breaking**: `REDIS_PASSWORD` mandatory, API only on `127.0.0.1`, token-based downloads, private HTTP targets blocked by default. See the [CHANGELOG](CHANGELOG.md#300---2026-12-27).

Earlier versions, v2.0 ("Collaborative Data Ops": multi-user, PostgreSQL/MongoDB/MySQL sinks, dashboard and history, pause/resume, AI assistant, TOON format and time series) and v1.0 (first release: templates, auto-save, export/import, preview, weights, bilingual Swagger), are summarised in the CHANGELOG.

---

## 💡 Use Cases

### 1. Big Data Systems Testing

```
Records: 1,000,000 · Sink: Kafka · Schema: user_id, action, revenue
```

### 2. IoT Fleet Simulation

```
Records: 10,000 · Devices: 50 (UI) · Delay: 5 s · Sink: MQTT
Schema: temperature, humidity, battery, gps_lat, gps_lon
```

### 3. Development Test Data

```
Records: 5,000 · Sink: File (CSV) · Schema: name, email, city, age, subscription
```

### 4. API Load Testing

```
Records: 100,000 · Delay: 0 · Sink: HTTP Webhook · Schema: request_id, endpoint, method, payload
```

---

## 🤝 Contributing

Pull Requests are welcome!

1. **Fork** the project.
2. Create your feature branch (`git checkout -b feature/AmazingFeature`).
3. Commit your changes (`git commit -m 'Add some AmazingFeature'`).
4. Push to the branch (`git push origin feature/AmazingFeature`).
5. Open a **Pull Request** (CI runs lint and tests).

### Ideas for the future

- 🔌 More connectors (S3, ClickHouse, Redis Streams...).
- 🔐 Advanced RBAC (roles/permissions) and SSO.
- 🎲 Structured data types (nested JSON, arrays).
- 🧱 Non-root images and a precompiled UI (CSP without `unsafe-eval`).

---

## 📄 License

Distributed under the MIT license. See [LICENSE](LICENSE).

---

## 🙏 Acknowledgments

- [Faker](https://faker.readthedocs.io/) - Realistic data generation
- [FastAPI](https://fastapi.tiangolo.com/) - Modern API framework
- [Vue.js](https://vuejs.org/) - Progressive JavaScript framework
- [Redis](https://redis.io/) - In-memory storage
- [Python-RQ](https://python-rq.org/) - Background jobs

---

**Made with ❤️ and lots of ☕ Coffee.**
