"""SmartCity IQ - FastAPI application entry point."""
from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app.api import analytics, intelligence, pipeline, reports
from app.core.config import get_settings
from app.services import assistant

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("smartcity.api")
settings = get_settings()

app = FastAPI(
    title="SmartCity IQ API",
    version="1.0.0",
    description="REST API of the SmartCity IQ Big Data platform (Lahore, synthetic data). Serves analytics computed by "
                "Apache Spark, Spark MLlib predictions, anomaly alerts, live pipeline health (Kafka, Spark, HDFS, Hive), "
                "a read-only Hive SQL console, historical playback into Kafka, reports and a grounded assistant.",
)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
                   allow_methods=["*"], allow_headers=["*"])
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def timing(request: Request, call_next):
    t0 = time.time()
    try:
        resp = await call_next(request)
    except Exception:  # noqa: BLE001
        log.exception("Unhandled error on %s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})
    resp.headers["X-Response-Time-ms"] = f"{1000 * (time.time() - t0):.0f}"
    return resp


for r in (analytics.router, intelligence.router, pipeline.router, reports.router):
    app.include_router(r, prefix="/api")


@app.get("/api/health", tags=["system"], summary="API liveness and serving-data availability")
def health():
    files = ["integrated.parquet", "ml_metrics.json", "anomalies.json", "data_quality.json"]
    present = {f: (settings.serving_dir / f).exists() for f in files}
    return {"status": "ok" if all(present.values()) else "degraded", "serving_files": present}


class Question(BaseModel):
    question: str = Field(..., max_length=500)


@app.post("/api/assistant", tags=["assistant"], summary="Ask the grounded analytical assistant")
def ask(q: Question):
    return assistant.ask(q.question)


@app.get("/api/assistant/examples", tags=["assistant"])
def examples():
    return assistant.EXAMPLES
