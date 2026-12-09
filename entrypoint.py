from __future__ import annotations

import logging
import os
import sys

from app.config import load_settings
from app.database import ensure_schema_with_retry

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("entrypoint")


def main() -> None:
    settings = load_settings()
    mode = settings.app_mode
    logger.info("Booting fastapi-celery-railway-starter in APP_MODE=%s", mode)

    if mode == "api":
        # Exec uvicorn directly so PID 1 receives Railway SIGTERM signals cleanly
        args = [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(settings.port),
            "--proxy-headers",
            "--forwarded-allow-ips",
            "*",
        ]
        os.execvp(args[0], args)

    if mode == "worker":
        ensure_schema_with_retry()
        args = [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.celery_app:celery_app",
            "worker",
            "--loglevel=info",
            f"--concurrency={settings.worker_concurrency}",
            "-Q",
            "default",
        ]
        os.execvp(args[0], args)

    if mode == "beat":
        ensure_schema_with_retry()
        args = [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.celery_app:celery_app",
            "beat",
            "--loglevel=info",
            "--schedule=/tmp/celerybeat-schedule",
        ]
        os.execvp(args[0], args)

    if mode == "flower":
        # Pass credentials via env var so FLOWER_PASS is never exposed in process argv
        os.environ["FLOWER_BASIC_AUTH"] = f"{settings.flower_user}:{settings.flower_pass}"
        args = [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "app.celery_app:celery_app",
            "flower",
            "--address=0.0.0.0",
            f"--port={settings.port}",
        ]
        os.execvp(args[0], args)

    raise ValueError(f"Unsupported APP_MODE: {mode}")


if __name__ == "__main__":
    main()
