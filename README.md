# GCP Cost Alerter

A serverless solution to send daily GCP cost reports to Slack. Runs on Google Cloud Functions with Cloud Scheduler triggering daily alerts.

## Features

- **Daily Cost by Project**: Breakdown of costs for each GCP project
- **Service-Level Costs**: Top spending services across all projects
- **7-Day Cost Trend**: Visual trend chart showing daily spending patterns
- **Day-over-Day & Week-over-Week Comparison**: Track spending changes
- **Monthly Forecast**: Projected month-end cost based on current spending rate
- **Cost Anomaly Detection**: Alerts when costs spike above normal (configurable threshold)
- **Top Cost Drivers**: Detailed breakdown of project + service combinations

## Prerequisites

### 1. Enable BigQuery Billing Export

The solution uses BigQuery billing export for detailed cost analysis:

1. Go to [GCP Console > Billing > Billing Export](https://console.cloud.google.com/billing/export)
2. Select your billing account
3. Under "BigQuery Export", click "Edit Settings"
4. Choose a project and create a new dataset (e.g., `billing_export`)
5. Enable "Standard usage cost" export
6. Note the table name format: `project.dataset.gcp_billing_export_v1_XXXXXX_XXXXXX_XXXXXX`

> **Note**: BigQuery billing export has a 24-48 hour delay for data to appear.

### 2. Create Slack Incoming Webhook

1. Go to [Slack API Apps](https://api.slack.com/apps)
2. Create a new app or select existing
3. Enable "Incoming Webhooks"
4. Add a new webhook to a channel
5. Copy the webhook URL

### 3. Required IAM Permissions

The service account running the Cloud Function needs:
- `roles/bigquery.dataViewer` - Read billing data
- `roles/bigquery.jobUser` - Run BigQuery queries

## Deployment

### Option 1: Shell Script (Quick Start)

```bash
# Set required environment variables
export GCP_PROJECT_ID="your-project-id"
export BILLING_TABLE="billing-project.billing_export.gcp_billing_export_v1_XXXXXX"
export SLACK_WEBHOOK_URL="https://hooks.slack.com/services/XXX/YYY/ZZZ"

# Optional: customize deployment
export GCP_REGION="us-central1"
export SCHEDULE="0 8 * * *"  # 8 AM daily
export TIMEZONE="America/New_York"

# Deploy
chmod +x deploy.sh
./deploy.sh
```

### Option 2: Terraform

```bash
cd terraform

# Copy and edit the example variables file
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars with your values

# Deploy
terraform init
terraform plan
terraform apply
```

## Configuration

### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `BILLING_TABLE` | Yes | - | BigQuery billing export table path |
| `SLACK_WEBHOOK_URL` | Yes | - | Slack incoming webhook URL |
| `ANOMALY_THRESHOLD_PCT` | No | 50 | Percentage increase to flag as anomaly |
| `ANOMALY_MIN_COST` | No | 10 | Minimum cost ($) to consider for anomaly |
| `TREND_DAYS` | No | 7 | Days to include in cost trend |

### Schedule Configuration

Default schedule is `0 8 * * *` (8 AM daily). Common alternatives:

| Schedule | Description |
|----------|-------------|
| `0 8 * * *` | Every day at 8 AM |
| `0 8 * * 1-5` | Weekdays at 8 AM |
| `0 8 * * 1` | Every Monday at 8 AM |
| `0 9 1 * *` | First day of month at 9 AM |

## Sample Slack Report

```
💰 GCP Daily Cost Report - December 09, 2024
────────────────────────────────────────
Today's Total Cost: $1,234.56
Day-over-Day: 📈 +5.2%
Week-over-Week (7d): 📉 -2.1%

📊 Monthly Forecast
• MTD Spend: $12,345.67
• Daily Average: $456.78
• Projected Month-End: $14,159.18
• Progress: Day 9 of 31

📈 7-Day Cost Trend
12/03 ████████░░ $892.34
12/04 █████████░ $1,023.45
...

🏢 Cost by Project
• production: $890.12
• staging: $234.56
• dev: $109.88

⚙️ Top Services
• Compute Engine: $567.89
• Cloud Storage: $234.56
• BigQuery: $123.45

⚠️ Cost Anomalies (>50% increase vs 7-day avg)
• 🚨 production → Cloud Run
  Today: $156.78 | 7d Avg: $45.23 | Change: +247%
```

## Local Testing

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
export BILLING_TABLE="your-billing-table"
export SLACK_WEBHOOK_URL="your-webhook-url"

# Run locally
python main.py
```

## Monitoring

### View Logs

```bash
# Cloud Function logs
gcloud functions logs read gcp-cost-alerter --region=us-central1 --gen2

# Cloud Scheduler logs
gcloud scheduler jobs describe daily-cost-report --location=us-central1
```

### Manual Trigger

```bash
# Trigger the scheduler job manually
gcloud scheduler jobs run daily-cost-report --location=us-central1
```

## Cost Metrics Explained

### Day-over-Day Change
Compares today's total cost with yesterday's cost.

### Week-over-Week Change
Compares the last 7 days with the previous 7 days.

### Monthly Forecast
```
Forecasted Total = (MTD Cost / Days Elapsed) × Days in Month
```

### Cost Anomaly Detection
A cost is flagged as anomalous if:
1. The service cost today exceeds `ANOMALY_MIN_COST` (default: $10)
2. The cost is more than `ANOMALY_THRESHOLD_PCT` (default: 50%) higher than the 7-day average

## Troubleshooting

### No data in report
- Verify BigQuery billing export is enabled and has data
- Check that the service account has BigQuery permissions
- BigQuery export has a 24-48 hour delay

### Slack notification not received
- Verify the webhook URL is correct
- Check Cloud Function logs for errors
- Ensure the webhook channel still exists

### Permission denied errors
- Verify service account has `bigquery.dataViewer` and `bigquery.jobUser` roles
- Check the billing table path is correct

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│ Cloud Scheduler │────▶│  Cloud Function  │────▶│     Slack       │
│   (Daily 8AM)   │     │  (Python 3.11)   │     │    Webhook      │
└─────────────────┘     └────────┬─────────┘     └─────────────────┘
                                 │
                                 ▼
                        ┌────────────────┐
                        │    BigQuery    │
                        │ Billing Export │
                        └────────────────┘
```

## License

MIT
