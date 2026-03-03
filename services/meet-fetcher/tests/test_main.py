"""
Unit tests for FastAPI app (main.py): POST /process-meet-artifact.

Mocks Meet client, GCS, and DLQ; no real API calls.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def config_no_gcs():
    """Config with GCS persistence disabled (no bucket)."""
    return Config(
        meet_api_base_url="https://meet.googleapis.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="",
        default_project_slug="default",
        audit_db_url="",
        log_level="INFO",
    )


@pytest.fixture
def config_with_gcs():
    """Config with GCS persistence enabled."""
    return Config(
        meet_api_base_url="https://meet.googleapis.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="test-raw-bucket",
        default_project_slug="default",
        audit_db_url="",
        log_level="INFO",
    )


def test_health(client):
    """GET /health returns 200 and service name."""
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["service"] == "meet-fetcher"


def test_metrics(client):
    """GET /metrics returns Prometheus text."""
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "fetcher_tasks_received" in r.text


def test_process_meet_artifact_missing_body(client):
    """POST with invalid JSON returns 400."""
    r = client.post("/process-meet-artifact", content="not json")
    assert r.status_code == 422 or r.status_code == 400


def test_process_meet_artifact_missing_conference_id(client):
    """POST without conference_record_id returns 400."""
    r = client.post(
        "/process-meet-artifact",
        json={"event_type": "evt"},
    )
    assert r.status_code == 400
    assert "conference_record_id" in r.json().get("message", "") or "missing" in r.text.lower()


@patch("app.main.get_config")
@patch("app.main.fetch_transcript")
def test_process_meet_artifact_success(mock_fetch, mock_get_config, client, config_no_gcs):
    """POST with valid payload returns 200 and raw_transcript shape (GCS disabled)."""
    mock_get_config.return_value = config_no_gcs
    mock_result = type("R", (), {
        "to_dict": lambda self: {
            "conference_record_id": "cr1",
            "workspace_event_id": "ev1",
            "event_type": "evt",
            "dedup_key": "dk",
            "fetched_at": "2025-03-02T12:00:00Z",
            "status": "ok",
            "entries": [{"speaker": "p1", "start_time": "0", "end_time": "1", "text": "Hi"}],
        },
        "status": "ok",
        "fetched_at": "2025-03-02T12:00:00Z",
    })()
    mock_fetch.return_value = mock_result
    r = client.post(
        "/process-meet-artifact",
        json={
            "conference_record_id": "cr1",
            "event_type": "google.workspace.meet.transcript.v2.fileGenerated",
            "workspace_event_id": "ev1",
            "dedup_key": "dk",
        },
    )
    assert r.status_code == 200
    assert r.json()["conference_record_id"] == "cr1"
    assert r.json()["status"] == "ok"
    assert len(r.json()["entries"]) == 1


@patch("app.main.get_config")
@patch("app.main.write_raw_transcript")
@patch("app.main.fetch_transcript")
def test_process_meet_artifact_success_with_gcs_persisted(
    mock_fetch, mock_write, mock_get_config, client, config_with_gcs
):
    """POST with valid payload and GCS enabled persists then returns 200."""
    mock_get_config.return_value = config_with_gcs
    raw = {
        "conference_record_id": "cr1",
        "workspace_event_id": "ev1",
        "event_type": "evt",
        "dedup_key": "dk",
        "fetched_at": "2025-03-02T12:00:00Z",
        "status": "ok",
        "entries": [{"speaker": "p1", "start_time": "0", "end_time": "1", "text": "Hi"}],
    }
    mock_result = type("R", (), {
        "to_dict": lambda self: raw,
        "fetched_at": "2025-03-02T12:00:00Z",
        "status": "ok",
    })()
    mock_fetch.return_value = mock_result
    r = client.post(
        "/process-meet-artifact",
        json={
            "conference_record_id": "cr1",
            "event_type": "google.workspace.meet.transcript.v2.fileGenerated",
            "workspace_event_id": "ev1",
            "occurred_at": "2025-03-02T12:00:00.000Z",
            "dedup_key": "dk",
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    mock_write.assert_called_once()
    call_kwargs = mock_write.call_args[1] if mock_write.call_args[1] else {}
    call_args = mock_write.call_args[0]
    assert call_args[0] == "test-raw-bucket"
    assert "raw_transcript.json" in call_args[1]
    assert "Projects/default/meetings/20250302_1200" in call_args[1]


@patch("app.main.get_config")
@patch("app.main.write_raw_transcript")
@patch("app.main.fetch_transcript")
def test_process_meet_artifact_persist_failure_returns_503(
    mock_fetch, mock_write, mock_get_config, client, config_with_gcs
):
    """When GCS write fails, returns 503 and does not return 200."""
    from app.gcs_client import GCSWriteError

    mock_get_config.return_value = config_with_gcs
    mock_fetch.return_value = type("R", (), {
        "to_dict": lambda self: {"conference_record_id": "cr1", "status": "ok", "entries": [], "fetched_at": "2025-03-02T12:00:00Z"},
        "fetched_at": "2025-03-02T12:00:00Z",
    })()
    mock_write.side_effect = GCSWriteError("GCS write failed: Permission denied")
    r = client.post(
        "/process-meet-artifact",
        json={
            "conference_record_id": "cr1",
            "event_type": "google.workspace.meet.transcript.v2.fileGenerated",
            "workspace_event_id": "ev1",
            "occurred_at": "2025-03-02T12:00:00Z",
            "dedup_key": "dk",
        },
    )
    assert r.status_code == 503
    assert "persist_failed" in r.json().get("error", "")


@patch("app.main.get_config")
@patch("app.main.upsert_raw_persisted")
@patch("app.main.write_raw_transcript")
@patch("app.main.fetch_transcript")
def test_audit_raw_persisted_called_on_success(
    mock_fetch, mock_write, mock_upsert_raw, mock_get_config, client
):
    """When AUDIT_DB_URL is set and GCS write succeeds, upsert_raw_persisted is called."""
    config_with_audit = Config(
        meet_api_base_url="https://meet.googleapis.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="test-bucket",
        default_project_slug="proj1",
        audit_db_url="postgresql://localhost/audit",
        log_level="INFO",
    )
    mock_get_config.return_value = config_with_audit
    raw = {
        "conference_record_id": "cr1",
        "workspace_event_id": "ev1",
        "event_type": "evt",
        "dedup_key": "dk",
        "fetched_at": "2025-03-02T12:00:00Z",
        "status": "ok",
        "entries": [],
    }
    mock_result = type("R", (), {
        "to_dict": lambda self: raw,
        "status": "ok",
        "fetched_at": "2025-03-02T12:00:00Z",
    })()
    mock_fetch.return_value = mock_result
    r = client.post(
        "/process-meet-artifact",
        json={
            "conference_record_id": "cr1",
            "event_type": "evt",
            "workspace_event_id": "ev1",
            "dedup_key": "dk",
        },
    )
    assert r.status_code == 200
    mock_upsert_raw.assert_called_once()
    call_kw = mock_upsert_raw.call_args[1]
    assert call_kw["conference_record_id"] == "cr1"
    assert call_kw["project_id"] == "proj1"
    assert call_kw["dedup_key"] == "dk"


@patch("app.main.get_config")
@patch("app.main.upsert_no_transcript")
@patch("app.main.fetch_transcript")
def test_audit_no_transcript_called_when_status_no_transcript(
    mock_fetch, mock_upsert_no, mock_get_config, client
):
    """When result.status is no_transcript and audit is configured, upsert_no_transcript is called."""
    config_with_audit = Config(
        meet_api_base_url="https://meet.googleapis.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="",
        default_project_slug="proj1",
        audit_db_url="postgresql://localhost/audit",
        log_level="INFO",
    )
    mock_get_config.return_value = config_with_audit
    raw = {
        "conference_record_id": "cr1",
        "workspace_event_id": "ev1",
        "event_type": "evt",
        "dedup_key": "dk",
        "fetched_at": "2025-03-02T12:00:00Z",
        "status": "no_transcript",
        "entries": [],
    }
    mock_fetch.return_value = type("R", (), {"to_dict": lambda self: raw, "status": "no_transcript"})()
    r = client.post(
        "/process-meet-artifact",
        json={
            "conference_record_id": "cr1",
            "event_type": "evt",
            "workspace_event_id": "ev1",
            "dedup_key": "dk",
        },
    )
    assert r.status_code == 200
    mock_upsert_no.assert_called_once()


@patch("app.main.get_config")
@patch("app.main.upsert_failed")
@patch("app.main.write_raw_transcript")
@patch("app.main.fetch_transcript")
def test_audit_failed_called_on_gcs_error(
    mock_fetch, mock_write, mock_upsert_failed, mock_get_config, client, config_with_gcs
):
    """When GCS write fails and audit is configured, upsert_failed is called."""
    config_audit = Config(
        meet_api_base_url="https://meet.googleapis.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="test-raw-bucket",
        default_project_slug="default",
        audit_db_url="postgresql://localhost/audit",
        log_level="INFO",
    )
    mock_get_config.return_value = config_audit
    mock_fetch.return_value = type("R", (), {
        "to_dict": lambda self: {"conference_record_id": "cr1", "status": "ok", "entries": [], "fetched_at": "2025-03-02T12:00:00Z"},
        "status": "ok",
        "fetched_at": "2025-03-02T12:00:00Z",
    })()
    from app.gcs_client import GCSWriteError
    mock_write.side_effect = GCSWriteError("Permission denied")
    r = client.post(
        "/process-meet-artifact",
        json={
            "conference_record_id": "cr1",
            "event_type": "evt",
            "workspace_event_id": "ev1",
            "dedup_key": "dk",
        },
    )
    assert r.status_code == 503
    mock_upsert_failed.assert_called_once()
    call_kw = mock_upsert_failed.call_args[1]
    assert "Permission denied" in (call_kw.get("failure_reason") or "")


@patch("app.main.get_config")
@patch("app.main.upsert_transcript_expired")
@patch("app.main.fetch_transcript")
def test_audit_transcript_expired_called_on_404(
    mock_fetch, mock_upsert_expired, mock_get_config, client, config_no_gcs
):
    """When Meet API returns 404 and audit is configured, upsert_transcript_expired is called."""
    from app.meet_client import MeetAPIError

    config_audit = Config(
        meet_api_base_url="https://meet.googleapis.com/v2",
        dlq_topic_project="",
        dlq_topic_id="",
        max_attempts=5,
        gcs_raw_bucket="",
        default_project_slug="default",
        audit_db_url="postgresql://localhost/audit",
        log_level="INFO",
    )
    mock_get_config.return_value = config_audit
    mock_fetch.side_effect = MeetAPIError("Not found", status_code=404, transient=False)
    r = client.post(
        "/process-meet-artifact",
        json={
            "conference_record_id": "cr1",
            "event_type": "evt",
            "workspace_event_id": "ev1",
            "dedup_key": "dk",
        },
    )
    assert r.status_code == 404
    mock_upsert_expired.assert_called_once()
