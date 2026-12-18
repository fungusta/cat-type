"""Chart periods for the Metrics page, shared by the Tk and SwiftUI windows.

Nothing here touches a UI toolkit: it turns usage counts, a range, a period
offset and the current time into the numbers and wording a chart shows.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from usage_metrics import UsageMetrics


HOUR_TICK_LABELS = {0: "12a", 6: "6a", 12: "12p", 18: "6p", 23: "11p"}


@dataclass(frozen=True)
class ChartPeriod:
    values: tuple[int, ...]
    labels: tuple[str | None, ...]
    exact_labels: tuple[str, ...]
    visible_count: int
    start: date
    end: date
    interval_label: str
    short_interval_label: str
    empty_message: str
    can_go_next: bool


def interval_label(start: date, end: date, *, today: date, short: bool = False) -> str:
    """The period's dates; ``short`` drops a year that is the current one."""
    month = "%b" if short and start.year == end.year == today.year else "%b %Y"
    if start == end:
        day_name = "Today" if end == today else end.strftime("%a")
        return f"{day_name} · {end.day} {end.strftime(month)}"
    if start.year == end.year and start.month == end.month:
        return f"{start.day}–{end.day} {end.strftime(month)}"
    if start.year == end.year:
        return (
            f"{start.day} {start.strftime('%b')}–"
            f"{end.day} {end.strftime(month)}"
        )
    return (
        f"{start.day} {start.strftime('%b %Y')}–"
        f"{end.day} {end.strftime('%b %Y')}"
    )


def hour_label(day: date, hour: int) -> str:
    def short_hour(value: int) -> str:
        suffix = "am" if value < 12 else "pm"
        return f"{value % 12 or 12}{suffix}"

    return (
        f"{day.strftime('%a')}, {day.day} {day.strftime('%b %Y')} · "
        f"{short_hour(hour)}–{short_hour((hour + 1) % 24)}"
    )


def chart_period(
    metrics: UsageMetrics, range_days: int, offset: int, now: datetime
) -> ChartPeriod:
    """The chart for ``range_days`` (1, 7 or 30), ``offset`` periods back from now."""
    today = now.date()
    offset = min(0, offset)
    period_end = today + timedelta(days=offset * range_days)
    if range_days == 1:
        values = metrics.hourly_series(period_end)
        labels = [HOUR_TICK_LABELS.get(hour) for hour in range(24)]
        exact_labels = [hour_label(period_end, hour) for hour in range(24)]
        visible_count = now.hour + 1 if period_end == today else 24
        start = end = period_end
        empty_message = (
            "No activity recorded today yet"
            if period_end == today
            else "No activity recorded on this day"
        )
    else:
        series = metrics.daily_series(range_days, ending_on=period_end)
        values = [count for _day, count in series]
        labels = [
            (
                day.strftime("%a")
                if range_days == 7
                else day.strftime("%d %b")
                if index % 5 == 0 or index == range_days - 1
                else None
            )
            for index, (day, _count) in enumerate(series)
        ]
        exact_labels = [
            f"{day.strftime('%a')}, {day.day} {day.strftime('%b %Y')}"
            for day, _count in series
        ]
        visible_count = len(values)
        start = series[0][0]
        end = series[-1][0]
        empty_message = "Start typing to see your daily rhythm"
    return ChartPeriod(
        values=tuple(values),
        labels=tuple(labels),
        exact_labels=tuple(exact_labels),
        visible_count=visible_count,
        start=start,
        end=end,
        interval_label=interval_label(start, end, today=today),
        short_interval_label=interval_label(start, end, today=today, short=True),
        empty_message=empty_message,
        can_go_next=offset < 0,
    )


def totals(metrics: UsageMetrics, today: date) -> dict[str, int]:
    week = metrics.daily_series(7, ending_on=today)
    return {
        "today": metrics.count_for_day(today),
        "week": sum(count for _day, count in week),
        "all_time": metrics.total_keystrokes,
    }


def to_payload(period: ChartPeriod) -> dict:
    return {
        "values": list(period.values),
        "labels": list(period.labels),
        "exact_labels": list(period.exact_labels),
        "visible_count": period.visible_count,
        "start": period.start.isoformat(),
        "end": period.end.isoformat(),
        "interval_label": period.interval_label,
        "short_interval_label": period.short_interval_label,
        "empty_message": period.empty_message,
        "can_go_next": period.can_go_next,
    }
