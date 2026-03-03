# Audit DB schema (POAGENT-005)

This document describes the Audit DB used for traceability, status tracking, and compliance (retention, deletion). References: PRD Section 1.4 (Audit DB), F9, Flow 3 (deletion requests).

## 1. Purpose

- Store one record per processing run (one Workspace Event / Meet artifact job).
- Write at key steps: event received, raw persisted, agent done, artifacts created (plus failed states).
- Support queries by meeting id (conference_record_id) and status for operations and deletion flows.

## 2. Technology choice

- **Recommended: PostgreSQL** (e.g. Cloud SQL). Clear schema, indexes on `(conference_record_id, status)`, simple SQL for Flow 3 deletion.
- **Alternative: Firestore**. Document design and query patterns are described in section 7 for serverless-only stacks.

## 3. Postgres schema

### 3.1 Table: `meet_artifact_audit`

| Column | Type | Description |
|--------|------|-------------|
| `id` | BIGSERIAL | Primary key. |
| `conference_record_id` | VARCHAR(512) NOT NULL | Meet conference record ID (meeting identifier). |
| `project_id` | VARCHAR(256) NOT NULL | Project slug / id (e.g. from config or future payload). |
| `workspace_event_id` | VARCHAR(256) NOT NULL DEFAULT '' | Workspace event ID for deduplication. |
| `dedup_key` | VARCHAR(512) NOT NULL | Business key for upsert: workspace_event_id or fallback. |
| `status` | VARCHAR(64) NOT NULL | Current status (see status enum below). |
| `event_received_at` | TIMESTAMPTZ | When the event was received (webhook). |
| `raw_persisted_at` | TIMESTAMPTZ | When raw_transcript.json was written to GCS. |
| `agent_done_at` | TIMESTAMPTZ | When the agent pipeline completed (future). |
| `artifacts_created_at` | TIMESTAMPTZ | When artifacts were written to Drive (future). |
| `hu_count` | INT | Number of user stories produced (set at agent_done). |
| `agent_version` | VARCHAR(64) | Agent version at processing time (future). |
| `failure_reason` | TEXT | Optional reason for failed / no_transcript / transcript_expired. |
| `created_at` | TIMESTAMPTZ NOT NULL DEFAULT now() | First insert time. |
| `updated_at` | TIMESTAMPTZ NOT NULL DEFAULT now() | Last update time. |

### 3.2 Status enum values

| Status | When set |
|--------|----------|
| `event_received` | Event Receiver after enqueue success. |
| `raw_persisted` | Fetcher after successful GCS write. |
| `no_transcript` | Fetcher when transcript is empty or not available. |
| `transcript_expired` | Fetcher when Meet API returns expired/unavailable. |
| `failed` | Fetcher (or later stages) on Meet API / GCS / other failure. |
| `agent_done` | Agent when pipeline completes (future). |
| `artifacts_created` | Artifact Generator after Drive write (future). |

### 3.3 Constraints and indexes

- **Unique constraint** for upsert: `(conference_record_id, workspace_event_id)`. If `workspace_event_id` can be empty, use `dedup_key` as unique key instead; the migration uses `(conference_record_id, dedup_key)` so that one run per event is identified even when workspace_event_id is empty.
- **Indexes**:
  - `(conference_record_id)` — list all runs for a meeting (deletion flow).
  - `(conference_record_id, status)` — filter by meeting and status.
  - `(status)` — operational dashboards and KPIs.

See the SQL migration script for the exact DDL.

## 4. Upsert key

All writers use the same logical key so that:
- Event Receiver creates the row (or no-op if Audit DB is disabled).
- Fetcher (and later Agent, Artifact Generator) update the same row.

**Key:** `(conference_record_id, dedup_key)` where `dedup_key = workspace_event_id or fallback "{conference_record_id}:{event_type}:{occurred_at}"` (same as task payload). The migration uses a unique constraint on `(conference_record_id, dedup_key)`.

## 5. Write contract for downstream services

### 5.1 Event Receiver

- **When:** After `enqueue_meet_artifact_task` succeeds.
- **Action:** Upsert row with `status = 'event_received'`, set `event_received_at = now()`, `conference_record_id`, `project_id` (from config), `workspace_event_id`, `dedup_key`, `occurred_at` (if available). If Audit DB is not configured, skip (no error).

### 5.2 Fetcher

- **Success (transcript persisted):** Upsert `status = 'raw_persisted'`, `raw_persisted_at = now()`.
- **Success but no transcript:** Upsert `status = 'no_transcript'`, optional `failure_reason`.
- **Transcript expired/unavailable (e.g. 404 or empty from API):** Upsert `status = 'transcript_expired'`, optional `failure_reason`.
- **Any other failure (Meet API error, GCS error):** Upsert `status = 'failed'`, `failure_reason = <message>`.
- **Key:** Same `(conference_record_id, dedup_key)` from task payload. If Event Receiver did not write, Fetcher upsert still inserts a new row.

### 5.3 Agent (future)

- **When:** When the agent pipeline completes (after processing raw_transcript.json).
- **Action:** Upsert by `(conference_record_id, dedup_key)`; set `status = 'agent_done'`, `agent_done_at = now()`, `hu_count = N`, `agent_version = "x.y"`.

### 5.4 Artifact Generator (future)

- **When:** After writing requirements.md and Google Doc to Drive.
- **Action:** Upsert by `(conference_record_id, dedup_key)`; set `status = 'artifacts_created'`, `artifacts_created_at = now()`. Optionally extend schema later with `drive_file_ids` (e.g. JSON or separate table) if needed.

## 6. Query examples

- **By meeting id:** `SELECT * FROM meet_artifact_audit WHERE conference_record_id = $1 ORDER BY created_at DESC;`
- **By meeting id and status:** `SELECT * FROM meet_artifact_audit WHERE conference_record_id = $1 AND status = $2;`
- **For deletion flow (Flow 3):** Use `conference_record_id` to find all audit records (and derived artifact paths); then delete or anonymise files and update or tombstone audit rows.

## 7. Firestore alternative (optional)

If the team uses Firestore instead of Postgres:

- **Collection:** `meet_artifact_audit`.
- **Document ID:** Use `dedup_key` (or a composite such as `{conference_record_id}_{workspace_event_id}`) so that upserts are done by `set` with merge on that document ID.
- **Fields:** Same logical fields as the Postgres table (conference_record_id, project_id, workspace_event_id, dedup_key, status, event_received_at, raw_persisted_at, agent_done_at, artifacts_created_at, hu_count, agent_version, failure_reason, created_at, updated_at). Store timestamps as Firestore timestamps.
- **Queries:** Composite index on `(conference_record_id, status)` for "by meeting and status"; index on `conference_record_id` for listing all runs for a meeting.
