"""
Audit DB client for PO Agent pipeline (POAGENT-005).

Provides upsert functions for meet_artifact_audit table.
When AUDIT_DB_URL is not set, all functions no-op (no error).
"""

from audit_client.client import (
    AuditClientError,
    upsert_agent_done,
    upsert_artifacts_created,
    upsert_event_received,
    upsert_failed,
    upsert_no_transcript,
    upsert_raw_persisted,
    upsert_transcript_expired,
)

__all__ = [
    "AuditClientError",
    "upsert_event_received",
    "upsert_raw_persisted",
    "upsert_no_transcript",
    "upsert_transcript_expired",
    "upsert_failed",
    "upsert_agent_done",
    "upsert_artifacts_created",
]
