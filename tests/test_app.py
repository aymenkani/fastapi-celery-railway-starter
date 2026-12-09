from __future__ import annotations

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import load_settings, normalize_database_url
from app.main import create_app
from app.schemas import CreateTaskRequest
from app.security import verify_optional_api_key


def test_normalize_database_url():
    assert (
        normalize_database_url("postgres://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )


def test_load_settings_validates_required_vars_and_flower_password(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_MODE", "api")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:test@localhost:5432/railway")
    monkeypatch.setenv("REDIS_URL", "redis://default:test@localhost:6379")
    monkeypatch.setenv("PORT", "8080")
    settings = load_settings()
    assert settings.app_mode == "api"
    assert settings.port == 8080
    assert settings.sqlalchemy_database_url.startswith("postgresql+psycopg://")

    monkeypatch.setenv("APP_MODE", "flower")
    monkeypatch.setenv("FLOWER_PASS", "short")
    with pytest.raises(ValueError, match="FLOWER_PASS"):
        load_settings()

    monkeypatch.setenv("FLOWER_PASS", "a_very_strong_flower_secret_24")
    flower_settings = load_settings()
    assert flower_settings.app_mode == "flower"
    assert flower_settings.flower_user == "admin"


def test_create_task_dto_validation():
    valid = CreateTaskRequest(type="email", data={"to": "dev@example.com"}, countdown_seconds=5, max_attempts=3)
    assert valid.type == "email"
    assert valid.countdown_seconds == 5

    with pytest.raises(ValidationError):
        CreateTaskRequest(type="invalid-type", data={})  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        CreateTaskRequest(type="email", data={}, extra_field="smuggled")  # type: ignore[call-arg]


def test_optional_api_key_guard(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_MODE", "api")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:test@localhost:5432/railway")
    monkeypatch.setenv("REDIS_URL", "redis://default:test@localhost:6379")

    monkeypatch.delenv("API_KEY", raising=False)
    verify_optional_api_key(None)

    monkeypatch.setenv("API_KEY", "top-secret-api-key-123")
    with pytest.raises(HTTPException) as exc_info:
        verify_optional_api_key("wrong-key")
    assert exc_info.value.status_code == 401

    verify_optional_api_key("top-secret-api-key-123")


def test_root_and_health_endpoints(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("APP_MODE", "api")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres:test@localhost:5432/railway")
    monkeypatch.setenv("REDIS_URL", "redis://default:test@localhost:6379")
    monkeypatch.setattr("app.main.ensure_schema_with_retry", lambda: None)
    monkeypatch.setattr("app.main.ping_database", lambda: True)
    monkeypatch.setattr("app.main.ping_redis", lambda: True)
    monkeypatch.setattr(
        "app.main.get_queue_depths",
        lambda: {"default_waiting": 0, "dead_letter": 0},
    )

    test_app = create_app()
    with TestClient(test_app) as client:
        root_res = client.get("/")
        assert root_res.status_code == 200
        assert root_res.json()["mode"] == "api"
        assert root_res.headers["x-content-type-options"] == "nosniff"

        health_res = client.get("/health")
        assert health_res.status_code == 200
        body = health_res.json()
        assert body["status"] == "ok"
        assert body["checks"] == {"postgres": "up", "redis": "up"}
