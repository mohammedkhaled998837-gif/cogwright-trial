"""The statement module: the command it hangs off the customer group."""

from __future__ import annotations

import click

from cogwright.cli.commands import customer_statement


def test_the_statement_command_is_attached() -> None:
    """The module puts its own command on the group, so the group does not import it back."""
    assert isinstance(customer_statement.statement_command, click.Command)
    assert customer_statement.statement_command.name == "statement"
