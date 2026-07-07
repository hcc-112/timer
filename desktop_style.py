"""Tkinter desktop presentation for the time recorder.

This module owns window sizing, colors, fonts, widget layout and styling.
Application behavior and persistence stay in ``time_recorder.py``.
"""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from tkinter import messagebox, ttk
from typing import Callable, Sequence, Tuple


WINDOW_SIZE = "980x620"
NARROW_CONTROLS_WIDTH = 760
FONT_FAMILY = "Microsoft YaHei"

# Soft utility palette colors
BACKGROUND = "#F6F8FB"       # Quiet app background
PANEL = "#FFFFFF"            # White for inputs and table cell backgrounds
TEXT = "#111827"             # Near-black text
MUTED_TEXT = "#4B5563"       # Dark grey for secondary text
ACCENT = "#2563EB"           # Primary blue
ACCENT_SOFT = "#DBEAFE"      # Secondary blue fill
DANGER = "#DC2626"           # Delete action
BORDER = "#BFDBFE"           # Button border
SEPARATOR = "#E5E7EB"        # Neutral separators
# Preset colors keep the UI simple and make stored values predictable; a free
# color picker would add little value for quick click-based records.
TAG_COLORS = (
    ("蓝", "#DBEAFE"),
    ("绿", "#DCFCE7"),
    ("黄", "#FEF9C3"),
    ("粉", "#FCE7F3"),
    ("橙", "#FFEDD5"),
    ("灰", "#E5E7EB"),
)


@dataclass(frozen=True)
class DesktopActions:
    """Callbacks supplied by the application controller."""

    record: Callable[[], None]
    edit: Callable[[str], None]
    delete: Callable[[], None]
    reset: Callable[[], None]
    export: Callable[[], None]
    previous_day: Callable[[], None]
    next_day: Callable[[], None]
    today: Callable[[], None]


@dataclass(frozen=True)
class DesktopWidgets:
    """Interactive widgets needed by the application controller."""

    tree: ttk.Treeview
    scrollbar: ttk.Scrollbar
    name_entry: BrutalistEntry
    tag_entry: BrutalistEntry
    tag_list_frame: tk.Frame
    date_label: tk.Label
    stats_canvas: tk.Canvas
    stats_list_frame: tk.Frame
    action_buttons: Tuple[BrutalistButton, ...]


class BrutalistButton(tk.Frame):
    """A light button wrapper with consistent border and subtle press feedback."""
    def __init__(
        self,
        parent,
        text: str,
        command: Callable[[], None],
        bg: str,
        fg: str = "#000000",
        font: tuple = (FONT_FAMILY, 10, "bold"),
        shadow_offset: int = 1,
        **kwargs,
    ) -> None:
        parent_bg = parent.cget("bg") if hasattr(parent, "cget") else BACKGROUND
        super().__init__(parent, bg=parent_bg, highlightbackground=BORDER, highlightthickness=1, bd=0, **kwargs)
        self.bg = bg
        self.fg = fg
        self.shadow_offset = shadow_offset
        
        self.btn = tk.Button(
            self,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=bg,
            activeforeground=fg,
            font=font,
            bd=0,
            highlightthickness=0,
            relief="flat",
            padx=12,
            pady=5,
        )
        self.btn.pack(fill=tk.BOTH, expand=True, padx=(0, shadow_offset), pady=(0, shadow_offset))
        
        # Click physical animations
        self.btn.bind("<ButtonPress-1>", self._on_press)
        self.btn.bind("<ButtonRelease-1>", self._on_release)
        self.btn.bind("<Enter>", self._on_enter)
        self.btn.bind("<Leave>", self._on_leave)

    def _on_enter(self, event) -> None:
        if self.btn.cget("state") != "disabled":
            self.btn.config(cursor="hand2", bg=self._hover_bg())

    def _on_leave(self, event) -> None:
        if self.btn.cget("state") != "disabled":
            self.btn.config(bg=self.bg)

    def _on_press(self, event) -> None:
        if self.btn.cget("state") != "disabled":
            self.btn.pack_configure(padx=(self.shadow_offset, 0), pady=(self.shadow_offset, 0))

    def _on_release(self, event) -> None:
        if self.btn.cget("state") != "disabled":
            self.btn.pack_configure(padx=(0, self.shadow_offset), pady=(0, self.shadow_offset))

    def state(self, state_list: list[str]) -> None:
        """Controller compatibility method to set active/disabled state."""
        if "disabled" in state_list:
            self.btn.config(state="disabled", bg="#F3F4F6", fg="#9CA3AF")
        elif "!disabled" in state_list:
            self.btn.config(state="normal", bg=self.bg, fg=self.fg)

    def _hover_bg(self) -> str:
        if self.bg == ACCENT:
            return "#1D4ED8"
        if self.bg == DANGER:
            return "#B91C1C"
        if self.bg == PANEL:
            return "#F8FAFC"
        return "#BFDBFE"

    def config(self, *args, **kwargs):
        return self.btn.config(*args, **kwargs)

    def configure(self, *args, **kwargs):
        return self.btn.configure(*args, **kwargs)


class BrutalistEntry(tk.Frame):
    """An input field styled with a clean, light-gray border."""
    def __init__(
        self,
        parent,
        textvariable: tk.StringVar,
        bg: str = "#FFFFFF",
        fg: str = "#000000",
        font: tuple = (FONT_FAMILY, 10),
        shadow_offset: int = 0,
        **kwargs,
    ) -> None:
        parent_bg = parent.cget("bg") if hasattr(parent, "cget") else "#FDFBF7"
        super().__init__(parent, bg=parent_bg, **kwargs)
        self.entry = tk.Entry(
            self,
            textvariable=textvariable,
            bg=bg,
            fg=fg,
            insertbackground=fg,
            font=font,
            bd=0,
            highlightbackground="#D1D5DB",
            highlightcolor="#3B82F6",
            highlightthickness=1,
            relief="flat",
        )
        self.entry.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)

    def focus_set(self) -> None:
        self.entry.focus_set()

    def bind(self, sequence, func, add=None):
        return self.entry.bind(sequence, func, add)

    def selection_range(self, start, end) -> None:
        self.entry.selection_range(start, end)


class BrutalistText(tk.Frame):
    """A multiline text area styled with a clean, light-gray border."""
    def __init__(
        self,
        parent,
        width: int = 42,
        height: int = 6,
        bg: str = "#FFFFFF",
        fg: str = "#000000",
        font: tuple = (FONT_FAMILY, 10),
        shadow_offset: int = 0,
        **kwargs,
    ) -> None:
        parent_bg = parent.cget("bg") if hasattr(parent, "cget") else "#FDFBF7"
        super().__init__(parent, bg=parent_bg, **kwargs)
        self.text = tk.Text(
            self,
            width=width,
            height=height,
            wrap=tk.WORD,
            bg=bg,
            fg=fg,
            insertbackground=fg,
            font=font,
            bd=0,
            highlightbackground="#D1D5DB",
            highlightcolor="#3B82F6",
            highlightthickness=1,
            relief="flat",
        )
        self.text.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)

    def insert(self, index, chars, *args) -> None:
        self.text.insert(index, chars, *args)

    def get(self, index1, index2=None):
        return self.text.get(index1, index2)


def _build_color_picker(
    parent: tk.Widget,
    color_var: tk.StringVar,
    colors: Sequence[tuple[str, str]] = TAG_COLORS,
) -> tk.Frame:
    """Create the small shared swatch picker used by the main form and editor."""
    picker = tk.Frame(parent, bg=BACKGROUND)
    buttons = []

    def refresh_selection(*_args) -> None:
        current_color = color_var.get() or colors[0][1]
        for button in buttons:
            selected = button.color == current_color
            button.config(
                relief="solid" if selected else "flat",
                bd=1 if selected else 0,
                text="✓" if selected else "",
            )

    def choose(color: str) -> None:
        color_var.set(color)
        refresh_selection()

    for label, color in colors:
        button = tk.Button(
            picker,
            text="",
            width=2,
            bg=color,
            activebackground=color,
            bd=0,
            relief="flat",
            highlightbackground="#9CA3AF",
            highlightthickness=1,
            cursor="hand2",
            command=lambda value=color: choose(value),
        )
        button.color = color
        button.pack(side=tk.LEFT, padx=(0, 6))
        buttons.append(button)

    color_var.trace_add("write", refresh_selection)
    refresh_selection()
    return picker


def _configure_theme(root: tk.Tk) -> None:
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")

    # Treeview styles using clean Neo-Brutalist choices
    style.configure(
        "Treeview",
        background=PANEL,
        fieldbackground=PANEL,
        foreground=TEXT,
        rowheight=31,
        borderwidth=0,
        font=(FONT_FAMILY, 10),
    )
    style.map(
        "Treeview",
        background=[("selected", "#E5E7EB")],
        foreground=[("selected", "#000000")],
    )
    style.configure(
        "Treeview.Heading",
        background="#F8FAFC",
        foreground=TEXT,
        relief="flat",
        borderwidth=1,
        padding=(8, 8),
        font=(FONT_FAMILY, 10, "bold"),
    )
    style.map("Treeview.Heading", background=[("active", "#EEF2F7")])

    # Scrollbar customization to make it flat and black-bordered
    style.configure(
        "Vertical.TScrollbar",
        gripcount=0,
        background="#E5E7EB",
        troughcolor=BACKGROUND,
        bordercolor="#CBD5E1",
        arrowcolor="#64748B",
        lightcolor="#E5E7EB",
        darkcolor="#E5E7EB",
    )


def build_desktop(
    root: tk.Tk,
    title_text: str,
    name_var: tk.StringVar,
    tag_var: tk.StringVar,
    tag_color_var: tk.StringVar,
    note_var: tk.StringVar,
    status_var: tk.StringVar,
    actions: DesktopActions,
) -> DesktopWidgets:
    """Build the complete desktop view and return its interactive widgets."""
    root.title(title_text)
    root.geometry(WINDOW_SIZE)
    root.configure(background=BACKGROUND)
    
    _configure_theme(root)

    outer = tk.Frame(root, bg=BACKGROUND)
    outer.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 8))
    outer.columnconfigure(0, weight=1)
    outer.rowconfigure(1, weight=1)

    controls = tk.Frame(
        outer,
        bg=PANEL,
        highlightbackground="#E2E8F0",
        highlightthickness=1,
        bd=0,
    )
    controls.grid(row=0, column=0, sticky=tk.EW, pady=(0, 10))
    controls.columnconfigure(1, weight=1)
    controls.columnconfigure(3, weight=1)

    # Row 1: Time Interval Name
    label = tk.Label(
        controls,
        text="事项：",
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    )
    label.grid(row=0, column=0, sticky=tk.W, pady=(14, 5), padx=(18, 0))
    
    name_entry = BrutalistEntry(
        controls,
        textvariable=name_var,
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10),
    )
    name_entry.grid(row=0, column=1, sticky=tk.EW, padx=(12, 18), pady=(14, 5), ipady=2)
    name_entry.bind("<Return>", lambda _event: actions.record())

    tag_label = tk.Label(
        controls,
        text="标签：",
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    )
    tag_label.grid(row=0, column=2, sticky=tk.W, pady=(14, 5), padx=(0, 0))

    tag_entry = BrutalistEntry(
        controls,
        textvariable=tag_var,
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10),
    )
    tag_entry.grid(row=0, column=3, sticky=tk.EW, padx=(12, 18), pady=(14, 5), ipady=2)
    tag_entry.bind("<Return>", lambda _event: actions.record())

    # Row 2: Notes/Remarks
    note_label = tk.Label(
        controls,
        text="备注：",
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    )
    note_label.grid(row=1, column=0, sticky=tk.W, pady=(5, 5), padx=(18, 0))
    
    note_entry = BrutalistEntry(
        controls,
        textvariable=note_var,
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10),
    )
    note_entry.grid(row=1, column=1, sticky=tk.EW, padx=(12, 18), pady=(5, 5), ipady=2)
    note_entry.bind("<Return>", lambda _event: actions.record())

    color_label = tk.Label(
        controls,
        text="颜色：",
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    )
    color_label.grid(row=1, column=2, sticky=tk.W, pady=(5, 5), padx=(0, 0))

    color_picker = _build_color_picker(controls, tag_color_var)
    color_picker.configure(bg=PANEL)
    color_picker.grid(row=1, column=3, sticky=tk.W, padx=(12, 18), pady=(5, 5))

    saved_tag_label = tk.Label(
        controls,
        text="已用标签：",
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    )
    saved_tag_label.grid(row=2, column=0, sticky=tk.NW, pady=(5, 14), padx=(18, 0))

    tag_list_frame = tk.Frame(controls, bg=PANEL)
    tag_list_frame.grid(row=2, column=1, columnspan=3, sticky=tk.EW, padx=(12, 18), pady=(5, 14))

    reset_button = BrutalistButton(
        controls,
        text="重新设置起点",
        command=actions.reset,
        bg=ACCENT_SOFT,
        fg=ACCENT,
        font=(FONT_FAMILY, 9, "bold"),
    )

    # Primary record action
    record_button = BrutalistButton(
        controls,
        text="记录当前时间",
        command=actions.record,
        bg=ACCENT,
        fg="#FFFFFF",
        font=(FONT_FAMILY, 10, "bold"),
    )
    controls_layout = {"narrow": None}

    def apply_controls_layout(is_narrow: bool) -> None:
        if controls_layout["narrow"] == is_narrow:
            return
        controls_layout["narrow"] = is_narrow

        for column in range(5):
            controls.columnconfigure(column, weight=0, minsize=0)

        if is_narrow:
            controls.columnconfigure(1, weight=1)
            label.grid_configure(row=0, column=0, pady=(12, 5), padx=(18, 0))
            name_entry.grid_configure(row=0, column=1, columnspan=1, padx=(12, 18), pady=(12, 5))
            note_label.grid_configure(row=1, column=0, pady=(5, 5), padx=(18, 0))
            note_entry.grid_configure(row=1, column=1, columnspan=1, padx=(12, 18), pady=(5, 5))
            tag_label.grid_configure(row=2, column=0, pady=(5, 5), padx=(18, 0))
            tag_entry.grid_configure(row=2, column=1, columnspan=1, padx=(12, 18), pady=(5, 5))
            color_label.grid_configure(row=3, column=0, pady=(5, 5), padx=(18, 0))
            color_picker.grid_configure(row=3, column=1, sticky=tk.W, padx=(12, 18), pady=(5, 5))
            saved_tag_label.grid_configure(row=4, column=0, sticky=tk.NW, pady=(5, 10), padx=(18, 0))
            tag_list_frame.grid_configure(row=4, column=1, columnspan=1, sticky=tk.EW, padx=(12, 18), pady=(5, 10))
            reset_button.grid_configure(
                row=5,
                column=0,
                columnspan=2,
                rowspan=1,
                sticky=tk.EW,
                padx=18,
                pady=(0, 8),
            )
            record_button.grid_configure(
                row=6,
                column=0,
                columnspan=2,
                rowspan=1,
                sticky=tk.EW,
                padx=18,
                pady=(0, 14),
            )
            return

        controls.columnconfigure(1, weight=1)
        controls.columnconfigure(3, weight=1)
        controls.columnconfigure(4, minsize=166)
        label.grid_configure(row=0, column=0, pady=(14, 5), padx=(18, 0))
        name_entry.grid_configure(row=0, column=1, columnspan=1, padx=(12, 18), pady=(14, 5))
        tag_label.grid_configure(row=0, column=2, pady=(14, 5), padx=(0, 0))
        tag_entry.grid_configure(row=0, column=3, columnspan=1, padx=(12, 18), pady=(14, 5))
        note_label.grid_configure(row=1, column=0, pady=(5, 5), padx=(18, 0))
        note_entry.grid_configure(row=1, column=1, columnspan=1, padx=(12, 18), pady=(5, 5))
        color_label.grid_configure(row=1, column=2, pady=(5, 5), padx=(0, 0))
        color_picker.grid_configure(row=1, column=3, sticky=tk.W, padx=(12, 18), pady=(5, 5))
        saved_tag_label.grid_configure(row=2, column=0, sticky=tk.NW, pady=(5, 14), padx=(18, 0))
        tag_list_frame.grid_configure(row=2, column=1, columnspan=3, sticky=tk.EW, padx=(12, 18), pady=(5, 14))
        reset_button.grid_configure(
            row=0,
            column=4,
            columnspan=1,
            rowspan=1,
            sticky=tk.NSEW,
            padx=(0, 14),
            pady=(14, 5),
        )
        record_button.grid_configure(
            row=1,
            column=4,
            columnspan=1,
            rowspan=2,
            sticky=tk.NSEW,
            padx=(0, 14),
            pady=(5, 14),
        )

    def update_controls_layout(event=None) -> None:
        width = event.width if event is not None else controls.winfo_width()
        if width <= 1:
            root.after(50, update_controls_layout)
            return
        apply_controls_layout(width < NARROW_CONTROLS_WIDTH)

    controls.bind("<Configure>", update_controls_layout)
    root.after_idle(update_controls_layout)

    content = tk.Frame(outer, bg=BACKGROUND)
    content.grid(row=1, column=0, sticky=tk.NSEW)
    content.columnconfigure(0, weight=1)
    content.columnconfigure(1, minsize=176)
    content.rowconfigure(0, weight=1)

    main_panel = tk.Frame(content, bg=BACKGROUND)
    main_panel.grid(row=0, column=0, sticky=tk.NSEW, padx=(0, 10))
    main_panel.columnconfigure(0, weight=1)
    main_panel.rowconfigure(2, weight=1)

    status = tk.Label(
        main_panel,
        textvariable=status_var,
        bg=BACKGROUND,
        fg=MUTED_TEXT,
        font=(FONT_FAMILY, 9),
        anchor=tk.W,
        justify=tk.LEFT,
    )
    status.grid(row=0, column=0, sticky=tk.EW, padx=4, pady=(0, 8))

    def update_status_wrap(event: tk.Event) -> None:
        status.configure(wraplength=max(240, event.width - 4))

    main_panel.bind("<Configure>", update_status_wrap)

    date_nav = tk.Frame(main_panel, bg=BACKGROUND)
    date_nav.grid(row=1, column=0, sticky=tk.EW, pady=(0, 10))

    prev_day_button = BrutalistButton(
        date_nav,
        text="前一天",
        command=actions.previous_day,
        bg=PANEL,
        fg=ACCENT,
        font=(FONT_FAMILY, 9, "bold"),
    )
    prev_day_button.pack(side=tk.LEFT)

    today_button = BrutalistButton(
        date_nav,
        text="今天",
        command=actions.today,
        bg=ACCENT_SOFT,
        fg=ACCENT,
        font=(FONT_FAMILY, 9, "bold"),
    )
    today_button.pack(side=tk.LEFT, padx=6)

    next_day_button = BrutalistButton(
        date_nav,
        text="后一天",
        command=actions.next_day,
        bg=PANEL,
        fg=ACCENT,
        font=(FONT_FAMILY, 9, "bold"),
    )
    next_day_button.pack(side=tk.LEFT)

    view_mode = {"current": "table"}

    def toggle_history_view() -> None:
        if view_mode["current"] == "table":
            view_mode["current"] = "chart"
            table_frame.grid_forget()
            stats_frame.grid(row=2, column=0, sticky=tk.NSEW)
            view_button.configure(text="表格")
            return

        view_mode["current"] = "table"
        stats_frame.grid_forget()
        table_frame.grid(row=2, column=0, sticky=tk.NSEW)
        view_button.configure(text="饼图")

    date_label = tk.Label(
        date_nav,
        text="",
        bg=BACKGROUND,
        fg=TEXT,
        font=(FONT_FAMILY, 12, "bold"),
        anchor=tk.CENTER,
    )
    date_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

    view_button = BrutalistButton(
        date_nav,
        text="饼图",
        command=toggle_history_view,
        bg=PANEL,
        fg=ACCENT,
        font=(FONT_FAMILY, 9, "bold"),
    )
    view_button.pack(side=tk.RIGHT)

    table_frame = tk.Frame(
        main_panel,
        bg=PANEL,
        highlightbackground="#E2E8F0",
        highlightthickness=1,
        bd=0,
    )
    table_frame.grid(row=2, column=0, sticky=tk.NSEW)
    table_frame.columnconfigure(0, weight=1)
    table_frame.rowconfigure(0, weight=1)

    columns = ("tag", "name", "start", "end", "duration", "note")
    tree = ttk.Treeview(
        table_frame,
        columns=columns,
        show="headings",
        selectmode="extended",
    )
    tree.heading("name", text="名称")
    tree.heading("tag", text="标签")
    tree.heading("start", text="开始时间")
    tree.heading("end", text="结束时间")
    tree.heading("duration", text="时长")
    tree.heading("note", text="备注")
    tree.column("name", width=176, minwidth=120)
    tree.column("tag", width=112, minwidth=76, anchor=tk.CENTER)
    tree.column("start", width=74, minwidth=64, anchor=tk.CENTER)
    tree.column("end", width=74, minwidth=64, anchor=tk.CENTER)
    tree.column("duration", width=74, minwidth=64, anchor=tk.CENTER)
    tree.column("note", width=220, minwidth=140)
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

    stats_frame = tk.Frame(
        main_panel,
        bg=PANEL,
        highlightbackground="#E2E8F0",
        highlightthickness=1,
        bd=0,
    )
    stats_frame.columnconfigure(1, weight=1)
    stats_frame.rowconfigure(0, weight=1)

    stats_canvas = tk.Canvas(
        stats_frame,
        width=220,
        height=180,
        bg=PANEL,
        highlightthickness=0,
        bd=0,
    )
    stats_canvas.grid(row=0, column=0, sticky=tk.NSEW, padx=(24, 16), pady=20)

    stats_list_frame = tk.Frame(stats_frame, bg=PANEL)
    stats_list_frame.grid(row=0, column=1, sticky=tk.NSEW, padx=(0, 24), pady=20)

    sidebar = tk.Frame(content, bg=BACKGROUND, width=176)
    sidebar.grid(row=0, column=1, sticky=tk.NSEW)
    sidebar.grid_propagate(False)
    sidebar.columnconfigure(0, weight=1)

    overview_frame = tk.Frame(
        sidebar,
        bg=PANEL,
        highlightbackground="#E2E8F0",
        highlightthickness=1,
        bd=0,
    )
    overview_frame.grid(row=0, column=0, sticky=tk.EW)
    tk.Label(
        overview_frame,
        text="今日概览",
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    ).pack(anchor=tk.W, padx=10, pady=(10, 8))

    stats_list_frame = tk.Frame(overview_frame, bg=PANEL)
    stats_list_frame.pack(fill=tk.X, padx=10, pady=(0, 10))

    # Actions row inside history panel
    actions_frame = tk.Frame(main_panel, bg=BACKGROUND)
    actions_frame.grid(row=3, column=0, sticky=tk.EW, pady=(10, 0))
    
    delete_button = BrutalistButton(
        actions_frame,
        text="删除选中记录",
        command=actions.delete,
        bg=DANGER,
        fg="#FFFFFF",
    )
    delete_button.pack(side=tk.LEFT)
    
    export_button = BrutalistButton(
        actions_frame,
        text="导出 CSV",
        command=actions.export,
        bg=PANEL,
        fg=ACCENT,
    )
    export_button.pack(side=tk.RIGHT)

    name_entry.focus_set()
    return DesktopWidgets(
        tree=tree,
        scrollbar=scrollbar,
        name_entry=name_entry,
        tag_entry=tag_entry,
        tag_list_frame=tag_list_frame,
        date_label=date_label,
        stats_canvas=stats_canvas,
        stats_list_frame=stats_list_frame,
        action_buttons=(record_button, reset_button, delete_button, export_button),
    )


def open_edit_dialog(
    root: tk.Tk,
    *,
    name: str,
    start_time: str,
    end_time: str,
    tag_name: str,
    tag_color: str,
    tag_colors: dict[str, str],
    note: str,
    save: Callable[[str, str, str, str, str, str], None],
) -> None:
    """Open a modal editor styled with Neo-Brutalist aesthetics."""
    dialog = tk.Toplevel(root)
    dialog.title("修改时间记录")
    dialog.resizable(False, False)
    dialog.configure(background=BACKGROUND)
    dialog.transient(root)

    name_var = tk.StringVar(value=name)
    start_var = tk.StringVar(value=start_time)
    end_var = tk.StringVar(value=end_time)
    tag_var = tk.StringVar(value=tag_name)
    tag_color_var = tk.StringVar(value=tag_color or TAG_COLORS[0][1])

    def apply_known_tag_color(*_args: object) -> None:
        known_color = tag_colors.get(tag_var.get().strip())
        if known_color:
            tag_color_var.set(known_color)

    tag_var.trace_add("write", apply_known_tag_color)

    # Wrap container in a light shadow frame / normal border
    panel_shadow = tk.Frame(dialog, bg=BACKGROUND)
    panel_shadow.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

    panel = tk.Frame(
        panel_shadow,
        bg=BACKGROUND,
        highlightbackground="#D1D5DB",
        highlightthickness=1,
        bd=0,
    )
    panel.pack(fill=tk.BOTH, expand=True, padx=0, pady=0)
    panel.columnconfigure(1, weight=1)

    fields = (
        ("名称：", name_var),
        ("开始时间：", start_var),
        ("结束时间：", end_var),
        ("标签：", tag_var),
    )
    entries = []
    for row_index, (label_text, variable) in enumerate(fields):
        tk.Label(
            panel,
            text=label_text,
            bg=BACKGROUND,
            fg=TEXT,
            font=(FONT_FAMILY, 10, "bold"),
        ).grid(
            row=row_index,
            column=0,
            sticky=tk.W,
            pady=(10, 0),
            padx=(12, 0),
        )
        
        entry = BrutalistEntry(
            panel,
            textvariable=variable,
            bg=PANEL,
            fg=TEXT,
            font=(FONT_FAMILY, 10),
        )
        entry.grid(
            row=row_index,
            column=1,
            sticky=tk.EW,
            pady=(10, 0),
            padx=(8, 12),
        )
        entries.append(entry)

    hint = tk.Label(
        panel,
        text="时间格式：06-24 09:30:00",
        bg=BACKGROUND,
        fg=MUTED_TEXT,
        font=(FONT_FAMILY, 9),
    )
    hint.grid(row=4, column=1, sticky=tk.W, pady=(4, 0), padx=(8, 0))

    tk.Label(
        panel,
        text="颜色：",
        bg=BACKGROUND,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    ).grid(
        row=5,
        column=0,
        sticky=tk.W,
        pady=(10, 0),
        padx=(12, 0),
    )

    color_picker = _build_color_picker(panel, tag_color_var)
    color_picker.grid(row=5, column=1, sticky=tk.W, pady=(10, 0), padx=(8, 12))

    tk.Label(
        panel,
        text="备注：",
        bg=BACKGROUND,
        fg=TEXT,
        font=(FONT_FAMILY, 10, "bold"),
    ).grid(
        row=6,
        column=0,
        sticky=tk.NW,
        pady=(10, 0),
        padx=(12, 0),
    )
    
    # Brutalist text area for note
    note_text = BrutalistText(
        panel,
        width=42,
        height=6,
        bg=PANEL,
        fg=TEXT,
        font=(FONT_FAMILY, 10),
    )
    note_text.grid(row=6, column=1, sticky=tk.EW, pady=(10, 0), padx=(8, 12))
    note_text.insert("1.0", note)

    buttons = tk.Frame(panel, bg=BACKGROUND)
    buttons.grid(row=7, column=0, columnspan=2, sticky=tk.E, pady=(16, 12), padx=(0, 12))

    def save_and_close() -> None:
        try:
            save(
                name_var.get(),
                start_var.get(),
                end_var.get(),
                tag_var.get(),
                tag_color_var.get(),
                note_text.get("1.0", "end-1c"),
            )
        except ValueError as error:
            messagebox.showwarning("修改时间记录", str(error), parent=dialog)
            return
        dialog.destroy()

    cancel_btn = BrutalistButton(
        buttons,
        text=" 取消 ",
        command=dialog.destroy,
        bg=PANEL,
        fg=ACCENT,
        font=(FONT_FAMILY, 9, "bold"),
    )
    cancel_btn.pack(side=tk.LEFT, padx=(0, 8))
    
    save_btn = BrutalistButton(
        buttons,
        text=" 保存修改 ",
        command=save_and_close,
        bg=ACCENT,
        fg="#FFFFFF",
        font=(FONT_FAMILY, 9, "bold"),
    )
    save_btn.pack(side=tk.LEFT)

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
