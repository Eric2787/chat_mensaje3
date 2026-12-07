# Despliegue en Linux — `chat_distribuido_p1`

Esta guía describe la instalación nativa de cada microservicio de `chat_distribuido_p1` sobre máquinas virtuales independientes en **8 distribuciones Linux**:
1. **Rocky Linux** (9+)
2. **Kali Linux**
3. **Debian** (12+)
4. **Fedora** (40+)
5. **Ubuntu** (24.04+)
6. **Linux Mint** (22+)
7. **Arch Linux**
8. **CachyOS**

> **Política obligatoria:** Prohibido el uso de Docker, Podman, Kubernetes, Helm o imágenes OCI. Todo servicio corre directamente sobre el SO nativo en un entorno virtual `.venv` bajo `systemd`.

---

## 1. Requisitos Previos por Distribución

### 1.1 Rocky Linux 9+ (`dnf`)
```bash
sudo dnf update -y
sudo dnf groupinstall -y "Development Tools"
sudo dnf install -y git curl openssl ca-certificates firewalld jq sqlite \
  gcc make zlib-devel bzip2-devel readline-devel sqlite-devel \
  openssl-devel tk-devel libffi-devel xz-devel

# Instalar Python 3.14 (desde repositorio EPEL/compilacion oficial si no esta en AppStream)
curl -O https://www.python.org/ftp/python/3.14.0/Python-3.14.0.tgz
tar -xzf Python-3.14.0.tgz
cd Python-3.14.0
./configure --enable-optimizations --prefix=/usr/local
make -j"$(nproc)"
sudo make altinstall
python3.14 --version
```

### 1.2 Fedora 40+ (`dnf`)
```bash
sudo dnf upgrade --refresh -y
sudo dnf install -y python3.14 python3.14-devel python3.14-pip git curl openssl \
  ca-certificates firewalld jq gcc libffi-devel openssl-devel
# Si python3.14 aun no esta disponible en la rama de Fedora instalada, compilar altinstall en /usr/local como en 1.1
python3.14 --version
```

### 1.3 Debian 12+ (`apt`)
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl openssl ca-certificates ufw jq build-essential \
  zlib1g-dev libncurses5-dev libgdbm-dev libnss3-dev libssl-dev \
  libreadline-dev libffi-dev libsqlite3-dev libbz2-dev liblzma-dev tk-dev

# Si Debian no incluye python3.14 en los repositorios estables, compilar altinstall:
curl -O https://www.python.org/ftp/python/3.14.0/Python-3.14.0.tgz
tar -xzf Python-3.14.0.tgz
cd Python-3.14.0
./configure --enable-optimizations --prefix=/usr/local
make -j"$(nproc)"
sudo make altinstall
python3.14 --version
```

### 1.4 Ubuntu 24.04+ (`apt`)
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y software-properties-common git curl openssl ca-certificates ufw jq \
  build-essential libssl-dev libffi-dev zlib1g-dev libbz2-dev libreadline-dev libsqlite3-dev
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.14 python3.14-venv python3.14-dev
python3.14 --version
```

### 1.5 Linux Mint 22+ (`apt`)
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y software-properties-common git curl openssl ca-certificates ufw jq \
  build-essential libssl-dev libffi-dev zlib1g-dev
sudo add-apt-repository -y ppa:deadsnakes/ppa
sudo apt update
sudo apt install -y python3.14 python3.14-venv python3.14-dev
python3.14 --version
```

### 1.6 Kali Linux (`apt`)
```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git curl openssl ca-certificates ufw jq build-essential \
  libssl-dev libffi-dev zlib1g-dev libbz2-dev libreadline-dev libsqlite3-dev liblzma-dev

# Si python3.14 no esta en kali-rolling al momento de instalar, compilar altinstall:
curl -O https://www.python.org/ftp/python/3.14.0/Python-3.14.0.tgz
tar -xzf Python-3.14.0.tgz
cd Python-3.14.0
./configure --enable-optimizations --prefix=/usr/local
make -j"$(nproc)"
sudo make altinstall
python3.14 --version
```

### 1.7 Arch Linux (`pacman`)
```bash
sudo pacman -Syu --noconfirm
sudo pacman -S --needed --noconfirm python git curl openssl ca-certificates nftables jq base-devel
# Verificar version (si Arch provee 3.14+ en extra, usar python; si se requiere 3.14 exacta, usar pyenv o altinstall)
python --version
```

### 1.8 CachyOS (`pacman`)
```bash
sudo pacman -Syu --noconfirm
sudo pacman -S --needed --noconfirm python git curl openssl ca-certificates nftables jq base-devel
python --version
```

> **Nota para `GUI_CLIENT_P1` en Linux:** Si la VM o estación ejecuta el cliente gráfico `PySide6`, instalar adicionalmente dependencias X11/Wayland/Qt (`libxcb-cursor0`, `libegl1`, `libgl1`, `libxkbcommon-x11-0` en Debian/Ubuntu/Mint/Kali; `mesa-libGL`, `libxkbcommon-x11` en Rocky/Fedora; `qt6-base` / `libxkbcommon-x11` en Arch/CachyOS).

---

## 2. Creación de Usuario Técnico y Estructura de Directorios

Ejemplo para desplegar `MESSAGE_SERVICE_P1` en `vm-message-p1` (repetir cambiando el nombre del servicio y usuario en cada VM):

```bash
SVC_USER="svc-chat-message"
SVC_DIR="message_service"

# Usuario sin shell interactivo ni home
sudo useradd --system --no-create-home --shell /usr/sbin/nologin "${SVC_USER}" || \
  sudo useradd --system --no-create-home --shell /sbin/nologin "${SVC_USER}"

sudo mkdir -p /opt/chat_distribuido_p1
sudo mkdir -p /etc/chat_distribuido_p1/certs
sudo mkdir -p /var/log/chat_distribuido_p1/${SVC_DIR}
```

---

## 3. Instalación del Código, `.venv` y Permisos Seguros

```bash
# Clonar o copiar el artefacto verificado en /opt/chat_distribuido_p1
sudo git clone <URL_REPOSITORIO_INTERNO> /opt/chat_distribuido_p1
cd /opt/chat_distribuido_p1

# Crear entorno virtual aislado con Python 3.14 (propiedad de root, solo lectura para el servicio)
sudo python3.14 -m venv /opt/chat_distribuido_p1/.venv
sudo /opt/chat_distribuido_p1/.venv/bin/pip install --upgrade pip wheel
sudo /opt/chat_distribuido_p1/.venv/bin/pip install -r /opt/chat_distribuido_p1/${SVC_DIR}/requirements.txt

# Copiar plantilla .env y configurar secretos reales fuera de Git
sudo cp /opt/chat_distribuido_p1/${SVC_DIR}/config/service.env.example /etc/chat_distribuido_p1/${SVC_DIR}.env
sudo nano /etc/chat_distribuido_p1/${SVC_DIR}.env

# Aplicar permisos estrictos (prevencion de manipulacion y lectura no autorizada)
sudo chown -R root:root /opt/chat_distribuido_p1
sudo chmod -R a+rX,go-w /opt/chat_distribuido_p1
sudo chown root:${SVC_USER} /etc/chat_distribuido_p1/${SVC_DIR}.env
sudo chmod 0640 /etc/chat_distribuido_p1/${SVC_DIR}.env
sudo chown -R ${SVC_USER}:${SVC_USER} /var/log/chat_distribuido_p1/${SVC_DIR}
sudo chmod 0750 /var/log/chat_distribuido_p1/${SVC_DIR}
```

> **Importante:** En Rocky Linux / Fedora con **SELinux** en modo `Enforcing`, asegurar que la etiqueta de contexto permite ejecución en `/opt/chat_distribuido_p1/.venv/bin/python`:
> ```bash
> sudo semanage fcontext -a -t bin_t "/opt/chat_distribuido_p1/\.venv/bin(/.*)?"
> sudo restorecon -Rv /opt/chat_distribuido_p1/.venv
> ```

---

## 4. Configuración de Unidad `systemd` Endurecida

Crear `/etc/systemd/system/chat-message.service` (adaptar servicio, puerto y usuario por VM):

```ini
[Unit]
Description=chat_distribuido_p1 - MESSAGE_SERVICE_P1
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=svc-chat-message
Group=svc-chat-message
WorkingDirectory=/opt/chat_distribuido_p1/message_service
EnvironmentFile=/etc/chat_distribuido_p1/message_service.env
Environment="PYTHONPATH=/opt/chat_distribuido_p1"
ExecStart=/opt/chat_distribuido_p1/.venv/bin/python /opt/chat_distribuido_p1/message_service/run.py
Restart=always
RestartSec=5
TimeoutStopSec=20

# Endurecimiento systemd
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=strict
ProtectHome=yes
ReadWritePaths=/var/log/chat_distribuido_p1/message_service
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
CapabilityBoundingSet=

[Install]
WantedBy=multi-user.target
```

Habilitar y verificar:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now chat-message.service
sudo systemctl status chat-message.service
sudo journalctl -u chat-message.service -n 50 --no-pager
```

---

## 5. Checklist Final de Verificación por VM Linux

1. Confirmar que el servicio responde en `https://<ip>:<puerto>/health/live` y `/health/ready` usando mTLS (`ca.crt` + certificado cliente).
2. Confirmar que el firewall (`firewalld`, `ufw` o `nftables`) está activo y en política `DROP`/`DENY` por defecto ([docs/FIREWALL_RULES.md](docs/FIREWALL_RULES.md)).
3. Verificar permisos de `.env` y `.key` (`find /etc/chat_distribuido_p1 -perm /027`).
4. Confirmar sincronización horaria NTP (`timedatectl status`) para validez de JWT, logs UTC y TLS.
