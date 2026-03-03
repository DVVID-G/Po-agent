"""
Simple in-memory counters for Fetcher observability.

Exposed at GET /metrics in Prometheus text format.
"""

import threading
from typing import Dict

_lock = threading.Lock()
_counters: Dict[str, int] = {
    "fetcher_tasks_received": 0,
    "fetcher_tasks_success": 0,
    "fetcher_tasks_failed": 0,
    "fetcher_dlq_published": 0,
}


def increment(name: str, value: int = 1) -> None:
    """Increment a counter by value (thread-safe)."""
    with _lock:
        _counters[name] = _counters.get(name, 0) + value


def get_all() -> Dict[str, int]:
    """Return a snapshot of all counters (thread-safe)."""
    with _lock:
        return dict(_counters)


def format_prometheus() -> str:
    """Return counters in Prometheus exposition format (text)."""
    with _lock:
        lines = [
            "# HELP fetcher_tasks_received Total tasks received (POST)",
            "# TYPE fetcher_tasks_received counter",
            f"fetcher_tasks_received {_counters.get('fetcher_tasks_received', 0)}",
            "# HELP fetcher_tasks_success Tasks completed successfully",
            "# TYPE fetcher_tasks_success counter",
            f"fetcher_tasks_success {_counters.get('fetcher_tasks_success', 0)}",
            "# HELP fetcher_tasks_failed Tasks failed (returned 4xx/5xx)",
            "# TYPE fetcher_tasks_failed counter",
            f"fetcher_tasks_failed {_counters.get('fetcher_tasks_failed', 0)}",
            "# HELP fetcher_dlq_published Messages published to DLQ",
            "# TYPE fetcher_dlq_published counter",
            f"fetcher_dlq_published {_counters.get('fetcher_dlq_published', 0)}",
        ]
        return "\n".join(lines) + "\n"
