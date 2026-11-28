"""
SmartCity IQ - Kafka producer
=============================

Reads the four CSV datasets and publishes every record as a JSON message to its
Kafka topic:

    traffic.csv   -> traffic_topic
    pollution.csv -> pollution_topic
    weather.csv   -> weather_topic
    energy.csv    -> energy_topic

Messages are keyed by ``area_id`` so all readings of one area go to the same
partition (preserving per-area ordering). Each message carries the original
event ``timestamp`` plus producer metadata (``source``, ``ingested_at``).

Modes
-----
* ``--mode bulk``   : send each dataset as fast as possible (initial load).
* ``--mode replay`` : simulated real time. Records from all four datasets are
                      merged and sent in timestamp order, one simulated hour
                      every ``--hour-seconds`` seconds.

Examples
--------
    python kafka_producers/producer.py --limit 10                 # test: 10 per topic
    python kafka_producers/producer.py --mode bulk --limit 0      # all 175,200 records
    python kafka_producers/producer.py --mode replay --start "2025-11-15 06:00:00" --hours 12 --hour-seconds 2
    python kafka_producers/producer.py --limit 5 --inject-bad 3   # also send malformed messages
"""
from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Iterator

from kafka import KafkaProducer
from kafka.errors import KafkaError, NoBrokersAvailable

ROOT = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT / "datasets"
TOPICS = {
    "traffic": "traffic_topic",
    "pollution": "pollution_topic",
    "weather": "weather_topic",
    "energy": "energy_topic",
}
NUMERIC = {"vehicle_count", "average_speed", "pm25", "pm10", "no2", "aqi", "temperature",
           "humidity", "wind_speed", "rainfall", "energy_consumption"}

log = logging.getLogger("smartcity.producer")


def _convert(record: dict) -> dict:
    """CSV strings -> JSON numbers; empty cells -> null (Spark repairs them later)."""
    out = {}
    for k, v in record.items():
        if k in NUMERIC:
            if v in ("", None):
                out[k] = None
            else:
                f = float(v)
                out[k] = None if math.isnan(f) else (int(f) if k in ("vehicle_count", "aqi") else f)
        else:
            out[k] = v
    return out


def read_dataset(name: str) -> Iterator[dict]:
    with open(DATASET_DIR / f"{name}.csv", newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            yield _convert(row)


def connect(bootstrap: str, retries: int = 10) -> KafkaProducer:
    for attempt in range(1, retries + 1):
        try:
            return KafkaProducer(
                bootstrap_servers=bootstrap.split(","),
                value_serializer=lambda v: v if isinstance(v, bytes) else json.dumps(v).encode("utf-8"),
                key_serializer=lambda k: k.encode("utf-8") if k else None,
                acks="all",              # wait for the broker to persist the record
                retries=5,
                linger_ms=20,            # small batching window for throughput
                compression_type="gzip",
            )
        except NoBrokersAvailable:
            log.warning("Kafka not reachable at %s (attempt %d/%d)", bootstrap, attempt, retries)
            time.sleep(min(2 * attempt, 10))
    raise SystemExit(f"Could not connect to Kafka at {bootstrap}")


class Stats:
    def __init__(self) -> None:
        self.sent = {t: 0 for t in TOPICS}
        self.failed = {t: 0 for t in TOPICS}
        self.bad_injected = 0
        self.started = time.time()

    def as_dict(self) -> dict:
        elapsed = max(time.time() - self.started, 1e-6)
        total = sum(self.sent.values())
        return {"sent": self.sent, "failed": self.failed, "total_sent": total,
                "total_failed": sum(self.failed.values()), "malformed_injected": self.bad_injected,
                "elapsed_seconds": round(elapsed, 2), "messages_per_second": round(total / elapsed, 1)}


def _send(producer: KafkaProducer, dataset: str, record: dict, stats: Stats, sync: bool) -> None:
    payload = dict(record, source=f"{dataset}.csv",
                   ingested_at=datetime.now(timezone.utc).isoformat(timespec="milliseconds"))

    def ok(_md):
        stats.sent[dataset] += 1

    def err(exc):
        stats.failed[dataset] += 1
        log.error("Delivery failed for %s %s: %s", dataset, record.get("area_id"), exc)

    fut = producer.send(TOPICS[dataset], key=record["area_id"], value=payload)
    if sync:
        try:
            md = fut.get(timeout=30)
            ok(md)
            return md
        except KafkaError as exc:
            err(exc)
            return None
    fut.add_callback(ok).add_errback(err)
    return None


MALFORMED_SAMPLES = [
    b"{not valid json",
    b'{"area_id":"A01","timestamp":"yesterday","vehicle_count":"lots"}',
    b'{"area_id":null,"timestamp":null}',
]


def inject_malformed(producer: KafkaProducer, n: int, stats: Stats) -> None:
    """Publishes deliberately broken messages so Spark's error handling can be demonstrated."""
    for i in range(n):
        producer.send("traffic_topic", value=MALFORMED_SAMPLES[i % len(MALFORMED_SAMPLES)])
        stats.bad_injected += 1


def run_bulk(producer: KafkaProducer, datasets: Iterable[str], limit: int, delay: float,
             stats: Stats, progress: Callable[[str, int], None] | None = None) -> None:
    for ds in datasets:
        count = 0
        log.info("Streaming %s.csv -> %s", ds, TOPICS[ds])
        for rec in read_dataset(ds):
            if limit > 0 and count >= limit:
                break
            md = _send(producer, ds, rec, stats, sync=0 < limit <= 50)
            count += 1
            if md is not None and count <= 10:
                log.info("  sent %-9s %s %s | partition=%d offset=%d", ds, rec["area_name"], rec["timestamp"],
                         md.partition, md.offset)
            elif count % 10000 == 0:
                log.info("  %s: %d records queued", ds, count)
                if progress:
                    progress(ds, count)
            if delay > 0:
                time.sleep(delay)
        producer.flush()
        log.info("Finished %s: %d records", ds, count)


def run_replay(producer: KafkaProducer, start: str, hours: int, hour_seconds: float, stats: Stats,
               areas: set[str] | None = None, should_stop: Callable[[], bool] | None = None,
               on_hour: Callable[[str, int], None] | None = None) -> None:
    """Simulated real time: send all four domains hour by hour in timestamp order."""
    start_dt = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
    by_hour: dict[str, list[tuple[str, dict]]] = {}
    for ds in TOPICS:
        for rec in read_dataset(ds):
            t = datetime.strptime(rec["timestamp"], "%Y-%m-%d %H:%M:%S")
            delta_h = (t - start_dt).total_seconds() / 3600
            if 0 <= delta_h < hours and (not areas or rec["area_id"] in areas):
                by_hour.setdefault(rec["timestamp"], []).append((ds, rec))
    for i, ts in enumerate(sorted(by_hour)):
        if should_stop and should_stop():
            log.info("Replay stopped by request")
            break
        tick = time.time()
        for ds, rec in by_hour[ts]:
            _send(producer, ds, rec, stats, sync=False)
        producer.flush()
        log.info("Replayed simulated hour %s (%d messages)", ts, len(by_hour[ts]))
        if on_hour:
            on_hour(ts, i + 1)
        time.sleep(max(0.0, hour_seconds - (time.time() - tick)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bootstrap", default="localhost:9092", help="Kafka bootstrap servers")
    ap.add_argument("--mode", choices=["bulk", "replay"], default="bulk")
    ap.add_argument("--datasets", default="traffic,pollution,weather,energy")
    ap.add_argument("--limit", type=int, default=10, help="records per dataset in bulk mode (0 = all)")
    ap.add_argument("--delay", type=float, default=0.0, help="seconds between messages in bulk mode")
    ap.add_argument("--start", default="2025-11-15 06:00:00", help="replay start timestamp")
    ap.add_argument("--hours", type=int, default=24, help="simulated hours to replay")
    ap.add_argument("--hour-seconds", type=float, default=2.0, help="real seconds per simulated hour")
    ap.add_argument("--inject-bad", type=int, default=0, help="malformed messages to publish (demo)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("kafka").setLevel(logging.WARNING)
    print("=" * 60 + "\n SMARTCITY IQ - KAFKA PRODUCER\n" + "=" * 60)
    producer = connect(args.bootstrap)
    log.info("Connected to Kafka at %s", args.bootstrap)
    stats = Stats()
    try:
        if args.mode == "bulk":
            run_bulk(producer, [d.strip() for d in args.datasets.split(",")], args.limit, args.delay, stats)
        else:
            run_replay(producer, args.start, args.hours, args.hour_seconds, stats)
        if args.inject_bad:
            inject_malformed(producer, args.inject_bad, stats)
        producer.flush()
    finally:
        producer.close()
    s = stats.as_dict()
    print("=" * 60)
    print(f" STREAMING COMPLETED  sent={s['total_sent']:,}  failed={s['total_failed']}  "
          f"malformed={s['malformed_injected']}  rate={s['messages_per_second']}/s")
    for ds, n in s["sent"].items():
        print(f"   {TOPICS[ds]:<16} {n:>7,}")
    print("=" * 60)
    (ROOT / "serving").mkdir(exist_ok=True)
    (ROOT / "serving" / "producer_last_run.json").write_text(json.dumps(
        dict(s, mode=args.mode, finished_at=datetime.now(timezone.utc).isoformat()), indent=2))


if __name__ == "__main__":
    main()
