"""Pruebas de seguridad: anti-IDOR, bloqueos, JWT, CORS y enmascaramiento de logs."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from app.application.commands import DeleteFileCommand, UploadFileCommand
from app.application.queries import DownloadFileQuery, ListConversationFilesQuery
from app.domain.exceptions import (
    AuthenticationError,
    ForbiddenFileAccessError,
    UserBlockedError,
)
from app.infrastructure.logging.logger import mask_sensitive_value
from app.security.jwt_auth import JwtTokenVerifier
from settings import Settings
from tests.conftest import (
    build_test_container,
    generate_test_rsa_pair,
    make_test_hs256_jwt,
    make_test_rs256_jwt,
)


async def test_anti_idor_forbids_non_participants(
    tmp_path: Path,
    test_jwt_secret: str,
) -> None:
    """Impide subir, listar o descargar archivos a usuarios ajenos a la conversacion."""
    container, _, _, audit = build_test_container(tmp_path, test_jwt_secret)
    service = container.file_service

    uploaded, _ = await service.upload_file(
        UploadFileCommand(
            sender_id="user-alice",
            conversation_id="conv-1",
            client_file_id="client-idor-1",
            original_filename="acta.txt",
            declared_content_type="text/plain",
            raw_bytes=b"informacion privada",
            message_id=None,
            correlation_id="corr-idor-1",
            source_ip="127.0.0.1",
        )
    )

    with pytest.raises(ForbiddenFileAccessError):
        await service.list_conversation_files(
            ListConversationFilesQuery(
                conversation_id="conv-1",
                actor_id="user-eve",
                limit=10,
                offset=0,
                correlation_id="corr-idor-2",
                source_ip="127.0.0.1",
            )
        )

    with pytest.raises(ForbiddenFileAccessError):
        await service.download_file(
            DownloadFileQuery(
                file_id=uploaded.file_id,
                actor_id="user-eve",
                correlation_id="corr-idor-3",
                source_ip="127.0.0.1",
            )
        )

    assert any(ev["action"] == "FILE_ACCESS_DENIED" and ev["result"] == "DENIED" for ev in audit.events)


async def test_blocked_user_cannot_upload_file(
    tmp_path: Path,
    test_jwt_secret: str,
) -> None:
    """Impide subir archivos cuando existe un bloqueo entre participantes."""
    container, conv_repo, _, _ = build_test_container(tmp_path, test_jwt_secret)
    conv_repo.blocked_pairs.add(("user-bob", "user-alice"))

    with pytest.raises(UserBlockedError):
        await container.file_service.upload_file(
            UploadFileCommand(
                sender_id="user-alice",
                conversation_id="conv-1",
                client_file_id="client-block-1",
                original_filename="archivo.txt",
                declared_content_type="text/plain",
                raw_bytes=b"hola",
                message_id=None,
                correlation_id="corr-blk-1",
                source_ip="127.0.0.1",
            )
        )


async def test_only_sender_or_admin_can_delete_file(
    tmp_path: Path,
    test_jwt_secret: str,
) -> None:
    """Bob (destinatario sin rol privilegiado) no puede borrar archivos de Alice; ADMIN si."""
    container, _, _, _ = build_test_container(tmp_path, test_jwt_secret)
    service = container.file_service

    uploaded, _ = await service.upload_file(
        UploadFileCommand(
            sender_id="user-alice",
            conversation_id="conv-1",
            client_file_id="client-del-1",
            original_filename="manual.txt",
            declared_content_type="text/plain",
            raw_bytes=b"contenido",
            message_id=None,
            correlation_id="corr-del-perm-1",
            source_ip="127.0.0.1",
        )
    )

    with pytest.raises(ForbiddenFileAccessError):
        await service.delete_file(
            DeleteFileCommand(
                file_id=uploaded.file_id,
                actor_id="user-bob",
                actor_roles=("USER",),
                correlation_id="corr-del-perm-2",
                source_ip="127.0.0.1",
            )
        )

    deleted = await service.delete_file(
        DeleteFileCommand(
            file_id=uploaded.file_id,
            actor_id="user-bob",
            actor_roles=("ADMIN",),
            correlation_id="corr-del-perm-3",
            source_ip="127.0.0.1",
        )
    )
    assert deleted.is_deleted is True


def test_jwt_verifier_supports_rs256_and_rejects_expired(
    tmp_path: Path,
    test_jwt_secret: str,
) -> None:
    """Valida verificacion RS256/HS256 y rechazo de tokens expirados."""
    private_key, public_pem = generate_test_rsa_pair()
    rs_settings = Settings(
        environment="test",
        log_dir=tmp_path / "logs",
        files_storage_dir=tmp_path / "storage",
        jwt_algorithm="RS256",
        jwt_public_key_pem=public_pem,
        service_auth_token=SecretStr("pytest-internal-service-token-value-32"),
        database_service_url="https://localhost:8007",
        encryption_service_url="https://localhost:8006",
        audit_service_url="https://localhost:8005",
        tls_enabled=False,
    )
    rs_verifier = JwtTokenVerifier(rs_settings)
    valid_rs = make_test_rs256_jwt("user-alice", private_key, role="USER")
    principal = rs_verifier.verify_bearer_header(f"Bearer {valid_rs}")
    assert principal.user_id == "user-alice"
    assert "USER" in principal.roles

    expired_rs = make_test_rs256_jwt("user-alice", private_key, exp_offset=-60)
    with pytest.raises(AuthenticationError):
        rs_verifier.verify_token(expired_rs)

    hs_settings = Settings(
        environment="test",
        log_dir=tmp_path / "logs",
        files_storage_dir=tmp_path / "storage",
        jwt_algorithm="HS256",
        jwt_secret_key=SecretStr(test_jwt_secret),
        service_auth_token=SecretStr("pytest-internal-service-token-value-32"),
        database_service_url="https://localhost:8007",
        encryption_service_url="https://localhost:8006",
        audit_service_url="https://localhost:8005",
        tls_enabled=False,
    )
    hs_verifier = JwtTokenVerifier(hs_settings)
    valid_hs = make_test_hs256_jwt("user-bob", test_jwt_secret)
    assert hs_verifier.verify_token(valid_hs).user_id == "user-bob"


def test_settings_rejects_wildcard_cors_and_insecure_production(tmp_path: Path) -> None:
    """Rechaza comodines CORS '*' y URLs HTTP en entorno production."""
    with pytest.raises(ValidationError):
        Settings(
            environment="test",
            log_dir=tmp_path / "logs",
            files_storage_dir=tmp_path / "storage",
            cors_allowed_origins=["*"],
            jwt_algorithm="HS256",
            jwt_secret_key=SecretStr("pytest-hs256-signing-secret-minimum-32-chars"),
            service_auth_token=SecretStr("pytest-internal-service-token-value-32"),
            database_service_url="https://localhost:8007",
            encryption_service_url="https://localhost:8006",
            audit_service_url="https://localhost:8005",
            tls_enabled=False,
        )

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            log_dir=tmp_path / "logs",
            files_storage_dir=tmp_path / "storage",
            jwt_algorithm="HS256",
            jwt_secret_key=SecretStr("pytest-hs256-signing-secret-minimum-32-chars"),
            service_auth_token=SecretStr("pytest-internal-service-token-value-32"),
            database_service_url="http://localhost:8007",
            encryption_service_url="https://localhost:8006",
            audit_service_url="https://localhost:8005",
            tls_enabled=True,
        )


def test_log_masking_redacts_secrets_and_deks() -> None:
    """Garantiza que DEKs, payloads base64 y tokens se enmascaren en logs JSON."""
    masked = mask_sensitive_value(
        "details",
        {
            "dek_b64": "secret-dek",
            "wrapped_dek_ciphertext": "cipher",
            "content_b64": "SGVsbG8=",
            "authorization": "Bearer abc.def.ghi",
            "file_id": "file-123",
        },
    )
    assert masked["dek_b64"] == "[REDACTED]"
    assert masked["wrapped_dek_ciphertext"] == "[REDACTED]"
    assert masked["content_b64"] == "[REDACTED]"
    assert masked["authorization"] == "[REDACTED]"
    assert masked["file_id"] == "file-123"


def test_tokenless_settings_defaults(tmp_path: Path) -> None:
    """Verifica que Settings arranca sin .env, sin tokens y sin TLS por defecto."""
    cfg = Settings(
        log_dir=tmp_path / "logs",
        files_storage_dir=tmp_path / "storage",
    )
    assert cfg.host == "0.0.0.0"
    assert cfg.tls_enabled is False
    assert cfg.service_auth_token.get_secret_value() == ""
    assert str(cfg.database_service_url).startswith("http://")
