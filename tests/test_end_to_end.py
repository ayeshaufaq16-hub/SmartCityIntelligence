"""
End-to-end integration test (needs the full Docker stack running):

    CSV data -> Kafka -> Spark -> HDFS -> Hive -> Machine Learning -> FastAPI -> React

Each test checks one hop using the real service, in data-flow order.
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
API = "http://localhost:8000/api"
WEB = "http://localhost:3000"
HDFS = "http://localhost:9870/webhdfs/v1"
TOPICS = ["traffic_topic", "pollution_topic", "weather_topic", "energy_topic"]


def test_1_csv_source():
    for name in ("traffic", "pollution", "weather", "energy"):
        assert len(pd.read_csv(ROOT / "datasets" / f"{name}.csv")) == 43_800


def test_2_kafka_holds_all_records():
    from kafka import KafkaConsumer, TopicPartition
    c = KafkaConsumer(bootstrap_servers="localhost:9092")
    for t in TOPICS:
        tps = [TopicPartition(t, p) for p in c.partitions_for_topic(t)]
        end, begin = c.end_offsets(tps), c.beginning_offsets(tps)
        assert sum(end[tp] - begin[tp] for tp in tps) >= 43_800, t
    c.close()


def test_3_spark_consumed_kafka():
    m = json.loads((ROOT / "serving" / "stream_metrics.json").read_text())
    assert m["total_processed"] >= 175_200
    for d in ("traffic", "pollution", "weather", "energy"):
        assert m["per_domain"][d] >= 43_800


@pytest.mark.parametrize("path", ["/smartcity/raw/traffic", "/smartcity/processed/pollution",
                                  "/smartcity/integrated/smart_city", "/smartcity/analytics/daily",
                                  "/smartcity/ml/models/energy_demand"])
def test_4_hdfs_layers_exist(path):
    r = httpx.get(f"{HDFS}{path}", params={"op": "GETCONTENTSUMMARY"}, timeout=10)
    assert r.status_code == 200, path
    assert r.json()["ContentSummary"]["length"] > 0


def test_4b_hdfs_parquet_partitioned_by_month():
    r = httpx.get(f"{HDFS}/smartcity/processed/traffic", params={"op": "LISTSTATUS"}, timeout=10).json()
    parts = [f["pathSuffix"] for f in r["FileStatuses"]["FileStatus"] if f["pathSuffix"].startswith("month=")]
    assert len(parts) == 12


def test_5_hive_queries_hdfs_data():
    from pyhive import hive
    conn = hive.Connection(host="localhost", port=10000, auth="NOSASL", database="smartcity")
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM smart_city_integrated")
    assert cur.fetchone()[0] == 43_800
    cur.execute("SELECT t.area_name, COUNT(*) FROM traffic t JOIN pollution p ON t.area_id = p.area_id "
                "AND t.event_time = p.event_time WHERE t.month = '2025-06' GROUP BY t.area_name")
    rows = cur.fetchall()
    conn.close()
    assert len(rows) == 5 and all(n == 720 for _, n in rows)   # 30 days x 24 h


def test_6_mllib_models_trained_and_evaluated():
    m = json.loads((ROOT / "serving" / "ml_metrics.json").read_text())
    names = {x["name"] for x in m["models"]}
    assert {"traffic_volume", "air_quality", "energy_demand", "traffic_congestion"} <= names
    for x in m["models"]:
        assert (ROOT / "models" / x["name"] / "metadata").exists()
        assert x["test_rows"] > 1000 and x["split"].startswith("chronological")


def test_7_fastapi_serves_real_results():
    o = httpx.get(f"{API}/overview", timeout=20).json()
    assert o["kpis"]["monitored_areas"] == 5
    s = httpx.get(f"{API}/pipeline/status", timeout=60).json()
    assert all(s[k]["status"] == "UP" for k in ("kafka", "hdfs", "spark", "hive"))


def test_8_react_dashboard_served_and_proxies_api():
    r = httpx.get(WEB, timeout=10)
    assert r.status_code == 200 and "SmartCity IQ" in r.text
    assert httpx.get(f"{WEB}/api/health", timeout=10).json()["status"] == "ok"
    assert httpx.get(f"{WEB}/pipeline", timeout=10).status_code == 200      # client-side route
