"""
E2E-style integration tests for POAGENT-006: pipeline from task to raw persistence and audit.

Exercises POST /process-meet-artifact with payload matching the queue consumer contract.
Mocks Meet API, GCS, and Audit DB; asserts 200, canonical path usage, and audit write.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import app


# Payload shape from queue-consumer-contract.md (build_task_payload)
E2E_TASK_PAYLOAD = {
    "conference_record_id": "kRyYx8b7vNDsLpR1tG_cNjFUQBoBRhHIMoGJAJkBCQ",
    "event_type": "google.workspace.meet.transcript.v2.fileGenerated",
    "workspace_event_id": "evt-e2e-006",
    "occurred_at": "2025-03-03T14:00:00.000Z",
    "raw_resource_name": "conferenceRecords/kRyYx8b7vNDsLpR1tG_cNjFUQBoBRhHIMoGJAJkBCQ/transcripts/abc",
    "dedup_key": "evt-e2e-006",
}


@pytest.fixture
def client():
    """FastAPI test client."""
    return TestClient(app)


@pytest.fixture
def config_gcs_and_audit():
    """Config with GCS and Audit enabled (full pipeline for acceptance)."""
    return Config(
        meet_api_base_url="https://meet.googleapis.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="e2e-raw-bucket",
        default_project_slug="default",
        audit_db_url="postgresql://localhost/audit",
        log_level="INFO",
    )


@patch("app.main.get_config")
@patch("app.main.upsert_raw_persisted")
@patch("app.main.write_raw_transcript")
@patch("app.main.fetch_transcript")
def test_e2e_flow_task_to_raw_persisted_and_audit(
    mock_fetch, mock_write, mock_upsert_raw, mock_get_config, client, config_gcs_and_audit
):
    """
    POAGENT-006 acceptance: task payload -> Meet fetch -> GCS canonical path -> audit raw_persisted.

    Verifies the full Fetcher flow with contract payload: 200, canonical path used for
    raw_transcript.json, and audit status raw_persisted recorded.
    """
    mock_get_config.return_value = config_gcs_and_audit
    raw = {
        "conference_record_id": E2E_TASK_PAYLOAD["conference_record_id"],
        "workspace_event_id": E2E_TASK_PAYLOAD["workspace_event_id"],
        "event_type": E2E_TASK_PAYLOAD["event_type"],
        "dedup_key": E2E_TASK_PAYLOAD["dedup_key"],
        "fetched_at": "2025-03-03T14:01:00Z",
        "status": "ok",
        "entries": [
            {"speaker": "user1", "start_time": "0.0", "end_time": "5.2", "text": "Hello world"},
        ],
    }
    mock_result = type(
        "FetchResult",
        (),
        {
            "to_dict": lambda self: raw,
            "fetched_at": "2025-03-03T14:01:00Z",
            "status": "ok",
        },
    )()
    mock_fetch.return_value = mock_result

    response = client.post("/process-meet-artifact", json=E2E_TASK_PAYLOAD)

    assert response.status_code == 200
    body = response.json()
    assert body["conference_record_id"] == E2E_TASK_PAYLOAD["conference_record_id"]
    assert body["status"] == "ok"
    assert "entries" in body and len(body["entries"]) == 1

    # AC2: canonical path used for raw_transcript.json
    mock_write.assert_called_once()
    call_args = mock_write.call_args[0]
    bucket, object_path, content = call_args[0], call_args[1], call_args[2]
    assert bucket == "e2e-raw-bucket"
    assert object_path.endswith("raw_transcript.json")
    assert "Projects/default/meetings/20250303_1400" in object_path
    assert isinstance(content, bytes)
    assert b"kRyYx8b7vNDsLpR1tG_cNjFUQBoBRhHIMoGJAJkBCQ" in content

    # AC3: processing status recorded in Audit DB (raw_persisted)
    mock_upsert_raw.assert_called_once()
    call_kw = mock_upsert_raw.call_args[1]
    assert call_kw["conference_record_id"] == E2E_TASK_PAYLOAD["conference_record_id"]
    assert call_kw["project_id"] == "default"
    assert call_kw["workspace_event_id"] == E2E_TASK_PAYLOAD["workspace_event_id"]
    assert call_kw["dedup_key"] == E2E_TASK_PAYLOAD["dedup_key"]
