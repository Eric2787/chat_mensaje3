"""Pruebas unitarias de circuit breaker, backoff, tokens internos y logging JSON."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

import pytest

from app.clients.resilience import (
    CircuitBreaker,
    CircuitState,
    compute_backoff_with_jitter,
    is_idempotent_request,
)
from app.logging_config import configure_logging, log_event, mask_sensitive_data
from app.security.service_token import ServiceTokenMinter, verify_service_token


@pytest.mark.asyncio
async def test_circuit_breaker_lifecycle() -> None:
    """Verifica transiciones CLOSED -> OPEN -> HALF_OPEN -> CLOSED."""
    breaker = CircuitBreaker(
        service_name="USER_SERVICE_P1",
        failure_threshold=2,
        recovery_timeout_seconds=0.05,
        half_open_max_calls=1,
    )
    assert await breaker.current_state() == CircuitState.CLOSED
    allowed, _ = await breaker.allow_request()
    assert allowed is True

    await breaker.record_failure()
    assert await breaker.current_state() == CircuitState.CLOSED
    await breaker.record_failure()
    assert await breaker.current_state() == CircuitState.OPEN

    allowed_while_open, state = await breaker.allow_request()
    assert allowed_while_open is False
    assert state == CircuitState.OPEN

    await asyncio.sleep(0.07)
    allowed_half_open, state = await breaker.allow_request()
    assert allowed_half_open is True
    assert state == CircuitState.HALF_OPEN

    await breaker.record_success()
    assert await breaker.current_state() == CircuitState.CLOSED


def test_backoff_and_idempotency_rules() -> None:
    """Valida limites del backoff con jitter y deteccion de idempotencia."""
    for attempt in range(4):
        delay = compute_backoff_with_jitter(
            attempt,
            base_delay_seconds=0.1,
            max_delay_seconds=0.5,
        )
        assert 0.0 <= delay <= 0.5

    assert is_idempotent_request("GET", {}) is True
    assert is_idempotent_request("POST", {}) is False
    assert is_idempotent_request("POST", {"Idempotency-Key": "req-1"}) is True


def test_service_token_mint_and_verify(gateway_secret: str) -> None:
    """Valida emision y verificacion HMAC-SHA256 de X-Service-Token."""
    minter = ServiceTokenMinter(
        shared_secret=gateway_secret,
        issuer="GATEWAY_SERVICE_P1",
        ttl_seconds=60,
    )
    token = minter.mint(
        audience="USER_SERVICE_P1",
        actor_id="usr-42",
        actor_role="USER",
        correlation_id="corr-xyz",
    )
    claims = verify_service_token(
        token,
        shared_secret=gateway_secret,
        expected_audience="USER_SERVICE_P1",
    )
    assert claims["sub"] == "usr-42"
    assert claims["role"] == "USER"
    assert claims["cid"] == "corr-xyz"

    with pytest.raises(ValueError):
        verify_service_token(
            token,
            shared_secret=gateway_secret,
            expected_audience="AUDIT_SERVICE_P1",
        )


def test_structured_logging_14_fields_and_masking(tmp_path: Path) -> None:
    """Comprueba los 14 campos JSON obligatorios y el enmascaramiento de secretos."""
    log_dir = tmp_path / "logs"
    logger = configure_logging(
        service_name="GATEWAY_SERVICE_P1",
        log_dir=log_dir,
        log_level="INFO",
        max_bytes=65_536,
        backup_count=2,
    )
    log_event(
        logger,
        logging.INFO,
        "test_event",
        "Mensaje de prueba",
        method="POST",
        path="/api/v1/auth/login",
        status_code=200,
        duration_ms=12.34,
        result="ok",
        actor_id="usr-1",
        source_ip="127.0.0.1",
        correlation_id="cid-12345678",
        request_id="rid-12345678",
        extra_fields={"password": "not-logged-secret", "nested": {"access_token": "secret"}},
    )
    for handler in logger.handlers:
        handler.flush()

    log_lines = (log_dir / "gateway_service.log").read_text(encoding="utf-8").strip().splitlines()
    record = json.loads(log_lines[-1])
    required_keys = {
        "timestamp_utc",
        "level",
        "service_name",
        "service_instance_id",
        "event_name",
        "correlation_id",
        "request_id",
        "actor_id",
        "source_ip",
        "method",
        "path",
        "status_code",
        "duration_ms",
        "result",
    }
    assert required_keys.issubset(record.keys())
    assert record["details"]["password"] == "[REDACTED]"
    assert record["details"]["nested"]["access_token"] == "[REDACTED]"

    masked = mask_sensitive_data({"Authorization": "Bearer abc", "safe": "ok"})
    assert masked == {"Authorization": "[REDACTED]", "safe": "ok"}
