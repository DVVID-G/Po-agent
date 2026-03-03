"""
Cloud Tasks client for enqueueing Meet artifact jobs.

Creates an HTTP task with JSON body containing conference_record_id and metadata
for the Fetcher (or downstream worker) to process.
"""

import json
import logging
from typing import Any, Dict

from google.cloud import tasks_v2

from app.config import Config
from app.validation import ParsedEvent

logger = logging.getLogger(__name__)


class CloudTasksEnqueueError(Exception):
    """Raised when task creation fails (transient or permanent)."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


def build_task_payload(parsed: ParsedEvent) -> Dict[str, Any]:
    """
    Build the internal message payload for the Cloud Task.

    Includes idempotency/dedup key for the consumer.
    """
    return {
        "conference_record_id": parsed.conference_record_id,
        "event_type": parsed.event_type,
        "workspace_event_id": parsed.workspace_event_id,
        "occurred_at": parsed.occurred_at,
        "raw_resource_name": parsed.raw_resource_name,
        "dedup_key": parsed.workspace_event_id or f"{parsed.conference_record_id}:{parsed.event_type}:{parsed.occurred_at or ''}",
    }


def enqueue_meet_artifact_task(config: Config, parsed: ParsedEvent) -> str:
    """
    Create a Cloud Task that POSTs the payload to the target service URL.

    Returns the task name (e.g. projects/.../tasks/...) on success.
    Raises CloudTasksEnqueueError on failure.
    """
    if not config.is_cloud_tasks_configured():
        raise CloudTasksEnqueueError(
            "Cloud Tasks not configured (TASKS_PROJECT, TASKS_LOCATION, TASKS_QUEUE, TARGET_SERVICE_URL)",
            transient=False,
        )

    client = tasks_v2.CloudTasksClient()
    parent = client.queue_path(config.tasks_project, config.tasks_location, config.tasks_queue)

    payload = build_task_payload(parsed)
    body = json.dumps(payload).encode("utf-8")

    # Target: POST to Fetcher (or worker) endpoint
    task_url = f"{config.target_service_url}/process-meet-artifact"
    task = {
        "http_request": {
            "http_method": tasks_v2.HttpMethod.POST,
            "url": task_url,
            "headers": {"Content-Type": "application/json"},
            "body": body,
        },
        "dispatch_deadline": {"seconds": 600},
    }

    # Optional: use workspace_event_id as task name prefix for idempotency (Cloud Tasks allows custom names)
    # For simplicity we let Cloud Tasks auto-generate the name.

    try:
        response = client.create_task(parent=parent, task=task)
        logger.info(
            "cloud_task_created",
            extra={
                "task_name": response.name,
                "conference_record_id": parsed.conference_record_id,
                "workspace_event_id": parsed.workspace_event_id,
            },
        )
        return response.name
    except Exception as e:
        err_str = str(e).lower()
        # Permission/config errors are permanent; quota/timeout/connection are transient
        transient = any(
            x in err_str
            for x in ("deadline", "unavailable", "resource_exhausted", "overloaded", "503", "504")
        )
        logger.exception("cloud_tasks_create_failed")
        raise CloudTasksEnqueueError(str(e), transient=transient) from e
