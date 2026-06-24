"""Tests for the time recorder's persistence and formatting logic."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from time_recorder import (
    TimeRecordStore,
    format_datetime,
    format_duration,
    parse_edited_datetime,
)


class TimeRecordStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "records.db"
        self.store = TimeRecordStore(self.database_path)

    def tearDown(self) -> None:
        self.store.close()
        self.temp_dir.cleanup()

    def test_first_click_sets_start_and_second_click_creates_record(self) -> None:
        start = datetime(2026, 6, 23, 8, 0, tzinfo=timezone.utc)
        end = start + timedelta(minutes=12, seconds=5)

        self.assertIsNone(self.store.record_click("", start))
        record = self.store.record_click(" 编写测试 ", end, note=" 核心逻辑 ")

        self.assertIsNotNone(record)
        assert record is not None
        self.assertEqual(record.name, "编写测试")
        self.assertEqual(record.start_time, start)
        self.assertEqual(record.end_time, end)
        self.assertEqual(record.duration_seconds, 725.0)
        self.assertEqual(record.note, "核心逻辑")
        self.assertEqual(self.store.get_previous_click(), end)
        self.assertEqual(self.store.list_records(), [record])

    def test_empty_name_does_not_move_an_existing_start(self) -> None:
        start = datetime(2026, 6, 23, 8, 0, tzinfo=timezone.utc)
        self.store.set_previous_click(start)

        with self.assertRaisesRegex(ValueError, "请输入时间段名称"):
            self.store.record_click("   ", start + timedelta(seconds=30))

        self.assertEqual(self.store.get_previous_click(), start)
        self.assertEqual(self.store.list_records(), [])

    def test_delete_and_clear_start_are_persisted(self) -> None:
        start = datetime(2026, 6, 23, 8, 0, tzinfo=timezone.utc)
        self.store.record_click("", start)
        record = self.store.record_click("工作", start + timedelta(minutes=1))
        assert record is not None

        self.store.delete_records([record.record_id])
        self.store.clear_previous_click()

        self.assertEqual(self.store.list_records(), [])
        self.assertIsNone(self.store.get_previous_click())

    def test_update_record_changes_name_times_note_and_duration(self) -> None:
        start = datetime(2026, 6, 23, 8, 0, tzinfo=timezone.utc)
        self.store.record_click("", start)
        record = self.store.record_click("旧名称", start + timedelta(minutes=1))
        assert record is not None

        new_start = start + timedelta(minutes=5)
        new_end = new_start + timedelta(minutes=30)
        updated = self.store.update_record(
            record.record_id,
            " 新名称 ",
            new_start,
            new_end,
            " 修改后的备注 ",
        )

        self.assertEqual(updated.name, "新名称")
        self.assertEqual(updated.note, "修改后的备注")
        self.assertEqual(updated.duration_seconds, 1800.0)
        self.assertEqual(self.store.get_record(record.record_id), updated)

    def test_update_rejects_end_before_start(self) -> None:
        start = datetime(2026, 6, 23, 8, 0, tzinfo=timezone.utc)
        self.store.record_click("", start)
        record = self.store.record_click("工作", start + timedelta(minutes=1))
        assert record is not None

        with self.assertRaisesRegex(ValueError, "结束时间不能早于开始时间"):
            self.store.update_record(
                record.record_id,
                "工作",
                start + timedelta(hours=1),
                start,
            )

    def test_existing_database_is_migrated_with_empty_notes(self) -> None:
        legacy_path = Path(self.temp_dir.name) / "legacy.db"
        connection = sqlite3.connect(str(legacy_path))
        connection.execute(
            """
            CREATE TABLE time_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                start_time TEXT NOT NULL,
                end_time TEXT NOT NULL,
                duration_seconds REAL NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        start = datetime(2026, 6, 23, 8, 0, tzinfo=timezone.utc)
        end = start + timedelta(minutes=1)
        connection.execute(
            """
            INSERT INTO time_records(
                name, start_time, end_time, duration_seconds, created_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            ("旧记录", start.isoformat(), end.isoformat(), 60.0, end.isoformat()),
        )
        connection.commit()
        connection.close()

        legacy_store = TimeRecordStore(legacy_path)
        try:
            records = legacy_store.list_records()
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0].note, "")
            columns = {
                row[1]
                for row in legacy_store.connection.execute(
                    "PRAGMA table_info(time_records)"
                )
            }
            self.assertIn("note", columns)
        finally:
            legacy_store.close()


class FormattingTests(unittest.TestCase):
    def test_format_duration(self) -> None:
        self.assertEqual(format_duration(3661.2), "01:01:01")
        self.assertEqual(format_duration(-10), "00:00:00")

    def test_format_datetime(self) -> None:
        value = datetime(2026, 6, 23, 9, 8, 7)
        self.assertEqual(format_datetime(value), "2026-06-23 09:08:07")

    def test_parse_edited_datetime_preserves_timezone(self) -> None:
        original = datetime(2026, 6, 23, 9, 8, 7, 123456, tzinfo=timezone.utc)
        self.assertIs(parse_edited_datetime(format_datetime(original), original), original)
        parsed = parse_edited_datetime("2026-06-24 10:20:30", original)
        self.assertEqual(parsed, datetime(2026, 6, 24, 10, 20, 30, tzinfo=timezone.utc))

    def test_parse_edited_datetime_rejects_invalid_text(self) -> None:
        original = datetime(2026, 6, 23, 9, 8, 7)
        with self.assertRaisesRegex(ValueError, "时间格式应为"):
            parse_edited_datetime("明天下午", original)


if __name__ == "__main__":
    unittest.main()
