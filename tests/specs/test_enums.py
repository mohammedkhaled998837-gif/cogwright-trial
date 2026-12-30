"""The vocabulary is closed and its parser reports what it accepts."""

from __future__ import annotations

import pytest

from cogwright.specs.enums import Priority, RateClass, WorkOrderState, parse_enum
from cogwright.specs.errors import ValidationError


def test_parse_accepts_the_stored_text_form() -> None:
    assert parse_enum(WorkOrderState, "in_progress", field="state") is WorkOrderState.IN_PROGRESS


def test_parse_normalises_case_and_separators() -> None:
    assert parse_enum(WorkOrderState, "Awaiting-Parts", field="state") is (
        WorkOrderState.AWAITING_PARTS
    )


def test_parse_lists_the_valid_values_on_failure() -> None:
    with pytest.raises(ValidationError) as raised:
        parse_enum(Priority, "urgent", field="priority")
    assert "emergency" in raised.value.message
    assert raised.value.context == {"field": "priority", "value": "urgent"}


def test_every_member_value_is_unique_and_snake_case() -> None:
    for enum_type in (WorkOrderState, Priority, RateClass):
        values = [member.value for member in enum_type]
        assert len(values) == len(set(values))
        assert all(value.replace("_", "").isalnum() for value in values)
