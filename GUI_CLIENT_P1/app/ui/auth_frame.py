"""Vista de inicio de sesion y registro de cuentas hacia GATEWAY_SERVICE_P1."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from app.controller.app_controller import AppController


class AuthFrame(ttk.Frame):
    """Panel con pestañas de Login y Registro sin persistencia de contraseñas."""

    def __init__(
        self,
        parent: tk.Misc,
        controller: AppController,
        on_open_settings: Callable[[], None],
    ) -> None:
        """Inicializa controles de autenticacion y mensajes de estado."""
        super().__init__(parent, padding=24)
        self._controller = controller

        card = ttk.Frame(self, padding=24, style="Card.TFrame")
        card.place(relx=0.5, rely=0.5, anchor=tk.CENTER, width=440)

        header = ttk.Frame(card, style="Card.TFrame")
        header.pack(fill=tk.X, pady=(0, 12))
        ttk.Label(
            header,
            text="Chat Distribuido Seguro",
            font=("Segoe UI", 15, "bold"),
            style="Card.TLabel",
        ).pack(side=tk.LEFT)
        ttk.Button(header, text="Gateway / TLS", command=on_open_settings).pack(side=tk.RIGHT)

        self._gateway_lbl = ttk.Label(
            card,
            text=f"Gateway: {controller.settings.GATEWAY_BASE_URL}",
            style="Muted.TLabel",
        )
        self._gateway_lbl.pack(anchor=tk.W, pady=(0, 12))

        notebook = ttk.Notebook(card)
        notebook.pack(fill=tk.BOTH, expand=True)

        login_tab = ttk.Frame(notebook, padding=14, style="Card.TFrame")
        register_tab = ttk.Frame(notebook, padding=14, style="Card.TFrame")
        notebook.add(login_tab, text="Iniciar sesion")
        notebook.add(register_tab, text="Registrarse")

        # Login tab
        ttk.Label(login_tab, text="Usuario", style="Card.TLabel").pack(anchor=tk.W)
        self._login_user = tk.StringVar()
        ttk.Entry(login_tab, textvariable=self._login_user).pack(fill=tk.X, pady=(2, 10))

        ttk.Label(login_tab, text="Contraseña", style="Card.TLabel").pack(anchor=tk.W)
        self._login_pass = tk.StringVar()
        login_pass_entry = ttk.Entry(login_tab, textvariable=self._login_pass, show="*")
        login_pass_entry.pack(fill=tk.X, pady=(2, 14))
        login_pass_entry.bind("<Return>", lambda _evt: self._handle_login())

        ttk.Button(
            login_tab,
            text="Entrar",
            style="Primary.TButton",
            command=self._handle_login,
        ).pack(fill=tk.X)

        # Register tab
        ttk.Label(register_tab, text="Usuario", style="Card.TLabel").pack(anchor=tk.W)
        self._reg_user = tk.StringVar()
        ttk.Entry(register_tab, textvariable=self._reg_user).pack(fill=tk.X, pady=(2, 8))

        ttk.Label(register_tab, text="Nombre visible", style="Card.TLabel").pack(anchor=tk.W)
        self._reg_display = tk.StringVar()
        ttk.Entry(register_tab, textvariable=self._reg_display).pack(fill=tk.X, pady=(2, 8))

        ttk.Label(register_tab, text="Correo electronico", style="Card.TLabel").pack(anchor=tk.W)
        self._reg_email = tk.StringVar()
        ttk.Entry(register_tab, textvariable=self._reg_email).pack(fill=tk.X, pady=(2, 8))

        ttk.Label(register_tab, text="Contraseña", style="Card.TLabel").pack(anchor=tk.W)
        self._reg_pass = tk.StringVar()
        ttk.Entry(register_tab, textvariable=self._reg_pass, show="*").pack(
            fill=tk.X, pady=(2, 4)
        )
        ttk.Label(
            register_tab,
            text="Min. 12 caracteres: mayuscula, minuscula, numero y simbolo",
            style="Muted.TLabel",
            wraplength=360,
        ).pack(anchor=tk.W, pady=(0, 10))

        ttk.Button(
            register_tab,
            text="Crear cuenta",
            style="Primary.TButton",
            command=self._handle_register,
        ).pack(fill=tk.X)

        self._status_lbl = ttk.Label(
            card,
            text="",
            style="Muted.TLabel",
            wraplength=390,
        )
        self._status_lbl.pack(anchor=tk.W, pady=(12, 0))

    def refresh_gateway_label(self) -> None:
        """Actualiza la URL mostrada cuando cambia la configuracion."""
        self._gateway_lbl.configure(text=f"Gateway: {self._controller.settings.GATEWAY_BASE_URL}")

    def show_message(self, text: str, *, is_error: bool = False) -> None:
        """Muestra mensaje informativo o error normalizado en el formulario."""
        self._status_lbl.configure(
            text=text,
            style="Error.TLabel" if is_error else "Success.TLabel",
        )

    def _handle_login(self) -> None:
        """Envia login en hilo secundario y limpia el campo de contraseña."""
        username = self._login_user.get().strip()
        password = self._login_pass.get()
        if not username or not password:
            self.show_message("Ingrese usuario y contraseña.", is_error=True)
            return
        self._login_pass.set("")
        self.show_message("Autenticando contra Gateway...", is_error=False)
        self._controller.submit_login(username=username, password=password)

    def _handle_register(self) -> None:
        """Envia registro en hilo secundario y limpia el campo de contraseña."""
        username = self._reg_user.get().strip()
        display_name = self._reg_display.get().strip() or username
        email = self._reg_email.get().strip()
        password = self._reg_pass.get()
        if not username or not email or not password:
            self.show_message("Complete usuario, correo y contraseña.", is_error=True)
            return
        self._reg_pass.set("")
        self.show_message("Creando cuenta...", is_error=False)
        self._controller.submit_register(
            username=username,
            email=email,
            password=password,
            display_name=display_name,
        )
