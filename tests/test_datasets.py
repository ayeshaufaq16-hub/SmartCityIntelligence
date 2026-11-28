"""Dataset loading, schema validation and data-quality tests (no services needed)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "datasets"
SCHEMAS = {
    "traffic": ["area_id", "area_name", "timestamp", "vehicle_count", "average_speed", "congestion_level"],
    "pollution": ["area_id", "area_name", "timestamp", "pm25", "pm10", "no2", "aqi", "air_quality"],
    "weather": ["area_id", "area_name", "timestamp", "temperature", "humidity", "wind_speed", "rainfall"],
    "energy": ["area_id", "area_name", "timestamp", "energy_consumption", "demand_level"],
}


@pytest.fixture(scope="module")
def data():
    return {n: pd.read_csv(D / f"{n}.csv") for n in SCHEMAS}


@pytest.mark.parametrize("name", SCHEMAS)
def test_schema_and_row_count(data, name):
    df = data[name]
    assert list(df.columns) == SCHEMAS[name]
    assert len(df) == 43_800                       # 8,760 hours x 5 areas
    assert df.area_id.nunique() == 5


@pytest.mark.parametrize("name", SCHEMAS)
def test_unique_keys_and_hourly_continuity(data, name):
    df = data[name]
    assert not df.duplicated(["area_id", "timestamp"]).any()
    ts = pd.to_datetime(df[df.area_id == "A01"].timestamp)
    assert (ts.diff().dropna() == pd.Timedelta(hours=1)).all()


def test_total_records(data):
    assert sum(len(d) for d in data.values()) == 175_200


def test_missing_values_are_rare(data):
    for name, df in data.items():
        share = df.isna().sum().sum() / df.size
        assert share < 0.001, f"{name} has too many missing values"


def test_value_ranges(data):
    t, p, w = data["traffic"], data["pollution"], data["weather"]
    assert t.vehicle_count.dropna().between(0, 5000).all()
    assert p.aqi.between(0, 500).all()
    assert w.humidity.dropna().between(0, 100).all()
    assert set(t.congestion_level) <= {"Low", "Moderate", "High", "Severe"}


def test_cross_domain_relationships_exist(data):
    k = ["area_id", "timestamp"]
    j = data["traffic"]
    for other in ("pollution", "weather", "energy"):
        j = j.merge(data[other].drop(columns="area_name"), on=k)
    assert j.vehicle_count.corr(j.no2) > 0.8
    assert j.temperature.corr(j.energy_consumption) > 0.6
    assert j.wind_speed.corr(j.pm25) < -0.3


def test_seasonality_smog_season(data):
    p = data["pollution"].assign(m=pd.to_datetime(data["pollution"].timestamp).dt.month)
    monthly = p.groupby("m").pm25.mean()
    assert monthly[11] > 2 * monthly[7]           # November smog >> July monsoon


def test_ground_truth_and_metadata():
    gt = pd.read_csv(D / "injected_anomalies_ground_truth.csv")
    assert len(gt) == 45 and set(gt.metric) == {"vehicle_count", "pm25", "energy_consumption"}
    meta = json.loads((D / "metadata.json").read_text())
    assert meta["synthetic"] is True and meta["total_records"] == 175_200
