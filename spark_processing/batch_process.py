"""
SmartCity IQ - Spark SQL batch processing (raw -> processed -> integrated -> analytics)
======================================================================================

Reads the raw Parquet that the streaming job landed in HDFS and produces the curated layers:

1. CLEAN (per domain)                         -> /smartcity/processed/<domain>
   - de-duplicate on (area_id, event_time), keeping the latest Kafka offset
   - repair missing / invalid numeric values by linear interpolation in time (per area)
   - re-derive categorical labels from repaired numbers
   - completeness check against the expected 8,760 hours per area
2. INTEGRATE                                   -> /smartcity/integrated/smart_city
   - inner join of the four domains on (area_id, event_time)
   - calendar features (hour, weekday, weekend, month, season)
   - project-defined City Condition (risk) score components
3. ANALYTICS (Spark SQL aggregations)         -> /smartcity/analytics/*
   - hourly profiles, daily and monthly trends, area comparison, correlations
4. SERVING EXPORT                              -> ./serving/*.json + integrated.parquet (read by FastAPI)
5. DATA QUALITY REPORT                         -> /smartcity/quality + ./serving/data_quality.json

Run:  spark-submit spark_processing/batch_process.py
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from common import (ANALYTICS, BASE, DOMAINS, INTEGRATED, NUMERIC_COLS, SERVING, processed_path, raw_path,
                    spark_session, write_json)

FREE_FLOW_SPEED = 62.0
EXPECTED_HOURS = 8760
def season_col():
    return F.expr("""CASE WHEN month(event_time) IN (12,1,2) THEN 'Winter'
                        WHEN month(event_time) IN (3,4)    THEN 'Spring'
                        WHEN month(event_time) IN (5,6)    THEN 'Summer'
                        WHEN month(event_time) IN (7,8,9)  THEN 'Monsoon'
                        ELSE 'Autumn' END""")


def aqi_category(col):
    return (F.when(col <= 50, "Good").when(col <= 100, "Moderate")
             .when(col <= 150, "Unhealthy for Sensitive Groups").when(col <= 200, "Unhealthy")
             .when(col <= 300, "Very Unhealthy").otherwise("Hazardous"))


def congestion_from_speed(col):
    return F.when(col >= 45, "Low").when(col >= 30, "Moderate").when(col >= 18, "High").otherwise("Severe")


def clean_domain(spark: SparkSession, domain: str) -> tuple[DataFrame, dict]:
    raw = spark.read.parquet(raw_path(domain))
    n_raw = raw.count()

    # 1. De-duplicate: the same (area, hour) may arrive more than once (re-sent / test messages)
    w_dup = Window.partitionBy("area_id", "event_time").orderBy(F.col("offset").desc())
    dedup = raw.withColumn("_rn", F.row_number().over(w_dup)).filter("_rn = 1").drop("_rn")
    n_dedup = dedup.count()

    # 2. Missing-value repair: linear interpolation between previous and next valid reading of the area
    cols = NUMERIC_COLS[domain]
    nulls_before = dedup.select([F.sum(F.col(c).isNull().cast("int")).alias(c) for c in cols]).first().asDict()
    w_prev = Window.partitionBy("area_id").orderBy("event_time").rowsBetween(Window.unboundedPreceding, -1)
    w_next = Window.partitionBy("area_id").orderBy("event_time").rowsBetween(1, Window.unboundedFollowing)
    df = dedup
    for c in cols:
        prev_v, next_v = F.last(c, ignorenulls=True).over(w_prev), F.first(c, ignorenulls=True).over(w_next)
        fill = F.coalesce((prev_v + next_v) / 2, prev_v, next_v)
        df = df.withColumn(c, F.coalesce(F.col(c), F.round(fill, 2)))
    if domain == "traffic":
        df = df.withColumn("vehicle_count", F.round("vehicle_count").cast("int")) \
               .withColumn("congestion_level", congestion_from_speed(F.col("average_speed")))
    if domain == "pollution":
        df = df.withColumn("aqi", F.col("aqi").cast("int")).withColumn("air_quality", aqi_category(F.col("aqi")))

    keep = ["area_id", "area_name", "event_time"] + [c for c in df.columns if c in
            {"vehicle_count", "average_speed", "congestion_level", "pm25", "pm10", "no2", "aqi", "air_quality",
             "temperature", "humidity", "wind_speed", "rainfall", "energy_consumption", "demand_level"}]
    clean = df.select(*keep).withColumn("month", F.date_format("event_time", "yyyy-MM"))
    clean.repartition("month").write.mode("overwrite").partitionBy("month").parquet(processed_path(domain))
    clean = spark.read.parquet(processed_path(domain))

    nulls_after = clean.select([F.sum(F.col(c).isNull().cast("int")).alias(c) for c in cols]).first().asDict()
    per_area = {r["area_id"]: r["n"] for r in clean.groupBy("area_id").agg(F.count("*").alias("n")).collect()}
    report = {
        "domain": domain, "raw_records": n_raw, "duplicates_removed": n_raw - n_dedup,
        "clean_records": clean.count(), "missing_values_before": nulls_before,
        "missing_values_repaired": {c: nulls_before[c] - (nulls_after[c] or 0) for c in cols},
        "missing_values_after": nulls_after,
        "completeness_pct": round(100 * sum(per_area.values()) / (EXPECTED_HOURS * max(len(per_area), 1)), 3),
        "records_per_area": per_area,
    }
    return clean, report


def integrate(spark: SparkSession, frames: dict[str, DataFrame]) -> DataFrame:
    k = ["area_id", "event_time"]
    t = frames["traffic"].drop("month")
    p = frames["pollution"].drop("month", "area_name")
    w = frames["weather"].drop("month", "area_name")
    e = frames["energy"].drop("month", "area_name")
    j = t.join(p, k, "inner").join(w, k, "inner").join(e, k, "inner")

    # Area-specific 95th percentile of energy, used to normalise the energy component of the score
    p95 = j.groupBy("area_id").agg(F.expr("percentile_approx(energy_consumption, 0.95)").alias("energy_p95"))
    j = j.join(F.broadcast(p95), "area_id")

    j = (j.withColumn("date", F.to_date("event_time"))
          .withColumn("hour", F.hour("event_time"))
          .withColumn("day_of_week", ((F.dayofweek("event_time") + 5) % 7) + 1)  # 1=Mon ... 7=Sun
          .withColumn("day_name", F.date_format("event_time", "EEEE"))
          .withColumn("is_weekend", F.dayofweek("event_time").isin(1, 7).cast("int"))
          .withColumn("month_num", F.month("event_time"))
          .withColumn("season", season_col())
          # City Condition score components, each scaled 0-100 (project-defined, NOT an official index)
          .withColumn("traffic_score", F.round(F.least(F.lit(100.0), F.greatest(F.lit(0.0),
                      (FREE_FLOW_SPEED - F.col("average_speed")) / (FREE_FLOW_SPEED - 10) * 100)), 1))
          .withColumn("pollution_score", F.round(F.least(F.lit(100.0), F.col("aqi") / 300 * 100), 1))
          .withColumn("energy_score", F.round(F.least(F.lit(100.0), F.col("energy_consumption") / F.col("energy_p95") * 100), 1))
          .withColumn("risk_score", F.round(0.35 * F.col("traffic_score") + 0.40 * F.col("pollution_score")
                                           + 0.25 * F.col("energy_score"), 1))
          .withColumn("risk_level", F.when(F.col("risk_score") >= 70, "Critical").when(F.col("risk_score") >= 50, "High")
                                     .when(F.col("risk_score") >= 30, "Moderate").otherwise("Low"))
          .withColumn("month", F.date_format("event_time", "yyyy-MM"))
          .drop("energy_p95"))
    j.repartition("month").write.mode("overwrite").partitionBy("month").parquet(INTEGRATED)
    return spark.read.parquet(INTEGRATED)


def save(df: DataFrame, name: str, export: bool = True) -> list[dict]:
    """Writes an analytics table to HDFS and (optionally) a JSON copy for the API."""
    df.coalesce(1).write.mode("overwrite").parquet(f"{ANALYTICS}/{name}")
    rows = [r.asDict() for r in df.collect()] if export else []
    if export:
        write_json(f"analytics_{name}.json", rows)
    return rows


def analytics(spark: SparkSession, j: DataFrame) -> dict:
    j.createOrReplaceTempView("smart_city")
    out = {}
    out["hourly"] = save(spark.sql("""
        SELECT area_id, area_name, hour,
               ROUND(AVG(vehicle_count),1) AS avg_vehicles, ROUND(AVG(average_speed),1) AS avg_speed,
               ROUND(AVG(pm25),1) AS avg_pm25, ROUND(AVG(no2),1) AS avg_no2, ROUND(AVG(aqi),0) AS avg_aqi,
               ROUND(AVG(temperature),1) AS avg_temperature, ROUND(AVG(energy_consumption),2) AS avg_energy,
               ROUND(AVG(risk_score),1) AS avg_risk
        FROM smart_city GROUP BY area_id, area_name, hour ORDER BY area_id, hour"""), "hourly")
    out["daily"] = save(spark.sql("""
        SELECT area_id, area_name, CAST(date AS STRING) AS date,
               SUM(vehicle_count) AS total_vehicles, ROUND(AVG(average_speed),1) AS avg_speed,
               ROUND(AVG(pm25),1) AS avg_pm25, ROUND(MAX(pm25),1) AS max_pm25, ROUND(AVG(pm10),1) AS avg_pm10,
               ROUND(AVG(no2),1) AS avg_no2, ROUND(AVG(aqi),0) AS avg_aqi, MAX(aqi) AS max_aqi,
               ROUND(AVG(temperature),1) AS avg_temperature, ROUND(MAX(temperature),1) AS max_temperature,
               ROUND(MIN(temperature),1) AS min_temperature, ROUND(AVG(humidity),1) AS avg_humidity,
               ROUND(AVG(wind_speed),1) AS avg_wind, ROUND(SUM(rainfall),1) AS total_rainfall,
               ROUND(SUM(energy_consumption),1) AS total_energy, ROUND(MAX(energy_consumption),2) AS peak_energy,
               ROUND(AVG(risk_score),1) AS avg_risk,
               SUM(CASE WHEN congestion_level IN ('High','Severe') THEN 1 ELSE 0 END) AS congested_hours
        FROM smart_city GROUP BY area_id, area_name, date ORDER BY date, area_id"""), "daily")
    out["monthly"] = save(spark.sql("""
        SELECT area_id, area_name, month, month_num,
               ROUND(AVG(vehicle_count),1) AS avg_vehicles, ROUND(AVG(average_speed),1) AS avg_speed,
               ROUND(AVG(pm25),1) AS avg_pm25, ROUND(AVG(pm10),1) AS avg_pm10, ROUND(AVG(no2),1) AS avg_no2,
               ROUND(AVG(aqi),0) AS avg_aqi, ROUND(AVG(temperature),1) AS avg_temperature,
               ROUND(AVG(humidity),1) AS avg_humidity, ROUND(SUM(rainfall),1) AS total_rainfall,
               ROUND(SUM(energy_consumption),1) AS total_energy, ROUND(AVG(risk_score),1) AS avg_risk
        FROM smart_city GROUP BY area_id, area_name, month, month_num ORDER BY month, area_id"""), "monthly")
    out["weekday"] = save(spark.sql("""
        SELECT area_id, day_of_week, day_name, ROUND(AVG(vehicle_count),1) AS avg_vehicles,
               ROUND(AVG(average_speed),1) AS avg_speed, ROUND(AVG(energy_consumption),2) AS avg_energy,
               ROUND(AVG(pm25),1) AS avg_pm25
        FROM smart_city GROUP BY area_id, day_of_week, day_name ORDER BY area_id, day_of_week"""), "weekday")
    out["area_comparison"] = save(spark.sql("""
        WITH peak AS (
          SELECT area_id, hour, ROW_NUMBER() OVER (PARTITION BY area_id ORDER BY AVG(vehicle_count) DESC) AS rn
          FROM smart_city GROUP BY area_id, hour)
        SELECT s.area_id, s.area_name,
               ROUND(AVG(vehicle_count),1) AS avg_vehicles, MAX(vehicle_count) AS max_vehicles,
               ROUND(AVG(average_speed),1) AS avg_speed,
               ROUND(100*AVG(CASE WHEN congestion_level IN ('High','Severe') THEN 1 ELSE 0 END),2) AS pct_congested_hours,
               ROUND(AVG(pm25),1) AS avg_pm25, ROUND(MAX(pm25),1) AS max_pm25, ROUND(AVG(no2),1) AS avg_no2,
               ROUND(AVG(aqi),0) AS avg_aqi,
               ROUND(100*AVG(CASE WHEN aqi > 150 THEN 1 ELSE 0 END),2) AS pct_unhealthy_hours,
               ROUND(AVG(temperature),1) AS avg_temperature, ROUND(MAX(temperature),1) AS max_temperature,
               ROUND(SUM(rainfall),1) AS total_rainfall,
               ROUND(SUM(energy_consumption),1) AS total_energy, ROUND(MAX(energy_consumption),2) AS peak_energy,
               ROUND(AVG(risk_score),1) AS avg_risk, MAX(p.hour) AS peak_traffic_hour
        FROM smart_city s JOIN peak p ON s.area_id = p.area_id AND p.rn = 1
        GROUP BY s.area_id, s.area_name ORDER BY s.area_id"""), "area_comparison")

    # Correlations: raw Pearson r, plus a "controlled" r that removes the shared time-of-day/season pattern
    pairs = [("vehicle_count", "pm25"), ("vehicle_count", "no2"), ("temperature", "energy_consumption"),
             ("rainfall", "average_speed"), ("wind_speed", "pm25"), ("humidity", "pm25"),
             ("vehicle_count", "average_speed"), ("temperature", "pm25"), ("vehicle_count", "energy_consumption")]
    w = Window.partitionBy("area_id", "month_num", "hour")
    resid = j
    for c in {c for p in pairs for c in p}:
        resid = resid.withColumn(f"{c}__r", F.col(c) - F.avg(c).over(w))
    resid = resid.cache()
    corr_rows = []
    for a, b in pairs:
        r_all = j.stat.corr(a, b)
        r_ctrl = resid.stat.corr(f"{a}__r", f"{b}__r")
        by_season = {r["season"]: round(r["r"], 3) for r in
                     j.groupBy("season").agg(F.corr(a, b).alias("r")).collect()}
        corr_rows.append({"x": a, "y": b, "pearson_r": round(r_all, 3), "controlled_r": round(r_ctrl, 3),
                          "by_season": by_season})
    resid.unpersist()
    write_json("analytics_correlations.json", corr_rows)
    spark.createDataFrame([(r["x"], r["y"], r["pearson_r"], r["controlled_r"]) for r in corr_rows],
                          "x string, y string, pearson_r double, controlled_r double") \
        .coalesce(1).write.mode("overwrite").parquet(f"{ANALYTICS}/correlations")
    out["correlations"] = corr_rows

    # Scatter samples for the cross-domain charts (every 20th hour keeps the browser fast)
    sample = j.filter(F.col("hour") % 1 == 0).withColumn("_r", F.monotonically_increasing_id() % 20).filter("_r = 0")
    write_json("analytics_scatter_sample.json", [r.asDict() for r in sample.select(
        "area_id", "area_name", F.date_format("event_time", "yyyy-MM-dd HH:mm").alias("ts"), "season", "hour",
        "vehicle_count", "average_speed", "pm25", "no2", "temperature", "humidity", "wind_speed", "rainfall",
        "energy_consumption", "risk_score").collect()])
    return out


def main() -> None:
    t0 = time.time()
    spark = spark_session("SmartCityIQ-BatchProcessing", cores=2, memory="1500m", shuffle_partitions=8)
    frames, reports = {}, []
    for d in DOMAINS:
        frames[d], rep = clean_domain(spark, d)
        reports.append(rep)
        print(f"[clean] {d:<10} raw={rep['raw_records']:,} dup_removed={rep['duplicates_removed']} "
              f"repaired={sum(rep['missing_values_repaired'].values())} completeness={rep['completeness_pct']}%", flush=True)

    j = integrate(spark, frames)
    n_int = j.count()
    print(f"[integrate] {n_int:,} joined rows -> {INTEGRATED}", flush=True)

    out = analytics(spark, j)
    print(f"[analytics] hourly={len(out['hourly'])} daily={len(out['daily'])} monthly={len(out['monthly'])} "
          f"areas={len(out['area_comparison'])} correlations={len(out['correlations'])}", flush=True)

    # Serving copy of the integrated dataset (single Parquet file, ~2 MB) for API filtering and reports
    j.drop("month").orderBy("event_time", "area_id").toPandas().to_parquet(SERVING / "integrated.parquet", index=False)

    try:
        q_df = spark.read.parquet(f"{BASE}/raw/_quarantine")
        quarantined = q_df.count()
    except Exception:
        quarantined = 0
    quality = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "domains": reports, "integrated_records": n_int, "quarantined_messages": quarantined,
               "expected_records_per_domain": EXPECTED_HOURS * 5, "runtime_seconds": round(time.time() - t0, 1)}
    write_json("data_quality.json", quality)
    spark.createDataFrame([(r["domain"], r["raw_records"], r["duplicates_removed"], r["clean_records"],
                            sum(r["missing_values_repaired"].values()), r["completeness_pct"]) for r in reports],
                          "domain string, raw_records long, duplicates_removed long, clean_records long, "
                          "missing_repaired long, completeness_pct double") \
        .coalesce(1).write.mode("overwrite").parquet(f"{BASE}/quality/report")
    print(f"[done] batch processing finished in {quality['runtime_seconds']}s", flush=True)
    spark.stop()


if __name__ == "__main__":
    main()
