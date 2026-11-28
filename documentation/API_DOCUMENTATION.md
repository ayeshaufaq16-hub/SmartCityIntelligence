# API Documentation

FastAPI application `backend/app/main.py`. Base URL `http://localhost:8000/api` (through the dashboard: `http://localhost:3000/api`).
Interactive OpenAPI docs: **http://localhost:8000/docs** · schema: `/openapi.json`.

Common query parameters: `area` (A01–A05, comma-separated, or `all`), `start` / `end` (`YYYY-MM-DD` or
`YYYY-MM-DD HH:MM`; a bare end date includes the whole day). Errors return `{"detail": "..."}` with
422 (validation), 404 (no data / unknown resource), 503 (pipeline outputs missing) or 502 (Hive failure).

## System

| Method | Path | Description |
|---|---|---|
| GET | `/health` | API liveness + presence of Spark serving files |
| GET | `/meta` | Areas, date range, record counts, metric catalogue, synthetic disclaimer |

## Analytics

| Method | Path | Description |
|---|---|---|
| GET | `/overview` | KPIs (period averages, latest hour, % change vs previous period), trend, area snapshot, weather now, recent alerts |
| GET | `/areas` | Per-area summary for the period |
| GET | `/areas/{area_id}` | Area profile: latest readings, score components, hourly profile, trend, recent anomalies |
| GET | `/timeseries?metrics=pm25,vehicle_count&granularity=auto\|hour\|day\|week\|month&by_area=` | Aggregated time series |
| GET | `/domain/{traffic\|pollution\|weather\|energy}` | Domain page data: stats, trends, hourly/weekday/monthly profiles, distributions, heatmap, cross-domain bands |
| GET | `/correlations` | Spark correlation results (raw, controlled, by season) |
| GET | `/scatter?x=&y=&area=&season=` | Sampled points + Pearson r + trend line |
| GET | `/risk?w_traffic=&w_pollution=&w_energy=` | City Condition score recomputed with custom weights (normalised) |

## Intelligence

| Method | Path | Description |
|---|---|---|
| GET | `/ml/models` | All models: algorithm, features, hyperparameters, train/test sizes and periods, metrics, baselines, importance |
| GET | `/ml/models/{name}` | One model incl. confusion matrix (classifier) |
| GET | `/ml/models/{name}/predictions?area=&start=&end=&limit=` | Actual vs predicted vs baselines on the test period |
| GET | `/ml/forecast?area=` | Next-hour forecasts from every model (+ AQI risk for PM2.5) |
| GET | `/anomalies?category=&severity=&area=&limit=&offset=` | Detected anomalies with explanations |
| GET | `/anomalies/evaluation` | Precision / recall / F1 vs injected ground truth |
| GET | `/alerts?status=open\|resolved\|all&severity=&category=&area=&source=&limit=&offset=` | Threshold-episode + anomaly alerts, summary counts |
| POST | `/alerts/{id}/resolve` body `{"resolved": true, "note": "..."}` | Resolve / re-open |
| GET / PUT | `/alerts/thresholds` | Read / update alert thresholds (validated ranges) |

## Pipeline

| Method | Path | Description |
|---|---|---|
| GET | `/pipeline/status` | Live health of Kafka (topics, offsets, lag), Spark (workers, apps, streaming metrics), HDFS (JMX, directories), Hive (tables, partitions) + data quality |
| GET | `/pipeline/{kafka\|spark\|hdfs\|hive}` | One service |
| GET | `/quality` | Spark data quality report |
| GET | `/hive/queries` | Predefined HiveQL queries (parsed from `hive/analytical_queries.sql`) |
| POST | `/hive/query` body `{"query_id": "Q5"}` or `{"sql": "SELECT ..."}` | Executes read-only HiveQL on HiveServer2 (single statement; SELECT/WITH/SHOW/DESCRIBE/EXPLAIN) |
| POST | `/replay/start` body `{"start": "2025-11-15 06:00:00", "hours": 12, "hour_seconds": 2, "areas": null}` | Historical playback into Kafka (409 if already running) |
| POST | `/replay/stop` | Stop playback |
| GET | `/stream/live` | Playback state + Spark streaming metrics + latest processed records per area |

## Reports and assistant

| Method | Path | Description |
|---|---|---|
| GET | `/reports/csv?area=&start=&end=&metrics=&granularity=hour\|day\|week\|month` | CSV download (header marks the data as synthetic) |
| GET | `/reports/summary` | Area comparison, weekly comparison and daily summary tables |
| GET | `/reports/pdf?area=&start=&end=` | Generated PDF report (ReportLab) |
| POST | `/assistant` body `{"question": "..."}` | Grounded answer: `intent`, `text`, `entities`, optional `chart`/`table`, `source`, or `suggestions` |
| GET | `/assistant/examples` | Example questions |

## Example

```bash
curl "http://localhost:8000/api/overview?area=A01&start=2025-12-01&end=2025-12-07"
curl -X POST http://localhost:8000/api/hive/query -H 'content-type: application/json' -d '{"query_id":"Q5"}'
curl -X POST http://localhost:8000/api/assistant -H 'content-type: application/json' \
     -d '{"question":"Which area has the worst air quality in November?"}'
```

## Configuration (environment variables)

`SERVING_DIR`, `STATE_DIR`, `DATASETS_DIR`, `PRODUCER_DIR`, `HIVE_QUERIES_FILE`, `KAFKA_BOOTSTRAP`, `HDFS_WEB_URL`,
`SPARK_MASTER_UI`, `HIVE_HOST`, `HIVE_PORT`, `CORS_ORIGINS` (see `.env.example`). No secrets are required.
