"""Ventana principal Tkinter con puente no bloqueante root.after + queue.Queue."""

from __future__ import annotations

import queue
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from app.controller.app_controller import AppController
from app.models.schemas import AuthSession, ChatMessage, UIEvent
from app.ui.auth_frame import AuthFrame
from app.ui.chat_frame import ChatFrame
from app.ui.contacts_frame import ContactsFrame
from app.ui.settings_dialog import GatewaySettingsDialog
from app.ui.theme import apply_dark_theme


class MainWindow(tk.Tk):
    """Ventana principal multiplataforma del cliente seguro GUI_CLIENT_P1."""

    def __init__(self, controller: AppController) -> None:
        """Inicializa la ventana, barra de estado, vistas y polling de cola UI."""
        super().__init__()
        self._controller = controller
        self.title("Chat Distribuido P1 - Cliente Seguro")
        self.geometry("1040x680")
        self.minsize(820, 540)
        apply_dark_theme(self)

        self._top_bar = ttk.Frame(self, padding=(12, 8), style="Card.TFrame")
        self._user_lbl = ttk.Label(self._top_bar, text="Sin sesion", style="Card.TLabel")
        self._user_lbl.pack(side=tk.LEFT)

        self._ws_status_lbl = ttk.Label(
            self._top_bar,
            text="WS: Disconnected",
            style="Muted.TLabel",
        )
        self._ws_status_lbl.pack(side=tk.LEFT, padx=(18, 0))

        self._notif_lbl = ttk.Label(self._top_bar, text="", style="Success.TLabel")
        self._notif_lbl.pack(side=tk.LEFT, padx=(18, 0))

        ttk.Button(
            self._top_bar,
            text="Cerrar todas",
            style="Danger.TButton",
            command=lambda: self._controller.submit_logout(all_sessions=True),
        ).pack(side=tk.RIGHT)
        ttk.Button(
            self._top_bar,
            text="Cerrar sesion",
            command=lambda: self._controller.submit_logout(all_sessions=False),
        ).pack(side=tk.RIGHT, padx=(0, 6))
        ttk.Button(
            self._top_bar,
            text="Cambiar contraseña",
            command=self._open_change_password,
        ).pack(side=tk.RIGHT, padx=(0, 6))
        ttk.Button(
            self._top_bar,
            text="Gateway / TLS",
            command=self._open_settings,
        ).pack(side=tk.RIGHT, padx=(0, 6))

        self._auth_frame = AuthFrame(self, controller, on_open_settings=self._open_settings)
        self._workspace_tabs = ttk.Notebook(self)
        self._chat_frame = ChatFrame(self._workspace_tabs, controller)
        self._contacts_frame = ContactsFrame(self._workspace_tabs, controller)
        self._workspace_tabs.add(self._chat_frame, text="Chats")
        self._workspace_tabs.add(self._contacts_frame, text="Contactos y Bloqueos")

        self._show_auth_view()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(50, self._poll_event_queue)

    def _show_auth_view(self) -> None:
        """Muestra pantalla de autenticacion ocultando el workspace."""
        self._top_bar.pack_forget()
        self._workspace_tabs.pack_forget()
        self._auth_frame.pack(fill=tk.BOTH, expand=True)

    def _show_workspace_view(self, session: AuthSession) -> None:
        """Muestra chats y contactos para la sesion autenticada."""
        self._auth_frame.pack_forget()
        self._user_lbl.configure(text=f"Usuario: {session.display_name} (@{session.username})")
        self._top_bar.pack(fill=tk.X)
        self._workspace_tabs.pack(fill=tk.BOTH, expand=True)
        self._controller.submit_load_conversations()
        self._controller.submit_refresh_contacts()

    def _open_settings(self) -> None:
        """Abre configuracion de URL del Gateway y CA PEM."""
        GatewaySettingsDialog(self, self._controller)

    def _open_change_password(self) -> None:
        """Solicita contraseña actual y nueva mediante dialogos modales."""
        current = simpledialog.askstring(
            "Cambiar contraseña",
            "Contraseña actual:",
            show="*",
            parent=self,
        )
        if not current:
            return
        new_pw = simpledialog.askstring(
            "Cambiar contraseña",
            "Nueva contraseña:",
            show="*",
            parent=self,
        )
        if not new_pw:
            return
        self._controller.submit_change_password(current_password=current, new_password=new_pw)

    def _poll_event_queue(self) -> None:
        """Drena eventos publicados por los hilos de red usando root.after sin bloquear UI."""
        try:
            while True:
                event = self._controller.event_queue.get_nowait()
                self._handle_ui_event(event)
        except queue.Empty:
            self.after(50, self._poll_event_queue)
            return
        self.after(50, self._poll_event_queue)

    def _handle_ui_event(self, event: UIEvent) -> None:
        """Despacha eventos tipados a las vistas Tkinter correspondientes."""
        et = event.event_type
        payload = event.payload

        if et == "config.updated":
            self._auth_frame.refresh_gateway_label()
            self._notif_lbl.configure(text=f"Gateway actualizado: {payload.get('gateway_url')}")
        elif et == "auth.registered":
            self._auth_frame.show_message(
                f"Cuenta '{payload.get('username')}' creada. Ya puede iniciar sesion.",
                is_error=False,
            )
        elif et == "auth.logged_in":
            session = payload["session"]
            self._show_workspace_view(session)
        elif et == "auth.logged_out":
            self._ws_status_lbl.configure(text="WS: Disconnected")
            self._notif_lbl.configure(text="")
            self._show_auth_view()
        elif et == "auth.password_changed":
            messagebox.showinfo("Seguridad", "Contraseña actualizada correctamente.", parent=self)
        elif et == "ws.status":
            self._ws_status_lbl.configure(text=f"WS: {payload.get('status', 'Unknown')}")
        elif et == "contacts.loaded":
            self._contacts_frame.update_contacts(payload["contacts"], payload["blocked"])
        elif et == "users.searched":
            self._contacts_frame.update_search_results(payload["users"])
        elif et == "conversations.loaded":
            self._chat_frame.update_conversations(payload["conversations"])
        elif et == "conversations.created":
            self._chat_frame.update_conversations(payload["conversations"])
            created = payload["created"]
            self._workspace_tabs.select(0)
            self._chat_frame.select_conversation_by_id(created.conversation_id)
        elif et == "messages.loaded":
            self._chat_frame.update_messages(payload["conversation_id"], payload["messages"])
        elif et == "message.sent":
            self._chat_frame.append_or_update_message(payload["message"])
        elif et == "message.created":
            inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else payload
            conv_id = str(inner.get("conversation_id") or "")
            msg_id = str(inner.get("message_id") or "")
            sender_id = str(inner.get("sender_id") or "")
            if conv_id:
                self._controller.submit_load_messages(conv_id)
            if msg_id and (self._controller.session is None or sender_id != self._controller.session.user_id):
                self._controller.submit_acknowledge(message_id=msg_id, status="DELIVERED")
            self._notif_lbl.configure(text="Nuevo mensaje recibido")
        elif et in {"message.new", "chat.message"}:
            msg_data = payload.get("message", payload)
            if isinstance(msg_data, dict):
                chat_msg = ChatMessage(
                    message_id=str(msg_data.get("message_id") or msg_data.get("id") or ""),
                    conversation_id=str(msg_data.get("conversation_id") or ""),
                    sender_id=str(msg_data.get("sender_id") or ""),
                    sender_name=str(
                        msg_data.get("sender_username") or msg_data.get("sender_id") or ""
                    ),
                    body=str(msg_data.get("body") or ""),
                    created_at_utc=str(msg_data.get("created_at_utc") or ""),
                    delivery_status=str(msg_data.get("delivery_status") or "DELIVERED"),
                )
                self._chat_frame.append_or_update_message(chat_msg)
                self._notif_lbl.configure(
                    text=f"Nuevo mensaje de {chat_msg.sender_name}"
                )
                if chat_msg.message_id:
                    self._controller.submit_acknowledge(
                        message_id=chat_msg.message_id,
                        status="DELIVERED",
                    )
        elif et in {"message.delivered", "message.read"}:
            inner = payload.get("payload") if isinstance(payload.get("payload"), dict) else payload
            msg_id = str(inner.get("message_id") or "")
            new_status = "READ" if et == "message.read" else "DELIVERED"
            if msg_id:
                self._chat_frame.update_message_status(msg_id, new_status)
        elif et == "file.uploaded":
            uploaded_file = payload["file"]
            self._notif_lbl.configure(
                text=f"Archivo enviado: {uploaded_file.original_filename}"
            )
        elif et == "files.loaded":
            self._chat_frame.show_files_dialog(payload["files"])
        elif et == "file.downloaded":
            self._notif_lbl.configure(text=f"Archivo guardado en: {payload.get('path')}")
            messagebox.showinfo(
                "Descarga completada",
                f"Archivo verificado y guardado en:\n{payload.get('path')}",
                parent=self,
            )
        elif et == "api.error":
            formatted = str(payload.get("formatted", "Error de comunicacion."))
            if self._controller.session is None:
                self._auth_frame.show_message(formatted, is_error=True)
            else:
                self._notif_lbl.configure(text=formatted)
                messagebox.showerror("Error del Gateway", formatted, parent=self)

    def _on_close(self) -> None:
        """Detiene hilos de red limpiamente y cierra la ventana."""
        self._controller.shutdown()
        self.destroy()
