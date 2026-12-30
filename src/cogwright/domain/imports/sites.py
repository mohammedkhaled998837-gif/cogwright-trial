"""Reading a spreadsheet into the shop, one entity per module.

Every importer follows the same contract: the header must be understood before a row is
read, every row lands or none does, and every refused row is reported with its line
number and the reason.
"""

from __future__ import annotations

from cogwright.domain.base import Service
from cogwright.domain.customers import CustomerService
from cogwright.domain.imports.batch import IGNORED_COLUMNS, ImportResult, _run_batch
from cogwright.domain.sites import SiteService
from cogwright.specs.clock import Clock
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database

SITE_REQUIRED_COLUMNS = ("customer_code", "code", "name", "country")
SITE_OPTIONAL_COLUMNS = ("city", "region", "postal_code", "timezone")
SITE_COLUMNS = SITE_REQUIRED_COLUMNS + SITE_OPTIONAL_COLUMNS


class SiteImportService(Service):
    """Imports a site list, refusing the whole file if any row is bad."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._sites = SiteService(database, clock, audit)
        self._customers = CustomerService(database, clock, audit)

    def check_columns(self, columns: list[str]) -> None:
        normalised = [column.strip().lower() for column in columns]
        unknown = sorted(set(normalised) - set(SITE_COLUMNS) - set(IGNORED_COLUMNS))
        if unknown:
            raise ValidationError(
                "the file has columns Cogwright does not recognise",
                unknown=unknown,
                known=list(SITE_COLUMNS),
            )
        missing = [column for column in SITE_REQUIRED_COLUMNS if column not in normalised]
        if missing:
            raise ValidationError("the file is missing required columns", missing=missing)

    def import_sites(self, *, actor: str, rows: list[dict[str, str]]) -> ImportResult:
        """Import every site, or none of them."""
        actor = self.require_actor(actor)
        if not rows:
            return ImportResult(imported=0)
        self.check_columns(list(rows[0]))

        def land(_: int, row: dict[str, str]) -> None:
            cleaned = {key.strip().lower(): (value or "").strip() for key, value in row.items()}
            customer = self._customers.by_code(cleaned["customer_code"])
            self._sites.create(
                actor=actor,
                customer_id=customer.id,
                code=cleaned["code"],
                name=cleaned["name"],
                country=cleaned["country"],
                city=cleaned.get("city", ""),
                region=cleaned.get("region", ""),
                postal_code=cleaned.get("postal_code", ""),
                timezone=cleaned.get("timezone") or "UTC",
            )

        return _run_batch(self.database, rows, land)
