"""Sink integration tests against real services via testcontainers.

Run with: pytest -m integration -v   (needs a Docker daemon).
Kafka is additionally opt-in: SDF_IT_KAFKA=1.
"""

import json
import os
import threading
import time

import pytest

from core import sinks

pytestmark = pytest.mark.integration

N = 25


def _rows(n=N):
    return [{"i": i, "name": f"row-{i}", "v": i * 1.5} for i in range(n)]


@pytest.fixture(scope="module")
def docker_ok():
    try:
        import docker

        docker.from_env().ping()
    except Exception as e:  # pragma: no cover
        pytest.skip(f"Docker daemon unavailable: {e}")


def test_postgres_sink_roundtrip(docker_ok):
    import psycopg2
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine") as pg:
        port = int(pg.get_exposed_port(5432))
        sink = sinks.PostgreSQLSink(pg.get_container_host_ip(), port, pg.dbname, pg.username, pg.password, "sdf_it")
        for r in _rows():
            sink.send(r)
        sink.close()
        conn = psycopg2.connect(
            host=pg.get_container_host_ip(), port=port, dbname=pg.dbname, user=pg.username, password=pg.password
        )
        try:
            cur = conn.cursor()
            cur.execute("SELECT payload FROM sdf_it ORDER BY id")
            got = [row[0] for row in cur.fetchall()]
        finally:
            conn.close()
        assert got == _rows()


def test_mysql_sink_roundtrip(docker_ok):
    import mysql.connector
    from testcontainers.mysql import MySqlContainer

    with MySqlContainer("mysql:8.4") as my:
        port = int(my.get_exposed_port(3306))
        host = my.get_container_host_ip()
        sink = sinks.MySQLSink(host, port, my.dbname, my.username, my.password, "sdf_it")
        for r in _rows():
            sink.send(r)
        sink.close()
        conn = mysql.connector.connect(host=host, port=port, database=my.dbname, user=my.username, password=my.password)
        try:
            cur = conn.cursor()
            cur.execute("SELECT payload FROM sdf_it ORDER BY id")
            got = [json.loads(row[0]) for row in cur.fetchall()]
        finally:
            conn.close()
        assert got == _rows()


def test_mongodb_sink_roundtrip(docker_ok):
    import pymongo
    from testcontainers.mongodb import MongoDbContainer

    with MongoDbContainer("mongo:7") as mongo:
        uri = mongo.get_connection_url()
        sink = sinks.MongoDBSink(uri, "sdf_it_db", "sdf_it")
        for r in _rows():
            sink.send(dict(r))  # insert_one mutates the dict (adds _id)
        sink.close()
        client = pymongo.MongoClient(uri)
        try:
            got = list(client["sdf_it_db"]["sdf_it"].find({}, {"_id": 0}).sort("i", 1))
        finally:
            client.close()
        assert got == _rows()


def test_mqtt_sink_publish_subscribe(docker_ok):
    from testcontainers.community.mqtt import MosquittoContainer

    with MosquittoContainer() as broker:
        received = []
        done = threading.Event()

        def on_message(client, userdata, msg):
            received.append(json.loads(msg.payload))
            if len(received) >= N:
                done.set()

        sub = broker.get_client()
        sub.on_message = on_message
        sub.subscribe("sdf/it")
        time.sleep(0.5)

        sink = sinks.MqttSink(broker.get_container_host_ip(), int(broker.get_exposed_port(1883)), "sdf/it")
        for r in _rows():
            sink.send(r)
        assert done.wait(15), f"only {len(received)}/{N} messages received"
        sink.close()
        assert sorted(received, key=lambda r: r["i"]) == _rows()


def test_rabbitmq_sink_publish_consume(docker_ok, monkeypatch):
    import pika
    from testcontainers.rabbitmq import RabbitMqContainer

    with RabbitMqContainer("rabbitmq:3.13-alpine") as mq:
        params = mq.get_connection_params()
        real = pika.ConnectionParameters

        # The sink only takes a host; testcontainers maps AMQP to a random host port,
        # so inject that port (default guest credentials are kept).
        def with_mapped_port(host=None, **kw):
            return real(host=host, port=params.port, **kw)

        monkeypatch.setattr(sinks.pika, "ConnectionParameters", with_mapped_port)
        sink = sinks.RabbitMQSink(params.host, "sdf_it")
        for r in _rows():
            sink.send(r)
        got = []
        for _ in range(N):
            method, _props, body = sink.channel.basic_get("sdf_it", auto_ack=True)
            assert method is not None
            got.append(json.loads(body))
        sink.close()
        assert got == _rows()


@pytest.mark.slow
@pytest.mark.skipif(os.getenv("SDF_IT_KAFKA") != "1", reason="set SDF_IT_KAFKA=1 to run the Kafka integration test")
def test_kafka_sink_produce_consume(docker_ok):
    from kafka import KafkaConsumer
    from testcontainers.kafka import KafkaContainer

    with KafkaContainer() as kafka:
        servers = kafka.get_bootstrap_server()
        sink = sinks.KafkaSink(servers, "sdf_it")
        for r in _rows():
            sink.send(r)
        sink.close()
        consumer = KafkaConsumer(
            "sdf_it",
            bootstrap_servers=servers,
            auto_offset_reset="earliest",
            consumer_timeout_ms=20000,
            value_deserializer=lambda b: json.loads(b),
        )
        got = [m.value for m in consumer]
        consumer.close()
        assert got == _rows()
