# Modelo de Amenazas STRIDE — `chat_distribuido_p1`

Este documento evalúa las **27 amenazas de seguridad** identificadas para el sistema distribuido `chat_distribuido_p1` bajo metodología **STRIDE** (*Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service, Elevation of Privilege*).

Para cada amenaza se especifican los 10 atributos obligatorios: **Activo**, **Actor**, **Vector**, **Probabilidad**, **Impacto**, **Severidad**, **Mitigación**, **Riesgo residual**, **Servicio responsable** y **Prueba de validación**.

---

## Matriz Completa de Amenazas (1 a 27)

### 1. Suplantación de usuarios (Spoofing)
- **Activo:** Identidad de usuarios finales en `CHAT_USERS` y sesiones activas.
- **Actor:** Atacante externo o usuario malicioso en la red cliente.
- **Vector:** Uso de credenciales robadas, falsificación de encabezados `X-User-Id` o intento de forjar tokens JWT sin la clave privada RS256.
- **Probabilidad:** Media.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Verificación de contraseñas con **Argon2id**, tokens de acceso **JWT RS256** firmados asimétricamente con validación estricta de `iss`, `aud`, `exp`, `alg=RS256`, y sobreescritura obligatoria de identidad en `GATEWAY_SERVICE_P1` ignorando headers de usuario enviados por el cliente.
- **Riesgo residual:** Bajo (dependiente de higiene de contraseñas del usuario).
- **Servicio responsable:** `AUTHENTICATION_SERVICE_P1` y `GATEWAY_SERVICE_P1`.
- **Prueba de validación:** Test automatizado enviando JWT con algoritmo `none`, firma inválida o header `X-User-Id` forjado esperando `HTTP 401`.

### 2. Suplantación de servicios (Spoofing)
- **Activo:** Comunicación interna entre los 10 microservicios.
- **Actor:** Atacante con acceso a la red LAN interna o proceso no autorizado en una VM.
- **Vector:** Envío de peticiones HTTP directas a puertos internos (`8001`–`8008`) haciéndose pasar por `GATEWAY_SERVICE_P1` o `MESSAGE_SERVICE_P1`.
- **Probabilidad:** Media.
- **Impacto:** Crítico.
- **Severidad:** Crítica.
- **Mitigación:** **mTLS obligatorio** emitido por la CA interna con validación de CN/SAN del certificado cliente, firewall por IP origen permitida y tokens/firmas de servicio en llamadas críticas.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Todos los microservicios internos y `GATEWAY_SERVICE_P1`.
- **Prueba de validación:** Intento de conexión TLS sin certificado cliente o con certificado de otro servicio hacia `DATABASE_SERVICE_P1:8007` esperando rechazo de handshake TLS.

### 3. Robo de tokens (Information Disclosure / Spoofing)
- **Activo:** Access tokens JWT y Refresh tokens opacos.
- **Actor:** Atacante con intercepción de red, malware local o acceso a logs.
- **Vector:** Captura de tráfico sin cifrar, extracción de tokens desde archivos de log o almacenamiento en texto plano.
- **Probabilidad:** Media.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Transporte exclusivamente sobre **TLS 1.3/1.2**, almacenamiento de tokens en memoria en `GUI_CLIENT_P1` (sin escribirlos en disco), enmascaramiento automático de `Authorization`, `access_token` y `refresh_token` en todos los logs JSON, vida corta de Access JWT (15 min) y rotación de refresh tokens con detección de reuso.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** `GUI_CLIENT_P1`, `GATEWAY_SERVICE_P1` y `AUTHENTICATION_SERVICE_P1`.
- **Prueba de validación:** Inspección de logs JSON tras login y refresh verificando valores `[REDACTED]` y test de reuso de refresh token revocando la familia completa.

### 4. Replay (Tampering / Spoofing)
- **Activo:** Peticiones autenticadas de envío de mensajes, cambios de perfil y operaciones internas.
- **Actor:** Atacante capaz de reenviar solicitudes previamente capturadas.
- **Vector:** Reenvío repetido de `POST /api/v1/messages` o peticiones firmadas internas.
- **Probabilidad:** Media.
- **Impacto:** Medio.
- **Severidad:** Media.
- **Mitigación:** TLS con forward secrecy, clave de idempotencia única `UQ_MSG_IDEMPOTENCY (CONVERSATION_ID, SENDER_ID, CLIENT_MESSAGE_ID)` en Oracle, validación de `jti` y expiración corta en JWT.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** `MESSAGE_SERVICE_P1` y `DATABASE_SERVICE_P1`.
- **Prueba de validación:** Reenvío duplicado del mismo `client_message_id` verificando que Oracle no duplica filas y devuelve el mismo `message_id`.

### 5. Manipulación (Tampering)
- **Activo:** Cuerpos de mensajes, payloads JSON, parámetros de consulta y respuestas en tránsito.
- **Actor:** Atacante en posición Man-in-the-Middle o usuario que altera payloads cifrados.
- **Vector:** Modificación de bytes del ciphertext o alteración de parámetros JSON entre cliente y backend.
- **Probabilidad:** Baja.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Cifrado autenticado **AES-256-GCM** con AAD (`conversation_id:sender_id`) que falla ante cualquier alteración de 1 bit, validación estricta de esquemas con Pydantic v2 (`extra="forbid"` donde aplica) y TLS 1.3 en tránsito.
- **Riesgo residual:** Muy bajo.
- **Servicio responsable:** `ENCRYPTION_SERVICE_P1` y `GATEWAY_SERVICE_P1`.
- **Prueba de validación:** Test unitario alterando 1 byte del ciphertext o del tag GCM esperando excepción de autenticación criptográfica (`InvalidTag` -> `HTTP 422`/`500` controlado).

### 6. SQL Injection (Tampering / Information Disclosure)
- **Activo:** Base de datos Oracle Database 19c (`CHAT_USERS`, `AUTH_CREDENTIALS`, `CHAT_MESSAGES`, `AUDIT_EVENTS`).
- **Actor:** Atacante externo vía campos de búsqueda, login o parámetros URL.
- **Vector:** Inyección de payloads SQL (`' OR 1=1 --`, `UNION SELECT`) en `username`, filtros de búsqueda o cursores de paginación.
- **Probabilidad:** Media.
- **Impacto:** Crítico.
- **Severidad:** Crítica.
- **Mitigación:** Centralización exclusiva en `DATABASE_SERVICE_P1`, uso obligatorio de **bind variables** (`:param`) en `python-oracledb`, prohibición de SQL concatenado en revisión estática (`bandit`/`ruff S608`) y validación previa de tipos/longitudes con Pydantic.
- **Riesgo residual:** Muy bajo.
- **Servicio responsable:** `DATABASE_SERVICE_P1`.
- **Prueba de validación:** Batería de pruebas con payloads SQLi en endpoints de búsqueda de usuarios, login e historial verificando ausencia de errores `ORA-` y respuesta normalizada `422`/`200` vacía.

### 7. Escalada de privilegios (Elevation of Privilege)
- **Activo:** Roles administrativos (`ADMIN`, `MODERATOR`, `AUDITOR`) y cuentas técnicas de Oracle.
- **Actor:** Usuario autenticado con rol `USER` o servicio comprometido.
- **Vector:** Modificación del campo `role` en registro/perfil, invocación de endpoints administrativos sin autorización RBAC o conexión a Oracle con privilegios altos.
- **Probabilidad:** Media.
- **Impacto:** Crítico.
- **Severidad:** Crítica.
- **Mitigación:** Asignación forzada de rol `USER` en registro, validación RBAC explícita en backend por cada endpoint, separación de cuentas Oracle sin `SYS`/`SYSTEM`/`DBA` (solo `ROLE_CHAT_DB_SVC` para `DATABASE_SERVICE_P1`).
- **Riesgo residual:** Bajo.
- **Servicio responsable:** `AUTHENTICATION_SERVICE_P1`, `AUDIT_SERVICE_P1` y `DATABASE_SERVICE_P1`.
- **Prueba de validación:** Usuario con rol `USER` intentando consultar `/api/v1/audit/events` o modificar su rol vía `PATCH /users/me` esperando `HTTP 403`/`422`, más ejecución de `database/verification/verify_privileges.sql`.

### 8. IDOR — Insecure Direct Object Reference (Information Disclosure / Tampering)
- **Activo:** Conversaciones, mensajes privados y perfiles con restricciones de privacidad.
- **Actor:** Usuario autenticado malicioso.
- **Vector:** Solicitar `/api/v1/history/conversations/{otro_uuid}` o `/api/v1/messages/{otro_id}` enumerando UUIDs ajenos.
- **Probabilidad:** Alta (sin controles).
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Verificación obligatoria en `HISTORY_SERVICE_P1` y `MESSAGE_SERVICE_P1` contra `CONVERSATION_PARTICIPANTS` (`IS_ACTIVE = 1`) usando el `sub` extraído del JWT validado, además de verificación de `USER_BLOCKS` y `PRIVACY_SEARCHABLE`.
- **Riesgo residual:** Muy bajo.
- **Servicio responsable:** `HISTORY_SERVICE_P1`, `MESSAGE_SERVICE_P1` y `USER_SERVICE_P1`.
- **Prueba de validación:** Usuario A solicitando historial o enviando mensaje a conversación donde solo participan B y C esperando `HTTP 403 Forbidden`.

### 9. Fuerza bruta (Spoofing / Denial of Service)
- **Activo:** Cuentas de usuario en `AUTH_CREDENTIALS`.
- **Actor:** Atacante automatizado contra `/api/v1/auth/login`.
- **Vector:** Miles de intentos de contraseña contra un mismo `username`.
- **Probabilidad:** Alta.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Bloqueo temporal progresivo (`FAILED_ATTEMPTS` y `LOCKED_UNTIL_UTC` en `AUTH_CREDENTIALS`), costo computacional elevado con Argon2id y rate limiting por IP/usuario en `GATEWAY_SERVICE_P1`.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** `AUTHENTICATION_SERVICE_P1` y `GATEWAY_SERVICE_P1`.
- **Prueba de validación:** Secuencia de intentos fallidos superando el umbral configurado verificando retorno `HTTP 423 Locked` y registro en `AUDIT_EVENTS`.

### 10. Credential stuffing (Spoofing)
- **Activo:** Cuentas de usuario con contraseñas reutilizadas de brechas externas.
- **Actor:** Atacante con listas de pares `email:password` filtrados usando múltiples IPs.
- **Vector:** Pruebas distribuidas de login a baja velocidad por usuario.
- **Probabilidad:** Media.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Política estricta de complejidad de contraseña (longitud mínima >= 12), rate limiting global en `GATEWAY_SERVICE_P1`, lockout por cuenta, alertas en Prometheus por picos de `LOGIN_FAILED` y rotación/revocación inmediata de sesiones ante actividad anómala.
- **Riesgo residual:** Medio-Bajo (inherente si usuarios reutilizan contraseñas sin MFA).
- **Servicio responsable:** `GATEWAY_SERVICE_P1`, `AUTHENTICATION_SERVICE_P1` y `MONITORING_SERVICE_P1`.
- **Prueba de validación:** Simulación de ráfagas de `401` verificando activación de rate limit `HTTP 429` y emisión de métrica `auth_login_failures_total`.

### 11. Denegación de servicio — DoS (Denial of Service)
- **Activo:** Disponibilidad de `GATEWAY_SERVICE_P1`, WebSocket y pool Oracle.
- **Actor:** Atacante externo o cliente defectuoso.
- **Vector:** Flood HTTP/WS, payloads JSON gigantes, slowloris o agotamiento del pool de conexiones a Oracle.
- **Probabilidad:** Alta.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Rate limiting en `GATEWAY_SERVICE_P1`, límites máximos de tamaño de payload (`PAYLOAD_SIZE_BYTES <= 65536` y límite de body HTTP), timeouts estrictos en Uvicorn y `httpx`, circuit breakers, límites de conexiones WebSocket por usuario y pool acotado (`min`/`max`) en `DATABASE_SERVICE_P1`.
- **Riesgo residual:** Medio-Bajo (en capa de red requiere protección perimetral adicional).
- **Servicio responsable:** `GATEWAY_SERVICE_P1` y `DATABASE_SERVICE_P1`.
- **Prueba de validación:** Prueba de carga enviando ráfagas sobre el umbral verificando `HTTP 429` y estabilidad de `/health/ready` en `DATABASE_SERVICE_P1`.

### 12. Intercepción LAN (Information Disclosure)
- **Activo:** Tráfico entre cliente, microservicios y Oracle Database 19c.
- **Actor:** Atacante con capacidad de sniffing ARP/SPAN en la red local.
- **Vector:** Captura de paquetes con Wireshark/tcpdump buscando credenciales, JWT o texto claro de mensajes.
- **Probabilidad:** Media.
- **Impacto:** Crítico.
- **Severidad:** Crítica.
- **Mitigación:** TLS 1.3/1.2 en el borde, mTLS interno entre los 10 servicios, segmentación de red/VLAN, firewall estricto por host y cifrado de capa de aplicación (`AES-256-GCM`) sobre mensajes antes de llegar a Oracle.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** `GATEWAY_SERVICE_P1`, todos los servicios HTTP y `ENCRYPTION_SERVICE_P1`.
- **Prueba de validación:** Captura `tcpdump`/`tshark` en laboratorio verificando tráfico TLS cifrado y ausencia total de mensajes o contraseñas en texto claro.

### 13. Máquina virtual comprometida (Elevation of Privilege / Information Disclosure)
- **Activo:** Host VM de un microservicio individual.
- **Actor:** Atacante que logra ejecución remota en una VM (por ejemplo `vm-message-p1`).
- **Vector:** Acceso a archivos locales, variables de entorno o intentos de conexión a otros servicios/Oracle.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Aislamiento de un servicio por VM, cuentas Linux no privilegiadas (`svc-chat-*`), firewall host-based permitiendo solo pares autorizados, separación criptográfica (ni `MESSAGE_SERVICE_P1` ni `DATABASE_SERVICE_P1` poseen las llaves maestras de `ENCRYPTION_SERVICE_P1`), y prohibición de credenciales Oracle fuera de `vm-database-p1`.
- **Riesgo residual:** Medio-Bajo (contención de radio de explosión).
- **Servicio responsable:** Infraestructura de VMs y `DATABASE_SERVICE_P1` / `ENCRYPTION_SERVICE_P1`.
- **Prueba de validación:** Desde `vm-message-p1` intentar conexión TCP a `192.168.10.20:1521` (Oracle) verificando bloqueo total por firewall y ausencia de secretos Oracle en la VM.

### 14. Manipulación de logs (Repudiation / Tampering)
- **Activo:** Archivos de log JSON estructurados (`logs/*.log`) de cada servicio.
- **Actor:** Administrador local comprometido o atacante con acceso parcial a disco.
- **Vector:** Edición o borrado de archivos de log locales para ocultar intrusiones.
- **Probabilidad:** Baja.
- **Impacto:** Medio.
- **Severidad:** Media.
- **Mitigación:** Logs con permisos restrictivos (`0640` / propietario `svc-chat-*`), rotación controlada con `RotatingFileHandler`, correlación con eventos inmutables en `AUDIT_SERVICE_P1` y envío opcional hacia colector centralizado de solo escritura.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Todos los servicios HTTP y `AUDIT_SERVICE_P1`.
- **Prueba de validación:** Verificar permisos de `logs/` y validar que eventos críticos quedan duplicados en `AUDIT_EVENTS` con `correlation_id`.

### 15. Manipulación de auditoría (Repudiation / Tampering)
- **Activo:** Tabla `AUDIT_EVENTS` y su integridad histórica.
- **Actor:** Atacante con acceso a SQL o intento de abuso desde aplicación.
- **Vector:** Ejecución de `UPDATE` o `DELETE` sobre `AUDIT_EVENTS` o inserción de eventos falsos para alterar la cronología.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Disparador Oracle `TRG_AUDIT_APPEND_ONLY` que lanza `ORA-20001` ante `UPDATE`/`DELETE`, permisos en `ROLE_CHAT_DB_SVC` limitados a `SELECT, INSERT` sobre `AUDIT_EVENTS`, y cadena criptográfica `PREVIOUS_HASH` / `EVENT_HASH` calculada con `HMAC-SHA-256` cuya clave reside únicamente en `AUDIT_SERVICE_P1`.
- **Riesgo residual:** Muy bajo.
- **Servicio responsable:** `AUDIT_SERVICE_P1` y `DATABASE_SERVICE_P1`.
- **Prueba de validación:** Intentar `DELETE FROM AUDIT_EVENTS` en Oracle verificando `ORA-20001` y ejecutar endpoint `GET /internal/v1/audit/verify-chain` detectando cualquier alteración simulada.

### 16. Exfiltración de Oracle (Information Disclosure)
- **Activo:** Datos de usuarios, credenciales y mensajes en Oracle 19c.
- **Actor:** Atacante con acceso a backup, consulta no autorizada o dump de tabla `CHAT_MESSAGES`.
- **Vector:** Lectura directa de tablas Oracle buscando contenido de conversaciones o contraseñas.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Contraseñas almacenadas solo como hash **Argon2id**, refresh tokens almacenados solo como hash **SHA-256**, cuerpos de mensajes almacenados únicamente cifrados con **AES-256-GCM** sin claves en Oracle, y acceso restringido por red únicamente desde `vm-database-p1`.
- **Riesgo residual:** Muy bajo.
- **Servicio responsable:** `DATABASE_SERVICE_P1`, `ENCRYPTION_SERVICE_P1` y `AUTHENTICATION_SERVICE_P1`.
- **Prueba de validación:** Consulta `SELECT ENCRYPTED_PAYLOAD FROM CHAT_MESSAGES` confirmando formato cifrado opaco y ausencia de texto claro o claves maestras en Oracle.

### 17. Robo de claves (Information Disclosure / Tampering)
- **Activo:** `MASTER_ENCRYPTION_KEY`, `JWT_PRIVATE_KEY` (RS256), `AUDIT_HMAC_KEY` y llaves privadas TLS.
- **Actor:** Atacante con lectura de archivos o filtración en Git/logs.
- **Vector:** Commit accidental de `.env` o `.pem`, lectura de archivos con permisos `0644` o exposición en endpoints `/metrics`/`/health`.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Crítica.
- **Mitigación:** `.gitignore` estricto + hook/escaneo `gitleaks`, uso obligatorio de `SecretStr`, prohibición de loggear claves, permisos `0600` (solo lectura para la cuenta del servicio dueño), segregación por VM (la clave de auditoría solo está en `vm-audit-p1`, la clave JWT privada solo en `vm-auth-p1`, la clave AES maestra solo en `vm-encryption-p1`) y rotación periódica documentada.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** `ENCRYPTION_SERVICE_P1`, `AUTHENTICATION_SERVICE_P1`, `AUDIT_SERVICE_P1`.
- **Prueba de validación:** Ejecución de `gitleaks detect`, verificación de permisos de `.env` y llaves `.key`/`.pem` (`0600`).

### 18. Reutilización de nonces (Information Disclosure / Tampering)
- **Activo:** Confidencialidad e integridad de mensajes cifrados con `AES-256-GCM`.
- **Actor:** Falla criptográfica o manipulación de estado de contador/PRNG.
- **Vector:** Cifrar dos mensajes distintos con la misma clave derivada y el mismo nonce de 96 bits.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Crítica.
- **Mitigación:** Generación por mensaje de un salt/contexto único por operación o derivación HKDF-SHA-256 por mensaje (`info = key_version + msg_salt`) combinada con nonce CSPRNG de 96 bits (`secrets.token_bytes(12)`), garantizando probabilidad despreciable de colisión y rotación periódica de versión de clave.
- **Riesgo residual:** Muy bajo.
- **Servicio responsable:** `ENCRYPTION_SERVICE_P1`.
- **Prueba de validación:** Test unitario cifrando 1000 veces el mismo plaintext verificando unicidad del 100% de los nonces/salts y ciphertexts resultantes.

### 19. Dependencias comprometidas (Tampering / Elevation of Privilege)
- **Activo:** Entorno Python de los 10 servicios y `GUI_CLIENT_P1`.
- **Actor:** Atacante en ecosistema PyPI o mantenedor comprometido.
- **Vector:** Instalación de paquetes con vulnerabilidades conocidas (CVE) o typosquatting.
- **Probabilidad:** Media.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Versiones fijadas con hashes o rangos auditados en `requirements.txt` / `requirements-lock.txt`, auditoría continua con `pip-audit`, generación de SBOM CycloneDX y prohibición de instalar paquetes directamente desde Internet sin verificación en producción.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Todos los servicios (pipeline de construcción/despliegue).
- **Prueba de validación:** Ejecución de `pip-audit --strict` sin CVEs críticos/altos sin mitigar.

### 20. Cadena de suministro — Supply Chain (Tampering)
- **Activo:** Artefactos de despliegue, código fuente, plantillas SQL y scripts operativos.
- **Actor:** Atacante en proceso de transferencia o build.
- **Vector:** Modificación de código o dependencias entre desarrollo y VMs de producción.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Verificación de checksums SHA-256 de archivos desplegados, firmas/etiquetas de release en Git, SBOM CycloneDX verificable y despliegue reproducible por servicio en `.venv` aislado sin contenedores externos no verificados.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Equipo de Operaciones / Despliegue.
- **Prueba de validación:** Verificación de hashes SHA-256 de artefactos y generación de `sbom-cyclonedx.json` en CI/local.

### 21. Ataques WebSocket (DoS / Spoofing / Tampering)
- **Activo:** Endpoint `/ws` de `GATEWAY_SERVICE_P1`.
- **Actor:** Atacante externo o cliente autenticado abusivo.
- **Vector:** Conexiones WS sin autenticar (CSWSH - Cross-Site WebSocket Hijacking), flood de tramas gigantes o agotamiento de descriptores de socket.
- **Probabilidad:** Media.
- **Impacto:** Alto.
- **Severidad:** Alta.
- **Mitigación:** Validación estricta de JWT RS256 en el handshake WS, validación de `Origin` (sin comodines `*`), límite máximo de conexiones activas por usuario, límite máximo de tamaño de trama, timeouts de heartbeat/idle y manejo controlado de backpressure.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** `GATEWAY_SERVICE_P1`.
- **Prueba de validación:** Intentar conexión WS sin token, con token expirado o enviando trama superior al límite verificando cierre con código WS `1008`/`1009`.

### 22. Movimiento lateral (Elevation of Privilege / Information Disclosure)
- **Activo:** VMs internas de la red `192.168.10.0/24`.
- **Actor:** Atacante que comprometió una VM periférica (por ejemplo `vm-gateway-p1`).
- **Vector:** Escaneo de puertos y pivoteo hacia `vm-oracle-p1`, `vm-encryption-p1` o `vm-audit-p1`.
- **Probabilidad:** Media.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Reglas de firewall host-based en cada VM permitiendo únicamente el par exacto `(IP origen, puerto destino)` necesario; `GATEWAY_SERVICE_P1` no tiene acceso de red ni a `ENCRYPTION_SERVICE_P1` ni a `DATABASE_SERVICE_P1` ni a Oracle 19c; SSH administrativo restringido solo a IP de bastión/gestión con autenticación por clave pública.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Infraestructura de Red/Firewall de todas las VMs.
- **Prueba de validación:** Pruebas de conectividad `nc -zv` / `Test-NetConnection` desde `vm-gateway-p1` hacia `192.168.10.17:8007` y `192.168.10.20:1521` confirmando rechazo/timeout.

### 23. Manipulación de archivos `.env` (Tampering / Elevation of Privilege)
- **Activo:** Archivos `.env` locales de cada servicio (`config/service.env`).
- **Actor:** Usuario local no autorizado en la VM o script malicioso.
- **Vector:** Alteración de URLs internas, desactivación de TLS, reemplazo de claves públicas JWT o modificación de límites de seguridad.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Validación estricta en `settings.py` (`pydantic_settings`) que rechaza URLs inseguras (`http://` en producción cuando mTLS está activo), puertos inválidos o secretos vacíos; permisos `0600` con propietario `root` o usuario de servicio dedicado y verificación de integridad (AIDE/SHA-256).
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Cada microservicio (`settings.py`) y administración del SO.
- **Prueba de validación:** Arrancar servicio con variable faltante o URL malformada verificando fallo inmediato (*fail-fast*) en `settings.py`.

### 24. Sustitución de binarios (Tampering)
- **Activo:** Intérprete Python 3.14, archivos `.py` de la aplicación y archivos unit de `systemd`.
- **Actor:** Atacante con privilegios locales insuficientemente restringidos.
- **Vector:** Reemplazar `run.py` o módulos en `shared/` para insertar puertas traseras.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Código instalado en `/opt/chat_distribuido_p1` con propietario `root:root` y permisos de solo lectura/ejecución (`0755`/`0644`) para la cuenta del servicio `svc-chat-*` (la cuenta de ejecución no puede escribir su propio código), verificación de hashes SHA-256 y protección `ProtectSystem=strict` en `systemd`.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Administración de SO Linux/Windows.
- **Prueba de validación:** Confirmar que el usuario `svc-chat-*` recibe `Permission denied` al intentar modificar archivos bajo `/opt/chat_distribuido_p1`.

### 25. Modificación del entorno virtual (Tampering)
- **Activo:** Directorio `.venv/` y paquetes instalados en `site-packages`.
- **Actor:** Proceso comprometido del servicio o usuario sin privilegios.
- **Vector:** Inyección de librerías Python maliciosas dentro de `.venv/lib/.../site-packages`.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** `.venv/` propiedad de `root` (o cuenta de despliegue separada) en modo solo lectura para la cuenta de ejecución `svc-chat-*`, `NoNewPrivileges=true` en `systemd` y auditoría periódica con `pip list --format=freeze` contra el manifiesto firmado.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Administración de SO y Pipeline de despliegue.
- **Prueba de validación:** Verificar permisos `0755` propiedad `root` sobre `.venv/` y validar que `svc-chat-*` no puede ejecutar `pip install` en ese entorno.

### 26. Permisos inseguros en archivos (Information Disclosure / Tampering)
- **Activo:** Certificados `.key`, archivos `.env`, archivos de log y scripts SQL.
- **Actor:** Cualquier usuario local en la VM.
- **Vector:** Archivos creados con `umask 0022` (`0644` legible por todos) exponiendo llaves privadas o secretos.
- **Probabilidad:** Media (si no se automatiza).
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Checklist de despliegue obligatorio con `chmod 0600` para `.env` y `.key`, `chmod 0700` para directorios `secrets/` y `certs/private/`, `chmod 0640` para logs y script de verificación previa al arranque.
- **Riesgo residual:** Muy bajo.
- **Servicio responsable:** Administración de SO y scripts de despliegue.
- **Prueba de validación:** Auditoría `find /opt/chat_distribuido_p1 -perm /077 \( -name "*.key" -o -name "*.env" \)` devolviendo cero coincidencias.

### 27. Servicios `systemd` manipulados (Elevation of Privilege / Tampering)
- **Activo:** Unidades `/etc/systemd/system/chat-*.service`.
- **Actor:** Atacante o usuario con sudo mal configurado.
- **Vector:** Modificación de `ExecStart`, `EnvironmentFile` o `User=` para ejecutar comandos arbitrarios como `root`.
- **Probabilidad:** Baja.
- **Impacto:** Crítico.
- **Severidad:** Alta.
- **Mitigación:** Unidades `systemd` propiedad de `root:root` con permisos `0644`, endurecimiento explícito (`User=svc-chat-*`, `NoNewPrivileges=yes`, `PrivateTmp=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `CapabilityBoundingSet=`), monitoreo de integridad sobre `/etc/systemd/system/` y restricción estricta de `sudoers`.
- **Riesgo residual:** Bajo.
- **Servicio responsable:** Administración de SO Linux.
- **Prueba de validación:** Ejecutar `systemd-analyze security chat-gateway.service` verificando puntaje de exposición endurecido y confirmar permisos `0644` propiedad `root`.
