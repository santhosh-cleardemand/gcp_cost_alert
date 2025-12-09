#!/bin/bash
# GCP Cost Alerter Deployment Script
# This script deploys the Cloud Function and sets up Cloud Scheduler

set -e

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}=== GCP Cost Alerter Deployment ===${NC}\n"

# Check required environment variables
check_env_vars() {
    local missing=()

    if [ -z "$GCP_PROJECT_ID" ]; then
        missing+=("GCP_PROJECT_ID")
    fi
    if [ -z "$BILLING_TABLE" ]; then
        missing+=("BILLING_TABLE")
    fi
    if [ -z "$SLACK_WEBHOOK_URL" ]; then
        missing+=("SLACK_WEBHOOK_URL")
    fi

    if [ ${#missing[@]} -ne 0 ]; then
        echo -e "${RED}Error: Missing required environment variables:${NC}"
        printf '  - %s\n' "${missing[@]}"
        echo ""
        echo "Please set them before running this script:"
        echo "  export GCP_PROJECT_ID='your-gcp-project-id'"
        echo "  export BILLING_TABLE='project.dataset.gcp_billing_export_v1_XXXXXX'"
        echo "  export SLACK_WEBHOOK_URL='https://hooks.slack.com/services/XXX/YYY/ZZZ'"
        exit 1
    fi
}

# Optional configuration with defaults
REGION="${GCP_REGION:-us-central1}"
FUNCTION_NAME="${FUNCTION_NAME:-gcp-cost-alerter}"
SCHEDULER_NAME="${SCHEDULER_NAME:-daily-cost-report}"
SCHEDULE="${SCHEDULE:-0 8 * * *}"  # Default: 8 AM daily
TIMEZONE="${TIMEZONE:-America/New_York}"
SERVICE_ACCOUNT="${SERVICE_ACCOUNT:-}"  # Optional custom service account

echo -e "${YELLOW}Configuration:${NC}"
echo "  Project ID: $GCP_PROJECT_ID"
echo "  Region: $REGION"
echo "  Function Name: $FUNCTION_NAME"
echo "  Scheduler Name: $SCHEDULER_NAME"
echo "  Schedule: $SCHEDULE"
echo "  Timezone: $TIMEZONE"
echo ""

check_env_vars

# Set the active project
echo -e "${YELLOW}Setting active project...${NC}"
gcloud config set project "$GCP_PROJECT_ID"

# Enable required APIs
echo -e "${YELLOW}Enabling required APIs...${NC}"
gcloud services enable cloudfunctions.googleapis.com
gcloud services enable cloudbuild.googleapis.com
gcloud services enable cloudscheduler.googleapis.com
gcloud services enable bigquery.googleapis.com

# Build service account flag if provided
SA_FLAG=""
if [ -n "$SERVICE_ACCOUNT" ]; then
    SA_FLAG="--service-account=$SERVICE_ACCOUNT"
fi

# Deploy Cloud Function (Gen 2)
echo -e "${YELLOW}Deploying Cloud Function...${NC}"
gcloud functions deploy "$FUNCTION_NAME" \
    --gen2 \
    --runtime=python311 \
    --region="$REGION" \
    --source=. \
    --entry-point=daily_cost_report \
    --trigger-http \
    --allow-unauthenticated=false \
    --set-env-vars="BILLING_TABLE=$BILLING_TABLE,SLACK_WEBHOOK_URL=$SLACK_WEBHOOK_URL" \
    --memory=512MB \
    --timeout=300s \
    $SA_FLAG

# Get the function URL
FUNCTION_URL=$(gcloud functions describe "$FUNCTION_NAME" \
    --region="$REGION" \
    --gen2 \
    --format='value(serviceConfig.uri)')

echo -e "${GREEN}Function deployed at: $FUNCTION_URL${NC}"

# Create or update Cloud Scheduler job
echo -e "${YELLOW}Setting up Cloud Scheduler...${NC}"

# Check if scheduler job exists
if gcloud scheduler jobs describe "$SCHEDULER_NAME" --location="$REGION" &>/dev/null; then
    echo "Updating existing scheduler job..."
    gcloud scheduler jobs update http "$SCHEDULER_NAME" \
        --location="$REGION" \
        --schedule="$SCHEDULE" \
        --time-zone="$TIMEZONE" \
        --uri="$FUNCTION_URL" \
        --http-method=POST \
        --oidc-service-account-email="${SERVICE_ACCOUNT:-$GCP_PROJECT_ID@appspot.gserviceaccount.com}" \
        --headers="Content-Type=application/json"
else
    echo "Creating new scheduler job..."
    gcloud scheduler jobs create http "$SCHEDULER_NAME" \
        --location="$REGION" \
        --schedule="$SCHEDULE" \
        --time-zone="$TIMEZONE" \
        --uri="$FUNCTION_URL" \
        --http-method=POST \
        --oidc-service-account-email="${SERVICE_ACCOUNT:-$GCP_PROJECT_ID@appspot.gserviceaccount.com}" \
        --headers="Content-Type=application/json"
fi

echo ""
echo -e "${GREEN}=== Deployment Complete ===${NC}"
echo ""
echo "Cloud Function URL: $FUNCTION_URL"
echo "Scheduler Job: $SCHEDULER_NAME (runs at: $SCHEDULE $TIMEZONE)"
echo ""
echo -e "${YELLOW}To test manually:${NC}"
echo "  gcloud scheduler jobs run $SCHEDULER_NAME --location=$REGION"
echo ""
echo -e "${YELLOW}To view logs:${NC}"
echo "  gcloud functions logs read $FUNCTION_NAME --region=$REGION --gen2"
