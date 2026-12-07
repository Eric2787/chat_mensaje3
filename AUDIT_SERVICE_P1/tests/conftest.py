"""Fixtures y utilidades ASGI para AUDIT_SERVICE_P1."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

SERVICE_ROOT = Path(__file__).resolve().parent.parent
if str(SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVICE_ROOT))

from app.main import create_app
from app.security.service_auth import sign_service_token
from settings import Settings


@dataclass
class AsgiResponse:
    """Respuesta HTTP simplificada desde invocacion ASGI."""

    status_code: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        """Decodifica cuerpo JSON."""
        return json.loads(self.body.decode("utf-8"))

    @property
    def text(self) -> str:
        """Retorna cuerpo como texto UTF-8."""
        return self.body.decode("utf-8")


async def _invoke_asgi(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    query_params: dict[str, Any] | None = None,
) -> AsgiResponse:
    """Invoca la aplicacion ASGI en memoria."""
    raw_body = b""
    req_headers: list[tuple[bytes, bytes]] = []
    for k, v in (headers or {}).items():
        req_headers.append((k.lower().encode("ascii"), v.encode("utf-8")))
    if json_body is not None:
        raw_body = json.dumps(json_body).encode("utf-8")
        req_headers.append((b"content-type", b"application/json"))
        req_headers.append((b"content-length", str(len(raw_body)).encode("ascii")))

    query_string = urlencode(query_params or {}, doseq=True).encode("ascii")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query_string,
        "headers": req_headers,
        "client": ("127.0.0.1", 50002),
        "server": ("127.0.0.1", 8005),
    }

    sent = False
    status_code = 500
    resp_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def receive() -> dict[str, Any]:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message: dict[str, Any]) -> None:
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = int(message["status"])
            for hk, hv in message.get("headers", []):
                resp_headers[hk.decode("latin1").lower()] = hv.decode("latin1")
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    return AsgiResponse(status_code=status_code, headers=resp_headers, body=b"".join(chunks))


def request_app(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    query_params: dict[str, Any] | None = None,
) -> AsgiResponse:
    """Ejecuta una corrutina ASGI sin requerir sockets loopback."""
    coro = _invoke_asgi(
        app,
        method,
        path,
        headers=headers,
        json_body=json_body,
        query_params=query_params,
    )
    try:
        while True:
            coro.send(None)
    except StopIteration as stop:
        return stop.value  # type: ignore[no-any-return]


def generate_ephemeral_rsa_pair() -> tuple[str, str]:
    """Genera par RSA efimero en memoria."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    pub_pem = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    return priv_pem, pub_pem


def generate_ephemeral_hmac_secret() -> str:
    """Genera llave HMAC aleatoria efimera para pruebas."""
    return os.urandom(32).hex()


def build_test_app(
    *,
    service_auth_required: bool = True,
    tmp_log_file: str = "logs/test_audit_service.log",
) -> tuple[Any, str, str]:
    """Construye la app de prueba en modo memory."""
    priv_pem, pub_pem = generate_ephemeral_rsa_pair()
    keys_json = json.dumps({"AUTH_SERVICE_P1": pub_pem, "CHAT_SERVICE_P1": pub_pem})
    cfg = Settings(
        audit_hmac_key=generate_ephemeral_hmac_secret(),
        audit_storage_backend="memory",
        service_auth_required=service_auth_required,
        service_auth_public_keys_json=keys_json,
        log_file_path=tmp_log_file,
    )
    app = create_app(cfg)
    return app, priv_pem, pub_pem


def make_service_headers(private_key_pem: str, issuer: str = "AUTH_SERVICE_P1") -> dict[str, str]:
    """Genera cabeceras con X-Service-Token valido."""
    token = sign_service_token(
        private_key_pem=private_key_pem,
        issuer=issuer,
        audience="AUDIT_SERVICE_P1",
    )
    return {"X-Service-Token": token, "X-Correlation-ID": "corr-aud-001"}
