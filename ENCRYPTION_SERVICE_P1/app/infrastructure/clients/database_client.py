"""Cliente HTTP opcional para sincronizar rotacion de metadatos con DATABASE_SERVICE_P1."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.security.service_auth import sign_service_token


class DatabaseMetadataClient:
    """Sincroniza metadatos no secretos de claves con DATABASE_SERVICE_P1."""

    def __init__(
        self,
        *,
        base_url: str | None,
        timeout_seconds: float,
        signing_private_key_path: str | None,
        tls_ca_file: str | None,
    ) -> None:
        """Configura cliente opcional para DATABASE_SERVICE_P1."""
        self._base_url = base_url
        self._timeout = timeout_seconds
        self._signing_key_path = signing_private_key_path
        self._tls_ca_file = tls_ca_file

    def is_configured(self) -> bool:
        """Indica si la sincronizacion con DATABASE_SERVICE_P1 esta habilitada."""
        return bool(self._base_url)

    def sync_rotation(self, new_key_version: str, purposes: list[str]) -> dict[str, Any] | None:
        """Notifica rotacion de metadatos a DATABASE_SERVICE_P1 usando httpx si esta disponible."""
        if not self._base_url:
            return None

        import httpx

        headers: dict[str, str] = {"X-Source-Service": "ENCRYPTION_SERVICE_P1"}
        if self._signing_key_path:
            key_file = Path(self._signing_key_path)
            if key_file.is_file():
                headers["X-Service-Token"] = sign_service_token(
                    private_key_pem=key_file.read_text(encoding="utf-8"),
                    issuer="ENCRYPTION_SERVICE_P1",
                    audience="DATABASE_SERVICE_P1",
                )
        verify_arg: bool | str = self._tls_ca_file if self._tls_ca_file else True
        with httpx.Client(timeout=self._timeout, verify=verify_arg) as client:
            resp = client.post(
                f"{self._base_url}/internal/v1/db/encryption/keys/rotate",
                headers=headers,
                json={"new_key_version": new_key_version, "purposes": purposes},
            )
            resp.raise_for_status()
            return dict(resp.json()) if isinstance(resp.json(), dict) else {"synced": True}
