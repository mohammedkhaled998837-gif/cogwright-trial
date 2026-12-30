"""Customer service rules: unique codes, attributed writes, no deleting history."""

from __future__ import annotations

import pytest

from cogwright.domain.customers import CustomerService
from cogwright.domain.sites import SiteService
from cogwright.specs.clock import FixedClock
from cogwright.specs.enums import PaymentTerms
from cogwright.specs.errors import ConflictError, NotFoundError, ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


@pytest.fixture
def service(database: Database, clock: FixedClock, audit: AuditTrail) -> CustomerService:
    return CustomerService(database, clock, audit)


def test_create_stamps_the_record_and_audits_it(
    service: CustomerService, audit: AuditTrail
) -> None:
    customer = service.create(actor="ops", code="ACME", name="Acme Water")
    assert customer.created_at == "2026-03-04T05:06:07.890Z"
    entries = audit.history(entity="customer", entity_id=customer.id)
    assert [entry.action for entry in entries] == ["customer.create"]
    assert entries[0].payload == {"code": "ACME", "name": "Acme Water"}


def test_create_needs_an_actor(service: CustomerService) -> None:
    with pytest.raises(ValidationError, match="actor"):
        service.create(actor="  ", code="ACME", name="Acme Water")


def test_a_duplicate_code_is_refused_with_the_existing_id(service: CustomerService) -> None:
    first = service.create(actor="ops", code="ACME", name="Acme Water")
    with pytest.raises(ConflictError) as raised:
        service.create(actor="ops", code="acme", name="Another")
    assert raised.value.context["customer_id"] == first.id


def test_lookup_by_code_normalises_case(service: CustomerService) -> None:
    created = service.create(actor="ops", code="ACME", name="Acme Water")
    assert service.by_code("acme") == created
    with pytest.raises(NotFoundError):
        service.by_code("MISSING")


def test_update_records_only_what_changed(service: CustomerService, audit: AuditTrail) -> None:
    created = service.create(actor="ops", code="ACME", name="Acme Water")
    updated = service.update(
        created.id, actor="ops", name="Acme Holdings", terms=PaymentTerms.NET_45
    )
    assert updated.name == "Acme Holdings"
    assert updated.terms is PaymentTerms.NET_45
    entry = audit.history(entity="customer", entity_id=created.id)[0]
    assert entry.action == "customer.update"
    assert entry.payload == {"name": "Acme Holdings", "terms": "net_45"}
    assert updated.created_at == created.created_at


def test_update_without_changes_is_refused(service: CustomerService) -> None:
    created = service.create(actor="ops", code="ACME", name="Acme Water")
    with pytest.raises(ConflictError, match="nothing to change"):
        service.update(created.id, actor="ops")


def test_a_customer_with_sites_cannot_be_deleted(
    service: CustomerService, database: Database, clock: FixedClock, audit: AuditTrail
) -> None:
    created = service.create(actor="ops", code="ACME", name="Acme Water")
    SiteService(database, clock, audit).create(
        actor="ops", customer_id=created.id, code="MAIN", name="Main", country="EG"
    )
    with pytest.raises(ConflictError, match="cannot be deleted") as raised:
        service.delete(created.id, actor="ops")
    assert raised.value.context["sites"] == 1


def test_a_customer_without_sites_is_deleted_and_audited(
    service: CustomerService, audit: AuditTrail
) -> None:
    created = service.create(actor="ops", code="ACME", name="Acme Water")
    service.delete(created.id, actor="ops")
    with pytest.raises(NotFoundError):
        service.get(created.id)
    assert audit.history(entity="customer", entity_id=created.id)[0].action == "customer.delete"


def test_updating_a_missing_customer_is_not_found(service: CustomerService) -> None:
    with pytest.raises(NotFoundError):
        service.update("cus_01HF7YAT00000G40R40M30E209", actor="ops", name="Nope")


def test_listing_pages_through_accounts(service: CustomerService) -> None:
    service.create(actor="ops", code="AAA", name="First")
    service.create(actor="ops", code="BBB", name="Second")
    assert [customer.code for customer in service.list(limit=1)] == ["AAA"]
    assert [customer.code for customer in service.list(limit=1, offset=1)] == ["BBB"]


def test_an_overlong_actor_is_refused(service: CustomerService) -> None:
    with pytest.raises(ValidationError, match="at most 80"):
        service.create(actor="x" * 81, code="ACME", name="Acme Water")
