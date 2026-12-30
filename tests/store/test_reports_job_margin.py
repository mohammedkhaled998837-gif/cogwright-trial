"""The job margin queries: three groupings of one figure."""

from __future__ import annotations

from cogwright.store.reports import ReportQueries
from cogwright.store.reports_job_margin import _JOB_MARGIN_BY_MONTH_SQL, JobMarginQueries


def test_the_margin_sql_measures_labour_and_parts_against_their_cost() -> None:
    """Margin is revenue minus cost, and both halves are in the one statement."""
    assert "rate_minor" in _JOB_MARGIN_BY_MONTH_SQL
    assert "unit_cost_minor" in _JOB_MARGIN_BY_MONTH_SQL
    assert "GROUP BY" in _JOB_MARGIN_BY_MONTH_SQL


def test_the_report_queries_carry_the_job_margin_reads() -> None:
    """The composed query object still answers all three groupings."""
    assert issubclass(ReportQueries, JobMarginQueries)
    for name in ("job_margin", "job_margin_by_site", "job_margin_by_customer"):
        assert hasattr(ReportQueries, name)
