"""Calculo de reconexion exponencial con full jitter criptografico."""

from __future__ import annotations

import secrets

_SECURE_RANDOM = secrets.SystemRandom()


def compute_full_jitter_delay(
    attempt: int,
    *,
    base_seconds: float,
    max_seconds: float,
) -> float:
    """Devuelve espera aleatoria uniforme entre 0 y min(max_seconds, base * 2**attempt)."""
    safe_attempt = max(0, min(attempt, 20))
    cap = min(max_seconds, base_seconds * (2**safe_attempt))
    return _SECURE_RANDOM.uniform(0.0, cap)
