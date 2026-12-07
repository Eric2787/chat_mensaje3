# Procedimiento de Rotación de Claves — `chat_distribuido_p1`

La arquitectura soporta rotación de claves **sin tiempo de inactividad** (*zero-downtime*) gracias al versionado explícito en `ENCRYPTION_KEY_METADATA`, los `kid` en JWT RS256 y la separación de certificados mTLS.

---

## 1. Frecuencia Recomendada de Rotación

| Tipo de Clave | Frecuencia Rutinaria | Rotación de Emergencia |
|---|---|---|
| `MASTER_ENCRYPTION_KEY` (AES-256-GCM / HKDF) | Cada 90 días | Inmediata ante sospecha de compromiso de `vm-encryption-p1` |
| Par `JWT_PRIVATE_KEY` / `JWT_PUBLIC_KEY` (RS256) | Cada 90 días | Inmediata ante fuga o compromiso de `vm-auth-p1` |
| Certificados TLS / mTLS | Cada 180–365 días | Inmediata ante compromiso de llave `.key` o CA |
| Contraseña `CHAT_DB_SVC` (Oracle 19c) | Cada 90 días | Inmediata ante fuga de `.env` en `vm-database-p1` |
| `AUDIT_HMAC_KEY` | Cada 180 días (con marcador de época) | Inmediata ante compromiso de `vm-audit-p1` |

---

## 2. Rotación de Clave de Cifrado de Mensajes (`ENCRYPTION_SERVICE_P1`)

1. **Generar nueva clave maestra (`v2`):**
   ```bash
   python3.14 -c "import secrets, base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
   ```
2. **Mantener `v1` para descifrado y registrar `v2` como activa:**
   - Actualizar `/etc/chat_distribuido_p1/encryption.env` agregando la versión `v2` sin eliminar `v1`.
   - Actualizar `ACTIVE_KEY_VERSION=v2`.
3. **Registrar metadatos en Oracle (`ENCRYPTION_KEY_METADATA` vía `ENCRYPTION_SERVICE_P1` / endpoint administrativo interno):**
   - Marcar `v1` como `DECRYPT_ONLY` (`ROTATED_AT_UTC = SYSTIMESTAMP AT TIME ZONE 'UTC'`).
   - Insertar `v2` con `STATUS = 'ACTIVE'`.
4. **Reiniciar de forma controlada `ENCRYPTION_SERVICE_P1`:**
   ```bash
   sudo systemctl restart chat-encryption.service
   ```
5. **Verificación:**
   - Enviar un mensaje nuevo y confirmar en `CHAT_MESSAGES.ENCRYPTION_KEY_VERSION` el valor `v2`.
   - Consultar historial de mensajes previos (`v1`) y confirmar descifrado exitoso.
6. **Re-cifrado opcional (si fue rotación por compromiso):**
   - Ejecutar tarea batch controlada que lee mensajes `v1` vía `DATABASE_SERVICE_P1`, los descifra con `v1`, los cifra con `v2` y actualiza `ENCRYPTED_PAYLOAD` y `ENCRYPTION_KEY_VERSION`.
   - Una vez migrado el 100%, pasar `v1` a estado `RETIRED`.

---

## 3. Rotación de Llaves JWT RS256 (`AUTHENTICATION_SERVICE_P1` + `GATEWAY_SERVICE_P1`)

1. Generar nuevo par RS256 con nuevo `kid` (ejemplo `auth-key-2026-q4`):
   ```bash
   openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out jwt_private_v2.pem
   openssl rsa -pubout -in jwt_private_v2.pem -out jwt_public_v2.pem
   ```
2. **Fase de solapamiento (crítica para no desconectar sesiones activas):**
   - Publicar **ambas** claves públicas (`v1` y `v2`) en `GATEWAY_SERVICE_P1` (por `kid`).
   - Recargar `GATEWAY_SERVICE_P1` primero.
3. **Activar firma con `v2` en `AUTHENTICATION_SERVICE_P1`:**
   - Actualizar `JWT_ACTIVE_KID=auth-key-2026-q4` y ruta `JWT_PRIVATE_KEY_PATH`.
   - Reiniciar `chat-auth.service`.
4. **Retiro de `v1`:**
   - Esperar al menos `JWT_ACCESS_TTL_MINUTES` (ej. 15–30 minutos) para que expiren todos los Access Tokens firmados con `v1`.
   - Retirar la clave pública `v1` de `GATEWAY_SERVICE_P1` y archivar/destruir de forma segura `jwt_private_v1.pem`.

---

## 4. Rotación de Contraseña `CHAT_DB_SVC` en Oracle 19c

1. En ventana de bajo tráfico o con failover planeado, cambiar la contraseña de `CHAT_DB_SVC` en Oracle:
   ```sql
   ALTER USER CHAT_DB_SVC IDENTIFIED BY "<NUEVA_CONTRASENA_FUERTE>";
   ```
2. Actualizar inmediatamente `ORACLE_PASSWORD` en `/etc/chat_distribuido_p1/database.env` (`vm-database-p1`).
3. Reiniciar `chat-database.service` y verificar `/health/ready` (`200 OK`).

---

## 5. Registro Obligatorio en Auditoría

Toda rotación de claves debe generar un evento auditado (`KEY_ROTATED`) en `AUDIT_SERVICE_P1` indicando `key_purpose`, `old_version`/`kid`, `new_version`/`kid` y el operador responsable (`actor_id`).
