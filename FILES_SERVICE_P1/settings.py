"""Configuracion validada para FILES_SERVICE_P1 mediante Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_ALLOWED_MIME_TYPES: tuple[str, ...] = (
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "text/plain",
    "text/csv",
    "application/zip",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
)

DEFAULT_ALLOWED_EXTENSIONS: tuple[str, ...] = (
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".txt",
    ".csv",
    ".zip",
    ".docx",
    ".xlsx",
    ".pptx",
)


class Settings(BaseSettings):
    """Configuracion estricta e independiente de FILES_SERVICE_P1."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    service_name: str = Field(default="FILES_SERVICE_P1", min_length=3, max_length=64)
    service_version: str = Field(default="1.0.0", min_length=1, max_length=32)
    environment: Literal["development", "staging", "production", "test"] = Field(
        default="development"
    )
    host: str = Field(default="127.0.0.1", min_length=1, max_length=255)
    port: int = Field(default=8008, ge=1, le=65535)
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
    jwt_issuer: str = Field(default="AUTHENTICATION_SERVICE_P1", min_length=1, max_length=128)
    jwt_audience: str = Field(default="chat_distribuido_p1", min_length=1, max_length=128)
    jwt_public_key_pem: str | None = Field(default=None)
    jwt_public_key_path: Path | None = Field(default=None)
    jwt_secret_key: SecretStr | None = Field(default=None)

    service_auth_token: SecretStr = Field(
        description="Token compartido obligatorio para autenticacion servicio-a-servicio."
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

    files_storage_dir: Path = Field(default=Path("storage/encrypted_files"))
    max_file_size_bytes: int = Field(default=10_485_760, ge=1024, le=26_214_400)
    allowed_mime_types: list[str] = Field(
        default_factory=lambda: list(DEFAULT_ALLOWED_MIME_TYPES)
    )
    allowed_extensions: list[str] = Field(
        default_factory=lambda: list(DEFAULT_ALLOWED_EXTENSIONS)
    )

    tls_enabled: bool = Field(default=True)
    tls_ca_cert_path: Path | None = Field(default=None)
    tls_client_cert_path: Path | None = Field(default=None)
    tls_client_key_path: Path | None = Field(default=None)
    server_ssl_cert_path: Path | None = Field(default=None)
    server_ssl_key_path: Path | None = Field(default=None)

    http_connect_timeout_seconds: float = Field(default=3.0, gt=0.1, le=60.0)
    http_read_timeout_seconds: float = Field(default=15.0, gt=0.1, le=120.0)
    http_write_timeout_seconds: float = Field(default=15.0, gt=0.1, le=120.0)
    http_pool_timeout_seconds: float = Field(default=5.0, gt=0.1, le=60.0)

    circuit_breaker_failure_threshold: int = Field(default=5, ge=1, le=100)
    circuit_breaker_recovery_seconds: float = Field(default=30.0, ge=1.0, le=600.0)
    circuit_breaker_half_open_max_calls: int = Field(default=2, ge=1, le=20)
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
        """Verifica que el token entre servicios tenga longitud minima segura."""
        raw = token.get_secret_value().strip()
        if len(raw) < 16:
            raise ValueError("SERVICE_AUTH_TOKEN debe tener al menos 16 caracteres.")
        if raw.startswith("CHANGE_ME_") or raw.startswith("REPLACE_WITH_"):
            raise ValueError("SERVICE_AUTH_TOKEN contiene un marcador de plantilla.")
        return token

    @field_validator("allowed_mime_types")
    @classmethod
    def validate_mime_allowlist(cls, values: list[str]) -> list[str]:
        """Normaliza y exige lista blanca no vacia de tipos MIME permitidos."""
        cleaned = [item.strip().lower() for item in values if item.strip()]
        if not cleaned:
            raise ValueError("ALLOWED_MIME_TYPES no puede estar vacio.")
        return cleaned

    @field_validator("allowed_extensions")
    @classmethod
    def validate_extension_allowlist(cls, values: list[str]) -> list[str]:
        """Normaliza extensiones permitidas con punto inicial en minuscula."""
        cleaned: list[str] = []
        for item in values:
            ext = item.strip().lower()
            if not ext:
                continue
            if not ext.startswith("."):
                ext = f".{ext}"
            cleaned.append(ext)
        if not cleaned:
            raise ValueError("ALLOWED_EXTENSIONS no puede estar vacio.")
        return cleaned

    @model_validator(mode="after")
    def validate_security_and_tls_consistency(self) -> Settings:
        """Verifica consistencia de claves JWT, mTLS y HTTPS en produccion."""
        if self.jwt_algorithm == "RS256":
            has_pem = bool(self.jwt_public_key_pem and self.jwt_public_key_pem.strip())
            has_path = self.jwt_public_key_path is not None
            if not has_pem and not has_path:
                raise ValueError(
                    "JWT_PUBLIC_KEY_PEM o JWT_PUBLIC_KEY_PATH es obligatorio cuando JWT_ALGORITHM=RS256."
                )
        elif self.jwt_algorithm == "HS256":
            if (
                self.jwt_secret_key is None
                or len(self.jwt_secret_key.get_secret_value().strip()) < 32
            ):
                raise ValueError(
                    "JWT_SECRET_KEY (>=32 caracteres) es obligatorio cuando JWT_ALGORITHM=HS256."
                )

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
