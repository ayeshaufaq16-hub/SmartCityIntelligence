"""API tests. They run against the serving outputs produced by the Spark pipeline (./serving).

    cd backend && ../.venv/bin/pytest -q
Tests marked `live` need the Docker stack (Kafka, HDFS, Spark, Hive) running.
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import pipeline

client = TestClient(app)
LIVE = os.environ.get("SMARTCITY_LIVE_TESTS", "1") == "1"


def get(path, **params):
    r = client.get(f"/api{path}", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_health():
    assert get("/health")["status"] == "ok"


def test_meta_counts():
    m = get("/meta")
    assert m["records"]["integrated"] == 43_800
    assert m["synthetic"] is True
    assert len(m["areas"]) == 5


def test_overview_filters_by_area_and_date():
    o = get("/overview", area="A01", start="2025-12-01", end="2025-12-07")
    assert o["kpis"]["monitored_areas"] == 1
    assert o["period"]["start"].startswith("2025-12-01")
    assert o["period"]["end"].startswith("2025-12-07 23")
    assert o["areas"][0]["area_id"] == "A01"


@pytest.mark.parametrize("domain", ["traffic", "pollution", "weather", "energy"])
def test_domains(domain):
    d = get(f"/domain/{domain}", start="2025-06-01", end="2025-06-30")
    assert len(d["hourly_profile"]) == 24
    assert len(d["by_area"]) == 5


def test_invalid_area_rejected():
    r = client.get("/api/overview", params={"area": "X99"})
    assert r.status_code == 422


def test_empty_period_returns_404():
    r = client.get("/api/overview", params={"start": "2030-01-01"})
    assert r.status_code == 404


def test_risk_weights_normalised():
    r = get("/risk", w_traffic=1, w_pollution=0, w_energy=0)
    assert r["weights"]["traffic"] == 1.0
    assert abs(r["city_score"] - r["components"]["traffic"]) < 0.2


def test_ml_models_have_real_metrics_and_baselines():
    models = {m["name"]: m for m in get("/ml/models")["models"]}
    assert {"traffic_volume", "air_quality", "energy_demand", "traffic_congestion"} <= set(models)
    for name in ("traffic_volume", "air_quality", "energy_demand"):
        m = models[name]
        assert m["library"].startswith("Apache Spark MLlib")
        assert m["split"].startswith("chronological")
        # every regression model must beat the naive persistence baseline on the test set
        assert m["metrics"]["mae"] < m["baselines"]["persistence"]["mae"]


def test_predictions_endpoint():
    p = get("/ml/models/energy_demand/predictions", area="A03", limit=48)
    assert p["n"] == 48
    assert {"actual", "predicted", "persistence"} <= set(p["data"][0])


def test_anomaly_evaluation_present():
    e = get("/anomalies/evaluation")
    assert 0 < e["precision"] <= 1 and 0 < e["recall"] <= 1


def test_alert_resolve_roundtrip():
    items = get("/alerts", status="open", limit=1)["items"]
    assert items
    aid = items[0]["id"]
    assert client.post(f"/api/alerts/{aid}/resolve", json={"resolved": True}).status_code == 200
    assert any(a["id"] == aid for a in get("/alerts", status="resolved", limit=1000)["items"])
    client.post(f"/api/alerts/{aid}/resolve", json={"resolved": False})


def test_csv_and_pdf_reports():
    r = client.get("/api/reports/csv", params={"area": "A02", "start": "2025-12-01", "end": "2025-12-02",
                                               "granularity": "hour"})
    assert r.status_code == 200 and r.text.count("\n") >= 48
    r = client.get("/api/reports/pdf", params={"start": "2025-12-01", "end": "2025-12-31"})
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


@pytest.mark.parametrize("q,intent,needle", [
    ("Which area has the highest traffic congestion?", "ranking", "congestion"),
    ("Which area has the worst air quality?", "ranking", "Gulberg"),
    ("How does temperature affect energy consumption?", "correlation", "r ="),
    ("What is the predicted traffic volume in Gulberg?", "prediction", "Gulberg"),
    ("Which area has the highest risk score?", "ranking", "City Condition"),
    ("Show pollution trends for the last seven days", "trend", "AQI"),
    ("Compare DHA and Gulberg energy use", "compare", "DHA"),
    ("How accurate is the energy model?", "model_quality", "MAE"),
    ("What is the peak traffic hour in Johar Town?", "peak", ":00"),
])
def test_assistant_intents(q, intent, needle):
    r = client.post("/api/assistant", json={"question": q}).json()
    assert r["intent"] == intent, r
    assert needle in r["text"]


def test_assistant_does_not_guess():
    r = client.post("/api/assistant", json={"question": "Tell me a joke about cricket"}).json()
    assert r["intent"] == "unknown" and r["suggestions"]


def test_hive_guard_blocks_writes():
    for sql in ["DROP TABLE traffic", "SELECT 1; DROP TABLE traffic", "INSERT INTO traffic VALUES (1)"]:
        with pytest.raises(ValueError):
            pipeline.run_hive_query(sql)


@pytest.mark.skipif(not LIVE, reason="needs the Docker stack")
def test_live_pipeline_status():
    s = get("/pipeline/status")
    for svc in ("kafka", "hdfs", "spark", "hive"):
        assert s[svc]["status"] == "UP", s[svc]
    assert s["kafka"]["total_messages"] >= 175_200
    assert {t["topic"] for t in s["kafka"]["topics"]} == set(pipeline.TOPICS)


@pytest.mark.skipif(not LIVE, reason="needs the Docker stack")
def test_live_hive_query():
    r = client.post("/api/hive/query", json={"sql": "SELECT COUNT(*) AS n FROM traffic"})
    assert r.status_code == 200, r.text
    assert r.json()["rows"][0][0] == 43_800
