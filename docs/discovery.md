# Discovery: Agente Senior Product Owner

## 1. Arquitectura conceptual

**Objetivo:** Producir un Agente "Senior Product Owner" que, tras cada reunión en Google Meet:

- Detecte la disponibilidad de artefactos (transcripción / recording).
- Capture y normalice la transcripción (speaker + timestamps).
- Ejecute un pipeline LLM/NLP que extraiga:
  - Actores y stakeholders.
  - Requisitos funcionales y no funcionales.
  - Historias de usuario con criterios de aceptación.
- Persista automáticamente los artefactos en Google Drive (MD + metadatos) y en Google Docs (documento editable).
- Notifique a los interesados y registre auditoría/metadata.

**Clave conceptual:** Separar responsabilidades en "ingest", "analysis/agent", "artifact generation", "persistence", "audit & notifications".

---

## 2. Arquitectura técnica

### Componentes y responsabilidades

| Componente | Responsabilidad |
|------------|------------------|
| **Event Receiver (ingest)** | Webhook público (Cloud Run / Cloud Functions) que recibe notificaciones de disponibilidad de artefactos via la API de eventos de Workspace. |
| **Orquestador/Queue** | Pub/Sub + Cloud Tasks para fiabilidad y reintentos. |
| **Fetcher** | Microservicio que consulta `conferenceRecords/{id}/transcripts` y `transcripts/entries` mediante la API de Meet; descarga o consulta el `export_uri` si hay recording/Docs transcript. |
| **Raw persistence** | Copia inmediata del transcript (GCS y/o Drive) para cumplir ventanas de retención y auditoría. *Importante: las entradas de transcripción expiran; persistir inmediatamente.* |
| **Agent layer (ADK runtime)** | Componente que ejecuta los agentes (prompt manager, context builder, validator, generator). |
| **Artifact Generator** | Genera Markdown estructurado y requests para crear/llenar Google Docs. |
| **Notifier & UI hooks** | Envía enlaces y resumen por correo/chat (opcional integración con Slack / Gmail). |
| **Audit DB** | Postgres/Firestore para metadatos, estado y trazabilidad. |

---

## 3. Integraciones con APIs de Google

| API / Servicio | Uso |
|----------------|-----|
| **Google Meet** | Lectura de `conferenceRecords`, transcripts, recordings y transcript entries para extraer el texto y metadatos. |
| **Google Workspace Events** | Suscripciones para notificaciones push cuando artefactos estén listos (recomendado frente a polling). |
| **Google Drive** | Almacenamiento de `.md`, copias raw y organización por carpetas de proyecto (Drive API: `files.create` / multipart/resumable upload). |
| **Google Docs** | Creación y edición via Docs API para generar documentos editables con estilos y tabla de contenidos. |
| **Google Calendar API** | (Opcional) Mapear evento ↔ organizer ↔ carpeta destino. |
| **Google Cloud** | Pub/Sub, Cloud Run, Cloud Functions, Cloud Storage para orquestación, escalado y persistencia. |

---

## 4. Diseño del agente (Google Agent Development Kit)

**Rol:** "Senior Product Owner Agent" — modular y con capacidades iterativas.

### 4.1 Módulos internos del agente

#### Preprocessor / Normalizer

- **Input:** Transcript entries (`speakerId`, `start`/`end` timestamp, `text`, `export_uri`).
- **Output:** Normalized segments (speaker name if available, cleaned text, utterance id, timestamp).

#### Context Builder

- Extrae: participantes, rol implícito (ej. "PO", "dev"), dominio del proyecto (si aparece), objetivos de negocio mencionados.

#### Entity & Intent Extractor

- NER + classification: identifica requerimientos, decisiones, acciones, dependencias, riesgos.

#### Requirement Synthesizer

- Genera: requisito funcional/no-funcional + prioridad estimada + dependencia.

#### Story Generator

Salida en plantilla estándar:

```text
ID: HU-xxx
Title:
As a:
I want:
So that:
Acceptance Criteria: (Given-When-Then)
Notes: (source timestamps, speakers)
```

- Añade metadata (confidence score, source ranges).

#### Validator / QA

- Reglas: actor present, value present, testable criteria, not technical task-only. Marca HUs problemáticas.

#### Writer

- Convierte a Markdown + builds document requests para Docs API.

### 4.2 Prompts / Few-shot

- Plantillas con ejemplos: (a) transcript → extracted requirement (b) transcript → HU with acceptance criteria.
- Enforce: "do not hallucinate; only assert what is explicit or strongly inferable; map speaker references to canonical stakeholder names."

---

## 5. Persistencia en Google Drive (Markdown + Google Docs)

### Design choices

**Where:** `/Projects/{project-slug}/meetings/{YYYYMMDD_HHMM}/{artifact.md, artifact.docx}` — mantener patrón predecible.

**What:**

- `raw_transcript.json` — full transcript entries (for traceability).
- `requirements.md` — human- and AI-friendly Markdown (H1/H2 headings, tables, linkage to timestamps).
- `requirements.docx` (Google Doc) — created + styled via Docs API (headings, TOC, numbered HUs).

**How:**

- Create file metadata with `files.create` (Drive API) and upload content via multipart or resumable upload for large artifacts.
- Create Google Doc via Docs API (`documents.create`) and patch the document (`batchUpdate`) to insert structured content (headings, lists).

### Indexing & Search

- Use Drive metadata (properties) to store: project id, meeting id, HU count, agent version.

### Retention

- Persist raw transcript to GCS and/or Drive before 30-day expiry of API transcript entries.

---

## 6. Orquestación end-to-end (flow)

1. Meeting ends / artifact ready → **Workspace Events** pushes notification to Event Receiver (Cloud Run).
2. Receiver enqueues `conferenceRecordId` → **Pub/Sub** topic.
3. **Fetcher** worker pulls, calls Meet API `conferenceRecords/{id}/transcripts` and `.../entries`, persists `raw_transcript.json` to GCS/Drive.
4. **Agent (ADK runtime)** consumes raw transcript: Preprocess → Build context → Generate requirements & HUs → Validate.
5. **Artifact Generator:**
   - Builds `requirements.md` (full content + per-HU anchors).
   - Calls Drive API to create metadata + upload `.md`.
   - Calls Docs API to create a Google Doc and `batchUpdate` to insert formatted content.
6. **Notifier** posts links to organizer (email / chat) and updates audit DB.
7. *Optional:* Create Jira/Asana issues or fill a backlog (via integrations).

---

## 7. Seguridad, permisos y gobernanza

### Auth model

- **Primary:** OAuth 2.0 with domain-wide delegation (Service Account impersonation) — recomendado para automatización en Workspace administrado. Esto evita que cada usuario haga OAuth manualmente. (Admin must authorize service account scopes).

### Required scopes (minimizar)

- Meet read scopes (`meetings.*`) — para leer conferenceRecords & transcripts.
- Drive scopes: `drive.file` / `drive.readonly` (según necesidad).
- Docs scopes: `documents` (para crear/editar).
- Cloud Pub/Sub/Storage scopes (GCP infra).

### Privacy & Compliance

- Inform participants in the meeting (consent) that transcripts will be processed/stored.
- Enforce retention policies: copy raw transcript to controlled storage and support deletion requests. *Note: API transcript entries may be deleted after ~30 days — persist earlier if retention required.*

### Operational security

- Least privilege (scopes), signed deploy artifacts, secure key storage (Secret Manager), audit logs (Cloud Audit Logs), anomaly detection for exfiltration.

---

## 8. Diagrama de arquitectura (Mermaid)

```mermaid
flowchart LR
  subgraph GCP
    EV[Workspace Events API] --> WR[Webhook Cloud Run]
    WR --> PUB[Pub/Sub Topic]
    PUB --> FETCH[Fetcher Worker]
    FETCH --> RAW[GCS / Drive raw_transcript.json]
    FETCH --> AGENT[ADK Agent Runtime]
    AGENT --> MD[Markdown Generator]
    AGENT --> DOC[Google Docs Builder]
    MD --> DRIVE[Google Drive requirements.md]
    DOC --> DOCAPI[Google Docs API -> Google Drive]
    AGENT --> AUDIT[Audit DB]
    WR --> NOTIF[Notifier Email/Chat]
  end

  subgraph GoogleWorkspace
    GM[Google Meet API] --> EV
    GM --> FETCH
  end

  style GCP fill:#f8f9fa,stroke:#333,stroke-width:1px
  style GoogleWorkspace fill:#ffffff,stroke:#333,stroke-width:1px
```

---

## 9. Operación automática durante la videoconferencia (real-time)

### ¿Puede el agente funcionar mientras la reunión está en curso?

Sí, es posible, pero con dos modelos distintos según la API que se use.

| Enfoque | API | Cuándo actúa | Automatización |
|--------|-----|--------------|----------------|
| **A) Post-reunión (actual)** | Meet REST API + Workspace Events | Tras finalizar la reunión; evento de transcript/recording listo | Totalmente automático una vez configurado (sin intervención durante la llamada). |
| **B) Durante la reunión (bot en la llamada)** | **Meet Media API** | Mientras la reunión está activa; el agente “entra” como participante | Automático durante la llamada; requiere consentimiento del host/org para que el bot se una. |
| **C) Durante la reunión (sin bot)** | Meet REST API (transcripts) | Mientras la transcripción está activa (estado `STARTED`) | Parcial: alguien debe activar transcripción en Meet; luego se puede hacer polling de `transcripts/entries` si la API expone entradas incrementales (verificar en documentación actual). |

### Opción B: Meet Media API (recomendada para “durante la reunión”)

- **Qué hace:** Da acceso en **tiempo real** a audio (y opcionalmente video) de la reunión. Un cliente (tu infraestructura) se une a la conferencia como participante y recibe streams de medios.
- **Casos de uso oficiales:** “Document action items”, “real-time insights about the current meeting”, “Feed audio directly into Gemini and create your own meeting AI chatbot”, “Generate captions in various languages”, “Feed audio into your own transcription service”.
- **Implicaciones para el agente PO:**
  - El “agente” ya no es solo un pipeline batch post-evento: hay un **componente en vivo** que se conecta a Meet (Meet Media API client), recibe audio, y lo alimenta a:
    - Un servicio de transcripción (p. ej. Cloud Speech-to-Text o similar), y/o
    - Directamente a un modelo (p. ej. Gemini) para análisis incremental.
  - El pipeline ADK (Context Builder, Entity Extractor, Requirement Synthesizer, Story Generator, Validator) puede ejecutarse de forma **incremental** sobre segmentos de transcripción (por ventanas de tiempo o por “chunks”) y/o al final de la reunión sobre el transcript completo.
- **Requisitos y limitaciones:**
  - **Consentimiento:** El host (o alguien de la misma organización que el organizador) debe aceptar que la aplicación se una a la reunión. Cualquier participante puede detener la conexión.
  - **Configuración:** La reunión debe estar configurada en Calendar para permitir la app; reuniones con cifrado o watermark no son compatibles con Meet Media API.
  - **Arquitectura:** El cliente Media API suele ser un proceso de larga duración (WebRTC/data channels) que corre en un entorno que pueda mantener la conexión (no trivial en serverless puro; considerar VM, Cloud Run con conexión persistente, o servicio dedicado).

### Opción C: Polling de transcript entries (REST) durante la reunión

- Si la Meet REST API permite listar `conferenceRecords.transcripts.entries` mientras el transcript está en estado `STARTED`, se podría hacer polling periódico, acumular entradas nuevas y ejecutar el agente ADK sobre incrementos.
- **Limitación:** No está totalmente documentado que las entradas se expongan de forma incremental en tiempo real; la documentación enfatiza el flujo “transcript ended / file generated”. Conviene validar con la API actual.
- **Ventaja:** No requiere que un “bot” entre a la llamada; solo requiere que alguien haya activado la transcripción en Meet.

### Conclusión para arquitectura agentic (ADK)

- **Sí es posible** que el agente funcione de forma automática **durante** la videoconferencia usando **Meet Media API** (opción B): el sistema se une a la reunión, obtiene audio en tiempo real, y puede transcribir + ejecutar el pipeline del agente (ADK) de forma continua o por ventanas.
- El diseño del agente (módulos Preprocessor, Context Builder, Extractor, Synthesizer, Story Generator, Validator, Writer) es **compatible** con entrada incremental: se puede alimentar con segmentos de transcript y mantener estado de contexto o ejecutar en batch sobre ventanas.
- Para **total automatización sin bot en la llamada**, el flujo actual (evento al finalizar + REST API) es el más sólido; la opción “durante la reunión” con REST (C) depende de si la API expone entries en vivo y debe verificarse.

---

## 10. Riesgos operacionales (para priorizar)

| Riesgo | Mitigación / nota |
|--------|--------------------|
| **Expiry window** | Transcript entries deleted after a short window — requiere fetch inmediato. |
| **Sensitive scopes** | Verificación de app + security assessment si usas scopes restringidos. |
| **Speaker mapping** | Meet API speaker IDs may differ de facto; valida con Calendar/participants to map names. |
