"""The job margin queries: what each job earned against what it cost.

Kept apart from the rest of the report queries because margin is the one figure that reads the
labour, the parts and the job's own price in one statement, and because the three groupings -
by month, by site and by customer - must agree with each other, which is easier to keep true
when they sit next to one another.
"""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database
from cogwright.store.statements import windowed

_JOB_MARGIN_BY_MONTH_SQL = """
SELECT substr(w.opened_at, 1, 7) AS month,
       count(*) AS jobs,
       coalesce(sum((SELECT sum((l.hours_hundredths * l.rate_minor + 50) / 100)
                       FROM work_order_labour l WHERE l.work_order_id = w.id)), 0)
           AS labour_minor,
       coalesce(sum((SELECT sum(p.quantity * p.unit_price_minor)
                       FROM work_order_parts p WHERE p.work_order_id = w.id)), 0)
           AS parts_minor,
       coalesce(sum((SELECT sum(p.quantity * p.unit_cost_minor)
                       FROM work_order_parts p WHERE p.work_order_id = w.id)), 0)
           AS parts_cost_minor
  FROM work_orders w
{where}
 GROUP BY month
 ORDER BY month DESC
"""


class JobMarginQueries:
    """Revenue against cost per job, grouped by month, by site and by customer."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def job_margin(self, *, since: str) -> list[sqlite3.Row]:
        """Revenue and cost per job, for the jobs that have work recorded on them."""
        return self._database.query(
            """
            SELECT w.number, w.state, c.code AS customer_code,
                   coalesce((SELECT sum((l.hours_hundredths * l.rate_minor + 50) / 100)
                               FROM work_order_labour l WHERE l.work_order_id = w.id), 0)
                       AS labour_minor,
                   coalesce((SELECT sum(p.quantity * p.unit_price_minor)
                               FROM work_order_parts p WHERE p.work_order_id = w.id), 0)
                       AS parts_minor,
                   coalesce((SELECT sum(p.quantity * p.unit_cost_minor)
                               FROM work_order_parts p WHERE p.work_order_id = w.id), 0)
                       AS parts_cost_minor
              FROM work_orders w
              JOIN customers c ON c.id = w.customer_id
             WHERE w.opened_at >= ?
             ORDER BY w.opened_at DESC, w.number DESC
            """,
            (since,),
        )

    def job_margin_by_site(self, *, since: str) -> list[sqlite3.Row]:
        """Booked labour, parts and margin added up per site, for jobs opened since `since`.

        The site is where the machines are, so this is the view that says which address the
        work was worth doing. The sums are the same subqueries the job report uses, so the
        sites add up to the accounts they belong to.
        """
        return self._database.query(
            """
            SELECT c.code AS customer_code,
                   s.code AS site_code,
                   s.name AS site_name,
                   count(*) AS jobs,
                   coalesce(sum((SELECT sum((l.hours_hundredths * l.rate_minor + 50) / 100)
                                   FROM work_order_labour l WHERE l.work_order_id = w.id)), 0)
                       AS labour_minor,
                   coalesce(sum((SELECT sum(p.quantity * p.unit_price_minor)
                                   FROM work_order_parts p WHERE p.work_order_id = w.id)), 0)
                       AS parts_minor,
                   coalesce(sum((SELECT sum(p.quantity * p.unit_cost_minor)
                                   FROM work_order_parts p WHERE p.work_order_id = w.id)), 0)
                       AS parts_cost_minor
              FROM work_orders w
              JOIN customers c ON c.id = w.customer_id
              JOIN sites s ON s.id = w.site_id
             WHERE w.opened_at >= ?
             GROUP BY s.id
             ORDER BY parts_minor DESC, c.code, s.code
            """,
            (since,),
        )

    job_margin_by_month = windowed(
        _JOB_MARGIN_BY_MONTH_SQL,
        "w.opened_at",
        lambda since=None, until=None: (since, until),
        "Booked labour, parts and margin added up per month of opening, newest first.",
    )

    def job_margin_by_customer(self, *, since: str) -> list[sqlite3.Row]:
        """Booked labour, parts and margin added up per account, for jobs opened since `since`.

        A job list says which jobs earned; an owner deciding where to spend the next hour
        asks which accounts do. The margin is summed from the lines the same way the job rows
        are built, so the accounts add up to the job report they came from.
        """
        return self._database.query(
            """
            SELECT c.code AS customer_code,
                   c.name AS customer_name,
                   count(*) AS jobs,
                   coalesce(sum((SELECT sum((l.hours_hundredths * l.rate_minor + 50) / 100)
                                   FROM work_order_labour l WHERE l.work_order_id = w.id)), 0)
                       AS labour_minor,
                   coalesce(sum((SELECT sum(p.quantity * p.unit_price_minor)
                                   FROM work_order_parts p WHERE p.work_order_id = w.id)), 0)
                       AS parts_minor,
                   coalesce(sum((SELECT sum(p.quantity * p.unit_cost_minor)
                                   FROM work_order_parts p WHERE p.work_order_id = w.id)), 0)
                       AS parts_cost_minor
              FROM work_orders w
              JOIN customers c ON c.id = w.customer_id
             WHERE w.opened_at >= ?
             GROUP BY c.id
             ORDER BY (labour_minor + parts_minor - parts_cost_minor) DESC, c.code
            """,
            (since,),
        )
