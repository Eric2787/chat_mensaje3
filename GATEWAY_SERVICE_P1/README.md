# GATEWAY_SERVICE_P1

Punto de entrada externo unico (`API Gateway`) del sistema `chat_distribuido_p1`.

## Responsabilidades
- Expone el puerto `8000` (HTTP/HTTPS y WebSocket `/ws/chat`) para `GUI_CLIENT_P1`.
- Valida tokens JWT externos `RS256` utilizando unicamente clave publica.
- Emite tokens efimeros internos `X-Service-Token` (`HMAC-SHA256`) hacia los microservicios internos.
- Implementa `Circuit Breaker` (`CLOSED`, `OPEN`, `HALF_OPEN`) por backend, timeouts explicitos y reintentos idempotentes con backoff exponencial + full jitter.
- Aplica `rate limiting` por ventana deslizante (por IP y por actor), limite de tamano de peticion (`MAX_REQUEST_SIZE_BYTES`), cabeceras de seguridad HTTP, `X-Correlation-ID` y formato de errores normalizado.
- Nunca accede a Oracle Database ni almacena credenciales de usuarios.

## Ejecucion sin contenedores
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python run.py
```

## Pruebas
```powershell
pip install -r requirements-dev.txt
pytest
```
