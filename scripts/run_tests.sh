#!/usr/bin/env bash
# Runs every test suite and saves the evidence to reports/test_results.txt
export PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"; mkdir -p reports
OUT=reports/test_results.txt
{
  echo "SmartCity IQ test run - $(date)"
  echo; echo "=== 1. Datasets, Kafka producer, end-to-end integration (pytest) ==="
  .venv/bin/pytest -v tests/ 2>&1 | grep -E "PASSED|FAILED|ERROR|passed|failed"
  echo; echo "=== 2. Backend API (pytest) ==="
  (cd backend && ../.venv/bin/pytest -v 2>&1 | grep -E "PASSED|FAILED|ERROR|passed|failed")
  echo; echo "=== 3. Spark transformation logic (spark-submit inside the Spark container) ==="
  docker exec -w /opt/smartcity smartcity-spark-master /opt/spark/bin/spark-submit --master 'local[2]' \
    tests/spark_transform_check.py 2>/dev/null | grep -E "PASS|FAIL|failure"
  echo; echo "=== 4. Frontend type-check + production build ==="
  (cd frontend && npx tsc -b && npx vite build 2>&1 | grep -E "built|error") && echo "frontend build OK"
} | tee "$OUT"
