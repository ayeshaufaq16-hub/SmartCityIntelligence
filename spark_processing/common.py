"""Shared configuration for all SmartCity IQ Spark jobs: paths, explicit schemas, session builder."""
from __future__ import annotations

import json
import os
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql.types import DoubleType, IntegerType, StringType, StructField, StructType

HDFS = os.environ.get("HDFS_URL", "hdfs://namenode:8020")
BASE = f"{HDFS}/smartcity"
KAFKA_BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "kafka:29092")
SERVING = Path(os.environ.get("SERVING_DIR", "/opt/smartcity/serving"))
MODELS_DIR = Path(os.environ.get("MODELS_DIR", "/opt/smartcity/models"))

DOMAINS = ["traffic", "pollution", "weather", "energy"]
TOPIC_TO_DOMAIN = {f"{d}_topic": d for d in DOMAINS}


def raw_path(domain: str) -> str:
    return f"{BASE}/raw/{domain}"


def processed_path(domain: str) -> str:
    return f"{BASE}/processed/{domain}"


INTEGRATED = f"{BASE}/integrated/smart_city"
ANALYTICS = f"{BASE}/analytics"
QUARANTINE = f"{BASE}/raw/_quarantine"
CHECKPOINT = f"{BASE}/checkpoints/kafka_ingest"

_meta = [StructField("area_id", StringType()), StructField("area_name", StringType()),
         StructField("timestamp", StringType())]
_tail = [StructField("source", StringType()), StructField("ingested_at", StringType())]

# Explicit schemas used to parse the JSON payloads (no schema inference on streams)
SCHEMAS: dict[str, StructType] = {
    "traffic": StructType(_meta + [StructField("vehicle_count", IntegerType()),
                                   StructField("average_speed", DoubleType()),
                                   StructField("congestion_level", StringType())] + _tail),
    "pollution": StructType(_meta + [StructField("pm25", DoubleType()), StructField("pm10", DoubleType()),
                                     StructField("no2", DoubleType()), StructField("aqi", IntegerType()),
                                     StructField("air_quality", StringType())] + _tail),
    "weather": StructType(_meta + [StructField("temperature", DoubleType()), StructField("humidity", DoubleType()),
                                   StructField("wind_speed", DoubleType()), StructField("rainfall", DoubleType())] + _tail),
    "energy": StructType(_meta + [StructField("energy_consumption", DoubleType()),
                                  StructField("demand_level", StringType())] + _tail),
}

NUMERIC_COLS = {
    "traffic": ["vehicle_count", "average_speed"],
    "pollution": ["pm25", "pm10", "no2", "aqi"],
    "weather": ["temperature", "humidity", "wind_speed", "rainfall"],
    "energy": ["energy_consumption"],
}

# Physically plausible ranges; values outside are treated as invalid (set to null, then repaired)
VALID_RANGES = {
    "vehicle_count": (0, 5000), "average_speed": (0, 120), "pm25": (0, 1000), "pm10": (0, 1500),
    "no2": (0, 400), "aqi": (0, 500), "temperature": (-5, 50), "humidity": (0, 100),
    "wind_speed": (0, 40), "rainfall": (0, 200), "energy_consumption": (0, 500),
}


def spark_session(app: str, cores: int = 2, memory: str = "1g", shuffle_partitions: int = 8) -> SparkSession:
    master = os.environ.get("SPARK_MASTER", "spark://spark-master:7077")
    spark = (
        SparkSession.builder.appName(app)
        .master(master)
        .config("spark.cores.max", str(cores))
        .config("spark.executor.memory", memory)
        .config("spark.sql.shuffle.partitions", str(shuffle_partitions))
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.hadoop.fs.defaultFS", HDFS)
        .config("spark.hadoop.dfs.client.use.datanode.hostname", "true")
        .config("spark.hadoop.dfs.replication", "1")  # single DataNode in this demo cluster
        .config("spark.sql.parquet.compression.codec", "snappy")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark


def write_json(name: str, obj) -> None:
    """Writes a small JSON document to the serving directory atomically (read by FastAPI)."""
    SERVING.mkdir(parents=True, exist_ok=True)
    tmp = SERVING / f".{name}.tmp"
    tmp.write_text(json.dumps(obj, indent=2, default=str))
    tmp.replace(SERVING / name)
