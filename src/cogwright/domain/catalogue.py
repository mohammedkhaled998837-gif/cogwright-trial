"""Catalogue rules: one price list, honest stock, and a supersession chain.

Two rules matter to a shop. A part is never deleted, because invoices refer to it;
it is deactivated or superseded, which keeps the history readable. And stock only
moves through `adjust_stock`, which refuses to go negative - a shelf cannot hold
minus three bearings.
"""

from __future__ import annotations

from dataclasses import replace

from cogwright.domain.base import Service
from cogwright.specs.clock import Clock
from cogwright.specs.enums import PartClass, RateClass
from cogwright.specs.errors import (
    ConflictError,
    NotFoundError,
    RuleViolationError,
    ValidationError,
)
from cogwright.specs.ids import new_id
from cogwright.specs.money import Money
from cogwright.specs.records.catalogue import (
    PART_PREFIX,
    STOCK_COUNT_PREFIX,
    LabourRate,
    Part,
)
from cogwright.store.audit import AuditTrail
from cogwright.store.catalogue import (
    LabourRateRepository,
    PartRepository,
    StockCountRepository,
)
from cogwright.store.database import Database

ENTITY = "part"
RATE_ENTITY = "labour_rate"


class CatalogueService(Service):
    """Maintains the parts catalogue and the labour rate card."""

    def __init__(self, database: Database, clock: Clock, audit: AuditTrail) -> None:
        super().__init__(database, clock, audit)
        self._parts = PartRepository(database)
        self._counts = StockCountRepository(database)
        self._rates = LabourRateRepository(database)

    # -- parts ------------------------------------------------------------
    def register_part(
        self,
        *,
        actor: str,
        sku: str,
        name: str,
        part_class: PartClass,
        unit_cost: Money,
        unit_price: Money,
        stock_on_hand: int = 0,
        reorder_point: int = 0,
    ) -> Part:
        actor = self.require_actor(actor)
        with self.database.transaction():
            if self._parts.find_by_sku(sku) is not None:
                raise ConflictError("a part with that sku already exists", sku=sku.upper())
            stamp = self.stamp()
            part = Part(
                id=new_id(PART_PREFIX),
                sku=sku,
                name=name,
                part_class=part_class,
                unit_cost=unit_cost,
                unit_price=unit_price,
                stock_on_hand=stock_on_hand,
                reorder_point=reorder_point,
                created_at=stamp,
                updated_at=stamp,
            )
            self._parts.add(part)
            self.record(
                actor=actor,
                action="part.register",
                entity=ENTITY,
                entity_id=part.id,
                payload={
                    "sku": part.sku,
                    "price": part.unit_price.render(),
                    "unit_cost": part.unit_cost.render(),
                },
            )
        return part

    def part_by_sku(self, sku: str) -> Part:
        return self._parts.by_sku(sku)

    def part(self, part_id: str) -> Part:
        return self._parts.get(part_id)

    def parts(
        self,
        *,
        part_class: PartClass | None = None,
        active_only: bool = False,
        below_reorder_point: bool = False,
        below_cost: bool = False,
        limit: int = 100,
    ) -> list[Part]:
        parts = self._parts.list(
            part_class=part_class,
            active_only=active_only,
            below_reorder_point=below_reorder_point,
            limit=limit,
        )
        if below_cost:
            # A part priced under its own cost loses money on every sale, which is worth
            # a list of its own before a quote is built on it.
            return [part for part in parts if part.margin.is_negative]
        return parts

    def update_part(
        self,
        part_id: str,
        *,
        actor: str,
        name: str | None = None,
        unit_cost: Money | None = None,
        unit_price: Money | None = None,
        reorder_point: int | None = None,
        is_active: bool | None = None,
    ) -> Part:
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._parts.get(part_id)
            changes: dict[str, object] = {}
            if name is not None:
                changes["name"] = name
            if unit_cost is not None:
                changes["unit_cost"] = unit_cost
            if unit_price is not None:
                changes["unit_price"] = unit_price
            if reorder_point is not None:
                changes["reorder_point"] = reorder_point
            if is_active is not None:
                changes["is_active"] = is_active
            if not changes:
                raise ConflictError("nothing to change", part_id=part_id)
            updated = replace(current, updated_at=self.stamp(), **changes)  # type: ignore[arg-type]
            self._parts.save(updated)
            self.record(
                actor=actor,
                action="part.update",
                entity=ENTITY,
                entity_id=part_id,
                payload={key: str(value) for key, value in changes.items()},
            )
        return updated

    def raise_prices(
        self, *, actor: str, percent: int, part_class: PartClass | None = None
    ) -> list[Part]:
        """Raise every part's price by a whole percentage, in one transaction.

        Only the price moves: the cost is what the supplier charges and is not the shop's to
        re-price. A run that finds nothing to raise refuses rather than reporting zero parts
        changed, because a supplier rise answered with silence is the wrong answer.
        """
        actor = self.require_actor(actor)
        if percent < 1 or percent > 100:
            raise ValidationError("a price rise is a whole percent from 1 to 100", percent=percent)
        with self.database.transaction():
            parts = self._parts.list(part_class=part_class, active_only=True, limit=1_000)
            if not parts:
                raise RuleViolationError("there is no active part to raise", percent=percent)
            raised: list[Part] = []
            for part in parts:
                price = Money(
                    part.unit_price.minor * (100 + percent) // 100, part.unit_price.currency
                )
                raised.append(
                    self._parts.save(replace(part, unit_price=price, updated_at=self.stamp()))
                )
            self.record(
                actor=actor,
                action="catalogue.raise_prices",
                entity="part",
                entity_id=",".join(part.sku for part in raised) or "-",
                payload={"percent": percent, "parts": len(raised)},
            )
        return raised

    def adjust_stock(self, part_id: str, *, actor: str, delta: int, reason: str) -> Part:
        """Move stock by a signed quantity, refusing a negative shelf."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            current = self._parts.get(part_id)
            updated = self._parts.adjust_stock(part_id, delta, updated_at=self.stamp())
            self.record(
                actor=actor,
                action="part.stock",
                entity=ENTITY,
                entity_id=part_id,
                payload={
                    "from": current.stock_on_hand,
                    "to": updated.stock_on_hand,
                    "reason": reason.strip(),
                },
            )
        return updated

    def count_stock(self, *, actor: str, sku: str, counted: int, reason: str) -> Part:
        """Set the shelf to what a physical count found, and record the difference.

        A shop finds out its shelf is wrong once a quarter, standing in front of it. The
        count is the record of that: what the shelf said, what was really there, and why
        the two differed, which is the only way a stock figure ever becomes trustworthy.
        """
        actor = self.require_actor(actor)
        reason = (reason or "").strip()
        if not reason:
            raise ValidationError("a stock count needs a reason")
        if counted < 0:
            raise ValidationError("a stock count cannot be negative", counted=counted)
        with self.database.transaction():
            current = self._parts.by_sku(sku)
            variance = counted - current.stock_on_hand
            stamp = self.stamp()
            updated = self._parts.adjust_stock(current.id, variance, updated_at=stamp)
            self._counts.add(
                count_id=new_id(STOCK_COUNT_PREFIX),
                part_id=current.id,
                shelf_before=current.stock_on_hand,
                counted=counted,
                reason=reason,
                actor=actor,
                counted_at=stamp,
            )
            self.record(
                actor=actor,
                action="part.count",
                entity=ENTITY,
                entity_id=current.id,
                payload={
                    "sku": updated.sku,
                    "shelf": current.stock_on_hand,
                    "counted": counted,
                    "variance": variance,
                    "reason": reason,
                },
            )
        return updated

    def supersede(self, *, actor: str, old_sku: str, new_sku: str) -> Part:
        """Point an old part at its replacement and deactivate it."""
        actor = self.require_actor(actor)
        with self.database.transaction():
            old = self._parts.by_sku(old_sku)
            new = self._parts.by_sku(new_sku)
            if old.id == new.id:
                raise RuleViolationError("a part cannot supersede itself", sku=old_sku.upper())
            if old.superseded_by is not None:
                raise RuleViolationError(
                    "that part is already superseded",
                    sku=old.sku,
                    superseded_by=old.superseded_by,
                )
            updated = replace(old, superseded_by=new.id, is_active=False, updated_at=self.stamp())
            self._parts.save(updated)
            self.record(
                actor=actor,
                action="part.supersede",
                entity=ENTITY,
                entity_id=old.id,
                payload={"superseded_by": new.id, "new_sku": new.sku},
            )
        return updated

    def replace_part(self, old_sku: str) -> Part:
        """Follow the supersession chain to the part that should be used today."""
        seen: set[str] = set()
        part = self._parts.by_sku(old_sku)
        while part.superseded_by is not None:
            if part.id in seen:
                raise RuleViolationError("the supersession chain loops", sku=part.sku)
            seen.add(part.id)
            part = self._parts.get(part.superseded_by)
        return part

    # -- rates ------------------------------------------------------------
    def set_rate(self, *, actor: str, rate_class: RateClass, hourly_rate: Money) -> LabourRate:
        actor = self.require_actor(actor)
        with self.database.transaction():
            rate = LabourRate(
                rate_class=rate_class, hourly_rate=hourly_rate, updated_at=self.stamp()
            )
            self._rates.set(rate)
            self.record(
                actor=actor,
                action="labour_rate.set",
                entity=RATE_ENTITY,
                entity_id=rate_class.value,
                payload={"hourly_rate": hourly_rate.render(), "currency": hourly_rate.currency},
            )
        return rate

    def rate(self, rate_class: RateClass, currency: str) -> LabourRate:
        """The rate card entry for one class in the currency the job is priced in."""
        try:
            return self._rates.get(rate_class, currency)
        except NotFoundError as missing:
            raise RuleViolationError(
                "no hourly rate is set for that labour class in that currency",
                rate_class=rate_class.value,
                currency=currency,
            ) from missing

    def rates(self, currency: str | None = None) -> list[LabourRate]:
        return self._rates.list(currency)
