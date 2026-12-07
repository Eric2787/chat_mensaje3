# Estrategia de Pruebas y Seguridad Automatizada — `chat_distribuido_p1`

Este documento describe la suite de pruebas, los umbrales de cobertura y las herramientas de análisis de seguridad y calidad exigidas en `chat_distribuido_p1`.

---

## 1. Objetivos de Cobertura de Código

| Ámbito | Cobertura Mínima Exigida | Justificación |
|---|---|---|
| **Global del proyecto** | `>= 80%` | Garantizar cobertura sólida de flujos HTTP, validaciones y manejo de errores |
| **Módulos críticos de seguridad** (`encryption_service`, `authentication_service`, `audit_service`, `shared/` seguridad/JWT) | `>= 90%` | Cero regresiones en cifrado AES-256-GCM, Argon2id, RS256, rotación de refresh tokens y cadena HMAC |

---

## 2. Tipos de Pruebas (`pytest`)

La suite bajo `tests/` está organizada por capas:

1. **Pruebas Unitarias (`tests/unit/`):**
   - Cifrado y descifrado AES-256-GCM + HKDF-SHA-256, unicidad de nonces y rechazo de ciphertext/AAD alterado.
   - Hash/verificación Argon2id, emisión y validación estricta de JWT RS256, detección de reuso de refresh tokens.
   - Cadena criptográfica HMAC-SHA-256 en auditoría y detección de alteraciones.
   - Validación de `settings.py` (rechazo de secretos faltantes, puertos inválidos, URLs malformadas).
   - Formato normalizado de errores y enmascaramiento de secretos en logs JSON.
   - Lógica de backoff exponencial + jitter + circuit breaker.
2. **Pruebas de Integración (`tests/integration/`):**
   - Contratos FastAPI de los 9 microservicios HTTP (`/health/live`, `/health/ready`, `/metrics`, endpoints internos y públicos).
   - Flujos con doble/mock controlado de `DATABASE_SERVICE_P1` y prueba contra Oracle 19c cuando está disponible en entorno de integración.
3. **Pruebas de Seguridad (`tests/security/`):**
   - Payloads SQL Injection, intentos IDOR entre conversaciones, escalada de privilegios RBAC, tampering de tokens JWT (`alg=none`), fuerza bruta/lockout, tamaño máximo de mensaje y rechazo de CORS abierto.
4. **Pruebas End-to-End (`tests/e2e/`):**
   - Flujo completo: registro -> login -> creación de conversación -> envío de mensaje idempotente -> entrega WebSocket -> lectura de historial descifrado -> verificación de eventos en auditoría -> refresh token -> logout.

### Ejecución de `pytest` y Cobertura

```bash
# Ejecutar toda la suite unitaria e integracion
pytest --cov=shared --cov=gateway_service --cov=authentication_service \
  --cov=user_service --cov=message_service --cov=history_service \
  --cov=audit_service --cov=encryption_service --cov=database_service \
  --cov=monitoring_service --cov-report=term-missing --cov-fail-under=80

# Verificar cobertura >= 90% en modulos criticos de seguridad
pytest tests/unit/test_encryption*.py tests/unit/test_auth*.py tests/unit/test_audit*.py \
  --cov=encryption_service --cov=authentication_service --cov=audit_service \
  --cov-report=term-missing --cov-fail-under=90
```

---

## 3. Calidad de Código y Análisis Estático (`ruff` y `bandit`)

### `ruff` (Linting + Reglas de Seguridad `S` + Estilo)
Configurado en [pyproject.toml](pyproject.toml) (`select = ["E", "F", "I", "B", "S", "UP", "N", "SIM"]`):
```bash
ruff check .
ruff format --check .
```

### `bandit` (SAST Python)
Detecta uso de funciones peligrosas (`eval`, `exec`, `pickle`, `shell=True`, `verify=False`, SQL formateado con strings):
```bash
bandit -r shared gateway_service authentication_service user_service message_service \
  history_service audit_service encryption_service database_service monitoring_service gui_client \
  -c pyproject.toml
```

---

## 4. Auditoría de Dependencias (`pip-audit`) y SBOM (`CycloneDX`)

### `pip-audit`
Verifica vulnerabilidades CVE conocidas en las librerías instaladas en `.venv`:
```bash
pip-audit --strict
```

### Generación de SBOM en Formato CycloneDX
Genera el inventario formal de componentes de software (`sbom-cyclonedx.json`, excluido de Git en `.gitignore` y publicado como artefacto de release):
```bash
pip install cyclonedx-bom
cyclonedx-py environment -o sbom-cyclonedx.json --output-format json
```

---

## 5. Detección de Secretos en el Repositorio (`gitleaks`)

Configurado mediante [.gitleaks.toml](.gitleaks.toml) para bloquear llaves privadas, tokens o contraseñas reales:
```bash
gitleaks detect --source . --config .gitleaks.toml --verbose
```

---

## 6. Verificación de Base de Datos Oracle 19c

Después de aplicar o modificar scripts en `database/sql/`, ejecutar los 4 scripts de `database/verification/`:
- `verify_schema.sql`
- `verify_constraints.sql`
- `verify_indexes.sql`
- `verify_privileges.sql`
