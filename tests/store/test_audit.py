"""The audit trail is attributed, chained and detects an edit."""

from __future__ import annotations

import pytest

from cogwright.specs.errors import ValidationError
from cogwright.store.audit import GENESIS_HASH, AuditTrail, canonical_payload
from cogwright.store.database import Database


def test_first_entry_starts_from_the_genesis_hash(audit: AuditTrail, database: Database) -> None:
    with database.transaction():
        entry = audit.record(
            actor="ops",
            action="customer.create",
            entity="customer",
            entity_id="cus_1",
            payload={"code": "ACME"},
        )
    assert entry.previous_hash == GENESIS_HASH
    assert entry.at == "2026-03-04T05:06:07.890Z"
    assert entry.payload == {"code": "ACME"}


def test_second_entry_chains_to_the_first(audit: AuditTrail, database: Database) -> None:
    with database.transaction():
        first = audit.record(
            actor="ops", action="customer.create", entity="customer", entity_id="cus_1"
        )
    with database.transaction():
        second = audit.record(
            actor="ops", action="customer.rename", entity="customer", entity_id="cus_1"
        )
    assert second.previous_hash == first.entry_hash
    assert second.entry_hash != first.entry_hash


def test_chain_verifies_after_normal_use(audit: AuditTrail, database: Database) -> None:
    for index in range(5):
        with database.transaction():
            audit.record(
                actor="ops", action="customer.create", entity="customer", entity_id=f"cus_{index}"
            )
    verification = audit.verify()
    assert verification.ok
    assert verification.checked == 5
    assert verification.first_broken_id is None


def test_editing_an_entry_breaks_the_chain(audit: AuditTrail, database: Database) -> None:
    for index in range(3):
        with database.transaction():
            audit.record(
                actor="ops", action="customer.create", entity="customer", entity_id=f"cus_{index}"
            )
    with database.transaction():
        database.execute('UPDATE audit_log SET payload = \'{"code":"TAMPERED"}\' WHERE id = 2')
    verification = audit.verify()
    assert not verification.ok
    assert verification.first_broken_id == 2


def test_deleting_an_entry_breaks_the_chain(audit: AuditTrail, database: Database) -> None:
    for index in range(3):
        with database.transaction():
            audit.record(
                actor="ops", action="customer.create", entity="customer", entity_id=f"cus_{index}"
            )
    with database.transaction():
        database.execute("DELETE FROM audit_log WHERE id = 2")
    assert audit.verify().first_broken_id == 3


def test_a_blank_actor_is_refused(audit: AuditTrail, database: Database) -> None:
    with database.transaction(), pytest.raises(ValidationError, match="actor"):
        audit.record(actor="   ", action="customer.create", entity="customer", entity_id="cus_1")


def test_an_audited_write_needs_an_action_and_an_entity(
    audit: AuditTrail, database: Database
) -> None:
    with database.transaction(), pytest.raises(ValidationError, match="action"):
        audit.record(actor="ops", action=" ", entity="customer", entity_id="cus_1")
    with database.transaction(), pytest.raises(ValidationError, match="entity"):
        audit.record(actor="ops", action="customer.create", entity="", entity_id="cus_1")


def test_history_filters_by_entity_and_actor(audit: AuditTrail, database: Database) -> None:
    with database.transaction():
        audit.record(actor="ops", action="customer.create", entity="customer", entity_id="cus_1")
        audit.record(actor="auditor", action="customer.view", entity="customer", entity_id="cus_1")
        audit.record(actor="ops", action="site.create", entity="site", entity_id="site_1")
    assert len(audit.history(entity="customer")) == 2
    assert len(audit.history(entity="customer", entity_id="cus_1")) == 2
    assert [entry.actor for entry in audit.history(actor="auditor")] == ["auditor"]
    assert len(audit.history()) == 3
    assert audit.count() == 3


def test_history_limit_is_validated(audit: AuditTrail) -> None:
    with pytest.raises(ValidationError, match="limit"):
        audit.history(limit=0)


def test_payload_canonicalisation_is_stable() -> None:
    assert canonical_payload({"b": 2, "a": 1}) == '{"a":1,"b":2}'
    assert canonical_payload({"a": 1, "b": 2}) == canonical_payload({"b": 2, "a": 1})
