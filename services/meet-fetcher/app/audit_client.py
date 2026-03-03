"""
Postgres client for meet_artifact_audit table (POAGENT-005).

Canonical source: libs/audit_client. When audit_db_url is empty, all functions no-op.
"""

import logging
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

import psycopg2
from psycopg2.extras import RealDictCursor

logger = logging.getLogger(__name__)


class AuditClientError(Exception):
    """Raised when an audit DB operation fails."""

    pass


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


@contextmanager
def _connection(audit_db_url: str):
    if not audit_db_url or not audit_db_url.strip():
        yield None
        return
    conn = None
    try:
        conn = psycopg2.connect(audit_db_url.strip())
        conn.autocommit = False
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        conn.commit()
    except Exception as e:
        if conn:
            conn.rollback()
        logger.exception("audit_db_connection_error")
        raise AuditClientError(str(e)) from e
    finally:
        if conn:
            conn.close()


def _upsert(
    cur,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
    status: str,
    *,
    event_received_at: Optional[datetime] = None,
    raw_persisted_at: Optional[datetime] = None,
    agent_done_at: Optional[datetime] = None,
    artifacts_created_at: Optional[datetime] = None,
    hu_count: Optional[int] = None,
    agent_version: Optional[str] = None,
    failure_reason: Optional[str] = None,
) -> None:
    now = _now_utc()
    cur.execute(
        """
        INSERT INTO meet_artifact_audit (
            conference_record_id, project_id, workspace_event_id, dedup_key, status,
            event_received_at, raw_persisted_at, agent_done_at, artifacts_created_at,
            hu_count, agent_version, failure_reason, created_at, updated_at
        ) VALUES (
            %s, %s, %s, %s, %s,
            %s, %s, %s, %s,
            %s, %s, %s, %s, %s
        )
        ON CONFLICT (conference_record_id, dedup_key) DO UPDATE SET
            status = EXCLUDED.status,
            event_received_at = COALESCE(EXCLUDED.event_received_at, meet_artifact_audit.event_received_at),
            raw_persisted_at = COALESCE(EXCLUDED.raw_persisted_at, meet_artifact_audit.raw_persisted_at),
            agent_done_at = COALESCE(EXCLUDED.agent_done_at, meet_artifact_audit.agent_done_at),
            artifacts_created_at = COALESCE(EXCLUDED.artifacts_created_at, meet_artifact_audit.artifacts_created_at),
            hu_count = COALESCE(EXCLUDED.hu_count, meet_artifact_audit.hu_count),
            agent_version = COALESCE(EXCLUDED.agent_version, meet_artifact_audit.agent_version),
            failure_reason = COALESCE(EXCLUDED.failure_reason, meet_artifact_audit.failure_reason),
            updated_at = EXCLUDED.updated_at
        """,
        (
            conference_record_id,
            project_id,
            workspace_event_id or "",
            dedup_key,
            status,
            event_received_at,
            raw_persisted_at,
            agent_done_at,
            artifacts_created_at,
            hu_count,
            agent_version,
            failure_reason,
            now,
            now,
        ),
    )


def upsert_raw_persisted(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
) -> None:
    """Record that raw transcript was persisted to GCS."""
    if not audit_db_url or not audit_db_url.strip():
        return
    with _connection(audit_db_url) as cur:
        if cur is None:
            return
        _upsert(
            cur,
            conference_record_id,
            project_id,
            workspace_event_id,
            dedup_key,
            "raw_persisted",
            raw_persisted_at=_now_utc(),
        )


def upsert_no_transcript(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
    failure_reason: Optional[str] = None,
) -> None:
    """Record that no transcript was available."""
    if not audit_db_url or not audit_db_url.strip():
        return
    with _connection(audit_db_url) as cur:
        if cur is None:
            return
        _upsert(
            cur,
            conference_record_id,
            project_id,
            workspace_event_id,
            dedup_key,
            "no_transcript",
            failure_reason=failure_reason,
        )


def upsert_transcript_expired(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
    failure_reason: Optional[str] = None,
) -> None:
    """Record that transcript was expired or unavailable (e.g. 404)."""
    if not audit_db_url or not audit_db_url.strip():
        return
    with _connection(audit_db_url) as cur:
        if cur is None:
            return
        _upsert(
            cur,
            conference_record_id,
            project_id,
            workspace_event_id,
            dedup_key,
            "transcript_expired",
            failure_reason=failure_reason,
        )


def upsert_failed(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
    failure_reason: str,
) -> None:
    """Record that the run failed."""
    if not audit_db_url or not audit_db_url.strip():
        return
    with _connection(audit_db_url) as cur:
        if cur is None:
            return
        _upsert(
            cur,
            conference_record_id,
            project_id,
            workspace_event_id,
            dedup_key,
            "failed",
            failure_reason=failure_reason[:2000] if failure_reason else None,
        )
