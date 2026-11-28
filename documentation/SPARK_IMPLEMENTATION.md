# Apache Spark Implementation

**Version:** Spark 3.5.3 (Scala 2.12, Java 17, Python 3.8), image `smartcity-spark:3.5.3` built from
`spark_processing/Dockerfile` with the Kafka connector JARs (`spark-sql-kafka-0-10`, `kafka-clients`,
`commons-pool2`) baked in. **Cluster:** standalone master (`spark://spark-master:7077`) + 1 worker (4 cores, 3 GB).

## 1. Structured Streaming: `spark_processing/stream_ingest.py`

```
readStream.format("kafka").subscribe("traffic_topic,pollution_topic,weather_topic,energy_topic")
   └─ foreachBatch(process_batch) every 10 s, checkpoint hdfs:///smartcity/checkpoints/kafka_ingest
        for each domain:
          from_json(value, explicit schema, PERMISSIVE)
          ├─ invalid (unparseable / no area_id / bad timestamp) → /smartcity/raw/_quarantine
          └─ valid → count out-of-range values → null them → add event_time, lineage, month
                    → coalesce(1).write.partitionBy("month").parquet(/smartcity/raw/<domain>)
          publish metrics (records, quarantined, latency, latest reading per area) → serving/stream_metrics.json
```

| Feature | Implementation |
|---|---|
| Explicit schemas | `common.SCHEMAS` (StructType per domain) |
| Malformed messages | quarantined, pipeline keeps running (tested with `--inject-bad`) |
| Validation | `VALID_RANGES`; invalid values counted and set to null |
| Fault tolerance | HDFS checkpoint: restart resumes from committed offsets |
| Back-pressure | `maxOffsetsPerTrigger=60000` |
| Trigger | `processingTime=10 s` (service) or `availableNow` (`--once`, used by the pipeline script) |
| Observability | per-batch metrics shown on the Data Pipeline page |

Measured: all 175,200 messages ingested in 3 micro-batches (~60 s); a 12-hour playback (240 messages) is processed live.

## 2. Spark SQL batch: `spark_processing/batch_process.py`

| Step | Technique | Result |
|---|---|---|
| De-duplication | `row_number()` over (area_id, event_time) ordered by Kafka offset desc | test re-sends removed |
| Missing-value repair | `last/first(ignorenulls)` windows → mean of previous and next value | 197/197 repaired |
| Label re-derivation | congestion from speed, AQI category from AQI | consistent labels |
| Completeness | records per area vs 8,760 expected | 100 % |
| Integration | inner join of 4 domains on (area_id, event_time) | 43,800 rows |
| Features | calendar, season, score components (broadcast join of per-area p95) | |
| Analytics | Spark SQL: hourly, daily, monthly, weekday, area comparison | `/smartcity/analytics/*` |
| Correlations | `stat.corr` raw + residual after removing area × month × hour means | `analytics_correlations.json` |
| Data quality report | per-domain counts → HDFS `/smartcity/quality` + `serving/data_quality.json` | |

Writes use `mode("overwrite")`, so the job is idempotent and can be re-run safely.

## 3. MLlib and anomaly detection

See [MACHINE_LEARNING_METHODOLOGY.md](MACHINE_LEARNING_METHODOLOGY.md) (`machine_learning/train_models.py`,
`machine_learning/anomaly_detection.py`). They read the integrated table from HDFS, use window functions for features,
and save models to HDFS `/smartcity/ml/models/<name>` and `./models/<name>`.

## Running

```bash
scripts/run_pipeline.sh                    # everything
docker exec -w /opt/smartcity/spark_processing smartcity-spark-master \
  /opt/spark/bin/spark-submit --master spark://spark-master:7077 batch_process.py
scripts/start_streaming.sh / stop_streaming.sh   # continuous streaming service
```
UIs: master http://localhost:8080, running application http://localhost:4040 (batch) / 4050 (streaming service).

## Tests

`tests/spark_transform_check.py` (run with spark-submit) checks parsing, quarantine, range validation,
invalid-value counting, de-duplication and interpolation on hand-made DataFrames. It caught a real bug:
invalid values were counted *after* being nulled, so the count was always 0. The bug is now fixed.
