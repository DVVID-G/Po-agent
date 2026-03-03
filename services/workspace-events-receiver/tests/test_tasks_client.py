"""
Unit tests for Cloud Tasks payload building (tasks_client.py).

We do not call the real Cloud Tasks API; we only test build_task_payload.
"""

import pytest

from app.tasks_client import build_task_payload
from app.validation import ParsedEvent


def test_build_task_payload():
    """Payload contains conference_record_id, dedup_key, and metadata."""
    parsed = ParsedEvent(
        conference_record_id="cr123",
        event_type="google.workspace.meet.transcript.v2.fileGenerated",
        workspace_event_id="ev-456",
        occurred_at="2025-03-02T12:00:00Z",
        raw_resource_name="conferenceRecords/cr123/transcripts/t1",
    )
    payload = build_task_payload(parsed)
    assert payload["conference_record_id"] == "cr123"
    assert payload["event_type"] == parsed.event_type
    assert payload["workspace_event_id"] == "ev-456"
    assert payload["occurred_at"] == "2025-03-02T12:00:00Z"
    assert payload["raw_resource_name"] == "conferenceRecords/cr123/transcripts/t1"
    assert "dedup_key" in payload
    assert payload["dedup_key"] == "ev-456"


def test_build_task_payload_dedup_key_fallback():
    """When workspace_event_id is empty, dedup_key uses conference_record_id and event_type."""
    parsed = ParsedEvent(
        conference_record_id="cr99",
        event_type="google.workspace.meet.recording.v2.ended",
        workspace_event_id="",
        occurred_at=None,
        raw_resource_name="conferenceRecords/cr99/recordings/r1",
    )
    payload = build_task_payload(parsed)
    assert payload["dedup_key"] == "cr99:google.workspace.meet.recording.v2.ended:"
