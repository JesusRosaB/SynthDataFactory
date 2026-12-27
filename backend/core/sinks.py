import json
import csv
import os
import requests
import re
import math
import unicodedata
from xml.sax.saxutils import escape as xml_escape

from contextlib import contextmanager

from rq.timeouts import BaseTimeoutException

from core.redaction import describe_error, tracebacks_enabled
from logging_setup import get_logger
from security import ssrf
from security.paths import owner_key, safe_name
from abc import ABC, abstractmethod

logger = get_logger("sinks")

# Librerías opcionales (para que no falle si falta alguna al arrancar)
try:
    import paho.mqtt.client as mqtt
except ImportError:
    mqtt = None
try:
    from kafka import KafkaProducer
except ImportError:
    KafkaProducer = None
try:
    import pika
except ImportError:
    pika = None
try:
    import psycopg2
    from psycopg2 import sql as psycopg2_sql
except ImportError:
    psycopg2 = None
    psycopg2_sql = None
try:
    import pymongo
except ImportError:
    pymongo = None
try:
    import mysql.connector as mysql_connector
except ImportError:
    mysql_connector = None


class SinkError(Exception):
    """Failure whose text is safe to show to the user (no driver detail)."""


@contextmanager
def _generic_errors(message: str, secrets: tuple = ()):
    """Turn any driver failure into SinkError(message); full detail only goes to the server log.

    Raw driver text reveals which hosts/ports are reachable, so it never reaches the user.
    """
    try:
        yield
    except BaseTimeoutException:
        raise
    except SinkError:
        raise
    except Exception as e:
        detail = describe_error(e, {f"s{i}_password": v for i, v in enumerate(secrets) if v}, limit=500)
        logger.warning("%s (%s)", message, detail, exc_info=tracebacks_enabled())
        raise SinkError(message) from None


class DataSink(ABC):
    @abstractmethod
    def send(self, data: dict):
        pass

    @abstractmethod
    def close(self):
        pass


def _validate_identifier(value: str, label: str) -> str:
    if not value or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", value):
        raise ValueError(f"{label} inválido: usa solo letras, números y guion bajo")
    return value


ALLOWED_FILE_FORMATS = ("json", "csv", "xml", "toml", "toon")
_XML_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")
_INT64 = 2**63


def _dedupe(names):
    return list(dict.fromkeys(names))


_SURROGATES = re.compile("[\ud800-\udfff]")
_NUL = re.compile("\x00")
_TOML_ESC = {"\\": "\\\\", '"': '\\"', "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}
_TOML_NEEDS_ESC = re.compile('[\\\\"\x00-\x1f\x7f]')
_TOML_BARE = re.compile(r"[A-Za-z0-9_-]+")


def _clean_str(s: str) -> str:
    """Lone surrogates -> U+FFFD; NUL removed."""
    return _NUL.sub("", _SURROGATES.sub("\ufffd", s))


def _toml_str(s: str) -> str:
    """TOML 1.0 basic string; only what the spec requires is escaped, the rest is literal UTF-8."""
    esc = _TOML_NEEDS_ESC.sub(lambda m: _TOML_ESC.get(m.group(), f"\\u{ord(m.group()):04x}"), s)
    return f'"{esc}"'


def _toml_key(k: str) -> str:
    return k if _TOML_BARE.fullmatch(k) else _toml_str(k)


def _toml_value(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v) if -_INT64 <= v < _INT64 else _toml_str(str(v))
    if isinstance(v, float):
        return repr(v)
    return _toml_str(str(v))


def _toml_body(row: dict) -> str:
    lines, seen = [], set()
    for k, v in row.items():
        v = _scalar(v)
        if v is None:
            continue
        key = _toml_key(_clean_str(str(k)))
        if key in seen:  # keys colliding after cleaning would make the document invalid
            continue
        seen.add(key)
        lines.append(f"{key} = {_toml_value(v)}\n")
    return "".join(lines)


def _clean(v):
    """Make a value JSON-safe: NaN/inf -> None, sanitize strings, recurse into containers."""
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, str):
        return _clean_str(v)
    if isinstance(v, dict):
        return {_clean_str(str(k)): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    return v


def _json_dumps(v) -> str:
    return json.dumps(_clean(v), ensure_ascii=False, allow_nan=False, default=str)


def _scalar(v):
    """Flatten a value to None / bool / int / float / str (used by CSV, XML, TOML, TOON)."""
    if isinstance(v, str):
        return _clean_str(v)
    if v is None or isinstance(v, bool):
        return v
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if isinstance(v, (dict, list, tuple)):
        return _json_dumps(v)
    return _clean_str(str(v))


# XML 1.0 (5th ed.) NameStartChar / NameChar, minus ":" "." "-" to keep names namespace-safe
_XML_START = "A-Z_a-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u02ff\u0370-\u037d\u037f-\u1fff\u200c-\u200d\u2070-\u218f\u2c00-\u2fef\u3001-\ud7ff\uf900-\ufdcf\ufdf0-\ufffd\U00010000-\U000effff"
_XML_NOT_NAMECHAR = re.compile(f"[^{_XML_START}0-9\u00b7\u0300-\u036f\u203f-\u2040]")
_XML_NAME_START = re.compile(f"[{_XML_START}]")
# expat is stricter than the spec ranges (rejects U+FFFD, symbols...): also require \w (or explicit extenders)
_NOT_WORD = re.compile("[^\\w\u00b7\u0300-\u036f\u203f-\u2040]")


def _xml_tag(name) -> str:
    tag = _NOT_WORD.sub("_", _XML_NOT_NAMECHAR.sub("_", _clean_str(str(name))))
    if not _XML_NAME_START.match(tag) or unicodedata.category(tag[0]) == "Nd":
        tag = "_" + tag
    return tag


def _xml_text(v) -> str:
    s = _XML_ILLEGAL.sub("", str(v))
    return xml_escape(s, {"\r": "&#13;"})


class FileSink(DataSink):
    """Writes rows to a file; the file is a valid document after any close().

    csv: header comes from ``fieldnames`` (written at open, even with zero rows).
    If ``fieldnames`` is None the header is taken from the first row (legacy);
    in both cases missing keys -> "" (restval) and unknown keys are ignored.
    """

    def __init__(self, filename, fmt="json", fieldnames=None):
        if fmt not in ALLOWED_FILE_FORMATS:
            raise ValueError(f"Unsupported file format: {fmt!r}")
        self.filepath = filename
        self.fmt = fmt
        self.fieldnames = _dedupe(_clean_str(str(n)) for n in fieldnames) if fieldnames is not None else None
        self.first_row = True
        self._closed = False
        self._writer = None
        os.makedirs(os.path.dirname(self.filepath) or ".", exist_ok=True)

        self.file = open(self.filepath, "w", encoding="utf-8", newline="" if fmt == "csv" else None)
        try:
            if fmt == "json":
                self.file.write("[")
            elif fmt == "xml":
                self.file.write('<?xml version="1.0" encoding="UTF-8"?>\n<root>\n')
            elif fmt == "csv" and self.fieldnames is not None:
                self._start_csv(self.fieldnames)
        except Exception:
            self.file.close()
            raise

    def _start_csv(self, names):
        self.fieldnames = list(names)
        self._writer = csv.DictWriter(self.file, fieldnames=self.fieldnames, restval="", extrasaction="ignore")
        self._writer.writeheader()

    def send(self, data: dict):
        # Serialize fully first, then write once: a failure never leaves a partial row.
        fmt = self.fmt
        if fmt == "json":
            chunk = ("" if self.first_row else ",\n") + _json_dumps(data)
            self.file.write(chunk)
        elif fmt == "csv":
            row = {_clean_str(str(k)): _scalar(v) for k, v in data.items()}
            row = {k: ("" if v is None else v) for k, v in row.items()}
            if self._writer is None:
                self._start_csv(row.keys())
            self._writer.writerow(row)
        elif fmt == "xml":
            parts = []
            for k, v in data.items():
                tag = _xml_tag(k)
                v = _scalar(v)
                parts.append(f"<{tag}/>" if v is None else f"<{tag}>{_xml_text(v)}</{tag}>")
            self.file.write("  <record>" + "".join(parts) + "</record>\n")
        else:  # toml / toon
            body = _toml_body(data)
            if fmt == "toml":
                self.file.write("[[records]]\n" + body + "\n")
            else:
                self.file.write(body + "\n#---\n")
        self.first_row = False

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            if self.fmt == "json":
                self.file.write("]")
            elif self.fmt == "xml":
                self.file.write("</root>\n")
            elif self.fmt == "csv" and self._writer is None:
                self.file.write("")
        finally:
            self.file.close()


class _Redirect(Exception):
    def __init__(self, code):
        self.code = code


class HttpSink(DataSink):
    def __init__(self, url):
        ssrf.validate_url(url)
        self.url = url
        self._literal = ssrf.is_ip_literal(ssrf.parse_target(url)[1])

    def send(self, data: dict):
        if not self._literal:
            # DNS rebinding guard: re-resolve and re-check before every request
            try:
                ssrf.validate_url(self.url)
            except ValueError as e:
                logger.warning("HTTP sink target rejected: %s", e)
                raise
        resp = None
        try:
            resp = requests.post(self.url, json=data, timeout=2, allow_redirects=False)
            resp.raise_for_status()
            code = getattr(resp, "status_code", None)
            if isinstance(code, int) and 300 <= code < 400:
                raise _Redirect(code)
        except _Redirect as e:
            raise RuntimeError(f"HTTP sink request failed: HTTP {e.code} (redirects are not followed)") from None
        except requests.HTTPError as e:
            # exception text embeds the URL (which may carry a secret): expose only type + status
            code = (
                getattr(getattr(e, "response", None), "status_code", None) or getattr(resp, "status_code", None) or "?"
            )
            raise RuntimeError(f"HTTP sink request failed: HTTP {code}") from None
        except Exception as e:
            raise RuntimeError(f"HTTP sink request failed: {type(e).__name__}") from None

    def close(self):
        pass


class KafkaSink(DataSink):
    def __init__(self, bootstrap_servers, topic):
        if not KafkaProducer:
            raise Exception("kafka-python no instalado")
        with _generic_errors("Could not connect to kafka target"):
            self.producer = KafkaProducer(
                bootstrap_servers=bootstrap_servers, value_serializer=lambda v: json.dumps(v).encode("utf-8")
            )
        self.topic = topic

    def send(self, data: dict):
        with _generic_errors("kafka write failed"):
            self.producer.send(self.topic, data)

    def close(self):
        with _generic_errors("kafka close failed"):
            self.producer.flush()
            self.producer.close()


class RabbitMQSink(DataSink):
    def __init__(self, host, queue_name):
        if not pika:
            raise Exception("pika no instalado")
        self.queue = queue_name
        with _generic_errors("Could not connect to rabbitmq target"):
            self.connection = pika.BlockingConnection(pika.ConnectionParameters(host=host))
            self.channel = self.connection.channel()
            self.channel.queue_declare(queue=self.queue)

    def send(self, data: dict):
        with _generic_errors("rabbitmq write failed"):
            self.channel.basic_publish(exchange="", routing_key=self.queue, body=json.dumps(data))

    def close(self):
        with _generic_errors("rabbitmq close failed"):
            self.connection.close()


class MqttSink(DataSink):
    def __init__(self, host, port, topic):
        if not mqtt:
            raise Exception("paho-mqtt no instalado")
        version = getattr(mqtt, "CallbackAPIVersion", None)  # paho-mqtt >= 2 needs it; 1.x has no such enum
        self.client = mqtt.Client(version.VERSION2) if version else mqtt.Client()
        self.topic = topic
        with _generic_errors("Could not connect to mqtt target"):
            self.client.connect(host, int(port), 60)
            self.client.loop_start()

    def send(self, data: dict):
        with _generic_errors("mqtt write failed"):
            self.client.publish(self.topic, json.dumps(data))

    def close(self):
        with _generic_errors("mqtt close failed"):
            self.client.loop_stop()
            self.client.disconnect()


class ConsoleSink(DataSink):
    def send(self, data: dict):
        print(f"[LOG] {data}")

    def close(self):
        pass


class PostgreSQLSink(DataSink):
    def __init__(self, host, port, database, user, password, table):
        if not psycopg2:
            raise Exception("psycopg2-binary no instalado")

        self.table = _validate_identifier(table, "Nombre de tabla PostgreSQL")
        with _generic_errors("Could not connect to postgres target", (password,)):
            self.conn = psycopg2.connect(host=host, port=int(port), dbname=database, user=user, password=password)
            self.conn.autocommit = True
            self.cur = self.conn.cursor()
            self._create_table()

    def _create_table(self):
        create_stmt = psycopg2_sql.SQL(
            """
            CREATE TABLE IF NOT EXISTS {} (
                id BIGSERIAL PRIMARY KEY,
                payload JSONB NOT NULL,
                created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
            )
            """
        ).format(psycopg2_sql.Identifier(self.table))
        self.cur.execute(create_stmt)

    def send(self, data: dict):
        insert_stmt = psycopg2_sql.SQL("INSERT INTO {} (payload) VALUES (%s)").format(
            psycopg2_sql.Identifier(self.table)
        )
        with _generic_errors("postgres write failed"):
            self.cur.execute(insert_stmt, [json.dumps(data, ensure_ascii=False)])

    def close(self):
        with _generic_errors("postgres close failed"):
            try:
                self.cur.close()
            finally:
                self.conn.close()


class MongoDBSink(DataSink):
    def __init__(self, uri, database, collection):
        if not pymongo:
            raise Exception("pymongo no instalado")

        if not database:
            raise ValueError("Nombre de base de datos MongoDB requerido")
        if not collection:
            raise ValueError("Nombre de colección MongoDB requerido")
        with _generic_errors("Could not connect to mongodb target", (uri,)):
            self.client = pymongo.MongoClient(uri)
            self.collection = self.client[database][collection]

    def send(self, data: dict):
        with _generic_errors("mongodb write failed", ()):
            self.collection.insert_one(data)

    def close(self):
        with _generic_errors("mongodb close failed"):
            self.client.close()


class MySQLSink(DataSink):
    def __init__(self, host, port, database, user, password, table):
        if not mysql_connector:
            raise Exception("mysql-connector-python no instalado")

        self.table = _validate_identifier(table, "Nombre de tabla MySQL")
        with _generic_errors("Could not connect to mysql target", (password,)):
            self.conn = mysql_connector.connect(
                host=host, port=int(port), database=database, user=user, password=password, autocommit=True
            )
            self.cur = self.conn.cursor()
            self.cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS `{self.table}` (
                    id BIGINT AUTO_INCREMENT PRIMARY KEY,
                    payload JSON NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def send(self, data: dict):
        with _generic_errors("mysql write failed"):
            self.cur.execute(
                f"INSERT INTO `{self.table}` (payload) VALUES (%s)", [json.dumps(data, ensure_ascii=False)]
            )

    def close(self):
        with _generic_errors("mysql close failed"):
            try:
                self.cur.close()
            finally:
                self.conn.close()


# Factory
def get_sink(config: dict, sim_id: str, data_dir: str):
    t = config.get("target_type")

    if t == "file":
        fmt = config.get("file_format") or "json"
        if fmt not in ALLOWED_FILE_FORMATS:
            raise ValueError(f"Unsupported file_format: {fmt!r}")
        owner = owner_key(config.get("owner_user") or "anon")
        name = safe_name(config.get("simulation_name", ""))
        fname = os.path.join(data_dir, f"{owner}__{name}_{sim_id}.{fmt}")
        names = [f["name"] for f in config.get("schema_fields", []) if isinstance(f, dict) and "name" in f]
        if (config.get("device_count") or 1) > 1:
            names += ["sensor_id", "firmware_ver"]
        names.append("_timestamp")
        return FileSink(fname, fmt, fieldnames=_dedupe(names))
    elif t == "http":
        return HttpSink(config["http_url"])
    elif t == "kafka":
        return KafkaSink(config["kafka_bootstrap"], config["kafka_topic"])
    elif t == "rabbitmq":
        return RabbitMQSink(config["rabbitmq_host"], config["rabbitmq_queue"])
    elif t == "mqtt":
        return MqttSink(config["mqtt_host"], config["mqtt_port"], config["mqtt_topic"])
    elif t == "postgres":
        return PostgreSQLSink(
            config["postgres_host"],
            config.get("postgres_port", 5432),
            config["postgres_db"],
            config["postgres_user"],
            config["postgres_password"],
            config.get("postgres_table", "synthetic_data"),
        )
    elif t == "mongodb":
        return MongoDBSink(
            config.get("mongodb_uri", "mongodb://localhost:27017"),
            config["mongodb_db"],
            config.get("mongodb_collection", "synthetic_data"),
        )
    elif t == "mysql":
        return MySQLSink(
            config["mysql_host"],
            config.get("mysql_port", 3306),
            config["mysql_db"],
            config["mysql_user"],
            config["mysql_password"],
            config.get("mysql_table", "synthetic_data"),
        )
    elif t == "console":
        return ConsoleSink()
    else:
        raise ValueError(f"Sink desconocido: {t}")
