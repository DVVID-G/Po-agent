"""
Configuration for the Workspace Events Receiver service.

Service name, Cloud Tasks queue, and environment variables are defined here.
All settings are loaded from environment variables for Cloud Run compatibility.
"""

import os
from dataclasses import dataclass
from typing import Optional


# Service and queue names (used in deployment and docs)
SERVICE_NAME = "workspace-events-receiver"
TASKS_QUEUE_NAME = "meet-artifacts-queue"

# Event types we enqueue (transcript/recording artifact available for pipeline)
MEET_EVENT_TYPES_OF_INTEREST = frozenset({
    "google.workspace.meet.transcript.v2.ended",
    "google.workspace.meet.transcript.v2.fileGenerated",
    "google.workspace.meet.recording.v2.ended",
    "google.workspace.meet.recording.v2.fileGenerated",
})


@dataclass(frozen=True)
class Config:
    """Runtime configuration from environment."""

    # Cloud Tasks
    tasks_project: str
    tasks_location: str
    tasks_queue: str
    target_service_url: str  # URL of the worker that will process the task (e.g. Fetcher)

    # Webhook security: shared secret for signature/verification (optional but recommended)
    webhook_verification_secret: Optional[str] = None

    # Audit DB (POAGENT-005): optional; when set, event_received is written after enqueue
    audit_db_url: str = ""
    audit_project_id: str = "default"

    # Log level
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Config":
        """Build config from environment variables."""
        tasks_project = os.environ.get("TASKS_PROJECT", "").strip()
        tasks_location = os.environ.get("TASKS_LOCATION", "").strip()
        tasks_queue = os.environ.get("TASKS_QUEUE", TASKS_QUEUE_NAME).strip()
        target_service_url = os.environ.get("TARGET_SERVICE_URL", "").strip().rstrip("/")
        webhook_secret = os.environ.get("WEBHOOK_VERIFICATION_SECRET", "").strip() or None
        audit_db_url = os.environ.get("AUDIT_DB_URL", "").strip()
        audit_project_id = os.environ.get("AUDIT_PROJECT_ID", "default").strip() or "default"
        log_level = os.environ.get("LOG_LEVEL", "INFO").strip().upper()

        return cls(
            tasks_project=tasks_project,
            tasks_location=tasks_location,
            tasks_queue=tasks_queue,
            target_service_url=target_service_url,
            webhook_verification_secret=webhook_secret,
            audit_db_url=audit_db_url,
            audit_project_id=audit_project_id,
            log_level=log_level,
        )

    def is_cloud_tasks_configured(self) -> bool:
        """Return True if Cloud Tasks target is configured."""
        return bool(
            self.tasks_project and self.tasks_location and self.tasks_queue and self.target_service_url
        )
