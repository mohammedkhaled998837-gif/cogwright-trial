"""Warranty: what the shop absorbed under warranty or goodwill, and where.

A quotation carries the part of its total the shop gave up, so these read the quotations
rather than the jobs: the money is what was absorbed, and the job only says where.
"""

from __future__ import annotations

from cogwright.store.database import Database
from cogwright.store.statements import statement

_WARRANTY_EXPOSURE_SQL = """
SELECT substr(issued_at, 1, 7) AS month,
       count(*) AS quotations,
       sum(covered_minor) AS covered_minor
  FROM quotations
 WHERE covered_minor > 0 AND issued_at >= ?
 GROUP BY month
 ORDER BY month
"""

_WARRANTY_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(*) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM quotations q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
  JOIN sites s ON s.id = w.site_id
 WHERE q.covered_minor > 0
   AND q.issued_at >= ?
 GROUP BY s.id
 ORDER BY covered_minor DESC, c.code, s.code
"""

_WARRANTY_BY_CUSTOMER_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(*) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM quotations q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN customers c ON c.id = w.customer_id
 WHERE q.covered_minor > 0
   AND q.issued_at >= ?
 GROUP BY c.id
 ORDER BY covered_minor DESC, c.code
"""

_WARRANTY_BY_MODEL_SQL = """
SELECT m.manufacturer AS manufacturer,
       m.model_code AS model_code,
       count(DISTINCT q.id) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM quotations q
  JOIN work_orders w ON w.id = q.work_order_id
  JOIN equipment_units u ON u.id = w.unit_id
  JOIN equipment_models m ON m.id = u.model_id
 WHERE q.covered_minor > 0
   AND q.issued_at >= ?
 GROUP BY m.id
 ORDER BY covered_minor DESC, m.manufacturer, m.model_code
"""

_WARRANTY_BY_DEFECT_SQL = """
SELECT f.defect_code AS defect_code,
       count(DISTINCT q.id) AS quotations,
       sum(q.covered_minor) AS covered_minor
  FROM quotations q
  JOIN intake_findings f ON f.work_order_id = q.work_order_id
 WHERE q.covered_minor > 0
   AND q.issued_at >= ?
 GROUP BY f.defect_code
 ORDER BY covered_minor DESC, f.defect_code
"""


class WarrantyQueries:
    """Read-only aggregates over the work the shop gave away."""

    warranty_exposure = statement(
        _WARRANTY_EXPOSURE_SQL,
        lambda since: (since,),
        "Work absorbed under warranty or goodwill, by month.",
    )

    warranty_by_site = statement(
        _WARRANTY_BY_SITE_SQL,
        lambda since: (since,),
        "Work absorbed under warranty or goodwill, per site.",
    )

    warranty_by_customer = statement(
        _WARRANTY_BY_CUSTOMER_SQL,
        lambda since: (since,),
        "Work absorbed under warranty or goodwill, per account.",
    )

    warranty_by_model = statement(
        _WARRANTY_BY_MODEL_SQL,
        lambda since: (since,),
        "Covered work per machine model, the most expensive model first.",
    )

    warranty_by_defect = statement(
        _WARRANTY_BY_DEFECT_SQL,
        lambda since: (since,),
        "Work absorbed under warranty or goodwill, per fault code.",
    )

    def __init__(self, database: Database) -> None:
        self._database = database
