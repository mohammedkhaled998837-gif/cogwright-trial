"""Reading a spreadsheet into the shop, one entity per module.

Every importer follows the same contract: the header must be understood before a row is
read, every row lands or none does, and every refused row is reported with its line
number and the reason.
"""

from __future__ import annotations

from cogwright.domain.base import Service
from cogwright.domain.customers import CustomerService
from cogwright.domain.imports.batch import IGNORED_COLUMNS, ImportResult, _run_batch
from cogwright.specs.clock import Clock
from cogwright.specs.enums import PaymentTerms, parse_enum
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database

CUSTOMER_REQUIRED_COLUMNS = ("code", "name")
CUSTOMER_OPTIONAL_COLUMNS = ("currency", "terms", "tax_exempt", "notes")
CUSTOMER_COLUMNS = CUSTOMER_REQUIRED_COLUMNS + CUSTOMER_OPTIONAL_COLUMNS


class CustomerImportService(Service):
    """Imports a customer list, refusing the whole file if any row is bad."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._customers = CustomerService(database, clock, audit)

    def check_columns(self, columns: list[str]) -> None:
        normalised = [column.strip().lower() for column in columns]
        unknown = sorted(set(normalised) - set(CUSTOMER_COLUMNS) - set(IGNORED_COLUMNS))
        if unknown:
            raise ValidationError(
                "the file has columns Cogwright does not recognise",
                unknown=unknown,
                known=list(CUSTOMER_COLUMNS),
            )
        missing = [column for column in CUSTOMER_REQUIRED_COLUMNS if column not in normalised]
        if missing:
            raise ValidationError("the file is missing required columns", missing=missing)

    def import_customers(
        self, *, actor: str, rows: list[dict[str, str]], currency: str
    ) -> ImportResult:
        """Import every customer, or none of them."""
        actor = self.require_actor(actor)
        if not rows:
            return ImportResult(imported=0)
        self.check_columns(list(rows[0]))

        def land(_: int, row: dict[str, str]) -> None:
            cleaned = {key.strip().lower(): (value or "").strip() for key, value in row.items()}
            terms = cleaned.get("terms", "")
            self._customers.create(
                actor=actor,
                code=cleaned["code"],
                name=cleaned["name"],
                currency=cleaned.get("currency") or currency,
                terms=PaymentTerms.NET_30
                if not terms
                else parse_enum(PaymentTerms, terms, field="terms"),
                tax_exempt=cleaned.get("tax_exempt", "").lower() in {"yes", "true", "1"},
                notes=cleaned.get("notes", ""),
            )

        return _run_batch(self.database, rows, land)
