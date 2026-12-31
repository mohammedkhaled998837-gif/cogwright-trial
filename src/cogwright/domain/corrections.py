"""The route back to a bill and the price evidence for a dated correction."""

from __future__ import annotations

import json
from datetime import date

from cogwright.specs.clock import Clock, start_of_next_day, to_iso
from cogwright.specs.enums import InvoiceState, RateClass, WorkOrderState
from cogwright.specs.errors import RuleViolationError, ValidationError
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import Invoice
from cogwright.specs.records.catalogue import Part
from cogwright.specs.records.work import WorkOrder
from cogwright.store.database import Database
from cogwright.store.invoicing import InvoiceRepository


def next_step(database: Database, order: WorkOrder) -> str:
    """Point at a command the clerk can actually run for this job."""
    number = order.number
    bill = InvoiceRepository(database).for_work_order(order.id)
    if bill and bill.state is not InvoiceState.VOID:
        if bill.paid.minor or bill._credited.minor or bill._written_off.minor:
            return adjustment_commands(bill)
        return f"cogwright billing void {bill.number}"
    if order.state is WorkOrderState.RELEASED:
        if bill:
            return f'cogwright work-order move {number} --to in_progress --reason "correction"'
        return f"cogwright billing invoice {number}"
    if order.state is WorkOrderState.ON_HOLD:
        return f"cogwright work-order resume {number}"
    if order.state in (WorkOrderState.DRAFT, WorkOrderState.INTAKE):
        return f"cogwright work-order diagnose {number}"
    if order.state is WorkOrderState.QUOTED:
        return f"cogwright billing accept {number}"
    if order.state is WorkOrderState.DIAGNOSED:
        return f"cogwright billing quote {number}"
    target = {WorkOrderState.IN_PROGRESS: "inspection", WorkOrderState.INSPECTION: "released"}
    return f"cogwright work-order move {number} --to {target.get(order.state, 'in_progress')}"


def adjustment_commands(bill: Invoice) -> str:
    suffix = f'{bill.number} --amount <amount> --reason "correction"'
    if bill._written_off.minor and bill.outstanding.is_zero:
        return "cogwright report write-offs"
    if bill.state is InvoiceState.CREDITED:
        return "cogwright billing invoices"
    if not bill.paid.minor and not bill._credited.minor:
        return f"cogwright billing void {bill.number}"
    down = f"cogwright billing credit {suffix}"
    if bill.paid.minor:
        if bill.outstanding.is_zero:
            down = f"cogwright billing refund {suffix} then {down}"
        return f"cogwright billing supplement {suffix} or {down}"
    return down


def reduction_commands(bill: Invoice, amount: Money) -> str:
    """Refund only the part of a proposed credit already collected."""
    difference = amount - bill.outstanding
    if difference.minor > bill.paid.minor:
        return "Run cogwright billing invoices"
    credit = (
        f'cogwright billing credit {bill.number} --amount {amount.render()} --reason "correction"'
    )
    if difference.minor <= 0:
        return f"Run {credit}"
    return (
        f"refund first. Run cogwright billing refund {bill.number} "
        f'--amount {difference.render()} --reason "correction" then {credit}'
    )


def work_day(text: str, clock: Clock) -> date:
    try:
        day = date.fromisoformat(text)
    except ValueError as error:
        raise ValidationError("work day must be YYYY-MM-DD") from error
    if day > clock.today():
        raise RuleViolationError("work cannot be dated in the future", day=text)
    return day


def historical_rate(
    database: Database, clock: Clock, order: WorkOrder, day: date, rate_class: RateClass
) -> Money:
    """The last rate set that shop day, or a surviving line if the card predates the log."""
    rate = database.scalar(
        """SELECT json_extract(payload,'$.hourly_rate') FROM audit_log
           WHERE action='labour_rate.set' AND entity_id=? AND json_extract(payload,'$.currency')=?
             AND at<? ORDER BY at DESC,id DESC LIMIT 1""",
        (rate_class.value, order.currency, to_iso(start_of_next_day(day, clock.zone))),
    )
    if rate is not None:
        return Money.parse(str(rate), order.currency)
    captured = database.query(
        """SELECT rate_minor FROM work_order_labour
           WHERE work_order_id=? AND rate_class=? AND performed_on=?
           UNION SELECT rate_minor FROM booking_returns
           WHERE work_order_id=? AND rate_class=? AND booked_on=?""",
        (order.id, rate_class.value, str(day)) * 2,
    )
    if len(captured) == 1:
        return Money(int(captured[0][0]), order.currency)
    raise RuleViolationError(
        f"No {rate_class.value} rate evidenced on {day}. Run cogwright billing lines {order.number}"
    )


def historical_part(
    database: Database, clock: Clock, order: WorkOrder, day: date, part: Part
) -> tuple[Money, Money]:
    """Replay the catalogue up to the work day, including class-wide percentage rises."""
    end = to_iso(start_of_next_day(day, clock.zone))
    events = database.query(
        """SELECT action, entity_id, payload FROM audit_log
           WHERE at<? AND ((entity_id=? AND action IN ('part.register','part.update'))
                         OR action='catalogue.raise_prices') ORDER BY at,id""",
        (end, part.id),
    )
    price = cost = None
    for event in events:
        data = json.loads(event["payload"])
        if event["action"] == "catalogue.raise_prices":
            if price is not None and part.sku in event["entity_id"].split(","):
                price = Money(price.minor * (100 + data["percent"]) // 100, part.currency)
            continue
        if "price" in data:
            price = Money.parse(data["price"], part.currency)
        if "unit_price" in data:
            price = Money.parse(data["unit_price"].split()[-1], part.currency)
        if "unit_cost" in data:
            cost = Money.parse(data["unit_cost"].split()[-1], part.currency)
    # Earlier releases logged only the selling price at registration.
    if cost is None or price is None:
        captured = database.query_one(
            """SELECT unit_price_minor, unit_cost_minor FROM work_order_parts
               WHERE work_order_id=? AND part_id=? AND shop_day(recorded_at,?)=?
               UNION SELECT unit_price_minor, unit_cost_minor FROM booking_returns
               WHERE work_order_id=? AND part_id=? AND shop_day(booked_on,?)=?""",
            (order.id, part.id, clock.zone, str(day)) * 2,
        )
        if captured:
            price = price or Money(int(captured[0]), part.currency)
            cost = cost or Money(int(captured[1]), part.currency)
        elif not database.scalar(
            """SELECT 1 FROM audit_log WHERE entity_id=? AND action='part.update'
               AND at>=? AND json_extract(payload,'$.unit_cost') IS NOT NULL""",
            (part.id, end),
        ):
            cost = part.unit_cost
    if cost is None or price is None:
        raise RuleViolationError(
            f"No price and cost evidenced on {day}. Run cogwright billing lines {order.number}"
        )
    return price, cost
