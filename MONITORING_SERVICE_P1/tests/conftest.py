"""Fixtures de prueba para MONITORING_SERVICE_P1."""

from __future__ import annotations

import secrets
from pathlib import Path

import pytest
from pydantic import SecretStr

from app.settings import Settings


@pytest.fixture()
def monitoring_settings(tmp_path: Path) -> Settings:
    """Genera Settings aislados con dos servicios simulados."""
    return Settings(
        ENVIRONMENT="test",
        LOG_DIR=tmp_path / "logs",
        SERVICE_TOKEN_SHARED_SECRET=SecretStr(secrets.token_hex(32)),
        SERVICE_TARGETS={
            "GATEWAY_SERVICE_P1": "https://gateway.internal.local:8000",
            "ENCRYPTION_SERVICE_P1": "https://crypto.internal.local:8006",
        },
        CORS_ALLOWED_ORIGINS=["https://monitoring.local:9443"],
        POLL_INTERVAL_SECONDS=1.0,
        POLL_TIMEOUT_SECONDS=1.0,
        CONSECUTIVE_FAILURES_ALERT_THRESHOLD=2,
        ERROR_RATE_THRESHOLD=0.05,
    )
