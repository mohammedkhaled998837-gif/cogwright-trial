"""The whole report as one document, for a caller that wants every section at once."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from cogwright.specs.money import Money


class DocumentReports:
    """The whole report as one document, for a caller that wants every section at once."""

    #: Supplied by the report service this is mixed into.
    _queries: Any
    currency: str
    labour_revenue: Any
    maintenance_due: Any
    overdue_invoices: Any
    parts_margin: Any
    recovery_totals: Any
    revenue_by_customer: Any
    state_counts: Any
    stock_value: Any
    turnaround: Any
    warranty_exposure: Any
    work_in_progress: Any
    write_off_net: Any
    written_off_totals: Any
    written_offs: Any
    _since: Callable[..., str]
    _money: Callable[[int | None], Money]
    _window: Callable[..., tuple[Any, Any]]

    def to_json(self) -> dict[str, Any]:
        """One document holding every report, for a dashboard or a nightly export."""
        return {
            "work_in_progress": [
                {
                    "number": row.number,
                    "state": row.state,
                    "priority": row.priority,
                    "customer": row.customer_code,
                    "serial": row.serial_number,
                    "days_open": row.days_open,
                    "bucket": row.bucket,
                }
                for row in self.work_in_progress()
            ],
            "states": self.state_counts(),
            "turnaround": {
                "jobs": self.turnaround().jobs,
                "average_days": self.turnaround().average_days,
                "worst_days": self.turnaround().worst_days,
            },
            "parts_margin": [
                {
                    "sku": row.sku,
                    "quantity": row.quantity,
                    "revenue": row.revenue.render(),
                    "cost": row.cost.render(),
                    "margin": row.margin.render(),
                }
                for row in self.parts_margin()
            ],
            "labour": {
                "lines": self.labour_revenue().lines,
                "hours": self.labour_revenue().hours,
                "value": self.labour_revenue().value.render(),
            },
            "stock_value": self.stock_value().render(),
            "warranty": [
                {"month": row.month, "quotations": row.quotations, "covered": row.covered.render()}
                for row in self.warranty_exposure()
            ],
            "revenue_by_customer": [
                {
                    "customer": row.customer_code,
                    "invoices": row.invoices,
                    "invoiced": row.invoiced.render(),
                    "outstanding": row.outstanding.render(),
                }
                for row in self.revenue_by_customer()
            ],
            "maintenance_due": [
                {
                    "serial": row.serial_number,
                    "running": row.running.render(),
                    "due_at": row.due_at.render(),
                    "remaining": row.remaining.render(),
                }
                for row in self.maintenance_due()
            ],
            "overdue_invoices": [
                {"number": row.number, "due_at": row.due_at, "due": row.due.render()}
                for row in self.overdue_invoices()
            ],
            "write_off_net": [
                {
                    "customer": row.customer_code,
                    "write_offs": row.write_offs,
                    "written_off": row.written_off.render(),
                    "recoveries": row.recoveries,
                    "recovered": row.recovered.render(),
                    "net": row.net.render(),
                }
                for row in self.write_off_net()
            ],
            "recovery_totals": [
                {
                    "customer": row.customer_code,
                    "recoveries": row.recoveries,
                    "recovered": row.recovered.render(),
                    "last_recovered_at": row.last_recovered_at,
                }
                for row in self.recovery_totals()
            ],
            "written_off_totals": [
                {
                    "customer": row.customer_code,
                    "write_offs": row.write_offs,
                    "written_off": row.written_off.render(),
                    "last_written_off_at": row.last_written_off_at,
                }
                for row in self.written_off_totals()
            ],
            "written_off_invoices": [
                {
                    "number": row.number,
                    "customer": row.customer_code,
                    "written_off": row.written_off.render(),
                    "outstanding": row.outstanding.render(),
                }
                for row in self.written_offs()
            ],
        }
