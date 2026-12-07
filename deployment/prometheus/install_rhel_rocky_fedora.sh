#!/usr/bin/env bash
set -euo pipefail

# Instalacion nativa de Prometheus en RHEL / Rocky Linux / Fedora (sin contenedores)
PROM_VERSION="2.55.1"
ARCH="amd64"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMD_DIR="$(cd "${SCRIPT_DIR}/../systemd" && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecute este script como root o mediante sudo." >&2
  exit 1
fi

dnf install -y curl tar ca-certificates policycoreutils-python-utils

if ! id -u prometheus >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /sbin/nologin prometheus
fi

mkdir -p /etc/prometheus /etc/prometheus/consoles /etc/prometheus/console_libraries /var/lib/prometheus /var/log/prometheus

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

TARBALL="prometheus-${PROM_VERSION}.linux-${ARCH}.tar.gz"
curl -fsSL "https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}/${TARBALL}" -o "${TMP_DIR}/${TARBALL}"
tar -xzf "${TMP_DIR}/${TARBALL}" -C "${TMP_DIR}"

SRC_DIR="${TMP_DIR}/prometheus-${PROM_VERSION}.linux-${ARCH}"
install -m 0755 "${SRC_DIR}/prometheus" /usr/local/bin/prometheus
install -m 0755 "${SRC_DIR}/promtool" /usr/local/bin/promtool
cp -r "${SRC_DIR}/consoles/"* /etc/prometheus/consoles/
cp -r "${SRC_DIR}/console_libraries/"* /etc/prometheus/console_libraries/

install -m 0644 "${SCRIPT_DIR}/prometheus.yml" /etc/prometheus/prometheus.yml
install -m 0644 "${SCRIPT_DIR}/alerts.yml" /etc/prometheus/alerts.yml
install -m 0644 "${SYSTEMD_DIR}/prometheus.service" /etc/systemd/system/prometheus.service

chown -R prometheus:prometheus /etc/prometheus /var/lib/prometheus /var/log/prometheus

if command -v restorecon >/dev/null 2>&1; then
  restorecon -Rv /usr/local/bin/prometheus /etc/prometheus /var/lib/prometheus || true
fi

/usr/local/bin/promtool check config /etc/prometheus/prometheus.yml
/usr/local/bin/promtool check rules /etc/prometheus/alerts.yml

systemctl daemon-reload
systemctl enable --now prometheus.service
systemctl status prometheus.service --no-pager
