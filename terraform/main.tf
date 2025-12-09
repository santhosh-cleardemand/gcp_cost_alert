terraform {
  required_version = ">= 1.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = ">= 2.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# Enable required APIs
resource "google_project_service" "required_apis" {
  for_each = toset([
    "cloudfunctions.googleapis.com",
    "cloudbuild.googleapis.com",
    "cloudscheduler.googleapis.com",
    "bigquery.googleapis.com",
    "run.googleapis.com",
    "eventarc.googleapis.com",
  ])

  service            = each.value
  disable_on_destroy = false
}

# Service Account for the Cloud Function
resource "google_service_account" "cost_alerter" {
  account_id   = "gcp-cost-alerter"
  display_name = "GCP Cost Alerter Service Account"
  description  = "Service account for GCP Cost Alerter Cloud Function"
}

# Grant BigQuery permissions to the service account
resource "google_project_iam_member" "bigquery_viewer" {
  project = var.project_id
  role    = "roles/bigquery.dataViewer"
  member  = "serviceAccount:${google_service_account.cost_alerter.email}"
}

resource "google_project_iam_member" "bigquery_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.cost_alerter.email}"
}

# Create a GCS bucket for the function source code
resource "google_storage_bucket" "function_bucket" {
  name                        = "${var.project_id}-cost-alerter-source"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true

  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type = "Delete"
    }
  }
}

# Archive the function source code
data "archive_file" "function_source" {
  type        = "zip"
  output_path = "${path.module}/function-source.zip"
  source_dir  = "${path.module}/.."

  excludes = [
    "terraform",
    ".git",
    "__pycache__",
    "*.pyc",
    ".env",
    "venv",
    ".venv",
  ]
}

# Upload the source code to GCS
resource "google_storage_bucket_object" "function_source" {
  name   = "function-source-${data.archive_file.function_source.output_md5}.zip"
  bucket = google_storage_bucket.function_bucket.name
  source = data.archive_file.function_source.output_path
}

# Cloud Function (Gen 2)
resource "google_cloudfunctions2_function" "cost_alerter" {
  name     = var.function_name
  location = var.region

  build_config {
    runtime     = "python311"
    entry_point = "daily_cost_report"

    source {
      storage_source {
        bucket = google_storage_bucket.function_bucket.name
        object = google_storage_bucket_object.function_source.name
      }
    }
  }

  service_config {
    max_instance_count    = 1
    min_instance_count    = 0
    available_memory      = "512M"
    timeout_seconds       = 300
    service_account_email = google_service_account.cost_alerter.email

    environment_variables = {
      BILLING_TABLE         = var.billing_table
      SLACK_WEBHOOK_URL     = var.slack_webhook_url
      ANOMALY_THRESHOLD_PCT = var.anomaly_threshold_pct
      ANOMALY_MIN_COST      = var.anomaly_min_cost
      TREND_DAYS            = var.trend_days
    }
  }

  depends_on = [
    google_project_service.required_apis,
  ]
}

# IAM binding to allow Cloud Scheduler to invoke the function
resource "google_cloud_run_service_iam_member" "invoker" {
  project  = var.project_id
  location = var.region
  service  = google_cloudfunctions2_function.cost_alerter.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.cost_alerter.email}"
}

# Cloud Scheduler job
resource "google_cloud_scheduler_job" "daily_report" {
  name        = var.scheduler_name
  description = "Triggers daily GCP cost report"
  schedule    = var.schedule
  time_zone   = var.timezone
  region      = var.region

  http_target {
    http_method = "POST"
    uri         = google_cloudfunctions2_function.cost_alerter.service_config[0].uri

    oidc_token {
      service_account_email = google_service_account.cost_alerter.email
    }

    headers = {
      "Content-Type" = "application/json"
    }
  }

  retry_config {
    retry_count          = 3
    min_backoff_duration = "5s"
    max_backoff_duration = "60s"
  }

  depends_on = [
    google_project_service.required_apis,
  ]
}
