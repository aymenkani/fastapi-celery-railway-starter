from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import desc, func, select

from app.celery_app import celery_app
from app.config import load_settings
from app.database import (
    TaskRun,
    dispose_engine,
    ensure_schema_with_retry,
    get_session_factory,
    ping_database,
)
from app.redis_client import (
    DEFAULT_QUEUE_NAME,
    close_redis,
    get_queue_depths,
    list_dlq_items,
    ping_redis,
)
from app.schemas import (
    AllowedTaskSource,
    AllowedTaskStatus,
    CreateTaskRequest,
    EnqueueTaskResponse,
    ListTasksResponse,
    TaskRunResponse,
    TaskStatsResponse,
)
from app.security import verify_optional_api_key

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("app.main")
_STARTED_AT = time.monotonic()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = load_settings()
    ensure_schema_with_retry()
    logger.info(
        "FastAPI API ready on port %d (Swagger: /docs, Health: /health, Tasks: /api/v1/tasks)",
        settings.port,
    )
    try:
        yield
    finally:
        logger.info("Shutting down API connections...")
        close_redis()
        dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="FastAPI + Celery + Beat + Flower + PostgreSQL + Redis Starter",
        description=(
            "Production-ready 6-service Railway starter with FastAPI, Celery Worker, Celery Beat, "
            "Flower dashboard, PostgreSQL (SQLAlchemy 2 + psycopg3) job auditing, idempotency keys, "
            "exponential retries, and Dead-Letter Queue routing."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )

    cors_raw = (
        tuple(o.strip() for o in (load_settings_cors_origins_safe()))
    )
    if cors_raw:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(cors_raw),
            allow_credentials=True,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Content-Type", "x-api-key", "idempotency-key"],
        )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/", tags=["Health"], summary="Service overview and quick links")
    def root() -> dict[str, Any]:
        return {
            "name": "FastAPI + Celery + Beat + Flower + PostgreSQL + Redis Starter",
            "mode": "api",
            "endpoints": {
                "health": "/health",
                "swagger": "/docs",
                "enqueueTask": "POST /api/v1/tasks",
                "listTasks": "GET /api/v1/tasks",
                "taskStats": "GET /api/v1/tasks/stats/summary",
                "getTask": "GET /api/v1/tasks/{task_id}",
            },
        }

    @app.get("/health", tags=["Health"], summary="Readiness probe checking PostgreSQL and Redis")
    def health() -> dict[str, Any]:
        try:
            postgres_ok = ping_database()
            redis_ok = ping_redis()
            queues = get_queue_depths()
            if not postgres_ok or not redis_ok:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={"status": "degraded", "postgres_ok": postgres_ok, "redis_ok": redis_ok},
                )
            return {
                "status": "ok",
                "uptime_seconds": int(time.monotonic() - _STARTED_AT),
                "checks": {"postgres": "up", "redis": "up"},
                "queues": queues,
            }
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Health check failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"status": "error", "message": "Health check failed"},
            ) from exc

    @app.post(
        "/api/v1/tasks",
        tags=["Tasks"],
        status_code=status.HTTP_202_ACCEPTED,
        response_model=EnqueueTaskResponse,
        dependencies=[Depends(verify_optional_api_key)],
        summary="Enqueue a background task into Celery and persist its audit record in PostgreSQL",
    )
    def enqueue_task(
        body: CreateTaskRequest,
        idempotency_key: str | None = Header(default=None, alias="idempotency-key"),
    ) -> EnqueueTaskResponse:
        settings = load_settings()
        clean_key = idempotency_key.strip() if idempotency_key and idempotency_key.strip() else None
        effective_max = body.max_attempts or settings.job_max_attempts

        session_factory = get_session_factory()
        with session_factory() as session:
            if clean_key:
                existing = session.scalar(
                    select(TaskRun).where(TaskRun.idempotency_key == clean_key).limit(1)
                )
                if existing is not None:
                    return EnqueueTaskResponse(
                        task=TaskRunResponse.model_validate(existing),
                        replayed=True,
                    )

            task_run_id = str(uuid.uuid4())
            created = TaskRun(
                id=task_run_id,
                queue_name=DEFAULT_QUEUE_NAME,
                source="api",
                task_name=body.type,
                celery_task_id=task_run_id,
                idempotency_key=clean_key,
                status="queued",
                attempts=0,
                max_attempts=effective_max,
                payload=body.data,
            )
            # Persist audit row BEFORE enqueueing so a fast worker never races ahead of INSERT
            session.add(created)
            session.commit()
            session.refresh(created)

        try:
            celery_app.send_task(
                "app.tasks.process_task",
                args=[task_run_id, body.type, body.data, effective_max],
                task_id=task_run_id,
                queue=DEFAULT_QUEUE_NAME,
                countdown=body.countdown_seconds or None,
            )
        except Exception as exc:
            logger.error("Failed to enqueue task %s to Redis broker: %s", task_run_id, exc)
            try:
                with session_factory() as cleanup_session:
                    row = cleanup_session.get(TaskRun, task_run_id)
                    if row is not None:
                        cleanup_session.delete(row)
                        cleanup_session.commit()
            except Exception as cleanup_exc:
                logger.error("Failed to clean up orphaned task_runs row %s: %s", task_run_id, cleanup_exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Task broker temporarily unavailable; please retry.",
            ) from exc

        return EnqueueTaskResponse(task=TaskRunResponse.model_validate(created), replayed=False)

    @app.get(
        "/api/v1/tasks",
        tags=["Tasks"],
        response_model=ListTasksResponse,
        summary="List paginated task execution history from PostgreSQL",
    )
    def list_tasks(
        task_status: AllowedTaskStatus | None = Query(default=None, alias="status"),
        source: AllowedTaskSource | None = Query(default=None),
        limit: int = Query(default=20, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> ListTasksResponse:
        session_factory = get_session_factory()
        with session_factory() as session:
            stmt = select(TaskRun)
            if task_status:
                stmt = stmt.where(TaskRun.status == task_status)
            if source:
                stmt = stmt.where(TaskRun.source == source)
            rows = session.scalars(
                stmt.order_by(desc(TaskRun.created_at)).limit(limit).offset(offset)
            ).all()

        return ListTasksResponse(
            items=[TaskRunResponse.model_validate(row) for row in rows],
            limit=limit,
            offset=offset,
        )

    @app.get(
        "/api/v1/tasks/stats/summary",
        tags=["Tasks"],
        response_model=TaskStatsResponse,
        summary="Live Redis queue depths, PostgreSQL status breakdown, and recent Dead-Letter Queue entries",
    )
    def task_stats() -> TaskStatsResponse:
        queues = get_queue_depths()
        recent_dlq = list_dlq_items(limit=10)

        session_factory = get_session_factory()
        with session_factory() as session:
            rows = session.execute(
                select(TaskRun.status, func.count(TaskRun.id)).group_by(TaskRun.status)
            ).all()
        status_counts = {str(st): int(cnt) for st, cnt in rows}

        return TaskStatsResponse(
            queues=queues,
            status_counts=status_counts,
            recent_dlq=recent_dlq,
        )

    @app.get(
        "/api/v1/tasks/{task_id}",
        tags=["Tasks"],
        response_model=TaskRunResponse,
        summary="Inspect a single task execution record by UUID",
    )
    def get_task(task_id: str) -> TaskRunResponse:
        try:
            uuid.UUID(task_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="task_id must be a valid UUID",
            ) from exc

        session_factory = get_session_factory()
        with session_factory() as session:
            row = session.get(TaskRun, task_id)
            if row is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Task run {task_id} not found",
                )
            return TaskRunResponse.model_validate(row)

    return app


def load_settings_cors_origins_safe() -> tuple[str, ...]:
    import os

    raw = os.getenv("CORS_ORIGINS", "")
    return tuple(origin.strip() for origin in raw.split(",") if origin.strip())


app = create_app()
