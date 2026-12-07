# Topología de Red — `chat_distribuido_p1`

Este documento define la segmentación de red, el direccionamiento IP, la matriz de puertos y los flujos de comunicación permitidos entre las máquinas virtuales del sistema `chat_distribuido_p1` (sin contenedores).

---

## 1. Zonas de Red y Direccionamiento

Se recomienda implementar segmentación mediante VLANs o subredes dedicadas sobre el hipervisor (KVM/libvirt, Proxmox, VMware ESXi/Workstation o VirtualBox) con la subred base `192.168.10.0/24`:

| Zona | Propósito | Rango Sugerido | Control de Acceso |
|---|---|---|---|
| **Zona Cliente** | Estaciones con `GUI_CLIENT_P1` (Windows 11 / Linux) | `192.168.10.48/28` (`.50`–`.62`) | Solo puede alcanzar `GATEWAY_SERVICE_P1:8000` |
| **Zona Edge (DMZ Interna)** | Entrada única TLS/WSS (`GATEWAY_SERVICE_P1`) | `192.168.10.11/32` | Expone `:8000` a clientes y recibe tráfico interno de retorno |
| **Zona Aplicación** | Microservicios de negocio y seguridad | `192.168.10.12` – `192.168.10.18` | Solo mTLS entre pares autorizados |
| **Zona Datos (Restringida)** | `Oracle Database 19c` | `192.168.10.20/32` | **Exclusivamente** accesible desde `192.168.10.17` (`DATABASE_SERVICE_P1`) |
| **Zona Observabilidad** | `Prometheus` y `Grafana` nativos | `192.168.10.18/32` | Scrape de `/metrics` hacia VMs y UI Grafana para operadores |
| **Zona Administración** | Bastión SSH / Administración | `192.168.10.5/32` (u IP de gestión) | Único origen permitido para SSH (`22/tcp`) y WinRM/RDP |

---

## 2. Inventario de Hosts y Puertos

| VM / Host | IP | Servicio | Puerto | Protocolo | TLS / Auth |
|---|---|---|---|---|---|
| `client-ws-01` | `192.168.10.50` | `GUI_CLIENT_P1` | Dinámico saliente | HTTPS/WSS | TLS 1.3 + JWT |
| `vm-gateway-p1` | `192.168.10.11` | `GATEWAY_SERVICE_P1` | `8443` | HTTPS/WSS | TLS 1.3/1.2 + JWT (externo) / mTLS (interno) |
| `vm-auth-p1` | `192.168.10.12` | `AUTHENTICATION_SERVICE_P1` | `8001` | HTTPS | mTLS |
| `vm-user-p1` | `192.168.10.13` | `USER_SERVICE_P1` | `8002` | HTTPS | mTLS |
| `vm-message-p1` | `192.168.10.14` | `MESSAGE_SERVICE_P1` | `8003` | HTTPS | mTLS |
| `vm-history-p1` | `192.168.10.15` | `HISTORY_SERVICE_P1` | `8004` | HTTPS | mTLS |
| `vm-audit-p1` | `192.168.10.16` | `AUDIT_SERVICE_P1` | `8005` | HTTPS | mTLS |
| `vm-database-p1` | `192.168.10.17` | `DATABASE_SERVICE_P1` | `8007` | HTTPS | mTLS |
| `vm-encryption-p1` | `192.168.10.18` | `ENCRYPTION_SERVICE_P1` | `8006` | HTTPS | mTLS |
| `vm-monitoring-p1` | `192.168.10.18` | `MONITORING_SERVICE_P1` | `8008` | HTTPS | mTLS |
| `vm-oracle-p1` | `192.168.10.20` | `Oracle Database 19c` | `1521` (o `2484` TCPS) | Oracle Net | Credenciales `CHAT_DB_SVC` |
| `vm-observability-p1` | `192.168.10.18` | `Prometheus` / `Grafana` | `9090` / `3000` | HTTP/HTTPS | TLS + Auth Grafana |

---

## 3. Matriz de Flujos Permitidos (Default Deny)

Cualquier flujo no listado en la siguiente matriz debe estar **bloqueado explícitamente** por el firewall de cada VM y el firewall perimetral del hipervisor:

| Origen | Destino | Puerto | Propósito |
|---|---|---|---|
| `GUI_CLIENT_P1` (`192.168.10.48/28`) | `vm-gateway-p1` (`192.168.10.11`) | `8000/tcp` | API REST pública y WebSocket WSS |
| `vm-gateway-p1` (`192.168.10.11`) | `vm-auth-p1` (`192.168.10.12`) | `8001/tcp` | Registro, login, refresh, logout, JWKS |
| `vm-gateway-p1` (`192.168.10.11`) | `vm-user-p1` (`192.168.10.13`) | `8002/tcp` | Perfiles, contactos, bloqueos |
| `vm-gateway-p1` (`192.168.10.11`) | `vm-message-p1` (`192.168.10.14`) | `8003/tcp` | Envío, conversaciones, recibos entrega/lectura |
| `vm-gateway-p1` (`192.168.10.11`) | `vm-history-p1` (`192.168.10.15`) | `8004/tcp` | Consulta de historial paginado |
| `vm-gateway-p1` (`192.168.10.11`) | `vm-audit-p1` (`192.168.10.16`) | `8005/tcp` | Registro de eventos y consultas auditoría (RBAC) |
| `vm-message-p1` (`192.168.10.14`) | `vm-gateway-p1` (`192.168.10.11`) | `8000/tcp` | Push interno `/internal/v1/ws/dispatch` |
| `vm-message-p1`, `vm-history-p1` | `vm-encryption-p1` (`192.168.10.18`) | `8006/tcp` | Cifrado y descifrado de mensajes |
| `vm-auth-p1`, `vm-user-p1`, `vm-message-p1`, `vm-history-p1`, `vm-audit-p1`, `vm-encryption-p1` | `vm-database-p1` (`192.168.10.17`) | `8007/tcp` | Persistencia y consultas Oracle |
| `vm-auth-p1`, `vm-user-p1`, `vm-message-p1`, `vm-history-p1`, `vm-encryption-p1` | `vm-audit-p1` (`192.168.10.16`) | `8005/tcp` | Emisión de eventos de auditoría |
| `vm-database-p1` (`192.168.10.17`) | `vm-oracle-p1` (`192.168.10.20`) | `1521/tcp` | Único cliente autorizado hacia Oracle 19c |
| `vm-monitoring-p1` (`192.168.10.18`) | Todas las VMs de servicio (`.11`–`.18`) | `8443`, `8001`–`8007` | Chequeos `/health/live`, `/health/ready`, `/metrics` |
| `vm-observability-p1` (`192.168.10.18`) | Todas las VMs de servicio (`.11`–`.19`) | `8443`, `8001`–`8008` | Scrape Prometheus de `/metrics` |
| Bastión Admin (`192.168.10.5`) | Todas las VMs | `22/tcp` | Administración SSH por llave pública |

---

## 4. Resolución de Nombres Interna (`/etc/hosts` o DNS Interno)

Si no existe DNS corporativo interno, configurar `/etc/hosts` (Linux) o `C:\Windows\System32\drivers\etc\hosts` (Windows) en cada VM de forma consistente:

```text
192.168.10.11   vm-gateway-p1 gateway.chat.internal
192.168.10.12   vm-auth-p1 auth.chat.internal
192.168.10.13   vm-user-p1 user.chat.internal
192.168.10.14   vm-message-p1 message.chat.internal
192.168.10.15   vm-history-p1 history.chat.internal
192.168.10.16   vm-audit-p1 audit.chat.internal
192.168.10.17   vm-database-p1 database.chat.internal
192.168.10.18   vm-encryption-p1 encryption.chat.internal
192.168.10.18   vm-monitoring-p1 monitoring.chat.internal
192.168.10.20   vm-oracle-p1 oracle.chat.internal
192.168.10.18   vm-observability-p1 observability.chat.internal
```

Usar nombres FQDN internos (`*.chat.internal`) permite emitir certificados mTLS con Subject Alternative Name (SAN) de tipo DNS e IP de manera limpia y verificable.
