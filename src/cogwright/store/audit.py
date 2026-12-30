"""The audit trail: every mutation, attributed, append-only, tamper-evident.

Each entry stores the SHA-256 of its own canonical content plus the hash of the
entry before it. That makes the trail a hash chain: editing an old row, deleting
one, or reordering two leaves a break that `verify()` reports with the id of the
first entry that no longer matches. The chain is not a signature - someone with
write access to the file can rebuild the whole chain - but it turns a silent edit
into a detectable one, which is what an audit trail is for.

The actor is attribution, not authentication: Cogwright records who the operator
said they were, and `SECURITY.md` says so plainly.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from cogwright.specs.clock import Clock, to_iso
from cogwright.specs.errors import ValidationError
from cogwright.store.database import Database

GENESIS_HASH = "0" * 64


@dataclass(frozen=True)
class AuditEntry:
    """One recorded mutation."""

    id: int
    at: str
    actor: str
    action: str
    entity: str
    entity_id: str
    payload: dict[str, Any]
    previous_hash: str
    entry_hash: str


@dataclass(frozen=True)
class AuditVerification:
    """The result of walking the chain."""

    checked: int
    first_broken_id: int | None

    @property
    def ok(self) -> bool:
        return self.first_broken_id is None


def canonical_payload(payload: Mapping[str, Any]) -> str:
    """Serialise a payload so the same facts always hash to the same bytes."""
    return json.dumps(dict(payload), sort_keys=True, separators=(",", ":"), default=str)


def entry_digest(
    *,
    at: str,
    actor: str,
    action: str,
    entity: str,
    entity_id: str,
    payload_text: str,
    previous_hash: str,
) -> str:
    """The SHA-256 of one entry's content chained to the hash before it."""
    material = "\x1f".join(
        [previous_hash, at, actor, action, entity, entity_id, payload_text]
    ).encode("utf-8")
    return hashlib.sha256(material).hexdigest()


class AuditTrail:
    """Writes and reads the audit trail."""

    def __init__(self, database: Database, clock: Clock) -> None:
        self._database = database
        self._clock = clock

    def record(
        self,
        *,
        actor: str,
        action: str,
        entity: str,
        entity_id: str,
        payload: Mapping[str, Any] | None = None,
    ) -> AuditEntry:
        """Append one entry; the caller must already hold the transaction."""
        cleaned_actor = actor.strip()
        if not cleaned_actor:
            raise ValidationError("an audited write requires a non-blank actor")
        if not action.strip():
            raise ValidationError("an audited write requires an action")
        if not entity.strip() or not entity_id.strip():
            raise ValidationError("an audited write requires an entity and its id")

        at = to_iso(self._clock.now())
        payload_text = canonical_payload(payload or {})
        previous_hash = self._last_hash()
        digest = entry_digest(
            at=at,
            actor=cleaned_actor,
            action=action.strip(),
            entity=entity.strip(),
            entity_id=entity_id.strip(),
            payload_text=payload_text,
            previous_hash=previous_hash,
        )
        entry_id = self._database.execute_returning_id(
            """
            INSERT INTO audit_log
                (at, actor, action, entity, entity_id, payload, previous_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                at,
                cleaned_actor,
                action.strip(),
                entity.strip(),
                entity_id.strip(),
                payload_text,
                previous_hash,
                digest,
            ),
        )
        return AuditEntry(
            id=entry_id,
            at=at,
            actor=cleaned_actor,
            action=action.strip(),
            entity=entity.strip(),
            entity_id=entity_id.strip(),
            payload=json.loads(payload_text),
            previous_hash=previous_hash,
            entry_hash=digest,
        )

    def _last_hash(self) -> str:
        row = self._database.query_one("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1")
        return GENESIS_HASH if row is None else str(row["entry_hash"])

    def history(
        self,
        *,
        entity: str | None = None,
        entity_id: str | None = None,
        actor: str | None = None,
        limit: int = 50,
    ) -> list[AuditEntry]:
        """Entries newest first, filtered by the facts a caller actually asks about."""
        if limit < 1:
            raise ValidationError("limit must be at least 1", limit=limit)
        rows = self._database.query(
            """
            SELECT * FROM audit_log
             WHERE (? IS NULL OR entity = ?)
               AND (? IS NULL OR entity_id = ?)
               AND (? IS NULL OR actor = ?)
             ORDER BY id DESC LIMIT ?
            """,
            (entity, entity, entity_id, entity_id, actor, actor, limit),
        )
        return [
            AuditEntry(
                id=int(row["id"]),
                at=str(row["at"]),
                actor=str(row["actor"]),
                action=str(row["action"]),
                entity=str(row["entity"]),
                entity_id=str(row["entity_id"]),
                payload=json.loads(str(row["payload"])),
                previous_hash=str(row["previous_hash"]),
                entry_hash=str(row["entry_hash"]),
            )
            for row in rows
        ]

    def count(self) -> int:
        return int(self._database.scalar("SELECT count(*) FROM audit_log") or 0)

    def verify(self) -> AuditVerification:
        """Recompute the chain and report the first entry that no longer matches."""
        rows = self._database.query("SELECT * FROM audit_log ORDER BY id")
        previous = GENESIS_HASH
        checked = 0
        for row in rows:
            checked += 1
            expected = entry_digest(
                at=str(row["at"]),
                actor=str(row["actor"]),
                action=str(row["action"]),
                entity=str(row["entity"]),
                entity_id=str(row["entity_id"]),
                payload_text=str(row["payload"]),
                previous_hash=previous,
            )
            if str(row["previous_hash"]) != previous or str(row["entry_hash"]) != expected:
                return AuditVerification(checked=checked, first_broken_id=int(row["id"]))
            previous = expected
        return AuditVerification(checked=checked, first_broken_id=None)
