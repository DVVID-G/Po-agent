"""
Unit tests for Meet API client (meet_client.py).

Uses mocked HTTP responses; no real Meet API calls.
"""

from unittest.mock import patch

import pytest

from app.config import Config
from app.meet_client import MeetAPIError, _map_entry, fetch_transcript


@pytest.fixture
def config():
    """Config with test Meet API base URL."""
    return Config(
        meet_api_base_url="https://meet.example.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="",
        default_project_slug="default",
        log_level="INFO",
    )


def test_map_entry():
    """_map_entry maps Meet API TranscriptEntry to our shape."""
    entry = {
        "participant": "participants/123",
        "startTime": "2025-03-02T12:00:00Z",
        "endTime": "2025-03-02T12:00:05Z",
        "text": "Hello world",
        "languageCode": "en-US",
    }
    out = _map_entry(entry)
    assert out.speaker == "participants/123"
    assert out.start_time == "2025-03-02T12:00:00Z"
    assert out.end_time == "2025-03-02T12:00:05Z"
    assert out.text == "Hello world"
    assert out.language_code == "en-US"


def test_map_entry_minimal():
    """_map_entry handles missing optional fields."""
    out = _map_entry({})
    assert out.speaker == ""
    assert out.text == ""
    assert out.start_time is None


@patch("app.meet_client._request")
def test_fetch_transcript_no_transcripts(mock_request, config):
    """When transcripts list is empty, status is no_transcript."""
    mock_request.return_value = {"transcripts": []}
    result = fetch_transcript(
        config,
        conference_record_id="cr1",
        workspace_event_id="ev1",
    )
    assert result.status == "no_transcript"
    assert result.entries == []
    mock_request.assert_called_once()
    call_path = mock_request.call_args[0][2]
    assert "transcripts" in call_path


@patch("app.meet_client._request")
def test_fetch_transcript_with_entries(mock_request, config):
    """When transcripts and entries exist, status ok and entries returned."""
    def side_effect(cfg, method, path, params=None):
        if "transcripts" in path and "entries" not in path:
            return {"transcripts": [{"name": "conferenceRecords/cr1/transcripts/t1"}]}
        if "entries" in path:
            return {
                "transcriptEntries": [
                    {
                        "participant": "p1",
                        "startTime": "0",
                        "endTime": "1",
                        "text": "Hi",
                        "languageCode": "en-US",
                    }
                ],
                "nextPageToken": None,
            }
        return {}

    mock_request.side_effect = side_effect
    with patch("app.meet_client._get_access_token", return_value="token"):
        result = fetch_transcript(
            config,
            conference_record_id="cr1",
            workspace_event_id="ev1",
        )
    assert result.status == "ok"
    assert len(result.entries) == 1
    assert result.entries[0].text == "Hi"


@patch("app.meet_client._request")
def test_fetch_transcript_api_error(mock_request, config):
    """MeetAPIError is raised when API returns 404."""
    mock_request.side_effect = MeetAPIError("Not found", status_code=404, transient=False)
    with patch("app.meet_client._get_access_token", return_value="token"):
        with pytest.raises(MeetAPIError) as exc_info:
            fetch_transcript(config, conference_record_id="cr1")
    assert exc_info.value.status_code == 404
