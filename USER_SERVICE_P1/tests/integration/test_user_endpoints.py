"""Pruebas de integracion para endpoints de usuarios, contactos, bloqueos y salud."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from app.domain.value_objects.role import Role
from tests.conftest import make_test_jwt


def test_user_profile_search_contacts_and_blocks_flow(
    client: TestClient,
    test_context: dict[str, Any],
) -> None:
    """Valida flujo CRUD, orden de rutas /me y /search, contactos y bloqueos."""
    priv = test_context["private_key"]
    alice_token = make_test_jwt(priv, user_id="user-alice", role=Role.USER)
    bob_token = make_test_jwt(priv, user_id="user-bob", role=Role.USER)

    create_alice = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={
            "username": "alice_chat",
            "display_name": "Alice Chat",
            "email": "alice@example.com",
            "bio": "Hola mundo",
        },
    )
    assert create_alice.status_code == 201
    assert create_alice.json()["user_id"] == "user-alice"

    create_bob = client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {bob_token}"},
        json={
            "username": "bob_chat",
            "display_name": "Bob Chat",
            "email": "bob@example.com",
        },
    )
    assert create_bob.status_code == 201

    me_resp = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"

    patch_me = client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={"display_name": "Alice Updated", "privacy_show_status": False},
    )
    assert patch_me.status_code == 200
    assert patch_me.json()["display_name"] == "Alice Updated"

    search_resp = client.get(
        "/api/v1/users/search?q=bob",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["count"] == 1
    assert search_resp.json()["items"][0]["username"] == "bob_chat"

    add_contact = client.post(
        "/api/v1/contacts/user-bob",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={"alias_name": "Roberto"},
    )
    assert add_contact.status_code == 201

    list_contacts = client.get(
        "/api/v1/contacts",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert list_contacts.status_code == 200
    assert list_contacts.json()["count"] == 1

    del_contact = client.delete(
        "/api/v1/contacts/user-bob",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert del_contact.status_code == 200

    block_resp = client.post(
        "/api/v1/blocked-users/user-bob",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={"reason": "spam"},
    )
    assert block_resp.status_code == 201

    unblock_resp = client.delete(
        "/api/v1/blocked-users/user-bob",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert unblock_resp.status_code == 200


def test_health_and_metrics(client: TestClient) -> None:
    """Valida /health/live, /health/ready y /metrics."""
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 200
    metrics = client.get("/metrics")
    assert metrics.status_code == 200
    assert "user_http_requests_total" in metrics.text
