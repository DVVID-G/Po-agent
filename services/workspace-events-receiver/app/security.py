"""
Webhook request verification.

When WEBHOOK_VERIFICATION_SECRET is set, requests must include a matching
secret in the X-Webhook-Secret header (or Authorization: Bearer <secret>).
For Pub/Sub push subscriptions, configure the same secret in the push subscription
attributes so Google sends it in the request.
"""

import logging
from typing import Optional

logger = logging.getLogger(__name__)


def verify_webhook_secret(secret: Optional[str], request_secret: Optional[str]) -> bool:
    """
    Verify that the request carries the expected webhook secret.

    Returns True if verification passes (no secret configured, or matching secret).
    Returns False if secret is configured but missing or wrong.
    """
    if not secret:
        return True
    if not request_secret or not request_secret.strip():
        logger.warning("webhook_verification_missing_secret")
        return False
    # Constant-time comparison to avoid timing leaks
    if len(secret) != len(request_secret):
        return False
    result = 0
    for a, b in zip(secret.encode("utf-8"), request_secret.encode("utf-8")):
        result |= a ^ b
    if result != 0:
        logger.warning("webhook_verification_invalid_secret")
    return result == 0


def get_request_secret_from_headers(auth_header: Optional[str], webhook_secret_header: Optional[str]) -> Optional[str]:
    """
    Extract the secret from request headers.

    Checks, in order:
    - X-Webhook-Secret (custom header for push subscriptions)
    - Authorization: Bearer <secret>
    """
    if webhook_secret_header:
        return webhook_secret_header.strip()
    if auth_header and auth_header.strip().lower().startswith("bearer "):
        return auth_header[7:].strip()
    return None
