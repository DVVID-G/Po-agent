# Acceptance procedure — POAGENT-006: Process meeting transcript automatically after meeting ends

This document describes how to verify the acceptance criteria for POAGENT-006. The story validates the end-to-end pipeline from Workspace Event to raw transcript persistence and audit (POAGENT-001 to POAGENT-005). Organizer notification (links to artifacts) is covered by a separate notification story and is out of scope here.

## Prerequisites

- **Workspace Events Receiver** deployed or run locally (e.g. `http://localhost:8080` or Cloud Run URL).
- **Meet Fetcher** deployed or run locally (e.g. `http://localhost:8081` or Cloud Run URL).
- **Cloud Tasks**: Queue created and configured with `TARGET_SERVICE_URL` pointing at the Fetcher base URL (see [workspace-events-receiver/DEPLOY.md](../services/workspace-events-receiver/DEPLOY.md)).
- **Optional**: GCS bucket for raw transcripts (`GCS_RAW_BUCKET` on Fetcher). If empty, Fetcher still returns 200 but does not persist to GCS.
- **Optional**: Audit DB (Postgres) with `meet_artifact_audit` table; `AUDIT_DB_URL` set on both Receiver and Fetcher. If empty, pipeline runs but no audit rows are written.

Payload and endpoint contracts: [event-receiver-webhook.md](event-receiver-webhook.md), [queue-consumer-contract.md](queue-consumer-contract.md).

---

## Step 1: Trigger the pipeline with a Workspace Event (AC1)

Simulate "Meet with transcription ended" by sending a valid event to the webhook.

### Option A — Direct JSON (no Pub/Sub)

POST to `{RECEIVER_BASE_URL}/workspace-events/meet-webhook`:

```json
{
  "id": "acceptance-test-ev-001",
  "type": "google.workspace.meet.transcript.v2.fileGenerated",
  "time": "2025-03-03T14:00:00.000Z",
  "data": {
    "transcript": {
      "name": "conferenceRecords/CONFERENCE_RECORD_ID/transcripts/TRANSCRIPT_ID"
    }
  }
}
```

Replace `CONFERENCE_RECORD_ID` and `TRANSCRIPT_ID` with real IDs if you want the Fetcher to call the real Meet API; for acceptance you can use placeholders and then verify either (a) task creation only, or (b) full flow with a real Meet that has transcript data.

**Headers**: `Content-Type: application/json`. If `WEBHOOK_VERIFICATION_SECRET` is set, add `X-Webhook-Secret: <secret>` or `Authorization: Bearer <secret>`.

**Expected**: HTTP 200 with body `{"status": "accepted", "task_name": "projects/.../tasks/..."}`.

### Option B — Pub/Sub push shape

Base64-encode the same event JSON (without the outer `message` wrapper) and send:

```json
{
  "message": {
    "data": "<base64-encoded event JSON>",
    "messageId": "msg-001",
    "publishTime": "2025-03-03T14:00:00.000Z"
  }
}
```

**Expected**: Same 200 and `task_name` as above.

### Verify AC1

- **Task created**: In Google Cloud Console, Cloud Tasks, open the queue and confirm a new task exists (or check logs for "cloud_task_created").
- **Fetcher invoked**: Either wait for Cloud Tasks to dispatch to the Fetcher and check Fetcher logs for a request to `/process-meet-artifact`, or (for a quick test without real Meet) call the Fetcher directly with the same payload shape (see Step 2) to confirm the contract.

---

## Step 2: Verify raw transcript persistence (AC2)

After the Fetcher processes a task (either from Cloud Tasks or from a direct POST for testing):

1. **When GCS is configured**: Check that the object exists at:
   - Bucket: value of `GCS_RAW_BUCKET`.
   - Object name: `Projects/{project_slug}/meetings/{YYYYMMDD_HHMM}/raw_transcript.json`
   - `project_slug` comes from Fetcher config `DEFAULT_PROJECT_SLUG` (e.g. `default`).
   - `YYYYMMDD_HHMM` is derived from the task payload `occurred_at` or from the fetch time.

2. **Content**: The object should be JSON with at least `conference_record_id`, `status`, `entries` (array of transcript segments), and `fetched_at`.

If GCS is not configured, the Fetcher still returns 200 with the same JSON in the response body; persistence is then not exercised (acceptable for a minimal run).

---

## Step 3: Verify processing status in Audit DB (AC3)

When `AUDIT_DB_URL` is set on both services:

1. **After webhook (Receiver)**:
   - Query: `SELECT * FROM meet_artifact_audit WHERE conference_record_id = 'CONFERENCE_RECORD_ID' AND dedup_key = 'acceptance-test-ev-001' ORDER BY updated_at DESC LIMIT 1;`
   - Expect one row with `status = 'event_received'` and `event_received_at` set.

2. **After Fetcher success**:
   - Same row (or same `conference_record_id` + `dedup_key`) should now have `status = 'raw_persisted'` and `raw_persisted_at` set (when transcript was persisted to GCS).
   - If the Meet had no transcript: `status = 'no_transcript'`.
   - If the run failed: `status = 'failed'` or `transcript_expired` and `failure_reason` populated.

---

## Step 4: Organizer links (AC4)

**Out of scope** for this story. Acceptance: "N/A — covered by notification story."

---

## Acceptance checklist (PO sign-off)

| Criterion | Verification | Done |
|-----------|--------------|------|
| AC1: When a Meet with transcription ends, a Workspace Event triggers the pipeline. | POST transcript event to webhook; confirm task created and Fetcher invoked (logs or direct call). | [ ] |
| AC2: Raw transcript is persisted under the canonical path before API expiry. | After processing, confirm `raw_transcript.json` at `Projects/{project_slug}/meetings/{YYYYMMDD_HHMM}/raw_transcript.json` in GCS (or response body when GCS disabled). | [ ] |
| AC3: Processing status is recorded in Audit DB. | Confirm `event_received` then `raw_persisted` (or `no_transcript`/`failed`/`transcript_expired`) in `meet_artifact_audit`. | [ ] |
| AC4: Organizer receives links to artifacts within agreed SLA. | N/A (notification story). | [ ] |

---

## References

- [Event Receiver Webhook](event-receiver-webhook.md)
- [Queue Consumer Contract](queue-consumer-contract.md)
- [Product Backlog — POAGENT-006](product-backlog.md)
