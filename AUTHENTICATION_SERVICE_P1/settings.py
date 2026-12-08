"""Configuracion tipada para AUTHENTICATION_SERVICE_P1."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracion del microservicio de autenticacion validada al arranque."""

    model_config = SettingsConfigDict(
        env_file=None,
        extra="ignore",
        case_sensitive=True,
    )

    SERVICE_NAME: str = Field(
        default="AUTHENTICATION_SERVICE_P1", min_length=3, max_length=64)
    SERVICE_INSTANCE_ID: str = Field(
        default="auth-node-01", min_length=2, max_length=64)
    ENVIRONMENT: Literal["development", "staging",
                         "production", "test"] = "development"
    HOST: str = Field(default="0.0.0.0", min_length=1, max_length=128)
    PORT: int = Field(default=8001, ge=1024, le=65535)

    LOG_LEVEL: Literal["DEBUG", "INFO",
                       "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_FILE_PATH: str = Field(
        default="logs/authentication_service.log", min_length=3)
    LOG_MAX_BYTES: int = Field(default=10485760, ge=1024, le=104857600)
    LOG_BACKUP_COUNT: int = Field(default=5, ge=1, le=50)

    CORS_ALLOWED_ORIGINS: list[str] = Field(
        default_factory=lambda: [
            "http://192.168.0.72:8000", "http://localhost:8000"]
    )

    TLS_ENABLED: bool = False
    TLS_CERT_PATH: str | None = None
    TLS_KEY_PATH: str | None = None

    JWT_ALGORITHM: Literal["RS256"] = "RS256"
    JWT_ISSUER: str = Field(
        default="AUTHENTICATION_SERVICE_P1", min_length=3, max_length=128)
    JWT_AUDIENCE: str = Field(
        default="chat_distribuido_p1", min_length=3, max_length=128)
    JWT_PRIVATE_KEY_PATH: str | None = Field(default=None)
    JWT_PUBLIC_KEY_PATH: str | None = Field(default=None)
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=1, le=60)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)

    ARGON2_TIME_COST: int = Field(default=3, ge=2, le=12)
    ARGON2_MEMORY_COST: int = Field(default=65536, ge=16384, le=1048576)
    ARGON2_PARALLELISM: int = Field(default=4, ge=1, le=16)

    MAX_FAILED_ATTEMPTS: int = Field(default=5, ge=1, le=20)
    LOCKOUT_MINUTES: int = Field(default=15, ge=1, le=1440)
    RATE_LIMIT_REQUESTS: int = Field(default=30, ge=1, le=10000)
    RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=1, le=3600)

    DATABASE_SERVICE_URL: AnyHttpUrl = Field(
        default="http://192.168.0.219:8007")
    AUDIT_SERVICE_URL: AnyHttpUrl = Field(default="http://192.168.0.77:8005")
    INTERNAL_SERVICE_TOKEN: SecretStr = Field(default=SecretStr(""))
    SERVICE_CLIENT_SECRET: SecretStr = Field(default=SecretStr(""))

    HTTP_CLIENT_TIMEOUT_SECONDS: float = Field(default=5.0, ge=0.5, le=60.0)
    HTTP_CLIENT_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    HTTP_CLIENT_CA_CERT_PATH: str | None = None
    HTTP_CLIENT_CERT_PATH: str | None = None
    HTTP_CLIENT_KEY_PATH: str | None = None
    CIRCUIT_BREAKER_FAILURE_THRESHOLD: int = Field(default=5, ge=1, le=50)
    CIRCUIT_BREAKER_RECOVERY_SECONDS: float = Field(
        default=30.0, ge=1.0, le=300.0)

    @field_validator("HOST")
    @classmethod
    def validate_host(cls, value: str) -> str:
        """Valida que el host no este vacio ni contenga espacios."""
        cleaned = value.strip()
        if not cleaned or " " in cleaned:
            raise ValueError("HOST invalido.")
        return cleaned

    @field_validator("CORS_ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Normaliza origenes CORS desde cadena separada por comas o lista."""
        if isinstance(value, str):
            origins = [item.strip()
                       for item in value.split(",") if item.strip()]
        elif isinstance(value, list):
            origins = [str(item).strip()
                       for item in value if str(item).strip()]
        else:
            raise ValueError(
                "CORS_ALLOWED_ORIGINS debe ser una lista o cadena separada por comas.")
        if any("*" in origin for origin in origins):
            raise ValueError(
                "CORS_ALLOWED_ORIGINS no puede contener comodines '*'.")
        return origins

    @field_validator("INTERNAL_SERVICE_TOKEN", "SERVICE_CLIENT_SECRET")
    @classmethod
    def validate_non_empty_secret(cls, value: SecretStr) -> SecretStr:
        """Permite secreto vacio en modo sin tokens o exige minimo 16 si se define."""
        raw = value.get_secret_value().strip()
        if raw and len(raw) < 16:
            raise ValueError(
                "Si se define un secreto de servicio debe tener al menos 16 caracteres.")
        return value

    @model_validator(mode="after")
    def validate_tls_consistency(self) -> Settings:
        """Verifica coherencia de rutas TLS y mTLS."""
        if self.TLS_ENABLED and (not self.TLS_CERT_PATH or not self.TLS_KEY_PATH):
            raise ValueError(
                "TLS_ENABLED=true requiere TLS_CERT_PATH y TLS_KEY_PATH.")
        if bool(self.HTTP_CLIENT_CERT_PATH) != bool(self.HTTP_CLIENT_KEY_PATH):
            raise ValueError(
                "mTLS requiere HTTP_CLIENT_CERT_PATH y HTTP_CLIENT_KEY_PATH juntos.")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna la instancia cacheada de configuracion."""
    return Settings()
