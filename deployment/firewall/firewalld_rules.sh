#!/usr/bin/env bash
set -euo pipefail

# Reglas de Firewall de Minimo Privilegio para RHEL / Rocky Linux / Fedora (firewalld)
# Uso: sudo ./firewalld_rules.sh <rol>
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

systemctl enable --now firewalld
firewall-cmd --set-default-zone=drop

# Permitir SSH unicamente desde la subred administrativa
firewall-cmd --permanent --zone=drop --add-rich-rule="rule family='ipv4' source address='${ADMIN_CIDR}' service name='ssh' accept"

allow_from() {
  local src_ip="$1"
  local port="$2"
  firewall-cmd --permanent --zone=drop --add-rich-rule="rule family='ipv4' source address='${src_ip}' port protocol='tcp' port='${port}' accept"
}

case "$ROLE" in
  gateway)
    # El cliente GUI solo accede al Gateway (8000)
    allow_from "$CLIENT_CIDR" 8000
    allow_from "192.168.10.18/32" 8000
    ;;
  authentication)
    allow_from "192.168.10.10/32" 8001
    allow_from "192.168.10.12/32" 8001
    allow_from "192.168.10.13/32" 8001
    allow_from "192.168.10.14/32" 8001
    allow_from "192.168.10.18/32" 8001
    ;;
  user)
    allow_from "192.168.10.10/32" 8002
    allow_from "192.168.10.13/32" 8002
    allow_from "192.168.10.14/32" 8002
    allow_from "192.168.10.18/32" 8002
    ;;
  message)
    allow_from "192.168.10.10/32" 8003
    allow_from "192.168.10.18/32" 8003
    ;;
  history)
    allow_from "192.168.10.10/32" 8004
    allow_from "192.168.10.13/32" 8004
    allow_from "192.168.10.18/32" 8004
    ;;
  encryption)
    allow_from "192.168.10.13/32" 8006
    allow_from "192.168.10.14/32" 8006
    allow_from "192.168.10.18/32" 8006
    ;;
  audit)
    for ip in 192.168.10.10 192.168.10.11 192.168.10.12 192.168.10.13 192.168.10.14 192.168.10.16 192.168.10.18; do
      allow_from "${ip}/32" 8005
    done
    ;;
  database)
    # Solo servicios backend internos y Monitoring acceden a DATABASE_SERVICE_P1 (8007)
    for ip in 192.168.10.11 192.168.10.12 192.168.10.13 192.168.10.14 192.168.10.15 192.168.10.16 192.168.10.18; do
      allow_from "${ip}/32" 8007
    done
    ;;
  monitoring)
    allow_from "$ADMIN_CIDR" 9090
    allow_from "$ADMIN_CIDR" 9091
    allow_from "$ADMIN_CIDR" 3000
    ;;
  oracle)
    # Unicamente DATABASE_SERVICE_P1 (192.168.10.17) puede conectar a Oracle 19c (1521)
    allow_from "192.168.10.17/32" 1521
    ;;
  *)
    echo "Rol desconocido: $ROLE" >&2
    exit 1
    ;;
esac

firewall-cmd --reload
firewall-cmd --zone=drop --list-all
