# Configuración de Oracle Database 19c — `chat_distribuido_p1`

`DATABASE_SERVICE_P1` (`192.168.10.17:8007`) es el **único componente** autorizado a comunicarse con **Oracle Database 19c** (`192.168.10.20:1521`), utilizando el driver oficial `python-oracledb` en **modo Thin** (sin requerir Oracle Instant Client en las VMs de aplicación).

---

## 1. Requisitos de Instancia y PDB

- **Motor:** Oracle Database 19c (19.3+ / XE 19c/21c compatible con esquema 19c) ejecutándose nativamente sobre su VM (`vm-oracle-p1`, `192.168.10.20`).
- **PDB dedicada:** Usar una Pluggable Database de aplicación (`ORCLPDB1` o `XEPDB1`), nunca crear objetos de aplicación en `CDB$ROOT`.
- **Zona horaria:** Todas las columnas temporales usan `TIMESTAMP(6) WITH TIME ZONE` normalizadas a `UTC`.
- **Juego de caracteres:** `AL32UTF8` obligatorio para soporte completo UTF-8 en mensajes y perfiles.

---

## 2. Cuentas de Mínimo Privilegio (Sin `SYS`, `SYSTEM` ni `DBA`)

El proyecto define tres cuentas técnicas separadas en [database/sql/011_create_roles.sql](database/sql/011_create_roles.sql) y [database/sql/012_create_service_accounts.sql](database/sql/012_create_service_accounts.sql):

| Cuenta Oracle | Rol / Privilegios | Uso | Estado habitual |
|---|---|---|---|
| `CHAT_DB_SVC` | `CREATE SESSION`, `ROLE_CHAT_DB_SVC` (`SELECT, INSERT, UPDATE` en tablas operativas; `SELECT, INSERT` en `AUDIT_EVENTS`; `SELECT` en catálogos) | Runtime de `DATABASE_SERVICE_P1` | `UNLOCK` |
| `CHAT_MIGRATOR_SVC` | `CREATE SESSION, CREATE TABLE, CREATE SEQUENCE, CREATE TRIGGER` | Ejecución controlada de migraciones DDL | **`LOCK` fuera de ventana de migración** |
| `CHAT_MONITOR_RO` | `CREATE SESSION`, `ROLE_CHAT_READONLY` (`SELECT` en `SCHEMA_VERSIONS`, `AUDIT_EVENTS`, `CHAT_USERS`) | Inspección de solo lectura y auditoría | `UNLOCK` |

> **Regla estricta:** Ningún archivo `.env` de `DATABASE_SERVICE_P1` puede contener credenciales de `SYS`, `SYSTEM` o `CHAT_MIGRATOR_SVC`.

---

## 3. Ejecución Inicial del Esquema

Conectarse a la PDB destino como administrador de esquema autorizado durante la instalación inicial (usando SQLcl o SQL*Plus), **reemplazando antes** las contraseñas placeholder de `012_create_service_accounts.sql`:

```sql
-- Verificar que estamos en la PDB correcta
SHOW CON_NAME;

-- Ejecutar en orden estricto:
@database/sql/001_create_schema_version.sql
@database/sql/002_create_users.sql
@database/sql/003_create_authentication.sql
@database/sql/004_create_contacts.sql
@database/sql/005_create_conversations.sql
@database/sql/006_create_messages.sql
@database/sql/007_create_message_status.sql
@database/sql/008_create_audit.sql
@database/sql/009_create_encryption_metadata.sql
@database/sql/010_create_indexes.sql
@database/sql/011_create_roles.sql
@database/sql/012_create_service_accounts.sql
-- Opcional solo en ambiente DEV/TEST (nunca en produccion):
-- @database/sql/013_seed_development.sql
```

### Verificación Posterior

```sql
@database/verification/verify_schema.sql
@database/verification/verify_constraints.sql
@database/verification/verify_indexes.sql
@database/verification/verify_privileges.sql
```

Confirmar que `TRG_AUDIT_APPEND_ONLY` está `ENABLED` y que `CHAT_DB_SVC` no posee `DBA` ni `DELETE` sobre `AUDIT_EVENTS`.

---

## 4. Configuración de `python-oracledb` Thin Mode y Pool

En `DATABASE_SERVICE_P1`, el pool se inicializa mediante `oracledb.create_pool_async` (o `create_pool` con `asyncio.to_thread` si aplica según versión) en modo **Thin**:

| Parámetro `.env` | Valor recomendado | Descripción |
|---|---|---|
| `ORACLE_DSN` | `oracle.chat.internal:1521/ORCLPDB1` | Cadena Easy Connect hacia la PDB |
| `ORACLE_USER` | `CHAT_DB_SVC` | Usuario mínimo privilegio |
| `ORACLE_PASSWORD` | `(SecretStr)` | Contraseña rotada de `CHAT_DB_SVC` |
| `ORACLE_POOL_MIN` | `4` | Conexiones mínimas precalentadas |
| `ORACLE_POOL_MAX` | `20` | Límite duro de sesiones simultáneas |
| `ORACLE_POOL_INCREMENT` | `2` | Crecimiento bajo demanda |
| `ORACLE_CALL_TIMEOUT_MS` | `5000` | Timeout máximo por consulta SQL |
| `ORACLE_PING_INTERVAL` | `60` | Validación de conexiones inactivas |

### Cifrado Oracle Net Nativo (`sqlnet.ora`)
En `vm-oracle-p1` (`$ORACLE_HOME/network/admin/sqlnet.ora`) habilitar cifrado nativo compatible con `python-oracledb` Thin mode (o TCPS en puerto `2484`):

```ini
SQLNET.ENCRYPTION_SERVER = REQUIRED
SQLNET.ENCRYPTION_TYPES_SERVER = (AES256)
SQLNET.CRYPTO_CHECKSUM_SERVER = REQUIRED
SQLNET.CRYPTO_CHECKSUM_TYPES_SERVER = (SHA256)
```

---

## 5. Rollback Controlado

Si una actualización de esquema falla en laboratorio o mantenimiento, ejecutar los scripts de `database/rollback/` en orden inverso (`013` hasta `001`) tras respaldar la PDB con RMAN / Data Pump.
