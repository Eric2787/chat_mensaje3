# Arquitectura del Sistema — `chat_distribuido_p1`

Este documento describe la arquitectura distribuida completa de `chat_distribuido_p1` y contiene los **15 diagramas Mermaid** normativos del sistema.

> **Restricción arquitectónica obligatoria:** No se utilizan contenedores (Docker, Podman, Kubernetes, Helm ni OCI). Cada microservicio y el motor Oracle Database 19c operan directamente sobre el sistema operativo nativo de su máquina virtual independiente.

---

## Resumen de Componentes y Responsabilidades

| Servicio | Responsabilidad | Comunicaciones Salientes Permitidas |
|---|---|---|
| `GUI_CLIENT_P1` | Interfaz de usuario Tkinter (stdlib Python 3.14; fallback sobre PySide6), sesión JWT en memoria, WS tiempo real | Únicamente `GATEWAY_SERVICE_P1` (`HTTPS` / `WSS`) |
| `GATEWAY_SERVICE_P1` | Terminación TLS, validación JWT, rate limit, enrutamiento HTTP/WS | `AUTH`, `USER`, `MESSAGE`, `HISTORY`, `AUDIT` |
| `AUTHENTICATION_SERVICE_P1` | Registro, login Argon2id, emisión RS256, refresh rotativo | `DATABASE_SERVICE_P1`, `AUDIT_SERVICE_P1` |
| `USER_SERVICE_P1` | Perfiles, privacidad, contactos, bloqueos | `DATABASE_SERVICE_P1`, `AUDIT_SERVICE_P1` |
| `MESSAGE_SERVICE_P1` | Validación participantes/bloqueos, cifrado y envío de mensajes | `ENCRYPTION_SERVICE_P1`, `DATABASE_SERVICE_P1`, `AUDIT_SERVICE_P1`, `GATEWAY_SERVICE_P1` (push WS) |
| `HISTORY_SERVICE_P1` | Lectura paginada por cursor y descifrado autorizado | `ENCRYPTION_SERVICE_P1`, `DATABASE_SERVICE_P1`, `AUDIT_SERVICE_P1` |
| `AUDIT_SERVICE_P1` | Registro append-only con cadena HMAC-SHA-256 | `DATABASE_SERVICE_P1` |
| `ENCRYPTION_SERVICE_P1` | AES-256-GCM + HKDF-SHA-256 + gestión de versiones | `DATABASE_SERVICE_P1` (metadatos), `AUDIT_SERVICE_P1` |
| `DATABASE_SERVICE_P1` | Único acceso a Oracle 19c mediante `python-oracledb` Thin mode | `Oracle Database 19c` (`192.168.10.20:1521`) |
| `MONITORING_SERVICE_P1` | Agregación de salud `/health/live`, `/health/ready`, `/metrics` | Todos los microservicios HTTP |

---

## Diagrama 1: Arquitectura General

```mermaid
flowchart TD
    GUI["GUI_CLIENT_P1 (Estacion Windows 11 / Linux)"]
    GW["GATEWAY_SERVICE_P1 (VM 192.168.10.10:8000)"]
    AUTH["AUTHENTICATION_SERVICE_P1 (VM 192.168.10.11:8001)"]
    USR["USER_SERVICE_P1 (VM 192.168.10.12:8002)"]
    MSG["MESSAGE_SERVICE_P1 (VM 192.168.10.13:8003)"]
    HIS["HISTORY_SERVICE_P1 (VM 192.168.10.14:8004)"]
    AUD["AUDIT_SERVICE_P1 (VM 192.168.10.15:8005)"]
    ENC["ENCRYPTION_SERVICE_P1 (VM 192.168.10.16:8006)"]
    DBS["DATABASE_SERVICE_P1 (VM 192.168.10.17:8007)"]
    MON["MONITORING_SERVICE_P1 (VM 192.168.10.18:9090)"]
    ORA["Oracle Database 19c (VM 192.168.10.20:1521)"]

    GUI -->|"HTTPS / WSS (TLS 1.3)"| GW
    GW -->|"mTLS"| AUTH
    GW -->|"mTLS"| USR
    GW -->|"mTLS"| MSG
    GW -->|"mTLS"| HIS

    MSG -->|"mTLS (Cifrar)"| ENC
    HIS -->|"mTLS (Descifrar)"| ENC

    AUTH -->|"mTLS"| DBS
    USR -->|"mTLS"| DBS
    MSG -->|"mTLS"| DBS
    HIS -->|"mTLS"| DBS
    ENC -->|"mTLS (Metadatos)"| DBS
    AUD -->|"mTLS (Append-only)"| DBS

    GW -->|"mTLS (Eventos)"| AUD
    AUTH -->|"mTLS (Eventos)"| AUD
    USR -->|"mTLS (Eventos)"| AUD
    MSG -->|"mTLS (Eventos)"| AUD
    HIS -->|"mTLS (Eventos)"| AUD
    ENC -->|"mTLS (Eventos)"| AUD

    DBS -->|"Oracle Net Thin Mode"| ORA

    MON -->|"mTLS /health y /metrics"| GW
    MON -->|"mTLS /health y /metrics"| AUTH
    MON -->|"mTLS /health y /metrics"| USR
    MON -->|"mTLS /health y /metrics"| MSG
    MON -->|"mTLS /health y /metrics"| HIS
    MON -->|"mTLS /health y /metrics"| AUD
    MON -->|"mTLS /health y /metrics"| ENC
    MON -->|"mTLS /health y /metrics"| DBS
```

---

## Diagrama 2: Registro de Usuario

```mermaid
sequenceDiagram
    autonumber
    participant C as "GUI_CLIENT_P1"
    participant GW as "GATEWAY_SERVICE_P1"
    participant AUTH as "AUTHENTICATION_SERVICE_P1"
    participant DB as "DATABASE_SERVICE_P1"
    participant ORA as "Oracle 19c"
    participant AUD as "AUDIT_SERVICE_P1"

    C->>GW: "POST /api/v1/auth/register (username, email, display_name, password)"
    GW->>GW: "Validar rate limit y correlation_id"
    GW->>AUTH: "POST /internal/v1/auth/register (mTLS)"
    AUTH->>AUTH: "Validar politica de contrasena y derivar hash Argon2id"
    AUTH->>DB: "POST /internal/v1/db/users/register"
    DB->>ORA: "INSERT INTO CHAT_USERS y AUTH_CREDENTIALS (transaccion unica)"
    ORA-->>DB: "OK / Error ORA-00001 si duplicado"
    DB-->>AUTH: "201 Created (user_id) / 409 Conflict"
    AUTH->>AUD: "POST /internal/v1/audit/events (USER_REGISTER)"
    AUD->>DB: "INSERT INTO AUDIT_EVENTS (cadena HMAC)"
    AUTH-->>GW: "201 Created (user_id, username)"
    GW-->>C: "201 Created"
```

---

## Diagrama 3: Inicio de Sesión

```mermaid
sequenceDiagram
    autonumber
    participant C as "GUI_CLIENT_P1"
    participant GW as "GATEWAY_SERVICE_P1"
    participant AUTH as "AUTHENTICATION_SERVICE_P1"
    participant DB as "DATABASE_SERVICE_P1"
    participant AUD as "AUDIT_SERVICE_P1"

    C->>GW: "POST /api/v1/auth/login (username, password)"
    GW->>AUTH: "POST /internal/v1/auth/login (source_ip, user_agent)"
    AUTH->>DB: "GET /internal/v1/db/auth/credentials/{username}"
    DB-->>AUTH: "user_id, password_hash, role_name, failed_attempts, locked_until"
    alt "Cuenta bloqueada o inactiva"
        AUTH->>AUD: "Evento LOGIN_DENIED"
        AUTH-->>GW: "423 Locked / 403 Forbidden"
        GW-->>C: "Error normalizado"
    else "Credenciales verificadas con Argon2id"
        AUTH->>AUTH: "Firmar Access JWT RS256 y generar Refresh Token opaco"
        AUTH->>DB: "Crear AUTH_SESSIONS y AUTH_REFRESH_TOKENS (SHA-256), resetear failed_attempts"
        AUTH->>AUD: "Evento LOGIN_SUCCESS"
        AUTH-->>GW: "200 OK (access_token, refresh_token, expires_in, user)"
        GW-->>C: "200 OK"
    else "Contrasena invalida"
        AUTH->>DB: "Incrementar failed_attempts y aplicar lockout si >= umbral"
        AUTH->>AUD: "Evento LOGIN_FAILED"
        AUTH-->>GW: "401 Unauthorized"
        GW-->>C: "401 Unauthorized"
    end
```

---

## Diagrama 4: Refresh Token (Rotación y Detección de Reuso)

```mermaid
sequenceDiagram
    autonumber
    participant C as "GUI_CLIENT_P1"
    participant GW as "GATEWAY_SERVICE_P1"
    participant AUTH as "AUTHENTICATION_SERVICE_P1"
    participant DB as "DATABASE_SERVICE_P1"
    participant AUD as "AUDIT_SERVICE_P1"

    C->>GW: "POST /api/v1/auth/refresh (refresh_token)"
    GW->>AUTH: "POST /internal/v1/auth/refresh"
    AUTH->>AUTH: "Calcular SHA-256(refresh_token)"
    AUTH->>DB: "GET /internal/v1/db/auth/refresh-tokens/by-hash"
    DB-->>AUTH: "token_id, session_id, family_id, is_used, is_revoked, expires_at"
    alt "is_used == 1 o is_revoked == 1 (REUSO DETECTADO)"
        AUTH->>DB: "POST /internal/v1/db/auth/families/{family_id}/revoke-all"
        AUTH->>AUD: "Evento REFRESH_TOKEN_REUSE_DETECTED (severidad alta)"
        AUTH-->>GW: "401 Unauthorized (TOKEN_REUSE_DETECTED)"
        GW-->>C: "401 Unauthorized (sesion revocada)"
    else "Token vigente y no usado"
        AUTH->>DB: "Marcar token actual is_used=1 e insertar nuevo refresh_token hijo"
        AUTH->>AUTH: "Firmar nuevo Access JWT RS256"
        AUTH->>AUD: "Evento TOKEN_REFRESHED"
        AUTH-->>GW: "200 OK (nuevo access_token, nuevo refresh_token)"
        GW-->>C: "200 OK"
    end
```

---

## Diagrama 5: Envío de Mensajes

```mermaid
sequenceDiagram
    autonumber
    participant C1 as "GUI_CLIENT_P1 (Emisor)"
    participant GW as "GATEWAY_SERVICE_P1"
    participant MSG as "MESSAGE_SERVICE_P1"
    participant ENC as "ENCRYPTION_SERVICE_P1"
    participant DB as "DATABASE_SERVICE_P1"
    participant AUD as "AUDIT_SERVICE_P1"
    participant C2 as "GUI_CLIENT_P1 (Receptor)"

    C1->>GW: "POST /api/v1/messages (conversation_id, client_message_id, content)"
    GW->>GW: "Validar JWT RS256 y extraer sender_id"
    GW->>MSG: "POST /internal/v1/messages"
    MSG->>DB: "Verificar membresia activa en CONVERSATION_PARTICIPANTS y ausencia en USER_BLOCKS"
    MSG->>DB: "Verificar idempotencia (conversation_id, sender_id, client_message_id)"
    alt "Mensaje ya existente (reintento idempotente)"
        DB-->>MSG: "Registro existente"
        MSG-->>GW: "200 OK (mensaje previo)"
        GW-->>C1: "200 OK"
    else "Mensaje nuevo"
        MSG->>ENC: "POST /internal/v1/encrypt (plaintext, aad=conversation_id:sender_id)"
        ENC-->>MSG: "encrypted_payload (v1:nonce:ciphertext:tag), key_version"
        MSG->>DB: "INSERT CHAT_MESSAGES y MESSAGE_DELIVERY_STATUS"
        MSG->>AUD: "Evento MESSAGE_SENT"
        MSG->>GW: "POST /internal/v1/ws/dispatch (evento message.new para participantes)"
        GW-->>C2: "Push WebSocket cifrado por TLS"
        MSG-->>GW: "201 Created (message_id, status=SENT)"
        GW-->>C1: "201 Created"
    end
```

---

## Diagrama 6: Comunicación WebSocket en Tiempo Real

```mermaid
sequenceDiagram
    autonumber
    participant C as "GUI_CLIENT_P1"
    participant GW as "GATEWAY_SERVICE_P1"
    participant MSG as "MESSAGE_SERVICE_P1"
    participant DB as "DATABASE_SERVICE_P1"

    C->>GW: "WSS Connect /ws?token=<access_jwt> (o header Authorization)"
    GW->>GW: "Verificar firma RS256, exp, aud y registrar conexion en ConnectionManager"
    GW-->>C: "WS Frame: connection.ack (session_id, heartbeat_interval_s)"
    loop "Cada 25s"
        C->>GW: "WS Frame: ping"
        GW-->>C: "WS Frame: pong"
    end
    Note over GW,MSG: "Cuando llega un mensaje o recibo de lectura"
    MSG->>GW: "POST /internal/v1/ws/dispatch (target_user_ids, event_type, payload)"
    GW->>C: "WS Frame: message.new / message.status"
    C->>GW: "WS Frame: delivery.ack (message_id, status=DELIVERED|READ)"
    GW->>MSG: "POST /internal/v1/messages/{message_id}/status"
    MSG->>DB: "UPDATE MESSAGE_DELIVERY_STATUS"
```

---

## Diagrama 7: Persistencia en Oracle Database 19c

```mermaid
flowchart LR
    AUTH["AUTHENTICATION_SERVICE_P1"]
    USR["USER_SERVICE_P1"]
    MSG["MESSAGE_SERVICE_P1"]
    HIS["HISTORY_SERVICE_P1"]
    AUD["AUDIT_SERVICE_P1"]
    ENC["ENCRYPTION_SERVICE_P1"]

    subgraph VM_DB["VM DATABASE_SERVICE_P1 (192.168.10.17:8007)"]
        API["FastAPI Internal DB API"]
        VAL["Validacion Pydantic + SQL Parametrizado"]
        POOL["Pool python-oracledb Thin Mode (min=4, max=20)"]
    end

    subgraph VM_ORA["VM Oracle Database 19c (192.168.10.20:1521)"]
        PDB["PDB Aplicacion (XEPDB1 / ORCLPDB1)"]
        USR_ORA["Cuenta CHAT_DB_SVC (ROLE_CHAT_DB_SVC)"]
        TRG["Trigger TRG_AUDIT_APPEND_ONLY"]
    end

    AUTH -->|"mTLS"| API
    USR -->|"mTLS"| API
    MSG -->|"mTLS"| API
    HIS -->|"mTLS"| API
    AUD -->|"mTLS"| API
    ENC -->|"mTLS"| API

    API --> VAL --> POOL -->|"Oracle Net (Bind Variables)"| USR_ORA --> PDB
    PDB --- TRG
```

---

## Diagrama 8: Consulta de Historial

```mermaid
sequenceDiagram
    autonumber
    participant C as "GUI_CLIENT_P1"
    participant GW as "GATEWAY_SERVICE_P1"
    participant HIS as "HISTORY_SERVICE_P1"
    participant DB as "DATABASE_SERVICE_P1"
    participant ENC as "ENCRYPTION_SERVICE_P1"
    participant AUD as "AUDIT_SERVICE_P1"

    C->>GW: "GET /api/v1/history/conversations/{id}?cursor=...&limit=50"
    GW->>GW: "Validar JWT y extraer requester_id"
    GW->>HIS: "GET /internal/v1/history/conversations/{id}?requester_id=..."
    HIS->>DB: "Verificar que requester_id pertenece a CONVERSATION_PARTICIPANTS"
    alt "No es participante"
        HIS->>AUD: "Evento HISTORY_ACCESS_DENIED"
        HIS-->>GW: "403 Forbidden"
        GW-->>C: "403 Forbidden"
    else "Participante autorizado"
        HIS->>DB: "SELECT paginado por cursor sobre CHAT_MESSAGES + MESSAGE_DELIVERY_STATUS"
        DB-->>HIS: "Lista de mensajes cifrados (encrypted_payload, key_version)"
        HIS->>ENC: "POST /internal/v1/decrypt/batch (items con aad)"
        ENC-->>HIS: "Mensajes descifrados en memoria"
        HIS->>AUD: "Evento HISTORY_READ"
        HIS-->>GW: "200 OK (items, next_cursor, has_more)"
        GW-->>C: "200 OK"
    end
```

---

## Diagrama 9: Auditoría Append-Only con Cadena HMAC

```mermaid
sequenceDiagram
    autonumber
    participant SVC as "Microservicio Emisor"
    participant AUD as "AUDIT_SERVICE_P1"
    participant DB as "DATABASE_SERVICE_P1"
    participant ORA as "Oracle 19c (AUDIT_EVENTS)"

    SVC->>AUD: "POST /internal/v1/audit/events (actor_id, action, resource, result, correlation_id)"
    AUD->>DB: "GET /internal/v1/db/audit/latest-hash"
    DB->>ORA: "SELECT EVENT_HASH FROM AUDIT_EVENTS ORDER BY SEQUENCE_NO DESC FETCH FIRST 1 ROW ONLY"
    ORA-->>DB: "previous_hash (o GENESIS_000...)"
    DB-->>AUD: "previous_hash"
    AUD->>AUD: "Calcular EVENT_HASH = HMAC_SHA256(AUDIT_HMAC_KEY, previous_hash + canonical_payload)"
    AUD->>DB: "POST /internal/v1/db/audit/events"
    DB->>ORA: "INSERT INTO AUDIT_EVENTS"
    Note over ORA: "TRG_AUDIT_APPEND_ONLY bloquea cualquier UPDATE o DELETE (-20001)"
    ORA-->>DB: "201 Created (sequence_no, event_id, event_hash)"
    DB-->>AUD: "201 Created"
    AUD-->>SVC: "202 Accepted / 201 Created"
```

---

## Diagrama 10: Rotación de Claves

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: "Generar nueva version vN (AES-256-GCM + HKDF-SHA-256)"
    ACTIVE --> DECRYPT_ONLY: "Promover vN+1 a ACTIVE y marcar vN como DECRYPT_ONLY"
    DECRYPT_ONLY --> RETIRED: "Re-cifrar mensajes antiguos o expirar retencion"
    RETIRED --> [*]: "Auditar retiro en AUDIT_EVENTS"

    note right of ACTIVE
        Se usa para cifrar nuevos mensajes
        y descifrar mensajes de su version
    end note

    note right of DECRYPT_ONLY
        Solo se usa para descifrar historial
        existente sin interrupcion del servicio
    end note
```

---

## Diagrama 11: Distribución de Máquinas Virtuales (Sin Contenedores)

```mermaid
flowchart TB
    subgraph HOST["Infraestructura de Virtualizacion (Proxmox / VMware / KVM / VirtualBox)"]
        VM1["VM-01: vm-gateway-p1 | Linux | GATEWAY_SERVICE_P1 (:8000)"]
        VM2["VM-02: vm-auth-p1 | Linux | AUTHENTICATION_SERVICE_P1 (:8001)"]
        VM3["VM-03: vm-user-p1 | Linux | USER_SERVICE_P1 (:8002)"]
        VM4["VM-04: vm-message-p1 | Linux | MESSAGE_SERVICE_P1 (:8003)"]
        VM5["VM-05: vm-history-p1 | Linux | HISTORY_SERVICE_P1 (:8004)"]
        VM6["VM-06: vm-audit-p1 | Linux | AUDIT_SERVICE_P1 (:8005)"]
        VM7["VM-07: vm-database-p1 | Linux | DATABASE_SERVICE_P1 (:8007)"]
        VM8["VM-08: vm-encryption-p1 | Linux | ENCRYPTION_SERVICE_P1 (:8006)"]
        VM9["VM-09: vm-monitoring-p1 | Linux | MONITORING_SERVICE_P1 (:9090)"]
        VM10["VM-10: vm-oracle-p1 | Oracle Linux | Oracle Database 19c (:1521)"]
        VM11["VM-11: vm-observability-p1 | Linux | Prometheus (:9090) + Grafana (:3000)"]
        CLI["Estacion Cliente | Windows 11 / Linux | GUI_CLIENT_P1"]
    end
```

---

## Diagrama 12: Topología de Red y Segmentación

```mermaid
flowchart LR
    subgraph Z_CLI["Zona Cliente (192.168.10.48/28)"]
        GUI["GUI_CLIENT_P1 (192.168.10.50)"]
    end

    subgraph Z_DMZ["Zona Edge / DMZ Interna (192.168.10.0/28)"]
        GW["GATEWAY_SERVICE_P1 (192.168.10.10:8000)"]
    end

    subgraph Z_APP["Zona Aplicacion Microservicios (192.168.10.12 - .19)"]
        AUTH["AUTH (:8001)"]
        USR["USER (:8002)"]
        MSG["MESSAGE (:8003)"]
        HIS["HISTORY (:8004)"]
        AUD["AUDIT (:8005)"]
        ENC["ENCRYPTION (:8006)"]
        DBS["DATABASE (:8007)"]
        MON["MONITORING (:9090)"]
    end

    subgraph Z_DATA["Zona Datos Restringida"]
        ORA["Oracle Database 19c (192.168.10.20:1521)"]
    end

    subgraph Z_OBS["Zona Observabilidad"]
        OBS["Prometheus (:9090) + Grafana (:3000) (192.168.10.18)"]
    end

    GUI -->|"TLS 1.3 TCP/8443"| GW
    GW -->|"mTLS TCP/8001-8005"| AUTH & USR & MSG & HIS & AUD
    MSG & HIS -->|"mTLS TCP/8006"| ENC
    AUTH & USR & MSG & HIS & AUD & ENC -->|"mTLS TCP/8007"| DBS
    DBS -->|"Unico permitido TCP/1521"| ORA
    OBS -->|"Scrape mTLS /metrics"| GW & AUTH & USR & MSG & HIS & AUD & ENC & DBS & MON
```

---

## Diagrama 13: Flujo Normalizado de Errores

```mermaid
flowchart TD
    REQ["Peticion HTTP entrante"] --> PARSE{"Validacion Pydantic / Auth / Negocio"}
    PARSE -->|"Error de validacion (422)"| MAP["Manejador Global de Excepciones"]
    PARSE -->|"No autorizado (401/403)"| MAP
    PARSE -->|"Recurso inexistente / Conflicto (404/409)"| MAP
    PARSE -->|"Falla dependencia / Timeout (502/503/504)"| MAP
    PARSE -->|"Excepcion no controlada (500)"| SAN["Sanitizar stacktrace (no exponer detalles internos)"] --> MAP
    MAP --> ENV["Construir JSON: error.code, error.message, error.correlation_id, error.details"]
    ENV --> LOG["Registrar JSON log estructurado con correlation_id y status_code"]
    LOG --> RESP["Responder al cliente HTTP"]
```

---

## Diagrama 14: Reintentos Idempotentes, Backoff, Jitter y Circuit Breaker

```mermaid
flowchart TD
    CALL["Llamada HTTP saliente (con X-Correlation-ID y X-Idempotency-Key)"] --> CB{"Estado Circuit Breaker"}
    CB -->|"OPEN (fallos >= umbral)"| FAIL_FAST["Retornar 503 Service Unavailable inmediatamente"]
    CB -->|"CLOSED o HALF-OPEN"| EXEC["Ejecutar peticion mTLS con timeout estricto"]
    EXEC -->|"2xx / 4xx no transitorio"| SUCCESS["Registrar exito -> Cerrar Circuit Breaker"]
    EXEC -->|"Timeout / 502 / 503 / 504"| CHK_IDEM{"Operacion segura o idempotente?"}
    CHK_IDEM -->|"No"| RECORD_FAIL["Registrar fallo en Circuit Breaker y propagar error"]
    CHK_IDEM -->|"Si y intento < max_retries"| WAIT["Esperar backoff exponencial + full jitter"]
    WAIT --> EXEC
    CHK_IDEM -->|"Agotados reintentos"| TRIP{"Supera umbral de fallos?"}
    TRIP -->|"Si"| OPEN_CB["Abrir Circuit Breaker por cooldown_s"]
    TRIP -->|"No"| RECORD_FAIL
```

---

## Diagrama 15: Inicio y Detención Ordenada de Servicios

```mermaid
flowchart LR
    subgraph START["Orden de Arranque (Boot / Deploy)"]
        S1["1. Oracle 19c"] --> S2["2. DATABASE_SERVICE_P1"]
        S2 --> S3["3. ENCRYPTION_SERVICE_P1 y AUDIT_SERVICE_P1"]
        S3 --> S4["4. AUTHENTICATION y USER_SERVICE_P1"]
        S4 --> S5["5. MESSAGE y HISTORY_SERVICE_P1"]
        S5 --> S6["6. GATEWAY_SERVICE_P1"]
        S6 --> S7["7. MONITORING_SERVICE_P1 y Prometheus/Grafana"]
        S7 --> S8["8. GUI_CLIENT_P1"]
    end

    subgraph STOP["Orden de Detencion Segura (Graceful Shutdown)"]
        T1["1. Cerrar GUI_CLIENT_P1 y drenar GATEWAY_SERVICE_P1"] --> T2["2. Detener MESSAGE, HISTORY, USER, AUTH"]
        T2 --> T3["3. Detener ENCRYPTION y AUDIT (flush logs/cola)"]
        T3 --> T4["4. Cerrar pool de DATABASE_SERVICE_P1"]
        T4 --> T5["5. Detener MONITORING_SERVICE_P1 y Oracle (si mantenimiento)"]
    end
```
