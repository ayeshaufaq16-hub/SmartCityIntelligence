#!/usr/bin/env bash
# =====================================================================
# SmartCity IQ - run the complete Big Data pipeline end to end
#
#   1. (optional) regenerate the synthetic datasets
#   2. Python producer  -> Kafka (all 175,200 records)
#   3. Spark Structured Streaming: Kafka -> HDFS raw Parquet
#   4. Spark SQL batch: clean, de-duplicate, integrate, analytics
#   5. Spark MLlib: train + evaluate the 4 models
#   6. Spark anomaly detection + evaluation
#   7. Hive: (re)create external tables and discover partitions
#
# Usage:  scripts/run_pipeline.sh            # run on the current data
#         scripts/run_pipeline.sh --reset    # wipe Kafka topics + HDFS layers first (clean re-run)
#         scripts/run_pipeline.sh --reset --regenerate
# =====================================================================
set -euo pipefail
export PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-$ROOT/.venv/bin/python}"
RESET=0; REGEN=0
for a in "$@"; do case "$a" in --reset) RESET=1;; --regenerate) REGEN=1;; esac; done

step() { printf "\n\033[1;36m==> %s\033[0m\n" "$*"; }
spark() { docker exec -w "/opt/smartcity/$1" smartcity-spark-master /opt/spark/bin/spark-submit \
            --master spark://spark-master:7077 "$2" "${@:3}" 2>&1 | grep -E "^\[|Streaming query|Traceback|Error" || true; }

step "Checking Docker services"
docker compose ps --format "table {{.Name}}\t{{.Status}}" | sed 's/^/   /'

if [[ $REGEN == 1 ]]; then
  step "Generating synthetic datasets"
  "$PY" data_generation/generate_datasets.py
fi
step "Validating datasets"
"$PY" data_generation/validate_datasets.py | tail -3

# The continuous streaming service and the one-off catch-up run share one checkpoint, so only one may run.
step "Pausing the continuous Spark streaming service"
docker compose stop spark-streaming >/dev/null 2>&1 || true
docker exec smartcity-spark-master pkill -f stream_ingest.py 2>/dev/null || true

if [[ $RESET == 1 ]]; then
  step "Reset: recreating Kafka topics, clearing HDFS layers"
  for t in traffic_topic pollution_topic weather_topic energy_topic; do
    docker exec smartcity-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --delete --topic "$t" 2>/dev/null || true
  done
  sleep 3
  for t in traffic_topic pollution_topic weather_topic energy_topic; do
    docker exec smartcity-kafka /opt/kafka/bin/kafka-topics.sh --bootstrap-server localhost:9092 --create --if-not-exists \
      --topic "$t" --partitions 3 --replication-factor 1 >/dev/null
  done
  docker exec smartcity-namenode hdfs dfs -rm -r -f -skipTrash /smartcity/raw /smartcity/checkpoints /smartcity/processed \
    /smartcity/integrated /smartcity/analytics >/dev/null 2>&1 || true
  docker exec smartcity-namenode hdfs dfs -mkdir -p /smartcity/raw /smartcity/checkpoints >/dev/null
  rm -f serving/stream_metrics.json
fi

step "Kafka: publishing all records (producer)"
"$PY" kafka_producers/producer.py --mode bulk --limit 0 | tail -7

step "Spark Structured Streaming: Kafka -> HDFS (process all available, then stop)"
spark spark_processing stream_ingest.py --once

step "Spark SQL: cleaning, integration, analytics"
spark spark_processing batch_process.py

step "Spark MLlib: training and evaluating models"
spark machine_learning train_models.py

step "Spark: anomaly detection"
spark machine_learning anomaly_detection.py

step "Hive: creating external tables over HDFS Parquet"
docker exec smartcity-hive beeline -u "jdbc:hive2://localhost:10000/;auth=noSasl" --silent=true \
  -f /opt/smartcity/hive/create_tables.sql 2>/dev/null | grep -E "^\|" | sed 's/^/   /'

step "Resuming the continuous Spark streaming service"
docker compose start spark-streaming >/dev/null 2>&1 || docker compose up -d spark-streaming >/dev/null 2>&1 || true

step "HDFS usage"
docker exec smartcity-namenode hdfs dfs -du -s -h '/smartcity/*' | sed 's/^/   /'
printf "\n\033[1;32mPipeline complete.\033[0m Dashboard: http://localhost:3000  ·  API docs: http://localhost:8000/docs\n"
