# Project Overview

**Project:** SmartCity IQ: Smart City Big Data Intelligence and Predictive Urban Analytics Platform
**Location:** Lahore, Pakistan (five areas: Gulberg, Johar Town, DHA, Model Town, Wapda Town)
**Authors:** Ayesha Ufaq, Rida Akram

## Objective

Build an integrated Big Data platform that **collects, streams, processes, stores, analyses and predicts**
urban conditions by combining traffic, air pollution, weather and electricity data. The platform should help
users understand how these factors interact, spot unusual conditions, forecast short-term problems and
explore city data through a professional operations dashboard.

## Scope

| In scope | Out of scope (deliberately) |
|---|---|
| Synthetic hourly data for 2025, 4 domains × 5 areas | Real sensor integration, IoT hardware |
| Kafka streaming, Spark Structured Streaming + Spark SQL | Multi-node production cluster |
| HDFS storage, Hive warehouse | Cloud-vendor managed services |
| Spark MLlib forecasting + anomaly detection | Deep learning, paid AI APIs |
| FastAPI + React dashboard, reports, assistant | Authentication / multi-user accounts |

## What was delivered

1. **Data generation**: 175,200 cross-correlated synthetic records with injected anomalies and gaps (for honest evaluation).
2. **Streaming ingestion**: Python producers to 4 Kafka topics, consumed by Spark Structured Streaming into HDFS Parquet.
3. **Batch processing**: Spark SQL cleaning, de-duplication, interpolation, 4-way integration and analytics.
4. **Warehouse**: Hive external tables and 10 analytical HiveQL queries.
5. **Machine learning**: 4 Spark MLlib models with chronological evaluation and baselines, plus a statistical anomaly detector.
6. **API**: FastAPI with 30+ endpoints, live service health, Hive console, playback, reports and the assistant.
7. **Dashboard**: 12 React pages, interactive map, themes, guided demo mode.
8. **Operations**: Docker Compose (11 services), one-command start, pipeline script, 60 automated tests + 8 Spark checks.
9. **Documentation**: 14 documents including the viva guide.

## Key results

See the table in the [README](../README.md#highlights-real-measured-results) and [TESTING_REPORT.md](TESTING_REPORT.md).

## Document map

| Document | Content |
|---|---|
| [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) | Components, data flow, networking, design decisions |
| [DATA_DICTIONARY.md](DATA_DICTIONARY.md) | Every field of every dataset and table |
| [DATA_GENERATION_METHODOLOGY.md](DATA_GENERATION_METHODOLOGY.md) | How the synthetic data is modelled |
| [KAFKA_IMPLEMENTATION.md](KAFKA_IMPLEMENTATION.md) | Topics, producer, replay |
| [SPARK_IMPLEMENTATION.md](SPARK_IMPLEMENTATION.md) | Streaming and batch jobs |
| [HADOOP_HDFS_IMPLEMENTATION.md](HADOOP_HDFS_IMPLEMENTATION.md) | HDFS cluster and layout |
| [HIVE_IMPLEMENTATION.md](HIVE_IMPLEMENTATION.md) | Tables and queries |
| [MACHINE_LEARNING_METHODOLOGY.md](MACHINE_LEARNING_METHODOLOGY.md) | Models, features, evaluation |
| [API_DOCUMENTATION.md](API_DOCUMENTATION.md) | REST endpoints |
| [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) | Local and cloud deployment |
| [TESTING_REPORT.md](TESTING_REPORT.md) | Test suites and evidence |
| [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) | Honest limitations |
| [VIVA_PREPARATION.md](VIVA_PREPARATION.md) | Questions and answers for the viva |
