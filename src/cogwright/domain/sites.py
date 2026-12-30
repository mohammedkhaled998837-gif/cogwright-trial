"""Site rules: a site belongs to one customer, and its code is unique within that customer.

Two customers may both have a site called ``MAIN``; one customer may not have two.
That is the whole reason sites carry a composite key instead of a global code.
"""

from __future__ import annotations

from cogwright.domain.base import Service
from cogwright.specs.clock import Clock
from cogwright.specs.errors import ConflictError
from cogwright.specs.ids import new_id
from cogwright.specs.records import CUSTOMER_PREFIX, SITE_PREFIX, Site
from cogwright.store.audit import AuditTrail
from cogwright.store.customers import CustomerRepository
from cogwright.store.database import Database
from cogwright.store.sites import SiteRepository

ENTITY = "site"


class SiteService(Service):
    """Creates and maintains the places machines are installed."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._sites = SiteRepository(database)
        self._customers = CustomerRepository(database)

    def create(
        self,
        *,
        actor: str,
        customer_id: str,
        code: str,
        name: str,
        country: str,
        address_line1: str = "",
        address_line2: str = "",
        city: str = "",
        region: str = "",
        postal_code: str = "",
        timezone: str = "UTC",
    ) -> Site:
        actor = self.require_actor(actor)
        with self.database.transaction():
            self._customers.get(customer_id)
            if self._sites.find(customer_id, code) is not None:
                raise ConflictError(
                    "that customer already has a site with this code",
                    customer_id=customer_id,
                    code=code.strip().upper(),
                )
            stamp = self.stamp()
            site = Site(
                id=new_id(SITE_PREFIX),
                customer_id=customer_id,
                code=code,
                name=name,
                country=country,
                address_line1=address_line1,
                address_line2=address_line2,
                city=city,
                region=region,
                postal_code=postal_code,
                timezone=timezone,
                created_at=stamp,
                updated_at=stamp,
            )
            self._sites.add(site)
            self.record(
                actor=actor,
                action="site.create",
                entity=ENTITY,
                entity_id=site.id,
                payload={"customer_id": customer_id, "code": site.code},
            )
        return site

    def get(self, site_id: str) -> Site:
        return self._sites.get(site_id)

    def list_for_customer(self, customer_id: str, *, limit: int = 100) -> list[Site]:
        self._customers.get(customer_id)
        return self._sites.list_for_customer(customer_id, limit=limit)

    def find(self, customer_id: str, code: str) -> Site | None:
        if not customer_id.startswith(f"{CUSTOMER_PREFIX}_"):
            return None
        return self._sites.find(customer_id, code)

    def rename(self, site_id: str, *, actor: str, name: str) -> Site:
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._sites.get(site_id)
            updated = Site(
                id=current.id,
                customer_id=current.customer_id,
                code=current.code,
                name=name,
                country=current.country,
                address_line1=current.address_line1,
                address_line2=current.address_line2,
                city=current.city,
                region=current.region,
                postal_code=current.postal_code,
                timezone=current.timezone,
                created_at=current.created_at,
                updated_at=self.stamp(),
            )
            self._sites.save(updated)
            self.record(
                actor=actor,
                action="site.rename",
                entity=ENTITY,
                entity_id=site_id,
                payload={"name": updated.name},
            )
        return updated
