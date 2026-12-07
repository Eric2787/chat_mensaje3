#!/usr/bin/env bash
set -euo pipefail

# Instalacion nativa de Prometheus en Arch Linux / CachyOS (sin contenedores)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYSTEMD_DIR="$(cd "${SCRIPT_DIR}/../systemd" && pwd)"

if [[ $EUID -ne 0 ]]; then
  echo "Ejecute este script como root o mediante sudo." >&2
  exit 1
fi

pacman -Sy --noconfirm --needed prometheus

if ! id -u prometheus >/dev/null 2>&1; then
  useradd --system --no-create-home --shell /usr/bin/nologin prometheus
fi

mkdir -p /etc/prometheus /var/lib/prometheus /var/log/prometheus

if [[ -x /usr/bin/prometheus && ! -e /usr/local/bin/prometheus ]]; then
  ln -s /usr/bin/prometheus /usr/local/bin/prometheus
fi
if [[ -x /usr/bin/promtool && ! -e /usr/local/bin/promtool ]]; then
  ln -s /usr/bin/promtool /usr/local/bin/promtool
fi

install -m 0644 "${SCRIPT_DIR}/prometheus.yml" /etc/prometheus/prometheus.yml
install -m 0644 "${SCRIPT_DIR}/alerts.yml" /etc/prometheus/alerts.yml
install -m 0644 "${SYSTEMD_DIR}/prometheus.service" /etc/systemd/system/prometheus.service

chown -R prometheus:prometheus /etc/prometheus /var/lib/prometheus /var/log/prometheus

promtool check config /etc/prometheus/prometheus.yml
promtool check rules /etc/prometheus/alerts.yml

systemctl daemon-reload
systemctl enable --now prometheus.service
systemctl status prometheus.service --no-pager
