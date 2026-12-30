"""The cover module: the command it holds and the boards it prints."""

from __future__ import annotations

import click

from cogwright.cli.commands import report_cover
from cogwright.domain.report_quality_types import PartCover
from cogwright.specs.money import Money


def test_the_module_holds_the_cover_command() -> None:
    """The command the stock module registers is defined here."""
    assert isinstance(report_cover.cover_command, click.Command)
    assert report_cover.cover_command.name == "cover"


def test_a_part_cover_row_names_the_part_and_its_shelf() -> None:
    row = PartCover(
        sku="BRG-1",
        name="Bearing",
        on_hand=4,
        used=6,
        months=2.0,
        value=Money(5000, "USD"),
        reorder_point=10,
    )
    assert row.sku == "BRG-1"
    assert row.months == 2.0


def test_the_two_boards_are_attached_to_the_module() -> None:
    assert report_cover.COVER_BOARD is not None
    assert report_cover.CLASS_COVER_BOARD is not None
