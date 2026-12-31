"""The money export queries, one per trail: the SQL behind each exported figure."""

from __future__ import annotations

from cogwright.store.movements import projection

MONEY_QUERIES: dict[str, str] = {
    "payments": projection("""
        SELECT m.number AS invoice_number, c.code AS customer_code, m.at AS paid_at,
               render_money(m.amount_minor, m.currency) AS amount, m.actor, m.reason,
               render_money(-m.tax, m.currency) AS tax
          FROM movements m JOIN customers c ON c.id = m.customer_id
         WHERE kind = 'payment' ORDER BY m.at, m.id
    """),
    "credit-notes": projection("""
        SELECT m.number AS invoice_number, c.code AS customer_code, m.at AS credited_at,
               render_money(m.amount_minor, m.currency) AS amount, m.actor, m.reason,
               render_money(-m.tax, m.currency) AS tax
          FROM movements m JOIN customers c ON c.id = m.customer_id
         WHERE kind = 'credit' ORDER BY m.at, m.id
    """),
    "write-offs": projection("""
        SELECT m.number AS invoice_number, c.code AS customer_code, m.at AS written_off_at,
               render_money(m.amount_minor, m.currency) AS amount, m.actor, m.reason,
               render_money(-m.tax, m.currency) AS tax
          FROM movements m JOIN customers c ON c.id = m.customer_id
         WHERE kind = 'write-off' ORDER BY m.at, m.id
    """),
    "refunds": projection("""
        SELECT m.number AS invoice_number, c.code AS customer_code, m.at AS refunded_at,
               render_money(m.amount_minor, m.currency) AS amount, m.actor, m.reason,
               render_money(-m.tax, m.currency) AS tax
          FROM movements m JOIN customers c ON c.id = m.customer_id
         WHERE kind = 'refund' ORDER BY m.at, m.id
    """),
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
    "recoveries": projection("""
        SELECT m.number AS invoice_number, c.code AS customer_code, m.at AS recovered_at,
               render_money(m.amount_minor, m.currency) AS amount, m.actor, m.reason,
               render_money(-m.tax, m.currency) AS tax
          FROM movements m JOIN customers c ON c.id = m.customer_id
         WHERE kind = 'recovery' ORDER BY m.at, m.id
    """),
    "refund-reasons": """
        SELECT f.reason,
               count(*) AS refunds,
               printf('%.2f', sum(f.amount_minor) / 100.0) AS refunded,
               max(f.refunded_at) AS last_refunded_at
          FROM invoice_refunds f
         GROUP BY f.reason
         ORDER BY sum(f.amount_minor) DESC, f.reason
    """,
    "write-off-months": projection("""
        SELECT period AS month, currency, count(*) AS write_offs,
               render_money(sum(amount_minor), currency) AS written_off
          FROM movements WHERE kind = 'write-off'
         GROUP BY period, currency ORDER BY period, currency
    """),
    "recovery-months": projection("""
        SELECT period AS month, currency, count(*) AS recoveries,
               render_money(sum(amount_minor), currency) AS recovered
          FROM movements WHERE kind = 'recovery'
         GROUP BY period, currency ORDER BY period, currency
    """),
    "book-months": projection("""
        SELECT period AS month, currency, sum(kind = 'write-off') AS write_offs,
               render_money(sum(max(loss,0)), currency) AS written_off,
               sum(kind = 'recovery') AS recoveries,
               render_money(sum(max(-loss,0)), currency) AS recovered,
               render_money(sum(loss), currency) AS net
          FROM movements WHERE loss <> 0 GROUP BY period, currency ORDER BY period, currency
    """),
    "cash-weeks": projection("""
        SELECT date(day,'weekday 0','-6 days') AS week, currency, sum(kind = 'payment') AS receipts,
               render_money(sum(max(cash,0)), currency) AS received,
               sum(kind = 'refund') AS refunds,
               render_money(sum(max(-cash,0)), currency) AS refunded,
               render_money(sum(cash), currency) AS net
          FROM movements WHERE cash <> 0
         GROUP BY week, currency ORDER BY week, currency
    """),
    "revenue-quarters": projection("""
        SELECT printf('%s-Q%d', substr(period, 1, 4),
                      ((CAST(substr(period, 6, 2) AS INTEGER) - 1) / 3) + 1) AS quarter,
               currency, sum(kind = 'invoice') AS invoices,
               render_money(sum(billed), currency) AS invoiced,
               render_money(sum(tax), currency) AS tax,
               render_money(sum(billed - tax), currency) AS before_tax
          FROM movements WHERE kind IN ('invoice','credit','void') AND NOT cancelled_same_day
         GROUP BY quarter, currency ORDER BY quarter, currency
    """),
}
