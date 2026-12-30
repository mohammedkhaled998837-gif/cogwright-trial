"""Work orders and the findings that justify them."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from cogwright.specs.enums import DefectCode, Priority, Severity, WarrantyOutcome, WorkOrderState
from cogwright.specs.errors import ValidationError
from cogwright.specs.ids import parse_id
from cogwright.specs.records.parties import CUSTOMER_PREFIX
from cogwright.specs.records.text import require_text

WORK_ORDER_PREFIX = "wo"
FINDING_PREFIX = "fnd"

_NUMBER_PATTERN = re.compile(r"^WO-\d{4}-\d{5}$")


@dataclass(frozen=True)
class WorkOrder:
    """One repair job, from the customer's complaint to the closed invoice."""

    id: str
    number: str
    customer_id: str
    site_id: str
    unit_id: str
    state: WorkOrderState
    priority: Priority
    warranty_outcome: WarrantyOutcome
    currency: str
    reported_fault: str
    opened_at: str
    held_from_state: WorkOrderState | None = None
    closed_at: str | None = None
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        parse_id(self.id, WORK_ORDER_PREFIX)
        parse_id(self.customer_id, CUSTOMER_PREFIX)
        parse_id(self.site_id, "site")
        parse_id(self.unit_id, "unit")
        if not _NUMBER_PATTERN.fullmatch(self.number):
            raise ValidationError("work order numbers look like WO-2026-00042", number=self.number)
        object.__setattr__(
            self,
            "reported_fault",
            require_text(self.reported_fault, "reported_fault", maximum=2000, allow_empty=True),
        )
        if len(self.currency) != 3:
            raise ValidationError("currency is a three-letter ISO 4217 code")
        if (self.state is WorkOrderState.ON_HOLD) != (self.held_from_state is not None):
            raise ValidationError(
                "a work order holds the state it will resume to, and only while on hold",
                state=self.state.value,
            )

    @property
    def is_open(self) -> bool:
        return self.state not in {WorkOrderState.CLOSED, WorkOrderState.CANCELLED}

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "number": self.number,
            "customer_id": self.customer_id,
            "site_id": self.site_id,
            "unit_id": self.unit_id,
            "state": self.state.value,
            "priority": self.priority.value,
            "warranty_outcome": self.warranty_outcome.value,
            "currency": self.currency,
            "reported_fault": self.reported_fault,
            "opened_at": self.opened_at,
            "held_from_state": None if self.held_from_state is None else self.held_from_state.value,
            "closed_at": self.closed_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass(frozen=True)
class IntakeFinding:
    """One defect recorded against a work order, with who recorded it."""

    id: str
    work_order_id: str
    defect_code: DefectCode
    severity: Severity
    description: str
    recorded_at: str
    recorded_by: str

    def __post_init__(self) -> None:
        parse_id(self.id, FINDING_PREFIX)
        parse_id(self.work_order_id, WORK_ORDER_PREFIX)
        object.__setattr__(
            self, "description", require_text(self.description, "description", maximum=1000)
        )
        object.__setattr__(
            self, "recorded_by", require_text(self.recorded_by, "recorded_by", maximum=80)
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "work_order_id": self.work_order_id,
            "defect_code": self.defect_code.value,
            "severity": self.severity.value,
            "description": self.description,
            "recorded_at": self.recorded_at,
            "recorded_by": self.recorded_by,
        }
