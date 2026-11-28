# Viva Preparation Guide: SmartCity IQ

Read this guide until you can explain each answer **in your own words**. Every answer describes what
this project *actually does*; the file names show where to point if the examiner wants proof.

---

## 0. The 60-second pitch (memorise the structure, not the words)

> SmartCity IQ is a Big Data platform for five areas of Lahore. It combines four data domains (traffic,
> air pollution, weather and electricity), 175,200 hourly records for 2025. Python producers publish every
> record to **Apache Kafka**. **Spark Structured Streaming** consumes the four topics, validates the JSON
> with explicit schemas, quarantines bad messages and writes Parquet to **HDFS**. A **Spark SQL** batch job
> cleans the data, repairs missing values, joins the four domains and computes analytics. **Hive**
> external tables on HDFS let us query everything with SQL. **Spark MLlib** trains four predictive models,
> evaluated on a chronological test period against naive baselines. A **FastAPI** backend serves the results,
> live service health and a Hive console to a **React** dashboard with a map, predictions, alerts and an
> assistant. The data is synthetic, and we say so clearly.

## 1. Demo script (about 8 minutes)

1. **Overview** (`/`): KPIs, map, City score. *"Every number is computed by Spark and served by the API."*
2. Click **Gulberg** on the map: the whole dashboard filters to Gulberg.
3. **Air Quality**, cross-domain panel: traffic vs PM2.5, raw r ≈ 0.00, controlled r ≈ +0.26 (explain confounding, §6).
4. **Data Pipeline**: all four services UP from live checks. Show the Kafka offsets per partition and the HDFS directories.
5. Run **Historical playback** (e.g. 15 Nov 06:00, 12 h, 1 h per 2 s): messages go to Kafka and the Spark micro-batch chart grows.
6. **Reports**, Hive SQL console: run Q5 (traffic–PM2.5 join) live on HiveServer2.
7. **Predictions**: actual vs predicted, baselines, feature importance.
8. **Alerts**: detector precision 87.8 % and recall 80 % against injected ground truth; resolve an alert.
9. **AI Assistant**: *"Which area has the worst air quality in November?"*

The **Guided demo** button (top bar) walks through these steps with talking points.

**Before the viva:** run `scripts/start.sh`, wait for "SmartCity IQ is running", open http://localhost:3000.
The map tiles need internet; everything else works offline.

---

## 2. Big Data fundamentals

**What is Big Data?** Data whose **volume, velocity or variety** (the 3 Vs; often plus veracity and value)
is too large or fast for one traditional database to handle, so it needs distributed storage and processing.

**Why is this a Big Data project if it has only 175,200 rows?** The *scale* is small enough for a laptop
demo, but the *architecture* is the one used at scale, and every part is horizontally scalable:
- **Velocity**: data arrives as a continuous event stream through Kafka and is processed incrementally by Spark Structured Streaming.
- **Variety**: four heterogeneous sources with different schemas are integrated with distributed joins.
- **Volume-ready storage**: HDFS plus columnar Parquet, partitioned by month.
- Adding Kafka partitions, Spark workers or HDFS DataNodes scales it without code changes.
A real city with thousands of sensors reporting every minute would produce billions of records per year.
That is what this design is built for.

**Batch vs streaming processing?**
- *Batch*: process a bounded, complete dataset at once (our `batch_process.py`, `train_models.py`). High throughput, higher latency.
- *Streaming*: process unbounded data continuously as it arrives (our `stream_ingest.py`, 10-second micro-batches). Low latency.
- We use both, a **Lambda-style** design: streaming for ingestion, batch for heavy cleaning, joins and ML.

---

## 3. Apache Kafka

**What is Kafka?** A distributed, durable, append-only **event log** used for streaming data between systems.

**Producer / consumer / broker / topic / partition / offset**
- **Producer**: publishes messages. Ours: `kafka_producers/producer.py` sends each CSV row as JSON.
- **Topic**: a named stream. Ours: `traffic_topic`, `pollution_topic`, `weather_topic`, `energy_topic`.
- **Partition**: a topic is split into ordered logs for parallelism. Ours: 3 partitions per topic.
- **Offset**: position of a message in a partition. Spark records the offsets it has processed in its checkpoint.
- **Broker**: a Kafka server storing partitions. Ours: one broker in KRaft mode (no ZooKeeper).
- **Consumer**: reads messages. Ours: Spark Structured Streaming.

**Why key messages by `area_id`?** Kafka hashes the key to choose the partition, so all readings of one area
go to the same partition and **stay in order**.
*Follow-up: why are the partitions uneven (e.g. 8,760 / 0 / 35,040)?* We have only 5 keys and 3 partitions.
Hashing 5 keys can map several areas to the same partition. With many sensors (keys) the load evens out.
This trade-off (ordering per key vs balance) is a real design decision.

**`acks=all`?** The producer waits until the broker has durably written the message, so a delivery is
not reported as successful unless it was stored. We verified 175,200 sent and 0 failed.

**What happens if Spark crashes?** Kafka retains the messages (30-day retention). Spark restarts from its
**checkpoint** in HDFS (`/smartcity/checkpoints/kafka_ingest`) and continues from the last committed offsets.
Nothing is lost.

**Why Kafka instead of Spark reading the CSV directly?** It decouples producers from consumers, buffers
bursts, allows replay and supports multiple consumers. Spark *genuinely consumes Kafka*; it never reads the
CSV files in the streaming path.

## 4. Apache Spark

**Why Spark?** It is a distributed in-memory engine. One API covers streaming, SQL and machine learning, and work is split into
tasks that run in parallel across executors on worker nodes.

**Our cluster:** standalone **master** + **worker** (4 cores, 3 GB). Jobs are submitted with `spark-submit --master spark://spark-master:7077`.
The driver plans the job; executors on the worker run the tasks.

**What is Structured Streaming?** It treats a stream as an unbounded table that keeps growing. You write the
same DataFrame code as for batch, and Spark runs it incrementally in **micro-batches**. Ours:
- reads all four topics (`readStream.format("kafka")`)
- parses JSON with **explicit schemas** (`from_json`, no schema inference on streams)
- quarantines malformed messages (invalid JSON, missing area_id or bad timestamp) to `/smartcity/raw/_quarantine` instead of crashing
- validates ranges (e.g. vehicle_count 0–5000): out-of-range values are counted, then set to null
- writes Parquet to HDFS partitioned by month, using `foreachBatch`
- checkpoints offsets, trigger every 10 s, `maxOffsetsPerTrigger` 60,000

**Spark SQL batch job (`batch_process.py`):**
1. **De-duplicate** on (area_id, event_time), keeping the highest Kafka offset (window `row_number`).
2. **Repair missing values** by linear interpolation: average of the previous and next valid reading of the same area (window `last/first ignorenulls`). It repaired exactly the 197 injected gaps.
3. **Integrate**: inner join of the four domains on `(area_id, event_time)` gives 43,800 rows.
4. Feature engineering: hour, weekday, weekend, season, City-score components.
5. Analytics with Spark SQL: hourly, daily, monthly, weekday, area comparison, correlations.

**How are the datasets joined?** On the composite key `area_id + event_time` (hourly). Every domain has
exactly one reading per area per hour, so the inner join keeps all 43,800 rows. That's verified in the data quality report.

**Lazy evaluation / transformations vs actions?** Transformations (`filter`, `join`, `withColumn`) only build a
plan (DAG); actions (`count`, `write`, `collect`) trigger execution. That lets Spark optimise the whole plan (Catalyst).

## 5. HDFS and Hive

**What is HDFS?** The Hadoop Distributed File System. Files are split into large **blocks** (128 MB default)
stored on **DataNodes**; the **NameNode** keeps the metadata (which blocks make up which file, and where they are).
Blocks are normally **replicated** (3 copies) for fault tolerance.
*Ours:* 1 NameNode + 1 DataNode, so replication factor 1 (stated as a limitation).

**Our HDFS layout:** `/smartcity/raw` (as received from Kafka) → `/processed` (cleaned) → `/integrated`
(joined) → `/analytics` (aggregates), plus `/ml/models` and `/checkpoints`.

**Why Parquet?** It is columnar, compressed (Snappy) and splittable, and it stores its schema. Queries read only the
needed columns. Partitioning by `month` lets queries skip files (**partition pruning**).
*Why not partition by day?* 365 × 4 tiny files is the classic **small-files problem**; each file costs
NameNode memory. Monthly partitions with `coalesce(1)` keep the file count small.

**What is Apache Hive?** A data warehouse that runs **SQL (HiveQL) over files in HDFS**. The **metastore** stores
table definitions (schema + HDFS location); **HiveServer2** accepts queries (JDBC/Thrift); the **Tez** engine executes them.

**External vs managed tables?** We use **EXTERNAL** tables (`hive/create_tables.sql`): Hive stores only metadata, the data
stays where Spark wrote it, and `DROP TABLE` does not delete it. `MSCK REPAIR TABLE` discovers the
`month=...` partitions. This is *schema-on-read*.

**Proof that Hive is really used:** the dashboard's Hive SQL console sends live HiveQL to HiveServer2 (through PyHive).
`reports/hive_query_results.txt` contains the output of the 10 queries, including joins (Q5, Q6) and partition pruning (Q4, Q8).

## 6. Analytics and cross-domain intelligence

**Correlation vs causation:** correlation only measures how two variables move together.
Our best example of why that matters:
- Traffic vs PM2.5: raw **r = +0.005** (looks unrelated!).
- After removing the shared **area × month × hour-of-day** pattern ("controlled" or residual correlation): **r = +0.26**.
- Why? PM2.5 peaks at **night and in winter** (temperature inversion traps particles), while traffic peaks at
  **rush hour**. The time-of-day and season effects hide the traffic effect. Time is a **confounder**.
- Temperature vs PM2.5 is the opposite case: raw r = −0.71, controlled r ≈ 0.02. That link comes
  entirely from the season (cold winter = smog), not from temperature itself.

**City Condition score:** project-defined indicator = 0.35·traffic + 0.40·pollution + 0.25·energy, each 0–100
(traffic from speed, pollution = AQI/300, energy = consumption ÷ area's 95th percentile). The weights are adjustable
on the Map page. It is **not** an official index.

**AQI:** US EPA 2024 PM2.5 breakpoints with linear interpolation. Simplification: applied to hourly values
(the official method uses 24-hour averages).

## 7. Machine learning (Spark MLlib)

| Model | Algorithm | Target (t+1) | Test result | Best baseline |
|---|---|---|---|---|
| Traffic volume | RandomForestRegressor (60 trees, depth 12) | vehicles/h | R² 0.988, MAE 23.1 | MAE 86.2 (−73 %) |
| Air quality | RandomForestRegressor, differenced target | PM2.5 | R² 0.908, MAE 13.8 | MAE 15.1 (−8 %) |
| Energy demand | GBTRegressor (80 iterations, depth 6) | MWh | R² 0.966, MAPE 5.5 % | MAE 1.88 (−31 %) |
| Congestion | RandomForestClassifier | Low…Severe | accuracy 88.8 %, F1 0.888 | 73.0 % |

**How are the models trained?** `machine_learning/train_models.py` reads the integrated data from HDFS, builds features
with window functions (lags t−1, t−2; same hour yesterday = lag 23; same hour last week = lag 167; 3-hour rolling mean;
current weather; target hour and weekday; area index). A Spark ML **Pipeline** (StringIndexer → VectorAssembler →
estimator) is fit on the training set and saved to HDFS and `models/`.

**Why a chronological split?** Time-series rows are not independent. A random split would put hours from the
"future" into training (**data leakage**) and inflate the scores. We train on 8 Jan – 19 Oct and test on 20 Oct – 31 Dec.

**Why baselines?** An R² of 0.98 sounds impressive, but traffic is very predictable. The honest question is whether we beat a
simple rule: **persistence** (next hour = this hour) and **seasonal naive** (same hour yesterday). We report both.

**Metrics:** MAE = average absolute error (in real units); RMSE = penalises big errors more; R² = share of
variance explained (1 is perfect); MAPE = average % error; accuracy and weighted F1 for the classifier.

**The PM2.5 story (great to tell):** the first PM2.5 Random Forest scored R² 0.64, *worse than persistence*.
The reason: **tree models cannot extrapolate**. They can only predict values within the range they saw in training, and the test period
(Nov–Dec smog, average 196 µg/m³) is higher than anything in the training months. The fix: predict the
**change** from the current hour (a differenced target) and add it back. R² rose to 0.91, beating persistence.

**Feature importance:** mean decrease in impurity from the trees (shown on the Predictions page). For traffic,
the same hour last week and the current volume dominate, which makes sense for a weekly commuting pattern.

**Anomaly detection:** a statistical, explainable method (`anomaly_detection.py`). For each reading:
z_hist = deviation from the same area and same hour of day over the previous 7 days; z_local = spike compared with
the neighbouring hours; score = min(z_hist, z_local). Flag if score ≥ 3.5 (≥ 6 critical). Requiring both
suppresses false alarms from gradual seasonal shifts. Because we **injected 45 known anomalies**, we can measure
it: precision 87.8 %, recall 80 % (all 15 PM2.5 spikes found; energy spikes are hardest at 8/15).

## 8. Backend and frontend

- **FastAPI** (`backend/app`): routers for analytics, intelligence (ML, anomalies, alerts), pipeline and reports;
  Pydantic validation; OpenAPI docs at `/docs`. It reads Spark's serving outputs. Pipeline health makes real calls to the Kafka admin API,
  Spark master REST, NameNode JMX/WebHDFS and HiveServer2. Nothing is hard-coded as "online".
- The Hive console only allows read-only statements (SELECT/WITH/SHOW/DESCRIBE); `DROP` is rejected (tested).
- **React + TypeScript** with React Query (data fetching and caching), Recharts, MapLibre, Tailwind, Radix components.
  Colours follow the area (a fixed colour per area) and use a colour-blind-safe palette.
- **Assistant:** rule-based and *grounded*. It parses areas, metric, time window and intent, then runs a deterministic analysis.
  No external AI service is needed and no numbers are invented. Unsupported questions get suggestions.

## 9. Synthetic data: limitations and honesty

**Is your data real?** No. It is synthetic, generated by `data_generation/generate_datasets.py`, and modelled on public
patterns of Lahore: monthly temperature normals, July–August monsoon, November–January smog, rush hours,
the Friday-prayer dip, Sunday weekends and air-conditioning load. The dashboard labels it as simulated everywhere.

**Limitations of synthetic data:** the relationships we "discover" are partly the ones we designed into the
generator. The models show that the **engineering pipeline** works, not that they predict real Lahore.
To use real data, replace the CSV sources (e.g. PurpleAir/EPA air-quality APIs, weather APIs, traffic counters,
LESCO feeder data). The pipeline from Kafka onwards stays the same.

**Is it real-time?** The streaming is real (Kafka + Spark Structured Streaming), but the *source* is a replay
of historical records. We do not claim live sensors.

## 10. How could it scale to a real city?

- Thousands of sensors become Kafka **topics with many partitions** across several brokers (replication factor 3).
- Spark on a **cluster** (YARN or Kubernetes) with many executors, and streaming parallelism equal to the partition count.
- **HDFS** with many DataNodes (replication 3) or cloud object storage (S3/ADLS) with a lakehouse table format (Delta/Iceberg).
- Hive metastore on PostgreSQL; query engines such as Trino or Spark SQL for interactive BI.
- Models retrained on a schedule (e.g. Airflow) with drift monitoring; online serving for low-latency predictions.
- Security: Kerberos/TLS, authentication on the API and dashboard.

## 11. Quick-fire questions

| Question | Short answer |
|---|---|
| How many records? | 43,800 per dataset (8,760 h × 5 areas), 175,200 in total |
| How many topics and partitions? | 4 topics × 3 partitions, keyed by area_id |
| Micro-batch interval? | 10 s (configurable), max 60,000 offsets per batch |
| Where are offsets stored? | Spark checkpoint in HDFS `/smartcity/checkpoints/kafka_ingest` |
| File format? | Parquet + Snappy, partitioned by month |
| Replication factor? | 1 (single DataNode demo); production would use 3 |
| Hive table type? | External, schema-on-read, partitions discovered with MSCK REPAIR |
| Train/test split? | Chronological: before vs after 20 Oct 2025 |
| Best model? | Traffic RF, R² 0.988, 73 % lower error than the baseline |
| Hardest model? | PM2.5: needed a differenced target because trees can't extrapolate |
| What did the tests catch? | A real bug: invalid values were counted after being nulled, so the count was always 0. Fixed. |
| Why Docker? | Reproducible Linux environment for Kafka/Hadoop/Hive/Spark on any OS, started with one command |
| Memory used? | About 4.5 GB for the whole stack |
