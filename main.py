"""
GCP Cost Alerter - Cloud Function Entry Point

This Cloud Function fetches daily GCP billing data and sends a comprehensive
cost report to Slack.

Environment Variables Required:
- BILLING_TABLE: BigQuery billing export table (project.dataset.table)
- SLACK_WEBHOOK_URL: Slack incoming webhook URL

Optional Environment Variables:
- ANOMALY_THRESHOLD_PCT: Percentage threshold for anomaly detection (default: 50)
- ANOMALY_MIN_COST: Minimum cost to consider for anomaly detection (default: 10)
- TREND_DAYS: Number of days for cost trend (default: 7)
"""

import os
import functions_framework
from datetime import datetime, timedelta
from flask import Request
import traceback

from src.billing_client import GCPBillingClient
from src.slack_notifier import SlackNotifier


def get_env_var(name: str, default: str = None, required: bool = False) -> str:
    """Get environment variable with optional default."""
    value = os.environ.get(name, default)
    if required and not value:
        raise ValueError(f"Required environment variable '{name}' is not set")
    return value


@functions_framework.http
def daily_cost_report(request: Request) -> tuple:
    """
    HTTP Cloud Function entry point for daily cost report.

    This function:
    1. Fetches billing data from BigQuery
    2. Calculates various cost metrics
    3. Sends a formatted report to Slack

    Args:
        request: Flask request object

    Returns:
        Tuple of (response_body, status_code)
    """
    try:
        # Load configuration from environment
        billing_table = get_env_var('BILLING_TABLE', required=True)
        slack_webhook = get_env_var('SLACK_WEBHOOK_URL', required=True)
        anomaly_threshold = float(get_env_var('ANOMALY_THRESHOLD_PCT', '50'))
        anomaly_min_cost = float(get_env_var('ANOMALY_MIN_COST', '10'))
        trend_days = int(get_env_var('TREND_DAYS', '7'))

        # Initialize clients
        billing_client = GCPBillingClient(billing_table)
        slack_notifier = SlackNotifier(slack_webhook)

        # Get report date (yesterday by default, or from request)
        report_date = datetime.utcnow() - timedelta(days=1)

        # Check if a specific date was requested
        request_json = request.get_json(silent=True)
        if request_json and 'date' in request_json:
            report_date = datetime.strptime(request_json['date'], '%Y-%m-%d')

        print(f"Generating cost report for: {report_date.strftime('%Y-%m-%d')}")

        # Fetch all cost data
        print("Fetching project costs...")
        project_costs = billing_client.get_daily_cost_by_project(date=report_date)

        print("Fetching service costs...")
        service_costs = billing_client.get_daily_cost_by_service(date=report_date)

        print("Fetching cost comparison...")
        comparison = billing_client.get_cost_comparison(date=report_date)

        print("Fetching monthly forecast...")
        forecast = billing_client.get_monthly_forecast(date=report_date)

        print("Fetching cost anomalies...")
        anomalies = billing_client.get_cost_anomalies(
            date=report_date,
            threshold_pct=anomaly_threshold,
            min_cost=anomaly_min_cost
        )

        print("Fetching top cost drivers...")
        top_drivers = billing_client.get_top_cost_drivers(date=report_date)

        print("Fetching cost trend...")
        cost_trend = billing_client.get_cost_trend(days=trend_days, end_date=report_date)

        # Send report to Slack
        print("Sending Slack notification...")
        success = slack_notifier.send_cost_report(
            report_date=report_date,
            project_costs=project_costs,
            service_costs=service_costs,
            comparison=comparison,
            forecast=forecast,
            anomalies=anomalies,
            top_drivers=top_drivers,
            cost_trend=cost_trend
        )

        if success:
            print("Cost report sent successfully!")
            return {"status": "success", "message": "Cost report sent to Slack"}, 200
        else:
            print("Failed to send Slack notification")
            return {"status": "error", "message": "Failed to send Slack notification"}, 500

    except Exception as e:
        error_msg = f"{str(e)}\n{traceback.format_exc()}"
        print(f"Error generating cost report: {error_msg}")

        # Try to send error notification to Slack
        try:
            slack_webhook = os.environ.get('SLACK_WEBHOOK_URL')
            if slack_webhook:
                notifier = SlackNotifier(slack_webhook)
                notifier.send_error_alert(str(e))
        except Exception:
            pass

        return {"status": "error", "message": str(e)}, 500


@functions_framework.cloud_event
def daily_cost_report_pubsub(cloud_event):
    """
    Pub/Sub triggered Cloud Function entry point.

    Use this if you prefer Pub/Sub trigger instead of HTTP.
    Cloud Scheduler can publish to a Pub/Sub topic to trigger this.

    Args:
        cloud_event: CloudEvent containing the Pub/Sub message
    """
    from flask import Request as MockRequest

    # Create a mock request for the HTTP handler
    class SimpleRequest:
        def get_json(self, silent=False):
            import base64
            import json
            data = cloud_event.data.get("message", {}).get("data", "")
            if data:
                try:
                    return json.loads(base64.b64decode(data).decode())
                except Exception:
                    return {}
            return {}

    response, status = daily_cost_report(SimpleRequest())
    if status != 200:
        raise Exception(f"Cost report failed: {response}")

    return response


# For local testing
if __name__ == "__main__":
    import sys

    # Check for required env vars
    required_vars = ['BILLING_TABLE', 'SLACK_WEBHOOK_URL']
    missing = [v for v in required_vars if not os.environ.get(v)]

    if missing:
        print(f"Missing required environment variables: {', '.join(missing)}")
        print("\nExample usage:")
        print("  export BILLING_TABLE='your-project.billing_dataset.gcp_billing_export_v1_XXXXXX'")
        print("  export SLACK_WEBHOOK_URL='https://hooks.slack.com/services/XXX/YYY/ZZZ'")
        print("  python main.py")
        sys.exit(1)

    # Create mock request
    class MockRequest:
        def get_json(self, silent=False):
            return {}

    response, status = daily_cost_report(MockRequest())
    print(f"\nResponse: {response}")
    print(f"Status: {status}")
