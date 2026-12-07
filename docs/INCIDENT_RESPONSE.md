# Plan de Respuesta a Incidentes — `chat_distribuido_p1`

Este playbook define las acciones de contención, erradicación, recuperación y análisis post-mortem ante incidentes de seguridad o disponibilidad en `chat_distribuido_p1`.

---

## 1. Clasificación de Severidad

| Nivel | Descripción | Tiempo de Respuesta Inicial | Ejemplos |
|---|---|---|---|
| **SEV-1 (Crítica)** | Compromiso confirmado de claves/VM, exfiltración Oracle, falla cadena HMAC auditoría o caída total de mensajería | `< 15 min` | Llave privada expuesta, ruptura de `AUDIT_EVENTS`, caída de `DATABASE_SERVICE_P1` |
| **SEV-2 (Alta)** | Detección de reuso masivo de refresh tokens, fuerza bruta activa, fallo mTLS en un servicio | `< 30 min` | `REFRESH_TOKEN_REUSE_DETECTED`, rechazo de certificados, error `503` intermitente |
| **SEV-3 (Media)** | Degradación parcial de latencia, saturación de disco de logs | `< 2 horas` | Latencia Oracle > 500ms, disco `/var/log` > 85% |
| **SEV-4 (Baja)** | Fallo aislado de cliente o alerta informativa | `< 24 horas` | Error de red puntual en estación `GUI_CLIENT_P1` |

---

## 2. Flujo General de Respuesta (PICERL)

1. **Preparación:** Mantener accesos de emergencia al bastión, respaldo offline de CA/claves y herramientas forenses (`journalctl`, logs JSON, `verify-chain`).
2. **Identificación:** Correlacionar alertas de Prometheus/Grafana con `correlation_id` en logs JSON de cada VM y consultar `AUDIT_EVENTS`.
3. **Contención:** Aislar la VM o revocar sesiones/certificados afectados sin destruir evidencia volátil.
4. **Erradicación y Rotación:** Parchear causa raíz y rotar cualquier secreto potencialmente expuesto ([docs/KEY_ROTATION.md](docs/KEY_ROTATION.md)).
5. **Recuperación:** Restaurar servicio en orden de dependencias y validar integridad end-to-end.
6. **Lecciones Aprendidas:** Documentar cronología, causa raíz y mejoras en pruebas/reglas de firewall.

---

## 3. Runbooks por Escenario Crítico

### Escenario A: Detección de Reuso de Refresh Token (`REFRESH_TOKEN_REUSE_DETECTED`)
1. Confirmar que `AUTHENTICATION_SERVICE_P1` revocó automáticamente toda la familia (`TOKEN_FAMILY_ID`) y la sesión (`AUTH_SESSIONS.REVOKED = 1`).
2. Consultar `AUDIT_EVENTS` por `actor_id` y `source_ip` para determinar si se trata de robo de token o bug de cliente.
3. Si hubo compromiso de dispositivo cliente: forzar cambio de contraseña del usuario, cerrar todas sus sesiones activas y notificar al usuario afectado.

### Escenario B: Compromiso de una VM de Aplicación (ej. `vm-message-p1`)
1. **Contención inmediata en red:** bloquear tráfico hacia/desde la IP comprometida en el firewall de las VMs vecinas y del hipervisor.
2. Preservar logs JSON y snapshot de disco/memoria de la VM para análisis forense antes de apagar.
3. Revocar el certificado mTLS del servicio comprometido (actualizar CRL/CA o re-emitir certificados del resto si la CA fue comprometida).
4. Reconstruir la VM desde imagen limpia, aplicar parches, emitir nuevo certificado y rotar secretos potencialmente accesibles desde esa VM.

### Escenario C: Falla de Integridad en Cadena HMAC de `AUDIT_EVENTS`
1. Tratar inmediatamente como **SEV-1** (posible manipulación de base de datos o desincronización grave).
2. Identificar el `SEQUENCE_NO` exacto donde `EVENT_HASH` o `PREVIOUS_HASH` diverge usando `/internal/v1/audit/verify-chain`.
3. Verificar en Oracle que `TRG_AUDIT_APPEND_ONLY` está habilitado y revisar accesos con `CHAT_MONITOR_RO` / logs de listener Oracle (`listener.log`).
4. Comparar registros contra los logs JSON locales de `AUDIT_SERVICE_P1` y los microservicios emisores usando `correlation_id`.

### Escenario D: Exposición de `.env` o Clave Maestra / JWT
1. Ejecutar inmediatamente la **rotación de emergencia** descrita en [docs/KEY_ROTATION.md](docs/KEY_ROTATION.md):
   - Si fue `JWT_PRIVATE_KEY`: generar nuevo par RS256, retirar inmediatamente la clave pública comprometida (invalidando tokens actuales) y revocar sesiones activas.
   - Si fue `MASTER_ENCRYPTION_KEY`: generar nueva versión `vN+1`, re-cifrar mensajes existentes y retirar `vN`.
   - Si fue `ORACLE_PASSWORD`: cambiar contraseña de `CHAT_DB_SVC` en Oracle y reiniciar `DATABASE_SERVICE_P1`.
2. Buscar rastros en historial Git con `gitleaks` si la fuga ocurrió en código.

### Escenario E: Ataque DoS / Fuerza Bruta contra `GATEWAY_SERVICE_P1`
1. Verificar IPs origen en logs JSON de `GATEWAY_SERVICE_P1` (`status_code: 429` o `401`).
2. Bloquear subredes abusivas temporalmente en `firewalld`/`ufw`/`nftables` de `vm-gateway-p1` o firewall perimetral.
3. Ajustar temporalmente umbrales de rate limit y máximo de conexiones WebSocket por IP.
