"""
Postgres client for meet_artifact_audit table.

Uses parameterized queries and connection context manager.
When audit_db_url is empty, all functions return without doing anything (no error).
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
    """Return current UTC time for timestamps."""
    return datetime.now(timezone.utc)


@contextmanager
def _connection(audit_db_url: str):
    """Open a connection to Postgres; yield cursor. Close on exit."""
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
    """
    Upsert one row into meet_artifact_audit by (conference_record_id, dedup_key).

    Sets updated_at to now(). New rows get created_at and updated_at; existing rows
    only update the provided non-null fields and updated_at.
    """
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


def upsert_event_received(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
    occurred_at: Optional[str] = None,
) -> None:
    """
    Record that the event was received (Event Receiver, after enqueue success).

    If audit_db_url is empty, returns without error.
    """
    if not audit_db_url or not audit_db_url.strip():
        return
    event_ts = _now_utc()
    if occurred_at and isinstance(occurred_at, str):
        s = occurred_at.strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            event_ts = dt.astimezone(timezone.utc)
        except (ValueError, TypeError):
            pass
    with _connection(audit_db_url) as cur:
        if cur is None:
            return
        _upsert(
            cur,
            conference_record_id,
            project_id,
            workspace_event_id,
            dedup_key,
            "event_received",
            event_received_at=event_ts,
        )


def upsert_raw_persisted(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
) -> None:
    """
    Record that raw transcript was persisted to GCS (Fetcher, after write success).

    If audit_db_url is empty, returns without error.
    """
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
    """
    Record that no transcript was available (Fetcher).

    If audit_db_url is empty, returns without error.
    """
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
    """
    Record that transcript was expired or unavailable (Fetcher, e.g. 404).

    If audit_db_url is empty, returns without error.
    """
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
    """
    Record that the run failed (Fetcher or later stage).

    If audit_db_url is empty, returns without error.
    """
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


def upsert_agent_done(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
    hu_count: int,
    agent_version: str,
) -> None:
    """
    Record that the agent pipeline completed (Agent, future).

    If audit_db_url is empty, returns without error.
    """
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
            "agent_done",
            agent_done_at=_now_utc(),
            hu_count=hu_count,
            agent_version=agent_version[:64] if agent_version else None,
        )


def upsert_artifacts_created(
    audit_db_url: str,
    conference_record_id: str,
    project_id: str,
    workspace_event_id: str,
    dedup_key: str,
) -> None:
    """
    Record that artifacts were created (Artifact Generator, future).

    If audit_db_url is empty, returns without error.
    """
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
            "artifacts_created",
            artifacts_created_at=_now_utc(),
        )
