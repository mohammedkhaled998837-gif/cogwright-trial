"""Suppliers and the orders placed on them, as one append-only migration.

Buying parts is the other half of the shelf: stock only ever arrived by being typed in
at registration. A purchase order is what a shop shows a supplier when the delivery
disagrees with the invoice, so it is a document, and receiving it is what moves stock.
"""

from __future__ import annotations

PURCHASING_SCHEMA: tuple[str, ...] = (
    "INSERT INTO sequences (name, next_value) VALUES ('purchase_order', 1)",
    """
    CREATE TABLE suppliers (
        id              TEXT PRIMARY KEY,
        code            TEXT NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
        name            TEXT NOT NULL CHECK (length(trim(name)) > 0),
        currency        TEXT NOT NULL CHECK (length(currency) = 3),
        notes           TEXT NOT NULL DEFAULT '',
        is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE purchase_orders (
        id              TEXT PRIMARY KEY,
        number          TEXT NOT NULL UNIQUE CHECK (number LIKE 'PO-%-_____'),
        supplier_id     TEXT NOT NULL REFERENCES suppliers (id) ON DELETE RESTRICT,
        state           TEXT NOT NULL CHECK (
                            state IN ('ordered', 'received', 'cancelled')
                        ),
        currency        TEXT NOT NULL CHECK (length(currency) = 3),
        ordered_at      TEXT NOT NULL,
        received_at     TEXT,
        note            TEXT NOT NULL DEFAULT '',
        created_at      TEXT NOT NULL,
        updated_at      TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE purchase_order_lines (
        id                  TEXT PRIMARY KEY,
        purchase_order_id   TEXT NOT NULL REFERENCES purchase_orders (id) ON DELETE CASCADE,
        part_id             TEXT NOT NULL REFERENCES parts (id) ON DELETE RESTRICT,
        quantity            INTEGER NOT NULL CHECK (quantity > 0),
        unit_cost_minor     INTEGER NOT NULL CHECK (unit_cost_minor >= 0),
        UNIQUE (purchase_order_id, part_id)
    )
    """,
    "CREATE INDEX idx_purchase_orders_supplier ON purchase_orders (supplier_id, ordered_at)",
)
