"""The money export queries, one per trail: the SQL behind each exported figure."""

from __future__ import annotations

MONEY_QUERIES: dict[str, str] = {
    "wip-customers": """
        SELECT c.code AS customer_code, c.name AS customer_name,
               count(*) AS jobs,
               max(CAST(julianday('now') - julianday(w.opened_at) AS INTEGER)) AS oldest_days,
               sum(CASE WHEN w.state = 'awaiting_parts' THEN 1 ELSE 0 END) AS waiting_on_parts
          FROM work_orders w
          JOIN customers c ON c.id = w.customer_id
         WHERE w.state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                           'in_progress', 'awaiting_parts', 'inspection', 'released',
                           'invoiced', 'on_hold')
         GROUP BY c.id
         ORDER BY oldest_days DESC, jobs DESC, c.code
    """,
    "quotes-customers": """
        SELECT c.code AS customer_code, c.name AS customer_name,
               count(*) AS quotations,
               printf('%.2f', sum(q.total_minor) / 100.0) AS value,
               coalesce(min(q.expires_at), '') AS soonest_expires_at
          FROM quotations q
          JOIN work_orders w ON w.id = q.work_order_id
          JOIN customers c ON c.id = w.customer_id
         WHERE q.state IN ('draft', 'issued')
         GROUP BY c.id
         ORDER BY sum(q.total_minor) DESC, c.code
    """,
    "aging": """
        SELECT c.code AS customer_code,
               c.name AS customer_name,
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) <= 0
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS current,
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 0
                                                 AND julianday('now') - julianday(b.due_at) <= 30
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "1_30",
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 30
                                                 AND julianday('now') - julianday(b.due_at) <= 60
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "31_60",
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 60
                                                 AND julianday('now') - julianday(b.due_at) <= 90
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "61_90",
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 90
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "90_plus",
               printf('%.2f', coalesce(sum(b.outstanding_minor), 0) / 100.0) AS total,
               max(b.due_at) AS due_at
          FROM invoice_balances b
          JOIN customers c ON c.id = b.customer_id
         WHERE b.state IN ('issued', 'part_paid') AND b.outstanding_minor > 0
         GROUP BY c.id
         ORDER BY sum(b.outstanding_minor) DESC, c.code
    """,
    "job-margin": """
        WITH lines AS (
            SELECT w.number, w.state, c.code AS customer_code,
                   coalesce((SELECT sum(l.hours_hundredths * l.rate_minor + 50) / 100
                               FROM work_order_labour l WHERE l.work_order_id = w.id), 0)
                       AS labour_minor,
                   coalesce((SELECT sum(p.quantity * p.unit_price_minor)
                               FROM work_order_parts p WHERE p.work_order_id = w.id), 0)
                       AS parts_minor,
                   coalesce((SELECT sum(p.quantity * p.unit_cost_minor)
                               FROM work_order_parts p WHERE p.work_order_id = w.id), 0)
                       AS parts_cost_minor
              FROM work_orders w
              JOIN customers c ON c.id = w.customer_id
        )
        SELECT number AS work_order, state, customer_code,
               printf('%.2f', labour_minor / 100.0) AS labour,
               printf('%.2f', parts_minor / 100.0) AS parts,
               printf('%.2f', parts_cost_minor / 100.0) AS parts_cost,
               printf('%.2f', (labour_minor + parts_minor - parts_cost_minor) / 100.0) AS margin
          FROM lines
         ORDER BY number
    """,
    "chases": """
        SELECT substr(c.chased_at, 1, 7) AS month,
               count(*) AS notices,
               count(DISTINCT c.invoice_id) AS invoices,
               printf('%.2f', sum(c.outstanding_minor) / 100.0) AS chased
          FROM invoice_chases c
         GROUP BY month
         ORDER BY month
    """,
    "quotes-open": """
        SELECT w.number AS work_order,
               q.revision AS revision,
               q.state AS state,
               c.code AS customer,
               printf('%.2f', q.total_minor / 100.0) AS total,
               q.expires_at AS expires_at
          FROM quotations q
          JOIN work_orders w ON w.id = q.work_order_id
          JOIN customers c ON c.id = w.customer_id
         WHERE q.state = 'issued'
         ORDER BY q.expires_at, w.number
    """,
    "reorder-list": """
        SELECT p.sku AS sku,
               p.name AS name,
               p.stock_on_hand AS on_hand,
               p.reorder_point AS reorder_point,
               printf('%.2f', (p.reorder_point - p.stock_on_hand) * p.unit_cost_minor / 100.0)
                   AS short_value
          FROM parts p
         WHERE p.is_active = 1
           AND p.reorder_point > 0
           AND p.stock_on_hand <= p.reorder_point
         ORDER BY (p.reorder_point - p.stock_on_hand) * p.unit_cost_minor DESC, p.sku
    """,
    "condition-models": """
        SELECT m.manufacturer AS manufacturer,
               m.model_code AS model_code,
               count(DISTINCT u.id) AS monitored,
               count(DISTINCT CASE WHEN r.value_milli >= 0 THEN u.id END) AS with_readings
          FROM equipment_units u
          JOIN equipment_models m ON m.id = u.model_id
          LEFT JOIN condition_readings r ON r.unit_id = u.id
         GROUP BY m.id
         ORDER BY monitored DESC, m.manufacturer, m.model_code
    """,
    "labour-technicians": """
        SELECT l.technician AS technician,
               count(*) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               printf('%.2f', sum((l.hours_hundredths * l.rate_minor + 50) / 100) / 100.0) AS value
          FROM work_order_labour l
         GROUP BY l.technician
         ORDER BY sum(l.hours_hundredths) DESC, l.technician
    """,
    "tax-sites": """
        SELECT c.code AS customer,
               s.code AS site,
               s.name AS name,
               count(i.id) AS bills,
               printf('%.2f', sum(i.tax_minor) / 100.0) AS charged
          FROM invoices i
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN sites s ON s.id = w.site_id
          JOIN customers c ON c.id = s.customer_id
         WHERE i.state <> 'void'
         GROUP BY s.id
         ORDER BY sum(i.tax_minor) DESC, c.code, s.code
    """,
    "close-years": """
        SELECT substr(i.issued_at, 1, 4) AS year,
               count(*) AS bills,
               printf('%.2f', sum(i.total_minor) / 100.0) AS invoiced
          FROM invoices i
         WHERE i.state <> 'void' AND i.issued_at IS NOT NULL
         GROUP BY year
         ORDER BY year
    """,
    "warranty-models": """
        SELECT m.manufacturer AS manufacturer,
               m.model_code AS model_code,
               count(DISTINCT q.id) AS quotations,
               printf('%.2f', sum(q.covered_minor) / 100.0) AS covered
          FROM quotations q
          JOIN work_orders w ON w.id = q.work_order_id
          JOIN equipment_units u ON u.id = w.unit_id
          JOIN equipment_models m ON m.id = u.model_id
         WHERE q.covered_minor > 0
         GROUP BY m.id
         ORDER BY sum(q.covered_minor) DESC, m.manufacturer, m.model_code
    """,
    "maintenance-models": """
        SELECT m.manufacturer AS manufacturer,
               m.model_code AS model_code,
               count(*) AS units,
               printf('%.2f', min(
                   ((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
                   * m.service_interval_hundredths_hours - u.running_hundredths_hours
               ) / 100.0) AS hours_left
          FROM equipment_units u
          JOIN equipment_models m ON m.id = u.model_id
         WHERE u.status <> 'scrapped'
           AND (((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
                * m.service_interval_hundredths_hours - u.running_hundredths_hours) <= 25000
         GROUP BY m.id
         ORDER BY hours_left, m.manufacturer, m.model_code
    """,
    "wip-sites": """
        SELECT c.code AS customer,
               s.code AS site,
               s.name AS name,
               count(*) AS jobs,
               sum(CASE WHEN w.state = 'awaiting_parts' THEN 1 ELSE 0 END) AS on_parts
          FROM work_orders w
          JOIN customers c ON c.id = w.customer_id
          JOIN sites s ON s.id = w.site_id
         WHERE w.state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                           'in_progress', 'awaiting_parts', 'inspection', 'released',
                           'invoiced', 'on_hold')
         GROUP BY s.id
         ORDER BY jobs DESC, c.code, s.code
    """,
    "labour-rate-classes": """
        SELECT l.rate_class AS rate_class,
               count(*) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               printf('%.2f', sum((l.hours_hundredths * l.rate_minor + 50) / 100) / 100.0) AS value
          FROM work_order_labour l
         GROUP BY l.rate_class
         ORDER BY sum(l.hours_hundredths) DESC, l.rate_class
    """,
    "wip-technicians": """
        SELECT l.technician AS technician,
               count(DISTINCT w.id) AS jobs,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours
          FROM work_orders w
          JOIN work_order_labour l ON l.work_order_id = w.id
         WHERE w.state IN ('draft', 'intake', 'diagnosed', 'quoted', 'approved',
                           'in_progress', 'awaiting_parts', 'inspection', 'released',
                           'invoiced', 'on_hold')
         GROUP BY l.technician
         ORDER BY jobs DESC, l.technician
    """,
    "collection-months": """
        SELECT substr(issued_at, 1, 7) AS month,
               count(*) AS paid_invoices,
               printf('%.2f', avg(julianday(first_paid_at) - julianday(issued_at))) AS average_days,
               printf('%.2f', max(julianday(first_paid_at) - julianday(issued_at))) AS worst_days
          FROM (
                SELECT i.issued_at AS issued_at,
                       (SELECT min(p.paid_at)
                          FROM invoice_payments p
                         WHERE p.invoice_id = i.id) AS first_paid_at
                  FROM invoices i
               )
         WHERE first_paid_at IS NOT NULL
         GROUP BY month
         ORDER BY month
    """,
    "revenue": """
        SELECT substr(i.issued_at, 1, 7) AS month,
               i.currency,
               count(*) AS invoices,
               printf('%.2f', sum(i.total_minor) / 100.0) AS invoiced,
               printf('%.2f', sum(i.tax_minor) / 100.0) AS tax,
               printf('%.2f', (sum(i.total_minor) - sum(i.tax_minor)) / 100.0) AS before_tax
          FROM invoices i
         WHERE i.state <> 'void' AND i.issued_at IS NOT NULL
         GROUP BY month, i.currency
         ORDER BY month, i.currency
    """,
    "cash": """
        WITH taken AS (
            SELECT substr(p.paid_at, 1, 7) AS month, p.currency,
                   count(*) AS receipts, sum(p.amount_minor) AS received_minor
              FROM invoice_payments p
             GROUP BY month, p.currency
        ), returned AS (
            SELECT substr(f.refunded_at, 1, 7) AS month, f.currency,
                   count(*) AS refunds, sum(f.amount_minor) AS refunded_minor
              FROM invoice_refunds f
             GROUP BY month, f.currency
        ), months AS (
            SELECT month, currency FROM taken
            UNION
            SELECT month, currency FROM returned
        )
        SELECT m.month,
               m.currency,
               coalesce(t.receipts, 0) AS receipts,
               printf('%.2f', coalesce(t.received_minor, 0) / 100.0) AS received,
               coalesce(r.refunds, 0) AS refunds,
               printf('%.2f', coalesce(r.refunded_minor, 0) / 100.0) AS refunded,
               printf('%.2f',
                      (coalesce(t.received_minor, 0) - coalesce(r.refunded_minor, 0)) / 100.0)
                   AS net
          FROM months m
          LEFT JOIN taken t ON t.month = m.month AND t.currency = m.currency
          LEFT JOIN returned r ON r.month = m.month AND r.currency = m.currency
         ORDER BY m.month, m.currency
    """,
    "book": """
        SELECT c.code AS customer_code,
               (SELECT count(*) FROM invoice_balances b
                 WHERE b.customer_id = c.id AND b.state IN ('issued', 'part_paid')
                   AND b.outstanding_minor > 0) AS invoices,
               printf('%.2f', coalesce((SELECT sum(b.outstanding_minor) FROM invoice_balances b
                                         WHERE b.customer_id = c.id
                                           AND b.state IN ('issued', 'part_paid')
                                           AND b.outstanding_minor > 0), 0) / 100.0)
                   AS outstanding,
               (SELECT count(*) FROM invoice_write_offs x
                  JOIN invoices i ON i.id = x.invoice_id
                  JOIN work_orders w ON w.id = i.work_order_id
                 WHERE w.customer_id = c.id) AS write_offs,
               printf('%.2f', coalesce((SELECT sum(x.amount_minor) FROM invoice_write_offs x
                                         JOIN invoices i ON i.id = x.invoice_id
                                         JOIN work_orders w ON w.id = i.work_order_id
                                        WHERE w.customer_id = c.id), 0) / 100.0) AS written_off,
               (SELECT count(*) FROM invoice_recoveries r
                  JOIN invoices i ON i.id = r.invoice_id
                  JOIN work_orders w ON w.id = i.work_order_id
                 WHERE w.customer_id = c.id) AS recoveries,
               printf('%.2f', coalesce((SELECT sum(r.amount_minor) FROM invoice_recoveries r
                                         JOIN invoices i ON i.id = r.invoice_id
                                         JOIN work_orders w ON w.id = i.work_order_id
                                        WHERE w.customer_id = c.id), 0) / 100.0) AS recovered,
               printf('%.2f', (
                   coalesce((SELECT sum(x.amount_minor) FROM invoice_write_offs x
                              JOIN invoices i ON i.id = x.invoice_id
                              JOIN work_orders w ON w.id = i.work_order_id
                             WHERE w.customer_id = c.id), 0)
                   - coalesce((SELECT sum(r.amount_minor) FROM invoice_recoveries r
                                JOIN invoices i ON i.id = r.invoice_id
                                JOIN work_orders w ON w.id = i.work_order_id
                               WHERE w.customer_id = c.id), 0)
               ) / 100.0) AS net
          FROM customers c
         ORDER BY c.code
    """,
    "sites": """
        SELECT s.id, c.code AS customer_code, s.code, s.name, s.city, s.country, s.timezone
          FROM sites s JOIN customers c ON c.id = s.customer_id
         ORDER BY c.code, s.code
    """,
    "units": """
        SELECT u.id, u.serial_number, u.tag, m.model_code, c.code AS customer_code,
               s.code AS site_code, u.status, coalesce(u.commissioned_at, '') AS commissioned_at,
               u.warranty_months,
               printf('%.2f', u.running_hundredths_hours / 100.0) AS running_hours
          FROM equipment_units u
          JOIN equipment_models m ON m.id = u.model_id
          JOIN sites s ON s.id = u.site_id
          JOIN customers c ON c.id = s.customer_id
         ORDER BY u.serial_number
    """,
    "work-orders": """
        SELECT w.number, w.state, w.priority, w.warranty_outcome, c.code AS customer_code,
               u.serial_number, w.opened_at, coalesce(w.closed_at, '') AS closed_at
          FROM work_orders w
          JOIN customers c ON c.id = w.customer_id
          JOIN equipment_units u ON u.id = w.unit_id
         ORDER BY w.opened_at DESC, w.number DESC
    """,
    "invoices": """
        SELECT i.number, i.state, c.code AS customer_code, w.number AS work_order,
               printf('%.2f', i.subtotal_minor / 100.0) AS subtotal,
               printf('%.2f', i.tax_minor / 100.0) AS tax,
               printf('%.2f', i.total_minor / 100.0) AS total,
               printf('%.2f', i.paid_minor / 100.0) AS paid,
               printf('%.2f', i.credited_minor / 100.0) AS credited,
               printf('%.2f', i.written_off_minor / 100.0) AS written_off,
               printf('%.2f', (i.total_minor - i.paid_minor - i.credited_minor
                               - i.written_off_minor) / 100.0) AS outstanding,
               coalesce(i.issued_at, '') AS issued_at, coalesce(i.due_at, '') AS due_at
          FROM invoices i
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY i.issued_at DESC, i.number DESC
    """,
    "quotations": """
        SELECT w.number AS work_order, q.revision, q.state, c.code AS customer_code,
               printf('%.2f', q.labour_minor / 100.0) AS labour,
               printf('%.2f', q.parts_minor / 100.0) AS parts,
               printf('%.2f', q.discount_minor / 100.0) AS discount,
               printf('%.2f', q.tax_minor / 100.0) AS tax,
               printf('%.2f', q.total_minor / 100.0) AS total,
               coalesce(substr(q.issued_at, 1, 10), '') AS issued_at,
               coalesce(substr(q.expires_at, 1, 10), '') AS expires_at
          FROM quotations q
          JOIN work_orders w ON w.id = q.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY q.issued_at DESC, w.number DESC, q.revision DESC
    """,
    "rework-technicians": """
        WITH released AS (
            SELECT w.id AS id,
                   w.unit_id AS unit_id,
                   (SELECT min(a.at)
                      FROM audit_log a
                     WHERE a.entity = 'work_order'
                       AND a.entity_id = w.id
                       AND a.action = 'work_order.transition'
                       AND a.payload LIKE '%"to":"released"%') AS released_at
              FROM work_orders w
        ),
        back AS (
            SELECT r.id AS job_id,
                   min(julianday(n.opened_at)) - julianday(r.released_at) AS days_to_return
              FROM released r
              JOIN work_orders n
                ON n.unit_id = r.unit_id
               AND n.id <> r.id
             WHERE r.released_at IS NOT NULL
               AND julianday(n.opened_at) > julianday(r.released_at)
               AND julianday(n.opened_at) - julianday(r.released_at) <= 30
             GROUP BY r.id
        )
        SELECT l.technician AS technician,
               count(DISTINCT r.id) AS releases,
               count(DISTINCT b.job_id) AS reworks,
               printf('%.1f', 100.0 * count(DISTINCT b.job_id) / count(DISTINCT r.id))
                   AS rate_percent,
               printf('%.1f', coalesce(avg(b.days_to_return), 0.0)) AS average_days_to_return
          FROM released r
          JOIN work_order_labour l ON l.work_order_id = r.id
          LEFT JOIN back b ON b.job_id = r.id
         WHERE r.released_at IS NOT NULL
         GROUP BY l.technician
         ORDER BY 100.0 * count(DISTINCT b.job_id) / count(DISTINCT r.id) DESC,
                  releases DESC,
                  l.technician
    """,
    "rework-sites": """
        WITH released AS (
            SELECT w.id AS id,
                   w.unit_id AS unit_id,
                   w.site_id AS site_id,
                   (SELECT min(a.at)
                      FROM audit_log a
                     WHERE a.entity = 'work_order'
                       AND a.entity_id = w.id
                       AND a.action = 'work_order.transition'
                       AND a.payload LIKE '%"to":"released"%') AS released_at
              FROM work_orders w
        ),
        back AS (
            SELECT r.id AS job_id,
                   min(julianday(n.opened_at)) - julianday(r.released_at) AS days_to_return
              FROM released r
              JOIN work_orders n
                ON n.unit_id = r.unit_id
               AND n.id <> r.id
             WHERE r.released_at IS NOT NULL
               AND julianday(n.opened_at) > julianday(r.released_at)
               AND julianday(n.opened_at) - julianday(r.released_at) <= 30
             GROUP BY r.id
        )
        SELECT c.code AS customer,
               s.code AS site,
               s.name AS name,
               count(DISTINCT r.id) AS releases,
               count(DISTINCT b.job_id) AS reworks,
               printf('%.1f', 100.0 * count(DISTINCT b.job_id) / count(DISTINCT r.id))
                   AS rate_percent,
               printf('%.1f', coalesce(avg(b.days_to_return), 0.0)) AS average_days_to_return
          FROM released r
          JOIN work_orders w ON w.id = r.id
          JOIN sites s ON s.id = w.site_id
          JOIN customers c ON c.id = s.customer_id
          LEFT JOIN back b ON b.job_id = r.id
         WHERE r.released_at IS NOT NULL
         GROUP BY s.id
         ORDER BY 100.0 * count(DISTINCT b.job_id) / count(DISTINCT r.id) DESC,
                  releases DESC,
                  c.code,
                  s.code
    """,
    "labour-months": """
        SELECT substr(l.performed_on, 1, 7) AS month,
               count(*) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               printf('%.2f', sum((l.hours_hundredths * l.rate_minor + 50) / 100) / 100.0)
                   AS value
          FROM work_order_labour l
         GROUP BY month
         ORDER BY month DESC
    """,
    "repeat-fault-codes": """
        WITH findings AS (
            SELECT f.defect_code AS defect_code,
                   f.work_order_id AS work_order_id,
                   w.unit_id AS unit_id,
                   w.opened_at AS opened_at
              FROM intake_findings f
              JOIN work_orders w ON w.id = f.work_order_id
        ),
        flagged AS (
            SELECT a.defect_code AS defect_code,
                   CASE WHEN EXISTS (
                         SELECT 1
                           FROM findings b
                          WHERE b.unit_id = a.unit_id
                            AND b.defect_code = a.defect_code
                            AND b.work_order_id <> a.work_order_id
                            AND julianday(b.opened_at) > julianday(a.opened_at)
                            AND julianday(b.opened_at) - julianday(a.opened_at) <= 90
                       ) THEN 1 ELSE 0 END AS repeated
              FROM findings a
        )
        SELECT defect_code AS defect_code,
               count(*) AS findings,
               sum(repeated) AS repeats,
               printf('%.1f', 100.0 * sum(repeated) / count(*)) AS repeat_percent
          FROM flagged
         GROUP BY defect_code
         ORDER BY 100.0 * sum(repeated) / count(*) DESC, findings DESC, defect_code
    """,
    "service-due-units": """
        WITH scheduled AS (
            SELECT c.code AS customer,
                   s.code AS site,
                   u.serial_number AS serial_number,
                   u.tag AS tag,
                   m.model_code AS model_code,
                   u.status AS status,
                   u.running_hundredths_hours AS ran,
                   ((u.running_hundredths_hours / m.service_interval_hundredths_hours) + 1)
                       * m.service_interval_hundredths_hours
                       - u.running_hundredths_hours AS left_hundredths
              FROM equipment_units u
              JOIN equipment_models m ON m.id = u.model_id
              JOIN sites s ON s.id = u.site_id
              JOIN customers c ON c.id = s.customer_id
             WHERE u.status <> 'scrapped'
        )
        SELECT customer AS customer,
               site AS site,
               serial_number AS serial_number,
               tag AS tag,
               model_code AS model_code,
               status AS status,
               printf('%.2f', ran / 100.0) AS running_hours,
               printf('%.2f', left_hundredths / 100.0) AS hours_left,
               CASE WHEN left_hundredths <= 25000 THEN 'yes' ELSE 'no' END AS service_due
          FROM scheduled
         ORDER BY left_hundredths, customer, site, serial_number
    """,
    "condition-months": """
        SELECT substr(r.taken_at, 1, 7) AS month,
               r.kind AS kind,
               count(*) AS readings,
               printf('%.3f', avg(r.value_milli) / 1000.0) AS average,
               printf('%.3f', min(r.value_milli) / 1000.0) AS lowest,
               printf('%.3f', max(r.value_milli) / 1000.0) AS highest
          FROM condition_readings r
         GROUP BY month, r.kind
         ORDER BY month DESC, r.kind
    """,
    "parts-usage": """
        SELECT p.sku AS sku,
               p.name AS name,
               sum(op.quantity) AS quantity,
               printf('%.2f', sum(op.quantity * op.unit_cost_minor) / 100.0) AS cost,
               printf('%.2f', sum(op.quantity * op.unit_price_minor) / 100.0) AS charged,
               printf('%.2f', sum(op.quantity * (op.unit_price_minor - op.unit_cost_minor))
                             / 100.0) AS margin
          FROM work_order_parts op
          JOIN parts p ON p.id = op.part_id
         GROUP BY p.id
         ORDER BY sum(op.quantity * op.unit_price_minor) DESC, p.sku
    """,
    "site-money": """
        SELECT c.code AS customer,
               s.code AS site,
               s.name AS name,
               count(DISTINCT i.id) AS bills,
               printf('%.2f', coalesce(sum(i.total_minor), 0) / 100.0) AS invoiced,
               printf('%.2f', coalesce(sum(i.paid_minor), 0) / 100.0) AS paid,
               printf('%.2f', coalesce(sum(i.total_minor - i.paid_minor - i.credited_minor
                                           - i.written_off_minor), 0) / 100.0) AS outstanding
          FROM invoices i
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN sites s ON s.id = w.site_id
          JOIN customers c ON c.id = s.customer_id
         WHERE i.state <> 'void'
         GROUP BY s.id
         ORDER BY sum(i.total_minor) DESC, c.code, s.code
    """,
    "repeat-fault-units": """
        WITH findings AS (
            SELECT f.defect_code AS defect_code,
                   f.work_order_id AS work_order_id,
                   w.unit_id AS unit_id,
                   w.opened_at AS opened_at
              FROM intake_findings f
              JOIN work_orders w ON w.id = f.work_order_id
        ),
        flagged AS (
            SELECT a.unit_id AS unit_id,
                   CASE WHEN EXISTS (
                         SELECT 1
                           FROM findings b
                          WHERE b.unit_id = a.unit_id
                            AND b.defect_code = a.defect_code
                            AND b.work_order_id <> a.work_order_id
                            AND julianday(b.opened_at) > julianday(a.opened_at)
                            AND julianday(b.opened_at) - julianday(a.opened_at) <= 90
                       ) THEN 1 ELSE 0 END AS repeated
              FROM findings a
        )
        SELECT c.code AS customer,
               s.code AS site,
               u.serial_number AS serial_number,
               m.model_code AS model_code,
               count(*) AS findings,
               sum(f.repeated) AS repeats
          FROM flagged f
          JOIN equipment_units u ON u.id = f.unit_id
          JOIN equipment_models m ON m.id = u.model_id
          JOIN sites s ON s.id = u.site_id
          JOIN customers c ON c.id = s.customer_id
         GROUP BY u.id
         ORDER BY sum(f.repeated) DESC, count(*) DESC, u.serial_number
    """,
    "condition-kinds": """
        SELECT r.kind AS kind,
               count(*) AS readings,
               count(DISTINCT r.unit_id) AS units,
               printf('%.3f', avg(r.value_milli) / 1000.0) AS average,
               printf('%.3f', max(r.value_milli) / 1000.0) AS worst
          FROM condition_readings r
         GROUP BY r.kind
         ORDER BY count(*) DESC, r.kind
    """,
    "quote-months": """
        SELECT substr(q.issued_at, 1, 7) AS month,
               count(*) AS quotations,
               printf('%.2f', sum(q.labour_minor) / 100.0) AS labour,
               printf('%.2f', sum(q.parts_minor) / 100.0) AS parts,
               printf('%.2f', sum(q.total_minor) / 100.0) AS total
          FROM quotations q
         WHERE q.issued_at IS NOT NULL
         GROUP BY month
         ORDER BY month DESC
    """,
    "invoice-months": """
        SELECT substr(i.issued_at, 1, 7) AS month,
               count(*) AS bills,
               printf('%.2f', sum(i.total_minor) / 100.0) AS invoiced,
               printf('%.2f', sum(i.tax_minor) / 100.0) AS tax,
               printf('%.2f', sum(i.paid_minor) / 100.0) AS paid
          FROM invoices i
         WHERE i.state <> 'void' AND i.issued_at IS NOT NULL
         GROUP BY month
         ORDER BY month DESC
    """,
    "labour-days": """
        SELECT substr(l.performed_on, 1, 10) AS day,
               count(*) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               printf('%.2f', sum((l.hours_hundredths * l.rate_minor + 50) / 100) / 100.0)
                   AS value
          FROM work_order_labour l
         GROUP BY day
         ORDER BY day DESC
    """,
    "tool-usage": """
        SELECT t.serial AS serial,
               t.name AS name,
               t.kind AS kind,
               count(r.id) AS readings,
               coalesce(max(substr(r.taken_at, 1, 10)), '') AS last_used
          FROM tools t
          LEFT JOIN condition_readings r ON r.tool_id = t.id
         GROUP BY t.id
         ORDER BY count(r.id) DESC, t.serial
    """,
    "aging-sites": """
        SELECT c.code AS customer,
               s.code AS site,
               s.name AS name,
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) <= 0
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS current,
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 0
                                                 AND julianday('now') - julianday(b.due_at) <= 30
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "1_30",
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 30
                                                 AND julianday('now') - julianday(b.due_at) <= 60
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "31_60",
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 60
                                                 AND julianday('now') - julianday(b.due_at) <= 90
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "61_90",
               printf('%.2f', coalesce(sum(CASE WHEN julianday('now') - julianday(b.due_at) > 90
                                                THEN b.outstanding_minor END), 0) / 100.0)
                   AS "90_plus",
               printf('%.2f', coalesce(sum(b.outstanding_minor), 0) / 100.0) AS total
          FROM invoice_balances b
          JOIN work_orders w ON w.id = b.work_order_id
          JOIN sites s ON s.id = w.site_id
          JOIN customers c ON c.id = b.customer_id
         WHERE b.state IN ('issued', 'part_paid') AND b.outstanding_minor > 0
         GROUP BY s.id
         ORDER BY sum(b.outstanding_minor) DESC, c.code, s.code
    """,
    "credit-months": """
        SELECT substr(c.credited_at, 1, 7) AS month,
               count(*) AS notes,
               printf('%.2f', sum(c.amount_minor) / 100.0) AS credited
          FROM credit_notes c
         GROUP BY month
         ORDER BY month DESC
    """,
    "refund-months": """
        SELECT substr(r.refunded_at, 1, 7) AS month,
               count(*) AS refunds,
               printf('%.2f', sum(r.amount_minor) / 100.0) AS refunded
          FROM invoice_refunds r
         GROUP BY month
         ORDER BY month DESC
    """,
    "write-off-reasons": """
        SELECT w.reason AS reason,
               count(*) AS write_offs,
               printf('%.2f', sum(w.amount_minor) / 100.0) AS written_off
          FROM invoice_write_offs w
         GROUP BY w.reason
         ORDER BY sum(w.amount_minor) DESC, w.reason
    """,
    "quote-states": """
        SELECT q.state AS state,
               count(*) AS quotations,
               printf('%.2f', sum(q.labour_minor) / 100.0) AS labour,
               printf('%.2f', sum(q.parts_minor) / 100.0) AS parts,
               printf('%.2f', sum(q.total_minor) / 100.0) AS total
          FROM quotations q
         GROUP BY q.state
         ORDER BY sum(q.total_minor) DESC, q.state
    """,
    "technician-months": """
        SELECT substr(l.performed_on, 1, 7) AS month,
               l.technician AS technician,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               printf('%.2f', sum((l.hours_hundredths * l.rate_minor + 50) / 100) / 100.0)
                   AS value
          FROM work_order_labour l
         GROUP BY month, l.technician
         ORDER BY month DESC, sum(l.hours_hundredths) DESC, l.technician
    """,
    "site-work": """
        SELECT c.code AS customer,
               s.code AS site,
               s.name AS name,
               count(*) AS jobs,
               sum(CASE WHEN w.state IN ('released', 'invoiced', 'closed') THEN 0 ELSE 1 END)
                   AS open_jobs,
               printf('%.2f', coalesce(sum(i.total_minor), 0) / 100.0) AS invoiced
          FROM work_orders w
          JOIN sites s ON s.id = w.site_id
          JOIN customers c ON c.id = w.customer_id
          LEFT JOIN invoices i ON i.work_order_id = w.id AND i.state <> 'void'
         GROUP BY s.id
         ORDER BY sum(i.total_minor) DESC, count(*) DESC, c.code, s.code
    """,
}
