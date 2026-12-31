"""Posting dates are shop days. The audit clock always records entry time."""

from __future__ import annotations

from datetime import date

from cogwright.specs.clock import Clock, day_of, from_iso, start_of_day, start_of_next_day, to_iso
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import Invoice
from cogwright.store.database import Database
from cogwright.store.movements import movements, projection


def posting_stamp(database: Database, clock: Clock, on: str | None = None) -> str:
    now = clock.now()
    today = day_of(now, clock.zone)
    try:
        day = today if on is None else date.fromisoformat(on)
    except ValueError as error:
        raise ValidationError("posting date must be YYYY-MM-DD", date=on) from error
    if day > today:
        raise RuleViolationError("money cannot be posted in the future", day=str(day))
    require_open(database, day)
    if day == today:
        return to_iso(now)
    return to_iso(start_of_day(day, clock.zone))


def require_open(database: Database, day: date) -> None:
    month = day.isoformat()[:7]
    if database.scalar("SELECT 1 FROM closed_months WHERE month = ?", (month,)):
        raise RuleViolationError("the posting month is closed", month=month, day=str(day))


def payment_date(
    database: Database, clock: Clock, invoice: Invoice, on: str | None
) -> tuple[str, str | None]:
    """An earlier payment needs a bill for this very quote on the actual day."""
    stamp = posting_stamp(database, clock, on)
    if not invoice.issued_at or stamp >= invoice.issued_at:
        return stamp, None
    day = day_of(from_iso(stamp), clock.zone)
    end = to_iso(start_of_next_day(day, clock.zone))
    if invoice.issued_at < end:
        return invoice.issued_at, None
    if invoice.supplement_to:
        raise RuleViolationError(
            f"payment predates the supplement. Run cogwright billing pay {invoice.number} "
            "--amount <amount> --on YYYY-MM-DD"
        )
    original = database.query_one(
        """SELECT id,issued_at FROM invoices
           WHERE quotation_id=? AND work_order_id=? AND issued_at<? AND voided_at>=?
             AND NOT EXISTS (SELECT 1 FROM audit_log a WHERE a.entity='invoice'
                 AND a.entity_id=invoices.id AND a.action='invoice.issue'
                 AND json_extract(a.payload,'$.original_invoice_id') IS NOT NULL)
           ORDER BY issued_at DESC,rowid DESC LIMIT 1""",
        (invoice.quotation_id, invoice.work_order_id, end, stamp),
    )
    if original is None:
        raise RuleViolationError(
            "payment predates the invoice", day=str(day), issued_at=invoice.issued_at
        )
    return max(stamp, str(original["issued_at"])), str(original["id"])


_DAYS = projection("""
SELECT day, sum(delta) AS change, sum(loss) AS loss, max(at) AS last_at
  FROM movements WHERE work_order_id = :job GROUP BY day ORDER BY day
""")


def recoveries(
    database: Database, clock: Clock, invoice: Invoice, stamp: str, amount: Money, recovered: Money
) -> list[tuple[str, Money]]:
    """A late entry can only reverse a write-off once that loss exists."""
    day = day_of(from_iso(stamp), clock.zone)
    if day == clock.today():
        return [(stamp, recovered)] if recovered.minor else []
    balance = loss = restored = 0
    parts: list[tuple[str, Money]] = []
    rows = movements(database, _DAYS, zone=clock.zone, job=invoice.work_order_id)
    for index, row in enumerate(rows):
        balance += row["change"]
        loss += row["loss"]
        if index + 1 < len(rows) and rows[index + 1]["day"] <= str(day):
            continue
        short = amount.minor - balance - restored
        if short <= 0:
            continue
        if short + restored > min(loss, recovered.minor):
            raise RuleViolationError("payment exceeds the debt on that day", day=str(day))
        when = max(stamp, row["last_at"])
        require_open(database, day_of(from_iso(when), clock.zone))
        parts.append((when, Money(short, invoice.currency)))
        restored += short
    return parts


def payment_reference(
    database: Database, reference: str | None, stamp: str, actor: str | None = None
) -> None:
    """Reserve a supplied receipt reference in the payment's own transaction."""
    if reference is None:
        return
    reference = reference.strip()
    if not reference:
        raise ValidationError("payment reference cannot be blank")
    if database.scalar("SELECT 1 FROM payment_references WHERE reference = ?", (reference,)):
        raise RuleViolationError("payment reference already recorded", reference=reference)
    if actor is None:
        return
    database.execute(
        "INSERT INTO payment_references(reference, paid_at, actor) VALUES (?, ?, ?)",
        (reference, stamp, actor),
    )
