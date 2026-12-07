# Manual de Operaciones — `chat_distribuido_p1`

Este manual define los procedimientos operativos diarios, métricas clave, SLA/SLO sugeridos y mantenimiento preventivo para el equipo de SRE/Operaciones.

---

## 1. Objetivos de Nivel de Servicio (SLO / SLA)

| Indicador | Objetivo | Fuente |
|---|---|---|
| Disponibilidad `GATEWAY_SERVICE_P1` | >= 99.9% mensual | Prometheus `up{job="gateway"}` |
| Latencia p95 envío de mensaje | <= 250 ms | Histograma HTTP `http_request_duration_seconds` |
| Latencia p95 consulta historial (50 msgs) | <= 400 ms | Histograma HTTP `history_service` |
| Tasa de error HTTP 5xx interna | < 0.1% de peticiones | Contador `http_requests_total{status=~"5.."}` |
| Integridad de cadena de auditoría | 100% válida sin brechas | `AUDIT_SERVICE_P1` verificación periódica |

---

## 2. Rutinas Diarias de Operación

1. **Tablero de salud global en Grafana (`Chat Distribuido P1 - Overview`):**
   - Confirmar estado `UP` de los 9 servicios HTTP + `MONITORING_SERVICE_P1` + Oracle 19c.
   - Revisar `MONITORING_SERVICE_P1` (`GET https://monitoring.chat.internal:9090/api/v1/monitoring/overview`).
2. **Revisión de seguridad operativa:**
   - Revisar alertas de `REFRESH_TOKEN_REUSE_DETECTED` (posible robo de sesión).
   - Revisar picos en `LOGIN_FAILED` o `423 Locked` (fuerza bruta / credential stuffing).
   - Confirmar que los circuit breakers internos permanecen en estado `CLOSED`.
3. **Verificación de almacenamiento y rotación de logs:**
   - Confirmar uso de disco `< 75%` en `/var/log/chat_distribuido_p1/` y en el tablespace `USERS` de Oracle 19c.
   - Confirmar que `RotatingFileHandler` está rotando correctamente (`backupCount=5`, `maxBytes=10485760`).

---

## 3. Rutinas Semanales y Mensuales

### Semanal
- Verificar integridad completa de la cadena HMAC de `AUDIT_EVENTS`:
  ```bash
  curl --cacert /etc/chat_distribuido_p1/certs/ca.crt \
    --cert /etc/chat_distribuido_p1/certs/monitoring.crt \
    --key /etc/chat_distribuido_p1/certs/monitoring.key \
    https://audit.chat.internal:8005/internal/v1/audit/verify-chain
  ```
- Revisar alertas de vencimiento de certificados TLS/mTLS (`< 30 días`).
- Validar ejecución satisfactoria de respaldos RMAN/Data Pump en `vm-oracle-p1`.

### Mensual
- Ejecutar `pip-audit` contra el entorno de referencia y planificar parches de dependencias.
- Ejecutar prueba de restauración en entorno de staging ([docs/BACKUP_AND_RESTORE.md](docs/BACKUP_AND_RESTORE.md)).
- Revisar cuentas Oracle (`verify_privileges.sql`) confirmando que `CHAT_MIGRATOR_SVC` permanece en estado `LOCKED`.

---

## 4. Ventanas de Mantenimiento y Actualizaciones (Rolling Update)

1. Notificar ventana de mantenimiento si involucra cambios DDL en Oracle.
2. Tomar respaldo previo de Oracle Database 19c y snapshot de VMs afectadas.
3. Actualizar servicios secundarios primero (`HISTORY`, `USER`, `MONITORING`) y validar `/health/ready`.
4. Actualizar `DATABASE_SERVICE_P1` y `ENCRYPTION_SERVICE_P1` validando logs JSON sin errores.
5. Actualizar `AUTHENTICATION_SERVICE_P1`, `MESSAGE_SERVICE_P1` y finalmente `GATEWAY_SERVICE_P1`.
6. Ejecutar pruebas de humo E2E (`login` -> `send message` -> `history` -> `audit verify`).
