#!/usr/bin/env bash
set -euo pipefail

# Genera la Autoridad Certificadora (CA) interna privada de chat_distribuido_p1
OUT_DIR="${1:-/etc/chat-distribuido/certs/ca}"
DAYS="${CA_DAYS:-3650}"

mkdir -p "$OUT_DIR"
chmod 700 "$OUT_DIR"

CA_KEY="${OUT_DIR}/ca.key"
CA_CRT="${OUT_DIR}/ca.crt"

if [[ -f "$CA_KEY" || -f "$CA_CRT" ]]; then
  echo "La CA ya existe en ${OUT_DIR}. Elimine o rote manualmente si desea regenerarla." >&2
  exit 1
fi

openssl genrsa -out "$CA_KEY" 4096
chmod 600 "$CA_KEY"

openssl req -x509 -new -nodes \
  -key "$CA_KEY" \
  -sha256 \
  -days "$DAYS" \
  -subj "/C=ES/ST=Madrid/L=Madrid/O=ChatDistribuidoP1/OU=SecurityCA/CN=ChatDistribuidoP1-Internal-CA" \
  -extensions v3_ca \
  -config "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/openssl_service.cnf" \
  -out "$CA_CRT"

chmod 644 "$CA_CRT"
echo "[+] CA interna generada en ${OUT_DIR} (ca.crt / ca.key)"
