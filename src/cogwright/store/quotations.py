"""The quotation repository: the offers a shop makes before any work is agreed.

Kept apart from the labour and part line repositories because a quotation is a document with a
state of its own - raised, accepted, declined - where a line is a row on a job. It reads the same
work-order id and nothing else.
"""

from __future__ import annotations

import sqlite3

from cogwright.specs.enums import QuotationState
from cogwright.specs.errors import NotFoundError, StorageError
from cogwright.specs.ids import parse_id
from cogwright.specs.money import Money
from cogwright.specs.records.billing_documents import QUOTATION_PREFIX, Quotation
from cogwright.specs.records.work import WORK_ORDER_PREFIX
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error

_QUOTATION_COLUMNS = (
    "id, work_order_id, revision, state, currency, labour_minor, parts_minor, subtotal_minor, "
    "discount_minor, tax_minor, total_minor, covered_minor, tax_rate_basis_points, note, "
    "issued_at, expires_at, accepted_at, created_at, updated_at"
)


def quotation_from_row(row: sqlite3.Row) -> Quotation:
    currency = str(row["currency"])
    issued = row["issued_at"]
    expires = row["expires_at"]
    accepted = row["accepted_at"]
    return Quotation(
        id=str(row["id"]),
        work_order_id=str(row["work_order_id"]),
        revision=int(row["revision"]),
        state=QuotationState(str(row["state"])),
        labour=Money(int(row["labour_minor"]), currency),
        parts=Money(int(row["parts_minor"]), currency),
        subtotal=Money(int(row["subtotal_minor"]), currency),
        discount=Money(int(row["discount_minor"]), currency),
        tax=Money(int(row["tax_minor"]), currency),
        total=Money(int(row["total_minor"]), currency),
        covered=Money(int(row["covered_minor"]), currency),
        tax_rate_basis_points=int(row["tax_rate_basis_points"]),
        note=str(row["note"]),
        issued_at=None if issued is None else str(issued),
        expires_at=None if expires is None else str(expires),
        accepted_at=None if accepted is None else str(accepted),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class QuotationRepository:
    """Reads and writes the `quotations` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, quotation: Quotation) -> Quotation:
        try:
            self._database.execute(
                "INSERT INTO quotations (id, work_order_id, revision, state, currency, "
                "labour_minor, parts_minor, subtotal_minor, discount_minor, tax_minor, "
                "total_minor, covered_minor, tax_rate_basis_points, note, issued_at, "
                "expires_at, accepted_at, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    quotation.id,
                    quotation.work_order_id,
                    quotation.revision,
                    quotation.state.value,
                    quotation.currency,
                    quotation.labour.minor,
                    quotation.parts.minor,
                    quotation.subtotal.minor,
                    quotation.discount.minor,
                    quotation.tax.minor,
                    quotation.total.minor,
                    quotation.covered.minor,
                    quotation.tax_rate_basis_points,
                    quotation.note,
                    quotation.issued_at,
                    quotation.expires_at,
                    quotation.accepted_at,
                    quotation.created_at,
                    quotation.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="quotation", detail=f"work order {quotation.work_order_id}"
            ) from failure
        return quotation

    def get(self, quotation_id: str) -> Quotation:
        parse_id(quotation_id, QUOTATION_PREFIX)
        row = self._database.query_one(
            "SELECT id, work_order_id, revision, state, currency, labour_minor, parts_minor, "
            "subtotal_minor, discount_minor, tax_minor, total_minor, covered_minor, "
            "tax_rate_basis_points, note, issued_at, expires_at, accepted_at, created_at, "
            "updated_at FROM quotations WHERE id = ?",
            (quotation_id,),
        )
        if row is None:
            raise NotFoundError("no such quotation", quotation_id=quotation_id)
        return quotation_from_row(row)

    def list_for(self, work_order_id: str) -> list[Quotation]:
        parse_id(work_order_id, WORK_ORDER_PREFIX)
        rows = self._database.query(
            "SELECT id, work_order_id, revision, state, currency, labour_minor, parts_minor, "
            "subtotal_minor, discount_minor, tax_minor, total_minor, covered_minor, "
            "tax_rate_basis_points, note, issued_at, expires_at, accepted_at, created_at, "
            "updated_at FROM quotations WHERE work_order_id = ? ORDER BY revision",
            (work_order_id,),
        )
        return [quotation_from_row(row) for row in rows]

    def latest(self, work_order_id: str) -> Quotation | None:
        rows = self.list_for(work_order_id)
        return rows[-1] if rows else None

    def open_for(self, work_order_id: str) -> Quotation | None:
        """The draft or issued quotation, if the job has one."""
        rows = [
            quotation
            for quotation in self.list_for(work_order_id)
            if quotation.state in {QuotationState.DRAFT, QuotationState.ISSUED}
        ]
        return rows[-1] if rows else None

    def supersede(
        self,
        work_order_id: str,
        stamp: str,
        *,
        keep_accepted: bool = False,
        keep_id: str | None = None,
    ) -> None:
        """Retire live revisions without losing when the customer accepted them."""
        self._database.execute(
            """UPDATE quotations SET state='superseded', superseded_at=?, updated_at=?
               WHERE work_order_id=? AND state IN ('accepted','issued','draft')
                 AND (state<>'accepted' OR NOT ?) AND id IS NOT ?""",
            (stamp, stamp, work_order_id, keep_accepted, keep_id),
        )

    def save(self, quotation: Quotation) -> Quotation:
        try:
            self._database.execute(
                """
                UPDATE quotations
                   SET state = ?, labour_minor = ?, parts_minor = ?, subtotal_minor = ?,
                       discount_minor = ?, tax_minor = ?, total_minor = ?, covered_minor = ?,
                       tax_rate_basis_points = ?, note = ?, issued_at = ?, expires_at = ?,
                       accepted_at = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    quotation.state.value,
                    quotation.labour.minor,
                    quotation.parts.minor,
                    quotation.subtotal.minor,
                    quotation.discount.minor,
                    quotation.tax.minor,
                    quotation.total.minor,
                    quotation.covered.minor,
                    quotation.tax_rate_basis_points,
                    quotation.note,
                    quotation.issued_at,
                    quotation.expires_at,
                    quotation.accepted_at,
                    quotation.updated_at,
                    quotation.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure, entity="quotation", detail=f"id {quotation.id}"
            ) from failure
        return self.get(quotation.id)
