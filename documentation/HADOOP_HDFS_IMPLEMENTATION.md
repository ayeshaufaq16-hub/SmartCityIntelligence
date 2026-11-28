# Hadoop HDFS Implementation

## Cluster

| Role | Container | Details |
|---|---|---|
| NameNode | smartcity-namenode | `hdfs://namenode:8020`, Web UI and WebHDFS on :9870, metadata in volume `hdfs_namenode` |
| DataNode | smartcity-datanode | block storage in volume `hdfs_datanode` |
| Init | smartcity-hdfs-init | waits for safe mode to end, creates the directory layout (idempotent) |

Image `apache/hadoop:3.4.1` (amd64 only; on Apple Silicon it runs under Rosetta emulation). Configuration
is in `hadoop/hadoop.env`: `dfs.replication=1` (single DataNode), WebHDFS enabled, permissions disabled for the
demo (Spark, Hive and the API run as different users). Spark and Hive clients also set replication to 1.

## Directory layout

```
/smartcity
├── raw/{traffic,pollution,weather,energy}/month=YYYY-MM/   Parquet as received from Kafka (+ lineage)
├── raw/_quarantine/                                        malformed Kafka messages
├── processed/{domain}/month=YYYY-MM/                       cleaned, de-duplicated, repaired
├── integrated/smart_city/month=YYYY-MM/                    4-way join + features + scores
├── analytics/{hourly,daily,monthly,weekday,area_comparison,correlations,anomalies}/
├── ml/models/{traffic_volume,air_quality,energy_demand,traffic_congestion}/   Spark ML pipelines
├── quality/report/                                         data quality report
└── checkpoints/kafka_ingest/                               Structured Streaming offsets + commits
/user/hive/warehouse, /user/hive/external                   Hive
```

## Storage format

**Parquet + Snappy**: columnar (reads only the needed columns), compressed, splittable, with an embedded schema.
**Partitioning by month**: 12 partitions per table enable partition pruning (e.g. `WHERE month='2025-11'`).
**Small-files control**: `coalesce(1)` per partition per write. Daily partitions would create about 1,460 tiny files per dataset.

Current usage: about 25 MB in total (raw 3.5 MB, processed 1.2 MB, integrated 1.4 MB, models 16 MB). Compare that with 11 MB of CSV:
columnar compression keeps the data small even with the added lineage columns.

## Verification commands

```bash
docker exec smartcity-namenode hdfs dfs -ls -R /smartcity | head
docker exec smartcity-namenode hdfs dfs -du -s -h '/smartcity/*'
docker exec smartcity-namenode hdfs dfsadmin -report
curl "http://localhost:9870/webhdfs/v1/smartcity/processed/traffic?op=LISTSTATUS"
```

The dashboard's Data Pipeline page shows live capacity, used bytes, file and block counts (NameNode JMX
`FSNamesystemState`) and per-directory sizes (WebHDFS `GETCONTENTSUMMARY`).

## Limitations

A single DataNode with replication 1 shows how HDFS works but **not its fault tolerance**: losing the DataNode
loses the data. Production would use at least 3 DataNodes with replication 3 and a High-Availability NameNode pair.
