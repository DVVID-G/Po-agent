"""
Configuration for the Meet Fetcher service.

All settings are loaded from environment variables for Cloud Run compatibility.
"""

import os
from dataclasses import dataclass
from typing import Optional


SERVICE_NAME = "meet-fetcher"


@dataclass(frozen=True)
class Config:
    """Runtime configuration from environment."""

    # Meet API
    meet_api_base_url: str

    # Dead-letter topic (Pub/Sub) for failed tasks on last attempt
    dlq_topic_project: str
    dlq_topic_id: str

    # Queue retry policy: must match Cloud Tasks queue config (e.g. 5)
    max_attempts: int

    # Log level
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> "Config":
        """Build config from environment variables."""
        meet_api_base_url = (
            os.environ.get("MEET_API_BASE_URL", "https://meet.googleapis.com/v2")
            .strip()
            .rstrip("/")
        )
        dlq_topic_project = os.environ.get("DLQ_TOPIC_PROJECT", "").strip()
        dlq_topic_id = os.environ.get("DLQ_TOPIC_ID", "meet-artifacts-dlq").strip()
        max_attempts_str = os.environ.get("MAX_ATTEMPTS", "5").strip()
        try:
            max_attempts = max(1, int(max_attempts_str))
        except ValueError:
            max_attempts = 5
        log_level = os.environ.get("LOG_LEVEL", "INFO").strip().upper()

        return cls(
            meet_api_base_url=meet_api_base_url,
            dlq_topic_project=dlq_topic_project,
            dlq_topic_id=dlq_topic_id,
            max_attempts=max_attempts,
            log_level=log_level,
        )

    def is_dlq_configured(self) -> bool:
        """Return True if DLQ topic is configured for publishing failed tasks."""
        return bool(self.dlq_topic_project and self.dlq_topic_id)
