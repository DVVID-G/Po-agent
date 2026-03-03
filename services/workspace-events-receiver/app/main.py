"""
Workspace Events Receiver: public webhook for Google Workspace Events (Meet).

Exposes POST /workspace-events/meet-webhook to receive push notifications,
validate payload, extract conferenceRecordId, and enqueue to Cloud Tasks.
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from app.audit_client import AuditClientError, upsert_event_received
from app.config import Config, SERVICE_NAME
from app.metrics import format_prometheus, increment
from app.security import get_request_secret_from_headers, verify_webhook_secret
from app.tasks_client import CloudTasksEnqueueError, build_task_payload, enqueue_meet_artifact_task
from app.validation import (
    is_event_of_interest,
    parse_request_body,
    validate_and_extract,
)

# Logging configured in lifespan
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
    title="Workspace Events Receiver",
    description="Webhook for Google Workspace Events (Meet); enqueues artifact jobs to Cloud Tasks.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
async def health():
    """Health check for Cloud Run."""
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/metrics")
async def metrics():
    """Prometheus-format metrics for webhook counters."""
    return PlainTextResponse(format_prometheus(), media_type="text/plain; charset=utf-8")


@app.post("/workspace-events/meet-webhook")
async def meet_webhook(request: Request) -> Response:
    """
    Receive Workspace Events (Meet) push notifications.

    Accepts Pub/Sub push format or direct CloudEvents-style JSON.
    Validates payload, extracts conference record ID, and enqueues to Cloud Tasks
    only for event types of interest (transcript/recording ended or file generated).
    """
    config = get_config()
    # Optional: verify webhook secret when configured
    if config.webhook_verification_secret:
        auth = request.headers.get("Authorization")
        webhook_secret = request.headers.get("X-Webhook-Secret")
        request_secret = get_request_secret_from_headers(auth, webhook_secret)
        if not verify_webhook_secret(config.webhook_verification_secret, request_secret):
            return JSONResponse(
                status_code=403,
                content={"error": "forbidden", "message": "Invalid or missing webhook verification"},
            )

    body = await request.body()
    increment("webhook_events_received")

    # Parse body (Pub/Sub or direct JSON)
    event, parse_error = parse_request_body(body)
    if parse_error:
        increment("webhook_events_failed")
        logger.warning(
            "webhook_parse_error",
            extra={"error": parse_error, "result": "failed", "error_code": "invalid_payload"},
        )
        return JSONResponse(
            status_code=400,
            content={"error": "invalid_payload", "message": parse_error},
        )

    # Validate and extract
    parsed, validation_error = validate_and_extract(event)
    if validation_error:
        increment("webhook_events_failed")
        logger.warning(
            "webhook_validation_error",
            extra={"error": validation_error, "result": "failed", "error_code": "validation_failed"},
        )
        return JSONResponse(
            status_code=400,
            content={"error": "validation_failed", "message": validation_error},
        )

    # Filter: only enqueue events we care about
    if not is_event_of_interest(parsed.event_type):
        increment("webhook_events_ignored")
        logger.info(
            "webhook_event_ignored",
            extra={
                "workspace_event_id": parsed.workspace_event_id,
                "event_type": parsed.event_type,
                "conference_record_id": parsed.conference_record_id,
                "result": "ignored",
            },
        )
        return JSONResponse(status_code=200, content={"status": "ignored", "reason": "event_type_not_subscribed"})

    # Enqueue to Cloud Tasks
    try:
        task_name = enqueue_meet_artifact_task(config, parsed)
    except CloudTasksEnqueueError as e:
        increment("webhook_events_failed")
        logger.exception(
            "webhook_enqueue_failed",
            extra={
                "error": str(e),
                "transient": e.transient,
                "result": "failed",
                "error_code": "enqueue_failed",
                "workspace_event_id": parsed.workspace_event_id,
                "conference_record_id": parsed.conference_record_id,
            },
        )
        status = 503 if e.transient else 500
        return JSONResponse(
            status_code=status,
            content={"error": "enqueue_failed", "message": str(e)},
        )

    # Audit DB: record event_received (POAGENT-005); skip if not configured or on error
    if config.audit_db_url:
        try:
            payload = build_task_payload(parsed)
            dedup_key = payload["dedup_key"]
            upsert_event_received(
                config.audit_db_url,
                conference_record_id=parsed.conference_record_id,
                project_id=config.audit_project_id,
                workspace_event_id=parsed.workspace_event_id,
                dedup_key=dedup_key,
                occurred_at=parsed.occurred_at,
            )
        except AuditClientError as e:
            logger.warning(
                "audit_write_failed",
                extra={
                    "workspace_event_id": parsed.workspace_event_id,
                    "conference_record_id": parsed.conference_record_id,
                    "error": str(e),
                },
            )

    increment("webhook_events_accepted")
    logger.info(
        "webhook_accepted",
        extra={
            "workspace_event_id": parsed.workspace_event_id,
            "conference_record_id": parsed.conference_record_id,
            "event_type": parsed.event_type,
            "task_name": task_name,
            "result": "accepted",
        },
    )
    return JSONResponse(status_code=200, content={"status": "accepted", "task_name": task_name})
