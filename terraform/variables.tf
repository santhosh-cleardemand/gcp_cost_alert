variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP Region for resources"
  type        = string
  default     = "us-central1"
}

variable "billing_table" {
  description = "BigQuery billing export table (format: project.dataset.table)"
  type        = string
}

variable "slack_webhook_url" {
  description = "Slack incoming webhook URL"
  type        = string
  sensitive   = true
}

variable "function_name" {
  description = "Name of the Cloud Function"
  type        = string
  default     = "gcp-cost-alerter"
}

variable "scheduler_name" {
  description = "Name of the Cloud Scheduler job"
  type        = string
  default     = "daily-cost-report"
}

variable "schedule" {
  description = "Cron schedule for the daily report"
  type        = string
  default     = "0 8 * * *" # 8 AM daily
}

variable "timezone" {
  description = "Timezone for the scheduler"
  type        = string
  default     = "America/New_York"
}

variable "anomaly_threshold_pct" {
  description = "Percentage threshold for cost anomaly detection"
  type        = string
  default     = "50"
}

variable "anomaly_min_cost" {
  description = "Minimum cost to consider for anomaly detection"
  type        = string
  default     = "10"
}

variable "trend_days" {
  description = "Number of days for cost trend analysis"
  type        = string
  default     = "7"
}
