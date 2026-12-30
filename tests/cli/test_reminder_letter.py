"""The reminder as a letter: what it says, and what it refuses to say."""

from __future__ import annotations

from cogwright.cli.commands.customer_reminder import letter_for
from cogwright.domain.report_forecast_types import ReminderBill
from cogwright.specs.money import Money


def test_the_letter_names_each_bill_and_closes_on_the_total() -> None:
    """The account is being asked for one figure, so the letter ends on it."""
    bills = [
        ReminderBill(
            number="INV-1", due_at="2026-03-01T05:06:07.890Z", outstanding=Money(5000, "USD")
        ),
        ReminderBill(
            number="INV-2", due_at="2026-03-08T05:06:07.890Z", outstanding=Money(2538, "USD")
        ),
    ]

    letter = letter_for("ACME", bills)

    assert "Dear ACME," in letter
    assert "INV-1" in letter and "2026-03-01" in letter
    assert "INV-2" in letter
    assert "Total outstanding: USD 75.38" in letter


def test_the_letter_says_nothing_about_what_is_not_late() -> None:
    """Only the bills handed to it appear: the letter cannot name one that is not overdue."""
    bills = [
        ReminderBill(
            number="INV-9", due_at="2026-03-01T05:06:07.890Z", outstanding=Money(100, "USD")
        )
    ]

    letter = letter_for("ACME", bills)

    assert "INV-9" in letter
    assert letter.count("INV-") == 1
