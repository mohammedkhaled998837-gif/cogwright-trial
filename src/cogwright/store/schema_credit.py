"""The credit limit a customer account carries, as its own migration.

Added as a nullable column rather than a table because a limit belongs to the account
and nothing else: `NULL` means no limit, which is what every account starts with, so
the migration changes no existing behaviour.
"""

from __future__ import annotations

CREDIT_LIMIT_SCHEMA: tuple[str, ...] = (
    """
    ALTER TABLE customers ADD COLUMN credit_limit_minor INTEGER
        CHECK (credit_limit_minor IS NULL OR credit_limit_minor >= 0)
    """,
)
