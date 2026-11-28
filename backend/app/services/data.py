"""
Data access layer for the serving outputs produced by the Spark jobs.

Spark writes curated, aggregated results (JSON + Parquet) into ./serving. This module loads
them, caches each file until it changes on disk, and offers filtering helpers. All heavy
processing happened in Spark; the API only filters and reshapes small results.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app.core.config import get_settings

AREAS_META = {
    "A01": {"name": "Gulberg", "lat": 31.5120, "lon": 74.3440, "type": "Commercial hub"},
    "A02": {"name": "Johar Town", "lat": 31.4697, "lon": 74.2728, "type": "Dense residential / commercial"},
    "A03": {"name": "DHA", "lat": 31.4730, "lon": 74.4060, "type": "Planned residential"},
    "A04": {"name": "Model Town", "lat": 31.4838, "lon": 74.3260, "type": "Leafy residential"},
    "A05": {"name": "Wapda Town", "lat": 31.4337, "lon": 74.2654, "type": "Suburban residential"},
}
METRIC_INFO = {
    "vehicle_count": ("Vehicle count", "veh/h", "traffic"), "average_speed": ("Average speed", "km/h", "traffic"),
    "pm25": ("PM2.5", "µg/m³", "pollution"), "pm10": ("PM10", "µg/m³", "pollution"),
    "no2": ("NO₂", "µg/m³", "pollution"), "aqi": ("AQI", "", "pollution"),
    "temperature": ("Temperature", "°C", "weather"), "humidity": ("Humidity", "%", "weather"),
    "wind_speed": ("Wind speed", "m/s", "weather"), "rainfall": ("Rainfall", "mm", "weather"),
    "energy_consumption": ("Energy consumption", "MWh", "energy"), "risk_score": ("City condition score", "/100", "risk"),
    "traffic_score": ("Traffic score", "/100", "risk"), "pollution_score": ("Pollution score", "/100", "risk"),
    "energy_score": ("Energy score", "/100", "risk"),
}
AGG = {"vehicle_count": "mean", "average_speed": "mean", "pm25": "mean", "pm10": "mean", "no2": "mean",
       "aqi": "mean", "temperature": "mean", "humidity": "mean", "wind_speed": "mean", "rainfall": "sum",
       "energy_consumption": "sum", "risk_score": "mean", "traffic_score": "mean", "pollution_score": "mean",
       "energy_score": "mean"}


class ServingStore:
    def __init__(self) -> None:
        self._cache: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    @property
    def root(self) -> Path:
        return get_settings().serving_dir

    def _load(self, name: str, loader):
        path = self.root / name
        if not path.exists():
            raise HTTPException(status_code=503, detail=f"Serving file '{name}' not found. Run the Spark pipeline first "
                                                        f"(scripts/run_pipeline.sh).")
        mtime = path.stat().st_mtime
        with self._lock:
            hit = self._cache.get(name)
            if hit and hit[0] == mtime:
                return hit[1]
        value = loader(path)
        with self._lock:
            self._cache[name] = (mtime, value)
        return value

    def json(self, name: str) -> Any:
        return self._load(name, lambda p: json.loads(p.read_text()))

    def json_optional(self, name: str, default: Any = None) -> Any:
        try:
            return self.json(name)
        except HTTPException:
            return default

    def parquet(self, name: str) -> pd.DataFrame:
        return self._load(name, lambda p: pd.read_parquet(p))

    def integrated(self) -> pd.DataFrame:
        def load(p: Path) -> pd.DataFrame:
            df = pd.read_parquet(p)
            df["event_time"] = pd.to_datetime(df["event_time"])
            return df.sort_values(["event_time", "area_id"]).reset_index(drop=True)
        return self._load("integrated.parquet", load)


store = ServingStore()


def date_bounds() -> tuple[pd.Timestamp, pd.Timestamp]:
    df = store.integrated()
    return df["event_time"].min(), df["event_time"].max()


def filter_frame(df: pd.DataFrame, area: str | None = None, start: str | None = None, end: str | None = None,
                 time_col: str = "event_time") -> pd.DataFrame:
    if area and area.lower() != "all":
        ids = [a.strip() for a in area.split(",")]
        unknown = [a for a in ids if a not in AREAS_META]
        if unknown:
            raise HTTPException(status_code=422, detail=f"Unknown area id(s): {unknown}. Valid: {list(AREAS_META)}")
        df = df[df["area_id"].isin(ids)]
    if start:
        df = df[df[time_col] >= pd.Timestamp(start)]
    if end:
        e = pd.Timestamp(end)
        if len(end) <= 10:  # a date: include the whole day
            e = e + pd.Timedelta(hours=23, minutes=59)
        df = df[df[time_col] <= e]
    return df


def resample(df: pd.DataFrame, metrics: list[str], granularity: str, by_area: bool) -> list[dict]:
    rule = {"hour": "h", "day": "D", "week": "W-MON", "month": "MS"}[granularity]
    if df.empty:
        return []
    keys = [pd.Grouper(key="event_time", freq=rule)] + (["area_id"] if by_area else [])
    if granularity == "hour" and not by_area:
        agg = {m: ("sum" if m in ("vehicle_count", "energy_consumption", "rainfall") else "mean") for m in metrics}
    else:
        agg = {m: AGG.get(m, "mean") for m in metrics}
        if not by_area:
            # City level at day+ granularity: totals for volumes, means for intensities
            agg = {m: ("sum" if m in ("energy_consumption", "rainfall") else "mean") for m in metrics}
    g = df.groupby(keys).agg(agg).reset_index()
    g["ts"] = g["event_time"].dt.strftime("%Y-%m-%d %H:%M" if granularity == "hour" else "%Y-%m-%d")
    g = g.drop(columns="event_time")
    return clean_records(g.round(2))


def auto_granularity(df: pd.DataFrame) -> str:
    if df.empty:
        return "day"
    span_h = (df["event_time"].max() - df["event_time"].min()).total_seconds() / 3600
    return "hour" if span_h <= 24 * 10 else "day" if span_h <= 24 * 190 else "week"


def clean_records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> JSON-safe records (NaN -> None, numpy -> python)."""
    out = df.replace({np.nan: None}).to_dict(orient="records")
    for r in out:
        for k, v in r.items():
            if isinstance(v, (np.integer,)):
                r[k] = int(v)
            elif isinstance(v, (np.floating,)):
                r[k] = None if np.isnan(v) else float(v)
            elif isinstance(v, pd.Timestamp):
                r[k] = v.strftime("%Y-%m-%d %H:%M")
    return out


def aqi_category(aqi: float) -> str:
    if aqi <= 50:
        return "Good"
    if aqi <= 100:
        return "Moderate"
    if aqi <= 150:
        return "Unhealthy for Sensitive Groups"
    if aqi <= 200:
        return "Unhealthy"
    if aqi <= 300:
        return "Very Unhealthy"
    return "Hazardous"
