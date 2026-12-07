"""Paleta visual y estilos ttk consistentes entre Windows y Linux."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

PALETTE: dict[str, str] = {
    "bg": "#0F172A",
    "surface": "#1E293B",
    "surface_alt": "#263449",
    "fg": "#F8FAFC",
    "muted": "#94A3B8",
    "accent": "#3B82F6",
    "accent_hover": "#2563EB",
    "success": "#22C55E",
    "warning": "#F59E0B",
    "danger": "#EF4444",
    "border": "#334155",
}


def apply_dark_theme(root: tk.Misc) -> None:
    """Configura estilos ttk adaptados para legibilidad multiplataforma."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    style.configure(".", background=PALETTE["bg"], foreground=PALETTE["fg"], font=("Segoe UI", 10))
    style.configure("TFrame", background=PALETTE["bg"])
    style.configure("Card.TFrame", background=PALETTE["surface"])
    style.configure("TLabel", background=PALETTE["bg"], foreground=PALETTE["fg"])
    style.configure("Card.TLabel", background=PALETTE["surface"], foreground=PALETTE["fg"])
    style.configure("Muted.TLabel", background=PALETTE["surface"], foreground=PALETTE["muted"])
    style.configure("Error.TLabel", background=PALETTE["surface"], foreground=PALETTE["danger"])
    style.configure("Success.TLabel", background=PALETTE["surface"], foreground=PALETTE["success"])

    style.configure(
        "TButton",
        background=PALETTE["surface_alt"],
        foreground=PALETTE["fg"],
        padding=(10, 6),
        borderwidth=0,
    )
    style.map("TButton", background=[("active", PALETTE["border"])])

    style.configure(
        "Primary.TButton",
        background=PALETTE["accent"],
        foreground="#FFFFFF",
        padding=(12, 7),
        borderwidth=0,
    )
    style.map("Primary.TButton", background=[("active", PALETTE["accent_hover"])])

    style.configure(
        "Danger.TButton",
        background=PALETTE["danger"],
        foreground="#FFFFFF",
        padding=(10, 6),
        borderwidth=0,
    )

    style.configure("TNotebook", background=PALETTE["bg"], borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        background=PALETTE["surface_alt"],
        foreground=PALETTE["fg"],
        padding=(14, 7),
    )
    style.map("TNotebook.Tab", background=[("selected", PALETTE["accent"])])
