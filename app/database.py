from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Index, Integer, String, Text, create_engine, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import load_settings

logger = logging.getLogger("app.database")


class Base(DeclarativeBase):
    pass


class TaskRun(Base):
    __tablename__ = "task_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    queue_name: Mapped[str] = mapped_column(String(64), nullable=False, default="default")
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="api")
    task_name: Mapped[str] = mapped_column(String(64), nullable=False)
    celery_task_id: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("task_runs_status_created_idx", "status", "created_at"),
        Index("task_runs_source_created_idx", "source", "created_at"),
    )


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = load_settings()
        if not settings.sqlalchemy_database_url:
            raise RuntimeError("DATABASE_URL is not configured")
        _engine = create_engine(
            settings.sqlalchemy_database_url,
            pool_size=10,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=1800,
            connect_args={"connect_timeout": 10},
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _session_factory


def ensure_schema_with_retry(max_attempts: int = 15) -> None:
    """Create database tables with backoff retry to survive multi-service Railway cold boots."""
    engine = get_engine()
    for attempt in range(1, max_attempts + 1):
        try:
            Base.metadata.create_all(bind=engine)
            logger.info("PostgreSQL schema verified (task_runs ready)")
            return
        except Exception as exc:
            if attempt == max_attempts:
                logger.error("PostgreSQL initialization failed after %d attempts: %s", max_attempts, exc)
                raise
            delay = min(attempt, 3)
            logger.warning(
                "PostgreSQL not ready (attempt %d/%d): %s. Retrying in %ds...",
                attempt,
                max_attempts,
                exc,
                delay,
            )
            time.sleep(delay)


def ping_database() -> bool:
    engine = get_engine()
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1"))
        return result.scalar() == 1


def dispose_engine() -> None:
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _session_factory = None
