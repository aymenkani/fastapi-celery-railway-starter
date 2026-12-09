from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

AllowedTaskType = Literal["email", "report", "webhook", "fail-demo"]
AllowedTaskStatus = Literal["queued", "active", "retrying", "completed", "dead_letter"]
AllowedTaskSource = Literal["api", "beat"]


class CreateTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: AllowedTaskType = Field(
        ...,
        examples=["email"],
        description='Task type to execute. Use "fail-demo" to test exponential retries and Dead-Letter Queue routing.',
    )
    data: dict[str, Any] = Field(
        default_factory=dict,
        examples=[{"to": "dev@example.com", "subject": "Welcome!"}],
        description="JSON payload passed to the Celery worker.",
    )
    countdown_seconds: int = Field(
        default=0,
        ge=0,
        le=86400,
        description="Optional delay in seconds before the worker executes this task.",
    )
    max_attempts: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="Optional max execution attempts before routing to the Dead-Letter Queue.",
    )


class TaskRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    queue_name: str
    source: str
    task_name: str
    celery_task_id: str
    idempotency_key: str | None
    status: str
    attempts: int
    max_attempts: int
    payload: dict[str, Any]
    result: dict[str, Any] | None
    error_message: str | None
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None


class EnqueueTaskResponse(BaseModel):
    task: TaskRunResponse
    replayed: bool


class ListTasksResponse(BaseModel):
    items: list[TaskRunResponse]
    limit: int
    offset: int


class TaskStatsResponse(BaseModel):
    queues: dict[str, int]
    status_counts: dict[str, int]
    recent_dlq: list[dict[str, Any]]
