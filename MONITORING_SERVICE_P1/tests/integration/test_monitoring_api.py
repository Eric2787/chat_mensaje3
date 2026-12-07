"""Pruebas de integracion del sondeo de servicios y endpoints de monitoreo."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


@pytest.mark.asyncio
async def test_monitoring_poll_and_api_endpoints(monitoring_settings: Settings) -> None:
    """Simula sondeo de servicios sano y degradado verificando status, services y alerts."""

    def mock_handler(request: httpx.Request) -> httpx.Response:
        host = request.url.host or ""
        if "gateway" in host:
            if request.url.path == "/health/live":
                return httpx.Response(200, json={"status": "alive"})
            if request.url.path == "/health/ready":
                return httpx.Response(200, json={"status": "ready", "checks": {}})
            if request.url.path == "/metrics":
                return httpx.Response(
                    200,
                    text='gateway_http_requests_total{status="200"} 10\n',
                )
        # ENCRYPTION_SERVICE_P1 devuelve fallo para activar alerta
        if request.url.path == "/health/live":
            return httpx.Response(503, json={"status": "down"})
        if request.url.path == "/health/ready":
            return httpx.Response(503, json={"status": "not_ready"})
        return httpx.Response(200, text="encryption_failures_total 2\n")

    mock_client = httpx.AsyncClient(transport=httpx.MockTransport(mock_handler))
    app = create_app(
        monitoring_settings,
        http_client=mock_client,
        start_background_poller=False,
    )

    # Ejecutar 2 ciclos para alcanzar CONSECUTIVE_FAILURES_ALERT_THRESHOLD=2
    await app.state.poller.poll_once()
    await app.state.poller.poll_once()

    with TestClient(app) as client:
        status_resp = client.get("/api/v1/monitoring/status")
        assert status_resp.status_code == 200
        status_data = status_resp.json()
        assert status_data["overall_status"] == "CRITICAL"
        assert status_data["services_total"] == 2
        assert status_data["services_up"] == 1

        services_resp = client.get("/api/v1/monitoring/services")
        assert services_resp.status_code == 200
        assert services_resp.json()["count"] == 2

        alerts_resp = client.get("/api/v1/monitoring/alerts")
        assert alerts_resp.status_code == 200
        rules = {a["rule"] for a in alerts_resp.json()["alerts"]}
        assert "SERVICE_DOWN" in rules
        assert "ENCRYPTION_FAILURES" in rules

        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 200
        metrics_resp = client.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "monitoring_poll_cycles_total 2" in metrics_resp.text
