"""Pruebas de seguridad: anti-IDOR, privacidad, bloqueos y rechazo de credenciales."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.domain.value_objects.role import Role
from tests.conftest import make_test_jwt


def test_anti_idor_and_admin_activation_controls(
    client: TestClient,
    test_context: dict[str, Any],
) -> None:
    """Impide crear o activar/desactivar cuentas de terceros sin rol ADMIN."""
    priv = test_context["private_key"]
    attacker_token = make_test_jwt(priv, user_id="user-attacker", role=Role.USER)
    victim_token = make_test_jwt(priv, user_id="user-victim", role=Role.USER)
    admin_token = make_test_jwt(priv, user_id="user-admin", role=Role.ADMIN)

    idor_create = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {attacker_token}"},
        json={
            "user_id": "user-victim",
            "username": "victim",
            "display_name": "Victim",
            "email": "victim@example.com",
        },
    )
    assert idor_create.status_code == 403
    assert idor_create.json()["error"]["code"] == "FORBIDDEN_ACCESS"

    client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {victim_token}"},
        json={
            "username": "victim",
            "display_name": "Victim",
            "email": "victim@example.com",
        },
    )

    idor_deactivate = client.patch(
        "/api/v1/users/user-victim/activation",
        headers={"Authorization": f"Bearer {attacker_token}"},
        json={"is_active": False},
    )
    assert idor_deactivate.status_code == 403
    assert idor_deactivate.json()["error"]["code"] == "FORBIDDEN_ACCESS"

    admin_deactivate = client.patch(
        "/api/v1/users/user-victim/activation",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False},
    )
    assert admin_deactivate.status_code == 200
    assert admin_deactivate.json()["is_active"] is False

    self_reactivate = client.patch(
        "/api/v1/users/user-victim/activation",
        headers={"Authorization": f"Bearer {victim_token}"},
        json={"is_active": True},
    )
    assert self_reactivate.status_code == 200
    assert self_reactivate.json()["is_active"] is True


def test_privacy_searchable_and_blocking_enforcement(
    client: TestClient,
    test_context: dict[str, Any],
) -> None:
    """Valida que perfiles no buscables y bloqueos restrinjan acceso y busqueda."""
    priv = test_context["private_key"]
    alice_token = make_test_jwt(priv, user_id="user-alice", role=Role.USER)
    bob_token = make_test_jwt(priv, user_id="user-bob", role=Role.USER)

    client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={
            "username": "alice_priv",
            "display_name": "Alice Priv",
            "email": "alicep@example.com",
            "privacy_searchable": False,
            "privacy_show_status": False,
        },
    )
    client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {bob_token}"},
        json={
            "username": "bob_viewer",
            "display_name": "Bob Viewer",
            "email": "bobv@example.com",
        },
    )

    search_hidden = client.get(
        "/api/v1/users/search?q=alice_priv",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert search_hidden.status_code == 200
    assert search_hidden.json()["count"] == 0

    direct_view_denied = client.get(
        "/api/v1/users/user-alice",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert direct_view_denied.status_code == 403
    assert direct_view_denied.json()["error"]["code"] == "PROFILE_NOT_SEARCHABLE"

    # Alice agrega a Bob como contacto: ahora Bob puede ver su perfil pero sin email ni status
    client.post(
        "/api/v1/contacts/user-bob",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    contact_view = client.get(
        "/api/v1/users/user-alice",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert contact_view.status_code == 200
    assert contact_view.json()["email"] is None
    assert contact_view.json()["is_active"] is None

    # Alice bloquea a Bob: acceso denegado y no puede agregarla como contacto
    client.post(
        "/api/v1/blocked-users/user-bob",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    blocked_view = client.get(
        "/api/v1/users/user-alice",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert blocked_view.status_code == 403
    assert blocked_view.json()["error"]["code"] == "USER_BLOCKED"

    blocked_contact = client.post(
        "/api/v1/contacts/user-alice",
        headers={"Authorization": f"Bearer {bob_token}"},
    )
    assert blocked_contact.status_code == 403
    assert blocked_contact.json()["error"]["code"] == "USER_BLOCKED"


def test_user_service_rejects_password_fields(
    client: TestClient,
    test_context: dict[str, Any],
) -> None:
    """USER_SERVICE_P1 nunca acepta campos de contrasena ni credenciales."""
    priv = test_context["private_key"]
    token = make_test_jwt(priv, user_id="user-nopass", role=Role.USER)
    resp = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "username": "nopass_user",
            "display_name": "No Pass",
            "email": "nopass@example.com",
            "password": "ShouldNotBeAccepted!123",
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
