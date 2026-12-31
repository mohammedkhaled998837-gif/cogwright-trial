"""The job margin queries: what each job earned against what it cost.

Kept apart from the rest of the report queries because margin is the one figure that reads the
labour, the parts and the job's own price in one statement, and because the three groupings -
by month, by site and by customer - must agree with each other, which is easier to keep true
when they sit next to one another.
"""

from __future__ import annotations

from cogwright.store.database import Database
from cogwright.store.movements import movement_report, projection

_JOB_MARGIN_BY_MONTH_SQL = projection("""
SELECT substr(day,1,7) AS month, count(DISTINCT work_order_id) AS jobs,
       sum(labour_minor) AS labour_minor, sum(parts_minor) AS parts_minor,
       sum(parts_cost_minor) AS parts_cost_minor,
       sum(adjustment_minor+billed_labour_minor) AS adjustment_minor
  FROM jobs GROUP BY month ORDER BY month DESC
""")


class JobMarginQueries:
    """Revenue against cost per job, grouped by month, by site and by customer."""

    def __init__(self, database: Database) -> None:
        self._database = database

    job_margin_by_month = movement_report(_JOB_MARGIN_BY_MONTH_SQL)
    job_margin = movement_report(
        projection("""
        SELECT w.number,w.report_state AS state,c.code AS customer_code,
               sum(j.labour_minor) AS labour_minor,sum(j.parts_minor) AS parts_minor,
               sum(j.parts_cost_minor) AS parts_cost_minor,
               sum(j.adjustment_minor) AS adjustment_minor
          FROM jobs j JOIN job_states w ON w.id=j.work_order_id
          JOIN customers c ON c.id=w.customer_id GROUP BY w.id
         ORDER BY w.opened_at DESC,w.number DESC
    """)
    )
    job_margin_by_site = movement_report(
        projection("""
        SELECT c.code AS customer_code,s.code AS site_code,s.name AS site_name,
               count(DISTINCT w.id) AS jobs,sum(j.labour_minor) AS labour_minor,
               sum(j.parts_minor) AS parts_minor,sum(j.parts_cost_minor) AS parts_cost_minor,
               sum(j.adjustment_minor+j.billed_labour_minor) AS adjustment_minor
          FROM jobs j JOIN work_orders w ON w.id=j.work_order_id
          JOIN customers c ON c.id=w.customer_id JOIN sites s ON s.id=w.site_id
         GROUP BY s.id ORDER BY parts_minor DESC,c.code,s.code
    """)
    )
    job_margin_by_customer = movement_report(
        projection("""
        SELECT c.code AS customer_code,c.name AS customer_name,
               count(DISTINCT w.id) AS jobs,sum(j.labour_minor) AS labour_minor,
               sum(j.parts_minor) AS parts_minor,sum(j.parts_cost_minor) AS parts_cost_minor,
               sum(j.adjustment_minor) AS adjustment_minor
          FROM jobs j JOIN work_orders w ON w.id=j.work_order_id
          JOIN customers c ON c.id=w.customer_id GROUP BY c.id
         ORDER BY (labour_minor + parts_minor - parts_cost_minor + adjustment_minor) DESC,c.code
    """)
    )
