"""
Unit tests for payload parsing and validation (validation.py).
"""

import base64
import json
import pytest

from app.validation import (
    is_event_of_interest,
    parse_request_body,
    validate_and_extract,
)


def test_parse_request_body_empty():
    """Empty body returns error."""
    event, err = parse_request_body(b"")
    assert event is None
    assert "Empty" in err


def test_parse_request_body_invalid_json():
    """Invalid JSON returns error."""
    event, err = parse_request_body(b"not json")
    assert event is None
    assert "Invalid JSON" in err


def test_parse_request_body_direct_event():
    """Direct CloudEvents-style body is parsed."""
    body = json.dumps({
        "id": "ev-1",
        "type": "google.workspace.meet.transcript.v2.fileGenerated",
        "data": {"transcript": {"name": "conferenceRecords/cr123/transcripts/t456"}},
    }).encode("utf-8")
    event, err = parse_request_body(body)
    assert err is None
    assert event["type"] == "google.workspace.meet.transcript.v2.fileGenerated"
    assert event["data"]["transcript"]["name"] == "conferenceRecords/cr123/transcripts/t456"


def test_parse_request_body_pubsub_push():
    """Pub/Sub push format: message.data base64 decoded."""
    inner = {"id": "i1", "type": "google.workspace.meet.transcript.v2.ended", "data": {"conferenceRecord": {"name": "conferenceRecords/abc"}}}
    b64 = base64.b64encode(json.dumps(inner).encode("utf-8")).decode("ascii")
    body = json.dumps({"message": {"data": b64, "messageId": "msg1"}}).encode("utf-8")
    event, err = parse_request_body(body)
    assert err is None
    assert event["type"] == "google.workspace.meet.transcript.v2.ended"
    assert event["data"]["conferenceRecord"]["name"] == "conferenceRecords/abc"


def test_validate_and_extract_success_transcript():
    """Valid transcript event extracts conference_record_id."""
    event = {
        "id": "ev-1",
        "type": "google.workspace.meet.transcript.v2.fileGenerated",
        "data": {"transcript": {"name": "conferenceRecords/crXYZ/transcripts/tr1"}},
    }
    parsed, err = validate_and_extract(event)
    assert err is None
    assert parsed.conference_record_id == "crXYZ"
    assert parsed.event_type == "google.workspace.meet.transcript.v2.fileGenerated"
    assert parsed.raw_resource_name == "conferenceRecords/crXYZ/transcripts/tr1"


def test_validate_and_extract_success_conference_record():
    """Valid conferenceRecord event extracts ID."""
    event = {
        "type": "google.workspace.meet.conference.v2.ended",
        "data": {"conferenceRecord": {"name": "conferenceRecords/rec123"}},
    }
    parsed, err = validate_and_extract(event)
    assert err is None
    assert parsed.conference_record_id == "rec123"


def test_validate_and_extract_missing_type():
    """Missing event type returns error."""
    event = {"data": {"conferenceRecord": {"name": "conferenceRecords/x"}}}
    parsed, err = validate_and_extract(event)
    assert parsed is None
    assert "type" in err.lower()


def test_validate_and_extract_no_resource():
    """Event data with no known resource returns error."""
    event = {"type": "google.workspace.meet.transcript.v2.ended", "data": {}}
    parsed, err = validate_and_extract(event)
    assert parsed is None
    assert "resource" in err.lower() or "data" in err.lower()


def test_validate_and_extract_recording_name():
    """Recording resource name yields conference record ID."""
    event = {
        "type": "google.workspace.meet.recording.v2.fileGenerated",
        "data": {"recording": {"name": "conferenceRecords/rr/recordings/rec1"}},
    }
    parsed, err = validate_and_extract(event)
    assert err is None
    assert parsed.conference_record_id == "rr"


def test_is_event_of_interest():
    """Only transcript/recording ended or fileGenerated are of interest."""
    assert is_event_of_interest("google.workspace.meet.transcript.v2.fileGenerated") is True
    assert is_event_of_interest("google.workspace.meet.recording.v2.ended") is True
    assert is_event_of_interest("google.workspace.meet.conference.v2.started") is False
    assert is_event_of_interest("google.workspace.meet.participant.v2.joined") is False
