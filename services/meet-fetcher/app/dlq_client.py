"""
Dead-letter queue client: publish failed task payloads to Pub/Sub (POAGENT-002).

When the Fetcher returns an error on the last retry attempt, it publishes the task
payload plus failure metadata to the DLQ topic for inspection/replay.
See: docs/infra-queue-and-dlq.md
"""

import json
import logging
from typing import Any, Dict

from google.cloud import pubsub_v1

from app.config import Config
from app.schemas import TaskPayload

logger = logging.getLogger(__name__)


class DLQPublishError(Exception):
    """Raised when publishing to the DLQ topic fails."""

    pass


def build_dlq_message(
    payload: TaskPayload,
    reason: str,
    task_retry_count: int,
) -> Dict[str, Any]:
    """
    Build the DLQ message body (original task + failure metadata).

    Matches the contract in docs/infra-queue-and-dlq.md.
    """
    return {
        "conference_record_id": payload.conference_record_id,
        "event_type": payload.event_type,
        "workspace_event_id": payload.workspace_event_id,
        "occurred_at": payload.occurred_at,
        "raw_resource_name": payload.raw_resource_name,
        "dedup_key": payload.dedup_key,
        "reason": reason,
        "task_retry_count": task_retry_count,
    }


def publish_to_dlq(
    config: Config,
    payload: TaskPayload,
    reason: str,
    task_retry_count: int,
) -> None:
    """
    Publish the failed task payload to the DLQ Pub/Sub topic.

    Raises DLQPublishError on failure. Caller should log and still return 5xx to Cloud Tasks.
    """
    if not config.is_dlq_configured():
        logger.warning(
            "dlq_not_configured",
            extra={
                "conference_record_id": payload.conference_record_id,
                "workspace_event_id": payload.workspace_event_id,
            },
        )
        return

    body = build_dlq_message(payload, reason, task_retry_count)
    data = json.dumps(body).encode("utf-8")

    try:
        publisher = pubsub_v1.PublisherClient()
        topic_path = publisher.topic_path(config.dlq_topic_project, config.dlq_topic_id)
        future = publisher.publish(topic_path, data)
        future.result(timeout=10)
        logger.info(
            "dlq_published",
            extra={
                "conference_record_id": payload.conference_record_id,
                "workspace_event_id": payload.workspace_event_id,
                "reason": reason,
            },
        )
    except Exception as e:
        logger.exception("dlq_publish_failed", extra={"reason": reason})
        raise DLQPublishError(str(e)) from e
