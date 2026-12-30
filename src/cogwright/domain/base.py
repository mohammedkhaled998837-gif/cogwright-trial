"""What every service needs: a database, a clock, an audit trail, and a rule about actors.

The actor rule lives in one place on purpose. An audited write without an actor is
refused before anything is written, so there is no code path that can produce an
unattributed mutation.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from cogwright.specs.clock import Clock
from cogwright.specs.errors import ValidationError
from cogwright.store.audit import AuditTrail
from cogwright.store.database import Database


class Service:
    """Shared plumbing for the domain services."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        self.database = database
        self.clock = clock
        self.audit = audit

    def stamp(self) -> str:
        """The current instant in the stored form."""
        from cogwright.specs.clock import to_iso

        return to_iso(self.clock.now())

    def require_actor(self, actor: str) -> str:
        cleaned = (actor or "").strip()
        if not cleaned:
            raise ValidationError("this operation needs an actor")
        if len(cleaned) > 80:
            raise ValidationError("actor must be at most 80 characters", length=len(cleaned))
        return cleaned

    def record(
        self,
        *,
        actor: str,
        action: str,
        entity: str,
        entity_id: str,
        payload: Mapping[str, Any] | None = None,
    ) -> None:
        """Append an audit entry for a mutation that just happened."""
        self.audit.record(
            actor=self.require_actor(actor),
            action=action,
            entity=entity,
            entity_id=entity_id,
            payload=payload,
        )
