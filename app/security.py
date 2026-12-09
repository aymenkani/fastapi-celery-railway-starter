from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, status

from app.config import load_settings


def verify_optional_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Enforce constant-time x-api-key check only when API_KEY is configured."""
    expected = load_settings().api_key
    if not expected:
        return

    provided = (x_api_key or "").strip()
    if not provided or not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing x-api-key header",
        )
