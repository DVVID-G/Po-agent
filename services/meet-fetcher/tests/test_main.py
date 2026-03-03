"""
Unit tests for FastAPI app (main.py): POST /process-meet-artifact.

Mocks Meet client and DLQ; no real API calls.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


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


@patch("app.main.fetch_transcript")
def test_process_meet_artifact_success(mock_fetch, client):
    """POST with valid payload returns 200 and raw_transcript shape."""
    mock_fetch.return_value = type("R", (), {"to_dict": lambda self: {
        "conference_record_id": "cr1",
        "workspace_event_id": "ev1",
        "event_type": "evt",
        "dedup_key": "dk",
        "fetched_at": "2025-03-02T12:00:00Z",
        "status": "ok",
        "entries": [{"speaker": "p1", "start_time": "0", "end_time": "1", "text": "Hi"}],
    }})()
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
