# Queue and Dead-Letter Configuration (POAGENT-002)

This document describes the Cloud Tasks queue used for Meet artifact processing and the dead-letter path for tasks that fail after all retries. It complements [services/workspace-events-receiver/DEPLOY.md](../services/workspace-events-receiver/DEPLOY.md) and [queue-consumer-contract.md](queue-consumer-contract.md).

## Cloud Tasks queue

- **Queue name:** `meet-artifacts-queue` (configurable via `TASKS_QUEUE`).
- **Purpose:** Decouple event receipt (Event Receiver) from processing (Fetcher). The Event Receiver enqueues jobs with conference/transcript identifiers; Cloud Tasks delivers each job as an HTTP POST to the Fetcher.
- **Retry policy:** Defined in DEPLOY.md (max attempts, backoff, max retry duration). Create or update the queue with the documented `gcloud` commands or use [scripts/create-meet-artifacts-queue.sh](../scripts/create-meet-artifacts-queue.sh).

## Dead-letter: Pub/Sub topic

Cloud Tasks does not provide a built-in dead-letter queue. Tasks that exhaust retries are removed. To satisfy "failed messages after max retries are routed to dead-letter or alerting path", we use:

1. **Pub/Sub topic as DLQ:** The Fetcher (POAGENT-003) publishes the failed payload to a dedicated topic when it detects the last retry attempt.
2. **Optional alerting:** Cloud Monitoring alerts on task failure metrics (see below).

### Create the dead-letter topic

Create a Pub/Sub topic used only for failed tasks (inspection, replay, or downstream handling):

```bash
gcloud pubsub topics create meet-artifacts-dlq --project=YOUR_PROJECT_ID
```

Optional: create a push subscription (e.g. to Cloud Run or Cloud Function) to log or notify on DLQ messages:

```bash
gcloud pubsub subscriptions create meet-artifacts-dlq-push \
  --topic=meet-artifacts-dlq \
  --push-endpoint=https://YOUR_LOGGER_OR_NOTIFIER_URL \
  --project=YOUR_PROJECT_ID
```

### DLQ message contract

When the Fetcher publishes to the DLQ topic, the message body (JSON) should include:

- **Original task payload** (same fields as the Cloud Task body): `conference_record_id`, `event_type`, `workspace_event_id`, `occurred_at`, `raw_resource_name`, `dedup_key`.
- **Failure metadata:**
  - `reason` (string): Short description of the failure (e.g. "Meet API 404", "transcript expired").
  - `task_retry_count` (integer): Value of `X-CloudTasks-TaskRetryCount` at the time of failure (for audit).

Example DLQ message body:

```json
{
  "conference_record_id": "CONFERENCE_RECORD_ID",
  "event_type": "google.workspace.meet.transcript.v2.fileGenerated",
  "workspace_event_id": "workspace-event-id",
  "occurred_at": "2025-03-02T12:00:00.000Z",
  "raw_resource_name": "conferenceRecords/...",
  "dedup_key": "...",
  "reason": "Meet API returned 404; transcript may have expired",
  "task_retry_count": 4
}
```

### Fetcher responsibility (POAGENT-003)

The Fetcher must:

1. Read the `X-CloudTasks-TaskRetryCount` header on each request.
2. Compare it to the queue's `max_attempts` (e.g. 5). If `TaskRetryCount >= max_attempts - 1`, the next failure will be the last attempt (Cloud Tasks will not retry again).
3. On permanent failure (or when returning a non-2xx that will cause Cloud Tasks to retry), if the current attempt is the last one, **publish the payload plus `reason` and `task_retry_count` to the `meet-artifacts-dlq` topic** before returning the error response.

Configuration: the Fetcher needs the DLQ topic name (or project + topic) and credentials to publish (e.g. `roles/pubsub.publisher` on the topic). Prefer environment variables (e.g. `DLQ_TOPIC_PROJECT`, `DLQ_TOPIC_ID`).

## Optional: Cloud Monitoring alert on queue failures

To get notified when tasks fail after retries (in addition to or instead of DLQ), create an alert on Cloud Tasks metrics:

1. In Cloud Console: **Monitoring** > **Alerting** > **Create policy**.
2. Add a condition:
   - Resource type: **Cloud Tasks Queue**.
   - Metric: e.g. **Task count** (filter by result: failed) or **Execution count** (failed).
   - Condition: e.g. "Any time series violates" "count > 0" for a short window (e.g. 5 minutes).
3. Configure notifications (email, Slack, PagerDuty, etc.).

Alternatively, use `gcloud` to create a policy (see [Creating alerting policies](https://cloud.google.com/monitoring/alerts/using-alerting-api)). Example metric filter for failed tasks:

- Metric: `cloudtasks.googleapis.com/queue/task_count` with metric label `result=failed` (if available in your project), or use log-based metrics from Cloud Tasks dispatch logs.

Exact metric names may vary by GCP project; refer to Cloud Monitoring documentation for Cloud Tasks.

## References

- PRD Section 1.4 (Orchestrator/Queue).
- [Configure Cloud Tasks queues](https://cloud.google.com/tasks/docs/configuring-queues)
- [Queue consumer contract (Fetcher)](queue-consumer-contract.md) — endpoint, request body, and headers for the Fetcher
- [Event Receiver DEPLOY](../services/workspace-events-receiver/DEPLOY.md)
