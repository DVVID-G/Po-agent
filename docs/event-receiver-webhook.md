# Event Receiver Webhook — API Contract and Configuration

This document describes the public webhook implemented by the **Workspace Events Receiver** (POAGENT-001). It is used to receive push notifications from the Google Workspace Events API (Meet) and enqueue jobs to Cloud Tasks for the Fetcher.

## Architecture (high-level flow)

```mermaid
flowchart LR
  subgraph external["External"]
    WSE[WorkspaceEventsAPI]
  end
  subgraph pipeline["Pipeline"]
    WR[WebhookCloudRun]
    CT[CloudTasks]
    Fetcher[Fetcher]
  end
  WSE -->|"POST push"| WR
  WR -->|"create task"| CT
  CT -->|"HTTP POST"| Fetcher
```

1. **Workspace Events API** (via a Pub/Sub push subscription) sends HTTP POST requests to the webhook URL.
2. **Webhook (Cloud Run)** validates the payload, extracts `conferenceRecordId`, and creates a task in **Cloud Tasks**.
3. **Cloud Tasks** delivers the task to the **Fetcher** (HTTP target) for transcript fetch and persistence. The Fetcher contract (endpoint, request body, headers) is defined in [queue-consumer-contract.md](queue-consumer-contract.md).

## Endpoint

| Method | Path | Description |
|--------|------|-------------|
| POST | `/workspace-events/meet-webhook` | Receives Workspace Events (Meet) push notifications. |
| GET | `/health` | Health check (e.g. for Cloud Run). |
| GET | `/metrics` | Prometheus-format counters (received, accepted, ignored, failed). |

**Base URL (example after deploy):** `https://workspace-events-receiver-XXXXX-REGION.run.app`

Full webhook URL: `https://workspace-events-receiver-XXXXX-REGION.run.app/workspace-events/meet-webhook`

## Request

- **Method:** `POST`
- **Content-Type:** `application/json`
- **Optional security:** If the receiver is configured with `WEBHOOK_VERIFICATION_SECRET`, include one of:
  - Header: `X-Webhook-Secret: <secret>`
  - Header: `Authorization: Bearer <secret>`

### Supported payload formats

The endpoint accepts two shapes:

**1. Pub/Sub push (recommended when using Google Pub/Sub as subscriber)**

Google Pub/Sub sends a wrapper; the actual event is in `message.data` (base64-encoded JSON):

```json
{
  "message": {
    "data": "<base64-encoded event JSON>",
    "messageId": "123456789",
    "publishTime": "2025-03-02T12:00:00.000Z"
  }
}
```

**2. Direct CloudEvents-style event**

For testing or if delivery is not via Pub/Sub:

```json
{
  "id": "unique-event-id",
  "type": "google.workspace.meet.transcript.v2.fileGenerated",
  "time": "2025-03-02T12:00:00.000Z",
  "data": {
    "transcript": {
      "name": "conferenceRecords/CONFERENCE_RECORD_ID/transcripts/TRANSCRIPT_ID"
    }
  }
}
```

Other valid `data` shapes (all allow extracting the conference record ID):

- `conferenceRecord.name` → `"conferenceRecords/CONFERENCE_RECORD_ID"`
- `recording.name` → `"conferenceRecords/CONFERENCE_RECORD_ID/recordings/RECORDING_ID"`
- `participantSession.name` → `"conferenceRecords/.../participants/.../participantSessions/..."`

## Event types of interest

The receiver **enqueues a task** only for these event types (transcript/recording artifact available):

- `google.workspace.meet.transcript.v2.ended`
- `google.workspace.meet.transcript.v2.fileGenerated`
- `google.workspace.meet.recording.v2.ended`
- `google.workspace.meet.recording.v2.fileGenerated`

All other event types are acknowledged with **200** and `"status": "ignored"` and no task is created.

## Response

| HTTP status | Body | Meaning |
|-------------|------|--------|
| 200 | `{"status": "accepted", "task_name": "projects/.../tasks/..."}` | Event valid and task created. |
| 200 | `{"status": "ignored", "reason": "event_type_not_subscribed"}` | Event valid but type not enqueued. |
| 400 | `{"error": "invalid_payload" \| "validation_failed", "message": "..."}` | Malformed or invalid payload. |
| 403 | `{"error": "forbidden", "message": "Invalid or missing webhook verification"}` | Secret configured but missing or wrong. |
| 500 / 503 | `{"error": "enqueue_failed", "message": "..."}` | Task creation failed (503 for transient errors). |

## Idempotency and retries

- The task payload includes `workspace_event_id` and `dedup_key`. The **consumer** (Fetcher) should use these to deduplicate work (e.g. skip or overwrite if the same event is processed more than once).
- On **5xx** responses, the caller (e.g. Pub/Sub push) may retry; the receiver is stateless and does not store event IDs. Duplicate events may create duplicate tasks; deduplication is the responsibility of the Fetcher or a downstream layer.

## Configuring the Workspace Events subscription

1. **Create a Pub/Sub topic** (if not already created for Workspace Events):
   ```bash
   gcloud pubsub topics create workspace-meet-events --project=YOUR_PROJECT
   ```

2. **Create a Google Workspace subscription** that sends Meet events to this topic, using the Workspace Events API (see [Subscribe to Google Meet events](https://developers.google.com/workspace/events/guides/events-meet) and [Create a subscription](https://developers.google.com/workspace/events/guides/create-subscription)). Configure the subscription with the event types you need (e.g. transcript/recording file generated).

3. **Create a Pub/Sub push subscription** that forwards messages to the Event Receiver webhook:
   ```bash
   gcloud pubsub subscriptions create workspace-meet-events-push \
     --topic=workspace-meet-events \
     --push-endpoint=https://workspace-events-receiver-XXXXX-REGION.run.app/workspace-events/meet-webhook \
     --ack-deadline=60
   ```

   If you use `WEBHOOK_VERIFICATION_SECRET`, you can add a custom header in the push subscription (e.g. via a push config that sets `X-Webhook-Secret`) so that the receiver accepts the request.

4. After deployment, the pipeline flow is: **Workspace Events → Pub/Sub topic → push subscription → Event Receiver → Cloud Tasks → Fetcher**.

## References

- PRD Section 1.4 (Event Receiver, Orchestrator/Queue).
- [Subscribe to Google Meet events](https://developers.google.com/workspace/events/guides/events-meet)
- [Create a Google Workspace subscription](https://developers.google.com/workspace/events/guides/create-subscription)
- Service deploy instructions: `services/workspace-events-receiver/DEPLOY.md`
