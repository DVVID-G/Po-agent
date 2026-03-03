"""
GCS client for writing raw_transcript.json to the canonical path (POAGENT-004).
"""

import logging
from google.cloud import storage

logger = logging.getLogger(__name__)


class GCSWriteError(Exception):
    """Raised when writing to GCS fails."""

    pass


def write_raw_transcript(
    bucket_name: str,
    object_path: str,
    content: bytes,
    content_type: str = "application/json",
) -> None:
    """
    Write raw transcript bytes to a GCS object.

    Args:
        bucket_name: GCS bucket name.
        object_path: Full object name (e.g. Projects/proj/meetings/20250302_1200/raw_transcript.json).
        content: JSON bytes to upload.
        content_type: Content-Type for the object (default application/json).

    Raises:
        GCSWriteError: On upload failure (permissions, network, bucket not found).
    """
    try:
        client = storage.Client()
        bucket = client.bucket(bucket_name)
        blob = bucket.blob(object_path)
        blob.upload_from_string(
            content,
            content_type=content_type,
        )
        logger.info(
            "gcs_raw_transcript_written",
            extra={"bucket": bucket_name, "object": object_path},
        )
    except Exception as e:
        logger.exception(
            "gcs_write_failed",
            extra={"bucket": bucket_name, "object": object_path, "error": str(e)},
        )
        raise GCSWriteError(f"GCS write failed: {e}") from e
