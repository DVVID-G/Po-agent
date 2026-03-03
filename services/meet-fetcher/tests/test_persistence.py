"""
Unit tests for canonical path and datetime helpers (persistence.py).
"""

from datetime import datetime, timezone

import pytest

from app.persistence import build_canonical_path, get_meeting_datetime_from_payload


def test_build_canonical_path():
    """build_canonical_path returns Projects/{slug}/meetings/{YYYYMMDD_HHMM}/."""
    dt = datetime(2025, 3, 2, 12, 0, 0, tzinfo=timezone.utc)
    path = build_canonical_path("my-project", dt)
    assert path == "Projects/my-project/meetings/20250302_1200/"


def test_build_canonical_path_naive_utc():
    """Naive datetime is treated as UTC."""
    dt = datetime(2025, 3, 2, 12, 0, 0)
    path = build_canonical_path("default", dt)
    assert path == "Projects/default/meetings/20250302_1200/"


def test_build_canonical_path_single_digit_month_day():
    """Single-digit month/day are zero-padded."""
    dt = datetime(2025, 1, 5, 9, 5, 0, tzinfo=timezone.utc)
    path = build_canonical_path("proj", dt)
    assert path == "Projects/proj/meetings/20250105_0905/"


def test_get_meeting_datetime_from_payload_iso8601():
    """Parses ISO 8601 occurred_at."""
    dt = get_meeting_datetime_from_payload(
        "2025-03-02T12:00:00.000Z",
        "2025-01-01T00:00:00Z",
    )
    assert dt.year == 2025 and dt.month == 3 and dt.day == 2
    assert dt.hour == 12 and dt.minute == 0
    assert dt.tzinfo == timezone.utc


def test_get_meeting_datetime_from_payload_iso8601_with_offset():
    """Parses ISO 8601 with +00:00 offset."""
    dt = get_meeting_datetime_from_payload(
        "2025-03-02T14:30:00+00:00",
        "2025-01-01T00:00:00Z",
    )
    assert dt.hour == 14 and dt.minute == 30
    assert dt.tzinfo == timezone.utc


def test_get_meeting_datetime_from_payload_none_uses_fallback():
    """When occurred_at is None, uses fallback_fetched_at."""
    dt = get_meeting_datetime_from_payload(
        None,
        "2025-06-15T09:45:00Z",
    )
    assert dt.year == 2025 and dt.month == 6 and dt.day == 15
    assert dt.hour == 9 and dt.minute == 45


def test_get_meeting_datetime_from_payload_invalid_uses_fallback():
    """When occurred_at is invalid, uses fallback_fetched_at."""
    dt = get_meeting_datetime_from_payload(
        "not-a-date",
        "2025-06-15T09:45:00Z",
    )
    assert dt.year == 2025 and dt.month == 6 and dt.day == 15


def test_get_meeting_datetime_from_payload_both_invalid_uses_now():
    """When both are invalid, returns current time (UTC)."""
    dt = get_meeting_datetime_from_payload("x", "y")
    assert dt.tzinfo == timezone.utc
    # Should be roughly "now" (within last minute)
    now = datetime.now(timezone.utc)
    assert abs((dt - now).total_seconds()) < 60
