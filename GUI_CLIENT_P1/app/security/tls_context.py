"""Construccion estricta de SSLContext para conexiones HTTPS/WSS hacia Gateway."""

from __future__ import annotations

import ssl
from pathlib import Path

import certifi


def build_strict_tls_context(ca_file: Path | None = None) -> ssl.SSLContext:
    """Crea SSLContext TLS >= 1.2 con verificacion obligatoria de certificado y hostname."""
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    if ca_file is not None:
        if not ca_file.exists():
            raise FileNotFoundError(f"No existe el archivo de CA configurado: {ca_file}")
        context.load_verify_locations(cafile=str(ca_file))
    else:
        context.load_verify_locations(cafile=certifi.where())
    return context
