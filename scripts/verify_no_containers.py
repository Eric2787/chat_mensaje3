"""Politica de verificacion cero-contenedores para chat_distribuido_p1.

Escanea el repositorio completo en busca de archivos, directorios o instrucciones
de ejecucion basadas en contenedores y falla con codigo distinto de cero ante
cualquier hallazgo.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import sys
from pathlib import Path

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        "node_modules",
    }
)

FORBIDDEN_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".devcontainer",
        "helm",
        "k8s",
        "kubernetes",
        "charts",
    }
)

FORBIDDEN_FILE_PATTERNS: tuple[str, ...] = (
    "Dockerfile",
    "Dockerfile.*",
    "*.dockerfile",
    "Containerfile",
    "Containerfile.*",
    "docker-compose*.yml",
    "docker-compose*.yaml",
    "compose.yml",
    "compose.yaml",
    ".dockerignore",
    "podman-compose*.yml",
    "podman-compose*.yaml",
    "Chart.yaml",
    "helmfile.yaml",
    "skaffold.yaml",
    "kustomization.yaml",
)

POLICY_EXEMPT_CONTENT_FILES: frozenset[str] = frozenset(
    {
        "scripts/verify_no_containers.py",
        "tests/test_no_containers_policy.py",
    }
)

FORBIDDEN_CONTENT_REGEXES: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bdocker\s+(build|run|compose|exec|pull|push|swarm)\b", re.IGNORECASE),
    re.compile(r"\bdocker-compose\b", re.IGNORECASE),
    re.compile(r"\bpodman\s+(build|run|compose|exec|pull|push|play)\b", re.IGNORECASE),
    re.compile(r"\bpodman-compose\b", re.IGNORECASE),
    re.compile(r"\bkubectl\s+(apply|create|delete|get|exec)\b", re.IGNORECASE),
    re.compile(r"\bhelm\s+(install|upgrade|template|lint)\b", re.IGNORECASE),
    re.compile(r"^\s*FROM\s+[a-z0-9._/-]+:[a-z0-9._-]+", re.IGNORECASE | re.MULTILINE),
    re.compile(r"\b(containerd|cri-o|minikube\s+start|kind\s+create)\b", re.IGNORECASE),
)

TEXT_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".sh",
        ".ps1",
        ".yml",
        ".yaml",
        ".toml",
        ".json",
        ".md",
        ".txt",
        ".cfg",
        ".ini",
        ".conf",
        ".service",
        ".sql",
        ".env",
        ".example",
    }
)


def is_text_candidate(path: Path) -> bool:
    """Determina si un archivo debe inspeccionarse por contenido textual."""
    if path.suffix.lower() in TEXT_EXTENSIONS:
        return True
    return path.name.lower() in {"makefile", "procfile"}


def scan_repository(root: Path) -> list[str]:
    """Escanea el repositorio y devuelve la lista de violaciones encontradas."""
    violations: list[str] = []

    for current in sorted(root.rglob("*")):
        rel_parts = current.relative_to(root).parts
        if any(part in IGNORED_DIRS for part in rel_parts):
            continue

        rel_posix = current.relative_to(root).as_posix()

        if current.is_dir():
            if current.name.lower() in FORBIDDEN_DIR_NAMES:
                violations.append(f"Directorio prohibido de contenedores: {rel_posix}")
            continue

        for pattern in FORBIDDEN_FILE_PATTERNS:
            if fnmatch.fnmatch(current.name, pattern) or fnmatch.fnmatch(current.name.lower(), pattern.lower()):
                violations.append(f"Archivo prohibido de contenedores: {rel_posix}")
                break

        if rel_posix in POLICY_EXEMPT_CONTENT_FILES or not is_text_candidate(current):
            continue

        try:
            content = current.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            violations.append(f"No se pudo leer {rel_posix}: {exc}")
            continue

        for regex in FORBIDDEN_CONTENT_REGEXES:
            match = regex.search(content)
            if match:
                violations.append(
                    f"Referencia prohibida a contenedores en {rel_posix}: '{match.group(0).strip()}'"
                )

    return violations


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parsea los argumentos de linea de comandos."""
    parser = argparse.ArgumentParser(
        description="Verifica que el repositorio no contenga definiciones ni instrucciones de contenedores."
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Ruta raiz del repositorio a verificar.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada principal de verificacion."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    root = args.root.resolve()
    violations = scan_repository(root)

    if violations:
        print(f"[FAIL] Se detectaron {len(violations)} violacion(es) a la politica sin contenedores:")
        for item in violations:
            print(f"  - {item}")
        return 1

    print(f"[OK] Politica cero-contenedores verificada en {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
