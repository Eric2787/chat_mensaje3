"""Configuracion tipada para USER_SERVICE_P1."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracion del microservicio de usuarios validada al arranque."""

    model_config = SettingsConfigDict(
        env_file=None,
        extra="ignore",
        case_sensitive=True,
    )

    SERVICE_NAME: str = Field(default="USER_SERVICE_P1", min_length=3, max_length=64)
    SERVICE_INSTANCE_ID: str = Field(default="user-node-01", min_length=2, max_length=64)
    ENVIRONMENT: Literal["development", "staging", "production", "test"] = "development"
    HOST: str = Field(default="0.0.0.0", min_length=1, max_length=128)
    PORT: int = Field(default=8002, ge=1024, le=65535)

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FILE_PATH: str = Field(default="logs/user_service.log", min_length=3)
    LOG_MAX_BYTES: int = Field(default=10485760, ge=1024, le=104857600)
    LOG_BACKUP_COUNT: int = Field(default=5, ge=1, le=50)

    CORS_ALLOWED_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://vm-gateway-p1:8000", "http://localhost:8000"]
    )

    TLS_ENABLED: bool = False
    TLS_CERT_PATH: str | None = None
    TLS_KEY_PATH: str | None = None

    JWT_ALGORITHM: Literal["RS256"] = "RS256"
    JWT_ISSUER: str = Field(default="AUTHENTICATION_SERVICE_P1", min_length=3, max_length=128)
    JWT_AUDIENCE: str = Field(default="chat_distribuido_p1", min_length=3, max_length=128)
    JWT_PUBLIC_KEY_PATH: str | None = None

    DATABASE_SERVICE_URL: AnyHttpUrl = "http://vm-database-p1:8007"
    AUDIT_SERVICE_URL: AnyHttpUrl = "http://vm-audit-p1:8005"
    INTERNAL_SERVICE_TOKEN: SecretStr = Field(default=SecretStr(""))
    SERVICE_CLIENT_SECRET: SecretStr = Field(default=SecretStr(""))

    HTTP_CLIENT_TIMEOUT_SECONDS: float = Field(default=5.0, ge=0.5, le=60.0)
    HTTP_CLIENT_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    HTTP_CLIENT_CA_CERT_PATH: str | None = None
    HTTP_CLIENT_CERT_PATH: str | None = None
    HTTP_CLIENT_KEY_PATH: str | None = None
    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = Field(default=5, ge=1, le=50)
    CIRCUIT_BREAKER_RECOVERY_SECONDS: float = Field(default=30.0, ge=1.0, le=300.0)
    SEARCH_MAX_LIMIT: int = Field(default=50, ge=1, le=100)

    @field_validator("HOST")
    @classmethod
    def validate_host(cls, value: str) -> str:
        """Valida que HOST no este vacio ni contenga espacios."""
        cleaned = value.strip()
        if not cleaned or " " in cleaned:
            raise ValueError("HOST invalido.")
        return cleaned

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Normaliza origenes CORS y prohibe comodines '*'."""
        if isinstance(value, str):
            origins = [item.strip() for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            origins = [str(item).strip() for item in value if str(item).strip()]
        else:
            raise ValueError("CORS_ALLOWED_ORIGINS debe ser una lista o cadena separada por comas.")
        if any("*" in origin for origin in origins):
            raise ValueError("CORS_ALLOWED_ORIGINS no puede contener comodines '*'.")
        return origins

    @field_validator("INTERNAL_SERVICE_TOKEN", "SERVICE_CLIENT_SECRET")
    @classmethod
    def validate_non_empty_secret(cls, value: SecretStr) -> SecretStr:
        """Permite secreto vacio en modo sin tokens o exige minimo 16 caracteres si se configura."""
        raw = value.get_secret_value().strip()
        if raw and len(raw) < 16:
            raise ValueError("Si se configura un secreto de servicio debe tener al menos 16 caracteres.")
        return value

    @model_validator(mode="after")
    def validate_tls_consistency(self) -> Settings:
        """Verifica coherencia de rutas TLS y mTLS."""
        if self.TLS_ENABLED and (not self.TLS_CERT_PATH or not self.TLS_KEY_PATH):
            raise ValueError("TLS_ENABLED=true requiere TLS_CERT_PATH y TLS_KEY_PATH.")
        if bool(self.HTTP_CLIENT_CERT_PATH) != bool(self.HTTP_CLIENT_KEY_PATH):
            raise ValueError("mTLS requiere HTTP_CLIENT_CERT_PATH y HTTP_CLIENT_KEY_PATH juntos.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna la configuracion cacheada."""
    return Settings()
