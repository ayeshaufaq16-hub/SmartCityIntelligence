"""Data pipeline monitoring, Hive SQL console, historical playback and live stream endpoints."""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, field_validator

from app.core.config import PROJECT_ROOT
from app.services import pipeline as svc
from app.services.data import AREAS_META, date_bounds, store
from app.services.replay import replay

router = APIRouter(tags=["pipeline"])
HIVE_SQL = Path(__import__("os").environ.get("HIVE_QUERIES_FILE", PROJECT_ROOT / "hive" / "analytical_queries.sql"))


@router.get("/pipeline/status", summary="Live health of Kafka, Spark, HDFS and Hive")
async def pipeline_status():
    return await run_in_threadpool(svc.full_status)


@router.get("/pipeline/{service}", summary="Live health of one service (kafka, spark, hdfs, hive)")
async def pipeline_service(service: str):
    fn = {"kafka": svc.kafka_status, "spark": svc.spark_status, "hdfs": svc.hdfs_status, "hive": svc.hive_status}
    if service not in fn:
        raise HTTPException(status_code=404, detail="Unknown service")
    return await run_in_threadpool(fn[service])


@router.get("/quality", summary="Data quality report produced by the Spark cleaning job")
def quality():
    return store.json("data_quality.json")


@lru_cache
def _predefined() -> list[dict]:
    text = HIVE_SQL.read_text() if HIVE_SQL.exists() else ""
    out = []
    for block in re.split(r"\n(?=-- Q\d+\.)", text):
        m = re.match(r"-- (Q\d+)\. (.+)\n([\s\S]+)", block.strip())
        if m:
            out.append({"id": m.group(1), "title": m.group(2).strip(), "sql": m.group(3).strip().rstrip(";")})
    return out


@router.get("/hive/queries", summary="Predefined HiveQL analytical queries")
def hive_queries():
    return _predefined()


class HiveQuery(BaseModel):
    query_id: str | None = None
    sql: str | None = Field(None, max_length=4000)


@router.post("/hive/query", summary="Run a read-only HiveQL query on HiveServer2 (live)")
async def hive_query(body: HiveQuery):
    sql = body.sql
    if body.query_id:
        match = [q for q in _predefined() if q["id"] == body.query_id]
        if not match:
            raise HTTPException(status_code=404, detail="Unknown query id")
        sql = match[0]["sql"]
    if not sql:
        raise HTTPException(status_code=422, detail="Provide query_id or sql")
    try:
        return await run_in_threadpool(svc.run_hive_query, sql)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Hive query failed: {str(exc)[:400]}") from exc


class ReplayRequest(BaseModel):
    start: str = Field("2025-11-15 06:00:00", description="Simulated start timestamp")
    hours: int = Field(12, ge=1, le=168)
    hour_seconds: float = Field(3.0, ge=0.2, le=60, description="Real seconds per simulated hour")
    areas: list[str] | None = None

    @field_validator("areas")
    @classmethod
    def _areas(cls, v):
        if v and any(a not in AREAS_META for a in v):
            raise ValueError(f"areas must be among {list(AREAS_META)}")
        return v


@router.post("/replay/start", summary="Start historical playback into Kafka")
def replay_start(req: ReplayRequest):
    lo, hi = date_bounds()
    try:
        import pandas as pd
        ts = pd.Timestamp(req.start)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Invalid start timestamp") from exc
    if not (lo <= ts <= hi):
        raise HTTPException(status_code=422, detail=f"start must be between {lo} and {hi}")
    try:
        return replay.start(ts.strftime("%Y-%m-%d %H:%M:%S"), req.hours, req.hour_seconds, req.areas)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/replay/stop", summary="Stop the running playback")
def replay_stop():
    return replay.stop()


@router.get("/stream/live", summary="Live view: playback state + latest records processed by Spark Streaming")
def stream_live():
    m = store.json_optional("stream_metrics.json", {}) or {}
    return {"replay": replay.state, "spark": {k: m.get(k) for k in ("status", "total_processed", "total_quarantined",
                                                                     "per_domain", "last_batch", "last_kafka_timestamp")},
            "recent_batches": (m.get("batches") or [])[-30:], "latest": m.get("latest", {})}
