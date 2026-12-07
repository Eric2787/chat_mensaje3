-- 013_seed_development.sql
-- Oracle Database 19c: Datos iniciales de roles, permisos y metadatos de clave (SOLO catalogo/desarrollo)

MERGE INTO AUTH_ROLES dst
USING (
    SELECT 'USER' AS ROLE_NAME, 'Usuario estandar del sistema de chat' AS DESCRIPTION FROM DUAL UNION ALL
    SELECT 'MODERATOR', 'Moderador con permisos de revision operativa' FROM DUAL UNION ALL
    SELECT 'AUDITOR', 'Auditor autorizado para consultar registros e integridad' FROM DUAL UNION ALL
    SELECT 'ADMIN', 'Administrador del sistema con privilegios de gestion' FROM DUAL
) src
ON (dst.ROLE_NAME = src.ROLE_NAME)
WHEN NOT MATCHED THEN
    INSERT (ROLE_NAME, DESCRIPTION) VALUES (src.ROLE_NAME, src.DESCRIPTION);

MERGE INTO AUTH_PERMISSIONS dst
USING (
    SELECT 'chat:send' AS PERMISSION_CODE, 'Enviar mensajes en conversaciones propias' AS DESCRIPTION FROM DUAL UNION ALL
    SELECT 'chat:read_history', 'Consultar historial de conversaciones propias' FROM DUAL UNION ALL
    SELECT 'user:manage_self', 'Gestionar perfil y contactos propios' FROM DUAL UNION ALL
    SELECT 'audit:read', 'Consultar eventos de auditoria y verificar integridad' FROM DUAL UNION ALL
    SELECT 'encryption:rotate', 'Ejecutar rotacion de versiones de clave' FROM DUAL UNION ALL
    SELECT 'admin:users', 'Activar o desactivar cuentas de usuario' FROM DUAL
) src
ON (dst.PERMISSION_CODE = src.PERMISSION_CODE)
WHEN NOT MATCHED THEN
    INSERT (PERMISSION_CODE, DESCRIPTION) VALUES (src.PERMISSION_CODE, src.DESCRIPTION);

MERGE INTO AUTH_ROLE_PERMISSIONS dst
USING (
    SELECT 'USER' AS ROLE_NAME, 'chat:send' AS PERMISSION_CODE FROM DUAL UNION ALL
    SELECT 'USER', 'chat:read_history' FROM DUAL UNION ALL
    SELECT 'USER', 'user:manage_self' FROM DUAL UNION ALL
    SELECT 'MODERATOR', 'chat:send' FROM DUAL UNION ALL
    SELECT 'MODERATOR', 'chat:read_history' FROM DUAL UNION ALL
    SELECT 'MODERATOR', 'user:manage_self' FROM DUAL UNION ALL
    SELECT 'AUDITOR', 'audit:read' FROM DUAL UNION ALL
    SELECT 'ADMIN', 'chat:send' FROM DUAL UNION ALL
    SELECT 'ADMIN', 'chat:read_history' FROM DUAL UNION ALL
    SELECT 'ADMIN', 'user:manage_self' FROM DUAL UNION ALL
    SELECT 'ADMIN', 'audit:read' FROM DUAL UNION ALL
    SELECT 'ADMIN', 'encryption:rotate' FROM DUAL UNION ALL
    SELECT 'ADMIN', 'admin:users' FROM DUAL
) src
ON (dst.ROLE_NAME = src.ROLE_NAME AND dst.PERMISSION_CODE = src.PERMISSION_CODE)
WHEN NOT MATCHED THEN
    INSERT (ROLE_NAME, PERMISSION_CODE) VALUES (src.ROLE_NAME, src.PERMISSION_CODE);

MERGE INTO ENCRYPTION_KEY_METADATA dst
USING (
    SELECT 'v1' AS KEY_VERSION, 'message_payload' AS KEY_PURPOSE FROM DUAL UNION ALL
    SELECT 'v1', 'audit_metadata' FROM DUAL UNION ALL
    SELECT 'v1', 'file_key' FROM DUAL
) src
ON (dst.KEY_VERSION = src.KEY_VERSION AND dst.KEY_PURPOSE = src.KEY_PURPOSE)
WHEN NOT MATCHED THEN
    INSERT (KEY_VERSION, KEY_PURPOSE, ALGORITHM, KDF_ALGORITHM, STATUS)
    VALUES (src.KEY_VERSION, src.KEY_PURPOSE, 'AES-256-GCM', 'HKDF-SHA-256', 'ACTIVE');

INSERT INTO SCHEMA_VERSIONS (
    VERSION_ID, MIGRATION_NAME, CHECKSUM_SHA256, APPLIED_BY, EXECUTION_MS, STATUS
) VALUES (
    13, '013_seed_development.sql', 'SHA256_PLACEHOLDER_013', USER, 15, 'APPLIED'
);

COMMIT;
