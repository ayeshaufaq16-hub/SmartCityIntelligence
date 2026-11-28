"""Kafka producer unit tests + a live delivery/consumption test (needs Kafka on localhost:9092)."""
from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "kafka_producers"))
import producer  # noqa: E402

LIVE = os.environ.get("SMARTCITY_LIVE_TESTS", "1") == "1"


def test_convert_types_and_nulls():
    out = producer._convert({"area_id": "A01", "timestamp": "2025-01-01 00:00:00", "vehicle_count": "120.0",
                             "average_speed": "", "pm25": "nan"})
    assert out["vehicle_count"] == 120 and isinstance(out["vehicle_count"], int)
    assert out["average_speed"] is None and out["pm25"] is None
    assert out["area_id"] == "A01"


def test_topic_mapping():
    assert producer.TOPICS == {"traffic": "traffic_topic", "pollution": "pollution_topic",
                               "weather": "weather_topic", "energy": "energy_topic"}


def test_read_dataset_yields_json_serialisable_records():
    rec = next(producer.read_dataset("pollution"))
    json.dumps(rec)
    assert {"area_id", "timestamp", "pm25", "aqi"} <= set(rec)


def test_malformed_samples_are_not_valid_records():
    bad = 0
    for raw in producer.MALFORMED_SAMPLES:
        try:
            d = json.loads(raw)
            if not d.get("area_id") or d.get("timestamp") in (None, "yesterday"):
                bad += 1
        except json.JSONDecodeError:
            bad += 1
    assert bad == len(producer.MALFORMED_SAMPLES)


@pytest.mark.skipif(not LIVE, reason="needs Kafka")
def test_live_produce_and_consume_roundtrip():
    """Publishes a uniquely tagged message to a scratch topic and reads it back."""
    from kafka import KafkaConsumer
    from kafka.admin import KafkaAdminClient, NewTopic
    topic = "smartcity_test_roundtrip"
    admin = KafkaAdminClient(bootstrap_servers="localhost:9092")
    if topic not in admin.list_topics():
        admin.create_topics([NewTopic(topic, num_partitions=1, replication_factor=1)])
    tag = str(uuid.uuid4())
    p = producer.connect("localhost:9092", retries=2)
    md = p.send(topic, key="A01", value={"area_id": "A01", "tag": tag}).get(timeout=20)
    p.flush(); p.close()
    c = KafkaConsumer(topic, bootstrap_servers="localhost:9092", auto_offset_reset="earliest",
                      consumer_timeout_ms=8000, value_deserializer=lambda v: json.loads(v))
    found = any(m.value.get("tag") == tag for m in c)
    c.close()
    admin.delete_topics([topic]); admin.close()
    assert md.offset >= 0 and found
