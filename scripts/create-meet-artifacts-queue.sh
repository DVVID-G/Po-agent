#!/usr/bin/env bash
#
# Create the Cloud Tasks queue used by the Workspace Events Receiver (POAGENT-002).
# Queue name: meet-artifacts-queue. Retry policy: 5 attempts, exponential backoff.
#
# Usage:
#   ./create-meet-artifacts-queue.sh PROJECT_ID LOCATION [QUEUE_NAME]
# Example:
#   ./create-meet-artifacts-queue.sh my-gcp-project us-central1
#   ./create-meet-artifacts-queue.sh my-gcp-project us-central1 meet-artifacts-queue
#
# Requires: gcloud CLI, Cloud Tasks API enabled.
# See: services/workspace-events-receiver/DEPLOY.md, docs/infra-queue-and-dlq.md

set -e

PROJECT_ID="${1:?Usage: $0 PROJECT_ID LOCATION [QUEUE_NAME]}"
LOCATION="${2:?Usage: $0 PROJECT_ID LOCATION [QUEUE_NAME]}"
QUEUE_NAME="${3:-meet-artifacts-queue}"

echo "Creating Cloud Tasks queue: ${QUEUE_NAME} in ${PROJECT_ID}/${LOCATION}"

gcloud tasks queues create "${QUEUE_NAME}" \
  --project="${PROJECT_ID}" \
  --location="${LOCATION}" \
  --max-attempts=5 \
  --min-backoff=10s \
  --max-backoff=300s \
  --max-retry-duration=3600s \
  --max-doublings=4

echo "Queue created. Set TASKS_PROJECT=${PROJECT_ID} TASKS_LOCATION=${LOCATION} TASKS_QUEUE=${QUEUE_NAME} in the Event Receiver."
