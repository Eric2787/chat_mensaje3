"""Pruebas de integracion HTTP para endpoints de HISTORY_SERVICE_P1."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.api.dependencies import ServiceContainer
from app.main import create_app
from app.security.jwt_auth import JwtTokenVerifier
from tests.conftest import make_test_jwt


class FakeHistoryDatabaseClient:
    """Cliente simulado de DATABASE_SERVICE_P1 para pruebas HTTP."""

    def __init__(self) -> None:
        """Inicializa conversacion y mensajes de prueba."""
        now = datetime.now(tz=UTC)
        self.conversation = {
            "conversation_id": "conv-api-1",
            "conversation_type": "DIRECT",
            "created_by": "user-1",
            "title": None,
            "retention_days": 365,
            "created_at_utc": (now - timedelta(days=5)).isoformat().replace("+00:00", "Z"),
            "updated_at_utc": now.isoformat().replace("+00:00", "Z"),
            "participants": [
                {"user_id": "user-1", "participant_role": "OWNER", "is_active": True},
                {"user_id": "user-2", "participant_role": "MEMBER", "is_active": True},
            ],
        }
        self.messages = [
            {
                "message_id": "msg-api-1",
                "client_message_id": "cmsg-api-1",
                "conversation_id": "conv-api-1",
                "sender_id": "user-2",
                "encrypted_payload": "cipher-payload-1",
                "encryption_key_version": "v1",
                "created_at": (now - timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
                "server_received_at": (now - timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
                "status": "DELIVERED",
                "correlation_id": "corr-api-1",
            }
        ]

    async def list_conversations(self, user_id: str, limit: int, offset: int, correlation_id: str) -> dict[str, object]:
        """Retorna conversaciones del usuario."""
        if user_id in ("user-1", "user-2"):
            return {"conversations": [self.conversation]}
        return {"conversations": []}

    async def get_conversation(self, conversation_id: str, correlation_id: str) -> dict[str, object] | None:
        """Retorna conversacion simulada."""
        if conversation_id == "conv-api-1":
            return self.conversation
        return None

    async def query_messages(self, **kwargs: object) -> dict[str, object]:
        """Retorna mensajes simulados."""
        return {"messages": self.messages}

    async def check_ready(self, correlation_id: str | None = None) -> bool:
        """Simula servicio listo."""
        return True

    async def close(self) -> None:
        """Libera recursos."""
        self.messages.clear()


class FakeHistoryEncryptionClient:
    """Cliente simulado de ENCRYPTION_SERVICE_P1."""

    async def decrypt_message_payload(self, **kwargs: object) -> str:
        """Devuelve texto descifrado."""
        return f"plain:{kwargs['encrypted_payload']}"

    async def check_ready(self, correlation_id: str | None = None) -> bool:
        """Simula servicio listo."""
        return True

    async def close(self) -> None:
        """Cierre no operativo para stub."""
        return None


class FakeHistoryAuditClient:
    """Cliente simulado de AUDIT_SERVICE_P1."""

    async def record_event(self, **kwargs: object) -> None:
        """Descarta evento de prueba."""
        return None

    async def check_ready(self, correlation_id: str | None = None) -> bool:
        """Simula servicio listo."""
        return True

    async def close(self) -> None:
        """Cierre no operativo para stub."""
        return None


def test_history_api_endpoints(test_settings, test_jwt_secret) -> None:
    """Verifica /api/v1/history/conversations, detalle, mensajes descifrados y /metrics."""
    app = create_app(test_settings)
    with TestClient(app) as client:
        fake_db = FakeHistoryDatabaseClient()
        container: ServiceContainer = app.state.container
        container.db_client = fake_db  # type: ignore[assignment]
        container.encryption_client = FakeHistoryEncryptionClient()  # type: ignore[assignment]
        container.audit_client = FakeHistoryAuditClient()  # type: ignore[assignment]
        container.jwt_verifier = JwtTokenVerifier(test_settings)
        container.history_service._history_repo._db_client = fake_db  # type: ignore[attr-defined]
        container.history_service._encryption_client = container.encryption_client
        container.history_service._audit_client = container.audit_client

        token = make_test_jwt("user-1", test_jwt_secret)
        list_resp = client.get(
            "/api/v1/history/conversations",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert list_resp.status_code == 200
        assert list_resp.json()["count"] == 1

        msgs_resp = client.get(
            "/api/v1/history/conversations/conv-api-1/messages",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert msgs_resp.status_code == 200
        data = msgs_resp.json()
        assert data["count"] == 1
        assert data["messages"][0]["content"] == "plain:cipher-payload-1"

        intruder_token = make_test_jwt("user-intruder", test_jwt_secret)
        denied_resp = client.get(
            "/api/v1/history/conversations/conv-api-1/messages",
            headers={"Authorization": f"Bearer {intruder_token}"},
        )
        assert denied_resp.status_code == 403
        assert denied_resp.json()["error"]["code"] == "FORBIDDEN_CONVERSATION_ACCESS"

        metrics_resp = client.get("/metrics")
        assert metrics_resp.status_code == 200
        assert "history_queries_total" in metrics_resp.text
