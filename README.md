# SmartCity IQ

**Smart City Big Data Intelligence & Predictive Urban Analytics Platform — Lahore, Pakistan**

*Authors: Ayesha Ufaq · Rida Akram*

SmartCity IQ streams, processes, stores, analyses and predicts urban conditions for five Lahore areas
(Gulberg, Johar Town, DHA, Model Town, Wapda Town) by combining **traffic, air pollution, weather and
electricity** data. It is a complete, working Big Data pipeline:

```
CSV datasets ─► Python producers ─► Apache Kafka ─► Spark Structured Streaming ─► Hadoop HDFS (Parquet)
                                                                                     │
                       React dashboard ◄─ FastAPI ◄─ Spark MLlib ◄─ Spark SQL / Apache Hive
```

> **Synthetic data.** All 175,200 records are simulated for 2025, modelled on public patterns of Lahore
> (winter smog, monsoon, rush hours, AC load). They are **not** real sensor measurements, and the
> "real-time" stream is a replay of historical records.

---

## Highlights (real, measured results)

| Area | Result |
|---|---|
| Data volume | 4 datasets × 43,800 hourly records = **175,200** records |
| Kafka → Spark → HDFS | all 175,200 messages ingested in ~60 s (3 micro-batches); malformed messages quarantined |
| Data quality | 197 injected missing values repaired by interpolation; duplicates removed; 100 % completeness |
| Hive | 7 external tables over HDFS Parquet, 10 analytical HiveQL queries (joins, correlations, partition pruning) |
| Traffic model (Random Forest) | R² **0.988**, MAE 23.1 veh/h, **73 % lower error** than the best naive baseline |
| PM2.5 model (Random Forest, differenced target) | R² **0.908**, MAE 13.8 µg/m³, 8 % better than persistence |
| Energy model (Gradient-Boosted Trees) | R² **0.966**, MAPE 5.5 %, **31 % better** than baseline |
| Congestion classifier (RF) | accuracy **88.8 %** vs 73.0 % persistence baseline |
| Anomaly detection | precision **87.8 %**, recall **80.0 %** against 45 injected ground-truth anomalies |
| Tests | 60 automated tests + 8 Spark transformation checks, all passing (`reports/test_results.txt`) |

All metrics come from a **chronological** hold-out period (20 Oct – 31 Dec 2025), not a random split.

## Features

- **12-page dashboard**: Overview, City Intelligence Map, Traffic, Air Quality, Weather, Energy,
  Predictive Intelligence, Anomalies & Alerts, Data Pipeline, Reports & Analytics, AI Assistant, Methodology.
- **Interactive MapLibre map** with switchable layers (City score, congestion, AQI, energy). Clicking an area filters every page.
- **Global filters** (area + date range), **dark/light themes**, responsive layout, loading skeletons, empty states.
- **Cross-domain intelligence**: raw correlation plus *controlled* correlation that removes season and time of day
  (shows confounding, e.g. traffic vs PM2.5 is r ≈ 0.00 raw but +0.26 controlled).
- **Configurable City Condition score** (project-defined): adjust the weights live and see each component's contribution.
- **Spark MLlib predictions** with actual vs predicted charts, baselines, feature importance and next-hour forecasts.
- **Anomalies & alerts**: episode-based threshold alerts, editable thresholds, resolve/re-open, detector precision and recall.
- **Live pipeline monitoring**: real health checks of Kafka (offsets, lag), Spark (apps, cores), HDFS (JMX, WebHDFS), Hive.
- **Historical playback**: replay any period into Kafka in simulated real time and watch Spark ingest it live.
- **Hive SQL console**: run read-only HiveQL on HiveServer2 from the browser.
- **Reports**: CSV export (any metrics/granularity) and generated PDF reports.
- **Grounded AI assistant**: answers analytical questions from the data and models without inventing numbers.
- **Guided demo mode** for presentations (9 narrated steps following the data flow).

## Technology stack

| Layer | Technology |
|---|---|
| Ingestion | Python 3.12, pandas, kafka-python |
| Streaming | Apache Kafka 3.9 (KRaft, single broker, 4 topics × 3 partitions) |
| Processing | Apache Spark 3.5.3: Structured Streaming, Spark SQL (standalone master + worker) |
| Storage | Hadoop HDFS 3.4.1 (NameNode + DataNode), Parquet + Snappy, partitioned by month |
| Warehouse | Apache Hive 4.0.1 (HiveServer2 + Tez local mode, embedded metastore) |
| ML | Spark MLlib: RandomForestRegressor, GBTRegressor, RandomForestClassifier |
| API | FastAPI, Pydantic, PyHive, ReportLab |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Radix (shadcn-style), Recharts, MapLibre GL, Framer Motion |
| Infrastructure | Docker Compose (11 services), persistent volumes, health checks |

## Quick start

Requirements: **Docker Desktop** (8 GB memory for Docker), **Python 3.12**, **Node 20+** (only for frontend development).

```bash
scripts/start.sh
```

On the first run this builds every image, starts all services, and runs the full pipeline
(about 5 minutes on an M-series Mac). Then open:

| URL | What |
|---|---|
| http://localhost:3000 | **SmartCity IQ dashboard** |
| http://localhost:8000/docs | Interactive API documentation (Swagger) |
| http://localhost:8080 | Spark master UI |
| http://localhost:9870 | HDFS NameNode UI |
| http://localhost:10002 | HiveServer2 UI |

Other commands:

```bash
scripts/run_pipeline.sh --reset          # re-run the whole Big Data pipeline from a clean state
scripts/run_pipeline.sh --reset --regenerate   # also regenerate the datasets
scripts/run_tests.sh                     # all test suites -> reports/test_results.txt
scripts/stop.sh                          # stop everything (data is kept in Docker volumes)
```

Manual producer use (from the original project steps):

```bash
.venv/bin/python kafka_producers/producer.py --limit 10                    # 10 test records per topic
.venv/bin/python kafka_producers/producer.py --mode replay --start "2025-11-15 06:00:00" --hours 12 --hour-seconds 2
```

## Project structure

```
SmartCityIntelligence/
├── data_generation/      generate_datasets.py, validate_datasets.py
├── datasets/             4 CSVs, areas.json, metadata.json, injected_anomalies_ground_truth.csv
├── kafka_producers/      producer.py (bulk, replay, malformed-message injection)
├── spark_processing/     stream_ingest.py (Kafka→HDFS), batch_process.py (clean/integrate/analytics), Dockerfile
├── machine_learning/     train_models.py (Spark MLlib), anomaly_detection.py
├── hadoop/               hadoop.env, init_hdfs.sh
├── hive/                 create_tables.sql, analytical_queries.sql, conf/
├── backend/              FastAPI app (api/, services/, core/), tests/, Dockerfile
├── frontend/             React + TypeScript dashboard, Dockerfile, nginx.conf
├── serving/              Spark outputs read by the API (generated)
├── models/               saved Spark ML pipelines (generated; also in HDFS)
├── reports/              test results, Hive query results
├── documentation/        14 technical documents + viva guide
├── tests/                dataset, producer, Spark and end-to-end tests
├── scripts/              start / stop / run_pipeline / streaming / tests
└── docker-compose.yml
```

## Documentation

See [`documentation/`](documentation/): project overview, architecture, data dictionary, data generation,
Kafka, Spark, HDFS, Hive, ML methodology, API, deployment, testing report, limitations, and the
**[viva preparation guide](documentation/VIVA_PREPARATION.md)**.

## Limitations

Synthetic data; single-node cluster (no real fault tolerance); replayed rather than live streaming;
one-hour forecast horizon; approximate area centroids; project-defined City score.
See [KNOWN_LIMITATIONS.md](documentation/KNOWN_LIMITATIONS.md).
