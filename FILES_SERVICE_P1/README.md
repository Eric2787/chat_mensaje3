# `FILES_SERVICE_P1` — Microservicio de Archivos Seguros

Microservicio independiente en **Python 3.14** + **FastAPI** encargado de recibir, validar, cifrar por sobre, almacenar y entregar archivos adjuntos enviados a través del chat en `chat_distribuido_p1`.

> **Política de despliegue:** Sin contenedores. Ejecución nativa sobre VM (`vm-files-p1`, `192.168.10.19`, puerto `8008`) mediante `.venv`, `systemd` en Linux o NSSM / Task Scheduler en Windows.

---

## Arquitectura y Cifrado por Sobre

1. **Aislamiento de Base de Datos:** `FILES_SERVICE_P1` nunca accede directamente a Oracle 19c; persiste los metadatos de `CHAT_FILES` únicamente a través de `DATABASE_SERVICE_P1` (`/internal/v1/db/files`).
2. **Cifrado por Sobre (`AES-256-GCM` + `ENCRYPTION_SERVICE_P1`):**
   - Cada archivo genera una **DEK efímera de 256 bits** (`os.urandom(32)`) y un **nonce de 12 bytes** (`os.urandom(12)`).
   - El binario se cifra localmente con `AES-256-GCM` vinculando AAD canónica (`file_id|conversation_id|sender_id|sha256|content_type`).
   - La DEK se envuelve mediante `ENCRYPTION_SERVICE_P1` (`/internal/v1/encryption/encrypt`, `purpose="file_key"`).
   - El blob cifrado se guarda atómicamente en `FILES_STORAGE_DIR/<shard>/<file_id>.enc` con protección anti-path-traversal.
3. **Validación Estricta de Archivos:**
   - Sanitización de nombre contra path traversal y caracteres de control.
   - Bloqueo explícito de extensiones ejecutables/peligrosas (`.exe`, `.bat`, `.ps1`, `.sh`, `.js`, `.svg`, `.html`, etc.).
   - Allowlist configurable de extensiones y tipos MIME + verificación de *magic bytes*.
   - Límite configurable `MAX_FILE_SIZE_BYTES` (10 MiB por defecto, máximo 25 MiB).
4. **Control de Acceso Anti-IDOR y Auditoría:**
   - Solo los participantes activos de la conversación pueden subir, listar o descargar archivos.
   - Solo el remitente o roles `ADMIN` / `MODERATOR` pueden eliminar un archivo (borrado lógico en `CHAT_FILES` + borrado físico del blob cifrado).
   - Auditoría append-only en `AUDIT_SERVICE_P1` (`FILE_UPLOADED`, `FILE_DOWNLOADED`, `FILE_DELETED`, `FILE_ACCESS_DENIED`, `FILE_INTEGRITY_FAILED`).

---

## Endpoints REST

| Método | Ruta | Descripción |
|---|---|---|
| `POST` | `/api/v1/files` | Sube y cifra un archivo (`multipart/form-data` o JSON Base64) con idempotencia |
| `GET` | `/api/v1/files/conversations/{conversation_id}` | Lista archivos activos de una conversación |
| `GET` | `/api/v1/files/{file_id}` | Obtiene metadatos seguros de un archivo |
| `GET` | `/api/v1/files/{file_id}/download` | Descifra, verifica tag GCM + SHA-256 y entrega el binario |
| `DELETE` | `/api/v1/files/{file_id}` | Elimina lógicamente el archivo y su blob cifrado |
| `GET` | `/health/live` | Liveness probe |
| `GET` | `/health/ready` | Readiness probe (`database_service`, `encryption_service`, `audit_service`, `blob_storage`) |
| `GET` | `/metrics` | Métricas en formato Prometheus |

---

## Puesta en Marcha Local

### Linux
```bash
./scripts/setup_linux.sh
cp .env.example .env
./scripts/start_linux.sh
```

### Windows
```powershell
.\scripts\setup_windows.ps1
Copy-Item .env.example .env
.\scripts\start_windows.ps1
```
