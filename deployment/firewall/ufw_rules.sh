#!/usr/bin/env bash
set -euo pipefail

# Reglas de Firewall de Minimo Privilegio para Debian / Ubuntu / Linux Mint / Kali (UFW)
# Uso: sudo ./ufw_rules.sh <rol>
# Roles: gateway | authentication | user | message | history | encryption | audit | database | monitoring | oracle

ROLE="${1:-}"
ADMIN_CIDR="${ADMIN_CIDR:-192.168.10.0/24}"
CLIENT_CIDR="${CLIENT_CIDR:-192.168.10.0/24}"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecute este script como root o mediante sudo." >&2
  exit 1
fi

if [[ -z "$ROLE" ]]; then
  echo "Uso: $0 <gateway|authentication|user|message|history|encryption|audit|database|monitoring|oracle>" >&2
  exit 1
fi

ufw --force reset
ufw default deny incoming
ufw default allow outgoing

# SSH administrativo restringido
ufw allow from "$ADMIN_CIDR" to any port 22 proto tcp comment "SSH administrativo"

allow_from() {
  local src="$1"
  local port="$2"
  local desc="$3"
  ufw allow from "$src" to any port "$port" proto tcp comment "$desc"
}

case "$ROLE" in
  gateway)
    # GUI Client solo accede a Gateway (8000)
    allow_from "$CLIENT_CIDR" 8000 "GUI Client -> Gateway"
    allow_from "192.168.10.18" 8000 "Monitoring/Prometheus -> Gateway"
    ;;
  authentication)
    allow_from "192.168.10.10" 8001 "Gateway -> Auth"
    allow_from "192.168.10.12" 8001 "User -> Auth"
    allow_from "192.168.10.13" 8001 "Message -> Auth"
    allow_from "192.168.10.14" 8001 "History -> Auth"
    allow_from "192.168.10.18" 8001 "Monitoring/Prometheus -> Auth"
    ;;
  user)
    allow_from "192.168.10.10" 8002 "Gateway -> User"
    allow_from "192.168.10.13" 8002 "Message -> User"
    allow_from "192.168.10.14" 8002 "History -> User"
    allow_from "192.168.10.18" 8002 "Monitoring/Prometheus -> User"
    ;;
  message)
    allow_from "192.168.10.10" 8003 "Gateway -> Message"
    allow_from "192.168.10.18" 8003 "Monitoring/Prometheus -> Message"
    ;;
  history)
    allow_from "192.168.10.10" 8004 "Gateway -> History"
    allow_from "192.168.10.13" 8004 "Message -> History"
    allow_from "192.168.10.18" 8004 "Monitoring/Prometheus -> History"
    ;;
  encryption)
    allow_from "192.168.10.13" 8006 "Message -> Encryption"
    allow_from "192.168.10.14" 8006 "History -> Encryption"
    allow_from "192.168.10.18" 8006 "Monitoring/Prometheus -> Encryption"
    ;;
  audit)
    for ip in 192.168.10.10 192.168.10.11 192.168.10.12 192.168.10.13 192.168.10.14 192.168.10.16 192.168.10.18; do
      allow_from "$ip" 8005 "Internal/Monitoring -> Audit"
    done
    ;;
  database)
    for ip in 192.168.10.11 192.168.10.12 192.168.10.13 192.168.10.14 192.168.10.15 192.168.10.16 192.168.10.18; do
      allow_from "$ip" 8007 "Backend/Monitoring -> Database"
    done
    ;;
  monitoring)
    allow_from "$ADMIN_CIDR" 9090 "Admin -> Monitoring API"
    allow_from "$ADMIN_CIDR" 9091 "Admin -> Prometheus"
    allow_from "$ADMIN_CIDR" 3000 "Admin -> Grafana"
    ;;
  oracle)
    # Unicamente DATABASE_SERVICE_P1 (192.168.10.17) accede a Oracle 19c (1521)
    allow_from "192.168.10.17" 1521 "DATABASE_SERVICE_P1 -> Oracle 19c"
    ;;
  *)
    echo "Rol desconocido: $ROLE" >&2
    exit 1
    ;;
esac

ufw --force enable
ufw status verbose
