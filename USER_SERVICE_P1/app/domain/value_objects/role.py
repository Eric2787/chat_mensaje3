"""Roles oficiales para autorizacion RBAC y anti-IDOR."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """Roles RBAC reconocidos en JWT emitidos por AUTHENTICATION_SERVICE_P1."""

    USER = "USER"
    MODERATOR = "MODERATOR"
    AUDITOR = "AUDITOR"
    ADMIN = "ADMIN"
