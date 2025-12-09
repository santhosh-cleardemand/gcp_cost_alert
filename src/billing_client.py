"""
GCP Billing Client - Fetches cost data from BigQuery billing export.

Prerequisites:
1. Enable BigQuery Data Transfer for billing export in GCP Console
2. Note your billing export dataset (e.g., project.dataset.gcp_billing_export_v1_XXXXXX)
"""

from datetime import datetime, timedelta
from typing import Optional
from google.cloud import bigquery
import pandas as pd


class GCPBillingClient:
    """Client to fetch GCP billing data from BigQuery export."""

    def __init__(self, billing_table: str):
        """
        Initialize the billing client.

        Args:
            billing_table: Full BigQuery table path for billing export
                          Format: project.dataset.gcp_billing_export_v1_XXXXXX
        """
        self.client = bigquery.Client()
        self.billing_table = billing_table

    def get_daily_cost_by_project(
        self,
        date: Optional[datetime] = None,
        num_days: int = 1
    ) -> pd.DataFrame:
        """
        Get daily costs grouped by project.

        Args:
            date: The date to query (defaults to yesterday)
            num_days: Number of days to look back

        Returns:
            DataFrame with project costs
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        start_date = (date - timedelta(days=num_days - 1)).strftime('%Y-%m-%d')
        end_date = date.strftime('%Y-%m-%d')

        query = f"""
        SELECT
            project.id AS project_id,
            project.name AS project_name,
            DATE(usage_start_time) AS usage_date,
            SUM(cost) AS total_cost,
            SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS total_credits,
            SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS net_cost,
            currency
        FROM `{self.billing_table}`
        WHERE DATE(usage_start_time) BETWEEN '{start_date}' AND '{end_date}'
            AND project.id IS NOT NULL
        GROUP BY project.id, project.name, usage_date, currency
        ORDER BY net_cost DESC
        """

        return self.client.query(query).to_dataframe()

    def get_daily_cost_by_service(
        self,
        date: Optional[datetime] = None,
        project_id: Optional[str] = None
    ) -> pd.DataFrame:
        """
        Get daily costs grouped by service.

        Args:
            date: The date to query (defaults to yesterday)
            project_id: Optional project filter

        Returns:
            DataFrame with service costs
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        date_str = date.strftime('%Y-%m-%d')
        project_filter = f"AND project.id = '{project_id}'" if project_id else ""

        query = f"""
        SELECT
            service.description AS service_name,
            project.id AS project_id,
            SUM(cost) AS total_cost,
            SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS total_credits,
            SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS net_cost,
            currency
        FROM `{self.billing_table}`
        WHERE DATE(usage_start_time) = '{date_str}'
            {project_filter}
        GROUP BY service.description, project.id, currency
        HAVING net_cost > 0.01
        ORDER BY net_cost DESC
        """

        return self.client.query(query).to_dataframe()

    def get_daily_cost_by_sku(
        self,
        date: Optional[datetime] = None,
        project_id: Optional[str] = None,
        limit: int = 20
    ) -> pd.DataFrame:
        """
        Get daily costs grouped by SKU (most granular).

        Args:
            date: The date to query (defaults to yesterday)
            project_id: Optional project filter
            limit: Max number of SKUs to return

        Returns:
            DataFrame with SKU costs
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        date_str = date.strftime('%Y-%m-%d')
        project_filter = f"AND project.id = '{project_id}'" if project_id else ""

        query = f"""
        SELECT
            service.description AS service_name,
            sku.description AS sku_description,
            project.id AS project_id,
            SUM(cost) AS total_cost,
            SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS total_credits,
            SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS net_cost,
            currency
        FROM `{self.billing_table}`
        WHERE DATE(usage_start_time) = '{date_str}'
            {project_filter}
        GROUP BY service.description, sku.description, project.id, currency
        HAVING net_cost > 0.01
        ORDER BY net_cost DESC
        LIMIT {limit}
        """

        return self.client.query(query).to_dataframe()

    def get_cost_trend(
        self,
        days: int = 7,
        end_date: Optional[datetime] = None
    ) -> pd.DataFrame:
        """
        Get daily cost trend over specified number of days.

        Args:
            days: Number of days for the trend
            end_date: End date (defaults to yesterday)

        Returns:
            DataFrame with daily cost trends
        """
        if end_date is None:
            end_date = datetime.utcnow() - timedelta(days=1)

        start_date = (end_date - timedelta(days=days - 1)).strftime('%Y-%m-%d')
        end_date_str = end_date.strftime('%Y-%m-%d')

        query = f"""
        SELECT
            DATE(usage_start_time) AS usage_date,
            SUM(cost) AS total_cost,
            SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS total_credits,
            SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS net_cost,
            currency
        FROM `{self.billing_table}`
        WHERE DATE(usage_start_time) BETWEEN '{start_date}' AND '{end_date_str}'
        GROUP BY usage_date, currency
        ORDER BY usage_date ASC
        """

        return self.client.query(query).to_dataframe()

    def get_cost_comparison(
        self,
        date: Optional[datetime] = None
    ) -> dict:
        """
        Get cost comparison between today vs yesterday and this week vs last week.

        Args:
            date: Reference date (defaults to yesterday)

        Returns:
            Dictionary with comparison metrics
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        # Get dates
        yesterday = date.strftime('%Y-%m-%d')
        day_before = (date - timedelta(days=1)).strftime('%Y-%m-%d')

        week_start = (date - timedelta(days=6)).strftime('%Y-%m-%d')
        last_week_end = (date - timedelta(days=7)).strftime('%Y-%m-%d')
        last_week_start = (date - timedelta(days=13)).strftime('%Y-%m-%d')

        query = f"""
        WITH daily_costs AS (
            SELECT
                DATE(usage_start_time) AS usage_date,
                SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS net_cost
            FROM `{self.billing_table}`
            WHERE DATE(usage_start_time) BETWEEN '{last_week_start}' AND '{yesterday}'
            GROUP BY usage_date
        )
        SELECT
            SUM(CASE WHEN usage_date = '{yesterday}' THEN net_cost ELSE 0 END) AS today_cost,
            SUM(CASE WHEN usage_date = '{day_before}' THEN net_cost ELSE 0 END) AS yesterday_cost,
            SUM(CASE WHEN usage_date BETWEEN '{week_start}' AND '{yesterday}' THEN net_cost ELSE 0 END) AS this_week_cost,
            SUM(CASE WHEN usage_date BETWEEN '{last_week_start}' AND '{last_week_end}' THEN net_cost ELSE 0 END) AS last_week_cost
        FROM daily_costs
        """

        result = self.client.query(query).to_dataframe()

        if result.empty:
            return {
                'today_cost': 0,
                'yesterday_cost': 0,
                'day_over_day_change': 0,
                'day_over_day_pct': 0,
                'this_week_cost': 0,
                'last_week_cost': 0,
                'week_over_week_change': 0,
                'week_over_week_pct': 0
            }

        row = result.iloc[0]
        today_cost = float(row['today_cost'] or 0)
        yesterday_cost = float(row['yesterday_cost'] or 0)
        this_week_cost = float(row['this_week_cost'] or 0)
        last_week_cost = float(row['last_week_cost'] or 0)

        return {
            'today_cost': today_cost,
            'yesterday_cost': yesterday_cost,
            'day_over_day_change': today_cost - yesterday_cost,
            'day_over_day_pct': ((today_cost - yesterday_cost) / yesterday_cost * 100) if yesterday_cost > 0 else 0,
            'this_week_cost': this_week_cost,
            'last_week_cost': last_week_cost,
            'week_over_week_change': this_week_cost - last_week_cost,
            'week_over_week_pct': ((this_week_cost - last_week_cost) / last_week_cost * 100) if last_week_cost > 0 else 0
        }

    def get_cost_anomalies(
        self,
        date: Optional[datetime] = None,
        threshold_pct: float = 50.0,
        min_cost: float = 10.0
    ) -> pd.DataFrame:
        """
        Detect cost anomalies by comparing today's cost with 7-day average.

        Args:
            date: Reference date (defaults to yesterday)
            threshold_pct: Percentage increase to flag as anomaly
            min_cost: Minimum cost to consider for anomaly detection

        Returns:
            DataFrame with anomalies
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        date_str = date.strftime('%Y-%m-%d')
        week_start = (date - timedelta(days=7)).strftime('%Y-%m-%d')
        week_end = (date - timedelta(days=1)).strftime('%Y-%m-%d')

        query = f"""
        WITH today_costs AS (
            SELECT
                project.id AS project_id,
                service.description AS service_name,
                SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS today_cost
            FROM `{self.billing_table}`
            WHERE DATE(usage_start_time) = '{date_str}'
            GROUP BY project.id, service.description
        ),
        avg_costs AS (
            SELECT
                project.id AS project_id,
                service.description AS service_name,
                AVG(daily_cost) AS avg_cost
            FROM (
                SELECT
                    project.id,
                    service.description,
                    DATE(usage_start_time) AS usage_date,
                    SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS daily_cost
                FROM `{self.billing_table}`
                WHERE DATE(usage_start_time) BETWEEN '{week_start}' AND '{week_end}'
                GROUP BY project.id, service.description, usage_date
            )
            GROUP BY project.id, service.description
        )
        SELECT
            t.project_id,
            t.service_name,
            t.today_cost,
            COALESCE(a.avg_cost, 0) AS avg_cost,
            CASE
                WHEN COALESCE(a.avg_cost, 0) > 0
                THEN ((t.today_cost - a.avg_cost) / a.avg_cost * 100)
                ELSE 0
            END AS pct_change
        FROM today_costs t
        LEFT JOIN avg_costs a ON t.project_id = a.project_id AND t.service_name = a.service_name
        WHERE t.today_cost >= {min_cost}
            AND (
                COALESCE(a.avg_cost, 0) = 0
                OR ((t.today_cost - a.avg_cost) / a.avg_cost * 100) >= {threshold_pct}
            )
        ORDER BY t.today_cost DESC
        """

        return self.client.query(query).to_dataframe()

    def get_top_cost_drivers(
        self,
        date: Optional[datetime] = None,
        limit: int = 10
    ) -> pd.DataFrame:
        """
        Get top cost drivers (project + service combinations).

        Args:
            date: Reference date (defaults to yesterday)
            limit: Max number of results

        Returns:
            DataFrame with top cost drivers
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        date_str = date.strftime('%Y-%m-%d')

        query = f"""
        SELECT
            project.id AS project_id,
            project.name AS project_name,
            service.description AS service_name,
            SUM(cost) AS total_cost,
            SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS total_credits,
            SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS net_cost,
            currency
        FROM `{self.billing_table}`
        WHERE DATE(usage_start_time) = '{date_str}'
        GROUP BY project.id, project.name, service.description, currency
        HAVING net_cost > 0.01
        ORDER BY net_cost DESC
        LIMIT {limit}
        """

        return self.client.query(query).to_dataframe()

    def get_monthly_forecast(
        self,
        date: Optional[datetime] = None
    ) -> dict:
        """
        Calculate monthly cost forecast based on current spending rate.

        Args:
            date: Reference date (defaults to yesterday)

        Returns:
            Dictionary with forecast data
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        # Get month start and days info
        month_start = date.replace(day=1).strftime('%Y-%m-%d')
        date_str = date.strftime('%Y-%m-%d')
        days_elapsed = date.day

        # Get days in month
        if date.month == 12:
            next_month = date.replace(year=date.year + 1, month=1, day=1)
        else:
            next_month = date.replace(month=date.month + 1, day=1)
        days_in_month = (next_month - date.replace(day=1)).days

        query = f"""
        SELECT
            SUM(cost) + SUM(IFNULL((SELECT SUM(c.amount) FROM UNNEST(credits) c), 0)) AS mtd_cost,
            currency
        FROM `{self.billing_table}`
        WHERE DATE(usage_start_time) BETWEEN '{month_start}' AND '{date_str}'
        GROUP BY currency
        """

        result = self.client.query(query).to_dataframe()

        if result.empty:
            return {
                'mtd_cost': 0,
                'days_elapsed': days_elapsed,
                'days_in_month': days_in_month,
                'daily_avg': 0,
                'forecasted_total': 0,
                'currency': 'USD'
            }

        mtd_cost = float(result['mtd_cost'].sum())
        daily_avg = mtd_cost / days_elapsed if days_elapsed > 0 else 0
        forecasted_total = daily_avg * days_in_month

        return {
            'mtd_cost': mtd_cost,
            'days_elapsed': days_elapsed,
            'days_in_month': days_in_month,
            'daily_avg': daily_avg,
            'forecasted_total': forecasted_total,
            'currency': result['currency'].iloc[0] if not result.empty else 'USD'
        }
