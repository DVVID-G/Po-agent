"""
Request and response schemas for the Meet Fetcher (POAGENT-003).

Matches the queue consumer contract: docs/queue-consumer-contract.md.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class TaskPayload(BaseModel):
    """Body of POST /process-meet-artifact (from Cloud Tasks)."""

    conference_record_id: str = Field(..., description="Meet conference record ID")
    event_type: str = Field("", description="Workspace event type")
    workspace_event_id: str = Field("", description="Workspace event ID for dedup/audit")
    occurred_at: Optional[str] = Field(None, description="ISO 8601 event time")
    raw_resource_name: str = Field("", description="Full resource name from event")
    dedup_key: str = Field("", description="Deduplication key")


class TranscriptEntryOutput(BaseModel):
    """Single transcript entry for raw persistence (speaker, start/end, text)."""

    speaker: str = Field("", description="Participant or speaker identifier")
    start_time: Optional[str] = Field(None, description="ISO 8601 or RFC3339 start time")
    end_time: Optional[str] = Field(None, description="ISO 8601 or RFC3339 end time")
    text: str = Field("", description="Transcribed text")
    language_code: Optional[str] = Field(None, description="Language code e.g. en-US")


class RawTranscriptResponse(BaseModel):
    """Output format suitable for raw persistence (raw_transcript.json shape)."""

    conference_record_id: str
    workspace_event_id: str = ""
    event_type: str = ""
    dedup_key: str = ""
    fetched_at: str = Field(..., description="ISO 8601 fetch timestamp")
    status: str = Field(
        ...,
        description="ok | no_transcript | partial",
    )
    entries: List[TranscriptEntryOutput] = Field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize for JSON response and persistence."""
        return {
            "conference_record_id": self.conference_record_id,
            "workspace_event_id": self.workspace_event_id,
            "event_type": self.event_type,
            "dedup_key": self.dedup_key,
            "fetched_at": self.fetched_at,
            "status": self.status,
            "entries": [e.model_dump() for e in self.entries],
        }
