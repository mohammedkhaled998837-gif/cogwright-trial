"""What is on the floor, where it came from, and how long each state holds it."""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database
from cogwright.store.statements import statement, statement_one, windowed

_WORK_IN_PROGRESS_SQL = """
SELECT w.number, w.state, w.priority, w.opened_at, w.customer_id, w.unit_id,
       c.code AS customer_code, u.serial_number,
       CAST(julianday(?) - julianday(w.opened_at) AS INTEGER) AS days_open
  FROM work_orders w
  JOIN customers c ON c.id = w.customer_id
  JOIN equipment_units u ON u.id = w.unit_id
 WHERE w.state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                   'in_progress', 'awaiting_parts', 'inspection', 'released',
                   'invoiced', 'on_hold')
 ORDER BY w.opened_at
"""

_WIP_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS jobs,
       max(CAST(julianday(?) - julianday(w.opened_at) AS INTEGER)) AS oldest_days,
       sum(CASE WHEN w.state = 'awaiting_parts' THEN 1 ELSE 0 END) AS waiting_on_parts
  FROM work_orders w
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE w.state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                   'in_progress', 'awaiting_parts', 'inspection', 'released',
                   'invoiced', 'on_hold')
 GROUP BY s.id
 ORDER BY oldest_days DESC, jobs DESC, c.code, s.code
"""

_WIP_BY_TECHNICIAN_SQL = """
SELECT l.technician AS technician,
       count(DISTINCT w.id) AS jobs,
       sum(l.hours_hundredths) AS hours_hundredths,
       max(CAST(julianday(?) - julianday(w.opened_at) AS INTEGER)) AS oldest_days,
       count(DISTINCT CASE WHEN w.state = 'awaiting_parts' THEN w.id END) AS waiting_on_parts
  FROM work_orders w
  JOIN work_order_labour l ON l.work_order_id = w.id
 WHERE w.state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                   'in_progress', 'awaiting_parts', 'inspection', 'released',
                   'invoiced', 'on_hold')
 GROUP BY l.technician
 ORDER BY oldest_days DESC, jobs DESC, l.technician
"""
_WIP_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS jobs,
       max(CAST(julianday(?) - julianday(w.opened_at) AS INTEGER)) AS oldest_days,
       sum(CASE WHEN w.state = 'awaiting_parts' THEN 1 ELSE 0 END) AS waiting_on_parts
  FROM work_orders w
  JOIN customers c ON c.id = w.customer_id
 WHERE w.state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                   'in_progress', 'awaiting_parts', 'inspection', 'released',
                   'invoiced', 'on_hold')
 GROUP BY c.id
 ORDER BY oldest_days DESC, jobs DESC, c.code
"""

_STATE_COUNTS_SQL = """
SELECT state, count(*) AS total FROM work_orders GROUP BY state ORDER BY state
"""

_STATE_COUNTS_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       w.state AS state,
       count(*) AS total
  FROM work_orders w
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 GROUP BY s.id, w.state
 ORDER BY c.code, s.code, w.state
"""

_JOBS_OPENED_SQL = """
SELECT count(*) AS jobs,
       sum(CASE WHEN priority IN ('high', 'emergency') THEN 1 ELSE 0 END) AS urgent
  FROM work_orders
 WHERE opened_at >= ?
"""

_STATE_COUNTS_BY_PRIORITY_SQL = """
SELECT state, priority, count(*) AS total
  FROM work_orders
 GROUP BY state, priority
 ORDER BY state, priority
"""

_INTAKE_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS jobs,
       sum(CASE WHEN w.priority IN ('high', 'emergency') THEN 1 ELSE 0 END) AS urgent
  FROM work_orders w
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
{where}
 GROUP BY s.id
 ORDER BY jobs DESC, c.code, s.code
"""


class ThroughputQueries:
    """What is on the floor, where it came from, and how long each state holds it."""

    def cycle_by_state(self) -> list[sqlite3.Row]:
        """How long a job sits in each state before it moves on, longest first.

        Turnaround says how long a job took end to end and is silent about which stage held
        it. Every move is in the audit trail with the state it moved to, so the time between
        one move and the next is the time that state cost.
        """
        return self._database.query(
            """
                WITH moves AS (
                    SELECT a.entity_id AS order_id,
                           a.at AS at,
                           json_extract(a.payload, '$.to') AS state
                      FROM audit_log a
                     WHERE a.entity = 'work_order'
                       AND a.action = 'work_order.transition'
                ), spans AS (
                    SELECT state,
                           at,
                           lead(at) OVER (PARTITION BY order_id ORDER BY at) AS next_at
                      FROM moves
                )
                SELECT state,
                       count(*) AS visits,
                       avg(julianday(next_at) - julianday(at)) AS average_days,
                       max(julianday(next_at) - julianday(at)) AS worst_days
                  FROM spans
                 WHERE next_at IS NOT NULL
                 GROUP BY state
                 ORDER BY average_days DESC, state
                """
        )

    work_in_progress = statement(
        _WORK_IN_PROGRESS_SQL,
        lambda now: (now,),
        "Open jobs with the day they opened, oldest first.",
    )

    wip_by_site = statement(
        _WIP_BY_SITE_SQL,
        lambda now: (now,),
        "Open jobs added up per site, the site waiting longest first.",
    )

    wip_by_customer = statement(
        _WIP_BY_CUSTOMER_SQL,
        lambda now: (now,),
        "Open jobs added up per account, with the oldest one's age and the parts waiting.",
    )

    wip_by_technician = statement(
        _WIP_BY_TECHNICIAN_SQL,
        lambda now: (now,),
        "Open jobs per technician, with the hours they have put into them.",
    )

    state_counts = statement(_STATE_COUNTS_SQL, lambda: (), "state counts")

    intake_by_site = windowed(
        _INTAKE_BY_SITE_SQL,
        "w.opened_at",
        lambda since=None, until=None: (since, until),
        "How many jobs came in at each site, and how many of them came in urgent.",
    )

    state_counts_by_site = statement(
        _STATE_COUNTS_BY_SITE_SQL,
        lambda: (),
        "How many jobs sit in each state at each site, so the queue has an address.",
    )

    jobs_opened = statement_one(
        _JOBS_OPENED_SQL,
        lambda since: (since,),
        "How many jobs were opened since an instant, and how many of them came in urgent.",
    )

    def intake_by_month(self, *, since: str | None, until: str | None) -> list[sqlite3.Row]:
        """How many jobs came in each month, and how many of them came in urgent.

        Counted by the month the job was taken in, which is the month the shop spent the time
        on it. The window is half open at the top so a close of one month does not borrow the
        first day of the next.
        """
        clauses = []
        params: list[str] = []
        if since is not None:
            clauses.append("opened_at >= ?")
            params.append(since)
        if until is not None:
            clauses.append("opened_at < ?")
            params.append(until)
        where = "" if not clauses else " WHERE " + " AND ".join(clauses)
        # The fragment is built from two fixed clauses, never from caller input.
        return self._database.query(
            f"""
                SELECT substr(opened_at, 1, 7) AS month,
                       count(*) AS jobs,
                       sum(CASE WHEN priority IN ('high', 'emergency') THEN 1 ELSE 0 END) AS urgent
                  FROM work_orders
                {where}
                 GROUP BY month
                 ORDER BY month DESC
                """,
            tuple(params),
        )

    state_counts_by_priority = statement(
        _STATE_COUNTS_BY_PRIORITY_SQL,
        lambda: (),
        "How many jobs sit in each state, split by the priority they were opened at.",
    )

    def __init__(self, database: Database) -> None:
        self._database = database
