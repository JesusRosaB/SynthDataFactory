# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [3.0.1] - 2026-12-27

Documentation release plus one fix (the AI model, below; the API version string is bumped to 3.0.1 so the Swagger
page, the README badges and this changelog agree).

### Added

- English-language screenshots and GIFs in `docs/assets/en/`; the Spanish ones moved to `docs/assets/es/`.
  `README.md` uses the Spanish set and `README.en.md` the English one. `install-terminal.gif` is shared.
- `docs/assets/capture/capture_ui.py` takes `--lang es|en` and can capture the AI assistant flow when
  the stack runs with a valid `GROQ_API_KEY`.

### Changed

- `LICENSE` copyright holder is now Jesús Rosa Bilbao.

### Fixed

- AI assistant: the hard-coded Groq model `llama-3.3-70b-versatile` is no longer served by Groq, so
  `POST /api/ai/generate-schema` returned 500 (`NotFoundError`). The model is now configurable with the new
  optional `GROQ_MODEL` variable (empty/unset uses the default `openai/gpt-oss-120b`).
- AI assistant walkthrough (screenshots and GIF, ES and EN) added to the READMEs and `AI_ASSISTANT*.md`.

## [3.0.0] - 2026-12-27

The hardening and reliability release. There are no new generator features: the focus is on making
the existing platform safe to run on a shared or semi-trusted network and on making simulations
behave correctly (valid output files, honest final states, enforced limits). Read the
**BREAKING** section and the **Upgrade notes** before updating a running installation.
Security model and known limitations: [docs/SECURITY.md](docs/SECURITY.md).

### BREAKING

- `REDIS_PASSWORD` is **mandatory**. `docker compose` refuses to start without it (`required variable
  REDIS_PASSWORD is missing`). Copy `.env.example` to `.env` and set it.
- The API port (8000) is published on `127.0.0.1` only. Use the frontend on port 80, or a reverse proxy
  that overwrites `X-Real-IP`, to reach the API from other machines.
- Browser downloads use a **single-use token** (`POST /api/files/download-token/{file}`, valid 60 s, then
  `?dl=<token>`). The session token is no longer accepted in the URL; API clients can still download by
  sending the `Authorization: Bearer` header.
- New simulation state `stopping`: stopping a running or paused simulation goes
  `stopping -> stopped`, and `stopped` now only appears when the output file is closed and complete.
  Clients that polled for `stopped` immediately after `stop` must tolerate the intermediate state.
- `SDF_BLOCK_PRIVATE_TARGETS` defaults to **true** in `docker-compose.yml`: HTTP sinks can no longer
  target loopback/private addresses unless you set it to `false`.
- Usernames are normalised to `[a-z0-9_-]` (3+ characters) and names ending in `-` plus 8 hex
  characters are reserved. Passwords must be at least 8 characters.

### Added

- Per-user quotas: records, devices, concurrent simulations and output storage
  (`SDF_MAX_RECORDS`, `SDF_MAX_DEVICES`, `SDF_MAX_CONCURRENT_PER_USER`, `SDF_MAX_USER_STORAGE_MB`).
  The storage quota is re-checked while a file run is writing.
- Rate limits (Redis fixed window) for login, registration, download tokens and the AI assistant
  (`SDF_LOGIN_RATE_LIMIT`, `SDF_REGISTER_RATE_LIMIT`, `SDF_DOWNLOAD_TOKEN_RATE_LIMIT`, `SDF_AI_RATE_LIMIT`).
- Worker heartbeat: a simulation whose worker dies is marked `error` ("worker lost") instead of staying `running` forever
  (`SDF_HEARTBEAT_STALE_SECONDS`), plus a job timeout (`SDF_JOB_TIMEOUT_SECONDS`) and a consecutive-error
  limit (`SDF_MAX_CONSECUTIVE_ERRORS`).
- Horizontal scaling of workers: `docker compose up -d --scale backend-worker=N`.
- Structured, redacted logging (`SDF_LOG_LEVEL`, `SDF_LOG_TRACEBACKS`).
- CI (lint + unit tests), integration tests against real sinks (testcontainers), pinned dependencies.
- `docs/SECURITY.md`, `SECURITY.md`, `LICENSE`, this changelog, a full environment-variable reference in
  `.env.example`, and screenshots/GIFs in the README (regenerable from `docs/assets/capture/`).

### Changed

- Frontend dependencies (Vue, Bootstrap, Bootstrap Icons) are **vendored** under `frontend/src/vendor/`
  and the app script is external, so the UI works offline and a strict Content-Security-Policy applies.
  (Swagger/ReDoc pages served by FastAPI still load their assets from a CDN.)
- Frontend shows the API's error detail instead of a generic failure message, and the `last_error` of a failed
  simulation on its card (active and history).
- nginx resolves the API through Docker DNS at request time, so recreating `sdf_api` (`docker compose up -d`
  after an `.env` change) no longer leaves `/api` returning 502 until the frontend is restarted.
- Simulation state is kept in an atomic per-user index in Redis (no `KEYS` scans).
- `docker-compose.yml`: obsolete `version:` key removed; Redis healthcheck; all `SDF_*` variables forwarded.
- Timestamps are timezone-aware UTC.
- Numeric field parameters and port inputs tolerate blank/missing values; request sizes are capped. An `int`
  field with only a negative `max` (default min 0) is rejected with 422 instead of failing every row.
- Unused `pandas` and `toml` dependencies removed (TOML/TOON have their own serialiser).

### Fixed

- JSON, CSV, XML, TOML and TOON outputs are now always valid (escaping, control characters, surrogates,
  XML element names, CSV carriage returns).
- A run in which every row failed ends as `error` (it used to be `completed`); the final progress counter
  equals the rows actually sent; history records the real outcome.
- `stopped` is only reported after the sink has been flushed and closed (files were sometimes truncated).
- Worker errors no longer leave simulations stuck, and sinks are always closed.
- AI schema normalisation no longer crashes on malformed model output.
- Path traversal / unsafe file names in simulation names and download paths.

### Security

- Passwords hashed with argon2id; legacy hashes are upgraded on the next successful login.
- Sink credentials (and HTTP sink URLs) are Fernet-encrypted before they reach Redis or the job payload.
- SSRF protection for the HTTP sink: scheme and parser-differential checks, resolved-address checks
  (including IPv4-mapped, IPv4-compatible, NAT64 and 6to4 forms; RFC 8215 `64:ff9b:1::/48` and Teredo `2001::/32`
  are blocked), no redirects, re-resolution before each send. Rejections return a generic message; the resolved
  address is only logged server-side.
- Non-HTTP sink errors are generic messages so they cannot be used as a port scanner.
- Redis requires a password and is not published on a host port.
- Single-use download tokens; the session token never appears in a URL.
- Security headers and CSP on the frontend; secret-key dotfile is not listed or downloadable.

### Upgrade notes (from 2.x)

1. **Let running simulations finish first.** Simulations that were queued or running during the upgrade are
   not in the new per-user index: they disappear from the UI (their Redis hashes are not deleted).
2. `cp .env.example .env`, set `REDIS_PASSWORD`, then `docker compose up -d --build`. Existing Redis data
   volumes keep working, but Redis will now require the password.
3. Existing users keep their accounts; passwords are re-hashed with argon2id on the next login.
4. **Back up the secret key** (`data_output/.sdf_secret_key`, or keep `SDF_SECRET_KEY` somewhere safe).
   Do not delete `data_output` while jobs are queued.
5. History entries written before the upgrade have naive (timezone-less) timestamps and may show shifted.
6. Output files are matched to their owner by a file-name prefix `{owner_key}__...`. Two kinds of **v1/v2
   files are no longer listed** and need a manual rename (the files are untouched, just invisible):
   - Accounts whose username contains non-ASCII characters (for example `josé`): the file prefix used to be
     the raw name. It is now `owner_key`: the ASCII letters/digits/`_`/`-` of the lower-cased username, a
     `-`, and the first 8 hex digits of the SHA-1 of the UTF-8 username. The hash is **case-sensitive**: use the
     username exactly as stored (lower-case, NFC-normalised), not as typed. Compute it with
     `python -c "import hashlib,sys;u=sys.argv[1];print(''.join(c for c in u.lower() if c in 'abcdefghijklmnopqrstuvwxyz0123456789_-')+'-'+hashlib.sha1(u.encode()).hexdigest()[:8])" "josé"`
     (prints `jos-8e9c993b`) and rename `josé__*.csv` to `jos-8e9c993b__*.csv` inside `data_output/`.
   - Files whose simulation name contained a double underscore (`__`): the owner is read up to the **last**
     `__`, so `bob__my__sim_ab12.csv` is attributed to `bob__my`. Rename it replacing the inner `__` by
     `_` (`bob__my_sim_ab12.csv`). New files never contain `__` in the name part.
7. HTTP sinks that point to `localhost`/LAN addresses now fail validation. Set
   `SDF_BLOCK_PRIVATE_TARGETS=false` in `.env` (and run `docker compose up -d`) if you rely on them.

## [2.0.0] - 2026-03-01 ("Collaborative Data Ops")

Tagged commit `57aa0d5`. Everything below is new relative to 1.0.0.

- Multi-user authentication (register/login) with per-user isolation of simulations, history and files.
- Database sinks: PostgreSQL, MongoDB and MySQL.
- Dashboard and history (`/api/simulation/stats`, `/api/simulation/history`); pause/resume in addition to stop.
- Groq-powered AI assistant for schema suggestions (`/api/ai/generate-schema`).
- Real TOON output format (1.0.0 only had a "TOML / TOON" label on the TOML option) and a `timeseries` field type
  (base value, trend, seasonality, noise).
- More generator types (phone, address, IP address, latitude/longitude, credit card, IBAN, company, job, URL).
- UI input for `choice` weights, and English/Spanish documentation for the AI assistant.

### Fixed after 2.0.0 (commit `48ee18b`, 2026-05-14, included in 3.0.0)

- The worker no longer fails a long simulation when a Redis status read fails transiently; it keeps going
  (running/paused) instead of crashing, and a final-state read failure ends as `error`.

## [1.0.0] - 2025-12-19

Tagged commit `08f9c83` (commit date 2025-12-19; GitHub release published 2026-02-13). The first public version.

- Docker Compose stack (Nginx + FastAPI + Redis + RQ worker) with a Vue.js designer.
- Faker-based generator with typed fields, null percentages, multi-sensor mode (`device_count`) and `_timestamp`.
- Probabilistic weights on `choice` fields (API), preview of the generated JSON before launching.
- Reusable templates (save, load, duplicate, delete), auto-save and JSON export/import of configurations.
- File (JSON, CSV, XML, TOML), MQTT, Kafka, HTTP and RabbitMQ sinks; start/stop of simulations.
- Bilingual Swagger/ReDoc (`/docs`, `/en/docs`, `/redoc`) and English/Spanish documentation.
