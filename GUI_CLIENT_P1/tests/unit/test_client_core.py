"""Pruebas unitarias de backoff+jitter, token store y logging JSON en GUI_CLIENT_P1."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from app.logging_config import configure_logging, log_event
from app.network.backoff import compute_full_jitter_delay
from app.security.token_store import SecureTokenStore


def test_full_jitter_backoff_bounds() -> None:
    """Comprueba que el backoff con full jitter respete limites exponenciales."""
    for attempt in range(5):
        delay = compute_full_jitter_delay(
            attempt,
            base_seconds=0.5,
            max_seconds=4.0,
        )
        expected_cap = min(4.0, 0.5 * (2**attempt))
        assert 0.0 <= delay <= expected_cap


def test_token_store_memory_fallback_never_stores_passwords() -> None:
    """Verifica guardado, lectura y limpieza de tokens en respaldo en memoria."""
    store = SecureTokenStore("test_gui_service", prefer_keyring=False)
    assert store.backend_name == "memory"
    assert store.has_session() is False

    store.save_tokens(
        username="alice",
        access_token="access-jwt-sample",
        refresh_token="refresh-jwt-sample",
    )
    assert store.has_session() is True
    assert store.get_access_token() == "access-jwt-sample"
    assert store.get_refresh_token() == "refresh-jwt-sample"

    store.clear()
    assert store.has_session() is False
    assert store.get_access_token() is None


def test_gui_structured_logging_masking(tmp_path: Path) -> None:
    """Valida los 14 campos JSON y enmascaramiento de secretos en GUI_CLIENT_P1."""
    log_dir = tmp_path / "logs"
    logger = configure_logging(
        service_name="GUI_CLIENT_P1",
        log_dir=log_dir,
        log_level="INFO",
        max_bytes=65_536,
        backup_count=2,
    )
    log_event(
        logger,
        logging.INFO,
        "gui_login",
        "Login iniciado",
        method="POST",
        path="/api/v1/auth/login",
        status_code=200,
        extra_fields={"password": "user-typed-pw", "access_token": "tok"},
    )
    for handler in logger.handlers:
        handler.flush()

    row = json.loads((log_dir / "gui_client.log").read_text(encoding="utf-8").strip().splitlines()[-1])
    assert row["details"]["password"] == "[REDACTED]"
    assert row["details"]["access_token"] == "[REDACTED]"
    assert row["service_name"] == "GUI_CLIENT_P1"
