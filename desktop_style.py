"""Tkinter desktop presentation for the time recorder.

This module owns window sizing, colors, fonts, widget layout and ttk styling.
Application behavior and persistence stay in ``time_recorder.py``.
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import messagebox, ttk
from typing import Callable, Tuple


WINDOW_SIZE = "1060x620"
WINDOW_MIN_SIZE = (820, 500)
FONT_FAMILY = "Microsoft YaHei UI"

BACKGROUND = "#f3f0e9"
PANEL = "#fffdf8"
TEXT = "#27231f"
MUTED_TEXT = "#655f58"
ACCENT = "#386641"
ACCENT_ACTIVE = "#2d5235"
SELECTION = "#dce8d5"
SEPARATOR = "#d8d1c6"


@dataclass(frozen=True)
class DesktopActions:
    """Callbacks supplied by the application controller."""

    record: Callable[[], None]
    edit: Callable[[str], None]
    delete: Callable[[], None]
    reset: Callable[[], None]
    export: Callable[[], None]


@dataclass(frozen=True)
class DesktopWidgets:
    """Interactive widgets needed by the application controller."""

    tree: ttk.Treeview
    name_entry: ttk.Entry
    action_buttons: Tuple[ttk.Button, ...]


def _configure_theme(root: tk.Tk) -> None:
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    style.configure("App.TFrame", background=BACKGROUND)
    style.configure(
        "Panel.TFrame",
        background=PANEL,
        bordercolor=SEPARATOR,
        relief="solid",
        borderwidth=1,
    )
    style.configure(
        "Title.TLabel",
        background=BACKGROUND,
        foreground=TEXT,
        font=(FONT_FAMILY, 20, "bold"),
    )
    style.configure(
        "Body.TLabel",
        background=PANEL,
        foreground=TEXT,
        font=(FONT_FAMILY, 10),
    )
    style.configure(
        "Status.TLabel",
        background=BACKGROUND,
        foreground=ACCENT,
        font=(FONT_FAMILY, 10),
    )
    style.configure(
        "App.TEntry",
        fieldbackground="#ffffff",
        foreground=TEXT,
        padding=(9, 7),
        font=(FONT_FAMILY, 11),
    )
    style.configure(
        "Primary.TButton",
        background=ACCENT,
        foreground="#ffffff",
        borderwidth=0,
        padding=(14, 8),
        font=(FONT_FAMILY, 10, "bold"),
    )
    style.map(
        "Primary.TButton",
        background=[("active", ACCENT_ACTIVE), ("disabled", "#9ea99f")],
        foreground=[("disabled", "#e9ece9")],
    )
    style.configure(
        "Secondary.TButton",
        background="#e9e4db",
        foreground=TEXT,
        borderwidth=0,
        padding=(11, 7),
        font=(FONT_FAMILY, 9),
    )
    style.map(
        "Secondary.TButton",
        background=[("active", "#dcd5ca"), ("disabled", "#efede8")],
        foreground=[("disabled", "#99948e")],
    )
    style.configure(
        "Treeview",
        background=PANEL,
        fieldbackground=PANEL,
        foreground=TEXT,
        rowheight=29,
        borderwidth=0,
        font=(FONT_FAMILY, 9),
    )
    style.map(
        "Treeview",
        background=[("selected", SELECTION)],
        foreground=[("selected", TEXT)],
    )
    style.configure(
        "Treeview.Heading",
        background="#e8e1d6",
        foreground=MUTED_TEXT,
        relief="flat",
        padding=(8, 7),
        font=(FONT_FAMILY, 9, "bold"),
    )
    style.map("Treeview.Heading", background=[("active", "#ddd5c9")])


def build_desktop(
    root: tk.Tk,
    title_text: str,
    name_var: tk.StringVar,
    note_var: tk.StringVar,
    status_var: tk.StringVar,
    actions: DesktopActions,
) -> DesktopWidgets:
    """Build the complete desktop view and return its interactive widgets."""
    root.title(title_text)
    root.geometry(WINDOW_SIZE)
    root.minsize(*WINDOW_MIN_SIZE)
    root.configure(background=BACKGROUND)
    _configure_theme(root)

    outer = ttk.Frame(root, padding=18, style="App.TFrame")
    outer.pack(fill=tk.BOTH, expand=True)
    outer.columnconfigure(0, weight=1)
    outer.rowconfigure(3, weight=1)

    title = ttk.Label(outer, text=title_text, style="Title.TLabel")
    title.grid(row=0, column=0, sticky=tk.W, pady=(0, 14))

    controls = ttk.Frame(outer, padding=12, style="Panel.TFrame")
    controls.grid(row=1, column=0, sticky=tk.EW)
    controls.columnconfigure(1, weight=1)

    label = ttk.Label(controls, text="时间段名称：", style="Body.TLabel")
    label.grid(row=0, column=0, sticky=tk.W)
    name_entry = ttk.Entry(
        controls,
        textvariable=name_var,
        style="App.TEntry",
    )
    name_entry.grid(row=0, column=1, sticky=tk.EW, padx=(8, 12))
    name_entry.bind("<Return>", lambda _event: actions.record())

    note_label = ttk.Label(controls, text="备注：", style="Body.TLabel")
    note_label.grid(row=1, column=0, sticky=tk.W, pady=(8, 0))
    note_entry = ttk.Entry(
        controls,
        textvariable=note_var,
        style="App.TEntry",
    )
    note_entry.grid(row=1, column=1, sticky=tk.EW, padx=(8, 12), pady=(8, 0))
    note_entry.bind("<Return>", lambda _event: actions.record())

    record_button = ttk.Button(
        controls,
        text="记录当前时间",
        command=actions.record,
        style="Primary.TButton",
    )
    record_button.grid(row=0, column=2, rowspan=2, sticky=tk.NS)

    status = ttk.Label(outer, textvariable=status_var, style="Status.TLabel")
    status.grid(row=2, column=0, sticky=tk.W, pady=(12, 12))

    table_frame = ttk.Frame(outer, style="Panel.TFrame")
    table_frame.grid(row=3, column=0, sticky=tk.NSEW)
    table_frame.columnconfigure(0, weight=1)
    table_frame.rowconfigure(0, weight=1)

    columns = ("name", "start", "end", "duration", "note")
    tree = ttk.Treeview(
        table_frame,
        columns=columns,
        show="headings",
        selectmode="extended",
    )
    tree.heading("name", text="名称")
    tree.heading("start", text="开始时间")
    tree.heading("end", text="结束时间")
    tree.heading("duration", text="时长")
    tree.heading("note", text="备注")
    tree.column("name", width=170, minwidth=110)
    tree.column("start", width=170, minwidth=150, anchor=tk.CENTER)
    tree.column("end", width=170, minwidth=150, anchor=tk.CENTER)
    tree.column("duration", width=100, minwidth=90, anchor=tk.CENTER)
    tree.column("note", width=270, minwidth=120)
    tree.grid(row=0, column=0, sticky=tk.NSEW)

    def edit_double_clicked_row(event: tk.Event) -> str:
        item_id = tree.identify_row(event.y)
        if item_id:
            tree.selection_set(item_id)
            actions.edit(item_id)
        return "break"

    tree.bind("<Double-1>", edit_double_clicked_row)

    scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=tree.yview)
    scrollbar.grid(row=0, column=1, sticky=tk.NS)
    tree.configure(yscrollcommand=scrollbar.set)

    actions_frame = ttk.Frame(outer, style="App.TFrame")
    actions_frame.grid(row=4, column=0, sticky=tk.EW, pady=(12, 0))
    delete_button = ttk.Button(
        actions_frame,
        text="删除选中记录",
        command=actions.delete,
        style="Secondary.TButton",
    )
    delete_button.pack(side=tk.LEFT)
    reset_button = ttk.Button(
        actions_frame,
        text="重新设置起点",
        command=actions.reset,
        style="Secondary.TButton",
    )
    reset_button.pack(side=tk.LEFT, padx=8)
    export_button = ttk.Button(
        actions_frame,
        text="导出 CSV",
        command=actions.export,
        style="Secondary.TButton",
    )
    export_button.pack(side=tk.RIGHT)

    name_entry.focus_set()
    return DesktopWidgets(
        tree=tree,
        name_entry=name_entry,
        action_buttons=(record_button, delete_button, reset_button, export_button),
    )


def open_edit_dialog(
    root: tk.Tk,
    *,
    name: str,
    start_time: str,
    end_time: str,
    note: str,
    save: Callable[[str, str, str, str], None],
) -> None:
    """Open a modal editor for one time record."""
    dialog = tk.Toplevel(root)
    dialog.title("修改时间记录")
    dialog.resizable(False, False)
    dialog.configure(background=BACKGROUND)
    dialog.transient(root)

    name_var = tk.StringVar(value=name)
    start_var = tk.StringVar(value=start_time)
    end_var = tk.StringVar(value=end_time)

    panel = ttk.Frame(dialog, padding=18, style="Panel.TFrame")
    panel.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)
    panel.columnconfigure(1, weight=1)

    fields = (
        ("名称：", name_var),
        ("开始时间：", start_var),
        ("结束时间：", end_var),
    )
    entries = []
    for row_index, (label_text, variable) in enumerate(fields):
        ttk.Label(panel, text=label_text, style="Body.TLabel").grid(
            row=row_index,
            column=0,
            sticky=tk.W,
            pady=(0, 10),
        )
        entry = ttk.Entry(panel, textvariable=variable, style="App.TEntry", width=42)
        entry.grid(
            row=row_index,
            column=1,
            sticky=tk.EW,
            pady=(0, 10),
        )
        entries.append(entry)

    hint = ttk.Label(
        panel,
        text="时间格式：2026-06-24 09:30:00",
        style="Body.TLabel",
    )
    hint.grid(row=3, column=1, sticky=tk.W, pady=(0, 10))

    ttk.Label(panel, text="备注：", style="Body.TLabel").grid(
        row=4,
        column=0,
        sticky=tk.NW,
    )
    note_text = tk.Text(
        panel,
        width=42,
        height=6,
        wrap=tk.WORD,
        background="#ffffff",
        foreground=TEXT,
        insertbackground=TEXT,
        relief=tk.SOLID,
        borderwidth=1,
        font=(FONT_FAMILY, 10),
    )
    note_text.grid(row=4, column=1, sticky=tk.EW)
    note_text.insert("1.0", note)

    buttons = ttk.Frame(panel, style="Panel.TFrame")
    buttons.grid(row=5, column=0, columnspan=2, sticky=tk.E, pady=(16, 0))

    def save_and_close() -> None:
        try:
            save(
                name_var.get(),
                start_var.get(),
                end_var.get(),
                note_text.get("1.0", "end-1c"),
            )
        except ValueError as error:
            messagebox.showwarning("修改时间记录", str(error), parent=dialog)
            return
        dialog.destroy()

    ttk.Button(
        buttons,
        text="取消",
        command=dialog.destroy,
        style="Secondary.TButton",
    ).pack(side=tk.LEFT, padx=(0, 8))
    ttk.Button(
        buttons,
        text="保存修改",
        command=save_and_close,
        style="Primary.TButton",
    ).pack(side=tk.LEFT)

    dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
    dialog.bind("<Escape>", lambda _event: dialog.destroy())
    dialog.update_idletasks()
    x = root.winfo_rootx() + max(0, (root.winfo_width() - dialog.winfo_width()) // 2)
    y = root.winfo_rooty() + max(0, (root.winfo_height() - dialog.winfo_height()) // 2)
    dialog.geometry("+{}+{}".format(x, y))
    dialog.grab_set()
    entries[0].focus_set()
    entries[0].selection_range(0, tk.END)
    dialog.wait_window()
