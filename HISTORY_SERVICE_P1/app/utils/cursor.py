"""Codificador/decodificador de cursor opaco Base64 URL-safe firmado con HMAC-SHA256."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json

from app.domain.exceptions import InvalidCursorError
from app.domain.value_objects import CursorPosition
from app.utils.time_utils import format_utc_iso, parse_utc_iso


class CursorCodec:
    """Genera y verifica cursores opacos Base64 URL-safe sobre (created_at, message_id)."""

    def __init__(self, hmac_secret: str) -> None:
        """Inicializa el codec con la clave secreta HMAC."""
        self._secret_bytes = hmac_secret.encode("utf-8")

    def encode(self, position: CursorPosition) -> str:
        """Codifica (created_at, message_id) en cursor opaco URL-safe autenticado."""
        payload_dict = {
            "created_at": format_utc_iso(position.created_at),
            "message_id": position.message_id,
        }
        raw_json = json.dumps(payload_dict, separators=(",", ":"), sort_keys=True).encode("utf-8")
        b64_payload = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
        signature = hmac.new(
            self._secret_bytes,
            b64_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        b64_sig = base64.urlsafe_b64encode(signature).decode("ascii").rstrip("=")
        return f"{b64_payload}.{b64_sig}"

    def decode(self, cursor_token: str) -> CursorPosition:
        """Valida firma HMAC y decodifica el cursor devolviendo CursorPosition."""
        if not cursor_token or len(cursor_token) > 512 or "." not in cursor_token:
            raise InvalidCursorError()

        parts = cursor_token.split(".")
        if len(parts) != 2 or not parts[0] or not parts[1]:
            raise InvalidCursorError()

        b64_payload, b64_sig = parts
        expected_sig = hmac.new(
            self._secret_bytes,
            b64_payload.encode("ascii"),
            hashlib.sha256,
        ).digest()
        expected_b64_sig = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")

        if not hmac.compare_digest(b64_sig, expected_b64_sig):
            raise InvalidCursorError()

        try:
            padded_payload = b64_payload + "=" * ((4 - len(b64_payload) % 4) % 4)
            decoded_bytes = base64.urlsafe_b64decode(padded_payload.encode("ascii"))
            parsed = json.loads(decoded_bytes.decode("utf-8"))
        except Exception as exc:
            raise InvalidCursorError() from exc

        if not isinstance(parsed, dict):
            raise InvalidCursorError()

        raw_created = parsed.get("created_at")
        raw_msg_id = parsed.get("message_id")
        if not isinstance(raw_created, str) or not isinstance(raw_msg_id, str) or not raw_msg_id.strip():
            raise InvalidCursorError()

        try:
            created_at = parse_utc_iso(raw_created)
        except ValueError as exc:
            raise InvalidCursorError() from exc

        return CursorPosition(created_at=created_at, message_id=raw_msg_id.strip())
