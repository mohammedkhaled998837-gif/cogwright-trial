"""Constraint failures become the domain error a caller can act on."""

from __future__ import annotations

from cogwright.specs.errors import ConflictError, StorageError
from cogwright.store.integrity import as_domain_error


def _failure(reason: str) -> StorageError:
    return StorageError("statement failed", reason=reason, sql="INSERT")


def test_a_unique_violation_is_a_conflict() -> None:
    error = as_domain_error(
        _failure("UNIQUE constraint failed: customers.code"), entity="customer", detail="code ACME"
    )
    assert isinstance(error, ConflictError)
    assert error.context["detail"] == "code ACME"


def test_a_foreign_key_violation_is_a_conflict() -> None:
    error = as_domain_error(
        _failure("FOREIGN KEY constraint failed"), entity="site", detail="id site_1"
    )
    assert isinstance(error, ConflictError)
    assert "does not exist" in error.message


def test_a_not_null_violation_is_a_conflict() -> None:
    error = as_domain_error(
        _failure("NOT NULL constraint failed: sites.code"), entity="site", detail="id site_1"
    )
    assert isinstance(error, ConflictError)
    assert "missing a required value" in error.message


def test_anything_else_passes_through_unchanged() -> None:
    failure = _failure("database is locked")
    assert as_domain_error(failure, entity="customer", detail="x") is failure
