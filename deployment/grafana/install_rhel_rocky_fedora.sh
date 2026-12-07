#!/usr/bin/env bash
set -euo pipefail

# Instalacion nativa de Grafana OSS en RHEL / Rocky Linux / Fedora (sin contenedores)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMD_DIR="$(cd "${SCRIPT_DIR}/../systemd" && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecute este script como root o mediante sudo." >&2
  exit 1
fi

cat <<'EOF' > /etc/yum.repos.d/grafana.repo
[grafana]
name=grafana
baseurl=https://rpm.grafana.com
repo_gpgcheck=1
enabled=1
gpgcheck=1
gpgkey=https://rpm.grafana.com/gpg.key
sslverify=1
sslcacert=/etc/pki/tls/certs/ca-bundle.crt
EOF

dnf install -y grafana

mkdir -p /etc/grafana/provisioning/datasources /etc/grafana/provisioning/dashboards/json
install -m 0644 "${SCRIPT_DIR}/provisioning/datasources/prometheus.yaml" /etc/grafana/provisioning/datasources/prometheus.yaml
install -m 0644 "${SCRIPT_DIR}/provisioning/dashboards/provider.yaml" /etc/grafana/provisioning/dashboards/provider.yaml
install -m 0644 "${SCRIPT_DIR}/dashboards/"*.json /etc/grafana/provisioning/dashboards/json/
install -m 0644 "${SYSTEMD_DIR}/grafana-server.service" /etc/systemd/system/grafana-server.service

chown -R grafana:grafana /etc/grafana/provisioning /var/lib/grafana /var/log/grafana

if command -v restorecon >/dev/null 2>&1; then
  restorecon -Rv /etc/grafana /var/lib/grafana /var/log/grafana || true
fi

systemctl daemon-reload
systemctl enable --now grafana-server.service
systemctl status grafana-server.service --no-pager
