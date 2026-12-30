"""The frozen DDL and the enumerations must not drift apart."""

from __future__ import annotations

import re

from cogwright.specs.enums import PaymentTerms, UnitStatus
from cogwright.store.schema import INITIAL_SCHEMA

DDL = "\n".join(INITIAL_SCHEMA)


def _check_values(column: str) -> set[str]:
    """The quoted values of the CHECK clause that constrains `column`."""
    match = re.search(rf"{column}\s+(?:TEXT\s+)?NOT NULL\s+CHECK\s*\((.*?)\)", DDL, re.S)
    assert match is not None, f"no CHECK clause for {column}"
    return set(re.findall(r"'([a-z0-9_]+)'", match.group(1)))


def test_customer_terms_match_the_enumeration() -> None:
    assert _check_values("terms") == {member.value for member in PaymentTerms}


def test_unit_status_matches_the_enumeration() -> None:
    assert _check_values("status") == {member.value for member in UnitStatus}


def test_audit_log_requires_an_actor() -> None:
    assert "length(trim(actor)) > 0" in DDL


def test_every_foreign_key_is_declared_with_restrict() -> None:
    assert "REFERENCES customers (id) ON DELETE RESTRICT" in DDL
    assert "REFERENCES sites (id) ON DELETE RESTRICT" in DDL
    assert "REFERENCES equipment_models (id) ON DELETE RESTRICT" in DDL


def test_serial_numbers_are_unique() -> None:
    assert "serial_number       TEXT NOT NULL UNIQUE" in DDL


def test_money_is_never_stored_as_a_float() -> None:
    assert "REAL" not in DDL.upper()
    assert "DOUBLE" not in DDL.upper()
