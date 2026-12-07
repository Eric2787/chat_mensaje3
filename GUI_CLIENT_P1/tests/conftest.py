"""Fixtures headless de prueba para GUI_CLIENT_P1."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.settings import Settings


@pytest.fixture()
def gui_settings(tmp_path: Path) -> Settings:
    """Devuelve Settings de prueba en modo headless con HTTPS estricto hacia Gateway."""
    return Settings(
        ENVIRONMENT="test",
        GATEWAY_BASE_URL="https://gateway.test.local:8000",
        LOG_DIR=tmp_path / "logs",
        KEYRING_SERVICE_NAME="chat_distribuido_p1_test",
        HEADLESS_MODE=True,
    )
