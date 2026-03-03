"""
Simple in-memory counters for webhook observability.

Counters are incremented in the webhook handler; /metrics exposes them
in Prometheus text format for scraping (e.g. Cloud Run with custom metrics).
"""

import threading
from typing import Dict

_lock = threading.Lock()
_counters: Dict[str, int] = {
    "webhook_events_received": 0,
    "webhook_events_accepted": 0,
    "webhook_events_ignored": 0,
    "webhook_events_failed": 0,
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
            "# HELP webhook_events_received Total webhook requests received",
            "# TYPE webhook_events_received counter",
            f"webhook_events_received {_counters.get('webhook_events_received', 0)}",
            "# HELP webhook_events_accepted Events validated and enqueued",
            "# TYPE webhook_events_accepted counter",
            f"webhook_events_accepted {_counters.get('webhook_events_accepted', 0)}",
            "# HELP webhook_events_ignored Events not of interest (filtered out)",
            "# TYPE webhook_events_ignored counter",
            f"webhook_events_ignored {_counters.get('webhook_events_ignored', 0)}",
            "# HELP webhook_events_failed Parse, validation, or enqueue failures",
            "# TYPE webhook_events_failed counter",
            f"webhook_events_failed {_counters.get('webhook_events_failed', 0)}",
        ]
        return "\n".join(lines) + "\n"
