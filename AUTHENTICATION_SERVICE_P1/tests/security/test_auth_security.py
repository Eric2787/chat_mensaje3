"""Pruebas de seguridad: reuso de refresh token, lockout, rate limit y RBAC."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_refresh_token_reuse_revokes_entire_family(
    client: TestClient,
    test_context: tuple[object, object, object, str],
) -> None:
    """El reuso de un refresh token consumido debe revocar toda la familia (401)."""
    _, _, _, client_secret = test_context
    client.post(
        "/api/v1/auth/register",
        json={
            "username": "reuse_user",
            "display_name": "Reuse User",
            "email": "reuse@example.com",
            "password": "Reuse!Secure#2026",
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "reuse_user", "password": "Reuse!Secure#2026"},
    ).json()
    first_refresh = login["refresh_token"]

    rotated = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert rotated.status_code == 200
    second_refresh = rotated.json()["refresh_token"]

    replay = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "REFRESH_TOKEN_REUSE_DETECTED"

    after_revocation = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_refresh},
    )
    assert after_revocation.status_code == 401

    introspect = client.post(
        "/api/v1/auth/introspect",
        headers={"X-Service-Token": client_secret},
        json={"token": rotated.json()["access_token"]},
    )
    assert introspect.status_code == 200
    assert introspect.json()["active"] is False


def test_account_lockout_after_five_failed_attempts(client: TestClient) -> None:
    """Cinco intentos fallidos consecutivos bloquean la cuenta (423 ACCOUNT_LOCKED)."""
    client.post(
        "/api/v1/auth/register",
        json={
            "username": "lock_user",
            "display_name": "Lock User",
            "email": "lock@example.com",
            "password": "Lock!Secure#2026",
        },
    )
    for attempt in range(4):
        resp = client.post(
            "/api/v1/auth/login",
            json={"username": "lock_user", "password": f"WrongPass!{attempt}"},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "INVALID_CREDENTIALS"

    fifth = client.post(
        "/api/v1/auth/login",
        json={"username": "lock_user", "password": "WrongPass!5"},
    )
    assert fifth.status_code == 423
    assert fifth.json()["error"]["code"] == "ACCOUNT_LOCKED"

    even_valid = client.post(
        "/api/v1/auth/login",
        json={"username": "lock_user", "password": "Lock!Secure#2026"},
    )
    assert even_valid.status_code == 423
    assert even_valid.json()["error"]["code"] == "ACCOUNT_LOCKED"


def test_introspect_requires_valid_service_token(client: TestClient) -> None:
    """Rechaza /introspect sin X-Service-Token valido."""
    resp = client.post(
        "/api/v1/auth/introspect",
        json={"token": "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0.signature"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED_SERVICE"


def test_register_ignores_privilege_escalation_attempt(client: TestClient) -> None:
    """El registro publico siempre asigna rol USER sin permitir escalacion a ADMIN."""
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "username": "esc_user",
            "display_name": "Escalation Attempt",
            "email": "esc@example.com",
            "password": "Esc!Secure#2026",
            "role": "ADMIN",
        },
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "USER"
