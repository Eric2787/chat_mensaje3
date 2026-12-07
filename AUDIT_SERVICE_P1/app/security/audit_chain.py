"""Cadena criptografica append-only HMAC-SHA-256 con serializacion JSON canonica."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from typing import Any

from app.domain.entities.audit_event import AuditEventEntity, IntegrityVerificationReport

GENESIS_HASH: str = "0" * 64


class AuditHashChain:
    """Calcula y verifica enlaces HMAC-SHA-256 sobre eventos de auditoria."""

    def __init__(self, hmac_key: str) -> None:
        """Inicializa la cadena con la clave secreta HMAC-SHA-256."""
        self._hmac_key_bytes = hmac_key.encode("utf-8")

    @staticmethod
    def canonical_timestamp(ts: datetime) -> str:
        """Normaliza timestamp UTC a formato ISO-8601 determinista."""
        utc_ts = ts.astimezone(UTC) if ts.tzinfo else ts.replace(tzinfo=UTC)
        return utc_ts.isoformat()

    @classmethod
    def canonicalize_event_payload(
        cls,
        *,
        event_id: str,
        timestamp_utc: datetime,
        service_name: str,
        service_instance_id: str,
        actor_id: str,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: str,
        source_ip: str,
        result: str,
        correlation_id: str,
        previous_hash: str,
        metadata: dict[str, Any],
    ) -> str:
        """Serializa los campos del evento en JSON canonico determinista."""
        payload = {
            "event_id": event_id,
            "timestamp_utc": cls.canonical_timestamp(timestamp_utc),
            "service_name": service_name,
            "service_instance_id": service_instance_id,
            "actor_id": actor_id,
            "actor_type": actor_type,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "source_ip": source_ip,
            "result": result,
            "correlation_id": correlation_id,
            "previous_hash": previous_hash,
            "metadata": metadata,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)

    def compute_event_hash(
        self,
        *,
        event_id: str,
        timestamp_utc: datetime,
        service_name: str,
        service_instance_id: str,
        actor_id: str,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: str,
        source_ip: str,
        result: str,
        correlation_id: str,
        previous_hash: str,
        metadata: dict[str, Any],
    ) -> str:
        """Calcula HMAC-SHA-256 hexadecimal sobre la representacion canonica."""
        canonical = self.canonicalize_event_payload(
            event_id=event_id,
            timestamp_utc=timestamp_utc,
            service_name=service_name,
            service_instance_id=service_instance_id,
            actor_id=actor_id,
            actor_type=actor_type,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            source_ip=source_ip,
            result=result,
            correlation_id=correlation_id,
            previous_hash=previous_hash,
            metadata=metadata,
        )
        return hmac.new(
            self._hmac_key_bytes, canonical.encode("utf-8"), hashlib.sha256
        ).hexdigest()

    def verify_chain(self, events: list[AuditEventEntity]) -> IntegrityVerificationReport:
        """Recalcula toda la cadena HMAC-SHA-256 detectando cualquier alteracion o ruptura."""
        if not events:
            return IntegrityVerificationReport(
                status="VALID",
                valid=True,
                total_events=0,
                verified_events=0,
                latest_hash=GENESIS_HASH,
            )

        expected_prev = GENESIS_HASH
        verified = 0
        for idx, event in enumerate(events):
            if event.previous_hash != expected_prev:
                return IntegrityVerificationReport(
                    status="COMPROMISED",
                    valid=False,
                    total_events=len(events),
                    verified_events=verified,
                    latest_hash=events[-1].event_hash,
                    first_tampered_index=idx,
                    first_tampered_event_id=event.event_id,
                    reason="previous_hash_mismatch",
                )
            expected_hmac = self.compute_event_hash(
                event_id=event.event_id,
                timestamp_utc=event.timestamp_utc,
                service_name=event.service_name,
                service_instance_id=event.service_instance_id,
                actor_id=event.actor_id,
                actor_type=event.actor_type,
                action=event.action,
                resource_type=event.resource_type,
                resource_id=event.resource_id,
                source_ip=event.source_ip,
                result=event.result,
                correlation_id=event.correlation_id,
                previous_hash=event.previous_hash,
                metadata=event.metadata,
            )
            if not hmac.compare_digest(expected_hmac, event.event_hash):
                return IntegrityVerificationReport(
                    status="COMPROMISED",
                    valid=False,
                    total_events=len(events),
                    verified_events=verified,
                    latest_hash=events[-1].event_hash,
                    first_tampered_index=idx,
                    first_tampered_event_id=event.event_id,
                    reason="event_hash_hmac_mismatch",
                )
            expected_prev = event.event_hash
            verified += 1

        return IntegrityVerificationReport(
            status="VALID",
            valid=True,
            total_events=len(events),
            verified_events=verified,
            latest_hash=expected_prev,
        )
