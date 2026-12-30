"""The money export is three modules joined by one lookup: nothing may fall out of the join."""

from __future__ import annotations

from cogwright.store.export_money import MONEY_COLUMNS, MONEY_QUERIES
from cogwright.store.export_money_boards import MONEY_QUERIES as BOARD_QUERIES
from cogwright.store.export_money_columns import MONEY_COLUMNS as COLUMNS
from cogwright.store.export_money_movements import MONEY_QUERIES as MOVEMENT_QUERIES


def test_every_column_set_has_a_query() -> None:
    """A trail with columns and no query exports an empty file, so the two must line up."""
    assert set(MONEY_COLUMNS) <= set(MONEY_QUERIES)


def test_the_columns_are_the_columns_module() -> None:
    assert MONEY_COLUMNS is COLUMNS


def test_the_queries_are_the_two_modules_joined() -> None:
    assert MONEY_QUERIES == {**MOVEMENT_QUERIES, **BOARD_QUERIES}
    assert not set(MOVEMENT_QUERIES) & set(BOARD_QUERIES)


def test_a_trail_carries_its_columns_and_its_query() -> None:
    """One trail end to end: the payments export has columns and SQL to fill them."""
    assert "payments" in MONEY_COLUMNS
    assert "FROM invoice_payments" in MONEY_QUERIES["payments"]
