"""Pruebas de contratos de extremo a extremo entre esquema SQL, Gateway, microservicios y observabilidad."""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
SQL_DIR: Path = REPO_ROOT / "database" / "sql"

EXPECTED_SCHEMA: dict[str, set[str]] = {
    "SCHEMA_VERSIONS": {"VERSION_ID", "MIGRATION_NAME", "CHECKSUM_SHA256", "APPLIED_AT_UTC", "STATUS"},
    "CHAT_USERS": {
        "USER_ID",
        "USERNAME",
        "DISPLAY_NAME",
        "EMAIL",
        "IS_ACTIVE",
        "PRIVACY_SEARCHABLE",
        "PRIVACY_SHOW_STATUS",
        "CREATED_AT_UTC",
        "UPDATED_AT_UTC",
    },
    "AUTH_ROLES": {"ROLE_NAME", "DESCRIPTION", "CREATED_AT_UTC"},
    "AUTH_PERMISSIONS": {"PERMISSION_CODE", "DESCRIPTION"},
    "AUTH_ROLE_PERMISSIONS": {"ROLE_NAME", "PERMISSION_CODE"},
    "AUTH_CREDENTIALS": {
        "USER_ID",
        "PASSWORD_HASH",
        "ROLE_NAME",
        "FAILED_ATTEMPTS",
        "LOCKED_UNTIL_UTC",
        "IS_ENABLED",
    },
    "AUTH_SESSIONS": {
        "SESSION_ID",
        "USER_ID",
        "TOKEN_FAMILY_ID",
        "SOURCE_IP",
        "REVOKED",
        "EXPIRES_AT_UTC",
    },
    "AUTH_REFRESH_TOKENS": {
        "TOKEN_ID",
        "SESSION_ID",
        "USER_ID",
        "TOKEN_FAMILY_ID",
        "TOKEN_HASH_SHA256",
        "IS_USED",
        "IS_REVOKED",
        "EXPIRES_AT_UTC",
    },
    "USER_CONTACTS": {"OWNER_USER_ID", "CONTACT_USER_ID", "CREATED_AT_UTC"},
    "USER_BLOCKS": {"BLOCKER_USER_ID", "BLOCKED_USER_ID", "CREATED_AT_UTC"},
    "CHAT_CONVERSATIONS": {
        "CONVERSATION_ID",
        "CONVERSATION_TYPE",
        "CREATED_BY",
        "RETENTION_DAYS",
        "CREATED_AT_UTC",
    },
    "CONVERSATION_PARTICIPANTS": {
        "CONVERSATION_ID",
        "USER_ID",
        "PARTICIPANT_ROLE",
        "IS_ACTIVE",
    },
    "CHAT_MESSAGES": {
        "MESSAGE_ID",
        "CLIENT_MESSAGE_ID",
        "CONVERSATION_ID",
        "SENDER_ID",
        "ENCRYPTED_PAYLOAD",
        "ENCRYPTION_KEY_VERSION",
        "CREATED_AT_UTC",
        "SERVER_RECEIVED_AT_UTC",
        "STATUS",
        "CORRELATION_ID",
        "PAYLOAD_SIZE_BYTES",
    },
    "MESSAGE_DELIVERY_STATUS": {
        "MESSAGE_ID",
        "RECIPIENT_USER_ID",
        "STATUS",
        "DELIVERED_AT_UTC",
        "READ_AT_UTC",
    },
    "AUDIT_EVENTS": {
        "SEQUENCE_NO",
        "EVENT_ID",
        "TIMESTAMP_UTC",
        "SERVICE_NAME",
        "ACTOR_ID",
        "ACTION",
        "RESOURCE_TYPE",
        "RESOURCE_ID",
        "SOURCE_IP",
        "RESULT",
        "CORRELATION_ID",
        "PREVIOUS_HASH",
        "EVENT_HASH",
    },
    "ENCRYPTION_KEY_METADATA": {
        "KEY_VERSION",
        "KEY_PURPOSE",
        "ALGORITHM",
        "KDF_ALGORITHM",
        "STATUS",
    },
    "CHAT_FILES": {
        "FILE_ID",
        "CLIENT_FILE_ID",
        "CONVERSATION_ID",
        "SENDER_ID",
        "ORIGINAL_FILENAME",
        "CONTENT_TYPE",
        "SIZE_BYTES",
        "ENCRYPTED_SIZE_BYTES",
        "SHA256_PLAINTEXT",
        "STORAGE_KEY",
        "WRAPPED_DEK_CIPHERTEXT",
        "WRAPPED_DEK_NONCE",
        "FILE_NONCE",
        "ENCRYPTION_KEY_VERSION",
        "STATUS",
        "IS_DELETED",
        "CORRELATION_ID",
        "CREATED_AT_UTC",
    },
}

HTTP_SERVICES: tuple[str, ...] = (
    "GATEWAY_SERVICE_P1",
    "AUTHENTICATION_SERVICE_P1",
    "USER_SERVICE_P1",
    "MESSAGE_SERVICE_P1",
    "FILES_SERVICE_P1",
    "HISTORY_SERVICE_P1",
    "ENCRYPTION_SERVICE_P1",
    "AUDIT_SERVICE_P1",
    "DATABASE_SERVICE_P1",
    "MONITORING_SERVICE_P1",
)

TABLE_CREATE_RE = re.compile(
    r"CREATE\s+TABLE\s+([A-Z0-9_]+)\s*\((.*?)\)\s*;",
    re.IGNORECASE | re.DOTALL,
)


def _parse_sql_tables() -> dict[str, str]:
    """Extrae bloques CREATE TABLE de los scripts SQL Oracle 19c."""
    tables: dict[str, str] = {}
    for sql_file in sorted(SQL_DIR.glob("*.sql")):
        content = sql_file.read_text(encoding="utf-8")
        for match in TABLE_CREATE_RE.finditer(content):
            tables[match.group(1).upper()] = match.group(2)
    return tables


def test_sql_schema_tables_and_columns_contract() -> None:
    """Valida que todas las tablas y columnas esperadas existan en database/sql/*.sql."""
    assert SQL_DIR.is_dir(), "Falta el directorio database/sql"
    parsed = _parse_sql_tables()

    for table_name, required_cols in EXPECTED_SCHEMA.items():
        assert table_name in parsed, f"Falta tabla SQL obligatoria: {table_name}"
        body_upper = parsed[table_name].upper()
        for col in required_cols:
            assert re.search(rf"\b{re.escape(col)}\b", body_upper), (
                f"Falta la columna '{col}' en la tabla {table_name}"
            )

    audit_sql = (SQL_DIR / "008_create_audit.sql").read_text(encoding="utf-8")
    assert "TRG_AUDIT_APPEND_ONLY" in audit_sql
    assert "BEFORE UPDATE OR DELETE ON AUDIT_EVENTS" in audit_sql


def test_database_service_tables_align_with_sql_schema() -> None:
    """Verifica que las tablas referenciadas en DATABASE_SERVICE_P1 existan en el esquema SQL."""
    db_dir = REPO_ROOT / "DATABASE_SERVICE_P1"
    assert db_dir.is_dir(), "Falta DATABASE_SERVICE_P1 para validar contratos SQL"

    parsed_tables = set(_parse_sql_tables().keys())
    known_prefix_re = re.compile(
        r"\b((?:CHAT|AUTH|USER|CONVERSATION|MESSAGE|AUDIT|ENCRYPTION|SCHEMA)_[A-Z0-9_]+)\b"
    )

    referenced: set[str] = set()
    for py_file in db_dir.rglob("*.py"):
        if "tests" in py_file.parts or ".venv" in py_file.parts:
            continue
        text = py_file.read_text(encoding="utf-8")
        for match in known_prefix_re.finditer(text):
            candidate = match.group(1)
            if candidate in parsed_tables:
                referenced.add(candidate)

    core_tables = {"CHAT_USERS", "AUTH_CREDENTIALS", "CHAT_MESSAGES", "AUDIT_EVENTS"}
    missing_refs = core_tables - referenced
    assert missing_refs == set(), (
        f"DATABASE_SERVICE_P1 no referencia tablas nucleares esperadas del esquema SQL: {missing_refs}"
    )


def test_gateway_routes_and_service_health_contracts() -> None:
    """Valida que Gateway exponga rutas alineadas y cada servicio HTTP tenga health/metrics."""
    gateway_dir = REPO_ROOT / "GATEWAY_SERVICE_P1"
    assert gateway_dir.is_dir(), "Falta GATEWAY_SERVICE_P1 para validar rutas"

    gateway_text = "\n".join(
        p.read_text(encoding="utf-8")
        for p in gateway_dir.rglob("*.py")
        if ".venv" not in p.parts and "tests" not in p.parts
    )
    for route_fragment in ("/auth", "/users", "/messages", "/files", "/history", "/health/live", "/health/ready", "/metrics"):
        assert route_fragment in gateway_text, (
            f"GATEWAY_SERVICE_P1 debe exponer o enrutar '{route_fragment}'"
        )

    for svc in HTTP_SERVICES:
        svc_dir = REPO_ROOT / svc
        assert svc_dir.is_dir(), f"Falta servicio HTTP: {svc}"
        svc_text = "\n".join(
            p.read_text(encoding="utf-8")
            for p in svc_dir.rglob("*.py")
            if ".venv" not in p.parts and "tests" not in p.parts
        )
        for endpoint in ("/health/live", "/health/ready", "/metrics"):
            assert endpoint in svc_text, f"{svc} debe exponer el endpoint obligatorio '{endpoint}'"


def test_deployment_configs_and_dashboards_are_valid() -> None:
    """Valida la integridad sintactica de dashboards JSON y unidades systemd/prometheus."""
    dashboards_dir = REPO_ROOT / "deployment" / "grafana" / "dashboards"
    for name in ("chat_distribuido_overview.json", "security_and_oracle.json"):
        path = dashboards_dir / name
        assert path.is_file(), f"Falta dashboard Grafana: {path}"
        parsed = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(parsed.get("panels"), list) and len(parsed["panels"]) >= 5

    prom_yml = (REPO_ROOT / "deployment" / "prometheus" / "prometheus.yml").read_text(encoding="utf-8")
    for port in (8000, 8001, 8002, 8003, 8004, 8005, 8006, 8007, 8008, 9090, 9091):
        assert f":{port}" in prom_yml, f"Prometheus debe monitorear el puerto {port}"

    systemd_dir = REPO_ROOT / "deployment" / "systemd"
    for svc in HTTP_SERVICES:
        unit_name = svc.lower().replace("_", "-") + ".service"
        unit_path = systemd_dir / unit_name
        assert unit_path.is_file(), f"Falta unidad systemd: {unit_path}"
        unit_text = unit_path.read_text(encoding="utf-8")
        assert f"WorkingDirectory=/opt/chat-distribuido/{svc}" in unit_text
        assert "NoNewPrivileges=true" in unit_text
        assert "ProtectSystem=strict" in unit_text
