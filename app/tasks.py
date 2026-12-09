from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from celery import Task

from app.celery_app import celery_app
from app.config import load_settings
from app.database import TaskRun, get_session_factory
from app.redis_client import DEFAULT_QUEUE_NAME, push_to_dlq

logger = logging.getLogger("app.tasks")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _update_task_run(task_run_id: str, **fields: Any) -> None:
    session_factory = get_session_factory()
    with session_factory() as session:
        row = session.get(TaskRun, task_run_id)
        if row is None:
            logger.warning("TaskRun %s not found during status update", task_run_id)
            return
        for key, value in fields.items():
            setattr(row, key, value)
        row.updated_at = _utcnow()
        session.commit()


@celery_app.task(bind=True, name="app.tasks.process_task", queue=DEFAULT_QUEUE_NAME)
def process_task(
    self: Task,
    task_run_id: str,
    task_type: str,
    payload: dict[str, Any],
    max_attempts: int | None = None,
) -> dict[str, Any]:
    settings = load_settings()
    effective_max = max_attempts or settings.job_max_attempts
    attempt_number = int(self.request.retries) + 1

    _update_task_run(
        task_run_id,
        status="active",
        attempts=attempt_number,
    )

    started_at = time.monotonic()

    try:
        if task_type == "email":
            time.sleep(0.25)
            result = {
                "delivered": True,
                "recipient": payload.get("to") if isinstance(payload.get("to"), str) else "demo@example.com",
                "duration_ms": int((time.monotonic() - started_at) * 1000),
            }
        elif task_type == "report":
            time.sleep(0.6)
            result = {
                "generated": True,
                "format": payload.get("format") if isinstance(payload.get("format"), str) else "pdf",
                "rows_processed": 1250,
                "duration_ms": int((time.monotonic() - started_at) * 1000),
            }
        elif task_type == "webhook":
            time.sleep(0.35)
            result = {
                "dispatched": True,
                "event": payload.get("event") if isinstance(payload.get("event"), str) else "order.created",
                "duration_ms": int((time.monotonic() - started_at) * 1000),
            }
        elif task_type == "fail-demo":
            time.sleep(0.15)
            raise RuntimeError(f"Simulated transient failure on attempt {attempt_number}/{effective_max}")
        else:
            raise ValueError(f"Unsupported task type: {task_type}")

        _update_task_run(
            task_run_id,
            status="completed",
            attempts=attempt_number,
            result=result,
            error_message=None,
            completed_at=_utcnow(),
        )
        logger.info("Task %s (%s) completed on attempt %d", task_run_id, task_type, attempt_number)
        return result

    except Exception as exc:
        error_text = str(exc)[:1000]
        if attempt_number < effective_max:
            countdown = min(2**attempt_number, 30)
            _update_task_run(
                task_run_id,
                status="retrying",
                attempts=attempt_number,
                error_message=error_text,
            )
            logger.warning(
                "Task %s (%s) failed on attempt %d/%d; retrying in %ds: %s",
                task_run_id,
                task_type,
                attempt_number,
                effective_max,
                countdown,
                error_text,
            )
            raise self.retry(exc=exc, countdown=countdown, max_retries=effective_max - 1)

        failed_at = _utcnow()
        _update_task_run(
            task_run_id,
            status="dead_letter",
            attempts=attempt_number,
            error_message=error_text,
            completed_at=failed_at,
        )
        push_to_dlq(
            {
                "task_run_id": task_run_id,
                "celery_task_id": str(self.request.id or task_run_id),
                "task_type": task_type,
                "payload": payload,
                "attempts": attempt_number,
                "error_message": error_text,
                "failed_at": failed_at.isoformat(),
            }
        )
        logger.error("Task %s (%s) exhausted retries and routed to DLQ", task_run_id, task_type)
        raise


@celery_app.task(bind=True, name="app.tasks.beat_heartbeat", queue=DEFAULT_QUEUE_NAME)
def beat_heartbeat(self: Task) -> dict[str, Any]:
    """Periodic task scheduled by Celery Beat to demonstrate recurring execution & DB audit logging."""
    now = _utcnow()
    task_run_id = str(uuid.uuid4())
    celery_id = str(self.request.id or task_run_id)
    result = {"heartbeat": "ok", "executed_at": now.isoformat()}

    session_factory = get_session_factory()
    with session_factory() as session:
        session.add(
            TaskRun(
                id=task_run_id,
                queue_name=DEFAULT_QUEUE_NAME,
                source="beat",
                task_name="heartbeat",
                celery_task_id=celery_id,
                idempotency_key=None,
                status="completed",
                attempts=1,
                max_attempts=1,
                payload={"scheduled_by": "celery-beat"},
                result=result,
                error_message=None,
                created_at=now,
                updated_at=now,
                completed_at=now,
            )
        )
        session.commit()

    logger.info("Celery Beat heartbeat recorded (task_run_id=%s)", task_run_id)
    return result
