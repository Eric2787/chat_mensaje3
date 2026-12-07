"""Validacion, sanitizacion de nombres, magic bytes y politica de tipos de archivo."""

from __future__ import annotations

import re
from pathlib import Path

from app.domain.exceptions import (
    FileSizeExceededError,
    UnsupportedMediaTypeError,
    ValidationDomainError,
)
from settings import Settings

_SAFE_IDENTIFIER_REGEX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CONTROL_CHARS_REGEX = re.compile(r"[\x00-\x1f\x7f]")
_SAFE_NAME_CHARS_REGEX = re.compile(r"[^A-Za-z0-9._ -]")

DANGEROUS_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".exe",
        ".bat",
        ".cmd",
        ".ps1",
        ".sh",
        ".msi",
        ".dll",
        ".vbs",
        ".js",
        ".mjs",
        ".jar",
        ".com",
        ".scr",
        ".hta",
        ".svg",
        ".html",
        ".htm",
        ".pif",
    }
)

_EXTENSION_TO_EXPECTED_MIMES: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".gif": {"image/gif"},
    ".webp": {"image/webp"},
    ".txt": {"text/plain"},
    ".csv": {"text/csv", "text/plain"},
    ".zip": {"application/zip", "application/x-zip-compressed"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/zip",
    },
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
    },
    ".pptx": {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
    },
}


def validate_identifier(value: str, field_name: str, max_length: int = 36) -> str:
    """Valida identificadores contra patrones seguros sin caracteres de control ni inyeccion."""
    cleaned = value.strip()
    if not cleaned or len(cleaned) > max_length or not _SAFE_IDENTIFIER_REGEX.match(cleaned):
        raise ValidationDomainError(
            message=f"El campo '{field_name}' tiene un formato invalido.",
            code="INVALID_IDENTIFIER",
            status_code=422,
            details=[{"field": field_name}],
        )
    return cleaned


def sanitize_filename(raw_filename: str) -> tuple[str, str]:
    """Sanitiza el nombre del archivo contra path traversal, NUL bytes y caracteres peligrosos."""
    if not isinstance(raw_filename, str) or not raw_filename.strip():
        raise ValidationDomainError(
            message="El nombre del archivo es obligatorio.",
            code="INVALID_FILENAME",
            status_code=422,
        )

    cleaned = _CONTROL_CHARS_REGEX.sub("", raw_filename).strip()
    cleaned = cleaned.replace("\\", "/")
    base = cleaned.rsplit("/", maxsplit=1)[-1].strip()
    base = base.lstrip(".")
    base = _SAFE_NAME_CHARS_REGEX.sub("_", base)
    base = re.sub(r"\.{2,}", ".", base).strip(" .")

    if not base or "/" in base or "\\" in base:
        raise ValidationDomainError(
            message="El nombre del archivo contiene caracteres no validos.",
            code="INVALID_FILENAME",
            status_code=422,
        )

    suffix = Path(base).suffix.lower()
    if not suffix:
        raise ValidationDomainError(
            message="El archivo debe incluir una extension valida.",
            code="MISSING_FILE_EXTENSION",
            status_code=422,
        )

    if len(base) > 180:
        stem = Path(base).stem[: 180 - len(suffix)]
        base = f"{stem}{suffix}"

    ascii_safe = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return base, ascii_safe


def _verify_magic_bytes(extension: str, content_type: str, data: bytes) -> None:
    """Verifica que la cabecera binaria coincida con la extension y MIME declarados."""
    if extension == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise UnsupportedMediaTypeError("La firma binaria no corresponde a un PDF valido.")
        return

    if extension == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise UnsupportedMediaTypeError("La firma binaria no corresponde a una imagen PNG valida.")
        return

    if extension in {".jpg", ".jpeg"}:
        if not data.startswith(b"\xff\xd8\xff"):
            raise UnsupportedMediaTypeError("La firma binaria no corresponde a una imagen JPEG valida.")
        return

    if extension == ".gif":
        if not (data.startswith(b"GIF87a") or data.startswith(b"GIF89a")):
            raise UnsupportedMediaTypeError("La firma binaria no corresponde a una imagen GIF valida.")
        return

    if extension == ".webp":
        if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
            raise UnsupportedMediaTypeError("La firma binaria no corresponde a una imagen WEBP valida.")
        return

    if extension in {".zip", ".docx", ".xlsx", ".pptx"}:
        if not data.startswith((b"PK\x03\x04", b"PK\x05\x06")):
            raise UnsupportedMediaTypeError(
                f"La firma binaria no corresponde a un archivo {extension} valido."
            )
        return

    if extension in {".txt", ".csv"} or content_type.startswith("text/"):
        if b"\x00" in data:
            raise UnsupportedMediaTypeError("Los archivos de texto no pueden contener bytes NUL.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UnsupportedMediaTypeError(
                "El archivo de texto debe estar codificado en UTF-8 valido."
            ) from exc


def validate_file_content(
    *,
    raw_filename: str,
    declared_content_type: str | None,
    data: bytes,
    settings: Settings,
) -> tuple[str, str, str, int]:
    """Valida nombre, tamano, extension, MIME allowlist y magic bytes del archivo."""
    if not isinstance(data, (bytes, bytearray)) or len(data) == 0:
        raise ValidationDomainError(
            message="El archivo no puede estar vacio.",
            code="EMPTY_FILE",
            status_code=422,
        )

    actual_size = len(data)
    if actual_size > settings.max_file_size_bytes:
        raise FileSizeExceededError(max_bytes=settings.max_file_size_bytes, actual_bytes=actual_size)

    safe_filename, _ = sanitize_filename(raw_filename)
    extension = Path(safe_filename).suffix.lower()

    if extension in DANGEROUS_EXTENSIONS:
        raise UnsupportedMediaTypeError(
            message=f"La extension '{extension}' esta bloqueada por politica de seguridad.",
            code="DANGEROUS_FILE_EXTENSION",
        )

    if extension not in set(settings.allowed_extensions):
        raise UnsupportedMediaTypeError(
            message=f"La extension '{extension}' no esta permitida.",
            code="DISALLOWED_FILE_EXTENSION",
        )

    normalized_mime = (declared_content_type or "").split(";", 1)[0].strip().lower()
    if not normalized_mime:
        raise UnsupportedMediaTypeError(
            message="Se requiere un Content-Type MIME valido para el archivo.",
            code="MISSING_CONTENT_TYPE",
        )

    if normalized_mime not in set(settings.allowed_mime_types):
        raise UnsupportedMediaTypeError(
            message=f"El tipo MIME '{normalized_mime}' no esta permitido.",
            code="DISALLOWED_MIME_TYPE",
        )

    expected_mimes = _EXTENSION_TO_EXPECTED_MIMES.get(extension)
    if expected_mimes is not None and normalized_mime not in expected_mimes:
        raise UnsupportedMediaTypeError(
            message="El tipo MIME declarado no coincide con la extension del archivo.",
            code="MIME_EXTENSION_MISMATCH",
        )

    _verify_magic_bytes(extension, normalized_mime, bytes(data))
    return safe_filename, normalized_mime, extension, actual_size
