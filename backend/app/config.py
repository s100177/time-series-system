from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "time-series-backend"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = Field(
        default="postgresql+asyncpg://postgres:postgres@postgres:5432/time_series_system",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://redis:6379/0", alias="REDIS_URL")
    celery_broker_url: str = Field(default="redis://redis:6379/1", alias="CELERY_BROKER_URL")
    celery_result_backend: str = Field(default="redis://redis:6379/2", alias="CELERY_RESULT_BACKEND")
    celery_preprocess_queue: str = "preprocessing"
    celery_training_queue: str = "training"
    celery_prediction_queue: str = "prediction"

    sqlalchemy_echo: bool = False
    db_pool_pre_ping: bool = True
    db_pool_size: int = 10
    db_max_overflow: int = 20
    cache_default_ttl_seconds: int = 3600

    storage_root: Path = Path(__file__).resolve().parents[1] / "storage"
    raw_data_root: Path = Path(__file__).resolve().parents[1] / "storage" / "raw"
    processed_data_root: Path = Path(__file__).resolve().parents[1] / "storage" / "processed"
    model_root: Path = Path(__file__).resolve().parents[1] / "storage" / "models"
    prediction_root: Path = Path(__file__).resolve().parents[1] / "storage" / "predictions"
    log_root: Path = Path(__file__).resolve().parents[1] / "storage" / "logs"

    secret_key: str = Field(default="change-me", alias="SECRET_KEY")
    jwt_expire_minutes: int = 60

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        populate_by_name=True,
        extra="ignore",
    )

    @property
    def sync_database_url(self) -> str:
        if self.database_url.startswith("postgresql+asyncpg://"):
            return self.database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://", 1)
        return self.database_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
