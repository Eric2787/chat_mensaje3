# Política de Seguridad — `chat_distribuido_p1`

## 1. Alcance y Principios de Seguridad

`chat_distribuido_p1` implementa una arquitectura de defensa en profundidad sobre máquinas virtuales dedicadas (sin contenedores) con los siguientes controles obligatorios:

- **Cero secretos en el repositorio:** Las credenciales, llaves privadas RSA, claves maestras AES/HKDF, claves HMAC y contraseñas de Oracle Database 19c nunca deben residir en código fuente ni en Git. Se administran exclusivamente mediante archivos `.env` locales con permisos restringidos (`0600` en Linux, ACL estricta en Windows) validados mediante `pydantic_settings.SecretStr`.
- **Cifrado en tránsito obligatorio:** Todo tráfico externo (`GUI_CLIENT_P1` <-> `GATEWAY_SERVICE_P1`) usa **TLS 1.3 / 1.2** (`HTTPS` / `WSS`) con suites AEAD modernas. Todo tráfico interno entre microservicios usa **mTLS** con certificados emitidos por la CA interna del proyecto.
- **Cifrado en reposo de mensajes:** Los cuerpos de los mensajes se cifran antes de persistirse en Oracle mediante `ENCRYPTION_SERVICE_P1` usando **AES-256-GCM** con claves derivadas por versión mediante **HKDF-SHA-256** y nonces aleatorios de 96 bits (`os.urandom(12)`) únicos por operación.
- **Separación criptográfica:** La tabla `ENCRYPTION_KEY_METADATA` en Oracle almacena únicamente identificadores de versión, propósito y estado (`ACTIVE`, `DECRYPT_ONLY`, `RETIRED`), jamás material criptográfico maestro.
- **Autenticación y sesiones seguras:**
  - Contraseñas procesadas exclusivamente con **Argon2id**.
  - Tokens de acceso **JWT RS256** verificados por clave pública con `iss`, `aud`, `exp`, `iat`, `jti`, `sub` y `role`.
  - **Refresh tokens** opacos almacenados como hash SHA-256 en `AUTH_REFRESH_TOKENS`, con rotación por uso y revocación automática de toda la familia (`TOKEN_FAMILY_ID`) ante detección de reuso.
- **Acceso mínimo a Oracle Database 19c:**
  - Prohibido conectarse como `SYS`, `SYSTEM` o con el rol `DBA` desde la aplicación.
  - Solo `DATABASE_SERVICE_P1` se conecta a la PDB usando `CHAT_DB_SVC` (rol `ROLE_CHAT_DB_SVC`).
  - Todas las consultas usan variables de enlace (`bind variables`), prohibida la concatenación SQL.
- **Auditoría inmutable:** `AUDIT_EVENTS` bloquea `UPDATE` y `DELETE` mediante el disparador `TRG_AUDIT_APPEND_ONLY` y encadena cada registro con `PREVIOUS_HASH` y `EVENT_HASH` (`HMAC-SHA-256`).
- **Prohibiciones explícitas en código y despliegue:**
  - Prohibido `eval`, `exec`, `pickle`, `shell=True`, `verify=False` y `CORS *`.
  - Prohibido el uso de contenedores (Docker, Podman, Kubernetes, Helm o OCI).

---

## 2. Versiones Soportadas

| Versión | Estado | Soporte de parches de seguridad |
|---|---|---|
| `1.x` | Activa | Sí (Python 3.14+, Oracle 19c) |
| `< 1.0` | No soportada | No |

---

## 3. Reporte Responsable de Vulnerabilidades

Si identificas una vulnerabilidad en cualquiera de los 10 microservicios, el esquema Oracle o los scripts de despliegue:

1. **No publiques detalles ni exploits en issues públicos.**
2. Documenta:
   - Servicio o componente afectado (`GATEWAY_SERVICE_P1`, `ENCRYPTION_SERVICE_P1`, etc.).
   - Versión de código/commit y sistema operativo de la VM.
   - Pasos reproducibles mínimos, impacto esperado y evidencia sanitizada (sin tokens ni secretos reales).
3. Envía el reporte al equipo de seguridad interna / responsables académicos o corporativos del repositorio a través del canal cifrado asignado.
4. **Tiempos objetivo de respuesta:**
   - Acuse de recibo: `< 24 horas`.
   - Triaje inicial y asignación de severidad CVSS / STRIDE: `< 72 horas`.
   - Mitigación temporal o parche en severidad Crítica/Alta: `< 7 días`.

---

## 4. Verificaciones Automatizadas de Seguridad

Antes de aprobar cualquier cambio o despliegue a producción:

1. **Análisis estático Python (`bandit` + `ruff` regla `S`):**
   ```bash
   ruff check .
   bandit -r shared gateway_service authentication_service user_service message_service history_service audit_service encryption_service database_service monitoring_service gui_client -c pyproject.toml
   ```
2. **Auditoría de dependencias (`pip-audit`) y SBOM (`cyclonedx-py`):**
   ```bash
   pip-audit --strict
   cyclonedx-py environment -o sbom-cyclonedx.json
   ```
3. **Escaneo de secretos (`gitleaks`):**
   ```bash
   gitleaks detect --source . --config .gitleaks.toml --verbose
   ```
4. **Verificación de privilegios Oracle y cadena de auditoría:**
   Ejecutar `database/verification/verify_privileges.sql` y el endpoint de verificación de integridad en `AUDIT_SERVICE_P1`.

---

## 5. Controles Operativos Obligatorios

- Ejecutar los servicios Linux bajo cuentas dedicadas sin login interactivo (`svc-chat-*`).
- Mantener los archivos `.env` y llaves privadas con permisos `0600` y propiedad del usuario del servicio.
- Habilitar firewall estricto en cada VM ([docs/FIREWALL_RULES.md](docs/FIREWALL_RULES.md)) permitiendo únicamente los puertos de origen autorizados.
- Revisar periódicamente alertas de Prometheus/Grafana por intentos de reuso de refresh tokens, fallos de integridad HMAC en auditoría, errores `5xx` en `DATABASE_SERVICE_P1` o vencimiento de certificados mTLS.
