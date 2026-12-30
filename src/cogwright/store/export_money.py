"""The money exports: the trails an accountant reads, kept apart from the master data.

The columns, the queries that fill them and the two lookup tables that put them together. The
columns and the queries live in modules of their own so this file stays the join between them.
"""

from __future__ import annotations

from cogwright.store.export_money_boards import MONEY_QUERIES as BOARD_QUERIES
from cogwright.store.export_money_columns import MONEY_COLUMNS
from cogwright.store.export_money_movements import MONEY_QUERIES as MOVEMENT_QUERIES

MONEY_QUERIES: dict[str, str] = {**MOVEMENT_QUERIES, **BOARD_QUERIES}

__all__ = ["MONEY_COLUMNS", "MONEY_QUERIES"]
