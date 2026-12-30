"""The shelf: what is on it, what it is worth, and how long it lasts.

These queries answer questions about the parts themselves rather than about the jobs, so
they live together instead of at the end of the reporting module that grew past a thousand
lines.
"""

from __future__ import annotations

import sqlite3

from cogwright.store.database import Database


class StockQueries:
    """Read-only aggregates over the parts on the shelf."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def unbilled_work(self) -> sqlite3.Row | None:
        """Work already done on jobs that have not been invoiced, and what it comes to.

        The shop has spent the labour and taken the parts off the shelf, and none of it is
        on a bill yet. The states are the ones before invoicing: a released job is finished
        and still unbilled until the invoice is written.
        """
        return self._database.query_one(
            """
            SELECT count(DISTINCT w.id) AS jobs,
                   coalesce(sum(labour.minor), 0) AS labour_minor,
                   coalesce(sum(parts.minor), 0) AS parts_minor
              FROM work_orders w
              LEFT JOIN (
                    SELECT l.work_order_id AS work_order_id,
                           sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS minor
                      FROM work_order_labour l
                     GROUP BY l.work_order_id
              ) labour ON labour.work_order_id = w.id
              LEFT JOIN (
                    SELECT p.work_order_id AS work_order_id,
                           sum(p.quantity * p.unit_price_minor) AS minor
                      FROM work_order_parts p
                     GROUP BY p.work_order_id
              ) parts ON parts.work_order_id = w.id
             WHERE w.state IN ('diagnosed', 'quoted', 'approved', 'in_progress',
                               'awaiting_parts', 'inspection', 'on_hold', 'released')
            """
        )

    def cover_by_class(self, *, since: str) -> list[sqlite3.Row]:
        """Months of cover per part class, at the rate the class is leaving the shelf.

        A class is what an order is placed against, so the class is the unit a buyer acts
        on: one bearing running out is an order, and the whole bearing shelf running out is
        a week of fitting nobody can do.
        """
        return self._database.query(
            """
            SELECT p.part_class AS part_class,
                   count(*) AS parts,
                   coalesce(sum(p.stock_on_hand), 0) AS on_hand,
                   coalesce(sum(u.quantity), 0) AS used
              FROM parts p
              LEFT JOIN (
                    SELECT l.part_id AS part_id, sum(l.quantity) AS quantity
                      FROM work_order_parts l
                     WHERE l.recorded_at >= ?
                     GROUP BY l.part_id
              ) u ON u.part_id = p.id
             WHERE p.is_active = 1
             GROUP BY p.part_class
             ORDER BY p.part_class
            """,
            (since,),
        )

    def unbilled_by_state(self) -> list[sqlite3.Row]:
        """Unbilled work split by the state the job is sitting in.

        The total says how much money the floor is holding; the split says where it is
        stuck, which is the difference between a job waiting for parts and one waiting for
        the office to write the bill.
        """
        return self._database.query(
            """
            SELECT w.state AS state,
                   count(DISTINCT w.id) AS jobs,
                   coalesce(sum(labour.minor), 0) AS labour_minor,
                   coalesce(sum(parts.minor), 0) AS parts_minor
              FROM work_orders w
              LEFT JOIN (
                    SELECT l.work_order_id AS work_order_id,
                           sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS minor
                      FROM work_order_labour l
                     GROUP BY l.work_order_id
              ) labour ON labour.work_order_id = w.id
              LEFT JOIN (
                    SELECT p.work_order_id AS work_order_id,
                           sum(p.quantity * p.unit_price_minor) AS minor
                      FROM work_order_parts p
                     GROUP BY p.work_order_id
              ) parts ON parts.work_order_id = w.id
             WHERE w.state IN ('diagnosed', 'quoted', 'approved', 'in_progress',
                               'awaiting_parts', 'inspection', 'on_hold', 'released')
             GROUP BY w.state
             ORDER BY (coalesce(sum(labour.minor), 0) + coalesce(sum(parts.minor), 0)) DESC
            """
        )

    def stock_cover(self, *, since: str, window_days: int) -> list[sqlite3.Row]:
        """How many months the shelf lasts at the rate the part has been leaving it.

        The rate is taken over a window rather than over all history, because a part fitted
        twice a year ago is not moving now. Cover is in months so it reads against the
        ordering lead time the shop already thinks in.
        """
        return self._database.query(
            """
            SELECT p.sku AS sku,
                   p.name AS name,
                   p.stock_on_hand AS on_hand,
                   coalesce(u.quantity, 0) AS used,
                   p.stock_on_hand * p.unit_cost_minor AS value_minor,
                   p.reorder_point AS reorder_point,
                   CAST(? AS REAL) / 30.0 AS window_months
              FROM parts p
              LEFT JOIN (
                    SELECT l.part_id AS part_id, sum(l.quantity) AS quantity
                      FROM work_order_parts l
                     WHERE l.recorded_at >= ?
                     GROUP BY l.part_id
              ) u ON u.part_id = p.id
             WHERE p.is_active = 1
             ORDER BY p.sku
            """,
            (window_days, since),
        )

    def unbilled_by_site(self) -> list[sqlite3.Row]:
        """Unbilled work per site, the site holding the most money first."""
        return self._database.query(
            """
            SELECT s.code AS site_code,
                   s.name AS site_name,
                   count(DISTINCT w.id) AS jobs,
                   coalesce(sum(labour.minor), 0) AS labour_minor,
                   coalesce(sum(parts.minor), 0) AS parts_minor
              FROM work_orders w
              JOIN sites s ON s.id = w.site_id
              LEFT JOIN (
                    SELECT l.work_order_id AS work_order_id,
                           sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS minor
                      FROM work_order_labour l
                     GROUP BY l.work_order_id
              ) labour ON labour.work_order_id = w.id
              LEFT JOIN (
                    SELECT p.work_order_id AS work_order_id,
                           sum(p.quantity * p.unit_price_minor) AS minor
                      FROM work_order_parts p
                     GROUP BY p.work_order_id
              ) parts ON parts.work_order_id = w.id
             WHERE w.state IN ('diagnosed', 'quoted', 'approved', 'in_progress',
                               'awaiting_parts', 'inspection', 'on_hold', 'released')
             GROUP BY s.id
             ORDER BY (coalesce(sum(labour.minor), 0) + coalesce(sum(parts.minor), 0)) DESC
            """
        )

    def unbilled_by_technician(self) -> list[sqlite3.Row]:
        """Unbilled work per technician, the one holding the most labour money first.

        Parts carry no technician, so only the labour is counted here: it is the money the
        person's own hours are worth and nobody has billed yet.
        """
        return self._database.query(
            """
            SELECT l.technician AS technician,
                   count(DISTINCT w.id) AS jobs,
                   sum((l.hours_hundredths * l.rate_minor + 50) / 100) AS labour_minor
              FROM work_orders w
              JOIN work_order_labour l ON l.work_order_id = w.id
             WHERE w.state IN ('diagnosed', 'quoted', 'approved', 'in_progress',
                               'awaiting_parts', 'inspection', 'on_hold', 'released')
             GROUP BY l.technician
             ORDER BY labour_minor DESC, l.technician
            """
        )

    def repeat_faults_by_model(self, *, since: str, within_days: int = 90) -> list[sqlite3.Row]:
        """The machine models whose faults keep coming back, worst rate first.

        The unit view says which machine to replace; the model view says which machine never to
        buy again, which is a decision made once and paid for over years.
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
            SELECT m.manufacturer AS manufacturer,
                   m.model_code AS model_code,
                   count(*) AS findings,
                   sum(CASE WHEN EXISTS (
                         SELECT 1
                           FROM findings b
                           JOIN work_orders wb ON wb.id = b.work_order_id
                           JOIN equipment_units ub ON ub.id = b.unit_id
                          WHERE ub.model_id = u.model_id
                            AND b.defect_code = a.defect_code
                            AND b.work_order_id <> a.work_order_id
                            AND julianday(b.opened_at) > julianday(a.opened_at)
                            AND julianday(b.opened_at) - julianday(a.opened_at) <= ?
                       ) THEN 1 ELSE 0 END) AS repeats
              FROM findings a
              JOIN equipment_units u ON u.id = a.unit_id
              JOIN equipment_models m ON m.id = u.model_id
             GROUP BY m.id
             ORDER BY repeats * 1.0 / count(*) DESC, findings DESC, m.manufacturer, m.model_code
            """,
            (since, within_days),
        )

    def repeat_faults_by_unit(self, *, since: str, within_days: int = 90) -> list[sqlite3.Row]:
        """The units whose faults keep coming back, worst rate first.

        A code says what the shop keeps missing; a unit says which machine keeps coming back,
        which is the difference between a training problem and a machine that should be
        replaced.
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
            SELECT u.serial_number AS serial_number,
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
              JOIN equipment_units u ON u.id = a.unit_id
             GROUP BY a.unit_id
             ORDER BY repeats * 1.0 / count(*) DESC, findings DESC, u.serial_number
            """,
            (since, within_days),
        )
