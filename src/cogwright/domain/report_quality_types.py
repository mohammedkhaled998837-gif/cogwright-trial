"""The rows the quality reports hand back: rework, faults, cover and unbilled work.

They are values, not behaviour, and they live together so the reporting types module stays
about money and throughput.
"""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.specs.money import Money


@dataclass(frozen=True)
class SiteUnbilled:
    """Unbilled work at one site: the jobs and what the labour and parts come to."""

    site_code: str
    site_name: str
    jobs: int
    labour: Money
    parts: Money
    total: Money


@dataclass(frozen=True)
class ModelRepeat:
    """One machine model: how often a fault was found on its units, and how often one came back."""

    manufacturer: str
    model_code: str
    findings: int
    repeats: int
    rate: float


@dataclass(frozen=True)
class UnitRepeat:
    """One unit: how often a fault was found on it, and how often one came back."""

    serial_number: str
    findings: int
    repeats: int
    rate: float


@dataclass(frozen=True)
class CollectionDays:
    """How long the money takes: the invoices counted and the average and worst wait."""

    paid_invoices: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class CollectionMonth:
    """One month of bills, with how long the shop waited to be paid on them."""

    month: str
    paid_invoices: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class DefectWarranty:
    """One fault code: how many quotations absorbed it, and how much the shop gave up."""

    defect_code: str
    quotations: int
    covered: Money


@dataclass(frozen=True)
class CustomerCollection:
    """One account's paying: how many bills, and how long it took on average and worst."""

    customer_code: str
    customer_name: str
    paid_invoices: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class StateCycle:
    """One state: how many times a job passed through it and how long it held it."""

    state: str
    visits: int
    average_days: float
    worst_days: float


@dataclass(frozen=True)
class ClassCover:
    """One part class: how many parts, what is on the shelf, and how long it lasts."""

    part_class: str
    parts: int
    on_hand: int
    used: int
    months: float


@dataclass(frozen=True)
class StateUnbilled:
    """Unbilled work in one state: the jobs and what the labour and parts come to."""

    state: str
    jobs: int
    labour: Money
    parts: Money
    total: Money


@dataclass(frozen=True)
class SiteRework:
    """One site's repairs that came back: releases, returns and the rate between them."""

    site_code: str
    site_name: str
    releases: int
    reworks: int
    rate: float
    average_days_to_return: float


@dataclass(frozen=True)
class TechnicianUnbilled:
    """Unbilled work per technician: the jobs they worked and the labour nobody has billed."""

    technician: str
    jobs: int
    labour: Money


@dataclass(frozen=True)
class UnbilledWork:
    """Work done and not yet billed: the jobs, the labour, the parts and the two together."""

    jobs: int
    labour: Money
    parts: Money
    total: Money


@dataclass(frozen=True)
class PartCover:
    """One part: what is on the shelf, what it is leaving at, and how long that lasts."""

    sku: str
    name: str
    on_hand: int
    used: int
    months: float
    value: Money
    reorder_point: int


@dataclass(frozen=True)
class DefectRepeat:
    """One fault code: how often it was found, and how often it came back."""

    defect_code: str
    findings: int
    repeats: int
    rate: float


@dataclass(frozen=True)
class TechnicianRework:
    """One technician's releases, and how many of those units came back."""

    technician: str
    releases: int
    reworks: int
    rate: float
    average_days_to_return: float
