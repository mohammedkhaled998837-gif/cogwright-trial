"""The shapes the fleet, the shelf and the labour boards answer in."""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.domain.report_types_base import _Margined, _share
from cogwright.specs.money import Money


@dataclass(frozen=True)
class StatusFleet:
    """One status of machine: how many, and over how many sites."""

    status: str
    units: int
    sites: int


@dataclass(frozen=True)
class SiteFleet:
    """The machines at one site: how many, how many run, the jobs and what was billed."""

    customer_code: str
    site_code: str
    site_name: str
    units: int
    in_service: int
    jobs: int
    invoiced: Money


@dataclass(frozen=True)
class FleetModel:
    """One model of machine the shop looks after: how many, how much work, how much money."""

    manufacturer: str
    model_code: str
    units: int
    in_service: int
    jobs: int
    invoiced: Money


@dataclass(frozen=True)
class PartsMonth(_Margined):
    """One month of parts leaving the shelf: how many, what they earned, what they cost."""

    month: str
    lines: int
    quantity: int
    revenue: Money
    cost: Money
    margin: Money


@dataclass(frozen=True)
class SiteMargin:
    """One site's work: the jobs, the labour, the parts and the margin on those parts."""

    customer_code: str
    site_code: str
    site_name: str
    jobs: int
    labour: Money
    parts: Money
    parts_cost: Money
    adjustment_minor: int = 0

    @property
    def margin(self) -> Money:
        """What the site's work made on parts and billed labour, after adjustments."""
        return self.parts - self.parts_cost + Money(self.adjustment_minor, self.parts.currency)


@dataclass(frozen=True)
class ModelWarranty:
    """One machine model's covered work: how many quotations carried it, and what it cost."""

    manufacturer: str
    model_code: str
    quotations: int
    covered: Money


@dataclass(frozen=True)
class SiteWarranty:
    """One site's covered work: how many quotations carried it, and what it cost the shop."""

    customer_code: str
    site_code: str
    site_name: str
    quotations: int
    covered: Money


@dataclass(frozen=True)
class SiteTurnaround:
    """One site's released jobs: how many, and how long they waited from intake to release."""

    customer_code: str
    site_code: str
    site_name: str
    jobs: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class TechnicianTurnaround:
    """One technician's jobs: how many, and how long they waited from intake to release."""

    technician: str
    jobs: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class MarginMonth:
    """One month of work: the jobs taken in, what they were worth and what they cost."""

    month: str
    jobs: int
    labour: Money
    parts: Money
    parts_cost: Money
    adjustment_minor: int = 0

    @property
    def margin(self) -> Money:
        """What the month's work made on parts and billed labour, after adjustments."""
        return self.parts - self.parts_cost + Money(self.adjustment_minor, self.parts.currency)

    @property
    def worked(self) -> Money:
        """Labour and parts together: what the month's work was worth before parts cost."""
        return self.labour + self.parts


@dataclass(frozen=True)
class TechnicianHours:
    """One technician's booked hours in a window, and what those hours were worth."""

    technician: str
    lines: int
    hours: float
    value: Money


@dataclass(frozen=True)
class RateClassHours:
    """One rate class's booked hours in a window, and what those hours were worth."""

    rate_class: str
    lines: int
    hours: float
    value: Money


@dataclass(frozen=True)
class TechnicianMonth:
    """One technician's hours inside one month, so a name can be read across the year."""

    technician: str
    month: str
    lines: int
    hours: float
    value: Money


@dataclass(frozen=True)
class TurnaroundPeriod:
    """One stretch of releases - a quarter or a year - with the average and worst wait."""

    period: str
    jobs: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class WarrantyPeriod:
    """One stretch of covered work - a quarter or a year - added up from its months."""

    period: str
    quotations: int
    covered: Money


@dataclass(frozen=True)
class IntakePeriod:
    """One stretch of intake - a quarter or a year - added up from its months."""

    period: str
    jobs: int
    urgent: int

    urgent_share = _share(
        "urgent", "jobs", "The share of the period's work that was urgent, as a fraction of one."
    )


@dataclass(frozen=True)
class PartsPeriod(_Margined):
    """One stretch of parts - a quarter or a year - added up from its months."""

    period: str
    lines: int
    quantity: int
    revenue: Money
    cost: Money
    margin: Money


@dataclass(frozen=True)
class LabourPeriod:
    """One stretch of booked hours - a quarter or a year - added up from its months."""

    period: str
    lines: int
    hours: float
    value: Money


@dataclass(frozen=True)
class SiteLabour:
    """One site's booked hours in a window, and what those hours were worth."""

    customer_code: str
    site_code: str
    site_name: str
    lines: int
    hours: float
    value: Money


@dataclass(frozen=True)
class LabourMonth:
    """One month of booked hours: how many lines, how long, and what they were worth."""

    month: str
    lines: int
    hours: float
    value: Money


@dataclass(frozen=True)
class IntakeMonth:
    """One month of jobs coming in: how many, and how many of them were urgent."""

    month: str
    jobs: int
    urgent: int

    # A shop that takes in twenty jobs and four of them urgent is running a different
    # business from one where twelve of the twenty are urgent, and the counts alone do not
    # say which month that was once the month is a year back.
    urgent_share = _share(
        "urgent", "jobs", "The share of the month's work that was urgent, as a fraction of one."
    )
