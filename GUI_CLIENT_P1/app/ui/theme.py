"""Paleta visual y estilos ttk consistentes entre Windows y Linux."""

from __future__ import annotations

from contextlib import suppress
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
    "danger_hover": "#DC2626",
    "border": "#334155",
    "input_bg": "#0B1220",
    "input_fg": "#F8FAFC",
    "input_border": "#475569",
    "input_focus": "#3B82F6",
    "input_disabled_bg": "#1E293B",
    "input_disabled_fg": "#64748B",
}


def apply_dark_theme(root: tk.Misc) -> None:
    """Configura estilos ttk y widgets clasicos adaptados para legibilidad multiplataforma."""
    with suppress(tk.TclError):
        root.configure(background=PALETTE["bg"])  # type: ignore[call-arg]

    option_defaults = {
        "*Entry.background": PALETTE["input_bg"],
        "*Entry.foreground": PALETTE["input_fg"],
        "*Entry.insertBackground": PALETTE["input_fg"],
        "*Entry.selectBackground": PALETTE["accent"],
        "*Entry.selectForeground": "#FFFFFF",
        "*Text.background": PALETTE["input_bg"],
        "*Text.foreground": PALETTE["input_fg"],
        "*Text.insertBackground": PALETTE["input_fg"],
        "*Text.selectBackground": PALETTE["accent"],
        "*Text.selectForeground": "#FFFFFF",
        "*Listbox.background": PALETTE["bg"],
        "*Listbox.foreground": PALETTE["fg"],
        "*Listbox.selectBackground": PALETTE["accent"],
        "*Listbox.selectForeground": "#FFFFFF",
    }
    for pattern, value in option_defaults.items():
        with suppress(tk.TclError):
            root.option_add(pattern, value)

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
        "TEntry",
        fieldbackground=PALETTE["input_bg"],
        foreground=PALETTE["input_fg"],
        insertcolor=PALETTE["input_fg"],
        bordercolor=PALETTE["input_border"],
        lightcolor=PALETTE["input_border"],
        darkcolor=PALETTE["input_border"],
        selectbackground=PALETTE["accent"],
        selectforeground="#FFFFFF",
        padding=(8, 6),
    )
    style.map(
        "TEntry",
        fieldbackground=[
            ("disabled", PALETTE["input_disabled_bg"]),
            ("readonly", PALETTE["surface"]),
            ("focus", PALETTE["input_bg"]),
        ],
        foreground=[
            ("disabled", PALETTE["input_disabled_fg"]),
            ("readonly", PALETTE["fg"]),
            ("focus", PALETTE["input_fg"]),
        ],
        bordercolor=[("focus", PALETTE["input_focus"])],
        lightcolor=[("focus", PALETTE["input_focus"])],
        darkcolor=[("focus", PALETTE["input_focus"])],
    )

    style.configure(
        "TCombobox",
        fieldbackground=PALETTE["input_bg"],
        background=PALETTE["surface_alt"],
        foreground=PALETTE["input_fg"],
        arrowcolor=PALETTE["fg"],
        bordercolor=PALETTE["input_border"],
        selectbackground=PALETTE["accent"],
        selectforeground="#FFFFFF",
        padding=(8, 5),
    )
    style.map(
        "TCombobox",
        fieldbackground=[
            ("readonly", PALETTE["input_bg"]),
            ("disabled", PALETTE["input_disabled_bg"]),
        ],
        foreground=[
            ("readonly", PALETTE["input_fg"]),
            ("disabled", PALETTE["input_disabled_fg"]),
        ],
        bordercolor=[("focus", PALETTE["input_focus"])],
    )

    style.configure(
        "TCheckbutton",
        background=PALETTE["surface"],
        foreground=PALETTE["fg"],
        indicatorcolor=PALETTE["input_bg"],
        indicatormargin=(0, 2, 6, 2),
    )
    style.map(
        "TCheckbutton",
        background=[("active", PALETTE["surface"])],
        foreground=[("disabled", PALETTE["input_disabled_fg"])],
        indicatorcolor=[("selected", PALETTE["accent"]), ("!selected", PALETTE["input_bg"])],
    )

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
    style.map("Danger.TButton", background=[("active", PALETTE["danger_hover"])])

    style.configure("TNotebook", background=PALETTE["bg"], borderwidth=0)
    style.configure(
        "TNotebook.Tab",
        background=PALETTE["surface_alt"],
        foreground=PALETTE["fg"],
        padding=(14, 7),
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", PALETTE["accent"])],
        foreground=[("selected", "#FFFFFF")],
    )
