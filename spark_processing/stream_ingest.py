"""
SmartCity IQ - Spark Structured Streaming ingestion (Kafka -> HDFS)
===================================================================

Continuously consumes the four Kafka topics and lands every message in HDFS:

    Kafka topic           parse (explicit schema)        HDFS (Parquet)
    traffic_topic   --+                              +-> /smartcity/raw/traffic/month=..
    pollution_topic --+--> from_json + validation ---+-> /smartcity/raw/pollution/month=..
    weather_topic   --+                              +-> /smartcity/raw/weather/month=..
    energy_topic    --+                              +-> /smartcity/raw/energy/month=..
                                                     +-> /smartcity/raw/_quarantine  (malformed)

* Messages that are not valid JSON, or lack area_id / a parseable timestamp, are
  quarantined instead of crashing the job.
* Kafka partition and offset are kept with each record for lineage and de-duplication.
* Progress is checkpointed in HDFS, so a restart resumes exactly where it stopped.
* Each micro-batch publishes metrics (records, errors, latency, latest readings) that the
  dashboard's Data Pipeline page and live view display.

Run (inside the Spark master container):
    spark-submit spark_processing/stream_ingest.py [--trigger 10] [--once]
"""
from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone

from pyspark.sql import DataFrame
from pyspark.sql import functions as F

from common import (CHECKPOINT, DOMAINS, KAFKA_BOOTSTRAP, NUMERIC_COLS, QUARANTINE, SCHEMAS, SERVING,
                    TOPIC_TO_DOMAIN, VALID_RANGES, raw_path, spark_session, write_json)

METRICS_FILE = "stream_metrics.json"


def load_metrics() -> dict:
    import json
    p = SERVING / METRICS_FILE
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            pass
    return {"total_processed": 0, "total_quarantined": 0, "total_invalid_values": 0,
            "per_domain": {d: 0 for d in DOMAINS}, "batches": [], "latest": {}}


def parse_domain(batch: DataFrame, domain: str) -> tuple[DataFrame, DataFrame]:
    """Returns (valid_records, malformed_records) for one domain."""
    topic = f"{domain}_topic"
    rows = batch.filter(F.col("topic") == topic)
    parsed = rows.withColumn("data", F.from_json(F.col("json"), SCHEMAS[domain], {"mode": "PERMISSIVE"}))
    event_ts = F.to_timestamp(F.col("data.timestamp"), "yyyy-MM-dd HH:mm:ss")
    ok_cond = F.col("data").isNotNull() & F.col("data.area_id").isNotNull() & event_ts.isNotNull()

    bad = parsed.filter(~ok_cond).select(
        F.lit(domain).alias("domain"), "topic", "partition", "offset", F.col("json").alias("payload"),
        F.lit("unparseable JSON or missing area_id/timestamp").alias("reason"), F.current_timestamp().alias("quarantined_at"))

    good = parsed.filter(ok_cond).select("data.*", "partition", "offset", "kafka_ts")
    good = good.withColumn("event_time", F.to_timestamp("timestamp", "yyyy-MM-dd HH:mm:ss"))
    # Range validation: out-of-range numbers are counted FIRST, then set to null
    # (they are repaired later by interpolation in the batch cleaning job)
    def out_of_range(c):
        lo, hi = VALID_RANGES[c]
        return F.col(c).isNotNull() & ((F.col(c) < lo) | (F.col(c) > hi))

    invalid = F.lit(0)
    for c in NUMERIC_COLS[domain]:
        invalid = invalid + F.when(out_of_range(c), 1).otherwise(0)
    good = good.withColumn("invalid_values", invalid)
    for c in NUMERIC_COLS[domain]:
        good = good.withColumn(c, F.when(out_of_range(c), None).otherwise(F.col(c)))
    good = (good.withColumn("spark_processed_at", F.current_timestamp())
                .withColumn("month", F.date_format("event_time", "yyyy-MM")))
    return good, bad


def process_batch(batch: DataFrame, batch_id: int) -> None:
    t0 = time.time()
    batch = batch.persist()
    total_in = batch.count()
    metrics = load_metrics()
    if total_in == 0:
        batch.unpersist()
        return

    batch_info = {"batch_id": batch_id, "input_rows": total_in, "per_domain": {}, "quarantined": 0,
                  "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    for domain in DOMAINS:
        good, bad = parse_domain(batch, domain)
        good = good.persist()
        n_good = good.count()
        if n_good:
            # coalesce(1): one file per domain per month per micro-batch avoids the small-files problem
            good.coalesce(1).write.mode("append").partitionBy("month").parquet(raw_path(domain))
            inv = good.agg(F.sum("invalid_values")).first()[0] or 0
            metrics["total_invalid_values"] += int(inv)
            latest = (good.orderBy(F.col("event_time").desc()).dropDuplicates(["area_id"])
                          .drop("partition", "offset", "kafka_ts", "month", "spark_processed_at", "event_time")
                          .toPandas().to_dict(orient="records"))
            merged = dict(metrics["latest"].get(domain, {}))
            merged.update({r["area_id"]: r for r in latest})
            metrics["latest"][domain] = merged
        n_bad = bad.count()
        if n_bad:
            bad.write.mode("append").parquet(QUARANTINE)
        good.unpersist()
        batch_info["per_domain"][domain] = n_good
        batch_info["quarantined"] += n_bad
        metrics["per_domain"][domain] = metrics["per_domain"].get(domain, 0) + n_good
        metrics["total_processed"] += n_good
        metrics["total_quarantined"] += n_bad

    offsets = batch.groupBy("topic", "partition").agg(F.max("offset").alias("max_offset")).collect()
    event_range = batch.agg(F.min("kafka_ts"), F.max("kafka_ts")).first()
    batch.unpersist()

    batch_info["duration_seconds"] = round(time.time() - t0, 2)
    batch_info["rows_per_second"] = round(total_in / max(batch_info["duration_seconds"], 1e-3), 1)
    batch_info["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    metrics["batches"] = (metrics["batches"] + [batch_info])[-50:]
    metrics["last_batch"] = batch_info
    metrics["committed_offsets"] = {f"{r['topic']}:{r['partition']}": r["max_offset"] for r in offsets}
    metrics["last_kafka_timestamp"] = str(event_range[1])
    metrics["status"] = "RUNNING"
    write_json(METRICS_FILE, metrics)
    print(f"[batch {batch_id}] in={total_in} good={batch_info['per_domain']} "
          f"quarantined={batch_info['quarantined']} {batch_info['duration_seconds']}s", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trigger", type=int, default=10, help="micro-batch interval in seconds")
    ap.add_argument("--once", action="store_true", help="process everything available, then stop")
    ap.add_argument("--max-offsets", type=int, default=60000, help="max Kafka records per micro-batch")
    args = ap.parse_args()

    spark = spark_session("SmartCityIQ-KafkaIngest", cores=2, memory="1g", shuffle_partitions=4)
    stream = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", KAFKA_BOOTSTRAP)
        .option("subscribe", ",".join(TOPIC_TO_DOMAIN))
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "false")
        .option("maxOffsetsPerTrigger", args.max_offsets)
        .load()
        .select("topic", "partition", "offset", F.col("timestamp").alias("kafka_ts"),
                F.col("value").cast("string").alias("json"))
    )
    writer = stream.writeStream.foreachBatch(process_batch).option("checkpointLocation", CHECKPOINT) \
        .queryName("smartcity_kafka_ingest")
    writer = writer.trigger(availableNow=True) if args.once else writer.trigger(processingTime=f"{args.trigger} seconds")
    query = writer.start()
    m = load_metrics()
    m["status"] = "RUNNING"
    m["query_id"] = str(query.id)
    m["started_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_json(METRICS_FILE, m)
    print(f"Streaming query started: id={query.id} trigger={'availableNow' if args.once else str(args.trigger) + 's'}",
          flush=True)
    try:
        query.awaitTermination()
    finally:
        m = load_metrics()
        m["status"] = "STOPPED"
        write_json(METRICS_FILE, m)


if __name__ == "__main__":
    main()
