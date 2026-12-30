"""The shapes the write-off reports answer in: what was given up, and what came back."""

from __future__ import annotations

from dataclasses import dataclass

from cogwright.specs.money import Money


class _Netted:
    """A line that carries what was given up and what came back, and their difference."""

    written_off: Money
    recovered: Money

    @property
    def net(self) -> Money:
        """What this line cost the shop after the money that came back."""
        return self.written_off - self.recovered


@dataclass(frozen=True)
class WriteOffNetRow(_Netted):
    """One account's write-offs beside what it paid back, over the same window."""

    customer_code: str
    write_offs: int
    written_off: Money
    recoveries: int
    recovered: Money


@dataclass(frozen=True)
class WriteOffMonth:
    """One month of decisions: how many bills were given up on, and for how much."""

    month: str
    write_offs: int
    written_off: Money


@dataclass(frozen=True)
class WriteOffReason:
    """One reason the shop stopped collecting, and what it cost."""

    reason: str
    write_offs: int
    written_off: Money


@dataclass(frozen=True)
class WrittenOffBucket:
    """How much money the shop gave up on, by how late it was when it gave up."""

    bucket: str
    write_offs: int
    written_off: Money


@dataclass(frozen=True)
class WrittenOffTotal:
    """One account's write-offs: how many decisions, and how much money."""

    customer_code: str
    write_offs: int
    written_off: Money
    last_written_off_at: str


@dataclass(frozen=True)
class WriteOffSite:
    """One site's write-offs: how many decisions, how much money, and the last one."""

    customer_code: str
    site_code: str
    site_name: str
    write_offs: int
    written_off: Money
    last_written_off_at: str


@dataclass(frozen=True)
class WrittenOffRow:
    """One bill the shop stopped expecting to be paid, and what is left on it."""

    number: str
    customer_code: str
    written_off: Money
    outstanding: Money
