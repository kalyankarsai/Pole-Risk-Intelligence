#!/bin/bash
# Deploy Pole Risk Dashboard to Google Cloud Run
# Usage: ./deploy.sh

set -e

PROJECT_ID="mi-innovators-2026"
REGION="us-central1"
SERVICE_NAME="pole-risk-dashboard"
IMAGE="gcr.io/${PROJECT_ID}/${SERVICE_NAME}"

echo "🏗️  Building container image..."
gcloud builds submit --tag "${IMAGE}" --project "${PROJECT_ID}"

echo "🚀 Deploying to Cloud Run..."
gcloud run deploy "${SERVICE_NAME}" \
    --image "${IMAGE}" \
    --platform managed \
    --region "${REGION}" \
    --allow-unauthenticated \
    --port 8080 \
    --memory 512Mi \
    --project "${PROJECT_ID}"

echo ""
echo "✅ Deployed! Your live URL:"
gcloud run services describe "${SERVICE_NAME}" \
    --region "${REGION}" \
    --project "${PROJECT_ID}" \
    --format "value(status.url)"
