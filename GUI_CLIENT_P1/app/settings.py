"""Configuracion validada y aislada para GUI_CLIENT_P1."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})


class Settings(BaseSettings):
    """Parametros del cliente GUI; solo conoce el endpoint del API Gateway."""

    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=True,
        extra="ignore",
    )

    SERVICE_NAME: str = "GUI_CLIENT_P1"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"

    GATEWAY_BASE_URL: str = "http://vm-gateway-p1:8000"
    GATEWAY_WS_URL: str | None = "ws://vm-gateway-p1:8000/ws/chat"
    ALLOW_INSECURE_LOCAL_HTTP: bool = True
    TLS_CA_FILE: Path | None = None

    HTTP_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0.5, le=60.0)
    WS_RECONNECT_BASE_SECONDS: float = Field(default=0.5, ge=0.1, le=30.0)
    WS_RECONNECT_MAX_SECONDS: float = Field(default=30.0, ge=1.0, le=300.0)
    WS_HEARTBEAT_SECONDS: float = Field(default=20.0, ge=5.0, le=120.0)
    POLL_FALLBACK_SECONDS: float = Field(default=5.0, ge=1.0, le=60.0)

    KEYRING_SERVICE_NAME: str = Field(default="chat_distribuido_p1_gui", min_length=3)

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_DIR: Path = Path("logs")
    LOG_MAX_BYTES: int = Field(default=5_242_880, ge=1024, le=52_428_800)
    LOG_BACKUP_COUNT: int = Field(default=3, ge=1, le=50)
    HEADLESS_MODE: bool = False

    @field_validator("GATEWAY_BASE_URL")
    @classmethod
    def validate_gateway_url(cls, value: str) -> str:
        """Valida esquema y host de GATEWAY_BASE_URL."""
        cleaned = value.strip().rstrip("/")
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise ValueError("GATEWAY_BASE_URL debe ser una URL http(s) valida.")
        return cleaned

    @model_validator(mode="after")
    def validate_tls_and_ws_url(self) -> Settings:
        """Valida URLs HTTP/HTTPS y WS/WSS del Gateway y deriva GATEWAY_WS_URL si falta."""
        parsed_http = urlparse(self.GATEWAY_BASE_URL)
        host = (parsed_http.hostname or "").lower()
        is_loopback = host in _LOOPBACK_HOSTS

        if parsed_http.scheme == "http" and not self.ALLOW_INSECURE_LOCAL_HTTP and not is_loopback:
            raise ValueError(
                "GATEWAY_BASE_URL requiere HTTPS cuando ALLOW_INSECURE_LOCAL_HTTP=false."
            )

        if self.GATEWAY_WS_URL is None or not self.GATEWAY_WS_URL.strip():
            ws_scheme = "wss" if parsed_http.scheme == "https" else "ws"
            self.GATEWAY_WS_URL = f"{ws_scheme}://{parsed_http.netloc}/ws/chat"
        else:
            cleaned_ws = self.GATEWAY_WS_URL.strip().rstrip("/")
            parsed_ws = urlparse(cleaned_ws)
            ws_host = (parsed_ws.hostname or "").lower()
            if parsed_ws.scheme not in {"wss", "ws"} or not ws_host:
                raise ValueError("GATEWAY_WS_URL debe comenzar con ws:// o wss://.")
            if (
                parsed_ws.scheme == "ws"
                and not self.ALLOW_INSECURE_LOCAL_HTTP
                and ws_host not in _LOOPBACK_HOSTS
            ):
                raise ValueError("GATEWAY_WS_URL requiere WSS cuando ALLOW_INSECURE_LOCAL_HTTP=false.")
            self.GATEWAY_WS_URL = cleaned_ws

        if self.WS_RECONNECT_MAX_SECONDS < self.WS_RECONNECT_BASE_SECONDS:
            raise ValueError("WS_RECONNECT_MAX_SECONDS debe ser >= WS_RECONNECT_BASE_SECONDS.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve instancia cacheada de Settings."""
    return Settings()
