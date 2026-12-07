# Guía de Resolución de Problemas (Troubleshooting) — `chat_distribuido_p1`

Esta guía reúne los síntomas más frecuentes durante el despliegue y la operación, junto con su diagnóstico paso a paso utilizando `correlation_id`, logs JSON y herramientas del sistema.

---

## 1. Error al Arrancar un Servicio (`ValidationError` en `settings.py`)

- **Síntoma:** El servicio falla inmediatamente al iniciar (`systemctl status` muestra `status=1/FAILURE`) con un error de Pydantic sobre variables de entorno.
- **Causa habitual:** Falta una variable obligatoria en `/etc/chat_distribuido_p1/<servicio>.env` (por ejemplo `ORACLE_PASSWORD`, `MASTER_ENCRYPTION_KEY`, `JWT_PRIVATE_KEY_PATH`), un puerto fuera de rango (`1-65535`) o una URL sin esquema `https://`.
- **Solución:**
  1. Revisar `sudo journalctl -u chat-<servicio>.service -n 30 --no-pager`.
  2. Comparar el `.env` activo contra `<servicio>/config/service.env.example`.
  3. Validar permisos (`0640` propiedad `root:svc-chat-*`) para asegurar que el proceso puede leer el archivo.

---

## 2. Error de Handshake TLS / mTLS entre Microservicios

- **Síntoma:** Logs muestran `ssl.SSLCertVerificationError` o `HTTP 502/503` al llamar a un servicio interno.
- **Causas posibles:**
  - El certificado del servidor no incluye la IP o el hostname DNS interno en `subjectAltName` (`SAN`).
  - Relojes desincronizados entre VMs (certificado aparentemente aún no válido o expirado).
  - El servicio cliente no está presentando su propio certificado mTLS (`TLS_CERT_PATH` / `TLS_KEY_PATH`).
- **Diagnóstico:**
  ```bash
  openssl x509 -in /etc/chat_distribuido_p1/certs/service.crt -noout -text | grep -A3 "Subject Alternative Name"
  openssl s_client -connect database.chat.internal:8007 \
    -CAfile /etc/chat_distribuido_p1/certs/ca.crt \
    -cert /etc/chat_distribuido_p1/certs/service.crt \
    -key /etc/chat_distribuido_p1/certs/service.key
  timedatectl status
  ```

---

## 3. `DATABASE_SERVICE_P1` Devuelve `503` en `/health/ready`

- **Síntoma:** `/health/live` responde `200`, pero `/health/ready` indica fallo de conexión a Oracle 19c.
- **Diagnóstico:**
  1. Verificar conectividad TCP desde `vm-database-p1` únicamente:
     ```bash
     nc -zv 192.168.10.20 1521
     ```
  2. Confirmar que el listener de Oracle y la PDB (`ORCLPDB1`/`XEPDB1`) están abiertos en `vm-oracle-p1`:
     ```bash
     lsnrctl status
     ```
  3. Confirmar cuenta `CHAT_DB_SVC` desbloqueada y contraseña vigente (`ORA-01017` o `ORA-28000` en logs de `database_service`).
  4. Revisar `ORACLE_DSN` (`oracle.chat.internal:1521/ORCLPDB1`).

---

## 4. WebSocket se Desconecta Frecuentemente (`1008` / `1006` / `1011`)

- **Síntoma:** `GUI_CLIENT_P1` pierde recepción en tiempo real de mensajes.
- **Causas y solución:**
  - **Código `1008 Policy Violation`:** Access Token JWT expirado durante el handshake o `Origin` no permitido. El cliente debe ejecutar `/api/v1/auth/refresh` antes de reconectar el WebSocket.
  - **Código `1006 Abnormal Closure`:** Timeout de inactividad por falta de heartbeat (`ping`/`pong` cada 25s) o corte de red. Verificar que `GUI_CLIENT_P1` envía `ping` y que ningún firewall intermedio corta sockets TCP en menos de 60s.

---

## 5. Circuit Breaker Abierto (`503 SERVICE_UNAVAILABLE`)

- **Síntoma:** `GATEWAY_SERVICE_P1` o `MESSAGE_SERVICE_P1` devuelve `503` instantáneamente sin esperar timeout.
- **Diagnóstico:** Un servicio aguas abajo (`ENCRYPTION_SERVICE_P1`, `DATABASE_SERVICE_P1`, etc.) acumuló fallos consecutivos superando el umbral del circuit breaker.
- **Solución:**
  1. Consultar `MONITORING_SERVICE_P1` o `/health/ready` de cada servicio interno para localizar el nodo degradado.
  2. Corregir el servicio raíz; tras el periodo de enfriamiento (`cooldown_s`), el circuit breaker pasará a `HALF-OPEN` y luego a `CLOSED` automáticamente.

---

## 6. Error al Descifrar Mensajes en `HISTORY_SERVICE_P1`

- **Síntoma:** Mensajes antiguos devuelven error de descifrado (`DECRYPTION_FAILED`).
- **Causas posibles:**
  - Falta una versión histórica de clave (`v1`) en `ENCRYPTION_SERVICE_P1` tras una rotación.
  - AAD (`conversation_id:sender_id`) inconsistente o payload alterado en base de datos.
- **Solución:** Verificar en `ENCRYPTION_KEY_METADATA` que la versión requerida existe en estado `ACTIVE` o `DECRYPT_ONLY` y que su material maestro correspondiente está cargado en `/etc/chat_distribuido_p1/encryption.env`.

---

## 7. Rastreo de Peticiones con `correlation_id`

Toda respuesta de error incluye `"correlation_id"`. Buscar ese identificador a través de los logs JSON de las VMs involucradas:
```bash
grep "8f14e45f-ea9a-4c3b-9b1c-1234567890ab" /var/log/chat_distribuido_p1/*/*.log | jq .
```
