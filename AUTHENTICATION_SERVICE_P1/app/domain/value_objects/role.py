"""Roles oficiales soportados por el sistema distribuido."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """Roles RBAC alineados con AUTH_ROLES en Oracle 19c."""

    USER = "USER"
    MODERATOR = "MODERATOR"
    AUDITOR = "AUDITOR"
    ADMIN = "ADMIN"
