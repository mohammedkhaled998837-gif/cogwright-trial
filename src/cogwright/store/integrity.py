"""Translate a database constraint failure into the error a caller can act on.

A UNIQUE or FOREIGN KEY violation is not a storage fault: the caller asked for
something the data refuses. Repositories translate it here so the domain layer and
the CLI see `conflict` with the fact that clashed, instead of a generic storage
error with SQL in it.
"""

from __future__ import annotations

from cogwright.specs.errors import CogwrightError, ConflictError, StorageError

UNIQUE_MARKER = "UNIQUE constraint failed"
FOREIGN_KEY_MARKER = "FOREIGN KEY constraint failed"
NOT_NULL_MARKER = "NOT NULL constraint failed"


def as_domain_error(failure: StorageError, *, entity: str, detail: str) -> CogwrightError:
    """Map a constraint violation onto the matching domain error, or pass it through."""
    reason = str(failure.context.get("reason", ""))
    if UNIQUE_MARKER in reason:
        return ConflictError(
            f"{entity} already exists with those identifying values",
            entity=entity,
            detail=detail,
            reason=reason,
        )
    if FOREIGN_KEY_MARKER in reason:
        return ConflictError(
            f"{entity} refers to a record that does not exist",
            entity=entity,
            detail=detail,
            reason=reason,
        )
    if NOT_NULL_MARKER in reason:
        return ConflictError(
            f"{entity} is missing a required value",
            entity=entity,
            detail=detail,
            reason=reason,
        )
    return failure
