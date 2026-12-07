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
    """Almacena identidad de sesion activa sin persistir nunca contraseñas."""

    _ACCESS_KEY = "access_token"
    _REFRESH_KEY = "refresh_token"
    _USER_KEY = "session_user"
    _USER_ID_KEY = "session_user_id"
    _ROLE_KEY = "session_role"
    _SESSION_ID_KEY = "session_id"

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

    def save_session(
        self,
        *,
        user_id: str,
        username: str,
        role: str = "USER",
        session_id: str = "direct-session",
    ) -> None:
        """Guarda metadatos de sesion sin tokens para propagar cabeceras X-Actor-*."""
        with self._lock:
            self._memory_vault[self._USER_ID_KEY] = user_id.strip()
            self._memory_vault[self._USER_KEY] = username.strip()
            self._memory_vault[self._ROLE_KEY] = (role or "USER").strip().upper() or "USER"
            self._memory_vault[self._SESSION_ID_KEY] = (
                (session_id or "direct-session").strip() or "direct-session"
            )

    def get_actor_headers(self) -> dict[str, str]:
        """Devuelve cabeceras X-Actor-* de la sesion activa para enviar al Gateway."""
        with self._lock:
            user_id = self._memory_vault.get(self._USER_ID_KEY) or self._memory_vault.get(
                self._USER_KEY
            )
            if not user_id:
                return {}
            return {
                "X-Actor-ID": user_id,
                "X-Actor-Role": self._memory_vault.get(self._ROLE_KEY, "USER"),
                "X-Session-ID": self._memory_vault.get(self._SESSION_ID_KEY, "direct-session"),
            }

    def has_session(self) -> bool:
        """Indica si existe una sesion activa cargada."""
        with self._lock:
            has_actor = bool(
                self._memory_vault.get(self._USER_ID_KEY) or self._memory_vault.get(self._USER_KEY)
            )
        return has_actor or bool(self.get_access_token())
