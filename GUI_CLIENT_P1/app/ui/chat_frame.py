"""Panel de conversaciones y mensajeria en tiempo real con confirmaciones."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from app.controller.app_controller import AppController
from app.models.schemas import ChatMessage, ConversationItem, FileAttachmentItem
from app.ui.theme import PALETTE


class ChatFrame(ttk.Frame):
    """Vista dividida de conversaciones y mensajes con estado SENT/DELIVERED/READ."""

    def __init__(self, parent: tk.Misc, controller: AppController) -> None:
        """Inicializa la lista de conversaciones, historial y compositor."""
        super().__init__(parent, padding=10)
        self._controller = controller
        self._conversations: list[ConversationItem] = []
        self._messages: list[ChatMessage] = []
        self._active_conversation_id: str | None = None

        self.columnconfigure(0, weight=1)
        self.columnconfigure(1, weight=3)
        self.rowconfigure(0, weight=1)

        # Panel izquierdo: conversaciones
        left = ttk.Frame(self, padding=10, style="Card.TFrame")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        header = ttk.Frame(left, style="Card.TFrame")
        header.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(header, text="Conversaciones", font=("Segoe UI", 10, "bold"), style="Card.TLabel").pack(
            side=tk.LEFT
        )
        ttk.Button(
            header,
            text="Recargar",
            command=self._controller.submit_load_conversations,
        ).pack(side=tk.RIGHT)

        self._conv_list = tk.Listbox(
            left,
            bg="#0F172A",
            fg="#F8FAFC",
            selectbackground="#3B82F6",
            borderwidth=0,
            highlightthickness=1,
            highlightcolor="#334155",
        )
        self._conv_list.pack(fill=tk.BOTH, expand=True)
        self._conv_list.bind("<<ListboxSelect>>", self._on_select_conversation)

        # Panel derecho: mensajes y envio
        right = ttk.Frame(self, padding=10, style="Card.TFrame")
        right.grid(row=0, column=1, sticky="nsew")

        msg_top = ttk.Frame(right, style="Card.TFrame")
        msg_top.pack(fill=tk.X, pady=(0, 6))
        self._conv_title_lbl = ttk.Label(
            msg_top,
            text="Seleccione una conversacion",
            font=("Segoe UI", 10, "bold"),
            style="Card.TLabel",
        )
        self._conv_title_lbl.pack(side=tk.LEFT)
        ttk.Button(msg_top, text="Marcar leidos", command=self._mark_visible_read).pack(
            side=tk.RIGHT
        )
        ttk.Button(msg_top, text="Archivos", command=self._load_files).pack(
            side=tk.RIGHT, padx=(0, 6)
        )

        self._messages_text = tk.Text(
            right,
            state=tk.DISABLED,
            wrap=tk.WORD,
            bg="#0F172A",
            fg="#F8FAFC",
            insertbackground=PALETTE["fg"],
            selectbackground=PALETTE["accent"],
            selectforeground="#FFFFFF",
            borderwidth=0,
            padx=10,
            pady=8,
        )
        self._messages_text.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        composer = ttk.Frame(right, style="Card.TFrame")
        composer.pack(fill=tk.X)
        self._draft_var = tk.StringVar()
        draft_entry = ttk.Entry(composer, textvariable=self._draft_var)
        draft_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        draft_entry.bind("<Return>", lambda _evt: self._send_message())
        ttk.Button(
            composer,
            text="Enviar",
            style="Primary.TButton",
            command=self._send_message,
        ).pack(side=tk.RIGHT)
        ttk.Button(
            composer,
            text="Adjuntar",
            command=self._attach_file,
        ).pack(side=tk.RIGHT, padx=(0, 6))

    def update_conversations(self, conversations: list[ConversationItem]) -> None:
        """Actualiza la lista lateral de conversaciones."""
        self._conversations = conversations
        self._conv_list.delete(0, tk.END)
        for conv in conversations:
            unread_badge = f" ({conv.unread_count})" if conv.unread_count > 0 else ""
            self._conv_list.insert(tk.END, f"{conv.title}{unread_badge}")

    def select_conversation_by_id(self, conversation_id: str) -> None:
        """Selecciona una conversacion por ID y solicita su historial."""
        for idx, conv in enumerate(self._conversations):
            if conv.conversation_id == conversation_id:
                self._conv_list.selection_clear(0, tk.END)
                self._conv_list.selection_set(idx)
                self._active_conversation_id = conv.conversation_id
                self._conv_title_lbl.configure(text=conv.title)
                self._controller.submit_load_messages(conv.conversation_id)
                break

    def update_messages(self, conversation_id: str, messages: list[ChatMessage]) -> None:
        """Renderiza mensajes de la conversacion activa."""
        if conversation_id != self._active_conversation_id:
            return
        self._messages = messages
        self._render_messages()

    def append_or_update_message(self, message: ChatMessage) -> None:
        """Inserta o actualiza estado de entrega/lectura de un mensaje."""
        if message.conversation_id != self._active_conversation_id:
            return
        for idx, existing in enumerate(self._messages):
            if existing.message_id == message.message_id:
                self._messages[idx] = message
                self._render_messages()
                return
        self._messages.append(message)
        self._render_messages()

    def update_message_status(self, message_id: str, status: str) -> None:
        """Actualiza el indicador DELIVERED/READ en un mensaje existente."""
        for msg in self._messages:
            if msg.message_id == message_id:
                msg.delivery_status = status
                self._render_messages()
                return

    def _render_messages(self) -> None:
        """Redibuja el historial en modo solo lectura."""
        self._messages_text.configure(state=tk.NORMAL)
        self._messages_text.delete("1.0", tk.END)
        for msg in self._messages:
            line = (
                f"[{msg.created_at_utc}] {msg.sender_name}: {msg.body} "
                f"  [{msg.delivery_status}]\n"
            )
            self._messages_text.insert(tk.END, line)
        self._messages_text.see(tk.END)
        self._messages_text.configure(state=tk.DISABLED)

    def _on_select_conversation(self, _event: tk.Event[tk.Listbox]) -> None:
        """Carga mensajes cuando el usuario elige una conversacion."""
        sel = self._conv_list.curselection()
        if not sel:
            return
        conv = self._conversations[sel[0]]
        self._active_conversation_id = conv.conversation_id
        self._conv_title_lbl.configure(text=conv.title)
        self._controller.submit_load_messages(conv.conversation_id)

    def _send_message(self) -> None:
        """Envia el borrador actual mediante el controlador no bloqueante."""
        body = self._draft_var.get().strip()
        if not body or not self._active_conversation_id:
            return
        self._draft_var.set("")
        self._controller.submit_send_message(
            conversation_id=self._active_conversation_id,
            body=body,
        )

    def _mark_visible_read(self) -> None:
        """Confirma lectura del ultimo mensaje recibido de otro participante."""
        session = self._controller.session
        my_id = session.user_id if session else ""
        for msg in reversed(self._messages):
            if msg.sender_id != my_id and msg.delivery_status != "READ":
                self._controller.submit_acknowledge(message_id=msg.message_id, status="READ")
                break

    def _attach_file(self) -> None:
        """Permite seleccionar y subir un archivo en la conversacion activa."""
        if not self._active_conversation_id:
            return
        selected = filedialog.askopenfilename(title="Seleccionar archivo para enviar")
        if not selected:
            return
        self._controller.submit_upload_file(
            conversation_id=self._active_conversation_id,
            file_path=Path(selected),
        )

    def _load_files(self) -> None:
        """Solicita el listado de archivos adjuntos de la conversacion activa."""
        if not self._active_conversation_id:
            return
        self._controller.submit_load_files(self._active_conversation_id)

    def show_files_dialog(self, files: list[FileAttachmentItem]) -> None:
        """Muestra dialogo para elegir y descargar un archivo compartido."""
        if not files:
            messagebox.showinfo("Archivos", "No hay archivos en esta conversacion.", parent=self)
            return

        dialog = tk.Toplevel(self)
        dialog.title("Archivos de la conversacion")
        dialog.geometry("520x320")
        dialog.configure(bg=PALETTE["bg"])
        listbox = tk.Listbox(
            dialog,
            bg="#0F172A",
            fg="#F8FAFC",
            selectbackground=PALETTE["accent"],
            selectforeground="#FFFFFF",
        )
        listbox.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        for item in files:
            listbox.insert(
                tk.END,
                f"{item.original_filename} ({item.size_bytes} bytes) [{item.created_at_utc}]",
            )

        def download_selected() -> None:
            sel = listbox.curselection()
            if not sel:
                return
            chosen = files[sel[0]]
            dest = filedialog.asksaveasfilename(
                title="Guardar archivo descifrado",
                initialfile=chosen.original_filename,
            )
            if dest:
                self._controller.submit_download_file(
                    file_id=chosen.file_id,
                    destination_path=Path(dest),
                )
                dialog.destroy()

        ttk.Button(
            dialog,
            text="Descargar seleccionado",
            style="Primary.TButton",
            command=download_selected,
        ).pack(pady=(0, 10))
