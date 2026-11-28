# Apache Kafka Implementation

## Broker

- Image `apache/kafka:3.9.0`, **KRaft mode** (combined broker + controller, no ZooKeeper).
- Listeners: `INTERNAL://kafka:29092` (containers: Spark, API), `EXTERNAL://localhost:9092` (host: Python producer),
  `CONTROLLER://kafka:9093`.
- `auto.create.topics.enable=false`: topics are created explicitly; retention is 720 h; data persisted in the `kafka_data` volume.
- Health check: `kafka-broker-api-versions.sh`.

## Topics (created by `kafka-init` with `--if-not-exists`, so existing topics are preserved)

| Topic | Partitions | Replication | Messages |
|---|---|---|---|
| traffic_topic | 3 | 1 | 43,800 |
| pollution_topic | 3 | 1 | 43,800 |
| weather_topic | 3 | 1 | 43,800 |
| energy_topic | 3 | 1 | 43,800 |

Verify:
```bash
docker exec smartcity-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --describe
docker exec smartcity-kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 \
  --topic traffic_topic --from-beginning --max-messages 5 --timeout-ms 10000
```

## Producer (`kafka_producers/producer.py`)

| Setting | Value | Why |
|---|---|---|
| key | `area_id` | same area → same partition → ordered per area |
| value | JSON (numbers converted, empty → null) + `source`, `ingested_at` | typed, self-describing messages |
| acks | `all` | delivery confirmed only after the broker has written the record |
| retries | 5 | handles transient broker errors |
| linger_ms / compression | 20 ms / gzip | batching for throughput |
| connection | retries with back-off if the broker is not reachable | robust start-up |

Modes:
- `--mode bulk --limit N`: N records per topic (`0` = all). With ≤ 50 records it waits for each delivery and logs partition and offset (test mode).
- `--mode replay --start … --hours H --hour-seconds S`: merges all four datasets and sends them **hour by hour in timestamp order**,
  one simulated hour every S seconds (simulated real time). The dashboard's *Historical playback* uses the same function.
- `--inject-bad N`: publishes malformed messages to demonstrate Spark's quarantine.

Results: all 175,200 records sent at about 50,000 messages/s, 0 failures (`serving/producer_last_run.json`).

## Partition distribution

With 5 keys and 3 partitions, the default murmur2 hash puts the areas on partitions unevenly (e.g. offsets 8,760 / 0 / 35,040).
That is expected with very few keys. Ordering per area matters more here than perfect balance. With thousands of
sensor keys, the distribution would even out.

## Consumer

The consumer is **Spark Structured Streaming** (see SPARK_IMPLEMENTATION.md). It tracks offsets in its own
HDFS checkpoint rather than in a Kafka consumer group. The API compares the latest offsets with Spark's committed offsets
to show **lag** on the Data Pipeline page.
