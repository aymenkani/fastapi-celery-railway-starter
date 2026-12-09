# Deploy and Host FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis on Railway

FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis is a production-ready 6-service Python backend starter built with Python 3.12, FastAPI, Celery 5, Celery Beat, Flower, SQLAlchemy 2, psycopg 3, PostgreSQL 18, and Redis 8. It deploys in one click with zero required inputs, auto-generated secrets, isolated API/Worker/Beat/Flower containers, Dead-Letter Queue routing, and OpenAPI Swagger docs.

## About Hosting FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis

Hosting FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis on Railway provisions a complete asynchronous Python infrastructure stack over Railway private networking: an HTTP FastAPI service (`APP_MODE=api`), an independently scalable Celery Worker pool (`APP_MODE=worker`), a dedicated single-instance Celery Beat scheduler (`APP_MODE=beat`), a Basic-Auth-protected Flower monitoring dashboard (`APP_MODE=flower`), managed PostgreSQL 18 for persistent task audit history (`task_runs`), and managed Redis 8 as the Celery broker, result backend, and Dead-Letter Queue (`celery:dlq`). Every deployment automatically generates a unique `FLOWER_PASS` along with database and Redis credentials so you can enqueue test tasks in `/docs`, inspect periodic Beat heartbeats, and monitor live workers in Flower within 60 seconds.

## Common Use Cases

- **Production AI & Data Ingestion Pipelines:** Offload LLM calls, document chunking, video/image processing, email sending, and webhook delivery out of FastAPI requests into horizontally scalable Celery workers.
- **Scheduled Cron & Recurring Jobs with Audit History:** Run periodic billing, cleanup, sync, or report jobs via Celery Beat while persisting every run (`queued`, `active`, `retrying`, `completed`, `dead_letter`) in PostgreSQL with `Idempotency-Key` deduplication.
- **Observable Python Microservices:** Monitor live worker concurrency, task latency, retries, and failures in Flower while keeping `api`, `worker`, `beat`, and `flower` cleanly isolated in non-root Python 3.12 containers.

## Dependencies for FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis Hosting

- **PostgreSQL 18:** Managed Railway database with persistent volume storing `task_runs` execution records, Beat heartbeats, and idempotency keys via SQLAlchemy 2 + psycopg 3.
- **Redis 8:** Managed Railway Redis with persistent volume serving as the Celery message broker, result backend, and Dead-Letter Queue (`celery:dlq`).
- **Python 3.12 (Multi-Stage Non-Root Docker):** Runs `api`, `worker`, `beat`, and `flower` from a single repository via `APP_MODE`.

### Deployment Dependencies

- [Source Code Repository on GitHub](https://github.com/aymenkani/fastapi-celery-railway-starter)
- [Free Open-Source Pre-Ship Security Scanner (`npx ai-code-audit-lite scan .`)](https://github.com/aymenkani/ai-code-audit-lite)

### Implementation Details

Once deployed, open your two public Railway domains:
- **`api` service — `GET /docs`** — Interactive OpenAPI Swagger UI to enqueue test tasks (`email`, `report`, `webhook`, or `fail-demo` to see exponential backoff retries and Dead-Letter Queue routing).
- **`api` service — `GET /health`** — Live PostgreSQL + Redis readiness probe and queue depth counters.
- **`api` service — `GET /api/v1/tasks?source=beat`** — Inspect periodic Celery Beat heartbeat executions persisted in PostgreSQL.
- **`flower` service — Public URL** — Real-time Celery worker & task monitor protected by HTTP Basic Auth (`FLOWER_USER` / `FLOWER_PASS` from your `flower` service variables).

**Extending this backend with Claude Code, Cursor, or Codex?**
- [AI Code Auditing & Full-Stack Security: 13 Production Agent Skills ($15)](https://aymenkani.gumroad.com/l/ai-security-auditing-agent-skills) — 39 AppSec playbooks for auditing AI-generated PRs, LLM/RAG isolation, BOLA/IDOR, Auth/JWT, SSRF, Docker & CI/CD.
- [Autonomous Backend Architect: 15 Production Agent Skills ($6)](https://aymenkani.gumroad.com/l/agent-skills-nodejs-nestjs-enterprise) — 58 deep playbooks covering distributed queues, Dead-Letter Queues, ACID transactions, Redis rate limiting, circuit breakers & OpenTelemetry.
- [The Autonomous Engineering & Security Suite (3-in-1 — $19, $37 Value)](https://aymenkani.gumroad.com/l/autonomous-engineering-security-suite) — All 28 Production Agent Skills + 4-Hour AI-Era Code Auditing Video Course & 12 Visual PDFs.

## Why Deploy FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis on Railway?

Railway is a singular platform to deploy your infrastructure stack. Railway will host your infrastructure so you don't have to deal with configuration, while allowing you to vertically and horizontally scale it.

By deploying FastAPI + Celery Worker + Beat + Flower + PostgreSQL + Redis on Railway, you are one step closer to supporting a complete full-stack application with minimal burden. Host your servers, databases, AI agents, and more on Railway.
