"""Pruebas de linea base de seguridad y estructura minima del repositorio."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parent.parent

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
    }
)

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

ALL_SERVICES: tuple[str, ...] = (*HTTP_SERVICES, "GUI_CLIENT_P1")

FORBIDDEN_TEXT_TOKENS: tuple[str, ...] = (
    "TO" + "DO",
    "FIX" + "ME",
    "ENCRIP" + "TYON",
    "192.168." + "10.",
)


def _iter_python_files() -> list[Path]:
    """Devuelve todos los archivos .py del repositorio excluyendo entornos virtuales y cache."""
    files: list[Path] = []
    for path in sorted(REPO_ROOT.rglob("*.py")):
        rel_parts = path.relative_to(REPO_ROOT).parts
        if any(part in IGNORED_DIRS for part in rel_parts):
            continue
        files.append(path)
    return files


def _check_ast_violations(path: Path, source: str) -> list[str]:
    """Inspecciona el AST de un archivo Python para prohibir primitivas inseguras o bare pass."""
    violations: list[str] = []
    rel = path.relative_to(REPO_ROOT).as_posix()
    tree = ast.parse(source, filename=rel)

    for node in ast.walk(tree):
        if isinstance(node, ast.Pass):
            violations.append(f"{rel}:{node.lineno}: sentencia 'pass' prohibida")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in {"pickle", "_pickle", "cPickle"}:
                    violations.append(f"{rel}:{node.lineno}: importacion prohibida '{alias.name}'")
        elif isinstance(node, ast.ImportFrom):
            if node.module in {"pickle", "_pickle", "cPickle"}:
                violations.append(f"{rel}:{node.lineno}: importacion prohibida '{node.module}'")
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
                violations.append(f"{rel}:{node.lineno}: llamada prohibida '{node.func.id}()'")
            for kw in node.keywords:
                if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                    violations.append(f"{rel}:{node.lineno}: uso prohibido de shell=True")
                if kw.arg == "verify" and isinstance(kw.value, ast.Constant) and kw.value.value is False:
                    violations.append(f"{rel}:{node.lineno}: uso prohibido de verify=False")
    return violations


def test_python_files_security_and_cleanliness() -> None:
    """Verifica que ningun archivo .py contenga primitivas prohibidas, bare pass, typos ni IPs fijas."""
    violations: list[str] = []

    for py_file in _iter_python_files():
        rel = py_file.relative_to(REPO_ROOT).as_posix()
        source = py_file.read_text(encoding="utf-8")
        violations.extend(_check_ast_violations(py_file, source))

        for line_no, line in enumerate(source.splitlines(), start=1):
            for token in FORBIDDEN_TEXT_TOKENS:
                if token in line:
                    violations.append(f"{rel}:{line_no}: token prohibido '{token}'")

    assert violations == [], "Hallazgos de linea base de seguridad:\n" + "\n".join(violations)


def test_required_files_exist_in_all_services() -> None:
    """Verifica la presencia de archivos obligatorios en los 10 servicios del proyecto."""
    missing: list[str] = []

    for svc in ALL_SERVICES:
        svc_dir = REPO_ROOT / svc
        if not svc_dir.is_dir():
            missing.append(f"{svc}/ (directorio de servicio faltante)")
            continue

        for fixed_file in ("requirements.txt", ".env.example", "README.md"):
            if not (svc_dir / fixed_file).is_file():
                missing.append(f"{svc}/{fixed_file}")

        if not (svc_dir / "tests").is_dir():
            missing.append(f"{svc}/tests/")

        if not list(svc_dir.rglob("settings.py")):
            missing.append(f"{svc}/**/settings.py")

        if svc in HTTP_SERVICES:
            if not (svc_dir / "run.py").is_file():
                missing.append(f"{svc}/run.py")
            if not list(svc_dir.rglob("main.py")):
                missing.append(f"{svc}/**/main.py")
        else:
            if not (svc_dir / "run.py").is_file() and not list(svc_dir.rglob("main.py")):
                missing.append(f"{svc}/run.py o main.py")

    assert missing == [], "Faltan archivos requeridos en los servicios:\n" + "\n".join(missing)
