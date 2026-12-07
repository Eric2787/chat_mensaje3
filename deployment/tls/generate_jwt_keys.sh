#!/usr/bin/env bash
set -euo pipefail

# Genera un par de claves RSA independiente por cada servicio para firmar/verificar X-Service-Token
# y un par de claves RSA dedicado para JWT de usuario (emitido por AUTHENTICATION_SERVICE_P1).

OUT_DIR="${1:-/etc/chat-distribuido/keys}"
KEY_BITS="${KEY_BITS:-2048}"

mkdir -p "${OUT_DIR}/services" "${OUT_DIR}/user_jwt"
chmod 750 "$OUT_DIR"

SERVICES=(
  "gateway"
  "authentication"
  "user"
  "message"
  "history"
  "encryption"
  "audit"
  "database"
  "monitoring"
)

for svc in "${SERVICES[@]}"; do
  priv="${OUT_DIR}/services/${svc}_service_token_private.pem"
  pub="${OUT_DIR}/services/${svc}_service_token_public.pem"
  openssl genpkey -algorithm RSA -pkeyopt "rsa_keygen_bits:${KEY_BITS}" -out "$priv"
  openssl pkey -in "$priv" -pubout -out "$pub"
  chmod 600 "$priv"
  chmod 644 "$pub"
  echo "[+] Par RSA X-Service-Token generado para ${svc}"
done

USER_PRIV="${OUT_DIR}/user_jwt/user_jwt_private.pem"
USER_PUB="${OUT_DIR}/user_jwt/user_jwt_public.pem"
openssl genpkey -algorithm RSA -pkeyopt "rsa_keygen_bits:${KEY_BITS}" -out "$USER_PRIV"
openssl pkey -in "$USER_PRIV" -pubout -out "$USER_PUB"
chmod 600 "$USER_PRIV"
chmod 644 "$USER_PUB"

echo "[+] Par RSA JWT de usuario generado en ${OUT_DIR}/user_jwt"
