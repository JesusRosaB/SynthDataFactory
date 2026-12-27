import re
import time
import uuid
import os
import json
import math
import logging
import unicodedata
import hashlib
import ipaddress
import secrets
import redis.exceptions as redis_exc
from datetime import datetime, timezone
from enum import Enum
from fastapi import FastAPI, HTTPException, Depends, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from typing import List, Optional, Dict, Any
from rq import Queue
from config import Config, env_int
import limits
from worker import simulation_task
from redis_client import get_redis
from i18n import TEXTS
from core import quotas, state
from core.ai_schema import normalize_ai_field
from security import passwords, ratelimit, secretbox, ssrf
from security.paths import file_owner, owner_key, resolve_inside

# Import GROQ (optional)
try:
    from groq import Groq
except ImportError:
    Groq = None


def _r():
    return get_redis()


def _q():
    return Queue(connection=get_redis())


class TargetType(str, Enum):
    file = "file"
    mqtt = "mqtt"
    kafka = "kafka"
    http = "http"
    rabbitmq = "rabbitmq"
    postgres = "postgres"
    mongodb = "mongodb"
    mysql = "mysql"


class FileFormat(str, Enum):
    json = "json"
    csv = "csv"
    xml = "xml"
    toml = "toml"
    toon = "toon"


# Exactly the types core/generator.py supports and the UI offers.
ALLOWED_FIELD_TYPES = (
    "int float name email city country phone address company job ip_address latitude longitude "
    "credit_card iban url choice datetime uuid timeseries"
).split()

# Required fields per target (all must be non-blank).
TARGET_REQUIRED = {
    "file": [],
    "mqtt": ["mqtt_host", "mqtt_topic"],
    "kafka": ["kafka_bootstrap", "kafka_topic"],
    "http": ["http_url"],
    "rabbitmq": ["rabbitmq_host", "rabbitmq_queue"],
    "postgres": ["postgres_host", "postgres_db", "postgres_user", "postgres_password"],
    "mongodb": ["mongodb_db"],
    "mysql": ["mysql_host", "mysql_db", "mysql_user", "mysql_password"],
}


_BLANK_TO_NONE = ("min", "max", "base_value", "trend_slope", "seasonal_amplitude", "seasonal_period", "noise_level")


class FieldSchema(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    name: str = Field(
        ..., description="Nombre del campo / Field Name", example="temperature", max_length=limits.MAX_FIELD_NAME_LEN
    )
    type: str = Field(..., description="Tipo de dato / Data Type (int, float, choice, city...)", example="float")
    options: Optional[List[str]] = Field(
        None, description="Opciones para 'choice' / Options for 'choice'", max_length=limits.MAX_OPTIONS
    )
    weights: Optional[List[float]] = Field(
        None, description="Pesos probabilísticos / Probabilistic weights", max_length=limits.MAX_OPTIONS
    )
    min: Optional[float] = Field(None, description="Valor mínimo / Min value")
    max: Optional[float] = Field(None, description="Valor máximo / Max value")
    null_percentage: int = Field(0, description="% Nulos / % Nulls", ge=0, le=100)
    base_value: Optional[float] = Field(None, description="Timeseries: valor base / base value")
    trend_slope: Optional[float] = Field(None, description="Timeseries: pendiente / trend slope")
    seasonal_amplitude: Optional[float] = Field(None, description="Timeseries: amplitud estacional")
    seasonal_period: Optional[float] = Field(None, description="Timeseries: periodo estacional")
    noise_level: Optional[float] = Field(None, description="Timeseries: nivel de ruido / noise level")

    @model_validator(mode="before")
    @classmethod
    def _blank_numbers_are_none(cls, data):
        # the UI sends "" when a numeric input is cleared
        if isinstance(data, dict):
            data = {
                k: (None if k in _BLANK_TO_NONE and isinstance(v, str) and not v.strip() else v)
                for k, v in data.items()
            }
        return data

    @field_validator("options")
    @classmethod
    def _check_options(cls, v):
        if v is not None and any(len(o) > limits.MAX_OPTION_LEN for o in v):
            raise ValueError(f"each option must be at most {limits.MAX_OPTION_LEN} characters")
        return v

    @field_validator("type")
    @classmethod
    def _check_type(cls, v):
        if v not in ALLOWED_FIELD_TYPES:
            raise ValueError(f"unknown field type {v!r}; allowed: {', '.join(ALLOWED_FIELD_TYPES)}")
        return v

    @model_validator(mode="after")
    def _check_shape(self):
        if self.weights is not None and len(self.weights) == 0:
            self.weights = None  # the UI sends [] when the weights box is cleared
        if self.weights is not None and not all(math.isfinite(w) for w in self.weights):
            raise ValueError(f"field {self.name!r}: weights must be finite")
        if self.type == "choice":
            if not self.options:
                raise ValueError(f"field {self.name!r}: 'choice' requires non-empty options")
            if self.weights is not None:
                if len(self.weights) != len(self.options):
                    raise ValueError(f"field {self.name!r}: weights length must equal options length")
                if any(w < 0 for w in self.weights) or sum(self.weights) <= 0:
                    raise ValueError(f"field {self.name!r}: weights must be >= 0 with a positive sum")
        if self.type == "int" and self.min is None and self.max is not None and self.max < 0:
            # the generator's default min for int is 0 -> randrange(0, max) is empty for every row
            raise ValueError(f"field {self.name!r}: max < 0 requires an explicit min <= max (the default min is 0)")
        if self.type in ("int", "float") and self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError(f"field {self.name!r}: min must be <= max")
        return self


# Optional settings where null / blank means "use the default".
_DEFAULTED = (
    "mqtt_port",
    "postgres_port",
    "postgres_table",
    "mongodb_uri",
    "mongodb_collection",
    "mysql_port",
    "mysql_table",
    "file_format",
)


_PORT_FIELDS = ("mqtt_port", "postgres_port", "mysql_port")


class SimConfig(BaseModel):
    model_config = ConfigDict(use_enum_values=True, allow_inf_nan=False)

    simulation_name: str = Field(
        ..., description="Nombre de simulación / Simulation Name", max_length=limits.MAX_SIM_NAME_LEN
    )
    total_records: int = Field(..., description="Total registros / Total records", gt=0)
    delay_seconds: float = Field(
        0, description="Retraso (segundos) / Delay (seconds)", ge=0, le=limits.MAX_DELAY_SECONDS
    )
    device_count: int = Field(1, description="Cantidad dispositivos / Device count", gt=0)

    target_type: TargetType = Field(
        ..., description="Destino (file, mqtt, kafka, http, rabbitmq, postgres, mongodb, mysql) / Target type"
    )
    file_format: Optional[FileFormat] = Field("json", description="Formato de archivo / File format")

    mqtt_host: Optional[str] = Field(None, description="MQTT Host")
    mqtt_port: Optional[int] = Field(1883, description="MQTT Port")
    mqtt_topic: Optional[str] = Field(None, description="MQTT Topic")
    kafka_bootstrap: Optional[str] = Field(None, description="Kafka Bootstrap Servers")
    kafka_topic: Optional[str] = Field(None, description="Kafka Topic")
    http_url: Optional[str] = Field(None, description="HTTP Webhook URL")
    rabbitmq_host: Optional[str] = Field(None, description="RabbitMQ Host")
    rabbitmq_queue: Optional[str] = Field(None, description="RabbitMQ Queue")
    postgres_host: Optional[str] = Field(None, description="PostgreSQL Host")
    postgres_port: Optional[int] = Field(5432, description="PostgreSQL Port")
    postgres_db: Optional[str] = Field(None, description="PostgreSQL Database")
    postgres_user: Optional[str] = Field(None, description="PostgreSQL User")
    postgres_password: Optional[str] = Field(None, description="PostgreSQL Password")
    postgres_table: Optional[str] = Field("synthetic_data", description="PostgreSQL Table")
    mongodb_uri: Optional[str] = Field("mongodb://localhost:27017", description="MongoDB URI")
    mongodb_db: Optional[str] = Field(None, description="MongoDB Database")
    mongodb_collection: Optional[str] = Field("synthetic_data", description="MongoDB Collection")
    mysql_host: Optional[str] = Field(None, description="MySQL Host")
    mysql_port: Optional[int] = Field(3306, description="MySQL Port")
    mysql_db: Optional[str] = Field(None, description="MySQL Database")
    mysql_user: Optional[str] = Field(None, description="MySQL User")
    mysql_password: Optional[str] = Field(None, description="MySQL Password")
    mysql_table: Optional[str] = Field("synthetic_data", description="MySQL Table")

    schema_fields: List[FieldSchema] = Field(
        ..., description="Esquema de campos / Field Schema", max_length=limits.MAX_SCHEMA_FIELDS
    )

    @model_validator(mode="before")
    @classmethod
    def _blank_ports_are_none(cls, data):
        # the UI sends "" when a port input is cleared -> fall back to the default
        if isinstance(data, dict):
            data = {
                k: (None if k in _PORT_FIELDS and isinstance(v, str) and not v.strip() else v) for k, v in data.items()
            }
        return data

    @model_validator(mode="after")
    def _check_target_fields(self):
        for name in _DEFAULTED:
            v = getattr(self, name)
            if v is None or (isinstance(v, str) and not v.strip()):
                setattr(self, name, type(self).model_fields[name].default)
        target = self.target_type.value if isinstance(self.target_type, TargetType) else self.target_type
        missing = [f for f in TARGET_REQUIRED[target] if not str(getattr(self, f) or "").strip()]
        if missing:
            raise ValueError(f"target_type '{target}' requires: {', '.join(missing)}")
        return self


class SimulationResponse(BaseModel):
    message: str
    sim_id: str


class StopResponse(BaseModel):
    message: str


class FileListResponse(BaseModel):
    files: List[str]


class AISchemaRequest(BaseModel):
    description: str = Field(
        ...,
        description="Descripción de los datos a simular / Description of data to simulate",
        example="Sensores IoT de temperatura y humedad",
        max_length=limits.MAX_AI_DESCRIPTION_LEN,
    )


class AISchemaResponse(BaseModel):
    schema_fields: List[FieldSchema]
    simulation_name: str
    suggested_records: int
    suggested_target_type: Optional[str] = None
    suggested_sink_config: Optional[Dict[str, Any]] = None


class AuthRegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)


class AuthLoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=128)


class AuthResponse(BaseModel):
    message: str
    token: str
    username: str


class AuthMeResponse(BaseModel):
    username: str


_USERNAME_ALLOWED = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_-")


def _sanitize_username(username: str) -> str:
    folded = unicodedata.normalize("NFKC", username).lower()
    return "".join(ch for ch in folded if ch in _USERNAME_ALLOWED)


_RESERVED_OWNER_SUFFIX = re.compile(r"-[0-9a-f]{8}$")  # shape of owner_key() of non-ASCII legacy users


def _legacy_username(username: str) -> str:
    """Pre-argon2 sanitizer (kept so existing non-ASCII accounts stay reachable)."""
    return "".join(ch for ch in username.strip().lower() if ch.isalnum() or ch in ("_", "-"))


LOGIN_WINDOW_SECONDS = 60
REGISTER_WINDOW_SECONDS = 3600
AI_WINDOW_SECONDS = 60


def _peer_host(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


def _client_ip(request: Request) -> str:
    """Peer address; X-Real-IP is honoured only when the peer is a private/loopback proxy."""
    peer = _peer_host(request)
    try:
        addr = ipaddress.ip_address(peer) if peer else None
    except ValueError:
        addr = None
    if addr is not None and (addr.is_private or addr.is_loopback):
        hint = (request.headers.get("x-real-ip") or "").strip()
        try:
            return str(ipaddress.ip_address(hint))
        except ValueError:
            pass
    return peer or "unknown"


def _ai_name(v) -> str:
    return v.strip()[:100] if isinstance(v, str) and v.strip() else "AI_Generated_Simulation"


def _ai_records(v) -> int:
    if isinstance(v, bool):
        return 100
    try:
        n = int(float(v.strip() if isinstance(v, str) else v))
    except (TypeError, ValueError, OverflowError):
        return 100
    return n if n >= 1 else 100


def _rl_username(name: str) -> str:
    return name if len(name) <= 64 else hashlib.sha256(name.encode("utf-8")).hexdigest()


def _resolve_login_account(raw_username: str) -> str:
    """Account name login will actually use: legacy key first, else the normalized name."""
    username = _sanitize_username(raw_username)
    legacy = _legacy_username(raw_username)
    if legacy != username and _r().exists(f"user:{legacy}"):
        # legacy account (pre strict normalization) takes precedence over the stripped name
        return legacy
    return username


def _enforce(key: str, limit: int, window: int) -> None:
    if not ratelimit.hit(key, limit, window):
        raise HTTPException(
            status_code=429,
            detail="Too many attempts, try again later",
            headers={"Retry-After": str(ratelimit.retry_after(key, window))},
        )


def _extract_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ")
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def _resolve_user_from_token(token: Optional[str]) -> str:
    if not token:
        raise HTTPException(status_code=401, detail="Missing authentication token")
    username_raw = _r().get(f"auth_token:{token}")
    if not username_raw:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return username_raw.decode("utf-8")


def get_current_user(authorization: Optional[str] = Header(None, alias="Authorization")) -> str:
    token = _extract_token(authorization)
    return _resolve_user_from_token(token)


DOWNLOAD_TOKEN_TTL = 60


def _consume_download_token(token: str) -> Optional[Dict[str, str]]:
    """Atomically read-and-delete a single-use download token; None if absent/expired."""
    key = f"dl_token:{token}"
    r = _r()
    try:
        raw = r.getdel(key)
    except (AttributeError, redis_exc.ResponseError):
        pipe = r.pipeline(transaction=True)
        pipe.get(key)
        pipe.delete(key)
        raw = pipe.execute()[0]
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def get_current_user_for_download(
    filename: str,
    dl: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None, alias="Authorization"),
) -> str:
    """Bearer header, or a single-use `?dl=` token bound to this exact file. Never the auth token."""
    bearer_token = _extract_token(authorization)
    if bearer_token:
        return _resolve_user_from_token(bearer_token)
    if not dl:
        raise HTTPException(status_code=401, detail="Missing authentication token")
    data = _consume_download_token(dl)
    if not data or data.get("filename") != filename or not data.get("user"):
        raise HTTPException(status_code=401, detail="Invalid or expired download token")
    return str(data["user"])


def create_app(lang: str = "es") -> FastAPI:
    """
    Crea una instancia de FastAPI configurada con el idioma especificado.
    """
    t = TEXTS.get(lang, TEXTS["es"])
    meta = t["meta"]
    endpoints = t["endpoints"]

    tags_metadata = meta["tags"]

    tag_sim = tags_metadata[0]["name"]
    tag_files = tags_metadata[1]["name"]

    app = FastAPI(
        title=meta["title"],
        description=meta["description"],
        version="3.0.1",
        contact={"name": meta["contact_name"], "url": "https://github.com/JesusRosaB/SynthDataFactory"},
        license_info={"name": "MIT", "url": "https://opensource.org/licenses/MIT"},
        openapi_tags=tags_metadata,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        # never echo the submitted values (they may be secrets, or NaN/inf which JSON cannot encode)
        detail = [
            {"type": e.get("type"), "loc": list(e.get("loc", ())), "msg": str(e.get("msg", ""))} for e in exc.errors()
        ]
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.post(
        "/api/auth/register",
        response_model=AuthResponse,
        tags=["Authentication"],
        summary="Registrar usuario / Register user",
    )
    def register_user(payload: AuthRegisterRequest, request: Request):
        _enforce(
            f"register:{_client_ip(request)}",
            env_int("SDF_REGISTER_RATE_LIMIT", 10),
            REGISTER_WINDOW_SECONDS,
        )
        username = _sanitize_username(payload.username)
        if len(username) < 3:
            raise HTTPException(status_code=400, detail="Invalid username")
        if _RESERVED_OWNER_SUFFIX.search(username):
            raise HTTPException(
                status_code=400,
                detail="Invalid username: names ending in '-' followed by 8 hex characters are reserved",
            )

        user_key = f"user:{username}"
        if _r().exists(user_key) or _r().exists(f"user:{_legacy_username(payload.username)}"):
            raise HTTPException(status_code=409, detail="User already exists")

        pwd_hash = passwords.hash_password(payload.password)
        _r().hset(
            user_key,
            mapping={
                "username": username,
                "password_hash": pwd_hash,
                "created_at": datetime.now(timezone.utc).isoformat(),
            },
        )

        token = secrets.token_urlsafe(32)
        _r().setex(f"auth_token:{token}", Config.AUTH_TOKEN_TTL_SECONDS, username)
        return {"message": "User registered", "token": token, "username": username}

    @app.post("/api/auth/login", response_model=AuthResponse, tags=["Authentication"], summary="Iniciar sesión / Login")
    def login_user(payload: AuthLoginRequest, request: Request):
        username = _resolve_login_account(payload.username)
        rl_key = f"login:{_client_ip(request)}:{_rl_username(username)}"
        _enforce(rl_key, env_int("SDF_LOGIN_RATE_LIMIT", 5), LOGIN_WINDOW_SECONDS)
        user_key = f"user:{username}"
        if not _r().exists(user_key):
            raise HTTPException(status_code=401, detail="Invalid credentials")

        user_data = _r().hgetall(user_key)
        salt = user_data.get(b"salt", b"").decode("utf-8")
        stored_hash = user_data.get(b"password_hash", b"").decode("utf-8")
        ok, needs_rehash = passwords.verify_password(payload.password, stored_hash, salt)
        if not ok:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        if needs_rehash:
            _r().hset(user_key, "password_hash", passwords.hash_password(payload.password))
            _r().hdel(user_key, "salt")

        ratelimit.reset(rl_key)
        token = secrets.token_urlsafe(32)
        _r().setex(f"auth_token:{token}", Config.AUTH_TOKEN_TTL_SECONDS, username)
        return {"message": "Login successful", "token": token, "username": username}

    @app.post("/api/auth/logout", tags=["Authentication"], summary="Cerrar sesión / Logout")
    def logout_user(authorization: Optional[str] = Header(None, alias="Authorization")):
        token = _extract_token(authorization)
        if token:
            _r().delete(f"auth_token:{token}")
        return {"message": "Logged out"}

    @app.get(
        "/api/auth/me", response_model=AuthMeResponse, tags=["Authentication"], summary="Usuario actual / Current user"
    )
    def auth_me(current_user: str = Depends(get_current_user)):
        return {"username": current_user}

    @app.post(
        "/api/simulation/start",
        response_model=SimulationResponse,
        tags=[tag_sim],
        summary=endpoints["start"]["summary"],
        description=endpoints["start"]["desc"],
    )
    def start_simulation(config: SimConfig, current_user: str = Depends(get_current_user)):
        if config.target_type == "http":
            try:
                ssrf.validate_url(config.http_url or "")
            except ValueError as e:
                raise HTTPException(status_code=422, detail=str(e))
        config_payload = config.model_dump(exclude_none=True)
        config_payload["owner_user"] = current_user
        try:
            quotas.check_start(current_user, config_payload, _r(), Config.DATA_DIR)
        except quotas.QuotaError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        try:
            encrypted_payload = secretbox.encrypt_secrets(config_payload)
        except Exception:
            logging.getLogger(__name__).exception("Failed to encrypt simulation secrets")
            raise HTTPException(status_code=500, detail="Could not secure simulation credentials")
        sim_id = str(uuid.uuid4())[:8]

        _r().hset(
            f"sim_status:{sim_id}",
            mapping={
                "owner": current_user,
                "name": config.simulation_name,
                "status": "queued",
                "total": config.total_records,
                "current": 0,
            },
        )
        state.register_sim(_r(), current_user, sim_id)

        try:
            _q().enqueue(simulation_task, sim_id, encrypted_payload, job_timeout=quotas.job_timeout_seconds())
        except Exception:
            _r().delete(f"sim_status:{sim_id}")
            _r().srem(f"user_sims:{current_user}", sim_id)
            logging.getLogger(__name__).exception("Failed to enqueue simulation")
            raise HTTPException(status_code=503, detail="Could not queue simulation")

        return {"message": endpoints["start"]["response"], "sim_id": sim_id}

    def _check_sim_owner(sim_id: str, current_user: str, not_found: str) -> None:
        key = f"sim_status:{sim_id}"
        if not _r().exists(key):
            raise HTTPException(status_code=404, detail=not_found)
        owner_raw = _r().hget(key, "owner")
        owner = owner_raw.decode("utf-8") if owner_raw else ""
        if owner != current_user:
            raise HTTPException(status_code=403, detail="Forbidden")

    @app.post(
        "/api/simulation/stop/{sim_id}",
        response_model=StopResponse,
        tags=[tag_sim],
        summary=endpoints["stop"]["summary"],
        description=endpoints["stop"]["desc"],
    )
    def stop_simulation(sim_id: str, current_user: str = Depends(get_current_user)):
        _check_sim_owner(sim_id, current_user, endpoints["stop"]["error_404"])
        # queued sims have no worker running yet: stop them directly. Running/paused ones become
        # `stopping`; the worker sets `stopped` once the sink is closed (output file complete).
        if not (
            state.transition(_r(), sim_id, "stopped", {"queued"})
            or state.transition(_r(), sim_id, "stopping", {"running", "paused"})
        ):
            if state.get_status(_r(), sim_id) == "stopping":
                return {"message": "stop already requested"}
            raise HTTPException(status_code=409, detail="Simulation already finished")
        return {"message": endpoints["stop"]["response"]}

    @app.post(
        "/api/simulation/pause/{sim_id}",
        response_model=StopResponse,
        tags=[tag_sim],
        summary="Pausar simulación / Pause simulation",
        description="Pausa temporalmente una simulación en ejecución / Temporarily pauses a running simulation",
    )
    def pause_simulation(sim_id: str, current_user: str = Depends(get_current_user)):
        _check_sim_owner(sim_id, current_user, "Simulation not found")
        if not state.transition(_r(), sim_id, "paused"):
            raise HTTPException(status_code=409, detail="Simulation is not running")
        return {"message": "Simulation paused successfully"}

    @app.post(
        "/api/simulation/resume/{sim_id}",
        response_model=StopResponse,
        tags=[tag_sim],
        summary="Reanudar simulación / Resume simulation",
        description="Reanuda una simulación pausada / Resumes a paused simulation",
    )
    def resume_simulation(sim_id: str, current_user: str = Depends(get_current_user)):
        _check_sim_owner(sim_id, current_user, "Simulation not found")
        if not state.transition(_r(), sim_id, "running", {"paused"}):
            raise HTTPException(status_code=409, detail="Simulation is not paused")
        return {"message": "Simulation resumed successfully"}

    @app.get(
        "/api/simulation/all", tags=[tag_sim], summary=endpoints["all"]["summary"], description=endpoints["all"]["desc"]
    )
    def get_all_status(current_user: str = Depends(get_current_user)):
        sims = state.list_user_sims(_r(), current_user)
        try:
            stale_after = env_int("SDF_HEARTBEAT_STALE_SECONDS", 30)
        except ValueError:
            stale_after = 30
        now = time.time()
        for sim_id, data in sims.items():
            # Only `running` sims are checked. A missing `hb` (sims created before heartbeats
            # existed) is never treated as stale; new sims get `hb` in the queued->running transition.
            if data.get("status") not in ("running", "stopping"):
                continue
            try:
                hb = float(data["hb"])
            except (KeyError, ValueError):
                continue
            if now - hb > stale_after and state.transition(
                _r(), sim_id, "error", {"running", "stopping"}, last_error="worker lost"
            ):
                data["status"] = "error"
                data["last_error"] = "worker lost"
        return sims

    @app.get(
        "/api/simulation/history",
        tags=[tag_sim],
        summary="Obtener histórico de simulaciones / Get simulation history",
        description="Retorna las últimas 100 simulaciones completadas / Returns last 100 completed simulations",
    )
    def get_simulation_history(current_user: str = Depends(get_current_user)):
        history_items = _r().lrange("sim_history", 0, 99)
        history = []
        for item in history_items:
            try:
                parsed = json.loads(item.decode("utf-8"))
                if parsed.get("owner_user") == current_user:
                    history.append(parsed)
            except:
                continue
        return {"history": history}

    @app.get(
        "/api/simulation/stats",
        tags=[tag_sim],
        summary="Obtener estadísticas agregadas / Get aggregated statistics",
        description="Calcula métricas del histórico de simulaciones / Calculates metrics from simulation history",
    )
    def get_simulation_stats(current_user: str = Depends(get_current_user)):
        history_items = _r().lrange("sim_history", 0, 99)
        history = []
        for item in history_items:
            try:
                parsed = json.loads(item.decode("utf-8"))
                if parsed.get("owner_user") == current_user:
                    history.append(parsed)
            except:
                continue

        if not history:
            return {
                "total_simulations": 0,
                "total_records": 0,
                "avg_duration": 0,
                "by_status": {},
                "by_format": {},
                "recent_activity": [],
            }

        # Calcular estadísticas
        total_simulations = len(history)
        total_records = sum(item.get("completed_records", 0) for item in history)
        total_duration = sum(item.get("duration_seconds", 0) for item in history)
        avg_duration = round(total_duration / total_simulations, 2) if total_simulations > 0 else 0

        # Distribución por estado
        by_status = {}
        for item in history:
            status = item.get("status", "unknown")
            by_status[status] = by_status.get(status, 0) + 1

        # Distribución por formato
        by_format = {}
        for item in history:
            fmt = item.get("file_format", "unknown")
            by_format[fmt] = by_format.get(fmt, 0) + 1

        # Actividad reciente (últimas 10)
        recent_activity = []
        for item in history[:10]:
            recent_activity.append(
                {
                    "name": item.get("name", "Unknown"),
                    "status": item.get("status", "unknown"),
                    "records": item.get("completed_records", 0),
                    "end_time": item.get("end_time", ""),
                }
            )

        return {
            "total_simulations": total_simulations,
            "total_records": total_records,
            "avg_duration": avg_duration,
            "by_status": by_status,
            "by_format": by_format,
            "recent_activity": recent_activity,
        }

    @app.get(
        "/api/files",
        response_model=FileListResponse,
        tags=[tag_files],
        summary=endpoints["list_files"]["summary"],
        description=endpoints["list_files"]["desc"],
    )
    def list_files(current_user: str = Depends(get_current_user)):
        if not os.path.exists(Config.DATA_DIR):
            return {"files": []}
        all_files = os.listdir(Config.DATA_DIR)
        owner = owner_key(current_user)
        prefix = f"{owner}__"
        visible_files = [
            f for f in all_files if not f.startswith(".") and f.startswith(prefix) and file_owner(f) == owner
        ]
        visible_files = [f[len(prefix) :] for f in visible_files]
        visible_files.sort(reverse=True)
        return {"files": visible_files}

    def _owned_file_path(current_user: str, filename: str) -> Optional[str]:
        owner = owner_key(current_user)
        try:
            stored = f"{owner}__{filename}"
            if file_owner(stored) != owner:
                return None
            path = resolve_inside(Config.DATA_DIR, stored)
        except ValueError:
            return None
        return path if os.path.isfile(path) else None

    @app.get(
        "/api/files/download/{filename}",
        tags=[tag_files],
        summary=endpoints["download"]["summary"],
        description=endpoints["download"]["desc"],
    )
    def download_file(filename: str, current_user: str = Depends(get_current_user_for_download)):
        path = _owned_file_path(current_user, filename)
        if path is None:
            raise HTTPException(status_code=404, detail=endpoints["download"]["error_404"])
        return FileResponse(path, filename=filename)

    @app.post("/api/files/download-token/{filename}", tags=[tag_files])
    def create_download_token(filename: str, current_user: str = Depends(get_current_user)):
        if _owned_file_path(current_user, filename) is None:
            raise HTTPException(status_code=404, detail=endpoints["download"]["error_404"])
        _enforce(
            f"dltoken:{_rl_username(current_user)}",
            env_int("SDF_DOWNLOAD_TOKEN_RATE_LIMIT", 60),
            LOGIN_WINDOW_SECONDS,
        )
        token = secrets.token_urlsafe(32)
        _r().setex(
            f"dl_token:{token}",
            DOWNLOAD_TOKEN_TTL,
            json.dumps({"user": current_user, "filename": filename}),
        )
        return {"token": token, "expires_in": DOWNLOAD_TOKEN_TTL}

    @app.post(
        "/api/ai/generate-schema",
        response_model=AISchemaResponse,
        tags=["AI Assistant"],
        summary="Generar esquema con IA / Generate schema with AI",
        description="Utiliza GROQ AI para generar automáticamente un esquema de datos basado en la descripción / Uses GROQ AI to automatically generate a data schema based on description",
    )
    def generate_schema_with_ai(request: AISchemaRequest, current_user: str = Depends(get_current_user)):
        _enforce(f"ai:{current_user}", env_int("SDF_AI_RATE_LIMIT", 10), AI_WINDOW_SECONDS)
        if not Groq:
            raise HTTPException(status_code=500, detail="GROQ library not installed")

        if not Config.GROQ_API_KEY:
            raise HTTPException(status_code=500, detail="GROQ_API_KEY not configured in environment variables")

        try:
            client = Groq(api_key=Config.GROQ_API_KEY)

            prompt = f"""Eres un asistente experto en diseño de datos sintéticos. Genera un esquema JSON para simular datos basándote en esta descripción:

"{request.description}"

Debes responder ÚNICAMENTE con un objeto JSON válido con esta estructura exacta (sin markdown, sin explicaciones):
{{
  "simulation_name": "nombre descriptivo para la simulación",
  "suggested_records": número_de_registros_sugerido,
  "suggested_target_type": "file|mqtt|kafka|http|rabbitmq|postgres|mongodb|mysql",
  "suggested_sink_config": {{
    "file_format": "json|csv|xml|toml|toon",
    "mqtt_host": "...",
    "mqtt_topic": "...",
    "kafka_bootstrap": "...",
    "kafka_topic": "...",
    "http_url": "...",
    "rabbitmq_host": "...",
    "rabbitmq_queue": "...",
    "postgres_host": "...",
    "postgres_port": 5432,
    "postgres_db": "...",
    "postgres_user": "...",
    "postgres_table": "...",
    "mongodb_uri": "mongodb://localhost:27017",
    "mongodb_db": "...",
    "mongodb_collection": "...",
    "mysql_host": "...",
    "mysql_port": 3306,
    "mysql_db": "...",
    "mysql_user": "...",
    "mysql_table": "..."
  }},
  "schema_fields": [
    {{
      "name": "nombre_campo",
      "type": "tipo_campo",
      "min": valor_minimo (solo para int/float),
      "max": valor_maximo (solo para int/float),
      "options": ["opcion1", "opcion2"] (solo para choice),
      "null_percentage": 0,
      "base_value": 50,
      "trend_slope": 0.1,
      "seasonal_amplitude": 5,
      "seasonal_period": 24,
      "noise_level": 1
    }}
  ]
}}

Tipos disponibles: "int", "float", "name", "email", "city", "country", "phone", "address", "company", "job", "ip_address", "latitude", "longitude", "credit_card", "iban", "url", "choice", "datetime", "uuid", "timeseries"

Si no hay contexto técnico de integración, usa "suggested_target_type": "file" y "file_format": "json".
Solo incluye en suggested_sink_config los campos relevantes para el target elegido.

Ejemplos:
- Para temperatura: {{"name": "temperatura", "type": "float", "min": 20, "max": 80, "null_percentage": 0}}
- Para estado: {{"name": "estado", "type": "choice", "options": ["ON", "OFF", "STANDBY"], "null_percentage": 0}}
- Para nombre: {{"name": "nombre", "type": "name", "null_percentage": 0}}

IMPORTANTE: Responde SOLO con el JSON, sin texto adicional."""

            chat_completion = client.chat.completions.create(
                messages=[
                    {
                        "role": "user",
                        "content": prompt,
                    }
                ],
                model="llama-3.3-70b-versatile",
                temperature=0.7,
                max_tokens=2048,
            )

            response_text = chat_completion.choices[0].message.content.strip()

            # Remove markdown code blocks if present
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            if response_text.startswith("```"):
                response_text = response_text[3:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]
            response_text = response_text.strip()

            # Parse the JSON response
            schema_data = json.loads(response_text)
            allowed_targets = {"file", "mqtt", "kafka", "http", "rabbitmq", "postgres", "mongodb", "mysql"}
            suggested_target = schema_data.get("suggested_target_type", "file")
            if suggested_target not in allowed_targets:
                suggested_target = "file"
            suggested_sink_config = schema_data.get("suggested_sink_config", {})
            if not isinstance(suggested_sink_config, dict):
                suggested_sink_config = {}

            raw_fields = schema_data["schema_fields"]
            if not isinstance(raw_fields, list):
                raw_fields = []
            return AISchemaResponse(
                schema_fields=[normalize_ai_field(f, i) for i, f in enumerate(raw_fields)],
                simulation_name=_ai_name(schema_data.get("simulation_name")),
                suggested_records=_ai_records(schema_data.get("suggested_records")),
                suggested_target_type=suggested_target,
                suggested_sink_config=suggested_sink_config,
            )

        except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as e:
            logging.getLogger(__name__).warning("AI response unusable: %s", type(e).__name__)
            raise HTTPException(status_code=500, detail="Error parsing AI response")
        except Exception as e:
            logging.getLogger(__name__).warning("AI request failed: %s", type(e).__name__)
            raise HTTPException(status_code=500, detail="Error calling AI service")

    return app


app = create_app(lang="es")
app_en = create_app(lang="en")
app.mount("/en", app_en)


@app.get("/api/config/features", include_in_schema=False)
def get_features():
    return {"ai_enabled": bool(Config.GROQ_API_KEY)}


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
