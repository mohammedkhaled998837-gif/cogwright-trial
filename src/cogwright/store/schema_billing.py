"""The catalogue and billing tables, as one append-only migration.

Parts, stock movements, the labour rate card, quotations, invoices and the lines that
feed them are created together because they reference each other: a quotation prices
labour and parts, and an invoice is built from an accepted quotation.
"""

from __future__ import annotations

CATALOGUE_AND_BILLING_SCHEMA: tuple[str, ...] = (
    """
    CREATE TABLE parts (
        id                  TEXT PRIMARY KEY,
        sku                 TEXT NOT NULL UNIQUE CHECK (length(trim(sku)) > 0),
        name                TEXT NOT NULL CHECK (length(trim(name)) > 0),
        part_class          TEXT NOT NULL CHECK (
                                part_class IN ('consumable', 'bearing', 'seal', 'fastener',
                                               'electrical', 'machined', 'component')
                            ),
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        unit_cost_minor     INTEGER NOT NULL CHECK (unit_cost_minor >= 0),
        unit_price_minor    INTEGER NOT NULL CHECK (unit_price_minor >= 0),
        stock_on_hand       INTEGER NOT NULL DEFAULT 0 CHECK (stock_on_hand >= 0),
        reorder_point       INTEGER NOT NULL DEFAULT 0 CHECK (reorder_point >= 0),
        superseded_by       TEXT REFERENCES parts (id) ON DELETE RESTRICT,
        is_active           INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
        created_at          TEXT NOT NULL,
        updated_at          TEXT NOT NULL,
        CHECK (superseded_by IS NULL OR superseded_by <> id)
    )
    """,
    "CREATE INDEX idx_parts_class ON parts (part_class, is_active)",
    """
    CREATE TABLE labour_rates (
        rate_class          TEXT PRIMARY KEY CHECK (
                                rate_class IN ('apprentice', 'standard', 'diagnostic', 'field',
                                               'overtime')
                            ),
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        hourly_rate_minor   INTEGER NOT NULL CHECK (hourly_rate_minor >= 0),
        updated_at          TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE work_order_labour (
        id              TEXT PRIMARY KEY,
        work_order_id   TEXT NOT NULL REFERENCES work_orders (id) ON DELETE CASCADE,
        technician      TEXT NOT NULL CHECK (length(trim(technician)) > 0),
        rate_class      TEXT NOT NULL CHECK (
                            rate_class IN ('apprentice', 'standard', 'diagnostic', 'field',
                                           'overtime')
                        ),
        hours_hundredths INTEGER NOT NULL CHECK (hours_hundredths > 0),
        rate_minor      INTEGER NOT NULL CHECK (rate_minor >= 0),
        performed_on    TEXT NOT NULL,
        note            TEXT NOT NULL DEFAULT '',
        recorded_at     TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_labour_order ON work_order_labour (work_order_id)",
    """
    CREATE TABLE work_order_parts (
        id                  TEXT PRIMARY KEY,
        work_order_id       TEXT NOT NULL REFERENCES work_orders (id) ON DELETE CASCADE,
        part_id             TEXT NOT NULL REFERENCES parts (id) ON DELETE RESTRICT,
        quantity            INTEGER NOT NULL CHECK (quantity > 0),
        unit_price_minor    INTEGER NOT NULL CHECK (unit_price_minor >= 0),
        unit_cost_minor     INTEGER NOT NULL CHECK (unit_cost_minor >= 0),
        note                TEXT NOT NULL DEFAULT '',
        recorded_at         TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_order_parts_order ON work_order_parts (work_order_id)",
    """
    CREATE TABLE quotations (
        id                  TEXT PRIMARY KEY,
        work_order_id       TEXT NOT NULL REFERENCES work_orders (id) ON DELETE RESTRICT,
        revision            INTEGER NOT NULL CHECK (revision >= 1),
        state               TEXT NOT NULL CHECK (
                                state IN ('draft', 'issued', 'accepted', 'declined', 'expired',
                                          'superseded')
                            ),
        currency            TEXT NOT NULL CHECK (length(currency) = 3),
        labour_minor        INTEGER NOT NULL CHECK (labour_minor >= 0),
        parts_minor         INTEGER NOT NULL CHECK (parts_minor >= 0),
        subtotal_minor      INTEGER NOT NULL CHECK (subtotal_minor >= 0),
        discount_minor      INTEGER NOT NULL CHECK (discount_minor >= 0),
        tax_minor           INTEGER NOT NULL CHECK (tax_minor >= 0),
        total_minor         INTEGER NOT NULL CHECK (total_minor >= 0),
        covered_minor       INTEGER NOT NULL CHECK (covered_minor >= 0),
        tax_rate_basis_points INTEGER NOT NULL CHECK (tax_rate_basis_points >= 0),
        note                TEXT NOT NULL DEFAULT '',
        issued_at           TEXT,
        expires_at          TEXT,
        accepted_at         TEXT,
        created_at          TEXT NOT NULL,
        updated_at          TEXT NOT NULL,
        UNIQUE (work_order_id, revision),
        CHECK (discount_minor <= subtotal_minor),
        CHECK (subtotal_minor = labour_minor + parts_minor),
        CHECK (total_minor = subtotal_minor - discount_minor - covered_minor + tax_minor)
    )
    """,
    "CREATE UNIQUE INDEX idx_quotation_one_open ON quotations (work_order_id) "
    "WHERE state IN ('draft', 'issued')",
    """
    CREATE TABLE invoices (
        id              TEXT PRIMARY KEY,
        number          TEXT NOT NULL UNIQUE CHECK (number LIKE 'INV-%-_____'),
        work_order_id   TEXT NOT NULL REFERENCES work_orders (id) ON DELETE RESTRICT,
        quotation_id    TEXT NOT NULL REFERENCES quotations (id) ON DELETE RESTRICT,
        state           TEXT NOT NULL CHECK (
                            state IN ('draft', 'issued', 'part_paid', 'paid', 'void', 'credited')
                        ),
        currency        TEXT NOT NULL CHECK (length(currency) = 3),
        subtotal_minor  INTEGER NOT NULL CHECK (subtotal_minor >= 0),
        tax_minor       INTEGER NOT NULL CHECK (tax_minor >= 0),
        total_minor     INTEGER NOT NULL CHECK (total_minor >= 0),
        paid_minor      INTEGER NOT NULL DEFAULT 0 CHECK (paid_minor >= 0),
        issued_at       TEXT,
        due_at          TEXT,
        note            TEXT NOT NULL DEFAULT '',
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL,
        CHECK (paid_minor <= total_minor)
    )
    """,
    "CREATE INDEX idx_invoices_order ON invoices (work_order_id)",
)


__all__ = ["CATALOGUE_AND_BILLING_SCHEMA"]
