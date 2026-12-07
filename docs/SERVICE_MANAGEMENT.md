# Gestión de Servicios — `chat_distribuido_p1`

Este documento estandariza el arranque, detención, reinicio y verificación de estado de los 10 componentes del sistema en Linux (`systemd`) y Windows 11.

---

## 1. Orden Obligatorio de Arranque (Dependencias)

Arrancar los servicios respetando la cadena de dependencias para evitar fallos de `/health/ready` y disparos innecesarios de circuit breakers:

| Orden | Servicio | VM | Puerto | Dependencia Directa |
|---|---|---|---|---|
| 1 | Oracle Database 19c (`oracle-xe` / `oracledb`) | `vm-oracle-p1` | `1521` | SO + Almacenamiento |
| 2 | `DATABASE_SERVICE_P1` (`chat-database`) | `vm-database-p1` | `8007` | Oracle Database 19c |
| 3 | `ENCRYPTION_SERVICE_P1` (`chat-encryption`) | `vm-encryption-p1` | `8006` | `DATABASE_SERVICE_P1` |
| 4 | `AUDIT_SERVICE_P1` (`chat-audit`) | `vm-audit-p1` | `8005` | `DATABASE_SERVICE_P1` |
| 5 | `AUTHENTICATION_SERVICE_P1` (`chat-auth`) | `vm-auth-p1` | `8001` | `DATABASE_SERVICE_P1`, `AUDIT_SERVICE_P1` |
| 6 | `USER_SERVICE_P1` (`chat-user`) | `vm-user-p1` | `8002` | `DATABASE_SERVICE_P1`, `AUDIT_SERVICE_P1` |
| 7 | `MESSAGE_SERVICE_P1` (`chat-message`) | `vm-message-p1` | `8003` | `DATABASE`, `ENCRYPTION`, `AUDIT` |
| 8 | `HISTORY_SERVICE_P1` (`chat-history`) | `vm-history-p1` | `8004` | `DATABASE`, `ENCRYPTION`, `AUDIT` |
| 9 | `GATEWAY_SERVICE_P1` (`chat-gateway`) | `vm-gateway-p1` | `8443` | `AUTH`, `USER`, `MESSAGE`, `HISTORY`, `AUDIT` |
| 10 | `MONITORING_SERVICE_P1` (`chat-monitoring`) | `vm-monitoring-p1` | `8008` | Todos los servicios HTTP |
| 11 | `Prometheus` + `Grafana` | `vm-observability-p1` | `9090` / `3000` | `/metrics` de servicios |
| 12 | `GUI_CLIENT_P1` | Estación cliente | N/A | `GATEWAY_SERVICE_P1` |

---

## 2. Comandos `systemd` en Linux

### Control de un Servicio Individual
```bash
sudo systemctl start chat-database.service
sudo systemctl stop chat-database.service
sudo systemctl restart chat-database.service
sudo systemctl status chat-database.service
```

### Inspección de Logs del Sistema y de Aplicación
```bash
# Logs de systemd / stdout
sudo journalctl -u chat-gateway.service -f -n 100

# Logs JSON estructurados con RotatingFileHandler
sudo tail -f /var/log/chat_distribuido_p1/gateway_service/gateway_service.log | jq .
```

### Validación de Salud Post-Arranque
```bash
curl --cacert /etc/chat_distribuido_p1/certs/ca.crt \
  --cert /etc/chat_distribuido_p1/certs/client.crt \
  --key /etc/chat_distribuido_p1/certs/client.key \
  https://database.chat.internal:8007/health/ready
```
Respuesta esperada: `HTTP 200` con `"status": "ready"`.

---

## 3. Detención Segura (*Graceful Shutdown*)

Detener en **orden inverso** al arranque para drenar WebSockets activos, vaciar eventos de auditoría en curso y cerrar limpiamente el pool de Oracle:

1. Detener `GATEWAY_SERVICE_P1` (`sudo systemctl stop chat-gateway.service`) — cierra conexiones WebSocket con código `1001 Going Away`.
2. Detener `MESSAGE_SERVICE_P1` y `HISTORY_SERVICE_P1`.
3. Detener `AUTHENTICATION_SERVICE_P1` y `USER_SERVICE_P1`.
4. Detener `ENCRYPTION_SERVICE_P1` y `AUDIT_SERVICE_P1`.
5. Detener `DATABASE_SERVICE_P1` (`sudo systemctl stop chat-database.service`) — cierra pool `python-oracledb`.
6. Detener `MONITORING_SERVICE_P1` si aplica mantenimiento total.

---

## 4. Gestión de Servicios en Windows 11

### Verificación de Procesos Python Activos
```powershell
Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" |
  Select-Object ProcessId, CommandLine
```

### Detención Limpia
Enviar `Ctrl+C` en la ventana de consola correspondiente (permite ejecutar el `lifespan` de cierre de FastAPI/Uvicorn) o si se registró como tarea/servicio Windows mediante NSSM:
```powershell
nssm start ChatGatewayP1
nssm stop ChatGatewayP1
nssm restart ChatGatewayP1
nssm status ChatGatewayP1
```
