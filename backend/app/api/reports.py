"""CSV exports and PDF reports."""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Literal

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from app.services.data import AREAS_META, METRIC_INFO, filter_frame, store

router = APIRouter(tags=["reports"])

ALL_COLS = ["event_time", "area_id", "area_name", "vehicle_count", "average_speed", "congestion_level", "pm25", "pm10",
            "no2", "aqi", "air_quality", "temperature", "humidity", "wind_speed", "rainfall", "energy_consumption",
            "demand_level", "risk_score", "risk_level"]


def _frame(area, start, end, metrics, granularity):
    df = filter_frame(store.integrated(), area, start, end)
    if df.empty:
        raise HTTPException(status_code=404, detail="No records for the selected filters")
    cols = ALL_COLS
    if metrics:
        ms = [m for m in metrics.split(",") if m in METRIC_INFO]
        cols = ["event_time", "area_id", "area_name"] + ms
    df = df[cols]
    if granularity != "hour":
        rule = {"day": "D", "week": "W-MON", "month": "MS"}[granularity]
        num = [c for c in cols if c in METRIC_INFO]
        agg = {c: ("sum" if c in ("energy_consumption", "rainfall") else "mean") for c in num}
        df = df.groupby([pd.Grouper(key="event_time", freq=rule), "area_id", "area_name"]).agg(agg).round(2).reset_index()
    return df


@router.get("/reports/csv", summary="Download filtered data as CSV")
def csv_export(area: str | None = None, start: str | None = None, end: str | None = None,
               metrics: str | None = Query(None, description="Comma-separated metrics; default all"),
               granularity: Literal["hour", "day", "week", "month"] = "day"):
    df = _frame(area, start, end, metrics, granularity)
    buf = io.StringIO()
    buf.write("# SmartCity IQ export - SYNTHETIC DATA (simulated, not real measurements)\n")
    df.to_csv(buf, index=False)
    name = f"smartcity_{granularity}_{(area or 'all').replace(',', '-')}_{start or 'begin'}_{end or 'end'}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/reports/summary", summary="Period summary used by the Reports page (daily/weekly/area comparison)")
def summary(area: str | None = None, start: str | None = None, end: str | None = None):
    df = filter_frame(store.integrated(), area, start, end)
    if df.empty:
        raise HTTPException(status_code=404, detail="No records for the selected filters")
    by_area = df.groupby(["area_id", "area_name"]).agg(
        avg_vehicles=("vehicle_count", "mean"), avg_speed=("average_speed", "mean"), avg_pm25=("pm25", "mean"),
        max_aqi=("aqi", "max"), avg_temperature=("temperature", "mean"), total_rainfall=("rainfall", "sum"),
        total_energy=("energy_consumption", "sum"), avg_risk=("risk_score", "mean")).round(1).reset_index()
    weekly = df.groupby(pd.Grouper(key="event_time", freq="W-MON")).agg(
        avg_vehicles=("vehicle_count", "mean"), avg_pm25=("pm25", "mean"), total_energy=("energy_consumption", "sum"),
        avg_temperature=("temperature", "mean")).round(1).reset_index()
    weekly["week"] = weekly.event_time.dt.strftime("%Y-%m-%d")
    daily = df.groupby(df.event_time.dt.date).agg(
        avg_vehicles=("vehicle_count", "mean"), avg_pm25=("pm25", "mean"), max_aqi=("aqi", "max"),
        total_energy=("energy_consumption", "sum"), avg_temperature=("temperature", "mean"),
        rainfall=("rainfall", "sum")).round(1).reset_index().rename(columns={"event_time": "date"})
    daily["date"] = daily["date"].astype(str)
    return {"records": len(df), "start": str(df.event_time.min()), "end": str(df.event_time.max()),
            "by_area": by_area.to_dict(orient="records"),
            "weekly": weekly.drop(columns="event_time").to_dict(orient="records"),
            "daily": daily.tail(62).to_dict(orient="records")}


@router.get("/reports/pdf", summary="Generate a PDF report for the selected period and areas")
def pdf_report(area: str | None = None, start: str | None = None, end: str | None = None):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    df = filter_frame(store.integrated(), area, start, end)
    if df.empty:
        raise HTTPException(status_code=404, detail="No records for the selected filters")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm,
                            bottomMargin=1.5 * cm, title="SmartCity IQ Report")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=colors.HexColor("#0B1B33"), fontSize=20, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=colors.HexColor("#0E7490"), spaceBefore=10)
    small = ParagraphStyle("s", parent=ss["Normal"], fontSize=8.5, textColor=colors.HexColor("#475569"))
    body = ss["BodyText"]

    def table(rows, widths=None):
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1B33")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")), ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    lo, hi = df.event_time.min(), df.event_time.max()
    areas = ", ".join(sorted(df.area_name.unique()))
    story = [Paragraph("SmartCity IQ — Urban Conditions Report", h1),
             Paragraph(f"Lahore, Pakistan · {lo:%d %b %Y} to {hi:%d %b %Y} · Areas: {areas}", small),
             Paragraph(f"Generated {datetime.now(timezone.utc):%d %b %Y %H:%M} UTC · Source: Spark-processed integrated "
                       f"dataset ({len(df):,} area-hours). <b>All data is synthetic (simulated).</b>", small),
             Spacer(1, 10), Paragraph("Executive summary", h2)]
    worst_aqi = df.groupby("area_name").aqi.mean().idxmax()
    busiest = df.groupby("area_name").vehicle_count.mean().idxmax()
    peak = df.loc[df.energy_consumption.idxmax()]
    story.append(Paragraph(
        f"Average AQI across the period was <b>{df.aqi.mean():.0f}</b> with the poorest air quality in <b>{worst_aqi}</b>. "
        f"<b>{busiest}</b> carried the highest traffic (mean {df.groupby('area_name').vehicle_count.mean().max():.0f} "
        f"vehicles/h). Congested hours (High or Severe) made up "
        f"<b>{100 * df.congestion_level.isin(['High', 'Severe']).mean():.1f}%</b> of area-hours. Peak energy demand was "
        f"<b>{peak.energy_consumption:.1f} MWh</b> in {peak.area_name} on {peak.event_time:%d %b %H:%M}. "
        f"The mean project-defined City Condition score was <b>{df.risk_score.mean():.1f}/100</b>.", body))

    story.append(Paragraph("Area comparison", h2))
    g = df.groupby("area_name").agg(v=("vehicle_count", "mean"), s=("average_speed", "mean"), p=("pm25", "mean"),
                                    a=("aqi", "mean"), t=("temperature", "mean"), e=("energy_consumption", "sum"),
                                    r=("risk_score", "mean"))
    rows = [["Area", "Vehicles/h", "Speed km/h", "PM2.5", "AQI", "Temp °C", "Energy MWh", "Score"]]
    rows += [[n, f"{x.v:.0f}", f"{x.s:.1f}", f"{x.p:.1f}", f"{x.a:.0f}", f"{x.t:.1f}", f"{x.e:,.0f}", f"{x.r:.1f}"]
             for n, x in g.iterrows()]
    story.append(table(rows))

    story.append(Paragraph("Weekly trend", h2))
    wk = df.groupby(pd.Grouper(key="event_time", freq="W-MON")).agg(v=("vehicle_count", "mean"), p=("pm25", "mean"),
                                                                    e=("energy_consumption", "sum"), t=("temperature", "mean"))
    rows = [["Week starting", "Vehicles/h", "PM2.5", "Energy MWh", "Temp °C"]]
    rows += [[f"{i:%d %b %Y}", f"{x.v:.0f}", f"{x.p:.1f}", f"{x.e:,.0f}", f"{x.t:.1f}"] for i, x in wk.tail(16).iterrows()]
    story.append(table(rows))

    ml = store.json_optional("ml_metrics.json")
    if ml:
        story.append(Paragraph("Predictive models (Spark MLlib, chronological test set)", h2))
        rows = [["Model", "Algorithm", "Metric", "Model", "Best baseline"]]
        for m in ml["models"]:
            if m["kind"] == "regression":
                bb = min(m["baselines"].values(), key=lambda b: b["mae"])
                rows.append([m["title"], m["algorithm"], "MAE / R²", f"{m['metrics']['mae']} / {m['metrics']['r2']}",
                             f"MAE {bb['mae']}"])
            else:
                rows.append([m["title"], m["algorithm"], "Accuracy", f"{m['metrics']['accuracy']:.3f}",
                             f"{m['baselines']['persistence']['accuracy']:.3f}"])
        story.append(table(rows, [4.2 * cm, 4.3 * cm, 2.2 * cm, 3 * cm, 3 * cm]))

    an = [a for a in store.json_optional("anomalies.json", []) if lo <= pd.Timestamp(a["timestamp"]) <= hi
          and a["area_id"] in df.area_id.unique()]
    story.append(Paragraph(f"Anomalies in period ({len(an)})", h2))
    if an:
        rows = [["Time", "Area", "Metric", "Observed", "Expected", "Severity"]]
        rows += [[a["timestamp"], a["area_name"], a["metric"], f"{a['observed']}", f"{a['expected']}", a["severity"]]
                 for a in an[:15]]
        story.append(table(rows))
    else:
        story.append(Paragraph("No anomalies detected in the selected period.", body))
    story += [Spacer(1, 12), Paragraph("Method notes: AQI uses US EPA 2024 PM2.5 breakpoints applied to hourly values "
                                       "(simplification). The City Condition score is a project-defined indicator. "
                                       "Correlation does not imply causation.", small)]
    doc.build(story)
    buf.seek(0)
    name = f"smartcity_report_{(area or 'all').replace(',', '-')}_{lo:%Y%m%d}-{hi:%Y%m%d}.pdf"
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/areas-list", include_in_schema=False)
def _areas():
    return AREAS_META
