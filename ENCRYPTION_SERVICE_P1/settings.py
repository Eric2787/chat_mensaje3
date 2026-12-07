"""Configuracion validada para ENCRYPTION_SERVICE_P1."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuracion estricta del microservicio ENCRYPTION_SERVICE_P1."""

    model_config = SettingsConfigDict(
        env_file=None,
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = Field(default="ENCRYPTION_SERVICE_P1", min_length=3, max_length=64)
    service_instance_id: str = Field(default="enc-p1-01", min_length=2, max_length=64)
    host: str = Field(default="0.0.0.0", min_length=1, max_length=255)
    port: int = Field(default=8006, ge=1, le=65535)

    encryption_master_key: SecretStr = Field(
        default=SecretStr("chat-distribuido-p1-master-key-change-per-deployment-2026")
    )
    encryption_active_key_version: str = Field(default="v1", min_length=2, max_length=32)
    encryption_key_salt_prefix: str = Field(
        default="chat-distribuido-p1-hkdf", min_length=8, max_length=128
    )
    encryption_previous_keys_json: SecretStr | None = Field(default=None)

    database_service_url: str | None = Field(
        default="http://vm-database-p1:8007", max_length=512
    )
    database_service_timeout_seconds: float = Field(default=3.0, ge=0.5, le=30.0)

    service_auth_required: bool = Field(default=False)
    service_auth_audience: str = Field(
        default="ENCRYPTION_SERVICE_P1", min_length=3, max_length=64
    )
    service_auth_allowed_issuers: str = Field(
        default="MESSAGE_SERVICE_P1,FILES_SERVICE_P1,HISTORY_SERVICE_P1,AUDIT_SERVICE_P1,GATEWAY_SERVICE_P1"
    )
    service_auth_public_keys_dir: str | None = Field(default=None)
    service_auth_public_keys_json: str | None = Field(default=None)
    service_auth_signing_private_key_path: str | None = Field(default=None)
    service_auth_clock_skew_seconds: int = Field(default=30, ge=0, le=300)
    service_auth_jti_ttl_seconds: int = Field(default=300, ge=30, le=86400)

    tls_enabled: bool = Field(default=False)
    tls_cert_file: str | None = Field(default=None)
    tls_key_file: str | None = Field(default=None)
    tls_ca_file: str | None = Field(default=None)

    cors_allowed_origins: str = Field(default="")

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = Field(default="INFO")
    log_file_path: str = Field(default="logs/encryption_service.log", min_length=1, max_length=260)
    log_max_bytes: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    log_backup_count: int = Field(default=5, ge=1, le=50)

    @field_validator("host")
    @classmethod
    def validate_host(cls, value: str) -> str:
        """Valida que HOST no sea vacio ni contenga espacios."""
        cleaned = value.strip()
        if not cleaned or " " in cleaned:
            raise ValueError("HOST invalido.")
        return cleaned

    @field_validator("encryption_master_key")
    @classmethod
    def validate_master_key(cls, value: SecretStr) -> SecretStr:
        """Exige llave maestra real de al menos 32 caracteres sin marcadores de plantilla."""
        raw = value.get_secret_value().strip()
        if len(raw) < 32:
            raise ValueError("ENCRYPTION_MASTER_KEY debe tener al menos 32 caracteres.")
        if raw.startswith("CHANGE_ME_") or raw.startswith("REPLACE_WITH_"):
            raise ValueError("ENCRYPTION_MASTER_KEY no puede usar marcadores de plantilla.")
        return value

    @field_validator("database_service_url")
    @classmethod
    def validate_database_service_url(cls, value: str | None) -> str | None:
        """Valida formato HTTP/HTTPS si DATABASE_SERVICE_URL esta configurado."""
        if value is None or not value.strip():
            return None
        cleaned = value.strip().rstrip("/")
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("DATABASE_SERVICE_URL debe iniciar con http:// o https://.")
        return cleaned

    @field_validator("cors_allowed_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        """Prohibe comodines en CORS_ALLOWED_ORIGINS."""
        origins = [item.strip() for item in value.split(",") if item.strip()]
        for origin in origins:
            if origin == "*" or "*" in origin:
                raise ValueError("CORS_ALLOWED_ORIGINS no permite comodines (*).")
            if not (origin.startswith("https://") or origin.startswith("http://")):
                raise ValueError(f"Origen CORS invalido: {origin}")
        return ",".join(origins)

    @model_validator(mode="after")
    def validate_cross_fields(self) -> Settings:
        """Valida coherencia entre TLS, autenticacion S2S y llaves anteriores."""
        if self.encryption_previous_keys_json is not None:
            raw_prev = self.encryption_previous_keys_json.get_secret_value().strip()
            if raw_prev:
                parsed = json.loads(raw_prev)
                if not isinstance(parsed, dict):
                    raise ValueError("ENCRYPTION_PREVIOUS_KEYS_JSON debe ser un objeto JSON.")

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
        """Retorna lista de origenes CORS permitidos."""
        if not self.cors_allowed_origins:
            return []
        return [item.strip() for item in self.cors_allowed_origins.split(",") if item.strip()]

    def parsed_allowed_issuers(self) -> set[str]:
        """Retorna conjunto de emisores autorizados."""
        return {
            item.strip()
            for item in self.service_auth_allowed_issuers.split(",")
            if item.strip()
        }

    def parsed_previous_keys(self) -> dict[str, str]:
        """Retorna diccionario version->secreto de claves anteriores si existe."""
        if self.encryption_previous_keys_json is None:
            return {}
        raw = self.encryption_previous_keys_json.get_secret_value().strip()
        if not raw:
            return {}
        parsed = json.loads(raw)
        return {str(k): str(v) for k, v in parsed.items()}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Construye y cachea la configuracion del servicio."""
    return Settings()
