"""Reports: the shop's own numbers, shaped for a human to read.

The queries live in the store layer and return aggregates; this module turns them
into typed rows and adds the two judgements a report needs - the ageing bucket and
the reporting window. It never writes, so it records nothing.

One honest limitation, stated in the docs and in the output: labour is reported at
what it was charged, because Cogwright does not hold a technician cost rate. Parts
margin is therefore a true margin; labour is revenue.
"""

from __future__ import annotations

from cogwright.domain.report_buckets import AGING_BUCKETS, aging_bucket
from cogwright.domain.report_money_types import (
    BookRow,
    BookSummary,
    RecoveryBucket,
    RecoveryTotal,
)
from cogwright.domain.report_types import (
    RECEIVABLE_BUCKETS,
    AgingBoardRow,
    JobMarginRow,
    LabourSummary,
    MaintenanceRow,
    MarginRow,
    OverdueRow,
    QuotationRow,
    ReceivableRow,
    RevenueRow,
    StockRow,
    TurnaroundReport,
    WarrantyMonth,
    WipRow,
    receivable_bucket,
)
from cogwright.domain.report_writeoff_types import (
    WriteOffNetRow,
    WrittenOffBucket,
    WrittenOffRow,
    WrittenOffTotal,
)
from cogwright.domain.reports_cash import CashReports
from cogwright.domain.reports_close import CloseReports
from cogwright.domain.reports_document import DocumentReports
from cogwright.domain.reports_floor import FloorReports
from cogwright.domain.reports_money import MoneyReports
from cogwright.domain.reports_quality import QualityReports
from cogwright.domain.reports_quotes import QuoteReports
from cogwright.domain.reports_stock import StockReports
from cogwright.domain.reports_value import ValueReports

#: Ageing buckets for work in progress, in days, upper bound exclusive.


class ReportService(
    FloorReports,
    ValueReports,
    DocumentReports,
    QuoteReports,
    CloseReports,
    QualityReports,
    StockReports,
    CashReports,
    MoneyReports,
):
    """Read-only reporting over the shop's own data."""

    # -- work in progress -------------------------------------------------

    # -- the period close ------------------------------------------------

    # -- performance ------------------------------------------------------


__all__ = [
    "AGING_BUCKETS",
    "RECEIVABLE_BUCKETS",
    "AgingBoardRow",
    "BookRow",
    "BookSummary",
    "JobMarginRow",
    "LabourSummary",
    "MaintenanceRow",
    "MarginRow",
    "OverdueRow",
    "QuotationRow",
    "ReceivableRow",
    "RecoveryBucket",
    "RecoveryTotal",
    "ReportService",
    "RevenueRow",
    "StockRow",
    "TurnaroundReport",
    "WarrantyMonth",
    "WipRow",
    "WriteOffNetRow",
    "WrittenOffBucket",
    "WrittenOffRow",
    "WrittenOffTotal",
    "aging_bucket",
    "receivable_bucket",
]
