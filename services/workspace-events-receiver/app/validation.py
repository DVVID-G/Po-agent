"""
Payload validation and conference record ID extraction for Workspace Events.

Supports both:
- Pub/Sub push format: body.message.data (base64) contains the event JSON.
- Direct CloudEvents-style body when event is POSTed as JSON.
"""

import base64
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from app.config import MEET_EVENT_TYPES_OF_INTEREST


# Resource name patterns: conferenceRecords/ID or conferenceRecords/ID/...
CONFERENCE_RECORD_PREFIX = "conferenceRecords/"
CONFERENCE_RECORD_ID_PATTERN = re.compile(r"^conferenceRecords/([^/]+)(/|$)")


@dataclass
class ParsedEvent:
    """Parsed Workspace/Meet event ready for enqueueing."""

    conference_record_id: str
    event_type: str
    workspace_event_id: str
    occurred_at: Optional[str]
    raw_resource_name: str  # e.g. conferenceRecords/xxx or conferenceRecords/xxx/transcripts/yyy


def _extract_conference_record_id_from_name(resource_name: str) -> Optional[str]:
    """
    Extract conference record ID from a Meet resource name.

    Examples:
        conferenceRecords/kRyYx8b7vNDsLpR1tG_cNjFUQBoBRhHIMoGJAJkBCQ -> kRyYx8b7vNDsLpR1tG_cNjFUQBoBRhHIMoGJAJkBCQ
        conferenceRecords/xxx/transcripts/yyy -> xxx
        conferenceRecords/xxx/recordings/zzz -> xxx
    """
    if not resource_name or not resource_name.startswith(CONFERENCE_RECORD_PREFIX):
        return None
    match = CONFERENCE_RECORD_ID_PATTERN.match(resource_name)
    return match.group(1) if match else None


def _get_resource_name_from_event_data(data: Dict[str, Any]) -> Optional[str]:
    """
    Get the resource name from Workspace Meet event data payload.

    Event data can have: conferenceRecord.name, transcript.name, recording.name,
    participantSession.name, smartNote.name. All contain or imply conference record.
    """
    # Direct conference record
    cr = data.get("conferenceRecord")
    if isinstance(cr, dict) and cr.get("name"):
        return cr["name"]

    # Transcript: conferenceRecords/ID/transcripts/TRANSCRIPT_ID
    tr = data.get("transcript")
    if isinstance(tr, dict) and tr.get("name"):
        return tr["name"]

    # Recording
    rec = data.get("recording")
    if isinstance(rec, dict) and rec.get("name"):
        return rec["name"]

    # Smart note
    sn = data.get("smartNote")
    if isinstance(sn, dict) and sn.get("name"):
        return sn["name"]

    # Participant session: conferenceRecords/ID/participants/PID/participantSessions/SID
    ps = data.get("participantSession")
    if isinstance(ps, dict) and ps.get("name"):
        return ps["name"]

    return None


def parse_request_body(body: bytes) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """
    Parse incoming request body.

    Supports:
    1. Pub/Sub push: {"message": {"data": "<base64>", "messageId": "...", ...}}
    2. Direct JSON: CloudEvents-style event with "data" and optional "id", "type", "time"

    Returns (event_dict, error_message). If error_message is set, event_dict is None.
    """
    if not body:
        return None, "Empty body"

    try:
        raw = json.loads(body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        return None, f"Invalid JSON: {e!s}"

    if not isinstance(raw, dict):
        return None, "Body must be a JSON object"

    # Pub/Sub push format
    message = raw.get("message")
    if isinstance(message, dict):
        b64 = message.get("data")
        if b64 is None:
            return None, "Pub/Sub message missing 'data'"
        try:
            decoded = base64.b64decode(b64, validate=True)
        except Exception as e:
            return None, f"Invalid base64 in message.data: {e!s}"
        try:
            event = json.loads(decoded.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            return None, f"Invalid JSON in message.data: {e!s}"
        if not isinstance(event, dict):
            return None, "Decoded message.data must be a JSON object"
        return event, None

    # Direct event (CloudEvents-style)
    if "data" in raw or "conferenceRecord" in raw or "transcript" in raw or "recording" in raw:
        return raw, None

    return None, "Unknown payload format: expected Pub/Sub message or event with 'data' or resource fields"


def validate_and_extract(event: Dict[str, Any]) -> Tuple[Optional[ParsedEvent], Optional[str]]:
    """
    Validate event structure and extract conference record ID and metadata.

    Returns (ParsedEvent, error_message). If error_message is set, ParsedEvent is None.
    """
    # Event type (CloudEvents: "type"; some payloads may have "eventType")
    event_type = event.get("type") or event.get("eventType") or ""
    if not event_type:
        return None, "Missing event type ('type' or 'eventType')"

    # Event ID for idempotency
    workspace_event_id = event.get("id") or event.get("eventId") or event.get("messageId") or ""
    if not workspace_event_id and "message" in event:
        workspace_event_id = event.get("message", {}).get("messageId", "")
    if not workspace_event_id:
        workspace_event_id = ""  # Allow empty; consumer can use other fields

    # Time (optional)
    occurred_at = event.get("time") or event.get("occurredTime") or None

    # Data payload (CloudEvents "data"; or top-level if direct)
    data = event.get("data")
    if data is None and ("conferenceRecord" in event or "transcript" in event or "recording" in event):
        data = event
    if not isinstance(data, dict):
        return None, "Missing or invalid event 'data'"

    resource_name = _get_resource_name_from_event_data(data)
    if not resource_name:
        return None, "Event data has no known resource (conferenceRecord, transcript, recording, etc.)"

    conference_record_id = _extract_conference_record_id_from_name(resource_name)
    if not conference_record_id:
        return None, f"Could not extract conference record ID from resource name: {resource_name!r}"

    return (
        ParsedEvent(
            conference_record_id=conference_record_id,
            event_type=event_type,
            workspace_event_id=workspace_event_id,
            occurred_at=occurred_at,
            raw_resource_name=resource_name,
        ),
        None,
    )


def is_event_of_interest(event_type: str) -> bool:
    """Return True if this event type should be enqueued for the pipeline."""
    return event_type in MEET_EVENT_TYPES_OF_INTEREST
