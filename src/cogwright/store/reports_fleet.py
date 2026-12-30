"""The fleet and the accounts: what is in the field, what is due, and who it belongs to."""

from __future__ import annotations

from cogwright.store.database import Database
from cogwright.store.statements import statement

_CUSTOMER_SCORECARDS_SQL = """
SELECT c.code AS customer_code,
       c.name AS customer_name,
       count(DISTINCT w.id) AS jobs,
       count(DISTINCT CASE WHEN w.state NOT IN ('released', 'invoiced', 'closed',
                                                'cancelled')
                           THEN w.id END) AS open_jobs,
       coalesce(sum(DISTINCT CASE WHEN i.state NOT IN ('draft', 'void')
                                  THEN i.total_minor END), 0) AS invoiced_minor,
       coalesce(sum(DISTINCT CASE WHEN i.state NOT IN ('draft', 'void')
                                  THEN i.total_minor - i.paid_minor END), 0)
           AS owed_minor,
       max(w.opened_at) AS last_job_at
  FROM customers c
  LEFT JOIN work_orders w ON w.customer_id = c.id
  LEFT JOIN invoices i ON i.work_order_id = w.id
 GROUP BY c.id
 ORDER BY invoiced_minor DESC, c.code
"""

_ACCOUNTS_BY_MONTH_SQL = """
SELECT substr(c.created_at, 1, 7) AS month,
       count(*) AS accounts,
       sum(CASE WHEN EXISTS (
               SELECT 1
                 FROM work_orders w
                 JOIN invoices i ON i.work_order_id = w.id
                WHERE w.customer_id = c.id
                  AND i.state NOT IN ('draft', 'void')
                  AND substr(coalesce(i.issued_at, i.created_at), 1, 7)
                      = substr(c.created_at, 1, 7)
           ) THEN 1 ELSE 0 END) AS billed
  FROM customers c
 GROUP BY month
 ORDER BY month DESC
"""

_WORK_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(DISTINCT w.id) AS jobs,
       count(DISTINCT CASE WHEN w.state NOT IN ('released', 'invoiced', 'closed',
                                                'cancelled')
                           THEN w.id END) AS open_jobs,
       coalesce(sum(DISTINCT CASE WHEN i.state NOT IN ('draft', 'void')
                                  THEN i.total_minor END), 0) AS invoiced_minor
  FROM sites s
  JOIN customers c ON c.id = s.customer_id
  LEFT JOIN work_orders w ON w.site_id = s.id
  LEFT JOIN invoices i ON i.work_order_id = w.id
 GROUP BY s.id
 ORDER BY invoiced_minor DESC, c.code, s.code
"""

_FLEET_BY_STATUS_SQL = """
SELECT u.status AS status,
       count(*) AS units,
       count(DISTINCT u.site_id) AS sites
  FROM equipment_units u
 GROUP BY u.status
 ORDER BY units DESC, u.status
"""

_FLEET_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       s.name AS site_name,
       count(DISTINCT u.id) AS units,
       count(DISTINCT CASE WHEN u.status = 'in_service' THEN u.id END) AS in_service,
       count(DISTINCT w.id) AS jobs,
       coalesce(sum(DISTINCT CASE WHEN i.state NOT IN ('draft', 'void')
                                  THEN i.total_minor END), 0) AS invoiced_minor
  FROM sites s
  JOIN customers c ON c.id = s.customer_id
  LEFT JOIN equipment_units u ON u.site_id = s.id
  LEFT JOIN work_orders w ON w.unit_id = u.id
  LEFT JOIN invoices i ON i.work_order_id = w.id
 GROUP BY s.id
 ORDER BY units DESC, c.code, s.code
"""

_FLEET_BY_MODEL_SQL = """
SELECT m.manufacturer AS manufacturer,
       m.model_code AS model_code,
       count(DISTINCT u.id) AS units,
       count(DISTINCT CASE WHEN u.status = 'in_service' THEN u.id END) AS in_service,
       count(DISTINCT w.id) AS jobs,
       coalesce(sum(DISTINCT CASE WHEN i.state NOT IN ('draft', 'void')
                                  THEN i.total_minor END), 0) AS invoiced_minor
  FROM equipment_models m
  LEFT JOIN equipment_units u ON u.model_id = m.id
  LEFT JOIN work_orders w ON w.unit_id = u.id
  LEFT JOIN invoices i ON i.work_order_id = w.id
 GROUP BY m.id
 ORDER BY units DESC, m.manufacturer, m.model_code
"""

_MAINTENANCE_DUE_SQL = """
SELECT u.serial_number,
       u.tag,
       c.code AS customer_code,
       u.running_hundredths_hours,
       m.service_interval_hundredths_hours,
       ((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
           * m.service_interval_hundredths_hours AS due_hundredths_hours
  FROM equipment_units u
  JOIN equipment_models m ON m.id = u.model_id
  JOIN sites s ON s.id = u.site_id
  JOIN customers c ON c.id = s.customer_id
 WHERE u.status <> 'scrapped'
   AND (
        ((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
            * m.service_interval_hundredths_hours - u.running_hundredths_hours
       ) <= ?
 ORDER BY due_hundredths_hours - u.running_hundredths_hours
"""

_MAINTENANCE_BY_MODEL_SQL = """
SELECT m.manufacturer AS manufacturer,
       m.model_code AS model_code,
       count(*) AS units,
       min(((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
           * m.service_interval_hundredths_hours - u.running_hundredths_hours)
           AS soonest_hundredths
  FROM equipment_units u
  JOIN equipment_models m ON m.id = u.model_id
 WHERE u.status <> 'scrapped'
   AND (
        ((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
            * m.service_interval_hundredths_hours - u.running_hundredths_hours
       ) <= ?
 GROUP BY m.id
 ORDER BY soonest_hundredths, m.manufacturer, m.model_code
"""
_MAINTENANCE_BY_SITE_SQL = """
SELECT c.code AS customer_code,
       s.code AS site_code,
       count(*) AS units,
       min(((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
           * m.service_interval_hundredths_hours - u.running_hundredths_hours)
           AS soonest_hundredths
  FROM equipment_units u
  JOIN equipment_models m ON m.id = u.model_id
  JOIN sites s ON s.id = u.site_id
  JOIN customers c ON c.id = s.customer_id
 WHERE u.status <> 'scrapped'
   AND (
        ((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
            * m.service_interval_hundredths_hours - u.running_hundredths_hours
       ) <= ?
 GROUP BY s.id
 ORDER BY soonest_hundredths, c.code, s.code
"""


class FleetQueries:
    """The fleet and the accounts: what is in the field, what is due, and who it belongs to."""

    customer_scorecards = statement(
        _CUSTOMER_SCORECARDS_SQL,
        lambda: (),
        "One line per account: the work it brought, what is still open, what it was billed.",
    )

    accounts_by_month = statement(
        _ACCOUNTS_BY_MONTH_SQL,
        lambda: (),
        "Accounts opened each month, and how many of them were billed in that same month.",
    )

    work_by_site = statement(
        _WORK_BY_SITE_SQL,
        lambda: (),
        "The work and the money on each site the shop serves, biggest first.",
    )

    fleet_by_status = statement(
        _FLEET_BY_STATUS_SQL,
        lambda: (),
        "How many machines sit in each status, with how many sites they are spread over.",
    )

    fleet_by_site = statement(
        _FLEET_BY_SITE_SQL,
        lambda: (),
        "The machines at each site, with the work and the money on them.",
    )

    fleet_by_model = statement(
        _FLEET_BY_MODEL_SQL,
        lambda: (),
        "The machines the shop looks after, per model, with the work and the money on them.",
    )

    maintenance_due = statement(
        _MAINTENANCE_DUE_SQL,
        lambda within_hundredths: (within_hundredths,),
        "Units whose next service point falls within the given running hours.",
    )

    maintenance_by_model = statement(
        _MAINTENANCE_BY_MODEL_SQL,
        lambda within_hundredths: (within_hundredths,),
        "Units coming due for a service, added up by the model they are.",
    )

    maintenance_by_site = statement(
        _MAINTENANCE_BY_SITE_SQL,
        lambda within_hundredths: (within_hundredths,),
        "Units coming due for a service, added up by the site they stand on.",
    )

    def __init__(self, database: Database) -> None:
        self._database = database
