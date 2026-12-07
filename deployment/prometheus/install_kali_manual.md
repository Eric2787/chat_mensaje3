# Instalación Manual Nativa de Prometheus en Kali Linux (Sin Contenedores)

## 1. Requisitos Previos
- VM de observabilidad (`192.168.10.18`) con Kali Linux actualizado.
- Acceso de red desde `192.168.10.18` hacia los puertos `8000-8008` de `192.168.10.10..18`.

## 2. Descarga y Verificación de Binarios Oficiales
```bash
PROM_VERSION="2.55.1"
curl -fsSLO "https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}/prometheus-${PROM_VERSION}.linux-amd64.tar.gz"
curl -fsSLO "https://github.com/prometheus/prometheus/releases/download/v${PROM_VERSION}/sha256sums.txt"
sha256sum --ignore-missing -c sha256sums.txt
```

## 3. Usuario del Sistema y Directorios
```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin prometheus
sudo mkdir -p /etc/prometheus/consoles /etc/prometheus/console_libraries /var/lib/prometheus /var/log/prometheus
```

## 4. Instalación de Binarios y Configuración
```bash
tar -xzf "prometheus-${PROM_VERSION}.linux-amd64.tar.gz"
cd "prometheus-${PROM_VERSION}.linux-amd64"
sudo install -m 0755 prometheus /usr/local/bin/prometheus
sudo install -m 0755 promtool /usr/local/bin/promtool
sudo cp -r consoles/* /etc/prometheus/consoles/
sudo cp -r console_libraries/* /etc/prometheus/console_libraries/
```

Copie los archivos del proyecto:
```bash
sudo install -m 0644 deployment/prometheus/prometheus.yml /etc/prometheus/prometheus.yml
sudo install -m 0644 deployment/prometheus/alerts.yml /etc/prometheus/alerts.yml
sudo install -m 0644 deployment/systemd/prometheus.service /etc/systemd/system/prometheus.service
sudo chown -R prometheus:prometheus /etc/prometheus /var/lib/prometheus /var/log/prometheus
```

## 5. Validación y Arranque
```bash
promtool check config /etc/prometheus/prometheus.yml
promtool check rules /etc/prometheus/alerts.yml
sudo systemctl daemon-reload
sudo systemctl enable --now prometheus.service
sudo systemctl status prometheus.service
```

Verifique el estado en `http://192.168.10.18:9091/targets`.
