"""Sonda de salud HTTP para ENCRYPTION_SERVICE_P1."""

from __future__ import annotations

import os
import sys
import urllib.request


def main() -> int:
    """Consulta /health/ready y retorna 0 si responde HTTP 200."""
    port = os.getenv("PORT", "8006")
    scheme = "https" if os.getenv("TLS_ENABLED", "false").lower() == "true" else "http"
    url = f"{scheme}://127.0.0.1:{port}/health/ready"
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:  # noqa: S310
            return 0 if resp.status == 200 else 1
    except Exception as exc:
        print(f"Health check failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
