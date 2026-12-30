"""The error taxonomy is a contract: stable codes, documented exit statuses."""

from __future__ import annotations

import pytest

from cogwright.specs import errors


def test_every_error_declares_a_unique_code() -> None:
    codes = [
        cls.code
        for cls in vars(errors).values()
        if isinstance(cls, type) and issubclass(cls, errors.CogwrightError)
    ]
    assert len(codes) == len(set(codes))


def test_negative_answers_exit_one_and_unusable_input_exits_two() -> None:
    assert errors.RuleViolationError.exit_status is errors.ExitStatus.NEGATIVE
    assert errors.PartialResultError.exit_status is errors.ExitStatus.NEGATIVE
    assert errors.ValidationError.exit_status is errors.ExitStatus.UNUSABLE
    assert errors.NotFoundError.exit_status is errors.ExitStatus.UNUSABLE


def test_payload_carries_code_message_status_and_context() -> None:
    error = errors.NotFoundError("no such customer", customer_id="cus_1")
    assert error.to_payload() == {
        "error": "not_found",
        "message": "no such customer",
        "exit_status": 2,
        "context": {"customer_id": "cus_1"},
    }


def test_payload_omits_empty_context() -> None:
    assert "context" not in errors.ValidationError("bad").to_payload()


def test_partial_result_keeps_the_failures_it_refused() -> None:
    error = errors.PartialResultError("3 of 5 rows refused", failures={"row 2": "unknown part"})
    assert error.failures == {"row 2": "unknown part"}
    assert error.context["failures"] == {"row 2": "unknown part"}
    assert error.exit_status is errors.ExitStatus.NEGATIVE


def test_context_is_copied_not_aliased() -> None:
    context = {"field": "rate"}
    error = errors.ValidationError("bad rate", **context)
    context["field"] = "changed"
    assert error.context["field"] == "rate"


def test_error_is_a_real_exception_with_the_message() -> None:
    with pytest.raises(errors.ConfigError) as raised:
        raise errors.ConfigError("database path is not set")
    assert str(raised.value) == "database path is not set"
