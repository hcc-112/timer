"""A small GUI for recording named intervals between consecutive clicks."""

from __future__ import annotations

import csv
import sqlite3
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional, Sequence


APP_TITLE = "时间记录器"
DEFAULT_DB_PATH = Path(__file__).resolve().with_name("time_records.db")


@dataclass(frozen=True)
class TimeRecord:
    record_id: int
    name: str
    start_time: datetime
    end_time: datetime
    duration_seconds: float


class TimeRecordStore:
    """Persist time records and the most recent click in SQLite."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.connection = sqlite3.connect(str(self.database_path))
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_tables()

    def _create_tables(self) -> None:
        with self.connection:
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS time_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL,
                    duration_seconds REAL NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )

    def get_previous_click(self) -> Optional[datetime]:
        row = self.connection.execute(
            "SELECT value FROM app_state WHERE key = 'previous_click'"
        ).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def set_previous_click(self, clicked_at: datetime) -> None:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO app_state(key, value) VALUES('previous_click', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (clicked_at.isoformat(),),
            )

    def clear_previous_click(self) -> None:
        with self.connection:
            self.connection.execute(
                "DELETE FROM app_state WHERE key = 'previous_click'"
            )

    def record_click(
        self, name: str, clicked_at: Optional[datetime] = None
    ) -> Optional[TimeRecord]:
        """Set the first click, or save an interval ending at this click."""
        current_click = clicked_at or datetime.now().astimezone()
        previous_click = self.get_previous_click()

        if previous_click is None:
            self.set_previous_click(current_click)
            return None

        clean_name = name.strip()
        if not clean_name:
            raise ValueError("请输入时间段名称。")

        duration_seconds = max(
            0.0, (current_click - previous_click).total_seconds()
        )
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO time_records(
                    name, start_time, end_time, duration_seconds, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    clean_name,
                    previous_click.isoformat(),
                    current_click.isoformat(),
                    duration_seconds,
                    datetime.now().astimezone().isoformat(),
                ),
            )
            self.connection.execute(
                """
                INSERT INTO app_state(key, value) VALUES('previous_click', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (current_click.isoformat(),),
            )

        return TimeRecord(
            record_id=int(cursor.lastrowid),
            name=clean_name,
            start_time=previous_click,
            end_time=current_click,
            duration_seconds=duration_seconds,
        )

    def list_records(self) -> List[TimeRecord]:
        rows = self.connection.execute(
            """
            SELECT id, name, start_time, end_time, duration_seconds
            FROM time_records
            ORDER BY id DESC
            """
        ).fetchall()
        return [
            TimeRecord(
                record_id=row[0],
                name=row[1],
                start_time=datetime.fromisoformat(row[2]),
                end_time=datetime.fromisoformat(row[3]),
                duration_seconds=row[4],
            )
            for row in rows
        ]

    def delete_records(self, record_ids: Sequence[int]) -> None:
        with self.connection:
            self.connection.executemany(
                "DELETE FROM time_records WHERE id = ?",
                ((record_id,) for record_id in record_ids),
            )

    def close(self) -> None:
        self.connection.close()


def format_datetime(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


def format_duration(total_seconds: float) -> str:
    seconds = max(0, int(round(total_seconds)))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return "{:02d}:{:02d}:{:02d}".format(hours, minutes, seconds)


class TimeRecorderApp:
    def __init__(self, root: tk.Tk, store: TimeRecordStore) -> None:
        self.root = root
        self.store = store
        self.name_var = tk.StringVar()
        self.status_var = tk.StringVar()

        self.root.title(APP_TITLE)
        self.root.geometry("900x560")
        self.root.minsize(720, 440)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build_ui()
        self._refresh_records()
        self._refresh_status()

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=18)
        outer.pack(fill=tk.BOTH, expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(3, weight=1)

        title = ttk.Label(outer, text=APP_TITLE, font=("Microsoft YaHei UI", 20, "bold"))
        title.grid(row=0, column=0, sticky=tk.W, pady=(0, 14))

        controls = ttk.Frame(outer)
        controls.grid(row=1, column=0, sticky=tk.EW)
        controls.columnconfigure(1, weight=1)

        ttk.Label(controls, text="时间段名称：").grid(row=0, column=0, sticky=tk.W)
        name_entry = ttk.Entry(controls, textvariable=self.name_var, font=("Microsoft YaHei UI", 11))
        name_entry.grid(row=0, column=1, sticky=tk.EW, padx=(8, 12))
        name_entry.bind("<Return>", lambda _event: self.record_current_time())
        name_entry.focus_set()

        ttk.Button(
            controls,
            text="记录当前时间",
            command=self.record_current_time,
        ).grid(row=0, column=2, ipady=6)

        status = ttk.Label(
            outer,
            textvariable=self.status_var,
            foreground="#2557a7",
            font=("Microsoft YaHei UI", 10),
        )
        status.grid(row=2, column=0, sticky=tk.W, pady=(12, 12))

        table_frame = ttk.Frame(outer)
        table_frame.grid(row=3, column=0, sticky=tk.NSEW)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)

        columns = ("name", "start", "end", "duration")
        self.tree = ttk.Treeview(
            table_frame,
            columns=columns,
            show="headings",
            selectmode="extended",
        )
        self.tree.heading("name", text="名称")
        self.tree.heading("start", text="开始时间")
        self.tree.heading("end", text="结束时间")
        self.tree.heading("duration", text="时长")
        self.tree.column("name", width=220, minwidth=120)
        self.tree.column("start", width=180, minwidth=150, anchor=tk.CENTER)
        self.tree.column("end", width=180, minwidth=150, anchor=tk.CENTER)
        self.tree.column("duration", width=100, minwidth=90, anchor=tk.CENTER)
        self.tree.grid(row=0, column=0, sticky=tk.NSEW)

        scrollbar = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky=tk.NS)
        self.tree.configure(yscrollcommand=scrollbar.set)

        actions = ttk.Frame(outer)
        actions.grid(row=4, column=0, sticky=tk.EW, pady=(12, 0))
        ttk.Button(actions, text="删除选中记录", command=self.delete_selected).pack(side=tk.LEFT)
        ttk.Button(actions, text="重新设置起点", command=self.reset_start).pack(side=tk.LEFT, padx=8)
        ttk.Button(actions, text="导出 CSV", command=self.export_csv).pack(side=tk.RIGHT)

    def record_current_time(self) -> None:
        clicked_at = datetime.now().astimezone()
        try:
            record = self.store.record_click(self.name_var.get(), clicked_at)
        except ValueError as error:
            messagebox.showwarning(APP_TITLE, str(error), parent=self.root)
            return
        except sqlite3.Error as error:
            messagebox.showerror(APP_TITLE, "保存失败：{}".format(error), parent=self.root)
            return

        if record is None:
            self.status_var.set(
                "起点已设置为 {}，输入名称后再次点击即可保存时间段。".format(
                    format_datetime(clicked_at)
                )
            )
        else:
            self.name_var.set("")
            self._refresh_records()
            self.status_var.set(
                "已保存“{}”（{}），本次点击已成为下一个时间段的起点。".format(
                    record.name, format_duration(record.duration_seconds)
                )
            )

    def _refresh_records(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for record in self.store.list_records():
            self.tree.insert(
                "",
                tk.END,
                iid=str(record.record_id),
                values=(
                    record.name,
                    format_datetime(record.start_time),
                    format_datetime(record.end_time),
                    format_duration(record.duration_seconds),
                ),
            )

    def _refresh_status(self) -> None:
        previous_click = self.store.get_previous_click()
        if previous_click is None:
            self.status_var.set("尚未设置起点，请点击一次“记录当前时间”。")
        else:
            self.status_var.set(
                "当前起点：{}。输入名称后点击即可保存时间段。".format(
                    format_datetime(previous_click)
                )
            )

    def delete_selected(self) -> None:
        selected = self.tree.selection()
        if not selected:
            messagebox.showinfo(APP_TITLE, "请先选择要删除的记录。", parent=self.root)
            return
        if not messagebox.askyesno(
            APP_TITLE,
            "确定删除选中的 {} 条记录吗？".format(len(selected)),
            parent=self.root,
        ):
            return
        self.store.delete_records([int(record_id) for record_id in selected])
        self._refresh_records()

    def reset_start(self) -> None:
        if not messagebox.askyesno(
            APP_TITLE,
            "清除当前起点吗？已有时间段不会被删除。",
            parent=self.root,
        ):
            return
        self.store.clear_previous_click()
        self._refresh_status()

    def export_csv(self) -> None:
        records = self.store.list_records()
        if not records:
            messagebox.showinfo(APP_TITLE, "当前没有可导出的记录。", parent=self.root)
            return

        default_name = "时间记录_{}.csv".format(datetime.now().strftime("%Y%m%d_%H%M%S"))
        target = filedialog.asksaveasfilename(
            parent=self.root,
            title="导出时间记录",
            defaultextension=".csv",
            initialfile=default_name,
            filetypes=(("CSV 文件", "*.csv"), ("所有文件", "*.*")),
        )
        if not target:
            return

        try:
            with open(target, "w", newline="", encoding="utf-8-sig") as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(("名称", "开始时间", "结束时间", "时长", "时长（秒）"))
                for record in reversed(records):
                    writer.writerow(
                        (
                            record.name,
                            format_datetime(record.start_time),
                            format_datetime(record.end_time),
                            format_duration(record.duration_seconds),
                            "{:.3f}".format(record.duration_seconds),
                        )
                    )
        except OSError as error:
            messagebox.showerror(APP_TITLE, "导出失败：{}".format(error), parent=self.root)
            return

        messagebox.showinfo(APP_TITLE, "导出完成。", parent=self.root)

    def on_close(self) -> None:
        self.store.close()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    try:
        store = TimeRecordStore(DEFAULT_DB_PATH)
    except sqlite3.Error as error:
        messagebox.showerror(APP_TITLE, "无法打开数据文件：{}".format(error), parent=root)
        root.destroy()
        return
    TimeRecorderApp(root, store)
    root.mainloop()


if __name__ == "__main__":
    main()

