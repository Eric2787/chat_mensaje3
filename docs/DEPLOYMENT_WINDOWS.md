# Despliegue en Windows 11 — `chat_distribuido_p1`

Esta guía detalla la instalación nativa de `GUI_CLIENT_P1` (y, en entornos de pruebas o desarrollo Windows 11, la ejecución local de los microservicios Python 3.14) **sin utilizar contenedores**.

---

## 1. Requisitos Previos en Windows 11

1. **Python 3.14 (64 bits)** instalado desde `python.org` o `winget`:
   ```powershell
   winget install --id Python.Python.3.14 -e
   python --version
   ```
2. **Git para Windows** y **OpenSSL** (incluido con Git for Windows o Win64 OpenSSL).
3. Sincronización horaria activa (`w32tm /query /status`) para validar JWT y TLS correctamente.

---

## 2. Instalación de `GUI_CLIENT_P1` (Estación Cliente Windows 11)

Ejecutar en PowerShell (usuario estándar o administrador según ruta de instalación):

```powershell
# 1. Crear directorio de trabajo
New-Item -ItemType Directory -Force -Path "C:\Apps\chat_distribuido_p1"
Set-Location "C:\Apps\chat_distribuido_p1"

# 2. Obtener el codigo fuente verificado
git clone <URL_REPOSITORIO_INTERNO> .

# 3. Crear entorno virtual aislado con Python 3.14
python -m venv C:\Apps\chat_distribuido_p1\.venv
C:\Apps\chat_distribuido_p1\.venv\Scripts\python.exe -m pip install --upgrade pip wheel
C:\Apps\chat_distribuido_p1\.venv\Scripts\pip.exe install -r C:\Apps\chat_distribuido_p1\gui_client\requirements.txt
```

### Configuración Segura del Cliente
1. Copiar la plantilla de configuración:
   ```powershell
   Copy-Item "C:\Apps\chat_distribuido_p1\gui_client\config\service.env.example" "C:\Apps\chat_distribuido_p1\gui_client\.env"
   ```
2. Copiar el certificado público de la CA interna (`ca.crt`, nunca `ca.key`):
   ```powershell
   New-Item -ItemType Directory -Force -Path "C:\Apps\chat_distribuido_p1\certs"
   Copy-Item "\\pki-interna\public\chat-ca.crt" "C:\Apps\chat_distribuido_p1\certs\ca.crt"
   ```
3. Editar `gui_client\.env`:
   ```ini
   GATEWAY_BASE_URL=https://gateway.chat.internal:8000
   GATEWAY_WS_URL=wss://gateway.chat.internal:8000/ws
   TLS_CA_CERT_PATH=C:\Apps\chat_distribuido_p1\certs\ca.crt
   REQUEST_TIMEOUT_SECONDS=10.0
   LOG_DIR=C:\Apps\chat_distribuido_p1\logs\gui_client
   ```
4. Verificar resolución de nombres en `C:\Windows\System32\drivers\etc\hosts` si no hay DNS interno:
   ```text
   192.168.10.11   gateway.chat.internal vm-gateway-p1
   ```
5. Ejecutar la interfaz gráfica:
   ```powershell
   $env:PYTHONPATH = "C:\Apps\chat_distribuido_p1"
   C:\Apps\chat_distribuido_p1\.venv\Scripts\python.exe C:\Apps\chat_distribuido_p1\gui_client\run.py
   ```

---

## 3. Restricción de Permisos NTFS (ACL) en Windows 11

Proteger archivos `.env`, llaves privadas `.key` y logs con `icacls` para eliminar acceso de otros usuarios locales:

```powershell
$envFile = "C:\Apps\chat_distribuido_p1\gui_client\.env"
icacls $envFile /inheritance:r
icacls $envFile /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(R,W)" "SYSTEM:(F)" "Administrators:(F)"
```

---

## 4. Ejecución de Microservicios en Windows 11 (Laboratorio / Desarrollo)

Si se ejecutan servicios backend en una estación o servidor Windows 11 durante pruebas:

1. Instalar dependencias de cada servicio en un `.venv` común de desarrollo o `.venv` dedicado por servicio:
   ```powershell
   pip install -r database_service\requirements.txt
   pip install -r encryption_service\requirements.txt
   pip install -r audit_service\requirements.txt
   pip install -r authentication_service\requirements.txt
   pip install -r user_service\requirements.txt
   pip install -r message_service\requirements.txt
   pip install -r history_service\requirements.txt
   pip install -r gateway_service\requirements.txt
   pip install -r monitoring_service\requirements.txt
   ```
2. Crear el archivo `.env` de cada servicio a partir de `<servicio>\config\service.env.example` (sin dejar contraseñas por defecto).
3. Arrancar cada servicio en consola PowerShell separada o mediante **Task Scheduler** / **NSSM (Non-Sucking Service Manager)** apuntando a `.venv\Scripts\python.exe <servicio>\run.py` en el orden de dependencias indicado en [docs/SERVICE_MANAGEMENT.md](docs/SERVICE_MANAGEMENT.md).

---

## 5. Firewall de Windows Defender

Aplicar las reglas definidas en [docs/FIREWALL_RULES.md](docs/FIREWALL_RULES.md) para permitir únicamente tráfico saliente hacia `192.168.10.10:8000` en la estación cliente.
