# Instalación Nativa de Grafana — `chat_distribuido_p1`

Esta guía detalla la instalación nativa de **Grafana** en `vm-observability-p1` (`192.168.10.18:3000`) **sin utilizar contenedores**, cubriendo las 8 distribuciones Linux soportadas y Windows 11.

---

## 1. Instalación por Distribución Linux (Paquetes Nativos + `systemd`)

### 1.1 Rocky Linux 9+ y Fedora 40+ (`dnf`)
```bash
sudo tee /etc/yum.repos.d/grafana.repo > /dev/null <<'EOF'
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

sudo dnf install -y grafana
sudo systemctl enable --now grafana-server
```

### 1.2 Debian 12+, Ubuntu 24.04+, Linux Mint 22+ y Kali Linux (`apt`)
```bash
sudo apt update
sudo apt install -y apt-transport-https software-properties-common wget gnupg
sudo mkdir -p /etc/apt/keyrings/
wget -q -O - https://apt.grafana.com/gpg.key | gpg --dearmor | sudo tee /etc/apt/keyrings/grafana.gpg > /dev/null
echo "deb [signed-by=/etc/apt/keyrings/grafana.gpg] https://apt.grafana.com stable main" | \
  sudo tee /etc/apt/sources.list.d/grafana.list

sudo apt update
sudo apt install -y grafana
sudo systemctl enable --now grafana-server
```

### 1.3 Arch Linux y CachyOS (`pacman`)
```bash
sudo pacman -Syu --noconfirm
sudo pacman -S --needed --noconfirm grafana
sudo systemctl enable --now grafana
```

---

## 2. Instalación Nativa en Windows 11

1. Descargar el instalador `.msi` oficial o paquete ZIP de Grafana OSS para Windows desde `grafana.com/grafana/download`.
2. Instalar en `C:\Program Files\GrafanaLabs\grafana\` (el instalador `.msi` registra automáticamente el servicio nativo `Grafana` en Windows Services).
3. Verificar estado del servicio en PowerShell:
   ```powershell
   Get-Service -Name Grafana
   Start-Service -Name Grafana
   ```
4. Acceder localmente en `https://localhost:3000` (tras habilitar TLS en `conf\custom.ini`).

---

## 3. Endurecimiento Inicial de Grafana (`/etc/grafana/grafana.ini`)

1. Configurar HTTPS en Grafana (usando certificado emitido por la CA interna):
   ```ini
   [server]
   protocol = https
   http_addr = 192.168.10.18
   http_port = 3000
   cert_file = /etc/grafana/certs/grafana.crt
   cert_key = /etc/grafana/certs/grafana.key

   [security]
   disable_initial_admin_creation = false
   cookie_secure = true
   cookie_samesite = strict
   strict_transport_security = true

   [users]
   allow_sign_up = false
   ```
2. Cambiar la contraseña inicial `admin` inmediatamente tras el primer inicio de sesión.
3. Restringir en firewall el puerto `3000/tcp` únicamente a la subred de administración/operadores (`192.168.10.5/32`).

---

## 4. Configuración de Datasource Prometheus y Tableros

1. En **Connections -> Data sources -> Add data source -> Prometheus**:
   - **URL:** `http://127.0.0.1:9090` (si Grafana y Prometheus residen en `vm-observability-p1`).
   - Guardar y ejecutar **Save & test**.
2. Importar el tablero provisto en `deployment/observability/grafana_dashboard.json` (o crear paneles con las métricas expuestas por los 10 servicios):
   - Estado `up` de cada uno de los 9 servicios HTTP + `MONITORING_SERVICE_P1`.
   - Tasa de peticiones (`rate(http_requests_total[5m])`) por servicio y código de estado (`2xx`, `4xx`, `5xx`).
   - Latencia p95 (`histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[5m])) by (le, service_name))`).
   - Conexiones WebSocket activas en `GATEWAY_SERVICE_P1`.
   - Fallos de login, bloqueos de cuenta y eventos de reuso de refresh tokens.
   - Estado del pool Oracle (`min`/`max`/activas) en `DATABASE_SERVICE_P1`.
