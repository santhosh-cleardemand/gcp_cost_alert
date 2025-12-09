"""
Slack Notifier - Sends cost reports to Slack via webhook.
"""

import json
import requests
from datetime import datetime
from typing import Optional
import pandas as pd


class SlackNotifier:
    """Send formatted cost reports to Slack."""

    def __init__(self, webhook_url: str):
        """
        Initialize the Slack notifier.

        Args:
            webhook_url: Slack incoming webhook URL
        """
        self.webhook_url = webhook_url

    def send_message(self, blocks: list, text: str = "GCP Daily Cost Report") -> bool:
        """
        Send a message to Slack.

        Args:
            blocks: Slack Block Kit blocks
            text: Fallback text for notifications

        Returns:
            True if successful, False otherwise
        """
        payload = {
            "text": text,
            "blocks": blocks
        }

        response = requests.post(
            self.webhook_url,
            json=payload,
            headers={"Content-Type": "application/json"}
        )

        return response.status_code == 200

    def format_currency(self, amount: float, currency: str = "USD") -> str:
        """Format amount as currency string."""
        if currency == "USD":
            return f"${amount:,.2f}"
        return f"{amount:,.2f} {currency}"

    def format_percentage(self, value: float) -> str:
        """Format percentage with arrow indicator."""
        arrow = "📈" if value > 0 else "📉" if value < 0 else "➡️"
        return f"{arrow} {value:+.1f}%"

    def build_cost_report(
        self,
        report_date: datetime,
        project_costs: pd.DataFrame,
        service_costs: pd.DataFrame,
        comparison: dict,
        forecast: dict,
        anomalies: pd.DataFrame,
        top_drivers: pd.DataFrame,
        cost_trend: pd.DataFrame
    ) -> list:
        """
        Build a comprehensive Slack message with cost report.

        Args:
            report_date: Date of the report
            project_costs: DataFrame with project costs
            service_costs: DataFrame with service costs
            comparison: Dict with day-over-day/week-over-week comparison
            forecast: Dict with monthly forecast
            anomalies: DataFrame with cost anomalies
            top_drivers: DataFrame with top cost drivers
            cost_trend: DataFrame with 7-day trend

        Returns:
            List of Slack Block Kit blocks
        """
        blocks = []
        currency = forecast.get('currency', 'USD')

        # Header
        blocks.append({
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"💰 GCP Daily Cost Report - {report_date.strftime('%B %d, %Y')}",
                "emoji": True
            }
        })

        blocks.append({"type": "divider"})

        # Summary Section
        today_cost = comparison.get('today_cost', 0)
        dod_pct = comparison.get('day_over_day_pct', 0)
        wow_pct = comparison.get('week_over_week_pct', 0)

        summary_text = (
            f"*Today's Total Cost:* {self.format_currency(today_cost, currency)}\n"
            f"*Day-over-Day:* {self.format_percentage(dod_pct)}\n"
            f"*Week-over-Week (7d):* {self.format_percentage(wow_pct)}"
        )

        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": summary_text
            }
        })

        # Monthly Forecast Section
        blocks.append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"*📊 Monthly Forecast*\n"
                    f"• MTD Spend: {self.format_currency(forecast.get('mtd_cost', 0), currency)}\n"
                    f"• Daily Average: {self.format_currency(forecast.get('daily_avg', 0), currency)}\n"
                    f"• Projected Month-End: {self.format_currency(forecast.get('forecasted_total', 0), currency)}\n"
                    f"• Progress: Day {forecast.get('days_elapsed', 0)} of {forecast.get('days_in_month', 30)}"
                )
            }
        })

        blocks.append({"type": "divider"})

        # 7-Day Cost Trend (mini chart using emoji)
        if not cost_trend.empty:
            trend_text = "*📈 7-Day Cost Trend*\n"
            max_cost = cost_trend['net_cost'].max() if cost_trend['net_cost'].max() > 0 else 1

            for _, row in cost_trend.iterrows():
                date_label = row['usage_date'].strftime('%m/%d') if hasattr(row['usage_date'], 'strftime') else str(row['usage_date'])[:5]
                cost = float(row['net_cost'])
                bar_length = int((cost / max_cost) * 10)
                bar = "█" * bar_length + "░" * (10 - bar_length)
                trend_text += f"`{date_label}` {bar} {self.format_currency(cost, currency)}\n"

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": trend_text
                }
            })

            blocks.append({"type": "divider"})

        # Cost by Project Section
        if not project_costs.empty:
            project_text = "*🏢 Cost by Project*\n"
            for idx, row in project_costs.head(10).iterrows():
                project_name = row.get('project_name') or row.get('project_id', 'Unknown')
                net_cost = float(row.get('net_cost', 0))
                project_text += f"• `{project_name}`: {self.format_currency(net_cost, currency)}\n"

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": project_text
                }
            })

            blocks.append({"type": "divider"})

        # Top Services Section
        if not service_costs.empty:
            service_text = "*⚙️ Top Services*\n"
            for idx, row in service_costs.head(8).iterrows():
                service_name = row.get('service_name', 'Unknown')
                net_cost = float(row.get('net_cost', 0))
                service_text += f"• `{service_name}`: {self.format_currency(net_cost, currency)}\n"

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": service_text
                }
            })

            blocks.append({"type": "divider"})

        # Top Cost Drivers (Project + Service)
        if not top_drivers.empty:
            drivers_text = "*🎯 Top Cost Drivers*\n"
            for idx, row in top_drivers.head(5).iterrows():
                project = row.get('project_name') or row.get('project_id', 'Unknown')
                service = row.get('service_name', 'Unknown')
                net_cost = float(row.get('net_cost', 0))
                drivers_text += f"• `{project}` → {service}: {self.format_currency(net_cost, currency)}\n"

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": drivers_text
                }
            })

            blocks.append({"type": "divider"})

        # Cost Anomalies Section
        if not anomalies.empty:
            anomaly_text = "*⚠️ Cost Anomalies (>50% increase vs 7-day avg)*\n"
            for idx, row in anomalies.head(5).iterrows():
                project = row.get('project_id', 'Unknown')
                service = row.get('service_name', 'Unknown')
                today_cost = float(row.get('today_cost', 0))
                avg_cost = float(row.get('avg_cost', 0))
                pct_change = float(row.get('pct_change', 0))

                anomaly_text += (
                    f"• 🚨 `{project}` → {service}\n"
                    f"   Today: {self.format_currency(today_cost, currency)} | "
                    f"7d Avg: {self.format_currency(avg_cost, currency)} | "
                    f"Change: {pct_change:+.0f}%\n"
                )

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": anomaly_text
                }
            })
        else:
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*✅ No Cost Anomalies Detected*\nAll services are within normal spending patterns."
                }
            })

        # Footer
        blocks.append({"type": "divider"})
        blocks.append({
            "type": "context",
            "elements": [
                {
                    "type": "mrkdwn",
                    "text": f"Generated at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC | "
                            f"<https://console.cloud.google.com/billing|View in GCP Console>"
                }
            ]
        })

        return blocks

    def send_cost_report(
        self,
        report_date: datetime,
        project_costs: pd.DataFrame,
        service_costs: pd.DataFrame,
        comparison: dict,
        forecast: dict,
        anomalies: pd.DataFrame,
        top_drivers: pd.DataFrame,
        cost_trend: pd.DataFrame
    ) -> bool:
        """
        Build and send the complete cost report.

        Returns:
            True if sent successfully
        """
        blocks = self.build_cost_report(
            report_date=report_date,
            project_costs=project_costs,
            service_costs=service_costs,
            comparison=comparison,
            forecast=forecast,
            anomalies=anomalies,
            top_drivers=top_drivers,
            cost_trend=cost_trend
        )

        return self.send_message(
            blocks=blocks,
            text=f"GCP Daily Cost Report - {report_date.strftime('%B %d, %Y')}"
        )

    def send_error_alert(self, error_message: str) -> bool:
        """Send an error alert to Slack."""
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "❌ GCP Cost Report Error",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Error:*\n```{error_message}```"
                }
            },
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"Occurred at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC"
                    }
                ]
            }
        ]

        return self.send_message(blocks=blocks, text="GCP Cost Report Error")
