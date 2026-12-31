"""Reconcile totals kept before separate payment, write-off and recovery rows existed."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from cogwright.specs.errors import MoneyError
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import (
    PAYMENT_PREFIX,
    RECOVERY_PREFIX,
    WRITE_OFF_PREFIX,
)
from cogwright.store.database import Database

_INCOMPLETE = """
SELECT i.id, i.currency, i.paid_minor +
       coalesce((SELECT sum(amount_minor) FROM invoice_refunds WHERE invoice_id=i.id),0)
           AS receipts,
       i.written_off_minor AS loss,
       coalesce((SELECT sum(amount_minor) FROM invoice_payments WHERE invoice_id=i.id),0)
           AS paid,
       coalesce((SELECT sum(amount_minor) FROM invoice_write_offs WHERE invoice_id=i.id),0)
       - coalesce((SELECT sum(amount_minor) FROM invoice_recoveries WHERE invoice_id=i.id),0)
           AS written
  FROM invoices i WHERE receipts <> paid OR loss <> written
"""


@dataclass(frozen=True)
class _Posting:
    at: str
    actor: str
    amount: int
    reason: str
    recovered: int


def _parse(row: sqlite3.Row, currency: str) -> _Posting:
    data = json.loads(row["payload"])
    return _Posting(
        row["at"],
        row["actor"],
        Money.parse(str(data["amount"]), currency).minor,
        str(data.get("reason", "")).strip(),
        Money.parse(str(data.get("recovered", "0")), currency).minor,
    )


def restore_history(database: Database) -> None:
    """Recover only entries whose dates and amounts can be established in full."""
    for invoice in database.query(_INCOMPLETE):
        try:
            restored = _reconcile(database, invoice)
        except (MoneyError, ValueError, KeyError, TypeError):
            restored = False
        if not restored:
            database.execute(
                "INSERT INTO history_gaps(invoice_id,event) VALUES (?,?)",
                (
                    invoice["id"],
                    "payment"
                    if invoice["receipts"] != invoice["paid"]
                    else "write-off or recovery",
                ),
            )


def _reconcile(database: Database, invoice: sqlite3.Row) -> bool:
    key, currency = invoice["id"], invoice["currency"]
    payments: list[_Posting] = []
    losses: list[_Posting] = []
    for row in database.query(
        """SELECT at,actor,action,payload FROM audit_log
            WHERE entity='invoice' AND entity_id=?
              AND action IN ('invoice.payment','invoice.write_off') ORDER BY id""",
        (key,),
    ):
        entry = _parse(row, currency)
        if entry.amount <= 0 or not 0 <= entry.recovered <= entry.amount:
            return False
        if row["action"] == "invoice.payment":
            payments.append(entry)
        elif entry.reason:
            losses.append(entry)
        else:
            return False

    if sum(p.amount for p in payments) != invoice["receipts"]:
        return False
    if sum(w.amount for w in losses) - sum(p.recovered for p in payments) != invoice["loss"]:
        return False

    # The later releases append rows, so existing rows must match the audit suffix.
    cash = database.query(
        """SELECT id,actor,amount_minor FROM invoice_payments WHERE invoice_id=? ORDER BY rowid""",
        (key,),
    )
    written = database.query(
        """SELECT actor,amount_minor FROM invoice_write_offs WHERE invoice_id=? ORDER BY rowid""",
        (key,),
    )
    for rows, events in ((cash, payments), (written, losses)):
        if rows and [(r["actor"], r["amount_minor"]) for r in rows] != [
            (e.actor, e.amount) for e in events[-len(rows) :]
        ]:
            return False
    existing = {
        r["payment_id"]: r["amount_minor"]
        for r in database.query(
            "SELECT payment_id,amount_minor FROM invoice_recoveries WHERE invoice_id=?", (key,)
        )
    }
    ids = [new_id(PAYMENT_PREFIX) for _ in range(len(payments) - len(cash))]
    ids.extend(r["id"] for r in cash)
    expected = dict(zip(ids, payments, strict=True))
    if any(k not in expected or expected[k].recovered != v for k, v in existing.items()):
        return False

    for index, (identifier, p) in enumerate(expected.items()):
        if index < len(payments) - len(cash):
            database.execute(
                """INSERT INTO invoice_payments(id,invoice_id,currency,amount_minor,actor,paid_at)
                   VALUES (?,?,?,?,?,?)""",
                (identifier, key, currency, p.amount, p.actor, p.at),
            )
        if p.recovered and identifier not in existing:
            database.execute(
                """INSERT INTO invoice_recoveries
                   (id,invoice_id,payment_id,currency,amount_minor,actor,recovered_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (new_id(RECOVERY_PREFIX), key, identifier, currency, p.recovered, p.actor, p.at),
            )
    for loss in losses[: len(losses) - len(written)]:
        database.execute(
            """INSERT INTO invoice_write_offs
               (id,invoice_id,currency,amount_minor,reason,actor,written_off_at)
               VALUES (?,?,?,?,?,?,?)""",
            (
                new_id(WRITE_OFF_PREFIX),
                key,
                currency,
                loss.amount,
                loss.reason,
                loss.actor,
                loss.at,
            ),
        )
    return True
