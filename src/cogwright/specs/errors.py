"""The error taxonomy: stable codes, documented exit statuses, no silent repair.

Every failure Cogwright reports is one of the classes below. A caller can rely on
`code` staying stable across releases and on `exit_status` being the process exit
status the CLI produces, so a script can branch on a number instead of parsing a
message.

Three statuses exist, and they mean different things:

* ``0`` the question was answered and the answer is positive;
* ``1`` the question was answered, but the answer is negative or partial;
* ``2`` the input or the environment was unusable, so no answer exists.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import IntEnum
from typing import Any


class ExitStatus(IntEnum):
    """Process exit statuses, one per kind of outcome."""

    OK = 0
    NEGATIVE = 1
    UNUSABLE = 2


class CogwrightError(Exception):
    """Base class for every error Cogwright raises on purpose.

    A subclass fixes `code` and `exit_status`; instances carry an optional
    structured context so the CLI can emit machine-readable detail without the
    message having to be re-parsed.
    """

    code: str = "internal_error"
    exit_status: ExitStatus = ExitStatus.UNUSABLE

    def __init__(self, message: str, **context: Any) -> None:
        super().__init__(message)
        self.message = message
        self.context: dict[str, Any] = dict(context)

    def to_payload(self) -> dict[str, Any]:
        """A JSON-safe description of the failure, including its context."""
        payload: dict[str, Any] = {
            "error": self.code,
            "message": self.message,
            "exit_status": int(self.exit_status),
        }
        if self.context:
            payload["context"] = self.context
        return payload


class UsageError(CogwrightError):
    """The command line itself was malformed."""

    code = "usage_error"
    exit_status = ExitStatus.UNUSABLE


class ValidationError(CogwrightError):
    """A value was rejected: empty, malformed, out of range or inconsistent."""

    code = "validation_error"
    exit_status = ExitStatus.UNUSABLE


class NotFoundError(CogwrightError):
    """A referenced record does not exist."""

    code = "not_found"
    exit_status = ExitStatus.UNUSABLE


class ConflictError(CogwrightError):
    """The write would violate a uniqueness or reference rule."""

    code = "conflict"
    exit_status = ExitStatus.UNUSABLE


class StateTransitionError(CogwrightError):
    """The requested state change is not allowed from the current state."""

    code = "invalid_state_transition"
    exit_status = ExitStatus.UNUSABLE


class RuleViolationError(CogwrightError):
    """A domain rule forbids the operation, for example an out-of-calibration tool.

    Distinct from `ValidationError` because the input is well formed: it is the
    combination of facts that is refused.
    """

    code = "rule_violation"
    exit_status = ExitStatus.NEGATIVE


class MoneyError(CogwrightError):
    """An amount was malformed, of the wrong currency, or not representable."""

    code = "money_invalid"
    exit_status = ExitStatus.UNUSABLE


class StorageError(CogwrightError):
    """The database could not be opened, migrated or written."""

    code = "storage_error"
    exit_status = ExitStatus.UNUSABLE


class ConfigError(CogwrightError):
    """Configuration was missing or unusable."""

    code = "config_error"
    exit_status = ExitStatus.UNUSABLE


class NoResultError(CogwrightError):
    """The question was answerable and the answer is "nothing".

    An empty listing is a real answer, not a failure, so it exits ``1`` with a code
    a script can branch on instead of an empty document it has to inspect.
    """

    code = "no_result"
    exit_status = ExitStatus.NEGATIVE


class UnhealthyError(CogwrightError):
    """A health check found something wrong that the caller should act on."""

    code = "unhealthy"
    exit_status = ExitStatus.NEGATIVE


class PartialResultError(CogwrightError):
    """Some rows were applied and some were refused; the batch did not commit.

    Reported with status ``1``: the caller asked a question and got a real answer
    (which rows were bad), but the operation did not succeed.
    """

    code = "partial_result"
    exit_status = ExitStatus.NEGATIVE

    def __init__(self, message: str, failures: Mapping[str, str], **context: Any) -> None:
        super().__init__(message, failures=dict(failures), **context)
        self.failures = dict(failures)
