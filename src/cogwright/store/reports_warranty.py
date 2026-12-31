"""Warranty: what the shop absorbed under warranty or goodwill, and where.

A quotation carries the part of its total the shop gave up, so these read the quotations
rather than the jobs: the money is what was absorbed, and the job only says where.
"""

from __future__ import annotations

from cogwright.store.database import Database
from cogwright.store.movements import movement_report, projection

_WARRANTY_EXPOSURE_SQL = projection("""
SELECT month,
       sum(priced) AS quotations,
       sum(covered_minor) AS covered_minor
  FROM pricing
 WHERE covered_minor <> 0
 GROUP BY month
 ORDER BY month
""")

_WARRANTY_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       sum(priced) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM pricing q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE q.covered_minor <> 0
 GROUP BY s.id
 ORDER BY covered_minor DESC, c.code, s.code
""")

_WARRANTY_BY_CUSTOMER_SQL = projection("""
SELECT c.code AS customer_code,
       c.name AS customer_name,
       sum(priced) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM pricing q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE q.covered_minor <> 0
 GROUP BY c.id
 ORDER BY covered_minor DESC, c.code
""")

_WARRANTY_BY_MODEL_SQL = projection("""
SELECT m.manufacturer AS manufacturer,
       m.model_code AS model_code,
       sum(priced) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM pricing q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN equipment_units u ON u.id = w.unit_id
  JOIN equipment_models m ON m.id = u.model_id
 WHERE q.covered_minor <> 0
 GROUP BY m.id
 ORDER BY covered_minor DESC, m.manufacturer, m.model_code
""")

_WARRANTY_BY_DEFECT_SQL = projection("""
SELECT f.defect_code AS defect_code,
       sum(priced) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM pricing q
  JOIN (SELECT DISTINCT work_order_id,defect_code FROM intake_findings) f
    ON f.work_order_id = q.work_order_id
 WHERE q.covered_minor <> 0
 GROUP BY f.defect_code
 ORDER BY covered_minor DESC, f.defect_code
""")


class WarrantyQueries:
    """Read-only aggregates over the work the shop gave away."""

    warranty_exposure = movement_report(_WARRANTY_EXPOSURE_SQL)

    warranty_by_site = movement_report(_WARRANTY_BY_SITE_SQL)

    warranty_by_customer = movement_report(_WARRANTY_BY_CUSTOMER_SQL)

    warranty_by_model = movement_report(_WARRANTY_BY_MODEL_SQL)

    warranty_by_defect = movement_report(_WARRANTY_BY_DEFECT_SQL)

    def __init__(self, database: Database) -> None:
        self._database = database
