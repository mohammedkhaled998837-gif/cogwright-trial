"""`cogwright catalogue`: parts, stock and the labour rate card."""

from __future__ import annotations

import click

from cogwright.cli.commands import catalogue_parts, catalogue_stock
from cogwright.specs.enums import PartClass, RateClass

CLASSES = [member.value for member in PartClass]
RATE_CLASSES = [member.value for member in RateClass]


@click.group("catalogue")
def catalogue_group() -> None:
    """Manage the parts catalogue and the labour rate card."""


catalogue_parts.register(catalogue_group)
catalogue_stock.register(catalogue_group)
