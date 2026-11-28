#!/usr/bin/env bash
# =====================================================================
# SmartCity IQ - one-command start
#   1. builds and starts every container (Kafka, HDFS, Spark, Hive, streaming, API, dashboard)
#   2. on first run (no processed data yet) runs the full Big Data pipeline
# =====================================================================
set -euo pipefail
export PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"

[[ -n "$(ls spark_processing/jars/*.jar 2>/dev/null)" ]] || scripts/fetch_jars.sh
if [[ ! -x .venv/bin/python ]]; then
  echo "==> Creating Python virtual environment"
  (command -v python3.12 >/dev/null && python3.12 -m venv .venv) || python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt
fi
[[ -f datasets/traffic.csv ]] || .venv/bin/python data_generation/generate_datasets.py

echo "==> Starting containers (first build takes a few minutes)"
mkdir -p serving models
docker compose up -d --build
echo "==> Waiting for HiveServer2"
for i in $(seq 1 60); do docker exec smartcity-hive bash -c '</dev/tcp/localhost/10000' 2>/dev/null && break; sleep 5; done

if [[ ! -f serving/integrated.parquet || "${1:-}" == "--rebuild" ]]; then
  scripts/run_pipeline.sh --reset
fi
echo
echo "SmartCity IQ is running:"
echo "  Dashboard        http://localhost:3000"
echo "  API docs         http://localhost:8000/docs"
echo "  Spark master UI  http://localhost:8080      HDFS NameNode UI http://localhost:9870"
echo "  HiveServer2 UI   http://localhost:10002"
