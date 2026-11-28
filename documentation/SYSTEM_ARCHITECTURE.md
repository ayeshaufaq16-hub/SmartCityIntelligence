# System Architecture

## Data flow

```
 ┌──────────────┐   JSON    ┌──────────────────────┐  micro-batches  ┌─────────────────────────────┐
 │ CSV datasets │──────────►│ Apache Kafka (KRaft)  │───────────────►│ Spark Structured Streaming   │
 │ 4 × 43,800   │ producer  │ 4 topics × 3 parts    │  (10 s)        │ explicit schemas, quarantine │
 └──────────────┘ keyed by  └──────────────────────┘                └──────────────┬──────────────┘
                  area_id                                                           │ Parquet
                                                                                    ▼
 ┌────────────────────┐    ┌─────────────────────────────────────────────────────────────────────┐
 │ Apache Hive        │◄───│ Hadoop HDFS  /smartcity/raw → processed → integrated → analytics      │
 │ external tables,   │    └───────────────▲───────────────────────────────┬─────────────────────┘
 │ HiveServer2 + Tez  │                    │ Spark SQL batch               │
 └─────────┬──────────┘                    │ (clean, join, aggregate)      ▼
           │ live HiveQL           ┌───────┴────────┐            ┌──────────────────┐
           │                       │ batch_process  │            │ Spark MLlib      │
           ▼                       └───────┬────────┘            │ 4 models +       │
 ┌───────────────────────────────┐         │ serving exports      │ anomaly detector │
 │ FastAPI (REST)                 │◄────────┴─────────────────────┴──────────────────┘
 │ analytics · ML · alerts ·      │◄── live health: Kafka admin, Spark REST, NameNode JMX, HiveServer2
 │ pipeline · reports · assistant │
 └───────────────┬───────────────┘
                 ▼
 ┌───────────────────────────────┐
 │ React dashboard (nginx)        │  12 pages · MapLibre · Recharts · guided demo
 └───────────────────────────────┘
```

## Responsibilities

| Component | Responsibility | Code |
|---|---|---|
| Data generator | Synthetic, cross-correlated datasets + ground truth | `data_generation/` |
| Producer | CSV → JSON → Kafka (bulk, replay, malformed injection) | `kafka_producers/producer.py` |
| Kafka | Durable, partitioned event log; decouples producers and consumers | `docker-compose.yml` (kafka, kafka-init) |
| Spark Streaming | Consume Kafka, parse, validate, quarantine, land raw Parquet in HDFS, metrics | `spark_processing/stream_ingest.py` |
| Spark SQL batch | De-duplicate, interpolate, join, feature engineering, analytics, exports | `spark_processing/batch_process.py` |
| HDFS | Distributed storage of all layers + checkpoints + models | `hadoop/` |
| Hive | SQL warehouse over HDFS Parquet | `hive/` |
| Spark MLlib | Train/evaluate/save models, batch forecasts; anomaly detection | `machine_learning/` |
| FastAPI | REST API, live health checks, Hive console, playback, reports, assistant | `backend/` |
| React | Visualisation and interaction | `frontend/` |

## Deployment topology (Docker Compose, single host)

| Service | Image | Host port | Notes |
|---|---|---|---|
| kafka | apache/kafka:3.9.0 | 9092 | KRaft broker+controller; INTERNAL listener `kafka:29092` |
| kafka-init | apache/kafka:3.9.0 | – | creates topics with `--if-not-exists` |
| namenode | apache/hadoop:3.4.1 (amd64, Rosetta on Apple Silicon) | 9870 | HDFS metadata, WebHDFS |
| datanode | apache/hadoop:3.4.1 | – | block storage |
| hdfs-init | apache/hadoop:3.4.1 | – | creates `/smartcity` layout |
| spark-master | smartcity-spark:3.5.3 (built) | 8080, 4040 | standalone master; jobs submitted here |
| spark-worker | smartcity-spark:3.5.3 | – | 4 cores, 3 GB |
| spark-streaming | smartcity-spark:3.5.3 | 4050 | continuous `stream_ingest.py` |
| hiveserver2 | apache/hive:4.0.1 | 10000, 10002 | HiveServer2 + metastore (Derby, persisted) |
| api | smartcity-api:1.0 (built) | 8000 | FastAPI |
| web | smartcity-web:1.0 (built) | 3000 | nginx serving React, proxies `/api` |

**Networking:** services reach each other by name on the Compose network (`kafka:29092`, `namenode:8020`,
`spark-master:7077`, `hiveserver2:10000`). The host (Python producer, browser) uses `localhost` ports.
Kafka advertises two listeners: `INTERNAL://kafka:29092` for containers and `EXTERNAL://localhost:9092` for the host.

**Persistence:** named volumes `kafka_data`, `hdfs_namenode`, `hdfs_datanode`, `hive_metastore`; bind mount
`./serving` (Spark outputs, alert state) and `./models`.

## Key design decisions

1. **Docker instead of native installs**: Kafka, Hadoop and Hive are Linux-first. Containers give the same
   environment on macOS, Windows and Linux and start with one command.
2. **Kafka keyed by area**: preserves per-area ordering (needed for time-series features).
3. **Raw → processed → integrated → analytics layers** (medallion-style): raw keeps exactly what arrived, for audit and replay;
   later layers can always be rebuilt from it.
4. **Monthly partitions + `coalesce(1)`**: avoids the HDFS small-files problem while still enabling partition pruning.
5. **Streaming for ingestion, batch for heavy work** (Lambda-style): joins, interpolation and ML need complete windows of data.
6. **Serving layer**: Spark exports small curated results (JSON/Parquet) that the API reads in milliseconds.
   The API still queries Hive live for the SQL console and checks every service live.
7. **External Hive tables**: Spark owns the data and Hive provides SQL over it without copying.
8. **Chronological ML evaluation with baselines**: avoids leakage and inflated claims.
