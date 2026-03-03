# Product Requirements Document (PRD)
## Senior Product Owner Agent — Post-Meeting Artifact Pipeline

**Version:** 1.0  
**Scope:** Event-driven flow (Workspace Events + Meet REST API). Real-time / during-meeting flows are out of scope.  
**Last updated:** 2025-03-02

---

# SECTION 1: PRODUCT REQUIREMENTS DOCUMENT — EXECUTIVE LEVEL

## 1.1 Executive Summary

### Elevator Pitch

*"Turn every Google Meet into structured product artifacts: from meeting transcript to requirements and user stories in Drive and Docs, automatically."*

### Problem vs. Solution

| Problem | Solution |
|--------|----------|
| Product Owners and teams lose valuable context and decisions discussed in meetings; manual note-taking is incomplete and inconsistent. | An AI agent acts as a "Senior PO" that, after each Meet, ingests the transcript and produces normalized requirements, user stories with acceptance criteria, and editable documents in Google Drive and Google Docs. |
| Extracting requirements and user stories from long transcripts is time-consuming and error-prone. | A modular LLM/NLP pipeline (preprocess, context, NER, synthesis, story generation, validation) extracts actors, functional/non-functional requirements, and HUs with Given-When-Then criteria. |
| Artefacts are scattered; traceability between meetings and deliverables is weak. | Centralised storage under a predictable path (`/Projects/{project}/meetings/{date_time}/`), with raw transcript, Markdown, and Google Doc plus audit metadata and optional notifications. |

---

## 1.2 Introduction and Objectives

### Purpose

To deliver a fully automated pipeline that, **after each Google Meet** where transcription (or recording) is available:

1. Detects artifact availability via Google Workspace Events.
2. Captures and normalises the transcript (speaker + timestamps).
3. Runs an agent pipeline to extract stakeholders, requirements, and user stories with acceptance criteria.
4. Persists artefacts in Google Drive (Markdown + raw) and Google Docs (editable document).
5. Notifies interested parties and records audit metadata.

### Business Goals

- **Reduce time-to-artifact:** From "meeting ended" to "requirements.md and Doc available" without manual drafting.
- **Improve consistency:** Standardised format for user stories and requirements across meetings and projects.
- **Preserve traceability:** Raw transcript and source timestamps/speakers linked to each requirement and HU.
- **Enable governance:** Audit DB and retention policies for compliance and deletion requests.

### Short- and Long-Term Goals

| Horizon | Goals |
|---------|--------|
| **Short term** | Reliable event-to-artifact flow; one project/workspace; Markdown + Google Doc output; basic notification to organizer. |
| **Long term** | Multi-project support; optional Jira/Asana backlog sync; richer speaker mapping (Calendar/participants); dashboard and search over artefacts. |

---

## 1.3 Stakeholders

| Stakeholder | Role | Interest | Influence | Notes |
|-------------|------|----------|------------|--------|
| **Product Owners** | End users | High | High | Primary beneficiaries; consume requirements and HUs. |
| **Engineering leads / Dev teams** | End users | High | Medium | Consume HUs and acceptance criteria for implementation. |
| **Workspace / IT admin** | Buyer / Config | Medium | High | Enables APIs, scopes, Service Account, retention policies. |
| **Compliance / Legal** | Regulator | Medium | High | Consent, retention, deletion, audit logs. |
| **Meeting organizers** | End users | High | Medium | Receive notifications and links to artefacts. |
| **Support** | Operations | Low | Medium | Incidents, monitoring, runbooks. |
| **Partners (future)** | Integrators | Low | Low | Jira, Asana, Slack integrations. |

---

## 1.4 Main Components and Sitemaps

### Macro Structure (Logical)

The product is a **backend pipeline** plus **storage and notification**; there is no end-user web app in scope for v1. Conceptual structure:

```mermaid
flowchart TB
    subgraph external["External"]
        Meet[Google Meet]
        WSE[Workspace Events]
        MeetAPI[Meet REST API]
    end

    subgraph pipeline["PO Agent Pipeline"]
        ER[Event Receiver]
        Q[Pub/Sub + Cloud Tasks]
        F[Fetcher]
        Raw[Raw persistence: GCS/Drive]
        ADK[Agent layer: ADK runtime]
        AG[Artifact Generator]
        Notif[Notifier]
        Audit[Audit DB]
    end

    Drive[Drive: .md + Doc]

    Meet -->|artifacts ready| WSE
    WSE -->|push event| ER
    ER -->|enqueue| Q
    Q -->|trigger| F
    F -->|fetch transcript| MeetAPI
    MeetAPI -->|entries| F
    F -->|raw_transcript.json| Raw
    Raw --> ADK
    ADK -->|structured output| AG
    AG -->|upload| Drive
    AG --> Notif
    F -.->|write| Audit
    ADK -.->|write| Audit
    AG -.->|write| Audit
```

Same flow as sequential steps:

1. **Google Meet** (transcript/recording available) triggers **Workspace Events**.
2. **Workspace Events** pushes to **Event Receiver** (webhook).
3. **Event Receiver** enqueues job to **Pub/Sub + Cloud Tasks**.
4. **Fetcher** is triggered by the queue, calls **Meet REST API** for transcript entries, then persists to **Raw persistence (GCS/Drive)**.
5. **Agent layer (ADK)** reads raw transcript, runs pipeline; outputs to **Artifact Generator**.
6. **Artifact Generator** writes **requirements.md** and Google Doc to **Drive**, and triggers **Notifier**.
7. **Audit DB** is updated at Fetcher, Agent, and Artifact Generator stages (dotted lines).

### Component Summary

| Component | Responsibility |
|-----------|----------------|
| **Event Receiver** | Public webhook (Cloud Run/Functions) receiving Workspace Events when artifacts are ready. API contract and subscription setup: [Event Receiver Webhook](event-receiver-webhook.md). |
| **Orchestrator / Queue** | Pub/Sub + Cloud Tasks for reliability and retries. |
| **Fetcher** | Calls Meet API for `conferenceRecords`, `transcripts`, `entries`; persists `raw_transcript.json`. |
| **Raw persistence** | Immediate copy of transcript to GCS/Drive (before API expiry window). |
| **Agent layer (ADK)** | Preprocessor, Context Builder, Extractor, Synthesizer, Story Generator, Validator, Writer. |
| **Artifact Generator** | Produces `requirements.md` and Google Doc via Drive/Docs APIs. |
| **Notifier** | Sends links and summary to organizer (email/chat). |
| **Audit DB** | Postgres/Firestore for metadata, status, traceability. |

There is no sitemap of navigation; the "surface" for users is: **notifications + shared Drive/Docs links**.

---

## 1.5 Features and Functionality

### Must-have (MVP)

| ID | Feature | Description |
|----|---------|-------------|
| F1 | **Event subscription** | Subscribe to Workspace Events for Meet (conference/transcript/recording) and receive push notifications when artifacts are ready. |
| F2 | **Transcript fetch and raw persistence** | On event, fetch transcript entries via Meet API and persist `raw_transcript.json` to GCS and/or Drive before expiry. |
| F3 | **Transcript normalization** | Normalize transcript entries (speaker, timestamps, cleaned text) for downstream agent. |
| F4 | **Agent pipeline** | Run Preprocessor, Context Builder, Entity/Intent Extractor, Requirement Synthesizer, Story Generator, Validator, Writer (ADK-based). |
| F5 | **Requirements and HUs output** | Generate structured requirements and user stories (ID, Title, As a/I want/So that, Acceptance Criteria, Notes with timestamps). |
| F6 | **Markdown artifact** | Produce `requirements.md` with H1/H2, tables, and timestamp linkage; upload to Google Drive under project/meeting path. |
| F7 | **Google Doc artifact** | Create and style a Google Doc (headings, TOC, numbered HUs) via Docs API and store in Drive. |
| F8 | **Predictable storage path** | Use path pattern: `/Projects/{project-slug}/meetings/{YYYYMMDD_HHMM}/` for raw, .md, and Doc. |
| F9 | **Audit and metadata** | Record processing status, meeting id, project id, HU count, agent version in Audit DB and Drive file properties. |
| F10 | **Notification to organizer** | Send email (or optional chat) with links to `requirements.md` and Google Doc. |
| F11 | **Security and compliance** | OAuth 2.0 / Service Account with minimal scopes; participant consent consideration; retention and deletion support. |

### Nice-to-have

| ID | Feature | Description |
|----|---------|-------------|
| N1 | **Calendar-based project mapping** | Use Calendar API to map event/organizer to project slug and target folder. |
| N2 | **Slack / Chat notification** | Optional integration to post links in Slack or similar. |
| N3 | **Jira / Asana backlog** | Create issues or backlog items from generated HUs. |
| N4 | **Search and indexing** | Search over requirements and HUs (Drive metadata or external index). |

---

## 1.6 Key User Stories

| ID | Story | Acceptance (high level) |
|----|-------|-------------------------|
| US1 | As a **Product Owner**, I want the system to process the meeting transcript automatically after the meeting ends, so that I get requirements and user stories without manual extraction. | Event triggers pipeline; organizer receives links to .md and Doc within agreed SLA. |
| US2 | As a **PO**, I want requirements and user stories in a standard format (As a / I want / So that, Given-When-Then), so that the team can use them directly in backlog refinement. | All HUs include role, value, testable criteria; output follows template. |
| US3 | As an **organizer**, I want to receive a notification with links to the generated artifacts, so that I can share them quickly with stakeholders. | Notifier sends email (and optionally chat) with Drive/Doc links. |
| US4 | As a **compliance officer**, I want raw transcripts and processing metadata to be stored and deletable according to policy, so that we meet retention and right-to-erasure requirements. | Raw transcript in controlled storage; retention and deletion process documented and supported. |
| US5 | As an **admin**, I want the system to use a Service Account with minimal scopes and no per-user OAuth, so that we can run it at scale without user interaction. | OAuth 2.0 domain-wide delegation; least-privilege scopes; no manual user consent per run. |

---

## 1.7 Design and User Experience (UX/UI)

- **No end-user UI in scope for v1.** Interaction is via:
  - **Notifications:** Email (and optionally chat) with clear subject, short summary, and direct links to `requirements.md` and the Google Doc.
  - **Artifacts:** Markdown and Google Doc must be readable and well-structured (headings, lists, tables, consistent HU template).
- **Design and style guidelines for artifacts:**
  - **Tone:** Neutral, professional; same voice as a Senior PO (clear, concise, actionable).
  - **Structure:** H1 = project/meeting; H2 = sections (e.g. Requirements, User Stories); tables for metadata; numbered HUs with anchors.
  - **Usability:** Documents must be suitable for copy-paste into backlog tools and for on-screen reading; avoid hallucination; only state what is explicit or strongly inferable; map speakers to canonical names where possible.

---

## 1.8 High-Level Technical Requirements

| Area | Requirement |
|------|-------------|
| **Hardware / runtime** | Cloud Run and/or Cloud Functions; worker for Fetcher/Agent (scale to zero or fixed workers); Postgres or Firestore for Audit DB. |
| **Software / APIs** | Google Meet REST API, Google Workspace Events API, Google Drive API, Google Docs API; optional Google Calendar API. Google Cloud: Pub/Sub, Cloud Tasks, GCS. |
| **Interoperability** | Webhook must accept Workspace Events payload; output must be consumable by Drive and Docs APIs (multipart/resumable upload; Docs batchUpdate). |
| **Customisation** | Project slug and folder mapping configurable (e.g. via config or Calendar); agent version and prompt set configurable. |
| **Legal / norms** | Inform participants that transcripts are processed and stored (consent); support retention policies and deletion; design for GDPR-friendly data handling (minimisation, purpose limitation). HIPAA not in scope unless explicitly required later. |

---

## 1.9 Project Planning

### Major Milestones

| # | Milestone | Description |
|---|------------|-------------|
| M1 | **Event ingestion** | Event Receiver + Pub/Sub subscription; receive and log Workspace Events for Meet. |
| M2 | **Transcript fetch and raw persistence** | Fetcher calls Meet API; persist `raw_transcript.json` to GCS/Drive; handle expiry. |
| M3 | **Agent pipeline** | ADK-based pipeline: normalize, context, extract, synthesize, generate HUs, validate, write. |
| M4 | **Artifact generation** | Generate `requirements.md` and Google Doc; upload to Drive with path convention. |
| M5 | **Notification and audit** | Notifier + Audit DB updates; end-to-end test with real meeting. |
| M6 | **Security and compliance** | Scopes locked; Secret Manager; audit logs; retention/deletion documented. |

### Suggested Roadmap (indicative)

| Phase | Duration | Deliverables |
|-------|----------|--------------|
| Phase 1 — Ingest | 2–3 weeks | M1, M2 |
| Phase 2 — Agent and artifacts | 3–4 weeks | M3, M4 |
| Phase 3 — Notify and operate | 1–2 weeks | M5, M6 |

### Critical Dependencies

- **Workspace Events** subscription approved and delivering events for the target Meet resources.
- **Meet REST API** and **transcript** availability (transcription enabled in meeting; transcript/recording ready after end).
- **Drive and Docs APIs** and quotas; Service Account or domain-wide delegation configured.
- **Immediate fetch:** Transcript entries expire (e.g. 30 days); raw persistence must happen as soon as the event is received.

---

## 1.10 Acceptance Criteria and KPIs

### Definition of Done (per feature / release)

- Feature implemented and covered by automated tests where applicable.
- Documented in runbook or ADR if it affects operations or security.
- No critical security or compliance open issues for the scope (scopes, secrets, audit, retention).

### Success Metrics (KPIs)

| KPI | Target | Measurement |
|-----|--------|-------------|
| **Pipeline success rate** | ≥ 95% of events result in artifacts (raw + .md + Doc) when transcript is available. | Audit DB / logs: event in vs. artifact created. |
| **Latency (event to artifact)** | P95 &lt; 15 minutes from event to organizer notification. | Timestamp event received → notifier sent. |
| **Artifact quality** | ≥ 90% of HUs pass Validator rules (actor, value, testable criteria). | Agent output vs. validation result. |
| **Zero data loss** | 100% of processed meetings have raw transcript persisted before API expiry. | Fetcher + raw persistence logs. |

---

## 1.11 Appendices and Resources

### Glossary

| Term | Definition |
|------|------------|
| **ADK** | Agent Development Kit (Google); runtime and patterns for modular agents (prompt, context, tools). |
| **Conference record** | Meet API resource representing one meeting instance. |
| **Transcript entries** | Time-bounded text segments (speaker, start/end, text) from a Meet transcript; may expire after a period. |
| **HU** | User Story. |
| **Workspace Events** | Google API for push notifications on Workspace resource changes (e.g. Meet conference/transcript). |
| **Domain-wide delegation** | Service Account acting on behalf of users in a Workspace domain without per-user OAuth. |

### External References

- [Google Meet API](https://developers.google.com/workspace/meet)
- [Google Workspace Events API](https://developers.google.com/workspace/events)
- [Google Drive API](https://developers.google.com/drive)
- [Google Docs API](https://developers.google.com/docs)
- [Workspace Events — Subscribe to Meet events](https://developers.google.com/workspace/events/guides/events-meet)
- Discovery document: `docs/discovery.md` (single source for event-driven + REST flow).

---

# SECTION 2: SYSTEMS ANALYSIS AND USE CASES

## 2.1 Use Case Diagram (Mermaid)

```mermaid
flowchart LR
    O["Organizer"]
    PO["Product Owner"]
    A["Workspace Admin"]
    C["Compliance"]

    subgraph "PO Agent Pipeline"
        UC1["Receive artifact event"]
        UC2["Fetch and persist transcript"]
        UC3["Run agent pipeline"]
        UC4["Generate requirements and HUs"]
        UC5["Persist Markdown and Doc"]
        UC6["Notify organizer"]
        UC7["Record audit metadata"]
    end

    O --> UC1
    O --> UC6
    PO --> UC5
    A --> UC1
    C --> UC7

    UC1 -.-> UC2
    UC2 -.-> UC3
    UC3 -.-> UC4
    UC4 -.-> UC5
    UC5 -.-> UC6
    UC3 -.-> UC7
    UC5 -.-> UC7
```

---

## 2.2 Critical Flows (Textual)

### Flow 1: Happy path — Event to artifacts and notification

**Description:** A Google Meet ends with transcription enabled. Workspace Events sends a notification; the pipeline fetches the transcript, runs the agent, generates Markdown and Google Doc, and notifies the organizer.

**Steps:**

1. Meeting ends; transcript (and/or recording) becomes available. Workspace Events API emits an event (e.g. transcript or conference artifact ready) to the configured Pub/Sub topic or webhook.
2. **Event Receiver** (Cloud Run/Functions) receives the payload, validates it, extracts `conferenceRecordId` (or equivalent), and publishes a message to the internal Pub/Sub topic (or pushes a Cloud Task).
3. **Fetcher** worker pulls the task, calls Meet API `conferenceRecords/{id}/transcripts` and for each transcript `transcripts/entries.list`, retrieves all entries. It persists the full payload as `raw_transcript.json` to GCS and/or Drive (under the project/meeting path) to avoid expiry loss.
4. **Agent (ADK)** reads `raw_transcript.json`, runs: Preprocessor (normalize segments) → Context Builder (participants, domain, goals) → Entity/Intent Extractor (requirements, decisions, risks) → Requirement Synthesizer → Story Generator (HUs with acceptance criteria) → Validator (quality rules) → Writer (Markdown structure + Doc request model).
5. **Artifact Generator** builds `requirements.md` from the Writer output, uploads it to Drive via `files.create` + multipart/resumable upload. It then calls Docs API `documents.create` and `documents.batchUpdate` to create a Google Doc with headings, TOC, and numbered HUs, and saves it in the same Drive folder.
6. **Notifier** sends an email to the meeting organizer (and optionally to a chat channel) with the links to `requirements.md` and the Google Doc and a short summary.
7. **Audit DB** is updated at Fetcher (raw persisted), Agent (processing done), and Artifact Generator (files created) with meeting id, project id, status, HU count, agent version.

**Alternatives / exceptions:**

- **No transcript available:** Event may refer to a meeting without transcript. Fetcher detects empty or missing transcript; pipeline marks run as "no transcript" in Audit DB and optionally notifies organizer that no artifact was generated.
- **Meet API or Drive/Docs failure:** Cloud Tasks/Pub/Sub retries; after max retries, message goes to dead-letter; alerting and manual replay or investigation.
- **Validator flags low-quality HUs:** Agent still produces artifacts; Writer can add a "Review" section or flags; no blocking of artifact generation.

---

### Flow 2: Transcript expiry and immediate persistence

**Description:** Ensures raw transcript is never lost due to Meet API transcript entry expiry (e.g. 30 days). The critical design is "fetch and persist as soon as the event is received."

**Steps:**

1. Workspace Events delivers the event; Event Receiver enqueues the job with minimal delay.
2. Fetcher is scaled so that jobs are processed within minutes (or seconds). It calls Meet API and gets all transcript entries.
3. Before any heavy processing (agent run), Fetcher writes `raw_transcript.json` to GCS (and optionally to Drive) in the canonical path. Only after successful write does it trigger or pass control to the Agent.
4. If Agent or Artifact Generator fails later, the raw transcript is already stored; reprocessing can be done from the stored file without calling Meet API again.

**Alternatives / exceptions:**

- **Event delayed:** If the event is delayed beyond the expiry window, Meet API may return empty or 404 for entries. Fetcher records "transcript expired or unavailable" in Audit DB; no raw file; optional notification to admin.
- **Partial entries:** If the API returns partial data, persist what is available and log a warning; Agent runs on partial transcript.

---

### Flow 3: Security, consent, and retention

**Description:** Covers how the system obtains authority to read Meet data, notifies participants, and supports retention and deletion.

**Steps:**

1. **Auth:** Workspace Admin configures a Service Account with domain-wide delegation and minimal scopes (Meet read, Drive, Docs, Cloud). The pipeline runs as this Service Account (or impersonates it); no per-user OAuth for the automated flow.
2. **Consent and transparency:** Organization policy (or onboarding) requires that meeting organizers inform participants that the meeting may be transcribed and that transcripts will be processed and stored for generating requirements and user stories. The product does not collect consent in-app; it relies on organizational process.
3. **Retention:** Raw transcripts and generated artifacts are stored in a controlled bucket/folder. Retention policy (e.g. 90 days, 1 year) is configured; lifecycle rules or a retention job can delete or archive after the period.
4. **Deletion requests:** If a user or compliance requests deletion (e.g. right to erasure), operations identify all artifacts linked to that meeting (or user) from Audit DB and Drive metadata, delete or anonymise the files, and update Audit DB. Raw transcript in GCS/Drive is deleted in the same process.

**Alternatives / exceptions:**

- **Sensitive scopes:** If the organization uses restricted/scoped APIs, Google may require app verification or security assessment; Admin must complete that before production.
- **No domain-wide delegation:** In that case, only meetings where a user has explicitly authorized the app could be processed; not typical for "all company Meets" automation.

---

# Diagrama de arquitectura (Mermaid)

```mermaid
flowchart LR
  subgraph GCP
    EV["Workspace Events API"] --> WR["Webhook Cloud Run"]
    WR --> PUB["Pub/Sub Topic"]
    PUB --> FETCH["Fetcher Worker"]
    FETCH --> RAW["GCS Drive raw_transcript"]
    FETCH --> AGENT["ADK Agent Runtime"]
    AGENT --> MD["Markdown Generator"]
    AGENT --> DOC["Google Docs Builder"]
    MD --> DRIVE["Drive requirements.md"]
    DOC --> DOCAPI["Docs API to Drive"]
    AGENT --> AUDIT["Audit DB"]
    WR --> NOTIF["Notifier Email or Chat"]
  end

  subgraph GoogleWorkspace
    GM["Google Meet API"] --> EV
    GM --> FETCH
  end

  style GCP fill:#f8f9fa,stroke:#333,stroke-width:1px
  style GoogleWorkspace fill:#ffffff,stroke:#333,stroke-width:1px
```

**End of PRD.**
