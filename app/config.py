from __future__ import annotations

import os
from dataclasses import dataclass

VALID_APP_MODES = ("api", "worker", "beat", "flower")


def normalize_database_url(raw_url: str) -> str:
    """Convert standard postgres:// or postgresql:// URLs to SQLAlchemy psycopg3 driver URL."""
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def _require_env(name: str) -> str:
    val = os.getenv(name, "").strip()
    if not val:
        raise ValueError(f"Missing required environment variable: {name}")
    return val


def _parse_int(name: str, default: int, min_val: int, max_val: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        parsed = int(raw)
    except ValueError:
        return default
    if parsed < min_val:
        return default
    return min(parsed, max_val)


@dataclass(frozen=True)
class Settings:
    app_mode: str
    port: int
    database_url: str
    sqlalchemy_database_url: str
    redis_url: str
    flower_user: str
    flower_pass: str
    api_key: str
    worker_concurrency: int
    job_max_attempts: int
    heartbeat_interval_seconds: int
    cors_origins: tuple[str, ...]


def load_settings() -> Settings:
    raw_mode = os.getenv("APP_MODE", "api").strip().lower()
    if raw_mode not in VALID_APP_MODES:
        raise ValueError(
            f'Invalid APP_MODE "{raw_mode}". Expected one of: {", ".join(VALID_APP_MODES)}.'
        )

    redis_url = _require_env("REDIS_URL")

    # Flower only needs Redis; API, Worker, and Beat require PostgreSQL as well
    if raw_mode == "flower":
        database_url = os.getenv("DATABASE_URL", "").strip()
    else:
        database_url = _require_env("DATABASE_URL")

    flower_user = os.getenv("FLOWER_USER", "admin").strip() or "admin"
    flower_pass = os.getenv("FLOWER_PASS", "").strip()
    if raw_mode == "flower" and len(flower_pass) < 12:
        raise ValueError(
            "FLOWER_PASS must be set and at least 12 characters long when APP_MODE=flower."
        )

    default_port = 5555 if raw_mode == "flower" else 8000
    port = _parse_int("PORT", default=default_port, min_val=1, max_val=65535)

    raw_cors = os.getenv("CORS_ORIGINS", "")
    cors_origins = tuple(origin.strip() for origin in raw_cors.split(",") if origin.strip())

    return Settings(
        app_mode=raw_mode,
        port=port,
        database_url=database_url,
        sqlalchemy_database_url=normalize_database_url(database_url) if database_url else "",
        redis_url=redis_url,
        flower_user=flower_user,
        flower_pass=flower_pass,
        api_key=os.getenv("API_KEY", "").strip(),
        worker_concurrency=_parse_int("WORKER_CONCURRENCY", default=4, min_val=1, max_val=64),
        job_max_attempts=_parse_int("JOB_MAX_ATTEMPTS", default=3, min_val=1, max_val=10),
        heartbeat_interval_seconds=_parse_int(
            "HEARTBEAT_INTERVAL_SECONDS", default=300, min_val=30, max_val=86400
        ),
        cors_origins=cors_origins,
    )
