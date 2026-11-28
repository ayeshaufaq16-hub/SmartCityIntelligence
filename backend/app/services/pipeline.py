"""
Live health checks of the Big Data services. Nothing here is hard-coded: every status comes from
an actual request to the service (Kafka admin API, HDFS NameNode WebHDFS/JMX, Spark master REST,
HiveServer2 Thrift) and is reported as DOWN if the request fails.
"""
from __future__ import annotations

import concurrent.futures as cf
import re
import threading
import time
from datetime import datetime, timezone

import httpx

from app.core.config import get_settings
from app.services.data import store

TOPICS = ["traffic_topic", "pollution_topic", "weather_topic", "energy_topic"]
HDFS_DIRS = ["/smartcity/raw", "/smartcity/processed", "/smartcity/integrated", "/smartcity/analytics",
             "/smartcity/ml", "/smartcity/checkpoints"]
_hive_lock = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def kafka_status() -> dict:
    from kafka import KafkaConsumer, TopicPartition
    from kafka.admin import KafkaAdminClient
    s = get_settings()
    t0 = time.time()
    try:
        admin = KafkaAdminClient(bootstrap_servers=s.kafka_bootstrap, request_timeout_ms=4000,
                                 client_id="smartcity-health")
        brokers = admin.describe_cluster()
        consumer = KafkaConsumer(bootstrap_servers=s.kafka_bootstrap, request_timeout_ms=5000,
                                 consumer_timeout_ms=1000, client_id="smartcity-health-offsets")
        committed = store.json_optional("stream_metrics.json", {}).get("committed_offsets", {})
        topics = []
        for t in TOPICS:
            parts = consumer.partitions_for_topic(t) or set()
            tps = [TopicPartition(t, p) for p in sorted(parts)]
            end = consumer.end_offsets(tps) if tps else {}
            begin = consumer.beginning_offsets(tps) if tps else {}
            plist = []
            for tp in tps:
                done = committed.get(f"{t}:{tp.partition}")
                processed_upto = (done + 1) if done is not None else 0
                plist.append({"partition": tp.partition, "begin_offset": begin[tp], "end_offset": end[tp],
                              "messages": end[tp] - begin[tp], "spark_processed_offset": processed_upto,
                              "lag": max(end[tp] - processed_upto, 0)})
            topics.append({"topic": t, "partitions": len(tps), "messages": sum(p["messages"] for p in plist),
                           "lag": sum(p["lag"] for p in plist), "partition_detail": plist})
        consumer.close()
        admin.close()
        return {"service": "Apache Kafka", "status": "UP", "latency_ms": round(1000 * (time.time() - t0)),
                "brokers": len(brokers.get("brokers", [])), "controller_id": brokers.get("controller_id"),
                "cluster_id": brokers.get("cluster_id"), "bootstrap": s.kafka_bootstrap, "topics": topics,
                "total_messages": sum(t["messages"] for t in topics), "total_lag": sum(t["lag"] for t in topics)}
    except Exception as exc:  # noqa: BLE001 - report any failure as DOWN
        return {"service": "Apache Kafka", "status": "DOWN", "error": str(exc)[:300], "topics": []}


def hdfs_status() -> dict:
    s = get_settings()
    t0 = time.time()
    try:
        with httpx.Client(timeout=s.health_timeout) as c:
            jmx = c.get(f"{s.hdfs_web_url}/jmx", params={"qry": "Hadoop:service=NameNode,name=FSNamesystemState"}).json()
            st = jmx["beans"][0]
            info = c.get(f"{s.hdfs_web_url}/jmx", params={"qry": "Hadoop:service=NameNode,name=NameNodeInfo"}).json()["beans"][0]
            dirs = []
            for d in HDFS_DIRS:
                r = c.get(f"{s.hdfs_web_url}/webhdfs/v1{d}", params={"op": "GETCONTENTSUMMARY"})
                if r.status_code == 200:
                    cs = r.json()["ContentSummary"]
                    dirs.append({"path": d, "bytes": cs["length"], "files": cs["fileCount"],
                                 "directories": cs["directoryCount"]})
            listing = c.get(f"{s.hdfs_web_url}/webhdfs/v1/smartcity/processed/traffic", params={"op": "LISTSTATUS"})
            partitions = [f["pathSuffix"] for f in listing.json()["FileStatuses"]["FileStatus"]] if listing.status_code == 200 else []
        return {"service": "Hadoop HDFS", "status": "UP", "latency_ms": round(1000 * (time.time() - t0)),
                "namenode": s.hdfs_web_url, "version": info.get("Version", "").split(",")[0],
                "live_datanodes": st.get("NumLiveDataNodes"), "dead_datanodes": st.get("NumDeadDataNodes"),
                "capacity_bytes": st.get("CapacityTotal"), "used_bytes": st.get("CapacityUsed"),
                "remaining_bytes": st.get("CapacityRemaining"), "files_total": st.get("FilesTotal"),
                "blocks_total": st.get("BlocksTotal"), "under_replicated_blocks": st.get("UnderReplicatedBlocks"),
                "safe_mode": info.get("Safemode", "") != "", "directories": dirs,
                "example_partitions": partitions}
    except Exception as exc:  # noqa: BLE001
        return {"service": "Hadoop HDFS", "status": "DOWN", "error": str(exc)[:300]}


def spark_status() -> dict:
    s = get_settings()
    t0 = time.time()
    try:
        with httpx.Client(timeout=s.health_timeout) as c:
            m = c.get(f"{s.spark_master_ui}/json/").json()
        apps = [{"id": a["id"], "name": a["name"], "cores": a.get("cores"), "state": a.get("state"),
                 "duration_s": round(a.get("duration", 0) / 1000)} for a in m.get("activeapps", [])]
        done = [{"id": a["id"], "name": a["name"], "state": a.get("state"),
                 "duration_s": round(a.get("duration", 0) / 1000)} for a in m.get("completedapps", [])][-10:]
        stream = store.json_optional("stream_metrics.json", {})
        streaming_running = any("KafkaIngest" in a["name"] for a in apps)
        return {"service": "Apache Spark", "status": "UP" if m.get("status") == "ALIVE" else "DEGRADED",
                "latency_ms": round(1000 * (time.time() - t0)), "master_url": m.get("url"),
                "workers": len(m.get("workers", [])), "cores_total": m.get("cores"), "cores_used": m.get("coresused"),
                "memory_mb": m.get("memory"), "memory_used_mb": m.get("memoryused"), "active_apps": apps,
                "completed_apps": done,
                "streaming": {"status": "RUNNING" if streaming_running else "IDLE",
                              "total_processed": stream.get("total_processed", 0),
                              "total_quarantined": stream.get("total_quarantined", 0),
                              "invalid_values": stream.get("total_invalid_values", 0),
                              "per_domain": stream.get("per_domain", {}),
                              "last_batch": stream.get("last_batch"),
                              "recent_batches": stream.get("batches", [])[-20:]}}
    except Exception as exc:  # noqa: BLE001
        return {"service": "Apache Spark", "status": "DOWN", "error": str(exc)[:300]}


def hive_connect():
    from pyhive import hive
    s = get_settings()
    return hive.Connection(host=s.hive_host, port=s.hive_port, auth="NOSASL", database=s.hive_database)


def hive_status() -> dict:
    t0 = time.time()
    try:
        with _hive_lock:
            conn = hive_connect()
            cur = conn.cursor()
            cur.execute("SHOW TABLES")
            tables = [r[0] for r in cur.fetchall()]
            parts = 0
            if "traffic" in tables:
                cur.execute("SHOW PARTITIONS traffic")
                parts = len(cur.fetchall())
            conn.close()
        return {"service": "Apache Hive", "status": "UP", "latency_ms": round(1000 * (time.time() - t0)),
                "endpoint": f"{get_settings().hive_host}:{get_settings().hive_port}", "database": "smartcity",
                "tables": tables, "traffic_partitions": parts, "engine": "Tez (local mode) on HiveServer2"}
    except Exception as exc:  # noqa: BLE001
        return {"service": "Apache Hive", "status": "DOWN", "error": str(exc)[:300]}


def full_status() -> dict:
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        futs = {"kafka": ex.submit(kafka_status), "hdfs": ex.submit(hdfs_status),
                "spark": ex.submit(spark_status), "hive": ex.submit(hive_status)}
        res = {k: f.result() for k, f in futs.items()}
    res["checked_at"] = _now()
    res["data_quality"] = store.json_optional("data_quality.json")
    res["producer_last_run"] = store.json_optional("producer_last_run.json")
    res["overall"] = "UP" if all(res[k]["status"] == "UP" for k in ("kafka", "hdfs", "spark", "hive")) else "DEGRADED"
    return res


# ------------------------------------------------------------------ Hive query console
ALLOWED = re.compile(r"^\s*(SELECT|WITH|SHOW|DESCRIBE|DESC|EXPLAIN)\b", re.IGNORECASE)
FORBIDDEN = re.compile(r"\b(INSERT|DROP|DELETE|ALTER|CREATE|TRUNCATE|LOAD|UPDATE|MERGE|GRANT|SET)\b", re.IGNORECASE)


def run_hive_query(sql: str, max_rows: int = 500) -> dict:
    sql = sql.strip().rstrip(";")
    if ";" in sql:
        raise ValueError("Only a single statement is allowed.")
    if not ALLOWED.match(sql) or FORBIDDEN.search(sql):
        raise ValueError("Only read-only queries (SELECT / WITH / SHOW / DESCRIBE / EXPLAIN) are allowed.")
    t0 = time.time()
    with _hive_lock:
        conn = hive_connect()
        try:
            cur = conn.cursor()
            cur.execute(sql)
            cols = [d[0].split(".")[-1] for d in (cur.description or [])]
            rows = cur.fetchmany(max_rows)
        finally:
            conn.close()
    return {"sql": sql, "columns": cols, "rows": [list(r) for r in rows], "row_count": len(rows),
            "truncated": len(rows) == max_rows, "elapsed_seconds": round(time.time() - t0, 2),
            "engine": "Apache Hive (HiveServer2)", "executed_at": _now()}
