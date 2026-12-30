"""How long work takes and how long the money takes, both read from one released-job subquery."""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database
from cogwright.store.statements import statement, statement_one

_TURNAROUND_SQL = """
SELECT count(*) AS jobs,
       avg(julianday(released_at) - julianday(opened_at)) AS average_days,
       max(julianday(released_at) - julianday(opened_at)) AS worst_days
  FROM (
        SELECT w.opened_at,
               (SELECT min(a.at)
                  FROM audit_log a
                 WHERE a.entity = 'work_order'
                   AND a.entity_id = w.id
                   AND a.action = 'work_order.transition'
                   AND a.payload LIKE '%"to":"released"%') AS released_at
          FROM work_orders w
         WHERE w.opened_at >= ?
       )
 WHERE released_at IS NOT NULL
"""

RELEASED_JOB_SQL = """
        SELECT w.id,
               w.unit_id,
               w.opened_at,
               w.customer_id,
               (SELECT min(a.at)
                  FROM audit_log a
                 WHERE a.entity = 'work_order'
                   AND a.entity_id = w.id
                   AND a.action = 'work_order.transition'
                   AND a.payload LIKE '%"to":"released"%') AS released_at
          FROM work_orders w
         WHERE w.opened_at >= ?
    """

_TURNAROUND_BY_CUSTOMER_SQL = (
    r"""SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS jobs,
       avg(julianday(r.released_at) - julianday(r.opened_at)) AS average_days,
       max(julianday(r.released_at) - julianday(r.opened_at)) AS worst_days
  FROM ("""
    + RELEASED_JOB_SQL
    + r""") r
  JOIN customers c ON c.id = r.customer_id
 WHERE r.released_at IS NOT NULL
 GROUP BY c.id
 ORDER BY average_days DESC, c.code"""
)

_TURNAROUND_BY_SITE_SQL = (
    r"""SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS jobs,
       avg(julianday(r.released_at) - julianday(r.opened_at)) AS average_days,
       max(julianday(r.released_at) - julianday(r.opened_at)) AS worst_days
  FROM ("""
    + RELEASED_JOB_SQL
    + r""") r
  JOIN work_orders w ON w.id = r.id
  JOIN customers c ON c.id = r.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE r.released_at IS NOT NULL
 GROUP BY s.id
 ORDER BY average_days DESC, c.code, s.code"""
)

_TURNAROUND_BY_TECHNICIAN_SQL = (
    r"""SELECT l.technician AS technician,
       count(DISTINCT r.id) AS jobs,
       avg(julianday(r.released_at) - julianday(r.opened_at)) AS average_days,
       max(julianday(r.released_at) - julianday(r.opened_at)) AS worst_days
  FROM ("""
    + RELEASED_JOB_SQL
    + r""") r
  JOIN work_order_labour l ON l.work_order_id = r.id
 WHERE r.released_at IS NOT NULL
 GROUP BY l.technician
 ORDER BY average_days DESC, l.technician"""
)

_TURNAROUND_BY_MONTH_SQL = (
    r"""SELECT substr(r.released_at, 1, 7) AS month,
       count(*) AS jobs,
       avg(julianday(r.released_at) - julianday(r.opened_at)) AS average_days,
       max(julianday(r.released_at) - julianday(r.opened_at)) AS worst_days
  FROM ("""
    + RELEASED_JOB_SQL
    + r""") r
 WHERE r.released_at IS NOT NULL
 GROUP BY month
 ORDER BY month DESC"""
)


class TimeQueries:
    """How long work takes, and how long the money takes.

    Both read from the same released-job subquery, so a release means one thing.
    """

    def collection_days_by_customer(self, *, since: str) -> list[sqlite3.Row]:
        """How long each account takes to pay, the slowest first.

        The shop average hides the account that pays in ninety days and the one that pays in
        nine, and it is the first that decides whether a credit line is worth keeping open.
        """
        return self._database.query(
            """
                SELECT c.code AS customer_code,
                       c.name AS customer_name,
                       count(*) AS paid_invoices,
                       avg(julianday(first_paid_at) - julianday(issued_at)) AS average_days,
                       max(julianday(first_paid_at) - julianday(issued_at)) AS worst_days
                  FROM (
                        SELECT i.id AS id,
                               w.customer_id AS customer_id,
                               i.issued_at AS issued_at,
                               (SELECT min(p.paid_at)
                                  FROM invoice_payments p
                                 WHERE p.invoice_id = i.id) AS first_paid_at
                          FROM invoices i
                          JOIN work_orders w ON w.id = i.work_order_id
                         WHERE i.issued_at >= ?
                  ) paid
                  JOIN customers c ON c.id = paid.customer_id
                 WHERE first_paid_at IS NOT NULL
                 GROUP BY c.id
                 ORDER BY average_days DESC, c.code
                """,
            (since,),
        )

    def collection_days(self, *, since: str) -> sqlite3.Row | None:
        """How long the shop waits for its money, from the day the bill went out.

        The first payment is the one measured: an invoice paid in two goes still took the
        same time to start coming in, and averaging the payments would count the second one
        as if the shop had been waiting for it twice.
        """
        return self._database.query_one(
            """
                SELECT count(*) AS paid_invoices,
                       avg(julianday(first_paid_at) - julianday(issued_at)) AS average_days,
                       max(julianday(first_paid_at) - julianday(issued_at)) AS worst_days
                  FROM (
                        SELECT i.id AS id,
                               i.issued_at AS issued_at,
                               (SELECT min(p.paid_at)
                                  FROM invoice_payments p
                                 WHERE p.invoice_id = i.id) AS first_paid_at
                          FROM invoices i
                         WHERE i.issued_at >= ?
                  )
                 WHERE first_paid_at IS NOT NULL
                """,
            (since,),
        )

    def collection_days_by_month(self, *, since: str) -> list[sqlite3.Row]:
        """How long the shop waited to be paid, month by month, from the day each bill went out.

        The month is the month the bill was issued in, so a slow month cannot be blamed on the
        month the money happened to arrive. The shop average answers whether the money is slow;
        this answers whether it is getting slower.
        """
        return self._database.query(
            """
                SELECT substr(issued_at, 1, 7) AS month,
                       count(*) AS paid_invoices,
                       avg(julianday(first_paid_at) - julianday(issued_at)) AS average_days,
                       max(julianday(first_paid_at) - julianday(issued_at)) AS worst_days
                  FROM (
                        SELECT i.id AS id,
                               i.issued_at AS issued_at,
                               (SELECT min(p.paid_at)
                                  FROM invoice_payments p
                                 WHERE p.invoice_id = i.id) AS first_paid_at
                          FROM invoices i
                         WHERE i.issued_at >= ?
                  )
                 WHERE first_paid_at IS NOT NULL
                 GROUP BY month
                 ORDER BY month DESC
                """,
            (since,),
        )

    turnaround = statement_one(
        _TURNAROUND_SQL,
        lambda since: (since,),
        "Average and worst days from opening to release, over jobs opened since `since`.",
    )

    RELEASED_JOB = RELEASED_JOB_SQL

    turnaround_by_customer = statement(
        _TURNAROUND_BY_CUSTOMER_SQL,
        lambda since: (since,),
        "Average and worst days from opening to release, per account, slowest first.",
    )

    turnaround_by_site = statement(
        _TURNAROUND_BY_SITE_SQL,
        lambda since: (since,),
        "Average and worst days from opening to release, per site the job was opened for.",
    )

    turnaround_by_technician = statement(
        _TURNAROUND_BY_TECHNICIAN_SQL,
        lambda since: (since,),
        "Average and worst days from opening to release, per technician who worked the job.",
    )

    turnaround_by_month = statement(
        _TURNAROUND_BY_MONTH_SQL,
        lambda since: (since,),
        "Average and worst days from opening to release, by the month the job was released.",
    )

    def __init__(self, database: Database) -> None:
        self._database = database
