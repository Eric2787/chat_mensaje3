"""Ensamblaje e inicio del cliente de escritorio GUI_CLIENT_P1."""

from __future__ import annotations

from app.controller.app_controller import AppController
from app.logging_config import configure_logging
from app.settings import Settings, get_settings


def build_controller(settings: Settings | None = None) -> AppController:
    """Construye AppController listo para modo GUI o pruebas headless."""
    cfg = settings or get_settings()
    logger = configure_logging(
        service_name=cfg.SERVICE_NAME,
        log_dir=cfg.LOG_DIR,
        log_level=cfg.LOG_LEVEL,
        max_bytes=cfg.LOG_MAX_BYTES,
        backup_count=cfg.LOG_BACKUP_COUNT,
    )
    return AppController(settings=cfg, logger=logger)


def launch_gui(settings: Settings | None = None) -> None:
    """Inicia la ventana Tkinter o sale limpiamente si HEADLESS_MODE=true."""
    controller = build_controller(settings)
    if controller.settings.HEADLESS_MODE:
        controller.shutdown()
        return

    from app.ui.main_window import MainWindow

    window = MainWindow(controller)
    window.mainloop()
