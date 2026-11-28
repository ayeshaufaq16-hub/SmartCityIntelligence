#!/usr/bin/env bash
# Starts the continuous Spark Structured Streaming service (Kafka -> HDFS, 10 s micro-batches).
export PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin"
cd "$(dirname "$0")/.."
docker compose up -d spark-streaming && echo "Streaming service running. Logs: docker logs -f smartcity-spark-streaming"
