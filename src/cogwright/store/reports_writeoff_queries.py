"""Write-off decisions and recoveries over the same dated journal."""

from __future__ import annotations

from cogwright.store.movements import movement_report, projection
from cogwright.store.reports import ReportQueries

_WRITTEN_OFF_INVOICES_SQL = projection("""
SELECT m.number, c.code AS customer_code, b.total_minor, m.amount_minor AS written_off_minor,
       b.outstanding_minor, m.event_due_at AS due_at, m.at AS written_off_at
  FROM movements m JOIN balances b ON b.invoice_id = m.invoice_id
  JOIN customers c ON c.id = m.customer_id WHERE m.kind = 'write-off'
 ORDER BY m.event_due_at IS NULL, m.event_due_at, m.number, m.at, m.id
""")

_WRITE_OFFS_BY_REASON_SQL = projection("""
SELECT reason, count(*) AS write_offs, sum(amount_minor) AS written_off_minor
  FROM movements WHERE kind = 'write-off' GROUP BY reason, currency
 ORDER BY written_off_minor DESC, reason
""")

_RECOVERIES_WITH_DUE_DATES_SQL = projection("""
SELECT id, amount_minor, at AS recovered_at, event_due_at AS due_at, number
  FROM movements WHERE kind = 'recovery' ORDER BY at, id
""")

_WRITE_OFF_NET_SQL = projection("""
SELECT c.code AS customer_code, m.currency,
       sum(kind = 'write-off') AS write_offs, sum(max(loss,0)) AS written_off_minor,
       sum(kind = 'recovery') AS recoveries, sum(max(-loss,0)) AS recovered_minor
  FROM movements m JOIN customers c ON c.id = m.customer_id
 WHERE kind IN ('write-off','recovery') GROUP BY c.id, m.currency
 ORDER BY sum(loss) DESC, c.code
""")

_WRITTEN_OFF_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code, m.currency, s.code AS site_code, s.name AS site_name,
       count(*) AS write_offs, sum(amount_minor) AS written_off_minor,
       max(at) AS last_written_off_at
  FROM movements m JOIN customers c ON c.id = m.customer_id
  JOIN sites s ON s.id = m.site_id
  WHERE kind = 'write-off' GROUP BY s.id, m.currency
 ORDER BY written_off_minor DESC, c.code, s.code
""")

_WRITTEN_OFF_TOTALS_SQL = projection("""
SELECT c.code AS customer_code, m.currency,
       count(*) AS write_offs, sum(amount_minor) AS written_off_minor,
       max(at) AS last_written_off_at
  FROM movements m JOIN customers c ON c.id = m.customer_id
  WHERE kind = 'write-off' GROUP BY c.id, m.currency
 ORDER BY written_off_minor DESC, c.code
""")

_WRITE_OFFS_BY_MONTH_SQL = projection("""
SELECT period AS month, currency, count(*) AS write_offs, sum(amount_minor) AS written_off_minor
  FROM movements WHERE kind = 'write-off' GROUP BY period, currency ORDER BY period DESC, currency
""")

_RECOVERIES_BY_SITE_SQL = projection("""
SELECT c.code AS customer_code, m.currency, s.code AS site_code, s.name AS site_name,
       count(*) AS recoveries, sum(amount_minor) AS recovered_minor,
       max(at) AS last_recovered_at
  FROM movements m JOIN customers c ON c.id = m.customer_id
  JOIN sites s ON s.id = m.site_id
  WHERE kind = 'recovery' GROUP BY s.id, m.currency
 ORDER BY recovered_minor DESC, c.code, s.code
""")

_RECOVERY_TOTALS_SQL = projection("""
SELECT c.code AS customer_code, m.currency,
       count(*) AS recoveries, sum(amount_minor) AS recovered_minor,
       max(at) AS last_recovered_at
  FROM movements m JOIN customers c ON c.id = m.customer_id
  WHERE kind = 'recovery' GROUP BY c.id, m.currency
 ORDER BY recovered_minor DESC, c.code
""")

_RECOVERIES_BY_MONTH_SQL = projection("""
SELECT period AS month, currency, count(*) AS recoveries, sum(amount_minor) AS recovered_minor
  FROM movements WHERE kind = 'recovery' GROUP BY period, currency ORDER BY period DESC, currency
""")


class WriteOffQueries(ReportQueries):
    written_off_invoices = movement_report(_WRITTEN_OFF_INVOICES_SQL)
    write_offs_by_reason = movement_report(_WRITE_OFFS_BY_REASON_SQL)
    recoveries_with_due_dates = movement_report(_RECOVERIES_WITH_DUE_DATES_SQL)
    write_off_net = movement_report(_WRITE_OFF_NET_SQL)
    written_off_by_site = movement_report(_WRITTEN_OFF_BY_SITE_SQL)
    written_off_totals = movement_report(_WRITTEN_OFF_TOTALS_SQL)
    write_offs_by_month = movement_report(_WRITE_OFFS_BY_MONTH_SQL)
    recoveries_by_site = movement_report(_RECOVERIES_BY_SITE_SQL)
    recovery_totals = movement_report(_RECOVERY_TOTALS_SQL)
    recoveries_by_month = movement_report(_RECOVERIES_BY_MONTH_SQL)
