# Phase 1 — Security, correctness, tests/CI (design)

Date: 2026-12-26. Status: draft, awaiting approval.

## Context and roadmap

Goal of the whole effort: make SynthDataFactory a real replacement for commercial synthetic-data tools, for QA/test data, IoT/streaming, and tabular ML data.

Roadmap (each phase gets its own design, plan, review):

1. **Security, correctness, tests/CI** (this document)
2. Engine v2 (declarative schema, generator registry, relations, correlations, seeds, anomalies, v1 migrator)
3. Performance, formats, sinks (batch sinks, Parquet/JSONL/SQL, S3 etc., typed DB columns)
4. Learn from real data (light statistical profiling by default, SDV/CTGAN as optional image)
5. Frontend rewrite (Vite + Vue 3 + TypeScript, multi-stage Docker build)
6. README, screenshots, GIFs

Approach decision (already agreed): build a new engine with a generator registry (option B) rather than patching `generator.py`. Phase 1 does NOT touch generation logic beyond bug fixes.

## Goals

- Remove the known security holes in the API, worker and Redis usage.
- Fix state-machine and data-correctness bugs (stop/pause races, silent failures, invalid TOML/XML/CSV output).
- Add a test suite and CI so phases 2–6 can refactor safely.
- Keep the public API and UI working (no breaking changes in Phase 1).

## Non-goals

- New data types, new sinks, new formats, schema v2 (Phase 2–3).
- UI redesign (Phase 5). Only the minimal frontend changes needed for new auth/download flow.
- Full RBAC/SSO.

## Anti-goals

- A "hardening" that makes local single-user use painful (e.g. blocking `localhost` MQTT/HTTP targets by default).
- Breaking existing saved templates or the existing endpoints.

## Work items

### Security
1. **Password hashing**: argon2id via `argon2-cffi`. Existing SHA-256 users are verified once with the legacy path and transparently re-hashed on successful login.
2. **Secrets in Redis**: sink credentials (passwords, URIs with credentials, API tokens) are encrypted with Fernet (`SDF_SECRET_KEY` env; auto-generated and persisted to a volume file if unset, with a startup warning). Worker decrypts. History entries and status hashes never contain credentials. `docker-compose.yml`: Redis gets `requirepass` (`REDIS_PASSWORD`) and is no longer published on host port 6379.
3. **SSRF**: HTTP sink target is validated at start time and again at connect time. Always blocked: link-local/metadata (169.254.0.0/16, fd00:ec2::254), non-http(s) schemes. Private/loopback ranges allowed by default (self-hosted testing tool) and blockable with `SDF_BLOCK_PRIVATE_TARGETS=true`. Same validation applies to webhook-like targets.
4. **Auth hardening**: login/register rate limit (Redis counters per IP+username, 429), constant-time comparisons, username normalization collision check, token revocation on logout kept. `?token=` in query string removed for downloads; replaced by short-lived (60 s) single-purpose signed download token from `POST /api/files/download-token/{filename}`. Bearer header still works.
5. **Path safety**: `simulation_name` and filenames sanitized (`[A-Za-z0-9._-]`, length cap); download resolves path and verifies it stays inside `DATA_DIR`.
6. **Quotas** (env-configurable, with defaults): max `total_records` per simulation, max `device_count`, max concurrent simulations per user, max stored file size per user. Reject with 422/429 and a clear message. `job_timeout=-1` replaced by a configurable large cap.
7. **Redis scanning**: replace `KEYS` with a per-user set index (`user_sims:{user}`) plus `SCAN` fallback.
8. **Config validation**: `target_type` becomes an enum; `file_format` an enum; required sink fields validated per target at `/start` (today it fails inside the worker).

### Correctness
1. **State machine**: allowed transitions `queued→running→{paused↔running}→{completed|stopped|error}`. Transitions done atomically (Lua script or `WATCH`). Terminal states are never overwritten by stop/pause/resume; worker never overwrites `stopped`.
2. **Failures are visible**: sink/generation exceptions count into `errors` and `last_error` in the status hash; after N consecutive failures (configurable) the simulation ends as `error` with the message. Sink setup failure also records the message. History records final status accurately (today `error` is dropped and `completed_records` is wrong for failures).
3. **Worker death**: worker writes a heartbeat (`hb` timestamp) every few seconds; API reports a `running` simulation with a stale heartbeat as `error: worker lost`. RQ worker configured with failure callback.
4. **File formats**: TOML written as valid array of tables (`[[records]]`); XML keys sanitized and values escaped, `None` handled; CSV fieldnames fixed from schema (+ metadata fields) so null/missing fields never shift columns; JSON/XML closing guaranteed on stop/error via `try/finally`. Output filenames use sim_id uniqueness already; keep.
5. Progress counter updated by time (≥ every 0.5 s) as well as by count, so slow sinks and delays show progress.
6. `datetime.utcnow()` replaced by timezone-aware UTC. Hard-coded `firmware_ver` removed from multi-sensor rows (kept behind an optional flag to stay compatible; real device attributes arrive in Phase 2).
7. Bare `except:` removed; errors logged with `logging` (structured, level via env) instead of `print`.

### Tests and CI
- `pytest` suite under `backend/tests/`: generator (all types, weights, nulls), each file sink round-trip (JSON/CSV/XML/TOML/TOON parse back), state machine transitions (fakeredis), API (auth, ownership/isolation, quotas, validation, path traversal, download token), SSRF validator, password migration.
- DB/MQ sinks tested with `testcontainers` in an optional marker (`-m integration`), unit-tested with mocks by default.
- `ruff` lint + format check. Dependencies pinned in `requirements.txt` (+ `requirements-dev.txt`).
- GitHub Actions: lint + unit tests on push/PR; integration job on schedule/manual.

## Constraints
- Python 3.12 backend, FastAPI, Redis, RQ stay. Docker Compose stays the deployment unit.
- No breaking API change: new fields are optional, old endpoints keep their paths. The only behavioural change is `?token=` removal for downloads; the frontend is updated in the same change.

## Approaches considered
1. **Patch in place, minimal** — fastest but leaves the race conditions and untested code; rejected.
2. **Fix + test harness first, then fix under test (chosen)** — write characterization tests for current behaviour where it is right, then fix each item with a failing test first. Slower start, safe base for Phase 2 rewrite.
3. **Rewrite API now alongside the engine** — mixes two risky changes; rejected.

## Calls made by me (please check)
- Argon2id with transparent migration of old hashes.
- Private IP ranges allowed by default; only metadata/link-local always blocked.
- `SDF_SECRET_KEY` auto-generated if missing (convenient for local use, warns loudly).
- Redis password required in compose; Redis port no longer published.
- Download token flow replaces `?token=`.

## Left to the builder
Exact quota defaults, Lua vs WATCH for transitions, module layout of `backend/` (suggest `api/`, `core/`, `security/`, `tests/`), log format.
