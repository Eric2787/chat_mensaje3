"""Configuracion validada para HISTORY_SERVICE_P1 mediante Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracion estricta e independiente de HISTORY_SERVICE_P1."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    service_name: str = Field(default="HISTORY_SERVICE_P1", min_length=3, max_length=64)
    service_version: str = Field(default="1.0.0", min_length=1, max_length=32)
    environment: Literal["development", "staging", "production", "test"] = Field(
        default="development"
    )
    host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    port: int = Field(default=8004, ge=1, le=65535)
    workers: int = Field(default=1, ge=1, le=32)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")
    log_dir: Path = Field(default=Path("logs"))
    log_max_bytes: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    log_backup_count: int = Field(default=10, ge=1, le=100)

    cors_allowed_origins: list[str] = Field(
        default_factory=lambda: ["https://localhost:8443"]
    )
    trusted_proxy_ips: list[str] = Field(default_factory=lambda: ["127.0.0.1"])

    jwt_algorithm: Literal["RS256", "HS256"] = Field(default="RS256")
    jwt_issuer: str = Field(default="AUTH_SERVICE_P1", min_length=1, max_length=128)
    jwt_audience: str = Field(default="chat_distribuido_p1", min_length=1, max_length=128)
    jwt_public_key_pem: str | None = Field(default=None)
    jwt_secret_key: SecretStr | None = Field(default=None)

    service_auth_token: SecretStr = Field(
        description="Token compartido obligatorio para autenticacion servicio-a-servicio."
    )
    cursor_hmac_secret: SecretStr = Field(
        description="Clave HMAC-SHA256 obligatoria para firmar cursores opacos de paginacion."
    )

    database_service_url: AnyHttpUrl = Field(
        description="URL base de DATABASE_SERVICE_P1."
    )
    encryption_service_url: AnyHttpUrl = Field(
        description="URL base de ENCRYPTION_SERVICE_P1."
    )
    audit_service_url: AnyHttpUrl = Field(
        description="URL base de AUDIT_SERVICE_P1."
    )

    tls_enabled: bool = Field(default=True)
    tls_ca_cert_path: Path | None = Field(default=None)
    tls_client_cert_path: Path | None = Field(default=None)
    tls_client_key_path: Path | None = Field(default=None)
    server_ssl_cert_path: Path | None = Field(default=None)
    server_ssl_key_path: Path | None = Field(default=None)

    http_connect_timeout_seconds: float = Field(default=3.0, gt=0.1, le=60.0)
    http_read_timeout_seconds: float = Field(default=10.0, gt=0.1, le=120.0)
    http_write_timeout_seconds: float = Field(default=5.0, gt=0.1, le=120.0)
    http_pool_timeout_seconds: float = Field(default=5.0, gt=0.1, le=60.0)

    circuit_breaker_failure_threshold: int = Field(default=5, ge=1, le=100)
    circuit_breaker_recovery_seconds: float = Field(default=30.0, ge=1.0, le=600.0)
    circuit_breaker_half_open_max_calls: int = Field(default=2, ge=1, le=20)

    default_retention_days: int = Field(default=365, ge=1, le=3650)
    default_page_limit: int = Field(default=50, ge=1, le=200)
    max_page_limit: int = Field(default=200, ge=1, le=500)
    audit_fail_closed: bool = Field(default=False)

    @field_validator("host")
    @classmethod
    def validate_host_non_empty(cls, value: str) -> str:
        """Valida que el host de escucha no sea vacio."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("HOST no puede estar vacio.")
        return cleaned

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        """Rechaza comodines inseguros '*' en los origenes CORS permitidos."""
        cleaned: list[str] = []
        for origin in origins:
            candidate = origin.strip()
            if not candidate:
                continue
            if candidate == "*" or "*" in candidate:
                raise ValueError("CORS_ALLOWED_ORIGINS no puede contener comodines '*'.")
            cleaned.append(candidate)
        if not cleaned:
            raise ValueError("CORS_ALLOWED_ORIGINS debe contener al menos un origen explicito.")
        return cleaned

    @field_validator("service_auth_token")
    @classmethod
    def validate_service_token_non_empty(cls, token: SecretStr) -> SecretStr:
        """Verifica longitud minima segura del token entre servicios."""
        if len(token.get_secret_value().strip()) < 16:
            raise ValueError("SERVICE_AUTH_TOKEN debe tener al menos 16 caracteres.")
        return token

    @field_validator("cursor_hmac_secret")
    @classmethod
    def validate_cursor_secret_non_empty(cls, secret: SecretStr) -> SecretStr:
        """Verifica longitud minima segura para firma HMAC de cursores."""
        if len(secret.get_secret_value().strip()) < 16:
            raise ValueError("CURSOR_HMAC_SECRET debe tener al menos 16 caracteres.")
        return secret

    @model_validator(mode="after")
    def validate_security_and_limits(self) -> Settings:
        """Verifica claves JWT, limites de paginacion y configuracion TLS."""
        if self.jwt_algorithm == "RS256":
            if not self.jwt_public_key_pem or not self.jwt_public_key_pem.strip():
                raise ValueError("JWT_PUBLIC_KEY_PEM es obligatorio cuando JWT_ALGORITHM=RS256.")
        elif self.jwt_algorithm == "HS256":
            if self.jwt_secret_key is None or len(self.jwt_secret_key.get_secret_value().strip()) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY (>=32 caracteres) es obligatorio cuando JWT_ALGORITHM=HS256."
                )

        if self.default_page_limit > self.max_page_limit:
            raise ValueError("DEFAULT_PAGE_LIMIT no puede superar a MAX_PAGE_LIMIT.")

        if (self.tls_client_cert_path is None) != (self.tls_client_key_path is None):
            raise ValueError(
                "TLS_CLIENT_CERT_PATH y TLS_CLIENT_KEY_PATH deben definirse conjuntamente para mTLS."
            )

        if (self.server_ssl_cert_path is None) != (self.server_ssl_key_path is None):
            raise ValueError(
                "SERVER_SSL_CERT_PATH y SERVER_SSL_KEY_PATH deben definirse conjuntamente."
            )

        if self.environment == "production" and not self.tls_enabled:
            raise ValueError("TLS_ENABLED debe ser true en entorno production.")

        if self.environment == "production":
            for url_name, url_val in (
                ("DATABASE_SERVICE_URL", str(self.database_service_url)),
                ("ENCRYPTION_SERVICE_URL", str(self.encryption_service_url)),
                ("AUDIT_SERVICE_URL", str(self.audit_service_url)),
            ):
                if not url_val.startswith("https://"):
                    raise ValueError(f"{url_name} debe usar HTTPS en production.")

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Devuelve instancia cacheada de configuracion validada."""
    return Settings()
