"""A small GUI for recording named intervals between consecutive clicks."""

from __future__ import annotations

import csv
import json
import logging
import math
import sqlite3
import tkinter as tk
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import filedialog, messagebox
from types import TracebackType
from typing import Callable, List, Optional, Sequence, Tuple

from desktop_style import PANEL, DesktopActions, build_desktop, open_edit_dialog


APP_TITLE = "时间记录器"
DEFAULT_DB_PATH = Path(__file__).resolve().with_name("time_records.db")
DEFAULT_LOG_PATH = Path(__file__).resolve().with_name("time_recorder.log")
LOGGER = logging.getLogger("time_recorder")
HIDDEN_TAGS_KEY = "hidden_tags"
UNTAGGED_LABEL = "未标记"
UNTAGGED_COLOR = "#E5E7EB"
RESET_MARKER_NAME = "-"
RESET_MARKER_LEGACY_NAMES = {"重新设置起点"}
RESET_MARKER_NOTE = ""
SEPARATOR_PREFIX = "separator:"
TIME_BUCKETS = (
    ("morning", "上午", 0, 12),
    ("afternoon", "下午", 12, 18),
    ("evening", "晚上", 18, 24),
)


def configure_logging(log_path: Path = DEFAULT_LOG_PATH) -> None:
    """Write useful diagnostics to a bounded UTF-8 log file."""
    if LOGGER.handlers:
        return

    LOGGER.setLevel(logging.INFO)
    try:
        handler: logging.Handler = RotatingFileHandler(
            str(log_path),
            maxBytes=512 * 1024,
            backupCount=2,
            encoding="utf-8",
        )
    except OSError:
        # The application should still open when its directory is read-only.
        handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    LOGGER.addHandler(handler)
    LOGGER.propagate = False


@dataclass(frozen=True)
class TimeRecord:
    record_id: int
    name: str
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    tag_name: str = ""
    tag_color: str = "#DBEAFE"
    note: str = ""


@dataclass(frozen=True)
class TagSummary:
    label: str
    color: str
    duration_seconds: float


CHART_CENTER_X = 270
CHART_CENTER_Y = 130
CHART_OUTER_BOX = (180, 40, 360, 220)
CHART_INNER_BOX = (228, 88, 312, 172)
CHART_LABEL_RADIUS = 76
CHART_CALLOUT_RADIUS = 102
CHART_CALLOUT_MIN_Y = 24
CHART_CALLOUT_MAX_Y = 236
CHART_CALLOUT_GAP = 34
CHART_TOP_LABEL_Y = 18
CHART_BOTTOM_LABEL_Y = 224
CHART_HORIZONTAL_CALLOUT_GAP = 64


class TimeRecordStore:
    """Persist time records and the most recent click in SQLite."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        # A short timeout prevents a locked database from making the desktop
        # appear frozen for SQLite's five-second default wait.
        self.connection = sqlite3.connect(str(self.database_path), timeout=0.5)
        try:
            self.connection.execute("PRAGMA foreign_keys = ON")
            self.connection.execute("PRAGMA busy_timeout = 500")
            self._create_tables()
        except Exception:
            self.connection.close()
            raise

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
                    tag_name TEXT NOT NULL DEFAULT '',
                    tag_color TEXT NOT NULL DEFAULT '#DBEAFE',
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                )
                """
            )
            columns = {
                row[1]
                for row in self.connection.execute(
                    "PRAGMA table_info(time_records)"
                ).fetchall()
            }
            # Keep old databases usable: adding nullable/defaulted columns lets
            # existing rows open without a manual migration step.
            if "note" not in columns:
                self.connection.execute(
                    "ALTER TABLE time_records "
                    "ADD COLUMN note TEXT NOT NULL DEFAULT ''"
                )
            if "tag_name" not in columns:
                self.connection.execute(
                    "ALTER TABLE time_records "
                    "ADD COLUMN tag_name TEXT NOT NULL DEFAULT ''"
                )
            if "tag_color" not in columns:
                self.connection.execute(
                    "ALTER TABLE time_records "
                    "ADD COLUMN tag_color TEXT NOT NULL DEFAULT '#DBEAFE'"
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

    def get_hidden_tags(self) -> set[str]:
        row = self.connection.execute(
            "SELECT value FROM app_state WHERE key = ?",
            (HIDDEN_TAGS_KEY,),
        ).fetchone()
        if not row:
            return set()
        try:
            values = json.loads(str(row[0]))
        except json.JSONDecodeError:
            return set()
        return {str(value) for value in values if str(value).strip()}

    def set_hidden_tags(self, tag_names: set[str]) -> None:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO app_state(key, value) VALUES(?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (
                    HIDDEN_TAGS_KEY,
                    json.dumps(sorted(tag_names), ensure_ascii=False),
                ),
            )

    def record_click(
        self,
        name: str,
        clicked_at: Optional[datetime] = None,
        tag_name: str = "",
        tag_color: str = "#DBEAFE",
        note: str = "",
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
        # Tags are optional. Persist an empty label, but always keep a color so
        # editing an untagged row can show a selected default color immediately.
        clean_tag_name = tag_name.strip()
        clean_tag_color = tag_color.strip() or "#DBEAFE"
        clean_note = note.strip()

        duration_seconds = max(
            0.0, (current_click - previous_click).total_seconds()
        )
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO time_records(
                    name, start_time, end_time, duration_seconds,
                    tag_name, tag_color, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_name,
                    previous_click.isoformat(),
                    current_click.isoformat(),
                    duration_seconds,
                    clean_tag_name,
                    clean_tag_color,
                    clean_note,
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
            tag_name=clean_tag_name,
            tag_color=clean_tag_color,
            note=clean_note,
        )

    def record_reset_start(
        self,
        clicked_at: Optional[datetime] = None,
    ) -> TimeRecord:
        """Insert a marker interval and make its end the next interval start."""
        current_click = clicked_at or datetime.now().astimezone()
        previous_click = (
            self.get_latest_record_end_time()
            or self.get_previous_click()
            or current_click
        )
        duration_seconds = max(0.0, (current_click - previous_click).total_seconds())
        marker_color = UNTAGGED_COLOR
        with self.connection:
            cursor = self.connection.execute(
                """
                INSERT INTO time_records(
                    name, start_time, end_time, duration_seconds,
                    tag_name, tag_color, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    RESET_MARKER_NAME,
                    previous_click.isoformat(),
                    current_click.isoformat(),
                    duration_seconds,
                    "",
                    marker_color,
                    RESET_MARKER_NOTE,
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
            name=RESET_MARKER_NAME,
            start_time=previous_click,
            end_time=current_click,
            duration_seconds=duration_seconds,
            tag_name="",
            tag_color=marker_color,
            note=RESET_MARKER_NOTE,
        )

    def list_records(self) -> List[TimeRecord]:
        rows = self.connection.execute(
            """
            SELECT id, name, start_time, end_time, duration_seconds,
                   tag_name, tag_color, note
            FROM time_records
            ORDER BY id DESC
            """
        ).fetchall()
        return [self._record_from_row(row) for row in rows]

    def get_record(self, record_id: int) -> Optional[TimeRecord]:
        row = self.connection.execute(
            """
            SELECT id, name, start_time, end_time, duration_seconds,
                   tag_name, tag_color, note
            FROM time_records
            WHERE id = ?
            """,
            (record_id,),
        ).fetchone()
        return self._record_from_row(row) if row else None

    def get_latest_record_end_time(self) -> Optional[datetime]:
        row = self.connection.execute(
            "SELECT end_time FROM time_records ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return datetime.fromisoformat(str(row[0])) if row else None

    def get_latest_record_id(self) -> Optional[int]:
        row = self.connection.execute(
            "SELECT id FROM time_records ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return int(row[0]) if row else None

    @staticmethod
    def _record_from_row(row: Sequence[object]) -> TimeRecord:
        name = str(row[1])
        note = str(row[7])
        return TimeRecord(
            record_id=int(row[0]),
            name=name,
            start_time=datetime.fromisoformat(str(row[2])),
            end_time=datetime.fromisoformat(str(row[3])),
            duration_seconds=float(row[4]),
            tag_name=str(row[5]),
            tag_color=str(row[6]),
            note=note,
        )

    def update_record(
        self,
        record_id: int,
        name: str,
        start_time: datetime,
        end_time: datetime,
        tag_name: str = "",
        tag_color: str = "#DBEAFE",
        note: str = "",
    ) -> TimeRecord:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("请输入时间段名称。")
        if end_time < start_time:
            raise ValueError("结束时间不能早于开始时间。")

        clean_tag_name = tag_name.strip()
        clean_tag_color = tag_color.strip() or "#DBEAFE"
        clean_note = note.strip()
        existing_record = self.get_record(record_id)
        is_marker = (
            is_reset_marker(existing_record)
            or is_reset_marker_values(clean_name, clean_note)
        )
        duration_seconds = (end_time - start_time).total_seconds()
        was_latest_record = (
            existing_record is not None
            and existing_record.record_id == self.get_latest_record_id()
        )
        with self.connection:
            cursor = self.connection.execute(
                """
                UPDATE time_records
                SET name = ?, start_time = ?, end_time = ?,
                    duration_seconds = ?, tag_name = ?, tag_color = ?, note = ?
                WHERE id = ?
                """,
                (
                    clean_name,
                    start_time.isoformat(),
                    end_time.isoformat(),
                    duration_seconds,
                    clean_tag_name,
                    clean_tag_color,
                    clean_note,
                    record_id,
                ),
            )
            if was_latest_record:
                self.connection.execute(
                    """
                    INSERT INTO app_state(key, value) VALUES('previous_click', ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (end_time.isoformat(),),
                )
        if cursor.rowcount == 0:
            raise ValueError("记录不存在或已被删除。")

        return TimeRecord(
            record_id=record_id,
            name=clean_name,
            start_time=start_time,
            end_time=end_time,
            duration_seconds=duration_seconds,
            tag_name=clean_tag_name,
            tag_color=clean_tag_color,
            note=clean_note,
        )

    def delete_records(self, record_ids: Sequence[int]) -> None:
        with self.connection:
            self.connection.executemany(
                "DELETE FROM time_records WHERE id = ?",
                ((record_id,) for record_id in record_ids),
            )
            latest_end = self.get_latest_record_end_time()
            if latest_end is None:
                self.connection.execute(
                    "DELETE FROM app_state WHERE key = 'previous_click'"
                )
            else:
                self.connection.execute(
                    """
                    INSERT INTO app_state(key, value) VALUES('previous_click', ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (latest_end.isoformat(),),
                )

    def close(self) -> None:
        self.connection.close()


def format_datetime(value: datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S")


def format_display_datetime(value: datetime) -> str:
    return value.strftime("%m-%d %H:%M:%S")


def format_table_time(value: datetime) -> str:
    return value.strftime("%H:%M")


def format_duration(total_seconds: float) -> str:
    return format_table_duration(total_seconds)


def format_table_duration(total_seconds: float) -> str:
    seconds = max(0, int(round(total_seconds)))
    hours, remainder = divmod(seconds, 3600)
    minutes = remainder // 60
    return "{}h {:02d}min".format(hours, minutes)


def format_table_tag(record: TimeRecord) -> str:
    return record.tag_name


def is_reset_marker_values(name: str, note: str) -> bool:
    clean_name = name.strip()
    return (
        clean_name == RESET_MARKER_NAME
        or clean_name in RESET_MARKER_LEGACY_NAMES
    )


def is_reset_marker(record: Optional[TimeRecord]) -> bool:
    return bool(record and is_reset_marker_values(record.name, record.note))


def effective_duration_seconds(record: TimeRecord) -> float:
    return 0.0 if is_reset_marker(record) else record.duration_seconds


def parse_edited_datetime(value: str, original: datetime) -> datetime:
    """Parse a displayed local time while preserving its original timezone."""
    clean_value = value.strip()
    if clean_value in (
        format_datetime(original),
        format_display_datetime(original),
        format_table_time(original),
    ):
        return original
    try:
        if ":" in clean_value and " " not in clean_value:
            hour, minute = clean_value.split(":", 1)
            parsed = original.replace(
                hour=int(hour),
                minute=int(minute),
                second=0,
                microsecond=0,
            )
        elif len(clean_value) == len("07-06 09:30:00"):
            parsed = datetime.strptime(clean_value, "%m-%d %H:%M:%S")
            parsed = parsed.replace(year=original.year)
        else:
            parsed = datetime.strptime(clean_value, "%Y-%m-%d %H:%M:%S")
    except ValueError as error:
        raise ValueError("时间格式应为：时:分、月-日 时:分:秒，或年-月-日 时:分:秒。") from error
    if original.tzinfo is not None:
        parsed = parsed.replace(tzinfo=original.tzinfo, fold=original.fold)
    return parsed


def record_display_date(record: TimeRecord) -> date:
    return record.end_time.date()


def records_for_date(records: Sequence[TimeRecord], target_date: date) -> List[TimeRecord]:
    return [record for record in records if record_display_date(record) == target_date]


def record_time_bucket(record: TimeRecord) -> str:
    hour = record.end_time.hour
    for bucket_id, _label, start_hour, end_hour in TIME_BUCKETS:
        if start_hour <= hour < end_hour:
            return bucket_id
    return TIME_BUCKETS[-1][0]


def summarize_records_by_tag(records: Sequence[TimeRecord]) -> List[TagSummary]:
    totals: dict[str, float] = {}
    colors: dict[str, str] = {}
    for record in records:
        label = record.tag_name.strip() or UNTAGGED_LABEL
        color = record.tag_color.strip() or UNTAGGED_COLOR
        if label == UNTAGGED_LABEL:
            color = UNTAGGED_COLOR
        duration_seconds = effective_duration_seconds(record)
        colors.setdefault(label, color)
        totals.setdefault(label, 0.0)
        if duration_seconds <= 0:
            continue
        totals[label] = totals.get(label, 0.0) + duration_seconds
    return [
        TagSummary(label, colors[label], duration)
        for label, duration in sorted(
            totals.items(),
            key=lambda item: (-item[1], item[0]),
        )
    ]


def total_record_duration_seconds(records: Sequence[TimeRecord]) -> float:
    return sum(effective_duration_seconds(record) for record in records)


def is_record_item_id(item_id: str) -> bool:
    return item_id and not item_id.startswith(SEPARATOR_PREFIX)


class TimeRecorderApp:
    def __init__(self, root: tk.Tk, store: TimeRecordStore) -> None:
        self.root = root
        self.store = store
        self.name_var = tk.StringVar()
        self.tag_var = tk.StringVar()
        self.tag_color_var = tk.StringVar(value="#DBEAFE")
        self.note_var = tk.StringVar()
        self.status_var = tk.StringVar()
        self.tag_colors: dict[str, str] = {}
        self.hidden_tags = self.store.get_hidden_tags()
        self.collapsed_buckets: set[str] = set()
        self.current_date = datetime.now().astimezone().date()
        self._busy = False
        self._closing = False

        widgets = build_desktop(
            root,
            APP_TITLE,
            self.name_var,
            self.tag_var,
            self.tag_color_var,
            self.note_var,
            self.status_var,
            DesktopActions(
                record=self.record_current_time,
                edit=self.edit_record,
                delete=self.delete_selected,
                reset=self.reset_start,
                export=self.export_csv,
                previous_day=self.show_previous_day,
                next_day=self.show_next_day,
                today=self.show_today,
            ),
        )
        self.tree = widgets.tree
        self.scrollbar = widgets.scrollbar
        self.name_entry = widgets.name_entry
        self.tag_entry = widgets.tag_entry
        self.tag_list_frame = widgets.tag_list_frame
        self.date_label = widgets.date_label
        self.stats_canvas = widgets.stats_canvas
        self.chart_tag_list_frame = widgets.chart_tag_list_frame
        self.overview_stats_frame = widgets.overview_stats_frame
        self.action_buttons = widgets.action_buttons
        self.tag_cell_data: dict[str, Tuple[str, str]] = {}
        self.tag_cell_labels: dict[str, tk.Label] = {}
        self.bucket_record_ids: dict[str, List[str]] = {}
        self._tag_cell_refresh_after_id: Optional[str] = None
        self.inline_time_editor: Optional[tk.Entry] = None
        self.tag_var.trace_add("write", self._apply_known_tag_color)
        self._bind_tag_cell_refresh()

        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.report_callback_exception = self.report_callback_exception
        self._refresh_records()
        self._refresh_status()

    def _bind_tag_cell_refresh(self) -> None:
        self.scrollbar.configure(command=self._scroll_tree)
        self.tree.configure(yscrollcommand=self._set_tree_scrollbar)
        self.tree.bind("<Configure>", self._schedule_tag_cell_refresh, add="+")
        self.tree.bind("<MouseWheel>", self._schedule_tag_cell_refresh, add="+")
        self.tree.bind("<KeyRelease-Up>", self._schedule_tag_cell_refresh, add="+")
        self.tree.bind("<KeyRelease-Down>", self._schedule_tag_cell_refresh, add="+")
        self.tree.bind("<Delete>", self._delete_selected_from_keyboard, add="+")

    def _set_tree_scrollbar(self, first: str, last: str) -> None:
        self.scrollbar.set(first, last)
        self._schedule_tag_cell_refresh()

    def _scroll_tree(self, *args: object) -> None:
        self.tree.yview(*args)
        self._schedule_tag_cell_refresh()

    def _apply_known_tag_color(self, *_args: object) -> None:
        tag_name = self.tag_var.get().strip()
        known_color = self.tag_colors.get(tag_name)
        if known_color:
            self.tag_color_var.set(known_color)

    def _refresh_tags(self, records: Sequence[TimeRecord]) -> None:
        # Keep the color paired with each reused tag so choosing "工作" again
        # restores the last color the user picked for that label.
        tag_names = []
        tag_colors: dict[str, str] = {}
        for record in records:
            tag_name = record.tag_name.strip()
            if not tag_name or tag_name in tag_colors:
                continue
            tag_colors[tag_name] = record.tag_color
            if tag_name not in self.hidden_tags:
                tag_names.append(tag_name)
        self.tag_colors = tag_colors
        self._render_tag_buttons(tag_names)

    def _choose_tag(self, tag_name: str) -> None:
        self.tag_var.set(tag_name)
        known_color = self.tag_colors.get(tag_name)
        if known_color:
            self.tag_color_var.set(known_color)

    def _delete_tag(self, tag_name: str) -> None:
        self.hidden_tags.add(tag_name)
        self.store.set_hidden_tags(self.hidden_tags)
        if self.tag_var.get().strip() == tag_name:
            self.tag_var.set("")
            self.tag_color_var.set("#DBEAFE")
        self._refresh_records()
        self.status_var.set("已从面板隐藏标签“{}”；已有记录未修改。".format(tag_name))

    def _render_tag_buttons(self, tag_names: Sequence[str]) -> None:
        for child in self.tag_list_frame.winfo_children():
            child.destroy()
        if not tag_names:
            tk.Label(
                self.tag_list_frame,
                text="暂无",
                bg=self.tag_list_frame.cget("bg"),
                fg="#6B7280",
                font=("Microsoft YaHei", 9),
            ).pack(side=tk.LEFT)
            return
        for index, tag_name in enumerate(tag_names):
            color = self.tag_colors.get(tag_name, "#DBEAFE")
            item = tk.Frame(
                self.tag_list_frame,
                bg=color,
                bd=0,
                highlightbackground="#E2E8F0",
                highlightthickness=1,
            )
            item.grid(row=index // 5, column=index % 5, sticky=tk.W, padx=(0, 8), pady=(0, 6))
            tk.Button(
                item,
                text=tag_name,
                command=lambda value=tag_name: self._choose_tag(value),
                bg=color,
                activebackground=color,
                fg="#111827",
                bd=0,
                padx=8,
                pady=2,
                cursor="hand2",
                font=("Microsoft YaHei", 9),
            ).pack(side=tk.LEFT)
            tk.Button(
                item,
                text="×",
                command=lambda value=tag_name: self._delete_tag(value),
                bg=color,
                activebackground=color,
                fg="#991B1B",
                bd=0,
                padx=2,
                pady=2,
                cursor="hand2",
                font=("Microsoft YaHei", 9, "bold"),
            ).pack(side=tk.LEFT)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        for button in self.action_buttons:
            button.state(["disabled"] if busy else ["!disabled"])
        if not busy and not self._closing:
            self.name_entry.focus_set()

    def show_previous_day(self) -> None:
        self._set_current_date(self.current_date - timedelta(days=1))

    def show_next_day(self) -> None:
        self._set_current_date(self.current_date + timedelta(days=1))

    def show_today(self) -> None:
        self._set_current_date(datetime.now().astimezone().date())

    def _set_current_date(self, target_date: date) -> None:
        self.current_date = target_date
        self._refresh_records()

    def _run_action(self, action_name: str, action: Callable[[], None]) -> None:
        """Run one button action with feedback and uniform error handling."""
        if self._busy or self._closing:
            return

        self._set_busy(True)
        self.root.update_idletasks()
        try:
            action()
        except ValueError as error:
            LOGGER.warning("%s未执行：%s", action_name, error)
            messagebox.showwarning(APP_TITLE, str(error), parent=self.root)
        except Exception as error:
            LOGGER.exception("%s失败", action_name)
            self.status_var.set("{}失败；详细信息已写入错误日志。".format(action_name))
            messagebox.showerror(
                APP_TITLE,
                "{}失败：{}\n\n错误日志：{}".format(
                    action_name,
                    error or error.__class__.__name__,
                    DEFAULT_LOG_PATH,
                ),
                parent=self.root,
            )
        finally:
            if not self._closing:
                self._set_busy(False)

    def report_callback_exception(
        self,
        exception_type: type,
        error: BaseException,
        traceback: Optional[TracebackType],
    ) -> None:
        """Make otherwise invisible Tk callback errors visible and persistent."""
        LOGGER.error(
            "未处理的界面回调异常",
            exc_info=(exception_type, error, traceback),
        )
        self.status_var.set("界面操作失败；详细信息已写入错误日志。")
        try:
            messagebox.showerror(
                APP_TITLE,
                "界面操作失败：{}\n\n错误日志：{}".format(
                    error or exception_type.__name__,
                    DEFAULT_LOG_PATH,
                ),
                parent=self.root,
            )
        except tk.TclError:
            LOGGER.exception("显示错误提示框时失败")

    def _refresh_date_label(self) -> None:
        self.date_label.config(text=self.current_date.strftime("%Y-%m-%d"))

    def _schedule_tag_cell_refresh(self, *_args: object) -> None:
        if self._tag_cell_refresh_after_id is not None:
            return
        self._tag_cell_refresh_after_id = self.root.after_idle(
            self._refresh_tag_cell_labels
        )

    def _refresh_tag_cell_labels(self) -> None:
        self._tag_cell_refresh_after_id = None
        stale_item_ids = [
            item_id
            for item_id in self.tag_cell_labels
            if item_id not in self.tag_cell_data or not self.tree.exists(item_id)
        ]
        for item_id in stale_item_ids:
            self.tag_cell_labels.pop(item_id).destroy()

        for item_id, (tag_text, tag_color) in self.tag_cell_data.items():
            if not self.tree.exists(item_id):
                continue
            bbox = self.tree.bbox(item_id, "tag")
            label = self.tag_cell_labels.get(item_id)
            if not bbox:
                if label is not None:
                    label.place_forget()
                continue

            if label is None:
                label = tk.Label(
                    self.tree,
                    anchor=tk.CENTER,
                    bd=0,
                    font=("Microsoft YaHei", 10),
                    fg="#111827",
                    padx=0,
                    pady=0,
                )
                label.bind(
                    "<Button-1>",
                    lambda _event: "break",
                )
                label.bind(
                    "<Double-1>",
                    lambda _event, value=item_id: self._edit_tag_cell_row(value),
                )
                label.bind("<MouseWheel>", self._forward_tag_cell_mousewheel)
                self.tag_cell_labels[item_id] = label

            x, y, width, height = bbox
            chip_width = min(max(44, len(tag_text) * 10 + 22), max(44, width - 20))
            chip_x = x + max(8, (width - chip_width) // 2)
            chip_height = max(20, height - 10)
            chip_y = y + max(4, (height - chip_height) // 2)
            label.configure(text=tag_text, bg=tag_color or "#DBEAFE")
            label.place(x=chip_x, y=chip_y, width=chip_width, height=chip_height)
            label.lift()

    def _select_tag_cell_row(self, item_id: str) -> str:
        if self.tree.exists(item_id):
            self.tree.focus(item_id)
            self._schedule_tag_cell_refresh()
        return "break"

    def _edit_tag_cell_row(self, item_id: str) -> str:
        self._select_tag_cell_row(item_id)
        self.edit_record(item_id)
        return "break"

    def _forward_tag_cell_mousewheel(self, event: tk.Event) -> str:
        self.tree.yview_scroll(int(-1 * (event.delta / 120)), "units")
        self._schedule_tag_cell_refresh()
        return "break"

    def _delete_selected_from_keyboard(self, _event: tk.Event) -> str:
        self._run_action("删除记录", lambda: self._delete_selected(confirm=False))
        return "break"

    def _toggle_separator_from_click(self, event: tk.Event) -> Optional[str]:
        item_id = self.tree.identify_row(event.y)
        if not item_id or not item_id.startswith(SEPARATOR_PREFIX):
            return None
        bucket_id = item_id[len(SEPARATOR_PREFIX):]
        if bucket_id in self.collapsed_buckets:
            self.collapsed_buckets.remove(bucket_id)
            self._set_bucket_visibility(bucket_id, visible=True)
        else:
            self.collapsed_buckets.add(bucket_id)
            self._set_bucket_visibility(bucket_id, visible=False)
        self._update_separator_row(bucket_id)
        self._schedule_tag_cell_refresh()
        return "break"

    def _bucket_label(self, bucket_id: str) -> str:
        for current_id, label, _start, _end in TIME_BUCKETS:
            if current_id == bucket_id:
                return label
        return bucket_id

    def _update_separator_row(self, bucket_id: str) -> None:
        item_id = "{}{}".format(SEPARATOR_PREFIX, bucket_id)
        if not self.tree.exists(item_id):
            return
        prefix = "▸" if bucket_id in self.collapsed_buckets else "⌄"
        self.tree.item(
            item_id,
            values=("{}  {}".format(prefix, self._bucket_label(bucket_id)), "", "", "", "", ""),
        )

    def _set_bucket_visibility(self, bucket_id: str, visible: bool) -> None:
        item_ids = self.bucket_record_ids.get(bucket_id, [])
        if visible:
            separator_id = "{}{}".format(SEPARATOR_PREFIX, bucket_id)
            if not self.tree.exists(separator_id):
                return
            insert_at = list(self.tree.get_children("")).index(separator_id) + 1
            for offset, item_id in enumerate(item_ids):
                if self.tree.exists(item_id):
                    self.tree.move(item_id, "", insert_at + offset)
            return

        for item_id in item_ids:
            label = self.tag_cell_labels.get(item_id)
            if label is not None:
                label.place_forget()
            if self.tree.exists(item_id):
                self.tree.detach(item_id)

    def _insert_separator_row(self, bucket_id: str, label: str) -> None:
        separator_tag = "time_separator"
        self.tree.tag_configure(
            separator_tag,
            background="#F8FAFC",
            foreground="#334155",
        )
        self.tree.tag_bind(separator_tag, "<Button-1>", self._toggle_separator_from_click)
        prefix = "▸" if bucket_id in self.collapsed_buckets else "⌄"
        self.tree.insert(
            "",
            tk.END,
            iid="{}{}".format(SEPARATOR_PREFIX, bucket_id),
            values=("{}  {}".format(prefix, label), "", "", "", "", ""),
            tags=(separator_tag,),
        )

    def _insert_record_row(self, record: TimeRecord) -> str:
        item_id = str(record.record_id)
        row_tag = "record_even" if len(self.tag_cell_data) % 2 else "record_odd"
        self.tree.tag_configure("record_odd", background="#FFFFFF")
        self.tree.tag_configure("record_even", background="#F8FAFC")
        self.tag_cell_data[item_id] = (
            format_table_tag(record),
            record.tag_color.strip() or "#DBEAFE",
        )
        self.tree.insert(
            "",
            tk.END,
            iid=item_id,
            values=(
                format_table_tag(record),
                record.name,
                format_table_time(record.start_time),
                format_table_time(record.end_time),
                format_table_duration(record.duration_seconds),
                record.note,
            ),
            tags=(row_tag,),
        )
        return item_id

    def _clear_record_rows(self) -> None:
        tracked_item_ids = [
            item_id
            for item_ids in self.bucket_record_ids.values()
            for item_id in item_ids
        ]
        for item_id in tracked_item_ids:
            if self.tree.exists(item_id):
                self.tree.delete(item_id)
        self.tree.delete(*self.tree.get_children())
        self.bucket_record_ids.clear()

    def _render_tag_summary(
        self,
        day_records: Sequence[TimeRecord],
        summaries: Sequence[TagSummary],
    ) -> None:
        self.stats_canvas.delete("all")
        for child in self.chart_tag_list_frame.winfo_children():
            child.destroy()
        for child in self.overview_stats_frame.winfo_children():
            child.destroy()

        total_seconds = total_record_duration_seconds(day_records)
        chart_total_seconds = sum(summary.duration_seconds for summary in summaries)

        def add_stat_row(label: str, value: str, muted: bool = False) -> None:
            row = tk.Frame(self.overview_stats_frame, bg=self.overview_stats_frame.cget("bg"))
            row.pack(fill=tk.X, pady=(0, 5))
            tk.Label(
                row,
                text=label,
                bg=row.cget("bg"),
                fg="#64748B" if muted else "#475569",
                font=("Microsoft YaHei", 9),
            ).pack(side=tk.LEFT)
            tk.Label(
                row,
                text=value,
                bg=row.cget("bg"),
                fg="#111827",
                font=("Microsoft YaHei", 9),
            ).pack(side=tk.RIGHT)

        def render_tag_rows(parent: tk.Frame, include_title: bool) -> None:
            if include_title:
                tk.Label(
                    parent,
                    text="标签时长分布",
                    bg=parent.cget("bg"),
                    fg="#111827",
                    font=("Microsoft YaHei", 10, "bold"),
                ).pack(anchor=tk.W, pady=(0, 8))

            if not summaries:
                tk.Label(
                    parent,
                    text="当日暂无记录",
                    bg=parent.cget("bg"),
                    fg="#6B7280",
                    font=("Microsoft YaHei", 9),
                ).pack(anchor=tk.W)
                return

            for summary in summaries:
                row = tk.Frame(parent, bg=parent.cget("bg"))
                row.pack(fill=tk.X, pady=(0, 5))
                swatch = tk.Frame(
                    row,
                    bg=summary.color,
                    width=8,
                    height=8,
                    highlightthickness=1,
                    highlightbackground="#D1D5DB",
                )
                swatch.pack(side=tk.LEFT, padx=(0, 6), pady=4)
                swatch.pack_propagate(False)
                percent = summary.duration_seconds / chart_total_seconds * 100.0 if chart_total_seconds > 0 else 0.0
                tk.Label(
                    row,
                    text=summary.label,
                    bg=row.cget("bg"),
                    fg="#334155",
                    font=("Microsoft YaHei", 9),
                ).pack(side=tk.LEFT)
                tk.Label(
                    row,
                    text="{}   {:.1f}%".format(format_table_duration(summary.duration_seconds), percent),
                    bg=row.cget("bg"),
                    fg="#334155",
                    font=("Microsoft YaHei", 9),
                ).pack(side=tk.RIGHT)

        add_stat_row("记录条数", str(len(day_records)))
        add_stat_row("总时长", format_table_duration(total_seconds))
        bucket_totals = {bucket_id: 0.0 for bucket_id, _label, _start, _end in TIME_BUCKETS}
        for record in day_records:
            bucket_totals[record_time_bucket(record)] += effective_duration_seconds(record)
        bucket_labels = {
            "morning": "上午时长",
            "afternoon": "下午时长",
            "evening": "晚上时长",
        }
        for bucket_id, _label, _start, _end in TIME_BUCKETS:
            add_stat_row(bucket_labels[bucket_id], format_table_duration(bucket_totals[bucket_id]))

        tk.Label(
            self.overview_stats_frame,
            text="标签时长分布",
            bg=self.overview_stats_frame.cget("bg"),
            fg="#111827",
            font=("Microsoft YaHei", 10, "bold"),
        ).pack(anchor=tk.W, pady=(10, 8))

        if chart_total_seconds <= 0:
            self.stats_canvas.create_oval(*CHART_OUTER_BOX, outline="#D1D5DB", width=2)
            self.stats_canvas.create_text(
                CHART_CENTER_X,
                CHART_CENTER_Y,
                text="暂无",
                fill="#6B7280",
                font=("Microsoft YaHei", 11),
            )
            if not summaries:
                render_tag_rows(self.overview_stats_frame, include_title=False)
                return

        start_angle = 90.0
        if chart_total_seconds > 0:
            callouts: List[Tuple[float, float, str, str]] = []

            def arrange_callouts(
                items: Sequence[Tuple[float, float, str, str]],
            ) -> List[Tuple[float, float, str, str, float]]:
                arranged = sorted(
                    (
                        (
                            angle,
                            percent,
                            label,
                            color,
                            max(
                                CHART_CALLOUT_MIN_Y,
                                min(CHART_CENTER_Y - math.sin(angle) * CHART_CALLOUT_RADIUS, CHART_CALLOUT_MAX_Y),
                            ),
                        )
                        for angle, percent, label, color in items
                    ),
                    key=lambda item: item[4],
                )
                for index in range(1, len(arranged)):
                    previous_y = arranged[index - 1][4]
                    if arranged[index][4] - previous_y < CHART_CALLOUT_GAP:
                        angle, percent, label, color, _y = arranged[index]
                        arranged[index] = (angle, percent, label, color, previous_y + CHART_CALLOUT_GAP)
                overflow = arranged[-1][4] - CHART_CALLOUT_MAX_Y if arranged else 0
                if overflow > 0:
                    arranged = [
                        (angle, percent, label, color, y - overflow)
                        for angle, percent, label, color, y in arranged
                    ]
                return arranged

            def arrange_horizontal_callouts(
                items: Sequence[Tuple[float, float, str, str]],
            ) -> List[Tuple[float, float, str, str, float]]:
                arranged = sorted(
                    (
                        (
                            angle,
                            percent,
                            label,
                            color,
                            max(100, min(CHART_CENTER_X + math.cos(angle) * CHART_CALLOUT_RADIUS, 440)),
                        )
                        for angle, percent, label, color in items
                    ),
                    key=lambda item: item[4],
                )
                for index in range(1, len(arranged)):
                    previous_x = arranged[index - 1][4]
                    if arranged[index][4] - previous_x < CHART_HORIZONTAL_CALLOUT_GAP:
                        angle, percent, label, color, _x = arranged[index]
                        arranged[index] = (angle, percent, label, color, previous_x + CHART_HORIZONTAL_CALLOUT_GAP)
                overflow = arranged[-1][4] - 440 if arranged else 0
                if overflow > 0:
                    arranged = [
                        (angle, percent, label, color, x - overflow)
                        for angle, percent, label, color, x in arranged
                    ]
                return arranged

            for summary in summaries:
                if summary.duration_seconds <= 0:
                    continue
                extent = 360.0 * summary.duration_seconds / chart_total_seconds
                self.stats_canvas.create_arc(
                    *CHART_OUTER_BOX,
                    start=start_angle,
                    extent=extent,
                    fill=summary.color,
                    outline="#FFFFFF",
                    width=2,
                )
                label_angle = math.radians(start_angle + extent / 2.0)
                percent = summary.duration_seconds / chart_total_seconds * 100.0
                callouts.append((label_angle, percent, summary.label, summary.color))
                start_angle += extent
            top_callouts = [item for item in callouts if math.sin(item[0]) > 0.62]
            bottom_callouts = [item for item in callouts if math.sin(item[0]) < -0.62]
            side_callouts = [item for item in callouts if -0.62 <= math.sin(item[0]) <= 0.62]
            left_callouts = [item for item in side_callouts if math.cos(item[0]) < 0]
            right_callouts = [item for item in side_callouts if math.cos(item[0]) >= 0]
            for label_angle, percent, label, color, text_y in arrange_callouts(left_callouts) + arrange_callouts(right_callouts):
                edge_x = CHART_CENTER_X + math.cos(label_angle) * CHART_LABEL_RADIUS
                edge_y = CHART_CENTER_Y - math.sin(label_angle) * CHART_LABEL_RADIUS
                outer_x = CHART_CENTER_X + math.cos(label_angle) * CHART_CALLOUT_RADIUS
                outer_y = CHART_CENTER_Y - math.sin(label_angle) * CHART_CALLOUT_RADIUS
                text_on_right = math.cos(label_angle) >= 0
                text_x = 390 if text_on_right else 150
                bend_x = text_x - 14 if text_on_right else text_x + 14
                anchor = tk.W if text_on_right else tk.E
                self.stats_canvas.create_line(
                    edge_x,
                    edge_y,
                    outer_x,
                    outer_y,
                    bend_x,
                    text_y,
                    text_x,
                    text_y,
                    fill="#94A3B8",
                    width=1,
                )
                self.stats_canvas.create_text(
                    text_x,
                    text_y,
                    text="{}\n{}  {:.1f}%".format(
                        label,
                        format_table_duration(percent / 100.0 * chart_total_seconds),
                        percent,
                    ),
                    fill="#334155",
                    font=("Microsoft YaHei", 8),
                    anchor=anchor,
                    justify=tk.LEFT if text_on_right else tk.RIGHT,
                    width=104,
                )
                self.stats_canvas.create_oval(
                    outer_x - 2,
                    outer_y - 2,
                    outer_x + 2,
                    outer_y + 2,
                    fill=color,
                    outline="#FFFFFF",
                    width=1,
                )
            for label_angle, percent, label, color, text_x in arrange_horizontal_callouts(top_callouts):
                edge_x = CHART_CENTER_X + math.cos(label_angle) * CHART_LABEL_RADIUS
                edge_y = CHART_CENTER_Y - math.sin(label_angle) * CHART_LABEL_RADIUS
                outer_x = CHART_CENTER_X + math.cos(label_angle) * CHART_CALLOUT_RADIUS
                outer_y = CHART_CENTER_Y - math.sin(label_angle) * CHART_CALLOUT_RADIUS
                self.stats_canvas.create_line(
                    edge_x,
                    edge_y,
                    outer_x,
                    outer_y,
                    text_x,
                    CHART_TOP_LABEL_Y + 18,
                    fill="#94A3B8",
                    width=1,
                )
                self.stats_canvas.create_text(
                    text_x,
                    CHART_TOP_LABEL_Y,
                    text="{}\n{}  {:.1f}%".format(
                        label,
                        format_table_duration(percent / 100.0 * chart_total_seconds),
                        percent,
                    ),
                    fill="#334155",
                    font=("Microsoft YaHei", 8),
                    anchor=tk.N,
                    justify=tk.CENTER,
                    width=78,
                )
                self.stats_canvas.create_oval(
                    outer_x - 2,
                    outer_y - 2,
                    outer_x + 2,
                    outer_y + 2,
                    fill=color,
                    outline="#FFFFFF",
                    width=1,
                )
            for label_angle, percent, label, color, text_x in arrange_horizontal_callouts(bottom_callouts):
                edge_x = CHART_CENTER_X + math.cos(label_angle) * CHART_LABEL_RADIUS
                edge_y = CHART_CENTER_Y - math.sin(label_angle) * CHART_LABEL_RADIUS
                outer_x = CHART_CENTER_X + math.cos(label_angle) * CHART_CALLOUT_RADIUS
                outer_y = CHART_CENTER_Y - math.sin(label_angle) * CHART_CALLOUT_RADIUS
                self.stats_canvas.create_line(
                    edge_x,
                    edge_y,
                    outer_x,
                    outer_y,
                    text_x,
                    CHART_BOTTOM_LABEL_Y - 18,
                    fill="#94A3B8",
                    width=1,
                )
                self.stats_canvas.create_text(
                    text_x,
                    CHART_BOTTOM_LABEL_Y,
                    text="{}\n{}  {:.1f}%".format(
                        label,
                        format_table_duration(percent / 100.0 * chart_total_seconds),
                        percent,
                    ),
                    fill="#334155",
                    font=("Microsoft YaHei", 8),
                    anchor=tk.S,
                    justify=tk.CENTER,
                    width=78,
                )
                self.stats_canvas.create_oval(
                    outer_x - 2,
                    outer_y - 2,
                    outer_x + 2,
                    outer_y + 2,
                    fill=color,
                    outline="#FFFFFF",
                    width=1,
                )
            self.stats_canvas.create_oval(*CHART_INNER_BOX, fill=PANEL, outline="#FFFFFF", width=2)
            self.stats_canvas.create_text(
                CHART_CENTER_X,
                CHART_CENTER_Y - 11,
                text="总时长",
                fill="#64748B",
                font=("Microsoft YaHei", 8),
            )
            self.stats_canvas.create_text(
                CHART_CENTER_X,
                CHART_CENTER_Y + 9,
                text=format_table_duration(chart_total_seconds),
                fill="#111827",
                font=("Microsoft YaHei", 10, "bold"),
            )

        render_tag_rows(self.overview_stats_frame, include_title=False)

    def record_current_time(self) -> None:
        self._run_action("记录当前时间", self._record_current_time)

    def _record_current_time(self) -> None:
        clicked_at = datetime.now().astimezone()
        record = self.store.record_click(
            self.name_var.get(),
            clicked_at,
            tag_name=self.tag_var.get(),
            tag_color=self.tag_color_var.get(),
            note=self.note_var.get(),
        )

        if record is None:
            self.status_var.set(
                "起点已设置为 {}，输入名称后再次点击即可保存时间段。".format(
                    format_display_datetime(clicked_at)
                )
            )
        else:
            if record.tag_name in self.hidden_tags:
                self.hidden_tags.remove(record.tag_name)
                self.store.set_hidden_tags(self.hidden_tags)
            self.name_var.set("")
            self.note_var.set("")
            self.current_date = record_display_date(record)
            self._refresh_records()
            self.status_var.set(
                "已保存“{}”（{}），本次点击已成为下一个时间段的起点。".format(
                    record.name, format_duration(record.duration_seconds)
                )
            )

    def _refresh_records(self) -> None:
        for label in self.tag_cell_labels.values():
            label.destroy()
        self.tag_cell_labels.clear()
        self.tag_cell_data.clear()
        self._clear_record_rows()
        records = self.store.list_records()
        self._refresh_tags(records)
        self._refresh_date_label()
        day_records = records_for_date(records, self.current_date)
        records_by_bucket = {bucket_id: [] for bucket_id, _label, _start, _end in TIME_BUCKETS}
        for record in sorted(day_records, key=lambda item: item.end_time):
            records_by_bucket[record_time_bucket(record)].append(record)
        if day_records:
            for bucket_id, label, _start, _end in TIME_BUCKETS:
                self._insert_separator_row(bucket_id, label)
                self.bucket_record_ids[bucket_id] = []
                for record in records_by_bucket[bucket_id]:
                    self.bucket_record_ids[bucket_id].append(
                        self._insert_record_row(record)
                    )
                if bucket_id in self.collapsed_buckets:
                    self._set_bucket_visibility(bucket_id, visible=False)
        self._render_tag_summary(day_records, summarize_records_by_tag(day_records))
        self._schedule_tag_cell_refresh()

    def edit_record(self, record_id: str, column: str = "name") -> None:
        if not is_record_item_id(record_id):
            return
        if column in {"start", "end"}:
            self._start_inline_time_edit(record_id, column)
            return
        self._run_action(
            "修改记录",
            lambda: self._edit_record(int(record_id)),
        )

    def _start_inline_time_edit(self, record_id: str, column: str) -> None:
        self._close_inline_time_editor()
        record = self.store.get_record(int(record_id))
        if record is None:
            messagebox.showwarning(APP_TITLE, "记录不存在或已被删除。", parent=self.root)
            return

        bbox = self.tree.bbox(record_id, column)
        if not bbox:
            self.tree.see(record_id)
            self.root.update_idletasks()
            bbox = self.tree.bbox(record_id, column)
        if not bbox:
            return

        x, y, width, height = bbox
        original_value = format_table_time(
            record.start_time if column == "start" else record.end_time
        )
        editor = tk.Entry(
            self.tree,
            bd=1,
            relief="solid",
            font=("Microsoft YaHei", 10),
            bg="#FFFFFF",
            fg="#111827",
        )
        editor.insert(0, original_value)
        editor.select_range(0, tk.END)
        editor.place(x=x + 1, y=y + 1, width=max(20, width - 2), height=max(20, height - 2))
        editor.focus_set()
        self.inline_time_editor = editor

        finished = False

        def finish(save: bool) -> str:
            nonlocal finished
            if finished:
                return "break"
            finished = True
            value = editor.get()
            self._close_inline_time_editor()
            if save:
                self._run_action(
                    "修改记录",
                    lambda: self._save_inline_time_edit(int(record_id), column, value),
                )
            return "break"

        editor.bind("<Return>", lambda _event: finish(True))
        editor.bind("<FocusOut>", lambda _event: finish(True))
        editor.bind("<Escape>", lambda _event: finish(False))

    def _close_inline_time_editor(self) -> None:
        if self.inline_time_editor is not None:
            editor = self.inline_time_editor
            self.inline_time_editor = None
            editor.destroy()

    def _save_inline_time_edit(self, record_id: int, column: str, value: str) -> None:
        record = self.store.get_record(record_id)
        if record is None:
            raise ValueError("记录不存在或已被删除。")
        start_time = record.start_time
        end_time = record.end_time
        if column == "start":
            start_time = parse_edited_datetime(value, record.start_time)
        else:
            end_time = parse_edited_datetime(value, record.end_time)

        updated = self.store.update_record(
            record_id,
            record.name,
            start_time,
            end_time,
            record.tag_name,
            record.tag_color,
            record.note,
        )
        self._refresh_records()
        item_id = str(updated.record_id)
        if self.tree.exists(item_id):
            self.tree.see(item_id)
        self.status_var.set(
            "已修改“{}”（{}）。".format(
                updated.name,
                format_duration(updated.duration_seconds),
            )
        )

    def _edit_record(self, record_id: int) -> None:
        record = self.store.get_record(record_id)
        if record is None:
            raise ValueError("记录不存在或已被删除。")

        def save_changes(
            name: str,
            start_text: str,
            end_text: str,
            tag_name: str,
            tag_color: str,
            note: str,
        ) -> None:
            updated = self.store.update_record(
                record_id,
                name,
                parse_edited_datetime(start_text, record.start_time),
                parse_edited_datetime(end_text, record.end_time),
                tag_name,
                tag_color,
                note,
            )
            self._refresh_records()
            item_id = str(updated.record_id)
            if self.tree.exists(item_id):
                self.tree.see(item_id)
            self.status_var.set(
                "已修改“{}”（{}）。".format(
                    updated.name,
                    format_duration(updated.duration_seconds),
                )
            )

        open_edit_dialog(
            self.root,
            name=record.name,
            start_time=format_display_datetime(record.start_time),
            end_time=format_display_datetime(record.end_time),
            tag_name=record.tag_name,
            tag_color=record.tag_color,
            tag_colors=self.tag_colors,
            note=record.note,
            save=save_changes,
        )

    def _refresh_status(self) -> None:
        previous_click = self.store.get_previous_click()
        if previous_click is None:
            self.status_var.set(
                "尚未设置起点，请点击一次“记录当前时间”；双击已有记录可修改。"
            )
        else:
            self.status_var.set(
                "当前起点：{}。输入名称后点击保存；双击记录可修改。".format(
                    format_display_datetime(previous_click)
                )
            )

    def delete_selected(self) -> None:
        self._run_action("删除记录", self._delete_selected)

    def _delete_selected(self, confirm: bool = True) -> None:
        selected = self.tree.selection()
        record_ids = [int(record_id) for record_id in selected if is_record_item_id(record_id)]
        if not record_ids:
            if confirm:
                messagebox.showinfo(APP_TITLE, "请先选择要删除的记录。", parent=self.root)
            return
        if confirm and not messagebox.askyesno(
            APP_TITLE,
            "确定删除选中的 {} 条记录吗？".format(len(record_ids)),
            parent=self.root,
        ):
            return
        self.store.delete_records(record_ids)
        self._refresh_records()

    def reset_start(self) -> None:
        self._run_action("重新设置起点", self._reset_start)

    def _reset_start(self) -> None:
        clicked_at = datetime.now().astimezone()
        record = self.store.record_reset_start(clicked_at)
        self.current_date = record_display_date(record)
        self._refresh_records()
        self.status_var.set(
            "起点已重新设置为 {}，并生成了一条不计入概览统计的标记记录。".format(
                format_display_datetime(clicked_at)
            )
        )

    def export_csv(self) -> None:
        self._run_action("导出 CSV", self._export_csv)

    def _export_csv(self) -> None:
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

        with open(target, "w", newline="", encoding="utf-8-sig") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(
                ("名称", "标签", "标签颜色", "开始时间", "结束时间", "时长", "时长（秒）", "备注")
            )
            for record in reversed(records):
                writer.writerow(
                    (
                        record.name,
                        record.tag_name,
                        record.tag_color,
                        format_datetime(record.start_time),
                        format_datetime(record.end_time),
                        format_duration(record.duration_seconds),
                        "{:.3f}".format(record.duration_seconds),
                        record.note,
                    )
                )

        messagebox.showinfo(APP_TITLE, "导出完成。", parent=self.root)

    def on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        try:
            self.store.close()
        except Exception:
            LOGGER.exception("关闭数据库时失败")
        finally:
            self.root.destroy()


def main() -> None:
    configure_logging()
    LOGGER.info("时间记录器启动")

    try:
        root = tk.Tk()
    except Exception:
        LOGGER.exception("创建桌面窗口失败")
        return

    try:
        store = TimeRecordStore(DEFAULT_DB_PATH)
        TimeRecorderApp(root, store)
    except Exception as error:
        LOGGER.exception("初始化应用失败")
        messagebox.showerror(
            APP_TITLE,
            "启动失败：{}\n\n错误日志：{}".format(error, DEFAULT_LOG_PATH),
            parent=root,
        )
        root.destroy()
        return

    root.mainloop()
    LOGGER.info("时间记录器退出")


if __name__ == "__main__":
    main()
