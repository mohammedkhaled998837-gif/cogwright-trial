"""The money reports: what was written off, what came back, and what the book holds.

Kept apart from the operational reports because these answer a different question - what
the shop is owed and what it has given up - and because a module that holds one subject
stays readable.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from cogwright.domain.report_credit_types import (
    CreditAccount,
    CreditMonth,
    CreditNoteRow,
    CreditPeriod,
    CreditReason,
)
from cogwright.domain.report_money_types import (
    RecoveryMonth,
    RecoverySite,
    RecoveryTotal,
    RevenueMonth,
    RevenuePeriod,
)
from cogwright.domain.report_money_types_chase import (
    OverdueCustomer,
    OverdueSite,
    OverdueStep,
)
from cogwright.domain.report_types import (
    ForecastAccount,
    ForecastSite,
    ForecastWeek,
    ReminderBill,
    days_past,
)
from cogwright.domain.report_types_stock import OverdueRow
from cogwright.domain.reports_base import ReportBase
from cogwright.domain.reports_chases_domain import ChaseReports
from cogwright.domain.reports_money_book import BookReports
from cogwright.domain.reports_money_helpers import period_label
from cogwright.domain.reports_writeoffs import WriteOffReports
from cogwright.specs.clock import day_of, start_of_day, to_iso, zone_shift
from cogwright.specs.collections import LADDER, step_for
from cogwright.specs.errors import ValidationError

#: The bands a credit limit is read in, worst first. The order is fixed here so the report,
#: the JSON and the table can never print the same accounts in a different order.


class MoneyReports(BookReports, ChaseReports, WriteOffReports, ReportBase):
    """What the book holds, and every decision that moved money out of it."""

    #: Supplied by the quotation reports this is mixed into, which own the bill list.
    overdue_invoices: Callable[..., list[OverdueRow]]

    def recoveries_by_site(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RecoverySite]:
        """Money that came back per site, the biggest recovery first.

        Read beside the write-offs per site, this is the one report that says which address
        the shop gave up on and then heard from again.
        """
        start, end = self._window(since, until)
        return [
            RecoverySite(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                recoveries=int(row["recoveries"]),
                recovered=self._money(row["recovered_minor"]),
                last_recovered_at=str(row["last_recovered_at"]),
            )
            for row in self._queries.recoveries_by_site(since=start, until=end)
        ]

    def recovery_totals(
        self,
        *,
        days: int | None = None,
        since: str | None = None,
        until: str | None = None,
    ) -> list[RecoveryTotal]:
        """What came back after the shop gave up, per account, over a window of days.

        The window is on the day the money arrived, not the day the bill was written off: a
        recovery is news on the day it lands, which is when somebody will want to hear it.
        """
        if days is not None and days < 1:
            raise ValidationError("the window must be at least one day", days=days)
        start, end = self._window(since, until)
        if days is not None:
            start = self._since(days)
        return [
            RecoveryTotal(
                customer_code=str(row["customer_code"]),
                recoveries=int(row["recoveries"]),
                recovered=self._money(row["recovered_minor"]),
                last_recovered_at=str(row["last_recovered_at"]),
            )
            for row in self._queries.recovery_totals(since=start, until=end)
        ]

    def recoveries_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RecoveryMonth]:
        """What came back each month, newest first."""
        start, end = self._window(since, until)
        return [
            RecoveryMonth(
                month=str(row["month"]),
                recoveries=int(row["recoveries"]),
                recovered=self._money(row["recovered_minor"]),
            )
            for row in self._queries.recoveries_by_month(since=start, until=end)
        ]

    def revenue_by_month(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RevenueMonth]:
        """What was invoiced each month, newest first."""
        start, end = self._window(since, until)
        return [
            RevenueMonth(
                month=str(row["month"]),
                invoices=int(row["invoices"]),
                invoiced=self._money(row["invoiced_minor"]),
                tax=self._money(row["tax_minor"]),
            )
            for row in self._queries.revenue_by_month(since=start, until=end)
        ]

    def revenue_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RevenuePeriod]:
        """What was invoiced each calendar quarter, newest first.

        A quarter is the three month rows added up, never a second reading of the book, so
        the quarter report and the month report can never disagree about the same stretch of
        trading. A quarter with no bill in it is simply absent rather than printed as zero:
        the report lists the quarters the shop traded in.
        """
        return self._roll_up_revenue(self.revenue_by_month(since=since, until=until), "quarter")

    def revenue_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RevenuePeriod]:
        """What was invoiced each calendar year, newest first.

        The same month rows as the quarter report, added up twelve at a time. An owner
        comparing this year with the last one wants the two figures side by side, and that
        is what this prints.
        """
        return self._roll_up_revenue(self.revenue_by_month(since=since, until=until), "year")

    def _roll_up_revenue(self, months: list[RevenueMonth], span: str) -> list[RevenuePeriod]:
        """Add the month rows up into the period named by `span`, newest first.

        The figures are summed in minor units and turned back into money once, so a quarter
        is exactly its months and never a rounded copy of them.
        """
        grouped: dict[str, list[RevenueMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            RevenuePeriod(
                period=period,
                invoices=sum(row.invoices for row in rows),
                invoiced=self._money(sum(row.invoiced.minor for row in rows)),
                tax=self._money(sum(row.tax.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def _day_start(self, as_of: datetime | None) -> datetime:
        """The instant the shop's day began, which is when a bill starts being late.

        A bill due today is not late at ten in the evening: the shop still has the day. The cut is
        the first instant of the shop's own day, so a shop east of Greenwich does not chase its
        customers a day early.
        """
        if as_of is not None:
            return start_of_day(day_of(as_of, self.clock.zone), self.clock.zone)
        return start_of_day(self.clock.today(), self.clock.zone)

    def overdue_by_site(self, *, as_of: datetime | None = None) -> list[OverdueSite]:
        """The overdue book per site, the biggest debt first.

        An account with three addresses wants the chase aimed at the one that owes. The bill
        carries the site through the job it was written for, so the sites add up to the account
        totals the other overdue report prints.
        """
        today = to_iso(self._day_start(as_of))
        return [
            OverdueSite(
                customer_code=str(row["customer_code"]),
                site_code=str(row["site_code"]),
                site_name=str(row["site_name"]),
                invoices=int(row["invoices"]),
                due=self._money(row["due_minor"]),
                oldest_due_at=str(row["oldest_due_at"]),
            )
            for row in self._queries.overdue_by_site(
                today=today, moment=to_iso(as_of) if as_of else None
            )
        ]

    def overdue_by_step(self, *, as_of: datetime | None = None) -> list[OverdueStep]:
        """The overdue book split by the notice each bill has earned, hardest rung first.

        The per-account report says who to ring; this says how deep the book has gone. A shop
        whose late money sits on the first rung is chasing politely; one with most of it on the
        final notice is deciding about a solicitor. Both add up to the same total, and the rungs
        come from the ladder the chase command sends from, so the two cannot disagree.
        """
        moment = self.clock.now() if as_of is None else as_of
        rungs: dict[str, list[tuple[int, int]]] = {}
        for row in self.overdue_invoices(as_of=as_of):
            days = days_past(row.due_at, moment, self.clock.zone)
            earned = step_for(days)
            code = "current" if earned is None else earned.code
            rungs.setdefault(code, []).append((days, row.due.minor))
        order = {step.code: step.step for step in LADDER}
        return [
            OverdueStep(
                step=code,
                invoices=len(bills),
                due=self._money(sum(minor for _days, minor in bills)),
                oldest_days=max(days for days, _minor in bills),
            )
            for code, bills in sorted(
                rungs.items(), key=lambda item: (-order.get(item[0], 0), item[0])
            )
        ]

    def overdue_by_customer(self, *, as_of: datetime | None = None) -> list[OverdueCustomer]:
        """The overdue book per account, biggest debt first.

        The invoice list answers "which bills are late"; this answers "who do we ring", which
        is the question the person with the phone actually has.
        """
        today = to_iso(self._day_start(as_of))
        return [
            OverdueCustomer(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                invoices=int(row["invoices"]),
                due=self._money(row["due_minor"]),
                oldest_due_at=str(row["oldest_due_at"]),
            )
            for row in self._queries.overdue_by_customer(
                today=today, moment=to_iso(as_of) if as_of else None
            )
        ]

    def recoveries_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RecoveryMonth]:
        """Money that came back, added up into calendar quarters, newest first."""
        return self._roll_up_recoveries(
            self.recoveries_by_month(since=since, until=until), "quarter"
        )

    def recoveries_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[RecoveryMonth]:
        """Money that came back, added up into calendar years, newest first."""
        return self._roll_up_recoveries(self.recoveries_by_month(since=since, until=until), "year")

    def _roll_up_recoveries(self, months: list[RecoveryMonth], span: str) -> list[RecoveryMonth]:
        """The month rows added up into the period named by `span`, newest first."""
        grouped: dict[str, list[RecoveryMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            RecoveryMonth(
                month=period,
                recoveries=sum(row.recoveries for row in rows),
                recovered=self._money(sum(row.recovered.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def reminder(self, customer_code: str) -> list[ReminderBill]:
        """The bills one account has let go past their due date, oldest first.

        A reminder is written from what is actually overdue, never from the whole balance: a
        bill that is not due yet is not late, and telling an account otherwise is how a
        reminder turns into an apology.
        """
        code = (customer_code or "").strip()
        if not code:
            raise ValidationError("a reminder needs an account")
        opens = to_iso(start_of_day(self.clock.today(), self.clock.zone))
        return [
            ReminderBill(
                number=str(row["number"]),
                due_at=str(row["due_at"]),
                outstanding=self._money(int(row["due_minor"])),
            )
            for row in self._queries.overdue_for_customer(code, opens)
        ]

    def forecast_by_site(self, *, weeks: int = 8) -> list[ForecastSite]:
        """The forecast read by the address the work was done at.

        A customer with three plants wants to know which one is not paying, and the site is on the
        job rather than on the bill, so it is joined through the job the bill was written for.
        """
        if weeks < 1:
            raise ValidationError("weeks must be at least one", weeks=weeks)
        today = self.clock.today()
        opens = to_iso(start_of_day(today, self.clock.zone))
        closes = to_iso(start_of_day(today + timedelta(days=7 * weeks), self.clock.zone))
        return [
            ForecastSite(
                site_code=str(row["site_code"]),
                customer_code=str(row["customer_code"]),
                currency=str(row["currency"]),
                invoices=int(row["invoices"]),
                due=self._money(int(row["due_minor"])),
            )
            for row in self._queries.forecast_by_site(opens, closes)
        ]

    def forecast_by_customer(self, *, weeks: int = 8) -> list[ForecastAccount]:
        """The same forecast, read from the other side: what each account is due to pay.

        The week view answers when the money arrives; this one answers who it comes from, which
        is the question before a week of calls. Both count the same bills and the same window.
        """
        if weeks < 1:
            raise ValidationError("weeks must be at least one", weeks=weeks)
        today = self.clock.today()
        opens = to_iso(start_of_day(today, self.clock.zone))
        closes = to_iso(start_of_day(today + timedelta(days=7 * weeks), self.clock.zone))
        return [
            ForecastAccount(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                currency=str(row["currency"]),
                invoices=int(row["invoices"]),
                due=self._money(int(row["due_minor"])),
            )
            for row in self._queries.forecast_by_customer(opens, closes)
        ]

    def credit_months(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CreditMonth]:
        """Money given back on bills, added up by the month the shop gave it back.

        The month is the shop's month, so a note written just after midnight on the first is
        counted in the month it was written in rather than the one the UTC clock was still in.
        """
        start, end = self._window(since, until)
        return [
            CreditMonth(
                month=str(row["month"]),
                notes=int(row["notes"]),
                credited=self._money(int(row["credited_minor"])),
            )
            for row in self._queries.credit_months(since=start, until=end)
        ]

    def credit_notes_by_quarter(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CreditPeriod]:
        """Money given back each calendar quarter, newest first.

        The quarter is its months added up, so the quarter and the month report cannot disagree
        about what the shop gave back. An owner watching a quarter get worse wants the figure
        beside the reason it got worse, which is what the reason report prints.
        """
        return self._roll_up_credits(self.credit_months(since=since, until=until), "quarter")

    def credit_notes_by_year(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CreditPeriod]:
        """Money given back each calendar year, newest first."""
        return self._roll_up_credits(self.credit_months(since=since, until=until), "year")

    def _roll_up_credits(self, months: list[CreditMonth], span: str) -> list[CreditPeriod]:
        """Add the month rows up into the period named by `span`, newest first."""
        grouped: dict[str, list[CreditMonth]] = {}
        for row in months:
            grouped.setdefault(period_label(row.month, span), []).append(row)
        return [
            CreditPeriod(
                period=period,
                notes=sum(row.notes for row in rows),
                credited=self._money(sum(row.credited.minor for row in rows)),
            )
            for period, rows in sorted(grouped.items(), reverse=True)
        ]

    def credit_notes_by_customer(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CreditAccount]:
        """Money given back on bills, grouped by the account it was given back to.

        The account view is the one a conversation happens over: an account with three notes and a
        reason written differently each time is still one account with a problem.
        """
        start, end = self._window(since, until)
        return [
            CreditAccount(
                customer_code=str(row["customer_code"]),
                customer_name=str(row["customer_name"]),
                notes=int(row["notes"]),
                credited=self._money(int(row["credited_minor"])),
            )
            for row in self._queries.credit_notes_by_customer(since=start, until=end)
        ]

    def credit_reasons(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CreditReason]:
        """Money given back on bills, grouped by the reason the shop gave it back for.

        A credit note is money given back on a bill that still stands, and the reason is the only
        part of it that says whether the work or the paperwork was wrong. Read by reason, the one
        that keeps coming back is the first line.
        """
        start, end = self._window(since, until)
        return [
            CreditReason(
                reason=str(row["reason"]),
                notes=int(row["notes"]),
                credited=self._money(int(row["credited_minor"])),
            )
            for row in self._queries.credit_reasons(since=start, until=end)
        ]

    def credit_notes(
        self, *, since: str | None = None, until: str | None = None
    ) -> list[CreditNoteRow]:
        """Every credit note the shop issued in the window, newest first.

        A credit note is money given back on a bill that still stands, which is why it is listed
        with the reason beside it: a run of notes on one account is a conversation about the work,
        not about the paperwork.
        """
        start, end = self._window(since, until)
        return [
            CreditNoteRow(
                credited_at=str(row["credited_at"]),
                reason=str(row["reason"]),
                invoice_number=str(row["invoice_number"]),
                customer_code=str(row["customer_code"]),
                amount=self._money(int(row["amount_minor"])),
            )
            for row in self._queries.credit_notes(since=start, until=end)
        ]

    def forecast(self, *, weeks: int = 8) -> list[ForecastWeek]:
        """What is due to arrive, week by week, over the next `weeks` weeks.

        A bill is counted in the week it falls due, not the week it was raised, because the
        question this answers is when the money arrives. Anything already settled drops out,
        so the total is what is still to come rather than what was once billed.
        """
        if weeks < 1:
            raise ValidationError("weeks must be at least one", weeks=weeks)
        today = self.clock.today()
        opens = start_of_day(today, self.clock.zone)
        closes = start_of_day(today + timedelta(days=7 * weeks), self.clock.zone)
        shift = zone_shift(opens)
        return [
            ForecastWeek(
                week=str(row["week"]),
                currency=str(row["currency"]),
                invoices=int(row["invoices"]),
                due=self._money(int(row["due_minor"])),
            )
            for row in self._queries.forecast(shift, to_iso(opens), to_iso(closes))
        ]
