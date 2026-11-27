"""Cache public feeds across API processes."""

import json
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import get_settings


async def read(key):
    url = get_settings().redis_url
    if not url:
        return None
    try:
        async with Redis.from_url(
            url.get_secret_value(), socket_timeout=1, socket_connect_timeout=1
        ) as client:
            value = await client.get("praxis:public:" + key)
            return json.loads(value) if value else None
    except (RedisError, ValueError):
        logging.getLogger(__name__).warning("Public cache unavailable")
        return None


async def write(key, value, ttl):
    url = get_settings().redis_url
    if not url:
        return
    try:
        async with Redis.from_url(
            url.get_secret_value(), socket_timeout=1, socket_connect_timeout=1
        ) as client:
            await client.set("praxis:public:" + key, json.dumps(value, default=str), ex=ttl)
    except RedisError:
        logging.getLogger(__name__).warning("Public cache unavailable")
