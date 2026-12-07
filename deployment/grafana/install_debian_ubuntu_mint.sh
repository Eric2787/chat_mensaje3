#!/usr/bin/env bash
set -euo pipefail

# Instalacion nativa de Grafana OSS en Debian / Ubuntu / Linux Mint (sin contenedores)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMD_DIR="$(cd "${SCRIPT_DIR}/../systemd" && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecute este script como root o mediante sudo." >&2
  exit 1
fi

apt-get update
apt-get install -y --no-install-recommends apt-transport-https software-properties-common wget gpg ca-certificates

mkdir -p /etc/apt/keyrings
wget -q -O - https://apt.grafana.com/gpg.key | gpg --dearmor | tee /etc/apt/keyrings/grafana.gpg >/dev/null
echo "deb [signed-by=/etc/apt/keyrings/grafana.gpg] https://apt.grafana.com stable main" > /etc/apt/sources.list.d/grafana.list

apt-get update
apt-get install -y grafana

mkdir -p /etc/grafana/provisioning/datasources /etc/grafana/provisioning/dashboards/json
install -m 0644 "${SCRIPT_DIR}/provisioning/datasources/prometheus.yaml" /etc/grafana/provisioning/datasources/prometheus.yaml
install -m 0644 "${SCRIPT_DIR}/provisioning/dashboards/provider.yaml" /etc/grafana/provisioning/dashboards/provider.yaml
install -m 0644 "${SCRIPT_DIR}/dashboards/"*.json /etc/grafana/provisioning/dashboards/json/
install -m 0644 "${SYSTEMD_DIR}/grafana-server.service" /etc/systemd/system/grafana-server.service

chown -R grafana:grafana /etc/grafana/provisioning /var/lib/grafana /var/log/grafana

systemctl daemon-reload
systemctl enable --now grafana-server.service
systemctl status grafana-server.service --no-pager
