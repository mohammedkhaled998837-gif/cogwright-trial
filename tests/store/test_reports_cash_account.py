"""The per-account cash reads: their spans, and the class that carries them."""

from __future__ import annotations

import pytest

from cogwright.store.database import Database
from cogwright.store.reports_cash import CashQueries
from cogwright.store.reports_cash_account import CASH_SPANS, CashByAccount


def test_both_spans_are_expressions_over_the_column_they_are_given() -> None:
    """A span is a format string, so the column is the only thing a caller can put in it."""
    assert set(CASH_SPANS) == {"month", "week"}
    for expression in CASH_SPANS.values():
        assert "{column}" in expression
        assert ";" not in expression


def test_the_cash_queries_carry_the_account_reads() -> None:
    """The class the reports call still answers the per-site and per-customer reads."""
    assert issubclass(CashQueries, CashByAccount)
    assert hasattr(CashQueries, "cash_by_site")
    assert hasattr(CashQueries, "cash_by_customer")


def test_an_unknown_span_is_refused_by_both_reads(database: Database) -> None:
    """One guard for the two reads: neither can be handed a span the module does not know."""
    queries = CashQueries(database)
    with pytest.raises(ValueError, match="unknown span"):
        queries.cash_by_site(span="quarter")
    with pytest.raises(ValueError, match="unknown span"):
        queries.cash_by_customer(span="quarter")
