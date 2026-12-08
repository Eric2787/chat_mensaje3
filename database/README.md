# Base de Datos Oracle 19c — `chat_distribuido_p1`

## Principios de Diseño
- **Único punto de acceso**: únicamente `DATABASE_SERVICE_P1` (`192.168.10.17:8007`) se conecta a Oracle Database 19c (`192.168.10.20:1521`) utilizando `python-oracledb` en **modo Thin** por defecto.
- **Sin cuentas privilegiadas en aplicación**: prohibido usar `SYS`, `SYSTEM` o el rol `DBA`.
- **Fechas**: todas las columnas temporales utilizan `TIMESTAMP(6) WITH TIME ZONE` normalizadas a `UTC`.
- **Auditoría append-only**: la tabla `AUDIT_EVENTS` incorpora el trigger `TRG_AUDIT_APPEND_ONLY` que bloquea `UPDATE` y `DELETE`, además de la cadena criptográfica `PREVIOUS_HASH` / `EVENT_HASH`.
- **Separación criptográfica**: `ENCRYPTION_KEY_METADATA` almacena exclusivamente versiones, propósito y estado de claves; nunca almacena material maestro de cifrado junto con los datos cifrados.

## Orden de Ejecución
Ejecutar secuencialmente en la PDB destino (`ORCLPDB1` / `XEPDB1`) usando SQLcl o SQL*Plus:
1. `sql/001_create_schema_version.sql` ... `sql/010_create_indexes.sql`
2. `sql/011_create_roles.sql`
3. `sql/012_create_service_accounts.sql` (reemplazando antes las contraseñas temporales)
4. `sql/013_seed_development.sql`
5. `sql/014_create_files.sql`

## Verificación
Ejecutar los scripts en `verification/`:
- `verify_schema.sql`
- `verify_constraints.sql`
- `verify_indexes.sql`
- `verify_privileges.sql`

## Rollback
Ejecutar los scripts de `rollback/` en orden inverso (`013` -> `001`).
