# Known Limitations

Stated openly. Each item says what it means and what a production system would do instead.

| # | Limitation | Impact | Production approach |
|---|---|---|---|
| 1 | **Synthetic data** generated from documented assumptions | Relationships and model accuracy reflect the generator, not real Lahore | Ingest real feeds (air-quality APIs, weather services, traffic counters, utility meters) through the same Kafka topics |
| 2 | **Replay, not live sensors** | "Real time" means historical records replayed at chosen speed | Producers attached to live device/API feeds |
| 3 | **Single-node cluster** (1 Kafka broker, 1 DataNode, replication 1, 1 Spark worker) | Shows the technologies but gives no fault tolerance or real parallel scale | ≥ 3 brokers (RF 3), ≥ 3 DataNodes (RF 3), HA NameNode, Spark on YARN/Kubernetes |
| 4 | Hadoop image runs under emulation on Apple Silicon | Slower HDFS start-up on M-series Macs | Native on x86 servers |
| 5 | Hive metastore on embedded Derby | One HiveServer2 only; Spark doesn't share the metastore | Standalone metastore on PostgreSQL/MySQL |
| 6 | One-hour forecast horizon | No day-ahead planning forecasts | Multi-horizon models with weather-forecast inputs |
| 7 | Retrospective anomaly detection (uses the next hour) | An anomaly is flagged one hour after it occurs | Online detector using only past values |
| 8 | Energy anomaly recall 8/15 | Subtle energy spikes during volatile summer demand are missed | Model-based residuals (forecast vs actual) |
| 9 | City Condition score is project-defined | Not comparable with official indices | Co-design with city authorities |
| 10 | AQI from hourly PM2.5 | Official AQI uses 24-hour averages (NowCast for hourly) | Implement NowCast |
| 11 | Area markers are approximate centroids | Not sensor locations | Real sensor coordinates / polygons |
| 12 | Rule-based assistant | Questions outside its intents get suggestions, not answers | Optional LLM with tool-calling over the same grounded functions |
| 13 | No authentication | Anyone who can reach the dashboard can resolve alerts or start playback | SSO/OAuth, role-based access; expose only behind HTTPS |
| 14 | Map tiles need internet | Offline demo shows markers without streets | Self-hosted vector tiles |
| 15 | Batch scoring of predictions | Forecasts update when the training job re-runs | Scheduled retraining (Airflow) + online model serving |
