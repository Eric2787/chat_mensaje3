"""Pruebas de politica cero-contenedores para chat_distribuido_p1."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

REPO_ROOT: Path = Path(__file__).resolve().parent.parent


def _load_verifier_module() -> ModuleType:
    """Carga dinamicamente el modulo scripts/verify_no_containers.py."""
    script_path = REPO_ROOT / "scripts" / "verify_no_containers.py"
    assert script_path.is_file(), f"Falta el script obligatorio: {script_path}"
    spec = importlib.util.spec_from_file_location("verify_no_containers", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_repository_contains_no_containers() -> None:
    """Verifica que no existan archivos, directorios ni instrucciones de contenedores."""
    verifier = _load_verifier_module()
    violations = verifier.scan_repository(REPO_ROOT)
    assert violations == [], f"Violaciones detectadas de politica sin contenedores: {violations}"


def test_verifier_detects_forbidden_artifacts(tmp_path: Path) -> None:
    """Comprueba que el verificador detecta archivos y comandos de contenedores en un repo temporal."""
    verifier = _load_verifier_module()
    bad_file = tmp_path / ("Docker" + "file")
    bad_file.write_text("FROM python:3.14-slim\n", encoding="utf-8")

    violations = verifier.scan_repository(tmp_path)
    assert len(violations) >= 1
