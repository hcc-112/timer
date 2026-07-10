import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from time_recorder import (
    TimeRecord,
    TimeRecorderApp,
    TimeRecordStore,
    effective_duration_seconds,
    format_table_duration,
    format_table_tag,
    format_table_time,
    parse_edited_datetime,
    record_time_bucket,
    records_for_date,
    summarize_records_by_tag,
    total_record_duration_seconds,
)


class FakeTree:
    def __init__(self, root_items, detached_items):
        self.root_items = list(root_items)
        self.items = set(root_items) | set(detached_items)

    def exists(self, item_id):
        return item_id in self.items

    def delete(self, *item_ids):
        for item_id in item_ids:
            if item_id not in self.items:
                raise AssertionError("missing tree item {}".format(item_id))
            self.items.remove(item_id)
            if item_id in self.root_items:
                self.root_items.remove(item_id)

    def get_children(self):
        return tuple(self.root_items)


def make_record(
    record_id: int,
    start: datetime,
    end: datetime,
    duration_seconds: float = 60.0,
    tag_name: str = "",
    tag_color: str = "#DBEAFE",
) -> TimeRecord:
    return TimeRecord(
        record_id=record_id,
        name="record {}".format(record_id),
        start_time=start,
        end_time=end,
        duration_seconds=duration_seconds,
        tag_name=tag_name,
        tag_color=tag_color,
    )


class DatePageLogicTests(unittest.TestCase):
    def test_clear_record_rows_deletes_detached_bucket_items(self) -> None:
        app = object.__new__(TimeRecorderApp)
        app.tree = FakeTree(["separator_morning", "2"], ["1"])
        app.bucket_record_ids = {"morning": ["1", "2"]}

        app._clear_record_rows()

        self.assertEqual(app.tree.items, set())
        self.assertEqual(app.bucket_record_ids, {})

    def test_table_time_omits_date(self) -> None:
        value = datetime(2026, 7, 6, 9, 5, 3, tzinfo=timezone.utc)

        self.assertEqual(format_table_time(value), "09:05")

    def test_parse_edited_datetime_accepts_table_time(self) -> None:
        original = datetime(2026, 7, 6, 10, 5, 42, tzinfo=timezone.utc)

        parsed = parse_edited_datetime("09:30", original)

        self.assertEqual(parsed, datetime(2026, 7, 6, 9, 30, tzinfo=timezone.utc))

    def test_table_duration_uses_hour_minute_text(self) -> None:
        self.assertEqual(format_table_duration(3725), "1h 02min")

    def test_table_tag_omits_color_marker(self) -> None:
        record = make_record(
            1,
            datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc),
            datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc),
            tag_name="工作",
            tag_color="#DCFCE7",
        )

        self.assertEqual(format_table_tag(record), "工作")

    def test_records_belong_to_end_date(self) -> None:
        record = make_record(
            1,
            datetime(2026, 7, 5, 23, 50, tzinfo=timezone.utc),
            datetime(2026, 7, 6, 0, 10, tzinfo=timezone.utc),
        )

        self.assertEqual(records_for_date([record], date(2026, 7, 5)), [])
        self.assertEqual(records_for_date([record], date(2026, 7, 6)), [record])

    def test_records_for_date_filters_current_page(self) -> None:
        first = make_record(
            1,
            datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc),
            datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc),
        )
        second = make_record(
            2,
            datetime(2026, 7, 7, 9, 0, tzinfo=timezone.utc),
            datetime(2026, 7, 7, 10, 0, tzinfo=timezone.utc),
        )

        self.assertEqual(records_for_date([first, second], date(2026, 7, 6)), [first])

    def test_record_time_bucket_uses_end_time_boundaries(self) -> None:
        base_start = datetime(2026, 7, 6, 8, 0, tzinfo=timezone.utc)

        self.assertEqual(
            record_time_bucket(make_record(1, base_start, datetime(2026, 7, 6, 11, 59, tzinfo=timezone.utc))),
            "morning",
        )
        self.assertEqual(
            record_time_bucket(make_record(2, base_start, datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc))),
            "afternoon",
        )
        self.assertEqual(
            record_time_bucket(make_record(3, base_start, datetime(2026, 7, 6, 17, 59, tzinfo=timezone.utc))),
            "afternoon",
        )
        self.assertEqual(
            record_time_bucket(make_record(4, base_start, datetime(2026, 7, 6, 18, 0, tzinfo=timezone.utc))),
            "evening",
        )

    def test_summarize_records_by_tag_groups_empty_tags_as_untagged(self) -> None:
        records = [
            make_record(
                1,
                datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc),
                datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc),
                duration_seconds=120.0,
                tag_name="工作",
                tag_color="#DCFCE7",
            ),
            make_record(
                2,
                datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc),
                datetime(2026, 7, 6, 11, 0, tzinfo=timezone.utc),
                duration_seconds=60.0,
                tag_name="工作",
                tag_color="#FEF9C3",
            ),
            make_record(
                3,
                datetime(2026, 7, 6, 11, 0, tzinfo=timezone.utc),
                datetime(2026, 7, 6, 12, 0, tzinfo=timezone.utc),
                duration_seconds=30.0,
            ),
        ]

        summaries = {summary.label: summary for summary in summarize_records_by_tag(records)}

        self.assertEqual(summaries["工作"].duration_seconds, 180.0)
        self.assertEqual(summaries["工作"].color, "#DCFCE7")
        self.assertEqual(summaries["未标记"].duration_seconds, 30.0)
        self.assertEqual(summaries["未标记"].color, "#E5E7EB")

    def test_summarize_records_by_tag_keeps_zero_duration_tags(self) -> None:
        records = [
            make_record(
                1,
                datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc),
                datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc),
                duration_seconds=0.0,
                tag_name="重置",
                tag_color="#E5E7EB",
            ),
            make_record(
                2,
                datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc),
                datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc),
                duration_seconds=60.0,
                tag_name="工作",
                tag_color="#DCFCE7",
            ),
        ]

        summaries = {summary.label: summary for summary in summarize_records_by_tag(records)}

        self.assertEqual(set(summaries), {"工作", "重置"})
        self.assertEqual(summaries["工作"].duration_seconds, 60.0)
        self.assertEqual(summaries["重置"].duration_seconds, 0.0)

    def test_total_record_duration_uses_effective_durations(self) -> None:
        records = [
            make_record(
                1,
                datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc),
                datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc),
                duration_seconds=120.0,
            ),
            TimeRecord(
                record_id=2,
                name="-",
                start_time=datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc),
                end_time=datetime(2026, 7, 6, 11, 0, tzinfo=timezone.utc),
                duration_seconds=3600.0,
                note="",
            ),
        ]

        self.assertEqual(total_record_duration_seconds(records), 120.0)

    def test_reset_marker_is_effectively_zero_even_with_stored_duration(self) -> None:
        record = TimeRecord(
            record_id=1,
            name="重新设置起点",
            start_time=datetime(2026, 7, 6, 16, 42, tzinfo=timezone.utc),
            end_time=datetime(2026, 7, 7, 16, 42, tzinfo=timezone.utc),
            duration_seconds=86400.0,
            note="",
        )

        self.assertEqual(effective_duration_seconds(record), 0.0)
        summaries = {summary.label: summary for summary in summarize_records_by_tag([record])}
        self.assertEqual(summaries["未标记"].duration_seconds, 0.0)

    def test_delete_records_resets_previous_click_to_latest_remaining_end(self) -> None:
        first_start = datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc)
        first_end = datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc)
        second_end = datetime(2026, 7, 6, 11, 0, tzinfo=timezone.utc)
        with TemporaryDirectory() as directory:
            store = TimeRecordStore(Path(directory) / "records.db")
            try:
                store.set_previous_click(first_start)
                first_record = store.record_click("first", first_end)
                second_record = store.record_click("second", second_end)

                self.assertIsNotNone(first_record)
                self.assertIsNotNone(second_record)
                store.delete_records([second_record.record_id])

                self.assertEqual(store.get_previous_click(), first_end)
            finally:
                store.close()

    def test_delete_records_clears_previous_click_when_no_records_remain(self) -> None:
        start_at = datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc)
        end_at = datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc)
        with TemporaryDirectory() as directory:
            store = TimeRecordStore(Path(directory) / "records.db")
            try:
                store.set_previous_click(start_at)
                record = store.record_click("work", end_at)

                self.assertIsNotNone(record)
                store.delete_records([record.record_id])

                self.assertIsNone(store.get_previous_click())
            finally:
                store.close()

    def test_record_reset_start_creates_zero_duration_marker(self) -> None:
        start_at = datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc)
        clicked_at = datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc)
        with TemporaryDirectory() as directory:
            store = TimeRecordStore(Path(directory) / "records.db")
            try:
                store.set_previous_click(start_at)
                record = store.record_reset_start(clicked_at)
                records = store.list_records()

                self.assertEqual(store.get_previous_click(), clicked_at)
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0], record)
                self.assertEqual(record.name, "-")
                self.assertEqual(record.start_time, start_at)
                self.assertEqual(record.end_time, clicked_at)
                self.assertEqual(record.duration_seconds, 3600.0)
                self.assertEqual(effective_duration_seconds(record), 0.0)
            finally:
                store.close()

    def test_reset_start_uses_edited_latest_record_end_time(self) -> None:
        start_at = datetime(2026, 7, 6, 8, 0, tzinfo=timezone.utc)
        original_end = datetime(2026, 7, 6, 10, 0, tzinfo=timezone.utc)
        edited_end = datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc)
        reset_at = datetime(2026, 7, 6, 11, 0, tzinfo=timezone.utc)
        with TemporaryDirectory() as directory:
            store = TimeRecordStore(Path(directory) / "records.db")
            try:
                store.set_previous_click(start_at)
                work_record = store.record_click("work", original_end)
                self.assertIsNotNone(work_record)

                store.update_record(
                    work_record.record_id,
                    work_record.name,
                    work_record.start_time,
                    edited_end,
                    work_record.tag_name,
                    work_record.tag_color,
                    work_record.note,
                )
                reset_record = store.record_reset_start(reset_at)

                self.assertEqual(store.get_previous_click(), reset_at)
                self.assertEqual(reset_record.start_time, edited_end)
                self.assertEqual(reset_record.end_time, reset_at)
                self.assertEqual(reset_record.duration_seconds, 7200.0)
            finally:
                store.close()

    def test_list_records_keeps_reset_marker_display_duration(self) -> None:
        clicked_at = datetime(2026, 7, 6, 9, 0, tzinfo=timezone.utc)
        with TemporaryDirectory() as directory:
            store = TimeRecordStore(Path(directory) / "records.db")
            try:
                store.connection.execute(
                    """
                    INSERT INTO time_records(
                        name, start_time, end_time, duration_seconds,
                        tag_name, tag_color, note, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        "重新设置起点",
                        clicked_at.isoformat(),
                        clicked_at.isoformat(),
                        86400.0,
                        "",
                        "#E5E7EB",
                        "",
                        clicked_at.isoformat(),
                    ),
                )
                store.connection.commit()

                record = store.list_records()[0]
                self.assertEqual(record.duration_seconds, 86400.0)
                self.assertEqual(effective_duration_seconds(record), 0.0)
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
