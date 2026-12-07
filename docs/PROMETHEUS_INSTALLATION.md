# Instalación Nativa de Prometheus — `chat_distribuido_p1`

Esta guía describe la instalación nativa de **Prometheus** sobre `vm-observability-p1` (`192.168.10.18:9091`) **sin utilizar contenedores** en todas las distribuciones Linux soportadas y en Windows 11.

---

## 1. Instalación en Linux (Binario Oficial con `systemd` — Aplica a las 8 Distros)

El método oficial y consistente para **Rocky Linux, Kali Linux, Debian, Fedora, Ubuntu, Linux Mint, Arch Linux y CachyOS** (además de `pacman -S prometheus` en Arch/CachyOS o `apt install prometheus` en Debian/Ubuntu) consiste en instalar el binario oficial de Prometheus bajo usuario dedicado `prometheus` y servicio `systemd`:

### 1.1 Dependencias por Distro (si se descarga binario oficial)
- **Rocky Linux / Fedora:** `sudo dnf install -y curl tar firewalld`
- **Debian / Ubuntu / Linux Mint / Kali Linux:** `sudo apt update && sudo apt install -y curl tar ufw`
- **Arch Linux / CachyOS:** `sudo pacman -S --needed --noconfirm curl tar nftables` (o paquete nativo `sudo pacman -S --noconfirm prometheus`)

### 1.2 Descarga e Instalación Nativa
```bash
PROM_VER="2.54.1"
sudo useradd --system --no-create-home --shell /sbin/nologin prometheus || true
sudo mkdir -p /etc/prometheus /var/lib/prometheus

curl -LO "https://github.com/prometheus/prometheus/releases/download/v${PROM_VER}/prometheus-${PROM_VER}.linux-amd64.tar.gz"
tar -xzf "prometheus-${PROM_VER}.linux-amd64.tar.gz"
cd "prometheus-${PROM_VER}.linux-amd64"

sudo cp prometheus promtool /usr/local/bin/
sudo cp -r consoles console_libraries /etc/prometheus/
sudo chown -R prometheus:prometheus /etc/prometheus /var/lib/prometheus
sudo chown prometheus:prometheus /usr/local/bin/prometheus /usr/local/bin/promtool
```

### 1.3 Configuración de Scrape mTLS (`/etc/prometheus/prometheus.yml`)
Copiar el certificado de scraper (`prometheus-scraper.crt`, `prometheus-scraper.key`) y `ca.crt` a `/etc/prometheus/certs/` con permisos `0640` propiedad `root:prometheus`:

```yaml
global:
  scrape_interval: 15s
  evaluation_interval: 15s

scrape_configs:
  - job_name: "chat_distribuido_p1_services"
    scheme: https
    metrics_path: /metrics
    tls_config:
      ca_file: /etc/prometheus/certs/ca.crt
      cert_file: /etc/prometheus/certs/prometheus-scraper.crt
      key_file: /etc/prometheus/certs/prometheus-scraper.key
      insecure_skip_verify: false
    static_configs:
      - targets:
          - "gateway.chat.internal:8000"
          - "auth.chat.internal:8001"
          - "user.chat.internal:8002"
          - "message.chat.internal:8003"
          - "history.chat.internal:8004"
          - "audit.chat.internal:8005"
          - "encryption.chat.internal:8006"
          - "database.chat.internal:8007"
          - "monitoring.chat.internal:9090"
```

Validar configuración antes de arrancar:
```bash
promtool check config /etc/prometheus/prometheus.yml
```

### 1.4 Unidad `systemd` (`/etc/systemd/system/prometheus.service`)
```ini
[Unit]
Description=Prometheus Monitoring Server - chat_distribuido_p1
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=prometheus
Group=prometheus
ExecStart=/usr/local/bin/prometheus \
  --config.file=/etc/prometheus/prometheus.yml \
  --storage.tsdb.path=/var/lib/prometheus \
  --storage.tsdb.retention.time=30d \
  --web.listen-address=192.168.10.18:9091 \
  --web.console.templates=/etc/prometheus/consoles \
  --web.console.libraries=/etc/prometheus/console_libraries
Restart=always
RestartSec=5
NoNewPrivileges=yes
ProtectSystem=strict
ReadWritePaths=/var/lib/prometheus

[Install]
WantedBy=multi-user.target
```

Habilitar servicio:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now prometheus
sudo systemctl status prometheus
```

---

## 2. Instalación Nativa en Windows 11

Para pruebas locales o recolección desde host Windows 11:

1. Descargar el paquete ZIP oficial `prometheus-<ver>.windows-amd64.zip` desde `prometheus.io/download`.
2. Extraer en `C:\Monitoring\Prometheus\`.
3. Guardar el archivo `C:\Monitoring\Prometheus\prometheus.yml` apuntando a los endpoints y rutas de certificados Windows (`C:\Monitoring\Prometheus\certs\ca.crt`, etc.).
4. Validar sintaxis y ejecutar:
   ```powershell
   C:\Monitoring\Prometheus\promtool.exe check config C:\Monitoring\Prometheus\prometheus.yml
   C:\Monitoring\Prometheus\prometheus.exe `
     --config.file="C:\Monitoring\Prometheus\prometheus.yml" `
     --storage.tsdb.path="C:\Monitoring\Prometheus\data" `
     --web.listen-address="127.0.0.1:9090"
   ```
5. Opcionalmente registrar como servicio Windows nativo con **NSSM**:
   ```powershell
   nssm install PrometheusP1 "C:\Monitoring\Prometheus\prometheus.exe" "--config.file=C:\Monitoring\Prometheus\prometheus.yml --storage.tsdb.path=C:\Monitoring\Prometheus\data"
   nssm start PrometheusP1
   ```
