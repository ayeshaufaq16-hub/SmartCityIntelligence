#!/usr/bin/env bash
# Stops all containers. Data persists in Docker volumes (HDFS, Kafka, Hive metastore) and ./serving.
export PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin"
cd "$(dirname "$0")/.." && docker compose stop
