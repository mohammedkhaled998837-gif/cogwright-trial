"""Closed vocabularies for the domain, and one strict parser for all of them.

Values are stored in the database as their text form and constrained there by a
CHECK clause, so a value that is not in the enumeration cannot reach a table even
if a caller bypasses this module.
"""

from __future__ import annotations

from enum import Enum
from typing import TypeVar

from cogwright.specs.errors import ValidationError

EnumT = TypeVar("EnumT", bound=Enum)


class WorkOrderState(str, Enum):
    """Where a repair job stands. Transitions are owned by `domain.workorders`."""

    DRAFT = "draft"
    INTAKE = "intake"
    DIAGNOSED = "diagnosed"
    QUOTED = "quoted"
    APPROVED = "approved"
    IN_PROGRESS = "in_progress"
    AWAITING_PARTS = "awaiting_parts"
    INSPECTION = "inspection"
    RELEASED = "released"
    INVOICED = "invoiced"
    CLOSED = "closed"
    ON_HOLD = "on_hold"
    CANCELLED = "cancelled"


class UnitStatus(str, Enum):
    """Where a serialised machine physically is."""

    IN_SERVICE = "in_service"
    IN_SHOP = "in_shop"
    STORED = "stored"
    SCRAPPED = "scrapped"


class Priority(str, Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    EMERGENCY = "emergency"


class Severity(str, Enum):
    """How bad an intake finding is. Drives whether the unit may be returned as-is."""

    MINOR = "minor"
    MODERATE = "moderate"
    MAJOR = "major"
    CRITICAL = "critical"


class RateClass(str, Enum):
    """Which labour rate a technician's hours are charged at."""

    APPRENTICE = "apprentice"
    STANDARD = "standard"
    DIAGNOSTIC = "diagnostic"
    FIELD = "field"
    OVERTIME = "overtime"


class QuotationState(str, Enum):
    DRAFT = "draft"
    ISSUED = "issued"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"


class InvoiceState(str, Enum):
    DRAFT = "draft"
    ISSUED = "issued"
    PART_PAID = "part_paid"
    PAID = "paid"
    VOID = "void"
    CREDITED = "credited"


class PurchaseOrderState(str, Enum):
    """Where an order to a supplier stands."""

    ORDERED = "ordered"
    RECEIVED = "received"
    CANCELLED = "cancelled"


class PaymentTerms(str, Enum):
    DUE_ON_RECEIPT = "due_on_receipt"
    NET_15 = "net_15"
    NET_30 = "net_30"
    NET_45 = "net_45"
    NET_60 = "net_60"


class WarrantyOutcome(str, Enum):
    """Who pays for a repair."""

    IN_WARRANTY = "in_warranty"
    OUT_OF_WARRANTY = "out_of_warranty"
    GOODWILL = "goodwill"


class ToolKind(str, Enum):
    TORQUE_WRENCH = "torque_wrench"
    VIBRATION_METER = "vibration_meter"
    MICROMETER = "micrometer"
    DIAL_GAUGE = "dial_gauge"
    TEMPERATURE_PROBE = "temperature_probe"
    INSULATION_TESTER = "insulation_tester"
    BALANCER = "balancer"
    BORESCOPE = "borescope"


class MeasurementKind(str, Enum):
    VIBRATION_VELOCITY = "vibration_velocity"
    VIBRATION_ACCELERATION = "vibration_acceleration"
    BEARING_TEMPERATURE = "bearing_temperature"
    WINDING_RESISTANCE = "winding_resistance"
    SHAFT_RUNOUT = "shaft_runout"


class PartClass(str, Enum):
    CONSUMABLE = "consumable"
    BEARING = "bearing"
    SEAL = "seal"
    FASTENER = "fastener"
    ELECTRICAL = "electrical"
    MACHINED = "machined"
    COMPONENT = "component"


class StockMovementKind(str, Enum):
    RECEIPT = "receipt"
    ISSUE = "issue"
    RETURN = "return"
    ADJUSTMENT = "adjustment"
    SCRAP = "scrap"
    RESERVE = "reserve"
    RELEASE = "release"


class DefectCode(str, Enum):
    """The shop's standard failure vocabulary, used on intake and on the quote."""

    BEARING_WEAR = "bearing_wear"
    BEARING_FAILURE = "bearing_failure"
    SEAL_LEAK = "seal_leak"
    SHAFT_WEAR = "shaft_wear"
    SHAFT_BEND = "shaft_bend"
    IMBALANCE = "imbalance"
    MISALIGNMENT = "misalignment"
    WINDING_FAULT = "winding_fault"
    INSULATION_BREAKDOWN = "insulation_breakdown"
    COOLING_BLOCKAGE = "cooling_blockage"
    LUBRICATION_FAILURE = "lubrication_failure"
    CORROSION = "corrosion"
    CASING_DAMAGE = "casing_damage"
    COUPLING_WEAR = "coupling_wear"
    ELECTRICAL_TERMINAL = "electrical_terminal"
    NO_FAULT_FOUND = "no_fault_found"


def parse_enum(enum_type: type[EnumT], text: str, *, field: str) -> EnumT:
    """Read an enumeration value by its text form, listing the valid ones on failure."""
    cleaned = text.strip().lower().replace("-", "_").replace(" ", "_")
    try:
        return enum_type(cleaned)
    except ValueError as invalid:
        allowed = ", ".join(sorted(member.value for member in enum_type))
        raise ValidationError(
            f"{field} must be one of: {allowed}",
            field=field,
            value=text,
        ) from invalid
