#!/usr/bin/env bash
set -euo pipefail

# Emite un certificado TLS + clave privada independiente para cada microservicio (soporte TLS y mTLS)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CA_DIR="${CA_DIR:-/etc/chat-distribuido/certs/ca}"
OUT_DIR="${1:-/etc/chat-distribuido/certs/services}"
DAYS="${CERT_DAYS:-825}"

CA_KEY="${CA_DIR}/ca.key"
CA_CRT="${CA_DIR}/ca.crt"

if [[ ! -f "$CA_KEY" || ! -f "$CA_CRT" ]]; then
  echo "CA no encontrada en ${CA_DIR}. Ejecute primero generate_internal_ca.sh." >&2
  exit 1
fi

mkdir -p "$OUT_DIR"
chmod 750 "$OUT_DIR"

declare -A SERVICE_IPS=(
  ["gateway"]="192.168.10.10"
  ["authentication"]="192.168.10.11"
  ["user"]="192.168.10.12"
  ["message"]="192.168.10.13"
  ["history"]="192.168.10.14"
  ["encryption"]="192.168.10.15"
  ["audit"]="192.168.10.16"
  ["database"]="192.168.10.17"
  ["monitoring"]="192.168.10.18"
)

for svc in "${!SERVICE_IPS[@]}"; do
  ip="${SERVICE_IPS[$svc]}"
  svc_dir="${OUT_DIR}/${svc}"
  mkdir -p "$svc_dir"

  key_file="${svc_dir}/${svc}.key"
  csr_file="${svc_dir}/${svc}.csr"
  crt_file="${svc_dir}/${svc}.crt"
  ext_file="${svc_dir}/${svc}_ext.cnf"

  cat > "$ext_file" <<EOF
basicConstraints = CA:FALSE
keyUsage = critical, digitalSignature, keyEncipherment
extendedKeyUsage = serverAuth, clientAuth
subjectKeyIdentifier = hash
authorityKeyIdentifier = keyid,issuer
subjectAltName = @alt_names

[alt_names]
DNS.1 = ${svc}.chat-distribuido.local
DNS.2 = ${svc}-service-p1
DNS.3 = localhost
IP.1 = ${ip}
IP.2 = 127.0.0.1
EOF

  openssl genrsa -out "$key_file" 2048
  chmod 600 "$key_file"

  openssl req -new \
    -key "$key_file" \
    -subj "/C=ES/ST=Madrid/L=Madrid/O=ChatDistribuidoP1/OU=${svc}/CN=${svc}.chat-distribuido.local" \
    -out "$csr_file"

  openssl x509 -req \
    -in "$csr_file" \
    -CA "$CA_CRT" \
    -CAkey "$CA_KEY" \
    -CAcreateserial \
    -out "$crt_file" \
    -days "$DAYS" \
    -sha256 \
    -extfile "$ext_file"

  chmod 644 "$crt_file"
  rm -f "$csr_file" "$ext_file"
  echo "[+] Certificado emitido para ${svc} (${ip}): ${crt_file}"
done
