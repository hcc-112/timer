import unittest
from datetime import date, datetime, timezone

from time_recorder import (
    TimeRecord,
    format_table_duration,
    format_table_tag,
    format_table_time,
    record_time_bucket,
    records_for_date,
    summarize_records_by_tag,
)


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
    def test_table_time_omits_date(self) -> None:
        value = datetime(2026, 7, 6, 9, 5, 3, tzinfo=timezone.utc)

        self.assertEqual(format_table_time(value), "09:05")

    def test_table_duration_omits_seconds(self) -> None:
        self.assertEqual(format_table_duration(3725), "01:02")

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


if __name__ == "__main__":
    unittest.main()
