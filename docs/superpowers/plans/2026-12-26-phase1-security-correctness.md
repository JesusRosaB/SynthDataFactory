# Phase 1 — Security, Correctness, Tests/CI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden the API/worker against the known security holes, fix state-machine and output-format bugs, and add a test suite plus CI, without breaking the public API.

**Architecture:** Keep FastAPI + Redis + RQ. Add small focused modules (`security/*`, `core/state.py`, `core/quotas.py`, `redis_client.py`) that `main.py` and `worker.py` call. Every fix is test-first against fakeredis/TestClient. The only user-visible change is the download-token flow.

**Tech Stack:** Python 3.12, FastAPI, Redis/RQ, pytest, fakeredis, argon2-cffi, cryptography (Fernet), ruff, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-26-phase1-security-correctness-design.md`

## Global Constraints

- Python 3.12 backend (Dockerfile currently `python:3.9-slim`; bump to `python:3.12-slim`).
- No breaking API change: existing endpoint paths and request fields keep working; new fields optional. Only `?token=` download auth is removed (frontend updated in Task 8).
- Private/loopback targets allowed by default; always blocked: link-local `169.254.0.0/16`, `fd00:ec2::254`, non-`http(s)` schemes. `SDF_BLOCK_PRIVATE_TARGETS=true` also blocks private/loopback.
- Download token: 60 s TTL, single use, bound to user + filename.
- Allowed state transitions: `queued→running`, `queued→stopped`, `running↔paused`, `running|paused→stopped`, `running→completed`, `queued|running|paused→error`. Terminal states (`completed`, `stopped`, `error`) are never overwritten.
- Quota env vars and defaults: `SDF_MAX_RECORDS=10000000`, `SDF_MAX_DEVICES=10000`, `SDF_MAX_CONCURRENT_PER_USER=5`, `SDF_MAX_USER_STORAGE_MB=2048`, `SDF_JOB_TIMEOUT_SECONDS=86400`.
- Other env: `SDF_SECRET_KEY`, `REDIS_PASSWORD`, `SDF_MAX_CONSECUTIVE_ERRORS=20`, `SDF_HEARTBEAT_STALE_SECONDS=30`, `SDF_LOG_LEVEL=INFO`.
- Redis is no longer published on a host port; requires password.
- Run all commands from `backend/` unless noted. Work on branch `phase1-hardening`.

## Review Focus

1. Usernames differing only by case/punctuation/unicode (`Ana`, `ana`, `a.na`) must not collide or log in as each other.
2. `simulation_name` with spaces, unicode, `../`, or only symbols must yield a safe non-empty filename (fallback `simulation`) and a downloadable file.
3. Null values in every field type must produce valid CSV (empty cell, stable columns), valid XML, valid TOML (key omitted), valid JSON.
4. Stopping a simulation that is still `queued` (worker not started) must prevent it from ever running.
5. Redis briefly unavailable inside the worker loop, and `total_records=1` with `delay>0`, must neither crash nor hang.

---

## File Structure

- Create `backend/redis_client.py` — single Redis accessor (`get_redis`, `set_redis`).
- Create `backend/security/__init__.py`, `passwords.py`, `secretbox.py`, `ssrf.py`, `ratelimit.py`, `paths.py`.
- Create `backend/core/state.py` — atomic state transitions.
- Create `backend/core/quotas.py` — quota checks.
- Create `backend/logging_setup.py`.
- Create `backend/tests/` (`conftest.py`, one test file per task).
- Create `backend/requirements-dev.txt`, `backend/pytest.ini`, `backend/ruff.toml`, `.github/workflows/ci.yml`.
- Modify `backend/main.py`, `backend/worker.py`, `backend/core/sinks.py`, `backend/core/generator.py`, `backend/config.py`, `backend/Dockerfile`, `backend/requirements.txt`, `docker-compose.yml`, `.env.example`, `frontend/src/index.html`.

---

### Task 1: Test harness, CI, pinned deps, Redis accessor, logging

**Files:**
- Create: `backend/redis_client.py`, `backend/logging_setup.py`, `backend/requirements-dev.txt`, `backend/pytest.ini`, `backend/ruff.toml`, `backend/tests/conftest.py`, `backend/tests/test_smoke.py`, `.github/workflows/ci.yml`
- Modify: `backend/requirements.txt` (pin exact versions of installed packages), `backend/Dockerfile` (`python:3.12-slim`), `backend/main.py:1-25`, `backend/worker.py:1-12` (use `get_redis()`)

**Interfaces:**
- Produces: `redis_client.get_redis() -> redis.Redis`; `redis_client.set_redis(conn) -> None`; `logging_setup.get_logger(name: str) -> logging.Logger`; pytest fixtures `fake_redis` (fakeredis `FakeRedis`, installed via `set_redis`) and `client` (FastAPI `TestClient(main.app)`), and `auth_headers(client, username="alice") -> dict` helper that registers and returns a Bearer header.

- [ ] **Step 1: Write failing test** `tests/test_smoke.py::test_health_of_auth_me_requires_token`: `client.get("/api/auth/me").status_code == 401`; and `test_register_then_me`: register `alice` / `password123`, then `/api/auth/me` with the returned token returns `{"username": "alice"}`.
- [ ] **Step 2: Run** `pytest tests/test_smoke.py -v` → FAIL (no conftest/fixtures, `redis_client` missing).
- [ ] **Step 3: Implement** `redis_client.py` (lazy module-level connection built from `Config`, honouring `REDIS_PASSWORD`; `set_redis` swaps it), `conftest.py` fixtures, replace `redis_conn = redis.Redis(...)` in `main.py` and `worker.py` by calls to `get_redis()` at use time (replace module attribute `redis_conn` with a `_r()` helper in each module). `main.py` must stay importable without Redis reachable (it already is lazy).
- [ ] **Step 4: Implement** `requirements-dev.txt` (`pytest`, `fakeredis`, `httpx`, `ruff`, `testcontainers`), `pytest.ini` (markers: `integration`; default `-m "not integration"`), `ruff.toml` (line-length 120), `ci.yml` (jobs: lint `ruff check backend && ruff format --check backend`; test `pip install -r requirements.txt -r requirements-dev.txt && pytest`; integration job `workflow_dispatch` only). Pin `requirements.txt` to exact versions (`pip freeze` of a fresh venv for the current list).
- [ ] **Step 5: Run** `pytest -v` → PASS; `ruff check .` clean (fix or `# noqa` existing findings minimally; do not reformat unrelated code beyond `ruff format` of touched files).
- [ ] **Step 6: Verify Docker build** `docker build -t sdf-backend backend` succeeds on 3.12.
- [ ] **Step 7: Commit** `git commit -m "test: pytest harness, CI, pinned deps, Redis accessor"`

---

### Task 2: argon2id password hashing with transparent migration

**Files:**
- Create: `backend/security/__init__.py`, `backend/security/passwords.py`, `backend/tests/test_passwords.py`
- Modify: `backend/main.py` (`register_user`, `login_user`, remove `_hash_password` usage), `backend/requirements.txt` (`argon2-cffi`)

**Interfaces:**
- Produces: `passwords.hash_password(password: str) -> str` (argon2id encoded string); `passwords.verify_password(password: str, stored: str, salt: str | None = None) -> tuple[bool, bool]` returns `(ok, needs_rehash)`; legacy records (no `$argon2` prefix) are verified as `sha256(salt+password)` with `hmac.compare_digest` and always return `needs_rehash=True` when ok.

- [ ] **Step 1: Write failing tests**: `test_roundtrip` (hash then verify `(True, False)`; wrong password `(False, False)`); `test_legacy_sha256_verifies_and_requests_rehash` (build legacy hash `sha256(salt+pw)`, expect `(True, True)`); API `test_login_upgrades_legacy_hash` (seed `user:bob` hash in fake_redis with legacy fields, login, assert stored `password_hash` now starts with `$argon2` and login still works).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** `passwords.py` with `argon2.PasswordHasher()`; update register (store only `password_hash`, no `salt` field) and login (on `needs_rehash`, store new hash).
- [ ] **Step 4: Username normalization** (Review Focus 1): `_sanitize_username` keeps `[a-z0-9_-]` after `unicodedata.normalize("NFKC")` + lowercase; registration rejects (409) when normalized name exists; test `Ana` then `ana` → second returns 409, `a.na` normalizes to `ana` → 409.
- [ ] **Step 5: Run** `pytest tests/test_passwords.py -v` → PASS. **Commit** `feat(security): argon2id with legacy migration`.

---

### Task 3: Path and filename safety

**Files:**
- Create: `backend/security/paths.py`, `backend/tests/test_paths.py`
- Modify: `backend/main.py` (`download_file`, `list_files`), `backend/core/sinks.py` (`get_sink` filename)

**Interfaces:**
- Produces: `paths.safe_name(value: str, fallback: str = "simulation", max_len: int = 64) -> str` (keeps `[A-Za-z0-9._-]`, strips leading dots, collapses others to `_`, falls back when empty); `paths.resolve_inside(base_dir: str, filename: str) -> str` raises `ValueError` if the resolved path escapes `base_dir`.

- [ ] **Step 1: Write failing tests**: `safe_name("../../etc/passwd") == "etc_passwd"`; `safe_name("***") == "simulation"`; `safe_name("Sensores café") == "Sensores_caf"`; `safe_name("a"*200)` length 64; `resolve_inside("/app/data_output", "../x")` raises `ValueError`; API test: download `..%2F..%2Fetc%2Fpasswd` → 404/400, never file content.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** both functions with `os.path.realpath`; use `safe_name` for `simulation_name` and `owner_user` in `get_sink`; use `resolve_inside` in `download_file`.
- [ ] **Step 4: Run** → PASS. **Commit** `fix(security): sanitize file names, block path traversal`.

---

### Task 4: SSRF validator for HTTP sink

**Files:**
- Create: `backend/security/ssrf.py`, `backend/tests/test_ssrf.py`
- Modify: `backend/core/sinks.py` (`HttpSink`), `backend/main.py` (validate at `/start`)

**Interfaces:**
- Produces: `ssrf.validate_url(url: str, block_private: bool | None = None) -> None` raises `ValueError` on violation; resolves hostname via `socket.getaddrinfo` and checks every returned IP. `block_private=None` reads `SDF_BLOCK_PRIVATE_TARGETS`.
- Consumes: none.

- [ ] **Step 1: Write failing tests**: rejects `file:///etc/passwd`, `ftp://x`, `http://169.254.169.254/latest/meta-data`, `http://[fd00:ec2::254]/`; allows `http://127.0.0.1:9000/x` by default; rejects it with `block_private=True`; rejects a hostname that resolves to `169.254.169.254` (monkeypatch `socket.getaddrinfo`).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** using `ipaddress`; `HttpSink.__init__` calls `validate_url`; `HttpSink.send` re-validates only when hostname is not an IP literal (rebinding guard) and uses `allow_redirects=False`. `/start` returns 422 with the message on `ValueError`.
- [ ] **Step 4: Run** → PASS. **Commit** `feat(security): SSRF validation for HTTP sink`.

---

### Task 5: Encrypt sink credentials in job payloads

**Files:**
- Create: `backend/security/secretbox.py`, `backend/tests/test_secretbox.py`
- Modify: `backend/main.py` (`start_simulation`), `backend/worker.py` (`simulation_task`), `backend/config.py` (`SECRET_KEY`), `.env.example`

**Interfaces:**
- Produces: `secretbox.encrypt_secrets(config: dict) -> dict` returns a copy where values of keys in `SECRET_KEYS = {"postgres_password","mysql_password","mongodb_uri"}` and any key ending `_password` / `_token` become `"enc:<fernet token>"` (empty/None untouched); `secretbox.decrypt_secrets(config: dict) -> dict` reverses; `secretbox.get_fernet() -> Fernet` uses `SDF_SECRET_KEY`, else generates and persists a key at `DATA_DIR/../.sdf_secret_key` (file mode 0600) and logs a WARNING.

- [ ] **Step 1: Write failing tests**: roundtrip equality; encrypted dict contains no plaintext password anywhere in `json.dumps`; non-secret keys unchanged; API test: after `/start` with `postgres_password="hunter2"`, inspect the enqueued RQ job (`Queue.jobs[0].args`) and assert `"hunter2"` is absent from `repr(job.args)`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**; `start_simulation` calls `encrypt_secrets` on `config_payload` before `q.enqueue`; `simulation_task` calls `decrypt_secrets` first thing. `GET /api/simulation/all` must not expose any config values (verify by test).
- [ ] **Step 4: Run** → PASS. **Commit** `feat(security): encrypt sink credentials in queued jobs`.

---

### Task 6: Redis password and compose hardening

**Files:**
- Modify: `docker-compose.yml`, `backend/config.py`, `backend/redis_client.py`, `.env.example`, `.gitignore` (ensure `.env` and `.sdf_secret_key` ignored — check with `git check-ignore .env`)

**Interfaces:**
- Consumes: `redis_client.get_redis()` from Task 1 (add `password=Config.REDIS_PASSWORD or None`).
- Produces: `Config.REDIS_PASSWORD`, `Config.REDIS_PORT`.

- [ ] **Step 1: Write failing test** `tests/test_config.py::test_redis_client_uses_password` (monkeypatch env, rebuild client, assert connection kwargs include the password).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**: compose redis `command: redis-server --appendonly yes --requirepass ${REDIS_PASSWORD:?set REDIS_PASSWORD in .env}`, remove `ports: 6379`, pass `REDIS_PASSWORD`, `SDF_SECRET_KEY` and all `SDF_*` env to api and worker; add `.env.example` entries; add a named volume for the secret-key file.
- [ ] **Step 4: Verify** `docker compose config` renders; `docker compose up -d` then `docker compose exec backend-api python -c "import redis_client as r; print(r.get_redis().ping())"` prints `True`; `docker compose exec redis redis-cli ping` returns `NOAUTH`.
- [ ] **Step 5: Run** `pytest -v` → PASS. **Commit** `fix(security): Redis password, unpublished port, env plumbing`.

---

### Task 7: Auth rate limiting

**Files:**
- Create: `backend/security/ratelimit.py`, `backend/tests/test_ratelimit.py`
- Modify: `backend/main.py` (`register_user`, `login_user`)

**Interfaces:**
- Produces: `ratelimit.hit(key: str, limit: int, window_seconds: int) -> bool` (True when allowed; fixed-window counter via `INCR` + `EXPIRE` on `rl:{key}`); `main` raises `HTTPException(429)` with header `Retry-After`.

- [ ] **Step 1: Write failing tests**: unit — `hit` allows `limit` calls then denies, allows again after fake time passes (use `fake_redis` TTL expiry via `fake_redis.expire(...,0)` or freezing); API — 6th wrong login for the same user+IP within a minute → 429 (limit 5/min per `login:{ip}:{username}`; register limit 10/hour per IP).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** Client IP from `X-Real-IP` header (nginx sets it) falling back to `request.client.host`.
- [ ] **Step 4: Run** → PASS; a successful login resets the login counter. **Commit** `feat(security): rate limit login and register`.

---

### Task 8: Short-lived download tokens (replace `?token=`)

**Files:**
- Create: `backend/tests/test_download.py`
- Modify: `backend/main.py` (`get_current_user_for_download`, new `POST /api/files/download-token/{filename}`), `frontend/src/index.html:317` and its script section (the fetch helper near line 1120)

**Interfaces:**
- Consumes: `paths.resolve_inside` (Task 3).
- Produces: `POST /api/files/download-token/{filename}` (Bearer auth) → `{"token": str, "expires_in": 60}`; `GET /api/files/download/{filename}?dl=<token>` or Bearer header. Token stored as `dl_token:{tok}` = `"{user}\n{filename}"`, TTL 60, consumed with `GETDEL`. A plain auth token in `?token=` is rejected (401).

- [ ] **Step 1: Write failing tests**: token request for nonexistent file → 404; valid token downloads once, second use → 401; token for file A rejected for file B; token from user B rejected for user A's file (404/403); `?token=<auth token>` → 401; Bearer header still works; filename with space and `é` downloads (Review Focus 2).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** backend.
- [ ] **Step 4: Frontend**: replace the anchor at line 317 by a button calling `downloadFile(f)`; the method POSTs for a token via the existing authenticated fetch helper, then sets `window.location.href = '/api/files/download/' + encodeURIComponent(f) + '?dl=' + token`. Remove the `?token=` string.
- [ ] **Step 5: Verify manually** (`docker compose up --build`, register, run a file simulation, download from the Files tab). **Commit** `feat(security): single-use download tokens`.

---

### Task 9: Config validation and quotas

**Files:**
- Create: `backend/core/quotas.py`, `backend/tests/test_validation.py`, `backend/tests/test_quotas.py`
- Modify: `backend/main.py` (`SimConfig`, `FieldSchema`, `start_simulation`, queue timeout), `backend/config.py`

**Interfaces:**
- Produces: `class TargetType(str, Enum)` (`file, mqtt, kafka, http, rabbitmq, postgres, mongodb, mysql`) and `class FileFormat(str, Enum)` (`json, csv, xml, toml, toon`) in `main.py`; `FieldSchema.type` validated against `ALLOWED_FIELD_TYPES` (the list in the AI prompt: int, float, name, email, city, country, phone, address, company, job, ip_address, latitude, longitude, credit_card, iban, url, choice, datetime, uuid, timeseries) and `FieldSchema` gains optional `base_value`, `trend_slope`, `seasonal_amplitude`, `seasonal_period`, `noise_level` (currently dropped by pydantic — timeseries parameters are lost). `quotas.check_start(user: str, config: dict, redis_conn) -> None` raises `QuotaError(status: int, message: str)`; `quotas.user_storage_bytes(user: str, data_dir: str) -> int`.

- [ ] **Step 1: Write failing tests**: `target_type="kafka"` without `kafka_bootstrap` → 422 naming the field; unknown `target_type` → 422; unknown field type → 422; `choice` without options → 422; `weights` length ≠ `options` length → 422; timeseries params survive `config.dict()`; `total_records` over `SDF_MAX_RECORDS` → 422; `device_count` over limit → 422; 6th concurrent active simulation → 429; user over storage quota → 429.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**: a pydantic `model_validator` for per-target required fields (table: file→none; mqtt→host,topic; kafka→bootstrap,topic; http→url; rabbitmq→host,queue; postgres→host,db,user,password; mongodb→db; mysql→host,db,user,password). Concurrent count = size of `user_sims:{user}` entries in `queued|running|paused` (index created in Task 10; until then count via `SCAN`). `q.enqueue(..., job_timeout=Config.JOB_TIMEOUT_SECONDS)`.
- [ ] **Step 4: Run** → PASS. **Commit** `feat: strict config validation and per-user quotas`.

---

### Task 10: Atomic state machine and per-user index

**Files:**
- Create: `backend/core/state.py`, `backend/tests/test_state.py`
- Modify: `backend/main.py` (`start/stop/pause/resume/get_all_status`), `backend/worker.py`

**Interfaces:**
- Produces: `state.TERMINAL = {"completed","stopped","error"}`; `state.transition(r, sim_id: str, to: str, allowed_from: set[str] | None = None, **extra) -> bool` using `r.transaction(fn, key)` (WATCH); returns False when the current status is not in the allowed set (default: the allowed table from Global Constraints); `state.get_status(r, sim_id) -> str | None`; `state.register_sim(r, user: str, sim_id: str) -> None` adds to set `user_sims:{user}`; `state.list_user_sims(r, user: str) -> dict[str, dict[str, str]]`.

- [ ] **Step 1: Write failing tests**: every legal transition from the table succeeds; `completed→running`, `stopped→completed`, `error→stopped` return False and leave status untouched; stopping a `queued` simulation makes `worker.simulation_task` return immediately without calling `get_sink` (Review Focus 4); two threads racing `stop` and `complete` leave exactly one terminal state; `GET /api/simulation/all` no longer calls `KEYS` (monkeypatch `fake_redis.keys` to raise).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement**; `stop/pause/resume` endpoints call `transition` and map False to HTTP 409 (`stop` on a terminal sim returns 409 "already finished"). Worker start: `transition(..., "running", {"queued"})`, abort if False.
- [ ] **Step 4: Run** → PASS. **Commit** `fix: atomic simulation state machine, drop KEYS`.

---

### Task 11: Worker resilience (errors, heartbeat, finally-close, progress)

**Files:**
- Create: `backend/tests/test_worker.py`
- Modify: `backend/worker.py`, `backend/main.py` (stale detection in `get_all_status`)

**Interfaces:**
- Consumes: `state.transition`, `get_sink`, `generate_row` (and Task 5 `decrypt_secrets`, Task 1 `get_redis`).
- Produces: status hash fields `errors` (int), `last_error` (str), `hb` (epoch seconds float, updated at least every 2 s in loop, pause wait and delay sleep); history entry fields unchanged plus `errors`, `last_error`, accurate `status` (incl. `error`) and `completed_records` equal to the real count of rows sent.

- [ ] **Step 1: Write failing tests** (use a stub sink via monkeypatching `worker.get_sink`): sink raising on every send → after `SDF_MAX_CONSECUTIVE_ERRORS` the status is `error` with `last_error` set and the sink `close()` was called; sink failing 3 times then recovering → status `completed`, `errors==3`; sink construction failure → status `error` with message and a history entry; `completed_records` in history equals rows actually sent when stopped mid-run; `total_records=1, delay_seconds=0.3` completes (Review Focus 5); Redis raising `ConnectionError` once during the loop does not abort; `GET /api/simulation/all` reports `error` + `last_error="worker lost"` when status is `running` and `hb` older than `SDF_HEARTBEAT_STALE_SECONDS`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**: wrap generation+send loop in `try/finally` that always closes the sink; consecutive-error counter; progress written when ≥0.5 s elapsed or every 10 rows; replace `print` with `get_logger`; replace bare `except:` with `except redis.RedisError`; final status via `transition(..., "completed", {"running","paused"})` (never overwrites `stopped`/`error`); history `status` read from the final status.
- [ ] **Step 4: Run** → PASS. **Commit** `fix(worker): error states, heartbeat, guaranteed close, accurate history`.

---

### Task 12: Valid output formats

**Files:**
- Create: `backend/tests/test_file_sinks.py`
- Modify: `backend/core/sinks.py` (`FileSink`), `backend/worker.py` (pass field names to the sink), `backend/core/sinks.py:get_sink`

**Interfaces:**
- Produces: `FileSink(filename: str, fmt: str = "json", fieldnames: list[str] | None = None)`; `get_sink(config, sim_id, data_dir)` passes `fieldnames = [f["name"] for f in schema_fields] + (["sensor_id","firmware_ver"] if device_count>1 else []) + ["_timestamp"]`.

- [ ] **Step 1: Write failing tests** (write rows with all field types incl. `None`, a value containing `<`, `&`, quotes, newline, and a field name with a space), then parse back: JSON via `json.load` equals rows; CSV via `csv.DictReader` has identical header for every row and `None` → empty cell; XML via `xml.etree.ElementTree.parse` succeeds, special characters round-trip, field name `my field` becomes `my_field`; TOML via `tomllib.load` succeeds with `records` array of N tables and `None` keys omitted; TOON blocks each parse with `tomllib`; stop mid-run (`close()` called early) still leaves valid JSON/XML/TOML; writing 0 rows gives valid `[]` / `<root></root>`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement**: TOML writes `[[records]]` per row (drop `None` values); XML uses `xml.sax.saxutils.escape` and a sanitized tag name via `re.sub(r"\W","_",k)`; CSV writer created once with fixed `fieldnames`, `restval=""`; JSON header/footer always written (empty file → `[]`).
- [ ] **Step 4: Run** → PASS. **Commit** `fix(sinks): valid JSON/CSV/XML/TOML/TOON output`.

---

### Task 13: Generator hygiene

**Files:**
- Create: `backend/tests/test_generator.py`
- Modify: `backend/core/generator.py`, `backend/worker.py`

**Interfaces:**
- Produces: `generate_row(schema: list, sensor_pool: list | None = None, step: int = 0, include_firmware: bool = True) -> dict`; `_timestamp` uses `datetime.now(timezone.utc).isoformat()`; `datetime` fields likewise timezone-aware.

- [ ] **Step 1: Write failing/characterization tests**: each of the 20 types returns the expected Python type; `null_percentage=100` → `None` always, `0` → never; `weights=[1,0]` always picks the first option; `choice` with empty options → `None`; timeseries with slope 1, amplitude 0, noise 0 at step 5 equals `base+5`; `_timestamp` ends with `+00:00`; `include_firmware=False` omits `firmware_ver`.
- [ ] **Step 2: Run** → new-behaviour tests FAIL. **Step 3: Implement.**
- [ ] **Step 4: Replace remaining `datetime.utcnow()` in `main.py`/`worker.py`** by aware equivalents; run `ruff check .` clean.
- [ ] **Step 5: Run** `pytest -v` → PASS. **Commit** `fix(generator): aware timestamps, optional firmware field, tests`.

---

### Task 14: Integration tests and final verification

**Files:**
- Create: `backend/tests/integration/test_sinks_integration.py`, `docs/SECURITY.md`
- Modify: `README.md`, `README.en.md` (short "Configuration / Security" section: new env vars, Redis password, download flow)

**Interfaces:**
- Consumes: all previous tasks.

- [ ] **Step 1: Write integration tests** marked `@pytest.mark.integration` using testcontainers: PostgreSQL sink inserts N rows and reads them back; MongoDB sink; MySQL sink; MQTT (mosquitto) publish/subscribe count; Kafka skipped unless Docker daemon has resources (mark `slow`).
- [ ] **Step 2: Run** `pytest -m integration -v` locally with Docker → PASS.
- [ ] **Step 3: End-to-end smoke**: `docker compose up --build -d`; via curl register → start a CSV simulation of 100 records → poll `/api/simulation/all` until `completed` → download via token → `python -c "import csv;print(sum(1 for _ in csv.DictReader(open('f.csv'))))"` prints `100`. Stop test: start 100000 records with `delay_seconds=0.01`, stop, status becomes `stopped`, file valid.
- [ ] **Step 4: Write `docs/SECURITY.md`** (threat notes, env vars, what is and is not guaranteed) and the README sections.
- [ ] **Step 5: Run** `ruff check . && pytest -v` → all green; confirm CI workflow passes on the branch. **Commit** `docs: security notes, integration tests`.

---

## Self-Review

- **Spec coverage:** hashing (T2), secrets (T5, T6), SSRF (T4), auth hardening (T2 username, T7 rate limit, T8 token), path safety (T3), quotas (T9), SCAN (T10), config validation (T9), state machine (T10), visible failures + heartbeat + history (T11), formats (T12), progress by time (T11), tz-aware/firmware/logging (T13, T1, T11), tests/CI/pins (T1, T14). Note: spec said history entries leak credentials; in fact they do not — the exposure is the RQ job payload, which T5 covers.
- **Found during planning, not in spec:** `FieldSchema` drops timeseries parameters and the Dockerfile is Python 3.9 — both fixed (T9, T1).
- **Types:** `transition`, `safe_name`, `resolve_inside`, `validate_url`, `encrypt_secrets/decrypt_secrets`, `get_redis` names are used identically across tasks.
