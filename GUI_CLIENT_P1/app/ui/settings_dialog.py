"""Dialogo de configuracion de URL del Gateway y certificado CA."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.controller.app_controller import AppController
from app.ui.theme import PALETTE


class GatewaySettingsDialog(tk.Toplevel):
    """Permite configurar GATEWAY_BASE_URL y TLS_CA_FILE manteniendo TLS estricto."""

    def __init__(self, parent: tk.Misc, controller: AppController) -> None:
        """Crea el dialogo modal con los valores actuales del controlador."""
        super().__init__(parent)
        self._controller = controller
        self.title("Configuracion de Gateway y TLS")
        self.geometry("520x280")
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.configure(bg=PALETTE["bg"])

        frame = ttk.Frame(self, padding=16, style="Card.TFrame")
        frame.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frame,
            text="URL del API Gateway (HTTPS obligatorio fuera de localhost):",
            style="Card.TLabel",
        ).pack(anchor=tk.W, pady=(0, 4))
        self._url_var = tk.StringVar(value=controller.settings.GATEWAY_BASE_URL)
        ttk.Entry(frame, textvariable=self._url_var, width=58).pack(fill=tk.X, pady=(0, 12))

        ttk.Label(
            frame,
            text="Archivo CA PEM opcional (verificacion estricta TLS):",
            style="Card.TLabel",
        ).pack(anchor=tk.W, pady=(0, 4))

        ca_row = ttk.Frame(frame, style="Card.TFrame")
        ca_row.pack(fill=tk.X, pady=(0, 10))
        initial_ca = str(controller.settings.TLS_CA_FILE) if controller.settings.TLS_CA_FILE else ""
        self._ca_var = tk.StringVar(value=initial_ca)
        ttk.Entry(ca_row, textvariable=self._ca_var).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(ca_row, text="Examinar...", command=self._browse_ca).pack(
            side=tk.LEFT, padx=(8, 0)
        )

        self._local_http_var = tk.BooleanVar(value=controller.settings.ALLOW_INSECURE_LOCAL_HTTP)
        ttk.Checkbutton(
            frame,
            text="Permitir HTTP solo en localhost/127.0.0.1 (desarrollo)",
            variable=self._local_http_var,
        ).pack(anchor=tk.W, pady=(4, 14))

        btn_row = ttk.Frame(frame, style="Card.TFrame")
        btn_row.pack(fill=tk.X)
        ttk.Button(btn_row, text="Cancelar", command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(
            btn_row,
            text="Guardar",
            style="Primary.TButton",
            command=self._save,
        ).pack(side=tk.RIGHT, padx=(0, 8))

    def _browse_ca(self) -> None:
        """Abre selector de archivos para escoger el certificado CA PEM."""
        selected = filedialog.askopenfilename(
            parent=self,
            title="Seleccionar archivo CA PEM",
            filetypes=[("Certificados PEM", "*.pem *.crt"), ("Todos", "*.*")],
        )
        if selected:
            self._ca_var.set(selected)

    def _save(self) -> None:
        """Valida y aplica la configuracion en el controlador."""
        raw_ca = self._ca_var.get().strip()
        ca_path = Path(raw_ca) if raw_ca else None
        try:
            self._controller.update_gateway_config(
                gateway_base_url=self._url_var.get().strip(),
                tls_ca_file=ca_path,
                allow_insecure_local_http=self._local_http_var.get(),
            )
        except Exception as exc:
            messagebox.showerror("Configuracion invalida", str(exc), parent=self)
            return
        self.destroy()
