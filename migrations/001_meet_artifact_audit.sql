-- POAGENT-005: Meet artifact audit table for traceability and compliance.
-- Run this in your Postgres instance (e.g. Cloud SQL). Application does not run migrations automatically.

CREATE TABLE IF NOT EXISTS meet_artifact_audit (
    id BIGSERIAL PRIMARY KEY,
    conference_record_id VARCHAR(512) NOT NULL,
    project_id VARCHAR(256) NOT NULL,
    workspace_event_id VARCHAR(256) NOT NULL DEFAULT '',
    dedup_key VARCHAR(512) NOT NULL,
    status VARCHAR(64) NOT NULL,
    event_received_at TIMESTAMPTZ,
    raw_persisted_at TIMESTAMPTZ,
    agent_done_at TIMESTAMPTZ,
    artifacts_created_at TIMESTAMPTZ,
    hu_count INT,
    agent_version VARCHAR(64),
    failure_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_meet_artifact_audit_conference_dedup UNIQUE (conference_record_id, dedup_key)
);

CREATE INDEX IF NOT EXISTS ix_meet_artifact_audit_conference_record_id
    ON meet_artifact_audit (conference_record_id);
CREATE INDEX IF NOT EXISTS ix_meet_artifact_audit_conference_status
    ON meet_artifact_audit (conference_record_id, status);
CREATE INDEX IF NOT EXISTS ix_meet_artifact_audit_status
    ON meet_artifact_audit (status);

COMMENT ON TABLE meet_artifact_audit IS 'One row per processing run (event/job). Updated at event_received, raw_persisted, agent_done, artifacts_created or failed states.';
