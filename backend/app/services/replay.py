"""
Historical playback: re-publishes a chosen window of the datasets to Kafka in simulated real time,
using the same producer code as the command-line producer. With the Spark streaming job running,
the messages flow Kafka -> Spark -> HDFS and the live view updates as each micro-batch completes.
"""
from __future__ import annotations

import sys
import threading
from datetime import datetime, timezone

from app.core.config import get_settings


class ReplayManager:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.state: dict = {"status": "idle"}

    def _producer_module(self):
        d = str(get_settings().producer_dir)
        if d not in sys.path:
            sys.path.insert(0, d)
        import producer  # type: ignore
        producer.DATASET_DIR = get_settings().datasets_dir
        return producer

    def start(self, start: str, hours: int, hour_seconds: float, areas: list[str] | None) -> dict:
        if self._thread and self._thread.is_alive():
            raise RuntimeError("A replay is already running. Stop it first.")
        p = self._producer_module()
        self._stop.clear()
        stats = p.Stats()
        self.state = {"status": "starting", "start": start, "hours": hours, "hour_seconds": hour_seconds,
                      "areas": areas or "all", "hours_sent": 0, "current_simulated_time": None,
                      "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": None}

        def on_hour(ts: str, n: int) -> None:
            self.state.update(status="running", hours_sent=n, current_simulated_time=ts, stats=stats.as_dict())

        def run() -> None:
            producer = None
            try:
                producer = p.connect(get_settings().kafka_bootstrap, retries=3)
                self.state["status"] = "running"
                p.run_replay(producer, start, hours, hour_seconds, stats, set(areas) if areas else None,
                             should_stop=self._stop.is_set, on_hour=on_hour)
                self.state["status"] = "stopped" if self._stop.is_set() else "completed"
            except BaseException as exc:  # noqa: BLE001 - surface to the UI
                self.state.update(status="error", error=str(exc)[:300])
            finally:
                if producer:
                    producer.close()
                self.state["stats"] = stats.as_dict()
                self.state["finished_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

        self._thread = threading.Thread(target=run, name="kafka-replay", daemon=True)
        self._thread.start()
        return self.state

    def stop(self) -> dict:
        self._stop.set()
        return self.state


replay = ReplayManager()
