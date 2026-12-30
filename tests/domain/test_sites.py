"""Site rules: one customer, one code, and a real country and timezone."""

from __future__ import annotations

import pytest

from cogwright.domain.customers import CustomerService
from cogwright.domain.sites import SiteService
from cogwright.specs.clock import FixedClock
from cogwright.specs.errors import ConflictError, NotFoundError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def services(
    database: Database, clock: FixedClock, audit: AuditTrail
) -> tuple[CustomerService, SiteService]:
    return CustomerService(database, clock, audit), SiteService(database, clock, audit)


def test_create_attaches_the_site_to_the_customer(
    services: tuple[CustomerService, SiteService], audit: AuditTrail
) -> None:
    customers, sites = services
    customer = customers.create(actor="ops", code="ACME", name="Acme Water")
    site = sites.create(
        actor="ops", customer_id=customer.id, code="MAIN", name="Main plant", country="EG"
    )
    assert site.customer_id == customer.id
    assert sites.list_for_customer(customer.id) == [site]
    assert audit.history(entity="site", entity_id=site.id)[0].payload["customer_id"] == customer.id


def test_an_unknown_customer_is_not_found(services: tuple[CustomerService, SiteService]) -> None:
    _, sites = services
    with pytest.raises(NotFoundError, match="no such customer"):
        sites.create(
            actor="ops",
            customer_id="cus_01HF7YAT00000G40R40M30E209",
            code="MAIN",
            name="Main",
            country="EG",
        )


def test_a_duplicate_site_code_is_a_conflict(services: tuple[CustomerService, SiteService]) -> None:
    customers, sites = services
    customer = customers.create(actor="ops", code="ACME", name="Acme Water")
    sites.create(actor="ops", customer_id=customer.id, code="MAIN", name="Main", country="EG")
    with pytest.raises(ConflictError, match="already has a site"):
        sites.create(actor="ops", customer_id=customer.id, code="main", name="Other", country="EG")


def test_rename_updates_the_name_and_audits(
    services: tuple[CustomerService, SiteService], audit: AuditTrail
) -> None:
    customers, sites = services
    customer = customers.create(actor="ops", code="ACME", name="Acme Water")
    site = sites.create(
        actor="ops", customer_id=customer.id, code="MAIN", name="Main", country="EG"
    )
    renamed = sites.rename(site.id, actor="ops", name="Main works")
    assert renamed.name == "Main works"
    assert renamed.code == "MAIN"
    assert audit.history(entity="site", entity_id=site.id)[0].payload == {"name": "Main works"}


def test_a_blank_actor_is_refused(services: tuple[CustomerService, SiteService]) -> None:
    customers, sites = services
    customer = customers.create(actor="ops", code="ACME", name="Acme Water")
    with pytest.raises(ValidationError, match="actor"):
        sites.create(actor="", customer_id=customer.id, code="MAIN", name="Main", country="EG")


def test_find_returns_none_for_a_malformed_customer_id(
    services: tuple[CustomerService, SiteService],
) -> None:
    _, sites = services
    assert sites.find("ACME", "MAIN") is None


def test_get_reports_a_missing_site(services: tuple[CustomerService, SiteService]) -> None:
    _, sites = services
    with pytest.raises(NotFoundError):
        sites.get("site_01HF7YAT00000G40R40M30E209")


def test_listing_requires_a_real_customer(services: tuple[CustomerService, SiteService]) -> None:
    _, sites = services
    with pytest.raises(NotFoundError, match="no such customer"):
        sites.list_for_customer("cus_01HF7YAT00000G40R40M30E209")
