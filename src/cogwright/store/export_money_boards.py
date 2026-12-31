"""The money export queries, one per trail: the SQL behind each exported figure."""

from __future__ import annotations

from cogwright.store.movements import projection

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
    "aging": projection("""
        SELECT c.code AS customer_code,
               c.name AS customer_name,
               render_money(coalesce(sum(CASE WHEN age <= 0
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS current,
               render_money(coalesce(sum(CASE WHEN age > 0
                                                 AND age <= 30
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "1_30",
               render_money(coalesce(sum(CASE WHEN age > 30
                                                 AND age <= 60
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "31_60",
               render_money(coalesce(sum(CASE WHEN age > 60
                                                 AND age <= 90
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "61_90",
               render_money(coalesce(sum(CASE WHEN age > 90
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "90_plus",
               render_money(coalesce(sum(b.outstanding_minor), 0), c.currency) AS total,
               max(b.due_at) AS due_at
          FROM (SELECT *, julianday(:today) - julianday(shop_day(due_at,:zone)) AS age
                  FROM balances WHERE (:since IS NULL OR due_at >= :since)
                    AND (:until IS NULL OR due_at < :until)) b
          JOIN customers c ON c.id = b.customer_id
         WHERE b.outstanding_minor > 0
         GROUP BY c.id
         ORDER BY sum(b.outstanding_minor) DESC, c.code
    """),
    "job-margin": projection("""
        SELECT w.number AS work_order,w.state,c.code AS customer_code,
               render_money(sum(j.labour_minor),w.currency) AS labour,
               render_money(sum(j.parts_minor),w.currency) AS parts,
               render_money(sum(j.parts_cost_minor),w.currency) AS parts_cost,
               render_money(sum(j.labour_minor+j.parts_minor-j.parts_cost_minor),w.currency)
                    AS margin
          FROM jobs j JOIN work_orders w ON w.id=j.work_order_id
          JOIN customers c ON c.id=w.customer_id GROUP BY w.id ORDER BY w.number
    """),
    "chases": projection("""
        SELECT substr(shop_day(c.chased_at,:zone), 1, 7) AS month,
               count(*) AS notices,
               count(DISTINCT c.invoice_id) AS invoices,
               render_money(sum(c.outstanding_minor), c.currency) AS chased
          FROM invoice_chases c
         WHERE (:since IS NULL OR c.chased_at>=:since) AND (:until IS NULL OR c.chased_at<:until)
         GROUP BY month
         ORDER BY month
    """),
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
    "labour-technicians": projection("""
        SELECT l.technician AS technician,
               count(DISTINCT l.id) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               render_money(sum(l.value_minor), l.currency) AS value
          FROM labour l
         GROUP BY l.technician, l.currency
         ORDER BY sum(l.hours_hundredths) DESC, l.technician
    """),
    "tax-sites": projection("""
        SELECT c.code AS customer, s.code AS site, s.name AS name,
               count(*) AS bills, render_money(sum(tax), m.currency) AS charged
          FROM movements m JOIN customers c ON c.id = m.customer_id
          JOIN sites s ON s.id = m.site_id WHERE kind = 'invoice'
         GROUP BY s.id ORDER BY sum(tax) DESC, c.code, s.code
    """),
    "close-years": projection("""
        SELECT substr(period,1,4) AS year, sum(kind = 'invoice') AS bills,
               render_money(sum(billed), currency) AS invoiced
          FROM movements WHERE NOT cancelled_same_day GROUP BY year, currency
         ORDER BY year
    """),
    "warranty-models": projection("""
        SELECT m.manufacturer AS manufacturer,
               m.model_code AS model_code,
               sum(q.priced) AS quotations,
               render_money(sum(q.covered_minor), q.currency) AS covered
          FROM pricing q
          JOIN work_orders w ON w.id = q.work_order_id
          JOIN equipment_units u ON u.id = w.unit_id
          JOIN equipment_models m ON m.id = u.model_id
         WHERE q.covered_minor <> 0
         GROUP BY m.id, q.currency
         ORDER BY sum(q.covered_minor) DESC, m.manufacturer, m.model_code
    """),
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
    "labour-rate-classes": projection("""
        SELECT l.rate_class AS rate_class,
               count(DISTINCT l.id) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               render_money(sum(l.value_minor), l.currency) AS value
          FROM labour l
         GROUP BY l.rate_class, l.currency
         ORDER BY sum(l.hours_hundredths) DESC, l.rate_class
    """),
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
    "collection-months": projection("""
        SELECT substr(shop_day(first_paid_at,:zone),1,7) AS month,
               count(*) AS paid_invoices,
               printf('%.2f', avg(julianday(first_paid_at) - julianday(issued_at))) AS average_days,
               printf('%.2f', max(julianday(first_paid_at) - julianday(issued_at))) AS worst_days
          FROM first_payments GROUP BY month ORDER BY month
    """),
    "revenue": projection("""
        SELECT period AS month, currency, sum(kind = 'invoice') AS invoices,
               render_money(sum(billed), currency) AS invoiced,
               render_money(sum(tax), currency) AS tax,
               render_money(sum(billed - tax), currency) AS before_tax
          FROM movements WHERE kind IN ('invoice','credit','void') AND NOT cancelled_same_day
         GROUP BY period, currency ORDER BY period, currency
    """),
    "cash": projection("""
        SELECT period AS month, currency, sum(kind = 'payment') AS receipts,
               render_money(sum(max(cash,0)), currency) AS received,
               sum(kind = 'refund') AS refunds,
               render_money(sum(max(-cash,0)), currency) AS refunded,
               render_money(sum(cash), currency) AS net
          FROM movements WHERE cash <> 0
         GROUP BY month, currency ORDER BY month, currency
    """),
    "book": projection("""
        , debts AS (
            SELECT customer_id, count(*) AS invoices, sum(outstanding_minor) AS outstanding
              FROM balances WHERE outstanding_minor>0 GROUP BY customer_id
        ), losses AS (
            SELECT customer_id, sum(kind='write-off') AS write_offs, sum(max(loss,0)) AS lost,
                   sum(kind='recovery') AS recoveries, sum(max(-loss,0)) AS returned
              FROM movements WHERE loss<>0 GROUP BY customer_id
        )
        SELECT c.code AS customer_code, coalesce(d.invoices,0) AS invoices,
               render_money(coalesce(d.outstanding,0), c.currency) AS outstanding,
               coalesce(l.write_offs,0) AS write_offs,
               render_money(coalesce(l.lost,0), c.currency) AS written_off,
               coalesce(l.recoveries,0) AS recoveries,
               render_money(coalesce(l.returned,0), c.currency) AS recovered,
               render_money(coalesce(l.lost-l.returned,0), c.currency) AS net
          FROM customers c LEFT JOIN debts d ON d.customer_id=c.id
          LEFT JOIN losses l ON l.customer_id=c.id
         WHERE :until IS NULL OR c.created_at<:until ORDER BY c.code
    """),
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
    "invoices": projection("""
        SELECT i.number, i.state, c.code AS customer_code, w.number AS work_order,
               render_money(i.subtotal_minor, i.currency) AS subtotal,
               render_money(i.tax_minor, i.currency) AS tax,
               render_money(i.total_minor, i.currency) AS total,
               render_money(i.paid_minor, i.currency) AS paid,
               render_money(i.credited_minor, i.currency) AS credited,
               render_money(i.written_off_minor, i.currency) AS written_off,
               render_money(i.outstanding_minor, i.currency) AS outstanding,
               coalesce(i.issued_at, '') AS issued_at, coalesce(i.due_at, '') AS due_at
          FROM documents i
          JOIN work_orders w ON w.id = i.work_order_id
          JOIN customers c ON c.id = w.customer_id
         ORDER BY i.issued_at DESC, i.number DESC
    """),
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
    "labour-months": projection("""
        SELECT substr(l.performed_on, 1, 7) AS month,
               count(DISTINCT l.id) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               render_money(sum(l.value_minor), l.currency)
                   AS value
          FROM labour l
         GROUP BY month, l.currency
         ORDER BY month DESC
    """),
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
    "site-money": projection("""
        SELECT c.code AS customer, s.code AS site, s.name AS name,
               sum(kind = 'invoice') AS bills,
               render_money(sum(billed), m.currency) AS invoiced,
               render_money(sum(cash), m.currency) AS paid,
               render_money(sum(delta), m.currency) AS outstanding
          FROM movements m JOIN customers c ON c.id = m.customer_id
          JOIN sites s ON s.id = m.site_id WHERE NOT cancelled_same_day
         GROUP BY s.id ORDER BY sum(billed) DESC, c.code, s.code
    """),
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
    "quote-months": projection("""
        SELECT q.month,
               sum(q.priced) AS quotations,
               render_money(sum(q.labour_minor), q.currency) AS labour,
               render_money(sum(q.parts_minor), q.currency) AS parts,
               render_money(sum(q.total_minor), q.currency) AS total
          FROM pricing q
         WHERE q.priced <> 0
         GROUP BY month, q.currency
         ORDER BY month DESC
    """),
    "invoice-months": projection("""
        SELECT period AS month, sum(kind = 'invoice') AS bills,
               render_money(sum(billed), currency) AS invoiced,
               render_money(sum(tax), currency) AS tax,
               render_money(sum(cash), currency) AS paid
          FROM movements WHERE NOT cancelled_same_day AND loss = 0
         GROUP BY period, currency
         ORDER BY period DESC
    """),
    "labour-days": projection("""
        SELECT substr(l.performed_on, 1, 10) AS day,
               count(DISTINCT l.id) AS lines,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               render_money(sum(l.value_minor), l.currency)
                   AS value
          FROM labour l
         GROUP BY day, l.currency
         ORDER BY day DESC
    """),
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
    "aging-sites": projection("""
        SELECT c.code AS customer,
               s.code AS site,
               s.name AS name,
               render_money(coalesce(sum(CASE WHEN age <= 0
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS current,
               render_money(coalesce(sum(CASE WHEN age > 0
                                                 AND age <= 30
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "1_30",
               render_money(coalesce(sum(CASE WHEN age > 30
                                                 AND age <= 60
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "31_60",
               render_money(coalesce(sum(CASE WHEN age > 60
                                                 AND age <= 90
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "61_90",
               render_money(coalesce(sum(CASE WHEN age > 90
                                                THEN b.outstanding_minor END), 0), c.currency)
                   AS "90_plus",
               render_money(coalesce(sum(b.outstanding_minor), 0), c.currency) AS total
          FROM (SELECT *, julianday(:today) - julianday(shop_day(due_at,:zone)) AS age
                  FROM balances WHERE (:since IS NULL OR due_at >= :since)
                    AND (:until IS NULL OR due_at < :until)) b
          JOIN sites s ON s.id = b.site_id
          JOIN customers c ON c.id = b.customer_id
         WHERE b.outstanding_minor > 0
         GROUP BY s.id
         ORDER BY sum(b.outstanding_minor) DESC, c.code, s.code
    """),
    "credit-months": projection("""
        SELECT period AS month, currency, count(*) AS notes,
               render_money(sum(amount_minor), currency) AS credited
          FROM movements WHERE kind = 'credit'
         GROUP BY period, currency ORDER BY period, currency
    """),
    "refund-months": projection("""
        SELECT period AS month, currency, count(*) AS refunds,
               render_money(sum(amount_minor), currency) AS refunded
          FROM movements WHERE kind = 'refund'
         GROUP BY period, currency ORDER BY period, currency
    """),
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
    "technician-months": projection("""
        SELECT substr(l.performed_on, 1, 7) AS month,
               l.technician AS technician,
               printf('%.2f', sum(l.hours_hundredths) / 100.0) AS hours,
               render_money(sum(l.value_minor), l.currency)
                   AS value
          FROM labour l
         GROUP BY month, l.technician, l.currency
         ORDER BY month DESC, sum(l.hours_hundredths) DESC, l.technician
    """),
    "site-work": projection("""
        , charges AS (
            SELECT work_order_id,sum(billed) AS total FROM movements GROUP BY work_order_id
        )
        SELECT c.code AS customer,s.code AS site,s.name AS name,count(*) AS jobs,
               sum(w.state NOT IN ('released','invoiced','closed','cancelled')) AS open_jobs,
               render_money(coalesce(sum(i.total),0),c.currency) AS invoiced
          FROM work_orders w JOIN sites s ON s.id=w.site_id
          JOIN customers c ON c.id=w.customer_id
          LEFT JOIN charges i ON i.work_order_id=w.id
         GROUP BY s.id ORDER BY sum(i.total) DESC,count(*) DESC,c.code,s.code
    """),
}
