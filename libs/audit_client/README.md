# Audit client (POAGENT-005)

Shared Postgres client for the `meet_artifact_audit` table. Used for traceability, status tracking, and compliance.

## Schema

See [docs/audit-db-schema.md](../../docs/audit-db-schema.md) and [migrations/001_meet_artifact_audit.sql](../../migrations/001_meet_artifact_audit.sql).

## Usage

Services may use this package when building from the monorepo root (e.g. `pip install -e libs/audit_client`), or copy the client code into their own `app/audit_client.py` (as done in `workspace-events-receiver` and `meet-fetcher` for Docker builds from the service directory).

When `AUDIT_DB_URL` is empty, all upsert functions no-op (no error).

## API

- `upsert_event_received(audit_db_url, conference_record_id, project_id, workspace_event_id, dedup_key, occurred_at=None)`
- `upsert_raw_persisted(audit_db_url, conference_record_id, project_id, workspace_event_id, dedup_key)`
- `upsert_no_transcript(...)`, `upsert_transcript_expired(...)`, `upsert_failed(...)`
- `upsert_agent_done(...)`, `upsert_artifacts_created(...)` (for future Agent and Artifact Generator)

## Dependencies

`psycopg2-binary>=2.9.0,<3.0`
