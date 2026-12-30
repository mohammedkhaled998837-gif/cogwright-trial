"""The forward-looking shapes have their own module, and the old imports still work."""

from __future__ import annotations

from cogwright.domain import (
    report_credit_types,
    report_forecast_types,
    report_money_types,
    report_types,
)


def test_the_forecast_shapes_are_reachable_from_the_old_module() -> None:
    """Everything that imported them from report_types keeps working."""
    assert report_types.ForecastWeek is report_forecast_types.ForecastWeek
    assert report_types.ForecastAccount is report_forecast_types.ForecastAccount
    assert report_types.ReminderBill is report_forecast_types.ReminderBill


def test_the_credit_shapes_are_reachable_from_the_money_types() -> None:
    assert report_money_types.CreditNoteRow is report_credit_types.CreditNoteRow
    assert report_money_types.CreditReason is report_credit_types.CreditReason
    assert report_money_types.CreditAccount is report_credit_types.CreditAccount
