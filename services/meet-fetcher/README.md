# Meet Fetcher (POAGENT-003 / POAGENT-004)

Cloud Tasks worker that receives Meet artifact tasks from the Event Receiver queue, calls the Google Meet REST API to fetch transcript entries, persists `raw_transcript.json` to GCS at the canonical path when configured (POAGENT-004), and returns structured JSON. On final retry failure, publishes the task payload to a Pub/Sub dead-letter topic.

## Contract

- **Endpoint:** `POST /process-meet-artifact` (see [docs/queue-consumer-contract.md](../../docs/queue-consumer-contract.md)).
- **Input:** JSON body from Cloud Tasks: `conference_record_id`, `event_type`, `workspace_event_id`, `occurred_at`, `raw_resource_name`, `dedup_key`.
- **Output:** 200 with raw_transcript-shaped JSON: `conference_record_id`, `workspace_event_id`, `event_type`, `dedup_key`, `fetched_at`, `status` (`ok` | `no_transcript` | `partial`), `entries[]` with `speaker`, `start_time`, `end_time`, `text`, `language_code`.

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `MEET_API_BASE_URL` | No | Meet API base URL (default: `https://meet.googleapis.com/v2`). |
| `DLQ_TOPIC_PROJECT` | For DLQ | GCP project of the dead-letter Pub/Sub topic. |
| `DLQ_TOPIC_ID` | No | DLQ topic ID (default: `meet-artifacts-dlq`). |
| `MAX_ATTEMPTS` | No | Queue max attempts, must match Cloud Tasks queue (default: 5). |
| `GCS_RAW_BUCKET` | For persistence | GCS bucket name for raw transcript storage (POAGENT-004). If set, `raw_transcript.json` is written to `Projects/{project_slug}/meetings/{YYYYMMDD_HHMM}/raw_transcript.json` before returning 200. |
| `DEFAULT_PROJECT_SLUG` | No | Project slug for canonical path when not provided in payload (default: `default`). |
| `LOG_LEVEL` | No | Logging level (default: `INFO`). |

**Credentials:** Use Application Default Credentials (ADC) or `GOOGLE_APPLICATION_CREDENTIALS` for:

- **Meet API:** OAuth2 scope `https://www.googleapis.com/auth/meetings.space.readonly` (domain-wide delegation or space access as per [Meet API authorization](https://developers.google.com/meet/api/guides/authorize)).
- **Pub/Sub:** The service account needs `roles/pubsub.publisher` on the DLQ topic.
- **GCS:** When `GCS_RAW_BUCKET` is set, the service account needs `storage.objects.create` (and typically `storage.buckets.get`) on the bucket.

## Deploy to Cloud Run

1. Create the Cloud Tasks queue and DLQ topic (see [docs/infra-queue-and-dlq.md](../../docs/infra-queue-and-dlq.md) and [scripts/create-meet-artifacts-queue.sh](../../scripts/create-meet-artifacts-queue.sh)).
2. Configure the Event Receiver's `TARGET_SERVICE_URL` to point to this service's URL (e.g. `https://meet-fetcher-xxxxx.run.app`).
3. Build and deploy:

```bash
cd services/meet-fetcher
gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/meet-fetcher .
gcloud run deploy meet-fetcher \
  --image gcr.io/YOUR_PROJECT_ID/meet-fetcher \
  --platform managed \
  --region YOUR_REGION \
  --set-env-vars "DLQ_TOPIC_PROJECT=YOUR_PROJECT_ID,DLQ_TOPIC_ID=meet-artifacts-dlq,MAX_ATTEMPTS=5,GCS_RAW_BUCKET=your-raw-bucket,DEFAULT_PROJECT_SLUG=default"
```

4. Grant the Cloud Tasks queue's service account permission to invoke Cloud Run (e.g. `roles/run.invoker` on the meet-fetcher service).

## Local run

```bash
cd services/meet-fetcher
pip install -r requirements.txt
export DLQ_TOPIC_PROJECT=your-project DLQ_TOPIC_ID=meet-artifacts-dlq
# Optional: GCS_RAW_BUCKET=your-bucket DEFAULT_PROJECT_SLUG=default
# Set GOOGLE_APPLICATION_CREDENTIALS for Meet API, Pub/Sub, and GCS
uvicorn app.main:app --reload --port 8080
```

Then send a test POST to `http://localhost:8080/process-meet-artifact` with a JSON body matching the queue consumer contract.

## Tests

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```

## References

- [Queue consumer contract](../../docs/queue-consumer-contract.md)
- [Infra and DLQ](../../docs/infra-queue-and-dlq.md)
- [Google Meet API v2](https://developers.google.com/meet/api/reference/rest/v2)
