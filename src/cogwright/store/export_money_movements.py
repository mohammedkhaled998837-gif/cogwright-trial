"""The money export queries, one per trail: the SQL behind each exported figure."""

from __future__ import annotations

MONEY_QUERIES: dict[str, str] = {
    "payments": """
        SELECT i.number AS invoice_number, c.code AS customer_code, p.paid_at,
               printf('%.2f', p.amount_minor / 100.0) AS amount, p.actor
          FROM invoice_payments p
          JOIN invoices i ON i.id = p.invoice_id
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY p.paid_at, p.id
    """,
    "credit-notes": """
        SELECT i.number AS invoice_number, c.code AS customer_code, n.credited_at,
               printf('%.2f', n.amount_minor / 100.0) AS amount,
               printf('%.2f', n.tax_minor / 100.0) AS tax, n.reason, n.actor
          FROM credit_notes n
          JOIN invoices i ON i.id = n.invoice_id
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY n.credited_at, n.id
    """,
    "write-offs": """
        SELECT i.number AS invoice_number, c.code AS customer_code, x.written_off_at,
               printf('%.2f', x.amount_minor / 100.0) AS amount, x.reason, x.actor
          FROM invoice_write_offs x
          JOIN invoices i ON i.id = x.invoice_id
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY x.written_off_at, x.id
    """,
    "refunds": """
        SELECT i.number AS invoice_number, c.code AS customer_code, f.refunded_at,
               printf('%.2f', f.amount_minor / 100.0) AS amount, f.reason, f.actor
          FROM invoice_refunds f
          JOIN invoices i ON i.id = f.invoice_id
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY f.refunded_at, f.id
    """,
    "credit": """
        SELECT c.code AS customer_code,
               c.name AS customer_name,
               c.currency,
               printf('%.2f', c.credit_limit_minor / 100.0) AS credit_limit,
               printf('%.2f', coalesce((SELECT sum(b.outstanding_minor)
                                          FROM invoice_balances b
                                         WHERE b.customer_id = c.id
                                           AND b.state IN ('issued', 'part_paid')
                                           AND b.outstanding_minor > 0), 0) / 100.0)
                   AS open_balance,
               printf('%.2f', (c.credit_limit_minor
                               - coalesce((SELECT sum(b.outstanding_minor)
                                             FROM invoice_balances b
                                            WHERE b.customer_id = c.id
                                              AND b.state IN ('issued', 'part_paid')
                                              AND b.outstanding_minor > 0), 0)) / 100.0)
                   AS headroom,
               (SELECT count(*) FROM invoice_balances b
                 WHERE b.customer_id = c.id
                   AND b.state IN ('issued', 'part_paid')
                   AND b.outstanding_minor > 0) AS open_invoices
          FROM customers c
         WHERE c.credit_limit_minor IS NOT NULL
         ORDER BY headroom, c.code
    """,
    "recoveries": """
        SELECT i.number AS invoice_number, c.code AS customer_code, r.recovered_at,
               printf('%.2f', r.amount_minor / 100.0) AS amount, r.actor
          FROM invoice_recoveries r
          JOIN invoices i ON i.id = r.invoice_id
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY r.recovered_at, r.id
    """,
    "refund-reasons": """
        SELECT f.reason,
               count(*) AS refunds,
               printf('%.2f', sum(f.amount_minor) / 100.0) AS refunded,
               max(f.refunded_at) AS last_refunded_at
          FROM invoice_refunds f
         GROUP BY f.reason
         ORDER BY sum(f.amount_minor) DESC, f.reason
    """,
    "write-off-months": """
        SELECT substr(w.written_off_at, 1, 7) AS month, w.currency,
               count(*) AS write_offs,
               printf('%.2f', sum(w.amount_minor) / 100.0) AS written_off
          FROM invoice_write_offs w
         GROUP BY month, w.currency
         ORDER BY month, w.currency
    """,
    "recovery-months": """
        SELECT substr(r.recovered_at, 1, 7) AS month, r.currency,
               count(*) AS recoveries,
               printf('%.2f', sum(r.amount_minor) / 100.0) AS recovered
          FROM invoice_recoveries r
         GROUP BY month, r.currency
         ORDER BY month, r.currency
    """,
    "book-months": """
        WITH given_up AS (
            SELECT substr(w.written_off_at, 1, 7) AS month, w.currency,
                   count(*) AS write_offs, sum(w.amount_minor) AS written_off_minor
              FROM invoice_write_offs w
             GROUP BY month, w.currency
        ), back AS (
            SELECT substr(r.recovered_at, 1, 7) AS month, r.currency,
                   count(*) AS recoveries, sum(r.amount_minor) AS recovered_minor
              FROM invoice_recoveries r
             GROUP BY month, r.currency
        ), months AS (
            SELECT month, currency FROM given_up
            UNION
            SELECT month, currency FROM back
        )
        SELECT m.month, m.currency,
               coalesce(g.write_offs, 0) AS write_offs,
               printf('%.2f', coalesce(g.written_off_minor, 0) / 100.0) AS written_off,
               coalesce(b.recoveries, 0) AS recoveries,
               printf('%.2f', coalesce(b.recovered_minor, 0) / 100.0) AS recovered,
               printf('%.2f', (coalesce(g.written_off_minor, 0)
                               - coalesce(b.recovered_minor, 0)) / 100.0) AS net
          FROM months m
          LEFT JOIN given_up g ON g.month = m.month AND g.currency = m.currency
          LEFT JOIN back b ON b.month = m.month AND b.currency = m.currency
         ORDER BY m.month, m.currency
    """,
    "cash-weeks": """
        WITH taken AS (
            SELECT date(p.paid_at, 'weekday 0', '-6 days') AS week, p.currency,
                   count(*) AS receipts, sum(p.amount_minor) AS received_minor
              FROM invoice_payments p
             GROUP BY week, p.currency
        ), returned AS (
            SELECT date(f.refunded_at, 'weekday 0', '-6 days') AS week, f.currency,
                   count(*) AS refunds, sum(f.amount_minor) AS refunded_minor
              FROM invoice_refunds f
             GROUP BY week, f.currency
        ), weeks AS (
            SELECT week, currency FROM taken
            UNION
            SELECT week, currency FROM returned
        )
        SELECT w.week, w.currency,
               coalesce(t.receipts, 0) AS receipts,
               printf('%.2f', coalesce(t.received_minor, 0) / 100.0) AS received,
               coalesce(r.refunds, 0) AS refunds,
               printf('%.2f', coalesce(r.refunded_minor, 0) / 100.0) AS refunded,
               printf('%.2f', (coalesce(t.received_minor, 0)
                               - coalesce(r.refunded_minor, 0)) / 100.0) AS net
          FROM weeks w
          LEFT JOIN taken t ON t.week = w.week AND t.currency = w.currency
          LEFT JOIN returned r ON r.week = w.week AND r.currency = w.currency
         ORDER BY w.week, w.currency
    """,
    "revenue-quarters": """
        SELECT printf('%s-Q%d', substr(i.issued_at, 1, 4),
                      ((CAST(substr(i.issued_at, 6, 2) AS INTEGER) - 1) / 3) + 1) AS quarter,
               i.currency,
               count(*) AS invoices,
               printf('%.2f', sum(i.total_minor) / 100.0) AS invoiced,
               printf('%.2f', sum(i.tax_minor) / 100.0) AS tax,
               printf('%.2f', (sum(i.total_minor) - sum(i.tax_minor)) / 100.0) AS before_tax
          FROM invoices i
         WHERE i.state <> 'void'
           AND i.issued_at IS NOT NULL
         GROUP BY quarter, i.currency
         ORDER BY quarter, i.currency
    """,
}
