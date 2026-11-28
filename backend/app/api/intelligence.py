"""Machine-learning, anomaly and alert endpoints."""
from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services import alerts as alert_svc
from app.services.data import aqi_category, clean_records, filter_frame, store

router = APIRouter(tags=["intelligence"])


def _models() -> dict:
    return {m["name"]: m for m in store.json("ml_metrics.json")["models"]}


@router.get("/ml/models", summary="All trained Spark MLlib models with evaluation metrics")
def ml_models():
    doc = store.json("ml_metrics.json")
    slim = []
    for m in doc["models"]:
        slim.append({k: v for k, v in m.items() if k not in ("confusion_matrix",)})
    return {"generated_at": doc["generated_at"], "dataset_rows": doc["dataset_rows"], "models": slim}


@router.get("/ml/models/{name}", summary="One model: metrics, baselines, feature importance, confusion matrix")
def ml_model(name: str):
    models = _models()
    if name not in models:
        raise HTTPException(status_code=404, detail=f"Unknown model '{name}'. Available: {list(models)}")
    return models[name]


@router.get("/ml/models/{name}/predictions", summary="Actual vs predicted values on the held-out test period")
def ml_predictions(name: str, area: str | None = Query(None), start: str | None = None, end: str | None = None,
                   limit: int = Query(2000, le=20000)):
    if name not in _models():
        raise HTTPException(status_code=404, detail=f"Unknown model '{name}'")
    df = store.parquet(f"ml_predictions_{name}.parquet").copy()
    df["event_time"] = pd.to_datetime(df["ts"])
    df = filter_frame(df, area, start, end)
    if name != "traffic_congestion":
        df["error"] = (df["predicted"] - df["actual"]).round(2)
    if len(df) > limit:  # keep the most recent points
        df = df.tail(limit)
    return {"model": name, "n": len(df), "data": clean_records(df.drop(columns="event_time"))}


@router.get("/ml/forecast", summary="Next-hour forecast per area from every model")
def ml_forecast(area: str | None = None):
    out = []
    for name, m in _models().items():
        for f in m["forecast"]:
            if area and area != "all" and f["area_id"] not in area.split(","):
                continue
            row = {"model": name, "title": m["title"], "unit": m["unit"], **f}
            if name == "air_quality":
                # Approximate AQI category for the predicted PM2.5 (EPA 2024 breakpoints)
                from app.services.data import aqi_category as cat
                pm = f["predicted"]
                bp = [(0, 9, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150), (55.5, 125.4, 151, 200),
                      (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)]
                aqi = 500
                for lo, hi, ilo, ihi in bp:
                    if pm <= hi:
                        aqi = round((ihi - ilo) / (hi - lo) * (max(pm, lo) - lo) + ilo)
                        break
                row["predicted_aqi"] = aqi
                row["risk_category"] = cat(aqi)
            out.append(row)
    return {"horizon": "next hour", "forecasts": out}


@router.get("/anomalies", summary="Anomalies detected by the Spark anomaly-detection job")
def anomalies(category: str | None = None, severity: str | None = None, area: str | None = None,
              limit: int = Query(200, le=1000), offset: int = 0):
    items = store.json("anomalies.json")
    if category:
        items = [a for a in items if a["category"] in category.split(",")]
    if severity:
        items = [a for a in items if a["severity"] in severity.split(",")]
    if area and area != "all":
        items = [a for a in items if a["area_id"] in area.split(",")]
    return {"total": len(items), "items": items[offset: offset + limit],
            "evaluation": store.json_optional("anomaly_evaluation.json")}


@router.get("/anomalies/evaluation", summary="Precision/recall of the detector against injected ground truth")
def anomaly_evaluation():
    return store.json("anomaly_evaluation.json")


@router.get("/alerts", summary="Threshold + anomaly alerts with filters and pagination")
def alerts(status: str = Query("all", pattern="^(all|open|resolved)$"), severity: str | None = None,
           category: str | None = None, area: str | None = None, source: str | None = None,
           limit: int = Query(100, le=1000), offset: int = Query(0, ge=0)):
    return alert_svc.list_alerts(status, severity, category, area, source, limit, offset)


class ResolveBody(BaseModel):
    resolved: bool = True
    note: str | None = Field(None, max_length=300)


@router.post("/alerts/{alert_id}/resolve", summary="Mark an alert resolved (or re-open it)")
def resolve_alert(alert_id: str, body: ResolveBody | None = None):
    body = body or ResolveBody()
    return alert_svc.resolve(alert_id, body.resolved, body.note)


class Thresholds(BaseModel):
    window_days: int | None = Field(None, ge=1, le=60)
    aqi_warning: int | None = Field(None, ge=50, le=500)
    aqi_critical: int | None = Field(None, ge=50, le=500)
    speed_warning: float | None = Field(None, ge=5, le=60)
    speed_critical: float | None = Field(None, ge=5, le=60)
    energy_pct_warning: float | None = Field(None, ge=50, le=200)
    energy_pct_critical: float | None = Field(None, ge=50, le=200)
    risk_critical: float | None = Field(None, ge=10, le=100)
    min_episode_hours: int | None = Field(None, ge=1, le=24)


@router.get("/alerts/thresholds", summary="Current alert thresholds")
def get_thresholds():
    return alert_svc.get_thresholds()


@router.put("/alerts/thresholds", summary="Update alert thresholds")
def put_thresholds(body: Thresholds):
    return alert_svc.set_thresholds(body.model_dump())
