#!/usr/bin/env bash
export PATH="$PATH:/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin"
cd "$(dirname "$0")/.."
docker compose stop spark-streaming && echo "Streaming service stopped."
