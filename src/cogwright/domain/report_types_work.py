"""The shapes the job, turnaround and intake boards answer in."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cogwright.domain.report_types_base import _Margined, _share
from cogwright.specs.money import Money


@dataclass(frozen=True)
class TechnicianWip:
    """One technician's open work: how many jobs, how much of them they have worked."""

    technician: str
    jobs: int
    hours: float
    oldest_days: int
    oldest_bucket: str
    waiting_on_parts: int


@dataclass(frozen=True)
class WipRow:
    number: str
    state: str
    priority: str
    customer_code: str
    serial_number: str
    days_open: int
    bucket: str


@dataclass(frozen=True)
class IntakeCount:
    """How many jobs came in over a window, and how many of them were urgent."""

    jobs: int
    urgent: int

    def to_json(self) -> dict[str, int]:
        return {"jobs": self.jobs, "urgent": self.urgent}


@dataclass(frozen=True)
class CustomerWip:
    """One account's open jobs: how many, the oldest, and how many are past the age bucket."""

    customer_code: str
    customer_name: str
    jobs: int
    oldest_days: int
    oldest_bucket: str
    waiting_on_parts: int

    def to_json(self) -> dict[str, Any]:
        return {
            "customer": self.customer_code,
            "name": self.customer_name,
            "jobs": self.jobs,
            "oldest_days": self.oldest_days,
            "oldest_bucket": self.oldest_bucket,
            "waiting_on_parts": self.waiting_on_parts,
        }


@dataclass(frozen=True)
class TurnaroundReport:
    jobs: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class CustomerTurnaround:
    """One account's jobs, and how long the shop took to let each of them go."""

    customer_code: str
    customer_name: str
    jobs: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class TurnaroundMonth:
    """One month of releases: how many jobs went out, and how long they had been in."""

    month: str
    jobs: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class SiteWip:
    """One site's open jobs: how many, how long the oldest has waited, how many on parts."""

    customer_code: str
    site_code: str
    site_name: str
    jobs: int
    oldest_days: int
    oldest_bucket: str
    waiting_on_parts: int


@dataclass(frozen=True)
class SiteParts(_Margined):
    """One site's parts: how much of the shelf it took, and what that earned."""

    customer_code: str
    site_code: str
    site_name: str
    lines: int
    quantity: int
    revenue: Money
    cost: Money
    margin: Money


@dataclass(frozen=True)
class CustomerParts(_Margined):
    """One account's parts: how much of the shelf it took, and what that earned."""

    customer_code: str
    customer_name: str
    lines: int
    quantity: int
    revenue: Money
    cost: Money
    margin: Money


@dataclass(frozen=True)
class CustomerScorecard:
    """One account in one line: the work, the jobs still open, what it was billed and owes."""

    customer_code: str
    customer_name: str
    jobs: int
    open_jobs: int
    invoiced: Money
    owed: Money
    last_job_at: str


@dataclass(frozen=True)
class AccountMonth:
    """One month of new accounts, and how many of them turned into a bill in that month."""

    month: str
    accounts: int
    billed: int

    billed_share = _share(
        "billed",
        "accounts",
        "The share of the month's new accounts that were billed, as a fraction of one.",
    )


@dataclass(frozen=True)
class AccountYear:
    """One year of new accounts, and how many of them were billed in that year."""

    period: str
    accounts: int
    billed: int

    billed_share = _share(
        "billed",
        "accounts",
        "The share of the year's new accounts that were billed, as a fraction of one.",
    )


@dataclass(frozen=True)
class SiteWork:
    """One site the shop serves: the jobs on it, how many are still open, and what was billed."""

    customer_code: str
    site_code: str
    site_name: str
    jobs: int
    open_jobs: int
    invoiced: Money


@dataclass(frozen=True)
class SiteIntake:
    """One site's intake in a window: the jobs taken in, and how many were urgent."""

    customer_code: str
    site_code: str
    site_name: str
    jobs: int
    urgent: int

    urgent_share = _share(
        "urgent", "jobs", "The share of the site's intake that was urgent, as a fraction of one."
    )


@dataclass(frozen=True)
class SiteStates:
    """One site's floor: how many of its jobs sit in each state."""

    customer_code: str
    site_code: str
    site_name: str
    states: dict[str, int]


@dataclass(frozen=True)
class CountMonth:
    """One month of shelf counts: how many, how many found a difference, and the units."""

    month: str
    counts: int
    variances: int
    short_units: int
    over_units: int
