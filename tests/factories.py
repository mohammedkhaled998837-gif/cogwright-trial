"""Record factories shared by the store, domain and CLI tests.

They build valid records and take overrides, so a test states only the fact it
cares about and cannot drift into asserting on a different default than its
neighbours use.
"""

from __future__ import annotations

from typing import Any

from cogwright.specs.hours import Hours
from cogwright.specs.ids import new_id
from cogwright.specs.records import (
    CUSTOMER_PREFIX,
    MODEL_PREFIX,
    SITE_PREFIX,
    UNIT_PREFIX,
    Customer,
    EquipmentModel,
    EquipmentUnit,
    LabourLine,
    Part,
    PartLine,
    Site,
)


def make_customer(**overrides: Any) -> Customer:
    fields: dict[str, Any] = {
        "id": new_id(CUSTOMER_PREFIX),
        "code": "ACME",
        "name": "Acme Water",
        "currency": "USD",
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return Customer(**fields)


def make_site(customer_id: str, **overrides: Any) -> Site:
    fields: dict[str, Any] = {
        "id": new_id(SITE_PREFIX),
        "customer_id": customer_id,
        "code": "MAIN",
        "name": "Main plant",
        "country": "EG",
        "city": "Asyut",
        "timezone": "Africa/Cairo",
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return Site(**fields)


def make_model(**overrides: Any) -> EquipmentModel:
    fields: dict[str, Any] = {
        "id": new_id(MODEL_PREFIX),
        "manufacturer": "Grundfos",
        "model_code": "NK-65",
        "rated_power_watts": 15000,
        "rated_speed_rpm": 1450,
        "bearing_bore_hundredths_mm": 6500,
        "service_interval": Hours.parse("4000"),
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return EquipmentModel(**fields)


def make_unit(model_id: str, site_id: str, **overrides: Any) -> EquipmentUnit:
    fields: dict[str, Any] = {
        "id": new_id(UNIT_PREFIX),
        "model_id": model_id,
        "site_id": site_id,
        "serial_number": "SN-1001",
        "tag": "P-101",
        "warranty_months": 24,
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return EquipmentUnit(**fields)


def make_part(**overrides: Any) -> Part:
    from cogwright.specs.enums import PartClass
    from cogwright.specs.money import Money
    from cogwright.specs.records.catalogue import PART_PREFIX, Part

    fields: dict[str, Any] = {
        "id": new_id(PART_PREFIX),
        "sku": "BRG-6205",
        "name": "Deep groove ball bearing 6205",
        "part_class": PartClass.BEARING,
        "unit_cost": Money(1250),
        "unit_price": Money(2100),
        "stock_on_hand": 10,
        "reorder_point": 4,
        "created_at": "2026-03-04T05:06:07.890Z",
        "updated_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return Part(**fields)


def make_labour_line(work_order_id: str, **overrides: Any) -> LabourLine:
    from cogwright.specs.enums import RateClass
    from cogwright.specs.money import Money
    from cogwright.specs.records.billing import LABOUR_PREFIX, LabourLine

    fields: dict[str, Any] = {
        "id": new_id(LABOUR_PREFIX),
        "work_order_id": work_order_id,
        "technician": "tech.ahmed",
        "rate_class": RateClass.STANDARD,
        "hours": Hours.parse("1.25"),
        "rate": Money(4500),
        "performed_on": "2026-03-03",
        "recorded_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return LabourLine(**fields)


def make_part_line(work_order_id: str, part_id: str, **overrides: Any) -> PartLine:
    from cogwright.specs.money import Money
    from cogwright.specs.records.billing import PART_LINE_PREFIX, PartLine

    fields: dict[str, Any] = {
        "id": new_id(PART_LINE_PREFIX),
        "work_order_id": work_order_id,
        "part_id": part_id,
        "quantity": 2,
        "unit_price": Money(2100),
        "unit_cost": Money(1250),
        "recorded_at": "2026-03-04T05:06:07.890Z",
    }
    fields.update(overrides)
    return PartLine(**fields)
