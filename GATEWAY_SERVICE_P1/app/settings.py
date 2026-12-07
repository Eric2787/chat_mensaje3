"""Configuracion independiente y validada de GATEWAY_SERVICE_P1."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parametros de configuracion del API Gateway cargados desde variables de entorno."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    SERVICE_NAME: str = "GATEWAY_SERVICE_P1"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    HOST: str = "127.0.0.1"
    PORT: int = Field(default=8000, ge=1, le=65535)

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_DIR: Path = Path("logs")
    LOG_MAX_BYTES: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    LOG_BACKUP_COUNT: int = Field(default=5, ge=1, le=100)

    TLS_ENABLED: bool = False
    TLS_CERT_FILE: Path | None = None
    TLS_KEY_FILE: Path | None = None
    INTERNAL_TLS_CA_FILE: Path | None = None

    CORS_ALLOWED_ORIGINS: list[str] = Field(default_factory=lambda: ["https://localhost:8443"])

    JWT_PUBLIC_KEY_PATH: Path | None = None
    JWT_PUBLIC_KEY_PEM: str | None = None
    JWT_ALGORITHM: Literal["RS256"] = "RS256"
    JWT_ISSUER: str = Field(default="AUTHENTICATION_SERVICE_P1", min_length=1)
    JWT_AUDIENCE: str = Field(default="chat_distribuido_p1", min_length=1)

    SERVICE_TOKEN_SHARED_SECRET: SecretStr
    SERVICE_TOKEN_TTL_SECONDS: int = Field(default=60, ge=5, le=300)

    AUTH_SERVICE_URL: AnyHttpUrl
    USER_SERVICE_URL: AnyHttpUrl
    MESSAGE_SERVICE_URL: AnyHttpUrl
    MESSAGE_WS_URL: str
    HISTORY_SERVICE_URL: AnyHttpUrl
    AUDIT_SERVICE_URL: AnyHttpUrl
    FILES_SERVICE_URL: AnyHttpUrl = Field(default="https://localhost:8008")

    MAX_REQUEST_SIZE_BYTES: int = Field(default=1_048_576, ge=1024, le=16_777_216)
    MAX_FILE_UPLOAD_SIZE_BYTES: int = Field(default=15_728_640, ge=1024, le=33_554_432)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)
    RATE_LIMIT_IP_MAX_REQUESTS: int = Field(default=120, ge=1, le=100_000)
    RATE_LIMIT_ACTOR_MAX_REQUESTS: int = Field(default=120, ge=1, le=100_000)

    HTTP_TIMEOUT_SECONDS: float = Field(default=5.0, gt=0.1, le=60.0)
    HTTP_CONNECT_TIMEOUT_SECONDS: float = Field(default=2.0, gt=0.1, le=30.0)
    RETRY_MAX_ATTEMPTS: int = Field(default=3, ge=1, le=10)
    RETRY_BASE_DELAY_SECONDS: float = Field(default=0.1, ge=0.01, le=5.0)
    RETRY_MAX_DELAY_SECONDS: float = Field(default=2.0, ge=0.05, le=30.0)

    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = Field(default=5, ge=1, le=100)
    CIRCUIT_BREAKER_RECOVERY_TIMEOUT_SECONDS: float = Field(default=30.0, ge=1.0, le=600.0)
    CIRCUIT_BREAKER_HALF_OPEN_MAX_CALLS: int = Field(default=2, ge=1, le=20)

    WS_HEARTBEAT_SECONDS: float = Field(default=20.0, ge=5.0, le=120.0)
    WS_MAX_MESSAGE_BYTES: int = Field(default=65_536, ge=1024, le=1_048_576)

    @field_validator("CORS_ALLOWED_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        """Rechaza comodines CORS inseguros y valida esquema de origen."""
        cleaned: list[str] = []
        for origin in origins:
            candidate = origin.strip()
            if not candidate or candidate == "*" or "*" in candidate:
                raise ValueError("CORS_ALLOWED_ORIGINS no puede contener comodines '*'.")
            if not (candidate.startswith("https://") or candidate.startswith("http://")):
                raise ValueError(f"Origen CORS invalido: {candidate}")
            cleaned.append(candidate.rstrip("/"))
        if not cleaned:
            raise ValueError("CORS_ALLOWED_ORIGINS debe incluir al menos un origen valido.")
        return cleaned

    @field_validator("SERVICE_TOKEN_SHARED_SECRET")
    @classmethod
    def validate_shared_secret(cls, secret: SecretStr) -> SecretStr:
        """Exige longitud minima criptografica y prohibe placeholders."""
        raw = secret.get_secret_value().strip()
        if len(raw) < 32:
            raise ValueError("SERVICE_TOKEN_SHARED_SECRET debe tener al menos 32 caracteres.")
        if raw.startswith("CHANGE_ME_") or raw.startswith("REPLACE_WITH_"):
            raise ValueError("SERVICE_TOKEN_SHARED_SECRET contiene un placeholder no reemplazado.")
        return secret

    @field_validator("MESSAGE_WS_URL")
    @classmethod
    def validate_ws_url(cls, value: str) -> str:
        """Valida que MESSAGE_WS_URL utilice esquema ws:// o wss://."""
        cleaned = value.strip()
        if not (cleaned.startswith("wss://") or cleaned.startswith("ws://")):
            raise ValueError("MESSAGE_WS_URL debe comenzar con ws:// o wss://.")
        return cleaned.rstrip("/")

    @model_validator(mode="after")
    def validate_cross_fields(self) -> Settings:
        """Valida coherencia entre clave publica JWT, TLS y reintentos."""
        if self.JWT_PUBLIC_KEY_PATH is None and not (
            self.JWT_PUBLIC_KEY_PEM and self.JWT_PUBLIC_KEY_PEM.strip()
        ):
            raise ValueError("Debe configurar JWT_PUBLIC_KEY_PATH o JWT_PUBLIC_KEY_PEM.")
        if self.TLS_ENABLED and (self.TLS_CERT_FILE is None or self.TLS_KEY_FILE is None):
            raise ValueError("TLS_ENABLED=true requiere TLS_CERT_FILE y TLS_KEY_FILE.")
        if self.RETRY_MAX_DELAY_SECONDS < self.RETRY_BASE_DELAY_SECONDS:
            raise ValueError("RETRY_MAX_DELAY_SECONDS debe ser >= RETRY_BASE_DELAY_SECONDS.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve la instancia cacheada de Settings."""
    return Settings()
