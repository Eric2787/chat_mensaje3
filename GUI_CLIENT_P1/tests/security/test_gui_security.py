"""Pruebas de seguridad TLS estricto y validacion de URLs del Gateway."""

from __future__ import annotations

import ssl
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.security.tls_context import build_strict_tls_context
from app.settings import Settings


def test_settings_enforces_https_and_wss_outside_loopback(tmp_path: Path) -> None:
    """Rechaza HTTP/WS plano hacia hosts no-loopback."""
    with pytest.raises(ValidationError):
        Settings(
            GATEWAY_BASE_URL="http://gateway.remote.example:8000",
            ALLOW_INSECURE_LOCAL_HTTP=True,
            LOG_DIR=tmp_path / "logs",
        )

    cfg = Settings(
        GATEWAY_BASE_URL="https://gateway.remote.example:8000",
        LOG_DIR=tmp_path / "logs",
    )
    assert cfg.GATEWAY_WS_URL == "wss://gateway.remote.example:8000/ws/chat"


def test_strict_tls_context_requires_cert_and_hostname() -> None:
    """Confirma TLS >= 1.2 con verificacion obligatoria de certificados."""
    ctx = build_strict_tls_context(None)
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True
    assert ctx.minimum_version == ssl.TLSVersion.TLSv1_2

    with pytest.raises(FileNotFoundError):
        build_strict_tls_context(Path("non_existent_ca_bundle.pem"))
