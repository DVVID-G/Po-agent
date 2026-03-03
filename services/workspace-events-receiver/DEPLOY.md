# Deploying Workspace Events Receiver to Cloud Run

This document describes how to build and deploy the `workspace-events-receiver` service to Google Cloud Run, and which IAM permissions are required for Cloud Tasks.

## Prerequisites

- Google Cloud SDK (`gcloud`) installed and authenticated.
- A GCP project with the following APIs enabled:
  - Cloud Run API
  - Cloud Tasks API
  - (Optional) Container Registry or Artifact Registry for the image.

## Environment variables

Set these when deploying (or via Secret Manager / env files):

| Variable | Required | Description |
|----------|----------|-------------|
| `TASKS_PROJECT` | Yes | GCP project ID where the Cloud Tasks queue lives. |
| `TASKS_LOCATION` | Yes | Region of the queue (e.g. `us-central1`). |
| `TASKS_QUEUE` | Yes | Queue name (default: `meet-artifacts-queue`). |
| `TARGET_SERVICE_URL` | Yes | Base URL of the worker that will receive the task (e.g. Fetcher Cloud Run URL). |
| `WEBHOOK_VERIFICATION_SECRET` | No | If set, requests must include this value in `X-Webhook-Secret` or `Authorization: Bearer <secret>`. |
| `LOG_LEVEL` | No | Logging level (default: `INFO`). |

## Create the Cloud Tasks queue

Create the queue in the same project (or the project you will set in `TASKS_PROJECT`). The Event Receiver uses this queue (via `TASKS_PROJECT`, `TASKS_LOCATION`, `TASKS_QUEUE`); use the same queue name, e.g. `meet-artifacts-queue`.

### Retry policy

The queue is configured with an explicit retry policy so that failed tasks are retried with backoff and do not retry indefinitely:

| Parameter | Value | Rationale |
|-----------|--------|-----------|
| `max_attempts` | 5 | Avoid infinite retries; after 5 failures the task is dropped (use dead-letter for inspection). |
| `min_backoff` | 10s | Minimum wait before first retry. |
| `max_backoff` | 300s (5 min) | Cap on backoff between retries. |
| `max_retry_duration` | 3600s (1 h) | Total time limit for retrying a task from first attempt. |
| `max_doublings` | 4 | Number of times the backoff duration doubles (exponential backoff). |

### Create queue with retry policy

```bash
gcloud tasks queues create meet-artifacts-queue \
  --project=YOUR_PROJECT_ID \
  --location=YOUR_REGION \
  --max-attempts=5 \
  --min-backoff=10s \
  --max-backoff=300s \
  --max-retry-duration=3600s \
  --max-doublings=4
```

If the queue already exists and you need to update the retry policy:

```bash
gcloud tasks queues update meet-artifacts-queue \
  --project=YOUR_PROJECT_ID \
  --location=YOUR_REGION \
  --max-attempts=5 \
  --min-backoff=10s \
  --max-backoff=300s \
  --max-retry-duration=3600s \
  --max-doublings=4
```

For a reusable script, see [scripts/create-meet-artifacts-queue.sh](../../scripts/create-meet-artifacts-queue.sh). Dead-letter and alerting are described in [docs/infra-queue-and-dlq.md](../../docs/infra-queue-and-dlq.md).

## Build and deploy with gcloud

From the repository root (or from `services/workspace-events-receiver`):

```bash
# From repo root
cd services/workspace-events-receiver

# Build the container image (use your project and region)
gcloud builds submit --tag gcr.io/YOUR_PROJECT_ID/workspace-events-receiver .

# Deploy to Cloud Run
gcloud run deploy workspace-events-receiver \
  --image gcr.io/YOUR_PROJECT_ID/workspace-events-receiver \
  --platform managed \
  --region YOUR_REGION \
  --allow-unauthenticated \
  --set-env-vars "TASKS_PROJECT=YOUR_PROJECT_ID,TASKS_LOCATION=YOUR_REGION,TASKS_QUEUE=meet-artifacts-queue,TARGET_SERVICE_URL=https://your-fetcher-url.run.app"
```

Use `--no-allow-unauthenticated` if you will put the service behind a load balancer or use IAM for invocation. For a public webhook called by Google (Workspace Events via Pub/Sub push), the push subscription target URL must be publicly reachable; use `WEBHOOK_VERIFICATION_SECRET` to protect the endpoint.

## IAM: Cloud Run service account and Cloud Tasks

The Cloud Run service runs as a service account. That account needs permission to create tasks in the queue.

1. Note the service account used by Cloud Run (e.g. `PROJECT_NUMBER-compute@developer.gserviceaccount.com` or a custom SA you set with `--service-account`).

2. Grant the **Cloud Tasks Enqueuer** role (or at least `cloudtasks.tasks.create`) on the queue:

```bash
# Replace QUEUE_PROJECT, REGION, QUEUE_NAME and SERVICE_ACCOUNT_EMAIL
gcloud tasks queues add-iam-policy-binding meet-artifacts-queue \
  --project=QUEUE_PROJECT \
  --location=REGION \
  --member="serviceAccount:SERVICE_ACCOUNT_EMAIL" \
  --role="roles/cloudtasks.enqueuer"
```

Alternatively, grant at project level if the queue is in the same project:

```bash
gcloud projects add-iam-policy-binding YOUR_PROJECT_ID \
  --member="serviceAccount:SERVICE_ACCOUNT_EMAIL" \
  --role="roles/cloudtasks.enqueuer"
```

## After deployment

- The webhook URL will be: `https://workspace-events-receiver-XXXXX-REGION.run.app/workspace-events/meet-webhook`
- Use this URL when configuring the **Pub/Sub push subscription** that receives events from the Workspace Events API (create a topic, create a Workspace subscription to that topic, then create a push subscription to your Cloud Run URL).
- If you set `WEBHOOK_VERIFICATION_SECRET`, configure the same secret in the Pub/Sub push subscription (e.g. custom header `X-Webhook-Secret`) so that push requests are accepted.

## Build and run with Docker

From the service directory:

```bash
cd services/workspace-events-receiver

# Build the image
docker build -t workspace-events-receiver .

# Run (set env vars or use --env-file)
docker run --rm -p 8080:8080 \
  -e TASKS_PROJECT=your-project \
  -e TASKS_LOCATION=us-central1 \
  -e TASKS_QUEUE=meet-artifacts-queue \
  -e TARGET_SERVICE_URL=https://your-fetcher.run.app \
  workspace-events-receiver
```

Optional: create an env file (do not commit secrets) and run with `--env-file .env`. The container listens on port 8080 by default; override with `-e PORT=9000` and `-p 9000:9000` if needed.

To build from the repository root (build context must include the service files):

```bash
docker build -f services/workspace-events-receiver/Dockerfile -t workspace-events-receiver services/workspace-events-receiver
```

## Local run (without Docker)

```bash
cd services/workspace-events-receiver
pip install -r requirements.txt
export TASKS_PROJECT=your-project TASKS_LOCATION=us-central1 TASKS_QUEUE=meet-artifacts-queue TARGET_SERVICE_URL=https://your-fetcher.run.app
uvicorn app.main:app --reload --port 8080
```

Then send a test POST to `http://localhost:8080/workspace-events/meet-webhook` with a valid JSON body (see docs for payload contract).
