"""An older shop can be upgraded without guessing the day a bill changed."""

from __future__ import annotations

from datetime import timedelta

import pytest
from tests.workshop import Workshop

from cogwright.specs.clock import FixedClock, to_iso
from cogwright.specs.errors import StorageError
from cogwright.store import migrations
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database
from cogwright.store.integrity_money import money_problems
from cogwright.store.movements import movements


@pytest.fixture
def old_shop(
    empty_database: Database, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> Database:
    db = empty_database
    with monkeypatch.context() as old:
        old.setattr(migrations, "MIGRATIONS", migrations.MIGRATIONS[:22])
        migrations.apply(db, clock)
    audit = AuditTrail(db, clock)
    order = Workshop(db, clock, audit).diagnosed()
    at = to_iso(clock.now())
    with db.transaction():
        db.execute(
            """INSERT INTO quotations
            (id,work_order_id,revision,state,currency,labour_minor,parts_minor,subtotal_minor,
            discount_minor,tax_minor,total_minor,covered_minor,tax_rate_basis_points,
            issued_at,accepted_at,created_at,
            updated_at) VALUES ('q',?,1,'accepted','USD',10000,0,10000,0,0,10000,0,0,?,?,?,?)""",
            (order, at, at, at, at),
        )
        db.execute(
            """INSERT INTO invoices
            (id,number,work_order_id,quotation_id,state,currency,subtotal_minor,tax_minor,
            total_minor,issued_at,created_at,updated_at)
            VALUES ('i','INV-2026-00001',?,'q','issued','USD',10000,0,10000,?,?,?)""",
            (order, at, at, "2026-07-04T06:01:00.000Z"),
        )
    return db


def test_upgrade_uses_issue_and_void_audits_instead_of_last_edit(
    old_shop: Database, clock: FixedClock
) -> None:
    db = old_shop
    april = clock.advance(timedelta(days=30))
    with db.transaction():
        db.execute("UPDATE invoices SET state='void',issued_at=NULL")
        for when, action in ((clock, "invoice.issue"), (april, "invoice.void")):
            AuditTrail(db, when).record(actor="ops", action=action, entity="invoice", entity_id="i")
    assert migrations.apply(db, april) == [23]
    assert migrations.apply(db, april) == []
    assert money_problems(db) == []
    assert [(r["at"], r["billed"]) for r in movements(db)] == [
        (to_iso(clock.now()), 10000),
        (to_iso(april.now()), -10000),
    ]
    assert [r["delta"] for r in movements(db, until="2026-04-01")] == [10000]


@pytest.mark.parametrize(
    ("update", "event"),
    [
        ("UPDATE invoices SET state='void'", "void"),
        ("UPDATE invoices SET paid_minor=1000", "payment"),
        ("UPDATE invoices SET written_off_minor=500", "write-off or recovery"),
    ],
)
def test_an_unknown_date_is_reported_instead_of_using_updated_at(
    old_shop: Database, clock: FixedClock, update: str, event: str
) -> None:
    with old_shop.transaction():
        old_shop.execute(update)
    migrations.apply(old_shop, clock)
    message = f"INV-2026-00001: missing {event} date in documents and audit trail"
    assert message in money_problems(old_shop)
    with pytest.raises(StorageError, match=message):
        movements(old_shop)
    assert movements(old_shop, account="somebody-else") == []


def test_rebuild_only_missing_payments_losses_and_recoveries(
    old_shop: Database, clock: FixedClock
) -> None:
    db = old_shop
    april = clock.advance(timedelta(days=30))
    may = april.advance(timedelta(days=30))
    with db.transaction():
        db.execute("UPDATE invoices SET paid_minor=4000,written_off_minor=6000")
        for when, action, payload in [
            (clock, "invoice.payment", {"amount": "10.00"}),
            (april, "invoice.write_off", {"amount": "90.00", "reason": "gone"}),
            (may, "invoice.payment", {"amount": "30.00", "recovered": "30.00"}),
        ]:
            AuditTrail(db, when).record(
                actor="ops", action=action, entity="invoice", entity_id="i", payload=payload
            )
        db.execute(
            """INSERT INTO invoice_payments(id,invoice_id,currency,amount_minor,actor,paid_at)
               VALUES ('existing','i','USD',3000,'ops',?)""",
            (to_iso(may.now()),),
        )
    migrations.apply(db, may)
    assert money_problems(db) == []
    assert db.scalar("SELECT payment_id FROM invoice_recoveries") == "existing"
    assert sorted((r["period"], r["kind"], r["delta"]) for r in movements(db)) == [
        ("2026-03", "invoice", 10000),
        ("2026-03", "payment", -1000),
        ("2026-04", "write-off", -9000),
        ("2026-05", "payment", -3000),
        ("2026-05", "recovery", 3000),
    ]


def test_old_quote_decisions_and_incomplete_return_evidence(
    old_shop: Database, clock: FixedClock
) -> None:
    db = old_shop
    order = db.scalar("SELECT work_order_id FROM invoices")
    later = clock.advance(timedelta(days=31))
    with db.transaction():
        db.execute("UPDATE quotations SET state='declined',accepted_at=NULL,issued_at=NULL")
        AuditTrail(db, clock).record(
            actor="ops", action="quotation.issue", entity="quotation", entity_id="q"
        )
        trail = AuditTrail(db, later)
        trail.record(actor="ops", action="quotation.decline", entity="quotation", entity_id="q")
        trail.record(actor="ops", action="labour.unbook", entity="work_order", entity_id=order)
        trail.record(actor="ops", action="part.unfit", entity="work_order", entity_id=order)
    migrations.apply(db, later)
    assert db.scalar("SELECT issued_at FROM quotations") == to_iso(clock.now())
    assert db.scalar("SELECT declined_at FROM quotations") == to_iso(later.now())
    problems = money_problems(db)
    assert len(problems) == 2
    assert "original work day missing" in problems[0]
    assert "original line cost missing" in problems[1]
    assert db.scalar("SELECT count(*) FROM booking_returns") == 0
