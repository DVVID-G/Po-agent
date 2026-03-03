"""
Canonical path and datetime helpers for raw transcript persistence (POAGENT-004).

Path convention per PRD F8: /Projects/{project-slug}/meetings/{YYYYMMDD_HHMM}/
In GCS the object name is relative to bucket (no leading slash).
"""

from datetime import datetime, timezone
from typing import Optional


def get_meeting_datetime_from_payload(
    occurred_at: Optional[str],
    fallback_fetched_at: str,
) -> datetime:
    """
    Derive meeting datetime for canonical path from event or fallback.

    Args:
        occurred_at: ISO 8601 timestamp from task payload (e.g. event time).
        fallback_fetched_at: ISO 8601 timestamp to use when occurred_at is missing or invalid.

    Returns:
        Datetime in UTC used to build YYYYMMDD_HHMM.
    """
    if occurred_at:
        try:
            # Parse ISO 8601 with optional Z or +00:00
            s = occurred_at.strip().replace("Z", "+00:00")
            if "+" in s or (s.count("-") >= 3 and "T" in s):
                dt = datetime.fromisoformat(s)
            else:
                dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except (ValueError, TypeError):
            pass
    try:
        s = fallback_fetched_at.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return datetime.now(timezone.utc)


def build_canonical_path(project_slug: str, meeting_datetime: datetime) -> str:
    """
    Build GCS object path prefix for raw transcript (no leading slash).

    Pattern: Projects/{project_slug}/meetings/{YYYYMMDD_HHMM}/
    Object name will be: {prefix}raw_transcript.json

    Args:
        project_slug: Project identifier from config or payload.
        meeting_datetime: Meeting datetime in UTC (used for YYYYMMDD_HHMM).

    Returns:
        Path segment such as "Projects/my-project/meetings/20250302_1200/".
    """
    if meeting_datetime.tzinfo is None:
        meeting_datetime = meeting_datetime.replace(tzinfo=timezone.utc)
    utc = meeting_datetime.astimezone(timezone.utc)
    slot = utc.strftime("%Y%m%d_%H%M")
    return f"Projects/{project_slug}/meetings/{slot}/"
