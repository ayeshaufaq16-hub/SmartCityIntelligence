# Deployment Guide

## A. Local deployment (recommended for the demo)

**Requirements**
- Docker Desktop, with **8 GB memory** and 4+ CPUs allocated (Settings → Resources)
- Python 3.12 (for the host-side producer, tests and the pipeline script)
- Node 20+ only if you want to develop the frontend (the Docker image builds it for you)
- About 6 GB of free disk for the images

**Start**
```bash
cd SmartCityIntelligence
scripts/start.sh
```
`start.sh` creates `.venv`, generates the datasets if they are missing, runs `docker compose up -d --build`, waits for
HiveServer2 and, on the first run, executes `scripts/run_pipeline.sh --reset`. The first run takes about 10 minutes
(image downloads plus a 5-minute pipeline); later starts take about 1 minute.

**Open:** dashboard http://localhost:3000 · API docs http://localhost:8000/docs · Spark http://localhost:8080 ·
HDFS http://localhost:9870 · Hive http://localhost:10002

**Stop / restart:** `scripts/stop.sh` · `docker compose start`. Data persists in Docker volumes.
**Full reset:** `docker compose down -v` (deletes HDFS, Kafka and metastore volumes), then `scripts/start.sh`.

### Windows notes
Use Docker Desktop with the WSL 2 backend and run the scripts from a WSL/Ubuntu terminal (or Git Bash).
The original Windows project used Kafka on `localhost:9092`, which stays the same.

### Apple Silicon notes
Kafka, Spark, Hive, the API and the dashboard images are native arm64. The official Hadoop image is amd64-only
and runs under Rosetta (`platform: linux/amd64`), which works but starts more slowly.

### Resource usage (measured)
About 4.5 GB RAM in total: Hive ~1.3 GB, NameNode ~0.6 GB, DataNode ~0.6 GB, Spark worker ~0.6 GB (more during jobs),
Kafka ~0.4 GB, streaming driver ~0.4 GB, API ~0.1 GB, nginx ~10 MB.

### Developing locally
```bash
.venv/bin/uvicorn app.main:app --app-dir backend --port 8000 --reload   # API against the running containers
cd frontend && npm install && npm run dev                               # http://localhost:5173 (proxies /api)
```
(Stop the `api` container first, or change one of the ports.)

## B. Cloud deployment

Kafka, HDFS, Hive and Spark need long-running processes and persistent disks, so they **cannot run on serverless
platforms** (Vercel, Netlify, Lambda). Use a Linux VM:

| Resource | Minimum | Recommended |
|---|---|---|
| vCPU | 4 | 8 |
| RAM | 8 GB | 16 GB |
| Disk | 40 GB SSD | 80 GB SSD |
| OS | Ubuntu 22.04/24.04 | |

Example providers: DigitalOcean (8 GB droplet), AWS EC2 `t3.xlarge`, Azure `D4s_v5`, Google Cloud `e2-standard-4`.

**Steps**
```bash
sudo apt update && sudo apt install -y docker.io docker-compose-v2 python3.12-venv git
sudo usermod -aG docker $USER && newgrp docker
git clone <your-repo> SmartCityIntelligence && cd SmartCityIntelligence
scripts/start.sh
```
On x86 VMs remove `platform: linux/amd64` lines (optional, they are native there).

**Expose only the dashboard.** Put a reverse proxy with HTTPS in front of port 3000, e.g. Caddy:
```
smartcity.example.com {
    reverse_proxy localhost:3000
}
```
Block all other ports (9092, 9870, 8080, 10000, 8000) with the firewall (`ufw allow 22,80,443/tcp`). The dashboard's nginx
proxies `/api` internally, so the API does not need to be public.

**Optional split hosting:** the React build (`frontend/dist`) can be hosted on Vercel/Netlify with
`VITE_API_BASE=https://api.example.com/api` at build time, while the VM runs everything else (set `CORS_ORIGINS`).

## C. Operations

| Task | Command |
|---|---|
| Re-run pipeline | `scripts/run_pipeline.sh` (add `--reset` for a clean run) |
| Streaming service | `scripts/start_streaming.sh` / `scripts/stop_streaming.sh` |
| Logs | `docker compose logs -f api` · `docker logs -f smartcity-spark-streaming` |
| Tests | `scripts/run_tests.sh` |
| Hive shell | `docker exec -it smartcity-hive beeline -u "jdbc:hive2://localhost:10000/smartcity;auth=noSasl"` |
| HDFS shell | `docker exec -it smartcity-namenode hdfs dfs -ls -R /smartcity` |

## D. Troubleshooting

| Symptom | Fix |
|---|---|
| Dashboard shows "Serving file … not found" | Run `scripts/run_pipeline.sh` |
| Hive DOWN right after start | HiveServer2 needs ~30–60 s; press *Re-check* |
| Kafka container exits | Check `docker logs smartcity-kafka`; port 9092 must be free on the host |
| Map has no streets | Map tiles come from CARTO and need internet; markers and data still work |
| Out-of-memory / slow | Give Docker 8 GB; close other apps; stop the streaming service when it isn't needed |
