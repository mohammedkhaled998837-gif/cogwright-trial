"""Customers and the sites they operate."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from cogwright.specs.enums import PaymentTerms
from cogwright.specs.errors import MoneyError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money, exponent_of
from cogwright.specs.records.text import (
    require_code,
    require_country,
    require_text,
    require_timezone,
)

CUSTOMER_PREFIX = "cus"
SITE_PREFIX = "site"


@dataclass(frozen=True)
class Customer:
    """The account that pays for the work."""

    id: str
    code: str
    name: str
    currency: str = "USD"
    terms: PaymentTerms = PaymentTerms.NET_30
    tax_exempt: bool = False
    notes: str = ""
    credit_limit: Money | None = None
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, CUSTOMER_PREFIX)
        object.__setattr__(self, "code", require_code(self.code, "code"))
        object.__setattr__(self, "name", require_text(self.name, "name", maximum=120))
        exponent_of(self.currency)
        object.__setattr__(self, "currency", self.currency.strip().upper())
        object.__setattr__(
            self, "notes", require_text(self.notes, "notes", maximum=2000, allow_empty=True)
        )
        if self.credit_limit is not None:
            if self.credit_limit.currency != self.currency:
                raise MoneyError(
                    "a credit limit is in the account's currency",
                    account=self.currency,
                    limit=self.credit_limit.currency,
                )
            if self.credit_limit.minor < 0:
                raise MoneyError("a credit limit cannot be negative")

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "code": self.code,
            "name": self.name,
            "currency": self.currency,
            "terms": self.terms.value,
            "tax_exempt": self.tax_exempt,
            "notes": self.notes,
            "credit_limit": None if self.credit_limit is None else self.credit_limit.to_json(),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class Site:
    """Where a machine is installed."""

    id: str
    customer_id: str
    code: str
    name: str
    country: str
    address_line1: str = ""
    address_line2: str = ""
    city: str = ""
    region: str = ""
    postal_code: str = ""
    timezone: str = "UTC"
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, SITE_PREFIX)
        parse_id(self.customer_id, CUSTOMER_PREFIX)
        object.__setattr__(self, "code", require_code(self.code, "code"))
        object.__setattr__(self, "name", require_text(self.name, "name", maximum=120))
        object.__setattr__(self, "country", require_country(self.country))
        object.__setattr__(self, "timezone", require_timezone(self.timezone))
        for attribute in ("address_line1", "address_line2", "city", "region", "postal_code"):
            object.__setattr__(
                self,
                attribute,
                require_text(getattr(self, attribute), attribute, maximum=120, allow_empty=True),
            )

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "customer_id": self.customer_id,
            "code": self.code,
            "name": self.name,
            "address_line1": self.address_line1,
            "address_line2": self.address_line2,
            "city": self.city,
            "region": self.region,
            "postal_code": self.postal_code,
            "country": self.country,
            "timezone": self.timezone,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
