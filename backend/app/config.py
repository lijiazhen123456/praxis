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
    max_upload_bytes: int = 10 * 1024 * 1024

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
