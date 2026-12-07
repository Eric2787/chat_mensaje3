"""Cliente HTTP hacia DATABASE_SERVICE_P1 para persistir eventos de auditoria."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from app.domain.entities.audit_event import AuditEventEntity
from app.domain.exceptions.audit_exceptions import AuditStorageUnavailableError
from app.security.service_auth import sign_service_token


class DatabaseAuditClient:
    """Cliente autenticado con X-Service-Token hacia DATABASE_SERVICE_P1."""

    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float,
        signing_private_key_path: str | None,
        tls_ca_file: str | None,
    ) -> None:
        """Inicializa el cliente HTTP para DATABASE_SERVICE_P1."""
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._signing_key_path = signing_private_key_path
        self._tls_ca_file = tls_ca_file

    def _headers(self) -> dict[str, str]:
        """Genera cabeceras de origen interno y X-Service-Token firmado si existe llave privada."""
        headers: dict[str, str] = {"X-Source-Service": "AUDIT_SERVICE_P1"}
        if self._signing_key_path:
            key_file = Path(self._signing_key_path)
            if key_file.is_file():
                headers["X-Service-Token"] = sign_service_token(
                    private_key_pem=key_file.read_text(encoding="utf-8"),
                    issuer="AUDIT_SERVICE_P1",
                    audience="DATABASE_SERVICE_P1",
                )
        return headers

    def _verify_arg(self) -> bool | str:
        """Retorna ruta CA para verificacion TLS estricta."""
        return self._tls_ca_file if self._tls_ca_file else True

    def health_check(self) -> bool:
        """Verifica /health/ready en DATABASE_SERVICE_P1."""
        try:
            import httpx

            with httpx.Client(timeout=self._timeout, verify=self._verify_arg()) as client:
                resp = client.get(f"{self._base_url}/health/ready")
                return resp.status_code == 200
        except Exception:
            return False

    def get_latest_hash(self) -> str:
        """Consulta /internal/v1/db/audit/latest-hash."""
        try:
            import httpx

            with httpx.Client(timeout=self._timeout, verify=self._verify_arg()) as client:
                resp = client.get(
                    f"{self._base_url}/internal/v1/db/audit/latest-hash",
                    headers=self._headers(),
                )
                resp.raise_for_status()
                return str(resp.json()["latest_hash"])
        except Exception as exc:
            raise AuditStorageUnavailableError(
                f"No fue posible consultar latest-hash en DATABASE_SERVICE_P1: {exc}"
            ) from exc

    def append_event(self, event: AuditEventEntity) -> AuditEventEntity:
        """Persiste evento en DATABASE_SERVICE_P1 (/internal/v1/db/audit/events)."""
        try:
            import httpx

            with httpx.Client(timeout=self._timeout, verify=self._verify_arg()) as client:
                resp = client.post(
                    f"{self._base_url}/internal/v1/db/audit/events",
                    headers=self._headers(),
                    json={
                        "event_id": event.event_id,
                        "timestamp_utc": event.timestamp_utc.isoformat(),
                        "service_name": event.service_name,
                        "service_instance_id": event.service_instance_id,
                        "actor_id": event.actor_id,
                        "actor_type": event.actor_type,
                        "action": event.action,
                        "resource_type": event.resource_type,
                        "resource_id": event.resource_id,
                        "source_ip": event.source_ip,
                        "result": event.result,
                        "correlation_id": event.correlation_id,
                        "previous_hash": event.previous_hash,
                        "event_hash": event.event_hash,
                        "metadata": event.metadata,
                    },
                )
                resp.raise_for_status()
                return self._dto_to_entity(resp.json())
        except Exception as exc:
            raise AuditStorageUnavailableError(
                f"No fue posible persistir evento de auditoria: {exc}"
            ) from exc

    def list_events(
        self,
        *,
        service_name: str | None = None,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        result: str | None = None,
        correlation_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventEntity]:
        """Consulta eventos desde DATABASE_SERVICE_P1."""
        params: dict[str, Any] = {"limit": limit, "offset": offset}
        for key, value in (
            ("service_name", service_name),
            ("actor_id", actor_id),
            ("action", action),
            ("resource_type", resource_type),
            ("result", result),
            ("correlation_id", correlation_id),
        ):
            if value is not None:
                params[key] = value
        try:
            import httpx

            with httpx.Client(timeout=self._timeout, verify=self._verify_arg()) as client:
                resp = client.get(
                    f"{self._base_url}/internal/v1/db/audit/events",
                    headers=self._headers(),
                    params=params,
                )
                resp.raise_for_status()
                return [self._dto_to_entity(item) for item in resp.json()]
        except Exception as exc:
            raise AuditStorageUnavailableError(
                f"No fue posible consultar eventos de auditoria: {exc}"
            ) from exc

    @staticmethod
    def _dto_to_entity(item: dict[str, Any]) -> AuditEventEntity:
        """Convierte respuesta JSON de DATABASE_SERVICE_P1 a AuditEventEntity."""
        raw_meta = item.get("metadata_json", "{}")
        metadata = json.loads(raw_meta) if isinstance(raw_meta, str) else dict(raw_meta)
        return AuditEventEntity(
            sequence_no=int(item["sequence_no"]),
            event_id=str(item["event_id"]),
            timestamp_utc=datetime.fromisoformat(str(item["timestamp_utc"]).replace("Z", "+00:00")),
            service_name=str(item["service_name"]),
            service_instance_id=str(item["service_instance_id"]),
            actor_id=str(item["actor_id"]),
            actor_type=str(item["actor_type"]),
            action=str(item["action"]),
            resource_type=str(item["resource_type"]),
            resource_id=str(item["resource_id"]),
            source_ip=str(item["source_ip"]),
            result=str(item["result"]),
            correlation_id=str(item["correlation_id"]),
            previous_hash=str(item["previous_hash"]),
            event_hash=str(item["event_hash"]),
            metadata=metadata,
        )
