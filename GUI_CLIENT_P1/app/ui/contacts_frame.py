"""Panel de gestion de contactos, busqueda de usuarios y bloqueos."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from app.controller.app_controller import AppController
from app.models.schemas import ContactItem


class ContactsFrame(ttk.Frame):
    """Permite buscar usuarios, agregar/eliminar contactos, bloquear e iniciar chat."""

    def __init__(self, parent: tk.Misc, controller: AppController) -> None:
        """Construye listas de busqueda, contactos y usuarios bloqueados."""
        super().__init__(parent, padding=10)
        self._controller = controller
        self._search_items: list[ContactItem] = []
        self._contact_items: list[ContactItem] = []
        self._blocked_items: list[ContactItem] = []

        search_box = ttk.Frame(self, padding=8, style="Card.TFrame")
        search_box.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(search_box, text="Buscar usuarios:", style="Card.TLabel").pack(side=tk.LEFT)
        self._query_var = tk.StringVar()
        entry = ttk.Entry(search_box, textvariable=self._query_var, width=28)
        entry.pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        entry.bind("<Return>", lambda _evt: self._search())
        ttk.Button(search_box, text="Buscar", style="Primary.TButton", command=self._search).pack(
            side=tk.LEFT
        )
        ttk.Button(search_box, text="Actualizar", command=self._controller.submit_refresh_contacts).pack(
            side=tk.LEFT, padx=(6, 0)
        )

        columns = ttk.Frame(self)
        columns.pack(fill=tk.BOTH, expand=True)
        columns.columnconfigure(0, weight=1)
        columns.columnconfigure(1, weight=1)
        columns.columnconfigure(2, weight=1)
        columns.rowconfigure(0, weight=1)

        # Resultados de busqueda
        self._search_list = self._build_column(
            columns,
            col=0,
            title="Resultados de busqueda",
            buttons=[("Agregar contacto", self._add_selected_search)],
        )
        # Contactos
        self._contacts_list = self._build_column(
            columns,
            col=1,
            title="Mis contactos",
            buttons=[
                ("Chatear", self._chat_selected_contact),
                ("Eliminar", self._remove_selected_contact),
                ("Bloquear", self._block_selected_contact),
            ],
        )
        # Bloqueados
        self._blocked_list = self._build_column(
            columns,
            col=2,
            title="Usuarios bloqueados",
            buttons=[("Desbloquear", self._unblock_selected)],
        )

    def _build_column(
        self,
        parent: ttk.Frame,
        *,
        col: int,
        title: str,
        buttons: list[tuple[str, object]],
    ) -> tk.Listbox:
        """Crea una columna con titulo, Listbox y botones de accion."""
        frame = ttk.Frame(parent, padding=10, style="Card.TFrame")
        frame.grid(row=0, column=col, sticky="nsew", padx=4)
        ttk.Label(frame, text=title, font=("Segoe UI", 10, "bold"), style="Card.TLabel").pack(
            anchor=tk.W, pady=(0, 6)
        )
        listbox = tk.Listbox(
            frame,
            bg="#0F172A",
            fg="#F8FAFC",
            selectbackground="#3B82F6",
            borderwidth=0,
            highlightthickness=1,
            highlightcolor="#334155",
        )
        listbox.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
        btn_row = ttk.Frame(frame, style="Card.TFrame")
        btn_row.pack(fill=tk.X)
        for label, cmd in buttons:
            ttk.Button(btn_row, text=label, command=cmd).pack(side=tk.LEFT, padx=(0, 6))
        return listbox

    def update_search_results(self, users: list[ContactItem]) -> None:
        """Actualiza la lista de resultados de busqueda."""
        self._search_items = users
        self._search_list.delete(0, tk.END)
        for item in users:
            self._search_list.insert(tk.END, f"{item.display_name} (@{item.username})")

    def update_contacts(
        self,
        contacts: list[ContactItem],
        blocked: list[ContactItem],
    ) -> None:
        """Actualiza listas de contactos y usuarios bloqueados."""
        self._contact_items = contacts
        self._contacts_list.delete(0, tk.END)
        for item in contacts:
            self._contacts_list.insert(tk.END, f"{item.display_name} (@{item.username})")

        self._blocked_items = blocked
        self._blocked_list.delete(0, tk.END)
        for item in blocked:
            self._blocked_list.insert(tk.END, f"{item.display_name} (@{item.username})")

    def _search(self) -> None:
        query = self._query_var.get().strip()
        if query:
            self._controller.submit_search_users(query)

    def _add_selected_search(self) -> None:
        sel = self._search_list.curselection()
        if sel:
            self._controller.submit_add_contact(self._search_items[sel[0]].user_id)

    def _chat_selected_contact(self) -> None:
        sel = self._contacts_list.curselection()
        if sel:
            contact = self._contact_items[sel[0]]
            self._controller.submit_create_conversation(
                participant_id=contact.user_id,
                title=contact.display_name or contact.username,
            )

    def _remove_selected_contact(self) -> None:
        sel = self._contacts_list.curselection()
        if sel:
            self._controller.submit_remove_contact(self._contact_items[sel[0]].user_id)

    def _block_selected_contact(self) -> None:
        sel = self._contacts_list.curselection()
        if sel:
            self._controller.submit_block_user(self._contact_items[sel[0]].user_id)

    def _unblock_selected(self) -> None:
        sel = self._blocked_list.curselection()
        if sel:
            self._controller.submit_unblock_user(self._blocked_items[sel[0]].user_id)
