# MONITORING_SERVICE_P1

Servicio de observabilidad activa, recoleccion de metricas Prometheus y motor de alertas de `chat_distribuido_p1`.

## Capacidades
- Sondea `/health/live`, `/health/ready` y `/metrics` de cada microservicio configurado usando HTTPX con verificacion TLS/CA estricta (nunca `verify=False`) y timeouts explicitos.
- Evalua reglas de alerta para:
  - Servicio caido (`SERVICE_DOWN`)
  - Tasa elevada de errores 5xx (`HIGH_ERROR_RATE`)
  - Circuit breaker abierto (`CIRCUIT_BREAKER_OPEN`)
  - Pool de Oracle Database degradado (`ORACLE_POOL_DEGRADED`)
  - Fallos de cifrado/descifrado (`ENCRYPTION_FAILURES`)
  - Rechazos de auditoria (`AUDIT_REJECTIONS`)
- Expone:
  - `GET /api/v1/monitoring/status`
  - `GET /api/v1/monitoring/services`
  - `GET /api/v1/monitoring/alerts`
  - `GET /health/live`, `GET /health/ready`, `GET /metrics`

## Ejecucion sin contenedores
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python run.py
```
