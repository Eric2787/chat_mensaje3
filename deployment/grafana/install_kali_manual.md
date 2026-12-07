# Instalación Manual Nativa de Grafana en Kali Linux (Sin Contenedores)

## 1. Requisitos Previos
- VM de observabilidad (`192.168.10.18`) con Prometheus corriendo en `192.168.10.18:9091`.

## 2. Repositorio Oficial de Grafana OSS
```bash
sudo apt-get update
sudo apt-get install -y apt-transport-https software-properties-common wget gpg
sudo mkdir -p /etc/apt/keyrings
wget -q -O - https://apt.grafana.com/gpg.key | gpg --dearmor | sudo tee /etc/apt/keyrings/grafana.gpg >/dev/null
echo "deb [signed-by=/etc/apt/keyrings/grafana.gpg] https://apt.grafana.com stable main" | sudo tee /etc/apt/sources.list.d/grafana.list
sudo apt-get update
sudo apt-get install -y grafana
```

## 3. Despliegue de Provisioning y Dashboards
```bash
sudo mkdir -p /etc/grafana/provisioning/datasources /etc/grafana/provisioning/dashboards/json
sudo install -m 0644 deployment/grafana/provisioning/datasources/prometheus.yaml /etc/grafana/provisioning/datasources/prometheus.yaml
sudo install -m 0644 deployment/grafana/provisioning/dashboards/provider.yaml /etc/grafana/provisioning/dashboards/provider.yaml
sudo install -m 0644 deployment/grafana/dashboards/*.json /etc/grafana/provisioning/dashboards/json/
sudo install -m 0644 deployment/systemd/grafana-server.service /etc/systemd/system/grafana-server.service
sudo chown -R grafana:grafana /etc/grafana/provisioning /var/lib/grafana /var/log/grafana
```

## 4. Arranque y Verificación
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now grafana-server.service
sudo systemctl status grafana-server.service
```

Acceda a `http://192.168.10.18:3000` (cambie la contraseña inicial de `admin` inmediatamente tras el primer inicio de sesión).
