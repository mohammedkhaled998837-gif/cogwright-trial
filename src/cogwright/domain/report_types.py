"""The shapes the reports answer in.

Kept apart from the service that fills them so a reader can see what a report looks like
without reading the queries that produce it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from cogwright.domain.report_forecast_types import (
    ForecastAccount,
    ForecastSite,
    ForecastWeek,
    ReminderBill,
)
from cogwright.domain.report_quality_types import (
    ClassCover,
    CollectionDays,
    CollectionMonth,
    CustomerCollection,
    DefectRepeat,
    DefectWarranty,
    ModelRepeat,
    PartCover,
    SiteRework,
    SiteUnbilled,
    StateCycle,
    StateUnbilled,
    TechnicianRework,
    TechnicianUnbilled,
    UnbilledWork,
    UnitRepeat,
)
from cogwright.domain.report_types_base import (
    _Margined,
    _share,
)
from cogwright.domain.report_types_fleet import (
    FleetModel,
    IntakeMonth,
    IntakePeriod,
    LabourMonth,
    LabourPeriod,
    MarginMonth,
    ModelWarranty,
    PartsMonth,
    PartsPeriod,
    RateClassHours,
    SiteFleet,
    SiteLabour,
    SiteMargin,
    SiteTurnaround,
    SiteWarranty,
    StatusFleet,
    TechnicianHours,
    TechnicianMonth,
    TechnicianTurnaround,
    TurnaroundPeriod,
    WarrantyPeriod,
)
from cogwright.domain.report_types_stock import (
    ClassMarginRow,
    ClassStockRow,
    ClassVariance,
    CustomerMargin,
    CustomerQuotes,
    CustomerWarranty,
    JobMarginRow,
    LabourSummary,
    MaintenanceRow,
    MarginRow,
    ModelMaintenance,
    OverdueRow,
    QuotationRow,
    RevenueRow,
    SiteMaintenance,
    SiteQuotes,
    SiteRevenue,
    StockCountRow,
    StockRow,
    WarrantyMonth,
)
from cogwright.domain.report_types_work import (
    AccountMonth,
    AccountYear,
    CountMonth,
    CustomerParts,
    CustomerScorecard,
    CustomerTurnaround,
    CustomerWip,
    IntakeCount,
    SiteIntake,
    SiteParts,
    SiteStates,
    SiteWip,
    SiteWork,
    TechnicianWip,
    TurnaroundMonth,
    TurnaroundReport,
    WipRow,
)
from cogwright.specs.clock import SHOP_ZONE, day_of, from_iso
from cogwright.specs.money import Money

#: The quality rows are re-exported here so a reader has one place to look.
__all__ = [
    "RECEIVABLE_BUCKETS",
    "AccountMonth",
    "AccountYear",
    "AgingBoardRow",
    "ClassCover",
    "ClassMarginRow",
    "ClassStockRow",
    "ClassVariance",
    "CollectionDays",
    "CollectionMonth",
    "CountMonth",
    "CustomerCollection",
    "CustomerMargin",
    "CustomerParts",
    "CustomerQuotes",
    "CustomerScorecard",
    "CustomerTurnaround",
    "CustomerWarranty",
    "CustomerWip",
    "DefectRepeat",
    "DefectWarranty",
    "FleetModel",
    "ForecastAccount",
    "ForecastSite",
    "ForecastWeek",
    "IntakeCount",
    "IntakeMonth",
    "IntakePeriod",
    "JobMarginRow",
    "LabourMonth",
    "LabourPeriod",
    "LabourSummary",
    "MaintenanceRow",
    "MarginMonth",
    "MarginRow",
    "ModelMaintenance",
    "ModelRepeat",
    "ModelWarranty",
    "Money",
    "OverdueRow",
    "PartCover",
    "PartsMonth",
    "PartsPeriod",
    "QuotationRow",
    "RateClassHours",
    "ReceivableRow",
    "ReminderBill",
    "RevenueRow",
    "SiteFleet",
    "SiteIntake",
    "SiteLabour",
    "SiteMaintenance",
    "SiteMargin",
    "SiteParts",
    "SiteQuotes",
    "SiteRevenue",
    "SiteRework",
    "SiteStates",
    "SiteTurnaround",
    "SiteUnbilled",
    "SiteWarranty",
    "SiteWip",
    "SiteWork",
    "StateCycle",
    "StateUnbilled",
    "StatusFleet",
    "StockCountRow",
    "StockRow",
    "TechnicianHours",
    "TechnicianMonth",
    "TechnicianRework",
    "TechnicianTurnaround",
    "TechnicianUnbilled",
    "TechnicianWip",
    "TurnaroundMonth",
    "TurnaroundPeriod",
    "TurnaroundReport",
    "UnbilledWork",
    "UnitRepeat",
    "WarrantyMonth",
    "WarrantyPeriod",
    "WipRow",
    "_Margined",
    "_share",
    "dataclass",
    "datetime",
    "days_past",
    "from_iso",
    "receivable_bucket",
]


#: How old an unpaid invoice is, in days past its due date.
RECEIVABLE_BUCKETS = ((0, "current"), (30, "1-30"), (60, "31-60"), (90, "61-90"))


def days_past(due_at: str | None, moment: datetime, zone: str = SHOP_ZONE) -> int:
    """Whole days an invoice is past its due date, measured from `moment`.

    One rule, two readers: the ageing report buckets by it and the collections board counts
    it. It lives here so they cannot drift into two answers to "how late is this".

    Days are calendar days in the shop's zone, not periods of twenty-four hours: a bill due
    yesterday morning is one day late at nine this morning, and a bill due at nine last night is
    not half a day late at midnight, it is late from the moment the shop's day turns.
    """
    if due_at is None:
        return 0
    return max(0, (day_of(moment, zone) - day_of(from_iso(due_at), zone)).days)


def receivable_bucket(days_overdue: int) -> str:
    """Which ageing bucket an unpaid invoice falls into."""
    for limit, label in RECEIVABLE_BUCKETS:
        if days_overdue <= limit:
            return label
    return "90+"


@dataclass(frozen=True)
class ReceivableRow:
    bucket: str
    invoices: int
    outstanding: Money


@dataclass(frozen=True)
class AgingBoardRow:
    """One ageing bucket: what is still owed, and what the shop gave up on instead."""

    bucket: str
    invoices: int
    outstanding: Money
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money


__all__ = [
    "RECEIVABLE_BUCKETS",
    "AgingBoardRow",
    "LabourSummary",
    "MaintenanceRow",
    "MarginRow",
    "OverdueRow",
    "QuotationRow",
    "ReceivableRow",
    "RevenueRow",
    "StockCountRow",
    "StockRow",
    "TurnaroundReport",
    "WarrantyMonth",
    "WipRow",
    "days_past",
    "receivable_bucket",
]
