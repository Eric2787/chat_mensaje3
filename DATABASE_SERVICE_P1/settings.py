"""Configuracion validada para DATABASE_SERVICE_P1."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracion estricta del microservicio DATABASE_SERVICE_P1."""

    model_config = SettingsConfigDict(
        env_file=None,
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = Field(default="DATABASE_SERVICE_P1", min_length=3, max_length=64)
    service_instance_id: str = Field(default="db-p1-01", min_length=2, max_length=64)
    host: str = Field(default="0.0.0.0", min_length=1, max_length=255)
    port: int = Field(default=8007, ge=1, le=65535)

    # Configuracion Oracle 19c editable directamente aqui (o cambiar db_backend="memory" para pruebas sin Oracle)
    db_backend: Literal["oracle", "memory"] = Field(default="oracle")
    oracle_user: str | None = Field(default="chat_app", max_length=128)
    oracle_password: SecretStr | None = Field(default=SecretStr("ChatOracle2026"))
    oracle_dsn: str | None = Field(default="vm-oracle-p1:1521/ORCLPDB1", max_length=256)
    oracle_pool_min: int = Field(default=2, ge=1, le=100)
    oracle_pool_max: int = Field(default=16, ge=1, le=200)
    oracle_pool_increment: int = Field(default=2, ge=1, le=20)
    oracle_pool_timeout: int = Field(default=30, ge=1, le=300)
    oracle_call_timeout_ms: int = Field(default=5000, ge=100, le=60000)

    service_auth_required: bool = Field(default=False)
    service_auth_audience: str = Field(default="DATABASE_SERVICE_P1", min_length=3, max_length=64)
    service_auth_allowed_issuers: str = Field(
        default="AUTHENTICATION_SERVICE_P1,USER_SERVICE_P1,MESSAGE_SERVICE_P1,FILES_SERVICE_P1,HISTORY_SERVICE_P1,AUDIT_SERVICE_P1,ENCRYPTION_SERVICE_P1,GATEWAY_SERVICE_P1"
    )
    service_auth_public_keys_dir: str | None = Field(default=None)
    service_auth_public_keys_json: str | None = Field(default=None)
    service_auth_clock_skew_seconds: int = Field(default=30, ge=0, le=300)
    service_auth_jti_ttl_seconds: int = Field(default=300, ge=30, le=86400)

    tls_enabled: bool = Field(default=False)
    tls_cert_file: str | None = Field(default=None)
    tls_key_file: str | None = Field(default=None)
    tls_ca_file: str | None = Field(default=None)

    cors_allowed_origins: str = Field(default="")

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")
    log_file_path: str = Field(default="logs/database_service.log", min_length=1, max_length=260)
    log_max_bytes: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    log_backup_count: int = Field(default=5, ge=1, le=50)

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        """Valida que el host no sea vacio ni contenga espacios."""
        cleaned = value.strip()
        if not cleaned or " " in cleaned:
            raise ValueError("HOST invalido.")
        return cleaned

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        """Prohibe comodines CORS inseguros."""
        origins = [item.strip() for item in value.split(",") if item.strip()]
        for origin in origins:
            if origin == "*" or "*" in origin:
                raise ValueError("CORS_ALLOWED_ORIGINS no permite comodines (*).")
            if not (origin.startswith("https://") or origin.startswith("http://")):
                raise ValueError(f"Origen CORS invalido: {origin}")
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_cross_fields(self) -> Settings:
        """Valida coherencia entre backend, Oracle, TLS y autenticacion S2S."""
        if self.oracle_pool_min > self.oracle_pool_max:
            raise ValueError("ORACLE_POOL_MIN no puede ser mayor que ORACLE_POOL_MAX.")

        if self.db_backend == "oracle":
            if not self.oracle_user or not self.oracle_user.strip():
                raise ValueError("ORACLE_USER es obligatorio cuando DB_BACKEND=oracle.")
            if self.oracle_password is None or not self.oracle_password.get_secret_value().strip():
                raise ValueError("ORACLE_PASSWORD es obligatorio cuando DB_BACKEND=oracle.")
            if not self.oracle_dsn or not self.oracle_dsn.strip():
                raise ValueError("ORACLE_DSN es obligatorio cuando DB_BACKEND=oracle.")
            for candidate in (self.oracle_user, self.oracle_password.get_secret_value()):
                if candidate.startswith("CHANGE_ME_") or candidate.startswith("REPLACE_WITH_"):
                    raise ValueError("Credenciales Oracle con marcador de plantilla no permitidas.")

        if self.tls_enabled:
            if not self.tls_cert_file or not self.tls_key_file:
                raise ValueError("TLS_CERT_FILE y TLS_KEY_FILE son obligatorios si TLS_ENABLED=true.")
            if not Path(self.tls_cert_file).is_file():
                raise ValueError(f"Certificado TLS no encontrado: {self.tls_cert_file}")
            if not Path(self.tls_key_file).is_file():
                raise ValueError(f"Llave privada TLS no encontrada: {self.tls_key_file}")

        if self.service_auth_required:
            if not self.service_auth_public_keys_json and not self.service_auth_public_keys_dir:
                raise ValueError(
                    "Se requiere SERVICE_AUTH_PUBLIC_KEYS_JSON o SERVICE_AUTH_PUBLIC_KEYS_DIR "
                    "cuando SERVICE_AUTH_REQUIRED=true."
                )
            if self.service_auth_public_keys_json:
                parsed = json.loads(self.service_auth_public_keys_json)
                if not isinstance(parsed, dict) or not parsed:
                    raise ValueError("SERVICE_AUTH_PUBLIC_KEYS_JSON debe ser un objeto JSON no vacio.")

        return self

    def parsed_cors_origins(self) -> list[str]:
        """Retorna la lista limpia de origenes CORS permitidos."""
        if not self.cors_allowed_origins:
            return []
        return [item.strip() for item in self.cors_allowed_origins.split(",") if item.strip()]

    def parsed_allowed_issuers(self) -> set[str]:
        """Retorna el conjunto de emisores de servicio permitidos."""
        return {
            item.strip()
            for item in self.service_auth_allowed_issuers.split(",")
            if item.strip()
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Construye y cachea la configuracion del servicio."""
    return Settings()
