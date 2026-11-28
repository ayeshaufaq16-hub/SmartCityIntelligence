"""
Intelligent alerts.

Two sources:
  1. Threshold rules (configurable) evaluated over the most recent window of data. Consecutive
     hours breaching the same rule in the same area are merged into one "episode" alert
     (e.g. "AQI above 300 for 9 hours, peak 412") instead of flooding the user with hourly alerts.
  2. Anomalies detected by the Spark anomaly-detection job.

Resolution state and thresholds persist in small JSON files in the state directory.
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone

import pandas as pd

from app.core.config import get_settings
from app.services.data import store

DEFAULT_THRESHOLDS = {
    "window_days": 7,
    "aqi_warning": 200, "aqi_critical": 300,
    "speed_warning": 20.0, "speed_critical": 14.0,
    "energy_pct_warning": 95.0, "energy_pct_critical": 105.0,  # % of area 95th percentile
    "risk_critical": 70.0,
    "min_episode_hours": 2,
}
_lock = threading.Lock()


def _state_file(name: str):
    return get_settings().state_dir / name


def get_thresholds() -> dict:
    p = _state_file("alert_thresholds.json")
    if p.exists():
        return {**DEFAULT_THRESHOLDS, **json.loads(p.read_text())}
    return dict(DEFAULT_THRESHOLDS)


def set_thresholds(values: dict) -> dict:
    merged = {**get_thresholds(), **{k: v for k, v in values.items() if k in DEFAULT_THRESHOLDS and v is not None}}
    _state_file("alert_thresholds.json").write_text(json.dumps(merged, indent=2))
    return merged


def _resolved() -> dict:
    p = _state_file("alert_resolved.json")
    return json.loads(p.read_text()) if p.exists() else {}


def resolve(alert_id: str, resolved: bool = True, note: str | None = None) -> dict:
    with _lock:
        st = _resolved()
        if resolved:
            st[alert_id] = {"resolved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "note": note}
        else:
            st.pop(alert_id, None)
        _state_file("alert_resolved.json").write_text(json.dumps(st, indent=2))
    return {"id": alert_id, "resolved": resolved}


def _episodes(mask: pd.Series, df: pd.DataFrame) -> list[pd.DataFrame]:
    """Groups consecutive True hours per area into episodes."""
    out = []
    for _, g in df[mask].groupby("area_id"):
        gap = g["event_time"].diff().ne(pd.Timedelta(hours=1)).cumsum()
        out.extend(seg for _, seg in g.groupby(gap))
    return out


def threshold_alerts(th: dict) -> list[dict]:
    df = store.integrated()
    end = df["event_time"].max()
    w = df[df["event_time"] > end - pd.Timedelta(days=th["window_days"])].copy()
    w["energy_pct"] = w["energy_score"]  # energy_score is consumption / area p95 * 100 (capped at 100)
    p95 = df.groupby("area_id")["energy_consumption"].quantile(0.95)
    w["energy_pct"] = 100 * w["energy_consumption"] / w["area_id"].map(p95)

    rules = [
        ("pollution", "aqi", "AQI", w["aqi"] >= th["aqi_critical"], "critical",
         lambda s: f"AQI at or above {th['aqi_critical']} (Hazardous) for {len(s)} h, peak {int(s.aqi.max())}"),
        ("pollution", "aqi", "AQI", (w["aqi"] >= th["aqi_warning"]) & (w["aqi"] < th["aqi_critical"]), "warning",
         lambda s: f"AQI above {th['aqi_warning']} (Very Unhealthy) for {len(s)} h, peak {int(s.aqi.max())}"),
        ("traffic", "average_speed", "Speed", w["average_speed"] <= th["speed_critical"], "critical",
         lambda s: f"Severe congestion: speed at or below {th['speed_critical']} km/h for {len(s)} h, "
                   f"min {s.average_speed.min():.1f} km/h"),
        ("traffic", "average_speed", "Speed", (w["average_speed"] <= th["speed_warning"]) &
         (w["average_speed"] > th["speed_critical"]), "warning",
         lambda s: f"Heavy congestion: speed below {th['speed_warning']} km/h for {len(s)} h"),
        ("energy", "energy_consumption", "Energy", w["energy_pct"] >= th["energy_pct_critical"], "critical",
         lambda s: f"Energy demand above {th['energy_pct_critical']:.0f}% of the area's normal peak for {len(s)} h, "
                   f"max {s.energy_consumption.max():.1f} MWh"),
        ("energy", "energy_consumption", "Energy", (w["energy_pct"] >= th["energy_pct_warning"]) &
         (w["energy_pct"] < th["energy_pct_critical"]), "warning",
         lambda s: f"High energy demand (above {th['energy_pct_warning']:.0f}% of normal peak) for {len(s)} h"),
        ("risk", "risk_score", "City condition", w["risk_score"] >= th["risk_critical"], "critical",
         lambda s: f"City condition score at or above {th['risk_critical']:.0f} for {len(s)} h, peak {s.risk_score.max():.1f}"),
    ]
    alerts = []
    for category, metric, label, mask, severity, text in rules:
        for seg in _episodes(mask, w):
            if len(seg) < th["min_episode_hours"] and severity != "critical":
                continue
            a0, t0, t1 = seg.iloc[0], seg["event_time"].min(), seg["event_time"].max()
            alerts.append({
                "id": f"TH-{category}-{severity}-{a0.area_id}-{t0:%Y%m%d%H}",
                "source": "threshold", "category": category, "severity": severity, "metric": metric,
                "area_id": a0.area_id, "area_name": a0.area_name,
                "title": f"{label} {severity} in {a0.area_name}", "message": text(seg),
                "start": t0.strftime("%Y-%m-%d %H:%M"), "end": t1.strftime("%Y-%m-%d %H:%M"),
                "timestamp": t1.strftime("%Y-%m-%d %H:%M"), "duration_hours": len(seg),
                "peak_value": round(float(seg[metric].max() if metric != "average_speed" else seg[metric].min()), 2),
            })
    return alerts


def anomaly_alerts() -> list[dict]:
    out = []
    for a in store.json_optional("anomalies.json", []):
        out.append({"id": f"AN-{a['id']}", "source": "anomaly", "category": a["category"], "severity": a["severity"],
                    "metric": a["metric"], "area_id": a["area_id"], "area_name": a["area_name"],
                    "title": f"Anomaly: {a['metric'].replace('_', ' ')} in {a['area_name']}",
                    "message": a["explanation"], "start": a["timestamp"], "end": a["timestamp"],
                    "timestamp": a["timestamp"], "duration_hours": 1, "peak_value": a["observed"],
                    "expected": a["expected"], "score": a["score"]})
    return out


def list_alerts(status: str = "all", severity: str | None = None, category: str | None = None,
                area: str | None = None, source: str | None = None, limit: int = 200, offset: int = 0) -> dict:
    th = get_thresholds()
    items = threshold_alerts(th) + anomaly_alerts()
    resolved = _resolved()
    for a in items:
        r = resolved.get(a["id"])
        a["status"] = "resolved" if r else "open"
        a["resolved_at"] = r["resolved_at"] if r else None
    if status != "all":
        items = [a for a in items if a["status"] == status]
    if severity:
        items = [a for a in items if a["severity"] in severity.split(",")]
    if category:
        items = [a for a in items if a["category"] in category.split(",")]
    if area and area != "all":
        items = [a for a in items if a["area_id"] in area.split(",")]
    if source:
        items = [a for a in items if a["source"] == source]
    order = {"critical": 0, "warning": 1, "info": 2}
    items.sort(key=lambda a: (a["timestamp"], -order[a["severity"]]), reverse=True)
    summary = {s: sum(1 for a in items if a["severity"] == s) for s in order}
    return {"total": len(items), "summary": summary, "thresholds": th,
            "items": items[offset: offset + limit], "offset": offset, "limit": limit}
