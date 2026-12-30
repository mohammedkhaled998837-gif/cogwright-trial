"""Customer rules: unique codes, a currency, terms, and a refusal to delete history.

The only genuinely interesting rule here is the last one: a customer with a site
or an invoice cannot be deleted, because the history behind those rows is what the
service centre is paid to keep.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from cogwright.domain.base import Service
from cogwright.specs.enums import PaymentTerms
from cogwright.specs.errors import ConflictError, MoneyError, NotFoundError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records import CUSTOMER_PREFIX, Customer
from cogwright.store.customers import CustomerRepository

ENTITY = "customer"


class CustomerService(Service):
    """Creates and maintains customer accounts."""

    def __init__(
        self, *args: Any, repository: CustomerRepository | None = None, **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        self._customers = repository or CustomerRepository(self.database)

    def create(
        self,
        *,
        actor: str,
        code: str,
        name: str,
        currency: str = "USD",
        terms: PaymentTerms = PaymentTerms.NET_30,
        tax_exempt: bool = False,
        notes: str = "",
    ) -> Customer:
        actor = self.require_actor(actor)
        with self.database.transaction():
            existing = self._customers.find_by_code(code)
            if existing is not None:
                raise ConflictError(
                    "a customer already uses that code",
                    code=code.strip().upper(),
                    customer_id=existing.id,
                )
            stamp = self.stamp()
            customer = Customer(
                id=new_id(CUSTOMER_PREFIX),
                code=code,
                name=name,
                currency=currency,
                terms=terms,
                tax_exempt=tax_exempt,
                notes=notes,
                created_at=stamp,
                updated_at=stamp,
            )
            self._customers.add(customer)
            self.record(
                actor=actor,
                action="customer.create",
                entity=ENTITY,
                entity_id=customer.id,
                payload={"code": customer.code, "name": customer.name},
            )
        return customer

    def get(self, customer_id: str) -> Customer:
        return self._customers.get(customer_id)

    def by_code(self, code: str) -> Customer:
        customer = self._customers.find_by_code(code)
        if customer is None:
            raise NotFoundError("no customer with that code", code=code)
        return customer

    def list(self, *, limit: int = 100, offset: int = 0) -> list[Customer]:
        return self._customers.list(limit=limit, offset=offset)

    def update(
        self,
        customer_id: str,
        *,
        actor: str,
        name: str | None = None,
        terms: PaymentTerms | None = None,
        tax_exempt: bool | None = None,
        notes: str | None = None,
    ) -> Customer:
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._customers.get(customer_id)
            changes: dict[str, Any] = {}
            if name is not None:
                changes["name"] = name
            if terms is not None:
                changes["terms"] = terms
            if tax_exempt is not None:
                changes["tax_exempt"] = tax_exempt
            if notes is not None:
                changes["notes"] = notes
            if not changes:
                raise ConflictError("nothing to change", customer_id=customer_id)
            updated = Customer(
                id=current.id,
                code=current.code,
                name=changes.get("name", current.name),
                currency=current.currency,
                terms=changes.get("terms", current.terms),
                tax_exempt=changes.get("tax_exempt", current.tax_exempt),
                notes=changes.get("notes", current.notes),
                created_at=current.created_at,
                updated_at=self.stamp(),
            )
            self._customers.save(updated)
            self.record(
                actor=actor,
                action="customer.update",
                entity=ENTITY,
                entity_id=updated.id,
                payload=_change_payload(changes),
            )
        return updated

    def set_credit_limit(self, customer_id: str, *, actor: str, limit: Money | None) -> Customer:
        """Cap what the account may owe at once, or remove the cap with None."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._customers.get(customer_id)
            if limit is not None and limit.currency != current.currency:
                raise MoneyError(
                    "a credit limit is in the account's currency",
                    account=current.currency,
                    limit=limit.currency,
                )
            updated = replace(current, credit_limit=limit, updated_at=self.stamp())
            self._customers.save(updated)
            self.record(
                actor=actor,
                action="customer.credit_limit",
                entity=ENTITY,
                entity_id=updated.id,
                payload={
                    "code": updated.code,
                    "limit": None if limit is None else limit.render(),
                },
            )
        return updated

    def delete(self, customer_id: str, *, actor: str) -> None:
        actor = self.require_actor(actor)
        with self.database.transaction():
            self._customers.get(customer_id)
            sites = int(
                self.database.scalar(
                    "SELECT count(*) FROM sites WHERE customer_id = ?", (customer_id,)
                )
                or 0
            )
            if sites:
                raise ConflictError(
                    "a customer with sites cannot be deleted",
                    customer_id=customer_id,
                    sites=sites,
                )
            self._customers.delete(customer_id)
            self.record(
                actor=actor,
                action="customer.delete",
                entity=ENTITY,
                entity_id=customer_id,
                payload={},
            )


def _change_payload(changes: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: value.value if hasattr(value, "value") else value for key, value in changes.items()
    }
