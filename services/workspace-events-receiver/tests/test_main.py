"""
Unit tests for webhook endpoint (main.py): POST /workspace-events/meet-webhook.

Mocks Cloud Tasks and Audit client; no real API or DB calls.
"""

import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def _direct_event_body(conference_record_id="cr123", event_id="ev-1"):
    """CloudEvents-style body that passes validation."""
    return {
        "id": event_id,
        "type": "google.workspace.meet.transcript.v2.fileGenerated",
        "data": {"transcript": {"name": f"conferenceRecords/{conference_record_id}/transcripts/t456"}},
    }


@patch("app.main.get_config")
@patch("app.main.enqueue_meet_artifact_task")
@patch("app.main.upsert_event_received")
def test_webhook_audit_called_when_configured(
    mock_upsert, mock_enqueue, mock_get_config, client
):
    """When AUDIT_DB_URL is set, upsert_event_received is called after enqueue success."""
    config = type("C", (), {
        "webhook_verification_secret": None,
        "audit_db_url": "postgresql://localhost/audit",
        "audit_project_id": "my-project",
    })()
    mock_get_config.return_value = config
    mock_enqueue.return_value = "projects/p/locations/l/queues/q/tasks/t1"

    body = _direct_event_body()
    r = client.post(
        "/workspace-events/meet-webhook",
        json=body,
    )
    assert r.status_code == 200
    mock_enqueue.assert_called_once()
    mock_upsert.assert_called_once()
    call_kw = mock_upsert.call_args[1]
    assert call_kw["conference_record_id"] == "cr123"
    assert call_kw["project_id"] == "my-project"
    assert call_kw["workspace_event_id"] == "ev-1"
    assert call_kw["dedup_key"] == "ev-1"


@patch("app.main.get_config")
@patch("app.main.enqueue_meet_artifact_task")
@patch("app.main.upsert_event_received")
def test_webhook_audit_not_called_when_not_configured(
    mock_upsert, mock_enqueue, mock_get_config, client
):
    """When AUDIT_DB_URL is empty, upsert_event_received is not called."""
    config = type("C", (), {
        "webhook_verification_secret": None,
        "audit_db_url": "",
        "audit_project_id": "default",
    })()
    mock_get_config.return_value = config
    mock_enqueue.return_value = "tasks/t1"

    r = client.post(
        "/workspace-events/meet-webhook",
        json=_direct_event_body(),
    )
    assert r.status_code == 200
    mock_enqueue.assert_called_once()
    mock_upsert.assert_not_called()


@patch("app.main.get_config")
@patch("app.main.enqueue_meet_artifact_task")
@patch("app.main.upsert_event_received")
def test_webhook_returns_200_when_audit_write_fails(
    mock_upsert, mock_enqueue, mock_get_config, client
):
    """When audit write raises, webhook still returns 200 (audit is best-effort)."""
    from app.audit_client import AuditClientError

    config = type("C", (), {
        "webhook_verification_secret": None,
        "audit_db_url": "postgresql://localhost/audit",
        "audit_project_id": "default",
    })()
    mock_get_config.return_value = config
    mock_enqueue.return_value = "tasks/t1"
    mock_upsert.side_effect = AuditClientError("connection refused")

    r = client.post(
        "/workspace-events/meet-webhook",
        json=_direct_event_body(),
    )
    assert r.status_code == 200
    mock_upsert.assert_called_once()
