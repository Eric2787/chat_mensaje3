"""Almacenamiento seguro de tokens de sesion (keyring con respaldo en memoria)."""

from __future__ import annotations

import threading

try:
    import keyring
    from keyring.errors import KeyringError
except ImportError:  # pragma: no cover
    keyring = None  # type: ignore[assignment]

    class KeyringError(Exception):
        """Error placeholder cuando keyring no esta instalado."""


class SecureTokenStore:
    """Guarda access_token y refresh_token sin almacenar nunca contraseñas."""

    _ACCESS_KEY = "access_token"
    _REFRESH_KEY = "refresh_token"
    _USER_KEY = "session_user"

    def __init__(self, service_name: str, *, prefer_keyring: bool = True) -> None:
        """Inicializa el almacen usando keyring del sistema o memoria aislada."""
        self._service_name = service_name
        self._lock = threading.Lock()
        self._memory_vault: dict[str, str] = {}
        self._use_keyring = prefer_keyring and self._probe_keyring()

    @property
    def backend_name(self) -> str:
        """Indica el backend activo ('keyring' o 'memory')."""
        return "keyring" if self._use_keyring else "memory"

    def _probe_keyring(self) -> bool:
        """Verifica si existe un backend keyring operativo sin fallos en entornos headless."""
        if keyring is None:
            return False
        try:
            backend = keyring.get_keyring()
            backend_cls = type(backend).__name__.lower()
            if "fail" in backend_cls or "null" in backend_cls:
                return False
            return True
        except Exception:
            return False

    def save_tokens(
        self,
        *,
        username: str,
        access_token: str,
        refresh_token: str,
    ) -> None:
        """Almacena tokens de sesion de forma segura; nunca acepta contraseñas."""
        with self._lock:
            self._memory_vault[self._ACCESS_KEY] = access_token
            self._memory_vault[self._REFRESH_KEY] = refresh_token
            self._memory_vault[self._USER_KEY] = username
            if self._use_keyring and keyring is not None:
                try:
                    keyring.set_password(
                        self._service_name,
                        f"{username}:{self._ACCESS_KEY}",
                        access_token,
                    )
                    keyring.set_password(
                        self._service_name,
                        f"{username}:{self._REFRESH_KEY}",
                        refresh_token,
                    )
                except KeyringError:
                    self._use_keyring = False

    def get_access_token(self) -> str | None:
        """Recupera el access_token vigente."""
        with self._lock:
            token = self._memory_vault.get(self._ACCESS_KEY)
            if token:
                return token
            username = self._memory_vault.get(self._USER_KEY)
            if self._use_keyring and keyring is not None and username:
                try:
                    return keyring.get_password(
                        self._service_name,
                        f"{username}:{self._ACCESS_KEY}",
                    )
                except KeyringError:
                    self._use_keyring = False
            return None

    def get_refresh_token(self) -> str | None:
        """Recupera el refresh_token vigente."""
        with self._lock:
            token = self._memory_vault.get(self._REFRESH_KEY)
            if token:
                return token
            username = self._memory_vault.get(self._USER_KEY)
            if self._use_keyring and keyring is not None and username:
                try:
                    return keyring.get_password(
                        self._service_name,
                        f"{username}:{self._REFRESH_KEY}",
                    )
                except KeyringError:
                    self._use_keyring = False
            return None

    def clear(self) -> None:
        """Elimina tokens tanto de memoria como de keyring al cerrar sesion."""
        with self._lock:
            username = self._memory_vault.get(self._USER_KEY)
            self._memory_vault.clear()
            if self._use_keyring and keyring is not None and username:
                for key_suffix in (self._ACCESS_KEY, self._REFRESH_KEY):
                    try:
                        keyring.delete_password(
                            self._service_name,
                            f"{username}:{key_suffix}",
                        )
                    except KeyringError:
                        continue

    def has_session(self) -> bool:
        """Indica si existe un access_token cargado."""
        return bool(self.get_access_token())
