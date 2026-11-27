"""Encrypted workspace overrides shared by API and Worker on the existing data volume."""

import json
import os
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from pydantic import ValidationError

from app.config import get_settings
from app.services.ai_breakdown import AISettings
from app.services.common import fail


def location(workspace_id):
    return get_settings().object_root.resolve().parent / "model-config" / f"{workspace_id}.enc"


def cipher():
    key = get_settings().model_config_key
    if key is None:
        fail("MODEL_KEY_REQUIRED", "保存页面配置需要设置 MODEL_CONFIG_KEY", 503)
    return Fernet(key.get_secret_value().encode())


def read(workspace_id):
    path = location(workspace_id)
    try:
        encrypted = path.read_bytes()
        values = json.loads(cipher().decrypt(encrypted))
    except FileNotFoundError:
        return {"active": None, "profiles": {}}
    except (InvalidToken, ValueError):
        fail("MODEL_CONFIG_UNREADABLE", "模型配置无法解密，请核对服务端密钥或重新保存配置", 503)
    if "profiles" not in values:
        return {"active": "legacy", "profiles": {"legacy": values}}
    return values


def select_settings(workspace_id, fallback, profile_id=None):
    config = read(workspace_id)
    profile_id = config["active"] if profile_id is None else profile_id
    if profile_id in (None, "default"):
        return fallback(), "default"
    values = config["profiles"].get(profile_id)
    if values is None:
        fail("MODEL_PROFILE_MISSING", "作业使用的模型配置已删除，请重新提交", 409)
    return AISettings(**values), profile_id


def resolve(workspace_id, fallback):
    return select_settings(workspace_id, fallback)[0]


def save(workspace_id, values, *, activate=True):
    config = read(workspace_id)
    if values is None:
        config["active"] = None
        if config["profiles"]:
            write(workspace_id, config)
        return
    if not all(values.get(key) for key in ("ai_base_url", "ai_model", "ai_api_key")):
        fail("MODEL_CONFIG_INVALID", "请填写接口地址、模型名称和密钥", 422)
    try:
        configured = AISettings(
            **{key: value for key, value in values.items() if value is not None}
        )
    except ValidationError:
        fail("MODEL_CONFIG_INVALID", "模型配置不完整", 422)
    profile_id = uuid4().hex
    config["profiles"][profile_id] = {
        "ai_base_url": configured.ai_base_url,
        "ai_model": configured.ai_model,
        "ai_api_key": configured.ai_api_key.get_secret_value(),
        "ai_max_output_tokens": configured.ai_max_output_tokens,
        **{
            key: str(value)
            for key, value in values.items()
            if key
            in {"ai_daily_cost_limit", "ai_input_price_per_million", "ai_output_price_per_million"}
            and value is not None
        },
    }
    if activate:
        config["active"] = profile_id
    write(workspace_id, config)


def write(workspace_id, config):
    path = location(workspace_id)
    encrypted = cipher().encrypt(json.dumps(config).encode())
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(encrypted)
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
