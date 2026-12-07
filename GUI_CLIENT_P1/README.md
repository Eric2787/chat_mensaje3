# GUI_CLIENT_P1

Cliente de escritorio seguro para `chat_distribuido_p1` construido con `tkinter` (biblioteca estandar de Python 3.14).

## Por que `tkinter` sobre Python 3.14 (frente a PySide6 / Qt)
1. **Compatibilidad inmediata con Python 3.14**: `tkinter` forma parte de la biblioteca estandar de Python 3.14 (`stdlib`), evitando depender de la disponibilidad temprana de *wheels* precompilados de `PySide6` o `PyQt6` para cada version menor o ABI de CPython 3.14.
2. **Soporte nativo en las 8 distribuciones Linux soportadas + Windows 11**: En Windows 11 viene incluido con el instalador oficial de Python; en Ubuntu, Debian, Fedora, RHEL, Rocky Linux, AlmaLinux, openSUSE y Arch Linux se instala directamente desde el paquete del sistema (`python3-tk` / `tk`) sin compilar bindings C++ ni arrastrar cientos de megabytes de librerias Qt/OpenGL.
3. **Menor superficie de ataque y despliegue sin contenedores**: Cero binarios nativos de terceros para la capa visual y ejecucion fluida mediante hilos daemon + `queue.Queue` + `root.after(...)`.

## Arquitectura de seguridad del cliente
- Comunicacion **exclusiva** con `GATEWAY_SERVICE_P1` por `HTTPS` y `WSS` (nunca accede a Oracle ni a servicios internos).
- Validacion TLS estricta con soporte opcional de `TLS_CA_FILE` (nunca `verify=False`).
- Nunca almacena contraseñas; gestiona `access_token` y `refresh_token` mediante `keyring` del sistema con respaldo seguro en memoria.
- Reconexion WebSocket con backoff exponencial y *full jitter*.

## Ejecucion
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python run.py
```
