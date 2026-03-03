"""
Meet REST API client: conference records, transcripts, and transcript entries.

Fetches all transcript entries for a conference record with pagination.
See: https://developers.google.com/meet/api/reference/rest/v2
"""

import logging
from typing import Any, Dict, List, Optional

import requests
from google.auth import default
from google.auth.transport.requests import Request

from app.config import Config
from app.schemas import RawTranscriptResponse, TranscriptEntryOutput

logger = logging.getLogger(__name__)

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.readonly"


class MeetAPIError(Exception):
    """Raised when Meet API returns an error (4xx/5xx or unexpected response)."""

    def __init__(self, message: str, status_code: Optional[int] = None, transient: bool = True):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.transient = transient


def _get_access_token() -> str:
    """Obtain OAuth2 access token for Meet API (ADC or GOOGLE_APPLICATION_CREDENTIALS)."""
    credentials, _ = default(scopes=[MEET_SCOPE])
    credentials.refresh(Request())
    return credentials.token


def _request(
    config: Config,
    method: str,
    path: str,
    params: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Perform authenticated request to Meet API.

    path is relative to config.meet_api_base_url (e.g. conferenceRecords/abc/transcripts).
    """
    url = f"{config.meet_api_base_url}/{path.lstrip('/')}"
    token = _get_access_token()
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    resp = requests.request(method, url, headers=headers, params=params or {}, timeout=60)
    if resp.status_code >= 400:
        raise MeetAPIError(
            f"Meet API error: {resp.status_code} {resp.text[:500]}",
            status_code=resp.status_code,
            transient=resp.status_code >= 500,
        )
    if not resp.content:
        return {}
    return resp.json()


def _list_transcripts(config: Config, conference_record_id: str) -> List[Dict[str, Any]]:
    """List all transcripts for a conference record (paginated)."""
    parent = f"conferenceRecords/{conference_record_id}"
    path = f"{parent}/transcripts"
    all_transcripts: List[Dict[str, Any]] = []
    page_token: Optional[str] = None
    while True:
        params: Dict[str, Any] = {"pageSize": 100}
        if page_token:
            params["pageToken"] = page_token
        data = _request(config, "GET", path, params)
        transcripts = data.get("transcripts") or []
        all_transcripts.extend(transcripts)
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return all_transcripts


def _list_entries(
    config: Config,
    parent: str,
) -> List[Dict[str, Any]]:
    """
    List all transcript entries for a transcript (paginated).

    parent: conferenceRecords/{id}/transcripts/{transcript_id}
    """
    path = f"{parent}/entries"
    all_entries: List[Dict[str, Any]] = []
    page_token = None
    while True:
        params: Dict[str, Any] = {"pageSize": 100}
        if page_token:
            params["pageToken"] = page_token
        data = _request(config, "GET", path, params)
        entries = data.get("transcriptEntries") or []
        all_entries.extend(entries)
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return all_entries


def _map_entry(entry: Dict[str, Any]) -> TranscriptEntryOutput:
    """Map Meet API TranscriptEntry to our output shape."""
    return TranscriptEntryOutput(
        speaker=entry.get("participant") or "",
        start_time=entry.get("startTime"),
        end_time=entry.get("endTime"),
        text=entry.get("text") or "",
        language_code=entry.get("languageCode"),
    )


def fetch_transcript(
    config: Config,
    conference_record_id: str,
    workspace_event_id: str = "",
    event_type: str = "",
    dedup_key: str = "",
) -> RawTranscriptResponse:
    """
    Fetch all transcript entries for a conference record and build raw_transcript output.

    Returns RawTranscriptResponse with status ok, no_transcript, or partial.
    Raises MeetAPIError on API errors (404, 5xx, etc.).
    """
    from datetime import datetime, timezone

    fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    base = RawTranscriptResponse(
        conference_record_id=conference_record_id,
        workspace_event_id=workspace_event_id,
        event_type=event_type,
        dedup_key=dedup_key,
        fetched_at=fetched_at,
        status="ok",
        entries=[],
    )

    transcripts = _list_transcripts(config, conference_record_id)
    if not transcripts:
        base.status = "no_transcript"
        logger.info(
            "meet_no_transcripts",
            extra={"conference_record_id": conference_record_id, "workspace_event_id": workspace_event_id},
        )
        return base

    all_entries: List[TranscriptEntryOutput] = []
    for t in transcripts:
        name = t.get("name") or ""
        if not name:
            continue
        try:
            entries_raw = _list_entries(config, name)
            for e in entries_raw:
                all_entries.append(_map_entry(e))
        except MeetAPIError:
            logger.warning(
                "meet_transcript_entries_failed",
                extra={"transcript_name": name, "conference_record_id": conference_record_id},
            )
            if base.status == "ok":
                base.status = "partial"
            continue

    base.entries = all_entries
    if base.status == "ok" and not all_entries:
        base.status = "no_transcript"
    logger.info(
        "meet_fetch_success",
        extra={
            "conference_record_id": conference_record_id,
            "workspace_event_id": workspace_event_id,
            "entry_count": len(all_entries),
            "status": base.status,
        },
    )
    return base
