"""Backend Oracle Database 19c usando bind variables y transacciones explicitas."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import oracledb

from app.domain.entities.models import (
    AuditEventEntity,
    BlockEntity,
    ChatFileEntity,
    ContactEntity,
    ConversationEntity,
    CredentialEntity,
    EncryptionKeyMetadataEntity,
    MessageDeliveryStatusEntity,
    MessageEntity,
    ParticipantEntity,
    RefreshTokenEntity,
    SessionEntity,
    UserEntity,
)
from app.domain.exceptions.db_exceptions import (
    DomainConstraintError,
    DuplicateResourceError,
    ResourceNotFoundError,
    StorageBackendError,
)
from app.domain.repositories.interfaces import DatabaseRepository
from app.domain.value_objects.db_types import (
    AuditResult,
    ConversationType,
    FileStatus,
    KeyPurpose,
    KeyStatus,
    MessageStatus,
    ParticipantRole,
    RoleName,
)
from app.infrastructure.database.oracle_pool import OraclePoolManager


def _as_utc(value: Any) -> datetime | None:
    """Normaliza timestamps Oracle a datetime con zona UTC."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _read_clob(value: Any) -> str:
    """Convierte valores CLOB de oracledb a str."""
    if hasattr(value, "read"):
        return str(value.read())
    return str(value)


def _translate_oracle_error(exc: oracledb.Error, context: str) -> Exception:
    """Mapea codigos ORA de integridad a excepciones de dominio."""
    err_obj = exc.args[0] if exc.args else None
    code = getattr(err_obj, "code", 0)
    if code == 1:
        return DuplicateResourceError(context, "unique_constraint")
    if code in (2291, 2292):
        return ResourceNotFoundError(context, "foreign_key")
    if code == 2290:
        return DomainConstraintError(f"Restriccion de integridad violada en {context}.")
    return StorageBackendError(f"Error Oracle en {context}: {exc}")


class OracleDatabaseBackend(DatabaseRepository):
    """Repositorio de dominio sobre Oracle Database 19c en modo Thin."""

    def __init__(self, pool_manager: OraclePoolManager) -> None:
        """Inicializa el repositorio con un OraclePoolManager activo."""
        self._pool = pool_manager

    def health_check(self) -> bool:
        """Verifica conectividad al pool Oracle."""
        return self._pool.health_check()

    def create_user(
        self,
        *,
        user_id: str,
        username: str,
        display_name: str,
        email: str,
        bio: str | None,
        privacy_searchable: bool,
        privacy_show_status: bool,
    ) -> UserEntity:
        """Inserta un usuario en CHAT_USERS usando bind variables."""
        norm_username = username.strip()
        norm_email = email.strip().lower()

        def _op(conn: oracledb.Connection) -> UserEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO CHAT_USERS (
                        USER_ID, USERNAME, DISPLAY_NAME, EMAIL, BIO,
                        IS_ACTIVE, PRIVACY_SEARCHABLE, PRIVACY_SHOW_STATUS
                    ) VALUES (
                        :user_id, :username, :display_name, :email, :bio,
                        1, :privacy_searchable, :privacy_show_status
                    )
                    """,
                    {
                        "user_id": user_id,
                        "username": norm_username,
                        "display_name": display_name.strip(),
                        "email": norm_email,
                        "bio": bio,
                        "privacy_searchable": 1 if privacy_searchable else 0,
                        "privacy_show_status": 1 if privacy_show_status else 0,
                    },
                )
            return self._fetch_user_conn(conn, user_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_USERS") from exc

    def _fetch_user_conn(self, conn: oracledb.Connection, user_id: str) -> UserEntity:
        """Consulta CHAT_USERS por USER_ID dentro de una conexion existente."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT USER_ID, USERNAME, DISPLAY_NAME, EMAIL, BIO,
                       IS_ACTIVE, PRIVACY_SEARCHABLE, PRIVACY_SHOW_STATUS,
                       SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(UPDATED_AT_UTC)
                FROM CHAT_USERS
                WHERE USER_ID = :user_id
                """,
                {"user_id": user_id},
            )
            row = cur.fetchone()
            if not row:
                raise ResourceNotFoundError("User", user_id)
            return self._row_to_user(row)

    @staticmethod
    def _row_to_user(row: tuple[Any, ...]) -> UserEntity:
        """Convierte fila de CHAT_USERS a UserEntity."""
        return UserEntity(
            user_id=str(row[0]),
            username=str(row[1]),
            display_name=str(row[2]),
            email=str(row[3]),
            bio=str(row[4]) if row[4] is not None else None,
            is_active=bool(row[5]),
            privacy_searchable=bool(row[6]),
            privacy_show_status=bool(row[7]),
            created_at_utc=_as_utc(row[8]) or datetime.now(UTC),
            updated_at_utc=_as_utc(row[9]) or datetime.now(UTC),
        )

    def get_user(self, user_id: str) -> UserEntity:
        """Obtiene usuario por USER_ID."""
        try:
            return self._pool.run_read_only(lambda conn: self._fetch_user_conn(conn, user_id))
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_USERS") from exc

    def get_user_by_username(self, username: str) -> UserEntity:
        """Obtiene usuario por USERNAME."""
        def _op(conn: oracledb.Connection) -> UserEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT USER_ID, USERNAME, DISPLAY_NAME, EMAIL, BIO,
                           IS_ACTIVE, PRIVACY_SEARCHABLE, PRIVACY_SHOW_STATUS,
                           SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(UPDATED_AT_UTC)
                    FROM CHAT_USERS
                    WHERE LOWER(USERNAME) = LOWER(:username)
                    """,
                    {"username": username.strip()},
                )
                row = cur.fetchone()
                if not row:
                    raise ResourceNotFoundError("User", username)
                return self._row_to_user(row)

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_USERS") from exc

    def update_user(
        self,
        user_id: str,
        *,
        display_name: str | None,
        bio: str | None,
        is_active: bool | None,
        privacy_searchable: bool | None,
        privacy_show_status: bool | None,
    ) -> UserEntity:
        """Actualiza campos editables de usuario con bind variables."""
        def _op(conn: oracledb.Connection) -> UserEntity:
            current = self._fetch_user_conn(conn, user_id)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE CHAT_USERS
                    SET DISPLAY_NAME = :display_name,
                        BIO = :bio,
                        IS_ACTIVE = :is_active,
                        PRIVACY_SEARCHABLE = :privacy_searchable,
                        PRIVACY_SHOW_STATUS = :privacy_show_status,
                        UPDATED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE USER_ID = :user_id
                    """,
                    {
                        "display_name": display_name.strip() if display_name is not None else current.display_name,
                        "bio": bio if bio is not None else current.bio,
                        "is_active": 1 if (is_active if is_active is not None else current.is_active) else 0,
                        "privacy_searchable": 1 if (privacy_searchable if privacy_searchable is not None else current.privacy_searchable) else 0,
                        "privacy_show_status": 1 if (privacy_show_status if privacy_show_status is not None else current.privacy_show_status) else 0,
                        "user_id": user_id,
                    },
                )
            return self._fetch_user_conn(conn, user_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_USERS") from exc

    def search_users(self, query: str, limit: int, offset: int) -> list[UserEntity]:
        """Busca usuarios activos y buscables usando LIKE parametrizado."""
        pattern = f"%{query.strip().lower()}%"

        def _op(conn: oracledb.Connection) -> list[UserEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT USER_ID, USERNAME, DISPLAY_NAME, EMAIL, BIO,
                           IS_ACTIVE, PRIVACY_SEARCHABLE, PRIVACY_SHOW_STATUS,
                           SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(UPDATED_AT_UTC)
                    FROM CHAT_USERS
                    WHERE IS_ACTIVE = 1
                      AND PRIVACY_SEARCHABLE = 1
                      AND (LOWER(USERNAME) LIKE :pattern OR LOWER(DISPLAY_NAME) LIKE :pattern)
                    ORDER BY LOWER(USERNAME)
                    OFFSET :offset_rows ROWS FETCH NEXT :limit_rows ROWS ONLY
                    """,
                    {"pattern": pattern, "offset_rows": offset, "limit_rows": limit},
                )
                return [self._row_to_user(row) for row in cur.fetchall()]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_USERS") from exc

    def add_contact(
        self, owner_user_id: str, contact_user_id: str, alias_name: str | None
    ) -> ContactEntity:
        """Inserta contacto en USER_CONTACTS."""
        if owner_user_id == contact_user_id:
            raise DomainConstraintError("Un usuario no puede agregarse como propio contacto.")

        def _op(conn: oracledb.Connection) -> ContactEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO USER_CONTACTS (OWNER_USER_ID, CONTACT_USER_ID, ALIAS_NAME)
                    VALUES (:owner_id, :contact_id, :alias_name)
                    """,
                    {
                        "owner_id": owner_user_id,
                        "contact_id": contact_user_id,
                        "alias_name": alias_name,
                    },
                )
                cur.execute(
                    """
                    SELECT OWNER_USER_ID, CONTACT_USER_ID, ALIAS_NAME, SYS_EXTRACT_UTC(CREATED_AT_UTC)
                    FROM USER_CONTACTS
                    WHERE OWNER_USER_ID = :owner_id AND CONTACT_USER_ID = :contact_id
                    """,
                    {"owner_id": owner_user_id, "contact_id": contact_user_id},
                )
                row = cur.fetchone()
                return ContactEntity(
                    owner_user_id=str(row[0]),
                    contact_user_id=str(row[1]),
                    alias_name=str(row[2]) if row[2] is not None else None,
                    created_at_utc=_as_utc(row[3]) or datetime.now(UTC),
                )

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "USER_CONTACTS") from exc

    def remove_contact(self, owner_user_id: str, contact_user_id: str) -> bool:
        """Elimina contacto de USER_CONTACTS."""
        def _op(conn: oracledb.Connection) -> bool:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM USER_CONTACTS
                    WHERE OWNER_USER_ID = :owner_id AND CONTACT_USER_ID = :contact_id
                    """,
                    {"owner_id": owner_user_id, "contact_id": contact_user_id},
                )
                if cur.rowcount == 0:
                    raise ResourceNotFoundError("Contact", f"{owner_user_id}:{contact_user_id}")
                return True

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "USER_CONTACTS") from exc

    def list_contacts(self, owner_user_id: str) -> list[ContactEntity]:
        """Lista contactos de un usuario."""
        def _op(conn: oracledb.Connection) -> list[ContactEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT OWNER_USER_ID, CONTACT_USER_ID, ALIAS_NAME, SYS_EXTRACT_UTC(CREATED_AT_UTC)
                    FROM USER_CONTACTS
                    WHERE OWNER_USER_ID = :owner_id
                    ORDER BY CREATED_AT_UTC DESC
                    """,
                    {"owner_id": owner_user_id},
                )
                return [
                    ContactEntity(
                        owner_user_id=str(row[0]),
                        contact_user_id=str(row[1]),
                        alias_name=str(row[2]) if row[2] is not None else None,
                        created_at_utc=_as_utc(row[3]) or datetime.now(UTC),
                    )
                    for row in cur.fetchall()
                ]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "USER_CONTACTS") from exc

    def add_block(
        self, blocker_user_id: str, blocked_user_id: str, reason: str | None
    ) -> BlockEntity:
        """Inserta bloqueo en USER_BLOCKS."""
        if blocker_user_id == blocked_user_id:
            raise DomainConstraintError("Un usuario no puede bloquearse a si mismo.")

        def _op(conn: oracledb.Connection) -> BlockEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO USER_BLOCKS (BLOCKER_USER_ID, BLOCKED_USER_ID, REASON)
                    VALUES (:blocker_id, :blocked_id, :reason)
                    """,
                    {
                        "blocker_id": blocker_user_id,
                        "blocked_id": blocked_user_id,
                        "reason": reason,
                    },
                )
                cur.execute(
                    """
                    SELECT BLOCKER_USER_ID, BLOCKED_USER_ID, REASON, SYS_EXTRACT_UTC(CREATED_AT_UTC)
                    FROM USER_BLOCKS
                    WHERE BLOCKER_USER_ID = :blocker_id AND BLOCKED_USER_ID = :blocked_id
                    """,
                    {"blocker_id": blocker_user_id, "blocked_id": blocked_user_id},
                )
                row = cur.fetchone()
                return BlockEntity(
                    blocker_user_id=str(row[0]),
                    blocked_user_id=str(row[1]),
                    reason=str(row[2]) if row[2] is not None else None,
                    created_at_utc=_as_utc(row[3]) or datetime.now(UTC),
                )

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "USER_BLOCKS") from exc

    def remove_block(self, blocker_user_id: str, blocked_user_id: str) -> bool:
        """Elimina bloqueo en USER_BLOCKS."""
        def _op(conn: oracledb.Connection) -> bool:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM USER_BLOCKS
                    WHERE BLOCKER_USER_ID = :blocker_id AND BLOCKED_USER_ID = :blocked_id
                    """,
                    {"blocker_id": blocker_user_id, "blocked_id": blocked_user_id},
                )
                if cur.rowcount == 0:
                    raise ResourceNotFoundError("Block", f"{blocker_user_id}:{blocked_user_id}")
                return True

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "USER_BLOCKS") from exc

    def list_blocks(self, blocker_user_id: str) -> list[BlockEntity]:
        """Lista bloqueos creados por un usuario."""
        def _op(conn: oracledb.Connection) -> list[BlockEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT BLOCKER_USER_ID, BLOCKED_USER_ID, REASON, SYS_EXTRACT_UTC(CREATED_AT_UTC)
                    FROM USER_BLOCKS
                    WHERE BLOCKER_USER_ID = :blocker_id
                    ORDER BY CREATED_AT_UTC DESC
                    """,
                    {"blocker_id": blocker_user_id},
                )
                return [
                    BlockEntity(
                        blocker_user_id=str(row[0]),
                        blocked_user_id=str(row[1]),
                        reason=str(row[2]) if row[2] is not None else None,
                        created_at_utc=_as_utc(row[3]) or datetime.now(UTC),
                    )
                    for row in cur.fetchall()
                ]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "USER_BLOCKS") from exc

    def check_block(self, user_a: str, user_b: str) -> dict[str, bool]:
        """Verifica bloqueo bidireccional en USER_BLOCKS."""
        def _op(conn: oracledb.Connection) -> dict[str, bool]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT BLOCKER_USER_ID, BLOCKED_USER_ID
                    FROM USER_BLOCKS
                    WHERE (BLOCKER_USER_ID = :ua AND BLOCKED_USER_ID = :ub)
                       OR (BLOCKER_USER_ID = :ub AND BLOCKED_USER_ID = :ua)
                    """,
                    {"ua": user_a, "ub": user_b},
                )
                rows = cur.fetchall()
                a_blocked_b = any(str(r[0]) == user_a and str(r[1]) == user_b for r in rows)
                b_blocked_a = any(str(r[0]) == user_b and str(r[1]) == user_a for r in rows)
                return {
                    "is_blocked": a_blocked_b or b_blocked_a,
                    "a_blocked_b": a_blocked_b,
                    "b_blocked_a": b_blocked_a,
                }

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "USER_BLOCKS") from exc

    def create_credentials(
        self,
        *,
        user_id: str,
        password_hash: str,
        role_name: str,
        is_enabled: bool,
    ) -> CredentialEntity:
        """Inserta credenciales en AUTH_CREDENTIALS."""
        if role_name not in {item.value for item in RoleName}:
            raise DomainConstraintError(f"Rol invalido: {role_name}", "role_name")

        def _op(conn: oracledb.Connection) -> CredentialEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO AUTH_CREDENTIALS (USER_ID, PASSWORD_HASH, ROLE_NAME, IS_ENABLED)
                    VALUES (:user_id, :password_hash, :role_name, :is_enabled)
                    """,
                    {
                        "user_id": user_id,
                        "password_hash": password_hash,
                        "role_name": role_name,
                        "is_enabled": 1 if is_enabled else 0,
                    },
                )
            return self._fetch_cred_by_user_id(conn, user_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_CREDENTIALS") from exc

    @staticmethod
    def _row_to_credential(row: tuple[Any, ...]) -> CredentialEntity:
        """Convierte fila join CHAT_USERS + AUTH_CREDENTIALS a CredentialEntity."""
        return CredentialEntity(
            user_id=str(row[0]),
            username=str(row[1]),
            password_hash=str(row[2]),
            role_name=str(row[3]),
            failed_attempts=int(row[4]),
            locked_until_utc=_as_utc(row[5]),
            password_changed_utc=_as_utc(row[6]) or datetime.now(UTC),
            is_enabled=bool(row[7]),
            created_at_utc=_as_utc(row[8]) or datetime.now(UTC),
            updated_at_utc=_as_utc(row[9]) or datetime.now(UTC),
        )

    def _fetch_cred_by_user_id(
        self, conn: oracledb.Connection, user_id: str
    ) -> CredentialEntity:
        """Consulta credenciales por USER_ID."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT c.USER_ID, u.USERNAME, c.PASSWORD_HASH, c.ROLE_NAME,
                       c.FAILED_ATTEMPTS, SYS_EXTRACT_UTC(c.LOCKED_UNTIL_UTC), SYS_EXTRACT_UTC(c.PASSWORD_CHANGED_UTC),
                       c.IS_ENABLED, SYS_EXTRACT_UTC(c.CREATED_AT_UTC), SYS_EXTRACT_UTC(c.UPDATED_AT_UTC)
                FROM AUTH_CREDENTIALS c
                JOIN CHAT_USERS u ON u.USER_ID = c.USER_ID
                WHERE c.USER_ID = :user_id
                """,
                {"user_id": user_id},
            )
            row = cur.fetchone()
            if not row:
                raise ResourceNotFoundError("Credential", user_id)
            return self._row_to_credential(row)

    def get_credentials_by_username(self, username: str) -> CredentialEntity:
        """Consulta credenciales por USERNAME."""
        def _op(conn: oracledb.Connection) -> CredentialEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT c.USER_ID, u.USERNAME, c.PASSWORD_HASH, c.ROLE_NAME,
                           c.FAILED_ATTEMPTS, SYS_EXTRACT_UTC(c.LOCKED_UNTIL_UTC), SYS_EXTRACT_UTC(c.PASSWORD_CHANGED_UTC),
                           c.IS_ENABLED, SYS_EXTRACT_UTC(c.CREATED_AT_UTC), SYS_EXTRACT_UTC(c.UPDATED_AT_UTC)
                    FROM AUTH_CREDENTIALS c
                    JOIN CHAT_USERS u ON u.USER_ID = c.USER_ID
                    WHERE LOWER(u.USERNAME) = LOWER(:username)
                    """,
                    {"username": username.strip()},
                )
                row = cur.fetchone()
                if not row:
                    raise ResourceNotFoundError("Credential", username)
                return self._row_to_credential(row)

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_CREDENTIALS") from exc

    def get_credentials_by_user_id(self, user_id: str) -> CredentialEntity:
        """Consulta credenciales por USER_ID."""
        try:
            return self._pool.run_read_only(
                lambda conn: self._fetch_cred_by_user_id(conn, user_id)
            )
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_CREDENTIALS") from exc

    def update_login_state(
        self,
        user_id: str,
        *,
        failed_attempts: int,
        locked_until_utc: datetime | None,
        is_enabled: bool | None,
    ) -> CredentialEntity:
        """Actualiza estado de bloqueo en AUTH_CREDENTIALS."""
        def _op(conn: oracledb.Connection) -> CredentialEntity:
            current = self._fetch_cred_by_user_id(conn, user_id)
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE AUTH_CREDENTIALS
                    SET FAILED_ATTEMPTS = :failed_attempts,
                        LOCKED_UNTIL_UTC = :locked_until_utc,
                        IS_ENABLED = :is_enabled,
                        UPDATED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE USER_ID = :user_id
                    """,
                    {
                        "failed_attempts": failed_attempts,
                        "locked_until_utc": locked_until_utc,
                        "is_enabled": 1 if (is_enabled if is_enabled is not None else current.is_enabled) else 0,
                        "user_id": user_id,
                    },
                )
            return self._fetch_cred_by_user_id(conn, user_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_CREDENTIALS") from exc

    def update_password_hash(self, user_id: str, password_hash: str) -> CredentialEntity:
        """Actualiza PASSWORD_HASH en AUTH_CREDENTIALS."""
        def _op(conn: oracledb.Connection) -> CredentialEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE AUTH_CREDENTIALS
                    SET PASSWORD_HASH = :password_hash,
                        FAILED_ATTEMPTS = 0,
                        LOCKED_UNTIL_UTC = NULL,
                        PASSWORD_CHANGED_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00'),
                        UPDATED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE USER_ID = :user_id
                    """,
                    {"password_hash": password_hash, "user_id": user_id},
                )
                if cur.rowcount == 0:
                    raise ResourceNotFoundError("Credential", user_id)
            return self._fetch_cred_by_user_id(conn, user_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_CREDENTIALS") from exc

    def create_session(
        self,
        *,
        session_id: str,
        user_id: str,
        token_family_id: str,
        source_ip: str,
        user_agent: str | None,
        expires_at_utc: datetime,
    ) -> SessionEntity:
        """Inserta sesion en AUTH_SESSIONS."""
        def _op(conn: oracledb.Connection) -> SessionEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO AUTH_SESSIONS (
                        SESSION_ID, USER_ID, TOKEN_FAMILY_ID, SOURCE_IP,
                        USER_AGENT, EXPIRES_AT_UTC
                    ) VALUES (
                        :session_id, :user_id, :token_family_id, :source_ip,
                        :user_agent, :expires_at_utc
                    )
                    """,
                    {
                        "session_id": session_id,
                        "user_id": user_id,
                        "token_family_id": token_family_id,
                        "source_ip": source_ip,
                        "user_agent": user_agent,
                        "expires_at_utc": expires_at_utc,
                    },
                )
            return self._fetch_session(conn, session_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_SESSIONS") from exc

    def _fetch_session(self, conn: oracledb.Connection, session_id: str) -> SessionEntity:
        """Consulta AUTH_SESSIONS por SESSION_ID."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT SESSION_ID, USER_ID, TOKEN_FAMILY_ID, SOURCE_IP, USER_AGENT,
                       REVOKED, REVOKED_REASON, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(EXPIRES_AT_UTC), SYS_EXTRACT_UTC(LAST_ACTIVITY_UTC)
                FROM AUTH_SESSIONS
                WHERE SESSION_ID = :session_id
                """,
                {"session_id": session_id},
            )
            row = cur.fetchone()
            if not row:
                raise ResourceNotFoundError("Session", session_id)
            return SessionEntity(
                session_id=str(row[0]),
                user_id=str(row[1]),
                token_family_id=str(row[2]),
                source_ip=str(row[3]),
                user_agent=str(row[4]) if row[4] is not None else None,
                revoked=bool(row[5]),
                revoked_reason=str(row[6]) if row[6] is not None else None,
                created_at_utc=_as_utc(row[7]) or datetime.now(UTC),
                expires_at_utc=_as_utc(row[8]) or datetime.now(UTC),
                last_activity_utc=_as_utc(row[9]) or datetime.now(UTC),
            )

    def get_session(self, session_id: str) -> SessionEntity:
        """Obtiene sesion por ID."""
        try:
            return self._pool.run_read_only(lambda conn: self._fetch_session(conn, session_id))
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_SESSIONS") from exc

    def revoke_session(self, session_id: str, reason: str) -> SessionEntity:
        """Revoca sesion por ID."""
        def _op(conn: oracledb.Connection) -> SessionEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE AUTH_SESSIONS
                    SET REVOKED = 1,
                        REVOKED_REASON = :reason,
                        LAST_ACTIVITY_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE SESSION_ID = :session_id
                    """,
                    {"reason": reason, "session_id": session_id},
                )
                if cur.rowcount == 0:
                    raise ResourceNotFoundError("Session", session_id)
            return self._fetch_session(conn, session_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_SESSIONS") from exc

    def revoke_all_sessions(self, user_id: str, reason: str) -> int:
        """Revoca todas las sesiones activas de un usuario."""
        def _op(conn: oracledb.Connection) -> int:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE AUTH_SESSIONS
                    SET REVOKED = 1,
                        REVOKED_REASON = :reason,
                        LAST_ACTIVITY_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE USER_ID = :user_id AND REVOKED = 0
                    """,
                    {"reason": reason, "user_id": user_id},
                )
                return int(cur.rowcount)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_SESSIONS") from exc

    def create_refresh_token(
        self,
        *,
        token_id: str,
        session_id: str,
        user_id: str,
        token_family_id: str,
        token_hash_sha256: str,
        parent_token_id: str | None,
        expires_at_utc: datetime,
    ) -> RefreshTokenEntity:
        """Inserta refresh token rotativo."""
        def _op(conn: oracledb.Connection) -> RefreshTokenEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO AUTH_REFRESH_TOKENS (
                        TOKEN_ID, SESSION_ID, USER_ID, TOKEN_FAMILY_ID,
                        TOKEN_HASH_SHA256, PARENT_TOKEN_ID, EXPIRES_AT_UTC
                    ) VALUES (
                        :token_id, :session_id, :user_id, :token_family_id,
                        :token_hash, :parent_token_id, :expires_at_utc
                    )
                    """,
                    {
                        "token_id": token_id,
                        "session_id": session_id,
                        "user_id": user_id,
                        "token_family_id": token_family_id,
                        "token_hash": token_hash_sha256,
                        "parent_token_id": parent_token_id,
                        "expires_at_utc": expires_at_utc,
                    },
                )
            return self._fetch_refresh_token_by_id(conn, token_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_REFRESH_TOKENS") from exc

    @staticmethod
    def _row_to_refresh_token(row: tuple[Any, ...]) -> RefreshTokenEntity:
        """Convierte fila de AUTH_REFRESH_TOKENS a RefreshTokenEntity."""
        return RefreshTokenEntity(
            token_id=str(row[0]),
            session_id=str(row[1]),
            user_id=str(row[2]),
            token_family_id=str(row[3]),
            token_hash_sha256=str(row[4]),
            parent_token_id=str(row[5]) if row[5] is not None else None,
            is_used=bool(row[6]),
            is_revoked=bool(row[7]),
            issued_at_utc=_as_utc(row[8]) or datetime.now(UTC),
            expires_at_utc=_as_utc(row[9]) or datetime.now(UTC),
            used_at_utc=_as_utc(row[10]),
        )

    def _fetch_refresh_token_by_id(
        self, conn: oracledb.Connection, token_id: str
    ) -> RefreshTokenEntity:
        """Consulta refresh token por TOKEN_ID."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT TOKEN_ID, SESSION_ID, USER_ID, TOKEN_FAMILY_ID,
                       TOKEN_HASH_SHA256, PARENT_TOKEN_ID, IS_USED, IS_REVOKED,
                       SYS_EXTRACT_UTC(ISSUED_AT_UTC), SYS_EXTRACT_UTC(EXPIRES_AT_UTC), SYS_EXTRACT_UTC(USED_AT_UTC)
                FROM AUTH_REFRESH_TOKENS
                WHERE TOKEN_ID = :token_id
                """,
                {"token_id": token_id},
            )
            row = cur.fetchone()
            if not row:
                raise ResourceNotFoundError("RefreshToken", token_id)
            return self._row_to_refresh_token(row)

    def get_refresh_token_by_hash(self, token_hash: str) -> RefreshTokenEntity:
        """Consulta refresh token por TOKEN_HASH_SHA256."""
        def _op(conn: oracledb.Connection) -> RefreshTokenEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT TOKEN_ID, SESSION_ID, USER_ID, TOKEN_FAMILY_ID,
                           TOKEN_HASH_SHA256, PARENT_TOKEN_ID, IS_USED, IS_REVOKED,
                           SYS_EXTRACT_UTC(ISSUED_AT_UTC), SYS_EXTRACT_UTC(EXPIRES_AT_UTC), SYS_EXTRACT_UTC(USED_AT_UTC)
                    FROM AUTH_REFRESH_TOKENS
                    WHERE TOKEN_HASH_SHA256 = :token_hash
                    """,
                    {"token_hash": token_hash},
                )
                row = cur.fetchone()
                if not row:
                    raise ResourceNotFoundError("RefreshToken", token_hash)
                return self._row_to_refresh_token(row)

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_REFRESH_TOKENS") from exc

    def mark_refresh_token_used(self, token_id: str) -> RefreshTokenEntity:
        """Marca refresh token como usado."""
        def _op(conn: oracledb.Connection) -> RefreshTokenEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE AUTH_REFRESH_TOKENS
                    SET IS_USED = 1,
                        USED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE TOKEN_ID = :token_id
                    """,
                    {"token_id": token_id},
                )
                if cur.rowcount == 0:
                    raise ResourceNotFoundError("RefreshToken", token_id)
            return self._fetch_refresh_token_by_id(conn, token_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_REFRESH_TOKENS") from exc

    def revoke_refresh_token_family(self, token_family_id: str) -> int:
        """Revoca toda una familia de refresh tokens."""
        def _op(conn: oracledb.Connection) -> int:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE AUTH_REFRESH_TOKENS
                    SET IS_REVOKED = 1
                    WHERE TOKEN_FAMILY_ID = :family_id AND IS_REVOKED = 0
                    """,
                    {"family_id": token_family_id},
                )
                return int(cur.rowcount)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUTH_REFRESH_TOKENS") from exc

    def create_conversation(
        self,
        *,
        conversation_id: str,
        conversation_type: str,
        title: str | None,
        created_by: str,
        retention_days: int,
        participant_ids: list[str],
    ) -> ConversationEntity:
        """Crea conversacion y participantes dentro de una unica transaccion."""
        if conversation_type not in {item.value for item in ConversationType}:
            raise DomainConstraintError("CONVERSATION_TYPE invalido.", "conversation_type")

        def _op(conn: oracledb.Connection) -> ConversationEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO CHAT_CONVERSATIONS (
                        CONVERSATION_ID, CONVERSATION_TYPE, TITLE, CREATED_BY, RETENTION_DAYS
                    ) VALUES (
                        :conversation_id, :conversation_type, :title, :created_by, :retention_days
                    )
                    """,
                    {
                        "conversation_id": conversation_id,
                        "conversation_type": conversation_type,
                        "title": title,
                        "created_by": created_by,
                        "retention_days": retention_days,
                    },
                )
                unique_members = list(dict.fromkeys([created_by, *participant_ids]))
                for uid in unique_members:
                    role = (
                        ParticipantRole.OWNER.value
                        if uid == created_by
                        else ParticipantRole.MEMBER.value
                    )
                    cur.execute(
                        """
                        INSERT INTO CONVERSATION_PARTICIPANTS (
                            CONVERSATION_ID, USER_ID, PARTICIPANT_ROLE, IS_ACTIVE
                        ) VALUES (
                            :conversation_id, :user_id, :participant_role, 1
                        )
                        """,
                        {
                            "conversation_id": conversation_id,
                            "user_id": uid,
                            "participant_role": role,
                        },
                    )
            return self._fetch_conversation(conn, conversation_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_CONVERSATIONS") from exc

    def _fetch_conversation(
        self, conn: oracledb.Connection, conversation_id: str
    ) -> ConversationEntity:
        """Consulta conversacion y participantes."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT CONVERSATION_ID, CONVERSATION_TYPE, TITLE, CREATED_BY,
                       RETENTION_DAYS, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(UPDATED_AT_UTC)
                FROM CHAT_CONVERSATIONS
                WHERE CONVERSATION_ID = :conversation_id
                """,
                {"conversation_id": conversation_id},
            )
            conv_row = cur.fetchone()
            if not conv_row:
                raise ResourceNotFoundError("Conversation", conversation_id)
            cur.execute(
                """
                SELECT CONVERSATION_ID, USER_ID, PARTICIPANT_ROLE,
                       SYS_EXTRACT_UTC(JOINED_AT_UTC), SYS_EXTRACT_UTC(LEFT_AT_UTC), IS_ACTIVE
                FROM CONVERSATION_PARTICIPANTS
                WHERE CONVERSATION_ID = :conversation_id
                ORDER BY JOINED_AT_UTC ASC
                """,
                {"conversation_id": conversation_id},
            )
            participants = [
                ParticipantEntity(
                    conversation_id=str(p[0]),
                    user_id=str(p[1]),
                    participant_role=str(p[2]),
                    joined_at_utc=_as_utc(p[3]) or datetime.now(UTC),
                    left_at_utc=_as_utc(p[4]),
                    is_active=bool(p[5]),
                )
                for p in cur.fetchall()
            ]
            return ConversationEntity(
                conversation_id=str(conv_row[0]),
                conversation_type=str(conv_row[1]),
                title=str(conv_row[2]) if conv_row[2] is not None else None,
                created_by=str(conv_row[3]),
                retention_days=int(conv_row[4]),
                created_at_utc=_as_utc(conv_row[5]) or datetime.now(UTC),
                updated_at_utc=_as_utc(conv_row[6]) or datetime.now(UTC),
                participants=participants,
            )

    def list_conversations_for_user(self, user_id: str) -> list[ConversationEntity]:
        """Lista conversaciones activas de un usuario."""
        def _op(conn: oracledb.Connection) -> list[ConversationEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT c.CONVERSATION_ID
                    FROM CHAT_CONVERSATIONS c
                    JOIN CONVERSATION_PARTICIPANTS cp ON cp.CONVERSATION_ID = c.CONVERSATION_ID
                    WHERE cp.USER_ID = :user_id AND cp.IS_ACTIVE = 1
                    ORDER BY c.UPDATED_AT_UTC DESC
                    """,
                    {"user_id": user_id},
                )
                conv_ids = [str(row[0]) for row in cur.fetchall()]
            return [self._fetch_conversation(conn, cid) for cid in conv_ids]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_CONVERSATIONS") from exc

    def get_conversation(self, conversation_id: str) -> ConversationEntity:
        """Obtiene conversacion por ID."""
        try:
            return self._pool.run_read_only(
                lambda conn: self._fetch_conversation(conn, conversation_id)
            )
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_CONVERSATIONS") from exc

    def get_conversation_participant(
        self, conversation_id: str, user_id: str
    ) -> ParticipantEntity:
        """Obtiene participante de conversacion."""
        def _op(conn: oracledb.Connection) -> ParticipantEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT CONVERSATION_ID, USER_ID, PARTICIPANT_ROLE,
                           SYS_EXTRACT_UTC(JOINED_AT_UTC), SYS_EXTRACT_UTC(LEFT_AT_UTC), IS_ACTIVE
                    FROM CONVERSATION_PARTICIPANTS
                    WHERE CONVERSATION_ID = :conversation_id AND USER_ID = :user_id
                    """,
                    {"conversation_id": conversation_id, "user_id": user_id},
                )
                row = cur.fetchone()
                if not row:
                    raise ResourceNotFoundError("Participant", f"{conversation_id}:{user_id}")
                return ParticipantEntity(
                    conversation_id=str(row[0]),
                    user_id=str(row[1]),
                    participant_role=str(row[2]),
                    joined_at_utc=_as_utc(row[3]) or datetime.now(UTC),
                    left_at_utc=_as_utc(row[4]),
                    is_active=bool(row[5]),
                )

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CONVERSATION_PARTICIPANTS") from exc

    @staticmethod
    def _row_to_message(row: tuple[Any, ...], idempotent_replay: bool = False) -> MessageEntity:
        """Convierte fila de CHAT_MESSAGES a MessageEntity."""
        return MessageEntity(
            message_id=str(row[0]),
            client_message_id=str(row[1]),
            conversation_id=str(row[2]),
            sender_id=str(row[3]),
            encrypted_payload=_read_clob(row[4]),
            encryption_key_version=str(row[5]),
            created_at_utc=_as_utc(row[6]) or datetime.now(UTC),
            server_received_at_utc=_as_utc(row[7]) or datetime.now(UTC),
            status=str(row[8]),
            correlation_id=str(row[9]),
            payload_size_bytes=int(row[10]),
            idempotent_replay=idempotent_replay,
        )

    def create_message_idempotent(
        self,
        *,
        message_id: str,
        client_message_id: str,
        conversation_id: str,
        sender_id: str,
        encrypted_payload: str,
        encryption_key_version: str,
        created_at_utc: datetime,
        correlation_id: str,
        payload_size_bytes: int,
    ) -> MessageEntity:
        """Inserta mensaje con idempotencia sobre (CONVERSATION_ID, SENDER_ID, CLIENT_MESSAGE_ID)."""
        def _fetch_by_idempotency(conn: oracledb.Connection) -> MessageEntity | None:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT MESSAGE_ID, CLIENT_MESSAGE_ID, CONVERSATION_ID, SENDER_ID,
                           ENCRYPTED_PAYLOAD, ENCRYPTION_KEY_VERSION, SYS_EXTRACT_UTC(CREATED_AT_UTC),
                           SYS_EXTRACT_UTC(SERVER_RECEIVED_AT_UTC), STATUS, CORRELATION_ID, PAYLOAD_SIZE_BYTES
                    FROM CHAT_MESSAGES
                    WHERE CONVERSATION_ID = :conversation_id
                      AND SENDER_ID = :sender_id
                      AND CLIENT_MESSAGE_ID = :client_message_id
                    """,
                    {
                        "conversation_id": conversation_id,
                        "sender_id": sender_id,
                        "client_message_id": client_message_id,
                    },
                )
                row = cur.fetchone()
                return self._row_to_message(row, idempotent_replay=True) if row else None

        def _op(conn: oracledb.Connection) -> MessageEntity:
            existing = _fetch_by_idempotency(conn)
            if existing is not None:
                return existing
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO CHAT_MESSAGES (
                        MESSAGE_ID, CLIENT_MESSAGE_ID, CONVERSATION_ID, SENDER_ID,
                        ENCRYPTED_PAYLOAD, ENCRYPTION_KEY_VERSION, CREATED_AT_UTC,
                        STATUS, CORRELATION_ID, PAYLOAD_SIZE_BYTES
                    ) VALUES (
                        :message_id, :client_message_id, :conversation_id, :sender_id,
                        :encrypted_payload, :encryption_key_version, :created_at_utc,
                        'SENT', :correlation_id, :payload_size_bytes
                    )
                    """,
                    {
                        "message_id": message_id,
                        "client_message_id": client_message_id,
                        "conversation_id": conversation_id,
                        "sender_id": sender_id,
                        "encrypted_payload": encrypted_payload,
                        "encryption_key_version": encryption_key_version,
                        "created_at_utc": created_at_utc,
                        "correlation_id": correlation_id,
                        "payload_size_bytes": payload_size_bytes,
                    },
                )
                cur.execute(
                    """
                    UPDATE CHAT_CONVERSATIONS
                    SET UPDATED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE CONVERSATION_ID = :conversation_id
                    """,
                    {"conversation_id": conversation_id},
                )
            return self._fetch_message(conn, message_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            err_obj = exc.args[0] if exc.args else None
            if getattr(err_obj, "code", 0) == 1:
                existing = self._pool.run_read_only(_fetch_by_idempotency)
                if existing is not None:
                    return existing
            raise _translate_oracle_error(exc, "CHAT_MESSAGES") from exc

    def _fetch_message(self, conn: oracledb.Connection, message_id: str) -> MessageEntity:
        """Consulta mensaje por MESSAGE_ID."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT MESSAGE_ID, CLIENT_MESSAGE_ID, CONVERSATION_ID, SENDER_ID,
                       ENCRYPTED_PAYLOAD, ENCRYPTION_KEY_VERSION, SYS_EXTRACT_UTC(CREATED_AT_UTC),
                       SYS_EXTRACT_UTC(SERVER_RECEIVED_AT_UTC), STATUS, CORRELATION_ID, PAYLOAD_SIZE_BYTES
                FROM CHAT_MESSAGES
                WHERE MESSAGE_ID = :message_id
                """,
                {"message_id": message_id},
            )
            row = cur.fetchone()
            if not row:
                raise ResourceNotFoundError("Message", message_id)
            return self._row_to_message(row)

    def get_message(self, message_id: str) -> MessageEntity:
        """Obtiene mensaje por ID."""
        try:
            return self._pool.run_read_only(lambda conn: self._fetch_message(conn, message_id))
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_MESSAGES") from exc

    def update_message_delivery_status(
        self,
        *,
        message_id: str,
        recipient_user_id: str,
        status: str,
    ) -> MessageDeliveryStatusEntity:
        """Actualiza o inserta estado de entrega por destinatario usando MERGE."""
        if status not in {
            MessageStatus.SENT.value,
            MessageStatus.DELIVERED.value,
            MessageStatus.READ.value,
        }:
            raise DomainConstraintError("Estado de entrega invalido.", "status")

        def _op(conn: oracledb.Connection) -> MessageDeliveryStatusEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    MERGE INTO MESSAGE_DELIVERY_STATUS tgt
                    USING (SELECT :message_id AS MESSAGE_ID, :recipient_id AS RECIPIENT_USER_ID FROM DUAL) src
                    ON (tgt.MESSAGE_ID = src.MESSAGE_ID AND tgt.RECIPIENT_USER_ID = src.RECIPIENT_USER_ID)
                    WHEN MATCHED THEN
                        UPDATE SET
                            STATUS = :status,
                            DELIVERED_AT_UTC = CASE
                                WHEN tgt.DELIVERED_AT_UTC IS NULL AND :status IN ('DELIVERED', 'READ')
                                THEN (SYSTIMESTAMP AT TIME ZONE '+00:00')
                                ELSE tgt.DELIVERED_AT_UTC
                            END,
                            READ_AT_UTC = CASE
                                WHEN :status = 'READ'
                                THEN (SYSTIMESTAMP AT TIME ZONE '+00:00')
                                ELSE tgt.READ_AT_UTC
                            END,
                            UPDATED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHEN NOT MATCHED THEN
                        INSERT (MESSAGE_ID, RECIPIENT_USER_ID, STATUS, DELIVERED_AT_UTC, READ_AT_UTC)
                        VALUES (
                            :message_id,
                            :recipient_id,
                            :status,
                            CASE WHEN :status IN ('DELIVERED', 'READ') THEN (SYSTIMESTAMP AT TIME ZONE '+00:00') ELSE NULL END,
                            CASE WHEN :status = 'READ' THEN (SYSTIMESTAMP AT TIME ZONE '+00:00') ELSE NULL END
                        )
                    """,
                    {
                        "message_id": message_id,
                        "recipient_id": recipient_user_id,
                        "status": status,
                    },
                )
                cur.execute(
                    """
                    UPDATE CHAT_MESSAGES
                    SET STATUS = :status
                    WHERE MESSAGE_ID = :message_id
                    """,
                    {"status": status, "message_id": message_id},
                )
                cur.execute(
                    """
                    SELECT MESSAGE_ID, RECIPIENT_USER_ID, STATUS,
                           SYS_EXTRACT_UTC(DELIVERED_AT_UTC), SYS_EXTRACT_UTC(READ_AT_UTC), SYS_EXTRACT_UTC(UPDATED_AT_UTC)
                    FROM MESSAGE_DELIVERY_STATUS
                    WHERE MESSAGE_ID = :message_id AND RECIPIENT_USER_ID = :recipient_id
                    """,
                    {"message_id": message_id, "recipient_id": recipient_user_id},
                )
                row = cur.fetchone()
                return MessageDeliveryStatusEntity(
                    message_id=str(row[0]),
                    recipient_user_id=str(row[1]),
                    status=str(row[2]),
                    delivered_at_utc=_as_utc(row[3]),
                    read_at_utc=_as_utc(row[4]),
                    updated_at_utc=_as_utc(row[5]) or datetime.now(UTC),
                )

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "MESSAGE_DELIVERY_STATUS") from exc

    def list_conversation_history(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[MessageEntity]:
        """Lista mensajes cifrados de una conversacion."""
        def _op(conn: oracledb.Connection) -> list[MessageEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT MESSAGE_ID, CLIENT_MESSAGE_ID, CONVERSATION_ID, SENDER_ID,
                           ENCRYPTED_PAYLOAD, ENCRYPTION_KEY_VERSION, SYS_EXTRACT_UTC(CREATED_AT_UTC),
                           SYS_EXTRACT_UTC(SERVER_RECEIVED_AT_UTC), STATUS, CORRELATION_ID, PAYLOAD_SIZE_BYTES
                    FROM CHAT_MESSAGES
                    WHERE CONVERSATION_ID = :conversation_id
                    ORDER BY SERVER_RECEIVED_AT_UTC ASC, CREATED_AT_UTC ASC
                    OFFSET :offset_rows ROWS FETCH NEXT :limit_rows ROWS ONLY
                    """,
                    {
                        "conversation_id": conversation_id,
                        "offset_rows": offset,
                        "limit_rows": limit,
                    },
                )
                return [self._row_to_message(row) for row in cur.fetchall()]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_MESSAGES") from exc

    def append_audit_event(self, event_data: dict[str, Any]) -> AuditEventEntity:
        """Inserta un evento en AUDIT_EVENTS (append-only)."""
        result = str(event_data["result"])
        if result not in {item.value for item in AuditResult}:
            raise DomainConstraintError("Resultado de auditoria invalido.", "result")
        raw_ts = event_data["timestamp_utc"]
        ts = (
            raw_ts
            if isinstance(raw_ts, datetime)
            else datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
        )
        metadata_json = event_data.get("metadata_json") or json.dumps(
            event_data.get("metadata", {}),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )

        def _op(conn: oracledb.Connection) -> AuditEventEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO AUDIT_EVENTS (
                        EVENT_ID, TIMESTAMP_UTC, SERVICE_NAME, SERVICE_INSTANCE_ID,
                        ACTOR_ID, ACTOR_TYPE, ACTION, RESOURCE_TYPE, RESOURCE_ID,
                        SOURCE_IP, RESULT, CORRELATION_ID, PREVIOUS_HASH, EVENT_HASH,
                        METADATA_JSON
                    ) VALUES (
                        :event_id, :timestamp_utc, :service_name, :service_instance_id,
                        :actor_id, :actor_type, :action, :resource_type, :resource_id,
                        :source_ip, :result, :correlation_id, :previous_hash, :event_hash,
                        :metadata_json
                    )
                    """,
                    {
                        "event_id": str(event_data["event_id"]),
                        "timestamp_utc": ts,
                        "service_name": str(event_data["service_name"]),
                        "service_instance_id": str(event_data["service_instance_id"]),
                        "actor_id": str(event_data["actor_id"]),
                        "actor_type": str(event_data["actor_type"]),
                        "action": str(event_data["action"]),
                        "resource_type": str(event_data["resource_type"]),
                        "resource_id": str(event_data["resource_id"]),
                        "source_ip": str(event_data["source_ip"]),
                        "result": result,
                        "correlation_id": str(event_data["correlation_id"]),
                        "previous_hash": str(event_data["previous_hash"]),
                        "event_hash": str(event_data["event_hash"]),
                        "metadata_json": str(metadata_json)[:2000],
                    },
                )
                cur.execute(
                    """
                    SELECT SEQUENCE_NO, EVENT_ID, SYS_EXTRACT_UTC(TIMESTAMP_UTC), SERVICE_NAME,
                           SERVICE_INSTANCE_ID, ACTOR_ID, ACTOR_TYPE, ACTION,
                           RESOURCE_TYPE, RESOURCE_ID, SOURCE_IP, RESULT,
                           CORRELATION_ID, PREVIOUS_HASH, EVENT_HASH, METADATA_JSON
                    FROM AUDIT_EVENTS
                    WHERE EVENT_ID = :event_id
                    """,
                    {"event_id": str(event_data["event_id"])},
                )
                row = cur.fetchone()
                return self._row_to_audit_event(row)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUDIT_EVENTS") from exc

    @staticmethod
    def _row_to_audit_event(row: tuple[Any, ...]) -> AuditEventEntity:
        """Convierte fila de AUDIT_EVENTS a AuditEventEntity."""
        return AuditEventEntity(
            sequence_no=int(row[0]),
            event_id=str(row[1]),
            timestamp_utc=_as_utc(row[2]) or datetime.now(UTC),
            service_name=str(row[3]),
            service_instance_id=str(row[4]),
            actor_id=str(row[5]),
            actor_type=str(row[6]),
            action=str(row[7]),
            resource_type=str(row[8]),
            resource_id=str(row[9]),
            source_ip=str(row[10]),
            result=str(row[11]),
            correlation_id=str(row[12]),
            previous_hash=str(row[13]),
            event_hash=str(row[14]),
            metadata_json=str(row[15]),
        )

    def list_audit_events(
        self,
        *,
        service_name: str | None = None,
        actor_id: str | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        result: str | None = None,
        correlation_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AuditEventEntity]:
        """Consulta eventos de auditoria con filtros parametrizados."""
        def _op(conn: oracledb.Connection) -> list[AuditEventEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT SEQUENCE_NO, EVENT_ID, SYS_EXTRACT_UTC(TIMESTAMP_UTC), SERVICE_NAME,
                           SERVICE_INSTANCE_ID, ACTOR_ID, ACTOR_TYPE, ACTION,
                           RESOURCE_TYPE, RESOURCE_ID, SOURCE_IP, RESULT,
                           CORRELATION_ID, PREVIOUS_HASH, EVENT_HASH, METADATA_JSON
                    FROM AUDIT_EVENTS
                    WHERE (:service_name IS NULL OR SERVICE_NAME = :service_name)
                      AND (:actor_id IS NULL OR ACTOR_ID = :actor_id)
                      AND (:action IS NULL OR ACTION = :action)
                      AND (:resource_type IS NULL OR RESOURCE_TYPE = :resource_type)
                      AND (:result IS NULL OR RESULT = :result)
                      AND (:correlation_id IS NULL OR CORRELATION_ID = :correlation_id)
                    ORDER BY SEQUENCE_NO ASC
                    OFFSET :offset_rows ROWS FETCH NEXT :limit_rows ROWS ONLY
                    """,
                    {
                        "service_name": service_name,
                        "actor_id": actor_id,
                        "action": action,
                        "resource_type": resource_type,
                        "result": result,
                        "correlation_id": correlation_id,
                        "offset_rows": offset,
                        "limit_rows": limit,
                    },
                )
                return [self._row_to_audit_event(row) for row in cur.fetchall()]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUDIT_EVENTS") from exc

    def get_latest_audit_hash(self) -> str:
        """Retorna el ultimo EVENT_HASH de AUDIT_EVENTS o 64 ceros."""
        def _op(conn: oracledb.Connection) -> str:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT EVENT_HASH
                    FROM AUDIT_EVENTS
                    ORDER BY SEQUENCE_NO DESC
                    FETCH FIRST 1 ROWS ONLY
                    """
                )
                row = cur.fetchone()
                return str(row[0]) if row else ("0" * 64)

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "AUDIT_EVENTS") from exc

    def list_encryption_keys(self) -> list[EncryptionKeyMetadataEntity]:
        """Lista metadatos de versiones de claves de cifrado."""
        def _op(conn: oracledb.Connection) -> list[EncryptionKeyMetadataEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT KEY_VERSION, KEY_PURPOSE, ALGORITHM, KDF_ALGORITHM,
                           STATUS, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(ROTATED_AT_UTC), SYS_EXTRACT_UTC(RETIRED_AT_UTC)
                    FROM ENCRYPTION_KEY_METADATA
                    ORDER BY CREATED_AT_UTC ASC, KEY_VERSION ASC, KEY_PURPOSE ASC
                    """
                )
                return [
                    EncryptionKeyMetadataEntity(
                        key_version=str(r[0]),
                        key_purpose=str(r[1]),
                        algorithm=str(r[2]),
                        kdf_algorithm=str(r[3]),
                        status=str(r[4]),
                        created_at_utc=_as_utc(r[5]) or datetime.now(UTC),
                        rotated_at_utc=_as_utc(r[6]),
                        retired_at_utc=_as_utc(r[7]),
                    )
                    for r in cur.fetchall()
                ]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "ENCRYPTION_KEY_METADATA") from exc

    def rotate_encryption_keys(
        self, new_key_version: str, purposes: list[str]
    ) -> list[EncryptionKeyMetadataEntity]:
        """Rota versiones de claves activas a DECRYPT_ONLY e inserta la nueva version ACTIVE."""
        valid_purposes = {item.value for item in KeyPurpose}
        for purpose in purposes:
            if purpose not in valid_purposes:
                raise DomainConstraintError(f"Proposito invalido: {purpose}", "purposes")

        def _op(conn: oracledb.Connection) -> list[EncryptionKeyMetadataEntity]:
            with conn.cursor() as cur:
                for purpose in purposes:
                    cur.execute(
                        """
                        UPDATE ENCRYPTION_KEY_METADATA
                        SET STATUS = :decrypt_only,
                            ROTATED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                        WHERE KEY_PURPOSE = :purpose AND STATUS = :active
                        """,
                        {
                            "decrypt_only": KeyStatus.DECRYPT_ONLY.value,
                            "purpose": purpose,
                            "active": KeyStatus.ACTIVE.value,
                        },
                    )
                    cur.execute(
                        """
                        INSERT INTO ENCRYPTION_KEY_METADATA (
                            KEY_VERSION, KEY_PURPOSE, ALGORITHM, KDF_ALGORITHM, STATUS
                        ) VALUES (
                            :key_version, :purpose, 'AES-256-GCM', 'HKDF-SHA-256', :active
                        )
                        """,
                        {
                            "key_version": new_key_version,
                            "purpose": purpose,
                            "active": KeyStatus.ACTIVE.value,
                        },
                    )
                cur.execute(
                    """
                    SELECT KEY_VERSION, KEY_PURPOSE, ALGORITHM, KDF_ALGORITHM,
                           STATUS, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(ROTATED_AT_UTC), SYS_EXTRACT_UTC(RETIRED_AT_UTC)
                    FROM ENCRYPTION_KEY_METADATA
                    WHERE KEY_VERSION = :key_version
                    ORDER BY KEY_PURPOSE ASC
                    """,
                    {"key_version": new_key_version},
                )
                return [
                    EncryptionKeyMetadataEntity(
                        key_version=str(r[0]),
                        key_purpose=str(r[1]),
                        algorithm=str(r[2]),
                        kdf_algorithm=str(r[3]),
                        status=str(r[4]),
                        created_at_utc=_as_utc(r[5]) or datetime.now(UTC),
                        rotated_at_utc=_as_utc(r[6]),
                        retired_at_utc=_as_utc(r[7]),
                    )
                    for r in cur.fetchall()
                ]

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "ENCRYPTION_KEY_METADATA") from exc

    @staticmethod
    def _row_to_file(row: tuple[Any, ...], idempotent_replay: bool = False) -> ChatFileEntity:
        """Convierte fila de CHAT_FILES a ChatFileEntity."""
        return ChatFileEntity(
            file_id=str(row[0]),
            client_file_id=str(row[1]),
            conversation_id=str(row[2]),
            sender_id=str(row[3]),
            message_id=str(row[4]) if row[4] is not None else None,
            original_filename=str(row[5]),
            content_type=str(row[6]),
            size_bytes=int(row[7]),
            encrypted_size_bytes=int(row[8]),
            sha256_plaintext=str(row[9]),
            storage_key=str(row[10]),
            wrapped_dek_ciphertext=_read_clob(row[11]),
            wrapped_dek_nonce=str(row[12]),
            file_nonce=str(row[13]),
            encryption_key_version=str(row[14]),
            status=str(row[15]),
            is_deleted=bool(row[16]),
            correlation_id=str(row[17]),
            created_at_utc=_as_utc(row[18]) or datetime.now(UTC),
            deleted_at_utc=_as_utc(row[19]),
            idempotent_replay=idempotent_replay,
        )

    def _fetch_file_by_idempotency(
        self,
        conn: oracledb.Connection,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
        idempotent_replay: bool,
    ) -> ChatFileEntity | None:
        """Consulta un archivo por clave logica de idempotencia."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT FILE_ID, CLIENT_FILE_ID, CONVERSATION_ID, SENDER_ID, MESSAGE_ID,
                       ORIGINAL_FILENAME, CONTENT_TYPE, SIZE_BYTES, ENCRYPTED_SIZE_BYTES,
                       SHA256_PLAINTEXT, STORAGE_KEY, WRAPPED_DEK_CIPHERTEXT,
                       WRAPPED_DEK_NONCE, FILE_NONCE, ENCRYPTION_KEY_VERSION,
                       STATUS, IS_DELETED, CORRELATION_ID, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(DELETED_AT_UTC)
                FROM CHAT_FILES
                WHERE CONVERSATION_ID = :conversation_id
                  AND SENDER_ID = :sender_id
                  AND CLIENT_FILE_ID = :client_file_id
                """,
                {
                    "conversation_id": conversation_id,
                    "sender_id": sender_id,
                    "client_file_id": client_file_id,
                },
            )
            row = cur.fetchone()
            return self._row_to_file(row, idempotent_replay=idempotent_replay) if row else None

    def _fetch_file(self, conn: oracledb.Connection, file_id: str) -> ChatFileEntity:
        """Consulta archivo activo por FILE_ID."""
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT FILE_ID, CLIENT_FILE_ID, CONVERSATION_ID, SENDER_ID, MESSAGE_ID,
                       ORIGINAL_FILENAME, CONTENT_TYPE, SIZE_BYTES, ENCRYPTED_SIZE_BYTES,
                       SHA256_PLAINTEXT, STORAGE_KEY, WRAPPED_DEK_CIPHERTEXT,
                       WRAPPED_DEK_NONCE, FILE_NONCE, ENCRYPTION_KEY_VERSION,
                       STATUS, IS_DELETED, CORRELATION_ID, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(DELETED_AT_UTC)
                FROM CHAT_FILES
                WHERE FILE_ID = :file_id AND IS_DELETED = 0
                """,
                {"file_id": file_id},
            )
            row = cur.fetchone()
            if not row:
                raise ResourceNotFoundError("File", file_id)
            return self._row_to_file(row)

    def create_file_idempotent(
        self,
        *,
        file_id: str,
        client_file_id: str,
        conversation_id: str,
        sender_id: str,
        message_id: str | None,
        original_filename: str,
        content_type: str,
        size_bytes: int,
        encrypted_size_bytes: int,
        sha256_plaintext: str,
        storage_key: str,
        wrapped_dek_ciphertext: str,
        wrapped_dek_nonce: str,
        file_nonce: str,
        encryption_key_version: str,
        correlation_id: str,
    ) -> ChatFileEntity:
        """Inserta metadatos en CHAT_FILES garantizando idempotencia."""
        def _op(conn: oracledb.Connection) -> ChatFileEntity:
            existing = self._fetch_file_by_idempotency(
                conn,
                conversation_id=conversation_id,
                sender_id=sender_id,
                client_file_id=client_file_id,
                idempotent_replay=True,
            )
            if existing is not None:
                return existing
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO CHAT_FILES (
                        FILE_ID, CLIENT_FILE_ID, CONVERSATION_ID, SENDER_ID, MESSAGE_ID,
                        ORIGINAL_FILENAME, CONTENT_TYPE, SIZE_BYTES, ENCRYPTED_SIZE_BYTES,
                        SHA256_PLAINTEXT, STORAGE_KEY, WRAPPED_DEK_CIPHERTEXT,
                        WRAPPED_DEK_NONCE, FILE_NONCE, ENCRYPTION_KEY_VERSION,
                        STATUS, IS_DELETED, CORRELATION_ID
                    ) VALUES (
                        :file_id, :client_file_id, :conversation_id, :sender_id, :message_id,
                        :original_filename, :content_type, :size_bytes, :encrypted_size_bytes,
                        :sha256_plaintext, :storage_key, :wrapped_dek_ciphertext,
                        :wrapped_dek_nonce, :file_nonce, :encryption_key_version,
                        :status, 0, :correlation_id
                    )
                    """,
                    {
                        "file_id": file_id,
                        "client_file_id": client_file_id,
                        "conversation_id": conversation_id,
                        "sender_id": sender_id,
                        "message_id": message_id,
                        "original_filename": original_filename,
                        "content_type": content_type,
                        "size_bytes": size_bytes,
                        "encrypted_size_bytes": encrypted_size_bytes,
                        "sha256_plaintext": sha256_plaintext,
                        "storage_key": storage_key,
                        "wrapped_dek_ciphertext": wrapped_dek_ciphertext,
                        "wrapped_dek_nonce": wrapped_dek_nonce,
                        "file_nonce": file_nonce,
                        "encryption_key_version": encryption_key_version,
                        "status": FileStatus.AVAILABLE.value,
                        "correlation_id": correlation_id,
                    },
                )
                cur.execute(
                    """
                    UPDATE CHAT_CONVERSATIONS
                    SET UPDATED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE CONVERSATION_ID = :conversation_id
                    """,
                    {"conversation_id": conversation_id},
                )
            return self._fetch_file(conn, file_id)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            err_obj = exc.args[0] if exc.args else None
            if getattr(err_obj, "code", 0) == 1:
                existing = self._pool.run_read_only(
                    lambda conn: self._fetch_file_by_idempotency(
                        conn,
                        conversation_id=conversation_id,
                        sender_id=sender_id,
                        client_file_id=client_file_id,
                        idempotent_replay=True,
                    )
                )
                if existing is not None:
                    return existing
            raise _translate_oracle_error(exc, "CHAT_FILES") from exc

    def get_file(self, file_id: str) -> ChatFileEntity:
        """Obtiene archivo activo por FILE_ID."""
        try:
            return self._pool.run_read_only(lambda conn: self._fetch_file(conn, file_id))
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_FILES") from exc

    def get_file_by_idempotency(
        self,
        *,
        conversation_id: str,
        sender_id: str,
        client_file_id: str,
    ) -> ChatFileEntity | None:
        """Consulta archivo por clave logica de idempotencia."""
        try:
            return self._pool.run_read_only(
                lambda conn: self._fetch_file_by_idempotency(
                    conn,
                    conversation_id=conversation_id,
                    sender_id=sender_id,
                    client_file_id=client_file_id,
                    idempotent_replay=False,
                )
            )
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_FILES") from exc

    def list_conversation_files(
        self, conversation_id: str, limit: int, offset: int
    ) -> list[ChatFileEntity]:
        """Lista archivos activos de una conversacion."""
        def _op(conn: oracledb.Connection) -> list[ChatFileEntity]:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT FILE_ID, CLIENT_FILE_ID, CONVERSATION_ID, SENDER_ID, MESSAGE_ID,
                           ORIGINAL_FILENAME, CONTENT_TYPE, SIZE_BYTES, ENCRYPTED_SIZE_BYTES,
                           SHA256_PLAINTEXT, STORAGE_KEY, WRAPPED_DEK_CIPHERTEXT,
                           WRAPPED_DEK_NONCE, FILE_NONCE, ENCRYPTION_KEY_VERSION,
                           STATUS, IS_DELETED, CORRELATION_ID, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(DELETED_AT_UTC)
                    FROM CHAT_FILES
                    WHERE CONVERSATION_ID = :conversation_id AND IS_DELETED = 0
                    ORDER BY CREATED_AT_UTC DESC
                    OFFSET :offset_rows ROWS FETCH NEXT :limit_rows ROWS ONLY
                    """,
                    {
                        "conversation_id": conversation_id,
                        "offset_rows": offset,
                        "limit_rows": limit,
                    },
                )
                return [self._row_to_file(row) for row in cur.fetchall()]

        try:
            return self._pool.run_read_only(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_FILES") from exc

    def soft_delete_file(self, file_id: str) -> ChatFileEntity:
        """Marca un archivo como eliminado logicamente en CHAT_FILES."""
        def _op(conn: oracledb.Connection) -> ChatFileEntity:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE CHAT_FILES
                    SET IS_DELETED = 1,
                        STATUS = :deleted_status,
                        DELETED_AT_UTC = (SYSTIMESTAMP AT TIME ZONE '+00:00')
                    WHERE FILE_ID = :file_id AND IS_DELETED = 0
                    """,
                    {"deleted_status": FileStatus.DELETED.value, "file_id": file_id},
                )
                if cur.rowcount == 0:
                    raise ResourceNotFoundError("File", file_id)
                cur.execute(
                    """
                    SELECT FILE_ID, CLIENT_FILE_ID, CONVERSATION_ID, SENDER_ID, MESSAGE_ID,
                           ORIGINAL_FILENAME, CONTENT_TYPE, SIZE_BYTES, ENCRYPTED_SIZE_BYTES,
                           SHA256_PLAINTEXT, STORAGE_KEY, WRAPPED_DEK_CIPHERTEXT,
                           WRAPPED_DEK_NONCE, FILE_NONCE, ENCRYPTION_KEY_VERSION,
                           STATUS, IS_DELETED, CORRELATION_ID, SYS_EXTRACT_UTC(CREATED_AT_UTC), SYS_EXTRACT_UTC(DELETED_AT_UTC)
                    FROM CHAT_FILES
                    WHERE FILE_ID = :file_id
                    """,
                    {"file_id": file_id},
                )
                row = cur.fetchone()
                if not row:
                    raise ResourceNotFoundError("File", file_id)
                return self._row_to_file(row)

        try:
            return self._pool.run_in_transaction(_op)
        except oracledb.Error as exc:
            raise _translate_oracle_error(exc, "CHAT_FILES") from exc
