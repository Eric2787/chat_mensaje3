"""Generacion y hashing SHA-256 de refresh tokens opacos."""

from __future__ import annotations

import hashlib
import secrets


def generate_opaque_refresh_token() -> str:
    """Genera un refresh token opaco de alta entropia (384 bits)."""
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    """Calcula el digest SHA-256 hexadecimal para almacenamiento seguro."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
