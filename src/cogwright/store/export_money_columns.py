"""The money export columns: what each trail carries, in the order an accountant reads it."""

from __future__ import annotations

PAYMENTS = (
    "invoice_number",
    "customer_code",
    "paid_at",
    "amount",
    "actor",
)

CREDIT_NOTES = (
    "invoice_number",
    "customer_code",
    "credited_at",
    "amount",
    "reason",
    "actor",
)

WRITE_OFFS = (
    "invoice_number",
    "customer_code",
    "written_off_at",
    "amount",
    "reason",
    "actor",
)

BOOK = (
    "customer_code",
    "invoices",
    "outstanding",
    "write_offs",
    "written_off",
    "recoveries",
    "recovered",
    "net",
)

AGING = (
    "customer_code",
    "customer_name",
    "current",
    "1_30",
    "31_60",
    "61_90",
    "90_plus",
    "total",
)

REFUNDS = (
    "invoice_number",
    "customer_code",
    "refunded_at",
    "amount",
    "reason",
    "actor",
)

CREDIT = (
    "customer_code",
    "customer_name",
    "currency",
    "credit_limit",
    "open_balance",
    "headroom",
    "open_invoices",
    "over_limit",
)

JOB_MARGIN = (
    "work_order",
    "state",
    "customer_code",
    "labour",
    "parts",
    "parts_cost",
    "margin",
)

CHASES = (
    "month",
    "notices",
    "invoices",
    "chased",
)

QUOTES_OPEN = (
    "work_order",
    "revision",
    "state",
    "customer",
    "total",
    "expires_at",
)

REORDER_LIST = (
    "sku",
    "name",
    "on_hand",
    "reorder_point",
    "short_value",
)

CONDITION_MODELS = (
    "manufacturer",
    "model_code",
    "monitored",
    "with_readings",
)

LABOUR_TECHNICIANS = (
    "technician",
    "lines",
    "hours",
    "value",
)

TAX_SITES = (
    "customer",
    "site",
    "name",
    "bills",
    "charged",
)

CLOSE_YEARS = (
    "year",
    "bills",
    "invoiced",
)

WARRANTY_MODELS = (
    "manufacturer",
    "model_code",
    "quotations",
    "covered",
)

MAINTENANCE_MODELS = (
    "manufacturer",
    "model_code",
    "units",
    "hours_left",
)

WIP_SITES = (
    "customer",
    "site",
    "name",
    "jobs",
    "on_parts",
)

LABOUR_RATE_CLASSES = (
    "rate_class",
    "lines",
    "hours",
    "value",
)

WIP_TECHNICIANS = (
    "technician",
    "jobs",
    "hours",
)

COLLECTION_MONTHS = (
    "month",
    "paid_invoices",
    "average_days",
    "worst_days",
)

REVENUE = (
    "month",
    "currency",
    "invoices",
    "invoiced",
    "tax",
    "before_tax",
)

CASH = (
    "month",
    "currency",
    "receipts",
    "received",
    "refunds",
    "refunded",
    "net",
)

RECOVERIES = (
    "invoice_number",
    "customer_code",
    "recovered_at",
    "amount",
    "actor",
)

CASH_WEEKS = (
    "week",
    "currency",
    "receipts",
    "received",
    "refunds",
    "refunded",
    "net",
)

REVENUE_QUARTERS = (
    "quarter",
    "currency",
    "invoices",
    "invoiced",
    "tax",
    "before_tax",
)

BOOK_MONTHS = (
    "month",
    "currency",
    "write_offs",
    "written_off",
    "recoveries",
    "recovered",
    "net",
)

REFUND_REASONS = (
    "reason",
    "refunds",
    "refunded",
    "last_refunded_at",
)

WRITE_OFF_MONTHS = (
    "month",
    "currency",
    "write_offs",
    "written_off",
)

RECOVERY_MONTHS = (
    "month",
    "currency",
    "recoveries",
    "recovered",
)

WIP_CUSTOMERS = (
    "customer_code",
    "customer_name",
    "jobs",
    "oldest_days",
    "waiting_on_parts",
)

QUOTES_CUSTOMERS = (
    "customer_code",
    "customer_name",
    "quotations",
    "value",
    "soonest_expires_at",
)

REWORK_TECHNICIANS = (
    "technician",
    "releases",
    "reworks",
    "rate_percent",
    "average_days_to_return",
)

REWORK_SITES = (
    "customer",
    "site",
    "name",
    "releases",
    "reworks",
    "rate_percent",
    "average_days_to_return",
)

LABOUR_MONTHS = (
    "month",
    "lines",
    "hours",
    "value",
)

REPEAT_FAULT_CODES = (
    "defect_code",
    "findings",
    "repeats",
    "repeat_percent",
)

SERVICE_DUE_UNITS = (
    "customer",
    "site",
    "serial_number",
    "tag",
    "model_code",
    "status",
    "running_hours",
    "hours_left",
    "service_due",
)

CONDITION_MONTHS = (
    "month",
    "kind",
    "readings",
    "average",
    "lowest",
    "highest",
)

PARTS_USAGE = (
    "sku",
    "name",
    "quantity",
    "cost",
    "charged",
    "margin",
)

SITE_MONEY = (
    "customer",
    "site",
    "name",
    "bills",
    "invoiced",
    "paid",
    "outstanding",
)

REPEAT_FAULT_UNITS = (
    "customer",
    "site",
    "serial_number",
    "model_code",
    "findings",
    "repeats",
)

CONDITION_KINDS = (
    "kind",
    "readings",
    "units",
    "average",
    "worst",
)

QUOTE_MONTHS = (
    "month",
    "quotations",
    "labour",
    "parts",
    "total",
)

INVOICE_MONTHS = (
    "month",
    "bills",
    "invoiced",
    "tax",
    "paid",
)

LABOUR_DAYS = (
    "day",
    "lines",
    "hours",
    "value",
)

TOOL_USAGE = (
    "serial",
    "name",
    "kind",
    "readings",
    "last_used",
)

AGING_SITES = (
    "customer",
    "site",
    "name",
    "current",
    "1_30",
    "31_60",
    "61_90",
    "90_plus",
    "total",
)

CREDIT_MONTHS = (
    "month",
    "notes",
    "credited",
)

REFUND_MONTHS = (
    "month",
    "refunds",
    "refunded",
)

WRITE_OFF_REASONS = (
    "reason",
    "write_offs",
    "written_off",
)

QUOTE_STATES = (
    "state",
    "quotations",
    "labour",
    "parts",
    "total",
)

TECHNICIAN_MONTHS = (
    "month",
    "technician",
    "hours",
    "value",
)

SITE_WORK = (
    "customer",
    "site",
    "name",
    "jobs",
    "open_jobs",
    "invoiced",
)

MONEY_COLUMNS: dict[str, tuple[str, ...]] = {
    "payments": PAYMENTS,
    "credit-notes": CREDIT_NOTES,
    "write-offs": WRITE_OFFS,
    "book": BOOK,
    "aging": AGING,
    "refunds": REFUNDS,
    "credit": CREDIT,
    "cash": CASH,
    "quotes-open": QUOTES_OPEN,
    "reorder-list": REORDER_LIST,
    "condition-models": CONDITION_MODELS,
    "labour-technicians": LABOUR_TECHNICIANS,
    "tax-sites": TAX_SITES,
    "close-years": CLOSE_YEARS,
    "warranty-models": WARRANTY_MODELS,
    "maintenance-models": MAINTENANCE_MODELS,
    "wip-sites": WIP_SITES,
    "labour-rate-classes": LABOUR_RATE_CLASSES,
    "wip-technicians": WIP_TECHNICIANS,
    "collection-months": COLLECTION_MONTHS,
    "revenue": REVENUE,
    "chases": CHASES,
    "job-margin": JOB_MARGIN,
    "recoveries": RECOVERIES,
    "cash-weeks": CASH_WEEKS,
    "revenue-quarters": REVENUE_QUARTERS,
    "book-months": BOOK_MONTHS,
    "refund-reasons": REFUND_REASONS,
    "write-off-months": WRITE_OFF_MONTHS,
    "recovery-months": RECOVERY_MONTHS,
    "wip-customers": WIP_CUSTOMERS,
    "quotes-customers": QUOTES_CUSTOMERS,
    "rework-technicians": REWORK_TECHNICIANS,
    "rework-sites": REWORK_SITES,
    "labour-months": LABOUR_MONTHS,
    "repeat-fault-codes": REPEAT_FAULT_CODES,
    "service-due-units": SERVICE_DUE_UNITS,
    "condition-months": CONDITION_MONTHS,
    "parts-usage": PARTS_USAGE,
    "site-money": SITE_MONEY,
    "repeat-fault-units": REPEAT_FAULT_UNITS,
    "condition-kinds": CONDITION_KINDS,
    "quote-months": QUOTE_MONTHS,
    "invoice-months": INVOICE_MONTHS,
    "labour-days": LABOUR_DAYS,
    "tool-usage": TOOL_USAGE,
    "aging-sites": AGING_SITES,
    "credit-months": CREDIT_MONTHS,
    "refund-months": REFUND_MONTHS,
    "write-off-reasons": WRITE_OFF_REASONS,
    "quote-states": QUOTE_STATES,
    "technician-months": TECHNICIAN_MONTHS,
    "site-work": SITE_WORK,
}
