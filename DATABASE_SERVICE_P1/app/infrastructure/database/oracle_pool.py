"""Pool de conexiones Oracle Database 19c en modo Thin usando python-oracledb."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import contextmanager
from typing import Any, TypeVar

import oracledb

from app.domain.exceptions.db_exceptions import StorageBackendError

T = TypeVar("T")


class OraclePoolManager:
    """Administra el pool Thin de oracledb con timeouts y transacciones explicitas."""

    def __init__(
        self,
        *,
        user: str,
        password: str,
        dsn: str,
        pool_min: int,
        pool_max: int,
        pool_increment: int,
        pool_timeout: int,
        call_timeout_ms: int,
    ) -> None:
        """Inicializa el pool de conexiones Oracle en modo Thin."""
        self._call_timeout_ms = call_timeout_ms
        self._pool: oracledb.ConnectionPool = oracledb.create_pool(
            user=user,
            password=password,
            dsn=dsn,
            min=pool_min,
            max=pool_max,
            increment=pool_increment,
            timeout=pool_timeout,
            ping_interval=15,
        )

    @contextmanager
    def acquire_connection(self) -> Any:
        """Adquiere una conexion del pool aplicando call_timeout y rollback en error."""
        conn: oracledb.Connection | None = None
        try:
            conn = self._pool.acquire()
            conn.call_timeout = self._call_timeout_ms
            yield conn
        except oracledb.Error as exc:
            if conn is not None:
                try:
                    conn.rollback()
                except oracledb.Error as rollback_exc:
                    raise StorageBackendError(
                        f"Error Oracle y fallo en rollback: {rollback_exc}"
                    ) from exc
            raise
        finally:
            if conn is not None:
                self._pool.release(conn)

    def run_in_transaction(self, fn: Callable[[oracledb.Connection], T]) -> T:
        """Ejecuta una unidad de trabajo con commit explicito o rollback seguro."""
        with self.acquire_connection() as conn:
            try:
                result = fn(conn)
                conn.commit()
                return result
            except Exception:
                conn.rollback()
                raise

    def run_read_only(self, fn: Callable[[oracledb.Connection], T]) -> T:
        """Ejecuta consultas de solo lectura usando bind variables."""
        with self.acquire_connection() as conn:
            return fn(conn)

    def health_check(self) -> bool:
        """Ejecuta SELECT 1 FROM DUAL para validar conectividad del pool."""
        try:
            with self.acquire_connection() as conn, conn.cursor() as cursor:
                cursor.execute("SELECT 1 FROM DUAL")
                row = cursor.fetchone()
                return bool(row and row[0] == 1)
        except oracledb.Error:
            return False

    def close(self) -> None:
        """Cierra ordenadamente el pool de conexiones."""
        self._pool.close(force=False)
