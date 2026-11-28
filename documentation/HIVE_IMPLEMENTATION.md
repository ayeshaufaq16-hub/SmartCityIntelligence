# Apache Hive Implementation

## Service

- Image `apache/hive:4.0.1`, `SERVICE_NAME=hiveserver2`, Thrift port **10000**, Web UI **10002**.
- **Metastore:** embedded Apache Derby persisted in the `hive_metastore` volume
  (`jdbc:derby:;databaseName=/opt/hive/metastore/metastore_db`). Schema initialisation is idempotent (`-initOrUpgradeSchema`).
- **Execution engine:** Tez in local mode inside HiveServer2.
- Reads HDFS through `hive/conf/core-site.xml` (`fs.defaultFS=hdfs://namenode:8020`).

## Tables (`hive/create_tables.sql`, database `smartcity`)

| Table | Location (HDFS) | Partitioned |
|---|---|---|
| traffic | /smartcity/processed/traffic | month |
| pollution | /smartcity/processed/pollution | month |
| weather | /smartcity/processed/weather | month |
| energy | /smartcity/processed/energy | month |
| smart_city_integrated | /smartcity/integrated/smart_city | month |
| daily_summary | /smartcity/analytics/daily | – |
| area_comparison | /smartcity/analytics/area_comparison | – |

All are **EXTERNAL** tables, `STORED AS PARQUET`: Hive holds only metadata (schema-on-read) and Spark owns the
files. `MSCK REPAIR TABLE` registers the `month=YYYY-MM` partitions that Spark wrote.

## Analytical queries (`hive/analytical_queries.sql`)

| # | Question | HiveQL features |
|---|---|---|
| Q1 | Average traffic by area | GROUP BY, AVG |
| Q2 | Highest pollution areas | conditional SUM |
| Q3 | Temperature by area | MIN/MAX/AVG |
| Q4 | Daily energy (Dec) | partition pruning, TO_DATE |
| Q5 | Traffic vs PM2.5 / NO2 | **JOIN** of two tables, CORR |
| Q6 | Temperature vs energy | JOIN, CASE bands |
| Q7 | Congestion by hour | HOUR(), conditional AVG |
| Q8 | Monthly pollution | partition column GROUP BY |
| Q9 | Riskiest area-hours | integrated table, ORDER BY LIMIT |
| Q10 | Weekend vs weekday | GROUP BY two keys |

Results of the last run: `reports/hive_query_results.txt`. Examples:
Gulberg has the highest average traffic (634.9 veh/h) and PM2.5 (104.1 µg/m³); energy rises from 17.0 MWh/h
below 15 °C to 74.1 MWh/h at ≥ 32 °C; November is the most polluted month (PM2.5 196.4).

## Running queries

```bash
docker exec -it smartcity-hive beeline -u "jdbc:hive2://localhost:10000/smartcity;auth=noSasl"
docker exec smartcity-hive beeline -u "jdbc:hive2://localhost:10000/smartcity;auth=noSasl" \
  -f /opt/smartcity/hive/analytical_queries.sql
```

From the dashboard: **Reports & Analytics → Hive SQL console** sends HiveQL to HiveServer2 through PyHive
(`backend/app/services/pipeline.py`). Only read-only statements are allowed, and the guard is tested.

## Limitations

Embedded Derby supports one HiveServer2 process. Production would run a standalone metastore service on
PostgreSQL/MySQL so Spark, Hive and other engines could share it.
