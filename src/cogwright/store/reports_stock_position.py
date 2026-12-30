"""The stock position queries: what is on the shelf, what it is worth and what a count found.

Split from the rest of the report queries because these are the only ones that read a balance
as it stands today rather than a movement over a window: a stock figure is a position, and a
count variance is the one movement that adjusts it.
"""

from __future__ import annotations

from cogwright.store.statements import statement, statement_one

_STOCK_POSITION_SQL = """
SELECT sku, name, part_class, stock_on_hand, reorder_point,
       stock_on_hand * unit_cost_minor AS value_minor,
       CASE WHEN stock_on_hand <= reorder_point THEN 1 ELSE 0 END AS below_reorder
  FROM parts
 WHERE is_active = 1
 ORDER BY below_reorder DESC, sku
"""

_STOCK_BY_CLASS_SQL = """
SELECT part_class,
       count(*) AS parts,
       sum(stock_on_hand) AS units,
       coalesce(sum(stock_on_hand * unit_cost_minor), 0) AS value_minor,
       sum(CASE WHEN stock_on_hand <= reorder_point THEN 1 ELSE 0 END) AS low_parts
  FROM parts
 WHERE is_active = 1
 GROUP BY part_class
 ORDER BY value_minor DESC, part_class
"""

_STOCK_VALUE_SQL = """
SELECT count(*) AS parts,
       coalesce(sum(stock_on_hand * unit_cost_minor), 0) AS value_minor
  FROM parts
 WHERE is_active = 1
"""


_TAX_COLLECTED_SQL = """
SELECT coalesce((SELECT sum(i.tax_minor) FROM invoices i
                  WHERE i.issued_at >= ? AND i.state <> 'void'), 0) AS invoiced_minor,
       coalesce((SELECT sum(n.tax_minor) FROM credit_notes n
                  JOIN invoices i ON i.id = n.invoice_id
                 WHERE i.issued_at >= ? AND i.state <> 'void'), 0)
           AS credited_minor
"""

_STOCK_COUNTS_SQL = """
SELECT p.sku, p.name, sc.shelf_before, sc.counted, sc.variance, sc.reason,
       sc.actor, sc.counted_at
  FROM stock_counts sc
  JOIN parts p ON p.id = sc.part_id
 WHERE sc.counted_at >= ?
 ORDER BY sc.counted_at, sc.id
"""

_STOCK_COUNTS_BY_MONTH_SQL = """
SELECT substr(sc.counted_at, 1, 7) AS month,
       count(*) AS counts,
       sum(CASE WHEN sc.variance <> 0 THEN 1 ELSE 0 END) AS variances,
       sum(CASE WHEN sc.variance < 0 THEN -sc.variance ELSE 0 END) AS short_units,
       sum(CASE WHEN sc.variance > 0 THEN sc.variance ELSE 0 END) AS over_units
  FROM stock_counts sc
 WHERE sc.counted_at >= ?
 GROUP BY month
 ORDER BY month DESC
"""

_STOCK_COUNT_VARIANCES_SQL = """
SELECT p.part_class,
       count(*) AS counts,
       sum(CASE WHEN sc.variance <> 0 THEN 1 ELSE 0 END) AS variances,
       sum(sc.variance) AS units_lost,
       sum(CASE WHEN sc.variance < 0 THEN -sc.variance ELSE 0 END) AS short,
       sum(CASE WHEN sc.variance > 0 THEN sc.variance ELSE 0 END) AS over
  FROM stock_counts sc
  JOIN parts p ON p.id = sc.part_id
 WHERE sc.counted_at >= ?
 GROUP BY p.part_class
 ORDER BY units_lost ASC, p.part_class
"""


class StockPositionQueries:
    """Read-only aggregates over the shelf, its value and the counts taken of it."""

    stock_position = statement(
        _STOCK_POSITION_SQL,
        lambda: (),
        "Every part with its value at cost and whether it is below the reorder point.",
    )

    stock_by_class = statement(
        _STOCK_BY_CLASS_SQL,
        lambda: (),
        "The shelf added up by part class: how many parts, how many units, what it is worth.",
    )

    stock_value = statement_one(_STOCK_VALUE_SQL, lambda: (), "stock value")

    tax_collected = statement_one(
        _TAX_COLLECTED_SQL,
        lambda since: (
            since,
            since,
        ),
        "Tax invoiced and tax given back by credit notes, since an instant.",
    )

    stock_counts = statement(
        _STOCK_COUNTS_SQL,
        lambda since: (since,),
        "Every count recorded since an instant, with the part it was taken on.",
    )

    stock_counts_by_month = statement(
        _STOCK_COUNTS_BY_MONTH_SQL,
        lambda since: (since,),
        "Counts taken each month, and how many of them found a difference.",
    )

    stock_count_variances = statement(
        _STOCK_COUNT_VARIANCES_SQL,
        lambda since: (since,),
        "Counts that found a difference, added up by part class.",
    )
