"""Pruebas de integracion de enrutamiento, retries, circuit breaker y observabilidad."""

from __future__ import annotations

import httpx
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings
from tests.conftest import sign_rs256_jwt


def test_gateway_routing_retries_and_observability(
    gateway_settings: Settings,
    rsa_keypair: tuple[rsa.RSAPrivateKey, str],
) -> None:
    """Valida rutas publicas/protegidas, reintento idempotente GET y /health + /metrics."""
    private_key, _ = rsa_keypair
    calls: list[tuple[str, str]] = []
    flaky_attempts = {"count": 0}

    def backend_handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, str(request.url)))
        if request.url.path == "/api/v1/contacts" and request.method == "GET":
            flaky_attempts["count"] += 1
            if flaky_attempts["count"] == 1:
                return httpx.Response(503, json={"error": {"code": "TEMP", "message": "busy"}})
            return httpx.Response(200, json={"contacts": []})

        if request.url.path == "/api/v1/messages" and request.method == "POST":
            return httpx.Response(502, text="bad gateway plain text")

        return httpx.Response(200, json={"routed_to": request.url.path})

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(backend_handler))
    app = create_app(gateway_settings, http_client=mock_client)
    user_jwt = sign_rs256_jwt(private_key, sub="usr-99", role="USER")

    with TestClient(app) as client:
        # Ruta publica register no requiere JWT
        r_reg = client.post("/api/v1/auth/register", json={"username": "ana"})
        assert r_reg.status_code == 200
        assert r_reg.json()["routed_to"] == "/api/v1/auth/register"

        # Ruta logout requiere JWT
        assert client.post("/api/v1/auth/logout").status_code == 401
        r_logout = client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {user_jwt}"},
        )
        assert r_logout.status_code == 200

        # GET /api/v1/contacts reintenta una vez ante 503 y logra 200
        r_contacts = client.get(
            "/api/v1/contacts",
            headers={"Authorization": f"Bearer {user_jwt}"},
        )
        assert r_contacts.status_code == 200
        assert flaky_attempts["count"] == 2

        # POST sin Idempotency-Key no se reintenta y normaliza respuesta no-JSON
        post_calls_before = len([c for c in calls if c[0] == "POST" and "/messages" in c[1]])
        r_msg = client.post(
            "/api/v1/messages",
            json={"body": "hola"},
            headers={"Authorization": f"Bearer {user_jwt}"},
        )
        post_calls_after = len([c for c in calls if c[0] == "POST" and "/messages" in c[1]])
        assert r_msg.status_code == 502
        assert post_calls_after - post_calls_before == 1
        assert r_msg.json()["error"]["code"] == "UPSTREAM_502"

        # Health & metrics
        assert client.get("/health/live").status_code == 200
        ready = client.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["status"] == "ready"
        metrics = client.get("/metrics")
        assert metrics.status_code == 200
        assert "gateway_http_requests_total" in metrics.text
        assert "gateway_backend_retries_total" in metrics.text
