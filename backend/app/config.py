from functools import lru_cache
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "成长实践台 API"
    app_env: Literal["local", "test", "production"] = "local"

    db_host: str = "127.0.0.1"
    db_port: int = 5432
    db_name: str = "praxis"
    db_user: str = "praxis_app"
    db_password: SecretStr

    migration_db_user: str = "praxis_admin"
    migration_db_password: SecretStr | None = None

    local_user_id: UUID | None = None
    local_access_token: SecretStr | None = None
    object_root: Path = Path("var/objects")
    object_backend: Literal["local", "minio"] = "local"
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: SecretStr | None = None
    minio_secret_key: SecretStr | None = None
    minio_secure: bool = False
    minio_bucket: str = "praxis"
    redis_url: SecretStr | None = None
    otel_endpoint: str | None = None
    model_config_key: SecretStr | None = None
    pdf_layout: bool = False
    rerank_base_url: str | None = None
    rerank_model: str | None = None
    rerank_api_key: SecretStr | None = None
    max_upload_bytes: int = 10 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
