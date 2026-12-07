"""Configuracion independiente y validada de MONITORING_SERVICE_P1."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Parametros del servicio de monitoreo cargados desde entorno."""

    model_config = SettingsConfigDict(
        env_file=None,
        case_sensitive=True,
        extra="ignore",
    )

    SERVICE_NAME: str = "MONITORING_SERVICE_P1"
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    HOST: str = "0.0.0.0"
    PORT: int = Field(default=9090, ge=1, le=65535)

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_DIR: Path = Path("logs")
    LOG_MAX_BYTES: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    LOG_BACKUP_COUNT: int = Field(default=5, ge=1, le=100)

    TLS_ENABLED: bool = False
    TLS_CERT_FILE: Path | None = None
    TLS_KEY_FILE: Path | None = None
    TLS_CA_FILE: Path | None = None

    CORS_ALLOWED_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://vm-monitoring-p1:9090", "http://localhost:9090"]
    )

    SERVICE_TOKEN_SHARED_SECRET: SecretStr = Field(default=SecretStr(""))
    SERVICE_TARGETS: dict[str, AnyHttpUrl] = Field(
        default_factory=lambda: {
            "GATEWAY_SERVICE_P1": "http://vm-gateway-p1:8000",
            "AUTHENTICATION_SERVICE_P1": "http://vm-auth-p1:8001",
            "USER_SERVICE_P1": "http://vm-user-p1:8002",
            "MESSAGE_SERVICE_P1": "http://vm-message-p1:8003",
            "HISTORY_SERVICE_P1": "http://vm-history-p1:8004",
            "AUDIT_SERVICE_P1": "http://vm-audit-p1:8005",
            "ENCRYPTION_SERVICE_P1": "http://vm-encryption-p1:8006",
            "DATABASE_SERVICE_P1": "http://vm-database-p1:8007",
            "FILES_SERVICE_P1": "http://vm-files-p1:8008",
        },
        min_length=1,
    )

    POLL_INTERVAL_SECONDS: float = Field(default=15.0, ge=0.5, le=3600.0)
    POLL_TIMEOUT_SECONDS: float = Field(default=4.0, gt=0.1, le=30.0)
    CONSECUTIVE_FAILURES_ALERT_THRESHOLD: int = Field(default=2, ge=1, le=50)
    ERROR_RATE_THRESHOLD: float = Field(default=0.05, ge=0.0, le=1.0)
    CIRCUIT_BREAKER_OPEN_ALERT_ENABLED: bool = True
    ORACLE_POOL_DEGRADED_ALERT_ENABLED: bool = True
    ENCRYPTION_FAILURES_THRESHOLD: int = Field(default=1, ge=1, le=100_000)
    AUDIT_REJECTIONS_THRESHOLD: int = Field(default=1, ge=1, le=100_000)

    @field_validator("CORS_ALLOWED_ORIGINS")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        """Rechaza comodines CORS '*' y valida origenes HTTP/HTTPS."""
        cleaned: list[str] = []
        for origin in origins:
            candidate = origin.strip()
            if not candidate or candidate == "*" or "*" in candidate:
                raise ValueError("CORS_ALLOWED_ORIGINS no puede contener comodines '*'.")
            if not (candidate.startswith("https://") or candidate.startswith("http://")):
                raise ValueError(f"Origen CORS invalido: {candidate}")
            cleaned.append(candidate.rstrip("/"))
        if not cleaned:
            raise ValueError("CORS_ALLOWED_ORIGINS debe contener al menos un origen.")
        return cleaned

    @field_validator("SERVICE_TOKEN_SHARED_SECRET")
    @classmethod
    def validate_shared_secret(cls, secret: SecretStr) -> SecretStr:
        """Permite secreto vacio en modo sin tokens o exige minimo 32 caracteres si se define."""
        raw = secret.get_secret_value().strip()
        if raw and len(raw) < 32:
            raise ValueError("Si se define SERVICE_TOKEN_SHARED_SECRET debe tener al menos 32 caracteres.")
        if raw.startswith("CHANGE_ME_") or raw.startswith("REPLACE_WITH_"):
            raise ValueError("SERVICE_TOKEN_SHARED_SECRET contiene un placeholder no reemplazado.")
        return secret

    @model_validator(mode="after")
    def validate_tls(self) -> Settings:
        """Valida archivos de certificado cuando TLS_ENABLED=true."""
        if self.TLS_ENABLED and (self.TLS_CERT_FILE is None or self.TLS_KEY_FILE is None):
            raise ValueError("TLS_ENABLED=true requiere TLS_CERT_FILE y TLS_KEY_FILE.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve la instancia cacheada de configuracion."""
    return Settings()
