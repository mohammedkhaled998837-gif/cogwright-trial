"""The export columns, declared once and read by the export itself."""

from __future__ import annotations

from cogwright.store import export, export_columns


def test_the_export_reads_the_declared_columns() -> None:
    """The module the export composes is the one that declares them."""
    assert export.EXPORT_COLUMNS is export_columns.EXPORT_COLUMNS
    assert vars(export)["_QUERIES"] is export_columns._QUERIES


def test_every_declared_entity_has_a_statement() -> None:
    """A column list with no query behind it would export an empty file and say nothing."""
    assert set(export_columns.EXPORT_COLUMNS) <= set(export_columns._QUERIES)


def test_the_money_columns_come_from_the_money_module() -> None:
    """Money columns are declared with the money queries, so both sides stay one list."""
    assert "payments" in export_columns.EXPORT_COLUMNS
