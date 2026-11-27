"""仅生成API/worker所需的环境；迁移管理员密码不会进入应用容器。"""

import os
from pathlib import Path

from dotenv import dotenv_values

from app.config import get_settings


def main():
    settings = get_settings()
    if not settings.local_user_id or not settings.local_access_token:
        raise ValueError("先按D05/D06初始化个人用户和访问凭据")
    target = Path(__file__).resolve().parents[2] / "deploy" / ".env.runtime"
    values = {
        "LOCAL_UID": str(os.getuid() if hasattr(os, "getuid") else 10001),
        "DB_PASSWORD": settings.db_password.get_secret_value(),
        "LOCAL_USER_ID": str(settings.local_user_id),
        "LOCAL_ACCESS_TOKEN": settings.local_access_token.get_secret_value(),
    }
    for key in (
        "object_backend",
        "minio_bucket",
        "minio_access_key",
        "minio_secret_key",
        "model_config_key",
    ):
        value = getattr(settings, key)
        if value is not None:
            values[key.upper()] = (
                value.get_secret_value() if hasattr(value, "get_secret_value") else str(value)
            )
    values["MINIO_ENDPOINT"] = "minio:9000"
    values["REDIS_URL"] = "redis://redis:6379/0"
    values["OTEL_ENDPOINT"] = "http://jaeger:4318/v1/traces"
    for key, value in dotenv_values(Path(__file__).resolve().parents[1] / ".env").items():
        if value and (
            key.startswith(("AI_", "EMBEDDING_", "RERANK_", "LANGSMITH_", "PRAXIS_LANGSMITH_"))
            or key == "PDF_LAYOUT"
        ):
            values[key] = value
    if any("\n" in value or "\r" in value or "'" in value for value in values.values()):
        raise ValueError("部署配置不能包含换行或单引号")
    target.write_text(
        "\n".join(f"{key}='{value}'" for key, value in values.items()) + "\n", encoding="utf-8"
    )
    settings.object_root.mkdir(parents=True, exist_ok=True)
    print("已生成deploy/.env.runtime（已忽略，不提交；未输出秘密）")


if __name__ == "__main__":
    main()
