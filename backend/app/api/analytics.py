"""Analytics endpoints: overview, areas, time series, domain pages, correlations, risk score."""
from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from app.services import alerts as alert_svc
from app.services.data import (AREAS_META, METRIC_INFO, aqi_category, auto_granularity, clean_records, date_bounds,
                               filter_frame, resample, store)

router = APIRouter(tags=["analytics"])
AreaQ = Query(None, description="Area id (A01..A05), comma-separated list, or 'all'")
StartQ = Query(None, description="Start date/time, e.g. 2025-12-01")
EndQ = Query(None, description="End date/time, e.g. 2025-12-31")
Gran = Literal["auto", "hour", "day", "week", "month"]

DOMAIN_METRICS = {
    "traffic": ["vehicle_count", "average_speed"],
    "pollution": ["pm25", "pm10", "no2", "aqi"],
    "weather": ["temperature", "humidity", "wind_speed", "rainfall"],
    "energy": ["energy_consumption"],
}


def _period(area, start, end) -> pd.DataFrame:
    df = filter_frame(store.integrated(), area, start, end)
    if df.empty:
        raise HTTPException(status_code=404, detail="No records match the selected filters.")
    return df


def _delta(cur: float, prev: float) -> float | None:
    return None if not prev else round(100 * (cur - prev) / prev, 1)


@router.get("/meta", summary="Dataset metadata: areas, date range, record counts")
def meta():
    df = store.integrated()
    lo, hi = date_bounds()
    quality = store.json_optional("data_quality.json", {})
    return {
        "project": "SmartCity IQ", "city": "Lahore, Pakistan", "synthetic": True,
        "disclaimer": "All data is synthetic (simulated) and modelled on public patterns of Lahore. "
                      "It is not real sensor data.",
        "areas": [{"area_id": k, **v} for k, v in AREAS_META.items()],
        "date_range": {"start": lo.strftime("%Y-%m-%d %H:%M"), "end": hi.strftime("%Y-%m-%d %H:%M")},
        "records": {"integrated": len(df), "per_domain": 43_800, "total_raw": 175_200},
        "metrics": {k: {"label": v[0], "unit": v[1], "domain": v[2]} for k, v in METRIC_INFO.items()},
        "last_processed": quality.get("generated_at"),
    }


@router.get("/overview", summary="City overview KPIs, trends, area comparison and recent alerts")
def overview(area: str | None = AreaQ, start: str | None = StartQ, end: str | None = EndQ):
    full = store.integrated()
    df = _period(area, start, end)
    latest_ts = df["event_time"].max()
    latest = df[df["event_time"] == latest_ts]
    span = df["event_time"].max() - df["event_time"].min() + pd.Timedelta(hours=1)
    prev = filter_frame(full, area).loc[lambda d: (d.event_time < df.event_time.min()) &
                                                  (d.event_time >= df.event_time.min() - span)]

    def kpi(metric: str, how: str = "mean"):
        cur = float(getattr(df[metric], how)())
        before = float(getattr(prev[metric], how)()) if not prev.empty else None
        return {"value": round(cur, 2), "latest": round(float(getattr(latest[metric], how)()), 2),
                "change_pct": _delta(cur, before) if before else None}

    congested = float((df["congestion_level"].isin(["High", "Severe"])).mean() * 100)
    gran = auto_granularity(df)
    alerts = alert_svc.list_alerts(status="open", limit=6)
    return {
        "period": {"start": df.event_time.min().strftime("%Y-%m-%d %H:%M"), "end": latest_ts.strftime("%Y-%m-%d %H:%M"),
                   "hours": int(df.event_time.nunique()), "granularity": gran},
        "kpis": {
            "monitored_areas": int(df.area_id.nunique()),
            "vehicle_count": kpi("vehicle_count"), "average_speed": kpi("average_speed"),
            "congested_hours_pct": round(congested, 1),
            "pm25": kpi("pm25"), "aqi": kpi("aqi"), "temperature": kpi("temperature"),
            "energy_consumption": kpi("energy_consumption", "sum"), "risk_score": kpi("risk_score"),
            "latest_vehicle_volume": int(latest["vehicle_count"].sum()),
            "latest_aqi_category": aqi_category(float(latest["aqi"].mean())),
        },
        "trend": resample(df, ["vehicle_count", "pm25", "aqi", "energy_consumption", "temperature", "risk_score"],
                          gran, by_area=False),
        "areas": _area_snapshot(df, latest),
        "weather_now": clean_records(latest[["area_id", "area_name", "temperature", "humidity", "wind_speed",
                                             "rainfall"]].round(1)),
        "recent_alerts": alerts["items"],
        "latest_timestamp": latest_ts.strftime("%Y-%m-%d %H:%M"),
    }


def _area_snapshot(df: pd.DataFrame, latest: pd.DataFrame) -> list[dict]:
    g = df.groupby(["area_id", "area_name"]).agg(
        avg_vehicles=("vehicle_count", "mean"), avg_speed=("average_speed", "mean"), avg_pm25=("pm25", "mean"),
        avg_aqi=("aqi", "mean"), avg_temperature=("temperature", "mean"), total_energy=("energy_consumption", "sum"),
        avg_risk=("risk_score", "mean"), avg_traffic_score=("traffic_score", "mean"),
        avg_pollution_score=("pollution_score", "mean"), avg_energy_score=("energy_score", "mean"),
        congested_pct=("congestion_level", lambda s: 100 * s.isin(["High", "Severe"]).mean())).reset_index()
    l = latest.set_index("area_id")
    rows = []
    for r in clean_records(g.round(2)):
        a = r["area_id"]
        r.update(AREAS_META[a] | {"area_name": AREAS_META[a]["name"]})
        if a in l.index:
            x = l.loc[a]
            r["latest"] = {"vehicle_count": int(x.vehicle_count), "average_speed": float(x.average_speed),
                           "congestion_level": x.congestion_level, "pm25": float(x.pm25), "aqi": int(x.aqi),
                           "air_quality": x.air_quality, "temperature": float(x.temperature),
                           "energy_consumption": float(x.energy_consumption), "demand_level": x.demand_level,
                           "risk_score": float(x.risk_score), "risk_level": x.risk_level}
        rows.append(r)
    return rows


@router.get("/areas", summary="All monitored areas with summary statistics for the period")
def areas(start: str | None = StartQ, end: str | None = EndQ):
    df = _period(None, start, end)
    return _area_snapshot(df, df[df.event_time == df.event_time.max()])


@router.get("/areas/{area_id}", summary="Detailed profile of one area")
def area_detail(area_id: str, start: str | None = StartQ, end: str | None = EndQ):
    if area_id not in AREAS_META:
        raise HTTPException(status_code=404, detail=f"Unknown area '{area_id}'")
    df = _period(area_id, start, end)
    snap = _area_snapshot(df, df[df.event_time == df.event_time.max()])[0]
    hourly = df.groupby("hour").agg(vehicle_count=("vehicle_count", "mean"), pm25=("pm25", "mean"),
                                    energy_consumption=("energy_consumption", "mean")).reset_index().round(1)
    anomalies = [a for a in store.json_optional("anomalies.json", []) if a["area_id"] == area_id][:10]
    return {**snap, "hourly_profile": clean_records(hourly),
            "trend": resample(df, ["vehicle_count", "pm25", "energy_consumption", "risk_score"], auto_granularity(df), False),
            "recent_anomalies": anomalies}


@router.get("/timeseries", summary="Time series for any metrics, aggregated to hour/day/week/month")
def timeseries(metrics: str = Query("vehicle_count,pm25", description="Comma-separated metric names"),
               area: str | None = AreaQ, start: str | None = StartQ, end: str | None = EndQ,
               granularity: Gran = "auto", by_area: bool = False):
    ms = [m.strip() for m in metrics.split(",") if m.strip()]
    bad = [m for m in ms if m not in METRIC_INFO]
    if bad:
        raise HTTPException(status_code=422, detail=f"Unknown metric(s) {bad}. Valid: {list(METRIC_INFO)}")
    df = _period(area, start, end)
    gran = auto_granularity(df) if granularity == "auto" else granularity
    return {"granularity": gran, "metrics": ms, "by_area": by_area, "data": resample(df, ms, gran, by_area)}


@router.get("/domain/{domain}", summary="Analytics for one domain: traffic, pollution, weather or energy")
def domain(domain: Literal["traffic", "pollution", "weather", "energy"], area: str | None = AreaQ,
           start: str | None = StartQ, end: str | None = EndQ):
    df = _period(area, start, end)
    ms = DOMAIN_METRICS[domain]
    gran = auto_granularity(df)
    stats = {}
    for m in ms:
        s = df[m]
        stats[m] = {"mean": round(float(s.mean()), 2), "min": round(float(s.min()), 2), "max": round(float(s.max()), 2),
                    "p95": round(float(s.quantile(0.95)), 2), "total": round(float(s.sum()), 1)}
    hourly = df.groupby("hour")[ms].mean().round(2).reset_index()
    weekday = df.groupby(["day_of_week", "day_name"])[ms].mean().round(2).reset_index().sort_values("day_of_week")
    monthly = df.groupby("month_num")[ms].agg({m: ("sum" if m in ("energy_consumption", "rainfall") else "mean")
                                               for m in ms}).round(2).reset_index()
    by_area = df.groupby(["area_id", "area_name"])[ms].agg(
        {m: ("sum" if m in ("energy_consumption", "rainfall") else "mean") for m in ms}).round(2).reset_index()
    out = {"domain": domain, "granularity": gran, "stats": stats,
           "trend": resample(df, ms, gran, by_area=False),
           "trend_by_area": resample(df, [ms[0]], gran, by_area=True),
           "hourly_profile": clean_records(hourly), "weekday_profile": clean_records(weekday),
           "monthly": clean_records(monthly), "by_area": clean_records(by_area)}

    if domain == "traffic":
        dist = df.groupby(["congestion_level"]).size()
        out["congestion_distribution"] = [{"level": k, "hours": int(dist.get(k, 0))} for k in ["Low", "Moderate", "High", "Severe"]]
        heat = df.groupby(["day_of_week", "hour"])["vehicle_count"].mean().round(0).reset_index()
        out["heatmap"] = clean_records(heat)
        peak = df.groupby("hour")["vehicle_count"].mean()
        out["peak_hours"] = [int(h) for h in peak.sort_values(ascending=False).index[:3]]
    elif domain == "pollution":
        cats = ["Good", "Moderate", "Unhealthy for Sensitive Groups", "Unhealthy", "Very Unhealthy", "Hazardous"]
        dist = df["air_quality"].value_counts()
        out["aqi_distribution"] = [{"category": c, "hours": int(dist.get(c, 0))} for c in cats]
        out["aqi_method"] = ("US EPA AQI (2024 PM2.5 breakpoints) applied to hourly PM2.5. The official method uses "
                             "24-hour averages, so hourly AQI here is a documented simplification.")
    elif domain == "weather":
        out["rain_hours"] = int((df["rainfall"] > 0).sum())
        bins = pd.cut(df["temperature"], [-10, 15, 20, 25, 30, 35, 50], labels=["<15", "15-20", "20-25", "25-30", "30-35", ">35"])
        out["temp_vs_energy"] = clean_records(df.groupby(bins, observed=True)["energy_consumption"].mean().round(2)
                                              .reset_index().rename(columns={"temperature": "band"}).astype({"band": str}))
        rb = pd.cut(df["rainfall"], [-0.1, 0, 2, 5, 10, 200], labels=["Dry", "0-2", "2-5", "5-10", ">10"])
        out["rain_vs_speed"] = clean_records(df.groupby(rb, observed=True)["average_speed"].mean().round(1)
                                             .reset_index().rename(columns={"rainfall": "band"}).astype({"band": str}))
    elif domain == "energy":
        peak_idx = df["energy_consumption"].idxmax()
        p = df.loc[peak_idx]
        out["peak"] = {"area_name": p.area_name, "timestamp": p.event_time.strftime("%Y-%m-%d %H:%M"),
                       "value": float(p.energy_consumption)}
        dist = df["demand_level"].value_counts()
        out["demand_distribution"] = [{"level": k, "hours": int(dist.get(k, 0))} for k in ["Low", "Medium", "High", "Peak"]]
    return out


@router.get("/correlations", summary="Cross-domain correlations computed by Spark")
def correlations():
    return {"note": "Correlation does not imply causation. 'controlled_r' removes the shared area/month/hour-of-day "
                    "pattern (residual correlation), which exposes confounding by season and time of day.",
            "pairs": store.json("analytics_correlations.json")}


@router.get("/scatter", summary="Sampled points for cross-domain scatter plots")
def scatter(x: str = "vehicle_count", y: str = "pm25", area: str | None = AreaQ, season: str | None = None):
    pts = store.json("analytics_scatter_sample.json")
    if x not in METRIC_INFO or y not in METRIC_INFO:
        raise HTTPException(status_code=422, detail="Unknown metric")
    if area and area != "all":
        pts = [p for p in pts if p["area_id"] in area.split(",")]
    if season and season != "all":
        pts = [p for p in pts if p["season"] == season]
    data = [{"x": p[x], "y": p[y], "area_id": p["area_id"], "season": p["season"], "ts": p["ts"]} for p in pts
            if p.get(x) is not None and p.get(y) is not None]
    xs, ys = np.array([d["x"] for d in data]), np.array([d["y"] for d in data])
    r = float(np.corrcoef(xs, ys)[0, 1]) if len(data) > 2 else None
    slope, intercept = (np.polyfit(xs, ys, 1).tolist() if len(data) > 2 else (None, None))
    return {"x": x, "y": y, "n": len(data), "pearson_r": round(r, 3) if r is not None else None,
            "trend": {"slope": slope, "intercept": intercept}, "points": data}


@router.get("/risk", summary="Configurable City Condition score (project-defined indicator)")
def risk(w_traffic: float = Query(0.35, ge=0, le=1), w_pollution: float = Query(0.40, ge=0, le=1),
         w_energy: float = Query(0.25, ge=0, le=1), area: str | None = AreaQ, start: str | None = StartQ,
         end: str | None = EndQ):
    total = w_traffic + w_pollution + w_energy
    if total <= 0:
        raise HTTPException(status_code=422, detail="At least one weight must be positive")
    wt, wp, we = w_traffic / total, w_pollution / total, w_energy / total
    df = _period(area, start, end).copy()
    df["score"] = wt * df.traffic_score + wp * df.pollution_score + we * df.energy_score
    latest = df[df.event_time == df.event_time.max()]
    per_area = df.groupby(["area_id", "area_name"]).agg(score=("score", "mean"), traffic=("traffic_score", "mean"),
                                                         pollution=("pollution_score", "mean"),
                                                         energy=("energy_score", "mean")).reset_index()
    per_area["contrib_traffic"] = wt * per_area.traffic
    per_area["contrib_pollution"] = wp * per_area.pollution
    per_area["contrib_energy"] = we * per_area.energy
    lat = latest.set_index("area_id")["score"]
    per_area["latest_score"] = per_area.area_id.map(lat)
    level = lambda s: "Critical" if s >= 70 else "High" if s >= 50 else "Moderate" if s >= 30 else "Low"
    rows = clean_records(per_area.round(1).sort_values("score", ascending=False))
    for r in rows:
        r["level"] = level(r["score"])
    city = float(df.score.mean())
    return {
        "definition": "City Condition score = w_t*traffic + w_p*pollution + w_e*energy, each component scaled 0-100. "
                      "traffic = (62 - speed)/(62-10); pollution = AQI/300; energy = consumption / area 95th percentile. "
                      "This is a project-defined indicator, NOT an official government index.",
        "weights": {"traffic": round(wt, 3), "pollution": round(wp, 3), "energy": round(we, 3)},
        "city_score": round(city, 1), "city_level": level(city),
        "city_latest": round(float(latest.score.mean()), 1),
        "components": {"traffic": round(float(df.traffic_score.mean()), 1),
                       "pollution": round(float(df.pollution_score.mean()), 1),
                       "energy": round(float(df.energy_score.mean()), 1)},
        "areas": rows,
        "trend": clean_records(df.groupby(pd.Grouper(key="event_time", freq="D" if auto_granularity(df) != "hour" else "h"))
                               ["score"].mean().round(1).reset_index().assign(
                                   ts=lambda d: d.event_time.dt.strftime("%Y-%m-%d %H:%M")).drop(columns="event_time")),
    }
