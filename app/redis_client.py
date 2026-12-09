from __future__ import annotations

import json
import logging
from typing import Any

import redis

from app.config import load_settings

logger = logging.getLogger("app.redis")

DEFAULT_QUEUE_NAME = "default"
DLQ_REDIS_KEY = "celery:dlq"
MAX_DLQ_ITEMS = 1000

_client: redis.Redis | None = None


def get_redis_client() -> redis.Redis:
    global _client
    if _client is None:
        settings = load_settings()
        _client = redis.Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
            socket_timeout=5,
            health_check_interval=30,
        )
    return _client


def ping_redis() -> bool:
    return bool(get_redis_client().ping())


def push_to_dlq(record: dict[str, Any]) -> None:
    client = get_redis_client()
    pipe = client.pipeline()
    pipe.lpush(DLQ_REDIS_KEY, json.dumps(record))
    pipe.ltrim(DLQ_REDIS_KEY, 0, MAX_DLQ_ITEMS - 1)
    pipe.execute()


def list_dlq_items(limit: int = 20) -> list[dict[str, Any]]:
    client = get_redis_client()
    raw_items = client.lrange(DLQ_REDIS_KEY, 0, max(limit - 1, 0))
    parsed: list[dict[str, Any]] = []
    for raw in raw_items:
        try:
            parsed.append(json.loads(raw))
        except json.JSONDecodeError as exc:
            logger.warning("Skipping malformed DLQ entry: %s", exc)
    return parsed


def get_queue_depths() -> dict[str, int]:
    client = get_redis_client()
    return {
        "default_waiting": int(client.llen(DEFAULT_QUEUE_NAME)),
        "dead_letter": int(client.llen(DLQ_REDIS_KEY)),
    }


def close_redis() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
