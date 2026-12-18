from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone

from cat_accessories import ACCESSORY_BY_ID, ACCESSORY_SLOTS, mixed_outfit
from metrics_chart import chart_period, interval_label, to_payload, totals
from usage_metrics import UsageMetrics


TZ = timezone(timedelta(hours=8))
NOW = datetime(2026, 12, 18, 9, 30, tzinfo=TZ)


def metrics_with(daily: dict[str, int], hourly: dict[str, int] | None = None) -> UsageMetrics:
    return UsageMetrics(
        total_keystrokes=sum(daily.values()) + 1000,
        daily=dict(daily),
        hourly=dict(hourly or {}),
    )


class ChartPeriodTests(unittest.TestCase):
    def test_one_day_today_counts_only_elapsed_hours(self) -> None:
        period = chart_period(metrics_with({}), 1, 0, NOW)

        self.assertEqual(len(period.values), 24)
        self.assertEqual(period.visible_count, 10)
        self.assertEqual(period.interval_label, "Today · 18 Dec 2026")
        self.assertEqual(period.short_interval_label, "Today · 18 Dec")
        self.assertEqual(period.empty_message, "No activity recorded today yet")
        self.assertEqual(period.labels[0], "12a")
        self.assertIsNone(period.labels[1])
        self.assertEqual(period.exact_labels[9], "Fri, 18 Dec 2026 · 9am–10am")

    def test_one_day_in_the_past_shows_all_hours(self) -> None:
        period = chart_period(metrics_with({}), 1, -1, NOW)

        self.assertEqual(period.visible_count, 24)
        self.assertEqual(period.start, date(2026, 12, 17))
        self.assertEqual(period.empty_message, "No activity recorded on this day")

    def test_seven_days_labels_weekdays(self) -> None:
        period = chart_period(metrics_with({"2026-12-18": 5}), 7, 0, NOW)

        self.assertEqual(
            period.labels, ("Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri")
        )
        self.assertEqual(period.values[-1], 5)
        self.assertEqual(period.start, date(2026, 12, 12))
        self.assertEqual(period.end, date(2026, 12, 18))
        self.assertEqual(period.interval_label, "12–18 Dec 2026")
        self.assertFalse(period.can_go_next)
        self.assertEqual(period.empty_message, "Start typing to see your daily rhythm")

    def test_previous_period_can_go_next(self) -> None:
        period = chart_period(metrics_with({}), 7, -1, NOW)

        self.assertTrue(period.can_go_next)
        self.assertEqual(period.end, date(2026, 12, 11))

    def test_thirty_day_labels_every_fifth(self) -> None:
        period = chart_period(metrics_with({}), 30, 0, NOW)

        labelled = [index for index, label in enumerate(period.labels) if label is not None]
        self.assertEqual(labelled, [0, 5, 10, 15, 20, 25, 29])
        self.assertEqual(period.labels[29], "18 Dec")

    def test_chart_period_uses_given_now(self) -> None:
        before = chart_period(metrics_with({}), 7, 0, datetime(2026, 12, 18, 23, 59, tzinfo=TZ))
        after = chart_period(metrics_with({}), 7, 0, datetime(2026, 12, 19, 0, 1, tzinfo=TZ))

        self.assertEqual(before.end, date(2026, 12, 18))
        self.assertEqual(after.end, date(2026, 12, 19))

    def test_positive_offset_is_clamped_to_now(self) -> None:
        period = chart_period(metrics_with({}), 7, 3, NOW)

        self.assertEqual(period.end, date(2026, 12, 18))
        self.assertFalse(period.can_go_next)

    def test_to_payload_uses_iso_dates_and_lists(self) -> None:
        payload = to_payload(chart_period(metrics_with({}), 7, 0, NOW))

        self.assertEqual(payload["start"], "2026-12-12")
        self.assertEqual(payload["end"], "2026-12-18")
        self.assertIsInstance(payload["values"], list)
        self.assertEqual(len(payload["exact_labels"]), 7)

    def test_interval_label_across_years(self) -> None:
        self.assertEqual(
            interval_label(date(2025, 12, 20), date(2026, 1, 18), today=date(2026, 1, 18)),
            "20 Dec 2025–18 Jan 2026",
        )


class TotalsTests(unittest.TestCase):
    def test_totals(self) -> None:
        metrics = metrics_with({"2026-12-18": 7, "2026-12-15": 3, "2026-12-01": 50})

        self.assertEqual(
            totals(metrics, date(2026, 12, 18)),
            {"today": 7, "week": 10, "all_time": metrics.total_keystrokes},
        )


class MixedOutfitTests(unittest.TestCase):
    def test_mixed_outfit_only_unlocked(self) -> None:
        hat = next(item for item in ACCESSORY_BY_ID.values() if item.slot == "hat")
        current = {slot: "none" for slot in ACCESSORY_SLOTS}
        current["glasses"] = "keep-me"

        outfit = mixed_outfit({hat.id}, current, choice=lambda options: options[0])

        self.assertEqual(outfit["hat"], hat.id)
        self.assertEqual(outfit["glasses"], "keep-me")
        self.assertEqual(set(outfit), set(ACCESSORY_SLOTS))


if __name__ == "__main__":
    unittest.main()
