# Security notes

SynthDataFactory is a test-data generator meant to run on a trusted network. Phase 1 hardened the
obvious attack surface; this document states what is protected and, just as important, what is not.

## What is implemented

- **Passwords**: hashed with argon2id (`argon2-cffi`); legacy hashes are re-hashed on successful login.
- **Secrets at rest**: sink credentials (DB passwords, URIs, tokens, HTTP webhook URLs, whose path/query is often the secret) are Fernet-encrypted before they are
  stored in Redis or put in the RQ job payload, and decrypted only inside the worker.
  The key comes from `SDF_SECRET_KEY`, or is generated on first start and stored in
  `${DATA_DIR}/.sdf_secret_key` (shared by API and worker through the `data_output` mount; the dotfile is
  not listed and not downloadable).
- **SSRF**: HTTP sink targets are validated (scheme, ambiguous URL parsing, literal/decimal/hex IPs,
  resolved addresses). Link-local and cloud-metadata addresses (169.254.0.0/16, fe80::/10) are always rejected, also
  when embedded in IPv6 (IPv4-mapped, IPv4-compatible `::a.b.c.d`, NAT64 `64:ff9b::/96`, 6to4 `2002::/16`). Loopback and private
  ranges (127/8, RFC1918, 100.64/10, ::1, fc00::/7) are rejected when `SDF_BLOCK_PRIVATE_TARGETS=true`, which is the
  default in `docker-compose.yml` (the code default, used outside compose, is false; set `SDF_BLOCK_PRIVATE_TARGETS=false` to
  target local services). Redirects are not followed (a 3xx answer counts as a failed send) and the host is re-resolved
  before every send.
- **Downloads**: the frontend requests a single-use token (`POST /api/files/download-token/{file}`, valid
  60 s, bound to user + file) and downloads with `?dl=<token>`. The long-lived auth token never appears in a URL.
- **Path safety**: user/simulation names are sanitised and every file path is resolved inside the data dir.
- **Rate limiting** (Redis fixed window): login (per IP + account, per minute), registration (per IP, per
  hour), download tokens (per user, per minute), AI schema generation (per user, per minute).
- **Quotas**: max records, devices, concurrent simulations and storage per user. Storage is checked at start and again while a
  file run is writing (every 100 rows and at the end); a run that exceeds it stops as `error` ("storage quota exceeded"). `delay_seconds`
  is capped at 3600 and `total_records * delay_seconds` must fit in `SDF_JOB_TIMEOUT_SECONDS`. Request sizes are capped (100 fields,
  64-char field names, 1000 options of 256 chars, 2000-char AI descriptions).
- **Redis** requires a password (`REDIS_PASSWORD`, mandatory in `docker-compose.yml`) and is not published
  on a host port.
- **Sink errors**: for postgres, mysql, mongodb, kafka, rabbitmq and mqtt the user only sees a generic message ("Could not connect to <sink> target",
  "<sink> write failed"), so error text cannot be used to probe open/closed ports; the detail stays in the server log.
- **Logging**: driver errors are redacted; tracebacks are only logged when `SDF_LOG_TRACEBACKS` is truthy.

## Environment variables

Set them in `.env` (never commit it). Empty means default.

| Variable | Default | Meaning |
|---|---|---|
| `REDIS_PASSWORD` | required | Redis `requirepass` and client password |
| `SDF_SECRET_KEY` | auto-generated file | Fernet key for secrets at rest |
| `SDF_SECRET_KEY_FILE` | `${DATA_DIR}/.sdf_secret_key` | Where the generated key is stored |
| `GROQ_API_KEY` | empty | AI schema generation |
| `AUTH_TOKEN_TTL_SECONDS` | 604800 | Login token lifetime |
| `SDF_BLOCK_PRIVATE_TARGETS` | false (code) / true (compose) | Also reject RFC1918/private HTTP sink targets |
| `SDF_MAX_RECORDS` | 10000000 | Records per simulation |
| `SDF_MAX_DEVICES` | 10000 | Devices per simulation |
| `SDF_MAX_CONCURRENT_PER_USER` | 5 | Active simulations per user |
| `SDF_MAX_USER_STORAGE_MB` | 2048 | Output storage per user |
| `SDF_JOB_TIMEOUT_SECONDS` | 86400 | RQ job timeout |
| `SDF_MAX_CONSECUTIVE_ERRORS` | 20 | Sink errors in a row before the run fails |
| `SDF_HEARTBEAT_STALE_SECONDS` | 30 | Running/stopping sim without heartbeat is marked lost |
| `SDF_LOGIN_RATE_LIMIT` / `SDF_REGISTER_RATE_LIMIT` / `SDF_DOWNLOAD_TOKEN_RATE_LIMIT` / `SDF_AI_RATE_LIMIT` | 5 / 10 / 60 / 10 | Requests per window (AI: per user per minute) |
| `SDF_LOG_LEVEL`, `SDF_LOG_TRACEBACKS` | INFO, off | Logging |

## Network exposure and client IP

Rate limits key on the client IP. The API trusts the `X-Real-IP` header **only when the TCP peer is a
private or loopback address** (i.e. the bundled nginx proxy); from any other peer the header is ignored.
Because any LAN host is also a "private peer", the compose file publishes the raw API port on localhost only
(`127.0.0.1:8000:8000`); the frontend (port 80) proxies `/api` to the API inside the compose network.
If you expose the API port beyond localhost, put a reverse proxy in front that **overwrites** `X-Real-IP`
with the real client address, otherwise clients can spoof it and bypass the login/register rate limits.

## Simulation states

`queued -> running <-> paused -> completed | error | stopped`. Stopping a running or paused simulation first
sets `stopping`; `stopped` appears only after the worker has flushed and closed the output, so a file shown as
`stopped` is complete and downloadable. Queued simulations stop immediately.

## Secret key: back it up

If the key is lost or replaced, stored sink credentials and any queued jobs can no longer be decrypted.
Back up `data_output/.sdf_secret_key` (or keep `SDF_SECRET_KEY` in your secret manager). Do not delete the
`data_output` directory while jobs are queued.

## NOT guaranteed

- **CSV formula injection**: generated values starting with `=`, `+`, `-`, `@` are written as-is; opening a
  CSV in a spreadsheet can evaluate them. Generated data is synthetic, but user-defined choices are not escaped.
- **SSRF / DNS rebinding**: the host is re-resolved before each request, which narrows but does not close the
  time-of-check/time-of-use window. NAT64/6to4 forms are not unwrapped. `HTTP_PROXY`/`HTTPS_PROXY` environment
  variables are honoured by `requests` and would bypass the validated target; do not set them on the worker.
- **Other sinks** (Postgres, MySQL, MongoDB, Kafka, RabbitMQ, MQTT) connect to whatever host the user gives;
  the SSRF filter applies to the HTTP sink only. Run the stack where egress is restricted if that matters.
- **Redis password in process arguments**: it is passed on the `redis-server` command line, so it is visible
  in `docker inspect` and the container's process list (and `redis-cli -a` exposes it in argv).
- **No TLS**: the compose stack serves plain HTTP; put a TLS-terminating proxy in front for anything beyond localhost.
- Usernames ending in `-` plus 8 hex characters are rejected at registration (reserved: it is the shape of
  the file-owner key of legacy non-ASCII accounts).
- Auth tokens live in Redis for `AUTH_TOKEN_TTL_SECONDS`; there is no per-device session management.
- Simulation state and per-user indexes in Redis do not expire automatically.

## Upgrade notes

- Simulations that were queued or running when you upgrade are not in the new per-user index and disappear
  from the UI (their Redis hashes are not removed). Let them finish before upgrading.
- History entries written before the upgrade store naive ISO timestamps (no timezone); they may display
  shifted. New entries are UTC with an offset.
- Legacy files of users with non-ASCII usernames now live under the `owner_key` prefix
  (ASCII slug + `-` + 8 hex characters of a SHA-1); older files under the raw name are not matched.
