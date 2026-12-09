# FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis (Railway Starter)

[![Deploy on Railway](https://railway.com/button.svg)](https://railway.com/deploy/fastapi-celery-worker-beat-flower-postgr?referralCode=2psx_t)

Production-ready **6-service Python backend starter** designed for one-click deployment on [Railway](https://railway.com) with zero required configuration inputs.

## Architecture (Single Repo, 4 Runtime Modes + 2 Managed Datastores)

```text
                ┌──────────────────────────┐
                │   api  (APP_MODE=api)    │  Public HTTP (/docs, /health, /api/v1/tasks)
                └──────────┬───────────────┘
                           │
         ┌─────────────────┼─────────────────┐
         ▼                                   ▼
┌────────────────────┐             ┌────────────────────┐
│  PostgreSQL 18     │             │      Redis 8       │
│  (task_runs audit  │             │  (Celery broker,   │
│   & idempotency)   │             │   backend & DLQ)   │
└─────────▲──────────┘             └─────────▲──────────┘
          │                                  │
  ┌───────┴───────────────┬──────────────────┼───────────────┐
  │                       │                  │               │
┌─┴───────────────────┐ ┌─┴──────────────┐ ┌─┴─────────────┐ │
│ worker              │ │ beat           │ │ flower        │ │
│ (APP_MODE=worker)   │ │ (APP_MODE=beat)│ │ (APP_MODE=    │ │
│ Celery worker pool  │ │ Periodic cron  │ │  flower)      │ │
│ (-Q default)        │ │ heartbeat job  │ │ Public Auth UI│ │
└─────────────────────┘ └────────────────┘ └───────────────┘ │
```

## Key Production Features

- **Isolated 6-Service Architecture:** Separate `api`, `worker`, `beat`, and `flower` containers from one multi-stage non-root Python 3.12 Docker image (`entrypoint.py` uses `os.execvp` so PID 1 handles Railway `SIGTERM` draining cleanly).
- **Database-First Enqueue + `Idempotency-Key`:** Inserts the PostgreSQL `task_runs` record via SQLAlchemy 2.0 + `psycopg` v3 *before* calling `celery_app.send_task()`, preventing fast workers from racing ahead of the `INSERT` and cleaning up orphaned rows if Redis is unavailable.
- **Exponential Retries + Dead-Letter Queue (`celery:dlq`):** Tracks `queued -> active -> retrying -> completed | dead_letter` in PostgreSQL, retries with capped exponential backoff, and routes exhausted tasks to a bounded Redis Dead-Letter Queue.
- **Periodic Scheduler Out of the Box (`beat`):** Celery Beat schedules `app.tasks.beat_heartbeat` every `HEARTBEAT_INTERVAL_SECONDS` (default `300s`) and records each run in `task_runs` (`source="beat"`).
- **Password-Protected Flower Dashboard (`flower`):** Protected via `FLOWER_BASIC_AUTH` (environment variable so credentials never appear in `ps` argv) with auto-generated 24-character `${{secret(24)}}` on Railway.
- **Cold-Start Resilience:** Automatic PostgreSQL startup retry loop (`ensure_schema_with_retry`) so simultaneous multi-service Railway boots never crash while Postgres initializes.

## API Endpoints (`api` service)

| Method & Path | Description |
| --- | --- |
| `GET /` | Service overview and endpoint map |
| `GET /health` | Live PostgreSQL + Redis readiness probe + queue depths |
| `GET /docs` | Interactive OpenAPI Swagger UI |
| `POST /api/v1/tasks` | Enqueue `email`, `report`, `webhook`, or `fail-demo` (supports `idempotency-key`, `countdown_seconds`, `max_attempts`, optional `x-api-key`) |
| `GET /api/v1/tasks` | Paginated PostgreSQL execution history (`?status=...&source=api\|beat&limit=20&offset=0`) |
| `GET /api/v1/tasks/stats/summary` | Live Redis queue depths, PostgreSQL status breakdown, and recent DLQ entries |
| `GET /api/v1/tasks/{task_id}` | Inspect a single task execution record by UUID |

## Local Development & Tests

```bash
uv venv --python 3.12
source .venv/bin/activate
uv pip install -e ".[dev]"
pytest -v
```

Run services locally (requires local Postgres & Redis):

```bash
cp .env.example .env
APP_MODE=api python entrypoint.py
APP_MODE=worker python entrypoint.py
APP_MODE=beat python entrypoint.py
APP_MODE=flower python entrypoint.py
```

## License

MIT
