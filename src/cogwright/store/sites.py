"""Site persistence."""

from __future__ import annotations

import sqlite3

from cogwright.specs.errors import NotFoundError, StorageError, ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.records import CUSTOMER_PREFIX, SITE_PREFIX, Site
from cogwright.store.database import Database
from cogwright.store.integrity import as_domain_error

_COLUMNS = (
    "id, customer_id, code, name, address_line1, address_line2, city, region, "
    "postal_code, country, timezone, created_at, updated_at"
)


def site_from_row(row: sqlite3.Row) -> Site:
    return Site(
        id=str(row["id"]),
        customer_id=str(row["customer_id"]),
        code=str(row["code"]),
        name=str(row["name"]),
        address_line1=str(row["address_line1"]),
        address_line2=str(row["address_line2"]),
        city=str(row["city"]),
        region=str(row["region"]),
        postal_code=str(row["postal_code"]),
        country=str(row["country"]),
        timezone=str(row["timezone"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class SiteRepository:
    """Reads and writes the `sites` table."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def add(self, site: Site) -> Site:
        try:
            self._database.execute(
                "INSERT INTO sites (id, customer_id, code, name, address_line1, "
                "address_line2, city, region, postal_code, country, timezone, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    site.id,
                    site.customer_id,
                    site.code,
                    site.name,
                    site.address_line1,
                    site.address_line2,
                    site.city,
                    site.region,
                    site.postal_code,
                    site.country,
                    site.timezone,
                    site.created_at,
                    site.updated_at,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(
                failure,
                entity="site",
                detail=f"customer {site.customer_id} code {site.code}",
            ) from failure
        return site

    def get(self, site_id: str) -> Site:
        parse_id(site_id, SITE_PREFIX)
        row = self._database.query_one(
            "SELECT id, customer_id, code, name, address_line1, address_line2, city, region, "
            "postal_code, country, timezone, created_at, updated_at FROM sites WHERE id = ?",
            (site_id,),
        )
        if row is None:
            raise NotFoundError("no such site", site_id=site_id)
        return site_from_row(row)

    def find(self, customer_id: str, code: str) -> Site | None:
        parse_id(customer_id, CUSTOMER_PREFIX)
        row = self._database.query_one(
            "SELECT id, customer_id, code, name, address_line1, address_line2, city, region, "
            "postal_code, country, timezone, created_at, "
            "updated_at FROM sites WHERE customer_id = ? AND code = ?",
            (customer_id, code.strip().upper()),
        )
        return None if row is None else site_from_row(row)

    def list_for_customer(self, customer_id: str, *, limit: int = 100) -> list[Site]:
        parse_id(customer_id, CUSTOMER_PREFIX)
        if limit < 1 or limit > 1000:
            raise ValidationError("limit must be between 1 and 1000", limit=limit)
        rows = self._database.query(
            "SELECT id, customer_id, code, name, address_line1, address_line2, city, region, "
            "postal_code, country, timezone, created_at, "
            "updated_at FROM sites WHERE customer_id = ? ORDER BY code LIMIT ?",
            (customer_id, limit),
        )
        return [site_from_row(row) for row in rows]

    def count(self) -> int:
        return int(self._database.scalar("SELECT count(*) FROM sites") or 0)

    def save(self, site: Site) -> Site:
        try:
            self._database.execute(
                """
                UPDATE sites
                   SET code = ?, name = ?, address_line1 = ?, address_line2 = ?, city = ?,
                       region = ?, postal_code = ?, country = ?, timezone = ?, updated_at = ?
                 WHERE id = ?
                """,
                (
                    site.code,
                    site.name,
                    site.address_line1,
                    site.address_line2,
                    site.city,
                    site.region,
                    site.postal_code,
                    site.country,
                    site.timezone,
                    site.updated_at,
                    site.id,
                ),
            )
        except StorageError as failure:
            raise as_domain_error(failure, entity="site", detail=f"id {site.id}") from failure
        return self.get(site.id)
