"""Typed records: what a row means once it is out of the database.

Records are frozen dataclasses and they validate themselves on construction, so an
impossible record cannot exist in memory and therefore cannot be written. The
package is split along the same seams as the domain: the parties the shop serves,
the machines it repairs, and the work it does on them.
"""

from __future__ import annotations

from cogwright.specs.records.billing import (
    LABOUR_PREFIX,
    PART_LINE_PREFIX,
    LabourLine,
    PartLine,
)
from cogwright.specs.records.billing_documents import (
    INVOICE_PREFIX,
    QUOTATION_PREFIX,
    Invoice,
    Quotation,
)
from cogwright.specs.records.catalogue import PART_PREFIX, LabourRate, Part
from cogwright.specs.records.condition import READING_PREFIX, ConditionReading
from cogwright.specs.records.equipment import (
    MODEL_PREFIX,
    UNIT_PREFIX,
    EquipmentModel,
    EquipmentUnit,
)
from cogwright.specs.records.parties import CUSTOMER_PREFIX, SITE_PREFIX, Customer, Site
from cogwright.specs.records.tooling import TOOL_PREFIX, TOOL_USE_PREFIX, Tool, ToolUse
from cogwright.specs.records.work import FINDING_PREFIX, WORK_ORDER_PREFIX, IntakeFinding, WorkOrder

__all__ = [
    "CUSTOMER_PREFIX",
    "FINDING_PREFIX",
    "INVOICE_PREFIX",
    "LABOUR_PREFIX",
    "MODEL_PREFIX",
    "PART_LINE_PREFIX",
    "PART_PREFIX",
    "QUOTATION_PREFIX",
    "READING_PREFIX",
    "SITE_PREFIX",
    "TOOL_PREFIX",
    "TOOL_USE_PREFIX",
    "UNIT_PREFIX",
    "WORK_ORDER_PREFIX",
    "ConditionReading",
    "Customer",
    "EquipmentModel",
    "EquipmentUnit",
    "IntakeFinding",
    "Invoice",
    "LabourLine",
    "LabourRate",
    "Part",
    "PartLine",
    "Quotation",
    "Site",
    "Tool",
    "ToolUse",
    "WorkOrder",
]
