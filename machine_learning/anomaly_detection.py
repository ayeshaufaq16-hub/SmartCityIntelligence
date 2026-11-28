"""
SmartCity IQ - Anomaly detection (Spark)
========================================

Statistical, explainable anomaly detection on the integrated dataset.

For each metric (vehicle_count, pm25, energy_consumption) and each reading x(t) of an area:

  z_hist  = (x - mean_7d) / std_7d
            mean/std of the SAME area at the SAME hour of day over the previous 7 days
            -> "is this unusual for this place at this time of day?"
  z_local = (x - (x(t-1) + x(t+1)) / 2) / sd_step
            sd_step = standard deviation of hour-to-hour changes for that area
            -> "is this a sudden isolated spike rather than a gradual trend?"

  score = min(z_hist, z_local)   (both conditions must hold, which suppresses false alarms from
                                   gradual seasonal shifts such as the onset of the smog season)

  severity: score >= 6 critical | >= 4.5 warning | >= 3.5 info

Weather: an hour-to-hour temperature change above 6 C, or rainfall above 25 mm/h, is reported.

Because the dataset generator injected known anomalies (datasets/injected_anomalies_ground_truth.csv),
the detector's precision and recall can be measured honestly.

Run:  spark-submit machine_learning/anomaly_detection.py
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone

sys.path.insert(0, "/opt/smartcity/spark_processing")

from pyspark.sql import Window
from pyspark.sql import functions as F

from common import ANALYTICS, INTEGRATED, spark_session, write_json

METRICS = {"vehicle_count": ("traffic", "vehicles/h"), "pm25": ("pollution", "ug/m3"),
           "energy_consumption": ("energy", "MWh")}
THRESH = 3.5


def main() -> None:
    spark = spark_session("SmartCityIQ-AnomalyDetection", cores=2, memory="1500m", shuffle_partitions=8)
    df = spark.read.parquet(INTEGRATED).select("area_id", "area_name", "event_time", "hour", *METRICS,
                                                "temperature", "rainfall").cache()
    w_hour = Window.partitionBy("area_id", "hour").orderBy("event_time").rowsBetween(-7, -1)
    w_seq = Window.partitionBy("area_id").orderBy("event_time")

    parts = []
    for m, (category, unit) in METRICS.items():
        d = (df.withColumn("mean7", F.avg(m).over(w_hour)).withColumn("std7", F.stddev(m).over(w_hour))
               .withColumn("prev", F.lag(m).over(w_seq)).withColumn("next", F.lead(m).over(w_seq))
               .withColumn("step", F.col(m) - F.col("prev")))
        sd_step = d.groupBy("area_id").agg(F.stddev("step").alias("sd_step"))
        d = d.join(F.broadcast(sd_step), "area_id")
        d = (d.withColumn("z_hist", (F.col(m) - F.col("mean7")) / F.greatest(F.col("std7"), F.lit(1e-6)))
              .withColumn("z_local", (F.col(m) - (F.col("prev") + F.col("next")) / 2) / F.col("sd_step"))
              .withColumn("score", F.least("z_hist", "z_local"))
              .filter(F.col("score") >= THRESH))
        parts.append(d.select(
            "area_id", "area_name", "event_time", F.lit(category).alias("category"), F.lit(m).alias("metric"),
            F.round(F.col(m).cast("double"), 2).alias("observed"), F.round("mean7", 2).alias("expected"),
            F.round("std7", 2).alias("expected_std"), F.round("score", 2).alias("score"), F.lit(unit).alias("unit")))

    # Weather: abrupt temperature swings and extreme rainfall
    wx = df.withColumn("dtemp", F.col("temperature") - F.lag("temperature").over(w_seq))
    parts.append(wx.filter(F.abs("dtemp") > 6).select(
        "area_id", "area_name", "event_time", F.lit("weather").alias("category"), F.lit("temperature").alias("metric"),
        F.col("temperature").alias("observed"), F.round(F.col("temperature") - F.col("dtemp"), 1).alias("expected"),
        F.lit(None).cast("double").alias("expected_std"), F.round(F.abs("dtemp") / 1.5, 2).alias("score"),
        F.lit("C").alias("unit")))
    parts.append(df.filter(F.col("rainfall") > 25).select(
        "area_id", "area_name", "event_time", F.lit("weather").alias("category"), F.lit("rainfall").alias("metric"),
        F.col("rainfall").alias("observed"), F.lit(0.0).alias("expected"), F.lit(None).cast("double").alias("expected_std"),
        F.round(F.col("rainfall") / 7, 2).alias("score"), F.lit("mm/h").alias("unit")))

    anomalies = parts[0]
    for p in parts[1:]:
        anomalies = anomalies.unionByName(p)
    anomalies = anomalies.withColumn("severity", F.when(F.col("score") >= 6, "critical")
                                     .when(F.col("score") >= 4.5, "warning").otherwise("info"))
    anomalies = anomalies.orderBy(F.col("event_time").desc()).cache()
    anomalies.coalesce(1).write.mode("overwrite").parquet(f"{ANALYTICS}/anomalies")

    rows = []
    labels = {"vehicle_count": "Vehicle count", "pm25": "PM2.5", "energy_consumption": "Energy consumption",
              "temperature": "Temperature", "rainfall": "Rainfall"}
    for r in anomalies.collect():
        d = r.asDict()
        ts = d["event_time"]
        d["timestamp"] = ts.strftime("%Y-%m-%d %H:%M")
        del d["event_time"]
        name = labels[d["metric"]]
        if d["metric"] in METRICS and d["expected"]:
            ratio = d["observed"] / d["expected"] if d["expected"] else 0
            d["explanation"] = (f"{name} of {d['observed']:,.1f} {d['unit']} at {ts:%H:%M} in {d['area_name']} is "
                                f"{ratio:.1f}x the 7-day average for this hour (expected ~{d['expected']:,.1f} "
                                f"+/- {d['expected_std'] or 0:,.1f}) and is an isolated spike versus the adjacent hours.")
        elif d["metric"] == "temperature":
            d["explanation"] = (f"Temperature changed from {d['expected']} C to {d['observed']} C within one hour "
                                f"in {d['area_name']} (more than 6 C).")
        else:
            d["explanation"] = f"Extreme rainfall of {d['observed']} mm/h recorded in {d['area_name']} (> 25 mm/h)."
        d["id"] = f"{d['area_id']}-{d['metric']}-{ts:%Y%m%d%H}"
        rows.append(d)
    write_json("anomalies.json", rows)

    # Evaluation against the injected ground truth
    # Ground truth is a small local file read on the driver (executors do not mount ./datasets)
    import pandas as pd
    gt = pd.read_csv("/opt/smartcity/datasets/injected_anomalies_ground_truth.csv")[["area_id", "timestamp", "metric"]]
    truth = spark.createDataFrame(gt).withColumn("event_time", F.to_timestamp("timestamp")) \
        .select("area_id", "event_time", "metric").distinct()
    det = anomalies.filter(F.col("metric").isin(*METRICS)).select("area_id", "event_time", "metric").distinct()
    tp = det.join(truth, ["area_id", "event_time", "metric"]).count()
    n_det, n_truth = det.count(), truth.count()
    precision = tp / n_det if n_det else 0.0
    recall = tp / n_truth if n_truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    per_metric = {}
    for m in METRICS:
        t_m = truth.filter(F.col("metric") == m)
        per_metric[m] = {"injected": t_m.count(),
                         "detected": det.filter(F.col("metric") == m).join(t_m, ["area_id", "event_time", "metric"]).count()}
    evaluation = {"method": "hour-of-day 7-day z-score combined with local spike z-score (score = min of both)",
                  "threshold": THRESH, "injected_anomalies": n_truth, "flagged_spikes": n_det, "true_positives": tp,
                  "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3),
                  "per_metric": per_metric, "total_anomalies_including_weather": len(rows),
                  "by_severity": {s: sum(1 for r in rows if r["severity"] == s) for s in ("critical", "warning", "info")},
                  "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    write_json("anomaly_evaluation.json", evaluation)
    print(f"[anomalies] flagged={n_det} injected={n_truth} TP={tp} precision={precision:.3f} recall={recall:.3f} "
          f"f1={f1:.3f} | total incl. weather={len(rows)} {evaluation['by_severity']}", flush=True)
    spark.stop()


if __name__ == "__main__":
    main()
