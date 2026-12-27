"""Non-HTTP sinks must not leak driver text (open/closed ports, hosts) to users."""

import logging

import pytest

import core.sinks as sinks

LEAK = 'connection to server at "10.9.8.7", port 5432 failed: Connection refused password=hunter2'


class Boom(Exception):
    pass


def _raiser(*a, **k):
    raise Boom(LEAK)


def _assert_generic(exc, expected):
    assert isinstance(exc, sinks.SinkError)
    text = str(exc)
    assert text == expected
    for bad in ("10.9.8.7", "5432", "refused", "hunter2", "Boom"):
        assert bad not in text


def test_postgres_connect_generic(monkeypatch, caplog):
    class FakePg:
        connect = staticmethod(_raiser)

    monkeypatch.setattr(sinks, "psycopg2", FakePg)
    with caplog.at_level(logging.WARNING, logger="sdf.sinks"):
        with pytest.raises(sinks.SinkError) as ei:
            sinks.PostgreSQLSink("h", 5432, "d", "u", "hunter2", "t")
    _assert_generic(ei.value, "Could not connect to postgres target")
    assert "10.9.8.7" in caplog.text  # detail stays in the server log...
    assert "hunter2" not in caplog.text  # ...but secrets are redacted


def test_mysql_connect_generic(monkeypatch):
    class FakeMy:
        connect = staticmethod(_raiser)

    monkeypatch.setattr(sinks, "mysql_connector", FakeMy)
    with pytest.raises(sinks.SinkError) as ei:
        sinks.MySQLSink("h", 3306, "d", "u", "pw", "t")
    _assert_generic(ei.value, "Could not connect to mysql target")


def test_mongodb_connect_generic(monkeypatch):
    class FakeMongo:
        MongoClient = staticmethod(_raiser)

    monkeypatch.setattr(sinks, "pymongo", FakeMongo)
    with pytest.raises(sinks.SinkError) as ei:
        sinks.MongoDBSink("mongodb://u:p@h", "d", "c")
    _assert_generic(ei.value, "Could not connect to mongodb target")


def test_kafka_rabbit_mqtt_connect_generic(monkeypatch):
    monkeypatch.setattr(sinks, "KafkaProducer", _raiser)
    with pytest.raises(sinks.SinkError) as ei:
        sinks.KafkaSink("h:9092", "t")
    _assert_generic(ei.value, "Could not connect to kafka target")

    class FakePika:
        BlockingConnection = staticmethod(_raiser)
        ConnectionParameters = staticmethod(lambda **k: None)

    monkeypatch.setattr(sinks, "pika", FakePika)
    with pytest.raises(sinks.SinkError) as ei:
        sinks.RabbitMQSink("h", "q")
    _assert_generic(ei.value, "Could not connect to rabbitmq target")

    class FakeClient:
        def __init__(self, *a):
            pass

        connect = _raiser

    class FakeMqtt:
        Client = FakeClient

    monkeypatch.setattr(sinks, "mqtt", FakeMqtt)
    with pytest.raises(sinks.SinkError) as ei:
        sinks.MqttSink("h", 1883, "t")
    _assert_generic(ei.value, "Could not connect to mqtt target")


@pytest.mark.parametrize(
    "cls,attr,expected",
    [
        (sinks.PostgreSQLSink, "cur", "postgres write failed"),
        (sinks.MySQLSink, "cur", "mysql write failed"),
    ],
)
def test_sql_send_generic(cls, attr, expected, monkeypatch):
    sink = cls.__new__(cls)
    sink.table = "t"

    class Cur:
        execute = staticmethod(_raiser)

    sink.cur = Cur()
    with pytest.raises(sinks.SinkError) as ei:
        sink.send({"a": 1})
    _assert_generic(ei.value, expected)


def test_other_send_generic():
    k = sinks.KafkaSink.__new__(sinks.KafkaSink)
    k.topic = "t"
    k.producer = type("P", (), {"send": staticmethod(_raiser)})()
    with pytest.raises(sinks.SinkError) as ei:
        k.send({})
    _assert_generic(ei.value, "kafka write failed")

    m = sinks.MongoDBSink.__new__(sinks.MongoDBSink)
    m.collection = type("C", (), {"insert_one": staticmethod(_raiser)})()
    with pytest.raises(sinks.SinkError) as ei:
        m.send({})
    _assert_generic(ei.value, "mongodb write failed")

    q = sinks.RabbitMQSink.__new__(sinks.RabbitMQSink)
    q.queue = "q"
    q.channel = type("C", (), {"basic_publish": staticmethod(_raiser)})()
    with pytest.raises(sinks.SinkError) as ei:
        q.send({})
    _assert_generic(ei.value, "rabbitmq write failed")

    t = sinks.MqttSink.__new__(sinks.MqttSink)
    t.topic = "t"
    t.client = type("C", (), {"publish": staticmethod(_raiser)})()
    with pytest.raises(sinks.SinkError) as ei:
        t.send({})
    _assert_generic(ei.value, "mqtt write failed")


def test_timeout_exception_is_not_swallowed():
    from rq.timeouts import JobTimeoutException

    def slow(*a, **k):
        raise JobTimeoutException("t")

    k = sinks.KafkaSink.__new__(sinks.KafkaSink)
    k.topic = "t"
    k.producer = type("P", (), {"send": staticmethod(slow)})()
    with pytest.raises(JobTimeoutException):
        k.send({})


class _Resp:
    def __init__(self, code):
        self.status_code = code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise sinks.requests.HTTPError("x")


@pytest.mark.parametrize("code", [301, 302, 307, 308])
def test_http_redirect_is_error(monkeypatch, code):
    monkeypatch.setattr(sinks.requests, "post", lambda url, **kw: _Resp(code))
    s = sinks.HttpSink("http://127.0.0.1:9000/x")
    with pytest.raises(RuntimeError) as ei:
        s.send({})
    assert str(code) in str(ei.value) and "redirect" in str(ei.value)


def test_http_2xx_ok(monkeypatch):
    monkeypatch.setattr(sinks.requests, "post", lambda url, **kw: _Resp(204))
    sinks.HttpSink("http://127.0.0.1:9000/x").send({})
