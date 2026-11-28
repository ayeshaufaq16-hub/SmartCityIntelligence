"""
SmartCity AI Assistant - grounded, rule-based analytical question answering.

The assistant never generates numbers itself. It (1) parses the question into an intent plus entities
(areas, metric, time window, superlative), (2) runs a deterministic analytical function over the
Spark-produced data / model outputs, and (3) phrases the result, returning the supporting data and
its source so every answer can be verified. Unknown questions get suggestions instead of guesses.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pandas as pd

from app.services import alerts as alert_svc
from app.services.data import AREAS_META, store

AREA_ALIASES = {
    "A01": ["gulberg"], "A02": ["johar town", "johar", "johartown"], "A03": ["dha", "defence", "defense"],
    "A04": ["model town", "modeltown"], "A05": ["wapda town", "wapda"],
}
METRICS = [  # (key, aliases, label, unit, "higher is worse")
    ("congestion", ["congestion", "congested", "jam", "traffic jam", "slowest", "slow"], "congestion", "% congested hours", True),
    ("vehicle_count", ["traffic", "vehicle", "vehicles", "cars", "busiest", "busy"], "traffic volume", "vehicles/h", True),
    ("average_speed", ["speed", "fastest"], "average speed", "km/h", False),
    ("pm25", ["pm2.5", "pm25", "pm 2.5", "particulate"], "PM2.5", "µg/m³", True),
    ("aqi", ["air quality", "aqi", "pollution", "polluted", "smog", "air"], "AQI", "", True),
    ("no2", ["no2", "nitrogen"], "NO₂", "µg/m³", True),
    ("pm10", ["pm10"], "PM10", "µg/m³", True),
    ("temperature", ["temperature", "hot", "hottest", "cold", "coldest", "heat", "warm"], "temperature", "°C", True),
    ("humidity", ["humidity", "humid"], "humidity", "%", True),
    ("rainfall", ["rain", "rainfall", "wettest", "precipitation"], "rainfall", "mm", True),
    ("wind_speed", ["wind", "windy"], "wind speed", "m/s", False),
    ("energy_consumption", ["energy", "electricity", "power", "demand", "consumption", "load"], "energy consumption", "MWh", True),
    ("risk_score", ["risk", "condition score", "city score", "riskiest", "dangerous"], "City Condition score", "/100", True),
]
MODEL_FOR = {"vehicle_count": "traffic_volume", "congestion": "traffic_congestion", "pm25": "air_quality",
             "aqi": "air_quality", "energy_consumption": "energy_demand"}
EXAMPLES = ["Which area has the highest traffic congestion?", "Which area has the worst air quality?",
            "How does temperature affect energy consumption?", "What is the predicted traffic volume in Gulberg?",
            "Which area has the highest risk score?", "Show pollution trends for the last seven days",
            "Compare DHA and Gulberg energy use", "What is the peak traffic hour in Johar Town?",
            "How many critical alerts are open?", "How accurate is the energy model?"]


@dataclass
class Parsed:
    text: str
    areas: list[str] = field(default_factory=list)
    metric: str | None = None
    days: int | None = None
    month: int | None = None
    lowest: bool = False


def _find_metric(t: str) -> str | None:
    """METRICS is ordered from most to least specific, so "traffic congestion" resolves to congestion
    and "PM2.5 pollution" resolves to PM2.5."""
    for key, aliases, *_ in METRICS:
        if any(re.search(rf"\b{re.escape(a)}\b", t) for a in aliases):
            return key
    return None


def parse(q: str) -> Parsed:
    t = q.lower().strip()
    p = Parsed(text=t)
    for aid, aliases in AREA_ALIASES.items():
        if any(re.search(rf"\b{re.escape(a)}\b", t) for a in aliases):
            p.areas.append(aid)
    p.metric = _find_metric(t)
    words = {"one": 1, "two": 2, "three": 3, "seven": 7, "fourteen": 14, "thirty": 30}
    m = re.search(r"last\s+(\d+|one|two|three|seven|fourteen|thirty)\s+(day|days|week|weeks|month|months)", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else words[m.group(1)]
        p.days = n * (7 if "week" in m.group(2) else 30 if "month" in m.group(2) else 1)
    elif re.search(r"last week|past week", t):
        p.days = 7
    elif re.search(r"last month|past month", t):
        p.days = 30
    elif re.search(r"\btoday\b|latest day|yesterday", t):
        p.days = 1
    months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
              "november", "december"]
    for i, mo in enumerate(months, 1):
        if re.search(rf"\b{mo}\b|\b{mo[:3]}\b", t):
            p.month = i
    p.lowest = bool(re.search(r"\b(lowest|least|best|cleanest|minimum|min|fewest|coolest|coldest|fastest|quietest)\b", t))
    return p


def _meta(key):
    return next(m for m in METRICS if m[0] == key)


def _window(p: Parsed) -> pd.DataFrame:
    df = store.integrated()
    if p.month:
        df = df[df.event_time.dt.month == p.month]
    if p.days:
        df = df[df.event_time > df.event_time.max() - pd.Timedelta(days=p.days)]
    return df


def _period_label(p: Parsed, df: pd.DataFrame) -> str:
    return f"{df.event_time.min():%d %b} – {df.event_time.max():%d %b %Y}"


def answer_ranking(p: Parsed) -> dict:
    key = p.metric or "risk_score"
    _, _, label, unit, worse_high = _meta(key)
    df = _window(p)
    if key == "congestion":
        s = df.groupby("area_name").congestion_level.apply(lambda c: 100 * c.isin(["High", "Severe"]).mean())
    elif key in ("rainfall", "energy_consumption"):
        s = df.groupby("area_name")[key].sum()
    else:
        s = df.groupby("area_name")[key].mean()
    want_low = p.lowest
    # "worst air quality" means highest AQI; "best" means lowest
    if re.search(r"\bworst\b", p.text):
        want_low = not worse_high
    s = s.sort_values(ascending=want_low)
    top = s.index[0]
    word = "lowest" if want_low else "highest"
    u = f" {unit}" if unit else ""
    agg = "total" if key in ("rainfall", "energy_consumption") else "average"
    text = (f"**{top}** has the {word} {label} ({agg} **{s.iloc[0]:,.1f}{u}**) for {_period_label(p, df)}. "
            f"Ranking: " + ", ".join(f"{a} {v:,.1f}" for a, v in s.items()) + ".")
    return {"text": text, "chart": {"type": "bar", "x": "area", "y": label,
                                    "data": [{"area": a, "value": round(float(v), 2)} for a, v in s.items()]},
            "source": f"Spark integrated dataset (smart_city), {len(df):,} area-hours"}


def answer_prediction(p: Parsed) -> dict:
    key = p.metric if p.metric in MODEL_FOR else "vehicle_count"
    name = MODEL_FOR[key]
    doc = {m["name"]: m for m in store.json("ml_metrics.json")["models"]}
    m = doc[name]
    fc = m["forecast"]
    if p.areas:
        fc = [f for f in fc if f["area_id"] in p.areas]
    lines = []
    for f in fc:
        v = f["predicted"]
        cur = f["current_value"]
        lines.append(f"{f['area_name']}: **{v if isinstance(v, str) else f'{v:,.1f}'}** {m['unit'] if not isinstance(v, str) else ''}"
                     f" (now {cur if isinstance(cur, str) else f'{cur:,.1f}'})")
    met = m["metrics"]
    quality = (f"MAE {met['mae']} {m['unit']}, R² {met['r2']}" if m["kind"] == "regression"
               else f"accuracy {met['accuracy']:.1%}")
    text = (f"Next-hour forecast ({fc[0]['forecast_for'][:16]}) from the **{m['algorithm']}** ({m['title']}):\n- "
            + "\n- ".join(lines) + f"\n\nTest-set performance: {quality} on {m['test_rows']:,} held-out hours. "
            "Forecasts extend one hour beyond the latest observation, which is the horizon the model was trained for.")
    return {"text": text, "source": f"Spark MLlib model '{name}' v{m['version']} (trained {m['trained_at'][:10]})",
            "table": fc}


def answer_correlation(p: Parsed, q: str) -> dict:
    corr = store.json("analytics_correlations.json")
    ms = [k for k, al, *_ in METRICS if any(re.search(rf"\b{re.escape(a)}\b", p.text) for a in al)]
    alias = {"aqi": "pm25", "congestion": "average_speed"}
    ms = [alias.get(m, m) for m in ms]
    best = None
    for r in corr:
        score = (r["x"] in ms) + (r["y"] in ms)
        if score and (best is None or score > best[0]):
            best = (score, r)
    if not best:
        best = (0, corr[2])
    r = best[1]
    strength = lambda v: "very strong" if abs(v) > .8 else "strong" if abs(v) > .6 else "moderate" if abs(v) > .3 else "weak"
    direction = lambda v: "positive" if v > 0 else "negative"
    text = (f"Across all areas and hours, **{r['x'].replace('_', ' ')}** and **{r['y'].replace('_', ' ')}** have a "
            f"{strength(r['pearson_r'])} {direction(r['pearson_r'])} correlation (Pearson r = **{r['pearson_r']:+.2f}**). "
            f"After removing the shared season and time-of-day pattern, r = **{r['controlled_r']:+.2f}**. ")
    if abs(r["pearson_r"] - r["controlled_r"]) > 0.25:
        text += ("The large difference shows **confounding**: much of the raw relationship comes from both variables "
                 "following the same seasonal/daily cycle. ")
    text += "Correlation does not prove causation."
    if r["x"] == "temperature" and r["y"] == "energy_consumption":
        bands = store.integrated().assign(band=lambda d: pd.cut(d.temperature, [-10, 15, 25, 32, 50],
                                                                labels=["<15°C", "15–25°C", "25–32°C", "≥32°C"]))
        b = bands.groupby("band", observed=True).energy_consumption.mean()
        text += " Average hourly consumption by temperature band: " + ", ".join(f"{k} {v:.1f} MWh" for k, v in b.items()) + "."
    return {"text": text, "source": "Spark correlation analysis (analytics/correlations)",
            "chart": {"type": "bar", "x": "season", "y": "r",
                      "data": [{"area": s, "value": v} for s, v in r["by_season"].items()]}}


def answer_trend(p: Parsed) -> dict:
    key = p.metric or "aqi"
    if key == "congestion":
        key = "average_speed"
    _, _, label, unit, _ = _meta(key)
    if not p.days and not p.month:
        p.days = 7
    df = _window(p)
    if p.areas:
        df = df[df.area_id.isin(p.areas)]
    how = "sum" if key in ("rainfall", "energy_consumption") else "mean"
    d = df.groupby(df.event_time.dt.date)[key].agg(how)
    first, last = d.iloc[0], d.iloc[-1]
    change = 100 * (last - first) / first if first else 0
    where = ", ".join(AREAS_META[a]["name"] for a in p.areas) if p.areas else "all areas"
    text = (f"Daily {label} for {where}, {_period_label(p, df)}: started at **{first:,.1f}**, ended at **{last:,.1f}{' ' + unit if unit else ''}** "
            f"({change:+.1f}%). Highest day {d.idxmax():%d %b} ({d.max():,.1f}), lowest {d.idxmin():%d %b} ({d.min():,.1f}).")
    return {"text": text, "source": "Spark integrated dataset, aggregated by day",
            "chart": {"type": "line", "x": "date", "y": label,
                      "data": [{"area": str(k), "value": round(float(v), 2)} for k, v in d.items()]}}


def answer_compare(p: Parsed) -> dict:
    key = p.metric or "risk_score"
    _, _, label, unit, _ = _meta(key if key != "congestion" else "average_speed")
    key = "average_speed" if key == "congestion" else key
    df = _window(p)
    how = "sum" if key in ("rainfall", "energy_consumption") else "mean"
    s = df[df.area_id.isin(p.areas)].groupby("area_name")[key].agg(how).sort_values(ascending=False)
    a, b = s.index[0], s.index[-1]
    diff = 100 * (s.iloc[0] - s.iloc[-1]) / s.iloc[-1]
    text = (f"{label.capitalize()} ({'total' if how == 'sum' else 'average'}, {_period_label(p, df)}): "
            + ", ".join(f"**{k}** {v:,.1f} {unit}" for k, v in s.items()) + f". {a} is {diff:.1f}% higher than {b}.")
    return {"text": text, "source": "Spark integrated dataset",
            "chart": {"type": "bar", "x": "area", "y": label, "data": [{"area": k, "value": round(float(v), 2)} for k, v in s.items()]}}


def answer_peak(p: Parsed) -> dict:
    key = p.metric if p.metric in ("vehicle_count", "energy_consumption", "pm25", "aqi") else "vehicle_count"
    _, _, label, unit, _ = _meta(key)
    df = _window(p)
    if p.areas:
        df = df[df.area_id.isin(p.areas)]
    h = df.groupby("hour")[key].mean()
    top = h.sort_values(ascending=False).head(3)
    where = ", ".join(AREAS_META[a]["name"] for a in p.areas) if p.areas else "the city"
    text = (f"Peak hours for {label} in {where}: " + ", ".join(f"**{int(k):02d}:00** ({v:,.1f} {unit})" for k, v in top.items())
            + f". Quietest hour: {int(h.idxmin()):02d}:00 ({h.min():,.1f}).")
    return {"text": text, "source": "Spark hourly profile",
            "chart": {"type": "bar", "x": "hour", "y": label, "data": [{"area": f"{int(k):02d}", "value": round(float(v), 1)} for k, v in h.items()]}}


def answer_alerts(p: Parsed) -> dict:
    sev = "critical" if "critical" in p.text else "warning" if "warning" in p.text else None
    res = alert_svc.list_alerts(status="open", severity=sev, area=",".join(p.areas) or None, limit=5)
    s = res["summary"]
    text = (f"There are **{res['total']}** open {sev or ''} alerts "
            f"(critical {s['critical']}, warning {s['warning']}, info {s['info']}). Most recent:\n- "
            + "\n- ".join(f"{a['timestamp']} · {a['area_name']} · {a['message']}" for a in res["items"]))
    return {"text": text, "source": "Alert engine (threshold rules over the latest 7 days + Spark anomaly detection)"}


def answer_anomalies(p: Parsed) -> dict:
    items = store.json("anomalies.json")
    if p.areas:
        items = [a for a in items if a["area_id"] in p.areas]
    ev = store.json("anomaly_evaluation.json")
    text = (f"The Spark anomaly detector found **{len(items)}** anomalies"
            f"{' in ' + ', '.join(AREAS_META[a]['name'] for a in p.areas) if p.areas else ''}. Evaluated against the "
            f"injected ground truth it achieves precision **{ev['precision']:.0%}** and recall **{ev['recall']:.0%}**. "
            f"Latest: " + "; ".join(f"{a['timestamp']} {a['area_name']} {a['metric']} = {a['observed']}" for a in items[:3]) + ".")
    return {"text": text, "source": "Spark anomaly detection (analytics/anomalies)"}


def answer_model_quality(p: Parsed) -> dict:
    doc = store.json("ml_metrics.json")["models"]
    if p.metric in MODEL_FOR:
        doc = [m for m in doc if m["name"] == MODEL_FOR[p.metric]]
    lines = []
    for m in doc:
        if m["kind"] == "regression":
            bb = min(m["baselines"].items(), key=lambda kv: kv[1]["mae"])
            lines.append(f"**{m['title']}** ({m['algorithm']}): MAE {m['metrics']['mae']} {m['unit']}, R² {m['metrics']['r2']}, "
                         f"MAPE {m['metrics']['mape_pct']}% — {m['improvement_vs_best_baseline_pct']}% lower error than the "
                         f"{bb[0].replace('_', ' ')} baseline (MAE {bb[1]['mae']}).")
        else:
            lines.append(f"**{m['title']}** ({m['algorithm']}): accuracy {m['metrics']['accuracy']:.1%}, weighted F1 "
                         f"{m['metrics']['f1_weighted']:.3f} vs persistence baseline {m['baselines']['persistence']['accuracy']:.1%}.")
    return {"text": "Evaluated on a chronological hold-out (20 Oct – 31 Dec 2025):\n- " + "\n- ".join(lines),
            "source": "ml_metrics.json written by the Spark MLlib training job"}


def answer_latest(p: Parsed) -> dict:
    df = store.integrated()
    t = df.event_time.max()
    cur = df[df.event_time == t]
    if p.areas:
        cur = cur[cur.area_id.isin(p.areas)]
    text = f"Latest readings ({t:%d %b %Y %H:%M}):\n- " + "\n- ".join(
        f"**{r.area_name}**: {r.vehicle_count} veh/h at {r.average_speed} km/h ({r.congestion_level}), AQI {r.aqi} "
        f"({r.air_quality}), {r.temperature} °C, {r.energy_consumption} MWh, score {r.risk_score}" for r in cur.itertuples())
    return {"text": text, "source": "Spark integrated dataset (latest hour)"}


HELP = {
    "kafka": "Apache Kafka is the event-streaming layer. Python producers publish every reading as a JSON message to one "
             "of four topics (traffic, pollution, weather, energy), keyed by area so each area's readings stay ordered in "
             "one partition. Spark Structured Streaming consumes the topics.",
    "spark": "Apache Spark processes the data: Structured Streaming reads Kafka in 10-second micro-batches and lands "
             "Parquet in HDFS; Spark SQL then cleans, de-duplicates, repairs missing values, joins the four domains and "
             "computes analytics; Spark MLlib trains the predictive models.",
    "hdfs": "HDFS (Hadoop Distributed File System) stores the raw, processed, integrated and analytics layers as "
            "Parquet files under /smartcity, partitioned by month.",
    "hive": "Apache Hive provides SQL over the Parquet files in HDFS via external tables (traffic, pollution, weather, "
            "energy, smart_city_integrated...). Queries run on HiveServer2 with the Tez engine.",
    "data": "The data is synthetic: 8,760 hourly records x 5 Lahore areas x 4 domains = 175,200 records for 2025, modelled "
            "on public patterns (winter smog, monsoon, rush hours) but NOT real measurements.",
}


def ask(question: str) -> dict:
    q = question.strip()
    if not q:
        return {"intent": "empty", "text": "Ask me about traffic, air quality, weather, energy, risk, predictions or alerts.",
                "suggestions": EXAMPLES[:5]}
    p = parse(q)
    t = p.text
    try:
        if re.search(r"\b(what is|explain|how does)\b.*\b(kafka|spark|hdfs|hadoop|hive)\b", t) or \
           re.search(r"\b(is the data real|synthetic|where does the data)\b", t):
            key = next((k for k in ("kafka", "spark", "hdfs", "hive") if k in t or (k == "hdfs" and "hadoop" in t)), "data")
            res, intent = {"text": HELP[key], "source": "Project documentation"}, "explain"
        elif re.search(r"\b(accura|perform|how good|error|r2|r²|mae|reliable)\w*", t) and "model" in t or \
                re.search(r"\bmodel(s)?\b.*\b(accura|perform)", t):
            res, intent = answer_model_quality(p), "model_quality"
        elif re.search(r"\b(predict\w*|forecast\w*|expected|will be|next hour|tomorrow|future)\b", t):
            res, intent = answer_prediction(p), "prediction"
        elif re.search(r"\b(correlat|relationship|affect|impact|effect|influence|related|depend)\w*", t):
            res, intent = answer_correlation(p, q), "correlation"
        elif re.search(r"\balert", t):
            res, intent = answer_alerts(p), "alerts"
        elif re.search(r"\banomal|unusual|spike|abnormal", t):
            res, intent = answer_anomalies(p), "anomalies"
        elif re.search(r"\b(trend|over time|last \w+ days|past|history|historical|show)\b", t) and not re.search(r"\bwhich\b", t):
            res, intent = answer_trend(p), "trend"
        elif re.search(r"\b(peak|rush|busiest hour|what time|which hour)\b", t):
            res, intent = answer_peak(p), "peak"
        elif len(p.areas) >= 2 or re.search(r"\b(compare|versus|vs)\b", t):
            if len(p.areas) < 2:
                p.areas = list(AREAS_META)
            res, intent = answer_compare(p), "compare"
        elif re.search(r"\b(which|where|what area|highest|lowest|most|least|worst|best|rank|top)\b", t):
            res, intent = answer_ranking(p), "ranking"
        elif re.search(r"\b(current|now|latest|right now|status)\b", t) or p.areas:
            res, intent = answer_latest(p), "latest"
        else:
            return {"intent": "unknown", "text": "I couldn't match that to an analysis I can run on the project data. "
                                                 "Try one of these questions:", "suggestions": EXAMPLES[:6]}
    except Exception as exc:  # noqa: BLE001 - never invent an answer
        return {"intent": "error", "text": f"I couldn't compute that from the available data ({exc}).",
                "suggestions": EXAMPLES[:4]}
    return {"intent": intent, "entities": {"areas": p.areas, "metric": p.metric, "days": p.days, "month": p.month},
            **res}
