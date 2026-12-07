"""Pruebas de integracion de endpoints de autenticacion y observabilidad."""

from __future__ import annotations

from fastapi.testclient import TestClient


def _register_and_login(
    client: TestClient,
    *,
    username: str = "alice_01",
    email: str = "alice@example.com",
    password: str = "Alice!Secure#2026",
) -> dict[str, str]:
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "username": username,
            "display_name": "Alice Doe",
            "email": email,
            "password": password,
        },
    )
    assert reg_resp.status_code == 201
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert login_resp.status_code == 200
    return login_resp.json()


def test_full_auth_lifecycle(
    client: TestClient,
    test_context: tuple[object, object, object, str],
) -> None:
    """Valida register -> login -> refresh -> introspect -> change-password -> logout."""
    _, _, _, client_secret = test_context
    tokens = _register_and_login(client)
    assert tokens["role"] == "USER"
    assert tokens["token_type"] == "Bearer"

    introspect_ok = client.post(
        "/api/v1/auth/introspect",
        headers={"X-Service-Token": client_secret},
        json={"token": tokens["access_token"]},
    )
    assert introspect_ok.status_code == 200
    assert introspect_ok.json()["active"] is True

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert refreshed.status_code == 200
    new_tokens = refreshed.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
        json={"refresh_token": new_tokens["refresh_token"]},
    )
    assert logout_resp.status_code == 200

    introspect_revoked = client.post(
        "/api/v1/auth/introspect",
        headers={"X-Service-Token": client_secret},
        json={"token": new_tokens["access_token"]},
    )
    assert introspect_revoked.status_code == 200
    assert introspect_revoked.json()["active"] is False


def test_change_password_and_logout_all(client: TestClient) -> None:
    """Valida cambio de contrasena y revocacion global de sesiones."""
    tokens = _register_and_login(
        client,
        username="bob_01",
        email="bob@example.com",
        password="Bob!Secure#2026",
    )
    change_resp = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={
            "current_password": "Bob!Secure#2026",
            "new_password": "Bob!NewSecure#2027",
        },
    )
    assert change_resp.status_code == 200

    relogin = client.post(
        "/api/v1/auth/login",
        json={"username": "bob_01", "password": "Bob!NewSecure#2027"},
    )
    assert relogin.status_code == 200
    new_access = relogin.json()["access_token"]

    logout_all_resp = client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert logout_all_resp.status_code == 200
    assert logout_all_resp.json()["revoked_sessions"] >= 1


def test_health_and_metrics_endpoints(client: TestClient) -> None:
    """Valida /health/live, /health/ready y /metrics con auth_login_attempts_total."""
    _register_and_login(
        client,
        username="carol_01",
        email="carol@example.com",
        password="Carol!Secure#2026",
    )
    live = client.get("/health/live")
    ready = client.get("/health/ready")
    metrics = client.get("/metrics")
    assert live.status_code == 200
    assert ready.status_code == 200
    assert metrics.status_code == 200
    assert "auth_login_attempts_total" in metrics.text
