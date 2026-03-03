# Queue Consumer Contract — Fetcher (POAGENT-002 / POAGENT-003)

This document defines the HTTP contract that the **Fetcher** (worker) must implement to receive and process jobs from the Cloud Tasks queue. The Event Receiver enqueues tasks that Cloud Tasks delivers as HTTP POST requests to the Fetcher. Implementation reference: [services/workspace-events-receiver/app/tasks_client.py](../services/workspace-events-receiver/app/tasks_client.py) (`build_task_payload`, task target URL).

## Endpoint

| Method | Path | Description |
|--------|------|-------------|
| POST | `{TARGET_SERVICE_URL}/process-meet-artifact` | Receives one task per request. Process the payload and return 2xx on success; return 4xx/5xx to trigger retries (see retry policy in [DEPLOY.md](../services/workspace-events-receiver/DEPLOY.md) and [infra-queue-and-dlq.md](infra-queue-and-dlq.md)). |

`TARGET_SERVICE_URL` is the base URL of the Fetcher service (e.g. Cloud Run URL), without a trailing slash. Example: `https://fetcher-xxxxx.run.app`.

Full URL example: `https://fetcher-xxxxx.run.app/process-meet-artifact`

## Request headers

Cloud Tasks sends at least:

| Header | Description |
|--------|-------------|
| `Content-Type` | `application/json` |
| `X-CloudTasks-TaskName` | Full task resource name (e.g. `projects/PROJECT/locations/LOCATION/queues/QUEUE/tasks/TASK_ID`). Use for logging and idempotency. |
| `X-CloudTasks-QueueName` | Queue name (e.g. `meet-artifacts-queue`). |
| `X-CloudTasks-TaskRetryCount` | Zero-based attempt number. On the last attempt this equals `max_attempts - 1`; use to publish to the dead-letter topic before returning error (see [infra-queue-and-dlq.md](infra-queue-and-dlq.md)). |
| `X-CloudTasks-TaskExecutionCount` | Number of times this task has been executed (1-based). |

Other Cloud Tasks headers may be present; see [Google Cloud Tasks HTTP request headers](https://cloud.google.com/tasks/docs/create-http-target-task#handler).

## Request body (JSON)

The body is the JSON payload built by the Event Receiver. All fields are sent as produced by `build_task_payload`:

| Field | Type | Description |
|-------|------|-------------|
| `conference_record_id` | string | Meet conference record ID (e.g. from `conferenceRecords/CONFERENCE_RECORD_ID`). Use for Meet API calls: `conferenceRecords/{id}`, `conferenceRecords/{id}/transcripts`, etc. |
| `event_type` | string | Workspace event type (e.g. `google.workspace.meet.transcript.v2.fileGenerated`). |
| `workspace_event_id` | string | Workspace event ID for deduplication and audit. |
| `occurred_at` | string \| null | ISO 8601 timestamp of the event (optional). |
| `raw_resource_name` | string | Full resource name from the event (e.g. `conferenceRecords/xxx` or `conferenceRecords/xxx/transcripts/yyy`). |
| `dedup_key` | string | Deduplication key: `workspace_event_id` or a fallback `{conference_record_id}:{event_type}:{occurred_at}`. Use to avoid processing the same logical event twice. |

Example:

```json
{
  "conference_record_id": "kRyYx8b7vNDsLpR1tG_cNjFUQBoBRhHIMoGJAJkBCQ",
  "event_type": "google.workspace.meet.transcript.v2.fileGenerated",
  "workspace_event_id": "evt-123",
  "occurred_at": "2025-03-02T12:00:00.000Z",
  "raw_resource_name": "conferenceRecords/kRyYx8b7vNDsLpR1tG_cNjFUQBoBRhHIMoGJAJkBCQ/transcripts/abc",
  "dedup_key": "evt-123"
}
```

## Response

- **2xx:** Task is considered successful. Cloud Tasks will not retry. When GCS persistence is configured (POAGENT-004), the Fetcher has written `raw_transcript.json` to the canonical path `Projects/{project_slug}/meetings/{YYYYMMDD_HHMM}/raw_transcript.json` before returning 200; the response body is unchanged (raw_transcript-shaped JSON).
- **4xx / 5xx:** Task is considered failed. Cloud Tasks will retry according to the queue retry policy (max attempts, backoff). If the Fetcher detects the last attempt (via `X-CloudTasks-TaskRetryCount`), it should publish the payload to the dead-letter topic before returning (see [infra-queue-and-dlq.md](infra-queue-and-dlq.md)). Persistence failures (e.g. GCS write error) are returned as 503 so the task is retried; no downstream Agent run is triggered until persistence succeeds.

The response body is not required to follow a specific schema; Cloud Tasks only uses the status code. For debugging, the Fetcher may return a JSON body (e.g. `{"status": "ok"}` or `{"error": "..."}`).

## References

- [Event Receiver Webhook](event-receiver-webhook.md) — how events reach the queue
- [infra-queue-and-dlq.md](infra-queue-and-dlq.md) — queue retry policy, dead-letter topic, and Fetcher DLQ responsibility
- [services/workspace-events-receiver/DEPLOY.md](../services/workspace-events-receiver/DEPLOY.md) — queue creation and env vars
