"""
Meet Fetcher: Cloud Tasks worker that fetches transcript entries from Meet API (POAGENT-003).

Exposes POST /process-meet-artifact to receive tasks from Cloud Tasks, calls Meet REST API
for conference records and transcript entries, persists raw_transcript.json to GCS (POAGENT-004),
and returns structured JSON. On last retry failure, publishes to DLQ topic.
See docs/queue-consumer-contract.md.
"""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from app.audit_client import (
    AuditClientError,
    upsert_failed,
    upsert_no_transcript,
    upsert_raw_persisted,
    upsert_transcript_expired,
)
from app.config import Config, SERVICE_NAME
from app.dlq_client import DLQPublishError, publish_to_dlq
from app.gcs_client import GCSWriteError, write_raw_transcript
from app.meet_client import MeetAPIError, fetch_transcript
from app.metrics import format_prometheus, increment
from app.persistence import build_canonical_path, get_meeting_datetime_from_payload
from app.schemas import TaskPayload

logger = logging.getLogger(__name__)


def get_config() -> Config:
    """Return application config (loaded once at startup)."""
    return Config.from_env()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Configure logging level from config at startup."""
    config = get_config()
    logging.getLogger().setLevel(getattr(logging, config.log_level, logging.INFO))
    yield


app = FastAPI(
    title="Meet Fetcher",
    description="Cloud Tasks worker: fetches Meet transcript entries and returns raw_transcript JSON.",
    version="1.0.0",
    lifespan=lifespan,
)


def _parse_retry_count(request: Request) -> int:
    """Parse X-CloudTasks-TaskRetryCount header (zero-based attempt)."""
    raw = request.headers.get("X-CloudTasks-TaskRetryCount", "0")
    try:
        return max(0, int(raw))
    except ValueError:
        return 0


def _audit_raw_persisted(
    config: Config, payload: TaskPayload, status: str
) -> None:
    """Write audit raw_persisted or no_transcript; log on error."""
    if not config.audit_db_url or not payload.conference_record_id:
        return
    try:
        project_id = config.default_project_slug
        dedup = payload.dedup_key or f"{payload.conference_record_id}:{payload.event_type}:{payload.occurred_at or ''}"
        if status == "no_transcript":
            upsert_no_transcript(
                config.audit_db_url,
                conference_record_id=payload.conference_record_id,
                project_id=project_id,
                workspace_event_id=payload.workspace_event_id,
                dedup_key=dedup,
            )
        else:
            upsert_raw_persisted(
                config.audit_db_url,
                conference_record_id=payload.conference_record_id,
                project_id=project_id,
                workspace_event_id=payload.workspace_event_id,
                dedup_key=dedup,
            )
    except AuditClientError as e:
        logger.warning(
            "audit_write_failed",
            extra={
                "conference_record_id": payload.conference_record_id,
                "workspace_event_id": payload.workspace_event_id,
                "error": str(e),
            },
        )


def _audit_failed(config: Config, payload: TaskPayload, reason: str) -> None:
    """Write audit failed; log on error."""
    if not config.audit_db_url or not payload.conference_record_id:
        return
    try:
        dedup = payload.dedup_key or f"{payload.conference_record_id}:{payload.event_type}:{payload.occurred_at or ''}"
        upsert_failed(
            config.audit_db_url,
            conference_record_id=payload.conference_record_id,
            project_id=config.default_project_slug,
            workspace_event_id=payload.workspace_event_id,
            dedup_key=dedup,
            failure_reason=reason,
        )
    except AuditClientError as e:
        logger.warning(
            "audit_write_failed",
            extra={
                "conference_record_id": payload.conference_record_id,
                "workspace_event_id": payload.workspace_event_id,
                "error": str(e),
            },
        )


def _audit_transcript_expired(
    config: Config, payload: TaskPayload, reason: str
) -> None:
    """Write audit transcript_expired; log on error."""
    if not config.audit_db_url or not payload.conference_record_id:
        return
    try:
        dedup = payload.dedup_key or f"{payload.conference_record_id}:{payload.event_type}:{payload.occurred_at or ''}"
        upsert_transcript_expired(
            config.audit_db_url,
            conference_record_id=payload.conference_record_id,
            project_id=config.default_project_slug,
            workspace_event_id=payload.workspace_event_id,
            dedup_key=dedup,
            failure_reason=reason,
        )
    except AuditClientError as e:
        logger.warning(
            "audit_write_failed",
            extra={
                "conference_record_id": payload.conference_record_id,
                "workspace_event_id": payload.workspace_event_id,
                "error": str(e),
            },
        )


@app.get("/health")
async def health():
    """Health check for Cloud Run."""
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/metrics")
async def metrics():
    """Prometheus-format metrics."""
    return PlainTextResponse(format_prometheus(), media_type="text/plain; charset=utf-8")


@app.post("/process-meet-artifact")
async def process_meet_artifact(request: Request) -> JSONResponse:
    """
    Process a Meet artifact task from Cloud Tasks.

    Body: TaskPayload (conference_record_id, event_type, workspace_event_id, etc.).
    On success returns 200 with RawTranscriptResponse (raw_transcript shape).
    On failure returns 5xx (or 4xx if permanent); on last attempt publishes to DLQ first.
    """
    config = get_config()
    increment("fetcher_tasks_received")

    try:
        body = await request.json()
    except Exception as e:
        logger.warning("invalid_json", extra={"error": str(e)})
        increment("fetcher_tasks_failed")
        return JSONResponse(status_code=400, content={"error": "invalid_json", "message": str(e)})

    try:
        payload = TaskPayload.model_validate(body)
    except Exception as e:
        logger.warning("validation_error", extra={"error": str(e)})
        increment("fetcher_tasks_failed")
        return JSONResponse(
            status_code=400,
            content={"error": "validation_failed", "message": str(e)},
        )

    if not payload.conference_record_id:
        increment("fetcher_tasks_failed")
        return JSONResponse(
            status_code=400,
            content={"error": "missing_conference_record_id"},
        )

    task_retry_count = _parse_retry_count(request)
    is_last_attempt = task_retry_count >= config.max_attempts - 1

    try:
        result = fetch_transcript(
            config,
            conference_record_id=payload.conference_record_id,
            workspace_event_id=payload.workspace_event_id,
            event_type=payload.event_type,
            dedup_key=payload.dedup_key,
        )

        if config.is_gcs_persistence_enabled():
            meeting_dt = get_meeting_datetime_from_payload(
                payload.occurred_at,
                result.fetched_at,
            )
            path_prefix = build_canonical_path(config.default_project_slug, meeting_dt)
            object_path = f"{path_prefix}raw_transcript.json"
            content = json.dumps(result.to_dict(), ensure_ascii=False).encode("utf-8")
            try:
                write_raw_transcript(
                    config.gcs_raw_bucket,
                    object_path,
                    content,
                )
            except GCSWriteError as e:
                reason = str(e)
                _audit_failed(config, payload, reason)
                logger.exception(
                    "persist_failed",
                    extra={
                        "conference_record_id": payload.conference_record_id,
                        "workspace_event_id": payload.workspace_event_id,
                        "object_path": object_path,
                    },
                )
                increment("fetcher_tasks_failed")
                if is_last_attempt and config.is_dlq_configured():
                    try:
                        publish_to_dlq(
                            config, payload, reason=reason, task_retry_count=task_retry_count
                        )
                        increment("fetcher_dlq_published")
                    except DLQPublishError:
                        pass
                return JSONResponse(
                    status_code=503,
                    content={"error": "persist_failed", "message": reason},
                )
            if result.status == "partial":
                logger.warning(
                    "partial_transcript_persisted",
                    extra={
                        "conference_record_id": payload.conference_record_id,
                        "workspace_event_id": payload.workspace_event_id,
                        "object_path": object_path,
                    },
                )
            _audit_raw_persisted(config, payload, result.status)
        elif result.status == "no_transcript":
            _audit_raw_persisted(config, payload, "no_transcript")

        increment("fetcher_tasks_success")
        return JSONResponse(status_code=200, content=result.to_dict())
    except MeetAPIError as e:
        reason = str(e)
        if len(reason) > 500:
            reason = reason[:500] + "..."
        if e.status_code == 404 or "expired" in reason.lower() or "unavailable" in reason.lower() or "not found" in reason.lower():
            _audit_transcript_expired(config, payload, reason)
        else:
            _audit_failed(config, payload, reason)
        logger.exception(
            "meet_api_error",
            extra={
                "conference_record_id": payload.conference_record_id,
                "workspace_event_id": payload.workspace_event_id,
                "status_code": e.status_code,
                "reason": reason,
            },
        )
        increment("fetcher_tasks_failed")
        if is_last_attempt and config.is_dlq_configured():
            try:
                publish_to_dlq(config, payload, reason=reason, task_retry_count=task_retry_count)
                increment("fetcher_dlq_published")
            except DLQPublishError:
                pass
        status = 503 if e.transient else (404 if e.status_code == 404 else 500)
        return JSONResponse(
            status_code=status,
            content={"error": "meet_api_error", "message": reason},
        )
    except Exception as e:
        reason = str(e)
        _audit_failed(config, payload, reason)
        logger.exception(
            "process_error",
            extra={
                "conference_record_id": payload.conference_record_id,
                "workspace_event_id": payload.workspace_event_id,
            },
        )
        increment("fetcher_tasks_failed")
        if is_last_attempt and config.is_dlq_configured():
            try:
                publish_to_dlq(config, payload, reason=reason, task_retry_count=task_retry_count)
                increment("fetcher_dlq_published")
            except DLQPublishError:
                pass
        return JSONResponse(
            status_code=503,
            content={"error": "internal_error", "message": reason},
        )
