from __future__ import annotations

import os

from celery import Celery

from app.redis_client import DEFAULT_QUEUE_NAME


def _get_heartbeat_interval() -> int:
    raw = os.getenv("HEARTBEAT_INTERVAL_SECONDS", "300").strip()
    try:
        val = int(raw)
        return max(30, min(val, 86400))
    except ValueError:
        return 300


_redis_url = os.getenv("REDIS_URL", "").strip() or None

celery_app = Celery(
    "fastapi_celery_starter",
    broker=_redis_url,
    backend=_redis_url,
    include=["app.tasks"],
)

celery_app.conf.update(
    task_default_queue=DEFAULT_QUEUE_NAME,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600},
    result_expires=86400,
    beat_schedule={
        "system-heartbeat": {
            "task": "app.tasks.beat_heartbeat",
            "schedule": float(_get_heartbeat_interval()),
            "options": {"queue": DEFAULT_QUEUE_NAME},
        }
    },
)
