# `chat_distribuido_p1` — Sistema de Chat Distribuido Seguro

Sistema de mensajería distribuida de grado empresarial construido en **Python 3.14** sobre **máquinas virtuales independientes** (Linux y Windows 11) con persistencia centralizada en **Oracle Database 19c** (`python-oracledb` en modo Thin).

> **Política de despliegue:** Este proyecto prohíbe expresamente el uso de contenedores (Docker, Podman, Kubernetes, Helm o imágenes OCI). Cada componente se ejecuta de forma nativa sobre el sistema operativo de su máquina virtual mediante entornos virtuales Python aislados (`.venv`), servicios `systemd` en Linux y procesos nativos / Task Scheduler / servicio de Windows en Windows 11.

---

## Arquitectura de los 10 Microservicios

| # | Componente | Rol Principal | Host / IP Sugerida | Puerto |
|---|---|---|---|---|
| 1 | `GUI_CLIENT_P1` | Cliente de escritorio Tkinter (Python 3.14 stdlib) TLS+WSS | Estación Windows 11 / Linux (DHCP / estática) | N/A (Cliente) |
| 2 | `GATEWAY_SERVICE_P1` | API Gateway TLS/mTLS, WebSocket edge, rate limiting, routing | `vm-gateway-p1` (`192.168.10.10`) | `8000` |
| 3 | `AUTHENTICATION_SERVICE_P1` | Registro, login Argon2id, JWT RS256, rotación de refresh tokens | `vm-auth-p1` (`192.168.10.11`) | `8001` |
| 4 | `USER_SERVICE_P1` | Perfiles, búsqueda, contactos, bloqueos y privacidad | `vm-user-p1` (`192.168.10.12`) | `8002` |
| 5 | `MESSAGE_SERVICE_P1` | Envío idempotente, cifrado vía KMS interno, entrega tiempo real | `vm-message-p1` (`192.168.10.13`) | `8003` |
| 6 | `HISTORY_SERVICE_P1` | Consulta paginada por cursor y descifrado autorizado de historial | `vm-history-p1` (`192.168.10.14`) | `8004` |
| 7 | `AUDIT_SERVICE_P1` | Auditoría lógica append-only con cadena criptográfica HMAC-SHA-256 | `vm-audit-p1` (`192.168.10.15`) | `8005` |
| 8 | `ENCRYPTION_SERVICE_P1` | Cifrado autenticado AES-256-GCM y derivación HKDF-SHA-256 por versión | `vm-encryption-p1` (`192.168.10.16`) | `8006` |
| 9 | `DATABASE_SERVICE_P1` | Único punto de acceso a Oracle 19c (pool Thin mode, SQL parametrizado) | `vm-database-p1` (`192.168.10.17`) | `8007` |
| 10 | `MONITORING_SERVICE_P1` | Agregación de salud, métricas Prometheus y alertas operativas | `vm-monitoring-p1` (`192.168.10.18`) | `9090` |
| 11 | `FILES_SERVICE_P1` | Envío idempotente, cifrado por sobre AES-256-GCM y descarga segura de archivos | `vm-files-p1` (`192.168.10.19`) | `8008` |
| DB | `Oracle Database 19c` | Base de datos relacional (PDB de aplicación, cuentas mínimo privilegio) | `vm-oracle-p1` (`192.168.10.20`) | `1521` |
| OBS | `Prometheus + Grafana` | Recolección de `/metrics` y tableros operativos nativos | `vm-monitoring-p1` (`192.168.10.18`) | `9091` / `3000` |

---

## Principios de Seguridad y Diseño

1. **Aislamiento estricto de base de datos:** Únicamente `DATABASE_SERVICE_P1` tiene conectividad de red y credenciales hacia Oracle Database 19c. Ningún otro servicio accede directamente a Oracle.
2. **Cifrado de mensajes en tránsito y en reposo:** Comunicación entre cliente y Gateway sobre TLS 1.3/1.2 (`HTTPS`/`WSS`), comunicación interna con mTLS + HMAC/JWT de servicio, y cifrado de contenido de mensajes mediante `ENCRYPTION_SERVICE_P1` (`AES-256-GCM` + `HKDF-SHA-256` con versionado de claves).
3. **Autenticación robusta:** Hash de contraseñas con **Argon2id**, tokens de acceso **JWT RS256** de vida corta, **refresh tokens** opacos rotativos con detección de reuso y revocación inmediata de familia de sesión.
4. **Auditoría inmutable:** `AUDIT_SERVICE_P1` persiste eventos en `AUDIT_EVENTS` con encadenamiento `PREVIOUS_HASH` / `EVENT_HASH` (`HMAC-SHA-256`) y disparador `TRG_AUDIT_APPEND_ONLY` en Oracle que bloquea `UPDATE` y `DELETE`.
5. **Observabilidad estándar:** Todos los servicios HTTP exponen `/health/live`, `/health/ready`, `/metrics` (formato Prometheus) y escriben logs JSON estructurados con `RotatingFileHandler` y enmascaramiento de secretos.
6. **Contrato uniforme de errores:** Toda respuesta de error HTTP utiliza el formato normalizado:
   ```json
   {
     "error": {
       "code": "STRING_CODE",
       "message": "Descripción clara sin exposición de secretos",
       "correlation_id": "uuid-o-traza",
       "details": []
     }
   }
   ```

---

## Estructura del Repositorio

```text
chat_distribuido_p1/
├── USER_SERVICE_P1/           # Perfiles, contactos y bloqueos
├── HISTORY_SERVICE_P1/        # Historial paginado por cursor y retencion
├── AUDIT_SERVICE_P1/          # Auditoria append-only HMAC-SHA-256
├── AUTHENTICATION_SERVICE_P1/ # Argon2id, JWT RS256, refresh rotativo
├── DATABASE_SERVICE_P1/       # Unico acceso Oracle 19c (python-oracledb Thin)
├── ENCRYPTION_SERVICE_P1/     # AES-256-GCM + HKDF-SHA-256 + rotacion
├── GATEWAY_SERVICE_P1/        # Unico punto de entrada REST + WSS
├── GUI_CLIENT_P1/             # Cliente desktop Tkinter (stdlib Python 3.14)
├── MESSAGE_SERVICE_P1/        # Mensajeria idempotente y WebSocket
├── FILES_SERVICE_P1/          # Envio, cifrado por sobre y descarga de archivos
├── MONITORING_SERVICE_P1/     # Salud agregada, metricas y alertas
├── database/                  # Scripts SQL Oracle 19c, rollback y verificacion
├── deployment/                # systemd, Windows 11, Prometheus, Grafana, firewall, TLS
├── docs/                      # 19 documentos de arquitectura, amenazas y operacion
├── scripts/                   # Verificacion cero-contenedores, checks y SBOM
├── tests/                     # Pruebas globales de politica, seguridad y contratos
├── .gitignore
├── .gitleaks.toml
├── pyproject.toml
├── README.md
├── SECURITY.md
└── LICENSE
```

---

## Inicio Rápido (Clone-and-Run Multi-VM sin Tokens ni `.env`)

Cada servicio incluye sus parámetros directamente en su propio `settings.py` (`HOST="0.0.0.0"`, `TLS_ENABLED=False`, URLs `http://vm-*-p1:<puerto>`, sin archivos `.env` ni intercambio de tokens JWT/`X-Service-Token`).

1. **Preparar Oracle Database 19c** siguiendo [docs/ORACLE_CONFIGURATION.md](docs/ORACLE_CONFIGURATION.md) y los scripts de [database/README.md](database/README.md), y ajustar `oracle_user` / `oracle_password` / `oracle_dsn` en `DATABASE_SERVICE_P1/settings.py` si tu VM usa credenciales o DSN distintos.
2. **Clonar el repositorio en cada VM** e instalar dependencias con Python 3.14 y entorno virtual `.venv` siguiendo [docs/DEPLOYMENT_LINUX.md](docs/DEPLOYMENT_LINUX.md) o [docs/DEPLOYMENT_WINDOWS.md](docs/DEPLOYMENT_WINDOWS.md).
3. **Ajustar hostnames o puertos en `settings.py`** únicamente si las VMs no usan los hostnames por defecto (`vm-gateway-p1`, `vm-auth-p1`, `vm-user-p1`, `vm-message-p1`, `vm-history-p1`, `vm-audit-p1`, `vm-encryption-p1`, `vm-database-p1`, `vm-files-p1`, `vm-monitoring-p1`, `vm-oracle-p1`).
4. **Arrancar cada servicio directamente** (`python run.py`) en orden de dependencia (`DATABASE_SERVICE_P1` -> `ENCRYPTION_SERVICE_P1` -> `AUDIT_SERVICE_P1` -> `AUTHENTICATION_SERVICE_P1` / `USER_SERVICE_P1` -> `MESSAGE_SERVICE_P1` / `FILES_SERVICE_P1` / `HISTORY_SERVICE_P1` -> `GATEWAY_SERVICE_P1` -> `MONITORING_SERVICE_P1` -> `GUI_CLIENT_P1`) según [docs/SERVICE_MANAGEMENT.md](docs/SERVICE_MANAGEMENT.md). El `GATEWAY_SERVICE_P1` actúa como middleware central validando cabeceras de actor, rate limiting, tamaño de carga y enrutamiento.

---

## Índice de Documentación

- **Arquitectura y Contratos:**
  - [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Arquitectura y 15 diagramas Mermaid completos
  - [docs/API_CONTRACTS.md](docs/API_CONTRACTS.md) — Contratos REST y WebSocket de los 10 servicios
  - [docs/NETWORK_TOPOLOGY.md](docs/NETWORK_TOPOLOGY.md) — Segmentación VLAN, puertos y flujos permitidos
- **Seguridad:**
  - [SECURITY.md](SECURITY.md) — Política de seguridad y reporte responsable
  - [docs/THREAT_MODEL.md](docs/THREAT_MODEL.md) — Modelo STRIDE completo (27 amenazas)
  - [docs/TLS_CONFIGURATION.md](docs/TLS_CONFIGURATION.md) — CA interna, TLS 1.3/1.2 y mTLS
  - [docs/KEY_MANAGEMENT.md](docs/KEY_MANAGEMENT.md) — AES-256-GCM, HKDF-SHA-256, RS256 y HMAC
  - [docs/KEY_ROTATION.md](docs/KEY_ROTATION.md) — Procedimiento de rotación sin interrupción
  - [docs/FIREWALL_RULES.md](docs/FIREWALL_RULES.md) — Reglas `firewalld`, `ufw`, `nftables` y Windows Firewall
  - [docs/install_guides/GUIA_INTERCAMBIO_TOKENS_CHAT_DISTRIBUIDO_P1.pdf](docs/install_guides/GUIA_INTERCAMBIO_TOKENS_CHAT_DISTRIBUIDO_P1.pdf) — Guía detallada en PDF de generación, distribución e intercambio de tokens S2S y JWT
- **Despliegue y Base de Datos:**
  - [docs/DEPLOYMENT_LINUX.md](docs/DEPLOYMENT_LINUX.md) — Rocky, Kali, Debian, Fedora, Ubuntu, Mint, Arch, CachyOS
  - [docs/DEPLOYMENT_WINDOWS.md](docs/DEPLOYMENT_WINDOWS.md) — Despliegue nativo en Windows 11
  - [docs/ORACLE_CONFIGURATION.md](docs/ORACLE_CONFIGURATION.md) — Oracle 19c Thin mode, PDB, cuentas y pool
  - [docs/install_guides/](docs/install_guides/) — Guías individuales en PDF para instalar cada uno de los 11 microservicios/componentes (`INSTALACION_<SERVICIO>.pdf`)
- **Operación, Observabilidad y Calidad:**
  - [docs/OPERATIONS.md](docs/OPERATIONS.md) — Operación diaria, SLA y runbooks
  - [docs/SERVICE_MANAGEMENT.md](docs/SERVICE_MANAGEMENT.md) — Control de servicios `systemd` y Windows
  - [docs/PROMETHEUS_INSTALLATION.md](docs/PROMETHEUS_INSTALLATION.md) — Instalación nativa de Prometheus
  - [docs/GRAFANA_INSTALLATION.md](docs/GRAFANA_INSTALLATION.md) — Instalación nativa de Grafana
  - [docs/BACKUP_AND_RESTORE.md](docs/BACKUP_AND_RESTORE.md) — Respaldos Oracle, claves y configuración
  - [docs/INCIDENT_RESPONSE.md](docs/INCIDENT_RESPONSE.md) — Respuesta a incidentes y contención
  - [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — Diagnóstico de fallas comunes
  - [docs/TESTING.md](docs/TESTING.md) — `pytest`, cobertura, `ruff`, `bandit`, `pip-audit`, `gitleaks`, SBOM
