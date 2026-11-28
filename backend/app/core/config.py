"""Environment-based configuration. Every value can be overridden with an environment variable."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SmartCity IQ API"
    serving_dir: Path = PROJECT_ROOT / "serving"
    datasets_dir: Path = PROJECT_ROOT / "datasets"
    producer_dir: Path = PROJECT_ROOT / "kafka_producers"
    state_dir: Path = PROJECT_ROOT / "serving" / "state"

    kafka_bootstrap: str = "localhost:9092"
    hdfs_web_url: str = "http://localhost:9870"
    spark_master_ui: str = "http://localhost:8080"
    spark_driver_ui: str = "http://localhost:4040"
    hive_host: str = "localhost"
    hive_port: int = 10000
    hive_database: str = "smartcity"
    hive_query_timeout: int = 120

    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    health_timeout: float = 3.0


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.state_dir.mkdir(parents=True, exist_ok=True)
    return s
