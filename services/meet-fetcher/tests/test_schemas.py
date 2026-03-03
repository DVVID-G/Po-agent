"""Unit tests for request/response schemas (schemas.py)."""

import pytest

from app.schemas import RawTranscriptResponse, TaskPayload, TranscriptEntryOutput


def test_task_payload_required_conference_record_id():
    """TaskPayload requires conference_record_id."""
    with pytest.raises(ValueError):
        TaskPayload.model_validate({})
    p = TaskPayload.model_validate({"conference_record_id": "cr1"})
    assert p.conference_record_id == "cr1"
    assert p.event_type == ""
    assert p.dedup_key == ""


def test_task_payload_full():
    """TaskPayload accepts all queue contract fields."""
    p = TaskPayload.model_validate({
        "conference_record_id": "cr1",
        "event_type": "google.workspace.meet.transcript.v2.fileGenerated",
        "workspace_event_id": "ev-1",
        "occurred_at": "2025-03-02T12:00:00Z",
        "raw_resource_name": "conferenceRecords/cr1/transcripts/t1",
        "dedup_key": "ev-1",
    })
    assert p.conference_record_id == "cr1"
    assert p.workspace_event_id == "ev-1"
    assert p.occurred_at == "2025-03-02T12:00:00Z"


def test_raw_transcript_response_to_dict():
    """RawTranscriptResponse.to_dict() produces JSON-serializable structure."""
    r = RawTranscriptResponse(
        conference_record_id="cr1",
        workspace_event_id="ev-1",
        event_type="evt",
        dedup_key="dk",
        fetched_at="2025-03-02T12:00:00Z",
        status="ok",
        entries=[
            TranscriptEntryOutput(speaker="p1", start_time="0", end_time="1", text="Hello"),
        ],
    )
    d = r.to_dict()
    assert d["conference_record_id"] == "cr1"
    assert d["status"] == "ok"
    assert len(d["entries"]) == 1
    assert d["entries"][0]["text"] == "Hello"
