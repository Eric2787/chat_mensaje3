"""Sonda ligera de conectividad de infraestructura."""

from __future__ import annotations

from typing import Protocol


class BackendHealthProbe(Protocol):
    """Contrato para verificar disponibilidad del backend de datos."""

    def health_check(self) -> bool:
        """Retorna True si el backend responde correctamente."""
        raise NotImplementedError("health_check debe ser implementado.")
