"""The quality of the work: faults that came back and jobs that had to be redone."""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database
from cogwright.store.reports_time import RELEASED_JOB_SQL


class QualityQueries:
    """The quality of the work: faults that came back and jobs that had to be redone."""

    def repeat_faults(self, *, since: str, within_days: int = 90) -> list[sqlite3.Row]:
        """Fault codes found again on the same unit inside the window, worst rate first.

        A code that keeps coming back is a repair that did not reach the cause, and the
        code itself is what tells the shop where to look. A finding counts as a repeat
        when the same unit carries the same code on a later job inside the window, so two
        different faults on one unit are two findings and not a repeat.
        """
        return self._database.query(
            """
                WITH findings AS (
                    SELECT f.defect_code AS defect_code,
                           f.work_order_id AS work_order_id,
                           w.unit_id AS unit_id,
                           w.opened_at AS opened_at
                      FROM intake_findings f
                      JOIN work_orders w ON w.id = f.work_order_id
                     WHERE w.opened_at >= ?
                )
                SELECT a.defect_code AS defect_code,
                       count(*) AS findings,
                       sum(CASE WHEN EXISTS (
                             SELECT 1
                               FROM findings b
                              WHERE b.unit_id = a.unit_id
                                AND b.defect_code = a.defect_code
                                AND b.work_order_id <> a.work_order_id
                                AND julianday(b.opened_at) > julianday(a.opened_at)
                                AND julianday(b.opened_at) - julianday(a.opened_at) <= ?
                           ) THEN 1 ELSE 0 END) AS repeats
                  FROM findings a
                 GROUP BY a.defect_code
                 ORDER BY repeats * 1.0 / count(*) DESC, findings DESC, a.defect_code
                """,
            (since, within_days),
        )

    def rework_by_technician(self, *, since: str, within_days: int = 30) -> list[sqlite3.Row]:
        """Releases per technician, and how many of those units came back inside the window.

        A job that returns is the one number that says the repair did not hold. The window
        runs from the day the job was released to the day the next job on that unit was
        opened, so a fault reported the following month counts and one that waited a season
        does not.
        """
        return self._database.query(
            f"""
                SELECT l.technician AS technician,
                       count(DISTINCT r.id) AS releases,
                       count(DISTINCT CASE WHEN EXISTS (
                             SELECT 1
                               FROM work_orders n
                              WHERE n.unit_id = r.unit_id
                                AND n.id <> r.id
                                AND julianday(n.opened_at) > julianday(r.released_at)
                                AND julianday(n.opened_at) - julianday(r.released_at) <= ?
                           ) THEN r.id END) AS reworks,
                       avg(CASE WHEN EXISTS (
                             SELECT 1
                               FROM work_orders n
                              WHERE n.unit_id = r.unit_id
                                AND n.id <> r.id
                                AND julianday(n.opened_at) > julianday(r.released_at)
                                AND julianday(n.opened_at) - julianday(r.released_at) <= ?
                           ) THEN (
                             SELECT min(julianday(n.opened_at)) - julianday(r.released_at)
                               FROM work_orders n
                              WHERE n.unit_id = r.unit_id
                                AND n.id <> r.id
                                AND julianday(n.opened_at) > julianday(r.released_at)
                                AND julianday(n.opened_at) - julianday(r.released_at) <= ?
                           ) END) AS average_days_to_return
                  FROM ({RELEASED_JOB_SQL}) r
                  JOIN work_order_labour l ON l.work_order_id = r.id
                 WHERE r.released_at IS NOT NULL
                 GROUP BY l.technician
                 ORDER BY reworks * 1.0 / count(DISTINCT r.id) DESC, releases DESC, l.technician
                """,
            (within_days, within_days, within_days, since),
        )

    def rework_by_site(self, *, since: str, within_days: int = 30) -> list[sqlite3.Row]:
        """Releases per site, and how many of those machines came back inside the window.

        The technician view says whose repair did not hold; this says where. A site whose
        machines keep returning is a site with a condition problem, not a person problem.
        """
        return self._database.query(
            f"""
                SELECT s.code AS site_code,
                       s.name AS site_name,
                       count(DISTINCT r.id) AS releases,
                       count(DISTINCT CASE WHEN EXISTS (
                             SELECT 1
                               FROM work_orders n
                              WHERE n.unit_id = r.unit_id
                                AND n.id <> r.id
                                AND julianday(n.opened_at) > julianday(r.released_at)
                                AND julianday(n.opened_at) - julianday(r.released_at) <= ?
                           ) THEN r.id END) AS reworks,
                       avg(CASE WHEN EXISTS (
                             SELECT 1
                               FROM work_orders n
                              WHERE n.unit_id = r.unit_id
                                AND n.id <> r.id
                                AND julianday(n.opened_at) > julianday(r.released_at)
                                AND julianday(n.opened_at) - julianday(r.released_at) <= ?
                           ) THEN (
                             SELECT min(julianday(n.opened_at)) - julianday(r.released_at)
                               FROM work_orders n
                              WHERE n.unit_id = r.unit_id
                                AND n.id <> r.id
                                AND julianday(n.opened_at) > julianday(r.released_at)
                                AND julianday(n.opened_at) - julianday(r.released_at) <= ?
                           ) END) AS average_days_to_return
                  FROM ({RELEASED_JOB_SQL}) r
                  JOIN work_orders w ON w.id = r.id
                  JOIN sites s ON s.id = w.site_id
                 WHERE r.released_at IS NOT NULL
                 GROUP BY s.id
                 ORDER BY reworks * 1.0 / count(DISTINCT r.id) DESC, releases DESC, s.code
                """,
            (within_days, within_days, within_days, since),
        )

    def __init__(self, database: Database) -> None:
        self._database = database
