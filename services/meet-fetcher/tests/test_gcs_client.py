"""
Unit tests for GCS write client (gcs_client.py).

Uses mocked google.cloud.storage; no real GCS calls.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.gcs_client import GCSWriteError, write_raw_transcript


@patch("app.gcs_client.storage.Client")
def test_write_raw_transcript_success(mock_client_class):
    """write_raw_transcript uploads content and does not raise."""
    mock_bucket = MagicMock()
    mock_blob = MagicMock()
    mock_client_class.return_value.bucket.return_value = mock_bucket
    mock_bucket.blob.return_value = mock_blob

    write_raw_transcript(
        bucket_name="my-bucket",
        object_path="Projects/proj/meetings/20250302_1200/raw_transcript.json",
        content=b'{"status":"ok"}',
    )

    mock_client_class.return_value.bucket.assert_called_once_with("my-bucket")
    mock_bucket.blob.assert_called_once_with(
        "Projects/proj/meetings/20250302_1200/raw_transcript.json"
    )
    mock_blob.upload_from_string.assert_called_once()
    call_args = mock_blob.upload_from_string.call_args
    assert call_args[0][0] == b'{"status":"ok"}'
    assert call_args[1].get("content_type") == "application/json"


@patch("app.gcs_client.storage.Client")
def test_write_raw_transcript_failure_raises(mock_client_class):
    """write_raw_transcript raises GCSWriteError on upload failure."""
    mock_bucket = MagicMock()
    mock_blob = MagicMock()
    mock_blob.upload_from_string.side_effect = Exception("Permission denied")
    mock_client_class.return_value.bucket.return_value = mock_bucket
    mock_bucket.blob.return_value = mock_blob

    with pytest.raises(GCSWriteError) as exc_info:
        write_raw_transcript(
            bucket_name="my-bucket",
            object_path="Projects/p/meetings/20250101_0000/raw_transcript.json",
            content=b"{}",
        )
    assert "GCS write failed" in str(exc_info.value)
    assert "Permission denied" in str(exc_info.value)
