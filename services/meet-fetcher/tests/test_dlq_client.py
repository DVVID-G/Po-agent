"""Unit tests for DLQ client (dlq_client.py)."""

from app.schemas import TaskPayload
from app.dlq_client import build_dlq_message


def test_build_dlq_message():
    """DLQ message contains original payload plus reason and task_retry_count."""
    payload = TaskPayload(
        conference_record_id="cr1",
        event_type="google.workspace.meet.transcript.v2.fileGenerated",
        workspace_event_id="ev-1",
        occurred_at="2025-03-02T12:00:00Z",
        raw_resource_name="conferenceRecords/cr1/transcripts/t1",
        dedup_key="ev-1",
    )
    msg = build_dlq_message(payload, reason="Meet API 404", task_retry_count=4)
    assert msg["conference_record_id"] == "cr1"
    assert msg["workspace_event_id"] == "ev-1"
    assert msg["reason"] == "Meet API 404"
    assert msg["task_retry_count"] == 4
