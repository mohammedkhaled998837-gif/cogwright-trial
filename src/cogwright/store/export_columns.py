"""The columns each export prints, declared once.

A CSV header and the statement behind it cannot be allowed to drift, so the header is written
here and the statement names the same columns in the same order. Money leaves as a fixed-point
decimal and hours as a decimal, because a spreadsheet has no concept of a minor unit.
"""

from __future__ import annotations

from cogwright.store.export_money import MONEY_COLUMNS
from cogwright.store.movements import projection

CUSTOMERS = (
    "id",
    "code",
    "name",
    "currency",
    "terms",
    "tax_exempt",
    "created_at",
)

SITES = (
    "id",
    "customer_code",
    "code",
    "name",
    "city",
    "country",
    "timezone",
)

UNITS = (
    "id",
    "serial_number",
    "tag",
    "model_code",
    "customer_code",
    "site_code",
    "status",
    "commissioned_at",
    "warranty_months",
    "running_hours",
)

WORK_ORDERS = (
    "number",
    "state",
    "priority",
    "warranty_outcome",
    "customer_code",
    "serial_number",
    "opened_at",
    "closed_at",
)

INVOICES = (
    "number",
    "state",
    "customer_code",
    "work_order",
    "subtotal",
    "tax",
    "total",
    "paid",
    "credited",
    "written_off",
    "outstanding",
    "issued_at",
    "due_at",
)

TOOLS = (
    "id",
    "serial",
    "name",
    "kind",
    "calibrated_on",
    "calibration_months",
    "expires_on",
    "retired",
)

CONDITION_READINGS = (
    "id",
    "serial_number",
    "kind",
    "value",
    "taken_at",
    "taken_by",
    "tool_serial",
    "work_order",
    "note",
)

QUOTATIONS = (
    "work_order",
    "revision",
    "state",
    "customer_code",
    "labour",
    "parts",
    "discount",
    "tax",
    "total",
    "issued_at",
    "expires_at",
)

STOCK = (
    "sku",
    "name",
    "part_class",
    "stock_on_hand",
    "reorder_point",
    "unit_cost",
    "unit_price",
    "value",
    "below_reorder",
)

STOCK_COUNTS = (
    "counted_at",
    "sku",
    "name",
    "part_class",
    "shelf_before",
    "counted",
    "variance",
    "reason",
    "actor",
)

WARRANTY = (
    "month",
    "customer_code",
    "quotations",
    "covered",
)

STOCK_CLASSES = (
    "part_class",
    "parts",
    "units",
    "value",
    "low_parts",
)

EXPORT_COLUMNS: dict[str, tuple[str, ...]] = {
    "customers": CUSTOMERS,
    "sites": SITES,
    "units": UNITS,
    "work-orders": WORK_ORDERS,
    "invoices": INVOICES,
    "quotations": QUOTATIONS,
    "tools": TOOLS,
    "condition-readings": CONDITION_READINGS,
    "stock": STOCK,
    "stock-classes": STOCK_CLASSES,
    "stock-counts": STOCK_COUNTS,
    "warranty": WARRANTY,
}

EXPORT_COLUMNS.update(MONEY_COLUMNS)

_QUERIES: dict[str, str] = {
    "customers": """
        SELECT id, code, name, currency, terms,
               CASE WHEN tax_exempt = 1 THEN 'yes' ELSE 'no' END AS tax_exempt,
               created_at
          FROM customers
         ORDER BY code
    """,
    "tools": """
        SELECT t.id, t.serial, t.name, t.kind,
               coalesce(substr(t.calibrated_on, 1, 10), '') AS calibrated_on,
               t.calibration_months,
               coalesce(
                   CASE WHEN t.calibration_months = 0 THEN ''
                        ELSE date(t.calibrated_on, printf('+%d months', t.calibration_months))
                   END, ''
               ) AS expires_on,
               CASE WHEN t.retired = 1 THEN 'yes' ELSE 'no' END AS retired
          FROM tools t
         ORDER BY t.serial
    """,
    "condition-readings": """
        SELECT r.id, u.serial_number, r.kind,
               printf('%.3f', r.value_milli / 1000.0) AS value,
               substr(r.taken_at, 1, 10) AS taken_at, r.taken_by,
               coalesce(t.serial, '') AS tool_serial,
               coalesce(w.number, '') AS work_order, r.note
          FROM condition_readings r
          JOIN equipment_units u ON u.id = r.unit_id
          LEFT JOIN tools t ON t.id = r.tool_id
          LEFT JOIN work_orders w ON w.id = r.work_order_id
         ORDER BY r.taken_at DESC, u.serial_number, r.kind
    """,
    "stock": """
        SELECT p.sku, p.name, p.part_class, p.stock_on_hand, p.reorder_point,
               printf('%.2f', p.unit_cost_minor / 100.0) AS unit_cost,
               printf('%.2f', p.unit_price_minor / 100.0) AS unit_price,
               printf('%.2f', (p.stock_on_hand * p.unit_cost_minor) / 100.0) AS value,
               CASE WHEN p.stock_on_hand <= p.reorder_point THEN 'yes' ELSE 'no' END
                   AS below_reorder
          FROM parts p
         WHERE p.is_active = 1
         ORDER BY p.sku
    """,
    "stock-counts": """
        SELECT substr(sc.counted_at, 1, 10) AS counted_at, p.sku, p.name, p.part_class,
               sc.shelf_before, sc.counted, sc.variance, sc.reason, sc.actor
          FROM stock_counts sc
          JOIN parts p ON p.id = sc.part_id
         ORDER BY sc.counted_at DESC, p.sku
    """,
    "warranty": projection("""
        SELECT q.month, c.code AS customer_code,
               sum(q.priced) AS quotations,
               render_money(sum(q.covered_minor), q.currency) AS covered
          FROM pricing q
          JOIN work_orders w ON w.id = q.work_order_id
          JOIN customers c ON c.id = w.customer_id
         WHERE q.covered_minor <> 0
         GROUP BY month, c.id
         ORDER BY month DESC, covered DESC
    """),
    "stock-classes": """
        SELECT part_class,
               count(*) AS parts,
               sum(stock_on_hand) AS units,
               printf('%.2f', coalesce(sum(stock_on_hand * unit_cost_minor), 0) / 100.0)
                   AS value,
               sum(CASE WHEN stock_on_hand <= reorder_point THEN 1 ELSE 0 END) AS low_parts
          FROM parts
         WHERE is_active = 1
         GROUP BY part_class
         ORDER BY value DESC, part_class
    """,
}
