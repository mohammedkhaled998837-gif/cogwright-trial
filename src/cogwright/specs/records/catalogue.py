"""The parts catalogue and the labour rate card."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from cogwright.specs.enums import PartClass, RateClass
from cogwright.specs.errors import MoneyError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.text import require_text

PART_PREFIX = "part"
STOCK_COUNT_PREFIX = "stc"

_SKU_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9._/-]{1,31}$")


@dataclass(frozen=True)
class Part:
    """A catalogue item the shop keeps on the shelf."""

    id: str
    sku: str
    name: str
    part_class: PartClass
    unit_cost: Money
    unit_price: Money
    stock_on_hand: int = 0
    reorder_point: int = 0
    superseded_by: str | None = None
    is_active: bool = True
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, PART_PREFIX)
        sku = require_text(self.sku, "sku", maximum=32)
        if not _SKU_PATTERN.fullmatch(sku):
            raise ValidationError(
                "sku is 2-32 characters of A-Z, 0-9, dot, dash, slash or underscore",
                value=self.sku,
            )
        object.__setattr__(self, "sku", sku)
        object.__setattr__(self, "name", require_text(self.name, "name", maximum=120))
        if not isinstance(self.part_class, PartClass):
            raise ValidationError(
                "part_class must be one of the catalogue classes", value=repr(self.part_class)
            )
        if self.unit_cost.currency != self.unit_price.currency:
            raise MoneyError(
                "cost and price must be in the same currency",
                cost=self.unit_cost.currency,
                price=self.unit_price.currency,
            )
        for attribute in ("stock_on_hand", "reorder_point"):
            value = getattr(self, attribute)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValidationError(
                    f"{attribute} must be a non-negative integer", field=attribute
                )
        if self.superseded_by is not None:
            parse_id(self.superseded_by, PART_PREFIX)
            if self.superseded_by == self.id:
                raise ValidationError("a part cannot supersede itself", part_id=self.id)

    @property
    def currency(self) -> str:
        return self.unit_price.currency

    @property
    def margin(self) -> Money:
        """Price minus cost, which may be negative for a clearance line."""
        return self.unit_price - self.unit_cost

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "sku": self.sku,
            "name": self.name,
            "part_class": self.part_class.value,
            "currency": self.currency,
            "unit_cost": self.unit_cost.to_json(),
            "unit_price": self.unit_price.to_json(),
            "stock_on_hand": self.stock_on_hand,
            "reorder_point": self.reorder_point,
            "superseded_by": self.superseded_by,
            "is_active": self.is_active,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class LabourRate:
    """What one hour of a given class of labour costs."""

    rate_class: RateClass
    hourly_rate: Money
    updated_at: str = ""

    def __post_init__(self) -> None:
        if self.hourly_rate.is_negative:
            raise MoneyError(
                "an hourly rate must not be negative", rate_class=self.rate_class.value
            )

    @property
    def currency(self) -> str:
        return self.hourly_rate.currency

    def to_json(self) -> dict[str, Any]:
        return {
            "rate_class": self.rate_class.value,
            "currency": self.currency,
            "hourly_rate": self.hourly_rate.to_json(),
            "updated_at": self.updated_at,
        }
