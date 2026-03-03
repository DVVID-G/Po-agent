# Product Backlog — Senior PO Agent (Post-Meeting Artifact Pipeline)

**Source:** PRD v1.0 (Event-driven flow, Workspace Events + Meet REST API)  
**Generated:** 2025-03-03  
**Scope:** From event ingestion to requirements + user stories in Drive/Docs and notification.

---

## EPIC 1 — Event ingestion and transcript capture (Phase 1)

### POAGENT-001
**TIPO:** Tarea Técnica
**TÍTULO:** Implement Event Receiver webhook for Workspace Events  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #workspace-events #webhook  

**DESCRIPCIÓN:**  
*Proposito:* Allow the pipeline to be triggered when Meet artifacts (transcript/recording) become available.  
*Detalle:* Expose a public HTTP endpoint (Cloud Run or Cloud Functions) that receives push notifications from Google Workspace Events API. Validate payload, extract `conferenceRecordId` (or equivalent), and publish to internal Pub/Sub topic or enqueue Cloud Task. Handle signature verification and idempotency where applicable.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Webhook endpoint is publicly reachable and accepts POST from Workspace Events.  
- [ ] Payload is validated (structure, required fields).  
- [ ] Conference/transcript identifiers are extracted and passed to queue (Pub/Sub or Cloud Tasks).  
- [ ] Invalid or malformed payloads are logged and return appropriate HTTP status (e.g. 400).  
- [ ] Document endpoint URL and payload contract for subscription configuration.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD Section 1.4 Event Receiver; Workspace Events API subscription must be configured to target this endpoint. Endpoint URL, payload contract, and subscription setup: [Event Receiver Webhook](event-receiver-webhook.md). Implementation: `services/workspace-events-receiver/`.

---

### POAGENT-002
**TIPO:** Tarea Técnica
**TÍTULO:** Configure Pub/Sub topic and Cloud Tasks for event processing  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 3 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #pubsub #cloud-tasks  

**DESCRIPCIÓN:**  
*Proposito:* Decouple event receipt from processing and enable retries and backpressure.  
*Detalle:* Create Pub/Sub topic (and subscription) or Cloud Tasks queue. Event Receiver publishes messages with meeting/conference identifiers. Worker (Fetcher) subscribes or pulls tasks. Configure retry policy and dead-letter handling for failed jobs.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Topic/queue exists and is used by Event Receiver to enqueue jobs.  
- [ ] Fetcher can pull and process messages with conference/transcript IDs.  
- [ ] Retry policy is defined (e.g. max retries, backoff).  
- [ ] Failed messages after max retries are routed to dead-letter or alerting path.  

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD Section 1.4 Orchestrator/Queue; Google Cloud Pub/Sub and/or Cloud Tasks.

---

### POAGENT-003
**TIPO:** Tarea Técnica
**TÍTULO:** Implement Fetcher: call Meet API and retrieve transcript entries  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 8 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #meet-api #transcript  

**DESCRIPCIÓN:**  
*Proposito:* Obtain full transcript content before it expires in the Meet API.  
*Detalle:* Worker triggered by queue. Call Meet REST API: `conferenceRecords/{id}` and `conferenceRecords/{id}/transcripts`, then for each transcript call `transcripts/entries.list` (or equivalent) to retrieve all segments. Handle pagination. Return or pass structured data (speaker, start/end, text) for raw persistence and downstream agent.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Fetcher resolves conference record and transcripts from Meet API using IDs from event.  
- [ ] All transcript entries are retrieved (paginated if needed).  
- [ ] Empty or missing transcript is detected and reported (e.g. status "no transcript").  
- [ ] Errors (e.g. 404, expiry) are handled and logged; job status recorded for audit.  
- [ ] Output format is suitable for raw persistence (e.g. JSON with entries array).

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD Section 1.4 Fetcher; Google Meet REST API; transcript entries may expire (e.g. 30 days) — fetch as soon as event is received.

---

### POAGENT-004
**TIPO:** Tarea Técnica
**TÍTULO:** Persist raw transcript to GCS and/or Drive (canonical path)  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #gcs #drive #persistence  

**DESCRIPCIÓN:**  
*Proposito:* Prevent data loss when Meet API transcript entries expire.  
*Detalle:* After Fetcher obtains transcript data, write `raw_transcript.json` to Google Cloud Storage and/or Google Drive. Use path pattern: `/Projects/{project-slug}/meetings/{YYYYMMDD_HHMM}/`. Ensure write completes before triggering Agent. Support configurable project-slug and folder mapping.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] `raw_transcript.json` is written to the canonical path for the meeting.  
- [ ] Path includes project-slug and meeting date/time (YYYYMMDD_HHMM).  
- [ ] Write is performed immediately after fetch (before heavy agent processing).  
- [ ] Success/failure is recorded; on failure, no Agent run is triggered and retry can be attempted.  
- [ ] Partial transcript data is persisted if full fetch fails (log warning).

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F2, F8, Flow 2; GCS/Drive APIs; path convention Section 1.5.

---

### POAGENT-005
**TIPO:** Tarea Técnica
**TÍTULO:** Design and implement Audit DB schema and write events  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #database #audit  

**DESCRIPCIÓN:**  
*Proposito:* Enable traceability, status tracking, and compliance (retention, deletion).  
*Detalle:* Postgres or Firestore. Store: meeting id, project id, conference record id, status (event_received, raw_persisted, agent_done, artifacts_created, failed), timestamps, HU count, agent version. Write at key steps: event received, raw persisted, agent done, artifacts created. Support query by meeting id and status.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Schema supports meeting id, project id, status, timestamps, HU count, agent version.  
- [ ] Writes occur at event receipt, raw persistence, agent completion, and artifact creation.  
- [ ] Status allows distinguishing "no transcript" and failure reasons.  
- [ ] Queries by meeting id and status are supported for operations and deletion flows.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F9, Section 1.4 Audit DB; Flow 3 deletion requests.

---

### POAGENT-006
**TIPO:** Historia de Usuario  
**TÍTULO:** Process meeting transcript automatically after meeting ends  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 2 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #user-story #po  

**DESCRIPCIÓN:**  
*Proposito:* Deliver the core value: from "meeting ended" to artifacts without manual extraction.  
*Detalle:* End-to-end flow from Workspace Event to raw persistence and (in later stories) agent and artifacts. This story focuses on acceptance that the pipeline is triggered and raw transcript is secured.

**USER STORY:**  
"Como Product Owner, quiero que el sistema procese automaticamente la transcripcion despues de que termine la reunion, para obtener requisitos e historias de usuario sin extraccion manual."

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] When a Meet with transcription ends, a Workspace Event triggers the pipeline.  
- [ ] Raw transcript is persisted under the canonical path before API expiry.  
- [ ] Processing status is recorded in Audit DB.  
- [ ] Organizer receives links to artifacts within agreed SLA (covered by notification story).

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD US1; depends on POAGENT-001 to POAGENT-005.

**Acceptance (POAGENT-006):**  
Procedure and checklist: [acceptance-poagent-006.md](acceptance-poagent-006.md). Sign-off: (1) Pipeline triggered by Workspace Event (transcript ended/file generated). (2) Raw transcript persisted at canonical path `Projects/{project_slug}/meetings/{YYYYMMDD_HHMM}/raw_transcript.json`. (3) Status recorded in Audit DB (`event_received`, then `raw_persisted` or `no_transcript`/`failed`/`transcript_expired`). (4) Organizer links: N/A (notification story).

---

## EPIC 2 — Agent pipeline and artifact generation (Phase 2)

### POAGENT-007
**TIPO:** Tarea Técnica
**TÍTULO:** Implement transcript normalizer (speaker, timestamps, cleaned text)  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 3 Puntos  
**ASIGNACIÓN SUGERIDA:** AI Engineer  
**ETIQUETAS:** #mvp #agent #transcript  

**DESCRIPCIÓN:**  
*Proposito:* Provide a consistent input format for the agent pipeline.  
*Detalle:* Read `raw_transcript.json` and normalize: speaker identifiers, start/end timestamps, cleaned text (trim, basic normalisation). Output a normalized structure consumed by Context Builder and downstream steps.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Input: raw transcript from Fetcher/persistence.  
- [ ] Output: normalized segments with speaker, start/end, text.  
- [ ] Timestamps are preserved and usable for traceability.  
- [ ] Edge cases: empty segments, missing speaker, or malformed entries are handled without breaking the pipeline.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F3; feeds into ADK pipeline.

---

### POAGENT-008
**TIPO:** Tarea Técnica
**TÍTULO:** Implement ADK Preprocessor and Context Builder  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** AI Engineer  
**ETIQUETAS:** #mvp #agent #adk #context  

**DESCRIPCIÓN:**  
*Proposito:* Prepare context for requirement and story extraction.  
*Detalle:* Preprocessor: normalize and chunk transcript for LLM consumption. Context Builder: derive participants, domain hints, meeting goals from transcript and optional metadata. Output context object for Extractor and Synthesizer.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Preprocessor produces chunks/sections suitable for NER and intent extraction.  
- [ ] Context Builder extracts participants and high-level goals.  
- [ ] Context is passed to Entity/Intent Extractor.  
- [ ] Runs within ADK runtime and is configurable (e.g. prompt set).

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F4, Section 1.4 Agent layer; Google ADK.

---

### POAGENT-009
**TIPO:** Tarea Técnica
**TÍTULO:** Implement Entity/Intent Extractor and Requirement Synthesizer  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 8 Puntos  
**ASIGNACIÓN SUGERIDA:** AI Engineer  
**ETIQUETAS:** #mvp #agent #requirements #nlp  

**DESCRIPCIÓN:**  
*Proposito:* Extract actors, functional/non-functional requirements, and decisions from transcript.  
*Detalle:* Extractor: NER and intent detection (requirements, decisions, risks). Synthesizer: consolidate into structured requirements (ID, description, type, source timestamps). Output feeds Story Generator.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Actors and key entities are identified from transcript.  
- [ ] Functional and non-functional requirements are extracted and structured.  
- [ ] Requirements are linked to source timestamps/speakers where possible.  
- [ ] Output schema is stable and consumed by Story Generator.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F4, Section 1.2 pipeline description.

---

### POAGENT-010
**TIPO:** Tarea Técnica
**TÍTULO:** Implement Story Generator and Validator (HUs with acceptance criteria)  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 8 Puntos  
**ASIGNACIÓN SUGERIDA:** AI Engineer  
**ETIQUETAS:** #mvp #agent #user-stories #validation  

**DESCRIPCIÓN:**  
*Proposito:* Generate user stories in standard format with testable acceptance criteria.  
*Detalle:* Story Generator: produce HUs with ID, Title, As a / I want / So that, Acceptance Criteria (Given-When-Then or bullets), Notes with timestamps. Validator: check presence of actor, value, testable criteria; apply quality rules. Low-quality HUs are flagged but do not block artifact generation.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Each HU has ID, Title, As a / I want / So that, and acceptance criteria.  
- [ ] Acceptance criteria are testable (Given-When-Then or clear bullets).  
- [ ] Validator runs and reports pass/fail or quality score per HU.  
- [ ] Pipeline continues even if some HUs fail validation; Writer can add "Review" section or flags.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F5, F4; Section 1.10 artifact quality KPI (e.g. 90% pass Validator).

---

### POAGENT-011
**TIPO:** Tarea Técnica
**TÍTULO:** Implement Writer (Markdown structure and Doc request model)  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** AI Engineer  
**ETIQUETAS:** #mvp #agent #markdown #docs  

**DESCRIPCIÓN:**  
*Proposito:* Produce the final structure for Markdown and Google Doc.  
*Detalle:* Writer consumes Synthesizer and Story Generator output. Builds: H1 = project/meeting; H2 = Requirements, User Stories; tables for metadata; numbered HUs with anchors. Outputs both Markdown-ready content and a model for Docs API (headings, TOC, numbered list). Tone: neutral, professional; only state explicit or strongly inferable content.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Markdown structure follows PRD guidelines (H1, H2, tables, numbered HUs).  
- [ ] Doc request model is suitable for Docs API batchUpdate (headings, TOC, lists).  
- [ ] Timestamp linkage is preserved where applicable.  
- [ ] No hallucination; only explicit or strongly inferable statements.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F6, F7; Section 1.7 design guidelines.

---

### POAGENT-012
**TIPO:** Tarea Técnica
**TÍTULO:** Generate requirements.md and upload to Google Drive  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #drive #markdown  

**DESCRIPCIÓN:**  
*Proposito:* Persist the main Markdown artifact in Drive for sharing and traceability.  
*Detalle:* Artifact Generator builds `requirements.md` from Writer output. Upload to Google Drive via `files.create` and multipart/resumable upload. Use path: `/Projects/{project-slug}/meetings/{YYYYMMDD_HHMM}/requirements.md`. Set file metadata (e.g. meeting id, agent version) for audit and search.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] `requirements.md` is generated with H1/H2, tables, and numbered HUs.  
- [ ] File is uploaded to Drive in the canonical meeting folder.  
- [ ] Upload uses Drive API (multipart or resumable) and handles large files.  
- [ ] File properties or metadata include meeting id and agent version.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F6, F8; Google Drive API.

---

### POAGENT-013
**TIPO:** Tarea Técnica
**TÍTULO:** Create Google Doc from Writer output and save in Drive  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #docs-api #drive  

**DESCRIPCIÓN:**  
*Proposito:* Provide an editable document for stakeholders.  
*Detalle:* Use Google Docs API: `documents.create` and `documents.batchUpdate` to create a Doc with headings, optional TOC, and numbered user stories. Save in the same Drive folder as the meeting. Apply styling per PRD (headings, lists, consistent HU template).

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Google Doc is created with correct title and structure.  
- [ ] Headings, TOC (if applicable), and numbered HUs are applied via batchUpdate.  
- [ ] Doc is stored in `/Projects/{project-slug}/meetings/{YYYYMMDD_HHMM}/`.  
- [ ] Document is readable and suitable for copy-paste into backlog tools.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F7; Google Docs API, Drive API for move/place.

---

### POAGENT-014
**TIPO:** Historia de Usuario  
**TÍTULO:** Requirements and user stories in standard format for backlog refinement  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 2 Puntos  
**ASIGNACIÓN SUGERIDA:** AI Engineer  
**ETIQUETAS:** #mvp #user-story #po #format  

**DESCRIPCIÓN:**  
*Proposito:* Ensure output is directly usable by teams in refinement.  
*Detalle:* All user stories follow As a / I want / So that and have testable acceptance criteria (Given-When-Then or bullets). Output template is consistent across meetings and projects.

**USER STORY:**  
"Como Product Owner, quiero que los requisitos e historias de usuario esten en un formato estandar (As a / I want / So that, Given-When-Then), para que el equipo pueda usarlos directamente en el refinamiento del backlog."

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Every HU includes role (As a), action (I want), and benefit (So that).  
- [ ] Acceptance criteria are testable and in Given-When-Then or equivalent bullets.  
- [ ] Output follows the same template in Markdown and Google Doc.  
- [ ] Validator quality target: at least 90% of HUs pass validation rules (per KPI).

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD US2; Story Generator and Validator (POAGENT-010).

---

## EPIC 3 — Notification, audit, and compliance (Phase 3)

### POAGENT-015
**TIPO:** Tarea Técnica
**TÍTULO:** Implement Notifier: email with links to requirements.md and Google Doc  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #notification #email  

**DESCRIPCIÓN:**  
*Proposito:* Inform the meeting organizer when artifacts are ready.  
*Detalle:* After artifacts are created, send email to the meeting organizer. Include: clear subject, short summary, direct links to `requirements.md` and the Google Doc. Resolve organizer email from event or Meet/Calendar metadata. Use minimal PII in subject/body; links should be shareable (Drive permissions considered).

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Email is sent to the meeting organizer after artifacts are created.  
- [ ] Subject and body include a short summary and direct links to .md and Doc.  
- [ ] Links are valid and point to the canonical meeting folder.  
- [ ] If organizer cannot be resolved, fallback (e.g. admin or skip) is defined and logged.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F10, Flow 1 step 6; email service (SendGrid, Workspace, etc.).

---

### POAGENT-016
**TIPO:** Historia de Usuario  
**TÍTULO:** Receive notification with links to generated artifacts  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 2 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #user-story #organizer  

**DESCRIPCIÓN:**  
*Proposito:* Allow organizer to share artifacts quickly with stakeholders.  
*Detalle:* Notification must be clear and actionable; P95 latency from event to notification under 15 minutes (per KPI).

**USER STORY:**  
"Como organizador de la reunion, quiero recibir una notificacion con enlaces a los artefactos generados, para poder compartirlos rapidamente con los interesados."

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Organizer receives email with links to `requirements.md` and Google Doc.  
- [ ] P95 latency from event received to notification sent is under 15 minutes.  
- [ ] Links open the correct Drive/Doc resources (permissions configured).

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD US3; POAGENT-015; KPI Section 1.10.

---

### POAGENT-017
**TIPO:** Tarea Técnica
**TÍTULO:** Complete audit metadata at each pipeline stage  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 3 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #backend #audit  

**DESCRIPCIÓN:**  
*Proposito:* Full traceability and metrics (success rate, latency).  
*Detalle:* Ensure Audit DB is updated at: event received, raw persisted, agent done (with HU count, agent version), artifacts created (file ids if needed). Drive file properties updated with meeting id and agent version. Enables KPIs: pipeline success rate, event-to-artifact latency, zero data loss.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] All stages write relevant metadata to Audit DB.  
- [ ] Drive file properties (or equivalent) store meeting id and agent version.  
- [ ] Success rate and latency can be computed from audit data.  
- [ ] "No transcript" and failure reasons are recorded.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F9, Section 1.10 KPIs.

---

### POAGENT-018
**TIPO:** Tarea Técnica
**TÍTULO:** Configure Service Account and minimal OAuth scopes  
**PRIORIDAD:** Critica (MVP)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #security #oauth #service-account  

**DESCRIPCIÓN:**  
*Proposito:* Run pipeline at scale without per-user OAuth.  
*Detalle:* Use a Service Account with domain-wide delegation. Request only scopes needed: Meet read, Drive, Docs, Cloud (Pub/Sub, GCS, etc.). Store credentials in Secret Manager. Document scope justification and admin setup steps. No in-app user consent for the automated flow.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Pipeline runs with Service Account and domain-wide delegation.  
- [ ] Scopes are minimal and documented.  
- [ ] Secrets (credentials) are in Secret Manager; no hardcoded keys.  
- [ ] Runbook or doc describes admin configuration steps.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F11, US5; Flow 3 Auth.

---

### POAGENT-019
**TIPO:** Historia de Usuario  
**TÍTULO:** System runs with Service Account and minimal scopes (no per-user OAuth)  
**PRIORIDAD:** Alta  
**ESTIMACIÓN:** 2 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #user-story #admin #security  

**DESCRIPCIÓN:**  
*Proposito:* Satisfy admin and security requirements for enterprise deployment.  
*Detalle:* No manual user consent per run; least-privilege scopes; scalable for "all company Meets" automation.

**USER STORY:**  
"Como administrador, quiero que el sistema use una Service Account con scopes minimos y sin OAuth por usuario, para poder ejecutarlo a escala sin interaccion del usuario."

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] OAuth 2.0 domain-wide delegation is used.  
- [ ] Only required scopes are requested (Meet read, Drive, Docs, Cloud).  
- [ ] No per-user consent is required for pipeline execution.  
- [ ] Documented for Workspace/IT admin.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD US5; POAGENT-018.

---

### POAGENT-020
**TIPO:** Tarea Técnica
**TÍTULO:** Implement retention policy and deletion support for compliance  
**PRIORIDAD:** Alta  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #compliance #retention #deletion  

**DESCRIPCIÓN:**  
*Proposito:* Support retention and right-to-erasure requirements.  
*Detalle:* Configure retention (e.g. 90 days, 1 year) for raw transcripts and generated artifacts (GCS/Drive lifecycle or job). Deletion process: given meeting id or user identifier, find all related artifacts in Audit DB and Drive metadata, delete or anonymise files and raw transcript, update Audit DB. Document process for compliance/Legal.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Retention policy is configurable and applied (lifecycle or scheduled job).  
- [ ] Deletion process identifies all artifacts for a meeting (or user) and removes them.  
- [ ] Audit DB is updated after deletion (e.g. status or tombstone).  
- [ ] Process is documented for compliance and operations.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD F11, Flow 3; GDPR-friendly design Section 1.8.

---

### POAGENT-021
**TIPO:** Historia de Usuario  
**TÍTULO:** Raw transcripts and metadata stored and deletable per policy  
**PRIORIDAD:** Alta  
**ESTIMACIÓN:** 2 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #mvp #user-story #compliance  

**DESCRIPCIÓN:**  
*Proposito:* Meet retention and right-to-erasure requirements.  
*Detalle:* Compliance officer must be able to rely on controlled storage and documented deletion.

**USER STORY:**  
"Como responsable de cumplimiento, quiero que las transcripciones en bruto y los metadatos de procesamiento se almacenen y puedan eliminarse segun la politica, para cumplir con la retencion y el derecho al borrado."

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Raw transcripts are stored in a controlled bucket/folder.  
- [ ] Retention policy is documented and enforced.  
- [ ] Deletion process is documented and supported (by meeting or user).  
- [ ] No critical compliance open issues for the scope.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD US4; POAGENT-020.

---

### POAGENT-022
**TIPO:** Tarea Técnica
**TÍTULO:** Document consent and transparency (participant notification)  
**PRIORIDAD:** Media  
**ESTIMACIÓN:** 2 Puntos  
**ASIGNACIÓN SUGERIDA:** Design / Backend  
**ETIQUETAS:** #compliance #consent #documentation  

**DESCRIPCIÓN:**  
*Proposito:* Align with organizational consent and transparency expectations.  
*Detalle:* Product does not collect consent in-app; rely on organizational process. Document that organizers should inform participants that the meeting may be transcribed and that transcripts will be processed and stored for generating requirements and user stories. Include in runbook or onboarding.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Documentation states that organizers must inform participants about transcription and processing.  
- [ ] No in-app consent flow is required; organizational process is documented.  
- [ ] Referenced in compliance/runbook documentation.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD Flow 3 consent and transparency; Section 1.8 Legal/norms.

---

## EPIC 4 — Nice-to-have (V2)

### POAGENT-023
**TIPO:** Tarea Técnica
**TÍTULO:** Calendar-based project mapping (event/organizer to project slug and folder)  
**PRIORIDAD:** Baja (V2)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #v2 #calendar #project-mapping  

**DESCRIPCIÓN:**  
*Proposito:* Automatically derive project and target folder from Calendar event or organizer.  
*Detalle:* Optional integration with Google Calendar API. Map event or organizer to project slug and target Drive folder. Fallback to config (e.g. default project) if mapping is not found.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Calendar API is used to resolve meeting event and/or organizer.  
- [ ] Project slug and target folder are derived from calendar metadata when possible.  
- [ ] Configurable fallback when mapping is unavailable.  
- [ ] Document configuration and mapping rules.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD N1; Google Calendar API optional Section 1.8.

---

### POAGENT-024
**TIPO:** Historia de Usuario  
**TÍTULO:** Optional Slack or Chat notification with artifact links  
**PRIORIDAD:** Baja (V2)  
**ESTIMACIÓN:** 5 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #v2 #slack #notification  

**DESCRIPCIÓN:**  
*Proposito:* Allow teams to receive links in Slack or similar in addition to email.  
*Detalle:* Optional integration: post message to a channel or user with links to requirements.md and Google Doc. Configurable (e.g. webhook URL, channel).

**USER STORY:**  
"Como organizador, quiero poder recibir tambien un mensaje en Slack (o chat) con los enlaces a los artefactos, para compartirlos en el canal del equipo."

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Optional Slack (or similar) notification can be enabled via configuration.  
- [ ] Message includes summary and links to .md and Doc.  
- [ ] Does not replace email; additive to existing notifier.  
- [ ] Configuration is documented.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD N2.

---

### POAGENT-025
**TIPO:** Tarea Técnica
**TÍTULO:** Jira or Asana backlog sync (create issues from generated HUs)  
**PRIORIDAD:** Baja (V2)  
**ESTIMACIÓN:** 13 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #v2 #jira #asana #integration  

**DESCRIPCIÓN:**  
*Proposito:* Push generated user stories into Jira or Asana for backlog management.  
*Detalle:* Optional integration. For each generated HU, create an issue (or backlog item) with title, description, acceptance criteria. Map to project/board. Support dry-run and mapping configuration (e.g. project key, issue type).

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Configurable integration with Jira or Asana (or both as options).  
- [ ] HUs are created as issues with title, description, and acceptance criteria.  
- [ ] Project/board mapping is configurable.  
- [ ] Dry-run or preview mode available; errors are reported.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD N3; Partners (future) Section 1.3.

---

### POAGENT-026
**TIPO:** Tarea Técnica
**TÍTULO:** Search and indexing over requirements and user stories  
**PRIORIDAD:** Baja (V2)  
**ESTIMACIÓN:** 8 Puntos  
**ASIGNACIÓN SUGERIDA:** Backend  
**ETIQUETAS:** #v2 #search #indexing  

**DESCRIPCIÓN:**  
*Proposito:* Enable search across meetings and projects.  
*Detalle:* Index requirements and HUs (Drive metadata and/or external search index). Expose search (API or simple UI) by keyword, project, date range. Long-term goal per PRD.

**CRITERIOS DE ACEPTACIÓN:**  
- [ ] Requirements and HUs are indexed (Drive metadata or external index).  
- [ ] Search by keyword, project, and/or date range is supported.  
- [ ] Results include links to source artifacts.  
- [ ] Performance and scope documented.

**NOTAS TECNICAS / DEPENDENCIAS:**  
PRD N4; long-term goal Section 1.2.

---

## Summary

| Epic | Tickets | Focus |
|------|---------|--------|
| Epic 1 — Event ingestion | POAGENT-001 to POAGENT-006 | Webhook, queue, Fetcher, raw persistence, Audit DB, first US |
| Epic 2 — Agent and artifacts | POAGENT-007 to POAGENT-014 | Normalizer, ADK pipeline, Markdown/Doc generation, format US |
| Epic 3 — Notify and compliance | POAGENT-015 to POAGENT-022 | Notifier, audit completion, Service Account, retention/deletion, consent doc |
| Epic 4 — V2 | POAGENT-023 to POAGENT-026 | Calendar mapping, Slack, Jira/Asana, search |

**Total suggested stories/tasks:** 26.  
**Suggested import order:** By Epic and then by dependency (technical base first, then user-facing stories).  
**Story point total (MVP, Epic 1–3):** 109 (excluding V2).
